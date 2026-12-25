"""Chrome without a window, one page in it, and what can be done with that page.

Chrome is driven through two pipes (no network port). A thread reads everything Chrome says at once, so that Chrome never
waits for us and a page's dialog never blocks a call. page.js is the part that runs inside the pages."""
import base64, fcntl, json, math, os, re, select, signal, subprocess, threading, time, urllib.parse
import moving, picture

HERE = os.path.dirname(os.path.abspath(__file__))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
START = "start.html"                                                   # the only local page; also its address for the Kindle
START_URL = "file://" + urllib.parse.quote(os.path.join(HERE, START))
LIMIT = 10.0                                                           # seconds a call to Chrome may take
TURN = 0.85                                                            # part of the view that page up / page down moves
FLICK = 300    # ms: a swipe that is over sooner goes on further than the finger; a slower one stays where he lets go
WIDE = 1280     # a page as on a computer is so many px wide
MOST = 5        # two fingers make a page at most this many times as large
PHOTOS = 3     # s at most for the pictures of what a reading view cannot copy
PULL = 0.5     # a pull down at the top of a page, at least this much of the view long, loads it again
REACH = 1.5                                                            # how much further than the finger a long swipe moves the page (0: exactly as far)
KEYS = {"enter": ("Enter", 13, "\r"), "delete": ("Backspace", 8, ""), "left": ("ArrowLeft", 37, ""), "right": ("ArrowRight", 39, ""),
        "up": ("ArrowUp", 38, ""), "down": ("ArrowDown", 40, ""), "del": ("Delete", 46, ""), "all": ("a", 65, ""), "undo": ("z", 90, ""), "redo": ("z", 90, "")}
# `key NAME MODS` (companion/SPEC.md): the Mac's editing keys. a = with Option (by words), m = with Command (to the line's or the text's end).
# Chrome does the editing: its own command for the key, so the words are the page's and the browser's, not ours.
EDITS = {("delete", "a"): "deleteWordBackward", ("delete", "m"): "deleteToBeginningOfLine", ("del", "a"): "deleteWordForward", ("del", "m"): "deleteToEndOfLine",
         ("left", "a"): "moveWordLeft", ("left", "m"): "moveToBeginningOfLine", ("right", "a"): "moveWordRight", ("right", "m"): "moveToEndOfLine",
         ("up", "m"): "moveToBeginningOfDocument", ("down", "m"): "moveToEndOfDocument", ("all", ""): "selectAll", ("undo", ""): "undo", ("redo", ""): "redo"}
MODS = {"": 0, "a": 1, "m": 4}   # CDP modifiers: Alt 1, Meta 4
HISTORY = {"undo": 4, "redo": 12}   # Cmd+Z, Cmd+Shift+Z as the keys they are: editors with a history of their own (X, Claude, Docs) take the key themselves
POPUPS, CLICK = 3, 5.0             # pop-ups on top of the main tab; seconds after a click a pop-up may open
TAB = ("frame", "frames", "worlds", "loading", "scale", "going", "opening", "failed", "rest", "nav", "field_at", "base", "leaving", "arrived",
       "held", "backed", "bounced", "previews", "tones", "verdicts", "lit", "short", "moving", "bits", "shot", "quiet", "edges", "inline", "side")
WHY = {"NAME_NOT_RESOLVED": "address not found", "INTERNET_DISCONNECTED": "your computer is offline", "CONNECTION_REFUSED": "the site refuses",
       "TIMED_OUT": "the site does not answer", "CONNECTION_TIMED_OUT": "the site does not answer", "ADDRESS_UNREACHABLE": "the site does not answer",
       "CERT": "its certificate is not valid", "SSL": "no safe connection"}
# In the page's own world, because only there window.open can be replaced: new tabs stay in the one tab, sign-in pop-ups open as real windows.
ONE_TAB = """(() => {
  const home = self === top ? '_self' : '_top', stays = t => !t || /^_(self|top|parent)$/i.test(t);
  const base = () => document.querySelector('base[target]')?.getAttribute('target') || '';
  const form = (f, s) => { if (!stays(s?.getAttribute('formtarget') || f.getAttribute('target') || base())) { f.setAttribute('target', home); s?.removeAttribute('formtarget'); } };
  const open = window.open, close = window.close;
  let click = 0, deep = 0;
  try { for (let w = window; w.opener && deep < 4; w = w.opener) deep++; } catch (e) {}
  addEventListener('click', e => { if (e.isTrusted) click = Date.now(); }, true);
  addEventListener('click', e => { const a = e.composedPath().find(n => n.tagName === 'A' || n.tagName === 'AREA');
    if (a && !stays(a.getAttribute('target') || base())) a.setAttribute('target', home); }, true);
  addEventListener('submit', e => form(e.target, e.submitter), true);
  const submit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () { form(this); return submit.call(this); };
  window.open = function (u, name, features) {
    const f = String(features || '').toLowerCase().split(/[,;\\s]+/);
    const box = f.some(x => /^(width|height|popup)(=|$)/.test(x));
    const blank = u == null || !String(u).trim() || /^about:blank(?:[?#].*)?$/i.test(String(u).trim());
    if (box || blank) {
      if (Date.now() - click >= 5000) return null;
      if (deep >= 3) { if (u && !/^about:/i.test(u)) top.location.href = new URL(u, document.baseURI).href; return window; }
      return open.call(window, u, name, features);
    }
    if (u && !/^about:/i.test(u)) top.location.href = new URL(u, document.baseURI).href;
    return window;
  };
  window.close = function () { if (window.opener) return close.call(window); };
  window.print = () => {};
})();"""


USUAL = float(os.environ.get("ALPINE_SIZE") or 2.15)   # dots for one of the page's px, as he sees a page when he has changed nothing (his, 24 Dec 2026: 7 % larger than 2; an upright page is 499 px wide then, a phone's layout for most sites); the tests count with 2

class ChromeDead(Exception): pass
class ChromeTimeout(Exception): pass
class ChromeError(Exception): pass     # Chrome answered "no"; often only because the page is just changing
class Leaving(ChromeError): pass       # another page is on its way: until it is there, Chrome answers nothing about this one


