"""The player alone in real time, with a silent mpv and a pretend Kindle (kindle.py): every kind of sound, length, damage and line. playing.py FOLDER [NAME ...]
A line for each, the worst first at the end. Ends with "N checks, M failed"."""
import multiprocessing, os, random, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); FOLDER = os.path.abspath(sys.argv[1]); os.environ["FILM_STATE"] = FOLDER + "/state"; os.environ["FILM_SILENT"] = "1"; sys.path.insert(0, HERE)
import films, kindle, player, source
from loop import Loop
from system import Trouble

UPRIGHT, TURNED, WHOLE = player.Place(1040, 812, 0, 4, 21.3, 8000, 1), player.Place(1416, 800, 1, 4, 21.3, 8000, 1), player.Place(1040, 812, 0, 1, 16, 8000, 1)
def jumpy(seed):
    r = random.Random(seed); v = [r.choice((0, 1.5e5, 6e5, 2e6)) for _ in range(400)]
    return lambda t: v[int(t * 2.5) % 400]


class Run:
    """Plays a film and does things to it. says: what a person would see."""
    def __init__(self, path, place=UPRIGHT, at=0, speed=1, **line):
        self.loop, got = Loop(), []; stream = source.file_stream(path); source.probe(self.loop, stream, got.append)
        while not got: self.loop.turn()
        if isinstance(got[0], Trouble): raise got[0]
        self.film = got[0]; self.k = kindle.Kindle(self.loop, **line); self.begun = time.monotonic(); self.notices = []
        self.p = player.Player(self.loop, self.film, stream, place, at, self.k.send, self.changed, speed); self.k.player = self.p
    def changed(self):
        if self.p.notice and self.p.notice not in self.notices: self.notices.append(self.p.notice)
    def until(self, good, seconds=20):
        end = time.monotonic() + seconds
        while not good():
            if time.monotonic() > end: return False
            self.loop.turn(.01)
        return True
    def runs(self): t = time.monotonic(); ok = self.until(lambda: self.p.runs); self.start = time.monotonic() - t; return ok
    def wait(self, s): self.until(lambda: False, s)
    def close(self): self.p.close(); self.k.closed = True


# ---- each returns (what is wrong, numbers) ----

def plays(path, seconds=4, least=.93, loose=60, damaged=False, **how):
    """From its beginning: is every picture there, at its time, and does the clock agree with the sound?"""
    r = Run(path, **how); bad = []
    if not r.runs(): return ["it never began"], {}
    k, t, wall = r.k, r.p.at(), time.monotonic(); r.wait(seconds); went = r.p.at() - t; wall = (time.monotonic() - wall) * 1000 * r.p.speed_now; made = r.k.shown + r.k.left
    late = sorted(map(abs, k.late)); rate = len(k.moments) / max(.1, k.moments[-1] - k.moments[0]) if len(k.moments) > 2 else 0
    n = {"start": r.start * 1000, "rate": rate, "left": 100 * k.left / max(1, made), "late": late[int(len(late) * .95)] if late else 0, "clock": max(map(abs, k.jumps[2:] or [0])), "off": abs(went - wall), "kb": k.bytes / 1000 / (seconds + r.start), "dry": k.dry}
    want = r.p.place.rate
    if not r.p.ended and rate < want * least: bad.append("only %.1f pictures a second" % rate)
    if not r.p.ended and n["off"] > 250 and not damaged: bad.append("in %.0f ms it went on by %.0f" % (wall, went))
    if n["clock"] > loose: bad.append("the clock jumps by %.0f ms" % n["clock"])
    if n["left"] > 5 and not damaged: bad.append("%.0f %% left out" % n["left"])
    if n["start"] > 4000: bad.append("it took %.1f s to begin" % r.start)
    r.close(); return bad, n
