"""One tab as he sees it: a paper of rows that Chrome's window paints, and what stands on the glass above it.
One thing at a time: plan() names the most urgent, turn() does it. What he did goes first, then what he waits for and sees, then what he may need soon. Knows the engine only by its calls (DESIGN.md, "The engine")."""
import collections, time
import fast, lay
from chrome import Gone, No
from films import Films
from moves import OWN
from paper import AHEAD, EDGE, Paper

NEVER = float("inf")
HURRY, CALM = 1, .15       # seconds: for so long after a touch every change is its answer; and we stay until nothing has changed for a moment
APART = 1                  # seconds at most that the window is not where he is while there is more to read ahead
AROUND = 48                # dots around a thing with round corners while its dots are made: a ground for dots.c (WIDE), and whole bytes
STIR, PATIENCE = .3, 60    # seconds until rows are looked at again that move by themselves where he does not see them: twice as long each time, up to this
PIECES = 6                 # of a picture that is higher than the window, at most
NORMAL, LARGEST = 1.08, 5  # times: he may make a page so much larger; what is hardly larger is as before
SMALL = .02                   # of the window: a thing that can go away when a film would lie half over it
LEAVE = 100                   # rows: so far from what he sees a picture may wait until it is seen whole
PULLS, ANSWERS = ("key", "finger", "wheel"), .45        # what brings the next film; seconds until something of it is to be seen
PULL = 100                    # dots: so far his finger goes for the next film
LINE = 2                   # rows: so thick is the line below a film
GIVE_UP = 8                # seconds: a page that has painted nothing until then is shown as it is

WRITING = {"type", "key", "replace", "move"}
Layer = collections.namedtuple("Layer", "kind x y w h rows")            # what stands: kind (lay.py), its place on the glass, its rows of dots


