"""Transparent, deliberately conservative order-book heuristic."""
from __future__ import annotations


def _levels(raw, reverse=False):
    levels = []
    for level in raw or []:
        try:
            price = float(level["price"])
            size = float(level["size"])
            if 0 < price < 1 and size > 0:
                levels.append((price, size))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(levels, key=lambda item: item[0], reverse=reverse)


def analyze_orderbook(book: dict):
    bids = _levels(book.get("bids"), reverse=True)
    asks = _levels(book.get("asks"))
    if not bids or not asks:
        return {"decision": "WAIT", "reason": "Order book is missing bids or asks."}

    best_bid, best_ask = bids[0][0], asks[0][0]
    spread = best_ask - best_bid
    if best_ask <= best_bid:
        return {"decision": "WAIT", "reason": "Order book is crossed or invalid."}

    bid_depth = sum(size for _, size in bids[:5])
    ask_depth = sum(size for _, size in asks[:5])
    total = bid_depth + ask_depth
    if total <= 0:
        return {"decision": "WAIT", "reason": "Insufficient visible liquidity."}

    imbalance = bid_depth / total
    midpoint = (best_bid + best_ask) / 2
    if spread > 0.04:
        decision, reason = "WAIT", "Spread is wider than the configured 4-cent safety limit."
    elif total < 100:
        decision, reason = "WAIT", "Top-five visible depth is too thin for this prototype."
    elif imbalance >= 0.65:
        decision, reason = "YES_BIAS", "Visible bid depth materially exceeds ask depth."
    elif imbalance <= 0.35:
        decision, reason = "NO_BIAS", "Visible ask depth materially exceeds bid depth."
    else:
        decision, reason = "WAIT", "Order-book depth is not sufficiently one-sided."

    return {
        "decision": decision,
        "reason": reason,
        "best_bid": round(best_bid, 4),
        "best_ask": round(best_ask, 4),
        "midpoint": round(midpoint, 4),
        "spread": round(spread, 4),
        "bid_depth_top5": round(bid_depth, 2),
        "ask_depth_top5": round(ask_depth, 2),
        "bid_imbalance": round(imbalance, 4),
        "sampled_levels": {"bids": len(bids), "asks": len(asks)},
        "model": "top5_orderbook_heuristic_v1",
        "is_trading_instruction": False,
    }
