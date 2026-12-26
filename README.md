# Polymarket AI Analyzer

A read-only Polymarket market-data dashboard and experimental research toolkit. The previous camera/Forex application remains preserved on `main`; this branch contains the Polymarket rebuild.

## Features

- Discover active markets through the public Gamma API.
- Read public CLOB order books for YES/NO outcome tokens.
- Stream public order-book snapshots, best bid/ask, and last-trade updates over Polymarket's market WebSocket.
- Reconnect the live feed with capped exponential backoff and send the documented application heartbeat.
- Analyze visible order-book depth and spread with a transparent, conservative heuristic.
- Backtest a separate long-only momentum baseline using actual historical token-price samples from Polymarket Data API v2 `/v2/prices-history`.
- Normalize outcome token identifiers according to market version: `clobTokenIds` for V1 and `positionIds` for V2.
- Provide an optional manual live smoke test for Gamma, CLOB order books, and Data API v2.
- Show trade-by-trade results, win rate, net P/L, ROI, profit factor, and maximum drawdown.
- Configure date range, historical sampling fidelity, momentum lookback/threshold, holding period, stake, fees, and slippage.
- Include unit tests and GitHub Actions CI.

## Requirements

- Python 3.11+
- No third-party Python packages required for the backend or tests.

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

## Historical backtesting

Choose a market and click **Backtest YES** or **Backtest NO**. Configure the sampling interval and assumptions in the backtest panel.

The backtest downloads real historical sampled prices from Polymarket Data API v2:

`GET https://data-api.polymarket.com/v2/prices-history?token_id={token_id}&start={unix}&end={unix}&bucket_seconds={seconds}&limit=10000`

The v2 response is cursor-paginated. The implementation follows each cursor and splits ranges into 14-day windows (below the documented 15-day explicit-window cap), supporting requested ranges up to 366 days. The UI asks for fidelity in minutes and converts it to `bucket_seconds` for the API. The API's historical retention varies by sampling resolution and token; requesting a long range does not guarantee that fine-grained data exists for the whole period. The report uses the timestamps actually returned.

### Baseline strategy definition

- Long-only momentum: generate a signal when the token price has risen by at least the configured threshold over the configured lookback points.
- Avoid same-sample look-ahead: enter at the next available historical observation after the signal.
- Exit after the configured number of observations.
- Hold one position at a time; use a fixed USD stake per trade.
- Apply the configured fee and slippage assumptions on both entry and exit.
- Report net P/L, ROI, win rate, profit factor, average trade P/L, fees, and realized maximum drawdown.
- Compare the strategy with a same-stake buy-and-hold benchmark and a no-trade (zero P/L) baseline.
- Retain 0/1 settlement observations as possible exits; they are not accepted as new entry prices.

This is deliberately a separate historical-price baseline. The live dashboard's order-book imbalance heuristic is **not** claimed to be backtested: historical price samples are not historical order-book snapshots and cannot reconstruct spread, queue position, or depth at each past moment.

### Important limitations

- Historical samples can be sparse or unavailable for a requested interval; the selected fidelity changes the number and timing of observations. A requested 366-day range is a query limit, not a promise of 366 days of retained samples.
- Fee and slippage values are assumptions entered by the user, not a guarantee of actual execution costs.
- The prototype uses fixed-horizon exits and does not model partial fills, limit-order queue priority, or market impact. It includes observed 0/1 settlement points as exit values when present.
- A positive backtest is not proof of future profitability. Use out-of-sample periods and compare against a no-trade baseline before drawing conclusions.

## Data sources

- Gamma: `https://gamma-api.polymarket.com` — market discovery and metadata.
- CLOB: `https://clob.polymarket.com` — public order-book snapshots.
- Data API v2: `https://data-api.polymarket.com/v2/prices-history` — paginated historical outcome-token price series.
- Market WebSocket: `wss://ws-subscriptions-clob.polymarket.com/ws/market` — public live market events.

See the [Polymarket market-data documentation](https://docs.polymarket.com/market-data) for API details.

## Trading and security

- Order placement is intentionally disabled.
- No wallet connection, private key, API secret, or signing logic is present.
- Do not expose the development server to an untrusted network.

## Tests

```bash
python -m compileall -q backend tests scripts
python -m unittest discover -s tests -v
```

GitHub Actions runs compile and unit checks for pushes to `polymarket-v1` and pull requests targeting `main`. To test the live public APIs manually, run `python -m scripts.smoke_polymarket` locally or trigger the workflow manually from the GitHub Actions tab. The smoke test is separate from normal CI to avoid making every unit-test run depend on external API availability.

## Roadmap

1. Persist historical snapshots and build walk-forward/out-of-sample evaluation.
2. Add a no-trade benchmark and benchmark comparisons.
3. Add market-specific fee configuration and better execution/slippage models.
4. Add alerts and configurable research filters after data quality is verified.
5. Consider execution only as a separate, opt-in project with explicit risk controls and user confirmation.
