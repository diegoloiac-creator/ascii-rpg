import shutil

import numpy as np
import pytest

from asciirpg.content.maploader import build_map, find_marker
from asciirpg.content.registry import ContentError, load_content
from asciirpg.content.xp_loader import XpImage, XpLayer, load_xp, save_xp, unicode_to_cp437
from asciirpg.game.components import Door, Exit, Npc, Position

from .helpers import content


@pytest.mark.parametrize("map_id", ["cavern", "depths1", "depths2"])
def test_shipped_maps_build(map_id):
    gmap = build_map(content(), map_id)
    assert gmap.walkable.any()
    for e in gmap.entities.values():
        p = e[Position]
        assert gmap.walkable[p.x, p.y], f"{e.uid} on a wall"


@pytest.mark.parametrize("map_id", ["cavern", "depths1", "depths2"])
def test_every_exit_and_spawn_is_reachable(map_id):
    """Roughened caves must stay connected (ignoring doors)."""
    from collections import deque

    gmap = build_map(content(), map_id)
    start = gmap.start or next(iter(gmap.exit_points.values()))
    seen = {start}
    q = deque([start])
    while q:
        x, y = q.popleft()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (x + dx, y + dy)
                if n not in seen and gmap.in_bounds(*n) and gmap.walkable[n]:
                    seen.add(n)
                    q.append(n)
    for e in gmap.entities.values():
        assert e[Position].xy in seen, f"{e.uid} unreachable"


def test_cavern_contents():
    gmap = build_map(content(), "cavern")
    assert gmap.start == (6, 18)
    assert gmap.dark
    npcs = {e.template for e in gmap.entities.values() if e.has(Npc)}
    assert npcs == {"stranger", "shadow_gazer", "trader"}  # '@' told apart by colour
    ex = gmap.entities["cavern:exit:down"][Exit]
    assert (ex.target_map, ex.arrive) == ("depths1", "up")
    door = next(e for e in gmap.entities.values() if e.has(Door))
    assert door.template == "great_door" and door[Door].locked
    assert [(t["id"], t["x"], t["y"]) for t in gmap.triggers] == [("beyond_the_door", 32, 6)]


def test_colour_keyed_spawns():
    d1 = build_map(content(), "depths1")
    templates = [e.template for e in d1.entities.values()]
    assert templates.count("goblin_chief") == 1 and templates.count("goblin") >= 5
    assert "old_tome" in templates
    d2 = build_map(content(), "depths2")
    assert d2.entities["depths2:cave_mother@48,6"].name == "the Cave Mother"
    assert "depths2:long_sword@32,4" in d2.entities


def test_terrain_colours_preserved():
    gmap = build_map(content(), "cavern")
    img = load_xp(content().map_path("cavern"))
    x, y = gmap.start
    assert np.array_equal(gmap.fg[x, y], img.layers[0].fg[x, y])


def _custom_data(tmp_path, terrain: list[str], marks: dict[tuple[int, int], tuple[str, tuple]]):
    """Copy shipped data, replace cavern.xp with a tiny custom map (needs '*', '>', '+' door, '^')."""
    root = tmp_path / "data"
    shutil.copytree(content().root, root)
    w, h = len(terrain[0]), len(terrain)
    l0, l1 = XpLayer.blank(w, h), XpLayer.blank(w, h)
    for y, row in enumerate(terrain):
        for x, ch in enumerate(row):
            l0.glyph[x, y] = unicode_to_cp437(ch)
            l0.fg[x, y] = (200, 200, 200)
    for (x, y), (ch, fg) in marks.items():
        l1.glyph[x, y] = unicode_to_cp437(ch)
        l1.fg[x, y] = fg
    save_xp(XpImage([l0, l1]), root / "maps" / "cavern.xp")
    return root


BASE_MARKS = {(1, 1): ("*", (255, 255, 255)), (4, 1): ("^", (255, 255, 255))}


def test_unknown_terrain_glyph_reported(tmp_path):
    root = _custom_data(tmp_path, ["#######", "#.Q..>#", "#######"], BASE_MARKS)
    with pytest.raises(ContentError, match="'Q'"):
        build_map(load_content(root), "cavern")


def test_unknown_marker_reported(tmp_path):
    marks = {**BASE_MARKS, (2, 1): ("Z", (1, 2, 3))}
    root = _custom_data(tmp_path, ["#######", "#....>#", "#######"], marks)
    with pytest.raises(ContentError, match="Z#010203"):
        build_map(load_content(root), "cavern")


def test_spawn_on_wall_reported(tmp_path):
    marks = {**BASE_MARKS, (0, 0): ("r", (9, 9, 9))}
    root = _custom_data(tmp_path, ["#######", "#....>#", "#######"], marks)
    with pytest.raises(ContentError, match="non-walkable"):
        build_map(load_content(root), "cavern")


def test_duplicate_marker_reported():
    l0 = XpLayer.blank(3, 1)
    l0.glyph[:] = unicode_to_cp437(">")
    with pytest.raises(ContentError, match="not unique"):
        find_marker([l0], ">", "t")
