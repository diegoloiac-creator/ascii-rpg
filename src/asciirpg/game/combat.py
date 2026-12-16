"""Combat math. Pure functions: no world access, RNG passed in."""

from __future__ import annotations

import random
from dataclasses import dataclass

from asciirpg.game.components import ATTRIBUTES, Attributes, Equippable, Fighter, Level, Mana
from asciirpg.game.entity import Entity

BASE_HIT = 0.80
HIT_PER_POINT = 0.05
MIN_HIT, MAX_HIT = 0.05, 0.95
DAMAGE_SPREAD = 0.25  # power +/- 25%


HP_PER_CON = 3
MP_PER_LEVEL = 2


@dataclass(frozen=True)
class Stats:
    max_hp: int
    power: int
    defense: int
    accuracy: int
    evasion: int
    max_mp: int = 0
    strength: int = 0
    agility: int = 0
    constitution: int = 0
    charm: int = 0


def attributes(e: Entity) -> dict[str, int]:
    """Attributes including equipment bonuses (empty for monsters)."""
    from asciirpg.game.inventory import equipped_items

    a = e.get(Attributes)
    if a is None:
        return {}
    out = {k: getattr(a, k) for k in ATTRIBUTES}
    for item in equipped_items(e):
        eq = item[Equippable]
        for k in ATTRIBUTES:
            out[k] += getattr(eq, k)
    return out


def stats(e: Entity) -> Stats:
    """Effective combat numbers.

    Monsters: Fighter values + equipment.
    Player (has Attributes):
        power    = Fighter.power + Strength
        accuracy = Fighter.accuracy + Accuracy
        evasion  = Fighter.evasion + Agility
        max_hp   = Fighter.max_hp + 3 x Constitution
        defense  = Fighter.defense + Constitution // 4
        max_mp   = Mana.base_max + 2 per level above 1 + Constitution // 2
    Equipment bonuses are added on top. Charm only matters for prices/dialogue.
    """
    from asciirpg.game.inventory import equipped_items

    f = e[Fighter]
    mh, pw, df, ac, ev, mm = f.max_hp, f.power, f.defense, f.accuracy, f.evasion, 0
    for item in equipped_items(e):
        eq = item[Equippable]
        mh += eq.max_hp
        pw += eq.power
        df += eq.defense
        ev += eq.evasion
        mm += eq.max_mp
        if not e.has(Attributes):
            ac += eq.accuracy  # for the player it's counted via attributes()
    at = attributes(e)
    if at:
        pw += at["strength"]
        ac += at["accuracy"]
        ev += at["agility"]
        mh += HP_PER_CON * at["constitution"]
        df += at["constitution"] // 4
        mana = e.get(Mana)
        if mana:
            lv = e.get(Level)
            mm += mana.base_max + MP_PER_LEVEL * ((lv.level if lv else 1) - 1) + at["constitution"] // 2
        return Stats(mh, pw, df, ac, ev, mm, at["strength"], at["agility"], at["constitution"], at["charm"])
    return Stats(mh, pw, df, ac, ev, mm)


def hit_chance(accuracy: int, evasion: int) -> float:
    return max(MIN_HIT, min(MAX_HIT, BASE_HIT + HIT_PER_POINT * (accuracy - evasion)))


def damage_range(power: int, defense: int) -> tuple[int, int]:
    lo = round(power * (1 - DAMAGE_SPREAD))
    hi = round(power * (1 + DAMAGE_SPREAD))
    return max(1, lo - defense), max(1, hi - defense)


def roll_damage(power: int, defense: int, rng: random.Random) -> int:
    lo, hi = damage_range(power, defense)
    return rng.randint(lo, hi)


@dataclass(frozen=True)
class AttackOutcome:
    hit: bool
    damage: int


def resolve_attack(attacker: Stats, defender: Stats, rng: random.Random) -> AttackOutcome:
    if rng.random() >= hit_chance(attacker.accuracy, defender.evasion):
        return AttackOutcome(False, 0)
    return AttackOutcome(True, roll_damage(attacker.power, defender.defense, rng))


def heal(e: Entity, amount: int) -> int:
    """Heal up to effective max HP; returns amount actually healed."""
    f = e[Fighter]
    cap = stats(e).max_hp
    before = f.hp
    f.hp = min(cap, f.hp + amount)
    return f.hp - before


def restore_mp(e: Entity, amount: int) -> int:
    m = e.get(Mana)
    if m is None:
        return 0
    before = m.mp
    m.mp = min(stats(e).max_mp, m.mp + amount)
    return m.mp - before
