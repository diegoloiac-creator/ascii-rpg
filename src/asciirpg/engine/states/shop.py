"""Shop screen: Buy / Sell tabs."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.engine.states.inventory import item_label, item_summary
from asciirpg.engine.widgets import Menu
from asciirpg.game import shop
from asciirpg.game.actions import Impossible
from asciirpg.game.components import Inventory, Wallet


class ShopScreen(State):
    transparent = True

    def __init__(self, shop_id: str) -> None:
        self.shop_id = shop_id
        self.tab = "buy"
        self.menu = Menu([], letters=True)
        self.notice = ""

    def _rows(self, app: App) -> list:
        game = app.game
        if self.tab == "buy":
            return list(app.content.shops[self.shop_id].get("stock", []))
        return list(game.player[Inventory].items)

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.pop()
            return
        if event.sym in (keys.K.TAB, keys.K.LEFT, keys.K.RIGHT):
            self.tab = "sell" if self.tab == "buy" else "buy"
            self.menu.cursor = 0
            self.notice = ""
            return
        rows = self._rows(app)
        self.menu.options = [""] * len(rows)
        idx = self.menu.handle(event)
        if idx is None:
            return
        try:
            if self.tab == "buy":
                item = shop.buy(app.game, self.shop_id, rows[idx])
                self.notice = f"Bought {item.name}."
            else:
                price = shop.sell(app.game, self.shop_id, rows[idx])
                self.notice = f"Sold for {price} gold."
        except Impossible as exc:
            self.notice = str(exc)

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        game = app.game
        data = app.content.shops[self.shop_id]
        rows = self._rows(app)
        w, h = 62, max(14, len(rows) + 9)
        x, y = render.window(console, w, h, data.get("name", "Shop"))
        for i, tab in enumerate(("buy", "sell")):
            label = f" {tab.upper()} "
            active = tab == self.tab
            console.print(
                x + 2 + i * 8,
                y + 1,
                label,
                fg=(0, 0, 0) if active else render.DIM,
                bg=(220, 200, 90) if active else None,
            )
        console.print(x + w - 20, y + 1, f"Gold: {game.player[Wallet].gold}", fg=(255, 215, 0))

        labels, prices = [], []
        for r in rows:
            if self.tab == "buy":
                labels.append(app.content.items[r]["name"])
                prices.append(shop.buy_price(game, r))
            else:
                labels.append(item_label(game.player, r))
                prices.append(shop.sell_price(game, self.shop_id, r))
        self.menu.options = labels
        self.menu.cursor = min(self.menu.cursor, max(0, len(rows) - 1))
        if not rows:
            console.print(x + 3, y + 3, "Nothing here.", fg=render.DIM)
        else:
            self.menu.render(console, x + 3, y + 3, width=w - 14)
            for i, p in enumerate(prices):
                console.print(x + w - 9, y + 3 + i, f"{p:>5}g", fg=(255, 215, 0) if p else render.DIM)
            sel = rows[self.menu.cursor]
            if self.tab == "buy":
                from asciirpg.content import factory

                tmp = factory.create(app.content, sel, "preview")
                summary = item_summary(tmp)
            else:
                summary = item_summary(sel)
            console.print(x + 2, y + h - 4, summary[: w - 4], fg=(170, 200, 255))
        console.print(x + 2, y + h - 3, self.notice[: w - 4], fg=(255, 255, 160))
        console.print(x + 2, y + h - 2, "[a-z/Enter] buy/sell  [Tab] switch  [Esc] leave", fg=render.DIM)
