"""Photometry preprocessing on the shared uniformly sampled Wave type.

GuPPy v1.3.0 and Sherathiya et al. (2021) provide the method references.
The numerical implementations use NumPy/SciPy and publish data-only Waves.
"""
from __future__ import annotations

import math
import warnings
from typing import TYPE_CHECKING

from scientificflow.wave import Wave

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


def _wave_like(wave, values, *, name=None, unit=None, time=None, rate=None):
    return Wave(values, wave.time if time is None else time,
                wave.sampling_rate if rate is None else rate,
                name=wave.name if name is None else name,
                unit=wave.unit if unit is None else unit,
                subject_id=wave.subject_id, channel=wave.channel)


def _float_signal(wave):
    import numpy as np
    wave.require_complete()
    with np.errstate(over="raise", invalid="raise"):
        return np.asarray(wave.signal, dtype=np.float64)


def _check_pair(signal, reference):
    """Require a common recorded time grid and compatible data labels."""
    import numpy as np
    signal.validate()
    reference.validate()
    if signal.signal.size != reference.signal.size or not math.isclose(
            signal.sampling_rate, reference.sampling_rate, rel_tol=1e-6):
        raise ValueError("Signal and reference must have equal sample counts and sampling rates")
    if signal.unit != reference.unit:
        raise ValueError("Signal and reference units must match (both may be unspecified)")
    if signal.subject_id and reference.subject_id and signal.subject_id != reference.subject_id:
        raise ValueError("Signal and reference subject IDs do not match")
    interval = 1.0 / signal.sampling_rate
    ulp = max(math.ulp(float(t)) for t in
              (signal.time[0], signal.time[-1], reference.time[0], reference.time[-1]))
    tolerance = max(interval * 1e-6, min(ulp, interval * 0.001))
    block = 128 * 1024
    for start in range(0, signal.time.size, block):
        if not np.allclose(signal.time[start:start+block], reference.time[start:start+block],
                           rtol=0.0, atol=tolerance):
            raise ValueError("Signal and reference time axes differ; align them explicitly before fitting")


def trim_start(wave: Wave, seconds: float = 1.0) -> Wave:
    """Drop the declared warm-up duration while preserving the acquisition clock."""
    import numpy as np
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Warm-up duration must be finite and nonnegative seconds")
    start = float(wave.time[0])
    index = int(np.searchsorted(wave.time, start + seconds, side="left"))
    if index < wave.time.size and float(wave.time[index]) - start < seconds:
        index += 1
    if index >= wave.time.size:
        raise ValueError("Warm-up trim would remove every sample")
    return wave.sliced(index)


def moving_average(wave: Wave, window_samples: int = 0) -> Wave:
    """GuPPy-style zero-phase, forward/backward moving average."""
    import numpy as np
    if type(window_samples) is not int or window_samples < 0 or window_samples == 1:
        raise ValueError("Moving-average window must be 0 (disabled) or at least 2 samples")
    if window_samples == 0:
        return wave.detached()
    padlen = 3 * window_samples
    if wave.signal.size <= padlen:
        raise ValueError(f"Moving average requires more than {padlen} samples for edge padding")
    from scipy.signal import filtfilt
    values = filtfilt(np.full(window_samples, 1.0 / window_samples), [1.0],
                      _float_signal(wave), padtype="odd", padlen=padlen)
    return _wave_like(wave, values)


def lowpass(wave: Wave, cutoff_hz: float = 2.0, order: int = 4) -> Wave:
    """Zero-phase Butterworth low-pass, represented in second-order sections."""
    import numpy as np
    from scipy.signal import butter, sosfiltfilt
    wave.require_complete()
    if not math.isfinite(cutoff_hz) or not 0 < cutoff_hz < wave.sampling_rate / 2:
        raise ValueError("Low-pass cutoff must lie strictly between zero and Nyquist")
    if type(order) is not int or order < 1:
        raise ValueError("Butterworth order must be a positive integer")
    # The default padding for a low-pass Butterworth is 3*(order+1).
    padlen = 3 * (order + 1)
    if wave.signal.size <= padlen:
        raise ValueError(f"Low-pass filter requires more than {padlen} samples for edge padding")
    sos = butter(order, cutoff_hz, btype="lowpass", fs=wave.sampling_rate, output="sos")
    if not np.isfinite(sos).all():
        raise ValueError("Butterworth filter coefficients are not finite")
    values = sosfiltfilt(sos, _float_signal(wave), padtype="odd", padlen=padlen)
    return _wave_like(wave, values)


def downsample(wave: Wave, factor: int = 2) -> Wave:
    """Integer-factor polyphase FIR decimation with anti-aliasing."""
    if type(factor) is not int or factor < 1:
        raise ValueError("Downsampling factor must be a positive integer")
    if factor == 1:
        return wave.detached()
    if factor >= wave.signal.size:
        raise ValueError("Downsampling requires at least two output samples")
    from scipy.signal import resample_poly
    values = resample_poly(_float_signal(wave), 1, factor, window=("kaiser", 5.0), padtype="line")
    return _wave_like(wave, values, time=wave.time[::factor], rate=wave.sampling_rate / factor)


