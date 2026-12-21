#!/usr/bin/env python3
"""Every sentence of desk/SPEC-house.md nos. 1 to 6 and 9 that can be seen from outside, each as its own check.
Runs Desk's Mac stand-in (desk/desk.c with sim.h) through scripted sessions and checks the refresh log, the frames,
the logs and the exit code against the contract, never against the program's pictures. Fast: every simulated session
is short or jumps through long idle times. Standard library only.   python3 desk/test_house_rules.py"""
import os, re, shutil, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "apps", "tests"))
import common

W, H = 1072, 1448
WORK = common.work_dir("house-rules")
EXE, ERR = common.desk_sim(WORK)
SHELL = common.shell_copy(WORK, "pictures")
shutil.copy(os.path.join(common.SHELL_SRC, "house.bin"), SHELL)
APPS = ["/root/apps/" + n for n in ("web", "ai", "books", "notes", "term", "files", "settings", "more")]
CHECKS, FAILS, LAST = 0, 0, ""
RUNS = 0


def check(name, ok, detail=""):
    global CHECKS, FAILS
    CHECKS += 1
    if not ok:
        FAILS += 1
        print("FAIL " + name + "\n      got: " + str(detail)[:1400] + "\n      script: " + LAST, flush=True)
    else:
        print("pass  " + name, flush=True)
    return bool(ok)


def near(t, want, tol=5): return t is not None and abs(t - want) <= tol


class Run:
    def __init__(self, script, folder=None, installed=(), dumps=False):
        global LAST, RUNS
        RUNS += 1
        self.dir = os.path.join(WORK, "run%d" % RUNS); os.makedirs(self.dir, exist_ok=True)
        self.folder = folder or SHELL
        lines = ["installed " + p for p in installed] + script.strip().splitlines()
        self.script = "\n".join(lines) + "\n"
        LAST = self.script.replace("\n", "; ")
        path = os.path.join(self.dir, "script.txt"); open(path, "w").write(self.script)
        env = {**os.environ, "DESK_SIM_SCRIPT": path, "INK_SESSION_DIR": self.dir, "INK_SHOT_DIR": self.dir + "/shots"}
        if dumps: env["DESK_SIM_DUMP"] = self.dir
        p = subprocess.run([EXE, self.folder], env=env, capture_output=True, text=True, timeout=60)
        self.rc, self.out, self.err = p.returncode, p.stdout, p.stderr
        self.screens, self.parts, self.pieces, self.boxes, self.starts, self.ends = [], [], [], [], [], []
        self._pending = []
        self.sleeps, self.wakes, self.lights, self.selfmoves = [], [], [], []
        self.self_rest = []
        self.shots = []
        self.screen_dumps = []
        cur = 0
        for l in self.out.splitlines():
            m = re.match(r"\[ *(-?\d+)\] (.*)$", l)
            if m:
                t, body = int(m[1]), m[2].rstrip(); cur = t
                if (s := re.match(r"screen (\S+) full=(\d) picture=(\S+)(?: dump=(\d+))?", body)):
                    self.screen_dumps.append((t, s[3], s[4]))
                    self.screens.append((t, s[1], int(s[2]), s[3] + (" inv" if " inv=1" in body else "")))
                elif (s := re.match(r"part (\S+) rows=(\d+)-(\d+) what=(\S+)", body)):
                    self.parts.append((t, s[1], int(s[2]), int(s[3]), s[4], "inv" in body))
                elif (s := re.match(r"piece x=(-?\d+) y=(-?\d+) w=(\d+) h=(\d+)", body)):
                    if self._pending:
                        rest, mid = self._pending.pop(0)
                        self.self_rest.append(rest); self.selfmoves.append((t, mid))
                    self.pieces.append((t, int(s[1]), int(s[2]), int(s[3]), int(s[4])))
                elif (s := re.match(r"box (\S+) x=(\d+) y=(\d+) w=(\d+) h=(\d+)", body)):
                    self.boxes.append((t, s[1], int(s[2]), int(s[3]), int(s[4]), int(s[5])))
                elif (s := re.match(r"start (\S+)", body)): self.starts.append((t, s[1]))
                elif body.startswith("shot "): self.shots.append((t, body))
                elif body == "sleep": self.sleeps.append(t)
                elif body == "wake": self.wakes.append(t)
                elif (s := re.match(r"light (-?\d+)", body)): self.lights.append((t, int(s[1])))
                elif body.startswith("touch state saved"): self.ends.append(t)
            elif (m := re.match(r"piece (\d+) moves$", l)):
                self._pending.append((cur, int(m[1])))
        self.moves_log = self.out

    def dump_script(self, name, at_ms):
        path = os.path.join(self.dir, name + ".bit")
        return (at_ms, "dumpd " + path)

    def bits(self, name):
        p = os.path.join(self.dir, name + ".bit")
        return open(p, "rb").read() if os.path.exists(p) else None

    def dump_file(self, ident):
        if ident is None: return None
        p = os.path.join(self.dir, ident + ".bit")
        return common.load_bits(p) if os.path.exists(p) else None

    def screen_dump(self, pic):
        for t, p, ident in self.screen_dumps:
            if p.startswith(pic) and ident:
                return self.dump_file(ident)
        return None


