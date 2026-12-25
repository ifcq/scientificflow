"""Fiber photometry input nodes. The generic graph engine schedules these normally."""
from __future__ import annotations

from array import array
import csv
import math
from pathlib import Path
from typing import TYPE_CHECKING

from scientificflow.events import EventSeries
from scientificflow.object_system import FileObject
from scientificflow.wave import Wave

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


def file_reference(path: str = "") -> FileObject:
    """Construct a data-only file reference. Reading is a separate explicit run."""
    if not path.strip():
        raise ValueError("Enter a file path")
    return FileObject(path)


def _tdms_to_wave(path: Path, signal_channel: str, sampling_rate: float,
                  name: str, channel: str) -> Wave:
    from nptdms import TdmsFile
    import numpy as np

    with TdmsFile.open(path) as tdms:
        matches = [candidate for group in tdms.groups() for candidate in group.channels()
                   if candidate.name == signal_channel]
        if len(matches) != 1:
            raise ValueError(f"{path.name}: expected one TDMS channel named {signal_channel!r}, "
                             f"found {len(matches)}")
        signal = matches[0][:]
    return Wave.uniform(signal, sampling_rate, name=name, channel=channel,
                        valid_mask=np.isfinite(signal))


def qianaoxingke_single_to_wave(file: FileObject, sampling_rate: float = 50.0,
                                signal_channel: str = "未命名 1") -> Wave:
    """Import the selected data channel from a single-color recording."""
    path = Path(file.path)
    return _tdms_to_wave(path, signal_channel, sampling_rate, signal_channel, signal_channel)


def qianaoxingke_triple_to_wave(file: FileObject,
                                signal_channel: str = "未命名 1") -> tuple[Wave, Wave, Wave]:
    """Import all three wavelength recordings from any one sibling file."""
    channels = ("Cal470", "Cal405", "Cal580")
    path = Path(file.path)
    selected = next((channel for channel in channels if path.stem.endswith(channel)), None)
    if path.suffix.lower() != ".tdms" or selected is None:
        raise ValueError("Select a Cal470, Cal405 or Cal580 TDMS recording file")
    prefix = path.stem[:-len(selected)]
    siblings = [path.with_name(prefix + channel + path.suffix) for channel in channels]
    missing = [sibling.name for sibling in siblings if not sibling.is_file()]
    if missing:
        raise FileNotFoundError("Missing TDMS recording file(s): " + ", ".join(missing))
    cal470, cal405, cal580 = (
        _tdms_to_wave(sibling, signal_channel, 40.0, channel, channel)
        for sibling, channel in zip(siblings, channels)
    )
    return cal470, cal405, cal580


def _time_scale(unit):
    scales = {"s": 1.0, "ms": 1e-3, "us": 1e-6}
    if unit not in scales:
        raise ValueError("Time unit must be s, ms or us")
    return scales[unit]


def _numeric(cell, column, line):
    try:
        value = float(cell)
    except ValueError:
        raise ValueError(f"CSV row {line}, column {column!r}: expected a number") from None
    if not math.isfinite(value):
        raise ValueError(f"CSV row {line}, column {column!r}: expected a finite number")
    return value


def _read_columns(file, columns, rate_column="", missing_signal=False):
    """Read selected columns into compact numerical buffers in one CSV pass."""
    import numpy as np
    selected = (*columns, rate_column) if rate_column else columns
    if any(not name for name in selected) or len(set(selected)) != len(selected):
        raise ValueError("Select distinct nonempty CSV column names")
    buffers = [array("d") for _ in columns]
    rate = None
    with Path(file.path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, None)
        if not header or any(not name.strip() for name in header) or len(set(header)) != len(header):
            raise ValueError("CSV requires a header with unique nonempty column names")
        missing = [name for name in selected if name not in header]
        if missing:
            raise ValueError("CSV column not found: " + ", ".join(missing))
        indices = [header.index(name) for name in columns]
        rate_index = header.index(rate_column) if rate_column else None
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"CSV row {reader.line_num}: expected {len(header)} columns")
            for buffer, index, name in zip(buffers, indices, columns):
                if missing_signal and name == columns[0]:
                    cell = row[index].strip()
                    try:
                        buffer.append(float(cell) if cell else float("nan"))
                    except ValueError:
                        raise ValueError(f"CSV row {reader.line_num}, column {name!r}: expected a number or blank") from None
                else:
                    buffer.append(_numeric(row[index], name, reader.line_num))
            if rate_index is not None:
                cell = row[rate_index].strip()
                # GuPPy-style sampling-rate metadata can occupy just one row.
                if cell and cell.lower() != "nan":
                    candidate = _numeric(cell, rate_column, reader.line_num)
                    if candidate <= 0 or (rate is not None and not math.isclose(candidate, rate, rel_tol=1e-6)):
                        raise ValueError("CSV sampling rates must be positive and consistent")
                    rate = candidate if rate is None else rate
    if rate_column and rate is None:
        raise ValueError("Selected sampling rate column contains no valid rate")
    return tuple(np.asarray(buffer, dtype=np.float64) for buffer in buffers), rate


