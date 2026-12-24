#!/usr/bin/env python3
"""Web with Rotate on: every page lies sideways (web.c view_shape, inkshell.h ink_lie). Self-written, with test_web_side.py's Run.

    apps/build.sh simapp web && python3 apps/web/selftest_turned.py [--shots DIR] [names...]       (no ports allowed: python3 apps/tests/test_web_lock.py before it)

The pretended Mac draws its page for the view that the first line names. Places here are the page's, as he holds the Kindle; at() makes the glass's of them.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tests")]
import fake_mac  # noqa: E402
import test_web_side as side  # noqa: E402
from fake_mac import FakeMac  # noqa: E402
from test_harness import write_png_grey  # noqa: E402
from test_web_side import Run, check  # noqa: E402

WIDE, HIGH = 1448, 1072
UPRIGHT, SIDEWAYS = "alpine 1 web 1072 1448", "alpine 1 web 1448 1072"
OPEN_PANEL = "swipe 900 10 900 250 200\nwait 900\n"
shots, TESTS = None, []


def test(f):
    TESTS.append(f)
    return f


def mac(answer=None, **how):
    def first(c, l):
        if l.startswith("alpine"):
            fake_mac.W, fake_mac.H = map(int, l.split()[3:])
            fake_mac.ROW = fake_mac.W // 8
            fake_mac.drawn.cache_clear()
        return bool(answer and answer(c, l))
    return FakeMac(first, **how)


def at(x, y): return f"{HIGH - 1 - y} {x}"
def tap(x, y): return f"tap {at(x, y)}\nwait 700\n"
def swipe(x0, y0, x1, y1, ms): return f"swipe {at(x0, y0)} {at(x1, y1)} {ms}\n"


def held(px):
    """The glass as he sees it."""
    return b"".join(px[HIGH - 1 - y::HIGH] for y in range(HIGH))


def picture(m, bits=None):
    n = bin(int.from_bytes(b"\1" + (bits or m.here.picture(m.zoom)), "big"))[3:].encode()
    return n.translate(bytes(0 if c == 49 else 255 for c in range(256)))


def run(name, script, m, rotate_on=True):
    r = Run(name, "wait 1500\n" + script, m, rotate_on=rotate_on)
    r.held = [held(p) for p in r.px]
    for i, p in enumerate(r.held):
        if shots: write_png_grey(os.path.join(shots, f"{name.replace(' ', '-')}-{i + 1}.png"), WIDE, HIGH, p)
    r.hellos = [l for l in r.lines if l.startswith("alpine")]
    return r


def rows(px, a, b): return px[a * WIDE:b * WIDE]


@test
def begins_sideways():
    m = mac()
    r = run("begins sideways", "dump", m)
    check("begins sideways: the Mac is told the wide view at once, and only that", r.hellos == [SIDEWAYS], r.hellos)
    check("begins sideways: the glass shows the wide page, turned, dot for dot", r.held[0] == picture(m))


@test
def turned_and_back():
    """Rotate in the panel: nothing of the old way is on the glass once the panel has closed, not even before the new picture comes."""
    late = []

    def answer(c, l):
        if l == "look" and c.number == 2: late.append(c); return True   # the Mac needs its time for the other page
        if l.startswith("tap") and late: late.pop(); m.show(c); return True
        return False
    m = mac(answer)
    r = run("turned", OPEN_PANEL + "tap 650 306\nwait 500\ntap 536 1100\nwait 900\ndump\n" + tap(700, 500) + "dump", m, rotate_on=False)
    check("turned: one link for each way", r.hellos == [UPRIGHT, SIDEWAYS], r.hellos)
    check("turned: before the new picture nothing but the word that it is awaited", r.held[0].count(0) < 9000 and 0 not in rows(r.held[0], 0, 300), r.held[0].count(0))
    sent = [l for l in r.refreshes() if "wf=GC16" in l]
    check("turned: the closing panel does not bring the old page back: one clean picture, the new way", len(sent) == 2, sent)
    m = mac()
    gx, gy = at(1300, 10).split(), at(1300, 260)
    r = run("back again", f"swipe {gx[0]} {gx[1]} {gy} 200\nwait 900\ndump\n" + f"tap {at(WIDE - HIGH + 650, 306)}\nwait 500\n" + tap(100, 900) + "wait 600\ndump", m)
    check("back again: the first line names the upright view", r.hellos == [SIDEWAYS, UPRIGHT], r.hellos)
    check("back again: the upright page, dot for dot", r.px[1] == picture(m))


@test
def scrolls():
    """The page follows the finger as he holds it, glides, and ends where the Mac's page stands."""
    m = mac(ahead=True)
    r = run("scrolls", "down %s\nwait 60\nmove %s\nwait 60\nmove %s\nwait 500\ndump\nup\nwait 1500\ndump\n" % (at(700, 800), at(700, 700), at(700, 600)) + swipe(700, 900, 700, 500, 120) + "wait 4000\ndump", m)
    drags = [l.split() for l in r.lines if l.startswith("drag")]
    check("scrolls: drag lines hold the page's places", drags and drags[0][1:3] == ["700", "800"] and int(drags[0][3]) < 0, drags[:3])
    check("scrolls: under the finger the page stands 1.5 times its way further", r.held[0] == picture(m, fake_mac.drawn(1, 300, 0, "2.0")))
    check("scrolls: a flick goes on by itself, much further than the finger", m.here.y > 300 + 600 + 200, m.here.y)
    check("scrolls: at rest it is the Mac's picture", r.held[2] == picture(m))
    moved = [l for l in r.refreshes() if "wf=A2" in l]
    check("scrolls: each step is one refresh of the glass", len(moved) > 5 and all("top=0 bottom=1447 left=0 right=1071" in l for l in moved[2:-1]), moved[:4])


