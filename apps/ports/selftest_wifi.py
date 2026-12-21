#!/usr/bin/env python3
"""Self-tests for Wi-Fi port and shared text_entry/keys.patch (SPEC-1B sections 0 & 3, SPEC-keys.md, SPEC-1A).

    python3 apps/ports/selftest_wifi.py

Standard library only. Uses only SIM_ROOT temp directories.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(APPS, "sim"))
from wpa_ctrl import control
ROOT = os.path.dirname(APPS)
SIM_WIFI = os.path.join(APPS, "out", "sim-wifi")
FAKE_WPA = os.path.join(APPS, "sim", "fake-wpa_cli")
SHELL_DIR = os.path.join(ROOT, "desk", "out")

W, H, BAR = 1072, 1448, 40
KEY_RE = re.compile(r"^key (\S+) (\d+) (\d+) (\d+) (\d+)$")

BACK = (90, 123)
ALPINE = (80, 20)
SCAN_BTN = (208, 350)
FORGET_BTN = (536, 350)
POWER_BTN = (864, 350)
ROW0 = (400, 496)
ROW1 = (400, 608)
ROW2 = (400, 720)
FIELD_Y_MID = 460
SHOW_BTN = (916, 588)

CHECKS = 0
FAILS = []


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f"{name}: expected {expected!r}; got {got!r}"
        FAILS.append(msg)
        print("FAIL " + msg, flush=True)
    return bool(ok)


def load_pgm(path):
    if not os.path.isfile(path):
        return None
    data = open(path, "rb").read()
    toks, i = [], 0
    while len(toks) < 4 and i < len(data):
        if data[i : i + 1].isspace():
            i += 1
        elif data[i : i + 1] == b"#":
            while i < len(data) and data[i : i + 1] != b"\n":
                i += 1
        else:
            j = i
            while j < len(data) and not data[j : j + 1].isspace():
                j += 1
            toks.append(data[i:j])
            i = j
    if len(toks) < 4 or toks[0] != b"P5":
        return None
    w, h, mv = int(toks[1]), int(toks[2]), int(toks[3])
    px = data[i + 1 : i + 1 + w * h]
    return (w, h, px) if mv == 255 and len(px) == w * h else None


def crop_diff(px1, px2, x0, y0, x1, y1):
    if px1 is None or px2 is None:
        return 0
    d = 0
    for y in range(y0, y1):
        row = y * W
        for x in range(x0, x1):
            if px1[row + x] != px2[row + x]:
                d += 1
    return d


def make_root(td, wpa_script=None):
    for rel in ("bin", "tmp", "etc", "run", "proc", "sys", "mnt/us/linux"):
        os.makedirs(os.path.join(td, rel), exist_ok=True)
    dst = os.path.join(td, "bin", "wpa_cli")
    if wpa_script is None:
        os.symlink(FAKE_WPA, dst)
    else:
        open(dst, "w").write(wpa_script)
        os.chmod(dst, 0o755)
    u = os.path.join(td, "bin", "udhcpc")
    open(u, "w").write("#!/bin/sh\necho ip_address=192.168.1.42\n")
    os.chmod(u, 0o755)
    return td


def run_wifi(script, sim_root, expected_rc=0, extra_env=None):
    env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=sim_root, **(extra_env or {}))
    env.setdefault("SIM_SOCK_MS", "200")  # the Python wpa_cli helper needs real time before the clock moves on
    with control(env) as fds:
        p = subprocess.run([SIM_WIFI], input=script, text=True, capture_output=True, env=env, pass_fds=fds, timeout=30)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check("sim-wifi: exit code", p.returncode == expected_rc, expected_rc, p.returncode)
    bad = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check("sim-wifi: no sanitizer error", not bad, "clean", p.stderr.strip()[:200])
    return lines, p.stderr


def parse_key_blocks(lines):
    blocks, cur = [], []
    for l in lines:
        if l == "keys end":
            blocks.append(cur)
            cur = []
        else:
            m = KEY_RE.match(l)
            if m:
                cur.append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))))
    return blocks


def kmap_of(block):
    return {name: (l, t, r, b) for name, l, t, r, b in block}


def center(rect):
    l, t, r, b = rect
    return (l + r) // 2, (t + b) // 2


def tap_key(km, name):
    x, y = center(km[name])
    return f"tap {x} {y}\nwait 80\n"


def tap_word(km, word):
    out = []
    for ch in word:
        if ch == " ":
            out.append(tap_key(km, "space"))
        elif "A" <= ch <= "Z":
            out.append(tap_key(km, "shift"))
            out.append(tap_key(km, ch.lower()))
        else:
            out.append(tap_key(km, ch))
    return "".join(out)


def get_wifi_kmap():
    with tempfile.TemporaryDirectory(prefix="st-wifi-km-") as td:
        make_root(td)
        lines, _ = run_wifi(f"wait 2500\ntap {ROW2[0]} {ROW2[1]}\nwait 150\nkeys\n", td)
        blocks = parse_key_blocks(lines)
        check("pw-kb: keys reported", len(blocks) == 1 and len(blocks[0]) >= 35)
        heights = {b - t + 1 for _, l, t, r, b in blocks[0]}
        check("pw-kb: key height is 96", heights == {96}, {96}, heights)
        km = kmap_of(blocks[0])
        for req in ("space", "del", "Done", "shift", "?123", "1", "5", "a", "q"):
            check(f"pw-kb: has key {req}", req in km)
        return km


def get_symbol_kmap(km):
    with tempfile.TemporaryDirectory(prefix="st-wifi-km2-") as td:
        make_root(td)
        lines, _ = run_wifi(f"wait 2500\ntap {ROW2[0]} {ROW2[1]}\nwait 150\n" + tap_key(km, "?123") + "keys\n", td)
        blocks = parse_key_blocks(lines)
        check("pw-kb: symbol keys reported", len(blocks) == 1 and len(blocks[0]) >= 35)
        sm = kmap_of(blocks[0]) if blocks else {}
        for req in (".", '"', "\\", "abc"):
            check(f"pw-kb: symbol layer has key {req}", req in sm)
        return sm


def test_password_screen(km):
    sx = (km["space"][0] + km["space"][2]) // 2
    sy_top = km["space"][1] + 10  # real y ~ 1336 (< 1350)
    k5x, k5y = center(km["5"])
    dx, dy = center(km["del"])
    kb_border_real = km["5"][1] - 22

    # 1. Cursor editing, roll-at-lift ignored, Show/Hide, tap-outside close & tap-bottom / tap-field open, hold-del!
    with tempfile.TemporaryDirectory(prefix="st-wifi-pw-") as td:
        make_root(td)
        d_mask = os.path.join(td, "mask.pgm")
        d_show = os.path.join(td, "show.pgm")
        script = (
            f"wait 2500\ntap {ROW2[0]} {ROW2[1]}\nwait 150\n"
            + tap_word(km, "abcd1234")
            # Roll-at-lift on space bar (no wait between move and up) -> NO cursor move, NO space!
            + f"down {sx} {sy_top}\nwait 30\nmove {sx - 48} {sy_top}\nup\nwait 80\n"
            # Hold del for 600ms (400, 480, 560 -> 3 dels: removes '4','3','2' -> "abcd1")!
            + f"down {dx} {dy}\nwait 600\nup\nwait 80\n"
            # Swipe down on row 0 '5' -> NO LONGER hides keys; types '5' -> "abcd15"
            + f"swipe {k5x} {k5y} {k5x} {k5y + 120} 80\nwait 80\nkeys\n"
            # Slide left 2 steps -> "abcd|15", type "XY" -> "abcdXY|15"
            + f"down {sx} {sy_top}\nwait 30\nmove {sx - 48} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_word(km, "XY")
            + f"wait 100\ndump {d_mask}\n"
            + f"tap {SHOW_BTN[0]} {SHOW_BTN[1]}\nwait 150\ndump {d_show}\n"
            # Tap in guard band (kb_border_real - 10) -> keys STAY OPEN (the quick key it hits is deleted again)!
            + f"tap 10 {kb_border_real - 10}\nwait 80\nkeys\n"
            + tap_key(km, "del")
            # Tap free area below field away from Show (real x=300, y=700 < kb_border_real - 24) -> CLOSES keys!
            + "tap 300 700\nwait 80\nkeys\n"
            # Tap free area above border while closed -> STAYS CLOSED!
            + "tap 300 700\nwait 80\nkeys\n"
            # Tap at bottom (on the space-bar row of the closed keys) -> OPENS keys, LEAVES cursor after 'Y' ("abcdXY|15")!
            + f"tap 500 {sy_top}\nwait 80\nkeys\n"
            + tap_key(km, "z")  # -> "abcdXYz|15"
            # Tap header away from Back (real x=500, y=130) -> CLOSES keys!
            + "tap 500 130\nwait 80\nkeys\n"
            # Tap start of field (x=86, y=460) while closed -> places cursor at 0 AND OPENS keys!
            + f"tap 86 {FIELD_Y_MID}\nwait 80\nkeys\n"
            + tap_key(km, "9")  # -> "9abcdXYz15"
            # Slide right 220px on space bar -> must NOT cancel!
            + f"down {sx - 100} {sy_top}\nwait 30\nmove {sx + 120} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "Done")
            + "wait 1200\n"
        )
        lines, err = run_wifi(script, td)
        bl = parse_key_blocks(lines)
        check("pw: 7 key-toggle checks match", len(bl) == 7, 7, len(bl))
        if len(bl) == 7:
            check("pw: swipe-down on row 0 kept keys open", len(bl[0]) >= 35)
            check("pw: guard band kept keys open", len(bl[1]) >= 35)
            check("pw: tap outside closed keys", len(bl[2]) == 0)
            check("pw: tap above border kept keys closed", len(bl[3]) == 0)
            check("pw: tap at bottom opened keys", len(bl[4]) >= 35)
            check("pw: tap header closed keys", len(bl[5]) == 0)
            check("pw: tap field opened keys", len(bl[6]) >= 35)
        px_mask = load_pgm(d_mask)[2]
        px_show = load_pgm(d_show)[2]
        check("pw: Show revealed plaintext", crop_diff(px_mask, px_show, 60, 405, 1000, 515) > 500)
        st = json.load(open(os.path.join(td, "run/fake-wpa_cli.json")))
        lib = [n for n in st["networks"].values() if n["ssid"] == "Library5G"]
        check("pw: exact edited password sent to wpa_cli", len(lib) == 1 and lib[0]["psk"] == "9abcdXYz15", "9abcdXYz15", lib[0]["psk"] if lib else None)
        joined = "\n".join(lines) + "\n" + err
        check("pw: password never logged", "9abcdXYz15" not in joined and "abcd1234" not in joined)

    # 2. Long password (> field width) horizontal scroll, hold-del batched A2 refreshes, <8-char rejection, swipe-right cancel
    with tempfile.TemporaryDirectory(prefix="st-wifi-pwlong-") as td:
        make_root(td)
        long_pw = "abcdefghij1234567890klmnopqrst1234567890"
        script_l = (
            f"wait 2500\ntap {ROW2[0]} {ROW2[1]}\nwait 150\n"
            + tap_word(km, long_pw)
            + "keys\n"
            # Hold del 1000ms -> 8 deletes ("34567890" removed), batched into <= 5 field A2 refreshes
            + f"down {dx} {dy}\nwait 1000\nup\nwait 80\n"
            + "keys\n"
            # Slide left to index 0 and insert 'Z'
            + f"down {sx + 200} {sy_top}\nwait 30\nmove {sx - 280} {sy_top}\nwait 30\nup\nwait 80\n"
            + f"down {sx + 200} {sy_top}\nwait 30\nmove {sx - 280} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_word(km, "Z")
            + tap_key(km, "Done")
            + "wait 1200\n"
        )
        lines_l, err_l = run_wifi(script_l, td)
        idx = [i for i, l in enumerate(lines_l) if l == "keys end"]
        mid = lines_l[idx[0] : idx[1]] if len(idx) >= 2 else []
        field_a2 = [l for l in mid if l.startswith("refresh top=400 ") and " wf=A2 " in l]
        check("pw-hold-del: batched A2 refreshes", 1 <= len(field_a2) <= 5, "1..5", len(field_a2))
        stl = json.load(open(os.path.join(td, "run/fake-wpa_cli.json")))
        libl = [n for n in stl["networks"].values() if n["ssid"] == "Library5G"]
        exp_l = "Z" + long_pw[:-8]
        check("pw-long: hold-del + scrolled cursor edit exact", len(libl) == 1 and libl[0]["psk"] == exp_l, exp_l, libl[0]["psk"] if libl else None)
        check("pw-long: long password never logged", long_pw[:-8] not in ("\n".join(lines_l) + err_l))

    with tempfile.TemporaryDirectory(prefix="st-wifi-pwshort-") as td:
        make_root(td)
        lines_s, err_s = run_wifi(f"wait 2500\ntap {ROW2[0]} {ROW2[1]}\nwait 150\n" + tap_word(km, "short") + tap_key(km, "Done") + "wait 2500\n", td)
        sts = json.load(open(os.path.join(td, "run/fake-wpa_cli.json")))
        check("pw-short: <8 chars rejected & never logged",
              all(n["ssid"] != "Library5G" for n in sts["networks"].values()) and "short" not in ("\n".join(lines_s) + err_s))

    with tempfile.TemporaryDirectory(prefix="st-wifi-pwc-") as td:
        make_root(td)
        d_b, d_a = os.path.join(td, "b.pgm"), os.path.join(td, "a.pgm")
        lines2, err2 = run_wifi(
            f"wait 2500\ndump {d_b}\ntap {ROW2[0]} {ROW2[1]}\nwait 150\n"
            + tap_word(km, "secret999")
            + f"swipe 60 600 450 600 100\nwait 150\nkeys\ndump {d_a}\n",
            td,
        )
        check("pw-cancel: swipe right redrew Wi-Fi list & closed keys",
              len(parse_key_blocks(lines2)[0]) == 0 and crop_diff(load_pgm(d_b)[2], load_pgm(d_a)[2], 0, BAR, W, H) == 0)
        st2 = json.load(open(os.path.join(td, "run/fake-wpa_cli.json")))
        check("pw-cancel: not added & password never logged",
              all(n["ssid"] != "Library5G" for n in st2["networks"].values()) and "secret999" not in ("\n".join(lines2) + err2))


def test_wifi_off_behind_back():
    wrapper = f"""#!/usr/bin/env python3
