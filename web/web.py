#!/usr/bin/env python3
"""web.py: real web pages on the Kindle, first small version (20 Dec 2026).

Chrome runs on this Mac without a window and draws the page. Each view goes to the Kindle as a black-and-white
picture, and the Kindle's touches come back: a tap clicks, a swipe up or down turns one screen, a swipe right goes
back, a swipe left goes forward. No typing, no reading view yet.

The Kindle side is Lab (already on the Kindle): open Lab and tap "Mac" in its bottom bar. Nothing is installed
on the Kindle: the touch reader below runs there from memory.

  ./web.py [URL]                 run (default: start.html, a page of links)
  ./web.py --check URL OUT.png   draw one page into OUT.png as the Kindle would show it, without the Kindle
                                 (also OUT-2.png: one screen further down; prints the times)
  ./web.py --selftest            fake finger lines on start.html, no Kindle, no network; checks what Chrome did
  --host NAME                    the Kindle's SSH name (default kindle-usb)
Candidates for sharper letters (not the default yet):
  --dither ed|atkinson|threshold[:N]|mixed[:N]   error diffusion (default), Atkinson's, a plain cut at grey N
                                 (default 128), or a cut (default 160) for letters with Atkinson inside pictures
  --crisp                        letters without grey edges (font smoothing off)
  --ink                          force black text, no background colours (also hides white logos and icons)
  --light                        ask sites for their light colours (headless Chrome follows the Mac's dark mode)
  --zoom Z                       dots per CSS unit (default 2; 2.5 = page 429 wide, bigger letters)

Sign-ins are kept in web/profile (cookies: private, never copy it anywhere).
"""
import base64, fcntl, hashlib, json, os, queue, select, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE = os.path.join(HERE, "profile")
W, H, LAB_H = 1072, 1352, 1448      # Lab shows our picture in its top 1352 rows; its own bar keeps the rest
ZOOM = 2.0                          # the page is laid out 536 wide and drawn at 2 dots per unit: phone-sized letters
CSS_W, CSS_H = round(W / ZOOM), round(H / ZOOM)
ROW = W // 8
DITHER, CRISP, INK, LIGHT = "ed", False, False, False   # see --dither, --crisp, --ink, --light
# Changes to every page for --crisp and --ink (a style sheet, added as soon as the page has a body).
STYLE = """(css => { const add = () => { const s = document.createElement('style'); s.textContent = css;
  (document.head || document.documentElement).appendChild(s); };
  if (document.documentElement) add(); else document.addEventListener('DOMContentLoaded', add); })(%s);"""
# Where the pictures are on screen, in Kindle dots, biggest first (for --dither mixed).
PICTURES = """(() => { const z = %s, out = [];
  for (const e of document.body ? document.body.querySelectorAll('*') : []) {
    if (!/^(IMG|VIDEO|CANVAS|svg|PICTURE|IFRAME)$/.test(e.tagName) && !getComputedStyle(e).backgroundImage.includes('url(')) continue;
    const r = e.getBoundingClientRect(), x = Math.max(0, r.left), y = Math.max(0, r.top);
    const w = Math.min(innerWidth, r.right) - x, h = Math.min(innerHeight, r.bottom) - y;
    if (w > 2 && h > 2) out.push([x, y, w, h].map(v => Math.round(v * z))); }
  return out.sort((a, b) => b[2] * b[3] - a[2] * a[3]); })()"""
CRISP_CSS ="* { -webkit-font-smoothing: none !important; }"
INK_CSS = ("*, *::before, *::after { color: #000 !important; background-color: transparent !important; "
           "text-shadow: none !important; } html { background-color: #fff !important; }")
# Without this, sites see "HeadlessChrome" and many refuse it.
AGENT = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36"
# Links that want a new tab would open where the Kindle cannot see them: keep them in this tab.
SAME_TAB = """document.addEventListener('click', e => { const a = e.target.closest && e.target.closest('a[target]');
  if (a) a.removeAttribute('target'); }, true); window.open = u => { location.href = u; return window; };"""

