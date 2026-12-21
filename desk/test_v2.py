#!/usr/bin/env python3
"""End-to-end tests of the top bar and the Control Panel in Desk, and of Home's page changes, on the Mac stand-in
(sim.h). Written from desk/SPEC-house.md nos. 3 and 7 to 9 and from desk/SPEC-1A.md for the panel's places. No design
pictures are used and Chrome is not needed: the bar and the panel are checked by rules (which rows and columns change,
what stays equal, "Sure?" makes the button mostly black, Home leaves the time out of its bar, the panel leaves the
page's margins alone).   ./test_v2.py"""
import os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps", "tests"))
import common

W, H, BAR, ROW = 1072, 1448, 40, 134
tmp = common.work_dir("desk-v2")
exe = shell = None
fails = total = 0
last = ""
APPS = ["/root/apps/" + n for n in ("web", "ai", "books", "notes", "term", "files", "settings", "more")]


def check(name, ok, detail=""):
    global fails, total
    total += 1; fails += not ok
    print(("pass  " if ok else "FAIL  ") + name + ("" if ok else "\n      got: " + str(detail)[:1500] + "\n      repeat: " + last))


OFFSET = 11000  # every session starts after Coming Home has settled (11 s), so the page is at rest; reported times subtract it

def script(clock, events):
    out, now = ["installed " + p for p in APPS] + ["clock " + clock], 0
    for t, line in sorted([e for e in events if e[0] == 0], key=lambda e: e[0]):
        out.append(line)
    pos = sorted([(t + OFFSET, line) for t, line in events if t > 0], key=lambda e: e[0])
    if pos:
        out.append("after %d" % OFFSET); now = OFFSET
        for t, line in pos:
            if t > now: out.append("after %d" % (t - now)); now = t
            out.append(line)
    out.append("after 4000")
    return "\n".join(out) + "\n"


