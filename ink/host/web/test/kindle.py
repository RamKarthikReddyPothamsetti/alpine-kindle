"""A pretend Kindle at the end of a pretend line, and Web's real half on the computer in between: what the tests of Web stand on.
It takes and says bytes as PROTOCOL.md has them (read here from that page, not from talk.py), keeps rows as the real one does, and moves the paper as Ink does (ink/core/coast.h, his numbers)."""
import heapq, itertools, math, os, shutil, struct, sys, tempfile, threading, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(here), os.path.join(here, "..", "..", "..", "line")]
import door
import web
from glass import Glass
from web import Web

W, H, STORE = 1072, 1448, 16384
BOX = struct.Struct("<BHIHH")                         # where, x, row, w, h
CABLE, WIFI = (5.7e6, .0005, 0, 0), (1.2e6, .003, 0, 0)      # bytes a second, seconds one way (FOUNDATION.md 7b, measured 22 Dec); then: every so many seconds it stands still for so long
POOR = (.4e6, .01, 1.5, .4)                          # a bad Wi-Fi, with gaps
REFRESH, COAST, SLOW, FASTEST = .145, .3, .045 / .145 * 1000, 4 * H      # a new place at most so often; how long a run goes on; rows a second at which it ends, and at most


def unpack(d):
    out, i = bytearray(), 0
    while i < len(d):
        k = d[i]; i += 1
        if k < 128: out += d[i:i + k + 1]; i += k + 1
        elif k > 128: out += d[i:i + 1] * (257 - k); i += 1
    return bytes(out)


