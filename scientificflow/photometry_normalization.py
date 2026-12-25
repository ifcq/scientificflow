"""Centered local baselines and trial-relative normalization."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from scientificflow.peth import PeriEventTrials
from scientificflow.photometry_processing import _float_signal
from scientificflow.wave import Wave

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


def _window_size(wave: Wave, window_s: float, minimum: int) -> int:
    samples = window_s * wave.sampling_rate
    if not math.isfinite(samples) or samples <= 0:
        raise ValueError("Rolling window must be positive and finite seconds")
    # Nearest odd integer; an exactly even sample count rounds upward.
    width = 2 * math.floor(samples / 2) + 1
    if width < minimum or width > wave.signal.size:
        raise ValueError(f"Rolling window must contain {minimum} or more samples and fit the recording")
    return width


def _rolling_wave(wave, interior, width, name, unit=None, valid=None):
    """Return a full-clock Wave, masking positions without a complete window."""
    half = width // 2
    end = half + interior.size
    values = np.full(wave.signal.size, np.nan)
    values[half:end] = interior
    mask = np.zeros(wave.signal.size, dtype=bool)
    mask[half:end] = True if valid is None else valid
    return Wave(values, wave.time, wave.sampling_rate, name=name,
                unit=wave.unit if unit is None else unit, subject_id=wave.subject_id,
                channel=wave.channel, valid_mask=mask)


def _window_blocks(values, width):
    """Limit temporary arrays to about one million float64 samples per block."""
    windows = np.lib.stride_tricks.sliding_window_view(values, width)
    block_size = max(1, 1_048_576 // width)
    for start in range(0, len(windows), block_size):
        stop = min(start + block_size, len(windows))
        yield slice(start, stop), windows[start:stop]


def rolling_zscore(wave: Wave, window_s: float = 30.) -> tuple[Wave, Wave, Wave]:
    """Population Z-score at the center of each complete centered window."""
    values = _float_signal(wave)
    width = _window_size(wave, window_s, 3)
    count = values.size - width + 1
    center = np.empty(count)
    spread = np.empty(count)
    score = np.full(count, np.nan)
    for where, windows in _window_blocks(values, width):
        # Subtract a local anchor before computing the moments. This avoids
        # catastrophic cancellation at high signal offsets and exact flatlines.
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            shifted = windows - windows[:, :1]
            mean = shifted.mean(axis=1)
            std = shifted.std(axis=1, ddof=0)
            center[where] = windows[:, 0] + mean
            spread[where] = std
            np.divide(shifted[:, width//2]-mean, std, out=score[where], where=std > 0)
    return (_rolling_wave(wave, score, width, "Rolling Z-score", unit="z-score", valid=spread > 0),
            _rolling_wave(wave, center, width, "Rolling mean"),
            _rolling_wave(wave, spread, width, "Rolling population SD"))


def _centered_rank(values, width, rank):
    """Select a centered order statistic from each complete window."""
    if width == 1:
        return values.copy()
    from scipy.ndimage import rank_filter
    half = width // 2
    return rank_filter(values, rank=rank, size=width, mode="reflect")[half:values.size-half]


def rolling_mad_zscore(wave: Wave, window_s: float = 30.) -> tuple[Wave, Wave, Wave]:
    """GuPPy-style modified Z-score, calculated within centered windows."""
    values = _float_signal(wave)
    width = _window_size(wave, window_s, 3)
    center = _centered_rank(values, width, width//2)
    mad = np.empty_like(center)
    score = np.full_like(center, np.nan)
    for where, windows in _window_blocks(values, width):
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            deviation = np.abs(windows - center[where, None])
            spread = np.median(deviation, axis=1, overwrite_input=True)
            mad[where] = spread
            np.divide(.6745*(windows[:, width//2] - center[where]), spread,
                      out=score[where], where=spread > 0)
    return (_rolling_wave(wave, score, width, "Rolling MAD Z-score", unit="z-score", valid=mad > 0),
            _rolling_wave(wave, center, width, "Rolling median"),
            _rolling_wave(wave, mad, width, "Rolling MAD"))


def percentile_baseline(wave: Wave, window_s: float = 60., percentile: float = 10.) -> Wave:
    """Centered linear-interpolated sample quantile, NumPy's default convention."""
    if not math.isfinite(percentile) or not 0 <= percentile <= 100:
        raise ValueError("Percentile must be between zero and 100")
    values = _float_signal(wave)
    width = _window_size(wave, window_s, 1)
    position = (width - 1)*percentile/100.
    low = math.floor(position)
    fraction = position-low
    lower = _centered_rank(values, width, low)
    if fraction:
        upper = _centered_rank(values, width, low+1)
        baseline = (1.-fraction)*lower + fraction*upper
    else:
        baseline = lower
    return _rolling_wave(wave, baseline, width, name="Rolling percentile baseline")


