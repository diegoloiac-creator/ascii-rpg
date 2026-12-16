"""Generate placeholder REXPaint maps (cavern, depths1, depths2) into data/maps/.

    uv run python tools/gen_placeholder_maps.py [--force]

Maps are laid out with a tiny "stamp" API (caves, rooms, tunnels) on a char
canvas, roughened to look natural, then converted to a 2-layer .xp:
    layer 0: terrain glyphs + colours
    layer 1: spawn/position markers (colours matter for colour-specific legend keys)

Existing .xp files are left alone unless --force, so hand-drawn maps are safe.
"""

from __future__ import annotations

import argparse
import itertools
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from asciirpg.content.xp_loader import XpImage, XpLayer, save_xp, unicode_to_cp437  # noqa: E402

Color = tuple[int, int, int]

FLOOR_BG = (14, 12, 10)
# Drawing char -> (glyph, fg, bg).
TERRAIN: dict[str, tuple[str, Color, Color]] = {
    "#": ("#", (110, 98, 86), (36, 31, 26)),  # rock wall
    ".": (".", (88, 82, 72), FLOOR_BG),  # cave floor
    '"': ('"', (70, 170, 150), (10, 24, 22)),  # glowing fungus (floor)
    "^": ("▲", (125, 115, 100), FLOOR_BG),  # stalagmite (blocks movement)
    "~": ("≈", (70, 120, 210), (8, 24, 60)),  # water
    "F": ("☼", (255, 170, 50), (70, 25, 0)),  # campfire (blocks movement)
    "+": ("+", (190, 130, 60), FLOOR_BG),
    "D": ("+", (128, 144, 255), FLOOR_BG),  # Great Door (colour-keyed in legend.yaml)
    ">": (">", (240, 240, 120), FLOOR_BG),
    "<": ("<", (240, 240, 120), FLOOR_BG),
}
JITTER = set('.#"~')  # only plain terrain gets colour noise; keyed glyphs stay exact
SOLID = set("#^~F ")

# Marker char -> (glyph, fg). Colours must match colour-specific keys in legend.yaml.
MARKERS: dict[str, tuple[str, Color]] = {
    "*": ("*", (255, 255, 255)),  # player start
    "T": ("^", (255, 255, 255)),  # trigger marker (map YAML `triggers`)
    "1": ("@", (192, 192, 255)),  # stranger
    "2": ("@", (160, 128, 255)),  # shadow-gazer
    "3": ("@", (96, 224, 96)),  # trader
    "r": ("r", (170, 120, 80)),
    "b": ("b", (150, 110, 160)),
    "g": ("g", (90, 190, 70)),
    "G": ("g", (255, 48, 48)),  # goblin chief
    "s": ("s", (225, 225, 200)),
    "B": ("M", (200, 80, 160)),  # the Cave Mother
    "!": ("!", (255, 90, 140)),
    "m": ("!", (80, 128, 255)),  # mana potion
    "?": ("?", (120, 220, 255)),  # scroll of lightning
    "p": ("?", (232, 216, 160)),  # torn page (Spark)
    "t": ("?", (192, 160, 96)),  # old tome (Firebolt)
    ")": (")", (190, 190, 210)),
    "S": (")", (224, 224, 255)),  # long sword
    "[": ("[", (160, 110, 60)),
    "o": ("=", (255, 210, 80)),  # ring of vigor
    "$": ("$", (255, 215, 0)),
}


