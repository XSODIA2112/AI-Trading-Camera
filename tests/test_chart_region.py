import unittest

from backend.chart_region import detect_chart_region


class ChartRegionTests(unittest.TestCase):
    def test_estimates_supplied_pocket_option_desktop_screenshot_roi(self):
        result = detect_chart_region(1920, 1080)
        self.assertTrue(result["detected"])
        region = result["region"]
        self.assertEqual(region["x"], 64)
        self.assertEqual(region["y"], 184)
        self.assertEqual(region["x_right"], 1276)
        self.assertEqual(region["y_bottom"], 867)
        self.assertEqual(result["method"], "pocket_option_desktop_layout_heuristic")
        self.assertFalse(result["ohlc_available"])
        self.assertIn("right_trade_panel", result["excluded_ui"])

    def test_rejects_small_screens_instead_of_guessing(self):
        result = detect_chart_region(640, 480)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)

    def test_rejects_portrait_layout(self):
        result = detect_chart_region(900, 1600)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])

    def test_rejects_non_integer_dimensions(self):
        with self.assertRaises(ValueError):
            detect_chart_region(1920.5, 1080)


if __name__ == "__main__":
    unittest.main()