def fit_reference(signal: Wave, reference: Wave) -> tuple[Wave, float, float]:
    """Fit a reference to fluorescence by ordinary least squares with an intercept."""
    import numpy as np
    _check_pair(signal, reference)
    x, y = _float_signal(reference), _float_signal(signal)
    if x.size < 2:
        raise ValueError("Reference fitting requires at least two samples")
    minimum, maximum = float(np.min(x)), float(np.max(x))
    if minimum == maximum:
        raise ValueError("Reference fitting requires a varying reference")
    mean_x, mean_y = float(np.mean(x)), float(np.mean(y))
    scale = max(abs(minimum - mean_x), abs(maximum - mean_x))
    if not math.isfinite(scale) or scale == 0 or not math.isfinite(mean_y):
        raise ValueError("Reference fitting requires a varying reference and finite means")
    # Center and scale the reference; accumulate moments in bounded blocks
    # rather than constructing a full two-column least-squares matrix.
    sums_xx = sums_xy = 0.0
    block = 128 * 1024
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        for start in range(0, x.size, block):
            stop = min(start+block, x.size)
            dx = (x[start:stop] - mean_x) / scale
            dy = y[start:stop] - mean_y
            sums_xx += float(np.dot(dx, dx))
            sums_xy += float(np.dot(dx, dy))
        coefficient = sums_xy / sums_xx
        slope = coefficient / scale
        intercept = mean_y - slope * mean_x
        if not math.isfinite(slope) or not math.isfinite(intercept):
            raise ValueError("Reference fit coefficients are not finite")
        fitted = np.subtract(x, mean_x)
        fitted /= scale
        fitted *= coefficient
        fitted += mean_y
    return _wave_like(signal, fitted, name="Fitted reference"), float(slope), float(intercept)


