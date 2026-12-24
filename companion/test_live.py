#!/usr/bin/env python3
"""Tests of live.py and live.js with a real Chrome and a pretend app (apps/SPEC-live.md section 5). Written by the author of the code. No Kindle, no net (every
request is answered here), no sound to be heard (--mute-audio), throw-away profiles.   test_live.py [NAME ...]: all parts side by side, or these."""
import base64, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ALPINE_SIZE", "2")
import browser, live, video
os.environ["ALPINE_CAPTIONS"] = "none"   # no test asks YouTube for captions

WIDE = 1448, 1072                                          # the view with Rotate on
W, H, BAR = 1072, 1344, 40                                 # the view, and the rows of the Kindle's bar above it
FLAGS = ["--mute-audio", "--use-mock-keychain", "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking", "--disable-component-update", *live.FLAGS]
TMP = tempfile.mkdtemp(prefix="alpine-live-")

bad = 0
def ok(what, text, more=""):
    global bad
    if not what: bad += 1
    print("%s %s%s" % ("  ok    " if what else "  FAILED", text, "   " + str(more) if more != "" else ""), flush=True)
    return what
def until(test, limit=10.0):
    end = time.monotonic() + limit
    while True:
        try: value = test()
        except (browser.ChromeError, browser.ChromeDead): value = None
        if value or time.monotonic() > end: return value
        time.sleep(0.01)


# ---- films that say which picture one sees: 12 blocks at the top are the picture's number; a flash and a beep at every full second ----
BLOCKS = 12
def frame(n, fps, w, h, board=False):
    block, band = w // BLOCKS, h // 5
    bits = b"".join((b"\xff" if n >> (BLOCKS - 1 - i) & 1 else b"\x00") * block for i in range(BLOCKS)); bits += b"\x00" * (w - len(bits))
    if board: rest = b"\x0c" * (w * (h - band))
    elif n % fps < fps // 10: rest = b"\xff" * (w * (h - band))
    else:
        at = n * 5 % (w - 60); rest = (bytes(60 + x * 90 // w for x in range(at)) + b"\x10" * 60 + bytes(60 + x * 90 // w for x in range(at + 60, w))) * (h - band)
    return bits * band + rest
def film(name, seconds=12, fps=30, w=636, h=360, sound=True, board=None, more=()):
    path = os.path.join(TMP, name)
    if os.path.exists(path): return path
    snd = ["-f", "lavfi", "-i", "aevalsrc=0.5*sin(2*PI*1000*t)*lt(mod(t\\,1)\\,0.1):d=%d:s=48000" % seconds] if sound else []
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "pipe:0", *snd, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-g", str(fps), "-pix_fmt", "yuv420p",
                          *(["-c:a", "aac", "-b:a", "128k"] if sound else []), *more, path + ".part.mp4"], stdin=subprocess.PIPE)
    for n in range(seconds * fps): p.stdin.write(frame(n, fps, w, h, board and board(n / fps)))
    p.stdin.close(); p.wait(); os.replace(path + ".part.mp4", path)
    return path
def number(dots, w, h, fields=4):
    """Which picture is it? Read from the middle of the blocks of one field."""
    if fields == 4: w, h = w // 2, h // 2
    row, n = h // 10, 0
    line = dots[row * w // 8:(row + 1) * w // 8]
    for i in range(BLOCKS):
        a = int((i + .3) * w / BLOCKS) // 8; b = int((i + .7) * w / BLOCKS) // 8
        black = sum(x.bit_count() for x in line[a:b]); n = n * 2 + (black * 2 < (b - a) * 8)
    return n


# ---- the pretend app ----
class Pretend:
    """Takes messages, checks them against the contract, keeps a clock, and notes how early each picture is."""
    def __init__(self, sock, rate=21, fields=4, slow=0, deep=False, first="live 1", lies=False):
        self.lies = lies
        self.c = socket.socket(socket.AF_UNIX); self.c.settimeout(60); self.c.connect(sock)
        self.rate, self.fields, self.slow, self.box, self.m, self.gen, self.pics, self.clocks, self.gens, self.faults, self.closed = rate, fields, slow, None, None, None, [], [], [], [], False
        self.cond, self.early, self.shown, self.left, self.mute = threading.Condition(), 9999, 0, 0, False
        self.say(first)
        if deep:                                           # an ssh in between, which takes 2 MB that the Kindle has not got yet
            ours, its = socket.socketpair(); ours.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192); real, self.c, pipe = self.c, ours, __import__("queue").Queue(2 << 20 >> 14)
            def take():
                while (b := real.recv(16384)): pipe.put(b)
                pipe.put(b"")
            def give():
                while (b := pipe.get()): its.sendall(b)
                its.shutdown(socket.SHUT_WR)
            def back():
                while (b := its.recv(4096)): real.sendall(b)
            for t in (take, give, back): threading.Thread(target=t, daemon=True).start()
        threading.Thread(target=self.read, daemon=True).start(); threading.Thread(target=self.talk, daemon=True).start()
    def say(self, *lines):
        try: self.c.sendall("".join(l + "\n" for l in lines).encode())
        except OSError: pass
    def talk(self):
        while not self.closed:
            time.sleep(.5)
            if self.box and not self.mute: early, self.early = self.early, 9999; self.say("state %d %d %d" % (self.shown, self.left, early))
    def live(self, box):   # what Web's own line says
        if self.lies and box[2]: box = (WIDE[1] - box[1] - box[3], box[0] - BAR, box[3], box[2])   # its view lies on its side, without the bar: the glass's own places
        with self.cond: self.box = box if box[2] else None; self.m = None
        if self.box and not self.mute: self.say("view %d %d %d %d 0 1 %d %d" % (box[0], box[1] + BAR, box[2], box[3], self.rate, self.fields))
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
                kind, n = struct.unpack("<cI", self.get(5)); b = self.get(n)
                with self.cond: self.take(kind, b, time.time()); self.cond.notify_all()
        except (OSError, EOFError): pass
        with self.cond: self.closed = True; self.cond.notify_all()
    def take(self, kind, b, now):
        if kind == b"M":
            gen, fields, dot, turned, x, y, w, h, rate, flags, length = struct.unpack("<BBBBHHHHHHI", b[:20])
            if gen == self.gen: self.wrong("M: GEN did not count up")
            self.gen, self.pics, self.clocks, self.order = gen, [], [], -1
            self.m = m = dict(gen=gen, x=x, y=y, w=w, h=h, rate=rate, flags=flags, length=length, at=now); self.gens.append(m)
            if fields != self.fields or not 700 <= rate <= 100 * self.rate or turned or dot != 1 or x % 8 or w % 16 or h % 2 or not w or not h: self.wrong("M: odd %r" % m)
            if self.box and not (self.box[0] <= x and x + w <= self.box[0] + self.box[2] and self.box[1] + BAR <= y and y + h <= self.box[1] + BAR + self.box[3]): self.wrong("M: outside the box %r %r" % (self.box, m))
        elif kind == b"F":
            gen, field, code, ms = struct.unpack("<BBHI", b[:8])
            if not self.m: return                          # still under way when the box went
            if gen != self.gen or code: return self.wrong("F: gen %d code %d" % (gen, code))
            if field != (self.order + 1) % self.fields: self.wrong("F: field %d after %d" % (field, self.order))
            self.order = field
            if len(b) - 8 != self.m["w"] * self.m["h"] // 8 // self.fields: return self.wrong("F: %d bytes" % len(b))
            if self.pics and ms <= self.pics[-1][1]: self.wrong("F: %d after %d" % (ms, self.pics[-1][1]))
            early = ms - 60 - self.clock(now) if self.clocks else 9999
            if self.clocks and not self.clocks[-1][1]: self.early = min(self.early, int(early)); self.left += early < -60; self.shown += early >= -60
            self.pics.append((now, ms, number(b[8:], self.m["w"], self.m["h"], self.fields), early, b[8:]))
            if len(self.pics) > 400: del self.pics[:100]
        elif kind == b"C":
            gen, paused, zero, place = struct.unpack("<BBHI", b)
            if not self.m: return
            if gen != self.gen: return self.wrong("C of GEN %d after M of %s" % (gen, self.gen))
            self.clocks.append((now, paused, place))
        else: self.wrong("unknown message %r" % kind)
    def clock(self, now=None):
        if not self.clocks: return 0
        t, paused, place = self.clocks[-1]
        return place + (0 if paused else ((now or time.time()) - t) * 1000)
    def until(self, what, limit=10):
        with self.cond: return self.cond.wait_for(lambda: what(self), limit)
    def close(self):
        try: self.c.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.c.close()


# ---- a page with live.py in it, as browser.py will have it (JOIN.md) ----
VIEW = "<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
PAGES = {}
def answer(p):
    url = p["request"]["url"]; got = PAGES.get(url.split("?")[0])
    kind, body, more = got if isinstance(got, tuple) else ("text/html", got or "<p>nothing", {})
    code = 200 if got else 404
    if kind == "video/mp4":
        with open(body, "rb") as f: body = f.read()
        m = re.match(r"bytes=(\d+)-(\d*)", next((v for k, v in p["request"]["headers"].items() if k.lower() == "range"), ""))
        if m: a, b = int(m[1]), min(int(m[2] or len(body) - 1), len(body) - 1); more, body, code = {**more, "Content-Range": "bytes %d-%d/%d" % (a, b, len(body)), "Accept-Ranges": "bytes"}, body[a:b + 1], 206
    return "Fetch.fulfillRequest", {"requestId": p["requestId"], "responseCode": code, "responseHeaders": [{"name": k, "value": v} for k, v in {"Content-Type": kind, **more}.items()], "body": base64.b64encode(body if isinstance(body, bytes) else body.encode()).decode()}

