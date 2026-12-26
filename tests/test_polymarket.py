import unittest

from backend.polymarket import _normalize_market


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


if __name__ == "__main__":
    unittest.main()
