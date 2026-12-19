"""Rev D 模板、物料、接口和保护失效案例。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import board_d
from board_review import make_board
from build_review import hashes
from can_review import audit_can
from dual_audit import CONTRACT_D, audit_pair
from installation import installation
from parts_d import review
from protection import screen
from rev_d import FIXED, ROOT, generate, package_for
from robopower import load


def contract_text(connections):
    return "\n".join("(\n"+name+"\n"+"\n".join(terms.split())+"\n)" for name,terms in connections.items())


class DCase(unittest.TestCase):
    def setUp(self):
        (ROOT/".cache").mkdir(exist_ok=True)
        cache=TemporaryDirectory(dir=ROOT/".cache")
        self.addCleanup(cache.cleanup)
        self.work=Path(cache.name)
        self.spec=load(FIXED/"rev_d.json")
        self.base=load(FIXED/"harness.json")
        self.f407=load(FIXED/"f407_case.json")
        self.models=load(FIXED/"rev_d_models.json")

    def install(self,**kwargs):
        return installation(dict(self.spec,installation=kwargs),screen(self.spec))

    def test_pin_order(self):
        # 与器件数据手册顶视图逐个比对，不能只依赖同名网表。
        import json
        for ref,expected in (("U3",[(.95,1.2),(0,1.2),(-.95,1.2),(-.95,-1.2),(0,-1.2),(.95,-1.2)]),
                             ("U2",[(-1,-2.2),(-.5,-2.2),(0,-2.2),(.5,-2.2),(1,-2.2),
                                    (1,2.2),(.5,2.2),(0,2.2),(-.5,2.2),(-1,2.2)]),
                             ("D3",[(.95,1.1),(-.95,1.1),(0,-1.1)])):
            obj=package_for(ref,len(expected))
            pads=[json.loads(x.split("||")[1].strip()[:-1]) for x in obj.lines if '"type":"PAD"' in x]
            self.assertEqual([int(x["num"]) for x in pads],list(range(1,len(expected)+1)))
            self.assertEqual([(round(x["centerX"]*.0254,3),round(x["centerY"]*.0254,3))
                              for x in pads],expected)

    def test_aux_switch(self):
        aux=screen(self.spec)["auxiliary"]
        self.assertGreater(aux["switch_limit_a"]["low"],.6)
        self.assertLess(aux["switch_limit_a"]["high"],1)
        with self.assertRaisesRegex(ValueError,"0.60"):
            screen(dict(self.spec,loads={"control_5v_a":.601}))
        ref=dict(self.models["U3"])
        ref["Manufacturer Part"]="TPS2553DBVR"
        self.assertEqual(review("U3","TPS2553DBVR-1","SOT23_6_DBV",ref)[0],"conflict")

    def test_native_map(self):
        board=generate(self.spec,self.base,self.work/"d")
        self.assertEqual(len(board["pins"]),47)
        self.assertEqual(len(board["wiring"]),8)
        self.assertEqual(len(CONTRACT_D),26)
        pp={k+"-"+str(i):n for k,signals in board["pins"].items() for i,n in enumerate(signals,1)}
        self.assertEqual(len(pp),118)
        self.assertEqual({p:net for net,terms in CONTRACT_D.items() for p in terms.split()},pp)
        self.assertEqual(board["pins"]["U2"][3:5],["GND","GND"])
        self.assertEqual(board["pins"]["D6"],["AUX_IN","AUX_F"])
        self.assertEqual(board["pins"]["J2"],["CAN_H","CAN_L","GND"])
        self.assertEqual(board["pins"]["J10"],["EN_IN","FAULT_N","GND"])
        self.assertTrue((self.work/"d/rs02_harness.csv").exists())

    def test_independent_checks_catch_matching_errors(self):
        raw=contract_text(CONTRACT_D)
        self.assertTrue(audit_pair(raw,raw,"D")["passed"])
        for a,b in (("U2-8","U2-9"),("D6-1","D6-2"),("Q1-2","Q1-3"),("J4-3","J4-4"),
                    ("U2-4","U2-6"),("J10-1","J10-2"),("F0-1","F0-2"),("J7-1","J8-1")):
            mutated=raw.replace(a,"placeholder").replace(b,a).replace("placeholder",b)
            self.assertFalse(audit_pair(mutated,mutated,"D")["passed"])

    def test_quad(self):
        baseline=self.work/"a"
        first=generate(self.spec,self.base,baseline)
        before=hashes(baseline)
        change=generate(dict(self.spec,branches=4),self.base,self.work/"b",baseline)
        self.assertEqual(len(change["pins"]),53)
        self.assertEqual(len(change["wiring"]),16)
        self.assertEqual(len(change["review"]["installation"]["motor_harness"]),16)
        self.assertEqual(change["wiring"][:8],first["wiring"])
        self.assertEqual(change["change"]["quantity"]["CAN_ESD_36"],2)
        self.assertEqual(change["change"]["quantity"]["MOTOR_4P"],2)
        self.assertEqual(set(change["change"]["pin_changes"]),{"F3","F4","J5","J6","D7","D8"})
        self.assertEqual(hashes(baseline),before)
        with self.assertRaises(FileExistsError):
            generate(self.spec,self.base,baseline)
        with self.assertRaises(ValueError):
            board_d.generate_d(self.work/"c",dict(self.spec,branches=4))
        self.assertFalse((self.work/"c").exists())

    def test_dual_swap_and_nested_invalid(self):
        bad=["VCC","GND","CAN_H","CAN_L"]
        for spec,harness in ((dict(self.spec,pinout=bad),self.base),
                             (dict(self.spec,pinout=bad),{"MOTOR_4P":bad}),
                             (dict(self.spec,installation={"usb_vbus":True}),self.base)):
            with self.assertRaises(ValueError):
                generate(spec,harness,self.work/"bad")
            self.assertFalse((self.work/"bad").exists())

    def test_routes(self):
        d=self.work/"board"
        generate(self.spec,self.base,d)
        make_board(d,load(FIXED/"board_stack.json"),self.models,True,board_d)
        info=audit_can(d)
        self.assertEqual(info["total_vias"],0)
        self.assertLess(max(info["delta_mm"].values()),2.5)
        self.assertLess(info["delta_mm"]["J2_J4"],.5)
        file,=(d/"project").rglob("*.epcb2")
        rows=file.read_text(encoding="utf8").splitlines()
        index=next(i for i,row in enumerate(rows) if row.startswith('{"type":"LINE"') and '"netName":"CAN_H"' in row)
        rows.pop(index)
        file.write_text("\n".join(rows),encoding="utf8")
        with self.assertRaises(ValueError):
            audit_can(d)

    def test_f407(self):
        r=installation(self.f407,screen(self.f407))
        self.assertTrue(r["terminations"]["controller"])
        self.assertFalse(r["terminations"]["board"])
        self.assertEqual(r["termination_count_known"],2)
        self.assertFalse(r["physical_harness_checked"])
        self.assertEqual(r["motor_harness"][3][5],"CAN_H")
        self.assertNotIn("实测通过",str(r))
        default=self.install()
        self.assertEqual(default["controller"],"unknown")
        self.assertGreater(default["termination_count_unknown"],0)

    def test_termination_guards(self):
        data=self.f407["installation"]
        for patch in ({"jp1":True},{"terminations":{"controller":False}},{"stubs_m":{"J3":.31}},
                      {"can_ends":["controller","J3"]},{"can_ends":["J4","J4"]},
                      {"can_ends":["J6","J4"]},{"stubs_m":{"J4":.01}},{"usb_vbus":True},
                      {"bus_off_ohm":40},{"bus_off_ohm":120},{"jp1":1},{"jp11":False},
                      {"stubs_m":{"J9":.1}},{"stubs_m":{"J4":float("nan")}}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                self.install(**dict(data,**patch))
        self.assertFalse(self.install(**data,bus_off_ohm=60)["controller_verified"])

    def test_fuse_guard(self):
        good=self.install(fuse_ambient_c=40,prospective_a={"F0":200})
        self.assertIsNone(good["fuses"]["positions"]["F1"]["fault_case_a"])
        self.assertEqual(good["fuses"]["positions"]["F1"]["typical_hot_limit_a"],2.4)
        self.assertFalse(good["fuses"]["peak_and_selectivity_verified"])
        for bad in ({"prospective_a":{"F0":1000}},{"prospective_a":{"F1":5000}},
                    {"prospective_a":{"F7":1500}},{"prospective_a":{"F3":4}},
                    {"fuse_ambient_c":60},{"fuse_ambient_c":True}):
            with self.assertRaises(ValueError):
                self.install(**bad)

    def test_complete_bom(self):
        design=generate(self.spec,self.base,self.work/"d")
        for name,refs in design["bom"].items():
            for ref in refs:
                fp=package_for(ref,len(design["pins"][ref])).title
                status,desc=review(ref,name,fp,self.models.get(ref,{}))
                expected=("external" if ref not in self.models else
                          "candidate" if ref[0] in "RCJ" else "manual")
                self.assertEqual(status,expected,(ref,desc))

    def test_ambiguous_parts(self):
        for ref,name,fp,k,v in (
            ("R8","8mR_1pct_2W","R_2512","8mΩ","8Ω"),
            ("R8","8mR_1pct_2W","R_2512","2W","1W"),
            ("R8","8mR_1pct_2W","R_2512","±1%","±5%"),
            ("J3","MOTOR_4P","TH_508_4P","5.08mm","5mm"),
            ("J3","MOTOR_4P","TH_508_4P","15A","1A"),
            ("D1","TVS_33V_BI","SMCJ","双向","单向"),
            ("D2","SMCJ33A_KA","SMCJ","单向","双向"),
            ("C3","4u7_100V","C_1210","100V","50V"),
            ("C3","4u7_100V","C_1210","X7R","X5R"),
            ("C7","47n_100V","C_0805","47nF","47uF"),
            ("C5","10n_50V","C_0805","10nF","10nF;容值:100nF")):
            with self.subTest(ref=ref,k=k,v=v):
                part=deepcopy(self.models[ref])
                self.assertIn(k,part["evidence"])
                part["evidence"]=part["evidence"].replace(k,v)
                self.assertEqual(review(ref,name,fp,part)[0],"conflict")
        self.assertEqual(review("C3","4u7_100V","C_1210",dict(self.models["C3"],evidence=""))[0],"unverified")
        other=deepcopy(self.models["U2"])
        other["Manufacturer Part"]="LTC4368IMS-1#TRPBF"
        self.assertEqual(review("U2","LTC4368IMS-2","MSOP10_050",other)[0],"conflict")


if __name__=="__main__":
    unittest.main()
