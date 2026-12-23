"""Read ahead (SPEC.md section 2): what the Kindle holds of the page besides its picture, and what is still to send. No Chrome in here.

All places are rows of the page in view dots (CSS px times zoom, rounded half up as Chrome draws it). A "V" names the page as it is now: when what was sent
before can no longer be right, V changes, and everything starts again. The Kindle keeps rows by V."""
import math, time

WISHES = ((1, 1), (1, 2), (-1, 1), (1, 3))   # the strips he is most likely to want: (side, how many views away), with the side he went to last as 1
STEPS = 14           # strips for one V at most: the four that are wished, and room for the gaps that a bar leaves
COMPARE = 60         # rows that must lie on rows sent before, before a difference says anything
STRIKES = 3          # so many V changes within a minute because the rows differed from what was sent: this page is no use for read ahead


def rows_at(css, zoom): return math.floor(css * zoom + .5)


class Ahead:
    def __init__(self, w, h, next_v, sure=False):   # sure: the Kindle also wants the place of a page that is not read ahead, and asks for its rows itself (`rows 1`)
        self.sure, self.fits = sure, False
        self.w, self.h, self.row, self.next_v = w, h, w // 8, next_v
        self.key, self.dir, self.off, self.strikes = None, 1, False, []
        self.P = self.L = None            # the picture at rest: its first row; the page's length
        self.T = self.B = 0               # bars: the most that was seen with this V
        self.ok = False
        self.new()

    def new(self):
        """What was sent before may no longer be right."""
        self.v, self.rows, self.cov, self.steps, self.T, self.B = self.next_v(), {}, [], 0, 0, 0

    # ---- the rows that are there, as pieces [a, b): sorted, never touching ----
    def add(self, a, b):
        if a >= b: return
        out = []
        for x, y in self.cov:
            if y < a or x > b: out.append((x, y))
            else: a, b = min(a, x), max(b, y)
        self.cov = sorted(out + [(a, b)])

    def gap_after(self, a, b):   # the first row of [a, b) that is not there, or None
        for x, y in self.cov:
            if y <= a: continue
            if x > a: break
            a = y
        return a if a < b else None

    def gap_before(self, a, b):  # the last row of [b, a) that is not there, or None
        for x, y in reversed(self.cov):
            if x >= a: continue
            if y < a: break
            a = x
        return a - 1 if a > b else None

    # ---- the picture at rest ----
    def see(self, key, P, L, T, B, bits, spans, ok):
        """The picture he has now: P its first row, L the page's length (0: the page does not scroll here), T and B the rows at its top and bottom that belong
        to bars that stay, bits its dots, spans where pictures lie in it as (top, bottom), ok: nothing is against read ahead. Gives the `place` to tell."""
        now = time.time()
        if self.key is None or key[0] != self.key[0]: self.off, self.strikes = False, []   # another document
        if self.key is not None and (key != self.key or (L and self.L and L != self.L)): self.new()
        self.key = key
        if L: self.L = L
        self.fits = ok = bool(ok and L > 0)
        if ok and (self.sure or not self.off):
            self.T = T if T >= self.T else (self.T + T) // 2
            self.B = B if B >= self.B else (self.B + B) // 2
            self.fits = ok = self.T + self.B <= (self.h - 200 if self.sure else self.h * 3 // 5)
        ok = ok and not self.off
        T, B, h, row = self.T, self.B, self.h, self.row
        if ok:
            if self.P is not None and P != self.P: self.dir = 1 if P > self.P else -1
            t = d = 0   # rows that lie on rows sent before, and how many of them differ (not where a picture is: its dots depend on the band they were made in)
            for j in range(T, h - B):
                old = self.rows.get(P + j)
                if old is None or any(a <= j < b for a, b in spans): continue
                t += 1
                d += old != bits[j * row:(j + 1) * row]
            if t >= COMPARE and d * 10 > t:   # a tenth or more: what was sent does not belong to this page any more
                self.strikes = [s for s in self.strikes if now - s < 60] + [now]
                if len(self.strikes) >= STRIKES: self.off = ok = False
                self.new()
        if ok:
            for j in range(T, h - B): self.rows[P + j] = bits[j * row:(j + 1) * row]
            self.add(P + T, P + h - B)
        self.P, self.ok = P, ok
        return self.tell()

    def tell(self): return (self.v, self.P, *((self.L, self.T, self.B) if self.ok or self.sure and self.fits else (0, 0, 0)))   # the `place` line

    def give_up(self): self.off, self.ok = True, False   # for this page no more

    # ---- what to fetch next ----
    def plan(self):
        """(side, place, first, stop): scroll to the place (dots) and bring rows first .. stop - 1, which lie below (side 1) or above the picture at rest; or None."""
        if not self.ok or self.off or self.steps >= STEPS: return None
        h, T, B, P, L = self.h, self.T, self.B, self.P, self.L
        S = h - T - B
        lo, hi = P + T, P + h - B   # the rows that the picture at rest has
        for side, k in WISHES:
            if side * self.dir > 0:
                end = min(L - B, hi + k * S)    # (below the page's end nothing is to be seen: the bar covers it)
                r = self.gap_after(hi, end)
                if r is not None: return 1, max(0, r - T), r, min(end, r + S)
            else:
                start = max(T, lo - k * S)
                r = self.gap_before(lo, start)
                if r is not None: return -1, max(0, r + 1 - h + B), max(start, r + 1 - S), r + 1
        return None

    def cut(self, side, P, T, B, first, stop, bits):
        """A picture was taken with its first row at P and bars of T and B: gives (a, b, dots) of the rows to send, or None. Rows that this picture cannot give
        count as done: else the same place would be asked for again and again."""
        self.steps += 1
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
        self.add(a, b)
        for r in range(a, b): self.rows[r] = bits[(r - P) * self.row:(r - P + 1) * self.row]
        return a, b, bits[(a - P) * self.row:(b - P) * self.row]
