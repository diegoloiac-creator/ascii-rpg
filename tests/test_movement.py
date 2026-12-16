from asciirpg.engine.states.exploring import Exploring
from asciirpg.game.components import Position


def test_new_game_shows_intro_then_walk(harness):
    harness.keys("\n")  # "New game"
    assert "You wake up in a dark and dangerous cave." in harness.screen()
    harness.keys("\n")  # dismiss intro
    assert isinstance(harness.app.top, Exploring)
    game = harness.app.game
    start = game.player[Position].xy
    harness.keys("ll")
    assert game.player[Position].xy == (start[0] + 2, start[1])
    assert "@" in harness.screen()


def test_wall_blocks(harness):
    harness.keys("\n\n")
    game = harness.app.game
    game.player[Position].x, game.player[Position].y = 32, 11
    harness.keys("y")  # rock to the north-west of the tunnel mouth
    assert game.player[Position].xy == (32, 11)
    assert game.log.messages[-1].text == "That way is blocked."
    assert game.world.turn == 0
