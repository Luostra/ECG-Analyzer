from math import isfinite
from numbers import Real

import neurokit2
import numpy as np


class PeakDetectionError(ValueError):
    """Обнаружение R-пиков не удалось выполнить."""


def detect_r_peaks(filtered_signal: np.ndarray, sample_rate: float) -> np.ndarray:
    if not isinstance(sample_rate, Real) or not isfinite(sample_rate) or sample_rate <= 0:
        raise PeakDetectionError("Частота дискретизации должна быть положительным числом.")
    try:
        samples = np.asarray(filtered_signal)
    except (TypeError, ValueError) as error:
        raise PeakDetectionError("Для обнаружения R-пиков нужен корректный сигнал одного канала.") from error
    if samples.ndim != 1 or samples.dtype.kind not in "iuf" or not np.isfinite(samples).all():
        raise PeakDetectionError("Для обнаружения R-пиков нужен корректный сигнал одного канала.")
    # Метод NeuroKit использует окно усреднения длительностью 0,75 с.
    if samples.size < max(2, round(0.75 * sample_rate)):
        raise PeakDetectionError("Сигнал слишком короткий для обнаружения R-пиков.")

    try:
        _, info = neurokit2.ecg_peaks(
            samples, sampling_rate=sample_rate, method="neurokit", correct_artifacts=False
        )
        indices = np.asarray(info["ECG_R_Peaks"])
    except (ValueError, IndexError, KeyError, TypeError, ArithmeticError) as error:
        raise PeakDetectionError("NeuroKit2 не удалось обработать этот сигнал.") from error

    if indices.ndim != 1:
        raise PeakDetectionError("NeuroKit2 вернула некорректные индексы R-пиков.")
    if indices.size == 0:
        return np.empty(0, dtype=np.intp)
    if indices.dtype.kind not in "iu" or (indices < 0).any() or (indices >= samples.size).any():
        raise PeakDetectionError("NeuroKit2 вернула некорректные индексы R-пиков.")
    return np.unique(indices.astype(np.intp, copy=False))
