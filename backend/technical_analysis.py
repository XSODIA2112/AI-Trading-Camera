"""Deterministic technical indicators for validated OHLC candle sequences.

Input candles must be oldest-first and use numeric open/high/low/close fields.
This module calculates indicators only; it does not issue trading instructions.
"""
import math


MIN_CANDLES = 35


def _finite_number(candle: dict, key: str) -> float:
    value = candle.get(key)
    if isinstance(value, bool):
        raise ValueError(f"Candle {key} must be a finite number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Candle {key} must be a finite number.") from exc
    if not math.isfinite(number):
        raise ValueError(f"Candle {key} must be a finite number.")
    return number


def _ema(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result
    current = sum(values[:period]) / period
    result[period - 1] = current
    multiplier = 2 / (period + 1)
    for index in range(period, len(values)):
        current = (values[index] - current) * multiplier + current
        result[index] = current
    return result


def _rsi(closes: list[float], period: int = 14) -> float:
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period
    for index in range(period, len(gains)):
        average_gain = ((average_gain * (period - 1)) + gains[index]) / period
        average_loss = ((average_loss * (period - 1)) + losses[index]) / period
    if average_gain == 0 and average_loss == 0:
        return 50.0
    if average_loss == 0:
        return 100.0
    relative_strength = average_gain / average_loss
    return 100 - (100 / (1 + relative_strength))


def _atr(candles: list[dict], period: int = 14) -> float:
    true_ranges = []
    previous_close = None
    for candle in candles:
        high, low, close = candle["high"], candle["low"], candle["close"]
        if previous_close is None:
            true_ranges.append(high - low)
        else:
            true_ranges.append(max(
                high - low,
                abs(high - previous_close),
                abs(low - previous_close),
            ))
        previous_close = close
    value = sum(true_ranges[1:period + 1]) / period
    for true_range in true_ranges[period + 1:]:
        value = ((value * (period - 1)) + true_range) / period
    return value


def analyze_candles(candles: list[dict]) -> dict:
    """Calculate SMA20, EMA12/26, RSI14, MACD(12,26,9), and ATR14."""
    if not isinstance(candles, list) or len(candles) < MIN_CANDLES:
        count = len(candles) if isinstance(candles, list) else 0
        return {
            "ready": False,
            "indicators": {},
            "reason": f"At least {MIN_CANDLES} validated candles are required; received {count}.",
        }

    validated = []
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"Candle at index {index} must be an object.")
        opening = _finite_number(candle, "open")
        high = _finite_number(candle, "high")
        low = _finite_number(candle, "low")
        close = _finite_number(candle, "close")
        if min(opening, high, low, close) <= 0 or high < max(opening, close, low) or low > min(opening, close, high):
            raise ValueError(f"Candle at index {index} has inconsistent OHLC values.")
        validated.append({"open": opening, "high": high, "low": low, "close": close})

    closes = [candle["close"] for candle in validated]
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    macd_line = [
        ema12[index] - ema26[index]
        for index in range(len(closes))
        if ema12[index] is not None and ema26[index] is not None
    ]
    macd_signal_values = _ema(macd_line, 9)
    macd_value = macd_line[-1]
    macd_signal = macd_signal_values[-1]
    return {
        "ready": True,
        "indicators": {
            "sma20": round(sum(closes[-20:]) / 20, 6),
            "ema12": round(ema12[-1], 6),
            "ema26": round(ema26[-1], 6),
            "rsi14": round(_rsi(closes), 6),
            "macd": round(macd_value, 6),
            "macd_signal": round(macd_signal, 6),
            "macd_histogram": round(macd_value - macd_signal, 6),
            "atr14": round(_atr(validated), 6),
        },
        "reason": "Indicators calculated from the supplied OHLC candles; chart recognition and signal generation remain disabled.",
    }
