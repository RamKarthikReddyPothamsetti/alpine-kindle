#!/usr/bin/env python3
"""The Mac's editing keys and pastes in the Terminal (apps/termkeys.patch, apps/editkeys.h): the bytes the shell gets, from the stand-in sim-term
(its "pty HEX" lines). Self-written. Needs out/sim-term (apps/build.sh sim).   python3 apps/tests/test_term_edit.py"""
import os, re, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SIM = Path(os.environ.get("SIM_DIR") or ROOT / "apps/out") / "sim-term"
CHECKS, FAILS = [0], []


def check(name, ok, want=None, got=None):
    CHECKS[0] += 1
    if not ok:
        FAILS.append(name)
        print(f"FAIL {name}: wanted {want!r}, got {got!r}", flush=True)


def shell_bytes(lines, before="", pause=250):
    """What the shell gets for these lines of the Mac (the first `before` is an out line: what the shell printed first)."""
    with tempfile.TemporaryDirectory(prefix="tedit-", dir=ROOT / ".tmp") as work:
        env = dict(os.environ, INK_SESSION_DIR=work, INK_SHELL_DIR=str(ROOT / "desk/out"), SIM_REALTIME="1", SIM_PTY="1")
        script = "wait 1200\n" + (f"out {before}\nwait 300\n" if before else "") + "rk on\n" + "".join(f"rk {l}\nwait 40\n" for l in lines) + f"wait {pause}\n"
        p = subprocess.run([str(SIM)], input=script.encode(), capture_output=True, env=env, cwd=work, timeout=60)
        out = bytearray()
        for l in p.stdout.splitlines():
            if l.startswith(b"pty "):
                out.extend(bytes.fromhex(l[4:].decode()))
        return bytes(out)


