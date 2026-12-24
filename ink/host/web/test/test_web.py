"""Web's half on the computer with a pretend Kindle: situations 1 to 38 of SITUATIONS.md in a real Chrome without a window.
  test_web.py [NAME ...]        every page once: its first rows, what is ahead, is it right, and what is special about it; and "lives": what happens to an open page
  test_web.py short             a few of them, for test.sh
  test_web.py all [NAME ...]    also in the dark, larger, turned, over Wi-Fi, and with many quick swipes: the numbers for the report"""
import os, shutil, signal, subprocess, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
import web
from bench import Run, ends, note, ok
from kindle import CABLE, H, POOR, W, WIFI
from pages import SHOTS
from take import shot
from website import Site, make

KIND, ONLY = (sys.argv[1], sys.argv[2:]) if sys.argv[1:2] in (["all"], ["short"]) else ("", sys.argv[1:])


# ---- what is special about a page ----
def grows(r): had = r.first[3]; r.swipes(4, 0); r.k.jump(r.k.rows); ok(r.pair.until(lambda: r.k.rows > had + 3000, 5) is not None, r.name + " grows: %d rows, now %d" % (had, r.k.rows)); r.rest()
def has_bar(kind, n=1):
    def f(r): r.pair.calm(); ok(r.kinds() == [kind] * n, "%s: what stands is %s, not %s" % (r.name, r.kinds(), [kind] * n)); r.swipes(2, 1); r.rest(); r.pair.calm(); ok(r.kinds() == [kind] * n and all(len(l["rows"]) == l["h"] for l in r.k.layers), r.name + ": it stands after he has moved")
    return f
def sticks(r): r.swipes(3, 0); r.rest(); r.pair.calm(); ok(r.kinds() == [0], "%s: the heads stand on top: %s" % (r.name, r.kinds()))
def hides(r):
    r.pair.calm(); ok(r.kinds() == [0], r.name + ": the bar is there"); r.swipes(2, 0); r.pair.calm(); ok(r.kinds() == [], r.name + ": gone after a swipe down"); r.swipes(0, 1); r.rest(); r.pair.calm(); ok(r.kinds() == [0], r.name + ": back after one up")
def cookie(r): has_bar(1)(r); r.taps("No"); r.pair.calm(); ok(r.kinds() == [], r.name + ": gone after a tap")
def over(r):
    r.pair.calm(); ok(r.k.flags & 16 and r.k.rows == r.k.h, r.name + ": what lies under it does not scroll"); r.taps("Go on"); ok(r.pair.until(lambda: not r.k.flags & 16 and r.k.rows > 9000 and r.k.has(0, r.k.h), 5) is not None, r.name + ": after the answer the page scrolls"); r.rest()
