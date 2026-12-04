# -*- coding: utf-8 -*-
"""Skin "Spyglass": brass and lens. You see the island through a spyglass.

One motion idea: an iris diaphragm that opens. Shaped window (the lens on the left,
a plate on the right), eight iris blades as Tk polygons, a brass ring built from
precomputed tiles, the island image (Lanczos, softened) scaled to the lens circle,
and a glint band computed once.
"""
import math

import cv2
import numpy as np

from .sound import SoundBase, glide, echo, envelope, normalize, noise, sine, lowpass
from .frames import FrameChain

NAME = "spyglass"
TITLE = "Spyglass"
LOOPS = {}                   # no looping animation: everything is still after 1200 ms

RATE = 44100

# ----------------------------------------------------------------------------
# Colours
# ----------------------------------------------------------------------------
KEY = "#ff00fe"
NIGHT = "#0b1420"
PLATE = "#101c2a"
BRIDGE = "#0e1926"
RIM = "#05080c"
BRASS_LIGHT = "#e0bd62"
BRASS = "#c9a24a"
BRASS_DARK = "#7a5c22"
ENGRAVING = "#a8843a"           # dark brass, lightened to 4.5:1 contrast against the plate
GLASS = "#0f2a33"
IVORY = "#f3ead2"
SEA_GREEN = "#58e0c0"
AMBER_TONE = "#f0a43c"
RED_TONE = "#f2705c"
TRACK = "#26384a"             # track of the gauge arc
GRID_LINE = "#1a2c3c"
GRID_LINE5 = "#2c3e4e"
MAP_BG = "#0a1520"
BLADE = ("#7a5c22", "#715420")
BLADE_EDGE = "#3e2d0e"
DIM = "#a9b4bf"                 # quiet text
ENGRAVED = "#1c1204"            # letters cut into the brass

# Pages (menu, "Move overlay", history)
ARROWS = "\u2191\u2193\u2192\u2190"
MENU_PAGE_H = 332               # menu and "Move overlay": the rows share MENU_ROWS_H
MENU_TOP, MENU_ROWS_H = 62, 195
MENU_X0, MENU_X1 = 170, 586     # rows, right of the small lens
MENU_PLATE = 34                 # left edge of the plate; the lens juts out beyond it
MENU_LENS = (80, 158, 78, 14)   # centre, outer radius, width of the ring
HIST_PAGE_H = 636               # history page, the same for every number of islands
HIST_LENS = (178, 178, 176, 18)
HIST_PX, HIST_PY, HIST_LOW = 240, 26, 340   # upper plate: left and top edge; top edge of the lower plate
MC = 10                         # cell of the chart in the lens; every island lies within 14.2 cells of its middle
IX0, IX1 = 368, 586             # instruments right of the lens
SORT_Y0, SORT_Y1 = 138, 252
CLEAR_Y0, CLEAR_Y1 = 264, 340
LOG_X, LOG_Y, LOG_ROW, LOG_W = 20, 366, 44, 272     # log: left, top, pitch of its rows, width of a column

# ----------------------------------------------------------------------------
# Sounds
# ----------------------------------------------------------------------------


def _bandpass_sweep(x, f0, f1, q=2.5):
    """Biquad band-pass whose centre frequency sweeps exponentially from f0 to f1."""
    n = len(x)
    y = np.zeros(n)
    x1 = x2 = y1 = y2 = 0.0
    for i in range(n):
        f = f0 * (f1 / f0) ** (i / float(max(1, n - 1)))
        w = 2 * math.pi * f / RATE
        al = math.sin(w) / (2 * q)
        a0 = 1 + al
        b0, b2 = al / a0, -al / a0
        a1, a2 = -2 * math.cos(w) / a0, (1 - al) / a0
        v = x[i]
        o = b0 * v + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, o
        y[i] = o
    return y


def _click(freq, ms=3.0):
    """Very short click (Hann window)."""
    t = sine(freq, ms)
    return t * np.hanning(len(t))


def _put(track, part, ms):
    a = int(RATE * ms / 1000.0)
    n = max(len(track), a + len(part))
    y = np.zeros(n)
    y[:len(track)] += track
    y[a:a + len(part)] += part
    return y


def _k_scan():
    # Extending the tube: noise through a sweeping band-pass, two clicks at the end (150 ms total)
    r = _bandpass_sweep(_bandpass_sweep(noise(100, 31), 800.0, 2500.0, 3.0), 800.0, 2500.0, 3.0)
    r = envelope(r, 15, 30, "cos")
    r = r / (np.max(np.abs(r)) or 1.0) * 0.6
    y = _put(np.zeros(1), r, 0)
    y = _put(y, _click(2400, 3) * 0.42, 100)      # keep the peak near the start
    y = _put(y, _click(2000, 3) * 0.42, 140)
    y = _put(y, np.zeros(int(RATE * 0.004)), 143)
    return normalize(envelope(y, 5, 5, "cos"), -18.0)


def _k_sure():
    # Brass ping: 1760 Hz plus 2637 Hz x 0.5, 260 ms decay, short echo 0.15 (stays under 400 ms)
    t = sine(1760, 260) + 0.5 * sine(2637, 260)
    t = envelope(t, 6, 254, "exp")
    return normalize(envelope(echo(t, 45, 0.15, 2), 6, 30, "cos"), -16.0)


def _triangle(freq, ms):
    n = int(RATE * ms / 1000.0)
    ph = (np.arange(n) * freq / RATE) % 1.0
    return 4 * np.abs(ph - 0.5) - 1


def _k_unsure():
    # dull "tok": triangle 300 Hz 90 ms, then a quiet glide 300 -> 220 Hz over 120 ms
    a = envelope(lowpass(_triangle(300, 90), 1400), 6, 40, "exp")
    b = envelope(glide(300, 220, 120), 10, 60, "cos") * 0.35
    y = _put(a, b, 80)
    return normalize(envelope(y, 6, 10, "cos"), -16.0)


def _k_ready():
    # click, click, bright tone 1320 Hz 180 ms (tight spacing so the peak falls in the first 80 ms)
    y = _put(np.zeros(1), _click(2200, 3) * 0.7, 0)
    y = _put(y, _click(2600, 3) * 0.7, 30)
    tone = envelope(sine(1320, 180) + 0.18 * sine(2640, 180), 8, 150, "exp")
    y = _put(y, tone, 52)
    return normalize(envelope(y, 5, 8, "cos"), -16.0)


def _k_none():
    # iris closing: noise, band-pass around 1.2 kHz, 70 ms
    r = _bandpass_sweep(_bandpass_sweep(noise(70, 7), 1200.0, 1150.0, q=3.0), 1200.0, 1150.0, q=3.0)
    return normalize(envelope(r, 8, 35, "cos"), -20.0)


def _ticks(f0, f1):
    y = np.zeros(1)
    for i in range(5):
        f = f0 + (f1 - f0) * i / 4.0
        y = _put(y, _click(f, 3), 6 + i * 12)
    y = _put(y, np.zeros(int(RATE * 0.008)), 60)
    return normalize(envelope(y, 5, 6, "cos"), -20.0)


def _k_open():
    return _ticks(1500.0, 2500.0)


def _k_close():
    return _ticks(2500.0, 1500.0)


def _k_switch():
    y = _put(np.zeros(1), envelope(sine(2200, 10), 1, 7, "exp"), 5)
    y = _put(y, np.zeros(int(RATE * 0.006)), 15)
    return normalize(envelope(y, 5, 5, "cos"), -20.0)


SOUNDS = {
    "ready": _k_ready,
    "scan": _k_scan,
    "sure": _k_sure,
    "unsure": _k_unsure,
    "none": _k_none,
    "open": _k_open,
    "close": _k_close,
    "switch": _k_switch,
}

# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------


def _rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def _hex(c):
    c = np.clip(np.round(c), 0, 255).astype(int)
    return "#%02x%02x%02x" % (c[0], c[1], c[2])


def _mix(a, b, f):
    return _hex(_rgb(a) * (1 - f) + _rgb(b) * f)


def _ppm(rgb):
    h, w = rgb.shape[:2]
    return b"P6 %d %d 255\n" % (w, h) + np.ascontiguousarray(np.clip(rgb, 0, 255).astype(np.uint8)).tobytes()


def _png(rgba):
    """rgba float/uint8 (h, w, 4) in RGB order -> PNG bytes (BGRA, as cv2 expects)."""
    a = np.clip(np.round(rgba), 0, 255).astype(np.uint8)
    bgra = np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])
    return cv2.imencode(".png", bgra)[1].tobytes()


def _letterspace(text, limit=12):
    """Letter-spaced label (one space between letters); long texts are left as they are."""
    text = text.upper()
    if len(text) > limit:
        return text
    return " ".join(text)


def _polar(cx, cy, r, deg):
    a = math.radians(deg)
    return (cx + r * math.cos(a), cy - r * math.sin(a))


def _bezier(p0, c, p1, n=6):
    pts = []
    for i in range(n + 1):
        s = i / float(n)
        pts.append(((1 - s) ** 2 * p0[0] + 2 * (1 - s) * s * c[0] + s * s * p1[0],
                    (1 - s) ** 2 * p0[1] + 2 * (1 - s) * s * c[1] + s * s * p1[1]))
    return pts


def _blade(cx, cy, rg, angle, k):
    """Iris blade k as a flat point list: a wedge with curved edges, rotated by angle around its
    pivot on the ring. Points outside the glass are pulled back onto the glass edge."""
    th = k * 45 + 22.5
    span, rp, ra = 54.0, rg + 14.0, rg + 14.0
    apex = _polar(cx, cy, 6, th + span / 2 + 180)
    p = _polar(cx, cy, rp, th)
    e1 = _bezier(apex, _polar(cx, cy, 0.55 * rp, th + 20), p)
    arc = [_polar(cx, cy, ra, th + span * i / 6.0) for i in range(1, 7)]
    e2 = _bezier(arc[-1], _polar(cx, cy, 0.55 * rp, th + span + 20), apex)[1:-1]
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for x, y in e1 + arc + e2:
        dx, dy = x - p[0], y - p[1]
        x2, y2 = p[0] + dx * ca - dy * sa, p[1] + dx * sa + dy * ca
        r = math.hypot(x2 - cx, y2 - cy)
        if r > rg - 0.5:
            x2, y2 = cx + (x2 - cx) * (rg - 0.5) / r, cy + (y2 - cy) * (rg - 0.5) / r
        out.extend((round(x2, 1), round(y2, 1)))
    return out


