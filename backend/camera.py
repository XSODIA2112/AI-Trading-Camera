"""Validation for uploaded camera frames, with optional full pixel decoding."""
from dataclasses import dataclass
from io import BytesIO


MAX_IMAGE_PIXELS = 40_000_000


@dataclass
class ImageCheck:
    valid: bool
    image_format: str | None
    width: int | None
    height: int | None
    reason: str


def _image_format(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def inspect_image(data: bytes, max_bytes: int = 5_000_000) -> ImageCheck:
    if not isinstance(data, (bytes, bytearray)) or not data:
        return ImageCheck(False, None, None, None, "Empty or invalid image data.")
    if len(data) > max_bytes:
        return ImageCheck(False, None, None, None, "Image exceeds the configured size limit.")

    image_format = _image_format(data)
    if image_format is None:
        return ImageCheck(False, None, None, None, "Unsupported image. Send JPEG, PNG, or WebP.")

    try:
        from PIL import Image, ImageOps
    except ImportError:
        width = height = None
        if image_format == "png":
            width = int.from_bytes(data[16:20], "big")
            height = int.from_bytes(data[20:24], "big")
            if width <= 0 or height <= 0:
                return ImageCheck(False, image_format, None, None, "Invalid PNG dimensions.")
        return ImageCheck(
            True, image_format, width, height,
            f"{image_format.upper()} signature accepted; install Pillow for full image decoding.",
        )

    try:
        with Image.open(BytesIO(data)) as image:
            actual_format = (image.format or "").lower()
            if actual_format != image_format:
                return ImageCheck(False, image_format, *image.size,
                                  "Image signature and decoded format do not match.")
            # Check the encoded dimensions before EXIF transposition or pixel
            # decoding. EXIF rotation swaps axes but never changes pixel count.
            raw_width, raw_height = image.size
            if raw_width <= 0 or raw_height <= 0:
                return ImageCheck(False, image_format, None, None, "Invalid image dimensions.")
            if raw_width * raw_height > MAX_IMAGE_PIXELS:
                return ImageCheck(False, image_format, raw_width, raw_height,
                                  "Image dimensions exceed the pixel safety limit.")
            # Apply EXIF orientation before reporting dimensions so ROI selection
            # and pixel inspection use the same upright coordinate system.
            oriented = ImageOps.exif_transpose(image)
            width, height = oriented.size
            if width <= 0 or height <= 0:
                return ImageCheck(False, image_format, None, None, "Invalid image dimensions.")
            oriented.load()
    except Exception as exc:
        return ImageCheck(False, image_format, None, None,
                          f"Image could not be fully decoded: {type(exc).__name__}.")

    return ImageCheck(True, image_format, width, height,
                      f"{image_format.upper()} image decoded and orientation-normalized.")