def clean(err):
    return not any(k in err for k in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:", "ERROR:"))


def plain_term(script):
    """sim-term with no session (INK_SESSION_DIR that cannot be made): the app runs in the one process."""
    with tempfile.TemporaryDirectory(prefix="tback-", dir=ROOT / ".tmp") as work:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INK_", "SIM_"))}
        env.update(INK_SHELL_DIR=str(ROOT / "desk/out"), INK_SESSION_DIR="/nowhere/x", SIM_PTY="1")
        p = subprocess.run([str(SIM)], input=script, capture_output=True, text=True, env=env, cwd=work, timeout=30)
        return p.returncode, p.stdout.splitlines(), p.stderr


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def pgm_rows(path, top=40):
    data = open(path, "rb").read()
    m = re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\s", data)
    return data[m.end() + 1072 * top:] if m else None


def test_edge_back():
    # First screen: swipe right from x < 120 is Back: exit 0, no key typed. Other swipes stay in the app.
    for x in (0, 60, 119):
        rc, out, err = plain_term(f"wait 1200\nswipe {x} 600 {x + 300} 600 200\nwait 300\n")
        check(f"term back: edge swipe from x={x} exits 0", rc == 0 and out[-1:] == ["exit 0"] and clean(err), ["exit 0"], (rc, out[-2:], err[-120:]))
        check(f"term back: edge swipe from x={x} types nothing", not any(l.startswith("pty ") for l in out), [], [l for l in out if l.startswith("pty ")][:3])
    rc, out, err = plain_term("wait 1200\nswipe 60 850 360 850 200\nwait 300\n")
    check("term back: edge swipe over the extra keys row also exits 0 without typing", rc == 0 and out[-1:] == ["exit 0"]
          and not any(l.startswith("pty ") for l in out) and clean(err), "exit 0", (rc, out[-2:], err[-120:]))
    rc, out, err = plain_term("wait 1200\nswipe 60 1300 360 1300 200\nwait 300\n")
    check("term back: edge swipe over the keyboard also exits 0 without typing", rc == 0 and out[-1:] == ["exit 0"]
          and not any(l.startswith("pty ") for l in out) and clean(err), "exit 0", (rc, out[-2:], err[-120:]))
    for name, sw in (("right from x=200", "swipe 200 600 550 600 200"), ("170 px from the edge", "swipe 0 600 170 600 200"),
                     ("up from the edge", "swipe 60 600 60 300 200")):
        rc, out, err = plain_term(f"wait 1200\n{sw}\nwait 300\n")
        check(f"term back: {name} does not leave", rc == 0 and out[-1:] == ["end"] and "exit 0" not in out and clean(err),
              "end (still running)", (rc, out[-2:], err[-120:]))

    # With a shell session: the app leaves with exit 0, the session keeps running hidden, and the next start shows it again.
    with tempfile.TemporaryDirectory(prefix="tback-ses-", dir=ROOT / ".tmp") as work:
        run_dir, log = os.path.join(work, "r"), os.path.join(work, "log")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INK_", "SIM_"))}
        env.update(INK_SHELL_DIR=str(ROOT / "desk/out"), INK_SESSION_DIR=run_dir, SIM_PTY="1", SIM_LOG=log,
                   ASAN_OPTIONS="quarantine_size_mb=1")
        def front(lines):
            p = subprocess.Popen([str(SIM)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, env=env, cwd=work)
            p.stdin.write("\n".join(lines) + "\n")
            p.stdin.close()
            p.stdin = None
            out, err = p.communicate(timeout=30)
            return p.returncode, out.splitlines(), err
        before, after = os.path.join(work, "before.pgm"), os.path.join(work, "after.pgm")
        rc, out, err = front(["wait 1200", "out first line", "wait 300", f"dump {before}",
                              "swipe 60 600 450 600 200", "wait 300"])
        check("term back session: edge swipe ends the front with exit 0", rc == 0 and clean(err), 0, (rc, out[-2:], err[-200:]))
        pid = int(open(os.path.join(run_dir, "term.lock")).read())
        try:
            check("term back session: the session process is alive and hidden", alive(pid) and os.path.exists(os.path.join(run_dir, "term.sock")),
                  "alive with socket", (alive(pid), os.path.exists(os.path.join(run_dir, "term.sock"))))
            rc2, out2, err2 = front(["wait 1000", f"dump {after}", "wait 10"])
            a, b = pgm_rows(before), pgm_rows(after)
            check("term back session: the next start shows the same page again", a is not None and a == b and clean(err2),
                  "same picture below the bar", (a is not None, b is not None, a == b if a and b else None, rc2, err2[-120:]))
            end = time.time() + 2
            while alive(pid) and time.time() < end:
                time.sleep(0.02)
            check("term back session: the script's end ends the session", not alive(pid))
        finally:
            if alive(pid):
                os.kill(pid, 9)


def main():
    if not SIM.is_file():
        sys.exit("build first: apps/build.sh sim")
    keys = [("back a", b"\x1b\x7f"), ("back m", b"\x15"), ("left m", b"\x01"), ("right m", b"\x05"), ("left a", b"\x1bb"), ("right a", b"\x1bf"), ("del a", b"\x1bd"), ("del m", b"\x0b"),
            ("k m", b"\x0c"), ("k c", b"\x0b"), ("w c", b"\x17"), ("u c", b"\x15"), ("a c", b"\x01"), ("e c", b"\x05"), ("b c", b"\x02"), ("f c", b"\x06"), ("d c", b"\x04"),
            ("h c", b"\x08"), ("back -", b"\x7f"), ("left -", b"\x1b[D"), ("left as", b"\x1bb"), ("v m", b""), ("a m", b""), ("c m", b""), ("z m", b"")]
    for name, want in keys:
        got = shell_bytes(["k " + name])
        check("term edit: k " + name, got == want, want, got)
    # a paste: the Mac half's marks (Cmd+V, then Cmd+Ctrl+V) around its text; the shell gets the marks only when the program asked for them
    paste = ["k v m", "t first line", "k enter -", "t second", "k v cm"]
    plain = shell_bytes(paste)
    check("term paste: no marks when the program did not ask", plain == b"first line\rsecond", b"first line\rsecond", plain)
    marked = shell_bytes(paste, before="\x1b[?2004h")
    check("term paste: bracketed when it asked", marked == b"\x1b[200~first line\rsecond\x1b[201~", b"\x1b[200~first line\rsecond\x1b[201~", marked)
    off = shell_bytes(paste, before="\x1b[?2004h\x1b[?2004l")
    check("term paste: not any more after it turned the mode off", off == b"first line\rsecond", None, off)
    cut = shell_bytes(["k v m", "t half", "off"], before="\x1b[?2004h")
    check("term paste: the line broke inside a paste: the end mark comes anyway", cut == b"\x1b[200~half\x1b[201~", None, cut)
    twice = shell_bytes(["k v m", "k v m", "t x", "k v cm", "k v cm", "t y"], before="\x1b[?2004h")
    check("term paste: marks do not double", twice == b"\x1b[200~x\x1b[201~y", None, twice)
    long = "abcdefghij" * 12
    pieces = [f"t {long[i:i + 60]}" for i in range(0, len(long), 60)]
    big = shell_bytes(["k v m"] + pieces + ["k v cm"], before="\x1b[?2004h", pause=600)
    check("term paste: a long text in pieces comes whole", big == b"\x1b[200~" + long.encode() + b"\x1b[201~", None, big[:40])
    test_edge_back()
    print(f"{CHECKS[0]} checks, {len(FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