class _Ring:
    """Brass ring (outer radius ro, width rw) as a raster in the lens's local coordinates (corner 0/0).

    Drawn as n opaque PPM tiles that together cover the ring. Glass colour inside, key colour
    outside (or dark where the plate lies on top). The outer edge is 2 px dark and hard, because
    the transparent key colour must not blend with anything. Gloss (soft highlights on the ring)
    is baked into the affected tiles."""

    def __init__(self, ro, rw, ticks, n=24, plate=None):
        self.ro, self.rw, self.rg = ro, rw, ro - rw
        rg = self.rg
        s = 2 * ro
        yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
        dx, dy = xx + 0.5 - ro, yy + 0.5 - ro
        d = np.sqrt(dx * dx + dy * dy)
        ang = np.degrees(np.arctan2(-dy, dx)) % 360.0
        self.d, self.ang = d, ang
        t = np.clip((d - rg) / rw, 0, 1)
        light = 0.78 + 0.32 * np.cos(np.radians(ang - 135.0))
        profile = np.clip(np.sin(np.pi * t), 0, 1) ** 0.7 * light
        dark, bright = _rgb(BRASS_DARK), _rgb(BRASS_LIGHT)
        f = np.clip(profile, 0, 1)[..., None]
        col = dark * (1 - f) + bright * f
        groove = (np.abs(t - 0.32) < 0.035) | (np.abs(t - 0.70) < 0.03)
        col[groove] *= 0.72
        bevel = (t > 0.0) & (t < 0.08)
        col[bevel] = col[bevel] * 0.6 + bright * 0.4
        if ticks:
            m = np.zeros((s, s), np.uint8)
            for k in range(24):
                length = 0.42 if k % 6 == 0 else 0.62
                p0 = _polar(ro, ro, rg + rw * length, k * 15)
                p1 = _polar(ro, ro, rg + rw * 0.92, k * 15)
                cv2.line(m, (int(p0[0] * 16), int(p0[1] * 16)), (int(p1[0] * 16), int(p1[1] * 16)), 255,
                         2 if k % 6 else 3, cv2.LINE_AA, 4)
            mm = (m.astype(np.float32) / 255.0)[..., None]
            col = col * (1 - mm) + _rgb("#3a2a0c") * mm
        inside = np.clip(d - rg + 0.5, 0, 1)[..., None]
        col = col * inside + _rgb(GLASS) * (1 - inside)
        col[d > ro - 2] = _rgb(RIM)
        outside = d > ro
        col[outside] = _rgb(KEY)
        if plate is not None:
            px0, py0, px1, py1 = plate
            under_plate = outside & (xx >= px0 - 1) & (yy >= py0 - 1) & (xx <= px1) & (yy <= py1)
            col[under_plate] = _rgb(RIM)
        self.col = col
        self.gloss_mask = ((d > rg + 1) & (d < ro - 3)).astype(np.float32)
        sel = (d <= ro) & (d >= rg - 1)
        sector = (ang // (360.0 / n)).astype(int)
        self.tiles = []
        for k in range(n):
            ys, xs = np.nonzero(sel & (sector == k))
            self.tiles.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1,
                                 (k + 0.5) * 360.0 / n))

    def tile(self, k, gloss=()):
        """RGB of tile k; gloss = [(angle_deg, strength, width_px)]."""
        x0, y0, x1, y1, _ = self.tiles[k]
        col = self.col[y0:y1, x0:x1]
        if not gloss:
            return col
        d, ang = self.d[y0:y1, x0:x1], self.ang[y0:y1, x0:x1]
        rm = self.rg + self.rw * 0.5
        b = np.zeros(d.shape, np.float32)
        for deg, st, spread in gloss:
            da = (ang - deg + 180.0) % 360.0 - 180.0
            arc_len = np.radians(da) * rm
            b += st * np.exp(-(arc_len ** 2) / (2 * spread ** 2) - ((d - rm) ** 2) / (2 * 3.6 ** 2))
        b = np.clip(b, 0, 1) * self.gloss_mask[y0:y1, x0:x1]
        return col + (_rgb("#fff4d6") - col) * (b * 0.88)[..., None]

    def affected(self, angle, reach=30.0):
        out = []
        for k, (_, _, _, _, mid) in enumerate(self.tiles):
            for w in angle:
                if abs((mid - w + 180.0) % 360.0 - 180.0) <= reach:
                    out.append(k)
                    break
        return out


def _plate_poly(x0, y0, x1, y1, r, lx, ly, ro):
    """The plate as one polygon with the lens circle cut out, all four corners rounded with radius r."""
    ro = ro + 0.5
    hy = math.sqrt(max(0.0, ro * ro - (x0 - lx) ** 2))
    th = math.degrees(math.atan2(hy, x0 - lx))

    def corner(cx, cy, a0):
        out = []
        for i in range(6):
            a = math.radians(a0 + 90.0 * i / 5)
            out.extend((round(cx + r * math.cos(a), 1), round(cy - r * math.sin(a), 1)))
        return out
    pts = corner(x1 - r, y0 + r, 0) + corner(x0 + r, y0 + r, 90)
    if ly - hy > y0 + r:
        pts.extend((x0, round(ly - hy, 1)))
    n = int(th * 2 // 3) + 2
    for i in range(1, n):
        a = th - 2 * th * i / float(n)
        p = _polar(lx, ly, ro, a)
        pts.extend((round(p[0], 1), round(p[1], 1)))
    pts.extend((x0, round(ly + hy, 1)))
    pts += corner(x0 + r, y1 - r, 180) + corner(x1 - r, y1 - r, 270)
    return pts


def _vignette(rgb, glass, strength=0.55):
    """Dark vignette that ends exactly in the glass colour at the rim."""
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt((xx + 0.5 - w / 2.0) ** 2 + (yy + 0.5 - h / 2.0) ** 2) / (w / 2.0)
    v = 1 - strength * np.clip((r - 0.45) / 0.55, 0, 1) ** 1.6
    out = rgb * v[..., None]
    edge = np.clip((r - 0.93) / 0.07, 0, 1)[..., None]
    return out * (1 - edge) + _rgb(glass) * edge


def _island_image(thumb, d, confident):
    """Thumbnail scaled with Lanczos to the circle size d, softened by 1 px, centre-cropped, 25 % vignette."""
    th = np.asarray(thumb, np.uint8)
    hgt = d
    wid = int(round(th.shape[1] * hgt / float(th.shape[0])))
    big = cv2.resize(th, (wid, hgt), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    x0 = (wid - d) // 2
    img = np.clip(big[:, x0:x0 + d], 0, 255)
    img = cv2.GaussianBlur(img, (0, 0), 1.0)
    if not confident:
        img = cv2.GaussianBlur(img, (0, 0), 5)
        gray = img.mean(axis=2, keepdims=True) / 255.0
        img = gray * _rgb(AMBER_TONE) * 0.62 + img * 0.12
    return _vignette(img, GLASS, 0.25)


def _round_alpha(rgb):
    """Circular alpha mask (1 px soft edge, which falls on the glass)."""
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xx + 0.5 - w / 2.0) ** 2 + (yy + 0.5 - h / 2.0) ** 2)
    a = np.clip(w / 2.0 - 0.5 - d, 0, 1) * 255.0
    return np.dstack([rgb, a])


BAND_TILT = 28.0


def _band(h):
    """Glint band as one alpha image (a slanted soft band that fades out at top and bottom).
    Computed once and then moved across the glass with coords."""
    skew = h * math.tan(math.radians(BAND_TILT))
    w = int(skew + 150)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    mid = 50 + (h - yy) * math.tan(math.radians(BAND_TILT))
    u = (xx - mid) * math.cos(math.radians(BAND_TILT))
    band = np.exp(-(u ** 2) / (2 * 16.0 ** 2)) * 0.42 + np.exp(-((u - 34) ** 2) / (2 * 6.0 ** 2)) * 0.18
    edge = np.clip(np.minimum(yy, h - 1 - yy) / 24.0, 0, 1)
    a = np.clip(band * edge, 0, 1) * 255.0
    col = np.zeros((h, w, 3), np.float32) + _rgb("#fff8e6")
    return np.dstack([col, a]), w


# Character widths (per character 32..126, in hundredths of an em): r = Segoe UI,
# b = Segoe UI Semibold and Bahnschrift bold, g = Georgia bold. Used to shorten texts and keep a
# safety margin without measuring fonts at runtime.
_WIDTHS = {
    "r": bytes.fromhex("1c1c2338385943132121273a1c211c1c383838383838383838381c1c3a3a3a386643434848433d4e481c3243385348"
                       "4e434e48433d48435e43433d1c1c1c2f382138383238381c383816163216533838383821321c383248323232211a213a"),
    "b": bytes.fromhex("1c212f38385948182121273a1c211c1c3838383838383838383821213a3a3a3d6248484848433d4e481c38483d5348"
                       "4e434e48433d48435e43433d211c213a3821383d383d38213d3d1c1c381c593d3d3d3d2738213d384e383832271c273a"),
    "g": bytes.fromhex("1d1e2139395355182727323d1c211c1c393939393939393939391c1c3d3d3d324b4c4e4e534c4853572c4152486253"
                       "534c53524348534c62484843273d273d32213d41384339273d442523432360443d434134322b443d593d3d36273d273d"),
}
ELL = "…"


def _text_width(text, pt, face="r"):
    """Estimated width in pixels (96 dpi). Other characters: upper case 0.72 em, else 0.58 em (Georgia 0.78/0.62)."""
    tab = _WIDTHS[face]
    upper_em, lower_em = (0.78, 0.62) if face == "g" else (0.72, 0.58)
    em = 0.0
    for ch in text:
        o = ord(ch)
        if 32 <= o < 127:
            em += tab[o - 32] / 100.0
        elif ch == ELL:
            em += 1.0
        else:
            em += upper_em if ch.isupper() else lower_em
    return em * pt * 96 / 72.0


def _fit(text, pt, face, max_px):
    """Shortens text to max_px: whole words with an ellipsis, otherwise single characters."""
    if _text_width(text, pt, face) <= max_px:
        return text
    words = text.split()
    for k in range(len(words) - 1, 0, -1):
        t = " ".join(words[:k]).rstrip(" -:,/") + ELL
        if _text_width(t, pt, face) <= max_px:
            return t
    for k in range(len(text) - 1, 0, -1):
        t = text[:k].rstrip() + ELL
        if _text_width(t, pt, face) <= max_px:
            return t
    return ELL


def _needs(text, pt, face="r"):
    """Width to reserve for a text: the estimate plus the usual safety margin."""
    return _text_width(text, pt, face) / 0.88


def _size_for(text, room, sizes, face="b"):
    """Largest of the sizes at which text fits into room, otherwise the last one."""
    return next((pt for pt in sizes if _needs(text, pt, face) <= room), sizes[-1])


def _shorten(text, pt, face, room):
    return _fit(text, pt, face, room * 0.88)


def _fit_lines(text, room, sizes, face, count):
    """Largest size at which text fits into that many lines of whole words: (size, lines)."""
    for pt in sizes:
        out = []
        for word in text.split():
            if out and _needs(out[-1] + " " + word, pt, face) <= room:
                out[-1] += " " + word
            else:
                out.append(word)
        if len(out) <= count and all(_needs(t, pt, face) <= room for t in out):
            return pt, out
    return sizes[-1], [_shorten(text, sizes[-1], face, room)]


