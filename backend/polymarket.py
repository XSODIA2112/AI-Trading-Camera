"""Read-only clients for Polymarket public market-data APIs."""
from __future__ import annotations

import gzip
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
DATA_API = "https://data-api.polymarket.com"


class PolymarketAPIError(RuntimeError):
    pass


def _get_json(base: str, path: str, params: dict | None = None):
    query = f"?{urlencode(params)}" if params else ""
    request = Request(
        f"{base}{path}{query}",
        headers={
            "User-Agent": "Polymarket-AI-Analyzer/1.0",
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            body = response.read()
            if response.headers.get("Content-Encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
            return json.loads(body.decode("utf-8"))
    except Exception as exc:
        raise PolymarketAPIError(f"Polymarket API request failed: {exc}") from exc


def list_markets(limit: int = 50):
    limit = max(1, min(int(limit), 100))
    payload = _get_json(GAMMA, "/markets", {
        "active": "true", "closed": "false", "limit": limit,
        "order": "volume24hr", "ascending": "false",
    })
    if not isinstance(payload, list):
        raise PolymarketAPIError("Unexpected markets response")
    return [_normalize_market(item) for item in payload if isinstance(item, dict)]


def get_book(token_id: str):
    if not token_id or len(token_id) > 200:
        raise ValueError("A valid outcome token_id is required")
    payload = _get_json(CLOB, "/book", {"token_id": token_id})
    if not isinstance(payload, dict):
        raise PolymarketAPIError("Unexpected order-book response")
    return payload


def get_price_history(token_id: str, start_ts: int, end_ts: int, fidelity: int = 60):
    """Fetch paginated Data API v2 price history; fidelity is requested in minutes."""
    if not token_id or len(token_id) > 200:
        raise ValueError("A valid outcome token_id is required")
    try:
        start_ts, end_ts, fidelity = int(start_ts), int(end_ts), int(fidelity)
    except (TypeError, ValueError):
        raise ValueError("start_ts, end_ts, and fidelity must be integers") from None
    if start_ts <= 0 or end_ts <= start_ts:
        raise ValueError("end_ts must be greater than a positive start_ts")
    if end_ts - start_ts > 366 * 24 * 60 * 60:
        raise ValueError("Backtest date range cannot exceed 366 days")
    if not 1 <= fidelity <= 1440:
        raise ValueError("fidelity must be between 1 and 1440 minutes")

    bucket_seconds = fidelity * 60
    # Data API v2 explicit windows are limited to 15 days. Split larger
    # requests into 14-day windows and follow each window's opaque cursor.
    window_seconds = 14 * 24 * 60 * 60
    history = []
    window_start = start_ts
    while window_start < end_ts:
        window_end = min(window_start + window_seconds, end_ts)
        cursor = None
        seen_cursors = set()
        while True:
            params = {
                "token_id": token_id,
                "start": window_start,
                "end": window_end,
                "bucket_seconds": bucket_seconds,
                "limit": 10000,
            }
            if cursor:
                params["cursor"] = cursor
            payload = _get_json(DATA_API, "/v2/prices-history", params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise PolymarketAPIError("Unexpected Data API v2 price-history response")
            for point in payload["data"]:
                if not isinstance(point, dict):
                    continue
                timestamp = point.get("timestamp")
                price = point.get("price")
                if timestamp is not None and price is not None:
                    try:
                        point_timestamp = int(timestamp)
                    except (TypeError, ValueError, OverflowError):
                        continue
                    # Keep the API's documented [start, end) range exact.
                    if start_ts <= point_timestamp < end_ts:
                        history.append({"t": point_timestamp, "p": price})
            pagination = payload.get("pagination") or {}
            next_cursor = pagination.get("next_cursor")
            if not next_cursor:
                break
            if next_cursor in seen_cursors:
                raise PolymarketAPIError("Price-history pagination cursor repeated")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        window_start = window_end
    return history


def _as_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except (ValueError, TypeError):
            return []
    return []


def _normalize_market(item: dict):
    outcomes = _as_list(item.get("outcomes"))
    prices = _as_list(item.get("outcomePrices"))
    version = str(item.get("version") or ("v1" if item.get("clobTokenIds") else "")).lower()
    if version == "v2":
        # Polymarket Protocol V2 markets use positionIds, not CTF clobTokenIds.
        token_ids = _as_list(item.get("positionIds"))
    elif version == "v1":
        token_ids = _as_list(item.get("clobTokenIds"))
    else:
        version = "unsupported"
        token_ids = []
    tokens = []
    for index, outcome in enumerate(outcomes):
        tokens.append({
            "outcome": str(outcome),
            "token_id": str(token_ids[index]) if index < len(token_ids) else "",
            "price": prices[index] if index < len(prices) else None,
        })
    return {
        "id": str(item.get("id", "")),
        "question": item.get("question") or item.get("title") or "Untitled market",
        "slug": item.get("slug", ""),
        "version": version or "unsupported",
        "active": bool(item.get("active")),
        "closed": bool(item.get("closed")),
        "volume_24h": item.get("volume24hr"),
        "liquidity": item.get("liquidity"),
        "end_date": item.get("endDate"),
        "tokens": tokens,
    }
