# -*- coding: utf-8 -*-
"""Sounds for the looks: base class SoundBase and the synthesis helpers.

Only numpy (and winsound on Windows). No sound files: every sound is computed.
All helpers work on float arrays in -1..1; normalize() turns the result into int16.
"""
import io
import math
import threading
import wave

import numpy as np

RATE = 44100
NAMES = ("ready", "scan", "sure", "unsure", "none", "open", "close", "switch", "quit", "accent")
REQUIRED = ("ready", "scan", "sure", "unsure")
DEFAULT_VOLUME = 70     # volume (0..100) when settings.json sets none
TARGET_PEAK = 0.89      # peak of a look's loudest sound at volume 100 (-1 dBFS)


class _Player:
    """The one sound worker of the program, shared by every look: the newest request wins.
    play() puts a sound into a single "next" slot (replacing whatever waits there) and
    returns at once. The worker plays it synchronously with PlaySound(bytes, SND_MEMORY |
    SND_NODEFAULT); a running sound is not cut off (SND_MEMORY does not work with SND_ASYNC,
    and SND_PURGE is not reliable). After an error it stays silent for the session."""

    def __init__(self):
        self.slot = None
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.thread = None
        self.mute = False
        self.log = lambda *a: None

    def play(self, wav):
        if self.mute:
            return
        with self.lock:
            self.slot = wav
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, name="sound", daemon=True)
                self.thread.start()
        self.wake.set()

    def _run(self):
        try:
            import winsound
        except ImportError:
            return
        while True:
            self.wake.wait()
            with self.lock:
                wav, self.slot = self.slot, None
                self.wake.clear()
            if wav is None:
                continue
            try:
                winsound.PlaySound(wav, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            except Exception as e:
                self.log("Sound off for this session: %s" % e)
                self.mute = True
                return


PLAYER = _Player()


class SoundBase:
    """A look subclasses this and only sets SOUNDS = {name: function}.

    On creation every sound is computed once (WAV bytes with the volume applied and the
    fades checked, see edge_fade). All sounds of a look share one gain (look_gain) that
    brings the loudest of them to TARGET_PEAK; the volume scales from there. play(name)
    hands the sound to the shared PLAYER and returns at once. Use it from the Tk thread only."""
    SOUNDS = {}

    def __init__(self, settings=None, log=None):
        settings = settings or {}
        self.on = bool(settings.get("sound", True))
        self.volume = max(0, min(100, int(settings.get("volume", DEFAULT_VOLUME))))
        if log:
            PLAYER.log = log
        self._raw = {}
        self._gain = None
        self._wav = {}
        if not self.on or self.volume == 0:
            return
        for name in self.SOUNDS:
            x = self.samples(name)
            if x is not None:
                self._wav[name] = wav_bytes(x)

    def factor(self, volume=None):
        v = self.volume if volume is None else volume
        return (v / 100.0) ** 2

    def _faded(self, name):
        if name not in self._raw:
            self._raw[name] = edge_fade(np.asarray(self.SOUNDS[name](), dtype=np.int16).astype(np.float32) / 32767.0)
        return self._raw[name]

    @property
    def gain(self):
        if self._gain is None:
            self._gain = look_gain([self._faded(n) for n in self.SOUNDS])
        return self._gain

    def samples(self, name, volume=None):
        """The sound as float32 (-1..1) scaled by the look's gain and (volume/100)**2; None if
        it does not exist."""
        if name not in self.SOUNDS:
            return None
        return self._faded(name) * np.float32(self.gain * self.factor(volume))

    def play(self, name):
        if name not in NAMES:
            raise ValueError("unknown sound name %r" % (name,))
        wav = self._wav.get(name)
        if wav is not None:
            PLAYER.play(wav)


def look_gain(sounds):
    """Gain that brings the loudest of the given float sounds to TARGET_PEAK (1.0 if all are
    silent), so a look keeps the loudness ratios between its sounds."""
    peak = max((float(np.max(np.abs(x))) for x in sounds if len(x)), default=0.0)
    return TARGET_PEAK / peak if peak > 0 else 1.0


# Every sound fades in and out over at least FADE_MS, counted from the first and to the
# last audible sample: leading or trailing silence does not count as a fade. A fade of
# FADE_MS (straight or cosine) reaches half the peak after FADE_MS / 2, so the loudest
# sample in that first and last stretch may be at most EDGE_LIMIT of the peak.
FADE_MS = 5.0
AUDIBLE = 0.01          # share of the peak from which a sample counts as audible
EDGE_LIMIT = 0.6        # half the peak plus some room for the wave shape


def _span(a):
    """(peak, first audible sample, last audible sample) of an absolute signal."""
    peak = float(a.max()) if len(a) else 0.0
    if peak <= 0:
        return 0.0, 0, -1
    on = np.nonzero(a > AUDIBLE * peak)[0]
    return peak, int(on[0]), int(on[-1])


def edges(x, ref=None):
    """(fade-in, fade-out): loudest sample in the first and last FADE_MS / 2 of audible
    sound, relative to the peak. Start, end and peak come from ref (default: x itself),
    so a faded copy can be measured against the sound it was made from."""
    a = np.abs(np.asarray(x, dtype=np.float64))
    peak, first, last = _span(np.abs(np.asarray(x if ref is None else ref, dtype=np.float64)))
    if peak <= 0:
        return 0.0, 0.0
    h = _n(FADE_MS / 2)
    return float(a[first:first + h].max() / peak), float(a[max(0, last - h + 1):last + 1].max() / peak)


def edge_fade(x):
    """Adds a FADE_MS cosine fade at the audible start and end where the sound itself fades
    faster. Sounds that already fade slowly enough stay untouched."""
    x = np.asarray(x, dtype=np.float32)
    fade_in, fade_out = edges(x)
    if fade_in <= EDGE_LIMIT and fade_out <= EDGE_LIMIT:
        return x
    peak, first, last = _span(np.abs(x))
    k = _n(FADE_MS)
    env = np.ones(len(x), dtype=np.float32)
    ramp = (0.5 - 0.5 * np.cos(np.pi * np.arange(k) / float(k))).astype(np.float32)
    if fade_in > EDGE_LIMIT:
        env[:first] = 0.0
        n = min(k, len(x) - first)
        env[first:first + n] *= ramp[:n]
    if fade_out > EDGE_LIMIT:
        env[last + 1:] = 0.0
        n = min(k, last + 1)
        env[last + 1 - n:last + 1] *= ramp[:n][::-1]
    return x * env


def wav_bytes(x):
    """float -1..1 or int16 -> WAV bytes (mono, 44.1 kHz, 16 bit)."""
    x = np.asarray(x)
    if x.dtype != np.int16:
        x = np.clip(np.round(x * 32767.0), -32768, 32767).astype(np.int16)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(x.tobytes())
    return b.getvalue()


# ----------------------------------------------------------------------------
# Synthesis helpers (float64, -1..1; finish with normalize() -> int16)
# ----------------------------------------------------------------------------
def _n(ms):
    return max(1, int(round(RATE * ms / 1000.0)))


def sine(freq, ms, phase=0.0):
    t = np.arange(_n(ms)) / float(RATE)
    return np.sin(2 * np.pi * freq * t + phase)


def glide(f0, f1, ms, kind="exp"):
    """Sweep from f0 to f1 Hz (kind 'exp' or 'lin')."""
    n = _n(ms)
    t = np.arange(n) / float(RATE)
    T = n / float(RATE)
    if kind == "lin" or f0 <= 0 or f1 <= 0:
        f = f0 + (f1 - f0) * t / T
    else:
        f = f0 * (f1 / float(f0)) ** (t / T)
    return np.sin(2 * np.pi * np.cumsum(f) / RATE)


def noise(ms, seed):
    return np.random.default_rng(seed).uniform(-1.0, 1.0, _n(ms))


def envelope(x, attack_ms, release_ms, shape="lin"):
    """Fade in and out; shape 'lin', 'exp' (fast decay) or 'cos'."""
    x = np.array(x, dtype=np.float64)
    n = len(x)
    a, b = min(n, _n(attack_ms)), min(n, _n(release_ms))
    env = np.ones(n)
    if a > 0:
        r = np.linspace(0.0, 1.0, a)
        env[:a] = (0.5 - 0.5 * np.cos(np.pi * r)) if shape == "cos" else r
    if b > 0:
        r = np.linspace(1.0, 0.0, b)
        if shape == "exp":
            r = (np.exp(4 * r) - 1) / (math.e ** 4 - 1)
        elif shape == "cos":
            r = 0.5 - 0.5 * np.cos(np.pi * r)
        env[n - b:] *= r
    return x * env


def _biquad(x, b0, b1, b2, a1, a2):
    y = np.zeros(len(x))
    x1 = x2 = y1 = y2 = 0.0
    for i, v in enumerate(np.asarray(x, dtype=np.float64)):
        o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, o
        y[i] = o
    return y


def lowpass(x, hz, q=0.7071):
    w = 2 * math.pi * hz / RATE
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    a0 = 1 + al
    return _biquad(x, (1 - c) / 2 / a0, (1 - c) / a0, (1 - c) / 2 / a0, -2 * c / a0, (1 - al) / a0)


def highpass(x, hz, q=0.7071):
    w = 2 * math.pi * hz / RATE
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    a0 = 1 + al
    return _biquad(x, (1 + c) / 2 / a0, -(1 + c) / a0, (1 + c) / 2 / a0, -2 * c / a0, (1 - al) / a0)


def echo(x, ms, gain=0.3, repeats=4):
    """Short comb filter: echoes every ms, each one quieter by gain. Makes the sound longer."""
    d = _n(ms)
    x = np.asarray(x, dtype=np.float64)
    y = np.zeros(len(x) + d * repeats)
    g = 1.0
    for k in range(repeats + 1):
        y[k * d:k * d + len(x)] += g * x
        g *= gain
    return y


def mix(*tracks):
    n = max(len(s) for s in tracks)
    y = np.zeros(n)
    for s in tracks:
        y[:len(s)] += s
    return y


def normalize(x, dbfs=-14.0):
    """Scales to a peak of dbfs, sets the first and last sample to 0, returns int16."""
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    peak = np.max(np.abs(x)) or 1.0
    y = x / peak * (10 ** (dbfs / 20.0))
    y[0] = 0.0
    y[-1] = 0.0
    return np.round(y * 32767).astype(np.int16)
