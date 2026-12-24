"""What goes on in his window, made up and by chance: is everything shown soon that has come to rest, and is it calm otherwise? No Chrome."""
import math, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from moves import Moves, SQUARE

checks = bad = 0
def ok(good, words):
    global checks, bad; checks += 1
    if not good: bad += 1; print("FAILED:", words)


def life(things, seconds, touches=()):
    """things: [(squares, [moments])]. Gives the looks, as page.py makes them (one takes .15 s)."""
    moves, looks, events, now, i = Moves(), [], sorted([(t, 1, s) for squares, times in things for t in times for s in [squares]] + [(t, 0, None) for t in touches], key=lambda e: e[:2]), 0, 0
    while now < seconds:
        due = moves.due(now); t = events[i][0] if i < len(events) else math.inf
        if min(due, t) > seconds: break
        if t <= max(due, now): now = max(now, t); (moves.changes(events[i][2], now) if events[i][1] else moves.touched(now)); i += 1; continue
        now = max(now, due); moves.look(now); looks.append(now); now += .15
    return looks, moves
def every(gap, a, b): n = int((b - a) / gap); return [a + i * gap for i in range(n + 1)]
def near(a, b): return any((x + i, y + j) in set(b) for x, y in a for i in (-1, 0, 1) for j in (-1, 0, 1))
def square(x, y, w, h): return [(x + i, y + j) for i in range(w) for j in range(h)]


# one thing alone
looks, _ = life([(square(3, 3, 2, 1), [5])], 60); ok(len(looks) == 1 and looks[0] < 5.8, "one change: %s" % looks)
looks, _ = life([(square(0, 0, 16, 3), every(5, 1, 60))], 60); ok(len(looks) == 12, "an advertisement that changes every 5 s is shown each time: %d" % len(looks))
looks, _ = life([(square(4, 4, 2, 1), every(1, 1, 60))], 60); ok(all(any(t <= l < t + .6 for l in looks) for t in range(1, 10)) and len(looks) < 24, "a counter: live at first, then calm: %d looks" % len(looks))
looks, _ = life([(square(4, 4, 2, 1), every(1, 1, 60))], 60, [30]); ok(all(any(t <= l < t + .6 for l in looks) for t in range(31, 39)), "a counter is live again after he has touched the page")
looks, _ = life([(square(8, 8, 2, 2), every(.05, 1, 60))], 60); ok(4 <= len(looks) <= 12 and max(b - a for a, b in zip(looks, looks[1:])) <= 21, "a small thing that turns: %d looks" % len(looks))
looks, _ = life([(square(0, 0, 16, 9), every(.033, 1, 120))], 120); ok(4 <= len(looks) <= 12, "a large one that never rests: %d looks" % len(looks))
looks, _ = life([(square(0, 0, 16, 9), every(.033, 1, 30))], 60); ok(30 < looks[-1] < 32, "it is shown when it has come to rest: %.1f" % looks[-1])
# a look in the middle of a change: that is known, and the end of it is still looked at
m = Moves(); m.changes(square(3, 11, 4, 1), 5); m.look(5.1); ok(m.changing(5.1) == [(11 * SQUARE, 12 * SQUARE)] and 5.3 <= m.due(5.1) < 5.7, "in the middle of a change: %s, the next look at %.1f" % (m.changing(5.1), m.due(5.1)))
m.look(5.5); ok(not m.changing(5.5) and m.due(5.5) == math.inf, "and then it is over")
m = Moves(); m.changes(square(0, 0, 4, 4), 1); m.changes(square(0, 0, 4, 4), 2); m.changes(square(0, 0, 4, 4), 2.4); ok(not m.changing(2.5), "what goes on for long is shown as it is")
# what moves as a film does
_, m = life([(square(2, 3, 9, 5), every(.05, 0, 3)), (square(14, 20, 1, 1), every(.5, 0, 3))], 3); ok(m.films(3) == [(2 * SQUARE, 3 * SQUARE, 11 * SQUARE, 8 * SQUARE)], "one film: %s" % m.films(3))
_, m = life([(square(2, 3, 3, 3), every(.1, 0, 3)), (square(8, 9, 5, 4), every(.1, 0, 3))], 3); ok(m.films(3) == [(512, 576, 832, 832), (128, 192, 320, 384)], "two of them, the larger first: %s" % m.films(3))
_, m = life([(square(2, 3, 9, 5), every(.05, 0, 3))], 6); ok(not m.films(6), "it has stopped")
flies = [(square(int(4 + 4 * math.sin(t)), int(5 + 3 * math.cos(t * .7)), 2, 2), [t]) for t in every(.08, 0, 60)]
looks, m = life(flies, 60); ok(len(looks) <= 18, "a ball that flies through a picture is one thing: %d looks" % len(looks)); ok(len(m.films(60)) == 1 and m.films(60)[0][2] - m.films(60)[0][0] >= 4 * SQUARE, "its way of the last moments belongs to it: %s" % m.films(60))
looks, _ = life(flies + [([(9, 5)], [50.2])], 60); ok(any(50 < l < 56 for l in looks), "something beside it that stands is shown soon, however long that goes on: %s" % looks[-4:])
_, m = life([([(i, j) for i in range(16) for j in range(22)], [.1, .2]), (square(4, 4, 5, 5), every(.05, .1, 4))], 4); ok(m.films(4) == [(4 * SQUARE, 4 * SQUARE, 9 * SQUARE, 9 * SQUARE)], "what the page painted when it came does not belong to it: %s" % m.films(4))
_, m = life([([(i, i) for i in range(2, 8)], every(.05, 0, 3))], 3); ok(len(m.films(3)) == 1, "a line from corner to corner is one thing: %s" % m.films(3))

# by chance: several things at once, each with its own way
for n in range(int(os.environ.get("RUNS", 300))):
    r = random.Random(n); things, seconds = [], 90
    for i in range(r.randint(1, 5)):
        x, y = r.randrange(14), r.randrange(20); size = square(x, y, r.randint(1, 17 - x), r.randint(1, min(8, 23 - y))); a = r.uniform(0, 60); b = r.uniform(a, seconds)
        kind = r.randrange(4); times = every(r.uniform(.02, .2), a, b) if kind == 0 else every(r.uniform(.5, 3), a, b) if kind == 1 else sorted(r.uniform(a, b) for _ in range(r.randint(1, 6))) if kind == 2 else [t + r.uniform(0, .5) for t in every(r.uniform(3, 9), a, b) for _ in range(5)]
        things.append((size, sorted(times)))
    looks, _ = life(things, seconds + 5); shown = lambda t: next((l - t for l in looks if l >= t), math.inf); worst = 0
    for size, times in things:
        chain = list(size)
        for _ in things: chain = [q for s, _ in things if near(s, chain) for q in s]                                      # what touches it, and what touches that
        others = [t for s, ts in things if near(s, chain) for t in ts]
        for t in times:
            if not any(t - 12 < o < t + 2.2 for o in others if o != t): worst = max(worst, shown(t))                                   # what is seen from here on for a while
        ok(shown(max(others)) < 5.7, "%d: what stands there in the end is seen: %.1f s" % (n, shown(max(others))))
    ok(worst < 2, "%d: something that has come to rest is shown after %.1f s" % (n, worst))
    busiest = max((sum(a <= l < a + 20 for l in looks) for a in looks), default=0); ok(busiest <= 38, "%d: %d looks in 20 s" % (n, busiest))
print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))
