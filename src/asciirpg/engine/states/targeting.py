"""Cursor over the map, for ranged items (callback) or just looking (no callback)."""

from __future__ import annotations

from collections.abc import Callable

import tcod.console
import tcod.event

from asciirpg.content.factory import display_name
from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.game.ai import chebyshev
from asciirpg.game.components import Fighter, Item, Position, Renderable


class Targeting(State):
    transparent = True

    def __init__(
        self,
        on_pick: Callable[[tuple[int, int]], None] | None,
        *,
        title: str = "Target",
        max_range: int | None = None,
        auto_target: bool = False,
    ) -> None:
        self.on_pick = on_pick
        self.title = title
        self.max_range = max_range
        self.auto_target = auto_target
        self.cursor: tuple[int, int] | None = None

    def on_enter(self, app: App) -> None:
        game = app.game
        self.cursor = game.player[Position].xy
        if self.auto_target:
            visible = sorted(
                (e for e in game.map.monsters() if game.map.visible[e[Position].xy]),
                key=lambda e: chebyshev(e[Position].xy, self.cursor),
            )
            if visible:
                self.cursor = visible[0][Position].xy

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        gmap = app.game.map
        if event.sym in keys.CANCEL_KEYS or event.sym == keys.LOOK:
            app.pop()
            return
        if event.sym in keys.MOVE_KEYS:
            dx, dy = keys.MOVE_KEYS[event.sym]
            step = 5 if keys.shift(event) else 1
            x = max(0, min(gmap.width - 1, self.cursor[0] + dx * step))
            y = max(0, min(gmap.height - 1, self.cursor[1] + dy * step))
            self.cursor = (x, y)
        elif event.sym in keys.CONFIRM_KEYS or event.sym == keys.K.F:
            if self.on_pick is None:
                app.pop()
                return
            app.pop()
            self.on_pick(self.cursor)
            from asciirpg.engine.states.exploring import after_action

            after_action(app)

    def describe(self, app: App) -> str:
        game = app.game
        x, y = self.cursor
        gmap = game.map
        if not gmap.explored[x, y]:
            return "You don't know what is there."
        if not gmap.visible[x, y]:
            return "You remember the layout here, but can't see it now."
        names = []
        for e in sorted(
            gmap.entities_at(x, y), key=lambda e: -e[Renderable].order if e.has(Renderable) else 0
        ):
            if e is game.player:
                names.append("you")
            elif e.has(Fighter):
                f = e[Fighter]
                names.append(f"{e.name} ({f.hp}/{f.max_hp} HP)")
            elif e.has(Item):
                names.append(display_name(e))
            elif e.has(Renderable):
                names.append(e.name)
        return ", ".join(names) if names else ("floor" if gmap.walkable[x, y] else "wall")

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        game = app.game
        cx, cy = render.camera(game.map, *game.player[Position].xy)
        sx, sy = self.cursor[0] - cx, self.cursor[1] - cy
        in_range = (
            self.max_range is None or chebyshev(self.cursor, game.player[Position].xy) <= self.max_range
        )
        if 0 <= sx < render.VIEW_W and 0 <= sy < render.VIEW_H:
            console.rgb[sx, sy]["bg"] = (200, 200, 60) if in_range else (160, 40, 40)
            console.rgb[sx, sy]["fg"] = (0, 0, 0)
        console.draw_rect(0, 0, render.VIEW_W, 1, ord(" "), bg=(20, 20, 40))
        hint = "[move] cursor  [Enter] select  [Esc] cancel" if self.on_pick else "[move] cursor  [Esc] done"
        console.print(1, 0, f"{self.title}: {self.describe(app)}"[: render.VIEW_W - 2], fg=(255, 255, 160))
        console.draw_rect(0, render.VIEW_H - 1, render.VIEW_W, 1, ord(" "), bg=(20, 20, 40))
        console.print(1, render.VIEW_H - 1, hint, fg=render.DIM)
