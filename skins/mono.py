# -*- coding: utf-8 -*-
"""Skin "monochrom": tiny against huge.

Only the coordinate matters, everything else steps back. One idea of motion: a line
that creates order. Grayscale and grain, no colour.

The grain stands still (one tile) and only changes while scanning. After the entrance
(hairlines up to about 400 ms) everything stands still. The island name is the middle level
between huge and tiny; the world map is a dot matrix with axes at the bottom left.

All animation runs through the frame chain; every show_* method and hide() start with stop().
"""
import math

import cv2
import numpy as np

from .sound import SoundBase, envelope, highpass, lowpass, mix, noise, normalize, sine
from .frames import FrameChain
from .sonar import _place_numbers

NAME = "mono"
TITLE = "Mono"
# Continuous loop only while scanning (grain and growing line)
LOOPS = {"scanning": 15}

# Font fallback: "light" = Segoe UI Light in white,
# "regular" = Segoe UI at 112/128 of the size in #e6e6e6, in case Windows cannot find Light.
FONT_VARIANT = "light"

# The only colours of this look, all gray
BG, WHITE, MID, DARK, LINE = "#0e0e0e", "#f4f4f4", "#8a8a8a", "#2a2a2a", "#3a3a3a"
LABEL, BORDER = "#9a9a9a", "#555555"
BIG_COLOR = WHITE if FONT_VARIANT == "light" else "#e6e6e6"

W, H = 600, 340
ALPHA = 0.97
GRAIN_W, GRAIN_H, GRAIN_N, GRAIN_MS = 152, 140, 8, 125

LIGHT = "Segoe UI Light"   # large digits in pixels (negative): position holds at 150 % scaling
SEMIBOLD = "Segoe UI Semibold"
SEGOE = "Segoe UI"
MONO = "Consolas"

# Result view: layout of the parts
HEAD_Y, HEAD_LINE = 24, 42  # status (centre), hairline
NAME_Y = 69                  # island name (centre), directly above the coordinate
COORD_X, COORD_Y_SW = 24, 205  # coordinate: left-aligned, bottom of its box (baseline about y=181)
UNDER_Y = 188                # hairline under the coordinate
COL_X0, COL_X1 = 396, 576
COL_ROW = 43                 # row height: 8 px gap, label, value, hairline
MX0, MY0, MP = 160, 216, 4   # dot matrix bottom left: first dot, spacing
MX1, MY1 = MX0 + 25 * MP, MY0 + 25 * MP
TX, TB, TH_ = 24, 104, 76    # thumbnail, bottom-aligned with the matrix
TY = MY1 - TH_ + 1
FOOT_Y = 331
NOTE_Y = 250                 # "history full": badge below the right column (centre)

# Menu ("Move overlay" has the same size) and history page
MENU_PAGE_H, MENU_ROWS_H = 366, 244   # window, height shared by all rows
MENU_KEY_X1 = 452            # right edge of the key caps and of the fill strokes
HIST_PAGE_H = 620            # the same for every number of islands
HX0, HY0, HP = 48, 76, 10    # its dot matrix
IX0 = 340                    # left edge of the instruments beside it
SORT_Y0, CLEAR_Y0, CLEAR_Y1 = 154, 266, 324
LY, LOG_ROW = 348, 44        # list: top, height of a row
AXIS_C = (0, 5, 10, 15, 20, 25)   # A, F, K, P, U, Z and 1, 6, 11, 16, 21, 26


def _big_font(px):
    """Large digits: Segoe UI Light, or (fallback) slightly smaller Segoe UI."""
    if FONT_VARIANT == "light":
        return (LIGHT, -int(px))
    return (SEGOE, -int(round(px * 112 / 128.0)))


def _semibold(pt):
    """Semibold; in the fallback bold Segoe UI (in case Tk on Windows cannot resolve "Segoe UI Semibold")."""
    return (SEMIBOLD, pt) if FONT_VARIANT == "light" else (SEGOE, pt, "bold")


def _semi_px(px):
    """Semibold in pixels."""
    return (SEMIBOLD, -int(px)) if FONT_VARIANT == "light" else (SEGOE, -int(px), "bold")


def _big_px(px):
    return px if FONT_VARIANT == "light" else px * 112 / 128.0


# ----------------------------------------------------------------------------
# Sounds (all very quiet, peak at most -18 dBFS)
# ----------------------------------------------------------------------------
def _tick(hz=2000.0, seed=11, ms=14):
    """Soft tick: noise click (8 ms core, 5 ms fades) band-passed around hz, plus a touch of sine."""
    x = noise(ms, seed) * 0.8 + 0.5 * sine(hz, ms)
    x = highpass(lowpass(x, hz * 1.4), hz * 0.7)
    return envelope(x, 5, 6, "cos")


def _k_scan():
    return normalize(_tick(), -20.0)


def _k_sure():
    x = sine(220, 340) + 0.8 * sine(330, 340)
    return normalize(envelope(x, 40, 300, "exp"), -18.0)


def _k_unsure():
    # beat of 220/233 Hz, phase set so the maximum falls at 30 ms (peak at the front)
    phase = 2 * math.pi * (220 - 233) * 0.030
    x = sine(220, 300) + sine(233, 300, phase)
    return normalize(envelope(x, 20, 260, "exp"), -19.0)


def _k_ready():
    t = _tick()
    pause = np.zeros(int(44100 * 0.140) - len(t))
    return normalize(np.concatenate([t, pause, 0.7 * _tick(seed=12)]), -20.0)


def _k_none():
    return normalize(envelope(sine(165, 200), 15, 120, "cos"), -19.0)


def _k_open():
    return normalize(_tick(2000.0, 13), -21.0)


def _k_close():
    # a major third lower and filtered more softly
    x = _tick(1600.0, 14, 16)
    return normalize(envelope(lowpass(x, 1800), 5, 8, "cos"), -21.0)


def _k_switch():
    return normalize(_tick(2000.0, 15), -21.0)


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
    return _hex(ra + (rb - ra) * f, ga + (gb - ga) * f, ba + (bb - ba) * f)


def _gray_step(end, p):
    """Five gray levels from dark gray to the end colour; p in 0..1."""
    k = max(0, min(4, int(p * 5)))
    return _mix(DARK, end, k / 4.0)


def _png(bgra):
    return cv2.imencode(".png", np.ascontiguousarray(bgra))[1].tobytes()