class Canvas:
    def __init__(self, w: int, h: int, seed: int) -> None:
        self.w, self.h = w, h
        self.t = [[" "] * h for _ in range(w)]  # terrain [x][y]; " " = solid rock
        self.m: dict[tuple[int, int], str] = {}  # markers
        self.protected: set[tuple[int, int]] = set()  # never roughened
        self.rng = random.Random(seed)

    def set(self, x: int, y: int, ch: str) -> None:
        self.t[x][y] = ch
        self.protected.add((x, y))

    def room(self, x0: int, y0: int, x1: int, y1: int) -> None:
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                self.t[x][y] = "."

    def cave(self, cx: int, cy: int, rx: float, ry: float, ch: str = ".") -> None:
        for x in range(self.w):
            for y in range(self.h):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    self.t[x][y] = ch
                    if ch != ".":
                        self.protected.add((x, y))

    def path(self, *pts: tuple[int, int]) -> None:
        """Carve an orthogonal tunnel through the given points (protected from roughening)."""
        for (ax, ay), (bx, by) in itertools.pairwise(pts):
            for x in range(min(ax, bx), max(ax, bx) + 1):
                self.set(x, ay, ".")
            for y in range(min(ay, by), max(ay, by) + 1):
                self.set(bx, y, ".")

    def mark(self, x: int, y: int, ch: str) -> None:
        self.m[(x, y)] = ch
        self.protected.add((x, y))

    def _near_protected(self, x: int, y: int) -> bool:
        return any((x + dx, y + dy) in self.protected for dx in (-1, 0, 1) for dy in (-1, 0, 1))

    def roughen(self, chance: float = 0.3, fungus: float = 0.04, pillars: float = 0.02) -> None:
        """Nibble room edges, scatter fungus and stalagmites. Connectivity is preserved:
        only edge cells are removed and pillars only go where all 8 neighbours are floor."""
        rng = self.rng
        edge = []
        for x in range(1, self.w - 1):
            for y in range(1, self.h - 1):
                if self.t[x][y] != "." or self._near_protected(x, y):
                    continue
                if any(self.t[x + dx][y + dy] == " " for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    edge.append((x, y))
        for x, y in edge:
            if rng.random() < chance:
                self.t[x][y] = " "
        for x in range(1, self.w - 1):
            for y in range(1, self.h - 1):
                if self.t[x][y] != "." or (x, y) in self.protected:
                    continue
                r = rng.random()
                if r < fungus:
                    self.t[x][y] = '"'
                elif r < fungus + pillars and not self._near_protected(x, y):
                    around = [self.t[x + dx][y + dy] for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
                    if all(c in '."' for c in around):
                        self.t[x][y] = "^"

    def autowall(self) -> None:
        """Surround every open cell with rock walls (8-neighbourhood)."""
        cells = [(x, y) for x in range(self.w) for y in range(self.h) if self.t[x][y] not in (" ", "#")]
        for x, y in cells:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < self.w and 0 <= ny < self.h and self.t[nx][ny] == " ":
                        self.t[nx][ny] = "#"

    def to_xp(self, jitter: int = 10) -> XpImage:
        rng = self.rng
        l0 = XpLayer.blank(self.w, self.h)
        l0.bg[:] = 0
        l1 = XpLayer.blank(self.w, self.h)
        for x in range(self.w):
            for y in range(self.h):
                ch = self.t[x][y]
                if ch == " ":
                    l0.glyph[x, y] = 32
                    continue
                glyph, fg, bg = TERRAIN[ch]
                if ch == ".":
                    glyph = rng.choice([".", ".", ".", "·", ","])
                j = rng.randint(-jitter, jitter) if ch in JITTER else 0
                l0.glyph[x, y] = unicode_to_cp437(glyph)
                l0.fg[x, y] = np.clip(np.array(fg) + j, 0, 255)
                l0.bg[x, y] = np.clip(np.array(bg) + j // 3, 0, 255)
        for (x, y), ch in self.m.items():
            if self.t[x][y] in SOLID:
                raise ValueError(f"marker {ch!r} at ({x},{y}) sits on {self.t[x][y]!r}")
            glyph, fg = MARKERS[ch]
            l1.glyph[x, y] = unicode_to_cp437(glyph)
            l1.fg[x, y] = fg
        return XpImage([l0, l1])


def place(c: Canvas, marks: dict[tuple[int, int], str]) -> None:
    for (x, y), m in marks.items():
        c.mark(x, y, m)


# ------------------------------------------------------------------------ maps


def cavern() -> Canvas:
    """The Sunless Hall: where everyone trapped in the cave lives."""
    c = Canvas(60, 34, seed=11)
    c.cave(9, 18, 6, 4)  # waking chamber
    c.path((14, 18), (21, 18))
    c.cave(32, 18, 11, 7)  # main hall
    c.cave(37, 14, 2.2, 1.2, ch="~")  # pool
    c.set(30, 15, "F")  # Ilos's fire
    c.path((32, 11), (32, 4))  # north tunnel to the Great Door
    c.set(32, 8, "D")
    c.cave(32, 3, 3, 1.6)  # beyond the door
    c.path((43, 18), (48, 18), (48, 23), (50, 23))  # east tunnel down
    c.cave(53, 23, 5, 4)  # descent chamber
    c.set(55, 25, ">")
    place(c, {
        (6, 18): "*", (10, 16): "p", (12, 20): "1",
        (30, 17): "2", (39, 21): "3",
        (32, 6): "T",
        (51, 21): "r", (56, 22): "r", (53, 26): "b", (57, 24): "$",
    })  # fmt: skip
    c.roughen()
    c.autowall()
    return c


def depths1() -> Canvas:
    c = Canvas(60, 34, seed=12)
    c.room(2, 2, 10, 7)  # R1 arrival
    c.set(4, 4, "<")
    c.room(17, 2, 30, 8)  # R2
    c.room(38, 2, 56, 9)  # R3
    c.room(2, 13, 14, 22)  # R4
    c.room(21, 13, 34, 21)  # R5 pillared hall
    c.room(42, 16, 57, 31)  # R6 chief's den
    c.set(55, 29, ">")
    c.room(4, 27, 17, 31)  # R7
    c.path((10, 4), (17, 4))
    c.path((30, 5), (38, 5))
    c.path((6, 7), (6, 13))
    c.path((14, 17), (21, 17))
    c.path((48, 9), (48, 16))
    c.path((34, 17), (38, 17), (38, 22), (42, 22))
    c.path((8, 22), (8, 27))
    for p in [(25, 15), (30, 15), (25, 19), (30, 19)]:
        c.set(*p, "^")
    place(c, {
        (9, 6): "!",
        (22, 4): "r", (27, 7): "r", (29, 3): "!",
        (44, 4): "g", (52, 7): "g", (55, 3): "[",
        (10, 16): "g", (4, 20): "r", (3, 14): ")",
        (27, 17): "g", (32, 14): "g", (33, 20): "t",
        (50, 24): "G", (45, 20): "g", (56, 17): "?", (43, 30): "$",
        (10, 29): "r", (15, 30): "b", (5, 28): "m", (16, 28): "$",
    })  # fmt: skip
    c.roughen()
    c.autowall()
    return c


def depths2() -> Canvas:
    c = Canvas(60, 34, seed=13)
    c.room(2, 24, 12, 31)  # R1 arrival
    c.set(4, 29, "<")
    c.room(2, 4, 14, 15)  # R2
    c.room(20, 22, 36, 31)  # R3
    c.room(21, 3, 33, 14)  # R4
    c.room(41, 24, 50, 31)  # R5 antechamber
    c.cave(48, 10, 9, 8)  # R6 the nest
    c.path((7, 15), (7, 24))
    c.path((12, 27), (20, 27))
    c.path((14, 8), (21, 8))
    c.path((28, 14), (28, 22))
    c.path((36, 27), (41, 27))
    c.path((45, 17), (45, 24))
    for p in [(44, 6), (52, 6), (44, 13), (52, 13)]:
        c.set(*p, "^")
    place(c, {
        (11, 30): "!",
        (6, 8): "s", (11, 13): "s", (3, 5): "$", (13, 5): "?",
        (25, 25): "g", (33, 29): "g", (29, 24): "s", (35, 30): "!",
        (27, 8): "s", (32, 4): "S", (22, 13): "$",
        (49, 30): "!", (42, 25): "m",
        (48, 6): "B", (43, 10): "s", (53, 10): "s", (55, 9): "o",
    })  # fmt: skip
    c.roughen()
    c.autowall()
    return c


MAPS = {"cavern": cavern, "depths1": depths1, "depths2": depths2}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="overwrite existing .xp files")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "maps")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, builder in MAPS.items():
        path = args.out / f"{name}.xp"
        if path.exists() and not args.force:
            print(f"skip   {path} (exists; use --force to overwrite)")
            continue
        save_xp(builder().to_xp(), path)
        print(f"wrote  {path}")


if __name__ == "__main__":
    main()
