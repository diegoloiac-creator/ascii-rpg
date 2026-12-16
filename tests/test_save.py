import json

import numpy as np
import pytest

from asciirpg.game import actions, newgame, travel, turns
from asciirpg.game.components import AI, Corpse, Door, Fighter, Position, Wallet
from asciirpg.game.entity import entity_from_dict, entity_to_dict
from asciirpg.persistence import save

from .helpers import content


@pytest.fixture(autouse=True)
def tmp_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("ASCIIRPG_SAVES", str(tmp_path))
    return tmp_path


def test_pack_bools_round_trip():
    rng = np.random.default_rng(0)
    arr = rng.random((13, 7)) > 0.5
    assert np.array_equal(save.unpack_bools(save.pack_bools(arr)), arr)


def test_entity_round_trip_with_nested_inventory():
    game = newgame.new_game(content(), seed=1)
    p = game.player
    d = entity_to_dict(p)
    p2 = entity_from_dict(json.loads(json.dumps(d)))
    assert entity_to_dict(p2) == d


def _play_a_bit(game):
    """Mutate the world in ways that must persist."""
    from asciirpg.content import factory
    from asciirpg.game import death, inventory, magic, progression
    from asciirpg.game.components import Attributes, Mana

    world = game.world
    world.flags["met_stranger"] = True
    game.player[Wallet].gold = 77
    magic.learn(game, game.player, "spark", "torn page")
    progression.give_xp(game, game.player, 15)
    progression.spend_point(game.player, "charm")
    game.player[Mana].mp = 3
    # unlock the Great Door in the hall
    inventory.add_item(game.player, factory.create_item(game, "great_key"))
    door = next(e for e in game.map.entities.values() if e.has(Door))
    actions.OpenDoor(game.player, door).perform(game)
    # go down, kill a rat, grab the potion in the first room
    d1 = travel.get_map(game, "depths1")
    travel.place_player(game, "depths1", d1.exit_points["up"])
    rat = next(e for e in d1.entities.values() if e.template == "rat")
    death.kill(game, rat, game.player)
    game.player[Position].x, game.player[Position].y = 9, 6
    actions.Pickup(game.player).perform(game)
    turns.end_player_turn(game)
    assert game.player[Attributes].charm == 4
    return rat.uid, door.uid


def test_world_round_trip(tmp_saves):
    from asciirpg.game.components import Attributes, Mana, Spellbook

    c = content()
    game = newgame.new_game(c, seed=5)
    rat_uid, door_uid = _play_a_bit(game)
    before = save.world_to_dict(game.world)

    save.save_game(game, "slot1")
    loaded = save.load_game(c, "slot1")
    after = save.world_to_dict(loaded.world)
    before["meta"].pop("saved_at")
    after["meta"].pop("saved_at")
    assert after == before

    w = loaded.world
    p = loaded.player
    assert w.current_map == "depths1"
    assert set(w.maps) == {"cavern", "depths1"}
    assert w.flags["met_stranger"] is True
    assert w.quest_status("way_out") == "active"
    assert p[Wallet].gold == 77
    assert p[Spellbook].known == {"spark": "torn page"}
    assert p[Attributes].charm == 4 and p[Attributes].unspent == 2
    assert p[Mana].mp == game.player[Mana].mp
    rat = w.maps["depths1"].entities[rat_uid]
    assert rat.has(Corpse) and not rat.has(AI)
    assert w.maps["cavern"].entities[door_uid][Door].open
    assert "player" in w.maps["depths1"].entities
    assert w.maps["depths1"].explored.any()
    # rng continues identically
    assert loaded.rng.random() == game.rng.random()


def test_unvisited_map_spawns_fresh_after_load(tmp_saves):
    c = content()
    game = newgame.new_game(c, seed=2)
    save.save_game(game, "slot2")
    loaded = save.load_game(c, "slot2")
    assert "depths2" not in loaded.world.maps
    d2 = travel.get_map(loaded, "depths2")
    assert any(e.template == "cave_mother" for e in d2.entities.values())


def test_slots_and_latest(tmp_saves):
    c = content()
    assert save.latest_slot() is None
    game = newgame.new_game(c, seed=1)
    save.save_game(game, "slot3")
    assert save.latest_slot() == "slot3"
    assert save.list_saves()["slot3"]["map"] == "The Sunless Hall"
    assert save.list_saves()["slot1"] is None


def test_corrupt_and_future_saves(tmp_saves):
    c = content()
    (tmp_saves / "slot1.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(save.SaveError):
        save.load_game(c, "slot1")
    game = newgame.new_game(c, seed=1)
    data = save.world_to_dict(game.world)
    data["version"] = 999
    (tmp_saves / "slot2.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(save.SaveError):
        save.load_game(c, "slot2")


def test_entity_on_redrawn_wall_is_nudged(tmp_saves):
    c = content()
    game = newgame.new_game(c, seed=1)
    data = save.world_to_dict(game.world)
    data["player"]["components"]["Position"] = {"x": 0, "y": 0}  # map corner = solid rock
    loaded = save.world_from_dict(data, c)
    p = loaded.player[Position]
    assert loaded.map.walkable[p.x, p.y]
    assert loaded.player[Fighter].hp > 0
