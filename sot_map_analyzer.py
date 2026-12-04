# -*- coding: utf-8 -*-
"""
SoT Map Analyzer  (Version 3)
=============================
Runs invisibly in the background. Press F9 while holding up a treasure map:
the tool takes a screenshot of the game monitor, compares the map by image
features (SIFT) with all 76 island maps and shows name, coordinate and position
on the world map as an overlay on the monitor to the left.

  F9         Analyze the map

While it runs, its icon sits in the notification area of the taskbar.

As an EXE: on first start the tool installs itself (the EXE and its _internal folder) to
%LOCALAPPDATA%/SoT-Map-Analyzer, creates shortcuts in the Start menu and on the desktop and starts from there.

Only a screenshot is analyzed. The game itself is never touched.
"""
import os
import sys
import json
import base64
import csv
import hashlib
import math
import time
import queue
import threading
import shutil
import subprocess
import tempfile
import traceback
import urllib.request
from urllib.parse import quote

import cv2
import numpy as np

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
HOTKEY_SCAN = "f9"
HOTKEY_LAST = "ctrl+f9"   # switch between the last result and the menu (no screenshot, no new scan)
HOTKEY_TOGGLE = "f10"     # show/hide the menu
HOTKEY_SCREEN = "shift+f10"   # move the overlay to the next screen (remembered)
HOTKEY_LOOK = "ctrl+f10"  # open the look picker; while it is open: next look (remembered)
HOTKEY_PICK = ["ctrl+f%d" % n for n in range(1, 9)]   # while the look picker is open: look 1..8 at once
HOTKEY_NAV = {"up": "shift+up", "down": "shift+down", "left": "shift+left", "right": "shift+right"}   # while the menu, the history page or the look picker is open
SHOW_INTRO = True         # intro on startup
MONITOR = 0              # game monitor: 0 = automatic (window "Sea of Thieves", else primary monitor), 1/2/3 = fixed
OVERLAY_ON = "left"      # result position: "left"/"right" of the game monitor, or "game" = on it
OVERLAY_SECONDS = 20     # how long a message stays on screen (a result stays until it is closed)
MIN_INLIERS = 25         # number of matching image features a sure match needs
MIN_RATIO = 4.0          # ... and how many times more than the second-best island
RETRIES = 2              # extra captures if the first one is not conclusive
SAVE_DEBUG = False       # True: save every screenshot to debug/ (uncertain ones are always saved)
LANGUAGE = "auto"        # interface language: "auto" = Windows language, otherwise e.g. "de", "en", "fr"
UPDATE_CHECK = True      # True: on startup (EXE only) check for a new version and install it
UPDATE_REPO = "Flugzahn/SoT-Map-Analyzer"   # repo with the releases, e.g. "Flugzahn/SoT-Map-Analyzer" (empty = off)
UPDATE_HOST = "https://github.com"   # or another server with a compatible release API (/api/v1, https://...)

APP_NAME = "SoT-Map-Analyzer"
APP_VERSION = "3.4.1"   # increase with every release, the tag is then v3.0.1 etc.
FROZEN = bool(getattr(sys, "frozen", False))
BASE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else (sys.argv[0] or __file__)))
RES_DIR = getattr(sys, "_MEIPASS", BASE)               # bundled files (the _internal folder next to the EXE)
INSTALL_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_NAME)
DATA_DIR = INSTALL_DIR if FROZEN else BASE
REF_DIR = os.environ.get("SOT_REFS") or os.path.join(DATA_DIR, "refs")
CACHE = os.path.join(DATA_DIR, "features_v2.npz")
BUNDLED = os.path.join(RES_DIR, "features_v2.npz")
DEBUG_DIR = os.path.join(DATA_DIR, "debug")
LOG_FILE = os.path.join(DATA_DIR, "log.txt")
LANG_FILE = os.path.join(RES_DIR, "lang.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")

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
    "footer": "F9 new scan   F10 menu",
    "world_map": "WORLD MAP",
    "subtitle": "SEA OF THIEVES  //  MAP SCANNER",
    "loading": "LOADING ISLAND DATA",
    "hotkeys_splash": "F9 = SCAN MAP   F10 = MENU",
    "islands_ready": "{n} ISLANDS READY",
    "no_island_data": "NO ISLAND DATA FOUND",
    "ready": "READY",
    "hotkeys_msg": "F9 = scan map   F10 = menu",
    "update_installing": "UPDATE {v} IS BEING INSTALLED",
    "update_restart": "The analyzer will restart in a moment.",
    "error": "ERROR",
    "error_log": "ERROR - SEE LOG.TXT",
    "no_maps": "NO ISLAND MAPS",
    "no_maps_sub": "Island data missing - download failed.",
    "no_map_found": "NO MAP DETECTED",
    "no_map_sub": "Hold up the map and press F9 again.\nScanned: monitor {w}x{h} at {x}/{y}",
    "msg_running_install": "The Map Analyzer is already running in the background (F9 = scan map).\n\nTo update, quit it first (right-click its icon next to the clock, then Quit) and start the new EXE again.",
    "msg_running": "The Map Analyzer is already running in the background.\n\nF9 = scan map\nF10 = menu",
    "msg_install_failed": "Installation failed:\n{e}",
    "load_failed": "Loading failed",
    "msg_crashed": "The Map Analyzer has crashed.\nDetails are in:\n{log}",
    "screen_title": "DISPLAY SCREEN",
    "screen_auto": "Automatic: next to the game",
    "screen_n": "Screen {n} of {total}",
    "screen_game": "On the game screen",
    "screen_hint": "Shift+F10 = next screen",
    "no_scan_yet": "NO SCAN YET",
    "no_scan_sub": "Hold up a map and press F9.",
    "tray_ready": "ready",
    "tray_loading": "loading",
    "menu_history": "Show or hide the menu\tF10",
    "menu_screen": "Change display screen\tShift+F10",
    "menu_notify": "Notifications",
    "menu_quit": "Quit",
    "notify_ready": "Running in the background. Press F9 to scan a map, F10 for the menu.",
    "notify_quit": "The Map Analyzer has been closed.",
    "notify_updated": "Updated to {v} and running in the background.",
    "notify_running": "Already running in the background. F9 = scan map, F10 = menu",
    "tray_closed": "closed",
    "menu_uninstall": "Uninstall...",
    "uninstall_confirm": "Remove SoT Map Analyzer from this PC?\nThe program, its settings and its shortcuts will be deleted.",
    "uninstall_done": "SoT Map Analyzer has been removed.",
    "uninstall_failed": "Not everything could be removed. Please delete this folder yourself:\n{path}",
    "uninstall_busy": "An update is being installed. Please try again in a moment.",
    "uninstall_source": "Nothing to uninstall: the tool is running from source.",
    "menu_last": "Show last result\tCtrl+F9",
    "menu_look": "Skin",
    "menu_sounds": "Sounds",
    "look_title": "SKIN",
    "look_hint": "Ctrl+F10 = choose a skin",
    "picker_title": "CHOOSE SKIN",
    "picker_hint": "Click or {keys} = choose   F10 = close",
    "picker_next": "{combo} = next",
    "picker_active": "ACTIVE",
    "status_game": "game",
    "menu_collect": "Collect screenshots",
    "menu_collect_open": "Open screenshot folder",
    "status_collect": "Collecting",
    "notify_collect": "Collecting screenshots is on.",
    "notify_collect_full": "Collecting screenshots stopped: 300 images or 1 GB reached.",
    "notify_collect_error": "Collecting screenshots stopped: the folder could not be written.",
    "status_auto": "auto",
    "status_off": "off",
    "status_on": "on",
    "status_sound": "Sound",
    "status_screen": "Display screen",
    "status_look": "Skin",
    "key_close": "close",
    "key_last": "last result",
    "key_scan": "scan",
    "menu_title": "MENU",
    "item_history": "Show history",
    "item_skin": "Skin",
    "item_screen": "Change display screen",
    "item_move": "Move overlay",
    "move_title": "MOVE OVERLAY",
    "move_go": "Move",
    "move_save": "Save position",
    "move_cancel": "Cancel",
    "move_reset": "Reset position",
    "move_default": "default",
    "move_custom": "custom",
    "move_on": "moving",
    "nav_move": "move",
    "nav_done": "done",
    "item_sounds": "Sounds",
    "nav_select": "select",
    "nav_open": "open",
    "nav_back": "back",
    "hist_title": "HISTORY",
    "hist_count": "{n} OF {max} ISLANDS",
    "hist_length": "{d} SQUARES",
    "hist_empty": "NO ISLANDS YET",
    "hist_empty_sub": "Scan a map with F9 to add its island.",
    "hist_sort": "Sort",
    "sort_old": "oldest first",
    "sort_new": "newest first",
    "sort_route": "fastest route",
    "hist_clear": "Clear history",
    "hist_clear_ask": "Clear {n} islands? Press again",
    "hist_clear_ask2": "Really clear? Press once more",
    "note_full": "HISTORY FULL ({n})  ·  NOT ADDED",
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


LANGUAGE_CODE = "en"           # language of the texts, written into the collection index


def load_language(lang=None):
    """Sets STRINGS to the requested language, missing entries stay English."""
    STRINGS.clear()
    STRINGS.update(EN)
    global LANGUAGE_CODE
    code = (lang or (detect_language() if LANGUAGE == "auto" else LANGUAGE)).lower()
    LANGUAGE_CODE = code
    if code == "en":
        return code
    try:
        with open(LANG_FILE, encoding="utf-8") as f:
            table = json.load(f).get(code) or {}
        STRINGS.update({k: v for k, v in table.items() if k in EN and isinstance(v, str)})
        if not table:
            LANGUAGE_CODE = "en"                       # unknown language: the texts stay English
    except Exception as e:
        LANGUAGE_CODE = "en"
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


# --- Collecting screenshots (tray switch, off by default) ---------------------------
# Each F9 screenshot is also kept as PNG with one line in index.csv. Nothing leaves the PC.
# The folder is in the user's Pictures, outside the program folder: uninstalling removes the
# program and its settings, not pictures the user chose to collect.
COLLECT_FOLDER_NAME = "SoT Map Analyzer"
COLLECT_MAX_FILES = 300
COLLECT_MAX_BYTES = 1 << 30
COLLECT_FIELDS = ["time", "file", "island", "result", "width", "height", "language"]


def known_folder(guid_text):
    """A Windows known folder (SHGetKnownFolderPath), or None."""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes as w
        guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid_text).bytes_le)
        path = ctypes.c_wchar_p()
        sh = ctypes.WinDLL("shell32")
        sh.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, w.DWORD, w.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
        try:
            if sh.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) != 0:
                return None
            return path.value
        finally:
            if path:
                ctypes.windll.ole32.CoTaskMemFree(path)
    except Exception:
        return None


def collect_dir():
    """Pictures\\SoT Map Analyzer (Pictures as Windows knows it, also when moved to OneDrive)."""
    pictures = known_folder("33E28130-4E1E-4676-835A-98395C3BC3BB") or os.path.join(os.path.expanduser("~"), "Pictures")
    return os.path.join(pictures, COLLECT_FOLDER_NAME)


def collect_usage(folder):
    """(number of collected PNGs, their total size in bytes)."""
    n = size = 0
    try:
        for name in os.listdir(folder):
            if name.lower().endswith(".png"):
                n += 1
                size += os.path.getsize(os.path.join(folder, name))
    except OSError:
        pass
    return n, size


def collect_shot(img, res, sure, folder=None, when=None):
    """Keeps one screenshot. Returns "ok", "full" (written, limit now reached, or no room left)
    or raises on a write error. The caller switches collecting off for anything but "ok"."""
    folder = folder or collect_dir()
    os.makedirs(folder, exist_ok=True)
    n, size = collect_usage(folder)
    if n >= COLLECT_MAX_FILES or size >= COLLECT_MAX_BYTES:
        return "full"
    when = when or time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(when)) + "-%03d" % int((when % 1) * 1000)
    name = "scan-%s.png" % stamp
    ok, data = cv2.imencode(".png", img)
    if not ok:
        raise IOError("PNG encoding failed")
    data.tofile(os.path.join(folder, name))
    island = res[0][1] if res and res[0][0] >= 8 else ""
    result = "sure" if sure and island else ("unsure" if island else "none")
    index = os.path.join(folder, "index.csv")
    new = not os.path.exists(index)
    with open(index, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(COLLECT_FIELDS)
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(when)), name, island, result,
                    img.shape[1], img.shape[0], LANGUAGE_CODE])
    n, size = n + 1, size + len(data)
    return "full" if n >= COLLECT_MAX_FILES or size >= COLLECT_MAX_BYTES else "ok"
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
MENU_PAGE_H = 341            # menu page (also "Move overlay"), the same for any number of rows
HIST_W, HIST_H = OW, 624     # history page, the same for any number of islands
CELL = 9


def _short(text, n):
    """Cuts text to n characters, marking the cut with a dot."""
    return text if len(text) <= n else text[:n - 1].rstrip() + "."


def _sized(text, px, sizes):
    """(size, text) for Consolas in px pixels: the largest size that fits, shortened if none does."""
    for pt in sizes:
        if len(text) * 0.875 * pt <= px:                  # at most 7 px per character at 8 pt
            return pt, text
    return sizes[-1], _short(text, max(1, int(px / (0.875 * sizes[-1]))))


def _ell(k):
    k = max(3, int(k) | 1)
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))


def _tk_leaves_unlayered(window):
    """True if Tk will never make this window layered: no transparent colour and alpha 1."""
    try:
        return not window.attributes("-transparentcolor") and float(window.attributes("-alpha")) >= 1.0
    except Exception:
        return False


def frame_hwnd(window):
    """The outer frame window Tk puts around a toplevel once it is on screen, or 0 before that
    (then the parent of Tk's window is not a top-level window of its own)."""
    try:
        import ctypes
        u = ctypes.windll.user32
        inner = window.winfo_id()
        parent = u.GetParent(inner)
        if not parent or u.GetWindowLongW(parent, -16) & 0x40000000:          # WS_CHILD
            return 0
        return parent
    except Exception:
        return 0


def no_focus(window, click_through=True):
    """The window never takes focus from the game and lets clicks through
    (WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW).
    click_through=False (look picker): it takes clicks, still without ever activating."""
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = frame_hwnd(window)
        if not hwnd:
            # not on screen yet: Tk has not created the outer frame. The styles must never go to Tk's
            # inner child window: Windows never draws a layered child without attributes, and the
            # intro stayed invisible (only its empty frame was "visible"). Callers repeat this later.
            return
        ex = u.GetWindowLongW(hwnd, -20)
        style = ex | 0x80000 | 0x08000000 | 0x80
        style = style | 0x20 if click_through else style & ~0x20
        u.SetWindowLongW(hwnd, -20, style)
        if not ex & 0x80000 and _tk_leaves_unlayered(window):
            # Windows does not draw a layered window without attributes. Tk layers a window itself
            # when it has a transparent colour or alpha below 1 (and setting attributes before Tk
            # does breaks the colour key of shaped intros), so only the others get full opacity here.
            u.SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)                 # LWA_ALPHA
    except Exception:
        pass


