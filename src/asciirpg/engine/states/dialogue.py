"""Conversation window."""

from __future__ import annotations

import tcod.console
import tcod.event

from asciirpg.engine import keys, render
from asciirpg.engine.app import App, State
from asciirpg.engine.widgets import Menu
from asciirpg.game.components import Npc, Renderable
from asciirpg.game.dialogue import Conversation


class DialogueScreen(State):
    transparent = True

    def __init__(self, npc_uid: str) -> None:
        self.npc_uid = npc_uid
        self.convo: Conversation | None = None
        self.menu = Menu([])

    def on_enter(self, app: App) -> None:
        npc = app.game.map.entities[self.npc_uid]
        tree = app.content.dialogues[npc[Npc].dialogue]
        self.convo = Conversation(app.game, tree, npc.name)
        self._refresh(app)

    def _refresh(self, app: App) -> None:
        if self.convo.ended:
            app.pop()
            from asciirpg.engine.states.exploring import after_action

            after_action(app)  # e.g. open_shop requested by the last choice
            return
        self.menu.options = [c["text"] for c in self.convo.choices()]
        self.menu.cursor = 0

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        if not isinstance(event, tcod.event.KeyDown):
            return
        if event.sym in keys.CANCEL_KEYS:
            app.pop()
            return
        idx = None
        if keys.K.N1 <= event.sym <= keys.K.N9:
            idx = int(event.sym) - int(keys.K.N1)
            if idx >= len(self.menu.options):
                idx = None
        if idx is None:
            idx = self.menu.handle(event)
        if idx is None:
            return
        self.convo.choose(idx)
        self._refresh(app)

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        if self.convo is None or self.convo.ended:
            return
        npc = app.game.map.entities.get(self.npc_uid)
        w = 58
        paras = [render.wrap(p, w - 4) for p in self.convo.text]
        text_lines = sum(len(p) + 1 for p in paras)
        h = text_lines + len(self.menu.options) + 5
        x, y = render.window(console, w, h, self.convo.speaker, x=1, y=render.VIEW_H - h)
        if npc and npc.has(Renderable):
            r = npc[Renderable]
            console.print(x + 1, y, r.glyph, fg=tuple(r.fg))
        yy = y + 2
        for para in paras:
            for line in para:
                console.print(x + 2, yy, line, fg=(235, 235, 210))
                yy += 1
            yy += 1
        self.menu.options = [f"{i + 1}. {c['text']}" for i, c in enumerate(self.convo.choices())]
        self.menu.render(console, x + 3, yy, width=w - 4)
