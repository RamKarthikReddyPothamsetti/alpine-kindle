#!/usr/bin/env python3
"""Sign-in pop-ups in the Web app's Chrome. Run: python3 companion/test_popup.py pieces|chrome

pieces: the Python side of companion/browser.py against a fake Chrome that speaks the same CDP messages; no browser, no port.
chrome: a real Chrome against two small local servers (opener on one origin, pop-up on another); for the owner to run outside the lock."""
import base64, http.server, json, math, os, re, shutil, socket, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import browser

W, H = 1072, 1344
fails = []

def ok(name, value, more=""):
    print("%s  %s%s" % ("ok  " if value else "FAIL", name, "  " + str(more) if more != "" else ""), flush=True)
    if not value: fails.append(name)
    return value

def until(test, limit=10.0):
    end = time.time() + limit
    while True:
        try: value = test()
        except Exception: value = None
        if value or time.time() > end: return value
        time.sleep(0.02)


# ---- a fake Chrome: the same CDP messages, no browser ----
class FakeWait:
    def __init__(self, m, then=None):
        self.m = m
        if then: then(m)
    def get(self, limit=None):
        if "error" in self.m: raise browser.ChromeError("fake: " + str(self.m["error"]))
        return self.m.get("result", {})

class FakeChrome:
    def __init__(self, profile, on_event, flags=()):
        self.on_event, self.session, self.dead, self.gone, self.n = on_event, None, False, False, 0
        self.log, self.fields, self.frames, self.closed = [], {}, {}, []
        self.hist = {"S-main": [{"id": 1, "url": "https://main.test/", "title": "Main"}]}
        self.ix = {"S-main": 0}
    def target(self, target, session, url, title="Popup", entries=None):
        self.frames[session] = "F-" + session
        self.hist[session] = entries or [{"id": 1, "url": url, "title": title}]
        self.ix[session] = len(self.hist[session]) - 1
    def emit(self, m): self.on_event(m)
    def _do(self, method, params, session, then=None):
        sid = self.session if session == "page" else session; p = params or {}
        self.n += 1; self.log.append((method, p, sid))
        if method == "Browser.getVersion": r = {"product": "Chrome/130.0.0.0"}
        elif method == "Target.createTarget": r = {"targetId": "T-main"}
        elif method == "Target.attachToTarget": r = {"sessionId": "S-main"}
        elif method == "Page.getFrameTree": r = {"frameTree": {"frame": {"id": self.frames.get(sid, "F-" + str(sid))}}}
        elif method == "Page.getNavigationHistory":
            e = self.hist.get(sid, [{"id": 1, "url": "about:blank", "title": ""}]); r = {"currentIndex": self.ix.get(sid, len(e) - 1), "entries": e}
        elif method == "Page.createIsolatedWorld": r = {"executionContextId": 10 + self.n}
        elif method == "Runtime.evaluate":
            ex = p.get("expression", "")
            r = {"result": {"value": "object" if ex == "typeof alpine" else self.fields.get(sid) if ex == "alpine.field()" else None}}
        elif method == "Target.closeTarget": self.closed.append(p.get("targetId")); r = {}
        elif method == "Page.captureScreenshot": r = {"data": base64.b64encode(b"png").decode()}
        else: r = {}
        return FakeWait({"id": self.n, "result": r}, then)
    def call(self, method, params=None, session="page", limit=None): return self._do(method, params, session).get(limit)
    def send(self, method, params=None, session="page", then=None): return self._do(method, params, session, then)
    def give_up(self, *methods, session=None): pass
    def waiting(self): return 0
    def no_answers(self): pass
    def stop(self): self.dead = True
    def ops(self, method, sid=None, since=0):
        return [x for x in self.log[since:] if x[0] == method and (sid is None or x[2] == sid)]

def new_page():
    old = browser.Chrome; browser.Chrome = FakeChrome
    try:
        notes = []
        p = browser.Page("fake-profile", W, H, notify=lambda kind, text="": notes.append((kind, text)))
    finally: browser.Chrome = old
    return p, p.chrome, notes

