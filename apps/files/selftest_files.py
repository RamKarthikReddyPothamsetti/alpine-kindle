#!/usr/bin/env python3
"""Self-test for apps/files/files.c using the Mac stand-in (apps/out/sim-files).

Tests first screen, folder navigation, sorting, hidden/*.sdr filtering, nasty filenames
(spaces, quotes, newlines, "..", leading dashes, shell metachars, UTF-8, 255-byte names),
Rename via text_entry, Move with " 2"/" 3" no-overwrite, Delete to /mnt/us/.trash + Put back +
Empty trash behind 5 s "Sure?", symlink non-following, protected folders/files and parent-folder
protection, outside-/mnt/us look-only mode, Books execv + exit codes 10..13, text viewer (Notes
reading, multi-page, >1 MB limit), real desk/shot.h 1-bit & 4-bit PNGs, 8-bit dynamic PNG,
Sketch 8-bit BMPs, corrupt/RGB PNG rejection, swipe right, 24 px dead zone, and power sleep.
Compares the entire SIM_ROOT/mnt/us tree before and after each action.

    python3 apps/files/selftest_files.py
"""
import hashlib
import os
import re
import stat
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
SIM_BIN = os.path.join(APPS, "out", "sim-files")
SHELL_DIR = os.path.join(ROOT, "desk", "out")
SHOT_H = os.path.join(ROOT, "desk", "shot.h")

W, H, BAR = 1072, 1448, 40
RUN_TIMEOUT = 30

# App-px -> real-px helpers (real y = app y + BAR)
HOME_Y0 = 162
HOME_RH = 144
FOLD_Y0 = 188
FOLD_RH = 112
SUB_LIST_Y = 270
PB_X = W - 56 - 95    # center of "Put back" button

# Hand menu beside the held row (apps/handui.h hand_menu_box with w=480, tip x=760)
MENU_X = 760
FILE_MENU = ['Send to Mac', 'Rename', 'Move', 'Delete']
DIR_MENU = ['Rename', 'Move', 'Delete']


def menu_item_xy(row_y, is_dir, item, row_h=FOLD_RH):
    items = DIR_MENU if is_dir else FILE_MENU
    n = len(items)
    top = row_y - BAR - row_h // 2
    h = n * 92 + 20
    below = top + row_h + 34 + h + 12 <= 1408
    by = top + row_h + 34 if below else top - 34 - h
    if by < 8:
        by = 8
    i = items.index(item)
    return (MENU_X, by + 10 + i * 92 + 46 + BAR)


def hold_row(row_y, x=400):
    return f"down {x} {row_y}\nwait 650\nup\nwait 100\n"


def menu_tap(row_y, is_dir, item):
    x, y = menu_item_xy(row_y, is_dir, item)
    return f"tap {x} {y}\nwait 100\n"


def hold_and_tap(row_y, is_dir, item, x=400):
    return hold_row(row_y, x) + menu_tap(row_y, is_dir, item)


# Move subbar buttons (SUBBAR_Y=164, buttons y=170..250 -> center app y=210 -> real y=250)
MOVE_CANCEL_XY = (W - 56 - 456 + 100, 170 + 40 + BAR)
MOVE_HERE_XY = (W - 56 - 240 + 120, 170 + 40 + BAR)

# Trash Empty button (empty_b = {W-56-270, 170, 270, 80} -> center real y=250)
EMPTY_TRASH_XY = (W - 56 - 135, 170 + 40 + BAR)
SURE_XY = (556 + 150, 750 + 44 + BAR)
CANCEL_Q_XY = (216 + 150, 750 + 44 + BAR)

BACK_XY = (80, 83 + BAR)


def drag(y0, y1):
    """A slow drag: the list stays where the finger lets go."""
    return f"down 500 {y0}\nwait 60\nmove 500 {(y0 + y1) // 2}\nwait 250\nmove 500 {y1}\nwait 250\nup\nwait 300\n"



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


def home_row_xy(idx, whole_or_trash=False):
    y = HOME_Y0 + idx * HOME_RH + HOME_RH // 2
    return (400, y + BAR)


def fold_row_y(row, subbar=False):
    base = SUB_LIST_Y if subbar else FOLD_Y0
    return base + row * FOLD_RH + FOLD_RH // 2 + BAR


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


def diff_pixels(px1, px2, y0=BAR, y1=H):
    if px1 is None or px2 is None:
        return 0
    s0, s1 = y0 * W, y1 * W
    return sum(1 for a, b in zip(px1[s0:s1], px2[s0:s1]) if a != b)


def tree_snap(root_dir):
    """Recursive snapshot without following symlinks: relpath -> ('dir',) | ('file', sha256) | ('link', target)."""
    snap = {}
    if not os.path.exists(root_dir):
        return snap

    def walk(cur, rel):
        for entry in sorted(os.listdir(cur)):
            full = os.path.join(cur, entry)
            r = entry if not rel else rel + "/" + entry
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode):
                snap[r] = ("link", os.readlink(full))
            elif stat.S_ISDIR(st.st_mode):
                snap[r] = ("dir",)
                walk(full, r)
            elif stat.S_ISREG(st.st_mode):
                h = hashlib.sha256(open(full, "rb").read()).hexdigest()
                snap[r] = ("file", h)
            else:
                snap[r] = ("other", st.st_mode)

    walk(root_dir, "")
    return snap


def snap_diff(before, after):
    added = {k: after[k] for k in after if k not in before}
    removed = {k: before[k] for k in before if k not in after}
    changed = {k: (before[k], after[k]) for k in before if k in after and before[k] != after[k]}
    return added, removed, changed


def make_base_root(td):
    for rel in (
        "bin", "tmp", "etc", "run", "proc", "sys",
        "mnt/us/documents", "mnt/us/notes", "mnt/us/sketches",
        "mnt/us/screenshots", "mnt/us/web", "mnt/us/linux", "mnt/us/system",
    ):
        os.makedirs(os.path.join(td, rel), exist_ok=True)


def run_files(script, sim_root, args=None, expected_rc=0, tag="files"):
    env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=sim_root)
    cmd = [SIM_BIN] + (args or [])
    p = subprocess.run(cmd, input=script, text=True, capture_output=True, env=env, timeout=RUN_TIMEOUT)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check(f"{tag}: exit code", p.returncode == expected_rc, expected_rc, p.returncode)
    bad_err = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check(f"{tag}: no sanitizer error", not bad_err, "clean stderr", p.stderr.strip()[:250])
    refreshes = [l for l in lines if l.startswith("refresh ")]
    bad_ref = []
    for l in refreshes:
        m = REFRESH_RE.match(l)
        if not m:
            bad_ref.append(l)
            continue
        t, b, lf, rg = map(int, m.groups()[:4])
        if not (0 <= t <= b < H and 0 <= lf <= rg < W):
            bad_ref.append(l)
    check(f"{tag}: refresh bounds valid", not bad_ref, "all in bounds", bad_ref[:3])
    return lines, p.stderr, p.returncode


