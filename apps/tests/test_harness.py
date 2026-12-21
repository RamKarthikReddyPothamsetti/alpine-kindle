#!/usr/bin/env python3
"""Tests for the generic Mac app test harness (sim-app, SIM_ROOT, fake-mutool.py, fake-wpa_cli).

Starts each of books, notes, wifi, settings, sketch with a small SIM_ROOT in a temporary directory,
dumps the first screen and a second screen after a sensible tap, verifies output sanity and SIM_ROOT
containment (nothing outside the temp folder changed), writes PNGs to apps/out/harness/, and checks
the fake render helper, fake wpa_cli, path escape refusal, and DIR/bin-only child execution.

    python3 apps/tests/test_harness.py

Python 3 standard library only.
"""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
OUT = os.path.join(APPS, "out")
HARNESS_OUT = os.path.join(OUT, "harness")
SIM_DIR = os.path.join(APPS, "sim")
SHELL_DIR = os.path.join(ROOT, "desk", "out")
FAKE_MUTOOL = os.path.join(SIM_DIR, "fake-mutool.py")
FAKE_WPA = os.path.join(SIM_DIR, "fake-wpa_cli")

W, H, BAR = 1072, 1448, 40
SIM_T0_S = 1797588720  # 2026-12-18 10:12:00 UTC
RUN_TIMEOUT = 30

REFRESH_RE = re.compile(
    r"^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(A2|DU|GC16|GL16) full=[01] wait=[01]$"
)
KEY_RE = re.compile(r"^key (\S+) (\d+) (\d+) (\d+) (\d+)$")

CHECKS = 0
FAILS = []


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f"{name}: expected {expected}; got {got}"
        FAILS.append(msg)
        print("FAIL " + msg, flush=True)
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


def write_png_grey(path, w, h, px):
    def chunk(tag, payload):
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(px[y * w : (y + 1) * w])
    idat = zlib.compress(bytes(raw), 6)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", idat))
        f.write(chunk(b"IEND", b""))


def run_app(name, script, sim_root, args=None, expected_rc=0):
    bin_path = os.path.join(OUT, f"sim-{name}")
    env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR)
    if sim_root is not None:
        env["SIM_ROOT"] = sim_root
    else:
        env.pop("SIM_ROOT", None)
    cmd = [bin_path] + (args or [])
    t0 = time.monotonic()
    p = subprocess.run(cmd, input=script, text=True, capture_output=True, env=env, timeout=RUN_TIMEOUT)
    dt = time.monotonic() - t0
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check(f"{name}: exit code", p.returncode == expected_rc, expected_rc, p.returncode)
    bad_err = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check(f"{name}: no sanitizer error", not bad_err, "clean stderr", p.stderr.strip()[:200])
    return lines, p.stderr, p.returncode, dt


def check_refreshes(tag, lines, expect_end=True):
    refreshes = [l for l in lines if l.startswith("refresh ")]
    check(f"{tag}: emitted refreshes", len(refreshes) >= 2, ">= 2", len(refreshes))
    bad = []
    for l in refreshes:
        m = REFRESH_RE.match(l)
        if not m:
            bad.append(l)
            continue
        t, b, lf, rg = map(int, m.groups()[:4])
        if not (0 <= t <= b < H and 0 <= lf <= rg < W):
            bad.append(l)
    check(f"{tag}: refresh bounds valid", not bad, "all in 0..W-1 x 0..H-1", bad[:3])
    if expect_end:
        check(f"{tag}: ends with 'end'", bool(lines) and lines[-1] == "end", "end", lines[-1] if lines else None)


