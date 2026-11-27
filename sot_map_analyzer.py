# -*- coding: utf-8 -*-
"""
SoT Map Analyzer  (Version 3)
=============================
Runs invisibly in the background. Press F9 while holding up a treasure map:
the tool takes a screenshot of the game monitor, compares the map by image
features (SIFT) with all 76 island maps and shows name, coordinate and position
on the world map as an overlay on the monitor to the left.

  F9         Analyze the map
  Shift+F9   Quit the analyzer

As an EXE: on first start the tool installs itself to %LOCALAPPDATA%/SoT-Map-Analyzer,
creates shortcuts in the Start menu and on the desktop and starts from there.

Only a screenshot is analyzed. The game itself is never touched.
"""
import os
import sys
import json
import base64
import hashlib
import time
import queue
import threading
import shutil
import subprocess
import traceback
import urllib.request
from urllib.parse import quote

import cv2
import numpy as np

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
HOTKEY_SCAN = "f9"
HOTKEY_QUIT = "shift+f9"
HOTKEY_TOGGLE = "f10"     # show/hide the overlay with the recent scans
HOTKEY_SCREEN = "shift+f10"   # move the overlay to the next screen (remembered)
HISTORY_SIZE = 5          # number of recent scans kept for this session
SHOW_INTRO = True         # intro on startup
MONITOR = 0              # game monitor: 0 = automatic (window "Sea of Thieves", else primary monitor), 1/2/3 = fixed
OVERLAY_ON = "left"      # result position: "left"/"right" of the game monitor, or "game" = on it
OVERLAY_SECONDS = 20     # how long the result stays on screen
MIN_INLIERS = 25         # number of matching image features a sure match needs
MIN_RATIO = 4.0          # ... and how many times more than the second-best island
RETRIES = 2              # extra captures if the first one is not conclusive
SAVE_DEBUG = False       # True: save every screenshot to debug/ (uncertain ones are always saved)
LANGUAGE = "auto"        # interface language: "auto" = Windows language, otherwise e.g. "de", "en", "fr"
UPDATE_CHECK = True      # True: on startup (EXE only) check for a new version and install it
UPDATE_REPO = "Flugzahn/SoT-Map-Analyzer"   # repo with the releases, e.g. "Flugzahn/SoT-Map-Analyzer" (empty = off)
UPDATE_HOST = "https://github.com"   # or another server with a compatible release API (/api/v1, https://...)