def ev(script):
    return script

def house_copy(tag, mutate=None):
    d = os.path.join(WORK, tag); os.makedirs(d, exist_ok=True)
    data = bytearray(open(os.path.join(common.SHELL_SRC, "house.bin"), "rb").read())
    if mutate: data = mutate(data)
    open(os.path.join(d, "house.bin"), "wb").write(data)
    return d


def main():
    if ERR:
        check("Desk's stand-in builds", False, ERR[-1000:]); return
    # ==================================================== 1. One page
    empty = os.path.join(WORK, "no-house"); os.makedirs(empty, exist_ok=True)
    r = Run("clock 15:42\nafter 1000\n", folder=empty)
    check("1 house.bin missing: says so on stderr and ends with 1 (never 13)", r.rc == 1 and r.err.strip() != "" and r.rc != 13 and "house.bin" in r.err, (r.rc, r.err[-300:]))
    short = house_copy("short-house", lambda d: d[:20])
    r = Run("clock 15:42\nafter 1000\n", folder=short)
    check("1 house.bin too short: stderr and exit 1", r.rc == 1 and r.err.strip() != "" and "damaged" in r.err, (r.rc, r.err[-300:]))
    def bad_box(d):
        struct.pack_into("<i", d, 36, 1064); struct.pack_into("<i", d, 44, 16)  # first digit's box x, w: x + w > 1072
        return d
    r = Run("clock 15:42\nafter 1000\n", folder=house_copy("outside-box", bad_box))
    check("1 house.bin with a box outside the page: stderr and exit 1", r.rc == 1 and r.err.strip() != "" and "damaged" in r.err, (r.rc, r.err[-300:]))
    def bad_dots(d):
        struct.pack_into("<i", d, 52, 900000000)  # first digit box dots far beyond the file
        return d
    r = Run("clock 15:42\nafter 1000\n", folder=house_copy("outside-dots", bad_dots))
    check("1 house.bin with dots outside the file: stderr and exit 1", r.rc == 1 and r.err.strip() != "" and "damaged" in r.err, (r.rc, r.err[-300:]))
    only_house = house_copy("only-house", None)
    r = Run("clock 15:42\napp 0 20\nafter 1000\ntap 134 350\nafter 1500\n", folder=only_house, installed=["/root/apps/web"])
    check("1 Desk needs only house.bin (no old pictures, letters or panel files)", r.rc == 0 and r.starts and r.starts[0][1] == "/root/apps/web", (r.rc, r.starts, r.err[-200:]))

    # ==================================================== 2. Rooms and programs
    rooms = [("Web", "web", "134 350", "/root/apps/web"), ("Sonnet", "ai", "450 350", "/root/apps/ai"),
             ("Books", "books", "108 462", "/root/apps/books"), ("Notes", "notes", "268 462", "/root/apps/notes"),
             ("Terminal", "term", "428 462", "/root/apps/term"), ("Files", "files", "148 588", "/root/apps/files"),
             ("Settings", "settings", "388 588", "/root/apps/settings"), ("More", "more", "443 686", "/root/apps/more")]
    rl = ["clock 15:42"] + ["app 0 10"] * len(rooms)
    now = 0
    for i, (name, n, pos, path) in enumerate(rooms):
        t = 1000 + 1500 * i
        rl += ["after %d" % (t - now), "tap %s" % pos]; now = t
    rl += ["after 1500"]
    r = Run("\n".join(rl), installed=APPS)
    for i, (name, n, pos, path) in enumerate(rooms):
        check("2 a tap in the %s room opens %s" % (name, path), r.rc == 0 and len(r.starts) > i and r.starts[i][1] == path, (r.starts, r.rc))
    r = Run("clock 15:42\napp 0 10\n" + "".join("after 600\ntap %s\n" % p for p in ("268 125", "268 265", "10 100", "150 700")) + "after 1000\n", installed=APPS)
    check("2 a tap on the clock, date, sky or ground does nothing", r.starts == [] and len(r.screens) == 1 and r.rc == 0, (r.starts, r.screens))
    for installed, room_pos, want, what in [
            (["/root/term-small/term", "/usr/local/bin/term"], "428 462", "/root/term-small/term", "Terminal falls back to /root/term-small/term"),
            (["/usr/local/bin/term"], "428 462", "/usr/local/bin/term", "Terminal then falls back to /usr/local/bin/term")]:
        r = Run("clock 15:42\napp 0 10\nafter 1000\ntap %s\nafter 1500\n" % room_pos, installed=installed)
        check("2 %s" % what, r.starts and r.starts[0][1] == want, r.starts)
    r = Run("clock 15:42\n" + "app 0 10\n" * 3 + "after 1000\ntap 428 462\nafter 1500\ntap 108 462\nafter 1500\ntap 388 588\nafter 1500\n",
            installed=["/root/apps/term", "/usr/local/bin/term", "/usr/local/bin/books", "/usr/local/bin/settings"])
    check("2 our Terminal is preferred", len(r.starts) > 0 and r.starts[0][1] == "/root/apps/term", r.starts)
    check("2 Books falls back to /usr/local/bin", len(r.starts) > 1 and r.starts[1][1] == "/usr/local/bin/books", r.starts)
    check("2 Settings falls back to /usr/local/bin", len(r.starts) > 2 and r.starts[2][1] == "/usr/local/bin/settings", r.starts)
    r = Run("clock 15:42\napp 0 10\nafter 1000\ntap 134 350\nafter 1500\n", installed=[])
    check("2 no program at all: a log line and nothing else",
          "no app for Web" in r.out and r.starts == [] and r.rc == 0 and [s for s in r.screens[1:]] == [], (r.screens, r.starts, [l for l in r.out.splitlines() if "no app" in l], r.rc))
    r = Run("clock 15:42\nafter 1000\ntap 443 686\nafter 1500\n", installed=APPS[:-1])
    check("2 More missing: Desk ends with 14 (own-init: Inkwell's home screen), drawing nothing more", r.rc == 14 and r.screens == [(0, *r.screens[0][1:])] and "desk ends with 14" in r.out, (r.rc, r.screens, r.out[-200:]))
    r = Run("clock 15:42\napp 14 200\nafter 1000\ntap 443 686\nafter 1500\n", installed=APPS)
    check("2 More ends with 14: Desk ends with 14 the same way", r.rc == 14 and r.starts and r.starts[0][1] == "/root/apps/more" and len(r.screens) == 1 and "desk ends with 14" in r.out, (r.rc, r.starts, r.screens))
    for code in (10, 11, 12):
        r = Run("clock 15:42\napp %d 200\nafter 1000\ntap 134 350\nafter 1500\n" % code, installed=APPS)
        check("2 an app ending with %d ends Desk with %d" % (code, code), r.rc == code and len(r.screens) == 1 and "desk ends with %d" % code in r.out, (r.rc, r.screens))
    r = Run("clock 15:42\napp 0 200\napp 1 200\napp 13 200\nafter 1000\ntap 134 350\nafter 1500\ntap 450 350\nafter 1500\ntap 268 462\nafter 1500\n", installed=APPS)
    for i, (code, pos) in enumerate(((0, "/root/apps/web"), (1, "/root/apps/ai"), (13, "/root/apps/notes"))):
        check("2 an app ending with %d: Home again (full flash), Desk goes on and ends 0" % code,
              r.rc == 0 and len(r.starts) > i and r.starts[i][1] == pos and len(r.screens) > i + 1 and r.screens[i + 1][1:3] == ("GC16", 1) and r.screens[i + 1][3] == "home" and "desk ends with 0" in r.out, (r.rc, r.starts, r.screens))

    # ==================================================== 3. The clock and the date
    # One run draws Home at several wall-clock times: closing a sheet redraws the page at the new time, no movement.
    def clock_cycle(target_ms):
        return target_ms
    base_start = 5 * 60 * 1000  # 00:05:00
    ev = [(0, "clock 00:05"), (0, "dumpd " + os.path.join(WORK, "c0.bit"))]
    cur_off = 0
    # times only move forward: 00:05 day 0, 12:05 day 0, 13:07 day 0, 01:07 day 1, 11:07 day 1, 11:07 three days later
    targets = [((12 * 60 + 5) * 60000, "c1"), ((13 * 60 + 7) * 60000, "c2"), ((1440 + 67) * 60000, "c3"),
               ((1440 + 11 * 60 + 7) * 60000, "c4"), ((3 * 1440 + 11 * 60 + 7) * 60000, "c5")]
    for i, (target_ms, tag) in enumerate(targets):
        T = 1000 + i * 3000
        new_off = target_ms + 30000 - base_start - (T + 1550)
        assert new_off >= cur_off
        ev += [(T, "swipe 400 10 400 75 260"), (T + 1300, "jump %d" % (new_off - cur_off)),
               (T + 1500, "tap 150 300"), (T + 2000, "dumpd " + os.path.join(WORK, tag + ".bit"))]
        cur_off = new_off
    # build the script with after steps from sorted event times
    lines, now = [], 0
    for t, l in sorted([e for e in ev if e[1] != "clock 00:05"], key=lambda e: e[0]):
        if t > now: lines.append("after %d" % (t - now)); now = t
        lines.append(l)
    lines.append("after 1000")
    r = Run("installed " + APPS[0] + "\nclock 00:05\n" + "\n".join(lines), installed=APPS[1:])
    raw = lambda tag: open(os.path.join(WORK, tag + ".bit"), "rb").read() if os.path.exists(os.path.join(WORK, tag + ".bit")) else None
    c0, c1, c2, c3, c4, c5 = (raw("c%d" % i) for i in range(6))
    def rows_eq(a, b, y0, y1):
        return a is not None and b is not None and all(a[y * 134:(y + 1) * 134] == b[y * 134:(y + 1) * 134] for y in range(y0, y1 + 1))
    check("3 0:05 is 12:05: the page at rest is the same bit for bit", c0 is not None and c0 == c1, "different pictures")
    check("3 13:07 is 1:07: the clock area (rows 0..504) is the same bit for bit", rows_eq(c2, c3, 0, 504), "different clock pictures")
    check("3 and 1:07 is not 11:07 (no zero in front, 12 hours)", not rows_eq(c3, c4, 0, 504), "same pictures")
    def changed_rows_bits(a, b, y0=0, y1=1447):
        if a is None or b is None: return None
        def row(buf, y): return buf[y * 134:(y + 1) * 134]
        rows = [y for y in range(y0, y1 + 1) if row(a, y) != row(b, y)]
        return (rows[0], rows[-1]) if rows else None
    band = changed_rows_bits(c4, c5, 505, 590)
    check("3 the date stands under the clock: a new day changes the date band (rows 505..590) and not the clock", band is not None and rows_eq(c4, c5, 0, 499), band)
    # new minute: only the box of the digit that changed, fast, never a flash; new day also the date
    r = Run("clock 15:42\njump 50000\nafter 12000\n")
    minute_boxes = [p for p in r.pieces if 9500 <= p[0] <= 16000]
    check("3 a new minute redraws one box, in the fast mode, never with a full flash or new screen",
          len(minute_boxes) == 1 and len(r.screens) == 1 and r.screens[0][1:3] == ("GC16", 1) and minute_boxes[0][2:] and minute_boxes[0][1] >= 0
          and minute_boxes[0][4] < 505, (minute_boxes, r.screens))
    r2 = Run("clock 15:49\njump 50000\nafter 12000\n")
    b49 = [p for p in r2.pieces if 9500 <= p[0] <= 16000]
    check("3 a new minute's box covers only the digits that changed (one digit at 15:42 -> 43, two at 15:49 -> 50)",
          len(minute_boxes) == 1 and len(b49) == 1 and (b49[0][3] > minute_boxes[0][3]), (minute_boxes, b49))
    rday = Run("clock 23:59\njump 50000\nafter 12000\n")
    day_boxes = [p for p in rday.pieces if 9500 <= p[0] <= 16000]
    check("3 a new day also redraws the date: the minute's box reaches into the date rows",
          len(day_boxes) == 1 and day_boxes[0][2] + day_boxes[0][4] > 505, day_boxes)
    # while a sheet is open, the new minute waits
    rs = Run("clock 15:42\nafter 1000\nswipe 400 10 400 75 260\nafter 70000\ntap 150 300\nafter 1000\n")
    during = [p for p in rs.pieces if 59000 <= p[0] <= 71000]
    check("3 while a sheet is open the new minute waits: no clock box while the panel is open",
          len(rs.parts) >= 1 and rs.parts[0][4] == "panel" and during == [], (during, rs.parts[:2]))
    # while something moves, the new minute waits (jump the wall clock during Coming Home)
    rm = Run("clock 15:42\nafter 1500\njump 59500\nafter 12000\n")
    clock_boxes = [p for p in rm.pieces if 5000 <= p[0] <= 13000]
    check("3 while the house is moving the new minute waits (a clock box after the movement, not at the jump)",
          len(clock_boxes) >= 1 and clock_boxes[-1][0] > 5000, clock_boxes)

    # ==================================================== 4. Coming Home
    # initial Coming Home: full flash, pieces move, final page = page at rest
    rd = os.path.join(WORK, "rest0.bit")
    script = "clock 15:42\ndumpd %s\nafter 11000\ndumpd %s\nafter 500\nswipe 400 10 400 75 260\nafter 1500\ntap 150 300\nafter 2000\n" % (rd, os.path.join(WORK, "rest1.bit"))
    r = Run(script)
    rrest = r
    b0 = open(rd, "rb").read() if os.path.exists(rd) else None
    b1 = open(os.path.join(WORK, "rest1.bit"), "rb").read() if os.path.exists(os.path.join(WORK, "rest1.bit")) else None
    check("4 start of Desk: a full flash first", r.screens and r.screens[0][1:3] == ("GC16", 1), r.screens[:2])
    check("4 every piece moves once within ten seconds", bool(r.pieces) and r.pieces[-1][0] <= 10500, (r.pieces[:1], r.pieces[-1:] if r.pieces else []))
    # one picture every 167 ms: group boxes of one picture (within 25 ms of each other)
    groups = []
    for p in r.pieces:
        if not groups or p[0] - groups[-1][-1][0] > 25: groups.append([p])
        else: groups[-1].append(p)
    gaps = [b[0][0] - a[0][0] for a, b in zip(groups, groups[1:])]
    check("4 one picture every 167 ms (gaps between pictures are whole multiples of 167 ms)",
          bool(gaps) and all(150 <= g <= 600 and abs(g - round(g / 167) * 167) <= 10 for g in gaps), gaps[:20])
    check("4 then the page is exactly the page at rest", b0 is not None and b0 == b1, (b0 == b1, len(b0 or b'')))
    # back from an app: full flash, movement, rest again
    rd2 = os.path.join(WORK, "rest2.bit"); rd3 = os.path.join(WORK, "rest3.bit")
    script = "clock 15:42\napp 0 300\ndumpd %s\nafter 1000\ntap 134 350\nafter 11000\ndumpd %s\n" % (rd2, rd3)
    r = Run(script, installed=APPS)
    back = [s for s in r.screens if s[0] >= 1000]
    pieces_back = [p for p in r.pieces if p[0] >= 1000]
    b2 = open(rd2, "rb").read() if os.path.exists(rd2) else None; b3 = open(rd3, "rb").read() if os.path.exists(rd3) else None
    check("4 back from an app: a full flash, then every piece moves once, then the page at rest again",
          bool(back) and back[0][1:3] == ("GC16", 1) and bool(pieces_back) and pieces_back[-1][0] <= 1000 + 300 + 10500 and b2 == b3, (back[:2], pieces_back[-1:], b2 == b3))
    # closing a sheet: a normal page change, no movement starts (the swipe and close above)
    close_screens = [s for s in rrest.screens if s[0] >= 11500]
    late_pieces = [p for p in rrest.pieces if p[0] >= 13000]
    check("4 closing a sheet is a normal page change: fast mode, no flash, no movement starts",
          bool(close_screens) and close_screens[0][1:3] == ("A2", 0) and late_pieces == [], (close_screens[:2], late_pieces))

    # ==================================================== 5. At rest
    r = Run("clock 15:42\nmac 1\nafter 150000\n", installed=APPS)
    sm = r.selfmoves
    wait1 = sm[0][0] - r.self_rest[0] if sm and r.self_rest else None
    check("5 at rest one piece moves by itself after 20 to 40 s", bool(sm) and 19000 <= wait1 <= 42000, (sm[:3], r.self_rest[:3]))
    check("5 never the same piece twice in a row", len(sm) >= 2 and all(a[1] != b[1] for a, b in zip(sm, sm[1:])), [x[1] for x in sm])
    gaps5 = [sm[i + 1][0] - sm[i][0] for i in range(len(sm) - 1)]
    check("5 self moves come again after 20 to 40 s at rest (one more picture every so often, never sooner)", len(gaps5) >= 1 and all(19000 <= g <= 45000 for g in gaps5), gaps5)
    # while a sheet is open nothing moves
    rs = Run("clock 15:42\nafter 11000\nswipe 400 10 400 75 260\nafter 80000\ntap 150 300\nafter 2000\n")
    mov = [p for p in rs.pieces if 12000 <= p[0] <= 92000]
    check("5 while a sheet is open nothing moves", bool(rs.parts) and rs.parts[0][4] == "panel" and mov == [], (rs.parts[:2], mov[:3]))
    # a tap on a room while something moves opens the app at once
    r = Run("clock 15:42\napp 0 100\nafter 1500\ntap 134 350\nafter 100\n", installed=APPS)
    pre = [p for p in r.pieces if p[0] <= 1500]
    check("5 a tap on a room while something moves opens the app at once",
          bool(pre) and r.starts and near(r.starts[0][0], 1550, 20) and r.starts[0][1] == "/root/apps/web", (pre[:2], r.starts))
    # until 15 minutes without a touch: no self moves after 15 min (Mac linked so Desk stays awake and does not sleep)
    rlong = Run("clock 15:42\nmac 1\nafter 930000\n", installed=APPS)
    after15 = [x for x in rlong.selfmoves if x[0] > 905000]
    check("5 self moves stop once 15 minutes have passed without a touch", len(rlong.selfmoves) >= 5 and after15 == [], (len(rlong.selfmoves), after15[:3]))
    check("6 while the Mac is linked, the 15 idle minutes do not sleep", rlong.sleeps == [], rlong.sleeps)

    # ==================================================== 6. Sleep
    # power button, light before wake, 6 pictures of falling clock, night house without bar, light 0, sleep, wake
    script = "clock 15:42\nlight 2500\nwake 5000\nafter 11000\nafter 500\npower\nafter 7000\n"
    r = Run(script, dumps=True)
    night_d = r.screen_dump("asleep")
    sl = r.sleeps[0] if r.sleeps else None
    # pictures between power and sleep: groups of piece boxes
    pg = [p for p in r.pieces if sl is not None and 11000 <= p[0] <= sl]
    def bursts(ps):
        g = []
        for p in ps:
            if not g or p[0] - g[-1][-1][0] > 50: g.append([p])
            else: g[-1].append(p)
        return g
    nb = bursts(pg)
    check("6 power button: the clock is taken apart and the lights go out in 6 pictures", len(nb) == 6, [b[0][0] for b in nb])
    night_scr = [s for s in r.screens if s[3].startswith("asleep")]
    check("6 then a full flash shows the house at night", bool(night_scr) and night_scr[0][1:3] == ("GC16", 1), night_scr[:2])
    day_d = r.dump_file("0001")
    night_ink = night_d is not None and any(night_d.row(y)[x] < 128 for y in range(505, 590) for x in range(250, 822))
    no_bar = night_d is not None and day_d is not None and night_d.px[:34 * W] != day_d.px[:34 * W]
    check("6 the night picture has the date and no top bar", night_ink and no_bar, (night_ink, no_bar))
    # light 0 before sleep, light restored after wake, in the right order
    l0 = [l for l in r.lights if l[1] == 0 and sl is not None and l[0] <= sl]
    lr = [l for l in r.lights if l[1] == 2500 and r.wakes and l[0] >= r.wakes[0]]
    check("6 the light goes to 0 before sleep and is restored after the wake",
          bool(l0) and len(r.wakes) == 1 and bool(lr), (r.lights, r.sleeps, r.wakes))
    check("6 after the wake: a full flash with the clock in pieces, then the clock is built and everything moves once",
          len(r.wakes) == 1 and any(s[0] >= r.wakes[0] and s[1:3] == ("GC16", 1) and s[3] == "home" for s in r.screens)
          and any(p[0] >= r.wakes[0] for p in r.pieces), (r.screens[-3:], r.wakes))
    # panel Sleep button
    r = Run("clock 15:42\nwake 5000\nafter 12000\nswipe 400 10 400 75 260\nafter 1200\ntap 207 216\nafter 8000\n")
    check("6 the panel's Sleep button sleeps the same way (night flash, light 0, sleep, wake)",
          len(r.sleeps) == 1 and len(r.wakes) == 1 and any(s[3] == "asleep" for s in r.screens) and any(v == 0 for _, v in r.lights), (r.sleeps, r.wakes, r.screens[-3:], r.lights))
    # 15 minutes without a touch (Mac not linked, not charging)
    r = Run("clock 15:42\nmac 0\nwake 5000\nafter 920000\n", installed=APPS)
    check("6 15 minutes without a touch: Desk sleeps (and not before)",
          len(r.sleeps) == 1 and 899000 <= r.sleeps[0] <= 903000, r.sleeps)
    # not those minutes while the cable is in: battery charging
    r = Run("clock 15:42\nmac 0\nbattery 72 charging\nwake 5000\nafter 920000\n", installed=APPS)
    check("6 while the battery charges, the 15 idle minutes do not sleep", r.sleeps == [], r.sleeps)
    # a power press within 1.5 s after wake is the one that woke it: ignored
    r = Run("clock 15:42\nwake 5000\nwake 3000\nafter 1000\npower\nafter 7800\npower\nafter 1700\npower\nafter 4000\n")
    check("6 a power press within 1.5 s after the wake is ignored; a later one sleeps again",
          len(r.sleeps) == 2 and r.wakes and r.wakes[0] > r.sleeps[0] and r.wakes[0] < r.sleeps[1] and r.sleeps[1] >= 10500 and r.wakes[1] > r.sleeps[1], (r.sleeps, r.wakes))
    # touches from before the wake do nothing
    r = Run("clock 15:42\nwake 5000\napp 0 50\nafter 500\ndown 0 268 700\nafter 500\npower\nafter 8000\nup 0\nafter 500\ntap 134 350\nafter 1500\n", installed=APPS)
    check("6 touches from before the wake do nothing; a new tap after it works",
          [c for _, c in r.starts] == ["/root/apps/web"] and r.starts and r.starts[0][0] >= 9500, r.starts)

    # ==================================================== 9. Dark mode
    r = Run("clock 15:42\nwake 5000\nafter 12000\nswipe 400 10 400 75 260\nafter 1200\ntap 200 150\nafter 800\ntap 150 300\nafter 1000\npower\nafter 6000\n")
    day_inv = [s for s in r.screens if s[3].endswith(" inv")]
    night_inv = [s for s in r.screens if s[3].startswith("asleep") and s[3].endswith(" inv")]
    check("9 the house by day is inverted by dark mode", bool(day_inv), r.screens)
    check("9 the house at night is never inverted by dark mode", any(s[3].startswith("asleep") for s in r.screens) and night_inv == [], r.screens)

    print("%d checks, %d failed" % (CHECKS, FAILS))


if __name__ == "__main__":
    main()
    if FAILS: common.keep_work(WORK); print("work kept in " + WORK)
    sys.exit(1 if FAILS else 0)
