"""Bounded, read-only result inspection and independent data-only objects.

The standard codec has a closed type vocabulary. No pickle, object hooks,
imports named by a file, external file reads, or filesystem extraction.
"""
from __future__ import annotations

import io
import json
import math
import re
import struct
import sys
import zipfile

from scientificflow.display_data import DisplayData
from scientificflow.object_system import (
    ExecutionReceipt, FileObject, Group, TypeRegistry, TypeSpec, brief_value,
)

MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_DEPTH = 24
MAX_MEMBERS = 100_000
MAX_ARRAYS = MAX_MEMBERS
MAX_HEADER_BYTES = 10_000
FORMAT = "scientificflow.object"
VERSION = 1


class ObjectFormatError(ValueError):
    """Unsupported, malformed or oversized independent object."""


def _bounded_text(value: str, limit: int = 2048) -> str:
    # Browser JSON encoding cannot carry lone UTF-16 surrogates; preserve
    # them in the data file, but show escaped text in the inspector.
    text = value[:limit].encode("utf-8", "backslashreplace").decode("utf-8")
    return text + ("…" if len(value) > limit else "")


def _members(spec: TypeSpec, value: object):
    if spec.name == "optional" and value is not None:
        spec = spec.args[0]
    if spec.name == "group":
        return spec, value.members
    if spec.name in ("list", "tuple"):
        return spec, value
    raise ObjectFormatError("this value has no inspectable members")


def _member_type(spec: TypeSpec, index: int) -> TypeSpec:
    return spec.args[index] if spec.name == "tuple" else spec.args[0]