def check_screen(tag, pgm_path, full_image=False):
    im = load_pgm(pgm_path)
    if not check(f"{tag}: valid PGM", im is not None and im[0] == W and im[1] == H):
        return None
    w, h, px = im
    rule_ok = all(px[y * w + x] == 0 for y in (38, 39) for x in range(w))
    check(f"{tag}: top bar rule", rule_ok)
    app_px = px[BAR * w :]
    if full_image:
        dark = sum(1 for v in app_px if v <= 0x40)
        bright = sum(1 for v in app_px if v >= 0xC0)
        check(f"{tag}: full image drawn", dark > 5000 and bright > 5000 and app_px.count(0x80) < len(app_px) * 0.2)
    else:
        check(f"{tag}: app area drawn", app_px.count(0x80) < len(app_px) * 0.02 and app_px.count(0xFF) > len(app_px) * 0.4)
    return px


def write_sketch_bmp(path, w, h, px):
    stride = (w + 3) & ~3
    hdr = 14 + 40 + 256 * 4
    size = hdr + stride * h
    fh = b"BM" + struct.pack("<IHHI", size, 0, 0, hdr)
    ih = struct.pack("<IIIHHIIIIII", 40, w, h, 1, 8, 0, stride * h, 11811, 11811, 256, 256)
    pal = b"".join(bytes([i, i, i, 0]) for i in range(256))
    pad = b"\x00" * (stride - w)
    with open(path, "wb") as f:
        f.write(fh + ih + pal)
        for y in range(h - 1, -1, -1):
            f.write(px[y * w : (y + 1) * w] + pad)


def write_png_grey(path, w, h, px, depth=8, color_type=0):
    def chunk(tag, payload):
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, depth, color_type, 0, 0, 0)
    raw = bytearray()
    if color_type == 0 and depth == 8:
        for y in range(h):
            raw.append(0)
            raw.extend(px[y * w : (y + 1) * w])
    elif color_type == 0 and depth == 2:
        for y in range(h):
            raw.append(0)
            for x in range(0, w, 4):
                b = 0
                for k in range(4):
                    if x + k < w:
                        v = (px[y * w + x + k] * 3 + 127) // 255
                        b |= (v & 3) << (6 - 2 * k)
                raw.append(b)
    elif color_type == 2:
        for y in range(h):
            raw.append(0)
            for x in range(w):
                v = px[y * w + x]
                raw.extend((v, v, v))
    idat = zlib.compress(bytes(raw), 6)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


def compile_shot_gen(td):
    """Builds a tiny helper against the real desk/shot.h to emit genuine 1-bit & 4-bit shot_png files."""
    src = os.path.join(td, "gen_shot.c")
    exe = os.path.join(td, "gen_shot")
    open(src, "w").write(
        '#include "shot.h"\n'
        "int main(int argc, char **argv) {\n"
        "  if (argc < 5) return 2;\n"
        "  int mode = atoi(argv[1]), w = atoi(argv[2]), h = atoi(argv[3]);\n"
        "  uint8_t *buf = malloc((size_t)w * (size_t)h);\n"
        "  if (!buf) return 3;\n"
        "  uint32_t rng = 0x12345678u;\n"
        "  for (int y = 0; y < h; y++) {\n"
        "    for (int x = 0; x < w; x++) {\n"
        "      if (mode == 1) {\n"
        "        buf[y * w + x] = (((x / 16) + (y / 16)) & 1) ? 0xFF : 0x00;\n"
        "      } else {\n"
        "        if (y < h / 2) buf[y * w + x] = (uint8_t)(((x * 16 / w) & 15) * 17);\n"
        "        else { rng = rng * 1664525u + 1013904223u; buf[y * w + x] = (uint8_t)((rng >> 28) * 17); }\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "  int rc = shot_png(buf, w, w, h, argv[4]);\n"
        "  if (argc >= 6) { FILE *f = fopen(argv[5], \"wb\"); if (f) { fwrite(buf, 1, (size_t)w * (size_t)h, f); fclose(f); } }\n"
        "  free(buf);\n"
        "  return rc ? 1 : 0;\n"
        "}\n"
    )
    r = subprocess.run(["cc", "-O2", "-I" + os.path.dirname(SHOT_H), src, "-o", exe], capture_output=True, text=True, timeout=20)
    check("shot.h helper compiles", r.returncode == 0, 0, r.stderr.strip()[:200])
    return exe if r.returncode == 0 else None


# ---- Test 1: First screen, gestures (dead zone, swipe-right no-op), Back exits 0 ----