class Run:
    def __init__(self, clock, events):
        self.dir = tempfile.mkdtemp(dir=tmp); self.script = script(clock, events)
        path = os.path.join(self.dir, "script.txt"); open(path, "w").write(self.script)
        global last
        last = "script: " + self.script.replace("\n", "; ")
        try:
            r = subprocess.run([exe, shell], env={**os.environ, "DESK_SIM_SCRIPT": path, "DESK_SIM_DUMP": self.dir,
                                                 "INK_SHOT_DIR": self.dir + "/shots"}, capture_output=True, text=True, timeout=120)
            self.rc, self.out, self.err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            self.rc, self.out, self.err = None, "", "timed out"
        self.ev = []
        for line in self.out.splitlines():
            m = re.match(r"\[ *(-?\d+)\] (.*)$", line)
            if not m: continue
            t, body = int(m.group(1)), m.group(2).rstrip()
            if (s := re.match(r"screen (\S+) full=(\d) picture=(.*?)(?: dump=(\d+))?$", body)):
                self.ev.append((t, "screen", {"mode": s[1], "full": int(s[2]), "pic": s[3], "dump": s[4]}))
            elif (s := re.match(r"part (\S+) rows=(\d+)-(\d+) what=(\S+)(?: dump=(\d+))?$", body)):
                self.ev.append((t, "part", {"mode": s[1], "a": int(s[2]), "b": int(s[3]), "what": s[4], "dump": s[5]}))
            elif (s := re.match(r"light (\d+)$", body)): self.ev.append((t, "light", {"v": int(s[1])}))
            elif (s := re.match(r"save light (\d+)$", body)): self.ev.append((t, "save", {"v": int(s[1])}))
            elif (s := re.match(r"wifi (on|off)$", body)): self.ev.append((t, "wifi", {"v": s[1]}))
            elif body in ("sleep", "wake"): self.ev.append((t, body, {}))
            elif (s := re.match(r"start (\S+)", body)): self.ev.append((t, "start", {"cmd": s[1]}))
            elif body.startswith("shot "): self.ev.append((t, "shot", {"ok": not body.startswith("shot failed")}))
            elif body.startswith("touch state saved"): self.ev.append((t, "end", {}))
        self.ev = common.by_landing(self.script, self.ev)
        self.ev = [(t - OFFSET if t >= OFFSET else t, k, f) for t, k, f in self.ev]

    def of(self, kind): return [(t, f) for t, k, f in self.ev if k == kind]
    @property
    def screens(self): return [(t, f["mode"], f["full"], f["pic"]) for t, f in self.of("screen")]
    @property
    def parts(self): return [(t, f["a"], f["b"], f["what"]) for t, f in self.of("part")]
    @property
    def lights(self): return [(t, f["v"]) for t, f in self.of("light")]
    @property
    def saves(self): return [(t, f["v"]) for t, f in self.of("save")]
    @property
    def wifi(self): return [(t, f["v"]) for t, f in self.of("wifi")]
    @property
    def starts(self): return [(t, f["cmd"]) for t, f in self.of("start")]
    @property
    def shots(self): return [(t, f["ok"]) for t, f in self.of("shot")]
    def saved_after_each_light(self, t0=0, t1=10 ** 9):
        seq = [(k, f["v"]) for t, k, f in self.ev if k in ("light", "save") and t0 <= t <= t1]
        ok, i = True, 0
        while i < len(seq):
            if seq[i][0] != "light" or i + 1 >= len(seq) or seq[i + 1] != ("save", seq[i][1]): return False
            i += 2
        return ok
    def dump(self, ident):
        if ident is None: return None
        p = os.path.join(self.dir, ident + ".bit")
        return common.load_bits(p) if os.path.exists(p) else None
    def dump_at(self, kind, when, what=None):
        for t, k, f in self.ev:
            if k == kind and abs(t - when) <= 2 and (what is None or f.get("what") == what): return self.dump(f.get("dump"))
        return None
    def screen0(self): return self.screen_at(0)
    def screen_at(self, when):
        for t, k, f in self.ev:
            if k == "screen" and t == when: return self.dump(f.get("dump"))
        return None
    def info(self): return "rc=%s\n      script: %s\n      output: %s\n      stderr: %s" % (self.rc, self.script.replace("\n", "; "), self.out[-1200:], self.err[-600:])


def same(a, b):
    return a is not None and b is not None and a.px == b.px

def same_bar(a, b):
    return a is not None and b is not None and all(a.row(y) == b.row(y) for y in range(BAR))

def near(t, want, tol=2): return t is not None and abs(t - want) <= tol

def ink(d, x0, x1, y0=0, y1=33):
    return d is not None and any(d.row(y)[x] < 128 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))

def bar_ok(d, home=True):
    """SPEC-house 7: InkOS left, time middle (left out on Home), icons right, no date/percentage/note."""
    if d is None: return False
    ok = ink(d, 0, 170) and ink(d, 850, 1071) and not ink(d, 170, 450)
    return ok and (not ink(d, 300, 772) if home else ink(d, 300, 772))

def region_equal(a, b, x0, x1, y0, y1):
    return a is not None and b is not None and all(a.row(y)[x0:x1 + 1] == b.row(y)[x0:x1 + 1] for y in range(y0, y1 + 1))

def same_outside(a, b, y0, y1, x0=0, x1=W - 1):
    if a is None or b is None: return False
    for y in range(H):
        ra, rb = a.row(y), b.row(y)
        if y0 <= y <= y1:
            if ra[:x0] != rb[:x0] or ra[x1 + 1:] != rb[x1 + 1:]: return False
        elif ra != rb: return False
    return True

def black_frac(d, x0, y0, x1, y1):
    if d is None: return 0.0
    n = sum(1 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if d.row(y)[x] < 128)
    return n / ((x1 - x0 + 1) * (y1 - y0 + 1))

