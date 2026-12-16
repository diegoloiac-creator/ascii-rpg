"""Build a fresh world from content."""

from __future__ import annotations

from asciirpg.content import factory
from asciirpg.content.registry import Content
from asciirpg.game import travel
from asciirpg.game.entity import Entity
from asciirpg.game.world import PLAYER_UID, Game, World


def new_game(content: Content, seed: int | None = None) -> Game:
    start_map = content.player["start_map"]
    world = World(player=Entity(PLAYER_UID, "?"), current_map=start_map)
    if seed is not None:
        world.rng.seed(seed)
    game = Game(world, content)
    world.player = factory.make_player(game)
    gmap = travel.get_map(game, start_map)
    if gmap.start is None:
        raise ValueError(f"start map {start_map!r} has no `start` position")
    travel.place_player(game, start_map, gmap.start)
    from asciirpg.content import script

    script.apply(content.player.get("on_start", []), game)  # intro text, first quest...
    world.log.add("Press ? for help.", (150, 150, 150))
    return game
