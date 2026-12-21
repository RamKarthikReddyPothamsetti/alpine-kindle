#!/usr/bin/env python3
"""Tests of video.py with a pretend app over its socket. Written by the author of the code, from apps/SPEC-video.md. No Kindle, no net, no sound
(mpv runs with --ao=null).   test_video.py [NAME ...]   all parts side by side; test_video.py play FILE [SECONDS]: plays a film to the pretend app."""
import json, os, re, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time
os.environ["ALPINE_AO"] = "null"
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import video

class Pretend:
    """The app: takes messages, checks their form and order, and keeps a clock as the contract says."""
    def __init__(self, sock, view=(0, 40, 1072, 804, 0, 2), slow=0, first="video 1"):
        self.c = socket.socket(socket.AF_UNIX); self.c.settimeout(20); self.c.connect(sock)
        self.view, self.slow = view, slow                  # slow: bytes a second
        self.list, self.m, self.gen, self.fields, self.clocks, self.subs, self.notes, self.error, self.faults, self.closed = None, None, None, [], [], [], [], None, [], False
        self.ms, self.gens = [], []
        self.cond = threading.Condition(); self.t = 0
        threading.Thread(target=self.read, daemon=True).start()
        self.say(first)
    def say(self, *lines): self.c.sendall("".join(l + "\n" for l in lines).encode())
    def wrong(self, text): self.faults.append(text)
    def get(self, n):
        b = b""
        while len(b) < n:
            more = self.c.recv(min(n - len(b), 4096 if self.slow else 1 << 20))
            if not more: raise EOFError
            if self.slow: time.sleep(len(more) / self.slow)
            b += more
        return b
    def read(self):
        try:
            while True:
                kind, n = struct.unpack("<cI", self.get(5)); b = self.get(n); now = time.monotonic()
                with self.cond: self.take(kind, b, now); self.cond.notify_all()
        except (OSError, EOFError): pass
        with self.cond: self.closed = True; self.cond.notify_all()
    def take(self, kind, b, now):
        if kind == b"L": self.list = [r.split("\t") for r in b.decode().splitlines()]
        elif kind == b"M":
            gen, fields, dot, turned, x, y, w, h, rate, zero, length = struct.unpack("<BBBBHHHHHHI", b[:20])
            self.m = dict(gen=gen, fields=fields, dot=dot, turned=turned, x=x, y=y, w=w, h=h, rate=rate, length=length, title=b[20:].decode(), at=now)
            X, Y, W, H, T, D = self.view
            if x % 8 or w % 16 or h % 2 or not w or not h: self.wrong("M: odd place %r" % self.m)
            if (turned, dot) == (T, D) and not (X <= x and x + w * dot <= X + W and Y <= y and y + h * dot <= Y + H): self.wrong("M: outside the box %r" % self.m)
            if gen == self.gen: self.wrong("M: GEN did not count up")
            self.gen, self.fields, self.clocks, self.subs, self.place = gen, [], [], [], None; self.gens.append(gen); self.ms.append(self.m)
        elif kind == b"F":
            gen, field, zero, ms = struct.unpack("<BBHI", b[:8])
            if gen != self.gen: return self.wrong("F of GEN %d after M of %s" % (gen, self.gen))
            m = self.m
            if len(b) - 8 != m["w"] // 8 * m["h"] // m["fields"]: self.wrong("F: %d bytes" % len(b))
            if field != len(self.fields) % m["fields"]: self.wrong("F: field %d out of order" % field)
            if self.fields and abs(ms - self.fields[-1][1] - 1e5 / m["rate"]) > 1.1: self.wrong("F: time %d after %d" % (ms, self.fields[-1][1]))
            ahead = ms - self.clock(now)
            if self.clocks and ahead > 8150: self.wrong("F: %d ms ahead" % ahead)
            self.fields.append((field, ms, b[8:], now, ahead))
        elif kind == b"C":
            gen, paused, zero, place = struct.unpack("<BBHI", b)
            if gen != self.gen: return self.wrong("C of GEN %d after M of %s" % (gen, self.gen))
            if not paused and (not self.clocks or self.clocks[-1][1]) and not self.fields: self.wrong("C: runs without fields")
            self.clocks.append((now, paused, place))
        elif kind == b"S":
            gen, _, _, a, z = struct.unpack("<BBHII", b[:12])
            if gen != self.gen: return self.wrong("S of GEN %d" % gen)
            self.subs.append((a, z, b[12:].decode(), self.fields[-1][1] if self.fields else None))
        elif kind == b"E": self.error = b.decode(); self.m = None
        elif kind == b"I": self.notes.append(b.decode())
        else: self.wrong("unknown message %r" % kind)
    def clock(self, now=None):
        if not self.clocks: return 0
        t, paused, place = self.clocks[-1]
        return place + (0 if paused else ((now or time.monotonic()) - t) * 1000)
    def ahead(self): return (self.fields[-1][1] if self.fields else 0) - self.clock()
    def paused(self): return not self.clocks or bool(self.clocks[-1][1])
    def until(self, what, limit=10):
        with self.cond: return self.cond.wait_for(lambda: what(self), limit)
    def open(self, id): self.say("view %d %d %d %d %d %d" % self.view, "open " + id)
    def close(self):
        try: self.c.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.c.close()

def picture(m, fields):
    """The last four fields as rows of 0 (black) and 1."""
    rows = [[1] * m["w"] for _ in range(m["h"])]
    for k, ms, b, *_ in fields[-4:]:
        n = m["w"] // 16
        for r in range(m["h"] // 2):
            bits = int.from_bytes(b[r * n:r * n + n], "big")
            rows[r * 2 + (0, 1, 0, 1)[k]][(0, 1, 1, 0)[k]::2] = [1 - (bits >> i & 1) for i in range(n * 8 - 1, -1, -1)]
    return rows

def play(path, limit=1e9):
    folder = tempfile.mkdtemp(prefix="alpine-video-"); s = video.Service(folder, lambda t: print("   " + t))
    try:
        f = s.films.add(path); print("film:", {k: v for k, v in f.items() if k != "source"}); s.start()
        a = Pretend(s.sock); a.say("list"); a.until(lambda a: a.list); t0 = time.monotonic(); a.open(f["id"]); n = 0
        while not a.error and time.monotonic() - t0 < limit:
            time.sleep(2); a.say("state %d 0 %d" % (len(a.fields), a.ahead())); n += 1
            if n % 5 == 0: print("%6.1f s: place %7d, ahead %5d, fields %d, subtitles %d, faults %d" % (time.monotonic() - t0, a.clock(), a.ahead(), len(a.fields), len(a.subs), len(a.faults)), flush=True)
            if a.paused() and a.fields and a.clock() > f["length_ms"] - 500: print("the end"); break
        print("M:", a.m, "\nfaults:", a.faults[:5], "error:", a.error, "notes:", a.notes); a.close()
    finally: s.stop(); shutil.rmtree(folder)


# ---- the parts ------------------------------------------------------------------------------------------------------------

bad = 0
def ok(what, text, more=""):
    global bad
    if not what: bad += 1; print("  FAILED: %s %s" % (text, more), flush=True)

def ffmpeg(*args): subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)
def make(path, seconds=8, rate="24", size="320x180", sound=True, vf="null", more=()):
    """A moving picture with a tone."""
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=%s:r=%s:d=%s" % (size, rate, seconds), *(["-f", "lavfi", "-i", "sine=440:d=%s" % seconds] if sound else []), "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", *(["-c:a", "aac"] if sound else []), *more, path)
    return path

