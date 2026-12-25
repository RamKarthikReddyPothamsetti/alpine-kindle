#!/usr/bin/env python3
"""Checks for mackeys (the Mac half of apps/SPEC-mackeys.md) and keys.py.

Three kinds; none touches the Mac's keyboard or makes an event tap (that needs Accessibility permission and real key presses):
  logic      `mackeys --test`: made-up events through the pure logic.
  live       `mackeys --test --live`: the real threads (writer, 300 ms rule, stdin control, signals), made-up events on stdin.
  plumbing   keys.py with a pretend ssh and a pretend mackeys, then with the real mackeys in live mode and the real remote script.
  The mouse (SPEC-mackeys 3) is in the same three: its logic (and keys.py's merging of waiting lines) under logic; its pointer (a log file that
  stands for the real pointer: MACKEYS_POINTER_LOG; no system call is made) under live; its lines through keys.py under plumbing.
  python3 companion/test_keys.py [logic|live|plumbing ...]    (default: all; they run side by side)
"""
import bisect, itertools, os, random, select, shutil, signal, struct, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import keys

CHECKS = FAILS = 0
WORK = EXE = None
LOCK = threading.Lock()
NOTICES = {}       # per thread: how many signs the last scenario would have shown

SHIFT, CTRL, ALT, CMD, CAPS = 1 << 17, 1 << 18, 1 << 19, 1 << 20, 1 << 16
LDEV, RDEV = 0x08, 0x10       # the device bits of the Command keys
L, R = 55, 54


def check(cond, msg):
    global CHECKS, FAILS
    with LOCK:
        CHECKS += 1
        if not cond:
            FAILS += 1
            print("FAIL:", msg, flush=True)
    return bool(cond)


def K(kind, kc, flags=0, t=1.0, letters=""):
    return "%s %d %d %.3f %s" % (kind, kc, flags, t, letters)