def window_report(window):
    """Short state of a Tk window as Windows sees it, for the log (why an intro was not seen)."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        inner = window.winfo_id()
        hwnd = frame_hwnd(window) or inner
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        ex = u.GetWindowLongW(hwnd, -20)
        key, alpha, flags = wintypes.DWORD(), ctypes.c_ubyte(), wintypes.DWORD()
        layered = u.GetLayeredWindowAttributes(hwnd, ctypes.byref(key), ctypes.byref(alpha), ctypes.byref(flags))
        cloaked = ctypes.c_int(0)
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)   # DWMWA_CLOAKED
        except Exception:
            pass
        on_screen = bool(u.MonitorFromWindow(hwnd, 0))                               # MONITOR_DEFAULTTONULL
        inner_ex = u.GetWindowLongW(inner, -20) if inner != hwnd else 0
        inner_drawn = not inner_ex & 0x80000 or bool(
            u.GetLayeredWindowAttributes(inner, ctypes.byref(wintypes.DWORD()), ctypes.byref(ctypes.c_ubyte()),
                                         ctypes.byref(wintypes.DWORD())))
        fg, pid, cls = foreground_info()
        fr = wintypes.RECT()
        if fg:
            u.GetWindowRect(fg, ctypes.byref(fr))
        return ("visible=%d iconic=%d on_screen=%d rect=%d,%d,%d,%d ex=0x%x attributes=%s alpha=%d cloaked=%d "
                "inner_ex=0x%x inner_drawn=%d front=%s%s %d,%d,%d,%d" % (
                    bool(u.IsWindowVisible(hwnd)), bool(u.IsIconic(hwnd)), on_screen, r.left, r.top, r.right,
                    r.bottom, ex, ("key" if flags.value & 1 else "") + ("alpha" if flags.value & 2 else "")
                    if layered else "none", alpha.value, cloaked.value, inner_ex, inner_drawn, cls or "-",
                    " (own)" if pid == os.getpid() else "", fr.left, fr.top, fr.right, fr.bottom))
    except Exception as e:
        return "no window state (%s)" % e


def foreground_info():
    """(window, process id, class name) of the foreground window, or (None, None, "")."""
    try:
        import ctypes
        u = ctypes.windll.user32
        fg = u.GetForegroundWindow()
        pid = ctypes.c_ulong(0)
        u.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(fg, buf, 64)
        return fg, pid.value, buf.value
    except Exception:
        return None, None, ""


def give_back_foreground(prev):
    """If a window of this process has taken the foreground, give it back to prev
    (Tk activates a window when it is shown for the first time). True if it did."""
    try:
        import ctypes
        u = ctypes.windll.user32
        fg = u.GetForegroundWindow()
        pid = ctypes.c_ulong(0)
        u.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if fg and prev and fg != prev and pid.value == os.getpid() and u.IsWindow(prev):
            return bool(u.SetForegroundWindow(prev))
    except Exception:
        pass
    return False


class Overlay:
    def __init__(self, tk, mon):
        self.tk = tk
        self.h = OH
        self.spot = (mon, "r")
        self.view = None          # "result", "menu", "history" or "message"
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
        no_focus(self.root)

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

    def show_scanning(self):
        """Classic shows nothing while a scan runs: the result appears when it is ready."""

    def show_message(self, head, sub, color=AMBER, ms=None, seconds=OVERLAY_SECONDS, kind=None):
        """kind: None, "none", "switch", "ready", "error" or "update" (used by other looks)."""
        self.view = "message"
        self._frame("" if ms is None else "%d ms" % ms, color)
        self.cv.create_text(OW // 2, OH // 2 - 14, text=head, fill=color, font=("Consolas", 18, "bold"))
        self.cv.create_text(OW // 2, OH // 2 + 26, text=sub, fill=WHITE, font=("Consolas", 10),
                            width=OW - 60, justify="center")
        self._show(seconds)

    def show_result(self, res, sure, ms, thumb, frames, seconds=OVERLAY_SECONDS, history=None, note=None):
        """history: not drawn, main() passes none. note: one short line in the header."""
        c = self.cv
        inl, name = res[0]
        second = res[1] if len(res) > 1 else (0, "-")
        color = CYAN if sure else AMBER
        grid, region = INFO.get(name, ("?", "?"))
        self.view = "result"
        self._frame("%d ms" % ms, color)
        if note:
            pt, text = _sized(note, 310, (9, 8))
            half = len(text) * 0.4375 * pt + 8
            c.create_rectangle(308 - half, 8, 308 + half, 27, outline="", fill=AMBER)
            c.create_text(308, 18, text=text, fill=BG, font=("Consolas", pt, "bold"))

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
        c.create_text(16, OH - 16, anchor="w", text=tr("footer"), fill=DIM, font=("Consolas", 8))

        # world map A-Z x 1-26
        gx, gy = 306, 62
        G = CELL * 26
        c.create_text(gx, 46, anchor="w", text=tr("world_map"), fill=DIM, font=("Consolas", 8))
        self._map_grid(gx, gy, CELL)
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

    def _map_grid(self, gx, gy, cell):
        c = self.cv
        G = cell * 26
        c.create_rectangle(gx, gy, gx + G, gy + G, outline=LINE, fill=PANEL)
        for k in range(1, 26):
            c.create_line(gx + k * cell, gy, gx + k * cell, gy + G, fill="#0f2a31")
            c.create_line(gx, gy + k * cell, gx + G, gy + k * cell, fill="#0f2a31")
        for k in (0, 5, 10, 15, 20, 25):
            c.create_text(gx + k * cell + cell // 2, gy + G + 9, text=chr(65 + k), fill=DIM, font=("Consolas", 7))
            c.create_text(gx - 9, gy + k * cell + cell // 2, text=str(k + 1), fill=DIM, font=("Consolas", 7))

    def show_menu(self, menu, seconds=None):
        """A menu page: title, items (three to six), keys and version, all from the dictionary menu_info() builds."""
        c = self.cv
        self.view = "menu"
        self._frame(_short(menu["title"], 24), CYAN, MENU_PAGE_H)
        x = 138
        c.create_text(x, 18, anchor="w", text=menu["version"], fill=DIM, font=("Consolas", 8))
        x += 7 * len(menu["version"]) + 14
        for label, value in menu["status"][3:4]:                  # look, screen and sound are menu items
            label = _short(label.upper(), 12)
            c.create_text(x, 18, anchor="w", text=label, fill=DIM, font=("Consolas", 8))
            c.create_text(x + 7 * len(label) + 6, 18, anchor="w", text=value, fill=CYAN,
                          font=("Consolas", 8, "bold"))
        items = menu["items"]
        pitch = min(54, 215 // max(1, len(items)))
        for i, it in enumerate(items):
            self._row(44 + i * pitch, pitch - 5, it, menu)
        self._key_line(menu["keys"], 279)
        c.create_line(12, MENU_PAGE_H - 40, OW - 12, MENU_PAGE_H - 40, fill=LINE)
        self._key_line(menu["nav"], MENU_PAGE_H - 20)
        self._show(seconds)

    def _row(self, y, h, it, menu):
        """One item of a menu page: label, its direct key, and the value on the right."""
        c = self.cv
        on = it["selected"]
        mid = y + h // 2
        self._plate(16, y, OW - 16, y + h, on)
        room = 350 if it["value"] is not None else 480
        if it["key"]:
            w = 8 * len(it["key"]) + 12
            c.create_rectangle(398 - w, mid - 10, 398, mid + 10, outline=BG if on else LINE, fill=CYAN if on else BG)
            c.create_text(398 - w / 2.0, mid, text=it["key"], fill=BG if on else DIM, font=("Consolas", 9))
            room = 350 - w
        elif it["id"] == "history" and menu.get("history"):       # one mark per place
            room = 250
            count, top = menu["history"]["count"], max(1, menu["history"]["max"])
            for k in range(top):
                x = 300 + k * 100 // top
                full = k < count
                c.create_rectangle(x, mid - 5, x + 100 // top - 4, mid + 5, outline=BG if on else CYAN if full else LINE,
                                   fill=(BG if on else CYAN) if full else "")
        pt, label = _sized(it["label"], room, (11, 10, 9))
        c.create_text(42, mid, anchor="w", text=label, fill=BG if on else WHITE, font=("Consolas", pt, "bold"))
        if it["value"] is not None:
            pt, value = _sized(it["value"], 128, (11, 10, 9))
            c.create_text(OW - 28, mid, anchor="e", text=value, fill=BG if on else CYAN, font=("Consolas", pt, "bold"))

    def _plate(self, x0, y0, x1, y1, on):
        """Background of something to choose; the chosen one is filled and marked with ">"."""
        self.cv.create_rectangle(x0, y0, x1, y1, outline=CYAN if on else LINE, fill=CYAN if on else PANEL)
        if on:
            self.cv.create_text(x0 + 9, (y0 + y1) // 2, anchor="w", text=">", fill=BG, font=("Consolas", 11, "bold"))

    def _key_line(self, pairs, y):
        """Keys with their labels on one line, spread over the width."""
        c = self.cv
        chars = sum(len(key) + len(label) for key, label in pairs)
        pt, step = next((p for p in ((9, 8), (8, 7)) if chars * p[1] + 34 * len(pairs) <= OW - 32), (8, 7))
        gap = (OW - 32 - chars * step - 18 * len(pairs)) // max(1, len(pairs) - 1)
        cut = max(0, -(gap - 8) * (len(pairs) - 1)) // (step * max(1, len(pairs))) + 1 if gap < 8 else 0
        x = 16
        for key, label in pairs:
            w = step * len(key) + 10
            label = _short(label, max(4, len(label) - cut)) if cut else label
            c.create_rectangle(x, y - 9, x + w, y + 9, outline=LINE, fill=PANEL)
            c.create_text(x + w / 2.0, y, text=key, fill=CYAN, font=("Consolas", pt, "bold"))
            c.create_text(x + w + 6, y, anchor="w", text=label, fill=WHITE, font=("Consolas", pt))
            x += w + 8 + step * len(label) + max(8, gap)

    def show_history(self, entries, seconds=None, menu=None):
        """History page: the islands in the order given as a route on the world map and as a list below it.
        menu: the dictionary of menu_info(); without its "history" only the map and the list are drawn."""
        c = self.cv
        self.view = "history"
        info = (menu or {}).get("history")
        entries = list(entries)[:HISTORY_MAX]
        ask = max([it.get("confirm") or 0 for it in info["actions"]] or [0]) if info else 0
        self._frame(tr("hist_title"), (CYAN, AMBER, RED)[ask], HIST_H)
        self._route(entries, 32, 46, 11)
        if info:
            self._side(info, 334, OW - 16)
        if entries:
            self._list(entries, 358)
        else:
            c.create_rectangle(16, 358, OW - 16, 573, outline=LINE, dash=(2, 3))
            if info:
                pt, text = _sized(info["empty"][0], OW - 64, (18, 16, 14))
                c.create_text(OW // 2, 446, text=text, fill=CYAN, font=("Consolas", pt, "bold"))
                c.create_text(OW // 2, 482, text=info["empty"][1], fill=WHITE, font=("Consolas", 10),
                              width=OW - 64, justify="center")
        if menu:
            c.create_line(12, HIST_H - 40, OW - 12, HIST_H - 40, fill=LINE)
            self._key_line(menu["nav"], HIST_H - 20)
        self._show(seconds)

    def _route(self, entries, gx, gy, cell):
        """World map with the islands as numbered squares, joined in list order. The first one is filled and has the
        cross lines of a result, the last one has a white frame."""
        c = self.cv
        G = cell * 26
        self._map_grid(gx, gy, cell)
        pts = []
        for i, e in enumerate(entries):
            sq = grid_cell(e["grid"])
            if sq:
                pts.append((gx + sq[0] * cell + cell // 2, gy + sq[1] * cell + cell // 2, e.get("n", i + 1)))
        if pts:
            x, y, _ = pts[0]
            c.create_line(x, gy, x, gy + G, fill=LINE, dash=(2, 3))
            c.create_line(gx, y, gx + G, y, fill=LINE, dash=(2, 3))
        for (x0, y0, _), (x1, y1, _) in zip(pts, pts[1:]):
            c.create_line(x0, y0, x1, y1, fill=CYAN, dash=(4, 3))
            d = max(1.0, ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
            if d >= 30:                                           # arrow head in the middle of the leg
                ux, uy = (x1 - x0) / d, (y1 - y0) / d
                mx, my = (x0 + x1) / 2.0 + 4 * ux, (y0 + y1) / 2.0 + 4 * uy
                c.create_polygon(mx, my, mx - 9 * ux - 4 * uy, my - 9 * uy + 4 * ux,
                                 mx - 9 * ux + 4 * uy, my - 9 * uy - 4 * ux, fill=CYAN, outline="")
        plates = self._plates([(x, y, 22 if n > 9 else 15) for x, y, n in pts], gx, gy, G)
        for (x, y, _), (px, py, _) in zip(pts, plates):
            c.create_line(x, y, px, py, fill=DIM)
        for i, (x, y, _) in reversed(list(enumerate(pts))):        # the start on top
            end = i in (0, len(pts) - 1)
            c.create_rectangle(x - 5, y - 5, x + 6, y + 6, outline=WHITE if end else CYAN,
                               fill=CYAN if i == 0 else PANEL if end else DIM)
        for i, ((_, _, n), (px, py, w)) in enumerate(zip(pts, plates)):
            first = i == 0
            c.create_rectangle(px - w // 2, py - 8, px + w // 2, py + 8, outline=WHITE if i == len(pts) - 1 else CYAN,
                               fill=CYAN if first else BG)
            c.create_text(px, py, text=str(n), fill=BG if first else WHITE, font=("Consolas", 9, "bold"))

    @staticmethod
    def _plates(spots, gx, gy, G):
        """Centres of the number plates (x, y, width): next to their square, on the map, on no square and no other plate,
        and off the route where there is room."""
        taken = [(x - 6, y - 6, x + 7, y + 7) for x, y, _ in spots]
        heads = [((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0) for p, q in zip(spots, spots[1:])]
        legs = [(p[0] + (q[0] - p[0]) * t / 12.0, p[1] + (q[1] - p[1]) * t / 12.0)
                for p, q in zip(spots, spots[1:]) for t in range(13)]
        out = []
        for x, y, w in spots:
            best = None
            for far in range(0, 80, 8):
                for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
                    px, py = x + dx * (w // 2 + 9 + far), y + dy * (17 + far)
                    box = (px - w // 2 - 1, py - 9, px + w // 2 + 1, py + 9)
                    if box[0] < gx or box[1] < gy or box[2] > gx + G or box[3] > gy + G:
                        continue
                    if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in taken):
                        continue
                    cost = far + 6 * sum(1 for lx, ly in legs if box[0] < lx < box[2] and box[1] < ly < box[3])
                    cost += 20 * sum(1 for hx, hy in heads if box[0] - 7 < hx < box[2] + 7 and box[1] - 7 < hy < box[3] + 7)
                    if best is None or cost < best[0]:
                        best = (cost, px, py, box)
            _, px, py, box = best or (0, x, y, (x, y, x, y))
            out.append((px, py, w))
            taken.append(box)
        return out

    def _side(self, info, x0, x1):
        """Beside the map: how full the history is, the length of the route, and the two actions."""
        c = self.cv
        pt, text = _sized(tr("hist_count", n=info["count"], max=info["max"]), x1 - x0, (11, 10, 9))
        c.create_text(x0, 56, anchor="w", text=text, fill=WHITE, font=("Consolas", pt, "bold"))
        step = (x1 - x0 + 2.0) / max(1, info["max"])
        for k in range(info["max"]):
            full = k < info["count"]
            c.create_rectangle(x0 + k * step, 72, x0 + (k + 1) * step - 3, 82, outline=CYAN if full else LINE,
                               fill=CYAN if full else PANEL)
        if info["length"] is not None:
            pt, text = _sized(tr("hist_length", d=int(round(info["length"]))), x1 - x0, (13, 12, 11, 10))
            c.create_text(x0, 104, anchor="w", text=text, fill=CYAN, font=("Consolas", pt, "bold"))
        for it in info["actions"]:
            if it["id"] == "sort":
                self._sort_box(it, info, x0, x1)
            else:
                self._clear_box(it, x0, x1)

    def _sort_box(self, it, info, x0, x1):
        c = self.cv
        on = it["selected"]
        c.create_rectangle(x0, 126, x1, 246, outline=CYAN if on else LINE, fill=BG)
        self._plate(x0, 126, x1, 154, on)
        pt, text = _sized(it["label"], x1 - x0 - 36, (11, 10, 9))
        c.create_text(x0 + 26, 140, anchor="w", text=text, fill=BG if on else WHITE, font=("Consolas", pt, "bold"))
        pt, text = _sized(it["value"] or info["sort_label"], x1 - x0 - 16, (12, 11, 10, 9, 8))
        c.create_text(x0 + 10, 178, anchor="w", text=text, fill=CYAN, font=("Consolas", pt, "bold"))
        for k, sort in enumerate(("old", "new", "route")):
            x = x0 + 9 + k * 66
            on = sort == info["sort"]
            col = BG if on else DIM
            c.create_rectangle(x, 204, x + 60, 238, outline=CYAN if on else LINE, fill=CYAN if on else PANEL)
            if sort == "route":                                   # squares joined by a line
                pts = ((x + 12, 227), (x + 24, 215), (x + 36, 226), (x + 48, 214))
                for p, q in zip(pts, pts[1:]):
                    c.create_line(p[0], p[1], q[0], q[1], fill=col)
                for px, py in pts:
                    c.create_rectangle(px - 3, py - 3, px + 4, py + 4, outline="", fill=col)
            else:                                                 # rising or falling steps
                for b in range(4):
                    tall = 4 + 4 * (b if sort == "old" else 3 - b)
                    c.create_rectangle(x + 14 + b * 9, 230 - tall, x + 20 + b * 9, 230, outline="", fill=col)

    def _clear_box(self, it, x0, x1):
        """A quiet button; the first question is amber, the second one red with a frame inside."""
        c = self.cv
        ask = it.get("confirm") or 0
        label = it["label"]
        if not ask:
            on = it["selected"]
            self._plate(x0, 260, x1, 332, on)
            c.create_text(x0 + 26, 296, anchor="w", text=label, fill=BG if on else WHITE, font=("Consolas", 11, "bold"),
                          width=x1 - x0 - 34)
            return
        color = AMBER if ask == 1 else RED
        c.create_rectangle(x0, 260, x1, 332, outline=color, fill=color)
        if ask == 2:
            c.create_rectangle(x0 + 3, 263, x1 - 3, 329, outline=WHITE, width=2)
        cut = label.find("? ") + 1                                # break after the question if both halves fit
        if cut and max(cut, len(label) - cut - 1) * 8 <= x1 - x0 - 16:
            label = label[:cut] + "\n" + label[cut + 1:]
        c.create_text((x0 + x1) // 2, 288, text=label, fill=BG, font=("Consolas", 9, "bold"), width=x1 - x0 - 16,
                      justify="center")
        for k in range(3):                                        # three presses, those made are filled
            x = (x0 + x1) // 2 - 57 + k * 40
            c.create_rectangle(x, 314, x + 34, 321, outline=BG, fill=BG if k < ask else color)

    def _list(self, entries, top):
        """Two columns of five places: name, below it square, region and time."""
        c = self.cv
        rows = (len(entries) + 1) // 2
        for k in range(10):
            x, y = 16 + 268 * (k // 5), top + 43 * (k % 5)
            c.create_rectangle(x, y, x + 260, y + 39, outline="#0f2a31", dash=(2, 3))
        for i, e in enumerate(entries):
            x, y = 16 + 268 * (i // rows), top + 43 * (i % rows)
            first, last = i == 0, i == len(entries) - 1
            c.create_rectangle(x, y, x + 260, y + 39, outline=LINE, fill=PANEL)
            c.create_rectangle(x, y, x + 26, y + 39, outline=WHITE if last and not first else CYAN if first else LINE,
                               fill=CYAN if first else BG)
            c.create_text(x + 13, y + 20, text=str(e.get("n", i + 1)), fill=BG if first else WHITE if last else CYAN,
                          font=("Consolas", 10, "bold"))
            pt, text = _sized(e["name"], 226, (10, 9))
            c.create_text(x + 33, y + 11, anchor="w", text=text, fill=WHITE, font=("Consolas", pt, "bold"))
            c.create_text(x + 33, y + 29, anchor="w", text=e["grid"], fill=CYAN, font=("Consolas", 9, "bold"))
            c.create_text(x + 80, y + 29, anchor="w", text=_short(e["region"], 18), fill=DIM, font=("Consolas", 8))
            c.create_text(x + 254, y + 29, anchor="e", text=e["time"], fill=DIM, font=("Consolas", 8))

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
        self._no_focus()                          # the window frame exists once shown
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
# Overlay position
# ----------------------------------------------------------------------------
# A position says which edges of the window are anchored ("ax": "l"/"r", "ay": "t"/"b") and how far
# they are from the same edges of the work area ("dx", "dy"), so that a wider look or a taller page
# grows away from the anchored edges.
POSITION_MAX = 100000     # larger distances in the settings are not believed
MOVE_STEPS = ((0, 4), (1, 8), (9, 16), (21, 32))     # (from this repeat of the held key on, pixels per step)
SCREEN_KEYS = frozenset(str(n) for n in range(1, 100))


def overlay_xy(area, w, h, pos):
    """Top left corner of a w x h window at this position, kept inside the area."""
    x = area["left"] + (pos["dx"] if pos["ax"] == "l" else area["width"] - w - pos["dx"])
    y = area["top"] + (pos["dy"] if pos["ay"] == "t" else area["height"] - h - pos["dy"])
    return kept_inside(area, (x, y, w, h))[:2]


def kept_inside(area, rect):
    """rect (x, y, w, h) moved into the area."""
    x, y, w, h = rect
    return (max(area["left"], min(x, area["left"] + area["width"] - w)),
            max(area["top"], min(y, area["top"] + area["height"] - h)), w, h)


def move_step(repeats):
    """Pixels one step moves the overlay; repeats: how often the held key has repeated so far."""
    return [px for start, px in MOVE_STEPS if repeats >= start][-1]


def moved(area, rect, key, px):
    """rect (x, y, w, h) px further in the direction of the arrow key, kept inside the area."""
    dx, dy = {"left": (-px, 0), "right": (px, 0), "up": (0, -px), "down": (0, px)}[key]
    return kept_inside(area, (rect[0] + dx, rect[1] + dy) + tuple(rect[2:]))


def position_of(area, rect):
    """The position of a window (x, y, w, h), anchored at the edges its center is closer to."""
    x, y, w, h = rect
    left, top = x - area["left"], y - area["top"]
    right, bottom = area["width"] - w - left, area["height"] - h - top
    ax, ay = "r" if left > right else "l", "b" if top > bottom else "t"
    return {"ax": ax, "ay": ay, "dx": max(0, right if ax == "r" else left), "dy": max(0, bottom if ay == "b" else top)}


def clean_positions(value):
    """The usable part of "positions" in the settings: {"<screen number>": position}."""
    found = {}
    for key, pos in value.items() if isinstance(value, dict) else ():
        if not (isinstance(key, str) and key in SCREEN_KEYS and isinstance(pos, dict)):
            continue
        if pos.get("ax") not in ("l", "r") or pos.get("ay") not in ("t", "b"):
            continue
        dist = [pos.get("dx"), pos.get("dy")]
        if all(isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= POSITION_MAX for d in dist):
            found[key] = {"ax": pos["ax"], "ay": pos["ay"], "dx": dist[0], "dy": dist[1]}
    return found


def screen_number(mons, mon):
    """Number of the screen counted from the left (from 1, as Shift+F10 counts), None if it is not there."""
    ordered = screens_left_to_right(mons)
    return ordered.index(mon) + 1 if mon in ordered else None


# ----------------------------------------------------------------------------
# Hotkeys
# ----------------------------------------------------------------------------
class HotkeyWatcher:
    """Turns the raw key events of keyboard.hook into hotkey actions.

    keyboard.add_hotkey is not used: with trigger_on_release it looks the hotkey up in the set of
    pressed keys after the released key has already left that set, so it never fires (keyboard 0.13.5),
    and on press it fires again with every auto-repeat of a held key. Here each hotkey fires once per
    press, on the press itself; holding the key does nothing more until it is released. The modifiers
    must match exactly (F9 does not fire while Ctrl or Shift is held, Ctrl+F9 not with Shift as well);
    other keys held at the same time (sailing with W) do not matter. No key is taken from the game.
    """
    STALE = 1.5       # a key "held" this long without an auto-repeat has lost its release event
    TRUST = 0.5       # a modifier event this recent decides; older or unseen, the system state decides
    MODIFIERS = ("ctrl", "shift", "alt", "windows")

    def __init__(self, bindings, scan_codes, modifier_down=None, now=time.time):
        # bindings: {"f9": action, "ctrl+f9": action, ...}
        # scan_codes(name): the scan codes of a key name ("ctrl" -> left and right Ctrl)
        # modifier_down(name): True/False from the system (Windows), None if it cannot tell
        self.now = now
        self.modifier_down = modifier_down
        self.mods = {m: set(scan_codes(m)) for m in self.MODIFIERS}
        self.keys = {}                    # scan code -> main key name
        self.bindings = {}                # (frozenset of modifiers, main key) -> action
        for combo, action in bindings.items():
            parts = combo.split("+")
            for sc in scan_codes(parts[-1]):
                self.keys[sc] = parts[-1]
            self.bindings[(frozenset(parts[:-1]), parts[-1])] = action
        # (scan code, name) -> time of its last down event; left and right Ctrl share a scan code
        # and differ only by name, so releasing one must not drop the other
        self.held = {}
        self.seen = {}                    # modifier -> time of its last event (down or up)
        self.repeat = None                # action whose held key the last event repeated, None for any other event

    def feed(self, down, scan_code, name=None, t=None):
        """One key event (t: when it happened). Returns the action of the hotkey this press
        completes, or None."""
        t = self.now() if t is None else t
        self.repeat = None
        ident = (scan_code, name)
        for mod, codes in self.mods.items():
            if scan_code in codes:
                self.seen[mod] = t
        if not down:
            self.held.pop(ident, None)
            return None
        last = self.held.get(ident)
        self.held[ident] = t
        key = self.keys.get(scan_code)
        if key is None or (last is not None and t - last < self.STALE):
            if key is not None:
                self.repeat = self._repeated(key, t)
            return None                   # not one of ours, or auto-repeat of a held key
        mods = set()
        for mod, codes in self.mods.items():
            tracked = any(sc in codes for sc, _ in self.held)
            if self.modifier_down is not None and t - self.seen.get(mod, -1e9) > self.TRUST:
                # no recent event: a release may have been lost (lock screen), or the key was
                # already held when the hotkeys were registered; ask the system
                state = self.modifier_down(mod)
                if state is not None:
                    if not state:
                        for k in [k for k in self.held if k[0] in codes]:
                            del self.held[k]
                    tracked = bool(state)
            if tracked:
                mods.add(mod)
        return self.bindings.get((frozenset(mods), key))

    def _repeated(self, key, t):
        """The action of a held key that repeats. Only reads: held and seen stay as the presses left them."""
        ask = self.modifier_down or (lambda mod: None)
        tracked = {mod: any(sc in codes for sc, _ in self.held) for mod, codes in self.mods.items()}
        system = {mod: ask(mod) for mod in self.mods}
        state = {mod: tracked[mod] if system[mod] is None else bool(system[mod]) for mod in self.mods}
        mods = frozenset(mod for mod in self.mods
                         if (state if t - self.seen.get(mod, -1e9) > self.TRUST else tracked)[mod])
        action = self.bindings.get((mods, key))
        if action is None:
            # Windows may send Shift up and down around each repeat of an arrow key (Num Lock): the
            # event just seen then says "up" and the system decides, for all modifiers
            action = self.bindings.get((frozenset(mod for mod in self.mods if state[mod]), key))
        return action


def key_scan_codes(keyboard):
    """scan_codes(name) for HotkeyWatcher from the keyboard library, both sides of a modifier."""
    names = {"ctrl": ("ctrl", "left ctrl", "right ctrl"),
             "shift": ("shift", "left shift", "right shift"),
             "alt": ("alt", "left alt", "right alt", "alt gr"),
             "windows": ("left windows", "right windows", "windows")}

    def scan_codes(name):
        out = set()
        for n in names.get(name, (name,)):
            try:
                out.update(keyboard.key_to_scan_codes(n, False))
            except Exception:
                pass
        return out
    return scan_codes


def modifier_down(name):
    """Whether Windows reports the modifier as down (GetAsyncKeyState); None elsewhere."""
    vks = {"ctrl": (0x11,), "shift": (0x10,), "alt": (0x12,), "windows": (0x5B, 0x5C)}[name]
    try:
        import ctypes
        u = ctypes.windll.user32
        return any(u.GetAsyncKeyState(vk) & 0x8000 for vk in vks)
    except Exception:
        return None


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
        no_focus(w)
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
        if t < 30:
            no_focus(self.win)                    # the real window frame only exists once the intro is shown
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
# Looks: Classic (the classes above) and the looks in the skins package
# ----------------------------------------------------------------------------
class SoundGate:
    """The `sound` object all look classes share. It forwards play() to the Sound of the
    active look while sounds are switched on. Classic has no Sound and stays silent."""

    def __init__(self, on=False):
        self.on = on
        self.target = None
        self.silent = False       # True while a view is rebuilt: no sound for that
        self.swap = {}            # name -> name, e.g. a result shown again plays "open"

    def __bool__(self):
        return True

    def play(self, name):
        if not self.on or self.silent or self.target is None:
            return
        try:
            self.target.play(self.swap.get(name, name))
        except Exception as e:
            log("Sound %s not played: %s" % (name, e))


def parse_geometry(g, old=None):
    """(x, y, w, h) from a geometry string as this program writes it ("WxH+X+Y", X and Y may be
    negative as "+-5"; "+X+Y" keeps the size of old). None if it cannot be read."""
    try:
        size, _, pos = g.partition("+")
        x, y = [int(v) for v in pos.split("+")]
        w, h = [int(v) for v in size.split("x")] if size else old[2:]
        return x, y, int(w), int(h)
    except Exception:
        return None


def look_window_class(tk, app):
    """A look creates its overlay window with tk.Tk(). Here that is a Toplevel of the one
    hidden app root, so a look can be replaced while the program runs. The window
    remembers its pending after() jobs and cancels them when it is thrown away, so that
    no callback fires into destroyed widgets."""

    class LookWindow(tk.Toplevel):
        def __init__(self, *a, **kw):
            tk.Toplevel.__init__(self, app)
            self._jobs = set()
            self.placed = None            # (x, y, w, h) last set with geometry()
            self.on_geometry = None       # called with it (the look picker docks to the overlay)
            self.remap = None             # (x, y, w, h) a look asks for -> where the window goes (saved position)

        def geometry(self, *a):
            rect = parse_geometry(a[0], self.placed) if a and a[0] else None
            if rect is not None and self.remap:
                try:
                    rect = tuple(self.remap(*rect))
                    a = ("%dx%d+%d+%d" % (rect[2], rect[3], rect[0], rect[1]),)
                except Exception:
                    log(traceback.format_exc())
            result = tk.Toplevel.geometry(self, *a)
            if rect is not None:
                self.placed = rect
                if self.on_geometry:
                    try:
                        self.on_geometry(self.placed)
                    except Exception:
                        log(traceback.format_exc())
            return result

        def after(self, ms, func=None, *args):
            if func is None:
                return tk.Toplevel.after(self, ms)
            box = []

            def run(*a):
                if box:
                    self._jobs.discard(box[0])
                return func(*a)
            job = tk.Toplevel.after(self, ms, run, *args)
            box.append(job)
            self._jobs.add(job)
            return job

        def after_cancel(self, job):
            self._jobs.discard(job)
            tk.Toplevel.after_cancel(self, job)

        def dispose(self):
            for job in list(self._jobs):
                try:
                    tk.Toplevel.after_cancel(self, job)
                except Exception:
                    pass
            self._jobs.clear()
            try:
                self.destroy()
            except Exception:
                pass

    return LookWindow


class LookTk(object):
    """The tkinter module as a look sees it: Tk() gives a LookWindow, the rest is tkinter."""

    def __init__(self, tk, window_class):
        self._tk = tk
        self.Tk = window_class

    def __getattr__(self, name):
        return getattr(self._tk, name)


class _ThisModule(object):
    """This module as the `sma` argument of a look, also when it was loaded without being
    registered in sys.modules. Reads the current module globals."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name)


