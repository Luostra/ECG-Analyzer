import csv
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp

import numpy as np

from ecg_analyzer.core.peak_accuracy import MATCH_TOLERANCE_MS, PeakAccuracy
from ecg_analyzer.core.rhythm import RhythmMetrics
from ecg_analyzer.core.rhythm_rules import RhythmAnalysis, RhythmFinding, RhythmSign


@dataclass(frozen=True)
class AnalysisExport:
    record_id: str
    channel: str
    sample_rate: float
    peak_indices: np.ndarray
    rhythm: RhythmMetrics
    analysis: RhythmAnalysis
    accuracy: PeakAccuracy | None = None


def export_results(directory: Path, results: AnalysisExport) -> Path:
    if not isfinite(results.sample_rate) or results.sample_rate <= 0:
        raise ValueError("Частота дискретизации должна быть положительным числом.")
    rhythm = results.rhythm
    interval_count = len(results.peak_indices) - 1
    if interval_count <= 0 or any(
        len(series) != interval_count for series in (rhythm.interval_end_times_s, rhythm.rr_ms, rhythm.heart_rate_bpm)
    ):
        raise ValueError("Количество R-пиков и RR-интервалов не совпадает.")

    output = Path(mkdtemp(prefix="ecg-results-", dir=directory))
    try:
        _write_results(output, results)
    except BaseException:
        rmtree(output, ignore_errors=True)
        raise
    return output


def _write_results(output: Path, results: AnalysisExport) -> None:
    rhythm, analysis = results.rhythm, results.analysis
    _write_csv(
        output / "record.csv",
        ("Идентификатор записи", "Канал", "Частота дискретизации (Гц)"),
        [(_spreadsheet_text(results.record_id), _spreadsheet_text(results.channel), _number(results.sample_rate))],
    )
    _write_csv(
        output / "r_peaks.csv", ("Номер R-пика", "Время R-пика (с)"),
        ((ordinal, _number(index / results.sample_rate)) for ordinal, index in enumerate(results.peak_indices, 1)),
    )
    _write_csv(
        output / "rr_intervals.csv",
        ("Номер первого R-пика", "Номер второго R-пика", "Конец интервала (с)", "RR (мс)", "Мгновенная ЧСС (уд/мин)"),
        (
            (ordinal, ordinal + 1, _number(time), _number(rr), _number(bpm))
            for ordinal, (time, rr, bpm) in enumerate(
                zip(rhythm.interval_end_times_s, rhythm.rr_ms, rhythm.heart_rate_bpm, strict=True), 1
            )
        ),
    )
    _write_csv(
        output / "rhythm_statistics.csv",
        (
            "Средняя ЧСС (уд/мин)", "Минимальная ЧСС (уд/мин)", "Максимальная ЧСС (уд/мин)",
            "Средняя длительность RR (мс)", "Стандартное отклонение RR (мс)", "Коэффициент вариации RR (%)",
            "Проанализировано окон", "Пропущено окон",
        ),
        [(
            _number(rhythm.mean_bpm), _number(rhythm.min_bpm), _number(rhythm.max_bpm),
            _number(rhythm.mean_rr_ms), _number(rhythm.std_rr_ms), _number(rhythm.cv_rr_percent),
            analysis.analyzed_windows, analysis.skipped_windows,
        )],
    )
    _write_csv(
        output / "rhythm_findings.csv",
        ("Признак", "Начало окна (с)", "Конец окна (с)", "Средняя ЧСС (уд/мин)", "Коэффициент вариации RR (%)"),
        (_finding_row(finding) for finding in analysis.findings),
    )
    if results.accuracy is not None:
        accuracy = results.accuracy
        _write_csv(
            output / "peak_accuracy.csv",
            ("Эталонные сокращения", "TP", "FP", "FN", "Precision (%)", "Recall (%)", "F1-score (%)", "Допуск (мс)"),
            [(
                accuracy.reference_count, accuracy.tp, accuracy.fp, accuracy.fn,
                _number(100 * accuracy.precision), _number(100 * accuracy.recall), _number(100 * accuracy.f1),
                MATCH_TOLERANCE_MS,
            )],
        )


def _finding_row(finding: RhythmFinding) -> tuple[str, str, str, str, str]:
    label, _ = finding.sign.value
    value = _number(finding.value)
    mean_bpm, cv_percent = ("", value) if finding.sign is RhythmSign.HIGH_VARIABILITY else (value, "")
    return label, _number(finding.start_s), _number(finding.end_s), mean_bpm, cv_percent


def _write_csv(path: Path, headers: Sequence[str], rows: Iterable[Sequence[str | int]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)


def _number(value: float) -> str:
    return format(value, ".15g").replace(".", ",")


def _spreadsheet_text(value: str) -> str:
    # Метаданные WFDB могут начинаться с символа формулы Excel.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
