import io
import unittest

from PIL import Image, ImageDraw

from backend.chart_detection import detect_chart


def synthetic_chart():
    image = Image.new("RGB", (320, 180), (20, 24, 32))
    draw = ImageDraw.Draw(image)
    for index in range(10):
        x = 35 + index * 24
        color = (30, 190, 120) if index % 2 == 0 else (225, 70, 75)
        top = 45 + (index % 3) * 8
        bottom = top + 28
        draw.line((x + 4, top - 8, x + 4, bottom + 8), fill=color, width=2)
        draw.rectangle((x, top, x + 8, bottom), fill=color)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def synthetic_chart_with_outside_ui():
    image = Image.new("RGB", (500, 300), (20, 24, 32))
    draw = ImageDraw.Draw(image)
    # Ten candles inside the ROI.
    for index in range(10):
        x = 90 + index * 24
        color = (30, 190, 120) if index % 2 == 0 else (225, 70, 75)
        top = 90 + (index % 3) * 5
        bottom = top + 25
        draw.line((x + 4, top - 8, x + 4, bottom + 8), fill=color, width=2)
        draw.rectangle((x, top, x + 8, bottom), fill=color)
    # UI-like candle-shaped colored items outside the ROI must be ignored.
    for index in range(6):
        x = 5 + index * 8
        color = (30, 190, 120) if index % 2 == 0 else (225, 70, 75)
        draw.line((x + 2, 90, x + 2, 135), fill=color, width=2)
        draw.rectangle((x, 100, x + 4, 125), fill=color)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class ChartDetectionTests(unittest.TestCase):
    def test_detects_colored_candle_like_regions(self):
        result = detect_chart(synthetic_chart())
        self.assertTrue(result["detected"])
        self.assertGreaterEqual(result["count"], 5)
        self.assertFalse(result["price_levels_available"])
        self.assertFalse(result["ohlc_available"])
        self.assertEqual(result["coordinate_system"], "normalized_exif_oriented_image")
        self.assertEqual(len(result["visual_candles"]), result["count"])

    def test_reports_body_and_wick_geometry_separately(self):
        result = detect_chart(synthetic_chart())
        candle = result["visual_candles"][0]
        self.assertLess(candle["wick_top"], candle["body_top"])
        self.assertLess(candle["body_top"], candle["body_bottom"])
        self.assertLess(candle["body_bottom"], candle["wick_bottom"])
        self.assertLess(candle["x_left"], candle["x_right"])
        self.assertIn(candle["direction_color"], {"bullish", "bearish"})

    def test_exif_rotation_is_applied_before_pixel_detection(self):
        image = Image.open(io.BytesIO(synthetic_chart()))
        exif = Image.Exif()
        exif[274] = 3  # 180-degree rotation preserves candle geometry.
        output = io.BytesIO()
        image.save(output, format="JPEG", exif=exif, quality=100)
        result = detect_chart(output.getvalue())
        self.assertTrue(result["detected"])
        self.assertGreaterEqual(result["count"], 5)
        self.assertEqual(result["coordinate_system"], "normalized_exif_oriented_image")

    def test_wide_buy_sell_style_controls_are_not_counted_as_candles(self):
        image = Image.new("RGB", (320, 180), (20, 24, 32))
        draw = ImageDraw.Draw(image)
        draw.rectangle((250, 35, 305, 85), fill=(30, 190, 120))
        draw.rectangle((250, 100, 305, 155), fill=(225, 70, 75))
        output = io.BytesIO()
        image.save(output, format="PNG")
        result = detect_chart(output.getvalue())
        self.assertFalse(result["detected"])
        self.assertEqual(result["count"], 0)

    def test_rejects_tall_narrow_sentiment_meter_as_candle(self):
        image = Image.new("RGB", (320, 180), (20, 24, 32))
        draw = ImageDraw.Draw(image)
        draw.rectangle((280, 20, 287, 155), fill=(30, 190, 120))
        output = io.BytesIO()
        image.save(output, format="PNG")
        result = detect_chart(output.getvalue())
        self.assertFalse(result["detected"])
        self.assertEqual(result["count"], 0)

    def test_rejects_plain_image_as_chart(self):
        image = Image.new("RGB", (320, 180), (25, 25, 25))
        output = io.BytesIO()
        image.save(output, format="PNG")
        result = detect_chart(output.getvalue())
        self.assertFalse(result["detected"])
        self.assertEqual(result["count"], 0)

    def test_rejects_too_small_image(self):
        image = Image.new("RGB", (50, 50), (25, 25, 25))
        output = io.BytesIO()
        image.save(output, format="PNG")
        result = detect_chart(output.getvalue())
        self.assertFalse(result["detected"])
        self.assertEqual(result["count"], 0)

    def test_only_detects_candles_inside_roi(self):
        roi = {"x": 60, "y": 50, "width": 360, "height": 210}
        result = detect_chart(synthetic_chart_with_outside_ui(), roi=roi, require_roi=True)
        self.assertTrue(result["roi_applied"])
        self.assertTrue(result["detected"])
        self.assertEqual(result["count"], 10)
        self.assertTrue(all(candle["x_left"] >= 0.18 for candle in result["visual_candles"]))
        self.assertTrue(all(candle["x_right"] <= 0.84 for candle in result["visual_candles"]))

    def test_roi_candle_coordinates_map_to_original_screenshot(self):
        roi = {"x": 60, "y": 50, "width": 360, "height": 210}
        result = detect_chart(synthetic_chart_with_outside_ui(), roi=roi, require_roi=True)
        first = result["visual_candles"][0]
        self.assertAlmostEqual(first["x_left"], 0.18, delta=0.02)
        self.assertGreater(first["wick_top"], 0.20)
        self.assertLess(first["wick_bottom"], 0.60)

    def test_roi_coordinates_use_exif_oriented_dimensions(self):
        source = Image.open(io.BytesIO(synthetic_chart()))
        exif = Image.Exif()
        exif[274] = 6
        output = io.BytesIO()
        source.save(output, format="JPEG", exif=exif, quality=100)
        # Upright dimensions after orientation 6 are 180x320, too narrow
        # for detection; the explicit ROI must fail closed rather than be
        # interpreted in the raw encoded coordinate system.
        result = detect_chart(output.getvalue(), roi={
            "x": 0, "y": 0, "width": 320, "height": 180
        }, require_roi=True)
        self.assertFalse(result["detected"])
        self.assertFalse(result["roi_applied"])

    def test_required_but_missing_roi_fails_closed(self):
        result = detect_chart(synthetic_chart(), require_roi=True)
        self.assertFalse(result["detected"])
        self.assertEqual(result["count"], 0)
        self.assertFalse(result["roi_applied"])

    def test_invalid_roi_fails_closed(self):
        result = detect_chart(
            synthetic_chart(), roi={"x": -1, "y": 0, "width": 500, "height": 100},
            require_roi=True
        )
        self.assertFalse(result["detected"])
        self.assertEqual(result["count"], 0)


if __name__ == "__main__":
    unittest.main()
