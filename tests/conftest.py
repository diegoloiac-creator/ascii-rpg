from __future__ import annotations

import pytest
import tcod.console

from asciirpg import key_event
from asciirpg.engine.app import SCREEN_H, SCREEN_W, App


class Harness:
    """Drive the App headlessly: feed keys, render to an off-screen console."""

    def __init__(self, app: App) -> None:
        self.app = app
        self.console = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")

    def keys(self, text: str) -> Harness:
        for ch in text:
            self.app.handle(key_event(ch))
        return self

    def press(self, sym, mod=tcod.event.Modifier.NONE) -> Harness:
        import tcod.event

        self.app.handle(tcod.event.KeyDown(scancode=tcod.event.Scancode.UNKNOWN, sym=sym, mod=mod))
        return self

    def screen(self) -> str:
        self.app.render(self.console)
        ch = self.console.rgb["ch"]
        return "\n".join("".join(chr(ch[x, y]) for x in range(SCREEN_W)) for y in range(SCREEN_H))


@pytest.fixture
def harness(tmp_path, monkeypatch) -> Harness:
    monkeypatch.setenv("ASCIIRPG_SAVES", str(tmp_path / "saves"))
    from asciirpg.content.registry import load_content
    from asciirpg.engine.states.main_menu import MainMenu

    app = App(load_content())
    app.push(MainMenu())
    return Harness(app)
