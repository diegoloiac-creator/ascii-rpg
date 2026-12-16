"""Quest log. Status flow: (not_started) -> active -> complete -> rewarded.

Quests complete automatically when their `complete_if` conditions hold
(checked after every turn and every script effect); rewards are handed out
by the `reward_quest` effect, typically from dialogue.
"""

from __future__ import annotations

from asciirpg.game import messages as M
from asciirpg.game.world import Game, QuestState


def _def(game: Game, qid: str) -> dict:
    return game.content.quests[qid] if game.content else {}


def start(game: Game, qid: str) -> None:
    if game.world.quest_status(qid) != "not_started":
        return
    game.world.quests[qid] = QuestState(status="active")
    game.log.add(f"New quest: {_def(game, qid).get('name', qid)}", M.QUEST)
    update(game)  # objective may already be met (e.g. boss killed before accepting)


def complete(game: Game, qid: str) -> None:
    q = game.world.quests.get(qid)
    if q is None or q.status != "active":
        return
    q.status = "complete"
    game.log.add(f"Quest complete: {_def(game, qid).get('name', qid)}", M.QUEST)


def reward(game: Game, qid: str) -> None:
    from asciirpg.content import script

    q = game.world.quests.get(qid)
    if q is None or q.status != "complete":
        return
    q.status = "rewarded"
    r = _def(game, qid).get("rewards", {})
    effects: list[dict] = []
    if r.get("gold"):
        effects.append({"give_gold": r["gold"]})
    for item in r.get("items", []):
        effects.append({"give_item": item})
    if r.get("xp"):
        effects.append({"give_xp": r["xp"]})
    script.apply(effects, game)


def update(game: Game) -> None:
    if game.content is None:
        return
    from asciirpg.content import script

    for qid, q in list(game.world.quests.items()):
        if q.status == "active":
            cond = _def(game, qid).get("complete_if")
            if cond and script.check(cond, game):
                complete(game, qid)


def journal(game: Game) -> list[tuple[str, str, str]]:
    """[(name, status, text)] for every started quest."""
    out = []
    for qid, q in game.world.quests.items():
        d = _def(game, qid)
        out.append((d.get("name", qid), q.status, d.get("journal", {}).get(q.status, "")))
    return out
