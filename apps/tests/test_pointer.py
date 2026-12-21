#!/usr/bin/env python3
"""Tests for the Mac's mouse pointer and keys in the shared shell (apps/SPEC-mackeys.md 3.1, 3.3).

Tests are written from the contract only.  They drive the Mac stand-ins
apps/out/sim-notes, sim-files, sim-web and sim-books, and write the Mac's lines
into $INK_SESSION_DIR/keys (a FIFO made by the shell).  The stand-ins run in
real time when a FIFO has to be written while they run; runs without a mouse
line are ordinary virtual-clock runs.

    python3 apps/tests/test_pointer.py [name ...]

Standard library only.  Prints failed checks and ends with "N checks, M failed".
"""
import atexit
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common
from common import W, H, BAR

ROOT = common.ROOT
APPS = common.APPS
SIM_DIR = common.SIM_DIR
WORK_BASE = os.environ.get("ALPINE_WORK") or os.path.join(ROOT, ".tmp")
os.makedirs(WORK_BASE, exist_ok=True)
WORK = tempfile.mkdtemp(prefix="pointer-", dir=WORK_BASE)
atexit.register(lambda: shutil.rmtree(WORK, ignore_errors=True))

GLANCE = bytes(134 * 400)  # 400 rows, all white: enough for a Glance sheet
SHELL = common.shell_copy(WORK, "shell")
SHELL_GLANCE = common.shell_copy(WORK, "shell-glance", glance=GLANCE)
FONTS = os.path.join(ROOT, "third_party", "inkwell-1.2.0", "fonts")
SIM_T0_S = 1797588720  # the stand-in's start (2026-12-18 10:12:00 UTC)
TAP_MS = 60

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


def sim(name):
    return os.path.join(SIM_DIR, f"sim-{name}")


def free_port():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


# ---- files, roots and deterministic app state ---------------------------------------------------------------------

def base_root(tag):
    root = tempfile.mkdtemp(prefix=f"{tag}-", dir=WORK)
    for rel in ("bin", "tmp", "etc", "run/own", "root/desk", "root/apps", "usr/local/bin",
                "mnt/us/documents", "mnt/us/notes", "mnt/us/sketches", "mnt/us/screenshots",
                "mnt/us/linux/reader", "mnt/us/saved", "dumps", "shots"):
        os.makedirs(os.path.join(root, rel), exist_ok=True)
    os.symlink(os.path.join(APPS, "sim", "fake-mutool.py"), os.path.join(root, "bin", "mutool"))
    return root


def put(root, rel, data, mtime=SIM_T0_S - 600):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode) as f:
        f.write(data)
    os.utime(path, (mtime, mtime))
    return path


def notes_root(tag, n=1, dark=False, first="old\n"):
    root = base_root(tag)
    if n == 1:
        put(root, "mnt/us/notes/note.txt", first, SIM_T0_S - 600)
    else:
        for i in range(n):
            put(root, f"mnt/us/notes/n{i:02d}.txt", f"Title {i:02d}\nBody line {i:02d}\n", SIM_T0_S - 600 - 60 * i)
    if dark:
        put(root, "run/own/dark", "1\n")
        put(root, "root/desk/dark", "1\n")
    return root


def files_root(tag, n=0):
    root = base_root(tag)
    for i in range(n):
        put(root, f"mnt/us/documents/f{i:02d}.txt", f"file {i:02d}\n", SIM_T0_S - 600 - 5 * i)
    return root


def books_root(tag, scroll=False):
    root = base_root(tag)
    put(root, "mnt/us/documents/alice.epub",
        '{"pages": 12, "reflow": 1, "title": "Alice in Wonderland", "author": "Lewis Carroll"}\n', SIM_T0_S - 600)
    if scroll:
        put(root, "mnt/us/linux/books.scroll", "", SIM_T0_S - 600)
    return root


def web_root(tag):
    return base_root(tag)


# ---- stand-in environment and dumps --------------------------------------------------------------------------------

def make_env(root, session, realtime=False, shell=None, extra=None):
    env = {k: v for k, v in os.environ.items()
           if k not in ("INK_NO_SHELL", "INK_BAR_STAYS", "INK_SESSION_DIR", "SIM_REALTIME", "INK_WEB_PORT")}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=shell or SHELL, INK_SESSION_DIR=session,
               INK_SHOT_DIR=os.path.join(root, "shots"), TZ="Asia/Kolkata",
               INK_WEB_PORT=str(free_port()))
    if os.path.isdir(FONTS):
        env["INK_SIM_FONTS"] = FONTS
    if realtime:
        env["SIM_REALTIME"] = "1"
    if extra:
        env.update(extra)
    return env


def dump_path(root, name):
    return os.path.join(root, "dumps", name + ".pgm")


