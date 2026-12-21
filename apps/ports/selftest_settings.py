#!/usr/bin/env python3
"""Self-written tests for the Settings port (SPEC-1B sections 0 and 4).

    python3 apps/ports/selftest_settings.py             (builds sim-settings + ARM settings first)
    python3 apps/ports/selftest_settings.py --no-build

Python 3 standard library only.
"""
import os
import re
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
OUT = os.path.join(APPS, "out")
SHELL_DIR = os.path.join(ROOT, "desk", "out")

W, H, BAR = 1072, 1448, 40
SIM_T0_S = 1797588720  # 2026-12-18 10:12:00 UTC

# Centers in real px (app y + 40):
# back_btn:    app (16..166, 28..138)  -> real (90, 123)
# wifi_row:    app (56..1016, 196..346) -> real (536, 311)
# battery_row: app (56..1016, 346..496) -> real (536, 461)
# this_row:    app (56..1016, 496..646) -> real (536, 611)
# restart_btn: app (56..520, 706..794) -> real (288, 790)
# off_btn:     app (552..1016, 706..794) -> real (784, 790)
# kindle_btn:  app (56..1016, 864..952), on the This Kindle page -> real (536, 948)
BACK_XY = (90, 123)
WIFI_XY = (536, 311)
BATTERY_XY = (536, 461)
THIS_XY = (536, 611)
RESTART_XY = (288, 790)
OFF_XY = (784, 790)
KINDLE_XY = (536, 948)
EMPTY_XY = (536, 1200)  # blank below the rows and buttons, no control

# Real-px rects (x0, y0, x1, y1 exclusive) for pixel comparison
RESTART_R = (56, 746, 520, 834)
OFF_R = (552, 746, 1016, 834)
KINDLE_R = (56, 904, 1016, 992)
WIFI_R = (56, 236, 1016, 386)
BATTERY_R = (56, 386, 1016, 536)
THIS_R = (56, 536, 1016, 686)

REFRESH_RE = re.compile(
    r"^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(A2|DU|GC16|GL16) full=([01]) wait=([01])$"
)

CHECKS = 0
FAILS = []


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = f"{name}: {detail}" if detail != "" else name
        FAILS.append(msg)
        print("FAIL  " + msg, flush=True)
    return bool(ok)


def load_pgm(path):
    if not os.path.isfile(path):
        return None
    data = open(path, "rb").read()
    tokens, i = [], 0
    while len(tokens) < 4 and i < len(data):
        if data[i : i + 1].isspace():
            i += 1
        elif data[i : i + 1] == b"#":
            while i < len(data) and data[i : i + 1] != b"\n":
                i += 1
        else:
            j = i
            while j < len(data) and not data[j : j + 1].isspace():
                j += 1
            tokens.append(data[i:j])
            i = j
    if len(tokens) < 4 or tokens[0] != b"P5":
        return None
    w, h, mv = int(tokens[1]), int(tokens[2]), int(tokens[3])
    px = data[i + 1 : i + 1 + w * h]
    return (w, h, px) if mv == 255 and len(px) == w * h else None


def rect_bytes(px, r):
    x0, y0, x1, y1 = r
    return b"".join(px[y * W + x0 : y * W + x1] for y in range(y0, y1))


def rect_diff(px1, px2, r):
    return sum(1 for a, b in zip(rect_bytes(px1, r), rect_bytes(px2, r)) if a != b)


def rect_dark(px, r):
    b = rect_bytes(px, r)
    return sum(1 for v in b if v < 0x40)


