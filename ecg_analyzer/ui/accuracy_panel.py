from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ecg_analyzer.core.peak_accuracy import MATCH_TOLERANCE_MS, PeakAccuracy


class AccuracyPanel(QWidget):
    _COUNT_FIELDS = (
        ("reference_count", "Эталонные сокращения"),
        ("tp", "Правильные обнаружения (TP)"),
        ("fp", "Ложные обнаружения (FP)"),
        ("fn", "Пропущенные сокращения (FN)"),
    )
    _SCORE_FIELDS = (
        ("precision", "Precision"),
        ("recall", "Recall"),
        ("f1", "F1-score"),
    )

    def __init__(self) -> None:
        super().__init__()
        self.evaluate_button = QPushButton("Оценить точность обнаружения")
        controls = QHBoxLayout()
        controls.addWidget(self.evaluate_button)
        controls.addWidget(QLabel(f"Допуск ±{MATCH_TOLERANCE_MS} мс"))
        controls.addStretch()

        self._values: dict[str, QLabel] = {}
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for field, title in (*self._COUNT_FIELDS, *self._SCORE_FIELDS):
            value = QLabel()
            self._values[field] = value
            form.addRow(title, value)

        self._status = QLabel()
        self._status.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addLayout(controls)
        layout.addLayout(form)
        layout.addWidget(self._status)
        layout.addStretch()

    def reset(self, message: str, *, ready: bool = False) -> None:
        for value in self._values.values():
            value.setText("—")
        self._status.setText(message)
        self.evaluate_button.setEnabled(ready)

    def show_metrics(self, metrics: PeakAccuracy) -> None:
        for field, _ in self._COUNT_FIELDS:
            self._values[field].setText(str(getattr(metrics, field)))
        for field, _ in self._SCORE_FIELDS:
            score = self.locale().toString(getattr(metrics, field) * 100, "f", 2)
            self._values[field].setText(f"{score} %")
        self._status.setText("Оценка завершена.")
