import unittest

import numpy as np

from ecg_analyzer.core.rhythm import calculate_rhythm
from ecg_analyzer.core.rhythm_rules import RhythmRuleConfig, RhythmSign, analyze_rhythm


class RhythmRuleTests(unittest.TestCase):
    def test_strict_heart_rate_thresholds(self) -> None:
        for rr_ms, expected in (
            (1001, [RhythmSign.SLOW]), (1000, []), (999, []),
            (601, []), (600, []), (599, [RhythmSign.FAST]),
        ):
            with self.subTest(rr_ms=rr_ms):
                peaks = np.arange(7) * rr_ms
                result = analyze_rhythm(calculate_rhythm(peaks, 1000), 30)
                self.assertEqual([finding.sign for finding in result.findings], expected)
                for finding in result.findings:
                    self.assertAlmostEqual(finding.value, 60000 / rr_ms)
                    self.assertEqual((finding.start_s, finding.end_s), (0, 30))

    def test_exact_heart_rate_thresholds_with_variable_rr_at_360_hz(self) -> None:
        for intervals, threshold in (
            ([402, 399, 333, 375, 319, 332], 60),
            ([264, 200, 165, 212, 251, 204], 100),
        ):
            with self.subTest(threshold=threshold):
                peaks = np.r_[0, np.cumsum(intervals)]
                metrics = calculate_rhythm(peaks, 360)
                self.assertAlmostEqual(metrics.mean_bpm, threshold)
                result = analyze_rhythm(metrics, 30)
                self.assertEqual(result.analyzed_windows, 1)
                signs = [finding.sign for finding in result.findings]
                self.assertNotIn(RhythmSign.SLOW, signs)
                self.assertNotIn(RhythmSign.FAST, signs)

    def test_strict_experimental_variability_threshold(self) -> None:
        for deviation, expected in ((199, []), (200, []), (201, [RhythmSign.HIGH_VARIABILITY])):
            with self.subTest(deviation=deviation):
                peaks = np.r_[0, np.cumsum([1000 - deviation, 1000 + deviation] * 3)]
                result = analyze_rhythm(calculate_rhythm(peaks, 1000), 30)
                self.assertEqual([finding.sign for finding in result.findings], expected)
                if result.findings:
                    self.assertAlmostEqual(result.findings[0].value, 20.1)

    def test_rate_and_variability_can_be_reported_for_the_same_window(self) -> None:
        peaks = np.r_[0, np.cumsum([300, 700] * 3)]
        result = analyze_rhythm(calculate_rhythm(peaks, 1000), 30)

        self.assertEqual([finding.sign for finding in result.findings], [RhythmSign.FAST, RhythmSign.HIGH_VARIABILITY])
        self.assertAlmostEqual(result.findings[0].value, 120)
        self.assertAlmostEqual(result.findings[1].value, 40)

    def test_window_rate_uses_mean_rr_before_comparing_with_threshold(self) -> None:
        peaks = np.r_[0, np.cumsum([400, 900] * 3)]
        metrics = calculate_rhythm(peaks, 1000)

        result = analyze_rhythm(metrics, 30)
        self.assertEqual([finding.sign for finding in result.findings], [RhythmSign.HIGH_VARIABILITY])

        with_lower_threshold = analyze_rhythm(metrics, 30, RhythmRuleConfig(fast_bpm=90))
        rate_finding = with_lower_threshold.findings[0]
        self.assertEqual(rate_finding.sign, RhythmSign.FAST)
        self.assertAlmostEqual(rate_finding.value, 92.3076923076923)

    def test_variability_at_360_hz_is_compared_without_rounding(self) -> None:
        for longer_interval in (276, 277):
            with self.subTest(longer_interval=longer_interval):
                peaks = np.r_[0, np.cumsum([184, longer_interval] * 3)]
                metrics = calculate_rhythm(peaks, 360)
                result = analyze_rhythm(metrics, 30)
                findings = [finding for finding in result.findings if finding.sign is RhythmSign.HIGH_VARIABILITY]
                if longer_interval == 276:
                    self.assertAlmostEqual(metrics.cv_rr_percent, 20)
                    self.assertEqual(findings, [])
                else:
                    self.assertEqual(len(findings), 1)
                    self.assertAlmostEqual(findings[0].value, 100 * 93 / 461)

    def test_partial_window_requires_five_intervals(self) -> None:
        metrics = calculate_rhythm(np.arange(32) * 1200, 1000)
        enough = analyze_rhythm(metrics, 38)
        self.assertEqual((enough.analyzed_windows, enough.skipped_windows), (2, 0))
        self.assertEqual([(finding.start_s, finding.end_s) for finding in enough.findings], [(0, 30), (30, 38)])
        insufficient = analyze_rhythm(metrics, 33)
        self.assertEqual((insufficient.analyzed_windows, insufficient.skipped_windows), (1, 1))
        self.assertEqual(len(insufficient.findings), 1)

    def test_boundary_sample_belongs_to_the_next_window(self) -> None:
        peaks = np.array([0, 1000, 2000, 3000, 4000, 30000, 30500, 31000, 31500, 32000])
        result = analyze_rhythm(calculate_rhythm(peaks, 1000), 35)

        self.assertEqual((result.analyzed_windows, result.skipped_windows), (1, 1))
        self.assertEqual([finding.sign for finding in result.findings], [RhythmSign.SLOW, RhythmSign.HIGH_VARIABILITY])
        self.assertEqual((result.findings[0].start_s, result.findings[0].end_s), (30, 35))

    def test_window_and_thresholds_can_be_configured(self) -> None:
        metrics = calculate_rhythm(np.arange(9) * 1000, 1000)
        result = analyze_rhythm(metrics, 8.5, RhythmRuleConfig(window_seconds=5, slow_bpm=70, min_intervals=3))

        self.assertEqual([finding.sign for finding in result.findings], [RhythmSign.SLOW, RhythmSign.SLOW])
        self.assertEqual([(finding.start_s, finding.end_s) for finding in result.findings], [(0, 5), (5, 8.5)])
