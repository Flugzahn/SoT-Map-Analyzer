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
  and the recent-scans strip.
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

W, H0, HS = 580, 380, 446
H_HIST = 380                        # history (F10)
MENU_H = 76                         # F10 menu: the history window grows at the bottom by this much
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
F_SCAN = ("Bahnschrift", 14)
F_HEAD = ("Bahnschrift", 16, "bold")
F_TEXT = ("Segoe UI", 10)
F_NUM = ("Segoe UI", 8, "bold")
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


def _partial(pts, u, n):
    """Polyline up to fraction u of its length, always n points (coords needs the same count)."""
    if len(pts) == 1:
        return [c for p in [pts[0]] * n for c in p]
    seg = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    target = u * sum(seg)
    out = [pts[0]]
    s = 0.0
    tip = pts[-1]
    for i, l in enumerate(seg):
        if s + l >= target:
            k = (target - s) / l if l else 0.0
            tip = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k)
            break
        out.append(pts[i + 1])
        s += l
    out.append(tip)
    while len(out) < n:
        out.append(out[-1])
    return [c for p in out[:n] for c in p]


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
    """Rough width of a short Segoe UI 8 pt line in px (bold slightly wider), never measured."""
    size = font[1] if font[1] > 0 else -font[1] * 0.75
    bold = len(font) > 2 and "bold" in font[2]
    return sum((0.30 if ch == " " else (0.66 if bold else 0.60)) for ch in text) * size * 1.333


