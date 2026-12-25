"""Generic ordered point events on a time axis, independent of acquisition."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, eq=False, init=False)
class EventSeries:
    time: object
    name: str
    subject_id: str
    time_unit: str = "s"

    def __init__(self, time, *, name: str = "", subject_id: str = ""):
        import numpy as np
        from scientificflow.array_storage import snapshot_array
        values = np.asarray(time)
        if values.dtype.kind not in "iuf":
            raise ValueError("Event timestamps must be real numeric seconds")
        self._initialize(snapshot_array(np.asarray(values, dtype=np.float64)), name, subject_id)

    def _initialize(self, time, name, subject_id):
        for key, value in (("time", time), ("name", name), ("subject_id", subject_id), ("time_unit", "s")):
            object.__setattr__(self, key, value)
        self.validate()
        time.setflags(write=False)

    def validate(self):
        import numpy as np
        time = self.time
        if type(time) is not np.ndarray or time.ndim != 1 or time.dtype != np.dtype("float64"):
            raise ValueError("Event timestamps must be a one-dimensional float64 array")
        if type(self.name) is not str or type(self.subject_id) is not str or self.time_unit != "s":
            raise ValueError("Event labels must be strings; time unit is seconds")
        # Duplicates are valid separate events. Never silently sort or drop them.
        block = 128 * 1024
        for start in range(0, time.size, block):
            stop = min(start + block, time.size)
            if not np.isfinite(time[start:stop]).all():
                raise ValueError("Event timestamps must be finite")
            lo = max(0, start - 1)
            if np.any(time[lo+1:stop] < time[lo:stop-1]):
                raise ValueError("Event timestamps must be in nondecreasing order")

    @classmethod
    def _from_array(cls, time, *, name, subject_id):
        value = object.__new__(cls)
        value._initialize(time, name, subject_id)
        return value

    def detached(self):
        from scientificflow.array_storage import snapshot_array
        return self._from_array(snapshot_array(self.time), name=self.name, subject_id=self.subject_id)

    def _stored(self):
        from scientificflow.array_storage import freeze_array
        return self._from_array(freeze_array(self.time), name=self.name, subject_id=self.subject_id)
