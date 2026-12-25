"""Technical analysis interface; requires validated candle OHLC input."""
def analyze_candles(candles: list[dict]) -> dict:
    if len(candles) < 30:
        return {"ready": False, "indicators": {}, "reason": "At least 30 validated candles are required."}
    return {
        "ready": False,
        "indicators": {},
        "reason": "Indicator calculations are not enabled until candle extraction is validated."
    }