def fit_bleaching(wave: Wave, savgol_window: int = 0,
                  savgol_order: int = 3, tau_guess_s: float = 0.0) -> tuple[Wave, float, float, float]:
    """Fit a nonnegative mono-exponential bleaching baseline on elapsed seconds."""
    import numpy as np
    from scipy.optimize import curve_fit, OptimizeWarning
    if wave.signal.size < 4:
        raise ValueError("Bleaching fit requires at least four samples")
    if type(savgol_window) is not int or type(savgol_order) is not int or savgol_order < 0:
        raise ValueError("Savitzky-Golay window and order must be nonnegative integers")
    if not math.isfinite(tau_guess_s) or tau_guess_s < 0:
        raise ValueError("Initial tau must be positive seconds, or 0 for automatic")
    values = _float_signal(wave)
    if float(np.min(values)) == float(np.max(values)):
        raise ValueError("Bleaching fit requires a varying signal")
    if savgol_window:
        if (savgol_window < 3 or savgol_window % 2 == 0 or
                savgol_window > values.size or savgol_order >= savgol_window):
            raise ValueError("Savitzky-Golay window must be odd, at most the sample count and larger than its order")
        from scipy.signal import savgol_filter
        values = savgol_filter(values, savgol_window, savgol_order, mode="interp")
    span = float(wave.time[-1]) - float(wave.time[0])
    elapsed = (wave.time - wave.time[0]) / span
    scale = float(np.max(np.abs(values)))
    if not math.isfinite(scale) or scale == 0 or float(np.max(values)) <= 0 or np.ptp(values) == 0:
        raise ValueError("Bleaching fit requires a varying signal with positive fluorescence")
    normalized = values / scale
    # The dimensionless optimization avoids dependence on clock origin or unit magnitude.
    tail = max(1, values.size // 20)
    start_mean = float(np.mean(normalized[:tail]))
    end_mean = float(np.mean(normalized[-tail:]))
    offset0 = max(end_mean, 0.0)
    amplitude0 = max(start_mean - end_mean, float(np.ptp(normalized)) * 0.1)
    tau0 = tau_guess_s / span if tau_guess_s else 1.0 / 3.0
    if not math.isfinite(tau0) or tau0 <= 0:
        raise ValueError("Initial tau is not representable on this time axis")

    def model(t, offset, amplitude, tau):
        with np.errstate(over="ignore", under="ignore"):
            return offset + amplitude * np.exp(-t / tau)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", OptimizeWarning)
            parameters, covariance = curve_fit(
                model, elapsed, normalized, p0=(offset0, amplitude0, tau0),
                bounds=((0., 0., np.finfo(np.float64).tiny), (np.inf, np.inf, np.inf)),
                method="trf", x_scale="jac", max_nfev=2000)
    except (RuntimeError, ValueError, OptimizeWarning, FloatingPointError) as exc:
        raise ValueError(f"Exponential bleaching fit failed: {exc}") from exc
    offset, amplitude, tau = map(float, parameters)
    normalized_fit = model(elapsed, offset, amplitude, tau)
    # A nearly flat fitted curve has no practically identifiable decay constant.
    if (not np.isfinite(covariance).all()
            or normalized_fit[0] - normalized_fit[-1] <= np.sqrt(np.finfo(np.float64).eps)
            or not all(math.isfinite(v) for v in (offset*scale, amplitude*scale, tau*span))):
        raise ValueError("Bleaching decay parameters are not identifiable")
    fitted = normalized_fit * scale
    return (_wave_like(wave, fitted, name="Bleaching baseline"),
            offset * scale, amplitude * scale, tau * span)


def delta_f_over_f(signal: Wave, baseline: Wave, min_baseline: float = 0.0) -> Wave:
    """Express fluorescence change relative to a positive fitted baseline in percent."""
    import numpy as np
    _check_pair(signal, baseline)
    if not math.isfinite(min_baseline) or min_baseline < 0:
        raise ValueError("Minimum baseline must be finite and nonnegative")
    with np.errstate(over="raise", invalid="raise"):
        base = np.asarray(baseline.signal, dtype=np.float64)
        raw = np.asarray(signal.signal, dtype=np.float64)
    if signal.valid_mask is None and baseline.valid_mask is None:
        valid = None
        denominator = base
    else:
        valid = np.ones(base.shape, dtype=bool)
        if signal.valid_mask is not None:
            valid &= signal.valid_mask
        if baseline.valid_mask is not None:
            valid &= baseline.valid_mask
        denominator = base[valid]
    numerical_floor = (32 * np.finfo(np.float64).eps * float(np.max(np.abs(denominator)))
                       if denominator.size else 0.)
    floor = max(min_baseline, numerical_floor)
    if denominator.size and float(np.min(denominator)) <= floor:
        raise ValueError("Baseline is nonpositive or below the fluorescence denominator threshold")
    with np.errstate(over="raise", divide="raise", invalid="raise"):
        if valid is None:
            values = np.subtract(raw, base)
            values /= base
            values *= 100.0
            return _wave_like(signal, values, name="Delta F/F", unit="%")
        values = np.full(base.shape, np.nan)
        values[valid] = 100.0 * ((raw[valid]-denominator)/denominator)
    return Wave(values, signal.time, signal.sampling_rate, unit="%", name="Delta F/F",
                subject_id=signal.subject_id, channel=signal.channel, valid_mask=valid)


def _normalize(wave, center, spread, *, factor=1.0, name="Z-score"):
    import numpy as np
    if not math.isfinite(center) or not math.isfinite(spread) or spread <= 0:
        raise ValueError("Normalization requires a finite center and positive dispersion")
    with np.errstate(over="raise", divide="raise", invalid="raise"):
        values = np.subtract(_float_signal(wave), center)
        values /= spread
        values *= factor
    return _wave_like(wave, values, name=name, unit="z-score")


def _mean_and_std(values):
    import numpy as np
    if float(np.min(values)) == float(np.max(values)):
        raise ValueError("Normalization requires variation in the selected samples")
    return float(np.mean(values)), float(np.std(values, ddof=0))


def zscore(wave: Wave) -> Wave:
    """Standard population z-score over the whole recording (ddof=0)."""
    return _normalize(wave, *_mean_and_std(_float_signal(wave)))


def baseline_zscore(wave: Wave, start_s: float = 0.0, end_s: float = 1.0) -> Wave:
    """Use only samples strictly inside the chosen baseline recording interval."""
    import numpy as np
    if (not math.isfinite(start_s) or not math.isfinite(end_s) or
            not float(wave.time[0]) <= start_s < end_s <= float(wave.time[-1])):
        raise ValueError("Z-score baseline interval must be finite, ordered and within the recording")
    lo = int(np.searchsorted(wave.time, start_s, side="right"))
    hi = int(np.searchsorted(wave.time, end_s, side="left"))
    if hi - lo < 2:
        raise ValueError("Z-score baseline interval must contain at least two samples strictly inside")
    wave.require_complete()
    values = np.asarray(wave.signal[lo:hi], dtype=np.float64)
    return _normalize(wave, *_mean_and_std(values), name="Baseline Z-score")


def modified_zscore(wave: Wave) -> Wave:
    """Median/MAD normalization using GuPPy's 0.6745 scale factor."""
    import numpy as np
    values = _float_signal(wave)
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    return _normalize(wave, median, mad, factor=0.6745, name="Modified Z-score")


def register_processing_nodes(functions: FunctionLibrary):
    category = "Photometry/Processing"
    for identifier, title, function, outputs in (
            ("trim_start", "Trim warm-up", trim_start, None),
            ("moving_average", "Moving average", moving_average, None),
            ("lowpass", "Low-pass filter", lowpass, None),
            ("downsample", "Downsample", downsample, None),
            ("fit_reference", "Fit reference (OLS)", fit_reference, ("fitted", "slope", "intercept")),
            ("fit_bleaching", "Fit bleaching", fit_bleaching, ("baseline", "offset", "amplitude", "tau_s")),
            ("delta_f_over_f", "Delta F/F (%)", delta_f_over_f, None),
            ("zscore", "Z-score", zscore, None),
            ("baseline_zscore", "Baseline Z-score", baseline_zscore, None),
            ("modified_zscore", "Modified Z-score", modified_zscore, None)):
        functions.node(id=f"scientificflow.photometry.{identifier}", name=title,
                       category=category, outputs=outputs)(function)
