"""Every film of films.py through ffmpeg and dots.c as in the player, not in real time: what do the pictures look like, how large are they, how long do they take?
contents.py FOLDER [NAME ...]: one line for each film, then the worst of each number. Pictures of the last moment go to FOLDER/out. Ends with "N checks, M failed"."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); FOLDER = os.path.abspath(sys.argv[1]); os.environ.setdefault("FILM_STATE", FOLDER + "/state"); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import films, source
from loop import Loop
from system import Trouble, tool

SHOWN = {"drawn-on-black": 1, "drawn-on-blue-board": 1, "content-chart": 1}      # these are shown the other way round; no other. The chart: lines on six plain colours, some dark: all white, a line between them
STILL = ("drawn", "slides-a", "content-one", "content-black")
checks = failed = 0


def check(what, good):
    global checks, failed
    checks += 1; failed += not good
    if not good: print("FAILED: " + what)


def known(path):
    loop, got = Loop(), []
    source.probe(loop, source.file_stream(path), got.append)
    while not got: loop.turn()
    if isinstance(got[0], Trouble): return got[0]
    film = got[0]; source.look_for_bars(loop, source.file_stream(path), film, got.append)
    while len(got) < 2: loop.turn()
    film["bars"] = got[1]; return film


def main():
    all_films = films.make(FOLDER + "/films"); names = sys.argv[2:] or [n for n in all_films if not n.startswith(("damage", "length-long", "sound", "words"))]
    os.makedirs(FOLDER + "/out", exist_ok=True); measure = FOLDER + "/measure"; subprocess.run(["cc", "-O3", "-std=c11", "-w", "-o", measure, HERE + "/measure.c", "-lm"], check=True)
    rows = []
    for name in names:
        film = known(all_films[name])
        for fields, turned in ((4, 0), (4, 1), (1, 0)) if name in ("shape-16x9", "drawn-on-black") else ((4, 0),):
            rate = 21.3 if fields == 4 else 16; wide, high = (1416, 800) if turned else (1040, 812)
            (w, h), chain = source.place(film, wide, high, turned); label = name + (" turned" if turned else "") + (" whole" if fields == 1 else "")
            ff = subprocess.Popen(source.pictures(source.file_stream(all_films[name]), film, chain, 0, rate, 1), stdout=subprocess.PIPE)
            out = subprocess.run([measure, str(w), str(h), str(fields), str(rate), "%s/out/%s.pgm" % (FOLDER, label.replace(" ", "-"))], stdin=ff.stdout, stdout=subprocess.PIPE).stdout.decode(); ff.stdout.close(); ff.wait()
            try: n = dict((k, float(v)) for k, v in (x.split("=") for x in out.split()))
            except ValueError: check("%s: %s" % (label, out.strip()), False); continue
            cw, ch = (h, w) if turned else (w, h); bw, bh = (film["bars"] or (film["w"], film["h"]))[:2]; shape = film["shape"] * bw / film["w"] * film["h"] / bh
            n["stretch"] = 100 * abs(cw / ch / shape - 1); rows.append((label, n)); print("%-30s %4d x %-4d bars=%-20s %s stretch=%.1f" % (label, w, h, film["bars"], out.strip(), n["stretch"]), flush=True)
            must = SHOWN.get(name, 0) * 100
            check("%s: shown the other way round in %d %% of its pictures, not %d" % (label, n["turned"], must), abs(n["turned"] - must) <= 5)
            check("%s: what is light is not light (%.2f)" % (label, n["like"]), name == "content-chart" or n["like"] > (.75 if film["w"] > 100 else .6))
            check("%s: %.1f %% dirt on white paper" % (label, n["dirt"]), n["dirt"] < (1.5 if name == "content-chart" else .5))
            check("%s: %.1f ms for a picture" % (label, n["ms"]), n["ms"] < 30)
            if name.startswith(STILL): check("%s: %.1f %% of a still picture turn each second" % (label, n["turns"]), n["turns"] < 1)
            check("%s: the bars are %s" % (label, film["bars"]), bool(film["bars"]) == (name in ("bars-above", "bars-beside")))
    print("\nthe worst of each:")
    for k, worst in (("ms", max), ("kb", max), ("turns", max), ("like", min), ("range", min), ("dirt", max), ("stretch", max)):
        label, n = worst(rows, key=lambda r: r[1][k]); print("  %-8s %8.2f  %s" % (k, n[k], label))
    print("%d checks, %d failed" % (checks, failed)); return failed > 0


if __name__ == "__main__": sys.exit(main())