def ends(path, length, close=400, **how):
    """It plays to its end, says so, and begins anew when he taps play."""
    r = Run(path, at=max(0, length - 2500), **how); bad = []
    r.runs(); ended = r.until(lambda: r.p.ended or r.p.failed, 12)
    if not ended or r.p.failed: bad.append("no end (%s)" % r.p.failed)
    elif abs(r.p.length - length) > close: bad.append("its length is %d, not %d" % (r.p.length, length))
    else:
        r.p.play(); again = r.until(lambda: r.p.runs, 10)
        if not again or r.p.at() > 1500: bad.append("play after the end does not begin anew")
    n = {"start": r.start * 1000}; r.close(); return bad, n
def fails(path):
    """One whole sentence, soon."""
    t = time.monotonic()
    try: r = Run(path)
    except Trouble as e: return [] if str(e).endswith(".") else ["says: " + str(e)], {"start": (time.monotonic() - t) * 1000}
    good = r.until(lambda: r.p.failed, 10); why = r.p.failed; r.close()
    return [] if good and why.endswith(".") else ["it says nothing"], {"start": (time.monotonic() - t) * 1000}
def struggles(path, seconds, least, **how):
    """A line that cannot carry all of it. The sound may wait, but never run away from the pictures; the film goes on, and says why it waits."""
    r = Run(path, **how); bad = []
    if not r.runs(): r.close(); return ["it never began"], {}
    a = r.p.at(); r.wait(seconds); went = (r.p.at() - a) / seconds / 10; k = r.k; rate = len(k.moments) / seconds
    n = {"start": r.start * 1000, "rate": rate, "dry": k.dry, "clock": max(map(abs, k.jumps[2:] or [0])), "plays": went, "stops": k.stops, "left": 100 * k.left / max(1, k.left + k.shown)}
    if k.stops > 2: bad.append("it stopped %d times" % k.stops)
    if went < least: bad.append("it stood for %.0f %% of the time" % (100 - went))
    if k.dry > seconds * 100: bad.append("for %.0f ms there was sound without pictures" % k.dry)
    if went < 90 and not r.notices: bad.append("it waited and did not say why")
    r.close(); return bad, n
def jumps(path):
    """He slides, turns the Kindle, changes the look and the speed, opens a sheet, all at once: it ends where he asked for, with the pictures of the last place."""
    r = Run(path); bad, waits = [], []; r.runs()
    for what in (lambda p: p.seek(4000), lambda p: p.seek(1000), lambda p: p.moves(TURNED), lambda p: p.look("film"), lambda p: p.speed(1.5), lambda p: p.moves(WHOLE), lambda p: (p.seek(3000), p.seek(500), p.seek(2000))):
        what(r.p); s = r.p.number; t = time.monotonic()
        if not r.until(lambda: r.k.stream == s and r.k.first, 8): bad.append("no picture after a jump"); break
        waits.append((time.monotonic() - t) * 1000)
        if not r.until(lambda: r.p.runs, 8): bad.append("it does not go on after a jump"); break
    if not 1900 <= r.p.at() <= 3500: bad.append("it stands at %d, not after 2000" % r.p.at())
    r.p.cover(True); r.wait(.3); a = r.p.at(); r.wait(.5)
    if r.p.runs or r.p.at() != a: bad.append("it runs on under a sheet")
    r.p.cover(False)
    if not r.until(lambda: r.p.runs, 3): bad.append("it does not go on after the sheet")
    r.p.pause(); r.p.cover(True); r.p.cover(False); r.wait(.4)
    if r.p.runs: bad.append("his pause is forgotten")
    r.close(); return bad, {"start": max(waits or [0])}
def loses(path):
    r = Run(path, lose=(9, 40)); bad = []; r.runs(); r.wait(3)
    if r.k.streams < 3: bad.append("nobody noticed the lost pictures")
    if not r.p.runs or r.k.shown < 30: bad.append("it does not go on")
    r.close(); return bad, {"rate": r.k.shown / 3}


