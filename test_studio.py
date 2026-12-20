"""用户操作回归。只使用本机回环接口和临时副本，测试不会开浏览器或嘉立创。"""
from copy import deepcopy
import csv
import http.client
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from zipfile import ZipFile

from studio import (CACHE,ROOT,DEFAULTS,LocalServer,case_spec,preview_data,
                    render_page,save_result,specification,template)
from draft import load,check_draft,validate_custom


class Parameters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CACHE.mkdir(exist_ok=True)

    def test_both_sides(self):
        spec=specification(dict(DEFAULTS,compact=["J7","J8"],motor="KF128_4P_5.08_BOARD",
                                can="KF128_3P_5.08_BOARD",manual=["C1"],loads={"branch_dc_a":1.5}))
        self.assertEqual(spec["connector_plan"]["motor"]["field_family"],"KF128_4P_5.08_BOARD")
        self.assertEqual(spec["connector_plan"]["control_5v"]["board_family"],"XH_CONTROL_5V_BOARD")
        self.assertEqual(spec["connector_plan"]["motor_io"]["board_family"],"TH_508_3P")
        self.assertEqual(spec["assembly"]["manual_refs"],["C1"])
        self.assertNotIn("assembly",specification(DEFAULTS))
        self.assertEqual(specification(DEFAULTS)["connector_plan"],case_spec("2","000")["connector_plan"])

    def test_reject_invalid(self):
        for change in [dict(mode="5"),dict(assembly_profile="bad"),dict(voltage=30),dict(compact=["J1"]),
                       dict(compact=["J8","J8"]),dict(smt=["Q1"]),dict(manual=["F1"]),
                       dict(manual=["J6"]),dict(manual=["C1"],smt=["C1"]),
                       dict(motor="DUPONT_2P54"),dict(can="DUPONT_2P54"),dict(profile="robot"),
                       dict(loads={"branch_dc_a":2.4}),dict(loads={"control_5v_a":.7}),
                       dict(loads={"branch_dc_a":float("nan")}),dict(mode="4",loads={"branch_dc_a":1.3}),
                       dict(pinout=["wrong"]),dict(path="test"),dict(installation={"other":True})]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                specification(dict(DEFAULTS,**change))
        for mode,bits in (("2","1111"),("1","000"),("2","1x1"),("2","0")):
            with self.assertRaises(ValueError):
                case_spec(mode,bits)

    def test_account_for_heterogeneous_loads(self):
        config=load(ROOT/"examples/mixed_robot.json")
        view=validate_custom(config)
        self.assertEqual(view["requested_a"],5)
        self.assertEqual(view["available_a"],6.5)
        self.assertEqual(view["channels"][2]["signal"],"RS-485")
        self.assertFalse(view["over"])
        with TemporaryDirectory(dir=CACHE) as temp:
            folder,result=save_result(config,Path(temp))
            self.assertEqual(check_draft(folder)["kind"],"plan")
            self.assertEqual(result["entry"],"wiring_plan.csv")
            with (folder/result["entry"]).open(encoding="utf-8-sig") as f:
                rows=list(csv.reader(f))
            self.assertEqual(rows[1][2],"2.2")
            self.assertEqual(rows[3][4],"RS-485")
            self.assertEqual(rows[4][4],"POWER")
        changed=deepcopy(config)
        changed["channels"][1]["current_a"]=5
        self.assertEqual(validate_custom(changed)["excess_a"],1.3)
        for ch in [None,[],[{"current_a":-1,"signal":"CAN"}]*4,[{"current_a":True,"signal":"CAN"}]*4,
                   [{"current_a":1,"signal":"SPI"}]*4,[{"current_a":3,"signal":"CAN","unknown":1}]*4]:
            with self.subTest(ch=ch),self.assertRaises(ValueError):
                validate_custom(dict(config,channels=ch))

    def test_wrong_terminal_estimate(self):
        with TemporaryDirectory(dir=CACHE) as temp:
            root=Path(temp)
            with self.assertRaisesRegex(ValueError,"断电"):
                save_result(dict(DEFAULTS,installation={"bus_off_ohm":120}),root)
            self.assertEqual(list(root.iterdir()),[])

    def test_protection_and_swap(self):
        with TemporaryDirectory(dir=CACHE) as temp:
            opts=dict(DEFAULTS,compact=["J7","J8","J10"],voltage=24.2,manual=["C1"],loads={"control_5v_a":.56})
            d,result=save_result(opts,Path(temp))
            self.assertEqual(check_draft(d)["kind"],"pcb")
            self.assertEqual(result["assembly"],{"smt":29,"hand":12,"external":6})
            self.assertIn("C1",load(d/"production_review.json")["hand_refs"])
            with (d/"wiring.csv").open(encoding="utf-8-sig", newline="") as stream:
                wiring = list(csv.DictReader(stream))
            j8 = [row for row in wiring if row["位号"] == "J8"]
            self.assertEqual([row["网络"] for row in j8], ["CTRL5", "GND"])
            self.assertIn("XH", j8[0]["线束要求"])
            self.assertEqual([row["网络"] for row in wiring if row["位号"] == "J3"],
                             ["PWR_1", "GND", "CAN_L", "CAN_H"])
            self.assertEqual(load(d/"hardware_review.json")["motor_state"],"below_uv")
            self.assertEqual(load(d/"geometry.json")["copper"]["layers"]["L2"]["can_uncovered_mm2"],0)
            self.assertFalse(load(d/"draft_manifest.json")["hardware_released"])

    def test_ui_input(self):
        source=render_page().decode()
        self.assertNotIn("/* DATA */",source)
        self.assertNotIn("/* SCRIPT */",source)
        self.assertIn('id="generate"',source)
        self.assertNotIn('src="http',source)
        self.assertIn("原生复核",source)
        self.assertNotIn("<svg",source.split('id="payload"')[1].split("</script>")[0])
        self.assertNotIn("svg",template("4","000"))
        self.assertEqual(template("2","000")["facts"]["copper"]["teardrops"],86)