def attach(f, target, session, opener, url, title="Popup", entries=None):
    f.target(target, session, url, title, entries)
    f.emit({"method": "Target.attachedToTarget", "params": {"sessionId": session, "waitingForDebugger": True,
        "targetInfo": {"targetId": target, "type": "page", "url": url, "title": title, "openerId": opener}}})

def detach(f, session, target=None):
    p = {"sessionId": session}
    if target: p["targetId"] = target
    f.emit({"method": "Target.detachedFromTarget", "params": p})

def pieces():
    # opens and switches: the pop-up's setup, screencast, address, input and typing
    p, f, notes = new_page(); p.watch(True)
    ok("main tab's screencast starts", f.ops("Page.startScreencast", "S-main"))
    p.tap(100, 100)
    before = len(f.log); notes.clear()
    attach(f, "T-pop", "S-pop", "T-main", "https://login.test/", "Sign in")
    ok("a pop-up with a click becomes the page in front", p.target == "T-pop" and p.chrome.session == "S-pop", (p.target, p.chrome.session))
    need = ("Page.enable", "Emulation.setUserAgentOverride", "Emulation.setEmulatedMedia", "Page.addScriptToEvaluateOnNewDocument", "Fetch.enable",
            "Target.setAutoAttach", "Log.enable", "Inspector.enable", "Emulation.setTouchEmulationEnabled", "Page.setInterceptFileChooserDialog",
            "Emulation.setDeviceMetricsOverride", "Runtime.runIfWaitingForDebugger")
    got = {x[0] for x in f.log[before:] if x[2] == "S-pop"}
    ok("the same setup calls go to the pop-up's session", all(m in got for m in need), sorted(set(need) - got))
    ok("both scripts, ONE_TAB and page.js, are put into the pop-up", sum(x[0] == "Page.addScriptToEvaluateOnNewDocument" for x in f.log[before:] if x[2] == "S-pop") >= 2
       and any(x[0] == "Page.addScriptToEvaluateOnNewDocument" and x[1].get("source") == browser.ONE_TAB for x in f.log[before:] if x[2] == "S-pop"))
    metric = [x for x in f.log[before:] if x[0] == "Emulation.setDeviceMetricsOverride" and x[2] == "S-pop"]
    ok("the pop-up has the view's size", metric and metric[-1][1].get("width") == math.ceil(W / p.zoom) and metric[-1][1].get("height") == math.ceil(H / p.zoom), metric[-1:] if metric else None)
    ok("the main tab's screencast stops and the pop-up's starts", f.ops("Page.stopScreencast", "S-main", before) and f.ops("Page.startScreencast", "S-pop", before))
    st = p.status(); ok("the address and title are the pop-up's", st["url"] == "https://login.test/" and st["title"] == "Sign in", st)
    ok("a look is asked for when the pop-up is set up", any(k == "look" for k, _ in notes))
    start = len(f.log); p.tap(120, 40)
    taps = f.ops("Input.dispatchMouseEvent", "S-pop", start)
    ok("a tap goes to the pop-up's session", len(taps) >= 3 and not f.ops("Input.dispatchMouseEvent", "S-main", start), len(taps))
    start = len(f.log); p.scroll(200, 200, 40)
    wheel = [x for x in f.ops("Input.dispatchMouseEvent", "S-pop", start) if x[1].get("type") == "mouseWheel"]
    ok("scrolling goes to the pop-up's session", len(wheel) == 1, len(wheel))
    f.fields["S-pop"] = ["[0]", "text"]; start = len(f.log); p.type("hello")
    ins = f.ops("Input.insertText", "S-pop", start)
    ok("typing goes to the pop-up's session", len(ins) == 1 and ins[0][1].get("text") == "hello", ins)
    before = len(f.log); notes.clear(); detach(f, "S-pop", "T-pop")
    ok("when the pop-up closes, the main tab is in front again", p.target == "T-main" and p.chrome.session == "S-main", (p.target, p.chrome.session))
    st = p.status(); ok("its address and title are the main tab's again", st["url"] == "https://main.test/" and st["title"] == "Main", st)
    ok("the main tab's screencast starts again and a fresh look is asked for", f.ops("Page.startScreencast", "S-main", before) and notes and notes[-1][0] == "look", notes[-1:])

    # crash returns to the main tab, not as a dead Chrome
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10)
    attach(f, "T-c", "S-c", "T-main", "https://crash.test/", "Crash")
    before = len(f.log); notes.clear()
    f.emit({"method": "Inspector.targetCrashed", "params": {}, "sessionId": "S-c"})
    ok("a pop-up that crashes brings the main tab back", p.target == "T-main" and p.chrome.session == "S-main" and p.status()["url"] == "https://main.test/", p.chrome.session)
    ok("that is not a dead Chrome", not any(k == "dead" for k, _ in notes) and not f.gone, notes[-1:])
    ok("the crashed pop-up's target is closed and the main screencast restarts", f.ops("Target.closeTarget", None, before) and f.ops("Page.startScreencast", "S-main", before)
       and any(x[1].get("targetId") == "T-c" for x in f.ops("Target.closeTarget", None, before)))

    # a stack of two, and Back with no history closes the pop-up
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10)
    attach(f, "T-1", "S-1", "T-main", "https://one.test/", "One")
    p.tap(30, 30)
    before = len(f.log)
    attach(f, "T-2", "S-2", "T-1", "https://two.test/", "Two")
    ok("a pop-up of a pop-up becomes the page in front", p.chrome.session == "S-2" and p.target == "T-2" and p.status()["url"] == "https://two.test/", p.chrome.session)
    ok("the second pop-up gets the setup and the screencast; the first one's stops", any(x[2] == "S-2" for x in f.ops("Page.enable", None, before)) and f.ops("Page.stopScreencast", "S-1", before)
       and f.ops("Page.startScreencast", "S-2", before) and not any(x[1].get("source") == browser.ONE_TAB for x in f.log[before:] if x[2] == "S-1"))
    detach(f, "S-2", "T-2")
    ok("closing the second pop-up shows the first again", p.chrome.session == "S-1" and p.target == "T-1" and p.status()["url"] == "https://one.test/", p.chrome.session)
    ok("and its screencast starts again", f.ops("Page.startScreencast", "S-1"))
    before = len(f.log); res = p.step(-1)
    ok("Back on a pop-up with no history closes the pop-up", res is True and p.chrome.session == "S-main" and p.target == "T-main", (res, p.chrome.session))
    ok("closing it by Back closes its target and asks for a fresh look", any(x[1].get("targetId") == "T-1" for x in f.ops("Target.closeTarget", None, before)) and p.status()["url"] == "https://main.test/")

    # Back on a pop-up with history goes back inside it
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10)
    attach(f, "T-h", "S-h", "T-main", "https://h2.test/", "Two", [{"id": 1, "url": "https://h1.test/", "title": "One"}, {"id": 2, "url": "https://h2.test/", "title": "Two"}])
    before = len(f.log); res = p.step(-1)
    ok("Back in a pop-up with history stays in the pop-up", res is True and p.chrome.session == "S-h" and f.ops("Page.navigateToHistoryEntry", "S-h", before), p.chrome.session)

    # a pop-up without a recent click is blocked: closed at once, never set up or shown
    p, f, notes = new_page(); p.watch(True)
    before = len(f.log)
    attach(f, "T-ad", "S-ad", "T-main", "https://ad.test/", "Ad")
    ok("a pop-up without a click is closed at once", p.chrome.session == "S-main" and p.target == "T-main" and any(x[1].get("targetId") == "T-ad" for x in f.ops("Target.closeTarget", None, before)))
    ok("it gets no setup, no resume, no screencast and no look", not any(x[2] == "S-ad" for x in f.log[before:]) and not notes, notes)
    p.clicked = time.time() - browser.CLICK - 1; before = len(f.log)
    attach(f, "T-old", "S-old", "T-main", "https://ad2.test/", "Ad2")
    ok("a pop-up after a click that is too old is closed too", p.chrome.session == "S-main" and any(x[1].get("targetId") == "T-old" for x in f.ops("Target.closeTarget", None, before)))

    # a new address typed while a pop-up (or two) shows: close them all, then go there in the main tab
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10)
    attach(f, "T-a1", "S-a1", "T-main", "https://a1.test/", "A1")
    p.tap(10, 10); attach(f, "T-a2", "S-a2", "T-a1", "https://a2.test/", "A2")
    before = len(f.log); p.open("https://new.test/")
    closed = [(i, x) for i, x in enumerate(f.log[before:], before) if x[0] == "Target.closeTarget"]
    nav = [(i, x) for i, x in enumerate(f.log[before:], before) if x[0] == "Page.navigate"]
    ok("typing a new address closes all pop-ups first", sorted(x[1].get("targetId") for _, x in closed) == ["T-a1", "T-a2"] and len(nav) == 1
       and nav[0][1][2] == "S-main" and nav[0][1][1].get("url") == "https://new.test/" and max(i for i, _ in closed) < nav[0][0], (closed, nav))
    ok("and goes there in the main tab", p.chrome.session == "S-main" and p.target == "T-main" and len(p.stack) == 1)

    # the main tab behind a pop-up can go on by itself (the opener reacts to the sign-in) and is restored with its new page
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10)
    attach(f, "T-behind", "S-behind", "T-main", "https://login.test/", "Sign in")
    f.hist["S-main"] = [{"id": 1, "url": "https://main.test/after", "title": "After"}]; f.ix["S-main"] = 0
    f.emit({"method": "Page.frameNavigated", "params": {"frame": {"id": "F-main-new", "url": "https://main.test/after"}}, "sessionId": "S-main"})
    ok("a page behind a pop-up that goes on stays behind it", p.chrome.session == "S-behind" and p.target == "T-behind")
    detach(f, "S-behind", "T-behind")
    st = p.status()
    ok("and comes back with its new frame, address and title", p.chrome.session == "S-main" and p.frame == "F-main-new"
       and st["url"] == "https://main.test/after" and st["title"] == "After", (p.frame, st))

    # a stack of three pop-ups; a fourth opens in the same page as before
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10); prev = "T-main"
    for i in (1, 2, 3):
        p.tap(10, 10); attach(f, "T-%d" % i, "S-%d" % i, prev, "https://p%d.test/" % i, "P%d" % i); prev = "T-%d" % i
    ok("three pop-ups deep works", p.chrome.session == "S-3")
    p.tap(10, 10); before = len(f.log)
    attach(f, "T-4", "S-4", "T-3", "https://p4.test/", "P4")
    ok("a deeper pop-up opens in the page in front", p.chrome.session == "S-3" and any(x[1].get("targetId") == "T-4" for x in f.ops("Target.closeTarget", None, before))
       and any(x[1].get("url") == "https://p4.test/" for x in f.ops("Page.navigate", "S-3", before)))

    # a new tab that opened anyway (no opener) still goes into the page in front, not shown as a pop-up
    p, f, notes = new_page(); p.watch(True); p.tap(10, 10); before = len(f.log)
    attach(f, "T-plain", "S-plain", None, "https://plain.test/", "Plain")
    ok("a page target with no opener stays in the same tab", p.chrome.session == "S-main" and p.target == "T-main"
       and any(x[1].get("targetId") == "T-plain" for x in f.ops("Target.closeTarget", None, before))
       and any(x[1].get("url") == "https://plain.test/" for x in f.ops("Page.navigate", "S-main", before)))

    print("pieces: %s" % ("all passed" if not fails else "FAILED %d: %s" % (len(fails), "; ".join(fails))))
    return 1 if fails else 0


