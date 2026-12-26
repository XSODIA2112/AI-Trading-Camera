import unittest
from io import BytesIO

from PIL import Image, ImageDraw

from backend.chart_region_cv import detect_chart_region_from_image


def make_synthetic_chart():
    image = Image.new("RGB", (900, 600), (24, 27, 32))
    draw = ImageDraw.Draw(image)
    # Plot frame and evenly spaced horizontal grid lines.
    draw.rectangle((80, 100, 820, 500), outline=(190, 190, 190), width=3)
    for y in range(150, 500, 55):
        draw.line((82, y, 818, y), fill=(125, 130, 138), width=2)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class OpenCVChartRegionTests(unittest.TestCase):
    def test_detects_synthetic_plot_from_grid_and_vertical_structure(self):
        result = detect_chart_region_from_image(make_synthetic_chart())
        self.assertTrue(result["detected"], result["reason"])
        self.assertEqual(result["method"], "opencv_hough_grid_and_boundary_detection")
        self.assertGreaterEqual(result["confidence"], 0.68)
        self.assertGreaterEqual(result["gridline_count"], 5)
        self.assertGreaterEqual(result["vertical_support_count"], 2)
        region = result["region"]
        self.assertGreaterEqual(region["x"], 65)
        self.assertLessEqual(region["x"], 100)
        self.assertGreaterEqual(region["y"], 120)
        self.assertLessEqual(region["y"], 170)
        self.assertFalse(result["ohlc_available"])

    def test_blank_image_fails_closed(self):
        image = Image.new("RGB", (900, 600), (25, 25, 25))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        result = detect_chart_region_from_image(buffer.getvalue())
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)


if __name__ == "__main__":
    unittest.main()
