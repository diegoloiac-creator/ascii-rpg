"""Actions: the only way entities change the world during play.

`perform()` either returns an ActionResult (cost > 0 means a turn was spent)
or raises Impossible with a player-facing reason (no turn spent).
"""

from __future__ import annotations

from dataclasses import dataclass

from asciirpg.game import combat, inventory
from asciirpg.game import messages as M
from asciirpg.game.components import (
    Blocker,
    Door,
    Equippable,
    Fighter,
    Item,
    Npc,
    Position,
    Renderable,
    Wallet,
)
from asciirpg.game.entity import Entity
from asciirpg.game.world import Game

TURN_COST = 100


class Impossible(Exception):
    """Action could not be performed; message is shown to the player."""


@dataclass
class ActionResult:
    cost: int = TURN_COST


FREE = ActionResult(0)


class Action:
    def __init__(self, actor: Entity) -> None:
        self.actor = actor

    def perform(self, game: Game) -> ActionResult:
        raise NotImplementedError


class Wait(Action):
    def perform(self, game: Game) -> ActionResult:
        return ActionResult()


# ---------------------------------------------------------------------- movement


class Directional(Action):
    def __init__(self, actor: Entity, dx: int, dy: int) -> None:
        super().__init__(actor)
        self.dx, self.dy = dx, dy

    @property
    def dest(self) -> tuple[int, int]:
        p = self.actor[Position]
        return p.x + self.dx, p.y + self.dy


class Move(Directional):
    def perform(self, game: Game) -> ActionResult:
        x, y = self.dest
        gmap = game.map
        if not gmap.in_bounds(x, y) or not gmap.walkable[x, y]:
            raise Impossible("That way is blocked.")
        if gmap.blocker_at(x, y):
            raise Impossible("Something is in the way.")
        pos = self.actor[Position]
        pos.x, pos.y = x, y
        return ActionResult()


class Bump(Directional):
    """Context-sensitive move: attack, talk, open door, or walk."""

    def perform(self, game: Game) -> ActionResult:
        x, y = self.dest
        target = game.map.blocker_at(x, y)
        if target is not None:
            if target.has(Fighter):
                return Melee(self.actor, self.dx, self.dy).perform(game)
            if target.has(Npc):
                return Talk(self.actor, target).perform(game)
            if target.has(Door):
                return OpenDoor(self.actor, target).perform(game)
        result = Move(self.actor, self.dx, self.dy).perform(game)
        if self.actor is game.player:
            self._after_player_step(game)
        return result

    def _after_player_step(self, game: Game) -> None:
        from asciirpg.game import travel

        x, y = self.actor[Position].xy
        if ex := travel.exit_at(game.map, x, y):
            travel.take_exit(game, ex)
            return
        travel.fire_triggers(game, x, y)
        items = game.map.items_at(x, y)
        if len(items) == 1:
            game.log.add(f"You see {_name(items[0])} here.", M.GREY)
        elif items:
            game.log.add(f"You see {len(items)} items here.", M.GREY)


# ---------------------------------------------------------------------- combat


class Melee(Directional):
    def perform(self, game: Game) -> ActionResult:
        target = game.map.fighter_at(*self.dest)
        if target is None:
            raise Impossible("Nothing to attack there.")
        attack(game, self.actor, target)
        return ActionResult()


def attack(game: Game, attacker: Entity, target: Entity) -> None:
    from asciirpg.game import death

    out = combat.resolve_attack(combat.stats(attacker), combat.stats(target), game.rng)
    player_attacks = attacker is game.player
    color = M.COMBAT_PLAYER if player_attacks else M.COMBAT_ENEMY
    a = "You" if player_attacks else f"The {attacker.name}"
    t = "you" if target is game.player else f"the {target.name}"
    if not out.hit:
        game.log.add(f"{a} miss{'' if player_attacks else 'es'} {t}.", M.GREY)
        return
    game.log.add(f"{a} hit{'' if player_attacks else 's'} {t} for {out.damage}.", color)
    f = target[Fighter]
    f.hp -= out.damage
    if f.hp <= 0:
        death.kill(game, target, attacker)


# ---------------------------------------------------------------------- world interaction


class OpenDoor(Action):
    def __init__(self, actor: Entity, door: Entity) -> None:
        super().__init__(actor)
        self.door = door

    def perform(self, game: Game) -> ActionResult:
        d = self.door[Door]
        is_player = self.actor is game.player
        if d.locked:
            if d.key_item and inventory.count_of(self.actor, d.key_item) > 0:
                d.locked = False
                if is_player:
                    key = game.content.items[d.key_item]["name"] if game.content else d.key_item
                    game.log.add(f"You unlock the {self.door.name} with the {key}.", M.YELLOW)
            else:
                raise Impossible(f"The {self.door.name} is locked.")
        d.open = True
        b = self.door[Blocker]
        b.blocks_move = b.blocks_sight = False
        self.door[Renderable].glyph = d.open_glyph
        return ActionResult()