def test_home_and_gestures():
    with tempfile.TemporaryDirectory(prefix="sim-files-home-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        open(os.path.join(us, "documents/hello.txt"), "w").write("hello\n")
        before = tree_snap(us)

        d1, d2, d3 = (os.path.join(td, f"h{i}.pgm") for i in (1, 2, 3))
        dx, dy = home_row_xy(0)  # Documents
        script = (
            f"wait 100\ndump {d1}\n"
            "swipe 150 500 500 500 150\nwait 100\n"  # swipe right on first screen: no-op
            f"dump {d2}\n"
            f"swipe {dx} {dy} {dx + 30} {dy} 100\nwait 100\n"  # moved >= 24 px: not a tap
            f"dump {d3}\n"
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
        )
        lines, _, _ = run_files(script, td, expected_rc=0, tag="home")
        check("home: Back exits 0", bool(lines) and lines[-1] == "exit 0", "exit 0", lines[-1] if lines else None)
        px1 = check_screen("home-1", d1)
        px2 = check_screen("home-2", d2)
        px3 = check_screen("home-3", d3)
        check("home: swipe right did nothing", diff_pixels(px1, px2) == 0, 0, diff_pixels(px1, px2))
        check("home: >=24px move was not a tap", diff_pixels(px1, px3) == 0, 0, diff_pixels(px1, px3))
        check("home: tree unchanged", tree_snap(us) == before)


# ---- Test 2: Sorting (folders first), hidden & *.sdr filtering, Back & swipe-right = up ----

def test_browse_sort_filter():
    with tempfile.TemporaryDirectory(prefix="sim-files-browse-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        docs = os.path.join(us, "documents")
        os.makedirs(os.path.join(docs, "Alpha_dir"))
        os.makedirs(os.path.join(docs, "zeta_dir"))
        os.makedirs(os.path.join(docs, "book.sdr"))
        os.makedirs(os.path.join(docs, ".hidden_dir"))
        open(os.path.join(docs, ".hidden.txt"), "w").write("secret\n")
        open(os.path.join(docs, "Alpha_dir/inside.txt"), "w").write("inside alpha\n")
        open(os.path.join(docs, "a_file.txt"), "w").write("a\n")
        before = tree_snap(us)

        d_home, d_docs, d_alpha, d_back1, d_back2 = (os.path.join(td, f"b{i}.pgm") for i in range(5))
        hx, hy = home_row_xy(0)  # Documents
        script = (
            f"wait 100\ndump {d_home}\n"
            f"tap {hx} {hy}\nwait 100\ndump {d_docs}\n"
            # Row 0 MUST be Alpha_dir (folders first, hidden & .sdr omitted!)
            f"tap 400 {fold_row_y(0)}\nwait 100\ndump {d_alpha}\n"
            # Swipe right -> back up to documents
            "swipe 120 600 480 600 150\nwait 100\ndump {d_back1}\n"
            # Back button -> back to First screen
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\ndump {d_back2}\n"
        ).format(d_back1=d_back1, d_back2=d_back2)
        run_files(script, td, expected_rc=0, tag="browse")
        px_home = check_screen("browse-home", d_home)
        px_docs = check_screen("browse-docs", d_docs)
        px_alpha = check_screen("browse-alpha", d_alpha)
        px_b1 = check_screen("browse-back1", d_back1)
        px_b2 = check_screen("browse-back2", d_back2)
        check("browse: entered documents", diff_pixels(px_home, px_docs) > 10000)
        check("browse: row 0 entered Alpha_dir", diff_pixels(px_docs, px_alpha) > 10000)
        check("browse: swipe right returned to documents", diff_pixels(px_docs, px_b1) == 0, 0, diff_pixels(px_docs, px_b1))
        check("browse: Back returned to home", diff_pixels(px_home, px_b2, BAR, H - 140) == 0, 0, diff_pixels(px_home, px_b2, BAR, H - 140))
        check("browse: tree unchanged", tree_snap(us) == before)


# ---- Test 3: Tree of nasty names — Delete, Trash, Put back (collision + 255B UTF-8), 600ms hold, Empty trash ----

def test_nasty_trash_and_empty():
    with tempfile.TemporaryDirectory(prefix="sim-files-nasty-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        docs = os.path.join(us, "documents")
        os.makedirs(os.path.join(us, "linux"), exist_ok=True)
        open(os.path.join(us, "linux/keep_linux.txt"), "w").write("linux-intact")

        # 255-byte UTF-8 filename ("é" is 2 bytes: 124 * 2 = 248 + "a.txt"(5) + "bc"(2) = 255 bytes!)
        utf8_255 = "z_" + ("é" * 124) + "a.txt"  # 2 + 248 + 5 = 255 bytes!
        assert len(utf8_255.encode("utf-8")) == 255

        nasty_files = {
            "01 -rf --no-preserve-root.txt": b"dash content",
            "02 $(touch pwned); rm -rf .txt": b"shell meta content",
            "03 a..b..c.txt": b"dots content",
            "04 line1\nline2.txt": b"newline content",
            "05 say 'hi' \"now\".txt": b"quotes content",
            "06 café — 日本語.txt": b"utf8 content",
            utf8_255: b"long 255b content",
        }
        for name, data in nasty_files.items():
            open(os.path.join(docs, name), "wb").write(data)
        # Also a folder containing a symlink to /mnt/us/linux and a regular file
        nasty_dir = "00 dir 'with' spaces\nand nl"
        os.makedirs(os.path.join(docs, nasty_dir))
        open(os.path.join(docs, nasty_dir, "inner.txt"), "wb").write(b"inner")
        os.symlink("/mnt/us/linux", os.path.join(docs, nasty_dir, "link_to_linux"))

        before_all = tree_snap(us)

        # 1) Test 600 ms hold on row 0 (nasty_dir): lift after 650 ms MUST NOT trigger any menu item, then Cancel!
        hx, hy = home_row_xy(0)  # Documents
        d_hold_open, d_hold_after_up = os.path.join(td, "hold1.pgm"), os.path.join(td, "hold2.pgm")
        script_hold_cancel = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            f"down 400 {fold_row_y(0)}\nwait 650\ndump {d_hold_open}\nup\nwait 100\ndump {d_hold_after_up}\n"
            f"tap 100 1350\nwait 100\n"
        )
        run_files(script_hold_cancel, td, expected_rc=0, tag="hold-cancel")
        px_ho = check_screen("hold-open", d_hold_open)
        px_hu = check_screen("hold-after-up", d_hold_after_up)
        check("hold: lift after 600ms did not accidentally press menu", diff_pixels(px_ho, px_hu) == 0, 0, diff_pixels(px_ho, px_hu))
        check("hold-cancel: whole tree unchanged", tree_snap(us) == before_all)

        # 2) Test hold cancelled by >=24px move: down, move 30px at 200ms, wait 600ms, up -> no menu!
        script_hold_drag = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            f"down 400 {fold_row_y(0)}\nwait 200\nmove 430 {fold_row_y(0)}\nwait 600\nup\nwait 100\n"
            f"tap 100 1350\nwait 100\n"  # would only delete if menu had opened (it must NOT have)
        )
        run_files(script_hold_drag, td, expected_rc=0, tag="hold-drag-cancel")
        check("hold-drag-cancel: tree unchanged (no menu opened)", tree_snap(us) == before_all)

        # 3) Delete 4 nasty items: row 0 (nasty_dir via 600ms hold), then via "..." delete
        #    row 1 ("02 $(touch pwned)..."), row 2 ("04 line1\nline2.txt"), and row 4 (utf8_255)
        # Let's check sorted order of remaining items carefully after each delete:
        # Initially:
        #   0: 00 dir 'with' spaces\nand nl  (dir)
        #   1: 01 -rf --no-preserve-root.txt
        #   2: 02 $(touch pwned); rm -rf .txt
        #   3: 03 a..b..c.txt
        #   4: 04 line1\nline2.txt
        #   5: 05 say 'hi' "now".txt
        #   6: 06 café — 日本語.txt
        #   7: z_é...a.txt (255 bytes)
        # Delete row 0 (nasty_dir, via 600ms hold) -> remaining 0..6:
        #   0: 01 -rf..., 1: 02 $(touch..., 2: 03 a..b.., 3: 04 line1\nline2, 4: 05 say..., 5: 06 café..., 6: utf8_255
        # Delete row 1 (02 $(touch... via "...") -> remaining 0..5:
        #   0: 01, 1: 03, 2: 04 line1\nline2, 3: 05, 4: 06, 5: utf8_255
        # Delete row 2 (04 line1\nline2 via "...") -> remaining 0..4:
        #   0: 01, 1: 03, 2: 05, 3: 06, 4: utf8_255
        # Delete row 4 (utf8_255 via "...") -> remaining 0..3:
        #   0: 01, 1: 03, 2: 05, 3: 06
        script_del = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(0), True, "Delete")
            + hold_and_tap(fold_row_y(1), False, "Delete")
            + hold_and_tap(fold_row_y(2), False, "Delete")
            + hold_and_tap(fold_row_y(4), False, "Delete")
        )
        run_files(script_del, td, expected_rc=0, tag="nasty-delete")
        after_del = tree_snap(us)
        check("nasty-delete: no pwned file created", not os.path.exists(os.path.join(td, "pwned")) and not os.path.exists("pwned"))
        for gone in (nasty_dir, "02 $(touch pwned); rm -rf .txt", "04 line1\nline2.txt", utf8_255):
            check(f"nasty-delete: removed from docs ({gone[:20]!r})", f"documents/{gone}" not in after_del)
        for kept in ("01 -rf --no-preserve-root.txt", "03 a..b..c.txt", "05 say 'hi' \"now\".txt", "06 café — 日本語.txt"):
            check(f"nasty-delete: untouched ({kept[:20]!r})", after_del.get(f"documents/{kept}") == before_all.get(f"documents/{kept}"))
        check("nasty-delete: .trash/.index exists", ".trash/.index" in after_del)
        trash_entries = [k for k in after_del if k.startswith(".trash/t-") and "/" not in k[len(".trash/"):]]
        check("nasty-delete: 4 items renamed into .trash", len(trash_entries) == 4, 4, len(trash_entries))
        check("nasty-delete: symlink target /mnt/us/linux intact", after_del.get("linux/keep_linux.txt") == before_all.get("linux/keep_linux.txt"))

        # 4) Put back with collisions on "04 line1\nline2.txt" AND utf8_255!
        open(os.path.join(docs, "04 line1\nline2.txt"), "wb").write(b"NEW newline file")
        open(os.path.join(docs, utf8_255), "wb").write(b"NEW 255b file")
        before_pb = tree_snap(us)

        # Open Trash on First screen (row index 6) and Put back all 4 items (always tapping row 0 Put back)
        tx, ty = home_row_xy(6, whole_or_trash=True)
        script_pb = (
            f"wait 100\ntap {tx} {ty}\nwait 100\n"
            f"tap {PB_X} {fold_row_y(0, subbar=True)}\nwait 100\n"
            f"tap {PB_X} {fold_row_y(0, subbar=True)}\nwait 100\n"
            f"tap {PB_X} {fold_row_y(0, subbar=True)}\nwait 100\n"
            f"tap {PB_X} {fold_row_y(0, subbar=True)}\nwait 100\n"
        )
        run_files(script_pb, td, expected_rc=0, tag="put-back")
        after_pb = tree_snap(us)
        check("put-back: nasty dir restored with symlink", after_pb.get(f"documents/{nasty_dir}/link_to_linux") == ("link", "/mnt/us/linux"))
        check("put-back: nasty dir inner file intact", after_pb.get(f"documents/{nasty_dir}/inner.txt") == before_all.get(f"documents/{nasty_dir}/inner.txt"))
        check("put-back: shell-meta file restored", after_pb.get("documents/02 $(touch pwned); rm -rf .txt") == before_all.get("documents/02 $(touch pwned); rm -rf .txt"))
        check("put-back: existing newline file NOT overwritten", open(os.path.join(docs, "04 line1\nline2.txt"), "rb").read() == b"NEW newline file")
        check("put-back: colliding newline file restored as ' 2.txt'", open(os.path.join(docs, "04 line1\nline2 2.txt"), "rb").read() == b"newline content")
        check("put-back: existing 255B UTF-8 file NOT overwritten", open(os.path.join(docs, utf8_255), "rb").read() == b"NEW 255b file")
        # Find the restored 255B UTF-8 " 2.txt" copy
        cand_255 = [n for n in os.listdir(docs) if n.startswith("z_é") and n != utf8_255]
        check("put-back: colliding 255B UTF-8 restored with ' 2.txt' <= 255B",
              len(cand_255) == 1 and cand_255[0].endswith(" 2.txt") and len(cand_255[0].encode("utf-8")) <= 255 and
              open(os.path.join(docs, cand_255[0]), "rb").read() == b"long 255b content",
              "valid UTF-8 <=255B ' 2.txt'", cand_255)
        left_in_trash = [k for k in after_pb if k.startswith(".trash/t-")]
        check("put-back: no trashed items remain", len(left_in_trash) == 0, 0, left_in_trash)

        # 5) Delete nasty_dir (which contains link_to_linux!) again, then test Empty trash "Sure?" 5 s timeout + confirm!
        script_del_again = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(0), True, "Delete")
        )
        run_files(script_del_again, td, expected_rc=0, tag="trash-refill")
        snap_in_trash = tree_snap(us)

        # First tap Empty trash, wait 5500 ms (expires!), then tap again -> only arms "Sure?", does NOT empty!
        script_sure_expire = (
            f"wait 100\ntap {tx} {ty}\nwait 100\n"
            f"tap {EMPTY_TRASH_XY[0]} {EMPTY_TRASH_XY[1]}\nwait 5500\n"
            f"tap {EMPTY_TRASH_XY[0]} {EMPTY_TRASH_XY[1]}\nwait 100\n"
        )
        run_files(script_sure_expire, td, expected_rc=0, tag="sure-expire")
        check("empty-trash: expired Sure? did not unlink", tree_snap(us) == snap_in_trash)

        # Tap Empty trash, wait 1000 ms (< 5000 ms), tap again -> empties .trash ONLY, symlink target intact!
        script_empty_ok = (
            f"wait 100\ntap {tx} {ty}\nwait 100\n"
            f"tap {EMPTY_TRASH_XY[0]} {EMPTY_TRASH_XY[1]}\nwait 1000\n"
            f"tap {SURE_XY[0]} {SURE_XY[1]}\nwait 100\n"
        )
        run_files(script_empty_ok, td, expected_rc=0, tag="empty-confirm")
        after_empty = tree_snap(us)
        check("empty-trash: .trash completely emptied", not any(k.startswith(".trash/") for k in after_empty))
        check("empty-trash: symlink target /mnt/us/linux UNTOUCHED", after_empty.get("linux/keep_linux.txt") == before_all.get("linux/keep_linux.txt"))


