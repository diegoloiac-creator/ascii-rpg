"""All component types. Keep them as plain data: no references to other entities
except by uid string, and only JSON-friendly field types (or nested Entities)."""

from __future__ import annotations

from dataclasses import field
from typing import Any

from asciirpg.game.entity import Entity, component

Color = tuple[int, int, int] | list[int]


class RenderOrder:
    CORPSE = 0
    FEATURE = 1  # doors, chests
    ITEM = 2
    ACTOR = 3


@component
class Position:
    x: int
    y: int

    @property
    def xy(self) -> tuple[int, int]:
        return (self.x, self.y)


@component
class Renderable:
    glyph: str
    fg: Color = (255, 255, 255)
    bg: Color | None = None
    order: int = RenderOrder.ITEM
    remembered: bool = False  # draw in explored-but-not-visible areas (doors, stairs)


@component
class Blocker:
    blocks_move: bool = True
    blocks_sight: bool = False


@component
class Fighter:
    max_hp: int
    hp: int
    power: int
    defense: int = 0
    accuracy: int = 0
    evasion: int = 0
    xp_reward: int = 0


@component
class Actor:
    """Turn scheduling. Every action costs 100 energy; each tick adds `speed`."""

    speed: int = 100
    energy: int = 0


@component
class AI:
    kind: str = "chase"  # chase | idle | wander
    sight: int = 8
    alert: bool = False
    last_seen: list[int] | None = None  # [x, y]


@component
class Inventory:
    items: list[Entity] = field(default_factory=list)
    capacity: int = 26


@component
class Equipment:
    # slot name -> uid of an item that also lives in the Inventory
    slots: dict[str, str | None] = field(
        default_factory=lambda: {"weapon": None, "armor": None, "ring": None}
    )


@component
class Item:
    value: int = 0
    stackable: bool = False
    count: int = 1
    consumable: bool = False
    use: list[dict[str, Any]] = field(default_factory=list)  # effects
    target: dict[str, Any] | None = None  # e.g. {"range": 8, "radius": 0}
    gold: int = 0  # >0: picking it up adds gold instead of an inventory item
    verb: str = "use"  # "You <verb> the <item>." e.g. read, drink


@component
class Equippable:
    slot: str
    # derived-stat bonuses
    power: int = 0
    defense: int = 0
    max_hp: int = 0
    max_mp: int = 0
    evasion: int = 0
    # attribute bonuses (accuracy is both: it feeds hit chance directly)
    strength: int = 0
    accuracy: int = 0
    agility: int = 0
    constitution: int = 0
    charm: int = 0


@component
class Level:
    level: int = 1
    xp: int = 0


@component
class Wallet:
    gold: int = 0


@component
class Npc:
    dialogue: str | None = None
    shop: str | None = None


@component
class Door:
    open: bool = False
    locked: bool = False
    key_item: str | None = None
    closed_glyph: str = "+"
    open_glyph: str = "'"


@component
class Exit:
    target_map: str
    arrive: str  # id of the exit in target map where the player appears


@component
class OnDeath:
    effects: list[dict[str, Any]] = field(default_factory=list)
    drops: list[dict[str, Any]] = field(default_factory=list)  # [{item, chance, count}]
    gold: list[int] | None = None  # [min, max]


@component
class Regen:
    """Recover 1 HP every `every` turns (Rogue-style slow healing)."""

    every: int = 6
    counter: int = 0


ATTRIBUTES = ("strength", "accuracy", "agility", "constitution", "charm")


@component
class Attributes:
    """Player stats. See combat.stats() for how they turn into combat numbers."""

    strength: int = 5
    accuracy: int = 3
    agility: int = 3
    constitution: int = 4
    charm: int = 3
    unspent: int = 0  # points to allocate (level-ups)


@component
class Mana:
    mp: int = 10
    base_max: int = 8  # + 2 per level after the first + constitution // 2
    regen_every: int = 5
    counter: int = 0


@component
class Spellbook:
    # spell id -> where it was read/learned (shown in the UI)
    known: dict[str, str] = field(default_factory=dict)


@component
class Corpse:
    pass
