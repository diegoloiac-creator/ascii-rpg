"""Build a GameMap from data/maps/<id>.xp + <id>.yaml.

Layer 0 = terrain (glyph decides walkable/transparent via legend; painted colours are kept).
Layer 1 = markers: entity spawns (legend `spawns`) or positional markers used by
          the map YAML (`start`, exit `marker`s).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from asciirpg.content import factory
from asciirpg.content.registry import Content, ContentError, color_key
from asciirpg.content.xp_loader import XpFormatError, XpLayer, load_xp
from asciirpg.game.components import Exit, Position
from asciirpg.game.gamemap import GameMap


def spawn_uid(map_id: str, tid: str, x: int, y: int) -> str:
    """Stable id for content-placed entities, so saves can refer to them."""
    return f"{map_id}:{tid}@{x},{y}"


def _cell_keys(layer: XpLayer, uni: np.ndarray, x: int, y: int) -> tuple[str, str]:
    ch = chr(int(uni[x, y]))
    fg = tuple(int(c) for c in layer.fg[x, y])
    return color_key(ch, fg), ch  # specific first


def _lookup(table: dict[str, Any], keys: tuple[str, str]) -> Any:
    for k in keys:
        if k in table:
            return table[k]
    return None


def _marker_matches(key: str, keys: tuple[str, str]) -> bool:
    return key in keys


def find_marker(layers: list[XpLayer], key: str, where: str) -> tuple[int, int]:
    """Unique cell matching `key` ("x" or "x#rrggbb"): layer 1 first, then layer 0."""
    for layer in reversed(layers[:2]):
        uni = layer.unicode()
        hits = [
            (x, y)
            for x, y in zip(*np.nonzero(~layer.is_empty()), strict=True)
            if _marker_matches(key, _cell_keys(layer, uni, x, y))
        ]
        if len(hits) == 1:
            return int(hits[0][0]), int(hits[0][1])
        if len(hits) > 1:
            raise ContentError(f"{where}: marker {key!r} is not unique (found at {hits[:4]})")
    raise ContentError(f"{where}: marker {key!r} not found")


def _resolve_pos(spec: dict, layers: list[XpLayer], where: str) -> tuple[int, int]:
    if "at" in spec:
        x, y = spec["at"]
        return int(x), int(y)
    return find_marker(layers, str(spec["marker"]), where)


def build_map(content: Content, map_id: str) -> GameMap:
    meta = content.maps.get(map_id)
    if meta is None:
        raise ContentError(f"unknown map {map_id!r}")
    path = content.map_path(map_id)
    try:
        img = load_xp(path)
    except (OSError, XpFormatError) as exc:
        raise ContentError(f"{path}: {exc}") from exc
    layers = img.layers
    terrain = layers[0]
    w, h = terrain.width, terrain.height
    uni0 = terrain.unicode()

    walkable = np.zeros((w, h), dtype=bool)
    transparent = np.zeros((w, h), dtype=bool)
    spawns: list[tuple[str, int, int]] = []
    unknown: dict[str, tuple[int, int]] = {}
    for x in range(w):
        for y in range(h):
            keys = _cell_keys(terrain, uni0, x, y)
            entry = _lookup(content.terrain_legend, keys)
            if entry is None:
                if terrain.glyph[x, y] in (0, 32):  # blank cell = solid rock
                    continue
                unknown.setdefault(keys[1], (x, y))
                continue
            tile = content.tiles[entry["tile"]]
            walkable[x, y] = tile["walkable"]
            transparent[x, y] = tile["transparent"]
            if entry.get("spawn"):
                spawns.append((entry["spawn"], x, y))
    if unknown:
        listing = ", ".join(f"{k!r} at {v}" for k, v in unknown.items())
        raise ContentError(f"{path}: terrain glyphs missing from legend.yaml: {listing}")

    bg = terrain.bg.copy()
    bg[np.all(bg == (255, 0, 255), axis=-1)] = 0  # REXPaint transparent -> black

    gmap = GameMap(
        id=map_id,
        name=meta.get("name", map_id),
        walkable=walkable,
        transparent=transparent,
        glyph=uni0,
        fg=terrain.fg.copy(),
        bg=bg,
        dark=bool(meta.get("dark", True)),
        music=meta.get("music"),
    )

    # Positional markers referenced by the YAML are not entity spawns.
    where = f"maps/{map_id}"
    reserved: set[str] = set()
    if start := meta.get("start"):
        gmap.start = _resolve_pos(start, layers, where)
        if "marker" in start:
            reserved.add(str(start["marker"]))
    for ex in meta.get("exits", []):
        x, y = _resolve_pos(ex, layers, f"{where} exit {ex['id']}")
        gmap.exit_points[ex["id"]] = (x, y)
        if "marker" in ex:
            reserved.add(str(ex["marker"]))
        gmap.add(factory_exit(map_id, ex, x, y))

    for trig in meta.get("triggers", []) or []:
        x, y = _resolve_pos(trig, layers, f"{where} trigger {trig['id']}")
        if "marker" in trig:
            reserved.add(str(trig["marker"]))
        gmap.triggers.append({**trig, "x": x, "y": y})

    if len(layers) > 1:
        legend = {**content.spawn_legend, **{str(k): v for k, v in (meta.get("legend") or {}).items()}}
        marks = layers[1]
        uni1 = marks.unicode()
        missing: dict[str, tuple[int, int]] = {}
        for x, y in zip(*np.nonzero(~marks.is_empty()), strict=True):
            x, y = int(x), int(y)
            keys = _cell_keys(marks, uni1, x, y)
            if any(k in reserved for k in keys):
                continue
            tid = _lookup(legend, keys)
            if tid is None:
                missing.setdefault(keys[0], (x, y))
                continue
            spawns.append((tid, x, y))
        if missing:
            listing = ", ".join(f"{k!r} at {v}" for k, v in missing.items())
            raise ContentError(f"{path}: layer-1 markers missing from legend: {listing}")

    for tid, x, y in spawns:
        if not walkable[x, y]:
            raise ContentError(f"{path}: {tid} placed on a non-walkable tile at ({x}, {y})")
        gmap.add(factory.create(content, tid, spawn_uid(map_id, tid, x, y), (x, y)))
    return gmap


def factory_exit(map_id: str, ex: dict, x: int, y: int):
    from asciirpg.game.entity import Entity

    return Entity(uid=f"{map_id}:exit:{ex['id']}", name=f"way to {ex['to']}").add(
        Position(x, y), Exit(target_map=ex["to"], arrive=ex["arrive"])
    )
