import unittest

from backend.market_data import MarketDataError, normalize_candles


class MarketDataTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"timestamp": 1700000000, "open": 10, "high": 12, "low": 9, "close": 11, "volume": 4},
            {"timestamp": 1700000060, "open": 11, "high": 13, "low": 10, "close": 12, "volume": 5},
        ]

    def test_valid_rows_are_normalized(self):
        result = normalize_candles(self.rows)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["timestamp"], 1700000000)
        self.assertEqual(result[1]["close"], 12.0)

    def test_millisecond_timestamps_are_normalized(self):
        rows = [{"timestamp": 1700000000000, "open": 10, "high": 12, "low": 9, "close": 11}]
        self.assertEqual(normalize_candles(rows)[0]["timestamp"], 1700000000)

    def test_timezone_aware_iso_timestamp_is_supported(self):
        rows = [{"timestamp": "2023-11-14T22:13:20Z", "open": 10, "high": 12, "low": 9, "close": 11}]
        self.assertEqual(normalize_candles(rows)[0]["timestamp"], 1700000000)

    def test_empty_data_is_rejected(self):
        with self.assertRaises(MarketDataError):
            normalize_candles([])

    def test_inconsistent_ohlc_is_rejected(self):
        rows = [{"timestamp": 1700000000, "open": 10, "high": 9, "low": 8, "close": 11}]
        with self.assertRaises(MarketDataError):
            normalize_candles(rows)

    def test_out_of_order_timestamps_are_rejected(self):
        rows = list(reversed(self.rows))
        with self.assertRaises(MarketDataError):
            normalize_candles(rows)

    def test_non_finite_prices_are_rejected(self):
        rows = [{"timestamp": 1700000000, "open": 10, "high": float("nan"), "low": 9, "close": 11}]
        with self.assertRaises(MarketDataError):
            normalize_candles(rows)

    def test_oversized_batch_is_rejected(self):
        with self.assertRaises(MarketDataError):
            normalize_candles(self.rows, max_candles=1)


if __name__ == "__main__":
    unittest.main()
