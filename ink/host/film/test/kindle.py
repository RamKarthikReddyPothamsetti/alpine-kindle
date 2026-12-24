"""A pretend Kindle at the end of a pretend line, for the player alone. It keeps the pictures, runs the clock and shows them as ink/core/film.c does, and notes what went wrong.
The line: `speed(seconds since the start)` says how many bytes a second it carries now; `delay` is one way, in seconds."""
import collections, os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import player
from dots import unpack

LEAD = 94                                         # ms: half of the time a dot needs


class Kindle:
    def __init__(self, loop, speed=lambda t: 5e6, delay=.004, lose=()):
        self.loop, self.speed, self.delay, self.lose, self.born = loop, speed, delay, set(lose), time.monotonic()
        self.queue, self.sending, self.player, self.store, self.stream, self.size, self.closed = collections.deque(), False, None, collections.deque(), None, 0, False
        self.place, self.since, self.runs, self.speed_now = 0, 0, False, 1
        self.shown, self.left, self.dry, self.late, self.moments, self.bytes, self.streams, self.first, self.jumps, self.unsaid = 0, 0, 0, [], [], 0, 0, None, [], 0
        self.expected, self.last, self.fresh, self.pictures, self.behind, self.stops = 0, {}, 0, 0, [], 0
        self.tick()

    # the line
    def send(self, type, m):
        self.queue.append((type, m)); self.bytes += len(m) + 6
        if not self.sending: self.carry()
    def carry(self):
        self.sending = bool(self.queue)
        if not self.sending: return
        now = self.speed(time.monotonic() - self.born)
        if now < 100: self.loop.after(.05, self.carry); return
        type, m = self.queue.popleft(); self.loop.after((len(m) + 6) / now, self.carry); self.loop.after((len(m) + 6) / now + self.delay, lambda: self.closed or self.comes(type, m))
    def back(self, call): self.loop.after(self.delay, lambda: self.closed or call())

    # what comes
    def comes(self, type, m):
        if type == player.FILM:
            self.stream, self.fields, self.over, _, self.w, self.h, self.length = struct.unpack("<BBBBHHI", m); self.size = self.w * self.h // 8 // self.fields
            self.store.clear(); self.last = {k: bytearray(self.size) for k in range(self.fields)}; self.expected = 0; self.streams += 1; self.first = None; self.prime = self.fields; self.fresh = 0; self.told = time.monotonic()
        elif type == player.PICTURE:
            stream, k, _, n, ms = struct.unpack_from("<BBHII", m)
            if stream != self.stream: return
            if n in self.lose: self.lose.discard(n); return
            if n != self.expected: return self.back(lambda: self.player.lost(stream))
            self.expected += 1; self.pictures += 1
            if unpack(m[12:], self.last[k]) != self.size: raise RuntimeError("a picture of a wrong size")
            self.store.append((ms, n, k)); self.fresh += len(m)
            if len(self.store) * self.size > self.player.place.room * 1024: raise RuntimeError("more pictures than there is room for")
            if self.first is None: self.first = time.monotonic()
            if self.fresh > 16384 or time.monotonic() - self.told > .25: self.confirm()
        elif type == player.CLOCK:
            stream, runs, speed, ms, _ = struct.unpack("<BBHIB", m)
            if stream != self.stream: return
            off, now = ms - self.at(), time.monotonic()
            if self.runs and runs and off < -20:                   # held up on the way? only if all say so for a while
                self.behind.append((now, off)); self.behind = [b for b in self.behind if now - b[0] < 1.5]
                if now - self.behind[0][0] < 1.2 or len(self.behind) < 3: return
                off = max(b[1] for b in self.behind); ms = self.at() + off
            self.behind = []; self.stops += self.runs and not runs
            if self.runs and runs: self.jumps.append(off)
            self.runs, self.speed_now, self.since, self.place = bool(runs), speed / 100, now, ms
    def confirm(self):
        self.fresh = 0; self.told = time.monotonic(); a = (self.stream, self.expected - 1, self.shown, self.left); self.back(lambda: self.player.got(*a))
    def at(self): return self.place + ((time.monotonic() - self.since) * 1000 * self.speed_now if self.runs else 0)
    def tick(self):
        if self.closed: return
        self.loop.after(.005, self.tick)
        if self.stream is None: return
        if time.monotonic() - self.told > 1: self.confirm()
        while self.store and (self.prime or (self.runs and self.store[0][0] - LEAD <= self.at())):
            ms, n, k = self.store.popleft(); late = self.at() - (ms - LEAD)
            if self.prime:
                self.prime -= 1; self.shown += 1
                if not self.prime: self.confirm()
                continue
            if late > 200 and len(self.store) >= self.fields: self.left += 1; continue
            self.shown += 1; self.late.append(late); self.moments.append(time.monotonic())
        if self.runs and not self.store and not self.player.finished(): self.dry += 5