def make_root(td, cycle="42"):
    for rel in (
        "bin",
        "tmp",
        "etc",
        "run",
        "proc",
        "mnt/us/linux",
        "sys/devices/system/cpu/cpu0/cpufreq",
        "sys/class/power_supply/max77696-battery",
    ):
        os.makedirs(os.path.join(td, rel), exist_ok=True)
    open(os.path.join(td, "etc/alpine-release"), "w").write("3.21.0\n")
    open(os.path.join(td, "sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"), "w").write("ondemand\n")
    open(os.path.join(td, "sys/class/power_supply/max77696-battery/cycle_count"), "w").write(f"{cycle}\n")
    open(os.path.join(td, "sys/class/power_supply/max77696-battery/capacity"), "w").write("91\n")
    open(os.path.join(td, "sys/class/power_supply/max77696-battery/status"), "w").write("Discharging\n")
    open(os.path.join(td, "mnt/us/linux/wifi.conf"), "w").write('network={\n ssid="HomeWiFi"\n}\n')
    with open(os.path.join(td, "mnt/us/linux/battery.log"), "w") as f:
        for k in range(25):
            ts = SIM_T0_S - (24 - k) * 1800
            pct = 90 - k * 2 if k < 12 else 66 + (k - 12) * 2
            st = "Discharging" if k < 12 else "Charging"
            f.write(f"{ts} {pct} {st}\n")


def run_settings(script, td, expected_rc=0, tag="settings"):
    exe = os.path.join(OUT, "sim-settings")
    env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=td)
    env.pop("INK_NO_SHELL", None)
    p = subprocess.run([exe], input=script, text=True, capture_output=True, env=env, timeout=30)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check(f"{tag}: exit code == {expected_rc}", p.returncode == expected_rc, f"got {p.returncode}, tail={lines[-3:]}")
    bad = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check(f"{tag}: clean sanitizers", not bad, p.stderr.strip()[:300])
    return lines, p.stderr, p.returncode


def test_layout():
    with tempfile.TemporaryDirectory(prefix="st-set-layout-") as td:
        make_root(td)
        d1 = os.path.join(td, "d1.pgm")
        lines, _, _ = run_settings(f"wait 100\ndump {d1}\n", td, 0, "layout")
        check("layout: ends with 'end'", lines[-1:] == ["end"], lines[-3:])
        im = load_pgm(d1)
        if not check("layout: valid PGM", im is not None and im[:2] == (W, H)):
            return
        px = im[2]
        # Top bar intact
        white = sum(1 for y in range(35) for x in range(W) if px[y * W + x] == 255)
        line = max(sum(1 for x in range(W) if px[y * W + x] == 0) for y in range(35, 40))
        check("layout: top bar rule (hand-drawn: white paper, ink line in rows 35..39)", white > 0.7 * W * 35 and line > W // 4,
              f"white={white}, line={line}")        # Restart and Power off have dark ink (hand-drawn outline + label) and white interior
        for name, r in (("restart", RESTART_R), ("off", OFF_R)):
            d = rect_dark(px, r)
            check(f"layout: {name} button drawn", 1500 < d < 25000, f"dark={d}")
        # The three rows of Settings carry their icons, names and values
        for name, r in (("wifi", WIFI_R), ("battery", BATTERY_R), ("this", THIS_R)):
            d = rect_dark(px, r)
            check(f"layout: {name} row drawn", d > 2500, f"dark={d}")
        # A drawn rule between the rows
        for i, y0 in enumerate((380, 530)):
            dark = max(sum(1 for x in range(56, W - 56) if px[y * W + x] < 0x40) for y in range(y0, y0 + 12))
            check(f"layout: rule {i + 1} between rows", dark > 400, f"dark={dark}")
        # Nothing else: below the buttons only squared paper (no long dark stroke of text)
        def longest_run(y):
            run = best = 0
            for x in range(W):
                if px[y * W + x] < 0x40:
                    run += 1
                    best = max(best, run)
                else:
                    run = 0
            return best
        tail = max(longest_run(y) for y in range(850, H))
        check("layout: nothing below the buttons (the footer is gone)", tail <= 3, f"longest dark run={tail}")


def diff_box(a, b):
    """Where two whole-screen pictures differ (seen flaky once, 21 Dec 2026 ~04:57, right after rebuilds: this says where next time)."""
    d = [i for i in range(W * H) if a[i] != b[i]]
    return f"{len(d)} dots differ in x {min(i % W for i in d)}..{max(i % W for i in d)}, y {min(i // W for i in d)}..{max(i // W for i in d)}" if d else "same"


