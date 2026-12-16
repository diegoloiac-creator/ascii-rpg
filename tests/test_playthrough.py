"""A cheating bot plays the whole vertical slice through game logic.

It knows where everything is (no exploration), but otherwise uses the same
actions as the player: shop, clear the hall and both depths, spend level-up
points, kill the Cave Mother, take the key and walk out through the Great Door.
Guards against content changes that make the game unwinnable.

The bot only melees (no spells, no bought armor) and still wins most seeds; the
pinned seeds below are known wins. If you rebalance, re-pick seeds.
"""

from __future__ import annotations

import pytest

from asciirpg.game import actions, combat, inventory, newgame, shop, turns
from asciirpg.game.ai import path_to
from asciirpg.game.components import Equippable, Fighter, Inventory, Item, Position
from asciirpg.game.dialogue import Conversation

from .helpers import content

MAX_TURNS = 3000


def _walk_to(game, goal) -> bool:
    """One step toward goal (bumping whatever is in the way). False if no path."""
    me = game.player[Position].xy
    path = path_to(game.map, game.player, goal)
    if not path:
        return False
    nx, ny = path[0]
    turns.player_act(game, actions.Bump(game.player, nx - me[0], ny - me[1]))
    return True


def _spend_points(game) -> None:
    from asciirpg.game import progression
    from asciirpg.game.components import Attributes

    a = game.player[Attributes]
    while a.unspent:
        progression.spend_point(game.player, "strength" if a.strength <= a.constitution else "constitution")


def _maybe_heal(game) -> bool:
    f = game.player[Fighter]
    if f.hp < combat.stats(game.player).max_hp * 0.45:
        for it in game.player[Inventory].items:
            if it.template == "healing_potion":
                turns.player_act(game, actions.UseItem(game.player, it))
                return True
    return False


def _equip_upgrades(game) -> None:
    p = game.player

    def score(item):
        eq = item[Equippable]
        return eq.power * 2 + eq.defense * 2 + eq.max_hp // 5 + eq.accuracy + eq.evasion

    for it in list(p[Inventory].items):
        if not it.has(Equippable) or inventory.is_equipped(p, it):
            continue
        current = [e for e in inventory.equipped_items(p) if e[Equippable].slot == it[Equippable].slot]
        if not current or score(it) > score(current[0]):
            actions.ToggleEquip(p, it).perform(game)


def _clear_map(game) -> None:
    gmap = game.map
    for _ in range(MAX_TURNS):
        if game.player_dead:
            return
        _spend_points(game)
        if _maybe_heal(game):
            continue
        f = game.player[Fighter]
        in_sight = [m for m in gmap.monsters() if gmap.visible[m[Position].xy]]
        if not in_sight and f.hp < combat.stats(game.player).max_hp * 0.7:
            turns.player_act(game, actions.Wait(game.player))  # rest
            continue
        me = game.player[Position].xy
        monsters = gmap.monsters()
        items = [e for e in gmap.entities.values() if e.has(Item, Position)]
        targets = [m[Position].xy for m in monsters] or [i[Position].xy for i in items]
        if not targets:
            return
        goal = min(targets, key=lambda t: max(abs(t[0] - me[0]), abs(t[1] - me[1])))
        if goal == me:
            turns.player_act(game, actions.Pickup(game.player))
            _equip_upgrades(game)
            continue
        if not _walk_to(game, goal):
            # unreachable (e.g. behind the locked door before we have the key)
            if monsters and all(not path_to(gmap, game.player, m[Position].xy) for m in monsters):
                return
            turns.player_act(game, actions.Wait(game.player))
    raise AssertionError("bot got stuck")


def _go_to_exit(game, exit_id) -> None:
    goal = game.map.exit_points[exit_id]
    start_map = game.world.current_map
    for _ in range(500):
        if game.world.current_map != start_map or game.player_dead:
            return
        _maybe_heal(game)
        _walk_to(game, goal)
    raise AssertionError(f"could not reach exit {exit_id}")


def play(seed: int):
    game = newgame.new_game(content(), seed=seed)
    shop.buy(game, "scavenger_stall", "healing_potion")
    _clear_map(game)  # the hall: rats, a bat, the torn page, gold
    _go_to_exit(game, "down")
    assert game.world.current_map == "depths1"
    _clear_map(game)
    if game.player_dead:
        return game
    _go_to_exit(game, "down")
    _clear_map(game)
    return game


@pytest.mark.parametrize("seed", [1, 2, 4])
def test_bot_beats_the_game(seed):
    game = play(seed)
    assert not game.player_dead, f"bot died on {game.world.current_map}, turn {game.world.turn}"
    assert game.world.flags.get("cave_mother_slain")
    assert inventory.count_of(game.player, "great_key") == 1
    _go_to_exit(game, "up")
    _go_to_exit(game, "up")
    assert game.world.current_map == "cavern"
    assert Conversation(game, game.content.dialogues["stranger"]).node_id == "key"
    for _ in range(200):  # walk through the Great Door to the trigger beyond it
        if game.world.flags.get("escaped"):
            break
        _walk_to(game, (32, 6))
    assert game.world.flags.get("escaped")
    assert ("text", "ending") in game.ui_requests
    assert game.world.quest_status("way_out") == "complete"
