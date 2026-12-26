# Polymarket AI Analyzer

A read-only Polymarket market-data dashboard and experimental signal monitor. The previous camera/Forex application is replaced on this branch; the original project remains on `main`.

## Features

- Discovers active markets through the public Gamma API.
- Reads public CLOB order books for YES/NO outcome tokens.
- Streams public order-book snapshots, best bid/ask, and last-trade updates over Polymarket's market WebSocket.
- Reconnects the live feed with capped exponential backoff and sends the documented 10-second application heartbeat.
- Calculates spread and top-of-book depth imbalance on demand.
- Displays a conservative `YES_BIAS`, `NO_BIAS`, or `WAIT` observation with the underlying measurements. The selected token outcome is passed into the analyzer so pressure on a NO token is not mislabeled as YES pressure.
- Includes unit tests and a GitHub Actions CI workflow.

## Requirements

- Python 3.11+
- No third-party Python packages required for the backend.

## Run

```bash
python -m backend.server
```

Open http://127.0.0.1:8000.

To expose the dashboard on your local network, run with an explicit host:

```bash
HOST=0.0.0.0 PORT=8000 python -m backend.server
```

Only do this on a trusted network. The server is read-only and does not need API keys for public market data.

## Data sources

- Gamma: `https://gamma-api.polymarket.com` — market discovery and metadata.
- CLOB: `https://clob.polymarket.com` — public order-book snapshots.
- Market WebSocket: `wss://ws-subscriptions-clob.polymarket.com/ws/market` — public live market events.

No API key is required for these public read-only endpoints.

## Signal limitations

The initial signal is a transparent order-book heuristic, not a trained AI model or a forecast. It uses only the visible top five bid/ask levels and spread, and maps pressure on the selected YES/NO token back to the corresponding market outcome. It does not account for fees, slippage, hidden liquidity, news, resolution risk, or market manipulation. `YES_BIAS` / `NO_BIAS` are research labels, not instructions to trade. If the book is missing, crossed, too wide, or too thin, the result is `WAIT`.

Live WebSocket prices are indicative display values. The analysis panel fetches a fresh REST order-book snapshot when opened; the book may change before a user could act.

## Trading and security

- Order placement is intentionally disabled.
- No wallet connection, private key, API secret, or signing logic is present.
- Do not expose the development server to an untrusted network.

## Tests

```bash
python -m compileall -q backend tests
python -m unittest discover -s tests -v
```

GitHub Actions runs these checks for pushes to `polymarket-v1` and pull requests targeting `main`.

## Roadmap

1. Add market search, categories, and keyset pagination.
2. Persist market snapshots and build replay/backtesting.
3. Evaluate strategies out-of-sample with fees, slippage, and resolution outcomes.
4. Add alerting and configurable research filters after data quality is verified.
5. Consider execution only as a separate, opt-in project with explicit risk controls and user confirmation.