def check_dump(tag, pgm_path, png_path):
    im = load_pgm(pgm_path)
    if not check(f"{tag}: valid PGM", im is not None and im[0] == W and im[1] == H, f"{W}x{H}", None if im is None else f"{im[0]}x{im[1]}"):
        return None
    w, h, px = im
    # Top bar rows 0..39: black rule on rows 38..39, white background and black "Alpine"/status text in rows 4..35
    rule_ok = all(px[y * w + x] == 0 for y in (38, 39) for x in range(w))
    check(f"{tag}: top bar separator rule", rule_ok)
    bar_body = px[4 * w : 36 * w]
    bar_white = bar_body.count(0xFF)
    bar_dark = sum(1 for v in bar_body if v < 0x40)
    bar_grey80 = bar_body.count(0x80)
    check(f"{tag}: top bar drawn", bar_white > len(bar_body) * 0.7 and bar_dark > 400 and bar_grey80 == 0,
          "white bg + black text, no 0x80", f"white={bar_white} dark={bar_dark} g80={bar_grey80}")

    # App area rows 40..1447: drawn (not uninitialized 0x80), has bright and dark pixels
    app_px = px[BAR * w :]
    app_g80 = app_px.count(0x80)
    app_bright = sum(1 for v in app_px if v >= 0xE0)
    app_dark = sum(1 for v in app_px if v <= 0x40)
    check(f"{tag}: app area drawn", app_g80 < len(app_px) * 0.05 and app_bright > len(app_px) * 0.5 and app_dark > 2000,
          "drawn app content", f"g80={app_g80} bright={app_bright} dark={app_dark}")

    if png_path:
        write_png_grey(png_path, w, h, px)
        check(f"{tag}: wrote PNG", os.path.isfile(png_path) and os.path.getsize(png_path) > 1000)
    return px


def diff_pixels(px1, px2, y0=BAR, y1=H):
    if px1 is None or px2 is None:
        return 0
    s0, s1 = y0 * W, y1 * W
    return sum(1 for a, b in zip(px1[s0:s1], px2[s0:s1]) if a != b)


def link_fake(sim_root, name, src):
    bdir = os.path.join(sim_root, "bin")
    os.makedirs(bdir, exist_ok=True)
    dst = os.path.join(bdir, name)
    if os.path.lexists(dst):
        os.unlink(dst)
    os.symlink(src, dst)


def make_base_root(td):
    for rel in ("bin", "tmp", "etc", "run", "proc", "sys", "mnt/us/documents", "mnt/us/linux", "mnt/us/notes", "mnt/us/sketches"):
        os.makedirs(os.path.join(td, rel), exist_ok=True)


def snapshot_tmp():
    try:
        return set(os.listdir("/tmp"))
    except OSError:
        return set()


# ---- individual app tests --------------------------------------------------------------------------------------


