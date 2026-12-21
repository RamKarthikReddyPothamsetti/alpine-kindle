#!/usr/bin/env python3
"""Tests of apps/live.h in the stand-in, with apps/livetest (cd apps && ./build.sh simapp livetest) and a pretend Mac: Web's own line and the line of live.py.
Written by the author of the code, from apps/SPEC-live.md.   test_live_app.py [NAME ...]: all parts side by side, or these."""
import os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SIM = os.environ.get("LIVE_SIM") or os.path.join(ROOT, "apps", "out", "sim-livetest")
W, H, BAR = 1072, 1448, 40
TMP = tempfile.mkdtemp(prefix="live-app-")
FX, FY = (0, 1, 1, 0), (0, 1, 0, 1)

bad = 0
def ok(what, text, more=""):
    global bad
    if not what: bad += 1
    print("%s %s%s" % ("  ok    " if what else "  FAILED", text, "   " + str(more) if more != "" else ""), flush=True)
    return what
def until(test, limit=5.0):
    end = time.monotonic() + limit
    while True:
        value = test()
        if value or time.monotonic() > end: return value
        time.sleep(0.005)

def picture(n, w, h): return [[(x // 16 + n) % 3 == 0 or (y // 8 + n) % 7 == 0 for x in range(w)] for y in range(h)]   # True: black
def field(pic, k):
    out = bytearray()
    for y in range(FY[k], len(pic), 2):
        bits = 0
        for b in pic[y][FX[k]::2]: bits = bits << 1 | b
        out += bits.to_bytes(len(pic[0]) // 16, "big")
    return bytes(out)
def page(x, y, off=0): y += off; return (x // 24 + y // 24) % 5 == 0 or y % 48 < 2

class Mac:
    """The pretend Mac and the stand-in with its script."""
    def __init__(self, script, live=True, **env):
        self.web, self.ear = socket.create_server(("127.0.0.1", 0)), socket.create_server(("127.0.0.1", 0))
        self.lines, self.said, self.calls, self.conn, self.dir = [], [], 0, None, tempfile.mkdtemp(dir=TMP)
        if not live: self.ear.close()
        else: threading.Thread(target=self.listen, daemon=True).start()
        self.p = subprocess.Popen([SIM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(os.environ, INK_SHELL_DIR=os.path.join(ROOT, "desk", "out"), SIM_ROOT=self.dir, SIM_REALTIME="1", SIM_SOCK_MS="0", SIM_TEMP="31",
            INK_WEB_PORT=str(self.web.getsockname()[1]), INK_LIVE_PORT=str(self.ear.getsockname()[1]) if live else "1", **env))
        self.out, self.err = [], []
        for f, to in ((self.p.stdout, self.out), (self.p.stderr, self.err)): threading.Thread(target=lambda f=f, to=to: [to.append(l.rstrip("\n")) for l in f], daemon=True).start()
        self.p.stdin.write(script.replace("@", self.dir + "/") + "\n"); self.p.stdin.close()
        self.t0 = time.monotonic(); self.web.settimeout(10); self.main, _ = self.web.accept(); threading.Thread(target=self.read, args=(self.main, self.said), daemon=True).start()
    def listen(self):
        while True:
            try: conn, _ = self.ear.accept()
            except OSError: return
            self.calls += 1; self.conn = conn; threading.Thread(target=self.read, args=(conn, self.lines), daemon=True).start()
    def read(self, conn, to):
        buf = b""
        while True:
            try: more = conn.recv(65536)
            except OSError: return
            if not more: to.append((time.monotonic(), "(gone)")); return
            *new, buf = (buf + more).split(b"\n"); to += [(time.monotonic(), l.decode()) for l in new]
    def has(self, start, to=None, since=0): return next((l for t, l in (self.lines if to is None else to) if t >= since and l.startswith(start)), None)
    def live(self, *box): self.main.sendall(b"live %d %d %d %d\n" % box)
    def msg(self, kind, body): self.conn.sendall(kind + struct.pack("<I", len(body)) + body)
    def film(self, gen, x, y, w, h, rate=21): self.msg(b"M", struct.pack("<BBBBHHHHHHI", gen, 4, 1, 0, x, y, w, h, rate * 100, 0, 60000))
    def clock(self, gen, ms, paused=0): self.msg(b"C", struct.pack("<BBHI", gen, paused, 0, max(0, int(ms))))
    def field(self, gen, k, ms, dots): self.msg(b"F", struct.pack("<BBHI", gen, k, 0, int(ms)) + dots)
    def shows(self): return [tuple(map(float, l.split()[1:])) for l in list(self.err) if l.startswith("show ")]   # field, its time, the clock, when, how long
    def dump(self, name):
        with open(os.path.join(self.dir, name), "rb") as f: b = f.read()
        return b[len(b) - W * H:]
    def at(self, seconds): time.sleep(max(0, self.t0 + seconds - time.monotonic()))
    def end(self, limit=20):
        try: code = self.p.wait(limit)
        except subprocess.TimeoutExpired: self.p.kill(); code = "it hangs"
        ok(code == 0, "the app ends well", "" if code == 0 else (code, self.err[-12:]))
        ok(not [l for l in self.err if "runtime error" in l or "ERROR" in l or "outside the screen" in l], "no fault found by the checks in the stand-in", [l for l in self.err if "rror" in l][:3] or "")

def region(px, x, y, w, h): return [px[(y + j) * W + x:(y + j) * W + x + w] for j in range(h)]
def is_picture(px, x, y, pic):
    return all(row == bytes(0 if b else 255 for b in line) for row, line in zip(region(px, x, y, len(pic[0]), len(pic)), pic))
def is_page(px, x, y, w, h, off=0): return all(all((px[(BAR + j) * W + i] == 0) == page(i, j, off) for i in range(x, x + w, 3)) for j in range(y, y + h, 3))

BOX = (32, 200, 640, 360)
def begin(m, gen=1, n=0, at=1000):
    """Says the box, answers its `view`, and sends the first picture whole."""
    t = time.monotonic(); m.live(*BOX); ok(until(lambda: m.has("view", since=t)), "the app asks for the box", m.has("view", since=t))
    m.film(gen, BOX[0], BOX[1] + BAR, BOX[2], BOX[3]); p = picture(n, BOX[2], BOX[3]); m.clock(gen, at - 250)
    for k in range(4): m.field(gen, k, at + k * 1000 / 21, field(p, k))
    return p

def part_show():   # the first picture at once and whole, the rest at its turn, nothing beside the box
    m = Mac("wait 1200\ndump @a\nwait 3500\ndump @b\nwait 100"); m.at(.5)
    ok(until(lambda: m.has("live 1")), "the first line"); t0 = time.monotonic(); p = begin(m)
    ok(m.has("view") == "view 32 240 640 360 0 1 21 4", "the view in real rows, the rate by the warmth", m.has("view"))
    n, sent = 4, time.monotonic(); fields = [[field(picture(i, BOX[2], BOX[3]), k) for k in range(4)] for i in range(3)]
    while n < 60:
        ms = 1000 + n * 1000 / 21; time.sleep(max(0, sent + (ms - 1000) / 1000 - .05 - time.monotonic()))   # live.py: about 200 ms before their turn
        if n % 11 == 0: m.clock(1, 750 + (time.monotonic() - sent) * 1000)
        m.field(1, n % 4, ms, fields[n // 4 % 3][n % 4] if n < 56 else field(p, n % 4)); n += 1
    until(lambda: len(m.shows()) >= 60, 2); m.end(); s = m.shows()
    ok(len(s) == 60, "every field is shown", len(s)); ok([int(f[0]) for f in s] == [i % 4 for i in range(len(s))], "in their order")
    ok(s[3][3] - s[0][3] < 60, "the first four at once", "%.0f ms" % (s[3][3] - s[0][3]))
    off = [f[2] - (f[1] - 60) for f in s[6:]]; ok(off and -2 < min(off) and max(off) < 30, "each 60 ms before its time, when the dots set out", "late by %.0f to %.0f ms" % (min(off), max(off)))
    a, b = m.dump("a"), m.dump("b")
    ok(is_picture(b, 32, 240, p), "the last picture stands there, every dot"); ok(is_page(a, 0, 0, W, 190) and is_page(b, 700, 190, 360, 400) and is_page(b, 0, 570, W, 700), "the page around it is not touched")
    state = [l for t, l in m.lines if l.startswith("state")]; ok(len(state) >= 4 and state[-1].startswith("state 60 0 "), "it tells how it goes", state[-3:])
    r = [l for l in m.out if l.startswith("refresh") and "wf=DU" in l]; ok(all("top=240 bottom=599 left=32 right=671" in l for l in r) and len(r) == 60, "refreshes of just the box", (len(r), [l for l in r if "top=240 bottom=599 left=32 right=671" not in l][:3]))

def part_late():   # what comes too late is left out, four at a time; the clock that jumps; a film that is far too fast
    m = Mac("wait 5000"); m.at(.5); begin(m); m.clock(1, 1500); ps = [picture(i, BOX[2], BOX[3]) for i in range(3)]
    until(lambda: len(m.shows()) >= 4)
    for n in range(4, 24): m.field(1, n % 4, 1000 + n * 47.6, field(ps[n // 4 % 3], n % 4))
    until(lambda: len(m.shows()) > 10, 2); time.sleep(.6); s = m.shows(); order = [int(f[0]) for f in s]
    ok(all((b - a) % 4 == 1 for a, b in zip(order, order[1:])), "the order of the fields stays", order)
    late = [f[2] - f[1] + 60 for f in s[5:]]; ok(len(s) < 24 and late and max(late) < 250, "late ones are left out", "%d of 24 shown, late by at most %.0f ms" % (len(s), max(late or [0])))
    ok(until(lambda: any(int(l.split()[2]) > 0 for t, l in m.lines if l.startswith("state")), 2), "and told", [l for t, l in m.lines if l.startswith("state")][-1:])
    for n in range(24, 24 + 200): m.field(1, n % 4, 9000 + n, field(ps[0], n % 4))   # all far ahead: more than it has room for
    ok(until(lambda: int(([l for t, l in m.lines if l.startswith("state")] or ["state 0 0 0"])[-1].split()[2]) > 100, 2), "what it has no room for is left out, the oldest first", [l for t, l in m.lines if l.startswith("state")][-1:])
    m.end()

def part_page():   # the video stops, the finger goes over the page, a sheet comes down, the Mac asks for another box
    m = Mac("wait 1000\ndump @a\nwait 200\ndump @b\nwait 800\nswipe 500 900 500 600 400\nwait 400\ndump @c\nwait 900\nswipe 900 10 900 400 300\nwait 1200\ntap 300 1400\nwait 800\ndump @d"); m.at(.5)
    p = begin(m); m.at(1.1); m.live(0, 0, 0, 0); until(lambda: m.has("view 0 0 0 0")); m.field(1, 0, 1200, field(p, 0)); m.at(1.6)
    ok(m.has("view 0 0 0 0 0 1"), "stopped: the Mac is told"); n = len(m.shows()); ok(n == 4, "nothing is drawn after that", m.err)
    begin(m, gen=2, at=5000); t = time.monotonic(); ok(until(lambda: m.has("view 0 0 0 0", since=t), 3), "the page goes with the finger: it stops by itself")
    ok(until(lambda: m.has("view 32", since=t), 3), "and asks again when the finger has lifted", [l for x, l in m.lines if x > t]); ok(m.has("moved", m.said), "a swipe is no tap")
    begin(m, gen=3, at=9000); t = time.monotonic(); ok(until(lambda: m.has("pause", since=t), 4), "a sheet comes down: pause", [l for x, l in m.lines if x > t]); m.live(0, 0, 0, 0)
    ok(until(lambda: m.has("play", since=t), 4), "it goes up: play"); m.end()
    a, b, c, d = (m.dump(x) for x in "abcd")
    ok(is_picture(a, 32, 240, p), "the film was there"); ok(is_page(b, 0, 0, W, 900) or is_page(c, 0, 0, W, 10), "the page is there again where the film was"); ok(any(is_page(d, 0, 0, W, 900, o) for o in range(250, 350)), "also after the sheet")

def part_mac():   # a Mac that is not there, goes, comes, or talks nonsense
    m = Mac("wait 17000"); m.at(.4); begin(m); until(lambda: len(m.shows()) >= 4); m.conn.close(); ok(until(lambda: m.calls == 2, 5), "the Mac is gone: the app tries again", m.calls)
    ok(until(lambda: m.lines[-1][1].startswith("view 32"), 2), "and asks for the same box", m.lines[-1:])
    old = field(picture(0, 640, 360), 0)
    for text, what in (("a message of an unknown kind", lambda: m.msg(b"Z", b"abc")), ("a length that cannot be", lambda: m.conn.sendall(b"M" + b"\xff" * 4)), ("a field of a wrong size", lambda: (m.film(1, 32, 240, 640, 360), m.field(1, 0, 5, old[:-8])))):
        n = m.calls; what(); ok(until(lambda: m.calls > n, 4.5), text + ": it hangs up")
    m.end()
def part_odd():   # what is allowed but odd: an M for a box of before, one off the screen, old fields, texts of the Video app
    m = Mac("wait 3500\ndump @a"); m.at(.4); t = time.monotonic(); m.live(*BOX); until(lambda: m.has("view", since=t)); f = field(picture(0, 640, 360), 0)
    m.film(1, 32, 640, 640, 360); m.field(1, 0, 5, f); m.msg(b"S", b"\1\0\0\0" + b"\0" * 8 + b"text"); m.msg(b"I", b"a notice"); m.msg(b"E", b"an error"); time.sleep(.3)
    ok(not m.shows(), "a film for another box is not drawn"); ok(m.calls == 1, "and is no mistake"); m.film(2, 32, 240, 640, 360); m.field(1, 0, 5, f); time.sleep(.2); ok(not m.shows(), "old fields are not drawn")
    for k in range(4): m.field(2, k, 5 + k * 47, field(picture(1, 640, 360), k))
    ok(until(lambda: len(m.shows()) == 4), "the right ones are, also before any clock"); m.film(3, 32, 1300, 640, 360); ok(until(lambda: m.has("(gone)"), 2), "a film off the screen: it hangs up"); m.end()
    ok(is_picture(m.dump("a"), 32, 240, picture(1, 640, 360)), "the picture stands")
def part_sleep():   # the power button while a film runs: the line closes first; after the wake there is a new one
    m = Mac("wait 1500\npower\nwait 1500\npower\nwait 2500"); m.at(.4); begin(m); ok(until(lambda: m.has("(gone)"), 4), "it sleeps: the line is closed"); n = len(m.shows()); ok(until(lambda: m.calls == 2, 5), "awake: a new one", m.calls); time.sleep(.5); ok(len(m.shows()) == n and not m.has("view", since=m.lines[-1][0]), "and nothing is drawn until the Mac names a box"); m.end()
def part_none():   # no live.py on the Mac: the page works as before
    m = Mac("wait 1500\ntap 500 500\nwait 800\ndump @a", live=False); m.at(.4); m.live(*BOX); ok(until(lambda: m.has("tap 500 460", m.said), 4), "taps go to the Mac", m.said); m.end(); ok(is_page(m.dump("a"), 0, 0, W, 1300), "the page stays as it is")

PARTS = {k[5:]: v for k, v in list(globals().items()) if k.startswith("part_")}
if __name__ == "__main__":
    args = sys.argv[1:]
    try:
        if len(args) == 1: print(args[0] + ":", flush=True); PARTS[args[0]](); print("%s: %s" % (args[0], "%d FAILED" % bad if bad else "ok")); sys.exit(bad > 0)
        worst = 0
        ps = [(n, subprocess.Popen([sys.executable, os.path.abspath(__file__), n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for n in args or PARTS]
        for n, p in ps: out = p.communicate()[0]; print(out, end=""); worst = worst or p.returncode
        print("test_live_app: %s" % ("FAILED" if worst else "all ok")); sys.exit(worst != 0)
    finally: shutil.rmtree(TMP, ignore_errors=True)
