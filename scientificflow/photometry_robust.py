"""Robust reference fitting and double-exponential fluorescence baselines."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from scientificflow.photometry_processing import _check_pair, _float_signal, _wave_like
from scientificflow.wave import Wave

if TYPE_CHECKING:
    from scientificflow.function_library import FunctionLibrary


def _window(wave: Wave, full_recording: bool, start_s: float, end_s: float) -> slice:
    if full_recording:
        return slice(0, wave.signal.size)
    if (not math.isfinite(start_s) or not math.isfinite(end_s)
            or not wave.time[0] <= start_s < end_s <= wave.time[-1]):
        raise ValueError("Fit window must be ordered and within the recording")
    return slice(int(np.searchsorted(wave.time, start_s, side="left")),
                 int(np.searchsorted(wave.time, end_s, side="right")))


def _robust_weights(residual, tuning, method):
    """MAD about the residual median, with explicit exact-fit handling."""
    if np.max(np.abs(residual)) <= 64 * np.finfo(float).eps:
        return np.ones_like(residual)
    center = np.median(residual)
    scale = 1.4826 * np.median(np.abs(residual - center))
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Robust residual MAD is zero or nonfinite; fit is indeterminate")
    with np.errstate(over="ignore", divide="ignore"):
        distance = np.abs(residual) / scale / tuning
    if method == "tukey":
        weights = np.zeros_like(residual)
        inside = distance < 1.
        weights[inside] = (1. - distance[inside]**2)**2
    else:
        weights = np.ones_like(residual)
        outside = distance > 1.
        weights[outside] = 1. / distance[outside]
    return weights


def _weighted_line(x, y, weights):
    """Return intercept and slope in centered, dimensionless coordinates."""
    mass = float(weights.sum())
    if not math.isfinite(mass) or np.count_nonzero(weights) < 2 or mass <= 0:
        raise ValueError("Robust fit has insufficient positive weights")
    mx = float(np.dot(weights, x) / mass)
    my = float(np.dot(weights, y) / mass)
    dx, dy = x - mx, y - my
    variance = float(np.dot(weights, dx*dx))
    if not math.isfinite(variance) or variance <= mass * np.finfo(float).eps**2:
        raise ValueError("Weighted reference is rank deficient")
    slope = float(np.dot(weights, dx*dy) / variance)
    intercept = my - slope*mx
    if not math.isfinite(slope) or not math.isfinite(intercept):
        raise ValueError("Robust fit coefficients are nonfinite")
    return np.array([intercept, slope])


def _fit_robust(signal, reference, tuning, tolerance, max_iterations, full_recording,
                start_s, end_s, method):
    _check_pair(signal, reference)
    x_all, y_all = _float_signal(reference), _float_signal(signal)
    if not math.isfinite(tuning) or tuning <= 0:
        raise ValueError("Robust tuning constant must be finite and positive")
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("Convergence tolerance must be finite and positive")
    if type(max_iterations) is not int or max_iterations < 1:
        raise ValueError("Maximum iterations must be a positive integer")
    section = _window(signal, full_recording, start_s, end_s)
    x_raw, y_raw = x_all[section], y_all[section]
    if x_raw.size < 3:
        raise ValueError("Robust fit requires at least three samples")
    # Scale both axes to avoid dependence on the recording's fluorescence units
    # or a large common offset. Convert fitted coefficients back before returning.
    x_origin, y_origin = float(x_raw.mean()), float(y_raw.mean())
    x_scale = float(np.max(np.abs(x_raw - x_origin)))
    y_scale = float(np.max(np.abs(y_raw - y_origin)))
    if not math.isfinite(x_scale) or x_scale <= 0 or not math.isfinite(y_scale):
        raise ValueError("Robust fitting requires a varying finite reference")
    y_scale = y_scale or 1.
    x, y = (x_raw-x_origin)/x_scale, (y_raw-y_origin)/y_scale
    beta = _weighted_line(x, y, np.ones_like(x))
    for _ in range(max_iterations):
        residual = y - (beta[0] + beta[1]*x)
        weights = _robust_weights(residual, tuning, method)
        updated = _weighted_line(x, y, weights)
        converged = np.linalg.norm(updated-beta) <= tolerance*(1.+np.linalg.norm(beta))
        beta = updated
        if converged:
            break
    else:
        raise ValueError(f"Robust {method} fit did not converge in {max_iterations} iterations")
    # Report the weights associated with the final residuals, with zero outside
    # the selected fit window. Do not turn them into an artifact mask.
    weights_full = np.zeros_like(x_all)
    weights_full[section] = _robust_weights(y-(beta[0]+beta[1]*x), tuning, method)
    slope = float(beta[1]*y_scale/x_scale)
    intercept = float(y_origin + beta[0]*y_scale - slope*x_origin)
    if not math.isfinite(intercept) or not math.isfinite(slope):
        raise ValueError("Robust fit coefficients are nonfinite in original units")
    fitted = y_origin + y_scale*(beta[0]+beta[1]*((x_all-x_origin)/x_scale))
    return _wave_like(signal, fitted, name="Fitted reference"), slope, intercept, weights_full, True


def fit_reference_tukey(signal: Wave, reference: Wave, tuning: float = 4.685,
                        tolerance: float = 1e-8, max_iterations: int = 100,
                        full_recording: bool = True, start_s: float = 0., end_s: float = 1.
                        ) -> tuple[Wave, float, float, np.ndarray, bool]:
    """Fit an intercept and slope by Tukey bisquare IRLS."""
    return _fit_robust(signal, reference, tuning, tolerance, max_iterations,
                       full_recording, start_s, end_s, "tukey")


def fit_reference_huber(signal: Wave, reference: Wave, tuning: float = 1.345,
                        tolerance: float = 1e-8, max_iterations: int = 100,
                        full_recording: bool = True, start_s: float = 0., end_s: float = 1.
                        ) -> tuple[Wave, float, float, np.ndarray, bool]:
    """Fit an intercept and slope by Huber IRLS."""
    return _fit_robust(signal, reference, tuning, tolerance, max_iterations,
                       full_recording, start_s, end_s, "huber")


def fit_double_bleaching(wave: Wave, tau_fast_guess_s: float = 0.,
                         tau_slow_guess_s: float = 0., max_evaluations: int = 5000
                         ) -> tuple[Wave, float, float, float, float, float, Wave]:
    """Fit C + A_fast exp(-t/tau_fast) + A_slow exp(-t/tau_slow)."""
    from scipy.optimize import least_squares
    values = _float_signal(wave)
    if values.size < 6 or np.ptp(values) <= 0 or np.max(values) <= 0:
        raise ValueError("Double exponential requires at least six varying samples and positive fluorescence")
    if (not math.isfinite(tau_fast_guess_s) or not math.isfinite(tau_slow_guess_s)
            or min(tau_fast_guess_s, tau_slow_guess_s) < 0):
        raise ValueError("Initial time constants must be positive seconds or zero for automatic")
    if type(max_evaluations) is not int or max_evaluations < 1:
        raise ValueError("Maximum evaluations must be a positive integer")
    span = float(wave.time[-1]-wave.time[0])
    t = (wave.time-wave.time[0])/span
    scale = float(np.max(np.abs(values)))
    y = values/scale
    fast = tau_fast_guess_s/span if tau_fast_guess_s else .05
    slow = tau_slow_guess_s/span if tau_slow_guess_s else .5
    if not 0 < fast < slow < math.inf:
        raise ValueError("Initial time constants must satisfy 0 < fast < slow")
    tail = max(1, y.size//20)
    offset = max(0., float(y[-tail:].mean()))
    amplitude = max(float(y[:tail].mean())-offset, float(np.ptp(y))*.1)
    initial = (offset, amplitude/2, amplitude/2, fast, slow-fast)

    def model(parameters):
        c, a, b, fast_tau, gap = parameters
        slow_tau = fast_tau+gap
        with np.errstate(over="ignore", under="ignore"):
            return c+a*np.exp(-t/fast_tau)+b*np.exp(-t/slow_tau)

    # Positive gap imposes ordered time constants without sorting the
    # coefficients after optimization or allowing the labels to exchange.
    limit = np.finfo(float).eps
    if min(fast, slow-fast) <= limit:
        raise ValueError("Initial time constants are not representable on this recording")
    try:
        fit = least_squares(lambda p: model(p)-y, initial,
                            bounds=([0., 0., 0., limit, limit], [np.inf]*5),
                            method="trf", x_scale="jac", max_nfev=max_evaluations,
                            ftol=1e-12, xtol=1e-12, gtol=1e-12)
    except (ValueError, FloatingPointError, RuntimeError) as exc:
        raise ValueError(f"Double exponential fit failed: {exc}") from exc
    if not fit.success:
        raise ValueError(f"Double exponential fit failed to converge: {fit.message}")
    c, a, b, fast, gap = map(float, fit.x)
    slow = fast+gap
    # A practically absent component or nearly singular derivative matrix
    # does not support interpreting two independent decay constants.
    singular = np.linalg.svd(fit.jac, compute_uv=False)
    if (min(a, b) <= max(a, b)*1e-4 or gap <= slow*1e-3
            or singular[-1] <= singular[0]*1e-8):
        raise ValueError("Double exponential decay parameters are not identifiable")
    parameters = (c*scale, a*scale, b*scale, fast*span, slow*span)
    if not all(math.isfinite(v) for v in parameters):
        raise ValueError("Double exponential parameters are nonfinite")
    baseline = model(fit.x)*scale
    return (_wave_like(wave, baseline, name="Double exponential baseline"), *parameters,
            _wave_like(wave, values-baseline, name="Bleaching residual"))


def delta_f(signal: Wave, baseline: Wave) -> Wave:
    """Pointwise fluorescence difference; propagate invalid samples only locally."""
    _check_pair(signal, baseline)
    with np.errstate(over="raise", invalid="ignore"):
        values = np.asarray(signal.signal, dtype=float) - np.asarray(baseline.signal, dtype=float)
    if signal.valid_mask is None and baseline.valid_mask is None:
        return _wave_like(signal, values, name="Delta F")
    valid = np.ones(values.shape, dtype=bool)
    if signal.valid_mask is not None:
        valid &= signal.valid_mask
    if baseline.valid_mask is not None:
        valid &= baseline.valid_mask
    return Wave(values, signal.time, signal.sampling_rate, unit=signal.unit, name="Delta F",
                subject_id=signal.subject_id, channel=signal.channel, valid_mask=valid)


def register_robust_nodes(functions: FunctionLibrary):
    category = "Photometry/Robust fitting"
    for function, title, outputs in (
        (fit_reference_tukey, "Fit reference (Tukey IRLS)", ("fitted", "slope", "intercept", "weights", "converged")),
        (fit_reference_huber, "Fit reference (Huber IRLS)", ("fitted", "slope", "intercept", "weights", "converged")),
        (fit_double_bleaching, "Fit bleaching (double exponential)",
         ("baseline", "offset", "amplitude_fast", "amplitude_slow", "tau_fast_s", "tau_slow_s", "residual")),
        (delta_f, "Delta F", None),
    ):
        functions.node(id="scientificflow.photometry."+function.__name__, name=title,
                       category=category, outputs=outputs)(function)