PAGES = ("show_menu", "show_history")     # the views the arrow keys work on


class Looks:
    """What main() talks to instead of a bare Overlay: the overlay of the active look.
    It switches looks without a restart. If a look fails while it is built or used, the
    program logs it and uses Classic for the rest of the session."""

    def __init__(self, tk, app, key, gate, mon, volume=None):
        import skins
        from skins.sound import DEFAULT_VOLUME
        self.skins = skins
        self.app, self.gate = app, gate
        self.volume = DEFAULT_VOLUME if volume is None else volume
        self.tk = tk
        self.look_tk = LookTk(tk, look_window_class(tk, app))
        self.classes = {}             # key -> (Overlay, Splash, Sound)
        self.sounds = {}              # key -> Sound instance (only while sounds are on)
        self.failed = set()
        self.ov = None
        self.key = skins.FALLBACK
        self.spot = (mon, "r")
        self.pos = None               # saved position on that screen, None: the corner the look chooses
        self.area = work_area(mon)    # what positions refer to
        self.last = None              # last show_* call that can be shown again: (name, args, kwargs)
        self.intro = None             # running Splash and its end callback
        self.on_fallback = None       # called with the fallback's key after a look failed (look picker mark)
        self.on_geometry = None       # called with (x, y, w, h) when the overlay window moves or changes size
        self.on_drag = None           # called with ("press"/"move"/"release", x, y) of the mouse on the page "move"
        if key not in skins.KEYS:
            log("Unknown look %r, using %s" % (key, skins.title(skins.FALLBACK)))
            key = skins.FALLBACK
        self._build(key)

    # --- state main() reads ---------------------------------------------------
    @property
    def visible(self):
        return bool(getattr(self.ov, "visible", False))

    @property
    def view(self):
        return getattr(self.ov, "view", None)

    @property
    def root(self):
        return self.ov.root

    def rect(self):
        """(x, y, w, h) of the overlay window as last placed, None if unknown."""
        return getattr(getattr(self.ov, "root", None), "placed", None)

    def _geometry(self, rect):
        if self.on_geometry and rect:
            self.on_geometry(rect)

    def _report(self, window):
        # only the active look's window moves the look picker
        if hasattr(window.root, "on_geometry"):
            window.root.on_geometry = lambda rect: self._geometry(rect) if self.ov is window else None
            window.root.remap = self._remap

    def _remap(self, x, y, w, h):
        # the one place where a saved position moves the window of a look
        return (overlay_xy(self.area, w, h, self.pos) if self.pos else (x, y)) + (w, h)

    def _clicks(self):
        """Only the page "Move overlay" takes clicks (to be dragged, still without ever activating). After
        every other view and after hiding they go through, whatever the look itself sets."""
        name, a, kw = self.last or (None, (), {})
        menu = (a[0] if a else kw.get("menu")) if name == "show_menu" else None
        drag = self.visible and self.view == "menu" and bool(menu) and menu.get("page") == "move"
        window, win = self.ov, getattr(self.ov, "root", None)
        if win is None:
            return
        if drag and not getattr(win, "drag_bound", False):
            win.drag_bound = True
            for phase, event in (("press", "<ButtonPress-1>"), ("move", "<B1-Motion>"),
                                 ("release", "<ButtonRelease-1>")):
                win.bind(event, lambda e, phase=phase: self._drag(window, phase, e))
        no_focus(win, click_through=not drag)

    def _drag(self, window, phase, e):
        if self.on_drag and window is self.ov:
            self.on_drag(phase, e.x_root, e.y_root)

    # --- building and replacing ------------------------------------------------
    def _load(self, key):
        if key not in self.classes:
            classes = self.skins.load(key, _ThisModule())
            for c in classes[:2]:
                c.sound = self.gate
            self.classes[key] = classes
        return self.classes[key]

    def _build(self, key):
        try:
            Ov = self._load(key)[0]
            ov = Ov(self.look_tk, self.spot[0])
            self._report(ov)
            ov.place(*self.spot)
        except Exception:
            if key == self.skins.FALLBACK:
                raise
            log("Look %s failed while starting, using %s for this session:\n%s"
                % (key, self.skins.title(self.skins.FALLBACK), traceback.format_exc()))
            self.failed.add(key)
            return self._build(self.skins.FALLBACK)
        self.ov, self.key = ov, key
        self._geometry(self.rect())              # placed before it was the window that shows
        self._attach_sound()
        log("Look: %s" % key)
        return key

    def _attach_sound(self):
        self.gate.target = None
        if not self.gate.on or self.key not in self.classes:
            return
        Snd = self.classes[self.key][2]
        if Snd is None:
            return
        if self.key not in self.sounds:
            try:
                self.sounds[self.key] = Snd({"sound": True, "volume": self.volume}, log)
            except Exception:
                log("Sounds of look %s not available:\n%s" % (self.key, traceback.format_exc()))
                self.sounds[self.key] = None
        self.gate.target = self.sounds[self.key]

    def set_sounds(self, on):
        self.gate.on = bool(on)
        self._attach_sound()

    def _replace(self, key, replay):
        visible, last, old = self.visible, self.last, self.ov
        self.gate.silent = True
        try:
            old.hide()
        except Exception:
            pass
        finally:
            self.gate.silent = False
        root = getattr(old, "root", None)
        if hasattr(root, "dispose"):
            root.dispose()
        elif root is not None:
            try:
                root.destroy()
            except Exception:
                pass
        active = self._build(key)
        if replay and visible and last:
            self.replay(last)
        return active

    def switch(self, key):
        """Builds the look `key` (unknown keys give the fallback, Classic). Returns the active key."""
        if key not in self.skins.KEYS:
            log("Unknown look %r, using %s" % (key, self.skins.title(self.skins.FALLBACK)))
            key = self.skins.FALLBACK
        self.failed.discard(key)                 # chosen again: give it another try
        return self._replace(key, replay=False)

    def fail(self, where):
        """The active look raised an exception: Classic for the rest of the session."""
        if self.key == self.skins.FALLBACK:
            return False
        log("Look %s failed (%s), using %s for this session" % (self.key, where, self.skins.title(self.skins.FALLBACK)))
        self.failed.add(self.key)
        self.end_intro()
        self._replace(self.skins.FALLBACK, replay=True)
        if self.on_fallback:
            self.on_fallback(self.key)
        return True

    def replay(self, last):
        """Shows a recorded view again, without its sound."""
        name, a, kw = last
        self.gate.silent = True
        try:
            self._call(name, *a, **kw)
            self._clicks()
            self.last = last                     # still the same view (see passing() in main)
        finally:
            self.gate.silent = False

    # --- the overlay interface ---------------------------------------------------
    def _call(self, name, *a, **kw):
        if name in ("show_message", "show_result") + PAGES:
            self.last = (name, a, kw)
        try:
            return getattr(self.ov, name)(*a, **kw)
        except Exception:
            log(traceback.format_exc())
            if not self.fail(name):
                raise
            return getattr(self.ov, name)(*a, **kw)

    def place(self, mon, side="r", pos=None):
        """pos: saved position on this screen; it wins over the corner the look chooses."""
        self.spot, self.pos, self.area = (mon, side), pos, work_area(mon)
        return self._call("place", mon, side)

    def hide(self):
        return self._shown(self._call("hide"))

    def _shown(self, result):
        self._clicks()
        return result

    def show_scanning(self):
        return self._shown(self._call("show_scanning"))

    def show_message(self, *a, **kw):
        return self._shown(self._call("show_message", *a, **kw))

    def show_result(self, *a, **kw):
        return self._shown(self._call("show_result", *a, **kw))

    def show_menu(self, *a, **kw):
        return self._shown(self._call("show_menu", *a, **kw))

    def show_history(self, *a, **kw):
        return self._shown(self._call("show_history", *a, **kw))

    def dispose(self):
        self.gate.silent = True
        try:
            self.ov.hide()
        except Exception:
            pass
        root = getattr(self.ov, "root", None)
        if hasattr(root, "dispose"):
            root.dispose()

    # --- intro -------------------------------------------------------------------
    def start_intro(self, mon, on_done):
        """Starts the intro of the active look. False if it could not start (no intro then)."""
        key, t0 = self.key, time.monotonic()

        def done():
            if self.intro is not None:
                self.intro = None
                log("Intro: finished (%s, %.1f s)" % (key, time.monotonic() - t0))
                on_done()
        try:
            Splash = self.classes[self.key][1]
            self.intro = (None, done)
            self.intro = (Splash(self.tk, self.app, mon, done), done)
            log("Intro: started (%s)" % key)
            # a look may set the window styles before Windows has created the outer frame;
            # repeat them during the first frames so every intro lets clicks through and never activates
            for ms in (0, 30, 100, 250, 600):
                self.app.after(ms, self._intro_no_focus, self.intro[0])
            # what Windows makes of the intro window, so that a start without a visible intro has a reason
            for ms in (400, 1500):
                self.app.after(ms, self._intro_report, self.intro[0], ms)
            return True
        except Exception:
            log("Intro of look %s failed:\n%s" % (self.key, traceback.format_exc()))
            log("Intro: not shown (%s, error above)" % key)
            self.intro = None
            return False

    def _intro_report(self, splash, ms):
        win = getattr(splash, "win", None)
        try:
            if win is None or not win.winfo_exists():
                log("Intro window after %d ms: already closed" % ms)
                return
        except Exception:
            return
        log("Intro window after %d ms: %s" % (ms, window_report(win)))

    def _intro_no_focus(self, splash):
        win = getattr(splash, "win", None)
        try:
            if win is not None and win.winfo_exists():
                no_focus(win)
        except Exception:
            pass

    def intro_running(self):
        return self.intro is not None

    def finish_intro(self, status):
        if self.intro is None:
            return
        try:
            self.intro[0].finish_loading(status)
        except Exception:
            log(traceback.format_exc())
            self.fail("intro")

    def end_intro(self):
        """Closes a running intro at once (after an error)."""
        if self.intro is None:
            return
        splash, done = self.intro
        try:
            splash.win.destroy()
        except Exception:
            pass
        done()

    def on_tk_error(self, exc, value, tb):
        """Tk callbacks (animation frames) that raise land here instead of on stderr. If the
        error comes from a look, the program continues with Classic."""
        log("".join(traceback.format_exception(exc, value, tb)))
        mods = []
        t = tb
        while t is not None:
            mods.append(t.tb_frame.f_globals.get("__name__", ""))
            t = t.tb_next
        if "skins." + self.key in mods:          # an old, replaced look does not count
            self.app.after(0, self.fail, "animation")


# ----------------------------------------------------------------------------
# Look picker (Ctrl+F10)
# ----------------------------------------------------------------------------
PICKER_SECONDS = 8            # closes this long after the last input (open, choice, click)
PICKER_OVERLAY_W = 600        # widest overlay of all looks (Spyglass, Cipher, Mono)
PICKER_OVERLAY_H = 656        # tallest overlay of all looks (Sea Chart history page)
OVERLAY_MARGIN = 24           # every look puts its overlay this far from the top and the screen edge


def work_area(mon):
    """The part of the monitor that the taskbar and docked bars leave free (same keys as mon).
    Without Windows, or if Windows cannot tell, the whole monitor."""
    try:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        u = ctypes.windll.user32
        u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        u.MonitorFromPoint.restype = wintypes.HANDLE
        pt = wintypes.POINT(mon["left"] + mon["width"] // 2, mon["top"] + mon["height"] // 2)
        h = u.MonitorFromPoint(pt, 2)                     # MONITOR_DEFAULTTONEAREST
        u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]   # HMONITOR is pointer-wide
        u.GetMonitorInfoW.restype = wintypes.BOOL
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if h and u.GetMonitorInfoW(h, ctypes.byref(mi)):
            r = mi.rcWork
            if r.right > r.left and r.bottom > r.top:
                return {"left": r.left, "top": r.top, "width": r.right - r.left, "height": r.bottom - r.top}
    except Exception:
        pass
    return dict(mon)


BRIDGE_KEY = "#ff00fe"         # transparent colour of the bridge window (Windows leaves it out and clicks go through)