def panel_ok(name, d, base):
    """SPEC-house 8: covers rows 64..503, leaves columns 0..23 and 1048..1071 as the page has them; drawn black on white."""
    if d is None or base is None: return check(name, False, 'two dumps', 'a dump is missing')
    outside = same_outside(d, base, 64, 503, 24, 1047) and region_equal(d, base, 0, 23, 64, 503) and region_equal(d, base, 1048, W - 1, 64, 503)
    black = sum(1 for y in range(64, 504) for x in range(24, 1048) if d.row(y)[x] < 128)
    white = sum(d.row(y)[24:1048].count(255) for y in range(64, 504))
    return check(name, outside and black > 1000 and white > 1000, f'outside {outside}, black {black}, white {white} (want page and margins as before, drawn panel inside)')


FAST, FLASH = ("A2", 0), ("GC16", 1)
A = "home"
# grid points (screen px / 2)
OPEN = lambda t: (t, "swipe 400 10 400 75 260")        # opens the panel at t + 200
ABOVE, TITLE, BELOW = (100, 10), (268, 40), (268, 300)
SL = lambda L: (82 + 34 * L, 80)
WIFI_CELL = (100, 150)
CLEAN, SLEEP, RESTART, POWEROFF, BTN_GAP = (85, 216), (207, 216), (329, 216), (451, 216), (145, 216)
SCREENSHOT = (400, 150)
LIGHT_OF = [0, 41, 164, 369, 655, 1024, 1474, 2007, 2621, 3317, 4095]
def tap(t, g): return (t, "tap %d %d" % g)
def END(t): return (t, "light 3238")


