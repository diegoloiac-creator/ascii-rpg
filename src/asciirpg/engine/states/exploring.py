"""Main in-game state: map + sidebar + log; translates keys into actions."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.game import actions, turns
from asciirpg.game.world import Game


class Exploring(State):
    def on_event(self, app: App, event: tcod.event.Event) -> None:
        game = app.game
        if game is None or not isinstance(event, tcod.event.KeyDown):
            return
        player = game.player
        sym = event.sym
        shift = keys.shift(event)
        action: actions.Action | None = None

        # Shifted symbols first: '>' '<' are Shift+period/comma, '?' is Shift+slash.
        if shift and sym in (keys.K.PERIOD, keys.K.COMMA):
            game.log.add("Just walk onto stairs to use them.", (150, 150, 150))
        elif shift and sym == keys.K.SLASH:
            from asciirpg.engine.states.menus import HelpScreen

            app.push(HelpScreen())
        elif sym in keys.MOVE_KEYS and not shift:
            dx, dy = keys.MOVE_KEYS[sym]
            action = actions.Bump(player, dx, dy)
        elif sym in keys.WAIT_KEYS:
            action = actions.Wait(player)
        elif sym in keys.PICKUP:
            action = actions.Pickup(player)
        elif sym == keys.INVENTORY:
            from asciirpg.engine.states.inventory import InventoryScreen

            app.push(InventoryScreen("use"))
        elif sym == keys.DROP:
            from asciirpg.engine.states.inventory import InventoryScreen

            app.push(InventoryScreen("drop"))
        elif sym == keys.CHARACTER:
            from asciirpg.engine.states.menus import CharacterSheet

            app.push(CharacterSheet())
        elif sym == keys.LOG_HISTORY:
            from asciirpg.engine.states.menus import LogHistory

            app.push(LogHistory())
        elif sym == keys.CAST:
            from asciirpg.engine.states.spells import SpellPrompt

            app.push(SpellPrompt())
        elif sym == keys.LOOK:
            from asciirpg.engine.states.targeting import Targeting

            app.push(Targeting(None, title="Look"))
        elif sym == keys.QUICKSAVE:
            from asciirpg.engine import session

            session.save(app, "slot1")
        elif sym == keys.QUICKLOAD:
            from asciirpg.engine import session

            session.load(app, "slot1")
            return
        elif sym in keys.CANCEL_KEYS:
            from asciirpg.engine.states.menus import PauseMenu

            app.push(PauseMenu())

        if action is not None:
            turns.player_act(game, action)
        after_action(app)

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        if app.game is not None:
            draw_game(console, app.game)


def draw_game(console: tcod.console.Console, game: Game) -> None:
    render.render_map(console, game)
    render.render_sidebar(console, game)
    render.render_log(console, game.log)


def after_action(app: App) -> None:
    """Handle consequences that need the UI: death, dialogue/shop requests, autosave."""
    game = app.game
    if game is None:
        return
    if game.player_dead:
        game.ui_requests.clear()
        from asciirpg.engine.states.menus import GameOver

        if not isinstance(app.top, GameOver):
            app.push(GameOver())
        return
    # Pushed in reverse so the first request ends up on top (shown first).
    requests, game.ui_requests[:] = list(game.ui_requests), []
    for kind, arg in reversed(requests):
        if kind == "text":
            from asciirpg.engine.states.story import TextScreen

            app.push(TextScreen(arg))
        elif kind == "levelup":
            from asciirpg.engine.states.story import LevelUpScreen

            if not isinstance(app.top, LevelUpScreen):
                app.push(LevelUpScreen())
        elif kind == "dialogue":
            from asciirpg.engine.states.dialogue import DialogueScreen

            app.push(DialogueScreen(arg))
        elif kind == "shop":
            from asciirpg.engine.states.shop import ShopScreen

            app.push(ShopScreen(arg))
        elif kind == "autosave":
            from asciirpg.engine import session

            session.save(app, "autosave", quiet=True)
