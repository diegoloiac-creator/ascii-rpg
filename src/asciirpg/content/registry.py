"""Loads and validates everything under data/.

Templates stay as plain dicts (straight from YAML); `validate()` checks that
cross-references (items in shops, dialogue ids, map exits...) resolve, so
typos fail at startup with a readable message rather than mid-game.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from asciirpg import paths

TEMPLATE_KINDS = ("monsters", "items", "npcs", "features")


class ContentError(Exception):
    pass


def parse_color(value: Any, where: str = "") -> tuple[int, int, int]:
    if isinstance(value, str) and value.startswith("#") and len(value) == 7:
        try:
            return tuple(int(value[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]
        except ValueError:
            pass
    if isinstance(value, (list, tuple)) and len(value) == 3 and all(isinstance(c, int) for c in value):
        return tuple(max(0, min(255, c)) for c in value)  # type: ignore[return-value]
    raise ContentError(f"{where}: bad colour {value!r} (use [r, g, b] or '#rrggbb')")


def color_key(ch: str, fg: tuple[int, int, int] | None = None) -> str:
    return ch if fg is None else f"{ch}#{fg[0]:02x}{fg[1]:02x}{fg[2]:02x}"


def _load_yaml(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except FileNotFoundError:
        raise ContentError(f"missing file: {path}") from None
    except yaml.YAMLError as exc:
        raise ContentError(f"{path}: invalid YAML: {exc}") from None


@dataclass
class Content:
    root: Path
    monsters: dict[str, dict] = field(default_factory=dict)
    items: dict[str, dict] = field(default_factory=dict)
    npcs: dict[str, dict] = field(default_factory=dict)
    features: dict[str, dict] = field(default_factory=dict)
    tiles: dict[str, dict] = field(default_factory=dict)
    terrain_legend: dict[str, dict] = field(default_factory=dict)  # key -> {tile, spawn?}
    spawn_legend: dict[str, str] = field(default_factory=dict)
    quests: dict[str, dict] = field(default_factory=dict)
    shops: dict[str, dict] = field(default_factory=dict)
    progression: dict[str, Any] = field(default_factory=dict)
    maps: dict[str, dict] = field(default_factory=dict)
    dialogues: dict[str, dict] = field(default_factory=dict)
    spells: dict[str, dict] = field(default_factory=dict)
    texts: dict[str, dict] = field(default_factory=dict)  # id -> {title, body}

    # ------------------------------------------------------------------ lookup
    def template(self, tid: str) -> tuple[str, dict]:
        for kind in TEMPLATE_KINDS:
            table = getattr(self, kind)
            if tid in table:
                return kind, table[tid]
        raise ContentError(f"unknown template id {tid!r}")

    def has_template(self, tid: str) -> bool:
        return any(tid in getattr(self, k) for k in TEMPLATE_KINDS)

    def map_path(self, map_id: str) -> Path:
        return self.root / "maps" / f"{map_id}.xp"

    @property
    def player(self) -> dict[str, Any]:
        return self.progression["player"]


def load_content(root: Path | None = None) -> Content:
    root = Path(root or paths.data_dir())
    defs = root / "defs"
    c = Content(root=root)
    for kind in TEMPLATE_KINDS:
        setattr(c, kind, _load_yaml(defs / f"{kind}.yaml"))
    legend = _load_yaml(defs / "legend.yaml")
    c.tiles = legend.get("tiles", {})
    for key, val in legend.get("terrain", {}).items():
        c.terrain_legend[str(key)] = {"tile": val} if isinstance(val, str) else dict(val)
    c.spawn_legend = {str(k): v for k, v in legend.get("spawns", {}).items()}
    c.quests = _load_yaml(defs / "quests.yaml")
    c.shops = _load_yaml(defs / "shops.yaml")
    c.progression = _load_yaml(defs / "progression.yaml")
    c.spells = _load_yaml(defs / "spells.yaml")
    c.texts = _load_yaml(defs / "texts.yaml")
    for p in sorted((root / "maps").glob("*.yaml")):
        c.maps[p.stem] = _load_yaml(p)
    for p in sorted((root / "dialogue").glob("*.yaml")):
        c.dialogues[p.stem] = _load_yaml(p)
    validate(c)
    return c


# ---------------------------------------------------------------------- checks


def validate(c: Content) -> None:
    from asciirpg.content import script

    errors: list[str] = []

    def err(msg: str) -> None:
        errors.append(msg)

    seen: dict[str, str] = {}
    for kind in TEMPLATE_KINDS:
        for tid, t in getattr(c, kind).items():
            if tid in seen:
                err(f"template id {tid!r} defined in both {seen[tid]} and {kind}")
            seen[tid] = kind
            where = f"{kind}.{tid}"
            if not isinstance(t, dict):
                err(f"{where}: must be a mapping")
                continue
            for req in ("name", "glyph"):
                if req not in t:
                    err(f"{where}: missing '{req}'")
            if len(str(t.get("glyph", "?"))) != 1:
                err(f"{where}: glyph must be one character")
            try:
                parse_color(t.get("color", [255, 255, 255]), where)
            except ContentError as e:
                err(str(e))
            if kind == "monsters":
                for req in ("hp", "power"):
                    if req not in t:
                        err(f"{where}: missing '{req}'")
                for d in t.get("drops", []):
                    if d.get("item") not in c.items:
                        err(f"{where}: drop references unknown item {d.get('item')!r}")
                errors.extend(
                    f"{where}.on_death: {e}" for e in script.check_effects(t.get("on_death", []), c)
                )
            if kind == "items":
                errors.extend(f"{where}.use: {e}" for e in script.check_effects(t.get("use", []), c))
                if "equip" in t:
                    import dataclasses

                    from asciirpg.game.components import Equippable

                    if t["equip"].get("slot") not in ("weapon", "armor", "ring"):
                        err(f"{where}: equip.slot must be weapon, armor or ring")
                    allowed = {f.name for f in dataclasses.fields(Equippable)}
                    for k in t["equip"]:
                        if k not in allowed:
                            err(f"{where}: equip has unknown bonus {k!r} (allowed: {sorted(allowed)})")
            if kind == "npcs":
                if t.get("dialogue") and t["dialogue"] not in c.dialogues:
                    err(f"{where}: unknown dialogue {t['dialogue']!r}")
                if t.get("shop") and t["shop"] not in c.shops:
                    err(f"{where}: unknown shop {t['shop']!r}")
            if kind == "features" and t.get("key") and t["key"] not in c.items:
                err(f"{where}: key item {t['key']!r} not in items")

    for key, entry in c.terrain_legend.items():
        if entry.get("tile") not in c.tiles:
            err(f"legend.terrain[{key!r}]: unknown tile {entry.get('tile')!r}")
        if entry.get("spawn") and not c.has_template(entry["spawn"]):
            err(f"legend.terrain[{key!r}]: unknown template {entry['spawn']!r}")
    for key, tid in c.spawn_legend.items():
        if not c.has_template(tid):
            err(f"legend.spawns[{key!r}]: unknown template {tid!r}")

    for sid, shop in c.shops.items():
        for it in shop.get("stock", []):
            if it not in c.items:
                err(f"shops.{sid}: unknown item {it!r}")

    for qid, q in c.quests.items():
        errors.extend(
            f"quests.{qid}.complete_if: {e}" for e in script.check_conditions(q.get("complete_if", []), c)
        )
        for it in q.get("rewards", {}).get("items", []):
            if it not in c.items:
                err(f"quests.{qid}: reward item {it!r} unknown")

    exit_ids = {mid: {e.get("id") for e in m.get("exits", [])} for mid, m in c.maps.items()}
    for mid, m in c.maps.items():
        if not c.map_path(mid).exists():
            err(f"maps/{mid}.yaml has no matching {mid}.xp (run tools/gen_placeholder_maps.py)")
        for e in m.get("exits", []):
            if e.get("to") not in c.maps:
                err(f"maps/{mid}: exit {e.get('id')!r} leads to unknown map {e.get('to')!r}")
            elif e.get("arrive") not in exit_ids[e["to"]]:
                err(
                    f"maps/{mid}: exit {e.get('id')!r} arrives at unknown exit "
                    f"{e.get('arrive')!r} in {e['to']}"
                )
            if not ("at" in e or "marker" in e):
                err(f"maps/{mid}: exit {e.get('id')!r} needs 'at' or 'marker'")
        for key, tid in (m.get("legend") or {}).items():
            if not c.has_template(tid):
                err(f"maps/{mid}: legend[{key!r}] unknown template {tid!r}")

    for did, d in c.dialogues.items():
        nodes = d.get("nodes", {})
        if d.get("start") not in nodes:
            err(f"dialogue/{did}: start node {d.get('start')!r} missing")
        for nid, node in nodes.items():
            where = f"dialogue/{did}.{nid}"
            errors.extend(f"{where}.do: {e}" for e in script.check_effects(node.get("do", []), c))
            for b in node.get("branch", []):
                if b.get("goto") not in nodes:
                    err(f"{where}: branch goto {b.get('goto')!r} missing")
                errors.extend(f"{where}.branch: {e}" for e in script.check_conditions(b.get("if", []), c))
            for ch in node.get("choices", []):
                if ch.get("goto", "end") != "end" and ch.get("goto") not in nodes:
                    err(f"{where}: choice goto {ch.get('goto')!r} missing")
                errors.extend(f"{where}.choice: {e}" for e in script.check_conditions(ch.get("if", []), c))
                errors.extend(f"{where}.choice: {e}" for e in script.check_effects(ch.get("do", []), c))

    for sid, sp in c.spells.items():
        where = f"spells.{sid}"
        if "name" not in sp:
            err(f"{where}: missing 'name'")
        if not isinstance(sp.get("mp", 0), int):
            err(f"{where}: mp must be an integer")
        errors.extend(f"{where}.effects: {e}" for e in script.check_effects(sp.get("effects", []), c))
    for tid, t in c.texts.items():
        if not isinstance(t, dict) or "body" not in t:
            err(f"texts.{tid}: needs a 'body'")

    for mid, m in c.maps.items():
        for t in m.get("triggers", []) or []:
            where = f"maps/{mid} trigger {t.get('id')!r}"
            if not t.get("id"):
                err(f"maps/{mid}: every trigger needs an 'id'")
            if not ("at" in t or "marker" in t):
                err(f"{where}: needs 'at' or 'marker'")
            errors.extend(f"{where}: {e}" for e in script.check_conditions(t.get("if", []), c))
            errors.extend(f"{where}: {e}" for e in script.check_effects(t.get("do", []), c))

    p = c.progression.get("player", {})
    from asciirpg.game.components import ATTRIBUTES

    for k in p.get("attributes") or {}:
        if k not in ATTRIBUTES:
            err(f"progression.player.attributes: unknown attribute {k!r}")
    errors.extend(f"progression.player.on_start: {e}" for e in script.check_effects(p.get("on_start", []), c))
    for sid in p.get("spells", []) or []:
        if sid not in c.spells:
            err(f"progression.player.spells: unknown spell {sid!r}")
    if p.get("start_map") not in c.maps:
        err(f"progression.player.start_map {p.get('start_map')!r} is not a map")
    for it in p.get("items", []):
        if it not in c.items:
            err(f"progression.player.items: unknown item {it!r}")

    if errors:
        raise ContentError("Content errors:\n  - " + "\n  - ".join(errors))
