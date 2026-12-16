"""Reusable UI bits."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render


class Menu:
    """Vertical list with a cursor. Arrow keys / j,k move; Enter selects; a-z jump-select."""

    def __init__(self, options: list[str], *, letters: bool = False) -> None:
        self.options = options
        self.cursor = 0
        self.letters = letters
        self.disabled: set[int] = set()

    def handle(self, event: tcod.event.KeyDown) -> int | None:
        if not self.options:
            return None
        up, down = (keys.MENU_UP, keys.MENU_DOWN) if not self.letters else (keys.ARROW_UP, keys.ARROW_DOWN)
        if event.sym in up:
            self.cursor = (self.cursor - 1) % len(self.options)
        elif event.sym in down:
            self.cursor = (self.cursor + 1) % len(self.options)
        elif event.sym in keys.CONFIRM_KEYS:
            return None if self.cursor in self.disabled else self.cursor
        elif self.letters and (i := keys.letter_index(event)) is not None and i < len(self.options):
            self.cursor = i
            return None if i in self.disabled else i
        return None

    def render(self, console: tcod.console.Console, x: int, y: int, width: int = 30) -> None:
        for i, text in enumerate(self.options):
            label = f"{chr(ord('a') + i)}) {text}" if self.letters else text
            fg = render.DIM if i in self.disabled else render.TEXT
            if i == self.cursor:
                console.draw_rect(x - 1, y + i, width, 1, ord(" "), bg=render.HILITE_BG)
                console.print(x, y + i, label[: width - 2], fg=(255, 255, 255), bg=render.HILITE_BG)
            else:
                console.print(x, y + i, label[: width - 2], fg=fg)
