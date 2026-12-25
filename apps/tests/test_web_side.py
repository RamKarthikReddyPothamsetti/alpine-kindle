#!/usr/bin/env python3
"""Web when the Mac's picture lies sideways, and Rotate in the Control Panel (job d19-side-k). Self-written, black box.

    sh apps/build.sh simapp web && python3 apps/tests/test_web_side.py [names...]
    python3 apps/tests/test_web_lock.py apps/tests/test_web_side.py

Uses sim-web and FakeMac like apps/tests/test_web_new.py.  Glass = 1072 x 1448.  Held (page) places are
glass x = 1071 - page y, glass y = page x.
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "apps", "web"), HERE]
import fake_mac  # noqa: E402
from test_harness import load_pgm  # noqa: E402

W, H = 1072, 1448
fake_mac.H = H
from fake_mac import FakeMac  # noqa: E402

SIM = os.path.join(ROOT, "apps", "out", "sim-web")
checks, fails = 0, []
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def check(name, ok, got=None):
    global checks
    checks += 1
    if not ok:
        fails.append(name)
        print(f"FAIL {name}" + ("" if got is None else f": got {str(got)[:700]}"), flush=True)
    return ok


ROW = W // 8


def _bits(mode):
    """Three distinct whole-screen black-and-white pictures, packed one bit a dot (1 = black)."""
    rows = []
    for y in range(H):
        band = (y // 64) & 1
        if mode == 1:  # horizontal stripes
            rows.append((b"\xff" if band == 0 else b"\x00") * ROW)
            continue
        row = bytearray(ROW)
        for xb in range(ROW):
            stripe = ((xb // 8) + (band if mode == 2 else 0)) & 1
            row[xb] = 0xff if stripe == 0 else 0
        rows.append(bytes(row))
    return b"".join(rows)


BITS = [_bits(i) for i in range(3)]
_TAB = [bytes(0 if b & (0x80 >> k) else 255 for k in range(8)) for b in range(256)]
PX = [b"".join(_TAB[b] for b in bits) for bits in BITS]

START = ["state back=0 forward=1 reader=0 canread=1 zoom=2.0 loading=0", "url https://example.com/a", "title A"]
# Lines FakeMac takes and says nothing to: the tests look at what the Kindle said.
QUIET = ("tap", "touch", "page", "drag", "swipe", "back", "forward", "pinch", "go", "type", "key", "blur",
         "save", "zoom", "share", "do", "film", "leave")


def make_mac(more=None, side_at_start=False, first=None):
    """A Mac with a made-up page.  more(conn, line, holder) may deal with a line before this."""
    holder = {}
    if first is None:
        first = 1 if side_at_start else 0

    def answer(c, l):
        if more and more(c, l, holder):
            return True
        word = l.split()[0]
        if word == "alpine":
            c.line("ok", *START)
            return True
        if word == "look":
            c.line(*START)
            if side_at_start:
                c.line("side 1")
            c.frame(0, 0, W, H, BITS[first], code="raw")
            return True
        return word in QUIET
    mac = FakeMac(answer)
    holder["mac"] = mac
    return mac


class Run:
    def __init__(self, name, script, mac=None, rotate_on=False):
        self.root = tempfile.mkdtemp(prefix="web-side-", dir=os.environ.get("TMPDIR"))
        for d in ("bin", "tmp", "mnt/us/documents", "mnt/us/linux", "run/own"):
            os.makedirs(os.path.join(self.root, d))
        if rotate_on:
            with open(os.path.join(self.root, "run", "own", "turned"), "w") as f:
                f.write("1\n")
        lines, dumps = [], []
        for line in script.strip().splitlines():
            if line.startswith("dump"):
                dumps.append(os.path.join(self.root, f"{len(dumps)}.pgm"))
                line = "dump " + dumps[-1]
            lines.append(line)
        env = dict(os.environ, SIM_ROOT=self.root, INK_SHELL_DIR=os.path.join(ROOT, "desk", "out"),
                   INK_SHOT_DIR=self.root, INK_WEB_PORT=str(mac.port if mac else 1), INK_LIVE_PORT="1",
                   SIM_SOCK_MS="25", SIM_TEMP="32")
        env.pop("INK_BAR_STAYS", None)
        p = subprocess.Popen([SIM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, env=env)
        try:
            out, self.err = p.communicate("\n".join(lines) + "\n", timeout=40)
        except subprocess.TimeoutExpired:
            p.kill()
            out, self.err = p.communicate()
        self.out = out.splitlines()
        self.rc = p.returncode
        check(f"{name}: ends well", self.rc == 0 and "runtime error" not in self.err and "Sanitizer" not in self.err
              and "outside the screen" not in self.err, (self.rc, self.err[-500:]))
        self.px = [im[2] if im else b"" for im in map(load_pgm, dumps)]
        self.mac_said = list(mac.said) if mac else []
        self.lines = [l for _, l in self.mac_said]
        self.said = [l for l in self.lines if l.split()[0] not in
                     ("alpine", "ahead", "live", "look", "shown", "touch", "drag")]
        if mac:
            mac.stop()
        shutil.rmtree(self.root, ignore_errors=True)

    def refreshes(self):
        return [f for f in self.out if f.startswith("refresh ")]


def held(x, y):
    return 1071 - y, x


@test
def rotate_at_start_and_again_after_new_link():
    """Rotate on at the start: after ok the Mac is told once; a new link is told again."""
    def more(c, l, h):
        if l.startswith("touch") and not h.get("closed"):
            h["closed"] = True
            c.close()
            return True
        return False
    mac = make_mac(more)
    r = Run("rotate start and new link", "wait 1500\nwait 6000\ntap 500 400\nwait 2000\n", mac, rotate_on=True)
    turns = [(n, l) for n, l in r.mac_said if l.startswith("turn")]
    check("turn 1 told once on the first link and once again on the new link", turns == [(1, "turn 1"), (2, "turn 1")], turns)


@test
def rotate_later():
    """Rotate turned on in InkOS's Control Panel: it closes, and the page turns at once."""
    mac = make_mac()
    r = Run("rotate later", "wait 1500\nswipe 900 10 900 250 200\nwait 900\ntap 354 290\nwait 1400\n", mac)
    turns = [l for l in r.lines if l.startswith("turn")]
    check("turn 1 told once after Rotate in the panel", turns == ["turn 1"], turns)

    mac = make_mac()