def test_pages_and_back():
    with tempfile.TemporaryDirectory(prefix="st-set-pages-") as td:
        make_root(td)
        s0, b, s1, k, s2 = [os.path.join(td, n) for n in ("s0.pgm", "b.pgm", "s1.pgm", "k.pgm", "s2.pgm")]
        script = (
            f"wait 100\ndump {s0}\n"
            f"tap {BATTERY_XY[0]} {BATTERY_XY[1]}\nwait 300\ndump {b}\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 300\ndump {s1}\n"
            f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ndump {k}\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 300\ndump {s2}\n"
        )
        lines, _, _ = run_settings(script, td, 0, "pages-back")
        check("pages-back: ends with 'end'", lines[-1:] == ["end"], lines[-3:])
        p0, pb, p1, pk, p2 = [load_pgm(x)[2] for x in (s0, b, s1, k, s2)]
        check("pages-back: Battery row opens the Battery page", rect_diff(p0, pb, (0, 0, W, H)) > 10000)
        check("pages-back: Back from Battery returns to the same Settings page", rect_diff(p0, p1, (0, 0, W, H)) == 0)
        check("pages-back: This Kindle row opens the This Kindle page", rect_diff(p0, pk, (0, 0, W, H)) > 10000)
        check("pages-back: Back from This Kindle returns to the same Settings page", rect_diff(p0, p2, (0, 0, W, H)) == 0, diff_box(p0, p2))

        # Edge swipe and Esc-as-back-swipe: sub-pages to Settings, Settings leaves with 0.
        e1, e2 = os.path.join(td, "e1.pgm"), os.path.join(td, "e2.pgm")
        run_settings(f"wait 100\ntap {BATTERY_XY[0]} {BATTERY_XY[1]}\nwait 300\nswipe 40 600 340 600 200\nwait 300\ndump {e1}\n"
                     f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\nswipe 10 600 310 600 200\nwait 300\ndump {e2}\n", td, 0, "edge-back")
        check("edge-back: from Battery returns to Settings", rect_diff(p0, load_pgm(e1)[2], (0, 0, W, H)) == 0, diff_box(p0, load_pgm(e1)[2]))
        check("edge-back: from This Kindle returns to Settings", rect_diff(p0, load_pgm(e2)[2], (0, 0, W, H)) == 0, diff_box(p0, load_pgm(e2)[2]))
        lines_out, _, _ = run_settings("wait 100\nswipe 40 600 340 600 200\nwait 100\n", td, 0, "edge-out")
        check("edge-out: swipe right from the edge on Settings exits 0", lines_out[-1:] == ["exit 0"], lines_out[-3:])

        # Battery page shows its big percentage, status, axes and labels; no data leaves the message.
        pctp, charg = os.path.join(td, "pct.pgm"), os.path.join(td, "charg.pgm")
        run_settings(f"wait 100\ntap {BATTERY_XY[0]} {BATTERY_XY[1]}\nwait 300\ndump {pctp}\n", td, 0, "battery-page")
        bp = load_pgm(pctp)[2]
        check("battery-page: 91 % written large at the top", rect_dark(bp, (50, 300, 360, 420)) > 3000)
        check("battery-page: axes and labels drawn", rect_dark(bp, (120, 600, 1010, 1030)) > 5000)
        check("battery-page: 'not charging' under the number", rect_dark(bp, (60, 420, 300, 470)) > 300)
        with open(os.path.join(td, "sys/class/power_supply/max77696-battery/status"), "w") as f:
            f.write("Charging\n")
        run_settings(f"wait 100\ntap {BATTERY_XY[0]} {BATTERY_XY[1]}\nwait 300\ndump {charg}\n", td, 0, "battery-charging")
        cp = load_pgm(charg)[2]
        check("battery-page: status turns to 'charging'", rect_diff(bp, cp, (60, 420, 300, 470)) > 100)

        # This Kindle page: the stock screen button asks "Sure?" and returns 10; Kernel and Processor are gone.
        d0, d1 = os.path.join(td, "k0.pgm"), os.path.join(td, "k1.pgm")
        lines_kp, _, _ = run_settings(f"wait 100\ntap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ndump {d0}\ntap {KINDLE_XY[0]} {KINDLE_XY[1]}\nwait 100\ndump {d1}\n", td, 0, "kindle-page")
        k0, k1 = load_pgm(d0)[2], load_pgm(d1)[2]
        check("kindle-page: button turns into Sure?", rect_dark(k1, KINDLE_R) > rect_dark(k0, KINDLE_R) + 15000,
              (rect_dark(k0, KINDLE_R), rect_dark(k1, KINDLE_R)))
        check("kindle-page: one tap does not leave", lines_kp[-1:] == ["end"], lines_kp[-3:])
        lines_k, _, _ = run_settings(f"wait 100\ntap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ntap {KINDLE_XY[0]} {KINDLE_XY[1]}\nwait 900\ntap {KINDLE_XY[0]} {KINDLE_XY[1]}\nwait 200\n", td, 10, "kindle-confirm")
        check("kindle-confirm: second tap prints exit 10", lines_k[-1:] == ["exit 10"], lines_k[-3:])
        check("kindle-page: rows and rules drawn", rect_dark(k0, (50, 280, 1020, 700)) > 5000)


def test_sure_confirm_and_timeout():
    with tempfile.TemporaryDirectory(prefix="st-set-sure-") as td:
        make_root(td)
        # 1. Single tap on each dangerous button must NOT exit; must turn into dark "Sure?" on that button only.
        for name, xy, rect_btn, rc in (
            ("restart", RESTART_XY, RESTART_R, 11),
            ("off", OFF_XY, OFF_R, 12),
            ("kindle", KINDLE_XY, KINDLE_R, 10),
        ):
            nav = f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\n" if name == "kindle" else ""
            d0 = os.path.join(td, f"{name}-0.pgm")
            d1 = os.path.join(td, f"{name}-1.pgm")
            d2 = os.path.join(td, f"{name}-2.pgm")
            script = (
                f"wait 100\n{nav}dump {d0}\n"
                f"tap {xy[0]} {xy[1]}\nwait 100\ndump {d1}\n"
                f"wait 5100\ndump {d2}\n"
                f"tap {xy[0]} {xy[1]}\nwait 100\n"
            )
            lines, _, _ = run_settings(script, td, 0, f"sure-timeout-{name}")
            check(f"sure-timeout-{name}: did not exit on single tap or post-5s tap", lines[-1:] == ["end"], lines[-3:])
            px0, px1, px2 = load_pgm(d0)[2], load_pgm(d1)[2], load_pgm(d2)[2]
            check(f"sure-timeout-{name}: armed pill turns filled dark",
                  rect_dark(px1, rect_btn) > rect_dark(px0, rect_btn) + 15000,
                  (rect_dark(px0, rect_btn), rect_dark(px1, rect_btn)))
            # Nothing outside the armed button changes
            changed = rect_diff(px0, px1, (0, 0, W, H)) - rect_diff(px0, px1, rect_btn)
            check(f"sure-timeout-{name}: other things untouched", changed == 0, changed)
            # After 5s, reverts identically to initial pixels
            check(f"sure-timeout-{name}: reverts identically after 5s", rect_diff(px0, px2, rect_btn) == 0,
                  rect_diff(px0, px2, rect_btn))

            # 2. Second tap within 5s (at 4800 ms) confirms and exits with expected code
            script2 = f"wait 100\n{nav}tap {xy[0]} {xy[1]}\nwait 4800\ntap {xy[0]} {xy[1]}\nwait 200\n"
            lines2, _, _ = run_settings(script2, td, rc, f"sure-confirm-{name}")
            check(f"sure-confirm-{name}: prints exit {rc}", lines2[-1:] == [f"exit {rc}"], lines2[-3:])

        # 3. Finger lands before 5s (4950 ms) and lifts after 5s (5050 ms): must NOT confirm!
        script_edge = (
            f"wait 100\ntap {RESTART_XY[0]} {RESTART_XY[1]}\n"
            f"wait 4950\ndown {RESTART_XY[0]} {RESTART_XY[1]}\nwait 100\nup\nwait 200\n"
        )
        lines_e, _, _ = run_settings(script_edge, td, 0, "sure-boundary-lift")
        check("sure-boundary-lift: crossing 5s while finger down does not restart", lines_e[-1:] == ["end"], lines_e[-3:])


def test_double_tap():
    for name, (x, y), rc in (("restart", RESTART_XY, 11), ("off", OFF_XY, 12), ("stock", KINDLE_XY, 10)):
        nav = f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\n" if name == "stock" else ""
        for gap, want in ((60, 0), (350, 0), (900, rc)):
            with tempfile.TemporaryDirectory(prefix="st-set-dbl-") as td:
                make_root(td)
                tail = ""
                if not want:
                    # leave the page, then the app (Back once on This Kindle, twice from Settings)
                    tail = f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 200\n" + (f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 200\n" if name == "stock" else "")
                run_settings(f"wait 300\n{nav}tap {x} {y}\nwait {gap}\ntap {x} {y}\nwait 100\n" + tail, td, want,
                             f"double tap on {name}, {gap} ms apart")


