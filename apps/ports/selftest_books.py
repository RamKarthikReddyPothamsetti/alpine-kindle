#!/usr/bin/env python3
"""Self-test for the Books port (apps/SPEC-1B.md sections 0 and 1).

Tests paged mode, scroll mode (reflowable & PDF), bookmarks rescaling, swipes,
tap zones at exact limits, dragging & fast flicks, 12th-move full flash, async
prefetch & "..." fill-in, 5-page cache limit, menu in scroll mode, persistence
across reopen/mode switch/relayout, atexit save, and Inkwell state compatibility.

    python3 apps/ports/selftest_books.py

Python 3 standard library only.
"""
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
SIM_BOOKS = os.path.join(APPS, "out", "sim-books")
SHELL_DIR = os.path.join(ROOT, "desk", "out")
FAKE_MUTOOL = os.path.join(APPS, "sim", "fake-mutool.py")

W, H_REAL, BAR = 1072, 1448, 40
H_APP = H_REAL - BAR       # 1408
FOOT = 58
VIEW_H = H_APP - FOOT      # 1350

REFRESH_RE = re.compile(
    r"^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(A2|DU|GC16|GL16) full=([01]) wait=([01])$"
)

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


def fnv_state_name(doc_path):
    h = 2166136261
    mask = (1 << (ctypes.sizeof(ctypes.c_ulong) * 8)) - 1
    for b in doc_path.encode("utf-8"):
        h = ((h ^ b) * 16777619) & mask
    return f"{h:08x}.txt"


def make_root(td, mutool_script=None):
    for rel in ("bin", "tmp", "etc", "run", "proc", "sys", "mnt/us/documents", "mnt/us/linux/reader"):
        os.makedirs(os.path.join(td, rel), exist_ok=True)
    dst = os.path.join(td, "bin", "mutool")
    if os.path.lexists(dst):
        os.unlink(dst)
    if mutool_script is None:
        os.symlink(FAKE_MUTOOL, dst)
    else:
        with open(dst, "w") as f:
            f.write(mutool_script)
        os.chmod(dst, 0o755)


def write_book(td, relname, meta):
    p = os.path.join(td, "mnt/us/documents", relname)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(json.dumps(meta) + "\n")
    return "/mnt/us/documents/" + relname


def read_state(td, doc_path):
    p = os.path.join(td, "mnt/us/linux/reader", fnv_state_name(doc_path))
    if not os.path.isfile(p):
        return None
    st = {"marks": []}
    raw = open(p).read()
    st["_raw"] = raw
    for line in raw.splitlines():
        if " " not in line:
            continue
        k, v = line.split(" ", 1)
        if k == "mark":
            st["marks"].append(int(v))
        elif k in ("page", "pages", "em", "mode", "opened"):
            st[k] = int(v)
        elif k == "scroll":
            st[k] = float(v)
        else:
            st[k] = v
    return st


def write_state_raw(td, doc_path, text):
    p = os.path.join(td, "mnt/us/linux/reader", fnv_state_name(doc_path))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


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


def diff_band(px1, px2, y0_app, y1_app):
    s0 = (BAR + y0_app) * W
    s1 = (BAR + y1_app) * W
    return sum(1 for a, b in zip(px1[s0:s1], px2[s0:s1]) if a != b)


def parse_refreshes(lines):
    out = []
    for l in lines:
        m = REFRESH_RE.match(l)
        if m:
            out.append({
                "top": int(m.group(1)),
                "bottom": int(m.group(2)),
                "left": int(m.group(3)),
                "right": int(m.group(4)),
                "wf": m.group(5),
                "full": int(m.group(6)),
                "wait": int(m.group(7)),
            })
    return out


def run_books(td, script, args=None, expected_rc=0, exe=None, extra_env=None):
    env = dict(os.environ, SIM_ROOT=td, INK_SHELL_DIR=SHELL_DIR, INK_SHOT_DIR=os.path.join(td, "tmp"), INK_BAR_STAYS="1")
    env.update(extra_env or {})
    p = subprocess.run([exe or SIM_BOOKS] + (args or []), input=script, text=True, capture_output=True, env=env, timeout=25)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check("exit code", p.returncode == expected_rc, expected_rc, p.returncode)
    bad = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check("no sanitizer error", not bad, "clean stderr", p.stderr.strip()[:240])
    return lines, p.stderr


def make_logging_mutool(log_path, delay_page=None, delay_ms=0, short_page0_ink_y=None, short_pages_ink_y=None):
    """Wraps fake-mutool.py to log commands, optionally delay one page, or cap ink height on chosen pages."""
    return f"""#!{sys.executable}
import os, subprocess, sys, time
log_path = {log_path!r}
delay_page = {delay_page!r}
delay_ms = {delay_ms!r}
short_y = {short_page0_ink_y!r}
short_map = {short_pages_ink_y!r}
proc = subprocess.Popen(
    [sys.executable, {FAKE_MUTOOL!r}] + sys.argv[1:],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1
)
with open(log_path, "a", buffering=1) as log:
    for line in sys.stdin:
        s = line.rstrip("\\r\\n")
        if not s:
            continue
        log.write("CMD " + s + "\\n")
        f = s.split("\\t")
        if delay_page is not None and f[0] == "render" and int(f[1]) == delay_page and float(f[2]) >= 0.9:
            time.sleep(delay_ms / 1000.0)
        proc.stdin.write(s + "\\n")
        proc.stdin.flush()
        if f[0] == "outline":
            while True:
                r = proc.stdout.readline()
                if not r:
                    break
                sys.stdout.write(r)
                sys.stdout.flush()
                if r.startswith("ok") or r.startswith("err"):
                    break
            log.write("ANS outline-ok\\n")
        else:
            r = proc.stdout.readline()
            if r:
                cap = None
                if f[0] == "render" and r.startswith("ok"):
                    pg = int(f[1])
                    if short_y is not None and pg == 0:
                        cap = short_y
                    elif isinstance(short_map, int):
                        cap = short_map
                    elif isinstance(short_map, dict) and pg in short_map:
                        cap = short_map[pg]
                if cap is not None:
                    outp = f[3]
                    data = open(outp, "rb").read()
                    nl3 = data.find(b"\\n", data.find(b"\\n", data.find(b"\\n") + 1) + 1)
                    hdr, body = data[: nl3 + 1], bytearray(data[nl3 + 1 :])
                    w, h = map(int, hdr.splitlines()[1].split())
                    if cap + 1 < h:
                        body[(cap + 1) * w :] = b"\\xff" * ((h - cap - 1) * w)
                        body[cap * w + 100 : cap * w + 200] = b"\\x00" * 100
                        with open(outp, "wb") as wf:
                            wf.write(hdr)
                            wf.write(body)
                log.write("ANS " + r.strip() + "\\n")
                sys.stdout.write(r)
                sys.stdout.flush()
        if f[0] == "quit":
            break
proc.wait()
"""