@test
def side_then_frame():
    """side 1 then a frame: the screen is exactly that frame; in between it is white."""
    phase = {"n": 0}

    def more(c, l, h):
        if l.startswith("touch"):
            n = phase["n"]
            phase["n"] += 1
            if n == 0:
                c.line("side 1")
                return True
            if n == 1:
                c.frame(0, 0, W, H, BITS[1], code="raw")
                return True
            return True
        return False
    mac = make_mac(more)
    script = ("wait 1500\ntap 500 20\nwait 700\ndump\n"       # our bar up over the upright picture
              "tap 500 300\nwait 800\ndump\n"               # touch: the Mac says side 1, no frame yet
              "tap 600 600\nwait 900\ndump")                # touch: the frame that lies sideways
    r = Run("side then frame", script, mac)
    a, mid, b = r.px
    check("side 1 then a frame: the screen is exactly that frame", b == PX[1])
    check("the bar was up before side 1", a != PX[0] and a != PX[1])
    check("between side 1 and the next frame the screen is white: nothing of the old upright picture is left", len(set(mid)) == 1 and mid != a, len(set(mid)))


@test
def sideways_gestures():
    """Sideways a moving finger sends only touch; a pinch does nothing; Back and Next still work."""
    mac = make_mac(side_at_start=True)
    script = ("wait 1500\ndump\n"
              "down 500 400\nwait 60\nmove 520 470\nwait 60\nmove 620 700\nwait 120\nup\nwait 500\n"
              "slot 0\ndown 300 500\nslot 1\ndown 700 500\nwait 100\n"
              "slot 0\nmove 250 500\nslot 1\nmove 750 500\nwait 150\n"
              "slot 0\nup\nslot 1\nup\nwait 600\ndump")
    r = Run("sideways gestures", script, mac)
    other = [l for l in r.lines if l.split()[0] not in
             ("alpine", "ahead", "live", "look", "shown", "turn", "touch")]
    check("a moving finger sideways sends nothing but touch (no drag, swipe, tap or page)", other == [], other)
    check("a finger that moves sideways does send its touch in glass places", any(l.startswith("touch 500 400") for l in r.lines), r.lines)
    check("pinch sideways sends no pinch line", not any(l.startswith("pinch") for l in r.lines), r.lines)
    check("sideways gestures leave the frame as it was", r.px[0] == PX[1] and r.px[1] == PX[1])

    mac = make_mac(side_at_start=True)
    script = ("wait 1500\ndump\n"
              "swipe 500 30 505 310 150\nwait 800\n"        # down the glass from its top edge: Back
              "swipe 500 1430 505 1150 150\nwait 800\n"     # up the glass from its bottom edge: Next
              "dump")
    r = Run("sideways back and next", script, mac)
    check("Back down the glass from the top edge sends back; Next from the bottom edge sends forward",
          r.said == ["back", "forward"], r.said)
    check("Back and Next sideways do not draw or scroll the picture", r.px[0] == PX[1] and r.px[1] == PX[1])


