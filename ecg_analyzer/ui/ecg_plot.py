from html import escape

import numpy as np
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from pyqtgraph import PlotWidget, ScatterPlotItem, ViewBox, mkPen


_PEAK_COLOR = "#e05235"
_REFERENCE_COLOR = "#29976d"


class TimeSeriesPlot(PlotWidget):
    def __init__(
        self, title: str, palette: QPalette, value_label: str, default_units: str | None = None
    ) -> None:
        super().__init__(background=palette.color(QPalette.ColorRole.Base), enableMenu=False)
        self._title = title
        self._value_label = value_label
        self._default_units = default_units
        self._text_color = palette.color(QPalette.ColorRole.Text)
        self._item = self.getPlotItem()
        self._item.hideButtons()
        self._item.showGrid(x=True, y=True, alpha=0.25)
        self._item.setLabel("bottom", "Время", units="с")
        for side in ("bottom", "left"):
            axis = self._item.getAxis(side)
            axis.enableAutoSIPrefix(False)
            axis.setPen(self._text_color)
            axis.setTextPen(self._text_color)
            axis.setTickFont(self.font())
        self._item.getAxis("left").setWidth(self.fontMetrics().horizontalAdvance("−000000.000") + 28)

        self.view = self._item.getViewBox()
        self.view.setMouseMode(ViewBox.PanMode)
        self.view.setMouseEnabled(x=True, y=False)
        self.view.setAutoVisible(y=True)
        self._item.setDownsampling(auto=True, mode="peak")
        self._item.setClipToView(True)
        signal_color = palette.color(QPalette.ColorRole.Highlight)
        self.curve = self._item.plot(
            pen=mkPen(signal_color, width=1),
            symbolBrush=signal_color,
            symbolPen=None,
            symbolSize=5,
        )

    def display(
        self, time: np.ndarray, values: np.ndarray, series_name: str | None = None, units: str | None = None
    ) -> None:
        title = f"{self._title} — {escape(series_name)}" if series_name else self._title
        self._item.setTitle(title, color=self._text_color)
        self._item.setLabel("left", self._value_label, units=escape(units) if units else self._default_units)
        self.curve.setData(time, values, symbol="o" if values.size == 1 else None)
        self.view.enableAutoRange(y=True)

    def clear_signal(self) -> None:
        self.curve.clear()
        self._item.setTitle(self._title, color=self._text_color)
        self._item.setLabel("left", self._value_label, units=self._default_units)
        self.view.setYRange(-1, 1, padding=0)


class EcgPlot(QWidget):
    DEFAULT_WINDOW_SECONDS = 10.0

    def __init__(self) -> None:
        super().__init__()
        self._time = np.empty(0)
        self._duration = 0.0
        self._syncing_time_range = False
        self._raw = TimeSeriesPlot("Исходный сигнал ЭКГ", self.palette(), "Амплитуда")
        self._filtered = TimeSeriesPlot("Отфильтрованный сигнал ЭКГ", self.palette(), "Амплитуда")
        self._r_peak_markers = ScatterPlotItem(
            size=9, brush=_PEAK_COLOR, pen=mkPen(self.palette().color(QPalette.ColorRole.Base))
        )
        self._r_peak_markers.setZValue(10)
        self._filtered.addItem(self._r_peak_markers, ignoreBounds=True)
        self._reference_markers = ScatterPlotItem(size=14, brush=None, pen=mkPen(_REFERENCE_COLOR, width=2))
        self._reference_markers.setZValue(11)
        self._filtered.addItem(self._reference_markers, ignoreBounds=True)
        self._reference_markers.hide()
        self._raw.view.sigXRangeChanged.connect(self._sync_time_range)
        self._filtered.view.sigXRangeChanged.connect(self._sync_time_range)

        self._full_record = QPushButton("Вся запись")
        self._full_record.clicked.connect(self._show_full_record)
        self._reset = QPushButton("Сбросить масштаб")
        self._reset.clicked.connect(self._reset_zoom)
        self._show_reference = QCheckBox("Эталонные метки")
        self._show_reference.setToolTip("Показывать эталонные метки из файла .atr на отфильтрованном сигнале")
        self._show_reference.toggled.connect(self._reference_markers.setVisible)
        controls = QHBoxLayout()
        controls.addWidget(self._full_record)
        controls.addWidget(self._reset)
        controls.addWidget(self._show_reference)
        controls.addStretch()
        legend = QLabel(
            f'<span style="color:{_PEAK_COLOR}">●</span> Обнаруженные R-пики'
            f'&nbsp;&nbsp; <span style="color:{_REFERENCE_COLOR}">○</span> Эталонные метки'
        )
        legend.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(controls)
        layout.addWidget(legend)
        layout.addWidget(self._raw, 1)
        layout.addWidget(self._filtered, 1)
        self.clear_signal()

    def set_time_axis(self, sample_count: int, sample_rate: float) -> None:
        self._raw.clear_signal()
        self._filtered.clear_signal()
        self._duration = sample_count / sample_rate
        self._time = np.arange(sample_count, dtype=np.float64)
        self._time /= sample_rate
        self._set_time_limits(self._duration)
        self._reset_zoom()

    def show_signal(self, amplitudes: np.ndarray, channel_name: str, units: str | None) -> None:
        self._raw.display(self._time, amplitudes, channel_name, units)
        self._full_record.setEnabled(True)
        self._reset.setEnabled(True)

    def show_filtered(self, amplitudes: np.ndarray, channel_name: str, units: str | None) -> None:
        self._filtered.display(self._time, amplitudes, channel_name, units)

    def show_r_peaks(self, indices: np.ndarray, amplitudes: np.ndarray) -> None:
        self._r_peak_markers.setData(x=self._time[indices], y=amplitudes[indices])

    def set_r_peaks_visible(self, visible: bool) -> None:
        self._r_peak_markers.setVisible(visible)

    def clear_r_peaks(self) -> None:
        self._r_peak_markers.clear()

    def show_reference_beats(self, indices: np.ndarray, amplitudes: np.ndarray) -> None:
        self._reference_markers.setData(x=self._time[indices], y=amplitudes[indices])
        self._show_reference.setEnabled(indices.size > 0)

    def clear_filtered(self) -> None:
        self._filtered.clear_signal()
        self._reference_markers.clear()
        self._show_reference.setEnabled(False)

    def clear_signal(self) -> None:
        self._raw.clear_signal()
        self.clear_filtered()
        self._time = np.empty(0)
        self._duration = 0.0
        self._set_time_limits(self.DEFAULT_WINDOW_SECONDS)
        self.show_interval(0, self.DEFAULT_WINDOW_SECONDS)
        self._full_record.setEnabled(False)
        self._reset.setEnabled(False)

    def _set_time_limits(self, end: float) -> None:
        for plot in (self._raw, self._filtered):
            plot.view.setLimits(xMin=0, xMax=end)

    def show_interval(self, start: float, end: float) -> None:
        for plot in (self._raw, self._filtered):
            plot.view.setXRange(start, end, padding=0)

    def _sync_time_range(self, source: ViewBox, interval: tuple[float, float]) -> None:
        if self._syncing_time_range:
            return
        target = self._filtered.view if source is self._raw.view else self._raw.view
        self._syncing_time_range = True
        try:
            target.setXRange(*interval, padding=0)
        finally:
            self._syncing_time_range = False

    def _show_full_record(self) -> None:
        self.show_interval(0, self._duration)

    def _reset_zoom(self) -> None:
        self.show_interval(0, min(self._duration, self.DEFAULT_WINDOW_SECONDS))
