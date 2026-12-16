import pytest

from asciirpg.game import actions, combat, magic, progression, turns
from asciirpg.game.components import Attributes, Fighter, Mana, Position

from .helpers import arena, spawn


def test_find_spell_by_id_name_alias_any_case():
    spells = arena().content.spells
    assert magic.find_spell(spells, "spark") == "spark"
    assert magic.find_spell(spells, "  FIRE   bolt ") == "firebolt"
    assert magic.find_spell(spells, "Lumen") == "lumen"
    assert magic.find_spell(spells, "abracadabra") is None
    assert magic.find_spell(spells, "") is None


@pytest.mark.parametrize(
    ("known", "acc", "eva", "expected"),
    [
        (True, 3, 3, 0.80),
        (True, 6, 3, 0.95),  # capped
        (False, 3, 3, 0.20),  # really low when not read
        (False, 9, 3, 0.35),  # unknown capped low
        (False, 0, 9, 0.05),
        (True, 5, 3, 0.90),  # accuracy helps
    ],
)
def test_success_chance(known, acc, eva, expected):
    assert magic.success_chance(known, acc, eva) == pytest.approx(expected)


def test_gibberish_wastes_turn_but_not_mana():
    game = arena()
    mp = game.player[Mana].mp
    assert turns.player_act(game, magic.CastSpell(game.player, "xyzzy", (3, 1)))
    assert game.player[Mana].mp == mp
    assert "nothing happens" in game.log.messages[-1].text


def test_unknown_spell_without_mana_looks_like_gibberish():
    game = arena()
    game.player[Mana].mp = 0
    turns.player_act(game, magic.CastSpell(game.player, "firebolt", (3, 1)))
    assert "nothing happens" in game.log.messages[-1].text


def test_known_spell_without_mana_is_refused():
    game = arena()
    magic.learn(game, game.player, "firebolt", "test")
    game.player[Mana].mp = 1
    rat = spawn(game, "rat", 3, 1)
    game.map.update_fov(1, 1)
    with pytest.raises(actions.Impossible, match="Not enough mana"):
        magic.CastSpell(game.player, "firebolt", rat[Position].xy).perform(game)


def test_known_spark_hits_far_more_often_than_unknown():
    def hits(known: bool) -> int:
        n = 0
        for seed in range(300):
            game = arena(seed=seed)
            if known:
                magic.learn(game, game.player, "spark", "test")
            gob = spawn(game, "goblin", 4, 1)
            gob[Fighter].hp = 999
            game.map.update_fov(1, 1)
            magic.CastSpell(game.player, "spark", (4, 1)).perform(game)
            n += gob[Fighter].hp < 999
        return n

    known, unknown = hits(True), hits(False)
    assert 210 < known < 270  # ~80%
    assert 35 < unknown < 90  # ~20%


def test_cast_costs_mana_and_kills():
    game = arena(seed=4)
    magic.learn(game, game.player, "firebolt", "test")
    rat = spawn(game, "rat", 5, 1)
    game.map.update_fov(1, 1)
    mp = game.player[Mana].mp
    game.player[Attributes].accuracy = 30  # make the roll certain
    magic.CastSpell(game.player, "firebolt", (5, 1)).perform(game)
    assert game.player[Mana].mp == mp - 6
    assert not rat.has(Fighter)


def test_self_spell_mend():
    game = arena()
    magic.learn(game, game.player, "mend", "test")
    game.player[Attributes].accuracy = 30
    game.player[Fighter].hp = 5
    magic.CastSpell(game.player, "mend").perform(game)
    assert game.player[Fighter].hp == 20


def test_out_of_range_and_no_target():
    game = arena(["####################", "#..................#", "####################"])
    magic.learn(game, game.player, "spark", "test")
    spawn(game, "rat", 15, 1)
    game.map.dark = False  # fully lit, so range (not sight) is what fails
    game.map.update_fov(1, 1)
    with pytest.raises(actions.Impossible, match="out of range"):
        magic.CastSpell(game.player, "spark", (15, 1)).perform(game)
    with pytest.raises(actions.Impossible, match="no target"):
        magic.CastSpell(game.player, "spark", (3, 1)).perform(game)


# ------------------------------------------------------------------ stats & levels


def test_starting_stats_from_attributes():
    game = arena()
    st = combat.stats(game.player)
    # STR 5, ACC 3, AGI 3, CON 4 with base hp 18 / mp 8
    assert (st.power, st.accuracy, st.evasion, st.defense) == (5, 3, 3, 1)
    assert st.max_hp == 18 + 3 * 4 == game.player[Fighter].hp
    assert st.max_mp == 8 + 2 == game.player[Mana].mp


def test_equipment_attribute_bonuses():
    from asciirpg.content import factory
    from asciirpg.game import inventory

    game = arena()
    p = game.player
    ring = factory.create_item(game, "ring_of_vigor")  # CON +2, max_mp +4
    inventory.add_item(p, ring)
    base = combat.stats(p)
    actions.ToggleEquip(p, ring).perform(game)
    st = combat.stats(p)
    assert st.max_hp == base.max_hp + 6
    assert st.max_mp == base.max_mp + 1 + 4
    assert st.constitution == base.constitution + 2


def test_level_up_gives_points_to_spend():
    game = arena()
    p = game.player
    hp_before = combat.stats(p).max_hp
    progression.give_xp(game, p, 40)  # straight to level 3
    assert p[Attributes].unspent == 6
    assert combat.stats(p).max_hp == hp_before + 8
    assert progression.spend_point(p, "strength")
    assert combat.stats(p).power == 6
    assert progression.spend_point(p, "constitution")
    assert combat.stats(p).max_hp == hp_before + 8 + 3
    assert not progression.spend_point(p, "luck")
    for _ in range(4):
        progression.spend_point(p, "agility")
    assert p[Attributes].unspent == 0
    assert not progression.spend_point(p, "agility")
    assert combat.stats(p).evasion == 7


def test_constitution_speeds_regen():
    def turns_to_heal(con: int) -> int:
        game = arena()
        game.player[Attributes].constitution = con
        game.player[Fighter].hp = 5
        for n in range(1, 100):
            turns.player_act(game, actions.Wait(game.player))
            if game.player[Fighter].hp > 5:
                return n
        return 999

    assert turns_to_heal(8) < turns_to_heal(4)


def test_mana_regenerates():
    game = arena()
    game.player[Mana].mp = 0
    for _ in range(10):
        turns.player_act(game, actions.Wait(game.player))
    assert game.player[Mana].mp == 2


def test_spell_tutorial_shown_once():
    game = arena()
    magic.learn(game, game.player, "spark", "test")
    assert game.ui_requests.count(("text", "tutorial_spells")) == 1
    magic.learn(game, game.player, "lumen", "test")
    assert game.ui_requests.count(("text", "tutorial_spells")) == 1
    assert game.world.flags["tutorial:tutorial_spells"] is True
