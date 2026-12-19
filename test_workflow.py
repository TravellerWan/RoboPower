"""接口增量编辑及混装工艺回归。"""
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from production import build_production_report
from rev_d import FIXED, generate
from robopower import load, save
from connectors import connector_plan


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        cache = FIXED.parent / ".cache"
        cache.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=cache)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.spec = load(FIXED / "rev_d.json")

    def test_two_swaps_are_cumulative(self):
        self.spec["connector_plan"]["can_in"]["field_family"] = "KF128_3P_5.08_BOARD"
        spec_file = self.folder / "before.json"
        save(spec_file, self.spec)
        output = self.folder / "swap"
        subprocess.run([sys.executable, str(FIXED.parent / "connector_tool.py"), str(spec_file), str(output),
                        "--role", "motor", "--field-family", "KF128_4P_5.08_BOARD"], capture_output=True, check=True)
        result = load(output / "design_spec.json")["connector_plan"]
        self.assertEqual(result["can_in"], self.spec["connector_plan"]["can_in"])
        self.assertEqual(result["motor"]["board_family"], "KF128_4P_5.08_BOARD")
        self.assertEqual([item["role"] for item in load(output/"connector_change.json")["changes"]],["motor"])

    def test_four_port_and_hand_split(self):
        dest = self.folder / "quad"
        spec = dict(self.spec, branches=4, assembly={"profile":"hand_assembly", "smt_refs":["U2"]})
        design = generate(spec, load(FIXED / "harness.json"), dest)
        report = load(dest / "production_review.json")
        self.assertEqual(report["smt_refs"], ["U2"])
        self.assertIn("R1", report["hand_refs"])
        self.assertIn("J6", report["hand_refs"])
        self.assertIn("F4", report["external_refs"])
        self.assertEqual(53, sum(report["counts"].values()))
        self.assertEqual(report, build_production_report(dest))
        self.assertEqual(next(i["pins"] for i in design["connector_plan"]["rows"] if i["role"]=="adc"),
                         design["pins"]["J7"])

    def test_pin_order(self):
        from unittest.mock import patch
        from connectors import CONNECTOR_FAMILIES
        with patch.dict(CONNECTOR_FAMILIES["AMASS_XT30_2P2_FIELD"],
                        pins=("VCC","GND","CAN_H","CAN_L")), self.assertRaises(ValueError):
            connector_plan(self.spec)


if __name__ == "__main__":
    unittest.main()
