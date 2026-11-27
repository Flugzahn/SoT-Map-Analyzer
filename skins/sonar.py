# -*- coding: utf-8 -*-
"""Skin "sonar": the radar look, taken all the way.

An instrument that really pings. One idea of motion: rings that spread out from the
island that was found. Signature: the first ring sweeps once across the whole map,
then two very faint fixed circles stay around the cell. Layout: data on the left
(up to x=290), world map on the right.

All animation runs through the frame chain; every show_* method and hide() start
with stop(). After 1200 ms everything is still; only the scanning view keeps moving.
Soft glows are PNG images with alpha, computed once per step and kept.
"""
import math

import cv2
import numpy as np

from .sound import SoundBase, glide, echo, envelope, mix, normalize, sine, lowpass
from .frames import FrameChain

NAME = "sonar"
TITLE = "Sonar"
LOOPS = {}                      # no endless loop in result, history or message

# Colours; the muted tone is raised to #5aa9a3 for enough contrast
BG, SURFACE, LINE = "#050d11", "#0a1a20", "#12343d"
CYAN, AMBER_COLOR, RED, WHITE, MUTED = "#2ff3e0", "#ffb347", "#ff5c5c", "#e8fffb", "#5aa9a3"
GRID_LINE = "#0f2a31"                  # grid lines of the world map
ELL = "…"

FONT_MONO = "Consolas"
FONT_DISPLAY = "Bahnschrift"

# Glow behind the coordinate: radial ellipse, semi-axes 70 x 32 px, 35 % in the centre
GLOW_RX, GLOW_RY, GLOW_MAX = 70.0, 32.0, 0.35
GLOW_W, GLOW_H = 144, 68          # 9 792 px, kept below 10 000 px


# ----------------------------------------------------------------------------
# Sounds (at most 400 ms, loudest point within the first 80 ms)
# ----------------------------------------------------------------------------
def _bell(freq, ms=280):
    x = sine(freq, ms) + 0.3 * sine(freq * 2.76, ms)
    return envelope(x, 5, ms - 5, "exp")


def _k_scan():
    # 1400 -> 900 Hz in 120 ms; the echo is squeezed to a single repeat after 26 ms
    # so the sound stays below 150 ms. Attack of 5 ms (fades are at least 5 ms).
    x = envelope(glide(1400, 900, 120), 5, 110, "exp")
    x = echo(x, 26, 0.25, repeats=1)
    return normalize(envelope(x, 0, 6, "cos"), -16.0)


def _k_sure():
    # two bells, 880 Hz (0 ms) and 1320 Hz (90 ms); the second is quieter so the peak stays in front,
    # 240 ms decay and one echo instead of three: 370 ms instead of 505 ms
    a = _bell(880, 240)
    b = 0.7 * _bell(1320, 240)
    pause = np.zeros(int(44100 * 0.090))
    x = mix(a, np.concatenate([pause, b]))
    x = echo(x, 40, 0.2, repeats=1)
    return normalize(envelope(x, 0, 12, "cos"), -15.0)


def _k_unsure():
    a = envelope(sine(660, 110), 15, 30, "cos")
    b = 0.85 * envelope(sine(520, 110), 15, 40, "cos")
    return normalize(np.concatenate([a, b]), -16.0)


def _k_ready():
    x = envelope(sine(990, 140), 6, 110, "exp")
    x = echo(x, 70, 0.3, repeats=3)
    return normalize(envelope(x, 0, 8, "cos"), -15.0)


def _k_none():
    x = lowpass(envelope(sine(300, 160), 10, 60, "cos"), 1200)
    return normalize(envelope(x, 0, 6, "cos"), -16.0)


def _k_open():
    return normalize(envelope(glide(1200, 1500, 60), 6, 25, "cos"), -18.0)


def _k_close():
    return normalize(envelope(glide(1500, 1200, 60), 6, 25, "cos"), -18.0)


def _k_switch():
    tick = envelope(sine(2000, 14), 5, 8, "cos")
    pause = np.zeros(int(44100 * 0.056))
    return normalize(np.concatenate([tick, pause, 0.8 * tick]), -18.0)


SOUNDS = {"scan": _k_scan, "sure": _k_sure, "unsure": _k_unsure, "ready": _k_ready,
           "none": _k_none, "open": _k_open, "close": _k_close, "switch": _k_switch}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def _rgb(h):
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _hex(r, g, b):
    return "#%02x%02x%02x" % (max(0, min(255, int(round(r)))), max(0, min(255, int(round(g)))),
                              max(0, min(255, int(round(b)))))


def _mix(a, b, f):
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return _hex(ra + (rb - ra) * f, ga + (gb - ga) * f, ba + (bb - ba) * f)


def _steps(accent):
    """Four steps from the accent colour to the line colour (rings)."""
    return [accent, _mix(accent, LINE, 0.4), _mix(accent, LINE, 0.7), LINE]


def _ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) * (1.0 - p)


def _png(bgra):
    return cv2.imencode(".png", np.ascontiguousarray(bgra))[1].tobytes()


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


def _circle(cx, cy, r, n=48):
    pts = []
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return pts


def _arcs(cx, cy, r, box):
    """Circle as polylines, keeping only points inside box (x0, y0, x1, y1) so the rings stay on
    the map. Returns at most five connected pieces."""
    x0, y0, x1, y1 = box
    n = max(32, min(180, int(r * 0.9)))
    inside = []
    for k in range(n):
        a = 2 * math.pi * k / n
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        inside.append((x0 + 1 <= x <= x1 - 1 and y0 + 1 <= y <= y1 - 1, x, y))
    if all(i for i, _, _ in inside):
        pts = []
        for _, x, y in inside + inside[:1]:
            pts += [x, y]
        return [pts]
    # start at the first point outside so no piece wraps around the start
    s = next(k for k, (i, _, _) in enumerate(inside) if not i)
    seq = inside[s:] + inside[:s]
    pieces, current = [], []
    for i, x, y in seq:
        if i:
            current += [x, y]
        elif current:
            if len(current) >= 4:
                pieces.append(current)
            current = []
    if len(current) >= 4:
        pieces.append(current)
    pieces.sort(key=len, reverse=True)
    return pieces[:5]


# Estimated widths (96 dpi) for shortening and spare room. Based on the wider of the possible
# fonts (fallback or Windows), so the spare room holds everywhere.
def _width_mono(text, pt):
    return len(text) * 0.6 * pt * 96 / 72.0


def _width_display(text, pt):
    em = 0.0
    for ch in text:
        if ch in " .,:;'!|il-":
            em += 0.32
        elif ch.isupper():
            em += 0.72
        elif ch.isdigit():
            em += 0.58
        elif ch == "?":
            em += 0.6
        else:
            em += 0.58
    return em * pt * 96 / 72.0


