from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ecg_analyzer.core.rhythm import RhythmMetrics
from ecg_analyzer.ui.ecg_plot import TimeSeriesPlot


class RhythmPanel(QWidget):
    _FIELDS = (
        ("mean_bpm", "Средняя ЧСС", "уд/мин"),
        ("min_bpm", "Минимальная ЧСС", "уд/мин"),
        ("max_bpm", "Максимальная ЧСС", "уд/мин"),
        ("mean_rr_ms", "Средняя длительность RR", "мс"),
        ("std_rr_ms", "Стандартное отклонение RR", "мс"),
        ("cv_rr_percent", "Коэффициент вариации RR", "%"),
    )

    def __init__(self) -> None:
        super().__init__()
        self._time_bounds: tuple[float, float] | None = None
        self._values: dict[str, QLabel] = {}
        statistics = QGridLayout()
        for index, (field, title, _) in enumerate(self._FIELDS):
            row, group = index % 3, index // 3
            value = QLabel()
            self._values[field] = value
            label = QLabel(title)
            label.setWordWrap(True)
            statistics.addWidget(label, row, group * 2)
            statistics.addWidget(value, row, group * 2 + 1)
        statistics.setColumnStretch(1, 1)
        statistics.setColumnStretch(3, 1)

        self._plot = TimeSeriesPlot("Длительность RR-интервалов", self.palette(), "RR-интервал", "мс")
        self._fit_button = QPushButton("Весь график")
        self._fit_button.clicked.connect(self._fit_time)
        self._status = QLabel()
        self._status.setWordWrap(True)
        controls = QHBoxLayout()
        controls.addWidget(self._fit_button)
        controls.addWidget(self._status, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(statistics)
        layout.addLayout(controls)
        layout.addWidget(self._plot, 1)
        self.clear_metrics()

    def clear_metrics(self, message: str = "Обнаружьте R-пики для расчёта показателей.") -> None:
        self._time_bounds = None
        for label in self._values.values():
            label.setText("—")
        self._plot.clear_signal()
        self._plot.view.setLimits(xMin=0, xMax=1)
        self._plot.view.setXRange(0, 1, padding=0)
        self._fit_button.setEnabled(False)
        self._status.setText(message)

    def show_metrics(self, metrics: RhythmMetrics) -> None:
        for field, _, unit in self._FIELDS:
            value = self.locale().toString(getattr(metrics, field), "f", 2)
            self._values[field].setText(f"{value} {unit}")
        self._plot.display(metrics.interval_end_times_s, metrics.rr_ms)
        start, end = float(metrics.interval_end_times_s[0]), float(metrics.interval_end_times_s[-1])
        self._time_bounds = (start, end) if start < end else (max(0.0, start - 0.5), end + 0.5)
        self._fit_time()
        self._fit_button.setEnabled(True)
        self._status.setText(f"Рассчитано RR-интервалов: {metrics.rr_ms.size}")

    def _fit_time(self) -> None:
        if self._time_bounds is not None:
            start, end = self._time_bounds
            self._plot.view.setLimits(xMin=start, xMax=end)
            self._plot.view.setXRange(start, end, padding=0)
