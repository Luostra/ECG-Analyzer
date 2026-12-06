import unittest
from math import sqrt

import numpy as np

from ecg_analyzer.core.rhythm import RhythmCalculationError, calculate_rhythm


class RhythmTests(unittest.TestCase):
    def test_variable_intervals_and_heart_rate_from_mean_rr(self) -> None:
        peaks = np.array([50, 250, 500, 800])
        result = calculate_rhythm(peaks, 250)

        np.testing.assert_allclose(result.interval_end_times_s, [1.0, 2.0, 3.2])
        np.testing.assert_allclose(result.rr_ms, [800, 1000, 1200])
        np.testing.assert_allclose(result.heart_rate_bpm, [75, 60, 50])
        self.assertAlmostEqual(result.mean_bpm, 60)
        self.assertEqual((result.min_bpm, result.max_bpm), (50, 75))
        self.assertAlmostEqual(result.mean_rr_ms, 1000)
        self.assertAlmostEqual(result.std_rr_ms, 200 * sqrt(2 / 3))
        self.assertAlmostEqual(result.cv_rr_percent, 20 * sqrt(2 / 3))
        np.testing.assert_array_equal(peaks, [50, 250, 500, 800])

    def test_alternating_intervals_preserve_instantaneous_heart_rates(self) -> None:
        peaks = np.r_[0, np.cumsum([400, 900] * 3)]
        result = calculate_rhythm(peaks, 1000)

        self.assertAlmostEqual(result.mean_bpm, 92.3076923076923)
        np.testing.assert_allclose(result.heart_rate_bpm, [150, 200 / 3] * 3)
        self.assertAlmostEqual(result.min_bpm, 200 / 3)
        self.assertEqual(result.max_bpm, 150)

    def test_single_interval_with_fractional_sampling_frequency(self) -> None:
        result = calculate_rhythm(np.array([10, 511]), 250.5)

        np.testing.assert_array_equal(result.rr_ms, [2000])
        np.testing.assert_array_equal(result.heart_rate_bpm, [30])
        self.assertEqual((result.mean_bpm, result.min_bpm, result.max_bpm), (30, 30, 30))
        self.assertEqual((result.mean_rr_ms, result.std_rr_ms, result.cv_rr_percent), (2000, 0, 0))

    def test_requires_at_least_two_peaks(self) -> None:
        for peaks in (np.array([]), np.array([10])):
            with self.subTest(peaks=peaks), self.assertRaisesRegex(RhythmCalculationError, "два R-пика"):
                calculate_rhythm(peaks, 360)

    def test_rejects_invalid_peak_indices(self) -> None:
        for peaks in (
            np.array([10, 10]), np.array([20, 10], dtype=np.uint32), np.array([-1, 100]),
            np.array([0.0, 1.5]), np.array([0, np.nan]), np.array([[10, 20]]), np.array([False, True]),
        ):
            with self.subTest(peaks=peaks), self.assertRaises(RhythmCalculationError):
                calculate_rhythm(peaks, 360)

    def test_rejects_invalid_sample_rates(self) -> None:
        for rate in (0, -250, np.nan, np.inf, True, "360"):
            with self.subTest(rate=rate), self.assertRaisesRegex(RhythmCalculationError, "дискретизации"):
                calculate_rhythm(np.array([0, 360]), rate)
