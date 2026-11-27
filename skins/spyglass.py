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


def _mini(thumb, confident, new, bg_color, s=30):
    """Small lens s x s: 2.5 px brass ring, round island image, background colour outside."""
    m = s / 2.0
    ri = s - 6
    th = np.asarray(thumb, np.uint8)
    wid = int(round(th.shape[1] * ri / float(th.shape[0])))
    big = cv2.resize(th, (wid, ri), interpolation=cv2.INTER_AREA).astype(np.float32)
    x0 = (wid - ri) // 2
    island = big[:, x0:x0 + ri]
    if not confident:
        island = cv2.GaussianBlur(island, (0, 0), 1.2)
        gray = island.mean(axis=2, keepdims=True) / 255.0
        island = gray * _rgb(AMBER_TONE) * 0.7 + island * 0.1
    island = _vignette(island, GLASS, 0.3)
    out = np.zeros((s, s, 3), np.float32) + _rgb(bg_color)
    out[3:3 + ri, 3:3 + ri] = island
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    d = np.sqrt((xx + 0.5 - m) ** 2 + (yy + 0.5 - m) ** 2)
    ang = np.degrees(np.arctan2(-(yy + 0.5 - m), xx + 0.5 - m))
    light = np.clip(0.55 + 0.45 * np.cos(np.radians(ang - 135)), 0, 1)[..., None]
    ring = _rgb(BRASS_DARK) * (1 - light) + _rgb(BRASS_LIGHT) * light
    if new:
        ring = ring * 0.25 + _rgb(SEA_GREEN) * 0.75
    a_ring = np.clip(m + 0.5 - d, 0, 1) * np.clip(d - (m - 3.0), 0, 1)
    a_out = np.clip(d - (m - 0.5), 0, 1)
    out = out * (1 - a_ring[..., None]) + ring * a_ring[..., None]
    out = out * (1 - a_out[..., None]) + _rgb(bg_color) * a_out[..., None]
    return out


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
        H_STRIP = 448
        MENU_H = 96                            # F10 menu: a brass plaque below the instrument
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
            self.minis = []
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

        def _positions(self, open_deg):
            """Iris positions from 0 to open_deg on an ease-out curve, computed once per opening angle."""
            if open_deg not in self.iris:
                st = []
                for k in range(self.STEPS + 1):
                    p = k / float(self.STEPS)
                    w = open_deg * (1 - (1 - p) ** 2)
                    st.append([_blade(self.LX, self.LY, self.RG, w, j) for j in range(8)])
                self.iris[open_deg] = st
            return self.iris[open_deg]

        def _set_blades(self, points):
            c = self.cv
            if not self.blades:
                for k in range(8):
                    self.blades.append(c.create_polygon(points[k], fill=BLADE[k % 2], outline=BLADE_EDGE,
                                                          width=1))
            else:
                for k, it in enumerate(self.blades):
                    c.coords(it, *points[k])

        def _iris_runner(self, open_deg, duration):
            """Frame callback: moves the blades only when a new position is due."""
            st = self._positions(open_deg)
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

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None):
            single_screen = not (self.visible and self.view == "scanning")
            self.chain.stop()
            self.view = "result"
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            has_strip = bool(history) and len(history) > 1
            h = self.H_STRIP if has_strip else self.H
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
            # History strip and footer
            strip_items = self._history_strip(history) if has_strip else []
            self._footer(tr("footer"), h, ms)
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
            iris = self._iris_runner(open_deg, self.T_IRIS * f)
            value = min(1.0, inl / 150.0)
            cell = _cell(grid)
            b0, b1 = 200 * f, 500 * f
            m0, m1, m2 = 300 * f, 550 * f, 700 * f
            g0, g1 = 350 * f, 800 * f
            end = max(g1, b1, m2, 50 * (len(strip_items) - 1)) + 20
            band = {"item": None}
            xa, xb = self.LX - self.RG - 70, self.LX + self.RG + 40

            def frame(t):
                iris(t)
                for i, items in enumerate(strip_items):
                    if i * 50 <= t and items:
                        for it in items:
                            c.itemconfig(it, state="normal")
                        strip_items[i] = None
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

        def _history_strip(self, history):
            """Five small lenses (30 px) below the data and map, coordinate and name underneath; staggered."""
            c = self.cv
            self.minis = []
            out = []
            y0 = 330
            part = (self.RIGHT_EDGE - self.FOOTER_X) / 5.0
            free = (part - 6) * 0.88
            for i, e in enumerate(history[:5]):
                mx = self.FOOTER_X + part * i + part / 2.0
                arr = _mini(e["thumb"], e["sure"], i == 0, PLATE, 30)
                im = self.tk.PhotoImage(data=_ppm(arr), format="PPM")
                self.minis.append(im)
                st = "normal" if i == 0 else "hidden"
                items = [c.create_image(round(mx - 15), y0, anchor="nw", image=im, state=st)]
                col = (SEA_GREEN if i == 0 else IVORY) if e["sure"] else AMBER_TONE
                items.append(c.create_text(mx, y0 + 42, text=e["grid"] + ("" if e["sure"] else " ?"), fill=col,
                                           font=("Segoe UI Semibold", 9), state=st))
                items.append(c.create_text(mx, y0 + 59, text=_fit(e["name"], 8, "r", free), fill="#d5dae0",
                                           font=("Segoe UI", 8), state=st))
                out.append(None if i == 0 else items)
            return out

        def _menu_panel(self, menu, h):
            """F10 menu: a brass plaque screwed on below the lens and the plate; the keys as engraved brass
            buttons in two rows of three, below an engraved line the status and the version."""
            c = self.cv
            W = self.W
            x0, y0, x1, y1 = 6, self.H + 4, W - 2, h - 3
            c.create_polygon(_round_rect(x0, y0, x1, y1, 12), fill=PLATE, outline=RIM, width=2)
            c.create_polygon(_round_rect(x0 + 3, y0 + 3, x1 - 3, y1 - 3, 10), fill="", outline=BRASS_DARK, width=1)
            for sx, sy in ((x0 + 13, y0 + 13), (x1 - 13, y0 + 13), (x0 + 13, y1 - 13), (x1 - 13, y1 - 13)):
                c.create_oval(sx - 4, sy - 4, sx + 4, sy + 4, fill=BRASS_DARK, outline=BRASS)
                c.create_line(sx - 3, sy + 2, sx + 3, sy - 2, fill=BLADE_EDGE)
            col = (W - 60) / 3.0
            for i, (key, label) in enumerate(menu["keys"]):
                x = 32 + (i % 3) * col
                y = y0 + 20 + (i // 3) * 24
                kw = _text_width(key, 8, "b") + 12
                c.create_polygon(_round_rect(x, y - 9, x + kw, y + 9, 4, 3), fill=BRASS, outline=BRASS_DARK)
                c.create_line(x + 4, y - 8, x + kw - 4, y - 8, fill=BRASS_LIGHT)
                c.create_text(x + kw / 2.0, y, text=key, fill=NIGHT, font=("Segoe UI Semibold", 8))
                c.create_text(x + kw + 7, y, anchor="w", text=_fit(label, 9, "r", (col - kw - 18) * 0.88),
                              fill=IVORY, font=("Segoe UI", 9))
            yl = y0 + 57
            c.create_line(32, yl, W - 34, yl, fill=ENGRAVING)
            c.create_line(32, yl + 1, W - 34, yl + 1, fill=RIM)
            ys = y0 + 72
            vw = _text_width(menu["version"], 8)
            c.create_text(W - 34, ys, anchor="e", text=menu["version"], fill=BRASS, font=("Segoe UI", 8))
            x, end = 32.0, W - 34 - vw - 20
            for k, (label, value) in enumerate(menu["status"]):
                if k:
                    c.create_oval(x - 11, ys - 2, x - 7, ys + 2, fill=BRASS_DARK, outline=BRASS)
                lab = _fit(label.upper(), 8, "b", max(10.0, (end - x) * 0.5 * 0.88))
                lw = _text_width(lab, 8, "b") / 0.88
                value = _fit(value, 9, "b", max(10.0, (end - x - lw - 6) * 0.88))
                c.create_text(x, ys, anchor="w", text=lab, fill=ENGRAVING, font=("Segoe UI Semibold", 8))
                c.create_text(x + lw + 6, ys, anchor="w", text=value, fill=SEA_GREEN, font=("Segoe UI Semibold", 9))
                x += lw + 6 + _text_width(value, 9, "b") / 0.88 + 20

        def show_history(self, history, seconds=None, menu=None):
            self.chain.stop()
            self.view = "history"
            self._build(self.H)
            h = self.H + self.MENU_H if menu else self.H
            self._set_height(h)
            c = self.cv
            X = self.TX
            # Glass: world map with route
            z = 7
            G = 26 * z
            x0, y0 = self.LX - G // 2, self.LY - G // 2
            c.create_rectangle(x0, y0, x0 + G, y0 + G, fill=MAP_BG, outline=GRID_LINE5)
            for k in range(1, 26):
                f = GRID_LINE5 if k % 5 == 0 else GRID_LINE
                c.create_line(x0 + k * z, y0 + 1, x0 + k * z, y0 + G, fill=f)
                c.create_line(x0 + 1, y0 + k * z, x0 + G, y0 + k * z, fill=f)
            pts = []
            for i, e in enumerate(history[:5]):
                zl = _cell(e["grid"])
                if zl:
                    pts.append((x0 + zl[0] * z + z / 2.0, y0 + zl[1] * z + z / 2.0, i, e["sure"]))
            for (xa, ya, _, _), (xb, yb, _, _) in zip(pts, pts[1:]):
                c.create_line(xa, ya, xb, yb, fill=SEA_GREEN, dash=(4, 3), width=2)
            for x, y, i, s in reversed(pts):
                col = SEA_GREEN if s else AMBER_TONE
                if i == 0:
                    c.create_oval(x - 11, y - 11, x + 11, y + 11, outline=IVORY, width=1)
                if s:
                    c.create_oval(x - 8, y - 8, x + 8, y + 8, fill=col, outline=col)
                    c.create_text(x, y, text=str(i + 1), fill=NIGHT, font=("Segoe UI Semibold", 8))
                else:                                   # unsure: hollow
                    c.create_oval(x - 8, y - 8, x + 8, y + 8, fill=MAP_BG, outline=col, width=2)
                    c.create_text(x, y, text=str(i + 1), fill=col, font=("Segoe UI Semibold", 8))
            self._set_blades(self._positions(55.0)[0])
            self._glass_rim()
            # Plate: list
            if history:
                lead = tr("history_sub", n=len(history[:5]))
                c.create_text(X, self.PY0 + 16, anchor="w",
                              text=self._labels([(lead, (self.RIGHT_EDGE - X) * 0.88)])[0],
                              fill=SEA_GREEN, font=("Segoe UI Semibold", 8))
            else:
                c.create_text(X, self.PY0 + 88, anchor="w",
                              text=_fit(tr("no_scan_yet"), 16, "b", (self.RIGHT_EDGE - X) * 0.88), fill=AMBER_TONE,
                              font=("Bahnschrift", 16, "bold"))
                c.create_text(X, self.PY0 + 114, anchor="nw", text=tr("no_scan_sub"), fill="#a9b4bf",
                              font=("Segoe UI", 9), width=int((self.RIGHT_EDGE - X) * 0.88))
            for i, e in enumerate(history[:5]):
                y = self.PY0 + 34 + i * 52
                s = e["sure"]
                col = SEA_GREEN if s else AMBER_TONE
                if i == 0:
                    c.create_rectangle(X - 4, y - 3, self.W - 10, y + 46, fill="#16283a", outline="#24405a")
                if s:
                    c.create_oval(X + 1, y + 7, X + 27, y + 33, outline=col, width=2)
                else:
                    c.create_oval(X + 1, y + 7, X + 27, y + 33, outline=col, width=1, fill=PLATE)
                c.create_text(X + 14, y + 20, text=str(i + 1), fill=col, font=("Segoe UI Semibold", 9))
                kt = e["grid"] + ("" if s else " ?")
                kw = _text_width(kt, 15, "b")
                c.create_text(self.W - 22, y + 13, anchor="e", text=kt, fill=col, font=("Bahnschrift", 15, "bold"))
                c.create_text(self.W - 22, y + 33, anchor="e", text=e["time"], fill=BRASS, font=("Segoe UI", 9))
                n_free = (self.W - 22 - kw - 10 - (X + 36)) * 0.88
                c.create_text(X + 36, y + 13, anchor="w", text=_fit(e["name"] + ("" if s else " ?"), 11, "g", n_free),
                              fill=IVORY, font=("Georgia", 11, "bold"))
                c.create_text(X + 36, y + 33, anchor="w", text=_fit(e["region"], 9, "r", n_free), fill="#a9b4bf",
                              font=("Segoe UI", 9))
            if menu:
                self._menu_panel(menu, h)
            else:
                self._footer(tr("history_footer"), self.H)
            self._show(seconds)
            self._play("open")
            self.chain.start(16, self._iris_runner(55.0, self.T_IRIS))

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