def preview_value(spec: TypeSpec, value: object, path: tuple[int, ...] = (),
                  offset: int = 0) -> dict:
    """Inspect stored values only; at most 32 members or 8×8 table cells.

    Standard previews read the validated stored value directly. Only explicit
    custom adapters receive a detached copy. Never invoke an arbitrary repr.
    """
    if len(path) > MAX_DEPTH or type(offset) is not int or offset < 0:
        raise ObjectFormatError("invalid preview path or offset")
    for index in path:
        parent, items = _members(spec, value)
        if type(index) is not int or not 0 <= index < len(items):
            raise ObjectFormatError("preview member index is out of range")
        spec, value = _member_type(parent, index), items[index]
    declared = spec.id
    if spec.name == "optional" and value is not None:
        spec = spec.args[0]
    data = {"type": declared, "summary": _bounded_text(brief_value(spec, value), 240)}
    if value is None:
        return {**data, "kind": "scalar", "text": "None"}
    if spec.id == "display":
        return {**data, "kind": "display", **value.payload()}
    if spec.name in ("int", "float", "bool"):
        try:
            text = (f"<integer: {value.bit_length()} bits>"
                    if type(value) is int and value.bit_length() > 13_607 else str(value))
        except ValueError:
            text = f"<integer: {value.bit_length()} bits>"
        return {**data, "kind": "scalar", "text": _bounded_text(text)}
    if spec.name in ("str", "file"):
        text = value if spec.name == "str" else value.path
        return {**data, "kind": "text", "text": _bounded_text(text),
                "length": len(text), "truncated": len(text) > 2048}
    if spec.name == "execution_receipt":
        return {**data, "kind": "text", "text": _bounded_text(value.detail),
                "length": len(value.detail), "truncated": False}
    if spec.name in ("list", "tuple", "group"):
        parent, items = _members(spec, value)
        end = min(offset + 32, len(items))
        if offset > len(items):
            raise ObjectFormatError("preview offset is out of range")
        return {**data, "kind": "members", "count": len(items), "offset": offset,
                "members": [{"index": i, "type": _member_type(parent, i).id,
                             "summary": _bounded_text(brief_value(_member_type(parent, i), items[i]), 160)}
                            for i in range(offset, end)]}
    if spec.id == "numpy.ndarray":
        def cell(item):
            if value.dtype.itemsize > 4096 or value.dtype.names is not None:
                return "<large/structured element>"
            return _bounded_text(str(item), 120)
        if value.ndim == 2:
            rows = [[cell(value[i, j]) for j in range(min(value.shape[1], 8))]
                    for i in range(min(value.shape[0], 8))]
            truncated = value.shape[0] > 8 or value.shape[1] > 8
        else:
            # flat iteration, not flatten()/ravel(): no full-sized copy.
            rows = [[cell(value.flat[i])] for i in range(min(value.size, 32))]
            truncated = value.size > 32
        return {**data, "kind": "array", "shape": list(value.shape),
                "dtype": _bounded_text(str(value.dtype), 240), "rows": rows,
                "truncated": truncated}
    if spec.id in ("peri_event_trials", "mean_sem"):
        from scientificflow.peth import heatmap_payload, mean_sem_payload
        if spec.id == "peri_event_trials":
            payload = heatmap_payload(value)
            renderer = "photometry.heatmap"
        else:
            payload = mean_sem_payload(value)
            renderer = "photometry.mean_sem"
        return {**data, "kind": "display", **DisplayData(payload, renderer).payload()}
    if spec.id == "events":
        count = value.time.size
        return {**data, "kind": "array", "shape": [count], "dtype": "float64 (s)",
                "rows": [[str(value.time[i])] for i in range(min(count, 32))],
                "truncated": count > 32}
    if spec.id == "wave":
        count = value.signal.size
        if count <= 256:
            indices = range(count)
        else:
            # First and last samples plus ordered extrema from 127 disjoint bins.
            # Scan views of the original array, without allocating a second Wave.
            indices = [0]
            for i in range(127):
                start = 1 + i * (count - 2) // 127
                stop = 1 + (i + 1) * (count - 2) // 127
                segment = value.signal[start:stop]
                if value.valid_mask is not None:
                    import numpy as np
                    if not value.valid_mask[start:stop].any():
                        continue
                    low, high = int(np.nanargmin(segment)), int(np.nanargmax(segment))
                else:
                    low, high = int(segment.argmin()), int(segment.argmax())
                if low == high:
                    if value.valid_mask is None:
                        low, high = 0, len(segment) - 1
                    else:
                        valid_indices = np.flatnonzero(value.valid_mask[start:stop])
                        low, high = int(valid_indices[0]), int(valid_indices[-1])
                indices.extend((start + min(low, high), start + max(low, high)))
            indices.append(count - 1)
        # Finite numeric samples only. Keep wide extended-precision values
        # bounded for the JSON/browser preview; files retain original dtype.
        points = []
        breaks = []
        previous = None
        for i in indices:
            y = float(value.signal[i])
            if math.isfinite(y):
                if (previous is not None and value.valid_mask is not None
                        and not value.valid_mask[previous:i+1].all()):
                    breaks.append(len(points))
                points.append([float(value.time[i]), y])
                previous = i
        result = {**data, "kind": "wave", "samples": count, "sampling_rate": value.sampling_rate,
                "duration": float(value.time[-1]) - float(value.time[0]),
                "unit": _bounded_text(value.unit, 120), "name": _bounded_text(value.name, 120),
                "subject_id": _bounded_text(value.subject_id, 120), "channel": _bounded_text(value.channel, 120),
                "time_unit": "s", "points": points, "truncated": len(points) < count}
        if value.valid_mask is not None:
            result.update(invalid_samples=count-int(value.valid_mask.sum()), breaks=breaks)
        return result
    try:
        custom = spec.display_preview(value)
        if custom is not None:
            return {**data, "kind": "display", **custom.payload()}
    except (Exception, SystemExit):
        # A preview failure never changes the stored result or node state.
        return {**data, "kind": "unknown", "text": "Custom preview failed."}
    return {**data, "kind": "unknown", "text": "No standard preview for this type."}


_SCALARS = {"int", "float", "bool", "str", "none", "file", "execution_receipt", "display"}
_CONTAINERS = {"list": list, "tuple": tuple, "group": Group, "optional": object}


