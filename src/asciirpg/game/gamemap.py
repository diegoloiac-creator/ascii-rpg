"""A single map: static terrain arrays (from .xp) + mutable state (entities, explored).

All arrays are indexed [x, y].
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

import numpy as np
import tcod.constants
import tcod.map
from numpy.typing import NDArray

from asciirpg.game.components import AI, Blocker, Fighter, Item, Position
from asciirpg.game.entity import Entity

FOV_RADIUS = 9


@dataclass(eq=False)
class GameMap:
    id: str
    name: str
    walkable: NDArray[np.bool_]
    transparent: NDArray[np.bool_]
    glyph: NDArray[np.int32]  # unicode codepoints
    fg: NDArray[np.uint8]  # (w, h, 3)
    bg: NDArray[np.uint8]  # (w, h, 3)
    dark: bool = True
    exit_points: dict[str, tuple[int, int]] = field(default_factory=dict)
    start: tuple[int, int] | None = None
    music: str | None = None
    triggers: list[dict] = field(default_factory=list)  # [{id, x, y, once, if, do}] from map YAML
    entities: dict[str, Entity] = field(default_factory=dict)
    explored: NDArray[np.bool_] = None  # type: ignore[assignment]
    visible: NDArray[np.bool_] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.explored is None:
            self.explored = np.zeros(self.walkable.shape, dtype=bool)
        if self.visible is None:
            self.visible = np.zeros(self.walkable.shape, dtype=bool)

    # ------------------------------------------------------------------ queries
    @property
    def width(self) -> int:
        return self.walkable.shape[0]

    @property
    def height(self) -> int:
        return self.walkable.shape[1]

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def entities_at(self, x: int, y: int) -> Iterator[Entity]:
        for e in self.entities.values():
            p = e.get(Position)
            if p and p.x == x and p.y == y:
                yield e

    def blocker_at(self, x: int, y: int) -> Entity | None:
        for e in self.entities_at(x, y):
            b = e.get(Blocker)
            if b and b.blocks_move:
                return e
        return None

    def fighter_at(self, x: int, y: int) -> Entity | None:
        for e in self.entities_at(x, y):
            if e.has(Fighter):
                return e
        return None

    def items_at(self, x: int, y: int) -> list[Entity]:
        return [e for e in self.entities_at(x, y) if e.has(Item)]

    def monsters(self) -> list[Entity]:
        return [e for e in self.entities.values() if e.has(AI, Fighter, Position)]

    def is_passable(self, x: int, y: int) -> bool:
        return self.in_bounds(x, y) and bool(self.walkable[x, y]) and self.blocker_at(x, y) is None

    # ------------------------------------------------------------------ mutation
    def add(self, e: Entity) -> Entity:
        self.entities[e.uid] = e
        return e

    def remove(self, e: Entity) -> None:
        self.entities.pop(e.uid, None)

    # ------------------------------------------------------------------ FOV / paths
    def sight_map(self) -> NDArray[np.bool_]:
        trans = self.transparent.copy()
        for e in self.entities.values():
            b, p = e.get(Blocker), e.get(Position)
            if b and p and b.blocks_sight:
                trans[p.x, p.y] = False
        return trans

    def update_fov(self, x: int, y: int, radius: int = FOV_RADIUS) -> None:
        if not self.dark:
            self.visible[:] = True
            self.explored[:] = True
            return
        self.visible[:] = tcod.map.compute_fov(
            self.sight_map(), (x, y), radius=radius, algorithm=tcod.constants.FOV_SYMMETRIC_SHADOWCAST
        )
        self.explored |= self.visible

    def path_cost(self, ignore: Entity | None = None) -> NDArray[np.int16]:
        """Cost array for tcod pathfinding: walls 0, floor 1, occupied tiles expensive."""
        cost = self.walkable.astype(np.int16)
        for e in self.entities.values():
            if e is ignore:
                continue
            b, p = e.get(Blocker), e.get(Position)
            if b and p and b.blocks_move and cost[p.x, p.y]:
                # Doors are walkable for AI (they open them); creatures are detoured around.
                cost[p.x, p.y] = 2 if e.template == "door" else 10
        return cost


def map_from_ascii(map_id: str, lines: list[str], *, dark: bool = True) -> GameMap:
    """Tiny helper for tests and debugging: '#' wall, anything else floor."""
    w, h = max(len(line) for line in lines), len(lines)
    walk = np.zeros((w, h), dtype=bool)
    glyph = np.full((w, h), ord(" "), dtype=np.int32)
    for y, line in enumerate(lines):
        for x, ch in enumerate(line):
            glyph[x, y] = ord(ch)
            walk[x, y] = ch != "#"
    fg = np.full((w, h, 3), 200, dtype=np.uint8)
    bg = np.zeros((w, h, 3), dtype=np.uint8)
    return GameMap(map_id, map_id, walk, walk.copy(), glyph, fg, bg, dark=dark)
