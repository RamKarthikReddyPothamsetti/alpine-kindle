"""A film in a page (DESIGN.md, "Films"). Chrome plays it, with its sound; its pictures go to Ink as those of a film of Video do: dots.py of ../film makes the dots, channel 6 has the messages of ../film/DESIGN.md.
What is different: the pictures are there only when Chrome shows them. So he sees and hears all of it a little later (`lag`), by as much as the pictures need on their way. Knows Chrome only by the calls of `Tab`."""
import base64, bisect, collections, itertools, json, math, os, random, struct, subprocess, sys, tempfile, time
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "film"))
import fast, source
from moves import SQUARE
from system import stop
from chrome import No
from dots import AUTO, Dots, unpack

SETTLED = 3                                             # seconds: then a film has its place, and most often the sharpness that it keeps
PICTURED, COMES, EVEN = 100 * 100, 12, 40               # dots: smaller pictures are signs; seconds: a film begins so long after he has tapped its picture, or none does; steps of grey: a place that shows less than that shows nothing
FILM, PICTURE, CLOCK, SHELL = 1, 2, 3, 4                # to Ink
PLACE, GOT, LOST, COVER, STOP = 1, 2, 3, 4, 5           # from Ink
LEAD = 94                                               # ms: a dot needs so long to be half way (ink/core/film.c); so early a picture has to be there
LAG, SHORT, MOST = 250, 150, 1500                       # ms: the lag at first; where the sound cannot wait for the pictures; at most (better that his ears are a little ahead than that the picture stands)
LOST_ONE = -100                                         # ms: so late is a picture that Ink does not show any more; then the lag does not grow slowly, but at once
SPARE, CALM = (40, 110), 10                             # ms: a picture shall be there so much earlier than that, at least; with more than so much for CALM seconds the lag gets shorter
PACE = .05                                              # the lag changes by so much of the time: nobody hears that
ON_WAY = 48 << 10, 128 << 10                            # bytes that Ink has not confirmed (it does so every 16 KB): a tenth of a second on this line, between these
WAITS, AGAIN = 1.5, 30                                  # seconds: when Chrome has waited so long for more of the film, he is told; and not again for so long
BACK = .3                                               # seconds: the page has stopped it because it looked as if he had gone; if it does not go on by itself so soon after, we do that
GLASS = 3                                               # seconds: when it goes on in another place, its sound waits for the first picture there, but no longer than this
STANDS = 1                                              # seconds that a film may stand without his doing before he sees the page itself
BEAT = .5                                               # seconds from one CLOCK to the next
BACKWARDS = 60                                          # ms: so far back does the clock not go by itself; it is another speed, or a longer lag
JUMP = 400                                              # ms: a picture so far from where the film should be: somebody has jumped
LONG, LARGE, WORDS = 10, 4 * SQUARE, .05                # what nobody asked for (a picture that moves) does so for LONG seconds, then it stands; dots: a wheel that turns is not worth it (it is at most 128 dots large, so it lies in 3 squares); more words in it than this share, and he reads there
TALKS, SAME, AHEAD = 30_000, 2000, 700                  # ms: so long is a film in which it is worth asking what is said; the same film has the same length, but for so much (an advertisement before it has not); a line is told so early
SMALLEST = 64                                           # dots: Ink shows no smaller film
NUMBERS = itertools.count(random.randrange(256))        # of streams, so that two in a row are never the same, whoever plays
Place = collections.namedtuple("Place", "wide high turned fields rate room id")
STEERS, WANTS, SOUND, SILENT, TEXTS, SAYS, FULL, LIVE, ROUND = (1 << i for i in range(9))      # flags of FILM (PROTOCOL.md)
PLAY, PAUSE, SEEK, SPEED, MUTE, CAPTIONS, SMALL = range(1, 8)                                 # what he wants of the player (PROTOCOL.md)


MOVES = dict(wants=True, runs=True, seeking=False, steers=False, speed=1, length=0, live=True, round=False, sound=False, silent=True, own=True, texts=False, full=False, shut=True, locked=False, alone=False, his=0, done=0)      # what is no film, in the words of films.js


