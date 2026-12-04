# -*- coding: utf-8 -*-
"""Skin "einschlag": a hit that lands like a hit.

One motion idea: impact, then instant stillness. Black, white and signal yellow;
huge coordinate in Bahnschrift, island name in Impact, slanted data chips.

No full-screen flash: the impact is a white bar at the height of the coordinate
(33 ms) and a yellow border around the window (80 ms); the coordinate is in its
final position and size from the first frame. After 400 ms everything is still.

Shake: the window's outer top corner must stay 24 px from the monitor edge in every
frame, so the content shakes (canvas.move on everything), not the window itself.
It looks the same, because the window is borderless and black.
"""
import math
import random

import cv2
import numpy as np

from .sound import (SoundBase, glide, highpass, envelope, mix, normalize, noise,
                    sine, lowpass)
from .frames import FrameChain
from .sonar import _place_numbers

NAME = "impact"
TITLE = "Impact"
LOOPS = {"scanning": 9}          # only the scan's running light loops; result, history and message stand still

# ----------------------------------------------------------------------------
# Colours and fonts
# ----------------------------------------------------------------------------
BLACK, WHITE, YELLOW, SIGNAL_RED, GREY, SURFACE = "#0a0a0c", "#ffffff", "#ffe500", "#ff2d2d", "#8c8c8c", "#17171a"
GREY_LIGHT = "#b4b4b4"           # any text below 10 pt (contrast above 8:1 on black and on the surface colour)
YELLOW_DARK = "#2e2b0a"          # running-light bars that are switched off
TRACK = "#2a2a2e"                # empty bar track
BAND = "#3d3700"                 # row and column of the cell on the world map
GRID_LINE_LIGHT = (66, 66, 72)   # every fifth line of the world map
GRID_LINE = (36, 36, 41)

F_NAME = "Impact"
F_COORD = "Bahnschrift"
F_MONO = "Consolas"              # times of day and keys (it has the arrows)

W, H = 580, 360
BAR_H = 40                       # bar with the navigation keys at the bottom of both pages
MENU_PAGE_H = 364                # menu and "Move overlay", whatever the number of rows
MENU_TOP, MENU_ROWS_H = 56, 226  # first row, height shared by all rows
ROW_ON = 66                      # pitch of the selected row
HIST_PAGE_H = 630                # history page, the same for every number of islands
MX, MY, MC = 32, 48, 11          # its map: left, top, size of a cell
MG = MC * 26
IX0, IX1 = 342, 564              # fill level, length and the two actions: left and right edge
SORT_Y0 = 138
CLEAR_Y0, CLEAR_Y1 = 258, 334
LY, LOG_ROW, LOG_H, LOG_ROWS = 360, 45, 41, 5    # logbook: top, pitch and height of its plates, plates per column
LOWER = 0.82                     # _estimate_width runs about a fifth wide for lower case
SLANT = math.tan(math.radians(12))

# Layout of the result view
K_X, K_BASELINE = 16, 215        # coordinate: left edge, baseline
K_ANCHOR_Y = 235                 # bottom of the text box (baseline + descender)
K_CAP_HEIGHT = 70                # cap height at 72 pt (96 px)
TH_X, TH_Y, TH_W, TH_H = 16, 228, 150, 104       # thumbnail, bottom left
MAP_X, MAP_Y, MAP_S = 182, 226, 104              # world map to its right (with a 2 px yellow border)
CH_X0, CH_X1, CH_Y0 = 330, 550, 84               # chip column on the right


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _ppm(rgb_arr):
    a = np.ascontiguousarray(rgb_arr, dtype=np.uint8)
    return b"P6 %d %d 255\n" % (a.shape[1], a.shape[0]) + a.tobytes()


def _estimate_width(text, pt):
    """Upper estimate of the text width in px (bold Liberation Sans; Bahnschrift is narrower)."""
    em = pt * 96 / 72.0
    b = 0.0
    for ch in text:
        if ch.isdigit():
            b += 0.556
        elif ch in "-":
            b += 0.333
        elif ch == " ":
            b += 0.278
        elif ch == "?":
            b += 0.611
        elif ch in "MW":
            b += 0.833
        else:
            b += 0.722
    return b * em


def _width_impact(text, pt):
    """Cautious width estimate for real Impact (wider than common fallback fonts)."""
    em = pt * 96 / 72.0
    b = 0.0
    for ch in text:
        if ch in "MW\u0416\u0428\u0429\u042e\u041c\u0424\u042b":
            b += 0.80
        elif ch in "IJ1":
            b += 0.32
        elif ch in " '.,":
            b += 0.25
        else:
            b += 0.60
    return b * em


def _width_mono(text, pt):
    return len(text) * 0.6 * pt * 96 / 72.0


def _blend(a, b, f):
    return "#%02x%02x%02x" % tuple(int(round(u + (v - u) * f)) for u, v in zip(_rgb(a), _rgb(b)))


def _parallelogram(x0, y0, x1, y1):
    """Rectangle slanted 12 degrees to the right (top edge shifted right)."""
    s = (y1 - y0) * SLANT
    return (x0 + s, y0, x1 + s, y0, x1, y1, x0, y1)


def _exit_distance(cx, cy, ex, ey, box):
    """Distance from point (cx, cy) in direction (ex, ey) to the edge of the rectangle box."""
    x0, y0, x1, y1 = box
    t = []
    if ex > 1e-9:
        t.append((x1 - cx) / ex)
    elif ex < -1e-9:
        t.append((x0 - cx) / ex)
    if ey > 1e-9:
        t.append((y1 - cy) / ey)
    elif ey < -1e-9:
        t.append((y0 - cy) / ey)
    t = [v for v in t if v >= 0]
    return min(t) if t else 0.0


# ----------------------------------------------------------------------------
# Sound (at most 400 ms, peak within the first 80 ms, little energy above 4 kHz)
# ----------------------------------------------------------------------------
RATE = 44100


def _bandpass_sweep(x, f0, f1, q=2.5):
    """Band-pass filter (RBJ, constant peak gain) with an exponentially sweeping centre."""
    n = len(x)
    y = np.zeros(n)
    x1 = x2 = y1 = y2 = 0.0
    for i in range(n):
        f = f0 * (f1 / float(f0)) ** (i / float(max(1, n - 1)))
        w = 2 * math.pi * f / RATE
        al = math.sin(w) / (2 * q)
        c = math.cos(w)
        a0 = 1 + al
        b0, b2 = al / a0, -al / a0
        a1, a2 = -2 * c / a0, (1 - al) / a0
        v = x[i]
        o = b0 * v + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, o
        y[i] = o
    return y


def _decay(x, end_level=0.35):
    """Linearly falling envelope from 1 to end_level: the peak is at the start."""
    return x * np.linspace(1.0, end_level, len(x))


def _click(ms=20, seed=3, hp=2000, tp=3800):
    return envelope(lowpass(highpass(noise(ms, seed), hp), tp), 0.3, ms * 0.8, "exp")


def _shimmer(freqs, ms, decay_ms, part=0.2):
    s = mix(*[sine(f, ms) * part for f in freqs])
    return envelope(s, 3, decay_ms, "exp")


def _hit(f0, f1, shimmer, ms_thump=110, ms_shimmer=250):
    thump = envelope(glide(f0, f1, ms_thump), 3, ms_thump * 0.75, "exp")
    return mix(_click() * 0.55, thump, _shimmer(shimmer, ms_shimmer, ms_shimmer * 0.95))


def _fade(x):
    """Fade in and out over 5 ms each (first/last millisecond stays below 20 % of the peak)."""
    return envelope(x, 5, 6, "cos")


def k_scan():
    x = _bandpass_sweep(noise(140, 11), 400, 3000, 5.0)
    return normalize(envelope(_decay(x, 0.15), 8, 35, "cos"), -18.0)


def k_sure():
    return normalize(_fade(highpass(_hit(170, 95, (2100, 2900, 3700)), 85)), -14.0)


def k_unsure():
    n = int(RATE * 0.18)
    t = np.arange(n) / float(RATE)
    f = 600 * (200 / 600.0) ** (t / t[-1])
    phase = np.cumsum(f) / RATE
    saw = 2 * (phase % 1.0) - 1
    return normalize(envelope(_decay(lowpass(saw, 1800), 0.3), 6, 60, "cos"), -20.0)


