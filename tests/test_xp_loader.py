import gzip
import struct

import numpy as np
import pytest

from asciirpg.content.xp_loader import (
    TRANSPARENT_BG,
    XpFormatError,
    XpImage,
    XpLayer,
    cp437_to_unicode,
    dump_xp,
    parse_xp,
    unicode_to_cp437,
)


def _handmade_file() -> bytes:
    """2x3 single-layer file built byte-by-byte, column-major, to pin the format."""
    w, h = 2, 3
    body = struct.pack("<iiii", -1, 1, w, h)
    for x in range(w):
        for y in range(h):
            glyph = ord("A") + x * h + y
            body += struct.pack("<i6B", glyph, x * 10, y * 10, 1, 2, 3, 4)
    return gzip.compress(body)


def test_parse_column_major():
    img = parse_xp(_handmade_file())
    layer = img.layers[0]
    assert (img.width, img.height) == (2, 3)
    assert img.version == -1
    assert layer.glyph[0, 0] == ord("A")
    assert layer.glyph[0, 2] == ord("C")  # same column, y=2
    assert layer.glyph[1, 0] == ord("D")  # next column
    assert tuple(layer.fg[1, 2]) == (10, 20, 1)
    assert tuple(layer.bg[1, 2]) == (2, 3, 4)


def test_round_trip_multi_layer():
    rng = np.random.default_rng(1)
    l0 = XpLayer(
        rng.integers(0, 256, (7, 5)).astype(np.int32),
        rng.integers(0, 256, (7, 5, 3)).astype(np.uint8),
        rng.integers(0, 256, (7, 5, 3)).astype(np.uint8),
    )
    l1 = XpLayer.blank(7, 5)
    l1.glyph[3, 4] = ord("g")
    img2 = parse_xp(dump_xp(XpImage([l0, l1])))
    assert len(img2.layers) == 2
    for a, b in zip([l0, l1], img2.layers, strict=True):
        assert np.array_equal(a.glyph, b.glyph)
        assert np.array_equal(a.fg, b.fg)
        assert np.array_equal(a.bg, b.bg)
    assert img2.layers[1].is_empty().sum() == 7 * 5 - 1
    assert tuple(img2.layers[1].bg[0, 0]) == TRANSPARENT_BG


def test_legacy_file_without_version():
    body = struct.pack("<iii", 1, 1, 1) + struct.pack("<i6B", 35, 1, 1, 1, 0, 0, 0)
    img = parse_xp(gzip.compress(body))
    assert img.layers[0].glyph[0, 0] == 35


@pytest.mark.parametrize(
    "raw",
    [
        b"not gzip",
        gzip.compress(b"\x00"),
        gzip.compress(struct.pack("<iiii", -1, 1, 5, 5)),  # missing cells
        gzip.compress(struct.pack("<ii", -1, 50)),  # silly layer count
    ],
)
def test_corrupt_files_rejected(raw):
    with pytest.raises(XpFormatError):
        parse_xp(raw)


def test_cp437_mapping():
    assert unicode_to_cp437("♣") == 5
    assert unicode_to_cp437("≈") == 247
    assert cp437_to_unicode(np.array([5, 35]))[0] == ord("♣")
    with pytest.raises(XpFormatError):
        unicode_to_cp437("€")
