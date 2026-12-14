import unittest

from autosim import compare, generate, predict, prices, replay


class AutoSimTests(unittest.TestCase):
    def test_synthetic_is_deterministic(self):
        csv = generate(25, 7)
        self.assertEqual(csv, generate(25, 7))
        self.assertNotEqual(csv, generate(25, 8))
        self.assertEqual(len(prices(csv.encode())), 25)

    def test_reject_duplicate_and_nonfinite(self):
        csv = "timestamp,close\n2025-01-01T00:00:00Z,1\n2025-01-01T00:00:00Z,2\n"
        with self.assertRaisesRegex(ValueError, "increase strictly"):
            prices(csv.encode())
        with self.assertRaisesRegex(ValueError, "finite"):
            prices(csv.replace(",1", ",nan").encode())

    def test_execution_lag_and_costs(self):
        bars = [100, 110, 150, 180]
        report = replay(bars, "trend", 0)
        self.assertEqual(report["equity"][:3], [1, 1, 1])
        self.assertEqual(report["fills"], 2)
        self.assertAlmostEqual(report["net_return_pct"], 20)
        self.assertAlmostEqual(replay(bars, "trend", 100)["net_return_pct"],
                               (1.2 * 0.99**2 - 1) * 100)

    def test_no_trade_from_future_and_no_last_bar_entry(self):
        self.assertEqual(replay([110, 100, 1000, 2000], "trend", 0)["fills"], 0)

    def test_prediction_baselines(self):
        self.assertEqual(predict([10, 11, 12, 13, 14], 2),
                         dict(window=2, forecasts=2, drift_mae=0.0, flat_mae=1.0))
        flat = predict([10, 10, 10, 10], 2)
        self.assertEqual(flat["drift_mae"], flat["flat_mae"])
        with self.assertRaises(ValueError):
            predict([10, 10, 10], 2)

    def test_comparison_requires_matching_input_and_cost(self):
        info = dict(schema="autosim-replay-v1", data_sha256="same")
        a = dict(replay([10, 11, 12, 13], "trend", 0), **info)
        b = dict(replay([10, 11, 12, 13], "hold", 0), **info)
        self.assertEqual(compare(a, b)["net_return_diff_pp"], 0)
        with self.assertRaisesRegex(ValueError, "data_sha256"):
            compare(a, dict(b, data_sha256="different"))
        with self.assertRaisesRegex(ValueError, "cost_bps"):
            compare(a, dict(b, cost_bps=10))


if __name__ == "__main__":
    unittest.main()
