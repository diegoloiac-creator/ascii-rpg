"""Smaller overlay screens: help, character sheet, log history, pause, game over."""

from __future__ import annotations

import tcod.console
import tcod.constants
import tcod.event

from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.engine.widgets import Menu
from asciirpg.game import combat, inventory, progression, quests
from asciirpg.game.components import (
    ATTRIBUTES,
    Attributes,
    Equipment,
    Fighter,
    Level,
    Mana,
    Spellbook,
    Wallet,
)

HELP = [
    ("Move / attack", "arrows, numpad, or h j k l y u b n"),
    ("Wait a turn", ". or space or numpad 5"),
    ("Open door / talk", "walk into it"),
    ("Stairs / exits", "walk onto them"),
    ("Pick up", "g or ,"),
    ("Inventory (use/equip)", "i"),
    ("Drop", "d"),
    ("Character & quests", "c"),
    ("Message history", "v"),
    ("Cast a spell (type it)", "z"),
    ("Look around", "x"),
    ("Quick save / load", "F5 / F9 (slot 1)"),
    ("Menu (save, load, quit)", "Esc"),
]


class Overlay(State):
    """Closes on Esc (or any of `close_keys`)."""

    transparent = True
    close_keys: tuple = ()

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if isinstance(event, tcod.event.KeyDown) and (
            event.sym in keys.CANCEL_KEYS or event.sym in self.close_keys
        ):
            app.pop()


class HelpScreen(Overlay):
    close_keys = (keys.K.SLASH, keys.K.RETURN)

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        x, y = render.window(console, 56, len(HELP) + 6, "Controls")
        for i, (what, key) in enumerate(HELP):
            console.print(x + 2, y + 2 + i, what, fg=render.TEXT)
            console.print(x + 27, y + 2 + i, key, fg=(170, 200, 255))
        console.print(x + 2, y + len(HELP) + 4, "[Esc] close", fg=render.DIM)


class CharacterSheet(Overlay):
    close_keys = (keys.CHARACTER,)

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        super().on_event(app, event)
        if (
            isinstance(event, tcod.event.KeyDown)
            and event.sym in keys.CONFIRM_KEYS
            and app.game.player[Attributes].unspent > 0
        ):
            from asciirpg.engine.states.story import LevelUpScreen

            app.push(LevelUpScreen())

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        from asciirpg.engine.states.story import ATTR_HELP

        game = app.game
        p = game.player
        st = combat.stats(p)
        f, lv, wal, mana, attrs = p[Fighter], p[Level], p[Wallet], p[Mana], p[Attributes]
        x, y = render.window(console, 60, 36, p.name, x=0, y=0)
        _, nxt = progression.xp_band(game, lv)
        left = [
            ("Level", f"{lv.level}"),
            ("Experience", f"{lv.xp}" + (f" / {nxt}" if nxt else " (max)")),
            ("Hit points", f"{f.hp} / {st.max_hp}"),
            ("Mana", f"{mana.mp} / {st.max_mp}"),
            ("Attack", f"{st.power}"),
            ("Defense", f"{st.defense}"),
            ("Gold", f"{wal.gold}"),
        ]
        for i, (k, v) in enumerate(left):
            console.print(x + 2, y + 2 + i, k, fg=render.DIM)
            console.print(x + 14, y + 2 + i, v, fg=render.TEXT)

        at = combat.attributes(p)
        console.print(x + 26, y + 2, "Attributes", fg=(255, 255, 160))
        for i, name in enumerate(ATTRIBUTES):
            base = getattr(attrs, name)
            bonus = at[name] - base
            val = f"{base}" + (f" ({bonus:+d})" if bonus else "")
            console.print(x + 26, y + 3 + i, f"{name.capitalize():<13}", fg=render.DIM)
            console.print(x + 39, y + 3 + i, val, fg=render.TEXT)
        if attrs.unspent:
            console.print(x + 26, y + 9, f"{attrs.unspent} points! [Enter] spend", fg=(255, 255, 120))
        lo, hi = combat.damage_range(st.power, 0)
        console.print(x + 2, y + 10, f"Damage {lo}-{hi} before armor. Hit vs average foe: "
                      f"{combat.hit_chance(st.accuracy, 3):.0%}", fg=render.DIM)  # fmt: skip

        console.print(x + 2, y + 12, "Equipment", fg=(255, 255, 160))
        eq = p[Equipment]
        for i, (slot, uid) in enumerate(eq.slots.items()):
            item = inventory.find(p, uid) if uid else None
            console.print(x + 4, y + 13 + i, f"{slot:<7}", fg=render.DIM)
            console.print(x + 13, y + 13 + i, item.name if item else "-", fg=render.TEXT)

        console.print(x + 2, y + 17, "Spells read", fg=(255, 255, 160))
        book = p[Spellbook].known
        if not book:
            console.print(x + 4, y + 18, "None. (Any spell can be attempted with z.)", fg=render.DIM)
        for i, (sid, src) in enumerate(list(book.items())[:4]):
            sp = app.content.spells[sid]
            console.print(x + 4, y + 18 + i, f"{sp['name']:<10} {sp.get('mp', 0):>2} MP   from {src}"[:54],
                          fg=render.TEXT)  # fmt: skip

        console.print(x + 2, y + 23, "Quests", fg=(255, 255, 160))
        yy = y + 24
        journal = quests.journal(game)
        if not journal:
            console.print(x + 4, yy, "None yet.", fg=render.DIM)
        for name, status, text in journal:
            col = {"active": (255, 255, 255), "complete": (120, 255, 120)}.get(status, render.DIM)
            console.print(x + 4, yy, f"{name} [{status}]", fg=col)
            yy += 1
            for line in render.wrap(text, 52)[:4]:
                console.print(x + 6, yy, line, fg=render.DIM)
                yy += 1
            yy += 1
        console.print(x + 2, y + 34, "[Esc] close", fg=render.DIM)
        del ATTR_HELP


