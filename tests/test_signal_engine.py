import unittest
from backend.signal_engine import make_signal

class SignalEngineTests(unittest.TestCase):
    def test_missing_chart_returns_wait(self):
        result = make_signal({"detected": False, "reason": "not found"}, {"ready": False, "reason": "no candles"})
        self.assertEqual(result["decision"], "WAIT")
        self.assertIsNone(result["entry"])
        self.assertIsNone(result["confidence"])

    def test_even_ready_inputs_do_not_enable_trading_signal(self):
        result = make_signal({"detected": True}, {"ready": True})
        self.assertEqual(result["decision"], "WAIT")

if __name__ == "__main__":
    unittest.main()
