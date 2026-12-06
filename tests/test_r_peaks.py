import unittest
from unittest.mock import patch

import numpy as np

from ecg_analyzer.core.r_peaks import PeakDetectionError, detect_r_peaks


class DetectRPeaksTests(unittest.TestCase):
    def test_detects_synthetic_peaks_at_actual_sample_rate(self) -> None:
        sample_rate = 250
        time = np.arange(6 * sample_rate) / sample_rate
        beat_times = np.arange(1, 6)
        samples = sum(np.exp(-0.5 * ((time - beat) / 0.02) ** 2) for beat in beat_times)
        original = samples.copy()

        indices = detect_r_peaks(samples, sample_rate)

        np.testing.assert_allclose(indices, beat_times * sample_rate, atol=2, rtol=0)
        np.testing.assert_array_equal(samples, original)

    def test_constant_signal_returns_no_peaks(self) -> None:
        indices = detect_r_peaks(np.zeros(500), 250)

        self.assertEqual(indices.size, 0)
        self.assertEqual(indices.dtype, np.dtype(np.intp))

    def test_passes_filtered_signal_and_fractional_sample_rate_to_neurokit(self) -> None:
        samples = np.linspace(-1, 1, 500)
        with patch("neurokit2.ecg_peaks", return_value=(None, {"ECG_R_Peaks": [300, 100, 100]})) as peaks:
            indices = detect_r_peaks(samples, 250.5)

        peaks.assert_called_once_with(samples, sampling_rate=250.5, method="neurokit", correct_artifacts=False)
        np.testing.assert_array_equal(indices, [100, 300])

    def test_rejects_invalid_input(self) -> None:
        for samples, rate in (
            (np.zeros(500), 0), (np.zeros(500), np.nan), (np.empty(0), 250),
            (np.zeros(20), 250), (np.full(500, np.nan), 250), (np.zeros((500, 2)), 250),
        ):
            with self.subTest(shape=samples.shape, rate=rate), self.assertRaises(PeakDetectionError):
                detect_r_peaks(samples, rate)

    def test_reports_neurokit_errors_and_invalid_indices(self) -> None:
        samples = np.zeros(500)
        with patch("neurokit2.ecg_peaks", side_effect=ValueError("invalid")):
            with self.assertRaisesRegex(PeakDetectionError, "NeuroKit2"):
                detect_r_peaks(samples, 250)
        for indices in ([-1], [500], [10.5]):
            with self.subTest(indices=indices), patch(
                "neurokit2.ecg_peaks", return_value=(None, {"ECG_R_Peaks": indices})
            ):
                with self.assertRaisesRegex(PeakDetectionError, "индексы"):
                    detect_r_peaks(samples, 250)
