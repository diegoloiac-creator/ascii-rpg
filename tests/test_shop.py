import pytest

from asciirpg.game import inventory, shop
from asciirpg.game.actions import Impossible
from asciirpg.game.components import Attributes, Inventory, Wallet

from .helpers import arena

STALL = "scavenger_stall"


def test_buy_and_sell_at_average_charm():
    game = arena()
    p = game.player
    p[Wallet].gold = 100
    sword = shop.buy(game, STALL, "short_sword")
    assert p[Wallet].gold == 60
    assert sword in p[Inventory].items
    assert shop.sell(game, STALL, sword) == 20
    assert p[Wallet].gold == 80
    assert sword not in p[Inventory].items


@pytest.mark.parametrize(
    ("charm", "buy", "sell"), [(3, 1.0, 0.5), (5, 0.9, 0.56), (13, 0.6, 0.8), (1, 1.1, 0.44)]
)
def test_charm_price_factors(charm, buy, sell):
    assert shop.buy_factor(charm) == pytest.approx(buy)
    assert shop.sell_factor(0.5, charm) == pytest.approx(sell)


def test_charm_changes_prices():
    game = arena()
    base = shop.buy_price(game, "chain_mail")
    game.player[Attributes].charm = 7
    assert shop.buy_price(game, "chain_mail") == round(base * 0.8)


def test_cannot_afford_or_unlisted():
    game = arena()
    game.player[Wallet].gold = 10
    with pytest.raises(Impossible):
        shop.buy(game, STALL, "chain_mail")
    with pytest.raises(Impossible):
        shop.buy(game, STALL, "ring_of_vigor")
    assert game.player[Wallet].gold == 10


def test_selling_one_from_a_stack():
    game = arena()
    potions = next(it for it in game.player[Inventory].items if it.template == "healing_potion")
    shop.sell(game, STALL, potions)
    assert inventory.count_of(game.player, "healing_potion") == 1


def test_selling_equipped_item_unequips():
    from asciirpg.game import actions

    game = arena()
    game.player[Wallet].gold = 500
    armor = shop.buy(game, STALL, "chain_mail")
    actions.ToggleEquip(game.player, armor).perform(game)
    assert inventory.is_equipped(game.player, armor)
    shop.sell(game, STALL, armor)
    assert not inventory.is_equipped(game.player, armor)
    assert inventory.equipped_items(game.player) == []
