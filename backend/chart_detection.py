"""Conservative detector for colored candlestick-like regions.

The detector reports image geometry only. It does not perform OCR, infer
prices, or produce OHLC values. Wide UI controls are excluded, and a candle
candidate must contain a detectable body as well as a thin wick region.
"""
from collections import Counter
from io import BytesIO
import math


def _is_bullish(r: int, g: int, b: int) -> bool:
    return g >= 75 and g > r * 1.22 and g > b * 1.12


def _is_bearish(r: int, g: int, b: int) -> bool:
    return r >= 90 and r > g * 1.22 and r > b * 1.12


def _empty(reason: str, image_size: dict | None = None) -> dict:
    result = {
        "detected": False,
        "visual_candles": [],
        "count": 0,
        "coordinate_system": "normalized_image_pixels",
        "price_levels_available": False,
        "ohlc_available": False,
        "reason": reason,
    }
    if image_size is not None:
        result["image_size"] = image_size
    return result


def detect_chart(image_bytes: bytes) -> dict:
    """Find candle-like colored regions and report body/wick pixel geometry."""
    try:
        from PIL import Image
    except ImportError:
        return _empty("Install the optional Pillow vision dependency to inspect chart pixels.")

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            image.thumbnail((1600, 1200))
            width, height = image.size
            if width < 120 or height < 80:
                return _empty("Image is too small for reliable chart inspection.", {
                    "width": width, "height": height
                })

            pixels = image.load()
            active_columns = {}
            for x in range(width):
                hits = []
                for y in range(height):
                    r, g, b = pixels[x, y]
                    if _is_bullish(r, g, b):
                        hits.append((y, "bullish"))
                    elif _is_bearish(r, g, b):
                        hits.append((y, "bearish"))
                if len(hits) >= 3:
                    active_columns[x] = hits
    except Exception as exc:
        return _empty(f"Image pixels could not be decoded: {type(exc).__name__}.")

    groups = []
    for x in sorted(active_columns):
        if not groups or x - groups[-1][-1] > 2:
            groups.append([x])
        else:
            groups[-1].append(x)

    visual_candles = []
    for group in groups:
        group_width = len(group)
        # Wide regions are more likely UI buttons, panels, or decorative bars.
        if group_width > 24:
            continue

        row_colors = {}
        all_hits = []
        for x in group:
            for y, color in active_columns[x]:
                row_colors.setdefault(y, Counter())[color] += 1
                all_hits.append((x, y, color))
        if not all_hits:
            continue

        y_values = [item[1] for item in all_hits]
        wick_top, wick_bottom = min(y_values), max(y_values)
        if wick_bottom - wick_top < 5:
            continue

        # A body spans multiple adjacent columns on several consecutive rows.
        body_threshold = max(2, math.ceil(group_width * 0.35))
        body_rows = [
            y for y, counts in row_colors.items()
            if sum(counts.values()) >= body_threshold
        ]
        body_rows.sort()
        if not body_rows:
            continue

        body_runs = []
        for y in body_rows:
            if not body_runs or y - body_runs[-1][-1] > 1:
                body_runs.append([y])
            else:
                body_runs[-1].append(y)
        body_run = max(body_runs, key=len)
        body_top, body_bottom = body_run[0], body_run[-1]
        body_height = body_bottom - body_top + 1
        wick_height = wick_bottom - wick_top + 1
        # Tall narrow sentiment bars and side-panel meters are not candle bodies.
        if body_height < 3 or body_height > height * 0.20:
            continue
        if wick_height > height * 0.35:
            continue

        body_color_counts = Counter()
        for y in body_run:
            body_color_counts.update(row_colors[y])
        if not body_color_counts:
            continue
        direction = body_color_counts.most_common(1)[0][0]
        total_body_pixels = sum(body_color_counts.values())
        if body_color_counts[direction] / total_body_pixels < 0.8:
            continue

        visual_candles.append({
            "x_left": round(group[0] / width, 5),
            "x_right": round((group[-1] + 1) / width, 5),
            "x_center": round((group[0] + group[-1]) / 2 / width, 5),
            "x_width": round(group_width / width, 5),
            "wick_top": round(wick_top / height, 5),
            "wick_bottom": round(wick_bottom / height, 5),
            "body_top": round(body_top / height, 5),
            "body_bottom": round(body_bottom / height, 5),
            "direction_color": direction,
            "pixel_count": len(all_hits),
        })

    detected = len(visual_candles) >= 5
    return {
        "detected": detected,
        "visual_candles": visual_candles,
        "count": len(visual_candles),
        "image_size": {"width": width, "height": height},
        "coordinate_system": "normalized_image_pixels",
        "price_levels_available": False,
        "ohlc_available": False,
        "reason": (
            "Candle-like body and wick candidates detected. These are pixel regions only; "
            "price-axis reading and calibrated OHLC extraction are not implemented."
            if detected else
            "Not enough distinct candle-like body and wick regions were found. "
            "Avoid overlays, glare, and cropped candles."
        ),
    }
