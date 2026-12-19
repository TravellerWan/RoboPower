"""负例刻意保持同网，检验普通网表检查无法识别的取样错误。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from draft import CACHE, draft_files, load, DEFAULT
from layout_audit import review_layout
from pcb_geometry import Copper, read_board


class KelvinChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CACHE.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=CACHE) as temp:
            folder = Path(temp) / "sample"
            draft_files(folder, load(DEFAULT))
            cls.source = read_board(folder)

    def setUp(self):
        self.board = deepcopy(self.source)

    def check(self):
        return review_layout(self.board)

    def test_real_routing(self):
        report = self.check()
        self.assertTrue(report["passed"], report["errors"])
        self.assertAlmostEqual(report["kelvin"]["area_mm2"], 16.69375, places=4)
        self.assertEqual(report["kelvin"]["parallel_mm"], 3.1)
        # 新版斜入盘的圆端按多边形离散化。严格保持原下限，并核对 1 µm 内的几何偏差。
        for path, target in zip(report["kelvin"]["paths"], (.8, .3), strict=True):
            self.assertGreaterEqual(path["outside_pad_gap_mm"], target)
            self.assertAlmostEqual(path["outside_pad_gap_mm"], target, delta=.001)
        self.assertEqual(report["ground_vias"], 18)
        self.assertFalse(report["kelvin"]["four_terminal_component"])

    def test_branch_same_net(self):
        self.board.pieces.append(Copper("load", "VBUS", 1, (52.75, 51.85), (54, 51.85), .4))
        r = self.check()
        self.assertFalse(r["passed"])
        self.assertFalse(r["kelvin"]["independent"])
        self.assertGreater(r["kelvin"]["paths"][1]["shared_area_mm2"], 0)

    def test_pickup_joins_power_at_middle(self):
        self.board.pieces.append(Copper("bad", "SENSE_P", 1, (47.75, 50.8), (47.1, 50.8), .115))
        self.assertFalse(self.check()["kelvin"]["independent"])

    def test_width_intrusion(self):
        line = next(x for x in self.board.pieces if x.kind == "track" and x.net == "SENSE_P" and x.b == (47.25, 54))
        line.radius = 1.8
        report = self.check()
        self.assertTrue(report["wide_entries"])
        self.assertFalse(report["kelvin"]["independent"])

    def test_sense_layer_change(self):
        next(x for x in self.board.pieces if x.kind == "track" and x.net == "SENSE_P" and x.radius < .15).layer = 2
        self.assertIn("取样", "".join(self.check()["errors"]))

    def test_via_over_pad_and_can(self):
        self.board.pieces.append(Copper("extra", "CAN_L", 12, (75.16, 73), (75.16, 73), .35, kind="via"))
        report = self.check()
        self.assertEqual(report["can_vias"], 1)
        self.assertTrue(report["via_in_pad"])

    def test_stub_and_passive_crossing(self):
        self.board.pieces.append(Copper("bad", "GND", 1, (56.1, 48), (56.1, 50), .1))
        report = self.check()
        self.assertTrue(report["open_ends"])
        self.assertGreater(len(report["passive_crossings"]), 0)


if __name__ == "__main__":
    unittest.main()
