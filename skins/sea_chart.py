# -*- coding: utf-8 -*-
"""Skin "sea chart": parchment and ink.

The overlay is a piece of a sea chart on which the island is just being drawn in:
ink lines are drawn, and at the end a wax seal is stamped.

How the parchment is built: one seamless tile (262x168, periodic noise from an
FFT) fills the inside, four edge strips (28 px) carry the edge shadow, the burnt
rim and the torn outline in the key colour. This keeps every image small, even
though the parchment is only computed the first time it is shown. All images are
opaque (PPM); there are no alpha images.

The parchment is calm, the world map shows only every fifth grid line with the
marker visible from the start, the seal lands at 420 ms with its own stamp sound
(accent), unsure results get a question mark next to the coordinate, and nothing
moves once the entrance animation has finished.
"""
import math

import cv2
import numpy as np

from . import frames
from .sound import NAMES as SOUND_NAMES
from .sound import SoundBase, glide, highpass, envelope, mix, normalize, noise, sine, lowpass
from .frames import FrameChain
from .sonar import _place_numbers

NAME = "sea_chart"
TITLE = "Sea Chart"
LOOPS = {}

# ----------------------------------------------------------------------------
# Colours, fonts, sizes
# ----------------------------------------------------------------------------
KEY = "#ff00fe"
PARCHMENT = "#d6c394"          # calm base tone
STAIN = "#c2ab7a"              # darkest stain colour
EDGE_SHADOW = "#a98a55"
INK = "#2e2014"
FADED = "#6b5438"
INK_RED = "#9c2f1f"
SEA_BLUE = "#5a7684"
PENCIL = "#5f5f5f"
# Darker shades for small text (below 10 pt): contrast of at least 4.5:1, even on the stains
FADED_TEXT = "#46341f"
PENCIL_TEXT = "#3a3a3a"
INK_RED_TEXT = "#701c10"
PENCIL_DARK = "#363636"        # circle and dot at the cell when unsure (contrast about 7:1)
BURN = "#1a1008"
NOTE_PAPER = "#e6d7b2"
SEAL_RIM = "#c4553c"
SEAL_EMBOSS = "#5e1a10"
LIGHT = "#f6ead0"              # text on ink and on red wax
OCHRE = "#d09a3a"              # paper of a warning
MAP_PATCH = "#d1bd8e"          # under the numbers on the chart
ARROWS = "\u2191\u2193\u2192\u2190"
WINDOW_ALPHA = 0.94

W = 580
H0 = 392
MENU_PAGE_H = 372              # menu and "Move overlay": the rows share MENU_ROWS_H
MENU_TOP, MENU_ROWS_H = 58, 222
HIST_PAGE_H = 656              # history page, the same for every number of islands
MX, MY, MC = 54, 56, 11        # its chart: left, top, size of a cell
MG = MC * 26
IX0, IX1 = 358, 550            # margin notes right of the chart: left and right edge
SORT_Y0, SORT_Y1 = 134, 252    # note of the sorting
CLEAR_Y0, CLEAR_Y1 = 266, 342  # note of "Clear history"
LY, LH = 370, 220              # log: first line and height
LOG_ROW, LOG_W = 44, 252       # pitch of its rows, width of a column
EDGE = 28                      # width of the edge strips
TILE_W, TILE_H = 262, 168              # parchment tile
TW, TH = 130, 95

F_NAME = ("Palatino Linotype", 22, "bold")
F_NAME_S = ("Palatino Linotype", 17, "bold")
F_NAME_XS = ("Palatino Linotype", 15, "bold")
F_COORD = ("Palatino Linotype", 40, "bold")
F_QUESTION = ("Palatino Linotype", 26, "italic")
F_LABEL = ("Constantia", 9, "italic")
F_NUMBER = ("Constantia", 10)
F_FOOTER = ("Constantia", 8, "italic")
F_GRID = ("Constantia", 8, "italic")
F_GRID_HI = ("Constantia", 9, "bold")
F_MARK = ("Constantia", 10, "bold")

# World map
GX, GY, CELL = 320, 56, 9
GG = CELL * 26
LEFT_END = 290                # right edge of the left column
CONTENT_END = 272               # result view: the left column content ends here, leaving room for the row label

# Result timeline (ms after show_result)
T_DOTS = (40, 260)
T_CROSS = (260, 380)
T_LANDING = 420                # seal has landed, stamp sound (accent)
T_LANDING_SINGLE = 400              # result shown without a scan before it: decoration takes at most 400 ms
SURE_MS = 110
SCAN_MS = 150
ACCENT_GAP = 300

# Palatino bold character widths (em), to estimate text width without measuring it on the canvas
_PAL_EM = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                   (.78, .67, .72, .80, .64, .58, .80, .85, .40, .38, .77, .62, .97,
                    .82, .82, .62, .82, .72, .55, .66, .80, .74, 1.0, .72, .70, .67)))
_PAL_EM.update({"-": .33, " ": .25, "?": .44, "'": .25, ".": .25})


def _width_pal(text, pt):
    """Estimated width in px (Palatino bold), with a 4 % margin.
    Capitals come from the table, lowercase letters and digits average 0.5 em."""
    em = pt * 96 / 72.0
    return 1.04 * em * sum(_PAL_EM.get(ch, .5) for ch in text)


def _width_ink(text, pt):
    """Generous width estimate in px for the Constantia texts of the menu; letters outside ASCII (Greek,
    Cyrillic, accented) count wider, since the Palatino table does not know them."""
    em = pt * 96 / 72.0
    total = 0.0
    for ch in text:
        if ch in "mw":
            total += .82
        elif ch.islower() and ord(ch) < 128:
            total += .56
        elif ord(ch) < 128:
            total += _PAL_EM.get(ch, .5)
        else:
            total += .74 if ch.isupper() else .6
    return 1.08 * em * total


def _rgb(h):
    return np.array([int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)], np.float32)


def _hex(c):
    c = np.clip(np.round(c), 0, 255).astype(int)
    return "#%02x%02x%02x" % (c[0], c[1], c[2])


def _blend(a, b, t):
    return _hex(_rgb(a) * (1 - t) + _rgb(b) * t)


# ----------------------------------------------------------------------------
# Sounds
# ----------------------------------------------------------------------------
def _bandpass(x, lo, hi, steps=1):
    for _ in range(steps):
        x = lowpass(highpass(x, lo), hi)
    return x


def _decay(n, tau_ms):
    """Exponential decay from the start: the loudest point is at the beginning."""
    return np.exp(-np.arange(n) / 44.1 / float(tau_ms))


def k_scan():
    # paper rustle, 150 ms, two bumps (25 and 92 ms, the first one louder); band 1.6-3.4 kHz
    # with steep slopes, so that less than 15 % of the energy lies above 4 kHz
    ms = SCAN_MS
    x = _bandpass(noise(ms, 11), 1600, 3400, 3)
    n = len(x)
    t = np.arange(n) / 44.1
    env = np.exp(-((t - 25) / 14.0) ** 2) + 0.55 * np.exp(-((t - 92) / 18.0) ** 2)
    return normalize(envelope(x * env, 6, 12, "cos"), -21.0)


def k_quill():
    # quill scratch: 110 ms, narrow band 2.5-3.8 kHz (three stages, steep slopes),
    # 30 Hz tremolo, loud at the start
    ms = SURE_MS
    x = _bandpass(noise(ms, 23), 2500, 3800, 3)
    x = lowpass(lowpass(x, 3600), 3600)       # steeper upper slope: less than 10 % above 4 kHz
    n = len(x)
    t = np.arange(n) / 44100.0
    trem = 0.6 + 0.4 * np.sin(2 * np.pi * 30 * t + np.pi / 2)
    return normalize(envelope(x * trem * _decay(n, 55), 6, 30, "cos"), -22.0)


def k_stamp():
    # accent: dull thud, sine 150->95 Hz, 110 ms, plus a 4 ms click made of noise
    tone = envelope(glide(150, 95, 110), 3, 90, "exp")
    click = envelope(lowpass(highpass(noise(4, 31), 1200), 3200), 1, 2, "lin") * 0.4
    x = mix(tone, click)
    return normalize(envelope(highpass(x, 85), 5, 10, "cos"), -16.0)


def k_unsure():
    # two soft tones, 400 and 340 Hz, 120 ms each, triangle wave, lowpass 1500 Hz; the second is quieter (peak first)
    def triangle(f, ms):
        n = int(44100 * ms / 1000)
        ph = (np.arange(n) * f / 44100.0) % 1.0
        return envelope(4 * np.abs(ph - 0.5) - 1, 15, 50, "cos")
    x = np.concatenate([triangle(400, 120), 0.7 * triangle(340, 120)])
    return normalize(envelope(lowpass(lowpass(x, 1500), 1500), 5, 10, "cos"), -18.0)


def _bell(n_ms=330):
    a = sine(880, n_ms) + 0.6 * sine(1320, n_ms) + 0.3 * sine(2210, n_ms)
    return envelope(a, 3, n_ms - 3, "exp")


def k_ready():
    # ship bell: strikes at 0 and 220 ms, at most 400 ms, second strike quieter and faded out
    s1 = _bell(330)
    s2 = _bell(330) * 0.65
    x = np.zeros(int(44100 * 0.395))
    x[:len(s1)] += s1
    o = int(44100 * 0.22)
    x[o:] += s2[:len(x) - o]
    return normalize(envelope(x, 5, 60, "cos"), -16.0)


def k_none():
    # single short rustle, 90 ms
    x = _bandpass(noise(90, 41), 1600, 3400, 3)
    t = np.arange(len(x)) / 44.1
    env = np.exp(-((t - 25) / 16.0) ** 2)
    return normalize(envelope(x * env, 5, 10, "cos"), -22.0)


