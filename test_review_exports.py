"""独立于编辑器的回归用例。仅使用小型构造数据。"""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from build_review import verify_document, verify_tables, verify_ipc, verify_gerber, build_release, check_mount_clearance
from copper import pour_records
from dual_audit import CONTRACT
from material_review import review_part


class TestMaterialAudit(unittest.TestCase):
    def setUp(self):
        self.model = {"Supplier Part":"C123", "Manufacturer Part":"demo",
                      "library_package":"C0805", "evidence":"容值:0.1uF;额定电压:100V;"}

    def test_capacitor_units_and_ratings(self):
        for value, expected in (("容值:100nF;额定电压:100V;", "candidate"),
                                ("容值:0.1μF;额定电压:100V;", "candidate"),
                                ("容值:1uF;额定电压:100V;", "conflict"),
                                ("容值:100nF;额定电压:50V;", "conflict"),
                                ("容值:100nF;", "unverified")):
            with self.subTest(value=value):
                self.model["evidence"] = value
                self.assertEqual(review_part("C1","100n_0805","C_0805",self.model)[0],expected)

    def test_resistor_and_footprint(self):
        entry=dict(self.model,library_package="R0805",evidence="阻值:180kΩ;精度:±1%;")
        self.assertEqual(review_part("R3","180k_1pct","R_0805",entry)[0],"candidate")
        entry["evidence"]="阻值:180kΩ;精度:±5%;"
        self.assertEqual(review_part("R3","180k_1pct","R_0805",entry)[0],"conflict")
        self.assertEqual(review_part("R3","180k_1pct","C_0805",entry)[0],"conflict")

    def test_no_purchase_from_reference_model(self):
        self.model["supplier_match"]=False
        self.assertEqual(review_part("C1","100n_0805","C_0805",self.model)[0],"unverified")
        self.assertEqual(review_part("F0","MAIN_DC_TBD","DC_LINK_EXT",{})[0],"external")


class TestFiles(unittest.TestCase):
    def test_poured_eof(self):
        row='{"type":"POURED","id":"[\\"POURED\\",\\"p\\"]"}||{"pourFill":[{"fill":true}]}'
        self.assertEqual(pour_records(row),pour_records(row+"|\n"))
        with self.assertRaises(ValueError):
            pour_records(row+"\n"+row)

    def test_incomplete_file_rejected(self):
        for kind,data in (("board_step",b"ISO-10303-21;"),("schematic",b"PNG"),("pcb",b"%PDF-1.4")):
            with self.assertRaises(ValueError):
                verify_document(kind,data)

    def test_ipc_mutation(self):
        lines=["P  VER   IPC-D-356A"]
        for net,pins in CONTRACT.items():
            for pin in pins.split():
                ref,number=pin.split("-")
                lines.append(f"317{net}   {ref}  -{number}   ")
        data=("\n".join(lines)+"\n999\n").encode()
        self.assertEqual(verify_ipc(data)["ipc_pins"],62)
        with self.assertRaises(ValueError):
            verify_ipc(data.replace(b"317CAN_H",b"317CAN_L",1))
        with self.assertRaises(ValueError):
            verify_ipc(data[:-4])

    def test_missing_gerber(self):
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as z:
            z.writestr("only.GTL",b"%MOMM*%G36*G37*M02*")
        with self.assertRaises(ValueError):
            verify_gerber(data.getvalue())

    def test_placement(self):
        bom=b"Designator,Comment,Quantity,Footprint,Manufacturer Part\nR1,47k,1,SMD_1206,R\n"
        xy=b"Designator,Footprint,Device,Layer,Rotation,Pins,Ref X,Ref Y\nR1,SMD_1206,47k,T,180,2,5mm,8mm\n"
        inputs=({"bom":{"47k":["R1"]},"pins":{"R1":["GATE","GND"]}},{"R1":[5,8]}, {"R1":{"Manufacturer Part":"R"}})
        self.assertEqual(verify_tables(bom,xy,*inputs)["placement_refs"],1)
        for field,wrong in [(b"5mm",b"6mm"),(b"180",b"0"),(b"1206",b"0805"),(b",2,",b",3,")]:
            with self.assertRaises(ValueError):
                verify_tables(bom,xy.replace(field,wrong),*inputs)
        with self.assertRaises(ValueError):
            verify_tables(bom.replace(b",R\n",b",Z\n"),xy,*inputs)

    def test_j4_screw_clearance(self):
        def fixture(shift):
            output=io.BytesIO()
            with zipfile.ZipFile(output,"w") as archive:
                vertices=[f"v {x+shift} {y} 9" for x in (88,92,98,105,109) for y in (68,72,77)]
                archive.writestr("check.obj",chr(10).join(vertices))
            return output.getvalue()
        self.assertEqual(check_mount_clearance(fixture(0))["j4_to_hole_center_mm"],6)
        with self.assertRaises(ValueError):
            check_mount_clearance(fixture(5))

    def test_no_overwrite(self):
        cache = Path(__file__).resolve().parent/".cache"
        cache.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            with patch("build_review.generate_c") as generate:
                with self.assertRaises(ValueError):
                    build_release(Path(folder))
                generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