import os, runpy, sys
root = os.environ["SIM_ROOT"]
cfg_p = os.path.join(root, "run", "hook.txt")
cnt_p = os.path.join(root, "run", "cnt.txt")
off_p = os.path.join(root, "mnt", "us", "linux", "wifi.off")
log_p = os.path.join(root, "run", "wpa.log")
args = sys.argv[1:]
i = 0
while i < len(args) and args[i].startswith("-"):
    i += 2 if args[i] in ("-p", "-i", "-g") and i + 1 < len(args) else 1
cmd = args[i] if i < len(args) else ""
open(log_p, "a").write(" ".join(args[i:]) + "\\n")
if os.path.isfile(cfg_p):
    mode, trigger = open(cfg_p).read().strip().split()
    trigger = int(trigger)
    cnt = int(open(cnt_p).read()) if os.path.isfile(cnt_p) else 0
    if cmd == "status":
        cnt += 1
        open(cnt_p, "w").write(str(cnt))
        if cnt == trigger:
            if mode == "create":
                open(off_p, "w").close()
            elif mode == "remove" and os.path.exists(off_p):
                os.unlink(off_p)
runpy.run_path({FAKE_WPA!r}, run_name="__main__")
"""
    with tempfile.TemporaryDirectory(prefix="st-wifi-offbase-") as td:
        make_root(td)
        open(os.path.join(td, "mnt/us/linux/wifi.off"), "w").close()
        d_off_ref = os.path.join(td, "off_ref.pgm")
        run_wifi(f"wait 200\ndump {d_off_ref}\n", td)
        px_off_ref = load_pgm(d_off_ref)[2]

    with tempfile.TemporaryDirectory(prefix="st-wifi-behind1-") as td:
        make_root(td, wrapper)
        open(os.path.join(td, "run/hook.txt"), "w").write("create 2\n")
        d_after = os.path.join(td, "after.pgm")
        run_wifi(f"wait 4000\ndump {d_after}\n", td)
        check("wifi.off behind back (timer): redrawn to Wi-Fi off", crop_diff(px_off_ref, load_pgm(d_after)[2], 0, BAR, W, H) == 0)

    with tempfile.TemporaryDirectory(prefix="st-wifi-behind2-") as td:
        make_root(td, wrapper)
        open(os.path.join(td, "run/hook.txt"), "w").write("create 2\n")
        d_tap = os.path.join(td, "tap.pgm")
        run_wifi(f"wait 2100\ntap {ROW1[0]} {ROW1[1]}\nwait 100\ndump {d_tap}\n", td)
        log = open(os.path.join(td, "run/wpa.log")).read()
        check("wifi.off behind back (tap): redrawn & stale tap did not connect",
              crop_diff(px_off_ref, load_pgm(d_tap)[2], 0, BAR, W, H) == 0 and "add_network" not in log and "select_network" not in log)

    with tempfile.TemporaryDirectory(prefix="st-wifi-toggle-") as td:
        make_root(td)
        d1, d2 = os.path.join(td, "t1.pgm"), os.path.join(td, "t2.pgm")
        run_wifi(f"wait 2500\ntap {POWER_BTN[0]} {POWER_BTN[1]}\nwait 200\ndump {d1}\ntap {POWER_BTN[0]} {POWER_BTN[1]}\nwait 2500\ndump {d2}\n", td)
        check("toggle: Turn off/on works cleanly with no leftover temp files",
              crop_diff(px_off_ref, load_pgm(d1)[2], 0, BAR, W, H) == 0
              and crop_diff(px_off_ref, load_pgm(d2)[2], 0, BAR, W, H) > 20000
              and not [f for f in os.listdir(os.path.join(td, "mnt/us/linux")) if f.startswith(".") or f.endswith(".tmp")])


def test_back_during_scan_connect_and_home():
    slow_wpa = f"""#!/usr/bin/env python3
