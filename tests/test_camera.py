import io
import unittest
import zlib

from PIL import Image

from backend.camera import inspect_image


def make_image(image_format="JPEG"):
    output = io.BytesIO()
    Image.new("RGB", (64, 48), (40, 80, 120)).save(output, format=image_format)
    return output.getvalue()


class CameraTests(unittest.TestCase):
    def test_empty_image_rejected(self):
        self.assertFalse(inspect_image(b"").valid)

    def test_unknown_format_rejected(self):
        self.assertFalse(inspect_image(b"hello").valid)

    def test_real_jpeg_is_decoded_and_accepted(self):
        result = inspect_image(make_image("JPEG"))
        self.assertTrue(result.valid)
        self.assertEqual(result.image_format, "jpeg")
        self.assertEqual((result.width, result.height), (64, 48))
        self.assertIn("decoded and orientation-normalized", result.reason)

    def test_real_png_is_decoded_and_accepted(self):
        result = inspect_image(make_image("PNG"))
        self.assertTrue(result.valid)
        self.assertEqual(result.image_format, "png")
        self.assertEqual((result.width, result.height), (64, 48))

    def test_jpeg_exif_orientation_is_applied_to_reported_dimensions(self):
        output = io.BytesIO()
        image = Image.new("RGB", (64, 48), (40, 80, 120))
        exif = Image.Exif()
        exif[274] = 6  # Rotate 90 degrees clockwise for display.
        image.save(output, format="JPEG", exif=exif)
        result = inspect_image(output.getvalue())
        self.assertTrue(result.valid)
        self.assertEqual((result.width, result.height), (48, 64))
        self.assertIn("orientation-normalized", result.reason)

    def test_fake_jpeg_signature_is_rejected(self):
        result = inspect_image(b"\xff\xd8\xff" + b"not-a-real-jpeg")
        self.assertFalse(result.valid)
        self.assertEqual(result.image_format, "jpeg")
        self.assertIn("could not be fully decoded", result.reason)

    def test_image_exceeding_pixel_safety_limit_is_rejected(self):
        output = io.BytesIO()
        Image.new("RGB", (64, 48), (40, 80, 120)).save(output, format="PNG")
        # Keep encoded size small while declaring dimensions above the pixel cap.
        data = bytearray(output.getvalue())
        data[16:20] = (10000).to_bytes(4, "big")
        data[20:24] = (5000).to_bytes(4, "big")
        data[29:33] = zlib.crc32(data[12:29]).to_bytes(4, "big")
        result = inspect_image(bytes(data))
        self.assertFalse(result.valid)
        self.assertIn("pixel safety limit", result.reason)

    def test_oversized_image_rejected(self):
        result = inspect_image(make_image(), max_bytes=8)
        self.assertFalse(result.valid)
        self.assertIn("size limit", result.reason)


if __name__ == "__main__":
    unittest.main()