def test_one_question_at_a_time():
    with tempfile.TemporaryDirectory(prefix="st-set-oneq-") as td:
        make_root(td)
        d0, d1, d2, d3, k0, k1, k2 = [os.path.join(td, f"{n}.pgm") for n in ("0", "1", "2", "3", "k0", "k1", "k2")]
        script = (
            f"wait 100\ndump {d0}\n"
            f"tap {RESTART_XY[0]} {RESTART_XY[1]}\nwait 100\ndump {d1}\n"
            f"tap {OFF_XY[0]} {OFF_XY[1]}\nwait 100\ndump {d2}\n"
            # Navigating away clears the question that was asked.
            f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ndump {k0}\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 300\ndump {d3}\n"
            # On This Kindle its button asks one question, an empty tap clears it, a single tap asks again.
            f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ntap {KINDLE_XY[0]} {KINDLE_XY[1]}\nwait 100\ndump {k1}\n"
            f"tap {EMPTY_XY[0]} {EMPTY_XY[1]}\nwait 100\ndump {k2}\n"
            f"tap {KINDLE_XY[0]} {KINDLE_XY[1]}\nwait 100\n"
        )
        lines, _, _ = run_settings(script, td, 0, "one-question")
        check("one-question: never exited during cross-taps", lines[-1:] == ["end"], lines[-3:])
        p0, p1, p2, p3, pk0, pk1, pk2 = [load_pgm(p)[2] for p in (d0, d1, d2, d3, k0, k1, k2)]
        check("one-question: step1 Restart armed only",
              rect_dark(p1, RESTART_R) > rect_dark(p0, RESTART_R) + 15000
              and rect_diff(p0, p1, OFF_R) == 0)
        check("one-question: step2 Restart disarmed, Power off armed only",
              rect_diff(p0, p2, RESTART_R) == 0
              and rect_dark(p2, OFF_R) > rect_dark(p0, OFF_R) + 15000)
        check("one-question: leaving the page clears Power off's question",
              rect_diff(p0, p3, (0, 0, W, H)) == 0)
        check("one-question: This Kindle button armed only, on This Kindle page",
              rect_dark(pk1, KINDLE_R) > rect_dark(pk0, KINDLE_R) + 15000
              and rect_diff(pk0, pk1, (0, 0, W, H)) - rect_diff(pk0, pk1, KINDLE_R) == 0)
        check("one-question: an empty tap disarms the stock screen button",
              rect_diff(pk0, pk2, (0, 0, W, H)) == 0)

        # Panel sleep while armed disarms on wake even after 1s sleep (before 5s timeout)
        d5 = os.path.join(td, "5.pgm")
        script_sleep = (
            f"wait 100\ntap {RESTART_XY[0]} {RESTART_XY[1]}\nwait 100\n"
            "wake 1000\nswipe 900 20 900 320 300\nwait 200\ntap 400 430\nwait 3000\n"
            f"dump {d5}\n"
            f"tap {RESTART_XY[0]} {RESTART_XY[1]}\nwait 100\n"
        )
        lines_s, _, _ = run_settings(script_sleep, td, 0, "sleep-disarms")
        check("sleep-disarms: slept, woke, did not confirm after wake", "sleep" in lines_s and "wake" in lines_s and lines_s[-1:] == ["end"])
        p5 = load_pgm(d5)[2]
        check("sleep-disarms: Restart restored to normal after wake", rect_diff(p0, p5, RESTART_R) == 0)

        # Swallowed bar tap mid-countdown must NOT extend the 5s timeout
        d6 = os.path.join(td, "6.pgm")
        script_bar = (
            f"wait 100\ntap {RESTART_XY[0]} {RESTART_XY[1]}\n"
            "wait 3500\ntap 200 20\nwait 1800\n"
            f"dump {d6}\n"
        )
        run_settings(script_bar, td, 0, "bar-tap-no-extend")
        p6 = load_pgm(d6)[2]
        check("bar-tap-no-extend: Sure? expired at 5s despite bar tap at 3.5s", rect_diff(p0, p6, RESTART_R) == 0)


