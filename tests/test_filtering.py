import unittest

import numpy as np
from scipy.signal import butter, sosfiltfilt

from ecg_analyzer.core.filtering import FilterError, FilterParameters, filter_ecg


class FilterEcgTests(unittest.TestCase):
    def test_default_filter_matches_scipy_and_preserves_input(self) -> None:
        samples = np.random.default_rng(42).standard_normal(2000)
        original = samples.copy()
        samples.flags.writeable = False
        expected = sosfiltfilt(butter(4, (0.5, 40), btype="bandpass", fs=360, output="sos"), samples)

        result = filter_ecg(samples, 360)

        np.testing.assert_allclose(result, expected)
        np.testing.assert_array_equal(samples, original)
        self.assertFalse(np.shares_memory(samples, result))

    def test_passes_in_band_component_without_phase_shift(self) -> None:
        sample_rate = 250
        time = np.arange(60 * sample_rate) / sample_rate
        low, middle, high = (np.sin(2 * np.pi * frequency * time) for frequency in (0.1, 10, 70))
        filtered = filter_ecg(low + middle + high, sample_rate)
        interior = slice(5 * sample_rate, -5 * sample_rate)
        error = filtered[interior] - middle[interior]

        self.assertLess(np.sqrt(np.mean(error**2)), 0.02)

    def test_checks_cutoffs_against_actual_nyquist_frequency(self) -> None:
        samples = np.ones(100)
        for parameters in (
            FilterParameters(0, 40), FilterParameters(40, 40), FilterParameters(50, 40),
            FilterParameters(0.5, 50), FilterParameters(0.5, 51), FilterParameters(float("nan"), 40),
        ):
            with self.subTest(parameters=parameters), self.assertRaisesRegex(FilterError, "Найквиста"):
                filter_ecg(samples, 100, parameters)
        self.assertEqual(filter_ecg(samples, 110, FilterParameters(0.5, 50)).size, samples.size)

    def test_rejects_invalid_sample_rates_and_orders(self) -> None:
        samples = np.ones(100)
        for rate in (0, -360, float("inf")):
            with self.subTest(rate=rate), self.assertRaisesRegex(FilterError, "дискретизации"):
                filter_ecg(samples, rate)
        for order in (0, 1.5, True, 21):
            with self.subTest(order=order), self.assertRaisesRegex(FilterError, "Параметр N"):
                filter_ecg(samples, 360, FilterParameters(order=order))

    def test_rejects_empty_short_and_corrupted_signals(self) -> None:
        for samples, message in (
            (np.array([]), "пуст"),
            (np.ones(27), "слишком короткий"),
            (np.full(30, np.nan), "пропущенные"),
            (np.full(30, np.inf), "бесконечные"),
            (np.ones((30, 2)), "одного канала"),
            (np.full(30, "abc"), "числовые"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(FilterError, message):
                filter_ecg(samples, 360)

    def test_minimum_length_depends_on_order(self) -> None:
        samples = np.arange(28, dtype=float)
        self.assertEqual(filter_ecg(samples, 360).size, samples.size)
        with self.assertRaisesRegex(FilterError, "34 отсчётов"):
            filter_ecg(samples, 360, FilterParameters(order=5))