log_file = open(os.path.join(HERE, "web.log"), "a")
def log(msg):
    line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    log_file.write(line + "\n"); log_file.flush()


class Chrome:
    """Chrome without a window, driven through two pipes (its fd 3 and 4), so no network port is opened."""
    def __init__(self):
        to_r, to_w = os.pipe()
        from_r, from_w = os.pipe()
        hi_r, hi_w = fcntl.fcntl(to_r, fcntl.F_DUPFD, 20), fcntl.fcntl(from_w, fcntl.F_DUPFD, 20)
        def wire():  # in the new process, before Chrome starts
            os.dup2(hi_r, 3); os.dup2(hi_w, 4)
        self.p = subprocess.Popen(
            [CHROME, "--headless=new", "--remote-debugging-pipe", "--user-data-dir=" + PROFILE, "--no-first-run",
             "--no-default-browser-check", "--hide-scrollbars", "--window-size=%d,%d" % (CSS_W, CSS_H), "about:blank"],
            preexec_fn=wire, close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for fd in (to_r, from_w, hi_r, hi_w): os.close(fd)
        self.w, self.r, self.buf, self.n, self.session = to_w, from_r, b"", 0, None
        self.loads, self.loaded_at = 0, 0  # pages finished loading, and when the last one did
        self.on_event = None               # optional: called with every message that is not an answer
        target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.call("Page.enable")
        self.call("Emulation.setDeviceMetricsOverride", {"width": CSS_W, "height": CSS_H, "deviceScaleFactor": ZOOM, "mobile": True})
        self.call("Emulation.setUserAgentOverride", {"userAgent": AGENT})
        self.call("Emulation.setTouchEmulationEnabled", {"enabled": True})
        self.call("Page.addScriptToEvaluateOnNewDocument", {"source": SAME_TAB})
        css = (CRISP_CSS if CRISP else "") + (INK_CSS if INK else "")
        if css: self.call("Page.addScriptToEvaluateOnNewDocument", {"source": STYLE % json.dumps(css)})
        # Headless Chrome follows the Mac's dark mode, and many sites then turn white-on-black.
        if LIGHT: self.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]})

    def send(self, method, params=None):  # without waiting for the answer
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if self.session: msg["sessionId"] = self.session
        os.write(self.w, json.dumps(msg).encode() + b"\0")
        return self.n

    def call(self, method, params=None):
        me = self.send(method, params)  # on_event may send more while we wait: keep our own number
        while True:
            m = self.next()
            if m.get("id") == me:
                if "error" in m: raise RuntimeError("%s: %s" % (method, m["error"].get("message")))
                return m.get("result", {})

    def next(self):  # the next message from Chrome
        while b"\0" not in self.buf:
            more = os.read(self.r, 1 << 20)
            if not more: raise RuntimeError("Chrome has stopped")
            self.buf += more
        raw, self.buf = self.buf.split(b"\0", 1)
        m = json.loads(raw)
        if m.get("method") == "Page.loadEventFired": self.loads += 1; self.loaded_at = time.time()
        if "method" in m and self.on_event: self.on_event(m)
        return m

    def wait_load(self, since, timeout=15):  # True once a page finished loading after the time `since`
        end = time.time() + timeout
        while self.loaded_at < since:
            if time.time() > end: return False
            if select.select([self.r], [], [], max(0, end - time.time()))[0] or b"\0" in self.buf: self.next()
        return True
    def js(self, expression):
        return self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True}).get("result", {}).get("value")

    def png(self):
        return base64.b64decode(self.call("Page.captureScreenshot", {"format": "png"})["data"])
    def rects(self):  # where the pictures are, only needed for --dither mixed
        return (self.js(PICTURES % ZOOM) or ()) if DITHER.startswith("mixed") else ()
    def bits(self):  # the current view as the Kindle's picture
        png = self.png()
        return to_bits(png, rects=self.rects())
    def url(self):
        return self.call("Runtime.evaluate", {"expression": "location.href"}).get("result", {}).get("value", "?")
    def click(self, x, y):
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1})
    def wheel(self, x, y, dy):  # as a mouse wheel at that place, so lists that scroll inside the page move too
        self.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": 0, "deltaY": dy})
    def stop(self):
        try: self.call("Browser.close")
        except Exception: pass
        try: self.p.wait(5)
        except Exception: self.p.kill()


