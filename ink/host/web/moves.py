"""What changes by itself in his window, and when that is worth another look (DESIGN.md, "What moves by itself"). Knows neither Chrome nor the page, only which squares of the window look different. Moments are seconds.
One rule for all, so that what he reads stays calm whatever goes on beside it: what has come to rest is shown soon; what goes on and on is shown half as often each time, and the rarer, the more of his window it moves."""
import collections, math

SQUARE = 64                # dots
OWN = .4                   # so seldom do we look again because something changes by itself
REST, SOON, LONGEST = .3, 1.5, 5      # still for so long: it has come to rest; what changes again so soon goes on; and for so long nobody has to wait for what stands there in the end
LIVE = 10                  # for so long what rests between its changes (a counter) is shown each time; then it counts as what goes on
EACH, MOST = 5, 60         # until the next look at most: so much for each square that it moves, and never more than that
AMID, YOUNG = .2, 1        # what has changed so shortly before a look was perhaps in the middle of it; and a change that began so short a while ago is most likely one from here to there: only its end is worth showing
OFTEN, WATCHED = 4, 1.2    # so many changes in so long: it moves as a film does


class Thing:
    """What changes in squares that touch each other, now here, now there: a ball that flies through a picture is one thing."""
    def __init__(self, now): self.squares, self.unseen, self.since, self.last, self.wait, self.still, self.times = {}, set(), now, now, OWN, SOON, collections.deque(maxlen=OFTEN)      # squares: {where: changed last}; unseen: those that have changed since we looked; since: when it began; wait: until the next look, while it goes on; still: a part of it that stands for so long has come to rest (a line of words beside a picture that moves)
    def touches(self, squares): return any((x + i, y + j) in self.squares for x, y in squares for i in (-1, 0, 1) for j in (-1, 0, 1))
    def changes(self, squares, now): self.last = now; self.times.append(now); self.squares.update(dict.fromkeys(squares, now)); self.unseen |= squares
    def meets(self, other): self.squares.update(other.squares); self.unseen |= other.unseen; self.wait, self.still = max(self.wait, other.wait), max(self.still, other.still)
    def due(self, now, looked):
        if not self.unseen: return math.inf
        if now < self.since + YOUNG: return max(looked + OWN, min(self.last + REST, self.since + YOUNG))
        calm = REST if now - self.since < LIVE else max(REST, min(SOON, self.wait)); return max(looked + OWN, min(self.last + calm, looked + self.wait, min(self.squares[s] for s in self.unseen) + self.still))
    def look(self, now, before):
        going = now - self.last < REST or now - self.since > LIVE
        if self.unseen and self.since < before and going:
            if now >= min(self.squares[s] for s in self.unseen) + self.still: self.still = min(LONGEST, 2 * self.still)
            self.wait = max(OWN, min(MOST, EACH * len(self.squares), 2 * self.wait))
        self.unseen = {s for s in self.unseen if self.squares[s] > now - AMID}      # it may have been in the middle of a change then: the end of that has still to be seen


class Moves:
    def __init__(self): self.things, self.looked = [], -math.inf
    def changes(self, squares, now):
        """These (across, down) look different now."""
        left = set(squares)
        while left:
            todo = [left.pop()]; one = set(todo)
            while todo: x, y = todo.pop(); near = {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)} & left; left -= near; one |= near; todo += near
            same = sorted((t for t in self.things if now - t.last <= SOON and t.touches(one)), key=lambda t: t.since) or [Thing(now)]; self.things = [t for t in self.things if t not in same] + same[:1]
            for t in same[1:]: same[0].meets(t)
            same[0].changes(one, now)
    def look(self, now):
        """We have looked at the whole window; now: when that began."""
        for t in self.things: t.look(now, self.looked)
        self.things = [t for t in self.things if now - t.last <= SOON]; self.looked = now
    def changing(self, now):
        """Where something was in the middle of a change when a look began: rows of the window, as (from, to)."""
        return [(min(y for _, y in t.squares) * SQUARE, (max(y for _, y in t.squares) + 1) * SQUARE) for t in self.things if t.last > now - AMID and t.since > now - YOUNG]
    def touched(self, now):
        """He does something: what goes on begins anew."""
        for t in self.things: t.since, t.wait, t.still = now, OWN, SOON
    def due(self, now):
        """When to look again; inf: nothing has changed."""
        return min((t.due(now, self.looked) for t in self.things), default=math.inf)
    def films(self, now):
        """What moves as a film does: [(x0, y0, x1, y1) in dots, whole squares], the largest first."""
        found = [[f(s[i] for s, last in t.squares.items() if now - last < SOON) for f in (min, max) for i in (0, 1)] for t in self.things if len(t.times) == OFTEN and t.times[0] > now - WATCHED and now - t.since > 1]
        return sorted([(a * SQUARE, b * SQUARE, (c + 1) * SQUARE, (d + 1) * SQUARE) for a, b, c, d in found], key=lambda b: (b[0] - b[2]) * (b[3] - b[1]))
