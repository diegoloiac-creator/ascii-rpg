"""Slot picker for saving and loading."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render, session
from asciirpg.engine.app import App, State
from asciirpg.engine.widgets import Menu
from asciirpg.persistence import save as persist


def describe(slot: str, meta: dict | None) -> str:
    name = "Autosave" if slot == "autosave" else f"Slot {slot[-1]}"
    if not meta:
        return f"{name:<9} - empty -"
    when = meta.get("saved_at", "?").replace("T", " ")
    return f"{name:<9} Lv{meta.get('level', '?'):<3} {meta.get('map', '?')[:24]:<24} {when}"


class SaveLoadMenu(State):
    transparent = True

    def __init__(self, mode: str) -> None:
        self.mode = mode  # "save" | "load"
        self.menu = Menu([])
        self.metas: dict[str, dict | None] = {}
        self.slots: list[str] = []

    def on_enter(self, app: App) -> None:
        self.metas = persist.list_saves()
        # Players can't overwrite the autosave by hand.
        self.slots = [s for s in persist.SLOTS if self.mode == "load" or s != "autosave"]
        self.menu.options = [describe(s, self.metas[s]) for s in self.slots]
        if self.mode == "load":
            self.menu.disabled = {i for i, s in enumerate(self.slots) if not self.metas[s]}
            latest = persist.latest_slot()
            if latest in self.slots:
                self.menu.cursor = self.slots.index(latest)

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.pop()
            return
        choice = self.menu.handle(event)
        if choice is None:
            return
        slot = self.slots[choice]
        if self.mode == "save":
            app.pop()
            session.save(app, slot)
        else:
            session.load(app, slot)  # resets the stack on success

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        render.dim_screen(console, 0.5)
        w = 66
        x, y = render.window(
            console, w, len(self.slots) + 5, "Save game" if self.mode == "save" else "Load game"
        )
        self.menu.render(console, x + 3, y + 2, width=w - 4)
        console.print(x + 2, y + len(self.slots) + 3, "[Enter] choose  [Esc] back", fg=render.DIM)
