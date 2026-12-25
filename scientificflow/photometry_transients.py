"""Spontaneous fluorescence transient detection on the original sample clock."""
from __future__ import annotations

import math
import warnings
from typing import TYPE_CHECKING

import numpy as np

from scientificflow.display_data import DisplayData
from scientificflow.events import EventSeries
from scientificflow.wave import Wave

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


# Portable float64 columns, including zero-row arrays. Index bounds are sample
# indices, segment_stop is exclusive; all event timestamps are acquired seconds.
PEAK_COLUMNS = (
    "sample_index", "peak_time_s", "direction", "baseline", "peak_value",
    "score", "start_s", "stop_s", "complete", "split",
    "segment_start", "segment_stop", "prominence", "search_samples", "boundary_level",
)
(INDEX, TIME, SIGN, BASE, VALUE, SCORE, START, STOP, COMPLETE, SPLIT,
 SEG_START, SEG_STOP, PROM, SEARCH, LEVEL) = range(len(PEAK_COLUMNS))


def _runs(valid):
    edges = np.flatnonzero(np.diff(np.r_[False, valid, False]))
    return zip(edges[::2], edges[1::2])


def _directions(direction):
    if direction == "positive":
        return ((0, 1),)
    if direction == "negative":
        return ((1, -1),)
    if direction == "both":
        return ((0, 1), (1, -1))
    raise ValueError("Direction must be positive, negative or both")


def _samples(wave, seconds, minimum=0):
    product = seconds*wave.sampling_rate
    if not math.isfinite(product) or product < 0:
        raise ValueError("Duration must be finite nonnegative seconds")
    count = math.ceil(product)
    if count < minimum:
        raise ValueError(f"Duration must cover at least {minimum} samples")
    return count


def _signal(wave):
    with np.errstate(over="raise", invalid="raise"):
        return np.asarray(wave.signal, dtype=np.float64)


def _valid(wave):
    return np.ones(wave.signal.shape, dtype=bool) if wave.valid_mask is None else wave.valid_mask


def _preview(title, columns, values):
    return DisplayData({"title": title, "columns": list(columns), "count": len(values),
                        "rows": [[float(v) if math.isfinite(v) else None for v in row]
                                 for row in values[:64]]}, renderer="photometry.transients")


def _nearest_crossing(times, oriented, peak, bound, level, left):
    """Nearest crossing between a peak and an inclusive search limit."""
    if left:
        choices = np.flatnonzero(oriented[bound:peak] <= level)
        if not choices.size:
            return np.nan
        a = bound + int(choices[-1])
        b = a + 1
    else:
        choices = np.flatnonzero(oriented[peak+1:bound+1] <= level)
        if not choices.size:
            return np.nan
        b = peak + 1 + int(choices[0])
        a = b - 1
    fraction = (level-oriented[a])/(oriented[b]-oriented[a])
    return float(times[a] + fraction*(times[b]-times[a]))


def _geometry(wave, oriented, table):
    """Fill crossings, with a reproducible valley division for neighboring peaks."""
    if not len(table):
        return
    times = wave.time
    for i, row in enumerate(table):
        peak, lo, hi = map(int, row[[INDEX, SEG_START, SEG_STOP]])
        level = row[SIGN]*row[BASE] + row[LEVEL]
        if oriented[peak] <= level:
            continue
        left = int(table[i-1, INDEX]) if i else lo
        right = int(table[i+1, INDEX]) if i+1 < len(table) else hi-1
        row[START] = _nearest_crossing(times, oriented, peak, left, level, True)
        row[STOP] = _nearest_crossing(times, oriented, peak, right, level, False)
    for left, right in zip(table[:-1], table[1:]):
        a, b = int(left[INDEX]), int(right[INDEX])
        if (oriented[a] <= left[SIGN]*left[BASE]+left[LEVEL] or
                oriented[b] <= right[SIGN]*right[BASE]+right[LEVEL]):
            continue
        # If either threshold was not reached between peaks, or the two
        # independently estimated intervals overlap, divide at the valley.
        if (np.isnan(left[STOP]) or np.isnan(right[START])
                or left[STOP] > right[START]):
            valley = float(times[a + np.argmin(oriented[a:b+1])])
            if np.isnan(left[STOP]) or left[STOP] > valley:
                left[STOP], left[SPLIT] = valley, 1.
            if np.isnan(right[START]) or right[START] < valley:
                right[START], right[SPLIT] = valley, 1.
    table[:, COMPLETE] = (np.isfinite(table[:, START]) & np.isfinite(table[:, STOP])
                          & (table[:, START] < table[:, TIME]) & (table[:, TIME] < table[:, STOP]))


