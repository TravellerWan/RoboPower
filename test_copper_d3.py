"""将漏铺、孤岛、泪滴悬空与错误单位作为负例。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from shapely import box
from shapely.geometry.polygon import orient
from copper_d3 import audit_copper, install_copper, encode, FILL_UNIT
from draft import CACHE,DEFAULT,create_draft
from pcb_geometry import read_board, Board, Copper
from robopower import load
from routing_rules import corner_audit


class D3CopperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CACHE.mkdir(exist_ok=True)
        cls.temp = TemporaryDirectory(dir=CACHE)
        cls.addClassCleanup(cls.temp.cleanup)
        cls.folder = Path(cls.temp.name)/"case"
        cls.view=create_draft(cls.folder,load(DEFAULT))
        cls.source=read_board(cls.folder)

    def setUp(self):
        self.board = deepcopy(self.source)

    def test_actual_objects(self):
        metrics = audit_copper(self.board)
        self.assertEqual(metrics["teardrops"],sum(metrics["by_target"].values()))
        self.assertGreater(metrics["by_target"]["via"],0)
        self.assertGreater(metrics["by_target"]["pad"],50)
        self.assertGreater(metrics["min_drop_gap_mm"],.2)
        self.assertGreater(metrics["layers"]["L2"]["percent"],80)
        self.assertEqual(metrics["layers"]["L2"]["can_uncovered_mm2"],0)
        for key in ["L1","L2"]:
            self.assertEqual(metrics["layers"][key]["isolated"],0)
            self.assertGreater(metrics["layers"][key]["min_gap_mm"],.3)
            self.assertEqual(metrics["layers"][key]["radial_expansion_mm"],.125)
            self.assertGreater(metrics["layers"][key]["boundary_gap_mm"],.42)
        self.assertEqual(self.view["geometry"]["copper"],metrics)
        segs = {p.native_id:p for p in self.board.pieces}
        self.assertFalse(any(segs[t["refs"][1]].name.startswith(("R8-","U2-","U3-"))
                             for t in self.board.teardrops.values()))
        with self.assertRaisesRegex(ValueError,"仅接受"):
            install_copper(self.folder)

    def test_svg_matches_board(self):
        for file in ["board","top","bottom"]:
            root=ET.parse(self.folder/(file+".svg")).getroot()
            classes=[e.get("class","") for e in root.iter()]
            self.assertEqual(sum(s.startswith("drop ") for s in classes),len(self.board.teardrops))
            self.assertEqual(sum(s.startswith("plane ") for s in classes),2)
            self.assertEqual(sum(s=="part" for s in classes),len(self.board.components))

    def test_missing_or_stale_teardrop(self):
        first=next(iter(self.board.teardrops))
        self.board.teardrops[first]["refs"][0]="bogus"
        with self.assertRaisesRegex(ValueError,"不存在"):
            audit_copper(self.board)
        del self.board.teardrops[first]
        with self.assertRaisesRegex(ValueError,"缺失"):
            audit_copper(self.board)

    def test_native_fill_expands_by_half_fineness(self):
        from unittest.mock import patch
        from copper_d3 import build_fills,objects
        with patch("copper_d3.FILL_GAP",.195):
            fills=build_fills(self.board,objects(self.board))
        self.board.fills={k:v[1]["pourFill"] for k,v in fills.items()}
        with self.assertRaisesRegex(ValueError,"间距不足"):
            audit_copper(self.board)

    def test_wrong_net(self):
        next(iter(self.board.teardrops.values()))["netName"]="BAD"
        with self.assertRaisesRegex(ValueError,"网络"):
            audit_copper(self.board)

    def test_fill_missing(self):
        self.board.fills.popitem()
        with self.assertRaisesRegex(ValueError,"双层"):
            audit_copper(self.board)

    def test_orphan_island(self):
        p=orient(box(102,11,105,14),-1)
        next(iter(self.board.fills.values())).append(dict(
            fill=True,strokeWidth=0,path=[encode(p.exterior.coords,FILL_UNIT)],id="bad"))
        with self.assertRaisesRegex(ValueError,"悬浮"):
            audit_copper(self.board)

    def test_corrupt_scale_and_short(self):
        row=next(iter(self.board.fills.values()))[0]
        for scale in (.0254,.254):
            p=orient(box(1,1,119,81),-1)
            row["path"]=[encode(p.exterior.coords,scale)]
            with self.assertRaises(ValueError):
                audit_copper(self.board)

    def test_interior_crossing(self):
        # 交点没有端点，线段相交仍需报告。换层后互不构成拐点。
        first = Copper("main", "N", 1, (-3, 0), (3, 0), .3)
        second = Copper("tap", "N", 1, (0, -2), (0, 2), .2)
        b = Board(pieces=[first, second])
        self.assertEqual(corner_audit(b)["violations"][0]["angle"], 90)
        second.b = (3, 1)
        second.a = (-2, -4)
        self.assertEqual(corner_audit(b)["violations"][0]["angle"], 45)
        second.layer = 2
        self.assertFalse(corner_audit(b)["violations"])

    def test_at_via_and_on_straight_run(self):
        lines = [Copper("main", "N", 1, (-2, 0), (2, 0), .3),
                 Copper("tap", "N", 1, (0, 0), (0, 3), .2)]
        b = Board(pieces=lines)
        self.assertEqual(corner_audit(b)["violations"][0]["kind"], "branch")
        b.pieces.append(Copper("v", "N", 12, (0, 0), (0, 0), .45, kind="via"))
        self.assertEqual(corner_audit(b)["violations"][0]["kind"], "pad_or_via")
        b.pieces[0].b = (0, 0)
        b.pieces[0].a = (-2, -1)
        b.pieces.append(Copper("out", "N", 1, (0, 0), (2, -1), .3))
        self.assertFalse(corner_audit(b)["violations"])
        self.assertGreater(corner_audit(b)["minimum_angle"], 116)

    def test_turn_and_branch_are_distinct(self):
        def edge(a,b):
            return Copper("test","N",1,a,b,.3)
        board = Board(pieces=[edge((0,0),(1,0)),edge((1,0),(1,1))])
        self.assertEqual(corner_audit(board)["right_or_acute"][0]["angle"],90)
        board.pieces.append(edge((1,0),(2,0)))
        self.assertEqual(corner_audit(board)["right_or_acute"],[])
        self.assertEqual(len(corner_audit(board)["junctions"]),1)
        board.pieces.append(edge((1,0),(2,1)))
        self.assertEqual(corner_audit(board)["acute_branches"][0]["angle"],45)


if __name__=="__main__":
    unittest.main()
