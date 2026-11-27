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

W, H, H_STRIP = 600, 340, 420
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
HX0, HY0, HP = 364, 80, 8    # history view: large dot matrix
MENU_H = 66                  # F10 menu: the history window grows at the bottom by this much
AXIS_C = (0, 5, 10, 15, 20, 25)   # A, F, K, P, U, Z and 1, 6, 11, 16, 21, 26


def _big_font(px):
    """Large digits: Segoe UI Light, or (fallback) slightly smaller Segoe UI."""
    if FONT_VARIANT == "light":
        return (LIGHT, -int(px))
    return (SEGOE, -int(round(px * 112 / 128.0)))


def _semibold(pt):
    """Semibold; in the fallback bold Segoe UI (in case Tk on Windows cannot resolve "Segoe UI Semibold")."""
    return (SEMIBOLD, pt) if FONT_VARIANT == "light" else (SEGOE, pt, "bold")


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
        def _matrix_field(self, cell, p=MP):
            """26x26 dot matrix as a BGRA array: dots in line gray, row and column of the cell in mid gray."""
            n = 25 * p + 1
            bgra = np.zeros((n, n, 4), np.uint8)
            d = _rgb(LINE)[0]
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

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None):
            self._stop()
            self.view = "result"
            c = self.cv
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            has_strip = bool(history) and len(history) > 1
            h = H_STRIP if has_strip else H
            cell = _cell(grid)
            self._reset(h)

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

            # strip of the last scans
            if has_strip:
                lines.append(self._hairline(0, H + 4, W, 160))
                self._strip(history)

            self.cv.tag_raise(coord)
            self._show(seconds)
            self._entrance(lines, 380)
            self._play("sure" if sure else "unsure")

        def _coord_small(self, x, y, grid, is_sure, px, col, anchor="w"):
            """Coordinate in Light (strip, history); unsure ones get ' ?' in the same text and a dashed frame."""
            c = self.cv
            t = grid if is_sure else grid + " ?"
            c.create_text(x, y, anchor=anchor, text=t, fill=col, font=_big_font(px))
            if not is_sure:
                kb = _coord_width(t, _big_px(px)) * 1.2
                hh = _big_px(px) * 0.5
                c.create_rectangle(x - 7, y - hh - 4, x + kb + 7, y + hh + 4, outline=col, width=1, dash=(3, 2))

        def _strip(self, history):
            """One row: five coordinates side by side, below them name, region and time."""
            c = self.cv
            for i, e in enumerate(history[:5]):
                x = 24 + i * 112
                col = BIG_COLOR if i == 0 else MID
                self._coord_small(x, H + 28, e["grid"], e["sure"], 27, col)
                c.create_text(x, H + 56, anchor="w", text=_fit(e["name"], 104, 8, 0.55),
                              fill=WHITE if i == 0 else LABEL, font=(SEGOE, 8))
                # time first, so only the region gets shortened
                c.create_text(x, H + 72, anchor="w", text=_fit(e["time"] + "  " + e["region"], 104, 8, 0.55),
                              fill=LABEL, font=(SEGOE, 8))

        def _menu_panel(self, menu, h, lines):
            """F10 menu: hairline key caps in two rows of three, below them the status line and the version."""
            c = self.cv
            y0 = H - 38
            lines.append(self._hairline(24, y0, W - 24, 260))
            col = (W - 48) / 3.0
            for i, (key, label) in enumerate(menu["keys"]):
                x = 24 + (i % 3) * col
                y = y0 + 20 + (i // 3) * 24
                kw = _width_small(key, 8) + 12
                c.create_rectangle(x, y - 9, x + kw, y + 9, outline=BORDER, width=1)
                c.create_text(x + kw / 2.0, y, text=key, fill=WHITE, font=(SEGOE, 8))
                c.create_text(x + kw + 8, y, anchor="w", text=_fit(label, col - kw - 14, 8), fill=MID,
                              font=(SEGOE, 8))
            y1 = h - 42
            lines.append(self._hairline(24, y1, W - 24, 360))
            ys = h - 22
            version = menu["version"]
            c.create_text(W - 24, ys, anchor="e", text=version, fill=LABEL, font=(SEGOE, 8))
            x, room = 24.0, W - 24 - _width_small(version, 8) - 24 - 24
            # a fourth pair (collecting screenshots) first narrows the gaps, then moves the pairs closer
            # (the width estimate runs about a fifth wide), and only then cuts
            needs = []
            for label, value in menu["status"]:
                lab_ = _spaced(label, 10)
                needs.append(_width_small(lab_, 8, 0.74 if lab_ != label.upper() else 0.68) + 10 + _width_small(value, 8))
            gap = 28 if sum(needs) + 28 * (len(needs) - 1) <= room else \
                max(12.0, (room - sum(needs)) / max(1, len(needs) - 1))
            total = sum(needs) + gap * (len(needs) - 1)
            squeeze = 1.0 if total <= room else max(0.82, room / total)   # positions only, never the type
            for label, value in menu["status"]:
                lab = _spaced(label, 10)
                spaced = lab != label.upper()
                lw = _width_small(lab, 8, 0.74 if spaced else 0.68)   # spaced capitals run wider than the estimate
                need = lw + 10 + _width_small(value, 8)
                if need * squeeze > room + 0.5:              # rounding: the squeeze fills the room exactly
                    value = _fit(value, max(0.0, (room - lw - 10) / 0.88), 8)
                    need = lw + 10 + _width_small(value, 8)
                c.create_text(x, ys, anchor="w", text=lab, fill=LABEL, font=(SEGOE, 8))
                c.create_text(x + lw * squeeze + 10, ys, anchor="w", text=value, fill=WHITE, font=_semibold(8))
                step = (need + gap) * squeeze
                x += step
                room -= step

        def show_history(self, history, seconds=None, menu=None):
            self._stop()
            self.view = "history"
            c = self.cv
            entries = list(history[:5])
            h = H + MENU_H if menu else H
            self._reset(h)
            if entries:
                c.create_text(24, HEAD_Y, anchor="w", text=tr("history_sub", n=len(entries)), fill=LABEL,
                              font=(SEGOE, 8))
            lines = [self._hairline(0, HEAD_LINE, W, 0)]
            if not entries:
                # empty history: the message in the large light digits font, the hint below it
                avail = HX0 - 30 - 24
                hp = _big_px(26)
                head = tr("no_scan_yet")
                c.create_text(24, 80, anchor="nw", text=head, fill=BIG_COLOR, font=_big_font(26), width=avail)
                # generous estimate: capitals in Segoe UI Light are wider than the average 0.58 em
                rows = max(1, int(math.ceil(_text_width(head, hp, 0.72) / float(avail))))
                c.create_text(24, 80 + rows * int(hp * 1.33) + 12, anchor="nw", text=tr("no_scan_sub"), fill=MID,
                              font=(SEGOE, 9), width=avail)
            for i, e in enumerate(entries):
                y = 80 + i * 50
                is_sure = e["sure"]
                col = BIG_COLOR if is_sure else MID
                self._coord_small(24, y, e["grid"], is_sure, 37, col)
                free = HX0 - 30 - 176
                c.create_text(176, y - 8, anchor="w", text=_fit("%d  %s" % (i + 1, e["name"]), free, 8, 0.55),
                              fill=WHITE, font=(SEGOE, 8))
                c.create_text(176, y + 8, anchor="w",
                              text=_fit(_short(e["region"], 18) + "  " + e["time"], free, 8, 0.55),
                              fill=LABEL, font=(SEGOE, 8))
                if i < len(entries) - 1:
                    lines.append(self._hairline(24, y + 25, HX0 - 30, 40 + 40 * i))
            if menu:
                self._menu_panel(menu, h, lines)
            else:
                c.create_text(W - 24, FOOT_Y, anchor="e", text=tr("history_footer"), fill=LABEL, font=(SEGOE, 8))

            # large dot matrix with axes and route
            if self.history_image is None:
                self.history_image = self.tk.PhotoImage(data=_png(self._matrix_field(None, HP)), format="PNG")
            c.create_image(HX0, HY0, anchor="nw", image=self.history_image)
            self._axes(HX0, HY0, HP, None)
            self.map_box = (HX0 - 3, HY0 - 3, HX0 + 25 * HP + 3, HY0 + 25 * HP + 3)
            points = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z is not None:
                    points.append((i, HX0 + z[0] * HP, HY0 + z[1] * HP, e["sure"]))
            points.reverse()            # route from oldest to newest
            segments = []
            for k in range(len(points) - 1):
                _, x0, y0, _ = points[k]
                _, x1, y1, _ = points[k + 1]
                segments.append((c.create_line(x0, y0, x0, y0, fill=MID, state="hidden"), x0, y0, x1, y1))
            marks = []
            for i, x, y, is_sure in points:
                q = c.create_rectangle(x - 11, y - 11, x + 11, y + 11, outline=WHITE,
                                       fill=WHITE if is_sure else BG, state="hidden")
                n = c.create_text(x, y, text=str(i + 1), fill=BG if is_sure else WHITE,
                                  font=(MONO, -12, "bold"), state="hidden")
                marks.append((q, n))
            seg_ms = 500.0 / max(1, len(segments)) if segments else 500.0

            def route(t):
                # route at 200-700 ms: segment by segment, each marker appears when the line reaches it
                if t >= 200:
                    q = (t - 200) / seg_ms
                    for k, (o, x0, y0, x1, y1) in enumerate(segments):
                        f = max(0.0, min(1.0, q - k))
                        if f > 0:
                            c.coords(o, x0, y0, x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
                            c.itemconfig(o, state="normal")
                    reached = int(q) + 1 if segments else len(marks)
                    for k, (qq, n) in enumerate(marks):
                        if k < reached or t >= 700:
                            c.itemconfig(qq, state="normal")
                            c.itemconfig(n, state="normal")
            self._show(seconds)
            self._entrance(lines, 720, route)
            self._play("open")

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
