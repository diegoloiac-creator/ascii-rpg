from __future__ import annotations

from dataclasses import dataclass, field

WHITE = (255, 255, 255)
GREY = (160, 160, 160)
RED = (230, 70, 70)
GREEN = (90, 220, 90)
YELLOW = (240, 220, 90)
CYAN = (90, 210, 230)
ORANGE = (240, 150, 60)
PURPLE = (190, 120, 240)

# semantic colours
COMBAT_PLAYER = (220, 220, 220)
COMBAT_ENEMY = (240, 130, 110)
DEATH = RED
PICKUP = CYAN
LEVEL_UP = YELLOW
QUEST = PURPLE
IMPOSSIBLE = GREY
INFO = WHITE
HEAL = GREEN


@dataclass
class Message:
    text: str
    fg: tuple[int, int, int] = WHITE
    count: int = 1

    @property
    def full_text(self) -> str:
        return f"{self.text} (x{self.count})" if self.count > 1 else self.text


@dataclass
class MessageLog:
    messages: list[Message] = field(default_factory=list)
    limit: int = 500

    def add(self, text: str, fg: tuple[int, int, int] = WHITE, *, stack: bool = True) -> None:
        if stack and self.messages and self.messages[-1].text == text:
            self.messages[-1].count += 1
        else:
            self.messages.append(Message(text, tuple(fg)))
        if len(self.messages) > self.limit:
            del self.messages[: len(self.messages) - self.limit]

    def to_list(self) -> list[list]:
        return [[m.text, list(m.fg), m.count] for m in self.messages]

    @classmethod
    def from_list(cls, data: list[list]) -> MessageLog:
        return cls([Message(t, tuple(fg), n) for t, fg, n in data])
