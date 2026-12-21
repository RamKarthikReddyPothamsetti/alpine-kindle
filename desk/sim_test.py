#!/usr/bin/env python3
"""Runs the whole of desk.c on the Mac (sim.h stands in for the Kindle) through scripted sessions and compares
what reached the screen with what desk/SPEC-house.md says. Written from the contract, not from the program's output.
The pictures come from a copy of desk/out without glance.bit.   ./sim_test.py"""
import os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps", "tests"))
import common
tmp = common.work_dir("sim-test")
exe, err = common.desk_sim(tmp)
if err: print("FAIL  Desk's stand-in builds\n      expected: no message, got: " + err[-2000:] + "\n1 checks, 1 failed"); sys.exit(1)
shell = common.shell_copy(tmp, "pictures")
shutil.copy(os.path.join(common.SHELL_SRC, "house.bin"), shell)
last = ""
# Grid dots of the middle of every room (house_places.h: px / 2).
P = {"Web": "134 350", "Sonnet": "450 350", "Books": "108 462", "Notes": "268 462", "Terminal": "428 462",
     "Files": "148 588", "Settings": "388 588", "More": "443 686",
     "Clock": "268 125", "Date": "268 265", "Sky": "10 100", "Ground": "150 700"}
APP = {"Web": "web", "Sonnet": "ai", "Books": "books", "Notes": "notes", "Terminal": "term", "Files": "files",
       "Settings": "settings", "More": "more"}

def run(script, *installed):
    global last
    script = script.strip() + "\n"
    last = script.replace("\n", "; ")
    path = tmp + "/script.txt"; open(path, "w").write("".join("installed %s\n" % p for p in installed) + script)
    r = subprocess.run([exe, shell], env={**os.environ, "DESK_SIM_SCRIPT": path, "INK_SHOT_DIR": tmp + "/shots"}, capture_output=True, text=True)
    screens = [(int(t), w, int(f), p) for t, w, f, p in re.findall(r"\[ *(\d+)\] screen (\S+) full=(\d) picture=(.+)", r.stdout)]
    starts = [(int(t), c) for t, c in re.findall(r"\[ *(\d+)\] start (\S+)", r.stdout)]
    end = [int(t) for t in re.findall(r"\[ *(\d+)\] touch state saved", r.stdout)]
    ev = sorted([(t, "screen", *x) for t, *x in screens] + [(t, "start", *x) for t, *x in starts] + [(t, "end") for t in end], key=lambda e: e[0])
    ev = common.by_landing(script, ev)  # a page tap acts at its lift: the times below are the landings'
    screens = [(t, *x) for t, k, *x in ev if k == "screen"]
    starts = [(t, *x) for t, k, *x in ev if k == "start"]
    end = [e[0] for e in ev if e[1] == "end"]
    return r, screens, starts, end

fails = total = 0
def check(name, ok, detail=""):  # the name and the comment above each check say what is expected
    global fails, total; fails += not ok; total += 1
    print(("pass  " if ok else "FAIL  ") + name + ("" if ok else "\n      got: " + str(detail) + "\n      the script: " + last))

FAST, FLASH = ("A2", 0), ("GC16", 1)
A = "home"
def head(*paths):
    return "".join("installed %s\n" % p for p in paths)
ALL = ["/root/apps/" + n for n in APP.values()]

# 1. Every room opens its app; the app returns and Home comes back with a full flash.
for room, exe_name in APP.items():
    r, sc, st, end = run("clock 15:42\napp 0 500\nafter 1000\ntap %s\nafter 2000\n" % P[room], *ALL)
    want_path = "/root/apps/" + exe_name
    check("1 room %s starts %s and Home returns with a flash" % (room, want_path),
          r.returncode == 0 and st == [(1000, want_path)] and sc == [(0, *FLASH, A), (1500, *FLASH, A)], (r.returncode, sc, st))

# 1b. Dead places do nothing: clock, date, ground, sky.
r, sc, st, end = run("clock 15:42\napp 0 500\n" + "".join("after 1500\ntap %s\n" % P[k] for k in ("Clock", "Date", "Sky", "Ground")) + "after 1500\n", *ALL)
check("1b taps on the clock, date, sky and ground do nothing", st == [] and sc == [(0, *FLASH, A)] and r.returncode == 0, (sc, st, r.returncode))

# 2. Fallbacks: our programs first; Terminal -> term-small -> /usr/local/bin/term; Books/Settings -> /usr/local/bin.
for installed, want, what in [
        (["/root/apps/term", "/root/term-small/term", "/usr/local/bin/term"], "/root/apps/term", "ours wins"),
        (["/root/term-small/term", "/usr/local/bin/term"], "/root/term-small/term", "term-small before /usr/local/bin"),
        (["/usr/local/bin/term"], "/usr/local/bin/term", "/usr/local/bin last"),
        (["/root/apps/books", "/usr/local/bin/books"], "/root/apps/books", "Books ours wins"),
        (["/usr/local/bin/books"], "/usr/local/bin/books", "Books /usr/local/bin"),
        (["/root/apps/settings", "/usr/local/bin/settings"], "/root/apps/settings", "Settings ours wins"),
        (["/usr/local/bin/settings"], "/usr/local/bin/settings", "Settings /usr/local/bin")]:
    room = "Terminal" if "term" in want else "Books" if "books" in want else "Settings"
    r, sc, st, end = run("clock 15:42\napp 0 500\nafter 1000\ntap %s\nafter 2000\n" % P[room], *installed)
    check("2 fallback (%s): %s starts" % (what, room), st == [(1000, want)] and r.returncode == 0, (st, r.returncode))
