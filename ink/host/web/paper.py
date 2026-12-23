"""The page as one long paper of rows: which are painted, which of them the Kindle holds, what it needs next, and where to look for what is missing.
Knows neither Chrome nor the line. A row is its dots, 134 bytes; its number is its place in the page. See DESIGN.md."""
from fast import pack

ROW, WHITE = 134, bytes(134)
STORE = 16384                   # so many rows the Kindle keeps, each at its number % STORE (apps/web/web.h)
PIECE = 64                      # rows in one message
AHEAD, BEHIND = 2, 1            # windows that are kept ready in the way he goes, and in the other
UNDER_WAY = 96 << 10            # bytes he has not confirmed: more of them would only wait in front of what he needs next


class Paper:
    def __init__(self, view):
        self.view, self.edition, self.sent, self.under_way = view, 0, 0, []
        self.new(0)

    def new(self, rows, place=0):
        """Another page, or this one laid out anew: no row of before is right."""
        self.edition += 1
        self.rows, self.place, self.way, self.wants = rows, place, 1, (0, 0)
        self.painted, self.clear = {}, set()                                      # clear: nothing stood in front of the row when it was painted
        self.hopeless, self.gaps = set(), None                                    # rows that no place of the window shows any better, as it is now
        self.nothing_there()

    def length(self, rows):
        for r in [r for r in self.painted if r >= rows]: del self.painted[r]; self.clear.discard(r)
        self.rows, self.gaps, self.plan = rows, None, None

    # ---- what Chrome shows ----

    def look(self, first, dots, hidden=()):
        """These rows look like this now. hidden: (from, to) of the page where something stands in front. True: they are so different that a new edition began."""
        rows = {first + i // ROW: dots[i:i + ROW] for i in range(0, len(dots), ROW)}
        behind = {r for a, b in hidden for r in range(a, b) if r not in self.hopeless}
        self.plan = None
        known = [r for r in rows if r in self.clear and r not in behind and self.painted[r] != WHITE]       # something may always come where nothing was
        anew = len(known) >= 40 and sum(rows[r] != self.painted[r] for r in known) * 2 > len(known)
        if anew: self.new(self.rows, self.place)
        for r, d in rows.items():
            if r in behind and r in self.painted: continue
            if self.painted.get(r) != d: self.painted[r] = d
            if r not in behind: self.clear.add(r)
        return anew

    def place_for(self, r, gaps):
        last = max(0, self.rows - self.view)
        for a, b in gaps:                                                         # as much new as possible beside it, in the way he goes
            p = max(0, min(r - a if r >= self.place else r - b + 1, last))
            if a <= r - p < b: return p
        return None                                                               # it stands behind something wherever we look from
    def where(self, gaps):
        """Where the window has to stand to show what is missing next. gaps: the parts (from, to) of the window that nothing covers. None: all he may soon need is painted."""
        gaps = sorted(gaps, key=lambda g: g[0] - g[1])
        if gaps != self.gaps: self.clear -= self.hopeless; self.hopeless, self.gaps = set(), gaps       # the page is longer, or a bar has gone: look again
        for r in self.order():
            if r in self.clear: continue
            p = self.place_for(r, gaps)
            if p is None:
                p = max(0, min(r if r >= self.place else r - self.view + 1, self.rows - self.view))
                self.hopeless |= {i for i in range(p, p + self.view) if self.place_for(i, gaps) is None}
            return p
        return None

    # ---- what the Kindle says ----

    def at(self, place, speed=0):
        self.place, self.plan = max(0, min(place, self.rows - self.view)), None
        if speed: self.way = 1 if speed > 0 else -1
    def want(self, first, to):
        """He stands in front of white rows. Whatever we believed, they are not there."""
        flying = {r for _, _, rows in self.under_way for r in rows}
        for r in range(max(0, first), min(to, self.rows)):
            if r not in flying: self.has[r % STORE] = None
        self.wants, self.plan = (max(0, first), min(to, self.rows)), None
    def got(self, n):
        """He has taken the first n messages of this connection."""
        self.under_way = [m for m in self.under_way if m[0] > n]
    def here(self, edition):
        """A new connection. What was under way may be lost; what he took before he still has, if it is this edition."""
        if edition != self.edition: self.nothing_there(); return
        for _, _, rows in self.under_way:
            for r in rows: self.has[r % STORE] = None
        self.sent, self.under_way, self.plan = 0, [], None
    def nothing_there(self): self.has, self.sent, self.under_way, self.plan = [None] * STORE, 0, [], None

    # ---- what goes to him ----

    def order(self):
        """The rows he may need, the most urgent first."""
        p, v, down = self.place, self.view, self.way > 0
        after, before = (AHEAD, BEHIND) if down else (BEHIND, AHEAD)
        below, above = range(p + v, min(p + v + after * v, self.rows)), range(p - 1, max(-1, p - 1 - before * v), -1)
        yield from range(*self.wants)
        yield from range(p, min(p + v, self.rows))
        yield from below if down else above
        yield from above if down else below

    def due(self, r):
        d, h = self.painted.get(r), self.has[r % STORE]
        return d is not None and (h is None or h[0] != r or h[1] != d)

    def next(self):
        """The next message, (first row, how many, packed dots), or None: nothing is due, or enough is under way."""
        if sum(m[1] for m in self.under_way) >= UNDER_WAY: return None
        if self.plan is None: self.plan = iter([r for r in self.order() if self.due(r)])
        for r in self.plan:
            if not self.due(r): continue                                          # went along with another piece
            a = b = r
            while b - a < PIECE - 1 and self.due(b + 1): b += 1
            while b - a < PIECE - 1 and a and self.due(a - 1): a -= 1
            rows = range(a, b + 1); data = pack(b"".join(self.painted[i] for i in rows))
            for i in rows: self.has[i % STORE] = (i, self.painted[i])
            self.sent += 1; self.under_way.append((self.sent, len(data), rows))
            return a, len(rows), data
        return None