def _spaced(indices, scores, distance, length):
    """Deterministic score priority, ties favor the earlier acquired peak."""
    if distance <= 1:
        return np.arange(indices.size)
    order = np.lexsort((indices, -scores))
    blocked = np.zeros(length, dtype=bool)
    keep = []
    for i in order:
        index = int(indices[i])
        if not blocked[index]:
            keep.append(i)
            blocked[max(0, index-distance+1):min(length, index+distance)] = True
    return np.asarray(sorted(keep, key=lambda i: indices[i]), dtype=np.int64)


def _collect(wave, direction, valid, bases, scores, threshold, min_distance_s,
             search_s, boundary_level):
    from scipy.signal import find_peaks, peak_prominences
    if not math.isfinite(boundary_level) or boundary_level < 0:
        raise ValueError("Boundary level must be finite and nonnegative")
    distance = _samples(wave, min_distance_s)
    search = _samples(wave, search_s)
    if search:
        search = max(3, search + (search % 2 == 0))
    window = search or None
    chunks = []
    raw = _signal(wave)
    for column, sign in _directions(direction):
        oriented = sign*raw
        for lo, hi in _runs(valid[:, column]):
            segment = oriented[lo:hi]
            peaks, _ = find_peaks(segment)
            if not peaks.size:
                continue
            if scores is None:
                prominences = peak_prominences(segment, peaks, wlen=window)[0]
                accepted = prominences >= threshold
                peaks, priority = peaks[accepted], prominences[accepted]
            else:
                priority = scores[lo+peaks, column]
                accepted = priority > threshold
                peaks, priority = peaks[accepted], priority[accepted]
            keep = _spaced(peaks, priority, distance, len(segment))
            peaks, priority = peaks[keep], priority[keep]
            if not peaks.size:
                continue
            prominence = priority if scores is None else peak_prominences(segment, peaks, wlen=window)[0]
            indices = peaks+lo
            rows = np.full((indices.size, len(PEAK_COLUMNS)), np.nan)
            rows[:, INDEX] = indices
            rows[:, TIME] = wave.time[indices]
            rows[:, SIGN] = sign
            rows[:, BASE] = bases[indices, column]
            rows[:, VALUE] = raw[indices]
            rows[:, SCORE] = priority
            rows[:, COMPLETE:SPLIT+1] = 0.
            rows[:, SEG_START], rows[:, SEG_STOP] = lo, hi
            rows[:, PROM] = prominence
            rows[:, SEARCH], rows[:, LEVEL] = search, boundary_level
            _geometry(wave, oriented, rows)
            chunks.append(rows)
    table = np.concatenate(chunks) if chunks else np.empty((0, len(PEAK_COLUMNS)))
    table = table[np.argsort(table[:, INDEX], kind="stable")]
    _validate_table(wave, table)
    events = EventSeries(table[:, TIME], name="Calcium transients", subject_id=wave.subject_id)
    preview = _preview("Detected transients", PEAK_COLUMNS[:10], table[:, :10])
    return table, events, ~valid, preview


def _mad_thresholds(chunk, first_multiplier, second_multiplier):
    """The two median/MAD passes used by GuPPy, without altering sample indices."""
    median = float(np.median(chunk))
    mad = float(np.median(np.abs(chunk-median)))
    first = median+first_multiplier*mad
    kept = chunk[chunk <= first]
    if not kept.size:
        return np.nan, np.nan, np.nan, np.nan
    center = float(np.median(kept))
    spread = float(np.median(np.abs(kept-center)))
    return first, center+second_multiplier*spread, center, spread


