import pytest

from asciirpg.content import script
from asciirpg.content.registry import ContentError, load_content
from asciirpg.game import inventory, magic, quests
from asciirpg.game.components import Attributes, Fighter, Level, Mana, Spellbook, Wallet
from asciirpg.game.dialogue import Conversation

from .helpers import arena, content


@pytest.fixture
def game():
    return arena()


def test_flag_conditions(game):
    w = game.world
    assert script.check([], game)
    assert script.check([{"not_flag": "x"}], game)
    assert not script.check([{"flag": "x"}], game)
    w.flags["x"] = True
    w.flags["mood"] = "grumpy"
    assert script.check([{"flag": "x"}, {"flag_is": ["mood", "grumpy"]}], game)
    assert not script.check([{"flag": "x"}, {"flag_is": ["mood", "happy"]}], game)  # AND


def test_any_not(game):
    assert script.check([{"any": [{"flag": "a"}, {"not_flag": "b"}]}], game)
    assert not script.check([{"any": [{"flag": "a"}, {"flag": "b"}]}], game)
    assert script.check([{"not": [{"flag": "a"}]}], game)


def test_item_gold_level_conditions(game):
    p = game.player
    assert script.check([{"has_item": ["healing_potion", 2]}], game)  # starting kit
    assert not script.check([{"has_item": ["healing_potion", 3]}], game)
    assert not script.check([{"has_item": "great_key"}], game)
    p[Wallet].gold = 50
    assert script.check([{"gold": 50}], game) and not script.check([{"gold": 51}], game)
    p[Level].level = 3
    assert script.check([{"level": 3}], game)


def test_stat_condition_counts_equipment(game):
    from asciirpg.content import factory
    from asciirpg.game import actions

    assert not script.check([{"stat": ["charm", 6]}], game)  # base charm 3
    ring = factory.create_item(game, "ring_of_allure")  # +3 charm
    inventory.add_item(game.player, ring)
    actions.ToggleEquip(game.player, ring).perform(game)
    assert script.check([{"stat": ["charm", 6]}], game)


def test_knows_spell_and_teach(game):
    assert not script.check([{"knows_spell": "lumen"}], game)
    script.apply([{"teach_spell": "lumen"}], game, source="Ilos")
    assert script.check([{"knows_spell": "lumen"}], game)
    assert game.player[Spellbook].known["lumen"] == "Ilos"


def test_quest_auto_completion(game):
    assert script.check([{"quest": ["way_out", "not_started"]}], game)
    script.apply([{"start_quest": "way_out"}], game)
    assert script.check([{"quest": ["way_out", "active"]}], game)
    quests.update(game)
    assert game.world.quest_status("way_out") == "active"
    game.world.flags["escaped"] = True
    quests.update(game)
    assert game.world.quest_status("way_out") == "complete"


def test_effects(game):
    p = game.player
    script.apply([{"give_item": ["healing_potion", 3]}, {"take_item": "healing_potion"}], game)
    assert inventory.count_of(p, "healing_potion") == 4
    script.apply([{"give_gold": 10}, {"take_gold": 1000}], game)
    assert p[Wallet].gold == 0
    p[Fighter].hp = 5
    script.apply([{"heal": 100}], game)
    from asciirpg.game import combat

    assert p[Fighter].hp == combat.stats(p).max_hp
    p[Mana].mp = 0
    script.apply([{"restore_mp": 4}], game)
    assert p[Mana].mp == 4
    script.apply([{"set_flag": ["n", 3]}, {"clear_flag": "n"}], game)
    assert "n" not in game.world.flags
    script.apply([{"open_shop": "scavenger_stall"}, {"show_text": "intro"}], game)
    assert game.ui_requests == [("shop", "scavenger_stall"), ("text", "intro")]
    game.ui_requests.clear()
    script.apply([{"give_xp": 15}], game)
    assert p[Level].level == 2
    assert p[Attributes].unspent == 3
    assert ("levelup", None) in game.ui_requests


def test_reveal_marks_explored(game):
    game.map.explored[:] = False
    script.apply([{"reveal": 3}], game)
    assert game.map.explored[4, 1] and not game.map.explored[8, 3]


