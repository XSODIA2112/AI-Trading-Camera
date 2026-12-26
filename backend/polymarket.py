"""Read-only clients for Polymarket public market-data APIs."""
from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"


class PolymarketAPIError(RuntimeError):
    pass


def _get_json(base: str, path: str, params: dict | None = None):
    query = f"?{urlencode(params)}" if params else ""
    request = Request(
        f"{base}{path}{query}",
        headers={"User-Agent": "Polymarket-AI-Analyzer/1.0", "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=12) as response:
            return json.loads(response.read().decode("utf-8"))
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
    """Fetch sampled historical prices for one outcome token (fidelity in minutes)."""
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
    payload = _get_json(CLOB, "/prices-history", {
        "market": token_id,
        "startTs": start_ts,
        "endTs": end_ts,
        "fidelity": fidelity,
    })
    if not isinstance(payload, dict) or not isinstance(payload.get("history"), list):
        raise PolymarketAPIError("Unexpected price-history response")
    return payload["history"]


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
    token_ids = _as_list(item.get("clobTokenIds"))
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
        "active": bool(item.get("active")),
        "closed": bool(item.get("closed")),
        "volume_24h": item.get("volume24hr"),
        "liquidity": item.get("liquidity"),
        "end_date": item.get("endDate"),
        "tokens": tokens,
    }
