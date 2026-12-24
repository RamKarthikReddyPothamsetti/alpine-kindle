#!/usr/bin/env python3
"""InkOS's Control Panel in Web (web/inkpanel.c, desk/own_panel.h): what each button does, upright and sideways. Self-written, with test_web_side.py's Run.

    apps/build.sh simapp web && python3 apps/web/selftest_panel.py [names...]
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tests")]
import selftest_turned as turned  # noqa: E402
import test_web_side as side  # noqa: E402
from test_web_side import Run, check  # noqa: E402

W, H = 1072, 1448
OPEN = "swipe 900 10 900 250 200\nwait 900\n"
WIFI, DARK, ROTATE, SHOT, CLEAN, SLEEP, RESTART, OFF = range(8)
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def place(i): return 110 + 122 * i, 290
def tap(x, y, ms=600): return f"tap {x} {y}\nwait {ms}\n"
def button(i, ms=600): return tap(*place(i), ms)


def run(name, script, rotate_on=False, m=None):
    r = Run(name, "wait 1500\n" + script, m or turned.mac(), rotate_on=rotate_on)
    r.says = r.err + "\n".join(r.out)
    return r


def rows(px, y0, y1, x0=0, x1=W): return b"".join(px[y * W + x0:y * W + x1] for y in range(y0, y1))


@test
def closes():
    r = run("closes", "dump\n" + OPEN + "dump\n" + tap(536, 1000, 900) + "dump\n" + OPEN + "swipe 500 330 500 90 200\nwait 900\ndump\n")
    page, panel, after, pushed = r.px
    check("closes: only its own place changes", rows(page, 400, H) == rows(panel, 400, H) and rows(page, 0, 60) == rows(panel, 0, 60) and page != panel)
    check("closes: a tap beside it takes it away", after == page)
    check("closes: pushed up it goes, too", pushed == page)
    check("closes: the page got neither finger", not [l for l in r.lines if l.startswith("tap")], r.lines[-3:])


@test
def light_and_wifi():
    r = run("light", OPEN + "dump\n" + tap(300, 176) + "dump\n" + "swipe 300 176 600 176 400\nwait 700\ndump\n" + button(WIFI) + "dump\n")
    a, low, high, off = r.px
    band = lambda p: rows(p, 132, 220)
    check("light: a tap on the line moves the knob, a slide takes it along", len({band(a), band(low), band(high)}) == 3)
    check("light: nothing else moves", rows(low, 230, 372) == rows(high, 230, 372))
    lights = [l for l in r.says.splitlines() if "light" in l and "save" not in l]
    check("light: the Kindle's light went with it", len(lights) >= 3, lights[-4:])
    check("light: Wi-Fi off", "wifi off" in r.says and rows(off, 240, 340, 60, 160) != rows(high, 240, 340, 60, 160))


@test
def questions():
    r = run("questions", OPEN + "dump\n" + button(RESTART) + "dump\n" + tap(300, 160) + "dump\n" + button(OFF) + "dump\n" + tap(830, 180) + "dump\n")
    first, asks, no, off, no2 = r.px[:5]
    check("questions: Restart asks first, in the light's place", rows(asks, 132, 220) != rows(first, 132, 220) and rows(asks, 230, 372) == rows(first, 230, 372))
    check("questions: a tap elsewhere on it is a no, and the panel stays", no == first)
    check("questions: Power off asks in its own words", rows(off, 132, 220) != rows(asks, 132, 220) and no2 == first)
    check("questions: no is an answer, too", r.rc == 0, r.rc)
    p = Run.__new__(Run)  # Yes ends Web: with 11, which is no fault here
    side.check, was = (lambda name, ok, got=None: check("questions: Yes ends Web with the restart's code", got[0] == 11, got)), side.check
    try: p.__init__("yes", "wait 1500\n" + OPEN + button(RESTART) + tap(600, 182), turned.mac())
    finally: side.check = was


@test
def dark_shot_clean():
    r = run("dark", "dump\n" + OPEN + button(DARK, 900) + "dump\n" + button(DARK, 900) + "dump\n" + button(CLEAN, 1200) + "dump\n" + OPEN + button(SHOT, 1600) + "dump\n")
    page, on, off, clean, shot = r.px
    check("dark: the switch turns dark, the panel stays", rows(on, 240, 340, 182, 282) != rows(off, 240, 340, 182, 282))
    check("clean: the panel is gone, the page is there", clean == page)
    check("shot: a picture of the page without the panel", "screenshot" in r.says.lower(), r.says[-300:])


@test
def rotates():
    r = run("rotates", OPEN + button(ROTATE, 1500) + "dump\n")
    asked = [l for l in r.lines if l.startswith("alpine")]
    check("rotates: the page turns at once and the panel goes", asked[-1] == turned.SIDEWAYS, asked)
    x, y = place(ROTATE)
    at = lambda x, y: turned.at(x + (H - W) // 2, y)
    r = run("rotates back", f"dump\nswipe {turned.at(1300, 10)} {turned.at(1300, 250)} 200\nwait 900\ndump\ntap {at(x, y)}\nwait 1500\ndump\n", rotate_on=True)
    asked = [l for l in r.lines if l.startswith("alpine")]
    check("rotates: in the middle of a turned page, and back again", asked[-1] == turned.UPRIGHT, asked)


if __name__ == "__main__":
    side.TESTS[:] = TESTS
    side.main()