def test_books():
    before_tmp = snapshot_tmp()
    with tempfile.TemporaryDirectory(prefix="sim-books-") as td:
        make_base_root(td)
        link_fake(td, "mutool", FAKE_MUTOOL)
        docs = os.path.join(td, "mnt/us/documents")
        with open(os.path.join(docs, "alice.epub"), "w") as f:
            f.write(json.dumps({"pages": 12, "reflow": 1, "title": "Alice in Wonderland", "author": "Lewis Carroll"}) + "\n")
        with open(os.path.join(docs, "paper.pdf"), "w") as f:
            f.write(json.dumps({"pages": 6, "reflow": 0, "title": "Attention Is All You Need", "columns": 2}) + "\n")

        d1 = os.path.join(td, "d1.pgm")
        d2 = os.path.join(td, "d2.pgm")
        # Tap row 0 in library (app LIST_Y=170, ROW_H=120 -> app y=230 -> real y=270)
        script = f"wait 100\ndump {d1}\ntap 400 270\nwait 200\ndump {d2}\n"
        lines, _, _, _ = run_app("books", script, td)
        check_refreshes("books", lines)
        px1 = check_dump("books-1", d1, os.path.join(HARNESS_OUT, "books-1.png"))
        px2 = check_dump("books-2", d2, os.path.join(HARNESS_OUT, "books-2.png"))
        check("books: screen changed after opening book", diff_pixels(px1, px2) > 20000, "> 20000", diff_pixels(px1, px2))

        # Check rendered page and state file are inside SIM_ROOT, not in /tmp
        page_pgm = os.path.join(td, "tmp/inkwell-page.pgm")
        pim = load_pgm(page_pgm)
        check("books: rendered PGM inside SIM_ROOT/tmp", pim is not None and pim[0] == W and pim[1] == H - BAR - 58)
        rdir = os.path.join(td, "mnt/us/linux/reader")
        states = [f for f in os.listdir(rdir) if f.endswith(".txt")] if os.path.isdir(rdir) else []
        check("books: state file saved in SIM_ROOT", len(states) == 1, 1, len(states))
        if states:
            txt = open(os.path.join(rdir, states[0])).read()
            check("books: state records title and pages", "Alice in Wonderland" in txt and "pages 12" in txt, "Alice + 12", txt.strip())

        # Quick PDF open check (row 1: real y = 390) + Columns mode toggle
        d3 = os.path.join(td, "d3.pgm")
        script_pdf = f"wait 100\ntap 400 390\nwait 200\ntap 500 100\nwait 100\ntap 200 1360\nwait 200\ndump {d3}\n"
        lines_pdf, _, _, _ = run_app("books", script_pdf, td)
        check_refreshes("books-pdf", lines_pdf)
        check("books-pdf: thumb rendered in SIM_ROOT/tmp", load_pgm(os.path.join(td, "tmp/inkwell-thumb.pgm")) is not None)

    after_tmp = snapshot_tmp()
    check("books: /tmp unchanged", not (after_tmp - before_tmp), "no new /tmp files", sorted(after_tmp - before_tmp))


def test_notes():
    before_tmp = snapshot_tmp()
    with tempfile.TemporaryDirectory(prefix="sim-notes-") as td:
        make_base_root(td)
        ndir = os.path.join(td, "mnt/us/notes")
        p1 = os.path.join(ndir, "shopping.txt")
        p2 = os.path.join(ndir, "ideas.txt")
        open(p1, "w").write("Groceries\nMilk, bread, coffee, apples\n")
        open(p2, "w").write("Kindle ideas\nBuild a clean test harness for every app.\n")
        os.utime(p2, (SIM_T0_S - 3600, SIM_T0_S - 3600))
        os.utime(p1, (SIM_T0_S - 600, SIM_T0_S - 600))

        d1 = os.path.join(td, "d1.pgm")
        d2 = os.path.join(td, "d2.pgm")
        # Row 0: app LIST_Y=330, ROW_H=170 -> app y=415 -> real y=455; also query 'keys' inside editor
        script = f"wait 100\ndump {d1}\ntap 400 300\nwait 200\nkeys\ndump {d2}\n"
        lines, _, _, _ = run_app("notes", script, td)
        check_refreshes("notes", lines)
        px1 = check_dump("notes-1", d1, os.path.join(HARNESS_OUT, "notes-1.png"))
        px2 = check_dump("notes-2", d2, os.path.join(HARNESS_OUT, "notes-2.png"))
        check("notes: screen changed after opening note", diff_pixels(px1, px2) > 50000, "> 50000", diff_pixels(px1, px2))

        key_lines = [KEY_RE.match(l) for l in lines if l.startswith("key ")]
        key_lines = [m for m in key_lines if m]
        check("notes: editor reports keyboard keys", len(key_lines) >= 35, ">= 35", len(key_lines))
        heights = {int(m.group(5)) - int(m.group(3)) + 1 for m in key_lines}
        check("notes: default KEY_H is 88", heights == {88}, "{88}", heights)
        kmap = {m.group(1): tuple(map(int, m.groups()[1:])) for m in key_lines}
        check("notes: has space key", "space" in kmap)

        # Type a letter using reported key center and tap Back to verify saving inside SIM_ROOT
        if "a" in kmap:
            l, t, r, b = kmap["a"]
            ax, ay = (l + r) // 2, (t + b) // 2
            script2 = f"wait 100\ntap 400 300\nwait 100\ntap {ax} {ay}\nwait 100\ntap 80 120\nwait 100\n"
            run_app("notes", script2, td)
            check("notes: typed char saved in SIM_ROOT", open(p1).read().endswith("a"))

    after_tmp = snapshot_tmp()
    check("notes: /tmp unchanged", not (after_tmp - before_tmp), "no new /tmp files", sorted(after_tmp - before_tmp))


