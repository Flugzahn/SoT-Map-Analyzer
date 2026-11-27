# -*- coding: utf-8 -*-
"""Frame chain for Tk animations: calls fn(t_ms) on a fixed step with the target time.

Late callbacks skip frames instead of catching up (Tk's after() on Windows has a
resolution of about 15.6 ms). stop() ends every chain of this instance; a late
callback of an old generation draws nothing.
"""
import time

CLOCK = time.monotonic          # seconds


class FrameChain:
    def __init__(self, root):
        self.root = root
        self.generation = 0
        self.jobs = {}              # chain number -> pending after id
        self.count = 0
        self.skipped = 0            # frames skipped because a callback came late
        self.frames = 0

    def start(self, step_ms, fn):
        """Draws frame 0 at once, then every step_ms. fn returns False to end the chain."""
        step_ms = max(1, int(step_ms))
        self.count += 1
        chain = self.count
        gen = self.generation
        t0 = CLOCK()
        self._tick(chain, gen, t0, step_ms, fn, 0)
        return chain

    def _tick(self, chain, gen, t0, step_ms, fn, target):
        self.jobs.pop(chain, None)
        if gen != self.generation:
            return
        now = (CLOCK() - t0) * 1000.0
        if now - target > step_ms:
            late = int((now - target) // step_ms)
            self.skipped += late
            target += late * step_ms
        self.frames += 1
        if fn(target) is False:
            return
        if gen != self.generation:          # fn itself called stop()
            return
        nxt = target + step_ms
        delay = max(0, int(round(nxt - (CLOCK() - t0) * 1000.0)))
        self.jobs[chain] = self.root.after(delay, self._tick, chain, gen, t0, step_ms, fn, nxt)

    def stop(self):
        """Cancels all chains of this instance and starts a new generation."""
        self.generation += 1
        for job in list(self.jobs.values()):
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        self.jobs.clear()
