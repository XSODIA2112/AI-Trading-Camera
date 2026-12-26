"""Twelve Data adapter for standard spot-FX candles.

This adapter is deliberately labelled FOREX_STANDARD. It does not provide,
infer, or emulate Pocket Option OTC prices. A valid API key is required.
"""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .market_data import MarketDataError, normalize_candles
from .technical_analysis import analyze_candles


BASE_URL = "https://api.twelvedata.com/time_series"
ALLOWED_INTERVALS = {"1min", "5min", "15min", "30min", "45min", "1h", "2h", "4h", "1day"}
SYMBOL_PATTERN = re.compile(r"^[A-Z]{3}/[A-Z]{3}$")


class MarketProviderError(RuntimeError):
    """Raised when the configured external market-data provider fails."""


def fetch_forex_candles(
    symbol: str = "EUR/USD",
    interval: str = "1min",
    outputsize: int = 100,
    api_key: str | None = None,
) -> dict:
    """Fetch and normalize Twelve Data spot-FX candles; never label them OTC."""
    symbol = symbol.strip().upper()
    interval = interval.strip().lower()
    if not SYMBOL_PATTERN.fullmatch(symbol) or "OTC" in symbol.split("/"):
        raise MarketDataError("Use a standard FX pair in BASE/QUOTE format, for example EUR/USD. OTC instruments are not supported by this provider.")
    if interval not in ALLOWED_INTERVALS:
        raise MarketDataError("Unsupported interval. Choose 1min, 5min, 15min, 30min, 45min, 1h, 2h, 4h, or 1day.")
    if isinstance(outputsize, bool) or not isinstance(outputsize, int) or not 35 <= outputsize <= 500:
        raise MarketDataError("outputsize must be an integer between 35 and 500.")

    key = api_key or os.getenv("TWELVE_DATA_API_KEY")
    if not key:
        raise MarketProviderError("TWELVE_DATA_API_KEY is not configured. Add your own API key to the server environment.")

    query = urlencode({
        "symbol": symbol,
        "interval": interval,
        "outputsize": outputsize,
        "timezone": "UTC",
        "format": "JSON",
    })
    request = Request(
        f"{BASE_URL}?{query}",
        headers={"Authorization": f"apikey {key}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read(2_000_000).decode("utf-8"))
    except HTTPError as exc:
        raise MarketProviderError(f"Twelve Data returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise MarketProviderError("Could not reach Twelve Data. Check network access and try again.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MarketProviderError("Twelve Data returned an invalid JSON response.") from exc

    if not isinstance(payload, dict):
        raise MarketProviderError("Twelve Data response has an unexpected format.")
    if payload.get("status") == "error" or "values" not in payload:
        message = payload.get("message") or payload.get("code") or "No candle values returned."
        raise MarketProviderError(f"Twelve Data error: {message}")

    values = payload["values"]
    if not isinstance(values, list):
        raise MarketProviderError("Twelve Data candle values are not a list.")
    # Twelve Data can return timezone-naive datetime strings even when
    # timezone=UTC is requested. Attach UTC explicitly before normalization.
    utc_rows = []
    for row in values:
        if not isinstance(row, dict):
            utc_rows.append(row)
            continue
        normalized_row = dict(row)
        stamp = normalized_row.get("datetime", normalized_row.get("timestamp", normalized_row.get("time")))
        if isinstance(stamp, str) and not (stamp.endswith("Z") or "+" in stamp[10:] or "-" in stamp[10:]):
            normalized_row["datetime"] = stamp + "Z"
        utc_rows.append(normalized_row)
    try:
        candles = normalize_candles(list(reversed(utc_rows)), max_candles=500)
    except MarketDataError as exc:
        raise MarketProviderError(f"Invalid Twelve Data candle data: {exc}") from exc

    analysis = analyze_candles(candles)
    return {
        "source": "Twelve Data",
        "market_type": "FOREX_STANDARD",
        "symbol": symbol,
        "interval": interval,
        "timezone": "UTC",
        "count": len(candles),
        "candles": candles,
        "indicators": analysis.get("indicators", {}),
        "analysis_ready": analysis.get("ready", False),
        "analysis_reason": analysis.get("reason", ""),
        "otc": False,
        "notice": "Standard spot-FX provider data. This is not Pocket Option OTC data.",
    }
