"""The paper by itself: a made-up page, a made-up window of Chrome with bars and stickers, and a made-up Kindle that keeps rows as the real one does.
What must hold whatever happens: in the end he has every row he may need as it is on the page; no row goes twice for nothing; what he waits for goes first."""
import os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from paper import *
import fast
VIEW = 1448; bad = checks = 0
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
    """rows of dots; bars: rows at the top and bottom of the window that never move; stickers: (from, to) of the window."""
    def __init__(self, rows, seed=1, top=0, low=0, stickers=()):
        self.r = random.Random(seed); self.top, self.low, self.stickers = top, low, list(stickers); self.rows = [self.row() for _ in range(rows)]
    def row(self): return WHITE if self.r.random() < .3 else bytes(self.r.randrange(256) for _ in range(8)) + bytes(126)
    def hidden(self): return [(0, self.top)] * (self.top > 0) + [(VIEW - self.low, VIEW)] * (self.low > 0) + self.stickers
    def window(self, place):
        rows = self.rows[place:place + VIEW]; rows += [WHITE] * (VIEW - len(rows))
        for a, b in self.hidden(): rows[a:b] = [b"\xaa" * ROW] * (b - a)
        return b"".join(rows), [(place + a, place + b) for a, b in self.hidden()]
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
        a, n, d = m; d = unpack(d); self.taken += 1; assert len(d) == n * ROW, "length"
        for i in range(n):
            new = (a + i, d[i * ROW:(i + 1) * ROW]); self.twice += self.store.get((a + i) % STORE) == new; self.store[(a + i) % STORE] = new
    def has(self, r): return (self.store.get(r % STORE) or (-1, 0))[0] == r
    def row(self, r): return self.store[r % STORE][1] if self.has(r) else None

def painting(paper, page, most=60):
    """Chrome looks wherever something is missing. Returns how many looks it took."""
    for i in range(most):
        p = paper.where(page.gaps())
        if p is None: return i
        paper.look(p, *page.window(p))
    return most
def send(paper, k, lose=False):
    while True:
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
for seed in range(int(os.environ.get("RUNS", 60))):
    r = random.Random(seed); page = Page(r.choice((1448, 3000, 9000, 50000)), seed, r.choice((0, 112)), r.choice((0, 100)), [(700, 860)] if seed % 3 == 0 else []); k = Kindle(); paper = Paper(VIEW); paper.new(len(page.rows))
    for step in range(60):
        what = r.random()
        if what < .35: d = int(r.gauss(0, 2000)); paper.at(paper.place + d, d)
        elif what < .5:                                                               # something on the page changes, and Chrome shows it
            a = r.randrange(len(page.rows)); a = min(a, len(page.rows) - 30)
            for i in range(a, a + 30): page.rows[i] = page.row()
            for i in range(a, a + 30): paper.clear.discard(i)                         # (page.py looks again where he comes to rest)
        elif what < .6: n = r.randrange(1, 4000); page.rows += [page.row() for _ in range(n)]; paper.length(len(page.rows))
        elif what < .65 and len(page.rows) > 4000: del page.rows[-1000:]; paper.length(len(page.rows)); paper.at(paper.place)
        elif what < .7: paper.here(paper.edition if r.random() < .7 else 0); k.store = k.store if paper.sent == 0 and any(paper.has) else {}
        elif what < .75: page.rows = [page.row() for _ in page.rows]; paper.new(len(page.rows), paper.place); k.store = {}
        for _ in range(r.randrange(3)):
            p = paper.where(page.gaps())
            if p is not None: paper.look(p, *page.window(p))
        for _ in range(r.randrange(30)):
            m = paper.next()
            if m and r.random() < .95: k.take(m)                                      # else lost on the way: only a break of the line does that
            elif m: paper.here(paper.edition); break
            if r.random() < .5: paper.got(paper.sent)
    painting(paper, page); paper.got(paper.sent); send(paper, k); same(paper, page, k, "by chance %d" % seed)

# ---- what goes first ----
page = Page(20000, 5); paper = Paper(VIEW); paper.new(20000); paper.at(8000, -500); painting(paper, page); got = []
while True:
    m = paper.next()
    if not m: break
    got.append(m[0]); paper.got(paper.sent)
ok(all(8000 <= a < 8000 + VIEW for a in got[:20]), "first what he sees: %s" % got[:25]); first_above, first_below = next(i for i, a in enumerate(got) if a < 7990), next(i for i, a in enumerate(got) if a >= 8000 + VIEW)
ok(first_above < first_below, "then the way he goes")
paper.at(8000, 1); paper.has = [None] * STORE; paper.plan = None; paper.want(10000, 10300); m = paper.next(); ok(10000 <= m[0] < 10300, "what he waits for goes before all: %d" % m[0])
paper = Paper(VIEW); noise = random.Random(1); paper.new(4000); paper.look(0, noise.randbytes(VIEW * ROW)); n = 0
while paper.next(): n += 1
waiting = sum(m[1] for m in paper.under_way); ok(UNDER_WAY <= waiting < UNDER_WAY + PIECE * ROW * 1.01 + 1, "so much and no more is under way: %d" % waiting); paper.got(1); ok(paper.next(), "one is confirmed: the next goes"); paper.under_way = []

# ---- a page laid out anew ----
page = Page(5000, 9); paper = Paper(VIEW); paper.new(5000); paper.look(0, *page.window(0)); e = paper.edition
page.rows[100:220] = [page.row() for _ in range(120)]; ok(not paper.look(0, *page.window(0)) and paper.edition == e, "a menu opens: the same edition")
page.rows[0:0] = [page.row() for _ in range(300)]; ok(paper.look(0, *page.window(0)) and paper.edition == e + 1, "something came in above: a new one")
page.rows = [WHITE] * 5000; paper.new(5000); paper.look(0, *page.window(0)); e = paper.edition; page.rows = Page(5000, 2).rows; paper.look(0, *page.window(0)); ok(paper.edition == e, "an empty page fills: the same edition")

# ---- how long it takes ----
page = Page(20000, 7); page.rows = [r.randbytes(ROW) for r in [random.Random(1)] for _ in range(20000)]; paper = Paper(VIEW); paper.new(20000); w = page.window(0)
t = time.perf_counter(); paper.look(0, *w); look = time.perf_counter() - t; painting(paper, page); t = time.perf_counter(); n = 0; most = 0
while True:
    t1 = time.perf_counter(); m = paper.next(); most = max(most, time.perf_counter() - t1)
    if not m: break
    n += 1; paper.got(paper.sent)
print("a look %.1f ms, %d messages %.1f ms, the slowest %.1f ms" % (look * 1e3, n, (time.perf_counter() - t) * 1e3, most * 1e3)); ok(look < .03 and most < .05, "too slow")
print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))
