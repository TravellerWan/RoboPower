"""Rev D2 连接器替换和生产工艺清单测试。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from connectors import connector_change_report, connector_plan
from production import build_production_report, write_production_files
from robopower import load
from rev_d import FIXED, generate


class TestD2Features(unittest.TestCase):
    def setUp(self):
        self.spec = load(FIXED / "rev_d.json")
        self.harness = load(FIXED / "harness.json")
        (FIXED.parent / ".cache").mkdir(exist_ok=True)

    def test_actual_interface_plan(self):
        plan = connector_plan(self.spec)
        self.assertEqual(plan["roles"]["battery"]["field_family"], "XT60_FIELD")
        self.assertEqual(plan["roles"]["motor"]["field_family"], "AMASS_XT30_2P2_FIELD")
        self.assertEqual(plan["roles"]["can_in"]["field_family"], "JST_XH_3P_2.5_LOCK")
        self.assertTrue(all(row["no_dupont"] for row in plan["rows"]
                            if row["role"] in {"battery", "motor", "can_in", "brake"}))

    def test_connector_swap_keeps_logic(self):
        old = connector_plan(self.spec)
        new = connector_plan(dict(self.spec, connector_plan={
            "motor": {"board_family": "KF128_4P_5.08_BOARD", "field_family": "KF128_4P_5.08_BOARD"}
        }))
        change = connector_change_report(old, new)
        self.assertTrue(change["changed"])
        item = next(x for x in change["changes"] if x["role"] == "motor")
        self.assertEqual(item["logical_pin_order"], ["VCC", "GND", "CAN_L", "CAN_H"])
        self.assertTrue(item["requires_manual_review"])

    def test_dupont_rejected_for_power(self):
        bad = dict(self.spec, connector_plan={
            "motor": {"board_family": "DUPONT_2P54", "field_family": "DUPONT_2P54"}
        })
        with self.assertRaises(ValueError):
            connector_plan(bad)

    def test_production_files(self):
        with TemporaryDirectory(dir=FIXED.parent / ".cache") as temp:
            folder = Path(temp) / "d"
            generate(self.spec, self.harness, folder)
            report = build_production_report(folder)
            write_production_files(folder, report)
            self.assertEqual(report["profile"], "jlc_smt_mixed")
            self.assertIn("R1", report["smt_refs"])
            self.assertIn("Q1", report["hand_refs"])
            self.assertIn("J1", report["external_refs"])
            for name in ("production_review.csv", "smt_bom.csv", "hand_assembly.csv", "external_harness.csv"):
                self.assertTrue((folder / name).exists())

    def test_production_override(self):
        with TemporaryDirectory(dir=FIXED.parent / ".cache") as temp:
            folder = Path(temp) / "d"
            spec = dict(self.spec, assembly={"manual_refs": ["R1"], "smt_refs": ["Q1"]})
            generate(spec, self.harness, folder)
            report = build_production_report(folder)
            rows = {row["ref"]: row["method"] for row in report["rows"]}
            self.assertEqual(rows["R1"], "hand_override")
            self.assertEqual(rows["Q1"], "jlc_smt_override")


if __name__ == "__main__":
    unittest.main()