def run_plain(app, root, script, tag=None, session=None, shell=None, timeout=20):
    """A run without a writer, on the virtual clock."""
    session = session or os.path.join(root, "run", "alpine")
    env = make_env(root, session, realtime=False, shell=shell)
    p = subprocess.run([sim(app)], input="\n".join(script) + "\n", text=True, capture_output=True,
                       env=env, cwd=root, timeout=timeout)
    if tag:
        err = p.stderr
        bad = any(k in err for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
        check(f"{tag}: baseline has no sanitizer report", not bad, "clean stderr", err[-200:])
        lines = p.stdout.splitlines()
        check(f"{tag}: baseline ends normally", p.returncode == 0 and lines[-1:] == ["end"],
              "rc 0, end", (p.returncode, lines[-1:]))
    return p


def load_dump(root, name):
    return common.load_pgm(dump_path(root, name))


def changed_dots(a, b):
    """Dots that differ: (x, y, value in a, value in b)."""
    out = []
    if a is None or b is None or a.w != b.w or a.h != b.h:
        return out
    for y in range(a.h):
        ra, rb = a.row(y), b.row(y)
        if ra == rb:
            continue
        for x, (va, vb) in enumerate(zip(ra, rb)):
            if va != vb:
                out.append((x, y, va, vb))
    return out


def same_dot_for_dot(tag, expected, got):
    if expected is None or got is None:
        return check(f"{tag}: both pictures exist", False, "two dumps", (expected is not None, got is not None))
    if expected.px == got.px:
        return check(f"{tag}: screen equals the run without the mouse, dot for dot", True)
    d = changed_dots(expected, got)
    first = d[0] if d else None
    return check(f"{tag}: screen equals the run without the mouse, dot for dot", False,
                 "no differing dots", f"{len(d)} dots differ, first {first}")


def pointer_info(tag, base, ptr, want=True):
    """Checks of a picture with the pointer against the same picture without it. Returns its box and dots."""
    if base is None or ptr is None:
        if want:
            check(f"{tag}: both pictures exist", False, "two dumps", (base is not None, ptr is not None))
        return None
    dots = changed_dots(base, ptr)
    if not check(f"{tag}: the pointer is visible (some dots differ)", len(dots) > 0, "> 0", len(dots)):
        return None
    check(f"{tag}: at most 24 x 36 dots differ", len(dots) <= 24 * 36, "<= 864", len(dots))
    bad = [d for d in dots if d[3] not in (0, 255)]
    check(f"{tag}: the differing dots are only black and white", not bad, "0 or 255", sorted({d[3] for d in dots})[:8])
    xs = [d[0] for d in dots]
    ys = [d[1] for d in dots]
    box = (min(xs), min(ys), max(xs), max(ys))
    w, h = box[2] - box[0] + 1, box[3] - box[1] + 1
    check(f"{tag}: the arrow is about 24 x 36 (at most)", w <= 24 and h <= 36, "w <= 24, h <= 36", (w, h))
    inside = all(0 <= x < W and 0 <= y < H for x, y in ((d[0], d[1]) for d in dots))
    check(f"{tag}: all pointer dots lie inside the screen", inside)
    return {"dots": dots, "count": len(dots), "box": box, "w": w, "h": h,
            "cx": (box[0] + box[2]) / 2.0, "cy": (box[1] + box[3]) / 2.0}


# ---- a live stand-in with a FIFO writer ----------------------------------------------------------------------------

class Live:
    def __init__(self, app, root, script, tag, shell=None, extra=None, session=None):
        self.tag, self.root = tag, root
        self.session = session or os.path.join(root, "run", "alpine")
        self.pipe = os.path.join(self.session, "keys")
        self.wfd = None
        self.proc = subprocess.Popen([sim(app)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, cwd=root,
                                     env=make_env(root, self.session, realtime=True, shell=shell, extra=extra))
        try:
            self.proc.stdin.write("\n".join(script) + "\n")
            self.proc.stdin.close()
        except OSError:
            pass

    def wait_pipe(self, timeout=0.9):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                st = os.stat(self.pipe)
                if stat.S_ISFIFO(st.st_mode):
                    return True
            except OSError:
                pass
            if self.proc.poll() is not None:
                return False
            time.sleep(0.005)
        return False

    def require_pipe(self, timeout=0.9):
        if self.wfd is not None:
            return True
        if not self.wait_pipe(timeout):
            check(f"{self.tag}: the shell makes and opens $INK_SESSION_DIR/keys for the Mac's lines",
                  False, "a FIFO at " + self.pipe, "not there (no mouse pointer yet?)")
            self.stop()
            return False
        try:
            self.wfd = os.open(self.pipe, os.O_WRONLY | os.O_NONBLOCK)
            return True
        except OSError as e:
            check(f"{self.tag}: the keys pipe can be opened for writing", False, "open", str(e))
            self.stop()
            return False

    def send(self, lines):
        if self.wfd is None and not self.require_pipe():
            return False
        data = ("\n".join(lines) + "\n").encode()
        try:
            while data:
                try:
                    n = os.write(self.wfd, data)
                    data = data[n:]
                except BlockingIOError:
                    time.sleep(0.002)
            return True
        except OSError as e:
            check(f"{self.tag}: a line can be written to the keys pipe", False, "write", str(e))
            return False

    def wait_dump(self, path, timeout=8.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if os.path.exists(path):
                d = common.load_pgm(path)
                if d is not None:
                    return d
            if self.proc.poll() is not None:
                # the stand-in may have written its last dump just before leaving
                if os.path.exists(path):
                    d = common.load_pgm(path)
                    if d is not None:
                        return d
                return None
            time.sleep(0.005)
        return None

    def got_dump(self, path, timeout=8.0):
        d = self.wait_dump(path, timeout)
        if d is None:
            state = f"exit {self.proc.poll()}" if self.proc.poll() is not None else "timed out"
            check(f"{self.tag}: dump {os.path.basename(path)} was written", False, "a PGM dump", state)
        return d

    def wait_exit(self, timeout=2.0):
        try:
            return self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            return None

    def _read(self):
        try:
            out, err = self.proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, err = self.proc.communicate()
        return out or "", err or ""

    def finish(self, timeout=5.0, check_san=True):
        try:
            out, err = self.proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, err = self.proc.communicate()
        if self.wfd is not None:
            try:
                os.close(self.wfd)
            except OSError:
                pass
            self.wfd = None
        if check_san:
            bad = any(k in err for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))
            check(f"{self.tag}: no sanitizer report", not bad, "clean stderr", err[-200:])
        return out.splitlines(), err, self.proc.returncode

    def stop(self):
        if self.wfd is not None:
            try:
                os.close(self.wfd)
            except OSError:
                pass
            self.wfd = None
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(1.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self._read()


def start_calibrated(app, root, target, tag, tail, shell=None, extra=None, before_base=None, wait_ms=450):
    """Starts a live run, shows the pointer, moves its box centre to target, then runs `tail`.

    The script before `tail` is: before_base, dump base, wait, dump ptr1, wait, dump ptr2.
    Returns (live, base_dump, ptr2_dump) or (None, None, None) when the pipe is missing.
    """
    base = dump_path(root, "base")
    p1 = dump_path(root, "ptr1")
    p2 = dump_path(root, "ptr2")
    pre = list(before_base) if before_base is not None else ["wait 700"]
    script = pre + [f"dump {base}", f"wait {wait_ms}", f"dump {p1}",
                    f"wait {wait_ms}", f"dump {p2}"] + list(tail)
    live = Live(app, root, script, tag, shell=shell, extra=extra)
    if not live.require_pipe():
        return None, None, None
    dbase = live.got_dump(base, timeout=6)
    if dbase is None:
        live.stop()
        return None, None, None
    if not live.send(["on", "m 5 5"]):
        live.stop()
        return None, None, None
    d1 = live.got_dump(p1, timeout=4)
    if d1 is None:
        live.stop()
        return None, None, None
    info = pointer_info(f"{tag} (pointer appears)", dbase, d1)
    if info is None:
        live.stop()
        return None, None, None
    dx = int(round((target[0] - info["cx"]) / 1.6))
    dy = int(round((target[1] - info["cy"]) / 1.6))
    if dx == 0 and dy == 0:
        # m 0 0 is not a legal line; a 1-point nudge keeps the pointer where it is wanted.
        dx, dy = 1, 0
    if not live.send([f"m {dx} {dy}"]):
        live.stop()
        return None, None, None
    d2 = live.got_dump(p2, timeout=4)
    if d2 is None:
        live.stop()
        return None, None, None
    info2 = pointer_info(f"{tag} (pointer moved)", dbase, d2)
    if info2 is not None:
        near = abs(info2["cx"] - target[0]) <= 24 and abs(info2["cy"] - target[1]) <= 28
        check(f"{tag}: pointer placed over {target}", near, f"near {target}", (round(info2["cx"]), round(info2["cy"])))
    return live, dbase, d2


# ---- tests: restoration, dot for dot -------------------------------------------------------------------------------

def t_restore_simple():
    tag = "restore simple"
    root_ref = notes_root("ptr-rest-simple-ref")
    dump_name = "final"
    run_plain("notes", root_ref, ["wait 700", f"dump {dump_path(root_ref, dump_name)}"], tag=tag + " baseline")
    ref = load_dump(root_ref, dump_name)
    check(f"{tag}: baseline dump exists", ref is not None)

    root = notes_root("ptr-rest-simple")
    base = dump_path(root, "base")
    withp = dump_path(root, "with")
    final = dump_path(root, "final")
    live = Live("notes", root, ["wait 700", f"dump {base}", f"wait 450", f"dump {withp}",
                                f"wait 450", f"dump {final}"], tag)
    if not live.require_pipe():
        return
    d0 = live.got_dump(base, timeout=4)
    live.send(["on", "m 20 12"])
    d1 = live.got_dump(withp, timeout=3)
    if d0 and d1:
        pointer_info(tag + " while shown", d0, d1)
    live.send(["off"])
    d2 = live.got_dump(final, timeout=3)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref, d2)


def t_restore_app_drew():
    tag = "restore after app drew"
    script_ref = ["wait 700", "dump {init}", "wait 350", "tap 400 300", "wait 800", "dump {mid}",
                  "wait 450", "dump {final}"]
    root_ref = notes_root("ptr-rest-draw-ref")
    cmds = [s.format(init=dump_path(root_ref, "init"), mid=dump_path(root_ref, "mid"),
                     final=dump_path(root_ref, "final")) for s in script_ref]
    run_plain("notes", root_ref, cmds, tag=tag + " baseline")
    ref_init, ref_mid, ref_final = (load_dump(root_ref, "init"), load_dump(root_ref, "mid"),
                                    load_dump(root_ref, "final"))
    check(f"{tag}: baseline dumps exist", ref_init is not None and ref_mid is not None and ref_final is not None)
    check(f"{tag}: the baseline tap drew the editor", ref_init is not None and ref_final is not None and
          ref_init.px != ref_final.px)

    root = notes_root("ptr-rest-draw")
    names = ["base", "mid", "final"]
    paths = {n: dump_path(root, n) for n in names}
    script = ["wait 700", f"dump {paths['base']}", "wait 350", "tap 400 300", "wait 800",
              f"dump {paths['mid']}", "wait 450", f"dump {paths['final']}"]
    live = Live("notes", root, script, tag)
    if not live.require_pipe():
        return
    live.got_dump(paths["base"], timeout=4)
    live.send(["on", "m 25 15"])
    dmid = live.got_dump(paths["mid"], timeout=4)
    if dmid is not None and ref_mid is not None:
        pointer_info(tag + " while shown", ref_mid, dmid)
    live.send(["off"])
    dfinal = live.got_dump(paths["final"], timeout=3)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref_final, dfinal)


def t_restore_scrolled():
    tag = "restore after scrolling"
    scr = ["wait 700", "dump {init}", "wait 350", "down 500 1000", "wait 50", "move 500 700", "wait 200", "up",
           "wait 500", "dump {mid}", "wait 450", "dump {final}"]
    root_ref = notes_root("ptr-rest-scroll-ref", n=16)
    cmds = [s.format(init=dump_path(root_ref, "init"), mid=dump_path(root_ref, "mid"),
                     final=dump_path(root_ref, "final")) for s in scr]
    run_plain("notes", root_ref, cmds, tag=tag + " baseline")
    ref_init, ref_mid, ref_final = (load_dump(root_ref, "init"), load_dump(root_ref, "mid"),
                                    load_dump(root_ref, "final"))
    check(f"{tag}: baseline dumps exist", ref_init is not None and ref_mid is not None and ref_final is not None)
    check(f"{tag}: the baseline drag scrolled the list", ref_init is not None and ref_final is not None and
          ref_init.px != ref_final.px)

    root = notes_root("ptr-rest-scroll", n=16)
    p = {n: dump_path(root, n) for n in ("base", "mid", "final")}
    script = ["wait 700", f"dump {p['base']}", "wait 350", "down 500 1000", "wait 50",
              "move 500 700", "wait 200", "up", "wait 500", f"dump {p['mid']}", "wait 450", f"dump {p['final']}"]
    live = Live("notes", root, script, tag)
    if not live.require_pipe():
        return
    live.got_dump(p["base"], timeout=4)
    live.send(["on", "m 20 20"])
    dmid = live.got_dump(p["mid"], timeout=4)
    if dmid is not None and ref_mid is not None:
        pointer_info(tag + " while shown", ref_mid, dmid)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref_final, dfinal)