class LookPicker:
    """All looks at once as a 4 x 2 grid that docks to the overlay window, each tile a small result
    in its own look, with its direct key and a mark on the active one. One click or one key chooses
    a look. The frame takes the colours and the title font of the active look. It stands BRIDGE px
    off the overlay, and two bridges with clamps cross that gap to the overlay's edge. The windows
    belong to the hidden app root, not to a look, so they survive every look switch, also the
    fallback to Classic.

    Unlike the overlay the grid takes clicks (it is the only window of the tool that does), but like
    every window of the tool it never activates: the game keeps the keyboard and the foreground.
    The bridges are a window of their own, click-through like the overlay, and the gap around them
    is its transparent colour: no click that belongs to the game ever lands on them.

    looks: [(key, title, preview, key_label)]; preview from skins.preview(), key_label "" if the
    look has no direct key. on_pick(key) runs on a click on a tile."""
    TILE_W, TILE_H, CARD_H, GAP, HEAD, FOOT = 150, 118, 88, 12, 40, 30
    HEAD2, FOOT2 = 56, 44         # two columns: title and "next" in two lines, the footer wraps
    EDGE = 8                      # room to the edge of the work area
    BRIDGE = 18                   # gap between the grid and the overlay, crossed by the two bridges
    GROW = (0.25, 0.5, 0.72, 0.88, 0.97, 1.0)     # opening out of the overlay's edge,
    GROW_STEP = 28                # one step every 28 ms: done after 140 ms

    def __init__(self, tk, app, looks, texts, on_pick=None, on_timeout=None):
        self.tk, self.looks, self.texts = tk, list(looks), texts
        self.previews = {k: pv for k, _, pv, _ in self.looks}
        self.on_pick, self.on_timeout = on_pick, on_timeout
        self.visible = False
        self.active = None
        self.spot = None
        self.work = None
        self.overlay = None           # (x, y, w, h) of the overlay window it docks to
        self.pos = None               # saved position of the overlay, None: in the corner
        self.attach = None            # where it sits: "l"/"r" beside the overlay, "b" below, "squeeze"
        self.box = None               # (x, y, w, h) on the screen
        self.tiles = {}               # key -> (x0, y0, x1, y1) of its tile
        self.bars = []                # where the bridges cross, along the edge facing the overlay
        self.job = None
        self.grow_jobs = []
        self.cols = min(4, len(self.looks))
        self.w, self.h = self._size(self.cols)
        self.root = tk.Toplevel(app)
        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        self.cv = tk.Canvas(r, width=self.w, height=self.h, bg=BG, highlightthickness=0)
        self.cv.pack()
        self.cv.bind("<Button-1>", self._click)
        r.withdraw()
        r.update_idletasks()
        # the bridges: their own window, click-through, transparent around the bars
        self.bridge = b = tk.Toplevel(app)
        b.overrideredirect(True)
        b.attributes("-topmost", True)
        try:
            b.attributes("-transparentcolor", BRIDGE_KEY)      # Windows only; set before Tk shows it
        except Exception:
            pass
        self.bcv = tk.Canvas(b, width=self.BRIDGE, height=self.h, bg=BRIDGE_KEY, highlightthickness=0)
        self.bcv.pack()
        # map it once while it is still all transparent colour, so Windows creates the outer frame and
        # it is click-through and never activates before the first bar is drawn
        b.update_idletasks()
        no_focus(b)
        b.withdraw()
        b.update_idletasks()

    # --- geometry --------------------------------------------------------------
    @classmethod
    def _bands(cls, cols):
        """Height of the title band and the footer: wider than two columns, both fit one line."""
        return (cls.HEAD, cls.FOOT) if cols > 2 else (cls.HEAD2, cls.FOOT2)

    @classmethod
    def _size_for(cls, n, cols):
        rows = (n + cols - 1) // cols
        head, foot = cls._bands(cols)
        return cols * cls.TILE_W + (cols + 1) * cls.GAP, head + rows * (cls.TILE_H + cls.GAP) + foot

    def _size(self, cols):
        return self._size_for(len(self.looks), cols)

    @classmethod
    def dock_width_needed(cls, n, form):
        """Narrowest work area that holds the form ("grid" 4 x 2, "tall" 2 x 4) beside the widest overlay."""
        return OVERLAY_MARGIN + PICKER_OVERLAY_W + cls.BRIDGE + cls._size_for(n, 4 if form == "grid" else 2)[0] + cls.EDGE

    @classmethod
    def dock_height_needed(cls, n):
        """Lowest work area that holds the 4 x 2 grid below the tallest overlay."""
        return OVERLAY_MARGIN + PICKER_OVERLAY_H + cls.BRIDGE + cls._size_for(n, 4)[1]

    def _tile_box(self, i):
        x = self.GAP + (i % self.cols) * (self.TILE_W + self.GAP)
        y = self._bands(self.cols)[0] + (i // self.cols) * (self.TILE_H + self.GAP)
        return x, y, x + self.TILE_W, y + self.TILE_H

    def tile_center(self, key):
        x0, y0, x1, y1 = self.tiles[key]
        return (x0 + x1) // 2, (y0 + y1) // 2

    @staticmethod
    def default_overlay(mon, side):
        x = mon["left"] + (mon["width"] - OW - OVERLAY_MARGIN if side == "r" else OVERLAY_MARGIN)
        return x, mon["top"] + OVERLAY_MARGIN, OW, OH

    def _box(self, cols, attach, rect, side, a):
        """Position of the picker with `cols` columns at `attach` of the overlay rect, kept inside the work area."""
        w, h = self._size(cols)
        ox, oy, ow, oh = rect
        g = self.BRIDGE
        if attach == "l":
            x, y = ox - g - w, oy
        elif attach == "r":
            x, y = ox + ow + g, oy
        else:                                   # below, flush with the overlay's outer edge, which never moves
            x, y = (ox + ow - w if side == "r" else ox), oy + oh + g
        if attach != "b":
            y = max(a["top"], min(y, a["top"] + a["height"] - h))
        return x, y, w, h

    def _fits(self, box, a):
        x, y, w, h = box
        return (a["left"] + self.EDGE <= x and x + w <= a["left"] + a["width"] - self.EDGE
                and a["top"] <= y and y + h <= a["top"] + a["height"])

    def place(self, mon, side="r", work=None, overlay=None, pos=None):
        """Docks to the overlay rect (x, y, w, h) on the overlay's screen: the grid beside it, top edges
        level, on the side towards the middle of the screen. The form is chosen for the widest and
        tallest overlay of all looks, so switching looks never changes it: it only follows the inner
        edge. Too narrow for the grid beside it: 2 x 4 beside it, then the grid below it, then both
        forms beside it on the other side (an overlay that was moved). Too small for any of these: the
        same for the actual overlay (its form may then change on a look switch); still too small: inside
        the work area at the far corner, and then it covers the overlay. pos: the overlay's saved position."""
        same_screen = self.spot is not None and self.spot[0] == mon
        self.spot = (mon, side)
        a = self.work = work or (self.work if same_screen and self.work else work_area(mon))
        rect = overlay or self.overlay or self.default_overlay(mon, side)
        self.overlay, self.pos = rect, pos
        ox, oy, ow, oh = rect
        outer = ox + ow if side == "r" else ox
        widest = (outer - PICKER_OVERLAY_W if side == "r" else outer, oy, PICKER_OVERLAY_W, PICKER_OVERLAY_H)
        if pos:
            widest = overlay_xy(a, PICKER_OVERLAY_W, PICKER_OVERLAY_H, pos) + widest[2:]
        beside, away = ("l", "r") if side == "r" else ("r", "l")
        n = len(self.looks)
        grid, tall = min(4, n), min(2, n)
        forms = ((grid, beside), (tall, beside), (grid, "b"), (grid, away), (tall, away))

        def fits(form, r):
            return self._fits(self._box(form[0], form[1], r, side, a), a)
        # first for the widest overlay (the form then survives every look switch), then for the actual one
        fitting = [f for f in forms if fits(f, widest) and fits(f, rect)] or [f for f in forms if fits(f, rect)]
        if fitting:
            cols, attach = fitting[0]
            box = self._box(cols, attach, rect, side, a)
        else:
            attach = "squeeze"
            cols = grid if self._size(grid)[0] <= a["width"] or self._size(tall)[1] > a["height"] else tall
            w, h = self._size(cols)
            x = a["left"] + max(0, min(self.EDGE, a["width"] - w)) if side == "r" else a["left"] + max(0, a["width"] - w - self.EDGE)
            box = (x, a["top"] + max(0, a["height"] - h), w, h)
        self.attach = attach
        if cols != self.cols:
            self.cols = cols
            self.w, self.h = self._size(cols)
            self.cv.config(width=self.w, height=self.h)
            if self.visible:
                self._draw()
        elif self.visible and box[2:] != (self.w, self.h):
            self._draw()
        self.box = box
        self._bars()
        if self.visible:
            self._stop_grow()
            self._set(box)
            self._draw_link()
            self._show_bridge()

    def follow(self, overlay, work=None, pos=None):
        """The overlay window moved or changed its size (look switch, other view, other screen), or the
        work area it was placed in changed."""
        if self.spot is not None and (overlay, work or self.work, pos) != (self.overlay, self.work, self.pos):
            self.place(self.spot[0], self.spot[1], work or self.work, overlay, pos)

    def _set(self, box):
        x, y, w, h = box
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def bridge_box(self):
        """(x, y, w, h) of the bridge window: exactly the gap between the grid and the overlay."""
        if self.attach not in ("l", "r", "b") or not self.box or not self.overlay:
            return None
        x, y, w, h = self.box
        ox, oy, ow, oh = self.overlay
        g = self.BRIDGE
        if self.attach == "l":
            return ox - g, y, g, h
        if self.attach == "r":
            return ox + ow, y, g, h
        return x, oy + oh, w, g

    def _bars(self):
        """Where the two bridges cross, measured along the grid's edge that faces the overlay: by the
        title band and by the footer, but always where the overlay is (a short screen hint pulls the
        lower one up; with very little shared edge both meet in the middle)."""
        if self.attach not in ("l", "r", "b") or not self.box or not self.overlay:
            self.bars = []
            return
        x, y, w, h = self.box
        ox, oy, ow, oh = self.overlay
        head, foot = self._bands(self.cols)
        if self.attach == "b":
            lo, hi = max(x, ox) - x + 24, min(x + w, ox + ow) - x - 24
            want = (lo + 16, hi - 16)
        else:
            lo, hi = max(y, oy) - y + 14, min(y + h, oy + oh) - y - 14
            want = (head // 2, h - foot // 2)
        if hi - lo < 24:
            mid = (lo + hi) // 2
            self.bars = [mid, mid]
            return
        self.bars = [max(lo, min(hi, v)) for v in want]

    def _show_bridge(self):
        box = self.bridge_box()
        if not box:
            self.bridge.withdraw()
            return
        x, y, w, h = box
        self.bcv.config(width=w, height=h)
        self._draw_bridge(w, h)
        self.bridge.geometry("%dx%d+%d+%d" % (w, h, x, y))
        no_focus(self.bridge)                     # click-through, never focused: before it shows (the frame
        self.bridge.deiconify()                   # exists since __init__) and again after, should Windows
        self.bridge.attributes("-topmost", True)  # have made a new one
        no_focus(self.bridge)

    def _grow(self):
        """Opens out of the bridges: the bridges stand at once, the grid's edge at them stays where it is."""
        x, y, w, h = self.box
        att = self.attach

        def frame(f):
            if att == "l":
                cw = max(1, int(w * f)); return x + w - cw, y, cw, h
            if att == "r":
                return x, y, max(1, int(w * f)), h
            return x, y, w, max(1, int(h * f))

        if att == "squeeze":
            self._set(self.box)
            return
        self._set(frame(self.GROW[0]))
        for i, f in enumerate(self.GROW[1:]):
            self.grow_jobs.append(self.root.after((i + 1) * self.GROW_STEP, self._grow_step, frame(f)))

    def _grow_step(self, box):
        try:
            self._set(box)
        except Exception:
            pass

    def _stop_grow(self):
        for j in self.grow_jobs:
            try:
                self.root.after_cancel(j)
            except Exception:
                pass
        self.grow_jobs = []

    # --- drawing ---------------------------------------------------------------
    def _pv(self):
        return self.previews.get(self.active) or {"bg": BG, "panel": PANEL, "line": LINE, "accent": CYAN,
                                                  "text": WHITE, "muted": DIM, "name_font": ("Consolas", "bold")}

    def _draw(self):
        c, t, pv = self.cv, self.texts, self._pv()
        c.delete("all")
        w, h = self.w, self.h
        acc = pv["accent"]
        c.create_rectangle(1, 1, w - 2, h - 2, outline=pv["line"], width=1, fill=pv["bg"], tags="frame")
        # corner marks on all four corners: the grid is a panel of its own, the bridges join it
        L = 18
        corners = {"tl": (2, 2, 1, 1), "tr": (w - 3, 2, -1, 1), "bl": (2, h - 3, 1, -1), "br": (w - 3, h - 3, -1, -1)}
        for name, (x, y, dx, dy) in corners.items():
            c.create_line(x, y, x + dx * L, y, fill=acc, width=2)
            c.create_line(x, y, x, y + dy * L, fill=acc, width=2)
        self._link(acc, pv)
        head, foot = self._bands(self.cols)
        tx, rx = 16, w - 16
        c.create_text(tx, 20, anchor="w", text=t.get("title", "SKIN"), fill=acc,
                      font=self._font(pv["name_font"], 11), tags="frame")
        if head == self.HEAD:
            c.create_text(rx, 20, anchor="e", text=t.get("next", ""), fill=pv.get("muted", DIM), font=("Consolas", 8))
        else:
            c.create_text(tx, 38, anchor="w", text=t.get("next", ""), fill=pv.get("muted", DIM), font=("Consolas", 8))
        c.create_line(12, head - 6, w - 12, head - 6, fill=pv["line"])
        self.tiles = {}
        for i, (key, title, tpv, label) in enumerate(self.looks):
            box = self._tile_box(i)
            self.tiles[key] = box
            self._tile(box, key, title, tpv, label, pv)
        c.create_line(12, h - foot, w - 12, h - foot, fill=pv["line"])
        c.create_text(tx, h - foot // 2, anchor="w", text=t.get("hint", ""), fill=pv.get("muted", DIM),
                      font=("Consolas", 8), width=rx - tx)

    def _link(self, acc, pv):
        """Where the bridges meet the grid: an accent line along its edge facing the overlay, from one
        bridge to the other, and the bridges' ends."""
        c, w, h = self.cv, self.w, self.h
        if len(self.bars) != 2:
            return
        a, b = self.bars
        if self.attach in ("l", "r"):
            x = w - 1 if self.attach == "l" else 1
            c.create_line(x, a, x, b, fill=acc, width=2, tags="link")
            for y in self.bars:
                c.create_rectangle(min(x, x + (-2 if self.attach == "l" else 2)), y - 4, max(x, x + (-2 if self.attach == "l" else 2)),
                                   y + 4, fill=pv["bg"], outline=pv["line"], tags="link")
                c.create_line(x - (2 if self.attach == "l" else 0), y, x + (0 if self.attach == "l" else 2), y,
                              fill=acc, width=2, tags="link")
        elif self.attach == "b":
            c.create_line(a, 1, b, 1, fill=acc, width=2, tags="link")

    def _draw_link(self):
        """Only the join again (after the overlay moved or changed its height), not the whole grid."""
        self.cv.delete("link")
        pv = self._pv()
        self._link(pv["accent"], pv)

    def _draw_bridge(self, w, h):
        """The two bridges across the gap, each with a clamp on the overlay's edge; the rest of the
        window is the transparent colour."""
        c, pv = self.bcv, self._pv()
        acc = pv["accent"]
        c.delete("all")
        for v in self.bars:
            if self.attach in ("l", "r"):
                c.create_rectangle(-2, v - 4, w + 1, v + 4, fill=pv["bg"], outline=pv["line"])
                c.create_line(0, v, w, v, fill=acc, width=2)
                cx = w - 2 if self.attach == "l" else 1         # the overlay's edge
                c.create_line(cx, v - 12, cx, v + 12, fill=acc, width=3)
            else:
                c.create_rectangle(v - 4, -2, v + 4, h + 1, fill=pv["bg"], outline=pv["line"])
                c.create_line(v, 0, v, h, fill=acc, width=2)
                c.create_line(v - 12, 1, v + 12, 1, fill=acc, width=3)
            if self.bars[0] == self.bars[1]:
                break

    def _font(self, pair, size):
        family, weight = pair
        return (family, size, weight) if weight else (family, size)

    def _card(self, x0, y0, x1, y1, title, pv, name_size=11, coord_size=20, grid=True):
        """A small result in the look's colours and fonts: name, coordinate, match bar, world map."""
        c = self.cv
        c.create_rectangle(x0, y0, x1, y1, fill=pv["bg"], outline=pv["line"])
        c.create_text(x0 + 8, y0 + 13, anchor="w", text=title, fill=pv["text"], font=self._font(pv["name_font"], name_size))
        c.create_text(x0 + 8, y0 + 13 + name_size + coord_size // 2 + 6, anchor="w", text="K-12", fill=pv["accent"],
                      font=self._font(pv["coord_font"], coord_size))
        by = y1 - 10
        c.create_rectangle(x0 + 8, by - 3, x0 + 64, by + 1, fill=pv["panel"], outline=pv["line"])
        c.create_rectangle(x0 + 8, by - 3, x0 + 48, by + 1, fill=pv["accent"], outline="")
        if not grid:
            return
        g, cell = 52, 2
        gx, gy = x1 - g - 8, y0 + (y1 - y0 - g) // 2 + 4
        c.create_rectangle(gx, gy, gx + g, gy + g, fill=pv["panel"], outline=pv["line"])
        for k in (13, 26, 39):
            c.create_line(gx + k, gy, gx + k, gy + g, fill=pv["line"])
            c.create_line(gx, gy + k, gx + g, gy + k, fill=pv["line"])
        cx, cy = gx + 10 * cell, gy + 11 * cell
        c.create_rectangle(cx, cy, cx + cell + 2, cy + cell + 2, fill=pv["accent"], outline="")
        if pv.get("ring"):
            c.create_oval(cx - 5, cy - 5, cx + 7, cy + 7, outline=pv["accent"], width=1)

    def _tile(self, box, key, title, pv, label, frame):
        c = self.cv
        x0, y0, x1, y1 = box
        on = key == self.active
        acc = frame["accent"]
        self._card(x0, y0, x1, y0 + self.CARD_H, title, pv, 10, 18)
        ly = y0 + self.CARD_H + (self.TILE_H - self.CARD_H) // 2
        c.create_rectangle(x0, y0 + self.CARD_H, x1, y1, fill=frame["panel"] if on else frame["bg"], outline="")
        if label:
            c.create_text(x0 + 6, ly, anchor="w", text=label, fill=acc if on else frame["text"],
                          font=("Consolas", 8, "bold"))
        if on:
            c.create_text(x1 - 6, ly, anchor="e", text=self.texts.get("active", "ACTIVE"), fill=acc,
                          font=("Consolas", 7, "bold"))
        c.create_rectangle(x0 - (2 if on else 0), y0 - (2 if on else 0), x1 + (2 if on else 0), y1 + (2 if on else 0),
                           outline=acc if on else frame["line"], width=2 if on else 1)

    # --- showing ---------------------------------------------------------------
    def show(self, mon, side, active, work=None, overlay=None, pos=None):
        self.active = active
        self.place(mon, side, work, overlay, pos)
        self._draw()
        self._show_bridge()                       # the bridges stand at once, the grid opens out of them
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.visible = True
        try:
            self._grow()
        except Exception:
            self._stop_grow()
            self._set(self.box)
        no_focus(self.root, click_through=False)      # the window frame exists once shown
        for ms in (30, 150):                          # and again, should Windows create it a moment later
            self.root.after(ms, self._styles)
        self.touch()

    def _styles(self):
        if self.visible:
            no_focus(self.root, click_through=False)
            if self.bridge_box():
                no_focus(self.bridge)

    def set_active(self, key):
        if key != self.active:
            self.active = key
            if self.visible:
                self._draw()
                self._show_bridge()

    def touch(self):
        """An input: the picker stays open PICKER_SECONDS from now."""
        if self.job:
            try:
                self.root.after_cancel(self.job)
            except Exception:
                pass
        self.job = self.root.after(int(PICKER_SECONDS * 1000), self._expire) if self.visible else None

    def _expire(self):
        self.job = None
        if self.visible:
            self.hide()
            if self.on_timeout:
                self.on_timeout()

    def hide(self):
        if self.job:
            try:
                self.root.after_cancel(self.job)
            except Exception:
                pass
        self.job = None
        self._stop_grow()
        self.visible = False
        self.root.withdraw()
        self.bridge.withdraw()

    def destroy(self):
        self.hide()
        for window in (self.bridge, self.root):
            try:
                window.destroy()
            except Exception:
                pass

    def _click(self, event):
        for key, (x0, y0, x1, y1) in self.tiles.items():
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                if self.on_pick:
                    self.on_pick(key)
                return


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
UPDATE_MUTEX_NAME = MUTEX_NAME + "Update"     # held by the EXE swap helper of versions before 3.3.4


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


def release_single_instance():
    """Frees the single instance mutex early, so a new start works while the icon still says goodbye."""
    h = globals().get("_MUTEX")
    globals()["_MUTEX"] = None
    if h:
        try:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(h)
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


NOTICES = "THIRD-PARTY-NOTICES.txt"


def place_notices():
    """Puts the licenses of the bundled third-party software next to the installed EXE
    (also after an update, which only replaces the EXE). Errors only go to the log."""
    try:
        with open(os.path.join(RES_DIR, NOTICES), "rb") as f:
            data = f.read()
        dest = os.path.join(INSTALL_DIR, NOTICES)
        if os.path.isfile(dest):
            with open(dest, "rb") as f:
                if f.read() == data:
                    return
        tmp = dest + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
    except Exception as e:
        log("Placing %s failed: %s" % (NOTICES, e))


def install_if_needed():
    """If the EXE is started from e.g. the downloads folder: copy it and its _internal folder to
    %LOCALAPPDATA%, create shortcuts, start from there. Returns True if this process should exit."""
    if not FROZEN or os.environ.get("SOT_NO_INSTALL"):
        return False
    here = os.path.normcase(os.path.abspath(sys.executable))
    target = os.path.join(INSTALL_DIR, APP_NAME + ".exe")
    if here == os.path.normcase(os.path.abspath(target)):
        place_notices()
        return False
    if already_running():
        message_box(tr("msg_running_install"))
        return True
    try:
        os.makedirs(INSTALL_DIR, exist_ok=True)
        # the program folder: _internal holds Python, the libraries and the bundled files. It is copied
        # next to the old one first and only then swapped in, so a failed copy leaves the old one intact
        # and no file of another version stays behind.
        here_res = os.path.join(BASE, "_internal")
        if os.path.normcase(os.path.abspath(RES_DIR)) == os.path.normcase(os.path.abspath(here_res)):
            res_target = os.path.join(INSTALL_DIR, "_internal")
            fresh = tempfile.mkdtemp(prefix="_internal.new-", dir=INSTALL_DIR)
            old = None
            try:
                shutil.copytree(here_res, fresh, dirs_exist_ok=True)
                if os.path.lexists(res_target):
                    old = tempfile.mkdtemp(prefix="_internal.old-", dir=INSTALL_DIR)
                    os.rmdir(old)
                    os.rename(res_target, old)
                try:
                    os.rename(fresh, res_target)
                except Exception:
                    if old:
                        os.rename(old, res_target)
                    raise
            finally:
                if os.path.isdir(fresh):
                    shutil.rmtree(fresh, ignore_errors=True)
            if old:
                if os.path.islink(old):
                    os.unlink(old)
                else:
                    shutil.rmtree(old, ignore_errors=True)
        shutil.copy2(sys.executable, target)
    except Exception as e:
        message_box(tr("msg_install_failed", e=e), error=True)
        return True
    place_notices()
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
# release API /api/v1, both return the same JSON). The release needs the asset
#   SoT-Map-Analyzer-Setup.exe    the installer of the new version
# and its SHA256 from one of these, in this order:
#   1. the asset's "digest" field ("sha256:<64 hex>", GitHub computes it on upload)
#   2. the asset SoT-Map-Analyzer-Setup.exe.sha256 (for servers without "digest")
# A digest with another algorithm or the wrong length counts as missing. If both are
# there, they must agree. If there is no valid hash or the download does not match it,
# nothing is installed. Every error (including no internet, WinError 10013) only goes to
# the log, the tool keeps running.
#
# The verified installer runs silently (installer_command). It closes this tool, replaces
# the EXE and starts the tool again; the setup's own code does that (installer/setup.iss).
# Between the check and the start the file is opened so that nobody can change, rename or
# delete it, and it is hashed a second time through that handle (launch_installer). The
# handle stays open until this tool exits. The next start deletes the downloaded file.
# Each attempt is remembered in update-attempt.json: a version whose installer did not
# lead to that version is tried again after 24 hours at the earliest, a newer one at once.
UPDATE_SETUP = APP_NAME + "-Setup.exe"
UPDATE_SHA = UPDATE_SETUP + ".sha256"
UPDATE_MAX_BYTES = 300 * 1024 * 1024
UPDATE_RETRY_SECONDS = 24 * 3600
UPDATE_PART = os.path.join(INSTALL_DIR, "update-setup.exe.part")
UPDATE_NEW = os.path.join(INSTALL_DIR, "update-setup.exe")
UPDATE_LOG = os.path.join(INSTALL_DIR, "update-setup.log")
UPDATE_STATE = os.path.join(INSTALL_DIR, "update-attempt.json")
INSTALLED_EXE = os.path.join(INSTALL_DIR, APP_NAME + ".exe")
OLD_EXE = os.path.join(INSTALL_DIR, APP_NAME + ".old.exe")       # backup of the updater before 3.3.4
# deleted on every start: this updater's download and the files of the EXE swap before 3.3.4
UPDATE_LEFTOVERS = (UPDATE_PART, UPDATE_NEW, os.path.join(INSTALL_DIR, "update.exe.part"),
                    os.path.join(INSTALL_DIR, "update.exe"), OLD_EXE)


def _now():
    return time.time()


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
    """Finds the setup and its SHA256 file in the release. Only download links of exactly this
    repo count. Two assets of this repo with the same name make it ambiguous: then neither is used."""
    prefix = "%s/%s/releases/download/" % ((host or UPDATE_HOST).rstrip("/"), repo or UPDATE_REPO)
    setup, sha = [], []
    for a in release.get("assets") or []:
        url = a.get("browser_download_url") or ""
        if not url.startswith(prefix):
            continue
        if a.get("name") == UPDATE_SETUP:
            setup.append(a)
        elif a.get("name") == UPDATE_SHA:
            sha.append(a)
    if len(setup) > 1 or len(sha) > 1:
        return None, None
    return (setup[0] if setup else None), (sha[0] if sha else None)


def parse_sha256(text):
    """First word of the .sha256 file, must be 64 hex characters."""
    tok = (text or "").strip().split()
    h = tok[0].lower() if tok else ""
    if len(h) == 64 and all(c in "0123456789abcdef" for c in h):
        return h
    return None


def parse_digest(value):
    """The release API's asset digest, exactly "sha256:" + 64 hex characters. Anything else
    (other algorithm, wrong length, spaces, not a string) returns None, i.e. counts as missing."""
    if not isinstance(value, str) or not value.startswith("sha256:"):
        return None
    h = value[len("sha256:"):].lower()
    if len(h) == 64 and all(c in "0123456789abcdef" for c in h):
        return h
    return None


def _is_sha256_hex(h):
    return isinstance(h, str) and len(h) == 64 and all(c in "0123456789abcdef" for c in h)


def _sleep(seconds):
    time.sleep(seconds)


def remove_update_leftovers(tries=6, pause=5):
    """Deletes the leftovers. A file still in use (the setup that restarted the tool is just
    finishing) is tried again for up to 30 s, then left for the next start."""
    for k in range(tries):
        left = []
        for f in UPDATE_LEFTOVERS:
            try:
                if os.path.exists(f):
                    os.remove(f)
            except Exception:
                left.append(f)
        if not left or k == tries - 1:
            return
        _sleep(pause)


def read_update_attempt():
    """{"tag": ..., "at": seconds} of the last installer start, or None."""
    try:
        with open(UPDATE_STATE, encoding="utf-8") as f:
            d = json.load(f)
        at = d.get("at") if isinstance(d, dict) else None
        # a plain number of seconds in a sane range; anything else (true, NaN, inf, huge) counts as no record
        if isinstance(d.get("tag"), str) and isinstance(at, (int, float)) and not isinstance(at, bool) \
                and 0 < at < 1e11:
            return d
    except Exception:
        pass
    return None


def write_update_attempt(tag):
    tmp = UPDATE_STATE + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"tag": tag, "at": _now()}, f)
    os.replace(tmp, UPDATE_STATE)


