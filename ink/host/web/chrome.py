"""Chrome without a window, and one page in it: the engine. page.py knows only what `Tab` can do (DESIGN.md, "The engine"), so another engine needs only this file and parts.py anew.
Chrome is spoken to through two pipes. No threads: turn() takes in what has come, call() waits for one answer; whoever waits beside Chrome (the line) is served meanwhile."""
import base64, collections, fcntl, fractions, json, math, os, re, select, signal, subprocess, time, urllib.parse
import fast, system
from parts import Parts, parts

FLAGS = ("--headless=new --remote-debugging-pipe --no-first-run --no-default-browser-check --hide-scrollbars --disable-smooth-scrolling --mute-audio "
         "--disable-checker-imaging --disable-background-networking --disable-component-update --disable-sync").split()
NO_KEYS = ("--password-store=basic", "--use-mock-keychain")      # for tests: his keychain, with which Chrome locks the cookies of a profile, is never asked for


class Gone(Exception): "Chrome has ended, or takes and says nothing any more."
class No(Exception): "Chrome answered: this cannot be done now. Most often the page is just becoming another one."


class Chrome:
    def __init__(self, profile, width, height, scale, program=None, keys=NO_KEYS):
        program = program or system.CHROME
        if not program: raise Gone("there is no Chrome on this computer")
        ours_r, w = os.pipe(); r, ours_w = os.pipe()
        # Chrome wants its pipes as numbers 3 and 4; sh puts them there and closes the others. Ours lie above 9, so that sh never writes one over the other
        theirs_r, theirs_w = (fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in (r, w)); os.close(r); os.close(w)
        self.process = subprocess.Popen(["/bin/sh", "-c", 'exec 8<&"$1" 9>&"$2"; exec 3<&8 4>&9 8<&- 9>&-; shift 2; exec "$@"', "sh", str(theirs_r), str(theirs_w), program, *FLAGS,
            "--user-data-dir=" + profile, "--force-device-scale-factor=%g" % scale, "--window-size=%d,%d" % (width, height), *keys, "about:blank"],
            pass_fds=(theirs_r, theirs_w), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        os.close(theirs_r); os.close(theirs_w); os.set_blocking(ours_w, False)
        self.read_end, self.write_end, self.rest, self.number, self.answers, self.waiting = ours_r, ours_w, [], 0, {}, {}
        self.news, self.hears, self.beside = [], None, {}      # hears(event): what Chrome tells by itself, at once (it may send, never call); without it the events gather in news. beside: {file: call}

    def turn(self, wait=0):
        """Takes in what has come, from Chrome or beside it, for at most `wait` seconds until there is something."""
        ready = select.select([self.read_end, *self.beside], [], [], max(0, wait))[0]
        if not ready and self.process.poll() is not None: raise Gone("Chrome has ended")      # a helper of it that lived longer would hold the pipe
        for f in ready:
            if f in self.beside: self.beside[f]()
        if self.read_end not in ready: return bool(ready)
        data = os.read(self.read_end, 1 << 20)
        if not data: raise Gone("Chrome has ended")
        *whole, last = data.split(b"\0")
        if whole: whole[0] = b"".join(self.rest) + whole[0]; self.rest = [last]
        else: self.rest.append(last)
        for m in map(json.loads, whole):
            if "id" not in m: self.hears(m) if self.hears else self.news.append(m)
            elif m["id"] in self.waiting:
                then = self.waiting.pop(m["id"])
                if then: then(m)
                else: self.answers[m["id"]] = m
        return True

    def send(self, method, params=None, page=None, then=None):
        """Says it and does not wait. then(answer) is called from turn(); an answer nobody asked for is thrown away."""
        self.number += 1
        m = {"id": self.number, "method": method, "params": params or {}}
        if page: m["sessionId"] = page
        if then: self.waiting[self.number] = then
        data, end = memoryview(json.dumps(m).encode() + b"\0"), time.monotonic() + 10
        while data:
            if not select.select([], [self.write_end], [], max(0, end - time.monotonic()))[1]: raise Gone("Chrome takes nothing more")
            try: data = data[os.write(self.write_end, data):]
            except OSError: raise Gone("Chrome has ended")
        return self.number

    def call(self, method, params=None, page=None, limit=10, unless=lambda waited: False): return self.answer(self.ask(method, params, page), method, limit, unless)
    def ask(self, method, params=None, page=None):
        """Says it, for `answer` or `forget` later."""
        n = self.send(method, params, page); self.waiting[n] = None; return n
    def answer(self, n, method, limit=10, unless=lambda waited: False):
        """Waits for the answer. unless(seconds waited): it will never come, or nobody wants it any more."""
        end = time.monotonic() + limit
        while n not in self.answers:
            left = end - time.monotonic()
            if unless(limit - left): self.forget(n); raise No(method + ": the page is becoming another one")
            if left <= 0: self.forget(n); raise Gone("no answer to %s in %d s" % (method, limit))
            self.turn(min(left, .5))
        m = self.answers.pop(n)
        if "error" in m: raise No("%s: %s" % (method, m["error"].get("message")))
        return m["result"]
    def forget(self, n): self.waiting.pop(n, None); self.answers.pop(n, None)

    def end(self):
        """Chrome puts its profile in order and goes. If it does not within 5 seconds, it is ended."""
        self.beside = {}; self.hears = lambda m: None; until = time.monotonic() + 5
        try:
            self.send("Browser.close")
            while time.monotonic() < until: self.turn(.05)
        except Gone:
            try: self.process.wait(max(0, until - time.monotonic()))
            except subprocess.TimeoutExpired: pass
        try: os.killpg(self.process.pid, signal.SIGKILL)       # its helpers live in the same group
        except (ProcessLookupError, PermissionError): pass
        self.process.wait()
        for fd in (self.read_end, self.write_end): os.close(fd)


# ---- the engine, as page.py knows it ----

HOLDERS = 50               # to ask after more things than this costs as much as a new list
Field = collections.namedtuple("Field", "kind box cursor before after boxes")
"""kind: 1 a line, 2 more lines, 3 no words, 4 a number, 5 a password. box: (x0, y0, x1, y1). cursor: (x, y, height), None: not in sight. before, after: what stands there in it (of a password nothing). boxes: of what is chosen in it."""
Stand = collections.namedtuple("Stand", "place rows aside lane box shut itself others refused writes")
"""How the page lies after `go`, in dots.
place: the row at the top of the window. rows: so long is the page. aside: so far it has gone to the side.
lane: a number for the thing that scrolls, 0: nothing does. box: its rectangle (x0, y0, x1, y1), None: the whole window. shut: something lies over all of it.
itself: the place where the page had gone by itself, or None. others: (x0, y0, x1, y1, ways) where a finger moves something else, ways 1 up and down, 2 to the side.
refused: kinds of addresses that the page wanted to open and may not. writes: a field has the cursor."""

SILENT = "The website does not answer."
WHY = {"NAME_NOT_RESOLVED": "There is no website at this address.", "INTERNET_DISCONNECTED": "Your computer is not connected to the internet.", "CONNECTION": SILENT, "TIMED_OUT": SILENT, "ADDRESS": SILENT, "EMPTY": SILENT,
       "HTTP_RESPONSE": "The website has nothing at this address.", "TOO_MANY_REDIRECTS": "The website sends you round in circles.", "CERT": "The website can't prove that it is the right one, so it was not opened."}
KEYS = {"Enter": ("Enter", 13, "\r"), "Tab": ("Tab", 9, ""), "Esc": ("Escape", 27, ""), "Backspace": ("Backspace", 8, ""), "Delete": ("Delete", 46, ""), "Up": ("ArrowUp", 38, ""), "Down": ("ArrowDown", 40, ""),
        "Left": ("ArrowLeft", 37, ""), "Right": ("ArrowRight", 39, ""), "Home": ("Home", 36, ""), "End": ("End", 35, ""), "PageUp": ("PageUp", 33, ""), "PageDown": ("PageDown", 34, ""), "Insert": ("Insert", 45, "")}
HELD = {"Alt": 1, "Ctrl": 2, "Cmd": 4, "Shift": 8}
# What a key with Alt (by words), Cmd or Ctrl does to a text. Chrome does it by itself only for the keys of the computer it runs on.
EDITS = {"Alt+Left": "moveWordLeft", "Alt+Right": "moveWordRight", "Alt+Backspace": "deleteWordBackward", "Alt+Delete": "deleteWordForward", "Cmd+Left": "moveToBeginningOfLine", "Cmd+Right": "moveToEndOfLine",
         "Cmd+Up": "moveToBeginningOfDocument", "Cmd+Down": "moveToEndOfDocument", "Cmd+Backspace": "deleteToBeginningOfLine", "Cmd+a": "selectAll", "Ctrl+a": "selectAll"}
STUCK = 1                  # seconds: a page of before that has not even been asked for by then will not come
HANGS, HURRY = 5, 1        # seconds without an answer until a script counts as one without an end
WAITS_FOR = {"Image", "Font", "Stylesheet"}        # what a page still fetches when it looks finished


class Engine:
    """Chrome with the pages that are open in it. opened: pages that a page has opened itself, not taken over yet."""
    def __init__(self, profile, w, h, scale, keys=NO_KEYS):
        self.chrome = c = Chrome(profile, *units(w, h, scale), scale, keys=keys); c.hears = self.hears; self.tabs, self.opened, self.says, self.first, self.size, self.scale = {}, [], [], None, (w, h, scale), scale
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chrome.js")) as f: self.script = f.read()
        try:
            major = c.call("Browser.getVersion", limit=30)["product"].split("/")[1].split(".")[0]
            self.name = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/%s.0.0.0 Mobile Safari/537.36" % major      # a phone: pages for narrow windows; and many sites refuse a "HeadlessChrome"
            c.send("Browser.setDownloadBehavior", {"behavior": "deny", "eventsEnabled": True}); c.send("Browser.grantPermissions", {"permissions": []})      # none is given: all are refused
            c.call("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}); end = time.monotonic() + 10
            while not self.first:
                if time.monotonic() > end: raise Gone("Chrome has no page")
                c.turn(1)
        except BaseException: c.end(); raise

    def hears(self, m):
        method, p, tab = m["method"], m.get("params", {}), self.tabs.get(m.get("sessionId"))
        if method == "Target.attachedToTarget": self.attached(p["sessionId"], p["targetInfo"], tab)
        elif method == "Target.detachedFromTarget":
            gone = self.tabs.get(p["sessionId"])
            if gone and gone.session == p["sessionId"]: gone.closed = True
            elif gone: gone.frames.pop(p["sessionId"], None); del self.tabs[p["sessionId"]]
        elif method == "Browser.downloadWillBegin": self.says.append("Files can't be downloaded here.")
        elif tab and tab.session == m["sessionId"]: tab.hears(method, p)
    def attached(self, session, info, parent):
        """Something new in Chrome waits until we have said how it shall be."""
        if info["type"] == "page":
            if any(t.target == info["targetId"] for t in self.tabs.values()): self.chrome.send("Target.detachFromTarget", {"sessionId": session}); return
            tab = Tab(self, session, info["targetId"], *self.size)
            if self.first: self.opened.append(tab)
            else: self.first = tab
        elif info["type"] == "iframe" and parent: parent.frames[session] = World(parent, session, info["targetId"]); self.tabs[session] = parent; parent.dress(session)
        self.chrome.send("Runtime.runIfWaitingForDebugger", page=session)
    def end(self): self.chrome.end()


def reason(error):
    error = (error or "").replace("net::ERR_", ""); return "This page did not open. " + next((WHY[k] for k in WHY if error.startswith(k)), "The reason: %s." % (error.replace("_", " ").lower() or "unknown"))
def units(w, h, scale): return -int(-w // scale), -int(-h // scale)      # a window of whole units, as large as the glass or a little larger


class World:
    """chrome.js in one document: in the page itself, or in a page of another site that lies in it (outer: the one around it)."""
    def __init__(self, tab, session, frame): self.tab, self.session, self.frame, self.number, self.outer = tab, session, frame, None, None
    def call(self, method, params=None): return self.tab.chrome.call(method, params, self.session, unless=lambda waited: self.tab.gone_on(waited, self.session))
    def ready(self):
        """Made while the page loads, so that the first look need not wait for it."""
        if self.number is not None: return
        self.number = self.call("Page.createIsolatedWorld", {"frameId": self.frame, "worldName": "ink"})["executionContextId"]
        self.call("Runtime.evaluate", {"expression": self.tab.engine.script + "\n0", "contextId": self.number})      # it is there already, but for a page that was open before us
        self.call("Runtime.addBinding", {"name": "ink_stirs", "executionContextName": "ink"})      # how it tells that something has changed; it counts only for worlds that are there
    def ask(self, what, args, value):
        self.ready()
        try: r = self.call("Runtime.evaluate", {"expression": "ink.%s(%s)" % (what, ", ".join(map(json.dumps, args))), "contextId": self.number, "awaitPromise": True, "returnByValue": value})
        except No: self.number = None; raise
        if "exceptionDetails" in r: raise No("chrome.js, %s: %s" % (what, json.dumps(r["exceptionDetails"])[:300]))
        return r["result"]
    def js(self, what, *args):
        """One of the answers of chrome.js."""
        return self.ask(what, args, True).get("value")
    def lent(self): return self.ask("lent", (), False)["objectId"]                             # the element that it has put aside for us
    def takes_tree(self):
        """What Chrome has made inside a line to write in. A page cannot reach that, and so neither can chrome.js."""
        roots = self.call("DOM.describeNode", {"objectId": self.lent(), "pierce": True})["node"].get("shadowRoots") or [{}]
        if "backendNodeId" not in roots[0]: raise No("a field without a tree")
        tree = self.call("DOM.resolveNode", {"backendNodeId": roots[0]["backendNodeId"], "executionContextId": self.number})["object"]["objectId"]
        self.call("Runtime.callFunctionOn", {"objectId": tree, "functionDeclaration": "function() { ink.takes(this); }"})
    def corner(self):
        """Where it lies in the window."""
        if not self.outer: return 0, 0
        x, y = self.outer.corner(); a, b = self.outer.call("DOM.getBoxModel", {"backendNodeId": self.outer.call("DOM.getFrameOwner", {"frameId": self.frame})["backendNodeId"]})["model"]["content"][:2]; return x + a, y + b


class Tab:
    """One page. What it notices by itself stands in: fresh (another document is here), painted (it shows something), loading, leaving (the next one is on its way), changed (his window looks different), stirred (something may be
    different anywhere), turned (its address or title may be another one), closed, pictures (those under way), says (sentences for him), failed (why this page did not come; then it is an empty one)."""
    def __init__(self, engine, session, target, w, h, scale):
        self.engine, self.chrome, self.session, self.target, self.w, self.h, self.scale = engine, engine.chrome, session, target, w, h, scale; engine.tabs[session] = self
        self.frame, self.here, self.frames, self.marking, self.pictures = target, World(self, session, target), {}, None, set()      # frame: the main one has the number of its target. here: our world in the page; marking: the one in which he marks words
        self.fresh = self.painted = self.loading = self.leaving = self.changed = self.stirred = self.closed = self.turned = False
        self.wants_away, self.stopped = lambda: False, 0             # page.py says whether he wants to go elsewhere; stopped: the number of what we said last when we stopped a script
        self.way = None                                             # the page of before that he goes to: (its number, when to ask again)
        self.failed = self.coming = self.why = None                      # coming: the number of the document that is on its way; why: Chrome's word for what went wrong with it
        self.changed_at = self.changes_at = 0                       # when his window began to look different, and when it did so last
        self.begun, self.answered, self.asked, self.came, self.share = 0, True, set(), 0, 100                   # what the page has asked for, how much of that has come
        self.writing, self.known, self.same = None, None, False                          # the parts as they were last asked for, near what, at which place, with which pictures under way
        self.document, self.documents, self.preview, self.watching, self.taken, self.says = None, set(), None, False, 0, []      # document: the number Chrome gives it; documents: all until now
        for method, params in (("Page.setLifecycleEventsEnabled", {"enabled": True}), ("Network.enable", {"maxTotalBufferSize": 0, "maxResourceBufferSize": 0}), ("Page.setInterceptFileChooserDialog", {"enabled": True}),
                               ("Emulation.setFocusEmulationEnabled", {"enabled": True}), ("Inspector.enable", {})): self.send(method, params)
        self.dress(session); self.shape(w, h, scale)
    def dress(self, session):
        """How every document of this page shall be, also those of other sites in it."""
        for method, params in (("Page.enable", {}), ("Emulation.setUserAgentOverride", {"userAgent": self.engine.name, "platform": "Android"}), ("Emulation.setTouchEmulationEnabled", {"enabled": True}),
                               ("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]}), ("Page.addScriptToEvaluateOnNewDocument", {"source": self.engine.script, "worldName": "ink"}),
                               ("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True})): self.chrome.send(method, params, session)
    def send(self, method, params=None, then=None, session=None): return self.chrome.send(method, params, session or self.session, then)
    def gone_on(self, waited=0, session=None):
        """Is this document no longer the one he sees? Asked again and again while we wait for an answer of it. If its script does not end, we end it: at once when he wants to go elsewhere."""
        if waited > (HURRY if self.wants_away() else HANGS) and self.stopped != self.chrome.number: self.send("Runtime.terminateExecution", session=session); self.stopped = self.chrome.number; self.says.append("A script on this page did not end, so it was stopped.")
        return self.leaving or self.closed or self.fresh
    def call(self, method, params=None): return self.chrome.call(method, params, self.session, unless=self.gone_on)
    def ready(self):
        self.here.ready()
        if self.failed: self.js("empties")                          # else Chrome's own words would stand there
    def is_ready(self): return self.here.number is not None
    def js(self, what, *args): return self.here.js(what, *args)

    # ---- what it tells by itself ----
    def hears(self, method, p):
        main = (p.get("frameId") or p.get("frame", {}).get("id")) == self.frame
        if method == "Page.frameStartedNavigating" and main and "samedocument" not in p.get("navigationType", "").lower(): self.begins(); self.leaving, self.coming, self.why = True, p["loaderId"], None
        elif method == "Page.frameNavigated" and main: self.failed = reason(self.why) if p["frame"].get("unreachableUrl") else None; self.arrived(p["frame"]["loaderId"]); self.painted = self.painted or p.get("type") == "BackForwardCacheRestore"
        elif method == "Page.lifecycleEvent" and main:
            if p["loaderId"] not in self.documents: self.arrived(p["loaderId"])      # when the page goes to another process of Chrome, frameNavigated may be missing
            if p["loaderId"] == self.document and p["name"] in ("firstPaint", "firstContentfulPaint", "load"): self.painted = True
        elif method == "Page.frameStartedLoading" and main: self.loading = True
        elif method == "Page.frameStoppedLoading" and main: self.loading = self.leaving = False
        elif method == "Page.navigatedWithinDocument" and main: self.turned = True
        elif method == "Runtime.bindingCalled": self.stirred = True
        elif method == "Page.screencastFrame":
            self.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]})
            if p["metadata"].get("timestamp", self.taken) >= self.taken:      # the first one shows what our own picture does: that makes Chrome draw
                if self.preview not in (None, p["data"]): self.changed_at, self.changes_at, self.changed = self.changed_at if self.changed else time.monotonic(), time.monotonic(), True
                self.preview = p["data"]
        elif method == "Network.requestWillBeSent":
            self.asked.add(p["requestId"])
            if p.get("type") in WAITS_FOR: self.pictures.add(p["requestId"])
        elif method in ("Network.loadingFinished", "Network.loadingFailed"): self.pictures.discard(p["requestId"]); self.came += p["requestId"] in self.asked; self.fails(p)
        elif method == "Page.javascriptDialogOpening":
            self.send("Page.handleJavaScriptDialog", {"accept": p["type"] == "beforeunload"})      # "Leave this page?": yes, he asked for it. All else is answered with no
            if p["type"] != "beforeunload": self.says.append("The page says: " + p["message"])
        elif method == "Page.fileChooserOpened": self.says.append("Files can't be sent from here.")
        elif method == "Inspector.targetCrashed": self.closed = True

    def fails(self, p):
        if p["requestId"] != self.coming or "errorText" not in p: return
        self.why = p["errorText"]
        if p.get("canceled"): self.loading = self.leaving = False                                # no page follows: it was a download, or an answer without a page
    def arrived(self, document):
        if document == self.document: return
        self.document, self.way = document, None; self.documents.add(document); self.answered = True; self.pictures.clear(); self.marking, self.here.number, self.preview, self.fresh, self.painted, self.leaving, self.changed = None, None, None, True, False, False, False

    def progress(self):
        """How much of the page is here, in %: a little when it is asked for, more when it answers, then by all that it has asked for itself. It never goes back."""
        self.share = 100 if not self.loading else max(self.share if self.share < 100 else 0, 25 + 70 * self.came // max(1, len(self.asked)) if self.answered else 10); return self.share

    # ---- where it is ----
    def begins(self): self.begun += 1; self.loading, self.answered, self.asked, self.came, self.share = True, False, set(), 0, 0
    def open(self, address):
        self.begins()
        def then(m):
            if "error" in m: self.says.append("This is not an address that can be opened.")
            if "loaderId" not in m.get("result", {}): self.loading = self.leaving = False
        self.send("Page.navigate", {"url": address}, then)
    def history(self):
        """(address, title, the how manieth of them this is, the numbers of all pages of this tab from the first on)"""
        h = self.chrome.call("Page.getNavigationHistory", page=self.session, unless=lambda waited: self.closed); i, all = h["currentIndex"], h["entries"]
        return "" if all[i]["url"] == "about:blank" else all[i]["url"], all[i]["title"], i, [e["id"] for e in all]      # "": the start page, which the Kindle draws
    def goes_to(self, number): self.begins(); self.way = number, time.monotonic() + STUCK; self.send("Page.navigateToHistoryEntry", {"entryId": number})
    def stuck(self):
        """When to ask once more for a page of before, or NEVER. Now and then Chrome begins to go back (most often from a page that did not come) and does nothing; asked again, it goes at once."""
        return self.way[1] if self.way and self.leaving and not self.asked else math.inf
    def nudge(self): self.goes_to(self.way[0])
    def again(self): self.begins(); self.send("Page.reload")
    def stop(self): self.send("Page.stopLoading"); self.loading = self.leaving = False
    def close(self): self.chrome.send("Target.closeTarget", {"targetId": self.target}); self.closed = True

    # ---- how it looks ----
    def shape(self, w, h, scale):
        # Chrome keeps a scrolled window on whole dots of the scale that it was started with. So it only stands where those are whole dots of ours, too, on every `step`th;
        # else the same row would look different from another place. It is higher by as much, so that nothing he sees is missing.
        self.w, self.h, self.scale, self.step = w, h, scale, (fractions.Fraction(self.engine.scale).limit_denominator(100) / fractions.Fraction(scale).limit_denominator(100)).denominator
        uw, uh = units(w, h + self.step - 1, scale); self.high = round(uh * scale)
        self.send("Emulation.setDeviceMetricsOverride", {"width": uw, "height": uh, "deviceScaleFactor": scale, "mobile": False})
    def go(self, place, his=False):
        """The window to this place (None: it stays), or up to `step` rows above it. his: he is there now; else we only look, and the page does not notice."""
        s, d = self.js("go", None if place is None else place / self.scale, his, self.step / self.scale), lambda v: round(v * self.scale)
        self.gone, self.lane = s["gone"], s["box"]; self.same = self.same and s["still"]        # how far the page itself has scrolled, in its own units; has nothing in it changed since we asked for its parts?
        return Stand(d(s["place"]), d(s["way"]) + self.high, d(s["aside"]), s["lane"], s["box"] and tuple(map(d, s["box"])), s["shut"], None if s["itself"] is None else d(s["itself"]),
                     [(*map(d, o[:4]), o[4]) for o in s["others"]], [r.rstrip(":") for r in s["refused"]], s["writes"])
    def look(self, near, ahead=False):
        """What the window shows and where things lie in it: (rows, colours, parts), a little higher than the glass (see `shape`). near: (from, to), nothing beyond is needed.
        Asked at once: while Chrome packs the picture, we read the rest. ahead: the page has only scrolled, and Chrome need not list it all again when nothing has changed."""
        self.taken, self.preview, self.changed, what = time.time(), None, False, "Page.captureScreenshot"; n = self.chrome.ask(what, {"format": "png", "optimizeForSpeed": True}, self.session)
        try: parts = ahead and self.moved_on(near) or self.parts(near); return (*fast.colours(base64.b64decode(self.chrome.answer(n, what, unless=self.gone_on)["data"]), self.w), parts)
        finally: self.chrome.forget(n)
    def parts(self, near):
        """Letters, pictures and boxes, in dots of the window; and some more than is needed now, so that they still do when he goes on."""
        near = near[0] - 2 * self.h, near[1] + 2 * self.h
        self.known, self.same, pictures = None, True, set(self.pictures); k = self.scale / self.engine.scale; span = near[0] / k, near[1] / k      # Chrome tells all this in the scale that it was started with
        all = parts(self.chrome, self.session, near=span, scrolled=[v * self.engine.scale for v in self.gone], lane=self.lane and [v * self.engine.scale for v in self.lane])
        for session, frame in [(s, w.frame) for s, w in self.frames.items()]:
            try:
                n = self.call("DOM.getFrameOwner", {"frameId": frame})["backendNodeId"]
                if n not in all.frames: continue                    # it lies in another frame, or not in sight
                more = parts(self.chrome, session, all.frames[n], span)
            except No: continue                                     # it has just gone
            all.letters.extend(more.letters); all.pictures.extend((*p[:4], (frame, p[4]), p[5]) for p in more.pictures); all.boxes.update({(frame, i): b for i, b in more.boxes.items()})
        if k != 1:
            dots = lambda b: (b[0] * k, b[1] * k, b[2] * k, b[3] * k, *b[4:])
            all = Parts([dots(l) for l in all.letters], [dots(p) for p in all.pictures], {n: dots(b) for n, b in all.boxes.items()}, all.frames, {n: (x * k, y * k) for n, (x, y) in all.holders.items()})
        self.known = all, near, self.gone, pictures; return all
    def moved_on(self, near):
        """The parts as `parts` gave them last, where they lie now: the page has scrolled, and what the window holds is asked for. None: something may have changed."""
        if not self.known or not self.same: return None
        old, had, gone, pictures = self.known; dx, dy = ((a - b) * self.scale for a, b in zip(gone, self.gone))
        if pictures != self.pictures or near[0] < had[0] + dy or near[1] > had[1] + dy or len(old.holders) > HOLDERS: return None
        ways, asked = {None: (dx, dy)}, {n: self.chrome.ask("DOM.getBoxModel", {"backendNodeId": n}, self.session) for n in old.holders}
        try:
            for n, a in asked.items(): x, y = self.chrome.answer(a, "DOM.getBoxModel", unless=self.gone_on)["model"]["border"][:2]; ways[n] = x * self.scale - old.holders[n][0], y * self.scale - old.holders[n][1]
        except No: return None
        finally:
            for a in asked.values(): self.chrome.forget(a)
        def now(p): x, y = ways[p[-1]]; return (p[0] + x, p[1] + y, *p[2:])
        return Parts([now(l) for l in old.letters], [now(p) for p in old.pictures], {n: now(b) for n, b in old.boxes.items()}, old.frames, old.holders)
    def since(self):
        """Since `go`: 0 nothing, 1 the page has changed, 2 it has gone somewhere by itself."""
        return self.js("since")
    def watch(self, on):
        """From now on this is the page he sees, and `changed` tells when the window looks different. Chrome sends small pictures then. (For a page that lies under another it hardly paints.)"""
        if on: self.send("Page.bringToFront")
        if on != self.watching: self.watching = on; self.send(*(("Page.startScreencast", {"format": "png", "maxWidth": self.w // 4, "maxHeight": self.h // 4}) if on else ("Page.stopScreencast",)))

    def hides(self, number):
        """This element is not to be seen any more; its place stays."""
        thing = self.call("DOM.resolveNode", {"backendNodeId": number, "executionContextId": self.here.number})["object"]["objectId"]; self.call("Runtime.callFunctionOn", {"objectId": thing, "functionDeclaration": "function() { this.style.setProperty('visibility', 'hidden', 'important'); }"})

    # ---- the page as something to read ----
    def photograph(self, box=None):
        """What the window shows, as PNG, or a piece of it (x0, y0, x1, y1), as JPEG."""
        if not box: return base64.b64decode(self.call("Page.captureScreenshot", {"format": "png"})["data"])
        x0, y0, x1, y1 = (v / self.scale for v in box)                                     # (Chrome counts from the top of the page here)
        return base64.b64decode(self.call("Page.captureScreenshot", {"format": "jpeg", "quality": 80, "clip": {"x": x0 + self.gone[0], "y": y0 + self.gone[1], "width": x1 - x0, "height": y1 - y0, "scale": 1}})["data"])
    def readable(self): return self.js("readable")
    def article(self): return self.js("article")
    def picture(self, n):
        """Where picture n of the article lies in the window, in dots, or None."""
        box = self.js("picture", n); return box and self.dots(box, self.here)
    def text(self): return self.js("text")
    def on_glass(self): return self.js("on_glass")

    # ---- his fingers and keys ----
    def under(self, x, y):
        """Whose place this is: (our world there, x and y in it), all in the page's own units."""
        w = self.here; x /= self.scale; y /= self.scale
        while self.frames and (corner := w.js("other", x, y)):
            inner = self.inside(w)
            if not inner: break
            w, x, y = inner, x - corner[0], y - corner[1]
        return w, x, y
    def inside(self, w):
        """The world of the page of another site that w has just come upon, or None."""
        frame = w.call("DOM.describeNode", {"objectId": w.lent()})["node"].get("frameId"); inner = next((f for f in self.frames.values() if f.frame == frame), None)
        if inner: inner.outer = w
        return inner
    def dots(self, box, w):
        """A box (x0, y0, x1, y1) of w in dots of the window."""
        x, y = w.corner(); return round((box[0] + x) * self.scale), round((box[1] + y) * self.scale), round((box[2] + x) * self.scale), round((box[3] + y) * self.scale)
    def press(self, x, y):
        """What lies under his finger: (its box or None, x, y to tap, is it a field)."""
        w, a, b = self.under(x, y); box, p, q, field = w.js("press", a, b); dx, dy = x / self.scale - a, y / self.scale - b
        return box and self.dots(box, w), p + dx, q + dy, field
    def tap(self, x, y):
        """x, y as `press` gave them. A finger, not a mouse: nothing stays under a pointer afterwards while the window looks ahead."""
        self.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]}); self.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    def drag(self, x, y, dx, dy):
        """What lies under x, y goes on by so many dots; down and to the right is more."""
        self.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x / self.scale, "y": y / self.scale, "deltaX": dx / self.scale, "deltaY": dy / self.scale})
    def hold(self, x, y): self.marking, a, b = self.under(x, y); self.marking.js("hold", a, b)
    def hold_to(self, x, y):
        w, a, b = self.under(x, y)
        if w is self.marking: w.js("hold_to", a, b)
    def hold_off(self):
        if self.marking: self.marking.js("hold_off"); self.marking = None
    def marked(self):
        """The words he has marked: (their boxes, the address if it is a link), or None."""
        m = self.marking and self.marking.js("marked"); return m and ([self.dots(b, self.marking) for b in m["boxes"]], m["link"] or "")
    def words(self): return (self.marking or self.writing or self.here).js("words")
    def keep(self, x, y): self.js("keep", x / self.scale, y / self.scale)
    def found(self):
        """Where that lies now which lay under `keep`: (x, y), or None."""
        at = self.js("found"); return at and (round(at[0] * self.scale), round(at[1] * self.scale))
    def field(self):
        """The field that has the cursor, or None."""
        w = self.here; f = w.js("field")
        while f and "frame" in f:
            w = self.inside(w)
            if not w: return None
            f = w.js("field")
        if f and "asks" in f: w.takes_tree(); f = w.js("field")
        self.writing = f and w
        if not f: return None
        c = f["cursor"]; c = c and self.dots((c[0], c[1], c[0], c[1] + c[2]), w); return Field(f["kind"], self.dots(f["box"], w), c and (c[0], c[1], c[3] - c[1]), f["before"], f["after"], [self.dots(b, w) for b in f["boxes"]])
    def leave(self): (self.writing or self.here).js("leave")
    def type(self, text):
        """A single letter as from a keyboard: some pages wait for keys. All else at once."""
        if len(text) == 1: self.key(text)
        else: self.call("Input.insertText", {"text": text})
    def edits(self, *steps):
        """What Chrome's own editor can do, without any key that the page would take for something else."""
        if steps: self.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", "commands": steps}); self.call("Input.dispatchKeyEvent", {"type": "keyUp"})
    def replace(self, n, text): self.edits(*["moveBackwardAndModifySelection"] * n, *["deleteBackward"] * (n > 0 and not text)); text and self.call("Input.insertText", {"text": text})
    def move(self, dx, dy): self.edits(*["moveRight" if dx > 0 else "moveLeft"] * abs(dx), *["moveDown" if dy > 0 else "moveUp"] * abs(dy))
    def key(self, name):
        *held, last = name.split("+") if len(name) > 1 else [name]; mods = sum(HELD.get(h, 0) for h in held)
        key, code, text = KEYS.get(last) or (last.upper() if mods & 8 else last, ord(last.upper()) if last.isascii() and last.isalnum() else 0, "" if mods & 7 else last)      # (the number of "." is that of Delete)
        p = {"key": key, "code": key if len(key) > 1 else "Key" + key.upper() if key.isalpha() else "", "windowsVirtualKeyCode": code, "modifiers": mods}; edit = EDITS.get("+".join([h for h in held if h != "Shift"] + [last]))
        self.send("Input.dispatchKeyEvent", {"type": "keyDown" if text else "rawKeyDown", **p, **({"text": text} if text else {}), **({"commands": [edit + "AndModifySelection" * (mods >= 8 and "move" in edit)]} if edit else {})})
        self.call("Input.dispatchKeyEvent", {"type": "keyUp", **p})
