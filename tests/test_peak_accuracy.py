import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import wfdb

from ecg_analyzer.core.peak_accuracy import PeakAccuracy, evaluate_peaks
from ecg_analyzer.data.wfdb_loader import load_record


class PeakAccuracyTests(unittest.TestCase):
    def test_counts_and_scores(self) -> None:
        result = evaluate_peaks(np.array([102, 202, 900]), np.array([100, 200, 300, 400]), 360)

        self.assertEqual(result, PeakAccuracy(4, 2, 1, 2, 2 / 3, 0.5, 4 / 7))

    def test_inclusive_tolerance_uses_the_sample_rate(self) -> None:
        reference = np.array([100, 300, 500, 700])
        result = evaluate_peaks(np.array([46, 354, 445, 755]), reference, 360)
        self.assertEqual((result.tp, result.fp, result.fn), (2, 2, 2))

        result = evaluate_peaks(np.array([137, 338]), np.array([100, 300]), 250)
        self.assertEqual((result.tp, result.fp, result.fn), (1, 1, 1))

    def test_matching_is_one_to_one(self) -> None:
        extra_detection = evaluate_peaks(np.array([99, 101]), np.array([100]), 360)
        extra_reference = evaluate_peaks(np.array([100]), np.array([99, 101]), 360)

        self.assertEqual((extra_detection.tp, extra_detection.fp, extra_detection.fn), (1, 1, 0))
        self.assertEqual((extra_reference.tp, extra_reference.fp, extra_reference.fn), (1, 0, 1))

    def test_overlapping_windows_maximize_the_pair_count(self) -> None:
        result = evaluate_peaks(np.array([120, 155]), np.array([100, 130]), 200)
        self.assertEqual(result, PeakAccuracy(2, 2, 0, 0, 1, 1, 1))

    def test_empty_lists_and_zero_denominators(self) -> None:
        empty, peaks = np.array([], dtype=int), np.array([100, 200])
        self.assertEqual(evaluate_peaks(empty, peaks, 360), PeakAccuracy(2, 0, 0, 2, 0, 0, 0))
        self.assertEqual(evaluate_peaks(peaks, empty, 360), PeakAccuracy(0, 0, 2, 0, 0, 0, 0))
        self.assertEqual(evaluate_peaks(empty, empty, 360), PeakAccuracy(0, 0, 0, 0, 0, 0, 0))

    def test_rejects_invalid_indices_and_sampling_rate(self) -> None:
        reference = np.array([100, 200])
        for indices in (np.array([100, 100]), np.array([200, 100]), np.array([-1]), np.array([1.5])):
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                evaluate_peaks(indices, reference, 360)
        with self.assertRaises(ValueError):
            evaluate_peaks(reference, reference, 0)

    def test_wfdb_reads_only_beat_annotations_for_evaluation(self) -> None:
        with TemporaryDirectory() as directory:
            wfdb.wrsamp(
                "record", fs=360, units=["mV"], sig_name=["MLII"],
                p_signal=np.linspace(-1, 1, 1000).reshape(-1, 1), fmt=["16"], write_dir=directory,
            )
            wfdb.wrann(
                "record", "atr", sample=np.arange(100, 700, 100),
                symbol=["+", "N", "~", "/", "|", "V"], write_dir=directory,
            )
            record = load_record(Path(directory) / "record.hea")

        self.assertFalse(record.annotation_problem)
        self.assertEqual(len(record.annotations.sample), 6)
        np.testing.assert_array_equal(record.reference_beats, [200, 400, 600])
