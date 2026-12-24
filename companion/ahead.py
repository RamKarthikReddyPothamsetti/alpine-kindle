"""Read ahead (SPEC.md section 2): what the Kindle holds of the page besides its picture, and what is still to send. No Chrome in here.

All places are rows of the page in view dots (CSS px times zoom, rounded half up as Chrome draws it). A "V" names the page as it is now: when what was sent
before can no longer be right, V changes, and everything starts again. The Kindle keeps rows by V.
A list that is built while he scrolls moves as a whole when it learns how high its parts are. So the rows are numbered by what they show, not by how far the page is scrolled:
`slid` says by how many rows the two differ. Places that come in and `plan` are the page's own, all others are our numbers."""
import math, time

WISHES = ((1, 1), (1, 2), (-1, 1), (1, 3), (1, 4))   # the strips he is most likely to want: (side, how many views away), with the side he went to last as 1
STEPS = 14           # strips for one place at most: the five that are wished, and room for the gaps that a bar leaves
EDGE = 120           # so many rows that can be compared, from the picture's upper or lower end on, tell whether the rows beyond it still belong to this page
COMPARE = 60         # rows that must lie on rows sent before, before a difference says anything
FAR = 8192           # more rows than the Kindle keeps
LAP = 160            # rows of a strip that are there already: they tell whether the page still stands where it stood
FIRST = 1000000      # the number of the page's first row for a Kindle that takes any (`ahead 2`): there is room for a page that grows at its top
STRIKES = 3          # so many V changes within a minute because the rows differed from what was sent: this page is no use for read ahead


def hollow(bits, row, top=0, bottom=0):
    """Is there nothing at all between the bars, all of it white or all of it black? A list that is being built again looks like that for a moment."""
    b = bits[top * row:len(bits) - bottom * row]
    return len(b) >= 300 * row and len(b) in (b.count(b"\0"), b.count(b"\xff"))
def rows_at(css, zoom): return math.floor(css * zoom + .5)


