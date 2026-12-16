"""XP and levelling, driven by the hand-tuned table in data/defs/progression.yaml.

Each level-up adds the row's fixed `max_hp` and gives `points` to allocate
among the attributes (Strength, Accuracy, Agility, Constitution, Charm).
"""

from __future__ import annotations

from typing import Any

from asciirpg.game import messages as M
from asciirpg.game.components import ATTRIBUTES, Attributes, Fighter, Level
from asciirpg.game.entity import Entity
from asciirpg.game.world import Game


def level_table(game: Game) -> list[dict[str, Any]]:
    return game.content.progression["levels"] if game.content else []


def xp_band(game: Game, lv: Level) -> tuple[int, int | None]:
    """(total xp at which current level began, total xp for next level or None at cap)."""
    return band(level_table(game), lv.level)


def band(table: list[dict[str, Any]], level: int) -> tuple[int, int | None]:
    cur = 0
    nxt = None
    for row in table:
        if row["level"] == level:
            cur = row["xp"]
        if row["level"] == level + 1:
            nxt = row["xp"]
    return cur, nxt


def apply_xp(table: list[dict[str, Any]], e: Entity, amount: int) -> list[dict[str, Any]]:
    """Add xp and apply every level gained. Returns the table rows that were applied."""
    lv, f = e[Level], e[Fighter]
    lv.xp += amount
    gained = []
    while True:
        _, nxt = band(table, lv.level)
        if nxt is None or lv.xp < nxt:
            break
        row = next(r for r in table if r["level"] == lv.level + 1)
        lv.level += 1
        hp = int(row.get("max_hp", 0))
        f.max_hp += hp
        f.hp += hp  # gained max HP is also restored
        if (a := e.get(Attributes)) is not None:
            a.unspent += int(row.get("points", 0))
        gained.append(row)
    return gained


def give_xp(game: Game, e: Entity, amount: int) -> None:
    if amount <= 0 or not e.has(Level):
        return
    rows = apply_xp(level_table(game), e, amount)
    for row in rows:
        bits = []
        if row.get("max_hp"):
            bits.append(f"+{row['max_hp']} HP")
        if row.get("points"):
            bits.append(f"+{row['points']} stat points")
        game.log.add(f"You reach level {row['level']}! ({', '.join(bits)})", M.LEVEL_UP)
    if rows and e is game.player and e.has(Attributes) and e[Attributes].unspent:
        game.ui_requests.append(("levelup", None))


def spend_point(e: Entity, attribute: str) -> bool:
    a = e[Attributes]
    if attribute not in ATTRIBUTES or a.unspent <= 0:
        return False
    setattr(a, attribute, getattr(a, attribute) + 1)
    a.unspent -= 1
    if attribute == "constitution":  # keep the HP gain usable right away
        from asciirpg.game.combat import HP_PER_CON

        e[Fighter].hp += HP_PER_CON
    return True
