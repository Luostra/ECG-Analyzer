from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real

import numpy as np
from scipy.signal import butter, sosfiltfilt


MAX_FILTER_ORDER = 20


class FilterError(ValueError):
    """Параметры или сигнал не подходят для фильтрации."""


@dataclass(frozen=True)
class FilterParameters:
    low_hz: float = 0.5
    high_hz: float = 40.0
    order: int = 4


def filter_ecg(
    signal: np.ndarray, sample_rate: float, parameters: FilterParameters = FilterParameters()
) -> np.ndarray:
    if not isinstance(sample_rate, Real) or not isfinite(sample_rate) or sample_rate <= 0:
        raise FilterError("Частота дискретизации должна быть положительным числом.")
    low, high, order = parameters.low_hz, parameters.high_hz, parameters.order
    nyquist = sample_rate / 2
    if not all(isinstance(cutoff, Real) and isfinite(cutoff) for cutoff in (low, high)) or not (
        0 < low < high < nyquist
    ):
        raise FilterError(
            f"Требуется 0 < нижняя частота < верхняя частота < {nyquist:g} Гц "
            "(частота Найквиста)."
        )
    if isinstance(order, bool) or not isinstance(order, Integral) or not 1 <= order <= MAX_FILTER_ORDER:
        raise FilterError(f"Параметр N должен быть целым числом от 1 до {MAX_FILTER_ORDER}.")

    try:
        samples = np.asarray(signal)
    except (TypeError, ValueError) as error:
        raise FilterError("Сигнал должен содержать числовые отсчёты одного канала.") from error
    if samples.ndim != 1 or samples.dtype.kind not in "iuf":
        raise FilterError("Сигнал должен содержать числовые отсчёты одного канала.")
    if samples.size == 0:
        raise FilterError("Сигнал пуст.")
    # Полосовой фильтр содержит N секций второго порядка.
    padlen = 3 * (2 * order + 1)
    if samples.size <= padlen:
        raise FilterError(f"Сигнал слишком короткий для фильтрации. Требуется от {padlen + 1} отсчётов.")
    if not np.isfinite(samples).all():
        raise FilterError("Сигнал содержит пропущенные или бесконечные значения.")

    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            sections = butter(order, (low, high), btype="bandpass", fs=sample_rate, output="sos")
            filtered = sosfiltfilt(sections, samples, padlen=padlen)
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as error:
        raise FilterError("Не удалось рассчитать фильтр с заданными параметрами.") from error
    if not np.isfinite(filtered).all():
        raise FilterError("При фильтрации получены некорректные значения.")
    return filtered