def _wave_columns(file, signal_column, time_column, time_unit, sampling_rate,
                  sampling_rate_column, start_time_s, missing_signal=False):
    scale = _time_scale(time_unit)
    if not math.isfinite(sampling_rate) or sampling_rate < 0:
        raise ValueError("Sampling rate must be positive Hz, or 0 to infer")
    if not math.isfinite(start_time_s) or (time_column and start_time_s != 0.0):
        raise ValueError("Specify a finite start_time_s only when time_column is blank")
    columns = (signal_column, time_column) if time_column else (signal_column,)
    values, column_rate = _read_columns(file, columns, sampling_rate_column, missing_signal)
    signal = values[0]
    if not signal.size:
        raise ValueError("CSV signal contains no samples")
    if column_rate is not None:
        if sampling_rate and not math.isclose(sampling_rate, column_rate, rel_tol=1e-6):
            raise ValueError("Explicit sampling rate disagrees with CSV metadata")
        sampling_rate = sampling_rate or column_rate

    if not time_column:
        if sampling_rate <= 0:
            raise ValueError("Supply a sampling rate or sampling rate column without timestamps")
        return signal, None, sampling_rate

    time = values[1]
    time *= scale
    if sampling_rate == 0:
        if time.size < 2:
            raise ValueError("At least two timestamps are needed to infer the sampling rate")
        duration = float(time[-1]) - float(time[0])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("CSV timestamps must be strictly increasing")
        sampling_rate = (time.size - 1) / duration
    return signal, time, sampling_rate


def csv_to_wave(file: FileObject, signal_column: str = "data",
                time_column: str = "timestamps", time_unit: str = "s",
                sampling_rate: float = 0.0, sampling_rate_column: str = "",
                start_time_s: float = 0.0, subject_id: str = "",
                channel: str = "", unit: str = "", name: str = "") -> Wave:
    """Import one fluorescence channel with strict time-grid validation."""
    signal, time, rate = _wave_columns(file, signal_column, time_column, time_unit,
                                      sampling_rate, sampling_rate_column, start_time_s)
    labels = dict(subject_id=subject_id, channel=channel, unit=unit, name=name)
    if time is None:
        return Wave.uniform(signal, rate, start_time_s, **labels)
    # Wave checks every interval, including the declared or inferred rate.
    return Wave(signal, time, rate, **labels)


def csv_to_regular_wave(file: FileObject, signal_column: str = "data",
                        time_column: str = "timestamps", time_unit: str = "s",
                        sampling_rate: float = 0.0, sampling_rate_column: str = "",
                        max_error_samples: float = 0.01, subject_id: str = "",
                        channel: str = "", unit: str = "", name: str = "") -> tuple[Wave, float]:
    """Explicitly replace a nearly regular clock grid without interpolating samples."""
    import numpy as np
    if not time_column or not math.isfinite(max_error_samples) or not 0 <= max_error_samples < 0.5:
        raise ValueError("Select a time column and a maximum grid error in [0, 0.5) samples")
    signal, time, rate = _wave_columns(file, signal_column, time_column, time_unit,
                                      sampling_rate, sampling_rate_column, 0.0)
    if not math.isfinite(rate) or rate <= 0 or not np.isfinite(time).all():
        raise ValueError("Regular-grid import requires finite timestamps and positive finite Hz")
    grid = float(time[0]) + np.arange(time.size, dtype=np.float64) / rate
    error = 0.0
    block = 128 * 1024
    for start in range(0, time.size, block):
        stop = min(start + block, time.size)
        lo = max(0, start - 1)
        if np.any(time[lo+1:stop] <= time[lo:stop-1]):
            raise ValueError("Regular-grid import requires strictly increasing timestamps")
        error = max(error, float(np.max(np.abs(time[start:stop] - grid[start:stop]))) * rate)
    if not math.isfinite(error) or error > max_error_samples:
        raise ValueError(f"Clock deviation {error:.6g} samples exceeds the configured grid tolerance")
    wave = Wave(signal, grid, rate, subject_id=subject_id, channel=channel, unit=unit, name=name)
    return wave, error


