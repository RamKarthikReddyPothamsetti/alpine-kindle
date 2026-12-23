"""What the tests of Web's whole chain share: a Run (the pretend Kindle, Web's half, our website), checks, numbers, and what is printed at the end.
Measured on the Kindle's side of the line. "Right": the rows he has against those of a second look from other places, with all that stands on the glass taken away."""
import json, os, sys, time
import fast
from clock import Clock
from kindle import CABLE, POOR, WIFI, Pair
from page import boxes_in, letters_in, pictures_in

checks = bad = 0; numbers = {}; clock = Clock()
def ok(good, words):
    global checks, bad; checks += 1
    if not good: bad += 1; print("FAILED:", words, flush=True)
def note(what, value, name): numbers.setdefault(what, []).append((value, name))
def ends(limits=()):
    """limits: (what, at most)."""
    load = os.getloadavg()[0]
    for what, all_of in sorted(numbers.items()):
        all_of.sort(reverse=True); n = len(all_of); waits = "" if not what.startswith("a swipe") else "; %d of %d met white" % (sum(v > 0 for v, _ in all_of), n)
        print("%s: worst %s; half of %d under %.3g%s" % (what, ", ".join("%.3g %s" % x for x in all_of[:4]), n, all_of[n // 2][0], waits))
    print("load of this computer: %.0f with %d cores" % (load, os.cpu_count()))
    for what, most in limits:
        if what in numbers: ok(numbers[what][0][0] <= most, "%s: %.0f at %s, never more than %d" % (what, *numbers[what][0], most))
    print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))

NAKED = """(() => { const own = [], x = scrollX, y = scrollY; scrollTo(x, 0);
  for (const e of document.querySelectorAll('body *')) { const p = getComputedStyle(e).position; if (p !== 'fixed' && p !== 'sticky') continue;
    const r = e.getBoundingClientRect(); if (p === 'fixed' && r.width * r.height > .6 * innerWidth * innerHeight) { own.push([-1e6, 1e6]); continue; }      // it counts as the page
    if (p === 'sticky') own.push([r.top + scrollY, r.bottom + scrollY]); e.style.setProperty('visibility', 'hidden', 'important'); for (const c of e.querySelectorAll('*')) c.style.setProperty('visibility', 'hidden', 'important'); }
  for (const e of document.querySelectorAll('canvas')) { const r = e.getBoundingClientRect(); own.push([r.top + scrollY, r.bottom + scrollY]); }      // it moves all the time
  scrollTo(x, y); const f = performance.getEntriesByType('paint')[0]; return [own, f ? performance.timeOrigin + f.startTime : 0]; })()"""


class Run:
    def __init__(self, site, label="", **k): self.pair, self.site, self.label = Pair(**k), site, label; self.k = self.pair.kindle; ok(self.pair.until(lambda: self.pair.web.page and self.pair.web.page.seen, 30) is not None, "it starts"); self.pair.calm()
    def js(self, words):
        """Asked in the page itself, while Web's half stands still."""
        self.pair.halts(); self.stands = self.pair.web.page.tab.go(None).place      # (the row at the top of Chrome's window: a little above his, when the page is larger)
        try: return self.pair.web.page.tab.call("Runtime.evaluate", {"expression": words, "returnByValue": True, "awaitPromise": True})["result"].get("value")
        finally: self.pair.runs()
    def ahead(self):
        """Two windows in the way he goes, one behind. (On a new page, or when Web's half has just begun, that is down.)"""
        k, down = self.k, self.pair.web.page.paper.way > 0; return k.has(k.place - (1 if down else 2) * k.h, k.place + (3 if down else 2) * k.h)
    def open(self, name):
        self.name = name + self.label; k, n = self.k, len(self.k.log); k.says.clear(); k.met.clear(); k.go(self.site.at + name + ".html"); t = time.time()
        there = self.pair.until(lambda: k.title == name and k.address.endswith("/" + name + ".html") and any(e[1] == "rows" and e[2] == k.edition for e in k.log[n:]), 15)
        ok(there is not None, self.name + " opens");
        if there is None: return False
        ok(self.pair.until(self.ahead, 10) is not None, self.name + ": all that is ahead comes"); edition = next(e[2] for e in k.log[n:] if e[1] == "rows" and e[2] > 0 and k.title == name)
        self.first = next((e for e in k.log[n:] if e[1] == "page" and not e[5] & 32), k.log[n]); rows = [e for e in k.log[n:] if e[1] == "rows" and e[0] >= self.first[0]]
        self.ahead_at = time.time() - rows[0][0]; self.first_rows = rows[0][0]
        if self.first_rows >= clock.moments["rows"][0]: self.parts = (*clock.parts(), (self.first_rows - clock.moments["rows"][0]) * 1e3)
        return True
    def faults(self, times):
        """So many times something is wrong in our code at the next look."""
        real, left = type(self.pair.web.page).look, [0] * times
        def look(page, *a, **k):
            if left: left.pop(); raise ValueError("not a number")
            type(page).look = real; return real(page, *a, **k)
        type(self.pair.web.page).look = look
    def rest(self):
        """He has come to rest: how long until all is there that he may need next."""
        t = self.pair.until(self.ahead, 10); ok(t is not None, self.name + ": all that is ahead comes after a rest"); return note("rows ahead after a rest, s", 10 if t is None else t, self.name)
    def right(self, most=.01):
        """The rows he has, against a second look. most: this share of them may differ."""
        ok(self.pair.calm(15) is not None, self.name + " comes to rest"); self.pair.halts(); k, page = self.k, self.pair.web.page; tab, s = page.tab, page.tab.scale
        try:
            own, painted = tab.call("Runtime.evaluate", {"expression": NAKED, "returnByValue": True})["result"]["value"]
            if painted and self.first_rows:
                note("first rows: after Chrome's first paint, ms", (self.first_rows - painted / 1000) * 1e3, self.name); self.first_rows = 0
                for what, ms in zip(("waiting for Chrome", "computing", "taken by others", "on the line"), self.parts): note("first rows: %s, ms" % what, ms, self.name)
            if self.name.startswith("snow"): return
            top, low = k.bars(); truth, used, wrong, dots, seen, fine = {}, 0, [], 0, set(), set(); down = page.paper.way > 0; needed = set(page.paper.order()); rows = (k.wide + 7) // 8
            for shift in range(0, 997, 249):                               # a row is wrong when no look shows it so, from wherever: a ground can look a little different when the window cuts it elsewhere
                place = max(0, k.place - (1 if down else 2) * k.h) + shift; last = min(k.place + (2 if down else 1) * k.h, k.rows - k.h + 1)
                while place < last:
                    if shift and not any(place <= r < place + k.h for r in wrong): place += 997; continue
                    stand = tab.go(place); again = tab.moved_on((0, k.h)); high, colours, parts = tab.look((-10000, 10000))
                    if again and not stand.box:
                        lists = [sorted((round(l[1]), round(l[0]), l[2], l[3], l[4]) for l in p.letters if l[1] >= 0 and l[1] + l[3] <= k.h and l[0] < k.wide) for p in (again, parts)]; used += 1
                        ok(len(lists[0]) == len(lists[1]) and all(a[4:] == b[4:] and all(abs(u - v) < 2 for u, v in zip(a[:4], b[:4])) for a, b in zip(*lists)), "%s: the list that is used again is as a new one, at %d" % (self.name, stand.place))
                    seen_so, _, _ = fast.dots(colours, k.wide, high, letters_in(parts.letters, 0, 0, k.wide, high), [(*p[:4], page.photos.get(p[4], (0, -1))[1]) for p in pictures_in(parts.pictures, 0, 0, k.wide, high)], page.page_box(stand.place) + boxes_in(parts.boxes, 0, 0, k.wide, high), page.paper.born(stand.place, high), page.dark)
                    a, b = (stand.box[1], stand.box[3]) if stand.box else (0, high)
                    for y in range(a + 96 * (stand.place > 0), b - 96 * (stand.place + high < k.rows)):                                  # (near an edge a letter or a photo is cut)
                        r, d = stand.place + y, seen_so[y * rows:(y + 1) * rows]
                        if r not in needed or r < top or r >= k.rows - low or any(a * s - 2 <= r <= b * s + 2 for a, b in own): continue
                        got = k.store.get(r % 16384); n = (int.from_bytes(got[1], "big") ^ int.from_bytes(d, "big")).bit_count() if got and got[0] == r else k.wide; truth[r] = d
                        if r not in seen: seen.add(r); dots += n * (n < k.wide)
                        if n <= k.wide // 16: fine.add(r)
                    place += 997
                wrong = sorted(seen - fine)
                if len(wrong) <= len(seen) * most: break
            seen = len(seen)
            if self.name.startswith("long"): ok(used, self.name + ": a list is used again")
            note("wrong rows, of 1000", len(wrong) * 1000 / max(1, seen), self.name); note("other dots, of 1000", dots * 1000 / max(1, seen * k.wide), self.name)
            if len(wrong) > seen * most and os.environ.get("SHOTS"):                    # what he has beside what is right
                at = wrong[len(wrong) // 2]; near = [r for r in range(at - 350, at + 350) if r in truth]; none = b"\x55" * rows
                with open("%s/%s.pbm" % (os.environ["SHOTS"], self.name.split(" (")[0]), "wb") as f: f.write(b"P4 %d %d\n" % (2 * 8 * rows, len(near)) + b"".join((k.store[r % 16384][1] if r % 16384 in k.store else none) + truth[r] for r in near))
            ok(len(wrong) <= seen * most, "%s: %d of %d rows are wrong, such as %s" % (self.name, len(wrong), seen, wrong[:3] + wrong[-3:]))
        finally: page.window = page.home = None; self.pair.runs()             # (we have moved its window)
    def swipes(self, down, up, pause=.75):
        """Quick swipes: the next finger lands `pause` seconds after the last one has gone."""
        k = self.k; n = len(k.met)
        for way in [1] * down + [-1] * up:
            if (k.place >= k.rows - k.h and way > 0) or (k.place == 0 and way < 0): break
            k.swipe(way, rest=pause)
        k.jump(k.place)
        for lack, waited in k.met[n:]: note("a swipe waits for rows, s" + (", every %g s" % pause if pause < .7 else "") + {CABLE: "", WIFI: " (Wi-Fi)", POOR: " (poor Wi-Fi)"}[k.way_of_line], waited, self.name)
        return len(k.met) - n
    def taps(self, words, x=0):
        """On the first thing with these words. Gives when it turned dark and when the first change was there, in ms."""
        a, y = self.js("(() => { const r = [...document.querySelectorAll('a, button, input, summary')].find(e => e.textContent.trim() === %s).getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2]; })()" % json.dumps(words))
        k, s = self.k, self.pair.web.page.tab.scale; a, y = round(a * s), round(y * s); layer = next((l for l in k.layers if l["x"] <= a < l["x"] + l["w"] and l["y"] <= y < l["y"] + l["h"]), None); n = len(k.log); k.pressed.clear(); t = time.time()
        k.tap(a - (layer["x"] if layer else 0), y - layer["y"] if layer else y + self.stands, layer["number"] if layer else 0)
        change = self.pair.until(lambda: any(e[1] in ("rows", "layers") for e in k.log[n:]), 5); ok(change is not None, self.name + ": the tap on %s has an answer" % words)
        if change is not None: note("from a tap to the change, ms", (next(e[0] for e in k.log[n:] if e[1] in ("rows", "layers")) - t) * 1e3, self.name)
        if k.pressed: note("from a tap until it is dark, ms", (k.pressed[0][0] - t) * 1e3, self.name)
        else: ok(False, self.name + ": the button turns dark")
    def kinds(self): return [l["kind"] for l in self.k.layers]
