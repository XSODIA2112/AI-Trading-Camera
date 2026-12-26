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
        self.assertGreaterEqual(region["y"], 90)
        self.assertLessEqual(region["y"], 120)
        self.assertFalse(result["ohlc_available"])

    def test_blank_image_fails_closed(self):
        image = Image.new("RGB", (900, 600), (25, 25, 25))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        result = detect_chart_region_from_image(buffer.getvalue())
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)


    def test_rejects_horizontal_lines_without_vertical_boundaries(self):
        image = Image.new("RGB", (900, 600), (20, 22, 25))
        draw = ImageDraw.Draw(image)
        for y in range(120, 480, 55):
            draw.line((90, y, 810, y), fill=(180, 180, 180), width=2)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        result = detect_chart_region_from_image(buffer.getvalue())
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)


    def test_rejects_two_vertical_lines_on_only_one_side(self):
        image = Image.new("RGB", (900, 600), (20, 22, 25))
        draw = ImageDraw.Draw(image)
        for y in range(120, 480, 55):
            draw.line((90, y, 810, y), fill=(180, 180, 180), width=2)
        draw.line((90, 100, 90, 500), fill=(190, 190, 190), width=3)
        draw.line((105, 100, 105, 500), fill=(190, 190, 190), width=3)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        result = detect_chart_region_from_image(buffer.getvalue())
        self.assertFalse(result["detected"])
        self.assertIsNone(result["region"])
        self.assertEqual(result["confidence"], 0.0)

    def test_exif_orientation_is_applied_before_roi_coordinates(self):
        upright = Image.open(BytesIO(make_synthetic_chart())).convert("RGB")
        encoded = upright.transpose(Image.Transpose.ROTATE_90)
        exif = Image.Exif()
        exif[274] = 6  # Rotate encoded pixels 90 degrees clockwise for display.
        buffer = BytesIO()
        encoded.save(buffer, format="PNG", exif=exif)
        result = detect_chart_region_from_image(buffer.getvalue())
        self.assertTrue(result["detected"], result["reason"])
        region = result["region"]
        self.assertGreaterEqual(region["x"], 65)
        self.assertLessEqual(region["x"], 100)
        self.assertGreaterEqual(region["y"], 90)
        self.assertLessEqual(region["y"], 120)
        self.assertGreater(region["width"], region["height"])


if __name__ == "__main__":
    unittest.main()
