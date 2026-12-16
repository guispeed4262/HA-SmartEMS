"""Exercise Monitor lifecycle with stand-ins for HA scheduler and storage."""
from datetime import datetime,UTC
from pathlib import Path
import sys
import json
from types import ModuleType, SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, AsyncMock, Mock


class Coordinator:
    def __init__(self,hass,*args,**kwargs):
        self.hass = hass
        self.data = None

    def async_set_updated_data(self,data):
        self.data = data


class MonitorTest(IsolatedAsyncioTestCase):
    async def test_simulation_lifecycle(self):
        package=ModuleType("monitorfixture")
        package.__path__=[str(Path(__file__).resolve().parents[1]/"custom_components/smartems")]
        now=datetime.now(UTC)
        dt=NS(DEFAULT_TIME_ZONE=UTC,utcnow=lambda:now,as_local=lambda n:n)
        store=NS(async_load=AsyncMock(return_value={}),async_save=AsyncMock())
        events=NS(async_track_time_interval=Mock(return_value=Mock()),async_track_state_change_event=Mock(return_value=Mock()),async_call_later=Mock(return_value=Mock()))
        class Flow:
            def __init_subclass__(cls,**kwargs):
                pass
        modules={"monitorfixture":package,"homeassistant.core":NS(callback=lambda f:f),
          "homeassistant.helpers.event":events,"homeassistant.helpers.storage":NS(Store=lambda *args:store),
          "homeassistant.helpers.update_coordinator":NS(DataUpdateCoordinator=Coordinator),
          "homeassistant.util":NS(dt=dt),"homeassistant.exceptions":NS(HomeAssistantError=Exception),
          "homeassistant.helpers":NS(selector=None,entity_registry=NS(async_get=lambda h:NS(async_get=lambda eid:None))),"voluptuous":NS(),
          "homeassistant":NS(config_entries=NS(ConfigFlow=Flow,OptionsFlow=Flow))}
        with patch.dict(sys.modules,modules):
            from monitorfixture.monitor import Monitor
            states={}
            for key,value,unit in [("pv_1",3000,"W"),("ac_1",2800,"W"),("grid_power",2000,"W"),
              ("battery_power",0,"W"),("battery_soc",30,"%"),("forecast_remaining",3,"kWh"),
              ("ev_connected","on",None),("ev_power",0,"W"),("ev_energy",20,"kWh")]:
                states[key]=NS(state=str(value),attributes={"unit_of_measurement":unit},last_updated=now)
            hass=NS(states=NS(get=states.get,async_entity_ids=states.keys),services=NS(async_call=AsyncMock()))
            m=Monitor(hass,NS(entry_id="fixture",data={k:k for k in states}))
            await m.start()
            self.assertEqual(m.latest["mode"],"simulation")
            self.assertEqual(m.latest["command"]["ev_a"],8)
            self.assertEqual(events.async_track_time_interval.call_args.args[-1].total_seconds(),60)
            m.changed(None)
            self.assertEqual(events.async_call_later.call_args.args[1],2)
            states["ev_connected"].state="unavailable"
            await m.refresh_decisions(None)
            self.assertEqual(m.latest["events"][-1]["status"],"blocked")
            self.assertEqual(m.latest["events"][0]["status"],"simulated")
            states["grid_power"].state="unavailable"
            await m.refresh_decisions(None)
            self.assertTrue(m.latest["missing_inputs"])
            await m.tick()
            payload=m.archive.query(now.date().isoformat(),"latest")
            self.assertEqual(len(payload["samples"]),2)
            json.dumps(payload,allow_nan=False)
            await m.stop()
            hass.services.async_call.assert_not_called()
