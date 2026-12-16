"""Headless end-to-end: drive real states with key events and render each screen."""

import tcod.event

from asciirpg.engine.states.dialogue import DialogueScreen
from asciirpg.engine.states.exploring import Exploring
from asciirpg.engine.states.inventory import InventoryScreen
from asciirpg.engine.states.menus import CharacterSheet, GameOver, LogHistory, PauseMenu
from asciirpg.engine.states.saveload import SaveLoadMenu
from asciirpg.engine.states.shop import ShopScreen
from asciirpg.engine.states.spells import SpellPrompt
from asciirpg.engine.states.story import LevelUpScreen, TextScreen
from asciirpg.engine.states.targeting import Targeting
from asciirpg.game import inventory, magic, progression, travel
from asciirpg.game.components import Attributes, Fighter, Inventory, Mana, Position, Wallet

K = tcod.event.KeySym


def start(harness):
    harness.keys("\n")  # New game
    assert isinstance(harness.app.top, TextScreen)
    harness.keys("\n")  # dismiss intro
    assert isinstance(harness.app.top, Exploring)
    return harness.app.game


def put(game, x, y):
    game.player[Position].x, game.player[Position].y = x, y
    game.map.update_fov(x, y)


def test_menu_new_game(harness):
    assert "New game" in harness.screen()
    harness.keys("\n")
    assert "Darkness" in harness.screen()
    harness.keys("\n")
    assert "The Sunless Hall" in harness.screen()
    assert harness.app.game.world.quest_status("way_out") == "active"


def test_continue_without_saves_shows_notice(harness):
    harness.keys("j\n")  # Continue
    assert "No saved games" in harness.screen()


def test_stranger_conversation_and_trader_shop(harness):
    game = start(harness)
    put(game, 12, 19)  # just north of the stranger at (12, 20)
    harness.keys("j")
    assert isinstance(harness.app.top, DialogueScreen)
    assert "Wary Stranger" in harness.screen()
    harness.keys("1")  # Why am I here?
    assert "slimy and dangerous" in harness.screen()
    harness.keys("11")  # Me too. / Yes.
    assert "I don't trust you" in harness.screen()
    harness.keys("1")  # Ok, see you later.
    assert isinstance(harness.app.top, Exploring)

    put(game, 39, 20)  # north of the trader at (39, 21)
    harness.keys("j1")  # talk, "Show me what you have."
    assert isinstance(harness.app.top, ShopScreen)
    screen = harness.screen()
    assert "Tobin" in screen and "healer's primer" in screen
    gold = game.player[Wallet].gold
    harness.keys("a")  # buy potion
    assert game.player[Wallet].gold == gold - 20
    harness.press(K.TAB)
    assert "SELL" in harness.screen()
    harness.press(K.ESCAPE)
    assert isinstance(harness.app.top, Exploring)


def test_read_torn_page_then_cast_spark(harness):
    game = start(harness)
    put(game, 10, 16)  # torn page
    harness.keys("g")
    idx = next(i for i, it in enumerate(game.player[Inventory].items) if it.template == "torn_page")
    harness.keys("i" + chr(ord("a") + idx))
    assert magic.knows(game.player, "spark")
    assert isinstance(harness.app.top, TextScreen)  # one-time casting tutorial
    assert "Press Z to cast" in harness.screen()
    harness.keys("\n")

    from .helpers import spawn

    rat = spawn(game, "rat", 12, 16)
    game.player[Attributes].accuracy = 30  # certain hit
    game.map.update_fov(10, 16)
    harness.keys("z")
    assert isinstance(harness.app.top, SpellPrompt)
    assert "Spark" in harness.screen()  # listed as a read spell
    harness.keys("spark\n")
    assert isinstance(harness.app.top, Targeting)
    mp = game.player[Mana].mp
    harness.keys("\n")
    assert game.player[Mana].mp == mp - 3
    assert not rat.has(Fighter)


def test_gibberish_spell(harness):
    game = start(harness)
    harness.keys("zabra cadabra\n")
    assert isinstance(harness.app.top, Targeting)  # no hint whether it's real
    turn = game.world.turn
    harness.keys("\n")
    assert game.world.turn == turn + 1
    assert "nothing happens" in game.log.messages[-1].text