def _rustle(f0, f1, seed):
    # noise through a sweeping bandpass (block by block), 120 ms, 0.8-3 kHz
    ms = 120
    x = noise(ms, seed)
    n = len(x)
    out = np.zeros(n)
    blocks = 12
    b = n // blocks
    for i in range(blocks):
        f = f0 * (f1 / float(f0)) ** (i / float(blocks - 1))
        seg = _bandpass(x, f * 0.7, f * 1.3, 2)
        out[i * b:(i + 1) * b if i < blocks - 1 else n] = seg[i * b:(i + 1) * b if i < blocks - 1 else n]
    out = lowpass(lowpass(out, 3500), 3500)
    t = np.arange(n) / float(n)
    env = np.sin(np.pi * np.minimum(1.0, t * 1.6)) ** 1.5 * (1.0 - 0.5 * t)
    return normalize(envelope(out * env, 6, 10, "cos"), -22.0)


def k_open():
    return _rustle(800, 3000, 51)


def k_close():
    return _rustle(3000, 800, 52)


def k_switch():
    def dab(seed):
        return envelope(_bandpass(noise(15, seed), 1200, 3400, 2), 3, 8, "cos")
    x = np.concatenate([dab(61), np.zeros(int(44100 * 0.06)), 0.7 * dab(62)])
    return normalize(envelope(x, 5, 5, "cos"), -20.0)


SOUNDS = {
    "scan": k_scan,
    "sure": k_quill,
    "unsure": k_unsure,
    "ready": k_ready,
    "none": k_none,
    "open": k_open,
    "close": k_close,
    "switch": k_switch,
}
# The stamp is an extra sound "accent"; only registered if the sound player knows that name
STAMP_ON = "accent" in SOUND_NAMES
if STAMP_ON:
    SOUNDS["accent"] = k_stamp


# ----------------------------------------------------------------------------
# Parchment: tile and edge strips
# ----------------------------------------------------------------------------
def _periodic(rng, h, w, beta, fx_scale=1.0, fy_scale=1.0):
    """Seamless noise (-1..1) with a 1/f^beta spectrum; fx_scale < 1 stretches it horizontally."""
    fy = np.fft.fftfreq(h)[:, None] * h / fy_scale
    fx = np.fft.fftfreq(w)[None, :] * w / fx_scale
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = 1.0 / f ** beta
    amp[0, 0] = 0.0
    ph = rng.uniform(0, 2 * np.pi, (h, w))
    z = np.real(np.fft.ifft2(amp * np.exp(1j * ph)))
    z -= z.mean()
    return z / (np.abs(z).max() or 1.0)


def _tile():
    rng = np.random.default_rng(2207)
    stains = _periodic(rng, TILE_H, TILE_W, 1.7)
    stains2 = _periodic(rng, TILE_H, TILE_W, 1.4)
    fibres = _periodic(rng, TILE_H, TILE_W, 1.0, fx_scale=0.08, fy_scale=1.0)
    grain = _periodic(rng, TILE_H, TILE_W, 0.3)
    p, f = _rgb(PARCHMENT), _rgb(STAIN)
    # only faint, medium-fine clouds: large stains made the tile grid visible
    s = np.clip((stains * 0.5 + stains2 * 0.6 + 0.1) * 0.9, 0, 1)
    img = p[None, None, :] * (1 - s[..., None] * 0.42) + f[None, None, :] * (s[..., None] * 0.42)
    img += (fibres * 5.0 + grain * 2.0)[..., None]
    return np.clip(img, 0, 255)


_STAIN_GRID = np.random.default_rng(909).uniform(0, 1, (40, 40))