def _fit(text, max_px, span):
    """Shortens text to max_px: whole words with an ellipsis, otherwise characters."""
    if span(text) <= max_px:
        return text
    by_word = by_char = ELL
    words = text.split()
    for k in range(len(words) - 1, 0, -1):
        t = " ".join(words[:k]).rstrip(" -:,/") + ELL
        if span(t) <= max_px:
            by_word = t
            break
    for k in range(len(text) - 1, 0, -1):
        t = text[:k].rstrip(" -:,/") + ELL
        if span(t) <= max_px:
            by_char = t
            break
    # whole words, as long as that loses at most three characters more than a hard cut
    return by_word if len(by_word) + 3 >= len(by_char) else by_char


def setup(sma):
    tr = sma.tr
    OW, OH, STRIP_H, CELL, TW, TH = sma.OW, sma.OH, sma.STRIP_H, sma.CELL, sma.TW, sma.TH
    GX, GY = 306, 62
    G = CELL * 26
    MAP_RECT = (GX, GY, GX + G, GY + G)
    LEFT_EDGE = 280                 # right edge of the left column (at most 290; 6 px gap to "26")

    def mono(pt):
        return lambda s: _width_mono(s, pt)

    def display(pt):
        return lambda s: _width_display(s, pt)
    MENU_H = 76                     # F10 menu: the window grows at the bottom by this much

    class Sound(SoundBase):
        SOUNDS = SOUNDS

    # ------------------------------------------------------------------------
    # Overlay
    # ------------------------------------------------------------------------
    class Overlay(sma.Overlay):
        sound = None

        def __init__(self, tk, mon):
            sma.Overlay.__init__(self, tk, mon)
            self.root.attributes("-alpha", 0.96)
            self.root.configure(bg=BG)
            self.cv.config(bg=BG)
            self.chain = FrameChain(self.root)
            self.glow = {}            # (colour, step) -> PhotoImage (glow behind the coordinate)
            self.scan_glow = None          # glow under the scan line, computed once
            self.glow_img = None
            self.img = None
            self.strips = []          # darkened strips of the thumbnail, computed once per result
            self.map_box = None

        # --- Basics ----------------------------------------------------------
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

        def _draw_frame(self, title, accent, h, corner=18):
            c = self.cv
            self._resize(h)
            c.delete("all")
            self.glow_img = None
            c.create_rectangle(1, 1, OW - 2, h - 2, outline=LINE, width=1)
            corners = []
            for (x, y, dx, dy) in ((2, 2, 1, 1), (OW - 3, 2, -1, 1), (2, h - 3, 1, -1), (OW - 3, h - 3, -1, -1)):
                a = c.create_line(x, y, x + dx * corner, y, fill=accent, width=2)
                b = c.create_line(x, y, x, y + dy * corner, fill=accent, width=2)
                corners.append((a, b, x, y, dx, dy))
            c.create_text(16, 18, anchor="w", text="MAP-ANALYZER", fill=accent, font=(FONT_MONO, 11, "bold"))
            if title:
                c.create_text(OW - 16, 18, anchor="e", text=title, fill=MUTED, font=(FONT_MONO, 9))
            c.create_line(12, 34, OW - 12, 34, fill=LINE)
            return corners

        def _menu_panel(self, menu, h):
            """F10 menu: key caps in two rows of three, below them the status line with a sonar blip."""
            c = self.cv
            y0 = OH - 30
            c.create_line(12, y0, OW - 12, y0, fill=LINE)
            col = (OW - 32) / 3.0
            for i, (key, label) in enumerate(menu["keys"]):
                x = 16 + (i % 3) * col
                y = y0 + 18 + (i // 3) * 22
                kw = _width_mono(key, 8) + 10
                c.create_rectangle(x, y - 8, x + kw, y + 8, outline=LINE, fill=SURFACE)
                c.create_text(x + kw / 2.0, y, text=key, fill=CYAN, font=(FONT_MONO, 8, "bold"))
                c.create_text(x + kw + 6, y, anchor="w", text=_fit(label, col - kw - 14, mono(8)), fill=WHITE,
                              font=(FONT_MONO, 8))
            y1 = h - 38
            c.create_line(12, y1, OW - 12, y1, fill=LINE)
            ys = h - 20
            c.create_oval(16, ys - 3, 22, ys + 3, outline=CYAN, fill=CYAN)
            vw = _width_mono(menu["version"], 8)
            x, room = 30.0, OW - 16 - vw - 16 - 30
            for label, value in menu["status"]:
                lab = label.upper()
                need = _width_mono(lab, 8) + 6 + _width_mono(value, 8)
                if need > room:
                    value = _fit(value, max(0.0, room - _width_mono(lab, 8) - 6), mono(8))
                c.create_text(x, ys, anchor="w", text=lab, fill=MUTED, font=(FONT_MONO, 8))
                c.create_text(x + _width_mono(lab, 8) + 6, ys, anchor="w", text=value, fill=CYAN,
                              font=(FONT_MONO, 8, "bold"))
                step = min(need, room) + 18
                x += step
                room -= step
            c.create_text(OW - 16, ys, anchor="e", text=menu["version"], fill=MUTED, font=(FONT_MONO, 8))

        def _grow_corners(self, corners, length):
            L = max(1, length)
            for a, b, x, y, dx, dy in corners:
                self.cv.coords(a, x, y, x + dx * L, y)
                self.cv.coords(b, x, y, x, y + dy * L)

        def _map_labels(self, title, cell=None, accent=CYAN):
            """Title and axes: A, F, K, P, U, Z and 1, 6, 11, 16, 21, 26 in 8 pt; the axis values of the
            cell are highlighted (column on a second line below the letters, row in its place)."""
            c = self.cv
            c.create_text(GX, 48, anchor="w", text=title, fill=MUTED, font=(FONT_MONO, 8))
            col = row = None
            if cell:
                col, row = cell
            for k in (0, 5, 10, 15, 20, 25):
                c.create_text(GX + k * CELL + CELL // 2, GY + G + 13, text=chr(65 + k), fill=MUTED,
                              font=(FONT_MONO, 8))
                if row is not None and (k == row or abs(k - row) == 1):
                    continue                # the row label of the cell goes here (9 px spacing leaves no room)
                c.create_text(GX - 6, GY + k * CELL + CELL // 2, anchor="e", text=str(k + 1), fill=MUTED,
                              font=(FONT_MONO, 8))
            if cell:
                c.create_text(GX + col * CELL + CELL // 2, GY + G + 31, text=chr(65 + col), fill=accent,
                              font=(FONT_MONO, 9, "bold"))
                c.create_text(GX - 6, GY + row * CELL + CELL // 2, anchor="e", text=str(row + 1), fill=accent,
                              font=(FONT_MONO, 9, "bold"))

        def _band(self, cell, accent):
            """Row and column of the cell as a faint band."""
            c = self.cv
            col, row = cell
            tint = _mix(SURFACE, accent, 0.13)
            c.create_rectangle(GX + col * CELL, GY + 1, GX + (col + 1) * CELL, GY + G - 1, outline="", fill=tint)
            c.create_rectangle(GX + 1, GY + row * CELL, GX + G - 1, GY + (row + 1) * CELL, outline="", fill=tint)

        def _marker_label(self, cell, text, accent):
            """Small coordinate next to the marker, on a solid patch against the grid lines; stays inside the map."""
            c = self.cv
            col, row = cell
            cx, cy = GX + col * CELL, GY + row * CELL
            w = _width_mono(text, 10)
            pad = 6
            if cx + CELL + 10 + w + pad <= GX + G - 2:
                x0 = cx + CELL + 10
            else:
                x0 = cx - 10 - w
            y = cy - 11 if row > 2 else cy + CELL + 13
            c.create_rectangle(x0 - pad, y - 7 - pad, x0 + w + pad, y + 7 + pad, outline="", fill=SURFACE)
            c.create_text(x0, y, anchor="w", text=text, fill=accent, font=(FONT_MONO, 10, "bold"))

        # --- Images ----------------------------------------------------------
        def _glow_image(self, accent, step):
            """Glow behind the coordinate as a radial ellipse, one step per 16 ms (0 to 15), computed once."""
            key = (accent, step)
            if key in self.glow:
                return self.glow[key]
            p = _ease_out(min(1.0, step * 16.0 / 250.0))
            W, H = GLOW_W, GLOW_H
            ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
            k = 0.45 + 0.55 * p
            d = np.sqrt(((xs - W / 2.0) / (GLOW_RX * k)) ** 2 + ((ys - H / 2.0) / (GLOW_RY * k)) ** 2)
            a = np.clip(1.0 - d, 0, 1) ** 1.6 * (GLOW_MAX * p)
            a = np.clip(a * 255.0, 0, 255).astype(np.uint8)
            rr, gg, bb = _rgb(accent)
            bgra = np.zeros((H, W, 4), np.uint8)
            bgra[:, :, 0], bgra[:, :, 1], bgra[:, :, 2], bgra[:, :, 3] = bb, gg, rr, a
            img = self.tk.PhotoImage(data=_png(bgra), format="PNG")
            self.glow[key] = img
            return img

        def _scan_glow_image(self):
            if self.scan_glow is None:
                W, H = OW - 8, 24
                y = np.arange(H, dtype=np.float32)
                a = (np.exp(-y / 7.0) * 0.55 * 255.0).astype(np.uint8)
                rr, gg, bb = _rgb(CYAN)
                bgra = np.zeros((H, W, 4), np.uint8)
                bgra[:, :, 0], bgra[:, :, 1], bgra[:, :, 2] = bb, gg, rr
                bgra[:, :, 3] = a[:, None]
                self.scan_glow = self.tk.PhotoImage(data=_png(bgra), format="PNG")
            return self.scan_glow

        # --- Views -----------------------------------------------------------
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
            h = OH
            corners = self._draw_frame("", CYAN, h, corner=1)
            y0, y1 = 38, h - 30
            sheen = c.create_image(4, y0, anchor="nw", image=self._scan_glow_image())
            scan_line = c.create_line(4, y0, OW - 4, y0, fill=CYAN, width=2)
            c.create_text(OW // 2, h // 2, text="SCANNING", fill=CYAN, font=(FONT_MONO, 18, "bold"))
            corners_done = [False]

            def frame(t):
                if not corners_done[0]:
                    self._grow_corners(corners, int(round(18 * min(1.0, t / 80.0))))
                    corners_done[0] = t >= 80
                y = y0 + (y1 - y0) * ((t % 600) / 600.0)
                c.coords(scan_line, 4, y, OW - 4, y)
                c.coords(sheen, 4, y + 1)
                return True
            self._show(None)
            self.chain.start(16, frame)
            self._play("scan")

        def show_message(self, head, sub, color=sma.AMBER, ms=None, seconds=sma.OVERLAY_SECONDS, kind=None):
            self._stop()
            self.view = "message"
            c = self.cv
            h = OH
            corners = self._draw_frame("" if ms is None else "%d ms" % ms, color, h, corner=1)
            by_char = kind in ("none", "switch")
            cy = 216 if by_char else h // 2 - 14
            beam = []
            if kind == "none":
                # Radar that finds nothing: 120 px circle, one beam sweeps once (600 ms)
                rx, ry, r = OW // 2, 116, 60
                c.create_oval(rx - r, ry - r, rx + r, ry + r, outline=color, width=2)
                c.create_oval(rx - 30, ry - 30, rx + 30, ry + 30, outline=LINE, width=1)
                c.create_line(rx - r + 4, ry, rx + r - 4, ry, fill=LINE)
                c.create_line(rx, ry - r + 4, rx, ry + r - 4, fill=LINE)
                c.create_oval(rx - 2, ry - 2, rx + 2, ry + 2, outline="", fill=color)
                for k, st in enumerate(_steps(color)[::-1]):            # tail faint at the back, tip bright in front
                    beam.append((c.create_line(rx, ry, rx, ry, fill=st, width=2, state="hidden"), 3 - k))
            elif kind == "switch":
                # two screens drawn as lines, the active one bright
                for s, active in ((-1, False), (1, True)):
                    mx = OW // 2 + s * 62
                    f = color if active else LINE
                    wd = 2 if active else 1
                    c.create_rectangle(mx - 44, 76, mx + 44, 136, outline=f, width=wd)
                    c.create_line(mx, 136, mx, 150, fill=f, width=wd)
                    c.create_line(mx - 18, 150, mx + 18, 150, fill=f, width=wd)
                    if active:
                        c.create_rectangle(mx - 36, 84, mx + 36, 128, outline="", fill=_mix(BG, color, 0.18))
            c.create_text(OW // 2, cy, text=head, fill=color, font=(FONT_MONO, 18, "bold"), width=OW - 60, justify="center")
            c.create_text(OW // 2, cy + 34, text=sub, fill=WHITE, font=(FONT_MONO, 10), anchor="n",
                          width=OW - 60, justify="center")

            def frame(t):
                self._grow_corners(corners, int(round(18 * min(1.0, t / 80.0))))
                if beam:
                    p = (t - 60) / 600.0
                    for item, lag in beam:
                        q = p - lag * 0.035
                        if 0 <= q < 1:
                            a = -math.pi / 2 + 2 * math.pi * q
                            c.coords(item, OW // 2, 116, OW // 2 + 56 * math.cos(a), 116 + 56 * math.sin(a))
                            c.itemconfig(item, state="normal")
                        else:
                            c.itemconfig(item, state="hidden")
                return t < 800
            self._show(seconds)
            self.chain.start(16, frame)
            sound_name = {"none": "none", "switch": "switch", "ready": "ready"}.get(kind)
            if sound_name:
                self._play(sound_name)

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None):
            single_screen = not (self.visible and self.view == "scanning")
            self._stop()
            self.view = "result"
            c = self.cv
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            accent = CYAN if sure else AMBER_COLOR
            grid, region = sma.INFO.get(name, ("?", "?"))
            has_strip = bool(history) and len(history) > 1
            h = OH + STRIP_H if has_strip else OH
            cell = _cell(grid)
            coord = grid if sure else grid + " ?"
            # single-screen version: decoration squeezed to at most 400 ms
            f = 0.6 if single_screen else 1.0

            # Map area first: band, rings and grid lie below the frame and the texts
            c.delete("all")
            self._resize(h)
            c.create_rectangle(GX, GY, GX + G, GY + G, outline=LINE, fill=SURFACE)
            self.map_box = MAP_RECT
            if cell:
                self._band(cell, accent)
            grid_lines = []
            for k in range(1, 26):
                v = c.create_line(GX + k * CELL, GY + 1, GX + k * CELL, GY + G - 1, fill=GRID_LINE, state="hidden")
                w = c.create_line(GX + 1, GY + k * CELL, GX + G - 1, GY + k * CELL, fill=GRID_LINE, state="hidden")
                grid_lines.append((k, v, w))
            opt = {"width": 2} if sure else {"width": 2, "dash": (5, 4)}
            # five polylines per ring (a circle clipped to the map breaks into up to five arcs)
            rings = [[c.create_line(0, 0, 1, 1, fill=accent, state="hidden", **opt) for _ in range(5)]
                     for _ in range(3)]
            fixed = []
            ccx = ccy = None
            if cell:
                col, row = cell
                cx, cy = GX + col * CELL, GY + row * CELL
                ccx, ccy = cx + CELL / 2.0, cy + CELL / 2.0
                # two very faint fixed circles around the cell, they stay after the entrance
                fopt = {} if sure else {"dash": (3, 4)}
                for r in (16, 30):
                    for pts in _arcs(ccx, ccy, r, MAP_RECT):
                        fixed.append(c.create_line(*pts, fill=_mix(LINE, accent, 0.22), width=1, state="hidden",
                                                   **fopt))
                c.create_line(ccx, GY + 1, ccx, GY + G - 1, fill=accent, dash=(2, 3))
                c.create_line(GX + 1, ccy, GX + G - 1, ccy, fill=accent, dash=(2, 3))
                c.create_rectangle(cx, cy, cx + CELL, cy + CELL, outline=WHITE, fill=accent)
                self._marker_label(cell, coord, WHITE)

            # Frame
            c.create_rectangle(1, 1, OW - 2, h - 2, outline=LINE, width=1)
            for (x, y, dx, dy) in ((2, 2, 1, 1), (OW - 3, 2, -1, 1), (2, h - 3, 1, -1), (OW - 3, h - 3, -1, -1)):
                c.create_line(x, y, x + dx * 18, y, fill=accent, width=2)
                c.create_line(x, y, x, y + dy * 18, fill=accent, width=2)
            c.create_text(16, 18, anchor="w", text="MAP-ANALYZER", fill=accent, font=(FONT_MONO, 11, "bold"))
            c.create_text(OW - 16, 18, anchor="e", text="%d ms" % ms, fill=MUTED, font=(FONT_MONO, 9))
            c.create_line(12, 34, OW - 12, 34, fill=LINE)
            self._map_labels(tr("world_map"), cell, accent)

            # left column (up to x=280): the glow behind the coordinate lies below all texts
            ky = 126
            kw = _width_display(coord, 40)
            sx = max(GLOW_W / 2 + 4, 16 + kw / 2.0)
            self.glow_img = self._glow_image(accent, 0)
            glow = c.create_image(sx - GLOW_W / 2, ky - GLOW_H / 2, anchor="nw", image=self.glow_img)
            c.create_text(16, 50, anchor="w", text=tr("sure") if sure else tr("unsure"),
                          fill=accent, font=(FONT_MONO, 9, "bold"))
            # Name: 20 pt (15 pt from 19 characters); if it does not fit, one size smaller, only then shorten
            label = name if sure else name + " ?"
            nmax = (LEFT_EDGE - 16) * 0.88
            gr = 20 if len(name) <= 18 else 15
            while gr > 13 and _width_display(label, gr) > nmax:
                gr -= 1
            c.create_text(16, 80, anchor="w", text=_fit(label, nmax, lambda s: _width_display(s, gr)),
                          fill=WHITE, font=(FONT_DISPLAY, gr, "bold"))
            c.create_text(16, ky, anchor="w", text=coord, fill=accent, font=(FONT_DISPLAY, 40, "bold"))
            rx = max(158, int(16 + kw + 14))
            region_w = LEFT_EDGE - rx
            c.create_text(rx, 112, anchor="w", text=_fit(tr("region"), region_w * 0.88, mono(8)), fill=MUTED,
                          font=(FONT_MONO, 8))
            c.create_text(rx, 122, anchor="nw", text=region, fill=WHITE, font=(FONT_MONO, 10), width=int(region_w * 0.88))

            # Features: the number shows its final value from the start, only the bar fills up
            c.create_text(16, 168, anchor="w", text=_fit(tr("features", n=inl), (LEFT_EDGE - 16) * 0.88, mono(8)),
                          fill=MUTED, font=(FONT_MONO, 8))
            bar = c.create_rectangle(16, 180, LEFT_EDGE, 188, outline=LINE, fill=SURFACE)
            full = (LEFT_EDGE - 16) * min(1.0, inl / 150.0)
            fill_rect = c.create_rectangle(16, 180, 16, 188, outline="", fill=accent, state="hidden")

            # Thumbnail: visible but darkened from the start, the wipe edge brightens it
            c.create_rectangle(16, 202, 18 + TW, 204 + TH, outline=LINE, fill=SURFACE)
            self.strips = []
            try:
                arr = np.ascontiguousarray(thumb)
                ppm = b"P6 %d %d 255\n" % (TW, TH) + arr.tobytes()
                self.img = self.tk.PhotoImage(data=ppm, format="PPM")
                c.create_image(17, 203, anchor="nw", image=self.img)
                dark = (arr.astype(np.float32) * 0.32 + np.array(_rgb(SURFACE), np.float32) * 0.4).astype(np.uint8)
                for y0 in range(0, TH, 5):
                    part = np.ascontiguousarray(dark[y0:y0 + 5])
                    hh = part.shape[0]
                    frame = self.tk.PhotoImage(data=b"P6 %d %d 255\n" % (TW, hh) + part.tobytes(), format="PPM")
                    self.strips.append((c.create_image(17, 203 + y0, anchor="nw", image=frame), frame, y0))
            except Exception:
                self.img = None
            edge = c.create_line(17, 203, 17 + TW, 203, fill=WHITE, width=2, state="hidden")
            c.create_text(16, 312, anchor="w", text=_fit(tr("ref_map"), (LEFT_EDGE - 16) * 0.88, mono(8)),
                          fill=MUTED, font=(FONT_MONO, 8))

            RX = 154                        # right block next to the thumbnail (6 px gap to the frame)
            vb = (GX - 19 - RX) * 0.88      # up to the row labels of the world map ("26" starts at x=287)
            c.create_text(RX, 204, anchor="nw", text=_fit(tr("second"), vb, mono(8)), fill=MUTED,
                          font=(FONT_MONO, 8))
            c.create_text(RX, 221, anchor="nw", text=_fit(second[1], vb, mono(9)), fill=WHITE, font=(FONT_MONO, 9))
            c.create_text(RX, 239, anchor="nw", text=_fit(tr("n_features", n=second[0]), vb, mono(9)),
                          fill=MUTED, font=(FONT_MONO, 9))
            c.create_text(RX, 263, anchor="nw", text=_fit(tr("frames"), vb, mono(8)), fill=MUTED,
                          font=(FONT_MONO, 8))
            c.create_text(RX, 280, anchor="nw", text=str(frames), fill=WHITE, font=(FONT_MONO, 9))
            c.create_text(16, h - 16, anchor="w", text=_fit(tr("footer"), (OW - 32) * 0.88, mono(8)),
                          fill=MUTED, font=(FONT_MONO, 8))

            tiles = self._history_strip(history) if has_strip else []

            # Order in which the grid lines appear: by distance to the cell (0 to 300 ms)
            if cell:
                col, row = cell

                def dist(k, z):
                    return z - k + 1 if k <= z else k - z
                dmax = max(1, max(max(dist(k, col), dist(k, row)) for k in range(1, 26)))
                step_ms = min(30.0, 300.0 / dmax) * f
                plan = [(dist(k, col) * step_ms, v) for k, v, w in grid_lines] +\
                       [(dist(k, row) * step_ms, w) for k, v, w in grid_lines]
            else:
                plan = [(0.0, v) for k, v, w in grid_lines] + [(0.0, w) for k, v, w in grid_lines]
            plan.sort()
            shown = [0]
            steps = _steps(accent)
            last_step = [-1]
            # Ring 1 sweeps once across the whole map (450 ms), rings 2 and 3 stay local (260 ms, 6 -> 70 px)
            if ccx is not None:
                r_far = max(math.hypot(ccx - x, ccy - y) for x in (GX, GX + G) for y in (GY, GY + G))
            else:
                r_far = 0
            ring_plan = [(150 * f, 450 * f, r_far), (270 * f, 260 * f, 70 if sure else 40),
                          (390 * f, 260 * f, 70 if sure else 40)]
            rings_end = max(a + d for a, d, _ in ring_plan)
            anim = {"feste": False, "kante": None, "streifen": 0, "breite": -1.0, "dx": 0.0}
            w0, w1 = 100 * f, 400 * f           # wipe edge and bar
            end = max(rings_end, w1, 300 * f, (720 * f if not sure else 0), 40 * len(tiles) + 170) + 20

            def set_ring(pieces, items, col_, span):
                for k, item in enumerate(items):
                    if k < len(pieces):
                        c.coords(item, *pieces[k])
                        c.itemconfig(item, state="normal", fill=col_, width=span)
                    else:
                        c.itemconfig(item, state="hidden")

            def frame(t):
                # grid lines from the cell outwards
                while shown[0] < len(plan) and plan[shown[0]][0] <= t:
                    c.itemconfig(plan[shown[0]][1], state="normal")
                    shown[0] += 1
                # glow behind the coordinate (0 to 250 ms), then fixed
                st = min(int(t // (16 * f)), 15)
                if st != last_step[0]:
                    last_step[0] = st
                    self.glow_img = self._glow_image(accent, st)
                    c.itemconfig(glow, image=self.glow_img)
                # rings
                if ccx is not None:
                    for i, (t0, duration, rmax) in enumerate(ring_plan):
                        p = (t - t0) / duration
                        items = rings[i]
                        if 0 <= p < 1:
                            r = 6 + (rmax - 6) * _ease_out(p)
                            set_ring(_arcs(ccx, ccy, r, MAP_RECT), items, steps[min(3, int(p * 4))],
                                        2 if p < 0.5 else 1)
                        elif p >= 1 and c.itemcget(items[0], "state") != "hidden":
                            set_ring([], items, accent, 1)
                    if t >= rings_end and not anim["feste"]:
                        anim["feste"] = True
                        for item in fixed:
                            c.itemconfig(item, state="normal")
                # bar fills up; unsure: shakes twice (+-2 px)
                p = max(0.0, min(1.0, (t - w0) / (w1 - w0)))
                span = full * _ease_out(p)
                dx = 0.0
                if not sure and 600 * f <= t < 720 * f:
                    dx = round(2.0 * math.sin(2 * math.pi * (t - 600 * f) / (60 * f)))
                if span != anim["breite"] or dx != anim["dx"]:
                    anim["breite"], anim["dx"] = span, dx
                    if span >= 1:
                        c.coords(fill_rect, 16 + dx, 180, 16 + span + dx, 188)
                        c.itemconfig(fill_rect, state="normal")
                    c.coords(bar, 16 + dx, 180, LEFT_EDGE + dx, 188)
                # thumbnail: the wipe edge brightens it strip by strip
                q = (t - w0) / (w1 - w0)
                if 0 <= q < 1:
                    y = 203 + TH * q
                    while anim["streifen"] < len(self.strips) and\
                            self.strips[anim["streifen"]][2] + 5 <= TH * q + 0.01:
                        c.itemconfig(self.strips[anim["streifen"]][0], state="hidden")
                        anim["streifen"] += 1
                    c.coords(edge, 17, y, 17 + TW, y)
                    c.itemconfig(edge, state="normal")
                elif q >= 1 and anim["kante"] is None:
                    anim["kante"] = True
                    for item, _, _ in self.strips:
                        c.itemconfig(item, state="hidden")
                    c.itemconfig(edge, state="hidden")
                # history strip: tiles slide in from below
                for i, (tag, offset) in enumerate(tiles):
                    p = (t - 40 * i) / 160.0
                    target = 12.0 * (1.0 - _ease_out(p))
                    if abs(target - offset[0]) > 0.01:
                        c.move(tag, 0, target - offset[0])
                        offset[0] = target
                return t < end

            self._show(seconds)
            self.chain.start(16, frame)
            self._play("sure" if sure else "unsure")

        def _history_strip(self, history):
            """Recent scans as tiles below the result; they start 12 px lower and slide in."""
            c = self.cv
            c.create_text(16, OH - 36, anchor="w", text=_fit(tr("history"), 200, mono(8)), fill=MUTED,
                          font=(FONT_MONO, 8))
            w = (OW - 32 - 4 * 6) / 5.0
            y0, y1 = OH - 24, OH + 46
            inside = (w - 16) * 0.88
            tiles = []
            for i, e in enumerate(history[:5]):
                tag = "kachel%d" % i
                x = 16 + i * (w + 6)
                is_sure = e["sure"]
                col = (CYAN if is_sure else AMBER_COLOR) if i == 0 else (MUTED if is_sure else AMBER_COLOR)
                c.create_rectangle(x, y0 + 12, x + w, y1 + 12, outline=CYAN if i == 0 else LINE,
                                   fill=SURFACE, tags=tag)
                # unsure: question mark right next to the coordinate
                c.create_text(x + 8, y0 + 28, anchor="w", text=e["grid"] + ("" if is_sure else "?"),
                              fill=col, font=(FONT_MONO, 10, "bold"), tags=tag)
                c.create_text(x + w - 8, y0 + 28, anchor="e", text=e["time"], fill=MUTED,
                              font=(FONT_MONO, 9), tags=tag)
                c.create_text(x + 8, y0 + 47, anchor="w", text=_fit(e["name"], inside, mono(9)), fill=WHITE,
                              font=(FONT_MONO, 9), tags=tag)
                c.create_text(x + 8, y0 + 64, anchor="w", text=_fit(e["region"], inside, mono(9)),
                              fill=MUTED, font=(FONT_MONO, 9), tags=tag)
                tiles.append((tag, [12.0]))
            return tiles

        def show_history(self, history, seconds=None, menu=None):
            self._stop()
            self.view = "history"
            c = self.cv
            h = OH + MENU_H if menu else OH
            c.delete("all")
            self._resize(h)
            self.glow_img = None
            c.create_rectangle(GX, GY, GX + G, GY + G, outline=LINE, fill=SURFACE)
            self.map_box = MAP_RECT
            for k in range(1, 26):
                c.create_line(GX + k * CELL, GY + 1, GX + k * CELL, GY + G - 1, fill=GRID_LINE)
                c.create_line(GX + 1, GY + k * CELL, GX + G - 1, GY + k * CELL, fill=GRID_LINE)
            c.create_rectangle(1, 1, OW - 2, h - 2, outline=LINE, width=1)
            for (x, y, dx, dy) in ((2, 2, 1, 1), (OW - 3, 2, -1, 1), (2, h - 3, 1, -1), (OW - 3, h - 3, -1, -1)):
                c.create_line(x, y, x + dx * 18, y, fill=CYAN, width=2)
                c.create_line(x, y, x, y + dy * 18, fill=CYAN, width=2)
            c.create_text(16, 18, anchor="w", text="MAP-ANALYZER", fill=CYAN, font=(FONT_MONO, 11, "bold"))
            c.create_text(OW - 16, 18, anchor="e", text=tr("history"), fill=MUTED, font=(FONT_MONO, 9))
            c.create_line(12, 34, OW - 12, 34, fill=LINE)
            self._map_labels(tr("world_map"))
            entries = history[:5]
            if entries:
                c.create_text(16, 50, anchor="w", text=tr("history_sub", n=len(entries)), fill=CYAN,
                              font=(FONT_MONO, 9, "bold"))
            else:
                c.create_text(16, 118, anchor="w", text=_fit(tr("no_scan_yet"), LEFT_EDGE - 16, display(16)),
                              fill=AMBER_COLOR, font=(FONT_DISPLAY, 16, "bold"))
                c.create_text(16, 146, anchor="nw", text=tr("no_scan_sub"), fill=MUTED, font=(FONT_MONO, 9),
                              width=LEFT_EDGE - 24)
            rows = []
            for i, e in enumerate(entries):
                tag = "zeile%d" % i
                y = 66 + i * 52
                col = CYAN if e["sure"] else AMBER_COLOR
                kt = e["grid"] + ("" if e["sure"] else " ?")
                c.create_rectangle(8 - 16, y, 276 - 16, y + 46, outline=CYAN if i == 0 else LINE,
                                   fill=SURFACE if i == 0 else BG, tags=tag)
                if e["sure"]:
                    c.create_oval(13 - 16, y + 10, 39 - 16, y + 36, outline=col, width=2, tags=tag)
                else:
                    c.create_line(*_circle(26 - 16, y + 23, 13, 32), fill=col, width=2, dash=(3, 2), tags=tag)
                c.create_text(26 - 16, y + 23, text=str(i + 1), fill=col, font=(FONT_MONO, 8, "bold"), tags=tag)
                nb = (268 - 48 - _width_mono(kt, 13) - 8) * 0.88
                c.create_text(48 - 16, y + 14, anchor="w", text=_fit(e["name"], nb, mono(10)), fill=WHITE,
                              font=(FONT_MONO, 10, "bold"), tags=tag)
                c.create_text(48 - 16, y + 33, anchor="w", text=_fit(e["region"], 150, mono(9)), fill=MUTED,
                              font=(FONT_MONO, 9), tags=tag)
                c.create_text(268 - 16, y + 14, anchor="e", text=kt, fill=col,
                              font=(FONT_MONO, 13, "bold"), tags=tag)
                c.create_text(268 - 16, y + 33, anchor="e", text=e["time"], fill=MUTED, font=(FONT_MONO, 9),
                              tags=tag)
                rows.append((tag, [-16.0]))
            if menu:
                self._menu_panel(menu, h)
            else:
                c.create_text(16, OH - 16, anchor="w", text=_fit(tr("history_footer"), (OW - 32) * 0.88, mono(8)),
                              fill=MUTED, font=(FONT_MONO, 8))

            # Route, oldest scan first, newest last; points numbered, unsure ones hollow
            pts = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z:
                    pts.append((GX + z[0] * CELL + CELL / 2.0, GY + z[1] * CELL + CELL / 2.0, i, e["sure"]))
            pts.reverse()
            n_seg = max(1, len(pts) - 1)
            seg_ms = 500.0 / n_seg
            segments = []
            for (x1, y1, _, _), (x2, y2, _, _) in zip(pts, pts[1:]):
                segments.append((c.create_line(x1, y1, x1, y1, fill=MUTED, dash=(2, 3), state="hidden"),
                                 x1, y1, x2, y2))
            points = []
            for j, (x, y, i, is_sure) in enumerate(pts):
                col = CYAN if is_sure else AMBER_COLOR
                ping = c.create_oval(x - 4, y - 4, x + 4, y + 4, outline=col, width=1, state="hidden")
                parts = []
                if i == 0:
                    parts.append(c.create_oval(x - 15, y - 15, x + 15, y + 15, outline=col, width=1, state="hidden"))
                if is_sure:
                    parts.append(c.create_oval(x - 11, y - 11, x + 11, y + 11, outline=col, width=2, fill=col,
                                               state="hidden"))
                else:
                    parts.append(c.create_oval(x - 12, y - 12, x + 12, y + 12, outline="", fill=SURFACE, state="hidden"))
                    parts.append(c.create_line(*_circle(x, y, 12, 32), fill=col, width=1, dash=(3, 2), state="hidden"))
                parts.append(c.create_text(x, y, text=str(i + 1), fill=BG if is_sure else col,
                                           font=(FONT_MONO, 8, "bold"), state="hidden"))
                points.append((j * seg_ms if len(pts) > 1 else 0.0, x, y, ping, parts, _steps(col), [0]))

            def frame(t):
                for i, (tag, offset) in enumerate(rows):
                    p = (t - 40 * i) / 180.0
                    target = -16.0 * (1.0 - _ease_out(p))
                    if abs(target - offset[0]) > 0.01:
                        c.move(tag, target - offset[0], 0)
                        offset[0] = target
                for j, (lin, x1, y1, x2, y2) in enumerate(segments):
                    p = (t - j * seg_ms) / seg_ms
                    if 0 < p <= 1.0 + 16.0 / seg_ms:
                        p = min(1.0, p)
                        c.coords(lin, x1, y1, x1 + (x2 - x1) * p, y1 + (y2 - y1) * p)
                        c.itemconfig(lin, state="normal")
                for t0, x, y, ping, parts, st, phase in points:
                    if t >= t0:
                        if phase[0] == 0:           # 0 hidden, 1 ping running, 2 done
                            for k in parts:
                                c.itemconfig(k, state="normal")
                            phase[0] = 1
                        p = (t - t0) / 240.0
                        if p < 1:
                            r = 11 + 9 * _ease_out(p)
                            c.coords(ping, x - r, y - r, x + r, y + r)
                            c.itemconfig(ping, state="normal", outline=st[min(3, int(p * 4))])
                        elif phase[0] == 1:
                            c.itemconfig(ping, state="hidden")
                            phase[0] = 2
                return t < 800
            self._show(seconds)
            self.chain.start(16, frame)
            self._play("open")

    # ------------------------------------------------------------------------
    # Intro
    # ------------------------------------------------------------------------
    class Splash:
        sound = None
        W, H = 760, 420
        CX, CY, R = 170, 200, 118
        SWEEP_MS = 1200.0                 # ms per turn of the beam
        STEP_DEG = 6                       # degrees per computed radar image

        def __init__(self, tk, root, mon, on_done):
            self.tk = tk
            self.on_done = on_done
            self.loaded = False
            self.done = False
            self.t_loaded = None
            self.subline_shown = False
            self.title_text = None
            self.shown_status = None
            self.status = tr("loading")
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
            self.radar = {}
            self.frame = None
            self._base_image()
            self._build()
            self.root = w                   # needed by the fallback via sma.Overlay._no_focus on older program versions
            try:
                sma.no_focus(w)
            except AttributeError:
                sma.Overlay._no_focus(self)
            self.chain.start(16, self._frame)

        # --- Radar as an opaque image: background, rings, afterglow trail, blips with glow, beam
        def _base_image(self):
            R, S = self.R, 2 * self.R + 8
            self.S = S
            self.x0, self.y0 = self.CX - S // 2, self.CY - S // 2
            base = np.zeros((S, S, 3), np.float32)
            base[:, :] = _rgb(BG)
            grid_col = np.array(_rgb("#08181d"), np.float32)
            for gx in range(0, self.W, 28):
                if self.x0 <= gx < self.x0 + S:
                    base[:, gx - self.x0] = grid_col
            for gy in range(0, self.H, 28):
                if self.y0 <= gy < self.y0 + S:
                    base[gy - self.y0, :] = grid_col
            c0 = S // 2
            lin = tuple(float(v) for v in _rgb(LINE))
            for k in (1.0, 0.72, 0.44, 0.16):
                cv2.circle(base, (c0, c0), int(round(R * k)), lin, 1, cv2.LINE_AA)
            cv2.line(base, (c0 - R, c0), (c0 + R, c0), lin, 1, cv2.LINE_AA)
            cv2.line(base, (c0, c0 - R), (c0, c0 + R), lin, 1, cv2.LINE_AA)
            self.base = base
            ys, xs = np.mgrid[0:S, 0:S].astype(np.float32)
            # angle per pixel in quarter degrees; the trail comes from a lookup table (cheap per frame)
            self.angle_q = (np.round(((np.degrees(np.arctan2(ys - c0, xs - c0)) + 360.0) % 360.0) * 4).astype(np.int32)) % 1440
            rr = np.sqrt((xs - c0) ** 2 + (ys - c0) ** 2)
            inside = np.clip(R + 0.5 - rr, 0, 1).astype(np.float32)
            self.cyan = np.array(_rgb(CYAN), np.float32)
            dgr = np.arange(1440, dtype=np.float32) / 4.0
            self.trail_lut = (np.exp(-dgr / 28.0) * (dgr < 120) * 0.42).astype(np.float32)
            self.inside = inside
            rnd = np.random.default_rng(7)
            self.blips = []
            py, px = np.mgrid[-8:9, -8:9].astype(np.float32)
            for _ in range(9):
                a = float(rnd.uniform(0, 360))
                d = float(rnd.uniform(25, 105))
                bx = c0 + d * math.cos(math.radians(a))
                by = c0 + d * math.sin(math.radians(a))
                ix, iy = int(round(bx)), int(round(by))
                blob = np.exp(-((px - (bx - ix)) ** 2 + (py - (by - iy)) ** 2) / (2 * 3.2 ** 2))
                self.blips.append((a, ix, iy, (blob[:, :, None] * self.cyan).astype(np.float32)))

        def _radar_image(self, step, first_turn):
            key = (step, first_turn)
            if key in self.radar:
                return self.radar[key]
            ang = step * self.STEP_DEG
            d = (ang * 4 - self.angle_q) % 1440              # quarter degrees behind the beam
            trail = self.trail_lut[d] * self.inside
            img = self.base + trail[:, :, None] * self.cyan
            grad_ms = 360.0 / self.SWEEP_MS
            for a, ix, iy, blob in self.blips:
                since = ((ang - a) % 360.0) / grad_ms        # ms since the beam hit the blip
                if first_turn and a > ang:
                    continue
                if since < 600:
                    k = (1.0 - since / 600.0) ** 1.5
                    img[iy - 8:iy + 9, ix - 8:ix + 9] += blob * (k * 1.1)
            np.clip(img, 0, 255, out=img)
            c0 = self.S // 2
            a = math.radians(ang)
            cv2.line(img, (c0, c0), (int(round(c0 + self.R * math.cos(a))), int(round(c0 + self.R * math.sin(a)))),
                     tuple(float(v) for v in self.cyan), 2, cv2.LINE_AA)
            rgb = np.ascontiguousarray(img.astype(np.uint8))
            ppm = b"P6 %d %d 255\n" % (self.S, self.S) + rgb.tobytes()
            frame = self.tk.PhotoImage(data=ppm, format="PPM")
            self.radar[key] = frame
            return frame

        def _build(self):
            c = self.cv
            W, H = self.W, self.H
            for gx in range(0, W, 28):
                c.create_line(gx, 0, gx, H, fill="#08181d")
            for gy in range(0, H, 28):
                c.create_line(0, gy, W, gy, fill="#08181d")
            self.frame = self._radar_image(0, True)
            self.radar_obj = c.create_image(self.x0, self.y0, anchor="nw", image=self.frame)
            self.ring = c.create_oval(0, 0, 1, 1, outline=CYAN, width=2, state="hidden")
            c.create_text(self.CX, self.CY + self.R + 18, text="", fill=MUTED, font=(FONT_MONO, 8), tags="scan")
            tx = 330
            self.tx = tx
            self.title = c.create_text(tx, 128, anchor="w", text="", fill=CYAN, font=(FONT_MONO, 30, "bold"))
            # signature, small and right-aligned below the title (title width: 12 characters Consolas 30)
            self.sig = c.create_text(tx + 274, 156, anchor="e", text="by FLUGZAHN", fill=MUTED,
                                     font=(FONT_MONO, 9), state="hidden")
            self.sub = c.create_text(tx + 2, 180, anchor="w", text=tr("subtitle"), fill=MUTED,
                                     font=(FONT_MONO, 10), state="hidden")
            bx0, by0, bw = tx + 2, 300, 390
            self.bx0, self.by0, self.bw = bx0, by0, bw
            c.create_rectangle(bx0, by0, bx0 + bw, by0 + 8, outline=LINE, fill=SURFACE)
            self.progress_bar = c.create_rectangle(bx0, by0, bx0 + 1, by0 + 8, outline="", fill=MUTED)
            self.stat = c.create_text(bx0, by0 + 26, anchor="w", text=self.status, fill=MUTED, font=(FONT_MONO, 10),
                                      width=W - bx0 - 20)
            self.hotkeys = c.create_text(bx0, by0 + 52, anchor="w", text=tr("hotkeys_splash"), fill=CYAN,
                                        font=(FONT_MONO, 10, "bold"), state="hidden", width=W - bx0 - 20)
            c.create_rectangle(1, 1, W - 2, H - 2, outline=LINE)
            L = 22
            for (x, y, dx, dy) in ((2, 2, 1, 1), (W - 3, 2, -1, 1), (2, H - 3, 1, -1), (W - 3, H - 3, -1, -1)):
                c.create_line(x, y, x + dx * L, y, fill=CYAN, width=2)
                c.create_line(x, y, x, y + dy * L, fill=CYAN, width=2)
            c.create_text(W - 16, H - 14, anchor="e", text="v" + sma.APP_VERSION, fill=MUTED, font=(FONT_MONO, 8))
            self.ring_r = math.hypot(max(self.CX, W - self.CX), max(self.CY, H - self.CY))

        def finish_loading(self, status):
            first = not self.loaded
            self.loaded = True
            self.status = status
            if first:
                self.t_loaded = None           # the next frame sets its own time
                if self.sound:
                    self.sound.play("ready")

        def _frame(self, t):
            c = self.cv
            if self.loaded and self.t_loaded is None:
                self.t_loaded = t
            # beam
            ang = (t * 360.0 / self.SWEEP_MS) % 360.0
            step = int(ang // self.STEP_DEG)
            new_img = self._radar_image(step, t < self.SWEEP_MS)
            if new_img is not self.frame:
                self.frame = new_img
                c.itemconfig(self.radar_obj, image=new_img)
            c.itemconfig("scan", text="SCAN %03d" % (int(t // 16) % 1000))
            # the title types itself (from 150 ms, 45 ms per character), then the underscore blinks
            title = "MAP-ANALYZER"
            n = max(0, min(len(title), int((t - 150) // 45) + 1)) if t >= 150 else 0
            cursor = "_" if (n < len(title) or int(t // 400) % 2 == 0) and t < 2200 else ""
            text = title[:n] + cursor
            if text != self.title_text:
                self.title_text = text
                c.itemconfig(self.title, text=text)
            if t >= 150 + 45 * len(title) and not self.subline_shown:
                self.subline_shown = True
                c.itemconfig(self.sig, state="normal")
                c.itemconfig(self.sub, state="normal")
            # progress and status
            if self.loaded:
                prog = 1.0
            else:
                prog = min(0.9, t / 2700.0)
            c.coords(self.progress_bar, self.bx0, self.by0, self.bx0 + max(1, int(self.bw * prog)), self.by0 + 8)
            if self.loaded:
                if self.shown_status != self.status:     # finish_loading may arrive more than once
                    self.shown_status = self.status
                    c.itemconfig(self.progress_bar, fill=CYAN)
                    c.itemconfig(self.stat, text=self.status, fill=WHITE)
                    c.itemconfig(self.hotkeys, state="normal")
            else:
                c.itemconfig(self.stat, text=self.status + "." * (int(t // 160) % 4))
            # ring from the radar centre to the window edge (300 ms from finish_loading)
            if self.t_loaded is not None:
                p = (t - self.t_loaded) / 300.0
                if p < 1:
                    r = 4 + (self.ring_r - 4) * _ease_out(p)
                    c.coords(self.ring, self.CX - r, self.CY - r, self.CX + r, self.CY + r)
                    c.itemconfig(self.ring, state="normal", outline=_steps(CYAN)[min(3, int(p * 4))],
                                 width=2 if p < 0.5 else 1)
                elif c.itemcget(self.ring, "state") != "hidden":
                    c.itemconfig(self.ring, state="hidden")
            # fade the window in and out
            a = 0.96
            if t < 250:
                a = 0.96 * t / 250.0
            if self.t_loaded is not None:
                fade_at = max(2500.0, self.t_loaded + 700.0)
                if t >= fade_at:
                    k = (t - fade_at) / 300.0
                    if k >= 1:
                        self._finish()
                        return False
                    a = 0.96 * (1.0 - k)
            self.win.attributes("-alpha", max(0.0, min(0.96, a)))
            return True

        def _finish(self):
            if self.done:
                return
            self.done = True
            self.chain.stop()
            self.radar = {}
            self.frame = None
            self.win.destroy()
            self.on_done()

    return Overlay, Splash, Sound
