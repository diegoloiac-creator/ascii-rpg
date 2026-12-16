"""World state that persists across maps, plus the `Game` facade that ties the
world to the (static) content database."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from asciirpg.game.entity import Entity
from asciirpg.game.gamemap import GameMap
from asciirpg.game.messages import MessageLog

if TYPE_CHECKING:
    from asciirpg.content.registry import Content

PLAYER_UID = "player"


@dataclass
class QuestState:
    status: str = "active"  # active | complete | rewarded
    stage: str | None = None


@dataclass
class World:
    player: Entity
    current_map: str
    maps: dict[str, GameMap] = field(default_factory=dict)
    flags: dict[str, Any] = field(default_factory=dict)
    quests: dict[str, QuestState] = field(default_factory=dict)
    log: MessageLog = field(default_factory=MessageLog)
    turn: int = 0
    next_id: int = 1
    rng: random.Random = field(default_factory=random.Random)

    @property
    def map(self) -> GameMap:
        return self.maps[self.current_map]

    def new_uid(self, prefix: str) -> str:
        uid = f"{prefix}#{self.next_id:05d}"
        self.next_id += 1
        return uid

    def quest_status(self, quest_id: str) -> str:
        q = self.quests.get(quest_id)
        return q.status if q else "not_started"


class Game:
    """Everything game logic needs: mutable world + read-only content.

    `ui_requests` lets logic ask the UI layer to open screens (e.g. a shop)
    without importing engine code.
    """

    def __init__(self, world: World, content: Content | None = None) -> None:
        self.world = world
        self.content = content
        self.ui_requests: list[tuple[str, Any]] = []

    @property
    def player(self) -> Entity:
        return self.world.player

    @property
    def map(self) -> GameMap:
        return self.world.map

    @property
    def log(self) -> MessageLog:
        return self.world.log

    @property
    def rng(self) -> random.Random:
        return self.world.rng

    @property
    def player_dead(self) -> bool:
        from asciirpg.game.components import Fighter

        f = self.player.get(Fighter)
        return f is not None and f.hp <= 0
