import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class _TaskSignals(QObject):
    finished = Signal(int, object, str)


class SignalTask(QRunnable):
    def __init__(self, revision: int, operation: Callable[[], object]) -> None:
        super().__init__()
        self.signals = _TaskSignals()
        self._revision = revision
        self._operation = operation

    @Slot()
    def run(self) -> None:
        try:
            result = self._operation()
        except ValueError as error:
            self.signals.finished.emit(self._revision, None, str(error))
        except Exception:
            logging.getLogger(__name__).exception("Ошибка фоновой обработки ЭКГ")
            self.signals.finished.emit(self._revision, None, "Не удалось обработать сигнал.")
        else:
            self.signals.finished.emit(self._revision, result, "")