def detect_mad(wave: Wave, window_s: float = 15., first_multiplier: float = 2.,
               second_multiplier: float = 3., step_s: float = 0., min_distance_s: float = .2,
               direction: str = "positive", boundary_level: float = 0.
               ) -> tuple[np.ndarray, EventSeries, np.ndarray, np.ndarray, np.ndarray, DisplayData]:
    """Two-stage local MAD detection; bad windows are explicitly excluded."""
    if (not math.isfinite(first_multiplier) or first_multiplier <= 0
            or not math.isfinite(second_multiplier) or second_multiplier <= 0):
        raise ValueError("MAD multipliers must be finite and positive")
    width = _samples(wave, window_s, 3)
    step = _samples(wave, step_s, 1) if step_s else width
    if step > width:
        raise ValueError("MAD step cannot exceed window length")
    raw = _signal(wave)
    shape = (raw.size, 2)
    valid = np.zeros(shape, dtype=bool)
    bases, scores, first, second = (np.full(shape, np.nan) for _ in range(4))
    for col, sign in _directions(direction):
        oriented = sign*raw
        for lo, hi in _runs(_valid(wave)):
            for start in range(lo, hi, step):
                chunk = oriented[start:min(start+width, hi)]
                if chunk.size < 3:
                    continue
                threshold1, threshold2, center, spread = _mad_thresholds(chunk, first_multiplier, second_multiplier)
                owned = slice(start, min(start+step, hi))
                first[owned, col] = sign*threshold1
                second[owned, col] = sign*threshold2
                if not math.isfinite(spread) or spread <= 0:
                    continue
                bases[owned, col] = sign*center
                # Compare the actual fluorescence threshold strictly. The
                # normalized score is only used to prioritize nearby peaks.
                scores[owned, col] = np.where(oriented[owned] > threshold2,
                                               (oriented[owned]-center)/spread, -np.inf)
                valid[owned, col] = True
    peaks, events, excluded, preview = _collect(wave, direction, valid, bases, scores,
                                                -np.inf, min_distance_s, 0., boundary_level)
    return peaks, events, excluded, first, second, preview


def detect_prominence(wave: Wave, min_prominence: float = 0., baseline: float = 0.,
                      search_s: float = 0., min_distance_s: float = .2,
                      direction: str = "positive", boundary_level: float = 0.
                      ) -> tuple[np.ndarray, EventSeries, np.ndarray, DisplayData]:
    """Local peaks by SciPy prominence, with an explicit shape baseline."""
    if not math.isfinite(min_prominence) or min_prominence <= 0 or not math.isfinite(baseline):
        raise ValueError("Specify a positive minimum prominence and finite baseline")
    valid = np.zeros((wave.signal.size, 2), dtype=bool)
    for col, _ in _directions(direction):
        valid[:, col] = _valid(wave)
    bases = np.full(valid.shape, baseline)
    return _collect(wave, direction, valid, bases, None, min_prominence,
                    min_distance_s, search_s, boundary_level)


