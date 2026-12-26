"""Conservative visual candlestick-body candidate detector.

This is not OCR and cannot recover broker price levels from pixels. It reports
colored candle-like regions in chart screenshots as normalized image geometry.
It intentionally does not fabricate OHLC prices or feed pixel coordinates into
market indicators. Pillow is an optional dependency.
"""
from collections import Counter
from io import BytesIO


def _is_bullish(r: int, g: int, b: int) -> bool:
    return g >= 75 and g > r * 1.22 and g > b * 1.12


def _is_bearish(r: int, g: int, b: int) -> bool:
    return r >= 90 and r > g * 1.22 and r > b * 1.12


def detect_chart(image_bytes: bytes) -> dict:
    try:
        from PIL import Image
    except ImportError:
        return {
            "detected": False,
            "visual_candles": [],
            "reason": "Install the optional Pillow vision dependency to inspect chart pixels.",
            "price_levels_available": False,
        }

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            image.thumbnail((1600, 1200))
            width, height = image.size
            if width < 120 or height < 80:
                return {
                    "detected": False,
                    "visual_candles": [],
                    "reason": "Image is too small for reliable chart inspection.",
                    "price_levels_available": False,
                }
            pixels = image.load()
            active_columns = {}
            for x in range(width):
                hits = []
                for y in range(height):
                    rgb = pixels[x, y]
                    if _is_bullish(*rgb):
                        hits.append((y, "bullish"))
                    elif _is_bearish(*rgb):
                        hits.append((y, "bearish"))
                if len(hits) >= 3:
                    active_columns[x] = hits
    except Exception as exc:
        return {
            "detected": False,
            "visual_candles": [],
            "reason": f"Image pixels could not be decoded: {type(exc).__name__}.",
            "price_levels_available": False,
        }

    groups = []
    for x in sorted(active_columns):
        if not groups or x - groups[-1][-1] > 2:
            groups.append([x])
        else:
            groups[-1].append(x)

    visual_candles = []
    for group in groups:
        if len(group) > 24:
            continue
        hits = [(x, y, color) for x in group for y, color in active_columns[x]]
        if not hits:
            continue
        y_values = [item[1] for item in hits]
        top, bottom = min(y_values), max(y_values)
        if bottom - top < 4:
            continue
        colors = Counter(item[2] for item in hits)
        direction = colors.most_common(1)[0][0]
        if len(colors) == 2 and abs(colors["bullish"] - colors["bearish"]) < len(hits) * 0.15:
            continue
        visual_candles.append({
            "x_center": round((group[0] + group[-1]) / 2 / width, 5),
            "x_width": round(len(group) / width, 5),
            "top": round(top / height, 5),
            "bottom": round(bottom / height, 5),
            "direction_color": direction,
            "pixel_count": len(hits),
        })

    detected = len(visual_candles) >= 5
    return {
        "detected": detected,
        "visual_candles": visual_candles,
        "count": len(visual_candles),
        "image_size": {"width": width, "height": height},
        "coordinate_system": "normalized_image_pixels",
        "price_levels_available": False,
        "reason": (
            "Colored candle-like regions detected. Price-axis calibration and OHLC extraction are not available."
            if detected else
            "Not enough distinct candle-like color regions were found. Adjust chart visibility and avoid glare."
        ),
    }
