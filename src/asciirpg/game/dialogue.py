"""Dialogue runner (pure logic; the UI only renders and forwards choices).

Tree format: see data/dialogue/stranger.yaml.
"""

from __future__ import annotations

from typing import Any

from asciirpg.content import script
from asciirpg.game.world import Game

END = "end"
MAX_BRANCH_HOPS = 32


class Conversation:
    def __init__(self, game: Game, tree: dict[str, Any], speaker: str = "") -> None:
        self.game = game
        self.tree = tree
        self.speaker = speaker
        self.node_id: str = END
        self.goto(tree["start"])

    @property
    def ended(self) -> bool:
        return self.node_id == END

    @property
    def node(self) -> dict[str, Any]:
        return self.tree["nodes"][self.node_id]

    def goto(self, node_id: str) -> None:
        for _ in range(MAX_BRANCH_HOPS):
            if node_id == END:
                self.node_id = END
                return
            node = self.tree["nodes"][node_id]
            redirect = next(
                (b["goto"] for b in node.get("branch", []) if script.check(b.get("if"), self.game)), None
            )
            if redirect is None:
                self.node_id = node_id
                script.apply(node.get("do"), self.game, source=self.speaker)
                return
            node_id = redirect
        raise script.ScriptError(f"dialogue branch loop near {node_id!r}")

    @property
    def text(self) -> list[str]:
        t = self.node.get("text", "")
        return [str(p) for p in t] if isinstance(t, list) else [str(t)]

    def choices(self) -> list[dict[str, Any]]:
        """Choices whose conditions hold. A node with none gets an implicit [Continue]."""
        visible = [c for c in self.node.get("choices", []) if script.check(c.get("if"), self.game)]
        return visible or [{"text": "[Continue]", "goto": END}]

    def choose(self, index: int) -> None:
        choice = self.choices()[index]
        script.apply(choice.get("do"), self.game, source=self.speaker)
        self.goto(choice.get("goto", END))
