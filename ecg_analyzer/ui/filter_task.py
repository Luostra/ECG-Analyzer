import logging

import numpy as np
from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from ecg_analyzer.core.filtering import FilterError, FilterParameters, filter_ecg


class FilterTaskSignals(QObject):
    finished = Signal(int, object, object, str)


class FilterTask(QRunnable):
    def __init__(
        self, revision: int, samples: np.ndarray, sample_rate: float, parameters: FilterParameters
    ) -> None:
        super().__init__()
        self.signals = FilterTaskSignals()
        self._revision = revision
        self._samples = samples
        self._sample_rate = sample_rate
        self._parameters = parameters

    @Slot()
    def run(self) -> None:
        try:
            filtered = filter_ecg(self._samples, self._sample_rate, self._parameters)
        except FilterError as error:
            self.signals.finished.emit(self._revision, self._parameters, None, str(error))
        except Exception:
            logging.getLogger(__name__).exception("Ошибка фоновой фильтрации ЭКГ")
            self.signals.finished.emit(self._revision, self._parameters, None, "Ошибка фильтрации.")
        else:
            self.signals.finished.emit(self._revision, self._parameters, filtered, "")