def t_restore_sheet():
    tag = "restore after a sheet"
    scr = ["wait 700", "dump {init}", "wait 700", "down 900 20", "wait 20", "move 900 140", "wait 20", "up",
           "wait 500", "dump {mid}", "wait 450", "dump {final}"]
    root_ref = notes_root("ptr-rest-sheet-ref")
    cmds = [s.format(init=dump_path(root_ref, "init"), mid=dump_path(root_ref, "mid"),
                     final=dump_path(root_ref, "final")) for s in scr]
    run_plain("notes", root_ref, cmds, tag=tag + " baseline")
    ref_init, ref_mid, ref_final = (load_dump(root_ref, "init"), load_dump(root_ref, "mid"),
                                    load_dump(root_ref, "final"))
    check(f"{tag}: baseline dumps exist", ref_init is not None and ref_mid is not None and ref_final is not None)
    check(f"{tag}: the baseline swipe opened the sheet", ref_init is not None and ref_final is not None and
          ref_init.px != ref_final.px)

    root = notes_root("ptr-rest-sheet")
    p = {n: dump_path(root, n) for n in ("mid", "final")}
    tail = ["wait 200", "down 900 20", "wait 20", "move 900 140", "wait 20", "up",
            "wait 500", f"dump {p['mid']}", "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("notes", root, (600, 300), tag, tail)
    if live is None:
        return
    dmid = live.got_dump(p["mid"], timeout=4)
    if dmid is not None and ref_mid is not None:
        pointer_info(tag + " while shown", ref_mid, dmid)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref_final, dfinal)


