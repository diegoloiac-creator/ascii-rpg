"""Save/load the whole World to JSON.

What is saved: player, flags, quests, log, turn, RNG state, and for every
*visited* map its explored mask + entities. Terrain is NOT saved: it is rebuilt
from the .xp on load, so maps can be redrawn without invalidating saves.
Exit entities are rebuilt from the map YAML too.
"""

from __future__ import annotations

import base64
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from asciirpg import paths
from asciirpg.content.registry import Content
from asciirpg.game.components import Exit, Level, Position
from asciirpg.game.entity import entity_from_dict, entity_to_dict
from asciirpg.game.messages import MessageLog
from asciirpg.game.world import PLAYER_UID, Game, QuestState, World

SAVE_VERSION = 1
SLOTS = ("autosave", "slot1", "slot2", "slot3")


class SaveError(Exception):
    pass


# ---------------------------------------------------------------- encoding helpers


def pack_bools(arr: np.ndarray) -> dict[str, Any]:
    return {
        "shape": list(arr.shape),
        "bits": base64.b64encode(np.packbits(arr.astype(bool).ravel())).decode("ascii"),
    }


def unpack_bools(d: dict[str, Any]) -> np.ndarray:
    shape = tuple(d["shape"])
    raw = np.frombuffer(base64.b64decode(d["bits"]), dtype=np.uint8)
    return np.unpackbits(raw, count=int(np.prod(shape))).astype(bool).reshape(shape)


def _rng_state(world: World) -> list:
    version, internal, gauss = world.rng.getstate()
    return [version, list(internal), gauss]


def _set_rng_state(world: World, state: list) -> None:
    world.rng.setstate((state[0], tuple(state[1]), state[2]))


# ---------------------------------------------------------------- world <-> dict


def world_to_dict(world: World) -> dict[str, Any]:
    maps = {}
    for mid, gmap in world.maps.items():
        maps[mid] = {
            "explored": pack_bools(gmap.explored),
            "entities": [
                entity_to_dict(e) for e in gmap.entities.values() if e.uid != PLAYER_UID and not e.has(Exit)
            ],
        }
    lv = world.player.get(Level)
    return {
        "version": SAVE_VERSION,
        "meta": {
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "map": world.map.name,
            "level": lv.level if lv else 1,
            "turn": world.turn,
        },
        "current_map": world.current_map,
        "turn": world.turn,
        "next_id": world.next_id,
        "rng": _rng_state(world),
        "player": entity_to_dict(world.player),
        "flags": world.flags,
        "quests": {qid: {"status": q.status, "stage": q.stage} for qid, q in world.quests.items()},
        "log": world.log.to_list(),
        "maps": maps,
    }


def migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Upgrade older save dicts in place. Add a step here whenever SAVE_VERSION changes."""
    v = data.get("version")
    if v is None or v > SAVE_VERSION:
        raise SaveError(f"unsupported save version {v!r}")
    # e.g. if v == 1: ...; data["version"] = 2
    return data


def world_from_dict(data: dict[str, Any], content: Content) -> World:
    from asciirpg.content.maploader import build_map
    from asciirpg.game.travel import nearest_free

    data = migrate(data)
    player = entity_from_dict(data["player"])
    world = World(
        player=player,
        current_map=data["current_map"],
        flags=dict(data.get("flags", {})),
        quests={qid: QuestState(**q) for qid, q in data.get("quests", {}).items()},
        log=MessageLog.from_list(data.get("log", [])),
        turn=int(data.get("turn", 0)),
        next_id=int(data.get("next_id", 1)),
    )
    _set_rng_state(world, data["rng"])

    for mid, mdata in data["maps"].items():
        if mid not in content.maps:
            raise SaveError(f"save refers to map {mid!r} which no longer exists")
        gmap = build_map(content, mid)
        exits = {uid: e for uid, e in gmap.entities.items() if e.has(Exit)}
        gmap.entities = dict(exits)
        explored = unpack_bools(mdata["explored"])
        if explored.shape == gmap.explored.shape:
            gmap.explored = explored  # else: map was resized; forget exploration
        for ed in mdata["entities"]:
            e = entity_from_dict(ed)
            p = e.get(Position)
            if p and (not gmap.in_bounds(p.x, p.y) or not gmap.walkable[p.x, p.y]):
                p.x, p.y = nearest_free(
                    gmap, min(max(p.x, 0), gmap.width - 1), min(max(p.y, 0), gmap.height - 1)
                )
            gmap.add(e)
        world.maps[mid] = gmap

    if world.current_map not in world.maps:
        raise SaveError("save is missing its current map")
    gmap = world.map
    p = player[Position]
    if not gmap.in_bounds(p.x, p.y) or not gmap.walkable[p.x, p.y]:
        p.x, p.y = nearest_free(gmap, min(p.x, gmap.width - 1), min(p.y, gmap.height - 1))
    gmap.add(player)
    return world


# ---------------------------------------------------------------- files / slots


def slot_path(slot: str) -> Path:
    if slot not in SLOTS:
        raise SaveError(f"unknown slot {slot!r}")
    return paths.save_dir() / f"{slot}.json"


def save_game(game: Game, slot: str) -> Path:
    path = slot_path(slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(world_to_dict(game.world), separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)  # atomic: never leaves a half-written save
    return path


def load_game(content: Content, slot: str) -> Game:
    path = slot_path(slot)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SaveError(f"no save in {slot}") from None
    except json.JSONDecodeError as exc:
        raise SaveError(f"{path.name} is corrupt: {exc}") from None
    try:
        world = world_from_dict(data, content)
    except (KeyError, TypeError, ValueError) as exc:
        raise SaveError(f"{path.name} could not be loaded: {exc}") from exc
    return Game(world, content)


def read_meta(slot: str) -> dict[str, Any] | None:
    try:
        data = json.loads(slot_path(slot).read_text(encoding="utf-8"))
        return data.get("meta", {})
    except (OSError, json.JSONDecodeError):
        return None


def list_saves() -> dict[str, dict[str, Any] | None]:
    return {slot: read_meta(slot) for slot in SLOTS}


def latest_slot() -> str | None:
    best: tuple[str, str] | None = None
    for slot, meta in list_saves().items():
        if meta and (best is None or meta.get("saved_at", "") > best[0]):
            best = (meta.get("saved_at", ""), slot)
    return best[1] if best else None
