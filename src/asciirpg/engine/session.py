"""Glue between the state stack and game setup / persistence."""

from __future__ import annotations

from asciirpg.engine.app import App
from asciirpg.game import turns
from asciirpg.game.world import Game


def begin(app: App, game: Game) -> None:
    from asciirpg.engine.states.exploring import Exploring

    app.game = game
    app.flash = ""
    turns.refresh_fov(game)
    app.reset(Exploring())
    from asciirpg.engine.states.exploring import after_action

    after_action(app)  # e.g. the intro text queued by a new game


def start_new_game(app: App) -> None:
    from asciirpg.game import newgame

    game = newgame.new_game(app.content)
    begin(app, game)
    save(app, "autosave", quiet=True)  # so "load last save" works even before the first save


def save(app: App, slot: str, *, quiet: bool = False) -> bool:
    from asciirpg.persistence import save as persist

    if app.game is None or app.game.player_dead:
        return False
    try:
        persist.save_game(app.game, slot)
    except OSError as exc:
        app.game.log.add(f"Save failed: {exc}", (255, 80, 80))
        return False
    if not quiet:
        app.game.log.add(f"Game saved ({slot}).", (120, 200, 255))
    return True


def load(app: App, slot: str) -> bool:
    from asciirpg.persistence import save as persist

    try:
        game = persist.load_game(app.content, slot)
    except persist.SaveError as exc:
        if app.game is not None and not app.game.player_dead:
            app.game.log.add(f"Load failed: {exc}", (255, 80, 80))
        else:
            app.flash = f"Load failed: {exc}"
        return False
    game.log.add(f"Game loaded ({slot}).", (120, 200, 255))
    begin(app, game)
    return True


def continue_latest(app: App) -> None:
    from asciirpg.persistence import save as persist

    slot = persist.latest_slot()
    if slot is None:
        app.flash = "No saved games yet."
        return
    load(app, slot)
