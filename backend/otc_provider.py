"""OTCharts adapter for the broker's Pocket Option OTC candle book.

OTC candles are kept separate from standard spot-FX data. No fallback or
synthetic prices are generated when the provider is unavailable.
"""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .market_data import MarketDataError, normalize_candles
from .technical_analysis import analyze_candles

BASE_URL = "https://otcharts.com"
SYMBOL_PATTERN = re.compile(r"^[A-Z]{6}_otc$")
SUPPORTED_TIMEFRAMES = {5, 15, 30, 60, 120, 180, 300, 600, 900, 1800, 3600, 14400}


class OTCProviderError(RuntimeError):
    """Raised when OTCharts cannot provide the requested OTC data."""


def _get_json(path: str, params: dict | None = None) -> dict:
    key = os.getenv("OTCHARTS_API_KEY")
    if not key:
        raise OTCProviderError(
            "OTCHARTS_API_KEY is not configured. Add your own key to the server environment."
        )
    query = "?" + urlencode(params or {}) if params else ""
    request = Request(
        f"{BASE_URL}{path}{query}",
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": "AI-Trading-Camera/0.1",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read(2_000_000).decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (401, 403, 404, 429, 502):
            raise OTCProviderError(f"OTCharts refused the request (HTTP {exc.code}). Check key access, symbol availability, and quota.") from exc
        raise OTCProviderError(f"OTCharts returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise OTCProviderError("Could not reach OTCharts. Check network access and try again.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OTCProviderError("OTCharts returned an invalid JSON response.") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise OTCProviderError("OTCharts returned an unexpected or error response.")
    return payload


def fetch_otc_symbols() -> dict:
    """Return the live Pocket Option OTC symbol catalogue."""
    payload = _get_json("/v1/symbols", {"venue": "otc"})
    symbols = payload.get("symbols")
    if payload.get("venue") != "otc" or not isinstance(symbols, list):
        raise OTCProviderError("OTCharts returned an invalid OTC symbol catalogue.")
    clean = []
    for item in symbols:
        if not isinstance(item, dict) or not isinstance(item.get("symbol"), str):
            continue
        symbol = item["symbol"]
        if SYMBOL_PATTERN.fullmatch(symbol):
            clean.append({
                "symbol": symbol,
                "name": str(item.get("name") or symbol),
                "open": item.get("open") if isinstance(item.get("open"), bool) else None,
                "payout": item.get("payout") if type(item.get("payout")) in (int, float) else None,
            })
    return {"venue": "otc", "market_type": "POCKET_OPTION_OTC", "count": len(clean), "symbols": clean}


def fetch_otc_candles(
    symbol: str = "EURUSD_otc", tf: int = 60, limit: int = 100
) -> dict:
    """Fetch validated Pocket Option OTC candles without cross-feed substitution."""
    if not isinstance(symbol, str) or not SYMBOL_PATTERN.fullmatch(symbol):
        raise MarketDataError("Use a Pocket Option OTC symbol from the OTCharts catalogue, for example EURUSD_otc.")
    if isinstance(tf, bool) or not isinstance(tf, int) or tf not in SUPPORTED_TIMEFRAMES:
        raise MarketDataError("Unsupported Pocket Option OTC timeframe. Use a timeframe returned by OTCharts /v1/venues.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 5000:
        raise MarketDataError("limit must be an integer between 1 and 5000.")

    payload = _get_json("/v1/candles", {
        "venue": "otc", "symbol": symbol, "tf": tf, "limit": limit,
    })
    if payload.get("symbol") != symbol:
        raise OTCProviderError("OTCharts response symbol did not match the requested instrument.")
    if payload.get("open") is False:
        raise OTCProviderError("This OTC instrument is closed for trading according to the broker.")
    rows = payload.get("candles")
    if not isinstance(rows, list) or not rows:
        raise OTCProviderError("OTCharts returned no candle history.")
    try:
        candles = normalize_candles(rows, max_candles=5000)
    except MarketDataError as exc:
        raise OTCProviderError(f"OTCharts candle validation failed: {exc}") from exc

    gaps = payload.get("gaps")
    if not isinstance(gaps, dict):
        raise OTCProviderError("OTCharts omitted required gap metadata; continuity cannot be verified.")
    gap_runs = gaps.get("runs")
    missing_bars = gaps.get("missingBars")
    if (isinstance(gap_runs, bool) or not isinstance(gap_runs, int)
            or isinstance(missing_bars, bool) or not isinstance(missing_bars, int)
            or gap_runs < 0 or missing_bars < 0):
        raise OTCProviderError("OTCharts returned invalid gap metadata.")

    continuous = gap_runs == 0 and missing_bars == 0
    analysis = analyze_candles(candles) if continuous else {
        "ready": False,
        "indicators": {},
        "reason": "Indicator calculation skipped because OTCharts reports missing candle bars.",
    }
    return {
        "source": "OTCharts",
        "venue": "otc",
        "market_type": "POCKET_OPTION_OTC",
        "symbol": symbol,
        "timeframe_seconds": tf,
        "count": len(candles),
        "candles": candles,
        "gaps": {"runs": gap_runs, "missingBars": missing_bars},
        "continuous": continuous,
        "indicators": analysis.get("indicators", {}),
        "analysis_ready": analysis.get("ready", False),
        "analysis_reason": analysis.get("reason", ""),
        "broker_timezone": "UTC+2",
        "timestamp_note": "Provider Unix timestamps are preserved. Align Pocket Option UTC+2 broker time before joining to other feeds.",
        "otc": True,
        "notice": "Broker-generated Pocket Option OTC quotes; not the real Forex market. No substitution with standard FX data.",
    }
