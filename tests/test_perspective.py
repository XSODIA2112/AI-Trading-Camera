import unittest
from io import BytesIO

from PIL import Image, ImageDraw

from backend.perspective import rectify_chart_perspective


def make_tilted_chart_panel():
    image = Image.new("RGB", (1000, 700), (18, 20, 24))
    draw = ImageDraw.Draw(image)
    corners = [(100, 80), (900, 130), (850, 620), (150, 570)]
    draw.polygon(corners, fill=(35, 39, 45), outline=(230, 230, 230), width=10)
    for fraction in (0.2, 0.4, 0.6, 0.8):
        left = (100 + (150 - 100) * fraction, 80 + (570 - 80) * fraction)
        right = (900 + (850 - 900) * fraction, 130 + (620 - 130) * fraction)
        draw.line((left, right), fill=(115, 120, 128), width=3)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class PerspectiveCorrectionTests(unittest.TestCase):
    def test_rectifies_clear_tilted_landscape_panel(self):
        result = rectify_chart_perspective(make_tilted_chart_panel())
        self.assertTrue(result["detected"], result["reason"])
        self.assertEqual(
            result["method"],
            "opencv_convex_quadrilateral_perspective_transform",
        )
        self.assertGreaterEqual(result["confidence"], 0.68)
        self.assertEqual(len(result["corners"]), 4)
        self.assertIsInstance(result["image_bytes"], bytes)
        corrected = Image.open(BytesIO(result["image_bytes"]))
        self.assertGreater(corrected.width, corrected.height)
        self.assertGreaterEqual(corrected.width, 700)
        self.assertGreaterEqual(corrected.height, 400)

    def test_blank_image_fails_closed(self):
        image = Image.new("RGB", (1000, 700), (25, 25, 25))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        result = rectify_chart_perspective(buffer.getvalue())
        self.assertFalse(result["detected"])
        self.assertIsNone(result["image_bytes"])
        self.assertEqual(result["confidence"], 0.0)


if __name__ == "__main__":
    unittest.main()
