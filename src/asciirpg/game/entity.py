"""Minimal entity-component container.

An Entity is an id + name + a dict of component instances keyed by their type.
Components are plain dataclasses registered with @component so they can be
serialized by name (see persistence/save.py).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any

COMPONENTS: dict[str, type] = {}


def component[C](cls: type[C]) -> type[C]:
    """Decorator: make `cls` a dataclass and register it for serialization."""
    dc = dataclass(cls)
    COMPONENTS[cls.__name__] = dc
    return dc


@dataclass(eq=False)
class Entity:
    uid: str
    name: str
    template: str | None = None
    components: dict[type, Any] = field(default_factory=dict)

    def add(self, *comps: Any) -> Entity:
        for c in comps:
            self.components[type(c)] = c
        return self

    def get[T](self, kind: type[T]) -> T | None:
        return self.components.get(kind)

    def __getitem__[T](self, kind: type[T]) -> T:
        try:
            return self.components[kind]
        except KeyError:
            raise KeyError(f"{self.uid} has no {kind.__name__}") from None

    def has(self, *kinds: type) -> bool:
        return all(k in self.components for k in kinds)

    def remove(self, kind: type) -> None:
        self.components.pop(kind, None)

    def __repr__(self) -> str:
        names = ",".join(k.__name__ for k in self.components)
        return f"Entity({self.uid!r}, {self.name!r}, [{names}])"


# ---------------------------------------------------------------- serialization


def _encode(value: Any) -> Any:
    if isinstance(value, Entity):
        return entity_to_dict(value)
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value]
    if isinstance(value, dict):
        return {k: _encode(v) for k, v in value.items()}
    return value


def _decode(value: Any) -> Any:
    if isinstance(value, dict):
        if "$entity" in value:
            return entity_from_dict(value)
        return {k: _decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_decode(v) for v in value]
    return value


def entity_to_dict(e: Entity) -> dict[str, Any]:
    comps = {}
    for kind, c in e.components.items():
        comps[kind.__name__] = {f.name: _encode(getattr(c, f.name)) for f in dataclasses.fields(c)}
    return {"$entity": e.uid, "name": e.name, "template": e.template, "components": comps}


def entity_from_dict(d: dict[str, Any]) -> Entity:
    e = Entity(uid=d["$entity"], name=d["name"], template=d.get("template"))
    for cname, fields in d["components"].items():
        cls = COMPONENTS.get(cname)
        if cls is None:
            raise ValueError(f"Unknown component in save data: {cname}")
        e.add(cls(**{k: _decode(v) for k, v in fields.items()}))
    return e