def to_bits(png, dither=None, rects=()):
    """A PNG as the Kindle's picture: 1 bit a dot, 1 = black. Letters stay sharp, photos become dots.
    rects: where the pictures are (screen dots), for --dither mixed."""
    dither = dither or DITHER
    grey = "scale=%d:%d:flags=area,format=gray" % (W, H)
    cut = int(dither.split(":")[1]) if ":" in dither else (160 if dither.startswith("mixed") else 128)
    if dither.startswith("threshold"):  # a plain cut: darker than N becomes black
        graph = "[0]%s,lut=y='if(lt(val,%d),0,255)'" % (grey, cut)
    elif dither.startswith("mixed"):    # a plain cut for letters, Atkinson's dots inside pictures
        mask = "".join(",drawbox=x=%d:y=%d:w=%d:h=%d:color=white:t=fill" % tuple(r) for r in rects[:80])
        graph = ("color=c=white:s=16x16,format=rgb24,drawbox=w=16:h=8:color=black:t=fill[p];"
                 "color=c=black:s=%dx%d,format=gray%s[m];[0]%s,split[a][b];[a]lut=y='if(lt(val,%d),0,255)'[t];"
                 "[b]eq=contrast=1.25,format=rgb24[i];[i][p]paletteuse=dither=atkinson,format=gray[d];"
                 "[t][d][m]maskedmerge" % (W, H, mask, grey, cut))
    else:
        # ffmpeg's own error diffusion into 1 bit (-sws_dither ed) is broken in ffmpeg 9: the error piles up along
        # each row and wipes out the right part of letters. paletteuse with a black-and-white palette does it right.
        graph = ("color=c=white:s=16x16,format=rgb24,drawbox=w=16:h=8:color=black:t=fill[p];"
                 "[0]%s,eq=contrast=1.25,format=rgb24[i];[i][p]paletteuse=dither=%s,format=gray"
                 % (grey, "atkinson" if dither == "atkinson" else "floyd_steinberg"))
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "image2pipe", "-i", "-", "-filter_complex", graph, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "monow", "-"], input=png, stdout=subprocess.PIPE, check=True).stdout
    if len(out) != ROW * H: raise RuntimeError("picture has %d bytes, wanted %d" % (len(out), ROW * H))
    return out

def frame(bits):  # what goes down the pipe to Lab: its 4-letter mark, our rows, then white for Lab's own bar
    return b"LAB1" + bits + bytes(ROW * (LAB_H - H))

def save_png(bits, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "monow", "-s", "%dx%d" % (W, H),
                    "-i", "-", path], input=bits, check=True)