def run_test(events):
    data = ("\n".join(events) + "\n").encode("utf-8")
    p = subprocess.run([EXE, "--test"], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    parsed, cur, leftovers, notices = [], [], False, 0
    for line in p.stdout.decode("utf-8").splitlines():
        if line in ("swallow", "pass"):
            parsed.append((cur, line))
            cur = []
        elif line == "notice":
            notices += 1
        else:
            cur.append(line)
    if cur:
        leftovers = True
    return p.returncode, parsed, p.stderr.decode("utf-8", "replace"), leftovers, notices


def scenario(events):
    rc, parsed, err, leftovers, NOTICES[threading.get_ident()] = run_test(events)
    check(rc == 0 and not leftovers, "test run is clean: rc=%d leftovers=%s %s" % (rc, leftovers, err[:120]))
    return [l for ls, _ in parsed for l in ls], [d for _, d in parsed]


def notices():
    return NOTICES.get(threading.get_ident(), 0)


def on_seq(t=10.0, first=L, second=R, flags=CMD):
    return [K("down", first, flags, t), K("down", second, flags, t + 0.02),
            K("up", second, flags, t + 0.04), K("up", first, flags, t + 0.06)]


off_seq = on_seq


def mappings():
    lines, decs = scenario(on_seq() + [
        K("down", 0, 0, 11.0, "a"), K("up", 0, 0, 11.1, "a"),
        K("down", 0, SHIFT, 11.2, "A"), K("up", 0, SHIFT, 11.3, "A"),
        K("down", 49, 0, 11.4, " "), K("up", 49, 0, 11.5, " "),
        K("down", 0, 0, 11.6, "é"), K("down", 0, 0, 11.7, "åß"),
        K("down", 0, 0, 11.8, "a\tb"), K("down", 0, 0, 11.9, "\t"),
        K("repeat", 0, 0, 12.0, "x"), K("repeat", 0, 0, 12.1, "x"),
        K("down", 8, CMD, 12.2, "c"), K("down", 0, CTRL, 12.3, "a"),
        K("down", 14, ALT, 12.4, "e"), K("down", 7, CTRL | ALT | SHIFT | CMD, 12.5, "x"),
        K("down", 0, ALT | SHIFT, 12.6, "A"), K("down", 0, CAPS, 12.7, "A"),
        K("down", 0, CTRL, 12.8, ";"), K("down", 0, CMD, 12.9, ""),
    ])
    check(lines[:2] == ["on", "t a"], "letter after on is t TEXT: %r" % lines[:4])
    check("t A" in lines, "shift gives capital text")
    check("t  " in lines, "space gives t plus a space")
    check("t é" in lines and "t åß" in lines, "UTF-8 text goes through as UTF-8")
    check("t ab" in lines, "control characters are removed from TEXT")
    check(lines.count("t x") == 2, "a key's auto-repeat that began on the Kindle makes a line each time")
    check(lines.count("k c m") == 1, "Cmd+C is k c m")
    check(lines.count("k a c") == 1, "Ctrl+A is k a c")
    check(lines.count("k e a") == 1, "Alt+E is k e a")
    check(lines.count("k x casm") == 1, "mods are in order c a s m")
    check(lines.count("k a as") == 1, "Alt+Shift+A is k a as")
    check(lines.count("t A") == 2, "Shift or Caps Lock letter is text, not k")
    check("k ; c" not in lines and lines.count("k c m") == 1, "punctuation with Ctrl makes no line")
    check(all(d == "swallow" for d in decs[4:]), "all swallowed while switched")
    check(decs[:4] == ["pass"] * 4, "flick on events pass")

    named = [(36, "enter"), (76, "enter"), (48, "tab"), (53, "esc"), (51, "back"), (117, "del"),
             (123, "left"), (124, "right"), (125, "down"), (126, "up"), (115, "home"), (119, "end"),
             (116, "pgup"), (121, "pgdn"), (122, "f1"), (120, "f2"), (99, "f3"), (118, "f4"),
             (96, "f5"), (97, "f6"), (98, "f7"), (100, "f8"), (101, "f9"), (109, "f10"),
             (103, "f11"), (111, "f12")]
    evs = on_seq()
    for i, (kc, _) in enumerate(named):
        evs.append(K("down", kc, 0, 11.0 + i * 0.01, ""))
    lines, decs = scenario(evs)
    check(lines[1:] == ["k %s -" % name for _, name in named], "all named keys map as agreed: %r" % lines[1:])
    check(decs[4:] == ["swallow"] * len(named), "named keys are swallowed")
    lines, _ = scenario(on_seq() + [
        K("down", 123, SHIFT, 11.0, ""), K("down", 48, SHIFT, 11.1, ""),
        K("down", 115, CTRL | ALT | SHIFT | CMD, 11.2, ""),
        K("down", 121, CTRL | SHIFT, 11.3, ""), K("down", 36, CMD, 11.4, ""),
    ])
    check(lines == ["on", "k left s", "k tab s", "k home casm", "k pgdn cs", "k enter m"],
          "modifier sets combine on named keys: %r" % lines)
    lines, _ = scenario(on_seq() + [
        K("down", 56, SHIFT, 11.0, ""), K("up", 56, 0, 11.1, ""),
        K("down", 58, ALT, 11.2, ""), K("down", 63, 0, 11.4, ""), K("down", 255, 0, 11.5, ""),
    ])
    check(lines == ["on"], "modifier-only and empty keys make no line")
    _, decs = scenario(on_seq() + [K("down", 56, SHIFT, 11.0, ""), K("down", 255, 0, 11.1, "")])
    check(decs[4:] == ["swallow", "swallow"], "modifier changes are swallowed while switched")
    _, decs = scenario(on_seq() + [K("down", 57, CAPS, 11.0, "")])
    check(decs[4:] == ["pass"], "Caps Lock always passes (the LED and the Mac's flags follow the key)")
    # The cached keyboard layout, asked the way the tap asks it: some letter for the A key.
    rc, parsed, err, _, _ = run_test(["layout 0 0 1.0"])
    got = parsed[0][0][0] if parsed and parsed[0][0] else ""
    check(rc == 0 and got.startswith("letters ") and len(got) == len("letters ") + 1 and got[-1].isalpha(),
          "the cached layout gives one letter for key 0: %r %s" % (got, err[:80]))


def flicks():
    lines, decs = scenario([K("down", 0, 0, 1.0, "a"), K("down", 36, 0, 1.1, "")])
    check(lines == [] and decs == ["pass", "pass"], "in Mac mode keys pass and send nothing")
    lines, decs = scenario([K("down", L, CMD, 1.0), K("up", L, 0, 1.1)])
    check(lines == [] and decs == ["pass", "pass"], "one Command tap does not switch")
    lines, _ = scenario([K("down", L, CMD, 1.0), K("up", L, 0, 1.1), K("down", R, CMD, 1.2), K("up", R, 0, 1.3)])
    check(lines == [], "sequential single Command taps do not switch")
    lines, decs = scenario(on_seq(first=L, second=R))
    check(lines == ["on"] and decs == ["pass"] * 4, "left then right Command switches on, all pass")
    lines, decs = scenario(on_seq(first=R, second=L))
    check(lines == ["on"] and decs == ["pass"] * 4, "right then left Command switches on")
    aborted = [K("down", L, CMD, 1.0), K("down", R, CMD, 1.1), K("down", 0, 0, 1.2, "a"), K("up", L, CMD, 1.3), K("up", R, CMD, 1.4)]
    lines, decs = scenario(aborted)
    check(lines == [] and decs == ["pass"] * 5, "another key between aborts the flick")
    lines, _ = scenario(aborted + on_seq(t=2.0))
    check(lines == ["on"], "a fresh flick works after an aborted one")
    extra = [K("down", L, CMD | SHIFT, 1.0), K("down", R, CMD | SHIFT, 1.1), K("up", L, CMD | SHIFT, 1.2), K("up", R, CMD | SHIFT, 1.3)]
    lines, _ = scenario(extra)
    check(lines == [], "Command flick with Shift held does not switch")
    lines, decs = scenario(on_seq() + off_seq(t=20.0) + [K("down", 0, 0, 21.0, "a")])
    check(lines == ["on", "off"], "same flick switches back and emits off once")
    check(decs[4:8] == ["swallow"] * 4 and decs[8] == "pass", "off-flick events are swallowed, then keys pass")
    lines, decs = scenario(on_seq() + off_seq(t=20.0, first=R, second=L))
    check(lines == ["on", "off"] and decs[-1] == "swallow", "off flick in either order works")
    lines, _ = scenario(on_seq() + [K("down", L, CMD, 20.0), K("down", R, CMD, 20.1), K("down", 0, 0, 20.2, "a"),
                                    K("up", R, CMD, 20.3), K("up", L, CMD, 20.4), K("down", 0, 0, 20.5, "b"), *off_seq(t=21.0)])
    check(lines == ["on", "t a", "t b", "off"], "a key between aborts off flick, still switched")
    lines, decs = scenario(on_seq() + [K("down", L, CMD | SHIFT, 20.0), K("down", R, CMD | SHIFT, 20.1),
                                       K("up", R, CMD | SHIFT, 20.2), K("up", L, CMD | SHIFT, 20.3)])
    check(lines == ["on"], "other modifier aborts off flick")
    lines, decs = scenario(on_seq() + [K("down", L, CMD, 20.0), K("down", R, CMD, 20.1),
                                       K("down", 56, SHIFT, 20.15), K("up", R, CMD, 20.2), K("up", L, CMD, 20.3)])
    check(lines == ["on"], "a modifier event between aborts off flick")
    lines, _ = scenario(on_seq() + [K("down", L, CMD, 20.0), K("up", L, 0, 20.1), *off_seq(t=21.0)])
    check(lines == ["on", "off"], "single Command tap while switched does not go back")
    # A flick is a quick thing: both Commands held for long (a Cmd-click) is none.
    lines, decs = scenario([K("down", L, CMD, 1.0), K("down", R, CMD, 1.1), K("up", R, CMD, 1.9), K("up", L, CMD, 2.0)])
    check(lines == [] and decs == ["pass"] * 4 and notices() == 0, "both Commands held for 1 s is no flick")
    lines, _ = scenario(on_seq() + [K("down", L, CMD, 20.0), K("down", R, CMD, 20.1), K("up", R, CMD, 21.5), K("up", L, CMD, 21.6)])
    check(lines == ["on"], "a slow off flick does not go back")
    lines, _ = scenario([K("down", L, CMD, 1.0), K("down", R, CMD, 1.5), K("up", R, CMD, 1.6), K("up", L, CMD, 1.69)])
    check(lines == ["on"], "0.69 s from the first down to the last up is still a flick")
    lines, _ = scenario([K("down", L, CMD, 1.0), K("down", R, CMD, 1.5), K("up", R, CMD, 1.6), K("up", L, CMD, 1.71)])
    check(lines == [], "0.71 s is not")
    lines, _ = scenario(on_seq(flags=CMD | (1 << 23)))
    check(not lines, "Fn prevents a flick")
    rc, parsed, _, _, _ = run_test([f"layout {i} 0 1" for i in range(-1, 257)])
    check(rc == 0 and len(parsed) == 258, "optimized layout cache handles all key codes")
    # A Command up that never came (the tap was away) must not block the next flick.
    lines, _ = scenario([K("down", L, CMD, 1.0), K("down", 0, 0, 2.0, "a"), *on_seq(t=5.0)])
    check(lines == ["on"], "a Command up that never came is forgotten when an event without the Command flag arrives")
    lines, _ = scenario([K("down", L, CMD, 1.0), K("down", L, CMD, 2.0), *on_seq(t=5.0)])
    check(lines == [], "the same Command down twice: no flick from that muddle")


def flag_events():
    """The tap tells a Command key's down from its up by the flags (the device bits), not by asking the system."""
    both = CMD | LDEV | RDEV
    lines, decs = scenario([f"flags {L} {CMD | LDEV} 10.0 0", f"flags {R} {both} 10.02 0", f"flags {R} {CMD | LDEV} 10.04 0", f"flags {L} 0 10.06 0"])
    check(lines == ["on"] and decs == ["pass"] * 4, "flag changes (device bits) make a flick: %r" % lines)
    lines, _ = scenario([f"flags {R} {CMD | RDEV} 10.0 0", f"flags {L} {both} 10.02 0", f"flags {L} {CMD | RDEV} 10.04 0", f"flags {R} 0 10.06 0"])
    check(lines == ["on"], "the same, right Command first")
    # A Command key's event that carries only the OTHER key's bit is that key's up.
    lines, _ = scenario([f"flags {L} {CMD | LDEV} 10.0 0", f"flags {R} {both} 10.02 0", f"flags {L} {CMD | RDEV} 10.04 0", f"flags {L} {CMD | LDEV} 10.05 0",
                         f"flags {L} 0 10.06 0"])
    check(lines == [], "left up (right still held), then left down again is no flick")
    # A source without device bits: the key state decides (fifth word: 1 = down).
    lines, _ = scenario([f"flags {L} {CMD} 10.0 1", f"flags {R} {CMD} 10.02 1", f"flags {R} {CMD} 10.04 0", f"flags {L} 0 10.06 0"])
    check(lines == ["on"], "no device bits: the key state is asked")
    lines, decs = scenario([f"flags 56 {SHIFT} 10.0 0", "flags 56 0 10.1 0"])
    check(lines == [] and decs == ["pass", "pass"], "Shift flag changes make nothing")


def refusals():
    for name, ev in (("secure", "secure 1 1.0"), ("locked", "lock 1 1.0"), ("asleep", "sleep 1 1.0"), ("session away", "session 0 1.0"),
                     ("tap disabled", "tap disabled 1.0")):
        lines, decs = scenario([ev] + on_seq(t=2.0))
        check(lines == [] and decs[-1] == "pass" and notices() == 0, "no switch and no sign while %s" % name)
    # The Kindle's line is the one thing that only shows a sign.
    lines, decs = scenario(["line gone 1.0"] + on_seq(t=2.0))
    check(lines == [] and decs == ["pass"] * 5 and notices() == 1, "line gone: the flick shows the sign and nothing else (signs %d)" % notices())
    lines, decs = scenario(["line gone 1.0"] + on_seq(t=2.0) + on_seq(t=4.0))
    check(lines == [] and notices() == 2, "each flick shows it again")
    lines, decs = scenario(["line gone 1.0"] + on_seq(t=2.0) + ["line ok 3.0"] + on_seq(t=4.0))
    check(lines == ["on"] and notices() == 1, "line ok: the next flick switches")
    lines, decs = scenario(["line gone 1.0", "secure 1 1.5"] + on_seq(t=2.0))
    check(lines == [] and notices() == 0, "no sign about the line while secure input is on (it would not say why)")
    lines, decs = scenario(["line gone 1.0", K("down", L, CMD, 2.0), K("down", R, CMD, 2.1), K("down", 0, 0, 2.2, "a"),
                            K("up", R, CMD, 2.3), K("up", L, CMD, 2.4)])
    check(lines == [] and notices() == 0, "line gone and a key between: no flick, no sign")
    lines, decs = scenario(["line gone 1.0", K("down", L, CMD, 2.0), K("down", R, CMD, 3.0), K("up", R, CMD, 3.1), K("up", L, CMD, 3.2)])
    check(lines == [] and notices() == 0, "line gone and a slow flick: no sign")
    cases = [("secure 1 20.0", "secure 0 21.0"), ("lock 1 20.0", "lock 0 21.0"), ("sleep 1 20.0", "sleep 0 21.0"),
             ("session 0 20.0", "session 1 21.0"), ("tap disabled 20.0", "tap ok 21.0")]
    for back, clear in cases:
        lines, decs = scenario(on_seq(t=10.0) + [back, K("down", 0, 0, 20.1, "a"), clear] + on_seq(t=30.0))
        check(lines == ["on", "off", "on"], "back with off, then works again: %s (%r)" % (back, lines))
        check(decs[4] == "pass" and decs[5] == "pass", "key right after %s passes" % back)
    lines, decs = scenario(on_seq(t=10.0) + ["line gone 20.0", K("down", 0, 0, 20.1, "a")])
    check(lines == ["on"] and decs[4:6] == ["pass", "pass"], "line gone goes back without a doomed off")
    lines, _ = scenario(on_seq(t=10.0) + ["line gone 20.0", "line ok 21.0"] + on_seq(t=30.0))
    check(lines == ["on", "on"], "line ok lets a flick work again")
    lines, decs = scenario(on_seq(t=10.0) + ["sleep 1 20.0", K("up", L, 0, 20.1)])
    check(lines == ["on", "off"] and decs[-1] == "pass", "an unsafe state with a flick half done: back, the rest passes")


def held_keys():
    """A key's repeats and up follow its down: neither side keeps a key it thinks is held."""
    lines, decs = scenario(on_seq() + [K("repeat", 0, letters="a"), K("up", 0)])
    check(lines == ["on"] and decs[-2:] == ["pass", "pass"], "key held before the tap started stays on the Mac")
    lines, decs = scenario([K("down", 0, 0, 5.0, "a")] + on_seq(t=5.1) + [K("repeat", 0, 0, 5.3, "a"), K("repeat", 0, 0, 5.4, "a"),
                                                                       K("up", 0, 0, 5.5, "a"), K("down", 0, 0, 6.0, "b")])
    check(lines == ["on", "t b"], "key held while switching: its repeats make no line: %r" % lines)
    check(decs[5:8] == ["pass", "pass", "pass"] and decs[8] == "swallow", "...and its repeats and up pass to the Mac: %r" % decs)
    lines, decs = scenario(on_seq() + [K("down", 0, 0, 11.0, "a")] + off_seq(t=12.0) + [K("repeat", 0, 0, 13.0, "a"), K("up", 0, 0, 13.1, "a"),
                                                                                       K("down", 0, 0, 14.0, "c")])
    check(lines == ["on", "t a", "off"], "key held while switching back: no line after the off: %r" % lines)
    check(decs[-3:] == ["swallow", "swallow", "pass"], "...its repeats and up are swallowed (the Mac never saw its down): %r" % decs)
    lines, decs = scenario([K("down", 0, 0, 5.0, "a"), K("up", 0, 0, 5.1, "a")] + on_seq(t=6.0) + [K("down", 0, 0, 7.0, "a"), K("up", 0, 0, 7.1, "a")])
    check(lines == ["on", "t a"] and decs[-2:] == ["swallow", "swallow"], "a key that was fully typed on the Mac does not stay Mac-owned")
    lines, decs = scenario([K("down", 0, 0, 5.0, "a")] + on_seq(t=5.1) + ["tap disabled 6.0", "tap ok 6.1"] + on_seq(t=7.0) + [K("down", 0, 0, 8.0, "a"), K("up", 0, 0, 8.1, "a")])
    check(lines == ["on", "off", "on", "t a"] and decs[-2:] == ["swallow", "swallow"], "after a disabled tap nothing stale is remembered")


def writes():
    lines, decs = scenario(on_seq(t=10.0) + ["write 2000 20.0", K("down", 0, 0, 20.1, "a")])
    check(lines == ["on", "t a"] and decs[-1] == "swallow", "a write of exactly 2 s is still fine")
    lines, decs = scenario(on_seq(t=10.0) + ["write 0 20.0", "write 20 20.1", K("down", 0, 0, 20.2, "b")])
    check(lines == ["on", "t b"], "quick writes keep swallowing")
    lines, decs = scenario(on_seq(t=10.0) + ["write 2001 20.0", K("down", 0, 0, 20.1, "a")])
    check(lines == ["on"] and "off" not in lines, "write over 2 s goes back at once")
    check(decs[4:6] == ["pass", "pass"], "write timeout event and next key pass")
    lines, decs = scenario(on_seq(t=10.0) + ["write -1 20.0", K("down", 0, 0, 20.1, "a")])
    check(lines == ["on"] and decs[-1] == "pass", "failed write goes back without off")
    lines, decs = scenario(on_seq(t=10.0) + ["write 2001 20.0", "write 10 20.1", K("down", 0, 0, 20.2, "a")])
    check(lines == ["on"] and decs[-1] == "pass", "a later quick write does not undo a broken line")


def heartbeat():
    lines, decs = scenario(on_seq(t=10.0) + ["tick 12.05", "tick 12.06", "tick 13.0", "tick 14.06", "tick 16.1"])
    check(lines == ["on", ".", ".", "."], "dot at 2 s intervals after on: %r" % lines)
    check(decs[4:] == ["pass"] * 5, "ticks are not swallowed/pass keys: %r" % decs[4:])
    lines, _ = scenario(["tick 10.0", "tick 20.0"])
    check(lines == [], "no dots while on the Mac")
    lines, _ = scenario(on_seq(t=10.0) + ["tick 12.06", *off_seq(t=14.0), "tick 20.0"])
    check(lines == ["on", ".", "off"], "no dots after going back")
    lines, _ = scenario(on_seq(t=10.0) + ["end 20.0", K("down", 0, 0, 20.1, "a")])
    check(lines == ["on", "off"], "end sends off and gives the keyboard back")
    lines, _ = scenario(["end 20.0"])
    check(lines == [], "end on the Mac sends nothing")


def random_keys():
    rng = random.Random(20261220)
    events, expected, decisions = [], [], []
    tablet = False
    for i in range(20000):
        if rng.randrange(50) == 0:
            events.extend(on_seq(i))
            decisions.extend(["swallow" if tablet else "pass"] * 4)
            tablet = not tablet
            expected.append("on" if tablet else "off")
        kc, flags, text, line = rng.choice([(0, 0, "a", "t a"), (1, SHIFT, "S", "t S"),
                                            (8, CTRL, "c", "k c c"), (36, 0, "", "k enter -"),
                                            (125, 0, "", "k down -"), (0, CMD, "a", "k a m")])
        count = 1 + rng.randrange(3)
        for kind in ["down"] + ["repeat"] * (count - 1) + ["up"]:
            events.append(K(kind, kc, flags, i + 0.2, text))
            decisions.append("swallow" if tablet else "pass")
        if tablet: expected.extend([line] * count)
    lines, actual = scenario(events)
    check(lines == expected and actual == decisions, "seed 20261220: 20000 strokes across switches, exact lines and decisions")



# ---- the mouse: logic ---------------------------------------------------------------------------------------------------

def mv(dx, dy, t, btn=None): return "mmove %d %d %.6f%s" % (dx, dy, t, "" if btn is None else " %d" % btn)
def md(b, t): return "mdown %d %.6f" % (b, t)
def mu(b, t): return "mup %d %.6f" % (b, t)
def wh(dy, t): return "wheel %d %.6f" % (dy, t)
def k_down(letter, t): return K("down", 0, 0, t, letter)


def timed(events):
    """Per event: its lines and its decision (every event answers once)."""
    rc, parsed, err, leftovers, _ = run_test(events)
    check(rc == 0 and not leftovers and len(parsed) == len(events), "test run is clean: rc=%d %d answers for %d events %s" % (rc, len(parsed), len(events), err[:100]))
    return parsed


def mouse_basics():
    lines, decs = scenario([mv(1, 1, 1.0), md(0, 1.1), mu(0, 1.2), wh(3, 1.3), md(1, 1.4), mu(1, 1.5)])
    check(lines == [] and decs == ["pass"] * 6, "Mac mode: every mouse event passes, nothing is sent")
    lines, decs = scenario(on_seq() + [mv(3, 4, 11.0), md(0, 11.1), mu(0, 11.2), wh(-5, 11.3), md(1, 11.4), mu(1, 11.5), md(2, 11.6), mu(2, 11.7), mv(1, 0, 11.8), wh(0, 11.9)])
    check(lines == ["on", "m 3 4", "b 1", "b 0", "w -5", "k esc -", "m 1 0"] and decs[:4] == ["pass"] * 4 and decs[4:] == ["swallow"] * 10,
          "switched: all swallowed, the right button is Back (Esc), other buttons are not sent, the rest in order: %r" % lines)
    lines, decs = scenario(on_seq() + [md(0, 11.0), md(0, 11.01), mu(0, 11.02), mu(0, 11.03)])
    check(lines == ["on", "b 1", "b 0"] and decs[4:] == ["swallow"] * 3 + ["pass"], "a second down makes no second line, an up with no down passes: %r %r" % (lines, decs[4:]))
    lines, decs = scenario(on_seq() + [mu(0, 11.0), mv(0, 0, 11.1), mv(5, -5, 11.2), mv(-5, 5, 11.205), mv(5, -5, 11.21), wh(7, 11.3), wh(-7, 11.305), wh(7, 11.31), "tick 11.4"])
    check(lines == ["on", "m 5 -5", "w 7"] and decs[4:] == ["pass"] + ["swallow"] * 7 + ["pass"],
          "movement and wheel that add up to nothing leave no `0 0` line: %r %r" % (lines, decs))
    lines, _ = scenario(on_seq() + [mv(1, 1, 11.0), mv(1, 1, 11.005), mv(1, 1, 11.01), mv(1, 1, 11.015), "tick 11.0199", "tick 11.03", "tick 11.04"])
    check(lines == ["on", "m 1 1", "m 3 3"], "movement within 20 ms waits and goes out added up at the next tick: %r" % lines)
    lines, _ = scenario(on_seq() + [mv(1, 1, 11.0), mv(1, 1, 11.01), md(0, 11.011), mv(2, 0, 11.012), mu(0, 11.013), k_down("a", 11.014)])
    check(lines == ["on", "m 1 1", "m 1 1", "b 1", "m 2 0", "b 0", "t a"], "a button or key line forces the waiting movement out first: %r" % lines)
    lines, _ = scenario(on_seq() + [mv(1, 1, 11.0), wh(4, 11.001), wh(4, 11.002), md(0, 11.003)])
    check(lines == ["on", "m 1 1", "w 4", "w 4", "b 1"], "wheel waits too and is forced out before a button: %r" % lines)
    lines, decs = scenario(on_seq() + [K("down", 0, 0, 11.0, "a"), mv(1, 1, 11.1), K("up", 0, 0, 11.2, "a")] + off_seq(t=12.0) + [mv(1, 1, 13.0), wh(1, 13.1), md(0, 13.2), mu(0, 13.3)])
    check(lines == ["on", "t a", "m 1 1", "off"] and decs[-4:] == ["pass"] * 4, "nothing is sent after off: %r %r" % (lines, decs[-4:]))
    # buttons: who owns a drag
    lines, decs = scenario([md(0, 1.0)] + on_seq(t=2.0) + [mv(5, 5, 3.0, 0), mv(1, 1, 3.1), mu(0, 3.2), mv(1, 1, 3.3)])
    check(lines == ["on", "m 1 1", "m 1 1"] and decs[5:] == ["pass", "swallow", "pass", "swallow"],
          "a button the Mac saw go down keeps its drag and its up: %r %r" % (lines, decs))
    lines, decs = scenario(on_seq() + [md(0, 11.0)] + off_seq(t=12.0) + [mv(2, 2, 13.0, 0), mu(0, 13.1), mv(1, 1, 13.2), md(0, 13.3), mu(0, 13.4)])
    check(lines == ["on", "b 1", "b 0", "off"] and decs[-5:] == ["pass", "swallow", "pass", "pass", "pass"],
          "button down on the Kindle, switch back, button up later: b 0 before off, the up is taken, the rest is the Mac's again: %r %r" % (lines, decs[-5:]))
    lines, decs = scenario([md(1, 1.0)] + on_seq(t=2.0) + [mu(1, 3.0), md(1, 3.1), mu(1, 3.2)])
    check(decs[-3:] == ["pass", "swallow", "swallow"], "a right button the Mac saw go down gets its up, a new one is taken: %r" % decs[-3:])
    # a click does not cancel the switch any more; a click inside a flick aborts the flick
    lines, _ = scenario(on_seq() + [md(0, 11.0), mu(0, 11.1), k_down("a", 11.2)])
    check(lines == ["on", "b 1", "b 0", "t a"], "a click while switched does not go back")
    lines, _ = scenario([K("down", L, CMD, 1.0), K("down", R, CMD, 1.1), md(0, 1.2), mu(0, 1.25), K("up", R, CMD, 1.3), K("up", L, CMD, 1.4)])
    check(lines == [], "a click between the two Commands is no flick")


WAYS_BACK = [("the flick", None), ("secure input", "secure 1 T"), ("screen lock", "lock 1 T"), ("sleep", "sleep 1 T"), ("session away", "session 0 T"),
             ("tap disabled", "tap disabled T"), ("end (signal, stdin end)", "end T")]


def mouse_ways_back():
    for name, ev in WAYS_BACK:
        for held in (False, True):
            evs = on_seq() + [mv(3, 4, 11.0), mv(1, 1, 11.001)] + ([md(0, 11.002), mv(2, 2, 11.003)] if held else [])
            evs += off_seq(t=20.0) if ev is None else [ev.replace("T", "20.000")]
            evs += [mv(9, 9, 21.0), mu(0, 21.1), mv(1, 1, 21.2), wh(3, 21.3), md(0, 22.0), mu(0, 22.1)]
            lines, decs = scenario(evs)
            want = ["on", "m 3 4", "m 1 1"] + (["b 1", "m 2 2", "b 0"] if held else []) + ["off"]
            check(lines == want, "way back by %s%s: waiting movement, b 0, then off, nothing after: %r" % (name, ", button down" if held else "", lines))
            tail = decs[-6:]
            up_taken = held and name != "tap disabled"   # a disabled tap forgets what it took: the late up passes
            check(tail == ["pass", "swallow" if up_taken else "pass", "pass", "pass", "pass", "pass"], "way back by %s: the Mac has its mouse at once: %r" % (name, tail))
    # No line: nothing can be sent, not even b 0 (the Kindle lets go by itself: rk_here() is false after 5 s without a line).
    for name, ev in (("line gone", "line gone 20.0"), ("slow write", "write 2001 20.0"), ("failed write", "write -1 20.0")):
        lines, decs = scenario(on_seq() + [mv(3, 4, 11.09), md(0, 11.1), mv(1, 1, 11.101), ev, mv(9, 9, 21.0), mu(0, 21.1), mv(1, 1, 21.2)])
        check(lines == ["on", "m 3 4", "b 1"] and decs[-3:] == ["pass", "swallow", "pass"], "way back by %s: no line, so no more lines; the Mac has its mouse: %r %r" % (name, lines, decs[-3:]))
    lines, decs = scenario(on_seq() + [md(0, 11.0)] + ["line gone 12.0", "line ok 13.0"] + on_seq(t=14.0) + [mu(0, 15.0), md(0, 15.1), mu(0, 15.2)])
    check(lines == ["on", "b 1", "on", "b 1", "b 0"], "a new stay after line gone starts clean (no old b 0 or movement): %r" % lines)


def mouse_random():
    # 1. only movement and wheel, random pauses: exact sums, at most 50 of each kind in any second, never 0 0
    rng = random.Random(20261221)
    evs, times, t = on_seq(1.0), [1.0, 1.02, 1.04, 1.06], 2.0
    sx = sy = sw = 0
    for i in range(20000):
        dt = rng.choice([0.0002, 0.0005, 0.001, 0.003, 0.01, 0.019, 0.02, 0.021, 0.05, 0.2, 0.7])
        for k in range(1, min(int(dt / 0.012), 40) + 1):         # the 12 ms housekeeping ticks that run in between
            evs.append("tick %.6f" % round(t + 0.012 * k, 6)); times.append(round(t + 0.012 * k, 6))
        t = round(t + dt, 6)
        if rng.random() < 0.7:
            dx, dy = rng.randint(-40, 40), rng.randint(-40, 40)
            evs.append(mv(dx, dy, t)); sx += dx; sy += dy
        else:
            dy = rng.randint(-30, 30)
            evs.append(wh(dy, t)); sw += dy
        times.append(t)
    for k in range(1, 5):
        evs.append("tick %.6f" % round(t + 0.012 * k, 6)); times.append(round(t + 0.012 * k, 6))
    parsed = timed(evs)
    mt, wt, gx, gy, gw, bad = [], [], 0, 0, 0, 0
    for (ls, _), tm in zip(parsed, times):
        for l in ls:
            p = l.split()
            if p[0] == "m": gx += int(p[1]); gy += int(p[2]); mt.append(tm); bad += p[1:] == ["0", "0"]
            elif p[0] == "w": gw += int(p[1]); wt.append(tm); bad += p[1] == "0"
    check((gx, gy, gw) == (sx, sy, sw) and bad == 0, "20000 random moves and wheel steps: the sums are exact and there is no empty line: %r vs %r" % ((gx, gy, gw), (sx, sy, sw)))
    for kind, ts in (("m", mt), ("w", wt)):
        worst = max((bisect.bisect_left(ts, x + 1.0 - 1e-9) - i for i, x in enumerate(ts)), default=0)
        check(len(ts) > 500 and worst <= 50, "at most 50 `%s` lines in any second (worst %d of %d lines)" % (kind, worst, len(ts)))

    # 2. everything mixed, flicks included: order, b 1 / b 0, nothing outside on..off, exact sums at every button and key line
    rng = random.Random(20261222)
    evs, times, t, tablet = [], [], 100.0, False
    exp, sx, sy, sw = [], 0, 0, 0
    def add(e, dt):
        nonlocal t
        for k in range(1, min(int(dt / 0.012), 30) + 1):
            evs.append("tick %.6f" % round(t + 0.012 * k, 6)); times.append(round(t + 0.012 * k, 6))
        t = round(t + dt, 6)
        evs.append(e % t); times.append(t)
    for i in range(20000):
        dt = rng.choice([0.0005, 0.001, 0.003, 0.01, 0.02, 0.05, 0.3])
        r = rng.random()
        if r < 0.50:
            dx, dy = rng.randint(-9, 9), rng.randint(-9, 9)
            add("mmove %d %d %%.6f" % (dx, dy), dt)
            if tablet: sx += dx; sy += dy
        elif r < 0.65:
            dy = rng.randint(-9, 9)
            add("wheel %d %%.6f" % dy, dt)
            if tablet: sw += dy
        elif r < 0.78:
            add("mdown 0 %.6f", dt)
            if tablet: exp.append(("b 1", sx, sy, sw))
            for _ in range(rng.randint(0, 3)):
                dx = rng.randint(-9, 9)
                add("mmove %d 0 %%.6f" % dx, 0.001)
                if tablet: sx += dx
            add("mup 0 %.6f", 0.002)
            if tablet: exp.append(("b 0", sx, sy, sw))
        elif r < 0.86:
            add("mdown 1 %.6f", dt); add("mup 1 %.6f", 0.01)
            if tablet: exp.append(("k esc -", sx, sy, sw))
        elif r < 0.94:
            add("down 0 0 %.6f a", dt); add("up 0 0 %.6f a", 0.01)
            if tablet: exp.append(("t a", sx, sy, sw))
        else:
            base = round(t + 0.05, 6)
            evs.extend(on_seq(base)); times.extend([base, base + 0.02, base + 0.04, base + 0.06]); t = round(base + 0.06, 6)
            tablet = not tablet
            exp.append(("on" if tablet else "off", sx, sy, sw))
    evs.append("tick %.6f" % round(t + 0.1, 6)); times.append(round(t + 0.1, 6))
    parsed = timed(evs)
    inside, gx, gy, gw, ei, ok, outside = False, 0, 0, 0, 0, True, 0
    mtimes, others = [], []
    for (ls, _), tm in zip(parsed, times):
        for l in ls:
            p = l.split()
            if l == "on": outside += inside; inside = True
            elif l == "off": outside += not inside; inside = False
            else: outside += not inside
            if p[0] == "m": gx += int(p[1]); gy += int(p[2]); mtimes.append(tm); ok &= p[1:] != ["0", "0"]
            elif p[0] == "w": gw += int(p[1]); ok &= p[1] != "0"
            elif l != ".":
                others.append(tm)
                if ei >= len(exp) or exp[ei] != (l, gx, gy, gw):
                    if ok: print("   first difference at line %d: got %r with sums %d %d %d, wanted %r" % (ei, l, gx, gy, gw, exp[ei] if ei < len(exp) else None))
                    ok = False
                ei += 1
    check(ok and ei == len(exp) and outside == 0 and (gx, gy, gw) == (sx, sy, sw) and len(exp) > 2000,
          "mixed run: %d on/off/button/key lines in the right order with exact sums at each; nothing outside on..off (%d); end sums exact" % (len(exp), outside))
    names = [e[0] for e in exp]
    check(all(names[i + 1] == "b 0" for i in range(len(names) - 1) if names[i] == "b 1"), "in the mixed run every b 1 is followed by its b 0")
    worst = max((bisect.bisect_left(mtimes, x + 1.0 - 1e-9) - i - (bisect.bisect_left(others, x + 1.0 - 1e-9) - bisect.bisect_left(others, x)) for i, x in enumerate(mtimes)), default=0)
    check(worst <= 50, "mixed run: `m` lines in any second stay at 50 plus the lines forced out by a button or key line (worst excess %d)" % worst)


def mouse_logic_tests():
    for f in (mouse_basics, mouse_ways_back, mouse_random): f()


# ---- keys.py: waiting movement lines are merged on a slow line --------------------------------------------------------

def merge_tests():
    buf = bytearray()
    keys.merge_into(buf, b"m 1 2\nm 3 4\nw 5\nw -5\nm 1 1\nb 1\nm 1 0\nm -1 0\nb 0\nm 1 0\n.\nm 1 0\n\nm 1 0\nt a\nm 2 0\nw 1\nm 3 0\nm 4 0\n")
    check(bytes(buf) == b"m 5 7\nb 1\nb 0\nm 1 0\n.\nm 1 0\n\nm 1 0\nt a\nm 2 0\nw 1\nm 7 0\n",
          "merge: neighbours of one kind add up, never across a button, key, beat or other kind; a sum of 0 leaves no line: %r" % bytes(buf))
    buf = bytearray(b"m 1 1\n"); keys.merge_into(buf, b"m 2 2\n", mid=True)
    check(bytes(buf) == b"m 1 1\nm 2 2\n", "merge: a line ssh has started is never changed")
    buf = bytearray(b"b 1\nm 1 1\n"); keys.merge_into(buf, b"m 2 2\n", mid=True)
    check(bytes(buf) == b"b 1\nm 3 3\n", "merge: only the first line can be the started one")
    buf = bytearray(); keys.merge_into(buf, b"".join(b"m 1 -1\nw 2\n" if i % 2 else b"m 1 -1\n" for i in range(1000)))
    check(buf.count(b"\n") <= 1000, "merge: a long queue of small steps shrinks")
    buf = bytearray(); keys.merge_into(buf, b"m 1 1\nm -1 -1\n"); keys.merge_into(buf, b"m 4 4\n")
    check(bytes(buf) == b"m 4 4\n", "merge: a zero sum removes the line, later lines still fit: %r" % bytes(buf))
    for bad in (b"m 1\n", b"m a b\n", b"m 1 2 3\n", b"mm 1 2\n", b"w 1 2\n"):
        buf = bytearray(b"m 1 1\nw 1\n"); keys.merge_into(buf, bad)
        check(bytes(buf) == b"m 1 1\nw 1\n" + bad, "merge: a line that is not exactly ours is only appended: %r" % bad)
    # Random: ssh takes random pieces while lines are added. The other lines come out in the same order, the sums of
    # movement and wheel between two other lines are the same, every line is whole.
    rng = random.Random(7)
    nz = lambda: rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])      # mackeys never sends 0 0 or w 0
    pick = [lambda: "m %d %d" % (nz(), rng.randint(-5, 5)), lambda: "w %d" % nz(), lambda: rng.choice(["b 1", "b 0", "t a", ".", "k enter -", ""]),
            lambda: "m %d %d" % (rng.randint(-5, 5), nz())]
    def summary(lines):
        out, m, w = [], [0, 0], 0
        for l in lines + ["#"]:
            p = l.split()
            if p[:1] == ["m"]: m[0] += int(p[1]); m[1] += int(p[2])
            elif p[:1] == ["w"]: w += int(p[1])
            else: out.append((tuple(m), w)); out.append(l); m, w = [0, 0], 0
        return out
    ok, slim = True, 0
    for trial in range(300):
        src = [rng.choice(pick)() for _ in range(rng.randint(1, 120))]
        buf, sent, mid, i = bytearray(), b"", False, 0
        while i < len(src):
            n = rng.randint(1, 4)
            keys.merge_into(buf, ("\n".join(src[i:i + n]) + "\n").encode(), mid); i += n
            if rng.random() < 0.5 and buf:
                n = rng.randint(1, len(buf))
                mid = buf[n - 1] != 10; sent += bytes(buf[:n]); del buf[:n]
        sent += bytes(buf)
        got = sent.decode().split("\n")[:-1]
        ok &= sent.endswith(b"\n") and summary(got) == summary(src) and not any(l in ("m 0 0", "w 0") for l in got)
        slim += len(src) - len(got)
    check(ok and slim > 0, "merge: 300 random queues with random slow writes: order and exact sums kept, no empty line (%d lines saved)" % slim)


