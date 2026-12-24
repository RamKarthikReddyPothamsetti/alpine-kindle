"""A video plays in its own page (contract: apps/SPEC-live.md). The page's player runs in our Chrome, with its sound. live.js, inside the page, gives its
pictures; film.c makes dots of them; the Kindle shows them at their place on the page. The sound waits in the page until its picture is seen there.

Four threads: Chrome's (event(): it only notes down), the engine (think(): it decides), film.c's two ends, and the sender to the app."""
import atomic, base64, collections, json, os, socket, statistics, struct, threading, time
import video
from video import message

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 18083
LINE = 1000                        # bytes in a line from the app
RATE, FIELDS = 21, 4               # fields a second, and into how many the dots are dealt out (his pick of 20 Dec 2026: "smoother is the way"), when the app does not say
BEAT = 0.5                         # seconds between two clock messages
LAG, OWN, MOST = 250, 150, 600     # ms from a picture in Chrome to the same one on the Kindle: at first; at first where the sound cannot wait; at most
SPARE = {"late": (70, 120, 10), "own": (25, 60, 3)}   # ms that a field should be there before its turn; the shortest lag; seconds of too much time before the lag gets shorter
SLOWER, OLD = (14, 10, 7), 700     # fields a second over a line that cannot carry more: fields that are so old (ms) when they come say so
PACE = 0.05                        # the lag changes by so much of the time (live.js: late())
SETTLE = 0.25                      # seconds that a video must have stood still on the page
LOST = 4.0                         # seconds without the app, then the video is paused
BACK = 30.0                        # it comes back within so many seconds: the video goes on
STILL = 2.0                        # seconds that a video may wait for the net before the page itself is shown
NONE = (0, 0, 0, 0)
SAY = {"foreign": "This video can only be played in the Video app.", "protected": "This video is protected."}

BINDING = "alpineToMac"
with open(os.path.join(HERE, "live.js")) as f: JS = f.read()
# In the page's own world: a sound that is in no page (new Audio(...).play()) tells nobody that it plays.
QUIET = "(() => { const p = HTMLMediaElement.prototype, play = p.play; p.play = function () { if (this.tagName === 'AUDIO' && !this.isConnected) this.muted = true; return play.call(this); }; })();"
# For every session of a page (browser.Page.setup), before its first page. Chrome itself: FLAGS, and no --mute-audio.
PAPER = 1   # film.c looks at each picture by itself: what is drawn on black comes as black ink on white, also when only half of it is; real scenes stay as filmed (his, 21 Dec 2026)
SETUP = [("Runtime.enable", {}), ("Runtime.addBinding", {"name": BINDING, "executionContextName": "alpine"}), ("Page.addScriptToEvaluateOnNewDocument", {"source": JS, "worldName": "alpine"}),
         ("Page.addScriptToEvaluateOnNewDocument", {"source": QUIET})]
FLAGS = ("--autoplay-policy=no-user-gesture-required",)   # the player begins by itself with its sound, as he is used to; all others are silent (live.js)
SHARP = "(p => { p?.setPlaybackQualityRange?.('hd720', 'hd720'); p?.setPlaybackQuality?.('hd720'); })(document.querySelector('#movie_player, .html5-video-player'))"   # YouTube: for a small player it would take 360p


def film_args(w, h, fields, rate, x, y, dot, paper, dark):
    """All that film.c is told, here and nowhere else: the size, the fields, and how it looks."""
    return [w, h, fields, rate * 100, x, y, dot, "blue", 100, 8 if fields == 4 else 16, paper, int(dark)]


def lie(page): return bool(getattr(page, "lies", False))                             # the app's whole view lies on its side
def dark(page): return bool(getattr(page, "dark", False))                            # the app shows its pages in dark mode
def across(page): return lie(page) or bool(getattr(page, "side", False))             # the glass shows the page on its side: a film's pictures go there as they lie there

class Clock:
    """Where the film is in Chrome, in ms, from what the last pictures said of themselves: the middle one of them is right, single ones can be a frame off.
    Three in a row that say something else are right, too: a player that has just begun, or whose sound has come, stumbles."""
    def __init__(self): self.seen = collections.deque(maxlen=15)
    def add(self, wall, ms):                               # both in ms
        self.seen.append(ms - wall); last = list(self.seen)[-3:]; now = statistics.median(self.seen)
        if min(last) > now + 25 or max(last) < now - 25: self.seen = collections.deque(last, 15)
    def at(self, now): return statistics.median(self.seen) + now * 1000 if self.seen else None


class Lag:
    """How late the Kindle is. It changes slowly, in the page's sound and here in the same way, so that sound and picture stay together."""
    def __init__(self): self.a = self.b = LAG; self.t = 0.0
    def now(self):
        way, gone = self.b - self.a, (time.monotonic() - self.t) * 1000 * PACE
        return self.b if gone >= abs(way) else self.a + (gone if way > 0 else -gone)
    def moves(self): return self.now() != self.b
    def to(self, ms, at_once=False): self.a, self.b, self.t = ms if at_once else self.now(), ms, time.monotonic()


