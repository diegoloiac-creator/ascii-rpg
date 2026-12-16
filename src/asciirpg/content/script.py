"""Tiny data-driven scripting used by dialogue, quests, items and on-death hooks.

A *condition list* is ANDed; each condition is a one-key mapping:
    {flag: name}                 flag is truthy
    {not_flag: name}             flag is missing/falsy
    {flag_is: [name, value]}     flag equals value
    {has_item: id | [id, n]}     player carries >= n (default 1)
    {quest: [id, status]}        status: not_started | active | complete | rewarded
    {gold: n}                    player has >= n gold
    {level: n}                   player level >= n
    {stat: [attribute, n]}       e.g. [charm, 6]: player's attribute (with gear) >= n
    {knows_spell: id}            player has read/learned the spell
    {any: [conditions...]}       at least one holds
    {not: [conditions...]}       the (ANDed) list does not hold

An *effect list* runs in order; each effect is a one-key mapping:
    set_flag: name | [name, value]    clear_flag: name
    give_item: id | [id, n]           take_item: id | [id, n]
    give_gold: n    take_gold: n      give_xp: n
    heal: n          (target, else player)
    damage: n | [lo, hi]  (target, required)
    restore_mp: n
    teach_spell: id                   (player learns it; source = item/NPC name)
    reveal: radius                    (marks tiles around the player as explored)
    show_text: id                     (opens a story text from defs/texts.yaml)
    start_quest: id  complete_quest: id  reward_quest: id
    message: text | [text, colour]
    open_shop: shop_id                (asks the UI to open the shop screen)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asciirpg.game import messages as M

if TYPE_CHECKING:
    from asciirpg.content.registry import Content
    from asciirpg.game.entity import Entity
    from asciirpg.game.world import Game

QUEST_STATUSES = ("not_started", "active", "complete", "rewarded")
CONDITIONS = (
    "flag", "not_flag", "flag_is", "has_item", "quest", "gold", "level", "stat", "knows_spell", "any", "not",
)  # fmt: skip
EFFECTS = (
    "set_flag",
    "clear_flag",
    "give_item",
    "take_item",
    "give_gold",
    "take_gold",
    "give_xp",
    "heal",
    "damage",
    "start_quest",
    "complete_quest",
    "reward_quest",
    "message",
    "open_shop",
    "restore_mp",
    "teach_spell",
    "reveal",
    "show_text",
)


class ScriptError(Exception):
    pass


def _one(entry: Any) -> tuple[str, Any]:
    if not isinstance(entry, dict) or len(entry) != 1:
        raise ScriptError(f"expected a one-key mapping, got {entry!r}")
    return next(iter(entry.items()))


def _id_count(value: Any) -> tuple[str, int]:
    if isinstance(value, list):
        return str(value[0]), int(value[1]) if len(value) > 1 else 1
    return str(value), 1


# ------------------------------------------------------------------ conditions


def check(conditions: list[dict] | None, game: Game) -> bool:
    return all(_check_one(c, game) for c in conditions or [])


def _check_one(cond: dict, game: Game) -> bool:
    from asciirpg.game import inventory
    from asciirpg.game.components import Level, Wallet

    key, val = _one(cond)
    w = game.world
    match key:
        case "flag":
            return bool(w.flags.get(val))
        case "not_flag":
            return not w.flags.get(val)
        case "flag_is":
            return w.flags.get(val[0]) == val[1]
        case "has_item":
            tid, n = _id_count(val)
            return inventory.count_of(game.player, tid) >= n
        case "quest":
            return w.quest_status(val[0]) == val[1]
        case "gold":
            wal = game.player.get(Wallet)
            return bool(wal) and wal.gold >= int(val)
        case "level":
            lv = game.player.get(Level)
            return bool(lv) and lv.level >= int(val)
        case "stat":
            from asciirpg.game.combat import attributes

            return attributes(game.player).get(val[0], 0) >= int(val[1])
        case "knows_spell":
            from asciirpg.game.magic import knows

            return knows(game.player, val)
        case "any":
            return any(_check_one(c, game) for c in val)
        case "not":
            return not check(val, game)
    raise ScriptError(f"unknown condition {key!r}")


# ------------------------------------------------------------------ effects


def apply(effects: list[dict] | None, game: Game, target: Entity | None = None, source: str = "") -> None:
    """Run effects. `target` is the creature hit by a targeted item/spell; `source` names
    whatever triggered them (item, NPC) for messages like "learned from ..."."""
    for eff in effects or []:
        _apply_one(eff, game, target, source)


def _apply_one(eff: dict, game: Game, target: Entity | None, source: str) -> None:
    from asciirpg.content import factory
    from asciirpg.content.registry import parse_color
    from asciirpg.game import combat, inventory, progression, quests
    from asciirpg.game.components import Fighter, Wallet

    key, val = _one(eff)
    w, player, log = game.world, game.player, game.log
    match key:
        case "set_flag":
            name, value = (val[0], val[1]) if isinstance(val, list) else (val, True)
            w.flags[name] = value
        case "clear_flag":
            w.flags.pop(val, None)
        case "give_item":
            tid, n = _id_count(val)
            item = factory.create_item(game, tid, n)
            name = factory.display_name(item)
            if inventory.add_item(player, item):
                log.add(f"You receive {name}.", M.PICKUP)
            else:
                from asciirpg.game.components import Position

                item.add(Position(*player[Position].xy))
                game.map.add(item)
                log.add(f"Your pack is full; {name} falls to the ground.", M.PICKUP)
        case "take_item":
            tid, n = _id_count(val)
            inventory.take_template(player, tid, n)
        case "give_gold":
            player[Wallet].gold += int(val)
            log.add(f"You receive {val} gold.", M.YELLOW)
        case "take_gold":
            player[Wallet].gold = max(0, player[Wallet].gold - int(val))
        case "give_xp":
            log.add(f"You gain {val} experience.", M.LEVEL_UP)
            progression.give_xp(game, player, int(val))
        case "heal":
            who = target or player
            healed = combat.heal(who, int(val))
            if who is player:
                log.add(f"You recover {healed} HP.", M.HEAL)
            else:
                log.add(f"The {who.name} recovers {healed} HP.", M.HEAL)
        case "damage":
            if target is None or not target.has(Fighter):
                raise ScriptError("damage effect needs a target")
            from asciirpg.game import death

            dmg = game.rng.randint(int(val[0]), int(val[1])) if isinstance(val, list) else int(val)
            target[Fighter].hp -= dmg
            log.add(f"The {target.name} takes {dmg} damage!", M.ORANGE)
            if target[Fighter].hp <= 0:
                death.kill(game, target, killer=player)
        case "start_quest":
            quests.start(game, val)
        case "complete_quest":
            quests.complete(game, val)
        case "reward_quest":
            quests.reward(game, val)
        case "message":
            text, col = (val[0], parse_color(val[1])) if isinstance(val, list) else (val, M.INFO)
            log.add(text, col)
        case "open_shop":
            game.ui_requests.append(("shop", val))
        case "restore_mp":
            got = combat.restore_mp(player, int(val))
            log.add(f"You recover {got} MP.", M.CYAN)
        case "teach_spell":
            from asciirpg.game import magic

            if not magic.learn(game, player, val, source or "somewhere"):
                log.add("You already know this spell.", M.GREY)
        case "reveal":
            import numpy as np

            from asciirpg.game.components import Position

            px, py = player[Position].xy
            gmap = game.map
            xs, ys = np.ogrid[: gmap.width, : gmap.height]
            gmap.explored |= ((xs - px) ** 2 + (ys - py) ** 2 <= int(val) ** 2) & (
                gmap.walkable | ~gmap.transparent
            )
            log.add("Pale light washes over the cave walls around you.", M.CYAN)
        case "show_text":
            game.ui_requests.append(("text", val))
        case _:
            raise ScriptError(f"unknown effect {key!r}")


# ------------------------------------------------------------------ static checks


def check_conditions(conditions: Any, content: Content) -> list[str]:
    errs: list[str] = []
    if conditions is None:
        return errs
    if not isinstance(conditions, list):
        return [f"conditions must be a list, got {conditions!r}"]
    for cond in conditions:
        try:
            key, val = _one(cond)
        except ScriptError as e:
            errs.append(str(e))
            continue
        if key not in CONDITIONS:
            errs.append(f"unknown condition {key!r}")
        elif key == "has_item" and _id_count(val)[0] not in content.items:
            errs.append(f"has_item: unknown item {val!r}")
        elif key == "quest":
            if not (isinstance(val, list) and len(val) == 2):
                errs.append(f"quest condition needs [id, status], got {val!r}")
            elif val[0] not in content.quests:
                errs.append(f"unknown quest {val[0]!r}")
            elif val[1] not in QUEST_STATUSES:
                errs.append(f"bad quest status {val[1]!r}")
        elif key == "stat":
            from asciirpg.game.components import ATTRIBUTES

            if not (isinstance(val, list) and len(val) == 2 and val[0] in ATTRIBUTES):
                errs.append(f"stat condition needs [attribute, n] with attribute in {ATTRIBUTES}")
        elif key == "knows_spell" and val not in content.spells:
            errs.append(f"knows_spell: unknown spell {val!r}")
        elif key in ("any", "not"):
            errs.extend(check_conditions(val, content))
    return errs


def check_effects(effects: Any, content: Content) -> list[str]:
    errs: list[str] = []
    if effects is None:
        return errs
    if not isinstance(effects, list):
        return [f"effects must be a list, got {effects!r}"]
    for eff in effects:
        try:
            key, val = _one(eff)
        except ScriptError as e:
            errs.append(str(e))
            continue
        if key not in EFFECTS:
            errs.append(f"unknown effect {key!r}")
        elif key in ("give_item", "take_item") and _id_count(val)[0] not in content.items:
            errs.append(f"{key}: unknown item {val!r}")
        elif key in ("start_quest", "complete_quest", "reward_quest") and val not in content.quests:
            errs.append(f"{key}: unknown quest {val!r}")
        elif key == "open_shop" and val not in content.shops:
            errs.append(f"open_shop: unknown shop {val!r}")
        elif key == "teach_spell" and val not in content.spells:
            errs.append(f"teach_spell: unknown spell {val!r}")
        elif key == "show_text" and val not in content.texts:
            errs.append(f"show_text: unknown text {val!r}")
    return errs