def test_gestures_and_navigation():
    with tempfile.TemporaryDirectory(prefix="st-set-gest-") as td:
        make_root(td)
        d0, d1, d2 = [os.path.join(td, f"{n}.pgm") for n in ("0", "1", "2")]
        # Drag >= 24 px on Restart (unarmed), on Back, on the Wi-Fi row, and swipe right across screen: nothing happens
        script = (
            f"wait 100\ndump {d0}\n"
            f"swipe {RESTART_XY[0]} {RESTART_XY[1]} {RESTART_XY[0] + 35} {RESTART_XY[1]} 120\nwait 100\ndump {d1}\n"
            f"swipe {BACK_XY[0]} {BACK_XY[1]} {BACK_XY[0] + 40} {BACK_XY[1]} 120\nwait 100\n"
            f"swipe {WIFI_XY[0]} {WIFI_XY[1]} {WIFI_XY[0] + 40} {WIFI_XY[1]} 120\nwait 100\n"
            "swipe 120 700 480 700 200\nwait 100\n"
            # Arm Restart, then drag >= 24 px on Restart -> must NOT confirm!
            f"tap {RESTART_XY[0]} {RESTART_XY[1]}\nwait 100\n"
            f"swipe {RESTART_XY[0]} {RESTART_XY[1]} {RESTART_XY[0]} {RESTART_XY[1] + 30} 120\nwait 100\ndump {d2}\n"
        )
        lines, _, _ = run_settings(script, td, 0, "gestures")
        check("gestures: none of drags/swipes exited", lines[-1:] == ["end"], lines[-3:])
        p0, p1, p2 = load_pgm(d0)[2], load_pgm(d1)[2], load_pgm(d2)[2]
        check("gestures: drag on Restart leaves page clean", rect_diff(p0, p1, (0, 0, W, H)) == 0,
              rect_diff(p0, p1, (0, 0, W, H)))
        check("gestures: drag on armed Restart keeps Sure? un-inverted", rect_dark(p2, RESTART_R) > rect_dark(p0, RESTART_R) + 15000)

        # Clean Back tap exits 0 (not 'end')
        lines_b, _, _ = run_settings(f"wait 100\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n", td, 0, "back-tap")
        check("back-tap: prints exit 0", lines_b[-1:] == ["exit 0"], lines_b[-3:])

        # Small jitter (< 24 px) on Back still counts as tap
        lines_j, _, _ = run_settings(f"wait 100\nswipe {BACK_XY[0]} {BACK_XY[1]} {BACK_XY[0] + 10} {BACK_XY[1] + 8} 60\nwait 100\n", td, 0, "back-jitter")
        check("back-jitter: < 24 px still exits 0", lines_j[-1:] == ["exit 0"], lines_j[-3:])

        # Power button exits 0
        lines_p, _, _ = run_settings("wait 100\npower\nwait 100\n", td, 0, "power")
        check("power: prints exit 0", lines_p[-1:] == ["exit 0"], lines_p[-3:])