def kids(of=None):
    """The helpers that this process (or another) has now: {pid: name}."""
    out = {}
    for l in subprocess.run(["ps", "-axo", "pid=,ppid=,stat=,command="], capture_output=True, text=True).stdout.splitlines():
        pid, ppid, stat, cmd = l.split(None, 3)
        if int(ppid) == (of or os.getpid()) and not cmd.startswith("ps ") and "Z" not in stat: out[int(pid)] = cmd.split()[0].split("/")[-1]
    return out
def none_left(text):
    end = time.monotonic() + 3
    while kids() and time.monotonic() < end: time.sleep(0.05)
    ok(not kids(), "no processes left " + text, kids())

class Run:
    """A service in a folder of its own, with its films and an app."""
    def __init__(self, *sources, **app):
        self.folder, self.out = tempfile.mkdtemp(prefix="av-"), []
        self.s = video.Service(os.path.join(self.folder, "run"), self.out.append)
        self.films = [self.s.films.add(x) for x in sources]
        self.s.start()
        self.a = Pretend(self.s.sock, **app) if app.pop("app", True) else None
    def open(self, i=0, limit=10):
        self.a.open(self.films[i]["id"]); ok(self.a.until(lambda a: not a.paused(), limit), "it runs", (self.a.error, self.out[-3:]))
    def place(self, i=0): return self.s.films.get(self.films[i]["id"])["place_ms"]
    def end(self, wait=True):
        if self.a: ok(not self.a.faults, "no faults seen by the app", self.a.faults[:4]); self.a.close()
        self.s.stop()
        if wait: none_left("after the service")
        shutil.rmtree(self.folder)

W = tempfile.mkdtemp(prefix="alpine-video-test-") if __name__ == "__main__" else None
def at(name): return os.path.join(W, name)

def part_pieces():
    rb = video.real_bars
    ok("bars: above and below, left and right", rb(1920, 800, 0, 140, 1920, 1080, False) == [1920, 800, 0, 140] and rb(1440, 1080, 240, 0, 1920, 1080, False) == [1440, 1080, 240, 0])
    ok("bars: a drawing on black is cut nowhere", rb(1920, 800, 0, 140, 1920, 1080, True) is None and rb(1700, 960, 40, 60, 1920, 1080, True) is None)
    old = at("oldbars"); keep = video.Films(old)
    with open(keep.path, "w") as f: json.dump([dict(id="a", title="A", source="/a", w=1280, h=720, bars=[1198, 650, 26, 20], board=True), dict(id="b", title="B", source="/b", w=1920, h=1080, bars=[1920, 800, 0, 140], board=False), dict(id="c", title="C", source="/c", bars=[1, 2])], f)
    ok("bars: a wrong crop from before goes, a right one stays", [x.get("bars") for x in keep.all()] == [None, [1920, 800, 0, 140], None], [x.get("bars") for x in keep.all()])
    ok("mute: understood", video.understand("mute 1") == ("mute", ("1",)) and video.understand("mute 2") is None)
    ok("bars: dark edges of a scene are none: on one side only, or on all four", rb(1700, 1080, 0, 0, 1920, 1080, False) is None and rb(1600, 900, 160, 90, 1920, 1080, False) is None and rb(1920, 1080, 0, 0, 1920, 1080, False) is None)
    film = dict(w=1280, h=546, sar=1.0, bars=None, laced=False)
    for f in (film, dict(film, w=720, h=576, sar=64 / 45), dict(film, w=1080, h=1920), dict(film, w=640, h=480), dict(film, w=1920, h=1080, bars=[1920, 800, 0, 140]), dict(film, w=100, h=3000), dict(film, w=3000, h=100)):
        for view in ((0, 40, 1072, 804, 0, 2), (0, 40, 1072, 804, 0, 1), (0, 40, 1072, 1408, 1, 2), (0, 40, 1072, 1408, 1, 1), (3, 41, 333, 777, 1, 2), (5, 0, 64, 64, 0, 2)):
            b = video.fit(f, view); X, Y, W_, H, turned, dot = view
            ok(b["x"] % 8 == 0 and b["w"] % 16 == 0 and b["h"] % 2 == 0 and X <= b["x"] and b["x"] + b["w"] * dot <= X + W_ and Y <= b["y"] and b["y"] + b["h"] * dot <= Y + H, "fit: in the box", (f, view, b))
            sw, sh = map(int, re.search(r"scale=(\d+):(\d+)", b["steps"]).groups()); bw, bh = (f["bars"] or (f["w"], f["h"]))[:2]; shape = bw * f["sar"] / bh
            ok(abs(sw / sh / shape - 1) < 0.02 or min(sw, sh) < 60, "fit: not stretched", (f, view, b))
            cw, ch = map(int, re.search(r"crop=(\d+):(\d+)(?:,transpose=1)?,format", b["steps"]).groups())
            ok(min(sw, sh) < 150 or cw * ch > 0.95 * sw * sh, "fit: hardly anything cut off", (f, view, b))
            ok((cw, ch) == ((b["h"], b["w"]) if turned else (b["w"], b["h"])), "fit: turned")
    b = video.fit(film, (0, 40, 1072, 1408, 1, 2)); ok(b["w"] * b["h"] > 200000, "fit: turned uses the long side", b)
    srt = "1\n00:00:01,000 --> 00:00:02,500\n<i>Hello</i>\nthere &amp; here\n\n2\n00:00:02,000 --> 00:00:04,000\n{\\an8}Two\n\n3\n00:00:04,010 --> 00:00:05,000\nA\n\n4\n00:00:04,020 --> 00:00:05,500\nB\n\n5\n00:00:06,000 --> 00:00:07,000\n\n"
    ok(video.tidy(video.parse(srt)) == [(1000, 2000, "Hello\nthere & here"), (2000, 4000, "Two"), (4010, 5500, "A\nB")], "SRT", video.tidy(video.parse(srt)))
    ok(video.parse("WEBVTT\n\nNOTE x\n\n01:02.5 --> 01:03.000 align:start\nHi\n\n1:00:00.000 --> 1:00:01.000\nLate") == [(62500, 63000, "Hi"), (3600000, 3601000, "Late")], "VTT")
    ok([video.begin_at(dict(length_ms=600000, place_ms=p)) for p in (0, 1000, 570000, 581000, 583000)] == [0, 1000, 570000, 0, 0], "begins where he left it")
    for l, w in (("view 0 40 1072 804 0 2", ("0", "40", "1072", "804", "0", "2", None, None)), ("view 0 40 1072 804 0 2 21", ("0", "40", "1072", "804", "0", "2", "21", None)), ("view 0 40 1072 804 0 1 16 1", ("0", "40", "1072", "804", "0", "1", "16", "1")), ("ink paper", ("paper",)), ("seek 5", ("5",)), ("seek -5", ("-5",)), ("state 1 2 -3", ("1", "2", "-3")), ("play", ())): ok(video.understand(l) == (l.split()[0], w), "line " + l)
    for l in ("", "view 1 2 3", "view 0 0 100 100 0 2 16 2", "view 0 0 100 100 0 2 16 1 1", "view 0 0 100 100 0 3", "view 0 0 100 100 0 2 ", "ink red", "play now", "open ../x", "open a b", "nonsense", "seek x"): ok(video.understand(l) is None, "odd line " + l)
    f = lambda **k: dict(url="https://x/%s" % k.get("format_id"), protocol="https", **k)
    forms = [f(format_id="a1", vcodec="none", acodec="opus"), f(format_id="p1", vcodec="avc1", acodec="none", height=720, width=1280), dict(f(format_id="p2", vcodec="vp9", acodec="none", height=720, width=1280), protocol="m3u8_native"),
             dict(f(format_id="p3", vcodec="avc1", acodec="none", height=1080, width=1920), protocol="m3u8_native"), dict(f(format_id="a2", vcodec="none", acodec=None), protocol="m3u8_native", language_preference=-1), dict(f(format_id="a3", vcodec="none", acodec=None), protocol="m3u8_native", language_preference=10), dict(f(format_id="story"), protocol="mhtml")]
    ok([x["format_id"] for x in video.pick(dict(formats=forms))] == ["p2", "a3"], "streams: in pieces, 720 lines, his language")
    one = f(format_id="0", ext="mp4"); p, q = video.pick(dict(formats=[one])); ok(p is one and q is one, "streams: one file for both")
    p, q = video.pick(dict(formats=[f(format_id="b", vcodec="h264", acodec="none", height=2160, width=3840)])); ok(p["format_id"] == "b" and q is None, "streams: only a large silent one")
    films = video.Films(at("list")); code = "import sys; sys.path.insert(0, %r); import video; f = video.Films(%r)\nfor i in range(25):\n  with f.change() as l: l.insert(0, {'id': sys.argv[1] + str(i), 'title': 't', 'length_ms': 1, 'place_ms': 0})" % (HERE, at("list"))
    ps = [subprocess.Popen([sys.executable, "-c", code, x]) for x in "abcd"]; [p.wait() for p in ps]
    ok(len(films.all()) == 100, "four writers at once lose nothing", len(films.all())); ok(os.stat(films.path).st_mode & 0o777 == 0o600 and os.stat(at("list")).st_mode & 0o777 == 0o700, "private")
    with open(films.path, "w") as g: g.write("{broken")
    ok(films.all() == [], "a broken list does not stop us")
    with films.change() as l: l.append({"id": "x"})
    ok(open(films.path + ".broken").read() == "{broken" and films.get("x"), "a broken list is kept aside")