class Talk(Action):
    def __init__(self, actor: Entity, npc: Entity) -> None:
        super().__init__(actor)
        self.npc = npc

    def perform(self, game: Game) -> ActionResult:
        npc = self.npc[Npc]
        if npc.dialogue:
            game.ui_requests.append(("dialogue", self.npc.uid))
        elif npc.shop:
            game.ui_requests.append(("shop", npc.shop))
        else:
            game.log.add(f"{self.npc.name} has nothing to say.", M.GREY)
        return FREE


# ---------------------------------------------------------------------- items


def _name(e: Entity) -> str:
    from asciirpg.content.factory import display_name

    return display_name(e)


class Pickup(Action):
    def perform(self, game: Game) -> ActionResult:
        x, y = self.actor[Position].xy
        items = game.map.items_at(x, y)
        if not items:
            raise Impossible("There is nothing here to pick up.")
        for item in items:
            it = item[Item]
            if it.gold:
                self.actor[Wallet].gold += it.gold
                game.map.remove(item)
                game.log.add(f"You pick up {it.gold} gold.", M.YELLOW)
                continue
            name = _name(item)
            item.remove(Position)
            if not inventory.add_item(self.actor, item):
                item.add(Position(x, y))
                raise Impossible("Your pack is full.")
            game.map.remove(item)
            game.log.add(f"You pick up {name}.", M.PICKUP)
        return ActionResult()


class Drop(Action):
    def __init__(self, actor: Entity, item: Entity) -> None:
        super().__init__(actor)
        self.item = item

    def perform(self, game: Game) -> ActionResult:
        dropped = inventory.remove_item(self.actor, self.item)
        if dropped is not self.item:  # split from a stack
            dropped.uid = game.world.new_uid(dropped.template or "item")
        dropped.add(Position(*self.actor[Position].xy))
        game.map.add(dropped)
        game.log.add(f"You drop {_name(dropped)}.", M.GREY)
        return ActionResult()


class ToggleEquip(Action):
    def __init__(self, actor: Entity, item: Entity) -> None:
        super().__init__(actor)
        self.item = item

    def perform(self, game: Game) -> ActionResult:
        if not self.item.has(Equippable):
            raise Impossible(f"You can't equip the {self.item.name}.")
        if inventory.is_equipped(self.actor, self.item):
            inventory.unequip(self.actor, self.item)
            game.log.add(f"You remove the {self.item.name}.")
        else:
            prev = inventory.equip(self.actor, self.item)
            if prev:
                game.log.add(f"You remove the {prev.name}.")
            game.log.add(f"You equip the {self.item.name}.")
        _clamp_hp(self.actor)
        return ActionResult()


def _clamp_hp(e: Entity) -> None:
    f = e.get(Fighter)
    if f:
        f.hp = min(f.hp, combat.stats(e).max_hp)


class UseItem(Action):
    """Use a consumable. `target_xy` is required for items with a `target` spec."""

    def __init__(self, actor: Entity, item: Entity, target_xy: tuple[int, int] | None = None) -> None:
        super().__init__(actor)
        self.item = item
        self.target_xy = target_xy

    def perform(self, game: Game) -> ActionResult:
        from asciirpg.content import script

        it = self.item[Item]
        if self.item.has(Equippable):
            return ToggleEquip(self.actor, self.item).perform(game)
        if not it.use:
            raise Impossible(f"You can't use the {self.item.name}.")

        target = None
        if it.target is not None:
            if self.target_xy is None:
                raise Impossible("You need a target.")
            tx, ty = self.target_xy
            px, py = self.actor[Position].xy
            if not game.map.visible[tx, ty]:
                raise Impossible("You can't see that spot.")
            if max(abs(tx - px), abs(ty - py)) > int(it.target.get("range", 8)):
                raise Impossible("That is out of range.")
            target = game.map.fighter_at(tx, ty)
            if target is None or target is self.actor:
                raise Impossible("There is no target there.")
        elif any("heal" in eff for eff in it.use):
            f = self.actor[Fighter]
            if f.hp >= combat.stats(self.actor).max_hp:
                raise Impossible("You are already at full health.")

        game.log.add(f"You {it.verb} the {self.item.name}.")
        script.apply(it.use, game, target=target, source=self.item.name)
        if it.consumable:
            inventory.remove_item(self.actor, self.item, 1)
        return ActionResult()
