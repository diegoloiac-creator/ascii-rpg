import random

import pytest

from asciirpg.game import actions, combat, turns
from asciirpg.game.combat import Stats
from asciirpg.game.components import AI, Corpse, Fighter, Item, Position

from .helpers import arena, spawn


def S(power=5, defense=0, accuracy=0, evasion=0, max_hp=10):
    return Stats(max_hp, power, defense, accuracy, evasion)


@pytest.mark.parametrize(
    ("acc", "eva", "expected"),
    [(0, 0, 0.80), (2, 0, 0.90), (0, 2, 0.70), (10, 0, 0.95), (0, 30, 0.05)],
)
def test_hit_chance_clamped(acc, eva, expected):
    assert combat.hit_chance(acc, eva) == pytest.approx(expected)


def test_damage_range_and_minimum():
    assert combat.damage_range(8, 0) == (6, 10)
    assert combat.damage_range(8, 3) == (3, 7)
    assert combat.damage_range(2, 50) == (1, 1)  # always at least 1


def test_roll_damage_stays_in_range():
    rng = random.Random(0)
    lo, hi = combat.damage_range(9, 2)
    rolls = {combat.roll_damage(9, 2, rng) for _ in range(500)}
    assert min(rolls) == lo and max(rolls) == hi


def test_resolve_attack_hit_rate():
    rng = random.Random(42)
    hits = sum(combat.resolve_attack(S(), S(), rng).hit for _ in range(4000))
    assert 0.77 < hits / 4000 < 0.83


def test_equipment_adds_to_stats():
    game = arena()
    p = game.player
    base = combat.stats(p)
    from asciirpg.content import factory
    from asciirpg.game import inventory

    sword = factory.create_item(game, "long_sword")
    inventory.add_item(p, sword)
    actions.ToggleEquip(p, sword).perform(game)
    st = combat.stats(p)
    assert st.power == base.power + 5 and st.accuracy == base.accuracy + 1
    actions.ToggleEquip(p, sword).perform(game)
    assert combat.stats(p) == base


def test_kill_monster_gives_xp_corpse_and_loot():
    game = arena(seed=3)
    rat = spawn(game, "goblin", 2, 1)
    rat[Fighter].hp = 1
    game.player[Fighter].accuracy = 50  # guarantee the hit
    turns.player_act(game, actions.Bump(game.player, 1, 0))
    assert rat.has(Corpse) and not rat.has(AI)
    assert rat[Position].xy == (2, 1)
    from asciirpg.game.components import Level

    assert game.player[Level].xp == 6
    # goblins always drop some gold (1..6)
    assert any(e[Item].gold for e in game.map.items_at(2, 1))


def test_monster_chases_and_attacks():
    game = arena()
    gob = spawn(game, "goblin", 6, 1)
    game.map.update_fov(1, 1)
    for _ in range(4):  # 4 steps to close the gap
        turns.player_act(game, actions.Wait(game.player))
    assert gob[Position].xy == (2, 1)
    for _ in range(3):
        turns.player_act(game, actions.Wait(game.player))
    assert gob[AI].alert
    assert any(
        "goblin" in m.text and ("hits you" in m.text or "misses you" in m.text) for m in game.log.messages
    )


def test_player_death_flag():
    game = arena()
    game.player[Fighter].hp = 1
    boss = spawn(game, "cave_mother", 2, 1)
    boss[Fighter].accuracy = 99
    for _ in range(3):
        if game.player_dead:
            break
        turns.player_act(game, actions.Wait(game.player))
    assert game.player_dead


def test_monster_opens_door_but_not_locked_door():
    game = arena(["#######", "#..#..#", "#######"])
    gob = spawn(game, "goblin", 5, 1)
    door = spawn(game, "door", 3, 1)
    game.map.walkable[3, 1] = True
    game.map.transparent[3, 1] = True
    gob[AI].alert, gob[AI].last_seen = True, [1, 1]
    turns.player_act(game, actions.Wait(game.player))
    turns.player_act(game, actions.Wait(game.player))
    from asciirpg.game.components import Door

    assert door[Door].open

    game2 = arena(["#######", "#..#..#", "#######"])
    locked = spawn(game2, "great_door", 3, 1)
    game2.map.walkable[3, 1] = True
    with pytest.raises(actions.Impossible):
        actions.OpenDoor(game2.player, locked).perform(game2)
