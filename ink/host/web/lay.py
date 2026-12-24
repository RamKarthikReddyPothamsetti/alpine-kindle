"""How the page lies, seen at two moments: what of it stands on the glass while the paper moves, and what has moved, come or gone.
Knows only boxes (parts.py): no names, no sites, no Chrome. Places are dots; `place`: the row of the page at the top of the window."""
import collections, itertools, math
from parts import FREE, FIXED

ALIKE = 1.5         # dots: so near is the same place
SMALL = 40          # dots both ways: too small to be touched or read (a snow flake), it belongs to the page
MOST = .6           # of the window: what is bigger is no bar and no sticker
FULL = .95          # of the width: a bar
THIN = 20           # rows: no letter fits into a line so low
SLIT = 64           # rows: a gap so low is not worth a look
LEAST = .25         # of the window must be free, else what stands belongs to the page after all
TOP, LOW, STICKER = 0, 1, 2

NO = "no box"
WHOLE = .05         # dots: so near to a whole number is one. Else Chrome draws a letter there a little differently

Piece = collections.namedtuple("Piece", "first many to by sure")      # rows of the page that have gone somewhere: the first one, how many, where the first one is now, how far that is; sure: do they look there as before, dot by dot?
Seen = collections.namedtuple("Seen", "place boxes stood")      # stood: the numbers of those that stand


def stands(before, now, w, h):
    """Which boxes stand. before: Seen, or None; now: Seen without `stood`.
    What went along with the window stands, whatever makes it do so. What was placed by the window, too, but for one that is seen to stay with the page. What sticks, when it has left its place."""
    step, found, old = now.place - before.place if before else 0, set(), before.boxes if before else {}
    for n, (x, y, bw, bh, hold, *_) in now.boxes.items():
        if x + bw < 2 or x > w - 2 or y + bh < 2 or y > h - 2: continue
        was = old.get(n)
        if not was or was[4] != hold: stays = hold == FIXED                      # (a page may let go of a thing, or begin to hold it)
        elif abs(step) <= ALIKE: stays = n in before.stood
        elif hold: stays = abs(y - was[1] + step) > ALIKE
        else: stays = abs(x - was[0]) <= ALIKE and (abs(y - was[1]) <= ALIKE or abs(y + bh - was[1] - was[3]) <= ALIKE)
        if stays: found.add(n)
    return found


def within(box, w, h):
    """The part of a box that is in the window, as (x0, y0, x1, y1) in whole dots; None: it is too small or too big to be a bar or a sticker."""
    x0, y0, x1, y1 = (round(v) for v in (max(box[0], 0), max(box[1], 0), min(box[0] + box[2], w), min(box[1] + box[3], h)))
    return (x0, y0, x1, y1) if x1 - x0 >= SMALL and y1 - y0 >= SMALL and (x1 - x0) * (y1 - y0) <= MOST * w * h else None


