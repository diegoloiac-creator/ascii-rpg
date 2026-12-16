# The Sunless Hall

An ASCII dungeon crawler in the style of *Rogue* (1980): grid movement, bump-to-attack,
turn-based combat, field of view. It is **not** a roguelike: maps are handcrafted in
REXPaint, the world persists, there's dialogue, quests and shops, and you can save anywhere.
Death sends you back to your last save.

You wake up in a dark and dangerous cave that nobody seems able to leave. The only way out
is the locked Great Door, and the key lies in the deep with the Cave Mother.

## Running

Requires [uv](https://docs.astral.sh/uv/) (it fetches Python 3.12+ and dependencies).

```sh
uv run python -m asciirpg            # play
uv run pytest                        # tests
uv run ruff check . && uv run ruff format .
```

Debug flags: `--new` skips the title screen, `--font terminal16x16_gs_ro.png` switches the
font, and `--keys 'lll\n' --frames 3 --screenshot out.png` feeds keys and saves a screenshot
(handy for quick visual checks).

## Controls

| Action | Keys |
|---|---|
| Move / attack | arrows, numpad, or `h j k l y u b n` (vi) |
| Wait a turn | `.` `space` `numpad 5` |
| Open door / talk to NPC | walk into it |
| Use stairs / exits | walk onto them |
| Pick up | `g` or `,` |
| Inventory (use / equip / unequip) | `i` |
| Drop | `d` |
| Character sheet & quest log | `c` |
| Message history | `v` |
| Cast a spell (type its name) | `z` |
| Look | `x` |
| Quick save / quick load (slot 1) | `F5` / `F9` |
| Pause menu (save, load, quit) | `Esc` |
| Help | `?` |

In menus, use arrows + Enter, or press the letter or number shown. In the shop, `Tab`
switches between Buy and Sell. When targeting, move the cursor and press Enter. In the
spell prompt, type any words; `Tab` cycles through the spells you have read.

## Project layout

```
data/                      CONTENT, no code
  defs/legend.yaml         .xp glyph/colour -> terrain tile or entity
  defs/{monsters,items,npcs,features,quests,shops,progression}.yaml
  dialogue/<id>.yaml       one conversation tree per file
  maps/<id>.xp + <id>.yaml REXPaint map + metadata
assets/fonts/              CP437 tilesheets (16x16 grid)
tools/gen_placeholder_maps.py
src/asciirpg/
  engine/                  tcod window, render, input, state stack (states/*)
  game/                    pure logic: entity/components, actions, combat, ai, turns,
                           world, travel, inventory, progression, quests, dialogue, shop
  content/                 YAML registry + validation, .xp loader, map builder,
                           entity factory, condition/effect scripting
  persistence/save.py      World <-> JSON
tests/
```

`game/` never imports `engine/`. Logic asks the UI for things (open a shop, start a
dialogue, autosave) through `game.ui_requests`.

**Turns.** The player acts, then every monster on the map gets energy equal to the
action cost × its `speed`/100, and acts once per 100 energy. At the default speed of
100 that means one action each. A skeleton at speed 90 skips roughly every tenth turn.

**Stats.** The player has five attributes. Each level gives fixed HP plus points to
allocate, either on the level-up screen or later from the character sheet (`c`).

| Attribute | Effect |
|---|---|
| Strength | +1 attack (damage) per point |
| Accuracy | +5% hit chance per point, for weapons **and** spells |
| Agility | +1 evasion: enemies hit 5% less often per point |
| Constitution | +3 max HP; +1 defense per 4; faster HP regen (every 10 − CON turns); +1 max MP per 2 |
| Charm | Shop prices −5% (buy) / +3% (sell) per point above 3; unlocks `stat` dialogue choices |

Equipment can add to any attribute or derived stat (`equip:` in `items.yaml`).

**Combat.** Hit chance is 80% + 5% × (accuracy − evasion), clamped to 5–95%. Damage is
attack ±25%, minus defense, with a minimum of 1. Monster accuracy and evasion use the
same scale, where 3 is average (`game/combat.py`).

**Magic.** Press `z` and type any words. If they name a spell in `spells.yaml`, by id, name
or alias, it is cast:

- A spell you have **read** (from a page, tome, or NPC) succeeds 80% of the time.
- One you haven't read succeeds only 20% of the time, capped at 35%.
- Either way, ±5% per point of Accuracy vs. the target's evasion.
- Mana is spent even when the spell fizzles.
- Words that aren't a spell do nothing and waste the turn.
- The UI never reveals whether an unknown word is a real spell: anything except a known
  self-spell asks for a target first.

Mana regenerates slowly (`game/magic.py`).

## Adding content

All content is validated on startup. A typo such as a misspelled item id in a shop, a
dialogue `goto` to a missing node, or an exit to an unknown map stops the game with a
list of what's wrong.

### Maps

1. Draw `data/maps/<id>.xp` in REXPaint with **two layers**:
   - **Layer 0, terrain.** Each glyph must appear under `terrain:` in
     `data/defs/legend.yaml`, which decides if a tile is walkable and/or transparent.
     The colours you paint are what the game shows. Blank cells are solid rock.
   - **Layer 1, markers.** Glyphs here spawn entities through `spawns:` in the legend,
     or mark positions used by the map YAML (start point, exits).
2. Legend keys are either a glyph (`"g"`) or a glyph plus an **exact** foreground colour
   (`"g#ff3030"`). The colour-specific key wins. For example, a red `g` is the goblin
   chief, each NPC `@` has its own colour, and a blue `+` on terrain is the locked Great Door.
   REXPaint colours must match the hex exactly.
3. Doors: a `+` on the terrain layer spawns a door entity (see `terrain:` in the legend).
4. Create `data/maps/<id>.yaml`:

```yaml
name: The Dripping Tunnels
music: cave_deep            # placeholder, not played yet
dark: true                  # false = fully lit, no FOV (towns)
start: {marker: "*"}        # only the starting map needs this; or {at: [x, y]}
triggers:                   # optional: story events when the player steps on a cell
  - id: beyond_the_door     # unique within the map
    marker: "^"             # or at: [x, y]
    once: true              # default; remembered in the save
    if: [{has_item: great_key}]   # optional conditions
    do: [{set_flag: escaped}, {show_text: ending}]
legend:                     # optional per-map overrides of spawns:
  "k": skeleton
exits:
  - {id: up,   marker: "<", to: cavern,  arrive: down}
  - {id: down, at: [55, 29], to: depths2, arrive: up}
```

An exit's `marker` is looked up on layer 1 first, then layer 0, and must match exactly
one cell. Walking onto an exit moves you to the exit named in `arrive` on the target map.
Every transition also writes the autosave.

The placeholder maps come from `uv run python tools/gen_placeholder_maps.py`. It never
overwrites existing `.xp` files unless you pass `--force`, so your hand-drawn maps are safe.

### Monsters (`data/defs/monsters.yaml`)

```yaml
skeleton:
  name: skeleton
  glyph: s
  color: [225, 225, 200]      # or "#e1e1c8"
  hp: 16
  power: 7
  defense: 2                  # optional: defense, accuracy, evasion (default 0)
  xp: 12
  ai: chase                   # chase | wander | idle
  sight: 7
  speed: 90                   # 100 = normal
  gold: [1, 6]                # dropped on death
  drops: [{item: healing_potion, chance: 0.15}]
  on_death: [{set_flag: skeleton_dead}]   # any effects (see below)
```

Then add a layer-1 marker for it in `legend.yaml` (or in the map's `legend:`).

### Items (`data/defs/items.yaml`)

- `use:` holds the effects that run when the item is used.
- `target: {range: N}` opens the targeting cursor.
- `verb:` sets the message, e.g. `read` gives "You read the torn page."
- `equip: {slot: weapon|armor|ring, ...}` makes the item wearable. Any of `power`, `defense`,
  `max_hp`, `max_mp`, `evasion`, `strength`, `accuracy`, `agility`, `constitution`, and
  `charm` can be added as bonuses.
- `gold: N` makes it a gold pile.
- Spell books are ordinary items with `use: [{teach_spell: firebolt}]`.

### Spells (`data/defs/spells.yaml`)

```yaml
firebolt:
  name: Firebolt
  aliases: [fire bolt]       # other spellings that work when typed
  mp: 6
  target: {range: 7}         # omit for self-cast spells (heal, light...)
  effects: [{damage: [11, 17]}]
```

Players learn spells through the `teach_spell` effect, from an item's `use:` or from a
dialogue `do:`. Starting spells go in `progression.yaml` under `player.spells`.

### Story texts (`data/defs/texts.yaml`)

These are full-window texts: the intro, notes, and the ending. Show one with the effect
`show_text: <id>` from a dialogue, an item, a trigger, a death, or `player.on_start`.

```yaml
intro:
  title: Darkness
  body:
    - You wake up in a dark and dangerous cave.
    - Second paragraph...
```

### NPCs, shops, quests

- `npcs.yaml`: `dialogue: <file id>` and, optionally, `shop: <shop id>`.
- `shops.yaml`: `stock` (unlimited) and `sell_rate`.
- `quests.yaml`: `complete_if` conditions (checked every turn), `journal` text for each
  status, and `rewards` (gold, xp, items), which the `reward_quest` effect hands out.
  Status goes `not_started → active → complete → rewarded`.
- `progression.yaml` sets the player's starting attributes, HP, MP, items, spells, and
  `on_start` effects (the intro text and first quest). It also holds the level table: total
  XP per level, the fixed HP gain, and the points to allocate.

### Dialogue (`data/dialogue/<id>.yaml`)

```yaml
start: root
nodes:
  root:
    branch:                          # optional: first match redirects immediately
      - {if: [{has_item: great_key}], goto: key}
    text: "Hello, traveler."         # string, or list of paragraphs
    do: [{set_flag: met_stranger}]   # optional: effects on entering this node
    choices:
      - text: "Come on, trust me."
        if: [{stat: [charm, 6]}]     # hidden unless all conditions hold
        do: [{set_flag: persuaded}]
        goto: almost                 # node id, or `end`
      - {text: "Bye.", goto: end}
```

A node with no visible choices shows `[Continue]`, which ends the conversation.

**Conditions** (a list means all must hold):
`flag: f` · `not_flag: f` · `flag_is: [f, value]` · `has_item: id | [id, n]` ·
`quest: [id, not_started|active|complete|rewarded]` · `gold: n` · `level: n` ·
`stat: [strength|accuracy|agility|constitution|charm, n]` · `knows_spell: id` ·
`any: [...]` · `not: [...]`

**Effects** (run in order):
`set_flag: f | [f, value]` · `clear_flag: f` · `give_item: id | [id, n]` · `take_item` ·
`give_gold: n` · `take_gold: n` · `give_xp: n` · `heal: n` · `restore_mp: n` ·
`damage: n | [lo, hi]` (needs a target) · `start_quest` · `complete_quest` · `reward_quest` ·
`message: text | [text, colour]` · `open_shop: shop_id` · `teach_spell: id` ·
`reveal: radius` · `show_text: text_id`

## Saves

Saves are JSON files in `saves/`: `autosave`, plus `slot1` to `slot3`. Each one stores the
player, flags, quests, message log, turn, RNG state, and, for every **visited** map, its
explored mask and entities (dead monsters become corpses, doors stay open, picked-up
items are gone). Terrain is not saved, so you can redraw a map without breaking saves.
Entities left inside a newly drawn wall get nudged to the nearest floor tile. Writes are
atomic. The `version` field plus `persistence/save.py:migrate()` handle future format
changes.

## Fonts

The default `terminal10x16_gs_ro.png` and the alternative `terminal16x16_gs_ro.png` come
from the [libtcod](https://github.com/libtcod/libtcod) repository (BSD-3-Clause). Any 16×16
CP437 sheet works: drop it in `assets/fonts/` and pass `--font`.
