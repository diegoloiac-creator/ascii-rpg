"""Monster AI.

chase: once it sees the player (symmetric FOV, within `sight`) it pursues them via
       tcod pathfinding, remembers the last seen position, and attacks when adjacent.
wander: like chase, but shuffles around randomly while it hasn't noticed the player.
idle:   never moves; still attacks if the player stands next to it.
"""

from __future__ import annotations

import contextlib

import numpy as np
import tcod.path

from asciirpg.game import actions
from asciirpg.game.components import AI, Door, Position
from asciirpg.game.entity import Entity
from asciirpg.game.gamemap import GameMap
from asciirpg.game.world import Game


def chebyshev(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def path_to(gmap: GameMap, mover: Entity, target: tuple[int, int]) -> list[tuple[int, int]]:
    cost = gmap.path_cost(ignore=mover)
    tx, ty = target
    if gmap.in_bounds(tx, ty) and gmap.walkable[tx, ty]:
        cost[tx, ty] = max(1, int(cost[tx, ty]))  # target may be occupied (it's the player)
    graph = tcod.path.SimpleGraph(cost=cost.astype(np.int32), cardinal=2, diagonal=3)
    pf = tcod.path.Pathfinder(graph)
    pf.add_root(mover[Position].xy)
    return [(int(x), int(y)) for x, y in pf.path_to(target)[1:].tolist()]


def take_turn(game: Game, e: Entity) -> None:
    with contextlib.suppress(actions.Impossible):  # monsters just lose the turn
        _take_turn(game, e)


def _take_turn(game: Game, e: Entity) -> None:
    ai = e[AI]
    gmap = game.map
    me = e[Position].xy
    pp = game.player[Position].xy
    dist = chebyshev(me, pp)
    sees = bool(gmap.visible[me]) and dist <= ai.sight and not game.player_dead

    if sees:
        ai.alert = True
        ai.last_seen = list(pp)
    if sees and dist == 1:
        actions.Melee(e, pp[0] - me[0], pp[1] - me[1]).perform(game)
        return
    if ai.kind == "idle":
        return

    if ai.alert and ai.last_seen:
        goal = (ai.last_seen[0], ai.last_seen[1])
        if goal == me:
            ai.alert, ai.last_seen = False, None  # lost the trail
            return
        path = path_to(gmap, e, goal)
        if path:
            step_toward(game, e, path[0])
        return

    if ai.kind == "wander" and game.rng.random() < 0.5:
        dx, dy = game.rng.choice([(-1, 0), (1, 0), (0, -1), (0, 1)])
        if gmap.is_passable(me[0] + dx, me[1] + dy):
            actions.Move(e, dx, dy).perform(game)


def step_toward(game: Game, e: Entity, step: tuple[int, int]) -> None:
    x, y = e[Position].xy
    dx, dy = step[0] - x, step[1] - y
    blocker = game.map.blocker_at(*step)
    if blocker is not None and blocker.has(Door):
        actions.OpenDoor(e, blocker).perform(game)
    elif blocker is None:
        actions.Move(e, dx, dy).perform(game)