def test_level_up_screen(harness):
    game = start(harness)
    progression.give_xp(game, game.player, 15)
    from asciirpg.engine.states.exploring import after_action

    after_action(harness.app)
    assert isinstance(harness.app.top, LevelUpScreen)
    assert "Points to spend: 3" in harness.screen()
    harness.keys("a")  # strength
    harness.keys("\x1b")  # keep 2 for later
    assert game.player[Attributes].strength == 6
    harness.keys("c")
    assert "2 points! [Enter] spend" in harness.screen()
    harness.keys("\n")
    assert isinstance(harness.app.top, LevelUpScreen)
    harness.keys("ee")  # charm x2
    assert game.player[Attributes].charm == 5
    assert isinstance(harness.app.top, CharacterSheet)


def test_overlays_render(harness):
    start(harness)
    for key, cls in [("i", InventoryScreen), ("c", CharacterSheet), ("v", LogHistory), ("x", Targeting)]:
        harness.keys(key)
        assert isinstance(harness.app.top, cls), key
        harness.screen()
        harness.keys("\x1b")
        assert isinstance(harness.app.top, Exploring)
    harness.keys("?")
    assert "Controls" in harness.screen()
    harness.keys("\x1b\x1b")
    assert isinstance(harness.app.top, PauseMenu)
    harness.keys("j\n")  # Save game
    assert isinstance(harness.app.top, SaveLoadMenu)
    assert "empty" in harness.screen()
    harness.keys("\n")  # slot1
    assert "Game saved (slot1)" in harness.screen()


def test_inventory_drink_potion(harness):
    game = start(harness)
    game.player[Fighter].hp = 5
    harness.keys("ia")
    assert game.player[Fighter].hp == 25
    assert inventory.count_of(game.player, "healing_potion") == 1


def test_stairs_down_and_back(harness):
    game = start(harness)
    put(game, 55, 24)  # just north of the '>' at (55, 25)
    harness.keys("j")
    assert game.world.current_map == "depths1"
    assert game.player[Position].xy == (4, 4)
    assert "Dripping Tunnels" in harness.screen()
    harness.keys("l")  # step off the stairs
    harness.keys("h")  # and back on
    assert game.world.current_map == "cavern"
    assert game.player[Position].xy == (55, 25)


def test_great_door_and_ending(harness):
    game = start(harness)
    put(game, 32, 9)
    harness.keys("k")
    assert "The Great Door is locked." in game.log.messages[-1].text
    from asciirpg.content import script

    script.apply([{"give_item": "great_key"}], game)
    harness.keys("k")  # unlock & open
    harness.keys("kkk")  # through the door, up the stairs
    assert isinstance(harness.app.top, TextScreen)
    assert "Beyond the Door" in harness.screen()
    assert game.world.flags.get("escaped")
    harness.keys("\n")
    assert game.world.quest_status("way_out") == "complete"


def test_boss_drops_key_and_note(harness):
    game = start(harness)
    travel.place_player(game, "depths2", (47, 6))
    boss = game.map.entities["depths2:cave_mother@48,6"]
    from asciirpg.game import death

    death.kill(game, boss, game.player)
    put(game, 48, 6)
    harness.keys("g")
    assert isinstance(harness.app.top, LevelUpScreen)  # 80 xp from the boss
    harness.keys("")
    assert inventory.count_of(game.player, "great_key") == 1
    note = next(i for i, it in enumerate(game.player[Inventory].items) if it.template == "cave_mother_note")
    harness.keys("i" + chr(ord("a") + note))
    assert isinstance(harness.app.top, TextScreen)
    screen = harness.screen()
    assert "A note tied to the key" in screen and "prophecy" in screen and "Good luck" in screen


def test_death_and_load_last_save(harness):
    game = start(harness)  # new game also writes the autosave
    game.player[Fighter].hp = 1
    travel.place_player(game, "depths2", (47, 6))
    boss = game.map.entities["depths2:cave_mother@48,6"]
    boss[Fighter].accuracy = 99
    harness.keys(".")
    assert game.player_dead
    assert isinstance(harness.app.top, GameOver)
    assert "D I E D" in harness.screen()
    harness.keys("\n")  # Load last save
    assert isinstance(harness.app.top, Exploring)
    new = harness.app.game
    assert new is not game and not new.player_dead
    assert new.world.current_map == "cavern"
