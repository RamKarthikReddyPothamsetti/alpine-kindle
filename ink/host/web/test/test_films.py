"""Films in a page, and what else moves by itself, with a pretend Kindle and a pretend Ink: situations 13 and 51 to 55 of SITUATIONS.md in a real Chrome without a window or a sound.
  test_films.py [NAME ...]    everything, or only these (names of pages in players.py, or: hands, page, large, line, chance, forgets, without)
  test_films.py short         a few of them, for test.sh
Each picture of our films carries its number, so the glass itself says whether the right one is there at the right time, and in the right place."""
import json, os, random, shutil, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
import fast, players
from bench import Run, ends, note, ok
from kindle import CABLE, H, POOR, W, WIFI
from website import Site

ONLY = [a for a in sys.argv[1:] if a != "short"]; SHORT = "short" in sys.argv[1:]
MOVES, FILMS = [n for n, _, _ in players.restless()], [n for n, _, _ in players.moving()]
SAME = 5                                     # of 255: so far apart at most are the greys of the glass and of Chrome's window when the film stands (measured: under 2; for noise, which no two ways of making a picture smaller show alike, 5.1; two moments of a film: 9 and more)


HIDDEN = "film-cover", "film-corner"          # their numbers cannot be read: cut off, or too small


class Watch(Run):
    def __init__(self, site, label="", **k): super().__init__(site, label, films=True, **k); self.g = self.k.film
    def film(self): return self.pair.web.films
    def goes(self, name, settle=.8):
        """Opens it, and waits until a film runs on the glass."""
        k, g = self.k, self.g; self.name = name + self.label; k.go(self.site.at + name + ".html"); there = self.pair.until(lambda: k.title == name and k.address.endswith("/" + name + ".html"), 15); n = len(g.shown); ok(there is not None, self.name + " opens"); self.said = len(g.captions)
        runs = self.pair.until(lambda: g.film and g.runs and len(g.shown) > n + 4, 8); ok(runs is not None, "%s: a film is on the glass and runs: %s" % (self.name, g.film)); time.sleep(settle); return runs is not None
    def right(self, off=3, step=0):
        """The picture on the glass is the one that belongs there now."""
        for _ in range(3):                   # (its four parts are of four moments: now and then no number can be read)
            with self.k.lock: n, at = self.g.number(), self.g.at(time.time())
            if n is not None and abs(n - at * self.rate / 1000) <= off: break
            time.sleep(.13)
        self.read[n is None] += 1; ok(n is None or abs(n - at * self.rate / 1000) <= off, "%s: number %s is on the glass, %.1f belongs there (step %d)" % (self.name, n, at * self.rate / 1000, step))
    rate, read = 30, [0, 0]                  # read: so many numbers could be read, and could not: where the upper edge of a picture counts as dark, both sides of a pair are black
    def runs(self, seconds=2.5, least=19.5):
        """So many pictures a second are shown, and in time."""
        g = self.g; n, left = len(g.shown), g.fps_left; time.sleep(seconds); new = [s for s in g.shown[n:] if not s[2]]; late = max((s[3] for s in new), default=0); many = len(new) / seconds
        note("fewer pictures a second than 21, by" + self.kind, 21 - many, self.name); note("a picture is late, ms" + self.kind, late, self.name)
        busy = os.getloadavg()[0] > os.cpu_count() * .7      # (then a picture can wait for its turn; it still has to come)
        ok(many >= least * (.8 if busy else 1), "%s: %.1f pictures a second" % (self.name, many)); ok(late < (200 if busy else 60) and g.fps_left - left <= seconds, "%s: late by %.0f ms, %d left out" % (self.name, late, g.fps_left - left)); return many
    kind = ""
    def under(self):
        """What of the page lies under a film that stands: the same dots, and a thin line below."""
        k, g = self.k, self.g; f, (x, y, bw, bh, _, _) = g.film, g.box; w, h, rows = g.rows(); left, top = f["x"] + x + (bw - w) // 2, f["row"] + y + (bh - h) // 2; wide = k.row * 8
        row = lambda r: int.from_bytes(k.store[r % 16384][1], "big") if k.has(r, r + 1) else None
        def one(r, a, n): d = row(r); return None if d is None else d >> wide - a - n & (1 << n) - 1
        off = [i for i, d in enumerate(rows) if one(top + i, left, w) != int.from_bytes(d, "big") >> -w % 8]; ok(not off, "%s: under it lie its own dots: %d of %d rows differ, such as %s" % (self.name, len(off), h, off[:4]))
        end = f["row"] + f["h"]; ok(all(one(r, f["x"], f["w"]) == (1 << f["w"]) - 1 for r in (end, end + 1)), self.name + ": a thin line under it")
    def does(self, what, value=0): self.g.film and self.g.does(what, value)
    def whole(self, do, limit=3):
        """He does something, and a whole new picture comes: how long that takes, in ms."""
        n = len(self.g.streams); do(); t = self.pair.until(lambda: len(self.g.streams) > n and not self.g.prime and self.g.stream is not None, limit); ok(t is not None, self.name + ": a whole new picture comes"); return (t or limit) * 1000
    def same(self):
        """The film stands: is that what Chrome's window shows in this place?"""
        g, pair = self.g, self.pair; time.sleep(.3); pair.halts(); page = pair.web.page; tab = page.tab; page.elsewhere() and page.look_home()      # (it may be looking ahead just now)
        try:
            if g.full: ok(False, "only for a film in the page"); return
            f, (x, y, w, h, _, _) = g.film, g.box; stand = tab.go(None); high, colours, _ = tab.look((-10000, 10000)); left, top = (f["x"], f["row"] - stand.place) if not f["where"] else (f["x"] + page.layers[f["where"] - 1].x, f["row"] + page.layers[f["where"] - 1].y)
            fw, fh, rows = g.rows(); x, y = left + x + (w - fw) // 2, top + y + (h - fh) // 2; high_enough = y >= 0 and y + fh <= high; ok(high_enough, self.name + ": the window holds all of the film")
            if not high_enough: return
            mine, his = fast.grey(colours, page.w, high, (x, y, x + fw, y + fh), fw, fh), pair.web.films.ring[-1][1]; off = apart(fw, fh, mine, his); note("grey of the film is unlike that of Chrome's window, of 255", off, self.name)
            if off >= SAME and os.environ.get("SHOTS"):
                with open("%s/%s-%d.pgm" % (os.environ["SHOTS"], self.name, time.time() % 1000), "wb") as out: out.write(b"P5 %d %d 255\n" % (fw, 2 * fh) + his + mine)
            ok(off < SAME + (self.name == "film-noise"), "%s: what stands on the glass is unlike Chrome's own picture by %.1f" % (self.name, off))
        finally: pair.runs()
    def stands_alike(self, at=9000):
        self.does(2); time.sleep(.3); films = self.film(); before = bytes(films.ring[-1][1]) if films.ring else b""; self.does(3, at); time.sleep(.5); self.same(); now = bytes(films.ring[-1][1]) if films.ring else b""; self.does(1); time.sleep(.6)
        if len(before) == len(now) > 0: note("two moments of a film are unlike by more than, of 255", -apart(films.shape[0], films.shape[1], before, now), self.name)
    def done(self): ok(not self.g.strange and not self.k.strange and not self.pair.notes, "%s: %d and %d strange messages, %s" % (self.name, self.g.strange, self.k.strange, self.pair.notes)); self.pair.notes.clear(); self.g.strange = self.k.strange = 0