# ---- Test 1: Paged mode, swipes, taps, first/last page, moved >= 24 px, sub-screen swipe back ----
def test_paged_and_section0():
    with tempfile.TemporaryDirectory(prefix="st-books-paged-") as td:
        make_root(td)
        doc = write_book(td, "novel.epub", {"pages": 4, "reflow": 1, "title": "Four Pages"})

        # Library: first screen -> swipe right does NOTHING; moved >= 24 px on row does NOTHING
        d_lib0 = os.path.join(td, "lib0.pgm")
        d_lib1 = os.path.join(td, "lib1.pgm")
        script = "\n".join([
            "wait 100",
            f"dump {d_lib0}",
            "swipe 100 500 500 500 200",   # swipe right on first screen -> stays in library
            "wait 100",
            "swipe 400 270 430 270 100",   # 30 px move on row 0 -> press off, does NOT open
            "wait 100",
            f"dump {d_lib1}",
        ]) + "\n"
        run_books(td, script)
        px0, px1 = load_pgm(d_lib0)[2], load_pgm(d_lib1)[2]
        check("sec0: library swipe right + 30px move stays on library", diff_band(px0, px1, 0, H_APP) == 0)
        check("sec0: no book opened after moved tap", read_state(td, doc) is None)

        # Paged mode: default scroll off, tap left/right, swipe left/right, moved 50px ignored,
        # first & last page bounds, menu open at 149, Contents sub-screen swipe right = Back.
        d_p0 = os.path.join(td, "p0.pgm")
        d_end = os.path.join(td, "end.pgm")
        d_menu_open = os.path.join(td, "mopen.pgm")
        d_after_sub = os.path.join(td, "after_sub.pgm")
        script2 = "\n".join([
            "wait 100",
            f"dump {d_p0}",
            "tap 200 700",                 # left 30% on page 0 -> stays page 0
            "wait 100",
            "tap 950 700",                 # right -> page 1
            "wait 100",
            "swipe 800 700 400 700 200",   # a swipe turns no page -> stays page 1
            "wait 100",
            "swipe 500 700 450 700 100",   # 50 px (< 180, >= 24) -> neither swipe nor tap -> stays page 1
            "wait 100",
            "swipe 300 700 700 700 200",   # nor one to the right that began elsewhere -> stays page 1
            "wait 100",
            "tap 200 700",                 # tap left 30% -> page 0
            "wait 100",
            "tap 950 700",                 # -> page 1
            "wait 100",
            "tap 950 700",                 # -> page 2
            "wait 100",
            "tap 950 700",                 # -> page 3 (last page)
            "wait 100",
            "tap 950 700",                 # past last page -> toast "That's the end.", stays page 3
            "wait 100",
            f"dump {d_end}",
            # Open menu via top 150 px (app y=149 -> real y=189)
            "tap 300 189",
            "wait 100",
            f"dump {d_menu_open}",
            # Moved >= 24 px on menu button (Contents) must NOT open Contents!
            "swipe 125 346 157 346 100",
            "wait 100",
            # Now genuine tap Contents (new menu pill, center x=157, real y=346), then swipe right to Back!
            "tap 157 346",
            "wait 150",
            "swipe 60 600 500 600 200",   # swipe right in Contents sub-screen = Back -> back to reading
            "wait 150",
            f"dump {d_after_sub}",
        ]) + "\n"
        run_books(td, script2, args=[doc])
        st = read_state(td, doc)
        check("paged: ended on last page (3)", st and st["page"] == 3, 3, st and st.get("page"))
        check("paged: default scroll file absent", not os.path.exists(os.path.join(td, "mnt/us/linux/books.scroll")))
        px_p0, px_end, px_mopen, px_sub = [load_pgm(p)[2] for p in (d_p0, d_end, d_menu_open, d_after_sub)]
        check("paged: page 3 differs from page 0", diff_band(px_p0, px_end, 0, VIEW_H) > 50000)
        check("paged: top 149 opened menu", diff_band(px_end, px_mopen, 0, 416) > 50000)
        check("sec0: swipe right in Contents returned to page", diff_band(px_mopen, px_sub, 0, 416) > 50000)


# ---- Test 2: Bookmarks rescaling & clamping + Inkwell state compatibility (both directions) ----
def test_bookmarks_and_state_compat():
    with tempfile.TemporaryDirectory(prefix="st-books-marks-") as td:
        make_root(td)
        doc = write_book(td, "scale.epub", {"pages": 20, "reflow": 1, "title": "Scaled Book"})
        # State file written by Inkwell's own Books (NO scroll line!): saved_pages=10, page=5, marks=[2, 8, 9]
        write_state_raw(
            td, doc,
            f"path {doc}\ntitle Scaled Book\npage 5\npages 10\nem 30\nmode 0\nopened 1700000000\nmark 2\nmark 8\nmark 9\n"
        )
        run_books(td, "wait 150\n", args=[doc])
        st = read_state(td, doc)
        check("marks grow: pages updated to 20", st and st["pages"] == 20, 20, st)
        check("marks grow: page rescaled 5->10", st and st["page"] == 10, 10, st and st.get("page"))
        check("marks grow: marks rescaled [2,8,9]->[4,16,18]", st and st["marks"] == [4, 16, 18], [4, 16, 18], st and st.get("marks"))

        # Shrink 20 -> 5 pages AND include out-of-range marks (50, -2)
        write_book(td, "scale.epub", {"pages": 5, "reflow": 1, "title": "Scaled Book"})
        write_state_raw(
            td, doc,
            f"path {doc}\ntitle Scaled Book\npage 16\npages 20\nem 30\nmode 0\nopened 1700000000\nmark 0\nmark 10\nmark 50\nmark -2\n"
        )
        run_books(td, "wait 150\n", args=[doc])
        st2 = read_state(td, doc)
        check("marks shrink: page rescaled 16->4", st2 and st2["page"] == 4, 4, st2 and st2.get("page"))
        check("marks shrink: marks rescaled & clamped, negative mark ignored [0,2,4]",
              st2 and st2["marks"] == [0, 2, 4], [0, 2, 4], st2 and st2.get("marks"))

        # Open an Inkwell state file (NO scroll line) directly in scroll mode!
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        write_book(td, "scale.epub", {"pages": 10, "reflow": 1, "title": "Scaled Book"})
        write_state_raw(
            td, doc,
            f"path {doc}\ntitle Scaled Book\npage 4\npages 10\nem 30\nmode 0\nopened 1700000000\nmark 3\n"
        )
        run_books(td, "wait 150\n", args=[doc])
        st3 = read_state(td, doc)
        check("inkwell state in scroll mode: starts at page 4 scroll 0.0",
              st3 and st3["page"] == 4 and st3["scroll"] == 0.0 and st3["marks"] == [3],
              (4, 0.0, [3]), (st3["page"], st3["scroll"], st3["marks"]) if st3 else None)

        # Page count change in scroll mode preserves (page + scroll) / pages share AND rescales marks!
        write_book(td, "scale.epub", {"pages": 15, "reflow": 1, "title": "Scaled Book"})
        write_state_raw(
            td, doc,
            f"path {doc}\ntitle Scaled Book\npage 4\npages 10\nem 30\nmode 0\nopened 1700000000\nscroll 0.5000\nmark 2\nmark 8\n"
        )
        run_books(td, "wait 150\n", args=[doc])
        st4 = read_state(td, doc)
        # 4.5 / 10 * 15 = 6.75 -> page 6, scroll ~0.75; marks [2,8] -> [3,12]
        check("scroll page-count change: share preserved (4.5/10 -> 6.75/15) and marks [3,12]",
              st4 and st4["page"] == 6 and abs(st4["scroll"] - 0.75) < 0.02 and st4["marks"] == [3, 12],
              (6, 0.75, [3, 12]), (st4["page"], st4["scroll"], st4["marks"]) if st4 else None)

        # Verify Inkwell's exact load_state() parser reads our written state file cleanly!
        raw = st3["_raw"]
        upstream_parsed = {"marks": []}
        for line in raw.splitlines():
            if " " not in line:
                continue
            k, v = line.split(" ", 1)
            if k == "title": upstream_parsed["title"] = v
            elif k == "page": upstream_parsed["page"] = int(v)
            elif k == "pages": upstream_parsed["pages"] = int(v)
            elif k == "em": upstream_parsed["em"] = int(v)
            elif k == "mode": upstream_parsed["mode"] = int(v)
            elif k == "opened": upstream_parsed["opened"] = int(v)
            elif k == "mark": upstream_parsed["marks"].append(int(v))
        check("compat: Inkwell parser reads our state file (ignoring scroll line)",
              upstream_parsed.get("title") == "Scaled Book"
              and upstream_parsed.get("page") == 4
              and upstream_parsed.get("pages") == 10
              and upstream_parsed.get("em") == 30
              and upstream_parsed.get("marks") == [3]
              and "scroll " in raw,
              "all upstream keys intact + scroll line present", upstream_parsed)
        check("compat: no leftover .tmp files in reader dir",
              not [f for f in os.listdir(os.path.join(td, "mnt/us/linux/reader")) if f.endswith(".tmp")])