def _fit(text, room, font):
    """Shortens text with a trailing dot until it fits into room px (10 % reserve)."""
    limit = room * 0.90
    if _width(text, font) <= limit:
        return text
    n = len(text)
    while n > 3 and _width(text[:n - 1] + ".", font) > limit:
        n -= 1
    return text[:n - 1].rstrip() + "."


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
        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None):
            single = self.view != "scanning"     # single-screen variant: no scan before it
            self._stop()
            c = self.cv
            tk = self.tk
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            recent = list(history or [])[:5]
            has_recent = len(recent) > 1
            h = HS if has_recent else H0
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
            self._text(24, 116, coord_text, F_COORD, TEXT if sure else DIM, anchor="w")
            self._text(24, 166, tr("region"), F_LABEL, MUTED, anchor="w")
            self._text(24, 189, short(region, 26), F_VALUE, TEXT, anchor="w")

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

            # strip of the most recent scans
            capsules = []
            if has_recent:
                cap_w, cap_y, cap_h = 100, 352, 62
                self._block(24, cap_y, 24 + 5 * cap_w + 32, cap_y + cap_h + 10)
                for i, e in enumerate(recent):
                    x0 = 24 + i * (cap_w + 8)
                    newest = i == 0
                    e_sure = bool(e.get("sure", True))
                    tag = "k%d" % i
                    fl = BRIGHT if newest else _mix(MUTED, PANEL, 0.4)
                    if not e_sure:
                        fl = DIM if newest else _mix(DIM, PANEL, 0.35)
                    target = {"poly": ("#07323a" if newest else PANEL, fl),
                            "punkt": GLOW if e_sure else DIM,
                            "koord": (TEXT if e_sure else DIM), "zeit": MUTED, "name": TEXT}
                    ids = {}
                    ids["poly"] = c.create_polygon(*_rounded(x0, cap_y, x0 + cap_w, cap_y + cap_h, 8), fill=PANEL,
                                                   outline=PANEL, width=1, tags=(tag,), state="hidden")
                    if e_sure:
                        ids["punkt"] = c.create_oval(x0 + 8, cap_y + 10, x0 + 14, cap_y + 16, fill=PANEL, outline="",
                                                     tags=(tag,), state="hidden")
                    else:
                        ids["punkt"] = c.create_oval(x0 + 8, cap_y + 10, x0 + 14, cap_y + 16, outline=PANEL, width=1,
                                                     tags=(tag,), state="hidden")
                    ids["koord"] = c.create_text(x0 + 20, cap_y + 13, anchor="w",
                                                 text=e.get("grid", "?") + ("" if e_sure else "?"),
                                                 fill=PANEL, font=F_VALUE, tags=(tag,), state="hidden")
                    ids["zeit"] = c.create_text(x0 + cap_w - 8, cap_y + 13, anchor="e", text=e.get("time", ""),
                                                fill=PANEL, font=F_LABEL, tags=(tag,), state="hidden")
                    ids["name"] = c.create_text(x0 + 9, cap_y + 28, anchor="nw",
                                                text=short(e.get("name", "?"), 13) + "\n" + short(e.get("region", ""), 13),
                                                fill=PANEL, font=F_LABEL, tags=(tag,), state="hidden")
                    c.move(tag, 0, 10)
                    capsules.append({"tag": tag, "ids": ids, "ziel": target, "es": e_sure, "dy": 10, "stufe": -1})

            self._text(24, h - FOOTER, tr("footer"), F_LABEL, MUTED, anchor="w", width=W - 48 - 90)
            if ms is not None:
                self._text(W - 24, h - FOOTER, "%d ms" % ms, F_LABEL, MUTED, anchor="e")

            mx0, my0 = int(round(mx - 24)), int(round(my - 24))
            caustic_data = {}
            phase = {"insel": 0, "kopf": None, "ring": None}

            def capsule_color(k, s):
                f = (s + 1) / 4.0
                ids = k["ids"]
                z_ = k["ziel"]
                c.itemconfig(ids["poly"], fill=_mix(PANEL, z_["poly"][0], f), outline=_mix(PANEL, z_["poly"][1], f))
                if k["es"]:
                    c.itemconfig(ids["punkt"], fill=_mix(PANEL, z_["punkt"], f))
                else:
                    c.itemconfig(ids["punkt"], outline=_mix(PANEL, z_["punkt"], f))
                for n in ("koord", "zeit", "name"):
                    c.itemconfig(ids[n], fill=_mix(PANEL, z_[n], f))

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
                # strip: one capsule every 50 ms, rising 10 px, four brightness stages
                for i, kp in enumerate(capsules):
                    if t < i * 50:
                        continue
                    q = _progress(t, i * 50, i * 50 + 160)
                    if kp["stufe"] < 0:
                        c.itemconfig(kp["tag"], state="normal")
                    dy = int(round(10 * (1.0 - _ease_out(q))))
                    if dy != kp["dy"]:
                        c.move(kp["tag"], 0, dy - kp["dy"])
                        kp["dy"] = dy
                    s = min(3, int(q * 4))
                    if s != kp["stufe"]:
                        kp["stufe"] = s
                        capsule_color(kp, s)
                return t < 850

            c.tag_raise("text")                 # rings and glow lie below every text
            self.chain.start(16, frame)
            self._particle_chain(running=not single)
            self._show(seconds)
            self._play("sure" if sure else "unsure")

        # --- History (F10) ---------------------------------------------------
        def _menu_panel(self, menu, h):
            """F10 menu: glowing key capsules in two rows of three, below them the status line and the version."""
            c = self.cv
            sep = _mix(GLOW, BOTTOM, 0.72)
            y0 = H_HIST - 32
            c.create_line(24, y0, W - 24, y0, fill=sep, width=1)
            col = (W - 48) / 3.0
            for i, (key, label) in enumerate(menu["keys"]):
                x = 24 + (i % 3) * col
                y = y0 + 22 + (i // 3) * 26
                kw = _width(key, F_LABEL_B) + 16
                c.create_polygon(*_rounded(x, y - 10, x + kw, y + 10, 8, 3), fill=PANEL,
                                 outline=_mix(GLOW, PANEL, 0.45), width=1)
                self._block(x, y - 10, x + kw, y + 10)
                self._text(x + kw / 2.0, y, key, F_LABEL_B, GLOW)
                self._text(x + kw + 8, y, _fit(label, col - kw - 16, F_LABEL), F_LABEL, TEXT, anchor="w")
            y1 = h - 40
            c.create_line(24, y1, W - 24, y1, fill=sep, width=1)
            ys = h - 20
            c.create_oval(24, ys - 3, 30, ys + 3, fill=BRIGHT, outline="")
            self._block(24, ys - 3, 30, ys + 3)
            version = menu["version"]
            self._text(W - 24, ys, version, F_LABEL, MUTED, anchor="e")
            x, room = 40.0, W - 24 - _width(version, F_LABEL) - 24 - 40
            # a fourth pair (collecting screenshots) first narrows the gaps, then moves the pairs closer
            # (the width estimate runs about a fifth wide), and only then cuts
            needs = [_width(label.upper(), F_LABEL) * 1.2 + 8 + _width(value, F_LABEL_B) for label, value in menu["status"]]
            gap = 24 if sum(needs) + 24 * (len(needs) - 1) <= room else \
                max(12.0, (room - sum(needs)) / max(1, len(needs) - 1))
            total = sum(needs) + gap * (len(needs) - 1)
            squeeze = 1.0 if total <= room else max(0.82, room / total)   # positions only, never the type
            for label, value in menu["status"]:
                lab = label.upper()
                lw = _width(lab, F_LABEL) * 1.2     # capitals run wider than the estimate
                need = lw + 8 + _width(value, F_LABEL_B)
                if need * squeeze > room + 0.5:              # rounding: the squeeze fills the room exactly
                    value = _fit(value, max(0.0, (room - lw - 8) / 0.90), F_LABEL_B)
                    need = lw + 8 + _width(value, F_LABEL_B)
                self._text(x, ys, lab, F_LABEL, MUTED, anchor="w")
                self._text(x + lw * squeeze + 8, ys, value, F_LABEL_B, GLOW, anchor="w")
                step = (need + gap) * squeeze
                x += step
                room -= step

        def show_history(self, history, seconds=None, menu=None):
            self._stop()
            self.view = "history"
            c = self.cv
            tk = self.tk
            entries = list(history or [])[:5]
            h = H_HIST + MENU_H if menu else H_HIST
            self._background(h, seed=17)
            self._text(24, 24, tr("history"), F_LABEL_B, GLOW, anchor="w")
            if entries:
                self._text(W - 24, 24, tr("history_sub", n=len(entries)), F_LABEL, MUTED, anchor="e")
            cell = 10
            gx, gy = 24, 42
            self._world_map(gx, gy, cell)
            glow = self._placeholder()
            points = []
            for e in reversed(entries):             # old -> new
                z = _cell(e.get("grid", ""))
                if z:
                    points.append((gx + (z[0] + 0.5) * cell, gy + (z[1] + 0.5) * cell, e))
            pts = [(p[0], p[1]) for p in points]
            n_pts = max(2, 2 * len(pts) + 2)
            route = None
            if len(pts) >= 2:
                route = c.create_line(*_partial(pts, 0.0, n_pts), fill=GLOW, width=2)
            markers = []
            for index, (x, y, e) in enumerate(points):
                num = len(points) - index            # 1 = newest, as in the list
                e_sure = bool(e.get("sure", True))
                r = 9 if num == 1 else 8
                if e_sure:
                    o = c.create_oval(x - r, y - r, x + r, y + r, fill=BRIGHT if num == 1 else GLOW, outline="",
                                      state="hidden")
                    tx = c.create_text(x, y, text=str(num), fill="#021015", font=F_NUM, state="hidden")
                else:
                    o = c.create_oval(x - r, y - r, x + r, y + r, fill=PANEL, outline=DIM, width=2, state="hidden")
                    tx = c.create_text(x, y, text=str(num), fill=DIM, font=F_NUM, state="hidden")
                markers.append((o, tx))
            # list on the right
            lx, ly, row_h = 318, 44, 58
            if not entries:
                # empty history: the warning in the amber accent, the hint below it
                room = W - 24 - lx
                self._text(lx, 72, tr("no_scan_yet"), F_HEAD, DIM, anchor="nw", width=room)
                x0, y0, x1, y1 = _text_box(lx, 72, tr("no_scan_yet"), F_HEAD, "nw", room)
                self._text(lx, y1 + 10, tr("no_scan_sub"), F_TEXT, TEXT, anchor="nw", width=room)
            for i, e in enumerate(entries):
                y = ly + i * row_h
                e_sure = bool(e.get("sure", True))
                tint = GLOW if e_sure else DIM
                if e_sure:
                    c.create_oval(lx, y + 2, lx + 20, y + 22, fill=BRIGHT if i == 0 else GLOW, outline="")
                    c.create_text(lx + 10, y + 12, text=str(i + 1), fill="#021015", font=F_NUM)
                else:
                    c.create_oval(lx, y + 2, lx + 20, y + 22, fill=PANEL, outline=DIM, width=2)
                    c.create_text(lx + 10, y + 12, text=str(i + 1), fill=DIM, font=F_NUM)
                self._block(lx, y + 2, lx + 20, y + 22)
                self._text(lx + 30, y + 12, e.get("grid", "?") + ("" if e_sure else " ?"), F_VALUE,
                           TEXT if e_sure else tint, anchor="w")
                self._text(W - 24, y + 12, e.get("time", ""), F_LABEL, MUTED, anchor="e")
                self._text(lx + 30, y + 30, short(e.get("name", "?"), 24), F_LABEL, TEXT, anchor="w")
                self._text(lx + 30, y + 47, short(e.get("region", ""), 30), F_LABEL, MUTED, anchor="w")
            if menu:
                self._menu_panel(menu, h)
            else:
                self._text(24, H_HIST - FOOTER - 4, tr("history_footer"), F_LABEL, MUTED, anchor="w", width=W - 48)

            # route glow: computed at half resolution, once per call
            sx0, sy0, sg = gx - 12, gy - 12, 26 * cell + 24

            def route_glow():
                k = 2
                a = np.zeros((sg // k, sg // k), np.float32)
                q = [(int((x - sx0) / k), int((y - sy0) / k)) for x, y in pts]
                for i in range(len(q) - 1):
                    cv2.line(a, q[i], q[i + 1], 1.0, 2, cv2.LINE_AA)
                for x, y in q:
                    cv2.circle(a, (x, y), 4, 1.0, -1, cv2.LINE_AA)
                a = cv2.GaussianBlur(a, (0, 0), 3.5)
                a = a / max(1e-6, a.max()) * 0.55
                a = cv2.resize(a, (sg, sg), interpolation=cv2.INTER_LINEAR)
                a = a * MASK.crop(W, h, sx0, sy0, sg, sg)
                return _alpha_image(tk, GLOW, a)

            # length up to each point, so the points appear when the route reaches them
            seg = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
            total = max(1e-6, sum(seg))
            arrival = [0.0]
            for l in seg:
                arrival.append(arrival[-1] + l / total)

            def frame(t):
                p = _ease_out(_progress(t, 0, 600))
                if route is not None:
                    c.coords(route, *_partial(pts, p, n_pts))
                for (o, tx), a in zip(markers, arrival):
                    if p >= a - 1e-6:
                        c.itemconfig(o, state="normal")
                        c.itemconfig(tx, state="normal")
                if t >= 600 and "route" not in self.images and pts:
                    self._set_image(glow, "route", route_glow(), sx0, sy0)
                return t < 600
            self.chain.start(16, frame)
            self._particle_chain()
            self._show(seconds)
            self._play("open")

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
