import io
import json
import os
import unittest
from unittest.mock import patch

from backend.market_data import MarketDataError
from backend.otc_provider import OTCProviderError, fetch_otc_candles, fetch_otc_symbols


def candles_payload(gaps=None, opened=True):
    rows = []
    for index in range(40):
        close = 1.1 + index * 0.0001
        rows.append({
            "time": 1788100000 + index * 60,
            "open": close - 0.00005,
            "high": close + 0.0001,
            "low": close - 0.0001,
            "close": close,
        })
    return {
        "venue": "otc", "symbol": "EURUSD_otc", "open": opened,
        "candles": rows, "count": len(rows), "gaps": gaps or {"runs": 0, "missingBars": 0},
    }


class OTCProviderTests(unittest.TestCase):
    @patch.dict(os.environ, {"OTCHARTS_API_KEY": "test-secret"})
    @patch("backend.otc_provider.urlopen")
    def test_fetches_and_labels_pocket_option_otc_candles(self, mocked):
        mocked.return_value = io.BytesIO(json.dumps(candles_payload()).encode())
        result = fetch_otc_candles()
        self.assertEqual(result["market_type"], "POCKET_OPTION_OTC")
        self.assertTrue(result["otc"])
        self.assertEqual(result["count"], 40)
        self.assertTrue(result["analysis_ready"])
        self.assertEqual(result["broker_timezone"], "UTC+2")
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertNotIn("test-secret", request.full_url)

    @patch.dict(os.environ, {"OTCHARTS_API_KEY": "test-secret"})
    @patch("backend.otc_provider.urlopen")
    def test_missing_bars_disable_indicators(self, mocked):
        mocked.return_value = io.BytesIO(json.dumps(candles_payload({"runs": 1, "missingBars": 3})).encode())
        result = fetch_otc_candles()
        self.assertFalse(result["continuous"])
        self.assertFalse(result["analysis_ready"])
        self.assertEqual(result["indicators"], {})

    def test_missing_key_is_a_clear_configuration_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(OTCProviderError):
                fetch_otc_candles()

    def test_rejects_non_otc_symbols_before_network(self):
        with patch.dict(os.environ, {"OTCHARTS_API_KEY": "test-secret"}):
            with patch("backend.otc_provider.urlopen") as mocked:
                with self.assertRaises(MarketDataError):
                    fetch_otc_candles("EUR/USD")
                mocked.assert_not_called()

    @patch.dict(os.environ, {"OTCHARTS_API_KEY": "test-secret"})
    @patch("backend.otc_provider.urlopen")
    def test_rejects_closed_instrument(self, mocked):
        mocked.return_value = io.BytesIO(json.dumps(candles_payload(opened=False)).encode())
        with self.assertRaises(OTCProviderError):
            fetch_otc_candles()

    @patch.dict(os.environ, {"OTCHARTS_API_KEY": "test-secret"})
    @patch("backend.otc_provider.urlopen")
    def test_reads_otc_symbol_catalogue(self, mocked):
        mocked.return_value = io.BytesIO(json.dumps({
            "venue": "otc", "count": 2,
            "symbols": [
                {"symbol": "EURUSD_otc", "name": "EUR/USD OTC", "open": True, "payout": 89},
                {"symbol": "EUR/USD", "name": "Standard FX"},
            ],
        }).encode())
        result = fetch_otc_symbols()
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["symbols"][0]["symbol"], "EURUSD_otc")

    @patch.dict(os.environ, {"OTCHARTS_API_KEY": "test-secret"})
    @patch("backend.otc_provider.urlopen")
    def test_missing_gap_metadata_fails_closed(self, mocked):
        payload = candles_payload()
        payload.pop("gaps")
        mocked.return_value = io.BytesIO(json.dumps(payload).encode())
        with self.assertRaises(OTCProviderError):
            fetch_otc_candles()

    def test_rejects_unsupported_timeframe(self):
        with self.assertRaises(MarketDataError):
            fetch_otc_candles(tf=7)


if __name__ == "__main__":
    unittest.main()
