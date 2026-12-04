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
LOOPS = {}                      # no endless loop in result, pages or message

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

# Menu page (also "Move overlay"): the window is as high as its rows need
MENU_TOP = 46                     # first row
MENU_ROW, MENU_ROW_H = 43, 38     # pitch and height of the rows
MENU_REST = 126                   # height of everything that is not a row
BAR_H = 40                        # bar with the navigation keys at the bottom of both pages

# History page: map on the left, instruments beside it, logbook below
HIST_PAGE_H = 634                 # the same for every number of islands
MX, MY, MC = 32, 48, 11           # map: left, top, size of a cell
MG = MC * 26
IX0, IX1 = 334, 544               # instruments: left and right edge
SORT_Y0, SORT_Y1 = 126, 248       # box of the sorting
CLEAR_Y0, CLEAR_Y1 = 262, 334     # box of "Clear history"
LY, LH = 358, 230                 # logbook: first line and height
LOG_ROW = 46.0                    # pitch of its rows
ENTRANCE_MS = 740                 # ping and echo when the page opens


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


def _wrap(text, room, span, lines):
    """Breaks text into at most that many lines of whole words; None if it does not fit."""
    out = []
    for word in text.split():
        if out and span(out[-1] + " " + word) <= room:
            out[-1] += " " + word
        else:
            out.append(word)
    if len(out) > lines or any(span(t) > room for t in out):
        return None
    return out


def _fit_lines(text, room, sizes, font, lines):
    """Largest size at which text fits into that many lines: (size, lines)."""
    for pt in sizes:
        out = _wrap(text, room, font(pt), lines)
        if out:
            return pt, out
    pt = sizes[-1]
    return pt, [_fit(text, room, font(pt))]


def _crosses(p, q, box):
    """Does the segment p-q touch the box (x0, y0, x1, y1)? Clipped against one edge after the other."""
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


def _place_numbers(points, sizes, radii, area):
    """Centres for the numbers of the points: near their own point, inside area, never on another number or
    on a point, and off the route where that is possible. The most crowded points choose first."""
    n = len(points)
    dots = [(x - r - 1, y - r - 1, x + r + 1, y + r + 1) for (x, y), r in zip(points, radii)]
    segs = list(zip(points, points[1:]))

    def crowd(i):
        return sum(1 for q in points if math.hypot(q[0] - points[i][0], q[1] - points[i][1]) < 34)
    order = sorted(range(n), key=lambda i: (-crowd(i), i))
    placed, boxes = {}, []
    ways = [(math.cos(k * math.pi / 8), math.sin(k * math.pi / 8)) for k in range(16)]
    for i in order:
        (px, py), (w, h) = points[i], sizes[i]
        best = None
        for d in range(0, 130, 5):
            if best is not None and best[0] <= d * 0.5:
                break                                   # farther out can only cost more
            for dx, dy in ways:
                # d is the gap between the point and the near side of the number
                x = px + dx * (radii[i] + w / 2.0 + 2 + d)
                y = py + dy * (radii[i] + h / 2.0 + 2 + d)
                box = (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)
                if box[0] < area[0] + 2 or box[1] < area[1] + 2 or box[2] > area[2] - 2 or box[3] > area[3] - 2:
                    continue
                if any(_overlap(box, b) for b in dots) or any(_overlap(box, b) for b in boxes):
                    continue
                cost = d * 0.5 + 5.0 * sum(1 for p, q in segs if _crosses(p, q, box))
                cost += 9.0 * sum(1 for b in boxes if _crosses((px, py), (x, y), b))
                cost += 9.0 * sum(1 for k, b in enumerate(dots) if k != i and _crosses((px, py), (x, y), b))
                # a placed number must not hide the link of an earlier one
                cost += 9.0 * sum(1 for k, (qx, qy) in placed.items() if _crosses(points[k], (qx, qy), box))
                if best is None or cost < best[0]:
                    best = (cost, x, y, box)
        if best is None:                                # never happens with 10 numbers; stay on the map anyway
            best = (0, min(max(px, area[0] + w), area[2] - w), min(max(py, area[1] + h), area[3] - h),
                    (px, py, px, py))
        placed[i] = (best[1], best[2])
        boxes.append(best[3])
    return [placed[i] for i in range(n)]