class Mac:
    """live.py, its page, and what the service does between them: it passes the box on to the app."""
    def __init__(self, app=True, flags=FLAGS, answer=answer, view=(W, H), **more):
        self.dir = tempfile.mkdtemp(prefix="p-", dir=TMP); self.log, self.boxes, self.said, self.app, self.t0 = [], [], [], None, time.time()
        self.li = live.Live(self.dir, self.tell, self.said.append, lambda t: self.log.append("%.2f %s" % (time.time() - self.t0, t))); self.li.start()
        self.page = browser.Page(os.path.join(self.dir, "profile"), *view, flags=flags, answer=answer, live=self.li)
        self.page.inline = True
        self.li.open(self.page)
        if app: self.join(**more)
    def join(self, **more): self.app = Pretend(self.li.sock, **more); self.li.here(True); time.sleep(.05); return self.app
    def tell(self, box):
        self.boxes.append((time.time(), box))
        if self.app: self.app.live(box)
    @property
    def box(self): return self.li.box
    def js(self, e, session="page"): until(lambda: not self.page.leaving, 5); return self.page.js(e, session)
    def go(self, url):
        self.page.open(url); return until(lambda: self.page.status()["url"].startswith(url) and not self.page.loading)
    def tap(self, css):
        x, y = self.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x + r.width / 2 - visualViewport.offsetLeft, r.y + r.height / 2 - visualViewport.offsetTop]; })()" % css)
        self.press(x, y)
    def press(self, x, y):
        for kind in ("mousePressed", "mouseReleased"): self.page.chrome.call("Input.dispatchMouseEvent", {"type": kind, "button": "left", "clickCount": 1, "x": x, "y": y})
    def end(self):
        self.li.stop(); self.page.stop()
        if self.app: self.app.close()
        left = [l for l in subprocess.run(["ps", "-axo", "ppid=,command="], capture_output=True, text=True).stdout.splitlines() if int(l.split()[0]) == os.getpid() and "film-" in l]
        ok(not left, "no film program is left", left or "")
        if self.app: ok(not self.app.faults, "nothing against the contract", self.app.faults[:4] or "")
        if bad or os.environ.get("LOG"): print("   " + "\n   ".join(self.log[-60:]))


def player(src, style="width:536px;height:302px", tag="", id="v"): return "<video id=%s %s style='display:block;%s' playsinline %s></video>" % (id, src and "src='%s'" % src, style, tag)
def blob(name, id="v"): return "<script>fetch('/%s').then(r => r.blob()).then(b => { document.getElementById('%s').src = URL.createObjectURL(b); document.title = 'ready'; })</script>" % (name, id)
def words(n): return "".join("<p style='font:20px/1.4 Georgia'>Line %d of the page. %s</p>" % (i, "word " * (i * 7 % 23)) for i in range(n))
def site(name, html, *films):
    PAGES["https://%s/" % name] = VIEW + html
    for f in films: PAGES["https://%s/%s" % (name, os.path.basename(f))] = ("video/mp4", f, {})
    return "https://%s/" % name
def plays(a): return a.m and len(a.pics) > 3 and len(a.clocks) > 1
def starts(mac, what="document.querySelector('#v').play()", limit=10):
    until(lambda: mac.js("document.title") == "ready"); t = time.time(); mac.js(what + ", 1"); got = mac.app.until(plays, limit); return got and mac.app.pics[0][0] - t

def rates(pics): return (len(pics) - 1) / (pics[-1][0] - pics[0][0]) if len(pics) > 2 else 0


