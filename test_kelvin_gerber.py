"""验证虚拟移除试验能区分正常的星形连接与焊盘之外偷偷连通的铜。"""
import unittest
import importlib.util


@unittest.skipUnless(importlib.util.find_spec("cv2"), "Gerber 试验需要 OpenCV")
class VirtualPadTest(unittest.TestCase):
    def test_bypass(self):
        import numpy as np
        from kelvin_gerber import cut_test
        mask = np.zeros((260, 260), dtype="uint8")
        mask[118:122, 58:180] = 1
        mask[103:137, 100:140] = 1
        args = ((6, 6), (2, 1.7), 20, ("test", 3, 6, 0), ("test", 8, 6, 0))
        healthy = cut_test(mask, *args)
        self.assertTrue(healthy["before_connected"])
        self.assertFalse(healthy["after_connected"])
        self.assertTrue(mask[120, 120])
        mask[80:120, 70:75] = 1
        mask[80:85, 70:155] = 1
        mask[80:120, 150:155] = 1
        self.assertTrue(cut_test(mask, *args)["after_connected"])


if __name__ == "__main__":
    unittest.main()
