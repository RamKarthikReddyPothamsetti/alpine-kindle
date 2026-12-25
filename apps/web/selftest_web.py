#!/usr/bin/env python3
"""Self-tests of apps/web/web.c (companion/SPEC.md sections 2 and 4; keys: apps/SPEC-keys.md). Written by web.c's author, so they
are no independent check of the contract.

    apps/build.sh simapp web && python3 apps/web/selftest_web.py [-j N] [--shots DIR] [names...]

Each test starts out/sim-web against its own fake Mac (fake_mac.py, 127.0.0.1) and its own SIM_ROOT. Places in scripts are real px;
places in the protocol are view px (real y - 40). --shots DIR also writes the dumped screens as PNG.
Prints the failures, then "N checks, M failed (self-written)".
"""
import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
sys.path[:0] = [HERE, os.path.join(APPS, "tests")]
import fake_mac  # noqa: E402
fake_mac.H = 1408  # INK_BAR_STAYS: the view reaches from the shell's margin to the glass's end; our bar lies over it
from fake_mac import FakeMac, H, Page, W, box, drawn, pack  # noqa: E402
from test_harness import load_pgm, write_png_grey  # noqa: E402

SIM = os.path.join(APPS, "out", "sim-web")
BAR, SW, SH = 40, 1072, 1448
WHOLE = "refresh top=40 bottom=1447 left=0 right=1071 wf=A2 full=0"
FLASH_VIEW = "refresh top=40 bottom=1447 left=0 right=1071 wf=GC16 full=1"
FLASH_APP = "refresh top=40 bottom=1447 left=0 right=1071 wf=GC16 full=1"
FLASH_ALL = "refresh top=0 bottom=1447 left=0 right=1071 wf=GC16 full=1"
CALM_APP = "refresh top=40 bottom=1447 left=0 right=1071 wf=GC16 full=0"
LAST = "tmp/web.last"
checks, fails, lock, args = 0, [], threading.Lock(), None
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def check(name, ok, want=None, got=None):
    global checks
    with lock:
        checks += 1
        if not ok:
            fails.append(name)
            print(f"FAIL {name}" + ("" if want is None and got is None else f": expected {want!r}; got {got!r}"), flush=True)
    return ok


def same(name, got, want):
    return check(name, got == want, want, got)