# Runs on the Kindle from memory (python3 -c). Prints one line per finger: "x1 y1 x2 y2 ms" in screen dots.
TOUCH_READER = r'''
import fcntl, os, struct, sys
W, H = 1072, 1448
fd = -1
for n in range(8):
    try:
        f = os.open("/dev/input/event%d" % n, os.O_RDONLY)
        ax = struct.unpack("<6i", fcntl.ioctl(f, 0x80184540 + 0x35, bytes(24)))
        ay = struct.unpack("<6i", fcntl.ioctl(f, 0x80184540 + 0x36, bytes(24)))
        if ax[2] > ax[1] and ay[2] > ay[1]: fd = f; break
        os.close(f)
    except OSError:
        pass
if fd < 0: sys.exit("no touch panel found")
x = y = 0
try:
    x, y = [int(v) for v in open("/run/own/touch").read().split()[:2]]   # the kernel leaves out a place that did not change
except Exception:
    pass
down = False; start = None; t0 = 0
while True:
    rec = os.read(fd, 16)
    if len(rec) < 16: break
    sec, usec, kind, code, value = struct.unpack("<IIHHi", rec)
    if kind == 3 and code == 0x35: x = (value - ax[1]) * (W - 1) // (ax[2] - ax[1])
    elif kind == 3 and code == 0x36: y = (value - ay[1]) * (H - 1) // (ay[2] - ay[1])
    elif kind == 3 and code == 0x39:
        if value >= 0: down, start = True, None
        elif down:
            down = False
            if start is None: start = (x, y); t0 = sec * 1000 + usec // 1000
            print(start[0], start[1], x, y, sec * 1000 + usec // 1000 - t0, flush=True)
    elif kind == 0 and code == 0 and down and start is None:
        start = (x, y); t0 = sec * 1000 + usec // 1000
'''

def act(c, f):
    """One finger line from the Kindle ("x1 y1 x2 y2 ms", screen dots) -> what Chrome does. None: Lab's own bar."""
    x1, y1, x2, y2, ms = f
    dx, dy = x2 - x1, y2 - y1
    if y1 >= H: return None
    if abs(dx) < 30 and abs(dy) < 30:
        c.click(x1 / ZOOM, y1 / ZOOM); return "tap %d,%d" % (x1, y1)
    if abs(dy) >= abs(dx):                        # one screen at a time: an e-ink screen cannot follow a finger
        c.wheel(x1 / ZOOM, y1 / ZOOM, (0.85 * CSS_H) * (1 if dy < 0 else -1)); return "screen %s" % ("down" if dy < 0 else "up")
    c.call("Runtime.evaluate", {"expression": "history.back()" if dx > 0 else "history.forward()"})
    return "back" if dx > 0 else "forward"


