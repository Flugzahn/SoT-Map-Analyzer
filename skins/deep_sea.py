# -*- coding: utf-8 -*-
"""Deep sea skin: light in the dark.

The island rises glowing out of dark water. One motion idea: light that spreads
(light cone, caustics, light rings, rising particles).

Implementation notes:
- The water (gradient with rounded corners) is drawn by Tk from a few polygon bands: a full
  580x446 PhotoImage alone would already exceed the per-frame pixel budget.
- Soft light is PNG with alpha, computed once and kept (coordinate glow and caustics on first
  show, rings as cached stages per cell). Every alpha image is multiplied by an inner mask
  that drops to zero at least 3 px before the window edge.
- After 1200 ms everything stands still (particles stop, no breathing marker). Particles
  avoid blocked areas around every text (estimated box plus 6 px), the map, the island image
  and the capsules of the pages.
- At most 15 newly computed images above 10 000 px per second: island image in six stages,
  rings one stage every 86 ms (seven), caustics and glow once per session.
- Animation only through the frame chain; every show_* method and hide() start with stop().
"""
import math
import random

import cv2
import numpy as np

from .sound import SoundBase, echo, envelope, glide, lowpass, mix, normalize, sine
from .frames import FrameChain
from .sonar import _place_numbers, _wrap

NAME = "deep_sea"
TITLE = "Deep Sea"
LOOPS = {}                          # no looping sound after the entrance

# Colors: lead color bioluminescent green, amber accent for an unsure result
TOP, BOTTOM = "#020a12", "#06202b"
GLOW, VIOLET, TEXT, MUTED, DIM = "#5cffb0", "#7a6bff", "#e9fffa", "#5fa39a", "#e0b04a"
MAP_LINE = "#0b2a33"
BAND = "#0c3236"                    # row and column of the matched cell
BAND_DIM = "#2a2614"
EDGE = "#01050a"                    # dark outer line of the shaped window
PANEL = "#031018"                   # background of the island frame and the capsules
BRIGHT = "#f4fffa"                  # head of the glowing bar, light dots
ERROR_RED = "#ff6b7a"
KEY = "#ff00fe"

DARK = "#021015"                    # text on a glowing capsule
LINE = "#14404a"                    # outline of a quiet capsule
SEPARATOR = "#103038"

W, H0 = 580, 380
BAR_H = 45                          # bar with the navigation keys at the bottom of both pages
MENU_PAGE_H = 370                   # menu and "Move overlay", whatever the number of rows
MENU_TOP, MENU_ROWS_H = 56, 232     # first row, height shared by all rows
HIST_PAGE_H = 644                   # history page, the same for every number of islands
MX, MY, MC = 24, 52, 11             # its map: left, top, size of a cell
MG = MC * 26
IX0, IX1 = 346, 556                 # fill level, length and the two actions: left and right edge
SORT_Y0, SORT_Y1 = 134, 248
CLEAR_Y0, CLEAR_Y1 = 258, 338
LY, LOG_ROW, LOG_ROWS = 368, 45, 5  # logbook: top, pitch, rows per column
PARTICLES_MS = 1150                 # the particles of a page come to rest
ROUTE_MS = 600                      # the route is drawn, whatever the number of islands
SW, SH = 760, 420                   # intro
RADIUS = 18
COORD_X, COORD_Y = 104, 116         # center of the light pool behind the coordinate

F_NAME = ("Bahnschrift", 22, "bold")
F_NAME_M = ("Bahnschrift", 17, "bold")
F_NAME_L = ("Bahnschrift", 16, "bold")    # from 21 characters: headroom for the wider Windows font
F_COORD = ("Bahnschrift", 44, "bold")
F_LABEL = ("Segoe UI", 8)
F_LABEL_B = ("Segoe UI", 8, "bold")
F_VALUE = ("Segoe UI", 10, "bold")
F_VALUE9 = ("Segoe UI", 9, "bold")
F_SMALL = ("Segoe UI", 9)
F_KEY = ("Consolas", 9, "bold")
F_SCAN = ("Bahnschrift", 14)
F_HEAD = ("Bahnschrift", 16, "bold")
F_TEXT = ("Segoe UI", 10)
F_TITLE = ("Bahnschrift", 32, "bold")

# Map in the result: 26 x 8 px, bottom edge of the values at y=340
GX, GY, CELL = 326, 40, 8
DX0, DX1 = 204, 556                 # data block below the map (full width right of the island image)
RING_STEP = 86                      # seven ring stages; with six island stages at most 15 images > 10 000 px per s
FOOTER = 8                          # footer: center 8 px above the bottom edge (y=372 at 380)


# ----------------------------------------------------------------------------
# Sounds (at most 400 ms, loudest point in the first 80 ms, little energy above 4 kHz)
# ----------------------------------------------------------------------------
def _blip(f, ms, f1=None):
    x = glide(f, f1, ms) if f1 else sine(f, ms)
    return envelope(x, 6, ms - 6, "cos")


def _decay(x, half_ms):
    """Exponential decay: the loudest point stays at the front."""
    t = np.arange(len(x)) / 44100.0
    return x * np.power(0.5, t * 1000.0 / half_ms)


def _k_scan():
    # 500 -> 700 Hz, 80 ms, lowpass 1500, echo squeezed into two repeats 24 ms apart
    x = lowpass(_blip(500, 80, 700), 1500)
    x = echo(x, 24, 0.35, repeats=2)
    return normalize(envelope(x, 0, 10, "cos"), -16.0)


def _k_sure():
    # three rising blips, starting at 0/110/220 ms, each quieter than the previous one
    parts = []
    for k, (f, a) in enumerate(((600, 1.0), (800, 0.72), (1200, 0.55))):
        parts.append(np.concatenate([np.zeros(int(44100 * 0.110 * k)), a * _blip(f, 60)]))
    x = lowpass(mix(*parts), 2500)
    x = echo(x, 45, 0.3, repeats=2)
    return normalize(envelope(x, 0, 12, "cos"), -15.0)


def _k_unsure():
    n = int(44100 * 0.250)
    t = np.arange(n) / 44100.0
    f = 300 + 15 * np.sin(2 * math.pi * 12 * t)
    x = np.sin(2 * math.pi * np.cumsum(f) / 44100.0)
    x = _decay(envelope(x, 14, 80, "cos"), 140)
    x = lowpass(x, 900)
    return normalize(envelope(x, 0, 8, "cos"), -16.0)


def _k_ready():
    x = mix(sine(330, 380), 0.7 * sine(495, 380))
    x = _decay(envelope(x, 40, 200, "cos"), 220)
    return normalize(x, -16.0)


def _k_none():
    x = lowpass(envelope(sine(260, 120), 8, 70, "cos"), 900)
    return normalize(envelope(x, 0, 6, "cos"), -17.0)


def _k_open():
    return normalize(lowpass(_blip(600, 60, 900), 2500), -18.0)


def _k_close():
    return normalize(lowpass(_blip(900, 60, 600), 2500), -18.0)


def _k_switch():
    b = _blip(900, 40)
    x = np.concatenate([b, np.zeros(int(44100 * 0.050)), 0.7 * b])
    return normalize(lowpass(x, 2500), -19.0)


SOUNDS = {"scan": _k_scan, "sure": _k_sure, "unsure": _k_unsure, "ready": _k_ready,
           "none": _k_none, "open": _k_open, "close": _k_close, "switch": _k_switch}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def _rgb(h):
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _hex(r, g, b):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in (r, g, b))


def _mix(a, b, f):
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    f = max(0.0, min(1.0, f))
    return _hex(ra + (rb - ra) * f, ga + (gb - ga) * f, ba + (bb - ba) * f)


def _ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def _progress(t, a, b):
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    return (t - a) / float(b - a)


def _png(bgra):
    return cv2.imencode(".png", np.ascontiguousarray(bgra))[1].tobytes()


def _ppm(rgb):
    h, w = rgb.shape[:2]
    return b"P6 %d %d 255\n" % (w, h) + np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()


def _cell(grid):
    try:
        parts = grid.split("-")
        col = ord(parts[0].strip()[0].upper()) - 65
        row = int(parts[1]) - 1
        if 0 <= col < 26 and 0 <= row < 26:
            return col, row
    except Exception:
        pass
    return None


def _corner_rows(r):
    """Indent per row of a rounded corner, merged into groups with the same indent."""
    groups = []
    for y in range(r):
        dy = r - (y + 0.5)
        inset = int(round(r - math.sqrt(max(0.0, r * r - dy * dy))))
        if groups and groups[-1][2] == inset:
            groups[-1][1] = y + 1
        else:
            groups.append([y, y + 1, inset])
    return groups


def _rounded(x0, y0, x1, y1, r, n=5):
    """Rectangle with arc corners as a point list (polygon without smooth): clean 1 px edge."""
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90.0 * k / n)
            pts += [round(cx + r * math.cos(a), 1), round(cy + r * math.sin(a), 1)]
    return pts


