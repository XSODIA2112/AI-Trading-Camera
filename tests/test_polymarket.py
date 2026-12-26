import unittest
from unittest.mock import patch

from backend.polymarket import _normalize_market, get_price_history


class NormalizeMarketTests(unittest.TestCase):
    def test_normalizes_json_encoded_outcomes_prices_and_tokens(self):
        market = _normalize_market({
            "id": 123,
            "question": "Will it happen?",
            "outcomes": '["Yes", "No"]',
            "outcomePrices": '["0.61", "0.39"]',
            "clobTokenIds": '["token-yes", "token-no"]',
            "active": True,
            "closed": False,
        })
        self.assertEqual(market["id"], "123")
        self.assertEqual(market["tokens"][0]["outcome"], "Yes")
        self.assertEqual(market["tokens"][0]["token_id"], "token-yes")
        self.assertEqual(market["tokens"][1]["price"], "0.39")

    def test_handles_missing_or_malformed_arrays(self):
        market = _normalize_market({
            "question": "Incomplete market",
            "outcomes": "not-json",
            "outcomePrices": None,
            "clobTokenIds": [],
        })
        self.assertEqual(market["tokens"], [])
        self.assertEqual(market["question"], "Incomplete market")

    def test_uses_title_when_question_is_missing(self):
        market = _normalize_market({"title": "Fallback title"})
        self.assertEqual(market["question"], "Fallback title")

    @patch("backend.polymarket._get_json")
    def test_price_history_uses_data_api_v2_and_normalizes_points(self, get_json):
        get_json.return_value = {
            "data": [{"timestamp": 100, "price": 0.42}],
            "pagination": {"next_cursor": None},
        }
        history = get_price_history("token-yes", 100, 200, fidelity=5)
        self.assertEqual(history, [{"t": 100, "p": 0.42}])
        args = get_json.call_args
        self.assertEqual(args.args[0], "https://data-api.polymarket.com")
        self.assertEqual(args.args[1], "/v2/prices-history")
        self.assertEqual(args.args[2]["token_id"], "token-yes")
        self.assertEqual(args.args[2]["bucket_seconds"], 300)

    @patch("backend.polymarket._get_json")
    def test_price_history_follows_cursor(self, get_json):
        get_json.side_effect = [
            {"data": [{"timestamp": 100, "price": 0.4}],
             "pagination": {"next_cursor": "next-page"}},
            {"data": [{"timestamp": 110, "price": 0.41}],
             "pagination": {"next_cursor": None}},
        ]
        history = get_price_history("token-yes", 100, 200, fidelity=60)
        self.assertEqual(len(history), 2)
        self.assertEqual(get_json.call_count, 2)
        self.assertEqual(get_json.call_args_list[1].args[2]["cursor"], "next-page")

    def test_price_history_rejects_more_than_366_days(self):
        with self.assertRaises(ValueError):
            get_price_history("token-yes", 1, 1 + 367 * 86400, fidelity=60)


if __name__ == "__main__":
    unittest.main()
