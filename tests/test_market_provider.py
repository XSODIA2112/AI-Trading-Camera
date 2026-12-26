import io
import json
import os
import unittest
from unittest.mock import patch

from backend.market_data import MarketDataError
from backend.market_provider import MarketProviderError, fetch_forex_candles


def provider_response():
    values = []
    for index in reversed(range(40)):
        close = 1.1 + index / 10000
        values.append({
            "datetime": f"2025-01-01 00:{index:02d}:00",
            "open": str(close - 0.0001),
            "high": str(close + 0.0002),
            "low": str(close - 0.0002),
            "close": str(close),
        })
    return {"meta": {"symbol": "EUR/USD"}, "values": values}


class MarketProviderTests(unittest.TestCase):
    @patch.dict(os.environ, {"TWELVE_DATA_API_KEY": "test-key"})
    @patch("backend.market_provider.urlopen")
    def test_fetches_and_normalizes_standard_fx_candles(self, mocked_urlopen):
        mocked_urlopen.return_value = io.BytesIO(json.dumps(provider_response()).encode())
        result = fetch_forex_candles("EUR/USD", "1min", 40)
        self.assertEqual(result["source"], "Twelve Data")
        self.assertEqual(result["market_type"], "FOREX_STANDARD")
        self.assertFalse(result["otc"])
        self.assertEqual(result["count"], 40)
        self.assertTrue(result["analysis_ready"])
        self.assertIn("rsi14", result["indicators"])
        self.assertLess(result["candles"][0]["timestamp"], result["candles"][-1]["timestamp"])
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "apikey test-key")
        self.assertNotIn("test-key", request.full_url)

    def test_missing_api_key_is_reported(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(MarketProviderError):
                fetch_forex_candles(api_key=None)

    @patch.dict(os.environ, {"TWELVE_DATA_API_KEY": "test-key"})
    def test_invalid_pair_is_rejected_before_network_call(self):
        with patch("backend.market_provider.urlopen") as mocked_urlopen:
            with self.assertRaises(MarketDataError):
                fetch_forex_candles("OTC/EUR", "1min", 40)
            mocked_urlopen.assert_not_called()

    @patch.dict(os.environ, {"TWELVE_DATA_API_KEY": "test-key"})
    @patch("backend.market_provider.urlopen")
    def test_provider_error_payload_is_rejected(self, mocked_urlopen):
        mocked_urlopen.return_value = io.BytesIO(
            json.dumps({"status": "error", "message": "Invalid API key"}).encode()
        )
        with self.assertRaises(MarketProviderError):
            fetch_forex_candles("EUR/USD", "1min", 40)


if __name__ == "__main__":
    unittest.main()
