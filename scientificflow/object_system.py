"""Basic, explicit data types and value-boundary protocol.

No object contains graph or execution metadata. Independent object serialization
and bounded inspection live in result_objects; Group node operations come later.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, fields, is_dataclass
from hashlib import sha256
import struct
from types import NoneType, UnionType
from typing import Callable, Generic, TypeVar, Union, get_args, get_origin

from scientificflow.display_data import DisplayData


class TypeDeclarationError(ValueError):
    """An annotation is not a supported, registered data type."""


class ValueTypeError(TypeError):
    """A value does not satisfy its declared data type."""


def digest_parts(*parts: bytes) -> bytes:
    """Unambiguous, process-independent digest of length-framed byte strings."""
    digest = sha256()
    for part in parts:
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return digest.digest()


def text_bytes(value: str) -> bytes:
    return value.encode("utf-8", errors="surrogatepass")


def _data_digest(value: object) -> bytes:
    """Data-only structural fallback for custom dataclasses.

    Unknown/referential objects require an explicit trusted fingerprint adapter.
    No repr(), object identity, pickle, or Python hash() is used.
    """
    cls = type(value)
    if value is None:
        return digest_parts(b"none")
    if cls is bool:
        return digest_parts(b"bool", b"1" if value else b"0")
    if cls is int:
        return digest_parts(b"int", value.to_bytes((value.bit_length() + 8) // 8,
                                                   "big", signed=True))
    if cls is float:
        return digest_parts(b"float", struct.pack(">d", value))
    if cls is str:
        return digest_parts(b"str", text_bytes(value))
    if cls is bytes:
        return digest_parts(b"bytes", value)
    if cls in (list, tuple):
        return digest_parts(text_bytes(cls.__name__), *(_data_digest(v) for v in value))
    if cls is dict:
        # Preserve order: iteration order is observable Python data semantics.
        return digest_parts(b"dict", *(digest_parts(_data_digest(k), _data_digest(v))
                                       for k, v in value.items()))
    if is_dataclass(value) and not isinstance(value, type):
        return digest_parts(
            b"dataclass", text_bytes(f"{cls.__module__}.{cls.__qualname__}"),
            *(digest_parts(text_bytes(f.name), _data_digest(getattr(value, f.name)))
              for f in fields(value)),
        )
    raise ValueTypeError(
        f"{cls.__name__}: stable content fingerprint requires a registered adapter"
    )


@dataclass(frozen=True, slots=True)
class FileObject:
    """An external file reference, not loaded file contents."""

    path: str

    def __post_init__(self) -> None:
        if type(self.path) is not str or not self.path:
            raise ValueError("FileObject requires a nonempty string path")


@dataclass(frozen=True, slots=True)
class ExecutionReceipt:
    """Optional data dependency on a completed operation, never an authorization.

    Trusted functions may return this data after their operation succeeds.
    It does not prove a file still exists or provide a global operation history.
    """
    detail: str = "completed"

    def __post_init__(self) -> None:
        if type(self.detail) is not str or not self.detail.strip() or len(self.detail) > 512:
            raise ValueError("ExecutionReceipt requires a nonempty detail of at most 512 characters")


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Group(Generic[T]):
    """Minimal typed collection value; even an empty Group names its type.

    Creation/collection nodes and full Group operations arrive in Session 08.
    Values are validated and detached at the registered value boundary.
    """

    element_type: str
    members: tuple[T, ...]


@dataclass(frozen=True, slots=True)
class TypeSpec:
    """Stable type descriptor shared by ports, defaults, inputs and outputs."""

    name: str
    python_type: type
    args: tuple[TypeSpec, ...] = ()
    _copier: Callable = field(default=deepcopy, repr=False, compare=False)
    _validator: Callable | None = field(default=None, repr=False, compare=False)
    _fingerprinter: Callable | None = field(default=None, repr=False, compare=False)
    _previewer: Callable[[object], DisplayData] | None = field(default=None, repr=False, compare=False)

    _storer: Callable | None = field(default=None, repr=False, compare=False)

    @property
    def id(self) -> str:
        if not self.args:
            return self.name
        return f"{self.name}[{','.join(arg.id for arg in self.args)}]"

    def accepts(self, source: TypeSpec) -> bool:
        """Port compatibility: exact types, plus widening to nullable T."""
        if self == source:
            return True
        if self.name == "optional":
            return source.python_type is NoneType or self.args[0] == source
        return False

    def validate(self, value: object, path: str = "value") -> None:
        if self.name == "optional":
            if value is not None:
                self.args[0].validate(value, path)
            return
        if type(value) is not self.python_type:
            raise ValueTypeError(f"{path}: expected {self.id}, got {type(value).__name__}")
        if self.name == "list":
            for i, member in enumerate(value):
                self.args[0].validate(member, f"{path}[{i}]")
        elif self.name == "tuple":
            if len(value) != len(self.args):
                raise ValueTypeError(f"{path}: expected tuple length {len(self.args)}")
            for i, (item_type, item) in enumerate(zip(self.args, value)):
                item_type.validate(item, f"{path}[{i}]")
        elif self.name == "group":
            if value.element_type != self.args[0].id or type(value.members) is not tuple:
                raise ValueTypeError(f"{path}: expected typed {self.id} with tuple members")
            for i, member in enumerate(value.members):
                self.args[0].validate(member, f"{path}[{i}]")
        elif self._validator is not None:
            if not self._validator(value):
                raise ValueTypeError(f"{path}: invalid {self.id} value")

    def snapshot(self, value: object, path: str = "value", *, stored=False) -> object:
        """Validate and detach values; never run a registered analysis function."""
        self.validate(value, path)
        if self.name == "optional":
            result = None if value is None else self.args[0].snapshot(value, path, stored=stored)
        elif self.name == "list":
            result = [self.args[0].snapshot(item, stored=stored) for item in value]
        elif self.name == "tuple":
            result = tuple(spec.snapshot(item, stored=stored) for spec, item in zip(self.args, value))
        elif self.name == "group":
            result = Group(value.element_type, tuple(self.args[0].snapshot(item, stored=stored)
                                                     for item in value.members))
        else:
            result = (self._storer if stored and self._storer else self._copier)(value)
        self.validate(result, path)
        return result

    def display_preview(self, value: object) -> DisplayData | None:
        """Optional trusted adapter, supplied a detached value for inspection."""
        if self._previewer is None:
            return None
        result = self._previewer(self.snapshot(value))
        if type(result) is not DisplayData:
            raise ValueTypeError("Preview adapter must return DisplayData")
        return result

    def fingerprint(self, value: object) -> bytes:
        """Stable data/content signature; not metadata stored in the object."""
        self.validate(value)
        if self.name == "optional":
            content = b"none" if value is None else self.args[0].fingerprint(value)
        elif self.name == "list":
            content = digest_parts(*(self.args[0].fingerprint(v) for v in value))
        elif self.name == "tuple":
            content = digest_parts(*(t.fingerprint(v) for t, v in zip(self.args, value)))
        elif self.name == "group":
            content = digest_parts(*(self.args[0].fingerprint(v) for v in value.members))
        elif self._fingerprinter is not None:
            content = self._fingerprinter(value)
            if type(content) is not bytes:
                raise ValueTypeError(f"{self.id}: fingerprint adapter must return bytes")
        else:
            try:
                content = _data_digest(value)
            except RecursionError as exc:
                raise ValueTypeError(f"{self.id}: cyclic data requires a fingerprint adapter") from exc
        return digest_parts(text_bytes(self.id), content)


class TypeRegistry:
    """A closed annotation vocabulary with opt-in trusted custom classes."""

    _RESERVED = {"list", "tuple", "group", "optional"}

    def __init__(self) -> None:
        self._by_class: dict[type, TypeSpec] = {}
        self._by_id: dict[str, TypeSpec] = {}
        for cls, name in ((int, "int"), (float, "float"), (bool, "bool"),
                          (str, "str"), (NoneType, "none"), (FileObject, "file"),
                          (ExecutionReceipt, "execution_receipt"), (DisplayData, "display")):
            self.register(cls, name)

    def register(
        self, cls: type, type_id: str, *, copier: Callable = deepcopy,
        validator: Callable | None = None, fingerprinter: Callable | None = None,
        preview: Callable[[object], DisplayData] | None = None,
        storer: Callable | None = None,
    ) -> TypeSpec:
        if not isinstance(cls, type) or cls in (list, tuple, Group, object):
            raise TypeDeclarationError("register a concrete custom data class")
        if (not isinstance(type_id, str) or not type_id
                or any(not part.isidentifier() for part in type_id.split("."))
                or type_id in self._RESERVED):
            raise TypeDeclarationError(f"invalid type ID: {type_id!r}")
        if cls in self._by_class or type_id in self._by_id:
            raise TypeDeclarationError(f"duplicate type registration: {type_id}")
        if (not callable(copier)
                or (validator is not None and not callable(validator))
                or (fingerprinter is not None and not callable(fingerprinter))
                or (preview is not None and not callable(preview))
                or (storer is not None and not callable(storer))):
            raise TypeDeclarationError("copier, validator, fingerprinter, preview and storer must be callable")
        spec = TypeSpec(type_id, cls, _copier=copier, _validator=validator,
                        _fingerprinter=fingerprinter, _previewer=preview, _storer=storer)
        self._by_class[cls] = self._by_id[type_id] = spec
        return spec

    def resolve(self, annotation: object) -> TypeSpec:
        if annotation is None:
            annotation = NoneType
        origin, args = get_origin(annotation), get_args(annotation)
        if origin in (Union, UnionType) and len(args) == 2 and NoneType in args:
            return TypeSpec("optional", object,
                            (self.resolve(next(arg for arg in args if arg is not NoneType)),))
        if origin in (list, Group) and len(args) == 1:
            return TypeSpec("list" if origin is list else "group", origin,
                            (self.resolve(args[0]),))
        if origin is tuple and args and Ellipsis not in args:
            return TypeSpec("tuple", tuple, tuple(self.resolve(arg) for arg in args))
        if isinstance(annotation, type) and annotation in self._by_class:
            return self._by_class[annotation]
        raise TypeDeclarationError(f"unsupported or unregistered annotation: {annotation!r}")

    def standard_type(self, name: str) -> TypeSpec:
        """Resolve a built-in leaf type without evaluating an annotation."""
        if name not in ("int", "float", "bool", "str", "none", "file", "execution_receipt", "display"):
            raise TypeDeclarationError("unknown standard leaf type")
        return self._by_id[name]

    def registered_type(self, type_id: str) -> TypeSpec:
        """Closed registry lookup, plus bounded nested Group descriptors."""
        if type(type_id) is not str or len(type_id) > 200:
            raise TypeDeclarationError("invalid type ID")
        def lookup(value, depth=0):
            if depth > 12:
                raise TypeDeclarationError("Group nesting too deep")
            if value in self._by_id:
                return self._by_id[value]
            if value.startswith("group[") and value.endswith("]"):
                return TypeSpec("group", Group, (lookup(value[6:-1], depth+1),))
            raise TypeDeclarationError(f"unknown registered type: {value}")
        return lookup(type_id)

    def group_elements(self) -> tuple[str, ...]:
        return tuple(name for name in self._by_id)

    def register_wave(self) -> TypeSpec:
        from scientificflow.wave import Wave
        array = self.register_numpy()
        if Wave in self._by_class:
            spec = self._by_class[Wave]
            if spec.id != "wave":
                raise TypeDeclarationError("Wave registered with incompatible type ID")
            return spec

        def validate(value):
            try:
                value.validate()
                return True
            except ValueError:
                return False

        def fingerprint(w):
            parts = (array.fingerprint(w.signal), array.fingerprint(w.time),
                                struct.pack(">d", w.sampling_rate),
                                *(text_bytes(v) for v in (w.unit, w.name, w.subject_id, w.channel, w.time_unit)))
            return digest_parts(*parts) if w.valid_mask is None else digest_parts(*parts, array.fingerprint(w.valid_mask))

        return self.register(Wave, "wave", copier=lambda w: w.detached(),
                             validator=validate, fingerprinter=fingerprint, storer=lambda w: w._stored())

    def register_events(self) -> TypeSpec:
        from scientificflow.events import EventSeries
        array = self.register_numpy()
        if EventSeries in self._by_class:
            spec = self._by_class[EventSeries]
            if spec.id != "events":
                raise TypeDeclarationError("EventSeries registered with incompatible type ID")
            return spec

        def validate(value):
            try:
                value.validate()
                return True
            except ValueError:
                return False

        def fingerprint(value):
            return digest_parts(array.fingerprint(value.time), text_bytes(value.name),
                                text_bytes(value.subject_id), text_bytes(value.time_unit))

        return self.register(EventSeries, "events", copier=lambda value: value.detached(),
                             validator=validate, fingerprinter=fingerprint,
                             storer=lambda value: value._stored())

    def register_peth(self) -> tuple[TypeSpec, TypeSpec]:
        from scientificflow.peth import PeriEventTrials, MeanSEM
        array = self.register_numpy()

        def validate(value):
            try:
                value.validate()
                return True
            except ValueError:
                return False

        def fingerprint(value, fields, extra=()):
            return digest_parts(*(array.fingerprint(getattr(value, field)) for field in fields),
                                struct.pack(">d", value.sampling_rate),
                                *(text_bytes(getattr(value, field)) for field in
                                  ("unit", "name", "subject_id", "channel", "event_name", "time_unit")),
                                _data_digest(value.baseline_corrected), *extra)

        def mean_fingerprint(v):
            fields = ("time", "mean", "sem", "n")
            extra = (_data_digest(v.trial_count), text_bytes(v.level))
            if v.level == "group":
                fields += ("individual_data",)
                extra += (_data_digest(v.subject_ids),)
            return fingerprint(v, fields, extra)

        result = []
        for cls, identifier, signature in (
                (PeriEventTrials, "peri_event_trials", lambda v: fingerprint(v, ("time", "trials", "events", "center_times"))),
                (MeanSEM, "mean_sem", mean_fingerprint)):
            if cls in self._by_class:
                spec = self._by_class[cls]
                if spec.id != identifier:
                    raise TypeDeclarationError(f"{cls.__name__} registered with incompatible type ID")
            else:
                spec = self.register(cls, identifier, copier=lambda v: v.detached(), validator=validate,
                                     fingerprinter=signature, storer=lambda v: v._stored())
            result.append(spec)
        return tuple(result)

    def register_numpy(self) -> TypeSpec:
        """Enable real NumPy arrays explicitly; the pure core needs no NumPy."""
        import numpy as np

        if np.ndarray in self._by_class:
            spec = self._by_class[np.ndarray]
            if spec.name != "numpy.ndarray":
                raise TypeDeclarationError("NumPy class already registered under another ID")
            return spec

        from scientificflow.array_storage import array_blocks, freeze_array, snapshot_array

        def dtype_digest(dtype):
            # Include the complete field layout, byte order and subarray types.
            # Arbitrary dtype metadata is not part of the standard value protocol.
            if dtype.metadata is not None:
                raise ValueTypeError("numpy.ndarray: dtype metadata needs a custom data adapter")
            if dtype.names is not None:
                pieces = []
                for name in dtype.names:
                    field_dtype, offset, *title = dtype.fields[name]
                    pieces.append(digest_parts(text_bytes(name), dtype_digest(field_dtype),
                                               _data_digest(offset), _data_digest(tuple(title))))
                return digest_parts(b"struct", _data_digest(dtype.itemsize),
                                    _data_digest(dtype.isalignedstruct), *pieces)
            if dtype.subdtype is not None:
                base, shape = dtype.subdtype
                return digest_parts(b"subarray", dtype_digest(base), _data_digest(shape))
            return digest_parts(b"scalar", text_bytes(dtype.str))

        def array_digest(value):
            # Ignore unspecified padding bytes in structured records.
            if value.dtype.names is not None:
                raw = digest_parts(*(array_digest(value[name]) for name in value.dtype.names))
                return digest_parts(dtype_digest(value.dtype), _data_digest(value.shape), raw)
            digest = sha256()
            for part in (dtype_digest(value.dtype), _data_digest(value.shape)):
                digest.update(len(part).to_bytes(8, "big"))
                digest.update(part)
            digest.update(value.nbytes.to_bytes(8, "big"))
            for block in array_blocks(value):
                digest.update(block)
            return digest.digest()

        return self.register(np.ndarray, "numpy.ndarray", copier=snapshot_array,
                             validator=lambda value: not value.dtype.hasobject,
                             fingerprinter=array_digest, storer=freeze_array)


def scalar_text(value: object) -> str | None:
    """Lossless textual control value for supported scalar values.

    Sending decimal strings instead of JS numbers preserves Python integers.
    Non-scalar and exceptionally large controls are read-only for Session 05.
    """
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) in (int, float, str):
        try:
            if type(value) is int and value.bit_length() > 13_607:
                return None
            text = str(value)
            if len(text) > 4096:
                return None
            text.encode("utf-8")
        except (ValueError, UnicodeError):
            return None
        return text
    return None


def brief_value(spec: TypeSpec, value: object) -> str:
    """Small data-only summary; no arbitrary object repr or full array transfer."""
    if value is None:
        return "None"
    if type(value) is str:
        return value[:120].encode("utf-8", "backslashreplace").decode("utf-8") + ("…" if len(value) > 120 else "")
    scalar = scalar_text(value)
    if scalar is not None:
        return scalar[:120] + ("…" if len(scalar) > 120 else "")
    if type(value) is FileObject:
        return value.path[:120].encode("utf-8", "backslashreplace").decode("utf-8") + ("…" if len(value.path) > 120 else "")
    if type(value) is DisplayData:
        return f"Display · {value.renderer}"
    if type(value) is ExecutionReceipt:
        return "Receipt · " + value.detail[:100].encode("utf-8", "backslashreplace").decode("utf-8") + ("…" if len(value.detail) > 100 else "")
    if type(value) in (list, tuple):
        return f"{spec.id} · {len(value)} items"
    if type(value) is Group:
        return f"{spec.id} · {len(value.members)} members"
    if spec.name == "optional":
        return brief_value(spec.args[0], value)
    if spec.id == "numpy.ndarray":
        return f"{value.dtype} · shape {value.shape}"[:120]
    if spec.id == "wave":
        return f"Wave · {value.signal.size} samples · {value.sampling_rate:g} Hz"
    if spec.id == "events":
        labels = " · ".join(text[:40] for text in (value.name, value.subject_id) if text)
        summary = f"Events · {value.time.size} timestamps · s"
        return (summary + (" · " + labels if labels else "")).encode("utf-8", "backslashreplace").decode("utf-8")
    if spec.id == "peri_event_trials":
        return f"Peri-event trials · {value.trials.shape[0]} × {value.trials.shape[1]} samples"
    if spec.id == "mean_sem":
        count = f"{value.subject_count} animals" if value.level == "group" else f"{value.trial_count} trials"
        return f"Mean ± SEM · {count} · {value.time.size} samples"
    return spec.id