def _ppm(rgb):
    h, w = rgb.shape[:2]
    return b"P6 %d %d 255\n" % (w, h) + np.ascontiguousarray(rgb.astype(np.uint8)).tobytes()


def _spaced(text, limit=14, caps=True):
    """Letter-spaced: one space between letters, two between words; long texts stay as they are."""
    text = text.upper() if caps else text
    if len(text) > limit:
        return text
    return "  ".join(" ".join(w) for w in text.split(" ") if w)


def _cell(grid):
    try:
        parts = grid.split("-")
        col = ord(parts[0]) - 65
        row = int(parts[1]) - 1
        if 0 <= col < 26 and 0 <= row < 26:
            return col, row
    except Exception:
        pass
    return None


def _digits(text):
    """First run of digits in text as int, or None."""
    z = ""
    for ch in text:
        if ch.isdigit() and ch in "0123456789":
            z += ch
        elif z:
            break
    return int(z) if z else None


# Advance widths (em) of Segoe UI Light, rounded; for boxes and spacing, never for the text itself
_WIDTHS = {"M": 0.90, "W": 0.93, "O": 0.78, "Q": 0.78, "N": 0.76, "H": 0.73, "D": 0.72, "G": 0.71,
          "U": 0.71, "C": 0.64, "A": 0.63, "V": 0.61, "B": 0.58, "R": 0.58, "K": 0.57, "X": 0.58,
          "Z": 0.56, "P": 0.55, "Y": 0.55, "S": 0.53, "T": 0.53, "E": 0.50, "F": 0.48, "L": 0.46,
          "J": 0.33, "I": 0.25, "-": 0.36, "?": 0.45, " ": 0.25}


def _coord_width(text, px):
    return sum(_WIDTHS.get(ch, 0.56) for ch in text) * px


def _text_width(text, px, per_char=0.62):
    """Rough width of upper-case text (Segoe UI), with some slack."""
    return sum(0.30 if ch == " " else per_char for ch in text) * px


def _width_caps(text, pt, per_char=0.68):
    """Rough width of capitals (Segoe UI Semibold) in px at pt points."""
    px = pt * 96 / 72.0
    return sum(0.30 * px if ch == " " else per_char * px for ch in text)


def _width_small(text, pt, per_char=0.62):
    """Rough width of Segoe UI 8/9 text (caps or mixed, conservative) in px."""
    px = pt * 96 / 72.0
    return sum(0.30 * px if ch == " " else per_char * px for ch in text)


def _width_mono(text, pt):
    return len(text) * 0.6 * pt * 96 / 72.0


def _line_width(text, px, face="text"):
    """Advance width of mixed text in Segoe UI ("text"), Semibold ("semi") or Light ("light"), on the wide side."""
    em = 0.0
    for ch in text:
        if ch in " .,:;'|!()\u00b7iljtfrI":
            em += 0.33
        elif ch in ("mwMW@\u0416\u0428\u0429\u042e\u041c\u0424\u042b"
                    "\u0436\u0448\u0449\u044e\u043c\u0444\u044b\u03c9\u03a9"):
            em += 0.90
        elif ch.isupper():
            em += 0.68
        else:
            em += 0.57
    return em * px * {"text": 1.0, "semi": 1.06, "light": 0.98}[face]


def _fit(text, free, pt, per_char=0.62):
    """Shortens text until it fits into free px with a 12 % reserve (ellipsis in the style of _short)."""
    limit = free * 0.88
    if _width_small(text, pt, per_char) <= limit:
        return text
    n = len(text)
    while n > 4 and _width_small(text[:n - 1] + ".", pt, per_char) > limit:
        n -= 1
    return text[:n - 1].rstrip() + "."


# Compute the noise tiles once (numpy)
_RNG = np.random.default_rng(4711)
_GRAIN = []
for _idx in range(GRAIN_N):
    _g = _rgb(BG)[0] + _RNG.integers(-5, 6, size=(GRAIN_H, GRAIN_W))
    _GRAIN.append(np.repeat(np.clip(_g, 0, 255).astype(np.uint8)[:, :, None], 3, axis=2))
del _idx, _g