def detect_sd(wave: Wave, baseline_start_s: float = 0., baseline_end_s: float = 1.,
              k: float = 3., min_distance_s: float = .2, direction: str = "positive",
              boundary_level: float = 0.
              ) -> tuple[np.ndarray, EventSeries, np.ndarray, np.ndarray, DisplayData]:
    """Strictly exceed the baseline's signed mean plus k population SD."""
    if not math.isfinite(k) or k <= 0:
        raise ValueError("SD multiplier must be finite and positive")
    if (not math.isfinite(baseline_start_s) or not math.isfinite(baseline_end_s)
            or not wave.time[0] <= baseline_start_s < baseline_end_s <= wave.time[-1]):
        raise ValueError("Specify a finite ordered baseline window within the Wave")
    lo = np.searchsorted(wave.time, baseline_start_s)
    hi = np.searchsorted(wave.time, baseline_end_s, side="right")
    raw = _signal(wave)
    section = raw[lo:hi]
    if section.size < 3 or not np.isfinite(section).all():
        raise ValueError("SD baseline requires at least three complete samples")
    center = float(section.mean())
    spread = float(section.std(ddof=0))
    if not math.isfinite(spread) or spread <= 0 or np.ptp(section) == 0:
        raise ValueError("SD baseline must vary")
    valid = np.zeros((raw.size, 2), dtype=bool)
    scores, limits = np.full(valid.shape, np.nan), np.full(valid.shape, np.nan)
    for col, sign in _directions(direction):
        valid[:, col] = _valid(wave)
        selected = raw[valid[:, col]]
        scores[valid[:, col], col] = np.where(sign*selected > sign*center+k*spread,
                                              sign*(selected-center)/spread, -np.inf)
        limits[valid[:, col], col] = center+sign*k*spread
    peaks, events, excluded, preview = _collect(wave, direction, valid, np.full(valid.shape, center),
                                                scores, -np.inf, min_distance_s, 0., boundary_level)
    return peaks, events, excluded, limits, preview


def _validate_table(wave, peaks):
    if (peaks.ndim != 2 or peaks.shape[1] != len(PEAK_COLUMNS)
            or peaks.dtype != np.dtype("float64")):
        raise ValueError("Connect the full float64 peaks array from a transient detector")
    if not len(peaks):
        return
    required = peaks[:, [INDEX,TIME,SIGN,BASE,VALUE,SCORE,COMPLETE,SPLIT,SEG_START,SEG_STOP,PROM,SEARCH,LEVEL]]
    index_columns = peaks[:, [INDEX,SEG_START,SEG_STOP,SEARCH]]
    if (not np.isfinite(required).all() or not (index_columns == np.floor(index_columns)).all()
            or (peaks[:, SEG_START] < 0).any() or (peaks[:, SEG_STOP] > wave.signal.size).any()
            or (peaks[:, INDEX] <= peaks[:, SEG_START]).any()
            or (peaks[:, INDEX] >= peaks[:, SEG_STOP]-1).any()
            or (np.diff(peaks[:, INDEX]) <= 0).any()
            or not np.isin(peaks[:, SIGN], [-1.,1.]).all()
            or not np.isin(peaks[:, [COMPLETE,SPLIT]], [0.,1.]).all()
            or (peaks[:, [PROM,SEARCH,LEVEL]] < 0).any()):
        raise ValueError("Invalid transient peak columns")
    idx = peaks[:, INDEX].astype(np.intp)
    lo, hi = peaks[:, SEG_START].astype(np.intp), peaks[:, SEG_STOP].astype(np.intp)
    bad_count = np.r_[0, np.cumsum(~_valid(wave))]
    if (not np.array_equal(wave.time[idx], peaks[:, TIME])
            or not np.array_equal(_signal(wave)[idx], peaks[:, VALUE])
            or (bad_count[hi]-bad_count[lo]).any()):
        raise ValueError("Peak array does not match the supplied Wave and valid segments")
    left, right = peaks[:, START], peaks[:, STOP]
    complete = np.isfinite(left) & np.isfinite(right) & (left < peaks[:, TIME]) & (right > peaks[:, TIME])
    if (np.isinf(peaks[:, START:STOP+1]).any()
            or (left[np.isfinite(left)] < wave.time[lo[np.isfinite(left)]]).any()
            or (right[np.isfinite(right)] > wave.time[hi[np.isfinite(right)]-1]).any()
            or (left > peaks[:, TIME]).any() or (right < peaks[:, TIME]).any()
            or not np.array_equal(complete, peaks[:, COMPLETE].astype(bool))):
        raise ValueError("Invalid event boundaries")


