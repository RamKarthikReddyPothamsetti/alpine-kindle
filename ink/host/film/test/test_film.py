"""The parts of ink/host/film that need no clock: words, the list, black bars, tracks, addresses (from a small web server on this machine, through the real yt-dlp), and the program itself.
test_film.py FOLDER. Ends with "N checks, M failed"."""
import http.server, json, os, random, re, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); FOLDER = os.path.abspath(sys.argv[1]); os.environ["FILM_STATE"] = FOLDER + "/state"; os.environ["FILM_SILENT"] = "1"; sys.path[:0] = [HERE, os.path.dirname(HERE)]
import film, films, kindle, player, shelf, source, words
from loop import Loop
from system import Trouble
checks = failed = 0


def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print("FAILED: " + what, flush=True)


def test_words():
    a = words.parse("1\r\n00:00:01,000 --> 00:00:02,500 align:start\r\n<i>One</i> &amp; two\r\n{\\an8}three\r\n\r\nrubbish\n\n2\n00:00:09,000 --> 00:00:03,000\nbackwards\n\n00:01.200 --> 01:02.000\nover it\n")
    ok(a == [(1000, 1200, "One & two\nthree"), (1200, 62000, "over it")], "marks, a damaged block, words over others: %r" % a)
    roll = words.parse("WEBVTT\n\n00:00.000 --> 00:02.000\na b\n\n00:02.000 --> 00:04.000\na b\nc d\n\n00:04.000 --> 00:06.000\nc d\ne f\n"); ok([t for _, _, t in roll] == ["a b", "c d", "e f"], "words that roll are not said twice: %r" % roll)
    ok(len(words.parse("00:00.000 --> 00:02.000\n" + "\u00e4\u00f6 " * 400)[0][2].encode()) <= words.MOST, "very long ones are cut between letters")
    for b in (b"", b"\0\1\2", "\u00fc".encode("cp1252")): open(FOLDER + "/w.srt", "wb").write(b); words.parse(words.read(FOLDER + "/w.srt"))
    r = random.Random(4); text = open(FOLDER + "/films/words.srt").read()
    for _ in range(300): words.parse("".join(c for c in text if r.random() > .05))
    ok(True, "nonsense")

def test_shelf():
    d = FOLDER + "/shelf"; subprocess.run(["rm", "-rf", d]); s = shelf.Shelf(d); f = {"source": "/a/b.mp4", "title": "B", "length": 100000, "w": 640, "h": 360, "shape": 1.7, "picture": 0}
    a = s.put(dict(f)); s.note(a["id"], place=5000); b = s.put({**f, "source": "/a/c.mp4", "title": "C"}); c = s.put({**f, "title": "B again"})
    ok(c["id"] == a["id"] and c["place"] == 5000 and [x["title"] for x in s.all()] == ["B again", "C"], "a film that comes again keeps its number and place, and lies on top"); ok(shelf.begins_at({**f, "place": 95000}) == 0 and shelf.begins_at({**f, "place": 80000}) == 80000, "almost at the end: from the beginning")
    ok(s.remove(b["id"])["title"] == "C" and len(s.all()) == 1 and not s.remove("nothing"), "removed")
    def many(n): t = shelf.Shelf(d); [t.note(a["id"], **{"n%d" % n: i}) for i in range(30)]
    ts = [threading.Thread(target=many, args=(n,)) for n in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]; ok(all(s.all()[0]["n%d" % n] == 29 for n in range(4)), "several write at once: nothing is lost")
    open(s.path, "w").write("[{"); s.put(dict(f)); ok(len(s.all()) == 1 and any("unreadable" in n for n in os.listdir(d)), "a broken list is laid aside, not written over")
    open(s.path, "w").write(json.dumps([{"id": 5}, 7, None, {**f, "id": "x"}])); ok([x["id"] for x in s.all()] == ["x"], "what makes no sense is left out")

