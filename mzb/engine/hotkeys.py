"""Parse user-chosen shortcuts (``Alt+F10``) into RegisterHotKey values."""
from __future__ import annotations

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIERS = {
    "ctrl": MOD_CONTROL, "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN, "meta": MOD_WIN, "super": MOD_WIN,
}

_KEYS: dict[str, int] = {
    "space": 0x20, "tab": 0x09, "enter": 0x0D, "return": 0x0D,
    "backspace": 0x08, "esc": 0x1B, "escape": 0x1B,
    "pgup": 0x21, "pageup": 0x21, "pgdown": 0x22, "pagedown": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27,
    "down": 0x28, "print": 0x2C, "printscreen": 0x2C, "sysreq": 0x2C,
    "ins": 0x2D, "insert": 0x2D, "del": 0x2E, "delete": 0x2E,
    "pause": 0x13, "scrolllock": 0x91, "capslock": 0x14, "numlock": 0x90,
    "`": 0xC0, "~": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD,
    "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}
for _i in range(1, 25):
    _KEYS["f%d" % _i] = 0x70 + _i - 1
for _i in range(10):
    _KEYS[str(_i)] = 0x30 + _i
    _KEYS["num%d" % _i] = 0x60 + _i
for _i in range(26):
    _KEYS[chr(ord("a") + _i)] = 0x41 + _i


class HotkeyError(ValueError):
    """The shortcut text could not be turned into a Windows hotkey."""


def parse(text: str) -> tuple[int, int]:
    """``"Ctrl+Alt+R"`` -> ``(MOD_CONTROL | MOD_ALT, 0x52)``.

    A shortcut needs exactly one non-modifier key.  Function keys, Pause,
    Insert, Print Screen, Scroll Lock and the numpad may be used alone; a
    letter or digit needs at least one modifier so typing is never hijacked.
    """
    raw = str(text or "").strip()
    if not raw:
        raise HotkeyError("No shortcut set.")
    parts = [part.strip() for part in raw.replace(" ", "").split("+")]
    # "Ctrl++" style: a trailing empty part means the plus key itself.
    if raw.endswith("++"):
        parts = parts[:-2] + ["="]
    modifiers = 0
    key = None
    for part in parts:
        if not part:
            continue
        name = part.lower()
        if name in _MODIFIERS:
            modifiers |= _MODIFIERS[name]
            continue
        if key is not None:
            raise HotkeyError("Use one key plus modifiers, e.g. Alt+F10.")
        if name not in _KEYS:
            raise HotkeyError("Unsupported key in shortcut: %s" % part)
        key = _KEYS[name]
    if key is None:
        raise HotkeyError("Add a key after the modifiers, e.g. Alt+F10.")
    standalone = (
        0x70 <= key <= 0x87 or key in (0x13, 0x2C, 0x2D, 0x91)
        or 0x60 <= key <= 0x69
    )
    if not modifiers and not standalone:
        raise HotkeyError(
            "Letters, digits and symbols need Ctrl, Alt, Shift or Win so "
            "normal typing is not taken over."
        )
    return modifiers, key


def normalize(text: str) -> str:
    """Return a tidy label such as ``Ctrl+Alt+F9`` (or raise HotkeyError)."""
    modifiers, key = parse(text)
    names = []
    if modifiers & MOD_CONTROL:
        names.append("Ctrl")
    if modifiers & MOD_ALT:
        names.append("Alt")
    if modifiers & MOD_SHIFT:
        names.append("Shift")
    if modifiers & MOD_WIN:
        names.append("Win")
    label = None
    for name, code in _KEYS.items():
        if code == key:
            label = name
            break
    label = label or "VK%d" % key
    if len(label) == 1:
        label = label.upper()
    elif label.startswith("f") and label[1:].isdigit():
        label = label.upper()
    else:
        label = label[:1].upper() + label[1:]
    names.append(label)
    return "+".join(names)
