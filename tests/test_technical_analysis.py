import unittest

from backend.technical_analysis import MIN_CANDLES, analyze_candles


def rising_candles(count=40):
    candles = []
    for index in range(count):
        close = 100 + index
        candles.append({
            "timestamp": 1_700_000_000 + index * 60,
            "open": close - 0.25,
            "high": close + 1,
            "low": close - 1,
            "close": close,
        })
    return candles


class TechnicalAnalysisTests(unittest.TestCase):
    def test_requires_minimum_candle_history(self):
        result = analyze_candles(rising_candles(MIN_CANDLES - 1))
        self.assertFalse(result["ready"])
        self.assertEqual(result["indicators"], {})

    def test_calculates_expected_indicator_set(self):
        result = analyze_candles(rising_candles())
        self.assertTrue(result["ready"])
        self.assertEqual(
            set(result["indicators"]),
            {
                "sma20", "ema12", "ema26", "rsi14",
                "macd", "macd_signal", "macd_histogram", "atr14",
            },
        )
        self.assertEqual(result["indicators"]["rsi14"], 100.0)
        self.assertGreater(result["indicators"]["ema12"], result["indicators"]["ema26"])
        self.assertGreater(result["indicators"]["atr14"], 0)

    def test_rejects_inconsistent_ohlc(self):
        candles = rising_candles()
        candles[-1]["high"] = candles[-1]["close"] - 1
        with self.assertRaises(ValueError):
            analyze_candles(candles)

    def test_rejects_non_finite_values(self):
        candles = rising_candles()
        candles[-1]["close"] = float("nan")
        with self.assertRaises(ValueError):
            analyze_candles(candles)


if __name__ == "__main__":
    unittest.main()
