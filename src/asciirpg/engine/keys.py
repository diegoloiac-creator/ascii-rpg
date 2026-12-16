"""Key bindings. Change them here."""

from __future__ import annotations

from tcod.event import KeyDown, KeySym, Modifier

K = KeySym

MOVE_KEYS: dict[KeySym, tuple[int, int]] = {
    # arrows
    K.UP: (0, -1), K.DOWN: (0, 1), K.LEFT: (-1, 0), K.RIGHT: (1, 0),
    K.HOME: (-1, -1), K.END: (-1, 1), K.PAGEUP: (1, -1), K.PAGEDOWN: (1, 1),
    # numpad
    K.KP_1: (-1, 1), K.KP_2: (0, 1), K.KP_3: (1, 1), K.KP_4: (-1, 0),
    K.KP_6: (1, 0), K.KP_7: (-1, -1), K.KP_8: (0, -1), K.KP_9: (1, -1),
    # vi keys
    K.H: (-1, 0), K.J: (0, 1), K.K: (0, -1), K.L: (1, 0),
    K.Y: (-1, -1), K.U: (1, -1), K.B: (-1, 1), K.N: (1, 1),
}  # fmt: skip

WAIT_KEYS = {K.PERIOD, K.KP_5, K.CLEAR, K.SPACE}
CONFIRM_KEYS = {K.RETURN, K.KP_ENTER}
CANCEL_KEYS = {K.ESCAPE}
ARROW_UP = {K.UP, K.KP_8}
ARROW_DOWN = {K.DOWN, K.KP_2}
MENU_UP = ARROW_UP | {K.K}  # menus without letter shortcuts also accept vi keys
MENU_DOWN = ARROW_DOWN | {K.J}

# exploring-mode commands
PICKUP = {K.G, K.COMMA}
INVENTORY = K.I
DROP = K.D
CHARACTER = K.C
LOG_HISTORY = K.V
LOOK = K.X
CAST = K.Z
QUICKSAVE = K.F5
QUICKLOAD = K.F9


def shift(event: KeyDown) -> bool:
    return bool(event.mod & Modifier.SHIFT)


def letter_index(event: KeyDown) -> int | None:
    """a..z -> 0..25, or None."""
    if K.A <= event.sym <= K.Z:
        return int(event.sym) - int(K.A)
    return None