def clear_update_attempt():
    try:
        os.remove(UPDATE_STATE)
    except Exception:
        pass


def attempt_blocks(tag, attempt, now):
    """True if the installer of exactly this tag was started less than 24 hours ago (and the tool
    still runs an older version, so it did not work). A clock set back does not block."""
    if not attempt or attempt.get("tag") != tag:
        return False
    age = now - attempt["at"]
    return 0 <= age < UPDATE_RETRY_SECONDS


def check_for_update():
    """Checks, downloads and verifies the setup. Returns (tag, path, sha256) of a finished
    update-setup.exe or None. Never starts anything."""
    if not (FROZEN and UPDATE_CHECK and UPDATE_REPO and UPDATE_HOST.startswith("https://")):
        return None
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(os.path.abspath(INSTALLED_EXE)):
        return None                                    # only the installed copy updates itself
    remove_update_leftovers()                          # leftovers of an earlier attempt
    cur = parse_version(APP_VERSION)
    attempt = read_update_attempt()
    if attempt and cur is not None and (parse_version(attempt["tag"]) or (0,)) <= cur:
        clear_update_attempt()                         # that update worked (or is outdated)
        attempt = None
    with _http_get(release_api_url()) as r:
        release = json.loads(r.read().decode("utf-8"))
    tag = release.get("tag_name") or ""
    new = parse_version(tag)
    if new is None or cur is None or new <= cur:
        log("Update: up to date (%s, latest release %s)" % (APP_VERSION, tag or "-"))
        return None
    if attempt_blocks(tag, attempt, _now()):
        log("Update %s: the installer was started less than 24 h ago without success (see %s), skipped"
            % (tag, os.path.basename(UPDATE_LOG)))
        return None
    setup, sha = pick_release_assets(release)
    if not setup:
        log("Update %s: %s missing in the release, skipped" % (tag, UPDATE_SETUP))
        return None
    want = parse_digest(setup.get("digest"))
    if not want and not sha:
        log("Update %s: no SHA256 for the setup in the release (digest or .sha256), skipped" % tag)
        return None
    size = int(setup.get("size") or 0)
    if not 0 < size <= UPDATE_MAX_BYTES:
        log("Update %s: implausible size %s, skipped" % (tag, size))
        return None
    if sha:
        with _http_get(sha["browser_download_url"]) as r:
            from_file = parse_sha256(r.read(4096).decode("ascii", "replace"))
        if not from_file:
            log("Update %s: SHA256 file unreadable, skipped" % tag)
            return None
        if want and from_file != want:
            log("Update %s: digest and SHA256 file disagree, skipped" % tag)
            return None
        want = from_file
    log("Update: downloading %s (%d bytes)" % (tag, size))
    h, got = hashlib.sha256(), 0
    with _http_get(setup["browser_download_url"], timeout=60) as r, open(UPDATE_PART, "wb") as f:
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
            % (tag, got, size, "ok" if h.hexdigest() == want else "wrong"))
        return None
    os.replace(UPDATE_PART, UPDATE_NEW)
    log("Update %s downloaded and verified" % tag)
    return tag, UPDATE_NEW, want


def installer_command(setup):
    """The silent setup run, a fixed list (no shell). The setup always installs to
    %LOCALAPPDATA%\\SoT-Map-Analyzer (setup.iss: DisableDirPage, UsePreviousAppDir=no), so no
    /DIR. !desktopicon: an update never creates a desktop shortcut; one that exists stays."""
    return [setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-",
            "/MERGETASKS=!desktopicon", "/LOG=" + UPDATE_LOG]


def _open_locked(path):
    """Windows: opens the file for reading so that other handles may read it (Windows needs that
    to run it) but nobody may write, rename or delete it while the handle is open. Raises on
    every other system: there the updater never starts anything."""
    import ctypes
    import msvcrt
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = w.HANDLE
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    # GENERIC_READ, FILE_SHARE_READ only, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL
    h = k.CreateFileW(path, 0x80000000, 0x00000001, None, 3, 0x80, None)
    if not h or h == w.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "cannot open %s exclusively" % path)
    return os.fdopen(msvcrt.open_osfhandle(h, os.O_RDONLY | getattr(os, "O_BINARY", 0)), "rb")


def launch_installer(tag, path, want):
    """Starts the verified setup silently, detached from this process. Returns (process, handle)
    or None; the caller keeps the handle open until the tool exits. Starts nothing unless the
    file is exactly UPDATE_NEW and hashes to want once more through the locked handle."""
    if os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(UPDATE_NEW)):
        log("Update %s: refused to start a setup outside the program folder" % tag)
        return None
    if not _is_sha256_hex(want):
        log("Update %s: no valid SHA256 to check the setup against, not started" % tag)
        return None
    try:
        f = _open_locked(path)
    except Exception as e:
        log("Update %s: setup could not be locked (%s), not started" % (tag, e))
        return None
    try:
        h = hashlib.sha256()
        while True:
            chunk = f.read(1 << 16)
            if not chunk:
                break
            h.update(chunk)
        if h.hexdigest() != want:
            f.close()
            try:
                os.remove(path)
            except Exception:
                pass
            log("Update %s: setup changed after the download, deleted and not started" % tag)
            return None
        write_update_attempt(tag)
        p = subprocess.Popen(installer_command(path), cwd=INSTALL_DIR, close_fds=True, env=restart_env(),
                             creationflags=0x00000008 | 0x00000200)    # DETACHED_PROCESS | NEW_PROCESS_GROUP
    except Exception as e:
        f.close()
        log("Update %s: setup not started: %s" % (tag, e))
        return None
    log("Update %s: setup started silently (log: %s)" % (tag, UPDATE_LOG))
    return p, f


def _ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


# ----------------------------------------------------------------------------
# Icon in the notification area (Windows API through ctypes, no extra package)
# ----------------------------------------------------------------------------
TRAY_CLASS = "SoTMapAnalyzerTray"
WM_TRAY = 0x8000 + 1          # WM_APP + 1: mouse and keyboard events of the icon
WM_TRAY_SYNC = 0x8000 + 2     # main thread -> tray thread: apply tooltip and notifications
WM_TRAY_RUNNING = 0x8000 + 3  # a second start asks the running instance to say it is running
WM_TRAY_QUIT = 0x8000 + 4     # quit at once, without notification (uninstall, setup)
TRAY_HISTORY, TRAY_SCREEN, TRAY_NOTIFY, TRAY_QUIT, TRAY_UNINSTALL = 1001, 1002, 1003, 1004, 1005
TRAY_LAST, TRAY_SOUNDS, TRAY_COLLECT, TRAY_COLLECT_OPEN = 1006, 1007, 1008, 1009
TRAY_LOOK = 1100              # 1100 + position in skins.LOOKS
TRAY_EVENTS = {TRAY_HISTORY: ("toggle",), TRAY_SCREEN: ("screen",), TRAY_NOTIFY: ("notify",),
               TRAY_QUIT: ("quit", "menu"), TRAY_UNINSTALL: ("uninstall",), TRAY_LAST: ("last",),
               TRAY_SOUNDS: ("sounds",), TRAY_COLLECT: ("collect",), TRAY_COLLECT_OPEN: ("collect_open",)}


class _Api(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _tray_api():
    """Own WinDLL instances with argtypes, so ctypes.windll used elsewhere stays untouched."""
    import ctypes
    from ctypes import wintypes as w

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT),
                    ("uCallbackMessage", w.UINT), ("hIcon", w.HICON), ("szTip", w.WCHAR * 128),
                    ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
                    ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                    ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", w.HICON)]

    WNDPROC = ctypes.WINFUNCTYPE(w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", w.UINT), ("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                    ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                    ("lpszClassName", w.LPCWSTR), ("hIconSm", w.HICON)]

    u = ctypes.WinDLL("user32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    sh = ctypes.WinDLL("shell32", use_last_error=True)
    sig = {
        (k, "GetModuleHandleW"): (w.HMODULE, [w.LPCWSTR]),
        (u, "RegisterClassExW"): (w.ATOM, [ctypes.POINTER(WNDCLASSEXW)]),
        (u, "CreateWindowExW"): (w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                          ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]),
        (u, "DefWindowProcW"): (w.LPARAM, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]),
        (u, "DestroyWindow"): (w.BOOL, [w.HWND]),
        (u, "GetMessageW"): (w.BOOL, [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]),
        (u, "TranslateMessage"): (w.BOOL, [ctypes.POINTER(w.MSG)]),
        (u, "DispatchMessageW"): (w.LPARAM, [ctypes.POINTER(w.MSG)]),
        (u, "PostMessageW"): (w.BOOL, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]),
        (u, "PostQuitMessage"): (None, [ctypes.c_int]),
        (u, "RegisterWindowMessageW"): (w.UINT, [w.LPCWSTR]),
        (u, "ChangeWindowMessageFilterEx"): (w.BOOL, [w.HWND, w.UINT, w.DWORD, w.LPVOID]),
        (u, "GetSystemMetrics"): (ctypes.c_int, [ctypes.c_int]),
        (u, "LoadImageW"): (w.HANDLE, [w.HINSTANCE, ctypes.c_void_p, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]),
        (u, "LoadIconW"): (w.HICON, [w.HINSTANCE, ctypes.c_void_p]),
        (u, "DestroyIcon"): (w.BOOL, [w.HICON]),
        (u, "CreatePopupMenu"): (w.HMENU, []),
        (u, "AppendMenuW"): (w.BOOL, [w.HMENU, w.UINT, w.WPARAM, w.LPCWSTR]),
        (u, "TrackPopupMenu"): (w.BOOL, [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND,
                                         w.LPVOID]),
        (u, "DestroyMenu"): (w.BOOL, [w.HMENU]),
        (u, "SetForegroundWindow"): (w.BOOL, [w.HWND]),
        (u, "GetCursorPos"): (w.BOOL, [ctypes.POINTER(w.POINT)]),
        (sh, "Shell_NotifyIconW"): (w.BOOL, [w.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]),
    }
    for (dll, name), (res, args) in sig.items():
        f = getattr(dll, name)
        f.restype, f.argtypes = res, args
    return _Api(ctypes=ctypes, u=u, k=k, sh=sh, NID=NOTIFYICONDATAW, WNDPROC=WNDPROC, WNDCLASSEXW=WNDCLASSEXW,
                MSG=w.MSG, POINT=w.POINT)