def inside(r):
    r.pair.calm(); ok(any(g[4] == 1 for g in r.k.grabs), r.name + ": the list has its own scrolling"); g = r.k.grabs[0]; was = r.k.view(); r.k.grab(500, g[1] + g[3] // 2, 0, -300)
    ok(r.pair.until(lambda: sum(a != b for a, b in zip(was, r.k.view())) > 100, 3) is not None, r.name + ": a finger moves the list"); same = [a == b for a, b in zip(was, r.k.view())]; ok(all(same[:g[1] - 4]) and all(same[g[1] + g[3] + 4:]), r.name + ": and nothing else"); r.swipes(2, 1); r.rest()
def chat(r): r.pair.calm(); ok(r.kinds() == [0, 1], "%s: head and foot stand: %s" % (r.name, r.kinds())); r.swipes(2, 1); r.rest()
def sideways(r):
    r.pair.calm(); ok(any(g[4] == 2 for g in r.k.grabs), r.name + ": it goes to the side"); r.swipes(1, 0); r.pair.calm(); was = r.k.view(); r.k.grab(600, r.k.place + 700, -400, 0); ok(r.pair.until(lambda: None not in r.k.view() and r.k.view() != was, 3) is not None, r.name + ": a finger moves it"); r.rest()
def late(r):
    k = r.k; k.go(r.site.at + "later.html"); r.pair.until(lambda: k.title == "later" and k.has(1800, 1800 + H), 5); k.jump(1800); time.sleep(.3); was, place = k.view(), k.place; t = r.pair.until(lambda: k.place != place, 6)
    ok(t is not None and r.pair.until(lambda: any(sum(a == b for a, b in zip(k.view()[200 + i:1200 + i], was[200:1200])) > 750 for i in (0, 1, -1)), 2) is not None, r.name + ": he goes along with what he reads when a picture comes in above (%d, now %d)" % (place, k.place)); time.sleep(.6); r.rest()
def screens(r): r.pair.calm(); first, step = r.k.screens; ok(first == 0 and abs(step - r.k.h) < 3, r.name + ": from screen to screen, %s" % (r.k.screens,)); r.k.jump(round(4 * step)); r.pair.calm(); ok(abs(r.js("document.elementFromPoint(300, 30).closest('section').getBoundingClientRect().top")) < 1, r.name + ": the fifth screen fits the window"); ok(r.k.screens == (first, step), "%s: also there: %s" % (r.name, r.k.screens)); r.k.jump(700); time.sleep(.2); r.rest(); r.pair.calm(); ok(r.k.place == 700, r.name + ": he may stand between two screens"); r.swipes(2, 1); r.rest()
def moves(r): r.swipes(3, 1); r.rest()
def leads_all(r): r.pair.calm(); ok(r.k.flags & 16, r.name + ": it does not scroll as a whole"); was = r.k.view(); r.k.grab(500, 700, 0, -600); ok(r.pair.until(lambda: r.k.view() != was, 3) is not None, r.name + ": a finger moves it")
def many(r): ok(r.k.screens == (0, 0), r.name + ": it runs freely"); r.swipes(8, 4); r.rest()

def snow(r):
    r.pair.calm(); r.swipes(2, 1); r.rest(); r.pair.calm(); ok([(l["kind"], l["h"]) for l in r.k.layers] == [(0, 114)], r.name + ": only the bar stands, not the snow above it: %s" % [(l["kind"], l["h"]) for l in r.k.layers])

SPECIAL = {"bar-snow": snow, "long": many, "endless": grows, "endless-scroll": grows, "bar-top": has_bar(0), "bar-sticks": sticks, "bar-hides": hides, "bar-low": has_bar(1), "chat-button": has_bar(2), "cookie": cookie, "cookie-frame": has_bar(1), "cookie-over": over, "list-inside": inside, "chat": chat,
           "sideways": sideways, "late": late, "lazy": moves, "appears": moves, "snap": screens, "snap-inside": screens, "leads": moves, "leads-all": leads_all}


def situations(site, names, label="", swipes=0, pause=.75, **k):
    r = Run(site, label, **k)
    try:
        if "screenshot" in names and not os.path.exists(site.folder + "/shot.png"):
            for name, source in SHOTS: r.open(source); r.pair.calm(); r.pair.halts(); shot(r.pair.web.page.tab, "%s/%s.png" % (site.folder, name)); r.pair.runs()
        for name in names:
            if not r.open(name): continue
            note("rows ahead after the first, s", r.ahead_at, r.name)
            if swipes: r.swipes(swipes, swipes // 2, pause); r.rest()
            elif not label and name in SPECIAL: SPECIAL[name](r)
            r.right()
            ok(not r.k.strange and not r.pair.notes, "%s: %d strange messages, %s" % (r.name, r.k.strange, r.pair.notes)); r.pair.notes.clear()
            if os.environ.get("SHOTS"): r.k.picture(os.path.join(os.environ["SHOTS"], r.name.replace(" ", "-") + ".pbm"))
    finally: r.pair.end()


def lives(site, short):
    """What happens to an open page: he turns the Kindle, the line breaks, one half ends and comes back."""
    r = Run(site); k, pair = r.k, r.pair
    def reads():
        """The number of the first whole paragraph he sees, and how far down it is."""
        ok(pair.calm(15) is not None, r.name + " comes to rest"); return r.js("(() => { const e = [...document.querySelectorAll('p')].find(e => e.getBoundingClientRect().top >= 0); return [parseInt(e.textContent), e.getBoundingClientRect().top * devicePixelRatio]; })()")
    def back(what, title, place, old=None, limit=20):
        t = pair.until(lambda: pair.web.page is not old and k.title == title and k.place == place and k.has(place, place + k.h) and pair.web.page and pair.web.page.seen, limit); ok(t is not None, "%s: %s at %d is there again (now %s at %d)" % (r.name, title, place, k.title, k.place)); note(what, 99 if t is None else t, r.name)
    try:
        for name in ("long", "bar-top")[short:]:
            r.open(name); k.jump(9000); r.rest()
            for what, values in (("dark", {"dark": 1}), ("larger", {"dark": 0, "size": 250}), ("turned", {"size": 250, "w": 1448, "h": 1072}), ("as before", {"size": 200, "w": W, "h": H}))[2 * short:]:
                r.name = "%s, now %s" % (name, what); was = reads(); k.shape(**values); t = pair.until(lambda: k.edition and k.has(k.place, k.place + k.h)); note("another shape until he sees it, s", 99 if t is None else t, r.name)
                now = reads(); ok(abs(now[0] - was[0]) <= 1, "%s: he read paragraph %s, and now %s" % (r.name, was, now)); r.first_rows = 0; r.right()
        r.open("long"); r.name = "a line that breaks"
        for place in (9000, 22000, 3000):
            k.jump(place); time.sleep(.03); k.cut(); k.swipe(rest=.6); k.jump(k.place + 700); at = k.place; k.heals(); t = pair.until(lambda: k.has(at, at + k.h)); note("rows after the line is back, s", 99 if t is None else t, r.name)
        r.rest(); r.right()
        pair.halts(); tab = pair.web.page.tab; r.name = "a page that has changed"; tab.go(None); tab.parts((0, k.h)); tab.go(None); ok(tab.moved_on((0, k.h)) is not None, r.name + ": not yet")
        tab.call("Runtime.evaluate", {"expression": "document.querySelector('p').textContent += '.'"}); tab.go(None); ok(tab.moved_on((0, k.h)) is None, r.name + ": all is listed anew"); pair.runs(); pair.calm()
        r.name = "looks that are given up"; pair.halts(); page = pair.web.page; look, given = page.look, []
        page.look = lambda place, his=False, picture=True: look(place, his, picture) if his or given.count(place) == 2 else given.append(place); pair.runs(); k.jump(15000); r.rest(); r.right(); ok(given, r.name); r.name = "a line that breaks"
        place, n = k.place, k.bytes; k.cut(); time.sleep(.3); k.heals(); time.sleep(.5); ok(k.place == place and k.bytes - n < 2000, "%s while he rests: %d bytes go again" % (r.name, k.bytes - n))
        if short: return
        r.name = "Web's half ends"; place = k.place; time.sleep(2.3); real, helper = subprocess.Popen, []
        def popen(*a, **k): p = real(*a, **k); helper.append(real(["sleep", "60"], pass_fds=k["pass_fds"], start_new_session=True)); return p
        subprocess.Popen = popen; pair.again(); back("one half is back, s", "long", place); subprocess.Popen = real; r.right()      # (for what comes next: as if a helper of Chrome lived longer than Chrome, and held the pipe)
        r.name = "Chrome dies"; k.jump(12000); r.rest(); pair.halts(); old = pair.web.page; os.killpg(pair.web.engine.chrome.process.pid, signal.SIGKILL); pair.runs()
        soon = pair.until(lambda: pair.notes, 5); ok(soon is not None and soon < 2, "%s: noticed after %s s" % (r.name, soon)); back("one half is back, s", "long", 12000, old); helper[0].kill(); ok(len(pair.notes) == 1 and pair.notes[0].startswith("Chrome has gone"), "%s: %s" % (r.name, pair.notes)); pair.notes.clear(); r.right()
        for times, there in ((1, ("long", 12700)), (2, ("", 0))):                             # faults of ours with a page: once, and again at once
            r.name = "%d fault%s with a page" % (times, "s" * (times > 1)); pair.halts(); old = pair.web.page; pair.web.fell = -1e9; r.faults(times); pair.runs(); k.jump(12700 if times == 1 else 5000); back("one half is back, s", *there, old)
            ok(len(pair.notes) == times and all(n.startswith("A fault: ValueError") for n in pair.notes) and ("This page cannot be shown." in k.says) == (times > 1), "%s: %s %s" % (r.name, pair.notes, k.says)); pair.notes.clear()
        r.name = "Chrome does not start"; pair.halts(); real, tries = web.Engine, []
        def none(*a): tries.append(1); raise web.Gone("there is no Chrome on this computer")
        web.Engine = none; pair.web.stops(); k.says.clear(); pair.runs(); time.sleep(1.5); ok(len(tries) == 1 and k.says == ["Chrome is starting on your computer ...", "Chrome does not start on your computer. Web tries again."], "%s: %d tries, %s" % (r.name, len(tries), k.says)); web.Engine = real; pair.notes.clear()
        ok(pair.until(lambda: pair.web.page and pair.web.page.seen, 10) is not None, r.name + ", and later it does"); r.open("long"); k.jump(12000); r.rest()
        r.name = "the app is closed and opened"; k.hides(); time.sleep(.3); k.store.clear(); k.edition = 0; k.opens(); back("one half is back, s", "long", 12000); r.right()
        r.open("opener"); r.name = "a page opens another"; k.jump(1200); r.rest(); place = k.place; r.taps("Another page"); ok(pair.until(lambda: k.title == "long" and k.flags & 1 and k.has(0, k.h)) is not None, r.name + ", with a way back"); pair.calm(); k.do(1); back("back to the page before, s", "opener", place); r.first_rows = 0; r.right()
        ok(not k.strange, "%d strange messages" % k.strange)
    finally: pair.end()


if KIND == "short": ONLY = ["bar-hides", "cookie", "list-inside", "lazy", "lives"]
folder = tempfile.mkdtemp()
try:
    still, moving = make(folder); site = Site(folder); pick = lambda names: [n for n in names if not ONLY or n in ONLY]
    situations(site, pick(still + moving))
    if not ONLY or "lives" in ONLY: lives(site, KIND == "short")
    if KIND == "all":
        situations(site, pick(still), " dark", dark=1); situations(site, pick(still), " larger", size=250); situations(site, pick(still), " turned", w=1448, h=1072); situations(site, pick(still), " turned larger", w=1448, h=1072, size=250)
        wide = ["long", "endless", "lazy", "appears", "bar-hides", "bar-sticks", "chat", "snap"]
        for label, way in (" swipes", CABLE), (" Wi-Fi", WIFI), (" poor Wi-Fi", POOR): situations(site, pick(wide), label, 16, way=way); situations(site, pick(wide), label + ", fast", 16, .3, way=way)
finally: shutil.rmtree(folder, ignore_errors=True)
ends((("first rows: after Chrome's first paint, ms", 1000), ("rows ahead after a rest, s", 3), ("rows ahead after the first, s", 4), ("from a tap to the change, ms", 800)))