def csv_to_masked_wave(file: FileObject, signal_column: str = "data",
                       time_column: str = "timestamps", time_unit: str = "s",
                       sampling_rate: float = 0.0, sampling_rate_column: str = "",
                       start_time_s: float = 0.0, subject_id: str = "",
                       channel: str = "", unit: str = "", name: str = "") -> Wave:
    """Preserve missing signal cells on the original, strictly regular clock."""
    import numpy as np
    signal, time, rate = _wave_columns(file, signal_column, time_column, time_unit,
                                      sampling_rate, sampling_rate_column, start_time_s, True)
    labels = dict(subject_id=subject_id, channel=channel, unit=unit, name=name,
                  valid_mask=np.isfinite(signal))
    if time is None:
        return Wave.uniform(signal, rate, start_time_s, **labels)
    return Wave(signal, time, rate, **labels)


def csv_to_events(file: FileObject, time_column: str = "timestamps", time_unit: str = "s",
                  name: str = "", subject_id: str = "") -> EventSeries:
    """Import ordered behavioral/TTL point timestamps, including an empty series."""
    scale = _time_scale(time_unit)
    (time,), _ = _read_columns(file, (time_column,))
    time *= scale
    return EventSeries(time, name=name, subject_id=subject_id)


def register_photometry_nodes(functions: FunctionLibrary):
    from scientificflow.function_library import Configurable

    functions.types.register_wave()
    functions.types.register_events()
    category = "Photometry/Import"
    for identifier, title, function in (
            ("file_reference", "File reference", file_reference),
            ("csv_to_wave", "CSV to Wave", csv_to_wave),
            ("csv_to_masked_wave", "CSV to Wave (preserve missing)", csv_to_masked_wave),
            ("csv_to_events", "CSV to Events", csv_to_events)):
        functions.node(id=f"scientificflow.photometry.{identifier}", name=title,
                       category=category)(function)

    functions.node(id="scientificflow.photometry.csv_to_regular_wave", name="CSV to regular-grid Wave",
                   category=category, outputs=("wave", "max_error_samples"))(csv_to_regular_wave)

    functions.node(id="scientificflow.photometry.qianaoxingke_single_to_wave",
                   name="从千奥星科单色记录数据创建wave", category=category,
                   inputs={"sampling_rate": Configurable(unit="Hz")})(qianaoxingke_single_to_wave)
    functions.node(id="scientificflow.photometry.qianaoxingke_triple_to_wave",
                   name="从千奥星科三色记录数据创建wave", category=category,
                   outputs=("Cal470", "Cal405", "Cal580"))(qianaoxingke_triple_to_wave)

    from scientificflow.photometry_processing import register_processing_nodes
    register_processing_nodes(functions)

    from scientificflow.photometry_events import register_event_nodes
    register_event_nodes(functions)

    from scientificflow.photometry_statistics import register_statistics_nodes
    register_statistics_nodes(functions)

    from scientificflow.photometry_quality import register_quality_nodes
    register_quality_nodes(functions)

    from scientificflow.photometry_robust import register_robust_nodes
    register_robust_nodes(functions)

    from scientificflow.photometry_normalization import register_normalization_nodes
    register_normalization_nodes(functions)

    from scientificflow.photometry_transients import register_transient_nodes
    register_transient_nodes(functions)

    from scientificflow.photometry_trials import register_trial_nodes
    register_trial_nodes(functions)