@test
def taps_and_edges():
    m = mac(lambda c, l: l.split()[0] in ("tap", "page", "back", "forward", "swipe", "pinch"))
    r = run("taps", tap(1300, 500) + tap(700, 1000) + swipe(30, 500, 400, 500, 150) + "wait 700\n" + swipe(1430, 500, 1000, 500, 150) + "wait 700\n"
            "slot 0\ndown %s\nslot 1\ndown %s\nwait 100\nslot 0\nmove %s\nslot 1\nmove %s\nwait 200\nslot 0\nup\nslot 1\nup\nwait 600" % (at(600, 400), at(800, 400), at(500, 400), at(900, 400)), m)
    check("taps: tap, page down, back and forward from the page's own edges", r.said[:5] == ["turn 1", "tap 1300 500", "page down 700 1000", "back", "forward"], r.said)
    check("taps: two fingers zoom around the page's place", r.said[5:] == ["pinch 700 400 2000 0 0"], r.said[5:])


@test
def bar_and_address():
    m = mac()
    r = run("bar", tap(724, 20) + "dump\nkeys\n" + tap(600, 72) + "keys\ndump\n" + "".join(tap(x, y) for x, y in ((145 * 9 + 90, 730), (145 * 8 + 90, 640))) + "dump\n" + tap(1350, 900), m)
    first = picture(m, fake_mac.drawn(1, 0, 0, "2.0"))
    check("bar: over the page's top rows, the rest stays", rows(r.held[0], 104, HIGH) == rows(first, 104, HIGH) and rows(r.held[0], 0, 104) != rows(first, 0, 104))
    check("bar: the address opens InkOS's keys for a wide page", rows(r.held[1], 528, HIGH) != rows(r.held[0], 528, HIGH) and rows(r.held[1], 104, 340) == rows(first, 104, 340))
    went = [l for l in r.said if l.startswith("go ")]
    check("bar: what he types goes there", len(went) == 1 and len(went[0]) == 5, r.said)


@test
def field():
    """A field at the bottom of the page: the keys come, the view lifts so that he sees it, his letters stand in it."""
    def answer(c, l):
        if l.startswith("tap"): c.line("field 1 text", "caret 0 200 950 40 180 900 28"); return True
        return l.startswith(("type", "key", "blur"))
    m = mac(answer)
    r = run("field", tap(700, 800) + "dump\n" + tap(300, 640) + tap(400, 640) + "wait 300\ndump", m)
    typed = [l for l in r.said if l.startswith("type")]
    check("field: letters go to it", len(typed) == 2, r.said)
    lifts = [k for k in range(300, 600) if rows(r.held[0], 0, 300) == rows(picture(m), k, k + 300)]
    check("field: the view has lifted for it", len(lifts) >= 1, lifts)
    check("field: his letters stand in the picture until the Mac's come", rows(r.held[1], 0, 520) != rows(r.held[0], 0, 520))


@test
def favourites():
    def answer(c, l):
        if l == "look": c.line("state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0", "url start.html", "title Start"), c.frame(0, 0, WIDE, HIGH, b"\xff" * (WIDE // 8 * HIGH)); return True
        return l.startswith("go")
    r = run("favourites", "dump\n" + tap(56 + 334 + 160, 160 + 2 * 302 + 100), mac(answer))
    check("favourites: four in a row, and all of them on the page", [l for l in r.said if l != "turn 1"] == ["go https://www.wikipedia.org"], r.said)
    check("favourites: nothing of the Mac's black page", r.held[0].count(0) < WIDE * HIGH // 4, r.held[0].count(0))


@test
def film_in_full_screen():
    """`side 1`: the Mac's own turned picture, 1072 x 1448, goes to the glass as it comes; `side 0`: the wide page again."""
    turned = side.BITS[1]

    def answer(c, l):
        if not l.startswith("tap"): return False
        if l == "tap 700 500": c.line("side 1"), c.frame(0, 0, HIGH, WIDE, turned, code="raw")
        else: c.line("side 0"), m.show(c)
        return True
    m = mac(answer)
    r = run("film", tap(700, 500) + "wait 500\ndump\ntap 300 900\nwait 1200\ndump", m)
    check("film: the picture as it came", r.px[0] == side.PX[1])
    check("film: a finger on it sends the glass's place, as before", "tap 300 900" in r.said, r.said)
    check("film: then the wide page again", r.held[1] == picture(m) and r.hellos == [SIDEWAYS], r.hellos)


@test
def no_mac():
    """Without the Mac: the saved articles, sideways; Back from the page's left edge leaves."""
    r = run("no mac", "dump\n" + swipe(30, 500, 400, 500, 150) + "wait 500", None)
    check("no mac: the page lies sideways", 0 in rows(r.held[0], 200, 300) and rows(r.held[0], 1000, HIGH).count(0) < 20000)
    check("no mac: Back leaves", r.out[-1:] == ["exit 0"], r.out[-2:])


def main():
    global shots
    names = sys.argv[1:]
    if names[:1] == ["--shots"]:
        shots, names = names[1], names[2:]
        os.makedirs(shots, exist_ok=True)
    for t in TESTS:
        if names and t.__name__ not in names: continue
        try:
            t()
        except Exception:
            import traceback
            check(f"{t.__name__}: ran to its end", False, traceback.format_exc()[-600:])
    print(f"{side.checks} checks, {len(side.fails)} failed (self-written)")
    sys.exit(1 if side.fails else 0)


if __name__ == "__main__":
    main()
