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
# small preview of each look for the look picker (Ctrl+F10): its colours and fonts, taken
# from the look's own module. A look without an entry is shown with the fallback's preview.
PREVIEWS = {
    "classic": {"bg": "#061014", "panel": "#0b1c22", "line": "#12343d", "accent": "#2ff3e0",
                "text": "#e8fffb", "muted": "#3d8f8a", "name_font": ("Consolas", "bold"),
                "coord_font": ("Consolas", "bold")},
    "sonar": {"bg": "#050d11", "panel": "#0a1a20", "line": "#12343d", "accent": "#2ff3e0",
              "text": "#e8fffb", "muted": "#5aa9a3", "name_font": ("Bahnschrift", "bold"),
              "coord_font": ("Bahnschrift", "bold"), "ring": True},
    "sea_chart": {"bg": "#d6c394", "panel": "#e6d7b2", "line": "#a98a55", "accent": "#9c2f1f",
                  "text": "#2e2014", "muted": "#46341f", "name_font": ("Palatino Linotype", "bold"),
                  "coord_font": ("Palatino Linotype", "bold")},
    "spyglass": {"bg": "#0b1420", "panel": "#101c2a", "line": "#7a5c22", "accent": "#c9a24a",
                 "text": "#f3ead2", "muted": "#a8843a", "name_font": ("Georgia", "bold"),
                 "coord_font": ("Bahnschrift", "bold"), "ring": True},
    "cipher": {"bg": "#0c0c0e", "panel": "#141416", "line": "#2a2a2e", "accent": "#e2b857",
               "text": "#f2ecdc", "muted": "#a38d57", "name_font": ("Georgia", "bold"),
               "coord_font": ("Bahnschrift", "bold")},
    "impact": {"bg": "#0a0a0c", "panel": "#17171a", "line": "#2a2a2e", "accent": "#ffe500",
               "text": "#ffffff", "muted": "#b4b4b4", "name_font": ("Impact", ""),
               "coord_font": ("Bahnschrift", "bold")},
    "mono": {"bg": "#0e0e0e", "panel": "#161616", "line": "#3a3a3a", "accent": "#f4f4f4",
             "text": "#f4f4f4", "muted": "#9a9a9a", "name_font": ("Segoe UI Semibold", ""),
             "coord_font": ("Segoe UI Light", "")},
    "deep_sea": {"bg": "#020a12", "panel": "#031018", "line": "#0b2a33", "accent": "#5cffb0",
                 "text": "#e9fffa", "muted": "#5fa39a", "name_font": ("Bahnschrift", "bold"),
                 "coord_font": ("Bahnschrift", "bold"), "ring": True},
}
DEFAULT = "sonar"             # new installations and a missing "skin" value
FALLBACK = "classic"          # broken "skin" value, or a look that raised an exception
KEYS = [k for k, _, _ in LOOKS]


def title(key):
    """Name of a look for the menu and the overlay; unknown keys give the fallback's name."""
    for k, t, _ in LOOKS:
        if k == key:
            return t
    return title(FALLBACK)


def preview(key):
    """Colours and fonts of a look for the look picker; unknown looks get the fallback's."""
    return dict(PREVIEWS.get(key) or PREVIEWS[FALLBACK])


def next_look(current):
    """Key after `current`; unknown values start again at the first look after classic."""
    if current not in KEYS:
        return KEYS[1]
    return KEYS[(KEYS.index(current) + 1) % len(KEYS)]


def prev_look(current):
    """Key before `current`; unknown values as in next_look."""
    if current not in KEYS:
        return KEYS[1]
    return KEYS[(KEYS.index(current) - 1) % len(KEYS)]


def load(key, sma):
    """(Overlay, Splash, Sound) of a look. Sound is None for classic.
    Raises KeyError for an unknown key; any error of the look itself passes through."""
    for k, _, loader in LOOKS:
        if k == key:
            if loader is None:
                return sma.Overlay, sma.Splash, None
            return loader().setup(sma)
    raise KeyError(key)
