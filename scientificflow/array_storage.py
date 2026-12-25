"""Private, temporary disk backing for large numerical value snapshots."""
from __future__ import annotations

import mmap
import tempfile

BLOCK_BYTES = 1024 * 1024
DISK_THRESHOLD = 8 * BLOCK_BYTES


class _FileOwner:
    """Close the temporary file when its last mapping is released."""

    def __init__(self, file):
        self.file = file

    def __del__(self):
        self.file.close()


class _Mapping(mmap.mmap):
    """Keep the anonymous temporary file alive for every array view."""


def array_blocks(array, order="C"):
    import numpy as np
    if array.nbytes == 0:
        return
    if (order == "C" and array.flags.c_contiguous) or (
            order == "F" and array.flags.f_contiguous):
        raw = memoryview(array.ravel(order="K").view(np.uint8))
        for offset in range(0, len(raw), BLOCK_BYTES):
            yield raw[offset:offset + BLOCK_BYTES]
    else:
        with np.nditer(array, flags=["external_loop", "buffered", "zerosize_ok"],
                       op_flags=["readonly"], order=order,
                       buffersize=max(1, BLOCK_BYTES // array.dtype.itemsize)) as iterator:
            for block in iterator:
                yield block.tobytes()


def _mapped(owner, shape, dtype, order, *, sealed):
    import numpy as np
    file = owner.file
    file.flush()
    mapping = _Mapping(file.fileno(), 0, access=mmap.ACCESS_READ if sealed else mmap.ACCESS_COPY)
    mapping.owner = owner
    mapping.sealed = sealed
    result = np.ndarray(shape, dtype=dtype, buffer=mapping, order=order)
    result.setflags(write=False)
    return result


def _backing(array):
    base = array.base
    if (isinstance(base, _Mapping) and base.sealed and array.nbytes == len(base)
            and (array.flags.c_contiguous or array.flags.f_contiguous)):
        return base
    return None


def freeze_array(array):
    """Publish an immutable array, copying large data in bounded blocks."""
    if array.nbytes < DISK_THRESHOLD:
        result = array.copy()
        result.setflags(write=False)
        return result
    order = "C"
    base = _backing(array) if array.flags.c_contiguous else None
    if base is not None:
        import numpy as np
        result = np.ndarray(array.shape, dtype=array.dtype, buffer=base, order=order)
        result.setflags(write=False)
        return result
    file = tempfile.TemporaryFile()
    try:
        for block in array_blocks(array, order):
            file.write(block)
        return _mapped(_FileOwner(file), array.shape, array.dtype, order, sealed=True)
    except BaseException:
        file.close()
        raise


def snapshot_array(array):
    """Return a private copy-on-write view, including independent array metadata."""
    if array.nbytes < DISK_THRESHOLD:
        return freeze_array(array)
    frozen = freeze_array(array)
    order = "F" if frozen.flags.f_contiguous and not frozen.flags.c_contiguous else "C"
    return _mapped(frozen.base.owner, frozen.shape, frozen.dtype, order, sealed=False)


def read_array(stream, shape, dtype, order, size):
    """Read exactly the validated payload, checking ZIP CRC during the read."""
    import numpy as np
    from io import BytesIO
    file = tempfile.TemporaryFile() if size >= DISK_THRESHOLD else BytesIO()
    try:
        left = size
        while left:
            block = stream.read(min(left, BLOCK_BYTES))
            if not block:
                raise EOFError("truncated array")
            file.write(block)
            left -= len(block)
        if stream.read(1):
            raise ValueError("unexpected array payload")
        if size >= DISK_THRESHOLD:
            return _mapped(_FileOwner(file), shape, dtype, order, sealed=True)
        result = np.frombuffer(file.getvalue(), dtype=dtype).reshape(shape, order=order).copy(order=order)
        result.setflags(write=False)
        file.close()
        return result
    except BaseException:
        file.close()
        raise