def t_restore_bar_hidden():
    tag = "restore after the bar hid"
    root_ref = books_root("ptr-rest-hide-ref")
    ref_script = ["wait 700", f"dump {dump_path(root_ref, 'init')}", "wait 800", "tap 400 270", "wait 700",
                  f"dump {dump_path(root_ref, 'mid')}", "wait 450", f"dump {dump_path(root_ref, 'final')}"]
    run_plain("books", root_ref, ref_script, tag=tag + " baseline")
    ref_init, ref_mid, ref_final = (load_dump(root_ref, "init"), load_dump(root_ref, "mid"),
                                    load_dump(root_ref, "final"))
    check(f"{tag}: baseline dumps exist", ref_init is not None and ref_mid is not None and ref_final is not None)
    check(f"{tag}: the baseline book opening hid the bar", ref_init is not None and ref_final is not None and
          ref_init.px != ref_final.px)

    root = books_root("ptr-rest-hide")
    p = {n: dump_path(root, n) for n in ("mid", "final")}
    tail = ["wait 200", "tap 400 270", "wait 700", f"dump {p['mid']}", "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("books", root, (300, 20), tag, tail)
    if live is None:
        return
    dmid = live.got_dump(p["mid"], timeout=4)
    if dmid is not None and ref_mid is not None:
        pointer_info(tag + " while shown", ref_mid, dmid)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref_final, dfinal)


