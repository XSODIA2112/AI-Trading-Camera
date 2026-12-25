import unittest
from backend.camera import inspect_image

class CameraTests(unittest.TestCase):
    def test_empty_image_rejected(self):
        self.assertFalse(inspect_image(b"").valid)

    def test_unknown_format_rejected(self):
        self.assertFalse(inspect_image(b"hello").valid)

    def test_jpeg_header_accepted(self):
        result = inspect_image(b"\xff\xd8\xff" + b"0" * 20)
        self.assertTrue(result.valid)
        self.assertEqual(result.image_format, "jpeg")

if __name__ == "__main__":
    unittest.main()
