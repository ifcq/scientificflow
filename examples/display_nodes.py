"""Small result-renderer examples. Load as a trusted Python node script."""
import struct
import zlib

from scientificflow.display_data import DisplayData
from scientificflow.function_library import node


@node(id="example.display_summary", name="Display summary", category="Examples")
def summary(values: list[float] = [2.0, 4.0, 6.0]) -> DisplayData:
    if not values:
        raise ValueError("Provide at least one value")
    return DisplayData({"Count": len(values), "Mean": sum(values) / len(values),
                        "Minimum": min(values), "Maximum": max(values)},
                       renderer="example.summary")


@node(id="example.display_json", name="Display JSON", category="Examples")
def show_json() -> DisplayData:
    return DisplayData({"labels": ["A", "B", "C"], "values": [2, 4, 6]})


@node(id="example.display_image", name="Display PNG", category="Examples")
def show_image() -> DisplayData:
    """Synthetic 96 x 48 image, with no additional imaging dependencies."""
    width, height = 96, 48
    colors = [(65, 115, 180), (108, 167, 143), (230, 176, 95)]
    row = b"\0" + b"".join(bytes(colors[x // 32]) for x in range(width))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b"")
    return DisplayData.image(png)
