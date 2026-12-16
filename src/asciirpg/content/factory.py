"""Turn YAML templates into Entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asciirpg.content.registry import Content, parse_color
from asciirpg.game.components import (
    AI,
    Actor,
    Attributes,
    Blocker,
    Door,
    Equipment,
    Equippable,
    Fighter,
    Inventory,
    Item,
    Level,
    Mana,
    Npc,
    OnDeath,
    Position,
    Regen,
    Renderable,
    RenderOrder,
    Spellbook,
    Wallet,
)
from asciirpg.game.entity import Entity

if TYPE_CHECKING:
    from asciirpg.game.world import Game


def create(content: Content, tid: str, uid: str, pos: tuple[int, int] | None = None) -> Entity:
    kind, t = content.template(tid)
    color = parse_color(t.get("color", [255, 255, 255]), tid)
    e = Entity(uid=uid, name=t["name"], template=tid)
    if pos is not None:
        e.add(Position(*pos))

    if kind == "monsters":
        hp = int(t["hp"])
        e.add(
            Renderable(t["glyph"], color, order=RenderOrder.ACTOR),
            Blocker(),
            Fighter(
                max_hp=hp,
                hp=hp,
                power=int(t["power"]),
                defense=int(t.get("defense", 0)),
                accuracy=int(t.get("accuracy", 0)),
                evasion=int(t.get("evasion", 0)),
                xp_reward=int(t.get("xp", 0)),
            ),
            Actor(speed=int(t.get("speed", 100))),
            AI(kind=t.get("ai", "chase"), sight=int(t.get("sight", 8))),
        )
        if t.get("on_death") or t.get("drops") or t.get("gold"):
            e.add(
                OnDeath(
                    effects=list(t.get("on_death", [])),
                    drops=list(t.get("drops", [])),
                    gold=list(t["gold"]) if t.get("gold") else None,
                )
            )

    elif kind == "items":
        e.add(
            Renderable(t["glyph"], color, order=RenderOrder.ITEM),
            Item(
                value=int(t.get("value", 0)),
                stackable=bool(t.get("stackable", False)),
                consumable=bool(t.get("consumable", False)),
                use=list(t.get("use", [])),
                target=dict(t["target"]) if t.get("target") else None,
                gold=int(t.get("gold", 0)),
                verb=str(t.get("verb", "use")),
            ),
        )
        if eq := t.get("equip"):
            e.add(Equippable(**eq))

    elif kind == "npcs":
        e.add(
            Renderable(t["glyph"], color, order=RenderOrder.ACTOR),
            Blocker(),
            Npc(dialogue=t.get("dialogue"), shop=t.get("shop")),
        )

    elif kind == "features":
        if "open_glyph" in t:  # door
            e.add(
                Renderable(t["glyph"], color, order=RenderOrder.FEATURE, remembered=True),
                Blocker(blocks_move=True, blocks_sight=True),
                Door(
                    open=False,
                    locked=bool(t.get("locked", False)),
                    key_item=t.get("key"),
                    closed_glyph=t["glyph"],
                    open_glyph=t["open_glyph"],
                ),
            )
        else:
            e.add(Renderable(t["glyph"], color, order=RenderOrder.FEATURE, remembered=True))
    return e


def create_item(game: Game, tid: str, count: int = 1) -> Entity:
    e = create(game.content, tid, game.world.new_uid(tid))
    e[Item].count = count if e[Item].stackable else 1
    return e


def display_name(e: Entity) -> str:
    it = e.get(Item)
    if it and it.stackable and it.count > 1:
        return f"{it.count} x {e.name}"
    if it and it.gold:
        return f"{it.gold} gold"
    article = "an" if e.name[:1].lower() in "aeiou" else "a"
    return f"{article} {e.name}"


def make_player(game: Game) -> Entity:
    from asciirpg.game import combat, inventory
    from asciirpg.game.world import PLAYER_UID

    t = game.content.player
    p = Entity(PLAYER_UID, t.get("name", "Hero")).add(
        Position(0, 0),
        Renderable(
            t.get("glyph", "@"), parse_color(t.get("color", [255, 255, 255])), order=RenderOrder.ACTOR
        ),
        Blocker(),
        Fighter(
            max_hp=int(t["hp"]),
            hp=0,
            power=int(t.get("power", 0)),
            defense=int(t.get("defense", 0)),
            accuracy=int(t.get("accuracy", 0)),
            evasion=int(t.get("evasion", 0)),
        ),
        Attributes(**(t.get("attributes") or {})),
        Mana(mp=0, base_max=int(t.get("mp", 8)), regen_every=int(t.get("mp_regen_every", 5))),
        Spellbook(known={sid: "memory" for sid in t.get("spells", []) or []}),
        Actor(),
        Inventory(),
        Equipment(),
        Level(),
        Wallet(int(t.get("gold", 0))),
        Regen(),
    )
    st = combat.stats(p)
    p[Fighter].hp = st.max_hp
    p[Mana].mp = st.max_mp
    for tid in t.get("items", []):
        inventory.add_item(p, create_item(game, tid))
    return p