def _type_schema(spec: TypeSpec, depth=0) -> list:
    if depth > MAX_DEPTH:
        raise ObjectFormatError("type nesting is too deep")
    if spec.name not in _SCALARS | set(_CONTAINERS) | {"numpy.ndarray", "wave", "events", "peri_event_trials", "mean_sem"}:
        raise ObjectFormatError(f"no standard data-only codec for {spec.id}")
    return [spec.name, *(_type_schema(arg, depth + 1) for arg in spec.args)]


def _resolve_type(schema, registry: TypeRegistry, depth=0) -> TypeSpec:
    if (depth > MAX_DEPTH or type(schema) is not list or not schema
            or type(schema[0]) is not str):
        raise ObjectFormatError("invalid object type descriptor")
    name, *args = schema
    if name in _CONTAINERS:
        if not args or (name != "tuple" and len(args) != 1) or len(args) > MAX_MEMBERS:
            raise ObjectFormatError("invalid container type arity")
        return TypeSpec(name, _CONTAINERS[name],
                        tuple(_resolve_type(arg, registry, depth + 1) for arg in args))
    if args or name not in _SCALARS | {"numpy.ndarray", "wave", "events", "peri_event_trials", "mean_sem"}:
        raise ObjectFormatError("unsupported standard object type")
    if name in ("numpy.ndarray", "wave", "events", "peri_event_trials", "mean_sem"):
        try:
            import numpy as np
        except ImportError as exc:
            raise ObjectFormatError("NumPy is required to import array objects") from exc
        if name == "wave":
            return registry.register_wave()
        if name == "events":
            return registry.register_events()
        if name in ("peri_event_trials", "mean_sem"):
            return next(spec for spec in registry.register_peth() if spec.id == name)
        return registry.register_numpy()
    return registry.standard_type(name)


def type_descriptor(spec: TypeSpec) -> list:
    """Closed standard type descriptor, shared by project manifests."""
    return _type_schema(spec)


def resolve_type_descriptor(schema) -> TypeSpec:
    """Resolve a standard descriptor without importing user code."""
    return _resolve_type(schema, TypeRegistry())


def _array_dtype(dtype) -> None:
    # NPY v1 supports portable plain fixed-size dtypes. Reject layouts whose
    # exact dtype semantics cannot be guaranteed by this version of the codec.
    if (dtype.hasobject or dtype.metadata is not None or dtype.names is not None
            or dtype.subdtype is not None or dtype.kind not in "biufcSUmMV"
            or not 0 < dtype.itemsize):
        raise ObjectFormatError("unsupported NPY dtype (object/structured/metadata or variable-size dtype)")


def _array_shape(shape, dtype) -> int:
    size = math.prod(shape) * dtype.itemsize
    if (len(shape) > 64 or any(type(n) is not int or not 0 <= n <= sys.maxsize for n in shape)
            or not 0 <= size <= sys.maxsize):
        raise ObjectFormatError("array shape or size is not representable")
    return size


def _read_npy(stream, size):
    import numpy as np
    version = np.lib.format.read_magic(stream)
    if version == (1, 0):
        read_header = np.lib.format.read_array_header_1_0
    elif version == (2, 0):
        read_header = np.lib.format.read_array_header_2_0
    else:
        raise ObjectFormatError("unsupported NPY version")
    # Check the declared header length before parsing.
    count_bytes = 2 if version == (1, 0) else 4
    length = int.from_bytes(stream.read(count_bytes), "little")
    if length > MAX_HEADER_BYTES or stream.tell() + length > size:
        raise ObjectFormatError("invalid NPY header length")
    stream.seek(8)
    shape, fortran, dtype = read_header(stream, max_header_size=MAX_HEADER_BYTES)
    _array_dtype(dtype)
    payload = _array_shape(shape, dtype)
    if size - stream.tell() != payload:
        raise ObjectFormatError("NPY payload length does not match shape and dtype")
    from scientificflow.array_storage import read_array
    return read_array(stream, shape, dtype, "F" if fortran else "C", payload)