class Ahead:
    def __init__(self, w, h, next_v, sure=False, any=False):   # any: the Kindle takes any number for the first row;  sure: the Kindle also wants the place of a page that is not read ahead, and asks for its rows itself (`rows 1`)
        self.sure, self.fits, self.any, self.slid = sure, False, any, 0
        self.w, self.h, self.row, self.next_v = w, h, w // 8, next_v
        self.quarters = [(self.row * q // 4, self.row * (q + 1) // 4) for q in range(4)]
        self.key, self.dir, self.off, self.strikes = None, 1, False, []
        self.at = 0                       # the first row of the last picture, also of one while he scrolls
        self.P = self.L = None            # the picture at rest: its first row; the page's length
        self.T = self.B = 0               # bars: the most that was seen with this V
        self.ok = False
        self.gone = []                    # rows that the Kindle has and that are wrong now, as (first, stop): the service tells it
        self.new()

    def new(self):
        """What was sent before may no longer be right."""
        self.v, self.rows, self.cov, self.had, self.steps, self.T, self.B = self.next_v(), {}, [], [], 0, 0, 0

    # ---- the rows that are there, as pieces [a, b): sorted, never touching ----
    @staticmethod
    def joined(cov, a, b):
        if a >= b: return cov
        out = []
        for x, y in cov:
            if y < a or x > b: out.append((x, y))
            else: a, b = min(a, x), max(b, y)
        return sorted(out + [(a, b)])
    def add(self, a, b): self.cov = self.joined(self.cov, a, b)
    def anew(self, first=0, stop=0):
        """Something around may have changed: all of it is fetched once more. The Kindle keeps what it has (`had`), but for the rows first .. stop - 1, and what it lacks is fetched first."""
        for a, b in self.cov: self.had = self.joined(self.had, a, b)
        if first < stop: self.had = [p for x, y in self.had for p in ((x, min(y, first)), (max(x, stop), y)) if p[0] < p[1]]
        self.cov, self.steps = [], 0

    def gap_after(self, a, b, cov=None):   # the first row of [a, b) that is not there, or None
        for x, y in self.cov if cov is None else cov:
            if y <= a: continue
            if x > a: break
            a = y
        return a if a < b else None

    def gap_before(self, a, b, cov=None):  # the last row of [b, a) that is not there, or None
        for x, y in reversed(self.cov if cov is None else cov):
            if x >= a: continue
            if y < a: break
            a = x
        return a - 1 if a > b else None

    # ---- does a picture lie where its rows are? ----
    def lies(self, P, lo, hi, bits, skip):
        """The rows lo .. hi - 1 of a picture whose first row is P: how many of them were sent before, how many of these differ, and on how many is anything at all. Not where
        a picture is (skip): its dots depend on the band they were made in. A line of words may lie a row higher or lower than before."""
        t = d = ink = 0; row, quarters = self.row, self.quarters
        for j in range(lo, hi):
            old = self.rows.get(P + j)
            if old is None or any(a <= j < b for a, b in skip): continue
            t += 1; new = bits[j * row:(j + 1) * row]
            if old == new: ink += any(new); continue
            ink += 1
            if j > 0 and old == bits[(j - 1) * row:j * row] or old == bits[(j + 1) * row:(j + 2) * row]: continue
            pairs = [(old[a:b], new[a:b]) for a, b in quarters]; full = [x != y for x, y in pairs if any(x) or any(y)]
            d += sum(full) * 2 > len(full)   # (a small picture beside the words may have come meanwhile)
        return t, d, ink

    def moved(self, P, lo, hi, bits, skip):
        """The page has moved as a whole: how much must be added to P, so that the picture lies on the rows that were sent? 0: it cannot be said.
        And on how many of its rows is something that was sent, wherever."""
        row, quarters, where, votes, n = self.row, self.quarters, {}, {}, 0
        for p, r in self.rows.items():
            if any(r):
                for q, (a, b) in enumerate(quarters):
                    if any(r[a:b]): where.setdefault((q, r[a:b]), []).append(p)
        for j in range(lo, hi):
            r = bits[j * row:(j + 1) * row]
            if not any(r) or any(a <= j < b for a, b in skip): continue
            found = set()
            for q, (a, b) in enumerate(quarters):
                old = where.get((q, r[a:b]), ()) if any(r[a:b]) else ()
                if len(old) < 5: found.update(p - P - j for p in old)   # (the edge of a box is everywhere)
            n += bool(found)
            for k in found: votes[k] = votes.get(k, 0) + 1
        near = lambda k: sum(votes.get(k + i, 0) for i in (-1, 0, 1))
        best = max(votes, key=lambda k: (near(k), votes[k]), default=0)
        return best if near(best) >= max(40, n * .6) and near(best) > 2 * near(0) else 0, n

    def shifted(self, P, lo, hi, bits, skip, t, d, told):
        """(by, quiet): what `moved` finds, put right by what the page itself says (told: how far the rows above and below the picture have moved, None: it does not know).
        quiet: nothing around has moved and most of the picture is as before: only something in it has changed (a head that got smaller), and all that was sent stays right."""
        by = self.moved(P, lo, hi, bits, skip)[0]
        if told is None or abs(told[0] - told[1]) > 2: return by, False
        if abs(told[0]) <= 2: return (0, True) if d * 2 <= t else (by, False)
        return by or (-told[0] if t < COMPARE else 0), False   # nothing but photos in view: the dots cannot tell

    def parted(self, above, below, slid):
        """What the page itself says: the rows just above the picture have moved by `above` since the last one, those just below it by `below`; the numbers were put right by as much as `slid`
        has changed since. The rows of a side that has moved otherwise are wrong. (The dots alone do not tell it where a picture lies.)"""
        if not self.any or self.P is None: return
        P, by = self.at, self.slid - slid
        for off, first, stop in ((above - by, P - FAR, P), (below - by, P + self.h, P + self.h + FAR)):
            if abs(off) <= 2 or not any(first <= p < stop for p in (*self.rows, *(x for x, _ in self.cov))): continue
            self.gone.append((first, stop))
            self.rows = {p: r for p, r in self.rows.items() if not first <= p < stop}
            self.anew(first, stop)

    def torn(self, P, lo, hi, bits, skip):
        """A part of the page has grown or shrunk (a picture has come, a list is being built): what lies beyond the changed end of this picture was sent for another page,
        and would stand beside the new rows. It is forgotten, here and on the Kindle; there the page waits for the right rows."""
        known = [j for j in range(lo, hi) if P + j in self.rows and not any(a <= j < b for a, b in skip)]
        if len(known) < COMPARE // 2: return
        for a, b, first, stop in ((lo, known[:EDGE][-1] + 1, P + lo - FAR, P + lo), (known[-EDGE:][0], hi, P + hi, P + hi + FAR)):
            t, d, _ = self.lies(P, a, b, bits, skip)
            if d * 4 < t: continue
            self.gone.append((first, stop))
            self.rows = {p: r for p, r in self.rows.items() if not first <= p < stop}
            self.anew(first, stop)

    def drift(self, P, T, B, bits, skip, told=None):
        """A picture while the page moves, its first row at P: has the page moved as a whole meanwhile? Then `slid` is right again. Its rows are kept to compare with; the Kindle asks
        for them once more when it rests."""
        if not (self.any and self.ok): return
        P, hi, row = P - self.slid, self.h - B, self.row; t, d, _ = self.lies(P, T, hi, bits, skip)
        if t < COMPARE or d * 10 > t:
            by, quiet = self.shifted(P, T, hi, bits, skip, t, d, told)
            self.slid -= by; P += by
            if not quiet: self.torn(P, T, hi, bits, skip)
        if P != self.at: self.dir, self.steps = 1 if P > self.at else -1, 0
        self.at = P
        for j in range(T, hi):
            if not any(a <= j < b for a, b in skip): self.rows[P + j] = bits[j * row:(j + 1) * row]
        if len(self.rows) > 24000: self.rows = {p: r for p, r in self.rows.items() if abs(p - P) < 9000}

    # ---- the picture at rest ----
    def further(self, key, P, T, B, bits, skip):
        """Is it the same page further on, though its address is another one (a long list names the place he has come to)? He has scrolled, and the picture lies on the rows that were sent."""
        if not self.ok or key[0] == self.key[0] or key[0][0] != self.key[0][0] or key[1:] != self.key[1:] or P - self.slid == self.P: return False
        t, d, ink = self.lies(P - self.slid, T, self.h - B, bits, skip)
        return t >= COMPARE and ink >= COMPARE // 2 and d * 10 <= t

    def see(self, key, P, L, T, B, bits, spans, ok, floats=(), told=None):
        """The picture he has now: P its first row, L the page's length (0: the page does not scroll here), T and B the rows at its top and bottom that belong
        to bars that stay, bits its dots, spans where pictures lie in it as (top, bottom), ok: nothing is against read ahead, floats: rows
        (top, bottom) on which something floats over the page: what the page has there is fetched, too. Gives the `place` to tell."""
        now = time.time()
        if self.further(key, P, T, B, bits, (*spans, *floats)): self.key = key
        if self.key is None or key[0] != self.key[0]: self.off, self.strikes, self.slid = False, [], 0   # another document
        P, L = P - self.slid, L and L - self.slid
        if self.key is not None and key != self.key: self.new()
        elif L and self.L and L != self.L: self.anew()   # it has grown or shrunk somewhere (a list that is built while he scrolls does all the time). What the Kindle has is most likely right and better than white: it keeps it, V stays, and the rows around are fetched anew. If they are wrong, the comparison below notices
        self.key = key; own, low = T, B   # the bars of this picture
        if L: self.L = L
        self.fits = ok = bool(ok and L > 0)
        if ok and (self.sure or not self.off):
            self.T = T if T >= self.T else (self.T + T) // 2
            self.B = B if B >= self.B else (self.B + B) // 2
            self.fits = ok = self.T + self.B <= (self.h - 200 if self.sure else self.h * 3 // 5)
        ok = ok and not self.off
        T, B, h, row = self.T, self.B, self.h, self.row
        if ok:
            if self.P is not None and P != self.P: self.dir, self.steps = 1 if P > self.P else -1, 0
            skip = (*spans, *floats); t, d, ink = self.lies(P, own, h - low, bits, skip); quiet = False
            if self.any and (t < COMPARE or d * 10 > t):
                by, quiet = self.shifted(P, own, h - low, bits, skip, t, d, told)
                if by: self.slid -= by; P += by; self.L += by; self.anew(); t = 0   # what lies around may have moved less: it is fetched anew
            if quiet: pass
            elif t >= COMPARE and t < d * 10 and d * 2 <= ink: self.anew(); self.torn(P, own, h - low, bits, skip)   # a part of it is new: the rows around are fetched anew
            elif t >= COMPARE and d * 10 > t:   # most of it: what was sent does not belong to this page any more
                self.strikes = [s for s in self.strikes if now - s < 60] + [now]
                if len(self.strikes) >= STRIKES: self.off = ok = False
                self.new()
        if ok:
            a = own
            for t, b in (*sorted(floats), (h - low, h)):   # the rows between them
                for j in range(a, min(t, h - low)): self.rows[P + j] = bits[j * row:(j + 1) * row]
                self.add(P + a, P + min(t, h - low)); a = max(a, b)
        self.P, self.ok = self.at, self.ok = P, ok
        return self.tell()

    def number(self, p): return p + FIRST * self.any   # as the Kindle knows this row
    def tell(self):   # the `place` line; the last number, for a Kindle that takes any: its first row
        there = self.ok or self.sure and self.fits
        return (self.v, self.number(self.P), *((self.number(self.L), self.T, self.B) if there else (0, 0, 0)), *((self.number(-self.slid),) if self.any else ()))

    def give_up(self): self.off, self.ok = True, False   # for this page no more

    # ---- what to fetch next ----
    def plan(self, moving=False):
        """(side, place, first, stop): scroll to the place (dots) and bring rows first .. stop - 1, which lie below (side 1) or above the picture; or None.
        moving: his finger takes the page along. Then only what lies on his way counts, from the last picture on: a whole strip as soon as something is missing within a view and a half."""
        if not self.ok or self.off or self.steps >= STEPS: return None
        h, T, B, P, L, F, own = self.h, self.T, self.B, self.at if moving else self.P, self.L, -self.slid, self.slid
        lap = LAP * self.any; S = h - T - B - lap
        lo, hi = P + T, P + h - B   # the rows that the picture has
        if moving:
            cov = self.cov
            for a, b in self.had: cov = self.joined(cov, a, b)
            if self.dir > 0:
                r = self.gap_after(hi, min(L - B, hi + S * 3 // 2), cov)
                return None if r is None else (1, max(F, r - T - lap) + own, r, min(L - B, r + S))
            r = self.gap_before(lo, max(F + T, lo - S * 3 // 2), cov)
            return None if r is None else (-1, max(F, r + 1 - h + B + lap) + own, max(F + T, r + 1 - S), r + 1)
        r = self.gap_after(lo, hi)
        if r is not None: return 1, P + own, r, hi   # what floats over the picture at rest hides the page: one picture without it
        every = self.had
        for a, b in self.cov if every else (): every = self.joined(every, a, b)
        for cov in (every, self.cov) if every else (self.cov,):   # what the Kindle lacks altogether, then what may look different now
            for side, k in WISHES:
                if side * self.dir > 0:
                    end = min(L - B, hi + k * S)    # (below the page's end nothing is to be seen: the bar covers it)
                    r = self.gap_after(hi, end, cov)
                    if r is not None: return 1, max(F, r - T - lap) + own, r, min(end, r + S)
                else:
                    start = max(F + T, lo - k * S)
                    r = self.gap_before(lo, start, cov)
                    if r is not None: return -1, max(F, r + 1 - h + B + lap) + own, max(start, r + 1 - S), r + 1
        return None

    def cut(self, side, P, T, B, first, stop, bits, spans=()):
        """A picture was taken with its first row at P and bars of T and B: gives (a, b, dots) of the rows to send, or None. Rows that this picture cannot give
        count as done: else the same place would be asked for again and again."""
        self.steps += 1
        P -= self.slid; had, self.had = self.had, []   # if this gives nothing, the old rows it was laid beside may be wrong themselves: then it goes on from the picture outwards
        if self.any:
            n, d, ink = self.lies(P, T, self.h - B, bits, spans)
            lap = (T, min(self.h - B, first - P)) if side > 0 else (max(T, stop - P), self.h - B)   # the rows beside those that are wanted: are they right, only something further on has changed
            _, off, on = self.lies(P, *lap, bits, spans)
            if d >= 20 and d * 2 > ink and (on < 20 or off * 4 > on):   # the page has moved on the way there
                by, n = self.moved(P, T, self.h - B, bits, spans)
                if not by and n >= 40: return None   # (else what lay there looks different now, a picture has come: the strip is right)
                P += by
        t, b = T if T >= self.T else (self.T + T) // 2, B if B >= self.B else (self.B + B) // 2
        if t != self.T or b != self.B:   # a bar that is only there at this place: from now on it is counted
            self.T, self.B = t, b
            if self.T + self.B > self.h * 3 // 5: self.ok = False
        lo, hi, piece = max(first, P + T), min(stop, P + self.h - B), None
        if side > 0:
            a = self.gap_after(lo, hi)
            if a is not None: piece = a, next((x for x, y in self.cov if x > a), hi)   # up to the next row that is there
        else:
            z = self.gap_before(hi, lo)
            if z is not None: piece = next((y for x, y in reversed(self.cov) if y <= z), lo), z + 1
        if not piece: return None
        a, b = max(piece[0], lo), min(piece[1], hi)
        if a >= b: return None
        self.had = had; self.add(a, b)
        for r in range(a, b): self.rows[r] = bits[(r - P) * self.row:(r - P + 1) * self.row]
        return a, b, bits[(a - P) * self.row:(b - P) * self.row]
