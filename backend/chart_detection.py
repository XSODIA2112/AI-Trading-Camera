"""Chart-recognition boundary.

Real candle extraction is intentionally not guessed from image metadata.
Implement and validate this module against labeled camera samples before use.
"""
def detect_chart(_image_bytes: bytes) -> dict:
    return {
        "detected": False,
        "candles": [],
        "reason": "Chart and candle recognition is not implemented yet."
    }
