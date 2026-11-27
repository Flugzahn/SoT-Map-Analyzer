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
F_MONO = "Consolas"              # only used for times of day

W, H = 580, 360
STRIP_H = 96
MENU_H = 84                      # F10 menu: the window grows at the bottom by this much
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
        if ch in "MW":
            b += 0.80
        elif ch in "IJ1":
            b += 0.32
        elif ch in " '.,":
            b += 0.25
        else:
            b += 0.60
    return b * em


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
            tb = _estimate_width(mtext, 9) * 0.92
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
        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None):
            side_screen = (self.view == "scanning" and self.visible)     # otherwise the single-screen layout
            inl, name = res[0]
            runner_up = res[1] if len(res) > 1 else (0, "-")
            grid, region = sma.INFO.get(name, ("?", "?"))
            has_strip = bool(history) and len(history) > 1
            h = H + STRIP_H if has_strip else H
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
            bar = None
            if bar_on:
                bar = c.create_rectangle(0, ink_box[1] - 1, W, ink_box[3] + 2, fill=WHITE, outline="",
                                            tags="ruett")
            coord_item = c.create_text(K_X, K_ANCHOR_Y, anchor="sw", text=ktext, fill=BLACK if bar_on else accent,
                               font=(F_COORD, 72, "bold"), tags="ruett")
            c.create_text(W - 16, h - 10, anchor="e", text=_short(tr("footer"), 52), fill=GREY_LIGHT,
                          font=(F_COORD, 8), tags="ruett")

            # 5. Strip of recent scans (slams in from 150 to 310 ms)
            strip_cards = []
            if has_strip:
                card_w = (W - 32 - 4 * 10) / 5.0
                for i, e in enumerate(history[:5]):
                    x0 = 16 + i * (card_w + 10)
                    card_y0 = H - 8
                    ids = []
                    is_sure = e["sure"]
                    ids.append(c.create_polygon(*_parallelogram(x0, card_y0, x0 + card_w - 6, card_y0 + 26),
                                                fill=YELLOW if is_sure else BLACK,
                                                outline=(WHITE if i == 0 else "") if is_sure else YELLOW,
                                                width=2, dash=() if is_sure else (4, 3), tags="ruett"))
                    ids.append(c.create_text(x0 + 10, card_y0 + 13, anchor="w",
                                             text=e["grid"] + ("" if is_sure else " ?"),
                                             fill=BLACK if is_sure else YELLOW, font=(F_COORD, 14, "bold"),
                                             tags="ruett"))
                    ids.append(c.create_text(x0 + 2, card_y0 + 39, anchor="w", text=_short(e["name"], 15),
                                             fill=WHITE, font=(F_COORD, 9), tags="ruett"))
                    ids.append(c.create_text(x0 + 2, card_y0 + 57, anchor="w", text=_short(e["region"], 15),
                                             fill=GREY_LIGHT, font=(F_COORD, 9), tags="ruett"))
                    ids.append(c.create_text(x0 + 2, card_y0 + 75, anchor="w", text=e["time"],
                                             fill=GREY_LIGHT, font=(F_MONO, 9), tags="ruett"))
                    for n in ids:
                        c.itemconfig(n, state="hidden")
                    strip_cards.append([ids, None])

            # 6. Sticker (unsure only): stuck at an angle over the top right corner of the coordinate
            sticker = None
            if not sure:
                sx, sy = ink_box[2] + 8, ink_box[1] - 31
                poly = c.create_polygon(sx, sy, sx, sy, sx, sy, sx, sy, fill=YELLOW, outline=BLACK, width=2,
                                        state="hidden", tags="ruett")
                qmark = c.create_text(sx, sy, text="?", fill=BLACK, font=(F_NAME, 28), angle=12,
                                      state="hidden", tags="ruett")
                sticker = (poly, qmark, sx, sy)

            # 7. Border for 80 ms (yellow, red when unsure), topmost, does not shake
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
                # strip: cards slam in one after another from 150 ms (40 ms apart, each card shakes 2 px)
                for i, entry in enumerate(strip_cards):
                    ids, card_offset = entry
                    t0 = 150 + i * 40
                    if t < t0:
                        continue
                    if card_offset is None:
                        for n in ids:
                            c.itemconfig(n, state="normal")
                        card_offset = [0, 0]
                        entry[1] = card_offset
                    if not shake_on:
                        continue
                    tick = int((t - t0) // 16)
                    goal = (2, -1) if tick == 0 else ((-2, 1) if tick == 1 else (0, 0))
                    mx, my = goal[0] - card_offset[0], goal[1] - card_offset[1]
                    if mx or my:
                        for n in ids:
                            c.move(n, mx, my)
                        card_offset[0], card_offset[1] = goal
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

        # --- History (F10)
        def _menu_panel(self, menu, h):
            """F10 menu: slanted yellow key chips in two rows of three, below them the status line as a
            solid yellow band with black type."""
            c = self.cv

            def fit(text, pt, room):
                n = len(text)
                while n > 4 and _estimate_width(_short(text, n), pt) > room:
                    n -= 1
                return _short(text, n)
            y0 = H - 24
            c.create_line(16, y0, W - 16, y0, fill=GREY, tags="ruett")
            c.create_polygon(*_parallelogram(16, y0 - 2, 70, y0 + 1), fill=YELLOW, outline="", tags="ruett")
            col = (W - 32) / 3.0
            # one chip width for all keys (the upper estimate runs about a fifth wide for bold Bahnschrift)
            kw = max(_estimate_width(key, 8) for key, _ in menu["keys"]) * 0.82 + 16
            for i, (key, label) in enumerate(menu["keys"]):
                x = 16 + (i % 3) * col
                y = y0 + 22 + (i // 3) * 26
                c.create_polygon(*_parallelogram(x, y - 10, x + kw, y + 10), fill=YELLOW, outline="", tags="ruett")
                c.create_text(x + kw / 2.0 + 1, y, text=key, fill=BLACK, font=(F_COORD, 8, "bold"), tags="ruett")
                c.create_text(x + kw + 10, y, anchor="w", text=fit(label, 10, (col - kw - 20) / 0.85), fill=WHITE,
                              font=(F_COORD, 10, "bold"), tags="ruett")
            b0, b1 = h - 38, h - 14
            c.create_polygon(*_parallelogram(16, b0, W - 20, b1), fill=YELLOW, outline="", tags="ruett")
            ys = (b0 + b1) / 2.0
            vw = _estimate_width(menu["version"], 8)
            x = 30.0
            room = W - 30 - vw - 14 - x
            for i, (label, val) in enumerate(menu["status"]):
                if i:
                    c.create_polygon(*_parallelogram(x - 14, ys - 6, x - 10, ys + 6), fill=BLACK, outline="",
                                     tags="ruett")
                lab = label.upper()
                lw = _estimate_width(lab, 8) + 5
                need = lw + _estimate_width(val, 9)
                if need > room:
                    val = fit(val, 9, max(0.0, room - lw))
                # label and value meet at a fixed gap, whatever the estimate says about the label
                c.create_text(x + lw - 5, ys, anchor="e", text=lab, fill=BLACK, font=(F_COORD, 8), tags="ruett")
                c.create_text(x + lw, ys, anchor="w", text=val, fill=BLACK, font=(F_COORD, 9, "bold"), tags="ruett")
                step = min(need, room) + 24
                x += step
                room -= step
            c.create_text(W - 30, ys, anchor="e", text=menu["version"], fill=BLACK, font=(F_COORD, 8, "bold"),
                          tags="ruett")

        def show_history(self, history, seconds=None, menu=None):
            h = H + MENU_H if menu else H
            self._reset(W, h)
            self.view = "history"
            c = self.cv
            entries = history[:5]
            c.create_text(16, 24, anchor="w", text=_short(tr("history"), 24), fill=WHITE, font=(F_NAME, 20),
                          tags="ruett")
            if entries:
                c.create_text(W - 16, 24, anchor="e", text=_short(tr("history_sub", n=len(entries)).upper(), 30),
                              fill=GREY_LIGHT, font=(F_COORD, 9), tags="ruett")
            else:
                head = tr("no_scan_yet")
                pt = 28
                while pt > 18 and _width_impact(head, pt) > 270:
                    pt -= 2
                n = len(head)
                while n > 4 and _width_impact(_short(head, n), pt) > 270:
                    n -= 1
                c.create_text(16, 130, anchor="sw", text=_short(head, n), fill=YELLOW, font=(F_NAME, pt),
                              tags="ruett")
                c.create_polygon(*_parallelogram(16, 140, 96, 146), fill=YELLOW, outline="", tags="ruett")
                c.create_text(16, 160, anchor="nw", text=tr("no_scan_sub"), fill=WHITE, font=(F_COORD, 10, "bold"),
                              width=270, tags="ruett")
            for i, e in enumerate(entries):
                y0 = 48 + i * 56
                is_sure = e["sure"]
                edge = YELLOW if (i == 0 and is_sure) else (SIGNAL_RED if not is_sure else "")
                c.create_polygon(*_parallelogram(16, y0, 296, y0 + 50), fill=SURFACE, outline=edge,
                                 width=2, dash=() if is_sure else (5, 3), tags="ruett")
                c.create_text(33, y0 + 25, anchor="w", text=str(i + 1), fill=YELLOW, font=(F_NAME, 28), tags="ruett")
                c.create_text(62, y0 + 15, anchor="w", text=_short(e["name"], 17), fill=WHITE,
                              font=(F_COORD, 11, "bold"), tags="ruett")
                c.create_text(62, y0 + 37, anchor="w", text=_short(e["region"], 20), fill=GREY_LIGHT,
                              font=(F_COORD, 9), tags="ruett")
                c.create_text(294, y0 + 15, anchor="e", text=e["grid"] + ("" if is_sure else " ?"),
                              fill=YELLOW if is_sure else SIGNAL_RED, font=(F_COORD, 14, "bold"), tags="ruett")
                c.create_text(290, y0 + 40, anchor="e", text=e["time"], fill=GREY_LIGHT, font=(F_MONO, 9),
                              tags="ruett")
            # large world map, labelled axes, numbered route
            gx, gy, G = 324, 48, 226
            self.images["karte"] = self.tk.PhotoImage(data=_ppm(_world_map(G, 0)), format="PPM")
            c.create_image(gx, gy, anchor="nw", image=self.images["karte"], tags="ruett")
            c.create_rectangle(gx, gy, gx + G - 1, gy + G - 1, outline=GREY, tags="ruett")
            self.map_box = (gx, gy, gx + G, gy + G)
            cw = G / 26.0
            for k in (0, 5, 10, 15, 20, 25):
                c.create_text(gx + (k + 0.5) * cw, gy + G + 11, text=chr(65 + k), fill=GREY_LIGHT, font=(F_COORD, 8),
                              tags="ruett")
                c.create_text(gx + G + 6, gy + (k + 0.5) * cw, anchor="w", text=str(k + 1), fill=GREY_LIGHT,
                              font=(F_COORD, 8), tags="ruett")
            pts = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z is None:
                    continue
                pts.append((gx + (z[0] + 0.5) * cw, gy + (z[1] + 0.5) * cw, i, e["sure"]))
            path = list(reversed(pts))          # from oldest to newest
            lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]
            total = sum(lengths) or 1.0
            line = None
            if len(path) > 1:
                # all points created up front (coords needs the same number of values as at creation)
                line = c.create_line(*([path[0][0], path[0][1]] * len(path)), fill=YELLOW, width=3, tags="ruett")
            markers = []
            for x, y, i, is_sure in path:
                if is_sure:
                    # sure: solid yellow, black number
                    m = c.create_oval(x - 11, y - 11, x + 11, y + 11, fill=YELLOW, outline=BLACK, width=2,
                                      state="hidden", tags="ruett")
                    tint = BLACK
                else:
                    # unsure: hollow (black), red dashed outline, square
                    m = c.create_rectangle(x - 11, y - 11, x + 11, y + 11, fill=BLACK, outline=SIGNAL_RED, width=2,
                                           dash=(3, 2), state="hidden", tags="ruett")
                    tint = SIGNAL_RED
                n = c.create_text(x, y, text=str(i + 1), fill=tint, font=(F_COORD, 8, "bold"),
                                  state="hidden", tags="ruett")
                markers.append((m, n))
            if menu:
                self._menu_panel(menu, h)
            else:
                c.create_text(W - 16, H - 14, anchor="e", text=_short(tr("history_footer"), 60), fill=GREY_LIGHT,
                              font=(F_COORD, 8), tags="ruett")
            self._show(seconds)
            if self.sound:
                self.sound.play("open")
            if markers:
                for n in markers[0]:
                    c.itemconfig(n, state="normal")

            def frame(t):
                k = min(1.0, t / 400.0)
                goal = total * k
                line_pts = [path[0][0], path[0][1]]
                walked = 0.0
                reached = 0
                for j, L in enumerate(lengths):
                    a, b = path[j], path[j + 1]
                    if walked + L <= goal + 1e-6:
                        line_pts += [b[0], b[1]]
                        walked += L
                        reached = j + 1
                    else:
                        f = (goal - walked) / L if L else 0
                        line_pts += [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]
                        break
                if line is not None:
                    while len(line_pts) < 2 * len(path):
                        line_pts += line_pts[-2:]
                    c.coords(line, *line_pts)
                for j in range(reached + 1):
                    for n in markers[j]:
                        if c.itemcget(n, "state") == "hidden":
                            c.itemconfig(n, state="normal")
                return t < 400
            if line is not None:
                self.chain.start(16, frame)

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