class Page:
    """talk: where the messages for him go (talk.py)."""
    def __init__(self, tab, talk, w, h, dark=False, films=None):
        self.films = films or Films(lambda *_: None, talk, lambda: self)                     # the film in it that he watches (films.py)
        self.tab, self.talk, self.w, self.h, self.dark, self.paper = tab, talk, w, h, dark, Paper(h, (w + 7) // 8)
        self.glass, self.scale, self.zoom, self.aside = w, tab.scale, 1, None                # glass: so wide is what he sees; scale: the size of his letters; zoom: so many times larger he has made this page with two fingers: the paper (w) is as much wider; aside: the glass goes so far to the right on it (None: it stays)
        self.deeds, self.resting, self.touched = collections.deque(), True, -NEVER           # deeds: what he did, not done yet: (name, values)
        self.written = self.steps = self.along = 0                                           # written: the number of the last letter that is in the page; steps: counts whenever he moves; along: whenever he was carried along
        self.where_from = {}                                                                 # {an edition before: (the one after it, where its rows are in that)}
        self.goes, self.begin = ("to", 0), 0                                                 # goes: what he has not been told: he is taken ("to", this place), or ("by", so many rows) along with what he sees; None: he stays. begin: where he shall be, once the page is long enough
        self.address, self.title, self.back, self.forward, self.behind = "", "", False, False, []      # behind: the pages under this one that it was opened from, each with his place there
        self.entry, self.his, self.passed, self.before, self.after = None, False, set(), [], []      # the number of this page in the tab's history; has he done anything here; pages that only sent him on: back leaves them out; where back and forward lead
        self.book, self.things = None, []                                                    # book: the page that becomes a book: (its text, numbers of the pictures still missing, those that are there); things: ready for web.py to hand over
        tab.wants_away = lambda: any(d[0] in ("go", "do") for d in self.deeds); tab.watch(True); self.arrives()
    def arrives(self):
        """Another document: nothing of before counts."""
        self.films.arrives()
        if self.book: self.book = None; self.talk.say("The page was not saved, because another one has come.")
        self.pulls_by = 0                                                                    # which of PULLS this page understands
        self.readable = None                                                                 # is there something to read that could be saved? None: not asked yet
        if self.zoom != 1: self.becomes(self.glass, self.h, self.scale, self.dark)
        self.tab.fresh, self.since, self.lane, self.own = False, time.monotonic(), None, True      # lane: which thing scrolls, and how far it has gone to the side; own: the page itself says where he begins
        self.touched, self.paper.way = -NEVER, 1; self.field, self.marks, self.tapped, self.held = None, None, False, False; self.anew()      # field: where he writes; marks: (is it in the field, the boxes, the address of a link); tapped, held: he has just tapped a field, held a word, and is owed an answer
    def anew(self):
        self.screens = None                                                                  # (first place, step): the page goes from screen to screen
        self.seen, self.gaps, self.flat, self.layers, self.others = None, [(0, self.h)], False, [], []      # seen: how the page lay at the last look; gaps: the rows of the window that nothing covers
        self.airy, self.solid, self.hints = set(), set(), {}                                 # of what stands: the page shows through it; it does not; it seemed so once, from this place
        self.lines = {}                                                                      # thin lines that stood on the glass when he was last at rest
        self.photos = {}                                                                     # {number of a picture: (so many of its rows we saw at most, so it was a photo or not)}
        self.window, self.home, self.at_home, self.looked = None, None, 0, 0                # where the window was sent, where it was last sent for him, and when; when we last looked at all
        self.soon = False                                                                    # something of ours hangs on the next look
        self.tried = None                                                                    # from where we have just looked ahead
        self.waits, self.moved, self.moved_at, self.patience = [], [], NEVER, 0             # rows to look at again: when their pictures are there; those that move by themselves, when they had some time
        self.asks = False                                                                    # the page has changed somewhere: where?
        self.nudged = None                                                                   # when to look whether another film has come, and what was before
        self.pulled = None                                                                   # (how far his finger has come on a page that is nothing but a film, has that brought another one)

    # ---- what the Kindle says of the paper ----
    def at(self, edition, place, speed, how):
        """He is there now. how: 1 a finger is down, 2 it runs, 0 he rests."""
        if edition != self.paper.edition: return
        if how or place != self.paper.place: self.begin, self.patience, self.steps = 0, 0, self.steps + 1; self.tab.moves.touched(time.monotonic())
        self.his = self.his or bool(how)
        self.paper.at(place, speed); self.resting = not how; self.paper.runs = bool(how)
    def want(self, edition, first, to):
        if edition == self.paper.edition: self.paper.want(first, to)

    # ---- what next ----
    def plan(self):
        """The next thing to do: (when, what). What is due later never holds up what can be done now."""
        t, paper, now = self.tab, self.paper, time.monotonic(); later = []
        if t.closed: return now, self.returns
        if t.fresh: return now, self.arrives
        if self.deeds: return now, self.does
        if self.nudged: later.append((self.nudged[0], self.has_brought))
        if self.nudged and now >= self.nudged[0]: return now, self.has_brought
        if t.leaving: return t.stuck(), t.nudge                                                     # until the next page is there Chrome says little about this one
        if self.seen is None: return (now if t.painted or not t.is_ready() else self.since + GIVE_UP), self.look_home if t.painted or t.is_ready() else t.ready
        if t.turned: return now, self.reads_address
        if now >= t.first_by: return now, lambda: t.casts(2 * t.wait)
        stays = self.resting and self.films.stays()                                         # the window does not leave a film that would stop then
        gaps = [(a, b - t.step + 1) for a, b in self.gaps]                                  # (it may come to stand that much higher)
        if not self.resting and not stays and (p := paper.where(gaps)) is not None: return now, lambda: self.look_ahead(p)      # he comes there in a moment: nothing else is as urgent
        for w in self.waits:
            if not stays and not w[2] & t.pictures: return now, lambda: self.again(w)
        away, hurry = self.window != paper.place, now < self.touched + HURRY
        if self.resting:
            if self.soon or self.home != paper.place or 0 < self.begin <= paper.rows - self.h or (away and (now > self.at_home + (OWN if hurry else APART) or (hurry and t.stirred))): return now, self.look_home
            due = t.moves.due(now)
            if not away and due < NEVER:
                if hurry or now >= due: return now, self.look_home
                later.append((due, self.look_home))
            if hurry and now < self.looked + CALM: return self.looked + CALM, self.nothing
        if t.stirred: t.stirred, self.asks = False, True; self.later()
        again = NEVER if stays else self.moved_at
        if now >= again: return now, self.moves
        p = None if stays or not self.resting else paper.where(gaps)
        if p is not None: return now, lambda: self.look_ahead(p)
        if self.book: return now, self.next_picture
        if self.resting and away: return now, self.look_home
        if self.readable is None and not t.loading: return now, self.asks_readable
        return min(later + [(again, self.moves), (t.first_by, self.nothing)], key=lambda l: l[0])
    def due(self): return max(0, min(self.plan()[0] - time.monotonic(), self.paper.waits()))
    def turn(self):
        """Does what is due. False: nothing was."""
        when, what = self.plan()
        if not what or when > time.monotonic(): return False
        try: what()
        except No: self.tab.chrome.turn(.02)                                                 # most often it is just becoming another page; what he did in this moment is lost, as in any browser
        return True
    def nothing(self): pass
    def reads_address(self):
        self.address, self.title, i, all = self.tab.history(); self.tab.turned = False
        if self.entry in all[:i]: self.passed.update(all[all.index(self.entry) + self.his:i])      # those he has been sent on from without having done anything there
        if all[i] != self.entry: self.entry, self.his = all[i], False
        stays = lambda some: [n for n in some if n not in self.passed]; self.before, self.after = stays(all[:i]), stays(all[i + 1:]); self.back, self.forward = bool(self.before or self.behind), bool(self.after)

    # ---- looking ----
    def look_home(self):
        """The window goes where he is, and the page knows that he is there."""
        t, paper, self.soon = self.tab, self.paper, False; was_home = self.own or self.window == paper.place
        rows = t.go(None).rows if self.begin else 0; begins = 0 < self.begin <= rows - self.h      # the page is long enough for the place where he shall be
        if begins:
            if self.seen: paper.length(rows); self.goes = ("to", self.begin)
            paper.place = self.begin
        here, steps, along = paper.place, self.steps, self.along
        stand = self.look(None if was_home and not begins else here, True)
        if stand is None: return
        if begins: self.begin = 0
        self.own, self.tried, self.at_home = False, None, time.monotonic()
        if self.steps != steps: self.window, self.home = here, None                          # he has gone on meanwhile
        else:
            self.window, self.home = paper.place if self.along == along else None, paper.place      # (carried along: the window still has to go there)
            if stand.itself is not None and was_home and not self.moving() and abs(stand.itself - paper.place) > 1:      # the page went somewhere by itself: he goes along. (Not when we were looking ahead: then it has taken that for his place)
                paper.at(stand.itself); self.goes = ("to", paper.place); self.home = None
        self.reads_address(); self.reads_marks(stand)
    def look_ahead(self, place):
        self.window = place
        if self.look(place) is None: return
        if self.tried == place: self.paper.enough(place)                                     # the second time from there, and still something was missing: it does not get better
        self.tried = place
    def moving(self): return not self.resting
    def looks_soon(self): self.soon = True
    def stirs(self): self.asks = True; self.later()
    def looks_again(self, a, b): self.moved.append((a, b)); self.later()
    def elsewhere(self): return self.window not in (None, self.paper.place)
    def again_at(self, box):
        """At this place (as `on_paper` gives it) he shall see something else now."""
        self.soon = True
        if not box[0]: self.other(box[2], box[2] + box[4] + LINE)

    def look(self, place, his=False, picture=True):
        """One look from `place` (None: from where the window stands). Gives how the page stands there; None: he did something meanwhile, or the page went on, and it is not worth its while.
        Without a picture: only whether something lies elsewhere now."""
        t, paper, looked = self.tab, self.paper, time.monotonic(); s = t.go(place, his)
        for kind in s.refused: self.talk.say("This link leads to a program (%s), not to a page." % kind)
        first, last = min(paper.place - self.h, s.place) - self.h, max(paper.place + (AHEAD + 1) * self.h, s.place) + self.h; near = (first - s.place, last - s.place) if self.seen else (-NEVER, NEVER)
        if picture: t.attends = his
        under_way = set(t.pictures); high, colours, parts = t.look(near, not his and not s.box and all(self.seen.boxes[n][4] for n in self.seen.stood)) if picture else (self.high, None, t.parts(near))
        if not his and self.deeds: return None
        if self.films.alone(): parts = parts._replace(pictures=[p for p in parts.pictures if p[2] * p[3] < .8 * self.w * high])      # what the page has behind its only film, for its looks
        if colours and self.films.alone(): colours, parts = self.clears(colours, parts, self.films.lies(s.place), high)
        since = t.since(); under_way |= t.pictures                                           # also those that have begun or ended meanwhile
        if since == 2 and s.lane: self.soon = True; return None                              # it went somewhere while we looked: nothing fits together
        if (s.lane, s.aside) != self.lane:                                                   # another thing scrolls now, or the page has gone to the side
            stays = self.lane and s.lane == self.lane[0]; self.lane = s.lane, s.aside; self.anew(); self.goes = self.goes if stays else ("to", s.place); paper.new(s.rows, paper.place if stays else s.place)
        self.flat, before = not s.lane, self.seen
        now = lay.Seen(s.place, parts.boxes, ()); now = now._replace(stood=lay.stands(before, now, self.w, high) - self.airy)
        longer = s.rows - paper.rows; longer = longer if longer > 0 or longer < -2 * t.scale else 0      # (at its very end a page can be a dot longer)
        dots, wide = self.dots(colours, parts, 0, 0, self.w, high, s.place, his) if picture else (None, None)
        old, before = before, before and self.follows(before, now, longer, dots)
        if before is not old and dots: dots, wide = self.dots(colours, parts, 0, 0, self.w, high, s.place, his)      # their patterns hang on where the rows were
        if longer: paper.length(s.rows)
        if his: self.films.glance = colours, high, parts.pictures
        if dots and his and self.films.tapped_on: dots = self.films.stands_in(dots, colours, high)
        if dots: dots = self.with_film(dots, s.place, high)
        if dots and not self.flat: now = now._replace(stood=now.stood - self.shows_through(now, dots, high, {l[6] for l in parts.letters}))
        if his: self.hides_bars(now)
        rects = lay.rectangles(now, self.w, high, s.box); self.gaps, hidden = lay.cover([] if self.flat else rects, high)
        if before: self.compare(before, now, high)
        self.seen, self.high = now, high
        if not picture: self.films.looked(parts, s, None, high); return s
        self.looked = time.monotonic()
        changing = self.changing(looked, s.place) if his else []
        if his: t.moves.look(looked); t.film_at = self.films.in_window(s.place)
        paper.look(s.place, dots, [(s.place + a, s.place + b) for a, b in hidden], lay.replaced(old, now, high), wide, changing if his else [] if self.tried == s.place else self.cut(parts, s.place, high))
        if under_way: self.waits = [w for w in self.waits if w[0] != s.place][-8:] + [(s.place, s.place + high, under_way)]
        if since and not his: self.moved.append((s.place, s.place + high)); self.later()     # it was still changing there
        if his: self.stands(rects if hidden else [], high, colours, parts); self.others = [(x0, s.place + y0, x1 - x0, y1 - y0, ways) for x0, y0, x1, y1, ways in s.others]; self.screens = s.screens if self.w == self.glass else None      # (a larger page is wider than the glass: he goes about in it freely)
        self.films.looked(parts, s, colours if his else None, high)
        return s
    def changing(self, looked, place):
        """Rows that he has, and where something is just changing by itself: they stay as they are until that has come to its end, so that he never sees the old and the new one half over each other. What his finger has set going he sees at once."""
        return [] if looked < self.touched + HURRY else [(r, r + 1) for a, b in self.tab.moves.changing(looked) for r in range(place + a, place + b) if r in self.paper.painted]
    def cut(self, parts, place, high):
        """Rows out of his sight, of pictures that this window does not show whole though it could, and never has: what they are is not known yet. They are painted when it does."""
        def known(n, h): seen, photo = self.photos.get(n, (0, 0)); return photo == 1 or seen >= int(h)
        rows = [(int(y), int(y + h)) for x, y, w, h, n, held in parts.pictures if held is None and lay.THIN < h < high - 2 * EDGE and (y < 0 or y + h > high) and not known(n, h)]
        return [(place + max(a, 0), place + min(b, high)) for a, b in rows if place + b < self.paper.place - LEAVE or place + a > self.paper.place + self.h + LEAVE]
    def clears(self, colours, parts, film, high):
        """The only film of a page: something small that it would lie half over goes away as a whole. (What stands at the edges is kept free by films.js; this came after that, or stands in the middle.)"""
        x0, y0, x1, y1 = film
        def half(b): x, y, a, c = b[0], b[1], b[0] + b[2], b[1] + b[3]; return x < x1 - 2 and a > x0 + 2 and y < y1 - 2 and c > y0 + 2 and not (x >= x0 - 2 and a <= x1 + 2 and y >= y0 - 2 and c <= y1 + 2) and b[2] * b[3] < SMALL * self.w * high
        things = parts.letters + parts.pictures + parts.signs; gone = [b for b in things if half(b)]
        grounds = {n for n, b in parts.boxes.items() if half(b) and not any(b[0] <= t[0] + t[2] / 2 < b[0] + b[2] and b[1] <= t[1] + t[3] / 2 < b[1] + b[3] and not half(t) for t in things)}; gone += [parts.boxes[n] for n in grounds]
        if not gone: return colours, parts
        out = bytearray(colours)
        for b in gone:
            a, c, top, low = max(0, int(b[0]) - 2), min(self.w, int(b[0] + b[2]) + 3), max(0, int(b[1]) - 2), min(high, int(b[1] + b[3]) + 3)
            around = [(x, r) for r in range(top, low, 4) for x in (a - 2, c + 1)] + [(x, r) for x in range(a, c, 4) for r in (top - 2, low + 1)]
            seen = collections.Counter(colours[(r * self.w + x) * 3:(r * self.w + x) * 3 + 3] for x, r in around if 0 <= x < self.w and 0 <= r < high and not (x0 <= x < x1 and y0 <= r < y1))
            for r in range(top, low) if seen else (): out[(r * self.w + a) * 3:(r * self.w + c) * 3] = seen.most_common(1)[0][0] * (c - a)
        return bytes(out), parts._replace(letters=[l for l in parts.letters if not half(l)], pictures=[p for p in parts.pictures if not half(p)], signs=[s for s in parts.signs if not half(s)], boxes={n: b for n, b in parts.boxes.items() if n not in grounds}, shapes=[s for s in parts.shapes if not half(s)])
    def with_film(self, dots, place, high):
        """Where a film is, Ink shows it. The rows there stay as they were, or show it as it stands; below it is a thin line."""
        box, still = self.films.on_paper(); row = (self.w + 7) // 8
        if not box or box[2] + box[4] + LINE <= place or box[2] >= place + high: return dots
        out, whole = [int.from_bytes(dots[i:i + row], "big") for i in range(0, len(dots), row)], (1 << 8 * row) - 1; to = lambda bits, x, w: (bits << 8 * row - x - w if x + w <= 8 * row else bits >> x + w - 8 * row) & whole      # so many bits, from dot x on
        def lay(x, first, w, h, rows):
            for r in range(max(first, place), min(first + h, place + high)):
                new = rows(r)
                if new is not None: mask = to((1 << w) - 1, x, w); out[r - place] = out[r - place] & ~mask | new & mask
        _, x, first, w, h = box; old = self.paper.painted.get; lay(x, first, w, h, lambda r: int.from_bytes(old(r), "big") if old(r) else None); lay(x, first + h, w, LINE, lambda r: -1)
        if still: (a, b, c, d), rows = still; lay(a, b, c, d, lambda r: to(int.from_bytes(rows[r - b], "big"), a, c))
        return b"".join(n.to_bytes(row, "big") for n in out)
    def hides_bars(self, now):
        """A thin line that stands on the glass and grows or shrinks tells how far he has read, or how far something has loaded. Ink shows both itself."""
        lines = {n: now.boxes[n] for n in now.stood if now.boxes[n][3] <= lay.THIN}
        for n in lines.keys() & self.lines.keys():
            if abs(lines[n][2] - self.lines[n][2]) > 2 and isinstance(n, int): self.tab.hides(n)
        self.lines = lines
    def shows_through(self, now, dots, high, written):
        """Those of what stands through which the page can be seen, such as snow over a bar: they hide nothing, so they count as nothing. But not those in which something is written (written: their numbers): that would stay in the page. One look is no proof: what has only just left its place in the page looks like the page
        there. It takes two from different places, and nothing against it ever."""
        boxes = {n: b for n in now.stood if (b := lay.within(now.boxes[n], self.w, high))}; found = set()
        for n, b in boxes.items():
            if n in written: self.solid.add(n)
            if n in self.solid: continue
            through = self.paper.shows_through(now.place, dots, b, [o for m, o in boxes.items() if m != n])
            if through is False: self.solid.add(n)
            elif through and abs(self.hints.setdefault(n, now.place) - now.place) > b[3] - b[1]: found.add(n)
        self.airy |= found; return found
    def follows(self, before, now, longer, dots):
        """When something has come in above, or gone, the rows below it only have another place: the paper goes along, and he with what he sees. Gives how the page stood before, as if it had been there then."""
        paper = self.paper; by, pieces = lay.carried(before, now, paper.place, self.h), lay.gone(before, now, paper.rows, longer)
        if not by and not pieces: return before
        if pieces and dots: pieces = paper.fits(pieces, now.place, dots); by = by and min((p.by for p in pieces), key=lambda way: abs(way - by))
        old, rows, place = paper.edition, paper.rows + longer, paper.place + by
        if pieces: paper.goes(pieces, rows, place)
        else: paper.new(rows, place)
        pieces = pieces or [lay.Piece(0, rows, by, by, False)]; self.where_from = {e: w for e, w in self.where_from.items() if e > old - 8} | {old: (paper.edition, pieces)}
        way = lambda r: next((p.by for p in reversed(pieces) if p.first <= r), 0)
        self.moved, self.waits = [(a + way(a), b + way(a)) for a, b in self.moved], [(a + way(a), b + way(a), asked) for a, b, asked in self.waits]
        if by:
            how, much = self.goes or ("by", 0); self.goes = (how, much + by); self.along += 1
            if self.home is not None: self.home += by; self.window = None
        return before._replace(boxes={n: (x, y if hold or n in before.stood else y + way(y + before.place), *rest, hold, of) for n, (x, y, *rest, hold, of) in before.boxes.items()})
    def compare(self, before, now, high):
        """Something may lie elsewhere than at the last look."""
        paper = self.paper
        for n in (now.stood - set(before.stood)) & before.boxes.keys():
            y, h = before.boxes[n][1], before.boxes[n][3]
            if abs(y - now.boxes[n][1]) <= lay.ALIKE: paper.clear.difference_update(range(int(y + before.place), int(y + h + before.place) + 1))      # it stood there already, and we took it for a part of the page
        there = range(now.place, now.place + high); rows = [(a, b) for a, b in lay.stirred(before, now) if a < there.start or b > there.stop]
        if rows: self.moved += rows; self.later()
    def later(self): self.moved_at = min(self.moved_at, time.monotonic() + self.patience); self.moved = self.moved[-200:]
    def moves(self):
        """Rows that have moved by themselves out of his sight are painted again."""
        if self.asks: self.asks = False; self.look(None, picture=False)
        for a, b in self.moved: self.other(max(a, self.paper.place - 2 * self.h), min(b, self.paper.place + 4 * self.h))
        self.moved, self.moved_at, self.patience = [], NEVER, min(PATIENCE, max(STIR, 2 * self.patience))
    def again(self, w): self.waits.remove(w); self.other(w[0], w[1])
    def other(self, a, b):
        """The rows from a to b show something else now: they are painted again, and what a picture there is, is asked again."""
        self.paper.clear.difference_update(range(a, b))
        for n in self.photos:
            box = self.seen and self.seen.boxes.get(n)
            if box and box[1] + self.seen.place < b and box[1] + box[3] + self.seen.place > a: self.photos[n] = 0, self.photos[n][1]

    def dots(self, colours, parts, x0, y0, w, h, row, his):
        """This piece of the window as (dots, and where the window can have cut something, see fast.dots); row: the page's row at its top, None: it is of no page. A picture is a photo or it is none, wherever the window cuts it: the largest part that we have seen says so; and once a photo, always one."""
        pictures = pictures_in(parts.pictures, x0, y0, w, h); rows = [min(p[1] + p[3], h) - max(p[1], 0) for p in pictures]; known = [self.photos.get(p[4], (0, -1)) for p in pictures]
        dots, photos, wide = fast.dots(colours, w, h, letters_in(parts.letters + [(*s[:4], None, 2, s[4]) for s in parts.signs], x0, y0, w, h), [(*p[:4], -1 if k[1] != 1 and (n > k[0] or (his and n == k[0])) else k[1]) for p, n, k in zip(pictures, rows, known)], self.page_box(row) + boxes_in(parts.boxes, x0, y0, w, h), range(h) if row is None else self.paper.born(row, h), self.dark)
        for p, n, k, photo in zip(pictures, rows, known, photos):
            self.photos[p[4]] = max(n, k[0]), photo
            if photo != k[1] != -1 and row is not None: self.paper.clear.difference_update(range(row + p[1], row + p[1] + p[3]))      # what he has of it already was made with the other answer
        return dots, wide

    def page_box(self, row): return [] if row is None else [(0, -row, self.w, self.paper.rows)]
    def stands(self, rects, high, colours, parts):
        """What stands on the glass, each as a small picture of its own: so it looks the same wherever the page is. A photo or words of the page behind it do not count."""
        layers, stood = [], self.seen.stood; holds = {self.seen.boxes[n][5] for n in stood} - {None} | stood; parts = parts._replace(pictures=[p for p in parts.pictures if p[4] in stood])
        if all(self.seen.boxes[n][4] for n in stood): parts = parts._replace(letters=[l for l in parts.letters if l[6] is not None])
        for kind, x0, y0, x1, y1 in rects:
            w, h, row = x1 - x0, min(y1, self.h) - y0, self.w * 3
            if h <= 0: continue
            cut = colours[y0 * row:(y0 + h) * row] if w == self.w else b"".join(colours[y * row + x0 * 3:y * row + x1 * 3] for y in range(y0, y0 + h))
            each = (w + 7) // 8; free = lay.beside([s for s in parts.shapes if s[-1] in holds], [l[:4] for l in parts.letters if l[6] in holds], x0, y0, w, h)
            if free:                                                                         # it has round corners: what of the page shows there is none of it. It is put on a clean ground, so that a line comes where it ends
                M, ground = AROUND, contrast(cut, w, h); wide = w + 2 * M; full = ground * wide; rows = [full] * M
                for y in range(h):
                    r = bytearray(cut[y * w * 3:(y + 1) * w * 3])
                    for a, b in free.get(y, ()): r[a * 3:b * 3] = ground * (b - a)
                    rows.append(ground * M + r + ground * M)
                d, _ = self.dots(b"".join(rows + [full] * M), parts, x0 - M, y0 - M, wide, h + 2 * M, None, True); row = (wide + 7) // 8; spare = 0xff << -w % 8 & 0xff
                d = b"".join(d[i + M // 8:i + M // 8 + each - 1] + bytes([d[i + M // 8 + each - 1] & spare]) for i in range(M * row, (M + h) * row, row))
            else: d, _ = self.dots(cut, parts, x0, y0, w, h, None, True)
            layers.append(Layer(kind, x0, y0, w, h, [d[i:i + each] for i in range(0, len(d), each)]))
        self.layers = layers

    # ---- what he does ----
    def does(self):
        """The next thing that he did. From here on this page is one where he was: if what he does leads elsewhere at once, there is no answer any more, and back would leave the page out."""
        if self.tab.turned and not self.tab.leaving: self.reads_address()                    # (those that have only sent him here were others)
        name, values = self.deeds.popleft(); self.his = self.his or name != "shape"
        self.writes(name, values) if name in WRITING else getattr(self, name)(*values)
    def looks(self): return self.glass, self.h, self.scale, self.dark
    def becomes(self, glass, h, scale, dark, zoom=1):
        """Chrome's window in this shape, and a new paper for it. A larger page keeps its lines: the window has as many units as before from left to right, and fewer from top to bottom."""
        old, large = self.paper, round(scale * zoom * 4) / 4 if zoom > 1 else scale          # (quarters: the window then stands on many rows, see Tab.shape)
        self.glass, self.h, self.scale, self.dark, self.zoom, self.w = glass, h, scale, dark, large / scale, round(glass * large / scale)
        self.tab.engine.size = glass, h, scale; self.tab.shape(self.w, h, large)
        self.paper = Paper(h, (self.w + 7) // 8); self.paper.edition, self.paper.way = old.edition, old.way; self.anew(); self.films.nowhere()
    def shape(self, w, h, scale, dark):
        """He holds the Kindle in another way, wants larger letters, or the dark: the same page, laid out anew. What he sees first stays there."""
        t, before, place, view = self.tab, self.seen, self.paper.place, self.paper.view; self.becomes(w, h, scale, dark, self.zoom)
        if before:
            s = t.go(None); ways = lay.go_on(before, lay.Seen(s.place, t.parts((-NEVER, NEVER)).boxes, ()), place, view) if place else []
            place += ways[0] if ways else 0
        self.paper.new(max(s.rows if before else 0, place + h), place); self.goes = ("to", place)
    def larger(self, edition, x, row, much, aside):
        """Two fingers have made the page larger or smaller: `much` thousandths of before. What lay between them stays there. aside: so far the glass stands to the right on the paper."""
        t, paper, zoom = self.tab, self.paper, self.zoom * much / 1000; at = self.on_window(edition, x, row, 0); self.goes = ("by", 0)      # (an answer in any case: he sees a rough picture until then)
        if not at: return
        t.keep(*at); left, top = x - aside, at[1] + self.window - paper.place; self.becomes(self.glass, self.h, self.scale, self.dark, min(zoom, LARGEST) if zoom > NORMAL else 1)
        s = t.go(None); x, y = t.found() or (left, top); place = max(0, min(s.place + y - top, s.rows - self.h)); self.aside = max(0, min(x - left, self.w - self.glass))
        self.paper.new(max(s.rows, self.h), place); self.goes = ("to", place)
    def on_window(self, edition, x, row, where):
        """A place of his, as one of the window: (x, y); None: it is of a page that is no more. The window goes there first."""
        if where:
            if where > len(self.layers): return None
            l = self.layers[where - 1]; self.goes_home(self.paper.place); return l.x + x, l.y + row
        while edition != self.paper.edition:                                                 # rows have gone elsewhere since he saw it, perhaps more than once
            now, pieces = self.where_from.get(edition, (None, ())); row = next((row + p.by for p in pieces if p.first <= row < p.first + p.many), None)
            if row is None: return None
            edition = now
        s = self.goes_home(self.paper.place); y = row - s.place
        if not any(a <= y < b for a, b in self.gaps):                                        # something stands in front of it now: the window goes where it is free
            a, b = max(self.gaps, key=lambda g: g[1] - g[0]); s = self.goes_home(row - (a + b) // 2); y = row - s.place
        return (x, y) if 0 <= y < self.high else None
    def goes_home(self, place):
        s = self.tab.go(None if self.window == place else place, True); self.window = place; return s
    def touch(self, edition, x, row, where):
        """His finger is down: what lies under it turns dark."""
        at = self.on_window(edition, x, row, where)
        if not at: return
        box, a, b, field = self.tab.press(*at)
        if box: self.talk.pressed(where, (max(0, box[0] - at[0] + x), max(0, box[1] - at[1] + row), box[2] - box[0], box[3] - box[1]))
        return a, b, field
    def tap(self, *place):
        found = self.touch(*place); self.films.tapped(place[3], *place[1:3])
        if not found: return
        if at := self.on_window(*place): self.films.follows_picture(*at)
        self.tab.tap(*found[:2]); self.tapped = found[2]; self.answers()
    def answers(self): self.paper.touched(); self.touched, self.patience, self.begin, self.his = time.monotonic(), 0, 0, True; self.tab.moves.touched(self.touched); self.look_home()
    def grab(self, edition, x, row, dx, dy, on):
        """His finger moves something that is not the paper. More of the same that waits already goes along."""
        while on and self.deeds and self.deeds[0][0] == "grab": _, _, _, a, b, on = self.deeds.popleft()[1]; dx += a; dy += b
        in_list = any(ways & 1 and a <= x < a + w and b <= row < b + h for a, b, w, h, ways in self.others)
        if self.pulled or self.films.alone() and abs(dy) >= abs(dx) and not in_list: self.pulls(dy, on); return
        if not self.seen: return
        s = self.goes_home(self.paper.place); self.tab.drag(x, min(max(row - s.place, 0), self.high - 1), -dx, -dy); self.answers()

    def pulls(self, dy, on):
        """A page that is nothing but one film. He swipes for the next one, or the last: once for each time his finger comes down."""
        way, done = self.pulled or (0, False); way += dy
        if not done and abs(way) > PULL: done = True; self.brings(-1 if way < 0 else 1, 0)
        self.pulled = (way, done) if on else None
    def brings(self, way, tried):
        """The next film, or the last. Pages differ in what they understand: a key, a finger, or a wheel. What has worked once on this page comes first; when nothing has changed after a moment, the next one is tried."""
        f, t = self.films.now, self.tab
        if not f or not f.key or tried == len(PULLS): self.nudged = None; return
        sign, how = t.film_is(f.key, "sign"), PULLS[(self.pulls_by + tried) % len(PULLS)]; self.nudged = time.monotonic() + ANSWERS, way, tried, f.key, sign
        if how == "key": t.key("Down" if way < 0 else "Up")
        elif how == "finger": t.swipe(self.w // 2, self.high // 2, way * self.high * 2 // 5)
        else: t.drag(self.w // 2, self.high // 2, 0, -way * self.high)
        self.answers()
    def has_brought(self):
        _, way, tried, key, sign = self.nudged
        try: same = self.films.now and self.films.now.key == key and self.tab.film_is(key, "sign") == sign
        except No: same = False
        self.nudged = None
        if same: self.brings(way, tried + 1)
        else: self.pulls_by = (self.pulls_by + tried) % len(PULLS)

    # ---- words he marks, and the field he writes in ----
    def hold(self, *place, go_on=False):
        self.held = self.held or not go_on
        while go_on and self.deeds and self.deeds[0][0] == "hold_to": place = self.deeds.popleft()[1]      # only where his finger is now
        at = self.on_window(*place)
        if at: (self.tab.hold_to if go_on else self.tab.hold)(*at); self.reads_marks(self.tab.go(None, True))
    def hold_to(self, *place): self.hold(*place, go_on=True)
    def hold_off(self): self.tab.hold_off(); self.reads_marks(self.tab.go(None, True))
    def words(self): self.talk.words(*self.tab.words())
    def reads_marks(self, stand):
        """The words he has marked and the field with the cursor, where they are now."""
        had = self.field; f = self.tab.field() if stand.writes else None; m = self.tab.marked(); on_paper = lambda box: self.on_paper(stand.place, box)
        self.marks = (0, [on_paper(b) for b in m[0]], m[1]) if m else (1, [on_paper(b) for b in f.boxes], "") if f and f.boxes else None
        self.field = f and f._replace(box=on_paper(f.box), cursor=f.cursor and on_paper((*f.cursor[:2], f.cursor[0], f.cursor[1] + f.cursor[2])))
        self.tapped = bool(f) and (self.tapped or (not had and time.monotonic() < self.touched + 2 * HURRY))      # also when the page gives a field the cursor because of his tap
    def on_paper(self, top, box):
        """A box of the window as (number of a layer or 0, x, row, w, h), counted from the corner of that layer. top: the row at the top of the window."""
        x0, y0, x1, y1 = box; x, y = (x0 + x1) // 2, (y0 + y1) // 2
        for i, l in enumerate(self.layers):
            if l.x <= x < l.x + l.w and l.y <= y < l.y + l.h: return i + 1, max(0, x0 - l.x), max(0, y0 - l.y), x1 - x0, y1 - y0
        return 0, max(0, x0), max(0, y0 + top), x1 - x0, y1 - y0
    def writes(self, name, values):
        """What he has written goes into the page letter by letter, and is looked at once."""
        t, does = self.tab, {"type": lambda text: self.tab.type(text), "key": lambda name: self.tab.key(name), "replace": lambda n, text: self.tab.replace(min(max(n, 0), 200), text), "move": lambda dx, dy: self.tab.move(dx, dy)}
        while True:
            self.written, *rest = values; does[name](*rest)
            if not self.deeds or self.deeds[0][0] not in WRITING or t.gone_on(): break
            name, values = self.deeds.popleft()
        self.answers()
    def do(self, what):
        t = self.tab
        if what < 3: self.reads_address(); self.his = True                                 # (it may have gone on since the last look)
        if what == 1: t.goes_to(self.before[-1]) if self.before else t.close() if self.behind else self.talk.leave()
        elif what == 2: self.after and t.goes_to(self.after[0])
        elif what == 3: t.again()
        elif what == 4: t.stop()
        elif what == 5: self.saves()
        elif what == 6: t.leave()
        elif what == 8: self.talk.reads(t.reads())
        elif what == 7: self.goes_home(self.paper.place); self.things.append(("share", self.title, self.address, t.on_glass(), t.text(), t.photograph()))

    # ---- the page as a book ----
    def saves(self):
        """The text at once; then one picture after the other, always behind what he does and needs."""
        a = self.tab.article()
        if a: self.book = a, collections.deque(range(1, a["pictures"] + 1)), {}; self.talk.say("Saving this page ...")
        else: self.talk.say("There is nothing to read on this page that could be saved.")
    def next_picture(self):
        a, left, got = self.book; t = self.tab
        if not left: self.book = None; self.things.append(("book", a["title"], a["language"], self.address, a["body"], got)); return
        n = left[0]; box = t.picture(n); top, low = max(self.gaps, key=lambda g: g[1] - g[0])      # the part of the window that nothing covers
        share, pieces = got.get(n, (0, [])); done = sum(rows for rows, _ in pieces)
        if box and (box[1] + done < top or min(box[3], box[1] + done + low - top) > low):
            s = t.go(None); self.window = max(0, s.place + box[1] + done - top); t.go(self.window)      # a picture that is higher than the window comes in pieces
            box = t.picture(n)
        y0, y1 = (max(top, box[1] + done), min(low, box[3])) if box else (0, 0)
        if y1 - y0 > 8: x0, x1 = max(0, box[0]), min(self.w, box[2]); pieces.append((y1 - y0, t.photograph((x0, y0, x1, y1)))); got[n] = max(1, (x1 - x0) * 100 // self.w), pieces
        if y1 - y0 <= 8 or box[3] <= low or len(pieces) == PIECES: left.popleft()
    def asks_readable(self): self.readable = self.tab.readable()
    def go(self, address, begin=0): self.his = True; self.touched, self.begin = -NEVER, begin; self.tab.open(address)
    def opens(self, tab):
        """This page has opened another one: that lies over it now, until it closes itself or he goes back."""
        if self.zoom != 1: self.becomes(self.glass, self.h, self.scale, self.dark)
        self.behind.append((self.tab, self.paper.place)); self.tab.watch(False); self.tab = tab; tab.watch(True); self.arrives()
    def returns(self):
        """The page has gone. The one it was opened from is there again."""
        if not self.behind: raise Gone("the page has gone")
        self.tab, place = self.behind.pop(); self.tab.watch(True); self.arrives(); self.own = False; self.tab.painted = True; self.paper.place = place; self.goes = ("to", place)

def letters_in(letters, x0, y0, w, h):
    return [(int(x - x0), int(y - y0), int(a + 1), int(b + 1), *(c or (0, 0, 0)), signs) for x, y, a, b, c, signs, _ in letters if y + b > y0 and y < y0 + h and x + a > x0 and x < x0 + w]
def contrast(colours, w, h):
    """White or black: what most of the edge of this thing is not. (The middle of each side: a corner may be round.)"""
    around = [colours[(y * w + x) * 3:(y * w + x) * 3 + 3] for x, y in ((w // 2, 4), (w // 2, h - 5), (4, h // 2), (w - 5, h // 2)) if 0 <= y < h and 0 <= x < w]
    return b"\0\0\0" if sum(sum(c) > 383 for c in around) * 2 > len(around) else b"\xff\xff\xff"
def boxes_in(boxes, x0, y0, w, h):
    return [(int(x - x0), int(y - y0), int(a), int(b)) for x, y, a, b, *_ in boxes.values() if y + b > y0 and y < y0 + h and x + a > x0 and x < x0 + w]
def pictures_in(pictures, x0, y0, w, h):
    return [(int(x - x0), int(y - y0), int(a), int(b), n) for x, y, a, b, n, _ in pictures if y + b > y0 and y < y0 + h and x + a > x0 and x < x0 + w]