def editing_and_paste_tests():
    """The editing keys with Option, Command, Control (as lines, held keys repeat them), and Cmd+V: the clipboard as lines (a fake clipboard file; never the real one)."""
    named = [(51, "back"), (117, "del"), (123, "left"), (124, "right"), (126, "up"), (125, "down")]
    evs = on_seq()
    t = 11.0
    for kc, _ in named:
        for flags in (ALT, CMD, ALT | SHIFT):
            evs.append(K("down", kc, flags, t)); t += 0.01
    lines, decs = scenario(evs)
    want = ["on"] + ["k %s %s" % (n, m) for _, n in named for m in ("a", "m", "as")]
    check(lines == want, "Option, Cmd and Shift with Backspace, Del and the arrows: %r" % lines[:6])
    # the emacs keys: a letter with Control (ASCII letters even on another layout: the letters come from the Latin layout)
    lines, _ = scenario(on_seq() + [K("down", kc, CTRL, 11.0 + i * .01, ch) for i, (kc, ch) in enumerate([(0, "a"), (14, "e"), (40, "k"), (13, "w"), (32, "u"), (2, "d"), (4, "h")])])
    check(lines == ["on", "k a c", "k e c", "k k c", "k w c", "k u c", "k d c", "k h c"], "Ctrl+A E K W U D H: %r" % lines)
    # a held Option+Backspace repeats the line with its modifiers; the up makes none
    lines, decs = scenario(on_seq() + [K("down", 51, ALT, 11.0), K("repeat", 51, ALT, 11.4), K("repeat", 51, ALT, 11.45), K("up", 51, ALT, 11.5)])
    check(lines == ["on", "k back a", "k back a", "k back a"], "a held Option+Backspace repeats: %r" % lines)
    check(decs[4:] == ["swallow"] * 4, "all of them taken")
    lines, _ = scenario(on_seq() + [K("down", 51, CMD, 11.0), K("repeat", 51, CMD, 11.4), K("up", 51, CMD, 11.5), K("down", 123, ALT, 11.6), K("repeat", 123, ALT, 11.7)])
    check(lines == ["on", "k back m", "k back m", "k left a", "k left a"], "a held Cmd+Backspace and Option+Left repeat: %r" % lines)
    # Cmd+V
    clip = os.path.join(WORK, "clipboard.txt")
    os.environ["MACKEYS_FAKE_CLIPBOARD"] = clip

    def paste(text, events=None):
        with open(clip, "w", encoding="utf-8") as f: f.write(text)
        lines, decs = scenario(on_seq() + (events or [K("down", 9, CMD, 11.0, "v")]))
        return lines[1:], decs
    got, decs = paste("hello world")
    check(got == ["k v m", "t hello world", "k v cm"] and decs[4:] == ["swallow"], "a paste: marks and text: %r" % got)
    got, _ = paste("one\ntwo\r\nthree\rfour\n")
    check(got == ["k v m", "t one", "k enter -", "t two", "k enter -", "t three", "k enter -", "t four", "k enter -", "k v cm"], "line breaks are Enter, \\r\\n one: %r" % got)
    got, _ = paste("a\tb\x00c\x1bd\x7f\u0085e")
    check(got == ["k v m", "t a bcde", "k v cm"], "a tab is a space, control characters are left out: %r" % got)
    got, _ = paste("")
    check(got == [], "an empty clipboard sends nothing at all: %r" % got)
    got, _ = paste("\x00\x01")
    check(got == [], "a clipboard of control characters sends nothing")
    long = "caf\u00e9 \u043f\u0440\u0438\u0432\u0435\u0442 " * 40
    got, _ = paste(long)
    pieces = [l[2:] for l in got if l.startswith("t ")]
    check("".join(pieces) == long and all(len(p.encode()) <= 60 for p in pieces) and got[0] == "k v m" and got[-1] == "k v cm", "a long text in pieces of at most 60 bytes, whole, no letter cut: %d pieces" % len(pieces))
    got, _ = paste("x" * 12000)
    check("".join(l[2:] for l in got if l.startswith("t ")) == "x" * 10000, "at most 10,000 letters")
    got, _ = paste("\U0001F600" * 50)
    check("".join(l[2:] for l in got if l.startswith("t ")) == "\U0001F600" * 50 and all(len(l[2:].encode()) <= 60 for l in got if l.startswith("t ")), "emoji pieces are whole")
    got, _ = paste("abc", [K("down", 9, CMD, 11.0, "v"), K("repeat", 9, CMD, 11.5, "v"), K("up", 9, CMD, 11.6, "v")])
    check(got == ["k v m", "t abc", "k v cm"], "a held Cmd+V pastes once: %r" % got)
    got, _ = paste("abc", [K("down", 9, CMD | SHIFT, 11.0, "v")])
    check(got == ["k v m", "t abc", "k v cm"], "Cmd+Shift+V pastes too")
    got, _ = paste("abc", [K("down", 9, CMD | ALT, 11.0, "v"), K("down", 9, CTRL, 11.1, "v"), K("down", 9, 0, 11.2, "v")])
    check(got == ["k v am", "k v c", "t v"], "Cmd+Option+V and Ctrl+V are plain keys, V alone is text: %r" % got)
    # not switched: the Mac pastes by itself, nothing goes to the Kindle and the key passes
    with open(clip, "w") as f: f.write("secret")
    lines, decs = scenario([K("down", 9, CMD, 11.0, "v")])
    check(lines == [] and decs == ["pass"], "not switched: Cmd+V is the Mac's: %r %r" % (lines, decs))
    del os.environ["MACKEYS_FAKE_CLIPBOARD"]
    got, _ = scenario(on_seq() + [K("down", 9, CMD, 11.0, "v")])
    check(got == ["on"], "with no fake clipboard the test run reads nothing (never the real one): %r" % got)


