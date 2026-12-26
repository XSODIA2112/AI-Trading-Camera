import unittest

from backend.backtesting import BacktestError, run_momentum_backtest


class MomentumBacktestTests(unittest.TestCase):
    def test_positive_momentum_enters_on_next_sample(self):
        history = [
            {"t": 100, "p": 0.40},
            {"t": 200, "p": 0.42},
            {"t": 300, "p": 0.44},
            {"t": 400, "p": 0.47},
            {"t": 500, "p": 0.49},
            {"t": 600, "p": 0.52},
        ]
        result = run_momentum_backtest(
            history, lookback=2, threshold_pct=5, hold_bars=2,
            stake_usd=10, fee_bps=0, slippage_bps=0,
        )
        self.assertEqual(result["metrics"]["trades"], 1)
        trade = result["trades"][0]
        self.assertEqual(trade["signal_time"], 300)
        self.assertEqual(trade["entry_time"], 400)
        self.assertEqual(trade["exit_time"], 600)
        self.assertGreater(trade["pnl_usd"], 0)
        self.assertEqual(result["data"]["median_sample_interval_seconds"], 100)
        self.assertEqual(result["data"]["max_sample_gap_seconds"], 100)

    def test_costs_reduce_profit(self):
        history = [
            {"t": 1, "p": 0.40}, {"t": 2, "p": 0.42},
            {"t": 3, "p": 0.44}, {"t": 4, "p": 0.47},
            {"t": 5, "p": 0.49}, {"t": 6, "p": 0.52},
        ]
        free = run_momentum_backtest(history, lookback=2, threshold_pct=5, hold_bars=2)
        costly = run_momentum_backtest(
            history, lookback=2, threshold_pct=5, hold_bars=2,
            fee_bps=200, slippage_bps=100,
        )
        self.assertGreater(free["metrics"]["total_pnl_usd"], costly["metrics"]["total_pnl_usd"])

    def test_duplicate_timestamps_are_deduplicated(self):
        history = [
            {"t": 1, "p": 0.40}, {"t": 2, "p": 0.41},
            {"t": 2, "p": 0.42}, {"t": 3, "p": 0.44},
            {"t": 4, "p": 0.46}, {"t": 5, "p": 0.49},
        ]
        result = run_momentum_backtest(history, lookback=1, threshold_pct=1, hold_bars=1)
        self.assertEqual(result["data"]["valid_points"], 5)
        self.assertEqual(result["data"]["median_sample_interval_seconds"], 1)
        self.assertEqual(result["data"]["max_sample_gap_seconds"], 1)

    def test_bad_prices_are_ignored(self):
        history = [
            {"t": 1, "p": 0.4}, {"t": 2, "p": 1.5},
            {"t": 3, "p": 0.42}, {"t": 4, "p": 0.43},
            {"t": 5, "p": 0.44}, {"t": 6, "p": 0.45},
        ]
        result = run_momentum_backtest(history, lookback=1, threshold_pct=1, hold_bars=1)
        self.assertEqual(result["data"]["valid_points"], 5)

    def test_settlement_zero_is_counted_as_a_losing_exit(self):
        history = [
            {"t": 1, "p": 0.40}, {"t": 2, "p": 0.42},
            {"t": 3, "p": 0.44}, {"t": 4, "p": 0.47},
            {"t": 5, "p": 0.49}, {"t": 6, "p": 0.0},
        ]
        result = run_momentum_backtest(
            history, lookback=2, threshold_pct=5, hold_bars=2,
            fee_bps=0, slippage_bps=0,
        )
        self.assertEqual(result["metrics"]["trades"], 1)
        self.assertEqual(result["trades"][0]["exit_price"], 0.0)
        self.assertAlmostEqual(result["trades"][0]["pnl_usd"], -10.0, places=6)

    def test_insufficient_history_fails(self):
        with self.assertRaises(BacktestError):
            run_momentum_backtest([{"t": 1, "p": 0.4}, {"t": 2, "p": 0.5}], lookback=2)

    def test_invalid_cost_is_rejected(self):
        with self.assertRaises(BacktestError):
            run_momentum_backtest([{"t": i, "p": 0.4 + i * 0.01} for i in range(10)], fee_bps=10000)


if __name__ == "__main__":
    unittest.main()
