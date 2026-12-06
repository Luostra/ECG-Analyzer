from pathlib import Path

import numpy as np
from PySide6.QtCore import QSignalBlocker, QThreadPool, Qt, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ecg_analyzer.core.filtering import MAX_FILTER_ORDER, FilterParameters
from ecg_analyzer.data.wfdb_loader import (
    LoadedRecord,
    RecordLoadError,
    list_headers,
    load_record,
)
from ecg_analyzer.ui.ecg_plot import EcgPlot
from ecg_analyzer.ui.filter_task import FilterTask


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ECG Analyzer")
        self.resize(1050, 760)

        self._directory: Path | None = None
        self._record: LoadedRecord | None = None
        self._filtered_signal: np.ndarray | None = None
        self._filter_revision = 0
        self._filter_running = False

        choose_directory = QPushButton("Выбрать папку с записями")
        choose_directory.clicked.connect(self._choose_directory)
        open_file = QPushButton("Открыть файл записи…")
        open_file.clicked.connect(self._open_file)
        buttons = QHBoxLayout()
        buttons.addWidget(choose_directory)
        buttons.addWidget(open_file)
        buttons.addStretch()

        self._directory_label = QLabel("Папка не выбрана")
        self._directory_label.setTextFormat(Qt.TextFormat.PlainText)
        self._directory_label.setWordWrap(True)
        self._records = QListWidget()
        self._records.currentItemChanged.connect(self._open_list_item)

        self._channels = QComboBox()
        self._channels.currentIndexChanged.connect(self._show_channel)
        self._details = QLabel()
        self._details.setTextFormat(Qt.TextFormat.PlainText)
        self._details.setWordWrap(True)
        self._details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._units = QLabel()
        self._units.setTextFormat(Qt.TextFormat.PlainText)
        channel_info = QFormLayout()
        channel_info.addRow("Канал", self._channels)
        channel_info.addRow("Единицы сигнала", self._units)

        self._ecg_plot = EcgPlot()
        panel = QVBoxLayout()
        panel.addWidget(QLabel("Информация о записи"))
        panel.addWidget(self._details)
        panel.addLayout(channel_info)
        panel.addLayout(self._create_filter_controls())
        panel.addWidget(self._ecg_plot, 1)

        listing = QVBoxLayout()
        listing.addWidget(QLabel("Записи в папке"))
        listing.addWidget(self._directory_label)
        listing.addWidget(self._records)

        content = QHBoxLayout()
        content.addLayout(listing, 1)
        content.addLayout(panel, 3)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(buttons)
        layout.addLayout(content)
        self.setCentralWidget(central)
        self._show_record(None)

    def _create_filter_controls(self) -> QVBoxLayout:
        self._low_cutoff = QDoubleSpinBox()
        self._high_cutoff = QDoubleSpinBox()
        self._filter_order = QSpinBox()
        self._filter_order.setRange(1, MAX_FILTER_ORDER)
        parameters = QHBoxLayout()
        for label, field in (("Нижняя частота", self._low_cutoff), ("Верхняя частота", self._high_cutoff)):
            field.setDecimals(3)
            field.setSuffix(" Гц")
            parameters.addWidget(QLabel(label))
            parameters.addWidget(field)
        parameters.addWidget(QLabel("Порядок N"))
        parameters.addWidget(self._filter_order)
        parameters.addStretch()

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
        actions.addWidget(self._filter_status, 1)

        controls = QVBoxLayout()
        controls.addLayout(parameters)
        controls.addLayout(actions)
        self._reset_filter_parameters()
        return controls

    def _reset_filter_parameters(self) -> None:
        defaults = FilterParameters()
        self._low_cutoff.setValue(defaults.low_hz)
        self._high_cutoff.setValue(defaults.high_hz)
        self._filter_order.setValue(defaults.order)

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
        self._filter_status.clear()
        self._update_filter_controls()

    def _apply_filter(self) -> None:
        index = self._channels.currentIndex()
        if self._record is None or index < 0 or self._filter_running:
            return
        signal = self._record.signal
        parameters = FilterParameters(
            self._low_cutoff.value(), self._high_cutoff.value(), self._filter_order.value()
        )
        task = FilterTask(self._filter_revision, signal.p_signal[:, index], signal.fs, parameters)
        task.signals.finished.connect(self._finish_filter, Qt.ConnectionType.QueuedConnection)
        self._filter_running = True
        self._filter_status.setText("Фильтрация…")
        self._update_filter_controls()
        QThreadPool.globalInstance().start(task)

    @Slot(int, object, object, str)
    def _finish_filter(
        self, revision: int, parameters: FilterParameters, filtered: np.ndarray | None, error: str
    ) -> None:
        self._filter_running = False
        self._update_filter_controls()
        if revision != self._filter_revision or self._record is None:
            return
        if filtered is None:
            if self._filtered_signal is not None:
                error += " Предыдущий результат сохранён."
            self._filter_status.setText(error)
            return

        index = self._channels.currentIndex()
        signal = self._record.signal
        self._filtered_signal = filtered
        self._ecg_plot.show_filtered(filtered, signal.sig_name[index], signal.units[index])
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
        self._directory_label.setText(
            str(directory) if headers else f"{directory}\nФайлы .hea не найдены."
        )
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
        annotation_status = "Есть" if record.annotations is not None else "Нет"
        if record.annotation_problem:
            annotation_status = "Файл .atr повреждён или не читается"
        self._details.setText(
            f"Идентификатор записи: {signal.record_name}\n"
            f"Частота дискретизации: {signal.fs:g} Гц\n"
            f"Продолжительность: {signal.sig_len / signal.fs:.2f} с\n"
            f"Количество отсчётов на канал: {signal.sig_len}\n"
            f"Количество каналов: {signal.n_sig}\n"
            f"Каналы: {', '.join(signal.sig_name)}\n"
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