class Chrome:
    """The process and its two pipes. on_event(message) runs in the reading thread: it may send(), never call()."""
    def __init__(self, profile, on_event, flags=()):
        to_r, self.w = os.pipe()
        self.r, from_w = os.pipe()
        # The scale factor of the usual size: else Chrome draws the page in another size for each picture (59 ms instead of 15).
        # Chrome wants its pipes as 3 and 4. A small sh puts them there: no Python code runs between fork and exec, and no copy stays open.
        a, b = (fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 20) for fd in (to_r, from_w))
        self.p = subprocess.Popen(["/bin/sh", "-c", 'a=$1 b=$2; shift 2; eval "exec 3<&$a 4>&$b $a<&- $b>&-"; exec "$@"', "sh", str(a), str(b),
            CHROME, "--headless=new", "--remote-debugging-pipe", "--user-data-dir=" + profile, "--no-first-run", "--no-default-browser-check",
            "--hide-scrollbars", "--disable-smooth-scrolling",
            "--force-device-scale-factor=%s" % USUAL, *flags, "about:blank"],
            pass_fds=(a, b), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for fd in (to_r, from_w, a, b): os.close(fd)
        os.set_blocking(self.w, False)
        self.on_event, self.n, self.open, self.session = on_event, 0, {}, None
        self.lock, self.dead, self.gone = threading.Lock(), False, False   # gone: the page is, though Chrome still runs
        self.reader = threading.Thread(target=self.read, daemon=True); self.reader.start()

    def read(self):
        buf = b""
        while True:
            try: more = os.read(self.r, 1 << 20)
            except OSError: more = b""
            if not more: break
            buf += more
            if b"\0" not in more: continue
            *all, buf = buf.split(b"\0")
            for raw in all:
                try: m = json.loads(raw)
                except BaseException: continue
                if "id" not in m:
                    try: self.on_event(m)
                    except BaseException: pass
                    continue
                with self.lock: wait = self.open.pop(m["id"], None)
                if wait: wait.answer(m)
        self.dead = True
        self.no_answers()
        try: self.on_event({"method": "dead"})
        except BaseException: pass

    def no_answers(self):   # whoever still waits hears that it is over
        with self.lock: left, self.open = list(self.open.values()), {}
        for wait in left: wait.answer(None)

    def send(self, method, params=None, session="page", then=None):
        """Sends without waiting. session: "page", None for the browser itself, or a session's id. then(answer or None) runs in the reading thread."""
        if session == "page": session = self.session
        wait = Wait(method, then, session)
        with self.lock:
            if self.dead or (self.gone and session): raise ChromeDead(method)
            self.n += 1
            self.open[self.n] = wait
            m = {"id": self.n, "method": method, "params": params or {}}
            if session: m["sessionId"] = session
            data, end = memoryview(json.dumps(m).encode() + b"\0"), time.time() + LIMIT
            while data:
                try: ready = select.select([], [self.w], [], max(0, end - time.time()))[1]
                except OSError: raise ChromeDead(method)
                if not ready: raise ChromeDead("Chrome takes nothing more")
                try: data = data[os.write(self.w, data):]
                except BlockingIOError: pass
                except OSError: raise ChromeDead(method)
        return wait

    def call(self, method, params=None, session="page", limit=None): return self.send(method, params, session).get(limit)

    def give_up(self, *methods, session=None):   # these questions, or all to a session that has ended, get no answer any more, or much too late
        with self.lock: left = [self.open.pop(n) for n, w in list(self.open.items()) if w.method in methods or session and w.session == session]
        for wait in left: wait.answer({"error": {"message": "the page has changed"}})

    def waiting(self):   # for how long somebody has been waiting for an answer
        with self.lock: return max((time.time() - w.since for w in self.open.values() if w.since), default=0)

    def stop(self):
        try: self.call("Browser.close", session=None, limit=3)
        except (ChromeDead, ChromeTimeout, ChromeError): pass
        try: self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); self.p.wait()
        try: os.killpg(self.p.pid, signal.SIGKILL)   # seen: helpers of a Chrome that died can stay behind and keep the Mac busy
        except OSError: pass
        self.dead = True
        self.no_answers()
        self.reader.join(2)
        if self.reader.is_alive(): return   # a helper still holds the pipe: closing its fd lets another pipe take the number
        for fd in (self.w, self.r):
            try: os.close(fd)
            except OSError: pass


class Wait:
    """An open question to Chrome."""
    def __init__(self, method, then, session=None): self.method, self.then, self.session, self.since, self.done, self.m = method, then, session, 0, threading.Event(), None
    def answer(self, m):
        self.m = m; self.done.set()
        if self.then: self.then(m)
    def get(self, limit=None):
        self.since = time.time()
        got, self.since = self.done.wait(limit or LIMIT), 0
        if not got: raise ChromeTimeout(self.method)
        if self.m is None: raise ChromeDead(self.method)
        if "error" in self.m: raise ChromeError("%s: %s" % (self.method, self.m["error"].get("message")))
        return self.m["result"]


# what stands on this computer or in the house, where nobody has a certificate: localhost, box.local, addresses of a home network, a bare name with a port
OWN = r"((localhost|[\w.-]+\.local|(127|10)(\.\d+){3}|192\.168(\.\d+){2}|172\.(1[6-9]|2\d|3[01])(\.\d+){2})(:\d+)?|[a-z][\w-]*:\d{2,5})"


def address(text):
    """What `go TEXT` means: ("open", address) or ("say", why not)."""
    text = text.strip()
    if text == START: return "open", START_URL
    if re.match(r"https?://[^\s/]", text, re.I): return "open", text.replace(" ", "%20")
    scheme = re.match(r"(file|javascript|data|chrome|chrome-[a-z]+|devtools|about|blob|filesystem|view-source|ftp|wss?|mailto|tel|sms|facetime|https?):", text, re.I)
    if scheme: return "say", "%s: addresses are not opened here" % scheme[1].lower()
    if re.match(OWN + r"([/?#]\S*)?$", text, re.I): return "open", "http://" + text
    if "." in text and not re.search(r"\s", text):
        try:
            parts = urllib.parse.urlsplit("https://" + text)
            if parts.hostname and parts.port != -1 and not parts.hostname.startswith(".") and not parts.hostname.endswith(".."): return "open", "https://" + text
        except ValueError: pass   # for example site:example.com, which is a search
    return "open", "https://www.google.com/search?" + urllib.parse.urlencode({"q": text})

def clean(url):
    """An address for the log: without query, fragment and user name."""
    if url == START_URL: return START
    p = urllib.parse.urlsplit(url)
    return "%s://%s%s" % (p.scheme, p.netloc.rpartition("@")[2], p.path) if p.netloc else p.scheme + ":"


