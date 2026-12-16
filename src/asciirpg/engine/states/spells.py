"""Type-a-spell prompt (z). Any words may be typed; the game never hints whether
an unknown word is a real spell: everything except a *known self-spell* goes
through the targeting cursor, and gibberish fails only once cast."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.game import combat, magic, turns
from asciirpg.game.components import Mana, Spellbook

MAX_LEN = 24


class SpellPrompt(State):
    transparent = True

    def __init__(self) -> None:
        self.text = ""
        self.tab_index = -1

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        sym = event.sym
        if sym in keys.CANCEL_KEYS:
            app.pop()
        elif sym == keys.K.BACKSPACE:
            self.text = self.text[:-1]
        elif sym in keys.CONFIRM_KEYS:
            self.submit(app)
        elif sym == keys.K.TAB:
            known = self._known(app)
            if known:
                self.tab_index = (self.tab_index + 1) % len(known)
                self.text = app.content.spells[known[self.tab_index]]["name"].lower()
        elif sym == keys.K.SPACE and self.text and not self.text.endswith(" "):
            self.text += " "
        elif (i := keys.letter_index(event)) is not None and len(self.text) < MAX_LEN:
            self.text += chr(ord("a") + i)

    def _known(self, app: App) -> list[str]:
        return list(app.game.player[Spellbook].known)

    def submit(self, app: App) -> None:
        from asciirpg.engine.states.exploring import after_action
        from asciirpg.engine.states.targeting import Targeting

        words = magic.normalize(self.text)
        if not words:
            return
        game = app.game
        player = game.player
        sid = magic.find_spell(app.content.spells, words)
        spell = app.content.spells.get(sid) if sid else None
        app.pop()
        if spell and magic.knows(player, sid) and not magic.is_targeted(spell):
            turns.player_act(game, magic.CastSpell(player, words))
            after_action(app)
            return
        rng = None
        if spell and magic.knows(player, sid):
            rng = int(spell["target"].get("range", 6))

        def fire(xy: tuple[int, int]) -> None:
            turns.player_act(game, magic.CastSpell(player, words, xy))

        app.push(Targeting(fire, title=f'Cast "{words}"', max_range=rng, auto_target=True))

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        game = app.game
        player = game.player
        book = player[Spellbook]
        mana = player[Mana]
        known = self._known(app)
        w, h = 58, len(known) + 10
        x, y = render.window(console, w, h, "Cast a spell", x=1, y=render.VIEW_H - h)
        console.print(x + 2, y + 2, "Speak the words:", fg=render.DIM)
        console.print(x + 19, y + 2, self.text + "_", fg=(255, 255, 160))
        console.print(x + w - 12, y + 2, f"MP {mana.mp}", fg=(120, 160, 255))
        console.print(x + 2, y + 4, "Spells you have read:", fg=render.DIM)
        if not known:
            console.print(x + 4, y + 5, "none yet - but you can still try any words...", fg=render.DIM)
        for i, sid in enumerate(known):
            sp = app.content.spells[sid]
            pct = magic.success_chance(True, combat.stats(player).accuracy, magic.SELF_EVASION)
            line = f"{sp['name']:<10} {sp.get('mp', 0):>2} MP  ~{pct:.0%}  (from {book.known[sid]})"
            col = (255, 255, 255) if magic.find_spell(app.content.spells, self.text) == sid else render.TEXT
            console.print(x + 4, y + 5 + i, line[: w - 6], fg=col)
        console.print(x + 2, y + h - 3, "Unread spells rarely work. Higher Accuracy helps.", fg=render.DIM)
        console.print(x + 2, y + h - 2, "[type] words  [Tab] known  [Enter] cast  [Esc] cancel",
                      fg=render.DIM)  # fmt: skip