def apart(w, h, a, b):
    """Two pictures in grey: so far apart is the light of a square of 8 dots, on average, after one of them was made as light and as strong as the other (Chrome does not give all films the same tones on both ways)."""
    n = 8; one = lambda g, x, y: sum(sum(g[(y + i) * w + x:(y + i) * w + x + n]) for i in range(0, n, 3)) / n / 3; at = [(x, y) for y in range(0, h - n + 1, 3 * n) for x in range(0, w - n + 1, 3 * n)]; p, q = [one(a, *c) for c in at], [one(b, *c) for c in at]
    u, v = sum(p) / len(p), sum(q) / len(q); k = sum((c - u) * (d - v) for c, d in zip(p, q)) / max(1, sum((c - u) ** 2 for c in p)); return sum(abs((c - u) * k + v - d) for c, d in zip(p, q)) / len(p)


# ---- every kind of player ----
LEAST = {"film-at5": 15, "film-slow": 0, "film-shorts": 14}      # (short films: the page stops its film once, when we look ahead for the first time)
def players_all(r, names):
    for name in names:
        r.rate = {"film-ad": 25, "film-said": 25, "film-at5": 5, "film-at24": 24, "film-at50": 50, "film-at60": 60}.get(name, 30); r.kind = " (out of the window)" if name == "film-elsewhere" else ""
        k, g = r.k, r.g; k.place = 0
        if name in ("film-waits", "film-slow", "film-goes", "film-stops", "film-full", "film-grows", "film-beeps"): globals()["page_" + name[5:]](r); r.done(); continue
        t = time.time()
        if not r.goes(name): continue
        note("a film's first picture after its page, ms", (next(s[0] for s in g.shown if s[0] > t) - next((e[0] for e in k.log if e[0] > t and e[1] == "rows"), t)) * 1000, r.name)
        f = g.film; ok(f["steers"] and f["wants"] and not f["full"] and f["round"] == (name in ("film-noise", "film-upright", "film-shorts", "film-round", "film-away", "film-at5", "film-at24", "film-at50", "film-at60")), "%s: what it is: %s" % (r.name, f))
        ok(f["live"] == (name == "film-live") and f["sound"] == (name != "film-silent") and not f["silent"] and f["texts"] == (name == "film-words"), "%s: what it has: %s" % (r.name, f))
        if name in HIDDEN: r.runs()
        else: r.right(4 if r.rate > 30 else 3); r.runs(least=LEAST.get(name, 19.5)); r.right(4 if r.rate > 30 else 3)
        ok(r.film().now.state["own"] == (name in ("film-elsewhere", "film-silent")) or name == "film-silent", "%s: its sound waits for the pictures" % r.name)
        globals().get("page_" + name[5:].replace("-", "_"), lambda r: None)(r)
        if name not in ("film-live", "film-ad", "film-said", "film-buttons", "film-shorts", "film-insists"): r.stands_alike(3000 if f["round"] else 9000)
        r.done()
