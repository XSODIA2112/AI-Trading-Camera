"""Optional live smoke test for Polymarket's public, read-only APIs.

Run manually with: python -m scripts.smoke_polymarket
"""
from __future__ import annotations

import time

from backend.polymarket import PolymarketAPIError, get_book, get_price_history, list_markets


def main():
    markets = list_markets(100)
    if not markets:
        raise SystemExit("Gamma API returned no active markets.")

    candidates = [
        (market, token)
        for market in markets
        for token in market["tokens"]
        if token.get("token_id")
    ]
    if not candidates:
        raise SystemExit("No active market returned a supported outcome token ID.")

    end_ts = int(time.time())
    start_ts = end_ts - 14 * 24 * 60 * 60
    failures = []
    for market, token in candidates[:12]:
        try:
            book = get_book(token["token_id"])
            if not isinstance(book, dict) or not isinstance(book.get("bids"), list) or not isinstance(book.get("asks"), list):
                raise PolymarketAPIError("CLOB returned an unexpected order-book shape")
            history = get_price_history(token["token_id"], start_ts, end_ts, fidelity=60)
            if not history:
                failures.append(f"{market['question']}: no 60-minute samples in the last 14 days")
                continue
            print("PASS: Gamma market discovery")
            print(f"PASS: CLOB order book ({len(book['bids'])} bids, {len(book['asks'])} asks)")
            print(f"PASS: Data API v2 historical prices ({len(history)} samples)")
            print(f"Market: {market['question']}")
            print(f"Market schema: {market['version']}; outcome: {token['outcome']}")
            print("No wallet, signing, or order-placement endpoints were called.")
            return
        except (PolymarketAPIError, ValueError) as exc:
            failures.append(f"{market['question']}: {exc}")

    print("Tried up to 12 active outcome tokens; none returned usable 60-minute history.")
    for failure in failures[-12:]:
        print(f"- {failure}")
    raise SystemExit("Live smoke test could not validate a market with historical samples.")


if __name__ == "__main__":
    main()
