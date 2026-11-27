# -*- coding: utf-8 -*-
"""Looks for the overlay, the intro and the sounds.

Each look is a module with NAME, TITLE, SOUNDS and setup(sma), which returns three
classes (Overlay, Splash, Sound) with the same interface as the classes in
sot_map_analyzer.py. "classic" is the program's own look and has no module here.

The modules are imported only when a look is chosen. The imports are written out
one by one so that PyInstaller finds them.
"""


def _sonar():
    from . import sonar
    return sonar


def _sea_chart():
    from . import sea_chart
    return sea_chart


def _spyglass():
    from . import spyglass
    return spyglass


def _cipher():
    from . import cipher
    return cipher


def _impact():
    from . import impact
    return impact


def _mono():
    from . import mono
    return mono


def _deep_sea():
    from . import deep_sea
    return deep_sea


# key in settings.json -> (name shown to the user, loader); the order is the order of
# the menu and of the hotkey that cycles through the looks
LOOKS = [
    ("classic", "Classic", None),
    ("sonar", "Sonar", _sonar),
    ("sea_chart", "Sea Chart", _sea_chart),
    ("spyglass", "Spyglass", _spyglass),
    ("cipher", "Cipher", _cipher),
    ("impact", "Impact", _impact),
    ("mono", "Mono", _mono),
    ("deep_sea", "Deep Sea", _deep_sea),
]
DEFAULT = "sonar"             # new installations and a missing "skin" value
FALLBACK = "classic"          # broken "skin" value, or a look that raised an exception
KEYS = [k for k, _, _ in LOOKS]


def title(key):
    """Name of a look for the menu and the overlay; unknown keys give the fallback's name."""
    for k, t, _ in LOOKS:
        if k == key:
            return t
    return title(FALLBACK)


def next_look(current):
    """Key after `current`; unknown values start again at the first look after classic."""
    if current not in KEYS:
        return KEYS[1]
    return KEYS[(KEYS.index(current) + 1) % len(KEYS)]


def load(key, sma):
    """(Overlay, Splash, Sound) of a look. Sound is None for classic.
    Raises KeyError for an unknown key; any error of the look itself passes through."""
    for k, _, loader in LOOKS:
        if k == key:
            if loader is None:
                return sma.Overlay, sma.Splash, None
            return loader().setup(sma)
    raise KeyError(key)