class Page:
    """The one page. notify(kind, text) comes from Chrome's thread: "look" (something changed), "moved" (the same, seen in a preview), "loaded", "say" (with the text), "dead" (with this page)."""
    def __init__(self, profile, w, h, zoom=None, notify=lambda kind, text="": None, flags=(), answer=None, live=None):
        self.live, self.inline = live, False
        self.notify, self.answer = notify, answer          # answer: tests answer Chrome's requests here, without a network
        self.frame, self.frames, self.worlds = None, {}, {}   # main frame; sessions of frames of other sites; our world in each session
        self.loading, self.scale, self.going, self.opening, self.failed, self.rest = False, 1.0, 0, None, False, [0, 0]
        self.nav, self.field_at = 0, None
        self.base = None   # the scale this page has by itself, while he has zoomed in with two fingers; else None
        self.leaving, self.arrived = False, 0   # another page is on its way; when the last one came
        self.held = None   # a finger drags: [where it is, how much of that was scrolled, the page's place before, could it scroll that way]
        self.backed, self.bounced = None, set()   # the page that Back went to, until he touches something; pages that send him forward again
        self.watching, self.previews, self.tones, self.verdicts, self.lit, self.short, self.looking = False, {}, {}, picture.Verdicts(), False, False, threading.Lock()
        self.quiet, self.edges, self.rows = 0.0, False, False   # rows: the client scrolls whatever scrolls here by itself. quiet: no previews count until then (our own scrolling, read ahead); alpine.look also finds the bars (a client reads ahead)
        self.told = False
        self.film_light = lambda: None                         # how the film that he watches is shown (live.py knows, once it has played)
        self.moves = [0, 0]                                    # how far the page has moved by itself above and below the view since the last picture (px)
        self.dark, self.photos = False, []   # the Kindle shows its pages white on black; what keeps its own light there (picture.night)
        self.moving, self.bits, self.shot = moving.Moving(), None, None   # pictures that move; the dots of the last look, kept up to date by them; a picture nobody waited for
        zoom = zoom or USUAL
        self.w, self.h, self.zoom = w, h, zoom
        self.turned, self.side = False, False   # the Kindle's Rotate switch; the page lies sideways now
        self.clicked, self.stack = 0.0, []   # last tap; tabs from the main one to the pop-up in front
        self.script = "\n".join(open(os.path.join(HERE, name)).read() for name in ("tube.js", "page.js"))
        self.chrome = Chrome(profile, self.event, ["--window-size=%d,%d" % self.size(), *flags, *(["--mute-audio"] if os.environ.get("ALPINE_SILENT") else [])])   # ALPINE_SILENT=1: for tests with real films, at night
        c = self.chrome
        try:
            major = c.call("Browser.getVersion", session=None, limit=30)["product"].split("/")[1].split(".")[0]   # the first answer takes a while
            self.target = c.call("Target.createTarget", {"url": "about:blank"}, None)["targetId"]
            c.session = c.call("Target.attachToTarget", {"targetId": self.target, "flatten": True}, None)["sessionId"]
            self.frame = c.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
            # Without this name sites see "HeadlessChrome", and many refuse it.
            agent = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/%s.0.0.0 Mobile Safari/537.36" % major
            self.agents = agent, "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/%s.0.0.0 Safari/537.36" % major
            self.setup = [("Page.enable", {}), ("Emulation.setUserAgentOverride", {"userAgent": agent}),
                # Light colours also when the Mac is in dark mode. "reduce" would keep the page calm, but many sites (claude.dev) then show no animations at all: page.js makes it calm.
                ("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}, {"name": "prefers-reduced-motion", "value": "no-preference"}]}),
                ("Page.addScriptToEvaluateOnNewDocument", {"source": ONE_TAB}),
                ("Page.addScriptToEvaluateOnNewDocument", {"source": self.script, "worldName": "alpine"}),
                # Each page that arrives is stopped for a moment: a redirect to mailto: and the like would start a program on the Mac.
                ("Fetch.enable", {"patterns": [{"urlPattern": "*", "resourceType": "Document", "requestStage": "Response"},
                                                {"urlPattern": "*", "resourceType": "Document", "requestStage": "Request"}]
                                  + ([{"urlPattern": u, "requestStage": "Request"} for u in ("http://*", "https://*")] if answer else [])}),
                ("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True})]
            if live: self.setup += live.SETUP
            for method, params in self.setup: c.call(method, params)
            for method, params in (("Log.enable", {}), ("Inspector.enable", {}), ("Emulation.setTouchEmulationEnabled", {"enabled": True}),
                                   ("Page.setInterceptFileChooserDialog", {"enabled": True})): c.call(method, params)
            c.call("Browser.setDownloadBehavior", {"behavior": "deny", "eventsEnabled": True}, None)
            c.call("Browser.grantPermissions", {"permissions": []}, None)   # none given = all refused
            c.call("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}, None)
            self.resize(w, h, zoom)
            self.stack = [self.save_tab()]
        except BaseException: c.stop(); raise

    def size(self): return math.ceil(self.w / self.zoom), math.ceil(self.h / self.zoom)
    def stop(self): self.dead = True; self.chrome.stop()

    def save_tab(self): return {k: getattr(self, k) for k in TAB} | {"target": self.target, "session": self.chrome.session}
    def show_tab(self, d):
        for k in TAB: setattr(self, k, d[k])
        self.target, self.chrome.session = d["target"], d["session"]
    def new_tab(self, target, session):
        return {"target": target, "session": session, "frame": None, "frames": {}, "worlds": {}, "loading": False, "scale": 1.0, "going": 0,
                "opening": None, "failed": False, "rest": [0, 0], "nav": 0, "field_at": None, "base": None, "leaving": False, "arrived": 0,
                "held": None, "backed": None, "bounced": set(), "previews": {}, "tones": {}, "verdicts": picture.Verdicts(), "lit": False, "short": False, "moving": moving.Moving(),
                "bits": None, "shot": None, "quiet": 0.0, "edges": False, "inline": False, "side": False}
    def in_popup(self): return len(getattr(self, "stack", ())) > 1
    def hidden_tab(self, session):
        if not session or session == self.chrome.session: return None
        return next((t for t in getattr(self, "stack", ()) if t["session"] == session), None)
    def cast(self, on, session):
        self.chrome.send("Page.startScreencast" if on else "Page.stopScreencast",
                         {"format": "png", "maxWidth": self.w // 4, "maxHeight": self.h // 4} if on else {}, session, then=lambda m: None)

    def after_show(self, notify=True):   # the page behind a pop-up is in front again: its own size, previews and picture
        c = self.chrome
        try:
            c.send("Emulation.setDeviceMetricsOverride", self.shape(), self.chrome.session, then=lambda m: None)
            if self.watching: self.cast(True, self.chrome.session)
        except ChromeDead: pass
        if notify: self.notify("look")

    def same_tab(self, url, target):   # a page target that cannot be a pop-up: its address goes into the page in front, as before
        c = self.chrome
        c.send("Target.closeTarget", {"targetId": target}, None)
        if re.match("https?:", url or "", re.I): c.send("Page.navigate", {"url": url}, then=lambda m: None)
        elif url and not url.startswith("about:"): self.refuse(url.split(":")[0])

    def push_popup(self, s, info):
        c = self.chrome
        self.stack[-1] = self.save_tab()
        old = self.chrome.session
        if self.watching: self.cast(False, old)
        d = self.new_tab(info["targetId"], s)
        self.stack.append(d); self.show_tab(d)
        for method, params in self.setup: c.send(method, params, s)
        for method, params in (("Log.enable", {}), ("Inspector.enable", {}), ("Emulation.setTouchEmulationEnabled", {"enabled": True}),
                               ("Page.setInterceptFileChooserDialog", {"enabled": True})): c.send(method, params, s)
        c.send("Emulation.setDeviceMetricsOverride", self.shape(), s)
        def frame(m):
            if not m or "result" not in m: return
            fid = m["result"]["frameTree"]["frame"]["id"]
            t = next((t for t in getattr(self, "stack", ()) if t["session"] == s), None)
            if t is None: return
            t["frame"] = fid
            if t is self.stack[-1]: self.frame = fid; self.notify("look")
        c.send("Page.getFrameTree", session=s, then=frame)
        c.send("Runtime.runIfWaitingForDebugger", session=s)
        if self.watching: self.cast(True, s)

    def close_popup(self, notify=True):
        stack = getattr(self, "stack", [])
        if len(stack) <= 1: return False
        gone, c = stack.pop(), self.chrome
        try:
            if self.watching: self.cast(False, gone["session"])
            c.send("Target.closeTarget", {"targetId": gone["target"]}, None)
        except ChromeDead: pass
        self.show_tab(stack[-1]); self.after_show(notify)
        return True

    def close_popups(self, notify=True):
        stack = getattr(self, "stack", [])
        if len(stack) <= 1: return
        c = self.chrome
        try:
            if self.watching: self.cast(False, stack[-1]["session"])
            for t in reversed(stack[1:]): c.send("Target.closeTarget", {"targetId": t["target"]}, None)
        except ChromeDead: pass
        del stack[1:]
        self.show_tab(stack[0]); self.after_show(notify)

    def lost_tab(self, session_id, crashed=False):
        """A page target crashed or detached: a pop-up goes and the page behind it comes back; the main tab ends Chrome."""
        c, stack = self.chrome, getattr(self, "stack", [])
        i = next((j for j, t in enumerate(stack) if t["session"] == session_id), None)
        if i is None:
            if not stack and session_id == c.session:
                c.gone = True; c.no_answers(); self.notify("dead", self); return True
            return False
        if i == 0:
            c.gone = True; c.no_answers(); self.notify("dead", self); return True
        was, gone = i == len(stack) - 1, stack.pop(i)
        if crashed:
            try: c.send("Target.closeTarget", {"targetId": gone["target"]}, None)
            except ChromeDead: pass
        if was: self.show_tab(stack[-1]); self.after_show()
        return True

    # ---- what Chrome tells by itself (in its reading thread: send, never call) ----
    def event(self, m):
        method, p, session = m["method"], m.get("params", {}), m.get("sessionId")
        if method != "dead" and self.live and self.live.event(m): return
        mine = session == self.chrome.session if method != "dead" else True
        away = self.hidden_tab(session)
        try:
            if method == "dead": self.notify("dead", self)
            elif method == "Page.screencastFrame":   # a small preview: does the page look different from the last one?
                if session != self.chrome.session: return
                self.chrome.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}, session)
                if time.time() < self.quiet: return   # our own scrolling for read ahead: the page did not change
                # At zoom 2.5 our own pictures cause previews too, of another width: compared with the last one of that width, so this comes to rest.
                width = p["metadata"]["deviceWidth"]
                if p["data"] != self.previews.get(width): self.previews[width] = p["data"]; self.moving.newest = width, p["data"]; self.notify("moved")
            elif method == "Fetch.requestPaused": self.request(p, session)
            elif method == "Page.frameStartedLoading":
                if mine and p["frameId"] == self.frame: self.loading = True; self.notify("look")
                elif away is not None and p["frameId"] == away["frame"]: away["loading"] = True
            elif method == "Page.frameStoppedLoading":
                if mine and p["frameId"] == self.frame: self.loading = self.leaving = False; self.notify("loaded")
                elif away is not None and p["frameId"] == away["frame"]: away["loading"] = away["leaving"] = False
            elif method == "Page.frameStartedNavigating":
                if "samedocument" in p["navigationType"].lower(): pass
                elif mine and p["frameId"] == self.frame: self.leave()
                elif away is not None and p["frameId"] == away["frame"]:
                    away["leaving"], away["held"], away["nav"] = True, None, away["nav"] + 1
            elif method == "Page.frameNavigated" and not p["frame"].get("parentId"):
                if mine:
                    self.leave(); self.leaving, self.arrived = False, time.time()
                    self.frame = p["frame"]["id"]; self.worlds.pop("page", None); self.scale, self.base, self.rest, self.bits = 1.0, None, [0, 0], None
                    self.verdicts.clear()   # the page's pictures are gone
                    self.failed = "unreachableUrl" in p["frame"]
                    if self.failed and not self.going: self.notify("say", "This page did not open")
                    self.notify("look")
                elif away is not None:   # a page behind a pop-up went on by itself
                    away["leaving"], away["arrived"] = False, time.time()
                    away["frame"] = p["frame"]["id"]; away["worlds"].pop("page", None); away["scale"], away["base"], away["rest"], away["bits"] = 1.0, None, [0, 0], None
                    away["verdicts"].clear(); away["failed"] = "unreachableUrl" in p["frame"]
            elif method == "Page.navigatedWithinDocument":
                if away is not None: away["nav"] += 1
                else: self.nav += 1; self.notify("look")
            elif method == "Page.javascriptDialogOpening":
                leave = p["type"] == "beforeunload"   # "leave this page?": yes, he asked for it
                self.chrome.send("Page.handleJavaScriptDialog", {"accept": leave}, session or "page")
                if not leave: self.notify("say", "The page says: " + p["message"])
            elif method == "Browser.downloadWillBegin": self.notify("say", "Downloads are off")
            elif method == "Page.windowOpen":
                if away is not None: away["opening"] = p["url"]
                else: self.opening = p["url"]
            elif method == "Target.attachedToTarget" and p["waitingForDebugger"]: self.attached(p["sessionId"], p["targetInfo"], session)
            elif method == "Inspector.targetCrashed":
                if not self.lost_tab(session, True) and mine:
                    self.chrome.gone = True; self.chrome.no_answers(); self.notify("dead", self)
            elif method == "Target.detachedFromTarget":
                if not self.lost_tab(p["sessionId"]):
                    self.frames.pop(p["sessionId"], None); self.worlds.pop(p["sessionId"], None)
                    for rec in getattr(self, "stack", ())[:-1]: rec["frames"].pop(p["sessionId"], None); rec["worlds"].pop(p["sessionId"], None)
                self.chrome.give_up(session=p["sessionId"])   # a window that closed itself, a frame that went: Chrome answers nothing for it any more
            elif method == "Log.entryAdded" and p["entry"]["source"] == "security" and p["entry"]["text"].startswith("Not allowed to "):
                scheme = re.search(r": ?([a-z-]+):", p["entry"]["text"])   # Chrome itself stopped a page that went to file:, data: or chrome:
                self.refuse(scheme[1] if scheme else "such")
        except ChromeDead: pass

    def leave(self):   # whoever asks something about the page in this moment would wait until the next one is there
        self.leaving, self.held, self.nav = True, None, getattr(self, "nav", 0) + 1
        self.chrome.give_up("Page.captureScreenshot", "Page.createIsolatedWorld", "Runtime.evaluate")

    def refuse(self, scheme): self.notify("say", "The page wanted to open a %s: address: refused" % scheme.rstrip(":"))

    def request(self, p, session):
        go = {"requestId": p["requestId"]}
        status = p.get("responseStatusCode")
        if status is None and "responseErrorReason" not in p:   # Request stage
            url = p.get("request", {}).get("url", "")
            if p.get("resourceType") == "Document" and url != START_URL:
                scheme = urllib.parse.urlsplit(url).scheme.lower()
                if scheme not in ("http", "https", "about", "blob"):
                    self.refuse(scheme or "strange")
                    return self.chrome.send("Fetch.failRequest", {**go, "errorReason": "Aborted"}, session)
            if self.answer and re.match(r"https?://", url, re.I):   # only tests stop requests before they leave
                return self.chrome.send(*self.answer(p), session=session)
            return self.chrome.send("Fetch.continueRequest", go, session)
        to = next((h["value"] for h in p.get("responseHeaders") or () if h["name"].lower() == "location"), None)
        if to and 300 <= status < 400:
            scheme = urllib.parse.urlsplit(urllib.parse.urljoin(p["request"]["url"], to)).scheme
            if scheme not in ("http", "https"):
                self.refuse(scheme or "strange")
                return self.chrome.send("Fetch.failRequest", {**go, "errorReason": "Aborted"}, session)
        self.chrome.send("Fetch.continueRequest", go, session)

    def attached(self, s, info, parent):
        c = self.chrome
        if info["type"] == "page" and info["targetId"] != self.target:
            url, self.opening = info.get("url") or self.opening, None
            if info.get("openerId") == self.target and getattr(self, "stack", None):
                if time.time() - self.clicked >= CLICK:   # an advertising window without a click: closed, the page gets null
                    c.send("Target.closeTarget", {"targetId": info["targetId"]}, None); return
                if len(self.stack) - 1 >= POPUPS: self.same_tab(url, info["targetId"]); return
                self.push_popup(s, info); return
            self.same_tab(url, info["targetId"]); return   # a tab that opened anyway: its address goes into the page in front
        if info["type"] == "iframe":
            hidden = next((t for t in getattr(self, "stack", ()) if t["session"] == parent and t is not self.stack[-1]), None)
            if hidden is not None: hidden["frames"][s] = info["targetId"]
            else: self.frames[s] = info["targetId"]
            for method, params in self.setup: c.send(method, params, s)
        c.send("Runtime.runIfWaitingForDebugger", session=s)

    # ---- questions to the page ----
    def js(self, expression, session="page"):
        """Runs in our own world in the page (or in a frame of another site)."""
        c = self.chrome
        for again in (False, True):
            if self.leaving: raise Leaving()
            try:
                if session not in self.worlds:
                    frame = self.frame if session == "page" else self.frames[session]
                    world = c.call("Page.createIsolatedWorld", {"frameId": frame, "worldName": "alpine"}, session)["executionContextId"]
                    if c.call("Runtime.evaluate", {"expression": "typeof alpine", "contextId": world, "returnByValue": True}, session)["result"].get("value") != "object":
                        c.call("Runtime.evaluate", {"expression": self.script, "contextId": world}, session)
                    self.worlds[session] = world
                r = c.call("Runtime.evaluate", {"expression": expression, "contextId": self.worlds[session], "returnByValue": True, "awaitPromise": True}, session)
                if "exceptionDetails" in r: raise ChromeError("page.js: " + str(r["result"].get("description"))[:200])
                return r["result"].get("value")
            except (ChromeError, KeyError) as e:   # most often: the page has become another one in this moment
                self.worlds.pop(session, None)
                if again: raise ChromeError(str(e))

    def field(self, got=0):
        """The text field with the focus: (which one, kind) or None. got: what alpine.look() already said about it."""
        if got == 0: got = self.js("alpine.field()")
        if got != "frame": return tuple(got) if got else None
        order = list(self.frames)
        if getattr(self, "field_at", None) in order:
            order.remove(self.field_at); order.insert(0, self.field_at)
        for s in order:
            try: f = self.js("document.hasFocus() ? alpine.field() : null", s)
            except ChromeError: continue
            if isinstance(f, list): self.field_at = s; return s + f[0], f[1]
        self.field_at = None
        return None

    def look(self):
        """What the page is now (see alpine.look), with "bits": the view as the Kindle's dots. None when the page is just changing."""
        if not self.looking.acquire(timeout=2): raise ChromeError("busy")
        try: return self.look_once()   # two pictures at the same time leave Chrome at the wrong size
        finally: self.looking.release()

    def look_once(self):
        c = self.chrome
        for _ in range(4):
            if self.leaving: raise Leaving()
            try:
                if self.shot: self.shot.done.wait(LIMIT); self.shot = None
                ask = "alpine.look(%s, %s, %s, %s, %s)" % (self.zoom, json.dumps([n for n, i in self.moving.items.items() if i.at]), json.dumps(self.edges), json.dumps(self.inline), json.dumps(self.rows))
                got = self.js(ask)
                # Without "clip": right after a swipe the page says it has moved when it is not drawn yet, and a clip then cuts out a white band.
                shot = c.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
                png = base64.b64decode(shot.get()["data"])
                # Right after a swipe the page still tells its old place, and the picture has the new one already: the places of the pictures
                # are then one step behind (a light drawing got dark strips at its top and bottom). So: asked again once the picture is there. The same when a bar
                # has just come back over them: it is no part of the picture behind it, and must not be turned with it.
                after, boxes, got["hides"], by, lie = self.js("[alpine.there(), alpine.floats(%s), alpine.hides(%s), alpine.moves(), alpine.lie(%s)]" % ((self.zoom,) * 3))
                if by: self.moves, self.told = [a + b for a, b in zip(self.moves, by)], True
                if after[3:] == got["there"][3:] and (after[:3] != got["there"][:3] or any(lie.get(p[4]) != p[:4] for p in got["pictures"])): got = {**self.js(ask), "hides": got["hides"]}; after = self.js("alpine.there()")
            except ChromeError: time.sleep(0.05); continue
            got["changes"] = bool(got.get("floats")) and boxes != got["floats"]
            if got["changes"]: got["floats"] = boxes   # what stays while he scrolls: its last place. Where it was a moment ago is in "hides"
            if after == got["there"]: break   # else it goes on by itself: another picture
        else: return None
        got["moves"], got["told"], self.moves, self.told = self.moves, self.told, [0, 0], False   # told: the page knew it at all
        want = bool(self.turned and got.get("full") and not self.base and not self.lies)
        if want != self.side:   # a film in full screen lies sideways while Rotate is on: Chrome gets the turned shape, and the next look shows it
            self.side, self.bits = want, None
            self.metrics(self.w)
            try: self.js("[80, 400, 1200].forEach(t => setTimeout(() => dispatchEvent(new Event('resize')), t)), 1")   # YouTube measures its film while the page is still turning, and leaves it too small
            except (ChromeError, ChromeTimeout): pass
            return None
        self.scale = after[2]
        for scheme in got["refused"]: self.refuse(scheme)
        self.short, self.verdicts.guess = got["short"], not got["thumbs"]
        if got["lit"] != self.lit: self.lit = got["lit"]; self.verdicts.clear(); self.tones.clear()   # the page was turned round: what was found out about its pictures is wrong now
        played = self.film_light() if got.get("eye") else None
        if played is not None: self.verdicts["film", got["eye"]] = played
        got["field"] = self.field(got["field"])
        m, (pw, ph) = self.moving, (self.h, self.w) if self.side else (self.w, self.h)
        grey = picture.greys(png, pw, ph)
        m.w, m.h = pw, ph
        shares, still = {p[4]: p[5] for p in got["pictures"]}, grey
        mine = [] if self.side else m.place(got["pictures"], got["over"])   # sideways nothing but the film moves
        if mine:   # white for the others: else the dots of a picture around it would change with it
            still = bytearray(grey)
            for x, y, w, h in (i.at for i in mine):
                for at in range(y * pw + x, (y + h) * pw, pw): still[at:at + w] = b"\xff" * w
            still = bytes(still)
        photos = [] if self.dark else None
        bits = picture.to_dots(still, pw, ph, [p for p in got["pictures"] if p[4] not in {i.name for i in mine}], self.tones, self.verdicts, photos)   # one that shows less than 64 dots is not "mine" now: it stands
        for i in mine: bits = picture.paste(bits, pw, *i.dots) if i.dots else m.draw(i, grey, bits, shares[i.name], self.verdicts)
        if self.dark: photos += [i.at for i in mine if i.curve and i.curve[2] is None and picture.photo(self.verdicts, i.name, picture.sample(grey, pw, i.at), shares[i.name])]
        self.photos = photos or []
        bits = picture.sign(bits, pw, ph, got["signs"]); lit = picture.night(bits, pw, ph, self.photos)
        self.bits, got["bits"] = [picture.turn(b, pw, ph) if self.side else b for b in (bits, lit)]
        return got

    def frame_of(self, i, stop):
        """The next picture of the moving one: the view's dots with new ones in its place. None when stop() became true (a touch of his) or it is not where it was."""
        if self.side: return None
        ask, c = "alpine.where(%s, %s)" % (json.dumps(i.name), self.zoom), self.chrome
        with self.looking:
            if self.shot: self.shot.done.wait(LIMIT)
            before = self.js(ask)
            if not self.bits or not before or self.moving.fit(before[0]) != i.at or before[1] != (i.over or before[1]): return None
            i.over = before[1]
            self.shot = c.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
            while not self.shot.done.wait(.004):
                if stop(): return None   # the next look waits for it: two at the same time leave Chrome at the wrong size
            shot, self.shot = self.shot, None
            if self.js(ask) != before or stop() or not self.bits: return None
            self.bits = self.moving.draw(i, picture.greys(base64.b64decode(shot.get()["data"]), self.w, self.h), self.bits, verdicts=self.verdicts)
            return picture.night(self.bits, self.w, self.h, self.photos)

    def away(self, y):
        """Read ahead, one step: scrolls to y (the page's own px), takes a picture, and goes back to exactly where the page was (the scroll events of it are held
        back, and so are the previews). Gives what the place holds ("at": where it got to, "png", "pictures", "bars") and "before", the place it left;
        "home": did it get back exactly; if not, read ahead is over for this page."""
        c = self.chrome
        with self.looking:
            if self.leaving: raise Leaving()
            if self.shot: self.shot.done.wait(LIMIT); self.shot = None
            self.quiet, home, got, back = float("inf"), None, None, None
            try:
                names = ("lane", "laneAway", "laneBack") if self.rows else ("place", "away", "back")   # rows: whatever scrolls here, also a list inside the page
                home = self.js("alpine.%s()" % names[0])
                got = self.js("alpine.%s(%r, %s, %s)" % (names[1], y, self.zoom, json.dumps(self.inline)))
                got.setdefault("before", home)
                got["png"] = base64.b64decode(c.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True}).get()["data"])
                got["slipped"] = not self.rows and bool(self.js("alpine.slipped()"))   # its lines have moved meanwhile: the picture is of no use
            finally:
                for _ in range(3 if home else 0):   # exactly the same place; if the page has moved by itself, it is put right once more
                    try: back = self.js("alpine.%s(%r)" % (names[2], home[1]))
                    except (ChromeError, ChromeTimeout): time.sleep(.05); continue
                    if back == home: break
                self.quiet = time.time() + .3
            got["home"] = back == home
            return got

    def history(self):
        for last in (False,) * 20 + (True,):
            try: h = self.chrome.call("Page.getNavigationHistory"); break
            except ChromeError as e:   # "Not attached to an active page": one page takes the place of another in this moment; a Back must not get lost in it
                if last or "Not attached" not in str(e): raise
                time.sleep(.05)
        return h["currentIndex"], h["entries"]

    def share_view(self):
        """For `share`: the page as text (alpine.plain) and what he sees as a PNG. Waits for the look in progress; never two pictures at the same time."""
        got = self.js("alpine.plain()")
        with self.looking:
            if self.shot: self.shot.done.wait(LIMIT); self.shot = None
            got["png"] = base64.b64decode(self.chrome.send("Page.captureScreenshot", {"format": "png"}).get()["data"])
            return got

    def status(self):
        """Address, title, and if there is a page before and after this one. Chrome itself knows this, also when the page is stuck."""
        i, e = self.history()
        return {"url": e[i]["url"], "title": e[i]["title"], "back": i > 0 and e[i - 1]["url"] != "about:blank", "forward": i + 1 < len(e)}

    # ---- what he does ----
    @property
    def lies(self): return self.w > self.h   # with Rotate on the app shows every page on its side: its view is that wide, and it turns our pictures itself, but not those of a film (live.py)

    def refit(self, w, h, zoom):   # another view or another size of the letters, at the same place of the page
        self.whole(); self.js("alpine.hold()"); self.resize(w, h, zoom); self.js("alpine.put()")

    def resize(self, w, h, zoom):
        self.w, self.h, self.zoom, self.bits = w, h, zoom, None
        self.metrics(w)

    def shape(self, w=None, h=None, zoom=None, side=None):
        """The parameters of Emulation.setDeviceMetricsOverride for a view w x h. Sideways: the page is h x w."""
        w = self.w if w is None else w; h = self.h if h is None else h
        zoom = self.zoom if zoom is None else zoom; side = self.side if side is None else side
        width, height = math.ceil(w / zoom), math.ceil(h / zoom)
        out = {"width": width, "height": height, "deviceScaleFactor": zoom, "mobile": True}
        if side: out["width"], out["height"] = height, width
        if out["width"] > out["height"]:
            out["screenOrientation"] = {"type": "landscapePrimary", "angle": 90}
        return out

    def metrics(self, w):
        self.chrome.call("Emulation.setDeviceMetricsOverride", self.shape(w))

    def set_zoom(self, zoom): self.refit(self.w, self.h, zoom)

    wide = False   # the page as on a computer, with every column (his, 24 Dec 2026)
    def computer(self, on, zoom):
        """The page is as wide as on a computer, or as on a phone again. The site is told, too: many send another page to a phone. So it is loaded again."""
        self.whole(); self.wide = on
        name = "Emulation.setUserAgentOverride", {"userAgent": self.agents[on]}
        self.setup = [name if s[0] == name[0] else s for s in self.setup]
        for t in {self.chrome.session, *(t["session"] for t in self.stack), *self.frames}: self.chrome.send(*name, t)
        self.resize(self.w, self.h, zoom); self.reload()

    def part(self, x, y):
        """A tap into the whole page as on a computer: the column under the finger fills the screen, its letters at most a little larger than usual."""
        at = self.point(x, y); left, width = self.js("alpine.part(%f, %f)" % (at["x"], at["y"]))
        px, py, was = self.js("alpine.place()"); k = self.zoom
        view, high = self.w / k, self.h / k
        new = was * min(max(view / was / (width + 24), 1.4), USUAL / k * 1.15)
        now = self.enlarge(new, was); room = view / now[2]
        to = px + (left + width / 2 - room / 2 if width <= room else min(max(at["x"] - room / 2, left - 12), left + width + 12 - room))
        self.scale, self.base, self.rest = now[2], was if now[2] > was * 1.01 else None, [0, 0]
        self.slide(to - now[0], py + at["y"] - high / now[2] / 2 - now[1])

    def slide(self, x, y):   # so many px of the page along, also inside a page that is enlarged
        by = [round(x), round(y)]
        if any(by): at = self.js("alpine.still()"); self.chrome.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "deltaX": by[0], "deltaY": by[1], "x": at[0], "y": at[1]})

    def watch(self, on):   # tells us when the page looks different: Chrome sends a small preview then
        if on == self.watching: return
        self.watching = on
        self.chrome.call("Page.startScreencast" if on else "Page.stopScreencast", {"format": "png", "maxWidth": self.w // 4, "maxHeight": self.h // 4} if on else {})

    def open(self, url):
        """Starts loading. Does not wait: a slow site must not stop everything else."""
        self.close_popups(False); self.clicked = 0.0
        self.loading, self.going = True, self.going + 1
        self.leave()
        def answer(m):
            self.going -= 1
            error = ((m or {}).get("result") or {}).get("errorText", "")
            if error or not ((m or {}).get("result") or {}).get("loaderId"): self.loading = self.leaving = False
            if error and "ABORTED" not in error:
                error = error.replace("net::ERR_", "")
                self.notify("say", "This page did not open: " + (WHY.get(error) or WHY.get(error.split("_")[0]) or error.replace("_", " ").lower()))
            self.notify("look")
        self.chrome.send("Page.navigate", {"url": url}, then=answer)

    def point(self, x, y):   # a view dot as Chrome counts
        if self.side: x, y = y, self.w - 1 - x   # glass -> page
        k = self.zoom * self.scale; return {"x": x / k, "y": y / k}

    def tap(self, x, y):
        self.clicked = time.time()
        at, c, i = self.point(x, y), self.chrome, None if self.side else self.bits and self.moving.under(x, y)   # no bits: those are another page's; sideways nothing moves
        if i:   # it plays or rests, unless it is a link or has buttons: then the page gets the tap, and perhaps starts it
            if not self.js("alpine.button(%f, %f)" % (at["x"], at["y"])): self.moving.turn(i); return
            if i.state != "play": self.moving.play(i)
        c.send("Input.dispatchMouseEvent", {"type": "mouseMoved", **at})
        for kind in ("mousePressed", "mouseReleased"): done = c.send("Input.dispatchMouseEvent", {"type": kind, "button": "left", "clickCount": 1, **at})
        done.get()

    def movie(self, x, y):
        """The video to watch that lies there (see alpine.movie), or None."""
        at = self.point(x, y); got = self.js("alpine.movie(%f, %f)" % (at["x"], at["y"]))
        return got if isinstance(got, dict) and got.get("from") else None

    def pause(self):   # every video of the page, also in the frames of other sites
        for s in ["page", *self.frames]:
            try: self.js("alpine.pause()", s)
            except ChromeError: pass

    def scroll(self, x, y, dots, aside=0):
        """Moves what is under this place by so many dots. As a mouse wheel, so lists inside a page move too.
        Chrome only scrolls by whole CSS units (2 or 2.5 dots): what is left over goes into the next swipe, so it never adds up."""
        units = [d / self.zoom / self.scale + r for d, r in zip((aside, dots), self.rest)]
        go = [round(u) for u in units]; self.rest = [u - g for u, g in zip(units, go)]
        if any(go): self.chrome.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "deltaX": go[0], "deltaY": go[1], **self.point(x, y)})

    def pinch(self, x, y, f, dx, dy):
        """Two fingers that landed around this place have moved f thousandths as far apart, and dx, dy dots along: what was between them still is."""
        if self.side: return
        left, top, was = self.js("alpine.place()")
        base = self.base or was
        new = min(base * MOST, was * f / 1000)
        if new < base * 1.08: new = base
        now = self.enlarge(new, was)
        self.scale, self.base, self.rest = now[2], base if now[2] > base * 1.01 else None, [0, 0]
        k = self.zoom
        self.slide(left + x / k / was - (x + dx) / k / now[2] - now[0], top + y / k / was - (y + dy) / k / now[2] - now[1])

    def enlarge(self, new, was):
        now = self.magnify(new)
        if new > was and abs(now[2] - new) > .01:   # the page forbids it
            self.js("alpine.loose()")
            for w in (self.w - round(2 * self.zoom), self.w): self.metrics(w)
            now = self.magnify(new)
        return now

    def magnify(self, scale):
        self.chrome.call("Emulation.setPageScaleFactor", {"pageScaleFactor": scale})
        return self.js("alpine.place()")

    def whole(self):   # out again
        if self.base: self.scale, self.base = self.magnify(self.base)[2], None

    def larger(self): return round(100 * self.scale / self.base) if self.base else 100   # in percent

    def mark(self, x, y):
        """The box (view dots, inside the view) of what a tap there would press, or None."""
        at = self.point(x, y); box = self.js("alpine.box(%f, %f, %s)" % (at["x"], at["y"], self.zoom))
        if not box: return None
        pw, ph = (self.h, self.w) if self.side else (self.w, self.h)
        l, t = max(0, box[0]), max(0, box[1]); r, b = min(pw, box[0] + box[2]), min(ph, box[1] + box[3])
        if r <= l or b <= t: return None
        if self.side: return (ph - b, l, b - t, r - l)   # page -> glass
        return (l, t, r - l, b - t)

    def lane(self, y):
        """To this place (the page's own px) of whatever scrolls here."""
        if not self.side: self.held, self.rest = None, [0, 0]; self.js("alpine.laneTo(%r)" % y)

    def words(self, what, x=0, y=0):
        """He chooses words: start, to (a place in the view) -> boxes or a link; text -> the words and what stands around them; off."""
        if self.side: return None
        at = self.point(x, y)
        return self.js({"start": "alpine.words.start(%f, %f, %s)" % (at["x"], at["y"], self.zoom), "to": "alpine.words.to(%f, %f, %s)" % (at["x"], at["y"], self.zoom), "text": "alpine.words.text(2000)", "off": "alpine.words.off()"}[what])

    def drag(self, x, y, d, e=None):
        """The finger that landed there has moved d dots (down is more) and is still down: the page goes along. e: to the right, in a page he has zoomed into."""
        if self.side: return
        if self.short: return   # a YouTube Short does not scroll: the swipe brings the next one when he lifts (swipe)
        e = e or 0 if self.base else 0
        if not self.held: self.held_at = x, y; self.held = [d, 0, self.js("alpine.place()"), self.more(x, y, "false" if d > 0 else "true"), 0]
        self.scroll(x, y, self.held[1] - d, self.held[4] - e); self.held[:2], self.held[4] = (d, d), e

    def dragged(self):
        """How many dots the page has really moved with it, down and to the right: less at its top and its end. A list inside the page counts as gone along."""
        if not self.held: return 0, 0
        d, _, was, room, e = self.held; now = self.js("alpine.place()")
        aside, gone = (round((a - b) * self.zoom * self.scale) for a, b in zip(was[:2], now))
        # At its top or end the page goes less far than the finger: what counts for the next step is where it really is, or it would jump back at the lift.
        if abs(d - gone) > 3 and (gone or not room) and not self.more(*self.held_at, "false" if d > 0 else "true"): self.held[1] = gone
        if self.base and abs(e - aside) > 3 and self.js("(v => %s)(visualViewport)" % ("v.pageLeft < 1" if e > 0 else "v.pageLeft + v.width > document.documentElement.scrollWidth - 1")): self.held[4] = aside
        return gone if gone or not room else d, aside

    def pulled(self, x, y, ux, uy):
        """Was it a long pull down on a page that stood at its top from the start?"""
        return not self.base and not self.short and uy - y >= PULL * self.h and not self.more(x, y, "false") and (not self.held or self.dragged()[0] < 24)

    def swipe(self, x, y, dots, flick=True, aside=0):
        """A swipe. Short ones move the page by what the finger did, so that he can place it; longer ones move it up to 1 + REACH times as far
        (his wish, 20 Dec 2026), but never over something he has not seen: one page at most, or the finger's own way if that is longer."""
        if self.side: return
        if self.short and not self.held:
            if abs(dots) > 120:
                key = {"key": "ArrowDown", "code": "ArrowDown", "windowsVirtualKeyCode": 40} if dots > 0 else {"key": "ArrowUp", "code": "ArrowUp", "windowsVirtualKeyCode": 38}
                for kind in ("rawKeyDown", "keyUp"): self.chrome.call("Input.dispatchKeyEvent", {"type": kind, **key})
            return
        if not self.base and not dots and aside and not self.held: self.sideways(x, y, aside); return
        far = abs(dots)
        if self.held: self.dragged()   # did it come to its top or end?
        gone, over, self.held = -self.held[1] if self.held else 0, -self.held[4] if self.held else 0, None   # what it has gone with the finger already
        self.scroll(x, y, (math.copysign(max(far, min(round(TURN * self.h), round(far * (1 + (REACH if flick else 0) * min(1, far / 300))))), dots) if dots else 0) - gone, (aside if self.base else 0) - over)

    def sideways(self, x, y, aside):
        """A swipe to the side: the row under the finger goes along. No such row: the page gets the finger itself, as some rows are moved by the site's own code."""
        at = self.point(x, y); by = aside / self.zoom / self.scale
        if self.js("alpine.aside(%f, %f, %f)" % (at["x"], at["y"], by)): return
        touch = lambda kind, *p: self.chrome.call("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": a, "y": at["y"]} for a in p]})
        touch("touchStart", at["x"])
        try:
            for i in range(1, 7): touch("touchMove", at["x"] - by * i / 6); time.sleep(.012)
        finally: touch("touchEnd")

    def turn(self, x, y, down):
        """A tap at the edge: on a button there it is a tap (cookie bars). Else one screen further, or a tap when there is nothing further."""
        if self.side:
            self.tap(*((x, y) if x is not None else (self.w / 2, self.h / 2)))
            return
        at = self.point(*((x, y) if x is not None else (self.w / 2, self.h / 2)))
        there = self.js("alpine.press(%f, %f)" % (at["x"], at["y"])) if x is not None else None
        if there: k = self.zoom * self.scale; self.tap(there[0] * k, there[1] * k); return
        if self.js("alpine.room(%f, %f, %s)" % (at["x"], at["y"], "true" if down else "false")):
            self.scroll(*((x, y) if x is not None else (self.w / 2, self.h / 2)), (1 if down else -1) * round(TURN * self.h))
        elif x is not None: self.tap(x, y)

    def step(self, by):
        """One page back (-1) or on (1). False: there is none. Back leaves out a page that only sent him forward again (sign-in pages do)."""
        (i, e), was, self.backed = self.history(), self.backed, None
        ids = [x["id"] for x in e]
        if by < 0 and was in ids[:i]: self.bounced.add(was)   # he went back to it, touched nothing since, and is further on again
        to = i + by
        while by < 0 and to >= 0 and ids[to] in self.bounced: to -= 1
        if not 0 <= to < len(e) or e[to]["url"] == "about:blank":
            if by < 0 and self.in_popup(): self.close_popup(); return True
            return False
        if by < 0: self.backed = ids[to]
        self.chrome.call("Page.navigateToHistoryEntry", {"entryId": ids[to]})
        return True

    def first(self):
        """The start page, before the page he had open: so it is always the last one that Back comes to."""
        self.open(START_URL)
        end = time.time() + 2
        while self.leaving and time.time() < end: time.sleep(.01)

    def reload(self): self.chrome.call("Page.reload")

    def more(self, x, y, down):   # does what lies there still scroll that way?
        at = self.point(x, y)
        return self.js("alpine.room(%f, %f, %s)" % (at["x"], at["y"], down))

    def type(self, text):
        if not self.field(): return
        if len(text) > 1: self.chrome.call("Input.insertText", {"text": text}); return
        for kind in ("keyDown", "keyUp"):   # single letters as keys: some pages only listen to those
            done = self.chrome.send("Input.dispatchKeyEvent", {"type": kind, "key": text, **({"text": text, "unmodifiedText": text} if kind == "keyDown" else {})})
        done.get()

    def paste(self, text):
        """Words he pastes, all at once: into the field that has the cursor, as from a clipboard."""
        f = self.field()
        if not f or not text: return
        where = next((s for s in self.frames if f[0].startswith(s)), "page")
        rest = self.js("alpine.paste(%s)" % json.dumps(text), where)
        if rest: self.chrome.call("Input.insertText", {"text": rest})

    def key(self, name, mods=""):
        if not self.field(): return
        key, code, text = KEYS[name]
        edit = EDITS.get((name, mods))
        if (name in ("all", *HISTORY) or mods) and not edit: return
        extra = {"modifiers": MODS[mods]} if mods else {"modifiers": HISTORY[name]} if name in HISTORY else {}
        for kind in ("keyDown", "keyUp"):
            done = self.chrome.send("Input.dispatchKeyEvent", {"type": kind, "key": key, "code": key, "windowsVirtualKeyCode": code, **extra,
                                                              **({"text": text} if text and kind == "keyDown" else {}), **({"commands": [edit]} if edit and kind == "keyDown" else {})})
        done.get()

    def blur(self):
        for s in ["page", *self.frames]:
            try: self.js("alpine.blur()", s)
            except ChromeError: pass

    def reader(self, on, style=None):   # style: his three steps of text settings (page.js STEPS)
        self.whole()
        if on:
            try: self.photos()
            except (ChromeError, ChromeTimeout): pass   # then without them
        return self.js("alpine.reader(%s, %s)" % ("true" if on else "false", json.dumps(style)))

    def photos(self):
        """What the reading view cannot copy (films, drawings, diagrams, players) as pictures, taken before the sheet is up. At most PHOTOS seconds."""
        until = time.monotonic() + PHOTOS
        for i, v in enumerate(self.js("alpine.views()")):
            if time.monotonic() > until: return
            clip = {"x": v["x"], "y": v["y"], "width": v["w"], "height": v["h"], "scale": 1}
            with self.looking:
                if self.shot: self.shot.done.wait(LIMIT); self.shot = None
                data = self.chrome.send("Page.captureScreenshot", {"format": "jpeg", "quality": 88, "clip": clip, "captureBeyondViewport": True}).get()["data"]
            self.js("alpine.photo(%d, %s)" % (i, json.dumps("data:image/jpeg;base64," + data)))

    def halt(self):
        """Stops loading, and the script of a page that keeps Chrome waiting. Any thread may call this."""
        self.chrome.send("Page.stopLoading", then=lambda m: None)
        if self.chrome.waiting() > 1: self.unstick()

    def unstick(self): self.chrome.send("Runtime.terminateExecution", then=lambda m: None)

    def fetch(self, url):
        """The bytes of an image of this page: from Chrome's memory if they are there, else loaded again with Chrome."""
        c = self.chrome
        if url.startswith("data:"):
            head, _, data = url.partition(",")
            try: return base64.b64decode(urllib.parse.unquote(data)) if head.endswith(";base64") else urllib.parse.unquote_to_bytes(data)
            except ValueError: return None
        if not re.match("https?:", url, re.I): return None
        try:
            r = c.call("Page.getResourceContent", {"frameId": self.frame, "url": url})
            return base64.b64decode(r["content"]) if r["base64Encoded"] else r["content"].encode()
        except (ChromeError, ChromeTimeout): pass
        try:
            r = c.call("Network.loadNetworkResource", {"frameId": self.frame, "url": url, "options": {"disableCache": False, "includeCredentials": True}})["resource"]
            if not r.get("success") or "stream" not in r: return None
            parts, size, end = [], 0, False
            while not end and size < 30e6:
                part = c.call("IO.read", {"handle": r["stream"]})
                raw = part.get("data", "")
                chunk = base64.b64decode(raw) if part.get("base64Encoded") else raw.encode()
                parts.append(chunk); size += len(chunk); end = part.get("eof")
            c.call("IO.close", {"handle": r["stream"]})
            return b"".join(parts)
        except (ChromeError, ChromeTimeout): return None
