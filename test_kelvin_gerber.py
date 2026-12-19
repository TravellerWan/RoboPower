"""验证虚拟移除试验能区分正常的星形连接与焊盘之外偷偷连通的铜。"""
import unittest
import importlib.util


@unittest.skipUnless(importlib.util.find_spec("cv2"), "Gerber 试验需要 OpenCV")
class VirtualPadTest(unittest.TestCase):
    def test_example_from_real_copper(self):
        """用发布的无损铜图独立重算，避免在交互演示中只切换字样。"""
        import cv2
        import numpy as np
        from pathlib import Path
        import json
        from kelvin_fault import bridge_mask, LINE_MM, WIDTH_MM
        folder = Path(__file__).resolve().parent / "docs" / "validation"
        d = json.loads((folder/"d3k2_fault.json").read_text(encoding="utf8"))
        self.assertTrue(d["synthetic"])
        self.assertEqual(d["line_mm"], [list(p) for p in LINE_MM])
        self.assertEqual(d["width_mm"], WIDTH_MM)
        self.assertEqual([s["ppm"] for s in d["runs"]], [24, 32])
        for run in d["runs"]:
            self.assertEqual(run["normal"], run["restored"])
            self.assertFalse(run["normal"]["after_connected"])
            self.assertTrue(run["simulated"]["after_connected"])
        area = bridge_mask((61*32, 62*32), 32)[40*32:,36*32:][::-1]
        for cut in (0, 1):
            raw = (folder / f"d3k2_tap_{cut}.png").read_bytes()
            image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
            def color(code):
                return np.all(image == list(bytes.fromhex(code)[::-1]), axis=2)
            mask = color("297d70") | color("65edcf")
            self.assertFalse(np.any(area & ~(mask | color("0c2330"))))
            for add in (False, True):
                _, labels = cv2.connectedComponents((mask | (area & add)).astype("uint8"), connectivity=8)
                first, second = labels[431, 376], labels[223, 161]
                self.assertTrue(first and second)
                self.assertEqual(bool(first == second), not cut or add)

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
