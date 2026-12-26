"""Conservative detector for colored candlestick-like regions.

When a chart ROI is supplied, pixels outside that ROI are never scanned.
Coordinates are returned normalized to the original screenshot. This module
reports visual geometry only; it does not perform OCR or infer OHLC prices.
"""
from collections import Counter
from io import BytesIO
import math


def _is_bullish(r: int, g: int, b: int) -> bool:
    return g >= 75 and g > r * 1.22 and g > b * 1.12


def _is_bearish(r: int, g: int, b: int) -> bool:
    return r >= 90 and r > g * 1.22 and r > b * 1.12


def _empty(reason: str, image_size: dict | None = None,
           roi_applied: bool = False) -> dict:
    result = {
        "detected": False,
        "visual_candles": [],
        "count": 0,
        "coordinate_system": "normalized_original_image",
        "price_levels_available": False,
        "ohlc_available": False,
        "roi_applied": roi_applied,
        "reason": reason,
    }
    if image_size is not None:
        result["image_size"] = image_size
    return result


def skip_chart_detection(reason: str, image_size: dict | None = None) -> dict:
    """Return a fail-closed result without inspecting image pixels."""
    return _empty(reason, image_size)


def detect_chart(image_bytes: bytes, roi: dict | None = None,
                 require_roi: bool = False) -> dict:
    """Find candle-like regions, optionally restricting analysis to an ROI.

    roi uses original-image pixel coordinates: x, y, width, height.
    If require_roi is true, a missing or invalid ROI fails closed.
    """
    if require_roi and not roi:
        return _empty("No supported chart ROI; candle detection was skipped.")

    try:
        from PIL import Image
    except ImportError:
        return _empty("Install the optional Pillow vision dependency to inspect chart pixels.")

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            original_width, original_height = image.size
            image.thumbnail((1600, 1200))
            width, height = image.size
            if width < 120 or height < 80:
                return _empty("Image is too small for reliable chart inspection.", {
                    "width": original_width, "height": original_height
                })

            crop_left = crop_top = 0
            crop_width, crop_height = width, height
            roi_applied = False
            if roi is not None:
                try:
                    x = int(roi["x"])
                    y = int(roi["y"])
                    roi_width = int(roi["width"])
                    roi_height = int(roi["height"])
                except (KeyError, TypeError, ValueError):
                    return _empty("Chart ROI is malformed; candle detection was skipped.", {
                        "width": original_width, "height": original_height
                    })
                if (x < 0 or y < 0 or roi_width <= 0 or roi_height <= 0
                        or x + roi_width > original_width
                        or y + roi_height > original_height):
                    return _empty("Chart ROI is outside the original image; candle detection was skipped.", {
                        "width": original_width, "height": original_height
                    })

                scale_x = width / original_width
                scale_y = height / original_height
                crop_left = max(0, round(x * scale_x))
                crop_top = max(0, round(y * scale_y))
                crop_right = min(width, round((x + roi_width) * scale_x))
                crop_bottom = min(height, round((y + roi_height) * scale_y))
                if crop_right - crop_left < 40 or crop_bottom - crop_top < 40:
                    return _empty("Chart ROI is too small after image scaling.", {
                        "width": original_width, "height": original_height
                    })
                image = image.crop((crop_left, crop_top, crop_right, crop_bottom))
                crop_width, crop_height = image.size
                roi_applied = True

            pixels = image.load()
            active_columns = {}
            for px in range(crop_width):
                hits = []
                for py in range(crop_height):
                    r, g, b = pixels[px, py]
                    if _is_bullish(r, g, b):
                        hits.append((py, "bullish"))
                    elif _is_bearish(r, g, b):
                        hits.append((py, "bearish"))
                if len(hits) >= 3:
                    active_columns[px] = hits
    except Exception as exc:
        return _empty(f"Image pixels could not be decoded: {type(exc).__name__}.")

    groups = []
    for px in sorted(active_columns):
        if not groups or px - groups[-1][-1] > 2:
            groups.append([px])
        else:
            groups[-1].append(px)

    visual_candles = []
    for group in groups:
        group_width = len(group)
        if group_width > 24:
            continue

        row_colors = {}
        all_hits = []
        for px in group:
            for py, color in active_columns[px]:
                row_colors.setdefault(py, Counter())[color] += 1
                all_hits.append((px, py, color))
        if not all_hits:
            continue

        y_values = [item[1] for item in all_hits]
        wick_top, wick_bottom = min(y_values), max(y_values)
        if wick_bottom - wick_top < 5:
            continue

        body_threshold = max(2, math.ceil(group_width * 0.35))
        body_rows = [
            py for py, counts in row_colors.items()
            if sum(counts.values()) >= body_threshold
        ]
        body_rows.sort()
        if not body_rows:
            continue

        body_runs = []
        for py in body_rows:
            if not body_runs or py - body_runs[-1][-1] > 1:
                body_runs.append([py])
            else:
                body_runs[-1].append(py)
        body_run = max(body_runs, key=len)
        body_top, body_bottom = body_run[0], body_run[-1]
        body_height = body_bottom - body_top + 1
        wick_height = wick_bottom - wick_top + 1
        if body_height < 3 or body_height > crop_height * 0.20:
            continue
        if wick_height > crop_height * 0.35:
            continue

        body_color_counts = Counter()
        for py in body_run:
            body_color_counts.update(row_colors[py])
        if not body_color_counts:
            continue
        direction = body_color_counts.most_common(1)[0][0]
        total_body_pixels = sum(body_color_counts.values())
        if body_color_counts[direction] / total_body_pixels < 0.8:
            continue

        local_x_left = group[0] / crop_width
        local_x_right = (group[-1] + 1) / crop_width
        local_x_center = (group[0] + group[-1]) / 2 / crop_width
        local_x_width = group_width / crop_width
        local_y = {
            "wick_top": wick_top / crop_height,
            "wick_bottom": wick_bottom / crop_height,
            "body_top": body_top / crop_height,
            "body_bottom": body_bottom / crop_height,
        }

        if roi_applied:
            x_left = (crop_left + local_x_left * crop_width) / width
            x_right = (crop_left + local_x_right * crop_width) / width
            x_center = (crop_left + local_x_center * crop_width) / width
            x_width = x_right - x_left
            y_values_original = {
                key: (crop_top + value * crop_height) / height
                for key, value in local_y.items()
            }
        else:
            x_left, x_right = local_x_left, local_x_right
            x_center, x_width = local_x_center, local_x_width
            y_values_original = local_y

        visual_candles.append({
            "x_left": round(x_left, 5),
            "x_right": round(x_right, 5),
            "x_center": round(x_center, 5),
            "x_width": round(x_width, 5),
            "wick_top": round(y_values_original["wick_top"], 5),
            "wick_bottom": round(y_values_original["wick_bottom"], 5),
            "body_top": round(y_values_original["body_top"], 5),
            "body_bottom": round(y_values_original["body_bottom"], 5),
            "direction_color": direction,
            "pixel_count": len(all_hits),
        })

    detected = len(visual_candles) >= 5
    return {
        "detected": detected,
        "visual_candles": visual_candles,
        "count": len(visual_candles),
        "image_size": {"width": original_width, "height": original_height},
        "coordinate_system": "normalized_original_image",
        "price_levels_available": False,
        "ohlc_available": False,
        "roi_applied": roi_applied,
        "reason": (
            "Candle-like body and wick candidates detected inside the chart ROI. "
            "Coordinates refer to the original screenshot; OHLC is not available."
            if detected else
            "Not enough distinct candle-like body and wick regions were found inside the analysis area."
        ),
    }
