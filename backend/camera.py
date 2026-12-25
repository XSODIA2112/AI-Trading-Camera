"""Small, dependency-light validation for uploaded camera frames."""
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
    if len(data) > max_bytes:
        return ImageCheck(False, None, None, None, "Image exceeds the 5 MB limit.")

    # Read dimensions from common browser camera formats without decoding pixels.
    if data.startswith(b"\xff\xd8\xff"):
        return ImageCheck(True, "jpeg", None, None, "JPEG received; pixel decoding is not enabled yet.")
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width = int.from_bytes(data[16:20], "big")
        height = int.from_bytes(data[20:24], "big")
        if width <= 0 or height <= 0:
            return ImageCheck(False, "png", None, None, "Invalid PNG dimensions.")
        return ImageCheck(True, "png", width, height, "PNG received; chart recognition is not enabled yet.")
    if data[:4] in (b"RIFF",) and data[8:12] == b"WEBP":
        return ImageCheck(True, "webp", None, None, "WebP received; pixel decoding is not enabled yet.")
    return ImageCheck(False, None, None, None, "Unsupported image. Send JPEG, PNG, or WebP.")
