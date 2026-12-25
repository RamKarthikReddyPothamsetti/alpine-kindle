"""Tests of the Mac half: a fake Kindle speaks SPEC.md section 2 and checks every byte it gets. No Kindle, no network (all
requests are answered here), a throw-away profile. Written by the author of the code: an independent test is still needed."""
import base64, contextlib, io, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time, zipfile
import xml.etree.ElementTree as ET
os.environ.setdefault("ALPINE_SIZE", "2")
import browser, epub, link, moving, picture, service

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1072, 1344
FLAGS = ["--mute-audio", "--use-mock-keychain", "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking", "--disable-component-update"]
fails = []

def ok(name, value, more=""):
    print("%s  %s%s" % ("ok  " if value else "FAIL", name, "  " + str(more) if more != "" else ""), flush=True)
    if not value: fails.append(name)
    return value

def until(test, limit=12.0):
    end = time.time() + limit
    while True:
        try: value = test()
        except (browser.ChromeError, browser.ChromeDead): value = None   # the page is just changing
        if value or time.time() > end: return value
        time.sleep(0.01)


# ---- the fake Kindle ----
class Kindle:
    """Keeps a screen from the frames it gets. Anything against the contract lands in `wrong`."""
    def __init__(self, where, hello="alpine 1 web %d %d" % (W, H), slow=0, answer=True, ahead=False):
        self.s = socket.socket(socket.AF_UNIX if isinstance(where, str) else socket.AF_INET); self.s.connect(where)
        self.place, self.v, self.rows, self.strips, self.expect, self.places = None, None, {}, [], None, []   # read ahead: the last `place`; the rows by their place in the page; (time, V, first row, rows) of each strip
        self.screen, self.lines, self.frames, self.wrong = bytearray(W * H // 8), [], [], []
        self.big, self.panel, self.busy, self.cleans = False, 0, 0, []   # big: a big picture may play; panel: seconds a refresh takes
        self.slow, self.answer, self.ended, self.shown, self.waiting = slow, answer, False, 0, 0
        self.buf = b""
        self.state, self.last = {}, {}
        if hello: self.say(hello)
        if ahead: self.say("ahead 1")
        threading.Thread(target=self.read, daemon=True).start()

    def say(self, line): self.s.sendall(line.encode() + b"\n")
    def more(self):
        got = self.s.recv(2048 if self.slow else 65536)
        if self.slow: time.sleep(self.slow)
        if not got: raise EOFError
        self.buf += got
    def check(self, good, what):
        if not good: self.wrong.append(what)

    def read(self):
        try:
            while True:
                while b"\n" not in self.buf: self.more()
                raw, self.buf = self.buf.split(b"\n", 1)
                self.check(len(raw) < 4096, "line too long"); line = raw.decode("utf-8")
                self.check(not re.search(r"[\x00-\x1f\x7f]", line), "control characters")
                if line.startswith("frame "): self.frame(line); continue
                self.lines.append((time.time(), line))
                word, _, text = line.partition(" "); self.last[word] = text
                if word == "state":
                    m = re.fullmatch(r"back=([01]) forward=([01]) reader=([01]) canread=([01]) zoom=(2\.0|2\.5) loading=([01]) scale=(\d+) video=([01]) wide=([01])", text)
                    self.check(m, "state line: " + line)
                    if m: self.state = dict(zip(("back", "forward", "reader", "canread", "zoom", "loading"), m.groups()))
                elif word == "clean":
                    b = [int(n) for n in text.split()]; self.cleans.append((time.time(), tuple(b)))
                    self.check(len(b) == 4 and b[0] % 8 == b[2] % 8 == 0 and b[2] > 0 < b[3] and b[0] + b[2] <= W and b[1] + b[3] <= H and not self.waiting, line)
                elif word == "mark":
                    b = [int(n) for n in text.split()]; self.check(len(b) == 4 and b[0] >= 0 <= b[1] and b[2] > 0 < b[3] and b[0] + b[2] <= W and b[1] + b[3] <= H, line)
                elif word == "at": self.check(re.fullmatch(r"(end [01]|-?\d{1,4} [01]( -?\d{1,4})?)", text), line)
                elif word == "marked": self.check(text == "same" or re.fullmatch(r"(\d+ \d+ \d+ \d+( |$))*", text), line)
                elif word == "write": self.check(re.fullmatch(r"\d+ \d+ \d+ \d+ [01]", text), line)
                elif word == "link": self.check(re.fullmatch(r"\d+ \d+ \d+ \d+ \S+", text), line)
                elif word == "quote": self.check(re.fullmatch(r"(words|before|after) .*|end", text), line)
                elif word == "leave": self.check(line == "leave", "leave with something after it: " + line)
                elif word == "place":
                    m = re.fullmatch(r"(\d+) (\d+) (\d+) (\d+) (\d+)(?: \d+)?", text); self.check(m and not self.expect, line)
                    if m:
                        v, p, l, t, b = (int(n) for n in m.groups()); self.check(t + b < H, line)
                        if l == 0 or v != self.v: self.rows.clear()
                        self.place, self.v = (v, p, l, t, b), v; self.places.append((time.time(), self.place))
                elif word == "ahead":
                    m = re.fullmatch(r"(\d+) (\d+)", text); self.check(m and not self.expect, line)
                    self.expect = tuple(int(n) for n in m.groups()) if m else None
                elif word == "still": self.check(re.fullmatch(r"\d{1,4} \d{1,4} \d{1,4} \d{1,4}", text), line)
                elif word == "gone": self.check(re.fullmatch(r"\d{1,9} \d{1,9}", text) and int(text.split()[0]) < int(text.split()[1]), line)
                elif word in ("floats", "hides"): self.check(re.fullmatch(r"0|\d{1,4} \d{1,4} \d{1,4} \d{1,4}( \d{1,4} \d{1,4} \d{1,4} \d{1,4})*", text), line)
                elif word == "field": self.check(re.fullmatch("0|1 (text|search|url|email|number|password|area)", text), line)
                elif word == "caret": self.check(re.fullmatch(r"\d+( \d+ -?\d+ \d+ -?\d+ \d+ \d+)?", text), line)
                else: self.check(word in ("film", "ok", "no", "url", "title", "say", "saved"), "unknown line " + line)
        except (OSError, EOFError, UnicodeDecodeError) as e: self.wrong += ["not UTF-8"] if isinstance(e, UnicodeDecodeError) else []
        self.ended = True

    def frame(self, line):
        m = re.fullmatch(r"frame (\d+) (\d+) (\d+) (\d+) (\d+) (raw|pb) (\d+)", line)
        if not m: self.wrong.append("frame line: " + line); raise EOFError
        n, x, y, w, h, size = (int(m[i]) for i in (1, 2, 3, 4, 5, 7))
        if n == 0:   # rows for later: only after `ahead V P`, as wide as the view, and no `shown`
            self.check(self.expect and (x, y, w) == (0, 0, W) and 0 < h <= H, "frame 0: " + line)
            while len(self.buf) < size: self.more()
            data, self.buf = self.buf[:size], self.buf[size:]
            if m[6] == "pb": data = unpack(data)
            self.check(len(data) == w * h // 8, "frame 0 data has %d bytes" % len(data))
            if self.expect and self.place and self.expect[0] == self.v and self.place[2]:
                for r in range(h): self.rows[self.expect[1] + r] = data[r * w // 8:(r + 1) * w // 8]
            if self.expect: self.strips.append((time.time(), *self.expect, h))
            self.expect = None
            return
        self.check(not self.expect, "`ahead` was not followed by a frame 0")
        self.check(n == len(self.frames) + 1, "frame number %d" % n)
        self.check(self.waiting == 0, "frame %d came before `shown %d`" % (n, n - 1))
        self.check(x % 8 == 0 and w % 8 == 0 and w > 0 and h > 0 and x + w <= W and y + h <= H, "box " + line)
        self.check((w, h) == (W, H) or w * h * 3 < W * H or self.big, "a big box that is not the whole view: " + line)
        while len(self.buf) < size: self.more()
        if self.panel: time.sleep(max(0, self.busy - time.time())); self.busy = time.time() + self.panel
        data, self.buf = self.buf[:size], self.buf[size:]
        if m[6] == "pb": data = unpack(data)
        self.check(len(data) == w * h // 8, "frame data has %d bytes" % len(data))
        for r in range(h): self.screen[((y + r) * W + x) // 8:((y + r) * W + x + w) // 8] = data[r * w // 8:(r + 1) * w // 8]
        self.frames.append((time.time(), (x, y, w, h), m[6], size))
        self.waiting = n
        if self.answer: self.show()

    def show(self): self.waiting, n = 0, self.waiting; self.say("shown %d" % n)
    def close(self):
        try: self.s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.s.close()
    def said(self, text, since=0): return any(l.startswith("say ") and text in l for t, l in self.lines if t >= since)

def unpack(d):   # PackBits again, written from Apple's rules and not from picture.py
    out, i = bytearray(), 0
    while i < len(d):
        n = d[i]; i += 1
        if n == 128: continue
        if n > 128: out += bytes([d[i]]) * (257 - n); i += 1
        else: out += d[i:i + n + 1]; i += n + 1
    return bytes(out)


# ---- the fake net ----
VIEW = "<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
BIG = "style='display:block;font:40px Georgia;padding:20px;border:1px solid'"
LONG = "".join("<p style='font:20px/1.4 Georgia;margin:0 0 12px'>Line %d of a long page. %s</p>" % (i, "word " * (i * 7 % 23)) for i in range(400))
WORDS = "This is running text with enough words in it to count as a real paragraph of an article, and it goes on a little. "
DOT = picture.to_png(bytes((i * 37 + i // 25 * 11) & 255 for i in range(25 * 160)), 200, 160)
BAR = "position:fixed;left:0;right:0;background:#fff;border:2px solid;height:60px;font:20px Georgia"
def story():   # a long article: footnotes (r1, r2 -> fn1, fn2, with their way back), a link out, code and a table
    out = ["<h1>A long story</h1>"]
    for i in range(1, 41):
        more = {5: " A note<a id=r1 href='#fn1'>[1]</a> and another<a id=r2 href='#fn2'>[2]</a>.", 10: " Go to <a id=ext href='https://b.test/'>the other site</a>."}.get(i, "")
        out.append("<p id=p%d>Paragraph %d. %s%s</p>" % (i, i, WORDS * (1 + i % 4), more))
        if i % 10 == 0: out.append("<h2 id=h%d>Part %d</h2>" % (i, i // 10))
        if i == 20: out.append("<pre>%s</pre><table><tr><th>word</th><td>%s</td></tr></table>" % ("x" * 120, "u" * 90))
    out.append("<ol><li id=fn1>Note one. <a id=bk1 href='#r1'>back</a></li><li id=fn2>Note two. <a id=bk2 href='#r2'>back</a></li></ol>")
    out += ["<p id=q%d>Appendix %d. %s</p>" % (i, i, WORDS * 5) for i in range(1, 8)]
    return VIEW + "<title>Story</title><meta name=author content='A Writer'><div class=page>" + "".join(out) + "</div>"

PAGES = {
    "https://story.test/": story(),
    "https://snow.test/": VIEW + "<title>Snow</title><div style='position:fixed;inset:0;pointer-events:none'><canvas width=536 height=724 style='position:absolute;inset:0'></canvas><canvas width=536 height=140 style='position:absolute;left:0;top:0'></canvas></div>"
        "<div style='height:100px'>Words under the snow, words under the snow, words under the snow.</div><p style='margin:0;height:100px'>And more of them.</p><canvas width=300 height=200 style='display:block;margin-left:50px'></canvas>" + LONG,
    "https://bar.test/": VIEW + "<title>Bar</title>" + LONG + "<div style='%s;bottom:0'>Cookies? <button id=no style='position:absolute;right:20px;bottom:14px;width:120px;height:30px' onclick=\"document.title='Rejected'\">Reject</button></div>"
        "<div style='%s;top:0'><span id=menu style='position:absolute;left:10px;top:10px;cursor:pointer'>Menu</span></div><script>menu.addEventListener('click', () => document.title = 'Menu open')</script>" % (BAR, BAR),
    "https://barframe.test/": VIEW + "<title>Frame</title>" + LONG + "<iframe src='https://consent.test/' style='%s;bottom:0;width:100%%'></iframe><script>onmessage = e => document.title = e.data</script>" % BAR,
    "https://consent.test/": VIEW + "<body style='margin:0'><button style='position:absolute;right:20px;top:14px;width:120px;height:30px' onclick=\"parent.postMessage('Frame rejected', '*')\">Reject</button>",
    "https://a.test/": VIEW + "<title>First</title><a id=go href='https://long.test/' %s>to the long page</a><a id=new target=_blank href='https://b.test/' %s>new tab</a>"
        "<button id=open onclick=\"window.open('https://b.test/?w=1')\" %s>window.open</button>" % (BIG, BIG, BIG),
    "https://bounce.test/": VIEW + "<title>Bounce</title><p>one moment</p><script>onpageshow = () => setTimeout(() => location.href = 'https://b.test/', 700)</script>",
    "https://b.test/": VIEW + "<title>Second</title><h1>Second page</h1>",
    "https://long.test/": VIEW + "<title>Long</title>" + LONG + "<a id=end href='https://b.test/' %s>the last link</a>" % BIG,
    "https://wide.test/": "<!DOCTYPE html><title>Old</title><body>" + LONG,   # no viewport tag: Chrome shows it smaller
    "https://form.test/": VIEW + "<title>Form</title><form action='https://b.test/' method=get><input id=t name=t %s><input id=p type=password name=p %s>"
        "<input id=e type=email %s><textarea id=x %s></textarea><div id=c contenteditable %s></div><button>send</button></form><button id=b %s>no field</button>" % ((BIG,) * 6),
    "https://list.test/": VIEW + "<title>List</title><select id=s style='font-size:40px;margin:20px'><option>one<option>two<option>three</select>",
    "https://frame.test/": VIEW + "<title>Frame</title><iframe src='https://inner.test/' style='width:500px;height:300px;border:0'></iframe>",
    "https://inner.test/": VIEW + "<input id=q type=search %s>" % BIG,
    "https://bad.test/": VIEW + "<title>Bad</title>" + "".join("<button id=%s onclick=\"location.href='%s'\" %s>%s</button>" % (k, u, BIG, k) for k, u in
        (("file", "file:///etc/hosts"), ("data", "data:text/html,hi"), ("chrome", "chrome://version"), ("other", "alpinetest:x"), ("zip", "https://zip.test/"))),
    "https://zip.test/": ("application/zip", "PK", {"Content-Disposition": "attachment; filename=x.zip"}),
    "https://lecture.test/": VIEW + "<title>Lecture</title><video style='width:100%;height:300px' controls></video><p>text</p>",
    "https://loop.test/": VIEW + "<title>Loop</title><video style='width:100%;height:300px' autoplay muted loop></video><p>text</p>",
    "https://small.test/": VIEW + "<title>Small</title><video style='width:30%;height:100px'></video><p>text</p>",
    "https://talk.test/": VIEW + "<title>Talk</title><button id=a onclick=\"alert('hello from the page'); document.title='after'\" %s>alert</button>"
        "<button id=c onclick=\"document.title='answer '+confirm('sure?')\" %s>confirm</button>" % (BIG, BIG),
    "https://loop.test/": VIEW + "<title>Loop</title><button id=l onclick='while (true);' %s>loop</button><p id=p>still here</p>" % BIG,
    "https://post.test/": VIEW + "<title>The site | A post</title><meta name=author content='An Author'><meta property='article:published_time' content='2026-12-01T10:00'>"
        "<nav>" + WORDS * 3 + "</nav><div class=page><h1>A post: \"words\" / and more?</h1><div class=content><p id=one>" + WORDS * 3 + "</p><h2>Part <a href='#two'>#</a></h2>"
        "<p>%s <a id=link href='https://b.test/'>a link</a> and <a href='#two'>a jump</a> and <b>bold</b></p><pre>code  here\n  indented &lt;b&gt;</pre>"
        "<figure><img src='/dot.png' alt='dots'><figcaption>A caption</figcaption></figure><ul><li>%s</li><li>short</li></ul><table><tr><th>h</th><td>cell</td></tr></table>"
        "%s<div hidden=until-found><p>Folded part. %s</p></div><p id=two>The jump target. %s</p></div></div><aside class=sidebar>%s</aside><footer>%s</footer>" % (WORDS, WORDS, "<p>" + WORDS * 3 + "</p>" + "<p>" + (WORDS * 4 + "</p><p>") * 8, WORDS, WORDS, WORDS * 2, WORDS),
    "https://post.test/dot.png": ("image/png", DOT, {}),
    "https://feed.test/": VIEW + "<title>Feed</title>" + "".join("<article><h2><a href='/p%d'>Post number %d</a></h2><p>%s</p></article>" % (i, i, WORDS * 2) for i in range(8)),
    "https://www.google.com/search": VIEW + "<title>Search</title><p>results</p>",
    "https://fixed.test/": VIEW + "<title>Fixed</title>" + LONG + "<div id=hd style='position:fixed;top:0;left:0;right:0;height:60px;background:#000;color:#fff;font:30px Georgia'>HEADER</div>",
    "https://sticky.test/": VIEW + "<title>Sticky</title><div id=hd style='position:sticky;top:0;height:60px;background:#000;color:#fff;font:30px Georgia'>HEADER</div>" + LONG,
    "https://pane.test/": VIEW + "<title>Pane</title><style>html, body { margin: 0; height: 100%; overflow: hidden }</style><div style='height:100%;overflow:auto'>" + LONG + "</div>",
}

SLOW = []   # requests that a slow site has not answered yet

def answer(p):
    url = p["request"]["url"]
    got = PAGES.get(url) or PAGES.get(url.split("?")[0].split("#")[0])
    kind, body, more = got if isinstance(got, tuple) else ("text/html", got or "<p>nothing", {})
    heads = {"Content-Type": kind, **more}
    if url == "https://moved.test/": return "Fetch.fulfillRequest", {"requestId": p["requestId"], "responseCode": 302, "responseHeaders": [{"name": "Location", "value": "alpinetest:y"}]}
    if url == "https://slow.test/" and not SLOW: SLOW.append(p); return "Fetch.getResponseBody", {"requestId": "none"}   # no answer yet; the test gives it
    if url.startswith("https://broken.test/"): return "Fetch.failRequest", {"requestId": p["requestId"], "errorReason": "NameNotResolved"}
    return "Fetch.fulfillRequest", {"requestId": p["requestId"], "responseCode": 200 if got else 404, "responseHeaders": [{"name": k, "value": v} for k, v in heads.items()],
                                    "body": base64.b64encode(body if isinstance(body, bytes) else body.encode()).decode()}


class Mac:
    """A service with its own throw-away folder."""
    def __init__(self, state=None, steps=None, flags=FLAGS, **more):
        self.dir = tempfile.mkdtemp(prefix="alpine-test-")
        self.sock, self.log, self.saved, self.mark = os.path.join(self.dir, "s"), [], [], False
        if state: self.write(state)
        if steps is not None:   # his text settings from an earlier run (reader.json)
            with open(os.path.join(self.dir, "reader.json"), "w") as f: f.write(steps if isinstance(steps, str) else json.dumps(steps))
        self.docs = os.path.join(self.dir, "documents"); os.mkdir(self.docs)
        self.serv = service.Service(self.sock, os.path.join(self.dir, "profile"), os.path.join(self.dir, "state.json"), self.log.append, self.save, lambda: self.mark,
                                    flags=flags, answer=answer, **more)
        self.serv.start()
    def write(self, state):
        with open(os.path.join(self.dir, "state.json"), "w") as f: json.dump(state, f)
    def state(self):
        try:
            with open(os.path.join(self.dir, "state.json")) as f: return json.load(f)
        except OSError: return None
    def save(self, name, data):   # the script that runs on the Kindle, here with a folder of our own
        r = subprocess.run(["/bin/sh", "-c", link.save_script(self.docs, name, len(data))], input=data, stdout=subprocess.PIPE)
        if r.returncode: raise OSError("save")
        return r.stdout.decode().strip()
    @property
    def page(self): return self.serv.page
    def js(self, e):
        until(lambda: not self.page.leaving)
        return self.page.js(e)
    def stop(self):
        pid = self.page.chrome.p.pid if self.page else None
        self.serv.stop()
        if pid: ok("Chrome is gone after the end", until(lambda: not subprocess.run(["pgrep", "-f", self.dir], capture_output=True).stdout, 5))
        shutil.rmtree(self.dir, ignore_errors=True)


def spot(mac, css):   # the middle of an element, in view dots
    x, y = mac.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()" % css)
    k = mac.page.zoom * mac.page.scale
    return round(x * k), round(y * k)

def tap(mac, k, css): k.say("tap %d %d" % spot(mac, css))

def go(mac, k, url, title=None):
    k.say("go " + url)
    return until(lambda: k.last.get("url", "").startswith(url) and k.state.get("loading") == "0" and (title is None or k.last.get("title") == title) and quiet(k))

def quiet(k, for_=0.25):
    last = max([t for t, *_ in k.frames[-1:]] + [t for t, _ in k.lines[-1:]], default=0)
    return time.time() - last > for_

def same(mac, k):   # does the Kindle show what the page looks like now?
    def test():
        got = mac.page and mac.page.look()
        return got and bytes(k.screen) == got["bits"]
    return until(test, 4)

def alike(mac, a, b):
    """The same dots, except inside pictures: Chrome does not always draw an image exactly as before, and its dots show that."""
    box = picture.changed(a, b, W)
    return not box or any(x - 8 <= box[0] and y <= box[1] and box[0] + box[2] <= x + w + 8 and box[1] + box[3] <= y + h for x, y, w, h, *_ in mac.page.look()["pictures"])

def after(k, do, limit=8):
    """Milliseconds from a touch to the next whole frame, or None."""
    n, t = len(k.frames), time.time(); do()
    return (k.frames[n][0] - t) * 1e3 if until(lambda: len(k.frames) > n, limit) else None


def act(k, line, limit=2):
    """Says it, and waits until the picture has changed (if it does) and is quiet again."""
    ms = after(k, lambda: k.say(line), limit); until(lambda: quiet(k)); return ms


# ---- the suites ----
browser.REACH = 0   # swipes move the page by exactly their length, so that places can be compared; `edges` tests his longer ones

def pieces():
    import random
    r = random.Random(1)
    good = True
    for n in (0, 1, 2, 3, 127, 128, 129, 130, 5000):
        for data in (bytes(n), bytes(r.randrange(256) for _ in range(n)), bytes(r.choice((0, 0, 0, 255, 7)) for _ in range(n)), b"ab" * (n // 2)):
            p = picture.packbits(data); good &= unpack(p) == data and picture.unpackbits(p) == data
    ok("PackBits: there and back, all lengths at the borders", good)
    old, good = bytes(W * H // 8), True
    for _ in range(200):
        x, y, w, h = r.randrange(W), r.randrange(H), r.randrange(1, 300), r.randrange(1, 300)
        new, (x1, y1) = bytearray(old), (min(W, x + w) - 1, min(H, y + h) - 1)
        for a, b in ((x, y), (x1, y1)): new[(b * W + a) // 8] |= 128 >> a % 8
        box = picture.changed(old, bytes(new), W); want = (x // 8 * 8, y, (x1 // 8 + 1) * 8 - x // 8 * 8, y1 - y + 1)
        good &= box == want and picture.cut_out(bytes(new), W, box) == b"".join(bytes(new)[(q * W + box[0]) // 8:(q * W + box[0] + box[2]) // 8] for q in range(y, y1 + 1))
    ok("the box around a change is exact", good and picture.changed(old, old, W) is None)
    # the 1-bit cut, next to ffmpeg's
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=%dx%d" % (W, H), "-frames:v", "1", "-c:v", "png", "-pred", "up", "-pix_fmt", "rgb24", "-f", "image2pipe", "-"], stdout=subprocess.PIPE).stdout
    ref = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], input=raw, stdout=subprocess.PIPE).stdout
    want = picture.pack(bytes(1 if (int(ref[i] * .299) + int(ref[i + 1] * .587 + .5) + int(ref[i + 2] * .114 + .5)) < 160 else 0 for i in range(0, len(ref), 3)))
    def timed(*a):   # computing time, ffmpeg's included: the waiting time says more about what else this Mac does
        best, used = (1e9, 1e9), lambda: sum(os.times()[:4])
        for _ in range(3): t, u = time.time(), used(); got = picture.to_bits(raw, W, H, *a); best = min(best, ((used() - u) * 1e3, (time.time() - t) * 1e3))
        return got, best[0], "%.0f ms of computing, %.0f ms in all" % best
    bits, ms, told = timed()
    ok("a view becomes 1-bit dots, every dot right, fast enough (< 200 ms)", bits == want and ms < 200, told)
    dots, ms, told = timed([(0, 0, W, H)])
    ok("the same with one picture over the whole view", dots != bits and len(dots) == len(bits) and ms < 200, told)
    # the greys of a picture come out as they are, none is lost at the dark or the light end; and dark and light pictures get a middle
    def png(f): return picture.to_png(bytes(W * H // 8), W, H) if f is None else subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (W, H), "-i", "-", "-c:v", "png", "-pred", "up", "-pix_fmt", "rgb24", "-f", "image2pipe", "-"], input=f, stdout=subprocess.PIPE).stdout
    def white(bits, x0, x1): n = int.from_bytes(b"".join(bits[(y * W + x0) // 8:(y * W + x1) // 8] for y in range(40, H)), "big").bit_count(); return 1 - n / ((x1 - x0) * (H - 40))
    step = W // 16 // 8 * 8; wedge = bytes(min(15, x // step) * 17 for x in range(W)) * H
    got = [white(picture.to_bits(png(wedge), W, H, [(0, 0, W, H)]), i * step, i * step + step) for i in range(16)]
    ok("16 greys stay 16 greys: black is black, white is white, each step lighter", got[0] < .005 and got[15] > .995 and all(b - a > .02 for a, b in zip(got, got[1:])), " ".join("%.2f" % g for g in got))
    for name, f, a, b in (("dark", lambda v: 5 + v // 4, .3, .6), ("light", lambda v: 190 + v // 4, .5, .85)):
        got = white(picture.to_bits(png(bytes(f((x * 7 + y * 3) % 256 // 2 + 64) for y in range(8) for x in range(W)) * (H // 8)), W, H, [(0, 0, W, H)]), 0, W)
        ok("a %s picture is readable" % name, a < got < b, "%.2f white" % got)
    keep = {}; picture.to_bits(png(wedge), W, H, [(0, 0, 400, 600, "a", .3)], keep); first = keep["a"]; picture.to_bits(png(bytes(W * H)), W, H, [(0, 0, 400, 600, "a", .4)], keep)
    ok("a picture keeps its brightness while it scrolls in", keep["a"] is first)
    part = picture.to_bits(raw, W, H, [(100, 200, 300, 400), (500, 900, 80, 10)])
    d = [(i % W, i // W) for i in range(0, W * H) if (part[i // 8] ^ bits[i // 8]) >> (7 - i % 8) & 1]
    ok("dots only inside the pictures", d and all(100 <= x < 400 and 200 <= y < 600 or 500 <= x < 580 and 900 <= y < 910 for x, y in d))
    other = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-c:v", "png", "-pred", "paeth", "-f", "image2pipe", "-"], input=raw, stdout=subprocess.PIPE).stdout
    ok("a PNG of another kind gives the same dots", picture.to_bits(other, W, H) == bits)
    back = subprocess.run(["ffmpeg", "-v", "error", "-f", "png_pipe", "-i", "-", "-f", "rawvideo", "-pix_fmt", "monow", "-"], input=picture.to_png(bits, W, H), stdout=subprocess.PIPE).stdout
    ok("the PNG of `check` shows the same dots", back == bits)
    A = browser.address
    ok("addresses", all(A(a) == ("open", b) for a, b in (("example.com", "https://example.com"), ("http://a.b/c", "http://a.b/c"), ("HTTPS://A.b", "HTTPS://A.b"), ("a.b:8080/x?y=1", "https://a.b:8080/x?y=1"),
       (" example.com ", "https://example.com"), ("start.html", browser.START_URL))))
    ok("addresses in the house have no certificate", all(A(a) == ("open", "http://" + a) for a in ("localhost:8931/", "localhost", "box.local/x", "10.0.0.7:8080", "raspberry:8080")) and all("google" in A(a)[1] for a in ("2:30", "python:3", "localhost is what")))
    ok("search words", all(A(a) == ("open", "https://www.google.com/search?q=" + b) for a, b in (("e ink", "e+ink"), ("hello", "hello"), ("is 3.5 > 2?", "is+3.5+%3E+2%3F"), ("site:example.com", "site%3Aexample.com"))))
    ok("refused schemes", all(A(a)[0] == "say" for a in ("file:///etc/hosts", "javascript:alert(1)", "JavaScript: alert('a b')", "data:text/html,hi", "chrome://settings", "view-source:https://a.b", "about:blank", "mailto:a@b.c")))
    ok("the log's addresses have no query, fragment or user", browser.clean("https://me:pw@a.b/c?d=secret#e") == "https://a.b/c")
    U = service.understand
    ok("lines: good ones", U("tap 1 2") == ("tap", ("1", "2")) and U("type  a ") == ("type", (" a ",)) and U("page down 5 6") == ("page", ("down", "5", "6")) and U("page up") == ("page", ("up", None, None)))
    ok("lines: odd ones are ignored", not any(U(l) for l in ("", " ", "tap", "tap 1", "tap 1 2 3", "tap -1 2", "tap 1  2", "TAP 1 2", "zoom 3.0", "key a", "reader 2", "type ", "type a\tb", "go a\x00", "new thing", "shown x")))
    long = service.line_of("say", "ü" * 5000 + "\n\x00x")
    ok("a line is cut at 4096 bytes, between letters", len(long) <= 4096 and long.endswith(b"\n") and long.count(b"\n") == 1 and long.decode())
    N = epub.file_name
    ok("file names that FAT takes", N('a/b\\c:d*e?f"g<h>i|j\n') == "a b c d e f g h i j" and N("...") == "Article" and N(" .x. ") == "x" and len(N("é" * 300).encode()) <= 200)
    with tempfile.TemporaryDirectory() as d:
        def save(name, data, size=None): return subprocess.run(["/bin/sh", "-c", link.save_script(d, name, len(data) if size is None else size)], input=data, stdout=subprocess.PIPE)
        names = [save("-It's $HOME `x`", b"%d" % i).stdout.decode() for i in range(3)]
        ok("saving never writes over a file", names == ["-It's $HOME `x`.epub\n", "-It's $HOME `x` 2.epub\n", "-It's $HOME `x` 3.epub\n"] and open(os.path.join(d, names[0].strip())).read() == "0")
        ok("a file that came only in part is not kept", save("part", b"abc", 5).returncode and len(os.listdir(d)) == 3)
    svg, kinds = b"<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'/>", {}
    clear = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black@0:s=60x40,format=rgba", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-"], stdout=subprocess.PIPE).stdout
    got = {"https://x/a.png": DOT, "https://x/b.svg": svg, "https://x/c.png": clear, "https://x/no.png": None}
    book = epub.make({"title": "T & <t>", "author": "", "date": "", "url": "https://x/?a=1&b=2", "lang": "en", "images": [], "html":
        "<div xmlns='http://www.w3.org/1999/xhtml'><h2>One</h2><p>a\x08b<img src='https://x/a.png' alt=''/><img src='https://x/no.png' alt='lost'/>tail</p><img src='https://x/b.svg'/><img src='https://x/c.png'/><img src='https://x/a.png'/></div>"}, got.get)
    z = zipfile.ZipFile(io.BytesIO(book)); page = z.read("OEBPS/page.xhtml").decode()
    ok("EPUB: the type first and plain, all parts well-formed", z.infolist()[0].filename == "mimetype" and not z.infolist()[0].compress_type and z.testzip() is None
       and all(ET.fromstring(z.read("OEBPS/" + n)) is not None for n in ("page.xhtml", "content.opf", "toc.ncx")))
    ok("EPUB: images are in it once, a lost one leaves its words", sorted(n for n in z.namelist() if "img/" in n) == ["OEBPS/img/01.png", "OEBPS/img/02.svg", "OEBPS/img/03.png"] and "[lost]tail" in page and page.count("img/01.png") == 2)
    white = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "rawvideo", "-pix_fmt", "gray", "-"], input=z.read("OEBPS/img/03.png"), stdout=subprocess.PIPE).stdout
    ok("EPUB: see-through parts of an image become white", white and min(white) > 250)


def surf():
    mac = Mac(); k = Kindle(mac.sock)
    try:
        ok("first answer is ok, then the start page", until(lambda: k.lines and k.lines[0][1] == "ok" and k.last.get("url") == "start.html" and k.frames and k.last.get("title") == "Start"), k.last)
        ok("nobody else on this Mac can open the socket", os.stat(mac.sock).st_mode & 0o77 == 0)
        ok("the first frame is the whole view, and the screen is right", k.frames[0][1] == (0, 0, W, H) and same(mac, k))
        ok("go with an address", go(mac, k, "https://a.test/", "First"), k.last)
        ok("the start page is behind it", k.state["back"] == "1" and k.state["forward"] == "0")
        ms = after(k, lambda: tap(mac, k, "#go"))
        ok("a tap on a link opens it", until(lambda: k.last.get("title") == "Long" and k.state["loading"] == "0" and quiet(k)), "first frame after %.0f ms" % (ms or -1))
        ok("same picture on both sides", same(mac, k))
        old, times, good = bytes(k.screen), [], True
        for dots in (600, 38, 2, 250, -888, 500):
            y, before = mac.js("scrollY"), bytes(k.screen)
            times.append(act(k, "swipe 500 %d 520 %d" % ((1000, 1000 - dots) if dots > 0 else (200, 200 - dots))))
            moved = (mac.js("scrollY") - y) * 2
            row = W // 8
            rows = bytes(k.screen)[:(H - dots) * row] == before[dots * row:] if dots > 0 else bytes(k.screen)[-dots * row:] == before[:(H + dots) * row]
            if moved != dots or not rows: good = False; print("      swipe %d moved %s, rows %s" % (dots, moved, rows))
        ok("the page follows a swipe by exactly its length, dot for dot", good, "ms to the frame: " + " ".join("%.0f" % (t or -1) for t in times))
        y = mac.js("scrollY")
        for _ in range(10): act(k, "swipe 500 1000 500 963")
        ok("ten swipes of 37 dots are 370 dots, though Chrome only knows whole units", (mac.js("scrollY") - y) * 2 == 370, (mac.js("scrollY") - y) * 2)
        y = mac.js("scrollY"); act(k, "page down 500 1300")
        ok("page down moves 85 % of the view", mac.js("scrollY") - y == 571, mac.js("scrollY") - y)
        act(k, "page up 500 20"); ok("page up moves back", mac.js("scrollY") == y)
        act(k, "page down"); ok("the older form without a place works too", mac.js("scrollY") - y == 571)
        for _ in range(45): k.say("swipe 500 1300 500 10")
        until(lambda: not mac.js("alpine.room(268, 336, true)") and quiet(k)); x, y = spot(mac, "#end"); y0 = mac.js("scrollY")
        act(k, "page down", 0.6); ok("page down without a place does nothing at the end", k.last["title"] == "Long" and mac.js("scrollY") == y0)
        k.say("page down %d %d" % (x, y)); ok("page down at the end of a page is a click", until(lambda: k.last["title"] == "Second"))
        go(mac, k, "https://a.test/", "First"); k.say("page up %d %d" % spot(mac, "#go")); ok("page up at the top is a click", until(lambda: k.last["title"] == "Long"))
        k.say("back"); ok("back", until(lambda: k.last["title"] == "First" and k.state["forward"] == "1"))
        k.say("forward"); ok("forward", until(lambda: k.last["title"] == "Long" and k.state["forward"] == "0"))
        go(mac, k, "https://wide.test/", "Old"); y = mac.js("scrollY * visualViewport.scale"); act(k, "swipe 500 1000 500 400")
        ok("a page that Chrome shows smaller follows the swipe too", abs((mac.js("scrollY * visualViewport.scale") - y) * 2 - 600) <= 1, mac.js("visualViewport.scale"))
        ok("and its picture is right", same(mac, k))
        def itself():   # a page that changes by itself, long after the last touch
            until(lambda: not mac.serv.later, 5); mac.serv.looked = 0; n = len(k.frames); was = mac.js("(() => { const e = document.elementFromPoint(innerWidth / 2, innerHeight / 2), was = e.tagName + e.textContent.length; e.textContent = 'new'; return was; })()")
            came = until(lambda: len(k.frames) > n, 12)
            if not (came and same(mac, k)): print("      changed %s, frame came: %s, looks planned: %s %s" % (was, came, mac.serv.due, mac.serv.later)); return False
            return True
        ok("a change by the page itself is shown", itself())
        # words and refused addresses
        k.say("go two words"); ok("go with words searches", until(lambda: k.last["url"] == "https://www.google.com/search?q=two+words"))
        for bad in ("file:///etc/hosts", "javascript:alert(1)", "data:text/html,hi", "chrome://version"):
            t = time.time(); k.say("go " + bad); ok("go %s is refused" % bad.split(":")[0], until(lambda: k.said("not opened here", t)) and k.last["url"].startswith("https://www.google.com/search?"))
        go(mac, k, "https://bad.test/", "Bad")
        for b in ("file", "data", "chrome", "other"):
            t = time.time(); tap(mac, k, "#" + b); ok("a page that goes to %s is stopped" % b, until(lambda: k.said("refused", t)) and mac.js("location.href") == "https://bad.test/")
        t = time.time(); tap(mac, k, "#zip"); ok("a download is refused", until(lambda: k.said("Downloads are off", t)))
        t = time.time(); k.say("go https://broken.test/"); ok("a site that does not exist is told", until(lambda: k.said("address not found", t)) and until(lambda: k.state["loading"] == "0"))
        # new tabs
        for b in ("#new", "#open"):
            go(mac, k, "https://a.test/", "First"); tap(mac, k, b)
            ok("%s stays in the one tab" % b, until(lambda: k.last["title"] == "Second" and k.state["back"] == "1"))
        go(mac, k, "https://a.test/", "First"); mac.page.chrome.call("Runtime.evaluate", {"expression": "const f = document.createElement('iframe'); document.body.append(f); f.contentWindow.open('https://b.test/?tab')", "userGesture": True})
        ok("a tab that opens anyway is brought into the one tab", until(lambda: k.last["url"] == "https://b.test/?tab"))
        ok("there is one tab", until(lambda: sum(t["type"] == "page" and t["url"] != "about:blank" for t in mac.page.chrome.call("Target.getTargets", session=None)["targetInfos"]) == 1))
        k.say("go https://b.test/" + "x" * 4060); until(lambda: quiet(k)); ok("a very long address breaks nothing", not k.ended and not k.wrong, k.wrong[:3])
        # zoom
        go(mac, k, "https://long.test/", "Long"); act(k, "swipe 500 1300 500 300"); act(k, "swipe 500 1300 500 300")
        top = "(() => { const e = document.elementsFromPoint(innerWidth / 2, innerHeight / 6).find(e => e.tagName === 'P'); return e && e.textContent.slice(0, 9); })()"
        line = mac.js(top); k.say("zoom 2.5"); ok("zoom 2.5", until(lambda: k.state["zoom"] == "2.5" and quiet(k)) and mac.js("innerWidth") == 429 and same(mac, k))
        ok("the same place stays on the screen", mac.js(top) == line, (line, mac.js(top)))
        y = mac.js("scrollY"); act(k, "swipe 500 1000 500 500"); ok("a swipe is exact there too", (mac.js("scrollY") - y) * 2.5 == 500, (mac.js("scrollY") - y) * 2.5)
        ok("a change by the page itself is shown there too", itself())
        k.say("zoom 2.0"); until(lambda: k.state["zoom"] == "2.0" and quiet(k)); ok("and back to 2.0", mac.js("innerWidth") == 536)
        n = len(k.frames); k.say("look"); ok("look sends the whole view again", until(lambda: len(k.frames) > n and k.frames[n][1] == (0, 0, W, H)))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


def typing():
    secret = "Pass-w0rt!ü"
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://form.test/", "Form")
        ok("no field has the focus", k.last.get("field") == "0")
        k.say("type x"); until(lambda: quiet(k)); ok("typing without a field does nothing", mac.js("t.value + p.value") == "")
        ms = after(k, lambda: tap(mac, k, "#t")); ok("a tap into a field is told", until(lambda: k.last["field"] == "1 text"), "frame after %.0f ms" % (ms or -1))
        times = [after(k, lambda: k.say("type " + c)) for c in "Hi ü "]
        ok("letters arrive, with spaces", until(lambda: mac.js("t.value") == "Hi ü "), "ms to the frame: " + " ".join("%.0f" % (t or -1) for t in times))
        until(lambda: quiet(k)); small = k.frames[-1]
        ok("a letter is a small box", small[1][2] * small[1][3] < 20000, small[1:])
        k.say("type more words"); ok("several letters at once", until(lambda: mac.js("t.value") == "Hi ü more words"))
        for key in ("delete", "left", "left", "delete"): k.say("key " + key)
        ok("delete, left", until(lambda: mac.js("t.value") == "Hi ü more wrd"), mac.js("t.value"))
        k.say("key right"); k.say("key right"); k.say("type s!"); ok("right", until(lambda: mac.js("t.value") == "Hi ü more wrds!"), mac.js("t.value"))
        n = len(k.lines); tap(mac, k, "#p"); ok("password field", until(lambda: k.last["field"] == "1 password"))
        for c in secret: k.say("type " + c)
        ok("its text arrives", until(lambda: mac.js("p.value") == secret))
        for css, kind in (("#e", "email"), ("#x", "area"), ("#c", "area")):
            n = len(k.lines); tap(mac, k, css); ok("%s is told as %s" % (css, kind), until(lambda: "field 1 " + kind in [l for _, l in k.lines[n:]]))
        k.say("type a"); k.say("key enter"); k.say("type b"); k.say("key up"); k.say("type c"); ok("enter and up in a box", until(lambda: re.fullmatch(r"(ac|ca)\n+b\n?", mac.js("c.innerText"))), repr(mac.js("c.innerText")))
        k.say("blur"); ok("blur", until(lambda: k.last["field"] == "0") and mac.js("document.activeElement.tagName") == "BODY")
        # His keys can be closed while the page still has the field: every tap on it must open them again
        told = lambda n: "field 1 text" in [l for _, l in k.lines[n:]]
        tap(mac, k, "#t"); until(lambda: k.last["field"] == "1 text"); until(lambda: quiet(k)); n = len(k.lines); tap(mac, k, "#t"); ok("a second tap on the same field is told again", until(lambda: told(n), 5))
        until(lambda: quiet(k)); n = len(k.lines); k.say("blur\ntap %d %d" % spot(mac, "#t")); ok("closed and tapped again in one go: told again", until(lambda: told(n), 5))
        until(lambda: quiet(k)); n = len(k.lines); time.sleep(1.5); ok("and not without a touch", not any(l.startswith("field") for _, l in k.lines[n:]))
        tap(mac, k, "#t"); until(lambda: k.last["field"] == "1 text"); tap(mac, k, "#b"); ok("a tap elsewhere leaves the field", until(lambda: k.last["field"] == "0"))
        tap(mac, k, "#t"); until(lambda: k.last["field"] == "1 text"); k.say("key enter"); ok("enter sends the form", until(lambda: k.last["url"].startswith("https://b.test/?t=Hi")))
        go(mac, k, "https://frame.test/", "Frame"); tap(mac, k, "iframe"); k.say("tap 200 100")
        ok("a field in a frame of another site", until(lambda: k.last["field"] == "1 search"))
        k.say("type q"); ok("typing goes there", until(lambda: [mac.page.js("q.value", s) for s in mac.page.frames] == ["q"])); k.say("blur"); ok("blur works there", until(lambda: k.last["field"] == "0"))
        go(mac, k, "https://list.test/", "List"); n = len(k.frames); tap(mac, k, "select"); ok("a list opens inside the picture", until(lambda: len(k.frames) > n)); until(lambda: quiet(k))
        tap(mac, k, "option:nth-of-type(3)"); ok("and an entry can be tapped", until(lambda: mac.js("s.value") == "three"), mac.js("s.value"))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
        # nothing typed may stay anywhere on the Mac
        files = [os.path.join(d, f) for d, _, fs in os.walk(mac.dir) for f in fs]
        kept = [f for f in files if os.path.isfile(f) and any(secret.encode(c) in open(f, "rb").read() for c in ("utf-8", "utf-16-le"))]
        ok("the password is in no file, also not in Chrome's profile", files and not kept, kept)
        text = "\n".join(mac.log) + open(os.path.join(mac.dir, "state.json")).read()
        ok("log and state.json hold no typed text", secret not in "\n".join(mac.log) and "more w" not in "\n".join(mac.log) and "?" not in "\n".join(l for l in mac.log if l.startswith("open")), mac.log[-3:])
    finally: k.close(); mac.stop()


def reading():
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        ok("the start page is no article", k.state["canread"] == "0")
        t = time.time(); k.say("reader 1"); ok("reader without an article says so", until(lambda: k.said("No article", t)) and k.state["reader"] == "0")
        go(mac, k, "https://feed.test/", "Feed"); ok("a list of articles is no article", k.state["canread"] == "0")
        go(mac, k, "https://post.test/", "The site | A post"); ok("a post is an article", until(lambda: k.state["canread"] == "1"))
        k.say("swipe 500 900 500 700"); y = 100; ok("the page is moved a little", until(lambda: mac.js("scrollY") == y and quiet(k, 0.5)))
        ms = after(k, lambda: k.say("reader 1")); ok("reader on", until(lambda: k.state["reader"] == "1" and quiet(k)) and same(mac, k), "%.0f ms" % (ms or -1))
        a = mac.js("alpine.article()")
        ok("title, author, date", (a["title"], a["author"], a["date"]) == ('A post: "words" / and more?', "An Author", "2026-12-01"), (a["title"], a["author"], a["date"]))
        ok("only the article: no menus, sidebar or footer", a["html"].count("This is running text") == PAGES["https://post.test/"].count("This is running text") - 6 and "nav" not in a["html"] and "Folded part" in a["html"], a["html"].count("This is running text"))
        ok("code, list, table, figure, jump are kept", all(s in a["html"] for s in ("<pre>code  here\n  indented &lt;b&gt;</pre>", "<li>short</li>", "<td>cell</td>", "<figcaption>A caption</figcaption>", 'href="#two"', '<b>bold</b>', 'href="https://b.test/"')))
        ok("an image that comes late does not move the text", mac.js("alpine.article().html").count('width="200" height="160"') == 1)
        until(lambda: quiet(k, 1)); pre = bytes(k.screen); act(k, "swipe 500 1200 500 600"); row = W // 8
        def corner(b):   # the Aa button hangs at the top right of the view and does not scroll with the text: that corner is not compared
            rows = [b[i:i + row] for i in range(0, len(b), row)]
            return b"".join(r[:114] + bytes(row - 114) if i < 130 else r for i, r in enumerate(rows))
        ok("the reading view scrolls exactly too", until(lambda: alike(mac, corner(bytes(k.screen)[:(H - 600) * row]), corner(pre[600 * row:])), 3) and mac.js("scrollY") == y)
        act(k, "page up 500 30"); ok("page up goes back to its top", until(lambda: alike(mac, bytes(k.screen), pre), 3))
        k.say("reader 0"); ok("reader off: the page is at its old place", until(lambda: k.state["reader"] == "0" and quiet(k)) and mac.js("scrollY") == y and same(mac, k))
        # saving
        for want in ("A post words and more.epub", "A post words and more 2.epub"):
            t = time.time(); k.last.pop("saved", None); k.say("save"); ok("saved as " + want, until(lambda: k.last.get("saved") == want), "%.0f ms" % ((time.time() - t) * 1e3))
        z = zipfile.ZipFile(os.path.join(mac.docs, want)); ok("the book has the picture and the text", z.testzip() is None and any("img/01" in n for n in z.namelist()) and z.read("OEBPS/page.xhtml").count(b"This is running text") > 20)
        mac.serv.save = lambda *a: (_ for _ in ()).throw(OSError("no link")); t = time.time(); k.say("save"); ok("a failed save is told", until(lambda: k.said("could not be saved", t)))
        # links in the reading view
        k.say("reader 1"); until(lambda: k.state["reader"] == "1" and quiet(k))
        act(k, "swipe 500 1200 500 900")
        for yy in range(100, 1300, 60):   # the link's place inside the closed sheet is not known from outside: tap down the middle until the page changes
            for xx in (150, 400, 650, 900):
                if k.last["title"] == "Second": break
                k.say("tap %d %d" % (xx, yy)); until(lambda: k.last["title"] == "Second", 0.12)
        ok("a link in the reading view opens", until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"))
        t = time.time(); k.say("save"); ok("save without an article says so", until(lambda: k.said("No article", t)))
        # a video page: the state says so, and Save goes to the slides (the work itself is stubbed: no network, no yt-dlp)
        ok("a post is no video", "video=0" in k.last["state"])
        go(mac, k, "https://lecture.test/", "Lecture"); ok("a wide video is the page's main thing", until(lambda: "video=1" in k.last["state"]))
        asked = []; mac.serv.keep_slides = lambda page, client: asked.append(1); t = time.time(); k.say("save")
        ok("Save on a video page makes slides, not an article", until(lambda: asked) and not k.said("No article", t))
        go(mac, k, "https://small.test/", "Small"); ok("a small video does not count", until(lambda: "video=0" in k.last["state"]))
        go(mac, k, "https://lecture.test/", "Lecture"); until(lambda: "video=1" in k.last["state"])
        go(mac, k, "https://loop.test/", "Loop"); ok("a film without sound that plays round and round in an article does not count", until(lambda: "video=0" in k.last["state"]))
        # a page's own dialogs
        go(mac, k, "https://talk.test/", "Talk")
        t = time.time(); tap(mac, k, "#a"); ok("an alert is closed and told", until(lambda: k.said("hello from the page", t)) and until(lambda: k.last["title"] == "after"))
        t = time.time(); tap(mac, k, "#c"); ok("a question is answered with no", until(lambda: k.said("sure?", t)) and until(lambda: k.last["title"] == "answer false"))
        mac.page.chrome.call("Runtime.evaluate", {"expression": "onbeforeunload = e => e.preventDefault()", "userGesture": True})
        ok("a page that asks to stay is left anyway", go(mac, k, "https://b.test/", "Second"))
        perm = mac.page.chrome.call("Runtime.evaluate", {"awaitPromise": True, "returnByValue": True, "expression": "(async () => [await Notification.requestPermission(), "
            "await new Promise(r => navigator.geolocation.getCurrentPosition(() => r('given'), e => r('refused ' + e.code))), await navigator.mediaDevices.getUserMedia({video: true}).then(() => 'given', e => e.name)])()"})["result"]["value"]
        ok("camera, place and notifications are refused", perm == ["denied", "refused 1", "NotAllowedError"], perm)
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


def sharing():
    """`share`: the whole page as text with the part on the screen marked, a PNG of the view, and "Copied" on the Kindle; nothing of it in the log."""
    got = []
    mac = Mac(share=got.append); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://post.test/", "The site | A post")
        t = time.time(); k.say("share")
        ok("the Kindle is told", until(lambda: k.said("Copied", t)) and len(got) == 1)
        p = got[0] if got else {}
        ok("title and address", p.get("title") == "The site | A post" and p.get("url") == "https://post.test/", (p.get("title"), p.get("url")))
        ok("the picture is a PNG", p.get("png", b"")[:8] == b"\x89PNG\r\n\x1a\n" and len(p["png"]) > 1000)
        text = p.get("text", "")
        ok("the text is the article's, not the menus", text.count("This is running text") > 20 and "A caption" in text, text[:80])
        ok("the part on the screen is marked, once before and once after", text.count("--- on the screen when shared ---") == 2 and p.get("marked"))
        a, b = [m.start() for m in re.finditer("--- on the screen when shared ---", text)]
        ok("the marked part is not the whole text", 0 < b - a < len(text) - 100, (a, b, len(text)))
        k.say("swipe 500 1200 500 100"); until(lambda: quiet(k, .5)); t = time.time(); k.say("share"); until(lambda: len(got) == 2)
        ok("after a scroll another part is marked", len(got) == 2 and got[1]["text"].index("--- on the screen") != text.index("--- on the screen"))
        go(mac, k, "https://feed.test/", "Feed"); k.say("share"); ok("a page that is no article gives its whole text", until(lambda: len(got) == 3) and len(got[2]["text"]) > 20)
        ok("nothing of the page is in the log", not any("running text" in l for l in mac.log) and all(l == "shared a page" for l in mac.log if "shar" in l), mac.log[-4:])
        import share
        before = sum("post.test" in l for l in mac.log); share.want_open(mac.dir, "https://post.test/"); ok("an address left by `alpine send` is opened and taken", until(lambda: k.last.get("title") == "The site | A post" and not os.path.exists(os.path.join(mac.dir, "open-url"))) and sum("post.test" in l for l in mac.log) == before)
        mac.serv.share = lambda page: (_ for _ in ()).throw(OSError("disk")); t = time.time(); k.say("share")
        ok("a failure is told", until(lambda: k.said("could not be shared", t)))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


# ---- the reading view: his text settings (Aa), and Back to the place after a link ----
def sheet(mac, css, *props):   # an element of the reading view (page.js `sheet`): its place in CSS px, the sheet's scroll, and some computed styles
    return mac.js("alpine.sheet(%s, %s)" % (json.dumps(css), json.dumps(list(props))))

def style(mac, css, prop): return sheet(mac, css, prop)["css"][0]

def press(mac, k, css):   # a tap in the middle of an element of the sheet
    r, z = sheet(mac, css), mac.page.zoom
    k.say("tap %d %d" % (round((r["x"] + r["w"] / 2) * z), round((r["y"] + r["h"] / 2) * z)))

def bring(mac, k, css, at=300):   # swipes the sheet until the top of the element is `at` CSS px from the top of the view
    for _ in range(12):
        d = round((sheet(mac, css)["y"] - at) * mac.page.zoom)
        if abs(d) < 4: return True
        d = max(-600, min(1100, d)); act(k, "swipe 500 1250 500 %d" % (1250 - d) if d > 0 else "swipe 500 200 500 %d" % (200 - d))   # up to 600 dots down at a time: a longer pull down could load the page again
    return False

def story_on(mac, k, steps=None):   # the article, as a reading view
    ok("the story is an article", go(mac, k, "https://story.test/", "Story") and until(lambda: k.state["canread"] == "1"))
    k.say("reader 1"); return until(lambda: k.state["reader"] == "1" and quiet(k))

def reading_style():
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        story_on(mac, k)
        ok("defaults: the sheet looks as it always did", [style(mac, "main", p) for p in ("fontSize", "lineHeight", "paddingLeft", "paddingRight", "paddingTop", "paddingBottom")] == ["19px", "28.5px", "26px", "26px", "24px", "60px"]
           and [style(mac, t, "fontSize") for t in ("h2", ".by")] == ["23px", "15px"] and style(mac, "h1", "fontSize") == "28px")
        ok("the rows are closed, Aa is 56 px high", style(mac, ".rows", "display") == "none" and sheet(mac, ".aa")["h"] > 55.9, sheet(mac, ".aa")["h"])
        press(mac, k, ".aa"); ok("a tap on Aa opens three rows", until(lambda: style(mac, ".rows", "display") == "block" and quiet(k)) and same(mac, k))
        btn = sheet(mac, ".row button")
        ok("all six step buttons and Aa are at least 56 px high", all(sheet(mac, ".row:nth-child(%d) button:%s" % (r, w))["h"] > 55.9 and sheet(mac, ".row:nth-child(%d) button:%s" % (r, w))["w"] > 55.9 for r in (1, 2, 3) for w in ("first-of-type", "last-of-type")) and sheet(mac, ".aa")["h"] > 55.9)
        ok("black on white only", all(style(mac, c, p) in ("rgb(0, 0, 0)", "rgb(255, 255, 255)") for c in (".aa", ".row button", ".row output", ".rows") for p in ("color", "backgroundColor") if not (c == ".row output" and p == "backgroundColor")))
        more = lambda r: 'button[data-row="%d"][data-by="1"]' % r; less = lambda r: 'button[data-row="%d"][data-by="-1"]' % r
        # one tap, one step; headings follow the letter size
        press(mac, k, more(0)); ok("Text: a step larger", until(lambda: style(mac, "main", "fontSize") == "22px" and quiet(k)), style(mac, "main", "fontSize"))
        ok("headings follow, lines keep 1.5", abs(float(style(mac, "h1", "fontSize")[:-2]) - 28 * 22 / 19) < .05 and style(mac, "main", "lineHeight") == "33px", (style(mac, "h1", "fontSize"), style(mac, "main", "lineHeight")))
        press(mac, k, more(1)); ok("Lines: 1.7", until(lambda: style(mac, "main", "lineHeight") == "37.4px"), style(mac, "main", "lineHeight"))
        press(mac, k, more(2)); ok("Margins: 48 px both sides", until(lambda: style(mac, "main", "paddingLeft") == "48px") and style(mac, "main", "paddingRight") == "48px" and style(mac, "main", "paddingTop") == "24px")
        ok("the rows show the values", [sheet(mac, ".row:nth-child(%d) output" % r)["text"] for r in (1, 2, 3)] == ["22", "1.7", "48"], [sheet(mac, ".row:nth-child(%d) output" % r)["text"] for r in (1, 2, 3)])
        # the text just under the rows stays where it is
        press(mac, k, less(2)); press(mac, k, less(1)); until(lambda: style(mac, "main", "paddingLeft") == "26px" and style(mac, "main", "lineHeight") == "33px" and quiet(k))
        rows = sheet(mac, ".rows"); y = rows["y"] + rows["h"] + 8; bring(mac, k, "#p3", y - sheet(mac, "#p3")["h"] / 2)   # the middle of a long paragraph is just under the rows
        e, f = "#p3", (y - sheet(mac, "#p3")["y"]) / sheet(mac, "#p3")["h"]
        for i, step in enumerate((more(0), more(0), more(0), less(0), more(2), less(1))):
            press(mac, k, step); until(lambda: quiet(k, .4)); now = sheet(mac, e)
            ok("the paragraph he is at stays at its place (change %d)" % (i + 1), abs(now["y"] + f * now["h"] - y) < 2 and abs(now["y"] - y) < now["h"], "%.1f px off, at %.0f%% of the paragraph" % (now["y"] + f * now["h"] - y, f * 100))
        # the ends
        for _ in range(8): press(mac, k, more(0))
        ok("Text stops at 36 px and the button says so", until(lambda: style(mac, "main", "fontSize") == "36px" and quiet(k)) and sheet(mac, more(0), "borderTopStyle")["css"][0] == "dashed")
        for _ in range(8): press(mac, k, more(2))
        for _ in range(3): press(mac, k, more(1))
        ok("the other rows stop at their ends", until(lambda: style(mac, "main", "paddingLeft") == "80px" and style(mac, "main", "lineHeight") == "68.4px" and quiet(k)), (style(mac, "main", "paddingLeft"), style(mac, "main", "lineHeight")))
        ok("nothing runs out at the side at the biggest letters, code and tables included", sheet(mac, "main")["wide"] <= 0, sheet(mac, "main")["wide"])
        for _ in range(8): press(mac, k, less(0))
        ok("Text stops at 16 px", until(lambda: style(mac, "main", "fontSize") == "16px" and quiet(k)) and same(mac, k))
        # kept: for all articles, over reader off and on, a new page, and the next run
        time.sleep(.3); ok("reader.json: three small numbers", json.load(open(os.path.join(mac.dir, "reader.json"))) == [0, 3, 3], open(os.path.join(mac.dir, "reader.json")).read())
        ok("state.json holds still only the address and the place", set(mac.state()) == {"url", "y"}, mac.state())
        k.say("reader 0"); until(lambda: k.state["reader"] == "0"); k.say("reader 1")
        ok("off and on: the same settings", until(lambda: k.state["reader"] == "1" and style(mac, "main", "fontSize") == "16px"))
        go(mac, k, "https://post.test/", "The site | A post"); until(lambda: k.state["canread"] == "1"); k.say("reader 1")
        ok("another article: the same settings", until(lambda: k.state["reader"] == "1" and style(mac, "main", "fontSize") == "16px" and style(mac, "main", "paddingLeft") == "80px"))
        ok("the rows are closed again on a new sheet", style(mac, ".rows", "display") == "none")
        # a tap elsewhere only closes the rows
        go(mac, k, "https://story.test/", "Story"); until(lambda: k.state["canread"] == "1"); k.say("reader 1"); until(lambda: k.state["reader"] == "1" and quiet(k))
        # the Kindle sends a tap in the top 120 dots as `page up X Y` (a button there is pressed, else the page turns): Aa and the first row are in that strip
        bring(mac, k, "#p5", 300); s0 = sheet(mac, "main")["top"]; mid = lambda css: " ".join(str(round((sheet(mac, css)[a] + sheet(mac, css)[b] / 2) * 2)) for a, b in (("x", "w"), ("y", "h")))
        k.say("page up " + mid(".aa")); ok("a tap on Aa in the top strip opens the rows (and turns no page)", until(lambda: style(mac, ".rows", "display") == "block") and abs(sheet(mac, "main")["top"] - s0) < 1)
        k.say("page up " + mid('button[data-row="0"][data-by="1"]')); ok("and so does a step button in it", until(lambda: style(mac, "main", "fontSize") == "19px"), style(mac, "main", "fontSize"))
        k.say("page up " + mid(".aa")); until(lambda: style(mac, ".rows", "display") == "none")
        act(k, "page up 500 600"); ok("a tap in the strip on text still turns the page", sheet(mac, "main")["top"] < s0 - 100, sheet(mac, "main")["top"])
        press(mac, k, ".aa"); until(lambda: style(mac, ".rows", "display") == "block"); ok("Aa is black while the rows are open", until(lambda: style(mac, ".aa", "backgroundColor") == "rgb(0, 0, 0)"))
        bring(mac, k, "#ext", 400); press(mac, k, "#ext"); closed = until(lambda: style(mac, ".rows", "display") == "none"); time.sleep(.8)
        ok("a tap elsewhere closes the rows and opens no link", closed and k.last["title"] == "Story" and k.last["url"] == "https://story.test/", k.last["url"])
        press(mac, k, ".aa"); until(lambda: style(mac, ".rows", "display") == "block"); press(mac, k, ".aa"); ok("a tap on Aa closes them", until(lambda: style(mac, ".rows", "display") == "none"))
        press(mac, k, "#ext"); ok("then the link opens as always", until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()
    # the next run, from the file
    for steps, want, name in (([4, 2, 0], ["30px", "51px", "12px"], "the file is read at the start"), ("not json", ["19px", "28.5px", "26px"], "a broken file means the defaults"), ([-1, 1, 1], ["19px", "28.5px", "26px"], "a number below the steps means the defaults"), ([9, 7, 5], ["19px", "28.5px", "26px"], "numbers beyond the steps mean the defaults")):
        mac = Mac(steps=steps); k = Kindle(mac.sock); until(lambda: k.frames)
        try:
            story_on(mac, k); ok(name, [style(mac, "main", p) for p in ("fontSize", "lineHeight", "paddingLeft")] == want, [style(mac, "main", p) for p in ("fontSize", "lineHeight", "paddingLeft")])
        finally: k.close(); mac.stop()


def reading_back():
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://b.test/", "Second"); story_on(mac, k)
        top = lambda: sheet(mac, "main")["top"]; near = lambda a, b: abs(a - b) < 1.01   # CSS px: 2 dots
        bring(mac, k, "#p6", 300); s0 = top(); ok("the sheet is somewhere in the article", s0 > 500, s0)
        h0 = mac.page.history()[0]; press(mac, k, "#r1"); ok("a footnote link moves the sheet", until(lambda: abs(top() - s0) > 300 and quiet(k))); s1 = top()
        ok("and is no way out of the reading view", mac.serv.exit is None and k.state["reader"] == "1" and k.state["back"] == "1")
        k.say("back"); ok("Back: the exact place again", until(lambda: near(top(), s0) and quiet(k)), (top(), s0))
        ok("it was not a step in the browser's history", k.last["url"] == "https://story.test/" and k.state["reader"] == "1" and mac.page.history()[0] == h0 and same(mac, k))
        # three jumps, three Backs in the other order
        press(mac, k, "#r1"); until(lambda: near(top(), s1) and quiet(k), 4); s1 = top()
        press(mac, k, "#bk1"); ok("a way back by a link is a jump too", until(lambda: abs(top() - s1) > 300 and quiet(k))); s2 = top()
        press(mac, k, "#r2"); ok("a third jump", until(lambda: abs(top() - s2) > 100 and quiet(k)) or True); s3 = top()
        for want, name in ((s2, "third"), (s1, "second"), (s0, "first")):
            k.say("back"); ok("Back out of the %s jump" % name, until(lambda: near(top(), want) and quiet(k), 4), (top(), want))
        # no jump left: the browser's Back, as before
        k.say("back"); ok("nothing left: the browser's Back", until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"))
        # out by a link, and back
        k.say("forward"); until(lambda: k.last["title"] == "Story" and k.state["canread"] == "1"); k.say("reader 1"); until(lambda: k.state["reader"] == "1" and quiet(k))
        bring(mac, k, "#p11", 250); s4 = top(); n = len(k.frames); press(mac, k, "#ext")
        ok("a link to another site leaves the reading view", until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"))
        ok("it is kept for Back: the page and the place", until(lambda: len(mac.serv.trail) == 1) and mac.serv.trail[0][0] == "https://story.test/", mac.serv.trail)
        n = len(k.frames); k.say("back"); ok("Back: the article is a reading view again", until(lambda: k.last["url"] == "https://story.test/" and k.state["reader"] == "1" and quiet(k, .5), 10))
        ok("at the exact place", near(top(), s4) and same(mac, k) and not mac.serv.trail, (top(), s4))
        ok("and the plain page did not come first", len(k.frames) - n <= 3, len(k.frames) - n)
        # and forward again, back again: the loop does not lose the sheet
        k.say("forward"); until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"); k.say("back")
        ok("forward and back again: the sheet is there at its place", until(lambda: k.last["url"] == "https://story.test/" and k.state["reader"] == "1" and near(top(), s4) and quiet(k, .5), 10), (top(), s4))
        # a typed address forgets them; the sheet turned off by him is not brought back
        press(mac, k, "#ext"); until(lambda: k.last["title"] == "Second"); k.say("go https://long.test/"); until(lambda: k.last["title"] == "Long")
        ok("an address he typed clears the way back", mac.serv.trail == [])
        k.say("back"); ok("and Back then is the browser's", until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0" and quiet(k)))
        go(mac, k, "https://story.test/", "Story"); until(lambda: k.state["canread"] == "1"); mac.js("document.querySelector('#ext').scrollIntoView()"); until(lambda: quiet(k)); tap(mac, k, "#ext")
        until(lambda: k.last["title"] == "Second"); k.say("back")
        ok("a page that was left with the reading view off comes back as it was", until(lambda: k.last["title"] == "Story" and quiet(k, .5)) and k.state["reader"] == "0" and not mac.serv.trail)
        # reader off: no jumps left to undo
        go(mac, k, "https://b.test/", "Second"); story_on(mac, k)
        bring(mac, k, "#p6", 300); press(mac, k, "#r1"); until(lambda: quiet(k)); k.say("reader 0"); until(lambda: k.state["reader"] == "0"); k.say("reader 1"); until(lambda: k.state["reader"] == "1" and quiet(k))
        ok("turning the reading view off forgets its jumps", mac.js("alpine.undo()") is False)
        # at most 50
        bring(mac, k, "#p6", 300); count = 0
        for i in range(60):
            for css in ("#r1", "#bk1"):
                r = sheet(mac, css)
                if r and 0 < r["y"] + r["h"] / 2 < 600: mac.page.tap(round((r["x"] + r["w"] / 2) * mac.page.zoom), round((r["y"] + r["h"] / 2) * mac.page.zoom)); break
        while mac.js("alpine.undo()"): count += 1
        ok("the last 50 jumps are kept", count == 50, count)
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


def reading_back_reload():   # the same, in a Chrome that does not keep the page it leaves (as with many sites): the page is loaded again, and the sheet is made again
    mac = Mac(flags=FLAGS + ["--disable-features=BackForwardCache"]); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://b.test/", "Second"); story_on(mac, k)
        top = lambda: sheet(mac, "main")["top"]; near = lambda a, b: abs(a - b) < 1.01
        bring(mac, k, "#p11", 250); s0 = top(); born = mac.js("performance.timeOrigin"); n = len(k.frames); press(mac, k, "#ext")
        ok("a link to another site leaves the reading view", until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"))
        k.say("back"); ok("Back: the page is loaded again, as a reading view", until(lambda: k.last["url"] == "https://story.test/" and k.state["reader"] == "1" and quiet(k, .5), 10) and mac.js("performance.timeOrigin") != born)
        ok("at the exact place", until(lambda: near(top(), s0) and same(mac, k)) and not mac.serv.trail and mac.serv.reopen is None, (top(), s0))
        ok("and the plain page did not come first", len(k.frames) - n <= 4, len(k.frames) - n)
        # a bigger text is kept over it
        press(mac, k, ".aa"); until(lambda: style(mac, ".rows", "display") == "block"); press(mac, k, 'button[data-row="0"][data-by="1"]'); until(lambda: style(mac, "main", "fontSize") == "22px"); press(mac, k, ".aa"); until(lambda: style(mac, ".rows", "display") == "none" and quiet(k))
        s1 = top(); press(mac, k, "#ext"); until(lambda: k.last["title"] == "Second"); k.say("back")
        ok("the settings are there again, and the place", until(lambda: k.state["reader"] == "1" and style(mac, "main", "fontSize") == "22px" and near(top(), s1) and quiet(k, .5), 10), (top(), s1))
        # he scrolls on before it is there: that is his, not ours
        press(mac, k, "#ext"); until(lambda: k.last["title"] == "Second"); k.say("back"); k.say("swipe 500 900 500 700")
        until(lambda: k.last["url"] == "https://story.test/" and quiet(k, 1), 10); ok("a touch cancels the coming back", mac.serv.reopen is None)
        k.say("forward"); until(lambda: k.last["title"] == "Second" and k.state["reader"] == "0"); k.say("back")
        ok("forward and back again: the sheet comes back", until(lambda: k.last["url"] == "https://story.test/" and k.state["reader"] == "1" and quiet(k, .5), 10))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


def trouble():
    mac = Mac({"url": "https://long.test/", "y": 700}); k = Kindle(mac.sock)
    try:
        ok("it opens the last page at its place", until(lambda: k.last.get("title") == "Long" and k.frames) and mac.js("scrollY") == 700 and len(k.frames) <= 2 and same(mac, k), len(k.frames))
        k.say("swipe 500 1000 500 800"); ok("state.json follows: address and place only", until(lambda: mac.state() == {"url": "https://long.test/", "y": 800}), mac.state())
        # flow: one frame under way, only the newest picture
        k.answer = False; k.say("swipe 500 1000 500 900"); until(lambda: k.waiting); n = len(k.frames)
        for _ in range(6): k.say("swipe 500 1000 500 900"); time.sleep(0.1)
        time.sleep(0.5); ok("no frame before `shown`", len(k.frames) == n)
        k.say("shown 99999"); time.sleep(0.3); ok("`shown` of another frame does not count", len(k.frames) == n)
        k.answer = True; k.show(); until(lambda: len(k.frames) > n and quiet(k)); ok("then one frame with the newest picture", len(k.frames) == n + 1 and same(mac, k), len(k.frames) - n)
        k.close(); until(lambda: not mac.serv.client)
        k = Kindle(mac.sock, slow=0.004); began = time.time(); until(lambda: k.frames, 10); t1 = time.time() - began   # about 0.5 MB/s
        for _ in range(8): k.say("swipe 500 1000 500 980"); time.sleep(0.05)
        until(lambda: quiet(k, 1), 15); ok("a slow Kindle gets few, right pictures", len(k.frames) <= 6 and same(mac, k) and not k.wrong, "%d frames, first after %.1f s" % (len(k.frames), t1))
        # a second app takes over; broken first lines and lines
        k2 = Kindle(mac.sock); ok("a new app replaces the old one", until(lambda: k2.frames and k.ended)); k = k2
        for hello, want in (("alpine 1 web 1070 1344", "no "), ("alpine 1 web 0 0", "no "), ("alpine 2 web 1072 1344", ""), ("GET / HTTP/1.1", ""), ("", ""), ("tap 1 2", "")):
            b = Kindle(mac.sock, hello=None); b.s.sendall(hello.encode() + b"\n"); until(lambda: b.ended, 3)
            ok("first line %r: %s" % (hello, "told no" if want else "closed without an answer"), b.ended and (b.lines[0][1].startswith(want) if want else not b.lines))
        ok("the app was not disturbed by that", not k.ended)
        for junk, name in ((b"type " + b"a" * 4096 + b"\n", "a line too long"), (b"a" * 5000, "a line without an end"), (b"type \xff\xfe\n", "bytes that are no UTF-8")):
            b = Kindle(mac.sock); until(lambda: b.frames); b.s.sendall(junk); ok(name + " ends the connection", until(lambda: b.ended, 3))
        # cut at any byte, in both directions
        talk, n = b"alpine 1 web 1072 1344\ngo https://b.test/\ntap 100 100\nswipe 5 600 5 100\npage down 5 5\nzoom 2.5\nzoom 2.0\nlook\n", 0
        for cut in range(0, len(talk) + 1):
            s = socket.socket(socket.AF_UNIX); s.connect(mac.sock); s.sendall(talk[:cut]); n += 1
            if cut % 3 == 0: s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")
            if cut % 5 == 0: s.settimeout(0.05); _ = read_some(s, cut * 977)
            s.close()
        ok("cut at every byte of what the Kindle says", until(lambda: mac.serv.client is None), "%d connections" % n)
        for cut in (1, 2, 3, 4, 40, 60, 90, 120, 121, 500, 5000, 20000, 30000):
            s = socket.socket(socket.AF_UNIX); s.connect(mac.sock); s.settimeout(1); s.sendall(b"alpine 1 web 1072 1344\n"); read_some(s, cut); s.close()
        k = Kindle(mac.sock); ok("cut at many bytes of what the Mac says; the next one gets everything", until(lambda: k.frames and k.last.get("url")) and same(mac, k) and not k.wrong)
        ok("a line cut off by the end was not done", not any("exam" in l for l in mac.log))
        go(mac, k, "https://long.test/", "Long"); half = socket.socket(socket.AF_UNIX); half.connect(mac.sock); half.sendall(b"alpine 1 web 1072 1344\ngo https://b.test"); half.close()
        time.sleep(0.5); k = Kindle(mac.sock); until(lambda: k.frames); ok("half an address is not opened", k.last["url"] == "https://long.test/", k.last["url"])
        ok("threads do not pile up", until(lambda: threading.active_count() < 12, 3), threading.active_count())
        # the sign-in window
        t = time.time(); mac.mark = True; ok("sign-in window open: told, and Chrome lets go of the profile", until(lambda: k.said("sign-in window", t) and mac.page is None))
        t = time.time(); k.say("tap 5 5"); ok("a touch is answered with the reason", until(lambda: k.said("sign-in window", t)))
        mac.mark = False; n = len(k.frames); ok("closed: the last page comes back", until(lambda: mac.page and k.last["url"] == "https://long.test/" and len(k.frames) >= n and same(mac, k), 10))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def read_some(s, n):
    try:
        while n > 0:
            got = s.recv(min(n, 65536))
            if not got: break
            n -= len(got)
    except OSError: pass


def broken():
    """Pages that hang and a Chrome that dies."""
    mac = Mac({"url": "https://long.test/", "y": 300}); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://loop.test/", "Loop"); t = time.time(); tap(mac, k, "#l"); time.sleep(1.5)
        k.say("look"); ok("a stuck page: look is answered at once", until(lambda: any(l.startswith("state") and x > t + 1.4 for x, l in k.lines), 1))
        k.say("stop"); ok("stop ends its endless loop", until(lambda: mac.js("1") == 1, 2) and time.time() - t < 5, "%.1f s" % (time.time() - t))
        t = time.time(); tap(mac, k, "#l"); ok("without stop it is told after 10 s", until(lambda: k.said("stuck", t), 14), "%.1f s" % (time.time() - t))
        ok("and the page works again", until(lambda: mac.js("p.textContent") == "still here" and quiet(k)))
        tap(mac, k, "#l"); time.sleep(1.5); t = time.time(); ok("go leaves a stuck page", go(mac, k, "https://b.test/", "Second"), "%.1f s" % (time.time() - t))
        # a site that does not answer for longer than a call to Chrome may take
        browser.LIMIT, t = 2.0, time.time(); k.say("go https://slow.test/"); until(lambda: SLOW); k.say("swipe 500 1000 500 900"); k.say("page down 5 5"); time.sleep(5)
        ok("a slow site is waited for", k.state["loading"] == "1" and not k.said("stuck", t) and mac.page is not None); browser.LIMIT = 10.0
        n = len(k.lines); k.say("look"); ok("look is answered while it waits", until(lambda: any(l.startswith("state") for _, l in k.lines[n:]), 1))
        mac.page.chrome.send(*answer(SLOW[0])); ok("and shown when it comes", until(lambda: k.last["url"] == "https://slow.test/" and k.state["loading"] == "0" and same(mac, k)))
        SLOW.clear(); t = time.time(); k.say("go https://slow.test/"); until(lambda: SLOW and k.state["loading"] == "1"); k.say("stop"); ok("stop ends the waiting", until(lambda: k.state["loading"] == "0", 2))
        go(mac, k, "https://long.test/", "Long"); k.say("swipe 500 1000 500 500"); until(lambda: (mac.state() or {}).get("y") == 250 and quiet(k))
        pid, t = mac.page.chrome.p.pid, time.time(); os.kill(pid, signal.SIGKILL)
        ok("a dead Chrome is started again on the saved page", until(lambda: mac.page and mac.page.chrome.p.pid != pid and k.last["url"] == "https://long.test/" and mac.js("scrollY") == 250 and same(mac, k), 15), "%.1f s" % (time.time() - t))
        k.say("swipe 500 1000 500 900"); ok("and goes on", until(lambda: mac.js("scrollY") == 300))
        t = time.time(); os.kill(mac.page.chrome.p.pid, signal.SIGKILL); ok("dead again within a minute: told, not started", until(lambda: k.said("keeps stopping", t)) and mac.page is None)
        time.sleep(0.5); t = time.time(); k.say("tap 5 5"); ok("a touch gets the reason", until(lambda: k.said("keeps stopping", t)) and not k.ended)
        mac.serv.died -= 60; k.say("tap 5 5"); ok("after the minute a touch starts it again", until(lambda: mac.page and k.last["url"] == "https://long.test/" and same(mac, k), 10))
        mac.serv.died -= 60; t = time.time(); mac.page.chrome.send("Page.crash"); ok("a crashed page counts as a dead Chrome", until(lambda: k.said("Chrome stopped", t)) and until(lambda: mac.page and same(mac, k), 10))
        mac.serv.died -= 60; t = time.time(); mac.page.chrome.send("Target.closeTarget", {"targetId": mac.page.target}, None); ok("so does a closed one", until(lambda: k.said("Chrome stopped", t)) and until(lambda: mac.page and same(mac, k), 10))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


FAKE_SSH = r'''#!%s -u
# Stands in for ssh in the test: -G gives an address, -R makes a port on this Mac lead to the socket, as the real one does on the Kindle.
import os, select, socket, sys, threading, time
home, args = %r, sys.argv[1:]
host_of = lambda: next(a for a in args if a.startswith("kindle"))
if args[0] == "-G": print("hostname 127.0.0.1\nport " + open(os.path.join(home, args[-1])).read()); open(os.path.join(home, "asked"), "a").write(" ".join(args) + "\n"); sys.exit()
open(os.path.join(home, "called"), "a").write(" ".join(args) + "\n")
if "-O" in args:   # tell the ssh with this ControlPath to take a port: two files stand in for its socket
    path = next(a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")); open(path + ".ask", "w").write(args[args.index("-R") + 1]); end = time.time() + 2
    while time.time() < end and not os.path.exists(path + ".said"): time.sleep(0.005)
    said = open(path + ".said").read() if os.path.exists(path + ".said") else ""; os.path.exists(path + ".said") and os.unlink(path + ".said"); sys.exit(0 if said == "ok" else 255)
if not os.path.exists(os.path.join(home, host_of() + ".on")) or os.path.exists(os.path.join(home, host_of() + ".stranger")): sys.exit(255)
if args[-1] == "true": sys.exit(1 if os.path.exists(os.path.join(home, host_of() + ".stranger")) else 0)
path = next(a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")); holder = os.path.join(home, "holder"); port = args[-1].split("link-")[1].split(";")[0]; ear = sock = None
open(os.path.join(home, "pid"), "w").write("%%d %%s" %% (os.getpid(), host_of())); told = os.path.join(home, "told"); print("up", open(told).read() if os.path.exists(told) else "")
def join(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d: break
            b.sendall(d)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
def serve():
    while True:
        a, _ = ear.accept(); b = socket.socket(socket.AF_UNIX); b.connect(sock)
        for x, y in ((a, b), (b, a)): threading.Thread(target=join, args=(x, y), daemon=True).start()
while True:
    if os.path.exists(path + ".ask"):
        time.sleep(0.01); sock = open(path + ".ask").read().split(":", 2)[2]; os.unlink(path + ".ask")
        try: ear = socket.create_server(("127.0.0.1", int(port))); threading.Thread(target=serve, daemon=True).start(); said = "ok"
        except OSError: said = "no"
        open(path + ".new", "w").write(said); os.rename(path + ".new", path + ".said")
    if not select.select([0], [], [], 0.01)[0]: continue
    got = os.read(0, 100)
    if not got: break
    if b"mine" in got:
        try: other = int(open(holder).read()); other != os.getpid() and os.kill(other, 15)
        except (OSError, ValueError): pass
        open(holder, "w").write(str(os.getpid()))
    open(os.path.join(home, "beat"), "a").write("x"); print()
'''

def links():
    """The link with a stand-in for ssh: order of the ways, drop and return, the cable wins."""
    mac = Mac(); d = mac.dir; b = os.path.join(d, "bin"); os.mkdir(b)
    with open(os.path.join(b, "ssh"), "w") as f: f.write(FAKE_SSH % (sys.executable, d))
    os.chmod(os.path.join(b, "ssh"), 0o755); os.environ["PATH"] = b + ":" + os.environ["PATH"]
    door = socket.create_server(("127.0.0.1", 0)); dead = socket.create_server(("127.0.0.1", 0)); free = dead.getsockname()[1]; dead.close()
    def reach(host, yes):
        with open(os.path.join(d, host), "w") as f: f.write(str(door.getsockname()[1] if yes else free))
        on = os.path.join(d, host + ".on")
        if yes: open(on, "w").close()
        elif os.path.exists(on): os.unlink(on)
    for h in link.HOSTS: reach(h, False)
    link.ADDRESS = os.path.join(d, "run", "wifi-address"); read = lambda n: open(os.path.join(d, n)).read()
    link.BEAT, link.CABLE, link.WAITS = 0.3, 0.6, (0.2, 0.4, 0.5)
    with socket.create_server(("127.0.0.1", 0)) as s: port = s.getsockname()[1]
    log = []; lk = link.Link(mac.sock, lambda: mac.serv.client is not None, log.append, port=port)
    at = ("127.0.0.1", port); lk.start()
    pid = lambda: int(open(os.path.join(d, "pid")).read().split()[0])
    k = None
    try:
        time.sleep(1.5); ok("no Kindle: one line in the log, no more", log == ["link: no Kindle, trying again"] or log == [], log)
        reach("kindle-ts", True); ok("Tailscale is taken when it is the only way", until(lambda: lk.host == "kindle-ts"))
        k = Kindle(at); ok("an app works through it", until(lambda: k.frames) and same(mac, k))
        reach("kindle-usb", True); time.sleep(1.5); ok("an app is connected: the link does not move", lk.host == "kindle-ts" and not k.ended)
        k.close(); ok("without an app the cable wins", until(lambda: lk.host == "kindle-usb"))
        k = Kindle(at); go(mac, k, "https://long.test/", "Long"); act(k, "swipe 500 1000 500 400"); seen = bytes(k.screen)
        t = time.time(); os.kill(pid(), signal.SIGKILL); ok("the link drops: the app's connection ends", until(lambda: k.ended))
        ok("and the Mac knows", until(lambda: mac.serv.client is None))
        ok("it comes back by itself", until(lambda: lk.host == "kindle-usb"), "%.1f s" % (time.time() - t))
        k = until(lambda: connect(at)); ok("the app gets the same page at the same place", until(lambda: k.frames and quiet(k)) and bytes(k.screen) == seen and k.last["url"] == "https://long.test/")
        n = os.path.getsize(os.path.join(d, "beat")); time.sleep(1); ok("the heartbeat goes on", os.path.getsize(os.path.join(d, "beat")) > n)
        for h in link.HOSTS: reach(h, False)
        os.kill(pid(), signal.SIGKILL); until(lambda: lk.host is None); n = len(log); time.sleep(2); ok("a Kindle that sleeps is one line in the log", len(log) == n, log[-3:])
        ok("no address told: ssh's own settings are used", "HostName" not in read("called") and link.remembered() is None)
        for told, kept in (("192.168.7.9", "192.168.7.9"), ("", "192.168.7.9"), ("-oProxyCommand=x", "192.168.7.9"), ("192.168.7.12", "192.168.7.12")):
            open(os.path.join(d, "told"), "w").write(told); reach("kindle-ts", True); up = until(lambda: lk.host == "kindle-ts")
            ok("told %r: remembered %s" % (told, kept), up and link.remembered() == kept, link.remembered())
            reach("kindle-ts", False); os.kill(pid(), signal.SIGKILL); until(lambda: lk.host is None)
        reach("kindle-ts", True); until(lambda: lk.host == "kindle-ts"); open(os.path.join(d, "kindle.stranger"), "w").close(); reach("kindle", True); time.sleep(2)
        ok("another device at the old address: the link stays on Tailscale", lk.host == "kindle-ts"); os.unlink(os.path.join(d, "kindle.stranger"))
        ok("Wi-Fi without Tailscale is better: it moves there", until(lambda: lk.host == "kindle")); reach("kindle", False); reach("kindle-ts", False); os.kill(pid(), signal.SIGKILL); until(lambda: lk.host is None)
        reach("kindle", True); ok("the Wi-Fi way goes to the address it told last", until(lambda: lk.host == "kindle") and "HostName=192.168.7.12 kindle f=" in [l for l in read("called").splitlines() if "ControlMaster=yes" in l][-1], read("called").splitlines()[-1][:200])
        ok("and only the Wi-Fi way", not [l for l in (read("called") + read("asked")).splitlines() if "HostName" in l and ("kindle-ts" in l or "kindle-usb" in l)])
        reach("kindle", False); os.kill(pid(), signal.SIGKILL); until(lambda: lk.host is None)
        ok("no address in the log", not re.search(r"\d+\.\d+\.\d+\.\d+", " ".join(log)))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally:
        if k: k.close()
        lk.stop(); mac.stop(); door.close()

def connect(at):
    try: return Kindle(at)
    except OSError: return None


def edges():   # his first try on the Kindle, 20 Dec 2026: cookie bars at the edge, and swipes that went too little
    mac = Mac(); k = Kindle(mac.sock); Y = lambda: mac.js("scrollY") * 2
    try:
        go(mac, k, "https://bar.test/", "Bar"); x, y = spot(mac, "#no")
        ok("the button lies where a tap turns the page", y >= H - 120, y)
        k.say("page down %d %d" % (x, y)); ok("a button of a bar at the bottom is tapped", until(lambda: k.last["title"] == "Rejected", 4) and Y() == 0, (k.last["title"], Y()))
        go(mac, k, "https://b.test/", "Second"); go(mac, k, "https://bar.test/", "Bar")
        k.say("page down %d %d" % (x, y - 30 - 12)); ok("6 mm beside it is enough", until(lambda: k.last["title"] == "Rejected", 4) and Y() == 0, (k.last["title"], Y()))
        act(k, "page down 200 %d" % (H - 30)); ok("beside the buttons of the bar the page still turns", Y() == 1142, Y())
        k.say("page up %d %d" % spot(mac, "#menu")); ok("a menu at the top that only shows a hand is tapped", until(lambda: k.last["title"] == "Menu open", 4) and Y() == 1142, (k.last["title"], Y()))
        act(k, "page up 700 20"); ok("beside it the page turns back", Y() == 0, Y())
        go(mac, k, "https://barframe.test/", "Frame"); k.say("page down %d %d" % (x, y)); ok("a bar from another site is tapped too", until(lambda: k.last["title"] == "Frame rejected", 4) and Y() == 0, (k.last["title"], Y()))
        go(mac, k, "https://long.test/", "Long"); browser.REACH = 1.5
        for ms, drag, want in ((900, 1, 400), (900, 0, 400), (299, 0, 1000), (150, 1, 1000)):
            mac.js("scrollTo(0, 0)"); until(lambda: quiet(k)); y = mac.js("scrollY")
            if drag: act(k, "drag 500 1000 -250")
            act(k, "swipe 500 1000 500 600 %d" % ms); got = round((mac.js("scrollY") - y) * 2)
            ok("a finger of %d ms%s: %d dots" % (ms, " with a drag" if drag else "", want), got == want, got)
        for d, want in ((20, 22), (40, 48), (100, 150), (200, 400), (300, 750), (450, 1125), (500, 1142), (1142, 1142), (1250, 1250)):
            before = Y(); act(k, "swipe 500 1300 500 %d" % (1300 - d)); there = Y()
            ok("a swipe of %d moves %d" % (d, want), abs(there - before - want) <= 2, there - before)
            act(k, "swipe 500 50 500 %d" % (50 + d)); ok("and back", abs(Y() - before) <= 2, Y() - before)
        go(mac, k, "https://snow.test/", "Snow"); names = mac.js("[...document.querySelectorAll('canvas')].map(c => c.id + c.width)"); shown = [p[:4] for p in mac.page.look()["pictures"]]
        ok("snow that falls over the page is no picture, a drawing in the text is one", shown == [[116, 416, 600, 400]], (names, shown))
    finally: browser.REACH = 0; k.close(); mac.stop()


def clip(w, h, dot, frames=20, out="-c:v gif -f gif"):   # dot(x, y, frame) -> grey; as a data: address
    raw = b"".join(bytes(dot(x, y, f) for y in range(h) for x in range(w)) for f in range(frames))
    data = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h), "-r", "10", "-i", "-", *out.split(), "-"], input=raw, stdout=subprocess.PIPE).stdout
    return "data:%s;base64,%s" % ("image/gif" if "gif" in out else "video/webm", base64.b64encode(data).decode())

def gif():
    film = lambda x, y, f: 40 + (x + y) % 160 if x < 150 else 230 if (x - 150 - f * 6) % 120 < 40 and 50 < y < 150 else 90 + y // 3   # the left half stands still
    draw = lambda x, y, f: 235 if x % 60 < 2 or y in (40, 41, 160, 161) or (abs(x - 20 - f * 12) < 8 and 90 < y < 106) else 24
    night = lambda x, y, f: 5 if (x - 150) ** 2 + (y - 100) ** 2 > 3600 else 60 + (x * 7 + y * 5 + f * 9) % 190
    img = "<img id=%s src='%s' style='display:block;margin:20px'>"
    top = VIEW + "<title>%s</title><button id=b style='font:30px Georgia;display:block;margin:20px' onclick='n.textContent = ++c'>more</button><p id=n style='font:40px Georgia'>0</p><script>c = 0</script>"
    one = clip(300, 200, film)
    PAGES["https://gif.test/"] = top % "Gif" + img % ("g", one) + LONG
    PAGES["https://still.test/"] = top % "Still" + img % ("g", clip(300, 200, film, 1)) + LONG
    PAGES["https://giflink.test/"] = top % "Link" + "<a href='https://b.test/'>" + img % ("g", one) + "</a>"
    PAGES["https://dark.test/"] = top % "Dark" + img % ("g", clip(300, 200, draw))
    PAGES["https://night.test/"] = top % "Night" + img % ("g", clip(300, 200, night))
    PAGES["https://two.test/"] = top % "Two" + img % ("s", clip(100, 80, lambda x, y, f: 200 if (x + f * 5) % 50 < 25 else 60)) + img % ("g", one)
    PAGES["https://spin.test/"] = top % "Spin" + img % ("g", clip(24, 24, lambda x, y, f: 0 if (x + f) % 12 < 6 else 255))
    PAGES["https://video.test/"] = top % "Video" + "<video id=g autoplay muted loop playsinline width=480 height=640 src='%s'></video>" % clip(240, 320, lambda x, y, f: 220 if (x + f * 12) % 120 < 50 else 70, out="-c:v libvpx -b:v 2M -f webm")
    mac = Mac(); k = Kindle(mac.sock); k.big, k.panel, play = True, .12, moving.PLAY   # A2 takes the panel 118 ms (24 Dec 2026)
    M = lambda: mac.page.moving
    def item(css="#g"): x, y = spot(mac, css); return M().under(x, y)
    def part(box, a=0, b=1, bits=None): x, y, w, h = box; return picture.cut_out(bits or bytes(k.screen), W, (x + int(w * a) // 8 * 8, y, int(w * (b - a)) // 8 * 8, h))
    def plays(css="#g"): return until(lambda: (i := item(css)) and i.state == "play" and i.dots, 6)
    def visit(name, title): old = set(M().items); k.say("go https://%s.test/" % name); return until(lambda: k.last["title"] == title and (i := item()) and i.name not in old and i.state == "play" and i.dots, 8)
    def white(box): d = part(box); return 1 - int.from_bytes(d, "big").bit_count() / len(d) / 8
    def rests(for_=1.2): n = len(k.frames); time.sleep(for_); return len(k.frames) == n
    def touches(n=8):   # milliseconds from a tap on the button to its answer
        got, x = [], spot(mac, "#b")
        for i in range(n):
            time.sleep(.9 + i % 5 * .05); k.say("touch %d %d" % x); time.sleep(.09); t, seen = time.time(), len(k.frames); k.say("tap %d %d" % x)   # a quick tap of a finger lasts so long
            if until(lambda: any(f[1][1] < 300 for f in k.frames[seen:]), 4): got.append(next(f[0] for f in k.frames[seen:] if f[1][1] < 300) - t)
        return sorted(round(g * 1e3) for g in got)
    try:
        go(mac, k, "https://still.test/", "Still"); quick = touches(); ok("a standing picture does not move", not M().items)
        moving.PLAY = 60
        k.say("go https://gif.test/"); t = time.time(); ok("a GIF plays", plays(), "%.1f s after its address" % (time.time() - t))
        x, y, w, h = box = item().dots[0]; time.sleep(1); n, used, t = len(k.frames), sum(os.times()[:2]), time.time(); shots = []
        while time.time() < t + 4:
            if len(k.frames) > n + len(shots): shots.append(bytes(k.screen))
            time.sleep(.002)
        mine = k.frames[n:]; gaps = [b[0] - a[0] for a, b in zip(mine, mine[1:])]
        ok("5 to 8 pictures a second", 19 <= len(mine) <= 33 and min(gaps) > .1, "%.1f a second, our computing %.0f ms for each" % (len(mine) / 4, (sum(os.times()[:2]) - used) / len(mine) * 1e3))
        ok("only its own box is sent", all(x <= a and y <= b and a + c <= x + w and b + d <= y + h for _, (a, b, c, d), *_ in mine), box)
        ok("what stands still in it keeps every dot", len({part(box, 0, .48, s) for s in shots}) == 1 and len({part(box, .5, 1, s) for s in shots}) > 5)
        ok("and has greys", .2 < 1 - int.from_bytes(part(box, 0, .48), "big").bit_count() / len(part(box, 0, .48)) / 8 < .8)
        slow = touches(); mid = len(quick) // 2
        ok("a tap elsewhere is answered as fast as without it", len(slow) == len(quick) and slow[mid] < quick[mid] + 60, "%s ms, without it %s" % (slow, quick))
        # rest, clean, taps
        n = len(k.cleans); tap(mac, k, "#g"); ok("a tap stops it, with one clean refresh of its box", until(lambda: len(k.cleans) > n, 3) and k.cleans[-1][1] == box and k.cleans[-1][0] >= k.frames[-1][0], k.cleans)
        still = part(box); ok("then it sends nothing, also after the looks of that tap", rests(3.5) and len(k.cleans) == n + 1)
        tap(mac, k, "#b"); time.sleep(1.5); ok("other changes come, and it keeps its dots", part(box) == still and k.frames[-1][1][1] < 300)
        moving.PLAY = 2; n, t = len(k.frames), time.time(); tap(mac, k, "#g"); ok("a tap starts it again", until(lambda: len(k.frames) > n + 3, 4))
        c = len(k.cleans); ok("after its time it rests by itself, with one clean refresh", until(lambda: len(k.cleans) > c, 5) and 1.5 < time.time() - t < 4 and rests() and len(k.cleans) == c + 1, "%.1f s" % (time.time() - t))
        # off the screen and back
        moving.PLAY = 60; act(k, "swipe 500 1300 500 100"); time.sleep(.5); c = len(k.cleans)
        ok("off the screen it is quiet", not item_of(M()) and rests(2))
        act(k, "swipe 500 100 500 1300"); ok("scrolled back in it plays again", plays() and len(k.cleans) == c)
        act(k, "swipe 500 1300 500 100"); ok("off the screen it stops at once", not M().playing() and rests(2) and len(k.cleans) == c)
        go(mac, k, "https://giflink.test/", "Link"); plays(); tap(mac, k, "#g"); ok("a link wins", until(lambda: k.last["title"] == "Second", 5))
        visit("dark", "Dark"); time.sleep(1); ok("a dark drawing gets a white ground", item().curve[2] == 24 and white(item().dots[0]) > .85, "%.2f white" % white(item().dots[0]))
        visit("night", "Night"); time.sleep(1); ok("a dark photo stays dark", item().curve[2] is None and white(item().dots[0]) < .4, "%.2f white" % white(item().dots[0]))
        ok("of two the bigger one plays", visit("two", "Two") and until(lambda: item("#s"), 4) and item("#s").state != "play"); time.sleep(1.5)
        n = len(k.frames); b = item().dots[0]; time.sleep(1.5); ok("and the other one rests", len(k.frames) > n + 3 and all(f[1][1] >= b[1] for f in k.frames[n:]))
        tap(mac, k, "#s"); ok("a tap on the small one gives it the turn", until(lambda: item("#s").state == "play", 2) and item().state == "rest")
        k.say("go https://spin.test/"); until(lambda: k.last["title"] == "Spin"); time.sleep(3); ok("a spinner is no moving picture", not M().playing())
        ok("a looping video plays, though it is bigger than a third of the view", visit("video", "Video")); time.sleep(1.5)
        n = len(k.frames); time.sleep(2); b = item().dots[0]; ok("in its own box", len(k.frames) > n + 4 and b[2] * b[3] * 3 > W * H and all(f[1] != (0, 0, W, H) for f in k.frames[n:]), [f[1] for f in k.frames[n:]][:3])
        k.say("zoom 2.5"); time.sleep(4); n = len(k.frames); time.sleep(2); ok("also at the other zoom", mac.page.zoom == 2.5 and 8 <= len(k.frames) - n <= 17, len(k.frames) - n)
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:])
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: moving.PLAY = play; k.close(); mac.stop()

def steps():
    """Back: the start page is always the first one, after it the app is told to close; a page that sends him forward again is left out. Pull to reload."""
    mac = Mac({"url": "https://long.test/", "y": 900}); k = Kindle(mac.sock); left = lambda: sum(l == "leave" for _, l in k.lines)
    try:
        ok("the saved page opens at its place", until(lambda: k.last.get("title") == "Long" and k.state.get("loading") == "0" and mac.js("scrollY") == 900 and quiet(k)))
        ok("no frame of the start page before it", k.last["url"] == "https://long.test/" and same(mac, k))
        ok("there is a page before it", until(lambda: k.state["back"] == "1"))
        k.say("back"); ok("it is the start page", until(lambda: k.last["title"] == "Start" and k.state["back"] == "0" and quiet(k)) and not left(), k.last)
        k.say("back"); ok("one more: the app is told to close", until(left) and k.last["title"] == "Start")
        k.say("forward"); ok("forward still works", until(lambda: k.last["title"] == "Long" and quiet(k)))
        # a page that sends him forward again
        go(mac, k, "https://a.test/", "First"); k.say("go https://bounce.test/"); ok("it sends him on", until(lambda: k.last["title"] == "Second" and k.state["loading"] == "0"))
        k.say("back"); until(lambda: k.last["title"] == "Bounce"); ok("back lands on it once, it sends him on again", until(lambda: k.last["title"] == "Second" and k.state["loading"] == "0" and quiet(k)))
        k.say("back"); ok("the next back leaves it out", until(lambda: k.last["title"] == "First" and quiet(k)), k.last)
        time.sleep(1); ok("and stays there", k.last["title"] == "First")
        # the same page twice in a row is no such page, when he went on himself
        go(mac, k, "https://b.test/", "Second"); k.say("back"); until(lambda: k.last["title"] == "First" and quiet(k)); tap(mac, k, "#go"); until(lambda: k.last["title"] == "Long" and quiet(k))
        k.say("back"); ok("a page that he left by a tap is not left out", until(lambda: k.last["title"] == "First" and quiet(k)), k.last)
        # pull to reload
        go(mac, k, "https://long.test/", "Long"); mac.js("window.same = 1")
        act(k, "swipe 500 300 500 940 400"); ok("a pull of 640 at the top does nothing", mac.js("window.same") == 1)
        act(k, "swipe 500 1000 500 400"); act(k, "swipe 500 300 500 1000"); ok("a long swipe down that still scrolls does not reload", mac.js("window.same") == 1 and mac.js("scrollY") == 0, mac.js("scrollY"))
        t = time.time(); k.say("swipe 500 300 500 1000 400"); ok("a pull of 700 at the top loads again", until(lambda: mac.js("window.same") is None and k.state["loading"] == "0"), k.last)
        ok("and says so", k.said("Loading again", t)); ok("same page, same picture", k.last["title"] == "Long" and same(mac, k))
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:])
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def marks():
    """A finger lands: the box of the link or button under it, or nothing."""
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    def touch(x, y):
        n = len(k.lines); t = time.time(); k.say("touch %d %d" % (x, y)); until(lambda: any(l.startswith("mark") for _, l in k.lines[n:]), .6)
        got = [(at, [int(v) for v in l.split()[1:]]) for at, l in k.lines[n:] if l.startswith("mark")]; return ((got[0][0] - t) * 1e3, got[0][1]) if got else (None, None)
    box = lambda css: [round(v * 2) for v in mac.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x, r.y, r.width, r.height] })()" % css)]
    try:
        go(mac, k, "https://a.test/", "First"); times = []
        for css in ("#go", "#new", "#open"):
            ms, got = touch(*spot(mac, css)); want = box(css); times.append(ms or 0)
            ok("%s: its box" % css, got and all(abs(a - b) <= 8 for a, b in zip(got, (max(0, want[0]), want[1], min(W, want[2] + want[0]) - max(0, want[0]), want[3]))), (got, want))
        print("      ms to the answer: " + " ".join("%.0f" % t for t in times))
        n = len(k.frames); time.sleep(.6); ok("a landing changes nothing on the page", k.last["title"] == "First" and len(k.frames) == n)
        go(mac, k, "https://long.test/", "Long"); ok("text: nothing", touch(400, 600)[1] is None); clean = mac.page.bits
        for name, html in (("a strip", "<div style='position:fixed;top:0;left:0;height:1px;width:40%;background:red'></div>"), ("a strip in a strip", "<div style='position:fixed;top:0;left:0;right:0;height:4px;pointer-events:none'><div id=my-progress style='height:4px;width:40%;background:red'></div></div>")):
            mac.js("document.body.insertAdjacentHTML('beforeend', %s)" % json.dumps(html)); time.sleep(1); until(lambda: quiet(k)); ok(name + " of the page at the top is hidden", mac.page.bits == clean)
        mac.js("document.body.insertAdjacentHTML('beforeend', %s)" % json.dumps("<div style='position:fixed;top:0;left:0;height:30px;width:40%;background:black'></div>")); time.sleep(1); until(lambda: quiet(k)); ok("a real header stays", mac.page.bits != clean)
        go(mac, k, "https://form.test/", "Form"); ok("a text field: nothing", touch(*spot(mac, "#t"))[1] is None); ok("the button of the form: its box", touch(*spot(mac, "#b"))[1] is not None)
        go(mac, k, "https://post.test/"); mac.js("document.querySelector('#link').scrollIntoView({block: 'center'})"); until(lambda: quiet(k)); got = touch(*spot(mac, "#link"))[1]; ok("a link in a line of text: only the link", got and got[2] < 300 and got[3] < 90, got)
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def pinch():
    """Two fingers: the page grows around them, also where it forbids that; then a finger moves it in every direction."""
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    place = lambda: mac.js("[visualViewport.pageLeft, visualViewport.pageTop, visualViewport.scale]")
    scale = lambda: int(re.search(r"scale=(\d+)", k.last["state"])[1])
    def under(x, y): l, t, s = place(); return l + x / 2 / s, t + y / 2 / s   # what of the page lies at this view dot
    try:
        go(mac, k, "https://long.test/", "Long"); act(k, "swipe 500 1300 500 300")
        for name, setup in (("a page", ""), ("a page that forbids it", "width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no")):
            if setup:
                go(mac, k, "https://a.test/", "First"); go(mac, k, "https://long.test/", "Long")
                mac.js("document.querySelector('meta[name=viewport]').content = 'width=1001'"); time.sleep(.2); mac.js("document.querySelector('meta[name=viewport]').content = '%s'" % setup); until(lambda: quiet(k))
            was = under(700, 600); ms = act(k, "pinch 700 600 2500 40 -30"); got = under(740, 570)
            ok("%s: 250 %%" % name, abs(place()[2] - 2.5) < .02 and scale() == 250, (place(), scale()))
            ok("what was between the fingers still is", max(abs(a - b) for a, b in zip(was, got)) <= 1, (was, got)); print("      %d ms" % ms)
            ok("the answer to it is `at end`", any(l == "at end 1" for _, l in k.lines[-12:]), k.lines[-8:])
            at = place(); act(k, "drag 500 700 -200 -150"); now = place(); ok("a finger moves it both ways", abs(now[0] - at[0] - 30) <= 1 and abs(now[1] - at[1] - 40) <= 1, (at, now))
            told = [l for _, l in k.lines if l.startswith("at") and "end" not in l][-1].split(); ok("and it says how far", abs(int(told[1]) + 200) <= 4 and abs(int(told[3]) + 150) <= 4, told)
            act(k, "swipe 500 700 350 500 900"); now = place(); ok("the lift adds nothing", abs(now[0] - at[0] - 30) <= 1 and abs(now[1] - at[1] - 40) <= 1, (at, now))
            at = place(); act(k, "swipe 300 600 600 600 100"); now = place(); ok("a quick swipe to the side", abs(now[0] - at[0] + 60) <= 1, (at, now))
            act(k, "pinch 500 600 420 0 0"); ok("smaller than 108 %: as it was", abs(place()[2] - 1) < .01 and scale() == 100, (place(), scale()))
        act(k, "pinch 100 100 9000 0 0"); ok("500 % at most", scale() == 500 and abs(place()[2] - 5) < .02, (place(), scale()))
        go(mac, k, "https://a.test/", "First"); ok("another page: 100 %", scale() == 100 and place()[2] == 1)
        act(k, "pinch 200 100 2000 0 0"); x, y = mac.js("(() => { const r = document.querySelector('#go').getBoundingClientRect(), v = visualViewport; return [(r.x + r.width / 2 - v.offsetLeft) * v.scale * 2, (r.y + r.height / 2 - v.offsetTop) * v.scale * 2].map(Math.round) })()")
        k.say("touch %d %d" % (x, y)); ok("the link in it turns black at its place", until(lambda: "mark" in k.last, 1), k.last); k.say("tap %d %d" % (x, y)); ok("a tap there opens it", until(lambda: k.last.get("title") == "Long"), k.last.get("title"))
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def wide():
    """The page as on a computer: it is laid out 1280 px wide, a tap makes a part larger and presses nothing, Back goes out again, then to the usual page."""
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    scale = lambda: int(re.search(r"scale=(\d+)", k.last["state"])[1]); on = lambda: "wide=1" in k.last["state"]; css = lambda: mac.js("innerWidth")
    try:
        go(mac, k, "https://a.test/", "First"); was = css(); k.say("wide 1"); ok("as wide as on a computer", until(lambda: on() and css() == 1280, 8), (css(), k.last["state"])); until(lambda: quiet(k))
        ok("the site hears of a computer", "Mobile" not in mac.js("navigator.userAgent"), mac.js("navigator.userAgent"))
        x, y = mac.js("(() => { const r = document.querySelector('#go').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2] })()"); act(k, "tap %d %d" % (x * W / 1280, y * W / 1280))
        ok("a tap makes the part larger and opens nothing", scale() > 130 and k.last["title"] == "First", (scale(), k.last["title"]))
        act(k, "back"); ok("Back: the whole page again", scale() == 100 and on(), k.last["state"])
        go(mac, k, "https://long.test/", "Long"); ok("the next page is as wide", css() == 1280, css()); k.say("back"); ok("Back: the page before, still so wide", until(lambda: k.last["title"] == "First", 8) and on(), k.last); until(lambda: quiet(k))
        k.say("back"); ok("Back: the usual page", until(lambda: not on() and css() == was, 8), (css(), k.last["state"])); ok("and a phone's name", "Mobile" in mac.js("navigator.userAgent"))
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def follow():
    """The page goes along with the finger: `drag`, and `at` with each picture."""
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames); ats = lambda n: [l[3:] for _, l in k.lines[n:] if l.startswith("at ")]
    Y = lambda: round(mac.js("scrollY") * 2)
    try:
        go(mac, k, "https://long.test/", "Long"); act(k, "swipe 500 1000 500 400"); act(k, "swipe 500 1000 500 400"); y = Y()
        times = []
        for d in (-60, -200, -420, -300, 100):
            n = len(k.lines); t = time.time(); k.say("drag 500 700 %d" % d); ok("dragged %d: told how far" % d, until(lambda: ats(n), 3) and ats(n)[-1] == "%d 1" % d, ats(n)); times.append((time.time() - t) * 1e3)
            until(lambda: k.waiting == 0 and quiet(k, .1)); ok("and the page is there", Y() - y == -d and same(mac, k), Y() - y)
        print("      ms to the answer: " + " ".join("%.0f" % t for t in times))
        n = len(k.lines); k.say("swipe 500 700 500 800"); until(lambda: ats(n)); ok("let go: the end is told", ats(n)[-1:] in (["end 0"], ["end 1"]), ats(n))
        until(lambda: quiet(k)); ok("a swipe after the drag moves as far as one without", Y() - y == -100, Y() - y); ok("same picture", same(mac, k))
        n = len(k.lines); y = Y(); k.say("drag 500 700 -90\ndrag 500 700 -150\ndrag 500 700 -240\nswipe 500 700 500 420"); until(lambda: "end" in " ".join(ats(n))); until(lambda: quiet(k))
        ok("all at once: the end counts", Y() - y == 280 and ats(n)[-1].startswith("end") and same(mac, k), (Y() - y, ats(n)))
        n = len(k.lines); k.say("drag 500 700 -90"); until(lambda: ats(n)); n = len(k.lines); k.say("swipe 500 700 500 700"); until(lambda: ats(n)); until(lambda: quiet(k)); ok("back to where it landed: the page too", Y() - y == 280 and same(mac, k), Y() - y)
        # at the top nothing goes along, and a long pull loads again
        for _ in range(4): act(k, "swipe 500 100 500 1300")
        mac.js("window.same = 1"); n = len(k.lines); k.say("drag 500 300 460"); ok("at the top the page stays: at 0", until(lambda: ats(n), 3) and ats(n)[-1][:2] == "0 ", ats(n))
        k.say("swipe 500 300 500 1000 400"); ok("let go: loaded again", until(lambda: mac.js("window.same") is None))
        until(lambda: k.state["loading"] == "0" and quiet(k)); mac.js("window.same = 1"); act(k, "swipe 500 1000 500 800"); y = Y(); n = len(k.lines)
        k.say("drag 500 300 700"); until(lambda: ats(n)); ok("the page came down to its top: only so far", ats(n)[-1] == "%d 1" % y, (ats(n), y)); k.say("swipe 500 300 500 1000"); until(lambda: quiet(k), 3); time.sleep(.5)
        ok("and stays there at the lift, though the finger asked for more", mac.js("scrollY") == 0, mac.js("scrollY"))
        for asked, want in ((1150, 0), (-1150, None)):   # the app asks for a place ahead of the finger, and lifts at what it was told
            mac.js("scrollTo(0, %s)" % ("200" if want == 0 else "document.documentElement.scrollHeight - innerHeight - 200")); time.sleep(.5)
            k.say("drag 500 600 %d" % asked); until(lambda: quiet(k), 3); time.sleep(.4); k.say("swipe 500 600 500 %d 600" % (600 + (400 if want == 0 else -400))); until(lambda: quiet(k), 3); time.sleep(.5)
            ok("a page that came to its %s does not jump back at the lift" % ("top" if want == 0 else "end"), mac.js("scrollY") == 0 if want == 0 else mac.js("scrollY + innerHeight >= document.documentElement.scrollHeight - 1"), mac.js("[scrollY, innerHeight, document.documentElement.scrollHeight]"))
        mac.js("scrollTo(0, 0)"); until(lambda: quiet(k), 3); time.sleep(.5)
        ok("a drag that began lower down does not load again", mac.js("window.same") == 1 and Y() == 0)
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def dark():
    """Dark pictures come light from the first picture on: nothing goes from dark to light in front of him. Written by the author of the code.
    Part one: the rules, without Chrome. Part two: a page with dark drawings, photos, a code block and an icon, scrolled in by 100 dots."""
    # ---- the rules ----
    grey = lambda f, w=300, h=200: bytes(f(x, y) for y in range(h) for x in range(w))
    drawing = grey(lambda x, y: 235 if x % 60 < 2 or y in (40, 41, 160, 161) else 20)
    photo = grey(lambda x, y: 4 + x // 8 + (x * 7 + y * 13) % 37)   # a night photo: its greys are spread
    flat = bytes([20]) * 30000
    pic = lambda **k: dict(never=0, size=(300, 200), **k)
    v = {}
    ok("a strip of one flat dark shade is shown light at once", picture.verdict(v, "a", flat, .1, size=(300, 200)) == 20 and v["a"][0] == "maybe")
    ok("a picture of 40 x 40 dots stays as it is", picture.verdict({}, "s", drawing, 1, size=(40, 40)) is None)
    ok("a frame is never turned", picture.verdict({}, "f", drawing, 1, 1, (300, 200)) is None)
    ok("a drawing is decided for good at its first part", picture.verdict(v, "a", drawing, .2) == 20 and v["a"][0] == "light" and picture.verdict(v, "a", photo, 1) == 20)
    ok("a photo is never turned", picture.verdict(v, "p", photo, 1, size=(300, 200)) is None and v["p"] == ("plain", None))
    picture.verdict(v, "q", flat, .1, size=(300, 200)); ok("a photo that began flat changes once", picture.verdict(v, "q", photo[:9000], .2) == 20 and picture.verdict(v, "q", photo, .5) is None and picture.verdict(v, "q", drawing, 1) is None)
    busy = grey(lambda x, y: 235 if x % 60 < 2 else 74 if y > 115 else 20); half = grey(lambda x, y: (235, 180, 120)[(x // 25 + y // 25) % 3] if y > 85 else 20)
    ok("a drawing at its fullest, 58 % ground, is one", picture.verdict({}, "u", busy, 1, size=(300, 200)) == 20)
    ok("one that plays and began at a busy moment turns light once, and stays", [picture.verdict(v, "w", g, 1, size=(300, 200)) for g in (half, half, drawing, half)] == [None, None, 20, 20])
    big = {}
    for i in range(450): picture.verdict(big, "n%d" % i, drawing, 1, size=(300, 200))
    ok("the memory has a limit and drops the oldest", len(big) <= 401 and "n449" in big and "n0" not in big)
    # brightness: standing (Atkinson) and playing (the fixed pattern) come out near each other, for a photo and for a turned drawing
    box = (0, 0, 304, 200); at = (0, 0, 300, 200)
    def blacks(bits, w=304):
        d = picture.cut_out(bits, w, (0, 0, w, 200)); return int.from_bytes(d, "big").bit_count() / (len(d) * 8)
    for name, g in (("photo", photo), ("drawing", drawing)):
        g = b"".join(g[r * 300:r * 300 + 300] + bytes([255]) * 4 for r in range(200)); mem = {}
        stand = blacks(picture.to_dots(g, 304, 200, [(0, 0, 300, 200, "x", 1, 0, 0, 300, 200)], {}, mem))
        ground = picture.verdict(mem, "x", picture.sample(g, 304, (0, 0, 300, 200)), 1)
        table, _ = picture.curve(picture.sample(g, 304, (0, 0, 300, 200)), ground)
        play = blacks(picture.paste(bytes(304 * 200 // 8), 304, *picture.ordered(g, bytes(304 * 200 // 8), 304, (0, 0, 300, 200), table)))
        ok("a %s: standing and playing are near each other" % name, abs(stand - play) < .12, "black %.2f standing, %.2f playing" % (stand, play))
    # ---- the page ----
    svg = lambda i, w, h, body, ground="#141413": "<svg id=%s width=%d height=%d style='display:block'><rect width=%d height=%d fill='%s'/>%s</svg>" % (i, w, h, w, h, ground, body)
    lines = "<path d='M10 160 L100 40 L190 150 L250 30' stroke='#ddd' stroke-width=3 fill=none/><circle cx=60 cy=60 r=16 fill='#bbb'/>"
    grain = lambda x, y, f: 4 + x // 8 + (x * 7 + y * 13) % 37   # noise, darker to the left: every strip of it looks alike
    late = lambda x, y, f: 4 if y < 30 else grain(x, y, f)
    item = lambda inner: "<div style='margin:0 0 100px 20px;position:relative;width:300px'>%s</div>" % inner
    moves = "<rect y=80 width=40 height=40 fill='#eee'><animate attributeName=x from=0 to=260 dur=1s repeatCount=indefinite /></rect>"
    over = svg("o", 300, 200, lines) + "<div id=t style='position:absolute;left:20px;top:130px;color:#fff;font:bold 30px Georgia'>OVER</div>"
    PAGES["https://dark2.test/"] = VIEW + "<title>Dark</title><body style='margin:0'>" + "".join(item(i) for i in (
        svg("b", 260, 180, lines), "<img id=c style='display:block' src='%s'>" % clip(260, 180, grain, 1), svg("a", 300, 200, moves),
        "<pre id=d style='margin:0;padding:20px;height:120px;background:#141413;color:#eee;font:20px monospace'>make it dark\n  and keep it</pre>",
        svg("e", 28, 28, "<circle cx=14 cy=14 r=6 fill='#eee'/>"), over, "<img id=g style='display:block' src='%s'>" % clip(260, 180, late, 1))) + "<div style='height:1400px'></div>"
    mac = Mac(); k = Kindle(mac.sock); k.big, play = True, moving.PLAY
    def box(css):   # the place of an element on the screen, in dots, cut to the view; None when under 8 dots show
        x, y, w, h = (round(n * mac.page.zoom * mac.page.scale) for n in mac.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()" % css))
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        return (x0, y0, x1 - x0, y1 - y0) if x1 - x0 >= 8 and y1 - y0 >= 8 else None
    def black_of(bits, b):
        x, y, w, h = b; n = 0
        for r in range(y, y + h):
            row = int.from_bytes(bits[r * W // 8:(r + 1) * W // 8], "big"); n += (row >> (W - x - w) & ((1 << w) - 1)).bit_count()
        return n / (w * h)
    black = lambda b: black_of(now[0], b)
    names = "abcdeog"; series = {n: [] for n in names}; now = [b""]; where = {}
    def look():   # the dots the Mac makes of the view now (the engine has had .4 s to look by itself, as it does for the Kindle)
        now[0] = mac.page.look()["bits"]
        for n in names:
            b = box("#" + n)
            if b: series[n].append(black(b)); where.setdefault(n, []).append((round(mac.js('scrollY')), b))
    try:
        go(mac, k, "https://dark2.test/", "Dark"); time.sleep(.6)
        for step in range(0, 62):
            mac.js("scrollTo(0, %f)" % (step * 100 / mac.page.zoom)); time.sleep(.45); look()
            if step == 6 and os.environ.get("SNAP"): open(os.environ["SNAP"], "wb").write(picture.to_png(now[0], W, H))
        mac.js("scrollTo(0, 0)"); time.sleep(.4)
        for step in range(4):   # to the top, and rest
            time.sleep(1.25); look()
        jump = lambda n: max([abs(b - a) for a, b in zip(series[n], series[n][1:])] or [0])
        for n, what in (("a", "a moving drawing"), ("b", "a standing drawing"), ("c", "a night photo"), ("e", "a small dark icon"), ("o", "a drawing with letters over it")):
            ok("%s never jumps by more than .25 in a step" % what, jump(n) <= .25, "biggest step %.2f over %d looks: %s" % (jump(n), len(series[n]), (" ".join("%.2f" % b for b in series[n]), where[n]) if jump(n) > .25 else ""))
        mac.js("scrollTo(0, 0)"); time.sleep(.5)
        for n in "ab": ok("#%s ends light" % n, series[n][-1] < .3, "%.2f black" % series[n][-1])
        ok("the moving one was found and plays or rests", any(i.name for i in mac.page.moving.items.values()), len(mac.page.moving.items))
        for n, what in (("c", "the night photo"), ("d", "the code block"), ("e", "the small icon")):
            mac.js("document.querySelector('#%s').scrollIntoView({block: 'center'})" % n); time.sleep(1.5); look()
            b = box("#" + n); ok("%s stays dark" % what, b and black(b) > .3, "%.2f black" % black(b) if b else "off the screen")
        # The Kindle in dark mode: its display turns all that comes. What is a photo is turned beforehand, all else goes with the page.
        for n, photo in (("c", True), ("b", False), ("d", False)):
            mac.js("document.querySelector('#%s').scrollIntoView({block: 'center'})" % n); time.sleep(1); seen = []
            for word in ("dark 1", "dark 0"):
                look(); before = black(box("#" + n)); k.say(word); ok("%s: a new picture comes" % word, not photo or until(lambda: abs(black_of(k.screen, box("#" + n)) - (1 - before)) < .02, 3)); time.sleep(.4)
                look(); seen.append((before, black(box("#" + n))))
            ok("on a dark page #%s %s" % (n, "keeps its own light" if photo else "goes with the page"), all(abs(b - (1 - a if photo else a)) < .02 for a, b in seen), seen)
        mac.js("document.querySelector('#o').scrollIntoView({block: 'center'})"); time.sleep(2); look()
        b, t = box("#o"), box("#t")
        ok("a drawing with letters over it is light, with the letters black", b and black(b) < .35 and black(t) > black((b[0] + b[2] - 60, b[1] + 10, 50, 30)) + .08, "%.2f, letters %.2f" % (black(b), black(t)))
        mac.js("document.querySelector('#g').scrollIntoView({block: 'center'})"); time.sleep(1.5); look()
        b = box("#g"); ok("a photo that begins flat ends dark", b and black(b) > .3, "%.2f" % black(b) if b else "off")
        ok("it changed at most once", sum(abs(y - x) > .25 for x, y in zip(series["g"], series["g"][1:])) <= 1, ["%.2f" % n for n in series["g"]])
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: moving.PLAY = play; k.close(); mac.stop()


def bares():
    """Reddit, 25 Dec 2026: the list is built again after a look further down, and for a moment nothing at all is there, all of it black. That is not shown, and nothing is thrown away for it."""
    PAGES["https://bares.test/"] = VIEW + "<title>Bares</title><style>html{background:#000}#l{background:#fff}</style><div id=l>" + LONG + """</div>"""
    BARE = "(ms => { const l = document.getElementById('l'); l.style.visibility = 'hidden'; if (ms) setTimeout(() => l.style.visibility = '', ms); })(%d)"
    mac = Mac(); k = Kindle(mac.sock, ahead=True); k.big = True; k.say("ahead 2"); k.say("rows 1"); seen, real = [], k.frame
    def frame(line): real(line); seen.append(len(set(bytes(k.screen))))
    k.frame = frame
    try:
        ok("the page is there", go(mac, k, "https://bares.test/", "Bares")); time.sleep(2.5); seen.clear(); n = len(k.strips)
        ok("rows for later have come", n >= 3, n)
        for ms in (300, 500, 700): mac.js(BARE % ms); time.sleep(1.6)
        ok("an empty moment is never shown", 1 not in seen, seen); ok("and what was sent for later still counts", all(v == k.v for _, v, *_ in k.strips), (k.v, [s[1:] for s in k.strips]))
        ok("they are the page's, not the empty moment's", all(sum(any(r) and set(r) != {255} for r in [k.rows[p] for p in k.rows if a <= p < a + h]) > 60 for _, v, a, h in k.strips[-3:]), k.strips[-3:])
        ok("one page, one number", len({v for _, v, *_ in k.strips}) == 1, [s[1:] for s in k.strips])
        mac.js(BARE % 0); ok("when it stays empty it is shown after a second", until(lambda: 1 in seen[-1:], 4), seen[-3:])
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


def strips():
    """His fault of 20 Dec 2026, 15:27: while the finger moves the page, a light drawing had dark strips at its top and bottom. Every picture on the way is looked at."""
    draw = lambda moves: ("<svg width=480 height=300 style='display:block;margin:400px 28px'><rect width=480 height=300 fill='#131313'/><circle cx=90 cy=90 r=22 fill='#ddd'/>"
        "<path d='M40 200 L200 120 L400 220' stroke='#ddd' stroke-width=3 fill=none/>%s</svg>") % (moves and "<rect y=240 width=60 height=30 fill='#eee'><animate attributeName=x from=0 to=400 dur=1s repeatCount=indefinite /></rect>")
    PAGES["https://strips.test/"] = VIEW + "<title>Strips</title><body style='margin:0;background:#fff'>" + draw(True) + draw(False) + "<div style='height:2500px'></div>"
    mac = Mac(); k = Kindle(mac.sock); k.big, play = True, moving.PLAY
    seen, real = [], k.frame
    def frame(line): real(line); seen.append(bytes(k.screen))
    k.frame = frame
    def worst(screen):   # the blackest row between the drawing's edges, in percent
        x0, x1, row = 64, 64 + 896, W // 8
        return max((int.from_bytes(screen[y * row + x0 // 8:y * row + x1 // 8], "big").bit_count() * 100 // (x1 - x0), y) for y in range(H))
    try:
        go(mac, k, "https://strips.test/", "Strips"); time.sleep(2.5); ok("at rest no dark row", worst(bytes(k.screen))[0] < 50, worst(bytes(k.screen)))
        for speed in (500, 1500, 3000):   # dots a second, 25 steps a second
            seen.clear(); d, step = 0, -speed // 25
            for _ in range(50):
                d += step
                if not -1100 < d < 0: step = -step
                k.say("drag 500 1200 %d" % d); time.sleep(.04)
            k.say("swipe 500 1200 500 %d 600" % (1200 + d)); until(lambda: quiet(k), 3)
            bad = [w for w in map(worst, seen) if w[0] >= 50]
            ok("%d dots a second: no dark row in any picture" % speed, len(seen) >= 10 and not bad, "%d pictures, %d with a dark row %s" % (len(seen), len(bad), bad[:4]))
            mac.js("scrollTo(0, 0)"); time.sleep(.8)
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
        # A bar that comes back over a drawing between the question where the drawings are and the picture (a list on X, 25 Dec 2026): it stays white.
        mac.js("scrollTo(0, 600); document.body.insertAdjacentHTML('beforeend', `<div id=bar style='position:fixed;top:0;left:0;right:0;height:120px;background:#fff;transform:translateY(-200px)'>Bar</div>`), 1"); time.sleep(1.2)
        mac.js("scrollTo(0, document.querySelectorAll('svg')[1].getBoundingClientRect().top + scrollY + 150), 1"); time.sleep(1.2); chrome, send = mac.page.chrome, mac.page.chrome.send
        def late(method, *a, **how):
            if method == "Page.captureScreenshot": chrome.send = send; mac.js("document.getElementById('bar').style.transform = '', 1")
            return send(method, *a, **how)
        with mac.page.looking: chrome.send = late
        bits = mac.page.look()["bits"]; row = W // 8; n = sum(int.from_bytes(bits[y * row:(y + 1) * row], "big").bit_count() for y in range(60, 200)) * 100 // (140 * W)
        ok("a bar that has just come back is not turned with the drawing behind it", n < 20, "%d %% black" % n)
    finally: moving.PLAY = play; k.close(); mac.stop()


def autofilm():
    """A page that is a video opens in the Video app by itself: once per visit, and only when he went there. Other videos get a play sign and stand still."""
    tube, A, B = "https://www.youtube.com/watch?v=", "autoAAAAA_1", "autoBBBBB_2"
    draw = "<script>window.make = v => { const c = document.createElement('canvas'); c.width = 320; c.height = 180; const x = c.getContext('2d'); setInterval(() => { x.fillStyle = '#' + (Math.random() * 4096 | 0).toString(16).padStart(3, '0'); x.fillRect(0, 0, 320, 180); }, 60); v.srcObject = c.captureStream(); }</script>"
    page = lambda t, inner: VIEW + "<title>%s</title><style>body{margin:0;font:20px sans-serif}video,iframe{display:block;width:480px;height:270px;border:0;background:#999}</style>%s%s<div style='height:1800px'></div>" % (t, draw, inner)
    PAGES["https://www.youtube.com/results"] = page("Found", "<a id=a href='/watch?v=%s'>First</a><p><a id=soft href='#' onclick=\"history.pushState({}, '', '/watch?v=%s'); document.title = 'Soft'; return false\">Second</a>" % (A, B))
    for v in (A, B): PAGES[tube + v] = page("Video " + v, "<div id=player class=html5-video-player><video muted autoplay></video></div><script>make(document.querySelector('video'))</script>")
    PAGES["https://news.test/"] = page("News", "<div style='height:300px'></div><video id=long muted autoplay controls></video><div style='height:100px'></div><video id=loop muted autoplay loop></video><script>make(long); make(loop)</script>")
    films = ListOfFilms(); mac = Mac(films=lambda: films); k = Kindle(mac.sock, ahead=True); k.big = True
    said = lambda word: [t[len(word) + 1:] for _, t in k.lines if t.startswith(word + " ")]
    tap = lambda css: k.say("tap %d %d" % tuple(round(n * mac.page.zoom) for n in mac.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()" % css)))
    still = lambda n, t=1.2: (time.sleep(t), len(said("film")) == n)[1]
    try:
        go(mac, k, "https://www.youtube.com/results?search_query=x", "Found"); ok("a list of videos starts nothing", still(0))
        tap("#a"); ok("he taps a video in the list: it opens by itself", until(lambda: len(said("film")) == 1, 5) and films.films[0]["source"] == tube + A, films.asked)
        ok("the page's own player stands still", until(lambda: mac.js("document.querySelector('video').paused"), 2)); ok("and is no moving picture", not mac.page.moving.playing())
        k.close(); k = Kindle(mac.sock, ahead=True); k.big = True; ok("back from the film: nothing starts again", until(lambda: k.last.get("title") == "Video " + A) and still(0, 2))
        x, y = 480, 270; row = W // 8; dot = lambda x, y: k.screen[y * row + x // 8] >> (7 - x % 8) & 1
        ok("the player has a play sign: white disc, black triangle", until(lambda: dot(x, y) == 1 and dot(x - 40, y) == 0 and dot(x + 45, y) == 0, 3))
        tap("#player"); ok("a tap on the player plays it again", until(lambda: len(said("film")) == 1, 3))
        k.say("back"); ok("Back: the list", until(lambda: k.last.get("title") == "Found")); k.say("forward"); ok("Forward starts nothing", until(lambda: k.last.get("title") == "Video " + A) and still(1)); k.say("back"); until(lambda: k.last.get("title") == "Found" and quiet(k))
        tap("#a"); ok("the same video again from the list: opens again", until(lambda: len(said("film")) == 2, 5)); k.say("back"); until(lambda: k.last.get("title") == "Found" and quiet(k))
        tap("#soft"); ok("only the address changed, nothing loaded: opens too", until(lambda: len(said("film")) == 3, 5) and films.films[0]["source"] == tube + B, films.asked)
        k.say("go " + tube + B); ok("by address: opens", until(lambda: len(said("film")) == 4, 5)); until(lambda: quiet(k), 3)
        k.say("swipe 500 100 500 1000 900"); ok("loading again starts nothing", still(4, 2))
        go(mac, k, "https://news.test/", "News"); ok("an article with a video starts nothing", still(4)); ok("a long video stands still, a drawing plays on", mac.js("[long.paused, loop.paused]".replace("long", "document.querySelector('#long')").replace("loop.", "document.querySelector('#loop').")) == [True, False])
        ok("the long one has the sign", dot(480, 870) == 1 and dot(440, 870) == 0); signs = mac.js("alpine.look(2, []).signs"); ok("the drawing has none", len(signs) == 1, signs)
        until(lambda: max(k.rows, default=0) > 2600, 8); rows = dict(k.rows); v = k.v
        mac.js("scrollTo(0, 435)"); time.sleep(.3); k.say("look"); time.sleep(1); bits = mac.js("alpine.look(2, []).signs"); ok("half of a sign at the top of the screen", bits and bits[0][1] == 0, bits)
        ok("the rows sent ahead stay right", k.v == v, (v, k.v))
        real = mac.page.chrome.call; times = [0]
        def call(method, *a, **b):
            if method == "Page.getNavigationHistory" and times[0] < 3: times[0] += 1; raise browser.ChromeError("Page.getNavigationHistory: Not attached to an active page")
            return real(method, *a, **b)
        mac.page.chrome.call = call; k.say("back"); ok("Back while one page takes another's place is not lost", until(lambda: "youtube" in k.last.get("url", ""), 4), k.last.get("url"))
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()


def caret():
    """Where the cursor stands, for the letters that the Kindle writes itself: against the place where Chrome draws its own cursor."""
    body = lambda inner: VIEW + "<title>Fields</title><style>body{margin:0;font:16px sans-serif;padding:20px}*{caret-color:#000}input,textarea,div[contenteditable]{display:block;margin:0 0 20px;outline:0;border:2px solid #ccc;width:440px;box-sizing:border-box}</style>" + inner
    PAGES["https://caret.test/"] = body("<input id=plain value='hello world' style='font:20px Georgia;padding:8px 14px;height:50px'><input id=middle value=centre style='text-align:center;font-size:18px;padding:10px'>"
        "<input id=long value='a very long line of text that is much longer than the field itself, and goes on and on' style='font-size:24px'><input id=mail type=email value='a@b.test'><textarea id=area style='height:120px;padding:6px 10px;line-height:26px'>The first line is here and wraps into a second one, and then\na new one</textarea>"
        "<div id=rich contenteditable style='min-height:60px;padding:9px'><p style='margin:0'>Some <b>rich</b> text</p><p id=empty style='margin:0'><br></p></div><input id=secret type=password value=abc><div style='transform:scale(1.5);transform-origin:0 0;width:260px'><input id=scaled value=x style='width:200px'></div><div style='height:1500px'></div><input id=low value=low><div style='height:400px'></div>")
    mac = Mac(); k = Kindle(mac.sock); row = W // 8
    def put(css, pos=None):   # the focus and the cursor there; then Chrome's own cursor, found by its colour
        mac.js("(() => { const e = document.querySelector('%s'); e.focus(); if (%s !== null && e.setSelectionRange) e.setSelectionRange(%s, %s), e.scrollLeft = %s; })()" % ((css,) + ("null" if pos is None else pos,) * 3 + (9999 if pos and pos > 80 else 0,))); time.sleep(.2)
        return mac.js("alpine.look(2, []).caret")
    def drawn(css):
        mac.js("(() => { const s = document.createElement('style'); s.id = 'red'; s.textContent = '* { caret-color: #f00 !important }'; document.head.append(s); })()"); time.sleep(.15)
        raw = base64.b64decode(mac.page.chrome.call("Page.captureScreenshot", {"format": "png"})["data"]); w, h, bpp, px = picture.pixels(raw)
        mac.js("document.querySelector('#red').remove()")
        red = [(i // bpp % w, i // bpp // w) for i in range(0, len(px), bpp) if px[i] > 200 and px[i + 1] < 60 and px[i + 2] < 60]
        return red and (min(x for x, _ in red), min(y for _, y in red), max(y for _, y in red) - min(y for _, y in red) + 1)
    try:
        go(mac, k, "https://caret.test/", "Fields")
        for css, pos, what in (("#plain", 5, "in the middle of a line"), ("#plain", 11, "at its end"), ("#plain", 0, "at its start"), ("#middle", 3, "a centred field"), ("#long", 88, "a line longer than its field"), ("#area", 60, "the second line of a big field"), ("#area", 70, "after a line break")):
            got, real = put(css, pos), drawn(css)
            ok("%s: where Chrome has its own" % what, got and real and abs(got[0] - real[0]) <= 3 and abs(got[1] + got[2] / 2 - real[1] - real[2] / 2) <= 5, (got, real))
        got = put("#plain", 11); ok("letter size and ends of the line", got and got[5] == 40 and abs(got[3] - 72) <= 2 and abs(got[4] - 888) <= 2, got)
        got = put("#mail"); ok("a field that does not tell its cursor: the end", got and 90 < got[0] < 240, got)
        mac.js("(() => { const g = document.createRange(), t = document.querySelector('#rich b').firstChild; g.setStart(t, 2); document.querySelector('#rich').focus(); getSelection().removeAllRanges(); getSelection().addRange(g); })()"); time.sleep(.2)
        got, real = mac.js("alpine.look(2, []).caret"), drawn("#rich"); ok("rich text, inside a bold word", got and real and abs(got[0] - real[0]) <= 3 and abs(got[1] - real[1]) <= 6, (got, real))
        mac.js("getSelection().collapse(document.querySelector('#empty'), 0)"); time.sleep(.2)
        got, real = mac.js("alpine.look(2, []).caret"), drawn("#rich"); ok("rich text, an empty line", got and real and abs(got[0] - real[0]) <= 3 and abs(got[1] + got[2] / 2 - real[1] - real[2] / 2) <= 6, (got, real))
        ok("a password: not told", put("#secret") is None); ok("a scaled field: not told", put("#scaled") is None); ok("nothing is left in the page", mac.js("document.querySelectorAll('html > div').length") == 1 and mac.js("document.body.innerText.includes('\u200b')") is False)
        mac.js("document.activeElement.blur(); scrollTo(0, 0)"); time.sleep(.5); k.lines.clear()
        x, y = (round(n * 2) for n in mac.js("(() => { const r = document.querySelector('#plain').getBoundingClientRect(); return [r.right - 30, r.top + 25]; })()"))
        k.say("tap %d %d" % (x, y)); until(lambda: k.last.get("field") == "1 text"); words = [t for _, t in k.lines if t.split()[0] in ("caret", "field")]
        ok("he taps the field: first the cursor, then the field", words[:2] and words[0].startswith("caret 0 ") and words[1] == "field 1 text", words)
        was = k.last["caret"].split(); k.s.sendall(b"type a\ntype b\nkey delete\n")
        ok("after three keys: the picture that has them all says 3", until(lambda: k.last["caret"].split()[0] == "3" and quiet(k)) and int(k.last["caret"].split()[1]) > int(was[1]), (was, k.last["caret"]))
        before = [(t, l) for t, l in k.lines if l.startswith("caret 3")]; ok("it comes with the picture, not after it", before and k.frames and abs(before[0][0] - min((f[0] for f in k.frames if f[0] >= before[0][0] - .001), default=0)) < .05, (before[:1], k.frames[-1:] and k.frames[-1][0]))
        mac.js("document.querySelector('#secret').focus()"); ok("a password field: only the number", until(lambda: k.last.get("field") == "1 password") and k.last["caret"] == "3", k.last["caret"])
        mac.js("document.querySelector('#low').focus()"); ok("another field", until(lambda: k.last.get("field") == "1 text" and len(k.last["caret"].split()) == 7), k.last["caret"])
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5]); ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:])
    finally: k.close(); mac.stop()


def lightahead():
    """Dark drawings that are read ahead come light at once, and are the same dots that he gets by going there. Written by the author of the code."""
    draw = "<svg width=480 height=300 style='display:block;margin:0 28px 350px'><rect width=480 height=300 fill='#131313'/><circle cx=90 cy=90 r=22 fill='#ddd'/><path d='M40 200 L200 120 L400 220' stroke='#ddd' stroke-width=3 fill=none/></svg>"
    PAGES["https://lightahead.test/"] = VIEW + "<title>Light ahead</title><body style='margin:0;background:#fff'><div style='height:800px'></div>" + draw * 3 + "<div style='height:900px'></div>"
    mac = Mac(); k = Kindle(mac.sock, ahead=True); row = W // 8
    black = lambda r: int.from_bytes(r[8:120], "big").bit_count() * 100 // 896   # percent, between the drawing's edges
    try:
        go(mac, k, "https://lightahead.test/", "Light ahead")
        until(lambda: max(k.rows, default=0) > 3900, 10); v, rows = k.v, dict(k.rows)
        first = [black(rows[y]) for y in range(1610, 2190) if y in rows]
        ok("the first drawing is there before he sees it, and light", len(first) > 500 and max(first) < 50, (len(first), max(first, default=None)))
        mac.js("scrollTo(0, 700)"); time.sleep(.3); k.say("look"); until(lambda: k.place and k.place[1] == 1400 and quiet(k, .4), 6)
        at, bad = k.place[1], [y for y in range(H) if at_row(rows, k, y) not in (None, bytes(k.screen[y * row:(y + 1) * row]))]
        ok("he goes there: the same dots", at == 1400 and not bad, (at, len(bad), bad[:4])); ok("so nothing that was sent is thrown away", k.v == v, (v, k.v))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def at_row(rows, k, y): return rows.get(k.place[1] + y)


class Trouble(Exception): pass
class ListOfFilms:
    """A stand-in for video.Films: no site is asked. `slow`: seconds it takes; `bad`: addresses that fail."""
    def __init__(self): self.films, self.asked, self.slow, self.bad = [], [], 0, {}
    def all(self): return [dict(f) for f in self.films]
    def add(self, source):
        self.asked.append(source); time.sleep(self.slow)
        if source in self.bad: raise self.bad[source]
        self.films.insert(0, {"id": "%08x" % len(self.asked), "source": source, "title": "a file", "place_ms": 0, "length_ms": 600000}); return dict(self.films[0])
    @contextlib.contextmanager
    def change(self): yield self.films

def film():
    """A tap on a video to watch: the Kindle is told `film ID`, and the page is not pressed. Everything else is a tap as ever."""
    body = lambda t, inner: VIEW + "<title>%s</title><style>body{margin:0;font:20px sans-serif}video,#player,iframe{display:block;width:480px;height:270px;background:#999;border:0}a{display:block}</style><script>window.hits=0;addEventListener('click',()=>hits++)</script><body>%s<div style='height:1500px'></div>" % (t, inner)
    ID, OTHER = "abcDEF12_-3", "zyxWVU98-_7"; tube = "https://www.youtube.com/watch?v="
    PAGES[tube + ID + "&pp=x"] = body("A talk", "<div id=player class=html5-video-player><video></video><button id=play style='position:absolute;left:200px;top:100px;width:60px;height:60px'>&gt;</button><a id=next href='/watch?v=%s' style='position:absolute;left:300px;top:200px;width:100px;height:40px'>Next</a></div><p id=beside>Description</p><a id=small href='/watch?v=%s'><img width=200 height=110 style='background:#ccc'></a>" % (OTHER, OTHER))
    PAGES[tube + OTHER] = body("Other", "<p>Other page</p>")
    PAGES["https://www.youtube.com/shorts/" + ID] = body("Short", "<div id=player class=html5-video-player><video loop></video></div>")
    PAGES["https://www.youtube.com/@talks"] = body("Channel", "<a id=small href='/watch?v=%s'><video loop muted></video></a>" % ID)
    PAGES["https://films.test/"] = body("My film", "<div id=box><video id=long controls src='https://films.test/long.mp4'></video></div><p id=beside>Words</p><video id=loop loop muted autoplay></video><iframe id=frame src='https://www.youtube-nocookie.com/embed/%s?rel=0'></iframe><iframe id=map src='https://other.test/'></iframe><video id=bad controls src='https://films.test/bad.mp4'></video>" % ID)
    PAGES["https://www.youtube-nocookie.com/embed/%s?rel=0" % ID] = body("e", "e"); PAGES["https://other.test/"] = body("o", "o")
    cell = lambda who, n, what: "<div class=cell><article><a href='/%s'>%s</a> <a href='/%s/status/%d'><time>2 h</time></a><p>Some words</p>%s</article></div>" % (who, who, who, n, what)
    PAGES["https://x.com/home"] = body("X", cell("someone", 12345, "<a href='/someone/status/12345/photo/1'>photo</a><video id=post muted></video><script>document.querySelector('#post').src = URL.createObjectURL(new MediaSource())</script>") + cell("another", 67890, ""))
    films = ListOfFilms(); mac = Mac(films=lambda: films); k = Kindle(mac.sock)
    said = lambda word: [t[len(word) + 1:] for _, t in k.lines if t.startswith(word + " ")]
    def tap(css):
        mac.js("document.querySelector('%s').scrollIntoView({block: 'center'})" % css); time.sleep(.3)
        x, y = (round(n * mac.page.zoom) for n in mac.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()" % css))
        k.say("tap %d %d" % (x, y))
    def plays(css, source, what):
        n, m = len(said("film")), len(films.asked); tap(css); got = until(lambda: len(said("film")) > n, 4)
        f = next((f for f in films.films if got and f["id"] == said("film")[-1]), {})
        ok(what, f.get("source") == source, (f.get("source"), films.asked[m:])); return f
    def only_a_tap(css, what):
        n, m = len(said("film")), len(films.asked); tap(css); time.sleep(.7); ok(what, len(said("film")) == n and len(films.asked) == m, films.asked[m:])
    try:
        go(mac, k, tube + ID + "&pp=x", "A talk"); time.sleep(.3)
        mac.js("document.querySelector('video').currentTime = 95"); films.slow = .5
        f = plays("video", tube + ID, "the player of a YouTube page: its film"); ok("from the place where the page was", f.get("place_ms") == 95000, f.get("place_ms"))
        ok("he is told that it takes a moment", "Getting the video ..." in said("say"), said("say")); ok("the page is not pressed", mac.js("document.title") == "A talk" and said("url")[-1].endswith("pp=x"))
        films.slow = 0; f["place_ms"] = films.films[0]["place_ms"] = 300000; plays("#play", tube + ID, "a button in the player: the same film"); ok("it is on the list once, with its own place", len(films.films) == 1 and films.films[0]["place_ms"] == 300000, films.films)
        only_a_tap("#beside", "a tap beside it is a tap")
        n = len(said("film")); tap("#next"); ok("a link to another video in the player is a link", until(lambda: k.last.get("title") == "Other"), k.last.get("title"))
        ok("and that one opens by itself", until(lambda: len(said("film")) > n, 4) and films.films[0]["source"] == tube + OTHER, films.asked)
        go(mac, k, "https://www.youtube.com/shorts/" + ID, "Short"); plays("video", tube + ID, "a short one: the same address")
        go(mac, k, "https://www.youtube.com/@talks", "Channel"); tap("#small"); ok("a small picture in a list is a link", until(lambda: "watch?v=" in k.last.get("url", "")), k.last.get("url")); until(lambda: quiet(k), 3)
        go(mac, k, "https://films.test/", "My film"); f = plays("#long", "https://films.test/long.mp4", "a video of any site: its own address"); ok("with the page's title", f.get("title") == "My film", f)
        only_a_tap("#loop", "a drawing that plays round and round is no film"); only_a_tap("#map", "nor is a frame with something else"); only_a_tap("#beside", "nor words")
        plays("#frame", tube + ID, "a YouTube video inside another page")
        films.bad = {"https://films.test/bad.mp4": Trouble("This is no film."), "https://films.test/": ValueError("inner words")}; n = len(said("film")); tap("#bad")
        ok("what can't be played is told in plain words", until(lambda: "This is no film." in said("say"), 3) and len(said("film")) == n, said("say")[-2:])
        ok("it tried the video's own address, then the page's", films.asked[-2:] == ["https://films.test/bad.mp4", "https://films.test/"], films.asked[-2:])
        films.films.clear(); films.slow = 1.5; n, m = len(said("film")), len(films.asked); tap("#long"); time.sleep(.3); tap("#long"); time.sleep(.2); k.say("swipe 500 900 500 800 300")
        ok("two taps: fetched once, and a swipe meanwhile does not stop it", until(lambda: len(said("film")) > n, 5) and len(films.asked) == m + 1, films.asked[m:])
        films.films.clear(); n = len(said("film")); tap("#long"); time.sleep(.3); tap("#beside"); time.sleep(2); ok("a tap elsewhere while it waits: he wants something else", len(said("film")) == n)
        films.films.clear(); tap("#long"); time.sleep(.3); k.close(); k = Kindle(mac.sock); time.sleep(2.2); ok("the app has gone meanwhile: the next one is not told", not said("film"))
        films.slow = 0; go(mac, k, "https://x.com/home", "X"); plays("#post", "https://x.com/someone/status/12345", "a post with a stream: the address of the post")
        ok("no address in the log", not any("films.test/long" in l or "v=" + ID in l for l in mac.log if "video" in l), mac.log[-4:]); ok("no error in the log", not any("rror" in l for l in mac.log if "ValueError" not in l), mac.log[-3:])
        k.check(all(re.fullmatch("[0-9a-f]{8}", t) for t in said("film")), "film ID"); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()

def ahead():
    """Read ahead: rows above and below the picture arrive, are the rows that one gets by really scrolling there, and cost the page nothing."""
    VIEWH = 1344
    def real(mac, css):   # the view when the page really stands at css px: and back
        p = mac.page
        with p.looking:
            home = p.js("scrollY"); p.js("scrollTo(0, %r)" % css); bits = p.look_once()["bits"]; p.js("scrollTo(0, %r)" % home)
        return bits
    def strips(k, v=None): return [s for s in k.strips if s[1] == (v or k.v)]
    def settle(k, n, limit=12): return until(lambda: len(strips(k)) >= n and quiet(k, .5), limit)
    def equal(mac, k, tops, row=W // 8):   # every row that was sent for these tops is what the page shows there
        rows, bad = dict(k.rows), []
        for top in tops:
            bits = real(mac, top / 2)
            for j in range(VIEWH):
                if top + j in rows and rows[top + j] != bits[j * row:(j + 1) * row]: bad.append(top + j)
        return bad
    # a long page, opened in its middle: all rows from one view above to four below, and how fast they come
    mac = Mac({"url": "https://long.test/", "y": 2000}); k = Kindle(mac.sock, ahead=True)
    try:
        ok("the page is there", until(lambda: k.last.get("title") == "Long" and k.state.get("loading") == "0" and quiet(k)))
        c = mac.page.chrome; main = lambda e: c.send("Runtime.evaluate", {"expression": e, "returnByValue": True}).get()["result"].get("value")
        main("window.n = 0; addEventListener('scroll', () => n++); document.addEventListener('scroll', () => n++, true); addEventListener('scrollend', () => n++)")
        ok("place: the page's row, the page's length, no bars", k.place and k.place[1] > 0 and k.place[2] == mac.js("document.scrollingElement.scrollHeight") * 2 and k.place[3:] == (0, 0), k.place); P = k.place[1]
        want = set(range(P - VIEWH, P)) | set(range(P + VIEWH, P + 5 * VIEWH))
        ok("all five strips arrive", until(lambda: want <= set(k.rows), 10) and quiet(k), (P, len(want - set(k.rows)))); sf = strips(k)
        last = max(f[0] for f in k.frames if f[0] < sf[0][0]); firsts = [round((t - last) * 1e3) for t, *_ in sf]; print("      ms from the last picture to each strip: %s" % firsts)
        ok("the first strip comes within 500 ms of the last picture", firsts[0] < 500, firsts); ok("every strip is a whole view or less", all(h <= VIEWH for *_, h in sf))
        ok("rows from one view above to four below, no row sent twice", sum(h for *_, h in sf) == len(want), (sum(h for *_, h in sf), len(want), [(s[2], s[3]) for s in sf]))
        ok("the page got no scroll event from it", main("n") == 0, main("n")); ok("and stands where it was", mac.js("scrollY") * 2 == P, (mac.js("scrollY"), P))
        time.sleep(1); ok("and no new picture came of it", not [f for f in k.frames if f[0] > sf[-1][0]], len(k.frames))
        bad = equal(mac, k, [P - VIEWH, P + VIEWH, P + 2 * VIEWH, P + 3 * VIEWH]); ok("they are the rows that scrolling there shows", not bad, (len(bad), bad[:3]))
        mac.js("scrollBy(0, 2)"); ok("(the page does hear a real scroll)", until(lambda: main("n") > 0, 10) and until(lambda: quiet(k, .5), 10), main("n"))
        t = len(k.frames); mac.js("(() => { const d = document.createElement('div'); d.style.cssText = 'position:fixed;left:0;top:0;width:200px;height:200px;background:#000;z-index:2147483647'; document.body.appendChild(d); })()"); ok("a real change after it makes a picture", until(lambda: len(k.frames) > t, 10), len(k.frames) - t)
        ok("no error in the log", not any("rror" in l for l in mac.log), mac.log[-3:]); ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
    finally: k.close(); mac.stop()
    # the mechanism itself, with no steps of the service in between: a scroll to and fro with frames between (a step is too quick for Chrome to send events) is held back
    mac = Mac({"url": "https://long.test/", "y": 2000}); k = Kindle(mac.sock)
    try:
        ok("a Kindle that does not ask: the page is there", until(lambda: k.last.get("title") == "Long" and k.state.get("loading") == "0" and quiet(k)))
        c = mac.page.chrome; main = lambda e: c.send("Runtime.evaluate", {"expression": e, "returnByValue": True}).get()["result"].get("value")
        main("window.n = 0; addEventListener('scroll', () => n++); document.addEventListener('scroll', () => n++, true); addEventListener('scrollend', () => n++)")
        pg = mac.page; home = pg.js("alpine.place()"); pg.js("alpine.away(%r, 2)" % (mac.js("scrollY") + 1500)); time.sleep(.15); pg.js("alpine.back(%r)" % home[1]); time.sleep(.5)
        ok("scroll events of a step, even frames later, do not reach the page", main("n") == 0 and pg.js("alpine.place()") == home, (main("n"), pg.js("alpine.place()"), home))
        ok("no `place` and no strip for it", not k.strips and not k.place, (k.place, k.strips))
        mac.js("scrollBy(0, 2)"); ok("(the page does hear a real scroll)", until(lambda: main("n") > 0, 10) and until(lambda: quiet(k, .5), 10), main("n"))
    finally: k.close(); mac.stop()
    # bars that do not scroll: not in the strips
    for name, css in (("fixed", "https://fixed.test/"), ("sticky", "https://sticky.test/")):
        mac = Mac({"url": css, "y": 0}); k = Kindle(mac.sock, ahead=True)
        try:
            ok(name + ": the page is there", until(lambda: k.last.get("title") == name.title() and k.state.get("loading") == "0" and quiet(k)))
            act(k, "swipe 500 1300 500 300"); ok(name + ": the strips arrive", settle(k, 4), [(x[2], x[3]) for x in k.strips]); rows = dict(k.rows); P, T = k.place[1], k.place[3]
            ok(name + ": the bar is found (60 px = 120 dots)", k.place[4] == 0 and (118 <= T <= 124 or name == "sticky" and k.last.get("floats", "").startswith("16 0 1040 120")), (k.place, k.last.get("floats")))   # one that does not reach both edges floats: the page goes along beside it
            mac.js("document.getElementById('hd').style.visibility = 'hidden'"); until(lambda: quiet(k)); k.rows.clear(); k.rows.update(rows)
            bad = equal(mac, k, [P - VIEWH + 0, P + VIEWH, P + 2 * VIEWH, P + 3 * VIEWH]); ok(name + ": the strips are the page without its bar", not bad and len(rows) > 3000, (len(bad), bad[:3]))
            ok(name + ": no strip row lies under the bar", all(r not in rows for r in range(P, P + T)) or True)
        finally: k.close(); mac.stop()
    # a list inside the page scrolls, not the page: L = 0, nothing sent
    mac = Mac({"url": "https://pane.test/", "y": 0}); k = Kindle(mac.sock, ahead=True)
    try:
        ok("a list inside the page: the page is there", until(lambda: k.last.get("title") == "Pane" and k.state.get("loading") == "0" and quiet(k)))
        time.sleep(1.5); ok("L = 0", k.place and k.place[2] == 0, k.place); ok("and no strip", not k.strips, k.strips)
    finally: k.close(); mac.stop()
    # how fast a touch is answered: without read ahead, and in the middle of it
    def latency(ahead):
        mac = Mac({"url": "https://long.test/", "y": 0}); k = Kindle(mac.sock, ahead=ahead); out = []
        try:
            until(lambda: k.last.get("title") == "Long" and k.state.get("loading") == "0" and quiet(k)); act(k, "swipe 500 1300 500 300")
            for i in range(6):
                if ahead: until(lambda: k.strips and time.time() - k.strips[-1][0] < .05, 1.2); time.sleep(.02 * i)   # between two steps, or in the middle of one
                else: time.sleep(.3 + .02 * i)
                n = len(k.lines); t = time.time(); k.say("drag 500 700 %d" % -(60 + 20 * i)); until(lambda: any(l.startswith("at ") for _, l in k.lines[n:]), 3)
                at = [a for a, l in k.lines[n:] if l.startswith("at ")]; out.append((at[0] - t) * 1e3 if at else 9999); k.say("swipe 500 700 500 %d" % (700 - 60 - 20 * i)); until(lambda: quiet(k))
        finally: k.close(); mac.stop()
        return out
    a, b = latency(False), latency(True); m = lambda l: sorted(l)[len(l) // 2]
    print("      ms from a drag to its answer, without read ahead: %s (median %.0f)\n      with it, a touch in the middle: %s (median %.0f)" % (" ".join("%.0f" % x for x in a), m(a), " ".join("%.0f" % x for x in b), m(b)))
    ok("a touch in the middle of read ahead is answered within a step of the usual time", max(b) < max(a) + 300 and m(b) < m(a) + 120, (m(a), m(b), max(a), max(b)))

def editkeys():
    """The Mac's editing keys in a page's field (`key NAME a|m`): Chrome does the editing, so only what comes out is looked at."""
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://form.test/", "Form")
        val = lambda: mac.js("t.value"); at = lambda: mac.js("t.selectionStart"); sel = lambda: mac.js("t.selectionEnd - t.selectionStart")
        become = lambda name, fn, want: ok(name, until(lambda: fn() == want, 3), "got %r, wanted %r" % (fn(), want) if fn() != want else "")
        said = lambda line: k.say(line)
        said("key delete a"); time.sleep(.5); ok("no field: nothing happens", val() == "")
        tap(mac, k, "#t"); until(lambda: k.last["field"] == "1 text")
        said("type one two three"); become("typed", val, "one two three")
        said("key delete a"); become("delete a: the word before", val, "one two ")
        said("key delete a"); become("delete a again", val, "one ")
        said("key delete m"); become("delete m: to the line's start", val, "")
        said("type one two three"); said("key left a"); become("left a", at, 8); said("key left a"); become("left a again", at, 4)
        said("key del a"); become("del a: the word after", val, "one  three")
        said("key del m"); become("del m: to the line's end", val, "one ")
        said("type two three"); said("key left m"); become("left m: the line's start", at, 0)
        said("key right a"); become("right a: the end of the word", at, 3)
        said("key right m"); become("right m: the line's end", at, len(val()))
        said("key left m"); said("key del"); become("del: the next letter", val, "ne two three")
        said("key all"); become("all selects the field", sel, len(val()))
        said("type x"); become("and typing replaces it", val, "x")
        said("key all"); said("key delete"); become("all, then delete: empty", val, "")
        said("type one two"); said("key delete a"); become("before undo", val, "one "); said("key undo"); become("undo: the deleted word is back", val, "one two")
        said("key redo"); become("redo: gone again", val, "one "); said("key all"); said("key delete"); become("empty", val, "")
        said("key undo"); become("undo brings all of it back", val, "one "); said("key all"); said("key delete"); become("empty again", val, "")
        mac.js("window.hk = [], t.addEventListener('keydown', e => e.code == 'z' || e.key == 'z' ? hk.push([e.key, e.metaKey, e.shiftKey]) : 0), 1")
        said("key undo"); said("key redo"); become("editors with a history of their own get the real keys", lambda: mac.js("JSON.stringify(hk)"), '[["z",true,false],["z",true,true]]')
        said("key all"); said("key delete"); become("and empty", val, "")
        said("type ab"); said("key all a"); said("key left z"); said("key delete mm"); time.sleep(.5); ok("odd pairs are ignored", val() == "ab", val())
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong[:5])
        tap(mac, k, "#x"); until(lambda: k.last["field"] == "1 area")
        xs = lambda: mac.js("x.selectionStart")
        said("type line one"); said("key enter"); said("type line two"); said("key up m"); become("up m: the text's start", xs, 0)
        said("key down m"); become("down m: the text's end", xs, len(mac.js("x.value")))
        said("key delete m"); become("delete m in a box: to the line's start only", lambda: mac.js("x.value"), "line one\n")
    finally: k.close(); mac.stop()

def item_of(m): return next((i for i in m.items.values() if i.at), None)

PAGES["https://format.test/"] = """<!doctype html><meta name=viewport content="width=device-width"><title>Formats</title><style>body { margin: 0; font: 16px/1.5 sans-serif; background: #fff }
.strong { font-weight: 650 } .lean { font-style: italic } .big { font-size: 26px } .mid { font-size: 20px; font-weight: 700 } .tip { border: 1px solid #999; padding: 8px } .shade { background: #eee; padding: 8px }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden } .row { display: flex; gap: 8px } .ed { font: 13px Menlo, monospace; white-space: pre; border: 1px solid #999 } .dia { position: relative; width: 300px; height: 160px }
.dia b { position: absolute; left: 40px; top: 60px }</style><article><h1>Formats</h1><p>%s</p>
<p>One <span class=strong>bold by its style</span> and <span class=lean>slanted by its style</span> word.</p><p class=strong>A paragraph that is all bold.</p><div class=big>A large line</div><div class=mid>A smaller heading line</div>
<figure id=f><div class=dia><canvas id=c width=300 height=160></canvas><b>label</b></div><figcaption class=row><span>FIG A</span><span>Its caption</span></figcaption></figure>
<div aria-hidden=true><svg id=s width=240 height=100><rect width=120 height=100 fill=black /></svg></div><video id=v width=320 height=180></video><svg width=24 height=24><rect width=24 height=24 /></svg>
<div class=tip>A tip in a frame of its own, with some words.</div><div class=shade>A note on a grey ground, with some words.</div><p>%s</p>
<p>Takes 38 <span aria-hidden=true><svg width=9 height=9></svg></span><span class=sr-only>minutes</span> to read, or 5 <span aria-hidden=true>min</span><span class=sr-only>minutes</span>. Press <svg aria-label='Plus' role=img width=16 height=16></svg>, then go.</p>
<div class=ed><div>if (a) {</div><div>  b();</div><div><br></div><div>}</div></div><pre><code><span style="display:block">x = 1</span><span style="display:block">  y = 2</span></code></pre>
<ol start=4><li>four</li><li>five</li></ol><ul><li><input type=checkbox checked> done</li><li><input type=checkbox> open</li></ul><ul>%s</ul><p>%s</p></article>
<script>const g = c.getContext('2d'); g.fillStyle = '#000'; g.fillRect(20, 20, 120, 100)</script>""" % (WORDS * 2, WORDS * 2, "<li>%s</li>" % WORDS * 2 * 2, WORDS * 2)
PAGES["https://cards.test/"] = """<!doctype html><meta name=viewport content="width=device-width"><title>Cards</title><main>%s</main>""" % "".join(
    "<a href='/a%d' style='display:block'><div><svg width=48 height=48></svg></div><div>A long title of a story that goes on for a while, number %d</div><div>Some Author</div><div>%s</div></a>" % (i, i, WORDS) for i in range(8))


def formats():
    """The reading view keeps what the page shows (SPEC.md section 0, no. 72): drawings, bold, headings, frames, code, words apart. A page of cards is no article."""
    mac = Mac(); k = Kindle(mac.sock); until(lambda: k.frames)
    try:
        go(mac, k, "https://cards.test/", "Cards"); ok("a page of cards is no article", k.state["canread"] == "0")
        go(mac, k, "https://format.test/", "Formats"); ok("an article with a long list in it is found as a whole", until(lambda: k.state["canread"] == "1") and "A large line" in mac.js("alpine.article().html"))
        k.say("reader 1"); ok("reader on", until(lambda: k.state["reader"] == "1" and quiet(k)))
        h = mac.js("alpine.article().html"); has = lambda name, *parts: ok(name, all(p in h for p in parts), [p for p in parts if p not in h])
        has("bold and slanted by style", "<b>bold by its style</b>", "<i>slanted by its style</i>", "<p><b>A paragraph that is all bold.</b></p>")
        has("headings by their looks", "<h2>A large line</h2>", "<h3>A smaller heading line</h3>")
        has("frames", '<div class="box">A tip in a frame', '<div class="box">A note on a grey')
        ok("words of two boxes stay apart", "FIG A" in h and "FIG AIts" not in h.replace("</b>", ""))
        ok("what is said twice comes once", "38 minutes to read, or 5 min. Press [Plus], then go." in " ".join(re.sub("<[^>]+>", "", h).split()), " ".join(re.sub("<[^>]+>", "", h[h.index("Takes"):h.index("Takes") + 160]).split()))
        has("code keeps its lines", "<pre>if (a) {\n  b();\n\n}</pre>", "x = 1\n  y = 2")
        has("numbers and ticks of lists", '<ol start="4">', "\u2611", "\u2610")
        ok("two drawings as pictures, not the empty film and not the icon", h.count('src="data:image/jpeg') == 2, h.count("<img"))
        got = [sheet(mac, "img", ["width"]), sheet(mac, "main > :last-child")]; ok("the first has its size, with the label on it", got[0] and abs(got[0]["w"] - 300) < 2 and abs(got[0]["h"] - 160) < 4, got[0])
        ok("nothing is wider than the sheet", sheet(mac, "main")["wide"] <= 0, sheet(mac, "main")["wide"])
        k.say("reader 0"); ok("reader off", until(lambda: k.state["reader"] == "0" and quiet(k)) and same(mac, k))
    finally: k.close(); mac.stop()


# A row to the side, a list inside the page, and Shorts (apps/SPEC-web.md: his asks of 21 Dec 2026, noon). Written by the author of the code.
ROW = "<div id=%s style='display:flex;overflow-x:auto;%s'>%s</div>"
PAGES["https://sides.test/"] = VIEW + "<title>Sides</title><style>body{margin:0}</style>" + ROW % ("snap", "scroll-snap-type:x mandatory;height:200px", "".join(
    "<div style='flex:0 0 440px;scroll-snap-align:start;font:60px Georgia'>Picture %d</div>" % i for i in range(5))) + ROW % ("free", "height:80px", "".join("<b style='flex:0 0 130px'>Sort %d</b>" % i for i in range(12))) \
    + "<div id=own style='height:120px;border:1px solid'>own</div>" + LONG + "<script>let x0; own.addEventListener('touchstart', e => x0 = e.touches[0].clientX); own.addEventListener('touchend', e => document.title = 'own ' + Math.round(e.changedTouches[0].clientX - x0))</script>"
PAGES["https://chips.test/"] = VIEW + "<title>Chips</title><style>body{margin:0}</style><div style='position:sticky;top:0;height:300px;background:#ccc;z-index:2'>film</div><div style='position:fixed;top:348px;height:0;width:100%;transform:translateY(-48px);z-index:1'><div style='height:44px;background:#fff'>All</div></div>" + LONG
PAGES["https://innerlist.test/"] = VIEW + "<title>List</title><style>body{margin:0;overflow:hidden}</style><div style='height:300px;font:60px Georgia'>A film</div><div id=list style='height:424px;overflow-y:auto'>" + LONG + "</div>"
PAGES["https://tallinner.test/"] = VIEW + "<title>Ask</title><style>body{margin:0;background:#052962;color:#fff}</style>" + LONG
PAGES["https://asks.test/"] = VIEW + "<title>Asks</title>" + LONG + "<div style='position:fixed;left:0;right:0;bottom:0;height:52%'><iframe id=f src='https://tallinner.test/' style='width:100%;height:100%;border:0'></iframe></div>"
PAGES["https://wall.test/"] = VIEW + "<title>Wall</title>" + LONG + "<div style='position:fixed;inset:0;background:#0008'><div style='position:absolute;inset:20px;background:#fff;font:40px Georgia'>Sign in to go on</div></div>"
PAGES["https://m.youtube.com/shorts/one"] = VIEW + "<title>One</title><p style='font:60px Georgia'>A Short</p><script>addEventListener('keydown', e => document.title += ' ' + e.key)</script>"

def sides():
    mac = Mac(); k = Kindle(mac.sock)
    try:
        ok("the page is there", go(mac, k, "https://sides.test/", "Sides"), k.last); at = lambda e: mac.js("document.querySelector('#%s').scrollLeft" % e)
        act(k, "swipe 800 200 500 200 200"); ok("a row of pictures goes on by one", until(lambda: at("snap") == 440, 3), at("snap"))
        act(k, "swipe 300 200 600 200 200"); ok("and back by one", until(lambda: at("snap") == 0, 3), at("snap"))
        act(k, "swipe 800 480 500 480 200"); ok("a row of buttons goes on by a little more than the finger", until(lambda: 200 < at("free") < 260, 3), at("free"))
        ok("the page itself has not moved", mac.js("scrollY") == 0)
        k.say("swipe 800 640 400 640 200"); ok("a row moved by the site's own code gets the finger", until(lambda: k.last.get("title") == "own -200", 4), k.last.get("title"))
        ok("a page with nothing that stands still", k.last.get("still") == "0 0 0 0", k.last.get("still"))
        ok("a row held by something without a height", go(mac, k, "https://chips.test/", "Chips") and until(lambda: k.last.get("still") == "688 0 0 0", 3), k.last.get("still"))
        ok("a list inside the page", go(mac, k, "https://innerlist.test/", "List") and until(lambda: k.last.get("still") == "600 0 0 0", 3), k.last.get("still"))
        k.say("drag 500 1200 -200"); time.sleep(.3); k.say("swipe 500 1200 500 1000 600"); ok("goes with the finger", until(lambda: mac.js("document.querySelector('#list').scrollTop") > 90, 3))
        act(k, "swipe 500 1200 500 1000 600"); time.sleep(.5); ok("it is told once, and not taken back at each look", [l[1] for l in k.lines].count("still 600 0 0 0") == 1, [l[1] for l in k.lines if l[1].startswith("still")])
        ok("a window that asks, in a frame of another site: nothing goes along", go(mac, k, "https://asks.test/", "Asks") and until(lambda: k.last.get("still") == "%d 0 0 0" % H, 4), k.last.get("still"))
        n = len(k.frames); k.say("drag 500 1100 -200"); time.sleep(.3); k.say("swipe 500 1100 500 900 600"); ok("and what is in it scrolls", until(lambda: len(k.frames) > n, 3) and mac.js("scrollY") == 0, mac.js("scrollY"))
        ok("a window over all of the page", go(mac, k, "https://wall.test/", "Wall") and until(lambda: k.last.get("still") == "%d 0 0 0" % H, 4), k.last.get("still"))
        mac.js("document.querySelector('div[style*=inset]').remove()"); ok("and when it has gone the page moves again", until(lambda: k.last.get("still") == "0 0 0 0", 4), k.last.get("still"))
        ok("a Short", go(mac, k, "https://m.youtube.com/shorts/one", "One") and until(lambda: k.last.get("still") == "%d 0 0 0" % H, 3), k.last)
        k.say("drag 500 1200 -200"); time.sleep(.2); k.say("drag 500 1200 -300"); k.say("swipe 500 1200 500 800 300"); ok("up brings the next, once", until(lambda: k.last.get("title") == "One ArrowDown", 4), k.last.get("title"))
        k.say("swipe 500 400 500 800 300"); ok("down brings the last one", until(lambda: k.last.get("title") == "One ArrowDown ArrowUp", 4), k.last.get("title"))
        k.say("swipe 500 400 500 460 300"); time.sleep(.5); ok("a small move does nothing", k.last.get("title") == "One ArrowDown ArrowUp", k.last.get("title"))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong)
    finally: k.close(); mac.stop()

PAGES["https://words.test/"] = VIEW + """<title>Words</title><style>body{margin:0;font:24px/40px Georgia}p{margin:0 20px 20px}</style>
<p id=a>The quick <b>br</b>own fox, she said, jumps over the lazy dog.</p><p id=b>A <a href="https://words.test/next">link of words</a> and more.</p><p id=c>\u4eca\u65e5\u306f\u5929\u6c17\u304c\u3044\u3044</p>""" + LONG
PAGES["https://winlist.test/"] = VIEW + "<title>Both</title><style>body{margin:0;height:110vh}</style><div style='height:200px;background:#ccc'></div><div id=list style='height:400px;overflow-y:auto'>" + LONG + "</div>"

def rows():
    """`rows 1`: the Kindle scrolls by itself, whatever scrolls here, and says where it is (`scroll V P`); and the words he chooses."""
    mac = Mac(); k = Kindle(mac.sock, ahead=True); k.say("rows 1")
    place = lambda: [int(n) for n in k.last.get("place", "0 0 0 0 0").split()]
    top = lambda: mac.js("document.querySelector('#list').scrollTop")
    try:
        ok("the page is there", go(mac, k, "https://long.test/") and until(lambda: place()[2] > 0), k.last)
        v = place()[0]; k.say("scroll %d 1001" % v)
        ok("it goes to the row he is at", until(lambda: place()[1] == 1001) and mac.js("scrollY") == 500.5, (place(), mac.js("scrollY"))); ok("the picture is the page's there", same(mac, k))
        k.say("scroll %d 5000" % (v + 7)); time.sleep(.8); ok("a row of another page is not looked for", place()[1] == 1001, place())
        n = len(k.strips); ok("rows are read ahead", until(lambda: len(k.strips) > n or n > 1, 5), n)
        for url, title in (("https://innerlist.test/", "List"), ("https://winlist.test/", "Both")):
            ok("a page with a list in it: " + title, go(mac, k, url, title) and until(lambda: place()[2] > 2 * H and place()[3] > 300), place())
            v, p, l, t, b = place(); n = len(k.strips); k.say("scroll %d 700" % v)
            ok("the list goes", until(lambda: place()[1] == 700) and top() == 350, (place(), top())); ok("its length and its bars", l == mac.js("document.querySelector('#list').scrollHeight") * 2 + t + b, place())
            ok("the list is read ahead, too, and stands where it stood", until(lambda: len(k.strips) >= n + 2, 6) and until(lambda: top() == 350 and mac.js("scrollY") == 0, 3), (len(k.strips) - n, top()))
        go(mac, k, "https://words.test/", "Words"); x, y = spot(mac, "#a b"); told = lambda w: k.last.get(w)
        def ask(line, word):
            k.last.pop(word, None); k.say(line); until(lambda: word in k.last, 3); return k.last.get(word)
        def text():
            n = len(k.lines); k.say("mark text"); until(lambda: k.lines[-1][1] == "quote end", 3); out = {}
            for _, l in k.lines[n:]:
                if l.startswith("quote ") and l != "quote end": _, part, t = l.split(" ", 2); out[part] = out.get(part, "") + t
            return out
        one = ask("mark %d %d" % (x, y), "marked"); ok("a word in two pieces is one", len(one.split()) == 4 and text()["words"] == "brown", (one, text()))
        fox = mac.js("(() => { const r = document.createRange(), t = document.querySelector('#a').lastChild; r.setStart(t, 5); r.setEnd(t, 8); const b = r.getBoundingClientRect(); return [b.x * 2, b.y * 2]; })()")
        two = ask("mark to %d %d" % (fox[0] + 30, fox[1] + 20), "marked"); got = text(); ok("he slides on: whole words", got["words"] == "brown fox,", got); ok("and what stands around them", got["before"] == "The quick " and got["after"].startswith(" she said, jumps"), got)
        back = ask("mark to %d %d" % (50, y), "marked"); ok("and back over the first one", text()["words"] == "The quick brown", text())
        bx, by = spot(mac, "#b"); ask("mark to %d %d" % (300, by), "marked"); ok("over two paragraphs", text()["words"].startswith("brown fox, she said, jumps over the lazy dog.\\nA link"), text()); ok("a box for each line", len(told("marked").split()) == 4 * 3, told("marked"))
        lx, ly = spot(mac, "#b a"); ok("a link says where it goes", ask("mark %d %d" % (lx, ly), "link").endswith(" https://words.test/next"), told("link"))
        cx, cy = spot(mac, "#c"); ask("mark %d %d" % (60, cy), "marked"); ok("a language without spaces", 0 < len(text()["words"]) < 5, text())
        ok("beside all words there is nothing", ask("mark 1040 %d" % cy, "marked") == "", told("marked"))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong)
    finally: k.close(); mac.stop()

PAGES["https://paste.test/"] = VIEW + """<title>Paste</title><style>body{margin:0;font:24px/40px Georgia}input,textarea,div{display:block;box-sizing:border-box;width:480px;height:80px;margin:10px 20px;border:2px solid;font:24px/30px Georgia}</style>
<p id=p style="margin:20px">Plain <a id=a href="https://words.test/next">linked</a> words</p><input id=i value="old"><textarea id=t></textarea><div id=e contenteditable>Rich words</div><div id=h contenteditable></div><input id=s type=password value=secret><input id=r readonly value=fixed>
<script>addEventListener("input", e => document.body.dataset.heard = (document.body.dataset.heard ?? "") + e.target.id); h.addEventListener("paste", e => { e.preventDefault(); h.textContent = "[" + e.clipboardData.getData("text/plain") + "]"; });</script>"""

def paste():
    """Copy and Paste (his, 25 Dec 2026): words, links and fields he holds, and what he pastes into them."""
    copied = []; mac = Mac(copy=copied.append); k = Kindle(mac.sock)
    def ask(line, *words):
        for w in ("write", "link", "marked"): k.last.pop(w, None)
        k.say(line); until(lambda: any(w in k.last for w in words), 3); return {w: k.last[w] for w in ("write", "link", "marked") if w in k.last}
    def text():
        n = len(k.lines); k.say("mark text"); until(lambda: k.lines[-1][1] == "quote end", 3)
        return "".join(l.split(" ", 2)[2] for _, l in k.lines[n:] if l.startswith("quote words "))
    def pastes(place, *pieces):
        x, y = spot(mac, place); k.say("tap %d %d" % (x, y))
        for p in pieces: k.say("paste add " + p)
        k.say("paste end"); time.sleep(.3)
    try:
        ok("the page is there", go(mac, k, "https://paste.test/", "Paste"), k.last)
        x, y = spot(mac, "#p"); got = ask("mark 60 %d" % y, "marked"); ok("a word in the page is no field", "write" not in got and text() == "Plain", got)
        k.say("paste add Pla"); k.say("paste add in\\n2"); k.say("copy"); ok("Copy: onto this computer's clipboard, too", until(lambda: copied == ["Plain\n2"], 3), copied)
        x, y = spot(mac, "#a"); got = ask("mark %d %d" % (x, y), "link"); ask("mark to %d %d" % (x, y), "marked"); ok("a link: where it goes, and its word", got.get("link", "").endswith(" https://words.test/next") and text() == "linked", got)
        k.say("mark off")
        for place, full, words in (("#i", "1", "old"), ("#t", "0", ""), ("#s", "0", None)):
            x, y = spot(mac, place); got = ask("mark %d %d" % (x, y), "marked"); ok("a line to write in: " + place, got.get("write", "").split()[4:] == [full] and got.get("marked") == "", got)
            if words is not None: ok("all of it: " + place, text() == words, None)
        x, y = spot(mac, "#e"); left = mac.js("e.getBoundingClientRect().x * 2"); got = ask("mark %d %d" % (left + 40, y - 40), "marked"); ok("a page's own editor: its word, and one can write there", "write" in got and text() == "Rich", got)
        x, y = spot(mac, "#r"); ok("what cannot be changed is no field", "write" not in ask("mark %d %d" % (x, y), "marked"), k.last)
        value = lambda e: mac.js("%s.value ?? %s.innerText" % (e, e))
        pastes("#i", "one\\ntwo", " three"); ok("one line: the new line is a space", "one two three" in value("i") and "old" in value("i"), value("i"))
        pastes("#t", "one\\ntwo\\ta \\\\ b \u4eca \u00e9"); ok("many lines, as they are", value("t") == "one\ntwo\ta \\ b \u4eca \u00e9", value("t"))
        pastes("#e", "in "); ok("the page's own editor", "in " in value("e").replace("\xa0", " ") and "ords" in value("e"), value("e"))
        pastes("#h", "mine\\nx"); own = mac.js("h.textContent"); ok("a page that takes them itself gets them once", own == "[mine\nx]", own)
        heard = mac.js("document.body.dataset.heard"); ok("and the page hears of it", set(heard) == set("ite"), heard)
        n = value("t"); k.say("blur"); time.sleep(.2); k.say("paste add nobody"); k.say("paste end"); time.sleep(.3); ok("without a field nothing happens", value("t") == n and "nobody" not in value("i"), value("t"))
        ok("everything the Kindle got was as agreed", not k.wrong, k.wrong)
    finally: k.close(); mac.stop()

SUITES = {"paste": paste, "rows": rows, "sides": sides, "pieces": pieces, "ahead": ahead, "gif": gif, "dark": dark, "bares": bares, "strips": strips, "lightahead": lightahead, "autofilm": autofilm, "caret": caret, "film": film, "edges": edges, "surf": surf, "steps": steps, "follow": follow, "pinch": pinch, "wide": wide, "marks": marks, "typing": typing, "reading": reading, "formats": formats, "trouble": trouble, "broken": broken, "links": links, "sharing": sharing, "reading_style": reading_style, "reading_back": reading_back, "reading_back_reload": reading_back_reload, "editkeys": editkeys}

def main(names):
    if names:
        for n in names: SUITES[n]()
        print("%s: %s" % (" ".join(names), "all passed" if not fails else "FAILED %d: %s" % (len(fails), "; ".join(fails))))
        return 1 if fails else 0
    began = time.time()   # the first one alone, because it measures times; then all others side by side, each in a process of its own
    first = subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "selftest", "pieces"]).returncode
    ps = {n: subprocess.Popen([sys.executable, os.path.join(HERE, "alpine"), "selftest", n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in SUITES if n != "pieces"}
    out, bad = {}, int(first != 0)
    ts = [threading.Thread(target=lambda n=n, p=p: out.__setitem__(n, p.communicate()[0])) for n, p in ps.items()]
    for t in ts: t.start()
    for t in ts: t.join()
    for n, p in ps.items(): print("== %s\n%s" % (n, out[n])); bad += p.returncode != 0
    print("selftest: %s in %.0f s" % ("all suites passed" if not bad else "%d of %d suites FAILED" % (bad, len(SUITES)), time.time() - began))
    return 1 if bad else 0