def test_bars():
    b = source.real_bars; ok(b([(0, 88, 1280, 632)] * 8, 1280, 720) == [1280, 544, 0, 88], "bars above and below"); ok(b([(160, 0, 1120, 720)] * 5 + [(400, 300, 700, 500)] * 3, 1280, 720) == [960, 720, 160, 0], "at the sides, with some dark places")
    ok(b([(0, 0, 1280, 720)] * 8, 1280, 720) is None and b([(300, 200, 900, 500)] * 8, 1280, 720) is None and b([(0, 88, 1280, 632)], 1280, 720) is None, "none, a drawing on black, one place alone")
    ok(b([(0, 0, 1280, 540)] * 8, 1280, 720) is None and b([(0, i * 11, 1280, 720 - i * 11) for i in range(8)], 1280, 720) is None, "dark below only, another box each time")

def test_tracks():
    v = {"index": 0, "codec_type": "video", "width": 720, "height": 576, "sample_aspect_ratio": "64:45"}; sound = lambda i, d=0: {"index": i, "codec_type": "audio", "disposition": {"default": d}}; sub = lambda i, c, l="", f=0: {"index": i, "codec_type": "subtitle", "codec_name": c, "tags": {"language": l}, "disposition": {"forced": f}}
    u = source.understand; f = u({"streams": [v, sound(1), sound(2, 1), sub(3, "subrip", "de"), sub(4, "subrip", "eng", 1), sub(5, "subrip", "eng")]}); ok((f["sound"], f["texts"], f["drawn"], f["length"]) == (2, 5, None, 0) and abs(f["shape"] - 16 / 9) < .01, "the usual sound, whole English words, dots that are not square: %r" % f)
    ok(u({"streams": [v, sub(1, "dvd_subtitle", "fr"), sub(2, "dvd_subtitle", "eng")]})["drawn"] == 2 and u({"streams": [v, sub(1, "hdmv_pgs_subtitle", "fr"), sub(2, "hdmv_pgs_subtitle", "de")]})["drawn"] is None, "words as pictures only if he can read them")
    ok(u({"streams": [{**v, "side_data_list": [{"rotation": -90}]}]})["w"] == 576, "marked as turned"); ok(u({"streams": [{**v, "index": 1, "disposition": {"attached_pic": 1}}, {**v, "index": 2}]})["picture"] == 2, "a cover is no film")
    r = random.Random(1)
    for _ in range(4000):
        w, h = r.randint(16, 5000), r.randint(16, 5000); wide, high, t = r.randint(64, 1448), r.randint(64, 1448), r.random() < .5; (gw, gh), chain = source.place({"w": w, "h": h, "shape": w / h}, wide, high, t); hw, hh = (gh, gw) if t else (gw, gh)
        if gw % 16 or gh % 2 or gw < 16 or gh < 16 or (hw > wide and wide >= 16) or (hh > high and high >= 16): ok(False, "a place of %d x %d for %d x %d: %d x %d" % (wide, high, w, h, gw, gh)); break
    else: ok(True, "")

class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address, daemon_threads, breaks, asked = True, True, 0, 0
    def handle_error(self, *a): pass                  # ffmpeg closes when it has enough
class Handler(http.server.BaseHTTPRequestHandler):
    """Files with ranges, as a site gives them; it breaks off after `breaks` bytes, as often as it is told to."""
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_HEAD(self): self.do_GET(True)
    def do_GET(self, head=False):
        self.server.asked += 1; path = FOLDER + "/films" + self.path.split("?")[0]
        if not os.path.isfile(path): self.send_error(404); return
        d = open(path, "rb").read(); m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or ""); a, b = (int(m[1]), int(m[2]) + 1 if m[2] else len(d)) if m else (0, len(d)); part = d[a:b]
        self.send_response(206 if m else 200); self.send_header("Content-Type", "video/mp4"); self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(len(part)))
        if m: self.send_header("Content-Range", "bytes %d-%d/%d" % (a, a + len(part) - 1, len(d)))
        self.end_headers()
        if head: return
        try:
            if self.server.breaks and a + len(part) > self.server.breaks: self.wfile.write(part[:max(0, self.server.breaks - a)]); self.close_connection = True
            else: self.wfile.write(part)
        except OSError: pass