def install_fake_wifi(td, rc, mutate_cycle=None):
    wpath = os.path.join(td, "bin", "wifi")
    log = os.path.join(td, "tmp", "wifi.log")
    cyc = os.path.join(td, "sys/class/power_supply/max77696-battery/cycle_count")
    mutate = f'printf "%s\\n" "{mutate_cycle}" > "{cyc}"\n' if mutate_cycle is not None else ""
    body = f'#!/bin/sh\nprintf "%s\\n" "$0" >> "{log}"\n{mutate}exit {rc}\n'
    open(wpath, "w").write(body)
    os.chmod(wpath, 0o755)
    return log


def test_wifi_button():
    with tempfile.TemporaryDirectory(prefix="st-set-wifi-") as td:
        make_root(td, cycle="42")
        # 1. Exit 0: runs wifi, redraws bar + page with updated content, stays running
        log = install_fake_wifi(td, 0, mutate_cycle="99")
        m0, k0, m1, k1 = [os.path.join(td, f"{n}.pgm") for n in ("m0", "k0", "m1", "k1")]
        script = (
            f"wait 100\ndump {m0}\n"
            f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ndump {k0}\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 300\n"
            f"tap {WIFI_XY[0]} {WIFI_XY[1]}\nwait 300\ndump {m1}\n"
            f"tap {THIS_XY[0]} {THIS_XY[1]}\nwait 300\ndump {k1}\n"
        )
        lines, _, _ = run_settings(script, td, 0, "wifi-rc0")
        check("wifi-rc0: reaches end", lines[-1:] == ["end"], lines[-3:])
        check("wifi-rc0: fake wifi executed",
              os.path.isfile(log) and open(log).read().strip().endswith("/bin/wifi"),
              open(log).read().strip() if os.path.isfile(log) else "missing")
        refs = [l for l in lines if l.startswith("refresh ")]
        # Expect full page redraws after navigation and after wifi returns
        full_app = [l for l in refs if "top=40 bottom=1447 left=0 right=1071" in l]
        check("wifi-rc0: redrew full Settings page after wifi returned 0", len(full_app) >= 4, full_app)
        pm0, pk0, pm1, pk1 = [load_pgm(x)[2] for x in (m0, k0, m1, k1)]
        # This Kindle page shows the fresh cycle count (42 cycles -> 99 cycles), proving a fresh draw()
        age_r = (700, 718, 1020, 790)
        check("wifi-rc0: redrew updated page data (42 -> 99 cycles)", rect_diff(pk0, pk1, age_r) > 20,
              rect_diff(pk0, pk1, age_r))
        check("wifi-rc0: Wi-Fi row un-inverted after redraw", rect_diff(pm0, pm1, WIFI_R) == 0)

        # 2. Exit codes 10..13 handed on directly without redrawing Settings
        for rc in (10, 11, 12, 13):
            if os.path.exists(log):
                os.unlink(log)
            install_fake_wifi(td, rc)
            lines_r, _, _ = run_settings(f"wait 100\ntap {WIFI_XY[0]} {WIFI_XY[1]}\nwait 100\n", td, rc, f"wifi-rc{rc}")
            check(f"wifi-rc{rc}: prints exit {rc}", lines_r[-1:] == [f"exit {rc}"], lines_r[-3:])
            full_r = [l for l in lines_r if "top=40 bottom=1447 left=0 right=1071" in l]
            check(f"wifi-rc{rc}: no redundant page redraw when forwarding {rc}", len(full_r) == 1, full_r)

        # 3. Missing wifi binary (exit 127): redraws cleanly and does not exit
        os.unlink(os.path.join(td, "bin", "wifi"))
        lines_m, _, _ = run_settings(f"wait 100\ntap {WIFI_XY[0]} {WIFI_XY[1]}\nwait 200\n", td, 0, "wifi-missing")
        check("wifi-missing: stays alive after missing binary", lines_m[-1:] == ["end"], lines_m[-3:])

        # 4. Direct unit check of /root/apps/wifi preference vs /usr/local/bin/wifi fallback on actual patched settings.c
        patched_c = os.path.join(APPS, "build", "simapp-settings", "src", "ui", "settings.c")
        if check("wifi-pref: patched settings.c exists", os.path.isfile(patched_c)):
            probe_c = os.path.join(td, "pref.c")
            probe_exe = os.path.join(td, "pref")
            src = r'''
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static int mock_root_ok;
static int mock_access(const char *p, int m) { (void)m; return (mock_root_ok && !strcmp(p, "/root/apps/wifi")) ? 0 : -1; }
static pid_t mock_fork(void) { return 0; }
static char picked[128];
static int mock_execl(const char *p, const char *a0, ...) { (void)a0; snprintf(picked, sizeof picked, "%s", p); return 0; }
static void mock_exit(int c) { (void)c; }
#include "fake.h"
#pragma push_macro("INK_APP")
#undef INK_APP
#include "ui.h"
#pragma pop_macro("INK_APP")
#undef access
#undef fork
#undef execl
#define access mock_access
#define fork mock_fork
#define execl mock_execl
#define _exit mock_exit
#define main settings_main_unused
#include "settings.c"
#undef main
#undef access
#undef fork
#undef execl
#undef _exit
#include "fake.c"
int main(void) {
    mock_root_ok = 1; picked[0] = 0; run_wifi();
    printf("ok1=%s\n", picked);
    mock_root_ok = 0; picked[0] = 0; run_wifi();
    printf("ok0=%s\n", picked);
    return 0;
}
'''
            open(probe_c, "w").write(src)
            bdir = os.path.join(APPS, "build", "simapp-settings")
            cc = subprocess.run(
                [
                    "cc", "-std=gnu11", "-O1", "-Wno-unused-function",
                    f'-DINK_SIM_FONT_DIR="{ROOT}/third_party/inkwell-1.2.0/fonts"',
                    "-I" + os.path.join(APPS, "sim", "shim"),
                    "-I" + os.path.join(APPS, "sim"),
                    "-I" + APPS,
                    "-I" + os.path.join(ROOT, "desk"),
                    "-I" + os.path.join(bdir, "src", "ui"),
                    "-I" + os.path.join(bdir, "third_party", "stb"),
                    "-o", probe_exe, probe_c, "-lm",
                ],
                capture_output=True, text=True,
            )
            if check("wifi-pref: helper compiled", cc.returncode == 0, cc.stderr[-400:]):
                r = subprocess.run([probe_exe], capture_output=True, text=True, timeout=10)
                out_l = r.stdout.splitlines()
                check("wifi-pref: picks /root/apps/wifi when executable, else /usr/local/bin/wifi",
                      out_l == ["ok1=/root/apps/wifi", "ok0=/usr/local/bin/wifi"], out_l)


