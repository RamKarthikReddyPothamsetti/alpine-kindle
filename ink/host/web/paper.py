"""The page as one long paper of rows: which are painted, which of them the Kindle holds, what it needs next, and where to look for what is missing.
Knows neither Chrome nor the line. A row is its dots, 134 bytes (181 when the Kindle is turned); its number is its place in the page. Ink is the rarer of black and white: in the dark the letters are white. See DESIGN.md."""
import math, random, time
from fast import pack
from lay import between

ROW = 134
STORE = 16384                   # so many rows the Kindle keeps, each at its number % STORE (apps/web/store.h)
KEEPS = .375                    # of them: rows farther from him than that it throws away when it needs room (store.c, slot_for)
PIECE = 64                      # rows in one message
BETWEEN = 8                     # rows: so many that he has already go along with those on both sides of them: that costs less than another message
LATE = 1.0                      # seconds (or twice as long as a message took last, on a slow line): if he still waits for rows after that, they were lost on their way
AHEAD, BEHIND = 3, 1            # windows that are kept ready in the way he goes, and in the other: no more than KEEPS
LEAD = .5                       # seconds at most: so far in front of him a page that runs is sent, for he is there when it comes
INK = 200                       # dots: so much of the page must be known behind something to see whether it shows through
EDGE = 72                       # rows: so near to the edge of the window, or of a bar, a thing can be cut so that it looks smaller than it is (dots.c, WIDE): they are looked at again from elsewhere
PATTERN = 64                    # rows after which every pattern of dots.c begins again
NEAR = 200                      # rows above and below what he sees that he may see in a moment
TOGETHER, CALM = .25, .7        # seconds: what changes by itself where he looks comes at once, all that changes within so long, and then for so long nothing more
UNDER_WAY = 96 << 10, 256 << 10 # bytes he has not confirmed: more of them would only wait in front of what he needs next; and while the page runs, when his Kindle draws and is slow to say what it has taken


def other(a, b):
    """Is it another row, and not the same with a speck on it (snow that falls over a page)?"""
    all, a, b = len(a) * 16, int.from_bytes(a, "big"), int.from_bytes(b, "big"); black = a.bit_count() + b.bit_count()
    return (a ^ b).bit_count() * 4 > min(black, all - black)


def joined(births):
    out = []
    for a, b, by in sorted(births):
        if out and out[-1][1] == a and out[-1][2] == by: out[-1] = out[-1][0], b, by
        else: out.append((a, b, by))
    return out


