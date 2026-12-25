"""One general, data-only, uniformly sampled single-channel Wave."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True, eq=False, init=False)
class Wave:
    signal: object
    time: object
    sampling_rate: float
    unit: str
    name: str
    subject_id: str
    channel: str
    valid_mask: object = None
    time_unit: str = "s"

    def __init__(self, signal, time, sampling_rate: float, *, unit: str = "",
                 name: str = "", subject_id: str = "", channel: str = "", valid_mask=None):
        import numpy as np
        signal = np.asarray(signal)
        time = np.asarray(time)
        if signal.dtype.kind not in "iuf" or time.dtype.kind not in "iuf":
            raise ValueError("Wave signal/time must be real numeric arrays")
        from scientificflow.array_storage import snapshot_array
        mask = None
        if valid_mask is not None:
            mask = np.asarray(valid_mask)
            if mask.dtype != np.dtype(bool) or mask.shape != signal.shape:
                raise ValueError("Wave validity mask must be boolean and match signal shape")
            if not np.isfinite(signal[mask]).all():
                raise ValueError("Valid Wave samples must be finite")
            if mask.all():
                mask = None
            else:
                # Invalid samples carry a canonical NaN; the source Wave remains unchanged.
                if signal.dtype.kind in "iu" and (np.any(signal[mask] > 2**53)
                                                    or np.any(signal[mask] < -(2**53))):
                    raise ValueError("Masked integer Wave would lose exact sample precision in float64")
                signal = signal.astype(np.result_type(signal.dtype, np.float64), copy=True)
                signal[~mask] = np.nan
                mask = snapshot_array(mask)
        s = snapshot_array(signal)
        t = snapshot_array(np.asarray(time, dtype=np.float64))
        if isinstance(sampling_rate, (bool, np.bool_)) or not isinstance(sampling_rate, (int, float, np.integer, np.floating)):
            raise ValueError("Wave sampling_rate must be numeric Hz")
        self._initialize(s, t, float(sampling_rate), unit, name, subject_id, channel, mask)

    def _initialize(self, s, t, rate, unit, name, subject_id, channel, mask=None):
        for key, value in (("signal", s), ("time", t), ("sampling_rate", rate), ("unit", unit),
                           ("name", name), ("subject_id", subject_id), ("channel", channel),
                           ("valid_mask", mask), ("time_unit", "s")):
            object.__setattr__(self, key, value)
        self.validate()
        s.setflags(write=False)
        t.setflags(write=False)
        if mask is not None:
            mask.setflags(write=False)

    def validate(self) -> None:
        import numpy as np
        s, t, rate = self.signal, self.time, self.sampling_rate
        if (type(s) is not np.ndarray or type(t) is not np.ndarray or s.ndim != 1
                or t.ndim != 1 or s.size == 0 or s.size != t.size
                or s.dtype.kind not in "iuf" or t.dtype != np.dtype("float64")):
            raise ValueError("Wave requires equal-length nonempty finite 1-D signal/time arrays")
        block = 128 * 1024
        mask = self.valid_mask
        if mask is not None and (type(mask) is not np.ndarray or mask.dtype != np.dtype(bool)
                                 or mask.shape != s.shape or mask.all()):
            raise ValueError("Wave requires a boolean validity mask with at least one invalid sample")
        for start in range(0, s.size, block):
            values = s[start:start+block]
            valid = np.isfinite(values)
            if mask is None:
                good = valid.all()
            else:
                selected = mask[start:start+block]
                good = np.array_equal(valid, selected) and np.isnan(values[~selected]).all()
            if not good or not np.isfinite(t[start:start+block]).all():
                raise ValueError("Wave requires equal-length nonempty finite 1-D signal/time arrays")
        if type(rate) is not float or not math.isfinite(rate) or rate <= 0:
            raise ValueError("Wave sampling_rate must be positive finite Hz")
        interval = 1.0 / rate
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("Wave sampling interval is not representable")
        if t.size > 1:
            ulp = max(math.ulp(float(t[0])), math.ulp(float(t[-1])))
            uniform = True
            relaxed = ulp <= interval * 0.001
            for start in range(1, t.size, block):
                stop = min(start + block, t.size)
                with np.errstate(over="ignore", invalid="ignore"):
                    steps = np.diff(t[start-1:stop])
                if not np.all(steps > 0):
                    raise ValueError("Wave time must be strictly increasing")
                uniform &= bool(np.allclose(steps, interval, rtol=1e-6, atol=0.0))
                if relaxed:
                    expected = np.arange(start, stop, dtype=np.float64) / rate
                    relaxed = (np.allclose(steps, interval, rtol=1e-6, atol=ulp)
                               and np.allclose(t[start:stop] - t[0], expected, rtol=0, atol=ulp))
            if not (uniform or relaxed):
                raise ValueError("Wave time must be strictly increasing and uniformly sampled at the declared Hz")
            if not math.isfinite(float(t[-1]) - float(t[0])):
                raise ValueError("Wave time span is not representable")
        if self.time_unit != "s" or any(type(v) is not str for v in
                                        (self.unit, self.name, self.subject_id, self.channel)):
            raise ValueError("Wave units/labels must be strings; time unit is seconds")

    def _copy(self, copier) -> Wave:
        result = object.__new__(Wave)
        result._initialize(copier(self.signal), copier(self.time), self.sampling_rate,
                           self.unit, self.name, self.subject_id, self.channel,
                           None if self.valid_mask is None else copier(self.valid_mask))
        return result

    def detached(self) -> Wave:
        from scientificflow.array_storage import snapshot_array
        return self._copy(snapshot_array)

    def _stored(self) -> Wave:
        from scientificflow.array_storage import freeze_array
        return self._copy(freeze_array)

    @classmethod
    def _from_arrays(cls, signal, time, sampling_rate, *, unit, name, subject_id, channel, valid_mask=None):
        result = object.__new__(cls)
        result._initialize(signal, time, sampling_rate, unit, name, subject_id, channel, valid_mask)
        return result

    def require_complete(self):
        if self.valid_mask is not None:
            raise ValueError("This operation requires a complete Wave; repair or select valid samples explicitly")

    @classmethod
    def uniform(cls, signal, sampling_rate: float, start: float = 0.0, **labels) -> Wave:
        import numpy as np
        if not math.isfinite(sampling_rate) or sampling_rate <= 0 or not math.isfinite(start):
            raise ValueError("sampling_rate must be positive finite Hz and start finite")
        signal = np.asarray(signal)
        if signal.ndim != 1:
            raise ValueError("Wave requires a 1-D signal")
        with np.errstate(over="ignore", invalid="ignore"):
            time = start + np.arange(signal.size, dtype=np.float64) / sampling_rate
        return cls(signal, time, sampling_rate, **labels)

    def sliced(self, start: int, stop: int = -1) -> Wave:
        """Sample indices; stop=-1 means through the end, otherwise exclusive."""
        end = self.signal.size if stop == -1 else stop
        if not 0 <= start < end <= self.signal.size:
            raise ValueError("slice must select a nonempty sample range")
        return Wave(self.signal[start:end], self.time[start:end], self.sampling_rate,
                    unit=self.unit, name=self.name, subject_id=self.subject_id, channel=self.channel,
                    valid_mask=None if self.valid_mask is None else self.valid_mask[start:end])
