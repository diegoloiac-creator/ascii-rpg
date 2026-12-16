"""ASCII RPG: a Rogue-style dungeon crawler with a handcrafted RPG structure."""

from __future__ import annotations

import argparse
import codecs

import tcod.event

_SPECIAL_KEYS = {
    "\n": tcod.event.KeySym.RETURN,
    "\x1b": tcod.event.KeySym.ESCAPE,
    " ": tcod.event.KeySym.SPACE,
    ".": tcod.event.KeySym.PERIOD,
    ",": tcod.event.KeySym.COMMA,
    ">": tcod.event.KeySym.PERIOD,
    "<": tcod.event.KeySym.COMMA,
    "?": tcod.event.KeySym.SLASH,
}


def key_event(ch: str) -> tcod.event.KeyDown:
    """Build a KeyDown for a single character (debug/testing helper)."""
    shifted = ch.isupper() or ch in "<>?"
    sym = _SPECIAL_KEYS.get(ch) or tcod.event.KeySym(ord(ch.lower()))
    mod = tcod.event.Modifier.LSHIFT if shifted else tcod.event.Modifier.NONE
    return tcod.event.KeyDown(scancode=tcod.event.Scancode.UNKNOWN, sym=sym, mod=mod)


def main() -> None:
    from asciirpg.engine.app import App
    from asciirpg.engine.states.main_menu import MainMenu

    parser = argparse.ArgumentParser(prog="asciirpg")
    parser.add_argument("--new", action="store_true", help="skip the menu and start a new game")
    parser.add_argument("--frames", type=int, default=None, help="exit after N frames (smoke test)")
    parser.add_argument("--screenshot", help="with --frames: save a PNG of the last frame")
    parser.add_argument("--font", help="font file in assets/fonts (default terminal10x16_gs_ro.png)")
    parser.add_argument(
        "--keys", default="", help=r"debug: feed keys after start, escapes allowed (e.g. 'lll\n')"
    )
    args = parser.parse_args()

    from asciirpg.content.registry import ContentError, load_content

    try:
        content = load_content()
    except ContentError as exc:
        raise SystemExit(str(exc)) from None
    app = App(content)
    app.push(MainMenu())
    if args.new:
        from asciirpg.engine.session import start_new_game

        start_new_game(app)
    for ch in codecs.decode(args.keys, "unicode_escape"):
        app.handle(key_event(ch))
    app.run(max_frames=args.frames, screenshot=args.screenshot, font=args.font)
