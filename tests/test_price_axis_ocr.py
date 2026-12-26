import sys
import types
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from backend.price_axis_ocr import recognize_price_axis


def png_bytes():
    image = Image.new("RGB", (400, 300), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def ocr_data(tokens, tops=None, confidences=None):
    tops = tops or [10, 100, 190]
    confidences = confidences or [90, 88, 92]
    return {
        "text": tokens,
        "conf": [str(value) for value in confidences],
        "top": [str(value) for value in tops],
        "height": ["12"] * len(tokens),
    }


class PriceAxisOCRTests(unittest.TestCase):
    def fake_tesseract(self, data):
        module = types.ModuleType("pytesseract")
        module.Output = types.SimpleNamespace(DICT="dict")
        module.image_to_data = lambda *args, **kwargs: data
        return module

    def test_recognizes_and_calibrates_three_axis_ticks(self):
        fake = self.fake_tesseract(ocr_data(
            ["1.0780", "1.0760", "1.0740"]
        ))
        with patch.dict(sys.modules, {"pytesseract": fake}):
            result = recognize_price_axis(
                png_bytes(), {"x": 300, "y": 20, "width": 80, "height": 220}
            )
        self.assertTrue(result["available"], result["reason"])
        self.assertEqual(len(result["ticks"]), 3)
        self.assertAlmostEqual(result["calibration"]["slope"], -0.002 / 30, places=8)
        self.assertFalse(result["ohlc_available"])

    def test_low_confidence_and_non_numeric_tokens_are_ignored(self):
        fake = self.fake_tesseract(ocr_data(
            ["1.0780", "noise", "1.0740"],
            confidences=[40, 99, 90],
        ))
        with patch.dict(sys.modules, {"pytesseract": fake}):
            result = recognize_price_axis(
                png_bytes(), {"x": 300, "y": 20, "width": 80, "height": 220}
            )
        self.assertFalse(result["available"])
        self.assertIsNone(result["calibration"])

    def test_rejects_non_monotonic_ticks(self):
        fake = self.fake_tesseract(ocr_data(
            ["1.0780", "1.0740", "1.0760"]
        ))
        with patch.dict(sys.modules, {"pytesseract": fake}):
            result = recognize_price_axis(
                png_bytes(), {"x": 300, "y": 20, "width": 80, "height": 220}
            )
        self.assertFalse(result["available"])
        self.assertIn("monotonically", result["reason"])

    def test_rejects_roi_outside_image(self):
        result = recognize_price_axis(
            png_bytes(), {"x": 390, "y": 20, "width": 80, "height": 220}
        )
        self.assertFalse(result["available"])
        self.assertIn("beyond", result["reason"])

    def test_rejects_invalid_roi_and_threshold(self):
        self.assertFalse(recognize_price_axis(png_bytes(), {})["available"])
        self.assertFalse(recognize_price_axis(
            png_bytes(), {"x": 1, "y": 1, "width": 50, "height": 50},
            min_confidence=101,
        )["available"])

    def test_rejects_fractional_roi_coordinates(self):
        result = recognize_price_axis(
            png_bytes(), {"x": 300.5, "y": 20, "width": 80, "height": 220}
        )
        self.assertFalse(result["available"])
        self.assertIn("integer", result["reason"])


if __name__ == "__main__":
    unittest.main()