def k_ready():
    a = _hit(200, 110, (1800, 2500), 80, 170)
    b = _hit(260, 140, (2600, 3400), 80, 200)
    pause = np.zeros(int(RATE * 0.12))
    pair = mix(a, np.concatenate([pause, b * 0.8]))
    return normalize(_fade(lowpass(lowpass(highpass(pair, 90), 4000), 4000)), -14.0)


def k_none():
    thump = envelope(sine(130, 90), 4, 70, "exp")
    dull = envelope(lowpass(noise(90, 21), 500), 3, 70, "exp") * 0.35
    return normalize(_fade(highpass(mix(thump, dull), 90)), -16.0)


def k_open():
    return normalize(envelope(_bandpass_sweep(noise(80, 31), 600, 2500, 1.8), 10, 30, "cos"), -20.0)


def k_close():
    return normalize(envelope(_bandpass_sweep(noise(80, 32), 2500, 600, 1.8), 10, 30, "cos"), -20.0)


def k_switch():
    tone = envelope(sine(1500, 40), 3, 28, "exp")
    return normalize(_fade(mix(_click(10, 41, 2000, 3500) * 0.5, tone)), -18.0)


def k_quit():
    tone = envelope(glide(800, 300, 150), 5, 100, "exp")
    return normalize(highpass(tone, 120), -18.0)


SOUNDS = {"ready": k_ready, "scan": k_scan, "sure": k_sure, "unsure": k_unsure, "none": k_none,
           "open": k_open, "close": k_close, "switch": k_switch, "quit": k_quit}


# ----------------------------------------------------------------------------
# Images (computed once per view)
# ----------------------------------------------------------------------------
def _world_map(side_len, edge):
    """Square world map A-Z x 1-26 as an RGB image, grid only (marker and bands are drawn on the canvas)."""
    img = np.zeros((side_len, side_len, 3), np.uint8)
    img[:] = _rgb(SURFACE)
    inner = side_len - 2 * edge
    step = inner / 26.0
    for k in range(27):
        p = edge + int(round(k * step))
        p = min(p, side_len - edge - 1)
        tint = GRID_LINE_LIGHT if k % 5 == 0 else GRID_LINE
        img[edge:side_len - edge, p] = tint
        img[p, edge:side_len - edge] = tint
    if edge:
        img[:edge, :] = _rgb(YELLOW)
        img[-edge:, :] = _rgb(YELLOW)
        img[:, :edge] = _rgb(YELLOW)
        img[:, -edge:] = _rgb(YELLOW)
    return img


def _thumbnail(thumb, b, h, edge=3):
    """Thumbnail 130x95 RGB -> b x h in original colours, yellow border."""
    t = np.asarray(thumb, dtype=np.uint8)
    t = cv2.resize(t, (b - 2 * edge, h - 2 * edge), interpolation=cv2.INTER_AREA)
    out = np.zeros((h, b, 3), np.uint8)
    out[:] = _rgb(YELLOW)
    out[edge:h - edge, edge:b - edge] = t
    return out


def _cell(grid):
    try:
        parts = grid.split("-")
        return ord(parts[0].strip().upper()) - 65, int(parts[1]) - 1
    except Exception:
        return None


