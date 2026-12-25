"""Explicit quality-control nodes on the shared Wave validity contract."""
from __future__ import annotations

import math
import numpy as np
from scientificflow.object_system import Group
from scientificflow.peth import PeriEventTrials
from scientificflow.wave import Wave
from scientificflow.photometry_processing import _check_pair


def _bad(wave):
    return np.zeros(wave.signal.shape, dtype=bool) if wave.valid_mask is None else ~wave.valid_mask


def _mask(wave, mask):
    if mask.dtype != np.dtype(bool) or mask.shape != wave.signal.shape:
        raise ValueError("Mask must be boolean and match the Wave sample grid")
    return mask


def _runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return zip(edges[::2], edges[1::2])


def _intervals(wave, mask):
    return np.asarray([(wave.time[a], wave.time[b] if b < wave.time.size else
                        wave.time[-1]+1/wave.sampling_rate)
                       for a,b in _runs(mask)], dtype=float).reshape(-1, 2)


def _samples(wave, seconds):
    if not math.isfinite(seconds) or seconds < 0 or not math.isfinite(seconds*wave.sampling_rate):
        raise ValueError("Duration must be finite and nonnegative")
    return math.ceil(seconds*wave.sampling_rate)


def _manual(wave, intervals):
    if len(intervals)%2 or any(not math.isfinite(x) for x in intervals):
        raise ValueError("Intervals must contain finite start/end pairs")
    mask = np.zeros(wave.signal.shape, dtype=bool)
    for start,end in zip(intervals[::2], intervals[1::2]):
        if start >= end:
            raise ValueError("Interval start must precede its end")
        a,b = np.searchsorted(wave.time, [start,end])
        mask[a:b] = True
    return mask


def _derived(wave, signal, bad):
    return Wave(signal, wave.time, wave.sampling_rate, unit=wave.unit, name=wave.name,
                channel=wave.channel, subject_id=wave.subject_id, valid_mask=~bad)


def saturation(wave: Wave, low_rail: float = 0., high_rail: float = 0.,
               min_samples: int = 3) -> tuple[np.ndarray, float]:
    if not math.isfinite(low_rail) or not math.isfinite(high_rail) or low_rail >= high_rail:
        raise ValueError("Specify the actual instrument's lower and upper rails")
    if type(min_samples) is not int or min_samples < 1:
        raise ValueError("Minimum sample count must be positive")
    bad = np.zeros(wave.signal.shape, dtype=bool)
    for candidates in (wave.signal <= low_rail, wave.signal >= high_rail):
        for a,b in _runs(candidates):
            if b-a >= min_samples:
                bad[a:b] = True
    return bad, float(bad.mean())


def dropout(wave: Wave, window_s: float = 1., epsilon: float = 0.,
            detect_flat: bool = True) -> tuple[np.ndarray, np.ndarray]:
    if not math.isfinite(epsilon) or epsilon < 0:
        raise ValueError("Flatline tolerance must be nonnegative and finite")
    width = _samples(wave, window_s)
    if width < 2 and detect_flat:
        raise ValueError("Flatline window requires at least two samples")
    bad = _bad(wave)
    if detect_flat and width <= wave.signal.size:
        from scipy.ndimage import maximum_filter1d, minimum_filter1d
        for a,b in list(_runs(~bad)):
            if b-a < width:
                continue
            values = wave.signal[a:b].astype(float)
            # Full windows only; scipy's even-window origin centers at width//2.
            left = width//2
            right = width-left-1
            stop = len(values)-right
            ranges = maximum_filter1d(values,width)[left:stop] - minimum_filter1d(values,width)[left:stop]
            for lo,hi in _runs(ranges <= epsilon):
                bad[a+lo:a+hi+width-1] = True
    return bad, _intervals(wave,bad)


def _difference_scores(wave):
    scores = np.full(wave.signal.shape,np.nan)
    valid = ~_bad(wave)
    eligible = valid[1:] & valid[:-1]
    differences = np.diff(wave.signal.astype(float))
    data = differences[eligible]
    if not data.size:
        raise ValueError("No adjacent valid samples")
    center = np.median(data)
    scale = 1.4826*np.median(np.abs(data-center))
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Zero or invalid difference MAD; motion score is indeterminate")
    scores[1:][eligible] = np.abs(data-center)/scale
    return scores


def _expand(mask, radius):
    if radius == 0:
        return mask.copy()
    result = np.zeros_like(mask)
    for a,b in _runs(mask):
        result[max(0,a-radius):min(len(mask),b+radius)] = True
    return result