def logic_tests():
    for f in (mappings, flicks, flag_events, refusals, held_keys, writes, heartbeat, random_keys, mouse_logic_tests, merge_tests, editing_and_paste_tests): f()


# ---- the real Runtime, `mackeys --test --live` -------------------------------------------------------------------------

def flick_lines():
    return [f"flags {L} {CMD | LDEV}", f"flags {R} {CMD | LDEV | RDEV}", f"flags {R} {CMD | LDEV}", f"flags {L} 0"]


class Live:
    """mackeys --test --live. Its stdout (what goes to the Kindle) and stderr (swallow / pass / ok) are collected by threads
    with the time of each line; with reader=False stdout is a pipe of ours that nobody reads (r is our end: close it = the reader died)."""
    def __init__(self, reader=True, env=None):
        self.out, self.err, self.r = [], [], None
        if reader:
            self.p = subprocess.Popen([EXE, "--test", "--live"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            streams = ((self.p.stdout, self.out), (self.p.stderr, self.err))
        else:
            self.r, w = os.pipe()
            self.p = subprocess.Popen([EXE, "--test", "--live"], stdin=subprocess.PIPE, stdout=w, stderr=subprocess.PIPE, env=env)
            os.close(w)
            streams = ((self.p.stderr, self.err),)
        self.t0 = time.monotonic()
        for stream, sink in streams:
            threading.Thread(target=self._read, args=(stream, sink), daemon=True).start()

    def _read(self, stream, sink):
        for raw in iter(stream.readline, b""):
            sink.append((time.monotonic() - self.t0, raw.decode("utf-8", "replace").rstrip("\n")))

    def send(self, *lines):
        try:
            self.p.stdin.write(("\n".join(lines) + "\n").encode()); self.p.stdin.flush()
        except OSError: pass

    def flick(self): self.send(*flick_lines())

    def keepalive(self, on=True):
        """What keys.py does: `alive` every 150 ms (the line expires 0.6 s after the last one)."""
        self.beating = on
        if on:
            def beat():
                while self.beating and self.p.poll() is None:
                    self.send("alive"); time.sleep(0.15)
            threading.Thread(target=beat, daemon=True).start()

    def wait_for(self, sink, n, timeout=3.0):
        end = time.monotonic() + timeout
        while len(sink) < n and time.monotonic() < end: time.sleep(0.01)
        return len(sink) >= n

    def read_raw(self, timeout=2.0):
        """What arrived on our own pipe (reader=False)."""
        got, end = b"", time.monotonic() + timeout
        while time.monotonic() < end and b"on\n" not in got:
            if select.select([self.r], [], [], 0.05)[0]: got += os.read(self.r, 4096)
        return got

    def ready(self):
        self.send("line ok"); time.sleep(0.15)

    def end(self, sig=None, close=True, timeout=3):
        if sig: self.p.send_signal(sig)
        if close:
            try: self.p.stdin.close()
            except OSError: pass
        try: rc = self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            self.p.kill(); rc = None
        time.sleep(0.15)   # the reader threads take the last lines
        return rc


def texts(sink): return [t for _, t in sink]


def live_tests():
    # A line that is not ready: the flick changes nothing and writes nothing.
    lv = Live()
    lv.flick(); lv.send("down 0 0 a")
    lv.wait_for(lv.err, 5)
    check(texts(lv.err) == ["pass"] * 5 and texts(lv.out) == [], "live: no line yet: flick and key pass, nothing is written: %r %r" % (lv.err, lv.out))
    # line ok: switches, types, dots, and goes back
    lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
    lv.send("down 0 0 a", "repeat 0 0 a", "down 36 0 ", "up 36 0 ", "down 8 1048576 c")
    lv.wait_for(lv.out, 5)
    check(texts(lv.out) == ["on", "t a", "t a", "k enter -", "k c m"], "live: on, then the typed lines in order: %r" % texts(lv.out))
    check(texts(lv.err)[5:] == ["pass"] * 4 + ["swallow"] * 5, "live: the flick passes, the typed keys are swallowed: %r" % texts(lv.err))
    t_on = lv.out[0][0]
    for _ in range(12):
        lv.send("alive")
        if lv.wait_for(lv.out, 6, timeout=0.25): break
    check(len(lv.out) >= 6 and lv.out[5][1] == "." and 1.9 < lv.out[5][0] - t_on < 2.6, "live: a dot about 2 s after on: %r" % lv.out[5:])
    n = len(lv.out)
    lv.send("line gone", "down 0 0 b"); lv.wait_for(lv.err, 15)
    check(texts(lv.err)[-1] == "pass" and len(lv.out) == n and lv.p.poll() is None, "live: line gone: no off, next key passes, process stays")
    lv.ready(); lv.flick(); lv.wait_for(lv.out, n + 1)
    check(texts(lv.out)[n:] == ["on"], "live: a new line works again with the same process: %r" % texts(lv.out)[n:])
    t0 = time.monotonic()
    rc = lv.end(signal.SIGTERM, close=False)
    check(rc == 0 and texts(lv.out)[-1] == "off" and time.monotonic() - t0 < 1.5, "live: SIGTERM while switched: off, exit 0, quickly (rc %s)" % rc)

    for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTSTP):
        lv = Live(); lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
        rc = lv.end(sig, close=False)
        check(rc == 0 and texts(lv.out)[-1] == "off", "live: %s ends it with off" % sig.name)

    for event in ("display 1", "notification 1", "inactive 1", "click", "sleep 1"):
        lv = Live(); lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
        lv.send(event, "lock 0", "down 0 0 p")
        lv.wait_for(lv.err, 7); lv.wait_for(lv.out, 2)
        check(texts(lv.out) == ["on", "off"] and texts(lv.err)[-1] == "pass", "returns on " + event)
        if event.endswith("1"):
            lv.flick(); lv.send("down 0 0 q"); lv.wait_for(lv.err, 12)
            check(texts(lv.err)[-1] == "pass" and len(lv.out) == 2, "a poll cannot undo " + event)
        lv.end()
    lv = Live(); lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
    lv.send("mdown 0", "disabled"); lv.wait_for(lv.out, 5)
    lv.send("down 0 0 a"); lv.wait_for(lv.out, 6)
    check(lv.p.poll() is None and texts(lv.out) == ["on", "b 1", "b 0", "off", "on", "t a"], "macOS stops the tap for a moment: nothing stays held, and he is still on the Kindle: %r" % texts(lv.out))
    lv.send(*["disabled"] * 5)
    check(lv.p.wait(2) == 4 and lv.wait_for(lv.out, 15) and texts(lv.out)[-1] == "off", "a tap that keeps stopping ends it, and keys.py starts a new one: %r" % texts(lv.out))
    lv = Live(); lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
    lv.send("alive"); time.sleep(1.5); lv.send("down 0 0 o"); lv.wait_for(lv.err, 5)
    check(texts(lv.err)[-1] == "swallow", "a busy Mac: 1.5 s without a sign does not throw him out")
    time.sleep(1.4)
    lv.send("down 0 0 p"); lv.wait_for(lv.err, 6)
    check(texts(lv.err)[-1] == "pass" and [l for l in texts(lv.out) if l != "."] == ["on", "t o"], "stalled relay, open pipes: expires within 3 s")
    lv.end()

    lv = Live(); lv.ready()
    for _ in range(21): lv.flick()
    lv.send("panel"); lv.wait_for(lv.err, 85)
    check(texts(lv.err)[-1] == "shown", "main queue reads the latest on state after rapid switches")
    lv.send("secure 1", "panel"); lv.wait_for(lv.err, 87)
    check(texts(lv.err)[-1] == "hidden", "main queue reads the latest off state")
    lv.end()

    cmd = [EXE, "--test", "--live", "--lock", os.path.join(WORK, "instance")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as first:
        first.stdin.write(b"down 0 0 x\n"); first.stdin.flush()
        check(first.stderr.readline() == b"pass\n", "first instance holds lock")
        other = subprocess.run(cmd, input=b"", capture_output=True, env=dict(os.environ, ALPINE_DIR=WORK))
        check(other.returncode == 3 and b"already running" in other.stderr, "second instance refused")
        first.stdin.close()
    check(subprocess.run(cmd, input=b"").returncode == 0, "exit gives up lock")

    # the end of stdin (keys.py is gone): off and exit
    lv = Live(); lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
    t0 = time.monotonic(); rc = lv.end()
    check(rc == 0 and texts(lv.out) == ["on", "off"] and time.monotonic() - t0 < 1.5, "live: end of stdin while switched: off and exit: rc %s %r" % (rc, lv.out))

    # nobody reads stdout any more (ssh or keys.py died): out within a moment
    lv = Live(reader=False); lv.ready(); lv.flick(); got = lv.read_raw()
    os.close(lv.r); lv.r = None; t0 = time.monotonic()
    try: rc = lv.p.wait(2)
    except subprocess.TimeoutExpired: rc = None
    check(got == b"on\n" and rc == 0 and time.monotonic() - t0 < 1.0, "live: stdout reader gone while switched: ends in %.2f s (rc %s, saw %r)" % (time.monotonic() - t0, rc, got))
    lv = Live(reader=False); lv.ready()
    os.close(lv.r); lv.r = None; t0 = time.monotonic()
    try: rc = lv.p.wait(2)
    except subprocess.TimeoutExpired: rc = None
    check(rc == 0 and time.monotonic() - t0 < 1.0, "live: stdout reader gone while on the Mac (nothing to write): ends in %.2f s (rc %s)" % (time.monotonic() - t0, rc))

    # a full pipe: the reader does not read. The 300 ms rule ends it, and the keys come back with it.
    lv = Live(reader=False); lv.ready(); lv.flick()
    big = "x" * 60
    for i in range(3000):          # 3000 lines of 62 bytes: more than the pipe holds (64 KB)
        lv.send(f"down 0 0 {big}")
        if lv.p.poll() is not None: break
    t0 = time.monotonic()
    try: rc = lv.p.wait(3)
    except subprocess.TimeoutExpired: rc = None
    waited = time.monotonic() - t0
    check(rc == 0 and waited < 3.2, "live: a full pipe ends it (the 2 s rule): rc %s after %.2f s" % (rc, waited))
    os.close(lv.r)

    # secure input turns on while switched: off, then keys pass; no switching while it is on
    lv = Live(); lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
    lv.send("secure 1"); lv.wait_for(lv.out, 2)
    lv.send("down 0 0 p"); lv.wait_for(lv.err, 6)
    check(texts(lv.out) == ["on", "off"] and texts(lv.err)[-1] == "pass", "live: secure input while switched: off, and the next key is not taken: %r %r" % (lv.out, lv.err))
    lv.flick(); lv.wait_for(lv.err, 10); time.sleep(0.1)
    check(texts(lv.out) == ["on", "off"], "live: no switching while secure input is on")
    lv.send("secure 0"); lv.flick(); lv.wait_for(lv.out, 3)
    check(texts(lv.out) == ["on", "off", "on"], "live: and again when it is off")
    lv.send("", "bogus", "line maybe", "line", "down x y", "flags", "secure maybe", "t a" * 3000)
    lv.send("down 0 0 q"); lv.wait_for(lv.out, 4)
    check(texts(lv.out)[-1] == "t q" and lv.p.poll() is None, "live: rubbish control lines are ignored: %r" % lv.out[-2:])
    check(lv.end(signal.SIGTERM, close=False) == 0, "live: ends with 0 on SIGTERM")


# ---- the mouse: the pointer in every way out (a log file stands for the real pointer; no system call is made) -------------

POINTER_RUNS = itertools.count()


def pointer_live(what, trigger, ends=False, reader=True):
    """A live mackeys with a pointer log. Switch on, move: the pointer is taken ("grab"). Then `trigger(lv)`: it must be given back."""
    path = os.path.join(WORK, "pointer-%d.log" % next(POINTER_RUNS))
    open(path, "w").close()
    lv = Live(reader=reader, env=dict(os.environ, MACKEYS_POINTER_LOG=path))
    lv.ready(); lv.keepalive()
    lv.send("mmove 1 1", "mdown 0", "mup 0", "wheel 2"); time.sleep(0.1)
    check(read_log(path) == [], "pointer (%s): not switched, not taken: %r" % (what, read_log(path)))
    lv.flick()
    check(wait_until(lambda: read_log(path)[:1] == ["grab"], 2), "pointer (%s): taken at on: %r" % (what, read_log(path)))
    t0 = time.monotonic()
    trigger(lv)
    got = wait_until(lambda: "release" in read_log(path), 3.0)
    dt = time.monotonic() - t0
    check(got and dt < (3.4 if what.startswith("relay stalls") else 1.5), "pointer (%s): given back by the program itself, %.2f s after: %r" % (what, dt, read_log(path)))
    lv.keepalive(False)
    if ends:
        try: rc = lv.p.wait(3)
        except subprocess.TimeoutExpired: rc = None
        check(rc is not None, "pointer (%s): the program ended" % what)
    else:
        lv.end()
    wait_until(lambda: "guard: closed" in read_log(path), 2)
    log = read_log(path)
    check(log[:2] == ["grab", "release"] and log[2:] == ["reset", "guard: closed"] if "release" in log else False,
          "pointer (%s): taken once, given back once by the program, then the guardian (sees the end, resets again, harmless): %r" % (what, log))
    if lv.r is not None:
        try: os.close(lv.r)
        except OSError: pass


def pointer_tests():
    lines = lambda *l: (lambda lv: lv.send(*l))
    ways = [("flick back", lambda lv: lv.flick(), False), ("secure input", lines("secure 1"), False), ("screen lock", lines("lock 1"), False),
            ("sleep", lines("sleep 1"), False), ("session away", lines("session 0"), False),
            ("display off", lines("display 1"), False), ("lock notification", lines("notification 1"), False), ("session inactive", lines("inactive 1"), False),
            ("line gone", lines("line gone"), False), ("tap disabled by the system for good", lines(*["disabled"] * 6), True),
            ("tap off", lines("tap disabled"), False),
            ("SIGTERM", lambda lv: lv.p.send_signal(signal.SIGTERM), True), ("SIGINT", lambda lv: lv.p.send_signal(signal.SIGINT), True),
            ("SIGHUP", lambda lv: lv.p.send_signal(signal.SIGHUP), True), ("SIGTSTP", lambda lv: lv.p.send_signal(signal.SIGTSTP), True),
            ("stdin ends (keys.py gone)", lambda lv: lv.p.stdin.close(), True),
            ("relay stalls (no alive for 2.5 s)", lambda lv: (lv.keepalive(False), time.sleep(2.8)), False)]
    for what, trigger, ends in ways: pointer_live(what, trigger, ends)
    # stdout reader gone (ssh died): the next write fails and the program ends
    pointer_live("reader gone", lambda lv: (os.close(lv.r), setattr(lv, "r", None), lv.send("mmove 1 1", "wheel 1")), True, reader=False)

    # kill -9: the program cannot do anything; the guardian (own process, holds the read end of a pipe only we hold) sees the pipe close
    path = os.path.join(WORK, "pointer-kill.log"); open(path, "w").close()
    lv = Live(env=dict(os.environ, MACKEYS_POINTER_LOG=path)); lv.ready(); lv.keepalive(); lv.flick()
    lv.send("mmove 1 1"); wait_until(lambda: read_log(path)[:1] == ["grab"], 2)
    t0 = time.monotonic(); lv.p.kill()
    got = wait_until(lambda: "guard: closed" in read_log(path), 3)
    check(got and read_log(path) == ["grab", "reset", "guard: closed"] and time.monotonic() - t0 < 1.5,
          "kill -9: the guardian gives the pointer back %.2f s later: %r" % (time.monotonic() - t0, read_log(path)))
    lv.keepalive(False); lv.p.wait(2)
    # stopped (SIGSTOP: not even a signal handler runs): the guardian gives it back; after SIGCONT the program finds its line stale and goes back too
    path = os.path.join(WORK, "pointer-stop.log"); open(path, "w").close()
    lv = Live(env=dict(os.environ, MACKEYS_POINTER_LOG=path)); lv.ready(); lv.keepalive(); lv.flick(); lv.send("mmove 1 1")
    wait_until(lambda: read_log(path)[:1] == ["grab"], 2)
    lv.keepalive(False)
    lv.p.send_signal(signal.SIGSTOP)
    got = wait_until(lambda: "guard: stopped" in read_log(path), 3)
    check(got, "SIGSTOP: the guardian gives the pointer back while the program is stopped: %r" % read_log(path))
    lv.p.send_signal(signal.SIGCONT)
    check(wait_until(lambda: "release" in read_log(path), 4), "SIGCONT: the program itself goes back (its line is stale): %r" % read_log(path))
    lv.end(signal.SIGTERM, close=False)
    # the guardian is killed by someone: the program goes on and still gives the pointer back by itself
    path = os.path.join(WORK, "pointer-guard.log"); open(path, "w").close()
    lv = Live(env=dict(os.environ, MACKEYS_POINTER_LOG=path)); lv.ready(); lv.keepalive(); lv.flick(); lv.send("mmove 1 1")
    wait_until(lambda: read_log(path)[:1] == ["grab"], 2)
    pids = subprocess.run(["pgrep", "-P", str(lv.p.pid)], capture_output=True, text=True).stdout.split()
    check(len(pids) == 1, "the guardian is one child process of the program: %r" % pids)
    for pid in pids: os.kill(int(pid), signal.SIGKILL)
    time.sleep(0.2); lv.flick()
    check(wait_until(lambda: "release" in read_log(path), 2), "without its guardian the program still gives the pointer back: %r" % read_log(path))
    lv.keepalive(False); lv.end()

    # a full pipe: nobody reads. The 300 ms rule ends it and the pointer comes back. (Lines of buttons are not limited in rate, so they fill it.)
    path = os.path.join(WORK, "pointer-full.log"); open(path, "w").close()
    lv = Live(reader=False, env=dict(os.environ, MACKEYS_POINTER_LOG=path)); lv.ready(); lv.keepalive(); lv.flick(); time.sleep(0.2)
    t0, n = time.monotonic(), 0
    for i in range(0, 20000, 500):
        lv.send(*(["mmove 1 0", "mdown 0", "mup 0"] * 500))
        if lv.p.poll() is not None: break
    try: rc = lv.p.wait(3)
    except subprocess.TimeoutExpired: rc = None
    check(rc == 0 and wait_until(lambda: "release" in read_log(path), 1.5), "blocked pipe full of mouse lines: ends by the 300 ms rule (rc %s), the pointer is back: %r" % (rc, read_log(path)))
    os.close(lv.r)

    # a slow pipe: a reader that is late (but within 300 ms for each write) loses nothing and keeps the order
    path = os.path.join(WORK, "pointer-slow.log"); open(path, "w").close()
    lv = Live(reader=False, env=dict(os.environ, MACKEYS_POINTER_LOG=path)); lv.ready(); lv.keepalive(); lv.flick()
    got, N = bytearray(), 8000
    def drain():
        time.sleep(0.2)                               # the pipe is full by now: the writer waits for room
        while True:
            if select.select([lv.r], [], [], 1.0)[0]:
                d = os.read(lv.r, 3000)
                if not d: return
                got.extend(d); time.sleep(0.002)
            elif lv.p.poll() is not None: return
    th = threading.Thread(target=drain); th.start()
    for i in range(0, N, 200): lv.send(*(["mmove 1 0", "mdown 0", "mup 0"] * 200))
    lv.keepalive(False); lv.p.stdin.close()
    try: rc = lv.p.wait(5)
    except subprocess.TimeoutExpired: rc = None
    th.join(5)
    want = b"on\n" + b"m 1 0\nb 1\nb 0\n" * N + b"off\n"
    check(rc == 0 and bytes(got) == want, "slow reader: rc %s, %d of %d bytes, all in order: %s" % (rc, len(got), len(want), "yes" if bytes(got) == want else "NO"))
    check(read_log(path)[:1] == ["grab"] and "release" in read_log(path), "slow reader: the pointer was taken and given back: %r" % read_log(path))
    os.close(lv.r)

    # keys.py runs `mackeys --release` after an end that was not clean (only for the binary it built)
    path = os.path.join(WORK, "pointer-release.log"); open(path, "w").close()
    os.environ["MACKEYS_POINTER_LOG"] = path
    try:
        keys.release(EXE)
        keys.release(os.path.join(WORK, "not-ours"))
    finally:
        os.environ.pop("MACKEYS_POINTER_LOG", None)
    check(read_log(path) == ["reset"], "keys.release runs `mackeys --release` once, only for its own binary: %r" % read_log(path))


# ---- keys.py with a pretend ssh and a pretend mackeys ------------------------------------------------------------------

FAKE_SSH = '''#!%(py)s
import os, sys, time
mode = os.environ.get("FAKE_SSH_MODE", "ready")
log = os.environ.get("FAKE_SSH_LOG")
if mode == "noline":
    sys.exit(1)
if mode == "silent":                       # an ssh that waits at `exec 3>`: no app on the Kindle
    while True: time.sleep(0.5)
if mode == "late":
    time.sleep(0.4)
sys.stdout.write("ready\\n"); sys.stdout.flush()
probe = sys.stdin.buffer.readline()
if not probe.startswith(b"? "): sys.exit(2)
if mode == "wrong": probe = b"? stale\\n"
if mode not in ("mute", "late1"): os.write(1, probe)
if mode == "block":
    while True: time.sleep(1)
def keep(data):
    if log:
        with open(log, "ab") as fp: fp.write(data); fp.flush()
if mode == "close_after_one":
    keep(sys.stdin.buffer.readline())
    sys.exit(0)
n = 0
while True:
    chunk = sys.stdin.buffer.readline()
    if not chunk: break
    if chunk.startswith(b"? "):
        if mode == "mute": continue
        if mode == "gone_after": sys.exit(0)
        if mode != "frozen": os.write(1, chunk)
        continue
    keep(chunk); n += len(chunk)
    if mode == "gone_after" and n > 3: sys.exit(0)    # the reader of the pipe is gone: the next write fails, cat ends, ssh ends
sys.exit(0)
'''

FAKE_MACK = '''#!%(py)s
import os, signal, sys, time
mode = os.environ.get("FAKE_MACK_MODE", "normal")
pidfile, log = os.environ.get("FAKE_MACK_PID"), os.environ.get("FAKE_MACK_LOG")
if pidfile:
    with open(pidfile, "a") as fp: fp.write(str(os.getpid()) + "\\n")
if mode == "denied": sys.exit(3)
if mode == "crash": sys.exit(1)
def note(text):
    if log:
        with open(log, "a") as fp: fp.write("%%.3f %%s\\n" %% (time.monotonic(), text))
def bye(*a):
    try: os.write(1, b"off\\n")
    except OSError: pass
    os._exit(0)
signal.signal(signal.SIGTERM, bye)
signal.signal(signal.SIGINT, bye)
for raw in sys.stdin:
    line = raw.strip()
    note(line)
    if line == "line ok":
        if mode == "normal": sys.stdout.write("on\\nt hi\\n"); sys.stdout.flush()
        elif mode == "flood":
            try:
                os.set_blocking(1, True); os.write(1, (("t " + "x" * 60 + "\\n") * 5000).encode())
            except OSError: pass
        elif mode == "die": sys.exit(0)
        elif mode == "partial":
            sys.stdout.write("t hel"); sys.stdout.flush(); time.sleep(0.9)
            sys.stdout.write("lo\\n"); sys.stdout.flush()
note("stdin ended")
'''


def read_log(path):
    try: return open(path).read().splitlines()
    except OSError: return []


def words(path): return [l.split(" ", 1)[1] for l in read_log(path) if " " in l]


def pid_alive(pid):
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except PermissionError: return True


def wait_until(fn, timeout=4.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if fn(): return True
        time.sleep(0.02)
    return bool(fn())


def plumbing_tests():
    check(EXE and os.path.isfile(EXE), "keys.build makes the binary")
    check(os.access(EXE, os.X_OK), "mackeys binary is executable")
    m1 = os.path.getmtime(EXE)
    exe2 = keys.build()
    check(exe2 == EXE and os.path.getmtime(EXE) == m1, "keys.build reuses the fresh binary")
    # Exercise the relay's actual signal handler without probing a host.
    stub = """import keys, os, signal, sys
keys.build = lambda: "unused"
def serve(ending, exe):
    os.kill(os.getpid(), signal.SIGTSTP)
    return 0 if ending.is_set() else 1
keys.serve = serve
sys.exit(keys.main())
"""
    ctrl_z = subprocess.run([sys.executable, "-c", stub], cwd=HERE, env=dict(os.environ, ALPINE_DIR=WORK), timeout=2)
    check(ctrl_z.returncode == 0, "Ctrl-Z stops the relay instead of suspending it")
    argv = keys.ssh_argv("kindle-ts")
    check(argv[0] == keys.SSH and argv[1:-2] == keys.FAST + list(keys.link.OPTIONS), "ssh uses link.py options after its own quick-keepalive ones")
    check(argv.index("ServerAliveInterval=10") < argv.index("ServerAliveInterval=15"), "...which come first (ssh takes the first value)")
    check(argv[-2] == "kindle-ts" and argv[-1] == keys.REMOTE, "ssh names the host and the remote script")
    for bit in ("umask 077", "chmod 700 /run/alpine", "mkfifo -m 600 /run/alpine/keys", "exec 3>/run/alpine/keys", "echo ready", "cat >&3", "keys.pid", "trap cleanup EXIT HUP INT TERM"):
        check(bit in keys.REMOTE, "remote script has %s" % bit)
    check("(exec cat" not in keys.REMOTE, "remote script has no extra input-copier subshell")
    check(keys.REMOTE.index("exec 3>") < keys.REMOTE.index("echo >&3") < keys.REMOTE.index("echo ready"),
          "'ready' comes only after the open (an app is there) and the line-ending newline")

    bin_dir = os.path.join(WORK, "bin"); os.makedirs(bin_dir, exist_ok=True)
    fake_ssh, fake_mack = os.path.join(bin_dir, "ssh"), os.path.join(bin_dir, "mackeys-fake")
    for path, text in ((fake_ssh, FAKE_SSH), (fake_mack, FAKE_MACK)):
        with open(path, "w") as f: f.write(text % {"py": sys.executable})
        os.chmod(path, 0o755)
    log, mlog, pids = (os.path.join(WORK, n) for n in ("ssh.log", "mack.log", "mack.pids"))
    env = ("FAKE_SSH_MODE", "FAKE_SSH_LOG", "FAKE_MACK_MODE", "FAKE_MACK_PID", "FAKE_MACK_LOG")
    old_env = {k: os.environ.get(k) for k in env}
    old_ssh, old_beat = keys.SSH, keys.BEAT

    def setup(ssh="ready", mack="normal"):
        for f in (log, mlog, pids): open(f, "wb").close()
        os.environ.update(FAKE_SSH_MODE=ssh, FAKE_SSH_LOG=log, FAKE_MACK_MODE=mack, FAKE_MACK_PID=pids, FAKE_MACK_LOG=mlog)

    def start_run(host="kindle"):
        ending = threading.Event(); res = {}
        mx = keys.start_mackeys(fake_mack)
        def go(): res["out"] = keys.run_once(host, mx, ending)
        th = threading.Thread(target=go); th.start()
        return mx, ending, res, th

    def end_run(mx, ending, th, wait=5):
        ending.set(); th.join(wait)
        keys.stop_process(mx, timeout=1.0)

    old_limits = keys.QUIET, keys.FIRST
    check(3 <= keys.QUIET <= 8 and keys.ALIVE <= 0.3, "an app may be silent for some seconds (it opens, closes, flashes); mackeys hears more often than its 0.6 s")
    keys.QUIET = 0.6   # the same rule, sooner, for these tests
    try:
        keys.SSH = fake_ssh
        # ssh that never answers ("no app on the Kindle"): mackeys is not told the line is ok
        setup(ssh="silent")
        mx, ending, res, th = start_run()
        time.sleep(0.7)
        check(th.is_alive() and "line ok" not in words(mlog), "no app: run_once waits, mackeys is not told `line ok`: %r" % words(mlog))
        t0 = time.monotonic(); ending.set(); th.join(5)
        check(res.get("out") == "stopped" and time.monotonic() - t0 < 3, "no app: ending stops it (%r)" % res)
        keys.stop_process(mx, timeout=1.0)
        for mode in ("wrong", "mute", "frozen"):
            setup(ssh=mode)
            mx, ending, res, th = start_run()
            if mode == "frozen":
                check(wait_until(lambda: "line ok" in words(mlog)), "first app reply links")
                check(wait_until(lambda: "line gone" in words(mlog), 1.6), "no second reply while still draining: the Mac has its keys back after QUIET")
            else:
                th.join(3)
                check(res.get("out") == "noline" and "line ok" not in words(mlog), "cannot arm on " + mode)
            end_run(mx, ending, th)
        # an app that misses the first question (it opened, and threw away what was in the pipe) and answers the next
        setup(ssh="late1")
        mx, ending, res, th = start_run()
        check(wait_until(lambda: "line ok" in words(mlog), 2), "the second question links")
        end_run(mx, ending, th)
        # ssh that fails
        setup(ssh="noline")
        mx, ending, res, th = start_run(); th.join(5)
        check(res.get("out") == "noline" and mx.poll() is None, "ssh ends before ready: noline, mackeys stays (%r)" % res)
        keys.stop_process(mx, timeout=1.0)
        # the app turns up late: `line ok`, then the lines in order; a graceful stop ends with off
        setup(ssh="late")
        mx, ending, res, th = start_run()
        check(wait_until(lambda: b"t hi\n" in open(log, "rb").read()), "late ready: lines reach ssh")
        check(words(mlog)[:1] == ["line ok"], "mackeys is told `line ok` once ssh says ready: %r" % words(mlog))
        check(open(log, "rb").read().startswith(b"on\nt hi\n"), "lines in order: %r" % open(log, "rb").read())
        end_run(mx, ending, th)
        data = open(log, "rb").read()
        check(res.get("out") == "stopped" and data.endswith(b"off\n") and data.count(b"off\n") == 1, "graceful stop relays one off last: %r" % data[-20:])
        check(mx.poll() is not None, "mackeys is ended by the stop")
        # the line dies after a little: mackeys is told `line gone` and stays up
        setup(ssh="close_after_one")
        mx, ending, res, th = start_run(); th.join(5)
        check(res.get("out") == "ended" and wait_until(lambda: words(mlog)[:2] == ["line ok", "line gone"]), "ssh EOF: `line gone` to mackeys, result ended: %r %r" % (res, words(mlog)))
        check(mx.poll() is None, "...mackeys stays (the flick is still seen)")
        keys.stop_process(mx, timeout=1.0)
        # the pipe's reader went (a hidden app): ssh ends at the next write, within about a beat
        keys.BEAT = 0.25
        setup(ssh="gone_after", mack="quiet")
        mx, ending, res, th = start_run(); t0 = time.monotonic(); th.join(5)
        check(res.get("out") == "ended" and time.monotonic() - t0 < 2.0, "the reader gone: found within about a beat (%r, %.2f s)" % (res, time.monotonic() - t0))
        check(wait_until(lambda: "line gone" in words(mlog)), "...and mackeys is told")
        keys.stop_process(mx, timeout=1.0)
        # beats: an empty line when quiet, never inside a half line
        setup(ssh="ready", mack="partial")
        mx, ending, res, th = start_run()
        time.sleep(2.0)
        end_run(mx, ending, th)
        data = open(log, "rb").read()
        check(b"t hello\n" in data, "a half line is not cut by a beat: %r" % data)
        check(data.replace(b"t hello\n", b"").replace(b"off\n", b"").strip(b"\n") == b"" and data.count(b"\n") >= 3, "the rest are beats, about one a quiet 0.25 s: %r" % data)
        # a blocked ssh and a flood of lines: ended within the 300 ms rule
        keys.BEAT = 1.0
        setup(ssh="block", mack="flood")
        mx, ending, res, th = start_run(); t0 = time.monotonic(); th.join(5)
        dt = time.monotonic() - t0
        check(res.get("out") == "ended" and dt < 2.0 and wait_until(lambda: "line gone" in words(mlog)), "blocked ssh write ends the line in %.2f s and mackeys is told (%r)" % (dt, res))
        keys.stop_process(mx, timeout=1.0)
        # mackeys itself ends while linked: the line is closed
        setup(ssh="ready", mack="die")
        mx, ending, res, th = start_run(); th.join(5)
        check(res.get("out") == "mxdead", "mackeys ending while linked: mxdead (%r)" % res)
        keys.stop_process(mx, timeout=1.0)

        # serve
        old_wait, old_reach, old_once = keys.link.WAITS, keys.link.reachable, keys.run_once
        try:
            keys.link.WAITS = (0.02, 0.02, 0.02)
            setup(ssh="ready", mack="denied")
            check(keys.serve(threading.Event(), fake_mack, reach=lambda h: True, say=lambda *a: None) == 3, "serve: mackeys exit 3 (no permission) gives 3")
            setup(ssh="ready", mack="crash")
            t0 = time.monotonic()
            rc = keys.serve(threading.Event(), fake_mack, reach=lambda h: False, say=lambda *a: None)
            check(rc == 1 and len(read_log(pids)) == 5 and time.monotonic() - t0 < 5, "serve: a mackeys that keeps ending is tried 5 times, then serve gives up with 1 (rc %s, %d starts)" % (rc, len(read_log(pids))))
            calls, old_release = [], keys.release
            keys.release = lambda exe: calls.append(exe)     # the pointer's last safety net, seen from outside
            try:
                setup(ssh="ready", mack="crash")
                keys.serve(threading.Event(), fake_mack, reach=lambda h: False, say=lambda *a: None)
                check(len(calls) >= 5 and set(calls) == {fake_mack}, "serve: after a mackeys that ended hard, and when serve ends, `mackeys --release` is run (%d times)" % len(calls))
                calls.clear(); setup(ssh="ready", mack="normal")
                e = threading.Event(); e.set()
                keys.serve(e, fake_mack, reach=lambda h: False, say=lambda *a: None)
                check(calls == [fake_mack], "serve: also on a plain stop")
            finally:
                keys.release = old_release
            seen = []
            setup(ssh="ready", mack="normal")
            keys.link.reachable = lambda h: (seen.append(h) or (h == "kindle"))
            e = threading.Event(); runs = []
            def fake_once(h, mx, ending, say=None):
                runs.append(mx.pid)
                if len(runs) == 2: e.set()
                return "ended"
            keys.run_once = fake_once
            check(keys.serve(e, fake_mack, say=lambda *a: None) == 0, "serve returns 0 when told to stop")
            check(seen[:2] == ["kindle-usb", "kindle"], "serve tries hosts in cable, Wi-Fi, Tailscale order: %r" % seen[:3])
            check(len(runs) == 2 and runs[0] == runs[1], "the same mackeys serves the next line (one mackeys all the time)")
            check(wait_until(lambda: not pid_alive(runs[0])), "serve ends its mackeys when it stops")
            e2 = threading.Event()
            keys.link.reachable = lambda h: (e2.set() or False)
            check(keys.serve(e2, fake_mack, say=lambda *a: None) == 0, "serve stops cleanly while no Kindle is there")
        finally:
            keys.link.WAITS, keys.link.reachable, keys.run_once = old_wait, old_reach, old_once
    finally:
        keys.SSH, keys.BEAT = old_ssh, old_beat
        keys.QUIET, keys.FIRST = old_limits
        for k, v in old_env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def joint_with_real_mackeys():
    """keys.py -> the real mackeys (live mode, made-up events from a side pipe) -> a pretend ssh that runs the REAL remote script
    (against a folder of this run) -> a reader that stands for the Kindle app (it opens the pipe as realkeys.h does)."""
    bin_dir = os.path.join(WORK, "jbin"); os.makedirs(bin_dir, exist_ok=True)
    kdir = os.path.join(WORK, "kindle-run"); os.makedirs(kdir, exist_ok=True)
    inject = os.path.join(WORK, "inject.fifo"); os.mkfifo(inject)
    fake_ssh = os.path.join(bin_dir, "ssh")
    with open(fake_ssh, "w") as f:   # runs the remote script text with /run/alpine moved
        f.write("#!%s\nimport os, sys\nscript = sys.argv[-1].replace('/run/alpine', %r)\nos.execvp('/bin/sh', ['sh', '-c', script])\n" % (sys.executable, kdir))
    decisions = os.path.join(WORK, "decisions")
    wrapper = os.path.join(bin_dir, "mackeys-live")
    with open(wrapper, "w") as f:    # the real mackeys in live mode; its stdin is keys.py's words plus our made-up events
        f.write("#!%s\n" % sys.executable + '''import os, subprocess, sys, threading
p = subprocess.Popen([%r, "--test", "--live"], stdin=subprocess.PIPE, stderr=open(%r, "wb"))
def pump(src):
    for raw in src:
        try: p.stdin.write(raw); p.stdin.flush()
        except OSError: return
    p.stdin.close()
threading.Thread(target=pump, args=(open(%r, "rb"),), daemon=True).start()
pump(sys.stdin.buffer)
sys.exit(p.wait())
''' % (EXE, decisions, inject))
    os.chmod(fake_ssh, 0o755); os.chmod(wrapper, 0o755)
    old_ssh, old_beat = keys.SSH, keys.BEAT
    old_limits = keys.QUIET, keys.FIRST
    keys.QUIET = 2.0
    keys.SSH, keys.BEAT = fake_ssh, 30.0
    fifo = os.path.join(kdir, "keys")
    ending = threading.Event(); res = {}
    mx = keys.start_mackeys(wrapper)
    iw = open(inject, "wb", buffering=0)
    def go(): res["out"] = keys.run_once("kindle", mx, ending)
    th = threading.Thread(target=go); th.start()
    flick = ("\n".join(flick_lines()) + "\n").encode()
    try:
        check(wait_until(lambda: os.path.exists(fifo), 6) and th.is_alive(), "joint: the remote script made the pipe and waits for an app")
        time.sleep(0.3)
        iw.write(flick); time.sleep(0.4)           # a flick with no app: nothing happens
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)   # the app opens the pipe (as realkeys.h does)
        got = pending = b""
        ack = os.open(fifo + ".ack", os.O_RDWR | os.O_NONBLOCK)
        def read_for(sec):
            nonlocal got, pending
            end = time.monotonic() + sec
            while time.monotonic() < end:
                try:
                    pending += os.read(fd, 4096)
                    while b"\n" in pending:
                        line, pending = pending.split(b"\n", 1)
                        if line.startswith(b"? "):
                            os.write(ack, line + b"\n")
                        else:
                            got += line + b"\n"
                except BlockingIOError: time.sleep(0.01)
        read_for(1.0)
        check(got == b"\n", "joint: an app opened the pipe: only the line-ending newline came (no flick was waiting): %r" % got)
        iw.write(flick); read_for(0.8)
        check(got == b"\non\n", "joint: the flick switches on: %r" % got)
        iw.write(b"down 0 0 h\ndown 0 0 i\ndown 36 0 \n"); read_for(0.6)
        check(got == b"\non\nt h\nt i\nk enter -\n", "joint: typing arrives in order: %r" % got)
        # the mouse through the same line: movement, a click and the wheel, in order, between keys
        iw.write(b"mmove 5 3\nmdown 0\nmup 0\nwheel -4\ndown 0 0 j\n"); read_for(0.6)
        calm = b"".join(l + b"\n" for l in got.split(b"\n")[:-1] if l != b".")   # the sign of life may come in between
        check(calm == b"\non\nt h\nt i\nk enter -\nm 5 3\nb 1\nb 0\nw -4\nt j\n", "joint: the mouse lines arrive in order with the keys: %r" % got)
        # the app goes (a hidden Terminal): the next beat finds it, mackeys is told, and the keyboard is the Mac's again
        keys.BEAT = 0.3
        os.close(fd); os.close(ack)
        t0 = time.monotonic(); th.join(4)
        check(not th.is_alive() and res.get("out") == "ended" and time.monotonic() - t0 < 3.0, "joint: the app goes away: the line ends within %.2f s (%r)" % (time.monotonic() - t0, res))
        check(mx.poll() is None, "joint: mackeys stays")
        # Reconnect, then freeze just the app: both pipes and both copier processes remain open.
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        ack = os.open(fifo + ".ack", os.O_RDWR | os.O_NONBLOCK)
        th = threading.Thread(target=go); th.start()
        try:
            read_for(0.5)
            iw.write(flick + b"down 0 0 v\n"); read_for(0.25)
            check(b"on\nt v\n" in got and read_log(decisions)[-1] == "swallow", "joint: armed again before freeze")
            # 1.3 s without an answer (an app closes, the next one opens): the Mac half stays switched over and no key is lost
            time.sleep(1.0); iw.write(b"down 0 0 w\n"); time.sleep(0.3)
            check(read_log(decisions)[-1] == "swallow" and th.is_alive(), "joint: a change of app does not give the Mac its keys back")
            read_for(0.4)
            check(got.endswith(b"t w\n") or b"t w\n" in got[-12:], "joint: what he typed meanwhile is there: %r" % got[-30:])
            t0 = time.monotonic()
            time.sleep(2.7)
            iw.write(b"down 0 0 p\n")
            check(wait_until(lambda: read_log(decisions)[-1] == "pass", 0.4) and time.monotonic() - t0 < 3.4,
                  "joint: an app that stays frozen: the Mac gets its keys back after QUIET")
            th.join(2)
            check(not th.is_alive() and res.get("out") == "ended", "joint: frozen app ends the link")
        finally:
            os.close(fd); os.close(ack)
    finally:
        keys.SSH, keys.BEAT = old_ssh, old_beat
        keys.QUIET, keys.FIRST = old_limits
        ending.set(); th.join(5)
        try: iw.close()
        except OSError: pass
        keys.stop_process(mx, timeout=1.5)


def mouse_of(records):
    import door
    return [struct.unpack("<IBhhh", m) for _, t, m in door.records(bytearray(b"".join(records))) if t == 6]


def mouse_messages():
    """keysway.py: made-up lines of the mouse as messages for InkOS. By chance: every point arrives, a change of the button stands where it was, a held one gives signs."""
    import keysway
    rng = random.Random(7)
    for run in range(300):
        way, said = keysway.Way([], WORK), []
        way.ours, way.door = True, type("Door", (), {"sendall": lambda self, b: said.append(b), "close": lambda self: None})()
        lines, moved, wheel, down, want = [b"on"], [0, 0], 0, False, []
        for i in range(rng.randint(1, 60)):
            what = rng.random()
            if what < .6: a, b = rng.randint(-900, 900), rng.randint(-900, 900); lines.append(b"m %d %d" % (a, b)); moved = [moved[0] + a, moved[1] + b]
            elif what < .75: a = rng.randint(-200, 200); lines.append(b"w %d" % a); wheel += a
            elif what < .95: down = not down; lines.append(b"b %d" % down); want.append((1 if down else 0, *moved, wheel))
            else: lines.append(rng.choice([b"t x", b"m 1", b"m a b", b"b", b"w", b"m 1 2 3", b"."]))
        data = b"\n".join(lines) + b"\n"
        while data: n = rng.randint(1, 200); way.from_keys(data[:n]); data = data[n:]
        got = mouse_of(said)
        x, y, w, changes, is_down = 0, 0, 0, [], False
        for ms, b, dx, dy, dw in got:
            x += dx; y += dy; w += dw
            if b == 1 or (b == 0 and is_down): changes.append((b, x, y, w))
            is_down = b in (1, 2)
        check([x, y, w] == [*moved, wheel] and changes == want, "mouse by chance: all points arrive and the button is where it was (run %d): %r %r" % (run, (x, y, w), (moved, wheel)))
        n = len(said); time.sleep(.06 if run < 5 else 0)
        if run < 5: way.mouse_says(way.messages.mouse.beat()); more = mouse_of(said[n:]); check(len(more) == down and all(m[1:] == (2, 0, 0, 0) for m in more), "a button that is held gives a sign: %r" % more)
        n = len(said); way.from_keys(b"off\n"); more = mouse_of(said[n:]); check([m[1:] for m in more] == ([(3, 0, 0, 0)] if got else []), "the switch ends: the mouse has gone: %r" % more)


def two_ways_tests():
    """keysway.py: InkOS over the door of its line, an old app over the pipe, and from one to the other without the Mac getting its keyboard back."""
    sys.path.insert(0, os.path.join(HERE, "..", "ink", "line"))
    import door
    state = tempfile.mkdtemp(prefix="kw", dir="/tmp"); kdir = os.path.join(WORK, "two"); os.makedirs(kdir)     # short: a socket's name may have 100 letters
    fifo, bin_dir = os.path.join(kdir, "keys"), os.path.join(WORK, "twobin"); os.makedirs(bin_dir)
    ssh, mack, mlog = os.path.join(bin_dir, "ssh"), os.path.join(bin_dir, "mack"), os.path.join(WORK, "two.log")
    with open(ssh, "w") as f: f.write("#!%s\nimport os, sys\nos.execvp('/bin/sh', ['sh', '-c', sys.argv[-1].replace('/run/alpine', %r)])\n" % (sys.executable, kdir))
    with open(mack, "w") as f: f.write("#!%s\nimport os, sys, threading\ndef go():\n    for l in open(%r, 'rb'): os.write(1, l)\nos.mkfifo(%r)\nthreading.Thread(target=go, daemon=True).start()\nfor l in sys.stdin: open(%r, 'a').write('0 ' + l)\n" % (sys.executable, mlog + ".in", mlog + ".in", mlog))
    for p in (ssh, mack): os.chmod(p, 0o755)
    heard, takes = [], [1]
    def say(c, type, m):                     # what Ink answers
        if type == 4: d.tell(c, 5, bytes([takes[0]]) + m)
        else: heard.append((c, type, m))
    d = door.Door(state, say); d.here(True)
    def goes(to): takes[0] = to; d.tell(1, 5, bytes([to]))
    old = keys.SSH, keys.QUIET, os.environ["LINE_STATE"]
    keys.SSH, keys.QUIET, os.environ["LINE_STATE"] = ssh, 2.5, state
    ending, res, got, app, stop = threading.Event(), {}, [], [None], threading.Event()
    def old_app():                           # as realkeys.h
        fd, ack, b = os.open(fifo, os.O_RDWR | os.O_NONBLOCK), os.open(fifo + ".ack", os.O_RDWR | os.O_NONBLOCK), b""
        while app[0]:
            try: b += os.read(fd, 4096)
            except BlockingIOError: time.sleep(.01); continue
            *ls, b = b.split(b"\n")
            for l in ls: os.write(ack, l + b"\n") if l.startswith(b"? ") else got.append(l) if l else None
        os.close(fd); os.close(ack)
    mx = keys.start_mackeys(mack); th = threading.Thread(target=lambda: res.update(out=keys.run_once("kindle", mx, ending))); th.start()
    try:
        check(wait_until(lambda: "line ok" in words(mlog)), "two ways: InkOS alone links, though no old app reads the pipe")
        w = open(mlog + ".in", "wb", buffering=0)
        w.write("on\nt h\nt \u00e9\u201c\nk left a\nk c m\nk z sm\nk enter -\nk f5 -\nm 3 4\nb 1\nw 2\n.\nk v m\nt one\nk enter -\nt two\nk v cm\nk v m\nk v cm\nk q c\noff\n".encode())
        want = [(1, "h"), (1, "\u00e9\u201c"), (2, "Alt+Left"), (2, "Cmd+c"), (2, "Cmd+Shift+z"), (2, "Enter"), (2, "F5"), (3, "one\ntwo"), (3, ""), (2, "Ctrl+q")]
        wait_until(lambda: len([1 for h in heard if h[1] != 6]) >= len(want)); have = [(t, m.decode()) for _, t, m in heard if t != 6]
        check(have == want and all(c == 1 for c, _, _ in heard), "two ways: letters, keys and a paste as messages, the signs of life left out: %r" % have)
        mouse = [struct.unpack("<IBhhh", m)[1:] for _, t, m in heard if t == 6]; at = next(i for i, h in enumerate(heard) if h[1] == 6)
        check([m for i, m in enumerate(mouse) if m != (2, 0, 0, 0)] == [(0, 3, 4, 0), (1, 0, 0, 0), (2, 0, 0, 2), (3, 0, 0, 0)] and heard[at - 1][2] == b"F5", "two ways: the mouse as messages, in its place among the keys, and the end of the switch: %r" % mouse)
        goes(0); time.sleep(.1); w.write(b"on\nt lost\n"); time.sleep(.7); app[0] = 1; t = threading.Thread(target=old_app); t.start()          # he opens an old app, which needs a moment
        check(wait_until(lambda: got or w.write(b"t old\n") is None or time.sleep(.2) or got, 3), "two ways: an old app gets them through the pipe, as before")
        w.write(b"k left a\nm 3 4\n"); check(wait_until(lambda: got[-2:] == [b"k left a", b"m 3 4"]) and b"t lost" not in got, "...with the mouse, and nothing that came before it was there: %r" % got[-4:])
        n = len(heard); goes(1); app[0] = 0; t.join(); time.sleep(.3); w.write(b"t new\n"); check(wait_until(lambda: len(heard) == n + 1) and heard[-1][2] == b"new", "two ways: back in InkOS")
        time.sleep(3); w.write(b"t still\n"); check(wait_until(lambda: heard[-1][2] == b"still"), "...and still there after a while")
        goes(0); time.sleep(.05); app[0] = 1; t = threading.Thread(target=old_app); t.start(); n = len(got); check(wait_until(lambda: len(got) > n or w.write(b"t again\n") is None or time.sleep(.2) or len(got) > n, 4), "two ways: an old app again")
        goes(1); app[0] = 0; t.join(); check("line gone" not in words(mlog) and th.is_alive(), "two ways: all the time the keyboard stayed with the Kindle: %r" % sorted(set(words(mlog))))
        d.close(); [s.shutdown(2) for s in list(d.inside)]; t0 = time.monotonic(); th.join(6)
        check(not th.is_alive() and "line gone" in words(mlog) and time.monotonic() - t0 < 4, "two ways: the line ends and no old app is there: the Mac has its keyboard back after %.1f s (%r)" % (time.monotonic() - t0, res))
    finally:
        app[0] = 0; ending.set(); th.join(5); keys.stop_process(mx, timeout=1.0)
        keys.SSH, keys.QUIET, os.environ["LINE_STATE"] = old; d.close(); shutil.rmtree(state, ignore_errors=True)


def remote_script_tests():
    """The real remote script: one live connection replaces the old process group, and exit/signals leave no reader behind."""
    import tempfile as _tf
    d = _tf.mkdtemp(prefix="keys-remote-")
    procs = []
    try:
        kdir = os.path.join(d, "run")
        os.makedirs(kdir)
        script = keys.REMOTE.replace("/run/alpine", kdir)
        keys_fifo, ack_fifo, pidfile = os.path.join(kdir, "keys"), os.path.join(kdir, "keys.ack"), os.path.join(kdir, "keys.pid")

        def group_alive(pgid):
            try:
                os.killpg(pgid, 0)
                return True
            except ProcessLookupError:
                return False
            except PermissionError:
                return True

        def start():
            p = subprocess.Popen(["/bin/sh", "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, start_new_session=True)
            procs.append(p)
            ok = wait_until(lambda: os.path.exists(keys_fifo) and os.path.exists(ack_fifo), 8)
            check(ok, "remote script makes both fifos")
            fds = []
            for path in (keys_fifo, ack_fifo):
                fds.append(os.open(path, os.O_RDWR | os.O_NONBLOCK))
            got = b""
            end = time.monotonic() + 8
            while time.monotonic() < end and b"\n" not in got:
                if select.select([p.stdout], [], [], 0.1)[0]:
                    chunk = os.read(p.stdout.fileno(), 100)
                    if not chunk: break
                    got += chunk
            check(got.strip() == b"ready", "remote script says ready: %r" % got[:40])
            return p, fds

        def read_pid():
            try:
                return open(pidfile).read().strip()
            except OSError:
                return ""

        p1, f1 = start()
        oldpg = p1.pid
        check(wait_until(lambda: read_pid() == str(p1.pid), 5),
              "remote script records its pid in keys.pid")
        p2, f2 = start()
        check(wait_until(lambda: p1.poll() is not None and not group_alive(oldpg), 5),
              "a new connection kills the old remote process group (including its cat <&4)")
        check(wait_until(lambda: read_pid() == str(p2.pid), 5),
              "keys.pid now holds the new remote pid")
        for fd in f1 + f2:
            try: os.close(fd)
            except OSError: pass
        for p in (p1, p2):
            try: p.stdin.close()
            except OSError: pass
        for p in (p1, p2):
            try: p.wait(2)
            except subprocess.TimeoutExpired:
                try: os.killpg(p.pid, signal.SIGKILL)
                except OSError: pass
                p.wait(1)
        # graceful end and signals leave neither reader cat nor keys.pid behind
        for sig in (None, signal.SIGTERM, signal.SIGHUP):
            p, fds = start()
            pg = p.pid
            if sig is not None:
                p.send_signal(sig)
            try: p.stdin.close()
            except OSError: pass
            try: p.wait(2)
            except subprocess.TimeoutExpired:
                try: os.killpg(pg, signal.SIGKILL)
                except OSError: pass
                p.wait(1)
            for fd in fds:
                try: os.close(fd)
                except OSError: pass
            check(wait_until(lambda: not group_alive(pg), 5),
                  "remote %s ends its whole process group (no orphan reader)" % (sig.name if sig else "EOF"))
            check(not os.path.exists(pidfile), "remote %s removes keys.pid" % (sig.name if sig else "EOF"))
            if group_alive(pg):
                try: os.killpg(pg, signal.SIGKILL)
                except OSError: pass
                time.sleep(0.05)
    finally:
        for p in procs:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                if p.poll() is None:
                    p.wait(1)
            except Exception:
                pass
            for s in (p.stdin, p.stdout, p.stderr):
                try:
                    if s: s.close()
                except Exception:
                    pass
        shutil.rmtree(d, ignore_errors=True)


def live_paste_tests():
    """Cmd+V on a stalled/promised clipboard must swallow at once and read the clipboard off the tap thread."""
    fifo = os.path.join(WORK, "clipboard.fifo")
    try: os.unlink(fifo)
    except OSError: pass
    os.mkfifo(fifo)
    lv = Live(env=dict(os.environ, MACKEYS_FAKE_CLIPBOARD=fifo))
    lv.ready(); lv.flick(); lv.wait_for(lv.out, 1)
    w = None
    try:
        lv.send("down 9 1048576 v", "down 56 131072 ")
        ok = lv.wait_for(lv.err, 6, timeout=0.8)
        check(ok and texts(lv.err)[-1] == "swallow",
              "live: Cmd+V returns at once while the clipboard blocks (stderr=%r)" % texts(lv.err)[-2:])
        w = None
        end = time.monotonic() + 1.0
        while time.monotonic() < end and w is None:
            try:
                w = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
            except OSError:
                time.sleep(0.02)
        check(w is not None, "live: clipboard reader opened the fake clipboard")
        if w is not None:
            os.write(w, b"hello")
            os.close(w); w = None
        lv.wait_for(lv.out, 4, timeout=2.0)
        check(texts(lv.out) == ["on", "k v m", "t hello", "k v cm"],
              "live: paste lines arrive after the clipboard opens: %r" % texts(lv.out))
    finally:
        if w is not None:
            try: os.close(w)
            except OSError: pass
        lv.end()
        try: os.unlink(fifo)
        except OSError: pass


def wall_jump_test():
    """A wall-clock jump (NTP) must not end the switch; only monotonic/uptime clocks decide."""
    lv = Live(); lv.ready(); lv.keepalive(); lv.flick(); lv.wait_for(lv.out, 1)
    lv.send("down 0 0 a"); lv.wait_for(lv.err, 5)
    check(texts(lv.err)[-1] == "swallow", "wall: baseline key is swallowed: %r" % texts(lv.err)[-2:])
    lv.send("walljump 5.0")
    check(wait_until(lambda: "ok" in texts(lv.err), 1.0), "wall: walljump test hook answers")
    time.sleep(0.3)
    lv.send("down 0 0 b"); lv.wait_for(lv.err, 7, timeout=1.0)
    check(texts(lv.err)[-1] == "swallow" and "off" not in texts(lv.out),
          "wall: a 5 s wall-clock jump does not kick out (err=%r out=%r)" % (texts(lv.err)[-2:], texts(lv.out)))
    lv.end()


def live_tap_race_tests():
    """Concurrent tapStopped() calls must count and resume once."""
    lv = Live(env=dict(os.environ, MACKEYS_TEST_TAP_DELAY_US="50000")); lv.ready(); lv.keepalive(); lv.flick(); lv.wait_for(lv.out, 1)
    lv.send("disabled-burst")
    ok = lv.wait_for(lv.err, 5, timeout=2.0) and "ok" in texts(lv.err)
    check(ok and lv.p.poll() is None, "live: concurrent tapStopped burst survives (ok=%s rc=%s)" % (ok, lv.p.poll()))
    lv.send("disabled"); lv.send("disabled")
    time.sleep(0.2)
    lv.send("down 0 0 z")
    got = wait_until(lambda: "swallow" in texts(lv.err), 1.5)
    check(got and lv.p.poll() is None, "live: burst counted once, later keys still swallowed (rc=%s err=%r)" % (lv.p.poll(), texts(lv.err)[-4:]))
    lv.end()


def main():
    global WORK, EXE
    which = sys.argv[1:] or ["logic", "live", "plumbing"]
    WORK = tempfile.mkdtemp(prefix="keys-test-")
    os.environ["LINE_STATE"] = os.path.join(WORK, "nobody")      # never the door of the line that runs on this computer
    try:
        keys.RUN = os.path.join(WORK, "run")
        try:
            EXE = keys.build()
        except Exception as e:
            print("FAIL: could not build mackeys.swift:", e)
            return 1
        check(os.path.isfile(EXE), "mackeys built")
        todo = {"logic": [logic_tests], "live": [live_tests, pointer_tests, live_paste_tests, wall_jump_test, live_tap_race_tests], "plumbing": [plumbing_tests, joint_with_real_mackeys, remote_script_tests, mouse_messages, two_ways_tests]}
        def group(fs):
            try:
                for f in fs: f()
            except Exception:
                import traceback
                check(False, traceback.format_exc())
        threads = [threading.Thread(target=group, args=(todo[w],)) for w in which]
        for t in threads: t.start()          # independent: side by side
        for t in threads: t.join()
        p = subprocess.run([sys.executable, os.path.join(HERE, "alpine")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        check(p.returncode == 0 and "alpine keys" in p.stdout, "alpine help lists alpine keys")
        print("%d checks, %d failed" % (CHECKS, FAILS))
        return 1 if FAILS else 0
    finally:
        shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