def median_baseline(wave: Wave, window_s: float = 30.) -> Wave:
    """Median of the samples in each complete centered window."""
    values = _float_signal(wave)
    width = _window_size(wave, window_s, 1)
    baseline = _centered_rank(values, width, width//2)
    return _rolling_wave(wave, baseline, width, name="Rolling median baseline")


def trial_zscore(trials: PeriEventTrials, start_s: float = -2., end_s: float = -.1
                 ) -> tuple[PeriEventTrials, np.ndarray, np.ndarray, np.ndarray]:
    """Normalize each complete trial by its own baseline mean and population SD."""
    if trials.baseline_corrected:
        raise ValueError("Trial baseline has already been corrected")
    if (not math.isfinite(start_s) or not math.isfinite(end_s)
            or not trials.time[0] <= start_s < end_s <= trials.time[-1]):
        raise ValueError("Trial Z-score baseline must be ordered and within the trial")
    lo = int(np.searchsorted(trials.time, start_s, side="left"))
    hi = int(np.searchsorted(trials.time, end_s, side="right"))
    if hi-lo < 3:
        raise ValueError("Trial Z-score baseline requires at least three samples")
    count = trials.trials.shape[0]
    means = np.full(count, np.nan)
    spreads = np.full(count, np.nan)
    included = []
    # Complete rows only in this first release. This also avoids reinterpreting
    # boundary padding as valid observations in a normalized trial.
    for index, row in enumerate(trials.trials):
        if not np.isfinite(row).all():
            continue
        baseline = row[lo:hi]
        shifted = baseline-baseline[0]
        mean = float(baseline[0]+shifted.mean())
        std = float(shifted.std(ddof=0))
        if not math.isfinite(mean) or not math.isfinite(std) or std <= 0:
            continue
        means[index], spreads[index] = mean, std
        included.append(index)
    indices = np.asarray(included, dtype=np.int64)
    normalized = np.empty((indices.size, trials.time.size), dtype=np.float64)
    for output_row, index in enumerate(indices):
        # Center within the same local coordinate system used for the baseline.
        row = trials.trials[index]
        relative = row-row[lo]
        normalized[output_row] = (relative-relative[lo:hi].mean())/spreads[index]
    labels = trials.labels()
    labels.update(baseline_corrected=True, unit="z-score",
                  name=(trials.name + " · Trial Z-score") if trials.name else "Trial Z-score")
    result = PeriEventTrials(trials.time, normalized, trials.events[indices],
                             trials.center_times[indices], trials.sampling_rate, **labels)
    return result, means, spreads, indices


def register_normalization_nodes(functions: FunctionLibrary):
    category = "Photometry/Normalization"
    for function, title, outputs in (
        (rolling_zscore, "Rolling Z-score", ("zscore", "mean", "std")),
        (rolling_mad_zscore, "Rolling MAD Z-score", ("zscore", "median", "mad")),
        (percentile_baseline, "Rolling percentile baseline", None),
        (median_baseline, "Rolling median baseline", None),
        (trial_zscore, "Trial baseline Z-score", ("trials", "means", "stds", "indices")),
    ):
        functions.node(id="scientificflow.photometry."+function.__name__, name=title,
                       category=category, outputs=outputs)(function)