def _text_box(x, y, text, font, anchor="center", width=None):
    """Roughly estimated box of a text (without measuring it): used for the particle no-go areas."""
    size = font[1] if font[1] > 0 else -font[1] * 0.75
    px = size * 1.333
    bold = len(font) > 2 and "bold" in font[2]
    lines = str(text).split("\n")
    box_w = max(len(z) for z in lines) * px * (0.70 if bold else 0.62)
    n = len(lines)
    if width:
        n = sum(max(1, int(math.ceil(len(z) * px * 0.6 / width))) for z in lines)
        box_w = min(box_w, width)
    box_h = n * px * 1.3
    if "w" in anchor:
        x0 = x
    elif "e" in anchor:
        x0 = x - box_w
    else:
        x0 = x - box_w / 2.0
    if anchor.startswith("n"):
        y0 = y
    elif anchor.startswith("s"):
        y0 = y - box_h
    else:
        y0 = y - box_h / 2.0
    return (x0, y0, x0 + box_w, y0 + box_h)


def _width(text, font):
    """Rough width of a short line in px, on the wide side, never measured."""
    size = font[1] if font[1] > 0 else -font[1] * 0.75
    if font[0] == "Consolas":
        return len(text) * 0.6 * size * 1.333
    em = 0.0
    for ch in text:
        if ch in " .,:;'!|iljIft()-\u00b7":
            em += 0.34
        elif ch in "MWmw@\u0416\u0428\u0429\u042e\u041c\u0424\u042b\u0436\u0448\u0449\u044e\u043c\u0444\u044b\u03c9":
            em += 0.88
        elif ch.isupper():
            em += 0.70
        else:
            em += 0.58
    return em * size * 1.333 * (1.04 if "bold" in font[2:] else 1.0)


def _fit(text, room, font):
    """Shortens text with an ellipsis until it fits into room px."""
    if _width(text, font) <= room:
        return text
    n = len(text)
    while n > 3 and _width(text[:n - 1] + "\u2026", font) > room:
        n -= 1
    return text[:n - 1].rstrip() + "\u2026"


def _largest(text, room, family, sizes, bold=True):
    """The largest font in which text fits into room, otherwise the smallest."""
    fonts = [(family, p, "bold") if bold else (family, p) for p in sizes]
    return next((f for f in fonts if _width(text, f) <= room), fonts[-1])


def _lines(text, room, family, sizes):
    """The largest font in which text fits into two lines: (font, lines), shortened only at the smallest."""
    for p in sizes:
        font = (family, p, "bold")
        out = _wrap(text, room, lambda t: _width(t, font), 2)
        if out:
            return font, out
    return font, [_fit(text, room, font)]