def test_wifi():
    before_tmp = snapshot_tmp()
    with tempfile.TemporaryDirectory(prefix="sim-wifi-") as td:
        make_base_root(td)
        link_fake(td, "wpa_cli", FAKE_WPA)

        d1 = os.path.join(td, "d1.pgm")
        d2 = os.path.join(td, "d2.pgm")
        # Row 1 (CafeGuest, open): app LIST_Y=400, ROW_H=112 -> app y=568 -> real y=608
        script = f"wait 2500\ndump {d1}\ntap 400 608\nwait 1000\ndump {d2}\n"
        lines, _, _, dt = run_app("wifi", script, td)
        check_refreshes("wifi", lines)
        check("wifi: usleep virtualized (fast run)", dt < 5.0, "< 5s", f"{dt:.2f}s")
        px1 = check_dump("wifi-1", d1, os.path.join(HARNESS_OUT, "wifi-1.png"))
        px2 = check_dump("wifi-2", d2, os.path.join(HARNESS_OUT, "wifi-2.png"))
        check("wifi: screen changed after connecting", diff_pixels(px1, px2) > 5000, "> 5000", diff_pixels(px1, px2))

        st_file = os.path.join(td, "run/fake-wpa_cli.json")
        check("wifi: wpa_cli state file in SIM_ROOT", os.path.isfile(st_file))
        if os.path.isfile(st_file):
            st = json.load(open(st_file))
            cid = str(st.get("current_id"))
            cur_ssid = st.get("networks", {}).get(cid, {}).get("ssid")
            check("wifi: connected to CafeGuest in state", cur_ssid == "CafeGuest", "CafeGuest", cur_ssid)

    after_tmp = snapshot_tmp()
    check("wifi: /tmp unchanged", not (after_tmp - before_tmp), "no new /tmp files", sorted(after_tmp - before_tmp))


def test_settings():
    before_tmp = snapshot_tmp()
    with tempfile.TemporaryDirectory(prefix="sim-settings-") as td:
        make_base_root(td)
        open(os.path.join(td, "etc/alpine-release"), "w").write("3.21.0\n")
        gov_dir = os.path.join(td, "sys/devices/system/cpu/cpu0/cpufreq")
        os.makedirs(gov_dir, exist_ok=True)
        open(os.path.join(gov_dir, "scaling_governor"), "w").write("ondemand\n")
        bat_dir = os.path.join(td, "sys/class/power_supply/max77696-battery")
        os.makedirs(bat_dir, exist_ok=True)
        open(os.path.join(bat_dir, "cycle_count"), "w").write("42\n")
        # 24h battery history ending at SIM_T0_S
        with open(os.path.join(td, "mnt/us/linux/battery.log"), "w") as f:
            for k in range(25):
                ts = SIM_T0_S - (24 - k) * 1800
                if k < 10:
                    pct, st = 90 - k * 4, "Discharging"
                elif k < 16:
                    pct, st = 50 + (k - 10) * 7, "Charging"
                else:
                    pct, st = 92 - (k - 16) * 2, "Discharging"
                f.write(f"{ts} {pct} {st}\n")

        d1 = os.path.join(td, "d1.pgm")
        d2 = os.path.join(td, "d2.pgm")
        # Our Settings (ports/settings.patch): Restart (app x=56..516, y=170..262 -> real y=210..302) asks "Sure?" first; the second tap -> exit 11
        script = f"wait 100\ndump {d1}\ndown 280 256\nwait 100\ndump {d2}\nwait 100\nup\nwait 900\ntap 280 256\n"
        lines, _, _, _ = run_app("settings", script, td, expected_rc=11)
        check_refreshes("settings", lines, expect_end=False)
        check("settings: Restart tap prints exit 11", bool(lines) and lines[-1] == "exit 11", "exit 11", lines[-1] if lines else None)
        px1 = check_dump("settings-1", d1, os.path.join(HARNESS_OUT, "settings-1.png"))
        px2 = check_dump("settings-2", d2, os.path.join(HARNESS_OUT, "settings-2.png"))
        check("settings: press feedback inverted Restart button", diff_pixels(px1, px2) > 20000, "> 20000", diff_pixels(px1, px2))

    after_tmp = snapshot_tmp()
    check("settings: /tmp unchanged", not (after_tmp - before_tmp), "no new /tmp files", sorted(after_tmp - before_tmp))


