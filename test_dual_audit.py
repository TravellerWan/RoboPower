import unittest
from dual_audit import CONTRACT, audit_pair


def sample():
    return "".join("(\r\n"+net+"\r\n"+"\r\n".join(pin+" Passive" for pin in group.split())+
                   "\r\n)\r\n" for net,group in CONTRACT.items())


class TestDualAudit(unittest.TestCase):
    def test_baseline(self):
        result = audit_pair(sample(),sample())
        self.assertTrue(result["passed"])
        self.assertEqual((result["net_count"],result["pin_count"]),(14,62))
        self.assertFalse(result["hardware_released"])

    def test_common_error(self):
        for left,right in (("J3-3","J3-4"),("J2-1","J2-2"),("J8-1","J7-1"),
                           ("Q1-2","Q1-3"),("F1-1","F1-2"),("D1-1","D1-2"),
                           ("J1-1","J1-2"),("F0-1","F0-2"),("R2-1","R2-2")):
            with self.subTest(left=left,right=right):
                wrong=sample().replace(left,"TEMP").replace(right,left).replace("TEMP",right)
                result=audit_pair(wrong,wrong)
                self.assertFalse(result["passed"])
                self.assertTrue(all(len(item["errors"])==2 for item in result["files"].values()))

    def test_incomplete_or_duplicate(self):
        for wrong in (sample()+"(\nRAW\nJ1-1\n)\n", sample()+"(\nEXTRA\nJ8-1\n)\n",
                      sample().replace("D3-3 Passive",""),sample().rstrip()[:-1],""):
            result=audit_pair(sample(),wrong)
            self.assertFalse(result["passed"])
            self.assertFalse(result["files"]["sch_net"]["errors"])
            self.assertTrue(result["files"]["pcb_net"]["errors"])


if __name__ == "__main__":
    unittest.main()
