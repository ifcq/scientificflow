"""Animal-level PETH statistics and time-window metrics."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from scientificflow.display_data import DisplayData
from scientificflow.object_system import Group
from scientificflow.peth import MeanSEM, _json_number
from scientificflow.photometry_events import summary_statistics

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


def group_mean_sem(individuals: Group[MeanSEM], confirm_independent: bool = False) -> MeanSEM:
    """Give each individual animal's mean curve equal weight."""
    import numpy as np
    members = individuals.members
    if not members or any(v.level != "individual" for v in members):
        raise ValueError("Group PETH requires one individual MeanSEM per animal")
    first = members[0]
    ids = tuple(v.subject_id.strip() for v in members)
    known = [v for v in ids if v]
    if len(set(known)) != len(known):
        raise ValueError("Duplicate animal IDs: combine repeated sessions per animal first")
    if len(known) != len(ids) and not confirm_independent:
        raise ValueError("Missing animal IDs: explicitly confirm one independent animal per input")
    for value in members[1:]:
        if (not math.isclose(value.sampling_rate, first.sampling_rate, rel_tol=1e-6)
                or value.time.shape != first.time.shape
                or not np.allclose(value.time, first.time, rtol=0, atol=1e-6/first.sampling_rate)):
            raise ValueError("Animal time grids or sampling rates differ")
        if any(getattr(value, field) != getattr(first, field) for field in
               ("unit", "name", "channel", "event_name", "baseline_corrected")):
            raise ValueError("Animal signal labels, event or normalization semantics differ")
    matrix = np.stack([v.mean for v in members])
    mean, sem, n = summary_statistics(matrix)
    labels = first.labels()
    labels["subject_id"] = ""
    return MeanSEM.from_group(first.time, mean, sem, n, first.sampling_rate, ids, matrix, **labels)


def _window(time, start_s, end_s, peak_mode):
    import numpy as np
    if (not math.isfinite(start_s) or not math.isfinite(end_s)
            or not float(time[0]) <= start_s < end_s <= float(time[-1])):
        raise ValueError("Metric window must be ordered and within the peri-event time grid")
    if peak_mode not in ("max", "min", "absolute"):
        raise ValueError("Peak mode must be max, min or absolute")
    lo = int(np.searchsorted(time, start_s, side="right"))
    hi = int(np.searchsorted(time, end_s, side="left"))
    grid = np.concatenate(([start_s], time[lo:hi], [end_s]))
    return lo, hi, grid


def _sample_window(time, curve, window):
    """Sample the closed metric window, with interpolated endpoint values."""
    import numpy as np
    lo, hi, grid = window
    values = np.concatenate(([np.interp(grid[0], time, curve)], curve[lo:hi],
                             [np.interp(grid[-1], time, curve)]))
    if not np.isfinite(values).all():
        return None
    return values


def _curve_metrics(time, curve, window, peak_mode):
    import numpy as np
    values = _sample_window(time, curve, window)
    if values is None:
        return None
    grid = window[2]
    score = np.abs(values) if peak_mode == "absolute" else values
    index = int(np.argmin(score) if peak_mode == "min" else np.argmax(score))
    with np.errstate(over="raise", invalid="raise"):
        auc = float(np.trapezoid(values, grid))
    return auc, float(values[index]), float(grid[index])


def peth_window_metrics(summary: MeanSEM, start_s: float = 0.0, end_s: float = 3.0,
                        peak_mode: str = "max") -> tuple[float, float, float]:
    """Signed trapezoidal area in signal units × seconds, signed peak and its time."""
    window = _window(summary.time, start_s, end_s, peak_mode)
    result = _curve_metrics(summary.time, summary.mean, window, peak_mode)
    if result is None:
        raise ValueError("Metric window contains missing samples")
    return result


def animal_window_metrics(summary: MeanSEM, start_s: float = 0.0, end_s: float = 3.0,
                          peak_mode: str = "max") -> tuple[Group[str], Group[float], Group[float],
                                                          Group[float], DisplayData]:
    """Calculate each animal's metrics, with sample SEM over valid animals."""
    import numpy as np
    window = _window(summary.time, start_s, end_s, peak_mode)
    ids = summary.subject_ids if summary.level == "group" else (summary.subject_id,)
    curves = summary.individual_data if summary.level == "group" else summary.mean[None, :]
    rows = [_curve_metrics(summary.time, curve, window, peak_mode) for curve in curves]
    values = np.asarray([row if row is not None else (np.nan, np.nan, np.nan) for row in rows],
                        dtype=np.float64)
    mean, sem, n = summary_statistics(values)
    unit = summary.unit[:120] or "signal"
    table = DisplayData(dict(
        count=len(ids), start_s=start_s, end_s=end_s, peak_mode=peak_mode,
        units=[f"{unit}·s", unit, "s"],
        rows=[[subject[:120], *(_json_number(v) for v in row)] for subject, row in zip(ids[:64], values[:64])],
        statistics=[dict(mean=_json_number(m), sem=_json_number(s), n=int(k))
                    for m, s, k in zip(mean, sem, n)]),
        renderer="photometry.window_metrics")
    return (Group("str", tuple(ids)),
            *(Group("float", tuple(float(v) for v in column)) for column in values.T), table)


def register_statistics_nodes(functions: FunctionLibrary):
    category = "Photometry/Statistics"
    for identifier, title, function, outputs in (
            ("group_mean_sem", "Group PETH (Mean SEM)", group_mean_sem, None),
            ("peth_window_metrics", "PETH AUC and peak", peth_window_metrics, ("auc", "peak", "peak_time_s")),
            ("animal_window_metrics", "Animal AUC and peak", animal_window_metrics,
             ("subjects", "auc_values", "peak_values", "peak_times_s", "table"))):
        functions.node(id=f"scientificflow.photometry.{identifier}", name=title,
                       category=category, outputs=outputs)(function)