def motion_candidates(wave: Wave, reference: Wave, threshold: float = 6.,
                      coincidence_s: float = .1, padding_s: float = .2) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    _check_pair(wave,reference)
    if not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("Threshold must be finite and positive")
    # At most delta seconds: floor rather than rounding up coincidence tolerance.
    _samples(wave,coincidence_s)
    radius = math.floor(coincidence_s*wave.sampling_rate)
    a,b = _difference_scores(wave),_difference_scores(reference)
    x,y = a>threshold,b>threshold
    matches = np.zeros_like(x)
    for lo,hi in _runs(np.isfinite(a) & np.isfinite(b)):
        xx,yy = x[lo:hi],y[lo:hi]
        matches[lo:hi] = (xx & _expand(yy,radius)) | (yy & _expand(xx,radius))
    return _expand(matches,_samples(wave,padding_s)),a,b


def combine_masks(wave: Wave, masks: Group[np.ndarray], intervals: list[float] = [],
                  padding_s: float = 0.) -> tuple[np.ndarray,float,Wave]:
    bad = _manual(wave,intervals)
    for mask in masks.members:
        bad |= _mask(wave,mask)
    bad = _bad(wave) | _expand(bad,_samples(wave,padding_s))
    return bad, float((~bad).sum()/wave.sampling_rate), _derived(wave,wave.signal,bad)


def repair_short_gaps(wave: Wave, mask: np.ndarray, allowed_intervals: list[float] = [],
                      max_gap_s: float = .1) -> tuple[Wave,np.ndarray,np.ndarray]:
    _samples(wave,max_gap_s)
    limit = math.floor(max_gap_s*wave.sampling_rate)
    remaining = _bad(wave) | _mask(wave,mask)
    allowed = _manual(wave,allowed_intervals)
    repaired = np.zeros_like(remaining)
    values = wave.signal.astype(float,copy=True)
    for a,b in list(_runs(remaining)):
        if a == 0 or b == len(values) or b-a > limit or not allowed[a:b].all():
            continue
        values[a:b] = np.interp(wave.time[a:b],wave.time[[a-1,b]],values[[a-1,b]])
        repaired[a:b] = True
    remaining &= ~repaired
    return _derived(wave,values,remaining),repaired,remaining


def _window(wave,start,end):
    if not math.isfinite(start) or not math.isfinite(end) or not wave.time[0] <= start < end <= wave.time[-1]:
        raise ValueError("Window must be ordered and within the recording")
    a,b = np.searchsorted(wave.time,[start,end],side="left")
    b = np.searchsorted(wave.time,end,side="right")
    return slice(a,b)


def signal_noise(wave: Wave, signal_start_s: float = 0., signal_end_s: float = 1.,
                 noise_start_s: float = 0., noise_end_s: float = 1.) -> tuple[float,float]:
    signal = wave.signal[_window(wave,signal_start_s,signal_end_s)]
    noise = wave.signal[_window(wave,noise_start_s,noise_end_s)]
    if min(signal.size,noise.size)<3 or not np.isfinite(signal).all() or not np.isfinite(noise).all():
        raise ValueError("Signal and noise windows need at least three finite samples")
    std = float(np.std(noise))
    if std <= 0:
        raise ValueError("Noise standard deviation must be positive")
    ratio = abs(float(np.mean(signal)-np.mean(noise)))/std
    return ratio, 20*math.log10(ratio) if ratio else float("nan")


def _paired(wave, baseline, full, start, end):
    _check_pair(wave,baseline)
    section = slice(None) if full else _window(wave,start,end)
    x,y = wave.signal[section].astype(float),baseline.signal[section].astype(float)
    valid = np.isfinite(x)&np.isfinite(y)
    if valid.sum()<2:
        raise ValueError("At least two paired valid samples required")
    return x,y,valid


def reference_r2(wave: Wave, baseline: Wave, full_recording: bool = True,
                 start_s: float = 0., end_s: float = 1.) -> tuple[float,int]:
    x,y,valid = _paired(wave,baseline,full_recording,start_s,end_s)
    x,y=x[valid],y[valid]
    total=np.sum((x-x.mean())**2)
    if total<=0:
        raise ValueError("R² undefined for constant observations")
    return float(1-np.sum((x-y)**2)/total),int(x.size)