r, sc, st, end = run("clock 15:42\napp 0 500\nafter 1000\ntap %s\nafter 2000\n" % P["Web"], *ALL[1:])
check("2 no program at all: a log line, nothing else", st == [] and sc == [(0, *FLASH, A)] and "no app for Web" in r.stdout and r.returncode == 0, (sc, st, r.stdout[-300:]))

# 3. More: missing ends Desk with 14; exit 14 ends with 14 (own-init then runs Inkwell's home once); exit 13 returns Home; other codes return Home; 10/11/12 pass through.
r, sc, st, end = run("clock 15:42\nafter 1000\ntap %s\nafter 2000\n" % P["More"], *ALL[:7])
check("3 More missing ends Desk with 14 at once", r.returncode == 14 and st == [] and end == [1000] and sc == [(0, *FLASH, A)], (r.returncode, st, end, sc))
r, sc, st, end = run("clock 15:42\napp 14 500\nafter 1000\ntap %s\nafter 2000\n" % P["More"], *ALL)
check("3 More ending with 14 ends Desk with 14, drawing nothing more", r.returncode == 14 and st == [(1000, "/root/apps/more")] and sc == [(0, *FLASH, A)], (r.returncode, st, sc))
for code in (10, 11, 12):
    r, sc, st, end = run("clock 15:42\napp %d 500\nafter 1000\ntap %s\nafter 2000\n" % (code, P["Web"]), *ALL)
    check("3 an app ending with %d ends Desk with %d and draws nothing more" % (code, code),
          r.returncode == code and st == [(1000, "/root/apps/web")] and sc == [(0, *FLASH, A)] and "desk ends with %d" % code in r.stdout, (r.returncode, st, sc))
for code in (1, 13):
    r, sc, st, end = run("clock 15:42\napp %d 500\nafter 1000\ntap %s\nafter 2000\n" % (code, P["Web"]), *ALL)
    check("3 an app ending with %d: Home again, Desk goes on and ends 0" % code,
          r.returncode == 0 and st == [(1000, "/root/apps/web")] and sc == [(0, *FLASH, A), (1500, *FLASH, A)], (r.returncode, st, sc))

# 4. A tap on a room while the house is moving opens the app at once (SPEC-house 5).
r, sc, st, end = run("clock 15:42\napp 0 500\napp 0 500\nafter 1000\ntap %s\nafter 2000\ntap %s\nafter 2000\n" % (P["Web"], P["Sonnet"]), *ALL)
check("4 a tap on AI while Coming Home is moving starts AI at once", [c for _, c in st] == ["/root/apps/web", "/root/apps/ai"] and st[1][0] == 3000, st)

# 5. A tap less than 0.2 s after the page came up is dropped; a deliberate one counts.
# Web runs 1000 ms from 1000: Home is up at 2000 and refreshed (683 ms) to 2683.
r, sc, st, end = run("clock 15:42\napp 0 1000\napp 0 500\nafter 1000\ntap %s\nafter 1100\ntap %s\nafter 700\ntap %s\nafter 500\ntap %s\nafter 3000\n"
                     % (P["Web"], P["Sonnet"], P["Files"], P["Notes"]), *ALL)
# AI at 2100 (during refresh) and Files at 2800 (117 ms after 2683) are dropped; Notes at 3300 is taken.
check("5 taps during the refresh and 117 ms after Home is up are dropped; the next counts",
      [c for _, c in st] == ["/root/apps/web", "/root/apps/notes"] and r.stdout.count("dropped") >= 1, (st, [l for l in r.stdout.splitlines() if "dropped" in l]))

# 6. Fifteen idle minutes put Desk to sleep (SPEC-house 6); the sleep is visible as the asleep picture.
r, sc, st, end = run("clock 15:42\nmac 0\nwake 5000\nafter 950000\n")
check("6 15 idle minutes: asleep picture, sleep, wake, Home again", any(p == "asleep" for *_, p in sc) and [l for l in r.stdout.splitlines() if l.endswith(" sleep")] and r.returncode == 0, sc[-5:])

# 7. No refresh ever shows anything but the house (home) or the night house (asleep).
r, sc, st, end = run("clock 15:42\napp 0 500\n" + "".join("after 1500\ntap %s\nswipe 400 10 400 75 260\ntap 150 400\n" % P[r] for r in ("Web", "Sonnet", "More")), *ALL[:7])
check("7 every screen is home, asleep or home+panel", all(p in ("home", "asleep", "home+panel") for *_, p in sc), sc)
print("%d checks, %d failed" % (total, fails)); sys.exit(1 if fails else 0)