class Run:
    """One run of the app. files: {path in SIM_ROOT: bytes}. root: an old root to go on with."""
    def __init__(self, name, script, mac=None, files=None, code=0, root=None, env=None, port=None, args_=()):
        self.name, self.own = name, root is None
        self.root = root or tempfile.mkdtemp(prefix="sim-web-")
        for d in ("bin", "tmp", "mnt/us/documents", "mnt/us/linux", "run"):
            os.makedirs(os.path.join(self.root, d), exist_ok=True)
        for p, data in (files or {}).items():
            os.makedirs(os.path.dirname(os.path.join(self.root, p)), exist_ok=True)
            with open(os.path.join(self.root, p), "wb") as f:
                f.write(data)
            if p.startswith(("bin/", "root/apps/")):
                os.chmod(os.path.join(self.root, p), 0o755)
        self.mac, n = mac, 0
        dumps = []
        lines = []
        for l in script.strip().splitlines():
            if l.strip() == "dump":
                n += 1
                dumps.append(os.path.join(self.root, f"dump{n}.pgm"))
                l = "dump " + dumps[-1]
            lines.append(l)
        full = dict(os.environ, SIM_ROOT=self.root, INK_BAR_STAYS="1", INK_SHELL_DIR=os.path.join(ROOT, "desk", "out"), INK_SHOT_DIR=self.root,
                    INK_WEB_PORT=str(port or (mac.port if mac else free_port())), **dict({"SIM_SOCK_MS": "40", "SIM_TEMP": "32"}, **(env or {})))
        try:
            p = subprocess.run([SIM, *args_], input="\n".join(lines) + "\n", capture_output=True, text=True, env=full, timeout=60)
            self.out, self.err, self.code = p.stdout.splitlines(), p.stderr, p.returncode
        except subprocess.TimeoutExpired as e:
            self.out, self.err, self.code = (e.stdout or b"").decode().splitlines(), "TIMEOUT", None
        check(f"{name}: ends with {code}", self.code in (code if isinstance(code, tuple) else (code,)), code, (self.code, self.err[-600:]))
        check(f"{name}: no sanitizer report", "Sanitizer" not in self.err and "runtime error" not in self.err, None, self.err[-1500:])
        check(f"{name}: every refresh on the screen", "outside the screen" not in self.err)
        self.shots = [load_pgm(d) for d in dumps]
        if args and args.shots:
            for i, im in enumerate(self.shots):
                if im:
                    write_png_grey(os.path.join(args.shots, f"{name.replace(' ', '-').replace('/', '-')}-{i + 1}.png"), *im)

    def refreshes(self, *starts):
        """The refresh lines, without wait=; only those that start with one of starts, if any are given."""
        got = [l.rsplit(" wait=", 1)[0] for l in self.out if l.startswith("refresh ")]
        return [l for l in got if l in starts] if starts else got

    def view(self, i, y0=0, y1=H):
        """The view's rows of dump i, packed as a frame."""
        im = self.shots[i]
        if not im:
            return b""
        px = im[2][(BAR + y0) * SW:(BAR + y1) * SW]
        bits = px.translate(bytes(1 if v == 0 else 0 for v in range(256)))
        n = int(bits.translate(bytes([48, 49]) + bytes(254)), 2) if bits else 0
        return n.to_bytes(len(bits) // 8, "big")

    def rows(self, i, top, bottom):
        return self.shots[i][2][top * SW:(bottom + 1) * SW] if self.shots[i] else b""

    def done(self):
        if self.mac:
            self.mac.stop()
        if self.own:
            shutil.rmtree(self.root, ignore_errors=True)


def free_port():
    """A port where nobody listens: the app is refused."""
    import socket
    s = socket.create_server(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


KEYS = {}


def learn_keys():
    """Where the keys are, on both layers, from the stand-in's own "keys" line."""
    mac = FakeMac(lambda c, l: l.startswith("tap") and c.line("field 1 text"))
    r = Run("keys", "wait 900\ntap 500 500\nwait 900\nkeys\ntap 110 1266\nwait 900\nkeys", mac)
    layer = 0
    for l in r.out:
        if l == "keys end":
            layer += 1
        m = re.match(r"key (\S+) (\d+) (\d+) (\d+) (\d+)$", l)
        if m:
            KEYS.setdefault(layer, {})[m[1]] = tuple(map(int, m.groups()[1:]))
    check("keys: both layers known", len(KEYS.get(0, {})) == 41 and len(KEYS.get(1, {})) == 30 and {"del", "space", "?123", "a"} <= set(KEYS[0]), None,
          {k: len(v) for k, v in KEYS.items()})
    r.done()


def row_top():
    """The first row of the keyboard: the quick row lies 10 px below it."""
    return min(t for _, t, _, _ in KEYS[0].values()) - 10


def line_rows():
    return row_top() - 96 + 14, row_top() - 96 + 83


def mid(key, layer=0):
    l, t, r, b = KEYS[layer]["return" if key == "go" else key]
    return (l + r) // 2, (t + b) // 2


def tap_key(key, layer=0):
    return "tap %d %d\nwait 40\n" % mid(key, layer)


def slide(dx, dy):
    """A finger on the space bar: one place dx, dy from its landing, then the lift."""
    x, y = mid("space")
    return f"down {x} {y}\nwait 20\nmove {x + dx} {y + dy}\nwait 40\nup\nwait 60\n"


def type_text(s):
    out = ""
    for c in s:
        if c == " ":
            out += tap_key("space")
        elif c in KEYS[0]:
            out += tap_key(c)
        else:
            out += tap_key("?123") + tap_key(c, 1) + tap_key("?123")  # "abc" is in the same place
    return out


TOOL = {n: i * 1072 // 7 + 76 for i, n in enumerate(("back", "forward", "address", "save", "zoom", "clean", "tomac"))}


def tool(name):
    return f"tap {TOOL[name]} 1416\n"


BUTTON = "tap 300 110\n"  # the address in our bar
ADDRESS = "tap 500 60\nwait 300\n" + BUTTON


def field_mac(kind="text", more=None):
    """tap 500 460 (real 500 500) focuses a field of this kind."""
    def answer(c, l):
        if more and more(c, l):
            return True
        if l == "tap 500 460":
            c.line(f"field 1 {kind}")
            return True
        if l == "blur":
            c.line("field 0")
            return True
        return l.startswith("tap") or l.startswith("key") or l.startswith("type")
    return FakeMac(answer)


OPEN_FIELD = "wait 900\ntap 500 500\nwait 2900\n"


# ---- pictures ---------------------------------------------------------------------------------------------------


@test
def pictures():
    rnd = random.Random(1)
    a = bytes(rnd.getrandbits(8) for _ in range(W // 8 * H))
    b = bytes(rnd.getrandbits(8) for _ in range(12 * 50))
    steps = iter([(0, 0, W, H, a, "raw"), (96, 200, 96, 50, b, "pb"), (0, 0, W, H, box(W, H, 0xFF), "pb"), (W - 8, H - 1, 8, 1, b"\xa5", "raw")])

    def answer(c, l):
        if l == "look" or l.startswith("tap"):
            c.frame(*next(steps))
            return True
        return l.startswith("page")
    mac = FakeMac(answer)
    r = Run("pictures", "wait 1500\ndump\ntap 500 500\nwait 500\ndump\ntap 500 500\nwait 500\ntap 500 500\nwait 500\ndump", mac)
    same("pictures: hello first, then look", [l for _, l in mac.said][:4], ["alpine 1 web 1072 1408", "ahead 2", "live 1", "look"])
    same("pictures: shown in order", [l for _, l in mac.said if l.startswith("shown")], ["shown 1", "shown 2", "shown 3", "shown 4"])
    check("pictures: raw, every dot", r.view(0) == a)
    want = bytearray(a)
    for y in range(50):
        want[(200 + y) * 134 + 12:(200 + y) * 134 + 24] = b[y * 12:y * 12 + 12]
    check("pictures: a box in PackBits, every dot", r.view(1) == bytes(want))
    want = bytearray(b"\xff" * (134 * H))
    want[-1] = 0xA5
    check("pictures: the last eight dots", r.view(2) == bytes(want))
    same("pictures: only the box that changed, A2", [l for l in r.refreshes() if "A2" in l and "top=1384" not in l and "top=0" not in l],
         [WHOLE, "refresh top=240 bottom=289 left=96 right=191 wf=A2 full=0", WHOLE, "refresh top=1447 bottom=1447 left=1064 right=1071 wf=A2 full=0"])
    r.done()


@test
def flashes():
    """After 12 pictures of the whole view the first one of another page flashes, and none within a page; Clean starts the count again."""
    count, pages = [0], [()]

    def answer(c, l):
        if l == "look" or l.startswith("tap"):
            count[0] += 1
            if count[0] in pages[0]:
                c.line(f"url https://example.com/{count[0]}")
            if count[0] == 5:
                c.frame(0, 0, 8, 8, box(8, 8, 0xFF))
            else:
                c.frame(0, 0, W, H, box(W, H, 0x55 if count[0] % 2 else 0xAA))
            return True
    pages[0] = (3, 8, 18, 22)
    mac = FakeMac(answer)
    r = Run("flashes", "wait 1500\n" + "tap 500 500\nwait 1000\n" * 25, mac, env={"SIM_SOCK_MS": "120"})
    got = r.refreshes(WHOLE, FLASH_VIEW)
    same("flashes: only the 18th, the first new page after 12", [i + 1 for i, l in enumerate(got) if l == FLASH_VIEW], [17])  # the fifth is a box
    r.done()
    count[0], pages[0] = 10, range(99)
    mac = FakeMac(answer)
    r = Run("clean", "wait 1500\n" + "tap 500 500\nwait 1000\n" * 5 + tool("clean") + "wait 1000\n" + "tap 500 500\nwait 1000\n" * 12, mac, env={"SIM_SOCK_MS": "120"})
    got = r.refreshes(WHOLE, FLASH_VIEW, FLASH_ALL)
    same("clean: one full flash of the whole screen", got.count(FLASH_ALL), 1)
    same("clean: the count starts again", got.index(FLASH_VIEW) - got.index(FLASH_ALL) if FLASH_VIEW in got else None, 12)
    check("clean: says nothing to the Mac", mac.lines() == ["tap 500 460"] * 17, None, mac.lines())
    r.done()


@test
def calm():
    """No black flash between swipes (his word on X, 20 Dec 2026): a `clean` waits until he has rested for 3 s, and is dropped when the page moves on; an address
    that a list changes on the way is no new page; what a film leaves is finished without a flash."""
    box_ = "refresh top=240 bottom=399 left=96 right=415 wf=GC16 full=1"

    def answer(c, l):   # as the real Mac: a swipe ends a film, and its `clean` comes with the pictures of that swipe, or after them
        if l.startswith("drag"):
            c.line("clean 96 200 320 160")
        if l.startswith("swipe"):
            c.mac.page_answer(c, l)
            c.line("clean 96 200 320 160")
            return True
    r = Run("calm", "wait 1500\n" + "swipe 500 900 500 700 400\nwait 1800\n" * 6 + "wait 4000", FakeMac(answer))
    got = r.refreshes()
    same("calm: six swipes, one flash, of just the box", [l for l in got if "full=1" in l], [box_])
    check("calm: it comes last, once he rests", box_ in got and not [l for l in got[got.index(box_):] if "A2" in l], None, got[-5:])
    r.done()
    r = Run("calm, short rests", "wait 1500\n" + "swipe 500 900 500 700 400\nwait 1800\n" * 6, FakeMac(answer))
    same("calm: none while he goes on", [l for l in r.refreshes() if "full=1" in l], [])
    r.done()
    mac = FakeMac(lambda c, l: c.line("clean 96 200 320 160") and False if l == "shown 1" else False)
    r = Run("calm, untouched", "wait 2000", mac)
    same("calm: a picture that rests by itself, no finger: at once", r.refreshes().count(box_), 1)
    r.done()
    n = [0]

    def moves(c, l):   # the list changes the address with every swipe
        if l.startswith("swipe"):
            n[0] += 1
            c.line(f"url https://example.com/home?at={n[0]}")
    r = Run("calm, the address", "wait 1500\n" + "swipe 500 900 500 700 400\nwait 900\nswipe 500 700 500 900 400\nwait 900\n" * 10 + "wait 2000\ntap 500 500\nwait 1500", FakeMac(moves))
    got = r.refreshes()
    same("calm: an address that changes while he swipes flashes nothing; the page that a tap opens does", [i >= len(got) - 3 for i, l in enumerate(got) if l == FLASH_VIEW], [True])
    r.done()
    import socket
    import struct
    ear = socket.create_server(("127.0.0.1", 0))

    def film():   # live.py: for the box it is asked for, one black picture
        try:
            c, _ = ear.accept()
            f = c.makefile("rb")
            for l in f:
                if l.startswith(b"view 32 200"):
                    c.sendall(b"M" + struct.pack("<I", 20) + struct.pack("<BBBBHHHHHHI", 1, 4, 1, 0, 32, 200, 640, 360, 2100, 0, 60000))
                    for k in range(4):
                        c.sendall(b"F" + struct.pack("<I", 8 + 7200) + struct.pack("<BBHI", 1, k, 0, 5 + 47 * k) + b"\xff" * 7200)
        except OSError:
            pass
    threading.Thread(target=film, daemon=True).start()

    def page(c, l):   # a white page; a tap ends the film
        if l == "look":
            c.frame(0, 0, W, H, bytes(W // 8 * H))
            c.line("live 32 200 640 360")
            return True
        if l.startswith("tap"):
            c.line("live 0 0 0 0")
            c.frame(32, 200, 640, 180, bytes(80 * 180))   # only what is new to it: below, the page looks as it did before the film
            return True
    r = Run("calm, a film", "wait 4000\ndump\ntap 900 900\nwait 4000\ndump", FakeMac(page), env={"INK_LIVE_PORT": str(ear.getsockname()[1]), "SIM_SOCK_MS": "120"})
    ear.close()
    black = r.rows(0, 200, 200)[32:672]
    check("calm: the film was there", black == bytes(640), None, black[:20])
    over = [i for i, l in enumerate(r.out) if l.startswith("refresh top=200 bottom=559 left=32 right=671 wf=A2")]
    done = [l.split(" wait")[0] for i, l in enumerate(r.out) if l.startswith("finish") and over and i > over[-1]]
    check("calm: the page that the fast mode draws over it gets its last pushes there, without a flash", len(done) == 2 and "top=200 bottom=559 left=32 right=671" in done[0] and not [l for l in r.out if "full=1" in l], None, r.out[-8:])
    check("calm: and is whole", set(r.rows(1, 200, 559)) == {255}, None, set(r.rows(1, 200, 559)))
    r.done()


@test
def flow():
    """A Mac that breaks the flow rule: the second frame waits for the panel, none is lost, each is confirmed once."""
    def answer(c, l):
        if l == "look":
            data = b""
            for n in range(1, 6):
                body = pack(box(W, 16, n))
                data += b"frame %d 0 %d 1072 16 pb %d\n" % (n, 16 * n, len(body)) + body
            c.send(data + "title After the frames \u00e9\n".encode())
            return True
        return l.startswith("shown")
    mac = FakeMac(answer)
    # Without the sensor nothing is finished (finish() tests that): a finishing refresh in between would hide the wait from this list.
    r = Run("flow", "wait 4000\ndump\n" + ADDRESS + "wait 900\ndump", mac, env={"SIM_TEMP": "junk"})
    same("flow: five confirmed in order", [l for _, l in mac.said if l.startswith("shown")], [f"shown {n}" for n in range(1, 6)])
    same("flow: each refresh is waited for before the next", [l[-1] for l in r.out if l.startswith("refresh ") and l.split()[2] in ("bottom=87", "bottom=103", "bottom=119")], ["1"] * 3)
    check("flow: all drawn", r.view(0, 16, 96) == b"".join(box(W, 16, n) for n in range(1, 6)))
    r.done()


# ---- the finger in the view -----------------------------------------------------------------------------------------


@test
def zones():
    """Every zone at both sides of its limit."""
    taps = [((500, 41), "page up 500 1"), ((0, 159), "page up 0 119"), ((500, 160), "tap 500 120"), ((1071, 700), "tap 1071 660"), ((500, 1263), "tap 500 1223"),
            ((500, 1264), "page down 500 1224"), ((3, 1359), "page down 3 1319"), ((TOOL["zoom"], 1360), "zoom 2.5"), ((TOOL["zoom"], 1383), "zoom 2.5"),
            ((TOOL["zoom"], 1384), "zoom 2.5"), ((TOOL["zoom"], 1447), "zoom 2.5")]
    # toolbar fields: 1072 / 7 px wide
    taps += [((x, 1400), l) for x, l in ((0, "back"), (153, "back"), (154, "forward"), (306, "forward"), (460, "save"),
                                         (612, "save"), (613, "zoom 2.5"), (765, "zoom 2.5"), (919, "share"), (1071, "share"))]
    moves = [((500, 700, 523, 677), "tap 500 660"), ((500, 700, 500, 676), "swipe 500 660 500 624"), ((500, 700, 500, 724), "swipe 500 660 500 696"),
             ((500, 700, 524, 700), None), ((500, 700, 679, 700), None), ((500, 700, 680, 700), None), ((119, 700, 300, 700), "back"), ((120, 700, 301, 700), None), ((500, 700, 320, 700), "forward"),
             ((60, 700, 240, 790), "back"), ((60, 700, 240, 791), None), ((500, 700, 320, 609), None), ((500, 1200, 450, 300), "swipe 500 1160 500 -190"),
             ((500, 1370, 500, 900), "swipe 500 1330 500 625"), ((500, 700, 500, 1440), "swipe 500 660 500 1770"), ((500, 500, 500, 10), "swipe 500 460 500 -230"),
             ((300, 1400, 600, 1400), None)]

    def answer(c, l):
        if l == "alpine 1 web 1072 1408":
            c.line("ok", "state back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0")
            return True
        if l == "look":
            c.line("url https://example.com/")
        return not l.startswith("shown")
    mac = FakeMac(answer)
    script = "wait 1500\n" + "".join(f"tap {x} {y}\nwait 300\n" for (x, y), _ in taps) + "".join(("down %d %d\nwait 40\nmove %d %d\nwait 160\nup\nwait 400\n" if abs(m[3] - m[1]) > abs(m[2] - m[0]) else "swipe %d %d %d %d 60\nwait 300\n") % m for m, _ in moves)
    r = Run("zones", script, mac)
    want = [l for _, l in taps] + [l for _, l in moves if l]
    got = mac.lines()
    for i, (g, w_) in enumerate(zip(got, want)):
        if not same(f"zones: line {i + 1}", g, w_):
            break
    same("zones: number of lines", len(got), len(want))
    r.done()


@test
def cancelled():
    """Three fingers: the app's finger ends on nothing. A second finger alone changes nothing."""
    mac = FakeMac(lambda c, l: l.startswith("tap"))
    s = "wait 1500\ndown 500 600\nwait 50\nslot 1\ndown 600 600\nslot 2\ndown 700 600\nwait 50\n"
    s += "".join(f"slot {i}\nmove {500 + 100 * i} 720\n" for i in range(3)) + "wait 50\n" + "".join(f"slot {i}\nup\n" for i in range(3)) + "wait 1000\nslot 0\ntap 400 640\nwait 500"
    r = Run("cancelled", s, mac)
    same("cancelled: the page goes back, then the tap after it", mac.lines(), ["swipe 500 560 500 560", "tap 400 600"])
    check("cancelled: the screenshot was taken", any(l.startswith("shot ") and l.endswith("1072 1448") for l in r.out))
    r.done()


# ---- toolbar ----------------------------------------------------------------------------------------------------------


@test
def toolbar():
    states = ["back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0", "back=1 forward=0 reader=0 canread=1 zoom=2.5 loading=1", "back=0 forward=1 reader=1 canread=0 zoom=2.0 loading=0 new=7"]

    def answer(c, l):
        if l == "look":
            c.line("state " + states[0])
        elif l == "tap 500 460":
            c.line("state " + states[1])
        elif l == "tap 500 560":
            c.line("state " + states[2])
        return True
    mac = FakeMac(lambda c, l: False if l.startswith("alpine") else answer(c, l))
    mac.state = lambda c: None
    every = "".join(tool(n) + "wait 400\n" for n in ("back", "forward", "save", "zoom"))
    r = Run("toolbar", "wait 1500\ndump\n" + every + "tap 500 500\nwait 500\ndump\n" + every + "tap 500 600\nwait 500\ndump\n" + every, mac)
    same("toolbar: greyed fields say nothing, the others their line", mac.lines(),
         ["back", "zoom 2.5", "tap 500 460", "back", "save", "zoom 2.0", "tap 500 560", "back", "forward", "zoom 2.5"])
    bars = [r.rows(i, 1384, 1447) for i in range(3)]
    check("toolbar: each state looks different", len(set(bars)) == 3)
    check("toolbar: only black and white", all(set(b) <= {0, 255} for b in bars))
    check("toolbar: a thick line while loading", r.rows(1, 1384, 1391) == bytes(8 * SW) and r.rows(0, 1386, 1389).count(0) < 200)
    r.done()


@test
def before_ok():
    """Nothing is said before "ok"; a Mac that never says it is no Mac after 10 s."""
    mac = FakeMac(lambda c, l: True)
    r = Run("before ok", "wait 1500\n" + tool("zoom") + ADDRESS + "tap 500 500\nwait 7000\ndump\nwait 2500\ndump", mac)
    same("before ok: only the hello (and that it reads ahead)", mac.said[:3] + [x for x in mac.said if not x[1].startswith(("alpine", "ahead", "live"))], [(1, "alpine 1 web 1072 1408"), (1, "ahead 2"), (1, "live 1")])
    check("before ok: then the offline page", CALM_APP in r.refreshes()[2:] and r.shots[0] != r.shots[1])
    r.done()


# ---- the keys ------------------------------------------------------------------------------------------------------------


@test
def address():
    mac = FakeMac()
    r = Run("address", "wait 1500\n" + ADDRESS + "wait 900\ndump\n" + type_text("example") + f"tap 70 {row_top() + 39}\nwait 40\n" + type_text("/a b") + "wait 300\ndump\n" + tap_key("go") + "wait 1500\ndump", mac)
    same("address: one line, at Enter", mac.lines(), ["go example.com/a b"])
    got = r.refreshes()
    same("address: one flash when the keys close", got.count(FLASH_APP), 1)
    check("address: the line refreshes alone, A2", f"refresh top={line_rows()[0]} bottom={line_rows()[1]} left=0 right=1071 wf=A2 full=0" in got)
    check("address: typed text shows", r.rows(0, *line_rows()) != r.rows(1, *line_rows()))
    r.done()
    mac = FakeMac()
    top = row_top() - 96 - 92
    up, inside = top - 25, top - 24
    s = "wait 1500\n" + ADDRESS + "wait 900\n" + type_text("abc") + f"tap 500 {inside}\nwait 300\ntap 500 740\nwait 300\nswipe 500 600 500 400 80\nwait 300\n"
    s += tap_key("del") + f"wait 300\nkeys\ntap 500 {up}\nwait 900\nkeys\n" + BUTTON + "wait 900\n" + tap_key("go") + "wait 900\nkeys\n"
    s += BUTTON + "wait 900\nswipe 200 400 500 400 80\nwait 900\nkeys"
    r = Run("address closes", s, mac)
    same("address closes: nothing goes to the Mac", mac.lines(), [])
    same("address closes: 25 px above, with an empty Enter, with a swipe right", [sum(l.startswith("key ") for l in part) for part in split(r.out, "keys end")][:4], [41, 0, 0, 0])
    same("address closes: three flashes", r.refreshes().count(FLASH_APP), 3)
    r.done()
    # The cursor: ab, one left, c, over both ends, letters there.
    mac = FakeMac()
    s = "wait 1500\n" + ADDRESS + "wait 900\n" + type_text("ab") + slide(-24, 0) + type_text("c") + slide(-200, 0) + type_text("d") + slide(0, 36)
    s += type_text("e") + slide(0, -36) + type_text("f") + slide(23, 27) + type_text("g") + tap_key("go") + "wait 900"
    r = Run("address cursor", s, mac)
    same("address cursor: letters go where it stands", mac.lines(), ["go fgdacbe"])
    r.done()


def split(lines, mark):
    out = [[]]
    for l in lines:
        if l == mark:
            out.append([])
        else:
            out[-1].append(l)
    return out


@test
def long_line():
    """A long address: the line follows the cursor, to its end and back to its start."""
    mac = FakeMac()
    s = "wait 1500\n" + ADDRESS + "wait 900\n" + type_text("wide") * 25 + "wait 300\ndump\n" + slide(-1200, 0) + "wait 300\ndump\n" + slide(-1200, 0) + "wait 300\ndump\n"
    r = Run("long line", s + type_text("x") + tap_key("go") + "wait 900", mac)
    cursor = [max((x for x in range(30, 1040) if all(r.rows(i, *line_rows())[y * SW + x] == 0 for y in range(12, 58))), default=None) for i in range(3)]
    check("long line: the cursor stands at the right, inside, at the start", all(cursor) and cursor[0] > 1000 and 700 < cursor[1] < 800 and cursor[2] < 60, None, cursor)
    check("long line: nothing over the box", all(r.rows(i, *line_rows())[y * SW + x] == 255 for i in range(3) for y in range(8, 62) for x in list(range(22)) + list(range(1050, 1072))))
    same("long line: 50 characters to the left, twice", mac.lines(), ["go x" + "wide" * 25])
    r.done()


@test
def field():
    mac = field_mac()
    s = OPEN_FIELD + "dump\n" + type_text("i .") + slide(-72, 10) + tap_key("del") + tap_key("del")
    s += slide(0, 72) + tap_key("return") + "tap 500 800\nwait 300\nswipe 500 600 500 300 60\nwait 300\ntap 500 180\nwait 900\nkeys\ndump"
    r = Run("field", s, mac)
    same("field: every change at once", mac.lines(), ["tap 500 460", "type i", "type  ", "type ."] + ["key left"] * 3 + ["key delete"] * 2 + ["key down"] * 2
         + ["key enter", "swipe 500 560 500 110", "blur", "tap 500 140"])
    same("field: the keys are gone", [l for l in r.out if l.startswith("key ")], [])
    same("field: one flash", r.refreshes().count(FLASH_APP), 1)
    r.done()
    # Top and bottom zones do not exist while the keys are open: the tap goes as it is.
    mac = field_mac()
    edge = row_top() - 96 - 25
    r = Run("field edges", OPEN_FIELD + "tap 500 200\nwait 900\n" + f"tap 500 500\nwait 900\ntap 5 {edge - 1}\nwait 900\nkeys\ntap 5 {edge}\nwait 900", mac)
    same("field edges: taps as they are", mac.lines(), ["tap 500 460", "blur", "tap 500 160", "tap 500 460", "blur", f"tap 5 {edge - 1 - BAR}", f"tap 5 {edge - BAR}"])
    r.done()


@test
def field_focus():
    """From field to field the keys stay; "field 0" closes them without a blur; a page never takes the keys from an address."""
    def more(c, l):
        if l == "type a":
            c.line("field 0", "field 1 email")
        elif l == "type b":
            c.line("field 0")
        elif l == "look":
            c.line("field 1 search") if focus_at_start[0] else None
        else:
            return False
        return True
    focus_at_start = [False]
    mac = field_mac(more=more)
    r = Run("focus", OPEN_FIELD + type_text("a") + "wait 300\nkeys\n" + type_text("b") + "wait 900\nkeys", mac)
    same("focus: open, then closed", [sum(l.startswith("key ") for l in p) for p in split(r.out, "keys end")][:2], [39, 0])
    same("focus: no blur", mac.lines(), ["tap 500 460", "type a", "type b"])
    same("focus: one flash", r.refreshes().count(FLASH_APP), 1)
    r.done()
    focus_at_start[0] = True
    mac = field_mac(more=more)
    r = Run("focus at start", "wait 900\nkeys", mac)
    same("focus at start: the keys are there", sum(l.startswith("key ") for l in r.out), 41)
    r.done()
    late = []

    def slow(c, l):
        if l == "zoom 2.5":
            late.append(threading.Timer(0.01, lambda: c.line("field 1 text")))
            late[-1].start()
            return True
    mac = FakeMac(slow)
    r = Run("focus and address", "wait 1500\n" + tool("zoom") + ADDRESS + "wait 900\n" + type_text("ab") + tap_key("go") + "wait 900\nkeys", mac, env={"SIM_SOCK_MS": "40"})
    check("focus and address: the address is typed to its end", mac.lines() in (["zoom 2.5", "blur", "go ab"], ["zoom 2.5", "blur", "tap 383 1376"], ["zoom 2.5", "type a", "type b", "key enter"]), None, mac.lines())
    r.done()


@test
def delete_held():
    x, y = mid("del")
    l, t, rr, b = KEYS[0]["del"]
    cases = [("399 ms", f"down {x} {y}\nwait 399\nup\n", 1), ("401 ms", f"down {x} {y}\nwait 401\nup\n", 1), ("479 ms", f"down {x} {y}\nwait 479\nup\n", 1), ("481 ms", f"down {x} {y}\nwait 481\nup\n", 2),
             ("1000 ms", f"down {x} {y}\nwait 1000\nup\n", 8), ("rolls 24 px out", f"down {x} {y}\nwait 100\nmove {l - 24} {t - 24}\nwait 901\nup\n", 8),
             ("rolls 25 px out, before", f"down {x} {y}\nwait 100\nmove {l - 25} {y}\nwait 20\nmove {x} {y}\nwait 900\nup\n", 1),
             ("rolls 25 px out, after", f"down {x} {y}\nwait 500\nmove {x} {b + 25}\nwait 20\nmove {x} {y}\nwait 900\nup\n", 2),
             ("lift lost", f"down {x} {y}\nwait 500\nlost\nwait 900\n", 2), ("sheet", f"down {x} {y}\nwait 500\nup\nswipe 900 20 900 320 60\nwait 900\n", 2),
             ("second finger", f"down {x} {y}\nwait 500\nslot 1\ndown 270 984\nwait 300\nup\nslot 0\nwait 300\nup\n", 2)]   # its own key counts too (SPEC-keys 6)
    for name, script, want in cases:
        mac = field_mac()
        r = Run("del " + name, OPEN_FIELD + script + "wait 900", mac)
        same(f"del {name}", mac.lines()[1:], ["key delete"] * want + ["type e"] * (name == "second finger"))
        r.done()
    mac = FakeMac()
    r = Run("del address", "wait 1500\n" + ADDRESS + "wait 900\n" + type_text("abcdefgh") + f"down {x} {y}\nwait 641\nup\nwait 300\n" + tap_key("go") + "wait 900", mac)
    same("del address: four letters at 400, 480, 560 and 640 ms", mac.lines(), ["go abcd"])
    strip = [l for l in r.refreshes() if l.startswith(f"refresh top={line_rows()[0]} ")]
    check("del address: several share a refresh", len(strip) < 12, None, len(strip))
    r.done()
    mac = field_mac(more=lambda c, l: l == "key delete" and (c.line("field 0"), True)[1])
    r = Run("del keys close", OPEN_FIELD + f"down {x} {y}\nwait 2000\nup\nwait 500", mac)
    same("del keys close: ends with them", mac.lines()[1:], ["key delete"])
    r.done()


@test
def password():
    def shots(kind, text, waits):
        mac = field_mac(kind)
        r = Run(f"password {kind} {text}", OPEN_FIELD + type_text(text) + "".join(f"wait {w}\ndump\n" for w in waits), mac)
        out = [r.rows(i, *line_rows()) for i in range(len(waits))]
        same(f"password {kind} {text}: typed at once", mac.lines()[1:], [f"type {c}" for c in text])
        r.done()
        return out
    a = shots("password", "ab", (200, 700, 400))
    b = shots("password", "xw", (200, 700, 400))
    plain = shots("text", "ab", (200,))
    check("password: the last letter shows", a[0] != b[0])
    check("password: ... for a second", a[0] == a[1] and a[1] != a[2])
    check("password: then only dots", a[2] == b[2])
    check("password: the first letter is a dot already", a[0] != plain[0])


# ---- what the Mac says ---------------------------------------------------------------------------------------------------


@test
def says():
    long = "\u00fc" * 2000
    mac = FakeMac(lambda c, l: {"tap 500 460": lambda: c.line("say Hello from the Mac"), "tap 500 560": lambda: c.line("saved A page \u00e9.epub", "saved ../../etc/passwd", "saved A page \u00e9.epub"),
                                "tap 500 660": lambda: c.line("say " + long, "unknown words", "nothing", "zoom", "state", "", " ")}.get(l, lambda: False)() is True)
    r = Run("says", "wait 1500\ndump\ntap 500 500\nwait 500\ndump\nwait 5000\ndump\ntap 500 600\nwait 500\ndump\ntap 500 700\nwait 500\ndump\nwait 6000\ndump", mac)
    check("says: over the view's bottom", r.rows(1, 1392, 1447) != r.rows(0, 1392, 1447) and r.rows(1, 40, 1391) == r.rows(0, 40, 1391))
    check("says: gone after 5 s", r.shots[2] == r.shots[0] and r.shots[5] == r.shots[0])
    check("says: a long one is cut", r.rows(4, 40, 1327) == r.rows(0, 40, 1327))
    same("says: the list of saved articles", open(os.path.join(r.root, "mnt/us/linux/web.saved"), encoding="utf-8").read(), "A page \u00e9.epub\n")
    check("says: no half file stays", os.listdir(os.path.join(r.root, "mnt/us/linux")) == ["web.saved"])
    same("says: still connected", mac.conns, 1)
    r.done()


# ---- without the Mac -----------------------------------------------------------------------------------------------------------


def articles(n, missing=()):
    names = [f"Article {i}.epub" for i in range(1, n + 1)]
    files = {f"mnt/us/documents/{x}": b"x" for i, x in enumerate(names) if i not in missing}
    files["mnt/us/linux/web.saved"] = ("\n".join(names + ["", "../x", "sub/y", ".hidden"]) + "\n").encode()
    return files


BOOKS = b"#!/bin/sh\necho \"$@\" >> \"$SIM_ROOT/books.log\"\nexit ${BOOKS_CODE:-0}\n"


@test
def film():
    """`film ID`: the Video app runs with that number, and afterwards the page is here again, flashed clean, and the Mac is asked again."""
    def answer(c, l):
        if l.startswith(c.mac.at):
            c.line("say Getting the video ...", c.mac.film)
            return True
    def go(name, line="film 0a1b2c3d", app=True, code=0, script="", want=0, at="tap"):
        mac = FakeMac(answer)
        mac.film, mac.at = line, at
        r = Run("film, " + name, "wait 1500\ndump\n" + (script or "tap 500 500\nwait 1500\n") + "dump\nwait 300", mac, files={"bin/video": BOOKS, "root/apps/video": BOOKS} if app else {}, env={"BOOKS_CODE": str(code)}, code=want)
        log = os.path.join(r.root, "books.log")
        ran = open(log).read().split() if os.path.exists(log) else []
        r.done()
        return r, mac, ran
    r, mac, ran = go("plays")
    same("film: the app gets the number, once", ran, ["0a1b2c3d"])
    check("film: the page is back, dot for dot, without the old notice", r.shots[0] and r.shots[0][2][BAR * SW:] == r.shots[1][2][BAR * SW:])
    check("film: everything flashes clean, the bar too", FLASH_ALL in r.refreshes(), None, r.refreshes())
    same("film: the Mac is asked again", [l for _, l in mac.said if l.startswith(("alpine", "look"))], ["alpine 1 web 1072 1408", "look"] * 2)
    for code in (10, 11, 12, 13):
        go(f"the app ends with {code}", code=code, want=code)
    r, mac, ran = go("no such app", app=False)
    check("film: says so when there is no Video app", r.shots[1] != r.shots[0] and not ran and len([l for _, l in mac.said if l.startswith("alpine")]) == 1)
    for bad in ("film", "film ", "film ../x", "film 0a1b 2c", "film -h", "film " + "a" * 40, "film 0A1B"):
        same(f"film: {bad!r} starts nothing", go("bad " + bad, line=bad)[2], [])
    r, mac, ran = go("under a finger", script="down 500 700\nwait 1200\n", at="touch")
    same("film: not while a finger is down", ran, [])


@test
def in_field():
    """He types into the page itself: no box over the keys, our own letters at the field's cursor until the Mac's picture has them."""
    TOP = row_top()
    def mac_with(spot, kind="text", more=None):
        def answer(c, l):
            if l.startswith("tap"):
                if not c.mac.typed:
                    c.mac.typed = 1
                    c.line(f"caret 0{spot}", f"field 1 {kind}")
                return True
            if l.startswith(("type", "key")):
                c.mac.typed += 1
                return (more or (lambda c, l: True))(c, l)
            return l == "blur"
        m = FakeMac(answer)
        m.typed = 0
        return m
    crop = lambda r, i, x0, x1, y0, y1: [r.shots[i][2][y * SW + x0:y * SW + x1] for y in range(y0, y1)]
    black = lambda rows: sum(row.count(0) for row in rows)
    open_ = "wait 1500\ndump\ntap 500 500\nwait 900\ndump\n"
    r = Run("in field", open_ + type_text("hello") + "wait 400\ndump\n" + tap_key("del") + tap_key("del") + "wait 400\ndump\ntap 500 300\nwait 900\ndump", mac_with(" 100 300 44 90 900 40"))
    same("in field: every key goes out", r.mac.lines(), ["tap 500 460"] + [f"type {c}" for c in "hello"] + ["key delete"] * 2 + ["blur", "tap 500 260"])
    check("in field: no box: the page reaches down to the keys", crop(r, 1, 0, SW, BAR, TOP) == crop(r, 0, 0, SW, BAR, TOP))
    a, b = crop(r, 1, 0, SW, BAR, TOP), crop(r, 2, 0, SW, BAR, TOP)
    rows = [j for j in range(len(a)) if a[j] != b[j]]
    cols = [x for j in rows for x in range(SW) if a[j][x] != b[j][x]]
    check("in field: the letters stand at the cursor, and nowhere else", rows and 295 <= rows[0] and rows[-1] <= 350 and 98 <= min(cols) and 150 < max(cols) < 250, None, (rows[:1], rows[-1:], min(cols, default=0), max(cols, default=0)))
    box = [l for l in r.refreshes() if l.endswith("wf=A2 full=0") and "top=3" in l]
    check("in field: only their place is refreshed", len(box) >= 5 and all(int(re.search(r"right=(\d+)", l)[1]) < 300 for l in box), None, box[:3])
    c = crop(r, 3, 0, SW, BAR, TOP)
    check("in field: delete takes ours off again", c != b and [j for j in range(len(a)) if any(a[j][x] != c[j][x] for x in range(190, SW))] == [])
    check("in field: closed, the page is whole again", r.view(4) == r.view(0))
    r.done()
    white = bytes(200 // 8 * 60)
    def shows(c, l):   # the Mac's picture after the third key: from then on only what came later is ours
        if c.mac.typed == 4:
            c.line("caret 3 180 300 44 90 900 40")
            c.frame(96, 296, 200, 60, white, "pb")
        return True
    r = Run("in field, answered", open_ + type_text("abc") + "wait 900\ndump\n" + type_text("w") + "wait 500\ndump", mac_with(" 100 300 44 90 900 40", more=shows))
    check("in field: the Mac's picture takes the place of our letters", black(crop(r, 2, 96, 296, BAR + 296, BAR + 356)) == 0)
    check("in field: the next letter stands at the new cursor", black(crop(r, 3, 96, 178, BAR + 296, BAR + 356)) == 0 and black(crop(r, 3, 180, 240, BAR + 296, BAR + 356)) > 60)
    r.done()
    r = Run("in field, arrow", open_ + slide(-72, 0) + "wait 300\n" + type_text("w") + "wait 500\ndump", mac_with(" 100 300 44 90 900 40"))
    check("in field: after an arrow only the Mac knows where", crop(r, 2, 0, SW, BAR, TOP) == crop(r, 1, 0, SW, BAR, TOP))
    r.done()
    r = Run("in field, low", open_ + type_text("w") + "wait 400\ndump\ntap 300 600\nwait 900\ndump", mac_with(" 100 1200 44 90 900 40"))
    up = 1200 + 44 + 48 - (TOP - BAR)
    check("in field: one that lies under the keys: the page moves up", crop(r, 1, 0, SW, BAR, TOP) == [r.shots[0][2][(y + up) * SW:(y + up + 1) * SW] for y in range(BAR, TOP)])
    check("in field: and he sees what he types", black(crop(r, 2, 100, 160, BAR + 1200 - up, BAR + 1244 - up)) != black(crop(r, 1, 100, 160, BAR + 1200 - up, BAR + 1244 - up)))
    same("in field: a tap there means what he sees", r.mac.lines()[-2:], ["blur", f"tap 300 {600 - BAR + up}"])
    check("in field: the page is back in its place", r.view(3) == r.view(0))
    r.done()
    for name, spot, kind in (("password", "", "password"), ("not known", "", "text"), ("not even numbers", " 5 x", "text"), ("too far right", " 5000 1 40 0 90 40", "text")):
        r = Run("in field, " + name, open_ + type_text("ab") + "wait 400\ndump", mac_with(spot, kind))
        bottom = row_top()
        check(f"in field: {name}: the box over the keys", crop(r, 1, 0, SW, bottom - 96, bottom) != crop(r, 0, 0, SW, bottom - 96, bottom) and crop(r, 2, 0, SW, bottom - 96, bottom) != crop(r, 1, 0, SW, bottom - 96, bottom))
        r.done()
    r = Run("in field, lost", open_ + type_text("ab") + "wait 400\ndump", mac_with(" 100 300 44 90 900 40", more=lambda c, l: (c.line(f"caret {c.mac.typed - 1}"), True)[1]))
    check("in field: the place is not known any more: the box comes", crop(r, 2, 0, SW, TOP - 96, TOP) != crop(r, 1, 0, SW, TOP - 96, TOP))
    r.done()


@test
def in_field_suggest():
    """Suggestions and slide typing with in-field echo: key_sent matches companion/service.py line-for-line, lift and field switch."""
    TOP = row_top()
    CELL1 = f"tap 453 {TOP + 39}\nwait 300\n"  # the middle one of the three words in the quick row
    WFILES = {"root/apps/words.txt": open(os.path.join(APPS, "words", "words.txt"), "rb").read()}
    crop = lambda r, i, x0, x1, y0, y1: [r.shots[i][2][y * SW + x0:y * SW + x1] for y in range(y0, y1)]
    black = lambda rows: sum(row.count(0) for row in rows)
    max_col = lambda a, b: max((x for r0, r1 in zip(a, b) for x in range(len(r0)) if r0[x] != r1[x]), default=-1)
    white = bytes(360 // 8 * 60)
    open_ = "wait 1500\ndump\ntap 500 500\nwait 900\ndump\n"

    def slide_word_script(word):
        pts = [mid(c) for i, c in enumerate(word) if i == 0 or c != word[i - 1]]
        x, y = pts[0][0], pts[0][1] + 20
        out = [f"down {x} {y}\nwait 70\n"]
        for px, py in pts[1:]:
            tx, ty = px, py + 20
            steps = max(3, int(((tx - x) ** 2 + (ty - y) ** 2) ** 0.5 // 28))
            for k in range(1, steps + 1):
                out.append(f"move {x + (tx - x) * k // steps} {y + (ty - y) * k // steps}\nwait 16\n")
            out.append("wait 60\n")
            x, y = tx, ty
        out.append("up\nwait 300\n")
        return "".join(out)

    def mac_with(spot, kind="text", more=None):
        def answer(c, l):
            if l.startswith("tap"):
                if not c.mac.opened:
                    c.mac.opened = True
                    c.line(f"caret 0{spot}", f"field 1 {kind}")
                return True
            if l.startswith(("type", "key")):
                c.mac.keys += 1
                return (more or (lambda c, l: True))(c, l)
            return l == "blur"
        m = FakeMac(answer)
        m.opened, m.keys = False, 0
        return m

    def verify_caret(name, before, change, want_lines, check_echo):
        # 1. Before caret N arrives: field shows the whole result at once, and exact protocol lines went out.
        r = Run(f"field+{name}", open_ + before + "wait 350\ndump\n" + change + "wait 400\ndump", mac_with(" 100 300 44 90 900 40"), files=WFILES)
        same(f"field+{name}: lines", r.mac.lines()[1:], want_lines)
        f0 = crop(r, 1, 96, 456, BAR + 296, BAR + 356)
        f1 = crop(r, 2, 96, 456, BAR + 296, BAR + 356)
        f2 = crop(r, 3, 96, 456, BAR + 296, BAR + 356)
        check_echo(r, f0, f1, f2)
        r.done()
        # 2. When caret N arrives (exact Mac line count): ours vanish, and a later letter stands at the new cursor.
        N = len(want_lines)
        def on_n(c, l):
            if c.mac.keys == N:
                c.line(f"caret {N} 260 300 44 90 900 40")
                c.frame(96, 296, 360, 60, white, "pb")
            return True
        r = Run(f"field+{name}, caret {N}", open_ + before + "wait 350\n" + change + "wait 900\ndump\n" + type_text("w") + "wait 500\ndump", mac_with(" 100 300 44 90 900 40", more=on_n), files=WFILES)
        check(f"field+{name}: caret {N} takes ours away", black(crop(r, 2, 96, 456, BAR + 296, BAR + 356)) == 0)
        check(f"field+{name}: next letter stands at new cursor", black(crop(r, 3, 96, 258, BAR + 296, BAR + 356)) == 0 and black(crop(r, 3, 260, 330, BAR + 296, BAR + 356)) > 60)
        r.done()

    # Letter + delete with suggestions active
    verify_caret("letter+del", type_text("ab"), tap_key("del"), ["type a", "type b", "key delete"],
                 lambda r, f0, f1, f2: (check("field+letter+del: no box above the keys", crop(r, 1, 0, SW, BAR, TOP) == crop(r, 0, 0, SW, BAR, TOP)),
                                        check("field+letter+del: delete shrinks echo", f2 != f0 and max_col(f0, f2) < max_col(f0, f1))))
    # Chosen word: type "helo", tap "hello" in the quick row -> field shows "hello " at once; caret 9 clears it
    verify_caret("choose", type_text("helo"), CELL1, [f"type {c}" for c in "helo"] + ["key delete"] * 4 + ["type hello "],
                 lambda r, f0, f1, f2: check("field+choose: field shows whole word at once", f2 != f1 and max_col(f0, f2) > max_col(f0, f1) + 15, None, (max_col(f0, f1), max_col(f0, f2))))
    # Corrected word: "teh" + space -> "the " at once; caret 7 clears it
    verify_caret("correct", type_text("teh"), type_text(" "), ["type t", "type e", "type h", "key delete", "key delete", "key delete", "type the "],
                 lambda r, f0, f1, f2: check("field+correct: corrected word shows at once", f2 != f1 and max_col(f0, f2) > max_col(f0, f1) + 5, None, (max_col(f0, f1), max_col(f0, f2))))
    # Undo: "teh " then del -> the corrected word goes as a whole, and the first word of the quick row brings back what he typed; caret 12 clears it
    verify_caret("undo", type_text("teh "), tap_key("del") + f"tap 163 {TOP + 39}\nwait 300\n",
                 ["type t", "type e", "type h", "key delete", "key delete", "key delete", "type the "] + ["key delete"] * 4 + ["type teh "],
                 lambda r, f0, f1, f2: check("field+undo: undone word shows at once", f2 != f1 and f2 != f0 and max_col(f0, f2) > 50, None, max_col(f0, f2)))
    # Slid word: slide "hello" -> "hello " at once; caret 1 clears it
    verify_caret("slide", "", slide_word_script("hello"), ["type hello "],
                 lambda r, f0, f1, f2: check("field+slide: slid word shows at once", f2 != f0 and max_col(f0, f2) > 80, None, max_col(f0, f2)))
    # Swapped slid word: slide "hello", tap the second word -> it is there at once; caret 8 clears it
    verify_caret("swap", slide_word_script("hello"), CELL1,
                 ["type hello "] + ["key delete"] * 6 + ["type help "],
                 lambda r, f0, f1, f2: check("field+swap: swapped word shows at once", f2 != f1 and f2 != f0, None, (max_col(f0, f1), max_col(f0, f2))))

    # A field behind the quick row lifts above it
    r = Run("field+row lift", open_ + type_text("w") + "wait 400\ndump", mac_with(" 100 780 44 90 900 40"), files=WFILES)
    up = 780 + 44 + 48 - (TOP - BAR)
    check("field+row: it lifts above it", crop(r, 1, 0, SW, BAR, TOP) == [r.shots[0][2][(y + up) * SW:(y + up + 1) * SW] for y in range(BAR, TOP)])
    check("field+row: typed letter shows at lifted place", black(crop(r, 2, 100, 160, BAR + 780 - up, BAR + 824 - up)) != black(crop(r, 1, 100, 160, BAR + 780 - up, BAR + 824 - up)))
    r.done()

    # Boxed field with suggestions: the box lies directly above the quick row, and the words in it
    r = Run("field+row boxed", open_ + type_text("helo") + "wait 400\ndump", mac_with("", "text"), files=WFILES)
    check("field+row boxed: the box above the row", crop(r, 2, 0, SW, TOP - 96, TOP) != crop(r, 1, 0, SW, TOP - 96, TOP))
    check("field+row boxed: the words in the row", crop(r, 2, 0, SW, TOP, TOP + 74) != crop(r, 1, 0, SW, TOP, TOP + 74))
    r.done()

    # New field while keys are open: boxed and lift recomputed together in one A2 refresh
    def switch_field(c, l):
        if l == "type a":
            c.line("caret 1", "field 1 password")
        elif l == "type b":
            c.line("caret 2 100 1200 44 90 900 40", "field 1 text")
        return True
    r = Run("field+switch", open_ + type_text("a") + "wait 500\ndump\n" + type_text("b") + "wait 500\ndump", mac_with(" 100 300 44 90 900 40", more=switch_field), files=WFILES)
    big = [l for l in r.refreshes() if l == f"refresh top={BAR} bottom={TOP - 1} left=0 right=1071 wf=A2 full=0"]
    same("field+switch: one A2 refresh per field switch, not two", len(big), 2)
    check("field+switch: password has a box",
          crop(r, 2, 0, SW, BAR, TOP - 96) == crop(r, 0, 0, SW, BAR, TOP - 96) and crop(r, 2, 0, SW, TOP - 96, TOP) != crop(r, 0, 0, SW, TOP - 96, TOP))
    up2 = 1200 + 44 + 48 - (TOP - BAR)
    check("field+switch: back to low text lifts above the keys", crop(r, 3, 0, SW, BAR, TOP) == [r.shots[0][2][(y + up2) * SW:(y + up2 + 1) * SW] for y in range(BAR, TOP)])
    r.done()


@test
def offline():
    r = Run("offline", "wait 300\ndump\n" + "".join(tool(n) for n in TOOL if n not in ("clean", "back")) + "tap 500 600\nswipe 600 700 300 700 60\nwait 500\ndump\nwait 20000\ndump")
    got = r.refreshes()
    same("offline: at once, without the last page before it", got[:2], ["refresh top=0 bottom=39 left=0 right=1071 wf=A2 full=0", CALM_APP])
    check("offline: nothing changes by itself", r.shots[0] == r.shots[1] == r.shots[2])
    r.done()
    log = lambda r: open(os.path.join(r.root, "books.log")).read().splitlines() if os.path.exists(os.path.join(r.root, "books.log")) else []
    files = dict(articles(20, missing=(18,)), **{"bin/books": BOOKS})
    s = "wait 300\ndump\ntap 500 480\nwait 500\nswipe 500 1000 500 700 60\nwait 900\ndump\ntap 500 1230\nwait 500\nswipe 500 1000 500 700 60\nwait 900\ndump\nswipe 500 1000 500 700 60\nwait 300\ntap 500 1230\nwait 300\nswipe 500 700 500 1000 60\nwait 900\ndump"
    r = Run("offline list", s, files=files)
    docs = os.path.join(r.root, "mnt/us/documents")
    same("offline list: newest first, the missing one left out, pages of 8", [l.replace(os.path.realpath(docs), docs) for l in log(r)], [f"{docs}/Article 20.epub", f"{docs}/Article 4.epub"])
    check("offline list: three pages", len({s_[2] for s_ in r.shots[:3] if s_}) == 3 and r.shots[3] == r.shots[1])
    r.done()
    for code in (0, 1, 10, 11, 12, 13, 127):
        r = Run(f"books ends with {code}", "wait 300\ntap 500 480\nwait 900\n", files=files, env={"BOOKS_CODE": str(code)}, code=code if 10 <= code <= 13 else 0)
        check(f"books ends with {code}: handed on or not", (f"exit {code}" in r.out) == (10 <= code <= 13), None, r.out[-2:])
        r.done()
    for name, do in (("button", "tap 80 120"), ("toolbar", f"tap {TOOL['back']} 1400"), ("swipe", "swipe 60 700 700 710 60")):
        r = Run(f"offline back, {name}", f"wait 300\n{do}\nwait 300")
        same(f"offline back, {name}: leaves the app", r.out[-1], "exit 0")
        r.done()


def moved_by(shot, page, limit=700):
    """How many dots further down the page's rows stand on the screen (or None), and if the rest of the screen is white."""
    row = len(shot) // 1408
    for by in sorted(range(-limit, limit + 1), key=abs):
        a, b = (shot[by * row:], page[:(1408 - by) * row]) if by >= 0 else (shot[:by * row], page[-by * row:])
        if a == b:
            return by, not any(shot[:by * row] if by >= 0 else shot[by * row:])
    return None, False


def page_at(y):
    p = Page(1)
    p.y = y
    return p.picture("2.0")


FINGER = "down 500 900\nwait 60\n" + "".join(f"move 500 {900 - 20 * i}\nwait 40\n" for i in range(1, 16))  # 300 up in 600 ms


@test
def follow():
    """The picture goes with the finger, also when the Mac says nothing; its answers fill in what was white."""
    quiet = FakeMac(lambda c, l: l.startswith(("drag", "swipe")))
    r = Run("follow, no answer", f"wait 1500\ndump\n{FINGER}wait 500\ndump\nmove 500 1100\nwait 500\ndump\nup\nwait 400", quiet)
    same("follow: up with the finger, white below", moved_by(r.view(1), r.view(0)), (-450, True))
    same("follow: down with the finger, white above", moved_by(r.view(2), r.view(0)), (300, True))
    same("follow: the lift ends it as a swipe", quiet.lines(), ["swipe 500 860 500 1160"])
    same("follow: no second drag before an answer", len([l for _, l in quiet.said if l.startswith("drag")]), 1)
    steps = len([l for l in r.refreshes() if "wf=A2" in l])
    check("follow: several steps on the way", 4 <= steps <= 12, "4 to 12", steps)
    r.done()
    mac = FakeMac()
    r = Run("follow, answered", f"wait 1500\n{FINGER}wait 700\ndump\nup\nwait 700\ndump\nswipe 500 700 500 1000 300\nwait 700\ndump", mac)
    for i, (name, y) in enumerate((("while he holds: the whole page, nothing white", 450), ("after the lift", 450), ("back down again", 0))):
        check(f"follow: {name}", r.view(i) == page_at(y), "the page's dots", moved_by(r.view(i), page_at(0)))
    r.done()


def black(shot, x, y, w, h):
    """Share of black in this box of a dump."""
    row = len(shot) // 1408
    return sum(bin(int.from_bytes(shot[j * row + x // 8:j * row + (x + w) // 8], "big")).count("1") for j in range(y, y + h)) / (w * h)


@test
def marks():
    """The link under the finger turns black at once, and comes back: at a swipe, with the next picture, or after a second."""
    def answer(c, l):
        if l.startswith("touch") and c.mac.box:
            c.line("mark " + c.mac.box)
        return l.startswith(("touch", "tap") if c.mac.calm else "touch")
    box = (400, 400, 160, 8)  # between two lines of the page: white
    def go(name, script, calm=True, text="400 400 160 8"):
        mac = FakeMac(answer)
        mac.box, mac.calm = text, calm
        r = Run("marks, " + name, "wait 1500\n" + script, mac)
        out = [black(r.view(i), *box) for i in range(len(r.shots))]
        said = mac.lines()
        r.done()
        return out, said, r
    out, said, _ = go("tap", "down 480 445\nwait 30\ndump\nwait 150\ndump\nup\nwait 300\ndump\nwait 1200\ndump")
    same("marks: white before 70 ms, black while he holds and after the lift, then white again", [round(v) for v in out], [0, 1, 1, 0])
    same("marks: the tap is told as ever", said, ["tap 480 405"])
    out, said, _ = go("short", "down 480 445\nwait 40\nup\nwait 60\ndump")
    same("marks: a quick tap shows it at the lift", [round(v) for v in out], [1])
    out, said, _ = go("swipe", "down 480 445\nwait 200\ndump\nmove 480 400\nwait 40\nmove 480 300\nwait 700\ndump\nup\nwait 600")
    same("marks: a swipe takes it away", [round(v) for v in out][0], 1)
    out, said, r = go("next page", "down 480 445\nwait 150\nup\nwait 700\ndump", calm=False)
    check("marks: the next picture is whole", r.view(0) == Page(2).picture("2.0"))
    for bad in ("", "400 400 160", "-1 400 160 8", "1000 400 160 8", "400 1340 160 8", "0 0 0 0", "x y w h", "99999999999 1 1 1"):
        out, said, r = go("bad " + bad, "down 480 445\nwait 200\ndump\nup\nwait 300", text=bad)
        check(f"marks: {bad!r} draws nothing", r.view(0) == page_at(0))


def clip_of(text, app="Notes"):
    b = text.encode()
    return b"kind clip\napp " + app.encode() + b"\ntitle \nfrom \ntime 1\ntext %d\nbefore 0\nafter 0\n\n" % len(b) + b + b"\n\n\n"


@test
def copy_paste():
    """Copy and Paste (his, 25 Dec 2026): he holds a word, slides on, and a row of tools opens beside it; in a field and in the address line it has Paste."""
    WORDS, LINE2 = "120 400 160 48", "120 400 480 48 64 460 300 48"
    def answer(c, l):
        m = c.mac
        if l.startswith("mark to"):
            c.line("marked " + (LINE2 if int(l.split()[3]) > 440 else m.first or "same"))
        elif l.startswith("mark text"):
            c.line(*[f"quote words {w}" for w in m.words], "quote before never mind", "quote end")
        elif l == "mark off":
            pass
        elif l.startswith("mark"):
            for w in m.before:
                c.line(w)
            if not any(w.startswith("link") for w in m.before):
                c.line("marked " + m.first)
        elif l.startswith("tap") and m.field:
            c.line("caret 0 300 700 44 90 900 40", "field 1 area")
        return l.startswith(("mark", "tap", "touch", "paste", "copy", "blur", "type", "key"))
    def go(name, script, first=WORDS, words=("The fox",), before=(), field=0, clip=None, files=None):
        mac = FakeMac(answer)
        mac.first, mac.words, mac.before, mac.field = first, words, before, field
        root = tempfile.mkdtemp(prefix="sim-web-")
        path = os.path.join(root, "clip")
        if clip is not None:
            with open(path, "wb") as f:
                f.write(clip_of(clip))
        r = Run("copy, " + name, "wait 1500\n" + script, mac, root=root, env={"INK_CLIP": path})
        said = [l for l in mac.lines() if not l.startswith("shown")]
        got = open(path, "rb").read() if os.path.exists(path) else b""
        mac.stop()
        shutil.rmtree(root, ignore_errors=True)
        return said, got, r
    grey = lambda r, i: black(r.view(i), 120, 400, 160, 48)
    HOLD = "down 200 460\nwait 700\n"
    row = lambda r, i: sum(r.shots[i][2].count(v) for v in (0x55, 0xAA))
    # 1. a word: marked while he holds it, the row when he lets go, gone with a tap beside it
    said, got, r = go("a word", "dump\n" + HOLD + "dump\nup\nwait 500\ndump\ntap 500 1200\nwait 600\ndump")
    check("copy: held for a moment, the word is marked, one dot in four", .2 < grey(r, 1) - grey(r, 0) < .3, None, (grey(r, 0), grey(r, 1)))
    check("copy: the row of tools comes with the lift", not row(r, 1) and row(r, 2) > 100, None, (row(r, 1), row(r, 2)))
    check("copy: a tap beside it takes all of it away", r.view(3) == r.view(0))
    same("copy: what the computer hears of it", said, ["mark 200 420", "mark text", "mark off"])
    same("copy: nothing was copied", got, b"")
    # 2. he slides on, and copies
    said, got, r = go("slides on", HOLD + "move 300 480\nwait 40\nmove 400 510\nwait 400\ndump\nup\nwait 500\ndump\n", words=("The fox", " and\\\\ more\\nof it"))
    check("copy: two lines are marked", .2 < black(r.view(0), 304, 404, 8, 40) + .0001 and black(r.view(0), 64, 460, 296, 48) > .2, None, None)
    check("copy: he slid on", "mark to 400 470" in said, None, said)
    x, y = row_spot(r, 1)
    said, got, r = go("copies", HOLD + f"up\nwait 500\ntap {x} {y}\nwait 500\ndump", first="120 400 480 48 64 460 300 48", words=("The fox", " and\\\\ more\\nof it"))
    same("copy: the clipboard of all apps has the words", got.split(b"\n\n", 1)[1:], [b"The fox and\\ more\nof it\n\n\n"])
    same("copy: and the computer gets them", said[-3:], ["paste add The fox and\\\\ more\\nof it", "copy", "mark off"])
    # 3. a link has its address, too
    said, got, r = go("a link", HOLD + "up\nwait 500\ndump", before=("link 100 390 300 60 https://a.test/b",))
    same("copy: a link: its word is asked for", said[:3], ["mark 200 420", "mark to 200 420", "mark text"])
    # 4. nothing there: a long tap is a tap
    said, got, r = go("nothing", HOLD + "up\nwait 500", first="", words=())
    same("copy: nothing to copy: a tap as ever", said, ["mark 200 420", "mark off", "tap 200 420"])
    # 5. it moves on at once: a swipe is a swipe
    said, got, r = go("a swipe", "down 500 900\nwait 60\nmove 500 860\nwait 30\nmove 500 700\nwait 900\nup\nwait 400")
    check("copy: a finger that moves marks nothing", not any(l.startswith("mark") for l in said), None, said)
    # 6. a field of the page, nobody has tapped it yet
    said, got, r = go("a field", HOLD + "up\nwait 500\ndump", first="", words=(), before=("write 100 380 800 100 0",), field=1, clip="from Notes\nline 2 \\ \u00e9")
    x, y = row_spot(r, 0)
    said, got, r = go("pastes", HOLD + f"up\nwait 500\ntap {x} {y}\nwait 1500\ndump", first="", words=(), before=("write 100 380 800 100 0",), field=1, clip="from Notes\nline 2 \\ \u00e9")
    same("paste: the field gets the cursor, then the words", said, ["mark 200 420", "mark text", "mark off", "tap 200 420", "paste add from Notes\\nline 2 \\\\ \u00e9", "paste end"])
    said, got, r = go("an empty clipboard", HOLD + "up\nwait 500\ndump", first="", words=(), before=("write 100 380 800 100 0",), field=1)
    check("paste: nothing to paste: no row", not row(r, 0), None, row(r, 0))
    # 7. a long text goes in pieces, and none is lost
    long_ = "".join(f"line {i} \u4eca\u65e5 \\ end\n" for i in range(1500))
    said, got, r = go("a long text", HOLD + f"up\nwait 500\ntap {x} {y}\nwait 2500", first="", words=(), before=("write 100 380 800 100 0",), field=1, clip=long_)
    whole = "".join(l[10:] for l in said if l.startswith("paste add ")).replace("\\\\", "\0").replace("\\n", "\n").replace("\0", "\\")
    check("paste: a long text arrives whole", whole == long_ and said[-1] == "paste end" and max(len(l) for l in said) < 2100, None, (len(whole), len(long_), said[-1][:40]))
    # 8. our own address line
    line_at = line_rows()[0] + 40
    said, got, r = go("the address line", f"{ADDRESS}\nwait 1500\ndown 300 {line_at}\nwait 700\nup\nwait 300\ndump", clip=" https://a.test/x \n")
    check("paste: the address line has its row, too", row(r, 0) > 100, None, row(r, 0))
    x, y = row_spot(r, 0)
    said, got, r = go("an address", f"{ADDRESS}\nwait 1500\ndown 300 {line_at}\nwait 700\nup\nwait 300\ntap {x} {y}\nwait 400\ndump\n" + tap_key("go") + "wait 600", clip=" https://a.test/x \n")
    check("paste: an address goes there without its spaces", "go https://a.test/x" in said, None, said)


def row_spot(r, i):
    """The middle of the last tool of the row in dump i: the row is the only thing with four greys above the keys."""
    w, h, px = SW, SH, r.shots[i][2]
    at = [(x, y) for y in range(BAR, row_top() - 100) for x in range(0, w, 1) if px[y * w + x] in (0x55, 0xAA)]
    if not at:
        return 0, 0
    x1, y0, y1 = max(p[0] for p in at), min(p[1] for p in at), max(p[1] for p in at)
    return x1 - 60, (y0 + y1) // 2


@test
def flick():
    """A slow swipe says how long the finger was down, a quick one 300: the Mac adds nothing to it."""
    mac = FakeMac()
    Run("flick", "wait 1500\nswipe 500 900 500 700 120\nwait 600\nswipe 500 900 500 700 1400\nwait 600", mac).done()
    ms = [int(l.split()[5]) for _, l in mac.said if l.startswith("swipe")]
    check("flick: 300 and 1400 ms are told", len(ms) == 2 and ms[0] == 300 and abs(ms[1] - 1400) < 90, "300, about 1400", ms)


@test
def smooth():
    """While the finger goes on: a new picture in every turn of the panel, and no white once the Mac has answered; the Mac is asked for a place ahead."""
    path = "".join(f"move 500 {1200 - 12 * i}\nwait 20\n" for i in range(1, 81))  # 960 up in 1.6 s
    mac = FakeMac()
    r = Run("smooth", "wait 1500\ndown 500 1200\nwait 60\n" + path + "dump\nwait 700\ndump\nup\nwait 800\ndump", mac)
    steps = [l for l in r.out if l.startswith("refresh top=40 bottom=1447") and "wf=A2" in l]
    check("smooth: at least 9 pictures in 1.6 s", len(steps) >= 9, ">= 9", len(steps))
    far = [int(l.split()[3]) for _, l in mac.said if l.startswith("drag")]
    check("smooth: many questions, some ahead of the finger", len(far) >= 8 and min(far) < -960 * 1.5 + 1, None, far)
    at = next((y for y in range(1440, 900, -1) if r.view(0) == page_at(y)), None)
    check("smooth: on the way the whole page, nothing white, at most 300 behind", at and at > 1140, "> 1140", at)
    check("smooth: at rest the page stands where the finger is", r.view(1) == page_at(1440), None, moved_by(r.view(1), page_at(1440)))
    check("smooth: and stays there after the lift", r.view(2) == page_at(1440), None, moved_by(r.view(2), page_at(1440)))
    r.done()
    mac = FakeMac()  # up, and back down before the Mac can have answered everything
    r = Run("smooth, to and fro", "wait 1500\ndown 500 1200\nwait 60\n" + path[:len(path) // 2] + "".join(f"move 500 {720 + 12 * i}\nwait 20\n" for i in range(1, 41)) + "wait 700\ndump\nup\nwait 800\ndump", mac)
    check("smooth: to and fro ends where it began", r.view(0) == r.view(1) == page_at(0), None, (moved_by(r.view(0), page_at(0)), moved_by(r.view(1), page_at(0))))
    r.done()
    for x, scale, want in ((30, 300, ["back"]), (119, 300, ["back"]), (121, 300, ["swipe right from 121 660"]), (30, 100, ["back"]), (121, 100, [])):
        mac = FakeMac()
        mac.scale = scale
        Run(f"edge {x} at {scale} %", f"wait 1500\nswipe {x} 700 {x + 400} 710 60\nwait 4000\n", mac).done()
        same(f"edge: from {x} to the right at {scale} %", [swept(l, 400) for l in mac.lines()], want)


def swept(line, way):
    """A swipe to the right that went at least as far as the finger, and nearly along its line: it goes on after the lift."""
    w = line.split()
    if w[0] != "swipe": return line
    x, y, ux, uy = map(int, w[1:5])
    return f"swipe right from {x} {y}" if way <= ux - x <= way + 2700 and abs(uy - y) <= .04 * (ux - x) + 2 else line


def ways(r):
    """What the app logged of each swipe: (pictures a second, white rows under the finger and after it, when the finger lifted, [(place, ms), ...])."""
    got = re.findall(r"web: swipe, \d+ pictures, ([\d.]+) a second, white rows (\d+) and (\d+), finger to picture \d+ ms at most, lift at (-?\d+):((?: -?\d+@\d+)+)", r.err)
    return [(float(a), (int(b), int(b2)), int(c), [tuple(map(int, s.split("@"))) for s in d.split()]) for a, b, b2, c, d in got]


def coasting(way):   # the steps after the lift: (how far, in how many ms)
    _, _, up, at = way
    return [(abs(b[0] - a[0]), b[1] - a[1]) for a, b in zip(at, at[1:]) if a[1] >= up]


coast_swipe = lambda px, ms, y=1100, steps=8: f"down 500 {y}\n" + "".join(f"wait {ms // steps}\nmove 500 {y - px * i // steps}\n" for i in range(1, steps + 1)) + "up\n"
page_of = lambda r, i, most=3 * H: next((y for y in range(0, most + 1) if r.view(i) == page_at(y)), None)


@test
def glide():
    """After a quick swipe the page goes on and slows down evenly (coast.h): no leap, no white, ends where the Mac was asked to be; a finger stops it."""
    for ahead in (False, True):   # rows only with each answer; rows that are here already
        for px, ms in ((120, 160), (300, 160), (600, 120)) if ahead else ((200, 160), (400, 120)):
            tag = f"glide {px} px in {ms} ms{', read ahead' if ahead else ''}"
            mac = FakeMac(ahead=ahead)
            r = Run(tag, "wait 1500\n" + coast_swipe(px, ms) + "wait 4000\ndump", mac)
            got = ways(r)
            check(f"{tag}: one swipe in the log", len(got) == 1, None, r.err[-600:])
            rate, white, up, at = got[0]
            v = min(1.5 * px / ms, 4 * H / 1000)
            far, want = -at[-1][0] - px * 1.5, v * 500 - 41
            check(f"{tag}: as far as its speed says", abs(far - want) < .12 * want + 40, round(want), far)
            same(f"{tag}: no white row", white if ahead else white[1:], (0, 0) if ahead else (0,))
            check(f"{tag}: ends where the Mac is, the whole page", mac.here.y == -at[-1][0] and r.view(0) == page_at(mac.here.y), mac.here.y, (at[-1], page_of(r, 0)))
            go = coasting(got[0])
            speed = [d / t for d, t in go if t]
            check(f"{tag}: slower and slower, without a leap", len(go) >= 4 and all(b <= a * 1.08 + .02 for a, b in zip(speed, speed[1:])), None, go)
            check(f"{tag}: the first step is as quick as the finger", speed and abs(speed[0] - v * .87) < .2 * v, round(v * .87, 2), speed[:3])
            r.done()


@test
def glide_touch():
    """A slow finger, a finger that stops the page, and quick swipes one after the other."""
    mac = FakeMac(ahead=True)
    r = Run("glide, slow", "wait 1500\n" + coast_swipe(120, 1600, steps=16) + "wait 2500\ndump", mac)
    same("glide: a slow finger: it stays where it was let go", mac.here.y, 180)
    r.done()
    mac = FakeMac(ahead=True)
    r = Run("glide, stopped", "wait 1500\n" + coast_swipe(300, 160) + "wait 400\ndown 500 600\nwait 80\nup\nwait 900\ndump\ntap 500 600\nwait 500", mac)
    said, got = [l.split()[0] for l in mac.lines()], ways(r)
    check("glide: a finger stops it and is no tap; the next one is", said == ["swipe", "tap"] and r.view(0) == page_at(mac.back[-1].y if mac.back else -1), None, mac.lines())
    check("glide: stopped where it was", got and 600 < -got[0][3][-1][0] < 1500 and mac.back and mac.back[-1].y == -got[0][3][-1][0], None, (got, mac.back and mac.back[-1].y))
    r.done()
    for n in (1, 3):   # quick swipes one after the other
        mac = FakeMac(ahead=True)
        r = Run(f"glide, {n} in a row", "wait 1500\n" + ("wait 120\n".join([coast_swipe(200, 160, 900)] * n)) + "wait 4000", mac)
        got = ways(r)
        top = max((d / t for d, t in coasting(got[-1]) if t), default=0)
        check(f"glide: {n} in a row: quicker, but never over 4 screens a second", (1.4 < top < 2.1) if n == 1 else 3 < top <= 4 * H / 1000 + .1, None, (top, got[-1]))
        r.done()


@test
def glide_ends():
    """At the top and the end of the page it comes to rest softly."""
    for ahead in (False, True):
        for start, px, end in ((3 * H - 500, 300, 3 * H), (500, -300, 0), (3 * H - 200, 300, 3 * H)):
            mac = FakeMac(ahead=ahead)
            mac.here.y = start
            tag = f"glide to the end from {start}{', read ahead' if ahead else ''}"
            r = Run(tag, "wait 1500\n" + coast_swipe(px, 160, 1100 if px > 0 else 500) + "wait 3500\ndump", mac)
            check(f"{tag}: rests there", mac.here.y == end and r.view(0) == page_at(end), end, (mac.here.y, page_of(r, 0)))
            got = ways(r)
            if ahead and got: check(f"{tag}: softly: never past it, never back", all(a != b for a, b in zip(got[0][3], got[0][3][1:])) and abs(got[0][3][-1][0]) <= max(abs(end - start), 450) + 2, None, got)
            check(f"{tag}: no loading again", [l.split()[0] for l in mac.lines()] == ["swipe"], None, mac.lines())
            r.done()


@test
def glide_late():
    """Rows that come late, a Mac that says nothing, and a page he has zoomed into."""
    late = FakeMac(lambda c, l: l.startswith("drag") and time.sleep(.25))   # a slow Mac
    r = Run("glide, late rows", "wait 1500\n" + coast_swipe(400, 160) + "wait 7000\ndump", late, env={"SIM_SOCK_MS": "250"})
    got = ways(r)
    check("glide: late rows: slower instead of white", got and r.view(0) == page_at(late.here.y) and late.here.y > 1200, None, (got, late.here.y))
    r.done()
    quiet = FakeMac(lambda c, l: l.startswith(("drag", "swipe")))
    r = Run("glide, no answer", "wait 1500\nswipe 500 1100 500 800 150\nwait 6000", quiet)
    check("glide: ends also when the Mac says nothing", [l.split()[0] for l in quiet.lines()] == ["swipe"], None, quiet.lines())
    r.done()
    side = FakeMac()   # zoomed in with two fingers: also to the side
    side.scale = 300
    r = Run("glide to the side", "wait 1500\ndown 800 700\n" + "".join(f"wait 20\nmove {800 - 40 * i} {700 - 20 * i}\n" for i in range(1, 9)) + "up\nwait 4000", side)
    got, drags = ways(r), [tuple(map(int, l.split()[3:])) for _, l in side.said if l.startswith("drag")]
    check("glide: in a page he has zoomed into it goes on along the finger's line", drags and drags[-1][1] < -700 and abs(drags[-1][1] - 2 * drags[-1][0]) < 60, None, (drags[-3:], got))
    r.done()


@test
def finish():
    """Once the page rests, the dots that the fast mode left pale get their last pushes (desk/panel.h), one time, without a flash; the picture stays as it is."""
    mac = FakeMac()
    r = Run("finish", f"wait 2500\ndump\n{FINGER}wait 1500\nup\nwait 3000\ndump\nwait 5000", mac)
    marks = [i for i, l in enumerate(r.out) if l.startswith("finish")]
    moved = [i for i, l in enumerate(r.out) if l.startswith(WHOLE)]
    late = [r.out[i].rsplit(" wait=", 1)[0] for i in marks if moved and i > moved[-1]]
    check("finish: A2 then DU, over what moved", len(late) == 2 and late[0].replace("finish", "refresh") == WHOLE and late[1].endswith("wf=DU full=0"), None, late)
    first = [i for i in marks if i < moved[1]] if len(moved) > 1 else []
    check("finish: the first picture once, nothing while the finger is down", len(first) == 2 and not [i for i in marks if moved[1] < i < moved[-1]], None, (marks, moved))
    check("finish: the picture stays as it is", r.view(0) == page_at(0) and r.view(1) == page_at(mac.here.y), None, mac.here.y)
    r.done()
    r = Run("finish, no sensor", "wait 2500\nswipe 500 900 500 700 400\nwait 2500", FakeMac(), env={"SIM_TEMP": "junk"})
    check("finish: not without the sensor", not [l for l in r.out if l.startswith("finish")])
    r.done()
    stop = threading.Event()

    def plays(c):
        k = 0
        while not stop.wait(0.005):   # the stand-in's time runs about eight times as fast
            k += 1
            try:
                c.frame(400, 400, 160, 80, box(160, 80, 0x3C if k % 2 else 0xC3), "pb")
            except OSError:
                return

    def answer(c, l):
        if l.startswith("shown 1") and not stop.is_set():
            threading.Thread(target=plays, args=(c,), daemon=True).start()
    r = Run("finish, beside a picture that plays", "wait 12000\ndump", FakeMac(answer))
    stop.set()
    drawn = [l for l in r.out if l.startswith("refresh top=400")]
    done = [l for l in r.out if l.startswith("finish")]
    check("finish: a picture that plays goes fast, as films do", len(drawn) >= 4 and all("wf=A2" in l for l in drawn), None, drawn[:6])
    own = [l for l in done if "top=400 bottom=479 left=400 right=559" in l]
    check("finish: it does not hold up the page around it, and is finished itself when it stops, not before", len(done) == 10 and done[-2:] == own, None, done)
    r.done()


@test
def follow_pull():
    """The pull at the top says what a lift does; a Mac that only sends the picture (no `at`) ends a drag too."""
    r = Run("follow, pull", "wait 1500\ndown 500 300\nwait 60\nmove 500 600\nwait 700\ndump\nmove 500 800\nwait 700\ndump\nup\nwait 700\ndump", FakeMac())
    ink = [sum(bin(b).count("1") for b in r.view(i, 250, 445)) for i in range(2)]
    check("follow: a long pull says what comes", ink[0] == 0 and ink[1] > 500, "words only at the long pull", ink)
    check("follow: and then the page as it is", r.view(2) == page_at(0))
    r.done()
    old = FakeMac(lambda c, l: l.startswith("drag"))
    show = old.show
    old.show = lambda conn, at=None: show(conn)
    r = Run("follow, no at", f"wait 1500\n{FINGER}up\nwait 3000\ndump", old)
    check("follow: a picture without `at` ends it", r.view(0) == page_at(old.here.y) and old.here.y >= 450)
    r.done()


def fingers(a, b, steps, every=40, lift="slot 0\nup\nslot 1\nup"):
    """Two fingers land at a and b and go to each (a, b) of steps."""
    s = ["wait 1500", "slot 0", "down %d %d" % a, "wait 20", "slot 1", "down %d %d" % b, f"wait {every}"]
    for p, q in steps:
        s += ["slot 0", "move %d %d" % p, "slot 1", "move %d %d" % q, f"wait {every}"]
    return "\n".join(s + ["wait 600", "dump", lift, "wait 700", "dump", "slot 0"])


def larger(shot, page, f, x0, y0, x1, y1):
    """Share of 4000 places where the screen shows the page f thousandths as large, with x0 y0 of it at x1 y1 (view dots)."""
    r, good, row = random.Random(4), 0, len(shot) // 1408
    for _ in range(4000):
        x, y = r.randrange(1072), r.randrange(1408)
        sx, sy = (x0 + (x - x1) * 1000 / f) // 1, (y0 + (y - y1) * 1000 / f) // 1
        want = page[int(sy) * row + int(sx) // 8] >> (7 - int(sx) % 8) & 1 if 0 <= sx < 1072 and 0 <= sy < 1408 else 0
        good += want == shot[y * row + x // 8] >> (7 - x % 8) & 1
    return good / 4000


@test
def pinch():
    """Two fingers: the picture grows around them at once, the Mac is told at the lift, and nothing else comes of them."""
    apart = [((400 - 25 * i, 700), (600 + 25 * i, 700)) for i in range(1, 9)]  # 200 px apart, then 600
    mac = FakeMac()
    r = Run("pinch, apart", fingers((400, 700), (600, 700), apart), mac)
    same("pinch: told at the lift, and no tap or swipe", mac.lines(), ["pinch 500 660 3000 0 0"])
    part = larger(r.view(0), page_at(0), 3000, 500, 660, 500, 660)
    check("pinch: three times as large under the fingers", part > .999, "> .999", part)
    check("pinch: then the Mac's picture", r.view(1) == page_at(0))
    n = len([l for l in r.refreshes(WHOLE)])
    check("pinch: a few steps on the way", 2 <= n <= 6, "2 to 6", n)
    r.done()
    mac = FakeMac()
    mac.scale = 300
    r = Run("pinch, together", fingers((200, 900), (800, 700), [((200 + 20 * i, 900), (800 - 20 * i, 700 + 5 * i)) for i in range(1, 11)]), mac)
    f = (200 ** 2 + 150 ** 2) ** .5 / (600 ** 2 + 200 ** 2) ** .5 * 1000
    got = [int(v) for v in mac.lines()[0].split()[1:]] if mac.lines() else []
    check("pinch: closer, and along", got[:2] == [500, 760] and abs(got[2] - f) < 3 and got[3:] == [0, 25], ("500 760", f, "0 25"), got)
    part = larger(r.view(0), page_at(0), got[2], 500, 760, 500, 785) if got else 0
    check("pinch: smaller under the fingers, white around", part > .999, "> .999", part)
    r.done()
    mac = FakeMac()
    Run("pinch, at 100 %", fingers((200, 900), (800, 900), [((200 + 25 * i, 900), (800 - 25 * i, 900)) for i in range(1, 9)]), mac).done()
    same("pinch: never under 100 %", mac.lines(), ["pinch 500 860 1000 0 0"])
    mac = FakeMac()
    mac.scale = 400
    Run("pinch, at 400 %", fingers((400, 700), (600, 700), apart), mac).done()
    same("pinch: never over 500 %", mac.lines(), ["pinch 500 660 1250 0 0"])
    mac = FakeMac()
    Run("pinch, one rests", fingers((400, 700), (600, 700), [((400, 700), (600 + 25 * i, 700)) for i in range(1, 9)]), mac).done()
    same("pinch: also when one finger rests", mac.lines(), ["pinch 500 660 2000 100 0"])


@test
def pinch_not():
    """What is no pinch: the screenshot's fingers, two that rest, and two thumbs on the keys."""
    mac = FakeMac()  # his real ones: one finger came only 94 px down
    r = Run("pinch, screenshot", fingers((300, 500), (700, 520), [((300, 500 + 30 * i), (700, 520 + 10 * i)) for i in range(1, 11)]), mac)
    check("pinch: the screenshot still works", "screenshot" in r.err and not any(l.startswith("pinch") for l in mac.lines()), "a screenshot", (mac.lines(), r.err[-200:]))
    r.done()
    mac = FakeMac()
    Run("pinch, resting", fingers((400, 700), (600, 700), [((405, 705), (610, 700))]), mac).done()
    check("pinch: two that rest are none", not any(l.startswith("pinch") for l in mac.lines()), None, mac.lines())
    mac = FakeMac(lambda c, l: l.startswith("tap") and c.line("field 1 text"))
    Run("pinch, keys", "wait 1500\ntap 500 500\nwait 900\n" + fingers((300, 1200), (600, 1200), [((300 - 20 * i, 1200), (600 + 20 * i, 1200)) for i in range(1, 8)]), mac).done()
    check("pinch: not on the keys", not any(l.startswith("pinch") for l in mac.lines()), None, mac.lines())


@test
def wide():
    """Zoomed in, one finger moves the page in every direction, and a swipe to the side is no Back."""
    def silent(c, l):
        return l.startswith(("drag", "swipe"))
    mac = FakeMac(silent)
    mac.scale = 300
    r = Run("wide, drag", "wait 1500\ndown 500 700\nwait 60\n" + "".join(f"move {500 + 20 * i} {700 - 10 * i}\nwait 40\n" for i in range(1, 11)) + "wait 500\ndump\nup\nwait 300", mac)
    page, shot, row = page_at(0), r.view(0), 134
    good = all(shot[y * row:(y + 1) * row] == bytes(25) + page[(y + 100) * row:(y + 101) * row - 25] for y in range(0, 1408 - 100))
    check("wide: the picture goes 200 to the right and 100 up, white at its side", good and not any(shot[-100 * row:]))
    drags = [l for _, l in mac.said if l.startswith("drag")]
    check("wide: drag tells both ways", drags and len(drags[0].split()) == 5 and drags[0].startswith("drag 500 660 -"), None, drags)
    same("wide: the lift too", mac.lines(), ["swipe 500 660 700 560"])
    r.done()
    mac = FakeMac()
    mac.scale = 300
    r = Run("wide, answered", "wait 1500\ndown 500 700\nwait 60\n" + "".join(f"move {500 + 20 * i} {700 - 10 * i}\nwait 40\n" for i in range(1, 11)) + "wait 700\ndump\nup\nwait 700\ndump", mac)
    check("wide: with the Mac's answers: its pictures, nothing white", r.view(0) == r.view(1) == page_at(100))
    r.done()
    # A finger that begins up or down moves the page only up and down, however crooked it goes on; also when it is so quick that no place on its way came.
    for scale in (102, 300):
        mac = FakeMac(silent)
        mac.scale = scale
        r = Run(f"wide, straight at {scale} %", "wait 1500\ndown 500 1000\nwait 60\n" + "".join(f"move {500 + 15 * i} {1000 - 30 * i}\nwait 40\n" for i in range(1, 11)) + "move 800 700\nwait 500\ndump\nup\nwait 300", mac)
        page, shot = page_at(0), r.view(0)
        check(f"wide: at {scale} % the picture goes only up", shot[:1044 * 134] == page[300 * 134:], None, moved_by(shot, page))
        same(f"wide: at {scale} % the Mac is told no way to the side", {l.split()[4] for _, l in mac.said if l.startswith("drag")}, {"0"})
        same(f"wide: at {scale} % nor at the lift", mac.lines(), ["swipe 500 960 500 660"])
        r.done()
        mac = FakeMac()
        mac.scale = scale
        Run(f"wide, quick and crooked at {scale} %", "wait 1500\nswipe 500 1000 620 700 60\nwait 5000", mac).done()
        check(f"wide: at {scale} % a quick swipe up goes only up", [l.split()[1] == l.split()[3] for l in mac.lines()] == [True], None, mac.lines())
    for x, scale, want in ((300, 300, ["swipe right from 300 660"]), (300, 100, []), (60, 100, ["back"])):
        mac = FakeMac()
        mac.scale = scale
        Run(f"wide, to the right at {scale} % from {x}", f"wait 1500\nswipe {x} 700 {x + 400} 710 60\nwait 4000", mac).done()
        same(f"wide: to the right at {scale} % from {x}", [swept(l, 400) for l in mac.lines()], want)


@test
def back_leaves():
    """Back is asked of the Mac, also when its last word was that there is no page before; the app closes only on `leave`."""
    for name, do in (("button", f"tap {TOOL['back']} 1400"), ("swipe", "swipe 60 700 700 710 60")):
        for leave in (True, False):
            def answer(c, l):
                if l.startswith("alpine "):
                    c.line("ok", "state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0")
                    return True
                if l == "back" and leave:
                    c.line("leave")
                return not l.startswith("shown")
            mac = FakeMac(answer)
            r = Run(f"leaving, {name}, {leave}", f"wait 1500\n{do}\nwait 600", mac)
            same(f"leaving, {name}: asked", mac.lines(), ["back"])
            same(f"leaving, {name}: {'closes' if leave else 'stays'}", "exit 0" in r.out, leave)
            r.done()


@test
def no_from_the_mac():
    """no TEXT: the reason shows; one try every 5 s; "Try again" at once; an "ok" brings the page."""
    mac = FakeMac(lambda c, l: l.startswith("alpine") and c.number < 7 and (c.line("no Sign-in window is open"), c.close(), True)[2])
    r = Run("no", "wait 300\ndump\nwait 20000\ntap 896 270\nwait 300\ndump\nwait 2000\ndump\nwait 4000\ndump", mac)
    same("no: at 0, 5, 10, 15, 20 s, then by hand, then 5 s later", mac.conns, 7)
    check("no: with the reason", r.shots[0] == r.shots[1] and r.shots[0] is not None)
    check("no: the page comes with ok", r.view(3) == mac.here.picture("2.0"))
    r.done()
    r2 = Run("no reason", "wait 300\ndump")
    check("no: looks different without a reason", r2.shots[0] != r.shots[0])
    r2.done()
    # The Mac says no and is gone then: the reason goes too.
    mac = FakeMac(lambda c, l: l.startswith("alpine") and (mac.server.close(), c.line("no Sign-in window is open"), c.close(), True)[3])
    r3 = Run("no then nobody", "wait 300\ndump\nwait 6000\ndump", mac)
    same("no then nobody: one connection", mac.conns, 1)
    check("no then nobody: first the reason, then none", r3.shots[0] == r.shots[0] and r3.shots[1] == r2.shots[0])
    r3.done()


@test
def silent():
    """Nothing for 10 s after a look: the offline page, and the next connection."""
    mac = FakeMac(lambda c, l: l.startswith("alpine") and (c.line("ok"), True)[1] or l == "look")
    r = Run("silent", "wait 9500\ndump\nwait 1500\ndump\nwait 5000\ndump", mac)
    check("silent: the view at 9.5 s", r.rows(0, 40, 200).count(0) == 0)
    check("silent: the offline page at 11 s", r.rows(1, 40, 200).count(0) > 500)
    same("silent: connects again after 5 s", mac.conns, 2)
    check("silent: the offline page stays until that Mac says more than ok", r.rows(1, 40, 1447) == r.rows(2, 40, 1447))
    r.done()
    # The link hangs later: a touch without any answer for 5 s is followed by a look.
    quiet = []
    mac = FakeMac(lambda c, l: bool(quiet) or (l.startswith("tap") and bool(quiet.append(1) or True)))
    r = Run("hangs", "wait 1500\ntap 500 500\nwait 4500\ndump\nwait 9000\ndump\nwait 2000\ndump", mac)
    same("hangs: tap, look", [l for _, l in mac.said if not l.startswith(("alpine", "ahead", "live", "shown", "touch"))][:3], ["look", "tap 500 460", "look"])
    check("hangs: offline 10 s after that look", r.shots[0] == r.shots[1] and r.shots[1] != r.shots[2])
    r.done()


@test
def reconnects():
    """The Mac's side starts again: the page stays, no offline page. It ends for good: the offline page at once."""
    mac = FakeMac(lambda c, l: l == "tap 500 460" and (c.close(), True)[1])
    r = Run("reconnect", "wait 6000\ndump\ntap 500 500\nwait 1500\ndump\ntap 400 500\nwait 1000", mac)
    same("reconnect: two connections", mac.conns, 2)
    check("reconnect: no offline page", r.refreshes().count(CALM_APP) == 1 and r.shots[0] == r.shots[1])
    same("reconnect: the second one works", mac.lines(conn=2), ["tap 400 460"])
    r.done()
    mac = FakeMac(lambda c, l: l == "tap 500 460" and (threading.Thread(target=mac.stop).start(), time.sleep(0.005), c.close(), True)[3])
    r = Run("ends", "wait 6000\n" + "tap 500 500\nwait 900\ndump", mac, env={"SIM_SOCK_MS": "60"})
    check("ends: the offline page", r.rows(0, 40, 200).count(0) > 500 and CALM_APP in r.refreshes()[2:])
    r.done()
    # With the keys open: they go.
    mac = field_mac(more=lambda c, l: l == "type a" and (c.close(), True)[1])
    r = Run("reconnect with keys", "wait 6000\n" + OPEN_FIELD + type_text("a") + "wait 900\nkeys", mac)
    same("reconnect with keys: they close", [l for l in r.out if l.startswith("key ")], [])
    r.done()


# ---- broken, slow and cut connections --------------------------------------------------------------------------------------------


def stream():
    body = pack(bytes(range(48)))
    return ("ok\nstate back=1 forward=0 reader=0 canread=1 zoom=2.5 loading=1\nurl https://example.com/\u00e9\ntitle T\u00eetle\nsay Hi\n".encode()
            + b"frame 1 8 16 64 6 pb %d\n" % len(body) + body + b"field 1 text\nframe 2 0 0 8 8 raw 8\n12345678field 0\nsaved a.epub\n")


@test
def cut_anywhere():
    """The connection ends after each byte of a stream in turn. At the end a whole session still works."""
    data = stream()
    parts = 8
    cuts = list(range(len(data) + 1))

    def part(k):
        mine = cuts[k::parts]

        def answer(c, l):
            if c.number > len(mine):
                return False
            if l.startswith("alpine"):
                c.send(data[:mine[c.number - 1]])
                c.close()
            return True
        mac = FakeMac(answer)
        r = Run(f"cut {k}", "wait %d\ndump" % (5000 * len(mine) + 60000), mac, env={"SIM_SOCK_MS": "4"})
        check(f"cut {k}: every cut was tried", mac.conns > len(mine), f"> {len(mine)}", mac.conns)
        check(f"cut {k}: works after them", r.view(0) == mac.here.picture("2.0"))
        r.done()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(part, range(parts)))


@test
def wrong():
    """Each of these ends the connection, and draws nothing."""
    f = lambda head, body=b"": head + b"\n" + body
    bad = {
        "width 0": f(b"frame 1 0 0 0 8 raw 0"), "height 0": f(b"frame 1 0 0 8 0 raw 0"), "x not on a byte": f(b"frame 1 4 0 8 1 raw 1", b"a"),
        "width not on a byte": f(b"frame 1 0 0 12 1 raw 2", b"ab"), "too far right": f(b"frame 1 1072 0 8 1 raw 1", b"a"), "wider than the view": f(b"frame 1 0 0 1080 1 raw 135", b"a" * 135),
        "over the right edge": f(b"frame 1 8 0 1072 1 raw 134", b"a" * 134), "too far down": f(b"frame 1 0 1408 8 1 raw 1", b"a"), "over the lower edge": f(b"frame 1 0 1 1072 1408 raw 188672"),
        "raw one short": f(b"frame 1 0 0 16 1 raw 1", b"a"), "raw one more": f(b"frame 1 0 0 8 1 raw 2", b"ab"), "negative": f(b"frame 1 -8 0 8 1 raw 1", b"a"), "plus sign": f(b"frame 1 +8 0 8 1 raw 1", b"a"),
        "huge number": f(b"frame 1 0 0 8 4294967297 raw 1", b"a"), "huge width": f(b"frame 1 0 0 2147483648 2 raw 0"), "product that wraps": f(b"frame 1 0 0 1072 999999999 raw 1", b"a"),
        "code unknown": f(b"frame 1 0 0 8 1 zip 1", b"a"), "word missing": f(b"frame 1 0 0 8 1 raw"), "word too much": f(b"frame 1 0 0 8 1 raw 1 1", b"a"), "nothing after frame": f(b"frame"),
        "two spaces": f(b"frame  1 0 0 8 1 raw 1", b"a"), "no number": f(b"frame a 0 0 8 1 raw 1", b"a"),
        "pb too long a run": f(b"frame 1 0 0 8 1 pb 2", b"\xff\x00"), "pb too many bytes": f(b"frame 1 0 0 8 1 pb 3", b"\x01ab"), "pb too few": f(b"frame 1 0 0 16 1 pb 2", b"\x00a"),
        "pb ends in a run": f(b"frame 1 0 0 8 1 pb 1", b"\x00"), "pb ends in a repeat": f(b"frame 1 0 0 8 1 pb 1", b"\xff"), "pb nothing": f(b"frame 1 0 0 8 1 pb 0"), "pb only 128": f(b"frame 1 0 0 8 1 pb 2", b"\x80\x80"),
        "pb far too long": f(b"frame 1 0 0 8 1 pb 999999999", b"\x80" * 5000),
        "line of 4097 bytes": b"say " + b"a" * 4092 + b"\n", "line without an end": b"a" * 5000,
        "not UTF-8": b"say \xff\n", "cut character": b"say \xc3\n", "overlong": b"say \xc0\xaf\n", "overlong 3": b"say \xe0\x80\xaf\n", "surrogate": b"say \xed\xa0\x80\n", "above U+10FFFF": b"say \xf4\x90\x80\x80\n",
        "not UTF-8 in an unknown line": b"new \x80\n"}
    names = list(bad)

    def answer(c, l):
        if c.number > len(names):
            return False
        if l.startswith("alpine"):
            c.line("ok")
        elif l == "look":
            c.send(bad[names[c.number - 1]])
        return True
    mac = FakeMac(answer)
    r = Run("wrong", "wait %d\ndump" % (5000 * len(names) + 60000), mac, env={"SIM_SOCK_MS": "8"})
    same("wrong: each one ends its connection", mac.conns, len(names) + 1)
    same("wrong: nothing was shown of them", [l for c, l in mac.said if l.startswith("shown") and c <= len(names)], [])
    check("wrong: works after them", r.view(0) == mac.here.picture("2.0"))
    r.done()
    mac = FakeMac(lambda c, l: l.startswith("alpine") and c.number == 1 and c.send(b"frame 1 0 0 8 1 raw 1\na"))
    r = Run("frame before ok", "wait 7000", mac)
    same("frame before ok: ends it", mac.conns, 2)
    r.done()


@test
def odd_but_right():
    """Nothing of this ends the connection."""
    good = (b"say " + b"a" * 4091 + b"\n" + b"title \xf4\x8f\xbf\xbf \xed\x9f\xbf \xee\x80\x80\n" + b"title a\x01b\x00c\td\r\n" + b"frames 7\nframe1 2\nFRAME 1\nfield\nfield 2\nfield 10\nfield 1x\nstate back=2 back= =1 back=11 zoom=3\n"
            + b"saved\nsaved \nsaved /\nsaved " + b"n" * 300 + b"\nurl\ntitle\nok\nno\n" + b"x" * 4095 + b"\n" + b"\n" * 50
            + b"frame 999999999 0 0 16 2 pb 12\n\x80\x00\xf0\x80\x80\x02\x0f\xaa\x55\x80\x80\x80")
    mac = FakeMac(lambda c, l: l.startswith("tap") and c.send(good))
    r = Run("odd", "wait 1500\ndump\ntap 500 500\nwait 900\ntap 500 560\nwait 6000\ndump", mac, env={"SIM_SOCK_MS": "30"})
    same("odd: one connection", mac.conns, 1)
    same("odd: the frame with bytes 128 in it", [l for _, l in mac.said if l == "shown 999999999"], ["shown 999999999"] * 2)
    want = bytearray(mac.here.picture("2.0"))
    want[0:2], want[134:136] = b"\xf0\x0f", b"\xaa\x55"
    check("odd: its dots", r.view(1) == bytes(want))
    same("odd: the list stays empty", os.path.exists(os.path.join(r.root, "mnt/us/linux/web.saved")), False)
    r.done()


@test
def trickle():
    """A picture that comes a few bytes at a time is drawn once, when it is whole; the finger is served meanwhile."""
    ended = threading.Event()

    def drip(c):
        pic = pack(box(W, H, 0x0F))
        data = b"frame 1 0 0 1072 1408 pb %d\n" % len(pic) + pic
        for i in range(0, len(data), 16):  # the pauses let the virtual clock go on
            c.send(data[i:i + 16])
            time.sleep(0.06 if i % 320 == 0 else 0.001)
        ended.set()

    def answer(c, l):
        if l == "look":
            threading.Thread(target=drip, args=(c,), daemon=True).start()
        elif l.startswith("tap"):
            said_at.append(ended.is_set())
        return l.startswith(("look", "tap"))
    said_at = []
    mac = FakeMac(answer)
    r = Run("trickle", "wait 3500\ntap 500 500\nwait 100000\ndump", mac, env={"SIM_SOCK_MS": "20"})
    same("trickle: one refresh of the view", r.refreshes(WHOLE), [WHOLE])
    check("trickle: the tap went out before the picture was whole", said_at == [False], None, said_at)
    check("trickle: whole at the end", r.view(0) == box(W, H, 0x0F))
    r.done()


@test
def start_address():
    """`web ADDRESS` (a row of More that is a site): it goes there once, and not at all when the Mac stands there already."""
    mac = FakeMac(lambda c, l: None)   # it stands at https://example.com/page/0
    r = Run("start address", "wait 2500", mac, args_=("https://claude.test/",))
    same("start address: it goes there, once", [l for l in mac.lines() if l.startswith("go")], ["go https://claude.test/"])
    r.done()
    mac = FakeMac(lambda c, l: None)
    r = Run("start address, there already", "wait 2500", mac, args_=("https://example.com/",))
    same("start address: not when it is there", [l for l in mac.lines() if l.startswith("go")], [])
    r.done()


@test
def claude_window():
    """`web @claude`: the Claude app's window (companion/appwin.py). No address is asked for, and nothing of it stays on the disk; the browser's last page does."""
    mac = FakeMac(lambda c, l: None)
    r = Run("claude window", "wait 2500", mac, files={LAST: b"the browser's"}, args_=("@claude",))
    same("claude window: asks for no address", [l for l in mac.lines() if l.startswith("go")], [])
    with open(os.path.join(r.root, LAST), "rb") as f:
        same("claude window: the browser's last page stays as it was", f.read(), b"the browser's")
    same("claude window: no other file", os.listdir(os.path.join(r.root, "tmp")), ["web.last"])
    r.done()
    mac = FakeMac(lambda c, l: None)   # six buttons: Back, Sidebar, New, Chat, Code, Clean; also landings near the edges between them
    r = Run("claude window, buttons", "wait 1500\n" + "".join(f"tap {x} 1420\nwait 600\n" for x in (268, 446, 625, 804, 185, 530, 983, 89)), mac, args_=("@claude",))
    same("claude window: what the buttons say", [l for l in mac.lines() if l.startswith(("do ", "back", "forward", "go", "save", "zoom", "reader"))],
         ["do side", "do new", "do chat", "do code", "do side", "do new", "back"])
    r.done()


@test
def stuck():
    """The Mac is gone in the middle of a frame, and nothing closes the connection."""
    mac = FakeMac(lambda c, l: l == "tap 500 460" and c.send(b"frame 9 0 0 1072 1408 raw 188672\n" + b"\xff" * 1000))
    r = Run("stuck", "wait 1500\ndump\ntap 500 500\nwait 9500\ndump\nwait 1500\ndump\nwait 6000\ndump", mac)
    check("stuck: nothing of it shows", r.shots[0] == r.shots[1])
    check("stuck: after 10 s without a byte the offline page", r.rows(2, 40, 200).count(0) > 500 and r.shots[2] != r.shots[1])
    same("stuck: then it connects again", mac.conns, 2)
    check("stuck: the half picture is forgotten", r.view(3) == mac.here.picture("2.0"))
    r.done()


@test
def fuzz():
    """Changed, doubled and dropped bytes, in random chunks. Only the sanitizers judge."""
    base = stream() + b"frame 3 0 0 1072 1408 pb 2\n" + pack(box(W, H, 0x33)) + b"field 1 password\nfield 1 area\nsay \xc3\xa9\n"

    def part(seed):
        rnd = random.Random(seed)

        def answer(c, l):
            if l == "alpine 1 web 1072 1408":
                d = bytearray(base)
                for _ in range(rnd.choice((0, 1, 1, 2, 5))):
                    i = rnd.randrange(3, len(d))
                    how = rnd.randrange(4)
                    if how == 0:
                        d[i] = rnd.randrange(256)
                    elif how == 1:
                        del d[i:i + rnd.randrange(1, 9)]
                    elif how == 2:
                        d[i:i] = d[max(3, i - rnd.randrange(60)):i]
                    else:
                        d[i:i] = bytes([rnd.choice(b"0189 \n-")])
                i = 0
                while i < len(d):
                    k = rnd.choice((1, 7, 100, 5000))
                    c.send(bytes(d[i:i + k]))
                    i += k
                if rnd.random() < 0.8:
                    c.close()
            return True
        mac = FakeMac(answer)
        r = Run(f"fuzz {seed}", "".join("wait 1200\ntap %d %d\n" % (rnd.randrange(1072), rnd.randrange(160, 1448)) if rnd.random() < 0.3 else "wait 2000\n" for _ in range(150)), mac,
                env={"SIM_SOCK_MS": "3"}, files=articles(3))
        check(f"fuzz {seed}: many connections", mac.conns > 15, "> 15", mac.conns)
        r.done()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(part, range(20261220, 20261220 + 6)))


# ---- power, panel, leaving ---------------------------------------------------------------------------------------------------------


@test
def power():
    events = []
    mac = FakeMac(lambda c, l: events.append((c.number, mac.ended, l.split()[0])) and False)
    r = Run("power", "wait 6000\ndump\nwake 500\npower\nwait 4000\ndump\ntap 500 660\nwait 500", mac)
    check("power: sleeps and wakes", "sleep" in r.out and "wake" in r.out)
    same("power: the first connection had ended when the second came", [e for e in events if e[2] == "alpine"], [(1, 0, "alpine"), (2, 1, "alpine")])
    check("power: the page is back", r.rows(0, 40, 1447) == r.rows(1, 40, 1447))
    check("power: without the offline page", CALM_APP not in r.refreshes()[2:])
    same("power: then it works", mac.lines(conn=2), ["tap 500 620"])
    r.done()
    mac = FakeMac()
    r = Run("panel sleep", "wait 6000\nswipe 900 20 900 320 200\nwait 900\nwake 500\ntap 410 430\nwait 4000\ntap 500 660\nwait 500", mac)
    check("panel sleep: slept, connected again", "sleep" in r.out and mac.conns == 2, None, (mac.conns, "sleep" in r.out))
    same("panel sleep: then it works", mac.lines(), ["tap 500 620"])
    r.done()
    r = Run("power offline", "wait 6000\ndump\nwake 500\npower\nwait 4000\ndump")
    check("power offline: the same page after it", r.shots[0] == r.shots[1] and "wake" in r.out)
    r.done()
    x, y = mid("del")
    mac = field_mac()
    r = Run("power and del", OPEN_FIELD + f"down {x} {y}\nwait 450\npower\nwait 3000\nup\nwait 500\nkeys", mac)
    same("power and del: no deleting after the sleep", mac.lines(), ["tap 500 460", "key delete"])
    same("power and del: the keys are closed", [l for l in r.out if l.startswith("key ")], [])
    r.done()
    mac = FakeMac()
    r = Run("idle", "wait 1200000", mac, env={"SIM_SOCK_MS": "8"})
    check("idle: sleeps after 15 minutes, though the Mac is there", "sleep" in r.out and mac.conns == 2, None, mac.conns)
    r.done()


@test
def leaving():
    """Restart, Power off and Home save the page; the next start shows it before the Mac has said anything."""
    for name, script, code in (("restart", "swipe 900 20 900 320 200\nwait 900\ntap 655 430\nwait 500\ntap 655 430\nwait 900", 11),
                               ("power off", "swipe 900 20 900 320 200\nwait 900\ntap 900 430\nwait 500\ntap 900 430\nwait 900", 12),
                               ("home swipe", "swipe 500 1430 500 1200 100\nwait 900", 13), ("alpine", "tap 60 20\nwait 900", 13)):
        mac = FakeMac()
        r = Run(name, "wait 1500\ntap 500 500\nwait 900\n" + script, mac, code=code)
        want = mac.here.picture("2.0")
        path = os.path.join(r.root, LAST)
        data = open(path, "rb").read() if os.path.exists(path) else b""
        check(f"{name}: the page is kept", data == b"web1 1072 1408\n" + want, None, (len(data), data[:20]))
        check(f"{name}: no half file stays", os.listdir(os.path.join(r.root, "tmp")) == ["web.last"])
        same(f"{name}: only for him", os.stat(path).st_mode & 0o777 if data else None, 0o600)
        mac.stop()
        if name == "restart":
            quiet = FakeMac(lambda c, l: True)  # accepts and says nothing
            r2 = Run("coming back", "wait 300\ndump", quiet, root=r.root)
            check("coming back: the last page at once", r2.view(0) == want)
            r2.done()
            r3 = Run("coming back live", "wait 1500\ndump", FakeMac(), root=r.root)
            check("coming back: then the live one", r3.view(0) == r3.mac.here.picture("2.0") != want)
            r3.done()
            for what, broken in (("cut", data[:5000]), ("other size", data.replace(b"1408", b"1407", 1)), ("no head", b"\n" * 200), ("empty", b"")):
                r4 = Run(f"last page {what}", "wait 300\ndump", FakeMac(lambda c, l: True), root=r.root, files={LAST: broken})
                check(f"last page {what}: not used", r4.view(0)[:134 * 300] == bytes(134 * 300))
                r4.done()
        r.done()


@test
def panel_open():
    """A picture that comes while the Control Panel is up does not draw over it, and is there when it closes."""
    late = []

    def answer(c, l):
        if l == "tap 500 460":
            late.append(threading.Timer(0.6, lambda: c.frame(0, 0, W, H, box(W, H, 0xF0))))
            late[-1].start()
            return True
    mac = FakeMac(answer)
    r = Run("panel", "wait 1500\ntap 500 500\nswipe 900 20 900 320 50\nwait 25000\ndump\ntap 500 900\nwait 1500\ndump", mac, env={"SIM_SOCK_MS": "50"})
    check("panel: not drawn over", r.view(0, 24, 464) != b"" and r.view(0, 0, 20) != box(W, 20, 0xF0))
    check("panel: there when it closes", r.view(1) == box(W, H, 0xF0))
    same("panel: closing it is no tap", mac.lines(), ["tap 500 460"])
    r.done()


# ---- read ahead: `place` and rows for later (companion/SPEC.md section 2) ----
F0 = bytes([0xF0]) * (W // 8)   # one row of the pattern that the rows for later are made of here
SHAKE = "wait 1500\ntap 500 500\nwait 700\ndown 500 900\nwait 60\nmove 500 700\nwait 60\nmove 500 300\nwait 600\ndump\nup\nwait 300"   # pulls the page 900 up; nobody answers


def ahead_mac(send, ahead=True):
    """A Mac that answers a tap (500 460) by `send(conn)`, and never answers a drag: what the screen shows then is what the Kindle has kept."""
    def answer(c, l):
        if l.startswith("drag"):
            return True
        if l == "tap 500 460":
            send(c)
            return True
        return False
    mac = FakeMac(answer, ahead=ahead)
    mac.strips = False
    return mac


@test
def ahead_rows():
    """Rows for later fill the page that a drag shows; an old V, a changed V, L = 0, no place at all: they do not."""
    rows = box(W, H, 0xF0)
    row = lambda r, y: r.view(0, y, y + 1)   # a row of the screen's view
    slow = {"SIM_SOCK_MS": "500"}   # the stand-in gives the Mac this long between two reads: the place is read, and only then the rows
    cases = {
        "old V ignored (the place first, the rows 300 ms later)": (lambda c: (c.line("place 2 0 5376 0 0"), time.sleep(.3), c.rows(1, 1408, rows)), bytes(W // 8), True),
        "kept": (lambda c: c.rows(1, 1408, rows), F0, True),
        "new V kept": (lambda c: (c.line("place 2 0 5376 0 0"), c.rows(2, 1408, box(W, H, 0xCC))), bytes([0xCC]) * (W // 8), True),
        "a new V clears": (lambda c: (c.rows(1, 1408, rows), c.line("place 2 0 5376 0 0")), bytes(W // 8), True),
        "same V, a new place: kept": (lambda c: (c.rows(1, 1408, rows), c.line("place 1 0 5376 10 10")), F0, True),
        "L = 0: nothing is kept": (lambda c: (c.line("place 1 0 0 0 0"), c.rows(1, 1408, rows)), bytes(W // 8), True),
        "no place: ignored": (lambda c: c.rows(1, 1408, rows), bytes(W // 8), False),
        "place with bars over the whole view: ignored": (lambda c: (c.line("place 2 0 5376 700 700"), c.rows(1, 1408, rows)), F0, True),
        "place with junk": (lambda c: (c.line("place 1 0 5376 0"), c.line("place 1 0 5376 0 0 7"), c.line("place 1 0 x 0 0"), c.line("place -1 0 5376 0 0"), c.rows(1, 1408, rows)), F0, True)}
    for name, (send, want, ahead) in cases.items():
        mac = ahead_mac(send, ahead)
        r = Run("ahead rows, " + name, SHAKE, mac, env=slow if name.startswith("old V") else None)
        same(f"ahead rows, {name}: row 600 of the screen (page row 1500)", row(r, 600), want)
        same(f"ahead rows, {name}: the picture at rest above it", r.view(0, 100, 300), page_at(0)[(100 + 900) * 134:(300 + 900) * 134])
        r.done()


@test
def ahead_bars():
    """A bar's rows (T) stay as the rows for later made them, when a picture at rest comes: a site's fixed header is no part of the page."""
    def send(c):
        c.rows(1, 0, box(W, H, 0xF0))
        c.line("place 1 0 5376 100 0")
        c.frame(0, 0, W, H, box(W, H, 0xFF))   # all black
    mac = ahead_mac(send)
    r = Run("ahead bars", "wait 1500\ntap 500 500\nwait 700\ndown 500 600\nwait 60\nmove 500 700\nwait 60\nmove 500 800\nwait 600\ndump\nup\nwait 300", mac)
    # the finger went 200 down: the screen shows the page 300 lower; its rows 0..99 are at the screen's rows 300..399
    row = lambda y: r.view(0, y, y + 1)
    same("ahead bars: under the bar the rows that were sent", row(350), F0)
    same("ahead bars: below the bar the new picture", row(450), bytes([0xFF]) * 134)
    r.done()


@test
def ahead_wrong():
    """Rows for later that break the contract end the connection like any other frame does."""
    f = lambda head, body=b"": head + b"\n" + body
    one = b"a" * 134
    bad = {
        "frame 0 without `ahead`": f(b"frame 0 0 0 1072 1 raw 134", one), "`ahead` and then a line": b"ahead 1 0\nsay x\n", "`ahead` and then another frame": f(b"ahead 1 0\nframe 1 0 0 8 1 raw 1", b"a"),
        "frame 0 too narrow": f(b"ahead 1 0\nframe 0 0 0 1064 1 raw 133", b"a" * 133), "frame 0 at x": f(b"ahead 1 0\nframe 0 8 0 1064 1 raw 133", b"a" * 133),
        "frame 0 at y": f(b"ahead 1 0\nframe 0 0 1 1072 1 raw 134", one), "frame 0 too high": f(b"ahead 1 0\nframe 0 0 0 1072 1409 raw 188806"),
        "frame 0 of the wrong size": f(b"ahead 1 0\nframe 0 0 0 1072 2 raw 134", one), "frame 0 pb too long": f(b"ahead 1 0\nframe 0 0 0 1072 1 pb 2", b"\xff\x00"),
        "two `ahead`": b"ahead 1 0\nahead 1 0\n"}
    names = list(bad)

    def answer(c, l):
        if c.number > len(names):
            return False
        if l.startswith("alpine"):
            c.line("ok")
        elif l == "look":
            c.send(bad[names[c.number - 1]])
        return True
    mac = FakeMac(answer)
    r = Run("ahead wrong", "wait %d\ndump" % (5000 * len(names) + 60000), mac, env={"SIM_SOCK_MS": "8"})
    same("ahead wrong: each one ends its connection", mac.conns, len(names) + 1)
    check("ahead wrong: works after them", r.view(0) == mac.here.picture("2.0"))
    r.done()
    good = FakeMac(lambda c, l: l.startswith("alpine") and c.number == 1 and c.send(b"ok\nahead 1 0\nframe 0 0 0 1072 1 raw 134\n" + one))
    Run("ahead right", "wait 3000", good).done()
    same("ahead right: one connection, no complaint", good.conns, 1)


PAGE = b"".join(drawn(1, k * H, 0, "2.0") for k in range(5))   # the fake page's rows 0 .. 5 views, as one string


def white_rows(r, i):
    """Is the dump's view a whole picture of the page, at some place? Its place, or None where rows are missing (white)."""
    at = PAGE.find(r.view(i))
    return at // (W // 8) if at >= 0 and at % (W // 8) == 0 else None


@test
def ahead_swipes():
    """Three quick swipes in a row over four views show no white row when the Mac has sent rows for later; without them they do."""
    swipe = "swipe 500 1100 500 900 140\n" + "wait 120\ndump\n" * 6 + "wait 2500\n"
    results = {}
    for name, ahead in (("with rows", True), ("without", False)):
        mac = FakeMac(lambda c, l: l.startswith("drag"), ahead=ahead)   # drag answers: none; the Mac says where the page is only at the end of a swipe
        r = Run("ahead swipes, " + name, "wait 1500\n" + swipe * 3 + "dump", mac)
        at = [white_rows(r, i) for i in range(len(r.shots))]
        results[name] = at.count(None)
        if ahead:
            same(f"ahead swipes, {name}: nothing missing in any of {len(at)} pictures", at.count(None), 0)
            check("ahead swipes: the page went over most of its four views", mac.here.y >= 2.5 * H, ">= 3360", mac.here.y)
            check("ahead swipes: it went on by itself, picture after picture", len({a for a in at if a is not None}) >= 12, ">= 12 places", at)
            same("ahead swipes: the last picture is where the Mac is", r.view(len(at) - 1) == page_at(mac.here.y), True)
        r.done()
    check("ahead swipes: without the rows something is white (so the test sees it)", results["without"] > 0, "> 0", results)


@test
def ahead_off():
    """A Kindle that does not ask (`ahead 2`) gets no `place` and no rows from a Mac that would send them; and says it first thing."""
    mac = FakeMac(ahead=True)
    r = Run("ahead off", "wait 1500\nswipe 500 1250 500 650 140\nwait 3000", mac, env={"INK_WEB_AHEAD": "0"})
    check("ahead off: no `ahead` line", not any(l.startswith("ahead") for _, l in mac.said), None, mac.said[:3])
    r.done()
    mac = FakeMac(ahead=True)
    r = Run("ahead on", "wait 1500", mac)
    same("ahead on: the second line is `ahead 2`", [l for _, l in mac.said][:2], ["alpine 1 web 1072 1408", "ahead 2"])
    r.done()


@test
def monkey():
    """Random touches on a Mac that answers everything. Only the sanitizers and the exit codes judge."""
    def part(seed):
        rnd = random.Random(seed)

        def answer(c, l):
            k = rnd.random()
            if l.startswith(("tap", "blur", "key", "page")) and k < 0.4:
                c.line(rnd.choice(("field 1 text", "field 1 password", "field 0", "field 1 area", "say Hello", "saved b.epub", "state loading=1 canread=0", "title " + "\u00e9" * 300)))
            elif k > 0.97:
                c.close()
                return True
            return False
        s = "wait 900\n"
        for _ in range(250):
            x, y, k = rnd.randrange(1072), rnd.choice((rnd.randrange(1448), rnd.randrange(900, 1448))), rnd.random()
            s += (f"tap {x} {y}\nwait {rnd.choice((10, 60, 300, 1200))}\n" if k < 0.75 else f"down {x} {y}\nwait {rnd.randrange(900)}\nup\nwait 50\n" if k < 0.8 else
                  f"swipe {x} {y} {rnd.randrange(1072)} {rnd.randrange(1448)} {rnd.randrange(20, 200)}\nwait 300\n" if k < 0.97 else "wake 300\npower\nwait 2000\n")
        mac = FakeMac(answer)
        r = Run(f"monkey {seed}", s, mac, files=dict(articles(12), **{"bin/books": BOOKS}), code=(0, 11, 12, 13))
        r.done()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(part, range(40, 56)))


@test
def clock():
    """The bar goes on while the Mac is silent, sends pictures, or is not there."""
    bar = "refresh top=0 bottom=39 left=0 right=1071 wf=A2 full=0"
    for name, mac in (("offline", None), ("connected", FakeMac())):
        r = Run("clock " + name, "wait 130000", mac)
        same(f"clock {name}: two minutes, two refreshes", r.refreshes().count(bar) - 1, 2)
        r.done()


@test
def no_shell():
    """Without the bar's files: the whole screen, and the power button leaves, as in Inkwell's apps."""
    mac = FakeMac(lambda c, l: l == "look")
    r = Run("no shell", "wait 1500\ntap 500 500\nwait 300\npower\nwait 500", mac, env={"INK_NO_SHELL": "1"})
    same("no shell: the view is 40 rows higher", mac.said[0][1], "alpine 1 web 1072 1448")
    same("no shell: leaves", (mac.lines(), r.out[-1]), (["tap 500 500"], "exit 0"))
    r.done()


def main():
    global args
    ap = argparse.ArgumentParser()
    ap.add_argument("-j", type=int, default=10)
    ap.add_argument("--shots")
    ap.add_argument("names", nargs="*")
    args = ap.parse_args()
    if args.shots:
        os.makedirs(args.shots, exist_ok=True)
    if not os.path.isfile(SIM):
        sys.exit("build first: apps/build.sh simapp web")
    learn_keys()

    def one(t):
        try:
            t()
        except Exception as e:  # a test that breaks is a failed check, not the end of the others
            import traceback
            check(f"{t.__name__}: ran to its end", False, None, traceback.format_exc()[-900:])
    with ThreadPoolExecutor(args.j) as pool:
        list(pool.map(one, [t for t in TESTS if not args.names or t.__name__ in args.names]))
    print(f"{checks} checks, {len(fails)} failed (self-written)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
