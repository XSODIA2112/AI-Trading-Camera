# Polymarket AI Analyzer

A read-only Polymarket market-data dashboard and experimental signal monitor. The previous camera/Forex application is replaced on this branch; the original project remains on `main`.

## What it does

- Discovers active markets through the public Gamma API.
- Reads public CLOB order books for YES/NO outcome tokens.
- Calculates spread and top-of-book depth imbalance.
- Displays a conservative `YES_BIAS`, `NO_BIAS`, or `WAIT` observation with the underlying measurements.
- Keeps all trading disabled. No wallet, private key, order placement, or automatic execution is implemented.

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

The app intentionally does not send orders. Public data can be delayed, incomplete, thinly traded, or change between requests.

## Signal limitations

The initial signal is a transparent order-book heuristic, not a trained AI model or a forecast. It uses only the visible top five bid/ask levels and spread. It does not account for fees, slippage, hidden liquidity, news, resolution risk, or market manipulation. `YES_BIAS` / `NO_BIAS` are research labels, not instructions to trade. If the book is missing, crossed, too wide, or too thin, the result is `WAIT`.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Roadmap

1. Add pagination, category filters, and market search.
2. Add WebSocket live updates with reconnect and heartbeat handling.
3. Store snapshots and build replay/backtesting.
4. Evaluate signals out-of-sample before considering any execution features.
