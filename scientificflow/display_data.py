"""Small, data-only JSON and image results for registered frontend renderers."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import math
import re

MAX_DISPLAY_BYTES = 512 * 1024
MAX_DISPLAY_IMAGE_BYTES = 256 * 1024
IMAGE_SIGNATURES = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}


def _json_text(value):
    remaining = 20_000

    def check(item, depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 20:
            raise ValueError("DisplayData JSON nesting or member limit exceeded")
        cls = type(item)
        if item is None or cls in (str, bool):
            return
        if cls is int and abs(item) <= 2**53 - 1:
            return
        if cls is float and math.isfinite(item):
            return
        if cls is list:
            for child in item:
                check(child, depth + 1)
            return
        if cls is dict and all(type(key) is str for key in item):
            for child in item.values():
                check(child, depth + 1)
            return
        raise ValueError("DisplayData expects JSON values, finite numbers and JavaScript-safe integers")

    check(value, 0)
    encoded = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    if len(encoded) > MAX_DISPLAY_BYTES:
        raise ValueError("DisplayData exceeds the 512 KiB JSON limit")
    return encoded


def _check_image(mime, raw):
    if (type(mime) is not str or mime not in IMAGE_SIGNATURES or type(raw) is not bytes
            or len(raw) > MAX_DISPLAY_IMAGE_BYTES or not raw.startswith(IMAGE_SIGNATURES[mime])):
        raise ValueError("DisplayData image requires up to 256 KiB of PNG or JPEG bytes")


@dataclass(frozen=True, slots=True, init=False)
class DisplayData:
    """Renderer ID and JSON data. No executable code or path resolution.

    The immutable JSON snapshot makes this safe to pass as a regular typed result.
    Read .data for a fresh Python JSON value.
    """

    renderer: str
    _json: str = field(repr=False)

    def __init__(self, data, renderer="json"):
        if type(renderer) is not str or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,79}", renderer):
            raise ValueError("Invalid frontend renderer ID")
        encoded = _json_text(data)
        if renderer == "image":
            if (type(data) is not dict or set(data) != {"mime", "base64"}
                    or type(data["base64"]) is not str):
                raise ValueError("Image renderer requires mime and base64 fields")
            try:
                raw = base64.b64decode(data["base64"], validate=True)
            except (ValueError, TypeError) as exc:
                raise ValueError("Invalid display image encoding") from exc
            _check_image(data["mime"], raw)
        object.__setattr__(self, "renderer", renderer)
        object.__setattr__(self, "_json", encoded)

    @property
    def data(self):
        return json.loads(self._json)

    def payload(self):
        return {"renderer": self.renderer, "data": self.data}

    @classmethod
    def image(cls, content: bytes, mime="image/png"):
        _check_image(mime, content)
        return cls({"mime": mime, "base64": base64.b64encode(content).decode("ascii")}, renderer="image")

    @classmethod
    def from_payload(cls, payload):
        if type(payload) is not dict or set(payload) != {"renderer", "data"}:
            raise ValueError("Invalid DisplayData payload")
        return cls(payload["data"], payload["renderer"])