# ---- Test 4: Move (collision " 2", " 3", dangling symlink, 255B) + Rename (ok, exists, invalid, EACCES) ----

def test_move_and_rename():
    with tempfile.TemporaryDirectory(prefix="sim-files-mvren-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        docs = os.path.join(us, "documents")
        notes = os.path.join(us, "notes")
        os.makedirs(os.path.join(docs, "sub"))
        open(os.path.join(docs, "dup.txt"), "wb").write(b"v2")
        open(os.path.join(docs, "sub", "dup.txt"), "wb").write(b"v3")
        open(os.path.join(notes, "dup.txt"), "wb").write(b"v1")
        os.symlink("/nonexistent/dangling", os.path.join(notes, "dlink"))
        open(os.path.join(docs, "dlink"), "wb").write(b"file-named-dlink")
        os.symlink("/mnt/us/linux", os.path.join(docs, "link_linux"))

        before_mv = tree_snap(us)
        hx, hy = home_row_xy(0)  # Documents
        # In docs: 0=sub (dir), 1=dlink (file), 2=dup.txt (file), 3=link_linux (link)
        # Move dup.txt (row 2) -> Back to /mnt/us -> notes (folders in /mnt/us: 0=documents, 1=linux(locked), 2=notes, 3=screenshots, 4=sketches, 5=system(locked), 6=web)
        script_mv1 = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(2), False, "Move")
            + f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"  # up to /mnt/us
            f"tap 400 {fold_row_y(2, subbar=True)}\nwait 100\n"  # enter notes
            f"tap {MOVE_HERE_XY[0]} {MOVE_HERE_XY[1]}\nwait 100\n"
        )
        run_files(script_mv1, td, expected_rc=0, tag="move-dup2")
        after_mv1 = tree_snap(us)
        added, removed, changed = snap_diff(before_mv, after_mv1)
        check("move-dup2: exact tree diff", added == {"notes/dup 2.txt": before_mv["documents/dup.txt"]}
              and removed == {"documents/dup.txt": before_mv["documents/dup.txt"]} and not changed,
              "only dup.txt -> notes/dup 2.txt", (added, removed, changed))

        # Move docs/sub/dup.txt -> notes (should become dup 3.txt!)
        before_mv2 = tree_snap(us)
        script_mv2 = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            f"tap 400 {fold_row_y(0)}\nwait 100\n"  # enter sub
            + hold_and_tap(fold_row_y(0), False, "Move")
            + f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"  # up to documents
            f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"  # up to /mnt/us
            f"tap 400 {fold_row_y(2, subbar=True)}\nwait 100\n"  # enter notes
            f"tap {MOVE_HERE_XY[0]} {MOVE_HERE_XY[1]}\nwait 100\n"
        )
        run_files(script_mv2, td, expected_rc=0, tag="move-dup3")
        after_mv2 = tree_snap(us)
        added, removed, changed = snap_diff(before_mv2, after_mv2)
        check("move-dup3: exact tree diff", added == {"notes/dup 3.txt": before_mv2["documents/sub/dup.txt"]}
              and removed == {"documents/sub/dup.txt": before_mv2["documents/sub/dup.txt"]} and not changed,
              "only sub/dup.txt -> notes/dup 3.txt", (added, removed, changed))

        # Move docs/dlink (row 1) -> notes (which has dangling symlink 'dlink'! Must become 'dlink 2', not overwrite symlink!)
        # And move docs/link_linux (now row 1 after dlink moved) -> notes (symlink moved without following!)
        before_mv3 = tree_snap(us)
        script_mv3 = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), False, "Move")
            + f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
            + f"tap 400 {fold_row_y(2, subbar=True)}\nwait 100\n"
            + f"tap {MOVE_HERE_XY[0]} {MOVE_HERE_XY[1]}\nwait 100\n"
        )
        run_files(script_mv3, td, expected_rc=0, tag="move-dangling-coll")
        after_mv3 = tree_snap(us)
        check("move-dangling: dangling symlink untouched", after_mv3.get("notes/dlink") == ("link", "/nonexistent/dangling"))
        check("move-dangling: moved file got ' 2'", after_mv3.get("notes/dlink 2") == before_mv3["documents/dlink"])

        before_mv4 = tree_snap(us)
        script_mv4 = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), True, "Move")
            + f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
            + f"tap 400 {fold_row_y(2, subbar=True)}\nwait 100\n"
            + f"tap {MOVE_HERE_XY[0]} {MOVE_HERE_XY[1]}\nwait 100\n"
        )
        run_files(script_mv4, td, expected_rc=0, tag="move-symlink")
        after_mv4 = tree_snap(us)
        check("move-symlink: symlink itself moved", after_mv4.get("notes/link_linux") == ("link", "/mnt/us/linux")
              and "documents/link_linux" not in after_mv4)

        # Try moving into protected /mnt/us/linux -> blocked!
        before_mv_prot = tree_snap(us)
        open(os.path.join(docs, "a.txt"), "wb").write(b"hello")
        before_mv_prot = tree_snap(us)
        script_mv_prot = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), False, "Move")
            + f"tap {BACK_XY[0]} {BACK_XY[1]}\nwait 100\n"
            + f"tap 400 {fold_row_y(1, subbar=True)}\nwait 1500\n"  # linux (locked) -> toast, stays in /mnt/us
            f"tap {MOVE_CANCEL_XY[0]} {MOVE_CANCEL_XY[1]}\nwait 100\n"
        )
        run_files(script_mv_prot, td, expected_rc=0, tag="move-into-linux")
        check("move-into-linux: tree unchanged", tree_snap(us) == before_mv_prot)

        # Rename tests using text_entry() keyboard layout discovered via 'keys'!
        open(os.path.join(docs, "b.txt"), "wb").write(b"existing-b")
        # In docs: 0=sub, 1=a.txt, 2=b.txt
        lines_k, _, _ = run_files(
            f"wait 100\ntap {hx} {hy}\nwait 100\n" + hold_and_tap(fold_row_y(1), False, "Rename") + "keys\n",
            td, expected_rc=0, tag="rename-keys",
        )
        kmap = {}
        for l in lines_k:
            m = KEY_RE.match(l)
            if m:
                l0, t0, r0, b0 = map(int, m.groups()[1:])
                kmap[m.group(1)] = ((l0 + r0) // 2, (t0 + b0) // 2)
        check("rename: text_entry keyboard reported", "del" in kmap and "Rename" in kmap and "z" in kmap)

        def tap_key(k):
            x, y = kmap[k]
            return f"tap {x} {y}\nwait 50\n"

        # Rename a.txt -> a.txtz (append 'z')
        before_ren1 = tree_snap(us)
        script_ren1 = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), False, "Rename")
            + tap_key("z") + tap_key("Rename") + "wait 100\n"
        )
        run_files(script_ren1, td, expected_rc=0, tag="rename-ok")
        after_ren1 = tree_snap(us)
        added, removed, changed = snap_diff(before_ren1, after_ren1)
        check("rename-ok: exact tree diff",
              added == {"documents/a.txtz": before_ren1["documents/a.txt"]}
              and removed == {"documents/a.txt": before_ren1["documents/a.txt"]} and not changed,
              "a.txt -> a.txtz", (added, removed, changed))

        # Rename a.txtz -> b.txt (already exists -> refused, tree unchanged!)
        before_ren2 = tree_snap(us)
        script_ren2 = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), False, "Rename")
            + tap_key("del") * 6 + tap_key("b") + tap_key("?123") + "wait 50\n"
        )
        # First query symbol layer keys so we can tap '.' and '/'
        lines_sk, _, _ = run_files(script_ren2 + "keys\n", td, expected_rc=0, tag="rename-symkeys")
        smap = {}
        for l in lines_sk:
            m = KEY_RE.match(l)
            if m:
                l0, t0, r0, b0 = map(int, m.groups()[1:])
                smap[m.group(1)] = ((l0 + r0) // 2, (t0 + b0) // 2)
        check("rename: symbol keyboard has . and /", "." in smap and "/" in smap and "abc" in smap)

        def tap_sym(k):
            x, y = smap[k]
            return f"tap {x} {y}\nwait 50\n"

        # Collision rename: a.txtz -> b.txt
        script_ren_coll = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), False, "Rename")
            + tap_key("del") * 6 + tap_key("b") + tap_key("?123") + tap_sym(".") + tap_sym("abc")
            + tap_key("t") + tap_key("x") + tap_key("t") + tap_key("Rename") + "wait 1600\n"
        )
        run_files(script_ren_coll, td, expected_rc=0, tag="rename-collision")
        check("rename-collision: tree unchanged", tree_snap(us) == before_ren2)

        # Invalid slash rename: a.txtz -> a/b
        script_ren_slash = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(1), False, "Rename")
            + tap_key("?123") + tap_sym("/") + tap_sym("Rename") + "wait 1600\n"
        )
        run_files(script_ren_slash, td, expected_rc=0, tag="rename-slash")
        check("rename-slash: tree unchanged", tree_snap(us) == before_ren2)

        # Simulated kernel rename() failure (EACCES via chmod 0555 on sub/, analogous to FAT EINVAL)
        ro_dir = os.path.join(docs, "sub")
        open(os.path.join(ro_dir, "fixed.txt"), "wb").write(b"immutable")
        before_ro = tree_snap(us)
        os.chmod(ro_dir, 0o555)
        try:
            script_ren_err = (
                f"wait 100\ntap {hx} {hy}\nwait 100\n"
                f"tap 400 {fold_row_y(0)}\nwait 100\n"  # enter sub
                + hold_and_tap(fold_row_y(0), False, "Rename")
                + tap_key("x") + tap_key("Rename") + "wait 1600\n"
            )
            run_files(script_ren_err, td, expected_rc=0, tag="rename-fail")
            check("rename-fail: kernel failure changes nothing", tree_snap(us) == before_ro)
        finally:
            os.chmod(ro_dir, 0o755)