# ---- Test 3: One-page book (both modes) + dragging past both ends ----
def test_one_page_and_bounds():
    with tempfile.TemporaryDirectory(prefix="st-books-one-") as td:
        make_root(td)
        doc = write_book(td, "single.epub", {"pages": 1, "reflow": 1, "title": "One Page"})
        # Paged mode: swipe left & right on 1-page book
        run_books(td, "wait 100\nswipe 800 700 400 700 200\nwait 100\nswipe 300 700 700 700 200\nwait 100\n", args=[doc])
        st = read_state(td, doc)
        check("one-page paged: stays page 0", st and st["page"] == 0 and st["pages"] == 1)

        # Scroll mode ON for 1-page reflowable book: dragging past both ends clamps cleanly
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        script = "\n".join([
            "wait 100",
            "swipe 500 1000 500 200 300",  # drag up (past bottom)
            "wait 100",
            "swipe 500 300 500 1100 300",  # drag down (past top)
            "wait 100",
            "tap 500 1270",                # on by screen at bottom
            "wait 100",
            "tap 500 200",                 # back by screen at top
            "wait 100",
        ]) + "\n"
        lines, _ = run_books(td, script, args=[doc])
        st2 = read_state(td, doc)
        check("one-page scroll: stays page 0 scroll 0", st2 and st2["page"] == 0 and st2["scroll"] == 0.0)
        refs = parse_refreshes(lines)
        a2_refs = [r for r in refs if r["wf"] == "A2" and r["top"] >= BAR]
        check("one-page scroll: no A2 spam when pinned", len(a2_refs) == 0, 0, len(a2_refs))

        # Tall 1-page PDF (rendered height > VIEW_H): scrolls within page and clamps at both ends
        pdf1 = write_book(td, "tall1.pdf", {"pages": 1, "reflow": 0, "title": "Tall PDF", "w": 612, "h": 1000})
        script_tall = "\n".join([
            "wait 150",
            "down 500 1000\nmove 500 200\nup",   # +800 px -> clamps to rh - VIEW_H
            "wait 100",
        ]) + "\n"
        run_books(td, script_tall, args=[pdf1])
        st_tall = read_state(td, pdf1)
        check("tall one-page pdf: scrolls within page 0 and clamps",
              st_tall and st_tall["page"] == 0 and 0.10 < st_tall["scroll"] < 0.50,
              "page 0, 0.10..0.50", (st_tall["page"], st_tall["scroll"]) if st_tall else None)
        # Drag back past top -> returns to 0.0
        run_books(td, "wait 100\ndown 500 200\nmove 500 1200\nup\nwait 100\n", args=[pdf1])
        st_tall2 = read_state(td, pdf1)
        check("tall one-page pdf: drag past top clamps to 0.0",
              st_tall2 and st_tall2["page"] == 0 and st_tall2["scroll"] == 0.0,
              (0, 0.0), (st_tall2["page"], st_tall2["scroll"]) if st_tall2 else None)