def transient_frequency(wave: Wave, peaks: np.ndarray, excluded: np.ndarray,
                        direction: str = "positive", full_recording: bool = True,
                        start_s: float = 0., end_s: float = 1.) -> tuple[float, int, float]:
    """Count events per minute of actually analyzed samples."""
    _validate_table(wave, peaks)
    if excluded.dtype != np.dtype(bool) or excluded.shape != (wave.signal.size, 2):
        raise ValueError("Connect the detector's two-column exclusion mask")
    if excluded[peaks[:,INDEX].astype(np.intp), (peaks[:,SIGN]<0).astype(np.intp)].any():
        raise ValueError("Exclusion mask does not match the detected peaks")
    columns = [col for col, _ in _directions(direction)]
    signs = [sign for _, sign in _directions(direction)]
    valid = (~excluded[:, columns]).all(axis=1) & _valid(wave)
    if not full_recording:
        if (not math.isfinite(start_s) or not math.isfinite(end_s)
                or not wave.time[0] <= start_s < end_s <= wave.time[-1]):
            raise ValueError("Frequency window must be ordered within the recording")
        valid &= (wave.time >= start_s) & (wave.time <= end_s)
    seconds = float(valid.sum()/wave.sampling_rate)
    if seconds <= 0:
        raise ValueError("No valid analyzed time for the selected direction and window")
    count = int((np.isin(peaks[:, SIGN], signs) & valid[peaks[:, INDEX].astype(np.intp)]).sum())
    return 60.*count/seconds, count, seconds


def transient_intervals(wave: Wave, peaks: np.ndarray, separate_directions: bool = True) -> np.ndarray:
    """Previous event interval, aligned to each peak; gaps remain unavailable."""
    _validate_table(wave, peaks)
    result = np.full(len(peaks), np.nan)
    previous = {}
    for i, row in enumerate(peaks):
        key = row[SIGN] if separate_directions else 0.
        if key in previous:
            old = peaks[previous[key]]
            if (max(old[SEG_START], row[SEG_START]) <= old[INDEX]
                    and row[INDEX] < min(old[SEG_STOP], row[SEG_STOP])):
                result[i] = row[TIME]-old[TIME]
        previous[key] = i
    return result


def _event_trace(wave, raw, row):
    lo, hi = map(int, np.searchsorted(wave.time, [row[START], row[STOP]], side="right"))
    # Include exact geometric endpoints once, with linear interpolation.
    interior = wave.time[lo:hi]
    interior = interior[interior < row[STOP]]
    time = np.r_[row[START], interior, row[STOP]]
    values = row[SIGN]*(np.interp(time, wave.time[int(row[SEG_START]):int(row[SEG_STOP])],
                                 raw[int(row[SEG_START]):int(row[SEG_STOP])])-row[BASE])
    return time, values, int(np.searchsorted(time, row[TIME]))


def _decay_fit(time, values, minimum_samples, fit_offset):
    from scipy.optimize import curve_fit, OptimizeWarning
    if len(time) < minimum_samples or values[0] <= values[-1] or values[0] <= 0:
        return np.nan, np.nan
    span = float(time[-1]-time[0])
    scale = float(np.max(np.abs(values)))
    x, y = (time-time[0])/span, values/scale
    def model(t, amplitude, tau, offset=0.):
        return amplitude*np.exp(-t/tau)+offset
    p0 = [max(float(y[0]-y[-1]), .01), .3]
    bounds = ([0., np.finfo(float).eps], [np.inf, np.inf])
    if fit_offset:
        p0.append(float(y[-1]))
        bounds = (bounds[0]+[-np.inf], bounds[1]+[np.inf])
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", OptimizeWarning)
            p, covariance = curve_fit(model, x, y, p0=p0, bounds=bounds,
                                      method="trf", x_scale="jac", max_nfev=2000)
        if not np.isfinite(covariance).all() or p[0] <= np.sqrt(np.finfo(float).eps):
            return np.nan, np.nan
        tau = float(p[1]*span)
        rmse = float(np.sqrt(np.mean((model(x,*p)-y)**2))*scale)
        return (tau, rmse) if math.isfinite(tau) and math.isfinite(rmse) else (np.nan,np.nan)
    except (ValueError, RuntimeError, FloatingPointError, OptimizeWarning):
        return np.nan, np.nan