# ---- the real thing, for the owner: two origins, a click, a sign-in pop-up and an ad window ----
PAGE = "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>%s</title>"

def opener_page(popup_url):
    return (PAGE % "Opener") + """<body style='margin:0;font:20px sans-serif'>
<h1 id=status style='position:absolute;left:20px;top:20px'>Signed out</h1>
<div id=typed style='position:absolute;left:20px;top:260px'></div>
<button id=signin style='position:absolute;left:30px;top:120px;width:240px;height:90px;font-size:24px'>Sign in</button>
<script>
document.getElementById('signin').onclick = () => window.open(%s, 'signin', 'width=420,height=560');
addEventListener('message', e => {
  if (e.origin !== %s) return;
  if (e.data && e.data.type === 'typed') { document.getElementById('typed').textContent = e.data.value; document.title = 'Opener typed ' + e.data.value; }
  if (e.data && e.data.type === 'signedin') { document.getElementById('status').textContent = 'signed in'; document.title = 'signed in'; }
});
</script></body>""" % (json.dumps(popup_url), json.dumps(popup_url.rsplit("/", 1)[0]))

def popup_page():
    return (PAGE % "Popup") + """<body style='margin:0;font:20px sans-serif'>
<input id=email style='position:absolute;left:20px;top:20px;width:320px;height:80px;font-size:24px'>
<button id=finish style='position:absolute;left:30px;top:140px;width:240px;height:90px;font-size:24px'>Done</button>
<script>
const email = document.getElementById('email');
email.addEventListener('input', () => {
  document.title = 'Popup ' + email.value;
  window.opener.postMessage({type: 'typed', value: email.value}, '*');
});
document.getElementById('finish').onclick = () => { window.opener.postMessage({type: 'signedin'}, '*'); window.close(); };
</script></body>"""

