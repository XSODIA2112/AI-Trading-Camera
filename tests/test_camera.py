import unittest

from backend.camera import inspect_image


class CameraTests(unittest.TestCase):
    def test_empty_image_rejected(self):
        self.assertFalse(inspect_image(b"").valid)

    def test_unknown_format_rejected(self):
        self.assertFalse(inspect_image(b"hello").valid)

    def test_oversized_image_rejected(self):
        self.assertFalse(inspect_image(b"12345", max_bytes=4).valid)

    def test_incomplete_jpeg_rejected(self):
        result = inspect_image(b"\xff\xd8\xff" + b"0" * 20)
        self.assertFalse(result.valid)
        self.assertEqual(result.image_format, "jpeg")

    def test_jpeg_with_end_marker_accepted(self):
        result = inspect_image(b"\xff\xd8\xff" + b"0" * 20 + b"\xff\xd9")
        self.assertTrue(result.valid)
        self.assertEqual(result.image_format, "jpeg")

    def test_invalid_png_header_rejected(self):
        result = inspect_image(b"\x89PNG\r\n\x1a\n" + b"0" * 24)
        self.assertFalse(result.valid)


if __name__ == "__main__":
    unittest.main()