def test_address():
    server = Server(("127.0.0.1", 0), Handler); threading.Thread(target=server.serve_forever, daemon=True).start(); at = "http://127.0.0.1:%d/" % server.server_address[1]; s = shelf.Shelf(FOLDER + "/net")
    def opens(name):
        loop, got = Loop(), []; film.Opening(loop, s, {"source": at + name}, lambda f, stream: got.append((f, stream))).begin(); end = time.monotonic() + 40
        while not got and time.monotonic() < end: loop.turn()
        return got[0] if got else (Trouble("nothing came"), None)
    t = time.monotonic(); f, stream = opens("speed-24.mp4"); ok(isinstance(f, dict) and f["length"] == 6000 and stream["picture"].startswith(at), "a film at an address: %s" % f)
    print("  %.1f s until an address on this machine is known (yt-dlp, ffprobe, bars)" % (time.monotonic() - t))
    if isinstance(f, dict):
        loop = Loop(); k = kindle.Kindle(loop); p = player.Player(loop, f, stream, player.Place(1040, 780, 0, 4, 20, 8000, 1), 0, k.send, lambda: None); k.player = p; end = time.monotonic() + 9
        while not p.ended and time.monotonic() < end: loop.turn()
        ok(p.ended and k.shown > 100 and k.dry < 100, "it plays to its end over http: %d shown" % k.shown); p.close(); k.closed = True
        f, stream = opens("whole.mkv"); server.breaks = os.path.getsize(FOLDER + "/films/whole.mkv") // 2; loop = Loop(); k = kindle.Kindle(loop); p = player.Player(loop, f, stream, player.Place(1040, 780, 0, 4, 20, 8000, 1), 0, k.send, lambda: None); k.player = p; end = time.monotonic() + 30
        while not p.failed and not p.ended and time.monotonic() < end: loop.turn()
        ok(p.failed and p.failed.endswith(".") and k.shown > 20, "a site that breaks off is noticed: %s" % (p.failed or ("ended" if p.ended else "nothing"))); p.close(); k.closed = True; server.breaks = 0
    for name in ("nothing.mp4", "words.srt"): f, _ = opens(name); ok(isinstance(f, Trouble) and str(f).endswith("."), "%s: %s" % (name, f))
    server.shutdown()
    for text, says in (("ERROR: [x] Private video. Sign in", "sign in"), ("Unable to download webpage: <urlopen error [Errno 8] nodename nor servname", "network"), ("Unsupported URL: http", "no film"), ("Video unavailable", "not there")): ok(says in source._why(text), text)

def test_program():
    env = {**os.environ, "FILM_STATE": FOLDER + "/program", "LINE_STATE": FOLDER + "/noline"}; subprocess.run(["rm", "-rf", FOLDER + "/program"]); run = lambda *a: subprocess.run([os.path.dirname(HERE) + "/film", *a], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    a = run("add", FOLDER + "/films/speed-24.mp4"); ok(a.returncode == 0 and a.stdout == b"Added: speed-24\n", str(a)); l = run("list").stdout.decode(); ok("speed-24" in l and "new" in l, l); ok(run("remove", l.split()[0]).returncode == 0 and not run("list").stdout, "remove")
    for what in ("nowhere.mp4", FOLDER + "/films/words.srt", FOLDER + "/films/damage-empty.mp4"): a = run("add", what); ok(a.returncode and a.stdout.strip().endswith(b".") and b"Trace" not in a.stdout, str(a))
    p = subprocess.Popen([os.path.dirname(HERE) + "/film", "serve"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT); time.sleep(1.5); ok(b"already" in run("serve").stdout, "only one runs at a time"); p.terminate(); code, said = p.wait(20), p.stdout.read(); ok(code == 0 and not said, "without a line it waits, and ends when told to: %s %s" % (code, said[-300:]))

def test_drawn_words():
    """Subtitles that are pictures. ffmpeg cannot make such a track from nothing, so only the command is looked at: no real film of this kind has been tried."""
    s, f = source, {"w": 640, "h": 360, "picture": 0, "drawn": 3, "shape": 1}; a = s.pictures(s.file_stream("/x"), f, "scale=1:1", 5000, 20, 1); ok("[0:0][0:3]overlay" in a[a.index("-filter_complex") + 1] and "-ss" in a, "the words are laid over the picture")


if __name__ == "__main__":
    films.make(FOLDER + "/films")
    for n, f in list(globals().items()):
        if n.startswith("test_"): f()
    print("%d checks, %d failed" % (checks, failed)); sys.exit(failed > 0)