def test_sketch():
    before_tmp = snapshot_tmp()
    with tempfile.TemporaryDirectory(prefix="sim-sketch-") as td:
        make_base_root(td)
        d1 = os.path.join(td, "d1.pgm")
        d2 = os.path.join(td, "d2.pgm")
        # Tap Marker tool (app x=422..522, y=25..125 -> real x=472, y=115), draw an X on canvas, dump, tap Back (real 80, 115)
        script = (
            f"wait 100\ndump {d1}\n"
            "tap 472 115\nwait 100\n"
            "swipe 240 420 830 1010 200\nwait 100\n"
            "swipe 830 420 240 1010 200\nwait 100\n"
            f"dump {d2}\n"
            "tap 80 115\nwait 100\n"
        )
        lines, _, _, _ = run_app("sketch", script, td, expected_rc=0)
        check_refreshes("sketch", lines, expect_end=False)
        check("sketch: Back tap prints exit 0", bool(lines) and lines[-1] == "exit 0", "exit 0", lines[-1] if lines else None)
        px1 = check_dump("sketch-1", d1, os.path.join(HARNESS_OUT, "sketch-1.png"))
        px2 = check_dump("sketch-2", d2, os.path.join(HARNESS_OUT, "sketch-2.png"))
        check("sketch: stroke drew dark pixels on canvas", diff_pixels(px1, px2) > 15000, "> 15000", diff_pixels(px1, px2))
        if px2 is not None:
            check("sketch: stroke intersection is black", px2[715 * W + 535] == 0x00, 0, px2[715 * W + 535])

        canvas = os.path.join(td, "mnt/us/sketches/canvas.bmp")
        check("sketch: saved canvas.bmp in SIM_ROOT", os.path.isfile(canvas) and open(canvas, "rb").read(2) == b"BM")

    after_tmp = snapshot_tmp()
    check("sketch: /tmp unchanged", not (after_tmp - before_tmp), "no new /tmp files", sorted(after_tmp - before_tmp))


# ---- protocol & isolation checks -------------------------------------------------------------------------------