class Tray:
    """Icon in the notification area with a right-click menu and notifications.
    It has its own hidden window and message loop in a separate thread. Menu actions
    only go into the event queue, so Tk is only ever touched by the main thread, and
    every Shell_NotifyIconW call happens in the tray thread."""

    def __init__(self, events, notify_on=True, looks=(), look=None, sounds_on=False, collect_on=False):
        self.events = events
        self.notify_on = notify_on    # written by the main thread only
        self.collect_on = collect_on  # written by the main thread only
        self.looks = list(looks)      # [(key, name)] for the "Look" submenu
        self.look = look              # key of the active look, written by the main thread only
        self.sounds_on = sounds_on    # written by the main thread only
        self.state = tr("tray_loading")
        self.pending = []             # notifications waiting for the tray thread
        self.lock = threading.Lock()
        self.icon_lock = threading.Lock()   # NIM_DELETE only once, even if close() has to do it itself
        self.api = self.hwnd = None
        self.added = self.closed = self.closing = self.v4 = False
        self.icons = []               # icons loaded by us (destroyed at the end)
        self.icon = self.big = None
        self.last_select = 0.0
        self.taskbar_created = None
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self.thread.start()
        self.ready.wait(5)

    # --- called by the main thread ------------------------------------------
    def set_state(self, text):
        with self.lock:
            self.state = text
        self._wake()

    def notify(self, text, always=False):
        """Short notification above the taskbar. Silent, and only if switched on;
        always=True also when notifications are off (collecting screenshots stopped)."""
        if not (self.notify_on or always):
            return
        with self.lock:
            self.pending = (self.pending + [(text, always)])[-3:]
        self._wake()

    def close(self, linger=0.0):
        """Removes the icon. With linger the icon stays for that many seconds (it ignores
        clicks), so Windows still names the tool as sender of the goodbye notification.
        Safe to call more than once."""
        if self.closed:
            return
        if linger > 0 and self.hwnd and self.thread.is_alive():
            self.closing = True
            self.set_state(tr("tray_closed"))
            time.sleep(linger)
        self.closed = True
        if self.hwnd and self.thread.is_alive():
            self.api.u.PostMessageW(self.hwnd, 0x0010, 0, 0)            # WM_CLOSE, after pending notifications
            self.thread.join(2.0)
        if self.added:                                                   # tray thread did not get to it
            self._delete()

    def _wake(self):
        if self.hwnd and not self.closed:
            self.api.u.PostMessageW(self.hwnd, WM_TRAY_SYNC, 0, 0)

    # --- tray thread ---------------------------------------------------------
    def _run(self):
        try:
            api = self.api = _tray_api()
            ctypes = api.ctypes
            hinst = api.k.GetModuleHandleW(None)
            self._proc = api.WNDPROC(self._wndproc)                     # keep a reference for Windows
            wc = api.WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(api.WNDCLASSEXW)
            wc.lpfnWndProc = self._proc
            wc.hInstance = hinst
            wc.lpszClassName = TRAY_CLASS
            if not api.u.RegisterClassExW(ctypes.byref(wc)):
                raise OSError("RegisterClassExW failed (%d)" % ctypes.get_last_error())
            # never shown: a hidden tool window gets no taskbar button, no Alt+Tab entry and no focus
            hwnd = api.u.CreateWindowExW(0x80 | 0x08000000, TRAY_CLASS, "SoT Map Analyzer tray", 0x80000000,
                                         0, 0, 0, 0, None, None, hinst, None)
            if not hwnd:
                raise OSError("CreateWindowExW failed (%d)" % ctypes.get_last_error())
            self.taskbar_created = api.u.RegisterWindowMessageW("TaskbarCreated")
            api.u.ChangeWindowMessageFilterEx(hwnd, self.taskbar_created, 1, None)      # MSGFLT_ALLOW
            self.hwnd = hwnd
            self._load_icons()
            self._add()
        except Exception as e:
            log("Tray icon not available: %s" % e)
            self.ready.set()
            return
        self.ready.set()
        msg = api.MSG()
        while api.u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            api.u.TranslateMessage(ctypes.byref(msg))
            api.u.DispatchMessageW(ctypes.byref(msg))
        for h in self.icons:
            api.u.DestroyIcon(h)
        self.icons = []

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg in (WM_TRAY, 0x0111, WM_TRAY_RUNNING, WM_TRAY_QUIT) and self.closing:
                return 0                                                 # saying goodbye: no clicks, no menu
            if msg == WM_TRAY:
                ev = lp & 0xFFFF
                if not self.v4:                                          # older shell: plain mouse messages
                    ev = {0x0205: 0x007B, 0x0202: 0x0400}.get(ev, 0)     # WM_RBUTTONUP, WM_LBUTTONUP
                    pt = self.api.POINT()
                    self.api.u.GetCursorPos(self.api.ctypes.byref(pt))
                    wp = (pt.x & 0xFFFF) | ((pt.y & 0xFFFF) << 16)
                if ev == 0x007B:                                         # WM_CONTEXTMENU
                    self._menu(hwnd, wp)
                elif ev in (0x0400, 0x0401):                             # NIN_SELECT, NIN_KEYSELECT
                    now = time.time()
                    if now - self.last_select > 0.3:                     # Enter sends NIN_KEYSELECT twice
                        self._command(TRAY_HISTORY)
                    self.last_select = now
                return 0
            if msg == 0x0111:                                            # WM_COMMAND
                self._command(wp & 0xFFFF)
                return 0
            if msg == WM_TRAY_SYNC:
                self._sync()
                return 0
            if msg == WM_TRAY_QUIT:
                if not self.closed:
                    log("Tray: quit requested")
                    self.events.put(("quit", "uninstall"))
                    return 1
                return 0
            if msg == WM_TRAY_RUNNING:
                if self.added and self.notify_on and not self.closed:
                    self.events.put(("running",))
                    return 1
                return 0
            if msg == self.taskbar_created:                              # Explorer restarted: add the icon again
                log("Taskbar restarted")
                old = self.icons
                self.icons = []
                self._delete(quiet=True)                                 # in case the shell still knows it
                self._load_icons()
                self._add()
                for h in old:
                    self.api.u.DestroyIcon(h)
                return 0
            if msg == 0x0010:                                            # WM_CLOSE
                self._sync()
                self._delete()
                self.api.u.DestroyWindow(hwnd)
                return 0
            if msg == 0x0002:                                            # WM_DESTROY
                self.api.u.PostQuitMessage(0)
                return 0
        except Exception:
            log(traceback.format_exc())
        return self.api.u.DefWindowProcW(hwnd, msg, wp, lp)

    def _command(self, cmd):
        ev = TRAY_EVENTS.get(cmd)
        if TRAY_LOOK <= cmd < TRAY_LOOK + len(self.looks):
            ev = ("look", self.looks[cmd - TRAY_LOOK][0])
        if cmd == TRAY_UNINSTALL and not FROZEN:
            ev = None
        if ev and not self.closed and not self.closing:
            log("Tray: %s" % ev[0])
            self.events.put(ev)

    def _menu(self, hwnd, anchor):
        api = self.api
        x = api.ctypes.c_short(anchor & 0xFFFF).value
        y = api.ctypes.c_short((anchor >> 16) & 0xFFFF).value
        m = api.u.CreatePopupMenu()
        if not m:
            return
        sub = api.u.CreatePopupMenu() if self.looks else None
        try:
            api.u.AppendMenuW(m, 0, TRAY_LAST, tr("menu_last"))
            api.u.AppendMenuW(m, 0, TRAY_HISTORY, tr("menu_history"))
            api.u.AppendMenuW(m, 0, TRAY_SCREEN, tr("menu_screen"))
            if sub:
                for i, (key, name) in enumerate(self.looks):
                    api.u.AppendMenuW(sub, 0x8 if key == self.look else 0, TRAY_LOOK + i, name)   # MF_CHECKED
                api.u.AppendMenuW(m, 0x10, sub, tr("menu_look"))                                 # MF_POPUP
            api.u.AppendMenuW(m, 0x8 if self.sounds_on else 0, TRAY_SOUNDS, tr("menu_sounds"))
            api.u.AppendMenuW(m, 0x8 if self.notify_on else 0, TRAY_NOTIFY, tr("menu_notify"))   # MF_CHECKED
            api.u.AppendMenuW(m, 0x8 if self.collect_on else 0, TRAY_COLLECT, tr("menu_collect"))
            if self.collect_on:
                api.u.AppendMenuW(m, 0, TRAY_COLLECT_OPEN, tr("menu_collect_open"))
            api.u.AppendMenuW(m, 0x800, 0, None)                                                 # MF_SEPARATOR
            if FROZEN:                                                   # nothing to uninstall when run from source
                api.u.AppendMenuW(m, 0, TRAY_UNINSTALL, tr("menu_uninstall"))
            api.u.AppendMenuW(m, 0, TRAY_QUIT, tr("menu_quit"))
            # the menu only closes on a click elsewhere when its window is in the foreground;
            # this runs only after a click on the icon, so the game is not in front anyway
            api.u.SetForegroundWindow(hwnd)
            cmd = api.u.TrackPopupMenu(m, 0x0100 | 0x0080 | 0x0002, x, y, 0, hwnd, None)  # RETURNCMD|NONOTIFY|RIGHTBUTTON
            api.u.PostMessageW(hwnd, 0, 0, 0)                                              # WM_NULL
        finally:
            api.u.DestroyMenu(m)                 # also destroys the attached submenu
        if cmd:
            self._command(cmd)

    def _load_icons(self):
        u = self.api.u
        hinst = self.api.k.GetModuleHandleW(None)
        ico = os.path.join(RES_DIR, "icon.ico")

        def load(cx, cy):
            h = None
            if FROZEN:                                                   # icon group 1 written by PyInstaller --icon
                h = u.LoadImageW(hinst, 1, 1, cx, cy, 0)
            if not h and os.path.exists(ico):                            # running from source
                h = u.LoadImageW(None, ico, 1, cx, cy, 0x10)             # LR_LOADFROMFILE
            if h:
                self.icons.append(h)
            return h

        self.icon = load(u.GetSystemMetrics(49), u.GetSystemMetrics(50)) or u.LoadIconW(None, 32512)
        self.big = load(u.GetSystemMetrics(11), u.GetSystemMetrics(12))   # for the notification

    def _nid(self, flags):
        nid = self.api.NID()
        nid.cbSize = self.api.ctypes.sizeof(self.api.NID)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = flags
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.icon
        with self.lock:
            nid.szTip = ("SoT Map Analyzer v%s\n%s" % (APP_VERSION, self.state))[:127]
        return nid

    def _add(self):
        api = self.api
        nid = self._nid(0x01 | 0x02 | 0x04 | 0x80)                       # MESSAGE | ICON | TIP | SHOWTIP
        self.added = bool(api.sh.Shell_NotifyIconW(0, api.ctypes.byref(nid)))       # NIM_ADD
        if self.added:
            nid.uVersion = 4                                             # NOTIFYICON_VERSION_4
            self.v4 = bool(api.sh.Shell_NotifyIconW(4, api.ctypes.byref(nid)))      # NIM_SETVERSION
            log("Tray icon added" + ("" if self.v4 else " (old shell version)"))
            self._sync()                                                 # notifications that waited for the icon
        else:
            # e.g. Explorer is not running yet: TaskbarCreated adds it later
            log("Tray icon not added (error %d)" % api.ctypes.get_last_error())

    def _sync(self):
        if not self.added:
            return                                                       # keep notifications until the icon exists
        with self.lock:
            texts, self.pending = self.pending, []
        texts = [t for t, always in texts if always or self.notify_on]   # switched off while they waited
        api = self.api
        nid = self._nid(0x04 | 0x80)                                     # TIP | SHOWTIP
        api.sh.Shell_NotifyIconW(1, api.ctypes.byref(nid))               # NIM_MODIFY
        for text in texts:
            nid = self._nid(0x10 | 0x80)                                 # INFO | SHOWTIP
            nid.szInfoTitle = "SoT Map Analyzer"
            nid.szInfo = text[:255]
            # app icon, no sound, not during quiet time
            nid.dwInfoFlags = 0x04 | 0x10 | 0x80 | (0x20 if self.big else 0)   # USER|NOSOUND|RESPECT_QUIET_TIME|LARGE
            nid.hBalloonIcon = self.big or self.icon
            ok = api.sh.Shell_NotifyIconW(1, api.ctypes.byref(nid))
            log("Notification%s: %s (flags 0x%x, %s)" % ("" if ok else " failed", text, nid.dwInfoFlags,
                                                         "large app icon" if self.big else "small app icon"))

    def _delete(self, quiet=False):
        with self.icon_lock:
            if not self.added and not quiet:
                return
            was, self.added = self.added, False
            try:
                nid = self._nid(0)
                ok = self.api.sh.Shell_NotifyIconW(2, self.api.ctypes.byref(nid))   # NIM_DELETE
                if was and not quiet:
                    log("Tray icon removed" if ok else "Tray icon not removed (error %d)"
                        % self.api.ctypes.get_last_error())
            except Exception as e:
                log("Tray icon not removed: %s" % e)


def ask_running_instance():
    """Asks the running instance to show its "already running" notification.
    False if it has no icon or notifications are switched off: then a message box is shown."""
    try:
        import ctypes
        from ctypes import wintypes as w
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.FindWindowW.restype, u.FindWindowW.argtypes = w.HWND, [w.LPCWSTR, w.LPCWSTR]
        u.SendMessageTimeoutW.restype = w.LPARAM
        u.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
                                          ctypes.POINTER(ctypes.c_size_t)]
        hwnd = u.FindWindowW(TRAY_CLASS, None)
        if not hwnd:
            return False
        answer = ctypes.c_size_t(0)
        ok = u.SendMessageTimeoutW(hwnd, WM_TRAY_RUNNING, 0, 0, 0x0002, 2000, ctypes.byref(answer))  # ABORTIFHUNG
        return bool(ok) and answer.value == 1
    except Exception:
        return False


def detect_update(settings, backup_exists):
    """True if this start follows an update: settings.json names an older version, or
    (versions before 3.2.0 did not store it) the update helper's backup .old.exe is still there."""
    last, cur = parse_version(settings.get("version") or ""), parse_version(APP_VERSION)
    if last is not None and cur is not None:
        return last < cur
    return bool(backup_exists)


# ----------------------------------------------------------------------------
# Uninstall (EXE only)
# ----------------------------------------------------------------------------
# Removes everything the tool creates: the folder %LOCALAPPDATA%/SoT-Map-Analyzer
# (EXE, log, settings, debug, update leftovers), the two shortcuts and, if left over
# by the setup, its entry under installed apps. If the setup installed the tool, its
# own uninstaller (unins000.exe) does the work. The folder is only ever derived from
# LOCALAPPDATA, and it is checked twice: here and again in the helper script.
def ask_yes_no(text, title="SoT Map Analyzer"):
    try:
        import ctypes
        # MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_SETFOREGROUND | MB_TOPMOST
        return ctypes.windll.user32.MessageBoxW(None, text, title, 0x4 | 0x20 | 0x100 | 0x10000 | 0x40000) == 6
    except Exception:
        return False


def known_local_appdata():
    """%LOCALAPPDATA% as Windows knows it (SHGetKnownFolderPath), or None."""
    return known_folder("F1B32785-6FBA-4FCF-9D55-7B8E7F157091")


def uninstall_target():
    """The install folder if it is safe to delete, otherwise None."""
    base = os.environ.get("LOCALAPPDATA") or ""
    if not base or not os.path.isabs(base):
        return None
    known = known_local_appdata()
    if os.name == "nt" and (not known or os.path.normcase(os.path.abspath(known)) != os.path.normcase(os.path.abspath(base))):
        return None                                                     # LOCALAPPDATA must be the real one
    target = os.path.join(base, APP_NAME)
    if os.path.normcase(os.path.abspath(target)) != os.path.normcase(os.path.abspath(INSTALL_DIR)):
        return None
    if os.path.basename(target) != APP_NAME:
        return None
    real, real_base = os.path.realpath(target), os.path.realpath(base)
    if os.path.normcase(real) == os.path.normcase(real_base):
        return None
    if not os.path.normcase(real).startswith(os.path.normcase(real_base) + os.sep):
        return None
    if not os.path.isfile(os.path.join(target, APP_NAME + ".exe")):
        return None
    return target


def shortcut_paths():
    """Start menu and desktop shortcut, as created by install_if_needed()."""
    return [os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                         "SoT Map Analyzer.lnk"),
            os.path.join(desktop_dir(), "SoT Map Analyzer.lnk")]


def uninstall_script(pids, target, shortcuts, done_text, failed_text, silent):
    """PowerShell script that removes the tool after it has exited."""
    lines = [
        "$ErrorActionPreference='Continue'",
        "$t=%s; $base=$env:LOCALAPPDATA" % _ps_quote(target),
        "$ids=@(%s)" % ",".join(str(int(p)) for p in pids),
        "$msgok=%s; $msgfail=%s" % (_ps_quote(done_text), _ps_quote(failed_text)),
        "# 1. wait up to 20 s until the tool has exited",
        "$d=(Get-Date).AddSeconds(20)",
        "while((Get-Date) -lt $d -and @(Get-Process -Id $ids -ErrorAction SilentlyContinue).Count){ Start-Sleep -Milliseconds 250 }",
        "# 2. check the folder again: not empty, ends in \\SoT-Map-Analyzer, inside LOCALAPPDATA",
        "$ok=$false",
        "try{",
        "  $b=[System.IO.Path]::GetFullPath($base).TrimEnd('\\')",
        "  $f=[System.IO.Path]::GetFullPath($t).TrimEnd('\\')",
        "  $ok=($t -ne '') -and ($base -ne '') -and [System.IO.Path]::IsPathRooted($base) -and ($f -eq $t.TrimEnd('\\'))"
        " -and $f.EndsWith('\\SoT-Map-Analyzer', [StringComparison]::OrdinalIgnoreCase)"
        " -and $f.StartsWith($b + '\\', [StringComparison]::OrdinalIgnoreCase) -and ($f -ne $b)",
        "}catch{ $ok=$false }",
        "if(-not $ok){ %sexit 2 }" % ("" if silent else
                                     "[void](New-Object -ComObject WScript.Shell).Popup($msgfail, 6, 'SoT Map Analyzer', 48); "),
        "$t=$f; $exe=$t + '\\SoT-Map-Analyzer.exe'",
        "function IsExe($p){ try{ return ($p -and ($p -match '^[A-Za-z]:\\\\') -and ([System.IO.Path]::GetFullPath($p) -ieq $exe)) }catch{ return $false } }",
        "Get-Process -Name 'SoT-Map-Analyzer' -ErrorAction SilentlyContinue | Where-Object { IsExe $_.Path } |"
        " Stop-Process -Force -ErrorAction SilentlyContinue",
        "Start-Sleep -Milliseconds 500",
        "# 3. shortcuts, only if they point exactly at the EXE in the folder",
        "$sh=New-Object -ComObject WScript.Shell",
        "$links=@(%s)" % ",".join(_ps_quote(x) for x in shortcuts),
        "function Ours($l){ try{ return ((Test-Path -LiteralPath $l) -and (IsExe $sh.CreateShortcut($l).TargetPath)) }catch{ return $false } }",
        "foreach($l in $links){ if(Ours $l){ try{ Remove-Item -LiteralPath $l -Force }catch{} } }",
        "# 4. entry under installed apps left over by the setup (same folder and our name)",
        "Get-ChildItem 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall' -ErrorAction SilentlyContinue | ForEach-Object {",
        "  $e=Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue",
        "  if($e.InstallLocation -and ($e.InstallLocation.TrimEnd('\\') -ieq $t) -and ($e.DisplayName -like 'SoT Map Analyzer*')){",
        "    Remove-Item -LiteralPath $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue }",
        "}",
        "# 5. the folder; a link is removed without following it, Directory.Delete does not recurse into links",
        "for($k=0; $k -lt 20 -and (Test-Path -LiteralPath $t); $k++){",
        "  try{",
        "    $i=Get-Item -LiteralPath $t -Force",
        "    if($i.Attributes -band [System.IO.FileAttributes]::ReparsePoint){ [System.IO.Directory]::Delete($t) }",
        "    else{ [System.IO.Directory]::Delete($t, $true) }",
        "  } catch { Start-Sleep -Milliseconds 500 }",
        "}",
        "$left=(Test-Path -LiteralPath $t) -or @($links | Where-Object { Ours $_ }).Count",
    ]
    if not silent:
        lines += [
            "$w=New-Object -ComObject WScript.Shell",
            "if($left){ [void]$w.Popup($msgfail, 6, 'SoT Map Analyzer', 48) } else { [void]$w.Popup($msgok, 6, 'SoT Map Analyzer', 64) }",
        ]
    lines.append("if($left){ exit 1 } else { exit 0 }")
    return "\n".join(lines)


def stop_running_instance():
    """Asks a running instance to quit (WM_TRAY_QUIT) and waits up to 5 s for it.
    Returns its process id in a list, or an empty list."""
    try:
        import ctypes
        from ctypes import wintypes as w
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.FindWindowW.restype, u.FindWindowW.argtypes = w.HWND, [w.LPCWSTR, w.LPCWSTR]
        u.GetWindowThreadProcessId.restype = w.DWORD
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        u.PostMessageW.restype, u.PostMessageW.argtypes = w.BOOL, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        hwnd = u.FindWindowW(TRAY_CLASS, None)
        if not hwnd:
            return []
        pid = w.DWORD(0)
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        u.PostMessageW(hwnd, WM_TRAY_QUIT, 0, 0)
        deadline = time.time() + 5
        while mutex_exists(MUTEX_NAME) and time.time() < deadline:
            time.sleep(0.1)
        return [pid.value] if pid.value else []
    except Exception:
        return []


def run_uninstall(silent=False, from_running=False):
    """Uninstalls the tool. Returns True if a remover was started (the running tool
    should then quit at once), False if nothing happens."""
    if mutex_exists(UPDATE_MUTEX_NAME):
        if not silent:
            message_box(tr("uninstall_busy"))
        log("Uninstall: update in progress, nothing done")
        return False
    target = uninstall_target()
    if not target:
        log("Uninstall: refused, unexpected folder %s" % INSTALL_DIR)
        message_box(tr("uninstall_failed", path=INSTALL_DIR), error=True)
        return False
    flags = 0x00000008 | 0x00000200                                     # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    setup = os.path.join(target, "unins000.exe")
    if os.path.isfile(setup):
        # installed by the setup: its uninstaller asks and removes everything itself
        args = [setup] + (["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"] if silent else [])
        subprocess.Popen(args, cwd=tempfile.gettempdir(), close_fds=True, env=restart_env(), creationflags=flags)
        log("Uninstall: setup uninstaller started")
        return True
    if not silent and not ask_yes_no(tr("uninstall_confirm")):
        log("Uninstall: cancelled")
        return False
    target = uninstall_target()                                         # again, after the question
    if not target:
        message_box(tr("uninstall_failed", path=INSTALL_DIR), error=True)
        return False
    pids = [os.getpid()]
    try:
        if os.getppid():
            pids.append(os.getppid())
    except Exception:
        pass
    if not from_running:
        pids += stop_running_instance()
    script = uninstall_script(pids, target, shortcut_paths(), tr("uninstall_done"),
                              tr("uninstall_failed", path=target), silent)
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-EncodedCommand", enc], cwd=tempfile.gettempdir(), close_fds=True, env=restart_env(),
                     creationflags=0x08000000 | 0x00000200)              # CREATE_NO_WINDOW | NEW_PROCESS_GROUP
    log("Uninstall: removing %s" % target)
    return True


# ----------------------------------------------------------------------------
# History
# ----------------------------------------------------------------------------
# The islands of the history: collecting, saving and showing them in the chosen order. No state:
# the list belongs to main().
HISTORY_MAX = 10          # islands the history holds; few enough for an exact shortest route
HISTORY_BYTES = 256 * 1024   # a larger history file is not read
SORTS = ("old", "new", "route")
MENU_ITEMS = ("history", "skin", "screen", "move", "sounds")
MOVE_ACTIONS = ("go", "save", "cancel", "reset")
HISTORY_ACTIONS = ("sort", "clear")
CLEAR_SECONDS = 5         # the question before clearing is withdrawn after this long


def grid_cell(grid):
    """"G-10" -> (6, 9), counted from 0. None for anything that is not a square of the map."""
    if not isinstance(grid, str) or len(grid) < 3 or grid[1] != "-" or not "A" <= grid[0] <= "Z":
        return None
    for row in range(26):
        if grid[2:] == str(row + 1):
            return ord(grid[0]) - ord("A"), row
    return None


