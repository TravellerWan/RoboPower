from pathlib import Path
import unittest
from native_d3 import in_use,matches,drc_clear,summarize


class NativeTests(unittest.TestCase):
    def test_does_not_adopt_window(self):
        index=Path("test/project.eprj3")
        mine=dict(origin="cli",headless=False,path=str(index),sessionId=4)
        self.assertTrue(matches(mine,4,index))
        for change in (dict(origin="user"),dict(path=None),dict(headless=True),dict(headless=None),
                       dict(sessionId=1),dict(path="other.eprj3")):
            self.assertFalse(matches(dict(mine,**change),4,index))
        self.assertTrue(in_use([mine]))
        self.assertFalse(in_use([dict(mine,status="closed")]))
        self.assertTrue(in_use([dict(mine,origin="user")]))
        self.assertFalse(in_use([dict(mine,origin="user",path="")]))

    def test_check_full_status(self):
        self.assertFalse(drc_clear(dict(state="passed",totalCount=1)))
        self.assertFalse(drc_clear(dict(state="error",totalCount=0)))
        self.assertFalse(drc_clear(dict(state="passed",totalCount=0,failedItems=["error"])))
        self.assertFalse(drc_clear({}))
        self.assertTrue(drc_clear(dict(state="passed",totalCount=0,failedItems=[])))

    def test_check_netlist_and_copper(self):
        net="(\nA\nU1-1\n)\n"
        expected=dict(pins={"U1":["A"]})
        obj=dict(copper=dict(boundaries=2,fills=2,ratlines=0,more=False),sch_net=net,pcb_net=net,
                 sch_drc=[],pcb_drc=dict(state="passed",totalCount=0),models={"U1":"found"})
        self.assertTrue(summarize(obj,expected,1,2)["passed"])
        for bad in (dict(sch_drc=["test"]),dict(pcb_net=""),dict(models={}),
                    dict(copper=dict(obj["copper"],more=True)),dict(copper=dict(obj["copper"],ratlines=1))):
            self.assertFalse(summarize(dict(obj,**bad),expected,1,2)["passed"])
        self.assertFalse(summarize(obj,expected,0,2)["passed"])
        self.assertFalse(summarize(obj,expected,1,1)["passed"])


if __name__=="__main__":
    unittest.main()
