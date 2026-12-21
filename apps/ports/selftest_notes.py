#!/usr/bin/env python3
"""Self-tests for Notes port (SPEC-1B sections 0 & 2, SPEC-keys.md, SPEC-1A, keys.patch).

    python3 apps/ports/selftest_notes.py

Standard library only. Uses only SIM_ROOT temp directories.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(HERE)
ROOT = os.path.dirname(APPS)
SIM_NOTES = os.path.join(APPS, "out", "sim-notes")
SHELL_DIR = os.path.join(ROOT, "desk", "out")

W, H, BAR = 1072, 1448, 40
MAXTEXT = 16384
KEY_RE = re.compile(r"^key (\S+) (\d+) (\d+) (\d+) (\d+)$")
REFRESH_RE = re.compile(r"^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(\w+) full=([01]) wait=([01])$")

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


def make_root(td):
    for rel in ("bin", "tmp", "etc", "run", "proc", "sys", "mnt/us/notes", "mnt/us/linux", "mnt/us/screenshots"):
        os.makedirs(os.path.join(td, rel), exist_ok=True)
    return os.path.join(td, "mnt/us/notes")


def run_notes(script, sim_root, expected_rc=0, extra_env=None):
    env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=sim_root)
    if extra_env:
        env.update(extra_env)
    p = subprocess.run([SIM_NOTES], input=script, text=True, capture_output=True, env=env, timeout=30)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check("sim-notes: exit code", p.returncode == expected_rc, expected_rc, p.returncode)
    bad = any(k in p.stderr for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
    check("sim-notes: no sanitizer error", not bad, "clean", p.stderr.strip()[:200])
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
        elif ch == "\n":
            out.append(tap_key(km, "return"))
        elif "A" <= ch <= "Z":
            out.append(tap_key(km, "shift"))
            out.append(tap_key(km, ch.lower()))
        else:
            out.append(tap_key(km, ch))
    return "".join(out)


def get_keyboard_map():
    with tempfile.TemporaryDirectory(prefix="st-notes-km-") as td:
        ndir = make_root(td)
        open(os.path.join(ndir, "a.txt"), "w").write("hello")
        lines, _ = run_notes("wait 100\ntap 400 300\nwait 100\nkeys\n", td)
        blocks = parse_key_blocks(lines)
        check("kb: keys block reported", len(blocks) == 1 and len(blocks[0]) >= 35, ">= 35", len(blocks[0]) if blocks else 0)
        heights = {b - t + 1 for _, l, t, r, b in blocks[0]}
        check("kb: key height is 96", heights == {96}, {96}, heights)
        km = kmap_of(blocks[0])
        for req in ("space", "del", "return", "shift", "?123", "1", "5", "a", "q"):
            check(f"kb: has key {req}", req in km)
        return km


# Real coordinates (app y + 40):
BACK = (90, 123)
DEL = (905, 135)
ROW0 = (400, 300)
NEW_BTN = (888, 120)
HOME_SWIPE = "swipe 500 1430 500 1250 100\nwait 200\n"  # no bar in apps: Home by the bottom edge
# Space bar with KEY_H=96: real y = 1318..1413.
# Real y = 1335 is on space bar and < 1350 (immediate app finger).
# Real y = 1390 is on space bar and in 1350..1417 (Home flick zone when kb_open=1).


def test_utf8_wrap_cursor_and_space(km):
    sx = (km["space"][0] + km["space"][2]) // 2
    sy_top = km["space"][1] + 10  # real y ~ 1336 (< 1350, not held)
    sy_bot = km["space"][3] - 20  # real y ~ 1393 (in 1350..1417, held when kb_open=1)

    # 1. UTF-8 cursor editing around accents & 4-byte emoji
    with tempfile.TemporaryDirectory(prefix="st-notes-utf8-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "utf8.txt")
        initial = (
            "Line one has café naïve résumé and an emoji 😀 right here in the middle of a sentence that wraps neatly across lines.\n"
            "Short\n"
            "Third line has — dashes, über, 🚀 rocket, and plenty of words so that it definitely wraps onto another visual line too.\n"
            "Tail é😀end"
        )
        open(p, "wb").write(initial.encode("utf-8"))
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            f"down {sx} {sy_top}\nwait 30\nmove {sx - 72} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "del")
            + tap_key(km, "x")
            + f"down {sx} {sy_top}\nwait 30\nmove {sx - 48} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "y")
            + f"down {sx} {sy_top}\nwait 30\nmove {sx - 24} {sy_top}\nwait 30\nmove {sx + 24} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "del")
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td)
        raw = open(p, "rb").read()
        try:
            got = raw.decode("utf-8")
            valid = True
        except UnicodeDecodeError:
            got, valid = "", False
        check("utf8: result is valid UTF-8", valid)
        exp = initial[:-len("Tail é😀end")] + "Tail yxend"
        check("utf8: exact edit around accents & 4-byte emoji", got == exp, exp[-25:], got[-25:])

    # 2. Cursor up/down preserving goal_x across short line + tap in text
    with tempfile.TemporaryDirectory(prefix="st-notes-lines-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "lines.txt")
        open(p, "w").write("0123456789abcdefghij\nhi\n0123456789ABCDEFGHIJ")
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            f"down {sx} {sy_top}\nwait 30\nmove {sx} {sy_top - 36}\nwait 30\nmove {sx} {sy_top - 72}\nwait 30\nup\nwait 80\n"
            + tap_word(km, "Z")
            + "tap 60 295\nwait 80\n"
            + tap_key(km, "q")
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td)
        got = open(p).read()
        exp = "0123456789abcdefghijZ\nqhi\n0123456789ABCDEFGHIJ"
        check("cursor: up across short line kept goal_x & tap placed cursor", got == exp, exp, got)

    # 3. Space bar: roll-at-lift sends NO cursor key & NO space; ink_late_move DOES move cursor;
    #    tiny move types space; slide+return no space; >180px slide no Back; ?123 layer works!
    with tempfile.TemporaryDirectory(prefix="st-notes-space-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "space.txt")
        open(p, "w").write("line0\nabcdef")
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            # (a) Roll-at-lift at sy_top (< 1350): move + up in SAME read (no wait!) -> NO cursor key, NO space!
            f"down {sx} {sy_top}\nwait 30\nmove {sx - 48} {sy_top}\nup\nwait 80\n"
            + tap_key(km, "x")  # must append at very end ("abcdefx"), proving roll-at-lift did NOT move left!
            # (b) Quick short upward slide at sy_bot (1350..1417, < 250ms, Up=50 < 120):
            #     shell delivers EV_DOWN + EV_MOVE + EV_TAP with ink_late_move=1 -> MUST move UP to line0!
            + f"down {sx} {sy_bot}\nwait 30\nmove {sx} {sy_bot - 50}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "y")  # must land on line0 ("line0y\nabcdefx")!
            # (c) Slow upward drag from sy_bot (> 250ms, Up=150) -> NOT Go Home, moves up/stays in editor
            + f"swipe {sx} {sy_bot} {sx} {sy_bot - 150} 350\nwait 80\n"
            # (d) Move down to line 1, slide right 220px (not Back!), tiny move types space, ?123 slide left 1 + '1'
            + f"down {sx} {sy_top}\nwait 30\nmove {sx} {sy_top + 40}\nwait 30\nup\nwait 80\n"
            + f"down {sx - 100} {sy_top}\nwait 30\nmove {sx + 120} {sy_top}\nwait 30\nup\nwait 80\n"
            + f"down {sx} {sy_top}\nwait 30\nmove {sx + 10} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "?123")
            + f"down {sx} {sy_top}\nwait 30\nmove {sx - 24} {sy_top}\nwait 30\nup\nwait 80\n"
            + tap_key(km, "1")
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td)
        got = open(p).read()
        exp = "line0y\nabcdefx1 "
        check("space: roll-at-lift ignored, ink_late_move honored, slow-up not Home, ?123 slide", got == exp, exp, got)


def test_tap_toggle_keys_and_scroll(km):
    # KB_TOP (real) = km["5"][1] = 942; KB_BORDER (real) = 920; guard band = 896..919
    kb_border_real = km["5"][1] - 22
    k5x, k5y = center(km["5"])

    # 1. No swipe hides keys; tap outside (below last line, left/right margins, header) closes keys;
    #    guard band keeps keys open; tap in text keeps keys open; with keys closed, tap bottom opens
    #    and leaves cursor, tap in text places cursor and opens, tap above border outside text does nothing!
    with tempfile.TemporaryDirectory(prefix="st-notes-tog-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "tog.txt")
        open(p, "w").write("hello\nworld")
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            # (a) Swipe down 120px on row 0 '5' -> NO LONGER hides keys; types '5'!
            f"swipe {k5x} {k5y} {k5x} {k5y + 120} 80\nwait 80\nkeys\n"
            # (b) Tap in 24px guard band (kb_border_real - 10) -> keys STAY OPEN! The quick row covers
            #     this strip, so the tap types its quick key ("'") and we delete that again.
            f"tap 500 {kb_border_real - 10}\nwait 80\nkeys\n"
            + tap_key(km, "del")
            # (c) Tap into text (line 0 start: real (60, 240)) -> places cursor, keys STAY OPEN!
            + "tap 60 240\nwait 80\nkeys\n"
            # (d) Tap below last text line (real y=600 < kb_border_real - 24) -> CLOSES keys!
            "tap 400 600\nwait 80\nkeys\n"
            # (e) Keys closed: tap free area above border (real y=600) -> STAYS CLOSED!
            "tap 400 600\nwait 80\nkeys\n"
            # (f) Keys closed: tap at bottom (real y = kb_border_real + 100) -> OPENS keys, LEAVES cursor at line 0 start!
            f"tap 500 1330\nwait 80\nkeys\n"
            + tap_key(km, "a")  # must insert at line 0 start -> "ahello\nworld5"!
            # (g) Tap left margin (x=20, y=240) -> CLOSES keys!
            + "tap 20 240\nwait 80\nkeys\n"
            # (h) Tap into text (line 1 start: real (60, 295)) while closed -> places cursor AND OPENS keys!
            + "tap 60 295\nwait 80\nkeys\n"
            + tap_key(km, "b")  # must insert at line 1 start -> "ahello\nbworld5"!
            # (i) Tap right margin (x=1050, y=240) -> CLOSES keys!
            + "tap 1050 240\nwait 80\nkeys\n"
            # (j) Open from bottom, then tap header away from buttons (real x=450, y=130) -> CLOSES keys!
            + f"tap 500 1330\nwait 80\n"
            + "tap 350 130\nwait 80\nkeys\n"
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        lines, _ = run_notes(script, td)
        blocks = parse_key_blocks(lines)
        check("toggle: got 10 keys blocks", len(blocks) == 10, 10, len(blocks))
        if len(blocks) == 10:
            check("toggle: swipe down on row 0 kept keys open", len(blocks[0]) >= 35)
            check("toggle: guard band tap kept keys open", len(blocks[1]) >= 35)
            check("toggle: tap in text kept keys open", len(blocks[2]) >= 35)
            check("toggle: tap below last line closed keys", len(blocks[3]) == 0)
            check("toggle: tap free area above border kept keys closed", len(blocks[4]) == 0)
            check("toggle: tap at bottom opened keys", len(blocks[5]) >= 35)
            check("toggle: tap in left margin closed keys", len(blocks[6]) == 0)
            check("toggle: tap in text while closed opened keys", len(blocks[7]) >= 35)
            check("toggle: tap in right margin closed keys", len(blocks[8]) == 0)
            check("toggle: tap in header away from buttons closed keys", len(blocks[9]) == 0)
        got = open(p).read()
        check("toggle: swipe typed '5', bottom-open kept cursor, text-tap moved cursor", got == "ahello\nbworld5", "ahello\nbworld5", got)

    # 2. Long note (30 lines): drag scrolls without toggling keys; bottom tap with keys closed
    #    opens keys and leaves cursor even when text covers the bottom; ink_set_kb_open(0) enables slow bottom Home swipe!
    with tempfile.TemporaryDirectory(prefix="st-notes-long-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "long.txt")
        open(p, "w").write("\n".join(f"Row {i:02d} text" for i in range(30)))
        d_init = os.path.join(td, "init.pgm")
        d_scrl = os.path.join(td, "scrl.pgm")
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 150\ndump {d_init}\n"
            "swipe 500 300 500 840 120\nwait 100\n"
            "swipe 500 300 500 840 120\nwait 100\n"
            "swipe 500 300 500 840 120\nwait 100\n"
            f"dump {d_scrl}\nkeys\n"
            # Tap line 0 start (app y=200 -> real 240, x=60)
            "tap 60 240\nwait 80\n"
            # Close keys via left margin tap (text now fills whole screen including bottom!)
            "tap 20 300\nwait 80\nkeys\n"
            # Tap in the bottom strip (real y=1330, over a text line) -> opens keys & LEAVES cursor at line 0 start!
            "tap 400 1330\nwait 80\nkeys\n"
            + tap_key(km, "a")
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        lines, _ = run_notes(script, td)
        px0 = load_pgm(d_init)[2]
        px1 = load_pgm(d_scrl)[2]
        check("scroll: drag changed text pixels", crop_diff(px0, px1, 50, 220, 1020, 880) > 10000)
        blocks = parse_key_blocks(lines)
        check("scroll: drag did not close keys", len(blocks) == 3 and len(blocks[0]) >= 35 and len(blocks[1]) == 0 and len(blocks[2]) >= 35)
        check("scroll: bottom tap on long note left cursor at line 0", open(p).read().startswith("aRow 00"))


def test_hold_delete(km):
    dl, dt, dr, db = km["del"]
    dx, dy = center(km["del"])

    # 1. Tap < 400ms (300ms) -> 1 delete; hold 600ms (400, 480, 560 -> 3 deletes, whole UTF-8!)
    with tempfile.TemporaryDirectory(prefix="st-notes-hdel1-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "h1.txt")
        open(p, "wb").write("abcé😀zQ".encode("utf-8"))
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            # Hold 300ms (< 400ms) -> 1 delete at lift ('Q' gone)
            f"down {dx} {dy}\nwait 300\nup\nwait 80\n"
            # Hold 600ms -> deletes at 400 ('z'), 480 ('😀' 4 bytes), 560 ('é' 2 bytes); lift at 600 sends nothing!
            f"down {dx} {dy}\nwait 600\nup\nwait 80\n"
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td)
        got = open(p, "rb").read().decode("utf-8")
        check("hold-del: 300ms=1 del, 600ms=3 whole UTF-8 dels, none at lift", got == "abc", "abc", got)

    # 2. Batched A2 refreshes: hold 1000ms (8 deletes: 400..960) -> strictly fewer than 8 A2 refreshes in text area!
    with tempfile.TemporaryDirectory(prefix="st-notes-hdel2-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "h2.txt")
        open(p, "w").write("0123456789ABCDEF")
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            f"keys\n"
            f"down {dx} {dy}\nwait 1000\nup\nwait 80\n"
            f"keys\n"
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        lines, _ = run_notes(script, td)
        # Count text-area A2 refreshes (top=220 = ED_Y+10+BAR) between the two `keys end` markers
        idx = [i for i, l in enumerate(lines) if l == "keys end"]
        mid = lines[idx[0] : idx[1]] if len(idx) >= 2 else []
        text_a2 = [l for l in mid if l.startswith("refresh top=220 ") and " wf=A2 " in l]
        got = open(p).read()
        check("hold-del: 1000ms deleted 8 chars", got == "01234567", "01234567", got)
        check("hold-del: multiple deletions share one A2 refresh", 1 <= len(text_a2) <= 5, "1..5 A2 refreshes", len(text_a2))

    # 3. Roll < 24px continues repeat; roll >= 24px stops repeat FOR GOOD (even if returning);
    #    roll >= 24px BEFORE 400ms prevents repeat and still deletes 1 at lift!
    with tempfile.TemporaryDirectory(prefix="st-notes-hdel3-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "h3.txt")
        open(p, "w").write("abcdefghij")
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            # Roll 15px outside left edge of del (dl - 15, < 24px) at 200ms -> repeat still fires at 400, 480 (2 dels)!
            # Then roll 30px outside (dl - 30, >= 24px) at 520ms -> stops for good; move back at 600ms, lift at 800ms -> STILL only 2 dels!
            f"down {dx} {dy}\nwait 200\nmove {dl - 15} {dy}\nwait 320\nmove {dl - 30} {dy}\nwait 80\nmove {dx} {dy}\nwait 200\nup\nwait 80\n"
            # Roll >= 24px at 200ms (< 400ms), hold to 700ms, lift -> no repeat, 1 del at lift!
            + f"down {dx} {dy}\nwait 200\nmove {dl - 30} {dy}\nwait 500\nup\nwait 80\n"
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td)
        got = open(p).read()
        check("hold-del: roll <24px continues, >=24px stops for good, early roll = 1 tap", got == "abcdefg", "abcdefg", got)

    # 4. Hold del at start of text (past empty) + 3-finger screenshot stops repeat!
    with tempfile.TemporaryDirectory(prefix="st-notes-hdel4-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "h4.txt")
        open(p, "w").write("abcdef")
        shot_dir = os.path.join(td, "mnt/us/screenshots")
        # Hold del -> fires at 400, 480 (2 dels: 'f', 'e'), then 2 more fingers land at 510ms & all 3 swipe down -> stops repeat!
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            f"slot 0\ndown {dx} {dy}\nwait 510\n"
            "slot 1\ndown 300 400\nslot 2\ndown 600 400\nwait 30\n"
            f"slot 0\nmove {dx} {dy + 110}\nslot 1\nmove 300 520\nslot 2\nmove 600 520\nwait 400\n"
            "slot 0\nup\nslot 1\nup\nslot 2\nup\nwait 400\n"
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td, extra_env={"INK_SHOT_DIR": shot_dir})
        got = open(p).read()
        check("hold-del: 3-finger screenshot stopped repeat cleanly", got == "abcd", "abcd", got)


def test_empty_and_size_limits(km):
    sx = (km["space"][0] + km["space"][2]) // 2
    sy_top = km["space"][1] + 10
    with tempfile.TemporaryDirectory(prefix="st-notes-lim-") as td:
        ndir = make_root(td)
        old_t = 1700000000

        pe = os.path.join(ndir, "empty.txt")
        open(pe, "wb").write(b"")
        os.utime(pe, (old_t, old_t))
        script = (
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            + tap_key(km, "del")
            + f"down {sx} {sy_top}\nwait 30\nmove {sx - 48} {sy_top}\nwait 30\nup\nwait 80\n"
            + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script, td)
        check("empty: untouched (exists, 0 bytes, same mtime)",
              os.path.isfile(pe) and os.path.getsize(pe) == 0 and int(os.stat(pe).st_mtime) == old_t)

        before = set(os.listdir(ndir))
        script_new = (
            f"wait 100\ntap {NEW_BTN[0]} {NEW_BTN[1]}\nwait 100\ntap {BACK[0]} {BACK[1]}\nwait 100\n"
            f"tap {NEW_BTN[0]} {NEW_BTN[1]}\nwait 100\n" + tap_key(km, "a") + tap_key(km, "del") + f"tap {BACK[0]} {BACK[1]}\nwait 100\n"
        )
        run_notes(script_new, td)
        check("empty: blank new note creates no file", set(os.listdir(ndir)) == before)

        os.unlink(pe)
        pmax = os.path.join(ndir, "max.txt")
        data_max = ("abcdefghij\n" * 1500).encode("ascii")[: MAXTEXT - 1]
        open(pmax, "wb").write(data_max)
        os.utime(pmax, (old_t, old_t))
        run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "a") + f"tap {BACK[0]} {BACK[1]}\nwait 100\n", td)
        check("maxtext-1: full-buffer key ignored, bytes & mtime unchanged",
              open(pmax, "rb").read() == data_max and int(os.stat(pmax).st_mtime) == old_t)
        run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "del") + tap_key(km, "z") + f"tap {BACK[0]} {BACK[1]}\nwait 100\n", td)
        check("maxtext-1: edited stays MAXTEXT-1 bytes", open(pmax, "rb").read() == data_max[:-1] + b"z")

        os.unlink(pmax)
        pbig = os.path.join(ndir, "big.txt")
        data_big = ("Long café line 😀 0123456789\n" * 800).encode("utf-8")
        open(pbig, "wb").write(data_big)
        os.utime(pbig, (old_t, old_t))
        d_ro = os.path.join(td, "ro.pgm")
        lines_ro, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\nkeys\ndump {d_ro}\n"
            f"tap 400 500\nwait 80\ntap 500 1100\nwait 80\nkeys\ntap {BACK[0]} {BACK[1]}\nwait 100\n",
            td,
        )
        bro = parse_key_blocks(lines_ro)
        check("readonly: keyboard never opens on text or bottom tap", len(bro) == 2 and len(bro[0]) == 0 and len(bro[1]) == 0)
        px_ro = load_pgm(d_ro)[2]
        banner_dark = sum(1 for y in range(210, 256) for x in range(56, 800) if px_ro[y * W + x] < 0xA0)
        check("readonly: banner drawn", banner_dark > 200)
        check("readonly: file untouched (bytes & mtime)", open(pbig, "rb").read() == data_big and int(os.stat(pbig).st_mtime) == old_t)

        os.unlink(pbig)
        p16k = os.path.join(ndir, "exact16k.txt")
        data_16k = b"x" * MAXTEXT
        open(p16k, "wb").write(data_16k)
        os.utime(p16k, (old_t, old_t))
        l16, _ = run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\nkeys\ntap {BACK[0]} {BACK[1]}\nwait 100\n", td)
        b16 = parse_key_blocks(l16)
        check("readonly(MAXTEXT): 16384-byte file opens read-only & untouched",
              len(b16) == 1 and len(b16[0]) == 0 and open(p16k, "rb").read() == data_16k and int(os.stat(p16k).st_mtime) == old_t)


def test_delete_sure_and_save_failure(km):
    # 1. Delete with "Sure?" (5s) + drag cancel
    with tempfile.TemporaryDirectory(prefix="st-notes-del-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "delme.txt")
        open(p, "w").write("keep me first")
        d0, d1, d2 = [os.path.join(td, f"d{i}.pgm") for i in range(3)]
        run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\ndump {d0}\n"
            f"swipe {DEL[0]} {DEL[1]} {DEL[0] - 40} {DEL[1]} 60\nwait 100\n"
            f"tap {DEL[0]} {DEL[1]}\nwait 100\ndump {d1}\n"
            f"wait 5500\ndump {d2}\n"
            f"tap {DEL[0]} {DEL[1]}\nwait 100\ntap 300 240\nwait 100\n"
            f"tap {BACK[0]} {BACK[1]}\nwait 100\n",
            td,
        )
        check("delete: file survived drag, 5s timeout, and disarm", os.path.isfile(p))
        p0, p1, p2 = [load_pgm(d)[2] for d in (d0, d1, d2)]
        check("delete: 'Sure?' inverted button", crop_diff(p0, p1, 796, 80, 1016, 160) > 5000)
        check("delete: reverted pixel-exact after 5s", crop_diff(p0, p2, 796, 80, 1016, 160) == 0)
        run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\ntap {DEL[0]} {DEL[1]}\nwait 1000\ntap {DEL[0]} {DEL[1]}\nwait 100\n", td)
        check("delete: second tap within 5s deleted file", not os.path.exists(p))

    # 2. Save failure (no write permission on DIR_NOTES):
    #    1st Back shows toast & stays in editor; after >5s toast clears & still needs 2 Backs within 5s;
    #    2nd Back within 5s leaves without saving; forced end (Go Home exit 13 / Restart exit 11) does not block!
    with tempfile.TemporaryDirectory(prefix="st-notes-sfail-") as td:
        ndir = make_root(td)
        p = os.path.join(ndir, "rodir.txt")
        open(p, "w").write("original")
        d_pre = os.path.join(td, "pre.pgm")
        d_err = os.path.join(td, "err.pgm")
        d_clr = os.path.join(td, "clr.pgm")
        os.chmod(ndir, 0o555)
        try:
            script = (
                f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
                + tap_key(km, "x")
                + f"wait 800\ndump {d_pre}\n"
                # 1st Back fails -> stays in editor (keys open!) with error toast
                + f"tap {BACK[0]} {BACK[1]}\nwait 150\nkeys\ndump {d_err}\n"
                # Wait > 5s -> toast clears, disarm leave_armed
                + f"wait 5500\ndump {d_clr}\n"
                # Back again (>5s later) -> STILL stays in editor!
                + f"tap {BACK[0]} {BACK[1]}\nwait 150\nkeys\n"
                # 2nd Back within 5s -> leaves editor WITHOUT saving (back to list, keys=0!)
                + f"wait 500\ntap {BACK[0]} {BACK[1]}\nwait 150\nkeys\n"
            )
            lines, _ = run_notes(script, td)
            bl = parse_key_blocks(lines)
            check("save-fail: stayed in editor on 1st Back & after 5s, left on 2nd Back within 5s",
                  len(bl) == 3 and len(bl[0]) >= 35 and len(bl[1]) >= 35 and len(bl[2]) == 0)
            px_pre, px_err, px_clr = [load_pgm(d)[2] for d in (d_pre, d_err, d_clr)]
            # Toast is at app y=619..799 -> real y=659..839
            check("save-fail: error toast drawn on 1st Back", crop_diff(px_pre, px_err, 80, 659, 990, 839) > 10000)
            check("save-fail: error toast cleared after 5s", crop_diff(px_pre, px_clr, 80, 659, 990, 839) == 0)
            check("save-fail: original file untouched", open(p).read() == "original")

            # Forced end (Go Home exit 13 via Alpine tap) while save fails: tries once and exits 13 without blocking!
            lines13, _ = run_notes(
                f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "x") + HOME_SWIPE,
                td,
                expected_rc=13,
            )
            check("save-fail: forced Go Home exited 13 without blocking", lines13[-1] == "exit 13")
        finally:
            os.chmod(ndir, 0o755)


def test_list_remove(km):
    with tempfile.TemporaryDirectory(prefix="st-notes-rm-") as td:
        ndir = make_root(td)
        a, b = os.path.join(ndir, "a.txt"), os.path.join(ndir, "b.txt")
        open(a, "w").write("first note")
        open(b, "w").write("second note")
        os.utime(a, (1000, 1000))
        os.utime(b, (2000, 2000))
        run_notes(f"wait 100\ndown 400 300\nwait 700\nup\nwait 200\ntap 871 575\nwait 200\n", td)
        check("list remove: Cancel keeps both notes", os.path.isfile(a) and os.path.isfile(b))
        run_notes(f"wait 100\ndown 400 480\nwait 700\nup\nwait 200\ntap 649 759\nwait 200\n", td)
        left = sorted(f for f in os.listdir(ndir) if f.endswith(".txt"))
        check("list remove: the box belongs to the held row", left == ["b.txt"], ["b.txt"], left)
        run_notes(f"wait 100\ndown 400 300\nwait 700\nup\nwait 200\ntap 649 575\nwait 200\n", td)
        left = sorted(f for f in os.listdir(ndir) if f.endswith(".txt"))
        check("list remove: Remove removes the last note", left == [], [], left)


def test_save_paths_go_home_and_autosave(km):
    sx = (km["space"][0] + km["space"][2]) // 2
    sy_top = km["space"][1] + 10
    sy_bot = km["space"][3] - 20

    with tempfile.TemporaryDirectory(prefix="st-notes-save-") as td:
        ndir = make_root(td)
        old_t = 1700000000
        p = os.path.join(ndir, "ways.txt")
        open(p, "w").write("v0")

        # 1. Swipe-right Back saves
        lsw, _ = run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "1") + "swipe 60 400 440 400 100\nwait 100\nkeys\n", td)
        check("save: swipe-right Back saved & returned to list", open(p).read() == "v01" and len(parse_key_blocks(lsw)[0]) == 0)

        # 2. Power button saves, sleeps, wakes in editor
        lpw, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "2") + "wake 5000\npower\nwait 7000\n" + tap_key(km, "3") + f"tap {BACK[0]} {BACK[1]}\nwait 100\n",
            td,
        )
        check("power: slept, woke in editor, saved both edits", "sleep" in lpw and "wake" in lpw and open(p).read() == "v0123")

        # 3. Control Panel Restart (exit 11) -> atexit saves
        lrst, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "4") + "swipe 900 20 900 320 200\nwait 150\ntap 660 430\nwait 150\ntap 660 430\nwait 150\n",
            td,
            expected_rc=11,
        )
        check("atexit: Restart (exit 11) saved", lrst[-1] == "exit 11" and open(p).read() == "v01234")

        # 4. Real Go Home (exit 13) via Alpine tap -> atexit saves!
        l13a, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "5") + HOME_SWIPE,
            td,
            expected_rc=13,
        )
        check("atexit: Go Home via the bottom edge (exit 13) saved", l13a[-1] == "exit 13" and open(p).read() == "v012345")
        open(p, "w").write("v012345")
        ltop, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "9") + "tap 80 20\nwait 500\n",
            td,
        )
        check("no bar: a tap in the top rows does not leave the editor (exit 13)", ltop[-1:] != ["exit 13"] and ltop[-1:] == ["end"], (ltop[-3:], open(p).read()))
        open(p, "w").write("v012345")  # the 9 was saved at the end of that run

        # 5. Real Go Home (exit 13) via quick bottom flick with keys OPEN (ink_set_kb_open(1)) -> atexit saves!
        l13b, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "6") + f"swipe {sx} {sy_bot} {sx} {sy_bot - 160} 100\nwait 200\n",
            td,
            expected_rc=13,
        )
        check("atexit: Go Home via quick flick with keys open (exit 13) saved", l13b[-1] == "exit 13" and open(p).read() == "v0123456")

        # 6. Real Go Home (exit 13) via slow bottom swipe with keys CLOSED (ink_set_kb_open(0)) -> atexit saves!
        l13c, _ = run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "7") + "tap 400 600\nwait 100\nswipe 500 1420 500 1200 350\nwait 200\n",
            td,
            expected_rc=13,
        )
        check("atexit: Go Home via slow bottom swipe with keys closed (exit 13) saved", l13c[-1] == "exit 13" and open(p).read() == "v01234567")

        # 7. No write without change + 10 s autosave + no leftover temp files
        open(p, "w").write("unchanged")
        os.utime(p, (old_t, old_t))
        run_notes(
            f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n"
            f"down {sx} {sy_top}\nwait 30\nmove {sx - 48} {sy_top}\nwait 30\nup\nwait 80\n"
            "wake 2000\npower\nwait 15000\n"
            f"tap {BACK[0]} {BACK[1]}\nwait 100\n",
            td,
        )
        check("no-write: bytes & mtime unchanged after move+sleep+15s+Back", open(p).read() == "unchanged" and int(os.stat(p).st_mtime) == old_t)

        os.utime(p, (old_t, old_t))
        run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "a") + "wait 5000\n" + tap_key(km, "del") + f"tap {BACK[0]} {BACK[1]}\nwait 100\n", td)
        check("autosave: did NOT write at 5s", int(os.stat(p).st_mtime) == old_t)

        os.utime(p, (old_t, old_t))
        run_notes(f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "a") + "wait 11000\n" + tap_key(km, "del") + f"tap {BACK[0]} {BACK[1]}\nwait 100\n", td)
        check("autosave: fired after 10s", int(os.stat(p).st_mtime) != old_t and open(p).read() == "unchanged")

        leftovers = [f for f in os.listdir(ndir) if f.startswith(".") or f.endswith(".tmp")]
        check("atomic: no leftover temp files", not leftovers, [], leftovers)


def test_rescue_long_name(km):
    with tempfile.TemporaryDirectory(prefix="st-notes-rescue-") as td:
        ndir = make_root(td)
        os.makedirs(os.path.join(td, "root"), exist_ok=True)
        name = "a" * 251 + ".txt"
        p = os.path.join(ndir, name)
        open(p, "wb").write(b"original")
        os.chmod(ndir, 0o555)
        try:
            run_notes(
                f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "x")
                + HOME_SWIPE,
                td,
                expected_rc=13,
            )
        finally:
            os.chmod(ndir, 0o755)
        rd = os.path.join(td, "root/notes-unsaved")
        files = sorted(os.listdir(rd)) if os.path.isdir(rd) else []
        got = open(os.path.join(rd, name), "rb").read() if name in files else None
        check("rescue-long: 255-byte note name is rescued on exit 13", got == b"originalx" and files == [name], (files, got))


def test_sigterm_while_waiting(km):
    def one(tag, script, settle, file_name=None):
        with tempfile.TemporaryDirectory(prefix="st-notes-term-") as td:
            ndir = make_root(td)
            if file_name:
                open(os.path.join(ndir, file_name), "wb").write(b"original")
            env = dict(os.environ, INK_SHELL_DIR=SHELL_DIR, SIM_ROOT=td, SIM_REALTIME="1")
            p = subprocess.Popen([SIM_NOTES], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
            p.stdin.write(script)
            p.stdin.close()
            time.sleep(settle)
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
            check(f"{tag}: alive before SIGTERM", alive)
            check(f"{tag}: ends within 1 s after SIGTERM", ended and rc == 0, (rc, err[-200:]))
            if file_name:
                got = open(os.path.join(ndir, file_name), "rb").read()
                check(f"{tag}: unsaved edit saved on SIGTERM", got == b"originalx", got)
            check(f"{tag}: no sanitizer error", not any(k in err for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:")), err[-200:])

    one("sigterm-list", "wait 5000\n", 0.5)
    one("sigterm-editor", f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\n" + tap_key(km, "x") + "wait 10000\n", 1.2, "a.txt")


def main():
    if not os.path.isfile(SIM_NOTES):
        print("missing " + SIM_NOTES, file=sys.stderr)
        sys.exit(2)
    km = get_keyboard_map()
    test_utf8_wrap_cursor_and_space(km)
    test_tap_toggle_keys_and_scroll(km)
    test_hold_delete(km)
    test_empty_and_size_limits(km)
    test_delete_sure_and_save_failure(km)
    test_list_remove(km)
    test_save_paths_go_home_and_autosave(km)
    test_rescue_long_name(km)
    test_sigterm_while_waiting(km)
    print(f"{CHECKS} checks, {len(FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
