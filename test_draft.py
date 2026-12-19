"""用实际生成的目录工程和变异样本检查几何、封装与可复用规划。"""
import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from connectors import COMPACT_FAMILIES, SIGNAL_ROLES
from draft import CACHE, DEFAULT, create_draft, check_draft, draft_files, validate_custom
from pcb_geometry import audit, read_board
from robopower import load


class DraftTest(unittest.TestCase):
    def setUp(self):
        CACHE.mkdir(exist_ok=True)
        temp=TemporaryDirectory(dir=CACHE)
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.spec=load(DEFAULT)

    def test_all_socket_patterns(self):
        for i,bits in enumerate(itertools.product([False,True],repeat=3)):
            config=load(DEFAULT)
            actual=[]
            for role,compact in zip(SIGNAL_ROLES,bits):
                if compact:
                    config["connector_plan"][role]["board_family"]=COMPACT_FAMILIES[role]
                    actual.append(SIGNAL_ROLES[role])
            folder=self.home/str(i)
            view=draft_files(folder,config)
            data=read_board(folder)
            self.assertEqual(sorted(actual),view["compact"])
            report=view["geometry"]
            self.assertTrue(report["passed"])
            self.assertFalse(report["native_drc"])
            self.assertEqual(report["pins"],118)
            self.assertEqual(report["connected_networks"],26)
            self.assertGreaterEqual(report["min_spacing_mm"],.20)
            self.assertEqual(report["assembly"]["warnings"],[])
            self.assertTrue(view["layout_check"]["passed"])
            self.assertTrue(view["layout_check"]["kelvin"]["independent"])
            self.assertEqual(report["corners"]["right_or_acute"],[])
            self.assertEqual(report["corners"]["acute_branches"],[])
            self.assertEqual(report["corners"]["violations"], [])
            self.assertEqual(report["corners"]["pad_entries"], [])
            self.assertGreater(report["corners"]["minimum_angle"], 108)
            self.assertTrue(all(i["angle"] > 90 for i in report["corners"]["junctions"]))
            self.assertLess(max(report["can"]["delta_mm"].values()),.25)
            self.assertLess(report["paths_mm"]["U2-9/R8-1"],8)
            self.assertLess(report["paths_mm"]["U2-8/R8-2"],10.5)
            self.assertLess(report["paths_mm"]["U2-1/Q1-2"],27)
            self.assertLess(report["paths_mm"]["U3-1/C9-1"],2.5)
            for ref in SIGNAL_ROLES.values():
                distance=data.pads[ref+"-2"][0]-data.pads[ref+"-1"][0]
                self.assertAlmostEqual(distance,2.5 if ref in actual else 5.08)
                self.assertEqual(ref in load(folder/"models.json"),ref not in actual)
            self.assertEqual(len(view["rows"]),47)
            self.assertEqual(sum(view["assembly"].values()),47)

    def test_open_and_short(self):
        d=self.home/"board"
        create_draft(d,self.spec)
        file,=(d/"project").rglob("*.epcb2")
        rows=file.read_text(encoding="utf-8").splitlines(keepends=True)
        import json
        idx=next(i for i,line in enumerate(rows) if line.startswith('{"type":"LINE"') and '"netName":"RAW"' in line)
        file.write_text("".join(rows[:idx]+rows[idx+1:]),encoding="utf-8")
        self.assertTrue(any("RAW 分成" in msg for msg in audit(d)["errors"]))
        with self.assertRaisesRegex(ValueError,"文件清单"):
            check_draft(d)
        head,val=rows[idx][:-2].split("||")
        data=json.loads(val)
        data["endX"]=17/.0254
        data["endY"]=42/.0254
        rows[idx]=head+"||"+json.dumps(data)+"|\n"
        file.write_text("".join(rows),encoding="utf-8")
        self.assertTrue(any("异网间距" in msg for msg in audit(d)["errors"]))

    def test_quad_candidates(self):
        dual = draft_files(self.home / "two", self.spec)
        quad = draft_files(self.home / "four", dict(self.spec, branches=4))
        a = {r["ref"]: r for r in dual["rows"]}
        b = {r["ref"]: r for r in quad["rows"]}
        self.assertEqual(set(b)-set(a), {"D7", "D8", "F3", "F4", "J5", "J6"})
        for ref, row in a.items():
            for key in ("item", "package", "method", "supplier_part", "manufacturer_part"):
                self.assertEqual(row[key], b[ref][key], (ref, key))
            self.assertEqual(dual["pins"][ref], quad["pins"][ref])
        for ref, old in (("J5", "J3"), ("J6", "J4"), ("D7", "D4"), ("D8", "D5")):
            self.assertEqual(b[ref]["evidence_ref"], old)
            self.assertEqual(b[ref]["supplier_part"], a[old]["supplier_part"])
        self.assertFalse((self.home / "four" / "models.json").exists())
        self.assertFalse(list((self.home / "four").rglob("*.epcb2")))

    def test_quad(self):
        d=self.home/"four"
        result=create_draft(d,dict(self.spec,branches=4))
        self.assertNotIn("svg",result)
        self.assertFalse(any(d.rglob("*.epcb2")))
        self.assertEqual(check_draft(d)["kind"],"schematic")
        self.assertEqual(len(result["pins"]),53)
        with self.assertRaises(FileExistsError):
            create_draft(d,self.spec)

    def test_planning(self):
        plan=dict(mode="plan",voltage=12,branches=3,supply_a=10,reserve_a=1,branch_dc_a=4)
        dest=self.home/"plan"
        view=create_draft(dest,plan)
        self.assertTrue(view["over"])
        self.assertEqual(view["equal_share_a"],3)
        self.assertFalse((dest/"project").exists())
        for change in (dict(branches=2.5),dict(reserve_a=10),dict(labels=["=1","b","c"]),dict(voltage=float("nan"))):
            with self.assertRaises(ValueError):
                validate_custom(dict(plan,**change))

    def test_bad_input_no_project(self):
        d=self.home/"bad"
        with self.assertRaises(ValueError):
            create_draft(d,dict(self.spec,voltage=32))
        self.assertFalse(d.exists())
        with self.assertRaises(ValueError):
            create_draft(d,dict(self.spec,assembly={"smt_refs":["F1"]}))
        self.assertFalse(d.exists())


if __name__=="__main__":
    unittest.main()