def situations():
    F = films.make(FOLDER + "/films"); s = {}
    for n in F:
        if n.startswith(("speed", "sound", "words")) or n in ("shape-huge", "shape-tiny", "content-interlaced", "drawn-on-black", "content-grain", "slides-fast"): s[n] = (plays, F[n])
    s["turned"] = (plays, F["speed-24"], dict(place=TURNED)); s["whole pictures"] = (plays, F["speed-24"], dict(place=WHOLE)); s["one and a half times as fast"] = (plays, F["speed-24"], dict(speed=1.5, seconds=3)); s["half as fast"] = (plays, F["speed-24"], dict(speed=.5))
    s["a small store"] = (plays, F["length-20s"], dict(place=UPRIGHT._replace(room=1200), seconds=8)); s["cold: 11 a second"] = (plays, F["speed-24"], dict(place=UPRIGHT._replace(rate=11))); s["three hours, near its end"] = (ends, F["length-long"], 10051434, dict(close=8000)); s["1 s long"] = (ends, F["length-1s"], 1000); s["5 s long"] = (ends, F["length-5s"], 5000)
    s["no sound, to its end"] = (ends, F["sound-none"], 6000); s["the sound ends early"] = (ends, F["sound-short"], 6000); s["ends early"] = (ends, F["damage-ends-early"], 3000, dict(close=1500)); s["holes in the file"] = (plays, F["damage-holes"], dict(least=.5, loose=2500, damaged=True))
    for n in ("damage-empty", "damage-noise", "damage-words", "damage-only-sound", "damage-gone", "damage-no-end"): s[n] = (fails, F[n])
    w = F["length-20s"]; s["line 0.4 MB/s"] = (struggles, w, 10, 4e5, 90); s["line 0.15 MB/s"] = (struggles, w, 10, 1.5e5, 70); s["line 0.15 MB/s, slides"] = (struggles, F["drawn-on-white"], 5, 1.5e5, 95); s["line 2 MB/s, 40 ms away, turned"] = (struggles, w, 5, 2e6, 90)
    s["line that jumps"] = (struggles, w, 5, "jumpy", 25); s["line dead for 2 s"] = (struggles, w, 8, "hole", 70); s["his hands"] = (jumps, w); s["pictures lost"] = (loses, w)
    return s


def one(name):
    f, path, *more = SITUATIONS[name]
    try:
        if f is struggles:
            seconds, v, least = more; speed = jumpy(4) if v == "jumpy" else (lambda t: 0 if 1.8 < t < 3.8 else 2e6) if v == "hole" else lambda t: v
            return name, *struggle(path, seconds, speed, least, delay=.04 if "40 ms" in name else .004, place=TURNED if "turned" in name else UPRIGHT)
        how = more.pop() if more and isinstance(more[-1], dict) else {}
        return name, *f(path, *more, **how)
    except (Trouble, RuntimeError, OSError) as e: return name, [str(e)], {}
def struggle(path, seconds, speed, least, delay, place):
    r = kindle.Kindle; kindle.Kindle = lambda loop: r(loop, speed=speed, delay=delay)
    try: return struggles(path, seconds, least, place=place)
    finally: kindle.Kindle = r


if __name__ == "__main__":
    import dots; dots.library(); SITUATIONS = situations(); names = sys.argv[2:] or list(SITUATIONS); failed = 0; rows = []
    with multiprocessing.get_context("fork").Pool(int(os.environ.get("FILM_AT_ONCE", 3))) as pool:
        for name, bad, n in pool.imap(one, names, 1):
            print("%-34s %s" % (name, " ".join("%s=%.0f" % x for x in n.items())), flush=True); rows.append((name, n)); failed += bool(bad)
            for b in bad: print("FAILED: %s: %s" % (name, b), flush=True)
    print("\nthe worst of each:")
    for k, worst, what in (("start", max, "ms until it runs"), ("rate", min, "pictures a second"), ("left", max, "% left out"), ("late", max, "ms late, 95 of 100"), ("clock", max, "ms that the clock was corrected by"), ("dry", max, "ms of sound without a picture"), ("plays", min, "% of the time it ran, on a bad line")):
        have = [r for r in rows if k in r[1]]
        if have: name, n = worst(have, key=lambda r: r[1][k]); print("  %-6s %7.0f  %-38s %s" % (k, n[k], what, name))
    print("%d checks, %d failed" % (len(names), failed)); sys.exit(failed > 0)
