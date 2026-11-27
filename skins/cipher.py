# -*- coding: utf-8 -*-
"""Skin "chiffre": a dial that snaps into place.

The coordinate is not simply displayed, it clicks into place. One motion idea: two rings
(letters A to Z outside, numbers 1 to 26 inside) spin and come to rest so that the golden
window at 12 o'clock frames the found cell. The answer is readable right away on the
right; the dial is decoration.

Timing: the outer ring stops at 220 ms, the inner one at 300 ms, each with 4 degrees of
overshoot and a 60 ms settle back. The "sure" sound snaps at 300 ms as well (ticks at
0, 30, 70, 120, 180 ms), so picture and sound coincide. After 1200 ms everything is
still, in the history view too (a quarter turn that ends at 600 ms).

All animation runs through the frame chain; every show_* method and hide() starts with
stop(). The dial is an opaque image computed once; the ring lettering consists of
rotated Tk texts that are only moved and rotated per frame.
"""
import math

import cv2
import numpy as np

from .sound import SoundBase, envelope, highpass, lowpass, mix, noise, normalize, sine
from .frames import FrameChain

NAME = "cipher"
TITLE = "Cipher"

# Palette
BLACK, SURFACE, GOLD, GOLD_D = "#0c0c0e", "#141416", "#e2b857", "#7d6a3a"
IVORY, POINTER_RED, LINE, AMBER_TONE = "#f2ecdc", "#d2452f", "#2a2a2e", "#e08a2e"
# Dark gold reaches only 3.7:1 on black; small labels need 4.5:1.
# So small text uses a lighter step between dark gold and gold.
GOLD_M = "#a38d57"
GOLD_SIG = "#8f7b48"               # signature: dark gold, lightened just enough to reach 4.5:1
KEY = "#ff00fe"

# The window is 48 px taller so the world map fits below the right column.
W, H0 = 600, 408
HL = H0 + 92                       # with history strip
BEVEL = 14
CX, CY = 170, 194                  # dial centre in the overlay
TX = 340                           # right-hand text starts here
MX, MY, MZ = 439, 250, 5           # small world map (130 x 130, 5 px cells), right-aligned below the column
FOOTER_Y = H0 - 16                   # footer line
MENU_H = 80                        # F10 menu: the window grows at the bottom by this much

# Dial radii in units (scale 1 = overlay)
R_A, R_LT, R_T, R_TS, R_NUM, R_I, R_B = 150, 137, 124, 118, 108, 97, 70
STEP = 360.0 / 26.0
V_OUTER, V_INNER = 0.18, -0.24    # degrees per ms (180 and -240 degrees per second)
WINDOW_HALF = 6.4                 # half angle of the window

FONT_UI = "Segoe UI"
FONT_BAHN = "Bahnschrift"
FONT_GEORGIA = "Georgia"


# ----------------------------------------------------------------------------
# Sounds
# ----------------------------------------------------------------------------
RATE = 44100
LEAD_IN = 3                        # ms of leading silence so the fade-in holds


def _silence(ms):
    return np.zeros(int(RATE * ms / 1000.0))


def _tick(seed, hz=2500.0, level=1.0):
    """3 ms of noise, band-passed around hz, with a short body. Deliberately a click."""
    x = envelope(noise(3, seed), 0.5, 2.5, "cos")
    x = np.concatenate([_silence(1), x, _silence(5)])
    for _ in range(2):                       # steep band-pass: high-pass and low-pass twice each
        x = lowpass(highpass(x, hz * 0.8), hz * 1.25)
    body = np.concatenate([_silence(1), envelope(sine(hz, 7), 1, 6, "exp")])
    x = mix(x / (np.max(np.abs(x)) + 1e-9), body * 0.4)
    x = envelope(x, 0.5, 2, "cos")
    return x * level


def _place_at(track, piece, ms):
    i = int(RATE * (ms + LEAD_IN) / 1000.0)
    n = min(len(piece), len(track) - i)
    if n > 0:
        track[i:i + n] += piece[:n]
    return track


def _end(track, release_ms=6):
    return envelope(track, 0, release_ms, "cos")


def _k_scan():
    # Ratchet: five ticks at 0, 40, 75, 105, 130 ms
    track = _silence(144)
    for k, t in enumerate((0, 40, 75, 105, 130)):
        _place_at(track, _tick(11 + k, 2500, 1.0 - 0.07 * k), t)      # getting quieter: peak at the start
    return normalize(_end(track), -17.0)


def _braking_ticks(track):
    # five ticks with growing gaps (0, 30, 70, 120, 180 ms), getting quieter
    for k, t in enumerate((0, 30, 70, 120, 180)):
        _place_at(track, _tick(21 + k, 2500, 1.0 - 0.1 * k), t)
    return track


def _k_sure():
    track = _braking_ticks(_silence(320))
    # Snap at 300 ms (together with the inner ring): dark click (420 Hz sine plus noise click)
    # with a short bright 1175 Hz tail; the sound ends at 320 ms and stays quieter than the
    # first tick (peak within the first 80 ms)
    dark = envelope(sine(420, 16), 1, 14, "exp") * 0.45
    click = lowpass(noise(4, 31), 3000) * 0.25
    click = envelope(np.concatenate([click, _silence(2)]), 0.5, 5, "exp")
    bright = envelope(sine(1175, 15) + 0.15 * sine(2350, 15), 2, 12, "exp") * 0.25
    _place_at(track, mix(dark, click), 300)
    _place_at(track, bright, 302)
    return normalize(_end(track, 5), -15.0)


def _k_unsure():
    track = _braking_ticks(_silence(380))
    # two soft knocks, 300 Hz, 40 ms each, 90 ms apart (end of the swing at 240 and 330 ms)
    knock = envelope(sine(300, 40) + 0.2 * sine(600, 40), 6, 30, "cos") * 0.7
    _place_at(track, knock, 240)
    _place_at(track, knock * 0.8, 330)
    return normalize(_end(track, 5), -16.0)


def _k_ready():
    # Bell tone 1175 Hz, 220 ms, plus overtones
    x = sine(1175, 220) + 0.35 * sine(2350, 220) + 0.12 * sine(3525, 220)
    x = envelope(x, 5, 210, "exp")
    return normalize(np.concatenate([x, _silence(4)]), -16.0)


def _k_none():
    track = _silence(200)
    for k, t in enumerate((0, 40, 80)):
        _place_at(track, _tick(41 + k, 2500, 0.9), t)
    hollow = envelope(sine(250, 50) + 0.3 * sine(500, 50), 3, 44, "exp")
    _place_at(track, hollow, 140)
    return normalize(_end(track), -17.0)


def _k_open():
    track = _silence(80)
    _place_at(track, _tick(51, 1700, 0.9), 0)
    _place_at(track, _tick(52, 2200, 0.8), 50)
    return normalize(_end(track), -18.0)


def _k_close():
    track = _silence(80)
    _place_at(track, _tick(53, 2200, 0.9), 0)
    _place_at(track, _tick(54, 1700, 0.8), 50)
    return normalize(_end(track), -18.0)


def _k_switch():
    track = _silence(120)
    _place_at(track, _tick(55, 2500, 0.9), 0)
    snap = mix(envelope(sine(420, 25), 1, 22, "exp"), envelope(np.concatenate([lowpass(noise(3, 56), 3000), _silence(2)]), 0.5, 4, "exp") * 0.5)
    _place_at(track, snap, 70)
    return normalize(_end(track), -18.0)


SOUNDS = {"scan": _k_scan, "sure": _k_sure, "unsure": _k_unsure, "ready": _k_ready,
           "none": _k_none, "open": _k_open, "close": _k_close, "switch": _k_switch}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def _rgb(h):
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _bgr(h):
    r, g, b = _rgb(h)
    return float(b), float(g), float(r)


def _hex(r, g, b):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in (r, g, b))


def _mix(a, b, f):
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return _hex(ra + (rb - ra) * f, ga + (gb - ga) * f, ba + (bb - ba) * f)


def _ppm_bgr(bgr):
    rgb = np.ascontiguousarray(bgr[:, :, ::-1].clip(0, 255).astype(np.uint8))
    return b"P6 %d %d 255\n" % (rgb.shape[1], rgb.shape[0]) + rgb.tobytes()


