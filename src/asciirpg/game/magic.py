"""Typed-in spells.

The player can type ANY words. If they name a real spell (data/defs/spells.yaml,
by id, name or alias) it is cast, otherwise nothing happens (turn wasted).
Spells the caster has *read* (Spellbook) are reliable; unknown ones rarely work.

Success chance:
    known:   80% + 5% x (Accuracy - target evasion)      clamped 5..95%
    unknown: 20% + 5% x (Accuracy - target evasion)      clamped 5..35%
Self-targeted spells use 3 (an average evasion) in place of target evasion.
"""

from __future__ import annotations

from typing import Any

from asciirpg.game import combat
from asciirpg.game import messages as M
from asciirpg.game.actions import Action, ActionResult, Impossible
from asciirpg.game.components import Fighter, Mana, Position, Spellbook
from asciirpg.game.entity import Entity
from asciirpg.game.world import Game

KNOWN_BASE = 0.80
UNKNOWN_BASE = 0.20
UNKNOWN_CAP = 0.35
PER_POINT = 0.05
SELF_EVASION = 3


def normalize(words: str) -> str:
    return " ".join(words.lower().split())


def find_spell(spells: dict[str, dict[str, Any]], words: str) -> str | None:
    w = normalize(words)
    if not w:
        return None
    for sid, sp in spells.items():
        names = {sid, normalize(sp.get("name", "")), *(normalize(a) for a in sp.get("aliases", []))}
        if w in names:
            return sid
    return None


def knows(caster: Entity, sid: str) -> bool:
    book = caster.get(Spellbook)
    return bool(book) and sid in book.known


def learn(game: Game, caster: Entity, sid: str, source: str) -> bool:
    book = caster.get(Spellbook)
    if book is None or sid in book.known:
        return False
    book.known[sid] = source
    if caster is game.player:
        name = game.content.spells[sid]["name"] if game.content else sid
        game.log.add(f"You learn the spell {name.upper()}.", M.PURPLE)
        show_tutorial(game, TUTORIAL_TEXT)
    return True


TUTORIAL_TEXT = "tutorial_spells"


def show_tutorial(game: Game, text_id: str) -> None:
    """Queue a tutorial text the first time only (remembered in the save via a flag)."""
    flag = f"tutorial:{text_id}"
    if game.world.flags.get(flag) or not game.content or text_id not in game.content.texts:
        return
    game.world.flags[flag] = True
    game.ui_requests.append(("text", text_id))


def success_chance(known: bool, accuracy: int, target_evasion: int) -> float:
    base, cap = (KNOWN_BASE, combat.MAX_HIT) if known else (UNKNOWN_BASE, UNKNOWN_CAP)
    return max(combat.MIN_HIT, min(cap, base + PER_POINT * (accuracy - target_evasion)))


def chance_against(caster: Entity, sid: str, target: Entity | None) -> float:
    eva = combat.stats(target).evasion if target is not None and target.has(Fighter) else SELF_EVASION
    return success_chance(knows(caster, sid), combat.stats(caster).accuracy, eva)


def is_targeted(spell: dict[str, Any]) -> bool:
    return spell.get("target") is not None


class CastSpell(Action):
    def __init__(self, actor: Entity, words: str, target_xy: tuple[int, int] | None = None) -> None:
        super().__init__(actor)
        self.words = words
        self.target_xy = target_xy

    def perform(self, game: Game) -> ActionResult:
        from asciirpg.content import script

        spells = game.content.spells if game.content else {}
        sid = find_spell(spells, self.words)
        said = normalize(self.words) or "..."
        mana = self.actor.get(Mana)
        if mana is None:
            raise Impossible("You don't know how to cast spells.")
        known = sid is not None and knows(self.actor, sid)
        spell = spells.get(sid) if sid else None

        # Unknown words and unaffordable unknown spells look identical, so
        # guessing doesn't reveal which words are real spells.
        if spell is None or (not known and mana.mp < int(spell.get("mp", 0))):
            game.log.add(f'You intone "{said}"... nothing happens.', M.GREY)
            return ActionResult()
        cost = int(spell.get("mp", 0))
        if mana.mp < cost:
            raise Impossible(f"Not enough mana for {spell['name']} ({cost} MP).")

        target = None
        if is_targeted(spell):
            if self.target_xy is None:
                raise Impossible("You need a target.")
            tx, ty = self.target_xy
            px, py = self.actor[Position].xy
            if not game.map.visible[tx, ty]:
                raise Impossible("You can't see that spot.")
            if max(abs(tx - px), abs(ty - py)) > int(spell["target"].get("range", 6)):
                raise Impossible("That is out of range.")
            target = game.map.fighter_at(tx, ty)
            if target is None or target is self.actor:
                raise Impossible("There is no target there.")

        mana.mp -= cost
        chance = chance_against(self.actor, sid, target)
        if game.rng.random() >= chance:
            if known:
                game.log.add(f"You cast {spell['name']}, but it fizzles.", M.GREY)
            else:
                game.log.add(f'You stumble over the unfamiliar words "{said}". The spell fizzles.', M.GREY)
            return ActionResult()
        if known:
            game.log.add(f"You cast {spell['name']}!", M.PURPLE)
        else:
            game.log.add(f"Somehow the unfamiliar words take shape: {spell['name']}!", M.PURPLE)
        script.apply(spell.get("effects", []), game, target=target)
        return ActionResult()
