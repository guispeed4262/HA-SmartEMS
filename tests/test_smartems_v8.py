import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from datetime import datetime, UTC, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import AsyncMock

pkg = ModuleType("ems8")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/smartems")]
sys.modules["ems8"]=pkg
from ems8.control import Control, faults
from ems8.planner import plan, dispatch, calibration, project
from ems8.ledger import track, report
from ems8.coordinator8 import evaluate, delayed
from ems8.ems_simulation import recommendations

cfg=dict(allow_pilot=True,efficiency_pct=90,capacity=7,charge_kw=3.5,max_discharge_kw=3.5,inverter_kw=4.6,
 minimum_soc=5,goal_kwh=8,departure_hour=7,base_kw=.6,watts_amp=230,min_amp=6,ev_limit_w=3700,
 solar_only=False,battery_first=True,grid_opt_in=False,peak=.27,offpeak=.21,injection=.02,
 rated_cycles=6000,investment=5000,stale_s=180,strategy_delay_s=120,
 ev_power="sensor.ev",link_ok="binary_sensor.modbus",feedback="sensor.feedback",
 apply_script="script.act",native_script="script.native")

def peak(dt):
    return 7<=dt.hour<11 or 17<=dt.hour<22

def row(dt):
    return dict(time=dt.isoformat(),house=2300,ev_energy=0,ev_power=1800,decision="native",soc=50,
       pv_dc=1000,grid=-1000,battery=-300,tariff=.21,period="offpeak",missing_inputs=[],
       injection_tariff=.02,reimbursement=.4)

class Planner(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,3,28,21,30,tzinfo=ZoneInfo("Europe/Brussels"))
        self.p=plan({},self.now,cfg,50,peak,8)

    def test_dst(self):
        self.assertEqual(sum(r["hours"] for r in self.p["trace"]),48)
        self.assertEqual(len(set(r["time"] for r in self.p["trace"])),49)
        self.assertAlmostEqual(sum(r["ev"] for r in self.p["trace"]),8)
        self.assertTrue(all(5-1e-8<=r["soc"]<=100 for r in self.p["trace"]))

    def test_calibration(self):
        days={str(i):dict(actual_complete=True,actual_total=4,forecasts={
         "solcast/morning":dict(total=8,fresh=True),"open_meteo/morning":dict(total=1,fresh=True)}) for i in range(5)}
        fit=calibration(days,"9")
        self.assertEqual(fit["solcast"]["factor"],.5)
        self.assertGreater(fit["solcast"]["weight"],.5)

    def test_solar(self):
        c=dict(cfg,solar_only=True)
        p=plan({},self.now,c,50,peak,8)
        self.assertEqual(p["shortfall"],8)
        self.assertEqual(dispatch(row(self.now),c,p,8,True)["ev_a"],0)
        cmd=dispatch(dict(row(self.now),grid=6000,pv_dc=8000),c,p,8,True)
        self.assertEqual(cmd["ev_a"],16)
        self.assertEqual(cmd["discharge_w"],0)

    def test_delay_restore(self):
        import json
        state={}
        cmd=dict(strategy="reserve",mode="solar",grid_w=0,discharge_w=0)
        self.assertFalse(delayed(state,cmd,0,120))
        cmd["mode"]="wait"
        self.assertTrue(delayed(state,cmd,1,120))
        state=json.loads(json.dumps(state))
        self.assertTrue(delayed(state,cmd,120,120))
        self.assertFalse(delayed(state,cmd,121,120))

    def test_grid_opt_in_and_losses(self):
        slots=[dict(peak=False,price=.1,load=.5,pv=0,hours=1),
               dict(peak=True,price=.4,load=2,pv=0,hours=1)]
        off=project(slots,7,5,cfg,"reserve")
        on=project(slots,7,5,dict(cfg,grid_opt_in=True),"reserve")
        self.assertEqual(off["trace"][0]["grid_charge"],0)
        self.assertGreater(on["trace"][0]["grid_charge"],2)
        self.assertGreater(on["losses"],0)
        self.assertLess(on["cost"],off["cost"])

    def test_saturated(self):
        r=project([dict(peak=True,price=.3,load=0,pv=6,hours=1)],7,98,cfg,"native")
        self.assertTrue(r["trace"][0]["full"])
        self.assertGreater(r["trace"][0]["export"],5)

    def test_session_across_midnight(self):
        start=datetime(2026,1,1,23,58,tzinfo=UTC)
        days={}
        prev=None
        for i in range(5):
            dt=start+timedelta(minutes=i)
            day=days.setdefault(dt.date().isoformat(),dict(samples=[],ev_previous=prev))
            r=dict(row(dt),ev_energy=i*.03)
            track(day,r)
            day["samples"].append(r)
            prev=r
        data=report(days,"2026-01-02",cfg)
        self.assertEqual(len(data["sessions"]),1)
        self.assertAlmostEqual(data["sessions"][0]["energy"],.12)

    def test_session(self):
        day={"samples":[]}
        for i in range(5):
            r=dict(row(self.now+timedelta(minutes=i)),ev_energy=i*.03)
            track(day,r)
            day["samples"].append(r)
        l=report({"a":day},"a",cfg)
        self.assertEqual(len(l["sessions"]),1)
        self.assertAlmostEqual(l["sessions"][0]["reimbursement"],.048)
        self.assertEqual(len(l["comparisons"]),6)
        self.assertIsNone(l["sessions"][0]["net"])

