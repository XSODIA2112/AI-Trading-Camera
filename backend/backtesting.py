"""Historical-price backtesting with conservative, explicit execution costs."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from statistics import median


class BacktestError(ValueError):
    pass


def _finite_number(value, name, minimum=None, maximum=None):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise BacktestError(f"{name} must be numeric") from None
    if not math.isfinite(number):
        raise BacktestError(f"{name} must be finite")
    if minimum is not None and number < minimum:
        raise BacktestError(f"{name} must be at least {minimum}")
    if maximum is not None and number > maximum:
        raise BacktestError(f"{name} must be at most {maximum}")
    return number


def run_momentum_backtest(
    history,
    lookback=3,
    threshold_pct=2.0,
    hold_bars=3,
    stake_usd=10.0,
    fee_bps=0.0,
    slippage_bps=0.0,
):
    """Buy after positive lookback momentum; enter next sample and exit after N bars.

    One position at a time, long-only, fixed-dollar stake. No future prices are
    used for the signal. Entry/exit costs are applied on both sides.
    """
    try:
        lookback = int(lookback)
        hold_bars = int(hold_bars)
    except (TypeError, ValueError):
        raise BacktestError("lookback and hold_bars must be integers") from None
    if not 1 <= lookback <= 500:
        raise BacktestError("lookback must be between 1 and 500")
    if not 1 <= hold_bars <= 500:
        raise BacktestError("hold_bars must be between 1 and 500")

    threshold = _finite_number(threshold_pct, "threshold_pct", 0.01, 100.0) / 100
    stake = _finite_number(stake_usd, "stake_usd", 1.0, 1_000_000.0)
    fee = _finite_number(fee_bps, "fee_bps", 0.0, 5000.0) / 10000
    slippage = _finite_number(slippage_bps, "slippage_bps", 0.0, 5000.0) / 10000
    if fee >= 1 or slippage >= 1:
        raise BacktestError("fee and slippage must each be below 100%")

    points = []
    for point in history or []:
        try:
            timestamp = int(point["t"])
            price = float(point["p"])
            if timestamp >= 0 and math.isfinite(price) and 0 <= price <= 1:
                points.append({"t": timestamp, "p": price})
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    points.sort(key=lambda item: item["t"])
    deduped = []
    for point in points:
        if deduped and point["t"] == deduped[-1]["t"]:
            deduped[-1] = point
        else:
            deduped.append(point)
    points = deduped
    sample_gaps = [
        points[index]["t"] - points[index - 1]["t"]
        for index in range(1, len(points))
        if points[index]["t"] > points[index - 1]["t"]
    ]
    if len(points) < lookback + hold_bars + 1:
        raise BacktestError(
            f"Not enough valid history: need at least {lookback + hold_bars + 1} points; got {len(points)}"
        )

    trades = []
    equity = 0.0
    peak = 0.0
    max_drawdown = 0.0
    invested_total = 0.0
    equity_curve = [{"timestamp": points[0]["t"], "equity": 0.0}]
    i = lookback
    while i + 1 < len(points):
        reference_price = points[i - lookback]["p"]
        if reference_price <= 0:
            i += 1
            continue
        signal_return = points[i]["p"] / reference_price - 1
        if signal_return < threshold:
            i += 1
            continue

        entry_index = i + 1  # next available observation: avoids same-bar look-ahead
        exit_index = entry_index + hold_bars
        if exit_index >= len(points):
            break

        raw_entry = points[entry_index]["p"]
        raw_exit = points[exit_index]["p"]
        # Prices at 0 or 1 can be settlement values, but are not valid new entries.
        if raw_entry <= 0 or raw_entry >= 1:
            i += 1
            continue
        entry_price = min(raw_entry * (1 + slippage), 0.999999)
        # A resolved losing outcome is worth exactly zero; do not invent a price floor.
        exit_price = max(raw_exit * (1 - slippage), 0.0)
        shares = stake / (entry_price * (1 + fee))
        entry_fee = shares * entry_price * fee
        exit_fee = shares * exit_price * fee
        pnl = shares * (exit_price - entry_price) - entry_fee - exit_fee
        invested = shares * entry_price + entry_fee
        invested_total += invested
        trade_return = pnl / invested if invested else 0.0
        equity += pnl
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
        trades.append({
            "signal_time": points[i]["t"],
            "entry_time": points[entry_index]["t"],
            "exit_time": points[exit_index]["t"],
            "signal_momentum_pct": round(signal_return * 100, 4),
            "entry_price": round(raw_entry, 6),
            "exit_price": round(raw_exit, 6),
            "shares": round(shares, 6),
            "entry_fee_usd": round(entry_fee, 6),
            "exit_fee_usd": round(exit_fee, 6),
            "pnl_usd": round(pnl, 6),
            "return_pct": round(trade_return * 100, 4),
            "result": "WIN" if pnl > 0 else ("LOSS" if pnl < 0 else "FLAT"),
        })
        equity_curve.append({"timestamp": points[exit_index]["t"], "equity": round(equity, 6)})
        i = exit_index + 1

    wins = sum(1 for trade in trades if trade["pnl_usd"] > 0)
    losses = sum(1 for trade in trades if trade["pnl_usd"] < 0)
    gross_profit = sum(max(0.0, trade["pnl_usd"]) for trade in trades)
    gross_loss = abs(sum(min(0.0, trade["pnl_usd"]) for trade in trades))
    total_pnl = sum(trade["pnl_usd"] for trade in trades)
    total_fees = sum(trade["entry_fee_usd"] + trade["exit_fee_usd"] for trade in trades)

    # Same-stake buy-and-hold benchmark, using the first tradable sample and
    # the final observed/settlement sample. No-trade is the zero-PnL baseline.
    buy_hold_pnl = 0.0
    buy_hold_roi = 0.0
    for entry_index, point in enumerate(points[:-1]):
        raw_entry = point["p"]
        if not 0 < raw_entry < 1:
            continue
        raw_exit = points[-1]["p"]
        entry_exec = min(raw_entry * (1 + slippage), 0.999999)
        exit_exec = max(raw_exit * (1 - slippage), 0.0)
        benchmark_shares = stake / (entry_exec * (1 + fee))
        benchmark_entry_fee = benchmark_shares * entry_exec * fee
        benchmark_exit_fee = benchmark_shares * exit_exec * fee
        buy_hold_pnl = (
            benchmark_shares * (exit_exec - entry_exec)
            - benchmark_entry_fee - benchmark_exit_fee
        )
        benchmark_invested = benchmark_shares * entry_exec + benchmark_entry_fee
        buy_hold_roi = buy_hold_pnl / benchmark_invested * 100 if benchmark_invested else 0.0
        break

    count = len(trades)
    return {
        "strategy": "positive_momentum_next_sample_entry_fixed_horizon_v1",
        "assumptions": {
            "lookback_points": lookback,
            "momentum_threshold_pct": round(threshold * 100, 4),
            "holding_points": hold_bars,
            "stake_usd_per_trade": stake,
            "fee_bps_per_side": round(fee * 10000, 4),
            "slippage_bps_per_side": round(slippage * 10000, 4),
            "long_only": True,
            "one_position_at_a_time": True,
            "entry": "next historical observation after signal",
            "exit": "configured number of observations after entry",
            "position_sizing": "fixed USD stake per trade",
        },
        "data": {
            "valid_points": len(points),
            "start_timestamp": points[0]["t"],
            "end_timestamp": points[-1]["t"],
            "start_utc": datetime.fromtimestamp(points[0]["t"], timezone.utc).isoformat(),
            "end_utc": datetime.fromtimestamp(points[-1]["t"], timezone.utc).isoformat(),
            "median_sample_interval_seconds": median(sample_gaps) if sample_gaps else None,
            "max_sample_gap_seconds": max(sample_gaps) if sample_gaps else None,
        },
        "metrics": {
            "trades": count,
            "wins": wins,
            "losses": losses,
            "flats": count - wins - losses,
            "win_rate_pct": round(wins / count * 100, 2) if count else 0.0,
            "total_pnl_usd": round(total_pnl, 6),
            "total_fees_usd": round(total_fees, 6),
            "roi_pct": round(total_pnl / invested_total * 100, 4) if invested_total else 0.0,
            "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if gross_profit == 0 else "inf"),
            "max_drawdown_usd": round(max_drawdown, 6),
            "drawdown_method": "realized closed-trade equity only",
            "average_trade_pnl_usd": round(total_pnl / count, 6) if count else 0.0,
        },
        "benchmarks": {
            "no_trade_pnl_usd": 0.0,
            "buy_and_hold_pnl_usd": round(buy_hold_pnl, 6),
            "buy_and_hold_roi_pct": round(buy_hold_roi, 4),
        },
        "equity_curve": equity_curve,
        "trades": trades,
        "warnings": [
            "Historical price samples are not historical order books; spread and queue position are not reconstructed.",
            "This is a long-only momentum baseline, not the live order-book heuristic.",
            "Results depend on the selected sampling fidelity and can be distorted by sparse observations.",
            "Fees and slippage are user assumptions; actual market-specific costs may differ.",
            "Past performance does not predict future results.",
        ],
    }
