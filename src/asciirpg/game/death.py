"""What happens when something reaches 0 HP."""

from __future__ import annotations

from asciirpg.game import messages as M
from asciirpg.game.components import (
    AI,
    Actor,
    Blocker,
    Corpse,
    Fighter,
    OnDeath,
    Position,
    Renderable,
    RenderOrder,
)
from asciirpg.game.entity import Entity
from asciirpg.game.world import Game


def kill(game: Game, victim: Entity, killer: Entity | None = None) -> None:
    victim[Fighter].hp = 0
    if victim is game.player:
        game.log.add("You die...", M.DEATH)
        r = victim[Renderable]
        r.glyph, r.fg = "%", (160, 0, 0)
        return

    game.log.add(f"The {victim.name} dies!", M.ORANGE)
    xp = victim[Fighter].xp_reward
    od = victim.get(OnDeath)

    # Turn into a corpse (keeps its uid so saves remember it).
    for kind in (AI, Actor, Blocker, Fighter, OnDeath):
        victim.remove(kind)
    r = victim[Renderable]
    r.glyph, r.order = "%", RenderOrder.CORPSE
    r.fg = tuple(max(40, c // 2) for c in r.fg)
    victim.name = f"remains of {victim.name}"
    victim.add(Corpse())

    if od:
        drop_loot(game, victim, od)
        from asciirpg.content import script

        script.apply(od.effects, game, target=victim)
    if xp:
        from asciirpg.game import progression

        game.log.add(f"You gain {xp} XP.", (150, 150, 220))
        progression.give_xp(game, game.player, xp)


def drop_loot(game: Game, at: Entity, od: OnDeath) -> None:
    from asciirpg.content import factory

    x, y = at[Position].xy
    rng = game.rng
    for d in od.drops:
        if rng.random() < float(d.get("chance", 1.0)):
            item = factory.create_item(game, d["item"], int(d.get("count", 1)))
            game.map.add(item.add(Position(x, y)))
    if od.gold:
        amount = rng.randint(int(od.gold[0]), int(od.gold[-1]))
        if amount > 0:
            pile = factory.create_item(game, "gold_pile")
            from asciirpg.game.components import Item

            pile[Item].gold = amount
            game.map.add(pile.add(Position(x, y)))
