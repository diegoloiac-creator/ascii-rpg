"""REXPaint .xp reader/writer.

File format (gzip-compressed, little-endian):
    int32 version            (negative, e.g. -1; very old files omit it)
    int32 layer_count
    per layer:
        int32 width, int32 height
        width*height cells in COLUMN-major order (x outer, y inner), each:
            int32 glyph (CP437 code), uint8 fg r,g,b, uint8 bg r,g,b

A cell whose background is (255, 0, 255) is "transparent" in REXPaint.
Arrays here are indexed [x, y] to match the rest of the game.
"""

from __future__ import annotations

import gzip
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tcod.tileset
from numpy.typing import NDArray

TRANSPARENT_BG = (255, 0, 255)

CELL_DTYPE = np.dtype([("ch", "<i4"), ("fg", "u1", 3), ("bg", "u1", 3)])  # 10 bytes, packed

_CP437 = np.array(tcod.tileset.CHARMAP_CP437, dtype=np.int32)
_UNICODE_TO_CP437 = {cp: i for i, cp in enumerate(tcod.tileset.CHARMAP_CP437)}


class XpFormatError(ValueError):
    pass


@dataclass
class XpLayer:
    glyph: NDArray[np.int32]  # CP437 codes, [x, y]
    fg: NDArray[np.uint8]  # [x, y, 3]
    bg: NDArray[np.uint8]  # [x, y, 3]

    @property
    def width(self) -> int:
        return self.glyph.shape[0]

    @property
    def height(self) -> int:
        return self.glyph.shape[1]

    @classmethod
    def blank(cls, width: int, height: int) -> XpLayer:
        bg = np.empty((width, height, 3), dtype=np.uint8)
        bg[:] = TRANSPARENT_BG
        return cls(
            np.full((width, height), 32, dtype=np.int32),
            np.zeros((width, height, 3), dtype=np.uint8),
            bg,
        )

    def unicode(self) -> NDArray[np.int32]:
        """Glyphs as unicode codepoints (what tcod consoles and our legends use)."""
        return cp437_to_unicode(self.glyph)

    def is_empty(self) -> NDArray[np.bool_]:
        """Cells with nothing painted (space/NUL glyph)."""
        return (self.glyph == 0) | (self.glyph == 32)


@dataclass
class XpImage:
    layers: list[XpLayer]
    version: int = -1

    @property
    def width(self) -> int:
        return self.layers[0].width

    @property
    def height(self) -> int:
        return self.layers[0].height


def cp437_to_unicode(codes: NDArray[np.integer]) -> NDArray[np.int32]:
    codes = np.asarray(codes)
    if codes.size and (codes.min() < 0 or codes.max() > 255):
        raise XpFormatError("glyph code outside CP437 range 0..255")
    return _CP437[codes]


def unicode_to_cp437(ch: str | int) -> int:
    cp = ord(ch) if isinstance(ch, str) else ch
    try:
        return _UNICODE_TO_CP437[cp]
    except KeyError:
        raise XpFormatError(f"character {chr(cp)!r} (U+{cp:04X}) has no CP437 equivalent") from None


def parse_xp(raw: bytes) -> XpImage:
    try:
        data = gzip.decompress(raw)
    except (OSError, EOFError) as exc:
        raise XpFormatError(f"not a gzip stream: {exc}") from exc
    if len(data) < 8:
        raise XpFormatError("file too short")
    version, n_layers = struct.unpack_from("<ii", data, 0)
    offset = 8
    if version >= 0:  # legacy file without version header
        n_layers, version, offset = version, 0, 4
    if not 1 <= n_layers <= 9:
        raise XpFormatError(f"implausible layer count {n_layers}")
    layers = []
    for i in range(n_layers):
        if offset + 8 > len(data):
            raise XpFormatError(f"truncated header in layer {i}")
        w, h = struct.unpack_from("<ii", data, offset)
        offset += 8
        if w <= 0 or h <= 0:
            raise XpFormatError(f"bad layer size {w}x{h}")
        n = w * h
        end = offset + n * CELL_DTYPE.itemsize
        if end > len(data):
            raise XpFormatError(f"truncated cell data in layer {i}")
        cells = np.frombuffer(data, dtype=CELL_DTYPE, count=n, offset=offset).reshape(w, h)
        offset = end
        layers.append(XpLayer(cells["ch"].astype(np.int32), cells["fg"].copy(), cells["bg"].copy()))
    if any(layer.glyph.shape != layers[0].glyph.shape for layer in layers):
        raise XpFormatError("layers have different sizes")
    return XpImage(layers, version)


def load_xp(path: str | Path) -> XpImage:
    return parse_xp(Path(path).read_bytes())


def dump_xp(image: XpImage) -> bytes:
    parts = [struct.pack("<ii", image.version if image.version < 0 else -1, len(image.layers))]
    for layer in image.layers:
        w, h = layer.width, layer.height
        cells = np.empty((w, h), dtype=CELL_DTYPE)
        cells["ch"] = layer.glyph
        cells["fg"] = layer.fg
        cells["bg"] = layer.bg
        parts.append(struct.pack("<ii", w, h))
        parts.append(cells.tobytes())  # C-order over [x, y] == column-major file order
    return gzip.compress(b"".join(parts))


def save_xp(image: XpImage, path: str | Path) -> None:
    Path(path).write_bytes(dump_xp(image))
