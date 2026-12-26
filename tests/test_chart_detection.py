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


class ChartDetectionTests(unittest.TestCase):
    def test_detects_colored_candle_like_regions(self):
        result = detect_chart(synthetic_chart())
        self.assertTrue(result["detected"])
        self.assertGreaterEqual(result["count"], 5)
        self.assertFalse(result["price_levels_available"])
        self.assertEqual(result["coordinate_system"], "normalized_image_pixels")
        self.assertEqual(len(result["visual_candles"]), result["count"])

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


if __name__ == "__main__":
    unittest.main()
