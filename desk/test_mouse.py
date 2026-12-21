#!/usr/bin/env python3
"""The Mac's mouse and keys in Desk (desk/desk.c, apps/SPEC-mackeys.md 3.3 and 3.4), on the Mac stand-in (sim.h). Self-written.
A script line "rk LINE" is the Mac writing LINE into the pipe at that time; "dumpd FILE" writes what the display shows.
Written for Home the house (desk/SPEC-house.md): the middle of Home is the AI room.   ./test_mouse.py"""
import os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "apps", "tests"))
import tempfile
os.environ.setdefault("ALPINE_WORK", os.path.join(tempfile.gettempdir(), "dwork"))   # the script splits at spaces: no folder with one
import common
tmp = common.work_dir("mouse-test")
exe, err = common.desk_sim(tmp)
if err: print("FAIL  Desk's stand-in builds\n      " + err[-2000:] + "\n1 checks, 1 failed"); sys.exit(1)
shell = common.shell_copy(tmp, "pictures")
shutil.copy(os.path.join(common.SHELL_SRC, "house.bin"), shell)
W, H, ROW = 1072, 1448, 134
fails = total = 0
last = ""
def check(name, ok, detail=""):
    global fails, total; fails += not ok; total += 1
    print(("pass  " if ok else "FAIL  ") + name + ("" if ok else "\n      got: " + str(detail) + "\n      the script: " + last))
n_run = 0
codes = []
PRE = "installed /root/apps/ai\ninstalled /root/apps/web\n"
def run(script, apps=()):
    """Returns (process, the pictures shown in order, the lines, the folder of this run's dumps)."""
    global last, n_run
    n_run += 1
    d = os.path.join(tmp, "run%d" % n_run); os.makedirs(d, exist_ok=True)
    script = PRE + "".join("app %d %d\n" % a for a in apps) + script.replace("DUMP/", d + "/")
    last = script.strip().replace("\n", "; ")
    path = os.path.join(d, "script.txt"); open(path, "w").write(script)
    r = subprocess.run([exe, shell], env={**os.environ, "DESK_SIM_SCRIPT": path, "INK_SHOT_DIR": d + "/shots", "INK_SESSION_DIR": d + "/run"}, capture_output=True, text=True)
    codes.append(r.returncode)
    pics = re.findall(r"\] screen (\S+) full=(\d) picture=(\S+)", r.stdout)
    return r, [p for _, _, p in pics], r.stdout.splitlines(), d
def starts(lines):
    return [l.split("] start ", 1)[1] for l in lines if "] start " in l]
def bits(path):
    return open(path, "rb").read() if os.path.exists(path) else b""