def rectangles(seen, w, h, lane=None):
    """What stands as few rectangles of the window: (kind, x0, y0, x1, y1). lane: the box in which the page scrolls, when that is not the whole window; all around it stands."""
    area, found = lambda b: (b[2] - b[0]) * (b[3] - b[1]), []
    a, b, c, d = lane or (0, 0, w, h)
    pieces = [(0, 0, w, b), (0, d, w, h), (0, b, a, d), (c, b, w, d)]
    for n in seen.stood:
        x, y, bw, bh, *_ = seen.boxes[n]; r = (max(x, 0), max(y, 0), min(x + bw, w), min(y + bh, h))
        if area(r) <= MOST * w * h and not (r[0] <= a + SMALL and r[1] <= b + SMALL and r[2] >= c - SMALL and r[3] >= d - SMALL): pieces.append(r)      # not what the lane lies in
    for r in sorted(((math.floor(x0 + WHOLE), math.floor(y0 + WHOLE), math.ceil(x1 - WHOLE), math.ceil(y1 - WHOLE)) for x0, y0, x1, y1 in pieces), key=area, reverse=True):      # all that it touches: an edge between two dots is in both
        if r[2] <= r[0] or r[3] <= r[1]: continue
        for f in list(found):
            u = (min(r[0], f[0]), min(r[1], f[1]), max(r[2], f[2]), max(r[3], f[3])); both = max(0, min(r[2], f[2]) - max(r[0], f[0])) * max(0, min(r[3], f[3]) - max(r[1], f[1]))
            if area(u) <= 1.25 * (area(r) + area(f) - both): found.remove(f); r = u       # as one, but for two that only touch at a corner
        found.append(r)
    bars = [[0, y0, w, y1] for x0, y0, x1, y1 in found if x1 - x0 >= FULL * w]; rest = [f for f in found if f[2] - f[0] < FULL * w and max(f[2] - f[0], f[3] - f[1]) >= SMALL]
    top, low, out = 0, h, []
    for b in sorted(bars, key=lambda b: b[1]):
        if b[1] < top + SLIT: top = max(top, b[3])
    for b in sorted(bars, key=lambda b: -b[3]):
        if b[3] > low - SLIT and b[1] >= top: low = min(low, b[1])
    if top: out.append((TOP, 0, 0, w, top))
    if low < h: out.append((LOW, 0, low, w, h))
    return out + [(STICKER, *f) for f in sorted([b for b in map(tuple, bars) if b[1] >= top and b[3] <= low] + rest, key=lambda f: (f[1], f[0])) if f[1] < low and f[3] > top]


def beside(shapes, letters, x0, y0, w, h):
    """What of a rectangle lies outside the round corners of the things in it, and in no other of them and no line of words: {row: [(from, to)]}, counted from its corner. shapes: as parts.py has them."""
    out, rows = {}, []
    def spans(shape, y):
        """What of this row the shape covers, and what of it its corners leave free."""
        x, top, sw, sh, corners, *_ = shape; v = (y + y0 + .5 - top) / sh; left = right = 0
        for (rw, rh), above, side in zip(corners, (True, True, False, False), (0, 1, 1, 0)):
            far = (rh - v if above else v - 1 + rh) / rh if rh else 0
            if far > 0: far = rw * (1 - math.sqrt(max(0, 1 - far * far))) * sw; left, right = (max(left, far), right) if side == 0 else (left, max(right, far))
        at = lambda x: min(max(round(x) - x0, 0), w); a, b = at(x + left), at(x + sw - right); return (a, b), [(at(x), a), (b, at(x + sw))]
    if not any(c != (0, 0) for s in shapes for c in s[4]): return out
    for y in range(h):
        here = [spans(s, y) for s in shapes if s[1] <= y + y0 + .5 < s[1] + s[3]]; full = [c for c, _ in here] + [(a - x0, a + c - x0) for a, b, c, d in letters if b <= y + y0 < b + d]
        free = [f for _, all in here for f in all if f[1] > f[0]]
        for a, b in sorted(full): free = [p for c, d in free for p in ((c, min(d, a)), (max(c, b), d)) if p[1] > p[0]]
        if free: out[y] = free
    return out


def cover(rects, h):
    """The rows of the window that nothing covers, and those that something does: two lists of (from, to). The row beside it counts, too: dots.c draws a line there where two grounds meet."""
    free, row = [], 0
    for y0, y1 in sorted((max(y0 - 1, 0), min(y1 + 1, h)) for _, _, y0, _, y1 in rects) + [(h, h)]:
        if y0 - row >= SLIT: free.append((row, y0))
        row = max(row, y1)
    if sum(b - a for a, b in free) < LEAST * h: return [(0, h)], []
    ends = [0] + [r for g in free for r in g] + [h]
    return free, [(a, b) for a, b in zip(ends[::2], ends[1::2]) if b > a]