class _Grain:
    """Noise tiles over an area; they change every 125 ms. PhotoImages are created on first use."""

    def __init__(self, tk):
        self.tk = tk
        self.images = [None] * GRAIN_N
        self.items = []
        self.current = -1

    def frame(self, k):
        if self.images[k] is None:
            self.images[k] = self.tk.PhotoImage(data=_ppm(_GRAIN[k]), format="PPM")
        return self.images[k]

    def lay(self, cv, w, h):
        """Lays the tiles as the lowest items (the canvas is empty)."""
        self.items = []
        self.current = 0
        img = self.frame(0)
        for y in range(0, h, GRAIN_H):
            for x in range(0, w, GRAIN_W):
                self.items.append(cv.create_image(x, y, anchor="nw", image=img))

    def advance(self, cv, t, offset=0):
        k = (int(t // GRAIN_MS) + offset) % GRAIN_N
        if k != self.current and self.items:
            self.current = k
            img = self.frame(k)
            for o in self.items:
                cv.itemconfig(o, image=img)
        return k


def setup(sma):
    tr = sma.tr
    _short = sma._short

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    # ------------------------------------------------------------------------
    # Overlay
    # ------------------------------------------------------------------------
    class Overlay(sma.Overlay):
        sound = None

        def __init__(self, tk, mon):
            self.tk = tk
            self.h = H
            self.spot = (mon, "r")
            self.view = None
            self.root = tk.Tk()
            r = self.root
            r.overrideredirect(True)
            r.attributes("-topmost", True)
            r.attributes("-alpha", ALPHA)
            r.configure(bg=BG)
            self.place(mon, "r")
            self.cv = tk.Canvas(r, width=W, height=H, bg=BG, highlightthickness=0)
            self.cv.pack()
            self.img = None
            self.hide_job = None
            self.pulse_job = None
            self.visible = False
            self.chain = FrameChain(r)
            self.grain = _Grain(tk)
            self.mask = None           # darkening mask (PNG alpha), computed once
            self.matrix_image = None
            self.matrix_empty = None     # dot matrix without a cell ("no map" message), computed once
            self.history_image = None    # large dot matrix of the history view, computed once
            self.route_key = None        # what the history page showed last
            r.withdraw()
            r.update_idletasks()
            self._no_focus()

        # --- Window ------------------------------------------------------------
        def place(self, mon, side="r"):
            self.spot = (mon, side)
            m = 24
            x = mon["left"] + (mon["width"] - W - m if side == "r" else m)
            self.root.geometry("%dx%d+%d+%d" % (W, self.h, x, mon["top"] + m))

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
            self._no_focus()
            self.visible = True
            if seconds is not None:
                self.hide_job = self.root.after(int(seconds * 1000), self.hide)

        def _reset(self, h):
            """Clears the canvas, sets the height and lays the grain as the bottom layer."""
            self._resize(h)
            self.cv.delete("all")
            self.matrix_image = None
            self.grain.lay(self.cv, W, h)

        def _entrance(self, lines, end_ms, extra=None):
            """Draws the hairlines, then ends; afterwards the view stands still."""
            def frame(t):
                self._draw_lines(lines, t)
                if extra is not None:
                    extra(t)
                return t < end_ms
            self.chain.start(16, frame)

        # --- Images ------------------------------------------------------------
        def _matrix_field(self, cell, p=MP, dot=LINE):
            """26x26 dot matrix as a BGRA array: dots in gray, row and column of the cell in mid gray."""
            n = 25 * p + 1
            bgra = np.zeros((n, n, 4), np.uint8)
            d = _rgb(dot)[0]
            m = _rgb(MID)[0]
            for r in range(26):
                for c in range(26):
                    v = d
                    if cell is not None and (r == cell[1] or c == cell[0]):
                        v = m
                    bgra[r * p, c * p, :3] = v
                    bgra[r * p, c * p, 3] = 255
            return bgra

        def _axes(self, x0, y0, p, cell, fs=8):
            """Axes A, F, K, P, U, Z on top and 1, 6, 11, 16, 21, 26 on the left; the cell's values added in white."""
            c = self.cv
            hz = cell[0] if cell is not None else -99
            hr = cell[1] if cell is not None else -99
            ay = y0 - 14
            for k in AXIS_C:
                if abs(k - hz) * p >= 12:
                    c.create_text(x0 + k * p, ay, text=chr(65 + k), fill=LABEL, font=(SEGOE, fs))
                if abs(k - hr) * p >= 15:
                    c.create_text(x0 - 10, y0 + k * p, anchor="e", text=str(k + 1), fill=LABEL,
                                  font=(SEGOE, fs))
            if cell is not None:
                c.create_text(x0 + hz * p, ay, text=chr(65 + hz), fill=WHITE, font=_semibold(fs))
                c.create_text(x0 - 10, y0 + hr * p, anchor="e", text=str(hr + 1), fill=WHITE, font=_semibold(fs))
            n = 25 * p
            c.create_rectangle(x0 - 3, y0 - 3, x0 + n + 3, y0 + n + 3, outline=BORDER, width=1)

        def _thumb_image(self, thumb):
            g = cv2.cvtColor(np.ascontiguousarray(thumb), cv2.COLOR_RGB2GRAY)
            g = cv2.resize(g, (TB, TH_), interpolation=cv2.INTER_AREA).astype(np.float32)
            lo, hi = np.percentile(g, 3), np.percentile(g, 97)
            g = np.clip((g - lo) / max(1.0, hi - lo), 0, 1)
            g = 0.5 + (g - 0.5) * 1.15            # raise the contrast
            g = np.clip(g, 0, 1) * (244 - 14) + 14
            rgb = np.repeat(g.astype(np.uint8)[:, :, None], 3, axis=2)
            return self.tk.PhotoImage(data=_ppm(rgb), format="PPM")

        # --- Views -------------------------------------------------------------
        def hide(self):
            self._stop()
            was_visible = self.visible
            sma.Overlay.hide(self)
            self.view = None
            if was_visible:
                self._play("close")

        def show_scanning(self):
            self._stop()
            self.view = "scanning"
            c = self.cv
            self._reset(H)
            y = 170
            c.create_line(24, y, W - 24, y, fill=LINE)
            bar = c.create_line(24, y, 25, y, fill=WHITE)
            c.create_text(24, y + 18, anchor="w", text=_spaced("SCANNING"), fill=MID, font=(SEGOE, 8))
            L = W - 48

            def frame(t):
                p = (t % 500) / 500.0
                c.coords(bar, 24, y, 24 + max(1, int(L * p)), y)
                self.grain.advance(c, t)       # the grain only changes here
                return True
            self._show(None)
            self.chain.start(16, frame)
            self._play("scan")

        def _hairline(self, x0, y, x1, start, fill=LINE, duration=200):
            """Hairline that draws itself from left to right in duration ms, starting at start ms."""
            o = self.cv.create_line(x0, y, x0 + 1, y, fill=fill, state="hidden")
            return (o, x0, y, x1, start, duration)

        def _draw_lines(self, lines, t):
            for o, x0, y, x1, start, duration in lines:
                p = (t - start) / float(duration)
                if p <= 0:
                    continue
                p = min(1.0, p)
                e = 1.0 - (1.0 - p) ** 2
                self.cv.coords(o, x0, y, x0 + max(1, int((x1 - x0) * e)), y)
                self.cv.itemconfig(o, state="normal")

        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            self._stop()
            self.view = "message"
            c = self.cv
            self._reset(H)
            if ms is not None:
                c.create_text(W - 24, HEAD_Y, anchor="e", text="%d ms" % int(ms), fill=LABEL, font=(SEGOE, 8))
            lines = [self._hairline(0, HEAD_LINE, W, 0)]
            tx = 24
            if kind == "none":
                # icon: an empty box, crossed out (1 px lines)
                c.create_rectangle(24, 66, 96, 138, outline=WHITE, width=1)
                c.create_line(24, 138, 96, 66, fill=WHITE, width=1)
                tx = 116
            elif kind == "switch":
                # icon: two screens as hairlines, the active one filled white
                c.create_rectangle(24, 70, 60, 94, outline=WHITE, width=1)
                c.create_rectangle(70, 70, 106, 94, outline=WHITE, fill=WHITE, width=1)
                c.create_line(36, 100, 48, 100, fill=MID)
                c.create_line(82, 100, 94, 100, fill=WHITE)
                tx = 126
            avail = W - 24 - tx
            hp = _big_px(37)
            c.create_text(tx, 64, anchor="nw", text=head, fill=BIG_COLOR, font=_big_font(37), width=avail)
            rows = max(1, int(math.ceil(_text_width(head, hp, 0.58) / float(avail))))
            sy = 64 + rows * int(hp * 1.33) + 14
            c.create_text(tx, sy, anchor="nw", text=sub, fill=MID, font=(SEGOE, 9), width=avail)
            self._show(seconds)
            self._entrance(lines, 220)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name:
                self._play(sound_name)

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None, note=None):
            self._stop()
            self.view = "result"
            c = self.cv
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            cell = _cell(grid)
            self._reset(H)

            # Header: status on the right (not letter-spaced, so it reads as one text)
            if sure:
                c.create_text(W - 24, HEAD_Y, anchor="e", text=tr("sure"), fill=LABEL, font=(SEGOE, 8))
            else:
                st = _short(tr("unsure"), 44)
                # badge with headroom for wider Windows fonts; text centred, grows to both sides
                sw = _width_small(st, 8, 0.85) + 16
                c.create_rectangle(W - 17 - sw, HEAD_Y - 11, W - 17, HEAD_Y + 11, fill=WHITE, outline=WHITE)
                c.create_text(W - 17 - sw / 2.0, HEAD_Y, text=st, fill=BG, font=(SEGOE, 8))
            lines = [self._hairline(0, HEAD_LINE, W, 0)]

            # Island name: middle level, Semibold 14 caps, directly above the coordinate
            free = COL_X0 - 16 - COORD_X
            nt = name.upper()
            npt = 14
            if _width_caps(nt, 14) > free * 0.88:
                npt = 13
                if _width_caps(nt, 13) > free * 0.88:
                    nt = _fit(nt, free, 13 * 1.1)
            c.create_text(COORD_X, NAME_Y, anchor="w", text=nt, fill=WHITE, font=_semibold(npt))

            # the coordinate, huge, fully visible from the first frame
            kpx = _big_px(128)
            kt = grid if sure else grid + " ?"
            if not sure:
                # unsure: coordinate and question mark in one text, fits into the left area
                room = (COL_X0 - 24 - COORD_X) / 1.25
                kpx = min(kpx, room / max(1.0, _coord_width(kt, 1.0)))
            kb = _coord_width(kt, kpx)
            coord = c.create_text(COORD_X, COORD_Y_SW, anchor="sw", text=kt, fill=BIG_COLOR if sure else MID,
                                  font=_big_font(kpx if FONT_VARIANT == "light" else kpx * 128 / 112.0))
            if sure:
                # the hairline below the coordinate draws itself in 200 ms
                lines.append(self._hairline(COORD_X + 2, UNDER_Y, COORD_X + int(kb) - 4, 0, WHITE))
            else:
                # 1 px white frame; 20 % extra room on the right for wider Windows fonts
                box_top = COORD_Y_SW - int(kpx * 0.97)
                c.create_rectangle(COORD_X - 8, box_top, COORD_X + int(kb * 1.25) + 6, UNDER_Y, outline=WHITE, width=1)

            # right column: four label/value rows, each with a hairline, in final colour from the start
            texts = [
                (tr("region"), _short(region, 22)),
                (tr("features", n="").strip(), str(inl)),
                (tr("second"), _short(second[1], 17) + "  " + str(second[0])),
                (tr("frames"), str(frames)),
            ]
            sb = COL_X1 - COL_X0
            for i, (lab, value) in enumerate(texts):
                top = HEAD_LINE + i * COL_ROW
                y = top + 15
                c.create_text(COL_X0, y, anchor="w", text=_fit(lab.upper(), sb, 8), fill=LABEL,
                              font=(SEGOE, 8))
                c.create_text(COL_X0, y + 16, anchor="w", text=value, fill=WHITE, font=(MONO, 9))
                ly = top + COL_ROW
                lines.append(self._hairline(COL_X0, ly, COL_X1, 40 + 40 * i))
                if i == 1:
                    # the hairline under the features doubles as their strength (full at 150)
                    sx1 = COL_X0 + max(1, int(sb * min(1.0, inl / 150.0)))
                    lines.append(self._hairline(COL_X0, ly, sx1, 40 + 40 * i, WHITE))

            # bottom left: thumbnail, next to it the world map
            self.img = self._thumb_image(thumb)
            c.create_image(TX, TY, anchor="nw", image=self.img)
            c.create_rectangle(TX - 1, TY - 1, TX + TB, TY + TH_, outline=WHITE, width=1)
            self.matrix_image = self.tk.PhotoImage(data=_png(self._matrix_field(cell)), format="PNG")
            c.create_image(MX0, MY0, anchor="nw", image=self.matrix_image)
            self._axes(MX0, MY0, MP, cell)
            self.map_box = (MX0 - 3, MY0 - 3, MX1 + 3, MY1 + 3)
            if cell is not None:
                cx, cy = MX0 + cell[0] * MP, MY0 + cell[1] * MP
                c.create_rectangle(cx - 3, cy - 3, cx + 3, cy + 3, outline=WHITE,
                                   fill=WHITE if sure else BG, width=1)
                # the coordinate in small type next to the marker, inside the map
                lt = grid if sure else grid + " ?"
                lb = len(lt) * 7.2 + 2
                ly = max(MY0 + 9, min(MY1 - 9, cy))
                if cx + 8 + lb <= MX1:
                    lx, anc = cx + 10, "w"
                    px0, px1 = cx + 4, lx + lb + 6
                else:
                    lx, anc = cx - 10, "e"
                    px0, px1 = lx - lb - 6, cx - 4
                c.create_rectangle(px0, ly - 12, px1, ly + 12, fill=BG, outline=BG)
                c.create_text(lx, ly, anchor=anc, text=lt, fill=WHITE, font=(MONO, 9))

            # footer on the right, with the duration
            c.create_text(W - 24, FOOT_Y, anchor="e", text=tr("footer") + "     %d ms" % int(ms), fill=LABEL,
                          font=(SEGOE, 8))

            if note:
                # history full: an inverted badge under the column, on two lines if it is long
                room = COL_X1 - 290 - 16
                px = next((p for p in (12, 11) if _line_width(note, p) <= room), 11)
                text = note
                if _line_width(note, px) > room and "\u00b7" in note:
                    head, tail = note.split("\u00b7", 1)
                    text = head.rstrip() + " \u00b7\n" + tail.strip()
                rows = [self._cut(t, room, lambda q: _line_width(q, px)) for t in text.split("\n")]
                nw = max(_line_width(t, px) for t in rows) + 16
                nh = 11 if len(rows) == 1 else 19
                c.create_rectangle(COL_X1 - nw, NOTE_Y - nh, COL_X1, NOTE_Y + nh, fill=WHITE, outline=WHITE)
                c.create_text(COL_X1 - nw / 2.0, NOTE_Y, text="\n".join(rows), fill=BG, font=(SEGOE, -px),
                              justify="center")

            self.cv.tag_raise(coord)
            self._show(seconds)
            self._entrance(lines, 380)
            self._play("sure" if sure else "unsure")

        # --- Pages: menu, "Move overlay", history ------------------------------
        def _cut(self, text, room, span):
            """Shortens text until span(text) fits into room."""
            n = len(text)
            while n > 4 and span(_short(text, n)) > room:
                n -= 1
            return _short(text, n)

        def _sized(self, text, room, sizes, face):
            """(size, text): the largest size whose estimate fits, shortened only at the smallest."""
            px = next((p for p in sizes if _line_width(text, p, face) <= room), sizes[-1])
            return px, self._cut(text, room, lambda s: _line_width(s, px, face))

        def _two_lines(self, text, room, sizes, face):
            """(size, up to two lines); breaks after a question mark if there is one."""
            cut = text.find("? ") + 1
            words = text.split()
            splits = [[text[:cut], text[cut + 1:]]] if cut else \
                [[text]] + [[" ".join(words[:k]), " ".join(words[k:])] for k in range(1, len(words))]
            for px in sizes:
                for rows in splits:
                    if all(_line_width(t, px, face) <= room for t in rows):
                        return px, rows
            px = sizes[-1]
            return px, [self._cut(t, room, lambda s: _line_width(s, px, face)) for t in splits[-1]]

        def _key_bar(self, pairs, y):
            """Key caps as hairline boxes with their labels, spread over the width. Caps are set in Consolas, which
            has the arrows."""
            c = self.cv
            room = W - 48.0

            def key_w(key):
                return _width_mono(key, 9) + 14
            spare = room - sum(key_w(k) + 8 for k, _ in pairs)
            px = next((p for p in (12, 11) if sum(_line_width(t, p) for _, t in pairs) + 24 <= spare), 11)
            cut = max(0.0, sum(_line_width(t, px) for _, t in pairs) + 10.0 * (len(pairs) - 1) - spare) / len(pairs)
            widths = [max(20.0, _line_width(t, px) - cut) for _, t in pairs]
            gap = max(10.0, (spare - sum(widths)) / max(1, len(pairs) - 1))
            x = 24.0
            for (key, label), lw in zip(pairs, widths):
                kw = key_w(key)
                c.create_rectangle(x, y - 10, x + kw, y + 10, outline=BORDER, width=1)
                c.create_text(x + kw / 2.0, y, text=key, fill=WHITE, font=(MONO, 9))
                c.create_text(x + kw + 8, y, anchor="w", text=self._cut(label, lw + 0.5, lambda s: _line_width(s, px)),
                              fill=LABEL, font=(SEGOE, -px))
                x += kw + 8 + lw + gap

        def _page_head(self, title, version, status, lines):
            c = self.cv
            x1 = W - 24.0
            if version:
                c.create_text(x1, HEAD_Y, anchor="e", text=version, fill=LABEL, font=(SEGOE, 8))
                x1 -= _line_width(version, 11) + 18
            for label, value in status:
                c.create_text(x1, HEAD_Y, anchor="e", text=value, fill=WHITE, font=_semibold(8))
                x1 -= _line_width(value, 11, "semi") + 6
                lab = self._cut(label, 120, lambda s: _line_width(s, 11))
                c.create_text(x1, HEAD_Y, anchor="e", text=lab, fill=LABEL, font=(SEGOE, 8))
                x1 -= _line_width(lab, 11) + 16
            spread = _spaced(title)
            if _line_width(spread, 12, "semi") > x1 - 24:
                spread = self._cut(title.upper(), x1 - 24, lambda s: _line_width(s, 12, "semi"))
            c.create_text(24, HEAD_Y, anchor="w", text=spread, fill=WHITE, font=_semibold(9))
            lines.append(self._hairline(0, HEAD_LINE, W, 0))

        def _open_page(self, seconds, lines, entering, opened, end_ms=420, extra=None):
            """Shows the page. Only a page that has just been opened draws its lines; a redraw stands at once."""
            self._show(seconds)
            if entering:
                self._entrance(lines, end_ms, extra)
            else:
                self._draw_lines(lines, 1e6)
                if extra is not None:
                    extra(1e6)
            if opened:
                self._play("open")

        def show_menu(self, menu, seconds=None):
            opened = not self.visible
            entering = opened or self.view != "menu"
            self._stop()
            self._reset(MENU_PAGE_H)
            self.view = "menu"
            c = self.cv
            lines = []
            self._page_head(menu["title"], menu["version"], menu["status"][3:4], lines)

            # Rows share one height. The selected one is a white band from edge to edge, its label large and light.
            items = menu["items"]
            rh = MENU_ROWS_H / float(max(1, len(items)))
            for i, it in enumerate(items):
                on = it["selected"]
                y0 = HEAD_LINE + i * rh
                y = y0 + rh / 2.0
                tint = BG if on else WHITE
                if on:
                    c.create_rectangle(0, y0 + 1, W, y0 + rh, fill=WHITE, outline=WHITE)
                elif i + 1 < len(items) and not items[i + 1]["selected"]:
                    lines.append(self._hairline(24, int(y0 + rh), W - 24, 40 + 40 * i))
                vx = W - 24
                value_face = "semi" if on else "text"
                px, value = (13, "")
                if it["value"]:
                    px, value = self._sized(it["value"], 116 if it["key"] else 210, (15, 14, 13, 12, 11),
                                            value_face)
                    c.create_text(vx, y, anchor="e", text=value, fill=tint,
                                  font=_semi_px(px) if on else (SEGOE, -px))
                right = vx - _line_width(value, px, value_face) - 16
                if it["key"]:
                    kw = _width_mono(it["key"], 9) + 14
                    kx = min(MENU_KEY_X1, right)
                    c.create_rectangle(kx - kw, y - 10, kx, y + 10, outline=MID if on else BORDER, width=1)
                    c.create_text(kx - kw / 2.0, y, text=it["key"], fill=tint if on else LABEL, font=(MONO, 9))
                    right = kx - kw - 14
                elif it["id"] == "history" and menu.get("history"):      # one stroke per place
                    count, places = menu["history"]["count"], menu["history"]["max"]
                    step = 110.0 / places
                    sx = MENU_KEY_X1 - 110
                    for k in range(places):
                        x = sx + k * step
                        full = k < count
                        col = (BG if full else "#c4c4c4") if on else (WHITE if full else LINE)
                        c.create_rectangle(x, y - 6, x + 3, y + 6, fill=col, outline=col)
                    right = sx - 14
                if on:
                    px, label = self._sized(it["label"], right - 24, (28, 26, 24, 22, 20, 18, 17, 16, 15, 14), "light")
                    font = _big_font(px) if px >= 20 else _semi_px(px)
                    if px < 20:                         # Light gets too thin to carry the row
                        px, label = self._sized(it["label"], right - 24, (17, 16, 15, 14, 13, 12), "semi")
                        font = _semi_px(px)
                else:
                    px, label = self._sized(it["label"], right - 24, (15, 14, 13, 12, 11), "text")
                    font = (SEGOE, -px)
                c.create_text(24, y, anchor="w", text=label, fill=tint, font=font)
            y1 = HEAD_LINE + MENU_ROWS_H
            lines.append(self._hairline(0, y1, W, 200))
            self._key_bar(menu["keys"], y1 + 24)
            self._key_bar(menu["nav"], y1 + 56)
            self._open_page(seconds, lines, entering, opened)

        def _sort_symbol(self, sort, x, y, color):
            """Rising strokes, falling strokes or a route through four points."""
            c = self.cv
            if sort == "route":
                pts = ((-18, 5), (-6, -5), (6, 4), (18, -6))
                c.create_line(*[v for dx, dy in pts for v in (x + dx, y + dy)], fill=color, width=1)
                for dx, dy in pts:
                    c.create_rectangle(x + dx - 2, y + dy - 2, x + dx + 2, y + dy + 2, outline=color, fill=color)
                return
            for k in range(5):
                tall = 3 + 3 * (k if sort == "old" else 4 - k)
                c.create_rectangle(x - 14 + 7 * k, y + 8 - tall, x - 12 + 7 * k, y + 8, outline=color, fill=color)

        def _instruments(self, hist, lines, tint):
            """Right of the map: fill level, the length as the one huge number, and the two actions."""
            c = self.cv
            x0, x1 = IX0, COL_X1
            text = tr("hist_count", n=hist["count"], max=hist["max"])
            px, text = self._sized(text, x1 - x0, (12, 11), "text")
            c.create_text(x0, 62, anchor="w", text=text, fill=LABEL, font=(SEGOE, -px))
            step = (x1 - x0) / float(hist["max"])
            for k in range(hist["max"]):
                col = tint if k < hist["count"] else LINE
                c.create_rectangle(x0 + k * step, 78, x0 + (k + 1) * step - 5, 80, fill=col, outline=col)
            if hist["length"] is None:
                c.create_line(x0, 118, x0 + 36, 118, fill=MID)
            else:
                text = tr("hist_length", d=int(round(hist["length"])))
                digits, _, unit = text.partition(" ")
                before, _, number = text.rpartition(" ")
                if digits.isdigit() and unit:           # the number huge, its unit tiny
                    c.create_text(x0 - 2, 118, anchor="w", text=digits, fill=tint, font=_big_font(60))
                    ux = x0 + _line_width(digits, 60, "light") + 14
                    px, unit = self._sized(unit, x1 - ux, (12, 11), "text")
                    c.create_text(ux, 135, anchor="w", text=unit, fill=LABEL, font=(SEGOE, -px))
                elif number.isdigit() and before:       # some languages name the unit first
                    room = x1 - x0 - _line_width(number, 60, "light") - 14
                    px, before = self._sized(before, room, (12, 11), "text")
                    c.create_text(x0, 135, anchor="w", text=before, fill=LABEL, font=(SEGOE, -px))
                    c.create_text(x0 + _line_width(before, px) + 8, 118, anchor="w", text=number, fill=tint,
                                  font=_big_font(60))
                else:
                    px, text = self._sized(text, x1 - x0, (30, 28, 26, 24, 22, 20, 18, 16), "light")
                    c.create_text(x0, 118, anchor="w", text=text, fill=tint, font=_big_font(px))
            for act in hist["actions"]:
                if act["id"] == "sort":
                    self._sort_panel(act, hist, lines, tint)
                else:
                    self._clear_panel(act, lines)

        def _sort_panel(self, act, hist, lines, tint):
            c = self.cv
            x0, x1, y0 = IX0, COL_X1, SORT_Y0
            on = act["selected"]
            if on:                                      # the band runs out of the window on the right
                c.create_rectangle(x0 - 12, y0, W, y0 + 30, fill=WHITE, outline=WHITE)
            else:
                lines.append(self._hairline(x0, y0 + 30, x1, 120))
            face = "semi" if on else "text"
            px, text = self._sized(act["label"], x1 - x0, (15, 14, 13, 12), face)
            c.create_text(x0, y0 + 15, anchor="w", text=text, fill=BG if on else tint,
                          font=_semi_px(px) if on else (SEGOE, -px))
            px, text = self._sized(act["value"] or hist["sort_label"], x1 - x0,
                                   (22, 21, 20, 19, 18, 17, 16, 15, 14), "light")
            c.create_text(x0, y0 + 49, anchor="w", text=text, fill=tint, font=_big_font(px))
            tw = (x1 - x0 + 8) / 3.0
            for k, sort in enumerate(("old", "new", "route")):
                tx = x0 + k * tw
                active = sort == hist["sort"]
                c.create_rectangle(tx, y0 + 68, tx + tw - 8, y0 + 96, fill=tint if active else BG,
                                   outline=tint if active else BORDER, width=1)
                self._sort_symbol(sort, tx + (tw - 8) / 2.0, y0 + 82, BG if active else MID)

        def _clear_panel(self, act, lines):
            """At rest a label between two hairlines, selected a white band. Both questions are a larger white block
            up to the window edge; the second one is hatched."""
            c = self.cv
            x0, x1, y0, y1 = IX0, COL_X1, CLEAR_Y0, CLEAR_Y1
            ask, on = act["confirm"], act["selected"]
            if not ask:
                if on:
                    c.create_rectangle(x0 - 12, y0, W, y1, fill=WHITE, outline=WHITE)
                else:
                    lines.append(self._hairline(x0, y0, x1, 200))
                    lines.append(self._hairline(x0, y1, x1, 200))
                px, rows = self._two_lines(act["label"], x1 - x0, (15, 14, 13, 12), "semi" if on else "text")
                for k, text in enumerate(rows):
                    c.create_text(x0, (y0 + y1) / 2.0 + (k - (len(rows) - 1) / 2.0) * 18, anchor="w", text=text,
                                  fill=BG if on else WHITE, font=_semi_px(px) if on else (SEGOE, -px))
                return
            c.create_rectangle(x0 - 12, y0 - 8, W, y1 + 8, fill=WHITE, outline=WHITE)
            if ask == 2:
                for k in range(19):
                    x = x0 - 12 + k * 14
                    c.create_polygon(x + 7, y0 - 8, x + 13, y0 - 8, x + 6, y0 - 1, x, y0 - 1, fill=BG, outline="")
            px, rows = self._two_lines(act["label"], x1 - x0, (17, 16, 15, 14, 13, 12, 11), "semi")
            mid = y0 + (20 if ask == 1 else 25)
            for k, text in enumerate(rows):
                c.create_text(x0, mid + (k - (len(rows) - 1) / 2.0) * (px + 5), anchor="w", text=text, fill=BG,
                              font=_semi_px(px))
            for k in range(3):                          # three presses, the ones already made are filled
                x = x0 + k * 44
                c.create_rectangle(x, y1 - 5, x + 36, y1 + 1, outline=BG, fill=BG if k < ask else WHITE, width=1)

        def _chart(self, entries, tint):
            """Dot matrix with the route; returns the segments to draw as (item, x0, y0, x1, y1)."""
            c = self.cv
            if self.history_image is None:
                self.history_image = self.tk.PhotoImage(data=_png(self._matrix_field(None, HP, BORDER)), format="PNG")
            c.create_image(HX0, HY0, anchor="nw", image=self.history_image)
            self._axes(HX0, HY0, HP, None)
            self.map_box = (HX0 - 3, HY0 - 3, HX0 + 25 * HP + 3, HY0 + 25 * HP + 3)
            spots = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z is not None:
                    spots.append((HX0 + z[0] * HP, HY0 + z[1] * HP, i))
            pts = [(x, y) for x, y, _ in spots]
            if not pts:
                return []
            last = len(pts) - 1

            def tone(i):
                return _mix(tint, MID, 0.8 * i / float(max(1, last)))
            segments = []
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                o = c.create_line(p[0], p[1], q[0], q[1], fill=tone(i), width=2 if i * 2 < last else 1)
                segments.append((o, p[0], p[1], q[0], q[1]))
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < 34:
                    continue
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                ax, ay = p[0] + ux * (d * 0.5 + 5), p[1] + uy * (d * 0.5 + 5)
                c.create_polygon(ax, ay, ax - 10 * ux - 4 * uy, ay - 10 * uy + 4 * ux, ax - 10 * ux + 4 * uy,
                                 ay - 10 * uy - 4 * ux, fill=tone(i), outline="")
            labels = [str(i + 1) for _, _, i in spots]
            ends = [k in (0, last) for k in range(len(pts))]
            fonts = [17 if e else 13 for e in ends]
            sizes = [(_line_width(t, f, "semi") + 4, f + 3) for t, f in zip(labels, fonts)]
            radii = [9 if k == 0 else 7 if e else 4 for k, e in enumerate(ends)]
            where = _place_numbers(pts, sizes, radii, self.map_box)
            for (px, py), (x, y), r, (w, hh) in zip(pts, where, radii, sizes):
                if math.hypot(x - px, y - py) > r + max(w, hh) / 2.0 + 6:
                    c.create_line(px, py, x, y, fill=MID)
            for (x, y), (w, hh) in zip(where, sizes):
                c.create_rectangle(x - w / 2.0, y - hh / 2.0, x + w / 2.0, y + hh / 2.0, outline="", fill=BG)
            for k, (x, y) in enumerate(pts):
                if k == 0:                              # start: a solid square in a frame
                    c.create_rectangle(x - 9, y - 9, x + 9, y + 9, outline=tint, fill=BG, width=1)
                    c.create_rectangle(x - 5, y - 5, x + 5, y + 5, outline=tint, fill=tint)
                elif k == last:                         # end: a hollow square
                    c.create_rectangle(x - 6, y - 6, x + 6, y + 6, outline=tint, fill=BG, width=2)
                else:
                    c.create_rectangle(x - 3, y - 3, x + 3, y + 3, outline=BG, fill=tint)
            for (x, y), t, f in zip(where, labels, fonts):
                c.create_text(x, y, text=t, fill=tint, font=_semi_px(f))
            return segments

        def _logbook(self, entries, empty, lines, tint):
            """Two even columns of up to five islands: the coordinate large and light, the rest tiny beside it."""
            c = self.cv
            n = len(entries)
            lines.append(self._hairline(24, LY, W - 24, 80))
            if not n:
                px, rows = self._two_lines(empty[0], W - 48, (37, 34, 31, 28, 25, 22), "light")
                for k, text in enumerate(rows):
                    c.create_text(24, LY + 64 + k * px * 1.35, anchor="w", text=text, fill=BIG_COLOR,
                                  font=_big_font(px))
                c.create_text(24, LY + 64 + len(rows) * px * 1.35, anchor="nw", text=empty[1], fill=LABEL,
                              font=(SEGOE, 10), width=W - 48)
                return
            rows = (n + 1) // 2
            for k, e in enumerate(entries):
                x, y0 = 24 + (k // rows) * 288, LY + (k % rows) * LOG_ROW
                y = y0 + LOG_ROW / 2.0
                first, end = k == 0, k == n - 1
                if k % rows < 4:                        # the fifth row ends at the line of the footer
                    lines.append(self._hairline(x, y0 + LOG_ROW, x + 264, 100 + 30 * (k % rows)))
                if first or end:
                    c.create_rectangle(x, y - 10, x + 21, y + 10, outline=tint, fill=tint if first else BG, width=1)
                c.create_text(x + 10.5, y, text=str(k + 1), fill=BG if first else tint if end else LABEL,
                              font=_semi_px(13))
                sure = e.get("sure", True)
                c.create_text(x + 30, y, anchor="w", text=e["grid"] + ("" if sure else "?"),
                              fill=tint if sure else MID, font=_big_font(27))
                px, text = self._sized(e["name"], 159, (13, 12, 11), "text")
                c.create_text(x + 105, y - 9, anchor="w", text=text, fill=tint, font=(SEGOE, -px))
                region = self._cut(e["region"], 116, lambda s: _line_width(s, 11))
                c.create_text(x + 105, y + 10, anchor="w", text=region, fill=LABEL, font=(SEGOE, 8))
                c.create_text(x + 264, y + 10, anchor="e", text=e["time"], fill=LABEL, font=(SEGOE, 8))

        def show_history(self, entries, seconds=None, menu=None):
            entries = list(entries)[:sma.HISTORY_MAX]
            hist = (menu or {}).get("history") or {
                "count": len(entries), "max": sma.HISTORY_MAX, "sort": None, "sort_label": "", "length": None,
                "actions": [], "empty": ("", "")}
            key = (hist["sort"], tuple(e["grid"] for e in entries))
            ask = max([a["confirm"] for a in hist["actions"]] or [0])
            opened = not self.visible
            # moving between the two actions redraws the page without the entrance
            entering = opened or self.view != "history" or key != self.route_key
            self._stop()
            self._reset(HIST_PAGE_H)
            self.view = "history"
            self.route_key = key
            c = self.cv
            lines = []
            tint = MID if ask == 2 else WHITE           # before the last press everything else steps back
            self._page_head(tr("hist_title"), (menu or {}).get("version"), (), lines)
            segments = self._chart(entries, tint)
            self._instruments(hist, lines, tint)
            self._logbook(entries, hist["empty"], lines, tint)
            if menu:
                lines.append(self._hairline(0, HIST_PAGE_H - 44, W, 200))
                self._key_bar(menu["nav"], HIST_PAGE_H - 22)
            if ask:                                     # the whole window is framed while a question is open
                b = 2 if ask == 1 else 6
                for box in ((0, 0, W, b), (0, HIST_PAGE_H - b, W, HIST_PAGE_H), (0, 0, b, HIST_PAGE_H),
                            (W - b, 0, W, HIST_PAGE_H)):
                    c.create_rectangle(*box, fill=WHITE, outline="")
            seg_ms = 500.0 / max(1, len(segments))

            def route(t):
                # the route draws itself at 200-700 ms from its first island to the last
                for k, (o, x0, y0, x1, y1) in enumerate(segments):
                    f = max(0.0, min(1.0, (t - 200) / seg_ms - k))
                    c.coords(o, x0, y0, x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
            self._open_page(seconds, lines, entering, opened, 720, route)

    # ------------------------------------------------------------------------
    # Intro
    # ------------------------------------------------------------------------
    class Splash:
        sound = None
        W, H = 760, 420

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.loaded = False
            self.done = False
            self.t_loaded = None
            self.shown = None
            self.count_text = None
            self.status = tr("loading")
            self.islands = max(1, len(sma.INFO))
            self.count_end = None
            self.win = tk.Toplevel(root)
            w = self.win
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.attributes("-alpha", 0.0)
            x = mon["left"] + (mon["width"] - self.W) // 2
            y = mon["top"] + (mon["height"] - self.H) // 2
            w.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
            w.configure(bg=BG)
            self.cv = tk.Canvas(w, width=self.W, height=self.H, bg=BG, highlightthickness=0)
            self.cv.pack()
            self.chain = FrameChain(w)
            self.grain = _Grain(tk)
            self._build()
            self.root = w                   # for the fallback via sma.Overlay._no_focus in older program versions
            try:
                sma.no_focus(w)
            except AttributeError:
                sma.Overlay._no_focus(self)
            self.chain.start(16, self._frame)

        def _build(self):
            c = self.cv
            Wd, Hd = self.W, self.H
            self.grain.lay(c, Wd, Hd)
            c.create_text(24, 24, anchor="w", text=_spaced("MAP ANALYZER"), fill=LABEL, font=(SEGOE, 8))
            c.create_text(Wd - 24, 24, anchor="e", text="v" + sma.APP_VERSION, fill=LABEL, font=(SEGOE, 8))
            self.count = c.create_text(Wd // 2, 190, text="0", fill=BIG_COLOR, font=_big_font(200))
            self.stat = c.create_text(Wd // 2, 322, text=self.status, fill=LABEL, font=(SEGOE, 9))
            self.keys_hint = c.create_text(Wd // 2, 342, text=tr("hotkeys_splash"), fill=LABEL, font=(SEGOE, 8),
                                        state="hidden")
            c.create_text(Wd - 24, Hd - 20, anchor="e", text=_spaced("by FLUGZAHN", 14, caps=False),
                          fill=LABEL, font=(SEGOE, 8))
            c.create_line(0, Hd - 3, Wd, Hd - 3, fill=LINE)
            self.progress = c.create_line(0, Hd - 3, 1, Hd - 3, fill=WHITE)

        def finish_loading(self, status):
            first = not self.loaded
            self.loaded = True
            self.status = status
            n = _digits(status)
            if n is not None:
                self.count_end = n
            if first:
                self.t_loaded = None
                if self.sound:
                    self.sound.play("ready")

        def _frame(self, t):
            c = self.cv
            if self.loaded and self.t_loaded is None:
                self.t_loaded = t
            if self.loaded:
                prog = 1.0
                if self.count_end is not None:
                    count = self.count_end
                else:
                    count = int(self.islands * min(0.9, self.t_loaded / 2667.0))
            else:
                prog = min(0.9, t / 2667.0)
                count = int(self.islands * prog)
            text = str(count)
            if text != self.count_text:
                self.count_text = text
                c.itemconfig(self.count, text=text)
            c.coords(self.progress, 0, self.H - 3, max(1, int(self.W * prog)), self.H - 3)
            if self.loaded:
                if self.shown != self.status:     # finish_loading may be called more than once
                    self.shown = self.status
                    c.itemconfig(self.stat, text=self.status, fill=WHITE)
                    c.itemconfig(self.keys_hint, state="normal")
            else:
                c.itemconfig(self.stat, text=self.status + "." * (int(t // 250) % 4))
            a = ALPHA
            if t < 250:
                a = ALPHA * t / 250.0
            if self.t_loaded is not None:
                fade_at = max(2500.0, self.t_loaded + 900.0)
                if t >= fade_at:
                    k = (t - fade_at) / 300.0
                    if k >= 1:
                        self._finish()
                        return False
                    a = ALPHA * (1.0 - k)
            self.win.attributes("-alpha", max(0.0, min(ALPHA, a)))
            return True

        def _finish(self):
            if self.done:
                return
            self.done = True
            self.chain.stop()
            self.win.destroy()
            self.on_done()

    return Overlay, Splash, Sound