class LocalService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CACHE.mkdir(exist_ok=True)
        cls.temp=TemporaryDirectory(dir=CACHE)
        cls.server=LocalServer(Path(cls.temp.name)/"jobs")
        cls.server.page=render_page(False,cls.server.nonce)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)
        cls.temp.cleanup()

    def send(self,path,data=None,**headers):
        conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=12)
        if data is not None:
            default={"Origin":self.server.origin,"X-Work-Key":self.server.nonce,"Content-Type":"application/json"}
            default.update(headers)
            conn.request("POST",path,json.dumps(data),headers=default)
        else:
            conn.request("GET",path,headers=headers)
        result=conn.getresponse()
        body=result.read()
        conn.close()
        return result.status,body

    def test_page_and_parameters(self):
        self.assertEqual(self.send("/")[0],200)
        self.assertEqual(self.send("/api/template",{"bits":"111","mode":"4"})[0],200)
        self.assertEqual(self.send("/api/template",{"bits":"001","mode":"0"})[0],422)
        self.assertEqual(self.send("/api/create",dict(DEFAULTS,voltage=45))[0],422)
        self.assertEqual(self.send("/api/create",DEFAULTS,Origin="https://example.invalid")[0],403)
        self.assertEqual(self.send("/api/open",{"key":"unset"})[0],422)
        self.assertEqual(self.send("/zip/unset")[0],404)

    def test_plan_via_service(self):
        code,data=self.send("/api/create",load(ROOT/"examples/mixed_robot.json"))
        result=json.loads(data)
        self.assertEqual(code,200,data)
        self.assertEqual(result["kind"],"plan")
        self.assertEqual(result["entry"],"wiring_plan.csv")
        self.assertIn("RS-485",(Path(result["folder"])/"wiring_plan.csv").read_text(encoding="utf-8-sig"))

    def test_round_trip(self):
        opts=dict(DEFAULTS,mode="4",compact=["J10"],manual=["R5"])
        code,body=self.send("/api/create",opts)
        self.assertEqual(code,200,body)
        result=json.loads(body)
        folder=Path(result["folder"])
        self.assertEqual(folder.parent,self.server.output)
        self.assertEqual(result["kind"],"schematic")
        self.assertEqual(check_draft(folder)["kind"],"schematic")
        link="/zip/"+result["key"]
        code,blob=self.send(link)
        self.assertEqual(code,200)
        with ZipFile(BytesIO(blob)) as z:
            self.assertIsNone(z.testzip())
            self.assertTrue(any(name.endswith(".eprj3") for name in z.namelist()))
            self.assertFalse(any(name.endswith(".epcb2") for name in z.namelist()))
            self.assertIn("R5",json.loads(z.read("production_review.json"))["hand_refs"])
        (folder/"changed.txt").write_text("changed",encoding="utf-8")
        self.assertEqual(self.send(link)[0],409)


if __name__=="__main__":
    unittest.main()