def page_skip(r):
    k, g = r.k, r.g; ok(r.pair.until(lambda: g.film["over"], 6) is not None, r.name + ": what is to press lies on the film"); x, y, w, h = g.film["over"][0]
    b = r.js("(b => [b.left, b.top, b.right, b.bottom])(skip.getBoundingClientRect())"); s = r.pair.web.page.tab.scale; ok(abs(g.film["x"] + x - b[0] * s) < 3 and abs(g.film["row"] + y + h - b[3] * s) < 3, "%s: it is where the page has it: %s %s" % (r.name, g.film["over"], b))
    k.tap(g.film["x"] + x + w // 2, g.film["row"] + y + h // 2); ok(r.pair.until(lambda: k.title == "skipped" and not g.film["over"], 3) is not None, r.name + ": a tap there goes to the page, and it is gone")
def page_words(r):
    g = r.g; n = len(g.captions); ok(r.pair.until(lambda: any(c[3] for c in g.captions[n:]), 4) is not None, r.name + ": words come"); wrong = [c for c in g.captions if c[3] and c[3] != "Line %d of what is said." % (c[1] // 2000 + 1)]; ok(not wrong, "%s: the words that belong there: %s" % (r.name, wrong))
    ok(all(c[1] - c[4] >= -30 for c in g.captions if c[1]), "%s: they are there in time: %s" % (r.name, [round(c[1] - c[4]) for c in g.captions if c[3]]))
    r.does(6, 0); time.sleep(.4); ok(not g.film["says"] and not g.captions[-1][3], r.name + ": he does not want them: none"); r.does(6, 1); ok(r.pair.until(lambda: g.captions[-1][3], 3) is not None, r.name + ": and again"); ok(not r.js("[...v.textTracks].some(t => t.mode === 'showing')"), r.name + ": the page does not draw them as well")
def page_ad(r):
    g = r.g; n = g.film["number"]; ok(g.film["length"] == 6000, r.name + ": the advertisement"); ok(r.pair.until(lambda: g.film and g.film["length"] == 20000 and g.runs, 8) is not None, "%s: the film comes after it: %s" % (r.name, g.film)); r.rate = 30; time.sleep(1); r.right()
def page_said(r):
    """The advertisement gets none, the film gets those that belong to its address."""
    g = r.g; ok(not any(c[3] for c in g.captions[r.said:]) and not g.film["texts"], "%s: no words during the advertisement: %s" % (r.name, g.captions[-2:])); ok(r.pair.until(lambda: g.film and g.film["length"] == 40000 and g.runs, 8) is not None, "%s: the film comes after it: %s" % (r.name, g.film)); n = len(g.captions); r.rate = 24
    ok(r.pair.until(lambda: any(c[3] for c in g.captions[n:]), 12) is not None, r.name + ": words come"); time.sleep(4); got = [c for c in g.captions[n:] if c[3]]; ok(len(got) >= 2 and all(c[3] == "Line %d of what is said." % (c[1] // 2000 + 1) for c in got), "%s: those that belong there: %s" % (r.name, got)); ok(all(c[1] - c[4] >= 100 for c in got[1:]), "%s: before their time: %s" % (r.name, [round(c[1] - c[4]) for c in got])); ok(g.film["texts"], r.name + ": it has words now")
    said = r.film().said_in; address, (length, lines) = next((a, f) for a, f in said.known.items() if f[1]); ok(said.lines(address, length + 1500) == lines and not said.lines(address, length + 5000) and not said.lines(address, length - 5000), r.name + ": words only for a film of the same length, so none for a long advertisement")
def page_plain(r): ok(r.g.runs and r.k.has(1448, 4000), r.name + ": while it runs, what comes below it is there already")
def page_away(r):
    """He scrolls it away, or the page moves under his finger: it stands, in Chrome too, and the page keeps its last picture. When he sees it again it goes on, and is not heard before its picture is there."""
    g, k = r.g, r.k; stands = lambda: r.js("v.paused"); at = lambda: r.js("v.currentTime"); row, engine = g.film["row"], r.pair.web.engine; r.pair.calm(3)
    for his in (False, True):                # he has stopped it himself before, or not
        if his: r.does(2); time.sleep(.4)
        w, h, _ = g.rows(); x, y = g.film["x"] + (g.box[2] - w) // 2, row + (g.box[3] - h) // 2; seen = next((n for n in (g.number() for _ in range(9) if time.sleep(.03) is None) if n is not None), None); his_place = g.at(time.time()) / 1000; k.jump(2600)
        ok(r.pair.until(stands, 2.5) is not None, r.name + ": he sees nothing of it, and it stands"); there = at(); time.sleep(1); ok(stands() and abs(at() - there) < .05, r.name + ": and stays there"); pad = -w % 8; k.jump(1000); r.pair.calm(2)      # nearer again, but not yet there
        rows = [(((int.from_bytes(k.store[i % 16384][1], "big") >> k.row * 8 - x - w) & (1 << w) - 1) << pad).to_bytes((w + 7) // 8, "big") for i in range(y, y + h) if k.has(i, i + 1)]; kept = players.number(rows, w, h / 12) if len(rows) == h else None
        ok(seen is None or kept is None or 0 <= (kept - seen) % 600 <= (2 if his else 12), "%s: the page keeps what he saw last: picture %s, he saw %s" % (r.name, kept, seen)); n, m, t = len(g.shown), len(g.clocks), time.time(); k.jump(0)
        if his: time.sleep(1.2); ok(stands() and not g.runs, r.name + ": he had stopped it himself, so it still stands"); r.does(1)
        ok(r.pair.until(lambda: g.runs and len(g.shown) > n + 6, 5) is not None, r.name + ": he sees it again, and it goes on"); picture, sound = next((s[0] for s in g.shown[n:] if s[2]), t + 9), next((c for c in g.clocks[m:] if c[1]), (t + 9, 0, 0, 0)); note("back in sight: its first whole picture, ms", (picture - t) * 1000, r.name)
        ok(abs(sound[3] / 1000 - his_place) < .5, "%s: from where it stood, %.2f: %.2f" % (r.name, his_place, sound[3] / 1000)); ok(his or picture <= sound[0] + .02, "%s: its picture is there before it runs: by %.0f ms" % (r.name, (sound[0] - picture) * 1000)); time.sleep(.6); r.right(5)
    ok(r.pair.web.engine is engine, r.name + ": Chrome has not begun anew")
def page_insists(r):
    """He stops it, and the page does not want that. A button of the page is his, too."""
    g = r.g; r.does(2); time.sleep(.5); n, runs = len(g.shown), []
    for _ in range(40): time.sleep(.05); runs.append(g.runs or g.wants)
    far = r.js("v.currentTime"); time.sleep(1.5); far = r.js("v.currentTime") - far; ok(abs(far) < .1, "%s: nor does it run on in Chrome meanwhile, or is heard: %.2f s in 1.5" % (r.name, far))
    ok(not any(runs) and len(g.shown) - n <= 4 and r.js("pauses") > 4, "%s: he has stopped it, and it stands, though the page set it going %s times" % (r.name, r.js("pauses")))
    b = r.js("(b => [(b.left + b.right) / 2, (b.top + b.bottom) / 2])(b.getBoundingClientRect())"); s = r.pair.web.page.tab.scale; r.k.tap(round(b[0] * s), round(b[1] * s) + r.k.place); ok(r.pair.until(lambda: g.runs and g.wants, 3) is not None, r.name + ": a button of the page sets it going"); time.sleep(.5); r.right(5)
def page_shorts(r):
    """One below the other: a swipe ends on the next one, and that one begins."""
    g, k = r.g, r.k; r.pair.calm(3); first, step = k.screens; ok(step > 1400, "%s: from screen to screen: %s" % (r.name, k.screens))
    for i, (name, rate) in enumerate((("round", 30), ("at24", 24), ("wide", 30), ("at24", 24))):
        at = (1, 2, 3, 2)[i]; n, t = g.film["number"], time.time(); k.swipe(1 if i < 3 else -1, finger=300, speed=2500); k.jump(round(first + at * step)); new = r.pair.until(lambda: g.film and g.film["number"] != n and g.runs and not g.prime, 4)
        ok(new is not None, "%s: the film of screen %d runs: %s" % (r.name, at + 1, g.film)); note("a swipe to the next short film: its first whole picture, ms", (time.time() - t) * 1000, r.name); n = len(g.streams); time.sleep(.8); r.rate = rate; r.right(5); ok(len(g.streams) == n, "%s: it runs on, for our window does not look elsewhere: it began %d times more" % (r.name, len(g.streams) - n))
HEARS = """(async () => { const v = ink.films.it(%d), out = gains.at(-1), a = new AnalyserNode(out.context, { fftSize: 256 }), d = new Float32Array(256), on = [], end = performance.now() + 4500; out.connect(a); let quiet = true;
  while (performance.now() < end) { a.getFloatTimeDomainData(d); const loud = d.some(x => Math.abs(x) > .2); if (loud && quiet) on.push(v.currentTime * 1000 %% 1000); quiet = !loud; await new Promise(done => setTimeout(done, 4)); }
  globalThis.beeps = { on, wait: (out.context.outputLatency || out.context.baseLatency) * 1000 }; })()"""
KEEPS = "{ const make = AudioContext.prototype.createGain; AudioContext.prototype.createGain = function () { const g = make.call(this); (globalThis.gains ??= []).push(g); return g; }; }"
def page_beeps(r):
    """Its sound comes as late as its pictures: measured where it leaves the page, for nobody hears anything here."""
    pair = r.pair; pair.halts(); tab = pair.web.page.tab; tab.call("Page.addScriptToEvaluateOnNewDocument", {"source": KEEPS, "worldName": "ink"}); pair.runs(); r.k.go("about:blank"); time.sleep(.5)
    if not r.goes("film-beeps", 1.5): return
    session, world, n = r.film().now.key; pair.halts(); pair.web.engine.chrome.send("Runtime.evaluate", {"expression": HEARS % n, "contextId": world}, session); pair.runs(); lag = r.film().now.lag; lags = [lag.at(time.time())]
    for _ in range(13): time.sleep(.4); lags.append(lag.at(time.time()))
    pair.halts(); found = pair.web.engine.chrome.call("Runtime.evaluate", {"expression": "globalThis.beeps", "contextId": world, "returnByValue": True}, session)["result"].get("value"); pair.runs(); late = [(lambda d: d - max(lags) if d > max(lags) else min(0, d - min(lags)))(b + found["wait"]) for b in found["on"]] if found else []
    note("the sound is later than the picture, ms", max(late, key=abs, default=999), r.name); ok(len(late) >= 3 and all(abs(l) < 45 for l in late), "%s: the sound comes with the picture: off by %s ms at a lag of %d to %d" % (r.name, [round(l) for l in late], min(lags), max(lags)))
def page_two(r):
    g, k = r.g, r.k; n = g.film["number"]; top = r.js("u.getBoundingClientRect().top + scrollY") * r.pair.web.page.tab.scale; k.jump(int(top) - 200); r.pair.calm(2); k.tap(500, int(top) + 250)
    ok(r.pair.until(lambda: g.film["number"] != n and g.runs, 4) is not None, r.name + ": the one that he begins takes its place"); ok(abs(g.film["row"] - top) < 3, "%s: it is there: %s, %.0f" % (r.name, g.film, top)); time.sleep(.6); r.rate = 24; r.right(); r.rate = 30
    ok(r.js("[v.muted || v.paused, u.muted]") == [True, False], r.name + ": only that one is heard")
    r.does(2); time.sleep(.3); k.jump(0); time.sleep(.5)
def page_bar(r):
    g, k = r.g, r.k; top = g.film["row"]; k.jump(top + 100); time.sleep(.8); _, y, _, h, _, gy = g.box; ok(gy == k.bars()[0] and y == 100 + gy, "%s: the bar covers its upper part: %s" % (r.name, g.box)); r.runs(1.5); k.jump(0); time.sleep(.6)
def page_waits(r):
    k, g = r.k, r.g; r.name = "film-waits"; k.go(r.site.at + "film-waits.html"); r.pair.until(lambda: k.title == "film-waits", 9); r.pair.calm(); ok(not g.film, r.name + ": no film before his tap"); t = time.time(); n = len(g.shown); k.tap(500, 500)
    ok(r.pair.until(lambda: len(g.shown) > n, 4) is not None, r.name + ": it begins"); note("from his tap on a film in the page to its first picture, ms", (g.shown[n][0] - t) * 1000 if len(g.shown) > n else 9e9, r.name); time.sleep(1); r.right(); r.runs()
def page_slow(r):
    """The line to the site is slower than the film: it stops and goes on again and again. That is no reason to go back to the page."""
    k, g = r.k, r.g; r.name = "film-slow"; k.go(r.site.at + "film-slow.html"); ok(r.pair.until(lambda: g.film and g.shown and k.title == "film-slow", 12) is not None, r.name + ": it comes"); number = g.film and g.film["number"]; n = len(g.clocks); time.sleep(8)
    ok(g.film and g.film["number"] == number, r.name + ": the same film all the time"); ok(len({c[1] for c in g.clocks[n:]}) == 2 or all(c[1] for c in g.clocks[n:]), "%s: it stands and runs: %s" % (r.name, [c[1] for c in g.clocks[n:]])); ok(k.says.count("Getting more of the film ...") == 1, "%s: he is told, once: %s" % (r.name, k.says))
def page_goes(r):
    if r.goes("film-goes", 0): ok(r.pair.until(lambda: not r.g.film, 6) is not None, r.name + ": it is gone from the page and from the glass"); r.pair.calm(5)
def page_stops(r):
    if r.goes("film-stops", 0): ok(r.pair.until(lambda: not r.g.film, 6) is not None, "%s: the page has stopped it, he sees the page: %s" % (r.name, r.g.film)); r.pair.calm(5)
def page_grows(r):
    if not r.goes("film-grows", 0): return
    was = r.g.film["row"]; ok(r.pair.until(lambda: r.g.film["row"] > was + 100, 6) is not None, "%s: it goes down with the page: %s, was at %d" % (r.name, r.g.film, was)); time.sleep(.6); top = r.js("v.getBoundingClientRect().top + scrollY") * r.pair.web.page.tab.scale; ok(abs(r.g.film["row"] - top) < 3, "%s: %d, there is %.0f" % (r.name, r.g.film["row"], top)); r.right(); r.runs(1.5)
def page_full(r):
    """The page's own button."""
    if not r.goes("film-full"): return
    k, g = r.k, r.g; b = r.js("(b => [(b.left + b.right) / 2, (b.top + b.bottom) / 2])(f.getBoundingClientRect())"); s = r.pair.web.page.tab.scale; k.tap(round(b[0] * s), round(b[1] * s)); full(r, lambda: ok(True, ""), "the page's button"); r.does(7); ok(r.pair.until(lambda: not g.film["full"] and not g.full and g.runs and not g.prime, 4) is not None, r.name + ": he leaves it"); time.sleep(.7)
    ok(not r.js("!!document.fullscreenElement"), r.name + ": the page knows it"); r.right(); r.runs(1.5); r.stands_alike()
def full(r, do, how):
    """The film as large as the glass."""
    g = r.g; do(); ok(r.pair.until(lambda: g.full and g.runs and not g.prime, 4) is not None, "%s, %s: it fills the glass: %s" % (r.name, how, g.box)); time.sleep(.8)
    ok(g.box and g.size[0] == W if not g.turned else True, "%s, %s: as wide as the glass: %s" % (r.name, how, getattr(g, "size", None))); r.right(); r.runs(1.5)


# ---- his hands ----
def stops(r):
    """He taps the film again and again, and every word of how it is comes 0.3 s late: only his taps decide whether it runs."""
    g = r.g; c = random.Random(5); g.slow, g.undone, wrong, at = .3, 0, [], []
    for i in range(24):
        want = not g.wants; g.tap(); t = time.time(); wait = c.choice([.06, .2, .35, .7, 1.1]); seen = r.pair.until(lambda: g.wants != want or (not want and g.runs), wait)
        if seen is not None: wrong.append((i, "runs" if want else "stands", round(wait, 2), round(seen, 2)))
    ok(not wrong and not g.undone, "%s: 12 times stopped and set going, all words 0.3 s late: what he wants stays: %s, %d times a word undid it" % (r.name, wrong, g.undone))
    if not g.wants: g.tap()
    ok(r.pair.until(lambda: g.runs, 2) is not None and g.wants, r.name + ": and it runs after that"); g.slow = 0; time.sleep(1); r.right(5, step=9); g.tap(); time.sleep(.8); ok(not g.runs and not r.film().now.state["wants"], r.name + ": a tap stops it"); g.tap(); time.sleep(.8)
def hands(r, page):
    g, k = r.g, r.k; r.kind = " (out of the window)" if page == "film-elsewhere" else ""; r.rate = 30
    if not r.goes(page): return
    note("whole picture after he stops it, ms" + r.kind, r.whole(lambda: r.does(2)), r.name); time.sleep(.6); at = g.at(time.time()); time.sleep(.4); ok(g.at(time.time()) == at and not g.film["wants"], r.name + ": it stands"); r.right(2, step=1); r.under()
    n = len(g.shown); r.does(1); t = r.pair.until(lambda: any(not s[2] for s in g.shown[n:]), 3); note("on again: the first new picture, ms" + r.kind, (t or 3) * 1000, r.name); time.sleep(.5); ok(abs(g.at(time.time()) - at - 500) < 350, "%s: it goes on where it stood: %.0f, was %.0f" % (r.name, g.at(time.time()), at)); r.right(step=2)
    for to in (15000, 3000): note("whole picture after a jump, ms" + r.kind, r.whole(lambda: r.does(3, to)), r.name); t = r.pair.until(lambda: g.runs and g.at(time.time()) > to + 20, 3); note("it runs after a jump, ms" + r.kind, (t or 3) * 1000, r.name); time.sleep(.7); r.right(step=3); ok(0 < g.at(time.time()) - to < 1600, "%s: it is there: %.0f" % (r.name, g.at(time.time())))
    r.does(4, 200); time.sleep(1.2); a, t = g.at(time.time()), time.time(); time.sleep(1); fast_ = (g.at(time.time()) - a) / (time.time() - t) / 10; ok(abs(fast_ - 200) < 12, "%s: twice as fast: %.0f %%" % (r.name, fast_)); r.right(5, step=4)
    for late in (.015, .15):
        n = g.unheard; r.does(4, 100); f = r.film().now; r.pair.until(lambda: f.clock.pieces[-1][2] == 1, 1); r.pair.halts(); time.sleep(max(0, f.clock.pieces[-1][0] + f.lag.b / 1e3 + late - time.time())); r.pair.runs(); time.sleep(.6)
        r.right(step=5); ok(g.unheard == n, "%s: Ink takes the speed at once, also when the computer was held up for %d ms just then" % (r.name, late * 1e3)); r.does(4, 200); time.sleep(.6)
    r.does(4, 100); time.sleep(.6)
    stops(r)
    r.does(5, 1); ok(r.pair.until(lambda: g.film["silent"], 2) is not None, r.name + ": silent"); r.does(5, 0); ok(r.pair.until(lambda: not g.film["silent"], 2) is not None, r.name + ": it is heard again")
    r.does(2); time.sleep(.4); r.whole(lambda: r.does(3, 8000)); time.sleep(.4); r.right(2, step=6); r.does(1); ok(r.pair.until(lambda: g.at(time.time()) > 8030, 3) is not None, r.name + ": a jump while it stands, then on")
    top = g.film["row"]; k.jump(top + 200); time.sleep(.7); ok(g.box and g.box[1] == 200 and g.size[1] >= g.film["h"] - 202, "%s: a part of it: %s %s" % (r.name, g.box, g.size)); r.runs(1.2)
    k.jump(top + 1200); time.sleep(.7); ok(g.box is None, r.name + ": out of sight"); n = len(g.shown); k.jump(0); t = r.pair.until(lambda: g.box and len(g.shown) > n + 3, 3); note("back in sight: whole picture, ms" + r.kind, (t or 3) * 1000, r.name); time.sleep(.6); r.right(step=7)
    g.covers(1); time.sleep(.5); a = g.at(time.time()); time.sleep(.3); ok(not g.runs and g.at(time.time()) == a, r.name + ": it waits while something lies over it"); g.covers(0); ok(r.pair.until(lambda: g.runs, 2) is not None, r.name + ": and goes on"); time.sleep(.5); r.right(step=8)
    k.cut(); time.sleep(.8); ok(r.film().now.state["runs"] is False, r.name + ": the line is away: Chrome waits, too"); k.heals(); ok(r.pair.until(lambda: g.runs and not g.prime, 4) is not None, r.name + ": the line is back, the film goes on"); time.sleep(.8); r.right(step=9)
    k.hides(); time.sleep(.6); ok(not r.film().now.state["runs"], r.name + ": he is in another app: nothing runs"); k.opens(); time.sleep(.8); ok(not g.runs, r.name + ": it stands as he left it"); r.does(1); ok(r.pair.until(lambda: g.runs, 2) is not None, r.name + ": on"); time.sleep(.6); r.right(step=10)
    g.lose.add(g.expected + 2); time.sleep(1.2); ok(g.runs and not g.prime and g.stream is not None, r.name + ": one was lost on the way: it begins anew"); r.right(step=11); r.done()


# ---- larger, in the dark, and as large as the glass ----
def large(r):
    g, k = r.g, r.k; r.rate = 30
    if not r.goes("film-plain"): return
    full(r, lambda: g.grows(1), "upright"); full(r, lambda: g.turns(1), "sideways"); ok(g.size[1] > g.size[0], "%s: turned, it is as long as the glass is high: %s" % (r.name, g.size)); g.turns(0); time.sleep(.5); g.grows(0); ok(r.pair.until(lambda: g.runs and g.box and g.box[2] == 1000, 3) is not None, "%s: back in the page: %s" % (r.name, g.box)); time.sleep(.5); r.right()
    k.larger(500, 400, 1500); ok(r.pair.until(lambda: k.wide > 1500 and g.film["w"] > 1450 and g.runs, 6) is not None, "%s: the page is larger, and the film with it: %d %s" % (r.name, k.wide, g.film)); time.sleep(1); ok(g.box[2] >= 1000, "%s: %s" % (r.name, g.box)); r.runs(1.5); r.stands_alike(); k.larger(500 + k.aside, 400 + k.place, 300); r.pair.until(lambda: k.wide == W, 6); time.sleep(1); r.right()
    k.shape(dark=1); ok(r.pair.until(lambda: g.runs and g.film, 5) is not None, r.name + ": in the dark"); time.sleep(1.5); r.right(); r.stands_alike(); k.shape(dark=0); time.sleep(1); r.done()


# ---- a line that is not as good ----
def line(site):
    for way, label in ((CABLE, ""), (WIFI, " (Wi-Fi)"), (POOR, " (poor Wi-Fi)")):
        r = Watch(site, label, way=way); g = r.g
        try:
            for page, least in (("film-plain", 19 if way is not POOR else 15), ("film-noise", 19 if way is not POOR else 11)):
                if not r.goes(page, 1 if way is not POOR else 5): continue
                n, left, size = len(g.shown), g.fps_left, r.k.bytes; time.sleep(6); many = (len(g.shown) - n) / 6; note("pictures a second that are missing at 21" + label, 21 - many, r.name); note("lag, ms" + label, r.film().now.lag.b, r.name)
                ok(many >= least and g.fps_left - left <= 8, "%s: %.1f pictures a second, %d left out" % (r.name, many, g.fps_left - left)); r.right(5); note("whole picture after he stops it, ms" + label, r.whole(lambda: r.does(2)), r.name); r.does(1); time.sleep(.5); r.done()
        finally: r.pair.end()


# ---- what moves by itself and is no film ----
def without(site):
    """`web serve` without the word `films`: no word of a film goes to the Kindle, and one that runs in a page delays nothing that he does."""
    r = Run(site); k = r.k; r.name = "without films"
    try:
        k.go(site.at + "film-plain.html"); ok(r.pair.until(lambda: k.title == "film-plain" and k.has(0, k.h), 10) is not None, r.name + ": the page is there"); time.sleep(12); n, b = len(k.log), k.bytes; time.sleep(8)
        times, rate = {round(e[0], 1) for e in k.log[n:] if e[1] == "rows"}, (k.bytes - b) / 8; note("a film in the page's own way after a while, bytes a second", rate, r.name); ok(len(times) <= 4 and rate < 20000, "%s: it is shown now and then: %d times in 8 s, %.0f bytes a second" % (r.name, len(times), rate))
        goes = r.js("document.querySelector('video').currentTime > 5"); ok(goes, r.name + ": it does run")
        for to in (600, 2400, 0): k.jump(to); took = r.pair.until(lambda: k.has(k.place, k.place + k.h), 3); ok(took is not None and took < 1, "%s: he goes to row %d, and it is there after %s s" % (r.name, to, took))
        ok(not k.film.heard and not any(e[1] == "film" for e in k.log) and not k.strange and not r.pair.notes, "%s: nobody hears of one: %s" % (r.name, r.pair.notes))
    finally: r.pair.end()
def forgets(r):
    """Chrome says yes to `startScreencast`, and no picture ever comes (it does that now and then when the page changes just then). What moves is seen all the same."""
    r.name = "Chrome forgets its pictures"; r.pair.halts(); tab = r.pair.web.page.tab; real = tab.send; tab.send = lambda method, *a, **k: method == "Page.startScreencast" or real(method, *a, **k); tab.casts(); tab.send = real; r.pair.runs()
    r.k.go(r.site.at + "moves-canvas.html"); ok(r.pair.until(lambda: r.k.title == "moves-canvas" and r.g.film, 10) is not None, r.name + ": a drawing that moves is seen"); r.done()
def restless(r, names):
    for name in names:
        k, g = r.k, r.g; r.name = name; k.place = 0; k.go(r.site.at + name + ".html"); ok(r.pair.until(lambda: k.title == name, 9) is not None, name + " opens"); t = time.time(); n, m = len(k.log), len(g.shown); films = []; T = 24
        while time.time() < t + T:
            time.sleep(.1); f = g.film
            if (f and f["number"]) != (films[-1][1] if films else None): films.append((time.time() - t, f and f["number"], f and (f["w"], f["h"], f["steers"])))
        looks = sorted({round(e[0] - t, 1) for e in k.log[n:] if e[1] == "rows"}); turns = [a for i, a in enumerate(looks) if not i or a - looks[i - 1] > .25]; begun = [f for f in films if f[1]]
        calm = [a for a in turns if a > 2]; note("so often does something change by itself in 22 s", len(calm), name); like = name in ("moves-gif", "moves-canvas", "moves-boxes", "moves-decoration", "moves-two")
        ok(len(begun) == (2 if name == "moves-two" else 1 if like else 0) and not any(f[2][2] for f in begun), "%s: what moves as a film does: %s; %s" % (name, films, (lambda t, f: ("sharp", t.sharp, "watching", t.watching, "attends", t.attends, "at", t.film_at, "things", [(len(x.squares), len(x.times), round(time.monotonic() - x.last, 1)) for x in t.moves.things], "had", f.had, "now", bool(f.now), "away", f.away, f.covered))(r.pair.web.page.tab, r.film())))
        if like: gone = next((b[0] - a[0] for a, b in zip(films, films[1:]) if a[1]), None); ok(gone and 9 < gone < 12.5 and not g.film, "%s: ten seconds, then it stands: %s" % (name, films)); ok(len(g.shown) - m > 80, "%s: %d pictures" % (name, len(g.shown) - m))
        ok(len(calm) <= {"moves-counter": 14, "moves-two": 14}.get(name, 10), "%s: it is calm: %s" % (name, turns))
        if name == "moves-counter": ok(len([a for a in turns if a < 9]) >= 7, "%s: a counter counts for a while: %s" % (name, turns))
        if name == "moves-advert": ok(all(any(abs(a - b) < 1.5 for a in turns) for b in (5, 10, 15)), "%s: each one is shown: %s" % (name, turns))
        if name == "moves-gif":      # a tap: once more. And a finger is never kept waiting
            k.tap(500, 400); ok(r.pair.until(lambda: g.film and g.runs, 4) is not None, name + ": a tap, and it moves again")
            was = k.place; k.jump(1448); ok(r.pair.until(lambda: k.has(1448, 2896), 2) is not None, name + ": he goes on reading")
        r.done()


# ---- by chance: films of any kind, anywhere, and he does anything ----
def chance(r, seeds):
    g, k, folder = r.g, r.k, r.site.folder
    for seed in seeds:
        c = random.Random(seed); film, (a, b), rate = c.choice([("wide", (16, 9), 30), ("upright", (9, 16), 30), ("round", (1, 1), 30), ("at24", (16, 9), 24), ("other", (16, 9), 24)]); away = c.random() < .25; width = c.randint(45, 100)
        shape = "aspect-ratio:%d/%d" % (a, b) if c.random() < .6 else "height:%dpx" % c.randint(150, 420); fit = c.choice(["contain", "contain", "fill", "scale-down", "none", "cover"]); place = c.choice(["50% 50%", "0 0", "100% 100%", "20% 80%", "right 7px top 3px", "left 10% bottom 12px"]); edge = c.choice([0, 0, 3, 9]); pad = c.randint(0, 400); left = c.randint(0, 100 - width); frame = c.random() < .3; bar = c.random() < .3
        tag = "<video id=v src='%sfilms/%s.mp4' autoplay playsinline loop style='width:%s;%s;object-fit:%s;object-position:%s;background:#000;border:%dpx solid #a22;box-sizing:border-box;display:block'></video>" % ("http://localhost:PORT/" if away else "", film, "100%" if frame else "%d%%" % width, shape, fit, place, edge)
        name = "chance-%d" % seed; body = tag
        if frame:
            with open("%s/%s-in.html" % (folder, name), "w") as f: f.write(players.pages.FRAME % (name + "-in", "margin:0;padding:0", tag))
            body = "<iframe id=q src='%s%s-in.html' allow=autoplay style='width:%d%%;height:420px;border:%dpx solid #22a'></iframe>" % (c.choice(["", "http://localhost:PORT/"]), name, width, c.choice([0, 2]))
        with open("%s/%s.html" % (folder, name), "w") as f: f.write(players.pages.FRAME % (name, "padding-top:60px" if bar else "", ("<header style='position:fixed;left:0;right:0;top:0;height:50px;background:#fff;border-bottom:1px solid #000'>Bar</header>" if bar else "") + "<div style='height:%dpx'>Above it.</div><div style='margin-left:%d%%'>%s</div>%s" % (pad, left, body, players.words(30))))
        r.name = name; r.rate = rate; says = "%s: %s" % (name, dict(film=film, away=away, width=width, shape=shape, fit=fit, place=place, edge=edge, frame=frame, bar=bar)); before, did = bad_now(), []
        if r.goes(name):
            for _ in range(c.randint(2, 4)):
                what = c.choice(["scroll", "scroll", "stop", "jump", "larger", "dark", "full", "cover", "cut"]); did.append(what)
                if what == "scroll": k.jump(c.randint(0, 900)); time.sleep(.3); k.jump(max(0, min(g.film["row"] - 60 - k.bars()[0], c.randint(0, 500))) if g.film else 0)
                elif what == "stop": r.does(2); time.sleep(c.uniform(.05, .8)); r.does(1)
                elif what == "jump": r.does(3, c.randint(0, 4500))
                elif what == "larger": k.larger(c.randint(0, 1000), k.place + 300, c.choice([1200, 2000])); time.sleep(1.2); k.larger(500 + k.aside, 400 + k.place, 300); time.sleep(.6); k.jump(0)
                elif what == "dark": k.shape(dark=1 - k.dark); time.sleep(.6)
                elif what == "full": g.grows(1); time.sleep(.6); g.turns(c.randint(0, 1)); time.sleep(.6); g.grows(0); g.turns(0)
                elif what == "cover": g.covers(1); time.sleep(.3); g.covers(0)
                elif what == "cut": k.cut(); time.sleep(.3); k.heals()
                time.sleep(c.uniform(0, .7))
            ok(r.pair.until(lambda: g.film and g.runs and g.box, 5) is not None, "%s: it runs in the end: %s %s" % (name, g.film, g.box))
            time.sleep(1); k.jump(max(0, g.film["row"] - 60 - k.bars()[0]) if g.film else 0); time.sleep(.8)
            if g.film and g.box and g.box[1] == 0 and g.film["w"] >= 700 and fit not in ("cover", "none"): r.right(4)
            if g.film and g.box: r.stands_alike(c.randint(500, 4000))
        r.done()
        if bad_now() > before: print("   it was", says, did)
def bad_now(): import bench; return bench.bad


if __name__ == "__main__":
    folder = tempfile.mkdtemp(); os.environ["FILM_STATE"] = folder + "/state"; os.environ["PATH"] = folder + "/tools:" + os.environ["PATH"]; os.mkdir(folder + "/tools")      # never his own words, and never the net: a yt-dlp of our own
    if os.environ.get("FILMS"): os.makedirs(os.environ["FILMS"] + "/films", exist_ok=True); os.symlink(os.environ["FILMS"] + "/films", folder + "/films")      # made films are kept there
    players.make(folder, {"wide"} if SHORT else None); players.write(folder); site = Site(folder)
    with open(folder + "/tools/yt-dlp", "w") as f: f.write("#!/bin/sh\nsleep 1\ncat <<'E'\n%s\nE\n" % json.dumps({"extractor": "ours", "id": "1", "duration": 40, "url": site.at + "films/long.mp4", "vcodec": "h264", "acodec": "aac", "subtitles": {"en": [{"ext": "vtt", "url": site.at + "films/words.vtt"}]}}))
    os.chmod(folder + "/tools/yt-dlp", 0o755)
    want = lambda n: n in ONLY if ONLY else not SHORT or n in ("film-plain", "film-elsewhere", "film-frame-elsewhere", "hands", "forgets", "without")
    try:
        r = Watch(site)
        try:
            players_all(r, [n for n in FILMS if want(n)])
            if want("hands"):
                for page in ("film-plain", "film-elsewhere", "film-frame")[:1 if SHORT else 3]: hands(r, page)
            if want("large"): large(r)
            if want("forgets"): forgets(r)
            restless(r, [n for n in MOVES if want(n)])
            if want("chance"): chance(r, [n for part in os.environ.get("SEEDS", "0-20").split(",") for n in (range(*map(int, part.split("-"))) if "-" in part else [int(part)])])
        finally: r.pair.end()
        if want("line"): line(site)
        if want("without"): without(site)
    finally: shutil.rmtree(folder, ignore_errors=True)
    ok(Watch.read[1] <= max(4, .25 * sum(Watch.read)), "most numbers can be read: %s" % Watch.read)
    ends([("whole picture after he stops it, ms", 200), ("whole picture after he stops it, ms (Wi-Fi)", 300), ("whole picture after he stops it, ms (poor Wi-Fi)", 1000), ("on again: the first new picture, ms", 200), ("whole picture after a jump, ms", 400)])
