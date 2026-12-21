#!/usr/bin/env python3
"""Self-written tests for the Sketch port (SPEC-1B sections 0 and 5).

Includes an independent BMP reader/writer to compare drawings row-by-row and byte-by-byte before
and after every exit path, height, broken file, and failing-write (full disk) scenario.

    python3 apps/ports/selftest_sketch.py             (builds sim-sketch + ARM sketch first)
    python3 apps/ports/selftest_sketch.py --no-build

Python 3 standard library only.
"""
import glob
import os
import resource
import signal
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
OUT = os.path.join(APPS, "out")
SHELL_DIR = os.path.join(ROOT, "desk", "out")

W, H, BAR = 1072, 1448, 40
APP_H = H - BAR        # 1408
BAR_H = 150            # Sketch toolbar height
CANVAS_H = APP_H - BAR_H  # 1258: what fits on the screen
SAVED_H = 1298  # a file is never shorter: Inkwell's own Sketch reads only this height
OLD_H = 1298           # Upstream Inkwell canvas height (1448 - 150)
OLD_SIZE = 1392534     # 14 + 40 + 1024 + 1072 * 1298

# Toolbar button centers in real px (app y + 40):
BACK_XY = (80, 115)     # app (16..166, 28..138)
MARKER_XY = (472, 115)  # tool_r[2]: app (422..522, 25..125)
CLEAR_XY = (720, 115)   # clear_btn: app (636..806, 35..115)
SAVE_XY = (920, 115)    # save_btn:  app (826..1016, 35..115)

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


# ---- independent BMP reader & writer -----------------------------------------------------------


def make_pattern_rows(w, h, seed=1):
    """Distinct deterministic 8-bit greyscale row bytes so any shift/flip/corruption is caught."""
    rows = []
    for y in range(h):
        # Mix row index, column index, and seed across full 0..255 byte range (avoid pure 0x00/0xFF).
        a = (y * 37 + seed * 13) & 0xFF
        b = ((y >> 4) * 53 + seed * 29 + 1) & 0xFF
        row = bytes(((x * 7 + a + (x >> 3) * b) % 251) + 2 for x in range(w))
        rows.append(row)
    return rows


