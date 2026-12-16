"""Buying and selling. Shops have unlimited stock of their listed items."""

from __future__ import annotations

from asciirpg.content import factory
from asciirpg.game import inventory
from asciirpg.game import messages as M
from asciirpg.game.actions import Impossible
from asciirpg.game.components import Item, Wallet
from asciirpg.game.entity import Entity
from asciirpg.game.world import Game

CHARM_BASELINE = 3


def _charm(game: Game) -> int:
    from asciirpg.game.combat import attributes

    return attributes(game.player).get("charm", CHARM_BASELINE)


def buy_factor(charm: int) -> float:
    """Each Charm point above 3 is 5% off (max 40%); below 3 costs 5% more per point."""
    return max(0.6, min(1.3, 1.0 - 0.05 * (charm - CHARM_BASELINE)))


def sell_factor(base_rate: float, charm: int) -> float:
    """Each Charm point above 3 adds 3% to the sell rate, capped at 80%."""
    return max(0.2, min(0.8, base_rate + 0.03 * (charm - CHARM_BASELINE)))


def buy_price(game: Game, tid: str) -> int:
    return max(1, round(int(game.content.items[tid].get("value", 0)) * buy_factor(_charm(game))))


def sell_price(game: Game, shop_id: str, item: Entity) -> int:
    rate = sell_factor(float(game.content.shops[shop_id].get("sell_rate", 0.5)), _charm(game))
    return int(item[Item].value * rate)


def buy(game: Game, shop_id: str, tid: str) -> Entity:
    if tid not in game.content.shops[shop_id].get("stock", []):
        raise Impossible("That isn't for sale here.")
    price = buy_price(game, tid)
    wallet = game.player[Wallet]
    if wallet.gold < price:
        raise Impossible("You can't afford that.")
    item = factory.create_item(game, tid)
    if not inventory.add_item(game.player, item):
        raise Impossible("Your pack is full.")
    wallet.gold -= price
    game.log.add(f"You buy {factory.display_name(item)} for {price} gold.", M.YELLOW)
    return item


def sell(game: Game, shop_id: str, item: Entity) -> int:
    price = sell_price(game, shop_id, item)
    if price <= 0:
        raise Impossible("The merchant isn't interested in that.")
    inventory.remove_item(game.player, item, 1)
    game.player[Wallet].gold += price
    game.log.add(f"You sell the {item.name} for {price} gold.", M.YELLOW)
    return price