def _cell(grid):
    try:
        parts = grid.split("-")
        col = ord(parts[0].strip().upper()[0]) - 65
        row = int(parts[1]) - 1
        if 0 <= col < 26 and 0 <= row < 26:
            return col, row
    except Exception:
        pass
    return None


def _pol(cx, cy, r, theta):
    """theta in degrees, clockwise from 12 o'clock."""
    a = math.radians(theta)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def _spaced(text, limit=22):
    """Letter-spaced: spaces between the characters, only if the text is short enough."""
    if len(text) > limit:
        return text
    return " ".join(text)


def _norm(x):
    return x % 360.0


def _hermite(a0, v0, delta, T, t):
    """Cubic braking curve: start speed v0 (degrees/ms), ends at zero speed."""
    s = max(0.0, min(1.0, t / T))
    return a0 + v0 * T * (s ** 3 - 2 * s * s + s) + delta * (3 * s * s - 2 * s ** 3)


def _brake_distance(a0, v0, target, T):
    """Signed travel from a0 to target, at least |v0|*T/3, congruent mod 360."""
    m = abs(v0) * T / 3.0
    if v0 >= 0:
        d = (target - a0 - m) % 360.0 + m
    else:
        d = -((a0 - target - m) % 360.0 + m)
    return d


def _smooth(p):
    p = max(0.0, min(1.0, p))
    return 0.5 - 0.5 * math.cos(math.pi * p)


def _ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def _no_focus(sma, obj, window):
    try:
        sma.no_focus(window)
    except AttributeError:
        sma.Overlay._no_focus(obj)


# ----------------------------------------------------------------------------
# Images (numpy/cv2, computed once)
# ----------------------------------------------------------------------------
def _dial_bgr(s):
    """Base image of the dial (opaque, BGR float) at scale s. Square, centred."""
    S = int(round(2 * R_A * s)) + 2
    c = S / 2.0
    img = np.zeros((S, S, 3), np.float32)
    img[:, :] = _bgr(BLACK)
    ys, xs = np.mgrid[0:S, 0:S].astype(np.float32)
    r = np.sqrt((xs - c + 0.5) ** 2 + (ys - c + 0.5) ** 2) / s

    def band(r0, r1, shade, gloss=0.0):
        m = np.clip(r1 + 0.5 / s - r, 0, 1) * np.clip(r - r0 + 0.5 / s, 0, 1)
        f = np.array(_bgr(shade), np.float32)
        if gloss:
            # slight light from the top left
            light = 1.0 + gloss * ((c - xs) + (c - ys)) / (2.0 * S)
            col = f[None, None, :] * light[:, :, None]
        else:
            col = f[None, None, :]
        img[:] = img * (1 - m[:, :, None]) + col * m[:, :, None]

    band(R_T, R_A, "#19181b", 0.5)          # letter ring
    band(R_TS, R_T, "#101012")              # tick marks
    band(R_I, R_TS, "#17161a", 0.5)         # number ring
    band(R_B, R_I, "#0f0f11")               # bezel
    band(0, R_B, SURFACE)                   # centre
    # Guilloche on the bezel: fine rings
    guilloche = _bgr("#141315")
    for k in range(int(R_B) + 3, int(R_I) - 1, 3):
        cv2.circle(img, (int(c), int(c)), int(round(k * s)), guilloche, 1, cv2.LINE_AA)
    gold_dark = _bgr(GOLD_D)
    for rr, thickness in ((R_A - 1, 2), (R_T, 1), (R_TS, 1), (R_I, 1), (R_B + 2, 1), (R_I - 2, 1)):
        cv2.circle(img, (int(c), int(c)), int(round(rr * s)), gold_dark, thickness, cv2.LINE_AA)
    # 104 fine tick marks between the rings, every fourth one longer
    for k in range(104):
        th = k * 360.0 / 104
        r0 = (R_TS + (0.5 if k % 4 == 0 else 2.5)) * s
        r1 = (R_T - 0.5) * s
        x0, y0 = _pol(c, c, r0, th)
        x1, y1 = _pol(c, c, r1, th)
        cv2.line(img, (int(round(x0 * 4)), int(round(y0 * 4))), (int(round(x1 * 4)), int(round(y1 * 4))),
                 gold_dark if k % 4 == 0 else _bgr("#4a4130"), 1, cv2.LINE_AA, shift=2)
    # four marks on the bezel
    for th in (0, 90, 180, 270):
        x0, y0 = _pol(c, c, (R_I - 8) * s, th)
        x1, y1 = _pol(c, c, (R_I - 3) * s, th)
        cv2.line(img, (int(round(x0)), int(round(y0))), (int(round(x1)), int(round(y1))), gold_dark, 1, cv2.LINE_AA)
    return img


def _inset_round(base, content, radius, ring=True, soft=0.0):
    """Insert content (square, BGR float) as a circle into the centre of base.
    soft > 0: soft edge of this width (px), entirely inside the radius."""
    out = base.copy()
    S = base.shape[0]
    n = content.shape[0]
    o = (S - n) // 2
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
    c = n / 2.0
    r = np.sqrt((xs - c + 0.5) ** 2 + (ys - c + 0.5) ** 2)
    if soft > 0:
        m = np.clip((radius - r) / soft, 0, 1)
        m = (m * m * (3 - 2 * m))[:, :, None]
    else:
        m = np.clip(radius + 0.5 - r, 0, 1)[:, :, None]
    out[o:o + n, o:o + n] = out[o:o + n, o:o + n] * (1 - m) + content * m
    if ring:
        cv2.circle(out, (int(S / 2), int(S / 2)), int(round(radius)), _bgr(GOLD_D), 1, cv2.LINE_AA)
    return out