class _Mask:
    """Inner mask per window size: 1 inside, 0 from 3 px before the edge and in the corners."""

    def __init__(self):
        self.cache = {}

    def fetch(self, w, h):
        m = self.cache.get((w, h))
        if m is None:
            full = np.zeros((h, w), np.uint8)
            cv2.rectangle(full, (RADIUS, 0), (w - 1 - RADIUS, h - 1), 255, -1)
            cv2.rectangle(full, (0, RADIUS), (w - 1, h - 1 - RADIUS), 255, -1)
            for cx, cy in ((RADIUS, RADIUS), (w - 1 - RADIUS, RADIUS), (RADIUS, h - 1 - RADIUS),
                           (w - 1 - RADIUS, h - 1 - RADIUS)):
                cv2.circle(full, (cx, cy), RADIUS, 255, -1)
            d = cv2.distanceTransform(full, cv2.DIST_L2, 3)
            m = np.clip((d - 4.0) / 8.0, 0.0, 1.0).astype(np.float32)
            self.cache[(w, h)] = m
        return m

    def crop(self, w, h, x0, y0, bw, bh):
        m = self.fetch(w, h)
        out = np.zeros((bh, bw), np.float32)
        ax0, ay0 = max(0, x0), max(0, y0)
        ax1, ay1 = min(w, x0 + bw), min(h, y0 + bh)
        if ax1 > ax0 and ay1 > ay0:
            out[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = m[ay0:ay1, ax0:ax1]
        return out


MASK = _Mask()


def _alpha_image(tk, tint, alpha):
    """alpha: float 0..1 (h, w) -> PhotoImage (PNG with alpha) in one color."""
    r, g, b = _rgb(tint)
    h, w = alpha.shape
    bgra = np.empty((h, w, 4), np.uint8)
    bgra[:, :, 0] = b
    bgra[:, :, 1] = g
    bgra[:, :, 2] = r
    bgra[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return tk.PhotoImage(data=_png(bgra), format="PNG")


def _radial(size, sigma):
    c = (size - 1) / 2.0
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    return np.exp(-((x - c) ** 2 + (y - c) ** 2) / (2.0 * sigma * sigma))


def _distance(size):
    c = (size - 1) / 2.0
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    return np.sqrt((x - c) ** 2 + (y - c) ** 2)


class _Particles:
    """Floating particles: rise 8-20 px/s, sway sideways +-3 px; never inside a blocked area."""

    def __init__(self, n, w, h, seed):
        rnd = random.Random(4242)
        for _ in range(seed * 7):           # each view gets a different, fixed slice of the sequence
            rnd.random()
        self.w, self.h = w, h
        self.y0, self.y1 = 28.0, h - 28.0
        self.specs = []
        for _ in range(n):
            self.specs.append((rnd.uniform(16, w - 16), rnd.uniform(self.y0, self.y1), rnd.choice((1, 1, 2)),
                               rnd.uniform(8, 20), rnd.uniform(0, 2 * math.pi), rnd.uniform(2200, 4200),
                               rnd.random()))
        self.ids = []
        self.blocked = []

    def create(self, cv, tints, t=0):
        self.ids = []
        for i, d in enumerate(self.specs):
            f = tints[0] if d[6] < 0.6 else tints[1]
            self.ids.append(cv.create_oval(-9, -9, -8, -8, fill=f, outline="", tags=("teilchen",)))

    def is_free(self, x, y, r):
        for (x0, y0, x1, y1) in self.blocked:
            if x0 - r <= x <= x1 + r and y0 - r <= y <= y1 + r:
                return False
        return True

    def position(self, cv, t):
        span = self.y1 - self.y0
        for oid, (x0, y0, r, v, ph, per, _) in zip(self.ids, self.specs):
            y = self.y0 + ((y0 - self.y0 - v * t / 1000.0) % span)
            x = x0 + 3.0 * math.sin(ph + 2 * math.pi * t / per)
            if self.is_free(x, y, r):
                cv.coords(oid, x - r, y - r, x + r, y + r)
            else:
                cv.coords(oid, -9, -9, -8, -8)      # parked outside the window


def _water(cv, w, h, bottom):
    """Gradient TOP -> bottom with round corners and a dark outer line, using few Tk polygons."""
    g = _corner_rows(RADIUS)
    # outer line: stepped polygon of the full shape in EDGE
    left = []
    for y0, y1, e in g:
        left += [(e, y0), (e, y1)]
    pts = left + [(0, h - RADIUS)]
    for y0, y1, e in reversed(g):
        pts += [(e, h - y1), (e, h - y0)]
    right = [(w - x, y) for (x, y) in reversed(pts)]
    poly = [c for p in pts + right for c in p]
    cv.create_polygon(*poly, fill=EDGE, outline="")
    # inner area, inset by 1 px: indent per row
    gi = _corner_rows(RADIUS - 1)
    inset = [0] * h
    for y0, y1, e in gi:
        for y in range(y0, y1):
            inset[1 + y] = e
            inset[h - 2 - y] = e

    def band(ya, yb):
        lp, rp = [], []
        y = ya
        while y < yb:
            e = inset[y]
            y2 = y
            while y2 < yb and inset[y2] == e:
                y2 += 1
            lp += [(1 + e, y), (1 + e, y2)]
            rp += [(w - 1 - e, y), (w - 1 - e, y2)]
            y = y2
        return [c for p in lp + list(reversed(rp)) for c in p]

    tint = lambda y: _mix(TOP, bottom, y / float(h))
    step = 24
    y = 1
    while y < h - 1:
        y1 = min(h - 1, y + step)
        # one pixel overlap with the next band so no gap is ever left
        cv.create_polygon(*band(y, min(h - 1, y1 + 1)), fill=tint((y + y1) / 2.0), outline="")
        y = y1


# ----------------------------------------------------------------------------
# Skin
# ----------------------------------------------------------------------------
def setup(sma):
    tr = sma.tr
    short = sma._short

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    class _RootHolder:
        def __init__(self, window):
            self.root = window

    def no_focus(window):
        # Overlay._no_focus works on obj.root
        sma.Overlay._no_focus(_RootHolder(window))

    def accent(color):
        if color == sma.CYAN:
            return GLOW
        if color == sma.RED:
            return ERROR_RED
        return DIM

    # ------------------------------------------------------------------------
    # Overlay
    # ------------------------------------------------------------------------
    class Overlay(sma.Overlay):
        sound = None

        def __init__(self, tk, mon):
            self.tk = tk
            self.h = H0
            self.w = W
            self.spot = (mon, "r")
            self.view = None
            self.visible = False
            self.hide_job = None
            self.pulse_job = None
            self.map_box = None
            self.root = tk.Tk()
            r = self.root
            r.overrideredirect(True)
            r.attributes("-topmost", True)
            r.attributes("-alpha", 0.97)
            r.attributes("-transparentcolor", KEY)
            r.configure(bg=KEY)
            self.place(mon, "r")
            self.cv = tk.Canvas(r, width=W, height=H0, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(r)
            self.cache = {}             # immutable light images, computed once
            self.route_key = None       # what the history page showed last
            self.route_light = None     # the light along its route
            self.images = {}            # keep references to the images on screen, or Tk shows nothing
            r.withdraw()
            r.update_idletasks()
            no_focus(r)

        # --- Window ----------------------------------------------------------
        def place(self, mon, side="r"):
            self.spot = (mon, side)
            x = mon["left"] + (mon["width"] - self.w - 24 if side == "r" else 24)
            self.root.geometry("%dx%d+%d+%d" % (self.w, self.h, x, mon["top"] + 24))

        def _resize(self, h):
            if h != self.h:
                self.h = h
                self.cv.config(height=h)
                self.place(*self.spot)

        def _play(self, name):
            if self.sound:
                self.sound.play(name)

        def _stop(self):
            self.chain.stop()
            if self.hide_job:
                try:
                    self.root.after_cancel(self.hide_job)
                except Exception:
                    pass
                self.hide_job = None

        def _show(self, seconds):
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            no_focus(self.root)
            self.visible = True
            if seconds is not None:
                self.hide_job = self.root.after(int(seconds * 1000), self.hide)

        def hide(self):
            self._stop()
            was_visible = self.visible
            self.visible = False
            self.view = None
            self.root.withdraw()
            self.images = {}
            if was_visible:
                self._play("close")

        def _background(self, h, dim=False, n_particles=20, seed=7):
            c = self.cv
            self._resize(h)
            c.delete("all")
            self.images = {}
            _water(c, W, h, BOTTOM)
            self.particles = _Particles(n_particles, W, h, seed)
            if dim:
                tints = (_mix(DIM, BOTTOM, 0.55), _mix(DIM, BOTTOM, 0.35))
            else:
                tints = (_mix(GLOW, BOTTOM, 0.62), _mix(GLOW, BOTTOM, 0.45))
            self.particles.create(c, tints)

        def _block(self, x0, y0, x1, y1):
            self.particles.blocked.append((x0 - 6, y0 - 6, x1 + 6, y1 + 6))

        def _text(self, x, y, text, font, fill, anchor="center", width=None, **kw):
            """create_text that also blocks the area for the particles."""
            opt = dict(text=text, font=font, fill=fill, anchor=anchor, tags=("text",))
            if width:
                opt["width"] = width
            opt.update(kw)
            oid = self.cv.create_text(x, y, **opt)
            self._block(*_text_box(x, y, text, font, anchor, width))
            return oid

        def _placeholder(self):
            if "leer" not in self.cache:
                self.cache["leer"] = self.tk.PhotoImage(data=_ppm(np.zeros((1, 1, 3), np.uint8)), format="PPM")
            return self.cv.create_image(0, 0, anchor="nw", image=self.cache["leer"], state="hidden",
                                        tags=("licht",))

        def _set_image(self, oid, slot, frame, x=None, y=None):
            self.images[slot] = frame
            self.cv.itemconfig(oid, image=frame, state="normal")
            if x is not None:
                self.cv.coords(oid, x, y)

        def _particle_chain(self, running=True, end=1150):
            """Particles rise until at most 1200 ms and then stand still.
            running=False: still from the start (single-screen variant)."""
            self.particles.position(self.cv, 0)
            if not running:
                return

            def frame(t):
                self.particles.position(self.cv, t)
                return end is None or t < end
            self.chain.start(84, frame)

        # --- Light images (computed once) -----------------------------------
        def _cone(self):
            b = self.cache.get("kegel")
            if b is None:
                b = _alpha_image(self.tk, "#c8ffe6", 0.20 * _radial(240, 46.0))
                self.cache["kegel"] = b
            return b

        def _caustic(self, h):
            key = ("kaustik", h)
            b = self.cache.get(key)
            if b is None:
                hc = h - 48
                slope = math.tan(math.radians(18))
                bw = int(80 + hc * slope) + 2
                y, x = np.mgrid[0:hc, 0:bw].astype(np.float32)
                center = 40 + (hc - y) * slope          # from bottom left to top right
                across = np.clip(1.0 - np.abs(x - center) / 40.0, 0.0, 1.0)
                across = np.sin(across * math.pi / 2) ** 2
                vertical = np.clip(np.minimum(y, hc - 1 - y) / 40.0, 0.0, 1.0)
                b = (_alpha_image(self.tk, "#d2ffe8", 0.06 * across * vertical), bw)  # half opacity
                self.cache[key] = b
            return b

        def _coord_glow(self, tint):
            """Soft light pool behind the coordinate. Inside a single flat color (alpha 1), so the
            text sits on exactly one background; softly faded towards the outside. Does not
            reach behind the name."""
            key = ("koord", tint)
            b = self.cache.get(key)
            if b is None:
                hh, ww = 120, 300
                a = np.zeros((hh, ww), np.float32)
                cv2.ellipse(a, (ww // 2, hh // 2), (118, 28), 0, 0, 360, 1.0, -1)
                a = cv2.GaussianBlur(a, (0, 0), 8)
                a = np.clip(a * 2.0, 0.0, 1.0)
                a = a * MASK.crop(W, H0, COORD_X - ww // 2, COORD_Y - hh // 2, ww, hh)
                base = _mix(TOP, BOTTOM, COORD_Y / float(H0))
                b = _alpha_image(self.tk, _mix(base, tint, 0.09), a)
                self.cache[key] = b
            return b

        def _marker_glow(self, tint, x0, y0, h):
            key = ("marke", tint, x0, y0, h)
            b = self.cache.get(key)
            if b is None:
                a = 0.32 * _radial(48, 9.0)
                a = a * MASK.crop(W, h, x0, y0, 48, 48)
                b = _alpha_image(self.tk, tint, a)
                self.cache[key] = b
            return b

        def _ring_stage(self, light, sure, k, mx, my, h):
            """Ring image of stage k (every RING_STEP ms from 100 ms), cached per cell and color."""
            rs = 200 if sure else 100
            rx0, ry0 = int(round(mx - rs / 2)), int(round(my - rs / 2))
            key = ("ring", light, sure, k, rx0, ry0, h)
            b = self.cache.get(key)
            if b is None:
                t = 100 + RING_STEP * (k + 0.5)
                a = np.zeros((rs, rs), np.float32)
                dist = _distance(rs)
                for i in range(3):
                    p = _progress(t, 100 + 150 * i, 400 + 150 * i)
                    if 0.0 < p < 1.0:
                        r = 90.0 * _ease_out(p)
                        if not sure and r > 40.0:
                            continue            # unsure: rings break off at 40 px
                        a += 0.6 * (1.0 - p) * np.exp(-((dist - r) / 4.0) ** 2)
                if a.max() <= 0.01:
                    b = (None, rx0, ry0)
                else:
                    a = np.clip(a, 0, 1) * MASK.crop(W, h, rx0, ry0, rs, rs)
                    b = (_alpha_image(self.tk, light, a), rx0, ry0)
                self.cache[key] = b
            return b

        # --- World map -------------------------------------------------------
        def _world_map(self, gx, gy, cell, hit=None, tint=GLOW, band=BAND):
            """Grid barely visible, axes at A F K P U Z and 1 6 11 16 21 26. With hit: row and
            column as a band, axis values of the cell bright on the opposite side (top, left)."""
            c = self.cv
            g = cell * 26
            if hit:
                cx, cy = hit
                c.create_rectangle(gx + cx * cell, gy, gx + (cx + 1) * cell, gy + g, fill=band, outline="")
                c.create_rectangle(gx, gy + cy * cell, gx + g, gy + (cy + 1) * cell, fill=band, outline="")
            vertical, horizontal = [], []
            for k in range(1, 26):
                x = gx + k * cell
                vertical += [x, gy, x, gy + g] if k % 2 else [x, gy + g, x, gy]
                y = gy + k * cell
                horizontal += [gx, y, gx + g, y] if k % 2 else [gx + g, y, gx, y]
            c.create_line(*vertical, fill=MAP_LINE)
            c.create_line(*horizontal, fill=MAP_LINE)
            c.create_rectangle(gx, gy, gx + g, gy + g, outline="#14404a", width=1)
            self._block(gx, gy, gx + g, gy + g)
            for k in (0, 5, 10, 15, 20, 25):
                hit_x = hit is not None and hit[0] == k
                hit_y = hit is not None and hit[1] == k
                self._text(gx + k * cell + cell / 2.0, gy + g + 13, chr(65 + k),
                           F_LABEL_B if hit_x else F_LABEL, tint if hit_x else MUTED)
                self._text(gx + g + 7, gy + k * cell + cell / 2.0, str(k + 1),
                           F_LABEL_B if hit_y else F_LABEL, tint if hit_y else MUTED, anchor="w")
            if hit:
                cx, cy = hit
                self._text(gx + (cx + 0.5) * cell, gy - 12, chr(65 + cx), F_VALUE9, tint)
                self._text(gx - 7, gy + (cy + 0.5) * cell, str(cy + 1), F_VALUE9, tint, anchor="e")

        # --- Scan ------------------------------------------------------------
        def show_scanning(self):
            self._stop()
            self.view = "scanning"
            self._background(H0)
            c = self.cv
            cone = self._placeholder()
            self._text(W / 2.0, H0 / 2.0, "Scanning", F_SCAN, MUTED)
            self._text(24, 26, "MAP ANALYZER", F_LABEL_B, MUTED, anchor="w")
            travel = 900.0

            def frame(t):
                if t < 16:
                    return True                 # cone from the second step on (one alpha image per frame)
                if "kegel" not in self.images:
                    self._set_image(cone, "kegel", self._cone())
                u = (t % 1100) / travel
                if u <= 1.0:
                    x = 90 + (W - 180) * (0.5 - 0.5 * math.cos(math.pi * u))
                    c.coords(cone, x - 120, H0 / 2.0 - 120)
                    c.itemconfig(cone, state="normal")
                else:
                    c.itemconfig(cone, state="hidden")
                return True
            self.chain.start(16, frame)
            self._particle_chain(end=None)      # scanning may keep running, it ends with the result
            self._show(None)
            self._play("scan")

        # --- Message ---------------------------------------------------------
        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            self._stop()
            self.view = "message"
            tint = accent(color)
            sub = sub or ""
            text_w = W - 92 - 28
            lines = 0
            for z in sub.split("\n"):
                lines += max(1, int(math.ceil(len(z) * 6.6 / text_w)))
            h = max(170, 112 + 18 * lines)
            self._background(h)
            c = self.cv
            cx, cy = 52, 66
            glow = self._placeholder()
            self._block(cx - 30, cy - 30, cx + 30, cy + 30)
            ring = None
            dot = None
            if kind == "none":
                # a single light dot that sinks and goes out; the empty socket stays
                c.create_oval(cx - 24, cy - 24, cx + 24, cy + 24, outline=_mix(tint, BOTTOM, 0.3), width=1)
                c.create_line(cx - 12, cy + 18, cx + 12, cy + 18, fill=_mix(tint, BOTTOM, 0.45), width=1)
                dot = c.create_oval(cx - 5, cy - 19, cx + 5, cy - 9, fill=BRIGHT, outline="")
                dot_stages = [_mix(BRIGHT, tint, 0.5), tint, _mix(tint, BOTTOM, 0.3), _mix(tint, BOTTOM, 0.45),
                            _mix(tint, BOTTOM, 0.55)]
            elif kind == "switch":
                # two capsules (screens), the active one glows
                c.create_polygon(*_rounded(cx - 32, cy - 13, cx - 4, cy + 13, 7, 3), fill=PANEL,
                                 outline=_mix(MUTED, BOTTOM, 0.2), width=1)
                c.create_oval(cx - 21, cy - 3, cx - 15, cy + 3, outline=_mix(MUTED, BOTTOM, 0.2), width=1)
                c.create_polygon(*_rounded(cx + 4, cy - 13, cx + 32, cy + 13, 7, 3), fill=_mix(tint, PANEL, 0.55),
                                 outline=BRIGHT, width=1)
                c.create_oval(cx + 14, cy - 4, cx + 22, cy + 4, fill=BRIGHT, outline="")
            else:
                ring = c.create_oval(cx, cy, cx, cy, outline=tint, width=1)
                c.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill=BRIGHT if color == sma.CYAN else tint, outline="")
            if ms is not None:
                self._text(W - 24, 26, "%d ms" % ms, F_LABEL, MUTED, anchor="e")
            self._text(92, 58, head, F_HEAD, tint, anchor="w", width=text_w)
            self._text(92, 84, sub, F_TEXT, TEXT, anchor="nw", width=text_w)
            gx_ = cx + 18 if kind == "switch" else cx
            key = ("glyph", tint)
            b = self.cache.get(key)
            if b is None:
                b = _alpha_image(self.tk, tint, 0.35 * _radial(72, 13.0))
                self.cache[key] = b
            if kind != "none":
                self._set_image(glow, "glyph", b, gx_ - 36, cy - 36)
            stages = [_mix(tint, BOTTOM, f) for f in (0.0, 0.35, 0.6, 0.8, 0.92)]

            def frame(t):
                if ring is not None:
                    p = _progress(t, 0, 600)
                    r = 8 + 40 * _ease_out(p)
                    c.coords(ring, cx - r, cy - r, cx + r, cy + r)
                    c.itemconfig(ring, outline=stages[min(4, int(p * 5))])
                    if p >= 1.0:
                        c.itemconfig(ring, state="hidden")
                    return p < 1.0
                if dot is not None:
                    p = _progress(t, 0, 900)
                    y = cy - 14 + 26 * _ease_out(p)     # sinks to just above the bottom and goes out
                    c.coords(dot, cx - 5, y - 5, cx + 5, y + 5)
                    c.itemconfig(dot, fill=dot_stages[min(4, int(p * 5))])
                    return p < 1.0
                return False
            self.chain.start(16, frame)
            self._particle_chain()
            self._show(seconds)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name:
                self._play(sound_name)

        # --- Island image ----------------------------------------------------
        def _island(self, thumb, sure):
            """Returns a function stage(k) -> RGB (114x156): k=0 outline, 1..5 crossfade."""
            bw, bh = 156, 114
            s = cv2.resize(np.asarray(thumb, np.uint8), (bw, bh), interpolation=cv2.INTER_CUBIC).astype(np.float32)
            border = np.concatenate([s[0], s[-1], s[:, 0], s[:, -1]])
            water = np.median(border, axis=0)
            d = np.linalg.norm(s - water, axis=2)
            d8 = np.clip(d, 0, 255).astype(np.uint8)
            d8 = cv2.GaussianBlur(d8, (3, 3), 0)
            thresh, _ = cv2.threshold(d8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            thresh = max(35.0, float(thresh))
            mask = (d8 > thresh).astype(np.uint8) * 255
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            contours = [k for k in contours if cv2.contourArea(k) > 30]
            edge = np.zeros((bh, bw), np.float32)
            cv2.drawContours(edge, contours, -1, 1.0, 2 if sure else 3, cv2.LINE_AA)
            sig = 6.0 if sure else 9.0
            glow = cv2.GaussianBlur(edge, (0, 0), sig)
            glow = glow / max(1e-6, glow.max())
            if not sure:
                edge = cv2.GaussianBlur(edge, (0, 0), 2.2)       # outline stays blurred
                edge = edge / max(1e-6, edge.max())
            light = np.array(_rgb(GLOW if sure else DIM), np.float32)
            base = np.array(_rgb(PANEL), np.float32)
            # real image, pulled slightly towards deep sea green
            lum = (0.3 * s[:, :, 0] + 0.59 * s[:, :, 1] + 0.11 * s[:, :, 2])[:, :, None]
            real = 0.78 * s + 0.22 * (lum / 255.0) * np.array(_rgb("#86eec4"), np.float32)
            real = np.clip(real + 0.30 * glow[:, :, None] * light * 0.6, 0, 255)
            # rounded corners (radius 8) in the frame color
            corners = np.ones((bh, bw), np.float32)
            rr = 8
            yy, xx = np.mgrid[0:bh, 0:bw]
            for cx, cy in ((rr, rr), (bw - 1 - rr, rr), (rr, bh - 1 - rr), (bw - 1 - rr, bh - 1 - rr)):
                zone = ((xx < rr) if cx == rr else (xx > bw - 1 - rr)) & ((yy < rr) if cy == rr else (yy > bh - 1 - rr))
                corners[zone & (((xx - cx) ** 2 + (yy - cy) ** 2) > rr * rr)] = 0.0

            def contour_img(strength):
                a = np.clip(edge * 1.0 + glow * 0.85, 0, 1) * strength
                return base + (light - base) * a[:, :, None]

            target = 1.0 if sure else 0.5

            def stage(k):
                if k <= 0:
                    img = contour_img(1.0)
                else:
                    a = target * k / 5.0
                    img = contour_img(1.0) * (1.0 - a) + real * a
                img = base + (img - base) * corners[:, :, None]
                return np.clip(img, 0, 255).astype(np.uint8)
            return stage

        # --- Result ----------------------------------------------------------
        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None, note=None):
            single = self.view != "scanning"     # single-screen variant: no scan before it
            self._stop()
            c = self.cv
            tk = self.tk
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            h = H0
            self.view = "result"
            dim = not sure
            self._background(h, dim=dim, n_particles=20 if sure else 40, seed=11 if sure else 13)
            light = GLOW if sure else DIM
            # time scale: in the single-screen variant all decoration ends at 400 ms
            stretch = 400.0 / 700.0 if single else 1.0

            # light layer below all content
            caustic = self._placeholder()

            # world map on the right
            g = 26 * CELL
            z = _cell(grid)
            self._world_map(GX, GY, CELL, hit=z, tint=light, band=BAND if sure else BAND_DIM)
            self.map_box = (GX, GY, GX + g, GY + g)
            rings = self._placeholder()
            marker_glow = self._placeholder()
            if z:
                mx = GX + (z[0] + 0.5) * CELL
                my = GY + (z[1] + 0.5) * CELL
            else:
                mx, my = GX + g / 2.0, GY + g / 2.0
            half = CELL / 2.0
            if sure:
                c.create_rectangle(mx - half, my - half, mx + half, my + half, fill=BRIGHT, outline=GLOW)
            else:
                c.create_rectangle(mx - half - 1, my - half - 1, mx + half + 1, my + half + 1, outline=DIM, width=2)
            # coordinate next to the marker (9 pt), stays inside the map
            coord_text = grid if sure else grid + " ?"
            coord_w = _text_box(0, 0, coord_text, F_VALUE9, "w")[2]
            text_y = min(max(my, GY + 10), GY + g - 10)
            gap = half + 8                      # 6 px clearance, also to the 2 px frame of the unsure marker
            if mx + gap + coord_w <= GX + g - 6:
                c.create_text(mx + gap, text_y, anchor="w", text=coord_text, fill=light, font=F_VALUE9)
            else:
                c.create_text(mx - gap, text_y, anchor="e", text=coord_text, fill=light, font=F_VALUE9)

            # header on the left: status, name, coordinate with glow, region
            if sure:
                c.create_oval(24, 22, 30, 28, fill=GLOW, outline="")
            else:
                c.create_oval(24, 22, 30, 28, outline=DIM, width=1)
            self._text(36, 25, tr("sure") if sure else tr("unsure"), F_LABEL_B, light, anchor="w", width=268)
            self.images["koord"] = self._coord_glow(light)
            c.create_image(COORD_X - 150, COORD_Y - 60, anchor="nw", image=self.images["koord"], tags=("licht",))
            f_name = F_NAME if len(name) <= 14 else (F_NAME_M if len(name) <= 20 else F_NAME_L)
            self._text(24, 60, short(name, 24), f_name, TEXT, anchor="w")
            lift = 1 if note else 0             # history full: the left column moves up for the note
            self._text(24, 116 - 4 * lift, coord_text, F_COORD, TEXT if sure else DIM, anchor="w")
            self._text(24, 166 - 12 * lift, tr("region"), F_LABEL, MUTED, anchor="w")
            self._text(24, 189 - 16 * lift, short(region, 26), F_VALUE, TEXT, anchor="w")
            if note:
                font = _largest(note, 256, "Segoe UI", (9, 8))
                text = _fit(note, 256, font)
                x1 = 24 + _width(text, font) + 20
                self._capsule(24, 190, x1, 213, 10, DIM, DIM)
                self._text((24 + x1) / 2.0, 201, text, font, DARK)

            # island image bottom left in a frame with rounded corners, bottom edge y=340
            ix, iy = 24, 222
            c.create_polygon(*_rounded(ix, iy, ix + 160, iy + 118, 8), fill=PANEL,
                             outline=_mix(light, PANEL, 0.45), width=1)
            self._block(ix, iy, ix + 160, iy + 118)
            stage = self._island(thumb, sure)
            self.images["insel"] = tk.PhotoImage(data=_ppm(stage(0)), format="PPM")
            island = c.create_image(ix + 2, iy + 2, anchor="nw", image=self.images["insel"])

            # values: features with a glowing bar across the full width, below that the runner-up island and frames
            self._text(DX0, 279, tr("features", n=inl), F_VALUE9, TEXT, anchor="w")
            bx0, bx1, by = DX0, DX1, 292
            c.create_rectangle(bx0, by, bx1, by + 4, fill="#0a2a2c", outline="")
            self._block(bx0, by, bx1, by + 4)
            full = max(0.0, min(1.0, inl / 150.0))
            bar = c.create_rectangle(bx0, by, bx0, by + 4, fill=light, outline="")
            bar_head = c.create_rectangle(bx0, by - 2, bx0 + 4, by + 6, fill=BRIGHT, outline="", state="hidden")
            s1x1 = 414
            self._text(DX0, 312, tr("second"), F_LABEL, MUTED, anchor="w")
            self._text(s1x1, 312, tr("n_features", n=second[0]), F_LABEL, MUTED, anchor="e")
            self._text(DX0, 332, short(second[1], 20), F_VALUE, TEXT, anchor="w")
            fx = s1x1 + 16
            self._text(fx, 312, tr("frames"), F_LABEL, MUTED, anchor="w")
            self._text(fx, 332, str(frames), F_VALUE, TEXT, anchor="w")

            self._text(24, h - FOOTER, tr("footer"), F_LABEL, MUTED, anchor="w", width=W - 48 - 90)
            if ms is not None:
                self._text(W - 24, h - FOOTER, "%d ms" % ms, F_LABEL, MUTED, anchor="e")

            mx0, my0 = int(round(mx - 24)), int(round(my - 24))
            caustic_data = {}
            phase = {"insel": 0, "kopf": None, "ring": None}

            def frame(t_real):
                t = t_real / stretch                # unstretched animation time
                # caustics: slanted light band 0-600 ms, one precomputed image moved via coords
                if t_real >= 16 and not caustic_data:
                    caustic_img, bw_ = self._caustic(h)
                    caustic_data["bw"] = bw_
                    self._set_image(caustic, "kaustik", caustic_img, -bw_, 24)
                if caustic_data:
                    p = _progress(t, 0, 600)
                    if p < 1.0:
                        bw_ = caustic_data["bw"]
                        c.coords(caustic, -bw_ + (W + bw_) * p, 24)
                    elif "kaustik" in self.images:
                        del self.images["kaustik"]
                        c.itemconfig(caustic, state="hidden")
                # marker: glow from the third step on (at most one new alpha image per frame)
                if t_real >= 32 and "marke" not in self.images:
                    self._set_image(marker_glow, "marke", self._marker_glow(light, mx0, my0, h), mx0, my0)
                # island image: outline 0-300, crossfade 300-700 in five stages
                k = 0 if t < 300 else min(5, 1 + int((t - 300) / 80))
                if k != phase["insel"]:
                    phase["insel"] = k
                    self.images["insel"] = tk.PhotoImage(data=_ppm(stage(k)), format="PPM")
                    c.itemconfig(island, image=self.images["insel"])
                # light rings 100-700, 150 ms apart, as cached stages every 86 ms
                ring_k = int((t - 100) // RING_STEP) if 100 <= t < 700 else None
                if ring_k != phase["ring"]:
                    phase["ring"] = ring_k
                    ring_img = None
                    if ring_k is not None:
                        ring_img, rx0, ry0 = self._ring_stage(light, sure, ring_k, mx, my, h)
                    if ring_img is not None:
                        self._set_image(rings, "ringe", ring_img, rx0, ry0)
                    elif "ringe" in self.images:
                        del self.images["ringe"]
                        c.itemconfig(rings, state="hidden")
                # glowing bar 250-650 with a bright head, afterglow until 850
                p = _ease_out(_progress(t, 250, 650))
                xe = bx0 + (bx1 - bx0) * full * p
                c.coords(bar, bx0, by, xe, by + 4)
                if t >= 250:
                    c.coords(bar_head, xe - 3, by - 2, xe + 2, by + 6)
                    g_ = _progress(t, 650, 850)
                    stage_k = min(4, int(g_ * 5))
                    if stage_k != phase["kopf"]:
                        phase["kopf"] = stage_k
                        if stage_k >= 4:
                            c.itemconfig(bar_head, state="hidden")
                        else:
                            c.itemconfig(bar_head, state="normal", fill=_mix(BRIGHT, light, stage_k / 4.0))
                return t < 850

            c.tag_raise("text")                 # rings and glow lie below every text
            self.chain.start(16, frame)
            self._particle_chain(running=not single)
            self._show(seconds)
            self._play("sure" if sure else "unsure")

        # --- Pages: menu, "Move overlay", history ------------------------------
        def _page(self, title, tint, h, seed, n_particles):
            """Water, frame in the colour of a running question, title. The title is the only text of the head."""
            self._background(h, seed=seed, n_particles=n_particles)
            c = self.cv
            if tint != GLOW:
                c.create_polygon(*_rounded(3, 3, W - 4, h - 4, RADIUS - 3, 8), fill="", outline=tint, width=2)
            c.create_oval(24, 27, 32, 35, fill=tint, outline="")
            self._block(24, 27, 32, 35)
            font = _largest(title, 290, "Bahnschrift", (16, 15, 14, 13, 12, 11))
            self._text(42, 31, _fit(title, 290, font), font, tint if tint != GLOW else TEXT, anchor="w")

        def _page_open(self, seconds, entering, frame=None):
            """Starts the entrance; without it the page stands at once, the particles where they come to rest."""
            opened = not self.visible
            self._show(seconds)
            if entering:
                self._particles_to(0)
                self.chain.start(84, self._particles_to)
                if frame:
                    self.chain.start(16, frame)
            else:
                self._particles_to(PARTICLES_MS)
                if frame:
                    frame(ROUTE_MS)
            if opened:
                self._play("open")

        def _particles_to(self, t):
            self.particles.position(self.cv, min(t, PARTICLES_MS))
            return t < PARTICLES_MS

        def _halo(self, x0, y0, x1, y1, r, tint, h):
            """Light that spreads from a selected capsule into the water around it (computed once per place)."""
            key = ("schein", x0, y0, x1, y1, tint, h)
            if key not in self.cache:
                m = 16
                bw, bh = int(x1 - x0) + 2 * m, int(y1 - y0) + 2 * m
                a = np.zeros((bh, bw), np.float32)
                poly = np.array(_rounded(m, m, bw - m, bh - m, r), np.float32).reshape(-1, 2)
                cv2.fillPoly(a, [np.round(poly).astype(np.int32)], 1.0)
                a = 0.42 * cv2.GaussianBlur(a, (0, 0), 7) * MASK.crop(W, h, int(x0) - m, int(y0) - m, bw, bh)
                self.cache[key] = _alpha_image(self.tk, tint, a)
            self.cv.create_image(int(x0) - 16, int(y0) - 16, anchor="nw", image=self.cache[key], tags=("licht",))

        def _capsule(self, x0, y0, x1, y1, r, fill, outline, width=1, halo=None, h=0):
            if halo:
                self._halo(x0, y0, x1, y1, r, halo, h)
            self.cv.create_polygon(*_rounded(x0, y0, x1, y1, r), fill=fill, outline=outline, width=width)
            self._block(x0, y0, x1, y1)

        def _pointer(self, x, y):
            self.cv.create_polygon(x, y - 5, x + 8, y, x, y + 5, fill=DARK, outline="")

        def _bubbles(self, x0, x1, y, r, hist, full, empty):
            """Fill level: one bubble per place, the taken ones are full of light."""
            for k in range(hist["max"]):
                x = x0 + r + k * (x1 - x0 - 2.0 * r) / max(1, hist["max"] - 1)
                on = k < hist["count"]
                self.cv.create_oval(x - r, y - r, x + r, y + r, fill=full if on else "", outline=full if on else empty)
            self._block(x0, y - r, x1, y + r)

        def _key_bar(self, pairs, y):
            """Keys with their labels on one line, spread over the full width. Keys are set in Consolas, which
            has the arrows."""
            room = W - 48.0

            def key_w(key):
                return _width(key, F_KEY) + 14
            spare = room - sum(key_w(k) + 7 for k, _ in pairs)
            font = next((("Segoe UI", p) for p in (9, 8) if sum(_width(t, ("Segoe UI", p)) for _, t in pairs)
                         + 12 * (len(pairs) - 1) <= spare), F_LABEL)
            cut = max(0.0, sum(_width(t, font) for _, t in pairs) + 8.0 * (len(pairs) - 1) - spare) / max(1, len(pairs))
            widths = [max(20.0, _width(t, font) - cut) for _, t in pairs]
            gap = max(8.0, (spare - sum(widths)) / max(1, len(pairs) - 1))
            x = 24.0
            for (key, label), lw in zip(pairs, widths):
                kw = key_w(key)
                self._capsule(x, y - 10, x + kw, y + 10, 8, PANEL, _mix(GLOW, PANEL, 0.55))
                self._text(x + kw / 2.0, y, key, F_KEY, GLOW)
                self._text(x + kw + 7, y, _fit(label, lw + 0.5, font), font, TEXT, anchor="w")
                x += kw + 7 + lw + gap

        def _foot(self, menu, h):
            self.cv.create_line(24, h - BAR_H, W - 24, h - BAR_H, fill=SEPARATOR)
            self._key_bar(menu["nav"], h - 23)

        def show_menu(self, menu, seconds=None):
            entering = not self.visible or self.view != "menu"
            self._stop()
            self.view = "menu"
            h = MENU_PAGE_H
            self._page(menu["title"], GLOW, h, 19, 20)
            c = self.cv
            x = W - 24.0
            self._text(x, 31, menu["version"], F_LABEL, MUTED, anchor="e")
            x -= _width(menu["version"], F_LABEL) + 14
            for label, value in menu["status"][3:4]:            # collecting screenshots; the rest stands in the rows
                self._text(x, 31, value, F_LABEL_B, GLOW, anchor="e")
                x -= _width(value, F_LABEL_B) + 8
                self._text(x, 31, _fit(label, 110, F_LABEL), F_LABEL, MUTED, anchor="e")

            items = menu["items"]
            pitch = MENU_ROWS_H / float(max(1, len(items)))
            for i, it in enumerate(items):
                y0 = int(round(MENU_TOP + i * pitch))
                y1 = y0 + int(min(pitch, 60)) - 6
                y = (y0 + y1) / 2.0
                on = it["selected"]
                self._capsule(24, y0, W - 24, y1, 14, GLOW if on else PANEL, BRIGHT if on else LINE,
                              halo=GLOW if on else None, h=h)
                if on:
                    self._pointer(37, y)
                room, value_room = 430 - 54, 104
                if it["key"]:
                    kw = _width(it["key"], F_KEY) + 14
                    self._capsule(430 - kw, y - 10, 430, y + 10, 8, GLOW if on else BOTTOM, DARK if on else LINE)
                    self._text(430 - kw / 2.0, y, it["key"], F_KEY, DARK if on else MUTED)
                    room -= kw + 10
                elif it["id"] == "history" and menu.get("history"):
                    self._bubbles(312, 430, y, 4, menu["history"], DARK if on else GLOW,
                                  _mix(GLOW, DARK, 0.45) if on else "#2a5c60")
                    room = 312 - 54 - 10
                elif it["value"]:
                    room, value_room = 330, 148
                font = _largest(it["label"], room, "Bahnschrift", (14, 13, 12, 11, 10))
                self._text(54, y, _fit(it["label"], room, font), font, DARK if on else TEXT, anchor="w")
                if it["value"]:
                    font = _largest(it["value"], value_room, "Segoe UI", (11, 10, 9, 8))
                    self._text(W - 38, y, _fit(it["value"], value_room, font), font, DARK if on else GLOW, anchor="e")

            self._key_bar(menu["keys"], h - BAR_H - 20)         # the keys that have no row of their own
            self._foot(menu, h)
            c.tag_raise("text")
            self._page_open(seconds, entering)

        def _sort_symbol(self, sort, x, y, color):
            """Rising bars, falling bars or a route through four points."""
            c = self.cv
            if sort == "route":
                pts = ((-18, 6), (-6, -6), (6, 5), (18, -7))
                c.create_line(*[v for dx, dy in pts for v in (x + dx, y + dy)], fill=color, width=2)
                for dx, dy in pts:
                    c.create_oval(x + dx - 3, y + dy - 3, x + dx + 3, y + dy + 3, outline="", fill=color)
                return
            for k in range(4):
                tall = 4 + 4 * (k if sort == "old" else 3 - k)
                c.create_line(x - 12 + 8 * k, y + 8, x - 12 + 8 * k, y + 8 - tall, fill=color, width=4)

        def _instruments(self, hist):
            """Right of the map: fill level, length, and the two actions."""
            x0, x1 = IX0, IX1
            text = tr("hist_count", n=hist["count"], max=hist["max"])
            font = _largest(text, x1 - x0, "Segoe UI", (10, 9, 8))
            self._text(x0, 58, _fit(text, x1 - x0, font), font, TEXT, anchor="w")
            self._bubbles(x0, x1, 80, 7, hist, GLOW, "#2a5c60")
            if hist["length"] is not None:
                text = tr("hist_length", d=int(round(hist["length"])))
                font = _largest(text, x1 - x0, "Bahnschrift", (20, 18, 16, 15, 14, 13, 12))
                self._text(x0, 111, _fit(text, x1 - x0, font), font, GLOW, anchor="w")
            else:
                self.cv.create_line(x0, 111, x0 + 24, 111, fill="#2a5c60", width=2)
                self._block(x0, 109, x0 + 24, 113)
            for act in hist["actions"]:
                if act["id"] == "sort":
                    self._sort_box(act, hist)
                else:
                    self._clear_box(act)

        def _sort_box(self, act, hist):
            x0, x1, y0, y1 = IX0, IX1, SORT_Y0, SORT_Y1
            on = act["selected"]
            self._capsule(x0, y0, x1, y1, 14, PANEL, GLOW if on else LINE, halo=GLOW if on else None, h=HIST_PAGE_H)
            self._capsule(x0 + 5, y0 + 5, x1 - 5, y0 + 33, 10, GLOW if on else BOTTOM, GLOW if on else LINE)
            if on:
                self._pointer(x0 + 15, y0 + 19)
            room = x1 - x0 - 44
            font = _largest(act["label"], room, "Bahnschrift", (13, 12, 11, 10))
            self._text(x0 + 30, y0 + 19, _fit(act["label"], room, font), font, DARK if on else TEXT, anchor="w")
            value = act["value"] or hist["sort_label"]
            font = _largest(value, x1 - x0 - 24, "Bahnschrift", (14, 13, 12, 11, 10))
            self._text(x0 + 12, y0 + 53, _fit(value, x1 - x0 - 24, font), font, GLOW, anchor="w")
            for k, sort in enumerate(("old", "new", "route")):
                tx = x0 + 9 + k * 66
                active = sort == hist["sort"]
                self._capsule(tx, y1 - 43, tx + 60, y1 - 9, 10, GLOW if active else BOTTOM, GLOW if active else LINE)
                self._sort_symbol(sort, tx + 30, y1 - 26, DARK if active else MUTED)

        def _clear_box(self, act):
            """At rest a quiet capsule; the first question glows amber, the second red with the diver's sign to rise."""
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, CLEAR_Y0, CLEAR_Y1
            mid = (x0 + x1) / 2.0
            ask = act["confirm"]
            on = act["selected"]
            if not ask:
                self._capsule(x0, y0, x1, y1, 14, GLOW if on else PANEL, BRIGHT if on else LINE,
                              halo=GLOW if on else None, h=HIST_PAGE_H)
                if on:
                    self._pointer(x0 + 15, (y0 + y1) / 2.0)
                font, lines = _lines(act["label"], x1 - x0 - 44, "Bahnschrift", (13, 12, 11, 10))
                for k, line in enumerate(lines):
                    self._text(x0 + 30, (y0 + y1) / 2.0 + (k - (len(lines) - 1) / 2.0) * 20, line, font,
                               DARK if on else TEXT, anchor="w")
                return
            tint = DIM if ask == 1 else ERROR_RED
            self._capsule(x0, y0, x1, y1, 14, tint, tint if ask == 1 else BRIGHT, width=2, halo=tint, h=HIST_PAGE_H)
            if ask == 2:
                for k in range(9):
                    x = mid + (k - 4) * 20
                    c.create_line(x - 6, y0 + 13, x, y0 + 7, x + 6, y0 + 13, fill=DARK, width=2)
            room = x1 - x0 - 20
            font, lines = _lines(act["label"], room, "Segoe UI", (11, 10, 9, 8))
            cut = act["label"].find("? ") + 1           # break after the question mark if both halves fit
            if cut:
                halves = [act["label"][:cut], act["label"][cut + 1:]]
                fits = [f for f in (("Segoe UI", p, "bold") for p in (11, 10, 9))
                        if max(_width(t, f) for t in halves) <= room]
                if fits and fits[0][1] >= font[1]:
                    font, lines = fits[0], halves
            for k, line in enumerate(lines):
                self._text(mid, y0 + (32 if ask == 1 else 36) + (k - (len(lines) - 1) / 2.0) * 18, line, font, DARK)
            for k in range(3):                          # three presses, the ones already made are full
                x = mid + (k - 1) * 22
                c.create_oval(x - 4, y1 - 15, x + 4, y1 - 7, outline=DARK, width=2, fill=DARK if k < ask else tint)

        def _chart(self, entries):
            """World map with the route. Returns draw(p): the route up to fraction p of its length, None if empty."""
            c = self.cv
            x1, y1 = MX + MG, MY + MG
            c.create_rectangle(MX, MY, x1, y1, fill=PANEL, outline="")
            self._world_map(MX, MY, MC)
            self.map_box = (MX, MY, x1, y1)
            glow = self._placeholder()
            spots = []
            for i, e in enumerate(entries):
                z = _cell(e.get("grid", ""))
                if z:
                    spots.append((MX + (z[0] + 0.5) * MC, MY + (z[1] + 0.5) * MC, i))
            pts = [(x, y) for x, y, _ in spots]
            if not pts:
                return None
            last = len(pts) - 1

            def tone(i):                                # the light fades on the way down
                return _mix(GLOW, "#1c7377", i / float(max(1, last)))
            legs = [c.create_line(p[0], p[1], q[0], q[1], fill=tone(i), width=3 if i * 4 < last else 2)
                    for i, (p, q) in enumerate(zip(pts, pts[1:]))]
            stops = [[] for _ in pts]                   # what appears when the route reaches a point
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < 30:
                    continue
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                ax, ay = p[0] + ux * (d * 0.5 + 4), p[1] + uy * (d * 0.5 + 4)
                stops[i + 1].append(c.create_polygon(
                    ax, ay, ax - 10 * ux - 5 * uy, ay - 10 * uy + 5 * ux, ax - 10 * ux + 5 * uy, ay - 10 * uy - 5 * ux,
                    fill=_mix(tone(i), BRIGHT, 0.2), outline=""))
            ends = [i in (0, last) for i in range(len(pts))]
            labels = [str(i + 1) for _, _, i in spots]
            fonts = [("Segoe UI", 12 if e else 10, "bold") for e in ends]
            sizes = [(_width(t, f) + 3, 18 if e else 15) for t, f, e in zip(labels, fonts, ends)]
            radii = [9 if e else 4.5 for e in ends]
            where = _place_numbers(pts, sizes, radii, self.map_box)
            for i, ((px, py), (x, y), (w, hh)) in enumerate(zip(pts, where, sizes)):
                if math.hypot(x - px, y - py) > radii[i] + max(w, hh) / 2.0 + 6:
                    stops[i].append(c.create_line(px, py, x, y, fill=MUTED))
            for i, ((x, y), (w, hh)) in enumerate(zip(where, sizes)):
                stops[i].append(c.create_polygon(*_rounded(x - w / 2.0, y - hh / 2.0, x + w / 2.0, y + hh / 2.0, 4, 3),
                                                 fill=PANEL, outline=""))
            # the start is a lamp, the end an empty ring
            for i, (x, y) in enumerate(pts):
                r = radii[i] - 1 if ends[i] else 4.5
                if i == 0:
                    stops[0].append(c.create_oval(x - r, y - r, x + r, y + r, fill=PANEL, outline=GLOW, width=2))
                    stops[0].append(c.create_oval(x - 5, y - 5, x + 5, y + 5, fill=BRIGHT, outline=""))
                elif i == last:
                    stops[i].append(c.create_oval(x - r, y - r, x + r, y + r, fill=PANEL, outline=BRIGHT, width=2))
                else:
                    stops[i].append(c.create_oval(x - r, y - r, x + r, y + r, fill=tone(i), outline=PANEL))
            for i, (x, y) in enumerate(where):
                stops[i].append(c.create_text(x, y, text=labels[i], fill=BRIGHT, font=fonts[i], tags=("text",)))

            seg = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
            total = max(1e-6, sum(seg))
            arrival = [0.0]
            for l in seg:
                arrival.append(arrival[-1] + l / total)
            lit = [False]

            def draw(p):
                p = min(1.0, p)
                for i, leg in enumerate(legs):
                    a, b = arrival[i], arrival[i + 1]
                    f = min(1.0, max(0.0, (p - a) / (b - a) if b > a else float(p >= a)))
                    (px, py), (qx, qy) = pts[i], pts[i + 1]
                    c.coords(leg, px, py, px + (qx - px) * f, py + (qy - py) * f)
                    c.itemconfig(leg, state="normal" if f > 0 else "hidden")
                for ids, a in zip(stops, arrival):
                    for oid in ids:
                        c.itemconfig(oid, state="normal" if p >= min(1.0, a) - 1e-6 else "hidden")
                if p >= 1.0 and not lit[0]:
                    lit[0] = True
                    self._set_image(glow, "route", self._route_glow(pts), MX - 12, MY - 12)
            return draw

        def _route_glow(self, pts):
            """Soft light along the route, computed at half resolution; kept until the route changes."""
            key = tuple(pts)
            if self.route_light is None or self.route_light[0] != key:
                sg = MG + 24
                a = np.zeros((sg // 2, sg // 2), np.float32)
                q = [(int((x - MX + 12) / 2), int((y - MY + 12) / 2)) for x, y in pts]
                for p0, p1 in zip(q, q[1:]):
                    cv2.line(a, p0, p1, 0.7, 2, cv2.LINE_AA)
                for i, p0 in enumerate(q):
                    cv2.circle(a, p0, 4 if i else 8, 1.0, -1, cv2.LINE_AA)
                a = cv2.GaussianBlur(a, (0, 0), 3.5)
                a = a / max(1e-6, a.max()) * 0.5
                a = cv2.resize(a, (sg, sg), interpolation=cv2.INTER_LINEAR)
                a = a * MASK.crop(W, HIST_PAGE_H, MX - 12, MY - 12, sg, sg)
                self.route_light = (key, _alpha_image(self.tk, GLOW, a))
            return self.route_light[1]

        def _logbook(self, entries, empty):
            """Two even columns of up to five islands: name, then square, region and time. Free places stay rings."""
            c = self.cv
            n = len(entries)
            if not n:
                head, sub = empty
                c.create_image(W / 2.0 - 120, LY - 10, anchor="nw", image=self._cone(), tags=("licht",))
                font = _largest(head, W - 80, "Bahnschrift", (22, 20, 18, 16, 14))
                self._text(W / 2.0, LY + 92, _fit(head, W - 80, font), font, GLOW)
                font = _largest(sub, W - 60, "Segoe UI", (10, 9, 8), False)
                self._text(W / 2.0, LY + 124, _fit(sub, W - 60, font), font, TEXT)
                return
            rows = (n + 1) // 2
            for k in range(2 * LOG_ROWS):
                col, row = k // LOG_ROWS, k % LOG_ROWS
                i = col * rows + row
                x = 24 + 272 * col
                y = LY + row * LOG_ROW + LOG_ROW / 2.0
                if row >= rows or i >= n:
                    c.create_oval(x + 4, y - 8, x + 20, y + 8, outline=LINE, fill="")
                    self._block(x + 4, y - 8, x + 20, y + 8)
                    continue
                e = entries[i]
                self._block(x + 34, y - 20, x + 260, y + 20)
                if row:
                    c.create_line(x + 34, y - LOG_ROW / 2.0, x + 260, y - LOG_ROW / 2.0, fill=SEPARATOR)
                tint = _mix(GLOW, "#1c7377", i / float(max(1, n - 1)))
                if i == 0:
                    c.create_oval(x, y - 12, x + 24, y + 12, fill=BRIGHT, outline=GLOW, width=2)
                elif i == n - 1:
                    c.create_oval(x, y - 12, x + 24, y + 12, fill=PANEL, outline=BRIGHT, width=2)
                else:
                    c.create_oval(x, y - 12, x + 24, y + 12, fill=PANEL, outline=tint)
                self._block(x, y - 12, x + 24, y + 12)
                self._text(x + 12, y, str(i + 1), F_VALUE, DARK if i == 0 else TEXT)
                sure = e.get("sure", True)
                grid = e["grid"] + ("" if sure else "?")
                font = _largest(e["name"], 226, "Segoe UI", (11, 10, 9))
                self._text(x + 34, y - 9, _fit(e["name"], 226, font), font, TEXT, anchor="w")
                self._text(x + 34, y + 10, grid, F_VALUE, GLOW if sure else DIM, anchor="w")
                gw = _width(grid, F_VALUE) + 8
                self._text(x + 34 + gw, y + 10, _fit(e["region"], 184 - gw, F_SMALL), F_SMALL, MUTED, anchor="w")
                self._text(x + 260, y + 10, e["time"], F_SMALL, MUTED, anchor="e")

        def show_history(self, entries, seconds=None, menu=None):
            entries = list(entries or [])[:sma.HISTORY_MAX]
            hist = (menu or {}).get("history") or {
                "count": len(entries), "max": sma.HISTORY_MAX, "sort": None, "sort_label": "", "length": None,
                "actions": [], "empty": ("", "")}
            key = (hist["sort"], tuple(e["grid"] for e in entries))
            # moving between the two actions redraws the page without the entrance
            entering = not self.visible or self.view != "history" or key != self.route_key
            self._stop()
            self.view = "history"
            self.route_key = key
            ask = max([a["confirm"] for a in hist["actions"]] or [0])
            # a question colours the frame and its own box; the voyage keeps its colour
            self._page(tr("hist_title"), (GLOW, DIM, ERROR_RED)[ask], HIST_PAGE_H, 17, 30)
            draw = self._chart(entries)
            self._instruments(hist)
            self._logbook(entries, hist["empty"])
            if menu:
                self._foot(menu, HIST_PAGE_H)
            self.cv.tag_raise("text")

            def frame(t):
                if draw:
                    draw(_ease_out(_progress(t, 0, ROUTE_MS)))
                return t < ROUTE_MS
            self._page_open(seconds, entering, frame)

    # ------------------------------------------------------------------------
    # Intro
    # ------------------------------------------------------------------------
    class Splash:
        sound = None

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.done = False
            self.t_done = None
            self.status = None
            self.images = {}
            w = self.win = tk.Toplevel(root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.attributes("-transparentcolor", KEY)
            w.attributes("-alpha", 0.97)
            w.configure(bg=KEY)
            x = mon["left"] + (mon["width"] - SW) // 2
            y = mon["top"] + (mon["height"] - SH) // 2
            w.geometry("%dx%d+%d+%d" % (SW, SH, x, y))
            c = self.cv = tk.Canvas(w, width=SW, height=SH, bg=KEY, highlightthickness=0)
            c.pack()
            self.chain = FrameChain(w)
            _water(c, SW, SH, BOTTOM)
            self.particles = _Particles(20, SW, SH, 3)
            self.particles.create(c, (_mix(GLOW, BOTTOM, 0.62), _mix(GLOW, BOTTOM, 0.45)))
            self.cx, self.cy, self.r = 196, 196, 72
            cx, cy = self.cx, self.cy
            self.blank = tk.PhotoImage(data=_ppm(np.zeros((1, 1, 3), np.uint8)), format="PPM")
            self.glow = c.create_image(0, 0, anchor="nw", image=self.blank, state="hidden")
            self.pulse = c.create_image(0, 0, anchor="nw", image=self.blank, state="hidden")
            self.track = c.create_oval(cx, cy, cx, cy, outline="#0e3a36", width=2, state="hidden")
            self.arc = c.create_arc(cx - self.r, cy - self.r, cx + self.r, cy + self.r, start=90, extent=0,
                                      style="arc", outline=GLOW, width=3, state="hidden")
            self.dot = c.create_oval(cx - 4, SH, cx + 4, SH + 8, fill=BRIGHT, outline="")
            self.images["punkt"] = _alpha_image(tk, GLOW, 0.45 * _radial(44, 7.0))
            self.dot_glow = c.create_image(cx - 22, SH - 22, anchor="nw", image=self.images["punkt"])
            tx, ty = 330, 176
            self.title = "Map Analyzer"
            self.stages = [_mix(GLOW, BOTTOM, 0.82), _mix(GLOW, BOTTOM, 0.55), _mix(GLOW, TEXT, 0.35), TEXT]
            self.title_ids = [c.create_text(tx, ty, anchor="w", text="", fill=f, font=F_TITLE) for f in self.stages]
            self.subtitle = c.create_text(tx + 2, ty + 36, anchor="w", text=tr("subtitle"), fill=MUTED, font=F_LABEL,
                                      state="hidden")
            self.loading_text = c.create_text(tx + 2, 262, anchor="w", text=tr("loading"), fill=MUTED, font=("Segoe UI", 9),
                                      width=SW - tx - 30)
            self.keys_text = c.create_text(tx + 2, 286, anchor="w", text="", fill=MUTED, font=F_LABEL, width=SW - tx - 30)
            c.create_text(28, SH - 22, anchor="w", text="v" + sma.APP_VERSION, fill=MUTED, font=F_LABEL)
            c.create_text(SW - 28, SH - 22, anchor="e", text="by FLUGZAHN", fill=MUTED, font=F_LABEL)
            # particles avoid the title, the texts and the ring
            self.particles.blocked = [(tx - 8, ty - 30, SW - 20, 300), (cx - 90, cy - 90, cx + 90, cy + 90),
                                     (16, SH - 36, 140, SH - 8), (SW - 140, SH - 36, SW - 16, SH - 8)]
            self.dist = _distance(300)
            self.pulse_stages = {}
            self.phase = {"titel": None, "p": 0.0, "zu": None, "unter": False}
            self.chain.start(16, self._frame)
            no_focus(w)

        def finish_loading(self, status):
            self.status = status
            if self.t_done is None:
                self.t_done = self.now
                if self.sound:
                    self.sound.play("ready")

        now = 0

        def _frame(self, t):
            c = self.cv
            self.now = t
            cx, cy, R = self.cx, self.cy, self.r
            if t % 84 < 16:
                self.particles.position(c, t)
            # light dot rises from the depth (0-600)
            if t <= 640:
                p = _ease_out(_progress(t, 0, 600))
                y = SH + 10 - (SH + 10 - cy) * p
                c.coords(self.dot, cx - 4, y - 4, cx + 4, y + 4)
                c.coords(self.dot_glow, cx - 22, y - 22)
                if t >= 600:
                    c.itemconfig(self.dot, state="hidden")
                    c.itemconfig(self.dot_glow, state="hidden")
            # unfolds into the ring (500-700)
            if t >= 500:
                q = _ease_out(_progress(t, 500, 700))
                r = 4 + (R - 4) * q
                c.coords(self.track, cx - r, cy - r, cx + r, cy + r)
                c.itemconfig(self.track, state="normal")
                if t >= 516 and "ring" not in self.images:
                    a = np.exp(-((_distance(200) - R) / 7.0) ** 2) * 0.5
                    self.images["ring"] = _alpha_image(self.tk, GLOW, a)
                    c.itemconfig(self.glow, image=self.images["ring"], state="normal")
                    c.coords(self.glow, cx - 100, cy - 100)
            # progress: the arc closes
            if t >= 700:
                c.itemconfig(self.arc, state="normal")
                if self.t_done is None:
                    p = 0.85 * (1.0 - math.exp(-(t - 700) / 700.0))
                    self.phase["p"] = p
                else:
                    tf = max(self.t_done, 700)
                    if self.phase["zu"] is None:
                        self.phase["zu"] = (tf, self.phase["p"])
                    t0, p0 = self.phase["zu"]
                    p = p0 + (1.0 - p0) * _ease_out(_progress(t, t0, t0 + 250))
                c.itemconfig(self.arc, extent=-359.9 * p if p < 1.0 else -359.9)
                if p >= 1.0 and self.phase["zu"] is not None:
                    t0 = self.phase["zu"][0] + 250
                    # pulse outwards, status appears
                    u = _progress(t, t0, t0 + 380)
                    if 0.0 < u < 1.0:
                        # six cached stages, at most one new one every 64 ms
                        k = min(5, int(u * 6))
                        if self.phase.get("puls") != k:
                            self.phase["puls"] = k
                            pk = self.pulse_stages.get(k)
                            if pk is None:
                                u_mid = (k + 0.5) / 6.0
                                rr = R + 70 * _ease_out(u_mid)
                                a = 0.55 * (1.0 - u_mid) * np.exp(-((self.dist - rr) / 6.0) ** 2)
                                pk = self.pulse_stages[k] = _alpha_image(self.tk, GLOW, a)
                            self.images["puls"] = pk
                            c.itemconfig(self.pulse, image=pk, state="normal")
                            c.coords(self.pulse, cx - 150, cy - 150)
                    elif u >= 1.0 and "puls" in self.images:
                        del self.images["puls"]
                        c.itemconfig(self.pulse, state="hidden")
                    if t >= t0:
                        c.itemconfig(self.loading_text, text=self.status or "", fill=TEXT)
                        c.itemconfig(self.keys_text, text=tr("hotkeys_splash"))
            # title lights up from left to right (40 ms per letter, four stages)
            tt = t - 700
            n = len(self.title)
            if tt >= 0:
                stage = [max(-1, min(3, int((tt - 40 * i) // 40))) for i in range(n)]
                key = tuple(stage)
                if key != self.phase["titel"]:
                    self.phase["titel"] = key
                    ks = [sum(1 for v in stage if v >= s) for s in range(4)] + [0]
                    for s, oid in enumerate(self.title_ids):
                        # a stage that is fully covered by the next brighter one stays empty
                        c.itemconfig(oid, text=self.title[:ks[s]] if ks[s] > ks[s + 1] else "")
            if tt >= 40 * n and not self.phase["unter"]:
                self.phase["unter"] = True
                c.itemconfig(self.subtitle, state="normal")
            # end: at the latest 2.0 s after finish_loading, or after 2.5 s
            if self.t_done is not None:
                end = max(self.t_done, 2500) + 1500
                if t >= end - 300:
                    self.win.attributes("-alpha", 0.97 * max(0.0, (end - t) / 300.0))
                if t >= end:
                    self._finish()
                    return False
            return True

        def _finish(self):
            if self.done:
                return
            self.done = True
            self.chain.stop()
            self.images = {}
            try:
                self.win.destroy()
            finally:
                self.on_done()

    return Overlay, Splash, Sound