def black_in(img, x0, y0, x1, y1):
    n = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            n += (img[y * ROW + x // 8] >> (7 - (x & 7))) & 1
    return n
def diff_box(a, b):
    xs, ys = [], []
    for y in range(H):
        ra, rb = a[y * ROW:(y + 1) * ROW], b[y * ROW:(y + 1) * ROW]
        if ra != rb:
            ys.append(y)
            for i in range(ROW):
                if ra[i] != rb[i]:
                    for k in range(8):
                        if (ra[i] ^ rb[i]) & (0x80 >> k): xs.append(i * 8 + k)
    return (min(xs), min(ys), max(xs), max(ys)) if ys else None
OPEN = "after 1000\nrk on\nrk m 1 0\nafter 300\n"  # the arrow is at 552, 724: in the AI room

# 1. a click is a tap at the arrow's tip (552, 724), in the AI room
r, pics, out, d = run("app 0 500\n" + OPEN + "rk b 1\nafter 80\nrk b 0\nafter 1500\n")
check("a click on the AI room starts AI, exit 0", r.returncode == 0 and starts(out) == ["/root/apps/ai"] and pics[-1] == "home", (r.returncode, starts(out), pics))
r, pics, out, d = run("app 0 500\napp 0 500\n" + OPEN + "rk b 1\nafter 80\nrk b 0\nafter 1500\nrk k esc -\nafter 1500\n")
check("Esc does nothing at Home", r.returncode == 0 and starts(out) == ["/root/apps/ai"] and pics.count("home") == 2, (r.returncode, starts(out), pics))
# 2. the arrow: in the display at the tip, never in the frame buffer, gone 3 s after the last line
r, pics, out, d = run("after 11000\ndumpd DUMP/a.bit\nrk on\nrk m 1 0\nafter 300\ndumpd DUMP/b.bit\nafter 3500\ndumpd DUMP/c.bit\n")
a, b, c = (bits(d + "/%s.bit" % x) for x in "abc")
box = diff_box(a, b)
check("the arrow shows in a box of 24 x 36 around the tip (552, 724)", box and 535 <= box[0] <= 555 and 700 <= box[1] <= 724 and box[2] - box[0] < 24 and box[3] - box[1] < 36, box)
check("it is black dots with a white edge", black_in(b, 540, 715, 585, 770) > black_in(a, 540, 715, 585, 770) + 60)
check("it goes 3 s after the last line, the page as before", c == a, diff_box(a, c))
check("the pictures that Desk drew had no arrow in them", all(p != "NOT A PICTURE" for p in pics), pics)
check("the arrow's refreshes are boxes", any(re.search(r"\] box A2 x=\d+ y=\d+ w=24 h=36", l) for l in out), [l for l in out if "box" in l][:3])
# a page change under the arrow (the click starts AI and it returns Home): the arrow is drawn again, then goes at its time
r, pics, out, d = run("app 0 10\nafter 11000\ndumpd DUMP/a.bit\nrk on\nrk m 1 0\nafter 300\nrk b 1\nafter 50\nrk b 0\nafter 730\ndumpd DUMP/n.bit\nafter 10000\ndumpd DUMP/m.bit\n")
a0, n, m = (bits(d + "/%s.bit" % x) for x in ("a", "n", "m"))
box = diff_box(a0, n)
check("after a page change the arrow is drawn again in its box", box is not None and box[0] >= 520 and box[2] <= 580 and box[1] >= 700 and box[3] <= 760 and starts(out) == ["/root/apps/ai"], (box, starts(out)))
check("and later the page is at rest again without the arrow", m == a0 and pics[-1] == "home", (diff_box(a0, m), pics))
# 3. no edge swipe from the mouse, and the arrow does not stop the bar
r, pics, out, d = run(OPEN + "rk m 300 -180\nafter 200\nrk b 1\n" + "".join("rk m 0 10\nafter 40\n" for _ in range(30)) + "rk b 0\nafter 1500\n")
check("a mouse drag from the top right opens no Control Panel", not any("what=panel" in l or "what=glance" in l for l in out) and r.returncode == 0, [l for l in out if "what=" in l][:4])
r, pics, out, d = run(OPEN + "after 500\nrk m 0 400\nafter 200\nrk b 1\n" + "".join("rk m 0 -20\nafter 40\n" for _ in range(25)) + "rk b 0\nafter 1500\n")
check("a mouse drag up from the bottom edge goes nowhere (no Home, no app)", pics == ["home"] and starts(out) == [] and r.returncode == 0, (pics, starts(out)))
r, pics, out, d = run("after 1000\nswipe 480 5 480 160 300\nafter 1500\n")
check("(control) a finger's swipe from the same place does open the Control Panel", any("what=panel" in l for l in out), [l for l in out if "what=" in l][:3])
# 4. a real finger wins
r, pics, out, d = run("app 0 500\n" + OPEN + "rk b 1\nafter 100\ntap 134 350\nafter 100\nrk b 0\nafter 1500\n")
check("a real finger cancels the mouse's: the real tap starts Web, the mouse's lift does nothing", starts(out) == ["/root/apps/web"] and r.returncode == 0, starts(out))
r, pics, out, d = run("app 0 500\n" + OPEN + "down 0 268 700\nafter 30\nrk b 1\nafter 60\nrk b 0\nafter 30\nup 0\nafter 1500\n")
check("with a real finger down the button does nothing (only the real tap starts Web)", starts(out) == ["/root/apps/web"] and r.returncode == 0, starts(out))
# 5. the line breaks
r, pics, out, d = run("app 0 500\n" + OPEN + "rk b 1\nafter 6000\nrk b 0\nafter 1500\n")
check("5 s without a line while the button is down: cancelled, no tap at the lift", starts(out) == [] and r.returncode == 0, (starts(out), pics))
r, pics, out, d = run("app 0 200\n" + OPEN + "rk b 1\n" + "after 2000\nrk .\n" * 4 + "rk b 0\nafter 1500\n")
check("a long press with the sign of life every 2 s ends as a tap", starts(out) == ["/root/apps/ai"], starts(out))
r, pics, out, d = run("app 0 500\n" + OPEN + "rk b 1\nafter 500\nrkreopen\nafter 300\nrk on\nrk b 0\nafter 1500\n")
check("the pipe opened again while the button is down: cancelled", starts(out) == [], starts(out))
r, pics, out, d = run("app 0 500\n" + OPEN + "rk b 1\nafter 500\nrk on\nafter 300\nrk b 0\nafter 1500\n")
check("a new on while the button is down: cancelled", starts(out) == [], starts(out))
r, pics, out, d = run("app 0 500\n" + OPEN + "rk b 1\nafter 500\nrk off\nafter 300\nrk b 0\nafter 1500\n")
check("off while the button is down: cancelled, and the arrow goes", starts(out) == [], starts(out))
r, pics, out, d = run("app 0 500\nafter 500\nrk m 1 0\nrk b 1\nafter 80\nrk b 0\nafter 1500\n")
check("a button without on does nothing", starts(out) == [], starts(out))
# 6. nothing wakes it without the Mac: the same screens with and without a pipe line that says nothing
r1, p1, o1, _ = run("app 0 500\nafter 1000\ntap 134 350\nafter 1500\n")
r2, p2, o2, _ = run("app 0 500\nafter 1000\nrk .\ntap 134 350\nafter 1500\n")
strip = lambda o: [re.sub(r"^\[ *\d+\] ", "", l) for l in o if "screen" in l or "part" in l or "box" in l]
check("without mouse lines Desk draws what it always drew", strip(o1) == strip(o2) and not any("box" in l for l in o1), (strip(o1), strip(o2)))
check("every run ended with exit 0 (never 13)", codes and all(c == 0 for c in codes), codes)
print("%d checks, %d failed" % (total, fails))
sys.exit(1 if fails else 0)