def _island_round(thumb, radius):
    """The thumbnail fills the circle (no visible rectangle), smoothly scaled, slightly
    desaturated with a gold sheen and brightened by 15 %."""
    n = int(2 * radius) + 2
    rgb = np.asarray(thumb, np.uint8)
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        rgb = np.zeros((95, 130, 3), np.uint8)
    h, w = rgb.shape[:2]
    k = float(n) / min(w, h)                 # cover: the short side fills the circle
    bw, bh = max(n, int(round(w * k))), max(n, int(round(h * k)))
    big = cv2.resize(rgb, (bw, bh), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    x0, y0 = (bw - n) // 2, (bh - n) // 2
    field = cv2.GaussianBlur(big[y0:y0 + n, x0:x0 + n], (3, 3), 0.6)
    lum = (0.299 * field[:, :, 0] + 0.587 * field[:, :, 1] + 0.114 * field[:, :, 2]) / 255.0
    gray = lum[:, :, None] * 255.0
    desat = field * 0.55 + gray * 0.45
    # Gold tint: black -> gold -> ivory along the brightness
    s0, g1, e2 = (np.array(_rgb(x), np.float32) for x in (BLACK, GOLD, IVORY))
    l = lum[:, :, None]
    tint = np.where(l < 0.6, s0 + (g1 - s0) * (l / 0.6), g1 + (e2 - g1) * ((l - 0.6) / 0.4))
    out = desat * 0.5 + tint * 0.5
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
    c = n / 2.0
    d = ((xs - c) + (ys - c)) / (2.0 * radius)
    sheen = np.exp(-((d + 0.45) / 0.22) ** 2) * 0.16
    out = out + sheen[:, :, None] * (g1 - out) * 1.0
    out = out * 1.15                         # 15 % brighter
    rr = np.sqrt((xs - c) ** 2 + (ys - c) ** 2) / radius
    vig = 1.0 - 0.30 * np.clip((rr - 0.70) / 0.30, 0, 1) ** 2
    out = np.clip(out * vig[:, :, None], 0, 255)
    return out[:, :, ::-1].copy()            # BGR


def _wrap(text, pt, face, free):
    """At most two lines with our own line break (not via width=, so the line count is known).
    Returns (text, lines)."""
    if _text_width(text, pt, face) <= free or " " not in text:
        return text, 1
    words = text.split(" ")
    best = None
    for k in range(len(words) - 1, 0, -1):      # fit as much as possible into the first line
        a, b = " ".join(words[:k]), " ".join(words[k:])
        w = max(_text_width(a, pt, face), _text_width(b, pt, face))
        if w <= free:
            return a + "\n" + b, 2
        if best is None or w < best[0]:
            best = (w, a, b)
    return best[1] + "\n" + best[2], 2


def _fitted(text, pt, face, free):
    """Shorten like _short until the text fits into free (ellipsis dot as in the program)."""
    n = len(text)
    while n > 4 and _text_width(text if n == len(text) else text[:n - 1] + ".", pt, face) > free:
        n -= 1
    return text if n == len(text) else text[:n - 1].rstrip() + "."


def _text_width(text, pt, face="seg"):
    """Rough text width in px (Tk points at 96 dpi), slightly generous for the wider Windows fonts.
    Text is not measured through Tk here, so callers keep a safety margin."""
    em = pt * 96.0 / 72.0
    # average character widths of the metric-compatible fallback fonts (Arial metrics; Segoe UI runs narrower)
    f = {"seg": (0.68, 0.49), "seg_b": (0.69, 0.54), "geo_b": (0.78, 0.60), "bahn_b": (0.69, 0.54),
         "bahn": (0.68, 0.49)}[face]
    n = 0.0
    for ch in text:
        if ch == " ":
            n += 0.28
        elif ch in ".,:;'!|-":
            n += 0.30
        elif ch.isdigit():
            n += 0.56
        elif ch.isupper():
            n += f[0]
        else:
            n += f[1]
    return em * n * 1.03


def setup(sma):
    tr = sma.tr
    _short = sma._short
    INFO = sma.INFO

    def shade_for(color):
        """Map program colours to the palette: AMBER -> amber, RED -> pointer red, otherwise gold."""
        c = (color or "").lower()
        if c == str(sma.AMBER).lower():
            return AMBER_TONE
        if c == str(sma.RED).lower():
            return POINTER_RED
        return GOLD

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    # ------------------------------------------------------------------------
    # The dial: ring lettering, window, pointer (Tk items above the base image)
    # ------------------------------------------------------------------------
    class Dial:
        def __init__(self, cv, cx, cy, s, base_image):
            self.cv, self.cx, self.cy, self.s = cv, cx, cy, s
            self.base_obj = None
            self.letters, self.numbers = [], []
            self.angle_out = self.angle_in = None
            font_letters = max(9, int(round(11 * s)))
            font_numbers = max(8, int(round(10 * s)))
            for k in range(26):
                self.letters.append(cv.create_text(cx, cy, text=chr(65 + k), fill=GOLD, font=(FONT_BAHN, font_letters, "bold")))
            for k in range(26):
                self.numbers.append(cv.create_text(cx, cy, text=str(k + 1), fill=IVORY, font=(FONT_BAHN, font_numbers)))
            self.window = cv.create_polygon(*self._window_points(), fill="", outline=GOLD, width=2)
            ptr_y0 = cy - R_A * s - 16 * s
            ptr_y1 = cy - R_A * s - 2
            self.pointer_points = (cx - 8 * s, ptr_y0, cx + 8 * s, ptr_y0, cx, ptr_y1)
            self.pointer = cv.create_polygon(*self.pointer_points, fill=POINTER_RED, outline=BLACK, width=1)

        def _window_points(self, extra=0.0):
            s, cx, cy = self.s, self.cx, self.cy
            h = WINDOW_HALF + extra * 0.4
            pts = []
            for r, th in ((R_A - 2 + extra, -h), (R_A - 2 + extra, h), (R_I + 2 - extra, h), (R_I + 2 - extra, -h)):
                x, y = _pol(cx, cy, r * s, th)
                pts += [x, y]
            return pts

        def set_angles(self, angle_out, angle_in):
            # snapped to 1 degree: same step = no canvas call
            # (Windows draws rotated text slowly)
            c, s = self.cv, self.s
            angle_out = float(round(angle_out))
            angle_in = float(round(angle_in))
            if self.angle_out is None or angle_out != self.angle_out:
                self.angle_out = angle_out
                for k, t in enumerate(self.letters):
                    th = angle_out + k * STEP
                    x, y = _pol(self.cx, self.cy, R_LT * s, th)
                    c.coords(t, x, y)
                    c.itemconfig(t, angle=round((-th) % 360.0, 1))
            if self.angle_in is None or angle_in != self.angle_in:
                self.angle_in = angle_in
                for k, t in enumerate(self.numbers):
                    th = angle_in + k * STEP
                    x, y = _pol(self.cx, self.cy, R_NUM * s, th)
                    c.coords(t, x, y)
                    c.itemconfig(t, angle=round((-th) % 360.0, 1))

        def window_style(self, shade, stroke=2, dashed=False, extra=0.0):
            self.cv.coords(self.window, *self._window_points(extra))
            if dashed:
                self.cv.itemconfig(self.window, outline=shade, width=stroke, dash=(5, 3))
            else:
                self.cv.itemconfig(self.window, outline=shade, width=stroke, dash="")

        def pointer_dy(self, dy):
            p = list(self.pointer_points)
            p[1] += dy
            p[3] += dy
            p[5] += dy
            self.cv.coords(self.pointer, *p)

        def pointer_angle(self, th):
            """Put the pointer at angle th (degrees from 12 o'clock) around the dial (jumps between marks)."""
            s, cx, cy = self.s, self.cx, self.cy
            ra, ri = R_A * s + 16 * s, R_A * s + 2
            x0, y0 = _pol(cx, cy, ra, th - 3.1)
            x1, y1 = _pol(cx, cy, ra, th + 3.1)
            x2, y2 = _pol(cx, cy, ri, th)
            self.cv.coords(self.pointer, x0, y0, x1, y1, x2, y2)

        def raise_top(self):
            self.cv.tag_raise(self.window)
            self.cv.tag_raise(self.pointer)

    def target_outer(col):
        return _norm(-col * STEP)

    def target_inner(row):
        return _norm(-row * STEP)

    def draw_grid(cv, x0, y0, z):
        """World map 26 x 26 in Tk: surface, lines every 5 cells (13 items)."""
        G = 26 * z
        cv.create_rectangle(x0, y0, x0 + G, y0 + G, fill=SURFACE, outline=LINE)
        for k in range(5, 26, 5):
            cv.create_line(x0 + k * z, y0 + 1, x0 + k * z, y0 + G, fill="#222226")
            cv.create_line(x0 + 1, y0 + k * z, x0 + G, y0 + k * z, fill="#222226")

    def frame_polygon(cv, w, h, b=BEVEL):
        cv.create_polygon(b, 0, w - 1 - b, 0, w - 1, b, w - 1, h - 1 - b, w - 1 - b, h - 1, b, h - 1,
                          0, h - 1 - b, 0, b, fill=BLACK, outline=BLACK, width=1)
        d = 4
        e = b + 2
        cv.create_polygon(e, d, w - 1 - e, d, w - 1 - d, e, w - 1 - d, h - 1 - e, w - 1 - e, h - 1 - d,
                          e, h - 1 - d, d, h - 1 - e, d, e, fill="", outline=LINE, width=1)

    # ------------------------------------------------------------------------
    # Overlay
    # ------------------------------------------------------------------------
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
            r.configure(bg=KEY)
            self.place(mon, "r")
            self.cv = tk.Canvas(r, width=W, height=H0, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(r)
            self.hide_job = None
            self.pulse_job = None
            self.img = None
            self.map_box = None
            # Ring angles (degrees, clockwise); kept across views
            self.angle_out, self.angle_in = 0.0, 0.0
            self.base = None               # dial: computed on first show and kept
            self.base_photo = None
            self.center_photo = None
            r.withdraw()
            r.update_idletasks()
            _no_focus(sma, self, r)

        # --- Window -----------------------------------------------------------
        def place(self, mon, side="r"):
            self.spot = (mon, side)
            x = mon["left"] + (mon["width"] - W - 24 if side == "r" else 24)
            self.root.geometry("%dx%d+%d+%d" % (W, self.h, x, mon["top"] + 24))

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

        def _show(self, seconds=sma.OVERLAY_SECONDS):
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            _no_focus(sma, self, self.root)
            self.visible = True
            if seconds is not None:
                self.hide_job = self.root.after(int(seconds * 1000), self.hide)

        def _base(self, h):
            """Clear the canvas, draw frame and dial. Returns the size of the dial image."""
            c = self.cv
            self._resize(h)
            c.delete("all")
            frame_polygon(c, W, h)
            if self.base is None:
                self.base = _dial_bgr(1.0)
                self.base_photo = self.tk.PhotoImage(data=_ppm_bgr(self.base), format="PPM")
            S = self.base.shape[0]
            c.create_image(CX - S // 2, CY - S // 2, anchor="nw", image=self.base_photo)
            self.center_obj = None
            return S

        def _center(self, content_bgr, radius, ring=True, soft=0.0):
            """Put an image into the dial centre (crop of the base image, opaque)."""
            S = self.base.shape[0]
            n = int(2 * radius) + 2
            o = (S - n) // 2
            crop = self.base[o:o + n, o:o + n]
            frame = _inset_round(crop, content_bgr, radius, ring, soft)
            self.center_photo = self.tk.PhotoImage(data=_ppm_bgr(frame), format="PPM")
            self.center_obj = self.cv.create_image(CX - S // 2 + o, CY - S // 2 + o, anchor="nw",
                                                  image=self.center_photo)

        def _dial(self):
            dial = Dial(self.cv, CX, CY, 1.0, self.base_photo)
            dial.set_angles(self.angle_out, self.angle_in)
            return dial

        def _turn(self, dial, angle_out, angle_in):
            self.angle_out, self.angle_in = _norm(angle_out), _norm(angle_in)
            dial.set_angles(self.angle_out, self.angle_in)

        # --- Views ------------------------------------------------------------
        def hide(self):
            self._stop()
            was_visible = self.visible
            self.visible = False
            self.view = None
            self.root.withdraw()
            if was_visible:
                self._play("close")

        def show_scanning(self):
            self._stop()
            self.view = "scanning"
            c = self.cv
            self._base(H0)
            dial = self._dial()
            c.create_text(TX, 150, anchor="w", text=_spaced("SCANNING"), fill=GOLD, font=(FONT_BAHN, 22, "bold"))
            c.create_text(TX, 184, anchor="w", text=_spaced("MAP ANALYZER"), fill=GOLD_M, font=(FONT_UI, 8))
            dots = [c.create_rectangle(TX + k * 14, 206, TX + k * 14 + 6, 210, fill=LINE, outline="")
                      for k in range(5)]
            angle_out0, angle_in0 = self.angle_out, self.angle_in
            phase = [-1]

            def frame(t):
                self._turn(dial, angle_out0 + V_OUTER * t, angle_in0 + V_INNER * t)
                k = int(t // 120) % 5
                if k != phase[0]:
                    phase[0] = k
                    for j, p in enumerate(dots):
                        c.itemconfig(p, fill=GOLD if j == k else LINE)
                return True
            self._show(None)
            self.chain.start(16, frame)
            self._play("scan")

        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            self._stop()
            self.view = "message"
            c = self.cv
            shade = shade_for(color)
            self._base(H0)
            # Centre: one symbol per kind (question mark = nothing found)
            if kind == "switch":
                for sx in (-1, 1):
                    x = CX + sx * 22
                    c.create_polygon(x, CY - 14, x + sx * 16, CY, x, CY + 14, fill=shade, outline=BLACK)
            else:
                c.create_text(CX, CY, text="?" if kind == "none" else "!", fill=shade, font=(FONT_GEORGIA, 40, "bold"))
            dial = self._dial()
            dial.window_style(shade, 2, dashed=(kind == "none"))
            marks = (-24.0, 24.0)
            if kind == "switch":
                # two marks on the rim for the monitors; the pointer jumps from one to the other
                for k, th in enumerate(marks):
                    x0, y0 = _pol(CX, CY, R_A + 3, th)
                    x1, y1 = _pol(CX, CY, R_A + 11, th)
                    c.create_line(x0, y0, x1, y1, fill=GOLD, width=2)
                    xt, yt = _pol(CX, CY, R_A + 22, th + (-7.0 if k == 0 else 7.0))
                    c.create_text(xt, yt, text=str(k + 1), fill=GOLD_M, font=(FONT_BAHN, 9, "bold"))
                dial.pointer_angle(marks[0])
                dial.raise_top()
            if ms is not None:
                c.create_text(24, FOOTER_Y, anchor="w", text="%d ms" % ms, fill=GOLD_M, font=(FONT_UI, 8))
            c.create_text(TX, 160, anchor="sw", text=head, fill=shade, font=(FONT_GEORGIA, 17, "bold"), width=W - TX - 34)
            c.create_line(TX, 172, TX + 60, 172, fill=GOLD_D, width=1)
            c.create_text(TX, 184, anchor="nw", text=sub, fill=IVORY, font=(FONT_UI, 10),
                          width=W - TX - 40)
            # Move the start to the nearest detent so the window frames cleanly at the end
            angle_out0, angle_in0 = self.angle_out, self.angle_in
            snap_out = round(angle_out0 / STEP) * STEP - angle_out0
            snap_in = round(angle_in0 / STEP) * STEP - angle_in0

            def frame(t):
                if kind == "none":
                    k = _ease_out(t / 120.0)
                    angle_out0_, angle_in0_ = angle_out0 + snap_out * k, angle_in0 + snap_in * k
                    # three detent steps of the outer ring (with the three ticks), then nothing
                    n = sum(1 for z in (0, 40, 80) if t >= z)
                    steps = sum(_ease_out((t - z) / 30.0) for z in (0, 40, 80) if t >= z)
                    self._turn(dial, angle_out0_ + STEP * steps, angle_in0_)
                    return t < 140 or n < 3
                if kind == "switch":
                    # one tick, one detent step of both rings; the pointer jumps with the snap click (70 ms)
                    p = _ease_out(t / 70.0)
                    self._turn(dial, angle_out0 + (snap_out + STEP) * p, angle_in0 + (snap_in - STEP) * p)
                    if t >= 70:
                        q = _ease_out((t - 70) / 50.0)
                        dial.pointer_angle(marks[0] + (marks[1] - marks[0]) * q)
                    return t < 130
                if snap_out or snap_in:
                    p = _ease_out(t / 120.0)
                    self._turn(dial, angle_out0 + snap_out * p, angle_in0 + snap_in * p)
                    return t < 130
                return False
            self._show(seconds)
            self.chain.start(16, frame)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name:
                self._play(sound_name)

        def _world_map(self, cell, sure, accent):
            """World map at the bottom right: axes A F K P U Z / 1 6 11 16 21 26, the cell's row and
            column as bands, the cell's axis values highlighted (letter below, number on the right),
            marker from 0 ms, coordinate as small text next to the marker. Returns (marker, ring)
            for the accent animation."""
            c = self.cv
            G = 26 * MZ
            self.map_box = (MX, MY, MX + G, MY + G)
            c.create_rectangle(MX, MY, MX + G, MY + G, fill=SURFACE, outline=LINE)
            band = "#2c2718" if sure else "#33240f"
            if cell:
                col, row = cell
                c.create_rectangle(MX + col * MZ, MY + 1, MX + col * MZ + MZ, MY + G, fill=band, outline="")
                c.create_rectangle(MX + 1, MY + row * MZ, MX + G, MY + row * MZ + MZ, fill=band, outline="")
            for k in range(5, 26, 5):
                c.create_line(MX + k * MZ, MY + 1, MX + k * MZ, MY + G, fill="#222226")
                c.create_line(MX + 1, MY + k * MZ, MX + G, MY + k * MZ, fill="#222226")
            # Axes: letters on top, numbers on the right (the column needs the space on the left). The
            # number of the hit row is highlighted in the same row; default numbers closer than 4 rows
            # (20 px) to it are skipped, otherwise the texts would touch.
            hit_row = cell[1] if cell else None
            for k in range(0, 26, 5):
                c.create_text(MX + k * MZ + MZ / 2.0, MY - 13, text=chr(65 + k), fill=GOLD_M,
                              font=(FONT_UI, 8))
                if hit_row is None or abs(k - hit_row) >= 4:
                    c.create_text(MX + G + 7, MY + k * MZ + MZ / 2.0, anchor="w", text=str(k + 1), fill=GOLD_M,
                                  font=(FONT_UI, 8))
            marker = ring = None
            if not cell:
                return marker, ring
            col, row = cell
            mx = MX + col * MZ + MZ / 2.0
            my = MY + row * MZ + MZ / 2.0
            # The cell's axis values again, highlighted: letter below the map, number on the right in its row
            c.create_text(mx, MY + G + 13, text=chr(65 + col), fill=accent, font=(FONT_BAHN, 9, "bold"))
            c.create_text(MX + G + 7, my, anchor="w", text=str(row + 1), fill=accent, font=(FONT_BAHN, 9, "bold"))
            # Marker from 0 ms
            if sure:
                marker = c.create_oval(mx - 3.5, my - 3.5, mx + 3.5, my + 3.5, fill=GOLD, outline=BLACK)
            else:
                marker = c.create_oval(mx - 3.5, my - 3.5, mx + 3.5, my + 3.5, fill="", outline=AMBER_TONE, width=2)
            # Coordinate as small text on a plate next to the marker, inside the map
            txt = "%s-%d" % (chr(65 + col), row + 1) + ("" if sure else " ?")
            bw = _text_width(txt, 9, "bahn_b") + 11
            if mx + 11 + bw <= MX + G - 2:
                x0 = mx + 11
            else:
                x0 = mx - 11 - bw
            y0 = min(max(my - 8, MY + 2), MY + G - 18)
            c.create_rectangle(x0, y0, x0 + bw, y0 + 16, fill=BLACK, outline="")
            c.create_text(x0 + 4, y0 + 8, anchor="w", text=txt, fill=accent, font=(FONT_BAHN, 9, "bold"))
            ring = c.create_oval(mx - 7, my - 7, mx + 7, my + 7, outline=POINTER_RED, width=2, state="hidden")
            c.tag_raise(marker)
            return marker, ring

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None):
            self._stop()
            self.view = "result"
            c = self.cv
            inl, name = res[0]
            second = res[1] if len(res) > 1 and res[1] else (0, "-")
            grid, region = INFO.get(name, ("?", "?"))
            cell = _cell(grid)
            has_strip = bool(history) and len(history) > 1
            h = HL if has_strip else H0
            accent = GOLD if sure else AMBER_TONE
            self._base(h)
            try:
                self._center(_island_round(thumb, R_B), R_B, soft=6.0)
            except Exception:
                self._center(np.zeros((2 * R_B + 2, 2 * R_B + 2, 3), np.float32) + _bgr(SURFACE), R_B)
            dial = self._dial()
            if not sure or not cell:
                dial.window_style(AMBER_TONE, 3, dashed=True)
            ray = c.create_line(CX, CY, CX, CY - R_I - 2, fill=accent, width=1, state="hidden")
            dial.raise_top()

            # --- right: readable at once, top to bottom with fixed gaps (10 px between blocks)
            column = W - 20 - TX                       # 240 px
            free = int(column * 0.88)                  # 12 % safety margin
            status = tr("sure") if sure else tr("unsure")
            status, lines = _wrap(status, 8, "seg", free)
            c.create_text(TX, 14, anchor="nw", text=status, fill=accent, font=(FONT_UI, 8))
            y = 14 + 15 * lines + 6
            label = name if sure else name + " ?"
            if _text_width(label, 20, "geo_b") <= free:
                name_pt, name_lines = 20, 1
            elif _text_width(label, 17, "geo_b") <= free:
                name_pt, name_lines = 17, 1
            else:
                # the name stays one text item; Tk wraps it within free
                name_pt = 15
                name_lines = 1 if _text_width(label, 15, "geo_b") <= free else 2
                if _text_width(label, 15, "geo_b") > 1.8 * free:
                    # real island names never need more than two lines; otherwise cut hard to two lines
                    label = _fitted(label, 15, "geo_b", 1.8 * free)
            lh = int(name_pt * 96 / 72.0 * 1.2)
            c.create_text(TX, y, anchor="nw", text=label, fill=IVORY, font=(FONT_GEORGIA, name_pt, "bold"), width=free)
            y += lh * name_lines + 2
            # Space check: if the column (feature bars) ends closer than 22 px to the map labels, the
            # runner-up island moves down to the left of the map when unsure
            second_on_top = not sure and y + 20 + 66 + 28 + 19 + 10 <= MY - 13 - 7 - 6
            if second_on_top:
                # Unsure: the runner-up island as its own line right below the name
                second_txt = "%s  %s" % (tr("second"), second[1])
                second_pt = 10 if _text_width(second_txt, 10) <= free else 9
                c.create_text(TX, y, anchor="nw", text=_fitted(second_txt, second_pt, "seg", free), fill=AMBER_TONE,
                              font=(FONT_UI, second_pt))
                y += 18 + 2
            coord = grid if sure else grid + " ?"
            c.create_text(TX - 3, y, anchor="nw", text=coord, fill=accent, font=(FONT_BAHN, 44, "bold"))
            y += 66
            # Region right below the coordinate (no REGION label: leaves room for the map)
            c.create_text(TX, y, anchor="nw", text=_short(region, 28), fill=IVORY, font=(FONT_UI, 10))
            y += 18 + 10
            # Features: label, below it 15 bars by strength (full at 150) and the number at the end
            c.create_text(TX, y, anchor="nw", text=_fitted(tr("features", n="").strip(), 8, "seg", free),
                          fill=GOLD_M, font=(FONT_UI, 8))
            y += 19
            c.create_text(TX + 15 * 7 + 6, y + 5, anchor="w", text=str(inl), fill=IVORY,
                          font=(FONT_UI, 9, "bold"))
            filled = int(round(15 * min(1.0, inl / 150.0)))
            for k in range(15):
                x = TX + k * 7
                if k < filled:
                    c.create_rectangle(x, y, x + 3, y + 10, fill=accent, outline="")
                else:
                    c.create_rectangle(x, y, x + 3, y + 10, fill="", outline=LINE)
            # --- bottom left next to the map: runner-up island (when sure) and frame count
            left_x = TX
            left_w = MX - 6 - left_x                            # up to 6 px before the map
            left_free = int(left_w * 0.88)
            y_left = MY - 14
            if not second_on_top:
                second_free = int(left_w * 0.88)
                second_text, second_lines = _wrap(tr("second"), 8, "seg", second_free)
                second_text = "\n".join(_fitted(z, 8, "seg", second_free) for z in second_text.split("\n"))
                c.create_text(left_x, y_left, anchor="nw", text=second_text, fill=GOLD_M if sure else AMBER_TONE,
                              font=(FONT_UI, 8))
                y_left += 15 * second_lines + 3
                c.create_text(left_x, y_left, anchor="nw", text=_fitted(second[1], 9, "seg", left_free), fill=IVORY,
                              font=(FONT_UI, 9))
                y_left += 18
                c.create_text(left_x, y_left, anchor="nw", text=_fitted(tr("n_features", n=second[0]), 8, "seg", left_free),
                              fill=GOLD_M, font=(FONT_UI, 8))
                y_left += 15 + 10
            c.create_text(left_x, y_left, anchor="nw", text=_fitted(tr("frames"), 8, "seg", left_free), fill=GOLD_M,
                          font=(FONT_UI, 8))
            y_left += 17
            c.create_text(left_x, y_left, anchor="nw", text=str(frames), fill=IVORY, font=(FONT_UI, 9))
            # --- World map, marker from 0 ms
            marker, ring = self._world_map(cell, sure, accent)
            c.create_text(24, FOOTER_Y, anchor="w", text="%d ms" % ms, fill=GOLD_M, font=(FONT_UI, 8))
            c.create_text(W // 2 - 20, FOOTER_Y, text=tr("footer"), fill=GOLD_M, font=(FONT_UI, 8), width=W - 40)
            plates = self._strip(history) if has_strip else []

            # --- Ring timing: the outer ring stops at 220 ms, the inner one at 300 ms
            angle_out0, angle_in0 = self.angle_out, self.angle_in
            if cell:
                col, row = cell
                target_out, target_in = target_outer(col), target_inner(row)
            else:
                # Island without coordinate: no fake snap to A1, the rings stop at the next detent
                col, row = 0, 0
                target_out = round((angle_out0 + V_OUTER * 160 / 3.0 + STEP) / STEP) * STEP
                target_in = round((angle_in0 + V_INNER * 240 / 3.0 - STEP) / STEP) * STEP
            T_O, T_I = 220.0, 300.0
            dist_out = _brake_distance(angle_out0, V_OUTER, target_out + 4.0, T_O - 60)
            if sure:
                dist_in = _brake_distance(angle_in0, V_INNER, target_in - 4.0, T_I - 60)
            else:
                dist_in = _brake_distance(angle_in0, V_INNER, target_in - 12.0, 180.0)
            # Swing (unsure): offsets relative to the number; knocks in the sound at 240 and 330 ms
            swing = [(180.0, -12.0), (225.0, 12.0), (265.0, -6.0), (300.0, 6.0), (330.0, 3.0)]
            done = [False]

            def outer(t):
                if t < T_O - 60:
                    return _hermite(angle_out0, V_OUTER, dist_out, T_O - 60, t)
                return target_out + 4.0 * (1.0 - _smooth((t - (T_O - 60)) / 60.0))

            def inner(t):
                if sure:
                    if t < T_I - 60:
                        return _hermite(angle_in0, V_INNER, dist_in, T_I - 60, t)
                    return target_in - 4.0 * (1.0 - _smooth((t - (T_I - 60)) / 60.0))
                if t < 180:
                    return _hermite(angle_in0, V_INNER, dist_in, 180.0, t)
                for (t0, a0), (t1, a1) in zip(swing, swing[1:]):
                    if t < t1:
                        return target_in + a0 + (a1 - a0) * _smooth((t - t0) / (t1 - t0))
                return target_in + 3.0

            def frame(t):
                if not done[0]:
                    self._turn(dial, outer(t), inner(t))
                    if t >= 340:
                        done[0] = True
                        self._turn(dial, target_out, target_in + (0.0 if sure else 3.0))
                # Snap at 300: window flashes (2 -> 4 -> 2 px, 90 ms), pointer bobs
                if sure and cell:
                    if 300 <= t <= 390:
                        p = (t - 300) / 90.0
                        stroke = 2 + int(round(2 * math.sin(math.pi * p)))
                        dial.window_style(IVORY if p < 0.5 else GOLD, stroke, extra=1.5 * math.sin(math.pi * p))
                    elif t > 390 and not done_window[0]:
                        done_window[0] = True
                        dial.window_style(GOLD, 2)
                if 300 <= t <= 400:
                    dial.pointer_dy(3.0 * math.sin(math.pi * (t - 300) / 50.0) * (1 - (t - 300) / 100.0))
                elif t > 400 and not done_pointer[0]:
                    done_pointer[0] = True
                    dial.pointer_dy(0)
                # 300-400 ms accent (400 ms at most): red ring around the marker contracts,
                # ray from the centre to the window
                if 300 <= t < 400:
                    c.itemconfig(ray, state="normal")
                    if ring is not None:
                        p = _ease_out((t - 300) / 100.0)
                        r = 14 - 7 * p
                        mx = MX + col * MZ + MZ / 2.0
                        my = MY + row * MZ + MZ / 2.0
                        c.coords(ring, mx - r, my - r, mx + r, my + r)
                        c.itemconfig(ring, state="normal")
                elif t >= 400 and not done_accent[0]:
                    done_accent[0] = True
                    c.itemconfig(ray, state="hidden")
                    if ring is not None:
                        mx = MX + col * MZ + MZ / 2.0
                        my = MY + row * MZ + MZ / 2.0
                        c.coords(ring, mx - 7, my - 7, mx + 7, my + 7)
                        c.itemconfig(ring, state="normal")
                # Strip: plates drop in one after another from above (50 ms each, 6 px)
                for i, (tag, offset) in enumerate(plates):
                    t0 = i * 50
                    if t >= t0 and offset[0] is None:
                        offset[0] = -6.0
                        c.itemconfig(tag, state="normal")
                    if offset[0] is not None and offset[0] < 0:
                        want = -6.0 * (1.0 - _ease_out((t - t0) / 50.0))
                        want = 0.0 if t >= t0 + 50 else want
                        c.move(tag, 0, want - offset[0])
                        offset[0] = want
                return t < 420
            done_window, done_pointer, done_accent = [False], [False], [False]
            self._show(seconds)
            self.chain.start(16, frame)
            self._play("sure" if sure else "unsure")

        def _strip(self, history):
            """Five dark plates with a gold border below the result; they start hidden and
            6 px higher. The newest has a 2 px border, unsure ones a dashed amber border."""
            c = self.cv
            n = 5
            gap = 8
            w = (W - 32 - (n - 1) * gap) / float(n)
            y0, y1 = H0 + 4, H0 + 80
            b = 8
            out = []
            for i, e in enumerate(history[:5]):
                tag = "plakette%d" % i
                x0 = 16 + i * (w + gap)
                x1 = x0 + w
                certain = e.get("sure", True)
                acc = GOLD if certain else AMBER_TONE
                stroke = 2 if i == 0 else 1
                pts = (x0 + b, y0 - 6, x1 - b, y0 - 6, x1, y0 + b - 6, x1, y1 - b - 6, x1 - b, y1 - 6,
                       x0 + b, y1 - 6, x0, y1 - b - 6, x0, y0 + b - 6)
                if certain:
                    c.create_polygon(*pts, fill=SURFACE, outline=acc, width=stroke, tags=tag, state="hidden")
                else:
                    c.create_polygon(*pts, fill=SURFACE, outline=acc, width=stroke, tags=tag, state="hidden",
                                     dash=(4, 3))
                coord = e.get("grid", "?") + ("" if certain else " ?")
                # Coordinate and time share the line: if it gets tight, the coordinate goes one size smaller
                coord_pt = 14
                while coord_pt > 11 and _text_width(coord, coord_pt, "bahn_b") + 8 + _text_width(e.get("time", ""), 8) > (w - 19) * 0.88:
                    coord_pt -= 1
                c.create_text(x0 + 10, y0 + 2 + (14 - coord_pt), anchor="nw", text=coord, fill=acc,
                              font=(FONT_BAHN, coord_pt, "bold"), tags=tag, state="hidden")
                c.create_text(x1 - 9, y0 + 6, anchor="ne", text=e.get("time", ""), fill=GOLD_M,
                              font=(FONT_UI, 8), tags=tag, state="hidden")
                free = (w - 20) * 0.88
                nm = e.get("name", "")
                k = len(nm)
                while k > 6 and _text_width(_short(nm, k), 9, "seg_b") > free:
                    k -= 1
                c.create_text(x0 + 10, y0 + 32, anchor="nw", text=_short(nm, k), fill=IVORY,
                              font=(FONT_UI, 9, "bold"), tags=tag, state="hidden")
                rg = e.get("region", "")
                k = len(rg)
                while k > 6 and _text_width(_short(rg, k), 8) > free:
                    k -= 1
                c.create_text(x0 + 10, y0 + 51, anchor="nw", text=_short(rg, k), fill=GOLD_M,
                              font=(FONT_UI, 8), tags=tag, state="hidden")
                out.append((tag, [None]))
            return out

        def _menu_panel(self, menu, h):
            """F10 menu: two rows of three gold key plates (like the list's number plates), below them
            the status line behind a small dial with its window at 12 o'clock."""
            c = self.cv
            x_l, x_r = 24, W - 24
            y0 = H0 - 30
            c.create_line(x_l, y0, x_r, y0, fill=LINE)
            c.create_line(W // 2 - 30, y0, W // 2 + 30, y0, fill=GOLD_D)
            c.create_polygon(W // 2, y0 - 4, W // 2 + 4, y0, W // 2, y0 + 4, W // 2 - 4, y0, fill=GOLD, outline=BLACK)
            col = (x_r - x_l) / 3.0
            b = 4
            for i, (key, label) in enumerate(menu["keys"]):
                x = x_l + (i % 3) * col
                y = y0 + 22 + (i // 3) * 26
                kw = _text_width(key, 8, "bahn_b") + 12
                pp = (x + b, y - 9, x + kw - b, y - 9, x + kw, y - 9 + b, x + kw, y + 9 - b, x + kw - b, y + 9,
                      x + b, y + 9, x, y + 9 - b, x, y - 9 + b)
                c.create_polygon(*pp, fill=GOLD, outline=BLACK)
                c.create_text(x + kw / 2.0, y, text=key, fill=BLACK, font=(FONT_BAHN, 8, "bold"))
                c.create_text(x + kw + 7, y, anchor="w", text=_fitted(label, 9, "seg", (col - kw - 16) * 0.92),
                              fill=IVORY, font=(FONT_UI, 9))
            y1 = h - 40
            c.create_line(x_l, y1, x_r, y1, fill=LINE)
            ys = h - 22
            # a tiny dial: ring, window at 12 o'clock
            c.create_oval(x_l, ys - 7, x_l + 14, ys + 7, outline=GOLD_D, width=1)
            c.create_rectangle(x_l + 5, ys - 9, x_l + 9, ys - 3, outline=GOLD, fill=BLACK)
            vw = _text_width(menu["version"], 8, "seg")
            x = x_l + 24.0
            room = x_r - vw - 16 - x
            for i, (label, value) in enumerate(menu["status"]):
                if i:
                    c.create_polygon(x - 14, ys - 3, x - 11, ys, x - 14, ys + 3, x - 17, ys, fill=GOLD_D, outline="")
                lab = label.upper()
                lw = _text_width(lab, 8, "seg") + 6
                need = lw + _text_width(value, 9, "seg_b")
                if need > room:
                    value = _fitted(value, 9, "seg_b", max(0.0, room - lw))
                # label and value meet at a fixed gap, whatever the estimate says about the label
                c.create_text(x + lw - 6, ys, anchor="e", text=lab, fill=GOLD_M, font=(FONT_UI, 8))
                c.create_text(x + lw, ys, anchor="w", text=value, fill=IVORY, font=(FONT_UI, 9, "bold"))
                step = min(need, room) + 26
                x += step
                room -= step
            c.create_text(x_r, ys, anchor="e", text=menu["version"], fill=GOLD_M, font=(FONT_UI, 8))

        def show_history(self, history, seconds=None, menu=None):
            self._stop()
            self.view = "history"
            c = self.cv
            entries = list(history[:5])
            self._base(H0 + MENU_H if menu else H0)
            cell_px = 5
            c.create_oval(CX - 96, CY - 96, CX + 96, CY + 96, fill="#111113", outline=GOLD_D, width=1)
            ox = CX - 13 * cell_px
            oy = CY - 13 * cell_px
            draw_grid(c, ox, oy, cell_px)
            # Route on the map, oldest first; dots numbered like the list (1 = newest), unsure ones hollow
            dots = []
            for num, e in reversed(list(enumerate(entries, 1))):
                z = _cell(e.get("grid", ""))
                if z:
                    dots.append((ox + z[0] * cell_px + cell_px / 2.0, oy + z[1] * cell_px + cell_px / 2.0,
                                   e.get("sure", True), num))
            for (x0, y0, _, _), (x1, y1, _, _) in zip(dots, dots[1:]):
                c.create_line(x0, y0, x1, y1, fill=GOLD_D, width=2)
            taken = []
            num_labels = {}                     # cell -> (text item, text): several entries on one cell share a label
            for k, (x, y, certain, num) in enumerate(dots):
                newest = num == 1
                if newest:
                    c.create_oval(x - 6, y - 6, x + 6, y + 6, outline=POINTER_RED, width=2)
                if certain:
                    c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=GOLD, outline=BLACK)
                else:
                    c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=BLACK, outline=AMBER_TONE, width=2)
                # Number next to the dot: top right, otherwise top left, bottom right, bottom left
                if (x, y) in num_labels:
                    obj, txt = num_labels[(x, y)]
                    txt = str(num) + "," + txt
                    c.itemconfig(obj, text=txt)
                    num_labels[(x, y)] = (obj, txt)
                    continue
                candidates = [(x + dx, y + dy) for dx, dy in ((10, -8), (-10, -8), (10, 8), (-10, 8))]
                inside_ = [(u, v) for u, v in candidates
                          if ox + 4 < u < ox + 26 * cell_px - 4 and oy + 4 < v < oy + 26 * cell_px - 4]
                free_ = [(u, v) for u, v in inside_ if all(abs(u - a) > 12 or abs(v - b_) > 12 for a, b_ in taken)]
                bx, by = (free_ or inside_ or candidates)[0]
                bx = min(max(bx, ox + 5), ox + 26 * cell_px - 5)
                by = min(max(by, oy + 6), oy + 26 * cell_px - 6)
                taken.append((bx, by))
                obj = c.create_text(bx, by, text=str(num), fill=IVORY if certain else AMBER_TONE,
                                    font=(FONT_BAHN, 9, "bold"))
                num_labels[(x, y)] = (obj, str(num))
            dial = self._dial()
            # the list on the right, each row with a small number plate
            if entries:
                c.create_text(TX, 22, anchor="w", text=_spaced(tr("history_sub", n=len(entries)), 26), fill=GOLD,
                              font=(FONT_UI, 8), width=W - TX - 20)
            else:
                free = (W - 20 - TX) * 0.88
                head, lines = _wrap(tr("no_scan_yet"), 16, "geo_b", free)
                head = "\n".join(_fitted(z, 16, "geo_b", free) for z in head.split("\n"))
                c.create_text(TX, 150, anchor="sw", text=head, fill=AMBER_TONE, font=(FONT_GEORGIA, 16, "bold"))
                c.create_line(TX, 162, TX + 60, 162, fill=GOLD_D, width=1)
                c.create_text(TX, 174, anchor="nw", text=tr("no_scan_sub"), fill=IVORY, font=(FONT_UI, 10),
                              width=W - TX - 40)
            for i, e in enumerate(entries):
                y = 44 + i * 58
                certain = e.get("sure", True)
                acc = GOLD if certain else AMBER_TONE
                if i == 0:
                    c.create_line(TX, y + 50, W - 20, y + 50, fill=GOLD_D)
                else:
                    c.create_line(TX, y + 50, W - 20, y + 50, fill=LINE)
                b = 4
                px0, py0, px1, py1 = TX, y + 6, TX + 20, y + 26
                pp = (px0 + b, py0, px1 - b, py0, px1, py0 + b, px1, py1 - b, px1 - b, py1, px0 + b, py1,
                      px0, py1 - b, px0, py0 + b)
                if certain:
                    c.create_polygon(*pp, fill=acc, outline=IVORY if i == 0 else BLACK)
                else:
                    c.create_polygon(*pp, fill=acc, outline=IVORY if i == 0 else BLACK, dash=(3, 2))
                c.create_text((px0 + px1) / 2.0, (py0 + py1) / 2.0, text=str(i + 1), fill=BLACK,
                              font=(FONT_BAHN, 9, "bold"))
                label = e.get("name", "") + ("" if certain else " ?")
                coord_txt = e.get("grid", "") + ("" if certain else " ?")
                room = (W - 20 - _text_width(coord_txt, 13, "bahn_b") - 8) - (TX + 30)
                c.create_text(TX + 30, y + 13, anchor="w", text=_fitted(label, 10, "seg_b", room * 0.88),
                              fill=IVORY, font=(FONT_UI, 10, "bold"))
                c.create_text(TX + 30, y + 34, anchor="w", text=_short(e.get("region", ""), 20), fill=GOLD_M,
                              font=(FONT_UI, 8))
                c.create_text(W - 20, y + 13, anchor="e", text=e.get("grid", "") + ("" if certain else " ?"),
                              fill=acc, font=(FONT_BAHN, 13, "bold"))
                c.create_text(W - 20, y + 34, anchor="e", text=e.get("time", ""), fill=GOLD_M,
                              font=(FONT_UI, 8))
            if menu:
                self._menu_panel(menu, H0 + MENU_H)
            else:
                c.create_text(W // 2, FOOTER_Y, text=tr("history_footer"), fill=GOLD_M, font=(FONT_UI, 8),
                              width=W - 40)
            angle_out0, angle_in0 = self.angle_out, self.angle_in
            # a quarter turn, counter-rotating, stops at 600 ms; ends on a detent
            turn_out = round((angle_out0 + 90.0) / STEP) * STEP - angle_out0
            turn_in = round((angle_in0 - 90.0) / STEP) * STEP - angle_in0

            def frame(t):
                p = _smooth(t / 600.0)
                self._turn(dial, angle_out0 + turn_out * p, angle_in0 + turn_in * p)
                return t < 600
            self._show(seconds)
            self.chain.start(16, frame)
            self._play("open")

    # ------------------------------------------------------------------------
    # Intro
    # ------------------------------------------------------------------------
    class Splash:
        sound = None
        W, H = 760, 420
        CX, CY, S = 214, 210, 170.0 / 150.0
        T_SNAP = 360.0                       # ms from the first finish_loading until the snap

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.loaded = False
            self.done = False
            self.t_loaded = None
            self.status = tr("loading")
            self.shown = None
            self.last = {}                  # last written values (only pass changes on to Tk)
            self.win = tk.Toplevel(root)
            w = self.win
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.attributes("-transparentcolor", KEY)
            w.attributes("-alpha", 0.0)
            x = mon["left"] + (mon["width"] - self.W) // 2
            y = mon["top"] + (mon["height"] - self.H) // 2
            w.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
            w.configure(bg=KEY)
            self.cv = tk.Canvas(w, width=self.W, height=self.H, bg=KEY, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(w)
            self._build()
            self.root = w                    # for the fallback via sma.Overlay._no_focus
            _no_focus(sma, self, w)
            self.chain.start(16, self._frame)

        def _build(self):
            c = self.cv
            W, H = self.W, self.H
            frame_polygon(c, W, H)
            base = _dial_bgr(self.S)
            n = base.shape[0]
            self.base_img = self.tk.PhotoImage(data=_ppm_bgr(base), format="PPM")
            c.create_image(self.CX - n // 2, self.CY - n // 2, anchor="nw", image=self.base_img)
            # Progress: gold arc around the dial, grows clockwise
            rb = R_A * self.S + 10
            self.rb = rb
            c.create_oval(self.CX - rb, self.CY - rb, self.CX + rb, self.CY + rb, outline="#1c1b1e", width=3)
            self.arc = c.create_arc(self.CX - rb, self.CY - rb, self.CX + rb, self.CY + rb, start=90, extent=-1,
                                      style="arc", outline=GOLD, width=3)
            self.dial = Dial(c, self.CX, self.CY, self.S, self.base_img)
            self.angle_out, self.angle_in = 0.0, 0.0
            self.dial.set_angles(self.angle_out, self.angle_in)
            tx = 430
            # Georgia bold 24 so at least 24 px of margin remain on the right
            c.create_text(tx, 150, anchor="w", text="MAP ANALYZER", fill=IVORY, font=(FONT_GEORGIA, 24, "bold"))
            c.create_line(tx + 2, 176, tx + 70, 176, fill=GOLD_D, width=1)
            c.create_text(tx + 2, 194, anchor="w", text=_spaced(tr("subtitle"), 34), fill=GOLD_M,
                          font=(FONT_UI, 9), width=W - tx - 24)
            self.stat = c.create_text(tx + 2, 270, anchor="w", text=self.status, fill=GOLD_M,
                                      font=(FONT_UI, 10), width=W - tx - 24)
            self.keys_text = c.create_text(tx + 2, 298, anchor="w", text=tr("hotkeys_splash"), fill=GOLD,
                                        font=(FONT_UI, 9, "bold"), width=W - tx - 24, state="hidden")
            c.create_text(tx + 2, H - 22, anchor="w", text="v" + sma.APP_VERSION, fill=GOLD_M,
                          font=(FONT_UI, 8))
            c.create_text(W - 24, H - 22, anchor="e", text=_spaced("by FLUGZAHN"), fill=GOLD_SIG,
                          font=(FONT_UI, 8))

        def finish_loading(self, status):
            first = not self.loaded
            self.loaded = True
            self.status = status
            if first:
                self.t_loaded = None        # the next frame sets the time
                if self.sound:
                    self.sound.play("ready")

        def _frame(self, t):
            c = self.cv
            if self.loaded and self.t_loaded is None:
                self.t_loaded = t
                self.start_out, self.start_in = self.angle_out, self.angle_in
                self.target_out, self.target_in = target_outer(18), target_inner(6)          # "S" and "7", fixed
                self.dist_out = _brake_distance(self.start_out, V_OUTER, self.target_out + 4.0, self.T_SNAP - 160)
                self.dist_in = _brake_distance(self.start_in, V_INNER, self.target_in - 4.0, self.T_SNAP - 60)
            tg = self.t_loaded
            # Rings
            if tg is None:
                angle_out, angle_in = V_OUTER * t, V_INNER * t
            else:
                u = t - tg
                if u < self.T_SNAP - 160:
                    angle_out = _hermite(self.start_out, V_OUTER, self.dist_out, self.T_SNAP - 160, u)
                elif u < self.T_SNAP - 100:
                    angle_out = self.target_out + 4.0 * (1 - _smooth((u - (self.T_SNAP - 160)) / 60.0))
                else:
                    angle_out = self.target_out
                if u < self.T_SNAP - 60:
                    angle_in = _hermite(self.start_in, V_INNER, self.dist_in, self.T_SNAP - 60, u)
                elif u < self.T_SNAP:
                    angle_in = self.target_in - 4.0 * (1 - _smooth((u - (self.T_SNAP - 60)) / 60.0))
                else:
                    angle_in = self.target_in
            self.angle_out, self.angle_in = _norm(angle_out), _norm(angle_in)
            self.dial.set_angles(self.angle_out, self.angle_in)
            # Progress
            if tg is None:
                prog = min(0.9, t / 2700.0)
            else:
                prog = min(1.0, 0.9 + (t - tg) / 2000.0 + 0.1 * _ease_out((t - tg) / self.T_SNAP))
            ext = -round(max(1.0, min(359.9, 360.0 * prog)), 1)
            if ext != self.last.get("bogen"):
                self.last["bogen"] = ext
                c.itemconfig(self.arc, extent=ext)
            # Snap: window flashes, status appears
            if tg is not None and t - tg >= self.T_SNAP:
                u = t - tg - self.T_SNAP
                if u <= 90:
                    p = u / 90.0
                    self.dial.window_style(IVORY if p < 0.5 else GOLD, 2 + int(round(2 * math.sin(math.pi * p))),
                                          extra=1.5 * math.sin(math.pi * p))
                    self.dial.pointer_dy(3.0 * math.sin(math.pi * u / 70.0) * (1 - u / 140.0))
                elif u <= 160:
                    self.dial.window_style(GOLD, 2)
                    self.dial.pointer_dy(3.0 * math.sin(math.pi * u / 70.0) * (1 - u / 140.0))
                elif not self.last.get("zeiger_ruhe"):
                    self.last["zeiger_ruhe"] = True
                    self.dial.pointer_dy(0)
                if self.shown != self.status:          # finish_loading may be called more than once
                    self.shown = self.status
                    c.itemconfig(self.stat, text=self.status, fill=IVORY)
                    c.itemconfig(self.keys_text, state="normal")
            else:
                txt = tr("loading") + "." * (int(t // 200) % 4)
                if txt != self.last.get("stat"):
                    self.last["stat"] = txt
                    c.itemconfig(self.stat, text=txt)
            # Fade in and out
            a = 0.97
            if t < 250:
                a = 0.97 * t / 250.0
            if tg is not None:
                fade_at = max(2500.0, tg + self.T_SNAP + 700.0)
                if t >= fade_at:
                    k = (t - fade_at) / 300.0
                    if k >= 1:
                        self._end()
                        return False
                    a = 0.97 * (1.0 - k)
            a = round(max(0.0, min(0.97, a)), 3)
            if a != self.last.get("alpha"):
                self.last["alpha"] = a
                self.win.attributes("-alpha", a)
            return True

        def _end(self):
            if self.done:
                return
            self.done = True
            self.chain.stop()
            self.base_img = None
            self.win.destroy()
            self.on_done()

    return Overlay, Splash, Sound
