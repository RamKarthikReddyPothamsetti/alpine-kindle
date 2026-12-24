"""The paper by itself: a made-up page, a made-up window of Chrome with bars and stickers, and a made-up Kindle that keeps rows as the real one does.
What must hold whatever happens: in the end he has every row he may need as it is on the page; no row goes twice for nothing; what he waits for goes first."""
import math, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from paper import *
from lay import Piece
import fast
VIEW, WHITE, BLACK = 1448, bytes(ROW), b"\xff" * ROW; bad = checks = 0
def ok(good, text):
    global bad, checks; checks += 1
    if not good: bad += 1; print("FAILED:", text)

def unpack(d):
    out, i = bytearray(), 0
    while i < len(d):
        k = d[i]; i += 1
        if k < 128: out += d[i:i + k + 1]; i += k + 1
        elif k > 128: out += d[i:i + 1] * (257 - k); i += 1
    return bytes(out)

class Page:
    """rows of dots; bars: rows at the top and bottom of the window that never move; stickers: (from, to) of the window. Every second one is dark: its ground is black."""
    def __init__(self, rows, seed=1, top=0, low=0, stickers=()):
        self.r = random.Random(seed); self.empty = BLACK if seed % 2 else WHITE; self.top, self.low, self.stickers = top, low, list(stickers); self.rows = [self.row() for _ in range(rows)]
    def row(self): return self.empty if self.r.random() < .3 else bytes(self.r.randrange(256) for _ in range(8)) + self.empty[8:]
    def hidden(self): return [(0, self.top)] * (self.top > 0) + [(VIEW - self.low, VIEW)] * (self.low > 0) + self.stickers
    def window(self, place):
        rows, wide = self.rows[place:place + VIEW], bytearray(VIEW); rows += [self.empty] * (VIEW - len(rows))
        for a, b in (g for g in self.gaps() if g[1] > g[0]):                      # at two of three edges something is cut, and looks otherwise
            n = min(40, (b - a) // 4)
            if place > 0 and (place + a) % 3: wide[a] = 1; rows[a:a + n] = [b"\x77" * ROW] * n
            if place + VIEW < len(self.rows) and (place + b) % 3: wide[b - 1] = 1; rows[b - n:b] = [b"\x77" * ROW] * n
        for a, b in self.hidden(): rows[a:b] = [b"\xaa" * ROW] * (b - a)
        return b"".join(rows), [(place + a, place + b) for a, b in self.hidden()], True, wide
    def seen(self, r):
        """Whether there is a place of the window at which nothing stands in front of this row."""
        last = max(0, len(self.rows) - VIEW)
        return any(b <= c - 1 and max(r - c + 1, 0) <= min(r - b, last) for b, c in self.gaps())
    def gaps(self):
        edges = [(0, 0)] + sorted(self.hidden()) + [(VIEW, VIEW)]
        return [(edges[i][1], edges[i + 1][0]) for i in range(len(edges) - 1)]

class Kindle:
    def __init__(self): self.store, self.taken, self.twice = {}, 0, 0
    def take(self, m):
        _, a, n, d = m; d = unpack(d); self.taken += 1; assert len(d) == n * ROW, "length"
        for i in range(n):
            new = (a + i, d[i * ROW:(i + 1) * ROW]); self.twice += self.store.get((a + i) % STORE) == new; self.store[(a + i) % STORE] = new
    def follows(self, paper):
        """The rows it has, where they are now."""
        while paper.moved: _, _, pieces = paper.moved.pop(0); self.store = {(r + p.by) % STORE: (r + p.by, self.store[r % STORE][1]) for p in pieces for r in range(p.first, p.first + p.many) if self.has(r)}
    def has(self, r): return (self.store.get(r % STORE) or (-1, 0))[0] == r
    def row(self, r): return self.store[r % STORE][1] if self.has(r) else None

def painting(paper, page, most=60):
    """Chrome looks wherever something is missing. Returns how many looks it took."""
    for i in range(most):
        p = paper.where(page.gaps())
        if p is None: return i
        paper.look(p, *page.window(p))
    return most
def send(paper, k, lose=False, soon=True):
    while True:
        if soon: paper.touched()                                                  # what waits for a calm moment comes now
        m = paper.next()
        if not m: break
        if not lose: k.take(m)
        paper.got(paper.sent)
def near(paper, page): return [r for r in paper.order()]
def same(paper, page, k, what):
    """What always stands behind something is only asked to be there."""
    wrong = [r for r in near(paper, page) if (k.row(r) != page.rows[r] if page.seen(r) else not k.has(r))]
    ok(not wrong, "%s: %d rows are wrong, the first %s at place %d" % (what, len(wrong), wrong[:1], paper.place))

# ---- the packing ----
r = random.Random(3)
for i in range(400):
    d = b"".join((bytes([r.randrange(256)]) * r.choice((1, 2, 3, 127, 128, 129, 300)) if r.random() < .5 else r.randbytes(r.choice((1, 2, 127, 128, 129)))) for _ in range(r.randrange(1, 12)))
    p = fast.pack(d); ok(unpack(p) == d and len(p) <= len(d) + len(d) // 128 + 1, "packing %d bytes" % len(d))
for w in (8, 13, 1072): d = bytes(r.randrange(2) for _ in range(w * 3)); b = fast.bits(d, w, 3); ok(all((b[y * ((w + 7) // 8) + x // 8] >> (7 - x % 8) & 1) == d[y * w + x] for y in range(3) for x in range(w)), "dots of %d in a row" % w)

# ---- pages of every length, with bars and stickers ----
for rows in (1448, 1449, 2000, 5000, 40000):
    for top, low, st in ((0, 0, ()), (112, 0, ()), (112, 128, ()), (0, 96, ((1100, 1260),)), (300, 300, ()), (0, 0, ((0, 200), (640, 800)))):
        page, k = Page(rows, rows, top, low, st), Kindle(); paper = Paper(VIEW); paper.new(rows)
        looks = painting(paper, page); send(paper, k); same(paper, page, k, "%d rows, bars %d %d, %d stickers" % (rows, top, low, len(st)))
        ok(looks <= 3 + 3 * VIEW * 1.5 / max(b - a for a, b in page.gaps()) + 2 * len(st), "%d looks for %d rows, bars %d %d, %d stickers" % (looks, rows, top, low, len(st)))
        ok(k.twice == 0, "%d rows went twice for nothing" % k.twice)

# ---- everything at once, by chance ----
moves = patterns = 0
for seed in range(int(os.environ.get("RUNS", 60))):
    r = random.Random(seed); page = Page(r.choice((1448, 3000, 9000, 50000)), seed, r.choice((0, 112)), r.choice((0, 100)), [(700, 860)] if seed % 3 == 0 else []); k = Kindle(); paper = Paper(VIEW); paper.new(len(page.rows)); got = []
    for step in range(60):
        what = r.random()
        if what < .35: d = int(r.gauss(0, 2000)); paper.at(paper.place + d, d)
        elif what < .5:                                                               # something on the page changes, and Chrome shows it
            a = r.randrange(len(page.rows)); a = min(a, len(page.rows) - 30)
            for i in range(a, a + 30): page.rows[i] = page.row()
            for i in range(a, a + 30): paper.clear.discard(i)                         # (page.py looks again where he comes to rest)
        elif what < .6: n = r.randrange(1, 4000); page.rows += [page.row() for _ in range(n)]; paper.length(len(page.rows))
        elif what < .65 and len(page.rows) > 4000: del page.rows[-1000:]; paper.length(len(page.rows)); paper.at(paper.place)
        elif what < .7: e = paper.edition if r.random() < .7 else 0; paper.here(e); k.store = k.store if e else {}
        elif what < .75: page.rows = [page.row() for _ in page.rows]; paper.new(len(page.rows), paper.place); k.store = {}
        elif what < .83:                                                              # something comes in, or goes, in one or two places
            pieces, rows, at, by = [], [], 0, 0
            for a in sorted(r.randrange(len(page.rows) + 1) for _ in range(r.randrange(1, 3))):
                a = max(a, at); pieces.append(Piece(at, a - at, at + by, by, r.random() < .8)); rows += page.rows[at:a]; n = r.randrange(-900, 900); at = a
                if n < 0: at = min(at - n, len(page.rows)); by -= at - a
                else: rows += [page.row() for _ in range(n)]; by += n
            pieces.append(Piece(at, len(page.rows) - at, at + by, by, True)); rows += page.rows[at:]
            if len(rows) >= VIEW: births = paper.born(0, len(page.rows)); page.rows = rows; paper.goes(pieces, len(rows), paper.place); k.follows(paper); moves += 1; patterns += all((paper.born(i + p.by, 1)[0] - births[i]) % PATTERN == 0 for p in pieces if p.many for i in (p.first, p.first + p.many - 1))
        for _ in range(r.randrange(3)):
            p = paper.where(page.gaps())
            if p is not None: paper.look(p, *page.window(p))
        for _ in range(r.randrange(30)):
            m = paper.next(); luck = r.random()
            if m and luck < .95: k.take(m); got.append(m[0])
            elif m and luck < .97: paper.here(paper.edition); break                   # lost: the line broke
            if r.random() < .3:                                                       # (or it got lost without a break: what is confirmed after it tells that)
                for n in got: paper.got(n)
                got = []
    paper.here(paper.edition); painting(paper, page); send(paper, k); same(paper, page, k, "by chance %d" % seed)

ok(moves > 50 and moves == patterns, "a row that moved keeps its pattern: %d of %d" % (patterns, moves))
page = Page(9000, 6); k = Kindle(); paper = Paper(VIEW); paper.new(9000); paper.at(3000, 100); painting(paper, page); send(paper, k); page.rows[1000:1000] = [page.row() for _ in range(777)]; n = k.taken; t = time.perf_counter()
paper.goes([Piece(0, 1000, 0, 0, True), Piece(1000, 8000, 1777, 777, True)], 9777, 3777); spent = time.perf_counter() - t; k.follows(paper); looks = painting(paper, page); send(paper, k); same(paper, page, k, "something came in above him"); ok(looks == 0 and k.taken == n, "nothing is painted or sent again: %d looks, %d messages" % (looks, k.taken - n)); ok(spent < .03, "too slow: %.1f ms" % (spent * 1e3))

# ---- rows that never came ----
import paper as P
now = [100.0]; P.time = type("", (), {"monotonic": staticmethod(lambda: now[0])}); page = Page(9000, 6)
def lost(trip):
    """Everything that is under way is lost, and no later message tells it. How long does he wait for rows, asking each second?"""
    k = Kindle(); paper = Paper(VIEW); paper.new(9000); paper.at(3000, 100); painting(paper, page); m = paper.next(); now[0] += trip; paper.got(m[0]); sent = now[0]
    while paper.next(): pass
    for i in range(20):
        now[0] = sent + .5 + i; paper.want(3000 + 2 * PIECE, 3000 + VIEW); m = paper.next()
        if m and 3000 <= m[1] < 3000 + VIEW: return now[0] - sent
    return 99
quick, slow = lost(.05), lost(3); ok(quick < 2.1, "rows that were lost come again after %.1f s" % quick); ok(6 < slow < 8.1, "on a slow line, where a message takes 3 s, they are waited for: %.1f s" % slow); P.time = time

# ---- rows here and there ----
page = Page(4000, 8); k = Kindle(); paper = Paper(VIEW); paper.new(4000); painting(paper, page); send(paper, k); n, twice = k.taken, k.twice
for i in range(0, VIEW, 5): page.rows[i] = page.empty[:60] + bytes([85 ^ i & 255]) * 9 + page.empty[69:]; paper.clear.discard(i)
painting(paper, page); send(paper, k); same(paper, page, k, "every fifth row is another one"); ok(k.taken - n <= VIEW / PIECE * 1.5 + 2, "they go together: %d messages for %d rows" % (k.taken - n, VIEW // 5)); n = k.taken
for i in (100, 900): page.rows[i] = page.empty[:60] + b"\x33" * 9 + page.empty[69:]; paper.clear.discard(i)
painting(paper, page); twice = k.twice; send(paper, k); ok(k.taken - n == 2 and k.twice == twice, "two that lie far from each other go alone: %d messages, %d rows for nothing" % (k.taken - n, k.twice - twice))

# ---- what goes first ----
page = Page(20000, 5); paper = Paper(VIEW); paper.new(20000); paper.at(8000, -500); painting(paper, page); got = []
while True:
    m = paper.next()
    if not m: break
    got.append(m[1]); paper.got(m[0])
ok(all(8000 <= a < 8000 + VIEW for a in got[:20]), "first what he sees: %s" % got[:25]); first_above, first_below = next(i for i, a in enumerate(got) if a < 7990), next(i for i, a in enumerate(got) if a >= 8000 + VIEW)
ok(first_above < first_below, "then the way he goes")
paper.at(8000, 1); paper.has = [None] * STORE; paper.plan = None; paper.want(10000, 10300); m = paper.next(); ok(10000 <= m[1] < 10300, "what he waits for goes before all: %d" % m[1])
paper = Paper(VIEW); noise = random.Random(1); paper.new(4000); paper.look(0, noise.randbytes(VIEW * ROW)); n = 0
while paper.next(): n += 1
waiting = sum(m[1] for m in paper.under_way); ok(UNDER_WAY[0] <= waiting < UNDER_WAY[0] + PIECE * ROW * 1.01 + 1, "so much and no more is under way: %d" % waiting); paper.got(paper.under_way[0][0]); ok(paper.next(), "one is confirmed: the next goes"); had = len(paper.under_way); paper.got(paper.sent + 7); ok(len(paper.under_way) == had, "a number that is not ours confirms nothing"); paper.under_way = []

paper = Paper(VIEW); paper.new(20000); paper.at(5000, 100); paper.at(0, -100); ahead = set(paper.order()); ok(ahead == set(range(4 * VIEW)), "at the top of a page, whichever way he came, three windows below are kept ready: %d" % (len(ahead) // VIEW))

page = Page(20000, 8); k = Kindle(); paper = Paper(VIEW); paper.new(20000); paper.at(9000, -100); painting(paper, page); paper.at(14000, 100); paper.want(13000, 14000 + VIEW); looks = painting(paper, page); send(paper, k); same(paper, page, k, "rows he asked for above him"); ok(looks <= 7, "%d looks for rows he asked for" % looks)

page = Page(9000, 8); k = Kindle(); paper = Paper(VIEW); paper.new(9000); paper.at(7000, 100); del page.rows[4000:]; paper.length(4000); painting(paper, page); send(paper, k); ok(paper.place == 4000 - VIEW, "the page gets shorter than his place"); same(paper, page, k, "a page that got shorter")

# ---- something stands: does the page show through it? ----
box = (0, 0, 1072, 280)
for seed, name in ((3, "dark"), (4, "light")):
    page = Page(5000, seed); paper = Paper(VIEW); paper.new(5000); paper.look(0, *page.window(0)); there = b"".join(page.rows[1000:1000 + VIEW]); solid = page.empty * 280 + there[280 * ROW:]; asks = lambda first, dots, others=(): paper.shows_through(first, dots, box, others)
    flakes = bytearray(there); flakes[50 * ROW + 20] ^= 255; flakes[200 * ROW + 90] ^= 255
    ok(asks(1000, bytes(flakes)) is True, name + ": snow over the page"); ok(asks(1000, solid) is False, name + ": a bar"); ok(asks(3000, there) is None, name + ": nothing is known of the page there")
    tint = bytes((b & 0xEE if page.empty == WHITE else b | 0x11) if i < 280 * ROW else b for i, b in enumerate(there)); ok(asks(1000, tint) is False, name + ": a tinted sheet through which the page can be seen")
    ok(asks(1000, solid, [box]) is None, name + ": another thing lies over all of it")

# ---- a page laid out anew ----
page = Page(5000, 9); paper = Paper(VIEW); paper.new(5000); paper.look(0, *page.window(0)); e = paper.edition
page.rows[100:220] = [page.row() for _ in range(120)]; ok(not paper.look(0, *page.window(0)) and paper.edition == e, "a menu opens: the same edition")
page.rows[0:0] = [page.row() for _ in range(300)]; ok(paper.look(0, *page.window(0)) and paper.edition == e + 1, "something came in above: a new one")
rows = [r[:i % 100] + bytes([r[i % 100] ^ 1]) + r[i % 100 + 1:] for i, r in enumerate(page.rows)]; page.rows = rows; e = paper.edition; ok(not paper.look(0, *page.window(0)) and paper.edition == e and paper.painted[7] == rows[7], "a speck on each row (snow): the same edition, painted again")
page.rows = [WHITE] * 5000; paper.new(5000); paper.look(0, *page.window(0)); e = paper.edition; page.rows = Page(5000, 2).rows; paper.look(0, *page.window(0)); ok(paper.edition == e, "an empty page fills: the same edition")

# ---- what changes where he looks ----
page = Page(5000, 11); page.rows[300:400] = [b"\x5a" * 8 + page.empty[8:]] * 100; paper = Paper(VIEW); k = Kindle(); paper.new(5000); paper.look(0, *page.window(0)); send(paper, k); had = list(page.rows[300:400])
page.rows[300:400] = [page.row() for _ in range(100)]; paper.runs = True; paper.look(0, *page.window(0)); send(paper, k, soon=False); ok(all(k.row(300 + i) == d for i, d in enumerate(had)) and paper.waits() == math.inf, "nothing changes under his finger")
paper.runs = False; paper.at(0); send(paper, k, soon=False); ok(all(k.row(r) == page.rows[r] for r in range(300, 400)), "when it rests, it does")
page.rows[300] = page.row(); time.sleep(TOGETHER + .05); paper.look(0, *page.window(0)); send(paper, k, soon=False); ok(k.row(300) != page.rows[300] and 0 < paper.waits() <= CALM, "but not again and again"); time.sleep(paper.waits() + .01); send(paper, k, soon=False); ok(k.row(300) == page.rows[300], "a moment later, then")

# ---- how long it takes ----
page = Page(20000, 7); page.rows = [r.randbytes(ROW) for r in [random.Random(1)] for _ in range(20000)]; paper = Paper(VIEW); paper.new(20000); w = page.window(0)
t = time.perf_counter(); paper.look(0, *w); look = time.perf_counter() - t; painting(paper, page); t = time.perf_counter(); n = 0; most = 0
while True:
    t1 = time.perf_counter(); m = paper.next(); most = max(most, time.perf_counter() - t1)
    if not m: break
    n += 1; paper.got(paper.sent)
print("a look %.1f ms, %d messages %.1f ms, the slowest %.1f ms" % (look * 1e3, n, (time.perf_counter() - t) * 1e3, most * 1e3)); ok(look < .03 and most < .05, "too slow")
print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))
