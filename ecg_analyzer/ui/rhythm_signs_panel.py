from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ecg_analyzer.core.rhythm_rules import RhythmAnalysis, RhythmFinding


class RhythmSignsPanel(QWidget):
    interval_requested = Signal(float, float)

    def __init__(self) -> None:
        super().__init__()
        self._findings: tuple[RhythmFinding, ...] = ()
        self._status = QLabel()
        self._status.setWordWrap(True)
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Признак", "Интервал, с", "Значение"])
        self._table.verticalHeader().hide()
        self._table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._table.setAlternatingRowColors(True)
        self._table.setShowGrid(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self._resize_value_column()
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.itemSelectionChanged.connect(self._update_navigation)

        self._go_button = QPushButton("Показать интервал на ЭКГ")
        self._go_button.clicked.connect(self._go_to_selected_interval)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self._status)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._go_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.clear_findings()

    def clear_findings(self, message: str = "Обнаружьте R-пики для анализа ритма.") -> None:
        self._findings = ()
        self._table.setRowCount(0)
        self._status.setText(message)
        self._update_navigation()

    def show_analysis(self, analysis: RhythmAnalysis) -> None:
        self.clear_findings(
            f"Окон проанализировано: {analysis.analyzed_windows}. "
            f"Пропущено из-за недостатка RR-интервалов: {analysis.skipped_windows}. "
            f"Признаков по заданным порогам: {len(analysis.findings)}."
        )
        self._findings = analysis.findings
        self._table.setRowCount(len(self._findings))
        locale = self.locale()
        for row, finding in enumerate(self._findings):
            label, unit = finding.sign.value
            start = locale.toString(finding.start_s, "g", 10)
            end = locale.toString(finding.end_s, "g", 10)
            value = locale.toString(finding.value, "f", 2)
            for column, text in enumerate((label, f"{start}–{end}", f"{value} {unit}")):
                item = QTableWidgetItem(text)
                if column:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self._table.setItem(row, column, item)
        self._resize_value_column()

    def _resize_value_column(self) -> None:
        self._table.resizeColumnToContents(2)
        text_width = self._table.fontMetrics().horizontalAdvance("000,00 уд/мин")
        self._table.setColumnWidth(2, max(self._table.columnWidth(2), text_width) + 24)

    def _update_navigation(self) -> None:
        self._go_button.setEnabled(bool(self._table.selectedItems()))

    def _go_to_selected_interval(self) -> None:
        selected = self._table.selectedIndexes()
        if selected:
            finding = self._findings[selected[0].row()]
            self.interval_requested.emit(finding.start_s, finding.end_s)
