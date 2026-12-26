"""Pocket Option chart viewport isolation.

This is a conservative layout heuristic, not OCR or visual confirmation.
It returns the central chart panel and deliberately excludes the left navigation,
right trading controls, browser chrome, and desktop taskbar for the supported
landscape desktop layout. Other layouts return unavailable rather than guessing.
"""


def detect_chart_region(image_width: int, image_height: int) -> dict:
    """Return a normalized chart-panel ROI for a supported landscape viewport."""
    if not isinstance(image_width, int) or not isinstance(image_height, int):
        raise ValueError("Image dimensions must be integers.")
    if image_width < 800 or image_height < 600:
        return {
            "detected": False,
            "region": None,
            "method": "unsupported_viewport",
            "confidence": 0.0,
            "reason": "Chart-region heuristic requires a landscape desktop screenshot of at least 800x600.",
        }

    aspect = image_width / image_height
    if aspect < 1.25 or aspect > 2.2:
        return {
            "detected": False,
            "region": None,
            "method": "unsupported_viewport",
            "confidence": 0.0,
            "reason": "Viewport aspect ratio is outside the supported landscape desktop range.",
        }

    # Ratios are calibrated against the supplied Pocket Option desktop screenshot.
    # Keep a safety margin around the plot; this is not a universal broker layout.
    left = round(image_width * 0.0333)
    top = round(image_height * 0.1704)
    right = round(image_width * 0.6646)
    bottom = round(image_height * 0.8028)
    if right - left < 400 or bottom - top < 250:
        return {
            "detected": False,
            "region": None,
            "method": "invalid_geometry",
            "confidence": 0.0,
            "reason": "Estimated chart panel is too small.",
        }

    return {
        "detected": True,
        "region": {
            "x": left,
            "y": top,
            "width": right - left,
            "height": bottom - top,
            "x_left": round(left / image_width, 5),
            "y_top": round(top / image_height, 5),
            "x_right": round(right / image_width, 5),
            "y_bottom": round(bottom / image_height, 5),
        },
        "method": "pocket_option_desktop_layout_heuristic",
        "confidence": 0.55,
        "reason": (
            "Estimated central chart panel from the calibrated Pocket Option desktop layout. "
            "Confirm the ROI on additional resolutions and themes before using it for signals."
        ),
        "excluded_ui": ["browser_chrome", "left_navigation", "right_trade_panel", "desktop_taskbar"],
        "ohlc_available": False,
    }