import os, runpy, sys
root = os.environ["SIM_ROOT"]
mode_p = os.path.join(root, "run", "mode.txt")
mode = open(mode_p).read().strip() if os.path.isfile(mode_p) else "normal"
log_p = os.path.join(root, "run", "wpa.log")
args = sys.argv[1:]
i = 0
while i < len(args) and args[i].startswith("-"):
    i += 2 if args[i] in ("-p", "-i", "-g") and i + 1 < len(args) else 1
cmd = args[i] if i < len(args) else ""
open(log_p, "a").write(" ".join(args[i:]) + "\\n")
if cmd == "status" and mode == "stuck_assoc":
    if os.path.isfile(os.path.join(root, "run", "selected")):
        print("wpa_state=ASSOCIATING")
        sys.exit(0)
elif cmd == "status" and mode == "stuck_dhcp":
    if os.path.isfile(os.path.join(root, "run", "selected")):
        print("ssid=CafeGuest")
        print("wpa_state=COMPLETED")
        sys.exit(0)
elif cmd == "select_network":
    open(os.path.join(root, "run", "selected"), "w").close()
runpy.run_path({FAKE_WPA!r}, run_name="__main__")
"""
    with tempfile.TemporaryDirectory(prefix="st-wifi-bscan-") as td:
        make_root(td, slow_wpa)
        lines, _ = run_wifi(f"wait 200\nbattery 55\nwait 1000\ntap {BACK[0]} {BACK[1]}\nwait 3000\n", td, expected_rc=0)
        bar_refs = [l for l in lines if l.startswith("refresh top=0 bottom=39 ")]
        wait1 = [l for l in bar_refs if "wait=1" in l]
        log = open(os.path.join(td, "run/wpa.log")).read().splitlines()
        check("back-scan: exited 0 early, no bar refresh for the battery change (no bar in an app)", lines[-1] == "exit 0" and len(bar_refs) == 1 and wait1 not in lines and log.count("scan_results") == 1)

    with tempfile.TemporaryDirectory(prefix="st-wifi-bconn-") as td:
        make_root(td, slow_wpa)
        open(os.path.join(td, "run/mode.txt"), "w").write("stuck_assoc\n")
        lines, _ = run_wifi(f"wait 2500\ntap {ROW1[0]} {ROW1[1]}\nwait 200\nbattery 44\nwait 1000\ntap {BACK[0]} {BACK[1]}\nwait 25000\n", td, expected_rc=0)
        bar_refs = [l for l in lines if l.startswith("refresh top=0 bottom=39 ")]
        wait1 = [l for l in bar_refs if "wait=1" in l]
        log = open(os.path.join(td, "run/wpa.log")).read().splitlines()
        st_after = log[log.index("select_network 1") + 1 :].count("status")
        check("back-connect: exited 0 early, no bar refresh (no bar in an app), cleaned up network",
              lines[-1] == "exit 0" and len(bar_refs) == 1 and wait1 not in lines and st_after < 6 and "remove_network 1" in log and "enable_network all" in log)

    with tempfile.TemporaryDirectory(prefix="st-wifi-bdhcp-") as td:
        make_root(td, slow_wpa)
        open(os.path.join(td, "run/mode.txt"), "w").write("stuck_dhcp\n")
        lines, _ = run_wifi(f"wait 2500\ntap {ROW1[0]} {ROW1[1]}\nwait 1200\ntap {BACK[0]} {BACK[1]}\nwait 20000\n", td, expected_rc=0)
        log = open(os.path.join(td, "run/wpa.log")).read().splitlines()
        st_after = log[log.index("select_network 1") + 1 :].count("status")
        check("back-dhcp: exited 0 early & re-enabled networks", lines[-1] == "exit 0" and st_after < 6 and "enable_network all" in log)

    with tempfile.TemporaryDirectory(prefix="st-wifi-home-") as td:
        make_root(td)
        # First-screen drags and a tap in the top rows (no bar) stay open; the bottom-edge swipe goes Home (13).
        lines, _ = run_wifi(
            "wait 2500\n"
            f"swipe {POWER_BTN[0]} {POWER_BTN[1]} {POWER_BTN[0] - 40} {POWER_BTN[1]} 60\nwait 100\n"
            "swipe 60 600 450 600 100\nwait 100\n"
            f"tap {ALPINE[0]} {ALPINE[1]}\nwait 200\n"
            "swipe 500 1430 500 1100 120\nwait 200\n",
            td,
            expected_rc=13,
        )
        check("home: first-screen drags and top tap ignored; the bottom-edge swipe exited 13",
              lines[-1] == "exit 13" and not os.path.exists(os.path.join(td, "mnt/us/linux/wifi.off")))

    for x in (0, 60, 119):
        with tempfile.TemporaryDirectory(prefix=f"st-wifi-homeback-{x}-") as td:
            make_root(td)
            lines, _ = run_wifi(f"wait 2500\nswipe {x} 600 {x + 300} 600 200\nwait 300\n", td, expected_rc=0)
            check(f"home-back: edge swipe from x={x} exits 0",
                  lines[-1] == "exit 0" and not os.path.exists(os.path.join(td, "mnt/us/linux/wifi.off")), lines[-3:])

    for x in (120, 400):
        with tempfile.TemporaryDirectory(prefix=f"st-wifi-home-nonedge-{x}-") as td:
            make_root(td)
            lines, _ = run_wifi(f"wait 2500\nswipe {x} 600 {x + 300} 600 200\nwait 500\n", td, expected_rc=0)
            check(f"home-nonedge: right swipe from x={x} is not Back",
                  lines[-1] == "end" and "exit 0" not in lines, lines[-3:])

    with tempfile.TemporaryDirectory(prefix="st-wifi-bscan-swipe-") as td:
        make_root(td, slow_wpa)
        lines, _ = run_wifi("wait 200\nswipe 60 600 450 600 200\nwait 3000\n", td, expected_rc=0)
        log = open(os.path.join(td, "run/wpa.log")).read().splitlines()
        check("back-scan-swipe: edge swipe during the scan exits 0 and the scan ran once",
              lines[-1] == "exit 0" and log.count("scan_results") == 1, lines[-3:])


# ---- networks with a user name and a password (PEAP, MSCHAPV2) ------------------------------------------------------
# The right password is RFC 2759's own example, "clientPass": its NT hash is 44ebba8d5312b8d611474411f56989ae (the RFC's
# bytes 44 EB BA 8D 53 12 B8 D6 11 47 44 11 F5 69 89 AE). No MD4 of ours is used here.
EAP_PASS, EAP_HASH, EAP_USER = "clientPass", "44ebba8d5312b8d611474411f56989ae", "student1"
EAP_WPA = f"""#!/usr/bin/env python3
import json, os, runpy, sys
root = os.environ["SIM_ROOT"]
args = sys.argv[1:]
i = 0
while i < len(args) and args[i].startswith("-"):
    i += 2 if args[i] in ("-p", "-i", "-g") and i + 1 < len(args) else 1
