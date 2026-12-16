"""Window, main loop and the game-state stack."""

from __future__ import annotations

import tcod.console
import tcod.context
import tcod.event
import tcod.tileset

from asciirpg import paths

SCREEN_W, SCREEN_H = 80, 45
TITLE = "ASCII RPG"


class State:
    """One screen/mode. The top of the stack receives input.

    If `transparent`, the state below is rendered first (menus over the map).
    """

    transparent: bool = False

    def on_enter(self, app: App) -> None:
        pass

    def on_event(self, app: App, event: tcod.event.Event) -> None:
        pass

    def on_render(self, app: App, console: tcod.console.Console) -> None:
        pass


class App:
    def __init__(self, content=None) -> None:
        from asciirpg.game.world import Game

        self.content = content
        self.game: Game | None = None
        self.stack: list[State] = []
        self.running = True
        self.flash = ""  # one-line notice shown on menus (e.g. "No saves found")

    # ---------------------------------------------------------------- stack ops
    @property
    def top(self) -> State:
        return self.stack[-1]

    def push(self, state: State) -> None:
        self.stack.append(state)
        state.on_enter(self)

    def pop(self) -> None:
        if self.stack:
            self.stack.pop()

    def replace(self, state: State) -> None:
        self.pop()
        self.push(state)

    def reset(self, state: State) -> None:
        self.stack.clear()
        self.push(state)

    # ---------------------------------------------------------------- loop
    def handle(self, event: tcod.event.Event) -> None:
        if isinstance(event, tcod.event.Quit):
            self.running = False
            return
        if self.stack:
            self.top.on_event(self, event)
        if not self.stack:
            self.running = False

    def render(self, console: tcod.console.Console) -> None:
        console.clear()
        i = len(self.stack) - 1
        while i > 0 and self.stack[i].transparent:
            i -= 1
        for state in self.stack[i:]:
            state.on_render(self, console)

    def run(
        self, max_frames: int | None = None, screenshot: str | None = None, font: str | None = None
    ) -> None:
        tileset = load_font(font)
        console = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
        with tcod.context.new(console=console, tileset=tileset, title=TITLE, vsync=True) as ctx:
            frames = 0
            while self.running:
                self.render(console)
                ctx.present(console, keep_aspect=True, integer_scaling=True)
                frames += 1
                if max_frames is not None and frames >= max_frames:
                    if screenshot:
                        ctx.save_screenshot(screenshot)
                    break
                timeout = 0.01 if max_frames is not None else None
                for event in tcod.event.wait(timeout):
                    self.handle(ctx.convert_event(event))


def load_font(name: str | None = None) -> tcod.tileset.Tileset:
    """Load a CP437 sheet (16x16 grid) or, for *_tc.png files, a 32x8 libtcod-layout sheet."""
    path = paths.font_path(name)
    if path.name.endswith("_tc.png"):
        return tcod.tileset.load_tilesheet(path, 32, 8, tcod.tileset.CHARMAP_TCOD)
    return tcod.tileset.load_tilesheet(path, 16, 16, tcod.tileset.CHARMAP_CP437)