class Film:
    """film.c at work on one video in one place. Only the newest picture waits for it: what comes too fast is left out, never late.
    The film's time is cut into turns, `rate` a second; each turn has a field. A video with fewer pictures than that gives some of them several turns, so that all its dots come."""
    def __init__(self, key, gen, box, rate, fields, pace, done, dark=False):
        self.dark = dark                                   # what is drawn on a dark ground stays white on black: the page around it is dark, too
        self.key, self.gen, self.box, self.rate, self.fields, self.pace, self.done = key, gen, box, rate, fields, max(0.05, float(pace or 0)), done
        x, y, w, h, dot = box
        self.size, self.clock, self.cond = w * h // 8 // fields, Clock(), threading.Condition()
        self.cut = None                                    # where it lies in a photograph of the page; None: the page reads its pictures itself
        self.next, self.shut, self.off, self.zero, self.last = None, False, False, None, 0   # shut: he jumps, what comes is neither here nor there; last: the time of the last field
        self.times = collections.deque()
        self.born, self.first, self.waits, self.stands = time.monotonic(), None, None, False   # waits: since when the player waits for the net; stands: the app's clock stands
        self.p = video.start([video.film_tool(), *map(str, film_args(w, h, fields, rate, x, y, dot, PAPER, dark))], stdin=video.subprocess.PIPE, stderr=video.subprocess.PIPE)
        self.grey, self.light = w * h, None                # light: the shade of the dark ground that is shown as white paper; False: it is shown as filmed (film.c says it)
        for work in (self.feed, self.read, self.judged): threading.Thread(target=work, daemon=True).start()

    def put(self, text):   # in Chrome's thread: half a megabyte of text, looked at later
        with self.cond:
            if not self.shut: self.next = text; self.cond.notify()

    def close(self):   # he jumps
        with self.cond: self.shut, self.next = True, None

    def feed(self):
        turn, grey, again = None, None, 0                  # the last turn that has its picture; again: so many more turns may have the same
        try:
            while True:
                with self.cond:
                    if not self.next and not self.off: self.cond.wait(0.15 if again and not self.shut else None)
                    if self.off: return
                    text, self.next = self.next, None
                    if not text and (self.shut or not again): continue
                if not text:                               # nothing new comes: the last picture gets the fields that it lacks
                    at = self.clock.at(time.time())   # None: beat() has just forgotten it, for the player goes on after a wait
                    turn, again = turn + 1 if at is None else max(turn + 1, int(at * self.rate // 1000)), again - 1
                    self.work(turn, grey); continue
                _, _, at, gap, wall, data = text.split(" ", 5)
                at, gap = int(at) / 1000 / self.pace, int(gap) / 1000 / self.pace   # ms
                if self.zero is None: self.zero = at // 2**30 * 2**30   # a stream that has run for weeks; the line has 32 bits
                at -= self.zero; self.clock.add(float(wall), at)
                new = base64.b64decode(data)
                if len(new) != self.grey: continue
                k = max(0, int((at + min(gap, 1000 / self.rate) / 2) * self.rate / 1000))
                grey, again = new, self.fields
                if turn is not None and k <= turn: continue   # its turn is given away: the next one's comes, and if there is none, this one gets it
                turn, again = k, again - 1; self.work(turn, grey)
                while again and turn + 1 < int((at + gap + 500 / self.rate) * self.rate / 1000): turn, again = turn + 1, again - 1; self.work(turn, grey)   # before the next one comes
        except (OSError, ValueError): pass

    def work(self, turn, grey): self.times.append(turn); self.p.stdin.write(grey); self.p.stdin.flush()

    def read(self):
        out, n, first = self.p.stdout, 0, 0
        try:
            out.read(20)
            while True:
                b = out.read(self.size)
                if not b or len(b) < self.size: break
                # The first picture fills all the fields at once; the next ones, which would have had their turns, give none (film.c).
                if n < self.fields: turn = self.times[0] + n
                else:
                    if n == self.fields:
                        for _ in range(n): self.times.popleft()
                    turn = self.times.popleft()
                self.last = round(turn * 1000 / self.rate)
                if not self.off and not self.shut: self.done(self, n % self.fields, self.last, b)
                n += 1
        except (OSError, ValueError, IndexError): pass

    def judged(self):
        try:
            for line in self.p.stderr:
                if line.startswith(b"light "): self.light = int(line[6:]) if line[6:7] != b"-" else False
        except (OSError, ValueError): pass

    def stop(self):
        with self.cond: self.off = True; self.cond.notify()
        video.kill(self.p)
        for f in (self.p.stdin, self.p.stdout):
            try: f.close()
            except OSError: pass


class App:
    """The Web app's second line. A thread sends: first what is said, then the newest fields; nobody waits for a slow Kindle."""
    def __init__(self, conn):
        self.conn, self.cond, self.said, self.pics, self.closed = conn, threading.Condition(), collections.deque(), collections.deque(), False
        self.view, self.heard, self.left = None, time.monotonic(), 0
        if conn.family != socket.AF_UNIX: conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 32768)   # little on the way: a clock message must not be old when it comes
        threading.Thread(target=self.sender, daemon=True).start()

    def say(self, *what):   # bytes, or a function that makes them at the last moment
        with self.cond: self.said += what; self.cond.notify()
    def show(self, data, fields):
        with self.cond:
            if len(self.pics) >= 2 * fields: self.left += 1; [self.pics.popleft() for _ in range(fields)]   # all the fields of a round go together, so that their order stays
            self.pics.append(data); self.cond.notify()
    def forget(self):
        with self.cond: self.pics.clear()

    def sender(self):
        try:
            while True:
                with self.cond:
                    while not (self.closed or self.said or self.pics): self.cond.wait()
                    if self.closed: return
                    out = (self.said or self.pics).popleft()
                if callable(out): out = out()
                if out: self.conn.sendall(out)
        except OSError: self.close()

    def close(self):
        with self.cond: self.closed = True; self.cond.notify()
        try: self.conn.shutdown(socket.SHUT_RDWR)
        except OSError: pass


LINES = {"play": r"play", "pause": r"pause", "view": r"view (\d{1,4}) (\d{1,4}) (\d{1,4}) (\d{1,4}) ([01]) ([12])(?: (\d{1,2}))?(?: ([124]))?", "state": r"state (\d{1,9}) (\d{1,9}) (-?\d{1,9})"}
LINES = {k: video.re.compile(v) for k, v in LINES.items()}
def understand(line):
    word = line.split(" ", 1)[0]
    m = LINES[word].fullmatch(line) if word in LINES else None
    return (word, [int(n) if n else 0 for n in m.groups()]) if m else None


class Live:
    """tell(box): what Web's own line says as `live X Y W H` (view dots; NONE: nothing moves). say(text): one plain sentence for him.
    The service calls open(page) with each new Chrome, here(True or False) when a Web app that can show this comes or goes; Chrome's thread calls event(m)."""
    SETUP, page, cast = SETUP, None, None
    def __init__(self, folder, tell=lambda box: None, say=lambda text: None, log=print, info=None):
        self.counted = None
        self.sock, self.tell, self.say, self.log = os.path.join(folder, "live.sock"), tell, say, log
        self.info = info or (lambda what, text: None)
        self.eye_out, self.speed_out, self.controls_out = NONE, 100, 0   # what the Kindle was told last
        self.cond, self.inbox, self.ending, self.news = threading.Condition(), collections.deque(), False, False
        self.page, self.app, self.web = None, None, False
        self.clear()
        self.box, self.gen, self.lag, self.film, self.shown = NONE, 0, Lag(), None, None   # shown: the last film, also when it has stopped
        self.alone, self.paused = None, None               # since when no app takes the pictures; (when, for which app, which frame) we have paused the video for that
        self.lags, self.most = {"late": LAG, "own": OWN}, 99   # the lag that was found to be right, by where the sound is (live.js); fields a second that the line can carry
        self.told, self.margins, self.old = 0, collections.deque(), 0   # the last clock message; (time, how early the fields were) of the last seconds; so often they were much too old

    def clear(self):
        self.eyes, self.holds, self.up, self.worlds = {}, {}, {}, {}   # by (session, context): the video of each frame, the frames in it, what it lies in, and which frame it is
        self.eye, self.was, self.since, self.asked = None, None, 0, {}   # eye: the key of the one he watches; where it was, and since when; asked: when for 720p, and for the way out of a frame
        self.cast = None                                   # [the tab, our second line to it] while a film is photographed (look_on)
        self.video, self.waits, self.words, self.worded = None, None, {}, None   # which one it is; if its pictures were boards, and how it is shown; since when it waits for the net

    # ---- connections ----
    def start(self):
        video.subprocess.run([video.film_tool()], stdin=video.subprocess.DEVNULL, stdout=video.subprocess.DEVNULL)   # the Mac looks at a new program for 0.3 s: now, not when he waits
        try: os.unlink(self.sock)
        except FileNotFoundError: pass
        self.ear = socket.socket(socket.AF_UNIX)
        self.ear.bind(self.sock); os.chmod(self.sock, 0o600)
        self.ear.listen(8)
        threading.Thread(target=self.listen, daemon=True).start()
        self.engine = threading.Thread(target=self.run, daemon=True); self.engine.start()

    def stop(self):
        with self.cond: self.ending = True; self.cond.notify()
        self.engine.join(10)
        try: self.ear.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.ear.close()
        if self.app: self.app.close()
        try: os.unlink(self.sock)
        except FileNotFoundError: pass

    def listen(self):
        while True:
            try: conn, _ = self.ear.accept()
            except OSError: return
            threading.Thread(target=self.talk, args=(conn,), daemon=True).start()

    def talk(self, conn):
        app, buf = None, b""
        try:
            conn.settimeout(10)                            # only for the first line
            while True:
                more = conn.recv(65536)
                if not more: return
                *lines, buf = (buf + more).split(b"\n")
                if len(buf) >= LINE: return
                for raw in lines:
                    if len(raw) >= LINE: return
                    line = raw.decode("utf-8")
                    if app:
                        app.heard = time.monotonic(); got = understand(line)
                        if got: self.put(app, *got)
                        continue
                    if line != "live 1": return
                    conn.settimeout(None)
                    app = App(conn); self.put(app, "hello", ())
        except (OSError, UnicodeDecodeError): pass
        finally:
            if app: app.close(); self.put(app, "bye", ())
            conn.close()

    def put(self, *what):
        with self.cond: self.inbox.append(what); self.news = True; self.cond.notify()
    def wake(self):
        with self.cond: self.news = True; self.cond.notify()

    # ---- what the service says ----
    def open(self, page):   # None: Chrome is gone
        if page: page.film_light = self.light
        self.put(None, "page", (page,))
    def light(self):
        """How the film he watches is shown (Film.light); None: it has not played yet."""
        film = self.shown
        return film.light if film and film.key == self.eye else None
    def here(self, yes): self.put(None, "web", (yes,))

    # ---- what the page says (Chrome's thread: note it down, ask nothing) ----
    def event(self, m):
        """True: it was ours. Runs on Chrome's thread: one odd message must not end it."""
        try:
            method, p, s = m.get("method"), m.get("params") or {}, m.get("sessionId")
            if self.page and method == "Target.attachedToTarget" and p["targetInfo"]["targetId"] == getattr(self.page, "target", None): self.looks(p["sessionId"]); return True   # the tab has its own line already: this one is ours
            if self.cast and s and s == self.cast[1]:
                if method == "Page.screencastFrame":
                    self.page.chrome.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}, s, then=lambda m: None)
                    self.put(None, "photo", (p["data"], p["metadata"]["timestamp"] * 1000))
                return True
            if method == "Runtime.executionContextCreated":
                ctx = p.get("context") or {}
                if ctx.get("name") == "alpine":
                    self.put(None, "world", ((s, ctx.get("id")), (ctx.get("auxData") or {}).get("frameId")))
            elif method == "Runtime.executionContextDestroyed": self.put(None, "left", (s, p.get("executionContextId")))
            elif method == "Runtime.executionContextsCleared": self.put(None, "left", (s, None))
            elif method == "Target.detachedFromTarget": self.put(None, "left", (p.get("sessionId"), None))
            if method != "Runtime.bindingCalled" or p.get("name") != BINDING: return False
            key, text, film = (s, p.get("executionContextId")), p.get("payload"), self.film
            if not isinstance(text, str): return False
            if text.startswith("P "):
                if film and film.key == key: film.put(text)
                return True
            try: o = json.loads(text)
            except ValueError: return False
            if not isinstance(o, dict): return False
            if film and film.key == key and o.get("s") == "seek": film.close()
            self.put(key, "said", (o,))
            return True
        except Exception as e:
            self.log("live: event: %s" % type(e).__name__)
            return False

    def ask(self, what, key=None):
        """Tells the page's half to do something. No answer is waited for."""
        key = key or self.eye
        if key and self.page:
            try: self.page.chrome.send("Runtime.evaluate", {"expression": "globalThis.alpineLive?." + what, "contextId": key[1]}, key[0], then=lambda m: None)
            except Exception as e: self.log("live: %s" % type(e).__name__)   # Chrome is dead: the service finds out

    def jump(self, s): self.ask("jump(%d)" % s)
    def toggle(self): self.ask("toggle()")
    def speed(self, n): self.ask("speed(%d)" % n)
    def controls(self): self.ask("controls()")

    def announce(self, what, value):
        """Tells the service one of the film's own lines when it changed (eye, speed, controls)."""
        name = what + "_out"
        if value == getattr(self, name, None): return
        setattr(self, name, value)
        info = getattr(self, "info", None)
        if info: info(what, "%d %d %d %d" % tuple(value) if what == "eye" else str(value))

    def playing(self):
        e = self.eyes.get(self.eye)
        return bool(self.eye and self.page and e and self.runs(e))

    def full(self):
        """Ask the film that plays to go full screen (live.js full()); Chrome needs a user gesture for it."""
        if not self.playing(): return False
        try: self.page.chrome.send("Runtime.evaluate", {"expression": "alpineLive.full()", "contextId": self.eye[1], "userGesture": True}, self.eye[0], then=lambda m: None)
        except Exception as e: self.log("live: %s" % type(e).__name__)
        return True

    # ---- the engine ----
    def run(self):
        while True:
            with self.cond:
                if not self.news and not self.ending: self.cond.wait(0.05 if self.film or self.box != NONE or self.runs(self.eyes.get(self.eye)) else 1)
                if self.ending: break
                jobs, self.inbox, self.news = list(self.inbox), collections.deque(), False
            for step, *what in [(self.do, *job) for job in jobs] + [(self.think,)]:
                try: step(*what)
                except Exception as e: self.log("live: %s: %s" % (type(e).__name__, str(e)[:200])); time.sleep(0.2)   # one video may fail, the service never, nor what else was said
        self.end()

    def do(self, who, word, parts):
        if word == "said": return self.said(who, parts[0])
        if word == "page": self.end(); self.clear(); self.page = parts[0]; return
        if word == "left":
            for store in (self.eyes, self.holds, self.up, self.worlds):
                for k in [k for k in store if k[0] == parts[0] and parts[1] in (None, k[1])]: del store[k]
            if self.eye and self.eye not in self.eyes: self.eye = None
            return
        if word == "world": self.worlds[parts[0]] = parts[1]; return
        if word == "photo":
            film = self.film
            if film and film.cut: self.ask("photo(%s, %s, %.1f)" % (json.dumps(parts[0]), ", ".join(map(str, film.cut)), parts[1]), film.key)
            return
        if word == "web":
            self.web = parts[0]
            if not self.web: self.hold(); self.box = NONE   # a replacement needs its own box even on the same page
            return
        if word == "hello":
            old, self.app, self.most = self.app, who, 99
            self.hold()
            if old: old.close()
            self.log("live app: connected"); return
        if who is not self.app: return                     # what a replaced app still wanted
        if word == "bye": self.hold(); self.app = None; self.log("live app: gone")
        elif word == "view": who.view = parts if parts[2] else None; self.hold()   # sizes of 0: a finger has the page
        elif word == "pause" and self.runs(self.eyes.get(self.eye)): self.rest_for(who)   # something of the Kindle's own lies over the page
        elif word == "play": self.go_on()
        elif word == "state": self.count(*parts[:2]); self.adapt(*parts)

    def count(self, shown, left):
        """One line in the log for each half minute of film: what really got onto the glass."""
        now, a = time.monotonic(), self.counted
        if a and shown >= a[1] and now - a[0] < 30: return
        if a and shown > a[1] and now - a[0] < 40: self.log("live: %.1f a second on the glass, %d left out" % ((shown - a[1]) / (now - a[0]), left - a[2]))
        self.counted = now, shown, left

    def said(self, key, o):
        if "gone" in o:
            self.eyes.pop(key, None); self.holds.pop(key, None)
            if key == self.eye: self.hold(); self.eye = None; self.was = None
            return
        if "frames" in o: self.holds[key] = o; return
        if "no" in o:
            e = self.eyes.get(key)
            if e and key == self.eye and o["no"] == "foreign" and not e.get("far"): e["far"] = True; self.hold(); self.log("live: its pictures are another site's: photographs"); return
            if e and key == self.eye: e["no"] = True; self.say(SAY[o["no"]]); self.log("live: no pictures: %s" % o["no"]); self.ask("pause()", key)
            return
        old = self.eyes.get(key)
        if old and old.get("no") and old["id"] == o["id"] and o["s"] != "pause": o["no"] = True   # until he tries again
        if old and old.get("far") and old["id"] == o["id"]: o["far"] = True
        self.eyes[key] = o
        if self.eye is None or self.eye not in self.eyes or (key != self.eye and o["s"] == "play" and (o["his"] or self.eyes[self.eye]["s"] in ("pause", "end"))):   # the newest one he touched; else the first
            if self.eye and self.eye in self.eyes: self.ask("drop()")
            self.eye, self.was = key, None
        elif key != self.eye and o["s"] == "play": self.ask("drop()", key)
        if key != self.eye: return
        if old and old["s"] == "pause" and o["s"] != "pause": self.paused = None   # he has started it himself: from now on it is his
        if o["sound"] != (old or {}).get("sound"): self.lag.to(self.lags[o["sound"]], at_once=True); self.ask("late(%d, true)" % self.lag.b); self.margins.clear()
        if self.video and self.video[:2] != (key, o["id"]): self.hold()
        if (key, o["id"], o["ms"]) != self.video: self.video, self.most = (key, o["id"], o["ms"]), 99

    # ---- where it is in the view ----
    def seen(self, e, strip=0):
        """The part a of the film that is on the screen (in the top frame's view), that view v, and its rectangle x y w h there; None when nothing of it is."""
        (x, y, w, h), key = e["r"], self.eye
        if w <= 0 or h <= 0 or not e["film"][0]: return None   # it does not know its film yet
        a = [x, y + e["over"][0], x + w, y + h - max(e["over"][1], strip)]   # what is seen of it: [left, top, right, bottom]
        while True:
            v = self.holds[key]["view"] if key != self.eye else e["view"]
            a = [max(a[0], v[0]), max(a[1], v[1]), min(a[2], v[0] + v[2]), min(a[3], v[1] + v[3])]
            if a[2] <= a[0] or a[3] <= a[1]: return None   # also a frame without width, which has no scale
            if key not in self.up: break
            name, outer = "%s %s" % key, self.up[key]
            if outer not in self.holds or name not in self.holds[outer]["frames"]: return None
            fx, fy, fw, fh = self.holds[outer]["frames"][name]; k, key = fw / v[2], outer
            x, y, w, h = fx + x * k, fy + y * k, w * k, h * k
            a = [max(fx, fx + a[0] * k), max(fy, fy + a[1] * k), min(fx + fw, fx + a[2] * k), min(fy + fh, fy + a[3] * k)]
        return a, v, x, y, w, h

    def glass(self, a, v):
        """A visible rectangle a in the top frame's view, as glass dots (same steps as the live box)."""
        k = self.page.zoom * v[4]; l, t, r, b = ((a[0] - v[0]) * k, (a[1] - v[1]) * k, (a[2] - v[0]) * k, (a[3] - v[1]) * k)
        lies = lie(self.page); wide, high = (self.page.h, self.page.w) if lies else (self.page.w, self.page.h)
        if across(self.page): l, t, r, b = wide - b, l, wide - t, r   # page -> glass
        step = 8 if lies else 2                            # the app draws its page in whole bytes: on a page that lies, those run along the glass's rows
        X, Y = int(l + .5) // 8 * 8, int(t + .5) // 8 * 8 if lies else int(t + .5)
        W, H = min(int(r - X + 15.5) // 16 * 16, (wide - X) // 16 * 16), min(int(b - Y + step - .5) // step * step, (high - Y) // step * step)
        return (Y, wide - X - W, H, W, b - t, r - l) if lies else (X, Y, W, H, r - l, b - t)   # an app whose view lies on its side counts in that view

    def place(self, e):
        """(box in view dots, part of the film that it shows, in shares), or None: less than half of it is on the screen, or it is tiny. The box fits the steps of the line (8, 16, 2):
        it may reach a few dots over the video's edge, never less far."""
        got = self.seen(e, e.get("strip") or 0)   # our own controls lie over its lower edge: it goes on above them
        if not got: return None
        a, v, x, y, w, h = got
        if (a[2] - a[0]) * (a[3] - a[1]) < w * h / 2: return None
        px, py, pw, ph = e["part"]
        part = [round(n, 3) for n in (px + (a[0] - x) / w * pw, py + (a[1] - y) / h * ph, (a[2] - a[0]) / w * pw, (a[3] - a[1]) / h * ph)]
        X, Y, W, H, _, _ = self.glass(a, v)
        return ((X, Y, W, H), part) if W >= 96 and H >= 64 else None

    def eye_box(self, e):
        """Where the film he watches stands on the glass: playing or paused, also when place() would refuse it for playing; NONE for a Short or under 200 x 120 dots."""
        if not e or getattr(self.page, "short", False) or e.get("short"): return NONE
        got = self.seen(e)
        if not got: return NONE
        a, v, _, _, _, _ = got
        X, Y, W, H, rw, rh = self.glass(a, v)
        return (X, Y, W, H) if rw >= 200 and rh >= 120 and W >= 200 and H >= 120 else NONE

    def hang(self, key):
        """A video in a frame: finds the element of the page around it that holds the frame, and lets that page tell where it is; and so on to the top."""
        c = self.page.chrome
        def parents(t):
            yield t["frame"]["id"], t["frame"].get("parentId")
            for k in t.get("childFrames", ()): yield from parents(k)
        way = {}                                           # known only when all of it is: half of it would put the film at a wrong place for good
        while key not in self.up:
            frame = self.worlds.get(key); outer = frame and dict(parents(c.call("Page.getFrameTree", {}, key[0], 2)["frameTree"])).get(frame)
            if not outer: self.up.update(way); return key != self.eye   # the top
            up = next((k for k, f in self.worlds.items() if f == outer), None)   # it may be in another process
            if not up: return False
            node = c.call("DOM.getFrameOwner", {"frameId": frame}, up[0], 2)["backendNodeId"]
            item = c.call("DOM.resolveNode", {"backendNodeId": node, "executionContextId": up[1]}, up[0], 2)["object"]["objectId"]
            c.call("Runtime.callFunctionOn", {"objectId": item, "functionDeclaration": "function (n) { alpineLive.follow.call(this, n); }", "arguments": [{"value": "%s %s" % key}]}, up[0], 2)
            way[key] = up; key = up
        self.up.update(way); return True

    # ---- what is to be seen now ----
    def runs(self, e): return bool(e) and e["s"] in ("play", "wait", "seek") and not e.get("no")

    def think(self):
        now, e, app = time.monotonic(), self.eyes.get(self.eye), self.app
        if app and self.film and now - app.heard > 6: app.close(); return   # asleep, or out of the Wi-Fi: nobody tells its end
        runs = self.runs(e)
        if e and not e["top"] and self.eye not in self.up and now - self.asked.get(self.eye, 0) > 1:
            self.asked[self.eye] = now
            if not self.hang(self.eye): self.log("live: no way from the frame to its page")
        at = self.place(e) if e and (e["top"] or self.eye in self.up) else None
        if at != self.was: self.was, self.since = at, now if self.was else 0   # it moves: not before it stands still; where it is seen first, at once
        self.waits = (self.waits or now) if runs and e["s"] != "play" else None   # also a jump to where nothing has come yet
        ctrls = bool(e and e.get("controls"))
        eye = self.eye_box(e) if e and (e["top"] or self.eye in self.up) else NONE
        self.announce("eye", eye)
        pace = e.get("pace") if e else 1
        self.announce("speed", int(round(pace * 100)) if pace and pace > 0 else 100)
        self.announce("controls", 1 if ctrls else 0)
        shown = runs and self.web and at and not e["cover"] and e["over"][2] < .3 and not (self.waits and now - self.waits > STILL) and (now - self.since >= SETTLE or at[0] == self.box)
        box = at[0] if shown else NONE
        if box != self.box:
            self.hold(); self.box = box
            if app: app.view = None                        # it belongs to the box before
            self.tell(box); self.log("live: %s" % ("%d %d %d %d" % box if shown else "nothing moves"))
        # Never a sound without its picture: without an app the video waits for him.
        lonely = runs and (not self.web or (shown and not (app and app.view)))
        self.alone = (self.alone or now) if lonely else None
        if lonely and now - self.alone > (LOST if self.web else 0): self.rest_for(app); self.log("live: no app, the video waits"); return
        if self.paused and self.web and app and app is not self.paused[1]: self.go_on()
        if runs and self.web: self.sharpen(e, now)
        if runs and e.get("tube"): self.speak(e["tube"])
        if not shown or not app or not app.view: return
        film = self.film
        side = across(self.page)
        if film and (film.shut and e["s"] == "play" or film.pace != max(.05, float(e.get("pace") or 0)) or film.part != at[1] or getattr(film, "side", False) != side or film.dark != dark(self.page)): self.hold(); film = None
        if film: self.beat(e, film, now)
        elif e["s"] != "seek" and app.view[2:4] == ([box[3], box[2]] if lie(self.page) else [box[2], box[3]]): self.begin(e, at[1])   # the app's film half says its place on the glass

    def apart(self):
        """May the page go to another place for one picture while the film plays? Its pictures come out of the video itself; only photographs of the page need it to stay."""
        film = self.film
        return not (film and film.cut)
    def rest_for(self, app): self.ask("pause()"); self.alone, self.paused = None, (time.monotonic(), app, self.eye)
    def go_on(self):   # only a video that we have stopped ourselves, and not after a long time
        if self.paused and self.eye == self.paused[2] and time.monotonic() - self.paused[0] < BACK: self.ask("play()")
        self.paused = None

    def begin(self, e, part):
        X, Y, W, H, _, dot, rate, fields = self.app.view
        rate, fields, w, h = max(4, min(rate or RATE, self.most, 30)), fields or FIELDS, W // dot // 16 * 16, H // dot // 2 * 2
        if w < 16 or h < 2: return
        pace = max(0.05, float(e.get("pace") or 0))
        side = across(self.page)
        self.gen = (self.gen + 1) % 256
        self.film = Film(self.eye, self.gen, (X, Y, w, h, dot), rate, fields, pace, self.done, dark(self.page)); self.film.part = part; self.film.side = side; self.shown = self.film
        far = bool(e.get("far")); self.film.cut = self.cut(e) if far else None; self.look_on(far)
        self.app.forget()
        self.app.say(message(b"M", struct.pack("<BBBBHHHHHHI", self.gen, fields, dot, 0, X, Y, w, h, rate * 100, PAPER, min(2**31 - 1, round(e["ms"] / pace)))))
        self.ask("take(%d, %d, %s, %r, %s%s)" % (w, h, json.dumps(part), rate / pace, "true" if side else "false", ", true" if far else ""))
        self.told = 0

    # ---- a film whose pictures the page may not read: Chrome's own stream of what the page looks like, on a second line, so that the previews of the first (browser.py) stay as they are ----
    def look_on(self, on):
        c, cast = self.page.chrome if self.page else None, self.cast
        if on == bool(cast) or not c: return
        self.cast = [self.page.target, None] if on else None
        try:
            if on: c.send("Target.attachToTarget", {"targetId": self.page.target, "flatten": True}, None, then=lambda m: None)   # its answer: looks()
            elif cast[1]: c.send("Target.detachFromTarget", {"sessionId": cast[1]}, None, then=lambda m: None)
        except Exception as e: self.log("live: %s" % type(e).__name__)

    def looks(self, line):   # in Chrome's thread
        c = self.page.chrome
        if not self.cast or self.cast[1]: c.send("Target.detachFromTarget", {"sessionId": line}, None, then=lambda m: None); return
        self.cast[1] = line
        for what, how in (("Page.enable", {}), ("Page.startScreencast", {"format": "jpeg", "quality": 80, "everyNthFrame": 1})): c.send(what, how, line, then=lambda m: None)

    def cut(self, e):
        """Where what is seen of the film lies in a picture of the page: x, y, w, h in its dots."""
        a, v = self.seen(e, e.get("strip") or 0)[:2]; k = self.page.zoom * v[4]
        return [round(n) for n in ((a[0] - v[0]) * k, (a[1] - v[1]) * k, (a[2] - a[0]) * k, (a[3] - a[1]) * k)]

    def hold(self):
        """No more pictures for now; the page and its sound go on."""
        film, self.film = self.film, None
        if film:
            self.ask("stop()", film.key); film.stop(); self.look_on(False)
            if self.app: self.app.forget()

    def end(self):
        if self.eye and self.eyes.get(self.eye, {}).get("s") == "play": self.ask("pause()")
        self.hold()
        if self.box != NONE: self.box = NONE; self.tell(NONE)

    def done(self, film, field, ms, dots):   # in film's thread: one field is ready
        app = self.app
        if film is not self.film or not app: return
        if not film.first: film.first = time.monotonic(); self.log("live: the first picture %.0f ms after the view was known" % ((film.first - film.born) * 1000)); self.wake()
        app.show(message(b"F", struct.pack("<BBHI", film.gen, field, 0, ms) + dots), film.fields)   # the third number: how the dots are packed, 0 = not at all

    # ---- the clock ----
    def beat(self, e, film, now):
        if not film.first: return
        lag = self.lag.now() / 1000
        if e["s"] != "play":                               # it waits for the net: what is under way is still seen and heard, then both stand
            film.waits = film.waits or now
            if not film.stands and now - film.waits >= lag: film.stands = True; self.app.say(message(b"C", struct.pack("<BBHI", film.gen, 1, 0, film.last)))
            return
        if film.waits: film.waits = None; film.clock.seen.clear(); film.stands = True
        if film.stands:
            if not film.clock.seen: return
            film.stands, self.told = False, 0
        if now - self.told >= (BEAT if now - film.first > 2 else .1): self.told = now; self.app.say(lambda: self.clock(film))

    def clock(self, film):
        at = film.clock.at(time.time())
        return None if at is None or film is not self.film else message(b"C", struct.pack("<BBHI", film.gen, 0, 0, max(0, min(2**31 - 1, round(at - self.lag.now())))))

    def adapt(self, shown, left_out, early):
        """The app tells how early the pictures were (the worst since it spoke last). Too late: the sound has to wait longer. Always much too early: less long."""
        now, film = time.monotonic(), self.film
        if not film or film.stands or film.waits or not film.first or now - film.first < 1 or early > 5000: self.margins.clear(); return
        self.old = self.old + 1 if self.lag.now() - early > OLD or self.old < 0 else 0
        if self.old > 1:                                   # more and more is under way: what comes was sent long ago
            slower = next((r for r in SLOWER if r < film.rate), None)
            if slower: self.most = slower; self.hold(); self.lag.to(LAG, at_once=True); self.ask("late(%d, true)" % LAG); self.log("live: the line is slow, %d a second now" % slower)
            self.old = -8; return                          # 4 s for what is still under way
        if self.old < 0: return
        if self.lag.moves(): self.margins.clear(); return
        if self.eye not in self.eyes: return
        sound = self.eyes[self.eye].get("sound")
        if sound not in SPARE: return
        self.margins.append((now, early))
        (spare, least, patience), lag, worst, over = SPARE[sound], self.lag.b, min(m for _, m in self.margins), now - self.margins[0][0]
        if early < 15: new = min(MOST, lag + spare - early)
        elif worst > spare * 1.5 and over > patience: new = max(least, lag - (worst - spare))
        else:
            while over > patience + 2: self.margins.popleft(); over = now - self.margins[0][0]
            return
        self.margins.clear()
        if new != lag: self.lag.to(new); self.lags[sound] = new; self.ask("late(%d)" % new); self.log("live: fields %d ms early, the lag is %d ms now" % (early, new))

    # ---- what is said ----
    def speak(self, id):
        """The captions of a YouTube video, on by default (his, 21 Dec 2026): fetched once, given to live.js, which writes them into the picture."""
        if id not in self.words:
            self.words[id] = None
            def get():
                cues = self.kept().get(id) or []
                for wait in () if cues or os.environ.get("ALPINE_CAPTIONS") == "none" else (0, 12, 40):   # YouTube answers with nothing now and then: a little later it may have them
                    time.sleep(wait)
                    try: d = video.resolve("https://www.youtube.com/watch?v=" + id)[-1]; cues = video.net_cues(d, lambda p: None)
                    except Exception as e: self.log("live: no captions fetched (%s)" % (str(e) or type(e).__name__)[:80]); continue
                    if cues or not (d.get("subtitles") or d.get("automatic_captions")): break
                if not cues: self.log("live: no captions"); return
                if len(self.words) > 20: self.words.clear()
                if id not in self.kept(): self.keep(id, cues)   # once for each film is enough
                self.words[id] = cues; self.log("live: %d captions" % len(cues)); self.wake()
            threading.Thread(target=get, daemon=True).start()
        elif self.words[id] and self.worded != (self.eye, id): self.worded = self.eye, id; self.ask("words(%s, %s)" % (json.dumps(id), json.dumps(self.words[id])))

    def kept(self):
        try:
            with open(os.path.join(os.path.dirname(self.sock), "captions.json")) as f: d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError): return {}
    def keep(self, id, cues):   # the last 40 films
        d = {**self.kept(), id: cues}
        try: atomic.write(os.path.join(os.path.dirname(self.sock), "captions.json"), json.dumps(dict(list(d.items())[-40:])))
        except OSError: pass

    # ---- how sharp ----
    def sharpen(self, e, now):
        """YouTube's player chooses by its size in the page, and takes 360 lines: it is told to take 720."""
        if "youtube" not in e["host"] or max(e["film"][0] / 1280, e["film"][1] / 720) > .98: return
        last, n = self.asked.get(self.video, (0, 0))
        if now - last < 2 or n > 4: return
        self.asked[self.video] = now, n + 1
        try: self.page.chrome.send("Runtime.evaluate", {"expression": SHARP}, self.eye[0], then=lambda m: None)   # in the page's own world
        except Exception: pass