class Kindle:
    def __init__(self, state, way=CABLE, size=200, dark=0, w=W, h=H, open=True):
        self.open = open                                                 # is Web in front?
        self.w, self.h, self.size, self.dark, self.row = w, h, size, dark, (w + 7) // 8
        self.rate, self.delay, self.every, self.gap = self.way_of_line = way; self.still = time.time() + self.every; self.cuts = False; self.free, self.queue, self.count = 0, [], itertools.count()
        self.lock = threading.RLock(); self.wake = threading.Condition(self.lock); self.ends = False
        self.store, self.came, self.edition, self.rows, self.place, self.flags, self.address, self.title = {}, {}, 0, 0, 0, 0, "", ""      # store: number % STORE -> (number, dots, edition)
        self.layers, self.grabs, self.says, self.pressed, self.bytes, self.log, self.strange = [], [], [], [], 0, [], 0
        self.speed, self.how, self.way, self.wanted, self.met = 0, 0, 1, None, []
        self.reads = None; self.wide, self.aside, self.marks, self.words, self.field, self.keys, self.written, self.right_up_to, self.sentence, self.loads, self.saved, self.shared, self.follows = w, 0, (0, [], ""), None, None, False, 0, 0, "", [], [], [], {}      # keys: is the keyboard open? written: the number of the last letter; right_up_to: the page has them up to this
        self.film, self.screens = Glass(self), None                      # screens: (first place, step)
        self.door = door.Door(state, self.comes); threading.Thread(target=self.wire, daemon=True).start()

    # ---- the wire: one thing after the other, as fast as the way allows ----
    def later(self, at, call):
        with self.lock: heapq.heappush(self.queue, (at, next(self.count), call)); self.wake.notify()
    def wire(self):
        with self.lock:
            while not self.ends:
                if not self.queue: self.wake.wait(); continue
                left = self.queue[0][0] - time.time()
                if left > 0: self.wake.wait(left); continue
                heapq.heappop(self.queue)[2]()
    def comes(self, channel, type, m):
        if self.cuts: return
        now = time.time()
        if self.every and now > self.still: self.free = max(now, self.free) + self.gap; self.still = self.free + self.every
        self.free = max(now, self.free) + (len(m) + 4) / self.rate; self.later(self.free + self.delay, lambda: self.film.takes(type, m) if channel == 6 else self.takes(type, m))
        if self.free - now > .05: time.sleep(self.free - now - .05)          # the line takes no more than it carries
    def say(self, type, *words):
        """As ink_talk does it: words with a space between them, at most 439 bytes."""
        m = " ".join(map(str, words)).encode(); assert len(m) < 440 and b"\0" not in m, "Ink does not carry this"
        self.cuts or self.later(time.time() + self.delay, lambda: self.door.tell(5, type, m))
    def close(self):
        with self.lock: self.ends = True; self.wake.notify()
        self.door.close()

    # ---- what comes ----
    def takes(self, type, m):
        now = time.time(); self.bytes += len(m)
        try:
            if type == 16:
                e, rows, place, self.wide, aside, self.size_there, flags = struct.unpack_from("<IIiHHHH", m); a, t = m[20:].split(b"\0")[:2]
                if e != self.edition: self.wanted = None; self.row = (self.wide + 7) // 8; self.store = self.follows.pop(e, self.store); self.follows.clear()
                if aside != 65535: self.aside = aside
                self.aside = max(0, min(self.aside, self.wide - self.w))
                self.place = max(0, min(place + (self.place if flags & 32 else 0), rows - self.h)); self.edition, self.rows, self.flags, self.address, self.title = e, rows, flags, a.decode(), t.decode(); self.sentence = ""
                self.log.append((now, "page", e, rows, self.place, flags))
            elif type == 17:
                number, e, layer, first, n = struct.unpack_from("<IIBIH", m); d = unpack(m[15:])
                if layer: self.layers[layer - 1]["rows"].update({first + i: d[i * (len(d) // n):(i + 1) * (len(d) // n)] for i in range(n)}); assert len(d) == n * ((self.layers[layer - 1]["w"] + 7) // 8)
                else:
                    self.log.append((now, "rows", e, first, n, len(m)))
                    if e == self.edition:
                        assert len(d) == n * self.row, "a wrong length"
                        for i in range(n): self.store[(first + i) % STORE] = (first + i, d[i * self.row:(i + 1) * self.row], e); self.came[first + i] = now
                self.say(34, number)
            elif type == 18:
                old = self.layers; self.layers = []
                for i in range(m[0]):
                    number, kind, x, y, w, h = struct.unpack_from("<BBHHHH", m, 1 + i * 10); same = next((l for l in old if l["number"] == number and (l["w"], l["h"]) == (w, h)), None)
                    self.layers.append({"number": number, "kind": kind, "x": x, "y": y, "w": w, "h": h, "rows": same["rows"] if same else {}})
                self.log.append((now, "layers", [(l["kind"], l["x"], l["y"], l["w"], l["h"]) for l in self.layers]))
            elif type == 19:
                in_field, n = struct.unpack_from("<BH", m); self.marks = (in_field, [BOX.unpack_from(m, 3 + i * 11) for i in range(n)], m[3 + n * 11:-1].decode()); self.log.append((now, "marked", n))
            elif type == 20: self.words = tuple(t.decode() for t in m.split(b"\0")[:3])
            elif type == 21:
                kind, tapped, number = struct.unpack_from("<BBI", m)
                self.field = None if not kind else {"kind": kind, "cursor": BOX.unpack_from(m, 6), "box": BOX.unpack_from(m, 17), **dict(zip(("before", "after"), (t.decode() for t in m[28:].split(b"\0"))))}
                self.keys = (self.keys or bool(tapped)) if kind else False; self.right_up_to = number; self.log.append((now, "field", kind, number))
            elif type == 22: stays, text = m[0], m[1:-1].decode(); self.says.append(text); self.sentence = text if stays else self.sentence
            elif type == 23: self.pressed.append((now, *BOX.unpack(m)))
            elif type == 33: self.screens = tuple(v / 100 for v in struct.unpack("<II", m))
            elif type == 26: self.grabs = [struct.unpack_from("<HIHIB", m, 1 + i * 13) for i in range(m[0])]
            elif type == 27: self.here()
            elif type == 28:                                              # the rows it has, where they are now; they count from the PAGE on
                old, new, n = struct.unpack_from("<IIH", m); here = self.follows.get(old) or self.store; there = {}
                for i in range(n):
                    first, many, to = struct.unpack_from("<III", m, 10 + 12 * i)
                    for r in range(first, first + many):
                        h = here.get(r % STORE)
                        if h and h[0] == r and h[2] == old: there[(r - first + to) % STORE] = r - first + to, h[1], new; self.came[r - first + to] = now
                self.follows[new] = there; self.log.append((now, "moved", old, new, n))
            elif type == 35: self.film.hears(m); self.log.append((now, "film", self.film.film and self.film.film["number"]))
            elif type == 32: self.film.captions.append((now, *struct.unpack_from("<II", m), m[8:-1].decode(), self.film.at(now)))
            elif type == 34: self.reads = (self.reads if self.reads and self.reads[0] else (1, "", 0)); self.reads = m[0], self.reads[1] + m[1:-1].decode(), self.reads[2] + 1
            elif type == 24: self.saved.append(m[:-1].decode())
            elif type == 31: self.shared.append(m[:-1].decode())
            elif type == 30: self.loads.append((now, m[0]))
            elif type == 29: self.log.append((now, "leave"))
            else: raise AssertionError("not in PROTOCOL.md")
        except (struct.error, IndexError, AssertionError) as e: self.strange += 1; print("strange:", type, len(m), repr(e))

    # ---- what he does ----
    def here(self):
        if self.open: self.say(16, 1, self.dark, self.size, self.w, self.h, self.edition, self.place)
    def opens(self): self.open = True; self.here(); self.film.covers(0)
    def hides(self): self.open = False; self.say(17); self.film.covers(1)
    def cut(self):
        """The line breaks: what is under way is lost, both ways."""
        with self.lock: self.queue.clear(); self.cuts = True; self.film.breaks(); self.door.here(False)
    def heals(self): self.cuts = False; self.door.here(True)
    def shape(self, **k):
        """He turns the Kindle, wants another size, or the dark. The rows it has are of no use then."""
        with self.lock:
            self.edition = 0
            for n, v in k.items(): setattr(self, n, v)
            self.row = (self.w + 7) // 8; self.here()
    def go(self, address): self.say(26, address)
    def do(self, what): self.say(27, what)
    def tap(self, x, row, layer=0): self.say(21, self.edition, x, row, layer)
    def touch(self, x, row, layer=0): self.say(20, self.edition, x, row, layer)
    def hold(self, x, row, layer=0): self.say(22, self.edition, x, row, layer)
    def hold_to(self, x, row, layer=0): self.say(23, self.edition, x, row, layer)
    def hold_off(self): self.say(24)
    def ask_words(self): self.words = None; self.say(25)
    def grab(self, x, row, dx, dy, on=0): self.say(32, self.edition, x, row, dx, dy, on)
    def larger(self, x, row, much): self.say(33, self.edition, x, row, much, self.aside)
    def writes(self, type, *what): self.written += 1; self.say(type, self.written, *what); return self.written
    def types(self, text): return self.writes(28, text)
    def key(self, name): return self.writes(29, name)
    def replaces(self, n, text): return self.writes(30, n, text)
    def moves(self, dx, dy): return self.writes(31, dx, dy)
    def tells(self):
        self.film.lies()
        if self.speed: self.way = 1 if self.speed > 0 else -1
        self.say(18, self.edition, self.place, int(self.speed), self.how)
    def has(self, a, b): return all((r := self.store.get(i % STORE)) and r[0] == i and r[2] == self.edition for i in range(max(0, a), min(b, self.rows)))
    def bars(self): return max([l["h"] for l in self.layers if l["kind"] == 0], default=0), max([l["h"] for l in self.layers if l["kind"] == 1], default=0)
    def goes(self, place):
        """The paper to this place, or as far as there are rows. Gives how many rows it could not go."""
        with self.lock:
            top, low = self.bars(); place = int(max(0, min(place, self.rows - self.h))); want, step = place, 1 if place >= self.place else -1
            while place != self.place and not self.has(place + top, place + self.h - low): place -= step * min(16, abs(place - self.place))
            self.place = place
            if want != place:
                a, b = (place + self.h - low, want + self.h - low) if step > 0 else (want + top, place + top)
                if self.wanted != (a, b): self.wanted = (a, b); self.say(19, self.edition, a, b)
            return abs(want - place)
    def swipe(self, way=1, finger=500, hold=.12, speed=4000, rest=0):
        """A quick swipe: the finger goes `finger` rows in `hold` seconds and lifts at `speed` rows a second; the paper runs on for at most `rest` seconds until the next one lands (0: until it rests).
        Notes how many rows he waited for at the worst moment, and how long."""
        with self.lock: carry, start = (self.speed if self.speed * way > 0 else 0), self.place
        worst, waited, t0, held = 0, 0, time.time(), None
        def shows(place, v, how):
            nonlocal worst, waited
            lack = self.goes(place); worst = max(worst, lack); waited += REFRESH * (lack > 0); self.speed, self.how = v, how; self.tells(); return lack
        shows(start + way * finger * .5, way * finger / hold, 1); time.sleep(hold); shows(start + way * finger, way * finger / hold, 1)
        v = way * min(speed + abs(carry), FASTEST); at, t = self.place, time.time(); end = time.time() + (rest or 30); next = t + REFRESH
        while True:
            time.sleep(max(0, min(next, end) - time.time())); now = time.time()
            if now >= end: self.speed = v * math.exp(-(now - t) / COAST); break
            next = now + REFRESH; now_v = v * math.exp(-(now - t) / COAST)
            if abs(now_v) <= SLOW and not self.lacks(at + (v - math.copysign(SLOW, v)) * COAST): self.goes(at + (v - math.copysign(SLOW, v)) * COAST); self.speed, self.how = 0, 0; self.tells(); break
            if shows(at + (v - now_v) * COAST, now_v, 2): v, at, t = now_v, self.place, now          # it waits here for rows and goes on with the speed it has
            if self.place in (0, self.rows - self.h) or time.time() - t0 > 20: self.speed, self.how = 0, 0; self.tells(); break
        self.met.append((worst, waited)); return worst
    def lacks(self, place): place = int(max(0, min(place, self.rows - self.h))); top, low = self.bars(); return not self.has(place + top, place + self.h - low)
    def jump(self, place):
        """At once to a place, as a tap on the scroll bar would."""
        with self.lock: self.speed = self.how = 0; self.place = int(max(0, min(place, self.rows - self.h))); self.tells()

    # ---- what he sees ----
    def view(self):
        """The glass, as a list of rows of dots; a row that is not there is None."""
        with self.lock:
            out = []
            for y in range(self.h): r = self.store.get((self.place + y) % STORE); out.append(r[1] if r and r[0] == self.place + y and r[2] == self.edition else None)
            for l in self.layers:
                for y in range(l["h"]):
                    if y in l["rows"] and out[l["y"] + y] is not None:
                        n, s = int.from_bytes(out[l["y"] + y], "big"), self.row * 8 - l["x"] - l["w"]; pad = -l["w"] % 8; m = ((1 << l["w"]) - 1) << s
                        out[l["y"] + y] = (n & ~m | int.from_bytes(l["rows"][y], "big") >> pad << s).to_bytes(self.row, "big")
            return out
    def picture(self, path):
        cut = lambda r: (int.from_bytes(r, "big") >> self.row * 8 - self.aside - self.w & (1 << self.w) - 1).to_bytes((self.w + 7) // 8, "big") if r is not None else (b"\xaa\x55" * self.w)[:(self.w + 7) // 8]
        rows = [bytearray(cut(r)) for r in self.view()]; film = self.film.box and self.film.rows()
        if film:                                                                            # Ink puts it in the middle of its place
            w, h, dots = film; _, _, bw, bh, x, y = self.film.box; x, y = x + (bw - w) // 2, y + (bh - h) // 2; pad = -w % 8; wide = len(rows[0]) * 8; m = (1 << w) - 1 << wide - x - w
            for i, d in enumerate(dots): rows[y + i] = (int.from_bytes(rows[y + i], "big") & ~m | int.from_bytes(d, "big") >> pad << wide - x - w).to_bytes(len(rows[0]), "big")
        with open(path, "wb") as f: f.write(b"P4 %d %d\n" % (self.w + 7 & ~7, self.h) + b"".join(rows))


class Pair:
    """Web's half in a thread of its own, and the pretend Kindle."""
    def hears_note(self, words):
        """What the log is told as a rule is no fault."""
        if not words.startswith(("a page, ms", "he waits for", "a film:")): self.notes.append(words)
    def __init__(self, films=False, **k):
        self.films = films
        self.folder = tempfile.mkdtemp(); self.clip = []; web.system.FILES, web.system.to_clipboard = self.folder + "/shared", lambda png, words: self.clip.append((png, words))      # never his own folder, never his clipboard
        self.kindle, self.notes = Kindle(self.folder, **k), []; self.web = Web(self.folder, self.folder, self.hears_note, with_films=films); self.stop = False; self.kindle.door.here(True)
        self.thread = None; self.runs()
    def runs(self):
        def loop():
            while not self.stop: self.web.turn(.1)
        self.stop = False; self.thread = threading.Thread(target=loop, daemon=True); self.thread.start()
    def halts(self): self.stop = True; self.thread.join(15)
    def until(self, what, limit=10):
        """Waits until what() is true. Gives the seconds, or None: it never was."""
        t = time.time()
        while time.time() - t < limit:
            now = time.time()
            try:
                with self.kindle.lock:
                    if what(): return time.time() - t
            except (AttributeError, RuntimeError): pass
            time.sleep(max(.004, 3 * (time.time() - now)))
        return None
    def calm(self, limit=10):
        """Until everything is painted, sent and taken, and Chrome's window is where he is."""
        def quiet():
            p = self.web.page; return p and p.seen and not p.tab.loading and p.plan()[0] > time.monotonic() + .05 and p.moved_at > time.monotonic() + 1.5 and p.home == p.window == p.paper.place and not p.paper.under_way and not any(t.last > time.monotonic() - 1.5 and t.wait < 1.5 and t.unseen for t in p.tab.moves.things)
        t = time.time()
        while time.time() - t < limit:
            if self.until(quiet, limit) is not None: time.sleep(.25)
            if self.until(quiet, .01) is not None: return time.time() - t
        return None
    def again(self):
        """Web's half ends and starts again."""
        self.halts(); self.web.stops(); self.web.leaves(); self.web = Web(self.folder, self.folder, self.hears_note, with_films=self.films); self.runs()
    def end(self): self.halts(); self.web.stops(); self.kindle.close(); shutil.rmtree(self.folder, ignore_errors=True)
