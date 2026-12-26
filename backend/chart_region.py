"""Conservative chart viewport estimates for supplied Pocket Option layouts.

These dimension-calibrated profiles are not general computer vision. Unknown
layouts return unavailable instead of guessing; screenshot-derived OHLC remains
unsupported.
"""


MIN_ROI_CONFIDENCE = 0.50


def _unavailable(reason: str, method: str = "unsupported_viewport") -> dict:
    return {
        "detected": False,
        "region": None,
        "method": method,
        "confidence": 0.0,
        "reason": reason,
        "ohlc_available": False,
    }


def _result(width: int, height: int, left: int, top: int, right: int,
            bottom: int, method: str, confidence: float, reason: str,
            excluded_ui: list[str]) -> dict:
    if right <= left or bottom <= top or right - left < 400 or bottom - top < 250:
        return _unavailable("Estimated chart panel has invalid or insufficient geometry.",
                            "invalid_geometry")
    return {
        "detected": True,
        "region": {
            "x": left,
            "y": top,
            "width": right - left,
            "height": bottom - top,
            "x_left": round(left / width, 5),
            "y_top": round(top / height, 5),
            "x_right": round(right / width, 5),
            "y_bottom": round(bottom / height, 5),
        },
        "method": method,
        "confidence": confidence,
        "reason": reason,
        "excluded_ui": excluded_ui,
        "ohlc_available": False,
    }


def detect_chart_region(image_width: int, image_height: int) -> dict:
    """Estimate ROI only for supplied Pocket Option screenshot geometries."""
    if (not isinstance(image_width, int) or isinstance(image_width, bool)
            or not isinstance(image_height, int) or isinstance(image_height, bool)):
        raise ValueError("Image dimensions must be integers.")
    if image_width < 800 or image_height < 600:
        return _unavailable("Screenshot is below the minimum supported dimensions.")

    # One photographed Pocket Option sample at exactly 1280x720. The camera
    # perspective is mild but nonzero; this rectangular ROI is deliberately
    # conservative and is not generalized to other resolutions or viewpoints.
    if image_width == 1280 and image_height == 720:
        return _result(
            image_width, image_height, 200, 125, 1135, 625,
            "pocket_option_photographed_1280x720_sample", 0.30,
            "Low-confidence rectangular ROI calibrated from one photographed Pocket Option sample; perspective correction is not performed.",
            ["left_navigation", "top_toolbar", "right_trade_panel", "bottom_time_axis"],
        )

    # Original full-browser screenshot: 1920x1080. Browser chrome and taskbar
    # are present; this profile is deliberately limited to similar aspect ratios.
    if image_width == 1920 and image_height == 1080:
        left = round(image_width * 0.0333)
        top = round(image_height * 0.1704)
        right = round(image_width * 0.6646)
        bottom = round(image_height * 0.8028)
        return _result(
            image_width, image_height, left, top, right, bottom,
            "pocket_option_full_browser_layout_1920x1080_sample", 0.55,
            "Estimated chart panel for the supplied 1920x1080 full-browser sample only; other resolutions are unsupported.",
            ["browser_chrome", "left_navigation", "right_trade_panel", "desktop_taskbar"],
        )

    aspect = image_width / image_height
    # Second supplied screenshot: chart-focused capture at 1500x952, with a
    # narrow remnant of the right sentiment meter and price scale. The ROI
    # retains the plot and excludes the toolbar/time-axis margins only.
    if 1.52 <= aspect <= 1.63 and 1350 <= image_width <= 1700 and 850 <= image_height <= 1100:
        left = round(image_width * 0.0107)
        top = round(image_height * 0.1492)
        right = round(image_width * 0.9413)
        bottom = round(image_height * 0.9685)
        return _result(
            image_width, image_height, left, top, right, bottom,
            "pocket_option_chart_focused_layout_heuristic", 0.45,
            "Estimated plot bounds for the supplied chart-focused capture; some price-axis/overlay pixels may remain.",
            ["top_chart_toolbar", "bottom_time_axis"],
        )

    return _unavailable(
        "Screenshot geometry does not match a supplied Pocket Option layout; ROI was not guessed."
    )