def part_dots():   # which dot goes where
    w, h, where = 64, 32, ((0, 0), (1, 1), (1, 0), (0, 1))
    def film(pictures, fields=4, pattern="blue"):
        out = subprocess.run([video.film_tool(), str(w), str(h), str(fields), "2400", "8", "40", "2", pattern], input=b"".join(pictures), stdout=subprocess.PIPE, check=True).stdout
        size = w // (1 if fields == 1 else 2) // 8 * (h // 2 if fields == 4 else h); return [out[i:i + size] for i in range(20, len(out), size)]
    for k, (kx, ky) in enumerate(where):   # only the dots of field k are black
        one = bytes(0 if (x % 2, y % 2) == (kx, ky) else 255 for y in range(h) for x in range(w))
        got = film([one] * 8); ok(len(got) == 8 and all(f == (b"\xff" if i % 4 == k else b"\0") * len(f) for i, f in enumerate(got)), "field %d has its dots" % k, [f[:2] for f in got])
    for k in (0, 1):
        one = bytes(0 if (x + y + k) % 2 == 0 else 255 for y in range(h) for x in range(w)); got = film([one] * 4, 2); ok(len(got) == 4 and all(f == (b"\xff" if i % 2 == k else b"\0") * len(f) for i, f in enumerate(got)), "2 fields: field %d" % k)
    left = bytes(0 if x < 16 else 255 for y in range(h) for x in range(w)); ok(all(f == b"\xff\0\0\0" * (h // 2) for f in film([left] * 4)), "leftmost dot in the top bit, 1 = black"); ok(film([left] * 2, 1)[0] == b"\xff\xff" + b"\0" * 6 + film([left], 1)[0][8:], "1 field")
    g = film([bytes([0] * 32 + [255] * 32) * h] * 4 + [left] * 8); ok(all(a == b for a, b in zip(g[4:8], g[8:])) and g[4] == b"\xff\0\0\0" * (h // 2), "a cut is there at once, and then it stands still")
    for p in ("blue", "bayer"): n = [int.from_bytes(f, "big").bit_count() for f in film([bytes(x * 4 for x in range(w)) * h] * 4, 4, p)]; ok(0.4 < sum(n) / (w * h) < 0.6, "greys: " + p, n)
    # sideways: the film's top edge lies along the screen's right edge, its left edge along the top
    ffmpeg("-f", "lavfi", "-i", "color=white:s=320x180:r=24:d=3,drawbox=x=0:y=0:w=160:h=90:color=black:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p", at("corner.mp4"))
    r = Run(at("corner.mp4"), view=(0, 40, 1072, 1408, 1, 2)); r.open(); p = picture(r.a.m, r.a.fields); W_, H = r.a.m["w"], r.a.m["h"]; q = lambda x, y: sum(sum(l[x * W_ // 2 + 20:(x + 1) * W_ // 2 - 20]) for l in p[y * H // 2 + 20:(y + 1) * H // 2 - 20]) / ((W_ // 2 - 40) * (H // 2 - 40))
    ok(q(1, 0) < 0.1 and min(q(0, 0), q(0, 1), q(1, 1)) > 0.9, "sideways: the film's upper left corner is the screen's upper right one", [q(x, y) for x in (0, 1) for y in (0, 1)]); r.end()

def part_whole():   # from start to end; pause; the end; from the beginning again; the list; the place
    r = Run(make(at("whole_film.mp4"), 7), make(at("second.mp4"), 60)); a = r.a
    a.say("list"); ok(a.until(lambda a: a.list), "list")
    ok([x[1:] for x in a.list] == [["second", "60000", "0"], ["whole film", "7000", "0"]] or (a.list[0][1] == "second" and abs(int(a.list[0][2]) - 60000) < 60), "the list, newest first", a.list)
    t0 = time.monotonic(); r.open(0); ok(time.monotonic() - t0 < 1.5, "starts soon", time.monotonic() - t0)
    ok(a.m["title"] == "whole film" and a.m["rate"] == 2400 and a.m["fields"] == 4 and abs(a.m["length"] - 7000) < 60, "M", a.m)
    sent = [x for x in a.fields if x[3] < a.clocks[-1][0]]; ok(sent and sent[-1][1] >= 950, "a second of fields before the sound", sent and sent[-1][1])
    time.sleep(1.5); a.say("pause"); ok(a.until(lambda a: a.paused(), 1), "pause"); p = a.clock(); time.sleep(0.7); ok(a.clock() == p and 1200 < p < 2600, "it stands", p)
    b = picture(a.m, a.fields); ok(0.1 < sum(map(sum, b)) / (a.m["w"] * a.m["h"]) < 0.9, "there is a picture")
    a.say("play"); ok(a.until(lambda a: not a.paused(), 1), "play"); time.sleep(0.5); ok(abs(a.clock() - p - 450) < 200, "goes on where it stood", a.clock() - p)
    ok(a.until(lambda a: a.paused(), 9) and abs(a.clock() - a.m["length"]) < 130, "stands at the end", a.clock()); ok(abs(a.fields[-1][1] - 7000) < 100 and len(a.fields) in (167, 168, 169), "every field came", (len(a.fields), a.fields[-1][1]))
    a.say("play"); ok(a.until(lambda a: not a.paused() and a.clock() < 1500, 3), "play after the end: from the beginning"); a.say("close"); time.sleep(0.5); none_left("after close")
    r.open(1); a.say("seek 30000"); ok(a.until(lambda a: not a.paused() and a.clock() > 30000, 3), "jump"); a.say("close", "list"); a.list = None; ok(a.until(lambda a: a.list), "list again")
    ok(30000 <= int(a.list[0][3]) < 33000, "the place is kept", a.list); r.open(1); ok(30000 <= a.clock() < 34000, "opens where he left it", a.clock())
    a.say("close"); a.until(lambda a: False, 0.3); a.list = None; subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import video; sys.exit(video.command(%r, %r))" % (HERE, os.path.join(r.folder, "run"), make(at("third.mp4"), 2))], check=True, stdout=subprocess.DEVNULL)
    ok(a.until(lambda a: a.list, 5) and a.list[0][1] == "third", "a film that is added comes by itself", a.list); r.end()

def part_clear():   # whole pictures, 16 a second (`view ... 16 1`)
    ffmpeg("-f", "lavfi", "-i", "color=white:s=320x180:r=24:d=12,drawbox=x=0:y=0:w=160:h=90:color=black:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p", at("corner.mp4"))
    r = Run(at("corner.mp4"), make(at("long.mp4"), 60)); a = r.a; v = (0, 40, 1072, 804, 0, 1)
    f = r.films[0]["id"]; a.say("view %d %d %d %d %d %d 16 1" % v, "open " + f); ok(a.until(lambda a: a.m and len(a.fields) > 20, 5), "pictures come", a.error)
    m, w, h = a.m, a.m["w"], a.m["h"]; ok((m["fields"], m["rate"], m["dot"], w) == (1, 1600, 1, 1072), "M", m)
    ok(all(len(x[2]) == w * h // 8 and x[0] == 0 for x in a.fields), "each one is a whole picture", {len(x[2]) for x in a.fields})
    b = a.fields[5][2]; dark = lambda x0, x1, y0, y1: sum((int.from_bytes(b[y * w // 8:(y + 1) * w // 8], "big") >> (w - x1) & (1 << x1 - x0) - 1).bit_count() for y in range(y0, y1)) / ((x1 - x0) * (y1 - y0))
    ok(dark(20, w // 2 - 20, 20, h // 2 - 20) > 0.97 and dark(w // 2 + 20, w - 20, 20, h // 2 - 20) < 0.03 and dark(20, w // 2 - 20, h // 2 + 20, h - 20) < 0.03, "the corner is where it belongs")
    ok(a.until(lambda a: a.paused() and a.clocks and a.clock() > 11500, 16), "to its end", a.clock()); ok(len(a.fields) in (191, 192, 193), "every picture came", len(a.fields)); ok(not a.faults, "in order", a.faults)
    for big, ms in ((v, 8000), ((0, 40, 1072, 1408, 1, 1), 0)):   # no more than the app has room for
        n = a.gen; a.say("view %d %d %d %d %d %d 16 1" % big, "open " + r.films[1]["id"], "pause"); ok(a.until(lambda a: a.gen != n and a.m["fields"] == 1 and a.fields, 5), "opens"); time.sleep(3)
        most = min(8000, (12 << 20) * 1000 // (len(a.fields[0][2]) * 16)); ok(abs(a.ahead() - most) < 200 and (not ms or most > 7000), "as far ahead as there is room", (a.ahead(), most)); ok(sum(len(x[2]) for x in a.fields if x[1] >= a.clock()) < 13 << 20, "it fits")
    n = a.gen; a.say("view %d %d %d %d %d %d 21" % v); ok(a.until(lambda a: a.gen != n and len(a.fields) > 8, 5) and a.m["fields"] == 4 and a.m["rate"] == 2100, "back to four groups of dots", a.m); r.end()

def flashes(a):
    """The times at which the picture becomes white."""
    n, out, light = a.m["w"] // 2 * (a.m["h"] // 2), [], [(ms, 1 - int.from_bytes(b, "big").bit_count() / (len(b) * 8)) for _, ms, b, *_ in a.fields]
    return [m2 for (m1, l1), (m2, l2) in zip(light, light[1:]) if l2 > 0.9 > l1]

def part_sync():   # a white flash and a beep at 1 s, 4 s, 7 s ...
    ffmpeg("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=30,geq=lum='if(lt(mod(T,3)-1,0.2)*gte(mod(T,3),1),235,60)':cb=128:cr=128", "-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t,3)-1,0.2)*gte(mod(t,3),1),0.8*sin(2*PI*1000*t),0)':s=48000:d=30", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", at("flash.mp4"))
    # what mpv calls 5.5 s is 5.5 s of the film: the beep comes 1.5 s later, at 7 s
    subprocess.run(["mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pcm", "--ao-pcm-file=" + at("beep.wav"), "--ao-pcm-waveheader=no", "--audio-format=s16", "--audio-samplerate=48000", "--audio-channels=mono", "--hr-seek=yes", "--start=5.5", "--length=3", at("flash.mp4")], check=True)
    raw = open(at("beep.wav"), "rb").read(); first = next(i for i in range(0, len(raw) - 2, 2) if abs(struct.unpack_from("<h", raw, i)[0]) > 3000) / 2 / 48000
    ok(abs(first - 1.5) < 0.02, "mpv's places are the film's", first)
    r = Run(at("flash.mp4")); a = r.a; r.open(); time.sleep(6)
    for start in (0, 5500):
        if start: a.say("seek 5500"); a.until(lambda a: a.m["gen"] == 2 and not a.paused() and a.ahead() > 6000, 8); time.sleep(3)
        got = [x for x in flashes(a) if x > start + 300]; want = [x for x in range(1000, 30000, 3000) if x > start + 300][:len(got)]
        ok(len(got) >= 3 and all(abs(g - w) <= 42 for g, w in zip(got, want)), "flashes at their times", (got, want))
        # each clock message against mpv itself, asked by another way and at another moment
        off = []
        for _ in range(40): value, when = r.s.clock.sound.ask("audio-pts"); off.append(a.clock(when) - value * 1000); time.sleep(0.05)
        ok(max(map(abs, off)) < 40, "clock messages within 40 ms", "%.0f to %.0f ms" % (min(off), max(off))); print("  clock against mpv: %.1f to %.1f ms off" % (min(off), max(off)))
        runs = [c for c in a.clocks if not c[1]]; gaps = [y[0] - x[0] for x, y in zip(runs, runs[1:])]; ok(max(gaps) < 0.65, "a clock message every 500 ms", max(gaps))
        steps = [abs((y[2] - x[2]) - (y[0] - x[0]) * 1000) for x, y in zip(runs[4:], runs[5:])]; ok(max(steps) < 40, "the clock runs evenly", max(steps))
    r.end()

def part_jumps():
    r = Run(make(at("long.mp4"), 600, size="640x360", more=("-g", "250"))); a = r.a; r.open(); took = []
    for to in (300000, 100500, 590000, 0, 444444):
        n, t0 = a.gen, time.monotonic(); a.say("seek %d" % to); ok(a.until(lambda a: a.gen != n and a.fields, 5), "fields after a jump"); took.append(time.monotonic() - t0)
        ok(abs(a.fields[0][1] - to) < 2 and a.until(lambda a: not a.paused(), 5), "runs at the new place", a.fields[:1])
    ok(max(took) < 1, "first field within 1 s", took); print("  first field after a jump: %s ms" % ", ".join("%.0f" % (t * 1000) for t in took))
    for i in range(20): a.say("seek %d" % (10000 * i + 5000)); time.sleep(0.03)
    ok(a.until(lambda a: a.fields and abs(a.fields[0][1] - 195000) < 2 and not a.paused(), 5), "20 quick jumps: the last one counts", a.fields[:1]); ok(sorted(kids().values()) == sorted(["ffmpeg", "mpv"] + [x for x in kids().values() if x.startswith("film-")]) and len(kids()) == 3, "20 quick jumps: one of each", kids())
    time.sleep(0.5); ok(abs(a.clock() - r.s.clock.guess()) < 60 and a.clock() > 195000, "the sound is there too", a.clock())
    for view in ((0, 40, 1072, 1408, 1, 2), (0, 40, 1072, 1408, 1, 1), (0, 40, 1072, 804, 0, 1), (0, 40, 1072, 804, 0, 2)):
        n, p, a.view = a.gen, a.clock(), view; a.say("view %d %d %d %d %d %d" % view); ok(a.until(lambda a: a.gen != n and not a.paused() and a.ahead() > 3000, 8), "new view")
        ok((a.m["turned"], a.m["dot"]) == view[4:] and abs(a.fields[0][1] - p) < 400, "the film goes on in the new view", (a.m, a.fields[0][1], p))
    a.say("pause"); a.until(lambda a: a.paused(), 2); n = a.gen; a.say("seek 50000"); ok(a.until(lambda a: a.gen != n and a.ahead() > 7800, 5) and a.paused() and a.clock() == 50000, "a jump while it stands: fields, no sound", a.clock())
    time.sleep(0.5); ok(a.ahead() < 8100 and a.paused(), "never more than 8 s", a.ahead()); a.say("seek -5"); ok(a.until(lambda a: a.fields and a.fields[0][1] == 0, 3), "not before the start"); a.say("seek 99999999"); ok(a.until(lambda a: a.fields and a.fields[0][1] > 590000, 3), "not after the end", a.fields[:1])
    old = a; b = Pretend(r.s.sock); ok(old.until(lambda a: a.closed, 3), "a new app replaces the old one"); b.say("list", "nonsense", "play", "seek 5"); ok(b.until(lambda b: b.list, 3), "the new one is served"); time.sleep(0.3); none_left("when the app was replaced")
    r.a = b; r.open(); b.c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)); b.close(); time.sleep(0.5); none_left("when the app vanished"); ok(not old.faults, "no faults", old.faults[:3])
    c = Pretend(r.s.sock, first="hello"); ok(c.until(lambda c: c.closed, 3), "another version is sent away"); r.a = None; r.end()

def part_slow():   # a line that takes 110 KB a second gets a lower rate, one that takes 20 waits
    f = make(at("slow.mp4"), 60, size="640x360")
    r = Run(f, slow=90000); a = r.a; a.open(r.films[0]["id"]); end = time.monotonic() + 45
    while a.until(lambda a: a.m, 5) and a.m["rate"] > 1200 and time.monotonic() < end: time.sleep(2); a.say("state %d 0 %d" % (len(a.fields), a.ahead()))
    rates = [m["rate"] for m in a.ms]; ok(rates[0] == 2400 and 1800 in rates, "a slow line lowers the rate", rates); ok(any("slow" in n for n in a.notes), "and he is told", a.notes)
    r.end()

def part_kinds():
    files = {"f25": dict(rate="25"), "f30": dict(rate="30000/1001"), "f50": dict(rate="50"), "f60": dict(rate="60"), "f12": dict(rate="12"), "silent": dict(sound=False), "portrait": dict(size="360x640"), "bars": dict(size="640x360", vf="scale=640:240,setsar=1,pad=640:360:0:60"), "wide": dict(size="360x288", vf="setsar=64/45")}
    made = [make(at(k + ".mp4"), 3, **v) for k, v in files.items()]
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=6", "-f", "lavfi", "-i", "sine=440:d=2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", at("short sound.mp4")); made.append(at("short sound.mp4"))
    ffmpeg("-i", at("f25.mp4"), "-ss", "0", "-c", "copy", "-output_ts_offset", "100", at("late.ts")); made.append(at("late.ts"))
    ffmpeg("-display_rotation", "90", "-i", at("f25.mp4"), "-c", "copy", at("phone.mp4")); made.append(at("phone.mp4"))
    r = Run(*made); a = r.a
    for i, f in enumerate(r.films):
        a.open(f["id"]); g = a.gen; ok(a.until(lambda a: a.gen != g and not a.paused(), 5), "it runs: " + f["title"], (a.error, r.out[-2:]))
        ok(a.until(lambda a: a.paused() and a.clock() > f["length_ms"] - 200, f["length_ms"] / 1000 + 3), "to its end: " + f["title"], a.clock()); n = f["length_ms"] * 24 / 1000; ok(abs(len(a.fields) - n) <= 3, "all fields: " + f["title"], (len(a.fields), n))
        m = a.m; shape = m["w"] / m["h"]; want = {"portrait": 9 / 16, "phone": 9 / 16, "bars": 640 / 240, "wide": 16 / 9}.get(f["title"], 16 / 9); ok(abs(shape / want - 1) < 0.04, "its shape: " + f["title"], (shape, want, f["bars"]))
        if f["title"] == "silent": ok(not f["sound"] and "mpv" not in kids().values(), "no mpv for a silent film")
    r.end()

def part_texts():
    with open(at("t.srt"), "w") as f: f.write("".join("%d\n00:00:%02d,000 --> 00:00:%02d,500\nLine %d\nsecond\n\n" % (i, i, i + 1, i) for i in range(1, 50)))
    beside = make(at("beside.mp4"), 55); shutil.copy(at("t.srt"), at("beside.srt"))
    ffmpeg("-i", beside, "-i", at("t.srt"), "-i", at("t.srt"), "-map", "0", "-map", "1", "-map", "2", "-c", "copy", "-c:s", "srt", "-metadata:s:s:0", "language=fre", "-metadata:s:s:1", "language=eng", at("inside.mkv"))
    r = Run(beside, at("inside.mkv")); a = r.a; ok(r.films[1]["text"] == 3, "the English track", r.films[1])
    for i in (0, 1):
        r.open(i); ok(a.until(lambda a: a.ahead() > 7000, 8), "ahead"); ok([x[:3] for x in a.subs[:3]] == [(1000, 2000, "Line 1\nsecond"), (2000, 3000, "Line 2\nsecond"), (3000, 4000, "Line 3\nsecond")], "subtitles", a.subs[:3])
        ok(all(when is None or -600 < x - when < 200 for x, _, _, when in a.subs[2:]), "sent with the fields of their time", a.subs)
        n = a.gen; a.say("seek 30500"); a.until(lambda a: a.gen != n and len(a.subs) > 2, 5); ok(a.subs[0][:2] == (30000, 31000), "after a jump: the one that is on", a.subs[:1]); a.say("close"); time.sleep(0.3)
    r.end()

def part_ends():   # the service ends: in good order, and by force
    f = make(at("ends.mp4"), 300, size="640x360")
    for how in (signal.SIGTERM, signal.SIGKILL, signal.SIGINT):
        folder = tempfile.mkdtemp(prefix="av-"); id = video.Films(folder).add(f)["id"]
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "video.py"), folder], stdout=subprocess.DEVNULL, start_new_session=True); end = time.monotonic() + 8
        while not os.path.exists(os.path.join(folder, "video.sock")) and time.monotonic() < end: time.sleep(0.05)
        a = Pretend(os.path.join(folder, "video.sock")); a.open(id); ok(a.until(lambda a: not a.paused()), "runs"); a.say("seek 60000"); a.until(lambda a: not a.paused() and a.clock() > 60000); time.sleep(1.2); had = kids(p.pid); ok(len(had) == 3, "three helpers", had)
        p.send_signal(how); p.wait(10); end = time.monotonic() + 3
        there = lambda: [n for i, n in had.items() if subprocess.run(["ps", "-o", "stat=", "-p", str(i)], capture_output=True, text=True).stdout.strip()[:1] not in ("", "Z")]
        while there() and time.monotonic() < end: time.sleep(0.05)
        ok(not there(), "nothing left after %s" % how.name, there()); ok(a.until(lambda a: a.closed, 3), "the app's line is closed")
        if how != signal.SIGKILL: ok(60000 < video.Films(folder).get(id)["place_ms"] < 64000, "the place is kept after %s" % how.name); ok(not os.path.exists(os.path.join(folder, "video.sock")), "no socket left")
        shutil.rmtree(folder)

def part_trouble():
    for source, say in ((at("nothing.mp4"), "no such file"), (at("junk.mp4"), "not a film"), (at("sound.m4a"), "not a film"), ("http://nowhere.invalid/film", "no network")):
        if "junk" in source: open(source, "wb").write(os.urandom(50000))
        if "sound" in source: ffmpeg("-f", "lavfi", "-i", "sine=d=1", source)
        try: video.Films(at("run")).add(source); ok(False, "an error for " + source)
        except video.Trouble as e: ok(say in str(e), "in plain English", (source, e))
    f = make(at("gone.mp4"), 30); g = make(at("turned to junk.mp4"), 30); r = Run(f, g); a = r.a; os.unlink(f); open(g, "wb").write(os.urandom(5000))
    a.open(r.films[0]["id"]); ok(a.until(lambda a: a.error, 3) and "not on the Mac" in a.error, "the file is gone", a.error); a.error = None
    a.open(r.films[1]["id"]); ok(a.until(lambda a: a.error, 5), "the file is broken", a.error); a.error = None; none_left("after an error")
    a.open("abc"); ok(a.until(lambda a: a.error, 3) and "not in the list" in a.error, "an unknown film", a.error); a.say("play", "pause", "seek 5", "close", "close", "state 1 1 1", "x" * 900, "list"); ok(a.until(lambda a: a.list, 3), "still there"); a.say("y" * 2000); ok(a.until(lambda a: a.closed, 3), "a line without end"); r.end()

def part_net():   # a pretend site: yt-dlp that answers from a file, streams in pieces from a small server that can be cut off
    import http.server, functools
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            if cut.is_set(): self.close_connection = True; return
            super().do_GET()
    cut = threading.Event(); folder = at("site"); os.makedirs(folder); server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder)); threading.Thread(target=server.serve_forever, daemon=True).start()
    src = make(at("site.mp4"), 80, size="320x180", more=("-g", "48")); base = "http://127.0.0.1:%d/" % server.server_port
    for n, args in (("v", ["-an"]), ("a", ["-vn"])): ffmpeg("-i", src, *args, "-c", "copy", "-f", "hls", "-hls_time", "4", "-hls_playlist_type", "vod", os.path.join(folder, n + ".m3u8"))
    info = {"title": "From a site", "duration": 80, "language": "en", "formats": [dict(format_id="1", url=base + "v.m3u8", protocol="m3u8_native", vcodec="avc1", acodec="none", height=180, width=320), dict(format_id="2", url=base + "a.m3u8", protocol="m3u8_native", vcodec="none", acodec=None)], "subtitles": {"de": [], "en": []}, "automatic_captions": {"en": []}}
    json.dump(info, open(at("info.json"), "w")); tool = at("yt-dlp")
    with open(tool, "w") as f: f.write("#!/bin/bash\necho \"$*\" >> %s\n[ -e %s ] && { echo 'ERROR: Failed to resolve x (getaddrinfo)' >&2; exit 1; }\ncase \"$*\" in *--load-info-json*) printf 'WEBVTT\\n\\n00:01.000 --> 00:02.000\\nFrom the site\\n' > text.en.vtt;; *) sleep 0.5; cat %s;; esac\n" % (at("calls"), at("offline"), at("info.json")))
    os.chmod(tool, 0o755); os.environ["ALPINE_YTDLP"] = tool
    r = Run("https://site.test/film"); a = r.a; ok(r.films[0]["title"] == "From a site" and r.films[0]["length_ms"] == 80000, "added", r.films)
    t0 = time.monotonic(); r.open(); ok(time.monotonic() - t0 < 5, "opens soon"); ok(a.until(lambda a: a.subs, 4) and a.subs[0][2] == "From the site", "its subtitles", a.subs); ok("--write-subs" in open(at("calls")).read() and "Getting the film ..." in a.notes and a.notes[-1] == "", "he is told", a.notes)
    n, t0 = a.gen, time.monotonic(); a.say("seek 40000"); ok(a.until(lambda a: a.gen != n and a.fields, 5) and time.monotonic() - t0 < 3, "a jump within 3 s", time.monotonic() - t0); ok(a.until(lambda a: a.ahead() > 5000 and not a.paused(), 5), "runs")
    calls = len(open(at("calls")).readlines()); a.say("close"); time.sleep(0.2); r.open(); ok(len([l for l in open(at("calls")).readlines()[calls:] if "-J" in l]) == 0, "opened again: the streams are still known")
    a.say("close"); time.sleep(0.2); r.s.streams.clear(); a.open(r.films[0]["id"]); time.sleep(0.15); a.say("close"); time.sleep(0.4); none_left("closed while the site was asked")
    r.open(); open(at("offline"), "w").close(); cut.set(); ok(a.until(lambda a: a.error, 30) and "network" in a.error, "the net goes: it tells him", (a.error, r.out[-4:])); none_left("after that"); ok(r.place() > 39000, "the place is kept", r.place())
    r.s.streams.clear(); a.error = None; a.open(r.films[0]["id"]); ok(a.until(lambda a: a.error, 5) and "no network" in a.error, "no net: it tells him", a.error); r.end()

def part_forget():   # the list loses a film; its file or address stays, and a film that plays is closed first
    ok(video.understand("forget abcd-1234") == ("forget", ("abcd-1234",)), "forget line")
    for l in ("forget", "forget a b", "forget ../x", "forget " + "a" * 40): ok(video.understand(l) is None, "odd forget: " + l[:30])
    folder = tempfile.mkdtemp(prefix="av-forget-")
    try:
        keep, gone = make(at("keep.mp4"), 2, sound=False), make(at("gone.mp4"), 2, sound=False)
        before = open(keep, "rb").read(), os.stat(keep).st_mtime_ns
        films = video.Films(os.path.join(folder, "run"))
        a, b = films.add(keep), films.add(gone)
        was = open(gone, "rb").read()
        got = films.remove(b["id"])
        ok(got and got["id"] == b["id"] and films.get(b["id"]) is None and [x["id"] for x in films.all()] == [a["id"]], "remove takes one off the list")
        ok(os.path.isfile(gone) and open(gone, "rb").read() == was, "remove leaves the file alone")
        ok(films.remove("nope") is None and [x["id"] for x in films.all()] == [a["id"]], "unknown id changes nothing")
        ok(open(keep, "rb").read() == before[0] and os.stat(keep).st_mtime_ns == before[1], "the other film is untouched")
        cli = os.path.join(folder, "cli")
        cfilms = video.Films(os.path.join(cli, "run"))
        c = cfilms.add(gone)
        p = subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "video", "remove", c["id"]], env=dict(os.environ, ALPINE_DIR=cli), capture_output=True, text=True, timeout=20)
        ok(p.returncode == 0 and "Removed" in p.stdout and not cfilms.all() and os.path.isfile(gone), "alpine video remove ID", (p.returncode, p.stdout, p.stderr))
        r = Run(make(at("playing.mp4"), 4, sound=False), make(at("other.mp4"), 3, sound=False))
        a = r.a; r.open(0); ok(a.until(lambda a: not a.paused(), 3), "a film plays")
        vid, other = r.films[0]["id"], r.films[1]["id"]; a.list = None
        old = r.s.pics
        a.say("forget " + vid)
        ok(a.until(lambda a: a.list is not None and all(x[0] != vid for x in a.list), 3), "forget while it plays: new list", a.list)
        ok(r.s.film is None and r.s.pics is None and r.s.clock is None and old.ff.poll() is not None and old.dots.poll() is not None, "the film that played was closed first, its helpers gone")
        ok(os.path.isfile(r.films[0]["source"]) and video.Films(os.path.join(r.folder, "run")).get(vid) is None, "its file is still there, off the list")
        r.end(wait=False)
        r = Run(make(at("one.mp4"), 4, sound=False), make(at("two.mp4"), 3, sound=False))
        a = r.a; r.open(0); ok(a.until(lambda a: not a.paused(), 3), "again a film plays")
        t = a.clock(); a.list = None; a.say("forget " + r.films[1]["id"])
        ok(a.until(lambda a: a.list is not None and len(a.list) == 1, 3), "the other film comes off")
        time.sleep(0.4); ok(not a.paused() and a.clock() > t, "the playing film goes on", a.clock() - t)
        pics = r.s.pics; r.end(wait=False); ok(pics and pics.ff.poll() is not None and pics.dots.poll() is not None, "helpers gone after stop")
    finally: shutil.rmtree(folder, ignore_errors=True)

def part_seen():   # a film seen to its end is marked seen in films.json and in the list
    r = Run(make(at("watched.mp4"), 2, sound=False), make(at("unwatched.mp4"), 4, sound=False)); a = r.a
    r.open(0); ok(a.until(lambda a: a.paused() and a.clock() > r.films[0]["length_ms"] - 300, 6), "to its end", a.clock())
    pics = r.s.pics
    ok(a.until(lambda a: r.s.films.get(r.films[0]["id"]).get("seen"), 2), "seen is kept", r.s.films.get(r.films[0]["id"]))
    a.say("close", "list"); a.list = None; ok(a.until(lambda a: a.list, 3), "the list")
    ok(pics and pics.ff.poll() is not None and pics.dots.poll() is not None, "helpers gone after close")
    got = {x[0]: x for x in a.list}
    ok(got[r.films[0]["id"]][3] == str(r.films[0]["length_ms"]), "the list tells seen", a.list)
    ok(got[r.films[1]["id"]][3] == "0" and not r.s.films.get(r.films[1]["id"]).get("seen"), "an unseen film is not seen", a.list)
    p = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import video; video.command(%r)" % (HERE, os.path.join(r.folder, "run"))], capture_output=True, text=True)
    ok("seen" in p.stdout, "alpine video shows seen", p.stdout)
    r.end(wait=False)

def part_repairs():
    # 7 film.c: a failed allocation for blur's buffers must end cleanly, not crash.
    harness = r'''
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int calls, fail_at;
static void *test_malloc(size_t n) { if (++calls == fail_at) return NULL; return malloc(n); }
static void *test_calloc(size_t a, size_t b) { if (++calls == fail_at) return NULL; return calloc(a, b); }
#define malloc test_malloc
#define calloc test_calloc
#define main film_main
#include "film.c"
#undef main
int main(int argc, char **argv) {
    fail_at = argc > 1 ? atoi(argv[1]) : 0;
    char *args[] = {"film", "64", "32", "4", "2400", "0", "40", "2", "blue", "100", "8", "0"};
    return film_main(12, args);
}
'''
    c, exe = at("film_oom.c"), at("film_oom")
    open(c, "w").write(harness)
    r = subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                        "-Wall", "-Wextra", "-Wno-unused-function", "-I", HERE, "-o", exe, c, "-lm"], capture_output=True, text=True, timeout=60)
    ok(r.returncode == 0, "7 film allocation test builds", r.stderr[-300:])
    if r.returncode == 0:
        for fail_at, which in ((8, "t"), (9, "col")):
            r = subprocess.run([exe, str(fail_at)], input=bytes(64 * 32), capture_output=True, timeout=20, env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
            err = r.stderr.decode("utf-8", "replace")
            ok(r.returncode == 1 and "AddressSanitizer" not in err and "runtime error" not in err,
               "7 film.c exits with an error when %s cannot be allocated" % which, (r.returncode, err[-300:]))
        r = subprocess.run([exe, "0"], input=bytes(64 * 32), capture_output=True, timeout=20, env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
        ok(r.returncode == 0 and len(r.stdout) > 20, "7 film.c still makes a picture with memory", (r.returncode, len(r.stdout), r.stderr[-200:]))

    # 12 a slow sound must not block the engine for 0.5 s on every tick.
    class SlowSound:
        def __init__(self): self.limits = []; self.starved = self.dead = self.ended = False
        def ask(self, name, limit=0.5): self.limits.append(limit); time.sleep(limit); return None, 0
        def pause(self, yes): pass
        def seek(self, at): pass
        def stop(self): pass
    clock = video.Clock.__new__(video.Clock)
    clock.log = lambda t: None; clock.base = 1000; clock.since = time.monotonic(); clock.lock = threading.RLock()
    clock.asked = time.monotonic() - 1; clock.moved = time.monotonic(); clock.sound = SlowSound(); clock.heard = True
    class Pics:
        over, n = False, 1
        def done(self): return False
        def until(self): return clock.guess() + 5000
    class Client:
        def say(self, what): pass
    s = video.Service.__new__(video.Service)
    s.film = {"id": "x", "length_ms": 10**9}; s.pics = Pics(); s.clock = clock; s.s = {"net": False}
    s.going = True; s.filling = False; s.client = Client(); now = time.monotonic()
    s.noted = s.told = s.went = now; s.paused_told = False
    t0 = time.monotonic(); s.tick(); took = time.monotonic() - t0
    ok(clock.sound.limits and max(clock.sound.limits) <= 0.1,
       "12 tick polls a slow sound with a short limit", (round(took, 3), clock.sound.limits))
    clock.sound.limits.clear(); clock.pause()
    ok(clock.sound.limits == [0.05], "12 pause asks a slow sound with a short limit", clock.sound.limits)

    # 13 kill must not wait forever for a child that cannot be reaped.
    class Wedged:
        def __init__(self, pid): self.pid, self.seen, self.release = pid, [], threading.Event()
        def poll(self): return None
        def wait(self, timeout=None):
            self.seen.append(timeout)
            if timeout is None:
                self.release.wait(4)
            raise subprocess.TimeoutExpired(self.pid, timeout)
    p, done, errs = Wedged(424242), threading.Event(), []
    saved = video.os.killpg; video.os.killpg = lambda pid, sig: None
    try:
        def run_kill():
            try: video.kill(p)
            except BaseException as e: errs.append(e)
            done.set()
        t = threading.Thread(target=run_kill, daemon=True); t.start(); t.join(1.5)
        ok(done.is_set() and not errs and p.seen and isinstance(p.seen[0], (int, float)) and 0 < p.seen[0] <= 5,
           "13 kill gives up on a child that cannot be reaped", (done.is_set(), p.seen, errs))
        p.release.set(); t.join(1)
    finally:
        video.os.killpg = saved
    child = subprocess.Popen(["sleep", "5"], start_new_session=True); video.kill(child)
    ok(child.poll() is not None, "13 kill still ends an ordinary child", child.poll())

    # 9 if one look fails, the looks already started are still killed and closed.
    class Pipe:
        def __init__(self): self.closed = False
        def close(self): self.closed = True
    class FakeP:
        def __init__(self): self.stdout, self.stderr, self.waited = Pipe(), Pipe(), False
        def poll(self): return 0
        def wait(self, timeout=None): self.waited = True; return 0
    made, calls = [], [0]
    def fake_start(cmd, **kw):
        calls[0] += 1
        if calls[0] == 2: raise video.Trouble("ffmpeg is missing")
        p = FakeP(); made.append(p); return p
    saved_tool, saved_start = video.tool, video.start
    video.tool, video.start = lambda name: "ffmpeg", fake_start
    raised = False
    try:
        try: video.bars({"net": False, "picture": "/x.mp4"}, {"length_ms": 60000, "w": 640, "h": 360, "track": 0})
        except video.Trouble: raised = True
    finally:
        video.tool, video.start = saved_tool, saved_start
    ok(raised and made and made[0].waited and made[0].stdout.closed and made[0].stderr.closed,
       "9 a failed look still kills the processes already started", (raised, len(made), made and (made[0].waited, made[0].stdout.closed)))


def _speed_of_clocks(a, least=2):
    """Film ms per wall second from the last non-paused C messages (the sound's place)."""
    cs = [c for c in a.clocks if not c[1]]
    if len(cs) < least or cs[-1][0] - cs[0][0] < 0.2: return None
    return (cs[-1][2] - cs[0][2]) / (cs[-1][0] - cs[0][0])

def _new_pics(a, old, want=5):
    return a.until(lambda a: a.m and a.m["gen"] != old and not a.paused() and len(a.fields) >= want, 6)

def _speed_end(r):
    """Like Run.end, without `ps` (which this sandbox refuses)."""
    if r.a:
        ok(not r.a.faults, "no faults seen by the pretend app", r.a.faults[:4]); r.a.close()
    r.s.stop(); shutil.rmtree(r.folder, ignore_errors=True)

def part_speed():   # speed X: the film and the sound follow 0.5 .. 2x; the app's clock too
    for x in ("0.5", "0.75", "1", "1.25", "1.5", "2"):
        ok(video.understand("speed " + x) == ("speed", (x,)), "speed line " + x)
    for x in ("speed 0", "speed 0.6", "speed 2.5", "speed 3", "speed 1.0", "speed 2.0", "speed -1", "speed x", "speed "):
        ok(video.understand(x) is None, "odd speed line " + x)

    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=8", "-f", "lavfi", "-i", "sine=440:d=8",
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", at("speed.mp4"))
    r = Run(at("speed.mp4")); a = r.a
    a.say("list"); ok(a.until(lambda a: a.list), "list")
    r.open(0)
    old = a.gen; a.say("speed 2")
    ok(_new_pics(a, old, 6), "speed 2: the fields start again at the same place", (a.error, r.out[-3:]))
    time.sleep(1.3)
    rate = _speed_of_clocks(a)
    ok(rate is not None and 1650 < rate < 2350, "speed 2: the sound place runs twice as fast", rate)
    ok(a.m["rate"] // 100 == 24 and len(a.fields) > 6 and all(x[0] < 4 for x in a.fields), "speed 2: M and fields", a.m)
    dt = [y[1] - x[1] for x, y in zip(a.fields, a.fields[1:]) if y[1] > x[1]][:8]
    ok(len(dt) >= 4 and all(abs(d - 2 * 1e5 / a.m["rate"]) <= 1.1 for d in dt), "speed 2: field times are twice as far apart", (dt, 2 * 1e5 / a.m["rate"]))
    old = a.gen; a.say("speed 0.5")
    ok(_new_pics(a, old, 4), "speed 0.5: fields start again", a.error)
    time.sleep(1.7)
    rate = _speed_of_clocks(a)
    ok(rate is not None and 350 < rate < 680, "speed 0.5: the sound place runs at half speed", rate)
    dt = [y[1] - x[1] for x, y in zip(a.fields, a.fields[1:]) if y[1] > x[1]][:6]
    ok(len(dt) >= 3 and all(abs(d - 0.5 * 1e5 / a.m["rate"]) <= 1.1 for d in dt), "speed 0.5: field times are half as far apart", (dt, 0.5 * 1e5 / a.m["rate"]))
    for f in list(a.faults):
        if f.startswith("F: time"): a.faults.remove(f)   # the pretend app's spacing rule is for 1x
    _speed_end(r)

    # a speed chosen before open reaches the sound at its start
    make(at("speed-short.mp4"), 4)
    r = Run(at("speed-short.mp4")); a = r.a
    a.say("list"); a.until(lambda a: a.list); a.say("speed 2")
    a.open(r.films[0]["id"])
    ok(a.until(lambda a: not a.paused() and a.fields, 4), "speed 2 at open: it runs", (a.error, r.out[-3:]))
    time.sleep(1.1)
    rate = _speed_of_clocks(a)
    ok(rate is not None and 1600 < rate < 2400, "speed 2 at open: the sound place runs twice as fast", rate)
    for f in list(a.faults):
        if f.startswith("F: time"): a.faults.remove(f)
    _speed_end(r)

    # without sound the service's own clock also runs at the chosen speed
    r = Run(make(at("speed-silent.mp4"), 4, sound=False)); a = r.a
    a.say("list"); a.until(lambda a: a.list)
    a.say("speed 2"); a.open(r.films[0]["id"])
    ok(a.until(lambda a: not a.paused() and a.fields, 4), "silent film at speed 2 runs", a.error)
    time.sleep(1.3)
    rate = _speed_of_clocks(a)
    ok(rate is not None and 1600 < rate < 2450, "silent film at speed 2: the service's own clock runs twice as fast", rate)
    for f in list(a.faults):
        if f.startswith("F: time"): a.faults.remove(f)
    _speed_end(r)

PARTS = {k[5:]: v for k, v in list(globals().items()) if k.startswith("part_")}

if __name__ == "__main__":
    args = sys.argv[1:]
    try:
        if args[:1] == ["play"]: play(args[1], float(args[2]) if len(args) > 2 else 1e9)
        elif len(args) == 1:
            t0 = time.monotonic(); video.PAPER = 0; PARTS[args[0]](); print("%s: %s (%.0f s)" % (args[0], "%d FAILED" % bad if bad else "ok", time.monotonic() - t0)); sys.exit(bad > 0)
        else:   # side by side, each in a process of its own
            t0, ps = time.monotonic(), [(n, subprocess.Popen([sys.executable, os.path.abspath(__file__), n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for n in args or PARTS]; worst = 0
            for n, p in ps: out = p.communicate()[0]; print(out, end=""); worst = worst or p.returncode
            print("test_video: %s (%.0f s)" % ("FAILED" if worst else "all ok", time.monotonic() - t0)); sys.exit(worst != 0)
    finally: shutil.rmtree(W, ignore_errors=True)
