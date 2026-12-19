import hashlib
from pathlib import Path
import tempfile
import unittest
from robopower import generate, load, validate
from power import requirements

ROOT = Path(__file__).resolve().parent


class TestPower(unittest.TestCase):
    def setUp(self):
        self.spec=load(ROOT/"examples/dual.json")
        self.harness=load(ROOT/"examples/harness.json")
        (ROOT/".cache").mkdir(exist_ok=True)

    def test_expansion(self):
        with tempfile.TemporaryDirectory(dir=ROOT/".cache") as work:
            a,b=Path(work)/"a",Path(work)/"b"
            first=generate(self.spec,self.harness,a)
            def hashes():
                return {p:hashlib.sha256(p.read_bytes()).hexdigest() for p in a.rglob("*") if p.is_file()}
            before=hashes()
            second=generate(dict(self.spec,branches=4),self.harness,b,a)
            self.assertEqual(before,hashes())
            self.assertEqual(second["wiring"][:8],first["wiring"])
            self.assertEqual(len(second["wiring"]),16)
            self.assertEqual(second["change"]["quantity"]["MOTOR_4P"],2)
            self.assertFalse(second["change"]["removed"])
            with self.assertRaises(FileExistsError):
                generate(self.spec,self.harness,a)
            self.assertEqual(before,hashes())

    def test_voltage(self):
        for volt in [19.9,29.41,48,None,float("nan")]:
            with self.assertRaises(ValueError):
                validate(dict(self.spec,voltage=volt),self.harness)
        for volt in [20,23.9,24,29.4]:
            spec=dict(self.spec,voltage=volt)
            validate(spec,self.harness)
            self.assertEqual(requirements(spec)["motor_voltage_in_range"],volt>=24)
            self.assertFalse(requirements(spec)["released"])

    def test_swap(self):
        with self.assertRaisesRegex(ValueError,"脚 3 预期 CAN_L.*脚 4 预期 CAN_H"):
            validate(dict(self.spec,pinout=["VCC","GND","CAN_H","CAN_L"]),self.harness)

    def test_material(self):
        self.assertIn("待核实",validate(dict(self.spec,capacitor={}),self.harness))
        self.spec["capacitor"]["rated_v"]=25
        with self.assertRaises(ValueError):
            validate(self.spec,self.harness)

    def test_load(self):
        with self.assertRaises(ValueError):
            requirements(dict(self.spec,loads={"control_5v_a":1.1}))
        self.assertEqual(requirements(dict(self.spec,loads={"branch_dc_a":6}))["motor_dc_sum_a"],12)

    def test_rails(self):
        with tempfile.TemporaryDirectory(dir=ROOT/".cache") as work:
            pins=generate(self.spec,self.harness,Path(work)/"test")["pins"]
            self.assertEqual(pins["Q1"],["GATE","FUSED","VBUS"])
            self.assertEqual(pins["U1"],["AUX_IN","GND","BUCK5"])
            self.assertEqual(pins["J8"],["CTRL5","GND"])
            self.assertEqual(pins["J3"],["PWR_1","GND","CAN_L","CAN_H"])
            self.assertEqual(pins["J7"],["VSENSE","GND"])


if __name__=="__main__":
    unittest.main()
