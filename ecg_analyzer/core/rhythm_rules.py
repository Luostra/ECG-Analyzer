from dataclasses import dataclass
from enum import Enum
from math import ceil, isfinite

import numpy as np

from ecg_analyzer.core.rhythm import RhythmMetrics


@dataclass(frozen=True)
class RhythmRuleConfig:
    window_seconds: float = 30
    slow_bpm: float = 60
    fast_bpm: float = 100
    experimental_cv_percent: float = 20
    min_intervals: int = 5

    def __post_init__(self) -> None:
        thresholds = (self.window_seconds, self.slow_bpm, self.fast_bpm, self.experimental_cv_percent)
        if (
            not all(isfinite(value) and value > 0 for value in thresholds)
            or self.slow_bpm >= self.fast_bpm
            or type(self.min_intervals) is not int or self.min_intervals < 2
        ):
            raise ValueError("Некорректная конфигурация анализа ритма.")


DEFAULT_RHYTHM_RULES = RhythmRuleConfig()
_BPM_THRESHOLD_TOLERANCE = 1e-12
_CV_THRESHOLD_TOLERANCE = 1e-12  # Допуск сравнения в процентных пунктах.


class RhythmSign(Enum):
    SLOW = ("Замедленный ритм", "уд/мин")
    FAST = ("Учащённый ритм", "уд/мин")
    HIGH_VARIABILITY = ("Повышенная вариабельность RR", "%")


@dataclass(frozen=True)
class RhythmFinding:
    sign: RhythmSign
    start_s: float
    end_s: float
    value: float


@dataclass(frozen=True)
class RhythmAnalysis:
    findings: tuple[RhythmFinding, ...]
    analyzed_windows: int
    skipped_windows: int


def analyze_rhythm(
    metrics: RhythmMetrics, duration_s: float, rules: RhythmRuleConfig = DEFAULT_RHYTHM_RULES
) -> RhythmAnalysis:
    if not isfinite(duration_s) or duration_s <= 0:
        raise ValueError("Длительность записи должна быть положительным числом.")

    duration_s = float(duration_s)
    window_seconds = float(rules.window_seconds)
    window_count = ceil(duration_s / window_seconds)
    findings = []
    analyzed = 0
    for window in range(window_count):
        start = window * window_seconds
        end = min((window + 1) * window_seconds, duration_s)
        left, right = np.searchsorted(metrics.interval_end_times_s, (start, end), side="left")
        if right - left < rules.min_intervals:
            continue

        analyzed += 1
        rr = metrics.rr_ms[left:right]
        mean_rr = float(np.mean(rr))
        mean_bpm = 60000 / mean_rr
        cv_percent = float(np.std(rr, ddof=0) / mean_rr * 100)
        if rules.slow_bpm - mean_bpm > _BPM_THRESHOLD_TOLERANCE:
            findings.append(RhythmFinding(RhythmSign.SLOW, start, end, mean_bpm))
        elif mean_bpm - rules.fast_bpm > _BPM_THRESHOLD_TOLERANCE:
            findings.append(RhythmFinding(RhythmSign.FAST, start, end, mean_bpm))
        if cv_percent - rules.experimental_cv_percent > _CV_THRESHOLD_TOLERANCE:
            findings.append(RhythmFinding(RhythmSign.HIGH_VARIABILITY, start, end, cv_percent))

    return RhythmAnalysis(tuple(findings), analyzed, window_count - analyzed)
