import unittest

from backend.chart_region import detect_chart_region


class ChartRegionTests(unittest.TestCase):
    def test_estimates_supplied_full_browser_desktop_screenshot_roi(self):
        result = detect_chart_region(1920, 1080)
        self.assertTrue(result["detected"])
        region = result["region"]
        self.assertEqual(region["x"], 64)
        self.assertEqual(region["y"], 184)
        self.assertEqual(region["x"] + region["width"], 1276)
        self.assertAlmostEqual(region["x_right"], 1276 / 1920, places=5)
        self.assertEqual(region["y"] + region["height"], 867)
        self.assertAlmostEqual(region["y_bottom"], 867 / 1080, places=5)
        self.assertEqual(result["method"], "pocket_option_full_browser_layout_1920x1080_sample")
        self.assertFalse(result["ohlc_available"])
        self.assertIn("right_trade_panel", result["excluded_ui"])

    def test_estimates_second_chart_focused_screenshot_roi(self):
        result = detect_chart_region(1500, 952)
        self.assertTrue(result["detected"])
        region = result["region"]
        self.assertEqual(region["x"], 16)
        self.assertEqual(region["y"], 142)
        self.assertEqual(region["x"] + region["width"], 1412)
        self.assertAlmostEqual(region["x_right"], 1412 / 1500, places=5)
        self.assertEqual(region["y"] + region["height"], 922)
        self.assertAlmostEqual(region["y_bottom"], 922 / 952, places=5)
        self.assertEqual(result["method"], "pocket_option_chart_focused_layout_heuristic")
        self.assertFalse(result["ohlc_available"])

    def test_estimates_photographed_pocket_option_sample_roi(self):
        result = detect_chart_region(1280, 720)
        self.assertTrue(result["detected"])
        self.assertEqual(result["method"], "pocket_option_photographed_1280x720_sample")
        self.assertEqual(result["confidence"], 0.30)
        self.assertEqual(result["region"], {
            "x": 200,
            "y": 125,
            "width": 935,
            "height": 500,
            "x_left": 0.15625,
            "y_top": 0.17361,
            "x_right": 0.88672,
            "y_bottom": 0.86806,
        })
        self.assertFalse(result["ohlc_available"])
        self.assertIn("right_trade_panel", result["excluded_ui"])

    def test_rejects_unseen_desktop_resolution_with_matching_aspect_ratio(self):
        result = detect_chart_region(2560, 1440)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)

    def test_rejects_nearby_unseen_camera_photo_resolution(self):
        result = detect_chart_region(1280, 721)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)

    def test_rejects_small_screens_instead_of_guessing(self):
        result = detect_chart_region(640, 480)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)

    def test_rejects_portrait_layout(self):
        result = detect_chart_region(900, 1600)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])

    def test_rejects_unknown_landscape_geometry(self):
        result = detect_chart_region(1366, 768)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])

    def test_rejects_non_integer_dimensions(self):
        with self.assertRaises(ValueError):
            detect_chart_region(1920.5, 1080)

    def test_rejects_boolean_dimensions(self):
        with self.assertRaises(ValueError):
            detect_chart_region(True, 1080)


if __name__ == "__main__":
    unittest.main()
