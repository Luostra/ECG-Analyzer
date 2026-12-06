import csv
import unittest
from codecs import BOM_UTF8
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from ecg_analyzer.core.peak_accuracy import PeakAccuracy
from ecg_analyzer.core.rhythm import calculate_rhythm
from ecg_analyzer.core.rhythm_rules import analyze_rhythm
from ecg_analyzer.data.csv_export import AnalysisExport, export_results


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


class CsvExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        peaks = np.r_[0, np.cumsum([300, 700] * 3)]
        rhythm = calculate_rhythm(peaks, 1000)
        self.results = AnalysisExport("Запись; 100", "Отведение I", 1000, peaks, rhythm, analyze_rhythm(rhythm, 30))

    def test_writes_excel_compatible_csv_with_all_analysis_results(self) -> None:
        accuracy = PeakAccuracy(8, 6, 1, 2, 6 / 7, 0.75, 0.8)
        output = export_results(self.directory, replace(self.results, accuracy=accuracy))

        self.assertEqual({path.name for path in output.iterdir()}, {
            "record.csv", "r_peaks.csv", "rr_intervals.csv", "rhythm_statistics.csv", "rhythm_findings.csv",
            "peak_accuracy.csv",
        })
        self.assertTrue(all(path.read_bytes().startswith(BOM_UTF8) for path in output.iterdir()))
        self.assertEqual(_read_csv(output / "record.csv"), [{
            "Идентификатор записи": "Запись; 100", "Канал": "Отведение I", "Частота дискретизации (Гц)": "1000",
        }])
        peaks = _read_csv(output / "r_peaks.csv")
        self.assertEqual(len(peaks), 7)
        self.assertEqual(peaks[1], {"Номер R-пика": "2", "Время R-пика (с)": "0,3"})
        self.assertEqual(peaks[-1], {"Номер R-пика": "7", "Время R-пика (с)": "3"})
        rr = _read_csv(output / "rr_intervals.csv")
        self.assertEqual(len(rr), 6)
        self.assertEqual(rr[0], {
            "Номер первого R-пика": "1", "Номер второго R-пика": "2", "Конец интервала (с)": "0,3",
            "RR (мс)": "300", "Мгновенная ЧСС (уд/мин)": "200",
        })
        stats = _read_csv(output / "rhythm_statistics.csv")[0]
        self.assertEqual(stats["Средняя ЧСС (уд/мин)"], "120")
        self.assertEqual(stats["Средняя длительность RR (мс)"], "500")
        self.assertEqual(stats["Стандартное отклонение RR (мс)"], "200")
        findings = _read_csv(output / "rhythm_findings.csv")
        self.assertEqual([row["Признак"] for row in findings], ["Учащённый ритм", "Повышенная вариабельность RR"])
        self.assertEqual(findings[1]["Коэффициент вариации RR (%)"], "40")
        self.assertEqual(findings[1]["Конец окна (с)"], "30")
        self.assertEqual(_read_csv(output / "peak_accuracy.csv")[0]["F1-score (%)"], "80")

    def test_without_accuracy_or_findings_and_repeated_export(self) -> None:
        peaks = np.arange(7) * 800
        rhythm = calculate_rhythm(peaks, 1000)
        results = replace(self.results, peak_indices=peaks, rhythm=rhythm, analysis=analyze_rhythm(rhythm, 30))
        first = export_results(self.directory, results)
        second = export_results(self.directory, results)

        self.assertNotEqual(first, second)
        self.assertEqual(len(list(first.glob("*.csv"))), 5)
        self.assertFalse((first / "peak_accuracy.csv").exists())
        self.assertEqual(_read_csv(first / "rhythm_findings.csv"), [])
        self.assertIn("Признак", (first / "rhythm_findings.csv").read_text(encoding="utf-8-sig"))

    def test_rejects_mismatched_peak_count_before_writing(self) -> None:
        with self.assertRaisesRegex(ValueError, "не совпадает"):
            export_results(self.directory, replace(self.results, peak_indices=np.array([0, 1000])))
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_removes_partial_output_on_write_error(self) -> None:
        source = self.directory / "100.hea"
        source.write_bytes(b"source")

        def partial_write(output: Path, results: AnalysisExport) -> None:
            (output / "record.csv").write_bytes(b"partial")
            raise OSError("test write error")

        with patch("ecg_analyzer.data.csv_export._write_results", side_effect=partial_write):
            with self.assertRaises(OSError):
                export_results(self.directory, self.results)
        self.assertEqual(list(self.directory.iterdir()), [source])
        self.assertEqual(source.read_bytes(), b"source")