@test
def sideways_taps():
    """Four corners, middle, top middle and the top and bottom row bands all send tap with glass places."""
    mac = make_mac(side_at_start=True)
    places = [(0, 0), (1071, 0), (0, 1447), (1071, 1447), (536, 724), (536, 20), (500, 60), (500, 1400)]
    script = "wait 1500\ndump\n" + "".join(f"tap {x} {y}\nwait 220\n" for x, y in places) + "wait 300\ndump"
    r = Run("sideways taps", script, mac)
    got = [l for l in r.said if l.startswith("tap ")]
    check("taps sideways: the four corners, middle, top middle and top and bottom rows are tap X Y in glass places",
          got == [f"tap {x} {y}" for x, y in places], got)
    check("taps sideways: none is page up or page down, and the top middle tap opens no bar",
          not any(l.startswith("page") for l in r.said) and r.px[0] == r.px[1] == PX[1], r.said)


@test
def side_zero_then_drag():
    """side 0 then a frame: upright again, and a drag works as before."""
    phase = {"n": 0}

    def more(c, l, h):
        if l.startswith("touch"):
            n = phase["n"]
            phase["n"] += 1
            if n == 0:
                c.line("side 1")
                c.frame(0, 0, W, H, BITS[1], code="raw")
                return True
            if n == 1:
                c.line("side 0")
                c.frame(0, 0, W, H, BITS[2], code="raw")
                return True
            return True
        return False
    mac = make_mac(more)
    script = ("wait 1500\ndump\n"
              "tap 500 300\nwait 900\ndump\n"
              "tap 500 300\nwait 900\ndump\n"
              "down 500 1100\nwait 200\nmove 500 1050\nwait 400\nup\nwait 800\ndump")
    r = Run("side zero then drag", script, mac)
    a, b, c, d = r.px[:4]
    check("side 1 frame, then side 0 frame is upright again", b == PX[1] and c == PX[2], (a == PX[0], b == PX[1], c == PX[2]))
    check("side 0 then a drag sends drag and swipe again", any(l.startswith("drag ") for l in r.lines) and
          any(l.startswith("swipe ") for l in r.lines), r.lines)
    check("the drag moves the picture after side 0", d != c)


@test
def lost_link_while_sideways():
    """The link lost while sideways: ink_side(0), the upright offline page, and upright gestures again."""
    def more(c, l, h):
        if l.startswith("touch"):
            h["mac"].stop()
            return True
        return False
    mac = make_mac(more, side_at_start=True)
    script = "wait 1500\ndump\ntap 500 400\nwait 1400\ndump\nswipe 30 700 300 700 150\nwait 600\n"
    r = Run("lost link sideways", script, mac)
    ref = Run("offline upright reference", "wait 500\ndump", None)
    check("the sideways frame was there before the loss", r.px[0] == PX[1])
    check("after the lost link the offline page is upright, as without a Mac", r.px[1] == ref.px[0])
    check("after the lost link an upright Back swipe (from the left edge) works", r.out[-1:] == ["exit 0"], r.out[-4:])


@test
def panel_sideways():
    """The Control Panel opens while sideways and closes: the sideways picture is back."""
    mac = make_mac(side_at_start=True)
    gx, gy = held(1300, 10)
    ex, ey = held(1300, 260)
    cx, cy = held(700, 900)
    script = (f"wait 1500\ndump\n"
              f"swipe {gx} {gy} {ex} {ey} 200\nwait 1000\ndump\n"
              f"tap {cx} {cy}\nwait 900\ndump")
    r = Run("panel sideways", script, mac)
    before, panel, after = r.px
    check("the panel opens over the sideways frame", before == PX[1] and panel != before)
    check("after the panel closes, the sideways picture is back", after == PX[1])


@test
def live_portrait_box():
    """live X Y W H: a film box as high as it is wide or higher is accepted and not turned."""
    def more(c, l, h):
        if l == "look":
            c.line(*START)
            c.line("live 0 0 1072 1448")
            c.frame(0, 0, W, H, BITS[0], code="raw")
            return True
        return False
    mac = make_mac(more)
    r = Run("portrait live box", "wait 1500\ntap 500 60\nwait 300\ntap 500 1400\nwait 300\ndump", mac)
    check("a portrait full-screen live box is accepted: taps in its top and bottom rows are tap, not page up or down",
          r.said == ["tap 500 60", "tap 500 1400"], r.said)
    check("the page is still the frame the Mac sent", r.px[0] == PX[0])


@test
def sleeps_after_five_minutes():
    """His choice, 25 Dec 2026; Inkwell's apps slept after 15."""
    early, late = (Run(name, "wait 2000\nwait %d\ntap 500 900\nwait 500" % ms) for name, ms in (("280 s", 280000), ("310 s", 310000)))
    check("awake after 280 seconds without a touch", not any(l.startswith("sleep") for l in early.out), early.out[-6:])
    check("asleep after 310", any(l.startswith("sleep") for l in late.out), late.out[-6:])


def main():
    names = sys.argv[1:]
    for t in TESTS:
        if names and t.__name__ not in names:
            continue
        try:
            t()
        except Exception:
            import traceback
            check(f"{t.__name__}: ran to its end", False, traceback.format_exc()[-600:])
    print(f"{checks} checks, {len(fails)} failed (self-written)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