def test_battery_log_guard():
    cases = [
        ("huge-pair", f"{SIM_T0_S - 3600} 2000000000 Charging\n{SIM_T0_S - 1800} -2000000000 Discharging\n"),
        ("huge-one", f"{SIM_T0_S - 3600} 80 Discharging\n{SIM_T0_S - 1800} 2000000000 Charging\n"),
    ]
    exe = os.path.join(OUT, "sim-settings")
    for name, body in cases:
        with tempfile.TemporaryDirectory(prefix="st-set-batt-") as td:
            make_root(td)
            open(os.path.join(td, "mnt/us/linux/battery.log"), "w").write(body)
            env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=td)
            env.pop("INK_NO_SHELL", None)
            try:
                p = subprocess.run([exe], input=f"wait 100\ntap {BATTERY_XY[0]} {BATTERY_XY[1]}\nwait 100\n", text=True, capture_output=True, env=env, timeout=3)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
                p = None
            check(f"battery-log-{name}: finishes within 3 s", not timed_out)
            if timed_out:
                continue
            lines = [l for l in p.stdout.splitlines() if l.strip()]
            bad = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
            check(f"battery-log-{name}: clean exit and page drawn", p.returncode == 0 and not bad and lines[-1:] == ["end"],
                  (p.returncode, p.stderr.strip()[-200:], lines[-3:]))


def main():
    if "--no-build" not in sys.argv:
        for mode in ("simapp", "app"):
            p = subprocess.run(["./build.sh", mode, "settings"], cwd=APPS, capture_output=True, text=True)
            check(f"build {mode} settings: exit 0", p.returncode == 0, p.stderr[-400:])
            check(f"build {mode} settings: no warnings", p.stderr.strip() == "", p.stderr.strip()[:400])

    test_layout()
    test_pages_and_back()
    test_sure_confirm_and_timeout()
    test_double_tap()
    test_one_question_at_a_time()
    test_gestures_and_navigation()
    test_wifi_button()
    test_battery_log_guard()

    print(f"{CHECKS} checks, {len(FAILS)} failed (self-written)", flush=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
