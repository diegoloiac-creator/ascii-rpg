"""Turn system.

The player acts; the action's cost is then handed out as energy to every other
actor on the map (scaled by their speed), and each acts while it has >= 100.
With everyone at speed 100 this is plain "player, then each monster once", but
fast/slow monsters only need a different `speed`.
"""

from __future__ import annotations

from asciirpg.game import messages as M
from asciirpg.game.actions import TURN_COST, Action, Impossible
from asciirpg.game.components import Actor, Position
from asciirpg.game.world import Game


def player_act(game: Game, action: Action) -> bool:
    """Perform a player action. Returns True if a turn passed."""
    try:
        result = action.perform(game)
    except Impossible as exc:
        game.log.add(str(exc), M.IMPOSSIBLE)
        return False
    if result.cost <= 0:
        return False
    end_player_turn(game, result.cost)
    return True


def end_player_turn(game: Game, cost: int = TURN_COST) -> None:
    from asciirpg.game import ai, quests

    world = game.world
    refresh_fov(game)  # monsters "see" the player through the player's (symmetric) FOV
    gmap = game.map
    for e in list(gmap.entities.values()):
        if game.player_dead or game.map is not gmap:
            break
        actor = e.get(Actor)
        if e is game.player or actor is None or e.uid not in gmap.entities:
            continue
        actor.energy += cost * actor.speed // 100
        while actor.energy >= TURN_COST and e.uid in gmap.entities and not game.player_dead:
            actor.energy -= TURN_COST
            ai.take_turn(game, e)
    world.turn += 1
    regenerate(game)
    quests.update(game)
    refresh_fov(game)


def regenerate(game: Game) -> None:
    """Slow natural healing. With Attributes: 1 HP every max(2, 10 - Constitution) turns."""
    from asciirpg.game import combat
    from asciirpg.game.components import Fighter, Mana, Regen

    p = game.player
    r, f = p.get(Regen), p.get(Fighter)
    if r is None or f is None or f.hp <= 0:
        return
    st = combat.stats(p)
    every = max(2, 10 - st.constitution) if st.constitution else r.every
    r.counter += 1
    if r.counter >= every:
        r.counter = 0
        f.hp = min(st.max_hp, f.hp + 1)
    m = p.get(Mana)
    if m is not None:
        m.counter += 1
        if m.counter >= m.regen_every:
            m.counter = 0
            m.mp = min(st.max_mp, m.mp + 1)


def refresh_fov(game: Game) -> None:
    game.map.update_fov(*game.player[Position].xy)
