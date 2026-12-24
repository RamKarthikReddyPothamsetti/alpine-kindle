#!/usr/bin/env python3
"""Web has InkOS's keyboard (apps/web/inkkeys.c): the same dots as InkOS's own code gives the display (inkshot.c), and his recorded typing and slides
(apps/tests/real-*.json), moved onto these keys. Self-written, with selftest_web.py's Run and FakeMac.

    apps/build.sh simapp web && python3 apps/web/selftest_inkkeys.py [names...]       (no ports allowed: python3 apps/tests/test_web_lock.py before it)

Prints the failures, then "N checks, M failed (self-written)".
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import selftest_web as sw  # noqa: E402
from selftest_web import APPS, ROOT, SW, FakeMac, Run, check, same  # noqa: E402

INK = os.path.join(ROOT, "ink")
WORDS = os.path.join(APPS, "words")
TOP, KEYS_Y, H = 846, 942, 1448  # ink/keys/layout.h: QUICK_Y, KEYS_Y
KINDS = {"text": 0, "email": 2, "password": 3}  # a field of the page, and the kind of keyboard InkOS gives it (ink/keys/keys.h)
TESTS = []
side_by_side = ThreadPoolExecutor(8)  # the runs: they mostly wait


def test(f):
    TESTS.append(f)
    return f


def spot(c):
    """The middle of a letter; of a key of the lowest rows by its name."""
    for letters, x, y in (("qwertyuiop", 22, 942), ("asdfghjkl", 73, 1036), ("zxcvbnm", 176, 1130)):
        if c in letters:
            return x + 103 * letters.index(c) + 46, y + 42
    return {" ": (500, 1266), "?123": (110, 1266), "shift": (90, 1172), "del": (980, 1172), "return": (900, 1266), ".": (1000, 885)}[c]


def web(script, kind="text", name="web"):
    """The lines of the field after the script, and its pictures."""
    env = {"INK_WORDS": tempfile.mkdtemp(prefix="inkkeys-")}
    os.symlink(os.path.join(WORDS, "words.txt"), os.path.join(env["INK_WORDS"], "words.txt"))
    mac = FakeMac(lambda c, l: l.startswith("tap") and c.line(f"field 1 {kind}"))
    r = Run(name, "wait 900\ntap 500 300\nwait 900\n" + script + "wait 700", mac, env=env)
    r.done()
    return [l for l in mac.lines() if l.startswith(("type ", "key "))], r


def text_of(lines):
    s = ""
    for l in lines:
        s = s[:-1] if l == "key delete" else s + l[5:] if l.startswith("type ") else s
    return s


@test
def same_dots():
    with tempfile.TemporaryDirectory() as d:
        os.symlink(os.path.join(WORDS, "words.txt"), os.path.join(d, "words.txt"))
        parts = [f for f in glob.glob(INK + "/keys/*.c") + glob.glob(INK + "/kit/*.c")] + [INK + "/touch/touch.c"]
        parts += [f"{INK}/glass/{n}.c" for n in ("glass", "glass_rules", "glass_send", "glass_dots", "glass_jobs", "glass_film")]
        subprocess.run(["cc", "-std=c11", "-D_GNU_SOURCE=", "-w", "-O1", "-o", d + "/inkshot", os.path.join(HERE, "inkshot.c"), *parts, "-lm"], check=True)

        def one(case):
            name, kind, taps, held = case
            places = ["%d,%d" % spot(c) for c in taps] + ["+%d,%d" % spot(c) for c in held and [held]]
            ink = subprocess.run([d + "/inkshot", d, str(KINDS[kind]), *places], capture_output=True, check=True).stdout[-SW * H:]
            script = "".join("tap %d %d\nwait 200\n" % spot(c) for c in taps) + ("down %d %d\nwait 50\n" % spot(held) if held else "wait 700\n") + "dump\n" + ("up\n" if held else "")
            _, r = web(script, kind, "same dots, " + name)
            got = r.shots[0][2]
            wrong = [i for i in range(TOP * SW, H * SW) if got[i] != ink[i]]
            check(f"same dots: {name}", not wrong and len(set(ink[TOP * SW:])) == 4, 0, (len(wrong), [(i % SW, i // SW) for i in wrong[:3]], sorted(set(ink[TOP * SW:]))))
        list(side_by_side.map(one, (("empty", "text", [], ""), ("capitals", "text", ["shift"], ""), ("numbers", "text", ["?123"], ""), ("signs", "text", ["?123", "shift"], ""),
                                     ("a word on its way", "text", list("tomoro"), ""), ("a word corrected", "text", list("teh "), ""), ("a finger on h", "text", [], "h"),
                                     ("an address", "email", [], ""), ("a password", "password", ["?123"], "return"))))


@test
def address_line():
    """InkOS's row of signs, and Web's own two keys behind it. In an empty line they go there at once, else they are letters."""
    def go(script):
        mac = FakeMac()
        r = Run("address line", "wait 900\nrk on\nrk k l m\nwait 900\nkeys\n" + script + "wait 900", mac, env={"SIM_PIPE": "1"})
        r.done()
        return [l for l in mac.lines() if l.startswith("go")], {l.split()[1]: tuple(map(int, l.split()[2:])) for l in r.out if l.startswith("key ")}
    _, keys = go("")
    same("address line: the row", [k for k, b in keys.items() if b[1] < KEYS_Y], [".com", ".in", ".org", "/", ":", ".", "-", "@", "youtube", "claude"])
    at = {k: "tap %d %d\nwait 200\n" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2) for k, b in keys.items()}
    same("address line: youtube in an empty line", go(at["youtube"])[0], ["go youtube.com"])
    same("address line: the same key behind letters", go(at["a"] + at["youtube"] + at[".com"] + at["go"])[0], ["go ayoutube.com"])


@test
def deletes_what_was_there():
    """The field can hold more than he typed now: "del" goes out also where our text ends, tapped and held."""
    x, y = spot("del")
    same("del: in a field we know nothing of", web(f"tap {x} {y}\nwait 200\n" + "tap %d %d\nwait 200\n" % spot("a") + f"tap {x} {y}\nwait 200\ntap {x} {y}\n")[0], ["key delete", "type a", "key delete", "key delete"])
    got = web(f"down {x} {y}\nwait 1000\nup\n")[0]
    check("del: held", set(got) == {"key delete"} and len(got) == 8, 8, got)


@test
def his_slides():
    slides = json.load(open(os.path.join(APPS, "tests", "real-slides.json")))["slides"]

    def run(part):
        s = ""
        for one in part:
            p, t = one["points"], 0
            for n, (ms, x, y) in enumerate(p):  # rows of 104 dots became 94
                s += (f"wait {ms - t}\njump" if n else "down") + f" {x} {round(984 + (y - 1053) * 94 / 104)}\n"
                t = ms
            s += f"wait {max(1, one['ms'] - t)}\nup\nwait 450\n"
        return text_of(web(s, name="slides")[0]).split()
    parts = [slides[i:i + 8] for i in range(0, len(slides), 8)]
    got = list(side_by_side.map(run, parts))
    same("slides: one word for each", [len(g) for g in got], [len(p) for p in parts])
    right = sum(a == b["word"] for g, p in zip(got, parts) for a, b in zip(g, p))
    check("slides: at least as many right as with the old keys (60 of 64)", right >= 60, 60, right)
    print(f"his slides: {right} of {len(slides)} right")


@test
def his_typing():
    def run(one):
        s = ""
        for l in one["touches"]:
            w = l.split()
            s += " ".join(w if len(w) < 3 else [w[0], w[1], str(round(984 + (int(w[2]) - 1081) * 94 / 96))]) + "\n"
        got, want = text_of(web(s, name="typing")[0]).split(), one["text"].split()
        n = sum(a == b for a, b in zip(got, want)) if len(got) == len(want) else 0
        check(f"typing: {one['text'][:25]}", n >= one["right"], one["right"], (n, got[:9]))
        return n, len(want)
    done = list(side_by_side.map(run, json.load(open(os.path.join(APPS, "tests", "real-typing.json")))))
    print("his typing: %d of %d words right" % tuple(map(sum, zip(*done))))


def main():
    sw.args = type("A", (), {"shots": None})()
    names = sys.argv[1:]
    if not os.path.isfile(sw.SIM):
        sys.exit("build first: apps/build.sh simapp web")

    def one(t):
        try:
            t()
        except Exception:
            import traceback
            check(f"{t.__name__}: ran to its end", False, None, traceback.format_exc()[-900:])
    with ThreadPoolExecutor(len(TESTS)) as pool:
        list(pool.map(one, [t for t in TESTS if not names or t.__name__ in names]))
    print(f"{sw.checks} checks, {len(sw.fails)} failed (self-written)")
    sys.exit(1 if sw.fails else 0)


if __name__ == "__main__":
    main()