def test_damage_range_effect(game):
    from .helpers import spawn

    rat = spawn(game, "goblin", 3, 1)
    rat[Fighter].hp = 100
    script.apply([{"damage": [5, 9]}], game, target=rat)
    assert 91 <= rat[Fighter].hp <= 95


def test_unknown_condition_raises(game):
    with pytest.raises(script.ScriptError):
        script.check([{"bogus": 1}], game)


def test_static_checks_catch_typos():
    c = content()
    assert script.check_conditions([{"quest": ["way_out", "actve"]}], c)
    assert script.check_conditions([{"has_item": "potato"}], c)
    assert script.check_conditions([{"stat": ["luck", 3]}], c)
    assert script.check_conditions([{"knows_spell": "fireball"}], c)
    assert script.check_effects([{"give_item": "potato"}], c)
    assert script.check_effects([{"start_quest": "nope"}], c)
    assert script.check_effects([{"teach_spell": "nope"}], c)
    assert script.check_effects([{"show_text": "nope"}], c)
    assert script.check_effects([{"explode": 1}], c)
    assert not script.check_effects([{"give_item": ["healing_potion", 2]}], c)


def test_shipped_content_validates():
    load_content()  # raises ContentError on any broken reference


def test_validation_reports_bad_reference(tmp_path):
    import shutil

    shutil.copytree(content().root, tmp_path / "data")
    shops = tmp_path / "data" / "defs" / "shops.yaml"
    shops.write_text(shops.read_text(encoding="utf-8").replace("chain_mail", "chian_mail"), encoding="utf-8")
    with pytest.raises(ContentError, match="chian_mail"):
        load_content(tmp_path / "data")


# ------------------------------------------------------------------ dialogue


def _talk(game, did, speaker=""):
    return Conversation(game, game.content.dialogues[did], speaker)


def _pick(convo, text):
    texts = [c["text"] for c in convo.choices()]
    convo.choose(texts.index(text))


def test_stranger_follows_the_story(game):
    c = _talk(game, "stranger")
    assert "scraping at the rock" in c.text[0]
    _pick(c, "Why am I here?")
    assert "slimy and dangerous cave" in c.text[0]
    _pick(c, "Me too.")
    assert c.text == ["You want me to join your party?"]
    _pick(c, "Yes.")
    assert c.text == ["Well, I barely know you. I don't trust you."]
    # low charm: only the line from the notes is available
    assert [ch["text"] for ch in c.choices()] == ["Ok, see you later."]
    _pick(c, "Ok, see you later.")
    assert c.ended
    assert _talk(game, "stranger").node_id == "again"


def test_stranger_charm_option(game):
    game.player[Attributes].charm = 6
    c = _talk(game, "stranger")
    _pick(c, "Why am I here?")
    _pick(c, "Me too.")
    _pick(c, "Yes.")
    _pick(c, "Come on. Two pairs of eyes see more than one.")
    assert c.node_id == "almost"


def test_stranger_reacts_to_key(game):
    script.apply([{"give_item": "great_key"}], game)
    assert _talk(game, "stranger").node_id == "key"


def test_shadow_gazer_teaches_lumen_once(game):
    c = _talk(game, "shadow_gazer", "Ilos the Shadow-Gazer")
    _pick(c, "Do you know a way out of here?")
    assert "I love these shadows" in c.text[0]
    _pick(c, "But the door. Something must be behind it.")
    _pick(c, "Aren't you curious what's out there?")
    assert magic.knows(game.player, "lumen")
    assert game.player[Spellbook].known["lumen"] == "Ilos the Shadow-Gazer"
    c = _talk(game, "shadow_gazer")
    _pick(c, "What are you looking at?")
    _pick(c, "They're just shadows cast by the fire.")
    assert c.node_id == "light_again"


def test_trader_opens_shop(game):
    c = _talk(game, "trader")
    c.choose(0)
    assert c.ended
    assert ("shop", "scavenger_stall") in game.ui_requests


def test_branch_loop_detected(game):
    tree = {"start": "a", "nodes": {"a": {"branch": [{"goto": "b"}]}, "b": {"branch": [{"goto": "a"}]}}}
    with pytest.raises(script.ScriptError):
        Conversation(game, tree)