class _Budget:
    def __init__(self):
        self.count = 0

    def visit(self, depth):
        self.count += 1
        if self.count > MAX_MEMBERS or depth > MAX_DEPTH:
            raise ObjectFormatError("object nesting or member count exceeds limit")


def dumps_object(spec: TypeSpec, value: object) -> bytes:
    output = io.BytesIO()
    write_object(output, spec, value)
    return output.getvalue()


def write_object(output, spec: TypeSpec, value: object):
    """Stream a data-only object into a writable binary file."""
    schema = _type_schema(spec)
    spec.validate(value)
    arrays = []
    budget = _Budget()

    def encode(t, v, depth=0):
        budget.visit(depth)
        name = t.name
        if name == "optional":
            return None if v is None else encode(t.args[0], v, depth + 1)
        if name == "none":
            return None
        if name == "int":
            if v.bit_length() > MAX_MANIFEST_BYTES * 4:
                raise ObjectFormatError("integer exceeds object limit")
            return hex(v)
        if name == "float":
            return struct.pack(">d", v).hex()
        if name in ("bool", "str"):
            if name == "str" and len(v) > MAX_MANIFEST_BYTES:
                raise ObjectFormatError("text exceeds object limit")
            return v
        if name == "file":
            if len(v.path) > MAX_MANIFEST_BYTES:
                raise ObjectFormatError("file reference exceeds object limit")
            return v.path
        if name == "execution_receipt":
            return v.detail
        if name == "display":
            return v.payload()
        if name in ("list", "tuple", "group"):
            _, items = _members(t, v)
            return [encode(_member_type(t, i), item, depth + 1) for i, item in enumerate(items)]
        if name in ("peri_event_trials", "mean_sem"):
            array_type = TypeRegistry().register_numpy()
            fields = ("time", "trials", "events", "center_times") if name == "peri_event_trials" else ("time", "mean", "sem", "n")
            payload = {key: encode(array_type, getattr(v, key), depth + 1) for key in fields}
            payload.update(v.labels(), sampling_rate=struct.pack(">d", v.sampling_rate).hex(), time_unit=v.time_unit)
            if name == "mean_sem":
                payload.update(trial_count=v.trial_count, level=v.level)
                if v.level == "group":
                    payload.update(subject_ids=list(v.subject_ids),
                                   individual_data=encode(array_type, v.individual_data, depth + 1))
            return payload
        if name == "events":
            array_type = TypeRegistry().register_numpy()
            return {"time": encode(array_type, v.time, depth + 1), "name": v.name,
                    "subject_id": v.subject_id, "time_unit": v.time_unit}
        if name == "wave":
            array_type = TypeRegistry().register_numpy()
            payload = {"signal": encode(array_type, v.signal, depth + 1),
                    "time": encode(array_type, v.time, depth + 1),
                    "sampling_rate": struct.pack(">d", v.sampling_rate).hex(),
                    "unit": v.unit, "name": v.name, "subject_id": v.subject_id,
                    "channel": v.channel, "time_unit": v.time_unit}
            if v.valid_mask is not None:
                payload["valid_mask"] = encode(array_type, v.valid_mask, depth + 1)
            return payload
        if name == "numpy.ndarray":
            _array_dtype(v.dtype)
            _array_shape(v.shape, v.dtype)
            if len(arrays) >= MAX_ARRAYS:
                raise ObjectFormatError("array count exceeds structural limit")
            index = len(arrays)
            arrays.append(v)
            return index
        raise ObjectFormatError("unsupported standard object type")

    payload = encode(spec, value)
    manifest = json.dumps({"format": FORMAT, "version": VERSION, "type": schema, "data": payload},
                          ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    if len(manifest) > MAX_MANIFEST_BYTES:
        raise ObjectFormatError("object exceeds size limit")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        # Fixed ZIP timestamps: no export time or producer information.
        archive.writestr(zipfile.ZipInfo("object.json"), manifest)
        for index, array in enumerate(arrays):
            import numpy as np
            from scientificflow.array_storage import array_blocks
            info = zipfile.ZipInfo(f"arrays/{index}.npy")
            with archive.open(info, "w", force_zip64=array.nbytes + MAX_HEADER_BYTES >= zipfile.ZIP64_LIMIT) as member:
                fmt = np.lib.format
                fmt.write_array_header_1_0(member, fmt.header_data_from_array_1_0(array))
                order = "F" if array.flags.f_contiguous and not array.flags.c_contiguous else "C"
                for block in array_blocks(array, order):
                    member.write(block)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ObjectFormatError("duplicate manifest field")
        result[key] = value
    return result


def loads_object(data: bytes) -> tuple[TypeSpec, object]:
    """Validate a closed standard package and return a detached typed value."""
    if type(data) is not bytes:
        raise ObjectFormatError("invalid object bytes")
    return read_object(io.BytesIO(data))


def read_object(stream, *, stored=False):
    """Read a seekable binary package with bounded array buffers."""
    if not callable(getattr(stream, "read", None)) or not callable(getattr(stream, "seek", None)):
        raise ObjectFormatError("expected a seekable binary object stream")
    # Standard restore never consults the user function/type registry.
    registry = TypeRegistry()
    try:
        with zipfile.ZipFile(stream, "r") as archive:
            files = archive.infolist()
            names = [info.filename for info in files]
            if (not 1 <= len(files) <= MAX_ARRAYS + 1 or len(set(names)) != len(names)
                    or set(names) != {"object.json", *(f"arrays/{i}.npy" for i in range(len(files)-1))}
                    or any(info.orig_filename != info.filename
                           or info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 1
                           or info.file_size != info.compress_size for info in files)):
                raise ObjectFormatError("invalid or unsupported object archive members")
            if archive.getinfo("object.json").file_size > MAX_MANIFEST_BYTES:
                raise ObjectFormatError("manifest exceeds size limit")
            manifest = json.loads(archive.read("object.json").decode("utf-8"), object_pairs_hook=_unique)
            if (type(manifest) is not dict or set(manifest) != {"format", "version", "type", "data"}
                    or manifest["format"] != FORMAT or type(manifest["version"]) is not int
                    or manifest["version"] != VERSION):
                raise ObjectFormatError("invalid object manifest or version")
            spec = _resolve_type(manifest["type"], registry)
            used = set()
            budget = _Budget()

            def decode(t, v, depth=0):
                budget.visit(depth)
                name = t.name
                if name == "optional":
                    return None if v is None else decode(t.args[0], v, depth + 1)
                if name == "none" and v is None:
                    return None
                if name == "int" and type(v) is str and re.fullmatch(r"-?0x[0-9a-f]+", v):
                    return int(v, 16)
                if name == "float" and type(v) is str and re.fullmatch(r"[0-9a-f]{16}", v):
                    return struct.unpack(">d", bytes.fromhex(v))[0]
                if (name == "bool" and type(v) is bool) or (name == "str" and type(v) is str):
                    return v
                if name == "file" and type(v) is str:
                    return FileObject(v)
                if name == "execution_receipt" and type(v) is str:
                    return ExecutionReceipt(v)
                if name == "display":
                    return DisplayData.from_payload(v)
                if name in ("list", "tuple", "group") and type(v) is list:
                    if name == "tuple" and len(v) != len(t.args):
                        raise ObjectFormatError("tuple length does not match type")
                    items = [decode(_member_type(t, i), item, depth + 1) for i, item in enumerate(v)]
                    return Group(t.args[0].id, tuple(items)) if name == "group" else tuple(items) if name == "tuple" else items
                if name == "numpy.ndarray" and type(v) is int and 0 <= v < len(files)-1 and v not in used:
                    used.add(v)
                    info = archive.getinfo(f"arrays/{v}.npy")
                    with archive.open(info) as member:
                        return _read_npy(member, info.file_size)
                if name in ("peri_event_trials", "mean_sem"):
                    from scientificflow.peth import MeanSEM, PeriEventTrials
                    is_trials = name == "peri_event_trials"
                    arrays = ("time", "trials", "events", "center_times") if is_trials else ("time", "mean", "sem", "n")
                    labels = ("unit", "name", "subject_id", "channel", "event_name")
                    expected = set(arrays) | set(labels) | {"sampling_rate", "baseline_corrected", "time_unit"}
                    if not is_trials:
                        expected |= {"trial_count", "level"}
                    group = not is_trials and type(v) is dict and v.get("level") == "group"
                    if group:
                        expected |= {"subject_ids", "individual_data"}
                    if (type(v) is not dict or set(v) != expected
                            or any(type(v[k]) is not str for k in labels)
                            or type(v["baseline_corrected"]) is not bool or v["time_unit"] != "s"
                            or type(v["sampling_rate"]) is not str or not re.fullmatch(r"[0-9a-f]{16}", v["sampling_rate"])
                            or (not is_trials and not group and (type(v["trial_count"]) is not int or v["level"] != "individual"))
                            or (group and (v["trial_count"] is not None or type(v["subject_ids"]) is not list
                                           or any(type(x) is not str for x in v["subject_ids"])))):
                        raise ObjectFormatError("invalid peri-event result fields")
                    values = [decode(registry.register_numpy(), v[key], depth + 1) for key in arrays]
                    rate = struct.unpack(">d", bytes.fromhex(v["sampling_rate"]))[0]
                    metadata = {key: v[key] for key in (*labels, "baseline_corrected")}
                    if is_trials:
                        return PeriEventTrials._from_arrays(*values, rate, **metadata)
                    if group:
                        metadata.update(level="group", subject_ids=tuple(v["subject_ids"]),
                                        individual_data=decode(registry.register_numpy(), v["individual_data"], depth+1))
                    return MeanSEM._from_arrays(*values, rate, v["trial_count"], **metadata)
                if name == "events":
                    from scientificflow.events import EventSeries
                    if (type(v) is not dict or set(v) != {"time", "name", "subject_id", "time_unit"}
                            or any(type(v[k]) is not str for k in ("name", "subject_id", "time_unit"))
                            or v["time_unit"] != "s"):
                        raise ObjectFormatError("invalid EventSeries fields")
                    return EventSeries._from_array(decode(registry.register_numpy(), v["time"], depth + 1),
                                                   name=v["name"], subject_id=v["subject_id"])
                if name == "wave":
                    from scientificflow.wave import Wave
                    fields = {"signal", "time", "sampling_rate", "unit", "name", "subject_id", "channel", "time_unit"}
                    if (type(v) is not dict or set(v) not in (fields, fields | {"valid_mask"})
                            or any(type(v[k]) is not str for k in ("unit", "name", "subject_id", "channel", "time_unit"))
                            or v["time_unit"] != "s" or type(v["sampling_rate"]) is not str
                            or not re.fullmatch(r"[0-9a-f]{16}", v["sampling_rate"])):
                        raise ObjectFormatError("invalid Wave fields")
                    array_type = registry.register_numpy()
                    return Wave._from_arrays(decode(array_type, v["signal"], depth + 1),
                                decode(array_type, v["time"], depth + 1),
                                struct.unpack(">d", bytes.fromhex(v["sampling_rate"]))[0],
                                unit=v["unit"], name=v["name"], subject_id=v["subject_id"], channel=v["channel"],
                                valid_mask=decode(array_type, v["valid_mask"], depth + 1) if "valid_mask" in v else None)
                raise ObjectFormatError(f"invalid payload for {name}")

            value = decode(spec, manifest["data"])
            if len(used) != len(files)-1:
                raise ObjectFormatError("unreferenced array member")
            return spec, spec.snapshot(value, stored=stored)
    except ObjectFormatError:
        raise
    except (ValueError, TypeError, KeyError, OverflowError, OSError, EOFError,
            RuntimeError, RecursionError, SyntaxError, AttributeError, zipfile.BadZipFile) as exc:
        raise ObjectFormatError("invalid or damaged object package") from exc
