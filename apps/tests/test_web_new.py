#!/usr/bin/env python3
"""Web's bar that hides, the reload sign, the glide, Next and Send, the Favourites (job d13-web, 21 Dec 2026). Self-written: by the author of the code.

    sh apps/build.sh simapp web && python3 apps/tests/test_web_new.py [names...]          where a port may be opened
    python3 apps/tests/test_web_lock.py apps/tests/test_web_new.py [names...]             in a locked place
    ... test_web_new.py --measure      only prints how far a flick travels      --shots DIR      also writes the screens as PNG

Places are real px: the page has the whole screen, so they are the view's too.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "apps", "web"), HERE]
import fake_mac  # noqa: E402
from test_harness import load_pgm, write_png_grey  # noqa: E402

W, H = 1072, 1448
fake_mac.H = H
from fake_mac import FakeMac, drawn  # noqa: E402

SIM = os.path.join(ROOT, "apps", "out", "sim-web")
BAR, STRIP = 104, 40
checks, fails, shots = 0, [], None
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def check(name, ok, got=None):
    global checks
    checks += 1
    if not ok:
        fails.append(name)
        print(f"FAIL {name}" + ("" if got is None else f": got {str(got)[:600]}"), flush=True)
    return ok


class Run:
    def __init__(self, name, script, mac, env=None):
        self.root = tempfile.mkdtemp(prefix="web-new-", dir=os.environ.get("TMPDIR"))
        for d in ("bin", "tmp", "mnt/us/documents", "mnt/us/linux", "run"):
            os.makedirs(os.path.join(self.root, d))
        lines, dumps = [], []
        for line in script.strip().splitlines():
            if line.startswith("dump"):
                dumps.append(os.path.join(self.root, f"{len(dumps)}.pgm"))
                line = "dump " + dumps[-1]
            lines.append(line)
        full = dict(os.environ, SIM_ROOT=self.root, INK_SHELL_DIR=os.path.join(ROOT, "desk", "out"), INK_SHOT_DIR=self.root, INK_WEB_PORT=str(mac.port if mac else 1),
                    **{"INK_LIVE_PORT": "1", "SIM_SOCK_MS": "25", "SIM_TEMP": "32", **(env or {})})
        full.pop("INK_BAR_STAYS", None)
        p = subprocess.Popen([SIM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=full)
        try:
            out, self.err = p.communicate("\n".join(lines) + "\n", timeout=40)
        except subprocess.TimeoutExpired:
            p.kill()
            out, self.err = p.communicate()
        self.out = out.splitlines()
        check(f"{name}: ends well", p.returncode == 0 and "runtime error" not in self.err and "Sanitizer" not in self.err and "outside the screen" not in self.err, (p.returncode, self.err[-500:]))
        self.px = [im[2] if im else b"" for im in map(load_pgm, dumps)]
        for i, d in enumerate(self.px):
            if shots and d: write_png_grey(os.path.join(shots, f"{name.replace(' ', '-')}-{i + 1}.png"), W, H, d)
        self.said = [l for _, l in mac.said if l.split()[0] not in ("alpine", "ahead", "live", "look", "shown", "touch", "drag")] if mac else []
        if mac: mac.stop()
        shutil.rmtree(self.root, ignore_errors=True)   # its own temporary folder

    def refreshes(self): return [dict(f.split("=") for f in l.split()[1:] if "=" in f) for l in self.out if l.startswith("refresh ")]


def page(y=0, number=1):
    """The made-up page, as the screen's dots."""
    bits = drawn(number, y, 0, "2.0")
    n = bin(int.from_bytes(b"\1" + bits, "big"))[3:].encode()
    return n.translate(bytes(0 if c == 49 else 255 for c in range(256)))


def rows(px, a, b): return px[a * W:b * W]
def greys(px): return sum(px.count(v) for v in range(1, 255))


START = ["state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0", "url start.html", "title Start"]


