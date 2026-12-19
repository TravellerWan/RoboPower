"""可选几何工具的独立小样测试，基础命令不强制安装数值库。"""
import importlib.util
import unittest

HAS_COPPER=all(importlib.util.find_spec(k) for k in ("cv2","numpy"))
HAS_DC=HAS_COPPER and bool(importlib.util.find_spec("scipy"))


@unittest.skipUnless(HAS_COPPER,"需要 NumPy 和 OpenCV")
class GerberCase(unittest.TestCase):
    def test_hole_tools(self):
        from fabrication_audit import drill_table
        header=b"METRIC,LZ,0000.00000\nG90\nT01C1.0\nT01\n"
        hole,=drill_table(header+b"X25.29Y13.6G85X25.29Y12.2\nM30\n")
        self.assertEqual(hole.centre,(25.29,12.9))
        self.assertAlmostEqual(hole.slot,1.4)
        for bad in (b"X1Y1\nX1Y1",b"X1Y1G85X2Y1",b"G91",b"INCH"):
            with self.assertRaises(ValueError):
                drill_table(header+bad)

    def test_region_hole(self):
        from fabrication_audit import region_mask,np
        a=np.zeros((100,100),np.uint8)
        outline=[(0,0),(10,0),(10,10),(0,10),(0,0),(3,3),(3,7),(7,7),(7,3),(3,3),(0,0)]
        region_mask(a,outline,10)
        self.assertEqual(a.sum(),8400)
        self.assertFalse(a[50,50])

    def test_commands(self):
        from fabrication_audit import read_layer
        def image(body):
            return read_layer(("%FSLAX45Y45*%\n%MOMM*%\n%ADD10C,1.00*%\nG54D10*\n"+body+"\nM02*").encode(),12)
        a=image("G01X1000000Y1000000D02*\nG01X1500000Y1000000D01*")
        self.assertEqual(a[120,115:185].sum(),70)
        for bad in ("G91*","%LPC*%","G36*","G37*"):
            with self.assertRaises(ValueError):
                image(bad)


@unittest.skipUnless(HAS_DC,"需要 NumPy、OpenCV 和 SciPy")
class DCCase(unittest.TestCase):
    def test_uniform_strip(self):
        from dc_review import network,np
        # 宽 4、长 12 个方块，首末列各视为一个等势端子，预期三倍方阻。
        board=np.arange(4*13).reshape((1,4,13))
        board[:,:,0]=0
        board[:,:,-1]=12
        r=network(board,[],{"a":0,"b":12},{"a":2,"b":-2},.001)
        self.assertAlmostEqual(r["mV"]["b"],-6)
        self.assertAlmostEqual(r["power_w"],.012)
        with self.assertRaises(ValueError):
            network(board,[],{"a":0,"b":12},{"a":3,"b":-2},.001)
        board[:,:,6]=-1
        with self.assertRaises(ValueError):
            network(board,[],{"a":0,"b":12},{"a":2,"b":-2},.001)

    def test_barrel(self):
        from dc_review import network,np
        a=np.array([[[0,1]],[[2,3]]])
        r=network(a,[(1,3,.0005)],{"a":0,"b":2},{"a":1,"b":-1},.001)
        self.assertAlmostEqual(r["mV"]["b"],-2.5)


if __name__=="__main__":
    unittest.main()
