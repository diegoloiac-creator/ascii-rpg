"""Title screen."""

from __future__ import annotations

import tcod.console
import tcod.constants
import tcod.event

from asciirpg.engine import keys
from asciirpg.engine.app import App, State
from asciirpg.engine.widgets import Menu

TITLE = "T H E   S U N L E S S   H A L L"


class MainMenu(State):
    def __init__(self) -> None:
        self.menu = Menu(["New game", "Continue", "Load game", "Quit"])

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.running = False
            return
        choice = self.menu.handle(event)
        if choice is None:
            return
        label = self.menu.options[choice]
        if label == "New game":
            from asciirpg.engine.session import start_new_game

            start_new_game(app)
        elif label == "Continue":
            from asciirpg.engine.session import continue_latest

            continue_latest(app)
        elif label == "Load game":
            from asciirpg.engine.states.saveload import SaveLoadMenu

            app.push(SaveLoadMenu(mode="load"))
        elif label == "Quit":
            app.running = False

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        top = 8
        console.print(console.width // 2, top + 2, TITLE, fg=(200, 170, 90), alignment=tcod.constants.CENTER)
        console.print(
            console.width // 2,
            top + 5,
            "an ASCII dungeon crawler",
            fg=(140, 140, 160),
            alignment=tcod.constants.CENTER,
        )
        self.menu.render(console, console.width // 2 - 8, top + 11)
        if app.flash:
            console.print(
                console.width // 2, top + 18, app.flash, fg=(230, 120, 120), alignment=tcod.constants.CENTER
            )
