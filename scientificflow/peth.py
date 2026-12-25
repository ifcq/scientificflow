"""Data-only peri-event trials and individual or group mean/SEM results."""
from __future__ import annotations

from dataclasses import dataclass
import math


def _numeric_array(value, dtype):
    import numpy as np
    from scientificflow.array_storage import snapshot_array
    array = np.asarray(value)
    kinds = "iu" if dtype == "int64" else "iuf"
    if array.dtype.kind not in kinds:
        raise ValueError(f"Expected a real numeric {dtype} array")
    return snapshot_array(np.asarray(array, dtype=dtype))


def _numeric_rate(value):
    import numpy as np
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError("Peri-event sampling rate must be numeric Hz")
    return float(value)


def _validate_time(time, rate):
    import numpy as np
    if (type(time) is not np.ndarray or time.dtype != np.dtype("float64")
            or time.ndim != 1 or not time.size):
        raise ValueError("Peri-event time must be a finite 1-D float64 grid containing zero")
    if type(rate) is not float or not math.isfinite(rate) or rate <= 0 or not math.isfinite(1.0/rate):
        raise ValueError("Peri-event sampling rate must be positive finite Hz")
    for start in range(0, time.size, 128*1024):
        stop = min(start+128*1024, time.size)
        block = time[start:stop]
        steps = np.diff(time[max(0,start-1):stop])
        if (not np.isfinite(block).all() or not np.all(steps > 0)
                or not np.allclose(steps, 1.0/rate, rtol=1e-6, atol=0)):
            raise ValueError("Peri-event time grid must be finite and match its sampling rate")
    zero = int(np.searchsorted(time, 0.0))
    if zero == time.size or time[zero] != 0.0:
        raise ValueError("Peri-event time grid must contain zero")


def _validate_labels(value):
    if (any(type(getattr(value, key)) is not str for key in
            ("unit", "name", "subject_id", "channel", "event_name"))
            or type(value.baseline_corrected) is not bool or value.time_unit != "s"):
        raise ValueError("Invalid peri-event labels or baseline semantics")