def path_length(points, order):
    """Length of the straight lines from point to point along order."""
    return sum((math.hypot(points[a][0] - points[b][0], points[a][1] - points[b][1])
                for a, b in zip(order, order[1:])), 0.0)


def solve_route(points):
    """Shortest open path through all points, as a list of their indices. The same points always
    give the same route. Time and memory double with every point: for up to HISTORY_MAX points."""
    n = len(points)
    if n <= 2:
        return list(range(n))
    return exact_route([[math.hypot(a[0] - b[0], a[1] - b[1]) for b in points] for a in points])


def exact_route(dist):
    """Dynamic programming over subsets: best[mask][j] is the shortest path that visits
    exactly the points in mask and ends in j."""
    n, inf = len(dist), float("inf")
    best = [[inf] * n for _ in range(1 << n)]
    came = [[-1] * n for _ in range(1 << n)]
    for j in range(n):
        best[1 << j][j] = 0.0
    for mask in range(1, 1 << n):
        for j in range(n):
            here = best[mask][j]
            if here == inf:
                continue
            for k in range(n):
                if mask >> k & 1:
                    continue
                to, d = mask | 1 << k, here + dist[j][k]
                if d < best[to][k]:
                    best[to][k], came[to][k] = d, j
    mask = (1 << n) - 1
    j = min(range(n), key=best[mask].__getitem__)
    order = []
    while j >= 0:
        order.append(j)
        mask, j = mask ^ 1 << j, came[mask][j]
    return order[::-1]


def history_view(places, sort):
    """(entries, length) of the history page. places are the islands in the order they were
    added, entries the same islands in the order shown; length is the length of the line
    through them in squares, None below two islands with a square."""
    cells = [grid_cell(INFO.get(p["name"], ("?", "?"))[0]) for p in places]
    order = list(range(len(places)))
    if sort == "new":
        order.reverse()
    elif sort == "route":
        # by name first: the route must not depend on the order of the scans
        known = sorted((i for i in order if cells[i]), key=lambda i: places[i]["name"])
        rest = [i for i in order if not cells[i]]
        order = [known[k] for k in solve_route([cells[i] for i in known])]

        def age(i):
            return places[i]["added"], i

        if order and age(order[-1]) < age(order[0]):
            order.reverse()                      # the island scanned earlier is number 1
        order += rest
    entries = []
    for n, i in enumerate(order, 1):
        name = places[i]["name"]
        grid, region = INFO.get(name, ("?", "?"))
        entries.append({"name": name, "grid": grid, "region": region, "sure": True, "n": n,
                        "time": time.strftime("%H:%M", time.localtime(places[i]["added"]))})
    line = [i for i in order if cells[i]]
    return entries, path_length(cells, line) if len(line) > 1 else None


def known_place(name):
    """True if the history can hold this place."""
    return name in INFO


def history_add(places, name, when, source="map"):
    """Adds an island at the end of places, the only way into the history. Returns "added",
    "known" (already in the list, nothing changes), "full" or "unknown"."""
    if not known_place(name):
        return "unknown"
    if any(p["name"] == name for p in places):
        return "known"
    if len(places) >= HISTORY_MAX:
        return "full"
    places.append({"name": name, "added": when, "source": source})
    return "added"


def history_clear(places):
    """Removes all islands. Returns how many there were."""
    n = len(places)
    del places[:]
    return n


def next_sort(sort):
    """The sort order after `sort`, in turn; anything unknown gives the first."""
    return SORTS[(SORTS.index(sort) + 1) % len(SORTS)] if sort in SORTS else SORTS[0]


def new_nav():
    """Where the menu starts: first item of the menu page."""
    return {"page": "menu", "item": 0, "action": 0, "confirm": 0, "move": 0, "grab": False}


def nav_cancel(nav):
    """Withdraws the question before clearing and ends the grabbing of the overlay."""
    nav["confirm"] = 0
    nav["grab"] = False


def nav_done(nav):
    """F10 while the overlay is grabbed: lets go of it, "Save position" is chosen. True if it was grabbed."""
    if not nav["grab"]:
        return False
    nav.update(grab=False, move=MOVE_ACTIONS.index("save"))
    return True


def nav_step(nav, key, count):
    """One press of an arrow key ("up", "down", "left", "right") on the open page. Changes nav and
    returns what to do: "select", "back", "close", "ask", "sort", "clear", "grab", "move_save", "move_cancel",
    "move_reset", ("step", key) while the overlay is grabbed, a menu item or None.
    count: islands in the history."""
    step = {"up": -1, "down": 1}.get(key)
    if nav["page"] == "history":
        if step:
            nav["action"] = (nav["action"] + step) % len(HISTORY_ACTIONS)
            nav_cancel(nav)
            return "select"
        if key == "left":
            if nav["confirm"]:
                nav_cancel(nav)
                return "select"
            nav["page"], nav["item"] = "menu", 0
            return "back"
        if HISTORY_ACTIONS[nav["action"]] == "sort":
            return "sort"
        if not count:
            return None
        if nav["confirm"] < 2:
            nav["confirm"] += 1
            return "ask"
        nav_cancel(nav)
        return "clear"
    if nav["page"] == "move":
        if nav["grab"]:
            return "step", key
        if step:
            nav["move"] = (nav["move"] + step) % len(MOVE_ACTIONS)
            return "select"
        action = "cancel" if key == "left" else MOVE_ACTIONS[nav["move"]]
        if action == "go":
            nav["grab"] = True
            return "grab"
        nav["page"], nav["item"] = "menu", MENU_ITEMS.index("move")
        return "move_" + action
    if step:
        nav["item"] = (nav["item"] + step) % len(MENU_ITEMS)
        return "select"
    if key == "left":
        return "close"
    item = MENU_ITEMS[nav["item"]]
    if item == "history":
        nav.update(page="history", action=0, confirm=0)
    elif item == "move":
        nav.update(page="move", move=0, grab=True)
        return "grab"
    return item


def history_time(value):
    """value if it is a time that can be shown, else 0."""
    try:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return 0
        time.localtime(value)
        return value
    except (ValueError, OverflowError, OSError):
        return 0


def load_history(path=None):
    """Reads history.json, never raises. Entries that cannot be used are left out; a file that
    cannot be used at all is put aside as history.bad.json."""
    path = path or HISTORY_FILE
    try:
        if os.path.getsize(path) > HISTORY_BYTES:
            raise ValueError("too large")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("places"), list):
            raise ValueError("unknown format")
    except FileNotFoundError:
        return []
    except Exception as e:
        log("History file not loaded: %s" % (e or type(e).__name__))
        bad = os.path.splitext(path)[0] + ".bad.json"
        try:
            os.replace(path, bad)
        except OSError as e2:
            log("History file not put aside: %s" % e2)
        return []
    places, seen = [], set()
    for p in data["places"]:
        name = p.get("name") if isinstance(p, dict) else None
        if not isinstance(name, str) or not known_place(name) or name in seen:
            continue
        seen.add(name)
        source = p.get("source")
        places.append({"name": name, "added": history_time(p.get("added")),
                       "source": source if isinstance(source, str) else "map"})
    if len(places) > HISTORY_MAX:
        log("History: %d islands in the file, the oldest %d kept" % (len(places), HISTORY_MAX))
    return places[:HISTORY_MAX]


def save_history(places, path=None):
    """Writes history.json atomically. Errors only go to the log."""
    path = path or HISTORY_FILE
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "places": places}, f)
        os.replace(tmp, path)
    except Exception as e:
        log("History not saved: %s" % e)


