import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

resolve = runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/smartems/sources.py"))["resolve"]


class Sources(TestCase):
    def setUp(self):
        self.ids = ["sensor.wall_connector_1_"+k for k in ("puissance","energie_importee","session","etat_evse","etat_evcc")]
        self.none = lambda _:None

    def test_single(self):
        result = resolve(self.ids,{},self.none)
        self.assertEqual(result["ev_power"],self.ids[0])
        self.assertEqual(result["ev_energy"],self.ids[1])
        self.assertEqual(result["ev_connected"],self.ids[4])

    def test_ambiguous(self):
        both = self.ids+[k.replace("_1_","_2_") for k in self.ids]
        self.assertEqual(resolve(both,{},self.none),{})
        selected = resolve(both,{"ev_power":self.ids[0]},self.none)
        self.assertEqual(selected["ev_energy"],self.ids[1])
        self.assertNotIn("ev_power",selected)

    def test_huawei(self):
        ids=["number.storage_end_of_discharge_soc","switch.storage_charge_from_grid"]
        self.assertEqual(resolve(ids,{"battery_soc":"sensor.storage_state_of_capacity"},self.none),
                         {"soc_floor":ids[0],"grid_enabled":ids[1]})

    def test_registry(self):
        registry = {"sensor.soc":SimpleNamespace(device_id="a"),
                    "number.custom":SimpleNamespace(device_id="a",translation_key="end_of_charge_soc"),
                    "number.other":SimpleNamespace(device_id="b",translation_key="end_of_charge_soc")}
        self.assertEqual(resolve(registry,{"battery_soc":"sensor.soc"},registry.get),{"soc_ceiling":"number.custom"})