def ad_page(ad_url):
    return (PAGE % "Ad") + """<body><script>
setTimeout(() => {
  const w = window.open(%s, 'ad', 'width=300,height=200');
  document.title = w === null ? 'ad blocked' : 'ad open';
}, 100);
</script></body>""" % json.dumps(ad_url)

class MiniKindle:
    """A tiny Kindle: speaks the protocol of SPEC.md section 2 and says shown for every frame."""
    def __init__(self, sock):
        self.s = socket.socket(socket.AF_UNIX); self.s.connect(sock); self.buf = b""
        self.last, self.lines, self.frames, self.lock, self.at, self.ended = {}, [], 0, threading.Lock(), 0.0, False
        self.say("alpine 1 web %d %d" % (W, H))
        threading.Thread(target=self.read, daemon=True).start()
    def say(self, line):
        with self.lock: self.s.sendall(line.encode() + b"\n")
    def read(self):
        try:
            while True:
                got = self.s.recv(65536)
                if not got: break
                self.buf += got
                while b"\n" in self.buf:
                    raw, self.buf = self.buf.split(b"\n", 1); line = raw.decode()
                    if line.startswith("frame "):
                        parts = line.split(); data = int(parts[-1])
                        while len(self.buf) < data:
                            more = self.s.recv(65536)
                            if not more: raise EOFError
                            self.buf += more
                        self.buf = self.buf[data:]
                        with self.lock: self.frames += 1; n = int(parts[1])
                        self.say("shown %d" % n); continue
                    with self.lock:
                        self.lines.append(line); self.at = time.time(); word, _, text = line.partition(" "); self.last[word] = text
        except OSError: pass
        finally: self.ended = True
    def close(self):
        try: self.s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.s.close()