@dataclass(frozen=True, slots=True, eq=False, init=False)
class PeriEventTrials:
    """One row per accepted event, with the actual acquisition center times."""
    time: object
    trials: object
    events: object
    center_times: object
    sampling_rate: float
    unit: str
    name: str
    subject_id: str
    channel: str
    event_name: str
    baseline_corrected: bool
    time_unit: str = "s"

    def __init__(self, time, trials, events, center_times, sampling_rate, *,
                 unit="", name="", subject_id="", channel="", event_name="", baseline_corrected=False):
        arrays = tuple(_numeric_array(v, "float64") for v in (time, trials, events, center_times))
        self._initialize(*arrays, _numeric_rate(sampling_rate), unit, name, subject_id, channel,
                         event_name, baseline_corrected)

    def _initialize(self, time, trials, events, center_times, rate, unit, name, subject_id,
                    channel, event_name, baseline_corrected):
        for key, value in (("time", time), ("trials", trials), ("events", events),
                           ("center_times", center_times), ("sampling_rate", rate),
                           ("unit", unit), ("name", name), ("subject_id", subject_id),
                           ("channel", channel), ("event_name", event_name),
                           ("baseline_corrected", baseline_corrected), ("time_unit", "s")):
            object.__setattr__(self, key, value)
        self.validate()
        for array in (time, trials, events, center_times):
            array.setflags(write=False)

    def validate(self):
        import numpy as np
        _validate_time(self.time, self.sampling_rate)
        _validate_labels(self)
        matrix, events, centers = self.trials, self.events, self.center_times
        if (any(type(v) is not np.ndarray or v.dtype != np.dtype("float64") for v in (matrix, events, centers))
                or events.ndim != 1 or centers.shape != events.shape
                or matrix.shape != (events.size, self.time.size)
                or not np.isfinite(events).all() or not np.isfinite(centers).all()
                or np.any(events[1:] < events[:-1]) or np.any(centers[1:] < centers[:-1])):
            raise ValueError("Peri-event matrix must match ordered finite event and center timestamps")
        # The stored center is the nearest acquired sample, not the putative
        # event time. Permit half an interval plus the Wave grid tolerance.
        interval = 1.0 / self.sampling_rate
        tolerance = interval * 0.001
        with np.errstate(over="ignore"):
            if np.any(np.abs(centers-events) > interval/2 + tolerance):
                raise ValueError("Event-center error exceeds half a sample")
        # A trial may be NaN-padded at the recording boundaries but cannot
        # consist entirely of missing values or carry infinities.
        rows = max(1, (128*1024)//self.time.size)
        zero = int(np.searchsorted(self.time, 0.0))
        for start in range(0, events.size, rows):
            block = matrix[start:start+rows]
            if np.isinf(block).any() or not np.isfinite(block[:, zero]).all():
                raise ValueError("Each aligned trial needs a finite event-center sample and no infinities")

    @classmethod
    def _from_arrays(cls, time, trials, events, center_times, rate, **labels):
        result = object.__new__(cls)
        result._initialize(time, trials, events, center_times, rate, **labels)
        return result

    def _copy(self, copier):
        return self._from_arrays(*(copier(v) for v in (self.time, self.trials, self.events, self.center_times)),
                                 self.sampling_rate, **self.labels())

    def labels(self):
        return dict(unit=self.unit, name=self.name, subject_id=self.subject_id, channel=self.channel,
                    event_name=self.event_name, baseline_corrected=self.baseline_corrected)

    def detached(self):
        from scientificflow.array_storage import snapshot_array
        return self._copy(snapshot_array)

    def _stored(self):
        from scientificflow.array_storage import freeze_array
        return self._copy(freeze_array)


@dataclass(frozen=True, slots=True, eq=False, init=False)
class MeanSEM:
    """Peri-event mean, sample SEM, and effective n at every time."""
    time: object
    mean: object
    sem: object
    n: object
    sampling_rate: float
    trial_count: int | None
    subject_ids: tuple[str, ...] | None
    individual_data: object | None
    unit: str
    name: str
    subject_id: str
    channel: str
    event_name: str
    baseline_corrected: bool
    level: str = "individual"
    time_unit: str = "s"

    def __init__(self, time, mean, sem, n, sampling_rate, trial_count, *,
                 unit="", name="", subject_id="", channel="", event_name="", baseline_corrected=False):
        arrays = tuple(_numeric_array(v, "float64") for v in (time, mean, sem))
        self._initialize(*arrays, _numeric_array(n, "int64"), _numeric_rate(sampling_rate), trial_count,
                         unit, name, subject_id, channel, event_name, baseline_corrected)

    def _initialize(self, time, mean, sem, n, rate, trial_count, unit, name, subject_id,
                    channel, event_name, baseline_corrected, level="individual", subject_ids=None,
                    individual_data=None):
        for key, value in (("time", time), ("mean", mean), ("sem", sem), ("n", n),
                           ("sampling_rate", rate), ("trial_count", trial_count),
                           ("unit", unit), ("name", name), ("subject_id", subject_id),
                           ("channel", channel), ("event_name", event_name),
                           ("baseline_corrected", baseline_corrected), ("level", level), ("time_unit", "s"),
                           ("subject_ids", subject_ids), ("individual_data", individual_data)):
            object.__setattr__(self, key, value)
        self.validate()
        for array in (time, mean, sem, n, individual_data):
            if array is not None:
                array.setflags(write=False)

    @classmethod
    def from_group(cls, time, mean, sem, n, sampling_rate, subject_ids, individual_data, *,
                   unit="", name="", channel="", event_name="", baseline_corrected=False, subject_id=""):
        arrays = tuple(_numeric_array(v, "float64") for v in (time, mean, sem))
        return cls._from_arrays(*arrays, _numeric_array(n, "int64"), _numeric_rate(sampling_rate),
                                None, level="group", subject_ids=tuple(subject_ids),
                                individual_data=_numeric_array(individual_data, "float64"),
                                unit=unit, name=name, subject_id=subject_id, channel=channel,
                                event_name=event_name, baseline_corrected=baseline_corrected)

    @property
    def subject_count(self):
        return len(self.subject_ids) if self.level == "group" else 1

    def validate(self):
        import numpy as np
        _validate_time(self.time, self.sampling_rate)
        _validate_labels(self)
        if self.level == "individual":
            if (type(self.trial_count) is not int or not 0 <= self.trial_count <= np.iinfo(np.intp).max
                    or self.subject_ids is not None or self.individual_data is not None):
                raise ValueError("MeanSEM requires an individual trial count")
            count = self.trial_count
        elif self.level == "group":
            ids, matrix = self.subject_ids, self.individual_data
            if (self.trial_count is not None or self.subject_id or type(ids) is not tuple or not ids
                    or any(type(v) is not str for v in ids)
                    or len(set(v for v in ids if v)) != sum(bool(v) for v in ids)
                    or type(matrix) is not np.ndarray or matrix.dtype != np.dtype("float64")
                    or matrix.shape != (len(ids), self.time.size)):
                raise ValueError("Invalid group animal identities or mean curves")
            count = len(ids)
        else:
            raise ValueError("Unknown MeanSEM level")
        for array, dtype in ((self.mean, "float64"), (self.sem, "float64"), (self.n, "int64")):
            if type(array) is not np.ndarray or array.dtype != np.dtype(dtype) or array.shape != self.time.shape:
                raise ValueError("Mean, SEM and effective n must match the peri-event time grid")
        for start in range(0, self.time.size, 128*1024):
            end = start + 128*1024
            mean, sem, n = self.mean[start:end], self.sem[start:end], self.n[start:end]
            if (np.any(n < 0) or np.any(n > count)
                    or not np.all(np.where(n > 0, np.isfinite(mean), np.isnan(mean)))
                    or not np.all(np.where(n > 1, np.isfinite(sem) & (sem >= 0), np.isnan(sem)))):
                raise ValueError("Mean/SEM are inconsistent with the effective sample counts")
        if self.level == "group":
            width = max(1, (256*1024)//count)
            for start in range(0, self.time.size, width):
                stop = min(start+width, self.time.size)
                block = self.individual_data[:, start:stop]
                if np.isinf(block).any() or not np.array_equal(np.isfinite(block).sum(axis=0), self.n[start:stop]):
                    raise ValueError("Group effective n must count finite animal means")

    @classmethod
    def _from_arrays(cls, time, mean, sem, n, rate, trial_count, **labels):
        result = object.__new__(cls)
        result._initialize(time, mean, sem, n, rate, trial_count, **labels)
        return result

    def labels(self):
        return dict(unit=self.unit, name=self.name, subject_id=self.subject_id, channel=self.channel,
                    event_name=self.event_name, baseline_corrected=self.baseline_corrected)

    def _copy(self, copier):
        return self._from_arrays(*(copier(v) for v in (self.time, self.mean, self.sem, self.n)),
                                 self.sampling_rate, self.trial_count, level=self.level, subject_ids=self.subject_ids,
                                 individual_data=copier(self.individual_data) if self.individual_data is not None else None,
                                 **self.labels())

    def detached(self):
        from scientificflow.array_storage import snapshot_array
        return self._copy(snapshot_array)

    def _stored(self):
        from scientificflow.array_storage import freeze_array
        return self._copy(freeze_array)


def _indices(size, limit, required=None):
    import numpy as np
    indices = np.linspace(0, size-1, min(size, limit), dtype=np.intp) if size else np.empty(0, dtype=np.intp)
    if required is not None and required not in indices:
        # Keep both endpoints and the exact event-center cell in every preview.
        nearest = 1 + int(np.argmin(np.abs(indices[1:-1] - required)))
        indices[nearest] = required
        indices.sort()
    return indices


def _json_number(x):
    return float(x) if math.isfinite(float(x)) else None


def heatmap_payload(value: PeriEventTrials):
    """Bounded display-only sample of the full data matrix."""
    import numpy as np
    rows = _indices(value.events.size, 64)
    cols = _indices(value.time.size, 128, int(np.searchsorted(value.time, 0.0)))
    matrix = value.trials[np.ix_(rows, cols)]
    finite = matrix[np.isfinite(matrix)]
    return dict(
        shape=list(value.trials.shape), time=value.time[cols].tolist(),
        rows=(rows+1).tolist(), event_times=value.events[rows].tolist(),
        center_times=value.center_times[rows].tolist(),
        matrix=[[_json_number(x) for x in row] for row in matrix],
        limits=[float(finite.min()), float(finite.max())] if finite.size else None,
        sampled=rows.size < value.events.size or cols.size < value.time.size,
        unit=value.unit[:120], subject_id=value.subject_id[:120], event_name=value.event_name[:120],
        baseline_corrected=value.baseline_corrected,
    )


def mean_sem_payload(value: MeanSEM):
    import numpy as np
    indices = _indices(value.time.size, 256, int(np.searchsorted(value.time, 0.0)))
    return dict(
        points=[[float(value.time[i]), _json_number(value.mean[i]), _json_number(value.sem[i]), int(value.n[i])]
                for i in indices],
        trial_count=value.trial_count, level=value.level, subject_count=value.subject_count,
        n_min=int(value.n.min()), n_max=int(value.n.max()),
        sampled=indices.size < value.time.size, samples=value.time.size,
        unit=value.unit[:120], subject_id=value.subject_id[:120], event_name=value.event_name[:120],
        baseline_corrected=value.baseline_corrected,
    )