def _lens_rim(ro, rw, ticks):
    """Brass ring as one image with a hard outer edge and nothing inside, to lie on top of a plate."""
    ring = _Ring(ro, rw, ticks)
    col = ring.col.copy()
    for k, (x0, y0, x1, y1, _) in enumerate(ring.tiles):
        col[y0:y1, x0:x1] = ring.tile(k, ((135.0, 0.9, 6.0),))
    return _png(np.dstack([col, ((ring.d <= ro) & (ring.d >= ring.rg - 1)) * 255.0]))


def _crosses(p, q, box):
    """Does the segment p-q touch the box (x0, y0, x1, y1)?"""
    t0, t1 = 0.0, 1.0
    for a, d, lo, hi in ((p[0], q[0] - p[0], box[0], box[2]), (p[1], q[1] - p[1], box[1], box[3])):
        if abs(d) < 1e-9:
            if a < lo or a > hi:
                return False
            continue
        u, v = (lo - a) / d, (hi - a) / d
        t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
    return t0 <= t1


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _place_numbers(points, sizes, radii, lens):
    """Centres for the numbers of the points: near their own point, inside the lens (x, y, radius), never on
    another number or on a point, and off the route where that is possible. The most crowded choose first."""
    lx, ly, lr = lens
    dots = [(x - r - 1, y - r - 1, x + r + 1, y + r + 1) for (x, y), r in zip(points, radii)]
    segs = list(zip(points, points[1:]))

    def crowd(p):
        return sum(1 for q in points if math.hypot(q[0] - p[0], q[1] - p[1]) < 34)
    placed, boxes = {}, []
    for i in sorted(range(len(points)), key=lambda i: (-crowd(points[i]), i)):
        (px, py), (w, h) = points[i], sizes[i]
        best = None
        for d in range(0, 130, 5):
            if best is not None and best[0] <= d * 0.5:
                break                                   # farther out can only cost more
            for k in range(16):
                a = k * math.pi / 8
                x = px + math.cos(a) * (radii[i] + w / 2.0 + 2 + d)
                y = py + math.sin(a) * (radii[i] + h / 2.0 + 2 + d)
                box = (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)
                if math.hypot(abs(x - lx) + w / 2.0, abs(y - ly) + h / 2.0) > lr:
                    continue
                if any(_overlap(box, b) for b in dots) or any(_overlap(box, b) for b in boxes):
                    continue
                cost = d * 0.5 + 5.0 * sum(1 for p, q in segs if _crosses(p, q, box))
                cost += 9.0 * sum(1 for b in boxes if _crosses((px, py), (x, y), b))
                cost += 9.0 * sum(1 for j, b in enumerate(dots) if j != i and _crosses((px, py), (x, y), b))
                # a placed number must not hide the link of an earlier one
                cost += 9.0 * sum(1 for j, q in placed.items() if _crosses(points[j], q, box))
                if best is None or cost < best[0]:
                    best = (cost, x, y, box)
        if best is None:                                # far too crowded: towards the middle of the lens
            f = min(1.0, (lr - w) / max(1.0, math.hypot(px - lx, py - ly)))
            best = (0, lx + (px - lx) * f, ly + (py - ly) * f, (px, py, px, py))
        placed[i] = (best[1], best[2])
        boxes.append(best[3])
    return [placed[i] for i in range(len(points))]


def _starry_sea(d):
    """Starry sea (computed): dark blue, 60 bright stars, a horizon line."""
    rng = np.random.default_rng(1320)
    yy, xx = np.mgrid[0:d, 0:d].astype(np.float32)
    hz = int(d * 0.62)
    sky = np.clip(yy / hz, 0, 1)[..., None]
    img = _rgb("#07122a") * (1 - sky) + _rgb("#183a5c") * sky
    sea = yy > hz
    depth = np.clip((yy - hz) / (d - hz), 0, 1)[..., None]
    ocean = _rgb("#0d2236") * (1 - depth) + _rgb("#040b16") * depth
    img = np.where(sea[..., None], ocean, img)
    stars = np.zeros((d, d), np.float32)
    for _ in range(60):
        x, y = rng.uniform(0.08, 0.92) * d, rng.uniform(0.06, 0.58) * d
        b = rng.uniform(0.35, 1.0)
        r = 0.7 + 1.1 * b
        stars += b * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * r * r))
    img = img + (255 - img) * np.clip(stars, 0, 1)[..., None]
    sparkle = np.zeros((d, d), np.float32)
    for _ in range(14):
        x, y = rng.uniform(0.15, 0.85) * d, hz + rng.uniform(4, (d - hz) * 0.8)
        sparkle += 0.25 * np.exp(-((xx - x) ** 2) / (2 * 9.0 ** 2) - ((yy - y) ** 2) / (2 * 0.8 ** 2))
    img = img + (_rgb("#9cc4e0") - img) * np.clip(sparkle, 0, 1)[..., None]
    img[hz:hz + 1] = _rgb("#6f93b0")
    return _vignette(img, GLASS, 0.45)


def _cell(grid):
    try:
        col = ord(grid.split("-")[0].strip().upper()) - 65
        row = int(grid.split("-")[1]) - 1
    except Exception:
        return None
    if 0 <= col < 26 and 0 <= row < 26:
        return col, row
    return None


def _ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


