from dataclasses import dataclass
from math import isfinite
from numbers import Real

import numpy as np


MATCH_TOLERANCE_MS = 150


@dataclass(frozen=True)
class PeakAccuracy:
    reference_count: int
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float


def _validate_peaks(indices: np.ndarray) -> np.ndarray:
    peaks = np.asarray(indices)
    if peaks.ndim != 1 or (peaks.size and peaks.dtype.kind not in "iu"):
        raise ValueError("Ожидается одномерная последовательность целых индексов.")
    if (peaks < 0).any() or (peaks[1:] <= peaks[:-1]).any():
        raise ValueError("Индексы должны быть неотрицательными и строго возрастающими.")
    return peaks


def evaluate_peaks(detected_indices: np.ndarray, reference_indices: np.ndarray, sample_rate: float) -> PeakAccuracy:
    if (
        isinstance(sample_rate, bool) or not isinstance(sample_rate, Real)
        or not isfinite(sample_rate) or sample_rate <= 0
    ):
        raise ValueError("Частота дискретизации должна быть положительным числом.")
    detected = _validate_peaks(detected_indices)
    reference = _validate_peaks(reference_indices)
    tolerance = sample_rate * (MATCH_TOLERANCE_MS / 1000)
    i = j = tp = 0
    while i < detected.size and j < reference.size:
        offset = int(detected[i]) - int(reference[j])
        if offset < -tolerance:
            i += 1
        elif offset > tolerance:
            j += 1
        else:
            tp += 1
            i += 1
            j += 1

    fp, fn = detected.size - tp, reference.size - tp
    f1_denominator = 2 * tp + fp + fn
    return PeakAccuracy(
        reference_count=reference.size,
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / detected.size if detected.size else 0.0,
        recall=tp / reference.size if reference.size else 0.0,
        f1=2 * tp / f1_denominator if f1_denominator else 0.0,
    )