def setup(sma):
    tr = sma.tr
    _short = sma._short

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    def color_for(color):
        if color == sma.RED:
            return SIGNAL_RED
        if color == sma.CYAN:
            return WHITE
        return YELLOW

    # ------------------------------------------------------------------------
    class Overlay(sma.Overlay):
        sound = None

        def __init__(self, tk, mon):
            self.tk = tk
            self.w, self.h = W, H
            self.spot = (mon, "r")
            self.view = None
            self.visible = False
            self.hide_job = None
            self.pulse_job = None
            self.origin = (0, 0)
            self.map_box = None
            self.root = tk.Tk()
            r = self.root
            r.overrideredirect(True)
            r.attributes("-topmost", True)
            r.attributes("-alpha", 1.0)
            r.configure(bg=BLACK)
            self.place(mon, "r")
            self.cv = tk.Canvas(r, width=W, height=H, bg=BLACK, highlightthickness=0)
            self.cv.pack()
            self.images = {}
            self.offset = [0, 0]
            self.route_key = None     # what the history page showed last
            self.asked = 0            # step of the question it showed last
            r.withdraw()
            r.update_idletasks()
            self._no_focus()
            self.chain = FrameChain(self.root)

        # --- Window
        def place(self, mon, side="r"):
            self.spot = (mon, side)
            m = 24
            x = mon["left"] + (mon["width"] - self.w - m if side == "r" else m)
            y = mon["top"] + m
            self.origin = (x, y)
            self.root.geometry("%dx%d+%d+%d" % (self.w, self.h, x, y))

        def _resize(self, w, h):
            if (w, h) != (self.w, self.h):
                self.w, self.h = w, h
                self.cv.config(width=w, height=h)
            self.place(*self.spot)

        def _reset(self, w, h):
            """Common start of every view: stop animations, clear, set size."""
            self.chain.stop()
            if self.hide_job:
                self.root.after_cancel(self.hide_job)
                self.hide_job = None
            self.cv.delete("all")
            self.images = {}
            self.offset = [0, 0]
            self.map_box = None
            self._resize(w, h)
            self.cv.create_rectangle(0, 0, w, h, fill=BLACK, outline="", tags=("ruett", "grund"))

        def _shake(self, dx, dy):
            """Move the content to offset (dx, dy) relative to its rest position."""
            mx, my = dx - self.offset[0], dy - self.offset[1]
            if mx or my:
                self.cv.move("ruett", mx, my)
                self.offset = [dx, dy]

        def _border_frame(self, tint, w, h, weight=4):
            """Border around the window (does not shake); returns the four rectangles."""
            c = self.cv
            s = weight
            return [c.create_rectangle(0, 0, w, s, fill=tint, outline=""),
                    c.create_rectangle(0, h - s, w, h, fill=tint, outline=""),
                    c.create_rectangle(0, s, s, h - s, fill=tint, outline=""),
                    c.create_rectangle(w - s, s, w, h - s, fill=tint, outline="")]

        def _show(self, seconds):
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self._no_focus()
            self.visible = True
            if seconds:
                self.hide_job = self.root.after(int(seconds * 1000), self.hide)

        def hide(self):
            was_visible = self.visible
            self.chain.stop()
            if self.hide_job:
                self.root.after_cancel(self.hide_job)
                self.hide_job = None
            self.visible = False
            self.root.withdraw()
            if was_visible and self.sound:
                self.sound.play("close")

        # --- Scan
        def show_scanning(self):
            self._reset(W, H)
            self.view = "scanning"
            c = self.cv
            c.create_text(W // 2, 148, text="SCANNING", fill=WHITE, font=(F_NAME, 20), tags="ruett")
            bar = []
            for i in range(3):
                x0 = W // 2 - 105 + i * 72
                bar.append(c.create_polygon(*_parallelogram(x0, 182, x0 + 60, 198), fill=YELLOW_DARK,
                                               outline="", tags="ruett"))
            c.create_text(W - 16, H - 12, anchor="e", text=_short(tr("footer"), 52), fill=GREY_LIGHT,
                          font=(F_COORD, 8), tags="ruett")
            self._show(None)

            def frame(t):
                lit = int(t // 120) % 3
                for i, b in enumerate(bar):
                    c.itemconfig(b, fill=YELLOW if i == lit else YELLOW_DARK)
            self.chain.start(120, frame)
            if self.sound:
                self.sound.play("scan")

        # --- Message
        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            mh = 196
            self._reset(W, mh)
            self.view = "message"
            c = self.cv
            tint = color_for(color)
            # accent bar on the left: narrow, top shifted 26 px to the right
            c.create_polygon(*_parallelogram(16, 28, 26, 150), fill=tint, outline="", tags="ruett")
            accent_right = 26 + 122 * SLANT           # top right corner of the bar
            tx = int(accent_right + 12)                  # title sits 12 px away from the bar
            if kind == "none":
                # icon: large struck-through circle in yellow (nothing found)
                mx, my, r = 112, 92, 44
                c.create_oval(mx - r, my - r, mx + r, my + r, outline=YELLOW, width=6, tags="ruett")
                d = r * 0.707
                c.create_line(mx - d, my + d, mx + d, my - d, fill=YELLOW, width=6, tags="ruett")
                tx = 178
            elif kind == "switch":
                # icon: two slanted fields (screens), the active one yellow
                for i in range(2):
                    x0 = 62 + i * 52
                    active = (i == 1)
                    c.create_polygon(*_parallelogram(x0, 62, x0 + 40, 122), fill=YELLOW if active else BLACK,
                                     outline=YELLOW if active else GREY, width=2, tags="ruett")
                tx = 178
            if ms is not None:
                c.create_text(W - 16, 20, anchor="e", text="%d ms" % ms, fill=GREY_LIGHT, font=(F_COORD, 9),
                              tags="ruett")
            head_item = c.create_text(tx, 34, anchor="nw", text=head.upper(), fill=tint, font=(F_NAME, 24),
                                 width=W - tx - 24, tags="ruett")
            c.create_text(tx, 98, anchor="nw", text=sub, fill=WHITE, font=(F_COORD, 11), width=W - tx - 24,
                          tags="ruett")
            c.create_text(W - 16, mh - 14, anchor="e", text=_short(tr("footer"), 52), fill=GREY_LIGHT,
                          font=(F_COORD, 8), tags="ruett")
            self._show(seconds)
            if kind == "none":
                # dull, empty thud: yellow border for 80 ms, small shake (2 px)
                border_rects = self._border_frame(YELLOW, W, mh)
                stoss = ((2, -1), (-2, 1), (1, 0), (0, 0))

                def frame(t):
                    if t >= 80:
                        for n in border_rects:
                            c.itemconfig(n, state="hidden")
                    i = int(t // 16)
                    self._shake(*(stoss[i] if i < len(stoss) else (0, 0)))
                    return t < 96
                self.chain.start(16, frame)
            elif kind == "switch":
                # switch: the heading slides in 40 px from the right
                c.move(head_item, 40, 0)
                pos = [40.0]

                def frame(t):
                    k = min(1.0, t / 140.0)
                    target = 40.0 * (1 - k) ** 3
                    c.move(head_item, target - pos[0], 0)
                    pos[0] = target
                    return t < 140
                self.chain.start(16, frame)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name and self.sound:
                self.sound.play(sound_name)

        # --- World map in the result view
        def _result_map(self, grid, accent, sure):
            c = self.cv
            self.images["karte"] = self.tk.PhotoImage(data=_ppm(_world_map(MAP_S, 2)), format="PPM")
            c.create_image(MAP_X, MAP_Y, anchor="nw", image=self.images["karte"], tags="ruett")
            self.map_box = (MAP_X, MAP_Y, MAP_X + MAP_S, MAP_Y + MAP_S)
            i0, i1 = MAP_X + 2, MAP_X + MAP_S - 2            # inner area (x)
            j0, j1 = MAP_Y + 2, MAP_Y + MAP_S - 2            # inner area (y)
            cw = (MAP_S - 4) / 26.0
            cell = _cell(grid)
            col_i, row_i = cell if cell else (-9, -9)
            # axes: A F K P U Z and 1 6 11 16 21 26, plus the cell's own values highlighted
            for k in (0, 5, 10, 15, 20, 25):
                if abs(k - col_i) > 3:          # close to the cell, its own value is shown instead
                    c.create_text(i0 + (k + 0.5) * cw, MAP_Y + MAP_S + 11, text=chr(65 + k), fill=GREY_LIGHT,
                                  font=(F_COORD, 8), tags="ruett")
                if abs(k - row_i) > 3:
                    c.create_text(MAP_X + MAP_S + 6, j0 + (k + 0.5) * cw, anchor="w", text=str(k + 1), fill=GREY_LIGHT,
                                  font=(F_COORD, 8), tags="ruett")
            if cell is None:
                return
            cx0, cx1 = i0 + col_i * cw, i0 + (col_i + 1) * cw
            cy0, cy1 = j0 + row_i * cw, j0 + (row_i + 1) * cw
            c.create_text((cx0 + cx1) / 2.0, MAP_Y + MAP_S + 11, text=chr(65 + col_i), fill=accent,
                          font=(F_COORD, 9, "bold"), tags="ruett")
            c.create_text(MAP_X + MAP_S + 6, (cy0 + cy1) / 2.0, anchor="w", text=str(row_i + 1), fill=accent,
                          font=(F_COORD, 9, "bold"), tags="ruett")
            # column and row as a band, the cell as a marker
            c.create_rectangle(cx0, j0, cx1, j1, fill=BAND, outline="", tags="ruett")
            c.create_rectangle(i0, cy0, i1, cy1, fill=BAND, outline="", tags="ruett")
            c.create_rectangle(cx0 - 2, cy0 - 2, cx1 + 2, cy1 + 2, fill=accent, outline=WHITE, width=1,
                               tags="ruett")
            # coordinate next to the marker (right, otherwise left), above or below the row
            mtext = grid if sure else grid + "?"
            tb = _estimate_width(mtext, 9)
            if cx1 + 9 + tb + 4 <= i1:
                tx, anchor_side, bx0, bx1 = cx1 + 9, "w", cx1 + 7, cx1 + 9 + tb + 2
            else:
                tx, anchor_side, bx0, bx1 = cx0 - 9, "e", cx0 - 9 - tb - 2, cx0 - 7
            ty = (cy0 + cy1) / 2.0 - 13
            if ty - 7 < j0 + 1:
                ty = (cy0 + cy1) / 2.0 + 13
            c.create_rectangle(bx0, ty - 7, bx1, ty + 7, fill=BLACK, outline="", tags=("ruett", "textgrund"))
            c.create_text(tx, ty, anchor=anchor_side, text=mtext, fill=accent, font=(F_COORD, 9, "bold"), tags="ruett")

        # --- Result
        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None, note=None):
            side_screen = (self.view == "scanning" and self.visible)     # otherwise the single-screen layout
            inl, name = res[0]
            runner_up = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            h = H
            self._reset(W, h)
            self.view = "result"
            c = self.cv
            accent = YELLOW if sure else SIGNAL_RED
            bar_on = sure and side_screen          # white bar: only for a sure hit on the second screen
            decor = sure and side_screen            # rays and dots likewise
            shake_on = side_screen

            ktext = grid if sure else grid + "?"
            kb = _estimate_width(ktext, 72)
            ink_box = (K_X, K_BASELINE - K_CAP_HEIGHT, K_X + kb, K_BASELINE)
            clear_box = (ink_box[0] - 6, ink_box[1] - 6, ink_box[2] + 6, ink_box[3] + 6)
            zone = (4, 114, W - 4, 340)             # decoration stays below the region and above the footer
            blocked_box = (TH_X - 6, TH_Y - 6, MAP_X + MAP_S + 32, H)     # thumbnail, map and axes stay clear

            def is_blocked(px, py, edge=0):
                return (blocked_box[0] - edge <= px <= blocked_box[2] + edge
                        and blocked_box[1] - edge <= py <= blocked_box[3] + edge)
            kx, ky = (ink_box[0] + ink_box[2]) / 2.0, (ink_box[1] + ink_box[3]) / 2.0

            # 1. Rays and dots: bottom layer, outside the coordinate's box (+6 px)
            rnd = random.Random(5150)
            rays = []
            dots = []
            if decor:
                for i in range(14):
                    a = (i + rnd.uniform(-0.3, 0.3)) * 2 * math.pi / 14
                    length = rnd.uniform(60, 220)
                    ex, ey = math.cos(a), math.sin(a)
                    t0 = _exit_distance(kx, ky, ex, ey, clear_box) + 3
                    p0 = (kx + ex * t0, ky + ey * t0)
                    if not (zone[0] <= p0[0] <= zone[2] and zone[1] <= p0[1] <= zone[3]):
                        continue
                    length = min(length, _exit_distance(p0[0], p0[1], ex, ey, zone))
                    clear_to = 0.0
                    while clear_to < length and not is_blocked(p0[0] + ex * clear_to, p0[1] + ey * clear_to, 3):
                        clear_to += 2.0
                    length = min(length, clear_to - 2.0)
                    if length < 16:
                        continue
                    rays.append((c.create_polygon(0, 0, 0, 0, 0, 0, fill=YELLOW, outline="", state="hidden",
                                                      tags=("ruett", "schmuck")), p0, ex, ey, length))
                for i in range(40):
                    a = rnd.uniform(0, 2 * math.pi)
                    ex, ey = math.cos(a), math.sin(a)
                    rad = rnd.uniform(2, 6)
                    start = _exit_distance(kx, ky, ex, ey, clear_box) + rad + 2 + rnd.uniform(0, 16)
                    path = rnd.uniform(30, 90)
                    dots.append((c.create_oval(0, 0, 0, 0, fill=YELLOW, outline="", state="hidden",
                                                 tags=("ruett", "schmuck")), ex, ey, start, path, rad))

            # 2. Thumbnail and world map (created before the texts so they lie below every text)
            self.images["bild"] = self.tk.PhotoImage(data=_ppm(_thumbnail(thumb, TH_W, TH_H)), format="PPM")
            thumb_item = c.create_image(TH_X, TH_Y, anchor="nw", image=self.images["bild"], tags="ruett",
                                      state="hidden" if bar_on else "normal")   # on impact only from 33 ms on
            self._result_map(grid, accent, sure)

            # 3. Chips on the right: region, features, runner-up island, frames (slide in from 33 to 150 ms)
            chip_specs = [("region", 49), ("merkmale", 49), ("zweit", 69), ("aufnahmen", 49)]
            if not sure:
                chip_specs = [chip_specs[2], chip_specs[0], chip_specs[1], chip_specs[3]]
            chips = []
            y0 = CH_Y0
            label_f, value_f = (F_COORD, 9), (F_COORD, 11, "bold")
            for chip_kind, ch_h in chip_specs:
                ids = []
                red_edge = (chip_kind == "zweit" and not sure)
                ids.append(c.create_polygon(*_parallelogram(CH_X0, y0, CH_X1, y0 + ch_h), fill=SURFACE,
                                            outline=SIGNAL_RED if red_edge else "", width=2 if red_edge else 1,
                                            tags="ruett"))
                lx = int(CH_X0 + (ch_h - 4) * SLANT + 11)    # 11 px from the slanted edge at label height
                if chip_kind == "region":
                    label, value = tr("region"), region
                elif chip_kind == "merkmale":
                    label, value = tr("features", n="").strip(), None
                elif chip_kind == "zweit":
                    label, value = tr("second"), runner_up[1]
                else:
                    label, value = tr("frames"), str(frames)
                ids.append(c.create_text(lx, y0 + 15, anchor="w", text=_short(label.upper(), 21),
                                         fill=SIGNAL_RED if red_edge else GREY_LIGHT, font=label_f, tags="ruett"))
                if chip_kind == "merkmale":
                    k = min(1.0, inl / 150.0)
                    bx0, bx1 = CH_X0 + 12, CH_X1 - 52
                    ids.append(c.create_polygon(*_parallelogram(bx0, y0 + 31, bx1, y0 + 39), fill=TRACK, outline="",
                                                tags="ruett"))
                    ids.append(c.create_polygon(*_parallelogram(bx0, y0 + 31, max(bx0 + 2, bx0 + (bx1 - bx0) * k),
                                                                 y0 + 39),
                                                fill=YELLOW, outline="", tags="ruett"))
                    ids.append(c.create_text(CH_X1 - 8, y0 + 35, anchor="e", text=str(inl), fill=WHITE,
                                             font=value_f, tags="ruett"))
                else:
                    ids.append(c.create_text(lx - 2, y0 + 35, anchor="w", text=_short(value, 21), fill=WHITE,
                                             font=value_f, tags="ruett"))
                if chip_kind == "zweit":
                    ids.append(c.create_text(lx - 4, y0 + 56, anchor="w", 
                                             text=_short(tr("n_features", n=runner_up[0]), 24),
                                             fill=SIGNAL_RED if red_edge else GREY_LIGHT, font=label_f, tags="ruett"))
                for n in ids:
                    c.itemconfig(n, state="hidden")
                chips.append(ids)
                y0 += ch_h + 11
            chip_pos = [0.0] * len(chips)

            # 4. Texts: status, duration, name, region, coordinate (on top of the white bar)
            c.create_text(16, 20, anchor="w", text=_short(tr("sure") if sure else tr("unsure"), 40), fill=accent,
                          font=(F_COORD, 11, "bold"), tags="ruett")
            c.create_text(W - 16, 20, anchor="e", text="%d ms" % ms, fill=GREY_LIGHT, font=(F_COORD, 9),
                          tags="ruett")
            nlabel = name.upper()
            nsize = 30 if _width_impact(nlabel, 30) <= 330 else 24
            while nsize == 24 and _width_impact(nlabel, 24) > 470 and len(nlabel) > 8:
                nlabel = _short(nlabel, len(nlabel) - 1)
            c.create_text(16, 58, anchor="w", text=nlabel, fill=WHITE, font=(F_NAME, nsize), tags="ruett")
            reg = c.create_text(16, 98, anchor="w", text=_short(region, 40), fill=GREY_LIGHT, font=(F_COORD, 11),
                                state="hidden", tags="ruett")
            if note:                        # history full: a plate in the gap above the coordinate
                span = next((p for p in (10, 9) if _estimate_width(note, p) * 0.92 <= 270), 8)
                text = self._fit(note, 270, lambda t: _estimate_width(t, span) * 0.92)
                c.create_polygon(*_parallelogram(16, 113, 34 + _estimate_width(text, span) * 0.92, 137), fill=WHITE,
                                 outline="", tags="ruett")
                c.create_text(28, 125, anchor="w", text=text, fill=BLACK, font=(F_COORD, span, "bold"), tags="ruett")
            bar = None
            if bar_on:
                bar = c.create_rectangle(0, ink_box[1] - 1, W, ink_box[3] + 2, fill=WHITE, outline="",
                                            tags="ruett")
            coord_item = c.create_text(K_X, K_ANCHOR_Y, anchor="sw", text=ktext, fill=BLACK if bar_on else accent,
                               font=(F_COORD, 72, "bold"), tags="ruett")
            c.create_text(W - 16, h - 10, anchor="e", text=_short(tr("footer"), 52), fill=GREY_LIGHT,
                          font=(F_COORD, 8), tags="ruett")

            # 5. Sticker (unsure only): stuck at an angle over the top right corner of the coordinate
            sticker = None
            if not sure:
                sx, sy = ink_box[2] + 8, ink_box[1] - 31
                poly = c.create_polygon(sx, sy, sx, sy, sx, sy, sx, sy, fill=YELLOW, outline=BLACK, width=2,
                                        state="hidden", tags="ruett")
                qmark = c.create_text(sx, sy, text="?", fill=BLACK, font=(F_NAME, 28), angle=12,
                                      state="hidden", tags="ruett")
                sticker = (poly, qmark, sx, sy)

            # 6. Border for 80 ms (yellow, red when unsure), topmost, does not shake
            border_rects = self._border_frame(accent, W, h)

            self._show(seconds)
            if self.sound:
                self.sound.play("sure" if sure else "unsure")

            weight = 1.0 if sure else 0.5
            stoss = [(6, -4), (-5, 3), (3, -2), (-2, 1), (0, 0)]
            flags = {"gekippt": False, "rahmen": True, "schmuck": bool(rays or dots), "chips": False}

            def frame(t):
                # 33 ms: bar gone, coordinate turns yellow; region and chips appear
                if t >= 33 and not flags["gekippt"]:
                    flags["gekippt"] = True
                    if bar is not None:
                        c.delete(bar)
                        c.itemconfig(coord_item, fill=accent)
                    c.itemconfig(reg, state="normal")
                    c.itemconfig(thumb_item, state="normal")
                    for ids in chips:
                        for n in ids:
                            c.itemconfig(n, state="normal")
                            c.move(n, 40, 0)
                    for i in range(len(chip_pos)):
                        chip_pos[i] = 40.0
                    flags["chips"] = True
                if t >= 80 and flags["rahmen"]:
                    flags["rahmen"] = False
                    for n in border_rects:
                        c.itemconfig(n, state="hidden")
                # shake over five frames from 33 ms (half as strong when unsure, not at all in the single-screen layout)
                if shake_on and 33 <= t < 33 + 16 * len(stoss):
                    i = min(len(stoss) - 1, int((t - 33) // 16))
                    dx, dy = stoss[i]
                    self._shake(int(round(dx * weight)), int(round(dy * weight)))
                elif t >= 33:
                    self._shake(0, 0)      # even if a frame was skipped: back to rest
                # rays and dots from 33 to 200 ms: rays retract, dots fly outwards
                if flags["schmuck"]:
                    if t >= 200:
                        flags["schmuck"] = False
                        for n in c.find_withtag("schmuck"):
                            c.itemconfig(n, state="hidden")
                    elif t >= 33:
                        k = (t - 33) / 167.0
                        ox, oy = self.offset
                        for n, p0, ex, ey, length in rays:
                            L = length * (1 - k)
                            if L < 2:
                                c.itemconfig(n, state="hidden")
                                continue
                            nx, ny = -ey * 2.5, ex * 2.5
                            c.coords(n, p0[0] + ox + nx, p0[1] + oy + ny, p0[0] + ox + ex * L, p0[1] + oy + ey * L,
                                     p0[0] + ox - nx, p0[1] + oy - ny)
                            c.itemconfig(n, state="normal")
                        for n, ex, ey, start, path, rad in dots:
                            r = start + path * (1 - (1 - k) ** 2)
                            rr = rad * (1 - k)
                            px, py = kx + ex * r, ky + ey * r
                            if rr < 0.8 or is_blocked(px, py, rr + 2) or not (
                                    zone[0] + rr <= px <= zone[2] - rr and zone[1] + rr <= py <= zone[3] - rr):
                                c.itemconfig(n, state="hidden")
                                continue
                            c.coords(n, px + ox - rr, py + oy - rr, px + ox + rr, py + oy + rr)
                            c.itemconfig(n, state="normal")
                # chips from 33 to 150 ms: staggered by 12 ms, 80 ms each, 40 px from the right
                if flags["chips"]:
                    done = True
                    for i, ids in enumerate(chips):
                        t0 = 33 + i * 12
                        k = min(1.0, max(0.0, (t - t0) / 80.0))
                        target = 40.0 * (1 - k) ** 3
                        d = target - chip_pos[i]
                        if d:
                            for n in ids:
                                c.move(n, d, 0)
                            chip_pos[i] = target
                        if k < 1.0:
                            done = False
                    if done:
                        flags["chips"] = False
                # sticker (unsure) from 200 to 320 ms: rotates in
                if sticker and t >= 200:
                    poly, qmark, sx, sy = sticker
                    k = min(1.0, (t - 200) / 120.0)
                    k = 1 - (1 - k) ** 3
                    w = 12 + (1 - k) * 100
                    s = 21 * (0.6 + 0.4 * k)
                    rw = math.radians(w)
                    ox, oy = self.offset
                    pts = []
                    for dx, dy in ((-s, -s), (s, -s), (s, s), (-s, s)):
                        pts += [sx + ox + dx * math.cos(rw) + dy * math.sin(rw),
                                sy + oy - dx * math.sin(rw) + dy * math.cos(rw)]
                    c.coords(poly, *pts)
                    c.coords(qmark, sx + ox, sy + oy)
                    c.itemconfig(poly, state="normal")
                    c.itemconfig(qmark, state="normal", angle=int(round(w)))
                return t < 400
            self.chain.start(16, frame)

        # --- Pages: menu, "Move overlay", history
        def _fit(self, text, room, span):
            """Shortens text until span(text) fits into room."""
            n = len(text)
            while n > 4 and span(_short(text, n)) > room:
                n -= 1
            return _short(text, n)

        def _loud(self, text, room, sizes, caps=True):
            """(size, text), normally in capitals: the largest size of Impact that fits, shortened only at the
            smallest."""
            text = text.upper() if caps else text
            pt = next((p for p in sizes if _width_impact(text, p) <= room), sizes[-1])
            return pt, self._fit(text, room, lambda s: _width_impact(s, pt))

        def _open_page(self, seconds, frame, opened):
            self._show(seconds)
            if frame:
                self.chain.start(16, frame)
            if opened and self.sound:
                self.sound.play("open")

        def _key_bar(self, pairs, y):
            """Keys with their labels on one line, spread over the full width. Keys are set in Consolas, which
            has the arrows."""
            c = self.cv
            room = W - 32.0

            def key_w(key):
                return _width_mono(key, 9) + 16

            def label_w(text, pt):
                return _estimate_width(text, pt) * LOWER
            spare = room - sum(key_w(k) + 8 for k, _ in pairs)
            pt = next((p for p in (10, 9) if sum(label_w(t, p) for _, t in pairs) + 20 <= spare), 8)
            cut = max(0.0, sum(label_w(t, pt) for _, t in pairs) + 8.0 * (len(pairs) - 1) - spare) / len(pairs)
            widths = [max(20.0, label_w(t, pt) - cut) for _, t in pairs]
            gap = max(8.0, (spare - sum(widths)) / max(1, len(pairs) - 1))
            x = 16.0
            for (key, label), lw in zip(pairs, widths):
                kw = key_w(key)
                c.create_polygon(*_parallelogram(x, y - 10, x + kw - 4, y + 10), fill=TRACK, outline="", tags="ruett")
                c.create_text(x + kw / 2.0, y, text=key, fill=YELLOW, font=(F_MONO, 9, "bold"), tags="ruett")
                c.create_text(x + kw + 8, y, anchor="w", text=self._fit(label, lw + 0.5, lambda s: label_w(s, pt)),
                              fill=WHITE, font=(F_COORD, pt, "bold"), tags="ruett")
                x += kw + 8 + lw + gap

        def _foot(self, menu, h):
            self.cv.create_line(16, h - BAR_H, W - 16, h - BAR_H, fill=GREY, tags="ruett")
            self._key_bar(menu["nav"], h - 20)

        def show_menu(self, menu, seconds=None):
            opened = not self.visible
            self._reset(W, MENU_PAGE_H)
            self.view = "menu"
            c = self.cv
            x1 = W - 16
            c.create_text(x1, 28, anchor="e", text=menu["version"], fill=GREY_LIGHT, font=(F_COORD, 9), tags="ruett")
            x1 -= _estimate_width(menu["version"], 9) + 14
            for label, value in menu["status"][3:4]:
                vw = _estimate_width(value, 9)
                c.create_text(x1, 28, anchor="e", text=value, fill=YELLOW, font=(F_COORD, 9, "bold"), tags="ruett")
                x1 -= vw + 4
                lab = self._fit(label, 100, lambda s: _estimate_width(s, 9) * LOWER)
                c.create_text(x1, 28, anchor="e", text=lab, fill=GREY_LIGHT, font=(F_COORD, 9), tags="ruett")
                x1 -= _estimate_width(lab, 9) * LOWER + 12
            pt, title = self._loud(menu["title"], x1 - 16, (26, 24, 22, 20, 18, 16, 14))
            c.create_text(16, 28, anchor="w", text=title, fill=WHITE, font=(F_NAME, pt), tags="ruett")

            # The selected row is the hit: taller, yellow, from edge to edge. The others share the rest.
            items = menu["items"]
            pitch = (MENU_ROWS_H - ROW_ON) / float(max(1, len(items) - 1))
            y0 = float(MENU_TOP)
            for it in items:
                on = it["selected"]
                rh = (ROW_ON if on else min(pitch, 60.0)) - 6
                y = y0 + rh / 2.0
                tint = BLACK if on else WHITE
                if on:
                    box = _parallelogram(-30, y0, W + 30, y0 + rh)
                else:
                    box = _parallelogram(16, y0, W - 16 - rh * SLANT, y0 + rh)
                c.create_polygon(*box, fill=YELLOW if on else SURFACE, outline="", tags="ruett")
                room, value_room = 420 - 40, 116
                if it["key"]:
                    cap = _width_mono(it["key"], 9) + 18
                    c.create_polygon(*_parallelogram(420 - cap, y - 10, 416, y + 10), fill=BLACK if on else TRACK,
                                     outline="", tags="ruett")
                    c.create_text(420 - cap / 2.0, y, text=it["key"], fill=YELLOW if on else GREY_LIGHT,
                                  font=(F_MONO, 9, "bold"), tags="ruett")
                    room -= cap + 8
                elif it["id"] == "history" and menu.get("history"):      # one mark per place
                    count, places = menu["history"]["count"], menu["history"]["max"]
                    step = 110.0 / places
                    room = 420 - 110 - 12 - 40
                    for k in range(places):
                        x = 310 + k * step
                        full = k < count
                        col = (BLACK if full else "#cbb600") if on else (YELLOW if full else TRACK)
                        c.create_polygon(*_parallelogram(x, y - 7, x + step - 5, y + 7), fill=col, outline="",
                                         tags="ruett")
                elif it["value"]:
                    room, value_room = 300, 198
                pt, text = self._loud(it["label"], room, (24, 22, 20, 18, 17, 16, 15, 14, 13, 12, 11) if on
                                      else (16, 15, 14, 13, 12, 11, 10, 9))
                lines = [text]
                if on and pt < 18:                      # a long label keeps its weight on two lines
                    pt, lines = self._loud_lines(it["label"], room, (18, 17, 16, 15, 14, 13, 12, 11))
                for k, text in enumerate(lines):
                    c.create_text(40, y + (k - (len(lines) - 1) / 2.0) * 26, anchor="w", text=text, fill=tint,
                                  font=(F_NAME, pt), tags="ruett")
                if it["value"]:
                    pt, text = self._loud(it["value"], value_room, (20, 18, 16, 14, 12, 11, 10) if on
                                          else (15, 14, 13, 12, 11, 10), caps=False)
                    c.create_text(W - 32, y, anchor="e", text=text, fill=BLACK if on else YELLOW,
                                  font=(F_NAME, pt), tags="ruett")
                y0 += ROW_ON if on else min(pitch, 60.0)
            self._key_bar(menu["keys"], MENU_PAGE_H - BAR_H - 20)
            self._foot(menu, MENU_PAGE_H)
            frame = None
            if opened:
                frame = self._landing(YELLOW, MENU_PAGE_H, (), 0)
            self._open_page(seconds, frame, opened)

        def _landing(self, tint, h, pts, cool_ms):
            """Impact of a page: border for 80 ms and a short shake; the route starts white-hot and cools down
            from its first island to the last. Returns the frame function."""
            c = self.cv
            border = self._border_frame(tint, W, h)
            legs = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
            total = sum(legs)
            hot = None
            if total > 0:
                hot = c.create_line(*[v for p in pts for v in p], fill=WHITE, width=3, tags="ruett")
            shake = ((4, -3), (-3, 2), (2, -1), (-1, 1), (0, 0))

            def frame(t):
                if t >= 80:
                    for n in border:
                        c.itemconfig(n, state="hidden")
                i = int(t // 16)
                self._shake(*(shake[i] if i < len(shake) else (0, 0)))
                if hot is None:
                    return t < 96
                if t >= cool_ms:
                    c.itemconfig(hot, state="hidden")
                    return False
                # the part of the line already passed collapses onto the current point
                way = total * t / float(cool_ms)
                ox, oy = self.offset
                for j, leg in enumerate(legs):
                    if way <= leg and leg:
                        break
                    way -= leg
                f = min(1.0, max(0.0, way / legs[j])) if legs[j] else 1.0
                x = pts[j][0] + (pts[j + 1][0] - pts[j][0]) * f
                y = pts[j][1] + (pts[j + 1][1] - pts[j][1]) * f
                rest = [(x, y)] * (j + 1) + list(pts[j + 1:])
                c.coords(hot, *[v for px, py in rest for v in (px + ox, py + oy)])
                return True
            return frame

        def _sort_symbol(self, sort, x, y, color):
            """Rising bars, falling bars or a route through four points."""
            c = self.cv
            if sort == "route":
                pts = ((-18, 6), (-6, -6), (6, 5), (18, -7))
                c.create_line(*[v for dx, dy in pts for v in (x + dx, y + dy)], fill=color, width=3, tags="ruett")
                for dx, dy in pts:
                    c.create_oval(x + dx - 3, y + dy - 3, x + dx + 3, y + dy + 3, outline="", fill=color,
                                  tags="ruett")
                return
            for k in range(4):
                tall = 5 + 4 * (k if sort == "old" else 3 - k)
                c.create_polygon(*_parallelogram(x - 17 + 9 * k, y + 8 - tall, x - 11 + 9 * k, y + 8), fill=color,
                                 outline="", tags="ruett")

        def _instruments(self, hist):
            """Right of the map: fill level, length, and the two actions."""
            c = self.cv
            x0, x1 = IX0, IX1
            pt, text = self._loud(tr("hist_count", n=hist["count"], max=hist["max"]), x1 - x0, (16, 15, 14, 13, 12, 11))
            c.create_text(x0, 60, anchor="w", text=text, fill=WHITE, font=(F_NAME, pt), tags="ruett")
            step = (x1 - x0) / float(hist["max"])
            for k in range(hist["max"]):
                c.create_polygon(*_parallelogram(x0 + k * step, 76, x0 + (k + 1) * step - 6, 88),
                                 fill=YELLOW if k < hist["count"] else TRACK, outline="", tags="ruett")
            if hist["length"] is not None:
                pt, text = self._loud(tr("hist_length", d=int(round(hist["length"]))), x1 - x0,
                                      (26, 24, 22, 20, 18, 16, 14))
                c.create_text(x0, 115, anchor="w", text=text, fill=YELLOW, font=(F_NAME, pt), tags="ruett")
            else:
                c.create_polygon(*_parallelogram(x0, 110, x0 + 60, 116), fill=TRACK, outline="", tags="ruett")
            for act in hist["actions"]:
                if act["id"] == "sort":
                    self._sort_panel(act, hist)
                else:
                    self._clear_panel(act)

        def _sort_panel(self, act, hist):
            c = self.cv
            x0, x1, y0 = IX0, IX1, SORT_Y0
            on = act["selected"]
            c.create_polygon(*_parallelogram(x0, y0, x1 - 30 * SLANT, y0 + 30), fill=YELLOW if on else SURFACE,
                             outline="", tags="ruett")
            pt, text = self._loud(act["label"], x1 - x0 - 36, (16, 15, 14, 13, 12))
            c.create_text(x0 + 18, y0 + 15, anchor="w", text=text, fill=BLACK if on else WHITE, font=(F_NAME, pt),
                          tags="ruett")
            pt, text = self._loud(act["value"] or hist["sort_label"], x1 - x0, (17, 16, 15, 14, 13, 12, 11))
            c.create_text(x0, y0 + 49, anchor="w", text=text, fill=YELLOW if on else WHITE, font=(F_NAME, pt),
                          tags="ruett")
            tw = (x1 - x0 - 36 * SLANT) / 3.0
            for k, sort in enumerate(("old", "new", "route")):
                tx = x0 + k * tw
                active = sort == hist["sort"]
                c.create_polygon(*_parallelogram(tx, y0 + 68, tx + tw - 6, y0 + 104),
                                 fill=YELLOW if active else SURFACE, outline="", tags="ruett")
                self._sort_symbol(sort, tx + tw / 2.0, y0 + 86, BLACK if active else GREY)

        def _clear_panel(self, act):
            """At rest a quiet plate; the first question is the white bar, the second red with hazard stripes.
            Both questions run out of the window on the right."""
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, CLEAR_Y0, CLEAR_Y1
            ask = act["confirm"]
            on = act["selected"]
            s = (y1 - y0) * SLANT
            mid = (x0 + s + W - 6) / 2.0            # the questions use the plate up to the window edge
            if not ask:
                c.create_polygon(*_parallelogram(x0, y0, x1 - s, y1), fill=YELLOW if on else SURFACE, outline="",
                                 tags="ruett")
                pt, lines = self._loud_lines(act["label"], x1 - x0 - s - 24, (18, 17, 16, 15, 14, 13, 12, 11))
                for k, text in enumerate(lines):
                    y = (y0 + y1) / 2.0 + (k - (len(lines) - 1) / 2.0) * 24
                    c.create_text(x0 + s + 4, y, anchor="w", text=text, fill=BLACK if on else WHITE,
                                  font=(F_NAME, pt), tags="ruett")
                return
            col = WHITE if ask == 1 else SIGNAL_RED
            c.create_polygon(*_parallelogram(x0 - 2, y0 - 4, W + 30, y1 + 4), fill=col, outline="", tags="ruett")
            if ask == 2:
                for k in range(11):
                    x = x0 + 18 + k * 19
                    c.create_polygon(x + 7, y0, x + 15, y0, x + 8, y0 + 9, x, y0 + 9, fill=BLACK, outline="",
                                     tags="ruett")
            pt, lines = self._loud_lines(act["label"], W - 10 - x0 - s,
                                         (16, 15, 14, 13, 12, 11, 10) if ask == 1 else (13, 12, 11, 10))
            for k, text in enumerate(lines):
                y = y0 + (30 if ask == 1 else 37) + (k - (len(lines) - 1) / 2.0) * max(22, 1.65 * pt)
                c.create_text(mid, y, text=text, fill=BLACK, font=(F_NAME, pt), tags="ruett")
            # three presses, the ones already made are filled
            for k in range(3):
                x = mid - 66 + k * 42
                c.create_polygon(*_parallelogram(x, y1 - 14, x + 36, y1 - 5), outline=BLACK, width=2,
                                 fill=BLACK if k < ask else col, tags="ruett")

        def _loud_lines(self, text, room, sizes):
            """(size, up to two lines) in capitals; breaks after a question mark if there is one."""
            text = text.upper()
            cut = text.find("? ") + 1
            if cut:
                splits = [[text[:cut], text[cut + 1:]]]
            else:
                words = text.split()
                splits = [[text]] + [[" ".join(words[:k]), " ".join(words[k:])] for k in range(1, len(words))]
            for pt in sizes:
                for lines in splits:
                    if all(_width_impact(t, pt) <= room for t in lines):
                        return pt, lines
            pt = sizes[-1]
            return pt, [self._fit(t, room, lambda s: _width_impact(s, pt)) for t in splits[-1]]

        def _chart(self, entries):
            """World map with the route; returns the points in list order."""
            c = self.cv
            self.images["karte"] = self.tk.PhotoImage(data=_ppm(_world_map(MG, 0)), format="PPM")
            c.create_image(MX, MY, anchor="nw", image=self.images["karte"], tags="ruett")
            c.create_rectangle(MX, MY, MX + MG - 1, MY + MG - 1, outline=GREY, tags="ruett")
            self.map_box = (MX, MY, MX + MG, MY + MG)
            for k in (0, 5, 10, 15, 20, 25):
                c.create_text(MX + (k + 0.5) * MC, MY + MG + 11, text=chr(65 + k), fill=GREY_LIGHT,
                              font=(F_COORD, 8), tags="ruett")
                c.create_text(MX - 6, MY + (k + 0.5) * MC, anchor="e", text=str(k + 1), fill=GREY_LIGHT,
                              font=(F_COORD, 8), tags="ruett")
            spots = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z and 0 <= z[0] < 26 and 0 <= z[1] < 26:
                    spots.append((MX + (z[0] + 0.5) * MC, MY + (z[1] + 0.5) * MC, i))
            pts = [(x, y) for x, y, _ in spots]
            if not pts:
                return pts
            last = len(pts) - 1

            def tone(i):
                return _blend(YELLOW, SURFACE, 0.45 * i / float(max(1, last)))
            # the start is a burst, as if the route had hit there
            sx, sy = pts[0]
            burst = []
            for k in range(20):
                a = k * math.pi / 10
                r = 16 if k % 2 == 0 else 9
                burst += [sx + r * math.cos(a), sy + r * math.sin(a)]
            c.create_polygon(*burst, fill=YELLOW, outline="", tags="ruett")
            # bright and thick at the start, dim towards the end
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                c.create_line(p[0], p[1], q[0], q[1], fill=tone(i), width=4 if i * 3 < last else 3, tags="ruett")
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < 34:
                    continue
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                ax, ay = p[0] + ux * (d * 0.5 + 6), p[1] + uy * (d * 0.5 + 6)
                c.create_polygon(ax, ay, ax - 13 * ux - 7 * uy, ay - 13 * uy + 7 * ux, ax - 13 * ux + 7 * uy,
                                 ay - 13 * uy - 7 * ux, fill=tone(i), outline="", tags="ruett")
            ends = [i in (0, last) for i in range(len(pts))]
            labels = [str(i + 1) for _, _, i in spots]
            fonts = [14 if e else 11 for e in ends]
            sizes = [(_width_impact(t, f) + 4, 21 if f == 14 else 17) for t, f in zip(labels, fonts)]
            radii = [14 if i == 0 else 8 if e else 5.5 for i, e in enumerate(ends)]
            where = _place_numbers(pts, sizes, radii, self.map_box)
            for (px, py), (x, y), r, (w, hh) in zip(pts, where, radii, sizes):
                if math.hypot(x - px, y - py) > r + max(w, hh) / 2.0 + 6:
                    c.create_line(px, py, x, y, fill=GREY_LIGHT, tags="ruett")
            for (x, y), (w, hh) in zip(where, sizes):
                c.create_rectangle(x - w / 2.0, y - hh / 2.0, x + w / 2.0, y + hh / 2.0, outline="", fill=SURFACE,
                                   tags="ruett")
            for i, (x, y) in enumerate(pts):
                if i == 0:
                    c.create_oval(x - 5, y - 5, x + 5, y + 5, outline="", fill=BLACK, tags="ruett")
                elif i == last:                         # the end is a hollow block
                    c.create_polygon(*_parallelogram(x - 9, y - 7, x + 6, y + 7), fill=BLACK, outline=WHITE, width=3,
                                     tags="ruett")
                else:
                    c.create_oval(x - 5, y - 5, x + 5, y + 5, outline=BLACK, fill=tone(i), tags="ruett")
            for (x, y), t, f in zip(where, labels, fonts):
                c.create_text(x, y, text=t, fill=WHITE, font=(F_NAME, f), tags="ruett")
            return pts

        def _logbook(self, entries, empty):
            """Two even columns of up to five islands on slanted plates; the places still free are outlined."""
            c = self.cv
            n = len(entries)
            if not n:
                head, sub = empty
                pt, text = self._loud(head, W - 60, (40, 36, 32, 28, 24, 20))
                c.create_polygon(*_parallelogram(-30, LY + 48, W + 30, LY + 122), fill=SURFACE, outline="",
                                 tags="ruett")
                c.create_text(W / 2.0, LY + 85, text=text, fill=YELLOW, font=(F_NAME, pt), tags="ruett")
                c.create_text(W / 2.0, LY + 148, text=sub, fill=WHITE, font=(F_COORD, 11, "bold"), width=W - 40,
                              justify="center", tags="ruett")
                return
            rows = (n + 1) // 2
            s = LOG_H * SLANT
            slots = [(k // rows, k % rows, k) for k in range(2 * rows)]
            slots += [(col, row, None) for row in range(rows, LOG_ROWS) for col in (0, 1)]
            for col, row, k in slots:
                x, y0 = 16 + col * 278, LY + row * LOG_ROW
                e = entries[k] if k is not None and k < n else None
                box = _parallelogram(x, y0, x + 270 - s, y0 + LOG_H)
                if e is None:
                    c.create_polygon(*box, fill=BLACK, outline=TRACK, width=1, tags="ruett")
                    continue
                first, end = k == 0, k == n - 1
                c.create_polygon(*box, fill=SURFACE, outline="", tags="ruett")
                num = YELLOW
                if first:
                    c.create_polygon(*_parallelogram(x, y0, x + 33, y0 + LOG_H), fill=YELLOW, outline="", tags="ruett")
                    num = BLACK
                elif end:
                    c.create_polygon(*_parallelogram(x + 1, y0 + 1, x + 33, y0 + LOG_H - 1), fill=BLACK, outline=WHITE,
                                     width=2, tags="ruett")
                    num = WHITE
                c.create_text(x + 21, y0 + LOG_H / 2.0, text=str(k + 1), fill=num, font=(F_NAME, 18), tags="ruett")
                sure = e.get("sure", True)
                grid = e["grid"] + ("" if sure else "?")
                pt, text = self._loud(e["name"], 216, (13, 12, 11))
                c.create_text(x + 49, y0 + 12, anchor="w", text=text, fill=WHITE, font=(F_NAME, pt), tags="ruett")
                c.create_text(x + 46, y0 + 31, anchor="w", text=grid, fill=YELLOW if sure else SIGNAL_RED,
                              font=(F_COORD, 11, "bold"), tags="ruett")
                gw = _estimate_width(grid, 11)
                region = self._fit(e["region"], 164 - gw, lambda t: _estimate_width(t, 9) * LOWER)
                c.create_text(x + 46 + gw + 8, y0 + 31, anchor="w", text=region, fill=GREY_LIGHT, font=(F_COORD, 9),
                              tags="ruett")
                c.create_text(x + 258, y0 + 31, anchor="e", text=e["time"], fill=GREY_LIGHT, font=(F_MONO, 9),
                              tags="ruett")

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
            asked = ask and ask != self.asked
            self._reset(W, HIST_PAGE_H)
            self.view = "history"
            self.route_key = key
            self.asked = ask
            c = self.cv
            pt, title = self._loud(tr("hist_title"), W - 32, (22, 20, 18))
            c.create_text(16, 25, anchor="w", text=title, fill=WHITE, font=(F_NAME, pt), tags="ruett")
            pts = self._chart(entries)
            self._instruments(hist)
            self._logbook(entries, hist["empty"])
            if menu:
                self._foot(menu, HIST_PAGE_H)
            if ask:                                 # the whole window is framed while a question is open
                self._border_frame(WHITE if ask == 1 else SIGNAL_RED, W, HIST_PAGE_H)
            frame = None
            if entering:
                frame = self._landing(YELLOW, HIST_PAGE_H, pts, 400)
            elif asked:
                frame = self._landing(WHITE if ask == 1 else SIGNAL_RED, HIST_PAGE_H, (), 0)
            self._open_page(seconds, frame, opened)

    # ------------------------------------------------------------------------
    class Splash:
        sound = None
        W, H = 760, 420

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.loaded = False
            self.done = False
            self.status = tr("loading")
            self.t_loaded = None
            self.win = tk.Toplevel(root)
            w = self.win
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.attributes("-alpha", 1.0)
            x = mon["left"] + (mon["width"] - self.W) // 2
            y = mon["top"] + (mon["height"] - self.H) // 2
            w.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
            w.configure(bg=BLACK)
            c = self.cv = tk.Canvas(w, width=self.W, height=self.H, bg=BLACK, highlightthickness=0)
            c.pack()
            self.background = c.create_rectangle(0, 0, self.W, self.H, fill=BLACK, outline="", tags="ruett")
            # impact per line: white bar at the height of the word (no full-screen flash)
            self.bar_map = c.create_rectangle(0, 104, self.W, 176, fill=WHITE, outline="", state="hidden",
                                                 tags="ruett")
            self.bar_ana = c.create_rectangle(0, 192, self.W, 264, fill=WHITE, outline="", state="hidden",
                                                 tags="ruett")
            self.map = c.create_text(60, 140, anchor="w", text="MAP", fill=WHITE, font=(F_NAME, 64),
                                     state="hidden", tags="ruett")
            self.ana = c.create_text(60, 228, anchor="w", text="ANALYZER", fill=WHITE, font=(F_NAME, 64),
                                     state="hidden", tags="ruett")
            self.sub = c.create_text(64, 290, anchor="w", text=tr("subtitle"), fill=GREY_LIGHT, font=(F_COORD, 11),
                                     state="hidden", tags="ruett")
            self.blocks = []
            n, x0, x1, by = 16, 64, 696, 314
            bw = (x1 - x0 - (n - 1) * 4) / float(n)
            for i in range(n):
                bx = x0 + i * (bw + 4)
                self.blocks.append(c.create_polygon(*_parallelogram(bx, by, bx + bw, by + 14), fill=SURFACE,
                                                     outline="", tags="ruett"))
            self.status_line = c.create_text(64, 348, anchor="w", text=self.status, fill=WHITE,
                                             font=(F_COORD, 11, "bold"), tags="ruett")
            self.keys_hint = c.create_text(64, 372, anchor="w", text=tr("hotkeys_splash"), fill=GREY_LIGHT,
                                        font=(F_COORD, 9), state="hidden", tags="ruett")
            c.create_text(64, 400, anchor="w", text="v" + sma.APP_VERSION, fill=GREY_LIGHT, font=(F_COORD, 9),
                          tags="ruett")
            c.create_text(self.W - 18, 400, anchor="e", text="by FLUGZAHN", fill=GREY, font=(F_COORD, 9),
                          tags="ruett")
            self.offset = [0, 0]
            self.filled = -1
            self.chain = FrameChain(self.win)
            self.t_now = 0
            self.shown = set()      # states set once, so that not every tick calls itemconfig
            self._avoid_focus()
            self.chain.start(16, self._frame)

        def _avoid_focus(self):
            """The intro never takes focus: sma.no_focus from 3.2.0 on, the sma.Overlay mechanism in 3.1.0."""
            if hasattr(sma, "no_focus"):
                sma.no_focus(self.win)
            else:
                self.root = self.win
                sma.Overlay._no_focus(self)

        def _once(self, key, n, **opt):
            if key not in self.shown:
                self.shown.add(key)
                self.cv.itemconfig(n, **opt)

        def _shake(self, dx, dy):
            mx, my = dx - self.offset[0], dy - self.offset[1]
            if mx or my:
                self.cv.move("ruett", mx, my)
                self.offset = [dx, dy]

        def finish_loading(self, status):
            first = not self.loaded
            self.loaded = True
            self.status = status
            if first:
                self.t_loaded = self.t_now
                if self.sound:
                    self.sound.play("ready")
            if not self.done:
                self.cv.itemconfig(self.status_line, text=status)

        def _impact(self, t, t0, text_id, bar):
            """White bar behind the word (32 ms) at t0, then five frames of shaking."""
            c = self.cv
            if t0 <= t < t0 + 32:
                c.itemconfig(text_id, state="normal", fill=BLACK)
                c.itemconfig(bar, state="normal")
                return True
            if t0 + 32 <= t < t0 + 32 + 16 * 6:
                c.itemconfig(text_id, state="normal", fill=WHITE)
                c.itemconfig(bar, state="hidden")
                stoss = [(6, -4), (-5, 3), (3, -2), (-2, 1), (0, 0), (0, 0)]
                self._shake(*stoss[min(5, int((t - t0 - 32) // 16))])
                return True
            return False

        def _frame(self, t):
            self.t_now = t
            c = self.cv
            if not self._impact(t, 120, self.map, self.bar_map):
                self._impact(t, 420, self.ana, self.bar_ana)
            if t >= 620:
                self._once("sub", self.sub, state="normal")
            # progress: in discrete blocks; at most 11 of 16 before loading has finished
            if self.loaded:
                goal = 16
            else:
                goal = min(11, int(t // 170))
            if goal != self.filled:
                self.filled = goal
                for i, b in enumerate(self.blocks):
                    c.itemconfig(b, fill=YELLOW if i < goal else SURFACE)
            if self.loaded and self.t_loaded is not None:
                since = self.t_loaded
                if since <= t < since + 48:
                    for b in self.blocks:
                        c.itemconfig(b, fill=WHITE)
                    self.filled = -1
                self._once("zeile", self.status_line, fill=YELLOW)
                self._once("tasten", self.keys_hint, state="normal")
                ende = max(2500, since + 600)
                if t >= ende - 150:
                    self.win.attributes("-alpha", max(0.0, min(1.0, (ende - t) / 150.0)))
                if t >= ende:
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
