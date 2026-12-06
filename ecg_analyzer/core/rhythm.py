from dataclasses import dataclass
from math import isfinite
from numbers import Real

import numpy as np


class RhythmCalculationError(ValueError):
    """По переданным R-пикам нельзя вычислить характеристики ритма."""


@dataclass(frozen=True)
class RhythmMetrics:
    interval_end_times_s: np.ndarray
    rr_ms: np.ndarray
    heart_rate_bpm: np.ndarray
    mean_bpm: float
    min_bpm: float
    max_bpm: float
    mean_rr_ms: float
    std_rr_ms: float
    cv_rr_percent: float


def calculate_rhythm(peak_indices: np.ndarray, sample_rate: float) -> RhythmMetrics:
    if (
        isinstance(sample_rate, bool) or not isinstance(sample_rate, Real)
        or not isfinite(sample_rate) or sample_rate <= 0
    ):
        raise RhythmCalculationError("Частота дискретизации должна быть положительным числом.")
    try:
        peaks = np.asarray(peak_indices)
    except (ValueError, TypeError) as error:
        raise RhythmCalculationError("Ожидается одномерная последовательность индексов R-пиков.") from error
    if peaks.ndim != 1 or (peaks.size and peaks.dtype.kind not in "iu"):
        raise RhythmCalculationError("Ожидается одномерная последовательность целых индексов R-пиков.")
    if (peaks < 0).any() or (peaks[1:] <= peaks[:-1]).any():
        raise RhythmCalculationError("Индексы R-пиков должны быть неотрицательными и строго возрастающими.")
    if peaks.size < 2:
        raise RhythmCalculationError("Для расчёта нужны как минимум два R-пика.")

    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            end_times = peaks[1:] / sample_rate
            rr = (np.diff(peaks) / sample_rate) * 1000
            heart_rate = 60000 / rr
            mean_rr = float(np.mean(rr))
            std_rr = float(np.std(rr, ddof=0))
            return RhythmMetrics(
                interval_end_times_s=end_times,
                rr_ms=rr,
                heart_rate_bpm=heart_rate,
                mean_bpm=float(np.mean(heart_rate)),
                min_bpm=float(np.min(heart_rate)),
                max_bpm=float(np.max(heart_rate)),
                mean_rr_ms=mean_rr,
                std_rr_ms=std_rr,
                cv_rr_percent=(std_rr / mean_rr) * 100,
            )
    except FloatingPointError as error:
        raise RhythmCalculationError("Значения выходят за допустимый диапазон вычислений.") from error
