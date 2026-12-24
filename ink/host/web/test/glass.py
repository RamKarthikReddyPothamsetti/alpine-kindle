"""The film part of a pretend Ink, as ink/core/film.c does it: one place, one stream, a store of pictures, a clock; and what the app does with FILM: it gives the film the part of its rectangle that he sees (PROTOCOL.md, "Films")."""
import collections, struct, time
import players

LEAD, LATE, GOT_EVERY, BEHIND = 94, 200, 16384, 1.2         # as there
OLD = 5                                                     # seconds: so long can a word from before still come
FX, FY = (0, 1, 1, 0), (0, 1, 0, 1)
FLAGS = "steers wants sound silent texts says full live round".split()


def unpack(d, last):
    at = i = 0
    while i < len(d):
        c = d[i]; i += 1
        if c > 127: at += c - 127; continue
        n = c + 1; last[at:at + n] = (int.from_bytes(last[at:at + n], "big") ^ int.from_bytes(d[i:i + n], "big")).to_bytes(n, "big"); at += n; i += n
    return at


class Glass:
    def __init__(self, kindle):
        self.k, self.film, self.box, self.full, self.fields, self.rate, self.turned = kindle, None, None, False, 4, 21.0, 0      # film: the last FILM; box: the place on the glass, None: none
        self.shown, self.clocks, self.streams, self.captions, self.strange, self.lose = [], [], [], [], 0, set(); self.fps_left = 0; self.heard = self.unheard = 0; self.app = True; self.empties()
        self.wants, self.count, self.wished, self.stops, self.stopped, self.undone, self.slow = False, 0, -OLD, 0, -OLD, 0, 0      # wants: what the app knows of what he wants; count, wished: his last PLAYER; stops, stopped: his last STOP; undone: so often did a word of before set going what he had stopped; slow: every word of how it is comes so many seconds late
    def empties(self): self.stream, self.store, self.last, self.expected, self.prime, self.fresh, self.told = None, collections.deque(), {}, 0, 0, 0, 0; self.runs, self.speed, self.place, self.since, self.behind, self.on = False, 100, 0, time.time(), [], {}
    def say(self, type, m): self.k.cuts or self.k.later(time.time() + self.k.delay, lambda: self.k.door.tell(6, type, m))
    def at(self, now): return self.place + (now - self.since) * 10 * self.speed * self.runs

    # ---- the app ----
    def hears(self, m, late=False):
        """FILM: number, box, flags, speed, length, then what of the page lies over it, and the last thing that he did, as the computer knows it."""
        if self.slow and not late: self.k.later(time.time() + self.slow, lambda: self.hears(m, True)); return
        number = struct.unpack_from("<I", m)[0]; where, x, row, w, h = struct.unpack_from("<BHIHH", m, 4); flags, speed, length, n = struct.unpack_from("<HHIB", m, 15)
        old, self.film = self.film, {"number": number, "where": where, "x": x, "row": row, "w": w, "h": h, "speed": speed, "length": length, "over": [struct.unpack_from("<HHHH", m, 24 + 8 * i) for i in range(n)], **{f: bool(flags >> i & 1) for i, f in enumerate(FLAGS)}} if w else None
        if m[-1] == self.count % 256 or time.time() > self.wished + OLD: self.wants = bool(self.film and self.film["wants"])
        if not self.film: self.full = False
        elif self.film["full"] != bool(old and old["full"]): self.full = self.film["full"]
        self.lies(True)
    def part(self):
        """What he sees of it: (x, y in its rectangle, w, h, x and y on the glass)."""
        f, k = self.film, self.k
        if not f or not self.app: return None
        if self.full: return (0, 0, k.h, k.w, 0, 0) if self.turned else (0, 0, k.w, k.h, 0, 0)
        top, low = k.bars(); x, y = f["x"] - k.aside, f["row"] - k.place
        if f["where"]: l = k.layers[f["where"] - 1]; x, y, top, low = f["x"] + l["x"] - k.aside, f["row"] + l["y"], 0, 0
        a, b, c, d = max(0, x), max(top, y), min(k.w, x + f["w"]), min(k.h - low, y + f["h"])
        return (a - x, b - y, c - a, d - b, a, b) if c - a >= 64 and d - b >= 64 else None
    def lies(self, again=False):
        """After FILM, and whenever the paper has moved."""
        new = self.part(); f = self.film
        if again or new != self.box:
            if f: self.k.say(35, f["number"], *(new[:4] if new else (0, 0, 0, 0)), int(self.full))
        if new == self.box and not again: return
        same, self.box = new == self.box and getattr(self, "id", None) == (f and f["number"]), new; self.id = f and f["number"]
        if not same: self.empties(); self.places()
    def places(self):
        b, f = self.box, self.film; self.say(1, struct.pack("<HHBBHHB", b[2], b[3], self.turned * self.full, self.fields, int(self.rate * 10), 8192, f["number"] % 256) if b and f else bytes(11))
    def breaks(self): self.place, self.since, self.runs, self.stream = self.at(time.time()), time.time(), False, None      # the line is new, or it has gone
    def stands(self): self.place, self.since, self.runs = self.at(time.time()), time.time(), False; self.stops = (self.stops + 1) % 256; self.stopped = time.time(); self.say(5, bytes([self.stops]))      # at once, before the computer has heard of it
    def does(self, what, value=0):
        if what == 2: self.stands(); value = int(self.place)
        if what < 3: self.wants = what == 1
        self.count, self.wished = self.count + 1, time.time(); self.k.say(36, self.film["number"], what, value, self.count % 256)
    def tap(self): self.does(2 if self.wants else 1)
    def grows(self, on): self.full = bool(on); self.lies(True)
    def turns(self, on): self.turned = on; self.lies(True)
    def covers(self, on): self.say(4, bytes([on]))

    # ---- what comes ----
    def takes(self, type, m, late=False):
        now = time.time()
        self.heard += 1
        if type == 4: self.stops = 0; self.box and self.places(); return
        if type == 3 and self.slow and not late: self.k.later(now + self.slow, lambda: self.takes(type, m, True)); return
        if type == 1:
            stream, fields, _, _, w, h, length = struct.unpack("<BBBBHHI", m); b = self.box; room = b and ((b[3], b[2]) if self.turned * self.full else (b[2], b[3]))
            if not b or fields != self.fields or w % 16 or h % 2 or w > room[0] or h > room[1]: self.strange += bool(b); return
            keep = self.at(now), self.runs if self.stream is not None else False, self.speed, self.on if getattr(self, "size", 0) == (w, h) else {}; self.empties(); self.place, self.runs, self.speed, self.on = keep; self.since = now
            self.stream, self.size, self.each, self.last, self.prime, self.told = stream, (w, h), w * h // 8 // fields, {k: bytearray(w * h // 8 // fields) for k in range(fields)}, fields, now; self.streams.append((now, stream, w, h, length))
        elif type == 2:
            stream, k, _, n, ms = struct.unpack_from("<BBHII", m)
            if stream != self.stream: return
            if n in self.lose: self.lose.discard(n); return
            if n != self.expected: self.stream = None; self.say(3, bytes([stream])); return
            if unpack(m[12:], self.last[k]) != self.each: self.strange += 1; return
            self.expected += 1; self.store.append((ms, k, bytes(self.last[k]), now)); self.fresh += len(m)
            if self.fresh >= GOT_EVERY or now - self.told > 1: self.confirms(now)
            self.shows()
        elif type == 3:
            stream, runs, speed, ms, last = struct.unpack("<BBHIB", m); off = ms - self.at(now)
            if stream != self.stream or (last != self.stops and now < self.stopped + OLD): return
            self.undone += bool(runs and not self.runs and not self.wants)
            self.clocks.append((now, bool(runs), speed, ms, round(off)))
            if self.runs and runs and off < -20:
                self.behind.append((now, off))
                if now - self.behind[0][0] < BEHIND or len(self.behind) < 3: self.unheard += speed != self.speed; return      # another speed that Ink does not take: it runs on at the old one
                ms = self.at(now) + max(o for _, o in self.behind)
            self.behind = []; self.runs, self.speed, self.place, self.since = bool(runs), speed, ms, now; self.shows()
    def confirms(self, now): self.fresh, self.told = 0, now; self.say(2, struct.pack("<BIII", self.stream, self.expected - 1, len(self.shown), self.fps_left))
    def shows(self):
        """What is due goes to the glass; the next one is waited for."""
        now = time.time()
        while self.store:
            ms, k, bits, came = self.store[0]; wait = ms - LEAD - self.at(now)
            if not self.prime:
                if not self.runs: return
                if wait > 0: self.k.later(now + wait / 10 / self.speed, self.shows); return
                if -wait > LATE and len(self.store) > self.fields: self.store.popleft(); self.fps_left += 1; continue
            self.store.popleft(); self.on[k] = bits; self.shown.append((now, ms, bool(self.prime), 0 if self.prime else -wait, now - came)); self.prime -= self.prime > 0
            if self.prime == 0 and self.shown[-1][2]: self.confirms(now)

    # ---- what he sees ----
    def rows(self):
        """The film on the glass, as he holds the Kindle: (w, h, rows of dots); None: it is not whole yet."""
        if len(self.on) < self.fields: return None
        w, h = self.size
        if self.fields == 1: all = [int.from_bytes(self.on[0][y * w // 8:(y + 1) * w // 8], "big") for y in range(h)]
        else:
            all = []
            for y in range(h):
                n = 0
                for k in range(4):
                    if FY[k] == y % 2: row = self.on[k][y // 2 * (w // 16):(y // 2 + 1) * (w // 16)]; n |= spread(row) << (1 - FX[k])
                all.append(n)
        if self.turned * self.full:                                         # the top of the film is the right edge of the glass
            bits = [format(n, "0%db" % w) for n in all]; all = [int("".join(b[w - 1 - x] for b in bits), 2) for x in range(w)]; w, h = h, w
        pad = -w % 8; return w, h, [(n << pad).to_bytes((w + 7) // 8, "big") for n in all]
    def number(self):
        r = self.rows(); return r and players.number(r[2], r[0], r[1] / 12)


WIDER = [int("0".join(format(i, "08b")), 2) for i in range(256)]
def spread(row):
    n = 0
    for b in row: n = n << 16 | WIDER[b]
    return n