def residual_diagnostics(wave: Wave, baseline: Wave, full_recording: bool = True,
                         start_s: float = 0., end_s: float = 1., lag: int = 1) -> tuple[Wave,float,float,float]:
    x,y,valid = _paired(wave,baseline,full_recording,start_s,end_s)
    if type(lag) is not int or lag<1 or lag>=x.size:
        raise ValueError("Lag must be positive and less than window length")
    e=x-y
    left,right=e[:-lag],e[lag:]
    # Pairs must lie within the same uninterrupted valid segment.
    pairs=np.zeros(left.shape,dtype=bool)
    for a,b in _runs(valid):
        if b-a>lag:
            pairs[a:b-lag]=True
    a,b=left[pairs],right[pairs]
    correlation=float(np.corrcoef(a,b)[0,1]) if a.size>=2 and np.ptp(a)>0 and np.ptp(b)>0 else float("nan")
    residual=_derived(wave,wave.signal.astype(float)-baseline.signal.astype(float),_bad(wave)|_bad(baseline))
    return residual,float(e[valid].mean()),float(np.sqrt(np.mean(e[valid]**2))),correlation


def bleaching_rate(baseline: Wave, start_s: float = 0., end_s: float = 1.,
                   tau_s: list[float] = []) -> tuple[float,np.ndarray]:
    _window(baseline,start_s,end_s)
    a=int(np.searchsorted(baseline.time,start_s,side="right"))-1
    b=int(np.searchsorted(baseline.time,end_s,side="left"))+1
    if not np.isfinite(baseline.signal[a:b]).all():
        raise ValueError("Bleaching interval requires valid samples")
    first,last=np.interp([start_s,end_s],baseline.time,baseline.signal)
    if first<=0:
        raise ValueError("Initial baseline must be positive")
    if any(not math.isfinite(tau) or tau<=0 for tau in tau_s):
        raise ValueError("Decay time constants must be finite and positive")
    return float(100*(first-last)/(first*((end_s-start_s)/60))),1/np.asarray(tau_s,dtype=float)


def reject_trials(trials: PeriEventTrials, mask: np.ndarray, max_bad_fraction: float = .1,
                  full_window: bool = True, start_s: float = -1., end_s: float = 1.) -> tuple[PeriEventTrials,np.ndarray,list[str]]:
    if mask.dtype != np.dtype(bool) or mask.shape != trials.trials.shape:
        raise ValueError("Trial mask must match the trial matrix")
    if not math.isfinite(max_bad_fraction) or not 0<=max_bad_fraction<=1:
        raise ValueError("Bad fraction must be between zero and one")
    if not full_window and (not math.isfinite(start_s) or not math.isfinite(end_s)
                            or not trials.time[0]<=start_s<end_s<=trials.time[-1]):
        raise ValueError("Trial QC window must be within the time axis")
    section=slice(None) if full_window else slice(np.searchsorted(trials.time,start_s),np.searchsorted(trials.time,end_s,side="right"))
    bad=mask|~np.isfinite(trials.trials)
    if bad[:,section].shape[1]==0:
        raise ValueError("Trial QC window contains no samples")
    center=np.searchsorted(trials.time,0.)
    reasons=["center invalid" if row[center] else "bad fraction" if row[section].mean()>max_bad_fraction else "retained" for row in bad]
    indices=np.flatnonzero(np.asarray(reasons,dtype=str)=="retained")
    values=trials.trials[indices].copy()
    values[bad[indices]]=np.nan
    return PeriEventTrials(trials.time,values,trials.events[indices],trials.center_times[indices],
                           trials.sampling_rate,**trials.labels()),indices,reasons


def register_quality_nodes(functions):
    category="Photometry/Quality"
    for function,name,outputs in (
        (saturation,"Detect saturation",("mask","fraction")),
        (dropout,"Detect dropout",("mask","intervals")),
        (motion_candidates,"Detect motion candidates",("mask","signal_score","reference_score")),
        (combine_masks,"Combine QC masks",("mask","valid_seconds","wave")),
        (repair_short_gaps,"Repair short gaps",("wave","repaired","remaining")),
        (signal_noise,"Signal to noise ratio",("ratio","db")),
        (reference_r2,"Reference fit R squared",("r2","n")),
        (residual_diagnostics,"Residual diagnostics",("residual","bias","rmse","correlation")),
        (bleaching_rate,"Bleaching rate",("percent_per_minute","decay_rates_hz")),
        (reject_trials,"Reject low-quality trials",("trials","indices","reasons")),
    ):
        functions.node(id="scientificflow.photometry."+function.__name__,name=name,
                       category=category,outputs=outputs)(function)