def check(url, path):
    """Draw one page and one screen further down, as the Kindle would show them, and print the times."""
    c = Chrome()
    try:
        t0 = time.time(); c.call("Page.navigate", {"url": url})
        loaded = c.wait_load(t0); t1 = time.time()
        bits = c.bits(); t2 = time.time()
        print("%s: loaded %s %.0f ms, first picture ready %.0f ms after navigation start" % (
            url, "in" if loaded else "NOT within 15 s, gave up at", (t1 - t0) * 1e3, (t2 - t0) * 1e3))
        time.sleep(max(0, 3 - (time.time() - t1)))  # late pictures and fonts; the live mode looks again too
        t = time.time(); png, rects = c.png(), c.rects(); t1 = time.time(); bits = to_bits(png, rects=rects); t2 = time.time()
        save_png(bits, path)
        print("  drawn %s: Chrome %.0f ms, to dots %.0f ms (%.1f%% black)" % (
            path, (t1 - t) * 1e3, (t2 - t1) * 1e3, 100 * sum(bin(b).count("1") for b in bits) / (len(bits) * 8)))
        y0 = c.js("scrollY"); t0 = time.time()
        act(c, [W // 2, 1000, W // 2, 400, 200])  # a swipe up: one screen down
        t1 = time.time(); y, last, stable = c.js("scrollY"), None, 0
        while stable < 3 and time.time() - t1 < 3:  # wait until the page stops moving (smooth scrolling)
            last, y = y, c.js("scrollY"); stable = stable + 1 if y == last else 0; time.sleep(0.02)
        t2 = time.time(); bits = c.bits(); t3 = time.time()
        save_png(bits, path[:-4] + "-2.png")
        print("  one screen down: scrollY %s -> %s (wanted +%.0f); wheel sent %.0f ms, page still %.0f ms, picture ready %.0f ms after the swipe"
              % (y0, y, 0.85 * CSS_H, (t1 - t0) * 1e3, (t2 - t0) * 1e3, (t3 - t0) * 1e3))
    finally:
        c.stop()


def selftest():
    """Fake finger lines through act(), the same path the Kindle's lines take. No Kindle; no network: every
    http(s) request gets a long made-up page from here instead."""
    fake = ("<!DOCTYPE html><meta name=viewport content='width=device-width'><title>fake</title>"
            + "".join("<p style='font:20px serif'>Line %d of a long made-up page.</p>" % i for i in range(300))).encode()
    seen = []
    c = Chrome()
    def answer(m):
        if m.get("method") == "Fetch.requestPaused":
            seen.append(m["params"]["request"]["url"])
            c.send("Fetch.fulfillRequest", {"requestId": m["params"]["requestId"], "responseCode": 200,
                   "responseHeaders": [{"name": "Content-Type", "value": "text/html"}], "body": base64.b64encode(fake).decode()})
    c.on_event = answer
    fails = []
    def expect(name, test, timeout=5):
        end = time.time() + timeout
        while True:
            value = test()
            if value: print("ok    %s" % name); return value
            if time.time() > end: print("FAIL  %s" % name); fails.append(name); return value
            time.sleep(0.05)
    try:
        c.call("Fetch.enable", {"patterns": [{"urlPattern": "http://*"}, {"urlPattern": "https://*"}]})
        start = "file://" + os.path.join(HERE, "start.html").replace(" ", "%20")
        t0 = time.time(); c.call("Page.navigate", {"url": start})
        expect("start.html loads", lambda: c.wait_load(t0, 0.1) and c.url() == start)
        bits = c.bits(); f = frame(bits)
        black = sum(bin(b).count("1") for b in bits) / (len(bits) * 8)
        expect("frame is LAB1 + 194032 bytes (134 a row), white page mostly 0 bits (%.1f%% are 1)" % (100 * black),
               lambda: len(f) == 4 + 194032 and f[:4] == b"LAB1" and ROW == 134 and black < 0.2, 0)
        r = c.js("JSON.stringify(document.querySelector('a').getBoundingClientRect())"); r = json.loads(r)
        x, y = int((r["x"] + r["width"] / 2) * ZOOM), int((r["y"] + r["height"] / 2) * ZOOM)
        print("      tap %s at %d,%d -> %s" % ("first link", x, y, act(c, [x, y, x + 4, y + 3, 90])))
        expect("tap on the first link opens it", lambda: c.url().startswith("https://thomasfairhurst.com"))
        expect("the long page has drawn", lambda: c.js("document.readyState") == "complete" and c.js("document.body.scrollHeight") > 3 * CSS_H)
        print("      swipe up -> %s" % act(c, [W // 2, 1000, W // 2 + 20, 400, 200]))
        expect("swipe up moves one screen down", lambda: (c.js("scrollY") or 0) > 0.5 * CSS_H and c.js("scrollY"))
        print("      swipe down -> %s" % act(c, [W // 2, 400, W // 2 - 20, 1000, 200]))
        expect("swipe down moves back to the top", lambda: c.js("scrollY") == 0)
        print("      swipe right -> %s" % act(c, [200, 600, 800, 620, 200]))
        expect("swipe right goes back to start.html", lambda: c.url() == start)
        print("      swipe left -> %s" % act(c, [800, 600, 200, 620, 200]))
        expect("swipe left goes forward again", lambda: c.url().startswith("https://thomasfairhurst.com"))
        expect("a tap on Lab's own bar is left to Lab", lambda: act(c, [500, H + 40, 500, H + 40, 90]) is None, 0)
        print("      requests answered here instead of the network: %s" % seen)
    finally:
        c.stop()
    print("selftest: %s" % ("all passed" if not fails else "FAILED: " + ", ".join(fails)))
    return not fails


def ssh(host, command, **kw):
    return subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=15", host, command], **kw)


def main():
    args = sys.argv[1:]
    host = "kindle-usb"
    if "--host" in args: i = args.index("--host"); host = args[i + 1]; del args[i:i + 2]
    global ZOOM, CSS_W, CSS_H, DITHER, CRISP, INK, LIGHT
    if "--dither" in args: i = args.index("--dither"); DITHER = args[i + 1]; del args[i:i + 2]
    if "--zoom" in args: i = args.index("--zoom"); ZOOM = float(args[i + 1]); del args[i:i + 2]
    CSS_W, CSS_H = round(W / ZOOM), round(H / ZOOM)
    if "--crisp" in args: CRISP = True; args.remove("--crisp")
    if "--ink" in args: INK = True; args.remove("--ink")
    if "--light" in args: LIGHT = True; args.remove("--light")
    if args[:1] == ["--check"]: return check(args[1], args[2])
    if args[:1] == ["--selftest"]: sys.exit(0 if selftest() else 1)
    start = args[0] if args else "file://" + os.path.join(HERE, "start.html").replace(" ", "%20")

    # The test for a pipe matters: without it, cat would create an ordinary file there.
    out = ssh(host, "[ -p /run/lab.pipe ] || { echo 'Lab is not open on the Kindle' >&2; exit 1; }; cat > /run/lab.pipe", stdin=subprocess.PIPE)
    time.sleep(1.5)
    if out.poll() is not None: sys.exit("Open Lab on the Kindle first, then tap Mac in its bottom bar.")
    touch = ssh(host, "python3 -u -c '%s'" % TOUCH_READER.replace("'", "'\\''"), stdout=subprocess.PIPE, text=True)
    fingers = queue.Queue()
    def reader():
        for line in touch.stdout:
            try: fingers.put([int(v) for v in line.split()])
            except ValueError: pass
        fingers.put(None)  # the Kindle went away
    threading.Thread(target=reader, daemon=True).start()

    c = Chrome()
    shown = [None]
    def show(why, t_act=None, force=False):
        t = time.time(); png, rects = c.png(), c.rects(); t1 = time.time(); bits = to_bits(png, rects=rects); t2 = time.time()
        h = hashlib.sha1(bits).digest()
        if h == shown[0] and not force: return False
        shown[0] = h
        out.stdin.write(frame(bits)); out.stdin.flush()
        log("picture (%s): Chrome %.0f ms, to dots %.0f ms, sent %.0f ms%s" % (
            why, (t1 - t) * 1e3, (t2 - t1) * 1e3, (time.time() - t2) * 1e3,
            ", %.0f ms after the touch (the screen needs about 200 more)" % ((time.time() - t_act) * 1e3) if t_act else ""))
        return True

    try:
        c.call("Page.navigate", {"url": start})
        log("open %s" % start)
        # After anything that can change the page, look again a few times: pages load in steps.
        looks, t_act, why = [0.4, 1.2, 2.5, 5.0], time.time(), "start"
        while True:
            try:
                f = fingers.get(timeout=max(0.02, t_act + looks[0] - time.time()) if looks else 3600)
            except queue.Empty:
                looks.pop(0)
                try: show(why, t_act)
                except BrokenPipeError: log("Lab was closed"); break
                continue
            if f is None: log("the Kindle went away"); break
            t_act, looks = time.time(), [0.25, 0.9, 2.0, 4.5]
            why = act(c, f)
            if why is None:                               # Lab's own bar: it may have flashed its waiting picture
                why, looks = "after Lab's bar", [1.0]; shown[0] = None
            log("%s  [%s]" % (why, c.url()[:80]))
    except KeyboardInterrupt:
        pass
    finally:
        c.stop()
        for p in (out, touch):
            try: p.terminate()
            except Exception: pass


if __name__ == "__main__":
    main()