class Paper:
    def __init__(self, view, row=ROW):
        self.view, self.row, self.empty, self.edition, self.under_way = view, row, (bytes(row), b"\xff" * row), 0, []
        self.sent = random.getrandbits(31)                                        # the number of the last ROWS. By chance at first: an old GOT, of before a restart, means nothing then
        self.trip = 0                                                             # seconds from sending a message until he said that he has it: the longest one of late
        self.layer_lost = False                                                   # rows of something that stands did not come: web.py sends them again
        self.way = 1                                                              # he goes down, or up (-1); kept when the same page is laid out anew
        self.near = 0, 0                                                          # the rows that he keeps for certain, if he has them
        self.speed, self.said = 0, 0                                              # rows a second, down is more; when he told it
        self.runs, self.together, self.calm, self.later = False, 0, 0, False        # runs: the page moves under his finger, or by itself; together: until then changes may come; calm: not before then the next ones; later: some wait
        self.new(0)

    def new(self, rows, place=0):
        """Another page, or this one laid out anew: no row of before is right."""
        self.edition += 1
        self.rows, self.place, self.wants = rows, max(0, min(place, rows - self.view)), (0, 0)
        self.painted, self.clear = {}, set()                                      # clear: nothing stood in front of the row when it was painted
        self.hopeless, self.gaps = set(), None                                    # rows that no place of the window shows any better, as it is now
        self.has, self.plan = [None] * STORE, None                                # what is under way still is, and he goes on counting
        self.moved, self.births = [], []                                          # moved: what he has to be told: (edition before, the one after, pieces); births: (from, to, how far these rows have gone), only those that have

    def length(self, rows):
        for r in [r for r in self.painted if r >= rows]: del self.painted[r]; self.clear.discard(r)
        self.rows, self.gaps, self.plan, self.place = rows, None, None, max(0, min(self.place, rows - self.view))

    def fits(self, pieces, first, dots):
        """A way that is no whole number of rows: Chrome draws the letters at the nearest one, up or down. What it shows now, from row `first` on, says which."""
        shown, out = {first + i // self.row: dots[i:i + self.row] for i in range(0, len(dots), self.row)}, []
        for p in pieces:
            at = [] if p.sure else [r for r in range(max(p.first, first - p.by), min(p.first + p.many, first - p.by + len(shown))) if self.painted.get(r, self.empty[0]) not in self.empty]
            by = max((p.by, p.by - 1, p.by + 1), key=lambda by: sum(self.painted[r] == shown.get(r + by) for r in at)) if at else p.by
            a = max(p.first, -by); out.append(p._replace(first=a, many=p.first + p.many - a, to=a + by, by=by))
        return out
    def goes(self, pieces, rows, place):
        """The page is as before, but some of its rows have another place now (lay.gone). He has them already, so he only hears where they are."""
        old, painted, clear, has, births, under_way = self.edition, {}, set(), [None] * STORE, [], []
        for p in pieces:
            for r in range(p.first, p.first + p.many):
                if r not in self.painted: continue
                painted[r + p.by] = self.painted[r]; h = self.has[r % STORE]
                if p.sure and r in self.clear and r not in self.hopeless: clear.add(r + p.by)
                if h and h[0] == r: has[(r + p.by) % STORE] = r + p.by, h[1]
            for a, b, by in [*self.births, *((a, b, 0) for a, b in between([(a, b) for a, b, _ in self.births], p.first, p.first + p.many))]:
                a, b = max(a, p.first), min(b, p.first + p.many)
                if a < b and (by + p.by) % PATTERN: births.append((a + p.by, b + p.by, (by + p.by) % PATTERN))
        now = lambda r: next((r + p.by for p in pieces if p.first <= r < p.first + p.many), None)
        under_way = [(n, size, all and [r for r in map(now, all) if r is not None], sent) for n, size, all, sent in self.under_way]; moved = self.moved
        self.new(rows, place); self.painted, self.clear, self.has, self.births, self.under_way, self.moved = painted, clear, has, joined(births), under_way, [*moved, (old, self.edition, pieces)]
    def born(self, first, n):
        """The numbers on which the patterns of these rows hang: as they were when the page came. So they look the same wherever they go."""
        out = list(range(first, first + n))
        for a, b, by in self.births:
            for r in range(max(a, first), min(b, first + n)): out[r - first] = r - by & PATTERN - 1
        return out

    # ---- what Chrome shows ----

    def look(self, first, dots, hidden=(), doubt=True, wide=None, unsure=()):
        """These rows look like this now. hidden: (from, to) of the page where something stands in front. doubt: it may be another page altogether. wide: one byte a row, can something be cut there (None: anywhere)? True: it is another page, for most of it looks different, and a new edition began."""
        rows = {first + i // self.row: dots[i:i + self.row] for i in range(0, len(dots), self.row)}
        behind = set(rows) - {first + y for a, b in self.whole([(a - first, b - first) for a, b in between(sorted(hidden), first, first + len(rows))], first, wide) for y in range(a, b)} - self.hopeless
        for a, b in unsure:                                                       # not painted from here
            for r in range(a, b): rows.pop(r, None)
        self.plan = None
        known = [r for r in rows if r in self.clear and r not in behind and self.painted[r] not in self.empty]       # something may always come where nothing was
        anew = doubt and len(known) >= 40 and sum(other(rows[r], self.painted[r]) for r in known) * 2 > len(known)
        if anew: self.new(self.rows, self.place)
        for r, d in rows.items():
            if r in behind and r in self.painted: continue
            if self.painted.get(r) != d: self.painted[r] = d
            if r not in behind: self.clear.add(r)
        return anew

    def shows_through(self, first, dots, box, others):
        """Something stands in this box (x0, y0, x1, y1) of the look: does the page show through it as if nothing stood there? True when all that the page is known to show there can be seen as it is, and little else (a tinted sheet changes the dots: that is something); None: the page has nothing there to tell by.
        others: boxes that stand there, too; where they lie does not count."""
        mask, all, page, here, both = lambda a, b: (1 << b) - 1 & ~((1 << a) - 1), 0, 0, 0, 0; wide = self.row * 8; columns = lambda x0, x1: mask(wide - x1, wide - x0)
        for y in range(box[1], box[3]):
            if first + y not in self.clear or first + y in self.hopeless: continue
            free = columns(box[0], box[2])
            for x0, y0, x1, y1 in others:
                if y0 <= y < y1: free &= ~columns(x0, x1)
            a, b = int.from_bytes(self.painted[first + y], "big") & free, int.from_bytes(dots[y * self.row:(y + 1) * self.row], "big") & free
            all += free.bit_count(); page += a.bit_count(); here += b.bit_count(); both += (a & b).bit_count()
        if page * 2 > all: page, here, both = all - page, all - here, all - page - here + both      # the ground is black, so count the white
        return None if page < INK else both > .95 * page and here - both < .05 * all

    def whole(self, gaps, place, wide=None):
        """The rows of the window that show things whole when it stands at this place: those of the gaps, but not at an edge that can have cut something. Where the page begins and ends nothing is cut."""
        edge = lambda a, b, row: min(EDGE, (b - a) // 4) if wide is None or wide[row] else 0
        return [(a + edge(a, b, a) * (place > 0), b - edge(a, b, b - 1) * (place < self.rows - self.view)) for a, b in gaps]
    def place_for(self, r, gaps):
        last = max(0, self.rows - self.view); above, below = r - 1 in self.clear, r + 1 in self.clear; first = r >= self.place if above == below else above
        for a, b in gaps:                                                         # as much new as possible beside it: is it the first of the rows that are missing there, or the last one?
            (c, d), = self.whole([(a, b)], 1) if r in self.painted else [(a, b)]; p = max(0, min(r - c if first else r - d + 1, last))
            if p in (0, last) and (c, d) != (a, b): (c, d), = self.whole([(a, b)], p)
            if c <= r - p < d: return p
        return None                                                               # it stands behind something wherever we look from
    def where(self, gaps):
        """Where the window has to stand to show what is missing next. gaps: the parts (from, to) of the window that nothing covers. None: all he may soon need is painted."""
        gaps = sorted((g for g in gaps if g[1] > g[0]), key=lambda g: g[0] - g[1])
        if gaps != self.gaps: self.clear -= self.hopeless; self.hopeless, self.gaps = set(), gaps       # the page is longer, or a bar has gone: look again
        for r in self.order():
            if r in self.clear: continue
            p = self.place_for(r, gaps)
            if p is None:
                p = max(0, min(r if r >= self.place else r - self.view + 1, self.rows - self.view))
                self.hopeless |= {i for i in range(p, p + self.view) if self.place_for(i, gaps) is None}
            return p
        return None

    def enough(self, place):
        """Looked at again from there, and nothing better came: these rows are taken as they are."""
        rest = set(range(place, min(place + self.view, self.rows))) - self.clear; self.hopeless |= rest; self.clear |= rest

    # ---- what the Kindle says ----

    def at(self, place, speed=0):
        self.place, self.plan = max(0, min(place, self.rows - self.view)), None
        self.speed, self.said = speed, time.monotonic(); far = int(min(STORE, STORE * ROW // self.row) * KEEPS); (a, b), self.near = self.near, (self.place - far, self.place + far)
        for r in (*range(max(a, 0), min(self.near[0], b)), *range(max(self.near[1], a, 0), min(b, self.rows))):      # he may have them no more
            if self.has[r % STORE] and self.has[r % STORE][0] == r: self.has[r % STORE] = None
        if speed: self.way = 1 if speed > 0 else -1
    def want(self, first, to):
        """He stands in front of white rows. Whatever we believed, they are not there; and what should have come long ago will not come any more."""
        old = time.monotonic() - max(LATE, 2 * self.trip); self.lost(next((i for i, m in enumerate(self.under_way) if m[3] > old), len(self.under_way)))
        flying = {r for _, _, rows, _ in self.under_way for r in rows or ()}
        for r in range(max(0, first), min(to, self.rows)):
            if r not in flying: self.has[r % STORE] = None
        self.wants, self.plan = (max(0, first), min(to, self.rows)), None
    def also(self, size):
        """Something else goes to him as ROWS (what stands on the glass): it counts like ours. Gives its number."""
        self.sent += 1; self.under_way.append((self.sent, size, None, time.monotonic())); return self.sent
    def got(self, number):
        """He has taken this message. They come one after the other: what is still open before it got lost, and is due again."""
        at = next((i for i, m in enumerate(self.under_way) if m[0] == number), None)
        if at is not None: self.trip = max(time.monotonic() - self.under_way[at][3], self.trip * .9); self.lost(at); del self.under_way[0]
    def lost(self, n):
        """The first n that are under way did not come."""
        for _, _, rows, _ in self.under_way[:n]:
            if rows is None: self.layer_lost = True
            for r in rows or (): self.has[r % STORE] = None
        del self.under_way[:n]
        if n: self.plan = None
    def here(self, edition):
        """A new line, or the app is open again. What was under way may be lost; what he took before he still has, if it is this edition."""
        self.lost(len(self.under_way)); self.plan = None
        if edition != self.edition: self.has = [None] * STORE

    # ---- what goes to him ----

    def order(self):
        """The rows he may need, the most urgent first. While the page runs, those come first that he sees when they get there; what he has passed by then comes last."""
        v, down, all = self.view, self.way > 0, (AHEAD + BEHIND) * self.view; last = max(0, self.rows - v)
        p = max(0, min(self.place + round(self.speed * min(LEAD, time.monotonic() - self.said + self.trip)), last)) if self.runs else self.place
        room = max(0, self.rows - p - v); after = min((AHEAD if down else BEHIND) * v, room); before = min(all - after, p); after = min(all - before, AHEAD * v, room)      # what one side has no room for goes to the other
        below, above = range(p + v, p + v + after), range(p - 1, p - 1 - before, -1)
        a, b = self.wants; yield from range(max(a, p), b) if down else range(a, min(b, p + v))
        yield from range(p, min(p + v, self.rows))
        yield from below if down else above
        yield from above if down else below

    def due(self, r):
        d, h = self.painted.get(r), self.has[r % STORE]
        if d is None or h and h[0] == r and h[1] == d: return False
        if h is None or h[0] != r or h[1] in self.empty or not self.place - NEAR <= r < self.place + self.view + NEAR: return True      # (where nothing was something may always come)
        # He sees this row, and it has changed. Not while the page moves; and what changes in quick succession changes for him at once, and then not again for a while
        now = time.monotonic()
        if self.runs or self.together <= now < self.calm: self.later = True; return False
        if now >= self.calm: self.together, self.calm = now + TOGETHER, now + CALM
        return True
    def waits(self):
        """When changes that he shall see are due: seconds from now; inf: there are none, or they wait for him."""
        return max(0, self.calm - time.monotonic()) if self.later and not self.runs else math.inf
    def touched(self): self.calm = 0; self.plan = None                          # what he has caused himself comes at once

    def beside(self, r, way, most):
        """The next row that is due beside this one, at most `most` rows away; between the two lie only a few that he has already."""
        for i in range(1, min(BETWEEN, most) + 1):
            if self.painted.get(r + way * i) is None: return None
            if self.due(r + way * i): return r + way * i
        return None
    def next(self):
        """The next message, (its number, first row, how many, packed dots), or None: nothing is due, or enough is under way."""
        if sum(m[1] for m in self.under_way) >= UNDER_WAY[self.runs]: return None
        if not self.waits(): self.plan, self.later = None, False
        if self.plan is None: self.plan = iter([r for r in self.order() if self.due(r)])
        for r in self.plan:
            if not self.due(r): continue                                          # went along with another piece
            a = b = r
            while (n := self.beside(b, 1, PIECE - 1 - (b - a))) is not None: b = n
            while (n := self.beside(a, -1, PIECE - 1 - (b - a))) is not None: a = n
            rows = range(a, b + 1); data = pack(b"".join(self.painted[i] for i in rows))
            for i in rows: self.has[i % STORE] = (i, self.painted[i])
            self.sent += 1; self.under_way.append((self.sent, len(data), rows, time.monotonic()))
            return self.sent, a, len(rows), data
        return None