cmd = args[i] if i < len(args) else ""
open(os.path.join(root, "run", "wpa.log"), "a").write(" ".join(args[i:]) + "\\n")
if cmd == "scan_results":
    print("bssid / frequency / signal level / flags / ssid")
    for row in ("aa:bb:cc:dd:ee:01 2412 -48 [WPA2-PSK-CCMP][ESS] HomeWiFi", "aa:bb:cc:dd:ee:09 2412 -55 [WPA2-EAP-CCMP][ESS] CampusEAP",
                "aa:bb:cc:dd:ee:02 2437 -62 [ESS] CafeGuest", "aa:bb:cc:dd:ee:03 5180 -70 [WPA2-PSK-CCMP][ESS] Library5G"):
        print("\\t".join(row.split()))
    sys.exit(0)
if cmd == "select_network":  # the network joins only with the right login and hash
    path = os.path.join(root, "run", "fake-wpa_cli.json")
    st = json.load(open(path))
    net = st["networks"].get(args[i + 1])
    if net and net.get("key_mgmt") == "WPA-EAP" and (net.get("password") != "hash:{EAP_HASH}" or net.get("identity") != '"{EAP_USER}"'):
        net["psk"] = "WRONGPASS"
    json.dump(st, open(path, "w"))
runpy.run_path({FAKE_WPA!r}, run_name="__main__")
"""


def test_eap(km):
    for typed, joins in ((EAP_PASS, True), ("wrongPass1", False)):
        with tempfile.TemporaryDirectory(prefix="st-wifi-eap-") as td:
            make_root(td, EAP_WPA)
            lines, err = run_wifi(f"wait 2500\ntap {ROW1[0]} {ROW1[1]}\nwait 300\n" + tap_word(km, EAP_USER) + tap_key(km, "Done") + "wait 500\n"
                                  + tap_word(km, typed) + tap_key(km, "Done") + "wait 25000\n", td)
            st = json.load(open(os.path.join(td, "run/fake-wpa_cli.json")))
            eap = [n for n in st["networks"].values() if n["ssid"] == "CampusEAP"]
            tag = "eap-" + ("right" if joins else "wrong")
            check(tag + ": the first question says the certificate can't be checked", any(l.startswith("prompt Certificate can't be checked") for l in lines))
            if joins:
                n = eap[0] if eap else {}
                check(tag + ": PEAP, MSCHAPV2, login and hash", [n.get(k) for k in ("key_mgmt", "eap", "phase2", "identity", "password")] ==
                      ["WPA-EAP", "PEAP", '"auth=MSCHAPV2"', f'"{EAP_USER}"', "hash:" + EAP_HASH], n)
            else:
                check(tag + ": a refused login is removed again", not eap and len(st["networks"]) == 1)
            log = open(os.path.join(td, "run/wpa.log")).read()
            seen = "\n".join(lines) + err + log + open(os.path.join(td, "run/fake-wpa_cli.json")).read()
            check(tag + ": the password is nowhere (argument, output, state)", typed not in seen)
            check(tag + ": the user name is not in an argument", EAP_USER not in log)
            check(tag + ": login and password go over the control socket, never as arguments", not re.search(r"set_network \d+ (identity|password|psk) \S", log))


# ---- Campus login page ---------------------------------------------------------------------------------------------
CAMPUS_BTN = (850, 117)
CP_ROW = {"on": 456, "network": 568, "user": 680, "password": 792, "host": 904, "now": 310, "accept": 310}
STATE_FILE, CONF_FILE = "run/own/campus", "root/.campus.conf"


def cp_root(td, conf=None, state=None):
    make_root(td)
    os.makedirs(os.path.join(td, "run/own"), exist_ok=True)
    os.makedirs(os.path.join(td, "root/apps"), exist_ok=True)
    if conf is not None:
        with open(os.path.join(td, CONF_FILE), "w") as f:
            f.write(conf)
        os.chmod(os.path.join(td, CONF_FILE), 0o600)
    if state is not None:
        open(os.path.join(td, STATE_FILE), "w").write(state)


def cp_tap(row):
    return f"tap 536 {CP_ROW[row]}\nwait 600\n"


def cp_conf(td):
    p = os.path.join(td, CONF_FILE)
    return json.load(open(p)) if os.path.exists(p) else None


def test_campus(km, sm):
    sym = tap_key(km, "?123") + tap_key(sm, ".") + tap_key(sm, "abc")  # "?123", ".", back to the letters
    # 1. The whole way by finger, and the password is only ever drawn as dots: two passwords of one length give the same page.
    shots = {}
    for pw in ("practicePass1", "otherSecret12"):
        with tempfile.TemporaryDirectory(prefix="st-wifi-cp-") as td:
            cp_root(td)
            before, page, after = (os.path.join(td, n + ".pgm") for n in ("before", "page", "after"))
            script = (f"wait 2500\ndump {before}\ntap {CAMPUS_BTN[0]} {CAMPUS_BTN[1]}\nwait 500\n" + cp_tap("network")
                      + cp_tap("user") + tap_word(km, "student1") + tap_key(km, "Done") + "wait 600\n"
                      + cp_tap("password") + tap_word(km, pw) + tap_key(km, "Done") + "wait 600\n"
                      + cp_tap("host") + tap_word(km, "fw") + sym + tap_word(km, "test") + tap_key(km, "Done") + "wait 600\n"
                      + cp_tap("on") + f"dump {page}\ntap {BACK[0]} {BACK[1]}\nwait 800\ndump {after}\n")
            lines, err = run_wifi(script, td)
            conf = cp_conf(td)
            check("campus: config after the taps", conf == {"on": True, "ssid": "HomeWiFi", "user": "student1", "password": pw, "host": "fw.test", "pin": ""}, conf)
            check("campus: config is private and no temporary file is left", os.stat(os.path.join(td, CONF_FILE)).st_mode & 0o777 == 0o600
                  and not os.path.exists(os.path.join(td, CONF_FILE + ".tmp")))
            check("campus: Back leaves the page as the list was before", crop_diff(load_pgm(before)[2], load_pgm(after)[2], 0, BAR, W, H) == 0)
            check("campus: the password is in no output", pw not in "\n".join(lines) + err)
            shots[pw] = load_pgm(page)[2]
    check("campus: the page shows dots, not the password", crop_diff(shots["practicePass1"], shots["otherSecret12"], 0, BAR, W, H) == 0)

    # 2. Leaving the keyboard page by a swipe changes nothing; a held lock stops the start; no lock = the service is started.
    with tempfile.TemporaryDirectory(prefix="st-wifi-cp2-") as td:
        cp_root(td, '{"on": false, "ssid": "HomeWiFi", "user": "u", "password": "p", "host": "fw.test", "pin": ""}')
        before = open(os.path.join(td, CONF_FILE)).read()
        run_wifi(f"wait 2500\ntap {CAMPUS_BTN[0]} {CAMPUS_BTN[1]}\nwait 500\n" + cp_tap("user") + tap_word(km, "abc") + "swipe 60 600 450 600 100\nwait 400\n"
                 + f"tap {BACK[0]} {BACK[1]}\nwait 500\ntap {BACK[0]} {BACK[1]}\nwait 500\n", td)
        check("campus: a cancelled entry changes nothing", open(os.path.join(td, CONF_FILE)).read() == before)
    for held in (True, False):
        with tempfile.TemporaryDirectory(prefix="st-wifi-cp3-") as td:
            cp_root(td, '{"on": false, "ssid": "HomeWiFi", "user": "u", "password": "p", "host": "fw.test", "pin": ""}')
            started = os.path.join(td, "started")
            py = os.path.join(td, "bin/python3")
            open(py, "w").write(f'#!/bin/sh\necho "$@" > {started}\n')
            os.chmod(py, 0o755)
            lock = open(os.path.join(td, STATE_FILE + ".lock"), "w")
            if held:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX)
            run_wifi(f"wait 2500\ntap {CAMPUS_BTN[0]} {CAMPUS_BTN[1]}\nwait 500\n" + cp_tap("on") + f"wait 1500\ntap {BACK[0]} {BACK[1]}\nwait 500\ntap {BACK[0]} {BACK[1]}\nwait 500\n", td)
            lock.close()
            import time
            for _ in range(40):
                if os.path.exists(started):
                    break
                time.sleep(0.05)
            check("campus: switched on, the service starts " + ("not while its lock is held" if held else "when no lock is held"),
                  os.path.exists(started) != held and (held or "--config" in open(started).read()))
            check("campus: switched on in the config either way", cp_conf(td)["on"] is True)

    # 3. The time in "Logged in until HH:MM" follows the clock zone.
    until = int(datetime.datetime(2026, 12, 20, 9, 5, tzinfo=datetime.timezone.utc).timestamp())
    for tz, want in (("330", "14:35"), ("0", "09:05"), ("-300", "04:05"), ("720", "21:05")):
        with tempfile.TemporaryDirectory(prefix="st-wifi-cp4-") as td:
            cp_root(td, '{"on": true, "ssid": "HomeWiFi", "user": "u", "password": "p", "host": "fw.test", "pin": ""}', f"in {until}\n")
            lines, _ = run_wifi(f"wait 2500\ntap {CAMPUS_BTN[0]} {CAMPUS_BTN[1]}\nwait 500\n", td, extra_env={"DESK_TZ_MIN": tz})
            check(f"campus: time zone {tz} gives {want}", f"campus state Logged in until {want}" in lines, [l for l in lines if l.startswith("campus")])

    # 4. A broken config is kept; the page starts from the defaults.
    with tempfile.TemporaryDirectory(prefix="st-wifi-cp5-") as td:
        cp_root(td, '{"on": true, "ssid": "Home')
        run_wifi(f"wait 2500\ntap {CAMPUS_BTN[0]} {CAMPUS_BTN[1]}\nwait 500\n" + cp_tap("network") + f"tap {BACK[0]} {BACK[1]}\nwait 500\ntap {BACK[0]} {BACK[1]}\nwait 500\n", td)
        bad = os.path.join(td, CONF_FILE + ".bad")
        check("campus: a broken config is kept as .bad", os.path.exists(bad) and open(bad).read() == '{"on": true, "ssid": "Home' and cp_conf(td)["ssid"] == "HomeWiFi")


def test_dhcp_fresh_without_pidfile():
    with tempfile.TemporaryDirectory(prefix="st-wifi-dhcp-") as td:
        make_root(td)
        marker = os.path.join(td, "run/udhcpc.ran")
        u = os.path.join(td, "bin/udhcpc")
        open(u, "w").write(f'#!/bin/sh\necho ran > "{marker}"\necho ip_address=192.168.1.42\n')
        os.chmod(u, 0o755)
        lines, _ = run_wifi(f"wait 2500\ntap {ROW1[0]} {ROW1[1]}\nwait 3000\n", td)
        st = json.load(open(os.path.join(td, "run/fake-wpa_cli.json")))
        net = st["networks"].get("1", {})
        check("dhcp-fresh: udhcpc ran for a new network without a pid file", os.path.exists(marker), lines[-5:])
        check("dhcp-fresh: CafeGuest saved as network 1", net.get("ssid") == "CafeGuest" and st.get("current_id") == 1, st)


def test_reconnect_wait_not_usleep():
    src = open(os.path.join(APPS, "build", "simapp-wifi", "src", "ui", "wifi.c")).read()
    check("wifi-reconnect: no blocking usleep() in wifi.c", "usleep(" not in src)


def main():
    if not os.path.isfile(SIM_WIFI):
        print("missing " + SIM_WIFI, file=sys.stderr)
        sys.exit(2)
    km = get_wifi_kmap()
    sm = get_symbol_kmap(km)
    test_password_screen(km)
    test_wifi_off_behind_back()
    test_back_during_scan_connect_and_home()
    test_dhcp_fresh_without_pidfile()
    test_reconnect_wait_not_usleep()
    test_eap(km)
    test_campus(km, sm)
    print(f"{CHECKS} checks, {len(FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