def main():
    global exe, shell
    exe, err = common.desk_sim(tmp)
    check("the sim builds with -Wall -Wextra -Werror and the sanitizers", not err, err[-2000:])
    if err: return
    shell = common.shell_copy(tmp, "pictures")
    shutil.copy(os.path.join(common.SHELL_SRC, "house.bin"), shell)

    # ==================================================== SPEC-house 7: the top bar
    r = Run("15:42", [(0, "battery 72"), (65000, "light 3238")])
    d0 = r.screen0()
    check("7 first screen is Home with a full flash", r.screens == [(0, *FLASH, A)], r.screens)
    check("7 Home bar: InkOS left, icons right, no time in the middle, no date/percentage, rows 0..39", bar_ok(d0, home=True), r.info())
    check("7 Home leaves the time out: a new minute starts no screen refresh and no bar refresh",
          r.screens == [(0, *FLASH, A)] and r.parts == [], (r.screens, r.parts))

    r = Run("15:42", [(0, "app 0 100"), tap(1000, (134, 350)), (2200, "battery 50"), (2700, "light 3238")])
    base = r.screen0()
    bar_b = [x for x in r.of("part") if x[1]["what"] == "bar"]
    check("7 a battery change while Home sits refreshes only the bar: rows 0..39, A2, within about a second",
          len(bar_b) == 1 and (bar_b[0][1]["a"], bar_b[0][1]["b"], bar_b[0][1]["mode"]) == (0, 39, "A2") and 2200 <= bar_b[0][0] <= 3450, r.parts)
    db = r.dump(bar_b[0][1]["dump"]) if bar_b else None
    check("7 ... the bar still has InkOS and no time on Home, and the status only changes the right cluster",
          bar_ok(db, home=True) and region_equal(base, db, 0, 900, 0, 33) and not region_equal(base, db, 900, 1071, 0, 33), r.info())

    r = Run("15:42", [(0, "app 0 100"), tap(1000, (134, 350)), (5000, "battery 50"), (9000, "battery 72"), (13000, "wifi 0"), (17000, "wifi 1"), (21000, "mac 0"), (25000, "mac 1"), END(26000)])
    base = r.screen0()
    seen = {t0: [p for p in r.of("part") if t0 <= p[0] <= t0 + 1300 and p[1]["what"] == "bar"] for t0 in (5000, 9000, 13000, 17000, 21000, 25000)}
    check("7 six status changes on Home: one bar refresh (rows 0..39) each, nothing else", all(len(v) == 1 for v in seen.values())
          and len([p for p in r.of("part") if p[1]["what"] == "bar"]) == 6, r.parts)
    ds = {t0: r.dump(v[0][1]["dump"]) for t0, v in seen.items() if v}
    check("7 battery/wifi/mac changes alter the right cluster only; returning to the old value restores the exact bar",
          same_bar(ds.get(9000), base) and same_bar(ds.get(17000), base) and same_bar(ds.get(25000), base) and
          all(region_equal(base, ds[t], 0, 900, 0, 33) and not region_equal(base, ds[t], 900, 1071, 0, 33) for t in (5000, 13000, 21000)), r.info())

    r = Run("15:42", [(5000, "battery 72"), (9000, "wifi 1"), (13000, "mac 1"), (17000, "light 3238")])
    check("7 setting the same values again makes no bar refresh", r.parts == [] and r.screens == [(0, *FLASH, A)], r.parts)
    r = Run("15:42", [(5000, "battery 50"), (10000, "battery 50 charging")])
    bars = [p for p in r.of("part") if p[1]["what"] == "bar"]
    check("7 charging adds the bolt: a charging flag change makes one bar refresh",
          len(bars) == 2 and all(0 <= p[0] <= 11000 for p in bars), r.parts)

    # ==================================================== SPEC-house 8: the Control Panel
    r = Run("15:42", [OPEN(1000)])
    base = r.screen0()
    check("8 a swipe down from the bar's right half opens the panel at the moment 100 px are reached (1200): rows 64..503, A2",
          len(r.parts) == 1 and near(r.parts[0][0], 1200) and r.parts[0][1:] == (64, 503, "panel") and r.of("part")[0][1]["mode"] == "A2", r.parts)
    check("8 opening is no page change and never flashes", r.screens == [(0, *FLASH, A)], r.screens)
    check("8 the opening finger moving through the slider band changes no brightness", r.lights == [], r.lights)
    op = r.dump(r.of("part")[0][1]["dump"])
    panel_ok("8 the panel covers rows 64..503 and leaves columns 0..23 and 1048..1071 as the page has them", op, base)
    check("8 the bar is still Home's (no time) and rows outside the panel are the page", bar_ok(op, home=True) and same_outside(op, base, 64, 503, 24, 1047), r.info())

    for a, b, ms, what in [((358, 59), (358, 124), 260, "px x 716 opens"), ((357, 59), (357, 124), 260, "px x 714 does not open")]:
        r = Run("15:42", [(1000, "swipe %d %d %d %d %d" % (a + b + (ms,)))])
        check("8 opening zone: landing at grid %s (%s)" % (a, what), len(r.parts) == (1 if "opens" in what else 0), r.parts)
    r = Run("15:42", [(1000, "swipe 400 10 400 59 980")])
    check("8 lifting 98 px below the landing opens nothing", r.parts == [] and r.screens == [(0, *FLASH, A)], r.parts)

    # Slider (SPEC-house 8 places; SPEC-v2 4 values)
    r = Run("15:42", [OPEN(1000), tap(2500, SL(3)), tap(4000, ABOVE), OPEN(5500)])
    check("8 slider tap at stop 3 writes and saves 369 once", r.lights == [(2500, 369)] and r.saves == [(2500, 369)] and r.saved_after_each_light(), (r.lights, r.saves))
    sl = [x for x in r.of("part") if x[1]["what"] == "slider"]
    check("8 ... refreshes only rows 102..247 (what=slider)", len(sl) == 1 and (sl[0][1]["a"], sl[0][1]["b"]) == (102, 247) and near(sl[0][0], 2500, 20), sl and [(x[0], x[1]) for x in sl])
    op2 = [x for x in r.of("part") if x[1]["what"] == "panel"]
    d_open = r.dump(op2[0][1]["dump"]) if op2 else None
    d_sl = r.dump(sl[0][1]["dump"]) if sl else None
    base = r.screen0()
    check("8 the slider tap changes only rows 102..247 of the panel, margins and bar stay", same_outside(d_open, d_sl, 102, 247, 24, 1047) and
          region_equal(base, d_sl, 0, 23, 64, 503) and region_equal(base, d_sl, 1048, W - 1, 64, 503), r.info())
    d_reopen = r.dump(op2[1][1]["dump"]) if len(op2) > 1 else None
    check("8 the brightness stays: closing and opening again shows the same slider level", same(d_reopen, d_sl), (d_reopen is None, d_sl is None))

    r = Run("15:42", [OPEN(1000), tap(2500, (14, 80)), tap(4000, (521, 80))])
    check("8 slider ends: left end 0, right end clamps to 10, both saved", r.lights == [(2500, 0), (4000, 4095)] and [v for _, v in r.saves] == [0, 4095] and r.saved_after_each_light(), (r.lights, r.saves))
    r = Run("15:42", [OPEN(1000)] + [tap(2500 + 1500 * i, (gx, 80)) for i, gx in enumerate([98, 99, 132, 133, 405, 404])])
    check("8 between stops the level rounds to the nearest (half way up): 0, 41, -, 164, 4095, 3317",
          [v for _, v in r.lights] == [0, 41, 164, 4095, 3317] and [v for _, v in r.saves] == [0, 41, 164, 4095, 3317] and r.saved_after_each_light(), (r.lights, r.saves))
    check("8 ... one slider refresh per change, none for the tap that kept the level",
          [p[0] for p in r.of("part") if p[1]["what"] == "slider"] == [2500, 4000, 7000, 8500, 10000], r.parts)
    r = Run("15:42", [OPEN(1000), tap(2500, SL(9))])
    check("8 a slider tap on the level already shown writes, saves and refreshes nothing", r.lights == [] and r.saves == [] and [p[1]["what"] for p in r.of("part")] == ["panel"], (r.lights, r.saves, r.parts))
    r = Run("15:42", [OPEN(1000), (2500, "swipe 99 80 450 80 1000"), (5000, "swipe 450 80 14 80 1000")])
    up = [(t, v) for t, v in r.lights if t < 5000]; down = [(t, v) for t, v in r.lights if t >= 5000]
    sl_up = [p[0] for p in r.of("part") if p[1]["what"] == "slider" and p[0] < 5000]
    check("8 dragging right starts at 41, ends at 4095, never back, refreshes never overlap", up[:1] == [(2500, 41)] and up[-1][1] == 4095 and
          all(v in LIGHT_OF for _, v in up) and all(a[1] <= b[1] for a, b in zip(up, up[1:])) and len(sl_up) >= 2 and all(b - a >= 212 for a, b in zip(sl_up, sl_up[1:])), up)
    check("8 dragging left ends at 0, never back up, every value saved", down and down[-1][1] == 0 and all(a[1] >= b[1] for a, b in zip(down, down[1:])) and r.saved_after_each_light(), down)

    # Wi-Fi and Screenshot
    r = Run("15:42", [OPEN(1000), tap(2500, WIFI_CELL), tap(4000, WIFI_CELL), tap(5500, WIFI_CELL), tap(7000, ABOVE), OPEN(8500)])
    check("8 Wi-Fi switch turns off, on, off; each refreshes rows 250..363 (what=switch)",
          r.wifi == [(2500, "off"), (4000, "on"), (5500, "off")] and [p[0] for p in r.of("part") if p[1]["what"] == "switch"] == [2500, 4000, 5500], (r.wifi, r.parts))
    d_open = r.dump([p for p in r.of("part") if p[1]["what"] == "panel"][0][1]["dump"])
    sw = [p for p in r.of("part") if p[1]["what"] == "switch"]
    d_off = r.dump(sw[0][1]["dump"]) if sw else None
    check("8 a Wi-Fi toggle changes only rows 250..363 and does not redraw the bar", same_outside(d_open, d_off, 250, 363, 24, 1047) and
          not [p for p in r.of("part") if p[1]["what"] == "bar"], r.parts)
    d_re = [p for p in r.of("part") if p[1]["what"] == "panel"]
    check("8 wifi.off is remembered: opening again shows Wi-Fi off (same panel as after the last off)", same(r.dump(d_re[1][1]["dump"]), d_off), r.info())
    r = Run("15:42", [OPEN(1000), tap(2500, SCREENSHOT)])
    check("8 the Screenshot button (x >= 536, y 250..363) closes the panel, takes a picture and shows the note",
          r.wifi == [] and [p[1]["what"] for p in r.of("part")] == ["panel", "bar", "bar"] and len(r.shots) == 1 and r.shots[0][1] and
          [s[1:] for s in r.screens] == [(*FLASH, A), (*FAST, A)], (r.wifi, r.parts, r.shots, r.screens))

    # Clean screen, Sleep, Restart, Power off
    r = Run("15:42", [OPEN(1000), tap(2500, CLEAN), tap(4500, ABOVE)])
    check("8 Clean screen flashes the whole screen as it is (home+panel) and leaves the panel open",
          r.screens == [(0, *FLASH, A), (2500, *FLASH, A + "+panel"), (4500, *FAST, A)], r.screens)
    d_clean = r.dump_at("screen", 2500)
    d_open = r.dump_at("part", 1200, "panel")
    check("8 Clean screen changes no dot: the flashed screen equals the open panel", same(d_clean, d_open), (d_clean is None, d_open is None))

    r = Run("15:42", [(0, "wake 5000"), OPEN(1000), tap(2500, SLEEP), tap(10500, (134, 350))])
    sl = [t for t, _ in r.of("sleep")]; wk = [t for t, _ in r.of("wake")]
    asleep_s = [s for s in r.screens if s[3] == "asleep"]
    check("8 Sleep: the house at night with a full flash, no top bar (night house)",
          bool(asleep_s) and asleep_s[0][1:3] == ("GC16", 1) and not bar_ok(r.dump_at("screen", asleep_s[0][0]), home=True), r.screens)
    check("8 Sleep: light 0 before sleep, light restored after the wake (3238), never saved as 0",
          len(sl) == 1 and len(wk) == 1 and abs(wk[0] - sl[0] - 5000) <= 50 and [v for _, v in r.lights] == [0, 3238]
          and 0 not in [v for _, v in r.saves], (r.lights, r.saves, sl, wk))
    home_after = [s for s in r.screens if wk and s[0] >= wk[0]]
    check("8 after the wake: full flash with Home, then the panel is closed (the Web tap starts Web)",
          bool(home_after) and home_after[0][1:] == (*FLASH, A) and r.starts == [(10500, "/root/apps/web")], (r.screens, r.starts))
    check("8 nothing refreshes between sleep and wake", bool(sl and wk) and not [x for x in r.ev if x[1] in ("screen", "part") and sl[0] <= x[0] < wk[0]], r.ev[-5:])

    for btn, code, name, reg in [(RESTART, 11, "Restart", (548, 366, 767, 495)), (POWEROFF, 12, "Power off", (792, 366, 1011, 495))]:
        r = Run("15:42", [OPEN(1000), tap(2500, btn), tap(4000, btn)])
        op = r.dump_at("part", 1200, "panel"); armed = r.dump_at("part", 2500, "buttons")
        check("8 %s: the first tap arms it (rows 366..495, what=buttons)" % name,
              [p[1]["what"] for p in r.of("part")] == ["panel", "buttons"] and near(r.of("part")[1][0], 2500, 20), r.parts)
        check("8 %s armed (\"Sure?\") makes the button mostly black, changes only the button band" % name,
              black_frac(armed, *reg) > 0.5 and black_frac(op, *reg) < 0.3 and same_outside(armed, op, 366, 495, 24, 1047), (round(black_frac(armed, *reg), 3), round(black_frac(op, *reg), 3)))
        check("8 %s: a second tap ends Desk with exit code %d, drawing nothing more" % (name, code),
              r.rc == code and len([x for x in r.ev if x[1] in ("screen", "part")]) == 3, (r.rc, r.screens, r.parts))
    r = Run("15:42", [OPEN(1000), tap(2500, RESTART), tap(4000, BTN_GAP), tap(5500, RESTART), tap(7000, POWEROFF)])
    bt = [p for p in r.of("part") if p[1]["what"] == "buttons"]
    check("8 another landing disarms and redraws the band; Restart then arms again; a tap on Power off only disarms",
          len(bt) == 4 and [(near(p[0], 4000, 20), near(p[0], 5500, 20), near(p[0], 7000, 20)) for p in bt[1:]] == [(True, False, False), (False, True, False), (False, False, True)]
          and r.rc == 0 and black_frac(r.dump(bt[2][1]["dump"]), 548, 366, 767, 495) > 0.5, (r.parts, r.rc))
    r = Run("15:42", [OPEN(1000), tap(2500, RESTART), tap(9000, RESTART)])
    bt = [p for p in r.of("part") if p[1]["what"] == "buttons" and p[0] <= 10000]
    check("8 5000 ms passing disarms Restart, and a later tap arms it again instead of restarting",
          len(bt) == 3 and 7400 <= bt[1][0] <= 8600 and near(bt[2][0], 9000, 20) and r.rc == 0, (r.parts, r.rc))

    # Closing the panel
    for p, what in [(ABOVE, "above the panel"), (TITLE, "on its title bar"), (BELOW, "below it")]:
        r = Run("15:42", [OPEN(1000), tap(2500, p)])
        check("8 a landing %s closes the panel as a normal page change (Home, A2), and the page returns exactly" % what,
              r.screens == [(0, *FLASH, A), (2500, *FAST, A)] and same(r.dump_at("screen", 2500), r.screen0()) and r.lights == [] and r.wifi == [], (r.screens, r.parts))
    r = Run("15:42", [OPEN(1000), tap(2500, (134, 350))])
    check("8 while the panel is open the room under a close tap does not open: only the panel closes",
          r.screens == [(0, *FLASH, A), (2500, *FAST, A)] and r.starts == [], (r.screens, r.starts))
    r = Run("15:42", [OPEN(1000), tap(62000, QUIT := (100, 10)), (64000, "light 3238")])
    check("8 Home leaves the time out: with the panel open past a new minute no bar refresh; closing shows Home",
          [s[1:] for s in r.screens] == [(*FLASH, A), (*FAST, A)] and not [p for p in r.of("part") if p[1]["what"] == "bar"], (r.screens, r.parts))

    # Flash rule: opening a sheet does not count; closing counts as a page change; every 12th change flashes.
    ev = []
    for k in range(12):
        ev += [OPEN(1000 + 3000 * k), tap(2500 + 3000 * k, ABOVE)]
    r = Run("15:42", ev)
    kinds = [(s[1], s[2]) for s in r.screens[1:]]
    check("8 twelve panel opens and closes: the 12th close flashes, the others are fast, opens never flash",
          len(kinds) == 12 and all(k == (FLASH if n == 12 else FAST) for n, k in enumerate(kinds, 1)) and
          len([p for p in r.of("part") if p[1]["what"] == "panel"]) == 12, (kinds, r.parts))

    # Dump numbering
    r = Run("15:42", [OPEN(1000), tap(2500, SL(3)), tap(4000, ABOVE)])
    dumps = [f["dump"] for _, k, f in r.ev if k in ("screen", "part")]
    check("8 every refresh line carries dump=0001, 0002, ... in order and each file has 194032 bytes",
          dumps[:4] == ["%04d" % (i + 1) for i in range(4)] and all(os.path.getsize(os.path.join(r.dir, n + ".bit")) == 194032 for n in dumps[:4] if os.path.exists(os.path.join(r.dir, n + ".bit"))), dumps)

    print("%d checks, %d failed" % (total, fails))


if __name__ == '__main__':
    main()
    if fails: common.keep_work(tmp); print("scripts and dumps kept in " + tmp)
    sys.exit(1 if fails else 0)
