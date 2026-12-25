"""Trial-level response metrics on the true relative acquisition time axis."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from scientificflow.display_data import DisplayData
from scientificflow.peth import MeanSEM, PeriEventTrials, _json_number
from scientificflow.photometry_statistics import _sample_window, _window

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


# Complete, independently serializable data, using registered primitive types:
# (subject_id, event_name/condition, column_names, column_units, numeric_rows).
# A trial index refers to the supplied PeriEventTrials row, not a global ID.
ResponseRecords = tuple[str, str, list[str], list[str], np.ndarray]


def _baseline_section(source, mode, start_s, end_s):
    if mode == "already_corrected":
        if not source.baseline_corrected:
            raise ValueError("Input has no trial baseline correction; select subtract_mean or as_is explicitly")
        return None
    if mode == "as_is":
        return None
    if mode != "subtract_mean":
        raise ValueError("Baseline mode must be already_corrected, subtract_mean or as_is")
    if source.baseline_corrected:
        raise ValueError("Input has already been baseline corrected")
    time = source.time
    if (not math.isfinite(start_s) or not math.isfinite(end_s)
            or not time[0] <= start_s < end_s <= time[-1]):
        raise ValueError("Baseline window must be ordered and within the peri-event time grid")
    lo = int(np.searchsorted(time, start_s, side="left"))
    hi = int(np.searchsorted(time, end_s, side="left"))
    if hi <= lo:
        raise ValueError("Baseline window contains no samples")
    return slice(lo, hi)


def _response(time, curve, window, baseline):
    values = _sample_window(time, curve, window)
    if values is None:
        return None
    if baseline is not None:
        samples = curve[baseline]
        if not np.isfinite(samples).all():
            return None
        with np.errstate(over="raise", invalid="raise"):
            values -= float(np.mean(samples))
    return values


def _signed_areas(grid, values):
    """Integrate positive and negative parts of the piecewise-linear trace.

    Splitting each crossing at its zero is essential: clipping only the sample
    endpoints and then integrating would give the wrong area on that interval.
    """
    left, right = values[:-1], values[1:]
    dt = np.diff(grid)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        positive = dt*(.5*np.maximum(left, 0.)+.5*np.maximum(right, 0.))
        negative = dt*(.5*np.minimum(left, 0.)+.5*np.minimum(right, 0.))
        crossed = ((left < 0) & (right > 0)) | ((left > 0) & (right < 0))
        a, b = left[crossed], right[crossed]
        # Rescale before evaluating the crossing fraction to avoid overflow in
        # abs(a)+abs(b) for large finite opposite-sign endpoints.
        scale = np.maximum(np.abs(a), np.abs(b))
        first = np.abs(a)/scale
        second = np.abs(b)/scale
        fraction = first/(first+second)
        area_left = (.5*a)*(dt[crossed]*fraction)
        area_right = (.5*b)*(dt[crossed]*(1.-fraction))
        positive[crossed] = np.where(a > 0, area_left, area_right)
        negative[crossed] = np.where(a < 0, area_left, area_right)
        return float(np.sum(positive)), float(np.sum(negative))


def _measure(values, grid, metric, peak_mode):
    if values is None:
        return None
    if metric == "auc":
        with np.errstate(over="raise", invalid="raise"):
            return (float(np.trapezoid(values, grid)),)
    if metric == "peak":
        score = np.abs(values) if peak_mode == "absolute" else values
        index = int(np.argmin(score) if peak_mode == "min" else np.argmax(score))
        return float(values[index]), float(grid[index])
    return _signed_areas(grid, values)


def _units(unit, metric):
    amplitude = unit or "signal"
    if metric == "auc":
        return ["auc"], [amplitude+"·s"]
    if metric == "peak":
        return ["peak", "peak_time_s"], [amplitude, "s"]
    return ["positive_auc", "negative_auc"], [amplitude+"·s", amplitude+"·s"]


def _preview(title, records, start_s, end_s, row_label):
    subject, condition, names, units, rows = records
    columns = [f"{name} ({unit[:120]})" if unit else name for name, unit in zip(names, units)]
    subtitle = f"{subject[:120] or 'Unspecified subject'} · {condition[:120] or 'Unspecified event'}"
    return DisplayData(dict(title=title, columns=columns, count=len(rows),
                            row_label=row_label, subtitle=subtitle,
                            start_s=start_s, end_s=end_s,
                            rows=[[_json_number(v) for v in row] for row in rows[:64]]),
                       renderer="photometry.trial_metrics")


def _trial_metrics(trials, start_s, end_s, baseline_mode, baseline_start_s, baseline_end_s,
                   metric, peak_mode="max"):
    window = _window(trials.time, start_s, end_s, peak_mode)
    baseline = _baseline_section(trials, baseline_mode, baseline_start_s, baseline_end_s)
    names, units = _units(trials.unit, metric)
    measured = np.full((trials.trials.shape[0], len(names)), np.nan)
    valid = np.zeros(trials.trials.shape[0], dtype=bool)
    for index, curve in enumerate(trials.trials):
        result = _measure(_response(trials.time, curve, window, baseline), window[2], metric, peak_mode)
        if result is not None:
            if not np.isfinite(result).all():
                raise ValueError("Response metric is not representable as a finite float")
            measured[index] = result
            valid[index] = True
    rows = np.column_stack((np.arange(len(valid)), trials.events, trials.center_times, measured, valid))
    records = (trials.subject_id, trials.event_name,
               ["trial_index", "event_time_s", "center_time_s", *names, "valid"],
               ["", "s", "s", *units, ""], rows)
    return measured, records


def trial_auc(trials: PeriEventTrials, start_s: float = 0., end_s: float = 3.,
              baseline_mode: str = "already_corrected", baseline_start_s: float = -2.,
              baseline_end_s: float = 0.) -> tuple[np.ndarray, ResponseRecords, DisplayData]:
    """Signed integrated response of each trial, in signal units times seconds."""
    measured, records = _trial_metrics(trials, start_s, end_s, baseline_mode,
                                       baseline_start_s, baseline_end_s, "auc")
    return measured[:, 0].copy(), records, _preview("Trial AUC", records, start_s, end_s, "trials")


def trial_peak(trials: PeriEventTrials, start_s: float = 0., end_s: float = 3.,
               peak_mode: str = "max", baseline_mode: str = "already_corrected",
               baseline_start_s: float = -2., baseline_end_s: float = 0.
               ) -> tuple[np.ndarray, np.ndarray, ResponseRecords, DisplayData]:
    """Signed extremum and earliest time at that extremum, independently per trial."""
    measured, records = _trial_metrics(trials, start_s, end_s, baseline_mode,
                                       baseline_start_s, baseline_end_s, "peak", peak_mode)
    return (measured[:, 0].copy(), measured[:, 1].copy(), records,
            _preview(f"Trial peak ({peak_mode})", records, start_s, end_s, "trials"))


def trial_signed_area(trials: PeriEventTrials, start_s: float = 0., end_s: float = 3.,
                      baseline_mode: str = "already_corrected", baseline_start_s: float = -2.,
                      baseline_end_s: float = 0.
                      ) -> tuple[np.ndarray, np.ndarray, ResponseRecords, DisplayData]:
    """Positive and negative integrated response; the negative area retains sign."""
    measured, records = _trial_metrics(trials, start_s, end_s, baseline_mode,
                                       baseline_start_s, baseline_end_s, "signed")
    return (measured[:, 0].copy(), measured[:, 1].copy(), records,
            _preview("Trial positive and negative AUC", records, start_s, end_s, "trials"))


def individual_signed_area(summary: MeanSEM, start_s: float = 0., end_s: float = 3.,
                           baseline_mode: str = "already_corrected", baseline_start_s: float = -2.,
                           baseline_end_s: float = 0.) -> tuple[float, float, ResponseRecords, DisplayData]:
    """Signed areas of one animal's already averaged response curve."""
    if summary.level != "individual":
        raise ValueError("This node requires an individual MeanSEM, not a group average")
    window = _window(summary.time, start_s, end_s, "max")
    baseline = _baseline_section(summary, baseline_mode, baseline_start_s, baseline_end_s)
    result = _measure(_response(summary.time, summary.mean, window, baseline), window[2], "signed", "max")
    if result is not None and not np.isfinite(result).all():
        raise ValueError("Response metric is not representable as a finite float")
    positive, negative = result if result is not None else (float("nan"), float("nan"))
    names, units = _units(summary.unit, "signed")
    records = (summary.subject_id, summary.event_name, [*names, "valid"], [*units, ""],
               np.array([[positive, negative, float(result is not None)]], dtype=np.float64))
    return positive, negative, records, _preview("Individual PETH positive and negative AUC",
                                                  records, start_s, end_s, "curves")


def register_trial_nodes(functions: FunctionLibrary):
    category = "Photometry/Trial response"
    for function, title, outputs in (
        (trial_auc, "Trial AUC", ("auc", "records", "table")),
        (trial_peak, "Trial peak", ("peak", "peak_time_s", "records", "table")),
        (trial_signed_area, "Trial positive and negative AUC", ("positive_auc", "negative_auc", "records", "table")),
        (individual_signed_area, "Individual PETH positive and negative AUC",
         ("positive_auc", "negative_auc", "records", "table")),
    ):
        functions.node(id="scientificflow.photometry."+function.__name__, name=title,
                       category=category, outputs=outputs)(function)
