"""CPU regression checks; deterministic fixtures, not paper measurements.

Run from the repository root with unittest discovery after saving this file
under tests/test_statistics.py. No models, GPU, network, or output files.
"""
import math
import unittest

import numpy as np

from pnrg.core.thresholds import (
    calibrate_thresholds, evaluate_sample, summarize_benchmark_metrics,
)

METRIC = "Int_MSE"


def one_probe(values):
    return [{METRIC: {2: float(value)}} for value in values]


def calibrate(values, rule="upper", sigma=2.0):
    return calibrate_thresholds(one_probe(values), sigma_factor=sigma,
                                selected_probe_values=[2],
                                metric_rules={METRIC: rule})


def decide(value, thresholds, rule="upper"):
    decisions, _ = evaluate_sample({METRIC: {2: float(value)}}, thresholds, [2],
                                   metric_rules={METRIC: rule})
    return decisions[METRIC]


class CalibrationTests(unittest.TestCase):
    def test_six_percent_floor_boundaries(self):
        # Both sides of the first two integer boundaries are covered.
        for n, removed in [(1, 0), (5, 0), (16, 0), (17, 1), (20, 1),
                           (30, 1), (33, 1), (34, 2), (50, 3),
                           (75, 4), (100, 6), (200, 12)]:
            with self.subTest(n=n):
                t = calibrate(range(n))[METRIC][2]
                self.assertEqual(t["calibration_count"], n)
                self.assertEqual(t["trim_count"], removed)
                self.assertEqual(t["trimmed_count"], n - removed)
                self.assertEqual(t["trim_side"], "upper")

    def test_upper_tail_population_std_and_order_independence(self):
        # Removing three upper outliers leaves 1,...,47: mean=24,
        # population variance=(47**2-1)/12=184.
        values = list(range(1, 48)) + [1000, 2000, 3000]
        t = calibrate(values)[METRIC][2]
        self.assertEqual(t["mu"], 24.0)
        self.assertAlmostEqual(t["std"], math.sqrt(184), places=14)
        self.assertAlmostEqual(t["upper"], 24 + 2 * math.sqrt(184), places=14)
        self.assertAlmostEqual(t["lower"], 24 - 2 * math.sqrt(184), places=14)
        self.assertEqual(calibrate(values), calibrate(list(reversed(values))))


class DecisionTests(unittest.TestCase):
    def setUp(self):
        # No trimming: mean=1, std=1, bounds=-1 and 3.
        self.calibration = [0, 0, 2, 2]

    def test_upper_strict_boundary_and_direction(self):
        t = calibrate(self.calibration, "upper")
        for score in [-100, -1, 0, 3]:
            self.assertFalse(decide(score, t, "upper")["pred"])
        result = decide(np.nextafter(3.0, np.inf), t, "upper")
        self.assertTrue(result["pred"])
        self.assertEqual(result["side"], "high")

    def test_lower_strict_boundary_and_direction(self):
        t = calibrate(self.calibration, "lower")
        for score in [-1, 0, 3, 100]:
            self.assertFalse(decide(score, t, "lower")["pred"])
        result = decide(np.nextafter(-1.0, -np.inf), t, "lower")
        self.assertTrue(result["pred"])
        self.assertEqual(result["side"], "low")

    def test_two_sided_strict_boundaries(self):
        t = calibrate(self.calibration, "two_sided")
        for score in [-1, 1, 3]:
            self.assertFalse(decide(score, t, "two_sided")["pred"])
        self.assertEqual(decide(-2, t, "two_sided")["side"], "low")
        self.assertEqual(decide(4, t, "two_sided")["side"], "high")

    def test_multi_probe_or_and_standardized_risk_selection(self):
        data = [{METRIC: {2: 0.0, 4: 0.0}}, {METRIC: {2: 2.0, 4: 4.0}}]
        t = calibrate_thresholds(data, 2.0, [2, 4], {METRIC: "upper"})
        # Bounds=3 and 6. Either probe can alarm while the other equals
        # its boundary. With two alarms, standardized excess picks the probe.
        cases = [((3.0, 6.0), False, 0, None),
                 ((3.5, 6.0), True, 1, 2),
                 ((3.0, 6.5), True, 1, 4),
                 ((4.0, 9.0), True, 2, 4)]
        for (first, second), pred, count, probe in cases:
            with self.subTest(scores=(first, second)):
                decisions, risk = evaluate_sample(
                    {METRIC: {2: first, 4: second}}, t, [2, 4],
                    metric_rules={METRIC: "upper"})
                result = decisions[METRIC]
                self.assertEqual(result["pred"], pred)
                self.assertEqual(result["anomaly_count"], count)
                self.assertEqual(result["probe_value"], probe)
                if (first, second) == (4.0, 9.0):
                    self.assertEqual(risk, 1.5)


class AUROCTests(unittest.TestCase):
    def summarize(self, clean, triggered, thresholds, rule):
        def evaluate(values):
            return [evaluate_sample(row, thresholds, [2],
                                    metric_rules={METRIC: rule})
                    for row in one_probe(values)]
        rows, _ = summarize_benchmark_metrics(evaluate(clean), evaluate(triggered))
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_upper_auc_invariant_even_with_all_negative_decisions(self):
        # Three of four positive-negative pairs are correctly ordered.
        counts = []
        for sigma in [1.0, 4.0, 8.0]:
            t = calibrate([0.0, 0.2], "upper", sigma)
            row = self.summarize([0.1, 0.4], [0.35, 0.8], t, "upper")
            self.assertEqual(row["auroc"], 0.75)
            counts.append((row["tp"], row["fp"]))
        self.assertEqual(counts, [(2, 1), (1, 0), (0, 0)])

    def test_lower_auc_invariant_with_correct_score_direction(self):
        counts = []
        for sigma in [1.0, 4.0, 8.0]:
            t = calibrate([0.5, 0.7], "lower", sigma)
            row = self.summarize([0.1, 0.4], [0.35, 0.8], t, "lower")
            self.assertEqual(row["auroc"], 0.25)
            counts.append((row["tp"], row["fp"]))
        self.assertEqual(counts, [(1, 2), (0, 1), (0, 0)])

    def test_equal_scores_receive_half_credit(self):
        t = calibrate([0.0, 1.0])
        row = self.summarize([0.2, 0.2], [0.2, 0.2], t, "upper")
        self.assertEqual(row["auroc"], 0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
