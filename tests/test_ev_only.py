"""Integration boundary tests with a simulated Smappee entity registry."""
import sys
import unittest
from datetime import datetime, UTC
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

pkg = ModuleType("isolated")
pkg.__path__ = [str(Path(__file__).resolve().parents[1]/"custom_components/smartems")]
sys.modules["isolated"] = pkg
from isolated.control import Control
from isolated.coordinator8 import evaluate
from isolated.ems_simulation import recommendations


class EvOnly(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime.now(UTC)
        self.calls = []
        self.states = {}
        self.registry = {}
        cfg = dict(allow_pilot=True, ev_mode_setting="real", capacity=7, charge_kw=3.5,
                   max_discharge_kw=3.5,minimum_soc=5,goal_kwh=0,departure_hour=7,
                   base_kw=.6,watts_amp=230,min_amp=6,ev_limit_w=3700,stale_s=180,
                   solar_only=True,battery_first=True,efficiency_pct=90,grid_opt_in=False,
                   peak=.27,offpeak=.21,injection=.02,strategy_delay_s=0,
                   apply_script="script.forbidden",native_script="script.forbidden_restore")
        for key,domain,translation,value in (
            ("ev_connected","sensor","evcc_state","B"),
            ("ev_switch","switch","evcc_charging","off"),
            ("ev_current_limit","number","max_charging_speed","16"),
            ("ev_power","sensor","power","2")):
            eid=domain+"."+key
            cfg[key]=eid
            self.registry[eid]=NS(device_id="connector",platform="smappee_ev",translation_key=translation)
            self.states[key]=NS(state=value,last_updated=self.now,attributes=dict(unit_of_measurement="A",min=6,max=32,step=1))
        for key in ("battery_soc","battery_power","pv_1","grid_power","forecast_remaining"):
            self.states[key]=NS(state="5",last_updated=self.now)
        modules=patch.dict(sys.modules,{"homeassistant.helpers":NS(entity_registry=NS(async_get=lambda hass:NS(async_get=self.registry.get)))})
        modules.start()
        self.addCleanup(modules.stop)
        async def service(domain,action,params,blocking):
            self.calls.append((domain,action,params["entity_id"]))
            self.assertIn(params["entity_id"],["switch.ev_switch","number.ev_current_limit"])
            if domain=="switch":
                self.states["ev_switch"].state=action[5:]
                self.states["ev_power"].last_updated=datetime.now(UTC)
                self.states["ev_power"].state="2" if action=="turn_off" else "1850"
            if domain=="number":
                self.states["ev_current_limit"].state=str(params["value"])
        self.m=NS(config=cfg,state=self.states.get,latest={},hass=NS(services=NS(async_call=service)),
                  archive=NS(days={},runtime={}),projection={},is_peak_at=lambda d:False,
                  number=lambda k,u:float(self.states[k].state) if k in self.states else None)
        self.store=NS(async_save=AsyncMock(),async_load=AsyncMock(return_value={}))
        self.c=self.m.control=Control(self.m,self.store)
        await self.c.start()

    async def run_cycle(self,battery=0):
        self.now=datetime.now(UTC)
        data=dict(time=self.now.isoformat(),house=500,decision="native",soc=50,grid=1900,
                  battery=battery,pv_dc=3000,tariff=.21,period="offpeak",missing_inputs=[])
        data["events"]=recommendations(self.m,data,3)
        await evaluate(self.m,data,self.now,False)
        return {e["module"]:e["status"] for e in data["events"]}

    async def test_real_ev_only(self):
        await self.c.arm()
        self.assertEqual(await self.run_cycle(),dict(ev="executed",battery="simulated",solar="simulated"))
        self.assertEqual(self.c.last["ev_a"],8)
        await self.c.stop()
        self.assertEqual([x[1] for x in self.calls],["set_value","turn_on","turn_off","set_value"])
        self.assertEqual(float(self.states["ev_current_limit"].state),16)
        self.assertFalse(self.c.dirty)

    async def test_never_arms_on_reload(self):
        await self.c.arm()
        await self.run_cycle()
        self.store.async_load.return_value=self.store.async_save.call_args.args[0]
        self.calls.clear()
        reboot=Control(self.m,self.store)
        await reboot.start()
        self.assertFalse(reboot.armed)
        self.assertTrue(reboot.dirty)
        self.assertEqual(self.calls,[])
        await self.c.stop()

    async def test_no_auto_arm(self):
        await self.run_cycle()
        self.assertEqual(self.calls,[])

    async def test_disabled(self):
        self.m.config["ev_mode_setting"]="disabled"
        with self.assertRaises(ValueError):
            await self.c.arm()
        self.assertNotIn("ev",await self.run_cycle())
        self.assertEqual(self.calls,[])

    async def test_unknown_connector(self):
        self.registry["switch.ev_switch"].device_id="other"
        with self.assertRaises(ValueError):
            await self.c.arm()
        self.assertEqual(self.calls,[])

    async def test_no_huawei_switch(self):
        self.registry["switch.ev_switch"].platform="huawei_solar"
        with self.assertRaises(ValueError):
            await self.c.arm()
        self.assertEqual(self.calls,[])

    async def test_lost_grid(self):
        await self.c.arm()
        await self.run_cycle()
        self.states["grid_power"].state="unavailable"
        await self.run_cycle()
        self.assertFalse(self.c.armed)
        self.assertIn(("switch","turn_off","switch.ev_switch"),self.calls)
        self.assertFalse(any(c[0]=="script" for c in self.calls))

    async def test_battery_discharge(self):
        await self.c.arm()
        await self.run_cycle(-500)
        self.assertEqual(self.c.last["ev_a"],0)
        self.assertEqual(self.calls,[])
        await self.c.stop()

    async def test_timeout_no_script(self):
        await self.c.arm()
        self.c.ev.charge=AsyncMock(side_effect=TimeoutError)
        statuses=await self.run_cycle()
        self.assertEqual(statuses["ev"],"blocked")
        self.assertFalse(self.c.armed)
        self.assertTrue(self.c.dirty)
        self.assertFalse(self.calls)

    async def test_current_limit(self):
        self.states["ev_current_limit"].attributes["max"]=10
        with self.assertRaises(ValueError):
            await self.c.arm()
        self.assertFalse(self.calls)

    async def test_emergency_while_charging(self):
        await self.c.arm()
        await self.run_cycle()
        await self.run_cycle(-250)
        self.assertEqual(self.states["ev_switch"].state,"off")
        await self.c.stop()
        self.assertFalse(any(c[0]=="script" for c in self.calls))