class Clock:
    """Where the film is in Chrome at any moment, also a little while ago: pieces (from when on, the place then, how fast). Moments are seconds since 1970, places ms of the film."""
    def __init__(self, at, when, speed): self.pieces, self.seen = [(when, at, speed)], collections.deque(maxlen=9)
    def piece(self, when): return next((p for p in reversed(self.pieces) if p[0] <= when), (when, self.pieces[0][1], 0))
    def at(self, when): t, at, speed = self.piece(when); return at + (when - t) * 1000 * speed
    def next(self, when): return next((p[0] for p in self.pieces if p[0] > when), math.inf)
    def goes(self, at, when, speed): self.pieces = [p for p in self.pieces if p[0] < when][-20:] + [(when, at, speed)]; self.seen.clear()
    def sees(self, at, when):
        """A picture says where the film is. The middle one of the last few is right: a single one can be off by a whole picture."""
        t, _, speed = self.pieces[-1]
        if speed: self.seen.append(at - (when - t) * 1000 * speed); self.pieces[-1] = t, sorted(self.seen)[len(self.seen) // 2], speed
    def later(self, seconds): self.pieces = [(t + seconds, at, speed) for t, at, speed in self.pieces]


class Lag:
    """How much later he sees and hears it, in ms. It goes slowly to another length, here as in the page's sound (films.js, `heard`)."""
    def __init__(self, ms): self.a, self.b, self.t = ms, ms, 0
    def at(self, when): gone = max(0, when - self.t) * 1000 * PACE; return self.b if gone >= abs(self.b - self.a) else self.a + math.copysign(gone, self.b - self.a)
    def to(self, ms, now, at_once): self.a, self.b, self.t = ms if at_once else self.at(now), ms, now


class Stream:
    """Pictures of one size on their way to Ink, one after the other. send(type, message)."""
    def __init__(self, send, w, h, fields, length):
        self.send, self.fields, self.number, self.dots, self.sent, self.way, self.on_way = send, fields, next(NUMBERS) % 256, Dots(w, h, fields), 0, collections.deque(), 0
        self.line, self.busy, self.taken, self.seen = 0, 0, 0, False                          # line: bytes a second that it has carried, at least; taken: when the last one was; seen: a whole picture of it is on the glass
        send(FILM, struct.pack("<BBBBHHI", self.number, fields, 0, 0, w, h, length))
    def full(self): return self.on_way >= min(ON_WAY[1], max(ON_WAY[0], int(self.line / 10)))
    def take(self, grey, ms):
        """The first picture fills all the fields, so that a film that stands is whole at once; each further one has its turn in one."""
        now = time.monotonic(); self.dots.take(grey, min(1000, (now - self.taken) * 1000), AUTO); self.taken = now
        for k in range(self.fields) if not self.sent else [self.sent % self.fields]:
            m = struct.pack("<BBHII", self.number, k, 0, self.sent, max(0, int(ms))) + self.dots.field(k)
            if not self.way: self.busy = now
            self.way.append((self.sent, len(m), ms)); self.on_way += len(m); self.sent += 1; self.send(PICTURE, m)
    def got(self, last):
        """Ink has all up to this one. Gives the place of the newest of them, or None."""
        n, ms, now = 0, None, time.monotonic()
        while self.way and self.way[0][0] <= last: _, size, ms = self.way.popleft(); n += size
        self.on_way -= n
        if n >= 8192: self.line = max(n / max(.003, now - self.busy), self.line * .95)
        self.busy = now; return ms


class Shown:
    """The film that he watches. key: its name in Chrome, None: it is no film, but moves by itself like one; state: what the page says of it (films.js)."""
    def __init__(self, key, number, state):
        self.key, self.number, self.state, self.clock = key, number, state, Clock(state["at"], state["wall"] / 1e3, state["speed"] * state["runs"])
        self.wants, self.turns, self.lag, self.stood = True, 0, Lag(LAG), None                 # wants: he has not stopped it; turns: so many times it has begun again; stood: since when it stands without his doing
        self.stopped = None                                                                    # when the page stopped it because our window was elsewhere
        self.done = state["done"]                                                              # the number of what we told its player last (`does`)
        self.waits, self.told = None, -math.inf                                                # waits: since when Chrome waits for more of it; told: when he heard that
        self.lines = False                                                                     # we have found words for it
        self.box = self.cut = None; self.over = []                                             # box: where its picture is, as page.on_paper gives it; cut: which part of the picture that is; over: what of the page lies over it: (x0, y0, x1, y1, grey), counted from its corner
        self.since, self.cue = time.monotonic(), None                                          # since: when it was chosen; cue: what is said now
        self.spare = math.inf, 0                                                               # the least time that a picture was too early, and since when we look


APART = [[bytes(int("".join(b + "0" for b in format(i, "08b")), 2) >> odd >> shift & 255 for i in range(256)) for shift in (8, 0)] for odd in (0, 1)]      # eight dots of a field are every second one of sixteen: the first and the second byte of those
def inside(a, b): return b[0] <= a[0] and b[1] <= a[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]
def rows_of(grey, w, h, fields):
    """The rows of dots that Ink shows of one picture. (Where each field lies: ink/core/film.c.)"""
    dots = Dots(w, h, fields); dots.take(grey, 1000, AUTO); all = []
    for k in range(fields): all.append(bytearray(w * h // 8 // fields)); unpack(dots.field(k), all[k])
    dots.close(); n = w // 8
    if fields == 1: return [bytes(all[0][i:i + n]) for i in range(0, h * n, n)]
    def both(even, odd):
        out = 0
        for field, tables in ((even, APART[0]), (odd, APART[1])): wide = bytearray(2 * len(field)); wide[0::2], wide[1::2] = (bytes(field).translate(t) for t in tables); out |= int.from_bytes(wide, "big")
        return out.to_bytes(h // 2 * n, "big")
    halves = both(all[0], all[2]), both(all[3], all[1]); return [halves[y % 2][y // 2 * n:(y // 2 + 1) * n] for y in range(h)]


class Said:
    """What is said in films that bring no words: asked for once at the film's address (said.py), one after the other. The last few are kept."""
    def __init__(self): self.known, self.asking, self.p, self.out = collections.OrderedDict(), None, None, None      # known: {address: (length, lines)}
    def lines(self, address, length):
        """[(from, to, words)], as far as we know. It never waits."""
        if self.p and self.p.poll() is not None:
            self.out.seek(0)
            try: found = json.loads(self.out.read())
            except ValueError: found = {"length": 0, "lines": []}
            self.known[self.asking] = found["length"], found["lines"]; self.ends()
            while len(self.known) > 9: self.known.popitem(last=False)
        if address in self.known: there, lines = self.known[address]; return lines if abs(there - length) <= SAME else []
        if self.asking != address and address.startswith("http"):
            self.ends(); self.asking, self.out = address, tempfile.TemporaryFile()
            self.p = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "said.py"), address], stdin=subprocess.DEVNULL, stdout=self.out, stderr=subprocess.DEVNULL, start_new_session=True)
        return []
    def ends(self):
        if self.p: stop(self.p); self.out.close()
        self.p = self.out = self.asking = None


class Films:
    """send(type, message): on channel 6; talk: channel 5 (talk.py); page(): the page that he sees now (page.py), or None."""
    def __init__(self, send, talk, page, on=True):
        self.on = on                                                                           # off: a page shows its films itself, as well as it can, and nobody hears of them (web.py)
        self.send, self.talk, self.page, self.count, self.captions, self.said_in = send, talk, page, random.randrange(1 << 20), True, Said()      # captions: he wants them
        self.last_stop = self.last_wish = 0                                                    # the numbers of his last stop (from Ink) and of the last thing he did with a film (from the app), as they count them: they come back in CLOCK and FILM, so that the Kindle knows which of our words are older than that
        self.now = self.place = self.part = self.stream = None; self.covered = self.away = self.shy = False      # place: what Ink has given us; part: the same, from the app
        self.boxes, self.wished, self.fresh, self.ids = {}, None, set(), itertools.count(1)                            # boxes: {key: (where the picture of this film is, as page.on_paper gives it; which part of the picture that is)}; wished: where he has tapped last: (layer, x, row)
        self.log, self.sharp = lambda words: None, None                                         # sharp: what we have written down last of how many dots a film has
        self.glance = self.tapped_on = None                                                    # glance: what he sees, as Chrome painted it: (colours, high, the pictures in it); tapped_on: (until when, that, the picture in it that he has tapped)
        self.stops(); self.forgets()
    def forgets(self): self.told, self.caption = None, None                                    # what he was told last
    def stops(self):
        """No pictures: there is no place for them, or it is another one."""
        if self.stream: self.stream.dots.close()
        self.stream, self.id, self.shape, self.piece = None, None, None, None                  # id: the number of our wish for pictures; shape: what they are like; piece: of its box, for those out of the window
        self.ring, self.last, self.anew = collections.deque(), None, False                     # ring: the last pictures; last: (place, moment) of the newest that Chrome told; anew: it has jumped, the next one begins a stream
        self.left, self.first, self.early, self.shown = 0, 0, None, None                       # left: the place it has jumped from; first: when the first picture after that was there; early: one of the window from before we knew that; shown: whose turn it was last
        self.lacks, self.again = 0, 0                                                          # in so many fields the last picture has not been yet; when it gets into the next
        self.held, self.due, self.still, self.starts = None, False, None, None                 # held: (moment, place) when he stopped it; due: he shall get a whole picture of that; still: the rows of the page that show it as it stands; starts: since when it waits for its first picture on the glass, to go on
        self.said, self.said_at, self.beat = None, 0, 0                                        # the last CLOCK: (runs, speed), the place, and when that was

    # ---- which one ----
    def looked(self, parts, stand, colours, high):
        """Chrome has just been looked at (page.look): where are the films now? colours: of the window, None: he is not there."""
        if not self.on: return
        page = self.page(); tab, films = page.tab, page.tab.films
        for key in list(self.fresh):                                                         # still pictures that have just come
            try: box = parts.boxes.get(tab.film_node(key))
            except No: self.fresh.discard(key); continue
            if box and box[1] < high and box[1] + box[3] > 0: self.fresh.discard(key); page.looks_again(round(stand.place + box[1]), round(stand.place + box[1] + box[3]))
        self.boxes = {k: b for k, b in self.boxes.items() if k in films}
        for key in [k for k, s in films.items() if s["wants"] or (self.now and self.now.key == k)]:
            try: node = tab.film_node(key); e = next((p for p in parts.pictures if p[4] == node), None); at = e and tab.film_is(key, "lies")
            except No: continue
            if e and not at: self.boxes.pop(key, None)                                       # it is there, but nothing of it is to be seen
            if not at or (e[5] is not None and colours is None): continue                    # out of reach; or it stands on the glass, and we are looking elsewhere
            (x, y, w, h), (cx, cy, cw, ch) = at["box"], at["cut"]; x0, y0, w, h = e[0] + x * e[2], e[1] + y * e[3], w * e[2], h * e[3]
            a, b, c, d = parts.boxes.get(node, (e[0], e[1], e[2], e[3]))[:4]; a, b, c, d = map(round, (max(a, x0, 0), max(b, y0, 0 if e[5] is not None else -stand.place), min(a + c, x0 + w, page.w), min(b + d, y0 + h)))      # so much of it do the frames around it leave, and the paper: it can lie beyond its edges, on its way in or out
            if c - a < SMALLEST or d - b < SMALLEST: self.boxes.pop(key, None); continue
            box = page.on_paper(stand.place, (a, b, c, d)) if e[5] is not None else (0, a, b + stand.place, c - a, d - b)
            self.boxes[key] = box, (cx + cw * (a - x0) / w, cy + ch * (b - y0) / h, cw * (c - a) / w, ch * (d - b) / h)
            if not self.now or self.now.key != key: continue
            f = self.now; old, (f.box, f.cut) = f.box, self.boxes[key]
            if old and (old[0], old[1], old[3], old[4]) != (f.box[0], f.box[1], f.box[3], f.box[4]): page.again_at(old)      # it has another size now: beside it he sees the page again
            if colours and not f.state["full"]:
                was, f.over = [o[:4] for o in f.over], []
                for u, v, p, q in tab.film_is(key, "over", not f.wants):
                    u, v, p, q = (max(0, round(x0 + u * w)), max(0, round(y0 + v * h)), min(page.w, round(x0 + p * w)), min(high, round(y0 + q * h)))
                    if p > u and q > v: f.over.append((u - a, v - b, p - a, q - b, fast.grey(colours, page.w, high, (u, v, p, q), p - u, q - v)))
                if self.held and not f.wants and self.ring and [o[:4] for o in f.over] != was: [self.lays(grey) for _, grey in self.ring]; self.due = True      # it stands: what he can press now is a part of what he sees
        if colours and not self.now and self.wished: self.finds(parts, stand, high)
        self.chooses(); self.asks()
    def nowhere(self):
        """The page is about to be laid out anew: the next look tells where it is."""
        self.boxes = {}
        if self.now: self.now.box = None; self.now.over = []; self.asks()
    def finds(self, parts, stand, high):
        """What moves in his window as a film does, and is none, and he has tapped it: the smallest thing of the page that holds it all, if hardly any words are in it (what he reads stays calm)."""
        page, now = self.page(), time.time()
        for x0, y0, x1, y1 in page.tab.moves.films(time.monotonic()):
            holds = [(w * h, (max(0, round(x)), max(0, round(y)), min(page.w, round(x + w)), min(high, round(y + h))), held) for x, y, w, h, _, held in parts.boxes.values() if x < x0 + SQUARE and y < y0 + SQUARE and x + w > x1 - SQUARE and y + h > y1 - SQUARE]
            if min(x1 - x0, y1 - y0) < LARGE or not holds: continue
            _, (x0, y0, x1, y1), held = min(holds, key=lambda b: b[0]); box = page.on_paper(stand.place, (x0, y0, x1, y1)) if held is not None else (0, x0, y0 + stand.place, x1 - x0, y1 - y0)
            words = sum(max(0, min(x1, l[0] + l[2]) - max(x0, l[0])) * max(0, min(y1, l[1] + l[3]) - max(y0, l[1])) for l in parts.letters)
            if not self.hits(box) or words > WORDS * (x1 - x0) * (y1 - y0): continue
            self.wished = None; self.begins(None, dict(MOVES, at=0, wall=now * 1e3, w=box[3], h=box[4]), box, (0, 0, 1, 1)); return
    def tapped(self, where, x, row):
        """He has tapped here. If it is something that moves, it plays for him for a while."""
        self.wished = where, x, row
    def follows_picture(self, x, y):
        """He has tapped here in the window. If a picture lies there, it may be that of a film: it stands in the place of that film until the film itself has a picture."""
        colours, high, pictures = self.glance or (None, 0, ()); page = self.page()
        there = [(w * h, (max(0, round(a)), max(0, round(b)), min(page.w, round(a + w)), min(high, round(b + h)))) for a, b, w, h, *_ in pictures if a <= x < a + w and b <= y < b + h and 0 <= b and b + h <= high and w * h > PICTURED]
        self.tapped_on = (time.monotonic() + COMES, self.glance, min(there)[1]) if there else None
    def stands_in(self, dots, colours, high):
        """The window's rows of dots; where a film has no picture yet, with the one that he has tapped."""
        if self.tapped_on and (time.monotonic() > self.tapped_on[0] or self.on_glass()): self.tapped_on = None
        page = self.page(); box = page.tab.empty() if self.tapped_on and self.on else None
        if not box: return dots
        x0, y0, x1, y1 = max(0, box[0]) + 7 & ~7, max(0, box[1]), min(page.w, box[2]) & ~7, min(high, box[3]); w, h, row = (x1 - x0) // 16 * 16, (y1 - y0) // 2 * 2, (page.w + 7) // 8
        if w < 64 or h < 64 or (grey := fast.grey(colours, page.w, high, (x0, y0, x0 + w, y0 + h), 16, 9)) and max(grey) - min(grey) > EVEN: return dots      # (the page shows something there itself)
        (old, had, _), (a, b, c, d) = self.tapped_on[1:]; k = max(w / (c - a), h / (d - b)); u, v = (c - a - w / k) / 2, (d - b - h / k) / 2      # as much of it as has the shape of that place
        out = bytearray(dots)
        for i, r in enumerate(rows_of(fast.grey(old, page.w, had, (a + u, b + v, c - u, d - v), w, h), w, h, 1)): at = (y0 + i) * row + x0 // 8; out[at:at + w // 8] = r
        return bytes(out)
    def hits(self, b): where, x, row = self.wished; return b[0] == where and b[1] <= x < b[1] + b[3] and b[2] <= row < b[2] + b[4]
    def on_paper(self):
        """Its place in the page, and what it shows there while it stands: ((x, row, w, h), its rows). None: it is not there, it runs."""
        f = self.now; return (f.box, self.still) if self.taken() and not f.box[0] else (None, None)
    def taken(self):
        """Has the app taken it? Else the page itself shows it, as well as it can."""
        return bool(self.now and self.now.box and self.part and self.part[0] == self.now.number)
    def in_window(self, place):
        """Where it is in a window that begins at this row, when its pictures are taken out of that: (x0, y0, x1, y1)."""
        return self.lies(place) if self.taken() else (0, 0, 0, 0)
    def lies(self, place):
        where, x, row, w, h = self.now.box; l = self.page().layers[where - 1] if 0 < where <= len(self.page().layers) else None; x, y = (x + l.x, row + l.y) if l else (x, row - place); return x, y, x + w, y + h
    def sight(self, key):
        """So many dots of it does he see."""
        page = self.page(); box, _ = self.boxes.get(key, ((1, 0, 0, 0, 0), None)) if key else (self.now.box, None); return box[3] * (box[4] if box[0] else max(0, min(box[2] + box[4], page.paper.place + page.h) - max(box[2], page.paper.place)))
    def chooses(self):
        """What he has begun last; before that the largest in his sight. One that runs stays, but when he has gone where he sees nothing of it, one that he sees there takes its place."""
        page = self.page(); films, now, t = page.tab.films if page else {}, self.now, time.monotonic()
        going = [k for k, s in films.items() if s["wants"] and s["steers"] and not s["locked"] and self.sight(k)]; best = max(going, key=lambda k: (films[k]["his"], self.sight(k)), default=None)
        if now and not now.key:
            if not best and t < now.since + LONG and self.sight(None): return
            self.ends()
        elif now:
            s = now.state = films.get(now.key, now.state); by_itself = now.wants and not s["wants"] and not self.held; ends = by_itself and (now.stood and t > now.stood + STANDS or best); now.stood = (now.stood or t) if by_itself else None
            if now.key in films and not ends and not (best and (films[best]["his"] > s["his"] or now.box and not self.sight(now.key))): return
            if best == now.key: return
            self.ends()
        if best: self.begins(best, films[best], *self.boxes[best])
    def begins(self, key, state, box, cut): self.count += 1; self.now = Shown(key, self.count, state); self.now.box, self.now.cut = box, cut; self.page().again_at(box); self.listens(at_once=True); self.holds()
    def arrives(self): self.ends(); self.shy, self.wished, self.fresh = False, None, set()                                          # shy: this page stops its film when the film leaves the window
    def alone(self):
        """This page is nothing but the film: a swipe up or down brings the next one."""
        return bool(self.now and self.now.state["alone"])
    def stays(self):
        """Does a film run in his sight that would stop if the window went elsewhere?"""
        f = self.now; return bool(self.shy and f and f.state["wants"] and not self.held and self.sight(f.key))
    def ends(self):
        if not self.now: return
        self.tells_tab("rests"); self.tells_tab("does", "free", 0, self.now.done); self.takes_window(False); self.stops(); page, box, self.now, self.part = self.page(), self.now.box, None, None
        if page and box: page.again_at(box)                                                  # now he sees what the page itself shows there

    # ---- the page and the player ----
    def tells_tab(self, what, *values): page = self.page(); page and self.now and self.now.key and page.tab.film(self.now.key, what, *values)
    def takes_window(self, on): self.page() and self.page().tab.shows_window(on)
    def listens(self, at_once=False):
        """The sound comes as late as the pictures."""
        self.tells_tab("heard", self.now.lag.b, 0 if at_once else PACE)
    def does(self, what, value=0):
        """Its player shall do something. From now on it is so for us, too: what the page still says from before it has heard that changes none of it."""
        f = self.now; f.done = max(f.done, f.state["done"]) + 1
        f.state.update({"play": {"wants": True}, "pause": {"wants": False}, "mute": {"silent": bool(value)}, "speed": {"speed": value}}.get(what, {})); self.tells_tab("does", what, value, f.done)
    def hears(self, key, s):
        """The page tells something about a film."""
        f = self.now
        if "words" in s: self.speaks(key, s); return
        if "still" in s: self.fresh.add(key); page = self.page(); page and page.stirs(); return      # its picture stands now where we may have painted none
        if "over" in s: page = self.page(); page and f and key == f.key and page.looks_soon(); return      # something else of the page lies over it now
        if not f or key != f.key or "gone" in s:
            if s.get("wants") and s["locked"] and s["his"]: self.talk.say("This film is protected. You can watch it on your computer.")
            if s.get("wants") and s["steers"] or (f and key == f.key): page = self.page(); page and page.looks_soon()      # where is it, and is it the one?
            return
        was, f.state = f.state, s; at, when, speed = s["at"] + f.turns * s["length"], s["wall"] / 1e3, s["speed"] * s["runs"]
        if s["done"] < f.done: s.update({k: was[k] for k in ("wants", "silent", "speed")})     # it does not know yet what he wanted last
        if s["seeking"] and not was["seeking"] or abs(at - f.clock.at(when)) > 3 * JUMP: self.jumps(at, when, speed)
        elif speed != f.clock.pieces[-1][2]: f.clock.goes(at, when, speed)
        if was["wants"] and not s["wants"] and not self.held and self.page().elsewhere(): self.shy, f.stopped = True, time.monotonic()
        if was["wants"] != s["wants"]: self.page().looks_soon(); self.chooses()
        if self.now is not f: return
        if self.held and s["wants"]:
            f.wants = True; self.holds()
            if self.held: self.does("pause")                                                 # he has set it going with a button of the page. (Without him the page can't: films.js, `stands`)
        if s["shut"] and not was["shut"]: self.takes_window(bool(self.shape))
        if s["own"] and not was["own"] and s["sound"]: f.lag.to(SHORT, when, True)
        self.turn()
    def jumps(self, at, when, speed):
        """He, or the page, has gone to another place in it: the next picture is the first of a new stream."""
        self.left = self.now.clock.at(when); self.now.clock = Clock(at, when, speed); self.last, self.anew = None, True; self.ring.clear()
        if self.held: self.held = when, at
    def speaks(self, key, cue):
        f = self.now
        if f and key == f.key: f.cue = cue; self.tells_caption()
    def tells_caption(self):
        f = self.now; cue = f and self.captions and f.cue or {"words": ""}; new = cue["words"] and (round(cue["from"] + f.turns * f.state["length"]), round(cue["to"] + f.turns * f.state["length"]), cue["words"]) or (0, 0, "")
        if new != self.caption and (new[2] or self.caption): self.caption = new; self.talk.caption(*new)

    def reads(self):
        """What is said now, or in a moment, in a film that brings no words."""
        f = self.now; s = f.state
        if not self.captions or s["texts"] or not s["steers"] or s["live"] or s["length"] < TALKS: return
        lines = self.said_in.lines(s["address"], s["length"]); i = bisect.bisect_right(lines, self.at(time.time()) % s["length"] + AHEAD, key=lambda l: l[0]) - 1; cue = {"from": lines[i][0], "to": lines[i][1], "words": lines[i][2]} if i >= 0 else None
        f.lines = bool(lines)
        if cue != f.cue: f.cue = cue; self.tells_caption()

    # ---- his hands ----
    def wishes(self, number, what, value, count):
        f, self.last_wish = self.now, count
        if not f or number != f.number: return
        if what in (PLAY, PAUSE):
            f.wants, f.stood = what == PLAY, None; self.holds(value if what == PAUSE else None)
            if what == PLAY and not self.held and not f.state["wants"]: self.does("play")      # the page had stopped it, not he
        elif what == SEEK: self.does("seek", value % f.state["length"] if f.state["round"] and f.state["length"] else value)
        elif what == SPEED: self.does("speed", min(max(value, 25), 400) / 100)
        elif what == MUTE: self.does("mute", value)
        elif what == CAPTIONS: self.captions = bool(value); self.tells_caption()
        elif what == SMALL: self.does("small")
        self.turn()
    def holds(self, at=None):
        """It stands when he has stopped it, when he sees nothing of it, when something lies over it or Web is not in front; else it goes on where it stood. at: where Ink says it stands."""
        f, now, stands = self.now, time.time(), not self.now.wants or self.unseen() or self.covered or self.away
        if stands:
            self.starts = None
            mine = self.at(now); at = at if at and abs(at - mine) < JUMP else mine
            if not self.held: self.held, self.due = (now, at), True; self.does("pause")
            elif at != mine: self.held, self.due = (self.held[0], at), True                  # Ink has told that he stopped it, and now the app tells where
        elif self.held and not self.on_glass(): self.starts = self.starts or time.monotonic()      # it has a new place: first the picture, then the sound
        elif self.held: self.goes_on()
        page = self.page(); page and page.looks_soon()
    def goes_on(self): self.now.clock.later(time.time() - self.held[0]); self.held = self.still = self.starts = None; self.due = False; self.does("play")
    def unseen(self):
        """The app says that nothing of it is in his sight: he has scrolled it away, or the page is moving under his finger."""
        return bool(self.part and self.part[0] == self.now.number and not self.part[3])
    def on_glass(self): return bool(self.stream and self.stream.seen)
    def whole(self, at):
        """What stands on the glass would have its four fields from four moments: he gets one whole picture, and behind it those that he has not seen yet."""
        self.due = False
        if not self.stream or not self.ring: return
        first = max((i for i, (ms, _) in enumerate(self.ring) if ms <= at + 25), default=0); self.opens()
        for i in range(first, len(self.ring)): self.stream.take(bytes(self.ring[i][1]), self.ring[i][0])
        self.into_page(self.ring[first][1])
    def into_page(self, grey):
        """The same dots into the page, for when he scrolls or the film goes."""
        w, h, _, turned, _, corner = self.shape; box = self.now.box
        if not corner or turned or not box or box[0]: return
        self.still = (box[1] + corner[0], box[2] + corner[1], w, h), rows_of(bytes(grey), w, h, self.shape[4]); page, paper = self.page(), self.page().paper; page.again_at(box)
        for r in range(box[2], box[2] + box[4]):                                             # at once: he may be far away before Chrome is looked at there again
            if r in paper.painted: paper.painted[r] = page.with_film(paper.painted[r], r, 1)
        paper.plan = None

    # ---- its place on the glass ----
    def sees(self, number, x, y, w, h, full): self.part = (number, x, y, w, h, full); self.asks(); self.now and self.holds()
    def asks(self, anew=False):
        """The pictures that fit the place, if there is one. anew: also if they were on their way already."""
        f, part, p = self.now, self.part, self.place; new = None
        if f and f.box and part and p and part[0] == f.number and p.id == f.number % 256 and (part[5] or part[3:5] == (p.wide, p.high)):
            _, x, y, w, h, full = part; fw, fh = f.box[3:]
            if full: (w, h), _ = source.place({"w": f.state["w"], "h": f.state["h"], "shape": f.state["w"] / f.state["h"]}, p.wide, p.high, p.turned); cut = 0, 0, 1, 1
            else:                                                       # Ink's steps are 16 dots across the glass and 2 down it, and it puts the picture in the middle of the place
                a, b = (w // 2 * 2, h // 16 * 16) if p.turned else (w // 16 * 16, h // 2 * 2); x += (w - a) // 2; y += (h - b) // 2; cx, cy, cw, ch = f.cut
                cut = cx + cw * x / fw, cy + ch * y / fh, cw * a / fw, ch * b / fh; w, h = (b, a) if p.turned else (a, b)
            if min(w, h) >= 16: new = w, h, tuple(round(c, 5) for c in cut), p.turned, p.fields, None if full else (x, y)
            piece = (0, 0, fw, fh) if full else (x, y, x + a, y + b)
        if new == self.shape and not anew: return
        if not new and self.shape and self.ring and f:
            at = self.at(time.time()) + 25; self.into_page(max((r for r in self.ring if r[0] <= at), default=self.ring[0], key=lambda r: r[0])[1])      # it leaves the glass: the page shows it as he saw it last
        held, starts, still = self.held, self.starts, self.still if self.still and f and f.box and inside(self.still[0], f.box[1:]) else None; self.stops(); self.held, self.shape, self.still, self.starts = held, new, still, starts      # (it may stand, and is only somewhere else now)
        self.takes_window(bool(new and f.state["shut"]))
        if not new: self.tells_tab("rests"); return
        self.piece = piece; self.id = next(self.ids); self.tells_tab("shoots", self.id, *new[:4], 1000 / p.rate)
    def opens(self):
        line = self.stream.line if self.stream else 0
        if self.stream: self.stream.dots.close()
        self.stream = Stream(self.send, *self.shape[:2], self.shape[4], self.now.state["length"]); self.stream.line, self.said, self.anew = line, None, False

    # ---- its pictures ----
    def shot(self, words):
        """The page says (films.js, `shoots`): number of our wish, place, moment, and the picture in grey, if the browser gives it to us."""
        id, at, when, grey = words.split(" ", 3); f = self.now
        if not f or int(id) != self.id: return
        at, when, length = float(at) + f.turns * f.state["length"], float(when) / 1e3, f.state["length"]
        if f.state["round"] and self.last and at < self.last[0] - length / 2: f.turns += 1; at += length      # it goes round: for him it goes on
        if self.anew and not self.last and abs(at - self.left) < abs(at - f.clock.at(when)): return                       # still one from before the jump
        if self.last and not self.held and abs(at - f.clock.at(when)) > JUMP: self.jumps(at, when, f.state["speed"] * f.state["runs"])
        if not self.last: self.first = when
        f.clock.sees(at, when); self.last = at, when
        if grey: grey = bytearray(base64.b64decode(grey)); self.lays(grey); self.takes(at, grey)
        elif self.early: early, self.early = self.early, None; self.window(*early)
    def window(self, when, high, colours):
        """The whole window as Chrome has painted it: the film is a piece of it, if it was there at that moment."""
        f, tab = self.now, self.page().tab; place = tab.stood_at(when)
        if not f or not f.state["shut"] or not self.shape or place is None: return
        x, y, _, _ = self.in_window(place); a, b, c, d = self.piece; at = f.clock.at(when); turn = int(at * self.place.rate / 1000 / f.state["speed"] + .01); w, h, _, turned = self.shape[:4]
        if y + b < 0 or y + d > high: return
        if f.key and not self.last: self.early = when, high, colours; return                 # after a jump the window still shows for a moment where it was: the page tells when the new picture is there
        stands = not f.clock.piece(when)[2]
        if f.key and when < self.first + (-.02 if stands else .02): return                  # (two clocks, never quite the same; while it stands no other picture comes, and a wrong one is put right below)
        if turn == self.shown and self.ring and not stands: return
        grey = bytearray(fast.grey(colours, tab.w, high, (x + a, y + b, x + c, y + d), w, h, turned))
        if stands and self.ring:                                                             # after a jump it can come a moment later than the page says; what else changes there are the player's buttons
            if not f.clock.pieces[-1][0] - .05 < self.first > when - 1 or grey == self.ring[-1][1]: return
            self.anew = True; self.ring.clear()
        self.shown = turn; self.takes(at, grey)
    def takes(self, at, grey):
        """A new picture goes on its way. (Not when too much is under way already: the next one is worth more.)"""
        seen = self.at(time.time()); self.ring.append((at, grey))
        while len(self.ring) > 1 and self.ring[1][0] < seen: self.ring.popleft()
        if self.held and at <= self.held[1] + 25 and self.stream and not self.anew: self.whole(self.held[1]); return      # it was still on its way when he stopped the film, and is nearer to what he saw then
        if self.anew or not self.stream:
            begins = not self.stream; self.opens()
            if begins and not self.still: self.into_page(grey)                              # the glass needs a moment before a film begins on it: until then the page has its first picture there, and no empty place
        if not self.stream.full(): self.stream.take(bytes(grey), at)
        self.lacks, self.again = self.shape[4] - 1, time.time() + 1.4 / self.place.rate; self.turn()
    def repeats(self, now):
        """When no new picture comes, the last one has its turn in the other fields, too."""
        if self.lacks and now >= self.again and self.ring: self.lacks -= 1; self.again = now + 1 / self.place.rate; self.stream.take(bytes(self.ring[-1][1]), max(self.ring[-1][0], self.now.clock.at(now)))
    def lays(self, grey):
        """What of the page lies over the film is a part of its picture."""
        w, h, _, turned, _, corner = self.shape
        if turned or not corner: return
        for x0, y0, x1, y1, colours in self.now.over:
            a, b, c, d = max(0, x0 - corner[0]), max(0, y0 - corner[1]), min(w, x1 - corner[0]), min(h, y1 - corner[1]); wide = x1 - x0
            if c > a:
                for y in range(b, d): i = (y + corner[1] - y0) * wide + a + corner[0] - x0; grey[y * w + a:y * w + c] = colours[i:i + c - a]

    # ---- the clock ----
    def at(self, when):
        """Where the film is that he sees and hears at this moment."""
        return self.held[1] if self.held else self.now.clock.at(when - self.now.lag.at(when) / 1e3)
    def turn(self):
        """What is due now. Gives how many seconds until something is again."""
        f, now = self.now, time.time()
        if not f: return math.inf
        if f.stood and time.monotonic() > f.stood + STANDS or not f.key and time.monotonic() > f.since + LONG: self.chooses(); f = self.now
        if not f: return math.inf
        self.waits(); self.logs()
        if self.due: self.whole(self.held[1])
        if self.starts and time.monotonic() > self.starts + GLASS: self.goes_on()
        if f.stopped and not self.page().elsewhere() and time.monotonic() > f.stopped + BACK:
            f.stopped = None
            if not f.state["wants"]: self.does("play")
        if not self.stream or not self.stream.sent: return 1
        self.reads(); self.repeats(now); lag = f.lag.at(now) / 1e3; speed = 0 if self.held else f.clock.piece(now - lag)[2]
        if (speed > 0, speed or f.state["speed"]) != self.said or (speed and now > self.beat + BEAT):
            at = self.at(now)
            if self.said and self.said[0] and speed and (speed != self.said[1] or at < self.said_at + (now - self.beat) * 1000 * self.said[1] - BACKWARDS): self.clock_is(0, self.said[1], at)      # while the film runs Ink takes an earlier place, and the speed that comes with it, for a word that was held up on its way; but not when it stands
            self.said, self.said_at, self.beat = (speed > 0, speed or f.state["speed"]), at, now; self.clock_is(speed > 0, self.said[1], at)
        return max(.001, min(self.beat + BEAT, f.clock.next(now - lag) + lag, self.again if self.lacks else math.inf, now + 1 if f.waits else math.inf) - now)
    def clock_is(self, runs, speed, at): self.send(CLOCK, struct.pack("<BBHIB", self.stream.number, runs, round(speed * 100), max(0, int(at)), self.last_stop))
    def waits(self):
        """Chrome needs more of the film before it can go on, and that takes long."""
        f, now = self.now, time.monotonic(); s = f.state; f.waits = (f.waits or now) if s["wants"] and not s["runs"] else None
        if f.waits and now > f.waits + WAITS and now > f.told + AGAIN: f.told = now; self.talk.say("Getting more of the film ...")
    def logs(self):
        """Once for a film, and when it gets sharper or less so: how many dots it has, and how many its place on the glass. No word of what it is."""
        f = self.now; s = f and f.state
        if not f or not f.key or not f.box or not self.stream or (f.key, s["w"], s["h"]) == self.sharp or time.monotonic() < f.since + SETTLED: return
        self.sharp = f.key, s["w"], s["h"]; w, h = (max(self.place.wide, self.place.high), min(self.place.wide, self.place.high)) if self.part[5] else (round(f.box[3] / f.cut[2]), round(f.box[4] / f.cut[3])); self.log("a film: %d x %d for a place of %d x %d" % (s["w"], s["h"], w, h))
    def tells(self):
        """FILM for the app, whenever something of it changes; after PAGE, because its place counts for that one."""
        f = self.now
        if not f or not f.box:
            if self.told: self.told = None; self.talk.film(0, last=self.last_wish)
            return
        s = f.state
        flags = STEERS * s["steers"] | WANTS * (f.wants and s["wants"] or bool(self.held) and f.wants) | SOUND * s["sound"] | SILENT * s["silent"] | TEXTS * (s["texts"] or f.lines) | SAYS * self.captions | FULL * s["full"] | LIVE * s["live"] | ROUND * s["round"]
        new = f.number, f.box, flags, round(s["speed"] * 100), s["length"], tuple(o[:4] for o in f.over), self.last_wish
        if new != self.told: self.told = new; self.talk.film(*new)

    # ---- what Ink says ----
    def asked(self, type, m):
        try:
            if type == PLACE:
                p = Place(*struct.unpack_from("<HHBBHHB", m)); self.place = p._replace(rate=p.rate / 10) if p.wide and p.fields in (1, 4) and 10 <= p.rate <= 300 else None
                self.asks(True)                                         # it says so whenever it needs all anew, also in the same place
            elif type == GOT: self.got(*struct.unpack_from("<BI", m))
            elif type == LOST and self.stream and m[0] == self.stream.number: self.whole(self.at(time.time()))
            elif type == COVER: self.covered = bool(m[0]); self.now and self.holds()
            elif type == STOP:                                          # it stands on the Kindle already
                self.last_stop = m[0]
                if self.now and self.place and self.place.id == self.now.number % 256: self.now.wants = False; self.holds()      # (it may be of a film that is gone here)
        except (struct.error, IndexError): pass                         # somebody spoke nonsense
    def got(self, number, last):
        f, stream, now = self.now, self.stream, time.time()
        if not stream or number != stream.number: return
        ms = stream.got(last); stream.seen |= last >= stream.fields - 1
        if self.starts and stream.seen: self.holds()
        if ms is None or self.held or not f.clock.piece(now - f.lag.at(now) / 1e3)[2]: return      # it stands, or has not begun for him
        early = (ms - self.at(now)) / f.state["speed"] - LEAD; least, since = f.spare; f.spare = min(least, early), since or now       # so many ms before its time it was there
        if early < LOST_ONE or early < SPARE[0] and f.lag.at(now) == f.lag.b: f.lag.to(min(MOST, f.lag.at(now) + SPARE[0] - early + 20), now, early < LOST_ONE); f.spare = math.inf, 0; self.listens(early < LOST_ONE)
        elif now > f.spare[1] + CALM: f.lag.to(max(SHORT, f.lag.b - max(0, f.spare[0] - SPARE[1])), now, False); f.spare = math.inf, 0; self.listens()

    # ---- the line and the app ----
    def line_begins(self):
        if self.on: self.last_stop = 0; self.send(SHELL, b"")                                  # another line, or we are new: Ink says all again, and counts from the beginning
    def here(self, there, for_good=False):
        """Is he there, with Web in front of him? If not, nothing runs and nothing is heard. for_good: he has gone elsewhere, and will find the film as he left it; else only the line is away, and it goes on by itself."""
        if there: self.forgets()
        if self.now and for_good: self.now.wants = False
        if self.away == (not there): return
        self.away = not there; page = self.page()
        if not there and not for_good: self.place = self.part = None                         # Ink and the app say it again on the next line
        if self.now: self.holds(); self.asks()
        if not there and page: page.tab.quiet()
