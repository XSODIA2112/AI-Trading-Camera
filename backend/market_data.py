"""Provider-neutral market candle validation and normalization.

This module does not invent prices or fetch data. Provider adapters must pass
their raw OHLCV rows through normalize_candles before analysis.
"""
from datetime import datetime, timezone
import math
from typing import Any, Mapping, Sequence


class MarketDataError(ValueError):
    """Raised when market data is missing, malformed, or inconsistent."""


def _timestamp(value: Any) -> int:
    if isinstance(value, bool):
        raise MarketDataError("Candle timestamp must be a Unix timestamp or ISO-8601 string.")
    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)) or value <= 0:
            raise MarketDataError("Candle timestamp must be positive and finite.")
        # Normalize millisecond Unix timestamps to seconds.
        return int(value / 1000) if value >= 100_000_000_000 else int(value)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise MarketDataError("Candle timestamp is not valid ISO-8601.") from exc
        if parsed.tzinfo is None:
            raise MarketDataError("ISO-8601 candle timestamps must include a timezone.")
        return int(parsed.astimezone(timezone.utc).timestamp())
    raise MarketDataError("Unsupported candle timestamp type.")


def _number(row: Mapping[str, Any], key: str, required: bool = True):
    value = row.get(key)
    if value is None and not required:
        return None
    if isinstance(value, bool):
        raise MarketDataError(f"Candle {key} must be numeric.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise MarketDataError(f"Candle {key} must be numeric.") from exc
    if not math.isfinite(result):
        raise MarketDataError(f"Candle {key} must be finite.")
    return result


def normalize_candles(
    rows: Sequence[Mapping[str, Any]], max_candles: int = 500
) -> list[dict]:
    """Validate provider OHLCV rows and return oldest-first canonical candles."""
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)) or not rows:
        raise MarketDataError("Market provider returned no candles.")
    if len(rows) > max_candles:
        raise MarketDataError(f"Too many candles; maximum is {max_candles}.")
    candles = []
    previous_timestamp = 0
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise MarketDataError(f"Candle at index {index} is not an object.")
        timestamp = _timestamp(row.get("timestamp", row.get("datetime", row.get("time"))))
        if timestamp <= previous_timestamp:
            raise MarketDataError("Candle timestamps must be unique and oldest-first.")
        opening = _number(row, "open")
        high = _number(row, "high")
        low = _number(row, "low")
        close = _number(row, "close")
        volume = _number(row, "volume", required=False)
        if min(opening, high, low, close) <= 0:
            raise MarketDataError("OHLC prices must be greater than zero.")
        if high < max(opening, close, low) or low > min(opening, close, high):
            raise MarketDataError("Candle OHLC values are inconsistent.")
        if volume is not None and volume < 0:
            raise MarketDataError("Candle volume cannot be negative.")
        candles.append({
            "timestamp": timestamp,
            "open": opening,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        })
        previous_timestamp = timestamp
    return candles