def scan_entry(res, sure, ms, thumb, frames, when=None):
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
    args = [a.lower() for a in sys.argv[1:]]
    if "--uninstall" in args:                    # SoT-Map-Analyzer.exe --uninstall [--silent]
        if not FROZEN:
            message_box(tr("uninstall_source"))
        else:
            run_uninstall(silent="--silent" in args)
        return
    if install_if_needed():
        return
    if already_running():
        if ask_running_instance():               # its icon shows the notification
            log("Already running, the running instance was notified")
        else:
            message_box(tr("msg_running"))
        return
    claim_single_instance()

    import tkinter as tk
    import mss
    import keyboard

    events = queue.Queue()
    scans = queue.Queue()                     # one entry per F9, taken by the scan thread
    busy = threading.Lock()
    tl = threading.local()
    state = {"engine": None, "last": None, "hist": load_history(), "settings": load_settings(),
             "nav": new_nav(), "ask": 0, "capturing": False, "held": [],
             "pending": None, "step": None, "drag": None}
    state["positions"] = clean_positions(state["settings"].get("positions"))
    updated = detect_update(state["settings"], FROZEN and os.path.exists(OLD_EXE))
    if state["settings"].get("version") != APP_VERSION:
        state["settings"]["version"] = APP_VERSION
        save_settings(state["settings"])

    def refresh_history():
        # the islands in the chosen order; only here, drawing a view again computes nothing
        sort = state["settings"].get("history_sort")
        state["hist_view"] = history_view(state["hist"], sort if sort in SORTS else "old")

    log("History: %d loaded" % len(state["hist"]))
    refresh_history()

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
        state["screens"] = len(mons)
        game = pick_game_monitor(mons, game_center())
        return game, pick_overlay_monitor(mons, game, state["settings"].get("screen", "auto"))

    def grab(game):
        return np.ascontiguousarray(np.array(tl.sct.grab(game))[:, :, :3])

    game0, (omon0, oside0) = monitors()
    fg, pid, _ = foreground_info()            # before the first Tk window: Windows hands it the foreground
    if fg and pid != os.getpid():
        state["front"] = fg
    import skins
    app = tk.Tk()                             # hidden; owns the main loop, every look window belongs to it
    app.withdraw()
    gate = SoundGate(state["settings"].get("sounds", False) is True)
    from skins.sound import DEFAULT_VOLUME
    try:
        volume = int(state["settings"].get("volume", DEFAULT_VOLUME))
    except Exception:
        volume = DEFAULT_VOLUME
    ov = Looks(tk, app, state["settings"].get("skin", skins.DEFAULT), gate, omon0, volume)
    # a look that fails later (showing a view again, an animation) falls back to Classic: mark it
    def fell_back(key):
        if state.get("picker") is not None:
            state["picker"].set_active(key)
        if move_abort("fallback"):
            home = ov.spot

            def settle():
                # later: the call that failed first repeats itself in Classic, as it was
                place_overlay(home)
                if menu_open():
                    show_page()
            app.after(0, settle)
    ov.on_fallback = fell_back
    # the look picker stays docked when the overlay moves or changes its size (look switch, other view)
    ov.on_geometry = lambda rect: (state.get("picker") is not None and state["picker"].visible
                                   and state["picker"].follow(rect, ov.area, ov.pos))
    app.report_callback_exception = ov.on_tk_error
    try:
        # Tcl-level background errors would otherwise open a dialog; they only go to the log
        app.tk.createcommand("bgerror", lambda *a: log("Tk background error: %s" % " ".join(str(x) for x in a)))
    except Exception:
        pass

    def place_overlay(target):
        # the saved position of that screen, otherwise the corner; returns the side the look picker docks for
        mon, side = target
        nr = screen_number(tl.sct.monitors[1:], mon)
        if nr is None and state["positions"]:
            # the scan thread and this one can know different layouts after a change of the screens
            mon, side = monitors(refresh=True)[1]
            nr = screen_number(tl.sct.monitors[1:], mon)
        pos = state["positions"].get(str(nr))
        if pos:
            side = pos["ax"]
        ov.place(mon, side, pos=pos)
        return side

    place_overlay((omon0, oside0))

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
                events.put(("update",) + tuple(found))
        except Exception as e:
            log("Update check failed: %s" % e)

    def install_update(found):
        if not busy.acquire(False):          # let a running scan finish first
            app.after(300, install_update, found)
            return
        started = launch_installer(*found)
        if not started:
            busy.release()
            return
        proc, handle = started
        state["update_lock"] = handle        # the setup file stays locked until this process ends
        threading.Thread(target=watch_installer, args=(found[0], proc), daemon=True).start()

    def watch_installer(tag, proc):
        # The setup closes this tool before it replaces the EXE. If it ends while the tool
        # still runs, it did not get that far: keep running, try again in 24 h at the earliest.
        try:
            code = proc.wait()
        except Exception as e:
            code = e
        events.put(("update_failed", tag, code))

    def start_scan():
        # F9, in the Tk thread: immediate feedback, then the recognition in the scan thread.
        # busy is taken here and released by the scan thread, so a second F9 waits its turn.
        if state["engine"] is None or not busy.acquire(False):
            return
        back = view_below()
        state["menu_open"] = bool(back) and back[0] in PAGES
        move_abort("scan")
        nav_cancel(state["nav"])
        state["capturing"] = True                 # until the last screenshot is taken (see covers_game)
        state["passing"] = None                   # a hint on screen must not bring its view back now
        try:
            game, target = monitors()
            if picker_open() and state["picker"].spot and state["picker"].spot[0] == game:
                close_picker("scan")              # nor the look picker
            if target[0] == game:
                # overlay on the game screen: it must not be in the screenshot, only a sound
                if ov.visible:
                    ov.hide()
                gate.play("scan")
            else:
                place_overlay(target)
                ov.show_scanning()
        except Exception:
            log(traceback.format_exc())
        app.after(34, scans.put, True)       # two frames later, so the feedback is on screen

    def scan_thread():
        while True:
            scans.get()
            scan()

    def scan():
        engine = state["engine"]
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
            state["capturing"] = False
            sure = is_sure(res)
            ms = (time.perf_counter() - t0) * 1000
            events.put(("result", res, sure, ms, frames, target, game))
            log("Scan: %s (%s, %d ms)" % (res[:2] if res else "-", "sure" if sure else "unsure", ms))
            if state["settings"].get("collect"):
                # after the result is on its way; a write error never disturbs the scan
                try:
                    kept = collect_shot(img, res, sure)
                except Exception as e:
                    log("Collecting screenshots failed: %s" % e)
                    kept = "error"
                if kept != "ok":
                    events.put(("collect_off", kept))
            if SAVE_DEBUG or not sure:
                os.makedirs(DEBUG_DIR, exist_ok=True)
                cv2.imencode(".png", img)[1].tofile(os.path.join(DEBUG_DIR, "screenshot.png"))
        except Exception as e:
            state["capturing"] = False
            log(traceback.format_exc())
            events.put(("error", str(e)))
        finally:
            state["capturing"] = False
            busy.release()

    def covers_game(ev):
        # True while a scan takes its screenshots and this event could bring the overlay into them
        if not state["capturing"] or ev[0] not in ("toggle", "last", "screen", "look", "pick", "nav", "update", "error"):
            return False
        if ev[0] == "nav" and not picker_open():
            return False                          # only moves on a page that is open anyway
        if ev[0] == "look" and len(ev) == 1 and not picker_open():
            return False                          # the look picker waits by itself
        game, target = monitors()
        return ev[0] == "screen" or target[0] == game

    def next_event():
        # an event held back during the screenshots comes before whatever the scan reports
        if state["held"] and not state["capturing"]:
            return state["held"].pop(0)
        return events.get_nowait()

    def menu_open():
        return ov.visible and ov.view in ("menu", "history")

    def view_below():
        # the view to come back to: the page or result on screen, also below a passing message
        if not ov.visible:
            return None
        if ov.view in ("menu", "history", "result"):
            return ov.last
        shown = state.get("passing")
        return shown[1] if shown and shown[0] is ov.last else None

    def bring_back(back):
        if back[0] in PAGES:
            show_page()                           # rebuilt: values may have changed
        else:
            ov.replay(back)

    def passing(back, seconds, *a, **kw):
        # a message for a few seconds; then the view `back` again, if there was one and nothing else came
        move_abort("message")
        nav_cancel(state["nav"])
        ov.show_message(*a, seconds=None if back else seconds, **kw)
        state["passing"] = shown = (ov.last, back)
        if back:
            def again():
                if state["passing"] is shown and ov.visible and ov.last is shown[0]:
                    state["passing"] = None
                    bring_back(back)
            app.after(int(seconds * 1000), again)

    def show_last():
        # Ctrl+F9: switches between the last result and the page it took the place of (menu or history), without a screenshot; never hides
        back = view_below()
        move_abort("last result")
        game, target = monitors(refresh=True)
        place_overlay(target)
        if not state["last"]:
            passing(back, 2 if back else 3, tr("no_scan_yet"), tr("no_scan_sub"), AMBER)
            log("Overlay: no scan yet")
            return
        state["picker_menu"] = False              # chosen by key: it stays when the look picker closes
        if ov.visible and ov.view == "result":
            show_page()
            log("Overlay: %s" % state["nav"]["page"])
            return
        nav_cancel(state["nav"])
        e = state["last"]
        gate.swap = {"sure": "open", "unsure": "open"}   # nothing new was recognized
        try:
            ov.show_result(e["res"], e["sure"], e["ms"], e["thumb"], e["frames"], seconds=None)
        finally:
            gate.swap = {}
        log("Overlay: last result")

    def collect_island(name):
        # a sure scan: the island goes into the history. Returns the note for the result or None
        added = history_add(state["hist"], name, time.time())
        if added == "added":
            save_history(state["hist"])
            refresh_history()
            log("History: added %s (%d)" % (name, len(state["hist"])))
        elif added == "full":
            log("History: full, %s not added" % name)
            return tr("note_full", n=HISTORY_MAX)
        return None

    def switch_look(key=None):
        # Ctrl+F10 or Shift+Up/Down with the picker open, Ctrl+F1..F8, a click in the picker or the tray menu:
        # next or chosen look, remembered in settings.json, at once
        chosen = key or skins.next_look(state["settings"].get("skin", skins.DEFAULT))
        back = view_below()
        move_abort("skin")
        nav_cancel(state["nav"])
        state["settings"]["skin"] = chosen
        save_settings(state["settings"])
        active = ov.switch(chosen)
        tray.look = active
        picker = state.get("picker")
        if picker is not None and picker.visible:
            # the picker marks the new look; no name to wait for, an open view is back at once
            picker.set_active(active)
            picker.touch()
            if back:
                bring_back(back)
            picker.set_active(ov.key)         # showing the view again may have fallen back to Classic
            return
        # a view that was open comes back in the new look
        passing(back, 2 if back else 3, tr("look_title"), "%s\n%s" % (skins.title(active), tr("look_hint")), CYAN,
                kind="switch")

    def ctrl_prefix():
        return tr("menu_last").split("\t")[-1][:-2]       # "Ctrl+" or "Strg+"

    def picked(key):
        # click on a tile of the look picker
        log("Look picker: click %s" % key)
        switch_look(key)

    def picker_closed(why):
        state["picker_open"] = False
        log("Look picker: closed (%s)" % why)
        if state.pop("picker_menu", False):
            # the menu was only opened for the picker to dock to (a scan may have put a result there)
            back = view_below()
            if ov.visible and ov.view in ("menu", "history", "message") and not (back and back[0] == "show_result"):
                ov.hide()
                state["nav"] = new_nav()
                log("Overlay: hidden (look picker)")

    def open_picker():
        # Ctrl+F10: all looks at once; Ctrl+F1..F8 or a click chooses one
        picker = state.get("picker")
        ctrl = ctrl_prefix()
        if picker is None:
            n = min(len(HOTKEY_PICK), len(skins.KEYS))
            looks = [(k, skins.title(k), skins.preview(k), "%sF%d" % (ctrl, i + 1) if i < n else "")
                     for i, k in enumerate(skins.KEYS)]
            texts = {"title": tr("picker_title"), "hint": tr("picker_hint", keys="%sF1-F%d" % (ctrl, n)),
                     "next": tr("picker_next", combo=ctrl + "F10"), "active": tr("picker_active")}
            picker = state["picker"] = LookPicker(tk, app, looks, texts, on_pick=picked,
                                                  on_timeout=lambda: picker_closed("timeout"))
        game, target = monitors(refresh=True)
        if busy.locked() and target[0] == game:
            # a scan of the game screen is running: open once its screenshots are taken
            if not state.get("picker_waits"):
                state["picker_waits"] = True
                log("Look picker: waits for the scan")
            app.after(100, open_picker)
            return
        state["picker_waits"] = False
        aborted = move_abort("look picker")
        side = place_overlay(target)
        if aborted and menu_open():
            show_page()
        if not ov.visible:
            # something to dock to, and the looks are seen on real content at once
            state["nav"] = new_nav()
            show_page()
            state["picker_menu"] = True
            log("Overlay: menu (look picker)")
        picker.show(target[0], side, ov.key, work=ov.area, overlay=ov.rect(), pos=ov.pos)
        state["picker_open"] = True
        log("Look picker: open")

    def close_picker(why):
        picker = state.get("picker")
        if picker is not None and picker.visible:
            picker.hide()
            picker_closed(why)
            if state["nav"]["confirm"]:
                nav_cancel(state["nav"])          # the key that closed the picker also answers the question below it
                if menu_open():
                    show_page()

    def picker_open():
        return state.get("picker") is not None and state["picker"].visible

    def navigate_picker(key):
        # an arrow key while the look picker is open; the page below it does not move
        if key == "down":
            switch_look()
        elif key == "up":
            switch_look(skins.prev_look(state["settings"].get("skin", skins.DEFAULT)))
        elif key == "left":
            close_picker("Shift+Left")

    def overlay_screen():
        # number of the screen the overlay sits on
        return screen_number(tl.sct.monitors[1:], ov.spot[0])

    def reset_position():
        nr = overlay_screen()
        if state["positions"].pop(str(nr), None) is None:
            log("Overlay position: already default (screen %s)" % nr)
        else:
            if state["positions"]:
                state["settings"]["positions"] = state["positions"]
            else:
                state["settings"].pop("positions", None)
            save_settings(state["settings"])
            log("Overlay position: reset (screen %s)" % nr)
        place_overlay(monitors()[1])

    def move_begin():
        # the overlay is grabbed; where it goes stays provisional until it is saved
        if state["pending"] is None:
            if overlay_screen() is None:
                place_overlay(monitors(refresh=True)[1])      # its screen is gone
            nr, home = overlay_screen(), ov.spot
            state["pending"] = (nr, state["positions"].get(str(nr)) or position_of(ov.area, ov.rect()), home)
        state["step"] = None
        log("Overlay position: moving (screen %s)" % state["pending"][0])

    def move_to(rect):
        # only the window moves, the page is not drawn again
        nr, _, home = state["pending"]
        pos = position_of(ov.area, rect)
        state["pending"] = (nr, pos, home)
        ov.place(home[0], pos["ax"], pos=pos)

    def move_key(key, repeated=False):
        # a key only repeats after its own press moved the overlay, not the one that opened the page
        if repeated and (not state["step"] or state["step"][0] != key):
            return
        state["step"] = (key, state["step"][1] + 1 if repeated else 0)
        move_to(moved(ov.area, ov.rect(), key, move_step(state["step"][1])))

    def move_drag(phase, x, y):
        # the left mouse button on the page "Move overlay"; nothing else in the overlay takes the mouse
        rect = ov.rect()
        if state["pending"] is None or not menu_open() or not rect or phase == "release":
            state["drag"] = None
        elif phase == "press":
            state["drag"] = (x - rect[0], y - rect[1])
        elif state["drag"]:
            move_to(kept_inside(ov.area, (x - state["drag"][0], y - state["drag"][1]) + tuple(rect[2:])))
    ov.on_drag = move_drag

    def move_end():
        pending = state["pending"]
        state["pending"] = state["step"] = state["drag"] = None
        return pending

    def move_abort(reason):
        # every way out of the page "Move overlay" but saving: the overlay is back where it was
        pending = move_end()
        if pending is None:
            return False
        nav = state["nav"]
        nav_cancel(nav)
        if nav["page"] == "move":
            nav["page"], nav["item"] = "menu", MENU_ITEMS.index("move")
        log("Overlay position: discarded (%s)" % reason)
        place_overlay(pending[2])
        return True

    def move_save():
        nr, pos, _ = move_end()
        state["positions"][str(nr)] = pos
        state["settings"]["positions"] = state["positions"]
        save_settings(state["settings"])
        log("Overlay position: saved (screen %s: %s %d, %s %d)" % (nr, pos["ax"], pos["dx"], pos["ay"], pos["dy"]))

    def menu_info():
        # everything the menu and the history page show besides the islands, in the user's language
        def key(name):
            return tr(name).split("\t")[-1]
        ctrl = ctrl_prefix()
        screen = state["settings"].get("screen", "auto")
        if screen == "auto":
            where = tr("status_auto")
        elif screen == "game":
            where = tr("status_game")
        else:
            where = "%s/%d" % (screen, max(1, state.get("screens", 1)))
        nav, count = state["nav"], len(state["hist"])
        sort = state["settings"].get("history_sort")
        sort = sort if sort in SORTS else "old"
        sound = tr("status_on") if gate.on else tr("status_off")
        items = [("history", "%d/%d" % (count, HISTORY_MAX), None), ("skin", skins.title(ov.key), ctrl + "F10"),
                 ("screen", where, key("menu_screen")),
                 ("move", tr("move_custom" if str(overlay_screen()) in state["positions"] else "move_default"), None),
                 ("sounds", sound, None)]
        items = [{"id": i, "label": tr("item_" + i), "value": v, "key": k,
                  "selected": nav["page"] == "menu" and n == nav["item"]} for n, (i, v, k) in enumerate(items)]
        if nav["page"] == "move":
            items = [{"id": i, "label": tr("move_" + i), "value": tr("move_on") if i == "go" and nav["grab"] else None,
                      "key": None, "selected": n == nav["move"]} for n, i in enumerate(MOVE_ACTIONS)]
        clear = (tr("hist_clear"), tr("hist_clear_ask", n=count), tr("hist_clear_ask2"))[nav["confirm"]]
        actions = [("sort", tr("hist_sort"), tr("sort_" + sort), 0), ("clear", clear, None, nav["confirm"])]
        shift = key("menu_screen")[:-3]                   # "Shift+" or "Umschalt+"
        return {"page": nav["page"], "title": tr("move_title" if nav["page"] == "move" else "menu_title"), "items": items,
                "history": {"count": count, "max": HISTORY_MAX, "sort": sort, "sort_label": tr("sort_" + sort),
                            "length": state["hist_view"][1],
                            "actions": [{"id": i, "label": lb, "value": v, "confirm": cf,
                                         "selected": nav["page"] == "history" and n == nav["action"]}
                                        for n, (i, lb, v, cf) in enumerate(actions)],
                            "empty": (tr("hist_empty"), tr("hist_empty_sub"))},
                "keys": [("F9", tr("key_scan")), (key("menu_last"), tr("key_last")), ("F10", tr("nav_done" if nav["grab"] else "key_close"))],
                "nav": [(shift + "\u2191\u2193\u2190\u2192", tr("nav_move")), ("F10", tr("nav_done"))] if nav["grab"] else
                       [(shift + "\u2191\u2193", tr("nav_select")), (shift + "\u2192", tr("nav_open")),
                        (shift + "\u2190", tr("nav_back"))],
                "status": [(tr("status_look"), skins.title(ov.key)), (tr("status_screen"), where),
                           (tr("status_sound"), sound)]
                + ([(tr("status_collect"), "%d/%d" % (collect_usage(collect_dir())[0], COLLECT_MAX_FILES))]
                   if state["settings"].get("collect") else []),
                "version": "v" + APP_VERSION}

    def show_page():
        # the page state["nav"] stands on; stays open
        if state["nav"]["page"] == "history":
            ov.show_history(state["hist_view"][0], seconds=None, menu=menu_info())
        else:
            ov.show_menu(menu_info())

    def ask_expired(n):
        if state["ask"] == n and state["nav"]["confirm"]:
            nav_cancel(state["nav"])
            if menu_open():
                show_page()

    def navigate(key):
        # an arrow key on the open page; items with a key or a tray entry of their own do the same as those
        if not menu_open():
            return
        nav = state["nav"]
        on_menu = nav["page"] == "menu"
        effect = nav_step(nav, key, len(state["hist"]))
        state["ask"] += 1                         # a question asked before has been answered
        if isinstance(effect, tuple):
            move_key(effect[1])
            return
        if on_menu and (effect in MENU_ITEMS or effect == "grab"):
            log("Menu: %s" % ("move" if effect == "grab" else effect))
        if effect in ("skin", "screen", "sounds"):
            events.put(("look" if effect == "skin" else effect,))
            return
        if effect == "close":
            ov.hide()
            state["nav"] = new_nav()
            log("Overlay: hidden")
            return
        if effect == "ask":
            log("History: clear asked (%d/2)" % nav["confirm"])
            app.after(CLEAR_SECONDS * 1000, ask_expired, state["ask"])
        elif effect == "sort":
            sort = state["settings"].get("history_sort", "old")
            state["settings"]["history_sort"] = next_sort(sort if sort in SORTS else "old")
            save_settings(state["settings"])
            refresh_history()
            log("History: sort %s" % state["settings"]["history_sort"])
        elif effect == "clear":
            n = history_clear(state["hist"])
            save_history(state["hist"])
            refresh_history()
            log("History: cleared (%d)" % n)
        elif effect == "grab":
            if on_menu:
                log("Overlay: move")
            move_begin()
        elif effect == "move_save":
            move_save()
        elif effect == "move_cancel":
            move_abort("cancel")
        elif effect == "move_reset":
            move_end()
            reset_position()
        elif effect in ("history", "back"):
            log("Overlay: %s" % nav["page"])
        if effect:
            show_page()

    def toggle_overlay():
        # F10: closes the look picker first; lets go of a grabbed overlay; then hides a visible one, otherwise shows the menu
        if picker_open():
            close_picker("F10")
            return
        if nav_done(state["nav"]):
            state["step"] = None
            show_page()
            log("Overlay position: placed")
            return
        move_abort("F10")
        state["nav"] = new_nav()
        if ov.visible:
            ov.hide()
            log("Overlay: hidden")
            return
        game, target = monitors(refresh=True)
        place_overlay(target)
        show_page()
        log("Overlay: menu")

    def switch_screen():
        # Shift+F10: next screen, remembered in settings.json
        back = view_below()
        move_abort("screen")
        monitors(refresh=True)
        count = len(tl.sct.monitors[1:])
        screen = next_screen(state["settings"].get("screen", "auto"), count)
        state["settings"]["screen"] = screen
        save_settings(state["settings"])
        game, target = monitors()
        side = place_overlay(target)
        if picker_open() and busy.locked() and target[0] == game:
            close_picker("scan")                  # never onto the game screen while it is captured
        elif picker_open():
            state["picker"].place(target[0], side, work=ov.area, overlay=ov.rect(), pos=ov.pos)
            state["picker"].touch()
        if screen == "auto":
            sub = tr("screen_auto")
        elif screen == "game":
            sub = tr("screen_game")
        else:
            sub = tr("screen_n", n=screen, total=count)
        log("Overlay screen: %s" % screen)
        passing(back, 2 if back else 3, tr("screen_title"), "%s\n%s" % (sub, tr("screen_hint")), CYAN, kind="switch")

    def after_intro():
        pass

    def guard_focus():
        # Tk activates its windows when it shows them; whatever was in front (the game)
        # gets the foreground back at once. The tray menu and message boxes are not Tk windows.
        fg, pid, cls = foreground_info()
        if not fg:
            return
        if pid != os.getpid():
            state["front"] = fg
        elif cls == "TkTopLevel" and state.get("front") and give_back_foreground(state["front"]):
            state["focus_back"] = state.get("focus_back", 0) + 1
            if state["focus_back"] in (1, 10, 100):
                log("Foreground given back (%d)" % state["focus_back"])

    def pump():
        guard_focus()
        try:
            while True:
                ev = next_event()
                if covers_game(ev):
                    state["held"].append(ev)
                    continue
                if ev[0] == "quit":
                    reason = ev[1]
                    log("Exited (%s)" % reason)
                    move_abort("quit")
                    try:
                        keyboard.unhook_all()
                    except Exception:
                        pass
                    if reason not in ("update", "uninstall"):
                        gate.play("quit")
                    ov.hide()
                    if state.get("picker") is not None:
                        state["picker"].destroy()
                    if reason in ("update", "uninstall"):
                        tray.close()                     # icon gone at once, no notification
                    else:
                        # a new start may begin at once; the icon stays a few seconds so that
                        # Windows names the tool as sender of the goodbye notification
                        release_single_instance()
                        if tray.notify_on:
                            tray.notify(tr("notify_quit"))
                            state["linger"] = 4.0
                    ov.dispose()
                    app.destroy()
                    return
                elif ev[0] == "uninstall":
                    if run_uninstall(silent=False, from_running=True):
                        events.put(("quit", "uninstall"))
                elif ev[0] == "loaded":
                    engine = state["engine"]
                    # one action per press, also while the key is held (see HotkeyWatcher)
                    names = {"scan": HOTKEY_SCAN, "last": HOTKEY_LAST,
                             "look": HOTKEY_LOOK, "toggle": HOTKEY_TOGGLE, "screen": HOTKEY_SCREEN}
                    for i in range(min(len(HOTKEY_PICK), len(skins.KEYS))):
                        names["pick%d" % i] = HOTKEY_PICK[i]          # direct keys of the look picker
                    for k in HOTKEY_NAV:
                        names["nav_" + k] = HOTKEY_NAV[k]             # arrow keys of the menu and the look picker
                    watcher = HotkeyWatcher({combo: action for action, combo in names.items()},
                                            key_scan_codes(keyboard), modifier_down)

                    def on_key(e, watcher=watcher, names=names):
                        try:
                            if e.is_keypad:
                                return                    # shares its scan codes with the arrow keys, is never one
                            action = watcher.feed(e.event_type == "down", e.scan_code, e.name, e.time)
                            nav = state["nav"]
                            if watcher.repeat and watcher.repeat.startswith("nav_") and nav["page"] == "move" \
                                    and nav["grab"] and ov.visible and ov.view == "menu":
                                events.put(("nav_repeat", watcher.repeat[4:]))      # held: goes on moving, and faster
                                return
                            if action and action.startswith("pick") and not state.get("picker_open"):
                                return                    # direct keys only act while the picker is open
                            if action and action.startswith("nav_") and not (
                                    state.get("picker_open") or ov.visible and ov.view in ("menu", "history")):
                                return                    # arrow keys only act, and are only logged, on an open page or picker
                            if action:
                                log("Hotkey: %s" % "+".join(k.capitalize() if k in HotkeyWatcher.MODIFIERS
                                                            else k.upper() for k in names[action].split("+")))
                                events.put(("pick", int(action[4:])) if action.startswith("pick") else
                                           ("nav", action[4:]) if action.startswith("nav_") else (action,))
                        except Exception:
                            log(traceback.format_exc())
                    keyboard.hook(on_key)
                    status = tr("islands_ready", n=len(engine.names)) if engine.names else tr("no_island_data")
                    log("Ready: %s" % status)
                    tray.set_state(tr("tray_ready") if engine.names else status)
                    note = tr("notify_updated", v="v" + APP_VERSION) if updated else tr("notify_ready")
                    if state["settings"].get("collect"):
                        note += " " + tr("notify_collect")       # nobody collects without knowing
                    tray.notify(note)
                    if ov.intro_running():
                        ov.finish_intro(status)
                    else:
                        ov.show_message(tr("ready"), "%s\n%s" % (status, tr("hotkeys_msg")), CYAN, kind="ready")
                elif ev[0] == "scan":
                    start_scan()
                elif ev[0] == "last":
                    show_last()
                elif ev[0] == "look":
                    if len(ev) > 1 or picker_open():
                        switch_look(ev[1] if len(ev) > 1 else None)    # tray menu, or Ctrl+F10 in the picker
                    else:
                        open_picker()
                elif ev[0] == "nav":
                    if picker_open():
                        navigate_picker(ev[1])
                    else:
                        navigate(ev[1])
                elif ev[0] == "nav_repeat":
                    if state["pending"] is not None and state["nav"]["grab"] and menu_open() and not picker_open():
                        move_key(ev[1], repeated=True)
                elif ev[0] == "pick":
                    if picker_open() and ev[1] < len(skins.KEYS):
                        switch_look(skins.KEYS[ev[1]])
                elif ev[0] == "sounds":
                    # menu switch, remembered in settings.json
                    ov.set_sounds(not gate.on)
                    tray.sounds_on = gate.on
                    state["settings"]["sounds"] = gate.on
                    save_settings(state["settings"])
                    log("Sounds: %s" % ("on" if gate.on else "off"))
                    if menu_open():
                        show_page()
                elif ev[0] == "collect":
                    # tray switch: keep every F9 screenshot in Pictures\\SoT Map Analyzer
                    on = not state["settings"].get("collect")
                    state["settings"]["collect"] = on
                    save_settings(state["settings"])
                    tray.collect_on = on
                    log("Collecting screenshots: %s (%s)" % ("on" if on else "off", collect_dir()))
                    if on:
                        tray.notify(tr("notify_collect"))
                    if menu_open():
                        show_page()
                elif ev[0] == "collect_off":
                    # limit reached or the folder cannot be written: switch off and say so
                    state["settings"]["collect"] = False
                    save_settings(state["settings"])
                    tray.collect_on = False
                    log("Collecting screenshots switched off: %s" % ev[1])
                    tray.notify(tr("notify_collect_full") if ev[1] == "full" else tr("notify_collect_error"), always=True)
                    if menu_open():
                        show_page()
                elif ev[0] == "collect_open":
                    try:
                        os.makedirs(collect_dir(), exist_ok=True)
                        os.startfile(collect_dir())
                    except Exception as e:
                        log("Screenshot folder not opened: %s" % e)
                elif ev[0] == "toggle":
                    toggle_overlay()
                elif ev[0] == "screen":
                    switch_screen()
                elif ev[0] == "notify":
                    # menu switch, remembered in settings.json
                    tray.notify_on = not tray.notify_on
                    state["settings"]["notify"] = tray.notify_on
                    save_settings(state["settings"])
                    log("Notifications: %s" % ("on" if tray.notify_on else "off"))
                elif ev[0] == "running":
                    tray.notify(tr("notify_running"))
                elif ev[0] == "update":
                    text = tr("update_installing", v=ev[1])
                    if ov.intro_running():
                        ov.finish_intro(text)
                    passing(view_below(), OVERLAY_SECONDS, "UPDATE", "%s\n%s" % (ev[1], tr("update_restart")), CYAN,
                            kind="update")
                    app.after(2500, install_update, ev[1:])
                elif ev[0] == "update_failed":
                    log("Update %s: setup ended (exit code %s) without closing the analyzer, not installed;"
                        " next try for this version in 24 h at the earliest" % (ev[1], ev[2]))
                    lock = state.pop("update_lock", None)
                    if lock is not None:
                        lock.close()
                    busy.release()
                elif ev[0] == "error":
                    tray.set_state(tr("error"))
                    if ov.intro_running():
                        ov.finish_intro(tr("error_log"))
                    back = view_below()
                    if state.pop("menu_open", False):     # the scan failed: as after "nothing found"
                        back = ("show_menu",)             # the page itself is in state["nav"]
                    passing(back, OVERLAY_SECONDS, tr("error"), ev[1], RED, kind="error")
                elif ev[0] == "result":
                    engine = state["engine"]
                    _, res, sure, ms, frames, target, game = ev
                    move_abort("result")
                    place_overlay(target)
                    # a result stays until it is closed; a message passes, then an open menu comes back
                    back = ("show_menu",) if state.pop("menu_open", False) else None
                    if not engine.names:
                        passing(back, OVERLAY_SECONDS, tr("no_maps"), tr("no_maps_sub"), RED, ms, kind="error")
                    elif not res or res[0][0] < 8:
                        passing(back, OVERLAY_SECONDS, tr("no_map_found"),
                                tr("no_map_sub", w=game["width"], h=game["height"], x=game["left"], y=game["top"]),
                                AMBER, ms, kind="none")
                    else:
                        thumb = engine.thumbs[engine.names.index(res[0][1])]
                        state["last"] = scan_entry(res, sure, ms, thumb, frames)
                        ov.show_result(res, sure, ms, thumb, frames, seconds=None,
                                       note=collect_island(res[0][1]) if sure else None)
        except queue.Empty:
            pass
        app.after(8, pump)

    log("Start. Game monitor %dx%d at %d/%d, overlay monitor %dx%d at %d/%d" % (
        game0["width"], game0["height"], game0["left"], game0["top"],
        omon0["width"], omon0["height"], omon0["left"], omon0["top"]))
    tray = Tray(events, state["settings"].get("notify", True) is not False,
                [(k, skins.title(k)) for k in skins.KEYS], ov.key, gate.on,
                state["settings"].get("collect") is True)
    try:
        if SHOW_INTRO:
            ov.start_intro(game0, after_intro)
        threading.Thread(target=load, daemon=True).start()
        threading.Thread(target=update_worker, daemon=True).start()
        threading.Thread(target=scan_thread, name="scan", daemon=True).start()
        pump()
        app.mainloop()
        tray.close(linger=state.get("linger", 0.0))
    finally:
        tray.close()                             # the icon must not stay behind, also after a crash


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log(traceback.format_exc())
        message_box(tr("msg_crashed", log=LOG_FILE), error=True)
