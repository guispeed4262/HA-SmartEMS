"""Run with python tests/test_smartems_ev72.py, without a running HA."""
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

pkg = ModuleType("ems_fixture")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/smartems")]
with patch.dict(sys.modules, {"ems_fixture": pkg,
        "homeassistant.helpers.storage": SimpleNamespace(Store=None),
        "homeassistant.util": SimpleNamespace(dt=None)}):
    from ems_fixture.archive import Archive, ev_totals
    from ems_fixture.ems_simulation import recommendations
    from ems_fixture.ev_history import ev_finance


def row(t, n):
    return dict(time="2026-01-02T00:"+t+":00+00:00", ev_energy=n, ev_power=2000,
                grid=-500, battery=-500, pv_dc=1000, soc=50, tariff=.2,
                reimbursement=.4, period="peak", decision="native")


class EV(unittest.TestCase):
    def setUp(self):
        self.m = SimpleNamespace(config=dict(capacity=7, minimum_soc=5, ev_power="sensor.ev",
            max_discharge_kw=3.5), number=lambda key, units: 2000,
            state=lambda key: SimpleNamespace(state="on") if key=="ev_connected" else None)

    def test_mix(self):
        d = ev_finance([row("00",0), row("01",1)])
        self.assertEqual((d["solar"],d["battery"],d["peak"],d["reimbursement"]),(.5,.25,.25,.4))
        self.assertIsNone(d["net_gain"])

    def test_gap_and_reset(self):
        self.assertEqual(ev_finance([row("00",2),row("01",0),row("06",3)])["energy"],0)

    def test_midnight(self):
        a = row("59",0)
        a["time"] = "2026-01-01T23:59:00+00:00"
        self.assertEqual(ev_totals(dict(ev_previous=a,samples=[row("00",1)]))["energy"],1)

    def test_tariff(self):
        result = ev_finance([row("00",0),dict(row("01",1),period="offpeak")])
        self.assertEqual(result["unattributed_kwh"],1)

    def test_delay(self):
        for t,grid,status in [("00",5000,"simulated"),("01",-3000,"blocked"),("03",-3000,"simulated")]:
            e = recommendations(self.m,dict(row(t,0),grid=grid),2)[-1]
            self.assertEqual(e["status"],status)
            self.assertEqual(e["target"],3700 if t=="00" else 0)

    def test_missing(self):
        events = recommendations(self.m,dict(row("00",0),decision="insufficient_data",
                                    missing_inputs=["SOC"]),None)
        self.assertTrue(all(e["status"]=="blocked" for e in events))

    def test_periods(self):
        a = Archive.__new__(Archive)
        a.days = {d:dict(samples=[],forecasts={},ev_finance=dict(energy=n,sessions=[dict(start=d)]))
                  for d,n in [("2026-01-01",2),("2026-02-01",1),("2026-02-03",8)]}
        d = a.query("2026-02-02","latest")
        self.assertEqual(len(d["ev_sessions"]),2)
        self.assertEqual(d["ev_periods"]["year"]["energy"],3)
        self.assertEqual(d["ev_periods"]["month"]["energy"],1)


if __name__ == "__main__":
    unittest.main()
