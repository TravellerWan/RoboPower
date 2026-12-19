"""保护器件试算和误用回归，不对板卡做安全认证。"""
import unittest
from protection import screen, trips, thresholds, adc_window, startup, energy_screen


class TestProtection(unittest.TestCase):
    def setUp(self):
        self.data = dict(voltage=29.4, branches=2)

    def test_limits(self):
        v = thresholds()
        self.assertAlmostEqual(v["uv_off_v"]["nominal"],662/26,5)
        self.assertAlmostEqual(v["ov_off_v"]["nominal"],33.1,5)
        self.assertGreater(v["uv_off_v"]["low"],24.0)
        self.assertLess(v["uv_recover_v"]["high"],29.4)
        self.assertGreater(v["ov_off_v"]["low"],29.4)
        self.assertTrue(all(v[k]["low"] < v[k]["nominal"] < v[k]["high"] for k in v))
        self.assertAlmostEqual(trips()["forward_a"]["nominal"],6.25)
        self.assertAlmostEqual(trips()["forward_a"]["low"],.04/.00808,5)
        self.assertAlmostEqual(trips()["reverse_abs_a"]["nominal"],.375)
        self.assertGreater(trips()["vin12_vout0_only_a"]["high"],trips()["forward_a"]["high"])

    def test_uv(self):
        for v, state in ((20,"below_uv"), (24,"below_uv"), (26,"hysteresis_or_tolerance"),
                         (29.4,"within_start_window_at_input")):
            out = screen(dict(self.data,voltage=v))
            self.assertEqual(out["motor_state"],state)
            self.assertFalse(out["released"] or out["motor_operation_verified"] or out["motor_enable_default"])
            self.assertTrue(out["auxiliary"]["motor_switch_independent"])
            self.assertFalse(out["current_budget"]["hardware_current_limit_verified"])
        out = screen(dict(self.data,voltage=26, loads={"motor_path_drop_v":2.1}))
        self.assertEqual(out["motor_state"],"motor_terminal_below_24v")

    def test_derate_and_invalid(self):
        for n in (2,4):
            good = dict(self.data,branches=n,loads={"branch_peak_a":4.5/n})
            self.assertEqual(screen(good)["motor_peak_sum_a"],4.5)
            good["loads"]["branch_peak_a"] += .0001
            with self.assertRaisesRegex(ValueError,"评审线"):
                screen(good)
        for bad in ({"fault_a":False},{"external_cap_uf":-1},{"regen_j":float("nan")},
                    {"control_5v_a":1.001},{"branch_dc_a":2,"branch_peak_a":1.8},
                    {"peak_ms":float("inf")},{"branch_peak_ma":1},["invalid"]):
            with self.assertRaises(ValueError):
                screen(dict(self.data,loads=bad))

    def test_inrush_and_regeneration(self):
        self.assertLess(energy_screen(None, None)["nominal_storage_j"],.025)
        self.assertGreater(energy_screen(0,1.0)["min_ideal_total_uf"],8000)
        self.assertFalse(startup(None)["includes_external_data"])
        self.assertTrue(startup(0)["includes_external_data"])
        self.assertAlmostEqual(startup(1000)["capacitive_current_a"]["nominal"],1220.1*.035/47,5)
        self.assertFalse(energy_screen(500,0)["battery_charge_permitted"])
        self.assertGreater(adc_window(29.4)["high"],29.4/19)
        self.assertLess(adc_window(29.4)["low"],29.4/19)


if __name__=="__main__":
    unittest.main()