class Guard(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now=datetime.now(UTC)
        self.states={k:NS(state="on",last_updated=self.now,attributes={}) for k in
            "grid_power battery_power battery_soc pv_1 ev_power ev_energy ev_connected link_ok forecast_remaining feedback".split()}
        self.states["forecast_remaining"].state="2"
        self.calls=[]
        async def service(domain,name,values,blocking):
            self.calls.append(name)
            self.states["feedback"].state=values["request_id"]
        self.m=NS(config=dict(cfg,battery_mode_setting="real"),state=self.states.get,latest={},hass=NS(services=NS(async_call=service,has_service=lambda *args:True)),
            archive=NS(days={},runtime={}),projection={},is_peak_at=peak,number=lambda k,u:1800 if k=="ev_power" else 0)
        self.store=NS(async_save=AsyncMock(),async_load=AsyncMock(return_value={}))
        self.c=self.m.control=Control(self.m,self.store)
        await self.c.start()

    async def test_simulation_zero_calls(self):
        for live in (False,True,False):
            r=row(self.now)
            r["events"]=recommendations(self.m,r,2)
            await evaluate(self.m,r,self.now,live)
            self.assertIn("command",r)
            self.assertTrue(all(e["status"]!="executed" for e in r["events"]))
        await self.c.stop()
        self.assertEqual(self.calls,[])
        self.store.async_save.assert_not_called()

    async def test_disabled(self):
        self.m.config = dict(cfg,allow_pilot=False)
        with self.assertRaises(ValueError):
            await self.c.arm()
        await self.c.apply({"ev_a":0,"discharge_w":0,"grid_w":0,"target_soc":5},[],True)
        self.assertFalse(self.calls)

    async def test_stale(self):
        self.states["grid_power"].last_updated-=timedelta(minutes=10)
        self.assertTrue(faults(self.m,self.now))
        with self.assertRaises(ValueError):
            await self.c.arm()
        self.assertFalse(self.calls)

    async def test_arm_stop(self):
        await self.c.arm()
        self.assertEqual(await self.c.apply({"ev_a":0,"discharge_w":0,"grid_w":0,"target_soc":5},[],True),"executed")
        await self.c.stop()
        self.assertEqual(self.calls,["smartems_battery_apply","smartems_battery_native"])
        self.assertFalse(self.c.armed)
        self.assertFalse(self.c.dirty)

    async def test_reboot(self):
        self.store.async_load.return_value={"dirty":True}
        await self.c.start()
        self.assertFalse(self.c.armed)
        with self.assertRaises(ValueError):
            await self.c.arm()
        self.assertFalse(self.calls)

    async def test_failure(self):
        await self.c.arm()
        self.m.hass.services.async_call=AsyncMock(side_effect=TimeoutError)
        self.assertEqual(await self.c.apply({"ev_a":0,"discharge_w":0,"grid_w":0,"target_soc":5},[],True),"blocked")
        self.assertFalse(self.c.armed)
        self.assertTrue(self.c.dirty)
        self.assertEqual(self.m.hass.services.async_call.await_count,2)

    async def test_modbus(self):
        await self.c.arm()
        await self.c.apply({"ev_a":0,"discharge_w":0,"grid_w":0,"target_soc":5},[],True)
        self.states["link_ok"].state="off"
        self.assertEqual(await self.c.apply({},faults(self.m,self.now),False),"blocked")
        self.assertEqual(self.calls,["smartems_battery_apply","smartems_battery_native"])

if __name__=="__main__":
    unittest.main()