class LogHistory(Overlay):
    close_keys = (keys.LOG_HISTORY,)

    def __init__(self) -> None:
        self.scroll = 0  # lines from the bottom

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        super().on_event(app, event)
        if not isinstance(event, tcod.event.KeyDown):
            return
        page = 30
        if event.sym in keys.MENU_UP:
            self.scroll += 1
        elif event.sym in keys.MENU_DOWN:
            self.scroll -= 1
        elif event.sym == keys.K.PAGEUP:
            self.scroll += page
        elif event.sym == keys.K.PAGEDOWN:
            self.scroll -= page
        elif event.sym == keys.K.HOME:
            self.scroll = 10**9
        elif event.sym == keys.K.END:
            self.scroll = 0
        self.scroll = max(0, self.scroll)

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        w, h = 76, 41
        x, y = render.window(console, w, h, "Message history")
        lines = []
        for m in app.game.log.messages:
            for ln in render.wrap(m.full_text, w - 4):
                lines.append((ln, m.fg))
        view = h - 4
        self.scroll = min(self.scroll, max(0, len(lines) - view))
        end = len(lines) - self.scroll
        for i, (text, fg) in enumerate(lines[max(0, end - view) : end]):
            console.print(x + 2, y + 1 + i, text, fg=fg)
        console.print(x + 2, y + h - 2, "[up/down/PgUp/PgDn] scroll  [Esc] close", fg=render.DIM)


class PauseMenu(State):
    transparent = True

    def __init__(self) -> None:
        self.menu = Menu(["Resume", "Save game", "Load game", "Controls", "Quit to title", "Quit game"])

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.pop()
            return
        choice = self.menu.handle(event)
        if choice is None:
            return
        label = self.menu.options[choice]
        from asciirpg.engine.states.saveload import SaveLoadMenu

        if label == "Resume":
            app.pop()
        elif label == "Save game":
            app.replace(SaveLoadMenu("save"))
        elif label == "Load game":
            app.replace(SaveLoadMenu("load"))
        elif label == "Controls":
            app.replace(HelpScreen())
        elif label == "Quit to title":
            from asciirpg.engine.states.main_menu import MainMenu

            app.game = None
            app.reset(MainMenu())
        elif label == "Quit game":
            app.running = False

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        render.dim_screen(console, 0.5)
        x, y = render.window(console, 30, len(self.menu.options) + 4, "Paused")
        self.menu.render(console, x + 3, y + 2, width=26)
        console.print(x + 2, y + len(self.menu.options) + 3, "", fg=render.DIM)


class GameOver(State):
    transparent = True

    def __init__(self) -> None:
        self.menu = Menu(["Load last save", "Load game...", "Quit to title"])

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        choice = self.menu.handle(event)
        if choice is None:
            return
        label = self.menu.options[choice]
        if label == "Load last save":
            from asciirpg.engine import session
            from asciirpg.persistence import save as persist

            slot = persist.latest_slot()
            if slot is None:
                app.flash = "No saves found."
            else:
                session.load(app, slot)
        elif label == "Load game...":
            from asciirpg.engine.states.saveload import SaveLoadMenu

            app.push(SaveLoadMenu("load"))
        else:
            from asciirpg.engine.states.main_menu import MainMenu

            app.game = None
            app.reset(MainMenu())

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        render.dim_screen(console, 0.35)
        x, y = render.window(console, 40, 11, "")
        console.print(
            x + 20, y + 2, "Y O U   H A V E   D I E D", fg=(220, 40, 40), alignment=tcod.constants.CENTER
        )
        console.print(
            x + 20, y + 3, f"on turn {app.game.world.turn}", fg=render.DIM, alignment=tcod.constants.CENTER
        )
        self.menu.render(console, x + 10, y + 5, width=22)
        if app.flash:
            console.print(x + 20, y + 9, app.flash, fg=(230, 120, 120), alignment=tcod.constants.CENTER)
