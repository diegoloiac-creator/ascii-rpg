"""Inventory overlay: pick an item to use/equip or drop."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.content.factory import display_name
from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.engine.widgets import Menu
from asciirpg.game import actions, inventory, turns
from asciirpg.game.components import Equippable, Inventory, Item, Renderable
from asciirpg.game.entity import Entity


def item_label(holder: Entity, item: Entity) -> str:
    label = display_name(item)
    if inventory.is_equipped(holder, item):
        label += f" ({item[Equippable].slot})"
    return label


def item_summary(item: Entity) -> str:
    eq = item.get(Equippable)
    if eq:
        bits = [
            f"{k} {v:+d}"
            for k in ("power", "defense", "max_hp", "accuracy", "evasion")
            if (v := getattr(eq, k))
        ]
        return f"{eq.slot}: " + ", ".join(bits)
    it = item[Item]
    parts = []
    for eff in it.use:
        k, v = next(iter(eff.items()))
        parts.append(f"{k} {v}")
    if it.target:
        parts.append(f"range {it.target.get('range', '?')}")
    return ", ".join(parts) or "—"


class InventoryScreen(State):
    transparent = True

    def __init__(self, mode: str = "use") -> None:
        self.mode = mode  # "use" | "drop"
        self.menu = Menu([], letters=True)

    def _items(self, app: App) -> list[Entity]:
        return app.game.player[Inventory].items

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.pop()
            return
        items = self._items(app)
        self.menu.options = [item_label(app.game.player, it) for it in items]
        choice = self.menu.handle(event)
        if choice is None:
            return
        self.choose(app, items[choice])

    def choose(self, app: App, item: Entity) -> None:
        from asciirpg.engine.states.exploring import after_action

        game = app.game
        player = game.player
        app.pop()
        if self.mode == "drop":
            turns.player_act(game, actions.Drop(player, item))
        elif item[Item].target is not None and not item.has(Equippable):
            from asciirpg.engine.states.targeting import Targeting

            rng = int(item[Item].target.get("range", 8))

            def fire(xy: tuple[int, int]) -> None:
                turns.player_act(game, actions.UseItem(player, item, xy))

            app.push(Targeting(fire, title=f"Target: {item.name}", max_range=rng, auto_target=True))
            return
        else:
            turns.player_act(game, actions.UseItem(player, item))
        after_action(app)

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        player = app.game.player
        items = self._items(app)
        self.menu.options = [item_label(player, it) for it in items]
        self.menu.cursor = min(self.menu.cursor, max(0, len(items) - 1))
        inv = player[Inventory]
        title = "Use / equip which item?" if self.mode == "use" else "Drop which item?"
        w, h = 50, max(8, len(items) + 7)
        x, y = render.window(console, w, h, title, x=4, y=3)
        if not items:
            console.print(x + 2, y + 2, "Your pack is empty.", fg=render.DIM)
        else:
            self.menu.render(console, x + 4, y + 2, width=w - 6)
            for i, it in enumerate(items):
                r = it[Renderable]
                console.print(x + 2, y + 2 + i, r.glyph, fg=tuple(r.fg))
            sel = items[self.menu.cursor]
            console.print(x + 2, y + h - 3, item_summary(sel)[: w - 4], fg=(170, 200, 255))
        console.print(
            x + 2, y + h - 2, f"{len(items)}/{inv.capacity}  [a-z/Enter] select  [Esc] close", fg=render.DIM
        )