def _round_rect(x0, y0, x1, y1, r, n=5):
    pts = []
    for (cx, cy, a0) in ((x1 - r, y0 + r, 0), (x0 + r, y0 + r, 90), (x0 + r, y1 - r, 180), (x1 - r, y1 - r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90.0 * i / n)
            pts.extend((round(cx + r * math.cos(a)), round(cy - r * math.sin(a))))
    return pts


# ----------------------------------------------------------------------------
# Skin
# ----------------------------------------------------------------------------


class _WindowShim:
    """Wrapper so that sma.Overlay._no_focus (which reads self.root) also handles the splash window."""

    def __init__(self, root):
        self.root = root


def setup(sma):
    tr = sma.tr
    color_of = {sma.AMBER: AMBER_TONE, sma.CYAN: SEA_GREEN, sma.RED: RED_TONE}

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    class Overlay(sma.Overlay):
        sound = None
        W = 600
        H = 364                                # window height
        LX, LY, RO, RW = 150, 170, 150, 18     # lens
        RG = 132                               # glass radius
        GLOSS_BASE = ((135.0, 0.9, 6.0),)     # highlight top left (angle, strength, width px)
        DI = 260                               # island image (circle, alpha), rest in glass colour
        PX0, PY0 = 225, 30                     # plate (one shape down to the bottom, radius 14)
        TX = 306                               # plate content starts here (6 px clear of the ring)
        RIGHT_EDGE = 592                           # right text limit (6 px inside the plate edge)
        DR = 437                               # right edge of the data column
        KX, KY, KZ = 444, 176, 5               # world map 130 x 130, labels around it
        FOOTER_X = 240                           # footer below the lens, inside the plate
        STEPS = 8                             # iris: eight precomputed positions
        T_IRIS = 350.0

        def __init__(self, tk, mon):
            self.tk = tk
            self.h = self.H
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
            r.configure(bg=KEY)
            r.attributes("-transparentcolor", KEY)
            self.place(mon, "r")
            self.cv = tk.Canvas(r, width=self.W, height=self.H, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(self.root)
            self.ring_grid = None            # ring raster, computed on first show
            self.img = None
            self.band = None             # glint band, computed once
            self.band_w = 0
            self.lens_images = {}        # images of the page lenses, computed on first use
            self.route_key = None
            self.iris = {}             # opening angle -> eight positions (point lists per blade)
            r.withdraw()
            r.update_idletasks()
            self._no_focus()

        # --- Window --------------------------------------------------------
        def place(self, mon, side="r"):
            self.spot = (mon, side)
            m = 24
            x = mon["left"] + (mon["width"] - self.W - m if side == "r" else m)
            self.root.geometry("%dx%d+%d+%d" % (self.W, self.h, x, mon["top"] + m))

        def _set_height(self, h):
            if h != self.h:
                self.h = h
                self.cv.config(height=h)
                self.place(*self.spot)

        def _play(self, name):
            if self.sound:
                self.sound.play(name)

        def _show(self, seconds=sma.OVERLAY_SECONDS):
            if self.hide_job:
                self.root.after_cancel(self.hide_job)
                self.hide_job = None
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self._no_focus()
            self.visible = True
            if seconds is not None:
                self.hide_job = self.root.after(max(0, int(seconds * 1000)), self.hide)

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
            self.view = None
            self.root.withdraw()
            if was_visible:
                self._play("close")

        # --- Base layout ----------------------------------------------------
        def _images(self):
            if self.ring_grid is None:
                self.ring_grid = _Ring(self.RO, self.RW, True, 24,
                                   plate=(self.PX0 - self.LX + self.RO, self.PY0 - self.LY + self.RO, self.W, 10000))
                self.ring_base = [self.tk.PhotoImage(data=_ppm(self.ring_grid.tile(k, self.GLOSS_BASE)), format="PPM")
                                   for k in range(len(self.ring_grid.tiles))]

        def _build(self, h):
            """Glass, brass ring (tiles) and one plate with a subtle gradient."""
            self._images()
            self._set_height(h)
            c = self.cv
            c.delete("all")
            self.blades = []
            self.map_box = None
            W = self.W
            g = self.RG
            c.create_oval(self.LX - g - 2, self.LY - g - 2, self.LX + g + 2, self.LY + g + 2, fill=GLASS, outline="")
            self.ring_items = []
            ox, oy = self.LX - self.RO, self.LY - self.RO
            for k, (x0, y0, _, _, _) in enumerate(self.ring_grid.tiles):
                self.ring_items.append(c.create_image(ox + x0, oy + y0, anchor="nw", image=self.ring_base[k]))
            self.ring_images = list(self.ring_base)
            self.gloss_now = self.GLOSS_BASE
            c.create_polygon(_plate_poly(self.PX0, self.PY0, W - 1, h - 3, 14, self.LX, self.LY, self.RO),
                             fill=PLATE, outline=RIM, width=2)
            shades = ("#13202f", "#121f2d", "#111d2b", "#101c2a", "#0f1b28", "#0e1a27", "#0e1926")
            ya0, ya1 = self.PY0 + 14, h - 17
            hb = (ya1 - ya0) / float(len(shades))
            for i, f in enumerate(shades):
                ya, yb = round(ya0 + i * hb), round(ya0 + (i + 1) * hb)
                pts = []
                for k in range(9):                      # left edge follows the lens circle
                    y = ya + (yb - ya) * k / 8.0
                    d = self.RO * self.RO - (y - self.LY) ** 2
                    xl = max(self.PX0 + 4, self.LX + math.sqrt(d) + 3) if d > 0 else self.PX0 + 4
                    pts.extend((round(xl, 1), round(y, 1)))
                pts.extend((W - 4, yb, W - 4, ya))
                c.create_polygon(pts, fill=f, outline="")

        def _glass_rim(self):
            """Hard dark glass edge on top of the blades."""
            g = self.RG
            self.cv.create_oval(self.LX - g, self.LY - g, self.LX + g, self.LY + g, outline="#2a1e08", width=2)

        def _masks(self):
            """Four shapes in the key colour: the lens square minus the circle. They sit below the ring
            and hide the glint band outside the glass."""
            r = self.RO - 1
            x0, y0 = self.LX - self.RO - 2, self.LY - self.RO - 2
            x1, y1 = self.LX + self.RO + 2, self.LY + self.RO + 2
            out = []
            for (ex, ey, a0) in ((x1, y0, 0), (x0, y0, 90), (x0, y1, 180), (x1, y1, 270)):
                pts = [ex, ey]
                for i in range(25):
                    p = _polar(self.LX, self.LY, r, a0 + 90.0 * i / 24)
                    pts.extend((round(p[0], 1), round(p[1], 1)))
                out.append(self.cv.create_polygon(pts, fill=KEY, outline=""))
            for m in out:
                self.cv.tag_lower(m, self.ring_items[0])
            return out

        def _set_gloss(self, gloss):
            """Set the gloss on the ring: recompute only the affected tiles (used in the scanning view)."""
            old = [w for w, _, _ in self.gloss_now]
            new = [w for w, _, _ in gloss]
            base = gloss == self.GLOSS_BASE
            for k in self.ring_grid.affected(old + new):
                if base:
                    im = self.ring_base[k]
                else:
                    im = self.tk.PhotoImage(data=_ppm(self.ring_grid.tile(k, gloss)), format="PPM")
                self.ring_images[k] = im
                self.cv.itemconfig(self.ring_items[k], image=im)
            self.gloss_now = gloss

        def _positions(self, open_deg, lens=None):
            """Iris positions from 0 to open_deg on an ease-out curve, computed once per opening angle and lens."""
            lx, ly, rg = lens or (self.LX, self.LY, self.RG)
            key = (open_deg, lx, ly, rg)
            if key not in self.iris:
                st = []
                for k in range(self.STEPS + 1):
                    p = k / float(self.STEPS)
                    w = open_deg * (1 - (1 - p) ** 2)
                    st.append([_blade(lx, ly, rg, w, j) for j in range(8)])
                self.iris[key] = st
            return self.iris[key]

        def _set_blades(self, points):
            c = self.cv
            if not self.blades:
                for k in range(8):
                    self.blades.append(c.create_polygon(points[k], fill=BLADE[k % 2], outline=BLADE_EDGE,
                                                          width=1))
            else:
                for k, it in enumerate(self.blades):
                    c.coords(it, *points[k])

        def _iris_runner(self, st, duration):
            """Frame callback: moves the blades through the positions st, only when a new position is due."""
            last = [0]

            def step(t):
                k = min(self.STEPS, int(t * self.STEPS / duration))
                if k != last[0]:
                    last[0] = k
                    self._set_blades(st[k])
                return k < self.STEPS
            return step

        def _footer(self, text, h, ms=None):
            c = self.cv
            y = h - 18
            free = self.RIGHT_EDGE - self.FOOTER_X
            if ms is not None:
                t = "%d ms" % ms
                c.create_text(self.RIGHT_EDGE - 2, y, anchor="e", text=t, fill=BRASS, font=("Segoe UI", 9))
                free -= _text_width(t, 9) + 14
            c.create_text(self.FOOTER_X, y, anchor="w", text=_fit(text, 8, "r", free * 0.88), fill="#a9b4bf",
                          font=("Segoe UI", 8))

        def _status(self, text, accent, filled, dy=0):
            """Status line at the top: dot (filled or hollow) and text. Long texts wrap; returns the extra height."""
            c = self.cv
            X = self.TX
            if filled:
                c.create_oval(X, self.PY0 + 12, X + 9, self.PY0 + 21, fill=accent, outline=accent)
            else:
                c.create_oval(X, self.PY0 + 12, X + 9, self.PY0 + 21, outline=accent, width=2)
            free = (self.RIGHT_EDGE - X - 16) * 0.88
            two_lines = _text_width(text, 8, "b") > free
            c.create_text(X + 16, self.PY0 + 10, anchor="nw", text=text, fill=accent, font=("Segoe UI Semibold", 8),
                          width=int(free) if two_lines else 0)
            return 13 if two_lines else 0

        # --- Views ---------------------------------------------------------
        def show_scanning(self):
            self.chain.stop()
            self.view = "scanning"
            self._build(self.H)
            c = self.cv
            self._set_blades(self._positions(55.0)[0])
            self._glass_rim()
            mx = (self.TX + self.RIGHT_EDGE) // 2
            c.create_text(mx, self.LY - 6, text=" ".join("SCANNING"), fill=SEA_GREEN,
                          font=("Segoe UI Semibold", 14))
            c.create_line(mx - 60, self.LY + 18, mx + 60, self.LY + 18, fill="#24413f")
            self._footer(tr("footer"), self.H)

            def frame(t):
                p = min(1.0, t / 900.0)
                if t >= 900:
                    self._set_gloss(self.GLOSS_BASE)
                    return False
                lead = 135.0 - 360.0 * (1 - (1 - p) ** 1.6)
                self._set_gloss(((lead, 1.0, 9.0), (lead + 9.0, 0.6, 10.0), (lead + 20.0, 0.3, 12.0)))
                return True
            self.chain.start(16, frame)
            self._show(None)
            self._play("scan")

        def _two_lenses(self, x, y):
            """Icon for switching screens: two small lenses, the active one (right) open."""
            c = self.cv
            for i in range(2):
                cx, cy, r = x + 22 + i * 58, y + 22, 20
                c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=BRASS_DARK, outline=RIM, width=1)
                c.create_oval(cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3, fill=BRASS, outline="")
                c.create_oval(cx - r + 5, cy - r + 5, cx + r - 5, cy + r - 5, fill=GLASS, outline="#2a1e08", width=1)
                if i == 1:
                    c.create_oval(cx - 9, cy - 9, cx + 9, cy + 9, outline=SEA_GREEN, width=2)
                    c.create_oval(cx - 8, cy - 10, cx - 3, cy - 5, fill="#9fe9d6", outline="")
                else:
                    for k in range(6):
                        a = math.radians(k * 60 + 15)
                        c.create_line(cx, cy, round(cx + 14 * math.cos(a), 1), round(cy - 14 * math.sin(a), 1),
                                      fill=BLADE_EDGE, width=2)
            c.create_oval(x + 22 + 58 - 24, y - 2, x + 22 + 58 + 24, y + 46, outline=SEA_GREEN, width=1)

        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            self.chain.stop()
            already_shown = self.visible and self.view in ("scanning", "message")
            self.view = "message"
            accent = color_of.get(color, color)
            self._build(self.H)
            c = self.cv
            closing = kind == "none" and not already_shown      # the iris closes only if it was open
            st = self._positions(30.0)
            self._set_blades(st[self.STEPS] if closing else st[0])
            question_item = None
            if kind == "none":                         # icon: closed iris with a question mark
                question_item = c.create_text(self.LX, self.LY + 2, text="?", fill=IVORY, font=("Georgia", 60, "bold"))
            self._glass_rim()
            X = self.TX
            c.create_oval(X, self.PY0 + 12, X + 9, self.PY0 + 21, outline=accent, width=2)
            c.create_text(X, self.PY0 + 40, anchor="nw", text=head, fill=accent,
                          font=("Georgia", 17, "bold"), width=self.RIGHT_EDGE - X)
            c.create_text(X, self.PY0 + 108, anchor="nw", text=sub, fill=IVORY,
                          font=("Segoe UI", 10), width=self.RIGHT_EDGE - X)
            if kind == "switch":
                self._two_lenses(X, self.PY0 + 196)
            self._footer(tr("footer"), self.H, ms)
            self._show(seconds)
            if closing:
                st_rev = list(reversed(st))

                def frame(t):
                    k = min(self.STEPS, int(t * self.STEPS / 200.0))
                    self._set_blades(st_rev[k])
                    if question_item:
                        c.tag_raise(question_item)
                    return k < self.STEPS
                self.chain.start(16, frame)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name:
                self._play(sound_name)

        def _labels(self, entries):
            """Consistent labels: all letter-spaced if every one fits that way, otherwise none are
            (shortened with an ellipsis). entries = [(text, max_px)]; returns the finished texts."""
            spaced = [" ".join(t.upper()) for t, _ in entries]
            if all(_text_width(g, 8) <= m for g, (_, m) in zip(spaced, entries)):
                return spaced
            return [_fit(t.upper(), 8, "r", m) for t, m in entries]

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None, note=None):
            single_screen = not (self.visible and self.view == "scanning")
            self.chain.stop()
            self.view = "result"
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            h = self.H
            accent = SEA_GREEN if sure else AMBER_TONE
            self._build(h)
            c = self.cv
            X = self.TX
            # Glass: island image (below the ring so the glint band can sit in between)
            base = _island_image(thumb, self.DI, sure)
            self.img = self.tk.PhotoImage(data=_png(_round_alpha(base)), format="PNG")
            island = c.create_image(self.LX - self.DI // 2, self.LY - self.DI // 2, anchor="nw", image=self.img)
            c.tag_lower(island, self.ring_items[0])
            masks = self._masks()
            qmark = None
            if not sure:
                qmark = c.create_text(self.LX, self.LY + 2, text="?", fill=IVORY,
                                             font=("Georgia", 60, "bold"))
            open_deg = 55.0 if sure else 30.0
            self._set_blades(self._positions(open_deg)[0])
            if qmark:
                c.tag_raise(qmark)
            self._glass_rim()
            # Header
            dy = self._status(tr("sure") if sure else tr("unsure"), accent, sure)
            coord = grid if sure else grid + " ?"
            kb = _text_width(coord, 44, "b")
            rx = int(min(max(X + kb + 18, 440), 500))
            r_free = (self.RIGHT_EDGE - rx) * 0.88
            # Data column and labels (single line, consistently letter-spaced or not)
            sp = self.DR - X
            f_label = tr("features", n="").strip()
            if _text_width(f_label.upper(), 8) > sp * 0.88:
                f_label = tr("n_features", n="").strip() or f_label      # short form from the same translation
            value_w = _text_width(str(frames), 10, "b")
            l_feat, l_second, l_frames, l_region = self._labels(
                [(f_label, sp * 0.88), (tr("second"), sp * 0.88), (tr("frames"), (sp - value_w - 8) * 0.88),
                 (tr("region"), r_free)])
            c.create_text(rx, self.PY0 + 74 + dy, anchor="w", text=l_region, fill=BRASS, font=("Segoe UI", 8))
            c.create_text(rx, self.PY0 + 84 + dy, anchor="nw", text=region, fill=IVORY,
                          font=("Segoe UI Semibold", 10), width=int(r_free))
            # Features: 34 px gauge arc, number next to it (shown from the start), label below
            gr_ = 17
            gx, gy = X + gr_ + 2, self.KY + 6
            c.create_arc(gx - gr_, gy - gr_, gx + gr_, gy + gr_, start=210, extent=-240, style="arc",
                         outline=TRACK, width=4)
            arc = c.create_arc(gx - gr_, gy - gr_, gx + gr_, gy + gr_, start=210, extent=-1, style="arc",
                                 outline=accent, width=4)
            needle = c.create_line(gx, gy, gx, gy - gr_ + 5, fill=IVORY, width=2)
            c.create_oval(gx - 3, gy - 3, gx + 3, gy + 3, fill=BRASS_LIGHT, outline=RIM)
            c.create_text(gx + gr_ + 9, gy, anchor="w", text=str(inl), fill=IVORY, font=("Segoe UI Semibold", 12))
            c.create_text(X, gy + 30, anchor="w", text=l_feat, fill=BRASS, font=("Segoe UI", 8))
            y2 = gy + 54
            c.create_text(X, y2, anchor="w", text=l_second, fill=BRASS, font=("Segoe UI", 8))
            zn, z_free = second[1], sp * 0.88
            words = zn.split()
            two_lines = _text_width(zn, 10, "b") > z_free and len(words) > 1 and\
                max(_text_width(w, 10, "b") for w in words) <= z_free               # wrap instead of shortening
            if two_lines:
                c.create_text(X, y2 + 9, anchor="nw", text=zn, fill=IVORY, font=("Segoe UI Semibold", 10),
                              width=int(z_free))
                ny = y2 + 50
            else:
                c.create_text(X, y2 + 17, anchor="w", text=_fit(zn, 10, "b", z_free), fill=IVORY,
                              font=("Segoe UI Semibold", 10))
                ny = y2 + 34
            c.create_text(X, ny, anchor="w", text=_fit(tr("n_features", n=second[0]), 9, "r", z_free),
                          fill="#a9b4bf", font=("Segoe UI", 9))
            y3 = y2 + 70
            c.create_text(X, y3, anchor="w", text=l_frames, fill=BRASS, font=("Segoe UI", 8))
            c.create_text(self.DR, y3, anchor="e", text=str(frames), fill=IVORY, font=("Segoe UI Semibold", 10))
            # World map
            ring = self._world_map(grid, accent, sure)
            self._footer(tr("footer"), h, ms)
            if note:
                self._note_plaque(note)
            # Name and coordinate last (drawn on top)
            gr = 20 if len(name) < 20 else 14
            label = name if sure else name + " ?"
            if _text_width(label, gr, "g") > (self.RIGHT_EDGE - X) * 0.88:
                label = name
            c.create_text(X, self.PY0 + 42 + dy, anchor="w", text=_fit(label, gr, "g", (self.RIGHT_EDGE - X) * 0.88),
                          fill=IVORY, font=("Georgia", gr, "bold"))
            c.create_text(X, self.PY0 + 92 + dy, anchor="w", text=coord, fill=accent, font=("Bahnschrift", 44, "bold"))
            self._show(seconds)
            self._play("sure" if sure else "unsure")

            # Timeline; on the game screen it is compressed so decoration lasts at most 400 ms
            f = 0.48 if single_screen else 1.0
            iris = self._iris_runner(self._positions(open_deg), self.T_IRIS * f)
            value = min(1.0, inl / 150.0)
            cell = _cell(grid)
            b0, b1 = 200 * f, 500 * f
            m0, m1, m2 = 300 * f, 550 * f, 700 * f
            g0, g1 = 350 * f, 800 * f
            end = max(g1, b1, m2) + 20
            band = {"item": None}
            xa, xb = self.LX - self.RG - 70, self.LX + self.RG + 40

            def frame(t):
                iris(t)
                if t > 0 and band["item"] is None and t < b1:
                    if self.band is None:
                        rgba, self.band_w = _band(2 * self.RG)
                        self.band = self.tk.PhotoImage(data=_png(rgba), format="PNG")
                    band["item"] = c.create_image(-9999, self.LY - self.RG, anchor="nw", image=self.band,
                                                  state="hidden")
                    c.tag_lower(band["item"], masks[0])
                if band["item"] is not None:
                    if b0 <= t <= b1:
                        p = (t - b0) / (b1 - b0)
                        mid = xa + (xb - xa) * p
                        c.coords(band["item"], round(mid - 50 - self.RG * math.tan(math.radians(BAND_TILT))),
                                 self.LY - self.RG)
                        c.itemconfig(band["item"], state="normal")
                    elif t > b1:
                        c.delete(band["item"])
                        band["item"] = False
                if cell and m0 <= t <= m2 + 20:
                    if t < m1:
                        p = (t - m0) / (m1 - m0)
                        d = -12 * (1 - p * p)
                    else:
                        p = min(1.0, (t - m1) / (m2 - m1))
                        d = -2 * math.sin(math.pi * p)
                    c.itemconfig(ring, state="normal")
                    self._lift_ring(ring, d)
                if g0 <= t <= g1 + 20:
                    p = min(1.0, (t - g0) / (g1 - g0))
                    v = value * (1 - math.exp(-5.0 * p) * math.cos(2.2 * math.pi * p)) if p < 1 else value
                    v = max(0.0, min(1.06, v))
                    ext = -240.0 * v
                    c.itemconfig(arc, extent=min(-1.0, round(ext, 1)))
                    a = math.radians(210 + ext)
                    c.coords(needle, gx, gy, round(gx + (gr_ - 5) * math.cos(a), 1),
                             round(gy - (gr_ - 5) * math.sin(a), 1))
                return t < end
            self.chain.start(16, frame)

        def _world_map(self, grid, accent, sure):
            """World map: axes A F K P U Z / 1 6 11 16 21 26, row and column as bands, marker from the first
            frame, small coordinate next to it, the cell's axis values highlighted at top and right."""
            c = self.cv
            x0, y0, z = self.KX, self.KY, self.KZ
            G = 26 * z
            self.map_box = (x0, y0, x0 + G, y0 + G)
            c.create_rectangle(x0, y0, x0 + G, y0 + G, fill=MAP_BG, outline=GRID_LINE5)
            cell = _cell(grid)
            band_fill = "#14332f" if sure else "#352a14"
            if cell:
                col, row = cell
                cx, cy = x0 + col * z, y0 + row * z
                c.create_rectangle(cx, y0 + 1, cx + z, y0 + G, fill=band_fill, outline="")
                c.create_rectangle(x0 + 1, cy, x0 + G, cy + z, fill=band_fill, outline="")
            for k in range(5, 26, 5):
                c.create_line(x0 + k * z, y0 + 1, x0 + k * z, y0 + G, fill=GRID_LINE5)
                c.create_line(x0 + 1, y0 + k * z, x0 + G, y0 + k * z, fill=GRID_LINE5)
            for k in range(0, 26, 5):
                c.create_text(x0 + k * z + z / 2.0, y0 + G + 4, anchor="n", text=chr(65 + k), fill="#a9b4bf",
                              font=("Segoe UI", 8))
                c.create_text(x0 + G + 6, y0 + k * z + z / 2.0, anchor="w", text=str(k + 1), fill="#a9b4bf",
                              font=("Segoe UI", 8))
            ring = None
            if cell:
                col, row = cell
                cx, cy = x0 + col * z, y0 + row * z
                c.create_text(cx + z / 2.0, y0 - 3, anchor="s", text=chr(65 + col), fill=accent,
                              font=("Segoe UI Semibold", 9))
                # row number at the end of the row band, on the side away from the marker
                zt = str(row + 1)
                zw = _text_width(zt, 9, "b")
                zx = x0 + 8 if col >= 13 else x0 + G - 8 - zw
                c.create_rectangle(max(x0 + 1, zx - 6), cy + z / 2.0 - 9, min(x0 + G - 1, zx + zw + 6),
                                   cy + z / 2.0 + 9, fill=MAP_BG, outline="")
                c.create_text(zx, cy + z / 2.0, anchor="w", text=zt, fill=accent, font=("Segoe UI Semibold", 9))
                # coordinate next to the marker, inside the map (on the left if there is no room on the right)
                t = grid if sure else grid + " ?"
                tw = _text_width(t, 9, "b")
                lx = cx + z + 12
                fits_right = lx + tw <= x0 + G - 6
                if not fits_right:
                    lx = cx - 12 - tw
                ty = cy + z / 2.0 - 15
                if ty - 12 < y0 + 2:
                    ty = cy + z / 2.0 + 15
                lx = max(x0 + 8, lx)
                c.create_rectangle(lx - 7, ty - 12, lx + tw + 7, ty + 12, fill=MAP_BG, outline="")
                c.create_text(lx, ty, anchor="w", text=t, fill=accent, font=("Segoe UI Semibold", 9))
                if sure:
                    c.create_rectangle(cx, cy, cx + z, cy + z, fill=accent, outline=IVORY)
                else:
                    c.create_rectangle(cx - 1, cy - 1, cx + z + 1, cy + z + 1, fill=MAP_BG, outline=accent, width=2)
                self.mpos = (cx, cy)
                ring = c.create_oval(cx - 4, cy - 4, cx + z + 4, cy + z + 4, outline=accent, width=2, state="hidden")
            return ring

        def _lift_ring(self, ring, dy):
            cx, cy = self.mpos
            z = self.KZ
            dy = round(dy)
            self.cv.coords(ring, cx - 4, cy - 4 + dy, cx + z + 4, cy + z + 4 + dy)

        def _note_plaque(self, note):
            """History full: an amber plaque below the lens, outside the plate."""
            c = self.cv
            x0, y0, x1, y1 = 4, 325, 221, self.H - 3
            c.create_polygon(_round_rect(x0, y0, x1, y1, 7), fill=AMBER_TONE, outline=RIM, width=2)
            for x in (x0 + 8, x1 - 8):
                c.create_oval(x - 3, (y0 + y1) / 2.0 - 3, x + 3, (y0 + y1) / 2.0 + 3, fill=BRASS_DARK, outline=RIM)
            room = x1 - x0 - 30
            pt, lines = _fit_lines(note, room, (9, 8), "b", 2)
            cut = note.find("·") + 1
            halves = [note[:cut].strip(), note[cut:].strip()]
            if len(lines) > 1 and cut and all(_needs(t, pt, "b") <= room for t in halves):
                lines = halves                          # rather break at the dot
            for k, line in enumerate(lines):
                c.create_text((x0 + x1) / 2.0, (y0 + y1) / 2.0 + (k - (len(lines) - 1) / 2.0) * 15, text=line,
                              fill=NIGHT, font=("Segoe UI Semibold", pt))

        # --- Pages: the voyage in the lens above, the log below ------------
        def _page(self, h, outline, left):
            """Body of a page: one plate with the usual gradient.
            outline = polygon of the plate, left(y) = its left edge."""
            self._set_height(h)
            c = self.cv
            c.delete("all")
            self.blades = []
            self.map_box = None
            W = self.W
            c.create_polygon(outline, fill=PLATE, outline=RIM, width=2)
            shades = ("#13202f", "#121f2d", "#111d2b", "#101c2a", "#0f1b28", "#0e1a27", "#0e1926")
            y0, y1 = min(outline[1::2]) + 14, h - 17
            hb = (y1 - y0) / float(len(shades))
            for i, f in enumerate(shades):
                ya, yb = round(y0 + i * hb), round(y0 + (i + 1) * hb)
                for a, b in ((ya, min(yb, HIST_LOW + 14)), (max(ya, HIST_LOW + 14), yb)):
                    if a < b:
                        xl = left(a) + 4
                        c.create_polygon(xl, a, W - 4, a, W - 4, b, xl, b, fill=f, outline="")

        def _lens(self, lens, name, make):
            """Glass of a page lens; returns its (x, y, glass radius). make(d) gives the picture behind it."""
            x, y, ro, rw = lens
            rg = ro - rw
            self.cv.create_oval(x - rg - 2, y - rg - 2, x + rg + 2, y + rg + 2, fill=GLASS, outline="")
            if make:
                if name not in self.lens_images:
                    self.lens_images[name] = self.tk.PhotoImage(data=_png(_round_alpha(make(2 * rg))), format="PNG")
                self.cv.create_image(x - rg, y - rg, anchor="nw", image=self.lens_images[name])
            return x, y, rg

        def _lens_ring(self, lens):
            x, y, ro, rw = lens
            if lens not in self.lens_images:
                self.lens_images[lens] = self.tk.PhotoImage(data=_lens_rim(ro, rw, ro < 100), format="PNG")
            self.cv.create_image(x - ro, y - ro, anchor="nw", image=self.lens_images[lens])
            rg = ro - rw
            self.cv.create_oval(x - rg, y - rg, x + rg, y + rg, outline="#2a1e08", width=2)

        def _page_open(self, seconds, frame, opened):
            self._show(seconds)
            if frame:
                self.chain.start(16, frame)
            if opened:
                self._play("open")

        def _key_bar(self, pairs, y, x0=20.0):
            """Keys as engraved brass buttons with their labels on one line, spread over the full width. The
            arrows are set in Consolas, which is known to have them."""
            c = self.cv
            room = self.W - 20.0 - x0

            def parts(key):
                cut = min([key.find(a) for a in ARROWS if a in key] or [len(key)])
                return key[:cut], key[cut:]

            def cap(key, pt):
                a, b = parts(key)
                return _needs(a, pt, "b"), len(b) * 0.6 * pt * 96 / 72.0

            def needs(pt):
                return [sum(cap(k, pt)) + 18 + _needs(t, pt) for k, t in pairs]
            pt = 9 if sum(needs(9)) + 24 <= room else 8
            gap = max(8.0, (room - sum(needs(pt))) / max(1, len(pairs) - 1))
            cut = max(0.0, sum(needs(pt)) + 8.0 * (len(pairs) - 1) - room) / max(1, len(pairs))
            x = x0
            for key, label in pairs:
                (a, b), (wa, wb) = parts(key), cap(key, pt)
                kw = wa + wb + 11
                lw = max(20.0, _needs(label, pt) - cut)
                c.create_polygon(_round_rect(x, y - 10, x + kw, y + 10, 4, 3), fill=BRASS, outline=BRASS_DARK)
                c.create_line(x + 4, y - 9, x + kw - 4, y - 9, fill=BRASS_LIGHT)
                if b:
                    c.create_text(x + 5 + wa * 0.95, y, anchor="e", text=a, fill=NIGHT, font=("Segoe UI Semibold", pt))
                    c.create_text(x + 5 + wa * 0.95, y, anchor="w", text=b, fill=NIGHT, font=("Consolas", pt, "bold"))
                else:
                    c.create_text(x + kw / 2.0, y, text=a, fill=NIGHT, font=("Segoe UI Semibold", pt))
                c.create_text(x + kw + 7, y, anchor="w", text=_shorten(label, pt, "r", lw + 0.5), fill=IVORY,
                              font=("Segoe UI", pt))
                x += kw + 7 + lw + gap

        def _button(self, x0, y0, x1, y1, on, r=6):
            """Unchosen: a dark recess in the plate; chosen: polished brass."""
            c = self.cv
            c.create_polygon(_round_rect(x0, y0, x1, y1, r), fill=BRASS if on else NIGHT,
                             outline=BRASS_LIGHT if on else TRACK, width=2 if on else 1)
            if on:
                c.create_line(x0 + r, y0 + 2, x1 - r, y0 + 2, fill="#f2dc9a")

        def _cursor(self, x, y):
            """Small open lens: marks the chosen item."""
            c = self.cv
            c.create_oval(x - 6, y - 6, x + 6, y + 6, fill=GLASS, outline=ENGRAVED, width=2)
            c.create_oval(x - 3, y - 3, x, y, fill="#9fe9d6", outline="")

        def _gauge(self, x0, x1, y, r, n, filled, full, empty):
            """One small lens per place, the taken ones lit."""
            step = (x1 - x0 - 2.0 * r) / max(1, n - 1)
            for k in range(n):
                x = x0 + r + k * step
                self.cv.create_oval(x - r, y - r, x + r, y + r, fill=full if k < filled else "",
                                    outline=full if k < filled else empty)

        def show_menu(self, menu, seconds=None):
            opened = not self.visible
            self.chain.stop()
            self.view = "menu"
            h, W = MENU_PAGE_H, self.W
            self._page(h, _round_rect(MENU_PLATE, 20, W - 2, h - 3, 14), lambda y: MENU_PLATE)
            c = self.cv
            room = 250 if menu["status"][3:4] else MENU_X1 - MENU_X0 - 60
            pt = _size_for(menu["title"], room, (16, 15, 14, 13, 12, 11), "g")
            title = _shorten(menu["title"], pt, "g", room)
            c.create_text(MENU_X0, 42, anchor="w", text=title, fill=IVORY, font=("Georgia", pt, "bold"))
            c.create_text(MENU_X1, 42, anchor="e", text=menu["version"], fill=BRASS, font=("Segoe UI", 8))
            x = MENU_X1 - _needs(menu["version"], 8) - 20
            for label, value in menu["status"][3:4]:
                c.create_oval(x + 5, 40, x + 9, 44, fill=BRASS_DARK, outline=BRASS)
                c.create_text(x, 42, anchor="e", text=value, fill=SEA_GREEN, font=("Segoe UI Semibold", 8))
                x -= _needs(value, 8, "b") + 5
                room = x - MENU_X0 - _needs(title, pt, "g") - 12
                if room > 20:
                    c.create_text(x, 42, anchor="e", text=_shorten(label, 8, "r", room), fill=DIM, font=("Segoe UI", 8))
            self._lens(MENU_LENS, "sea", _starry_sea)
            self._lens_ring(MENU_LENS)

            # The rows share the same height on both pages, so the window never changes size
            pitch = MENU_ROWS_H / float(max(1, len(menu["items"])))
            for i, it in enumerate(menu["items"]):
                y0 = MENU_TOP + i * pitch
                y1 = y0 + pitch - 6
                y = (y0 + y1) / 2.0
                on = it["selected"]
                self._button(MENU_X0, y0, MENU_X1, y1, on)
                if on:
                    self._cursor(MENU_X0 + 14, y)
                x0, xk = MENU_X0 + 28, MENU_X1 - 122        # label from x0, key or gauge up to xk
                room = xk - x0
                if it["key"]:
                    cap = _needs(it["key"], 8, "b") + 10
                    c.create_polygon(_round_rect(xk - cap, y - 10, xk, y + 10, 4, 3), fill="" if on else PLATE,
                                     outline=ENGRAVED if on else BRASS_DARK)
                    c.create_text(xk - cap / 2.0, y, text=it["key"], fill=ENGRAVED if on else BRASS,
                                  font=("Segoe UI Semibold", 8))
                    room -= cap + 8
                elif it["id"] == "history" and menu.get("history"):     # one small lens per place, as on that page
                    self._gauge(xk - 90, xk, y, 3.5, menu["history"]["max"], menu["history"]["count"],
                                ENGRAVED if on else SEA_GREEN, "#6d5220" if on else "#4a5f72")
                    room -= 98
                pt = _size_for(it["label"], room, (12, 11, 10, 9, 8))
                c.create_text(x0, y, anchor="w", text=_shorten(it["label"], pt, "b", room),
                              fill=ENGRAVED if on else IVORY, font=("Segoe UI Semibold", pt))
                if it["value"]:
                    vt = _size_for(it["value"], 106, (11, 10, 9, 8))
                    c.create_text(MENU_X1 - 10, y, anchor="e", text=_shorten(it["value"], vt, "b", 106),
                                  fill=ENGRAVED if on else SEA_GREEN, font=("Segoe UI Semibold", vt))

            # The keys that have no row of their own
            self._key_bar(menu["keys"], 274, MENU_PLATE + 14.0)
            c.create_line(MENU_PLATE + 14, 291, W - 20, 291, fill=BRASS_DARK)
            self._key_bar(menu["nav"], 309, MENU_PLATE + 14.0)
            self._page_open(seconds, None, opened)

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
                c.create_line(x - 12 + 8 * k, y + 8, x - 12 + 8 * k, y + 8 - tall, fill=color, width=5)

        def _instruments(self, hist, accent):
            """Right of the lens: title, fill level, length and the two actions."""
            c = self.cv
            x0, x1 = IX0, IX1
            room = x1 - x0
            title = tr("hist_title")
            left = x0 - 34                              # the lens curves away up here
            pt = _size_for(title, x1 - left, (16, 15, 14, 13), "g")
            c.create_text(left, 49, anchor="w", text=_shorten(title, pt, "g", x1 - left), fill=accent,
                          font=("Georgia", pt, "bold"))
            text = tr("hist_count", n=hist["count"], max=hist["max"])
            pt = _size_for(text, room, (10, 9, 8))
            c.create_text(x0, 76, anchor="w", text=_shorten(text, pt, "b", room), fill=IVORY,
                          font=("Segoe UI Semibold", pt))
            self._gauge(x0, x1, 96, 6, hist["max"], hist["count"], SEA_GREEN, "#4a5f72")
            if hist["length"] is not None:
                text = tr("hist_length", d=int(round(hist["length"])))
                pt = _size_for(text, room, (13, 12, 11, 10))
                c.create_text(x0, 121, anchor="w", text=_shorten(text, pt, "b", room), fill=SEA_GREEN,
                              font=("Bahnschrift", pt, "bold"))
            else:
                c.create_line(x0, 121, x0 + 24, 121, fill=BRASS_DARK, width=2)
            for act in hist["actions"]:
                if act["id"] == "sort":
                    self._sort_box(act, hist)
                else:
                    self._clear_box(act)

        def _sort_box(self, act, hist):
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, SORT_Y0, SORT_Y1
            on = act["selected"]
            c.create_polygon(_round_rect(x0, y0, x1, y1, 6), fill=NIGHT, outline=BRASS_LIGHT if on else TRACK,
                             width=2 if on else 1)
            c.create_polygon(_round_rect(x0, y0, x1, y0 + 26, 6), fill=BRASS if on else PLATE,
                             outline=BRASS_LIGHT if on else TRACK)
            if on:
                self._cursor(x0 + 15, y0 + 13)
            pt = _size_for(act["label"], x1 - x0 - 38, (11, 10, 9))
            c.create_text(x0 + 28, y0 + 13, anchor="w", text=_shorten(act["label"], pt, "b", x1 - x0 - 38),
                          fill=ENGRAVED if on else IVORY, font=("Segoe UI Semibold", pt))
            value = act["value"] or hist["sort_label"]
            room = x1 - x0 - 20
            pt = _size_for(value, room, (14, 13, 12, 11, 10, 9), "g")
            c.create_text(x0 + 10, y0 + 46, anchor="w", text=_shorten(value, pt, "g", room), fill=SEA_GREEN,
                          font=("Georgia", pt, "bold"))
            step = (x1 - x0 - 18 + 6) / 3.0
            for k, sort in enumerate(("old", "new", "route")):
                tx = x0 + 9 + k * step
                active = sort == hist["sort"]
                c.create_polygon(_round_rect(tx, y1 - 42, tx + step - 6, y1 - 9, 5, 3),
                                 fill=SEA_GREEN if active else PLATE, outline=SEA_GREEN if active else TRACK)
                self._sort_symbol(sort, tx + (step - 6) / 2.0, y1 - 25, NIGHT if active else DIM)

        def _clear_box(self, act):
            """At rest a quiet recess; the first question is amber, the second red with a row of iris blades."""
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, CLEAR_Y0, CLEAR_Y1
            ask, on = act["confirm"], act["selected"]
            mid = (x0 + x1) / 2.0
            if not ask:
                self._button(x0, y0, x1, y1, on)
                if on:
                    self._cursor(x0 + 15, (y0 + y1) / 2.0)
                pt, lines = _fit_lines(act["label"], x1 - x0 - 38, (11, 10, 9, 8), "b", 2)
                for k, line in enumerate(lines):
                    y = (y0 + y1) / 2.0 + (k - (len(lines) - 1) / 2.0) * 18
                    c.create_text(x0 + 28, y, anchor="w", text=line, fill=ENGRAVED if on else IVORY,
                                  font=("Segoe UI Semibold", pt))
                return
            col = AMBER_TONE if ask == 1 else RED_TONE
            c.create_polygon(_round_rect(x0, y0, x1, y1, 6), fill=col, outline=IVORY, width=2)
            if ask == 2:
                for k in range(12):
                    x = x0 + 9 + k * 17
                    c.create_polygon(x, y0 + 4, x + 14, y0 + 4, x + 9, y0 + 13, fill=NIGHT, outline="")
            room = x1 - x0 - 16
            pt, lines = _fit_lines(act["label"], room, (11, 10, 9, 8), "b", 2)
            cut = act["label"].find("? ") + 1           # break after the question mark if both halves fit
            if cut:
                halves = [act["label"][:cut], act["label"][cut + 1:]]
                fits = [p for p in (11, 10, 9, 8) if max(_needs(t, p, "b") for t in halves) <= room]
                if fits and fits[0] >= pt:
                    pt, lines = fits[0], halves
            for k, line in enumerate(lines):
                y = y0 + (30 if ask == 1 else 34) + (k - (len(lines) - 1) / 2.0) * 17
                c.create_text(mid, y, text=line, fill=NIGHT, font=("Segoe UI Semibold", pt))
            # three presses, the ones already made are filled
            for k in range(3):
                x = mid + (k - 1) * 24
                c.create_oval(x - 5, y1 - 16, x + 5, y1 - 6, outline=NIGHT, width=2, fill=NIGHT if k < ask else col)

        def _chart(self, entries):
            """World map with the route in the lens, cut round: its corners hold no island."""
            c = self.cv
            lx, ly, rg = self._lens(HIST_LENS, "sea_large", None if entries else _starry_sea)
            x0, y0 = lx - 13 * MC, ly - 13 * MC
            self.map_box = (x0, y0, x0 + 26 * MC, y0 + 26 * MC)
            if not entries:
                return
            c.create_oval(lx - rg, ly - rg, lx + rg, ly + rg, fill=MAP_BG, outline="")
            half = 13.0 * MC
            # open water outside the map: the four segments of the lens beyond its edges
            for a0 in (0, 90, 180, 270):
                th = math.degrees(math.acos(half / rg))
                pts = [v for k in range(13) for v in _polar(lx, ly, rg, a0 - th + 2 * th * k / 12.0)]
                c.create_polygon(*pts, fill=GLASS, outline="")
            for strong in (False, True):
                for k in range(27):
                    edge = k in (0, 26)
                    if (edge or k % 5 == 0) != strong:
                        continue
                    d = (k - 13.0) * MC
                    s = min(half, math.sqrt(rg * rg - d * d))
                    f = "#4a5f72" if edge else GRID_LINE5 if strong else GRID_LINE
                    c.create_line(lx + d, ly - s, lx + d, ly + s, fill=f)
                    c.create_line(lx - s, ly + d, lx + s, ly + d, fill=f)
            spots = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z:
                    spots.append((x0 + (z[0] + 0.5) * MC, y0 + (z[1] + 0.5) * MC, i, e.get("sure", True)))
            pts = [p[:2] for p in spots]
            last = len(pts) - 1

            def tone(i, low):                           # bright at the start, dimmer towards the end
                return _mix(SEA_GREEN, _mix(MAP_BG, SEA_GREEN, low), i / float(max(1, last)))
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                c.create_line(p[0], p[1], q[0], q[1], fill=tone(i, 0.45), width=2)
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < 30:
                    continue
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                ax, ay = p[0] + ux * (d * 0.5 + 4), p[1] + uy * (d * 0.5 + 4)
                c.create_polygon(ax, ay, ax - 10 * ux - 5 * uy, ay - 10 * uy + 5 * ux, ax - 10 * ux + 5 * uy,
                                 ay - 10 * uy - 5 * ux, fill=tone(i, 0.6), outline="")
            ends = [i in (0, last) for i in range(len(pts))]
            labels = [str(s[2] + 1) for s in spots]
            fonts = [11 if e else 10 for e in ends]
            sizes = [(_needs(t, f, "b") + 3, 18 if f == 11 else 16) for t, f in zip(labels, fonts)]
            radii = [8 if e else 4.5 for e in ends]
            where = _place_numbers(pts, sizes, radii, (lx, ly, rg - 4))
            for (px, py), (x, y), r, (w, hh) in zip(pts, where, radii, sizes):
                if math.hypot(x - px, y - py) > r + max(w, hh) / 2.0 + 6:
                    c.create_line(px, py, x, y, fill=DIM)
            for (x, y), (w, hh) in zip(where, sizes):
                c.create_rectangle(x - w / 2.0, y - hh / 2.0, x + w / 2.0, y + hh / 2.0, outline="", fill=MAP_BG)
            for i, (x, y) in enumerate(pts):
                if i == 0:                              # the start is a small lens, the end a compass star
                    c.create_oval(x - 8, y - 8, x + 8, y + 8, outline=BRASS_LIGHT, width=3, fill=GLASS)
                    c.create_oval(x - 4, y - 4, x + 4, y + 4, outline="", fill=SEA_GREEN)
                elif i == last:
                    self._star(x, y, 10)
                elif spots[i][3]:
                    c.create_oval(x - 4.5, y - 4.5, x + 4.5, y + 4.5, outline="", fill=tone(i, 0.7))
                else:
                    c.create_oval(x - 4.5, y - 4.5, x + 4.5, y + 4.5, outline=AMBER_TONE, width=2, fill=MAP_BG)
            for (x, y), t, f in zip(where, labels, fonts):
                c.create_text(x, y, text=t, fill=IVORY, font=("Segoe UI Semibold", f))

        def _star(self, x, y, r, color=BRASS_LIGHT):
            pts = [v for k in range(8) for v in _polar(x, y, r * 0.38 if k % 2 else r, 45 * k)]
            self.cv.create_polygon(*pts, fill=color, outline=RIM)

        def _scale(self):
            """Columns and rows engraved into the ring, above and left of their place on the chart."""
            c = self.cv
            lx, ly, ro, rw = HIST_LENS
            rm = ro - rw / 2.0
            for k in range(0, 26, 5):
                d = (k - 12.5) * MC
                away = math.sqrt(rm * rm - d * d)
                c.create_text(lx + d, ly - away, text=chr(65 + k), fill=ENGRAVED, font=("Segoe UI Semibold", 8))
                if k:                                   # 1 would meet the A
                    c.create_text(lx - away, ly + d, text=str(k + 1), fill=ENGRAVED, font=("Segoe UI Semibold", 8))

        def _log(self, entries, empty):
            """Two even columns of up to five islands: name, then square, region and time."""
            c = self.cv
            W = self.W
            n = len(entries)
            rows = (n + 1) // 2
            free, end = LOG_Y + rows * LOG_ROW, LOG_Y + 5 * LOG_ROW
            if n and end - free >= 80:                  # an engraved dial below a short list instead of blank lines
                r = min(end - free - 14, 150)
                f = _mix(PLATE, BRASS, 0.3)
                for q in (r, r * 0.9):
                    c.create_arc(W / 2 - q, end - q, W / 2 + q, end + q, start=0, extent=180, style="arc", outline=f)
                for k in range(1, 24):
                    a = _polar(W / 2, end, r * (0.76 if k % 6 == 0 else 0.83), k * 7.5)
                    b = _polar(W / 2, end, r * 0.9, k * 7.5)
                    c.create_line(a[0], a[1], b[0], b[1], fill=f)
                c.create_line(W / 2 - r, end, W / 2 + r, end, fill=f)
                self._star(W / 2, end - r * 0.34, r * 0.26, f)
            if not n:
                head, sub = empty
                pt = _size_for(head, W - 80, (20, 19, 18, 17, 16, 15, 14), "g")
                c.create_text(W / 2, LOG_Y + 84, text=_shorten(head, pt, "g", W - 80), fill=BRASS_LIGHT,
                              font=("Georgia", pt, "bold"))
                sp = _size_for(sub, W - 60, (11, 10, 9), "r")
                c.create_text(W / 2, LOG_Y + 120, text=_shorten(sub, sp, "r", W - 60), fill=IVORY, font=("Segoe UI", sp))
                return
            for i, e in enumerate(entries):
                x = LOG_X + (LOG_W + 16) * (i // rows)
                top = LOG_Y + (i % rows) * LOG_ROW
                y = top + LOG_ROW / 2.0
                sure = e.get("sure", True)
                if i % rows:
                    c.create_line(x, top, x + LOG_W, top, fill=TRACK)
                start, finish = i == 0, i == n - 1 and n > 1
                c.create_oval(x, y - 12, x + 24, y + 12, width=2, outline=BRASS_LIGHT if start or finish else BRASS_DARK,
                              fill=SEA_GREEN if start else BRASS_LIGHT if finish else NIGHT)
                c.create_text(x + 12, y, text=str(i + 1), fill=NIGHT if start or finish else IVORY,
                              font=("Segoe UI Semibold", 9))
                room = LOG_W - 33
                pt = _size_for(e["name"], room, (11, 10, 9), "g")
                c.create_text(x + 33, y - 9, anchor="w", text=_shorten(e["name"], pt, "g", room), fill=IVORY,
                              font=("Georgia", pt, "bold"))
                grid = e["grid"] + ("" if sure else " ?")
                gw = _needs(grid, 11, "b")
                c.create_text(x + 33, y + 11, anchor="w", text=grid, fill=SEA_GREEN if sure else AMBER_TONE,
                              font=("Bahnschrift", 11, "bold"))
                c.create_text(x + 33 + gw + 6, y + 11, anchor="w", text=_shorten(e["region"], 9, "r", room - gw - 50),
                              fill=DIM, font=("Segoe UI", 9))
                c.create_text(x + LOG_W, y + 11, anchor="e", text=e["time"], fill=BRASS, font=("Segoe UI", 9))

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
            h, W = HIST_PAGE_H, self.W
            ask = max([a["confirm"] for a in hist["actions"]] or [0])
            upper = _round_rect(HIST_PX, HIST_PY, W - 2, HIST_LOW + 40, 14)
            lower = _round_rect(6, HIST_LOW, W - 2, h - 3, 14)
            # upper plate and lower plate as one outline; the corner between them lies behind the lens
            outline = upper[:24] + [HIST_PX, HIST_LOW] + lower[12:]
            self._page(h, outline, lambda y: 6 if y >= HIST_LOW + 14 else HIST_PX)
            c = self.cv
            self._chart(entries)
            x, y, ro, rw = HIST_LENS
            stages = self._positions(55.0, (x, y, ro - rw))
            if entering:
                self._set_blades(stages[0])
            self._lens_ring(HIST_LENS)
            self._scale()
            self._instruments(hist, (IVORY, AMBER_TONE, RED_TONE)[ask])
            self._log(entries, hist["empty"])
            if menu:
                c.create_line(20, h - 44, W - 20, h - 44, fill=(BRASS_DARK, AMBER_TONE, RED_TONE)[ask])
                self._key_bar(menu["nav"], h - 25)

            # Entrance: the iris opens over the finished picture
            frame = None
            if entering:
                iris = self._iris_runner(stages, self.T_IRIS)

                def frame(t):
                    if iris(t):
                        return True
                    for b in self.blades:
                        c.delete(b)
                    self.blades = []
                    return False
            self._page_open(seconds, frame, opened)

    class Splash:
        sound = None
        W, H = 760, 420
        LX, LY, RO, RW = 190, 210, 190, 22
        RG = 168
        DI = 330
        PX0, PY0, PY1 = 285, 30, 390
        TX = 400

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.loaded = False
            self.done = False
            self.status = tr("loading")
            self.t_done = None
            self.win = tk.Toplevel(root)
            w = self.win
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.configure(bg=KEY)
            w.attributes("-transparentcolor", KEY)
            w.attributes("-alpha", 0.0)
            x = mon["left"] + (mon["width"] - self.W) // 2
            y = mon["top"] + (mon["height"] - self.H) // 2
            w.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
            self.cv = tk.Canvas(w, width=self.W, height=self.H, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(self.win)
            self.sea_png = _png(_round_alpha(_starry_sea(self.DI)))      # precomputed, PhotoImage only in finish_loading
            self.focus_set = False
            self._build()
            self.t_now = 0.0
            self.chain.start(16, self._frame)

        def _build(self):
            c = self.cv
            W = self.W
            g = self.RG
            c.create_oval(self.LX - g - 2, self.LY - g - 2, self.LX + g + 2, self.LY + g + 2, fill=GLASS, outline="")
            ring_grid = _Ring(self.RO, self.RW, False, 24,
                          plate=(self.PX0 - self.LX + self.RO, self.PY0 - self.LY + self.RO, W, self.PY1))
            self.ring = []
            ox, oy = self.LX - self.RO, self.LY - self.RO
            for k, (x0, y0, _, _, _) in enumerate(ring_grid.tiles):
                im = self.tk.PhotoImage(data=_ppm(ring_grid.tile(k, ((135.0, 0.9, 7.0),))), format="PPM")
                self.ring.append(im)
                c.create_image(ox + x0, oy + y0, anchor="nw", image=im)
            c.create_polygon(_plate_poly(self.PX0, self.PY0, W - 1, self.PY1, 14, self.LX, self.LY, self.RO),
                             fill=PLATE, outline=RIM, width=2)
            shades = ("#13202f", "#121f2d", "#111d2b", "#101c2a", "#0f1b28", "#0e1a27", "#0e1926")
            hb = (self.PY1 - self.PY0 - 28) // len(shades)
            x0 = self.LX + self.RO + 2
            for i, f in enumerate(shades):
                c.create_rectangle(x0, self.PY0 + 14 + i * hb, W - 4, self.PY0 + 14 + (i + 1) * hb, fill=f, outline="")
            self.sea = None
            self.sea_item = None
            self.blades = [c.create_polygon(_blade(self.LX, self.LY, self.RG, 0.0, k), fill=BLADE[k % 2],
                                              outline=BLADE_EDGE, width=1) for k in range(8)]
            c.create_oval(self.LX - g, self.LY - g, self.LX + g, self.LY + g, outline="#2a1e08", width=2)
            self.ticks = [c.create_line(0, 0, 1, 1, fill="#2a1e08", width=2 if k % 6 else 3) for k in range(24)]
            self._set_ticks(-90.0)
            X = self.TX
            c.create_text(W - 18, self.PY0 + 18, anchor="e", text="v" + sma.APP_VERSION, fill=BRASS, font=("Segoe UI", 8))
            c.create_text(X, 112, anchor="w", text="MAP ANALYZER", fill=IVORY, font=("Georgia", 26, "bold"))
            c.create_text(X + 2, 150, anchor="w", text=tr("subtitle"), fill=BRASS, font=("Segoe UI", 9),
                          width=W - X - 20)
            c.create_line(X, 172, W - 24, 172, fill="#24364a")
            gx, gy, gr = X + 34, 232, 30
            self.gauge = (gx, gy, gr)
            c.create_arc(gx - gr, gy - gr, gx + gr, gy + gr, start=210, extent=-240, style="arc", outline=TRACK, width=5)
            self.arc = c.create_arc(gx - gr, gy - gr, gx + gr, gy + gr, start=210, extent=-1, style="arc",
                                      outline=SEA_GREEN, width=5)
            self.needle = c.create_line(gx, gy, gx, gy - gr + 6, fill=IVORY, width=2)
            c.create_oval(gx - 4, gy - 4, gx + 4, gy + 4, fill=BRASS_LIGHT, outline=RIM)
            self.status_text = c.create_text(gx + 48, gy - 2, anchor="w", text=self.status, fill=IVORY,
                                            font=("Segoe UI Semibold", 11), width=W - gx - 70)
            self.hotkeys = c.create_text(X, 316, anchor="w", text=tr("hotkeys_splash"), fill="#a9b4bf",
                                        font=("Segoe UI", 9), width=W - X - 20, state="hidden")
            c.create_text((self.TX + W) // 2, self.PY1 - 16, text=" ".join("by FLUGZAHN"), fill=ENGRAVING,
                          font=("Segoe UI", 8))

        def _set_ticks(self, turn):
            for k, it in enumerate(self.ticks):
                length = 0.42 if k % 6 == 0 else 0.62
                a = k * 15 + turn
                p0 = _polar(self.LX, self.LY, self.RG + self.RW * length, a)
                p1 = _polar(self.LX, self.LY, self.RG + self.RW * 0.8, a)
                self.cv.coords(it, round(p0[0], 1), round(p0[1], 1), round(p1[0], 1), round(p1[1], 1))

        def finish_loading(self, status):
            first = not self.loaded
            self.loaded = True
            self.status = status
            if self.done:
                return
            self.cv.itemconfig(self.status_text, text=status)
            self.cv.itemconfig(self.hotkeys, state="normal")
            if first:
                self.t_done = self.t_now
                self.sea = self.tk.PhotoImage(data=self.sea_png, format="PNG")
                self.sea_item = self.cv.create_image(self.LX - self.DI // 2, self.LY - self.DI // 2, anchor="nw",
                                                    image=self.sea)
                self.cv.tag_lower(self.sea_item, self.blades[0])
                if self.sound:
                    self.sound.play("ready")

        def _frame(self, t):
            self.t_now = t
            c = self.cv
            if t <= 240:
                self.win.attributes("-alpha", round(min(0.97, t / 240.0 * 0.97), 3))
            if not self.focus_set:
                self.focus_set = True
                sma.Overlay._no_focus(_WindowShim(self.win))      # first frame: never take focus, click-through
            if t <= 620:
                self._set_ticks(-90.0 + 90.0 * _ease_out(t / 600.0))
            gx, gy, gr = self.gauge
            if self.t_done is None:
                v = 0.82 * (1 - math.exp(-t / 900.0))
            else:
                p = min(1.0, (t - self.t_done) / 320.0)
                v0 = 0.82 * (1 - math.exp(-self.t_done / 900.0))
                v = v0 + (1 - v0) * _ease_out(p)
                q = (t - self.t_done) / 350.0
                if q <= 1.05:
                    w = 55.0 * _ease_out(q)
                    for k, it in enumerate(self.blades):
                        c.coords(it, *_blade(self.LX, self.LY, self.RG, w, k))
            ext = -240.0 * v
            c.itemconfig(self.arc, extent=min(-1.0, round(ext, 1)))
            a = math.radians(210 + ext)
            c.coords(self.needle, gx, gy, round(gx + (gr - 6) * math.cos(a), 1), round(gy - (gr - 6) * math.sin(a), 1))
            if self.t_done is not None:
                end = max(2500.0, self.t_done) + 1500.0
                if t >= end - 260:
                    self.win.attributes("-alpha", round(max(0.0, 0.97 * (end - t) / 260.0), 3))
                if t >= end:
                    self._finish()
                    return False
            return True

        def _finish(self):
            if self.done:
                return
            self.done = True
            self.chain.stop()
            self.win.destroy()
            self.on_done()

    return Overlay, Splash, Sound