def start_mac(more=None):
    """A Mac that stands on its start page until `go`: its own picture is all black, so that it would be seen."""
    def answer(c, l):
        if more and more(c, l): return True
        word = l.split()[0]
        if word == "alpine": c.line("ok", *START); return True
        if word == "look": c.line(*START); c.frame(0, 0, W, H, b"\xff" * (W // 8 * H)); return True
        return word in ("back", "forward", "tap", "touch", "page", "drag", "swipe")
    return FakeMac(answer)


# ---- 1: the bar ----
@test
def bar():
    r = Run("bar", "wait 1500\ndump\ntap 500 20\nwait 900\ndump\ntap 838 72\nwait 600\ntap 500 39\nwait 900\ndump\ntap 500 20\nwait 700\ntap 500 20\nwait 700\ntap 138 90\nwait 600", FakeMac(
        lambda c, l: l.startswith(("save", "tap", "page"))))
    a, b, c = r.px
    check("bar: hidden by default, the page has every row", a == page())
    check("bar: a tap in the top rows shows it over the page", rows(b, BAR, H) == rows(page(), BAR, H) and rows(b, 0, BAR) != rows(a, 0, BAR) and rows(b, STRIP, BAR).count(0) > 3000)
    check("bar: its buttons work, on their upper half too, and another tap up there hides it: the page's rows are back", c == page())
    check("bar: hidden, its places are the page's again", r.said == ["save", "page up 138 90"], r.said)
    r = Run("bar place", "wait 1500\ndump\ntap 500 59\nwait 900\ndump\ntap 838 60\nwait 600\ntap 900 20\nwait 900\ntap 500 60\nwait 600\ntap 356 20\nwait 600\ntap 715 20\nwait 600\ntap 1000 30\nwait 900\ndump", FakeMac(lambda c, l: l.startswith(("save", "tap", "page"))))
    check("bar: hidden, a tap in the middle third down to row 59 shows it; shown, its strip hides it anywhere", rows(r.px[1], 0, BAR) != rows(r.px[0], 0, BAR) and r.px[2] == r.px[0])
    check("bar: hidden, row 60 and the two outer thirds are the page's", [l.split()[0] for l in r.said] == ["save", "page", "page", "page", "page"], r.said)
    # pulls that begin above row 120 are the shell's (its sheets): no part of this
    r = Run("bar tall drag", "wait 1500\ndump\ndown 500 45\nwait 60\nmove 500 60\nwait 60\nmove 500 85\nwait 200\nup\nwait 900\ndump", FakeMac(lambda c, l: l.startswith("tap")))
    check("bar: a small drag that begins in rows 40 to 59 shows no bar and presses nothing", rows(r.px[1], 0, STRIP) == rows(r.px[0], 0, STRIP) and not r.said, r.said)
    r = Run("bar half", "wait 1500\ntap 500 20\nwait 600\ntap 742 40\nwait 300\ntap 930 103\nwait 600\ntap 838 118\nwait 400", FakeMac(lambda c, l: l.startswith(("go", "zoom", "save"))))
    check("bar: buttons from row 40 to 16 px below the bar", [l.split()[0] for l in r.said] == ["go", "zoom", "save"], r.said)


@test
def standing():
    """`still T B`: a player on top of the page, or all that is outside a list in it, does not go along with the finger."""
    def answer(c, l):
        if l.startswith("look"): c.line("still 600 200")
        return l.startswith("drag")   # says nothing while the finger moves: this page would move whole, the player too
    r = Run("standing", "wait 1500\ndump\ndown 500 1100\nwait 40\n" + "".join(f"move 500 {1100 - 30 * i}\nwait 40\n" for i in range(1, 11)) + "wait 700\ndump\nup\nwait 900", FakeMac(answer))
    a, b = r.px[:2]
    check("standing: the rows above and below stay", rows(a, 0, 600) == rows(b, 0, 600) and rows(a, H - 200, H) == rows(b, H - 200, H))
    check("standing: the rows between go along", rows(a, 600, H - 200) != rows(b, 600, H - 200))
    def menu(c, l):
        if l.startswith("look"): c.line("still 0 0 160 96")
        return l.startswith("drag")
    r = Run("standing beside", "wait 1500\ndump\ndown 500 1100\nwait 40\n" + "".join(f"move 500 {1100 - 30 * i}\nwait 40\n" for i in range(1, 11)) + "wait 700\ndump\nup\nwait 900", FakeMac(menu))
    a, b = r.px[:2]
    part = lambda p, x0, x1: b"".join(p[y * W + x0:y * W + x1] for y in range(60, H - 10))
    check("standing: a menu at the left and one at the right stay", part(a, 0, 160) == part(b, 0, 160) and part(a, W - 96, W) == part(b, W - 96, W))
    check("standing: the page between them goes along", part(a, 160, W - 96) != part(b, 160, W - 96))
    def button(c, l):
        if l.startswith("look"): c.line("floats 800 1000 160 160 0 1300 400 100")
        return l.startswith("drag")
    r = Run("floating", "wait 1500\ndump\ndown 500 900\nwait 40\n" + "".join(f"move 500 {900 - 30 * i}\nwait 40\n" for i in range(1, 11)) + "wait 700\ndump\nup\nwait 900", FakeMac(button))
    a, b = r.px[:2]
    box = lambda p, x, y, w, h: b"".join(p[r * W + x:r * W + x + w] for r in range(y, y + h))
    check("floating: a button and a bar with the page beside it stay", box(a, 800, 1000, 160, 160) == box(b, 800, 1000, 160, 160) and box(a, 0, 1300, 400, 100) == box(b, 0, 1300, 400, 100))
    check("floating: the page beside and above them goes along", box(a, 0, 1000, 800, 160) != box(b, 0, 1000, 800, 160) and box(a, 400, 1300, 600, 100) != box(b, 400, 1300, 600, 100))


@test
def film_stays():
    """A film on the rows that stand still: its last picture stays over a swipe (the page's own picture is something else there), until the film goes on or ends."""
    import socket
    import struct
    import threading
    if socket.socket.__module__ != "socket":
        print("film stays: left out, test_web_lock.py has no line for a film: run test_web_new.py itself", flush=True)
        return
    ear, views = socket.create_server(("127.0.0.1", 0)), []

    def film():   # live.py: one black picture for the first box, nothing for the next ones
        try:
            c, _ = ear.accept()
            for l in c.makefile("rb"):
                if not l.startswith(b"view 0 96"): continue
                views.append(l)
                if len(views) > 1: continue
                c.sendall(b"M" + struct.pack("<I", 20) + struct.pack("<BBBBHHHHHHI", 1, 4, 1, 0, 0, 96, 1072, 604, 2100, 0, 60000))
                for k in range(4): c.sendall(b"F" + struct.pack("<I", 8 + 20234) + struct.pack("<BBHI", 1, k, 0, 5 + 47 * k) + b"\xff" * 20234)
        except OSError: pass
    threading.Thread(target=film, daemon=True).start()

    def answer(c, l):
        if l.startswith("look"): c.line("still 702 0", "live 0 96 1072 604")
        if l.startswith("tap"): c.line("live 0 0 0 0"); c.frame(0, 0, W, H, drawn(1, 0, 0, "2.0")); return True
        return False
    r = Run("film stays", "wait 4000\ndump\nswipe 500 1200 500 900 400\nwait 3000\ndump\nswipe 500 900 500 1300 400\nwait 3000\ndump\n" + "swipe 500 1250 500 950 150\nwait 150\n" * 2 + "wait 300\n" + "dump\nwait 200\n" * 8 + "tap 500 1100\nwait 1500\ndump", FakeMac(answer), env={"INK_LIVE_PORT": str(ear.getsockname()[1])})
    ear.close()
    black = bytes(W * 604)
    check("film stays: it was there", rows(r.px[0], 96, 700) == black)
    check("film stays: after a swipe its last picture is still there, and the page below has gone on", rows(r.px[1], 96, 700) == black and rows(r.px[1], 710, H) != rows(r.px[0], 710, H))
    check("film stays: after a swipe back too", rows(r.px[2], 96, 700) == black)
    check("film stays: it asks for the film at the same place again, also after the swipe back", len(views) > 2 and len(set(views)) == 1, views)
    check("film stays: over two quick swipes that glide too, at each moment until the page rests", [rows(p, 96, 700) == black for p in r.px[3:11]] == [True] * 8, [rows(p, 96, 700) == black for p in r.px[3:11]])
    check("film stays: it ends: the page is there again", rows(r.px[11], 96, 700) == rows(page(), 96, 700))


@test
def bar_moves():
    """The page moves under the bar, a drag never paints over it, and Back from the left edge works up there too."""
    r = Run("bar drag", "wait 1500\ntap 500 20\nwait 600\ndump\ndown 500 1000\nwait 40\n" + "".join(f"move 500 {1000 - 30 * i}\nwait 40\n" for i in range(1, 11)) + "wait 700\ndump\nup\nwait 900\ndump\ntap 500 20\nwait 700\ndump", FakeMac())
    a, b, c, d = r.px
    check("bar drag: the bar stands still", rows(a, 0, BAR) == rows(b, 0, BAR) == rows(c, 0, BAR))
    check("bar drag: the page goes along under it", rows(b, BAR, H) == rows(c, BAR, H) == rows(page(450), BAR, H))
    check("bar drag: hidden again, the rows of the place where the page is", d == page(450))
    r = Run("bar back", "wait 1500\nswipe 30 20 500 25 150\nwait 700", FakeMac(lambda c, l: l == "back"))
    check("bar back: a swipe from the left edge in the top rows is Back", r.said == ["back"], r.said)


@test
def bar_elsewhere():
    """The offline page (there the shell's bar stands: our rows begin at 40), and a field of the page that would lie under our bar."""
    r = Run("bar offline", "wait 500\ndump\ntap 500 60\nwait 500\ndump\ntap 500 60\nwait 500\ndump\ntap 80 190\nwait 500\ndump", None)
    a, b, c = r.px[:3]
    check("bar offline: hidden there too, comes and goes", a == c and rows(a, 0, 40 + STRIP) != rows(b, 0, 40 + STRIP) and rows(a, 40 + BAR, H) == rows(b, 40 + BAR, H))
    check("bar offline: the page's own arrow leaves", r.out[-1] == "exit 0", r.out[-2:])
    def field(c, l):
        if l.startswith("tap"): c.line("caret 0 100 60 40 90 900 36", "field 1 text")
        return l.startswith(("tap", "type"))
    r = Run("bar field", "wait 1500\ndump\ntap 500 20\nwait 500\ntap 500 700\nwait 1200\ndump", FakeMac(field))
    check("bar field: he types where the bar was: it goes", rows(r.px[1], 0, 400) == rows(r.px[0], 0, 400))


# ---- 2: the reload sign ----
def reload_mac(place=True):
    """`go` or a pull: loads for a while; the new page comes with taps by hand of the script's `tap 900 900`: its lines are the test's clock."""
    box = {"v": 1}

    def answer(c, l):
        word = l.split()[0]
        def show(number, at=None): c.frame(0, 0, W, H, drawn(number, 0, 0, "2.0"), at=at, place=b"place %d 0 5792 0 0\n" % box["v"] if place else b"")
        if word == "look": c.line("url https://example.com/a", "title A"); show(1); return True
        if word == "alpine": c.line("ok", "state back=1 forward=0 reader=0 canread=1 zoom=2.0 loading=0"); return True
        if word == "go": c.line("state back=1 forward=0 reader=0 canread=1 zoom=2.0 loading=1"); return True
        if word == "swipe": show(1, "end"); c.line("state back=1 forward=0 reader=0 canread=1 zoom=2.0 loading=1"); return True
        if word == "drag": c.line("at 0 0"); return True
        if word == "tap":
            if l == "tap 900 900": box["v"] += 1; show(2)                                    # the new picture
            if l == "tap 900 800": c.line("state back=1 forward=0 reader=0 canread=1 zoom=2.0 loading=0")   # the loading ends
            if l == "tap 900 700": c.frame(400, 600, 80, 40, b"\xff" * 400)                  # something else on the old page changes
            return True
        return word == "touch"
    return FakeMac(answer, ahead=place)


SIGN = lambda px, top: [px[y * W + x] for y in range(top + 24, top + 120) for x in range(488, 584) if (x - 535.5) ** 2 + (y - top - 71.5) ** 2 < 47 ** 2]  # its disc


@test
def reload_sign():
    pull = "down 500 300\nwait 40\n" + "".join(f"move 500 {300 + 70 * i}\nwait 40\n" for i in range(1, 11)) + "wait 400\nup\n"
    for name, do, top in (("button", "tap 500 20\nwait 600\ntap 742 72\n", BAR), ("pull", pull, 0)):
        r = Run("reload " + name, f"wait 1500\n{do}wait 800\ndump\ntap 900 700\nwait 900\ndump\ntap 900 900\nwait 900\ndump", reload_mac())
        a, b, c = r.px
        s = SIGN(a, top)
        check(f"reload {name}: a grey sign at the top, in the middle", s.count(0xAA) > 900 and greys(a) - s.count(0xAA) < 20 and a.count(0xAA) == greys(a) and not s.count(0), (s.count(0xAA), greys(a), s.count(0)))
        check(f"reload {name}: it stays while something else changes", SIGN(b, top).count(0xAA) == s.count(0xAA) and b[620 * W + 440] == 0)
        check(f"reload {name}: gone with the new picture", rows(c, top, H) == rows(page(0, 2), top, H), greys(c))
        grey = [f for f in r.refreshes() if f["wf"] == "GC16" and f["left"] == "488"]
        check(f"reload {name}: a refresh of its box only, no flash", grey and all(f["right"] == "583" and f["full"] == "0" and int(f["bottom"]) - int(f["top"]) == 95 for f in grey), grey)
        check(f"reload {name}: no flash of the page", not [f for f in r.refreshes() if f["full"] == "1"])
    r = Run("reload same", "wait 1500\ntap 500 20\nwait 600\ntap 742 72\nwait 900\ntap 900 800\nwait 800\ndump\nwait 1500\ndump", reload_mac(False))
    check("reload same: a page that looks the same: the sign goes soon after the loading", greys(r.px[0]) > 700 and rows(r.px[1], BAR, H) == rows(page(), BAR, H), [greys(p) for p in r.px])
    r = Run("reload silent", "wait 1500\ntap 500 20\nwait 600\ntap 742 72\nwait 13000\ndump\nwait 4000\ndump", reload_mac())
    check("reload silent: never for ever", greys(r.px[0]) > 700 and not greys(r.px[1]), [greys(p) for p in r.px])


# ---- 3: the glide ----
def flick(px, ms, y=1200, steps=8): return f"down 500 {y}\n" + "".join(f"wait {ms // steps}\nmove 500 {y - px * i // steps}\n" for i in range(1, steps + 1)) + "up\n"


def ways(r):
    """Of each swipe in the log: pictures a second, white rows after the lift, when the finger lifted, [(place, ms)]."""
    got = re.findall(r"web: swipe, \d+ pictures, ([\d.]+) a second, white rows \d+ and (\d+), finger to picture \d+ ms at most, lift at (-?\d+)(?: \([^)]*\))?:((?: -?\d+@\d+)+)", r.err)
    return [(float(a), int(b), int(c), [tuple(map(int, s.split("@"))) for s in d.split()]) for a, b, c, d in got]


def travel(px, ms, mac=None, env=None, more="wait 5000", steps=8):
    """A flick of the finger: (dots after the lift, ms after the lift, pictures after the lift, pictures a second, white rows, the run, the Mac)."""
    mac = mac or FakeMac(ahead=True)
    r = Run(f"flick {px} in {ms}", "wait 1500\n" + flick(px, ms, steps=steps) + more + "\ndump", mac, env)
    got = ways(r)
    if not check(f"flick {px} px in {ms} ms: one swipe in the log", len(got) == 1, r.err[-400:]): return 0, 0, [], 0, 0, r, mac
    rate, white, up, at = got[0]
    after = [(abs(b[0] - a[0]), b[1] - a[1]) for a, b in zip(at, at[1:]) if a[1] >= up]
    return -at[-1][0] - px * 3 // 2, at[-1][1] - up, after, rate, white, r, mac


def measure():
    print("finger            page at the lift   travels after the lift         for       pictures")
    for px, ms in ((100, 160), (160, 160), (200, 160), (300, 160), (400, 120), (600, 120)):
        far, t, after, rate, white, r, mac = travel(px, ms)
        print(f"{px:4} px in {ms} ms   {1.5 * px / ms:5.2f} px/ms      {far:5} px = {far / H:4.2f} screens   {t / 1000:4.1f} s     {len(after):2}, {rate} a second, {white} white rows")


@test
def glide():
    for px, ms in ((200, 160), (300, 160), (600, 120)):
        far, t, after, rate, white, r, mac = travel(px, ms)
        tag = f"glide {px} px in {ms} ms"
        check(f"{tag}: a third of a screen to one", .3 * H <= far <= 1.3 * H, (far, far / H))
        check(f"{tag}: long enough to be seen, not floaty (his, 21 Dec 2026)", 300 <= t <= 1150, t)
        check(f"{tag}: no white row, and it ends where the Mac is", white == 0 and r.px and r.px[0] == page(mac.here.y) and mac.here.y == far + px * 3 // 2, (white, mac.here.y, far))
        speed = [d / m for d, m in after if m]
        check(f"{tag}: slower and slower", len(speed) >= 4 and all(b <= a * 1.1 + .02 for a, b in zip(speed, speed[1:])), after)
        check(f"{tag}: begins as quick as the finger", speed and speed[0] > .55 * min(1.5 * px / ms, 4 * H / 1000), speed[:2])
        gaps = [m for _, m in after[:-1]]
        check(f"{tag}: today's rhythm, about 7 whole pictures a second", 6 <= rate <= 8.2 and min(gaps) >= 125, (rate, gaps))
        full = [f for f in r.refreshes() if f["full"] == "1" or f["wf"] == "GC16" and f["left"] == "0"]
        check(f"{tag}: no flash", len(full) <= 1, full)   # the one when the app opens
    *_, mac = travel(120, 1600, steps=16)
    check("glide: a slow finger: the page stays where he let go", mac.here.y == 180, mac.here.y)


@test
def glide_stops():
    mac = FakeMac(ahead=True)
    r = Run("glide tap", "wait 1500\n" + flick(300, 160) + "wait 250\ndown 500 700\nwait 60\nup\nwait 60\ndump\nwait 2500\ndump\ntap 500 700\nwait 500", mac)
    check("glide tap: a tap stops it at once and is no tap on the page", r.px[0] == r.px[1] == page(mac.back[-1].y if mac.back else -1) and [l.split()[0] for l in r.said] == ["swipe", "tap"], r.said)
    check("glide tap: before its end", mac.back and 450 < mac.back[-1].y < 1900, mac.back and mac.back[-1].y)
    mac = FakeMac(ahead=True)
    r = Run("glide top tap", "wait 1500\n" + flick(300, 160) + "wait 250\ntap 500 20\nwait 2500\ndump", mac)
    check("glide top tap: stops it too, and does not show the bar", r.px[0] == page(mac.here.y) and 450 < mac.here.y < 1900, mac.here.y)


@test
def glide_late_answer():
    """Chrome may say its old place right after a scroll. That is not the page's end."""
    lied = []

    def lies(c, l):
        if not l.startswith("drag") or lied or int(l.split()[3]) > -700: return False
        lied.append(l)
        m = c.mac
        c.frame(0, 0, W, H, m.here.picture("2.0"), at=m.held - m.here.y)   # where it still is
        return True
    far, *_ , mac = travel(300, 160, FakeMac(lies))
    check("glide late answer: an answer with the old place does not cut the run short", lied and far > .5 * H, (lied, far))
    mac = FakeMac()
    mac.here.y = 3 * H - 700
    far, *_, r, mac = travel(300, 160, mac)
    check("glide late answer: the page's true end does", mac.here.y == 3 * H and r.px[0] == page(3 * H) and far <= 260, (far, mac.here.y))


# ---- 4: Next and Send ----
@test
def next_and_send():
    calm = lambda c, l: l in ("forward", "share")
    r = Run("next", "wait 1500\nswipe 1040 700 440 705 150\nwait 600\ntap 500 20\nwait 500\ntap 138 72\nwait 500", FakeMac(lambda c, l: l.startswith("alpine") and c.line("ok", "state back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0", "url https://e.org") or calm(c, l) or l == "look" and c.line("title x")))
    check("next: web_forward() is Forward in the history, from the swipe and from the button", r.said == ["forward", "forward"], r.said)
    r = Run("send", "wait 1500\ntap 500 20\nwait 500\ntap 1024 72\nwait 500", FakeMac(calm))
    check("send: web_send_to_mac() is To Mac", r.said == ["share"], r.said)
    code = open(os.path.join(ROOT, "apps", "web", "web.c")).read()
    check("next and send: each is said in one place only", code.count('"forward\\n"') == 1 and code.count('"share\\n"') == 1)


# ---- 5: the favourites ----
FAVS = ["Google", "X", "Nalanda", "AUGSD", "SSMS", "StudyDeck", "claude.dev", "Claude Code docs", "YouTube", "Wikipedia"]
URLS = ["https://www.google.com", "https://x.com", "https://nalanda.bits-pilani.ac.in/my", "https://academic.bits-pilani.ac.in", "https://www.ssms-pilani.in", "https://studydeck.bits-sutechteam.org",
        "https://claude.dev", "https://code.claude.com/docs/en/overview", "https://www.youtube.com", "https://www.wikipedia.org"]
cell = lambda i: (56 + i % 3 * 320, 160 + i // 3 * 302)


@test
def favourites():
    table = re.findall(r'^    \{"([^"]+)", "([^"]+)", (fav_\w+)\}', open(os.path.join(ROOT, "apps", "web", "favs.h")).read(), re.M)
    check("favourites: ten in one table, in his order", [t[0] for t in table] == FAVS and [t[1] for t in table] == URLS and len({t[2] for t in table}) == 10, table)
    script = "wait 1500\ndump\n" + "".join(f"tap {cell(i)[0] + 160} {cell(i)[1] + 130}\nwait 300\n" for i in range(10)) + "wait 1500\ndump\nswipe 500 1000 500 500 150\nwait 900\ndump\ndown 210 270\nwait 120\ndump\nwait 100\nup"
    r = Run("favourites", script, start_mac(lambda c, l: l.startswith("go")))
    a, b, c, d = r.px
    check("favourites: each icon opens its address", r.said[:10] == ["go " + u for u in URLS], r.said)
    check("favourites: drawn here, not the Mac's page; black and white only", a.count(0) < W * H // 4 and not greys(a), (a.count(0), greys(a)))
    ink = [sum(a[y * W + x] == 0 for y in range(cell(i)[1] + 20, cell(i)[1] + 188) for x in range(cell(i)[0] + 76, cell(i)[0] + 244)) for i in range(10)]
    check("favourites: every icon has ink, no two are the same", min(ink) > 1500 and len(set(ink)) == 10, ink)
    words = [sum(a[y * W + x] == 0 for y in range(cell(i)[1] + 195, cell(i)[1] + 250) for x in range(cell(i)[0], cell(i)[0] + 320)) for i in range(10)]
    check("favourites: a name under each", min(words) > 500, words)
    check("favourites: it stands still under a swipe", a == b == c and len(r.said) == 11 and r.said[10].startswith("go"), r.said[10:])
    check("favourites: the icon under the finger is black within 120 ms (45 of them the shell waits for a second finger)", d.count(0) > a.count(0) + 60000)


@test
def favourites_leave():
    """To a page and back: all of the screen changes, also when the Mac sends only the box that differs from its own start page."""
    def more(c, l):
        if l.startswith("go"): c.line("url https://x.com/", "title X"); c.frame(400, 600, 80, 40, b"\0" * 400); return True
        if l == "back": c.line(*START); c.frame(400, 600, 80, 40, b"\xff" * 400); return True
    r = Run("favourites leave", "wait 1500\ndump\ntap 530 300\nwait 1500\ndump\nswipe 30 700 600 700 150\nwait 1500\ndump", start_mac(more))
    a, b, c = r.px
    check("favourites leave: the Mac's page, all of it", b.count(0) == W * H - 3200, b.count(0))
    check("favourites leave: and the favourites again", c == a and r.said == ["go https://x.com", "back"], r.said)


def main():
    global shots
    names = sys.argv[1:]
    if names[:1] == ["--measure"]:
        global H
        if names[1:]: H = fake_mac.H = int(names[1])   # --measure 1384: the view of the code before this job (test_web_lock.py --sim)
        measure(); return
    if names[:1] == ["--shots"]: shots = names[1]; names = names[2:]; os.makedirs(shots, exist_ok=True)
    for t in TESTS:
        if names and t.__name__ not in names: continue
        try: t()
        except Exception:
            import traceback
            check(f"{t.__name__}: ran to its end", False, traceback.format_exc()[-600:])
    print(f"{checks} checks, {len(fails)} failed (self-written)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
