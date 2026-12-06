from html import escape

import numpy as np
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget
from pyqtgraph import PlotWidget, ViewBox, mkPen


class EcgPlot(QWidget):
    DEFAULT_WINDOW_SECONDS = 10.0
    TITLE = "Исходный сигнал ЭКГ"

    def __init__(self) -> None:
        super().__init__()
        self._time = np.empty(0)
        self._duration = 0.0

        palette = self.palette()
        self._text_color = palette.color(QPalette.ColorRole.Text)
        plot = PlotWidget(background=palette.color(QPalette.ColorRole.Base), enableMenu=False)
        self._plot = plot.getPlotItem()
        self._plot.hideButtons()
        self._plot.showGrid(x=True, y=True, alpha=0.25)
        self._plot.setLabel("bottom", "Время", units="с")
        for side in ("bottom", "left"):
            axis = self._plot.getAxis(side)
            axis.enableAutoSIPrefix(False)
            axis.setPen(self._text_color)
            axis.setTextPen(self._text_color)

        self._view = self._plot.getViewBox()
        self._view.setMouseMode(ViewBox.PanMode)
        self._view.setMouseEnabled(x=True, y=False)
        self._view.setAutoVisible(y=True)
        self._plot.setDownsampling(auto=True, mode="peak")
        self._plot.setClipToView(True)
        signal_color = palette.color(QPalette.ColorRole.Highlight)
        self._curve = self._plot.plot(
            pen=mkPen(signal_color, width=1),
            symbolBrush=signal_color,
            symbolPen=None,
            symbolSize=5,
        )

        self._full_record = QPushButton("Вся запись")
        self._full_record.clicked.connect(self._show_full_record)
        self._reset = QPushButton("Сбросить масштаб")
        self._reset.clicked.connect(self._reset_zoom)
        controls = QHBoxLayout()
        controls.addWidget(self._full_record)
        controls.addWidget(self._reset)
        controls.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(controls)
        layout.addWidget(plot, 1)
        self.clear_signal()

    def set_time_axis(self, sample_count: int, sample_rate: float) -> None:
        self._curve.clear()
        self._duration = sample_count / sample_rate
        self._time = np.arange(sample_count, dtype=np.float64)
        self._time /= sample_rate
        self._view.setLimits(xMin=0, xMax=self._duration)
        self._reset_zoom()
        self._view.enableAutoRange(y=True)

    def show_signal(self, amplitudes: np.ndarray, channel_name: str, units: str | None) -> None:
        self._plot.setTitle(f"{self.TITLE} — {escape(channel_name)}", color=self._text_color)
        self._plot.setLabel("left", "Амплитуда", units=escape(units) if units else None)
        self._curve.setData(self._time, amplitudes, symbol="o" if amplitudes.size == 1 else None)
        self._full_record.setEnabled(True)
        self._reset.setEnabled(True)

    def clear_signal(self) -> None:
        self._curve.clear()
        self._time = np.empty(0)
        self._duration = 0.0
        self._plot.setTitle(self.TITLE, color=self._text_color)
        self._plot.setLabel("left", "Амплитуда", units=None)
        self._view.setLimits(xMin=0, xMax=self.DEFAULT_WINDOW_SECONDS)
        self._view.setRange(
            xRange=(0, self.DEFAULT_WINDOW_SECONDS), yRange=(-1, 1), padding=0
        )
        self._full_record.setEnabled(False)
        self._reset.setEnabled(False)

    def _show_full_record(self) -> None:
        self._view.setXRange(0, self._duration, padding=0)

    def _reset_zoom(self) -> None:
        self._view.setXRange(0, min(self._duration, self.DEFAULT_WINDOW_SECONDS), padding=0)
