from functools import partial
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSignalBlocker, QThreadPool, Qt, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ecg_analyzer.core.filtering import MAX_FILTER_ORDER, FilterParameters, filter_ecg
from ecg_analyzer.core.peak_accuracy import PeakAccuracy, evaluate_peaks
from ecg_analyzer.core.r_peaks import detect_r_peaks
from ecg_analyzer.core.rhythm import RhythmCalculationError, RhythmMetrics, calculate_rhythm
from ecg_analyzer.core.rhythm_rules import RhythmAnalysis, analyze_rhythm
from ecg_analyzer.data.csv_export import AnalysisExport, export_results
from ecg_analyzer.data.wfdb_loader import (
    LoadedRecord,
    RecordLoadError,
    list_headers,
    load_record,
)
from ecg_analyzer.ui.accuracy_panel import AccuracyPanel
from ecg_analyzer.ui.ecg_plot import EcgPlot
from ecg_analyzer.ui.rhythm_panel import RhythmPanel
from ecg_analyzer.ui.rhythm_signs_panel import RhythmSignsPanel
from ecg_analyzer.ui.signal_task import SignalTask


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ECG Analyzer")

        self._directory: Path | None = None
        self._record: LoadedRecord | None = None
        self._filtered_signal: np.ndarray | None = None
        self._filter_revision = 0
        self._filter_running = False
        self._peak_indices: np.ndarray | None = None
        self._rhythm_metrics: RhythmMetrics | None = None
        self._rhythm_analysis: RhythmAnalysis | None = None
        self._accuracy_metrics: PeakAccuracy | None = None
        self._peak_revision = 0
        self._peak_detection_running = False

        choose_directory = QPushButton("Выбрать папку с записями")
        choose_directory.clicked.connect(self._choose_directory)
        open_file = QPushButton("Открыть файл записи…")
        open_file.clicked.connect(self._open_file)
        self._export_button = QPushButton("Экспорт результатов")
        self._export_button.setToolTip("Сохранить рассчитанные показатели в CSV")
        self._export_button.clicked.connect(self._export_results)
        buttons = QHBoxLayout()
        buttons.addWidget(choose_directory)
        buttons.addWidget(open_file)
        buttons.addWidget(self._export_button)
        buttons.addStretch()

        self._directory_label = QLabel("Папка не выбрана")
        self._directory_label.setTextFormat(Qt.TextFormat.PlainText)
        self._directory_label.setWordWrap(True)
        self._directory_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._records = QListWidget()
        self._records.setMaximumHeight(8 * self._records.fontMetrics().lineSpacing())
        self._records.currentItemChanged.connect(self._open_list_item)

        self._channels = QComboBox()
        self._channels.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._channels.setMinimumContentsLength(8)
        self._channels.currentIndexChanged.connect(self._show_channel)
        self._details = QLabel()
        self._details.setTextFormat(Qt.TextFormat.PlainText)
        self._details.setWordWrap(True)
        self._details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._units = QLabel()
        self._units.setTextFormat(Qt.TextFormat.PlainText)
        channel_info = QFormLayout()
        channel_info.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        channel_info.addRow("Канал", self._channels)
        channel_info.addRow("Единицы сигнала", self._units)
        record_info = QGroupBox("Информация о записи")
        record_layout = QVBoxLayout(record_info)
        record_layout.addWidget(self._details)
        record_layout.addLayout(channel_info)

        self._ecg_plot = EcgPlot()
        self._rhythm_panel = RhythmPanel()
        self._rhythm_signs_panel = RhythmSignsPanel()
        self._rhythm_signs_panel.interval_requested.connect(self._show_rhythm_interval)
        self._accuracy_panel = AccuracyPanel()
        self._accuracy_panel.evaluate_button.clicked.connect(self._evaluate_peaks)
        self._plot_tabs = QTabWidget()
        self._plot_tabs.setUsesScrollButtons(True)
        self._plot_tabs.addTab(self._ecg_plot, "ЭКГ")
        self._plot_tabs.addTab(self._rhythm_panel, "RR и ЧСС")
        self._plot_tabs.addTab(self._rhythm_signs_panel, "Признаки ритма")
        self._plot_tabs.addTab(self._accuracy_panel, "Оценка точности")
        record_list = QGroupBox("Записи в папке")
        listing = QVBoxLayout(record_list)
        listing.addWidget(self._directory_label)
        listing.addWidget(self._records)
        sidebar = QWidget()
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.addWidget(record_list)
        sidebar_layout.addWidget(record_info)
        sidebar_layout.addWidget(self._create_filter_controls())
        sidebar_layout.addWidget(self._create_peak_controls())
        sidebar_layout.addStretch()
        sidebar_scroll = QScrollArea()
        sidebar_scroll.setFrameShape(QFrame.Shape.NoFrame)
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar_scroll.setMinimumWidth(
            sidebar.minimumSizeHint().width() + sidebar_scroll.verticalScrollBar().sizeHint().width()
        )
        sidebar_scroll.setWidget(sidebar)

        content = QSplitter(Qt.Orientation.Horizontal)
        content.setChildrenCollapsible(False)
        content.addWidget(sidebar_scroll)
        content.addWidget(self._plot_tabs)
        content.setStretchFactor(1, 1)
        content.setSizes([290, 735])

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        layout.addLayout(buttons)
        layout.addWidget(content, 1)
        warning = QLabel("Для учебного и исследовательского использования. Приложение не ставит медицинские диагнозы.")
        warning.setWordWrap(True)
        layout.addWidget(warning)
        self.setCentralWidget(central)
        self._show_record(None)
        available = self.screen().availableGeometry()
        self.resize(min(1050, available.width() - 24), min(760, available.height() - 48))

    def _create_filter_controls(self) -> QGroupBox:
        self._low_cutoff = QDoubleSpinBox()
        self._high_cutoff = QDoubleSpinBox()
        self._filter_order = QSpinBox()
        self._filter_order.setRange(1, MAX_FILTER_ORDER)
        parameters = QGridLayout()
        frequency_fields = (("Нижняя частота", self._low_cutoff), ("Верхняя частота", self._high_cutoff))
        for column, (title, field) in enumerate(frequency_fields):
            field.setDecimals(3)
            field.setSuffix(" Гц")
            label = QLabel(title)
            label.setBuddy(field)
            parameters.addWidget(label, 0, column)
            parameters.addWidget(field, 1, column)
        order_label = QLabel("Порядок N")
        order_label.setBuddy(self._filter_order)
        parameters.addWidget(order_label, 0, 2)
        parameters.addWidget(self._filter_order, 1, 2)
        parameters.setColumnStretch(3, 1)

        self._apply_filter_button = QPushButton("Применить фильтр")
        self._apply_filter_button.clicked.connect(self._apply_filter)
        self._reset_filter_button = QPushButton("Сбросить параметры")
        self._reset_filter_button.clicked.connect(self._reset_filter_parameters)
        self._filter_status = QLabel()
        self._filter_status.setTextFormat(Qt.TextFormat.PlainText)
        self._filter_status.setWordWrap(True)
        actions = QHBoxLayout()
        actions.addWidget(self._apply_filter_button)
        actions.addWidget(self._reset_filter_button)
        actions.addStretch()

        group = QGroupBox("Фильтрация сигнала")
        controls = QVBoxLayout(group)
        controls.addLayout(parameters)
        controls.addLayout(actions)
        controls.addWidget(self._filter_status)
        self._reset_filter_parameters()
        return group

    def _reset_filter_parameters(self) -> None:
        defaults = FilterParameters()
        self._low_cutoff.setValue(defaults.low_hz)
        self._high_cutoff.setValue(defaults.high_hz)
        self._filter_order.setValue(defaults.order)

    def _create_peak_controls(self) -> QGroupBox:
        self._detect_peaks_button = QPushButton("Обнаружить R-пики")
        self._detect_peaks_button.clicked.connect(self._detect_peaks)
        self._show_peak_markers = QCheckBox("Показывать R-пики")
        self._show_peak_markers.setChecked(True)
        self._show_peak_markers.toggled.connect(self._ecg_plot.set_r_peaks_visible)
        self._peak_status = QLabel()
        self._peak_status.setTextFormat(Qt.TextFormat.PlainText)
        self._peak_status.setWordWrap(True)
        group = QGroupBox("Обнаружение R-пиков")
        layout = QVBoxLayout(group)
        layout.addWidget(self._detect_peaks_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._show_peak_markers)
        layout.addWidget(self._peak_status)
        layout.addStretch()
        return group

    def _update_peak_controls(self) -> None:
        self._detect_peaks_button.setEnabled(
            self._filtered_signal is not None and not self._filter_running and not self._peak_detection_running
        )
        self._show_peak_markers.setEnabled(
            self._peak_indices is not None and self._peak_indices.size > 0
        )
        self._detect_peaks_button.setToolTip(
            "Обнаружить R-пики в отфильтрованном сигнале"
            if self._detect_peaks_button.isEnabled() else "Сначала примените фильтр к выбранному каналу"
        )

    def _clear_peak_result(self) -> None:
        self._peak_revision += 1
        self._peak_indices = None
        self._rhythm_metrics = None
        self._rhythm_analysis = None
        self._export_button.setEnabled(False)
        self._rhythm_panel.clear_metrics()
        self._rhythm_signs_panel.clear_findings()
        self._ecg_plot.clear_r_peaks()
        self._peak_status.setText("Результатов обнаружения пока нет.")
        self._update_peak_controls()
        self._reset_accuracy()

    def _detect_peaks(self) -> None:
        if self._record is None or self._filtered_signal is None or not self._detect_peaks_button.isEnabled():
            return
        self._peak_detection_running = True
        self._clear_peak_result()
        operation = partial(detect_r_peaks, self._filtered_signal, self._record.signal.fs)
        task = SignalTask(self._peak_revision, operation)
        task.signals.finished.connect(self._finish_peak_detection, Qt.ConnectionType.QueuedConnection)
        self._peak_status.setText("Поиск R-пиков…")
        self._rhythm_panel.clear_metrics("Поиск R-пиков…")
        self._rhythm_signs_panel.clear_findings("Поиск R-пиков…")
        QThreadPool.globalInstance().start(task)

    @Slot(int, object, str)
    def _finish_peak_detection(self, revision: int, indices: np.ndarray | None, error: str) -> None:
        self._peak_detection_running = False
        if revision != self._peak_revision or self._filtered_signal is None or self._record is None:
            self._update_peak_controls()
            return
        self._peak_indices = indices
        if indices is None:
            self._peak_status.setText(f"Ошибка обнаружения R-пиков. {error}")
            message = "Расчёт недоступен из-за ошибки обнаружения R-пиков."
            self._rhythm_panel.clear_metrics(message)
            self._rhythm_signs_panel.clear_findings(message)
        else:
            self._ecg_plot.show_r_peaks(indices, self._filtered_signal)
            self._peak_status.setText(f"Найдено R-пиков: {indices.size}")
            signal = self._record.signal
            self._show_rhythm_metrics(indices, signal.fs, signal.sig_len / signal.fs)
        self._update_peak_controls()
        self._reset_accuracy()

    def _reset_accuracy(self) -> None:
        self._accuracy_metrics = None
        if self._record is None:
            self._accuracy_panel.reset("Откройте запись с эталонной разметкой.")
        elif self._record.annotation_problem:
            self._accuracy_panel.reset("Файл .atr повреждён или не читается.")
        elif self._record.reference_beats is None:
            self._accuracy_panel.reset("Для этой записи отсутствует файл .atr.")
        elif not self._record.reference_beats.size:
            self._accuracy_panel.reset("В разметке нет меток сердечных сокращений.")
        elif self._peak_indices is None:
            self._accuracy_panel.reset("Обнаружьте R-пики для оценки точности.")
        else:
            self._accuracy_panel.reset("", ready=True)

    def _evaluate_peaks(self) -> None:
        if self._record is None or self._peak_indices is None:
            return
        reference = self._record.reference_beats
        if reference is None or not reference.size:
            return
        metrics = evaluate_peaks(self._peak_indices, reference, self._record.signal.fs)
        self._accuracy_metrics = metrics
        self._accuracy_panel.show_metrics(metrics)

    def _show_rhythm_metrics(self, indices: np.ndarray, sample_rate: float, duration_s: float) -> None:
        try:
            metrics = calculate_rhythm(indices, sample_rate)
        except RhythmCalculationError as error:
            self._rhythm_panel.clear_metrics(str(error))
            self._rhythm_signs_panel.clear_findings(str(error))
        else:
            self._rhythm_metrics = metrics
            self._rhythm_panel.show_metrics(metrics)
            self._rhythm_analysis = analyze_rhythm(metrics, duration_s)
            self._rhythm_signs_panel.show_analysis(self._rhythm_analysis)
            self._export_button.setEnabled(True)

    def _export_results(self) -> None:
        if not self._export_button.isEnabled():
            return
        revision = self._peak_revision
        selection = QFileDialog.getExistingDirectory(self, "Папка для экспорта результатов", self._dialog_directory())
        if not selection:
            return

        record, peaks = self._record, self._peak_indices
        rhythm, analysis = self._rhythm_metrics, self._rhythm_analysis
        channel = self._channels.currentIndex()
        if (
            revision != self._peak_revision or record is None or channel < 0
            or peaks is None or rhythm is None or analysis is None
        ):
            QMessageBox.warning(self, "Экспорт результатов", "Результаты изменились. Выполните экспорт повторно.")
            return
        signal = record.signal
        results = AnalysisExport(
            signal.record_name, signal.sig_name[channel], signal.fs, peaks, rhythm, analysis, self._accuracy_metrics
        )
        try:
            output = export_results(Path(selection), results)
        except OSError:
            QMessageBox.warning(
                self, "Ошибка экспорта", "Не удалось записать CSV. Проверьте права на запись и свободное место в выбранной папке."
            )
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка экспорта", f"Не удалось сохранить CSV.\n{error}")
        else:
            QMessageBox.information(self, "Экспорт результатов", f"Результаты сохранены в папке\n{output}")

    @Slot(float, float)
    def _show_rhythm_interval(self, start: float, end: float) -> None:
        self._plot_tabs.setCurrentWidget(self._ecg_plot)
        self._ecg_plot.show_interval(start, end)

    def _update_filter_controls(self) -> None:
        ready = self._record is not None and self._channels.currentIndex() >= 0 and not self._filter_running
        for widget in (
            self._low_cutoff, self._high_cutoff, self._filter_order,
            self._apply_filter_button, self._reset_filter_button,
        ):
            widget.setEnabled(ready)

    def _clear_filter_result(self) -> None:
        self._filter_revision += 1
        self._filtered_signal = None
        self._ecg_plot.clear_filtered()
        self._filter_status.setText("Выберите запись и канал." if self._record is None else "Настройте и примените фильтр.")
        self._update_filter_controls()
        self._clear_peak_result()

    def _apply_filter(self) -> None:
        index = self._channels.currentIndex()
        if self._record is None or index < 0 or self._filter_running:
            return
        signal = self._record.signal
        parameters = FilterParameters(
            self._low_cutoff.value(), self._high_cutoff.value(), self._filter_order.value()
        )
        samples, sample_rate = signal.p_signal[:, index], signal.fs
        task = SignalTask(self._filter_revision, lambda: (parameters, filter_ecg(samples, sample_rate, parameters)))
        task.signals.finished.connect(self._finish_filter, Qt.ConnectionType.QueuedConnection)
        self._filter_running = True
        self._clear_peak_result()
        self._filter_status.setText("Фильтрация…")
        self._update_filter_controls()
        QThreadPool.globalInstance().start(task)

    @Slot(int, object, str)
    def _finish_filter(
        self, revision: int, result: tuple[FilterParameters, np.ndarray] | None, error: str
    ) -> None:
        self._filter_running = False
        self._update_filter_controls()
        self._update_peak_controls()
        if revision != self._filter_revision or self._record is None:
            return
        if result is None:
            if self._filtered_signal is not None:
                error += " Предыдущий результат сохранён."
            self._filter_status.setText(f"Не удалось применить фильтр. {error}")
            return

        index = self._channels.currentIndex()
        signal = self._record.signal
        parameters, filtered = result
        self._filtered_signal = filtered
        self._ecg_plot.show_filtered(filtered, signal.sig_name[index], signal.units[index])
        if self._record.reference_beats is not None:
            self._ecg_plot.show_reference_beats(self._record.reference_beats, filtered)
        self._update_peak_controls()
        locale = self._low_cutoff.locale()
        low = locale.toString(parameters.low_hz, "g", 8)
        high = locale.toString(parameters.high_hz, "g", 8)
        self._filter_status.setText(f"Применено {low}–{high} Гц, N = {parameters.order}")

    def _dialog_directory(self) -> str:
        return str(self._directory or Path.cwd())

    def _choose_directory(self) -> None:
        selection = QFileDialog.getExistingDirectory(
            self, "Выбор папки с записями ЭКГ", self._dialog_directory()
        )
        if not selection:
            return

        directory = Path(selection)
        try:
            headers = list_headers(directory)
        except OSError:
            QMessageBox.warning(self, "Ошибка чтения", "Не удалось прочитать выбранную папку.")
            return

        self._directory = directory
        folder_name = directory.name or str(directory)
        self._directory_label.setText(
            folder_name if headers else f"{folder_name}\nФайлы .hea не найдены. Выберите другую папку."
        )
        self._directory_label.setToolTip(str(directory))
        with QSignalBlocker(self._records):
            self._records.clear()
            for header in headers:
                item = QListWidgetItem(header.stem)
                item.setData(Qt.ItemDataRole.UserRole, str(header))
                self._records.addItem(item)
        self._show_record(None)

    def _open_file(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Открытие записи ЭКГ", self._dialog_directory(), "Заголовок WFDB (*.hea)"
        )
        if not filename or not self._load(Path(filename)):
            return

        with QSignalBlocker(self._records):
            self._records.setCurrentRow(-1)

    def _open_list_item(self, item: QListWidgetItem | None) -> None:
        if item is not None and not self._load(Path(item.data(Qt.ItemDataRole.UserRole))):
            self._show_record(None)
            with QSignalBlocker(self._records):
                self._records.setCurrentRow(-1)

    def _load(self, header: Path) -> bool:
        try:
            record = load_record(header)
        except (OSError, RecordLoadError) as error:
            message = str(error) if isinstance(error, RecordLoadError) else "Файл недоступен."
            QMessageBox.warning(self, "Не удалось открыть запись", message)
            return False
        self._show_record(record)
        return True

    def _show_record(self, record: LoadedRecord | None) -> None:
        self._record = record
        with QSignalBlocker(self._channels):
            self._channels.clear()
            self._channels.setEnabled(record is not None)
            if record is not None:
                self._channels.addItems(record.signal.sig_name)
        if record is None:
            self._details.setText("Запись ЭКГ не открыта")
            self._units.setText("—")
            self._ecg_plot.clear_signal()
            self._clear_filter_result()
            return

        signal = record.signal
        for field in (self._low_cutoff, self._high_cutoff):
            field.setMaximum(max(signal.fs / 2, field.value(), FilterParameters().high_hz))
        self._ecg_plot.set_time_axis(signal.sig_len, signal.fs)
        self._show_channel(self._channels.currentIndex())
        annotation_status = "загружены" if record.annotations is not None else "отсутствуют"
        if record.annotation_problem:
            annotation_status = "не удалось прочитать .atr"
        self._details.setText(
            f"Запись: {signal.record_name}\n"
            f"Частота дискретизации: {signal.fs:g} Гц\n"
            f"Продолжительность: {signal.sig_len / signal.fs:.2f} с\n"
            f"Отсчётов на канал: {signal.sig_len}\n"
            f"Каналов: {signal.n_sig}\n"
            f"Эталонные аннотации: {annotation_status}"
        )

    def _show_channel(self, index: int) -> None:
        self._clear_filter_result()
        if self._record is None or index < 0:
            return
        signal = self._record.signal
        units = signal.units[index]
        self._units.setText(units or "—")
        self._ecg_plot.show_signal(signal.p_signal[:, index], signal.sig_name[index], units)