def transient_morphology(wave: Wave, peaks: np.ndarray, low_fraction: float = .1,
                         high_fraction: float = .9, fit_offset: bool = False,
                         minimum_decay_samples: int = 6
                         ) -> tuple[np.ndarray,np.ndarray,np.ndarray,np.ndarray,np.ndarray,
                                    np.ndarray,np.ndarray,np.ndarray,np.ndarray,DisplayData]:
    """Per-event signed amplitude, prominence, widths, kinetics and signed area."""
    from scipy.integrate import trapezoid
    from scipy.signal import peak_prominences
    _validate_table(wave, peaks)
    if not math.isfinite(low_fraction) or not math.isfinite(high_fraction) or not 0 < low_fraction < high_fraction < 1:
        raise ValueError("Crossing fractions must satisfy 0 < low < high < 1")
    if type(minimum_decay_samples) is not int or minimum_decay_samples < 6:
        raise ValueError("Decay fitting needs at least six acquired samples")
    raw = _signal(wave)
    values = np.full((len(peaks), 9), np.nan)
    values[:, 0] = peaks[:, VALUE]-peaks[:, BASE]
    # Recompute SciPy prominence with the same effective search and segment.
    groups = {}
    for i, row in enumerate(peaks):
        key = tuple(map(int,row[[SIGN,SEG_START,SEG_STOP,SEARCH]]))
        groups.setdefault(key, []).append(i)
    for (sign, lo, hi, search), indices in groups.items():
        local = peaks[indices, INDEX].astype(np.intp)-lo
        values[indices,1] = peak_prominences(sign*raw[lo:hi],local,wlen=search or None)[0]
    for i, row in enumerate(peaks):
        if not row[COMPLETE]:
            continue
        time, y, peak = _event_trace(wave, raw, row)
        height = row[SIGN]*(row[VALUE]-row[BASE])
        if height <= 0:
            continue
        def crossings(fraction):
            level = height*fraction
            return (_nearest_crossing(time,y,peak,0,level,True),
                    _nearest_crossing(time,y,peak,len(y)-1,level,False))
        half_left, half_right = crossings(.5)
        low_left, low_right = crossings(low_fraction)
        high_left, high_right = crossings(high_fraction)
        values[i,2:5] = half_right-half_left, high_left-low_left, low_right-high_right
        p = int(row[INDEX])
        end = int(np.searchsorted(wave.time,row[STOP],side="right"))
        acquired = row[SIGN]*(raw[p:end]-row[BASE])
        values[i,5:7] = _decay_fit(wave.time[p:end],acquired,minimum_decay_samples,fit_offset)
        values[i,7] = row[SIGN]*float(trapezoid(y,time))
        values[i,8] = row[STOP]-row[START]
    labels = ("peak_time_s","direction","amplitude","prominence","fwhm_s","rise_s","decay_s",
              "tau_s","decay_rmse","auc","duration_s")
    table = _preview("Transient morphology", labels, np.column_stack((peaks[:,TIME],peaks[:,SIGN],values)))
    return (*[values[:,i].copy() for i in range(values.shape[1])], table)


def register_transient_nodes(functions: FunctionLibrary):
    category = "Photometry/Transients"
    for function, title, outputs in (
        (detect_mad,"Detect transients (two-stage MAD)",("peaks","events","excluded","threshold_first","threshold_second","table")),
        (detect_prominence,"Detect transients (prominence)",("peaks","events","excluded","table")),
        (detect_sd,"Detect transients (SD threshold)",("peaks","events","excluded","threshold","table")),
        (transient_frequency,"Transient frequency",("per_min","count","valid_seconds")),
        (transient_intervals,"Transient intervals",None),
        (transient_morphology,"Transient morphology",("amplitude","prominence","fwhm_s","rise_s","decay_s",
                                         "tau_s","decay_rmse","auc","duration_s","table")),
    ):
        functions.node(id="scientificflow.photometry."+function.__name__,name=title,
                       category=category,outputs=outputs)(function)
