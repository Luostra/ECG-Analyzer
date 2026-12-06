from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import numpy as np
import wfdb


# Коды сердечных сокращений из таблицы аннотаций PhysioNet.
_BEAT_SYMBOLS = frozenset("NLRBAaJSVrFejnE/fQ?")


class RecordLoadError(ValueError):
    """Запись ЭКГ не удалось загрузить."""


@dataclass(frozen=True)
class LoadedRecord:
    signal: wfdb.Record
    annotations: wfdb.Annotation | None
    annotation_problem: bool = False
    reference_beats: np.ndarray | None = None


def list_headers(directory: Path) -> list[Path]:
    return sorted(
        (path for path in directory.iterdir() if path.suffix == ".hea" and path.is_file()),
        key=lambda path: path.name.casefold(),
    )


def load_record(header: Path) -> LoadedRecord:
    if header.suffix != ".hea":
        raise RecordLoadError("Выберите файл заголовка с расширением .hea.")
    if not header.is_file():
        raise RecordLoadError(f"Файл заголовка «{header.name}» не найден.")

    record_path = str(header.with_suffix(""))
    try:
        signal = wfdb.rdrecord(record_path)
    except FileNotFoundError as error:
        missing = Path(error.filename).name if error.filename else "файл сигнала"
        raise RecordLoadError(f"Не найден связанный файл «{missing}».") from error
    except Exception as error:
        raise RecordLoadError(
            "Не удалось прочитать сигнал WFDB. Проверьте заголовок и связанные файлы сигнала."
        ) from error

    if (
        not signal.record_name
        or signal.fs is None
        or not isfinite(signal.fs)
        or signal.fs <= 0
        or not signal.sig_len
        or signal.sig_len <= 0
        or not signal.n_sig
        or signal.n_sig <= 0
        or signal.p_signal is None
        or signal.p_signal.shape != (signal.sig_len, signal.n_sig)
        or len(signal.sig_name or ()) != signal.n_sig
        or len(signal.units or ()) != signal.n_sig
    ):
        raise RecordLoadError("Запись содержит некорректные данные сигнала или метаданные.")

    try:
        annotations = wfdb.rdann(record_path, "atr")
        samples = annotations.sample
        if (
            samples.ndim != 1 or not samples.size or samples.dtype.kind not in "iu"
            or len(annotations.symbol) != samples.size
            or ((samples < 0) | (samples >= signal.sig_len)).any()
            or (samples[1:] < samples[:-1]).any()
        ):
            return LoadedRecord(signal, None, annotation_problem=True)
        beat_mask = [symbol in _BEAT_SYMBOLS for symbol in annotations.symbol]
        reference_beats = np.unique(samples[beat_mask]).astype(np.intp, copy=False)
    except FileNotFoundError:
        return LoadedRecord(signal, None)
    except Exception:
        return LoadedRecord(signal, None, annotation_problem=True)

    return LoadedRecord(signal, annotations, reference_beats=reference_beats)
