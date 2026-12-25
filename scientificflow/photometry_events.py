"""TTL extraction, explicit event alignment and individual PETH statistics."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from scientificflow.display_data import DisplayData
from scientificflow.events import EventSeries
from scientificflow.peth import MeanSEM, PeriEventTrials, heatmap_payload
from scientificflow.wave import Wave

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


def extract_ttl(wave: Wave, threshold: float = 0.5, hysteresis: float = 0.0,
                edge: str = "rising", include_initial_high: bool = False,
                name: str = "TTL") -> EventSeries:
    """Find the first acquired sample of each selected digital transition."""
    import numpy as np
    wave.require_complete()
    if not math.isfinite(threshold) or not math.isfinite(hysteresis) or hysteresis < 0:
        raise ValueError("TTL threshold and nonnegative hysteresis must be finite")
    if edge not in ("rising", "falling"):
        raise ValueError("TTL edge must be rising or falling")
    upper, lower = threshold + hysteresis/2, threshold - hysteresis/2
    if not math.isfinite(upper) or not math.isfinite(lower):
        raise ValueError("TTL hysteresis thresholds are not representable")
    initial_high = bool(wave.signal[0] >= threshold)
    indices = []
    if edge == "rising" and include_initial_high and initial_high:
        indices.append(0)
    # Track the state across bounded blocks. Values in a hysteresis dead band
    # maintain the last confirmed state.
    state = 1 if initial_high else -1
    target = 1 if edge == "rising" else -1
    for start in range(0, wave.signal.size, 128*1024):
        x = wave.signal[start:start+128*1024]
        if hysteresis == 0:
            states = np.where(x >= threshold, 1, -1)
        else:
            states = np.where(x >= upper, 1, np.where(x <= lower, -1, 0))
        active = np.flatnonzero(states)
        if not active.size:
            continue
        confirmed = states[active]
        previous = np.empty_like(confirmed)
        previous[0], previous[1:] = state, confirmed[:-1]
        changes = active[(confirmed == target) & (previous != target)]
        indices.extend((start + changes).tolist())
        state = int(confirmed[-1])
    return EventSeries(wave.time[indices], name=name or wave.name, subject_id=wave.subject_id)


def _window_samples(seconds, rate):
    product = seconds * rate
    if not math.isfinite(product):
        raise ValueError("Peri-event sample window is not representable")
    return math.floor(product + 0.5)


def _nearest_index(time, event):
    import numpy as np
    right = int(np.searchsorted(time, event, side="left"))
    if right == 0:
        return 0
    if right == time.size:
        return time.size-1
    return right-1 if event - float(time[right-1]) <= float(time[right]) - event else right


def align_events(wave: Wave, events: EventSeries, before_s: float = 5.0, after_s: float = 10.0,
                 min_interval_s: float = 0.0, boundary_policy: str = "drop") -> tuple[PeriEventTrials, EventSeries]:
    """Align events to their nearest recorded sample on the original acquisition clock."""
    import numpy as np
    if any(not math.isfinite(x) or x < 0 for x in (before_s, after_s, min_interval_s)):
        raise ValueError("Peri-event durations and event spacing must be finite and nonnegative seconds")
    if boundary_policy not in ("drop", "pad"):
        raise ValueError("Boundary policy must be drop or pad")
    if wave.subject_id and events.subject_id and wave.subject_id != events.subject_id:
        raise ValueError("Wave and event subject IDs do not match")
    before = _window_samples(before_s, wave.sampling_rate)
    after = _window_samples(after_s, wave.sampling_rate)
    width = before + after + 1
    if width > np.iinfo(np.intp).max:
        raise ValueError("Peri-event sample window is too large to represent")
    relative = np.arange(-before, after+1, dtype=np.float64) / wave.sampling_rate
    centers, accepted, excluded = [], [], []
    for raw in events.time:
        event = float(raw)
        if not float(wave.time[0]) <= event <= float(wave.time[-1]):
            excluded.append(event)
            continue
        center = _nearest_index(wave.time, event)
        if wave.valid_mask is not None:
            if not wave.valid_mask[center] or (boundary_policy == "drop" and
                    not wave.valid_mask[max(0, center-before):center+after+1].all()):
                excluded.append(event)
                continue
        if boundary_policy == "drop" and (center < before or center + after >= wave.time.size):
            excluded.append(event)
            continue
        if accepted and min_interval_s:
            gap = event - accepted[-1]
            tolerance = max(math.ulp(event), math.ulp(accepted[-1]), min_interval_s*1e-12)
            if gap == 0 or (gap < min_interval_s and min_interval_s - gap > tolerance):
                excluded.append(event)
                continue
        accepted.append(event)
        centers.append(center)
    matrix = np.full((len(accepted), width), np.nan, dtype=np.float64) if boundary_policy == "pad" else np.empty((len(accepted), width), dtype=np.float64)
    for row, center in enumerate(centers):
        start = center - before
        lo, hi = max(0, start), min(wave.signal.size, center + after + 1)
        matrix[row, lo-start:hi-start] = wave.signal[lo:hi]
    subject = wave.subject_id or events.subject_id
    trials = PeriEventTrials(relative, matrix, accepted, wave.time[centers],
                            wave.sampling_rate, unit=wave.unit, name=wave.name,
                            subject_id=subject, channel=wave.channel, event_name=events.name)
    return trials, EventSeries(excluded, name=events.name, subject_id=subject)


def baseline_trials(trials: PeriEventTrials, start_s: float = -2.0,
                    end_s: float = 0.0) -> tuple[PeriEventTrials, EventSeries]:
    """Subtract each trial's own finite mean over the half-open baseline interval."""
    import numpy as np
    if trials.baseline_corrected:
        raise ValueError("Trials are already baseline corrected")
    if (not math.isfinite(start_s) or not math.isfinite(end_s)
            or not float(trials.time[0]) <= start_s < end_s <= float(trials.time[-1])):
        raise ValueError("Trial baseline interval must be ordered and within the peri-event time grid")
    lo = int(np.searchsorted(trials.time, start_s, side="left"))
    hi = int(np.searchsorted(trials.time, end_s, side="left"))
    if hi <= lo:
        raise ValueError("Trial baseline interval contains no samples")
    included, excluded = [], []
    baseline = []
    for i, row in enumerate(trials.trials):
        window = row[lo:hi]
        if not np.isfinite(window).all():
            excluded.append(i)
            continue
        included.append(i)
        baseline.append(float(np.mean(window)))
    corrected = np.empty((len(included), trials.time.size), dtype=np.float64)
    with np.errstate(over="raise", invalid="ignore"):
        for i, (row, center) in enumerate(zip(included, baseline)):
            if not math.isfinite(center):
                raise ValueError("Trial baseline mean is not finite")
            corrected[i] = trials.trials[row] - center
    labels = trials.labels()
    labels["baseline_corrected"] = True
    values = PeriEventTrials(trials.time, corrected, trials.events[included], trials.center_times[included],
                             trials.sampling_rate, **labels)
    return values, EventSeries(trials.events[excluded], name=trials.event_name, subject_id=trials.subject_id)


