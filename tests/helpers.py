"""Small world builders for logic tests."""

from __future__ import annotations

from asciirpg.content import factory
from asciirpg.content.registry import Content, load_content
from asciirpg.game.components import Position
from asciirpg.game.entity import Entity
from asciirpg.game.gamemap import map_from_ascii
from asciirpg.game.world import PLAYER_UID, Game, World

_CONTENT: Content | None = None


def content() -> Content:
    global _CONTENT
    if _CONTENT is None:
        _CONTENT = load_content()
    return _CONTENT


def arena(lines: list[str] | None = None, seed: int = 1) -> Game:
    """A lit test map ('#' walls) with the real content db and a fresh player at (1,1)."""
    lines = lines or ["##########", "#........#", "#........#", "#........#", "##########"]
    gmap = map_from_ascii("arena", lines)
    world = World(player=Entity(PLAYER_UID, "?"), current_map="arena", maps={"arena": gmap})
    world.rng.seed(seed)
    game = Game(world, content())
    world.player = factory.make_player(game)
    world.player[Position].x, world.player[Position].y = 1, 1
    gmap.add(world.player)
    gmap.update_fov(1, 1)
    return game


def spawn(game: Game, tid: str, x: int, y: int) -> Entity:
    return game.map.add(factory.create(game.content, tid, f"t:{tid}@{x},{y}", (x, y)))