def t_restore_dark():
    tag = "restore in dark mode"
    root_ref = notes_root("ptr-rest-dark-ref", dark=True)
    p_ref = run_plain("notes", root_ref, ["wait 700", f"dump {dump_path(root_ref, 'final')}"], tag=tag + " baseline")
    ref = load_dump(root_ref, "final")
    check(f"{tag}: baseline dump exists", ref is not None)
    dark_ref = [l for l in p_ref.stdout.splitlines() if l.startswith("refresh ")]
    check(f"{tag}: the baseline runs in dark mode (inv=1 updates)", bool(dark_ref) and
          all("inv=1" in l for l in dark_ref), "all inv=1", dark_ref[:2])

    root = notes_root("ptr-rest-dark", dark=True)
    p = {n: dump_path(root, n) for n in ("base", "with", "final")}
    live = Live("notes", root, ["wait 700", f"dump {p['base']}", "wait 450", f"dump {p['with']}",
                                "wait 450", f"dump {p['final']}"], tag)
    if not live.require_pipe():
        return
    d0 = live.got_dump(p["base"], timeout=4)
    live.send(["on", "m 20 12"])
    d1 = live.got_dump(p["with"], timeout=3)
    if d0 and d1:
        pointer_info(tag + " while shown", d0, d1)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref, dfinal)


def t_restore_3s():
    tag = "pointer gone 3 s after the last mouse line"
    root_ref = notes_root("ptr-rest-3s-ref")
    run_plain("notes", root_ref, ["wait 700", f"dump {dump_path(root_ref, 'final')}"], tag=tag + " baseline")
    ref = load_dump(root_ref, "final")
    check(f"{tag}: baseline dump exists", ref is not None)

    root = notes_root("ptr-rest-3s")
    p = {n: dump_path(root, n) for n in ("base", "still", "gone")}
    script = ["wait 700", f"dump {p['base']}", "wait 2600", f"dump {p['still']}",
              "wait 1200", f"dump {p['gone']}"]
    live = Live("notes", root, script, tag)
    if not live.require_pipe():
        return
    d0 = live.got_dump(p["base"], timeout=4)
    live.send(["on", "m 20 12"])
    d_still = live.got_dump(p["still"], timeout=5)
    if d0 and d_still:
        pointer_info(tag + " before 3 s", d0, d_still)
    d_gone = live.got_dump(p["gone"], timeout=4)
    out, err, rc = live.finish()
    same_dot_for_dot(tag, ref, d_gone)


# ---- tests: the pointer while it shows -----------------------------------------------------------------------------

def t_pointer_shape_move_clamp():
    tag = "pointer shape, moves and clamp"
    root = files_root("ptr-shape", n=0)
    pre = ["wait 600", "tap 400 272", "wait 600"]
    p = {n: dump_path(root, n) for n in ("shift", "br", "tl", "end")}
    tail = ["wait 450", f"dump {p['shift']}", "wait 450", f"dump {p['br']}",
            "wait 450", f"dump {p['tl']}", "wait 300", f"dump {p['end']}"]
    live, base, d2 = start_calibrated("files", root, (700, 700), tag, tail, before_base=pre)
    if live is None:
        return
    info = pointer_info(tag + " at rest", base, d2)
    if info is None:
        live.stop()
        return

    # The sum of 15+0-5 = 10 points across and 0+10-5 = 5 points down is 16 px right and 8 px down.
    live.send(["m 15 0", "m 0 10", "m -5 -5"])
    dshift = live.got_dump(p["shift"], timeout=3)
    info2 = pointer_info(tag + " after summed moves", base, dshift)
    if info2 is not None and info is not None:
        dx = info2["box"][0] - info["box"][0]
        dy = info2["box"][1] - info["box"][1]
        check(f"{tag}: summed moves move the pointer 10*1.6 px right and 5*1.6 px down", (dx, dy) == (16, 8),
              "(16, 8)", (dx, dy))
        check(f"{tag}: the same arrow is drawn after the move", info2["count"] == info["count"],
              info["count"], info2["count"])

    live.send(["m 50000 50000"])
    dbr = live.got_dump(p["br"], timeout=3)
    infob = pointer_info(tag + " clamped bottom-right", base, dbr)
    if infob is not None:
        check(f"{tag}: a huge move right/down is kept at the bottom-right inside the screen",
              infob["box"][2] > W - 80 and infob["box"][3] > H - 80 and infob["count"] >= 1,   # the tip is in the corner, the rest of the arrow is outside, as on the Mac
              f"near ({W - 1}, {H - 1}), at least the tip", (infob["box"], infob["count"]))

    live.send(["m -100000 -100000"])
    dtl = live.got_dump(p["tl"], timeout=3)
    infot = pointer_info(tag + " clamped top-left", base, dtl)
    if infot is not None:
        top = any(y < BAR for _, y, _, _ in infot["dots"])
        check(f"{tag}: a huge move left/up is kept at the top-left and may lie over the top bar",
              infot["box"][0] < 200 and infot["box"][1] < 200 and infot["box"][2] < 200 and infot["box"][3] < 200 and top,
              f"near (0, 0), y < {BAR}: {top}", (infot["box"], top))

    live.send(["off"])
    dend = live.got_dump(p["end"], timeout=3)
    live.finish()
    same_dot_for_dot(tag + " after off", base, dend)


# ---- tests: buttons, drag, cancel, a real finger ------------------------------------------------------------------

