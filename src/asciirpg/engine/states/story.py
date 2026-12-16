"""Full-window story text (intro, notes, endings) and the level-up allocator."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.engine.widgets import Menu
from asciirpg.game import combat, progression
from asciirpg.game.components import ATTRIBUTES, Attributes


class TextScreen(State):
    transparent = True

    def __init__(self, text_id: str) -> None:
        self.text_id = text_id

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if isinstance(event, tcod.event.KeyDown) and (
            event.sym in keys.CONFIRM_KEYS or event.sym in keys.CANCEL_KEYS or event.sym == keys.K.SPACE
        ):
            app.pop()

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        t = app.content.texts[self.text_id]
        body = t["body"] if isinstance(t["body"], list) else [t["body"]]
        w = 60
        paras = [render.wrap(str(p), w - 6) for p in body]
        h = sum(len(p) + 1 for p in paras) + 5
        render.dim_screen(console, 0.25)
        x, y = render.window(console, w, h, t.get("title", ""))
        yy = y + 2
        for para in paras:
            for line in para:
                console.print(x + 3, yy, line, fg=(235, 230, 210))
                yy += 1
            yy += 1
        console.print(x + w - 18, y + h - 2, "[Enter] continue", fg=render.DIM)


ATTR_HELP = {
    "strength": "+1 attack",
    "accuracy": "+5% to hit (weapons and spells)",
    "agility": "+5% to dodge",
    "constitution": "+3 HP; defense, regen and MP",
    "charm": "better prices; smoother talk",
}


class LevelUpScreen(State):
    transparent = True

    def __init__(self) -> None:
        self.menu = Menu([a.capitalize() for a in ATTRIBUTES], letters=True)

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.pop()  # points stay unspent; spend later from the character sheet
            return
        idx = self.menu.handle(event)
        if idx is None:
            return
        player = app.game.player
        progression.spend_point(player, ATTRIBUTES[idx])
        if player[Attributes].unspent <= 0:
            app.pop()

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        player = app.game.player
        a = player[Attributes]
        at = combat.attributes(player)
        w, h = 58, 14
        render.dim_screen(console, 0.4)
        x, y = render.window(console, w, h, "Level up!")
        console.print(x + 2, y + 2, f"Points to spend: {a.unspent}", fg=(255, 255, 120))
        self.menu.render(console, x + 3, y + 4, width=w - 6)
        for i, attr in enumerate(ATTRIBUTES):
            bonus = at[attr] - getattr(a, attr)
            val = f"{getattr(a, attr)}" + (f"{bonus:+d}" if bonus else "")
            console.print(x + 20, y + 4 + i, f"{val:>5}", fg=(255, 255, 255))
            console.print(x + 27, y + 4 + i, ATTR_HELP[attr][: w - 29], fg=render.DIM)
        console.print(x + 2, y + h - 2, "[a-e/Enter] add a point   [Esc] decide later", fg=render.DIM)
