"""Inventory and equipment helpers (pure-ish: operate on entities only)."""

from __future__ import annotations

from asciirpg.game.components import Equipment, Equippable, Inventory, Item
from asciirpg.game.entity import Entity


def find(holder: Entity, uid: str) -> Entity | None:
    inv = holder.get(Inventory)
    if inv:
        for it in inv.items:
            if it.uid == uid:
                return it
    return None


def equipped_items(holder: Entity) -> list[Entity]:
    eq = holder.get(Equipment)
    if not eq:
        return []
    out = []
    for uid in eq.slots.values():
        if uid and (it := find(holder, uid)) and it.has(Equippable):
            out.append(it)
    return out


def is_equipped(holder: Entity, item: Entity) -> bool:
    eq = holder.get(Equipment)
    return bool(eq) and item.uid in eq.slots.values()


def count_of(holder: Entity, template: str) -> int:
    inv = holder.get(Inventory)
    if not inv:
        return 0
    return sum(it[Item].count for it in inv.items if it.template == template)


def add_item(holder: Entity, item: Entity) -> bool:
    """Add to inventory, merging stacks. Returns False if full."""
    inv = holder[Inventory]
    it = item[Item]
    if it.stackable:
        for other in inv.items:
            if other.template == item.template and other[Item].stackable:
                other[Item].count += it.count
                return True
    if len(inv.items) >= inv.capacity:
        return False
    inv.items.append(item)
    return True


def remove_item(holder: Entity, item: Entity, count: int | None = None) -> Entity:
    """Remove `count` from a stack (default: whole entity). Returns the removed entity.

    When splitting a stack the returned entity is a *new* shallow copy with a
    derived uid; callers that need unique uids should re-uid it.
    """
    inv = holder[Inventory]
    it = item[Item]
    if count is None or count >= it.count:
        unequip(holder, item)
        inv.items.remove(item)
        return item
    from asciirpg.game.entity import entity_from_dict, entity_to_dict

    it.count -= count
    clone = entity_from_dict(entity_to_dict(item))
    clone[Item].count = count
    return clone


def take_template(holder: Entity, template: str, count: int = 1) -> bool:
    """Remove `count` items of a template (across stacks). False if not enough."""
    if count_of(holder, template) < count:
        return False
    inv = holder[Inventory]
    for it in list(inv.items):
        if count <= 0:
            break
        if it.template != template:
            continue
        n = min(count, it[Item].count)
        remove_item(holder, it, n)
        count -= n
    return True


def equip(holder: Entity, item: Entity) -> Entity | None:
    """Equip `item`; returns the item previously in that slot (if any)."""
    eq = holder[Equipment]
    slot = item[Equippable].slot
    prev_uid = eq.slots.get(slot)
    eq.slots[slot] = item.uid
    return find(holder, prev_uid) if prev_uid and prev_uid != item.uid else None


def unequip(holder: Entity, item: Entity) -> bool:
    eq = holder.get(Equipment)
    if not eq:
        return False
    for slot, uid in eq.slots.items():
        if uid == item.uid:
            eq.slots[slot] = None
            return True
    return False