def summary_statistics(matrix):
    """Pointwise mean and sample SEM with finite observations as rows."""
    import numpy as np
    rows, columns = matrix.shape
    mean = np.full(columns, np.nan, dtype=np.float64)
    sem = np.full(columns, np.nan, dtype=np.float64)
    n = np.zeros(columns, dtype=np.int64)
    # Bounded column blocks avoid retaining a full duplicate matrix.
    width = max(1, (256*1024)//max(1, rows))
    with np.errstate(over="raise", invalid="ignore"):
        for start in range(0, columns, width):
            stop = min(start+width, columns)
            block = matrix[:, start:stop]
            count = np.isfinite(block).sum(axis=0)
            n[start:stop] = count
            np.divide(np.nansum(block, axis=0), count, out=mean[start:stop], where=count > 0)
            residual = block - mean[start:stop]
            squared = np.nansum(residual*residual, axis=0)
            divisor = count.astype(np.float64) * (count-1)
            np.divide(squared, divisor, out=sem[start:stop], where=count > 1)
            np.sqrt(sem[start:stop], out=sem[start:stop])
    return mean, sem, n


def individual_peth(trials: PeriEventTrials) -> MeanSEM:
    """Pointwise trial mean and sample SEM; missing samples have their own n."""
    mean, sem, n = summary_statistics(trials.trials)
    return MeanSEM(trials.time, mean, sem, n, trials.sampling_rate, trials.trials.shape[0], **trials.labels())


def peth_heatmap(trials: PeriEventTrials) -> DisplayData:
    """A bounded display object; the source trials retain the full matrix."""
    return DisplayData(heatmap_payload(trials), renderer="photometry.heatmap")


def register_event_nodes(functions: FunctionLibrary):
    functions.types.register_peth()
    category = "Photometry/Events"
    for identifier, title, function, outputs in (
            ("extract_ttl", "Extract TTL events", extract_ttl, None),
            ("align_events", "Align events", align_events, ("trials", "excluded")),
            ("baseline_trials", "Baseline-correct trials", baseline_trials, ("trials", "excluded")),
            ("individual_peth", "Individual PETH (Mean SEM)", individual_peth, None),
            ("peth_heatmap", "PETH heatmap", peth_heatmap, None)):
        functions.node(id=f"scientificflow.photometry.{identifier}", name=title,
                       category=category, outputs=outputs)(function)
