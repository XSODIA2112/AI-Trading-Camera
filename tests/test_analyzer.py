import unittest

from backend.analyzer import analyze_orderbook


class AnalyzerTests(unittest.TestCase):
    def test_missing_book_fails_closed(self):
        self.assertEqual(analyze_orderbook({})["decision"], "WAIT")

    def test_balanced_book_waits(self):
        book = {
            "bids": [{"price": "0.48", "size": "100"}],
            "asks": [{"price": "0.50", "size": "100"}],
        }
        self.assertEqual(analyze_orderbook(book)["decision"], "WAIT")

    def test_bid_heavy_yes_token_maps_to_yes_bias(self):
        book = {
            "bids": [{"price": "0.48", "size": "500"}],
            "asks": [{"price": "0.50", "size": "100"}],
        }
        self.assertEqual(analyze_orderbook(book, "YES")["decision"], "YES_BIAS")

    def test_bid_heavy_no_token_maps_to_no_bias(self):
        book = {
            "bids": [{"price": "0.48", "size": "500"}],
            "asks": [{"price": "0.50", "size": "100"}],
        }
        self.assertEqual(analyze_orderbook(book, "NO")["decision"], "NO_BIAS")

    def test_ask_heavy_no_token_maps_to_yes_bias(self):
        book = {
            "bids": [{"price": "0.48", "size": "100"}],
            "asks": [{"price": "0.50", "size": "500"}],
        }
        self.assertEqual(analyze_orderbook(book, "NO")["decision"], "YES_BIAS")

    def test_wide_spread_waits_even_with_imbalance(self):
        book = {
            "bids": [{"price": "0.40", "size": "1000"}],
            "asks": [{"price": "0.50", "size": "10"}],
        }
        self.assertEqual(analyze_orderbook(book)["decision"], "WAIT")

    def test_crossed_book_waits(self):
        book = {
            "bids": [{"price": "0.60", "size": "500"}],
            "asks": [{"price": "0.50", "size": "100"}],
        }
        self.assertEqual(analyze_orderbook(book)["decision"], "WAIT")

    def test_invalid_outcome_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_orderbook({}, "MAYBE")


if __name__ == "__main__":
    unittest.main()