def t_click_is_tap():
    tag = "b 1 / b 0 is a tap"
    root_ref = notes_root("ptr-click-ref", n=2)
    init_path, ref_path = dump_path(root_ref, "init"), dump_path(root_ref, "final")
    run_plain("notes", root_ref, ["wait 700", f"dump {init_path}", "wait 100", "tap 536 455",
                                  "wait 800", f"dump {ref_path}"], tag=tag + " baseline")
    ref_init, ref = load_dump(root_ref, "init"), load_dump(root_ref, "final")
    check(f"{tag}: baseline tap dump exists and opened a note", ref_init is not None and ref is not None and
          ref_init.px != ref.px)

    root = notes_root("ptr-click", n=2)
    p = {n: dump_path(root, n) for n in ("pre", "clicked", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 500", f"dump {p['clicked']}",
            "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("notes", root, (536, 455), tag, tail)
    if live is None:
        return
    live.got_dump(p["pre"], timeout=3)
    live.send(["b 1"])
    time.sleep(0.08)
    live.send(["b 0"])
    live.got_dump(p["clicked"], timeout=3)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    live.finish()
    same_dot_for_dot(tag, ref, dfinal)


def t_drag():
    tag = "b 1, moves, b 0 is a drag"
    root_ref = notes_root("ptr-drag-ref", n=16)
    init_path, ref_path = dump_path(root_ref, "init"), dump_path(root_ref, "final")
    run_plain("notes", root_ref, ["wait 700", f"dump {init_path}", "wait 100", "down 500 900", "wait 150",
                                  "move 500 820", "wait 250", "up", "wait 600", f"dump {ref_path}"],
              tag=tag + " baseline")
    ref_init, ref = load_dump(root_ref, "init"), load_dump(root_ref, "final")
    check(f"{tag}: baseline drag dump exists and scrolled the list", ref_init is not None and ref is not None and
          ref_init.px != ref.px)

    root = notes_root("ptr-drag", n=16)
    p = {n: dump_path(root, n) for n in ("pre", "after", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 600", f"dump {p['after']}",
            "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("notes", root, (500, 900), tag, tail)
    if live is None:
        return
    live.got_dump(p["pre"], timeout=3)
    live.send(["b 1"])
    time.sleep(0.06)
    live.send(["m 0 -50"])  # -50 points = -80 px
    time.sleep(0.25)
    live.send(["b 0"])
    live.got_dump(p["after"], timeout=3)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    live.finish()
    same_dot_for_dot(tag, ref, dfinal)


def t_cancel_6s():
    tag = "b 1 with 6 s of silence is cancelled"
    root = notes_root("ptr-cancel", n=1)
    p = {n: dump_path(root, n) for n in ("armed", "cancelled")}
    tail = ["wait 200", f"dump {p['armed']}", "wait 6500", f"dump {p['cancelled']}"]
    live, base, d2 = start_calibrated("notes", root, (536, 455), tag, tail)
    if live is None:
        return
    live.got_dump(p["armed"], timeout=3)
    live.send(["b 1"])  # and no line at all for 6.5 s
    dcancel = live.got_dump(p["cancelled"], timeout=9)
    out, err, rc = live.finish()
    same_dot_for_dot(tag + " (no tap, no pressed look left)", base, dcancel)
    check(f"{tag}: the app is still alive and ends normally", rc == 0 and out[-1:] == ["end"],
          "rc 0, end", (rc, out[-2:]))


def t_real_finger_wins():
    tag = "a real finger wins over the mouse finger"
    root_ref = files_root("ptr-finger-ref")
    init_ref, final_ref = dump_path(root_ref, "init"), dump_path(root_ref, "final")
    run_plain("files", root_ref, ["wait 700", f"dump {init_ref}", "wait 100", "tap 400 396",
                                  "wait 800", f"dump {final_ref}"], tag=tag + " baseline")
    ref0, ref = load_dump(root_ref, "init"), load_dump(root_ref, "final")
    check(f"{tag}: baseline tap on Notes row changes the screen", ref0 is not None and ref is not None and
          ref0.px != ref.px)

    root = files_root("ptr-finger")
    p = {n: dump_path(root, n) for n in ("pre", "after_real", "after_b0", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 150", "tap 400 396", "wait 600",
            f"dump {p['after_real']}", "wait 450", f"dump {p['after_b0']}",
            "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("files", root, (536, 272), tag, tail)
    if live is None:
        return
    live.got_dump(p["pre"], timeout=3)
    live.send(["b 1"])
    live.got_dump(p["after_real"], timeout=3)
    live.send(["b 0"])
    live.got_dump(p["after_b0"], timeout=3)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    live.finish()
    same_dot_for_dot(tag, ref, dfinal)


# ---- tests: the edge swipes do not start from a mouse drag ---------------------------------------------------------

def t_no_drag_back():
    tag = "mouse drag from the left edge does not start Back"
    root_ref = web_root("ptr-back-ref")
    ref_path = dump_path(root_ref, "final")
    run_plain("web", root_ref, ["wait 700", f"dump {ref_path}"], tag=tag + " baseline",
              shell=SHELL)
    ref = load_dump(root_ref, "final")
    check(f"{tag}: baseline web screen exists", ref is not None)

    root = web_root("ptr-back")
    p = {n: dump_path(root, n) for n in ("pre", "after", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 600", f"dump {p['after']}",
            "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("web", root, (50, 800), tag, tail, shell=SHELL)
    if live is None:
        return
    live.got_dump(p["pre"], timeout=3)
    live.send(["b 1"])
    time.sleep(0.06)
    live.send(["m 188 0"])  # 300.8 px right, from x < 120
    time.sleep(0.15)
    live.send(["b 0"])
    dafter = live.wait_dump(p["after"], timeout=3)
    if dafter is None:
        check(f"{tag}: the app is still there after the drag", False, "a running app and a dump",
              "it ended (Back started)")
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    check(f"{tag}: the app did not go Back (ends normally with end)",
          rc == 0 and out[-1:] == ["end"] and not any(l == "exit 0" for l in out),
          "rc 0, end", (rc, out[-3:]))
    same_dot_for_dot(tag, ref, dfinal)


def t_no_drag_home():
    tag = "mouse drag from the bottom edge does not go Home"
    root = notes_root("ptr-home", n=1)
    p = {n: dump_path(root, n) for n in ("pre", "after")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 600", f"dump {p['after']}"]
    live, base, d2 = start_calibrated("notes", root, (500, 1415), tag, tail)
    if live is None:
        return
    live.got_dump(p["pre"], timeout=3)
    live.send(["b 1"])
    time.sleep(0.06)
    live.send(["m 0 -94"])  # 150.4 px up, from y >= 1380
    time.sleep(0.15)
    live.send(["b 0"])
    dafter = live.wait_dump(p["after"], timeout=3)
    if dafter is None:
        check(f"{tag}: the app is still there after the drag", False, "a running app and a dump",
              "it ended (Home started)")
    out, err, rc = live.finish()
    check(f"{tag}: the app did not go Home (no exit 13)",
          rc == 0 and out[-1:] == ["end"] and not any(l == "exit 13" for l in out),
          "rc 0, end, no exit 13", (rc, out[-3:]))


def sheet_drag_case(name, shell, target):
    tag = f"mouse drag from the top does not open {name}"
    root = notes_root("ptr-sheet-" + name, n=1)
    p = {n: dump_path(root, n) for n in ("pre", "after", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 600", f"dump {p['after']}",
            "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("notes", root, target, tag, tail, shell=shell)
    if live is None:
        return
    live.got_dump(p["pre"], timeout=3)
    live.send(["b 1"])
    time.sleep(0.06)
    live.send(["m 0 94"])  # 150.4 px down, from y < 120
    time.sleep(0.15)
    live.send(["b 0"])
    live.got_dump(p["after"], timeout=3)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    check(f"{tag}: the app ends normally", rc == 0 and out[-1:] == ["end"], "rc 0, end", (rc, out[-2:]))
    same_dot_for_dot(tag, base, dfinal)


def t_no_drag_sheet():
    sheet_drag_case("the Control Panel", SHELL_GLANCE, (850, 40))
    sheet_drag_case("Glance", SHELL_GLANCE, (300, 40))


# ---- tests: the wheel -----------------------------------------------------------------------------------------------

def t_wheel_scroll():
    tag = "w scrolls the list"
    root = files_root("ptr-wheel", n=30)
    before = ["wait 600", "tap 400 272", "wait 600"]
    p = {n: dump_path(root, n) for n in ("pre", "pos", "top", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 700", f"dump {p['pos']}",
            "wait 400", f"dump {p['top']}", "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("files", root, (500, 800), tag, tail, before_base=before)
    if live is None:
        return
    dpre = live.got_dump(p["pre"], timeout=3)
    live.send(["w 60"])  # positive: the content moves up (further down becomes visible)
    dpos = live.got_dump(p["pos"], timeout=3)
    if dpre is not None and dpos is not None:
        n = len(changed_dots(dpre, dpos))
        check(f"{tag}: positive w changes the list screen", n > 1000, "> 1000 dots changed", n)
    live.send(["w -10000"])  # large negative: back to the top, clamped
    live.got_dump(p["top"], timeout=3)
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    out, err, rc = live.finish()
    check(f"{tag}: the app ends normally", rc == 0 and out[-1:] == ["end"], "rc 0, end", (rc, out[-2:]))
    same_dot_for_dot(tag + " back at the top", base, dfinal)


def t_wheel_noop():
    tag = "w does nothing where the list does not scroll"
    root = files_root("ptr-wheel-noop", n=2)
    before = ["wait 600", "tap 400 272", "wait 600"]
    p = {n: dump_path(root, n) for n in ("pre", "after", "final")}
    tail = ["wait 200", f"dump {p['pre']}", "wait 700", f"dump {p['after']}",
            "wait 450", f"dump {p['final']}"]
    live, base, d2 = start_calibrated("files", root, (500, 800), tag, tail, before_base=before)
    if live is None:
        return
    dpre = live.got_dump(p["pre"], timeout=3)
    live.send(["w 60"])
    dafter = live.got_dump(p["after"], timeout=3)
    if dpre is not None and dafter is not None:
        check(f"{tag}: the screen stays the same", dpre.px == dafter.px, "no change",
              f"{len(changed_dots(dpre, dafter))} dots differ")
    live.send(["off"])
    dfinal = live.got_dump(p["final"], timeout=3)
    live.finish()
    same_dot_for_dot(tag + " after off", base, dfinal)


# ---- tests: keys ---------------------------------------------------------------------------------------------------

def t_keys_notes_text():
    tag = "keys: text in Notes lands in the note"
    root = notes_root("ptr-keys-notes", n=1, first="old\n")
    note = os.path.join(root, "mnt/us/notes/note.txt")
    p = {n: dump_path(root, n) for n in ("open", "typed", "saved")}
    script = ["wait 700", "tap 400 300", "wait 700", f"dump {p['open']}", "wait 700", f"dump {p['typed']}",
              "wait 300", "tap 80 120", "wait 600", f"dump {p['saved']}"]
    live = Live("notes", root, script, tag)
    if not live.require_pipe():
        return
    dopen = live.got_dump(p["open"], timeout=4)
    live.send(["on", "t Hello", "t  world", "k enter -", "t second line", "off"])
    dtyped = live.got_dump(p["typed"], timeout=4)
    if dopen is not None and dtyped is not None:
        check(f"{tag}: the editor shows the typed text", dopen.px != dtyped.px, "screen changed",
              "same screen")
    live.got_dump(p["saved"], timeout=4)
    out, err, rc = live.finish()
    check(f"{tag}: app ends normally", rc == 0 and out[-1:] == ["end"], "rc 0, end", (rc, out[-2:]))
    try:
        content = open(note, "r", encoding="utf-8").read()
    except OSError as e:
        content = f"<cannot read: {e}>"
    check(f"{tag}: the note file holds the original text and what the Mac typed",
          content == "old\nHello world\nsecond line", "old\\nHello world\\nsecond line", repr(content))


def t_keys_esc_files():
    tag = "keys: Esc is Back"
    root = files_root("ptr-keys-esc")
    home = dump_path(root, "home")
    script = ["wait 900", f"dump {home}", "wait 1200", "wait 2000"]
    live = Live("files", root, script, tag)
    if not live.require_pipe():
        return
    live.got_dump(home, timeout=4)
    live.send(["on", "k esc -", "off"])
    rc = live.wait_exit(timeout=1.5)
    if rc is None:
        check(f"{tag}: Files leaves on Esc like its Back button", False, "exit 0", "still running")
        live.stop()
        return
    out, err, rc = live.finish()
    check(f"{tag}: Files left through Back (exit 0, before the script end)",
          rc == 0 and any(l == "exit 0" for l in out) and "end" not in out,
          "exit 0, before end", (rc, out[-3:]))


# ---- tests: no mouse line, no change -------------------------------------------------------------------------------

def t_no_mouse_refreshes():
    tag = "no mouse line: refreshes as before"
    cases = [
        ("notes", lambda: notes_root("ptr-nomouse-notes-ref", n=1),
         lambda: notes_root("ptr-nomouse-notes", n=1),
         ["wait 300", "tap 400 300", "wait 700"]),
        ("files", lambda: files_root("ptr-nomouse-files-ref", n=2),
         lambda: files_root("ptr-nomouse-files", n=2),
         ["wait 300", "tap 400 272", "wait 700"]),
        ("web", lambda: web_root("ptr-nomouse-web-ref"),
         lambda: web_root("ptr-nomouse-web"),
         ["wait 600"]),
        ("books", lambda: books_root("ptr-nomouse-books-ref"),
         lambda: books_root("ptr-nomouse-books"),
         ["wait 300", "tap 400 270", "wait 700"]),
    ]
    for app, mk_old, mk_new, script in cases:
        root_old = mk_old()
        root_new = mk_new()
        p_old = run_plain(app, root_old, script, session="/nowhere/x", shell=SHELL)
        p_new = run_plain(app, root_new, script, shell=SHELL)
        old_ref = [l for l in p_old.stdout.splitlines() if l.startswith("refresh ")]
        new_ref = [l for l in p_new.stdout.splitlines() if l.startswith("refresh ")]
        if app == "web":
            # While its first connection is being refused, Web sometimes draws an extra blank initial page
            # (connect returns EINPROGRESS or ECONNREFUSED at once): not caused by the keys pipe.  Compare the
            # refreshes from the settled offline screen on.
            marker = "refresh top=40 bottom=1447 left=0 right=1071 wf=GC16 full=0 wait=0"
            def from_offline(refs):
                return refs[refs.index(marker):] if marker in refs else refs
            old_ref, new_ref = from_offline(old_ref), from_offline(new_ref)
        check(f"{app}: no mouse line: the list of refreshes is the same as before",
              p_old.returncode == 0 and p_new.returncode == 0 and old_ref == new_ref and len(old_ref) > 0,
              f"{len(old_ref)} refreshes as before", f"old {old_ref[-3:]} / new {new_ref[-3:]}")


TESTS = [
    t_restore_simple,
    t_restore_app_drew,
    t_restore_scrolled,
    t_restore_sheet,
    t_restore_bar_hidden,
    t_restore_dark,
    t_restore_3s,
    t_pointer_shape_move_clamp,
    t_click_is_tap,
    t_drag,
    t_cancel_6s,
    t_real_finger_wins,
    t_no_drag_back,
    t_no_drag_home,
    t_no_drag_sheet,
    t_wheel_scroll,
    t_wheel_noop,
    t_keys_notes_text,
    t_keys_esc_files,
    t_no_mouse_refreshes,
]


def main():
    missing = [sim(n) for n in ("notes", "files", "web", "books") if not os.path.isfile(sim(n))]
    if missing:
        print("missing stand-ins (build with apps/build.sh simapp NAME): " + ", ".join(missing), file=sys.stderr)
        sys.exit(2)
    part_k, part_n, wanted = common.take_part(sys.argv[1:])
    for i, t in enumerate(TESTS):
        if i % part_n != part_k - 1:
            continue
        if wanted and t.__name__ not in wanted:
            continue
        try:
            t()
        except Exception as e:  # a failed run is a failed check, never a crashed suite
            check(f"{t.__name__}: finished without an exception", False, "no exception", repr(e))
    print(f"{CHECKS} checks, {len(FAILS)} failed", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
