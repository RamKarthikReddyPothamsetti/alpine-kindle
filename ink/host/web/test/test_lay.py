"""What stands on the glass and what has moved, by boxes alone (lay.py)."""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lay
from lay import LOW, STICKER, TOP, Seen
from parts import FIXED, FREE, STICKS
checks = bad = 0; W, H = 1072, 1448
def is_(got, right, words):
    global checks, bad; checks += 1
    if got != right: bad += 1; print("FAILED: %s: %s, not %s" % (words, got, right))
def seen(place, page, glass={}):
    """The page's boxes by rows of the page, those of the glass by places on it."""
    return Seen(place, {**{n: (x, y - place, w, h, hold) for n, (x, y, w, h, hold) in page.items()}, **glass}, frozenset())
def then(before, now): return now._replace(stood=lay.stands(before, now, W, H))
def both(p, q, page, glass={}, glass2=None):
    a = then(None, seen(p, page, glass)); return a, then(a, seen(q, page, glass if glass2 is None else glass2))

text = {i: (36, i * 300, 1000, 260, FREE) for i in range(1, 60)}
# ---- what stands ----
bar, low, dot = {100: (0, 0, W, 112, FIXED)}, {101: (0, H - 140, W, 140, FIXED)}, {102: (900, 1250, 120, 120, FIXED)}
a, b = both(0, 1200, text, {**bar, **low, **dot}); is_(b.stood, {100, 101, 102}, "bars and a button stand"); is_(a.stood, b.stood, "and are known at the first look")
is_(lay.rectangles(b, W, H), [(TOP, 0, 0, W, 112), (LOW, 0, H - 140, W, H), (STICKER, 900, 1250, 1020, 1370)], "as rectangles")
_, b = both(0, 1200, text, {103: (0, 0, W, 112, FREE)}); is_(b.stood, {103}, "what a page holds by itself stands, too")
_, b = both(0, 1200, {**text, 104: (0, 500, W, 100, STICKS)}); is_(b.stood, set(), "what could stick but has not left its place does not stand")
_, b = both(0, 1200, {**text, 104: (0, 500, W, 100, STICKS)}, {}, {104: (0, 0, W, 100, STICKS)}); is_(b.stood, {104}, "what sticks stands")
_, b = both(0, 1200, {**text, 105: (0, 300, W, 100, FIXED)}); is_(b.stood, set(), "placed by the window, but seen to go with the page: it does not stand")
_, b = both(0, 1200, text, {106: (0, 0, W, H, FIXED), 107: (500, 700, 8, 8, FIXED)}); is_(lay.rectangles(b, W, H), [], "snow over the whole window, and a flake: nothing stands")
_, b = both(0, 1200, text, {**bar, 108: (30, 20, 200, 60, FIXED), 109: (0, 112, W, 60, FIXED)}); is_(lay.rectangles(b, W, H), [(TOP, 0, 0, W, 172)], "a bar with things in it and one below it is one bar")
is_(lay.rectangles(Seen(0, {}, frozenset()), W, H, (0, 120, W, 1300)), [(TOP, 0, 0, W, 120), (LOW, 0, 1300, W, H)], "a list that scrolls instead of the page: all around it stands")
is_(lay.cover([(TOP, 0, 0, W, 112), (LOW, 0, 1300, W, H)], H), ([(113, 1299)], [(0, 113), (1299, H)]), "what is free")
is_(lay.cover([(TOP, 0, 0, W, 1200)], H), ([(0, H)], []), "nearly nothing is free: it belongs to the page after all")

a = then(None, seen(0, {**text, 110: (100, 300, 300, 200, FREE)})); b = then(a, seen(0, text, {110: (100, 300, 300, 200, FIXED)})); is_(b.stood, {110}, "the page begins to hold something: it stands")

# ---- what has moved ----
lower = {n: (x, y + 640 if y > 900 else y, w, h, hold) for n, (x, y, w, h, hold) in text.items()}; a = then(None, seen(3000, text)); b = then(a, seen(3000, lower))
is_(lay.carried(a, b, 3000, H), 640, "something came in above: he goes along"); is_(lay.carried(a, then(a, seen(3000, text)), 3000, H), 0, "nothing moved"); is_(lay.carried(a, b, 0, H), 0, "at the top he stays")
twins = {(1, 7): (*text[13][:2], 300, 200, FREE), 7000: (*text[13][:2], 200, 100, FREE)}; is_(lay.carried(then(None, seen(3000, {**text, **twins})), then(a, seen(3000, {**lower, **{n: (x, y + 640, w, h, f) for n, (x, y, w, h, f) in twins.items()}})), 3000, H), 640, "two things begin at the same dot, one of them in a frame")
is_(lay.carried(a, then(a, seen(3000, {n: b if n > 13 else text[n] for n, b in lower.items()})), 3000, H), 0, "something came in below what he reads first: he stays")
a = then(None, seen(3227, text, {n: (20 * n, -100, 60, 40, FIXED) for n in range(100, 106)})); b = then(a, seen(0, text, {n: (20 * n, -90, 60, 40, FIXED) for n in range(100, 106)}))
is_(lay.carried(a, b, 3100, H), 0, "a bar that hid itself comes back: he does not go along with it"); is_(lay.stirred(a, b), [], "nor has anything of the page moved")
a = then(None, seen(0, text)); b = then(a, seen(0, {**text, 200: (36, 9000, 1000, 80, FREE)})); is_(lay.stirred(a, b), [[9000, 9081]], "something came, out of sight")
b = then(a, seen(0, {**text, 30: (36, 9000, 1000, 400, FREE)})); is_(lay.stirred(a, b), [[9197, 9401]], "something has grown: only its end looks different")
is_(lay.stirred(a, then(a, seen(1448, text))), [], "the window went on: nothing has moved")