def chrome():
    if not os.path.exists(browser.CHROME):
        print("FAIL  Chrome is not here: %s" % browser.CHROME); return 1
    import service
    pages = {}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = pages.get((self.server.server_port, self.path))
            code = 200 if body is not None else 404
            body = (body if body is not None else "<!doctype html><title>Not found</title>").encode()
            self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    s1 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); s2 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    p1, p2 = s1.server_port, s2.server_port
    base1, base2 = "http://127.0.0.1:%d" % p1, "http://127.0.0.1:%d" % p2
    opener_url, popup_url, ad_url = base1 + "/", base2 + "/popup", base1 + "/ad"
    pages[(p1, "/")] = opener_page(popup_url); pages[(p2, "/popup")] = popup_page(); pages[(p1, "/ad")] = ad_page(base2 + "/adwin")
    pages[(p2, "/adwin")] = (PAGE % "Ad window") + "<body><h1>Buy things</h1></body>"
    for s in (s1, s2): threading.Thread(target=s.serve_forever, daemon=True).start()
    d = tempfile.mkdtemp(prefix="alpine-popup-"); k = None; serv = None
    try:
        flags = ["--mute-audio", "--use-mock-keychain", "--disable-background-networking", "--disable-component-update", "--no-proxy-server"]
        serv = service.Service(os.path.join(d, "s"), os.path.join(d, "profile"), os.path.join(d, "state.json"), lambda *a: None,
                               lambda name, data: name, lambda: False, page=browser.Page, flags=flags)
        serv.start(); k = MiniKindle(os.path.join(d, "s"))
        def calm(cond, limit=15):
            end = time.time() + limit
            while time.time() < end:
                if cond() and "loading=0" in k.last.get("state", "") and time.time() - k.at > 0.35: return True
                time.sleep(0.03)
            return False
        def spot(css):
            def get():
                x, y = serv.page.js("(() => { const r = document.querySelector('%s').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()" % css)
                z = serv.page.zoom * serv.page.scale; return round(x * z), round(y * z)
            return until(get, 5) or (0, 0)
        ok("the start page opens", calm(lambda: k.last.get("url") == "start.html" and k.frames > 0))
        k.say("go " + opener_url); ok("the opener page opens", calm(lambda: k.last.get("url") == opener_url and k.last.get("title") == "Opener"))
        x, y = spot("#signin"); k.say("tap %d %d" % (x, y))
        ok("the sign-in pop-up is shown", calm(lambda: k.last.get("url") == popup_url and k.last.get("title") == "Popup"), k.last)
        x, y = spot("#email"); k.say("tap %d %d" % (x, y))
        ok("the pop-up's field gets the focus", calm(lambda: k.last.get("field") == "1 text"), k.last.get("field"))
        k.say("type hello")
        ok("typing into the pop-up's field reaches it", calm(lambda: k.last.get("title") == "Popup hello"), k.last.get("title"))
        x, y = spot("#finish"); k.say("tap %d %d" % (x, y))
        ok("the pop-up closes itself and the opener is back in front", calm(lambda: k.last.get("url") == opener_url and k.last.get("title") == "signed in"), k.last)
        status = serv.page.js("document.getElementById('status').textContent") if serv.page else None
        typed = serv.page.js("document.getElementById('typed').textContent") if serv.page else None
        ok("the opener shows 'signed in' and its address is its own", status == "signed in" and k.last.get("url") == opener_url and typed == "hello", (status, k.last.get("url"), typed))
        k.say("go " + ad_url)
        ok("the ad page opens", calm(lambda: k.last.get("url") == ad_url and k.last.get("title") in ("Ad", "ad blocked", "ad open")), k.last)
        ok("an ad window opened without a click is blocked and gets null", calm(lambda: k.last.get("title") == "ad blocked") and k.last.get("url") == ad_url, k.last.get("title"))
        time.sleep(0.5)
        n = sum(t["type"] == "page" and t["url"] != "about:blank" for t in serv.page.chrome.call("Target.getTargets", session=None)["targetInfos"])
        ok("no ad window was opened", n == 1 and k.last.get("url") == ad_url, n)
    finally:
        if k: k.close()
        if serv: serv.stop()
        for s in (s1, s2): s.shutdown(); s.server_close()
        shutil.rmtree(d, ignore_errors=True)
    print("chrome: %s" % ("all passed" if not fails else "FAILED %d: %s" % (len(fails), "; ".join(fails))))
    return 1 if fails else 0

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "pieces"
    sys.exit(pieces() if mode == "pieces" else chrome() if mode == "chrome" else 2)
