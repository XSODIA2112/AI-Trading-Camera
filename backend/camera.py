"""Dependency-light checks for uploaded camera frames."""
from dataclasses import dataclass


@dataclass
class ImageCheck:
    valid: bool
    image_format: str | None
    width: int | None
    height: int | None
    reason: str


def inspect_image(data: bytes, max_bytes: int = 5_000_000) -> ImageCheck:
    if not data:
        return ImageCheck(False, None, None, None, "Empty image.")
    if max_bytes <= 0 or len(data) > max_bytes:
        return ImageCheck(False, None, None, None, "Image exceeds the configured size limit.")

    # JPEG: require both the Start Of Image and End Of Image markers.
    if data.startswith(b"\xff\xd8\xff"):
        if len(data) < 4 or not data.endswith(b"\xff\xd9"):
            return ImageCheck(False, "jpeg", None, None, "Incomplete JPEG image.")
        return ImageCheck(True, "jpeg", None, None, "JPEG received; chart recognition is not enabled yet.")

    # PNG: require a valid signature, IHDR chunk marker and non-zero dimensions.
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(data) < 33 or data[12:16] != b"IHDR":
            return ImageCheck(False, "png", None, None, "Incomplete or invalid PNG header.")
        if int.from_bytes(data[8:12], "big") != 13:
            return ImageCheck(False, "png", None, None, "Invalid PNG IHDR length.")
        width = int.from_bytes(data[16:20], "big")
        height = int.from_bytes(data[20:24], "big")
        if width <= 0 or height <= 0:
            return ImageCheck(False, "png", None, None, "Invalid PNG dimensions.")
        return ImageCheck(True, "png", width, height, "PNG received; chart recognition is not enabled yet.")

    # WebP is stored in a RIFF container. Confirm its declared payload fits.
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        declared_size = int.from_bytes(data[4:8], "little") + 8
        if declared_size > len(data) or declared_size < 12:
            return ImageCheck(False, "webp", None, None, "Incomplete WebP image.")
        return ImageCheck(True, "webp", None, None, "WebP received; chart recognition is not enabled yet.")

    return ImageCheck(False, None, None, None, "Unsupported image. Send JPEG, PNG, or WebP.")
