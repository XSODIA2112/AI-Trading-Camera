"""Linear price-axis calibration from explicitly recognized tick labels.

This module does not perform OCR. Callers must supply tick prices and their
vertical pixel coordinates from a trusted OCR/manual recognition stage.
"""
import math


def calibrate_price_axis(ticks: list[dict]) -> dict:
    """Fit price = slope * y + intercept from at least two axis ticks."""
    if not isinstance(ticks, list) or len(ticks) < 2:
        raise ValueError("At least two recognized price-axis ticks are required.")

    points = []
    for index, tick in enumerate(ticks):
        if not isinstance(tick, dict):
            raise ValueError(f"Tick at index {index} must be an object.")
        try:
            y = float(tick["y"])
            price = float(tick["price"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Tick at index {index} needs numeric y and price values.") from exc
        if not math.isfinite(y) or not math.isfinite(price):
            raise ValueError(f"Tick at index {index} must contain finite values.")
        points.append((y, price))

    ys = [point[0] for point in points]
    prices = [point[1] for point in points]
    if len(set(ys)) != len(ys) or len(set(prices)) != len(prices):
        raise ValueError("Axis ticks must have distinct pixel and price coordinates.")

    mean_y = sum(ys) / len(ys)
    mean_price = sum(prices) / len(prices)
    variance = sum((y - mean_y) ** 2 for y in ys)
    if variance == 0:
        raise ValueError("Axis tick pixel coordinates do not define a scale.")

    slope = sum((y - mean_y) * (price - mean_price) for y, price in points) / variance
    if slope == 0 or not math.isfinite(slope):
        raise ValueError("Axis tick values do not define a usable price scale.")

    intercept = mean_price - slope * mean_y
    residuals = [abs(price - (slope * y + intercept)) for y, price in points]
    max_residual = max(residuals)
    price_step = max(prices) - min(prices)
    if max_residual > max(abs(slope) * 3.0, price_step * 0.02):
        raise ValueError("Price-axis ticks are inconsistent with a linear pixel scale.")

    return {
        "slope": slope,
        "intercept": intercept,
        "tick_count": len(points),
        "max_residual": max_residual,
        "coordinate_system": "image_pixels_y",
    }


def price_at_y(calibration: dict, y: float) -> float:
    """Convert a vertical image pixel coordinate to a calibrated price."""
    try:
        slope = float(calibration["slope"])
        intercept = float(calibration["intercept"])
        pixel_y = float(y)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("A valid calibration and numeric y coordinate are required.") from exc
    if not all(math.isfinite(value) for value in (slope, intercept, pixel_y)) or slope == 0:
        raise ValueError("Calibration and pixel coordinate must be finite and non-zero.")
    return slope * pixel_y + intercept