def held(a, b, before, now):
    """Does this box (a before, b now, one may be None) belong to the window and not to the page? Also when it is out of sight."""
    return bool((a or b)[4]) or bool(a and b and abs(a[1] - b[1]) <= ALIKE and before.place != now.place)


def stirred(before, now):
    """The rows of the page, as (from, to), where a box came, went, moved or grew between the two."""
    out = []
    for n in before.boxes.keys() | now.boxes.keys():
        if n in before.stood or n in now.stood: continue
        a, b = before.boxes.get(n), now.boxes.get(n)
        if held(a, b, before, now): continue
        ends = [(int(r[1] + s.place), int(r[1] + r[3] + s.place) + 1) for r, s in ((a, before), (b, now)) if r]
        if a and b and abs(a[0] - b[0]) <= ALIKE and abs(a[2] - b[2]) <= ALIKE and abs(a[1] + before.place - b[1] - now.place) <= ALIKE:
            if abs(a[3] - b[3]) <= ALIKE: continue
            low, high = sorted((ends[0][1], ends[1][1])); ends = [(max(low - SLIT, ends[0][0]), high)]       # it has another end: only there it looks different
        out += ends
    joined = []
    for a, b in sorted(out):
        if joined and a <= joined[-1][1]: joined[-1][1] = max(joined[-1][1], b)
        else: joined.append([a, b])
    return joined


def between(taken, first, to):
    """What of the rows from `first` to `to` lies in none of these (from, to)."""
    for a, b in sorted(taken) + [(to, to)]:
        if a > first: yield first, min(a, to)
        first = max(first, b)
        if first >= to: return


def whole(v): return math.floor(v + .5)      # (round() takes 1.5 and 2.5 both to 2: then the same rows would lie differently elsewhere)


def things(seen, other, before, now):
    """The things of `seen`, as (from, to, how far it has gone from `before` to `now`, None: it is not as large as before, or new, or gone). What has others in it may well have grown or be new: then it tells nothing.
    What the window holds is none of them."""
    flat, end = lambda s, n: (s.boxes[n][0], s.boxes[n][1] + s.place, s.boxes[n][0] + s.boxes[n][2], s.boxes[n][1] + s.boxes[n][3] + s.place), []
    all = sorted(((flat(seen, n), n) for n in seen.boxes if n not in before.stood and n not in now.stood and not held(before.boxes.get(n), now.boxes.get(n), before, now)), key=lambda o: (o[0][1], -o[0][3])); holds = set()
    for a, n in all:
        end = [(b, m) for b, m in end if b[3] > a[1]]; holds.update(m for b, m in end if b[0] <= a[0] and b[2] >= a[2] and b[3] >= a[3]); end.append((a, n))
    for a, n in all:
        b = flat(other, n) if n in other.boxes else None; same = b and all_near((a[0], a[2], a[3] - a[1]), (b[0], b[2], b[3] - b[1]))
        if same or n not in holds: yield whole(a[1]), whole(a[3]), (b[1] - a[1] if seen is before else a[1] - b[1]) if same else None
def all_near(a, b): return all(abs(p - q) <= ALIKE for p, q in zip(a, b))
def by_row(ways, first, n):
    """The same for each row: the way that all go that lie there, None: they do not go the same way, NO: nothing lies there."""
    rows = [NO] * n
    for a, b, d in ways:
        for r in range(max(a - first, 0), min(b - first, n)): rows[r] = d if rows[r] is NO or None not in (d, rows[r]) and abs(rows[r] - d) < WHOLE else None
    return rows


