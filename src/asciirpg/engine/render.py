"""Drawing helpers: map viewport, sidebar, message log, bars, framed windows."""

from __future__ import annotations

import numpy as np
import tcod.console

from asciirpg.game import combat
from asciirpg.game.components import Fighter, Level, Position, Renderable, Wallet
from asciirpg.game.gamemap import GameMap
from asciirpg.game.messages import MessageLog
from asciirpg.game.world import Game

VIEW_W, VIEW_H = 60, 36
SIDEBAR_X, SIDEBAR_W = 60, 20
LOG_Y, LOG_H = 37, 8

FRAME_FG = (110, 110, 140)
TEXT = (220, 220, 220)
DIM = (130, 130, 130)
HILITE_BG = (60, 60, 110)
DARK_FACTOR = 0.35


def camera(gmap: GameMap, px: int, py: int) -> tuple[int, int]:
    """Top-left map coordinate shown at screen (0, 0). May be negative to centre small maps."""

    def axis(p: int, size: int, view: int) -> int:
        if size <= view:
            return -((view - size) // 2)
        return max(0, min(p - view // 2, size - view))

    return axis(px, gmap.width, VIEW_W), axis(py, gmap.height, VIEW_H)


def render_map(console: tcod.console.Console, game: Game) -> tuple[int, int]:
    gmap = game.map
    px, py = game.player[Position].xy
    cx, cy = camera(gmap, px, py)

    # Intersection of the viewport and the map, in map coordinates.
    mx0, my0 = max(cx, 0), max(cy, 0)
    mx1, my1 = min(cx + VIEW_W, gmap.width), min(cy + VIEW_H, gmap.height)
    sx0, sy0 = mx0 - cx, my0 - cy
    sx1, sy1 = sx0 + (mx1 - mx0), sy0 + (my1 - my0)

    vis = gmap.visible[mx0:mx1, my0:my1]
    exp = gmap.explored[mx0:mx1, my0:my1]
    glyph = gmap.glyph[mx0:mx1, my0:my1]
    fg = gmap.fg[mx0:mx1, my0:my1].astype(np.float32)
    bg = gmap.bg[mx0:mx1, my0:my1].astype(np.float32)

    # Remembered tiles: dimmed and slightly desaturated toward blue-grey.
    tint = np.array([0.8, 0.85, 1.1], dtype=np.float32)
    dark_fg = np.clip(fg * DARK_FACTOR * tint, 0, 255)
    dark_bg = np.clip(bg * DARK_FACTOR * tint, 0, 255)

    out = console.rgb[sx0:sx1, sy0:sy1]
    out["ch"] = np.where(exp, glyph, ord(" "))
    out["fg"] = np.where(vis[..., None], fg, np.where(exp[..., None], dark_fg, 0)).astype(np.uint8)
    out["bg"] = np.where(vis[..., None], bg, np.where(exp[..., None], dark_bg, 0)).astype(np.uint8)

    drawable = []
    for e in gmap.entities.values():
        p, r = e.get(Position), e.get(Renderable)
        if not p or not r or not gmap.in_bounds(p.x, p.y):
            continue
        if gmap.visible[p.x, p.y]:
            drawable.append((r.order, e, False))
        elif r.remembered and gmap.explored[p.x, p.y]:
            drawable.append((r.order, e, True))
    drawable.sort(key=lambda t: (t[0], t[1].uid == "player"))
    for _, e, dim in drawable:
        p, r = e[Position], e[Renderable]
        sx, sy = p.x - cx, p.y - cy
        if 0 <= sx < VIEW_W and 0 <= sy < VIEW_H:
            col = tuple(int(c * DARK_FACTOR) for c in r.fg) if dim else tuple(r.fg)
            console.rgb[sx, sy]["ch"] = ord(r.glyph)
            console.rgb[sx, sy]["fg"] = col
            if r.bg is not None:
                console.rgb[sx, sy]["bg"] = tuple(r.bg)
    return cx, cy


def draw_bar(
    console: tcod.console.Console,
    x: int,
    y: int,
    width: int,
    value: int,
    maximum: int,
    label: str,
    full: tuple[int, int, int],
    empty: tuple[int, int, int],
) -> None:
    filled = int(width * max(0, value) / maximum) if maximum > 0 else 0
    console.draw_rect(x, y, width, 1, ord(" "), bg=empty)
    if filled:
        console.draw_rect(x, y, filled, 1, ord(" "), bg=full)
    console.print(x + 1, y, label[: width - 1], fg=(255, 255, 255))


def render_sidebar(console: tcod.console.Console, game: Game) -> None:
    from asciirpg.game import progression
    from asciirpg.game.components import Attributes, Mana

    x, w = SIDEBAR_X, SIDEBAR_W
    console.draw_frame(x, 0, w, 45, fg=FRAME_FG, clear=True)
    p = game.player
    console.print(x + 2, 1, p.name[: w - 4], fg=(255, 255, 120))
    y = 3
    st = combat.stats(p)
    f = p[Fighter]
    draw_bar(console, x + 1, y, w - 2, f.hp, st.max_hp, f"HP {f.hp}/{st.max_hp}", (160, 30, 30), (60, 15, 15))
    y += 1
    if (m := p.get(Mana)) is not None:
        draw_bar(
            console, x + 1, y, w - 2, m.mp, st.max_mp, f"MP {m.mp}/{st.max_mp}", (40, 70, 180), (15, 20, 60)
        )
        y += 1
    if (lv := p.get(Level)) is not None:
        cur, nxt = progression.xp_band(game, lv)
        label = f"XP {lv.xp}/{nxt}" if nxt else f"XP {lv.xp} (max)"
        span = (nxt - cur) if nxt else 1
        draw_bar(console, x + 1, y, w - 2, lv.xp - cur, span, label, (40, 120, 60), (15, 40, 20))
        y += 2
        console.print(x + 2, y, f"Level {lv.level}", fg=TEXT)
        y += 1
    console.print(x + 2, y, f"Atk {st.power:<3} Def {st.defense}", fg=TEXT)
    y += 2
    at = combat.attributes(p)
    if at:
        console.print(x + 2, y, f"STR {at['strength']:<3} ACC {at['accuracy']}", fg=TEXT)
        console.print(x + 2, y + 1, f"AGI {at['agility']:<3} CON {at['constitution']}", fg=TEXT)
        console.print(x + 2, y + 2, f"CHA {at['charm']}", fg=TEXT)
        y += 3
        if p[Attributes].unspent:
            console.print(x + 2, y, f"+{p[Attributes].unspent} points (c)", fg=(255, 255, 120))
            y += 1
    if (wal := p.get(Wallet)) is not None:
        console.print(x + 2, y, f"Gold {wal.gold}", fg=(240, 200, 60))
        y += 1
    y += 1
    for line in wrap(game.map.name, w - 4)[:2]:
        console.print(x + 2, y, line, fg=(150, 200, 255))
        y += 1
    console.print(x + 2, y, f"Turn {game.world.turn}", fg=DIM)
    y += 2

    gmap = game.map
    seen = [e for e in gmap.monsters() if gmap.visible[e[Position].x, e[Position].y]]
    if seen:
        console.print(x + 2, y, "In view:", fg=DIM)
        y += 1
        for e in seen:
            if y > 40:
                break
            r, fi = e[Renderable], e[Fighter]
            console.print(x + 2, y, r.glyph, fg=tuple(r.fg))
            console.print(x + 4, y, e.name[: w - 7], fg=TEXT)
            draw_bar(console, x + 4, y + 1, w - 6, fi.hp, fi.max_hp, "", (140, 40, 40), (40, 15, 15))
            y += 2
    console.print(x + 2, 43, "?:help  z:cast", fg=DIM)


def render_log(
    console: tcod.console.Console,
    log: MessageLog,
    x: int = 0,
    y: int = LOG_Y,
    width: int = VIEW_W,
    height: int = LOG_H,
) -> None:
    console.draw_rect(x, y - 1, width, 1, ord("─"), fg=FRAME_FG)
    lines: list[tuple[str, tuple[int, int, int]]] = []
    for msg in reversed(log.messages):
        wrapped = wrap(msg.full_text, width - 1)
        for line in reversed(wrapped):
            lines.append((line, msg.fg))
        if len(lines) >= height:
            break
    lines = lines[:height]
    for i, (text, fg) in enumerate(reversed(lines)):
        age = len(lines) - 1 - i
        fade = 1.0 if age < 3 else 0.6
        console.print(x, y + i, text, fg=tuple(int(c * fade) for c in fg))


def wrap(text: str, width: int) -> list[str]:
    import textwrap

    return textwrap.wrap(text, width) or [""]


def window(
    console: tcod.console.Console, w: int, h: int, title: str = "", x: int | None = None, y: int | None = None
) -> tuple[int, int]:
    """Draw a centred framed window; returns its top-left corner."""
    x = (console.width - w) // 2 if x is None else x
    y = (console.height - h) // 2 if y is None else y
    console.draw_frame(x, y, w, h, fg=FRAME_FG, bg=(10, 10, 20), clear=True)
    if title:
        console.print(x + 2, y, f" {title} ", fg=(255, 255, 160))
    return x, y


def dim_screen(console: tcod.console.Console, factor: float = 0.4) -> None:
    console.rgb["fg"] = (console.rgb["fg"] * factor).astype(np.uint8)
    console.rgb["bg"] = (console.rgb["bg"] * factor).astype(np.uint8)