# ---- where the rows have gone ----
def went(old, new, rows=9000, longer=0): a = then(None, seen(3000, old)); return lay.gone(a, then(a, seen(3000, new)), rows, longer)
by = lambda pieces: [(p.first, p.many, p.by, p.sure) for p in pieces or []]
is_(went(text, text), None, "nothing has gone anywhere"); is_(by(went(text, lower, 9000, 640))[-1][2:], (640, True), "all below it has gone along")
class Page:
    """Blocks below one another, some side by side, some in a box around them; every row knows what it shows."""
    def __init__(self, r):
        self.r, self.n, self.blocks, self.lifted = r, 0, [], {}
        for _ in range(r.randrange(20, 60)): self.blocks.append(self.block())
    def block(self): self.n += 1; two = self.r.random() < .2; return [self.n, [self.r.choice((40, 51, 98, 230, 700)) for _ in range(1 + two)], self.r.choice((0, 0, 0, .25, .5))]
    def lies(self):
        boxes, rows, y = {}, [], 0
        for n, heights, more in self.blocks:
            y += 30 + more
            for i, h in enumerate(heights): boxes[n * 10 + i] = (36 + 500 * i, y, 480 if len(heights) > 1 else 1000, h, FREE)
            rows += [()] * (lay.whole(y) - len(rows)); rows += [tuple((n, i, q) for i, h in enumerate(heights) if q < h) for q in range(max(heights))]; y += max(heights)
        for n, by in self.lifted.items():                           # lifted out of its place, over something else
            if n in boxes: x, top, w, h, hold = boxes[n]; at = lay.whole(top); boxes[n] = (x, top + by, w, h, hold); rows += [()] * (at + by + h - len(rows)); own = lambda d: (d[0] * 10 + d[1] == n); rows[:] = [tuple(d for d in row if not own(d)) for row in rows]; rows[at + by:at + by + h] = [(*row, (n // 10, n % 10, q)) for q, row in enumerate(rows[at + by:at + by + h])]
        rows[:] = [tuple(sorted(row)) for row in rows]; boxes[5] = (0, 0, W, y, FREE); return boxes, rows
    def changes(self):
        for _ in range(self.r.randrange(1, 4)):
            what, i = self.r.random(), self.r.randrange(len(self.blocks))
            if what < .4: self.blocks.insert(i, self.block())
            elif what < .7: del self.blocks[i]
            elif what < .9: self.blocks[i][1] = [self.r.randrange(40, 900) for _ in self.blocks[i][1]]
            elif what < .95: self.lifted[self.blocks[i][0] * 10] = self.r.randrange(0, 400)
            else: self.blocks.append(self.blocks.pop(i))
kept = could = 0
for seed in range(int(os.environ.get("RUNS", 400))):
    r = random.Random(seed); page = Page(r); old, before = page.lies(); page.changes(); new, after = page.lies(); pieces = went(old, new, len(before), len(after) - len(before)) or []
    wrong = [(r, p) for p in pieces if p.sure for r in range(p.first, p.first + p.many) if before[r] != after[r + p.by]]; is_(wrong[:1], [], "by chance %d: rows that have gone somewhere look as before" % seed)
    places = [r for p in pieces for r in range(p.to, p.to + p.many)]; is_(len(places), len(set(places)), "by chance %d: no two on one place" % seed)
    if pieces: where = {d: i for i, d in enumerate(after) if d}; could += sum(d in where for d in before if d); kept += sum(after[r + p.by] == before[r] != () for p in pieces for r in range(p.first, p.first + p.many))
top = {1: (0, -60, W, 160, FREE), 2: (0, 200, W, 300, FREE), 3: (0, 600, W, 300, FREE)}; low = {n: (x, y + 80, w, h, hold) for n, (x, y, w, h, hold) in top.items()}
pieces = lay.gone(Seen(0, top, frozenset()), Seen(0, low, frozenset()), 2000, 80); is_([p for p in pieces if p.first < 0 or p.to < 0 or p.first + p.many > 2000 or p.to + p.many > 2080 or p.many < 1], [], "a thing begins above the page, and all goes down: only rows of the page have moved"); is_(any(p.first == 0 and p.to == 80 for p in pieces), True, "the first of them, too: %s" % pieces)
is_(kept > .85 * could, True, "most rows that are still there are found: %d of %d" % (kept, could))
print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))