def setup(sma):
    tr = sma.tr
    OW, OH, CELL, TW, TH = sma.OW, sma.OH, sma.CELL, sma.TW, sma.TH
    GX, GY = 306, 62
    G = CELL * 26
    MAP_RECT = (GX, GY, GX + G, GY + G)
    LEFT_EDGE = 280                 # right edge of the left column (at most 290; 6 px gap to "26")

    def mono(pt):
        return lambda s: _width_mono(s, pt)

    def display(pt):
        return lambda s: _width_display(s, pt)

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
            self.route_key = None     # what the history page showed last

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

        def show_result(self, res, sure, ms, thumb, frames, seconds=sma.OVERLAY_SECONDS, history=None, note=None):
            single_screen = not (self.visible and self.view == "scanning")
            self._stop()
            self.view = "result"
            c = self.cv
            inl, name = res[0]
            second = res[1] if len(res) > 1 else (0, "-")
            accent = CYAN if sure else AMBER_COLOR
            grid, region = sma.INFO.get(name, ("?", "?"))
            h = OH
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
            if note:                        # a chip in the header, between the name and the time
                text = _fit(note, 300, mono(9))
                nw = _width_mono(text, 9) / 2.0 + 10
                c.create_rectangle(306 - nw, 8, 306 + nw, 28, outline="", fill=AMBER_COLOR)
                c.create_text(306, 18, text=text, fill=BG, font=(FONT_MONO, 9, "bold"))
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
            end = max(rings_end, w1, 300 * f, (720 * f if not sure else 0)) + 20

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
                return t < end

            self._show(seconds)
            self.chain.start(16, frame)
            self._play("sure" if sure else "unsure")

        # --- Pages: picture of the voyage above, logbook below ----------------
        def _page_frame(self, title, accent, h):
            corners = self._draw_frame(_fit(title, 200, mono(9)), accent, h)
            self.map_box = None
            return corners

        def _page_open(self, seconds, frame, opened):
            self._show(seconds)
            if frame:
                self.chain.start(16, frame)
            if opened:
                self._play("open")

        def _key_bar(self, pairs, y):
            """Keys with their labels on one line, spread over the full width."""
            c = self.cv
            room = OW - 32.0

            def needs(pt):
                return [_width_mono(k, pt) + 16 + _width_mono(t, pt) for k, t in pairs]
            pt = 9 if sum(needs(9)) + 28 <= room else 8
            gap = max(8.0, (room - sum(needs(pt))) / max(1, len(pairs) - 1))
            cut = max(0.0, sum(needs(pt)) + 8.0 * (len(pairs) - 1) - room) / max(1, len(pairs))
            x = 16.0
            for key, label in pairs:
                kw = _width_mono(key, pt) + 10
                lw = max(20.0, _width_mono(label, pt) - cut)
                c.create_rectangle(x, y - 9, x + kw, y + 9, outline=LINE, fill=SURFACE)
                c.create_text(x + kw / 2.0, y, text=key, fill=CYAN, font=(FONT_MONO, pt, "bold"))
                c.create_text(x + kw + 6, y, anchor="w", text=_fit(label, lw + 0.5, mono(pt)), fill=WHITE,
                              font=(FONT_MONO, pt))
                x += kw + 6 + lw + gap

        def _cursor(self, x, y, color):
            self.cv.create_polygon(x, y - 5, x + 8, y, x, y + 5, fill=color, outline="")

        def show_menu(self, menu, seconds=None):
            opened = not self.visible
            self._stop()
            self.view = "menu"
            c = self.cv
            rows_h = len(menu["items"]) * MENU_ROW
            h = MENU_REST + rows_h
            self._page_frame(menu["title"], CYAN, h)
            c.create_text(130, 18, anchor="w", text=menu["version"], fill=MUTED, font=(FONT_MONO, 8))
            x = 130 + _width_mono(menu["version"], 8) + 14
            for label, value in menu["status"][3:4]:
                room = OW - 32 - min(200, _width_mono(menu["title"], 9)) - x
                value = _fit(value, room, mono(8))
                label = _fit(label, max(26, room - _width_mono(value, 8) - 8), mono(8))
                c.create_text(x, 18, anchor="w", text=label, fill=MUTED, font=(FONT_MONO, 8))
                c.create_text(x + _width_mono(label, 8) + 8, 18, anchor="w", text=value, fill=CYAN,
                              font=(FONT_MONO, 8, "bold"))

            # The rows
            for i, it in enumerate(menu["items"]):
                y0 = MENU_TOP + i * MENU_ROW
                y = y0 + 19
                on = it["selected"]
                c.create_rectangle(16, y0, OW - 16, y0 + MENU_ROW_H, outline=CYAN if on else LINE,
                                   fill=CYAN if on else SURFACE, width=2 if on else 1)
                if on:
                    self._cursor(25, y, BG)
                room = 400 - 42
                if it["key"]:
                    cap = _width_mono(it["key"], 9) + 12
                    c.create_rectangle(404 - cap, y - 10, 404, y + 10, outline=BG if on else LINE,
                                       fill=CYAN if on else BG)
                    c.create_text(404 - cap / 2.0, y, text=it["key"], fill=BG if on else MUTED,
                                  font=(FONT_MONO, 9, "bold"))
                    room -= cap + 8
                elif it["id"] == "history":         # one mark per place, like the gauge on the history page
                    room = 252
                    for k in range(menu["history"]["max"]):
                        x = 304 + k * 100.0 / menu["history"]["max"]
                        full = k < menu["history"]["count"]
                        col = (BG if full else _mix(CYAN, BG, 0.3)) if on else (CYAN if full else LINE)
                        c.create_line(x, y - 5, x, y + 5, fill=col, width=3)
                pt = next((p for p in (12, 11, 10, 9) if _width_mono(it["label"], p) <= room), 9)
                c.create_text(42, y, anchor="w", text=_fit(it["label"], room, mono(pt)), fill=BG if on else WHITE,
                              font=(FONT_MONO, pt, "bold"))
                if it["value"]:
                    vt = next((p for p in (11, 10, 9) if _width_mono(it["value"], p) <= 112), 8)
                    c.create_text(OW - 28, y, anchor="e", text=_fit(it["value"], 112, mono(vt)),
                                  fill=BG if on else CYAN, font=(FONT_MONO, vt, "bold"))

            # The keys that have no row of their own
            self._key_bar(menu["keys"], 63 + rows_h)
            c.create_line(12, h - BAR_H, OW - 12, h - BAR_H, fill=LINE)
            self._key_bar(menu["nav"], h - 20)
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

        def _instruments(self, hist):
            """Right of the map: fill level, length, and the two actions."""
            c = self.cv
            x0, x1 = IX0, IX1
            text = tr("hist_count", n=hist["count"], max=hist["max"])
            pt = next((p for p in (11, 10, 9) if _width_mono(text, p) <= x1 - x0), 8)
            c.create_text(x0, 57, anchor="w", text=_fit(text, x1 - x0, mono(pt)), fill=WHITE,
                          font=(FONT_MONO, pt, "bold"))
            step = (x1 - x0 + 2.0) / hist["max"]
            for k in range(hist["max"]):
                full = k < hist["count"]
                c.create_rectangle(x0 + k * step, 72, x0 + (k + 1) * step - 2, 82, outline=CYAN if full else LINE,
                                   fill=CYAN if full else SURFACE)
            if hist["length"] is not None:
                text = tr("hist_length", d=int(round(hist["length"])))
                pt = next((p for p in range(13, 9, -1) if _width_display(text, p) <= (x1 - x0) * 0.96), 10)
                c.create_text(x0, 105, anchor="w", text=_fit(text, x1 - x0, display(pt)), fill=CYAN,
                              font=(FONT_DISPLAY, pt, "bold"))
            else:
                c.create_line(x0, 105, x0 + 24, 105, fill=LINE, width=2)

            for act in hist["actions"]:
                if act["id"] == "sort":
                    self._sort_box(act, hist)
                else:
                    self._clear_box(act)

        def _sort_box(self, act, hist):
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, SORT_Y0, SORT_Y1
            on = act["selected"]
            c.create_rectangle(x0, y0, x1, y1, outline=CYAN if on else LINE, fill=SURFACE, width=2 if on else 1)
            c.create_rectangle(x0, y0, x1, y0 + 26, outline=CYAN if on else LINE, fill=CYAN if on else BG)
            if on:
                self._cursor(x0 + 10, y0 + 13, BG)
            c.create_text(x0 + 25, y0 + 13, anchor="w", text=_fit(act["label"], x1 - x0 - 35, mono(11)),
                          fill=BG if on else WHITE, font=(FONT_MONO, 11, "bold"))
            value = act["value"] or hist["sort_label"]
            room = (x1 - x0 - 24) * 0.98
            pt = next((p for p in (14, 13, 12) if _width_display(value, p) <= room), 11)
            c.create_text(x0 + 12, y0 + 47, anchor="w", text=_fit(value, room, display(pt)), fill=CYAN,
                          font=(FONT_DISPLAY, pt, "bold"))
            for k, sort in enumerate(("old", "new", "route")):
                tx = x0 + 9 + k * 66
                active = sort == hist["sort"]
                c.create_rectangle(tx, y1 - 41, tx + 60, y1 - 9, outline=CYAN if active else LINE,
                                   fill=CYAN if active else BG)
                self._sort_symbol(sort, tx + 30, y1 - 25, BG if active else MUTED)

        def _clear_box(self, act):
            """At rest a quiet line; the first question is amber, the second red with hazard stripes."""
            c = self.cv
            x0, x1, y0, y1 = IX0, IX1, CLEAR_Y0, CLEAR_Y1
            ask = act["confirm"]
            on = act["selected"]
            if not ask:
                c.create_rectangle(x0, y0, x1, y1, outline=CYAN if on else LINE, fill=CYAN if on else SURFACE,
                                   width=2 if on else 1)
                if on:
                    self._cursor(x0 + 10, (y0 + y1) / 2.0, BG)
                pt, lines = _fit_lines(act["label"], x1 - x0 - 35, (11, 10, 9, 8), mono, 2)
                for k, line in enumerate(lines):
                    y = (y0 + y1) / 2.0 + (k - (len(lines) - 1) / 2.0) * 18
                    c.create_text(x0 + 25, y, anchor="w", text=line, fill=BG if on else WHITE,
                                  font=(FONT_MONO, pt, "bold"))
                return
            col = AMBER_COLOR if ask == 1 else RED
            c.create_rectangle(x0, y0, x1, y1, outline=col if ask == 1 else WHITE, fill=col, width=2)
            if ask == 2:                            # hazard band above the text, which keeps the full width
                for x in range(int(x0) + 4, int(x1) - 16, 17):
                    c.create_polygon(x + 6, y0 + 3, x + 14, y0 + 3, x + 8, y0 + 11, x, y0 + 11, fill=BG, outline="")
            pt, lines = _fit_lines(act["label"], x1 - x0 - 16, (11, 10, 9), mono, 2)
            cut = act["label"].find("? ") + 1           # break after the question mark if both halves fit
            if cut:
                halves = [act["label"][:cut], act["label"][cut + 1:]]
                fits = [p for p in (11, 10, 9) if max(_width_mono(t, p) for t in halves) <= x1 - x0 - 16]
                if fits and fits[0] >= pt:
                    pt, lines = fits[0], halves
            for k, line in enumerate(lines):
                y = y0 + (30 if ask == 1 else 35) + (k - (len(lines) - 1) / 2.0) * 16
                c.create_text((x0 + x1) / 2.0, y, text=line, fill=BG, font=(FONT_MONO, pt, "bold"))
            # three presses, the ones already made are filled
            for k in range(3):
                x = (x0 + x1) / 2.0 - 57 + k * 40
                c.create_rectangle(x, y1 - 11, x + 34, y1 - 5, outline=BG, fill=BG if k < ask else col)

        def _chart(self, entries):
            """World map with the route; returns the points in list order."""
            c = self.cv
            x1, y1 = MX + MG, MY + MG
            c.create_rectangle(MX, MY, x1, y1, outline=LINE, fill=SURFACE)
            self.map_box = (MX, MY, x1, y1)
            for k in range(1, 26):
                c.create_line(MX + k * MC, MY + 1, MX + k * MC, y1 - 1, fill=GRID_LINE)
                c.create_line(MX + 1, MY + k * MC, x1 - 1, MY + k * MC, fill=GRID_LINE)
            for k in (0, 5, 10, 15, 20, 25):
                c.create_text(MX + k * MC + MC / 2.0, y1 + 11, text=chr(65 + k), fill=MUTED, font=(FONT_MONO, 8))
                c.create_text(MX - 6, MY + k * MC + MC / 2.0, anchor="e", text=str(k + 1), fill=MUTED,
                              font=(FONT_MONO, 8))
            spots = []
            for i, e in enumerate(entries):
                z = _cell(e["grid"])
                if z:
                    spots.append((MX + z[0] * MC + MC / 2.0, MY + z[1] * MC + MC / 2.0, i))
            pts = [(x, y) for x, y, _ in spots]
            # sonar rings spread from the start of the voyage (or from the middle of an empty map)
            ox, oy = pts[0] if pts else (MX + MG / 2.0, MY + MG / 2.0)
            for k, r in enumerate((30, 62, 98, 138, 182)):
                for arc in _arcs(ox, oy, r, self.map_box):
                    c.create_line(*arc, fill=_mix(SURFACE, CYAN, 0.30 - 0.045 * k))
            if not pts:
                return pts

            last = len(pts) - 1

            def tone(i, low):
                return _mix(CYAN, _mix(SURFACE, CYAN, low), i / float(max(1, last)))
            # bright at the start, dim towards the end; thin, so that every leg stays readable
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                c.create_line(p[0], p[1], q[0], q[1], fill=tone(i, 0.42), width=3 if i * 4 < last else 2)
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < 30:
                    continue
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                ax, ay = p[0] + ux * (d * 0.5 + 4), p[1] + uy * (d * 0.5 + 4)
                c.create_polygon(ax, ay, ax - 10 * ux - 5 * uy, ay - 10 * uy + 5 * ux, ax - 10 * ux + 5 * uy,
                                 ay - 10 * uy - 5 * ux, fill=tone(i, 0.6), outline="")

            ends = [i == 0 or i == last for i in range(len(pts))]
            labels = [str(i + 1) for _, _, i in spots]
            fonts = [12 if e else 10 for e in ends]
            sizes = [(_width_mono(t, f) + 3, 19 if f == 12 else 16) for t, f in zip(labels, fonts)]
            radii = [8 if e else 4.5 for e in ends]
            where = _place_numbers(pts, sizes, radii, self.map_box)
            for (px, py), (x, y), r, (w, hh) in zip(pts, where, radii, sizes):
                if math.hypot(x - px, y - py) > r + max(w, hh) / 2.0 + 6:
                    c.create_line(px, py, x, y, fill=MUTED)
            for (x, y), (w, hh) in zip(where, sizes):
                c.create_rectangle(x - w / 2.0, y - hh / 2.0, x + w / 2.0, y + hh / 2.0, outline="", fill=SURFACE)
            for i, (x, y) in enumerate(pts):
                if i == last and last:                  # the end is a square, the start a ringed disc
                    c.create_polygon(x - 6, y - 6, x + 6, y - 6, x + 6, y + 6, x - 6, y + 6, fill=SURFACE,
                                     outline=WHITE, width=2)
                elif i == 0:
                    c.create_oval(x - 8, y - 8, x + 8, y + 8, outline=WHITE, width=2, fill=SURFACE)
                r = 4.5 if i == 0 else 3 if i == last else 4.5
                c.create_oval(x - r, y - r, x + r, y + r, outline="", fill=CYAN if i == 0 else tone(i, 0.7))
            for (x, y), t, f, e in zip(where, labels, fonts, ends):
                c.create_text(x, y, text=t, fill=WHITE, font=(FONT_MONO, f, "bold"))
            return pts

        def _logbook(self, entries, empty):
            """Two even columns of up to five islands: name, then square, region and time."""
            c = self.cv
            n = len(entries)
            rows = (n + 1) // 2
            pitch = LOG_ROW
            free = LY + rows * pitch
            if LY + LH - free >= 50:                # open water below a short list: sonar rings instead of blank lines
                box = (14, free + 8 if n else LY, OW - 14, LY + LH)
                for k, r in enumerate((36, 78, 124, 174, 230)):
                    for arc in _arcs(OW / 2.0, LY + LH, r, box):
                        c.create_line(*arc, fill=_mix(BG, CYAN, 0.24 - 0.04 * k))
            if not n:
                head, sub = empty
                pt = next((p for p in (20, 19, 18, 17, 16, 15, 14) if _width_display(head, p) <= OW - 60), 13)
                c.create_text(OW / 2.0, LY + 66, text=_fit(head, OW - 60, display(pt)), fill=CYAN,
                              font=(FONT_DISPLAY, pt, "bold"))
                c.create_text(OW / 2.0, LY + 102, text=_fit(sub, OW - 40, mono(10)), fill=WHITE, font=(FONT_MONO, 10))
                return
            for i, e in enumerate(entries):
                x = 14 + 270 * (i // rows)
                top = LY + (i % rows) * pitch
                y = top + pitch / 2.0
                if i % rows == 0:
                    c.create_line(x, top, x + 262, top, fill=LINE)
                c.create_line(x, top + pitch, x + 262, top + pitch, fill=LINE if i % rows == rows - 1 else GRID_LINE)
                num = BG if i == 0 else WHITE if i == n - 1 else\
                    _mix(CYAN, _mix(SURFACE, CYAN, 0.86), i / float(max(1, n - 1)))
                if i == 0:
                    c.create_oval(x, y - 11, x + 22, y + 11, outline="", fill=CYAN)
                elif i == n - 1:
                    c.create_polygon(x + 1, y - 8, x + 21, y - 8, x + 21, y + 8, x + 1, y + 8, fill=SURFACE,
                                     outline=WHITE)
                c.create_text(x + 11, y, text=str(i + 1), fill=num, font=(FONT_MONO, 10, "bold"))
                sure = e.get("sure", True)
                grid = e["grid"] + ("" if sure else "?")
                gw = _width_mono(grid, 11)
                pt = next((p for p in (12, 11) if _width_mono(e["name"], p) <= 233), 10)
                c.create_text(x + 27, y - 10, anchor="w", text=_fit(e["name"], 233, mono(pt)), fill=WHITE,
                              font=(FONT_MONO, pt))
                c.create_text(x + 27, y + 10, anchor="w", text=grid, fill=CYAN if sure else AMBER_COLOR,
                              font=(FONT_MONO, 11, "bold"))
                c.create_text(x + 27 + gw + 10, y + 10, anchor="w", text=_fit(e["region"], 180 - gw, mono(9)), fill=MUTED,
                              font=(FONT_MONO, 9))
                c.create_text(x + 260, y + 10, anchor="e", text=e["time"], fill=MUTED, font=(FONT_MONO, 9))

        def show_history(self, entries, seconds=None, menu=None):
            entries = list(entries)[:sma.HISTORY_MAX]
            hist = (menu or {}).get("history") or {
                "count": len(entries), "max": sma.HISTORY_MAX, "sort": None, "sort_label": "", "length": None,
                "actions": [], "empty": ("", "")}
            key = (hist["sort"], tuple(e["grid"] for e in entries))
            opened = not self.visible
            # moving between the two actions redraws the page without the entrance
            entering = opened or self.view != "history" or key != self.route_key
            self._stop()
            self.view = "history"
            self.route_key = key
            c = self.cv
            ask = max([a["confirm"] for a in hist["actions"]] or [0])
            accent = (CYAN, AMBER_COLOR, RED)[ask]
            # a question colours the frame and its own box; the voyage keeps its colour
            self._page_frame(tr("hist_title"), accent, HIST_PAGE_H)
            pts = self._chart(entries)
            self._instruments(hist)
            self._logbook(entries, hist["empty"])
            if menu:
                c.create_line(12, HIST_PAGE_H - BAR_H, OW - 12, HIST_PAGE_H - BAR_H, fill=LINE)
                self._key_bar(menu["nav"], HIST_PAGE_H - 20)

            # Entrance: one ping from the start, then an echo runs along the route; the picture is complete without it
            frame = None
            if entering and pts:
                ping = c.create_oval(0, 0, 1, 1, outline=CYAN, width=2, state="hidden")
                echo_dot = c.create_oval(0, 0, 1, 1, outline=WHITE, width=2, state="hidden")
                legs = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
                total = sum(legs)
                sx, sy = pts[0]
                reach = max(8.0, min(34.0, sx - MX, sy - MY, MX + MG - sx, MY + MG - sy))

                def frame(t):
                    if t >= ENTRANCE_MS:
                        c.itemconfig(ping, state="hidden")
                        c.itemconfig(echo_dot, state="hidden")
                        return False
                    p = t / 260.0
                    if p < 1:
                        r = 4 + (reach - 4) * _ease_out(p)
                        c.coords(ping, sx - r, sy - r, sx + r, sy + r)
                        c.itemconfig(ping, state="normal")
                    else:
                        c.itemconfig(ping, state="hidden")
                    if total > 0:
                        way = total * min(1.0, t / 720.0)
                        for (p0, p1), leg in zip(zip(pts, pts[1:]), legs):
                            if way <= leg:
                                break
                            way -= leg
                        f = min(1.0, way / leg) if leg else 1.0
                        x, y = p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f
                        c.coords(echo_dot, x - 6, y - 6, x + 6, y + 6)
                        c.itemconfig(echo_dot, state="normal")
                    return True
            self._page_open(seconds, frame, opened)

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