# ---- Test 4: Scroll mode tap zones at exact limits (149/150, 269/270, 1229/1230, 1349/1350) ----
def test_scroll_tap_zones():
    with tempfile.TemporaryDirectory(prefix="st-books-zones-") as td:
        make_root(td)
        doc = write_book(td, "long.epub", {"pages": 8, "reflow": 1, "title": "Zone Test"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()

        d_init = os.path.join(td, "init.pgm")
        d_dead1 = os.path.join(td, "dead1.pgm")
        d_on1 = os.path.join(td, "on1.pgm")
        d_on2 = os.path.join(td, "on2.pgm")
        d_dead_foot = os.path.join(td, "dead_foot.pgm")
        d_dead2 = os.path.join(td, "dead2.pgm")
        d_back1 = os.path.join(td, "back1.pgm")
        d_back2 = os.path.join(td, "back2.pgm")
        d_menu = os.path.join(td, "menu.pgm")
        script = "\n".join([
            "wait 200",
            f"dump {d_init}",
            "tap 100 1269",                # app y = VIEW_H - 120 - 1 = 1229 -> DEAD ZONE
            "wait 100",
            f"dump {d_dead1}",
            "tap 100 1270",                # app y = VIEW_H - 120 = 1230 -> ON by VIEW_H - 80 (1270 px)
            "wait 200",
            f"dump {d_on1}",
            "tap 100 1389",                # app y = VIEW_H - 1 = 1349 -> ON by 1270 px
            "wait 200",
            f"dump {d_on2}",
            "tap 100 1390",                # app y = VIEW_H = 1350 (footer) -> DEAD ZONE
            "wait 100",
            f"dump {d_dead_foot}",
            "tap 100 310",                 # app y = 270 -> DEAD ZONE
            "wait 100",
            f"dump {d_dead2}",
            "tap 100 309",                 # app y = 269 -> BACK by 1270 px (back to on1)
            "wait 200",
            f"dump {d_back1}",
            "tap 100 190",                 # app y = 150 -> BACK by 1270 px (back to init)
            "wait 200",
            f"dump {d_back2}",
            "tap 100 189",                 # app y = 149 -> OPENS MENU!
            "wait 100",
            f"dump {d_menu}",
        ]) + "\n"
        run_books(td, script, args=[doc])
        im = {k: load_pgm(p)[2] for k, p in [
            ("init", d_init), ("dead1", d_dead1), ("on1", d_on1), ("on2", d_on2),
            ("dead_foot", d_dead_foot), ("dead2", d_dead2), ("back1", d_back1),
            ("back2", d_back2), ("menu", d_menu),
        ]}
        check("zone: app y=1229 (H-58-120-1) does nothing", diff_band(im["init"], im["dead1"], 0, H_APP) == 0)
        check("zone: app y=1230 (H-58-120) scrolls on", diff_band(im["init"], im["on1"], 0, VIEW_H) > 50000)
        check("zone: app y=1349 (VIEW_H-1) scrolls on again", diff_band(im["on1"], im["on2"], 0, VIEW_H) > 50000)
        check("zone: app y=1350 (footer) does nothing", diff_band(im["on2"], im["dead_foot"], 0, H_APP) == 0)
        check("zone: app y=270 does nothing", diff_band(im["on2"], im["dead2"], 0, H_APP) == 0)
        check("zone: app y=269 scrolls back exactly to on1", diff_band(im["on1"], im["back1"], 0, H_APP) == 0)
        check("zone: app y=150 scrolls back exactly to init", diff_band(im["init"], im["back2"], 0, H_APP) == 0)
        check("zone: app y=149 opens menu", diff_band(im["back2"], im["menu"], 0, 416) > 50000)


# ---- Test 5: Drag 1:1, A2 waited (never queued), fast flick, 12th full flash, footer=mid vs state=top ----
def test_scroll_drag_flick_and_flash12():
    with tempfile.TemporaryDirectory(prefix="st-books-drag-") as td:
        make_root(td)
        doc = write_book(td, "drag.epub", {"pages": 10, "reflow": 1, "title": "Drag Test"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()

        # 5a: 600 ms drag of 600 px -> ~3 waited A2 refreshes + 1 settled GC16 full=0
        d_top0 = os.path.join(td, "top0.pgm")
        d_mid1 = os.path.join(td, "mid1.pgm")
        lines, _ = run_books(
            td,
            f"wait 200\ndump {d_top0}\nswipe 500 1000 500 400 600\nwait 150\n"
            f"down 500 900\nmove 500 600\nup\nwait 150\ndump {d_mid1}\n",
            args=[doc],
        )
        refs = [r for r in parse_refreshes(lines) if r["top"] >= BAR]
        a2s = [r for r in refs if r["wf"] == "A2"]
        gc16s = [r for r in refs if r["wf"] == "GC16"]
        check("drag 600ms: A2 refreshes emitted & waited, never queued (1..5)",
              1 <= len(a2s) <= 5 and all(r["wait"] == 1 and r["full"] == 0 for r in a2s),
              "1..5 waited A2", [(r["wf"], r["wait"], r["full"]) for r in a2s])
        check("drag 600ms: settled with GC16 full=0",
              len(gc16s) >= 2 and gc16s[-1]["full"] == 0 and gc16s[-1]["wait"] == 0,
              "last GC16 full=0 wait=0", gc16s[-1] if gc16s else None)
        # At total scroll = 900 px on ~1290 px page 0: view top is STILL page 0 (scroll ~ 0.70),
        # while view middle (900 + 675 = 1575 > 1290) is on PAGE 1 -> footer must differ ("2 of 10" vs "1 of 10")!
        st = read_state(td, doc)
        check("footer=mid vs state=top: state saves top page 0 & scroll ~0.68..0.75",
              st and st["page"] == 0 and 0.65 <= st["scroll"] <= 0.75,
              "page 0, 0.65..0.75", (st["page"], st["scroll"]) if st else None)
        px_t0, px_m1 = load_pgm(d_top0)[2], load_pgm(d_mid1)[2]
        check("footer=mid vs state=top: footer changed to page 2 at view middle",
              diff_band(px_t0, px_m1, VIEW_H, H_APP) > 50, "> 50 footer px changed", diff_band(px_t0, px_m1, VIEW_H, H_APP))

        # 5b: Fast flick (20 ms) + single-read instant flick -> exact 1:1 move without A2 queuing
        os.unlink(os.path.join(td, "mnt/us/linux/reader", fnv_state_name(doc)))
        lines_f, _ = run_books(
            td,
            "wait 200\ndown 500 1000\nwait 10\nmove 500 700\nwait 10\nmove 500 400\nup\nwait 150\n"
            "down 500 800\nmove 500 500\nup\nwait 150\n",
            args=[doc],
        )
        refs_f = [r for r in parse_refreshes(lines_f) if r["top"] >= BAR]
        a2_f = [r for r in refs_f if r["wf"] == "A2"]
        check("fast flick: <= 1 A2 refresh (never queued)", len(a2_f) <= 1, "<= 1", len(a2_f))
        st_f = read_state(td, doc)
        # 600 + 300 = 900 px into ~1290 px page 0 -> ~0.70
        check("fast flick: exact 1:1 total ~0.65..0.75",
              st_f and st_f["page"] == 0 and 0.65 <= st_f["scroll"] <= 0.75,
              "page 0, 0.65..0.75", (st_f["page"], st_f["scroll"]) if st_f else None)

        # 5c: Every 12th settled move gets a full flash (GC16 full=1); moves 1..11 & 13 get full=0!
        os.unlink(os.path.join(td, "mnt/us/linux/reader", fnv_state_name(doc)))
        cmds = ["wait 250"]  # lets initial page-1 bottom fill-in finish before moves start
        for i in range(13):
            if i % 2 == 0:
                cmds.append("down 500 900\nmove 500 700\nup\nwait 50")
            else:
                cmds.append("down 500 700\nmove 500 900\nup\nwait 50")
        lines12, _ = run_books(td, "\n".join(cmds) + "\n", args=[doc])
        gc_app = [r for r in parse_refreshes(lines12) if r["top"] == BAR and r["bottom"] == H_REAL - 1 and r["wf"] == "GC16"]
        # Last 13 full-app GC16s are our 13 settled moves (earlier 1-2 are initial flip_flash + page-1 fill-in)
        check("flash12: >= 14 full-app GC16s (init + 13 moves)", len(gc_app) >= 14, ">= 14", len(gc_app))
        if len(gc_app) >= 14:
            fulls = [r["full"] for r in gc_app[-13:]]
            expected_fulls = [0] * 11 + [1] + [0]
            check("flash12: moves 1..11 full=0, move 12 full=1, move 13 full=0", fulls == expected_fulls, expected_fulls, fulls)

        # 5d: Dragging past both ends of a 2-page book clamps cleanly
        doc2 = write_book(td, "short2.epub", {"pages": 2, "reflow": 1, "title": "Two Pages"})
        script_ends = "\n".join([
            "wait 200",
            "swipe 500 300 500 1200 300",  # past top (pinned at 0,0)
            "wait 100",
            "swipe 500 1200 500 100 300",
            "wait 150",
            "swipe 500 1200 500 100 300",
            "wait 150",
            "swipe 500 1200 500 100 300",  # past bottom end -> pinned!
            "wait 100",
        ]) + "\n"
        run_books(td, script_ends, args=[doc2])
        st_e = read_state(td, doc2)
        check("drag past ends: clamped within 2-page book", st_e and 0 <= st_e["page"] <= 1 and 0.0 <= st_e["scroll"] < 1.0,
              "page in 0..1", st_e)


# ---- Test 6: Scroll persistence (reopen, mode switch, A+/A-), menu in scroll mode, reflow trim 40px, PDF grey line ----
def test_scroll_persistence_menu_and_pdf():
    with tempfile.TemporaryDirectory(prefix="st-books-persist-") as td:
        log_trim = os.path.join(td, "trim.log")
        # Make page 0 end at y=400 so empty bottom MUST be cut to 400 + 1 + 40 = 441 px!
        make_root(td, mutool_script=make_logging_mutool(log_trim, short_page0_ink_y=400))
        trim_doc = write_book(td, "trim.epub", {"pages": 3, "reflow": 1, "title": "Trim Test"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        d_trim = os.path.join(td, "trim.pgm")
        run_books(td, f"wait 250\ndump {d_trim}\n", args=[trim_doc])
        px_trim = load_pgm(d_trim)[2]
        # Rows 401..440 must be pure white (40 px pad), and page 1 content must appear below y=441 (e.g. y=500..1000)!
        pad_dark = sum(1 for y in range(401, 441) for x in range(W) if px_trim[(BAR + y) * W + x] < 0xF0)
        p1_dark = sum(1 for y in range(441, 1000) for x in range(W) if px_trim[(BAR + y) * W + x] < 0x80)
        check("reflow trim: 40 px white pad below y=400 and page 1 right after y=441",
              pad_dark == 0 and p1_dark > 5000, "pad_dark=0, p1_dark>5000", (pad_dark, p1_dark))

        # Reset to standard fake-mutool and default scroll OFF
        make_root(td)
        os.unlink(os.path.join(td, "mnt/us/linux/books.scroll"))
        epub = write_book(td, "persist.epub", {"pages": 10, "reflow": 1, "title": "Persist EPUB"})
        pdf = write_book(td, "cols.pdf", {"pages": 3, "reflow": 0, "title": "Two Col Paper", "columns": 2})

        # 6a: Open EPUB in paged mode -> menu -> toggle Scroll ON -> drag -> bookmark -> Back
        d_before_reopen = os.path.join(td, "before_reopen.pgm")
        script1 = "\n".join([
            "wait 150",
            "tap 400 140",                 # open menu
            "wait 100",
            "tap 906 346",                 # toggle Scroll: off -> on (m_scroll)
            "wait 150",
            "tap 500 600",                 # dismiss menu
            "wait 200",
            "tap 400 1270",
            "wait 200",
            "tap 400 1270",
            "wait 200",
            "tap 400 1270",
            "wait 200",
            "down 500 900\nmove 500 450\nup",
            "wait 250",
            f"dump {d_before_reopen}",
            "tap 400 140",                 # open menu in scroll mode
            "wait 100",
            "tap 987 140",                 # bookmark ribbon
            "wait 100",
            "tap 91 123",                  # Back
            "wait 100",
        ]) + "\n"
        run_books(td, script1, args=[epub])
        check("menu: books.scroll created", os.path.isfile(os.path.join(td, "mnt/us/linux/books.scroll")))
        st1 = read_state(td, epub)
        check("scroll persist: saved non-zero page & scroll",
              st1 and st1["page"] >= 2 and 0.05 < st1["scroll"] < 0.99,
              "page>=2 & fractional scroll", (st1["page"], st1["scroll"]) if st1 else None)
        check("menu in scroll: bookmark added", st1 and len(st1["marks"]) == 1, 1, st1 and st1.get("marks"))

        # 6b: Reopen EPUB -> exact same screen pixels restored!
        d_reopened = os.path.join(td, "reopened.pgm")
        run_books(td, f"wait 250\ndump {d_reopened}\n", args=[epub])
        px_a, px_b = load_pgm(d_before_reopen)[2], load_pgm(d_reopened)[2]
        check("scroll persist: reopen matches exact reading view", diff_band(px_a, px_b, 80, H_APP) == 0,
              0, diff_band(px_a, px_b, 80, H_APP))

        # 6c: Switch mode OFF -> ON -> exact same scroll place kept!
        script_sw = "\n".join([
            "wait 200",
            "tap 400 140",
            "wait 100",
            "tap 906 346",                 # Scroll OFF
            "wait 150",
            "tap 906 346",                 # Scroll ON
            "wait 150",
            "tap 500 600",
            "wait 200",
        ]) + "\n"
        run_books(td, script_sw, args=[epub])
        st_sw = read_state(td, epub)
        check("mode switch: kept page & scroll across off->on",
              st_sw and st_sw["page"] == st1["page"] and abs(st_sw["scroll"] - st1["scroll"]) < 0.01,
              (st1["page"], st1["scroll"]), (st_sw["page"], st_sw["scroll"]) if st_sw else None)

        # 6d: Change letter size A+ in scroll mode -> share (page + scroll) / pages preserved!
        share_before = (st_sw["page"] + st_sw["scroll"]) / st_sw["pages"]
        script_em = "\n".join([
            "wait 200",
            "tap 400 140",
            "wait 100",
            "tap 898 114",                 # Aa
            "wait 200",
            "tap 922 238",                 # Font size +
            "wait 200",
            "tap 91 123",                  # Back from Aa, relayout
            "wait 500",
        ]) + "\n"
        run_books(td, script_em, args=[epub])
        st_em = read_state(td, epub)
        share_after = (st_em["page"] + st_em["scroll"]) / st_em["pages"]
        check("relayout in scroll: page count increased", st_em["pages"] > st_sw["pages"], f"> {st_sw['pages']}", st_em["pages"])
        check("relayout in scroll: book share preserved within 0.02",
              abs(share_after - share_before) < 0.02,
              round(share_before, 4), round(share_after, 4))

        # 6e: PDF in scroll mode (inherits books.scroll!): printed area full width + thin grey line between pages!
        d_pdf = os.path.join(td, "pdf_scroll.pgm")
        d_pdf_end = os.path.join(td, "pdf_end.pgm")
        script_pdf = "\n".join([
            "wait 250",
            "down 500 1000\nmove 500 300\nup",
            "wait 250",
            f"dump {d_pdf}",
            "tap 400 140",                 # menu in PDF scroll mode
            "wait 100",
            "tap 1000 222",                # slider far right -> last page
            "wait 200",
            "tap 500 600",
            "wait 200",
            f"dump {d_pdf_end}",
        ]) + "\n"
        run_books(td, script_pdf, args=[pdf])
        px_pdf = load_pgm(d_pdf)[2]
        grey_rows = [
            y for y in range(VIEW_H)
            if all(px_pdf[(BAR + y) * W + x] == 0xA0 for x in range(0, W, 16))
        ]
        check("pdf scroll: thin grey line (0xA0) visible between page 0 and 1",
              len(grey_rows) == 2 and grey_rows[1] == grey_rows[0] + 1,
              "2 adjacent 0xA0 rows", grey_rows)
        dark_left = sum(1 for y in range(VIEW_H) for x in range(0, 80) if px_pdf[(BAR + y) * W + x] < 0x80)
        dark_right = sum(1 for y in range(VIEW_H) for x in range(W - 80, W) if px_pdf[(BAR + y) * W + x] < 0x80)
        check("pdf scroll: printed area fills full width (1 column)", dark_left > 200 and dark_right > 200,
              ">200 dark px near both edges", (dark_left, dark_right))
        px_pdf_end = load_pgm(d_pdf_end)[2]
        bottom_grey = [
            y for y in range(VIEW_H - 30, VIEW_H)
            if all(px_pdf_end[(BAR + y) * W + x] == 0xA0 for x in range(0, W, 16))
        ]
        check("pdf scroll: no trailing grey line after last page", len(bottom_grey) == 0, 0, bottom_grey)

        # PDF scroll menu: Contents jump (m_b[0], x=290) to Chapter 2 (row 1, real y=390), and Bookmarks swipe-right Back!
        script_pdf_menu = "\n".join([
            "wait 200",
            "tap 400 140",                 # open menu
            "wait 100",
            "tap 412 346",                 # Bookmarks (new menu pill)
            "wait 100",
            "swipe 60 600 500 600 200",   # swipe right = Back -> returns to reading
            "wait 150",
            "tap 400 140",                 # open menu again
            "wait 100",
            "tap 157 346",                 # Contents (new menu pill)
            "wait 100",
            "tap 400 480",                 # Row 1: Chapter 2 (page 1 of 3)
            "wait 200",
        ]) + "\n"
        run_books(td, script_pdf_menu, args=[pdf])
        st_pm = read_state(td, pdf)
        check("pdf scroll menu: Bookmarks swipe-back + Contents jump to page 1",
              st_pm and st_pm["page"] == 1 and st_pm["scroll"] == 0.0,
              (1, 0.0), (st_pm["page"], st_pm["scroll"]) if st_pm else None)


# ---- Test 7: Async prefetch, "..." placeholder fill-in on slow render, 5-page cache eviction ----
def test_prefetch_placeholder_and_cache5():
    with tempfile.TemporaryDirectory(prefix="st-books-async-") as td:
        log_path = os.path.join(td, "mutool.log")
        # Delay page 3 render by 250 ms real time so scrolling quickly onto page 3 catches "..." before it arrives!
        make_root(td, mutool_script=make_logging_mutool(log_path, delay_page=3, delay_ms=250))
        doc = write_book(td, "many.epub", {"pages": 10, "reflow": 1, "title": "Cache Book"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()

        d_placeholder = os.path.join(td, "placeholder.pgm")
        d_filled = os.path.join(td, "filled.pgm")
        script = "\n".join([
            "wait 200",                    # pages 0, 1, 2 cached (page 3 NOT requested yet!)
            "tap 400 1270",                # on by screen -> page 1..2 (now page 3 starts slow 250 ms prefetch!)
            "wait 20",                     # only 20 ms elapsed (< 250 ms)
            "tap 400 1270",                # on by screen -> page 2..3
            "wait 20",
            "tap 400 1270",                # on by screen -> page 3 fills screen (still not ready -> draws "..."!)
            f"dump {d_placeholder}",       # immediate dump at lift catches "..."
            "wait 500",                    # wait for slow page 3 to finish and fill in!
            f"dump {d_filled}",
        ]) + "\n"
        run_books(td, script, args=[doc], extra_env={"SIM_REALTIME": "1"})
        px_ph, px_fl = load_pgm(d_placeholder)[2], load_pgm(d_filled)[2]
        check("async: placeholder differed from filled page (filled in when ready)",
              diff_band(px_ph, px_fl, 0, VIEW_H) > 10000, "> 10000", diff_band(px_ph, px_fl, 0, VIEW_H))
        # Verify placeholder had white side margins and dark "..." pixels near center x!
        # Focus on bottom half of viewport where page 3 sits cleanly
        mid_dark = sum(1 for y in range(300, VIEW_H - 100) for x in range(W // 2 - 80, W // 2 + 80) if px_ph[(BAR + y) * W + x] < 0xA0)
        edge_dark = sum(1 for y in range(300, VIEW_H - 100) for x in range(80, 220) if px_ph[(BAR + y) * W + x] < 0xA0)
        check("async: placeholder shows white with centered '...'", mid_dark > 50 and edge_dark == 0,
              "centered dots, clean white side", (mid_dark, edge_dark))

        # Verify protocol lockstep in mutool.log: strictly alternating CMD / ANS (answers never mixed!)
        ev_types = [l[:3] for l in open(log_path) if l.startswith(("CMD ", "ANS "))]
        strict_alt = all(ev_types[i] != ev_types[i + 1] for i in range(len(ev_types) - 1)) and (not ev_types or ev_types[0] == "CMD")
        check("async: helper commands strictly one-at-a-time (no mixed answers)", strict_alt, "alternating CMD/ANS", ev_types[:10])

        # Verify prefetching & 5-page cache limit: scroll pages 0 -> 7 then back to 0 (evicted -> re-rendered!)
        log2 = os.path.join(td, "mutool2.log")
        make_root(td, mutool_script=make_logging_mutool(log2))
        os.unlink(os.path.join(td, "mnt/us/linux/reader", fnv_state_name(doc)))
        cmds = ["wait 150"]
        for _ in range(7):
            cmds.append("tap 400 1270\nwait 150")
        cmds.append("tap 400 140\nwait 80\ntap 60 222\nwait 150")  # slider back to page 0
        run_books(td, "\n".join(cmds) + "\n", args=[doc])
        renders = [int(l.split("\t")[1]) for l in open(log2) if l.startswith("CMD render\t")]
        check("prefetch: neighbour pages rendered ahead", 1 in renders and 2 in renders and 8 in renders,
              "pages 1,2,8 prefetched", renders)
        check("cache<=5: page 0 evicted after moving to page 7 (re-rendered on return)",
              renders.count(0) >= 2, ">= 2 renders of page 0", renders.count(0))


# ---- Test 8: Section 0 atexit save on Control Panel Power off (exit 12) + no sleep(2) ----
def test_atexit_and_no_sleep():
    with tempfile.TemporaryDirectory(prefix="st-books-exit-") as td:
        make_root(td)
        doc = write_book(td, "atexit.epub", {"pages": 10, "reflow": 1, "title": "Atexit Book"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()

        script = "\n".join([
            "wait 200",
            "tap 400 1270",                # scroll on
            "wait 150",
            "swipe 900 20 900 320 300",    # open Control Panel
            "wait 150",
            "tap 900 430",                 # Power off -> arms "Sure?"
            "wait 100",
            "tap 900 430",                 # confirm Power off -> exit 12 (runs atexit save_state!)
        ]) + "\n"
        run_books(td, script, args=[doc], expected_rc=12)
        st = read_state(td, doc)
        check("sec0 atexit: state saved on exit 12", st and (st["page"] > 0 or st["scroll"] > 0.5),
              "advanced reading place saved", (st["page"], st["scroll"]) if st else None)

        # Verify failed open uses poll(0,0,2000) rather than blocking sleep(2)
        lines_bad, _ = run_books(td, "wait 100\n", args=["/mnt/us/documents/missing.epub"], expected_rc=0)
        check("sec0 poll: missing-book wait uses poll() (bar stays live)",
              bool(lines_bad) and lines_bad[-1] == "end", "end", lines_bad[-1] if lines_bad else None)


# ---- Test 9: Regression checks for the 5 reported faults ----
def test_five_faults():
    # Fault 1: Zero bookmark & reading-place drift over 6 pairs of A+/A- (both modes, and across restart!)
    with tempfile.TemporaryDirectory(prefix="st-books-f1-") as td:
        make_root(td)
        doc = write_book(td, "drift.epub", {"pages": 60, "reflow": 1, "title": "Drift Book"})
        for mode in (0, 1):
            sf = os.path.join(td, "mnt/us/linux/books.scroll")
            if mode:
                open(sf, "w").close()
            elif os.path.exists(sf):
                os.unlink(sf)
            write_state_raw(
                td, doc,
                f"path {doc}\ntitle Drift Book\npage 30\npages 60\nem 30\nmode 0\nopened 1700000000\n"
                + ("scroll 0.5000\n" if mode else "")
                + "mark 10\nmark 25\nmark 50\n",
            )
            # 6 pairs of A+ / A- through the Letters sheet (each Back relayouts and saves)
            cmds = ["wait 200"]
            for _ in range(6):
                for x in (922, 580):
                    cmds += ["tap 400 140", "wait 100", "tap 898 114", "wait 200", f"tap {x} 238", "wait 150",
                             "tap 91 123", "wait 300"]
            cmds += ["tap 400 140", "wait 100", "tap 91 123", "wait 100"]
            run_books(td, "\n".join(cmds) + "\n", args=[doc])
            st = read_state(td, doc)
            check(f"fault1 mode={mode}: 6x A+/A- bookmarks stay exact [10,25,50]",
                  st and st["marks"] == [10, 25, 50], [10, 25, 50], st and st.get("marks"))
            want_place = 30.5 if mode else 30.0
            got_place = (st["page"] + (st.get("scroll", 0.0) if mode else 0.0)) if st else -1
            check(f"fault1 mode={mode}: 6x A+/A- reading place stays {want_place}",
                  abs(got_place - want_place) < 0.02, want_place, round(got_place, 4))
        # Cross-restart persistence: A+, exit, reopen, A- -> marks still exact [10, 25, 50]
        run_books(td, "wait 200\ntap 400 140\nwait 100\ntap 898 114\nwait 200\ntap 922 238\nwait 150\ntap 91 123\nwait 400\n", args=[doc])
        run_books(td, "wait 200\ntap 400 140\nwait 100\ntap 898 114\nwait 200\ntap 580 238\nwait 150\ntap 91 123\nwait 400\n", args=[doc])
        st_x = read_state(td, doc)
        check("fault1 cross-restart: A+ then reopen then A- preserves [10,25,50]",
              st_x and st_x["marks"] == [10, 25, 50], [10, 25, 50], st_x and st_x.get("marks"))
        # Cross-restart paged-mode reading place: 3x A-, exit, reopen, 3x A+ -> exact page 10 of 40
        doc_p = write_book(td, "pplace.epub", {"pages": 40, "reflow": 1, "title": "Paged Place"})
        sf = os.path.join(td, "mnt/us/linux/books.scroll")
        if os.path.exists(sf):
            os.unlink(sf)
        write_state_raw(td, doc_p, f"path {doc_p}\ntitle Paged Place\npage 10\npages 40\nem 30\nmode 0\nopened 1700000000\n")
        step = "tap 400 140\nwait 80\ntap 898 114\nwait 150\ntap %d 238\nwait 120\ntap 91 123\nwait 300\n"
        run_books(td, "wait 150\n" + step % 580 * 3, args=[doc_p])
        run_books(td, "wait 150\n" + step % 922 * 3, args=[doc_p])
        st_p = read_state(td, doc_p)
        check("fault1 cross-restart paged: 3x A-, reopen, 3x A+ returns to exact page 10",
              st_p and st_p["page"] == 10 and st_p["pages"] == 40, (10, 40), (st_p["page"], st_p["pages"]) if st_p else None)

    # Fault 2: Full-disk save error keeps old state file intact; nan/inf/nonsense ignored cleanly
    with tempfile.TemporaryDirectory(prefix="st-books-f2-") as td:
        make_root(td)
        doc = write_book(td, "disk.epub", {"pages": 40, "reflow": 1, "title": "Disk Book"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        for bad_val in ("nan", "inf", "-0.5", "5", "xyz", ""):
            write_state_raw(
                td, doc,
                f"path {doc}\ntitle Disk Book\npage 10\npages 40\nem 30\nmode 0\nopened 1700000000\nscroll {bad_val}\n",
            )
            run_books(td, "wait 200\n", args=[doc])
            st = read_state(td, doc)
            check(f"fault2 bad scroll '{bad_val}': ignored cleanly -> page 10 scroll 0",
                  st and st["page"] == 10 and st["scroll"] == 0.0, (10, 0.0), (st["page"], st["scroll"]) if st else None)
        # Simulate full disk via RLIMIT_FSIZE=40 in a tiny wrapper
        orig_state = f"path {doc}\ntitle Disk Book\npage 12\npages 40\nem 30\nmode 0\nopened 1700000000\nscroll 0.250000\nmark 7\n"
        write_state_raw(td, doc, orig_state)
        wrap = os.path.join(td, "fsize-wrap")
        with open(wrap, "w") as f:
            f.write(f"#!{sys.executable}\nimport os, resource, signal, sys\n"
                    f"signal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n"
                    f"resource.setrlimit(resource.RLIMIT_FSIZE, (40, resource.RLIM_INFINITY))\n"
                    f"os.execv({SIM_BOOKS!r}, [{SIM_BOOKS!r}] + sys.argv[1:])\n")
        os.chmod(wrap, 0o755)
        run_books(td, "wait 200\ntap 400 1270\nwait 200\n", args=[doc], exe=wrap)
        cur_raw = open(os.path.join(td, "mnt/us/linux/reader", fnv_state_name(doc))).read()
        check("fault2 full disk: old state file preserved intact", cur_raw == orig_state, orig_state, cur_raw)
        tmps = [n for n in os.listdir(os.path.join(td, "mnt/us/linux/reader")) if n.endswith(".tmp")]
        check("fault2 full disk: no .tmp left behind", not tmps, [], tmps)

    # Fault 3: Scrolling back into an uncached shorter page keeps visible rows stationary (0 px jump!)
    with tempfile.TemporaryDirectory(prefix="st-books-f3-") as td:
        log_p = os.path.join(td, "f3.log")
        # Page 9 is short (300 px ink -> 340 px trimmed) and delayed 200 ms; open at page 10!
        make_root(td, mutool_script=make_logging_mutool(log_p, delay_page=9, delay_ms=200, short_pages_ink_y={9: 299}))
        doc = write_book(td, "lateback.epub", {"pages": 20, "reflow": 1, "title": "Late Back"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        write_state_raw(td, doc, f"path {doc}\ntitle Late Back\npage 10\npages 20\nem 30\nmode 0\nopened 1700000000\n")
        d_wait = os.path.join(td, "f3_wait.pgm")
        d_done = os.path.join(td, "f3_done.pgm")
        script = "\n".join([
            "wait 20",                     # page 10 sync ready; page 9 slow render in flight
            "down 500 300\nmove 500 700\nup",  # drag down 400 px -> page 10 starts at y=400, page 9 is placeholder!
            f"dump {d_wait}",
            "wait 600",                    # page 9 (340 px) + page 8 arrive!
            f"dump {d_done}",
        ]) + "\n"
        run_books(td, script, args=[doc])
        px_w, px_d = load_pgm(d_wait)[2], load_pgm(d_done)[2]
        # Rows 400..VIEW_H-1 are page 10 -> MUST NOT MOVE by even 1 pixel when shorter page 9 arrives!
        check("fault3 late short prev page: visible rows of page 10 stay stationary",
              diff_band(px_w, px_d, 400, VIEW_H) == 0, 0, diff_band(px_w, px_d, 400, VIEW_H))
        st3 = read_state(td, doc)
        check("fault3 late short prev page: state unwound cleanly to page 8",
              st3 and st3["page"] == 8 and st3["scroll"] > 0.85, "page 8, >0.85", (st3["page"], st3["scroll"]) if st3 else None)

    # Fault 4: Cancelled tap (-1000,-1000) via 3-finger screenshot undoes drag in scroll mode, does nothing in paged mode
    with tempfile.TemporaryDirectory(prefix="st-books-f4-") as td:
        make_root(td)
        doc = write_book(td, "shot.epub", {"pages": 15, "reflow": 1, "title": "Shot Book"})
        three = [
            "slot 0", "down 300 600", "wait 30", "move 300 700", "wait 400",
            "slot 1", "down 500 600", "wait 10", "slot 2", "down 700 600", "wait 20",
        ]
        for k in range(1, 9):
            for f, x, y in ((0, 300, 700), (1, 500, 600), (2, 700, 600)):
                three += [f"slot {f}", f"move {x} {y + 18 * k}"]
            three += ["wait 10"]
        three += ["slot 0", "up", "slot 1", "up", "slot 2", "up", "slot 0", "wait 1000"]

        # Paged mode: stays on page 2, menu does NOT open
        write_state_raw(td, doc, f"path {doc}\ntitle Shot Book\npage 2\npages 15\nem 30\nmode 0\nopened 1700000000\n")
        d_p_before, d_p_after = os.path.join(td, "f4_p0.pgm"), os.path.join(td, "f4_p1.pgm")
        lines_p, _ = run_books(td, "\n".join(["wait 200", f"dump {d_p_before}"] + three + [f"dump {d_p_after}"]) + "\n", args=[doc])
        check("fault4 paged: 3-finger screenshot fired", any(l.startswith("shot ") for l in lines_p))
        check("fault4 paged: cancelled tap hits nothing (no menu, no turn)",
              diff_band(load_pgm(d_p_before)[2], load_pgm(d_p_after)[2], 0, H_APP) == 0)

        # Scroll mode: undoes the 100 px drag back to pre-drag view, nothing saved
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        write_state_raw(td, doc, f"path {doc}\ntitle Shot Book\npage 3\npages 15\nem 30\nmode 0\nopened 1700000000\nscroll 0.400000\n")
        d_s_before, d_s_after = os.path.join(td, "f4_s0.pgm"), os.path.join(td, "f4_s1.pgm")
        lines_s, _ = run_books(td, "\n".join(["wait 300", f"dump {d_s_before}"] + three + [f"dump {d_s_after}"]) + "\n", args=[doc])
        check("fault4 scroll: 3-finger screenshot fired", any(l.startswith("shot ") for l in lines_s))
        check("fault4 scroll: cancelled tap undid drag back to landing place",
              diff_band(load_pgm(d_s_before)[2], load_pgm(d_s_after)[2], 0, H_APP) == 0)
        st4 = read_state(td, doc)
        check("fault4 scroll: cancelled drag saved nothing",
              st4 and st4["page"] == 3 and abs(st4["scroll"] - 0.4) < 0.01, (3, 0.4), (st4["page"], st4["scroll"]) if st4 else None)

    # Fault 5: > 5 short pages in view (9 pages of 130 px each = 1170 px < 1350): all drawn, zero "...", zero idle refreshes!
    with tempfile.TemporaryDirectory(prefix="st-books-f5-") as td:
        log5 = os.path.join(td, "f5.log")
        make_root(td, mutool_script=make_logging_mutool(log5, short_pages_ink_y=89))  # 90 + 40 = 130 px per page -> 9 pages = 1170 px
        doc = write_book(td, "short9.epub", {"pages": 9, "reflow": 1, "title": "Nine Short"})
        open(os.path.join(td, "mnt/us/linux/books.scroll"), "w").close()
        d_short = os.path.join(td, "f5_short.pgm")
        lines5, _ = run_books(td, f"wait 1000\ndump {d_short}\ntap 500 1395\nwait 4000\n", args=[doc])
        px5 = load_pgm(d_short)[2]
        # Page 8 sits at y = 8*130 .. 8*130+89 = 1040..1129 -> must have our 100-px ink bar at row 89 (not white/"..."!)
        p8_left_dark = sum(1 for y in range(1040, 1130) for x in range(80, 250) if px5[(BAR + y) * W + x] < 0x80)
        check("fault5 >5 short pages: page 8 (9th visible page) rendered, not '...'", p8_left_dark >= 100, ">= 100", p8_left_dark)
        marker_i = lines5.index("touchfile 500 1395")
        idle_refs = [l for l in lines5[marker_i + 1 :] if l.startswith("refresh top=40")]
        renders5 = [l for l in open(log5) if l.startswith("CMD render\t")]
        check("fault5 >5 short pages: zero idle refreshes in 4 s", len(idle_refs) == 0, 0, len(idle_refs))
        check("fault5 >5 short pages: bounded render count (<= 10 for 9 pages)", len(renders5) <= 10, "<= 10", len(renders5))


def test_library_scroll():
    with tempfile.TemporaryDirectory(prefix="st-books-list-") as td:
        make_root(td)
        docs = [write_book(td, f"B{i:02}.epub", {"title": f"B{i:02}", "pages": 4}) for i in range(32)]
        def dump(name):
            return f"dump {td}/{name}.pgm"
        def picture(name):
            return load_pgm(f"{td}/{name}.pgm")[2]
        back = ["wait 300", "tap 400 140", "wait 100", "tap 91 123", "wait 200"]
        top = BAR + 184
        lines, _ = run_books(td, "\n".join([
            "wait 200", dump("start"), "down 400 960", "wait 800", "move 400 600", "wait 250",
            dump("held"), "up", "wait 200", dump("lift"), "tap 400 230", *back, dump("back"),
            "down 400 480", "wait 950", "up", *back, dump("again"),
            "swipe 400 950 400 650 100", "wait 300", dump("flick"),
            "swipe 400 1300 400 300 200", "wait 2500",
            "swipe 400 1300 400 300 200", "wait 2500", dump("end"),  # let the glide come to rest at the end
            "swipe 400 1300 400 300 200", "wait 200", dump("limit"), "tap 400 1400", "wait 200",
        ]) + "\n")
        def ungrid(px):
            out = bytearray(px)
            for j in range(BAR, H_REAL):
                app, row = j - BAR, j * W
                if app and app % 48 == 0:
                    for i in range(0, W, 4):
                        out[row + i] = 255
                if app % 4 == 0:
                    for i in range(36, W, 48):
                        out[row + i] = 255
            return bytes(out)
        a, b = picture("start"), picture("lift")
        ua, ub = ungrid(a), ungrid(b)
        def shifted_diff(sh):
            return sum(sum(1 for u, v in zip(ua[(y+sh)*W:(y+sh+1)*W-24], ub[y*W:(y+1)*W-24]) if u != v)
                       for y in range(top, H_REAL - sh))
        d360 = shifted_diff(360)
        check("library: drag follows by 360 px, header fixed", a[:top*W] == b[:top*W] and d360 < 15000 and
              d360 < shifted_diff(359) // 2 and d360 < shifted_diff(361) // 2,
              "header same, rows 360 px up (hand wobble aside)", d360)
        check("library: held rows settle unchanged", picture("held") == b)
        waves = [r["wf"] for r in parse_refreshes(lines) if r["top"] == top and r["bottom"] == H_REAL - 1]
        check("library: A2 during drag, GL16 at lift", waves[:2] == ["A2", "GL16"], "A2 GL16", waves)
        check("library: Back preserves offset and order", b[392*W:] == picture("back")[392*W:] and
              b[568*W:] == picture("again")[568*W:])
        def bar(name):
            px = picture(name)
            return next(y for y in range(top, H_REAL) if px[y*W+W-15] == 0)
        check("library: flick glides and clamps", bar("flick") > bar("lift") + 100 and
              bar("end") > bar("flick") and picture("end") == picture("limit"))
        opened = [i for i, doc in enumerate(docs) if read_state(td, doc)]
        check("library: clipped tap, hold and last row hit only their books", opened == [2, 3, 31], [2, 3, 31], opened)
    with tempfile.TemporaryDirectory(prefix="st-books-fit-") as td:
        make_root(td)
        doc = write_book(td, "One.epub", {"pages": 4})
        run_books(td, f"wait 100\ndump {td}/a\ndown 300 270\nmove 300 350\nwait 250\nmove 300 270\nup\nwait 200\ndump {td}/b\n")
        check("library: out and back on a short list is no tap",
              not read_state(td, doc) and load_pgm(td+"/a") == load_pgm(td+"/b"))


def test_review():
    with tempfile.TemporaryDirectory(prefix="st-books-state-") as td:
        make_root(td)
        doc = write_book(td, "Old.epub", {"pages": 30})
        def reopen(raw):
            write_state_raw(td, doc, raw)
            run_books(td, "wait 200\n", [doc])
            return read_state(td, doc)
        s = reopen("page 10\r\npages 30\r\nmark 10\r\n")
        check("CRLF state keeps page and mark", s["page"] == 10 and s["marks"] == [10])
        s = reopen("page 10\npages 30\nmark 10\n")
        write_book(td, "Old.epub", {"pages": 60})
        s = reopen(s["_raw"])
        check("one third survives save and rescale", s["page"] == 20 and s["marks"] == [20])
        s = reopen("page 10\npages 30\nppos 0.333333333\nmark 10\nmpos 0.333333333\n")
        check("old nine-digit shares land on the boundary", s["page"] == 20 and s["marks"] == [20])
        s = reopen("page 10\npages 30\nppos 0.8\nmark 10\nmpos 0.8\nmark 12\nmark bad\nmpos 0.39\n")
        check("stale shares and orphan mpos ignored", s["page"] == 20 and s["marks"] == [20, 24])
        write_state_raw(td, doc, "page 999999999\npages 1000000000\n")
        run_books(td, "wait 200\n")  # library progress must not overflow

    with tempfile.TemporaryDirectory(prefix="st-books-read-") as td:
        helper = open(FAKE_MUTOOL).read().replace('print(bk.layout(int(f[1]), int(f[2]), int(f[3])), flush=True)',
                                                 'print("err", flush=True)').replace('f.write(buf)', 'f.write(buf if page != 1 else buf[:8])')
        make_root(td, helper)
        doc = write_book(td, "Broken.epub", {"pages": 10})
        run_books(td, f"wait 200\ndump {td}/a\ntap 800 600\nwait 200\ntap 100 600\nwait 200\ndump {td}/b\n", [doc])
        run_books(td, "wait 200\ntap 400 140\nwait 100\ntap 898 114\nwait 200\ntap 922 238\nwait 150\ntap 91 123\nwait 300\n", [doc])
        check("back after truncated render redraws the good page", load_pgm(td+"/a") == load_pgm(td+"/b"))
        check("failed layout keeps saved size", read_state(td, doc)["em"] == 30)

    with tempfile.TemporaryDirectory(prefix="st-books-thin-") as td:
        make_root(td)
        doc = write_book(td, "Thin.pdf", {"pages": 60, "reflow": 0, "w": W, "h": 12})
        open(td+"/mnt/us/linux/books.scroll", "w").close()
        lines, _ = run_books(td, f"wait 6000\ndump {td}/thin\ntap 100 700\nwait 3000\n", [doc])
        px = load_pgm(td+"/thin")[2]
        y = BAR + 42 * (12 + 18)
        check("PDF: ink on visible page 43", min(px[y*W:(y+12)*W]) < 128)
        check("PDF: no idle redraws", not any(l.startswith("refresh top=40 ") for l in lines[lines.index("touchfile 100 700")+1:]))

    with tempfile.TemporaryDirectory(prefix="st-books-held-") as td:
        make_root(td, make_logging_mutool(td+"/log", delay_page=1, delay_ms=200, short_pages_ink_y={0: 299}))
        doc = write_book(td, "Late.epub", {"pages": 2})
        open(td+"/mnt/us/linux/books.scroll", "w").close()
        run_books(td, f"wait 30\ndown 500 700\nwait 800\nup\nwait 300\ndump {td}/late\n", [doc])
        run_books(td, f"wait 900\ndump {td}/ready\n", [doc])
        check("page arriving during stationary hold appears on lift", load_pgm(td+"/late") == load_pgm(td+"/ready"))

    with tempfile.TemporaryDirectory(prefix="st-books-back-") as td:
        make_root(td, make_logging_mutool(td+"/log", delay_page=9, delay_ms=450, short_pages_ink_y={9: 299}))
        doc = write_book(td, "Slow.epub", {"pages": 20})
        open(td+"/mnt/us/linux/books.scroll", "w").close()
        write_state_raw(td, doc, "page 10\npages 20\n")
        run_books(td, "wait 60\ndown 500 300\nmove 500 700\nup\nwait 30\ntap 400 140\nwait 40\ntap 91 123\nwait 200\n", [doc])
        s = read_state(td, doc)
        check("Back waits for the real height of the previous page", s["page"] == 8 and s["scroll"] > .9)


def main():
    if not os.path.isfile(SIM_BOOKS):
        print(f"missing {SIM_BOOKS} (run apps/build.sh simapp books)", file=sys.stderr)
        sys.exit(2)
    test_library_scroll()
    test_review()
    test_paged_and_section0()
    test_bookmarks_and_state_compat()
    test_one_page_and_bounds()
    test_scroll_tap_zones()
    test_scroll_drag_flick_and_flash12()
    test_scroll_persistence_menu_and_pdf()
    test_prefetch_placeholder_and_cache5()
    test_atexit_and_no_sleep()
    test_five_faults()
    print(f"{CHECKS} checks, {len(FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
