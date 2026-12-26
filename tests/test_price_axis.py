import unittest

from backend.price_axis import calibrate_price_axis, price_at_y


class PriceAxisTests(unittest.TestCase):
    def test_calibrates_linear_price_axis_from_two_ticks(self):
        result = calibrate_price_axis([
            {"y": 100, "price": 1.0780},
            {"y": 200, "price": 1.0760},
        ])
        self.assertAlmostEqual(price_at_y(result, 150), 1.0770, places=8)
        self.assertEqual(result["tick_count"], 2)

    def test_uses_multiple_ticks_to_reduce_pixel_noise(self):
        result = calibrate_price_axis([
            {"y": 100, "price": 1.0780},
            {"y": 200, "price": 1.0760},
            {"y": 300, "price": 1.0740},
        ])
        self.assertAlmostEqual(price_at_y(result, 250), 1.0750, places=8)

    def test_rejects_too_few_ticks(self):
        with self.assertRaises(ValueError):
            calibrate_price_axis([{"y": 100, "price": 1.0780}])

    def test_rejects_inconsistent_ticks(self):
        with self.assertRaises(ValueError):
            calibrate_price_axis([
                {"y": 100, "price": 1.0780},
                {"y": 200, "price": 1.0760},
                {"y": 300, "price": 1.0775},
            ])

    def test_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            calibrate_price_axis([
                {"y": 100, "price": 1.0780},
                {"y": float("nan"), "price": 1.0760},
            ])


if __name__ == "__main__":
    unittest.main()