# ---- the parts ----
def part_rate():   # a film in a page comes as 21 fields a second, evenly, in order, on time
    f = film("a.mp4", 20); url = site("rate.test", "<body style='margin:0'>" + player("") + blob("a.mp4") + words(40), f)
    mac = Mac(); mac.go(url); wait = starts(mac); a = mac.app
    ok(wait and wait < 1, "the first picture after play()", "%.0f ms" % (wait * 1000) if wait else "none")
    ok(mac.box == (0, 0, 1072, 604), "the box is the video's place", mac.box)
    time.sleep(2); t0, c0 = time.time(), os.times(); time.sleep(8); c1 = os.times()
    with a.cond: pics, clocks = [p for p in a.pics if p[0] > t0], list(a.clocks)
    if not ok(len(pics) > 20, "pictures come", len(pics)): return mac.end()
    r = rates(pics); gaps = sorted(b[0] - x[0] for x, b in zip(pics, pics[1:])); steps = [b[1] - x[1] for x, b in zip(pics, pics[1:])]
    ok(20 < r < 22, "fields a second", "%.1f; gaps: median %.0f, 95 %% %.0f, most %.0f ms" % (r, gaps[len(gaps) // 2] * 1e3, gaps[int(len(gaps) * .95)] * 1e3, gaps[-1] * 1e3))
    ok(sum(s in (47, 48) for s in steps) > .95 * len(steps), "their times are evenly spaced", "%d of %d" % (sum(s in (47, 48) for s in steps), len(steps)))
    off = [p[1] - p[2] * 1000 / 30 for p in pics]
    ok(max(map(abs, off)) < 25, "each shows the moment that it names", "off by %.0f to %.0f ms" % (min(off), max(off)))
    early = sorted(p[3] for p in pics); ok(early[len(early) // 50] > 0, "they come before their turn", "least %.0f, median %.0f ms; the lag is %d ms" % (early[0], early[len(early) // 2], mac.li.lag.b))
    ok(len(clocks) > 14, "clock messages", len(clocks)); print("   the Mac's half: %.0f %% of one core, without film.c" % (100 * sum(b - x for x, b in zip(c0[:2], c1[:2])) / 8))
    mac.end()

EAR = """(async () => {   // notes when each beep leaves the page for the loudspeaker, by the Mac's clock
  const ctx = alpineLive.ctx(), code = `registerProcessor('ear', class extends AudioWorkletProcessor { constructor() { super(); this.q = 1e9; }
    process([i]) { const a = i[0] || []; for (let n = 0; n < a.length; n++) if (Math.abs(a[n]) > .05) { if (this.q > 9600) this.port.postMessage(currentTime + n / sampleRate); this.q = 0; } else this.q++; return true; } })`;
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], { type: 'text/javascript' })));
  const ear = new AudioWorkletNode(ctx, 'ear'); alpineLive.sound().out.connect(ear); globalThis.beeps = [];
  ear.port.onmessage = e => { const o = ctx.getOutputTimestamp(); beeps.push(Date.now() - performance.now() + o.performanceTime + (e.data - o.contextTime) * 1000); };
  globalThis.ready = true; })()"""
def sync(mac, seconds):
    """How much later (ms) than its picture's turn on the Kindle each beep is heard. The beeps are at full seconds of the film."""
    a = mac.app; mac.js("globalThis.beeps = []"); t0 = time.time(); time.sleep(seconds); beeps = mac.js("beeps")
    with a.cond: clocks = [c for c in a.clocks if not c[1]]
    out = []
    for b in beeps:
        t, _, place = min(clocks, key=lambda c: abs(c[0] * 1000 - b)); at = place + b - t * 1000   # where the Kindle is when it is heard
        out.append(at - round(at / 1000) * 1000)
    return out
def part_sound():   # the sound is heard when the Kindle shows its picture; also after the lag has changed, after a pause, and when the page has it in its own hands
    f = film("s.mp4", 40); url = site("sound.test", "<body style='margin:0'>" + player("") + blob("s.mp4"), f)
    mac = Mac(); mac.go(url); ok(starts(mac), "it plays"); a = mac.app
    ok(until(lambda: mac.js("!!alpineLive.sound()")), "its sound goes through the delay"); mac.js(EAR + ", 1"); until(lambda: mac.js("globalThis.ready")); time.sleep(1)
    got = sync(mac, 6); ok(len(got) >= 5 and max(map(abs, got)) < 60, "sound and picture together", "%s ms; the Mac's own way to the loudspeaker: %.0f ms" % (" ".join("%.0f" % g for g in got), 1e3 * mac.js("alpineLive.ctx().outputLatency")))
    mac.li.lag.to(400); mac.li.ask("late(400)"); time.sleep(3.5); got = sync(mac, 4)
    ok(len(got) >= 3 and max(map(abs, got)) < 60, "also with a lag of 400 ms", " ".join("%.0f" % g for g in got))
    mac.js("document.querySelector('#v').pause()"); ok(until(lambda: mac.box == live.NONE, 2), "a pause: nothing moves"); time.sleep(1.5)
    ok(until(lambda: mac.js("alpineLive.ctx().state") == "suspended", 2), "the loudspeaker is let go")
    mac.js("document.querySelector('#v').play(), 1"); ok(a.until(plays, 3), "on again"); time.sleep(1); got = sync(mac, 4)
    ok(len(got) >= 3 and max(map(abs, got)) < 60, "together after a pause", " ".join("%.0f" % g for g in got))
    mac.end()

CONTROLS = """<div id=box style='position:relative;width:536px;height:302px'>%s<div id=bar style='position:absolute;inset:0;opacity:0;pointer-events:none;background:rgba(0,0,0,.5)'>
  <button id=pp style='position:absolute;left:218px;top:100px;width:100px;height:100px'>play</button><button id=ff style='position:absolute;left:400px;top:120px;width:60px;height:60px'>+5</button></div></div>
  <script>let t; const bar = document.getElementById('bar'), b = document.getElementById('box'), v = document.getElementById('v');   // as players do: the first tap only shows the buttons, 2 s without a tap hide them
  const show = () => { bar.style.opacity = 1; bar.style.pointerEvents = 'auto'; clearTimeout(t); t = setTimeout(() => { bar.style.opacity = 0; bar.style.pointerEvents = 'none'; }, 2000); };
  b.addEventListener('click', show); document.getElementById('pp').onclick = () => v.paused ? v.play() : v.pause(); document.getElementById('ff').onclick = () => v.currentTime += 5;</script>"""
def running(a, after=0): return plays(a) and a.m["at"] > after and not a.clocks[-1][1]
def fits(a, slack=34): a.until(lambda a: len(a.pics) > 8, 3); return len(a.pics) > 6 and all(abs(p[1] - p[2] * 1000 / 30) < slack for p in a.pics[4:])   # the first picture fills four fields
def part_controls():   # pause, on, seek, the page's own buttons that come and go, the end
    f = film("c.mp4", 24); url = site("controls.test", "<body style='margin:0'>" + CONTROLS % player("") + blob("c.mp4") + words(30), f)
    mac = Mac(); mac.go(url); until(lambda: mac.js("document.title") == "ready"); a = mac.app; none = lambda: mac.box == live.NONE
    t = time.time(); mac.tap("#v"); time.sleep(.2); mac.tap("#pp"); ok(a.until(running, 3), "he taps the page's play: the picture moves at once, under the buttons too", "%.0f ms" % ((time.time() - t - .2) * 1e3))
    time.sleep(2.5); t = time.time(); mac.tap("#v"); ok(until(none, 1), "a tap on the moving picture: the page and its buttons are seen", "after %.0f ms" % ((time.time() - t) * 1e3)); ok(not mac.js("document.querySelector('#v').paused"), "the sound goes on")
    ok(a.until(lambda a: running(a, t), 5), "the buttons are gone: it moves again", "after %.1f s" % (time.time() - t)); ok(1.9 < time.time() - t < 3.2, "not before they are gone")
    mac.tap("#v"); until(none, 1); time.sleep(.3); gen, at, t = a.gen, mac.js("document.querySelector('#v').currentTime"), time.time(); mac.tap("#ff"); ok(a.until(lambda a: running(a, t), 5), "5 s on by the page's button"); time.sleep(.5)
    ok(a.gen != gen and a.pics[0][1] / 1000 > at + 4.5 and fits(a), "a new number, and the pictures of the new place", (round(at, 1), a.pics[0][1], [p[2] for p in a.pics[:3]]))
    gen, t = a.gen, time.time(); mac.js("document.querySelector('#v').currentTime = 2"); ok(a.until(lambda a: running(a, t) and a.gen != gen, 4), "back, without any tap", "%.0f ms" % ((time.time() - t) * 1e3)); time.sleep(.7); ok(fits(a) and a.pics[0][1] < 3000, "the pictures fit", (a.pics[0][1], a.pics[0][2]))
    mac.tap("#v"); time.sleep(.2); mac.tap("#pp"); ok(until(none, 1) and until(lambda: mac.js("document.querySelector('#v').paused"), 1), "pause: nothing moves"); n, b = len(a.pics), len(mac.boxes); time.sleep(3); ok(none() and len(mac.boxes) == b, "and it stays so")
    t = time.time(); mac.tap("#v"); time.sleep(.2); mac.tap("#pp"); ok(a.until(lambda a: running(a, t), 2), "on"); mac.js("document.querySelector('#v').currentTime = 22.5"); ok(until(lambda: mac.js("document.querySelector('#v').ended"), 4) and until(none, 1), "the end: nothing moves"); mac.end()

def part_place():   # the box after a scroll, a zoom with two fingers, the other letter size; more than half gone; a bar that stands still; another size
    f = film("p.mp4", 60); url = site("place.test", "<body style='margin:0'><div id=hd style='position:fixed;top:0;left:0;right:0;height:40px;background:#fff;z-index:5'>bar</div><p style='height:200px'>above</p><div style='padding:0 18px'>" + player("", "width:500px;height:282px") + "</div>" + blob("p.mp4") + words(60), f)
    mac = Mac(); mac.go(url); ok(starts(mac), "it plays"); a = mac.app
    def right(text, limit=3):
        """Is the box where the video is on the page, and the film in it whole and in place?"""
        def want(): x, y, w, h = mac.js("(r => [r.x, r.y, r.width, r.height].map((n, i) => (n - [visualViewport.offsetLeft, visualViewport.offsetTop, 0, 0][i]) * visualViewport.scale * %s))(document.querySelector('#v').getBoundingClientRect())" % mac.page.zoom); return x, max(y, mac.top), min(W, x + w), min(H, y + h)
        def there(): b, v = mac.box, want(); return b[2] and -8 <= b[0] - v[0] <= 1 and -2 <= b[1] - v[1] <= 2 and -1 <= b[0] + b[2] - v[2] <= 23 or b[0] + b[2] == W and abs(b[1] + b[3] - v[3]) <= 3
        t = time.time(); got = until(lambda: there() and a.m and a.until(plays, 1), limit); ok(got, text, "%s, %.0f ms" % (mac.box, (time.time() - t) * 1e3) if got else (mac.box, want())); return got
    mac.top = 0; right("where it begins"); time.sleep(.5); ok(fits(a), "the film is whole", [(p[1], round(p[2] * 1000 / 30)) for p in a.pics if abs(p[1] - p[2] * 1000 / 30) > 33][:12] or "")
    t = time.time(); mac.page.scroll(500, 1200, 300); ok(until(lambda: mac.box == live.NONE, 1), "the page scrolls: nothing moves", "after %.0f ms" % ((time.time() - t) * 1e3)); right("then it moves at its new place")
    time.sleep(.5); ok(fits(a), "with the whole picture in it")
    mac.page.scroll(500, 1200, 120); time.sleep(.1); mac.top = 80; right("partly under a bar that stands still: not over the bar")
    n = len(mac.boxes); mac.page.scroll(500, 1200, 400); time.sleep(1.2); ok(mac.box == live.NONE, "more than half is gone: nothing moves", mac.box); ok(not mac.js("document.querySelector('#v').paused"), "the sound goes on")
    mac.page.scroll(500, 1200, -820); mac.top = 0; right("back"); mac.page.pinch(536, 700, 1500, 0, 0); right("larger with two fingers", 4); mac.page.whole(); right("and as before", 4)
    mac.page.set_zoom(2.5); right("the other letter size", 4); mac.page.set_zoom(2.0); mac.js("document.querySelector('#v').style.cssText = 'display:block;width:300px;height:169px'"); right("another size")
    mac.js("document.querySelector('#v').style.cssText = 'display:block;width:500px;height:500px;object-fit:cover'"); time.sleep(1); ok(mac.box == (32, 464, 1008, 880), "cut to a square by the page", mac.box)
    mac.js("document.querySelector('#v').style.cssText = 'display:block;width:500px;height:500px'"); time.sleep(1); ok(560 < mac.box[3] < 570, "black edges of the player stay the page's", mac.box); time.sleep(.5); ok(fits(a), "with the whole picture")
    mac.js("document.body.insertAdjacentHTML('beforeend', '<div id=sheet style=\"position:fixed;inset:30% 0 0 0;background:#eee\">cookies?</div>')"); ok(until(lambda: mac.box == live.NONE, 3), "a sheet over it: nothing moves")
    mac.js("document.querySelector('#sheet').remove()"); ok(until(lambda: mac.box != live.NONE, 3), "gone: it moves again"); mac.end()

def part_two():   # two videos on a page, drawings that play round and round, sounds without a picture
    f, g = film("t.mp4", 30), film("u.mp4", 30, w=480, h=270); url = site("two.test", "<body style='margin:0'>" + player("/t.mp4", id="v") + player("/u.mp4", "width:400px;height:225px", id="w") + player("/u.mp4", "width:60px;height:34px", "loop autoplay", id="l") + "<audio id=s src=/u.mp4></audio>"
        "<div id=h></div><script>const r = document.getElementById('h').attachShadow({ mode: 'open' }); r.innerHTML = `<video id=d src=/u.mp4 style='width:300px;height:169px'></video>`; globalThis.a = new Audio('/u.mp4'); document.title = 'ready'</script>", f, g)
    mac = Mac(); mac.go(url); a = mac.app; time.sleep(.5)
    q = lambda e: mac.js("document.querySelector('%s').%s" % tuple(e.split(" ", 1)))
    ok(q("#l muted") and not q("#l paused") and mac.box == live.NONE, "a drawing plays, silent, and is not the one he watches"); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(running, 4) and mac.box[:2] == (0, 0), "the first", mac.box)
    mac.js("document.querySelector('#w').play(), document.querySelector('#s').play(), 1"); time.sleep(.6); ok(q("#w muted") and q("#s muted") and not q("#v muted") and mac.box[:2] == (0, 0), "another one and a sound begin by themselves: both silent, the first stays")
    e = mac.page.chrome.call("Runtime.evaluate", {"expression": "a.play().then(() => a.muted)", "awaitPromise": True, "returnByValue": True})["result"].get("value"); ok(e is True, "a sound that is nowhere on the page is silent too", e)
    mac.js("document.querySelector('#w').pause()"); x, y = mac.js("(r => [r.x + 50, r.y + 50])(document.querySelector('#w').getBoundingClientRect())"); t = time.time(); mac.press(x, y); mac.js("document.querySelector('#w').play(), 1")
    ok(a.until(lambda a: running(a, t), 4) and mac.box[1] == 604 and not q("#w muted") and q("#v muted"), "he starts the second: it moves and is heard, the first is silent", (mac.box, q("#w muted"), q("#v muted")))
    mac.js("document.querySelector('#w').pause(), document.querySelector('#v').pause()"); until(lambda: mac.box == live.NONE); time.sleep(1.2); t = time.time(); mac.js("document.querySelector('#h').shadowRoot.querySelector('#d').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "one inside a shadow root", mac.box)
    mac.js("document.querySelector('#h').remove()"); ok(until(lambda: mac.box == live.NONE, 2), "the page takes it away: nothing moves"); mac.end()

def part_frame():   # a video in a frame of another site, in a frame in that frame, in one of the same site; the page around it scrolls
    f = film("f.mp4", 30); play = player("/f.mp4", "width:320px;height:180px", "", "v"); site("inner.test", "<body style='margin:10px'>" + play, f); site("middle.test", "<body style='margin:0'><iframe id=j src='https://inner.test/' style='border:5px solid;width:400px;height:260px;margin:20px'></iframe>")
    url = site("outer.test", "<body style='margin:0'><p style='height:100px;margin:0'>above</p><iframe id=i src='https://inner.test/' style='border:3px solid;padding:4px;width:460px;height:260px'></iframe><iframe id=m src='https://middle.test/' style='border:0;width:500px;height:330px'></iframe><iframe id=o src='/own' style='border:2px solid;width:420px;height:240px'></iframe>" + words(40), f)
    PAGES["https://outer.test/own"] = VIEW + "<body style='margin:0'>" + play; mac = Mac(); mac.go(url); a = mac.app; time.sleep(1)
    ctx = lambda n: [k for k, v in mac.li.worlds.items() if v in [x for x in mac.page.frames.values()]] ; play = "document.querySelector('#v').play(), 1"; off = lambda x, y: (mac.box[0] - x * 2, mac.box[1] - y * 2)
    def start(key): t = time.time(); mac.page.chrome.call("Runtime.evaluate", {"expression": play, "contextId": key[1]}, key[0]); return a.until(lambda a: running(a, t), 5)
    def stop(key): mac.page.chrome.call("Runtime.evaluate", {"expression": "document.querySelector('#v').pause()", "contextId": key[1]}, key[0]); until(lambda: mac.box == live.NONE); time.sleep(.2)
    has = []
    for key in list(mac.li.worlds):
        if mac.page.chrome.call("Runtime.evaluate", {"expression": "!!document.querySelector('#v') && [location.host, innerWidth]", "contextId": key[1], "returnByValue": True}, key[0])["result"].get("value"): has.append((mac.page.chrome.call("Runtime.evaluate", {"expression": "innerWidth", "contextId": key[1], "returnByValue": True}, key[0])["result"]["value"], key))
    has = dict(has); ok(sorted(has) == [400, 420, 460], "three frames with a video", (sorted(has), len({k[0] for k in has.values()})))
    top = lambda i: mac.js("(r => [r.x, r.y])(document.querySelector('%s').getBoundingClientRect())" % i)
    x, y = top("#i"); ok(start(has[460]), "in a frame of another site"); ok(max(map(abs, off(x + 17, y + 17))) <= 8, "at its place", (mac.box, (x, y))); time.sleep(.4); ok(fits(a), "whole")
    t = time.time(); mac.page.scroll(500, 1200, 60); ok(a.until(lambda a: running(a, t + .1), 4) and max(map(abs, off(x + 17, y + 17 - 30))) <= 8, "the page scrolls: the box goes along", mac.box); stop(has[460])
    x, y = top("#m"); ok(start(has[400]), "in a frame in a frame", mac.li.log and ""); ok(max(map(abs, off(x + 35, y + 35))) <= 8, "at its place", (mac.box, (x, y))); stop(has[400])
    mac.page.scroll(500, 1200, 1000); time.sleep(.5); x, y = top("#o"); ok(start(has[420]), "in a frame of the same site"); ok(max(map(abs, off(x + 2, y + 2))) <= 8, "at its place", (mac.box, (x, y))); mac.end()

def part_refused():   # a protected film; one that is only dark; a player that has its sound in its own hands
    f = film("r.mp4", 30); dark = os.path.join(TMP, "dark.mp4"); video.subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=20", "-f", "lavfi", "-i", "sine=440:d=20", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", dark], check=True)
    dusk = os.path.join(TMP, "dusk.mp4"); video.subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=3", "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=20", "-filter_complex", "[0][1]concat", "-c:v", "libx264", "-pix_fmt", "yuv420p", dusk], check=True)
    site("keys.test", "<body style='margin:0'>" + player("/dark.mp4") + "<script>navigator.requestMediaKeySystemAccess('org.w3.clearkey', [{ initDataTypes: ['keyids'], videoCapabilities: [{ contentType: 'video/mp4; codecs=\"avc1.42c01e\"' }] }]).then(a => a.createMediaKeys()).then(k => document.getElementById('v').setMediaKeys(k)).then(() => document.title = 'ready')</script>", dark)
    site("dusk.test", "<body style='margin:0'>" + player("/dusk.mp4") + "<script>navigator.requestMediaKeySystemAccess('org.w3.clearkey', [{ initDataTypes: ['keyids'], videoCapabilities: [{ contentType: 'video/mp4; codecs=\"avc1.42c01e\"' }] }]).then(a => a.createMediaKeys()).then(k => document.getElementById('v').setMediaKeys(k)).then(() => document.title = 'ready')</script>", dusk)
    site("hands.test", "<body style='margin:0'>" + player("/r.mp4") + "<button id=b onclick=\"const c = new AudioContext(), s = c.createMediaElementSource(v); s.connect(c.destination); document.title = 'ready'\">x</button>", f); site("night.test", "<body style='margin:0'>" + player("/dark.mp4"), dark)
    mac = Mac(); a = mac.app
    mac.said.clear(); mac.go("https://keys.test/"); until(lambda: mac.js("document.title") == "ready"); mac.js("document.querySelector('#v').dispatchEvent(new Event('encrypted')), document.querySelector('#v').play(), 1"); ok(until(lambda: mac.said, 5), "an encrypted one, black for 2 s: he is told", mac.said); time.sleep(.5); ok(mac.js("document.querySelector('#v').paused"), "and it waits")
    mac.said.clear(); mac.go("https://dusk.test/"); until(lambda: mac.js("document.title") == "ready"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4) and until(lambda: mac.li.cast, 3), "one that is not, but whose player has keys: photographs, for Chrome gives the page nothing")
    ok(a.until(lambda a: a.m["at"] > t + .5 and running(a, t), 3) and until(lambda: sum(x.bit_count() for x in a.pics[-1][4]) < len(a.pics[-1][4]) * 7, 1), "with its picture"); time.sleep(4); ok(not mac.said and not mac.js("document.querySelector('#v').paused"), "it plays on through a long dark scene", mac.said)
    mac.said.clear(); mac.go("https://night.test/"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "a film that is only dark"); time.sleep(2.5); ok(not mac.said and a.until(lambda a: running(a, t), 1), "plays", mac.said)
    mac.go("https://hands.test/"); mac.tap("#b"); ok(until(lambda: mac.js("document.title") == "ready"), "a player with its sound in its own hands"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "plays"); time.sleep(1)
    ok(mac.li.eyes[mac.li.eye]["sound"] == "own" and mac.li.lag.b <= live.OWN, "its sound stays there, and the lag is short", mac.li.lag.b); time.sleep(6); ok(60 <= mac.li.lag.b < live.OWN, "as short as it goes", (mac.li.lag.b, "%.0f" % min(p[3] for p in a.pics[-60:]))); mac.end()

def part_far():   # the film's file is another site's, and the page may not read its pictures: they come from photographs of the page
    f = film("r.mp4", 30); other = site("elsewhere.test", "", f); url = site("far.test", "<body style='margin:0'><p style='height:60px;margin:0'>above</p>" + player(other + "r.mp4") + words(40), f)
    mac = Mac(); a = mac.app; mac.go(url); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "a video of another site plays", "%.0f ms" % ((time.time() - t) * 1e3)); ok(not mac.said, "nothing is refused", mac.said or "")
    time.sleep(2); t0 = time.time(); time.sleep(6); pics = [p for p in a.pics if p[0] > t0]; r = rates(pics); off = sorted(p[1] - p[2] * 1000 / 30 for p in pics)
    ok(r > 18, "fields a second", "%.1f" % r); ok(max(map(abs, off[len(off) // 20:-len(off) // 20])) < 60, "each shows the moment that it names", "off by %.0f to %.0f ms, the middle one %.0f" % (off[0], off[-1], off[len(off) // 2]))
    ok(mac.page.watching or not mac.log or not any("Error" in l for l in mac.log), "no fault in the log", [l for l in mac.log if "Error" in l][:2] or "")
    t = time.time(); mac.page.scroll(500, 1200, 80); ok(until(lambda: mac.box[1] == 40, 3) and a.until(lambda a: running(a, t + .1), 5), "the page scrolls: it goes along", mac.box); time.sleep(.6); off = [p[1] - p[2] * 1000 / 30 for p in a.pics[-8:]]; ok(max(map(abs, off)) < 90, "and its pictures are cut at the new place", ["%.0f" % o for o in off])
    mac.li.toggle(); ok(until(lambda: mac.js("document.querySelector('#v').paused"), 2) and until(lambda: mac.li.cast is None, 2), "it stops, and nobody photographs any more"); t = time.time(); mac.li.toggle(); ok(a.until(lambda a: running(a, t), 4), "and it goes on"); mac.end()

def part_tap():   # a film that began by itself without its sound, on any site: the first tap gives the sound, the next one stops it
    f = film("t.mp4", 70); site("tap.test", "<body style='margin:0'>" + player("/t.mp4", tag="muted") + words(9), f); mac = Mac(); a = mac.app; v = lambda e: mac.js("(v => (%s))(document.querySelector('#v'))" % e)
    mac.go("https://tap.test/"); t = time.time(); v("v.play(), 1"); ok(a.until(lambda a: running(a, t), 4) and v("v.muted"), "it plays, silent"); time.sleep(.5)
    mac.li.toggle(); ok(until(lambda: not v("v.muted"), 1) and not v("v.paused"), "the first tap: its sound, and it plays on"); mac.li.toggle(); ok(until(lambda: v("v.paused"), 1) and not v("v.muted"), "the second: it stops")
    mac.li.toggle(); ok(until(lambda: not v("v.paused"), 1), "the third: it goes on"); v("v.muted = true, 1"); time.sleep(.3); mac.li.toggle(); ok(until(lambda: v("v.paused"), 1) and v("v.muted"), "silenced by him: a tap stops it and does not make it loud"); mac.end()

def part_paper():   # what is drawn on black comes as black ink on white from its first picture on; a cut to a real scene and back is a quick fade (his, 21 Dec 2026)
    f, g = film("board.mp4", 14, board=lambda t: True), film("mixed.mp4", 16, board=lambda t: t < 3 or 6 <= t < 9)
    for n, x in (("board", f), ("mixed", g)): site(n + ".test", "<body style='margin:0'>" + player("/%s.mp4" % n), x)
    mac = Mac(); a = mac.app; go = lambda n: (mac.go("https://%s.test/" % n), mac.js("document.querySelector('#v').play(), 1"))
    black = lambda p: sum(x.bit_count() for x in p[4]) / (len(p[4]) * 8)
    t = time.time(); go("board"); ok(a.until(lambda a: running(a, t), 4), "a board"); n = len(a.gens); time.sleep(4); mine = [black(p) for p in a.pics if p[0] > t and p[1] > 450]   # number 0 is nothing but black, then the fade
    ok(mine and max(mine) < .3, "white paper from its first picture on", mine and "%.2f" % max(mine)); ok(len(a.gens) == n, "and it never begins anew for that")
    t = time.time(); go("mixed"); ok(a.until(lambda a: running(a, t) and a.pics[-1][1] > 8500, 16), "boards and scenes in turn"); mine = [(p[1], black(p)) for p in a.pics if p[0] > t]
    part = lambda x, y: [b for ms, b in mine if x <= ms < y and not (3000 <= ms < 6000 and ms % 1000 < 250)]   # a scene begins each second with a white flash
    ok(max(part(450, 2900) + part(6350, 8500)) < .3, "the boards are paper", "%.2f" % max(part(450, 2900) + part(6350, 8500))); ok(min(part(3300, 5900)) > .3, "the scene is as filmed", "%.2f" % min(part(3300, 5900)))
    ok(max(part(6330, 6600)) < .3 and max(part(6050, 6120)) > .3, "in a fade of a quarter of a second", ["%.2f" % b for b in part(6000, 6500)]); mac.end()

def part_voice():   # YouTube begins silent, with a button for the sound that the moving picture covers: it is pressed once; what he mutes later stays so
    f = film("y.mp4", 30)
    html = "<body style='margin:0'><div class=html5-video-player style='position:relative'>" + player("/y.mp4").replace("id=v", "id=v muted controls") + "<button class=ytp-unmute style='position:absolute;left:0;top:0;width:90px;height:40px' onclick='document.body.title+=1;v.muted=false;this.remove()'>Tap to unmute</button></div>"
    site("www.youtube.com", html, f); PAGES["https://www.youtube.com/watch"] = VIEW + html; site("other.test", html, f); mac = Mac(); a = mac.app; get = lambda: mac.js("[document.querySelector('#v').muted, document.body.title].join()")
    t = time.time(); mac.go("https://www.youtube.com/watch"); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "it runs"); ok(until(lambda: get() == "false,1", 2), "the sound is on, by one press", get())
    mac.js("document.querySelector('#v').muted = true, 1"); time.sleep(1.5); ok(get() == "true,1", "he mutes it: it stays so", get())
    PAGES["https://www.youtube.com/shorts/abc"] = VIEW + html.replace("id=v muted controls", "id=v muted loop controls").replace("position:absolute;", "position:absolute;display:none;"); PAGES["https://other.test/shorts/abc"] = PAGES["https://www.youtube.com/shorts/abc"]
    t = time.time(); mac.go("https://www.youtube.com/shorts/abc"); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "a Short runs, though it repeats"); ok(until(lambda: get() == "false,1", 2), "with its sound, by one press", get())
    t = time.time(); mac.go("https://other.test/shorts/abc"); mac.js("document.querySelector('#v').play(), 1"); ok(not a.until(lambda a: running(a, t), 2), "a silent one that repeats elsewhere is a drawing as before")
    t = time.time(); mac.go("https://other.test/"); mac.js("document.querySelector('#v').play(), 1"); time.sleep(1.5); ok(get() == "true,", "another site's silent video is left alone", get()); mac.end()

def part_below():   # captions: under the film in full screen on an upright screen; none while an advertisement plays
    f = film("w.mp4", 60)
    html = "<body style='margin:0;background:#fff'><div id=box class=html5-video-player style='background:#fff;display:flex;align-items:center;height:302px'>" + player("/w.mp4", "width:100%;height:auto") + "</div><button id=full style='font:40px Georgia' onclick='box.requestFullscreen()'>full</button>"
    PAGES["https://m.youtube.com/watch"] = VIEW + html; site("m.youtube.com", html, f); mac = Mac(); a = mac.app
    mac.go("https://m.youtube.com/watch?v=aaaaaaaaaaa"); mac.li.words["aaaaaaaaaaa"] = [[0, 60000, "said in the film"]]
    line = "(d => d ? [d.textContent, Math.round(d.getBoundingClientRect().top), Math.round(document.querySelector('#v').getBoundingClientRect().bottom), getComputedStyle(d).color] : null)([...document.querySelectorAll('#box > div')].at(-1))"
    mac.js("document.querySelector('#v').play(), 1"); ok(a.until(running, 4), "it runs"); mac.js("alpineLive.words('aaaaaaaaaaa', [[0, 60000, 'said in the film']]), 1"); time.sleep(.5); ok(mac.js(line) is None, "in the page the words are in the picture")
    mac.tap("#full"); ok(until(lambda: mac.js(line), 4), "in full screen they are a line of the page"); until(lambda: mac.js(line)[1] >= mac.js(line)[2] + 10, 2); got = mac.js(line); ok(got and got[0] == "said in the film" and got[1] >= got[2] + 10 and got[3] == "rgb(0, 0, 0)", "under the film, black on white", got)
    mac.js("document.querySelector('#box').classList.add('ad-showing'), 1"); ok(until(lambda: mac.js(line)[0] == "", 3), "an advertisement has none", mac.js(line))
    mac.js("document.querySelector('#box').classList.remove('ad-showing'), 1"); ok(until(lambda: mac.js(line)[0] != "", 3), "the film has them again"); mac.js("document.exitFullscreen(), 1"); ok(until(lambda: mac.js(line) is None, 3), "out of full screen the line is gone"); mac.end()

def part_side():   # Rotate is on: a film in full screen lies on its side, its top at the right edge of the glass; and upright again
    f = film("w.mp4", 60); html = "<body style='margin:0;background:#fff'><div id=box style='background:#fff;display:flex;align-items:center;height:302px'>" + player("/w.mp4", "width:100%;height:auto") + "</div><button id=full style='font:40px Georgia' onclick='box.requestFullscreen()'>full</button><div id=corner></div>"
    url = site("side.test", html, f); mac = Mac(); a = mac.app; mac.go(url); mac.page.turned = True
    mac.js("document.querySelector('#v').play(), 1"); ok(a.until(running, 4), "it runs"); mac.page.look(); ok(not mac.page.side and mac.box[2] > mac.box[3], "in its page it stays upright", mac.box)
    t = time.time(); mac.tap("#full"); ok(until(lambda: mac.js("!!document.fullscreenElement"), 3), "full screen"); until(lambda: mac.page.look() and mac.page.side, 3)
    ok(mac.page.side and mac.js("[innerWidth, innerHeight]") == [H // 2, W // 2], "the page is as wide as the glass is high", mac.js("[innerWidth, innerHeight]"))
    ok(a.until(lambda a: running(a, t) and a.m["h"] > a.m["w"] and len(a.pics) > 24, 6), "the film stands on its side", (mac.box, a.m)); ok(mac.box[3] == H and abs(mac.box[0] * 2 + mac.box[2] - W) < 34, "over the whole length, in the middle", mac.box)
    def turned(p):   # the number of its picture, read the way he holds the Kindle: the top of the film is the right edge of the glass
        w, h, n = a.m["w"] // 2, a.m["h"] // 2, 0
        for i in range(BLOCKS):
            x, rows = w - 1 - w // 10, range(int((i + .3) * h / BLOCKS), int((i + .7) * h / BLOCKS)); n = n * 2 + (sum(p[4][(y * w + x) // 8] >> (7 - (y * w + x) % 8) & 1 for y in rows) * 2 < len(rows))
        return n
    with a.cond: off = [abs(p[1] - turned(p) * 1000 / 30) for p in a.pics[8:]]
    ok(off and max(off) < 60, "the right pictures, the right way round, on time", [round(x) for x in off[:12]]); w = a.m["w"]; print("  sideways %d x %d dots, %.1f fields a second, %d too late" % (w, a.m["h"], len(a.pics) / max(.1, a.pics[-1][0] - a.pics[0][0]), a.left))
    mac.js("document.querySelector('#corner').style.cssText = '', (d => { d.style.cssText = 'position:absolute;left:0;top:0;width:60px;height:30px;background:#000'; document.fullscreenElement.append(d); })(document.createElement('div')), 1")
    got = until(mac.page.look, 3); at = lambda x, y: got["bits"][(y * W + x) // 8] >> (7 - x % 8) & 1; ok(got and at(W - 20, 40) and not at(W - 100, 40) and not at(20, 40) and not at(W - 20, 300), "what lies at the page's top left lies at the glass's top right")
    mac.js("(b => { b.id = 'hit'; b.style.cssText = 'position:absolute;left:200px;top:10px;width:80px;height:40px'; b.onclick = () => { document.title = 'hit'; }; document.fullscreenElement.append(b); })(document.createElement('button')), 1")
    mac.page.tap(W - 1 - 60, 480); ok(until(lambda: mac.js("document.title") == "hit", 2), "a finger there hits what he sees there"); t = time.time()
    mac.page.turned = False; until(lambda: mac.page.look() and not mac.page.side, 3); ok(a.until(lambda a: running(a, t) and a.m["w"] > a.m["h"], 5) and mac.js("innerWidth") == W // 2, "Rotate off: upright, still full screen", mac.box)
    mac.page.turned = True; until(lambda: mac.page.look() and mac.page.side, 3); mac.js("document.exitFullscreen(), 1"); until(lambda: mac.page.look() and not mac.page.side, 3); ok(not mac.page.side and mac.js("innerWidth") == W // 2, "out of full screen: upright")
    mac.js("globalThis.asked = 0, addEventListener('resize', () => asked++), 1"); mac.tap("#full"); time.sleep(1.2); n = mac.js("asked"); mac.js("document.exitFullscreen(), 1"); time.sleep(1.2); ok(mac.js("asked") >= n + 3, "the page's player is asked to measure itself again", (n, mac.js("asked"))); mac.end()

def part_wide():   # Rotate is on: every page lies on its side, laid out for that, and so does a film in it, without being in full screen; its box is told in the page's places
    f = film("wide.mp4", 60); url = site("wide.test", "<body style='margin:0;background:#fff'><div style='height:41px'></div>" + player("/wide.mp4", "margin-left:37px;width:500px;height:281px") + "<button id=full onclick='v.requestFullscreen()'>full</button>", f)
    mac = Mac(view=WIDE, lies=True); a = mac.app; mac.go(url); mac.page.turned = True; ok(mac.js("[innerWidth, innerHeight, screen.orientation.type]") == [724, 536, "landscape-primary"], "the page is laid out for the wide view", mac.js("[innerWidth, innerHeight, screen.orientation.type]"))
    def turned(p):   # as in part_side
        w, h, n = a.m["w"] // 2, a.m["h"] // 2, 0
        for i in range(BLOCKS):
            x, rows = w - 1 - w // 10, range(int((i + .3) * h / BLOCKS), int((i + .7) * h / BLOCKS)); n = n * 2 + (sum(p[4][(y * w + x) // 8] >> (7 - (y * w + x) % 8) & 1 for y in rows) * 2 < len(rows))
        return n
    def right(text):
        with a.cond: off = [abs(p[1] - turned(p) * 1000 / 30) for p in a.pics[8:]]
        ok(len(off) > 10 and max(off) < 60, text, "%d pictures, at most %.0f ms off" % (len(off), max(off, default=0)))
    t = time.time(); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t) and len(a.pics) > 24, 6), "it runs in its page", (mac.box, a.m)); x, y, w, h = mac.box; mac.page.look()
    ok(not mac.page.side and 78 - 8 < x <= 78 and x + w >= 78 + 990 and w <= 993 + 15 and not (x % 8 or w % 8) and 82 - 16 < y <= 82 and y + h >= 82 + 562 and h <= 562 + 24, "its box is where it is in the page, a few dots larger for the steps of its places", mac.box); right("the right pictures, turned for the glass, on time")
    t = time.time(); mac.tap("#full"); ok(until(lambda: mac.js("!!document.fullscreenElement"), 3), "full screen"); ok(a.until(lambda a: running(a, t) and a.m["h"] == WIDE[0] and len(a.pics) > 24, 6) and mac.page.look() and not mac.page.side, "over the whole width, and the page is not turned a second time", (mac.box, a.m)); right("there, too")
    y = mac.js("document.exitFullscreen(), document.body.insertAdjacentHTML('beforeend', [...Array(80)].map((_, i) => `<p id=p${i}>line ${i}</p>`).join('')), document.querySelector('#p40').scrollIntoView(), 1"); time.sleep(.5)
    first = lambda: mac.js("[...document.querySelectorAll('p')].findIndex(p => p.getBoundingClientRect().top > innerHeight / 6 - 20)"); was = first(); mac.page.refit(W, H, 2.0); time.sleep(.3); ok(mac.js("innerWidth") < 560 and abs(first() - was) < 3, "Rotate off: upright, at the same place of the page", (was, first(), mac.js("innerWidth"))); mac.end()

def part_sides():   # a menu at the side that stands still while the page goes on; one that still goes along, a button that floats over the words, and a list with something beside it
    text = "<div style='padding:0 20px'>" + "words and more words of the page, " * 1500 + "</div>"; menu = lambda css, h="100%": "<nav style='%s;width:80px;height:%s;background:#eee'>menu</nav>" % (css, h)
    pages = {"left": menu("position:fixed;left:0;top:0") + "<div style='margin-left:80px'>" + text + "</div>", "right": menu("position:fixed;right:0;top:0") + "<div style='margin-right:80px'>" + text + "</div>",
             "sticky": "<div style='display:flex'>" + menu("position:sticky;top:0;flex:none", "100vh") + "<div>" + text + "</div></div>", "goes": "<div style='display:flex'>" + menu("flex:none", "100vh") + "<div>" + text + "</div></div>",
             "button": menu("position:fixed;left:0;top:300px", "80px") + text, "over": menu("position:fixed;left:0;top:0;pointer-events:none;opacity:.3", "60%") + text,
             "list": "<div style='display:flex;height:100vh'><div style='width:70px'>beside</div><div style='flex:1;overflow-y:auto'>" + text + "</div></div>"}
    want = {"left": (80, 0), "right": (0, 80), "sticky": (80, 0), "goes": (0, 0), "button": (0, 0), "over": (0, 0), "list": (70, 0)}; mac = Mac(app=False)
    for name, body in pages.items():
        mac.go(site("sides-%s.test" % name, "<body style='margin:0'>" + body)); got = mac.page.look(); z = mac.page.zoom if hasattr(mac.page, "zoom") else 2
        still = tuple(got["still"]) if got else None; ok(still and all(abs(still[i + 2] - want[name][i] * z) <= 1 for i in (0, 1)), name, still)
    mac.end()

def part_floats():   # of what stands still only what is drawn stands still: a see-through holder with a round button and a bar that has grown small, a bar of glass, dark glass with white words, words without any ground
    text = "words and more words of the page, " * 1500; hold = lambda css, inner: "<div id=h style='position:fixed;left:0;right:0;bottom:0;height:120px;%s'>%s</div>" % (css, inner)
    icon = "<svg width=30 height=30 style='position:absolute;left:%dpx;top:20px;%s'><rect width=30 height=30 /></svg>"; glass = "<div id=g style='position:absolute;inset:0;%s'>Home and more</div>"
    pages = {"small": hold("", "<div style='position:absolute;left:0;top:30px;width:60px;height:60px;background:rgba(255,255,255,.2)'>" + icon % (10, "") + icon % (90, "") + icon % (140, "opacity:0") + "</div><div style='position:absolute;right:10px;top:0;width:56px;height:56px;border-radius:50%;background:#000'></div>"),
             "glass": hold("", glass % "background:rgba(255,255,255,.2);backdrop-filter:blur(9px)"), "dark": hold("", glass % "background:rgba(0,0,0,.6);color:#fff"), "words": hold("", "Home and more words"),
             "signs": hold("", "<nav style='position:absolute;left:10px;right:10px;top:40px;height:64px'>" + "".join(icon % (x, "") for x in (30, 130, 330, 430)) + "</nav><b style='position:absolute;right:20px;top:0;width:30px;height:30px;background:#000'></b>")}
    want = {"small": (0, 3), "glass": (120, 0), "dark": (120, 0), "words": (120, 0), "signs": (0, 2)}; mac = Mac(app=False)
    for name, body in pages.items():
        mac.go(site("floats-%s.test" % name, "<body style='margin:0;background:#fff'>" + text + body)); got = mac.page.look(); z = mac.page.zoom
        ok(got and abs(got["still"][1] - want[name][0] * z) <= 1 and len(got["floats"]) == want[name][1], name, got and (got["still"], got["floats"]))
    ground = lambda: mac.js("getComputedStyle(document.querySelector('#g')).backgroundColor"); mac.go("https://floats-glass.test/"); mac.page.look(); ok(ground() == "rgb(255, 255, 255)", "glass becomes paper", ground())
    mac.go("https://floats-dark.test/"); mac.page.look(); ok(ground() == "rgb(0, 0, 0)", "white words keep their dark ground", ground())
    mac.end()

def part_middle():   # a site whose player begins at the top, with words under it, as on X: in full screen the film stands in the middle all the same, and what lay under it still does; one that is there already is left alone
    f = film("mid.mp4", 30); card = "<div id=%s style='background:#000;color:#fff'><div class=in><div style='width:100%%'>" + player("/mid.mp4", "width:100%%;height:auto", id="%s") + "</div><p class=under>words under it</p></div></div>"
    url = site("mid.test", "<body style='margin:0'><div style='width:400px;margin-left:60px'>" + card % ("low", "v") + "</div>", f); mac = Mac(); a = mac.app; mac.go(url)
    mac.js("document.querySelector('#v').play(), 1"); a.until(running, 4); box = lambda: mac.js("(r => [r.x, r.y, r.width, r.height, innerWidth, innerHeight, document.querySelector('.under').getBoundingClientRect().y])(document.querySelector('#v').getBoundingClientRect())"); was = box()
    mac.page.chrome.call("Runtime.evaluate", {"expression": "low.requestFullscreen()", "userGesture": True}, "page"); until(lambda: mac.js("!!document.fullscreenElement"), 3); time.sleep(1.2); x, y, w, h, W1, H1, under = box()
    ok(abs(x + w / 2 - W1 / 2) < 2 and abs(y + h / 2 - H1 / 2) < 2 and abs(w - W1) < 2, "in the middle, over the whole width", [round(n) for n in (x, y, w, h, W1, H1)]); ok(0 <= under - y - h < 60, "the words stay under it", round(under - y - h))
    mac.js("document.exitFullscreen(), 1"); time.sleep(1.2); ok(all(abs(p - q) < 1 for p, q in zip(was, box())), "afterwards it is where it was", (was, box()))
    mac.js("low.style.cssText += ';display:flex;flex-direction:column;justify-content:center', document.querySelector('.under').remove(), 1"); mac.page.chrome.call("Runtime.evaluate", {"expression": "low.requestFullscreen()", "userGesture": True}, "page"); time.sleep(1.5); ok(mac.js("!document.querySelector('.in').style.translate"), "one that stands in the middle is left alone"); mac.end()

def part_film():   # his fingers on a film: jumps, speed, pause, our own controls over its lower edge, the play head
    f = film("w.mp4", 60); html = "<body style='margin:0;background:#fff'><div id=box style='background:#fff;display:flex;align-items:center;height:302px'>" + player("/w.mp4", "width:100%;height:auto") + "</div><button id=full style='font:40px Georgia' onclick='box.requestFullscreen()'>full</button>" + words(30)
    mac = Mac(); a = mac.app; mac.go(site("film.test", html, f)); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(running, 4), "it runs"); whole = mac.box
    v = lambda what: mac.js("(v => %s)(document.querySelector('#v'))" % what); box = lambda act: mac.js("(e => { const r = e.getBoundingClientRect(); return e.checkVisibility() ? [r.left, r.top, r.width, r.height] : null; })(document.querySelector('[data-alpine=film-controls] %s'))" % act) if mac.js("!!document.querySelector('[data-alpine=film-controls]')") else None
    def photo(name):
        got = until(mac.page.look, 2); p = os.environ.get("PHOTOS")
        if got and p: open("%s/%s.pbm" % (p, name), "wb").write(b"P4\n%d %d\n" % (W, H) + got["bits"])
    was = v("v.currentTime"); mac.li.jump(10); mac.li.jump(10); ok(until(lambda: v("v.currentTime") > was + 19, 2) and v("v.currentTime") < was + 23, "two quick jumps: 20 seconds on", (was, v("v.currentTime")))
    mac.li.speed(150); ok(until(lambda: v("v.playbackRate") == 1.5, 1) and v("v.preservesPitch"), "faster, the voices keep their pitch"); mac.li.speed(100); until(lambda: v("v.playbackRate") == 1, 1)
    mac.li.toggle(); ok(until(lambda: v("v.paused"), 1), "pause"); mac.li.toggle(); ok(until(lambda: not v("v.paused"), 1), "and on")
    t = time.time(); a.until(lambda a: running(a, t), 5); t = time.time(); mac.li.controls(); ok(until(lambda: box("[data-act=line]"), 1), "the controls come")
    ok(until(lambda: 0 < mac.box[3] < whole[3] - 80, 3) and mac.box[:3] == whole[:3], "the film's box ends above them", (whole, mac.box)); ok(a.until(lambda a: running(a, t) and len(a.pics) > 12, 4), "the film goes on above them"); photo("strip")
    mac.li.controls(); time.sleep(.1); x = []; end = time.time() + 3.2
    while time.time() < end: x.append((time.time(), mac.js("parseFloat(document.querySelector('[data-act=line]').lastElementChild.style.left)"))); time.sleep(.05)
    steps = [(q[0], q[1] - p[1]) for p, q in zip(x, x[1:]) if q[1] != p[1]]; gaps = [q[0] - p[0] for p, q in zip(steps, steps[1:])]
    ok(len(steps) >= 3 and min(s[1] for s in steps) > 0 and max(s[1] for s in steps) - min(s[1] for s in steps) <= 1 and max(gaps) - min(gaps) < .25, "the play head goes on evenly", ([s[1] for s in steps], [round(g, 2) for g in gaps]))
    mac.li.controls(); r = box("[data-act=line]"); mac.page.tap(int((r[0] + r[2] * .75) * 2), int((r[1] + r[3] / 2) * 2)); ok(until(lambda: 43 < v("v.currentTime") < 48, 2), "a press on the line goes there", v("v.currentTime"))
    r = box("[data-act=toggle]"); mac.page.tap(int((r[0] + r[2] / 2) * 2), int((r[1] + r[3] / 2) * 2)); ok(until(lambda: v("v.paused"), 2), "its own button stops the film"); photo("paused"); mac.li.toggle(); until(lambda: not v("v.paused"), 1)
    ok(until(lambda: not box("[data-act=line]"), 6), "they go by themselves"); ok(until(lambda: mac.box == whole, 4), "the film has its whole box again", mac.box)
    mac.tap("#full"); until(lambda: mac.js("!!document.fullscreenElement"), 3); time.sleep(.8); mac.li.controls(); ok(until(lambda: box("[data-act=line]"), 2), "also in full screen"); time.sleep(.3); r, low = box("[data-act=line]"), v("v.getBoundingClientRect().bottom")
    ok(r[1] >= low - 1, "there they stand under the film", (r, low)); photo("full"); mac.end()

def part_app():   # the app goes and comes; it was never there; its line is slow
    f = film("g.mp4", 60); url = site("app.test", "<body style='margin:0'>" + player("/g.mp4"), f); paused = lambda: mac.js("document.querySelector('#v').paused")
    mac = Mac(app=False); mac.go(url); mac.js("document.querySelector('#v').play(), 1"); ok(until(paused, 1), "no app: the video waits at once"); ok(mac.box == live.NONE, "and nothing is told"); mac.join(); time.sleep(.6); ok(paused() or mac.app.until(running, 3), "an app comes")
    mac.js("document.querySelector('#v').play(), 1"); a = mac.app; ok(a.until(running, 4), "it plays"); a.close(); t = time.time(); ok(until(paused, 6), "the app's line is gone: the video waits", "after %.1f s" % (time.time() - t)); ok(time.time() - t > 2, "but not at once")
    a = mac.join(); ok(until(lambda: not paused(), 2) and a.until(running, 3), "it is back soon: the video goes on"); a.mute = True; t = time.time(); ok(until(lambda: a.closed, 9), "an app that says nothing any more counts as gone", "after %.1f s" % (time.time() - t)); ok(until(paused, 6), "the video waits")
    a = mac.join(); a.until(running, 5); b = mac.join(); ok(until(lambda: a.closed, 2), "a second app takes the place of the first"); b.live(mac.box); ok(b.until(running, 3), "and shows it"); b.say("pause"); ok(until(paused, 1), "a sheet lies over the page: the video waits"); b.say("play"); ok(until(lambda: not paused(), 1) and b.until(running, 3), "and goes on")
    b.say("view 0 0 0 0 0 1"); time.sleep(1); ok(not paused() and not mac.li.film, "a finger has the page: no pictures, the sound goes on"); ok(until(paused, 5), "for long: it waits"); b.live(mac.box); mac.js("document.querySelector('#v').play(), 1"); ok(b.until(running, 4), "he starts it: it moves")
    mac.js("document.querySelector('#v').pause()"); until(paused); b.say("pause", "play"); time.sleep(.5); ok(paused(), "one that he has paused himself stays so"); mac.li.here(False); mac.li.here(True); time.sleep(.5); ok(paused(), "also when Web goes and comes"); a = mac.app; mac.end()
def part_slow():   # a line that carries less than it takes; one that is only a little late
    f = film("h.mp4", 60); url = site("slow.test", "<body style='margin:0'>" + player("/h.mp4"), f); mac = Mac(slow=260000, deep=True); mac.go(url); mac.js("document.querySelector('#v').play(), 1"); a = mac.app; a.until(running, 5)
    t = time.time(); ok(until(lambda: mac.li.most < 99, 20), "fewer fields a second", "%d after %.1f s" % (mac.li.most, time.time() - t)); good = lambda: len(a.pics) > 40 and sorted(x[3] for x in a.pics[-30:])[3] > -60; t = time.time(); ok(until(good, 20), "then they come in time, after %.1f s" % (time.time() - t), (a.m["rate"] / 100, mac.li.lag.b, ["%.0f" % x[3] for x in a.pics[-6:]]))
    a.slow = 0; mac.li.lag.to(130); mac.li.lags["late"] = 130; time.sleep(6); print("   the lag found by itself: %d ms" % mac.li.lag.b); ok(130 <= mac.li.lag.b < 300 and min(x[3] for x in a.pics[-40:]) > 0, "from too short a lag to the right one", mac.li.lag.b); mac.end()

def part_pace():   # faster than filmed; fewer pictures than fields; pictures that stand; a hole in the net
    f, g, h, i = film("i.mp4", 40), film("ten.mp4", 20, fps=10), film("one.mp4", 20, fps=1), film("mse.mp4", 12, more=("-movflags", "frag_keyframe+empty_moov+default_base_moof"))
    for n in ("i", "ten", "one"): site(n + ".test", "<body style='margin:0'>" + player("/%s.mp4" % n), {"i": f, "ten": g, "one": h}[n])
    site("mse.test", "<body style='margin:0'>" + player("") + """<script>const m = new MediaSource(); document.getElementById('v').src = URL.createObjectURL(m); m.onsourceopen = async () => { const s = m.addSourceBuffer('video/mp4; codecs="avc1.42c01e,mp4a.40.2"'), b = await (await fetch('/mse.mp4')).arrayBuffer();
        s.appendBuffer(b.slice(0, b.byteLength * .3)); s.onupdateend = () => { s.onupdateend = null; m.duration = 12; document.title = 'ready'; globalThis.rest = () => { s.onupdateend = () => m.endOfStream(); s.appendBuffer(b.slice(b.byteLength * .3)); }; }; }</script><button id=more onclick='rest()'>more</button>""", i)
    mac = Mac(); a = mac.app; mac.go("https://i.test/"); mac.js("document.querySelector('#v').play(), 1"); a.until(running, 4); t = time.time(); mac.js("document.querySelector('#v').playbackRate = 1.5"); ok(a.until(lambda a: running(a, t), 3), "1.5 times as fast"); time.sleep(2)
    p = a.pics[4:]; ok(p and all(abs(x[1] - x[2] * 1000 / 30 / 1.5) < 34 for x in p) and 19.5 < rates(p) < 22.5, "still 21 fields a second, each at its moment", "%.1f" % rates(p))
    mac.go("https://ten.test/"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); a.until(lambda a: running(a, t), 4); time.sleep(3); p = a.pics[30:]; ok(19 < rates(p) < 23, "a film of 10 pictures a second fills all fields", "%.1f" % rates(p)); ok(all(abs(x[1] - x[2] * 100) < 130 for x in p), "with the right ones", max(abs(x[1] - x[2] * 100) for x in p)); ok(sorted(x[3] for x in p)[2] > 0, "in time", "%.0f" % min(x[3] for x in p))
    mac.go("https://one.test/"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); a.until(lambda a: running(a, t), 4); time.sleep(4); n = {}
    for k, x in enumerate(a.pics): n.setdefault(x[2], set()).add(k % 4)
    ok(len(n) >= 3 and all(len(v) == 4 for k, v in list(n.items())[:-1]), "a film that stands for a second: every picture gets all its dots", n)
    mac.go("https://mse.test/"); until(lambda: mac.js("document.title") == "ready"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); ok(a.until(lambda a: running(a, t), 4), "a stream"); ok(a.until(lambda a: a.clocks and a.clocks[-1][1], 8), "the net has a hole: the clock stands"); p = a.clocks[-1][2]; ok(abs(p - a.pics[-1][1]) < 60, "at the last picture", (p, a.pics[-1][1]))
    ok(until(lambda: mac.box == live.NONE, 4), "a long one: he sees the page"); t = time.time(); mac.tap("#more"); ok(a.until(lambda a: running(a, t), 4), "the net is back: it goes on"); time.sleep(1); ok(fits(a, 60), "with the right pictures")
    mac.go("https://mse.test/"); until(lambda: mac.js("document.title") == "ready"); t = time.time(); mac.js("document.querySelector('#v').play(), 1"); a.until(lambda a: running(a, t), 4); t = time.time(); mac.js("document.querySelector('#v').currentTime = 9"); time.sleep(1); ok(mac.box != live.NONE, "a jump to where nothing has come yet: the picture stands")
    ok(until(lambda: mac.box == live.NONE, 2), "for long: he sees the page", "after %.1f s" % (time.time() - t)); t = time.time(); mac.tap("#more"); ok(a.until(lambda a: running(a, t), 4) and a.pics[0][1] > 8900, "it has come: it goes on there", a.pics[0][1] if a.pics else ""); mac.end()

class Half:
    """The Kindle's half: apps/livetest in the stand-in, its two lines led here as ssh would."""
    def __init__(self, mac, script):
        self.mac, self.said, self.shows, self.dir = mac, [], [], tempfile.mkdtemp(dir=TMP); root = os.path.dirname(HERE)
        web, ear = socket.create_server(("127.0.0.1", 0)), socket.create_server(("127.0.0.1", 0)); threading.Thread(target=self.lead, args=(ear,), daemon=True).start()
        self.p = subprocess.Popen([os.path.join(root, "apps", "out", "sim-livetest")], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=dict(os.environ, INK_SHELL_DIR=os.path.join(root, "desk", "out"), SIM_ROOT=self.dir, SIM_REALTIME="1", SIM_SOCK_MS="0", SIM_TEMP="31",
            INK_WEB_PORT=str(web.getsockname()[1]), INK_LIVE_PORT=str(ear.getsockname()[1])))
        threading.Thread(target=self.watch, daemon=True).start(); self.p.stdin.write(script.replace("@", self.dir + "/") + "\n"); self.p.stdin.close()
        web.settimeout(10); self.line, _ = web.accept(); self.t0 = time.time(); threading.Thread(target=self.listen, daemon=True).start(); mac.app = self; mac.li.here(True)
    def live(self, box): self.line.sendall(b"live %d %d %d %d\n" % box)
    def lead(self, ear):
        while True:
            a, _ = ear.accept(); b = socket.socket(socket.AF_UNIX); b.connect(self.mac.li.sock)
            for x, y in ((a, b), (b, a)): threading.Thread(target=self.copy, args=(x, y), daemon=True).start()
    def copy(self, x, y):
        try:
            while (d := x.recv(65536)): y.sendall(d)
        except OSError: pass
        for s in (x, y):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    def listen(self):
        buf = b""
        while (d := self.line.recv(4096)):
            *lines, buf = (buf + d).split(b"\n")
            for l in lines:
                self.said.append((time.time(), l.decode())); w, *n = l.decode().split()
                if w == "tap": self.mac.press(int(n[0]) / 2, int(n[1]) / 2)   # what the service does with a tap
    def watch(self):
        for l in self.p.stderr:
            if l.startswith("show "): self.shows.append((time.time(), *map(float, l.split()[1:])))   # when, field, its time, the clock, (the stand-in's time), how long it took
            elif "rror" in l: self.said.append((time.time(), l.strip()))
    def close(self): self.p.kill(); self.p.wait(); self.faults = [l for t, l in self.said if "rror" in l]
    def dump(self, name):
        with open(os.path.join(self.dir, name), "rb") as f: b = f.read()[-W * (H + 104):]
        return lambda x, y: b[(y + BAR) * W + x] == 0      # black?
def seen(black, box):   # the number of the picture on the glass
    x, y, w, h = box; n = 0
    for i in range(BLOCKS): n = n * 2 + (sum(black(x + int((i + .5) * w / BLOCKS) + d, y + h // 10 + e) for d in range(-8, 8) for e in range(-8, 8)) < 128)
    return n
def part_joint():   # both halves: Chrome, film.c, live.py, live.h in the stand-in
    f = film("z.mp4", 40); url = site("joint.test", "<body style='margin:0'>" + CONTROLS % player("") + blob("z.mp4") + words(30), f); mac = Mac(app=False); mac.page.watch(True)   # with Chrome's small previews, as the service has them
    mac.go(url); until(lambda: mac.js("document.title") == "ready"); k = Half(mac, "wait 8200\ndump @a\ntap 500 400\nwait 800\ndump @b\nwait 4500\ndump @c\nwait 200\nswipe 600 1200 600 900 300\nwait 1500\ndump @d\nwait 200"); t = time.time(); mac.js("document.querySelector('#v').play(), 1")
    ok(until(lambda: len(k.shows) >= 4, 5), "the first picture on the glass after play()", "%.0f ms" % ((k.shows[3][0] - t) * 1e3) if len(k.shows) > 3 else ""); until(lambda: mac.js("!!alpineLive.sound()")); mac.js(EAR + ", 1"); time.sleep(1); n, t = len(k.shows), time.time(); mac.js("globalThis.beeps = []"); time.sleep(5); s = k.shows[n:]; r = len(s) / (time.time() - t)
    ok(19 < r < 22.5, "fields a second on the glass", "%.1f; gaps at most %.0f ms" % (r, max(b[0] - a[0] for a, b in zip(s, s[1:])) * 1e3)); late = [x[3] - x[2] + 60 for x in s]; ok(sorted(late)[len(late) * 49 // 50] < 35, "late by", "%.0f to %.0f ms" % (min(late), max(late)))
    heard = [min(s, key=lambda x: abs(x[0] * 1e3 - b)) for b in mac.js("beeps")[1:4]]; off = [x[3] + b - x[0] * 1e3 for x, b in zip(heard, mac.js("beeps")[1:4])]; off = [o - round(o / 1000) * 1000 for o in off]; ok(off and max(map(abs, off)) < 60, "sound against the app's own clock", " ".join("%.0f" % o for o in off))
    ok(k.p.wait(20) == 0, "the app ends well"); a, b, c, d = (k.dump(x) for x in "abcd"); box = (0, 0, 1072, 604); number = [seen(x, box) for x in (a, c, d)]
    ok(abs(number[0] / 30 - 7.7) < .7 and 4.5 < (number[1] - number[0]) / 30 < 6.2, "the glass shows the film (looked at far from picture 256, where all blocks change at once), and the same film after the buttons were gone", number); ok(b(600, 300) == ((600 // 24 + 300 // 24) % 5 == 0 or 300 % 48 < 2) and sum(b(x, 100) != ((x // 24 + 100 // 24) % 5 == 0 or 100 % 48 < 2) for x in range(W)) == 0, "with the buttons the page is seen")
    ok(number[2] > number[1], "after a swipe it moves again", number[2]); print("   turns of the app: at most %.1f ms" % max(x[5] for x in k.shows)); mac.end()

def part_size():   # the film's size is not known when it begins; it changes while it plays, as on YouTube when the line gets better
    parts = ("-movflags", "frag_keyframe+empty_moov+default_base_moof"); f, g = film("small.mp4", 3, more=parts), film("large.mp4", 12, w=1272, h=720, more=parts); url = site("size.test", "<body style='margin:0'>" + player("") + """<script>
        const m = new MediaSource(), v = document.getElementById('v'); v.src = URL.createObjectURL(m); m.onsourceopen = async () => { const s = m.addSourceBuffer('video/mp4; codecs="avc1.42c01e,mp4a.40.2"'), get = async n => (await fetch(n)).arrayBuffer(), done = () => new Promise(r => s.onupdateend = r);
        globalThis.go = async () => { s.appendBuffer(await get('/small.mp4')); await done(); s.timestampOffset = 3; s.appendBuffer(await get('/large.mp4')); await done(); m.endOfStream(); }; document.title = 'ready'; };</script><button id=b onclick='v.play(); setTimeout(go, 300)'>go</button>""", f, g)
    mac = Mac(); mac.go(url); until(lambda: mac.js("document.title") == "ready"); a = mac.app; mac.tap("#b"); ok(a.until(running, 5), "a film that comes after play()"); ok(fits(a), "its pictures are whole from the first on", [p[1:3] for p in a.pics[:6]]); n = len(mac.boxes)
    ok(until(lambda: mac.li.eyes[mac.li.eye]["film"] == [1272, 720], 6), "twice as large while it plays"); time.sleep(1.2); p = [x for x in a.pics if x[1] > 3300]; ok(len(p) > 10 and all(abs(x[1] - 3000 - x[2] * 1000 / 30) < 40 for x in p), "the whole picture still", [(x[1] - 3000, round(x[2] * 1000 / 30)) for x in p[:4]]); ok(len(mac.boxes) == n, "without a break"); mac.end()

PARTS = {k[5:]: v for k, v in list(globals().items()) if k.startswith("part_")}
if __name__ == "__main__":
    args = sys.argv[1:]
    try:
        if len(args) == 1: t0 = time.monotonic(); print(args[0] + ":", flush=True); live.PAPER = int(args[0] == "paper"); PARTS[args[0]](); print("%s: %s (%.0f s)" % (args[0], "%d FAILED" % bad if bad else "ok", time.monotonic() - t0)); sys.exit(bad > 0)
        t0, worst = time.monotonic(), 0
        ps = [(n, subprocess.Popen([sys.executable, os.path.abspath(__file__), n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for n in args or PARTS]
        for n, p in ps: out = p.communicate()[0]; print(out, end=""); worst = worst or p.returncode
        print("test_live: %s (%.0f s)" % ("FAILED" if worst else "all ok", time.monotonic() - t0)); sys.exit(worst != 0)
    finally: shutil.rmtree(TMP, ignore_errors=True)
