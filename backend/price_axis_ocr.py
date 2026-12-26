"""Optional OCR adapter for explicit price-axis crops.

OCR is advisory only: it requires a caller-supplied axis ROI, at least three
high-confidence numeric ticks, and a consistent linear calibration. It never
infers OHLC or a trading signal. Install the Python wrapper and the external
Tesseract executable separately to enable it.
"""
from io import BytesIO
import math
import re

from .price_axis import calibrate_price_axis


_NUMBER = re.compile(r"^[-+]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$")


def _unavailable(reason: str) -> dict:
    return {
        "available": False,
        "ticks": [],
        "calibration": None,
        "method": "tesseract_price_axis_ocr",
        "reason": reason,
    }


def _parse_price(token: str):
    value = token.strip().replace(" ", "")
    if not _NUMBER.fullmatch(value):
        return None
    if "," in value and "." not in value:
        value = value.replace(",", ".")
    elif "," in value:
        # Mixed separators are ambiguous (thousands vs decimal); reject.
        return None
    try:
        price = float(value)
    except ValueError:
        return None
    return price if math.isfinite(price) else None


def recognize_price_axis(image_bytes: bytes, roi: dict,
                         min_confidence: float = 65.0) -> dict:
    """OCR numeric ticks inside an explicit upright-image ROI.

    roi uses absolute x/y/width/height pixels after EXIF orientation.
    At least three distinct, monotonic ticks are required for calibration.
    """
    try:
        threshold = float(min_confidence)
    except (TypeError, ValueError):
        return _unavailable("OCR confidence threshold must be numeric.")
    if not math.isfinite(threshold) or not 0 <= threshold <= 100:
        return _unavailable("OCR confidence threshold must be between 0 and 100.")
    if not isinstance(roi, dict):
        return _unavailable("A caller-supplied price-axis ROI is required.")
    try:
        raw = [roi[key] for key in ("x", "y", "width", "height")]
        if any(isinstance(value, bool) for value in raw):
            raise ValueError("Boolean ROI coordinate")
        numeric = [float(value) for value in raw]
        if not all(math.isfinite(value) and value.is_integer() for value in numeric):
            raise ValueError("ROI coordinates must be finite integers")
        x, y, width, height = (int(value) for value in numeric)
    except (KeyError, TypeError, ValueError, OverflowError):
        return _unavailable("Price-axis ROI must contain finite integer coordinates.")
    if x < 0 or y < 0 or width < 20 or height < 40:
        return _unavailable("Price-axis ROI is too small or outside the image.")

    # Validate image bounds before checking the optional OCR engine. This keeps
    # geometry validation deterministic even on systems without Tesseract.
    try:
        from PIL import Image, ImageOps, ImageEnhance, ImageFilter
    except ImportError:
        return _unavailable("Pillow is required to inspect the price-axis image.")

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image_width, image_height = image.size
            if x + width > image_width or y + height > image_height:
                return _unavailable("Price-axis ROI extends beyond the upright image.")
            crop = image.crop((x, y, x + width, y + height))
            # Enlarge small labels and improve contrast without inventing pixels.
            crop = crop.resize((crop.width * 3, crop.height * 3))
            crop = ImageEnhance.Contrast(crop).enhance(1.8)
            crop = crop.filter(ImageFilter.SHARPEN)
    except Exception as exc:
        return _unavailable("Image could not be opened: " + type(exc).__name__ + ".")

    try:
        import pytesseract
    except ImportError:
        return _unavailable(
            "Optional OCR dependency is missing; install requirements-ocr.txt "
            "and the Tesseract system executable."
        )

    try:
        data = pytesseract.image_to_data(
            crop,
            config="--psm 6 -c tessedit_char_whitelist=0123456789.,+-",
            output_type=pytesseract.Output.DICT,
        )
    except Exception as exc:
        return _unavailable(
            "OCR could not process this crop: " + type(exc).__name__ + ". "
            "Check that the Tesseract executable is installed."
        )

    ticks = []
    for index, token in enumerate(data.get("text", [])):
        price = _parse_price(str(token))
        if price is None:
            continue
        try:
            confidence = float(data["conf"][index])
            top = float(data["top"][index])
            token_height = float(data["height"][index])
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if not math.isfinite(confidence) or confidence < threshold or token_height <= 0:
            continue
        if not math.isfinite(top):
            continue
        ticks.append({
            "y": round(y + (top + token_height / 2) / 3, 2),
            "price": price,
            "ocr_confidence": round(confidence, 1),
            "text": str(token),
        })

    ticks.sort(key=lambda item: item["y"])
    if len(ticks) < 3:
        return _unavailable("Fewer than three high-confidence numeric price ticks were recognized.")

    # Duplicate labels and non-monotonic readings are unsafe for axis calibration.
    if any(ticks[i]["y"] >= ticks[i + 1]["y"]
           or (ticks[i]["price"] - ticks[i + 1]["price"]) == 0
           for i in range(len(ticks) - 1)):
        return _unavailable("Recognized price ticks are duplicated or inconsistent.")
    differences = [ticks[i + 1]["price"] - ticks[i]["price"]
                   for i in range(len(ticks) - 1)]
    if not (all(value > 0 for value in differences)
            or all(value < 0 for value in differences)):
        return _unavailable("Price labels do not change monotonically down the axis.")

    try:
        calibration = calibrate_price_axis(ticks)
    except ValueError as exc:
        return _unavailable("Price-axis calibration rejected OCR ticks: " + str(exc))

    return {
        "available": True,
        "ticks": ticks,
        "calibration": calibration,
        "method": "tesseract_price_axis_ocr",
        "mean_ocr_confidence": round(
            sum(tick["ocr_confidence"] for tick in ticks) / len(ticks), 1
        ),
        "coordinate_system": "upright_image_pixels",
        "reason": (
            "Three or more high-confidence axis labels passed monotonicity and "
            "linear-scale checks. This calibrates pixel prices only; OHLC remains unavailable."
        ),
        "ohlc_available": False,
    }