def make_bmp_bytes(w, h, rows_top_down, bpp=8, planes=1, comp=0, bi_size=40, off=None, magic=b"BM"):
    stride = (w * (bpp // 8) + 3) & ~3 if bpp >= 8 else ((w * bpp + 31) // 32) * 4
    pal = b"".join(bytes((i, i, i, 0)) for i in range(256)) if bpp == 8 else b""
    if off is None:
        off = 14 + bi_size + len(pal)
    img_size = stride * max(h, 0)
    total = off + img_size
    fh = magic + struct.pack("<IHHI", total & 0xFFFFFFFF, 0, 0, off & 0xFFFFFFFF)
    ih = struct.pack("<IiiHHIIiiII", bi_size, w, h, planes, bpp, comp, img_size & 0xFFFFFFFF, 11811, 11811, 256 if bpp == 8 else 0, 256 if bpp == 8 else 0)
    extra_hdr = b"\x00" * max(0, bi_size - 40)
    gap = b"\x00" * max(0, off - (14 + bi_size + len(pal)))
    pad = b"\x00" * max(0, stride - w * max(bpp // 8, 1))
    body = bytearray()
    for y in range(len(rows_top_down) - 1, -1, -1):
        body.extend(rows_top_down[y])
        body.extend(pad)
    return fh + ih + extra_hdr + pal + gap + bytes(body)


def read_bmp(path):
    """Independent 8-bit greyscale BMP reader returning (w, h, rows_top_down, file_size) or None."""
    if not os.path.isfile(path):
        return None
    data = open(path, "rb").read()
    if len(data) < 54 or data[:2] != b"BM":
        return None
    bf_size, _, _, off = struct.unpack_from("<IHHI", data, 2)
    bi_size, w, h, planes, bpp, comp, bi_img, _, _, _, _ = struct.unpack_from("<IiiHHIIiiII", data, 14)
    if bi_size < 40 or w <= 0 or h <= 0 or planes != 1 or bpp != 8 or comp != 0:
        return None
    stride = (w + 3) & ~3
    if off < 14 + bi_size or len(data) < off + stride * h:
        return None
    # Verify identity greyscale palette when 256 entries sit right after BITMAPINFOHEADER
    if off >= 14 + bi_size + 1024:
        pal = data[14 + bi_size : 14 + bi_size + 1024]
        for i in range(256):
            if pal[4 * i : 4 * i + 3] != bytes((i, i, i)):
                return None
    rows = []
    for y in range(h):
        file_row = h - 1 - y
        pos = off + file_row * stride
        rows.append(data[pos : pos + w])
    return w, h, rows, len(data)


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


def make_root(td):
    for rel in ("bin", "tmp", "etc", "run", "proc", "sys", "mnt/us/sketches", "mnt/us/linux"):
        os.makedirs(os.path.join(td, rel), exist_ok=True)
    return os.path.join(td, "mnt/us/sketches")


def run_sketch(script, td, expected_rc=0, tag="sketch", preexec_fn=None, exe=None):
    bin_path = exe or os.path.join(OUT, "sim-sketch")
    env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=td)
    env.pop("INK_NO_SHELL", None)
    p = subprocess.run([bin_path], input=script, text=True, capture_output=True, env=env, timeout=30, preexec_fn=preexec_fn)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check(f"{tag}: exit code == {expected_rc}", p.returncode == expected_rc, f"got {p.returncode}, tail={lines[-3:]}")
    bad = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check(f"{tag}: clean sanitizers", not bad, p.stderr.strip()[:300])
    return lines, p.stderr, p.returncode


def no_stray_tmps(sdir):
    return [f for f in os.listdir(sdir) if ".tmp" in f]


def verify_untouched_rows(tag, orig_rows, new_rows, drawn_y0, drawn_y1):
    """Checks every row outside [drawn_y0, drawn_y1] is byte-for-byte identical."""
    bad = []
    for y in range(min(len(orig_rows), len(new_rows))):
        if drawn_y0 <= y <= drawn_y1:
            continue
        if new_rows[y] != orig_rows[y]:
            bad.append(y)
    check(f"{tag}: all untouched rows byte-for-byte identical", not bad, f"changed rows (first 10): {bad[:10]}")
    # Verify stroke actually changed pixels inside drawn band (pen is 7 px -> ~8 rows; marker is 16 px -> ~17 rows)
    changed_in = sum(1 for y in range(drawn_y0, drawn_y1 + 1) if new_rows[y] != orig_rows[y])
    check(f"{tag}: stroke recorded in drawn band", changed_in >= 6, f"changed_in={changed_in}")


# ---- tests -------------------------------------------------------------------------------------


def test_real_1298_and_repeat():
    with tempfile.TemporaryDirectory(prefix="st-sk-1298-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=7)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        check("1298: fixture is exact 1392534 bytes", len(orig_bytes) == OLD_SIZE, len(orig_bytes))
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)

        d1 = os.path.join(td, "d1.pgm")
        # Draw horizontal stroke at real y=490 (app y=450 -> canvas row 300), Back
        script = (
            f"wait 100\ndump {d1}\n"
            f"tap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
            "swipe 200 490 800 490 150\nwait 100\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        lines, _, _ = run_sketch(script, td, 0, "1298-back")
        check("1298-back: exits 0 on Back", lines[-1:] == ["exit 0"], lines[-3:])

        # Screen dump before drawing must show exact top 1258 rows
        im = load_pgm(d1)
        px = im[2]
        mism = [y for y in range(CANVAS_H) if px[(BAR + BAR_H + y) * W : (BAR + BAR_H + y + 1) * W] != orig_rows[y]]
        check("1298-back: screen shows exact top 1258 rows", not mism, mism[:10])

        # Backup created once, byte-for-byte equal to original
        baks = [f for f in os.listdir(sdir) if f.startswith("canvas-old-") and f.endswith(".bmp")]
        check("1298-back: one canvas-old-YYYYMMDD.bmp created", baks == ["canvas-old-20261218.bmp"], baks)
        if baks:
            check("1298-back: backup is byte-for-byte identical to original",
                  open(os.path.join(sdir, baks[0]), "rb").read() == orig_bytes)

        # Read saved canvas.bmp with our own BMP reader
        res = read_bmp(cpath)
        if check("1298-back: saved BMP valid & 1072x1298 (1392534 bytes)",
                 res is not None and res[0] == W and res[1] == OLD_H and res[3] == OLD_SIZE,
                 None if res is None else (res[0], res[1], res[3])):
            verify_untouched_rows("1298-back", orig_rows, res[2], 285, 315)
            # Explicitly check all 40 hidden rows (1258..1297)
            hid_ok = all(res[2][y] == orig_rows[y] for y in range(CANVAS_H, OLD_H))
            check("1298-back: all 40 hidden rows (1258..1297) byte-for-byte identical", hid_ok)
        check("1298-back: no stray temp files", not no_stray_tmps(sdir), no_stray_tmps(sdir))

        # Second run: draw at canvas row 600 (real y=790); backup must NOT be overwritten or duplicated
        saved_after_1 = read_bmp(cpath)[2]
        script2 = (
            "wait 100\nswipe 300 790 700 790 120\nwait 100\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        run_sketch(script2, td, 0, "1298-second-run")
        baks2 = [f for f in os.listdir(sdir) if f.startswith("canvas-old-") and f.endswith(".bmp")]
        check("1298-second-run: still only one backup", baks2 == ["canvas-old-20261218.bmp"], baks2)
        check("1298-second-run: original backup untouched",
              open(os.path.join(sdir, baks2[0]), "rb").read() == orig_bytes)
        res2 = read_bmp(cpath)
        if check("1298-second-run: still 1072x1298", res2 is not None and res2[1] == OLD_H):
            verify_untouched_rows("1298-second-run", saved_after_1, res2[2], 585, 615)
            check("1298-second-run: hidden rows still intact",
                  all(res2[2][y] == orig_rows[y] for y in range(CANVAS_H, OLD_H)))


def test_every_way_out():
    # 1. Restart from Control Panel (exit 11) and Power off from Control Panel (exit 12)
    for name, tap_x, rc in (("panel-restart", 600, 11), ("panel-poweroff", 900, 12)):
        with tempfile.TemporaryDirectory(prefix=f"st-sk-{name}-") as td:
            sdir = make_root(td)
            orig_rows = make_pattern_rows(W, OLD_H, seed=rc)
            orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
            cpath = os.path.join(sdir, "canvas.bmp")
            open(cpath, "wb").write(orig_bytes)
            # Draw at canvas row 500 (real y=690, well below panel 64..503), open panel, confirm twice
            script = (
                f"wait 100\ntap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
                "swipe 200 690 800 690 150\nwait 100\n"
                "swipe 900 20 900 320 300\nwait 200\n"
                f"tap {tap_x} 430\nwait 200\ntap {tap_x} 430\nwait 200\n"
            )
            lines, _, _ = run_sketch(script, td, rc, name)
            check(f"{name}: prints exit {rc}", lines[-1:] == [f"exit {rc}"], lines[-3:])
            res = read_bmp(cpath)
            if check(f"{name}: atexit saved 1298-row BMP", res is not None and res[1] == OLD_H and res[3] == OLD_SIZE):
                # Rows 0..320 include the panel overlap area (real 64..503 -> canvas 0..313): must NOT contain panel!
                verify_untouched_rows(name, orig_rows, res[2], 485, 515)
            check(f"{name}: backup created identically",
                  open(os.path.join(sdir, "canvas-old-20261218.bmp"), "rb").read() == orig_bytes)
            check(f"{name}: no stray temp files", not no_stray_tmps(sdir))

    # 2. Power button: sleeps, wakes back to the drawing (stays running), saves before sleep & on Back
    with tempfile.TemporaryDirectory(prefix="st-sk-power-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=21)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)
        dw = os.path.join(td, "woke.pgm")
        # Draw at canvas row 200 (real y=390), press power (sleeps 10s, wakes), dump, draw at row 700 (real y=890), Back
        script = (
            f"wait 100\ntap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
            "swipe 200 390 700 390 120\nwait 100\n"
            "wake 10000\npower\nwait 200\n"
            f"dump {dw}\n"
            "swipe 200 890 700 890 120\nwait 100\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        lines, _, _ = run_sketch(script, td, 0, "power-sleep-wake")
        check("power-sleep-wake: slept and woke", "sleep" in lines and "wake" in lines)
        check("power-sleep-wake: stayed alive after power, then exited on Back", lines[-1:] == ["exit 0"], lines[-3:])
        # After wake, first stroke (real y=390, x=450) is still black on screen!
        pw = load_pgm(dw)[2]
        check("power-sleep-wake: drawing survived sleep/wake on screen", pw[390 * W + 450] == 0x00, pw[390 * W + 450])
        res = read_bmp(cpath)
        if check("power-sleep-wake: saved 1298-row BMP", res is not None and res[1] == OLD_H):
            # Both strokes present; every other row (including 40 hidden rows) byte-for-byte identical
            bad = [y for y in range(OLD_H) if not (185 <= y <= 215 or 685 <= y <= 715) and res[2][y] != orig_rows[y]]
            check("power-sleep-wake: untouched visible + 40 hidden rows identical", not bad, bad[:10])
            check("power-sleep-wake: pre-sleep stroke saved", res[2][200][450] == 0x00)
            check("power-sleep-wake: post-wake stroke saved", res[2][700][450] == 0x00)

    # 3. No bar in an app: a tap at the old Alpine place does nothing; Back still saves and leaves (exit 0, never 13).
    with tempfile.TemporaryDirectory(prefix="st-sk-exit13-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=13)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)

        # Draw at canvas row 400 (real y=590), tap the top rows (no bar), then Back
        script13 = (
            f"wait 100\ntap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
            "swipe 200 590 800 590 150\nwait 100\n"
            "tap 60 20\nwait 200\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        lines13, _, _ = run_sketch(script13, td, 0, "exit13")
        check("no bar: a tap in the top rows does not exit 13; Back exits 0", lines13[-1:] == ["exit 0"] and "exit 13" not in lines13, lines13[-3:])
        res13 = read_bmp(cpath)
        if check("exit13: Back saved 1298-row BMP", res13 is not None and res13[1] == OLD_H and res13[3] == OLD_SIZE):
            verify_untouched_rows("exit13", orig_rows, res13[2], 385, 415)
        check("exit13: backup created identically",
              open(os.path.join(sdir, "canvas-old-20261218.bmp"), "rb").read() == orig_bytes)

    # 4. Bottom-edge stroke & ink_set_home_swipe(0) call check
    patched_src = open(os.path.join(APPS, "build", "simapp-sketch", "src", "ui", "sketch.c")).read()
    check("home-swipe: sketch.c calls ink_set_home_swipe(0)", "ink_set_home_swipe(0)" in patched_src)
    with tempfile.TemporaryDirectory(prefix="st-sk-bottom-") as td:
        sdir = make_root(td)
        script_bot = (
            f"wait 100\ntap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
            "swipe 300 1445 700 1360 150\nwait 100\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        run_sketch(script_bot, td, 0, "bottom-edge")
        rb = read_bmp(os.path.join(sdir, "canvas.bmp"))
        check("bottom-edge: stroke starting at y=1445 drew bottom canvas row",
              rb is not None and rb[1] == SAVED_H and rb[2][CANVAS_H - 1][300] == 0x00)


def test_taller_shorter_and_same():
    # Taller: 2000 and 4000 (max)
    for h in (2000, 4000):
        with tempfile.TemporaryDirectory(prefix=f"st-sk-h{h}-") as td:
            sdir = make_root(td)
            orig_rows = make_pattern_rows(W, h, seed=h % 97 + 1)
            orig_bytes = make_bmp_bytes(W, h, orig_rows)
            cpath = os.path.join(sdir, "canvas.bmp")
            open(cpath, "wb").write(orig_bytes)
            script = (
                f"wait 100\ntap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
                "swipe 250 490 750 490 120\nwait 100\n"
                f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
            )
            run_sketch(script, td, 0, f"taller-{h}")
            res = read_bmp(cpath)
            if check(f"taller-{h}: saved with full height {h}", res is not None and res[1] == h):
                verify_untouched_rows(f"taller-{h}", orig_rows, res[2], 285, 315)
            check(f"taller-{h}: backup matches original",
                  open(os.path.join(sdir, "canvas-old-20261218.bmp"), "rb").read() == orig_bytes)

    # Shorter: 1 (min) and 600
    for h in (1, 600):
        with tempfile.TemporaryDirectory(prefix=f"st-sk-h{h}-") as td:
            sdir = make_root(td)
            orig_rows = make_pattern_rows(W, h, seed=h + 5)
            orig_bytes = make_bmp_bytes(W, h, orig_rows)
            cpath = os.path.join(sdir, "canvas.bmp")
            open(cpath, "wb").write(orig_bytes)
            d1 = os.path.join(td, "d1.pgm")
            # Draw below original rows at canvas row 800 (real y=990)
            script = (
                f"wait 100\ndump {d1}\n"
                f"tap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
                "swipe 250 990 750 990 120\nwait 100\n"
                f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
            )
            run_sketch(script, td, 0, f"shorter-{h}")
            px = load_pgm(d1)[2]
            top_ok = all(px[(BAR + BAR_H + y) * W : (BAR + BAR_H + y + 1) * W] == orig_rows[y] for y in range(h))
            bot_white = all(px[(BAR + BAR_H + y) * W : (BAR + BAR_H + y + 1) * W] == b"\xff" * W for y in range(h, CANVAS_H))
            check(f"shorter-{h}: screen shows top {h} rows + white below", top_ok and bot_white)
            res = read_bmp(cpath)
            if check(f"shorter-{h}: saved at height {SAVED_H}", res is not None and res[1] == SAVED_H):
                orig_ok = all(res[2][y] == orig_rows[y] for y in range(h))
                check(f"shorter-{h}: all {h} original rows byte-for-byte identical", orig_ok)
                check(f"shorter-{h}: new stroke saved below", res[2][800][500] == 0x00)
            check(f"shorter-{h}: backup matches original",
                  open(os.path.join(sdir, "canvas-old-20261218.bmp"), "rb").read() == orig_bytes)

    # Exact canvas height (1258): NO canvas-old backup created
    with tempfile.TemporaryDirectory(prefix="st-sk-1258-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, CANVAS_H, seed=33)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(make_bmp_bytes(W, CANVAS_H, orig_rows))
        run_sketch(f"wait 100\nswipe 200 490 600 490 100\nwait 100\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n", td, 0, "same-1258")
        baks = [f for f in os.listdir(sdir) if f.startswith("canvas-old-")]
        check("same-1258: no canvas-old backup created", not baks, baks)
        res = read_bmp(cpath)
        if check("same-1258: saved valid 1298-row BMP", res is not None and res[1] == SAVED_H):
            verify_untouched_rows("same-1258", orig_rows, res[2], 285, 315)


def test_broken_files():
    good10 = make_pattern_rows(W, 10, seed=9)
    bad_off_max = bytearray(make_bmp_bytes(W, 10, good10))
    struct.pack_into("<I", bad_off_max, 10, 0xFFFFFFFF)
    cases = [
        ("empty", b""),
        ("garbage", b"not a bmp at all!!!!"),
        ("bad-magic", make_bmp_bytes(W, 10, good10, magic=b"XX")),
        ("height-0", make_bmp_bytes(W, 0, [])),
        ("height-neg", make_bmp_bytes(W, -10, good10)),
        ("height-4001", make_bmp_bytes(W, 4001, [])),  # header claims 4001
        ("width-1000", make_bmp_bytes(1000, 10, make_pattern_rows(1000, 10))),
        ("bpp-24", make_bmp_bytes(W, 10, [b"\x80" * (W * 3) for _ in range(10)], bpp=24)),
        ("compressed-rle", make_bmp_bytes(W, 10, good10, comp=1)),
        ("truncated-pixels", make_bmp_bytes(W, OLD_H, make_pattern_rows(W, 500))[: 1078 + 500 * W]),
        ("bad-offset-20", make_bmp_bytes(W, 10, good10, off=20)),
        ("bad-offset-max", bytes(bad_off_max)),
        ("bad-bisize-20", make_bmp_bytes(W, 10, good10, bi_size=20)),
    ]
    for name, payload in cases:
        with tempfile.TemporaryDirectory(prefix=f"st-sk-bad-{name}-") as td:
            sdir = make_root(td)
            cpath = os.path.join(sdir, "canvas.bmp")
            open(cpath, "wb").write(payload)
            d1 = os.path.join(td, "d1.pgm")
            run_sketch(f"wait 100\ndump {d1}\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n", td, 0, f"broken-{name}")
            px = load_pgm(d1)[2]
            white_canvas = px[(BAR + BAR_H) * W :] == b"\xff" * (W * CANVAS_H)
            check(f"broken-{name}: rejected cleanly, blank white canvas", white_canvas)
            res = read_bmp(cpath)
            check(f"broken-{name}: saved fresh valid {CANVAS_H}-row BMP on exit",
                  res is not None and res[0] == W and res[1] == SAVED_H)
            kept = [f for f in os.listdir(sdir) if f.startswith("canvas-old-")]
            check(f"broken-{name}: the unreadable file is kept, byte for byte",
                  kept == [] if not payload else len(kept) == 1 and open(os.path.join(sdir, kept[0]), "rb").read() == payload, str(kept))


def test_full_disk_failing_write():
    def limit_fsize():
        # Simulate disk running out of space after ~400 KB mid-write
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (400_000, 400_000))

    # Case A: mid-write failure during backup copy (no existing backup)
    with tempfile.TemporaryDirectory(prefix="st-sk-fullA-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=51)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)
        script = f"wait 100\nswipe 200 490 800 490 120\nwait 100\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        run_sketch(script, td, 0, "fulldisk-backup", preexec_fn=limit_fsize)
        check("fulldisk-backup: original canvas.bmp 100% untouched", open(cpath, "rb").read() == orig_bytes)
        check("fulldisk-backup: no partial canvas-old file left",
              not [f for f in os.listdir(sdir) if f.startswith("canvas-old-")])
        check("fulldisk-backup: no stray temp files left", not no_stray_tmps(sdir), no_stray_tmps(sdir))

    # Case B: mid-write failure during save_bmp("canvas.bmp") itself (backup already exists)
    with tempfile.TemporaryDirectory(prefix="st-sk-fullB-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=52)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)
        open(os.path.join(sdir, "canvas-old-20261201.bmp"), "wb").write(b"prior")
        script = f"wait 100\nswipe 200 490 800 490 120\nwait 100\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        run_sketch(script, td, 0, "fulldisk-save", preexec_fn=limit_fsize)
        check("fulldisk-save: original canvas.bmp 100% untouched after mid-write EFBIG",
              open(cpath, "rb").read() == orig_bytes)
        check("fulldisk-save: no stray temp files left", not no_stray_tmps(sdir), no_stray_tmps(sdir))

    # Case C: read-only directory (cannot create temp file); Save button shows Couldn't save, Back keeps old file
    with tempfile.TemporaryDirectory(prefix="st-sk-ro-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=53)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)
        os.chmod(sdir, 0o555)
        try:
            script = (
                f"wait 100\ntap {SAVE_XY[0]} {SAVE_XY[1]}\nwait 1200\n"
                f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
            )
            run_sketch(script, td, 0, "readonly-dir")
        finally:
            os.chmod(sdir, 0o755)
        check("readonly-dir: original canvas.bmp 100% untouched", open(cpath, "rb").read() == orig_bytes)
        check("readonly-dir: no sketch-* file created",
              not [f for f in os.listdir(sdir) if f.startswith("sketch-")])
        check("readonly-dir: no stray temp files", not no_stray_tmps(sdir))


def test_save_toast_gestures_and_clear():
    # 1. Save button writes dated BMP with full 1298 rows, poll(0,0,900) keeps bar live during toast
    with tempfile.TemporaryDirectory(prefix="st-sk-savebtn-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=61)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        open(os.path.join(sdir, "canvas.bmp"), "wb").write(orig_bytes)
        # Change battery mid-toast (at +300 ms after Save tap) to verify poll() ticks bar during 900 ms toast!
        script = (
            f"wait 100\ntap {MARKER_XY[0]} {MARKER_XY[1]}\nwait 100\n"
            "swipe 200 490 600 490 120\nwait 100\n"
            f"tap {SAVE_XY[0]} {SAVE_XY[1]}\n"
            "wait 300\nbattery 41\nwait 1200\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        lines, _, _ = run_sketch(script, td, 0, "save-btn")
        sketches = [f for f in os.listdir(sdir) if f.startswith("sketch-") and f.endswith(".bmp")]
        check("save-btn: wrote dated sketch-*.bmp", len(sketches) == 1, sketches)
        if sketches:
            rs = read_bmp(os.path.join(sdir, sketches[0]))
            if check("save-btn: dated BMP has all 1298 rows", rs is not None and rs[1] == OLD_H):
                verify_untouched_rows("save-btn", orig_rows, rs[2], 285, 315)
        bar_refs = [l for l in lines if "top=0 bottom=39 left=0 right=1071" in l]
        check("save-btn: no bar refresh during the toast (there is no bar in an app; only the start-up blank rows)", len(bar_refs) == 1, bar_refs)

    # 2. Exiting mid-toast must unsnap toast_under before saving canvas.bmp
    with tempfile.TemporaryDirectory(prefix="st-sk-midtoast-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, CANVAS_H, seed=62)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(make_bmp_bytes(W, CANVAS_H, orig_rows))
        # Script ends 200 ms into the 900 ms toast!
        run_sketch(f"wait 100\ntap {SAVE_XY[0]} {SAVE_XY[1]}\nwait 200\n", td, 0, "mid-toast-exit")
        rm = read_bmp(cpath)
        check("mid-toast-exit: canvas.bmp has NO toast pixels baked in",
              rm is not None and rm[2][:CANVAS_H] == orig_rows)

    # 3. Toolbar drag >= 24 px ignored; swipe right on canvas draws (does NOT exit); Clear backs up old file
    with tempfile.TemporaryDirectory(prefix="st-sk-gest-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=63)
        orig_bytes = make_bmp_bytes(W, OLD_H, orig_rows)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(orig_bytes)
        d_before_clear = os.path.join(td, "bc.pgm")
        script = (
            "wait 100\n"
            # Drag >= 24 px on Back -> must NOT exit
            f"swipe {BACK_XY[0]} {BACK_XY[1]} {BACK_XY[0] + 40} {BACK_XY[1]} 120\nwait 100\n"
            # Drag >= 24 px on Clear -> must NOT clear
            f"swipe {CLEAR_XY[0]} {CLEAR_XY[1]} {CLEAR_XY[0] + 40} {CLEAR_XY[1]} 120\nwait 100\n"
            # Swipe right on canvas (dx = 400 >= 180) -> draws stroke, does NOT exit!
            "swipe 200 690 600 690 150\nwait 100\n"
            f"dump {d_before_clear}\n"
            # Real tap on Clear -> clears canvas + drops extra_rows, but backup still preserves original 1298-row file
            f"tap {CLEAR_XY[0]} {CLEAR_XY[1]}\nwait 100\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        lines, _, _ = run_sketch(script, td, 0, "gest-clear")
        check("gest-clear: exited only on final Back tap", lines[-1:] == ["exit 0"], lines[-3:])
        pbc = load_pgm(d_before_clear)[2]
        # Before Clear tap, original row 100 was still present (drag on Clear did NOT clear) and swipe drew at y=690
        check("gest-clear: drag on Clear did not clear",
              pbc[(BAR + BAR_H + 100) * W : (BAR + BAR_H + 101) * W] == orig_rows[100])
        check("gest-clear: swipe right on canvas drew ink (not Back)", pbc[690 * W + 400] == 0x00)
        # After Clear + Back: backup preserved original 1298-row file; new canvas is white 1258 rows
        check("gest-clear: original 1298-row file preserved in backup",
              any(open(p, "rb").read() == orig_bytes for p in glob.glob(os.path.join(sdir, "canvas-old-*.bmp"))))
        rc = read_bmp(cpath)
        check("gest-clear: cleared canvas is clean white 1258 rows",
              rc is not None and rc[1] == SAVED_H and all(r == b"\xff" * W for r in rc[2]))


def test_foreign_canvas_backup():
    with tempfile.TemporaryDirectory(prefix="st-sk-backup2-") as td:
        sdir = make_root(td)
        cpath = os.path.join(sdir, "canvas.bmp")
        first_rows = [b"\x41" * W for _ in range(2000)]
        first_bytes = make_bmp_bytes(W, 2000, first_rows)
        open(cpath, "wb").write(first_bytes)
        run_sketch(f"wait 100\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n", td, 0, "foreign-1")
        second_rows = [b"\x42" * W for _ in range(600)]
        second_bytes = make_bmp_bytes(W, 600, second_rows)
        open(cpath, "wb").write(second_bytes)
        run_sketch(f"wait 100\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n", td, 0, "foreign-2")
        kept = [open(os.path.join(sdir, f), "rb").read() for f in sorted(os.listdir(sdir))
                if f.startswith("canvas-old-") and f.endswith(".bmp")]
        check("foreign-backup: first foreign canvas kept", first_bytes in kept)
        check("foreign-backup: second foreign canvas also backed up", second_bytes in kept)


def test_two_saves_same_second():
    with tempfile.TemporaryDirectory(prefix="st-sk-collision-") as td:
        sdir = make_root(td)
        script = (
            f"tap {SAVE_XY[0]} {SAVE_XY[1]}\n"
            "swipe 200 490 800 490 150\n"
            f"tap {SAVE_XY[0]} {SAVE_XY[1]}\n"
            f"wait 2000\ntap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        run_sketch(script, td, 0, "save-collision")
        sketches = sorted(f for f in os.listdir(sdir) if f.startswith("sketch-") and f.endswith(".bmp"))
        check("save-collision: two Saves make two files", len(sketches) == 2, sketches)
        imgs = [read_bmp(os.path.join(sdir, f)) for f in sketches]
        blank = [im for im in imgs if im is not None and im[2][300] == b"\xff" * W]
        drawn = [im for im in imgs if im is not None and 0 in im[2][300]]
        check("save-collision: first snapshot kept (white stroke row)", len(blank) == 1, sketches)
        check("save-collision: second snapshot has the stroke", len(drawn) == 1, sketches)


def test_sigterm_saves_and_ends():
    with tempfile.TemporaryDirectory(prefix="st-sk-term-") as td:
        sdir = make_root(td)
        orig_rows = make_pattern_rows(W, OLD_H, seed=71)
        cpath = os.path.join(sdir, "canvas.bmp")
        open(cpath, "wb").write(make_bmp_bytes(W, OLD_H, orig_rows))
        env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=td, SIM_REALTIME="1")
        env.pop("INK_NO_SHELL", None)
        p = subprocess.Popen([os.path.join(OUT, "sim-sketch")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, env=env)
        p.stdin.write("wait 100\nswipe 200 490 800 490 150\nwait 10000\n")
        p.stdin.close()
        time.sleep(1.0)
        alive = p.poll() is None
        t0 = time.monotonic()
        p.terminate()
        try:
            rc = p.wait(timeout=1.0)
            ended = time.monotonic() - t0 < 1.0
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            rc, ended = None, False
        out, err = p.stdout.read(), p.stderr.read()
        check("sigterm: alive before SIGTERM", alive)
        check("sigterm: ends within 1 s after SIGTERM", ended and rc == 0, (rc, out[-200:], err[-200:]))
        res = read_bmp(cpath)
        check("sigterm: drawing saved before exit", res is not None and res[2][300] != orig_rows[300] and 0 in res[2][300])
        check("sigterm: clean sanitizers", not any(k in err for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:")), err[-300:])


def main():
    if "--no-build" not in sys.argv:
        for mode in ("simapp", "app"):
            p = subprocess.run(["./build.sh", mode, "sketch"], cwd=APPS, capture_output=True, text=True)
            check(f"build {mode} sketch: exit 0", p.returncode == 0, p.stderr[-400:])
            check(f"build {mode} sketch: no warnings", p.stderr.strip() == "", p.stderr.strip()[:400])

    test_real_1298_and_repeat()
    test_every_way_out()
    test_taller_shorter_and_same()
    test_broken_files()
    test_full_disk_failing_write()
    test_save_toast_gestures_and_clear()
    test_foreign_canvas_backup()
    test_two_saves_same_second()
    test_sigterm_saves_and_ends()

    print(f"{CHECKS} checks, {len(FAILS)} failed (self-written)", flush=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