def test_mutool_protocol():
    with tempfile.TemporaryDirectory(prefix="sim-mutool-") as td:
        make_base_root(td)
        book = os.path.join(td, "mnt/us/documents/x.epub")
        open(book, "w").write(json.dumps({"pages": 10, "reflow": 1, "title": "Proto Book"}) + "\n")
        env = dict(os.environ, SIM_ROOT=td)
        cmds = "\n".join([
            "open\t/mnt/us/documents/x.epub\t1072\t1350\t30",
            "layout\t1072\t1350\t44",
            "layout\t1072\t1350\t20",
            "layout\t1072\t900\t30",
            "layout\t1072\t1800\t30",
            "layout\t1072\t1350\t30",
            "bounds\t0",
            "render\t0\t1\t/tmp/p1.pgm",
            "render\t0\t1\t/tmp/p2.pgm",
            "text\t0",
            "outline",
            "open\t/mnt/us/../../../etc/passwd\t1072\t1350\t30",
            "render\t0\t1\t/tmp/../../escape.pgm",
            "quit",
        ]) + "\n"
        p = subprocess.run([sys.executable, FAKE_MUTOOL, "run", "/usr/local/share/inkwell/render.js"],
                           input=cmds, text=True, capture_output=True, env=env, timeout=10)
        out = p.stdout.splitlines()
        check("mutool: exits 0", p.returncode == 0, 0, p.returncode)
        check("mutool: open ok", len(out) >= 1 and out[0].startswith("ok\t10\t1\tProto Book"), "ok\\t10\\t1\\tProto Book...", out[0] if out else None)
        if len(out) >= 10:
            p_em44 = int(out[1].split("\t")[1])
            p_em20 = int(out[2].split("\t")[1])
            p_h900 = int(out[3].split("\t")[1])
            p_h1800 = int(out[4].split("\t")[1])
            check("mutool: pages depend on em", p_em44 > 10 > p_em20, "p(44) > 10 > p(20)", (p_em44, p_em20))
            check("mutool: pages depend on h", p_h900 > 10 > p_h1800, "p(900) > 10 > p(1800)", (p_h900, p_h1800))
            check("mutool: bounds ok", out[6] == "ok\t1072\t1350", "ok\\t1072\\t1350", out[6])
            check("mutool: render deterministic",
                  open(os.path.join(td, "tmp/p1.pgm"), "rb").read() == open(os.path.join(td, "tmp/p2.pgm"), "rb").read())
            check("mutool: text ok", out[9].startswith("ok\t"))
            check("mutool: outline emitted", any(l.startswith("o\t0\t0\t") for l in out))
            errs = [l for l in out if l.startswith("err\t")]
            check("mutool: .. escape refused", len(errs) >= 2, ">= 2 err lines", errs)


def test_isolation():
    with tempfile.TemporaryDirectory(prefix="sim-iso-") as td:
        make_base_root(td)
        # 1. Missing binary in DIR/bin -> exits 127 cleanly, wifi renders "Wi-Fi isn't running" without crashing
        d1 = os.path.join(td, "no-wpa.pgm")
        lines, _, _, _ = run_app("wifi", f"wait 2500\ndump {d1}\n", td)
        check_refreshes("iso-no-wpa", lines)
        check("iso-no-wpa: renders safely without DIR/bin/wpa_cli", load_pgm(d1) is not None)

        # 2. Path with ".." escaping DIR is refused by C harness (books CLI arg); also verifies sleep(2) is virtualized
        link_fake(td, "mutool", FAKE_MUTOOL)
        lines2, _, _, dt2 = run_app("books", "wait 2600\n", td, args=["/mnt/us/../../../../etc/passwd"], expected_rc=0)
        check("iso-escape: books rejects .. escape cleanly", any(l == "exit 0" for l in lines2), "exit 0", lines2[-1] if lines2 else None)
        check("iso-escape: sleep(2) virtualized (fast run)", dt2 < 1.5, "< 1.5s", f"{dt2:.2f}s")


def main():
    os.makedirs(HARNESS_OUT, exist_ok=True)
    needed = [os.path.join(OUT, f"sim-{a}") for a in ("books", "notes", "wifi", "settings", "sketch")]
    missing = [p for p in needed if not os.path.isfile(p)]
    if missing:
        print("missing binaries (build with apps/build.sh simapp NAME):", ", ".join(missing), file=sys.stderr)
        sys.exit(2)

    test_books()
    test_notes()
    test_wifi()
    test_settings()
    test_sketch()
    test_mutool_protocol()
    test_isolation()

    print(f"{CHECKS} checks, {len(FAILS)} failed", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
