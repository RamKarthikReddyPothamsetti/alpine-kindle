#!/usr/bin/env python3
"""Slide typing on his own slides (real-slides.json), through slide_word.h as suggest.h uses it. Self-written.
Also: twice as fast (every second place), and the simulated finger with his pattern and a centred one (slide_eval.c)."""
import json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); APPS = os.path.dirname(HERE); WORDS = os.path.join(APPS, "words", "words.txt")
bad = n = 0
def ok(c, what, got=""):
    global bad, n
    n += 1; bad += not c
    print("ok   " if c else "FAIL ", what, got)
with tempfile.TemporaryDirectory() as T:
    def build(src, *flags):
        x = os.path.join(T, src + "".join(flags).replace("/", "")); subprocess.run(["cc", "-O2", "-I" + APPS, *flags, "-o", x, os.path.join(HERE, src)], check=True, stderr=subprocess.DEVNULL); return x
    slides = json.load(open(os.path.join(HERE, "real-slides.json")))["slides"]
    real = build("slide_real.c")
    def run(every):
        text = ""
        for s in slides:
            p = s["points"]; p = p[:-1][::every] + p[-1:]
            text += "%s %d\n" % (s["word"], len(p)) + "".join("%d %d %d\n" % (a // every, x, y) for a, x, y in p)
        out = subprocess.run([real, WORDS], input=text, capture_output=True, text=True).stdout
        return list(map(int, re.search(r"(\d+) slides: (\d+) first, (\d+) in three, (\d+) not seen", out).groups())), out
    (all_, first, three, unseen), out = run(1)
    ok(first >= len(slides) - 4 and three >= len(slides) - 1 and not unseen, "his %d slides: 60 right, 63 in the three" % len(slides), "%d %d" % (first, three))
    (all_, first, three, unseen), out = run(2)
    ok(unseen == 0, "twice as fast: every one is still a slide", unseen); ok(three >= len(slides) - 4, "and the word is in the three", "%d %d" % (first, three))
    def sim(*flags):
        out = subprocess.run([build("slide_eval.c", *flags), "3300", WORDS], capture_output=True, text=True)
        ok(out.returncode == 0, "edge checks " + " ".join(flags)); return list(map(float, re.findall(r"^ALL\s+\d+\s+([\d.]+)%\s+([\d.]+)%", out.stdout, re.M)[-1]))
    a, b = sim("-DEV_HIS=1"); ok(a >= 86 and b >= 96.5, "a simulated finger like his", "%g %g" % (a, b))
    a, b = sim(); ok(a >= 92 and b >= 98.5, "a centred one", "%g %g" % (a, b))
# His slides through the whole Notes app, as the panel sent them, at the same times. Until 20 Dec 2026 the touch layer cut 52 of 64 in pieces
# (the rule for two quick taps that the panel joins into one touch) and 22 words came out right.
sys.argv[1:] = []; sys.path.insert(0, HERE)
import test_typing as T
T.WORDS = True
def touches(S):
    o = ""
    for s in S:
        p = s["points"]; o += "down %d %d\n" % tuple(p[0][1:]); t = 0
        for a, x, y in p[1:]: o += "wait %d\njump %d %d\n" % (a - t, x, y); t = a
        o += "wait %d\nup\nwait 450\n" % max(1, s["ms"] - t)
    return o + "wait 300\n"
parts = [slides[i:i + 8] for i in range(0, len(slides), 8)]
got = [T.typed("notes", touches(p)).split() for p in parts]
ok([len(g) for g in got] == [len(p) for p in parts], "one word for each slide: none is cut", [len(g) for g in got])
right = sum(a == b["word"] for g, p in zip(got, parts) for a, b in zip(g, p))
ok(right >= 60, "the right words in Notes", "%d of %d" % (right, len(slides)))
# Same recorded paths in exact fields. No implicit separator, even after the existing filename.
for app in ("files", "wifi"):
    T.learn(app)
    result = T.typed(app, touches(slides[:2]))
    ok(result == "".join(s["word"] for s in slides[:2]), app + ": two slides, no added spaces", result)
# A shell must receive the landing key, never a dictionary guess.
result = T.typed("term", touches(slides[:1]))
landing = T.typed("term", "tap %d %d\n" % tuple(slides[0]["points"][0][1:]))
ok(len(landing) == 1 and result == landing, "terminal: the landing letter alone", repr(result))
print("%d checks, %d failed" % (n, bad)); sys.exit(bad > 0)