APP_NAME = "SoT-Map-Analyzer"
APP_VERSION = "3.1.0"   # increase with every release, the tag is then v3.0.1 etc.
FROZEN = bool(getattr(sys, "frozen", False))
BASE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else (sys.argv[0] or __file__)))
RES_DIR = getattr(sys, "_MEIPASS", BASE)               # bundled files (inside the EXE)
INSTALL_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_NAME)
DATA_DIR = INSTALL_DIR if FROZEN else BASE
REF_DIR = os.environ.get("SOT_REFS") or os.path.join(DATA_DIR, "refs")
CACHE = os.path.join(DATA_DIR, "features_v2.npz")
BUNDLED = os.path.join(RES_DIR, "features_v2.npz")
DEBUG_DIR = os.path.join(DATA_DIR, "debug")
LOG_FILE = os.path.join(DATA_DIR, "log.txt")
LANG_FILE = os.path.join(RES_DIR, "lang.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

# ----------------------------------------------------------------------------
# Languages: English lives here as the fallback, all others in lang.json.
# Maximum lengths depend on the layout and are checked by tools/check_lang.py.
# ----------------------------------------------------------------------------
EN = {
    "sure": "SURE MATCH",
    "unsure": "NO SURE MATCH - PRESS F9 AGAIN",
    "region": "REGION",
    "features": "MATCHING FEATURES  {n}",
    "ref_map": "REFERENCE MAP",
    "second": "SECOND BEST ISLAND",
    "n_features": "{n} features",
    "frames": "CAPTURES",
    "footer": "F9 new scan   F10 show/hide   Shift+F9 quit",
    "world_map": "WORLD MAP",
    "subtitle": "SEA OF THIEVES  //  MAP SCANNER",
    "loading": "LOADING ISLAND DATA",
    "hotkeys_splash": "F9 = SCAN MAP     SHIFT+F9 = QUIT",
    "islands_ready": "{n} ISLANDS READY",
    "no_island_data": "NO ISLAND DATA FOUND",
    "ready": "READY",
    "hotkeys_msg": "F9 = scan map   Shift+F9 = quit",
    "update_installing": "UPDATE {v} IS BEING INSTALLED",
    "update_restart": "The analyzer will restart in a moment.",
    "error": "ERROR",
    "error_log": "ERROR - SEE LOG.TXT",
    "no_maps": "NO ISLAND MAPS",
    "no_maps_sub": "Island data missing - download failed.",
    "no_map_found": "NO MAP DETECTED",
    "no_map_sub": "Hold up the map and press F9 again.\nScanned: monitor {w}x{h} at {x}/{y}",
    "msg_running_install": "The Map Analyzer is already running in the background (F9 = scan map).\n\nTo update, quit it with Shift+F9 first and start the new EXE again.",
    "msg_running": "The Map Analyzer is already running in the background.\n\nF9 = scan map\nShift+F9 = quit",
    "msg_install_failed": "Installation failed:\n{e}",
    "load_failed": "Loading failed",
    "msg_crashed": "The Map Analyzer has crashed.\nDetails are in:\n{log}",
    "screen_title": "OVERLAY SCREEN",
    "screen_auto": "Automatic: next to the game",
    "screen_n": "Screen {n} of {total}",
    "screen_game": "On the game screen",
    "screen_hint": "Shift+F10 = next screen",
    "no_scan_yet": "NO SCAN YET",
    "no_scan_sub": "Hold up a map and press F9.",
    "history": "RECENT SCANS",
    "history_sub": "LAST {n} ISLANDS",
    "history_footer": "F10 close   Shift+F10 screen   F9 new scan",
}
STRINGS = dict(EN)


def detect_language():
    """Windows display language as a code, e.g. "de". Falls back to "en"."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        buf = ctypes.create_unicode_buffer(85)
        if k.LCIDToLocaleName(k.GetUserDefaultUILanguage(), buf, 85, 0):
            return buf.value.split("-")[0].lower()
    except Exception:
        pass
    try:
        import locale
        loc = locale.getlocale()[0] or ""
        return loc.split("_")[0].lower() or "en"
    except Exception:
        return "en"


def load_language(lang=None):
    """Sets STRINGS to the requested language, missing entries stay English."""
    STRINGS.clear()
    STRINGS.update(EN)
    code = (lang or (detect_language() if LANGUAGE == "auto" else LANGUAGE)).lower()
    if code == "en":
        return code
    try:
        with open(LANG_FILE, encoding="utf-8") as f:
            table = json.load(f).get(code) or {}
        STRINGS.update({k: v for k, v in table.items() if k in EN and isinstance(v, str)})
    except Exception as e:
        log("Language file not loaded (%s): %s" % (code, e))
    return code


def tr(key, **kw):
    s = STRINGS.get(key) or EN[key]
    try:
        return s.format(**kw) if kw else s
    except Exception:
        return EN[key].format(**kw) if kw else EN[key]


def log(msg):
    """Writes to the log file (the EXE has no console window)."""
    line = time.strftime("%H:%M:%S ") + str(msg)
    try:
        print(line)
    except Exception:
        pass
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_settings(path=None):
    """Reads settings.json. A missing or broken file gives the defaults."""
    try:
        with open(path or SETTINGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(settings, path=None):
    """Writes settings.json atomically. Errors only go to the log."""
    path = path or SETTINGS_FILE
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(settings, f)
        os.replace(tmp, path)
    except Exception as e:
        log("Settings not saved: %s" % e)
WIKI_IMG = "https://seaofthieves.wiki.gg/images/"
WIKI_ALT = "https://seaofthieves.wiki.gg/wiki/Special:FilePath/"
RW, RH = 728, 530        # working size of the reference maps
QH = 756                 # screenshot is scaled to this height (1080p * 0.7)
TW, TH = 130, 95         # preview image in the overlay

SOP, AI, WILDS, DR = "Shores of Plenty", "Ancient Isles", "The Wilds", "Devil's Roar"

# (name, coordinate, region, different file name on the wiki or None)
ISLANDS = [
    ("Cannon Cove", "G-10", SOP, None), ("Crescent Isle", "B-9", SOP, None),
    ("Lone Cove", "H-6", SOP, None), ("Mermaid's Hideaway", "B-13", SOP, None),
    ("Sailor's Bounty", "C-4", SOP, "Sailors'_Bounty"), ("Smugglers' Bay", "F-3", SOP, None),
    ("Wanderers Refuge", "F-12", SOP, None), ("Crook's Hollow", "M-16", AI, None),
    ("Devil's Ridge", "P-19", AI, None), ("Discovery Ridge", "E-17", AI, None),
    ("Plunder Valley", "G-16", AI, None), ("Shark Bait Cove", "H-19", AI, None),
    ("Snake Island", "K-16", AI, None), ("Thieves' Haven", "L-20", AI, None),
    ("Kraken's Fall", "R-12", WILDS, None), ("Marauder's Arch", "Q-3", WILDS, None),
    ("Old Faithful Isle", "M-4", WILDS, None), ("Shipwreck Bay", "M-10", WILDS, None),
    ("The Crooked Masts", "O-11", WILDS, None), ("The Sunken Grove", "P-7", WILDS, None),
    ("Ashen Reaches", "V-23", DR, None), ("Fetcher's Rest", "V-12", DR, None),
    ("Flintlock Peninsula", "W-14", DR, None), ("Ruby's Fall", "Y-16", DR, None),
    ("The Devil's Thirst", "W-21", DR, None),
    ("Boulder Cay", "G-5", SOP, None), ("Lagoon of Whispers", "D-12", SOP, None),
    ("Lonely Isle", "G-8", SOP, None), ("Picaroon Palms", "I-4", SOP, None),
    ("Rapier Cay", "D-8", SOP, None), ("Rum Runner Isle", "H-9", SOP, None),
    ("Salty Sands", "G-3", SOP, None), ("Sandy Shallows", "D-5", SOP, None),
    ("Sea Dog's Rest", "C-11", SOP, None), ("Twin Groves", "H-11", SOP, None),
    ("Barnacle Cay", "O-15", AI, None), ("Booty Isle", "K-20", AI, None),
    ("Castaway Isle", "K-14", AI, None), ("Chicken Isle", "I-16", AI, None),
    ("Cutlass Cay", "M-18", AI, None), ("Fools Lagoon", "I-14", AI, None),
    ("Lookout Point", "I-20", AI, None), ("Mutineer Rock", "N-19", AI, None),
    ("Old Salts Atoll", "F-18", AI, None), ("Paradise Spring", "L-17", AI, None),
    ("Black Sand Atoll", "O-3", WILDS, None), ("Black Water Enclave", "R-5", WILDS, None),
    ("Blind Man's Lagoon", "N-6", WILDS, None), ("Isle of Last Words", "O-9", WILDS, None),
    ("Liar's Backbone", "S-11", WILDS, None), ("Plunderer's Plight", "Q-6", WILDS, None),
    ("Scurvy Isley", "K-4", WILDS, None), ("Shark Tooth Key", "P-13", WILDS, None),
    ("Shiver Retreat", "Q-11", WILDS, None), ("Tri-Rock Isle", "R-10", WILDS, None),
    ("Brimstone Rock", "X-18", DR, None), ("Cinder Islet", "U-14", DR, None),
    ("Cursewater Shores", "Y-13", DR, None), ("Flame's End", "V-19", DR, None),
    ("The Forsaken Brink", "U-16", DR, None), ("Glowstone Cay", "Z-18", DR, None),
    ("Magma's Tide", "Y-20", DR, None), ("Roaring Sands", "U-21", DR, None),
    ("Scorched Pass", "X-11", DR, None),
    ("Keel Haul Fort", "C-6", SOP, None), ("Hidden Spring Keep", "I-8", SOP, None),
    ("Sailor's Knot Stronghold", "E-14", SOP, None), ("Lost Gold Fort", "H-17", AI, None),
    ("Fort of the Damned", "L-14", AI, None), ("The Crow's Nest Fortress", "O-17", AI, None),
    ("Skull Keep", "P-9", WILDS, None), ("Kraken Watchtower", "L-6", WILDS, None),
    ("Shark Fin Camp", "P-5", WILDS, None), ("Molten Sands Fortress", "Z-11", DR, None),
    ("Uncharted Island (K-9)", "K-9", SOP, None),
    ("Uncharted Island (N-13)", "N-13", WILDS, None),
]
INFO = {n: (g, r) for n, g, r, _ in ISLANDS}


# ----------------------------------------------------------------------------
# Recognition
# ----------------------------------------------------------------------------
class Engine:
    """Compares a screenshot with all island maps using SIFT features."""

    def __init__(self, log=log):
        self.sift_q = cv2.SIFT_create(nfeatures=1500, contrastThreshold=0.03)
        files = [(n, os.path.join(REF_DIR, wiki_file(n, o))) for n, _, _, o in ISLANDS]
        files = [(n, p) for n, p in files if os.path.exists(p)]
        stamp = "|".join("%s:%d" % (n, os.path.getsize(p)) for n, p in files)
        data = None
        if not files and os.path.exists(BUNDLED):
            # no island maps on disk -> use the precomputed features bundled with the EXE
            data = np.load(BUNDLED, allow_pickle=False)
        elif os.path.exists(CACHE):
            try:
                z = np.load(CACHE, allow_pickle=False)
                if str(z["stamp"]) == stamp:
                    data = z
            except Exception:
                data = None
        if data is None and files:
            log("Computing features for %d island maps (once, a few seconds) ..." % len(files))
            sift_r = cv2.SIFT_create(nfeatures=900, contrastThreshold=0.03)
            names, P, D, I, T = [], [], [], [], []
            for name, p in files:
                img = cv2.imdecode(np.fromfile(p, np.uint8), 1)
                if img is None:
                    continue
                img = cv2.resize(img, (RW, RH), interpolation=cv2.INTER_AREA)
                kp, des = sift_r.detectAndCompute(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), None)
                if des is None or len(kp) < 10:
                    continue
                P.append(np.float32([k.pt for k in kp]))
                D.append(np.clip(np.rint(des), 0, 255).astype(np.uint8))
                I.append(np.full(len(kp), len(names), np.int32))
                T.append(cv2.resize(img, (TW, TH), interpolation=cv2.INTER_AREA)[:, :, ::-1])
                names.append(name)
            if names:
                np.savez(CACHE, stamp=stamp, names=np.array(names), pts=np.vstack(P), des=np.vstack(D),
                         idx=np.concatenate(I), thumbs=np.stack(T))
                data = np.load(CACHE, allow_pickle=False)
        if data is None:
            self.names = []
            return
        self.names = [str(n) for n in data["names"]]
        self.pts = data["pts"]
        self.idx = data["idx"]
        self.thumbs = data["thumbs"]
        self.flann = cv2.FlannBasedMatcher(dict(algorithm=1, trees=4), dict(checks=48))
        self.flann.add([data["des"].astype(np.float32)])
        self.flann.train()
        log("%d islands ready." % len(self.names))

    def identify(self, bgr):
        """Returns a list [(matched features, name)], best first."""
        if not self.names:
            return []
        h, w = bgr.shape[:2]
        s = QH / float(h)
        q = cv2.resize(bgr, (max(1, int(w * s)), QH), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        x0, x1 = int(q.shape[1] * 0.08), int(q.shape[1] * 0.92)
        kp, des = self.sift_q.detectAndCompute(cv2.cvtColor(q[:, x0:x1], cv2.COLOR_BGR2GRAY), None)
        if des is None or len(kp) < 8:
            return []
        pts = np.float32([k.pt for k in kp])
        votes = {}
        for pair in self.flann.knnMatch(des, k=2):
            if len(pair) < 2:
                continue
            m, n = pair
            i = int(self.idx[m.trainIdx])
            if m.distance < 0.8 * n.distance or i == int(self.idx[n.trainIdx]):
                votes.setdefault(i, []).append((m.queryIdx, m.trainIdx))
        res = []
        for i, pairs in sorted(votes.items(), key=lambda kv: -len(kv[1]))[:5]:
            inl = 0
            if len(pairs) >= 4:
                a = self.pts[[p[1] for p in pairs]]
                b = pts[[p[0] for p in pairs]]
                M, mask = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=4)
                if M is not None:
                    sc = float(np.hypot(M[0, 0], M[0, 1]))
                    rot = abs(float(np.degrees(np.arctan2(M[1, 0], M[0, 0]))))
                    if 0.3 < sc < 3.0 and rot < 25:   # the map is never strongly rotated or tiny
                        inl = int(mask.sum())
            res.append((inl, self.names[i]))
        res.sort(key=lambda t: -t[0])
        return res


def is_sure(res):
    if not res:
        return False
    second = res[1][0] if len(res) > 1 else 0
    return res[0][0] >= MIN_INLIERS and res[0][0] >= MIN_RATIO * max(1, second)


def merge(a, b):
    d = {}
    for inl, name in a + b:
        d[name] = d.get(name, 0) + inl
    return sorted(((v, k) for k, v in d.items()), key=lambda t: -t[0])


def wiki_file(name, override):
    return (override or name.replace(" ", "_")) + "_Map-Blank.jpg"


def download_refs(log=log):
    os.makedirs(REF_DIR, exist_ok=True)
    missing = [(n, o) for n, _, _, o in ISLANDS
               if not os.path.exists(os.path.join(REF_DIR, wiki_file(n, o)))]
    if not missing:
        return
    log("Downloading %d island maps (first start only) ..." % len(missing))
    for name, o in missing:
        fn = wiki_file(name, o)
        ok = False
        for base in (WIKI_IMG, WIKI_ALT):
            try:
                req = urllib.request.Request(base + quote(fn), headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SoT-Map-Analyzer/1.0"})
                data = urllib.request.urlopen(req, timeout=20).read()
                if len(data) > 2000 and cv2.imdecode(np.frombuffer(data, np.uint8), 1) is not None:
                    with open(os.path.join(REF_DIR, fn), "wb") as f:
                        f.write(data)
                    ok = True
                    break
            except Exception:
                pass
        log(("  ok      " if ok else "  MISSING ") + name)
        time.sleep(0.15)


# ----------------------------------------------------------------------------
# Overlay
# ----------------------------------------------------------------------------
BG, PANEL, LINE = "#061014", "#0b1c22", "#12343d"
CYAN, DIM, AMBER, RED, WHITE = "#2ff3e0", "#3d8f8a", "#ffb347", "#ff5c5c", "#e8fffb"
OW, OH = 560, 372
STRIP_H = 80             # extra height for the recent scans strip below a result
CELL = 9


def _short(text, n):
    """Cuts text to n characters, marking the cut with a dot."""
    return text if len(text) <= n else text[:n - 1].rstrip() + "."


def _ell(k):
    k = max(3, int(k) | 1)
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))


class Overlay:
    def __init__(self, tk, mon):
        self.tk = tk
        self.h = OH
        self.spot = (mon, "r")
        self.view = None          # "result", "history" or "message"
        self.root = tk.Tk()
        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        try:
            r.attributes("-alpha", 0.95)
        except Exception:
            pass
        self.place(mon, "r")
        self.cv = tk.Canvas(r, width=OW, height=OH, bg=BG, highlightthickness=0)
        self.cv.pack()
        self.img = None
        self.hide_job = None
        self.pulse_job = None
        self.visible = False
        r.withdraw()
        r.update_idletasks()
        self._no_focus()

    def place(self, mon, side="r"):
        """side: which side of the monitor (r = top right, l = top left)."""
        self.spot = (mon, side)
        m = 24
        x = mon["left"] + (mon["width"] - OW - m if side == "r" else m)
        self.root.geometry("%dx%d+%d+%d" % (OW, self.h, x, mon["top"] + m))

    def _resize(self, h):
        if h != self.h:
            self.h = h
            self.cv.config(height=h)
            self.place(*self.spot)

    def _no_focus(self):
        # window never takes focus from the game and lets clicks through
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            ex = u.GetWindowLongW(hwnd, -20)
            u.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20 | 0x08000000 | 0x80)
        except Exception:
            pass

    def hide(self):
        for j in (self.hide_job, self.pulse_job):
            if j:
                try:
                    self.root.after_cancel(j)
                except Exception:
                    pass
        self.hide_job = self.pulse_job = None
        self.visible = False
        self.root.withdraw()

    def _frame(self, title, color=CYAN, h=OH):
        c = self.cv
        if self.pulse_job:
            self.root.after_cancel(self.pulse_job)
            self.pulse_job = None
        self._resize(h)
        c.delete("all")
        c.create_rectangle(1, 1, OW - 2, h - 2, outline=LINE, width=1)
        L = 18
        for (x, y, dx, dy) in ((2, 2, 1, 1), (OW - 3, 2, -1, 1), (2, h - 3, 1, -1), (OW - 3, h - 3, -1, -1)):
            c.create_line(x, y, x + dx * L, y, fill=color, width=2)
            c.create_line(x, y, x, y + dy * L, fill=color, width=2)
        c.create_text(16, 18, anchor="w", text="MAP-ANALYZER", fill=color, font=("Consolas", 11, "bold"))
        c.create_text(OW - 16, 18, anchor="e", text=title, fill=DIM, font=("Consolas", 9))
        c.create_line(12, 32, OW - 12, 32, fill=LINE)

    def show_message(self, head, sub, color=AMBER, ms=None, seconds=OVERLAY_SECONDS):
        self.view = "message"
        self._frame("" if ms is None else "%d ms" % ms, color)
        self.cv.create_text(OW // 2, OH // 2 - 14, text=head, fill=color, font=("Consolas", 18, "bold"))
        self.cv.create_text(OW // 2, OH // 2 + 26, text=sub, fill=WHITE, font=("Consolas", 10),
                            width=OW - 60, justify="center")
        self._show(seconds)

    def show_result(self, res, sure, ms, thumb, frames, seconds=OVERLAY_SECONDS, history=None):
        """history: recent scans, newest (= this result) first. From two entries on they
        appear as a strip below the result."""
        c = self.cv
        inl, name = res[0]
        second = res[1] if len(res) > 1 else (0, "-")
        color = CYAN if sure else AMBER
        grid, region = INFO.get(name, ("?", "?"))
        strip = bool(history) and len(history) > 1
        h = OH + STRIP_H if strip else OH
        self.view = "result"
        self._frame("%d ms" % ms, color, h)

        c.create_text(16, 52, anchor="w", text=tr("sure") if sure else tr("unsure"),
                      fill=color, font=("Consolas", 9, "bold"))
        label = name.upper() if sure else name.upper() + " ?"
        size = 20 if len(label) <= 18 else 15
        c.create_text(16, 80, anchor="w", text=label, fill=WHITE, font=("Consolas", size, "bold"))
        c.create_text(16, 128, anchor="w", text=grid, fill=color, font=("Consolas", 34, "bold"))
        c.create_text(150, 122, anchor="w", text=tr("region"), fill=DIM, font=("Consolas", 8))
        c.create_text(150, 138, anchor="w", text=region, fill=WHITE, font=("Consolas", 11))

        c.create_text(16, 172, anchor="w", text=tr("features", n=inl), fill=DIM, font=("Consolas", 8))
        c.create_rectangle(16, 182, 286, 190, outline=LINE, fill=PANEL)
        c.create_rectangle(16, 182, 16 + int(270 * min(1.0, inl / 150.0)), 190, outline="", fill=color)

        # reference map of the recognized island for double-checking
        c.create_rectangle(16, 204, 18 + TW, 206 + TH, outline=LINE, fill=PANEL)
        try:
            ppm = b"P6 %d %d 255\n" % (TW, TH) + np.ascontiguousarray(thumb).tobytes()
            self.img = self.tk.PhotoImage(data=ppm, format="PPM")
            c.create_image(17, 205, anchor="nw", image=self.img)
        except Exception:
            pass
        c.create_text(16, 212 + TH, anchor="nw", text=tr("ref_map"), fill=DIM, font=("Consolas", 7))

        c.create_text(160, 208, anchor="nw", text=tr("second"), fill=DIM, font=("Consolas", 8))
        c.create_text(160, 226, anchor="nw", text=second[1][:18], fill=WHITE, font=("Consolas", 9))
        c.create_text(160, 242, anchor="nw", text=tr("n_features", n=second[0]), fill=DIM, font=("Consolas", 8))
        c.create_text(160, 268, anchor="nw", text=tr("frames"), fill=DIM, font=("Consolas", 8))
        c.create_text(160, 286, anchor="nw", text=str(frames), fill=WHITE, font=("Consolas", 9))
        c.create_text(16, h - 16, anchor="w", text=tr("footer"), fill=DIM, font=("Consolas", 8))
        if strip:
            self._strip(history)

        # world map A-Z x 1-26
        gx, gy = 306, 62
        G = CELL * 26
        c.create_text(gx, 46, anchor="w", text=tr("world_map"), fill=DIM, font=("Consolas", 8))
        c.create_rectangle(gx, gy, gx + G, gy + G, outline=LINE, fill=PANEL)
        for k in range(1, 26):
            c.create_line(gx + k * CELL, gy, gx + k * CELL, gy + G, fill="#0f2a31")
            c.create_line(gx, gy + k * CELL, gx + G, gy + k * CELL, fill="#0f2a31")
        for k in (0, 5, 10, 15, 20, 25):
            c.create_text(gx + k * CELL + CELL // 2, gy + G + 9, text=chr(65 + k), fill=DIM, font=("Consolas", 7))
            c.create_text(gx - 9, gy + k * CELL + CELL // 2, text=str(k + 1), fill=DIM, font=("Consolas", 7))
        try:
            col = ord(grid.split("-")[0]) - 65
            row = int(grid.split("-")[1]) - 1
            cx, cy = gx + col * CELL, gy + row * CELL
            c.create_line(cx + CELL // 2, gy, cx + CELL // 2, gy + G, fill=color, dash=(2, 3))
            c.create_line(gx, cy + CELL // 2, gx + G, cy + CELL // 2, fill=color, dash=(2, 3))
            c.create_rectangle(cx, cy, cx + CELL, cy + CELL, outline=WHITE, fill=color)
            self.pulse = c.create_oval(cx - 6, cy - 6, cx + CELL + 6, cy + CELL + 6, outline=color, width=2)
            tx = cx + CELL + 12 if col < 18 else cx - 12
            c.create_text(tx, cy - 10 if row > 2 else cy + CELL + 12, anchor="w" if col < 18 else "e",
                          text=grid, fill=WHITE, font=("Consolas", 10, "bold"))
            self._pulse(cx + CELL / 2.0, cy + CELL / 2.0, 0)
        except Exception:
            pass
        self._show(seconds)

    def _strip(self, history):
        # recent scans as tiles below the result, the current one highlighted
        c = self.cv
        c.create_text(16, OH - 38, anchor="w", text=tr("history"), fill=DIM, font=("Consolas", 8))
        w = (OW - 32 - 4 * 6) / 5.0
        y0, y1 = OH - 26, OH + 40
        for i, e in enumerate(history[:5]):
            x = 16 + i * (w + 6)
            col = (CYAN if e["sure"] else AMBER) if i == 0 else (DIM if e["sure"] else AMBER)
            c.create_rectangle(x, y0, x + w, y1, outline=CYAN if i == 0 else LINE, fill=PANEL)
            c.create_text(x + 8, y0 + 16, anchor="w", text=e["grid"] + ("" if e["sure"] else " ?"),
                          fill=col, font=("Consolas", 13, "bold"))
            c.create_text(x + w - 8, y0 + 16, anchor="e", text=e["time"], fill=DIM, font=("Consolas", 7))
            c.create_text(x + 8, y0 + 38, anchor="w", text=_short(e["name"], 15), fill=WHITE, font=("Consolas", 8))
            c.create_text(x + 8, y0 + 54, anchor="w", text=_short(e["region"], 16), fill=DIM, font=("Consolas", 7))

    def show_history(self, history, seconds=None):
        """F10 view: the recent scans as a list and as a route on the world map."""
        c = self.cv
        self.view = "history"
        self._frame(tr("history"), CYAN)
        c.create_text(16, 52, anchor="w", text=tr("history_sub", n=len(history[:5])), fill=CYAN,
                      font=("Consolas", 9, "bold"))
        for i, e in enumerate(history[:5]):
            y = 70 + i * 52
            col = CYAN if e["sure"] else AMBER
            c.create_rectangle(16, y, 276, y + 44, outline=CYAN if i == 0 else LINE, fill=PANEL if i == 0 else BG)
            c.create_oval(24, y + 12, 44, y + 32, outline=col, width=2)
            c.create_text(34, y + 22, text=str(i + 1), fill=col, font=("Consolas", 8, "bold"))
            label = ("" if e["sure"] else "? ") + e["name"]
            c.create_text(54, y + 15, anchor="w", text=_short(label, 21), fill=WHITE, font=("Consolas", 10, "bold"))
            c.create_text(54, y + 32, anchor="w", text=e["region"], fill=DIM, font=("Consolas", 8))
            c.create_text(268, y + 15, anchor="e", text=e["grid"], fill=col, font=("Consolas", 13, "bold"))
            c.create_text(268, y + 33, anchor="e", text=e["time"], fill=DIM, font=("Consolas", 7))
        gx, gy = 306, 62
        G = CELL * 26
        c.create_text(gx, 46, anchor="w", text=tr("world_map"), fill=DIM, font=("Consolas", 8))
        c.create_rectangle(gx, gy, gx + G, gy + G, outline=LINE, fill=PANEL)
        for k in range(1, 26):
            c.create_line(gx + k * CELL, gy, gx + k * CELL, gy + G, fill="#0f2a31")
            c.create_line(gx, gy + k * CELL, gx + G, gy + k * CELL, fill="#0f2a31")
        for k in (0, 5, 10, 15, 20, 25):
            c.create_text(gx + k * CELL + CELL // 2, gy + G + 9, text=chr(65 + k), fill=DIM, font=("Consolas", 7))
            c.create_text(gx - 9, gy + k * CELL + CELL // 2, text=str(k + 1), fill=DIM, font=("Consolas", 7))
        pts = []
        for i, e in enumerate(history[:5]):
            try:
                col_ = ord(e["grid"].split("-")[0]) - 65
                row = int(e["grid"].split("-")[1]) - 1
            except Exception:
                continue
            pts.append((gx + col_ * CELL + CELL / 2.0, gy + row * CELL + CELL / 2.0, i, e["sure"]))
        for (x1, y1, _, _), (x2, y2, _, _) in zip(pts, pts[1:]):
            c.create_line(x1, y1, x2, y2, fill=DIM, dash=(2, 3))
        for x, y, i, sure in reversed(pts):
            col = CYAN if sure else AMBER
            if i == 0:
                c.create_oval(x - 9, y - 9, x + 9, y + 9, outline=col, width=2)
            c.create_oval(x - 6, y - 6, x + 6, y + 6, outline=col, width=1, fill=col if i == 0 else PANEL)
            c.create_text(x, y, text=str(i + 1), fill=BG if i == 0 else col, font=("Consolas", 6, "bold"))
        c.create_text(16, OH - 16, anchor="w", text=tr("history_footer"), fill=DIM, font=("Consolas", 8))
        self._show(seconds)

    def _pulse(self, x, y, t):
        r = 8 + (t % 10)
        try:
            self.cv.coords(self.pulse, x - r, y - r, x + r, y + r)
        except Exception:
            return
        self.pulse_job = self.root.after(70, self._pulse, x, y, t + 1)

    def _show(self, seconds=OVERLAY_SECONDS):
        """seconds=None keeps the overlay open until it is hidden explicitly (F10)."""
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
            self.hide_job = None
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.visible = True
        if seconds:
            self.hide_job = self.root.after(int(seconds * 1000), self.hide)


# ----------------------------------------------------------------------------
# Monitors
# ----------------------------------------------------------------------------
def pick_game_monitor(mons, center):
    """mons: list of the real monitors (mss.monitors[1:]), center: center of the game window or None."""
    if 1 <= MONITOR <= len(mons):
        return mons[MONITOR - 1]
    if center:
        for m in mons:
            if m["left"] <= center[0] < m["left"] + m["width"] and m["top"] <= center[1] < m["top"] + m["height"]:
                return m
    return next((m for m in mons if m["left"] == 0 and m["top"] == 0), mons[0])


def screens_left_to_right(mons):
    """Monitors sorted from left to right, the order "screen 1, 2, ..." refers to."""
    return sorted(mons, key=lambda m: (m["left"], m["top"]))


def screen_choices(count):
    """All values of the screen setting in the order Shift+F10 cycles through them."""
    return ["auto"] + list(range(1, count + 1)) + ["game"]


def next_screen(current, count):
    """Value after `current`; unknown values (e.g. a screen that was unplugged) restart at screen 1."""
    choices = screen_choices(count)
    if current not in choices:
        return choices[1] if len(choices) > 1 else "auto"
    return choices[(choices.index(current) + 1) % len(choices)]


def pick_overlay_monitor(mons, game, screen="auto"):
    """Returns (monitor, side). The overlay sits at the edge facing the game monitor.
    screen: "auto" (OVERLAY_ON), a screen number counted from the left, or "game"."""
    if screen == "game":
        return game, "r"
    ordered = screens_left_to_right(mons)
    if isinstance(screen, int) and not isinstance(screen, bool) and 1 <= screen <= len(ordered):
        target = ordered[screen - 1]
        return target, ("l" if target["left"] > game["left"] else "r")
    if OVERLAY_ON == "left":
        left = [m for m in mons if m["left"] < game["left"]]
        if left:
            return max(left, key=lambda m: m["left"]), "r"
    elif OVERLAY_ON == "right":
        right = [m for m in mons if m["left"] > game["left"]]
        if right:
            return min(right, key=lambda m: m["left"]), "l"
    return game, "r"


# ----------------------------------------------------------------------------
# Intro
# ----------------------------------------------------------------------------
class Splash:
    """Short animated intro in the analyzer look. Runs while loading happens in the background."""
    W, H = 760, 420
    FRAMES_MIN = 150          # about 2.5 s at 60 fps

    def __init__(self, tk, root, mon, on_done):
        import math
        import random
        self.math, self.rnd = math, random
        self.win = tk.Toplevel(root)
        w = self.win
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        try:
            w.attributes("-alpha", 0.0)
        except Exception:
            pass
        x = mon["left"] + (mon["width"] - self.W) // 2
        y = mon["top"] + (mon["height"] - self.H) // 2
        w.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
        self.cv = tk.Canvas(w, width=self.W, height=self.H, bg=BG, highlightthickness=0)
        self.cv.pack()
        self.on_done = on_done
        self.t = 0
        self.loaded = False
        self.status = tr("loading")
        self.out = None
        rnd = random.Random(7)
        self.blips = [(rnd.uniform(0, 6.283), rnd.uniform(25, 105)) for _ in range(9)]
        self.win.after(16, self.tick)

    def finish_loading(self, status):
        self.loaded = True
        self.status = status

    def _alpha(self, a):
        try:
            self.win.attributes("-alpha", max(0.0, min(0.97, a)))
        except Exception:
            pass

    def tick(self):
        t = self.t
        c = self.cv
        m = self.math
        W, H = self.W, self.H
        c.delete("all")

        # grid slowly scrolling through the picture
        off = (t * 0.6) % 28
        for gx in range(0, W + 28, 28):
            c.create_line(gx - off, 0, gx - off, H, fill="#08181d")
        for gy in range(0, H + 28, 28):
            c.create_line(0, gy - off, W, gy - off, fill="#08181d")

        # radar on the left
        cx, cy, R = 170, 200, 118
        for k in (1.0, 0.72, 0.44, 0.16):
            c.create_oval(cx - R * k, cy - R * k, cx + R * k, cy + R * k, outline=LINE, width=1)
        c.create_line(cx - R, cy, cx + R, cy, fill=LINE)
        c.create_line(cx, cy - R, cx, cy + R, fill=LINE)
        ang = (t * 5.5) % 360
        trail = ("#0e5f5a", "#0b4a46", "#093936", "#072a28")
        for i, col in enumerate(trail):
            c.create_arc(cx - R, cy - R, cx + R, cy + R, start=-ang + i * 9, extent=9,
                         style="pieslice", outline="", fill=col)
        a = m.radians(ang)
        c.create_line(cx, cy, cx + R * m.cos(a), cy + R * m.sin(a), fill=CYAN, width=2)
        for (ba, br) in self.blips:
            d = (m.degrees(ba) - ang) % 360
            if d > 300:                                     # just hit by the beam
                bright = (d - 300) / 60.0
                col = CYAN if bright > 0.6 else DIM
                bx, by = cx + br * m.cos(ba), cy + br * m.sin(ba)
                rr = 2 + 3 * bright
                c.create_oval(bx - rr, by - rr, bx + rr, by + rr, outline="", fill=col)
        c.create_text(cx, cy + R + 18, text="SCAN %03d" % (t % 1000), fill=DIM, font=("Consolas", 8))

        # title types itself in
        title = "MAP-ANALYZER"
        n = min(len(title), t // 3)
        tx = 330
        c.create_text(tx, 128, anchor="w", text=title[:n], fill=CYAN, font=("Consolas", 30, "bold"))
        if n < len(title) or (t // 15) % 2 == 0:
            cw = 23.5
            c.create_rectangle(tx + n * cw + 4, 112, tx + n * cw + 18, 146, outline="", fill=CYAN)
        if t > 46:
            c.create_text(tx + 2, 166, anchor="w", text=tr("subtitle"),
                          fill=DIM, font=("Consolas", 10))

        # signature with glitch effect
        if t > 62:
            c.create_text(tx + 2, 222, anchor="w", text="by", fill=WHITE, font=("Consolas", 13))
            gx, gy = tx + 40, 222
            glitch = t < 84 or (t % 47) in (0, 1)
            if glitch:
                j = self.rnd.randint(-6, 6)
                c.create_text(gx + j - 3, gy, anchor="w", text="FLUGZAHN", fill=RED, font=("Consolas", 34, "bold"))
                c.create_text(gx - j + 3, gy, anchor="w", text="FLUGZAHN", fill=CYAN, font=("Consolas", 34, "bold"))
            c.create_text(gx, gy, anchor="w", text="FLUGZAHN", fill=AMBER, font=("Consolas", 34, "bold"))
            if glitch:
                yy = gy + self.rnd.randint(-18, 18)
                c.create_rectangle(gx - 4, yy, gx + 250, yy + 3, outline="", fill=BG)
            c.create_line(tx + 2, 252, tx + 2 + min(390, (t - 62) * 12), 252, fill=AMBER, width=2)

        # progress bar + status
        if self.loaded:
            prog = 1.0
        else:
            prog = min(0.9, t / 160.0)
        bx0, by0, bw = tx + 2, 300, 390
        c.create_rectangle(bx0, by0, bx0 + bw, by0 + 8, outline=LINE, fill=PANEL)
        c.create_rectangle(bx0, by0, bx0 + int(bw * prog), by0 + 8, outline="", fill=CYAN if self.loaded else DIM)
        dots = "." * ((t // 10) % 4)
        c.create_text(bx0, by0 + 26, anchor="w", text=self.status + ("" if self.loaded else dots),
                      fill=WHITE if self.loaded else DIM, font=("Consolas", 10))
        if self.loaded:
            c.create_text(bx0, by0 + 50, anchor="w", text=tr("hotkeys_splash"),
                          fill=CYAN, font=("Consolas", 10, "bold"))

        # frame
        c.create_rectangle(1, 1, W - 2, H - 2, outline=LINE)
        L = 22
        for (x, y, dx, dy) in ((2, 2, 1, 1), (W - 3, 2, -1, 1), (2, H - 3, 1, -1), (W - 3, H - 3, -1, -1)):
            c.create_line(x, y, x + dx * L, y, fill=CYAN, width=2)
            c.create_line(x, y, x, y + dy * L, fill=CYAN, width=2)
        c.create_text(W - 16, H - 14, anchor="e", text="v" + APP_VERSION, fill=DIM, font=("Consolas", 8))

        # fade in and out
        if t < 18:
            self._alpha(t / 18.0)
        if self.out is None and self.loaded and t >= self.FRAMES_MIN:
            self.out = t
        if self.out is not None:
            k = t - self.out
            if k > 70:                                    # hold for a good second, then fade out
                self._alpha(1.0 - (k - 70) / 18.0)
                if k >= 88:
                    self.win.destroy()
                    self.on_done()
                    return
        self.t += 1
        self.win.after(16, self.tick)


# ----------------------------------------------------------------------------
# Installation (EXE only) and single instance
# ----------------------------------------------------------------------------
def message_box(text, title="SoT Map Analyzer", error=False):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 if error else 0x40)
    except Exception:
        log(text)


MUTEX_NAME = "Local\\SoTMapAnalyzerFlugzahn"
UPDATE_MUTEX_NAME = MUTEX_NAME + "Update"     # held by the update helper while it swaps


def mutex_exists(name):
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenMutexW(0x00100000, False, name)          # SYNCHRONIZE
        if h:
            k.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def already_running():
    # During an update the tool counts as running, so a second start cannot interfere
    return mutex_exists(MUTEX_NAME) or mutex_exists(UPDATE_MUTEX_NAME)


def restart_env():
    """Environment for restarting the EXE: without PYINSTALLER_RESET_ENVIRONMENT the
    new EXE (PyInstaller >= 6.9) thinks it is a subprocess and looks for the old,
    already deleted extraction directory."""
    env = dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def claim_single_instance():
    try:
        import ctypes
        globals()["_MUTEX"] = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    except Exception:
        pass


def make_shortcut(lnk, target):
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
          "$s.TargetPath='%s';$s.WorkingDirectory='%s';$s.IconLocation='%s,0';"
          "$s.Description='SoT Map Analyzer by Flugzahn';$s.Save()") % (
        lnk.replace("'", "''"), target.replace("'", "''"),
        os.path.dirname(target).replace("'", "''"), target.replace("'", "''"))
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   creationflags=0x08000000, timeout=30)              # CREATE_NO_WINDOW


def desktop_dir():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                             capture_output=True, text=True, creationflags=0x08000000, timeout=20)
        d = out.stdout.strip()
        if d and os.path.isdir(d):
            return d
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def install_if_needed():
    """If the EXE is started from e.g. the downloads folder: copy it to %LOCALAPPDATA%,
    create shortcuts, start from there. Returns True if this process should exit."""
    if not FROZEN or os.environ.get("SOT_NO_INSTALL"):
        return False
    here = os.path.normcase(os.path.abspath(sys.executable))
    target = os.path.join(INSTALL_DIR, APP_NAME + ".exe")
    if here == os.path.normcase(os.path.abspath(target)):
        return False
    if already_running():
        message_box(tr("msg_running_install"))
        return True
    try:
        os.makedirs(INSTALL_DIR, exist_ok=True)
        shutil.copy2(sys.executable, target)
    except Exception as e:
        message_box(tr("msg_install_failed", e=e), error=True)
        return True
    for lnk in (os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                             "SoT Map Analyzer.lnk"),
                os.path.join(desktop_dir(), "SoT Map Analyzer.lnk")):
        try:
            make_shortcut(lnk, target)
        except Exception as e:
            log("Creating shortcuts failed: %s" % e)
    log("Installed to %s" % target)
    subprocess.Popen([target], cwd=INSTALL_DIR, close_fds=True, env=restart_env(),
                     creationflags=0x00000008 | 0x00000200)          # DETACHED_PROCESS | NEW_PROCESS_GROUP
    return True


# ----------------------------------------------------------------------------
# Auto-updater (EXE only)
# ----------------------------------------------------------------------------
# Source: releases of UPDATE_REPO on UPDATE_HOST (GitHub or a server with a compatible
# release API /api/v1, both return the same JSON). A release needs two assets:
#   SoT-Map-Analyzer.exe          the new EXE
#   SoT-Map-Analyzer.exe.sha256   its SHA256 (written by build_exe.bat)
# If the hash is missing or does not match, nothing is updated. Every error
# (including no internet, WinError 10013) only goes to the log, the tool keeps running.
UPDATE_EXE = APP_NAME + ".exe"
UPDATE_SHA = UPDATE_EXE + ".sha256"
UPDATE_MAX_BYTES = 300 * 1024 * 1024
UPDATE_PART = os.path.join(INSTALL_DIR, "update.exe.part")
UPDATE_NEW = os.path.join(INSTALL_DIR, "update.exe")
INSTALLED_EXE = os.path.join(INSTALL_DIR, UPDATE_EXE)
OLD_EXE = os.path.join(INSTALL_DIR, APP_NAME + ".old.exe")


def parse_version(text):
    """'v3.0.1' -> (3, 0, 1). Returns None if it is not a version number."""
    s = (text or "").strip().lstrip("vV")
    parts = s.split(".")
    if not parts or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def _http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "%s/%s" % (APP_NAME, APP_VERSION),
                                               "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def release_api_url(host=None, repo=None):
    host, repo = (host or UPDATE_HOST).rstrip("/"), repo or UPDATE_REPO
    if host == "https://github.com":
        return "https://api.github.com/repos/%s/releases/latest" % repo
    return "%s/api/v1/repos/%s/releases/latest" % (host, repo)        # compatible release API (/api/v1)


def pick_release_assets(release, repo=None, host=None):
    """Finds EXE and SHA256 in the release. Only download links of exactly this repo count."""
    prefix = "%s/%s/releases/download/" % ((host or UPDATE_HOST).rstrip("/"), repo or UPDATE_REPO)
    exe = sha = None
    for a in release.get("assets") or []:
        url = a.get("browser_download_url") or ""
        if not url.startswith(prefix):
            continue
        if a.get("name") == UPDATE_EXE:
            exe = a
        elif a.get("name") == UPDATE_SHA:
            sha = a
    return exe, sha


def parse_sha256(text):
    """First word of the .sha256 file, must be 64 hex characters."""
    tok = (text or "").strip().split()
    h = tok[0].lower() if tok else ""
    if len(h) == 64 and all(c in "0123456789abcdef" for c in h):
        return h
    return None


def check_for_update():
    """Checks, downloads and verifies. Returns (tag, path) of a finished update.exe or None."""
    if not (FROZEN and UPDATE_CHECK and UPDATE_REPO and UPDATE_HOST.startswith("https://")):
        return None
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(os.path.abspath(INSTALLED_EXE)):
        return None                                    # only the installed copy replaces itself
    for f in (UPDATE_PART, UPDATE_NEW, OLD_EXE):       # leftovers of an earlier attempt
        try:
            if os.path.exists(f):
                os.remove(f)
        except Exception:
            pass
    with _http_get(release_api_url()) as r:
        release = json.loads(r.read().decode("utf-8"))
    tag = release.get("tag_name") or ""
    new, cur = parse_version(tag), parse_version(APP_VERSION)
    if new is None or cur is None or new <= cur:
        log("Update: up to date (%s, latest release %s)" % (APP_VERSION, tag or "-"))
        return None
    exe, sha = pick_release_assets(release)
    if not exe or not sha:
        log("Update %s: EXE or SHA256 missing in the release, skipped" % tag)
        return None
    size = int(exe.get("size") or 0)
    if not 0 < size <= UPDATE_MAX_BYTES:
        log("Update %s: implausible size %s, skipped" % (tag, size))
        return None
    with _http_get(sha["browser_download_url"]) as r:
        want = parse_sha256(r.read(4096).decode("ascii", "replace"))
    if not want:
        log("Update %s: SHA256 file unreadable, skipped" % tag)
        return None
    log("Update: downloading %s (%d bytes)" % (tag, size))
    h, got = hashlib.sha256(), 0
    with _http_get(exe["browser_download_url"], timeout=60) as r, open(UPDATE_PART, "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            got += len(chunk)
            if got > size:
                break
            h.update(chunk)
            f.write(chunk)
    if got != size or h.hexdigest() != want:
        os.remove(UPDATE_PART)
        log("Update %s: download does not match (size %d/%d, hash %s), discarded"
            % (tag, got, size, "ok" if h.hexdigest() == want else "falsch"))
        return None
    os.replace(UPDATE_PART, UPDATE_NEW)
    log("Update %s downloaded and verified" % tag)
    return tag, UPDATE_NEW


def _ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


def swap_script(pids, new, target, old, workdir, logfile, mutex_name=None):
    """PowerShell script that swaps the EXE and restarts it after this program has exited.
    With onefile EXEs the bootloader parent process holds the file, so wait for it too.
    The backup (.old.exe) is only deleted while the target EXE still exists."""
    mutex_name = mutex_name or UPDATE_MUTEX_NAME
    return "\n".join([
        "$m=New-Object System.Threading.Mutex($false, %s)" % _ps_quote(mutex_name),
        "foreach($i in @(%s)){ try{ Wait-Process -Id $i -Timeout 30 -ErrorAction SilentlyContinue }catch{} }"
        % ",".join(str(int(p)) for p in pids),
        "$n=%s; $t=%s; $o=%s; $l=%s" % (_ps_quote(new), _ps_quote(target), _ps_quote(old), _ps_quote(logfile)),
        "$ErrorActionPreference='Stop'",
        "$moved=$false; $ok=$false; $note=''",
        "# 1. move the old EXE aside",
        "for($k=0; $k -lt 40 -and -not $moved; $k++){",
        "  try{",
        "    if(Test-Path -LiteralPath $t){",
        "      if(Test-Path -LiteralPath $o){ Remove-Item -LiteralPath $o -Force }",
        "      Move-Item -LiteralPath $t -Destination $o -Force",
        "    }",
        "    $moved=$true",
        "  } catch { Start-Sleep -Milliseconds 500 }",
        "}",
        "# 2. put the new EXE in place",
        "if($moved){",
        "  for($k=0; $k -lt 40 -and -not $ok; $k++){",
        "    try{ Move-Item -LiteralPath $n -Destination $t -Force; $ok=$true } catch { Start-Sleep -Milliseconds 500 }",
        "  }",
        "  # 3. otherwise restore the backup",
        "  if(-not $ok){",
        "    for($k=0; $k -lt 40 -and -not (Test-Path -LiteralPath $t); $k++){",
        "      try{ Move-Item -LiteralPath $o -Destination $t -Force } catch { Start-Sleep -Milliseconds 500 }",
        "    }",
        "  }",
        "}",
        "if($ok){ $note='ok' } elseif(Test-Path -LiteralPath $t){ $note='failed, old version kept' }"
        " else { $note='failed, EXE missing - backup is next to it as .old.exe' }",
        "try{ Add-Content -LiteralPath $l -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  Update swap: ' + $note) }catch{}",
        "$env:PYINSTALLER_RESET_ENVIRONMENT='1'",
        "try{ $m.Dispose() }catch{}",
        "if(Test-Path -LiteralPath $t){ Start-Process -FilePath $t -WorkingDirectory %s }" % _ps_quote(workdir),
    ])


def launch_swap():
    """Starts the swap invisibly. The program must exit afterwards."""
    pids = [os.getpid()]
    try:
        ppid = os.getppid()
        if ppid:
            pids.append(ppid)
    except Exception:
        pass
    script = swap_script(pids, UPDATE_NEW, INSTALLED_EXE, OLD_EXE, INSTALL_DIR, LOG_FILE)
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-EncodedCommand", enc], cwd=INSTALL_DIR, close_fds=True, env=restart_env(),
                     creationflags=0x08000000 | 0x00000200)  # CREATE_NO_WINDOW | NEW_PROCESS_GROUP


# ----------------------------------------------------------------------------
# Recent scans
# ----------------------------------------------------------------------------
def add_to_history(history, entry, size=None):
    """Puts entry first. Scanning the same island again replaces its newest entry
    instead of filling the list with duplicates. Returns the new list."""
    size = size or HISTORY_SIZE
    if history and history[0]["name"] == entry["name"]:
        history = history[1:]
    return ([entry] + list(history))[:size]


def history_entry(res, sure, ms, thumb, frames, when=None):
    """Everything needed to show a scan again later."""
    name = res[0][1]
    grid, region = INFO.get(name, ("?", "?"))
    return {"time": time.strftime("%H:%M", time.localtime(when)), "name": name, "grid": grid,
            "region": region, "sure": bool(sure), "res": res, "ms": ms, "thumb": thumb, "frames": frames}


# ----------------------------------------------------------------------------
# Main program (Windows)
# ----------------------------------------------------------------------------
def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    log("Language: %s" % load_language())
    if install_if_needed():
        return
    if already_running():
        message_box(tr("msg_running"))
        return
    claim_single_instance()

    import tkinter as tk
    import mss
    import keyboard

    events = queue.Queue()
    busy = threading.Lock()
    tl = threading.local()
    state = {"engine": None, "history": [], "settings": load_settings()}

    def game_center():
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            hwnd = u.FindWindowW(None, "Sea of Thieves")
            if not hwnd or u.IsIconic(hwnd):
                return None
            rc = wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(rc))
            return ((rc.left + rc.right) // 2, (rc.top + rc.bottom) // 2)
        except Exception:
            return None

    def monitors(refresh=False):
        # mss reads the monitor layout only once per instance; refresh=True picks up added or removed screens
        if refresh and hasattr(tl, "sct"):
            try:
                tl.sct.close()
            except Exception:
                pass
            del tl.sct
        if not hasattr(tl, "sct"):
            tl.sct = mss.mss()
        mons = tl.sct.monitors[1:]
        game = pick_game_monitor(mons, game_center())
        return game, pick_overlay_monitor(mons, game, state["settings"].get("screen", "auto"))

    def grab(game):
        return np.ascontiguousarray(np.array(tl.sct.grab(game))[:, :, :3])

    game0, (omon0, oside0) = monitors()
    ov = Overlay(tk, omon0)
    ov.place(omon0, oside0)

    def load():
        # runs in the background while the intro plays
        try:
            if not os.path.exists(BUNDLED) or os.path.isdir(REF_DIR):
                download_refs()
            state["engine"] = Engine()
            events.put(("loaded",))
        except Exception as e:
            log(traceback.format_exc())
            events.put(("error", "%s: %s" % (tr("load_failed"), e)))

    def update_worker():
        try:
            found = check_for_update()
            if found:
                events.put(("update", found[0]))
        except Exception as e:
            log("Update check failed: %s" % e)

    def install_update():
        if not busy.acquire(False):          # let a running scan finish first
            ov.root.after(300, install_update)
            return
        try:
            launch_swap()
        except Exception as e:
            busy.release()
            log("Update swap not started: %s" % e)
            return
        wait_for_helper(time.time() + 10)

    def wait_for_helper(deadline):
        # Only exit once the helper holds its mutex, otherwise a double-click could start in between
        if mutex_exists(UPDATE_MUTEX_NAME) or time.time() > deadline:
            events.put(("quit", "update"))
        else:
            ov.root.after(100, wait_for_helper, deadline)

    def scan():
        engine = state["engine"]
        if engine is None or not busy.acquire(False):
            return
        t0 = time.perf_counter()
        try:
            game, target = monitors()
            img = grab(game)
            res = engine.identify(img)
            frames = 1
            while not is_sure(res) and frames <= RETRIES:   # not conclusive -> take more captures
                time.sleep(0.12)
                img = grab(game)
                res = merge(res, engine.identify(img))
                frames += 1
            sure = is_sure(res)
            ms = (time.perf_counter() - t0) * 1000
            events.put(("result", res, sure, ms, frames, target, game))
            log("Scan: %s (%s, %d ms)" % (res[:2] if res else "-", "sure" if sure else "unsure", ms))
            if SAVE_DEBUG or not sure:
                os.makedirs(DEBUG_DIR, exist_ok=True)
                cv2.imencode(".png", img)[1].tofile(os.path.join(DEBUG_DIR, "screenshot.png"))
        except Exception as e:
            log(traceback.format_exc())
            events.put(("error", str(e)))
        finally:
            busy.release()

    def toggle_overlay():
        # F10: hide when visible, otherwise show the recent scans until F10 is pressed again
        if ov.visible:
            ov.hide()
            return
        game, target = monitors(refresh=True)
        ov.place(target[0], target[1])
        if not state["history"]:
            ov.show_message(tr("no_scan_yet"), tr("no_scan_sub"), AMBER, seconds=None)
            return
        ov.show_history(state["history"], seconds=None)

    def switch_screen():
        # Shift+F10: next screen, remembered in settings.json
        monitors(refresh=True)
        count = len(tl.sct.monitors[1:])
        reopen = ov.visible and ov.view == "history"
        screen = next_screen(state["settings"].get("screen", "auto"), count)
        state["settings"]["screen"] = screen
        save_settings(state["settings"])
        game, target = monitors()
        ov.place(target[0], target[1])
        if screen == "auto":
            sub = tr("screen_auto")
        elif screen == "game":
            sub = tr("screen_game")
        else:
            sub = tr("screen_n", n=screen, total=count)
        log("Overlay screen: %s" % screen)
        state["screen_job"] = state.get("screen_job", 0) + 1
        job = state["screen_job"]
        ov.show_message(tr("screen_title"), "%s\n%s" % (sub, tr("screen_hint")), CYAN,
                        seconds=None if reopen else 3)
        if reopen:
            # the history was open: show the hint briefly, then bring the history back (unless F10 closed it)
            def back():
                if state["screen_job"] == job and ov.visible and ov.view == "message":
                    ov.show_history(state["history"], seconds=None)
            ov.root.after(2000, back)

    splash = {"w": None}

    def after_intro():
        splash["w"] = None

    def pump():
        try:
            while True:
                ev = events.get_nowait()
                if ev[0] == "quit":
                    log("Exited (update)" if len(ev) > 1 else "Exited (Shift+F9)")
                    try:
                        keyboard.unhook_all()
                    except Exception:
                        pass
                    ov.root.destroy()
                    return
                elif ev[0] == "loaded":
                    engine = state["engine"]
                    keyboard.add_hotkey(HOTKEY_SCAN, scan)
                    keyboard.add_hotkey(HOTKEY_QUIT, lambda: events.put(("quit",)))
                    # on release, so holding the key (auto-repeat) toggles only once
                    keyboard.add_hotkey(HOTKEY_TOGGLE, lambda: events.put(("toggle",)), trigger_on_release=True)
                    keyboard.add_hotkey(HOTKEY_SCREEN, lambda: events.put(("screen",)), trigger_on_release=True)
                    status = tr("islands_ready", n=len(engine.names)) if engine.names else tr("no_island_data")
                    log("Ready: %s" % status)
                    if splash["w"] is not None:
                        splash["w"].finish_loading(status)
                    else:
                        ov.show_message(tr("ready"), "%s\n%s" % (status, tr("hotkeys_msg")), CYAN)
                elif ev[0] == "toggle":
                    toggle_overlay()
                elif ev[0] == "screen":
                    switch_screen()
                elif ev[0] == "update":
                    text = tr("update_installing", v=ev[1])
                    if splash["w"] is not None:
                        splash["w"].finish_loading(text)
                    ov.show_message("UPDATE", "%s\n%s" % (ev[1], tr("update_restart")), CYAN)
                    ov.root.after(2500, install_update)
                elif ev[0] == "error":
                    if splash["w"] is not None:
                        splash["w"].finish_loading(tr("error_log"))
                    ov.show_message(tr("error"), ev[1], RED)
                elif ev[0] == "result":
                    engine = state["engine"]
                    _, res, sure, ms, frames, target, game = ev
                    ov.place(target[0], target[1])
                    if not engine.names:
                        ov.show_message(tr("no_maps"), tr("no_maps_sub"), RED, ms)
                    elif not res or res[0][0] < 8:
                        ov.show_message(tr("no_map_found"),
                                        tr("no_map_sub", w=game["width"], h=game["height"], x=game["left"], y=game["top"]),
                                        AMBER, ms)
                    else:
                        thumb = engine.thumbs[engine.names.index(res[0][1])]
                        state["history"] = add_to_history(state["history"],
                                                          history_entry(res, sure, ms, thumb, frames))
                        ov.show_result(res, sure, ms, thumb, frames, history=state["history"])
        except queue.Empty:
            pass
        ov.root.after(8, pump)

    log("Start. Game monitor %dx%d at %d/%d, overlay monitor %dx%d at %d/%d" % (
        game0["width"], game0["height"], game0["left"], game0["top"],
        omon0["width"], omon0["height"], omon0["left"], omon0["top"]))
    if SHOW_INTRO:
        splash["w"] = Splash(tk, ov.root, game0, after_intro)
    threading.Thread(target=load, daemon=True).start()
    threading.Thread(target=update_worker, daemon=True).start()
    pump()
    ov.root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log(traceback.format_exc())
        message_box(tr("msg_crashed", log=LOG_FILE), error=True)