def _edge_stains(X, Y):
    """Smooth, non-periodic noise 0..1 at sheet coordinates (36 px grid, cosine interpolation)."""
    gx, gy = X / 36.0, Y / 36.0
    x0, y0 = np.floor(gx).astype(int), np.floor(gy).astype(int)
    fx, fy = gx - x0, gy - y0
    fx, fy = 0.5 - 0.5 * np.cos(np.pi * fx), 0.5 - 0.5 * np.cos(np.pi * fy)
    g = _STAIN_GRID
    x0, y0 = x0 % 39, y0 % 39
    a = g[y0, x0] * (1 - fx) + g[y0, x0 + 1] * fx
    b = g[y0 + 1, x0] * (1 - fx) + g[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


def _outline(rng, n, strength=1.0):
    """Inset from the straight edge, 1..6 px, from smoothed noise with a few small tears."""
    coarse = np.interp(np.arange(n), np.arange(0, n + 40, 40), rng.uniform(0, 1, len(range(0, n + 40, 40))))
    fine = np.interp(np.arange(n), np.arange(0, n + 6, 6), rng.uniform(0, 1, len(range(0, n + 6, 6))))
    d = 1.0 + 3.2 * coarse + 1.3 * fine
    for _ in range(max(1, n // 120)):
        m = int(rng.integers(8, max(9, n - 8)))
        b = int(rng.integers(2, 5))
        d[m - b:m + b] = np.maximum(d[m - b:m + b], 5.6 - 0.6 * np.abs(np.arange(-b, b)) / b)
    return np.clip(np.round(d * strength), 1, 6).astype(int)


class _Parchment:
    """Computes the tile and edge strips once and keeps the PhotoImages (keep a reference or Tk shows nothing)."""

    def __init__(self):
        self.tile_f = None
        self.images = {}
        rng = np.random.default_rng(4711)
        self.edge_left = _outline(rng, 484)
        self.edge_right = _outline(rng, 484)
        self.edge_top = _outline(rng, W)
        self.edge_bottom = _outline(rng, W)
        # the history page is taller than the first 484 px; those stay as they are
        rng3 = np.random.default_rng(4713)
        self.edge_left = np.concatenate([self.edge_left, _outline(rng3, HIST_PAGE_H - 484)])
        self.edge_right = np.concatenate([self.edge_right, _outline(rng3, HIST_PAGE_H - 484)])
        rng2 = np.random.default_rng(4712)
        self.side_left = _outline(rng2, 392)
        self.side_right = _outline(rng2, 392)

    def _ppm(self, tk, a):
        h, w = a.shape[:2]
        data = b"P6 %d %d 255\n" % (w, h) + np.ascontiguousarray(a.astype(np.uint8)).tobytes()
        return tk.PhotoImage(data=data, format="PPM")

    def tile(self, tk):
        if "kachel" not in self.images:
            self.tile_f = _tile()
            self.images["kachel"] = self._ppm(tk, self.tile_f)
        return self.images["kachel"]

    def _area(self, w, h, ox, oy, left, right, top, bottom, x0, y0, x1, y1):
        """Parchment section [y0:y1, x0:x1] of a w x h sheet; tile origin at (ox, oy)."""
        ys = np.arange(y0, y1)
        xs = np.arange(x0, x1)
        kf = self.tile_f
        img = kf[((ys - oy) % TILE_H)[:, None], ((xs - ox) % TILE_W)[None, :]].copy()
        X, Y = np.meshgrid(xs, ys)
        e = np.minimum(X, w - 1 - X).astype(np.float32)
        if top is not None:
            e = np.minimum(e, np.minimum(Y, h - 1 - Y))
        # edge stains: non-periodic, only inside the edge strip (weight 0 at its inner edge)
        fl = _edge_stains(X, Y)
        wf = np.clip(1.0 - e / float(EDGE - 1), 0, 1) ** 0.7
        sf = (np.clip(fl * 1.6 - 0.35, 0, 1) * wf)[..., None] * 0.75
        img = img * (1 - sf) + _rgb(STAIN)[None, None, :] * sf
        r = np.clip(1.0 - e / 26.0, 0, 1) ** 1.7
        img = img * (1 - r[..., None] * 0.8) + _rgb(EDGE_SHADOW)[None, None, :] * (r[..., None] * 0.8)
        # mask of the whole sheet for the distance to the edge (only the section plus a margin)
        pad = 8
        yy = np.arange(y0 - pad, y1 + pad)
        xx = np.arange(x0 - pad, x1 + pad)
        XX, YY = np.meshgrid(xx, yy)
        inn = (XX >= 0) & (XX < w) & (YY >= 0) & (YY < h)
        yc = np.clip(YY, 0, len(left) - 1)
        inn &= XX >= left[yc]
        inn &= XX <= w - 1 - right[yc]
        if top is not None:
            xc = np.clip(XX, 0, len(top) - 1)
            inn &= YY >= top[xc]
            inn &= YY <= h - 1 - bottom[xc]
        d = cv2.distanceTransform(inn.astype(np.uint8), cv2.DIST_L2, 3)[pad:-pad, pad:-pad]
        inner = inn[pad:-pad, pad:-pad]
        charcoal = _rgb("#5a3d1e")
        t = np.clip((d - 2.0) / 3.5, 0, 1)[..., None]
        img = img * t + charcoal[None, None, :] * (1 - t)
        img[d <= 2.0] = _rgb(BURN)
        img[~inner] = _rgb(KEY)
        return img

    def overlay(self, tk, h):
        """List of (x, y, image) for an overlay of height h; the strips come after the tiles."""
        self.tile(tk)
        a = (W, h, EDGE, EDGE, self.edge_left, self.edge_right, self.edge_top, self.edge_bottom)
        if "oben" not in self.images:
            self.images["oben"] = self._ppm(tk, self._area(*a, 0, 0, W, EDGE))
        for name, box in (("unten", (0, h - EDGE, W, h)), ("links", (0, EDGE, EDGE, h - EDGE)),
                          ("rechts", (W - EDGE, EDGE, W, h - EDGE))):
            if (name, h) not in self.images:
                self.images[(name, h)] = self._ppm(tk, self._area(*a, *box))
        out = []
        for j in range(int(math.ceil((h - 2 * EDGE) / float(TILE_H)))):
            for i in range(2):
                out.append((EDGE + i * TILE_W, EDGE + j * TILE_H, self.images["kachel"]))
        out.append((0, 0, self.images["oben"]))
        out.append((0, h - EDGE, self.images[("unten", h)]))
        out.append((0, EDGE, self.images[("links", h)]))
        out.append((W - EDGE, EDGE, self.images[("rechts", h)]))
        return out

    def intro(self, tk, w, h):
        """Parchment of the splash screen (w x h without the rolls): torn on the left and right only."""
        self.tile(tk)
        a = (w, h, EDGE, 0, self.side_left, self.side_right, None, None)
        if "s_links" not in self.images:
            self.images["s_links"] = self._ppm(tk, self._area(*a, 0, 0, EDGE, h))
            self.images["s_rechts"] = self._ppm(tk, self._area(*a, w - EDGE, 0, w, h))
        out = []
        for j in range(int(math.ceil(h / float(TILE_H)))):
            for i in range(int(math.ceil((w - 2 * EDGE) / float(TILE_W)))):
                out.append((EDGE + i * TILE_W, j * TILE_H, self.images["kachel"]))
        out.append((0, 0, self.images["s_links"]))
        out.append((w - EDGE, 0, self.images["s_rechts"]))
        return out


def _sepia(thumb):
    """Thumbnail in sepia: brightness stretched, between ink and light parchment."""
    g = cv2.cvtColor(np.ascontiguousarray(thumb), cv2.COLOR_RGB2GRAY).astype(np.float32)
    lo, hi = np.percentile(g, 3), np.percentile(g, 99)
    t = np.clip((g - lo) / max(1.0, hi - lo), 0, 1) ** 0.9
    dark, mid, light = _rgb("#4a3420"), _rgb("#9c7c52"), _rgb("#f3e6c4")
    t3 = t[..., None]
    img = np.where(t3 < 0.5, dark * (1 - 2 * t3) + mid * (2 * t3), mid * (2 - 2 * t3) + light * (2 * t3 - 1))
    return np.clip(img, 0, 255)


def _wave(x0, y0, span, amp, n, periods=2.0):
    pts = []
    for i in range(n):
        u = i / float(n - 1)
        pts.append((x0 + u * span, y0 + amp * math.sin(u * periods * 2 * math.pi) * (0.6 + 0.4 * math.sin(u * math.pi))))
    return pts


def _partial(pts, u):
    """Polyline up to fraction u (0..1); the remaining points sit on the tip (same point count)."""
    n = len(pts)
    if u >= 1:
        return [c for p in pts for c in p]
    if u <= 0:
        return [c for p in [pts[0]] * n for c in p]
    # length along the line
    seg = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(n - 1)]
    target = u * sum(seg)
    out = [pts[0]]
    s = 0.0
    tip = pts[0]
    for i, l in enumerate(seg):
        if s + l >= target:
            k = (target - s) / l if l else 0
            tip = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k)
            break
        out.append(pts[i + 1])
        s += l
    out.append(tip)
    while len(out) < n:
        out.append(tip)
    return [c for p in out[:n] for c in p]


def _ease_out(t, a, b):
    """0..1 between a and b ms, ease-out curve."""
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    u = (t - a) / float(b - a)
    return 1 - (1 - u) ** 2


def _parse_grid(grid):
    try:
        col = ord(grid.split("-")[0].strip()[0].upper()) - 65
        row = int(grid.split("-")[1]) - 1
        if 0 <= col < 26 and 0 <= row < 26:
            return col, row
    except Exception:
        pass
    return None


# ----------------------------------------------------------------------------
# Skin
# ----------------------------------------------------------------------------
def setup(sma):
    tr = sma.tr
    paper = _Parchment()

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    def no_focus(obj):
        # Overlay._no_focus works on obj.root
        sma.Overlay._no_focus(obj)

    def short(text, n):
        return sma._short(text, n)

    def fit(text, px, pt, width=_width_pal):
        """Shortens text with an ellipsis until its estimated width fits into px."""
        if width(text, pt) <= px:
            return text
        while text and width(text + "\u2026", pt) > px:
            text = text[:-1]
        return text.rstrip() + "\u2026"

    def size_for(text, room, sizes):
        """Largest of the sizes at which text fits into room, otherwise the last one."""
        return next((pt for pt in sizes if _width_ink(text, pt) <= room), sizes[-1])

    def fit_lines(text, room, sizes, count):
        """Largest size at which text fits into that many lines of whole words: (size, lines)."""
        for pt in sizes:
            out = []
            for word in text.split():
                if out and _width_ink(out[-1] + " " + word, pt) <= room:
                    out[-1] += " " + word
                else:
                    out.append(word)
            if len(out) <= count and all(_width_ink(t, pt) <= room for t in out):
                return pt, out
        return sizes[-1], [fit(text, room, sizes[-1], _width_ink)]

    class Overlay(sma.Overlay):
        sound = None

        def __init__(self, tk, mon):
            self.tk = tk
            self.h = H0
            self.spot = (mon, "r")
            self.view = None
            self.visible = False
            self.root = tk.Tk()
            r = self.root
            r.overrideredirect(True)
            r.attributes("-topmost", True)
            r.attributes("-transparentcolor", KEY)
            r.attributes("-alpha", WINDOW_ALPHA)
            r.configure(bg=KEY)
            self.place(mon, "r")
            self.cv = tk.Canvas(r, width=W, height=H0, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(r)
            self.hide_job = None
            self.img = None
            self.map_box = None
            self.route_key = None
            self.t_scan = None
            r.withdraw()
            r.update_idletasks()
            no_focus(self)

        # --- Window
        def place(self, mon, side="r"):
            self.spot = (mon, side)
            x = mon["left"] + (mon["width"] - W - 24 if side == "r" else 24)
            self.root.geometry("%dx%d+%d+%d" % (W, self.h, x, mon["top"] + 24))

        def _resize(self, h):
            if h != self.h:
                self.h = h
                self.cv.config(height=h)
                self.place(*self.spot)

        def _paper(self, h):
            self.cv.delete("all")
            self._resize(h)
            for x, y, b in paper.overlay(self.tk, h):
                self.cv.create_image(x, y, anchor="nw", image=b)

        def _show(self, seconds=sma.OVERLAY_SECONDS):
            if self.hide_job:
                self.root.after_cancel(self.hide_job)
                self.hide_job = None
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.visible = True
            no_focus(self)
            if seconds:
                self.hide_job = self.root.after(int(seconds * 1000), self.hide)

        def hide(self):
            self.chain.stop()
            was_visible = self.visible
            if self.hide_job:
                try:
                    self.root.after_cancel(self.hide_job)
                except Exception:
                    pass
                self.hide_job = None
            self.visible = False
            self.root.withdraw()
            if was_visible and self.sound:
                self.sound.play("close")

        def _header(self, ms, rose=False):
            """Duration at the top right; in the result view, the small compass rose next to it."""
            if ms is not None:
                text = "%d ms" % ms
                self.cv.create_text(W - 30, 34, anchor="e", text=text, fill=FADED_TEXT, font=F_NUMBER)
                if rose:
                    b = len(text) * 7.5 + 8                 # Constantia 10, generous estimate
                    self._compass(W - 30 - b - 14, 40, 11)

        # --- Scan
        def show_scanning(self):
            self.chain.stop()
            self.view = "scanning"
            self._paper(H0)
            c = self.cv
            pts = _wave(W / 2 - 110, H0 / 2 - 12, 220, 11, 48, 2.5)
            line = c.create_line(*_partial(pts, 0), fill=INK, width=2, smooth=True)
            tip = c.create_oval(0, 0, 0, 0, fill=INK, outline="")
            c.create_text(W / 2, H0 / 2 + 34, text="Scanning", fill=FADED_TEXT, font=("Constantia", 14, "italic"))

            def frame(t):
                u = (t % 520) / 400.0           # 400 ms drawing, 120 ms pause, repeat
                c.coords(line, *_partial(pts, min(1.0, u)))
                if u < 1.0:
                    k = _partial(pts, u)
                    x, y = k[-2], k[-1]
                    c.coords(tip, x - 2, y - 2, x + 2, y + 2)
                else:
                    c.coords(tip, 0, 0, 0, 0)
                return True
            self.chain.start(16, frame)
            self._show(None)
            if self.sound:
                self.sound.play("scan")
                self.t_scan = frames.CLOCK()

        # --- Message
        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            self.chain.stop()
            self.view = "message"
            self._paper(H0)
            c = self.cv
            colour = INK_RED if color in (sma.AMBER, sma.RED) else INK
            if color == sma.CYAN:
                colour = "#3f5a67"            # sea blue, one shade darker to stay readable
            self._header(ms)
            c.create_text(W / 2, 172, text=head, fill=colour, font=("Palatino Linotype", 20, "bold"),
                          width=W - 90, justify="center")
            pts = _wave(W / 2 - 120, 198, 240, 1.0, 30, 3.0)
            stroke = c.create_line(*_partial(pts, 0), fill=INK, width=2, smooth=True)
            c.create_text(W / 2, 222, anchor="n", text=sub, fill=INK, font=("Constantia", 10),
                          width=W - 100, justify="center")
            if kind == "none":
                self._empty_field(W / 2, 112)
            elif kind == "switch":
                self._two_sheets(W / 2, 112)

            def frame(t):
                c.coords(stroke, *_partial(pts, _ease_out(t, 0, 300)))
                return t < 300
            self.chain.start(16, frame)
            self._show(seconds)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name and self.sound:
                self.sound.play(sound_name)

        def _empty_field(self, cx, cy):
            """An empty chart square (frame, grid) with a crossed-out pencil X."""
            c = self.cv
            r = 30
            c.create_rectangle(cx - r, cy - r, cx + r, cy + r, outline=SEA_BLUE, width=1)
            for k in (-1, 1):
                c.create_line(cx + k * r / 3.0, cy - r, cx + k * r / 3.0, cy + r, fill=SEA_BLUE, dash=(2, 3))
                c.create_line(cx - r, cy + k * r / 3.0, cx + r, cy + k * r / 3.0, fill=SEA_BLUE, dash=(2, 3))
            c.create_line(cx - 8, cy - 8, cx + 8, cy + 8, fill=PENCIL_DARK, width=2)
            c.create_line(cx + 8, cy - 8, cx - 8, cy + 8, fill=PENCIL_DARK, width=2)
            c.create_line(cx - 17, cy + 13, cx + 17, cy - 13, fill=PENCIL_DARK, width=2)    # crossed out

        def _two_sheets(self, cx, cy):
            """Two small sheets (screens), the active one with a red dot."""
            c = self.cv
            bw, bh, e = 46, 34, 9
            for k, active in ((-1, False), (1, True)):
                x0 = cx + (6 if k > 0 else -6 - bw)
                y0 = cy - bh / 2.0 + (0 if active else 3)
                c.create_polygon(x0, y0, x0 + bw - e, y0, x0 + bw, y0 + e, x0 + bw, y0 + bh, x0, y0 + bh,
                                 fill=NOTE_PAPER if active else PARCHMENT, outline=INK if active else FADED, width=1)
                c.create_line(x0 + bw - e, y0, x0 + bw - e, y0 + e, x0 + bw, y0 + e, fill=INK if active else FADED)
                c.create_line(x0 + 7, y0 + 13, x0 + bw - 14, y0 + 13, fill=FADED, dash=(2, 3))
                c.create_line(x0 + 7, y0 + 21, x0 + bw - 10, y0 + 21, fill=FADED, dash=(2, 3))
                if active:
                    c.create_oval(x0 + bw - 13, y0 + bh - 12, x0 + bw - 5, y0 + bh - 4, fill=INK_RED, outline="")

        def _compass(self, cx, cy, r):
            c = self.cv
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=FADED, width=1)
            for k in range(8):
                a = math.radians(k * 45 - 90)
                length = r * (1.0 if k % 2 == 0 else 0.55)
                c.create_line(cx, cy, cx + length * math.cos(a), cy + length * math.sin(a),
                              fill=INK if k % 2 == 0 else FADED, width=1)
            c.create_text(cx, cy - r - 12, text="N", fill=INK, font=("Constantia", 8, "bold"))

        # --- World map
        def _draw_grid(self, gx, gy, cell, target=None, sure=True):
            """Every fifth grid line dashed in sea blue, axis labels at A, F, K, P, U, Z and 1, 6, 11, 16, 21, 26.
            With a target (column, row): the row and column are highlighted as bands, their axis labels bold in
            red ink; a label that would sit right next to a regular label moves one step outwards and the band
            extends to it."""
            c = self.cv
            g = cell * 26
            band = _blend(PARCHMENT, INK_RED if sure else PENCIL, 0.17)
            ly = gy + g + 13                 # letters
            lx = gx - 9                      # numbers
            col = row = None
            col_outside = row_outside = False
            if target:
                col, row = target
                col_outside = col % 5 != 0
                row_outside = row % 5 != 0
                y_end = ly + 24 if col_outside else gy + g
                x_start = lx - 21 if row_outside else gx
                c.create_rectangle(gx + col * cell, gy, gx + (col + 1) * cell, y_end, fill=band, outline="")
                c.create_rectangle(x_start, gy + row * cell, gx + g, gy + (row + 1) * cell, fill=band, outline="")
            for k in (5, 10, 15, 20, 25):
                c.create_line(gx + k * cell, gy + 1, gx + k * cell, gy + g, fill=SEA_BLUE, dash=(2, 3))
                c.create_line(gx + 1, gy + k * cell, gx + g, gy + k * cell, fill=SEA_BLUE, dash=(2, 3))
            c.create_rectangle(gx, gy, gx + g, gy + g, outline=SEA_BLUE, width=1)
            hi = INK_RED_TEXT if sure else PENCIL_TEXT
            for k in (0, 5, 10, 15, 20, 25):
                c.create_text(gx + k * cell + cell / 2.0, ly, text=chr(65 + k), fill=hi if k == col else FADED_TEXT,
                              font=F_GRID_HI if k == col else F_GRID)
                c.create_text(lx, gy + k * cell + cell / 2.0, text=str(k + 1), fill=hi if k == row else FADED_TEXT,
                              font=F_GRID_HI if k == row else F_GRID, anchor="e")
            if target:
                if col_outside:
                    c.create_text(gx + col * cell + cell / 2.0, ly + 17, text=chr(65 + col), fill=hi, font=F_GRID_HI)
                if row_outside:
                    c.create_text(lx - 21, gy + row * cell + cell / 2.0, text=str(row + 1), fill=hi,
                                  font=F_GRID_HI, anchor="e")

        # --- Result
        def show_result(self, res, sure, ms, thumb, frame_count, seconds=sma.OVERLAY_SECONDS, history=None, note=None):
            self.chain.stop()
            c = self.cv
            after_scan = self.view == "scanning"      # otherwise shown without a scan screen before it
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            h = H0
            self.view = "result"
            self._paper(h)
            self._header(ms, rose=True)
            self.map_box = (GX, GY, GX + GG, GY + GG)

            # header on the left: status, name, coordinate, region
            c.create_text(30, 33, anchor="w", text=tr("sure") if sure else tr("unsure"),
                          fill=INK_RED_TEXT if sure else PENCIL_TEXT, font=F_LABEL)
            if len(name) > 21:
                f_name = F_NAME_XS
            elif len(name) > 15:
                f_name = F_NAME_S
            else:
                f_name = F_NAME
            c.create_text(30, 58, anchor="w", text=name, fill=INK, font=f_name)
            name_w = _width_pal(name, f_name[1])       # estimated width for the underline and the "?"
            qx = 30 + name_w * 0.96 + 10
            if not sure and qx + 16 <= CONTENT_END:
                # The estimate is about 10 % above the real width, which leaves room for Windows font rendering.
                # If it does not fit (long names), this second "?" is dropped; the one at the coordinate stays
                c.create_text(qx, 58, anchor="w", text="?", fill=PENCIL,
                              font=F_QUESTION)
            # Coordinate; when unsure, the "?" follows directly in red ink: a red text "B-9 ?" with the
            # coordinate alone in faded ink on top of it, both anchored at the same point
            if sure:
                c.create_text(30, 113, anchor="w", text=grid, fill=INK, font=F_COORD)
                coord_w = _width_pal(grid, 40)
            else:
                c.create_text(30, 113, anchor="w", text=grid + " ?", fill=INK_RED, font=F_COORD)
                c.create_text(30, 113, anchor="w", text=grid, fill=FADED, font=F_COORD)
                coord_w = _width_pal(grid + " ?", 40)
            rx = max(166, int(30 + coord_w + 14))
            # Region: Constantia 11; if it does not fit, one size smaller, then on two lines. It may extend
            # right up to the row numbers, unless the row label of the matched cell is at the same height
            z_ = _parse_grid(grid)
            row_y = GY + z_[1] * CELL + CELL / 2.0 if z_ and z_[1] % 5 else None
            end_x = CONTENT_END if row_y is not None and 92 < row_y < 142 else LEFT_END
            free = (end_x - rx) * 0.88
            f_reg, opt = ("Constantia", 11), {}
            if len(region) * 7.2 > free:
                f_reg = ("Constantia", 10)
                if len(region) * 6.3 > free:
                    opt = {"width": int(end_x - rx)}
            c.create_text(rx, 97, anchor="w", text=tr("region"), fill=FADED_TEXT, font=F_LABEL)
            c.create_text(rx, 109, anchor="nw", text=region, fill=INK, font=f_reg, **opt)

            # margin note: features as ten ink dots, second-best island, frames
            t_features = tr("features", n=inl)
            c.create_text(30, 148, anchor="w", text=t_features, fill=FADED_TEXT,
                          font=F_LABEL if len(t_features) <= 24 else ("Constantia", 8, "italic"))
            filled = int(round(10 * min(1.0, inl / 150.0)))
            for k in range(10):
                x = 34 + k * 14
                if k < filled:
                    c.create_oval(x - 4, 163, x + 4, 171, fill=INK, outline=INK)
                else:
                    c.create_oval(x - 4, 163, x + 4, 171, fill="", outline=FADED)
            c.create_text(34 + 10 * 14 + 4, 167, anchor="w", text=str(inl), fill=INK, font=("Constantia", 11, "bold"))
            c.create_text(30, 190, anchor="w", text=tr("second"), fill=FADED_TEXT, font=F_LABEL)
            c.create_text(30, 210, anchor="w", text="%s  ·  %s" % (short(second[1], 18), tr("n_features", n=second[0])),
                          fill=INK, font=F_NUMBER)
            c.create_text(30, 248, anchor="w", text=tr("frames"), fill=FADED_TEXT, font=F_LABEL, tags=("feld",))
            c.create_text(30, 269, anchor="w", text=str(frame_count), fill=INK, font=("Constantia", 11, "bold"), tags=("feld",))

            # sepia thumbnail on the right of the left column, ink frame, dog-ear at the top right
            bx, by = CONTENT_END - TW, 243
            sep = _sepia(thumb)
            self.img = self.tk.PhotoImage(data=b"P6 %d %d 255\n" % (TW, TH) + np.ascontiguousarray(sep.astype(np.uint8)).tobytes(),
                                          format="PPM")
            c.create_image(bx, by, anchor="nw", image=self.img, tags=("feld",))
            c.create_rectangle(bx - 1, by - 1, bx + TW, by + TH, outline=INK, width=1, tags=("feld",))
            e = 12
            c.create_polygon(bx + TW - e, by - 1, bx + TW, by - 1, bx + TW, by + e, fill=PARCHMENT, outline="", tags=("feld",))
            c.create_polygon(bx + TW - e, by - 1, bx + TW - e, by + e, bx + TW, by + e, fill=STAIN, outline=INK,
                             tags=("feld",))
            # label above the image like the other values (the seal sits at the bottom right)
            c.create_text(bx, by - 13, anchor="w", text=tr("ref_map"), fill=FADED_TEXT, font=F_FOOTER, tags=("feld",))

            # world map: bands, grid, axes, marker visible from the start
            cell = _parse_grid(grid)
            t_map = tr("world_map")
            if len(t_map) > 17:
                t_map = short(t_map, 17)          # room up to the compass rose
            c.create_text(GX, 34, anchor="w", text=t_map, fill=FADED_TEXT,
                          font=F_LABEL if len(t_map) <= 14 else ("Constantia", 8, "italic"))
            self._draw_grid(GX, GY, CELL, cell, sure)
            footer_y = h - 24
            c.create_text(30, footer_y, anchor="w", text=tr("footer"), fill=INK, font=F_FOOTER, width=W - 60)
            if note:                        # a slip of ochre paper under the chart
                pt, lines = fit_lines(note, 224, (10, 9, 8), 2)
                cut = note.find("\u00b7") + 1
                halves = [note[:cut].strip(), note[cut:].strip()]
                if len(lines) > 1 and cut and all(_width_ink(t, pt) <= 224 for t in halves):
                    lines = halves                  # rather break at the dot
                nw = max(_width_ink(t, pt) for t in lines) + 24
                nh = 11 if len(lines) == 1 else 18
                c.create_rectangle(W - 30 - nw, 349 - nh, W - 30, 349 + nh, fill=OCHRE, outline=INK)
                for k, line in enumerate(lines):
                    c.create_text(W - 30 - nw / 2.0, 349 + (k - (len(lines) - 1) / 2.0) * 15, text=line, fill=INK,
                                  font=("Palatino Linotype", pt, "bold"))

            # underline below the name (0-300 ms)
            sb = max(60.0, min(name_w, 250.0))
            pts = []
            n = 24
            for i in range(n):
                u = i / float(n - 1)
                pts.append((30 + u * sb, 80 + math.sin(u * 7.0) * 1.0))
            pts.append((30 + sb + 5, 76))            # short upstroke
            stroke = c.create_line(*_partial(pts, 0), fill=INK, width=2, state="hidden")

            # Timeline: without a scan screen before it, the seal lands at 400 ms; the stamp sound needs a 300 ms
            # gap after the end of "sure" (which waits for a "scan" sound that may still be playing)
            t_land = T_LANDING if after_scan else T_LANDING_SINGLE
            t_accent = t_land
            if after_scan and self.sound and self.t_scan is not None:
                # only the sound moves later, the seal still lands at 420 ms
                wait = max(0.0, SCAN_MS - (frames.CLOCK() - self.t_scan) * 1000.0)
                t_accent = max(t_accent, wait + SURE_MS + ACCENT_GAP + 8)
            else:
                t_accent = max(t_accent, SURE_MS + ACCENT_GAP + 8)
            dt = t_land - T_LANDING
            tp0, tp1 = T_DOTS[0], T_DOTS[1] + dt
            tk0, tk1 = T_CROSS[0] + dt, T_CROSS[1] + dt
            tkm = (tk0 + tk1) / 2.0

            # dotted line from the nearest map edge to the cell, cross or circle; ink dot and label visible from the start
            dots_xy, target = [], None
            mark_colour = INK if sure else PENCIL_DARK
            if cell:
                col, row = cell
                zx, zy = GX + col * CELL + CELL / 2.0, GY + row * CELL + CELL / 2.0
                target = (zx, zy)
                dists = [(zx - GX, (-1, 0)), (GX + GG - zx, (1, 0)), (zy - GY, (0, -1)), (GY + GG - zy, (0, 1))]
                d, (dx, dy) = min(dists, key=lambda a: a[0])
                count = max(3, min(25, int(d // 4.6)))
                for i in range(count):
                    u = i / float(count)
                    dots_xy.append((zx + dx * d * (1 - u), zy + dy * d * (1 - u)))
            line_colour = INK_RED if sure else PENCIL
            rr = 1.6 if sure else 1.5
            dot_ids = [c.create_oval(px - rr, py - rr, px + rr, py + rr, fill=line_colour, outline="", state="hidden")
                         for px, py in dots_xy]
            shown = [0]
            cross, circle = [], []
            if target:
                zx, zy = target
                c.create_oval(zx - 2.5, zy - 2.5, zx + 2.5, zy + 2.5, fill=mark_colour, outline="")
                if sure:
                    cross = [c.create_line(zx - 7, zy - 7, zx - 7, zy - 7, fill=INK_RED, width=2),
                             c.create_line(zx + 7, zy - 7, zx + 7, zy - 7, fill=INK_RED, width=2)]
                else:
                    circle = [(zx + 10 * math.cos(a / 28.0 * 2 * math.pi), zy + 10 * math.sin(a / 28.0 * 2 * math.pi))
                             for a in range(29)]
                    cross = [c.create_line(*_partial(circle, 0), fill=PENCIL_DARK, width=2)]
                # small coordinate next to the marker, always inside the map: top right, otherwise left or below
                right = zx < GX + GG - 70
                top = zy > GY + 30
                label = grid + ("" if sure else " ?")
                ex = zx + 13 if right else zx - 13
                ey = zy - 17 if top else zy + 17
                eb = len(label) * 7.6 + 2
                x0, x1 = (ex - 5, ex + eb + 5) if right else (ex - eb - 5, ex + 5)
                # knocked out: grid lines stop 5 px before the text, the patch uses the map background colour
                c.create_rectangle(x0, ey - 11, x1, ey + 11, fill=_blend(PARCHMENT, STAIN, 0.25), outline="")
                c.create_text(ex, ey, anchor="w" if right else "e", text=label,
                              fill=INK if sure else PENCIL_TEXT, font=F_MARK)

            # seal (sure results only): fixed at the bottom right of the left column, over the corner of the thumbnail
            seal = []
            sx, sy, sr = bx + TW - 8, by + TH - 6, 23
            if sure:
                seal.append((c.create_oval(0, 0, 0, 0, fill=INK_RED, outline=SEAL_RIM, width=3, state="hidden",
                                             tags=("feld",)), "o", 1.0))
                seal.append((c.create_oval(0, 0, 0, 0, fill="", outline=SEAL_EMBOSS, width=1, state="hidden",
                                             tags=("feld",)), "o", 0.72))
                anchor_lines = [((0, -0.52), (0, 0.42)), ((-0.24, -0.30), (0.24, -0.30)), ((-0.42, 0.10), (-0.20, 0.38)),
                         ((-0.20, 0.38), (0, 0.42)), ((0, 0.42), (0.20, 0.38)), ((0.20, 0.38), (0.42, 0.10))]
                for a, b in anchor_lines:
                    seal.append((c.create_line(0, 0, 0, 0, fill=SEAL_EMBOSS, width=2, state="hidden", tags=("feld",)),
                                   "l", (a, b)))
                seal.append((c.create_oval(0, 0, 0, 0, fill="", outline=SEAL_EMBOSS, width=2, state="hidden",
                                             tags=("feld",)), "r", 0.0))

            def place_seal(sk, oy):
                for oid, part, p in seal:
                    if part == "o":
                        r = sr * p * sk
                        c.coords(oid, sx - r, sy + oy - r, sx + r, sy + oy + r)
                    elif part == "r":
                        r = sr * 0.12 * sk
                        c.coords(oid, sx - r, sy + oy - 0.52 * sr * sk - r, sx + r, sy + oy - 0.52 * sr * sk + r)
                    else:
                        (ax, ay), (bx_, by_) = p
                        c.coords(oid, sx + ax * sr * sk, sy + oy + ay * sr * sk, sx + bx_ * sr * sk, sy + oy + by_ * sr * sk)
                    c.itemconfig(oid, state="normal")

            anim = {"stempel": False, "feld": 0}
            t_fall = t_land - 48                     # 140 % -> 100 % in three frames, lands at t_land

            def frame(t):
                c.coords(stroke, *_partial(pts, _ease_out(t, 0, 300)))
                if t > 0:
                    c.itemconfig(stroke, state="normal")
                if dots_xy:
                    due = 0 if t < tp0 else min(len(dots_xy), 1 + int((t - tp0) / ((tp1 - tp0) / float(len(dots_xy)))))
                    while shown[0] < due:
                        c.itemconfig(dot_ids[shown[0]], state="normal")
                        shown[0] += 1
                if target and cross:
                    zx, zy = target
                    if sure:
                        u1, u2 = _ease_out(t, tk0, tkm), _ease_out(t, tkm, tk1)
                        c.coords(cross[0], zx - 7, zy - 7, zx - 7 + 14 * u1, zy - 7 + 14 * u1)
                        c.coords(cross[1], zx + 7, zy - 7, zx + 7 - 14 * u2, zy - 7 + 14 * u2)
                    else:
                        c.coords(cross[0], *_partial(circle, _ease_out(t, tk0, tk1)))
                if seal and t >= t_fall:
                    k = int((t - t_fall) // 16)
                    sk = (1.4, 1.27, 1.13, 1.0)[min(3, k)]
                    # impact: only the data area (thumbnail, frames, seal) sinks by 2 px for one frame
                    field_due = 2 if k == 3 else 0
                    if field_due != anim["feld"]:
                        c.move("feld", 0, field_due - anim["feld"])
                        anim["feld"] = field_due
                    place_seal(sk, anim["feld"])
                if seal and t >= t_accent and not anim["stempel"]:
                    anim["stempel"] = True
                    if STAMP_ON and self.sound:
                        self.sound.play("accent")
                done = t >= max(t_land, t_accent) + 40 and anim["feld"] == 0
                return not done
            self.chain.start(16, frame)
            self._show(seconds)
            if self.sound:
                self.sound.play("sure" if sure else "unsure")

        # --- Pages: the voyage on the chart above, the ship's log below
        def _page_head(self, title, accent):
            c = self.cv
            pt = size_for(title, 300, (15, 14, 13, 12))
            c.create_text(30, 34, anchor="w", text=fit(title, 300, pt, _width_ink), fill=accent,
                          font=("Palatino Linotype", pt, "bold"))

        def _divider(self, y, accent=INK_RED):
            """Dotted rule with a small diamond in the middle."""
            c = self.cv
            mid = W / 2.0
            c.create_line(30, y, mid - 14, y, fill=FADED, dash=(1, 3))
            c.create_line(mid + 14, y, W - 30, y, fill=FADED, dash=(1, 3))
            c.create_polygon(mid - 8, y, mid, y - 4, mid + 8, y, mid, y + 4, fill=accent, outline="")

        def _seal_mark(self, x, y, r=5):
            c = self.cv
            c.create_oval(x - r, y - r, x + r, y + r, fill=INK_RED, outline=SEAL_RIM)
            c.create_oval(x - r * 0.45, y - r * 0.45, x + r * 0.45, y + r * 0.45, fill="", outline=SEAL_EMBOSS)

        def _key_tags(self, pairs, y):
            """Keys as small paper tags with their labels on one line, spread over the full width. The arrows
            are set in Consolas, which is known to have them."""
            c = self.cv
            room = W - 60.0

            def parts(key):
                cut = min([key.find(a) for a in ARROWS if a in key] or [len(key)])
                return key[:cut], key[cut:]

            def tag(key, pt):
                a, b = parts(key)
                return _width_ink(a, pt), len(b) * 0.6 * pt * 96 / 72.0

            def needs(pt):
                return [sum(tag(k, pt)) + 18 + _width_ink(t, pt) for k, t in pairs]
            pt = 9 if sum(needs(9)) + 24 <= room else 8
            gap = max(8.0, (room - sum(needs(pt))) / max(1, len(pairs) - 1))
            cut = max(0.0, sum(needs(pt)) + 8.0 * (len(pairs) - 1) - room) / max(1, len(pairs))
            x = 30.0
            for key, label in pairs:
                (a, b), (wa, wb) = parts(key), tag(key, pt)
                kw = wa + wb + 11
                lw = max(20.0, _width_ink(label, pt) - cut)
                c.create_rectangle(x, y - 10, x + kw, y + 10, fill=NOTE_PAPER, outline=FADED)
                if b:
                    c.create_text(x + 5 + wa * 0.93, y, anchor="e", text=a, fill=INK, font=("Palatino Linotype", pt, "bold"))
                    c.create_text(x + 5 + wa * 0.93, y, anchor="w", text=b, fill=INK, font=("Consolas", pt, "bold"))
                else:
                    c.create_text(x + kw / 2.0, y, text=a, fill=INK, font=("Palatino Linotype", pt, "bold"))
                c.create_text(x + kw + 7, y, anchor="w", text=fit(label, lw + 0.5, pt, _width_ink), fill=INK,
                              font=("Constantia", pt, "italic"))
                x += kw + 7 + lw + gap

        def _note(self, x0, y0, x1, y1, on, ear=9):
            """A paper note with a dog-ear; the chosen one is soaked in ink."""
            c = self.cv
            c.create_rectangle(x0, y0, x1, y1, fill=INK if on else NOTE_PAPER, outline=INK if on else FADED)
            c.create_polygon(x1 - ear, y0 - 1, x1 + 2, y0 - 1, x1 + 2, y0 + ear, fill=PARCHMENT, outline="")
            c.create_polygon(x1 - ear, y0, x1 - ear, y0 + ear, x1, y0 + ear, fill=STAIN, outline=INK if on else FADED)

        def show_menu(self, menu, seconds=None):
            opened = not self.visible
            self.chain.stop()
            self.view = "menu"
            c = self.cv
            self._paper(MENU_PAGE_H)
            self.map_box = None
            self._page_head(menu["title"], INK)
            ver = menu["version"]
            c.create_text(W - 30, 34, anchor="e", text=ver, fill=FADED_TEXT, font=F_FOOTER)
            x = W - 30 - _width_ink(ver, 8) - 12
            self._seal_mark(x, 34)
            for label, value in menu["status"][3:4]:
                vx = x - 18
                c.create_text(vx, 34, anchor="e", text=value, fill=INK, font=("Palatino Linotype", 9, "bold"))
                lx = vx - _width_ink(value, 9) - 6
                room = lx - 42 - min(300, _width_ink(menu["title"], 15))
                c.create_text(lx, 34, anchor="e", text=fit(label, room, 8, _width_ink), fill=FADED_TEXT, font=F_FOOTER)

            # The rows share the same height on both pages, so the window never changes size
            pitch = MENU_ROWS_H / float(max(1, len(menu["items"])))
            for i, it in enumerate(menu["items"]):
                y0 = MENU_TOP + i * pitch
                y1 = y0 + pitch - 5
                y = (y0 + y1) / 2.0
                on = it["selected"]
                self._note(30, y0, W - 30, y1, on)
                if on:
                    self._seal_mark(45, y, 7)
                text_col = LIGHT if on else INK
                room = 350.0
                if it["key"]:
                    cap = _width_ink(it["key"], 9) + 12
                    c.create_rectangle(412 - cap, y - 10, 412, y + 10, fill=INK if on else PARCHMENT,
                                       outline=LIGHT if on else FADED)
                    c.create_text(412 - cap / 2.0, y, text=it["key"], fill=LIGHT if on else FADED_TEXT,
                                  font=("Palatino Linotype", 9, "bold"))
                    room -= cap + 8
                elif it["id"] == "history" and menu.get("history"):     # one ink dot per place, as on that page
                    room = 230.0
                    n = max(1, menu["history"]["max"])
                    self._dots(312, 100.0 / n, y, n, menu["history"]["count"], 3.5, LIGHT if on else INK)
                pt = size_for(it["label"], room, (13, 12, 11, 10, 9))
                c.create_text(62, y, anchor="w", text=fit(it["label"], room, pt, _width_ink), fill=text_col,
                              font=("Palatino Linotype", pt, "bold"))
                if it["value"]:
                    vt = size_for(it["value"], 104, (12, 11, 10, 9, 8))
                    c.create_text(W - 44, y, anchor="e", text=fit(it["value"], 104, vt, _width_ink),
                                  fill=LIGHT if on else INK_RED_TEXT, font=("Palatino Linotype", vt, "bold"))

            # The keys that have no row of their own
            self._key_tags(menu["keys"], MENU_PAGE_H - 74)
            self._divider(MENU_PAGE_H - 54)
            self._key_tags(menu["nav"], MENU_PAGE_H - 34)
            self._page_open(seconds, None, opened)

        def _page_open(self, seconds, frame, opened):
            if frame:
                self.chain.start(16, frame)
            self._show(seconds)
            if opened and self.sound:
                self.sound.play("open")

        def _dots(self, x, step, y, n, filled, r, color):
            for k in range(n):
                cx = x + k * step
                self.cv.create_oval(cx - r, y - r, cx + r, y + r, fill=color if k < filled else "", outline=color)

        def _sort_symbol(self, sort, x, y, color):
            """Rising bars, falling bars or a route from a dot to a cross."""
            c = self.cv
            if sort == "route":
                pts = ((-18, 6), (-6, -6), (6, 5), (17, -6))
                c.create_line(*[v for dx, dy in pts for v in (x + dx, y + dy)], fill=color, width=2, dash=(3, 2))
                for dx, dy in pts[:-1]:
                    c.create_oval(x + dx - 3, y + dy - 3, x + dx + 3, y + dy + 3, outline="", fill=color)
                ex, ey = x + pts[-1][0], y + pts[-1][1]
                c.create_line(ex - 4, ey - 4, ex + 4, ey + 4, fill=color, width=2)
                c.create_line(ex - 4, ey + 4, ex + 4, ey - 4, fill=color, width=2)
                return
            for k in range(4):
                tall = 4 + 4 * (k if sort == "old" else 3 - k)
                c.create_line(x - 12 + 8 * k, y + 8, x - 12 + 8 * k, y + 8 - tall, fill=color, width=4)

        def _margin(self, hist):
            """Margin notes right of the chart: fill level, length and the two actions."""
            c = self.cv
            x0, x1 = IX0, IX1
            text = tr("hist_count", n=hist["count"], max=hist["max"])
            pt = size_for(text, x1 - x0, (11, 10, 9, 8))
            c.create_text(x0, 65, anchor="w", text=fit(text, x1 - x0, pt, _width_ink), fill=INK,
                          font=("Palatino Linotype", pt, "bold"))
            n = max(1, hist["max"])
            self._dots(x0 + 5, (x1 - x0 - 10.0) / max(1, n - 1), 87, n, hist["count"], 5, INK)
            if hist["length"] is not None:
                text = tr("hist_length", d=int(round(hist["length"])))
                pt = size_for(text, x1 - x0, (14, 13, 12, 11, 10))
                c.create_text(x0, 113, anchor="w", text=fit(text, x1 - x0, pt, _width_ink), fill=INK_RED_TEXT,
                              font=("Palatino Linotype", pt, "bold"))
            else:
                c.create_line(x0, 113, x0 + 24, 113, fill=FADED, dash=(1, 3))
            for act in hist["actions"]:
                if act["id"] == "sort":
                    self._sort_note(act, hist)
                else:
                    self._clear_note(act)

        def _sort_note(self, act, hist):
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, SORT_Y0, SORT_Y1
            on = act["selected"]
            c.create_rectangle(x0, y0, x1, y1, fill=NOTE_PAPER, outline=INK if on else FADED, width=2 if on else 1)
            c.create_rectangle(x0, y0, x1, y0 + 26, fill=INK if on else PARCHMENT, outline=INK if on else FADED)
            if on:
                self._seal_mark(x0 + 14, y0 + 13, 6)
            pt = size_for(act["label"], x1 - x0 - 38, (11, 10, 9))
            c.create_text(x0 + 28, y0 + 13, anchor="w", text=fit(act["label"], x1 - x0 - 38, pt, _width_ink),
                          fill=LIGHT if on else INK, font=("Palatino Linotype", pt, "bold"))
            value = act["value"] or hist["sort_label"]
            room = x1 - x0 - 20
            pt = size_for(value, room, (14, 13, 12, 11, 10, 9))
            c.create_text(x0 + 10, y0 + 47, anchor="w", text=fit(value, room, pt, _width_ink), fill=INK_RED_TEXT,
                          font=("Palatino Linotype", pt, "bold"))
            step = (x1 - x0 - 18 + 6) / 3.0
            for k, sort in enumerate(("old", "new", "route")):
                tx = x0 + 9 + k * step
                active = sort == hist["sort"]
                c.create_rectangle(tx, y1 - 41, tx + step - 6, y1 - 9, fill=INK_RED if active else PARCHMENT,
                                   outline=INK_RED_TEXT if active else FADED)
                self._sort_symbol(sort, tx + (step - 6) / 2.0, y1 - 25, LIGHT if active else FADED_TEXT)

        def _clear_note(self, act):
            """At rest a quiet note; the first question is on ochre paper, the second under red wax with a
            row of crosses."""
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, CLEAR_Y0, CLEAR_Y1
            ask, on = act["confirm"], act["selected"]
            mid = (x0 + x1) / 2.0
            if not ask:
                self._note(x0, y0, x1, y1, on)
                if on:
                    self._seal_mark(x0 + 14, (y0 + y1) / 2.0, 6)
                pt, lines = fit_lines(act["label"], x1 - x0 - 46, (12, 11, 10, 9, 8), 2)
                for k, line in enumerate(lines):
                    y = (y0 + y1) / 2.0 + (k - (len(lines) - 1) / 2.0) * 19
                    c.create_text(x0 + 28, y, anchor="w", text=line, fill=LIGHT if on else INK,
                                  font=("Palatino Linotype", pt, "bold"))
                return
            fill, ink = (OCHRE, INK) if ask == 1 else (INK_RED, LIGHT)
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline=INK, width=2)
            if ask == 2:
                for k in range(13):
                    x = mid + (k - 6) * 14
                    c.create_line(x - 3, y0 + 5, x + 3, y0 + 11, fill=ink, width=2)
                    c.create_line(x - 3, y0 + 11, x + 3, y0 + 5, fill=ink, width=2)
            pt, lines = fit_lines(act["label"], x1 - x0 - 16, (11, 10, 9, 8), 2)
            cut = act["label"].find("? ") + 1           # break after the question mark if both halves fit
            if cut:
                halves = [act["label"][:cut], act["label"][cut + 1:]]
                half_pt = size_for(max(halves, key=lambda t: _width_ink(t, 11)), x1 - x0 - 16, (11, 10, 9, 8))
                if half_pt >= pt and all(_width_ink(t, half_pt) <= x1 - x0 - 16 for t in halves):
                    pt, lines = half_pt, halves
            for k, line in enumerate(lines):
                y = y0 + (29 if ask == 1 else 34) + (k - (len(lines) - 1) / 2.0) * 17
                c.create_text(mid, y, text=line, fill=ink, font=("Palatino Linotype", pt, "bold"))
            # three presses, the ones already made are filled
            for k in range(3):
                x = mid + (k - 1) * 26
                c.create_oval(x - 5, y1 - 15, x + 5, y1 - 5, outline=ink, width=2, fill=ink if k < ask else fill)

        def _voyage(self, entries):
            """Chart with the route in red ink. Returns the legs as (line, arrow, p, q) and the marks as one
            list of canvas ids per point; everything is drawn in full."""
            c = self.cv
            self._draw_grid(MX, MY, MC)
            x1, y1 = MX + MG, MY + MG
            self.map_box = (MX, MY, x1, y1)
            spots = []
            for i, e in enumerate(entries):
                z = _parse_grid(e["grid"])
                if z:
                    spots.append((MX + z[0] * MC + MC / 2.0, MY + z[1] * MC + MC / 2.0, i, e.get("sure", True)))
            pts = [s[:2] for s in spots]
            last = len(pts) - 1
            if not pts:
                self._compass(MX + MG / 2.0, MY + MG / 2.0 + 6, 46)
                return [], []

            def tone(i):                # the quill runs dry on the way: full ink at the start, lighter towards the end
                return _blend(INK_RED, PARCHMENT, 0.35 * i / float(max(1, last)))
            legs = []
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                legs.append([c.create_line(p[0], p[1], q[0], q[1], fill=tone(i), width=2, dash=(4, 3)), None, p, q])
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < 30:
                    continue
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                ax, ay = p[0] + ux * (d * 0.5 + 4), p[1] + uy * (d * 0.5 + 4)
                legs[i][1] = c.create_polygon(ax, ay, ax - 10 * ux - 5 * uy, ay - 10 * uy + 5 * ux,
                                              ax - 10 * ux + 5 * uy, ay - 10 * uy - 5 * ux, fill=tone(i), outline="")
            ends = [i in (0, last) for i in range(len(pts))]
            labels = [str(s[2] + 1) for s in spots]
            sizes = [(len(t) * (8.5 if e else 7.5) + 4, 18 if e else 16) for t, e in zip(labels, ends)]
            radii = [8 if e else 4 for e in ends]
            where = _place_numbers(pts, sizes, radii, self.map_box)
            marks = []
            for i, ((px, py), (x, y), (w, hh), r) in enumerate(zip(pts, where, sizes, radii)):
                ids = []
                if math.hypot(x - px, y - py) > r + max(w, hh) / 2.0 + 6:
                    ids.append(c.create_line(px, py, x, y, fill=FADED))
                marks.append(ids)
            for (x, y), (w, hh), ids in zip(where, sizes, marks):
                ids.append(c.create_rectangle(x - w / 2.0, y - hh / 2.0, x + w / 2.0, y + hh / 2.0,
                                              fill=MAP_PATCH, outline=""))
            for i, ((x, y), ids) in enumerate(zip(pts, marks)):
                sure = spots[i][3]
                if i == 0:                              # the start is a ringed dot, the end a cross
                    ids.append(c.create_oval(x - 8, y - 8, x + 8, y + 8, fill=MAP_PATCH, outline=INK, width=2))
                    ids.append(c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=INK, outline=""))
                elif i == last:
                    ids.append(c.create_line(x - 7, y - 7, x + 7, y + 7, fill=INK_RED, width=3))
                    ids.append(c.create_line(x + 7, y - 7, x - 7, y + 7, fill=INK_RED, width=3))
                elif sure:
                    ids.append(c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=INK, outline=""))
                else:
                    ids.append(c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=MAP_PATCH, outline=PENCIL_DARK, width=2))
            for i, ((x, y), t, e) in enumerate(zip(where, labels, ends)):
                marks[i].append(c.create_text(x, y, text=t, fill=INK_RED_TEXT if i == last and last else INK,
                                              font=("Constantia", 11 if e else 10, "bold")))
            return legs, marks

        def _log(self, entries, empty):
            """Two even columns of up to five islands: name, then square, region and time."""
            c = self.cv
            n = len(entries)
            rows = (n + 1) // 2
            free = LY + rows * LOG_ROW
            if n and LY + LH - free >= 40:              # open water below a short list instead of blank lines
                for k in range(int((LY + LH - free - 14) // 22)):
                    y = free + 20 + k * 22
                    for j in range(4 - k % 2):
                        c.create_line(*[v for p in _wave(64 + 130 * j + 65 * (k % 2), y, 62, 3, 24, 2.0) for v in p],
                                      fill=SEA_BLUE, width=1, smooth=True)
            if not n:
                head, sub = empty
                pt = size_for(head, W - 90, (20, 19, 18, 17, 16, 15, 14))
                c.create_text(W / 2, LY + 74, text=fit(head, W - 90, pt, _width_ink), fill=INK_RED_TEXT,
                              font=("Palatino Linotype", pt, "bold"))
                wave = _wave(W / 2 - 120, LY + 100, 240, 1.0, 30, 3.0)
                c.create_line(*[v for p in wave for v in p], fill=INK, width=2, smooth=True)
                sp = size_for(sub, W - 80, (11, 10, 9))
                c.create_text(W / 2, LY + 124, text=fit(sub, W - 80, sp, _width_ink), fill=INK,
                              font=("Constantia", sp, "italic"))
                return
            for i, e in enumerate(entries):
                x = 30 + (LOG_W + 16) * (i // rows)
                top = LY + (i % rows) * LOG_ROW
                y = top + LOG_ROW / 2.0
                sure = e.get("sure", True)
                colour = INK if sure else PENCIL_TEXT
                if i % rows == 0:
                    c.create_line(x, top, x + LOG_W, top, fill=FADED)
                if i % rows == rows - 1 or i == n - 1:
                    c.create_line(x, top + LOG_ROW, x + LOG_W, top + LOG_ROW, fill=FADED)
                else:
                    c.create_line(x, top + LOG_ROW, x + LOG_W, top + LOG_ROW, fill=FADED, dash=(1, 3))
                end = i == n - 1 and n > 1
                if i == 0 or end:                       # like the marks on the chart: ink at the start, red at the end
                    c.create_oval(x, y - 11, x + 22, y + 11, fill=INK_RED if end else INK,
                                  outline=SEAL_RIM if end else INK)
                c.create_text(x + 11, y, text=str(i + 1), fill=LIGHT if i == 0 or end else INK,
                              font=("Constantia", 10, "bold"))
                room = LOG_W - 30
                pt = size_for(e["name"], room, (12, 11, 10))
                c.create_text(x + 30, y - 9, anchor="w", text=fit(e["name"], room, pt, _width_ink), fill=colour,
                              font=("Palatino Linotype", pt, "bold"))
                grid = e["grid"] + ("" if sure else " ?")
                gw = _width_ink(grid, 11)
                c.create_text(x + 30, y + 11, anchor="w", text=grid, fill=INK_RED_TEXT if sure else PENCIL_TEXT,
                              font=("Palatino Linotype", 11, "bold"))
                c.create_text(x + 30 + gw + 8, y + 11, anchor="w",
                              text=fit(e["region"], room - gw - 8 - 44, 9, _width_ink), fill=FADED_TEXT, font=F_LABEL)
                c.create_text(x + LOG_W, y + 11, anchor="e", text=e["time"], fill=FADED_TEXT, font=("Constantia", 9))

        def show_history(self, entries, seconds=None, menu=None):
            entries = list(entries)[:sma.HISTORY_MAX]
            hist = (menu or {}).get("history") or {
                "count": len(entries), "max": sma.HISTORY_MAX, "sort": None, "sort_label": "", "length": None,
                "actions": [], "empty": ("", "")}
            key = (hist["sort"], tuple(e["grid"] for e in entries))
            opened = not self.visible
            # moving between the two actions redraws the page without the entrance
            entering = opened or self.view != "history" or key != self.route_key
            self.chain.stop()
            self.view = "history"
            self.route_key = key
            c = self.cv
            self._paper(HIST_PAGE_H)
            ask = max([a["confirm"] for a in hist["actions"]] or [0])
            self._page_head(tr("hist_title"), INK_RED_TEXT if ask else INK)
            legs, marks = self._voyage(entries)
            self._margin(hist)
            self._log(entries, hist["empty"])
            if menu:
                self._divider(HIST_PAGE_H - 54)
                self._key_tags(menu["nav"], HIST_PAGE_H - 34)

            # Entrance: the route is drawn in ink, each point appears when the quill reaches it (0-600 ms)
            frame = None
            if entering and legs:
                lengths = [math.hypot(q[0] - p[0], q[1] - p[1]) for _, _, p, q in legs]
                total = sum(lengths) or 1.0
                begin = [sum(lengths[:k]) for k in range(len(marks))]
                for line, arrow, p, q in legs:
                    c.coords(line, p[0], p[1], p[0], p[1])
                for oid in [a for _, a, _, _ in legs if a] + [o for ids in marks[1:] for o in ids]:
                    c.itemconfig(oid, state="hidden")

                def frame(t):
                    s = _ease_out(t, 0, 600) * total
                    for (line, arrow, p, q), b, l in zip(legs, begin, lengths):
                        v = max(0.0, min(1.0, (s - b) / l)) if l else 1.0
                        c.coords(line, p[0], p[1], p[0] + (q[0] - p[0]) * v, p[1] + (q[1] - p[1]) * v)
                        if arrow and v > 0.6:
                            c.itemconfig(arrow, state="normal")
                    for b, ids in zip(begin, marks):
                        if s >= b - 1e-6 * total:
                            for oid in ids:
                                c.itemconfig(oid, state="normal")
                    return t < 600
            self._page_open(seconds, frame, opened)

    class Splash:
        sound = None
        W, H = 760, 420

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.mon = mon
            self.loaded = False
            self.played = False
            self.status = tr("loading")
            self.t_done = None
            self.ending = False
            self.win = tk.Toplevel(root)
            self.root = self.win                     # for no_focus (works on .root)
            w = self.win
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.attributes("-transparentcolor", KEY)
            w.attributes("-alpha", WINDOW_ALPHA)
            w.configure(bg=KEY)
            self.h = 60
            self._geo(self.h)
            self.cv = tk.Canvas(w, width=self.W, height=self.H, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(w)
            self._build()
            self._set_height(60)
            no_focus(self)
            self.chain.start(16, self._frame)

        def _geo(self, h):
            x = self.mon["left"] + (self.mon["width"] - self.W) // 2
            y = self.mon["top"] + (self.mon["height"] - h) // 2
            self.win.geometry("%dx%d+%d+%d" % (self.W, h, x, y))

        def _build(self):
            c = self.cv
            ph = self.H - 28                          # parchment between the rolls
            for x, y, b in paper.intro(self.tk, self.W, ph):
                c.create_image(x, y + 14, anchor="nw", image=b, tags=("p",))
            # compass rose on the left: 16 strokes, 50 ms each
            cx, cy, R = 188, 200, 92
            self.rose = []
            circle = [(cx + R * math.cos(a / 32.0 * 2 * math.pi), cy + R * math.sin(a / 32.0 * 2 * math.pi)) for a in range(33)]
            inner = [(cx + R * 0.34 * math.cos(a / 24.0 * 2 * math.pi), cy + R * 0.34 * math.sin(a / 24.0 * 2 * math.pi)) for a in range(25)]
            strokes = [("kreis", circle), ("kreis", inner)]
            for k in range(8):
                a = math.radians(k * 45 - 90)
                length = R * (0.98 if k % 2 == 0 else 0.62)
                b = math.radians(k * 45 - 90 + 90)
                half_w = 9 if k % 2 == 0 else 6
                tip = (cx + length * math.cos(a), cy + length * math.sin(a))
                flank = (cx + half_w * math.cos(b), cy + half_w * math.sin(b))
                strokes.append(("strahl", [flank, tip, (cx - half_w * math.cos(b), cy - half_w * math.sin(b))]))
            for k in range(4):
                a = math.radians(k * 90 + 45)
                strokes.append(("strahl", [(cx + R * 0.36 * math.cos(a), cy + R * 0.36 * math.sin(a)),
                                           (cx + R * 0.8 * math.cos(a), cy + R * 0.8 * math.sin(a))]))
            strokes.append(("strahl", [(cx - R - 8, cy), (cx + R + 8, cy)]))
            strokes.append(("strahl", [(cx, cy - R - 8), (cx, cy + R + 8)]))
            for part, pts in strokes[:16]:
                colour = INK if part == "strahl" else FADED
                oid = c.create_line(*_partial(pts, 0), fill=colour, width=2 if part == "strahl" else 1, state="hidden", tags=("p",))
                self.rose.append((oid, pts))
            self.n_text = c.create_text(cx, cy - R - 16, text="N", fill=INK_RED, font=("Palatino Linotype", 14, "bold"),
                                        state="hidden", tags=("p",))
            # title on the right
            self.title = "Map Analyzer"
            self.title_id = c.create_text(372, 132, anchor="w", text="", fill=INK,
                                          font=("Palatino Linotype", 34, "italic"), tags=("p",))
            self.sub_id = c.create_text(376, 176, anchor="w", text=tr("subtitle"), fill=FADED_TEXT, font=("Constantia", 10),
                                        state="hidden", tags=("p",))
            # route with a ship across the lower half
            self.rx0, self.rx1, self.ry = 372, 690, 268
            self.route = c.create_line(self.rx0, self.ry, self.rx0, self.ry, fill=FADED, width=2, dash=(2, 5), tags=("p",))
            k = self.rx1
            self.cross = [c.create_line(k - 6, self.ry - 6, k + 6, self.ry + 6, fill=INK_RED, width=2, tags=("p",)),
                          c.create_line(k + 6, self.ry - 6, k - 6, self.ry + 6, fill=INK_RED, width=2, tags=("p",))]
            self.ship = [c.create_line(0, 0, 0, 0, fill=INK, width=2, tags=("p",)),
                           c.create_polygon(0, 0, 0, 0, 0, 0, fill=INK, outline=INK, tags=("p",)),
                           c.create_line(0, 0, 0, 0, fill=INK, width=1, tags=("p",))]
            self.status_id = c.create_text(self.rx0, 300, anchor="w", text=self.status, fill=FADED_TEXT,
                                           font=("Constantia", 11), tags=("p",))
            self.keys_id = c.create_text(self.rx0, 324, anchor="w", text="", fill=INK,
                                         font=("Constantia", 10, "italic"), tags=("p",))
            c.create_text(48, self.H - 40, anchor="w", text="v" + sma.APP_VERSION, fill=FADED_TEXT, font=("Constantia", 8),
                          tags=("p",))
            c.create_text(self.W - 48, self.H - 44, anchor="e", text="by Flugzahn", fill=FADED_TEXT,
                          font=("Segoe Script", 11), tags=("p",))
            # rolls at the top and bottom (brown gradient, dark at the outside)
            steps = ["#1a1008", "#3a2612", "#5a3c1c", "#734d25", "#86592b", "#93622f", "#9a6732",
                      "#93622f", "#86592b", "#734d25", "#5f3f1d", "#472e15", "#30200e", "#1a1008"]
            self.roll_top, self.roll_bottom = [], []
            for i, f in enumerate(steps):
                self.roll_top.append(c.create_line(0, i, self.W, i, fill=f))
                self.roll_bottom.append(c.create_line(0, 0, self.W, 0, fill=f))
            self.p_off = 0.0

        def _set_height(self, h):
            """Window height h, parchment centred, rolls at the edges."""
            h = int(round(h))
            c = self.cv
            due = (h - self.H) / 2.0
            d = round(due - self.p_off)
            if d:
                c.move("p", 0, d)
                self.p_off += d
            for i, oid in enumerate(self.roll_bottom):
                y = h - 14 + i
                c.coords(oid, 0, y, self.W, y)
            self.cv.config(height=h)
            self._geo(h)
            self.h = h

        def _ship(self, x):
            c, y = self.cv, self.ry + self.p_off
            c.coords(self.ship[0], x - 11, y - 3, x + 11, y - 3)              # hull line
            c.coords(self.ship[1], x - 1, y - 6, x - 1, y - 22, x + 9, y - 6)  # triangular sail
            c.coords(self.ship[2], x - 11, y - 3, x - 7, y + 1)              # bow

        def finish_loading(self, status):
            self.status = status
            if not self.loaded:
                self.loaded = True
                self.t_done = None                  # set by the next frame callback
                if self.sound and not self.played:
                    self.played = True
                    self.sound.play("ready")

        def _frame(self, t):
            c = self.cv
            if self.loaded and self.t_done is None:
                self.t_done = t
            # 0-400 ms: the parchment unrolls
            if not self.ending:
                hh = 60 + (self.H - 60) * _ease_out(t, 0, 400)
                if int(round(hh)) != self.h:
                    self._set_height(hh)
            # compass rose from 400 ms, 16 strokes at 50 ms each
            for k, (oid, pts) in enumerate(self.rose):
                u = max(0.0, min(1.0, (t - 400 - k * 50) / 50.0))
                if u <= 0:
                    c.itemconfig(oid, state="hidden")
                    continue
                c.itemconfig(oid, state="normal")
                c.coords(oid, *_partial(pts, u))
                if self.p_off:
                    c.move(oid, 0, self.p_off)
            if t >= 400 + 16 * 50:
                c.itemconfig(self.n_text, state="normal")
            # title from 450 ms, one letter every 45 ms
            n = max(0, min(len(self.title), int((t - 450) // 45) + 1)) if t >= 450 else 0
            c.itemconfig(self.title_id, text=self.title[:n])
            if n >= len(self.title):
                c.itemconfig(self.sub_id, state="normal")
            # progress: route and ship
            if self.loaded:
                tf = self.t_done
                start = min(0.9, tf / 2667.0) if tf is not None else 0.9
                prog = start + (1 - start) * _ease_out(t, tf, tf + 500)
            else:
                prog = min(0.9, t / 2667.0)
            x = self.rx0 + (self.rx1 - 18 - self.rx0) * prog
            y = self.ry + self.p_off
            c.coords(self.route, self.rx0, y, max(self.rx0 + 1, x - 12), y)
            self._ship(x)
            dots = "." * (int(t // 250) % 4)
            c.itemconfig(self.status_id, text=self.status + ("" if self.loaded else dots),
                         fill=INK if self.loaded else FADED)
            if self.loaded:
                c.itemconfig(self.keys_id, text=tr("hotkeys_splash"))
            # end: the base time is the later of finish_loading and 2500 ms
            if self.loaded:
                base = max(self.t_done, 2500)
                if t >= base + 1400:
                    self.ending = True
                    hh = self.H - (self.H - 60) * _ease_out(t, base + 1400, base + 1700)
                    self._set_height(hh)
                if t >= base + 1720:
                    self.chain.stop()
                    self.win.destroy()
                    self.on_done()
                    return False
            return True

    return Overlay, Splash, Sound
