from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ecg_analyzer.data.wfdb_loader import (
    LoadedRecord,
    RecordLoadError,
    list_headers,
    load_record,
)
from ecg_analyzer.ui.ecg_plot import EcgPlot


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ECG Analyzer")
        self.resize(1050, 650)

        self._directory: Path | None = None
        self._record: LoadedRecord | None = None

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
            return

        signal = record.signal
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
        if self._record is None or index < 0:
            return
        signal = self._record.signal
        units = signal.units[index]
        self._units.setText(units or "—")
        self._ecg_plot.show_signal(signal.p_signal[:, index], signal.sig_name[index], units)