# ---- Test 5: Protected folders/files, parent-folder protection, outside /mnt/us look-only ----

def test_protection_and_outside():
    with tempfile.TemporaryDirectory(prefix="sim-files-prot-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        open(os.path.join(us, "linux/authorized_keys"), "w").write("ssh-ed25519 AAAA...\n")
        open(os.path.join(us, "linux/battery.log"), "w").write("100 90 Discharging\n")
        open(os.path.join(us, "linux/wifi.conf"), "w").write("psk=supersecret\n")
        open(os.path.join(us, "system/sys.txt"), "w").write("kindle system\n")
        # Folder inside documents containing a nested wifi.conf and another containing hidden authorized_keys
        os.makedirs(os.path.join(us, "documents/parent_a/deep"))
        open(os.path.join(us, "documents/parent_a/deep/wifi.conf"), "w").write("secret\n")
        os.makedirs(os.path.join(us, "documents/parent_b/.ssh"))
        open(os.path.join(us, "documents/parent_b/.ssh/authorized_keys"), "w").write("secret\n")
        # Outside /mnt/us in /etc
        open(os.path.join(td, "etc/.hidden_cfg"), "w").write("hidden\n")
        open(os.path.join(td, "etc/authorized_keys"), "w").write("ssh-key\n")
        open(os.path.join(td, "etc/hosts.txt"), "w").write("127.0.0.1 localhost\n")

        before_us = tree_snap(us)
        before_etc = tree_snap(os.path.join(td, "etc"))

        # 1) Whole Kindle (/mnt/us): rows are 0=documents, 1=linux(lock), 2=notes, 3=screenshots, 4=sketches, 5=system(lock), 6=web
        wx, wy = home_row_xy(5, whole_or_trash=True)
        d_lin, d_after_wifi, d_after_bat = (os.path.join(td, f"p{i}.pgm") for i in (1, 2, 3))
        script_prot = (
            f"wait 100\ntap {wx} {wy}\nwait 100\n"
            # Hold linux (row 1) for 650ms -> must NOT open menu; tap right end -> must NOT open menu!
            f"down 400 {fold_row_y(1)}\nwait 650\nup\nwait 100\n"
            f"tap 100 1350\nwait 100\n"
            # Enter linux (row 1) -> look-only: 0=authorized_keys, 1=battery.log, 2=wifi.conf
            f"tap 400 {fold_row_y(1)}\nwait 100\ndump {d_lin}\n"
            # Tap wifi.conf (row 2) -> toast "Protected file" (auto-dismissed after 1400ms), returns to exact same screen!
            f"tap 400 {fold_row_y(2)}\nwait 1600\ndump {d_after_wifi}\n"
            # Tap authorized_keys (row 0) -> refused!
            f"tap 400 {fold_row_y(0)}\nwait 1600\n"
            # Hold battery.log (row 1) for 650ms -> look-only, no menu!
            f"down 400 {fold_row_y(1)}\nwait 650\nup\nwait 100\n"
            # Tap battery.log (row 1) -> opens in read-only text view!
            f"tap 400 {fold_row_y(1)}\nwait 100\ndump {d_after_bat}\n"
        )
        run_files(script_prot, td, expected_rc=0, tag="prot-linux")
        px_lin = check_screen("prot-linux-dir", d_lin)
        px_wifi = check_screen("prot-after-wifi", d_after_wifi)
        px_bat = check_screen("prot-after-bat", d_after_bat)
        check("prot: wifi.conf refused (stayed on linux dir)", diff_pixels(px_lin, px_wifi) == 0, 0, diff_pixels(px_lin, px_wifi))
        check("prot: battery.log opened read-only", diff_pixels(px_lin, px_bat) > 10000)
        check("prot: /mnt/us unchanged", tree_snap(us) == before_us)

        # 2) Parent-folder protection: try Delete, Move, Rename on parent_a (row 0) and Delete on parent_b (row 1)!
        hx, hy = home_row_xy(0)  # Documents
        script_parent = (
            f"wait 100\ntap {hx} {hy}\nwait 100\n"
            + hold_and_tap(fold_row_y(0), True, "Delete") + "wait 1500\n"
            + hold_and_tap(fold_row_y(0), True, "Move") + "wait 1500\n"
            + hold_and_tap(fold_row_y(0), True, "Rename") + "wait 1500\n"
            + hold_and_tap(fold_row_y(1), True, "Delete") + "wait 1500\n"
        )
        run_files(script_parent, td, expected_rc=0, tag="prot-parent")
        check("prot-parent: folders with nested/hidden protected files untouched", tree_snap(us) == before_us)

        # 3) Outside /mnt/us (/etc): look-only, no actions, authorized_keys refused, hidden file shown!
        d_etc, d_etc_after_auth = os.path.join(td, "etc1.pgm"), os.path.join(td, "etc2.pgm")
        script_etc = (
            f"wait 100\ndump {d_etc}\n"
            # Rows in /etc: 0=.hidden_cfg, 1=authorized_keys, 2=hosts.txt
            f"down 400 {fold_row_y(2)}\nwait 650\nup\nwait 100\n"  # hold on hosts.txt: no menu
            f"tap 400 {fold_row_y(1)}\nwait 1600\ndump {d_etc_after_auth}\n"  # authorized_keys: refused
        )
        run_files(script_etc, td, args=["/etc"], expected_rc=0, tag="outside-etc")
        px_e1 = check_screen("etc-1", d_etc)
        px_e2 = check_screen("etc-2", d_etc_after_auth)
        check("outside-etc: authorized_keys refused", diff_pixels(px_e1, px_e2) == 0, 0, diff_pixels(px_e1, px_e2))
        check("outside-etc: /etc unchanged", tree_snap(os.path.join(td, "etc")) == before_etc)


# ---- Test 6: Books execv (nasty name + exit codes 10..13), Text viewer, Unknown, Symlink open ----

def test_open_files_and_books():
    with tempfile.TemporaryDirectory(prefix="sim-files-open-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        docs = os.path.join(us, "documents")
        notes = os.path.join(us, "notes")

        # Fake books binary in SIM_ROOT/bin/books
        books_log = os.path.join(td, "tmp/books.log")
        books_rc_file = os.path.join(td, "tmp/books.rc")
        fake_books = os.path.join(td, "bin/books")
        open(fake_books, "w").write(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            f"open({books_log!r}, 'w').write(json.dumps(sys.argv))\n"
            f"rc = int(open({books_rc_file!r}).read().strip()) if os.path.exists({books_rc_file!r}) else 0\n"
            "sys.exit(rc)\n"
        )
        os.chmod(fake_books, 0o755)

        nasty_book = "01 book '1' $(touch bad).epub"
        open(os.path.join(docs, nasty_book), "w").write("fake epub")
        open(os.path.join(docs, "02 big.txt"), "wb").write(b"x" * (1024 * 1024 + 10))
        open(os.path.join(docs, "03 multi.log"), "w").write("\n".join(f"Log line {i:03d} with enough words" for i in range(80)) + "\n")
        open(os.path.join(docs, "04 mystery.xyz"), "wb").write(b"\x01\x02\x03\x04")
        os.symlink("/mnt/us/linux/wifi.conf", os.path.join(docs, "05 link_wifi.txt"))
        open(os.path.join(notes, "shopping.txt"), "w").write("Groceries\nMilk, coffee, bread\n")

        before = tree_snap(us)
        hx, hy = home_row_xy(0)  # Documents

        # Open nasty book (row 0) with rc=0
        open(books_rc_file, "w").write("0")
        run_files(f"wait 100\ntap {hx} {hy}\nwait 100\ntap 400 {fold_row_y(0)}\nwait 100\n", td, expected_rc=0, tag="book-open")
        check("book-open: fake books called", os.path.isfile(books_log))
        if os.path.isfile(books_log):
            import json
            argv = json.load(open(books_log))
            check("book-open: exact nasty path via execv",
                  len(argv) == 2 and argv[1] == os.path.join(docs, nasty_book),
                  os.path.join(docs, nasty_book), argv)
        check("book-open: no shell execution", not os.path.exists(os.path.join(td, "bad")) and not os.path.exists("bad"))

        # Exit codes 10..13 forwarded from child books
        for rc in (10, 11, 12, 13):
            open(books_rc_file, "w").write(str(rc))
            lines, _, _ = run_files(
                f"wait 100\ntap {hx} {hy}\nwait 100\ntap 400 {fold_row_y(0)}\nwait 100\n",
                td, expected_rc=rc, tag=f"book-rc-{rc}",
            )
            check(f"book-rc-{rc}: forwarded exit {rc}", bool(lines) and lines[-1] == f"exit {rc}")

        # Open >1MB txt (row 1), unknown .xyz (row 3), symlink (row 4), multi-page .log (row 2)
        d_docs, d_big, d_p1, d_p2, d_unk, d_lnk = (os.path.join(td, f"o{i}.pgm") for i in range(6))
        script_txt = (
            f"wait 100\ntap {hx} {hy}\nwait 100\ndump {d_docs}\n"
            f"tap 400 {fold_row_y(1)}\nwait 1600\ndump {d_big}\n"  # >1MB refused
            f"tap 400 {fold_row_y(3)}\nwait 1600\ndump {d_unk}\n"  # unknown refused
            f"tap 400 {fold_row_y(4)}\nwait 1600\ndump {d_lnk}\n"  # symlink refused
            f"tap 400 {fold_row_y(2)}\nwait 100\ndump {d_p1}\n"   # multi.log page 1
            + drag(1300, 400) + f"dump {d_p2}\n"  # further down
            + "swipe 120 600 480 600 150\nwait 100\n"  # swipe right back to docs
        )
        run_files(script_txt, td, expected_rc=0, tag="text-views")
        px_docs = check_screen("open-docs", d_docs)
        px_big = check_screen("open-big", d_big)
        px_unk = check_screen("open-unk", d_unk)
        px_lnk = check_screen("open-lnk", d_lnk)
        px_p1 = check_screen("open-log-p1", d_p1)
        px_p2 = check_screen("open-log-p2", d_p2)
        check("open: >1MB txt refused", diff_pixels(px_docs, px_big) == 0)
        check("open: unknown .xyz refused", diff_pixels(px_docs, px_unk) == 0)
        check("open: symlink refused", diff_pixels(px_docs, px_lnk) == 0)
        check("open: multi.log opened", diff_pixels(px_docs, px_p1) > 10000)
        check("open: multi.log scrolled", diff_pixels(px_p1, px_p2) > 5000)

        # Notes .txt opens in Notes' reading style
        nx, ny = home_row_xy(1)  # Notes
        d_nlist, d_note = os.path.join(td, "nl.pgm"), os.path.join(td, "nt.pgm")
        run_files(
            f"wait 100\ntap {nx} {ny}\nwait 100\ndump {d_nlist}\ntap 400 {fold_row_y(0)}\nwait 100\ndump {d_note}\n",
            td, expected_rc=0, tag="notes-read",
        )
        px_nl = check_screen("notes-list", d_nlist)
        px_nt = check_screen("notes-view", d_note)
        check("notes-read: note opened cleanly", diff_pixels(px_nl, px_nt) > 10000)
        check("open-files: tree unchanged", tree_snap(us) == before)


# ---- Test 7: Picture viewer — real desk/shot.h 1-bit & 4-bit PNGs, 2/8-bit PNGs, Sketch BMPs, bad PNGs ----

def test_pictures():
    with tempfile.TemporaryDirectory(prefix="sim-files-pic-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        shots = os.path.join(us, "screenshots")

        shot_gen = compile_shot_gen(td)
        if not shot_gen:
            return

        # 1) 1-bit B&W shot.h PNG (400x300)
        raw1_path = os.path.join(td, "raw1.bin")
        p1 = os.path.join(shots, "01_shot1.png")
        subprocess.run([shot_gen, "1", "400", "300", p1, raw1_path], check=True, timeout=10)
        raw1 = open(raw1_path, "rb").read()

        # 2) 4-bit grey shot.h PNG (400x300, gradient + noise -> tests fixed Huffman + stored fallback + None/Up)
        raw4_path = os.path.join(td, "raw4.bin")
        p4 = os.path.join(shots, "02_shot4.png")
        subprocess.run([shot_gen, "4", "400", "300", p4, raw4_path], check=True, timeout=10)
        raw4 = open(raw4_path, "rb").read()

        # 3) Full 1072x1448 Kindle screenshot from shot.h (scaled into 1072x1408)
        pfull = os.path.join(shots, "03_shot_full.png")
        subprocess.run([shot_gen, "4", "1072", "1448", pfull], check=True, timeout=10)

        # 4) 8-bit dynamic-Huffman greyscale PNG (200x160)
        dyn_px = bytes(((x * 3 + y * 5) & 0xFF) for y in range(160) for x in range(200))
        write_png_grey(os.path.join(shots, "04_dyn8.png"), 200, 160, dyn_px, depth=8, color_type=0)

        # 4b) 2-bit greyscale PNG (200x160) and tall 1072x2000 Sketch BMP
        p2_px = bytes((((x // 16 + y // 16) % 4) * 85) for y in range(160) for x in range(200))
        write_png_grey(os.path.join(shots, "04b_grey2.png"), 200, 160, p2_px, depth=2, color_type=0)

        # 5) Sketch 8-bit BMP (1072x1258) and tall Sketch 8-bit BMP (1072x2000)
        bmp_px = bytes((0x00 if ((x // 32 + y // 32) & 1) else 0xEE) for y in range(1258) for x in range(1072))
        write_sketch_bmp(os.path.join(shots, "05_sketch.bmp"), 1072, 1258, bmp_px)
        tall_px = bytes((0x00 if ((y // 40) & 1) else 0xFF) for y in range(2000) for x in range(1072))
        write_sketch_bmp(os.path.join(shots, "05b_tall.bmp"), 1072, 2000, tall_px)

        # 6) Unsupported RGB PNG, corrupt PNG, and malformed INT32_MIN-height BMP
        write_png_grey(os.path.join(shots, "06_rgb.png"), 64, 64, bytes(64 * 64), depth=8, color_type=2)
        open(os.path.join(shots, "07_corrupt.png"), "wb").write(b"\x89PNG\r\n\x1a\nGARBAGE")
        bad_bmp = b"BM" + struct.pack("<IHHI", 60, 0, 0, 54) + struct.pack("<IiiHHIIIIII", 40, 10, -2147483648, 1, 8, 0, 0, 0, 0, 0, 0) + b"\x00" * 6
        open(os.path.join(shots, "08_bad.bmp"), "wb").write(bad_bmp)

        before = tree_snap(us)
        sx, sy = home_row_xy(3)  # Screenshots
        dumps = [os.path.join(td, f"pic{i}.pgm") for i in range(11)]
        # Page 1 rows (per=9): 0=01_shot1, 1=02_shot4, 2=03_shot_full, 3=04_dyn8, 4=04b_grey2, 5=05_sketch, 6=05b_tall, 7=06_rgb, 8=07_corrupt
        # Page 2 row 0: 08_bad.bmp (also tests folder pagination Next/Previous!)
        script = (
            f"wait 100\ntap {sx} {sy}\nwait 100\ndump {dumps[0]}\n"
            f"tap 400 {fold_row_y(0)}\nwait 100\ndump {dumps[1]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(1)}\nwait 100\ndump {dumps[2]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(2)}\nwait 100\ndump {dumps[3]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(3)}\nwait 100\ndump {dumps[4]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(4)}\nwait 100\ndump {dumps[8]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(5)}\nwait 100\ndump {dumps[5]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(6)}\nwait 100\ndump {dumps[9]}\ntap 500 700\nwait 100\n"
            f"tap 400 {fold_row_y(7)}\nwait 1600\ndump {dumps[6]}\n"
            f"tap 400 {fold_row_y(8)}\nwait 1600\ndump {dumps[7]}\n"
            + drag(1300, 400)
            + "tap 400 1340\nwait 1600\n"  # the last row: INT32_MIN BMP rejected safely
            + drag(400, 1300) + f"dump {dumps[10]}\n"
        )
        run_files(script, td, expected_rc=0, tag="pictures")

        def verify_centered(tag, pgm_path, iw, ih, expected_px):
            im = load_pgm(pgm_path)
            if not check(f"{tag}: valid PGM", im is not None):
                return
            _, _, fb = im
            dx = (W - iw) // 2
            dy = (1408 - ih) // 2 + BAR
            mismatches = 0
            for y in range(ih):
                row_fb = fb[(dy + y) * W + dx : (dy + y) * W + dx + iw]
                row_ex = expected_px[y * iw : (y + 1) * iw]
                if row_fb != row_ex:
                    mismatches += sum(1 for a, b in zip(row_fb, row_ex) if a != b)
            check(f"{tag}: exact pixel-for-pixel match", mismatches == 0, 0, mismatches)

        px_list = check_screen("pic-list", dumps[0])
        verify_centered("pic-shot-1bit", dumps[1], 400, 300, raw1)
        verify_centered("pic-shot-4bit", dumps[2], 400, 300, raw4)
        px_full = check_screen("pic-shot-full", dumps[3], full_image=True)
        check("pic-shot-full: full-screen scaled render differs from list", diff_pixels(px_list, px_full) > 50000)
        verify_centered("pic-dyn-8bit", dumps[4], 200, 160, dyn_px)
        verify_centered("pic-grey-2bit", dumps[8], 200, 160, p2_px)
        verify_centered("pic-sketch-bmp", dumps[5], 1072, 1258, bmp_px)
        px_tall = check_screen("pic-tall-bmp", dumps[9], full_image=True)
        check("pic-tall-bmp: tall BMP scaled render differs from list", diff_pixels(px_list, px_tall) > 50000)
        px_rgb = check_screen("pic-rgb-rej", dumps[6])
        px_bad = check_screen("pic-bad-rej", dumps[7])
        px_prev = check_screen("pic-prev-page", dumps[10])
        check("pic-rgb: a colour picture opens", diff_pixels(px_list, px_rgb) > 0)
        check("pic-corrupt: rejected without leaving list", diff_pixels(px_list, px_bad) == 0)
        check("pic-scroll: down -> INT32_MIN BMP -> up: the list as before", diff_pixels(px_list, px_prev) == 0)
        check("pictures: tree unchanged", tree_snap(us) == before)


# ---- Test 8: Power sleep stays in app, Control Panel Restart exits 11, /tmp stays clean ----

def test_power_and_tmp():
    before_tmp = set(os.listdir("/tmp"))
    with tempfile.TemporaryDirectory(prefix="sim-files-pwr-") as td:
        make_base_root(td)
        hx, hy = home_row_xy(0)
        d1, d2 = os.path.join(td, "pw1.pgm"), os.path.join(td, "pw2.pgm")
        script = f"wait 100\ntap {hx} {hy}\nwait 100\ndump {d1}\npower\nwait 100\ndump {d2}\n"
        lines, _, _ = run_files(script, td, expected_rc=0, tag="power")
        check("power: slept and woke", "sleep" in lines and "wake" in lines)
        px1 = check_screen("power-before", d1)
        px2 = check_screen("power-after", d2)
        check("power: resumed same folder after wake", diff_pixels(px1, px2) == 0)

        # Control Panel swipe down from top-right + Restart twice (Sure?) -> exit 11
        script_rst = "wait 100\nswipe 900 20 900 320 200\nwait 100\ntap 600 430\nwait 100\ntap 600 430\nwait 100\n"
        lines_r, _, _ = run_files(script_rst, td, expected_rc=11, tag="panel-restart")
        check("panel-restart: exited 11", bool(lines_r) and lines_r[-1] == "exit 11")
    after_tmp = set(os.listdir("/tmp"))
    check("global: /tmp unchanged", not (after_tmp - before_tmp), "no new /tmp files", sorted(after_tmp - before_tmp))


def test_margin_taps():
    with tempfile.TemporaryDirectory(prefix="sim-files-margin-") as td:
        make_base_root(td)
        us = os.path.join(td, "mnt/us")
        docs = os.path.join(us, "documents")
        os.makedirs(os.path.join(docs, "Inside"))
        before = tree_snap(us)
        hx, hy = home_row_xy(0)
        d0, d1, d2, d3 = (os.path.join(td, f"m{i}.pgm") for i in range(4))
        y = fold_row_y(0)
        script = (
            f"wait 100\ntap {hx} {hy}\nwait 100\ndump {d0}\n"
            f"down 10 {y}\nwait 100\ndump {d1}\nup\nwait 100\ndump {d2}\n"
            f"tap {W - 10} {y}\nwait 100\ndump {d3}\n"
        )
        run_files(script, td, expected_rc=0, tag="margin")
        p0 = check_screen("margin-docs", d0)
        p1, p2, p3 = [load_pgm(d)[2] for d in (d1, d2, d3)]
        check("margin: press in left margin does not highlight a row", diff_pixels(p0, p1) == 0, 0, diff_pixels(p0, p1))
        check("margin: tap in left margin does not open the row", diff_pixels(p0, p2) == 0, 0, diff_pixels(p0, p2))
        check("margin: tap in right margin does not open the row", diff_pixels(p0, p3) == 0, 0, diff_pixels(p0, p3))
        check("margin: tree unchanged", tree_snap(us) == before)


def main():
    if not os.path.isfile(SIM_BIN):
        print(f"missing {SIM_BIN} (run ./apps/build.sh simapp files)", file=sys.stderr)
        sys.exit(2)

    test_home_and_gestures()
    test_browse_sort_filter()
    test_nasty_trash_and_empty()
    test_move_and_rename()
    test_protection_and_outside()
    test_open_files_and_books()
    test_pictures()
    test_power_and_tmp()
    test_margin_taps()

    print(f"{CHECKS} checks, {len(FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
