"""Moving the player between maps. Visited maps stay in world.maps, so their
state (dead monsters, open doors, looted items) persists."""

from __future__ import annotations

from asciirpg.game import messages as M
from asciirpg.game.components import Exit, Position
from asciirpg.game.entity import Entity
from asciirpg.game.gamemap import GameMap
from asciirpg.game.world import Game


def get_map(game: Game, map_id: str) -> GameMap:
    world = game.world
    if map_id not in world.maps:
        from asciirpg.content.maploader import build_map

        world.maps[map_id] = build_map(game.content, map_id)
    return world.maps[map_id]


def nearest_free(gmap: GameMap, x: int, y: int, ignore: Entity | None = None) -> tuple[int, int]:
    """Closest walkable, unoccupied cell (ring search). Falls back to (x, y)."""
    for r in range(0, max(gmap.width, gmap.height)):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if max(abs(dx), abs(dy)) != r:
                    continue
                nx, ny = x + dx, y + dy
                if gmap.in_bounds(nx, ny) and gmap.walkable[nx, ny]:
                    b = gmap.blocker_at(nx, ny)
                    if b is None or b is ignore:
                        return nx, ny
    return x, y


def place_player(game: Game, map_id: str, pos: tuple[int, int]) -> None:
    world, player = game.world, game.player
    if world.current_map in world.maps:
        world.map.remove(player)
    gmap = get_map(game, map_id)
    world.current_map = map_id
    x, y = nearest_free(gmap, *pos, ignore=player)
    player[Position].x, player[Position].y = x, y
    gmap.add(player)
    gmap.update_fov(x, y)


def exit_at(gmap: GameMap, x: int, y: int) -> Entity | None:
    for e in gmap.entities_at(x, y):
        if e.has(Exit):
            return e
    return None


def take_exit(game: Game, exit_entity: Entity) -> None:
    ex = exit_entity[Exit]
    target = get_map(game, ex.target_map)
    pos = target.exit_points[ex.arrive]
    place_player(game, ex.target_map, pos)
    game.log.add(f"You enter {target.name}.", M.CYAN)
    game.ui_requests.append(("autosave", None))


def fire_triggers(game: Game, x: int, y: int) -> None:
    """Run map-YAML triggers on (x, y). `once` triggers (default) remember via a flag."""
    from asciirpg.content import script

    gmap = game.map
    for t in gmap.triggers:
        if (t["x"], t["y"]) != (x, y):
            continue
        flag = f"trigger:{gmap.id}:{t['id']}"
        once = t.get("once", True)
        if once and game.world.flags.get(flag):
            continue
        if not script.check(t.get("if"), game):
            continue
        if once:
            game.world.flags[flag] = True
        script.apply(t.get("do"), game, source=gmap.name)