def gone(before, now, rows, longer):
    """Where the rows of the page have gone between the two: [Piece], from top to bottom; what is in none of them is new, or no more. None: nothing has moved. rows: so long was the page; longer: so much more it is now.
    Only a thing that is as large as before tells of its rows. Between two that went the same way the rows went along; what lies beyond the last one that we know goes along with it.
    Where they come to lie, nothing else may be."""
    if not any(n in now.boxes and abs(b[1] + before.place - now.boxes[n][1] - now.place) > ALIKE and not held(b, now.boxes[n], before, now) for n, b in before.boxes.items()): return None
    ways, there = list(things(before, now, before, now)), list(things(now, before, before, now)); known = [w for w in ways if w[2] is not None]
    if not any(abs(w[2]) > ALIKE for w in known): return None
    first, last = known[0], max(known, key=lambda w: w[1]); start = min(a for a, _, _ in there); there = by_row(there, start, max(b for _, b, _ in there) - start)
    runs = [(None if d is None or d is NO else d, d is NO, sum(1 for _ in g)) for d, g in itertools.groupby(by_row(ways, first[0], last[1] - first[0]))]; out, at = [(0, first[0], first[2], abs(first[2]) <= ALIKE)], first[0]
    for i, (d, bare, n) in enumerate(runs):
        if bare and runs[i - 1][0] is not None and runs[i + 1][0] is not None and abs(runs[i - 1][0] - runs[i + 1][0]) <= ALIKE: out += [(at, at + n // 2, runs[i - 1][0], True), (at + n // 2, at + n, runs[i + 1][0], True)]
        elif d is not None: out.append((at, at + n, d, True))
        at += n
    out.append((last[1], rows, last[2], abs(last[2] - longer) <= ALIKE)); pieces = []
    for a, b, d, sure in out:
        by = whole(d); taken = [(p.to, p.to + p.many) for p in pieces]; a, b = max(a, -by, 0) + by, min(b, rows, rows + longer - by) + by; r = max(a, start)      # (a thing can begin above the page)
        for lies, g in itertools.groupby(there[max(a - start, 0):max(b - start, 0)], lambda e: e is NO or e is not None and abs(e - d) < WHOLE):
            n = sum(1 for _ in g); taken += [] if lies else [(r, r + n)]; r += n
        for a, b in between(taken, a, b):
            p, exact = pieces[-1] if pieces else None, sure and abs(d - by) < WHOLE
            if p and p.to + p.many == a and p.by == by and p.sure == exact: pieces[-1] = p._replace(many=b - p.to)
            else: pieces.append(Piece(a - by, b - a, a, by, exact))
    old, new = [(p.first, p.first + p.many) for p in pieces], [(p.to, p.to + p.many) for p in pieces]      # what is neither here nor there stays until it is painted again: better than white
    pieces += [Piece(c, d - c, c, 0, False) for a, b in list(between(old, 0, min(rows, rows + longer))) for c, d in between(new, a, b)]
    return sorted(pieces, key=lambda p: p.first)


def replaced(before, now, h):
    """Are most of the things no more that were seen in the rows that both looks show? Then it may be another page. (Out of sight a page may well take things away, and what moves in its place does not count.)"""
    if not before: return False
    top, low = max(before.place, now.place) - before.place, min(before.place, now.place) + h - before.place; there = [n for n, b in before.boxes.items() if n not in before.stood and b[1] < low and b[1] + b[3] > top]
    return sum(n in now.boxes for n in there) * 2 < len(there)


def carried(before, now, place, view):
    """How far down the first things have gone that he sees when the page stands at `place`: he goes along with them. At the beginning of a page, or when one of them has stayed, he stays."""
    if place <= 0: return 0
    ways = collections.Counter(go_on(before, now, place, view)[:5])
    return 0 if not ways or 0 in ways else ways.most_common(1)[0][0]


def go_on(before, now, place, view):
    """How far down each thing has gone that he sees, from the top."""
    his = sorted(((b[1] + before.place, b[0], n) for n, b in before.boxes.items() if n in now.boxes and not held(b, now.boxes[n], before, now) and place <= b[1] + before.place < place + view), key=lambda b: b[:2])
    return [round(now.boxes[n][1] + now.place - y) for y, _, n in his]
