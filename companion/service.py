"""The service that the Kindle's Web app talks to (SPEC.md section 2): lines in, lines and pictures out."""
import collections, itertools, json, os, queue, re, secrets, shutil, socket, subprocess, sys, tempfile, threading, time
import atomic, ahead, browser, epub, live, moving, picture
from browser import ChromeDead, ChromeError, ChromeTimeout, Leaving

LINE = 4096                  # bytes in a line, with its end
FRESH = 20                   # seconds: a video page that comes this soon after his touch is one he asked for
FAR = 20                     # seconds: a video he has seen that much of goes on from there in the Video app
AGAIN = 60                   # a Chrome that dies twice within so many seconds is not started again at once
FETCH = 120                  # seconds for a film lookup before he is told it failed
SLIDES = 600                 # seconds for making a book of slides before the child is stopped
LOOKS = 5                    # looks in a row, at most, while something that floats over the page is changing its size
STOOD = 2                    # seconds that a film must have run at one place, and the page not moved since, for a clean refresh (a black flash) where it ended
SIZES = {"2.0": browser.USUAL, "2.5": browser.USUAL * 1.25}   # what the app calls normal and large
MOVES = ("scroll", "swipe", "drag", "pinch", "page", "go", "back", "forward", "reader", "zoom", "wide")
KINDS = {"tap": r"tap (\d{1,4}) (\d{1,4})", "touch": r"touch (\d{1,4}) (\d{1,4})", "swipe": r"swipe (\d{1,4}) (\d{1,4}) (-?\d{1,5}) (-?\d{1,5})(?: (\d{1,6}))?", "drag": r"drag (\d{1,4}) (\d{1,4}) (-?\d{1,4})(?: (-?\d{1,4}))?", "pinch": r"pinch (\d{1,4}) (\d{1,4}) (\d{1,5}) (-?\d{1,4}) (-?\d{1,4})", "page": r"page (down|up)(?: (\d{1,4}) (\d{1,4}))?",
         "back": "back", "forward": "forward", "go": r"go (.+)", "type": r"type (.+)", "key": "key (%s)(?: (a|m))?" % "|".join(browser.KEYS), "blur": "blur",
         "reader": "reader ([01])", "zoom": r"zoom (2\.0|2\.5)", "wide": "wide ([01])", "turn": r"turn ([01])", "dark": r"dark ([01])", "save": "save", "share": "share", "stop": "stop", "look": "look", "shown": r"shown (\d{1,9})", "ahead": "ahead ([12])", "rows": "rows 1", "scroll": r"scroll (\d{1,9}) (\d{1,9})", "mark": r"mark(?: (to))? (\d{1,4}) (\d{1,4})|mark (text|off)", "paste": r"paste add (.+)|paste end", "copy": "copy", "live": "live 1",
         "film": r"film (jump -?10|toggle|speed (?:25|50|75|100|125|150|175|200|225|250|275|300)|controls)"}
KINDS = {k: re.compile(v) for k, v in KINDS.items()}

def understand(line):
    """A line from the Kindle as (word, its parts), or None: unknown or odd lines are ignored."""
    if re.search(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", line): return None
    word = line.split(" ", 1)[0]
    m = KINDS[word].fullmatch(line) if word in KINDS else None
    return (word, m.groups()) if m else None

PASTE_MOST = 100000   # letters
def plain(text): return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), text)   # `\n`, `\t` and `\\` in what comes in one line

def line_of(word, text=""):
    """One line for the Kindle: no control characters, never too long."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", text).encode("utf-8", "replace")[:LINE - 2 - len(word)]
    return (word + " " + text.decode("utf-8", "ignore")).rstrip(" " if not text else "").encode() + b"\n"


class Client:
    """One app on the Kindle: what its screen shows, and a thread that sends. Nobody else ever waits for a slow Kindle."""
    def __init__(self, conn, w, h):
        self.born = time.time()
        self.conn, self.w, self.h = conn, w, h
        self.cond, self.closed = threading.Condition(), False
        self.at = None
        self.lines, self.told = [], {"side": line_of("side", "0"), "eye": line_of("eye", "0 0 0 0"), "speed": line_of("speed", "100"), "controls": line_of("controls", "0")}   # lines to send; the last state, url, title and field it was told (a new link starts upright, no eye, speed 100, no controls)
        self.want, self.have, self.full = None, None, True   # newest picture; the picture it has; send the whole view next
        self.field = ""                                      # the text field it knows of; "" = it was told nothing yet
        self.cleans, self.moves = [], None                   # boxes that get a clean refresh; the place where a picture plays
        self.n, self.shown = 0, 0                            # last frame sent, last frame that it has on its screen
        self.live, self.pending = False, None                 # inline video, and its box waiting for the last shown
        self.turned = False                                  # its Rotate switch (`turn`): off until it says so
        self.dark = False                                    # the same for dark mode (`dark`)
        self.rows = False                                    # it scrolls by itself whatever scrolls here (`rows 1`): asks for places with `scroll`
        self.fixed = self.fixed_want = self.row = None
        self.ahead, self.a = 0, None                         # it keeps rows for later (`ahead 1`; 2: its first row may have any number); what we know of that page (ahead.Ahead)
        self.place_want, self.placed = None, None            # the `place` for the picture that goes next, and the one it was told last
        self.keys, self.spot, self.spotted = 0, None, None   # how many `type` and `key` lines are done; the `caret` line for the picture that goes next, and the last one it was told
        self.strips = []                                     # (V, bytes): rows for later, sent when nothing else waits
        self.pasted = ""                                     # what he pastes, until all of it is there
        threading.Thread(target=self.sender, daemon=True).start()

    def line(self, word, text="", once=False):
        data = line_of(word, text)
        with self.cond:
            if once and self.told.get(word) == data: return
            self.told[word] = data
            self.lines.append(data); self.cond.notify()

    def picture(self, bits, moves=None, at=None, place=None, spot=None, fixed=None, row=None):   # row: while the page moves, the number of its first row; fixed: what stands still in it, as lines; at: how far the page has gone with the finger in it, or "end"; place: where the page is (ahead.Ahead.see); spot: the cursor
        with self.cond:
            self.want, self.moves = bits, moves
            if fixed is not None: self.fixed_want = fixed
            self.row = row
            if at is not None: self.at = at
            if place is not None: self.place_want = place
            if spot is not None: self.spot = spot
            self.cond.notify()

    def place(self, place):   # the place alone, when no picture goes with it
        with self.cond:
            if place != self.place_want: self.place_want = place; self.cond.notify()

    def forget(self, a):   # rows it has that are wrong now: `gone FIRST STOP`; and what was just on its way
        with self.cond:
            self.strips.clear()
            self.lines += [line_of("gone", "%d %d" % (max(0, a.number(x)), a.number(y))) for x, y in a.gone]
            a.gone.clear(); self.cond.notify()

    def strip(self, v, first, rows, bits):   # rows of the page for later: `ahead V P` and a frame 0
        small = picture.packbits(bits)
        code, data = (b"pb", small) if len(small) < len(bits) else (b"raw", bits)
        out = b"ahead %d %d\nframe 0 0 0 %d %d %s %d\n" % (v, first, self.w, rows, code, len(data)) + data
        with self.cond: self.strips.append((v, out)); self.cond.notify()

    def wake(self):
        with self.cond: self.cond.notify()

    def clean(self, boxes):
        with self.cond: self.cleans += boxes; self.cond.notify()

    def free(self): return self.shown == self.n and not self.ready()   # nothing is under way

    def on_screen(self, n):
        with self.cond:
            if n == self.n: self.shown = n; self.cond.notify()

    def again(self):   # `look`: everything once more, at once, also while Chrome is busy
        with self.cond:
            self.full, self.placed, self.spotted, self.fixed = True, None, None, None
            self.lines += [self.told[w] for w in ("state", "url", "title") if w in self.told]
            self.cond.notify()

    def wants(self): return self.want is not None and (self.full or self.want != self.have)
    def ready(self): return self.wants() and self.shown == self.n
    def place_due(self): return self.ahead and self.place_want is not None and self.place_want != self.placed or self.spot != self.spotted or self.fixed_want != self.fixed

    def place_line(self):   # what the Kindle is to be told about where the page is; now it is told
        out = b""
        if self.fixed_want != self.fixed: self.fixed = self.fixed_want; out = self.fixed   # goes with the picture it belongs to: a bar that is just moving would leave its signs in the page
        if self.spot != self.spotted: self.spotted = self.spot; out += line_of("caret", self.spot)
        if self.row is not None: out += b"row %d\n" % self.row; self.row = None
        if self.ahead and self.place_want is not None and self.place_want != self.placed: self.placed = self.place_want; out += b"place %s\n" % " ".join(map(str, self.placed)).encode()
        return out

    def strip_due(self):   # a strip whose V is still the page's, and nothing else is to go
        v = self.place_want[0] if self.place_want and self.place_want[2] else None
        self.strips = [s for s in self.strips if s[0] == v]
        return bool(self.strips) and self.shown == self.n and not self.wants()

    def sender(self):
        try:
            while True:
                with self.cond:
                    while not (self.closed or self.lines or self.ready() or self.shown == self.n and (self.at is not None or (self.cleans or self.pending) and not self.wants())
                               or self.place_due() and not self.wants() or self.strip_due()): self.cond.wait()
                    if self.closed: return
                    out, self.lines, bits = b"".join(self.lines), [], None
                    if not out and self.at is not None:   # with the picture it belongs to, in one go
                        at, self.at = self.at, None; head = b"at end %d\n" % self.ready() if at == "end" else b"at %d %d%s\n" % (at[0], self.ready(), b" %d" % at[1] if at[1] else b"")
                        if not self.ready(): out = self.place_line() + head
                    else: head = b""
                    if not out and not self.ready(): out, self.cleans = b"".join(b"clean %d %d %d %d\n" % b for b in self.cleans), []   # after the last picture
                    if not out and self.pending and self.free():
                        out, self.pending = b"live %d %d %d %d\n" % self.pending, None
                    if not out and not self.ready():   # the place, when no picture is to come; and last of all rows for later
                        if self.place_due() and not self.wants(): out = self.place_line()
                        elif self.strip_due(): out = self.strips.pop(0)[1]
                    elif out and not self.wants(): out = self.place_line() + out
                    if not out: head = self.place_line() + head; moves, bits, old, self.have, self.full, self.n = self.moves, self.want, None if self.full else self.have, self.want, False, self.n + 1   # the place goes with its picture
                self.conn.sendall(out or head + self.frame(old, bits, moves))
        except OSError: self.close()

    def frame(self, old, bits, moves=None):
        whole = (0, 0, self.w, self.h)
        box = old and picture.changed(old, bits, self.w) or whole
        plays = moves and moves[0] <= box[0] and moves[1] <= box[1] and box[0] + box[2] <= moves[0] + moves[2] and box[1] + box[3] <= moves[1] + moves[3]
        if box[2] * box[3] * 3 >= self.w * self.h and not plays: box = whole   # a third of the view or more: all of it
        raw = picture.cut_out(bits, self.w, box)
        small = picture.packbits(raw)
        code, data = ("pb", small) if len(small) < len(raw) else ("raw", raw)
        return b"frame %d %d %d %d %d %s %d\n" % (self.n, *box, code.encode(), len(data)) + data

    def close(self):
        with self.cond: self.closed = True; self.cond.notify()
        try: self.conn.shutdown(socket.SHUT_RDWR)
        except OSError: pass


class Service:
    """save(name, data) puts a file on the Kindle and gives its name. make_page(...) is browser.Page, or a test's own."""
    def __init__(self, sock, profile, state, log=print, save=None, signing_in=lambda: False, changed=lambda: None, page=browser.Page, films=None, share=None, copy=None, **more):
        self.copy = copy                                      # copy(text): onto the clipboard of this computer
        self.sock, self.profile, self.state, self.log, self.save, self.signing_in, self.changed = sock, profile, state, log, save, signing_in, changed
        self.make_page, self.more, self.share, self.sharing = page, more, share, threading.Lock()
        self.visit, self.wanted = None, 0                     # the video whose page he is on; when he last did something that can lead to one
        self.films, self.getting = films, None               # films(): the list of the Video app (video.Films); the addresses of the video that is being fetched
        self.page, self.client, self.zoom = None, None, SIZES["2.0"]
        self.shape = 0, 0, 0   # when the last app went, and its view
        self.slid = 0          # ahead.Ahead.slid when his finger began to drag
        self.box = self.after = None; self.stands = 0         # the film's box; where one has ended; since when it stood there
        self.cond, self.inbox, self.ending = threading.Condition(), collections.deque(), False
        self.bare, self.bare_at = 0, [None, 0]   # since when nothing at all was to be seen on a page that had something; the place read ahead that was empty, how often
        self.moved = None      # (page.arrived, above, below): how far the page has moved by itself (px) in the looks since the last picture that was sent; None: it has not said
        self.film_at = None    # where the film lay in the view at the last look
        self.again = 0         # so many looks in a row found what floats at two places
        self.due, self.later, self.acted, self.looked = None, [], 0, 0   # when to look at the page next, and when for sure; last touch, last look
        self.peek, self.peeked = None, 0                     # when to compare Chrome's previews next, and when that was last
        self.at = None                                      # a finger drags the page ("drag": not answered yet, "held"), or has just let go ("end")
        self.touched, self.lifted, self.hold, self.vs = 0, 0, 0, itertools.count(1)   # his last line, and the last with which his finger went; no step of read ahead before then; the numbers V takes
        self.died, self.down, self.back_to = 0, False, 0     # for a dead Chrome; the saved place, until it is reached
        self.unsaid = []                                     # books saved while no app was there: the next one is told
        self.last, self.remembered, self.saving = {}, None, threading.Lock()   # what the last look found; what state.json holds
        self.steps_file = os.path.join(os.path.dirname(self.state), "reader.json")   # beside state.json: his text settings in the reading view, three small numbers
        self.steps = self.steps_load()
        self.trail, self.exit, self.reopen = [], None, None   # articles he left by a link, with their places; a tap on such a link until the page has changed; a Back on its way to one

    # ---- connections ----
    def start(self):
        try: os.unlink(self.sock)
        except FileNotFoundError: pass
        self.ear = socket.socket(socket.AF_UNIX)
        self.ear.bind(self.sock); os.chmod(self.sock, 0o600)
        self.live = live.Live(os.path.dirname(self.sock), self.live_box, self.say, self.log, self.live_film)
        self.live.start()
        self.ear.listen(8)
        threading.Thread(target=self.listen, daemon=True).start()
        self.engine = threading.Thread(target=self.run, daemon=True); self.engine.start()

    def stop(self):
        with self.cond: self.ending = True; self.cond.notify()
        self.engine.join(20)
        try: self.ear.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.ear.close()
        try: os.unlink(self.sock)
        except FileNotFoundError: pass

    def listen(self):
        while True:
            try: conn, _ = self.ear.accept()
            except OSError: return
            threading.Thread(target=self.talk, args=(conn,), daemon=True).start()

    def talk(self, conn):
        """One connection, from its first line to its end. A line that was cut off by the end is not a line."""
        client, buf = None, b""
        try:
            conn.settimeout(10)   # only for the first line
            while True:
                more = conn.recv(65536)
                if not more: return
                buf += more
                *lines, buf = buf.split(b"\n")
                if len(buf) >= LINE: return
                for raw in lines:
                    if len(raw) >= LINE: return
                    line = raw.decode("utf-8")
                    if client: self.take(client, line); continue
                    m = re.fullmatch(r"alpine 1 web (\d{1,5}) (\d{1,5})", line)
                    if not m: return
                    w, h = int(m[1]), int(m[2])
                    if w % 8 or not (64 <= w <= 4096 and 64 <= h <= 4096): conn.sendall(b"no this view size does not work\n"); return
                    conn.settimeout(None)
                    conn.sendall(b"ok\n")
                    client = Client(conn, w, h)
                    with self.cond:
                        old, self.client = self.client, client
                        at, *was = (time.time(), old.w, old.h) if old else self.shape
                        client.flipped = time.time() - at < 3 and was == [h, w]   # the same app, whose view he has just turned: Rotate begins a new link
                        self.box = self.after = None
                        self.live.here(False)
                        self.inbox = collections.deque([("hello", ())]); self.cond.notify()   # what the old one still wanted is gone
                    if old: old.close()
                    self.log("app: connected"); self.changed()
        except (OSError, UnicodeDecodeError): pass
        finally:
            if client:
                client.close()
                with self.cond:
                    gone = self.client is client; self.shape = time.time(), client.w, client.h
                    if gone:
                        self.live.here(False); self.box = self.after = None
                        self.client = None; self.inbox.append(("bye", ())); self.cond.notify()
                if gone: self.log("app: gone"); self.changed()
            conn.close()

    def take(self, client, line):
        got = understand(line)
        if not got: return
        word, parts = got
        if word == "shown":
            client.on_screen(int(parts[0]))
            with self.cond: self.cond.notify()   # a picture that plays waits for this
            return
        if word == "live":
            with self.cond:
                if client is self.client: client.live = True; self.live.here(True)
            return
        if word == "ahead": client.ahead = int(parts[0]); client.wake(); return   # it keeps rows for later
        if word == "rows": client.rows = True; return
        if word != "look": self.touched = time.time()
        if word == "swipe": self.lifted = self.touched
        if word == "look": client.again()
        page = self.page
        if word in ("stop", "go", "back", "forward") and page:   # these must work also while a stuck page keeps the engine waiting
            try: page.halt() if word == "stop" or page.chrome.waiting() > 1 else None
            except ChromeDead: pass
        with self.cond:
            if client is self.client: self.inbox.append(got); self.cond.notify()

    def notify(self, kind, text=""):   # from Chrome's reading thread
        if kind == "say": self.say(text); return
        with self.cond:
            if kind == "dead": self.inbox.append(("dead", (text,)))
            elif kind == "moved": self.peek = self.peek or max(time.time() + 0.02, self.peeked + moving.PEEK)
            else:
                now = time.time()
                self.stir()
                if kind == "loaded": self.later = sorted([*self.later, now + 0.4, now + 1.5])   # a title or a focus can come late, and changes no picture
            self.cond.notify()

    def stir(self):   # something changed. After a touch a look at once; without touches more and more seldom, so that a moving page does not wear the screen out.
        now = time.time()
        soon = max(now + 0.02, self.looked + max(0.15, min(10, (now - self.acted) / 4)))
        self.due = min(self.due or soon, soon)

    def say(self, text):
        text = " ".join(text.split())
        c = self.client
        if c and text: c.line("say", text if len(text) <= 160 else text[:157] + "...")

    # ---- the engine: the one thread that asks Chrome things ----
    def run(self):
        try:
            while not self.ending:
                with self.cond:
                    if not self.inbox and not self.ending:
                        times = [t for t in (self.due, self.peek, self.next_move(), self.next_ahead(), *self.later) if t] if self.client and self.page else []   # without a page (sign-in, a Chrome that keeps stopping) nobody takes what is due, and it would never wait
                        self.cond.wait(max(0, min([time.time() + 1, *times]) - time.time()))   # at least once a second, for the sign-in window
                    got, more = self.inbox.popleft() if self.inbox else None, len(self.inbox) > 0
                try:
                    if self.ending: break
                    if not self.ready(got):
                        if got and got[0] == "back" and self.client: self.client.line("leave")   # no page at all: Back still leaves
                        continue
                    self.mail()
                    if got: self.do(*got)
                    if not (more and time.time() - self.looked < 0.5): self.see()   # several touches at once: one look after the last one
                    if not more: self.move()
                    self.ahead_run()
                except ChromeTimeout as e: self.stuck(e)
                except ChromeDead: self.lost()
                except Leaving: pass   # its arrival is told, and then there is a look
                except ChromeError as e: self.log("Chrome: %s" % e); self.soon(0.1)
                except Exception as e:   # a mistake of ours must not end the service
                    self.log("error: %s: %s" % (type(e).__name__, e)); self.soon(1)
        finally:
            self.live.stop()
            self.close_page()

    def mail(self):   # `alpine send https://...` left an address (companion/share.py); it is opened when a page and the Kindle are here, and it is not logged
        if not self.client or not self.page: return
        d = os.path.dirname(self.sock)
        if not os.path.exists(os.path.join(d, "open-url")): return
        import share
        a = share.take_open(d)
        if a: self.page.open(a); self.soon(0, 0.3, 1, 3); self.log("opened an address from the Mac")

    def soon(self, *after):   # look after so many seconds for sure, whatever Chrome tells
        new = [time.time() + s for s in after]
        self.later = new + [t for t in self.later if t > new[-1]]

    def ready(self, got):
        """Is there a page? Starts Chrome when it may. False: not now, and the Kindle was told why."""
        if self.signing_in():
            self.close_page()
            if self.down != "sign-in" or (got and got[0] != "dead"): self.say("The sign-in window is open on your computer. Web goes on when it is closed.")
            self.down = "sign-in"
            return False
        if self.down == "sign-in": self.down = False
        if self.page: return True
        if not self.client: return False
        if self.down:   # it died twice in a row: only a touch starts it again, and not at once
            if not got or got[0] in ("dead", "bye"): return False
            if time.time() - self.died < AGAIN: self.say("Chrome keeps stopping. Try again in a minute."); return False
            self.down = False
        c = self.client
        c.line("state", self.state_line({}, 1), once=True)
        began = time.time()
        if self.wide: self.wide, self.zoom = None, self.usual
        try: self.page = self.make_page(self.profile, c.w, c.h, self.zoom, self.notify, live=self.live, **self.more)
        except (ChromeDead, ChromeTimeout, ChromeError, OSError) as e:
            self.log("Chrome did not start: %s: %s" % (type(e).__name__, e)); self.lost(); return False
        self.log("Chrome: started in %.0f ms" % ((time.time() - began) * 1e3))
        self.page.turned, self.page.dark = c.turned, c.dark   # a Chrome that has started again: the app does not say it once more
        self.live.open(self.page)
        self.page.watch(True)
        url, y = self.load()
        if url != browser.START_URL: self.page.first()
        self.back_to = y
        self.open(url)
        return True

    def close_page(self):
        if self.page: self.live.open(None)
        self.trail, self.exit, self.reopen = [], None, None   # the history they belong to is gone
        page, self.page = self.page, None
        if page: page.dead = True; page.stop()

    def open(self, url):
        self.log("open %s" % browser.clean(url))
        self.page.open(url)

    def stuck(self, e):
        """No answer for 10 s: stop the page's script. If Chrome then still says nothing, it counts as dead."""
        self.log("Chrome did not answer: %s" % e)
        try:
            self.page.unstick()
            if self.page.loading: self.page.status(); self.soon(0.5); return   # perhaps only a slow site: the next look shows it
            self.page.js("1")
            self.say("This page was stuck, its script was stopped"); self.soon(0, 1)
        except ChromeError: self.soon(0.1)
        except (ChromeTimeout, ChromeDead): self.lost()

    def lost(self):
        self.close_page()
        if self.down: return
        if time.time() - self.died < AGAIN:
            self.down, self.died = True, time.time()
            self.log("Chrome stopped again within a minute: waiting"); self.say("Chrome keeps stopping. Try again in a minute.")
            return
        self.died = time.time()
        self.log("Chrome stopped: starting it again on the saved page"); self.say("Chrome stopped. Opening the page again.")
        with self.cond: self.inbox.append(("again", ())); self.cond.notify()

    def do(self, word, parts):
        page, client = self.page, self.client
        if word == "dead":
            if parts[0] is page: raise ChromeDead()   # else it was an older one, that was closed
            return
        if word == "bye":
            if page and not client: page.watch(False); self.due, self.peek, self.later = None, None, []
            return
        if not client: return
        page = self.page
        if word == "turn":
            page.turned = client.turned = parts[0] == "1"
            his = time.time() - getattr(self.client, "born", 0) > 3 or getattr(self.client, "flipped", False)   # right after connecting the app only tells where Rotate stands: no film goes to full screen for that
            self.turn_by = time.time() + 6 if page.turned and his and not self.in_full(page) and not self.film_full(page) else 0   # the film may still wait for the Control Panel to go
            self.soon(0, .2, .4, .7, 1, 1.5, 2, 2.5, 3, 4, 5)
            return
        if word == "dark": page.dark = client.dark = parts[0] == "1"; self.soon(0); return   # its photos are turned now, or no longer; live.py begins its film anew for it
        if word not in ("drag", "swipe"): page.held = None   # a drag is over unless this word is its drag/swipe
        if getattr(page, "side", False) and word in ("drag", "swipe", "pinch"):
            page.held = None; self.at = None; return   # sideways the page does not scroll
        if word == "hello":
            self.getting = self.at = None   # a finger of the last link lifts no more
            page.turned = page.dark = False   # a new link says it only when it is on
            with self.cond: names, self.unsaid = self.unsaid, []
            for name in names: client.line("saved", name)
            page.watch(True)
            if (client.w, client.h) != (page.w, page.h):
                if self.wide: self.zoom = client.w / browser.WIDE
                page.refit(client.w, client.h, self.zoom)
            self.trail, self.exit, self.reopen = [], None, None   # a new app: nothing of the last one's reading is to come back
            self.live_state(client)
            self.acted = time.time(); self.soon(0); return
        if word == "again": self.soon(0, 1, 3); return
        n = [int(p) if p and re.fullmatch(r"-?\d+", p) else p for p in parts]
        if word in ("tap", "swipe", "drag", "touch", "pinch") and not (n[0] < client.w and n[1] < client.h): return
        whole = bool(self.wide) and not page.base and not getattr(page, "side", False) and not self.in_full(page)   # the page as on a computer, all of it: a tap goes into a part
        if word == "touch":   # a finger has just landed, nobody knows yet what it wants
            self.landed = time.time()   # what moves waits now already, so that nothing is under way when he lifts it
            box = None if whole else page.mark(*n)
            if box: client.line("mark", "%d %d %d %d" % box)
            return
        if word == "mark": self.words(page, client, n); return
        if word == "paste" and parts[0] is not None:   # the words come in pieces; `paste end` puts them in, all at once, and `copy` onto this computer's clipboard
            if len(client.pasted) < PASTE_MOST: client.pasted += plain(parts[0])
            return
        if word == "copy":
            text, client.pasted = client.pasted, ""
            if text and self.copy: threading.Thread(target=self.copies, args=(text,), daemon=True).start()   # another program does it: nothing here waits for that
            return
        self.acted = time.time()
        if word in MOVES: self.stands, self.after = self.acted, None   # where the film ended is something else now
        page.moving.touched()
        if word not in ("back", "look", "stop"): page.backed = None
        if word in ("tap", "blur"): client.field = ""   # he may have closed the keys: say it again, also when the page kept the field
        if word not in ("look", "stop", "save", "share"): self.back_to, self.reopen = 0, None   # he went on from here
        if word not in ("look", "stop", "save", "share", "tap", "page"): self.exit = None
        if word == "tap" and whole: self.at = "end"; page.part(*n); self.soon(0, .3, 1); return
        movie = page.movie(*n) if word == "tap" and self.films and not client.live else None
        if movie: page.pause(); self.fetch(movie, client); return
        if word in ("tap", "page", "go", "back", "forward", "reader"): self.getting = None   # he wants something else now
        if word in ("tap", "go", "key"): self.wanted = time.time()
        elif word in ("back", "forward"): self.wanted = 0
        if word == "go": self.visit, self.trail = None, []
        self.leaves(page, word, n)
        if word == "tap": page.tap(*n)
        elif word == "drag":
            if not page.held: self.slid = client.a.slid if client.a else 0   # from here on it counts how far the page has gone
            page.drag(n[0], n[1], n[2] - self.since(client), *n[3:]); self.at = "drag"; self.soon(0); return
        elif word == "pinch": self.at = "end"; page.pinch(*n)
        elif word == "swipe":
            self.at = "end"   # always: the Kindle waits for it, also after a swipe so quick that no `drag` came before it, or one that moves nothing
            if page.held: n = (*n[:3], n[3] - self.since(client), *n[4:])
            if page.pulled(*n[:4]): page.reload(); self.say("Loading again")
            else: page.swipe(n[0], n[1], n[1] - n[3], n[4] is None or n[4] < browser.FLICK, n[0] - n[2])
        elif word == "scroll":
            if client.a and client.a.v == n[0]: page.lane(n[1] / self.zoom)   # else he scrolled a page that is not this one any more
        elif word == "page": page.turn(n[1], n[2], n[0] == "down")
        elif word == "film": self.film_do(parts, client)
        elif word == "forward": page.step(1)
        elif word == "back":
            if self.in_full(page):
                if getattr(page, "side", False): page.side, page.bits = False, None; page.metrics(page.w)   # upright first: then the page measures itself the right way
                try: page.js("document.exitFullscreen().then(() => 1)")
                except (ChromeError, ChromeTimeout): pass   # leave the full screen and nothing else
            elif self.wide and page.base: self.at = "end"; page.whole()
            elif self.wide and page.history()[0] <= self.wide[0]: self.computer(page, False)
            elif not self.back(page): client.line("leave")   # nothing left to go back to: the app closes
        elif word == "go":
            what, text = browser.address(parts[0])
            if what == "say": self.say(text)
            elif "#" in text and client.told.get("url") == line_of("url", text): page.reload()   # Reload: opened once more, an address with a `#` only jumps to its place
            else: self.open(text)
        elif word == "type": client.keys += 1; page.type(parts[0])
        elif word == "key": client.keys += 1; page.key(parts[0], parts[1] or "")
        elif word == "paste": client.keys += 1; text, client.pasted = client.pasted, ""; page.paste(text)
        elif word == "blur": page.blur()
        elif word == "reader":
            if not page.reader(parts[0] == "1", self.steps) and parts[0] == "1": self.say("No article was found on this page")
        elif word == "wide":
            if (parts[0] == "1") != bool(self.wide): self.computer(page, parts[0] == "1")
        elif word == "zoom" and self.wide: self.say("Tap a part of the page to make it larger")
        elif word == "zoom":
            if SIZES[parts[0]] != page.zoom: self.zoom = SIZES[parts[0]]; page.set_zoom(self.zoom)
        elif word == "save": self.keep(page, client)
        elif word == "share": self.share_page(page, client)
        self.soon(0, 0.3, 1, 3)

    # ---- the reading view: his text settings, and Back after a link (page.js: STEPS, trail, exits) ----
    def in_full(self, page):
        """Is the page in full screen now: from the last look, or asked of the page at once?"""
        if getattr(self, "last", {}).get("full"): return True
        try: return bool(page.js("!!document.fullscreenElement"))
        except (ChromeError, ChromeTimeout): return False

    def film_full(self, page):
        """A film plays in the page: ask its live.js half for full screen (with a user gesture, as Chrome wants)."""
        live = getattr(self, "live", None)
        if live is None: return False
        try:
            if hasattr(live, "playing") and not live.playing(): return False
            if hasattr(live, "full"): return live.full()
            if hasattr(live, "ask"): live.ask("full()"); return True
        except Exception as e: self.log("full: %s" % type(e).__name__)
        return False

    def steps_load(self):
        try:
            with open(self.steps_file) as f: s = json.load(f)
            if isinstance(s, list) and len(s) == 3 and all(type(i) is int and 0 <= i < 20 for i in s): return s   # page.js takes only what fits
        except (OSError, ValueError): pass
        return [1, 1, 1]   # the sheet as it always was

    landed = 0   # when his finger landed last
    wide = usual = None   # [the place in Chrome's history where he asked for the page as on a computer]; the size of the letters before
    def computer(self, page, on):
        if on: self.usual, self.wide, self.zoom = self.zoom, [page.history()[0]], page.w / browser.WIDE
        else: self.wide, self.zoom = None, self.usual
        page.computer(on, self.zoom)

    def left(self, st):
        """The page has changed after a tap on a link of the reading view (or a Forward): that is a way out, and Back is to come to it again."""
        if self.exit and time.time() - self.exit[2] > 20: self.exit = None
        elif self.exit and st["url"] != self.exit[0]: self.trail, self.exit = [*self.trail[-49:], self.exit[:2]], None

    def noticed(self, got):
        """From a look: his text settings, if he has changed them. They are kept for all articles, beside state.json."""
        if not got.get("type") or got["type"] == self.steps: return
        old, self.steps = self.steps, got["type"]
        try: atomic.write(self.steps_file, json.dumps(self.steps))
        except OSError as e:
            self.steps = old; self.log("text settings not kept: %s" % type(e).__name__)

    def leaves(self, page, word, n):
        """A tap on a link that leads out of the reading view (or a Forward from it): remembers the page and the place at its top, until the page has changed."""
        if not self.last.get("reader") or word not in ("tap", "page", "forward") or (word == "page" and n[1] is None): return
        if word == "forward": ask = "null, 0, false"
        else: at = page.point(*(n[:2] if word == "tap" else n[1:3])); ask = "%f, %f, %s" % (at["x"], at["y"], "true" if word == "page" else "false")
        try: place = page.js("alpine.exits(%s)" % ask)
        except ChromeError: return
        if place: self.exit = (page.status()["url"], place, time.time())

    def back(self, page):
        """Back: first inside the reading view (a jump by a "#" link), then the browser's page before. False: nowhere to go."""
        try: undone = bool(self.last.get("reader") and page.chrome.waiting() < 1 and page.js("alpine.undo()"))   # not when the page is stuck: Back must still work then
        except ChromeError: undone = False   # the page is changing: that is the browser's Back
        if undone: return True
        if not page.step(-1): return False
        if self.trail: self.reopen = [self.trail[-1], time.time()]   # if it comes to that article, the reading view and its place come back
        return True

    def reopening(self, page, st, got):
        """Back has come to the page that a link led away from: the reading view is made again, at the place he left. True: this look is not to be shown."""
        if not self.reopen: return False
        entry, since = self.reopen
        (url, at), waited = entry, time.time() - since
        def done():
            self.reopen = None
            if self.trail and self.trail[-1] is entry: self.trail.pop()
            return False
        if st["url"] != url:   # not there yet
            if waited > 15: done()
            return False
        if not got["reader"]:
            if got["canread"] and page.reader(True, self.steps): self.soon(0.05); return True
            if got["canread"] or waited > 8: return done()
            self.soon(0.2); return True   # the page that has no sheet yet is not shown
        moved = page.js("alpine.reopen(%d, %r, %r)" % tuple(at))   # how far it had to move; None: there is no such block any more
        if moved and waited < 10: self.soon(0.05); return True
        if moved is not None and page.loading and waited < 10: self.soon(0.3); return False   # more of the page may come, and move it
        return done()

    # ---- what the film he watches is told (live.py): eye, speed, controls ----
    def live_film(self, what, text):   # from the film thread: one line to the app, at once
        with self.cond:
            c = self.client
            if not c: return
            c.line(what, text, once=True)
            if what == "controls" and text == "1" and hasattr(self, "soon"): self.soon(*[.5 * i for i in range(1, 10)])   # keep the page picture fresh while the controls show
            self.cond.notify()

    def live_state(self, client):   # a new link learns where the film is now
        lv = getattr(self, "live", None)
        if lv is None: return
        if hasattr(lv, "eye_out"): client.line("eye", "%d %d %d %d" % tuple(lv.eye_out), once=True)
        if hasattr(lv, "speed_out"): client.line("speed", str(lv.speed_out), once=True)
        if hasattr(lv, "controls_out"): client.line("controls", str(lv.controls_out), once=True)

    def film_do(self, action, client):
        """A line from the film's fingers: ask live.js in the frame of the film he watches."""
        lv = getattr(self, "live", None)
        if lv is None: return
        raw = action if isinstance(action, (tuple, list)) else (action,)
        bits = " ".join(str(a) for a in raw if a is not None).split()
        name = bits[0] if bits else ""
        if name in ("toggle", "controls"):
            fn = getattr(lv, name, None)
            if fn: fn()
            elif hasattr(lv, "ask"): lv.ask(name + "()")
            return
        if name not in ("jump", "speed") or len(bits) < 2: return
        n = int(bits[1])
        fn = getattr(lv, name, None)
        if fn: fn(n)
        elif hasattr(lv, "ask"): lv.ask("%s(%d)" % (name, n))

    # ---- a video on a page: the Video app plays it ----
    def visited(self, tube, client):
        """A page that is a video (YouTube) opens in the Video app by itself, once per visit, and only when he went there: not by Back, and not when he comes back from the film."""
        if tube == self.visit: return
        self.visit = tube
        if tube and self.films and time.time() - self.wanted < FRESH: self.page.pause(); self.fetch({"from": [tube], "at": 0, "title": ""}, client)

    def fetch(self, movie, client):
        """Puts the video on the list of films, beside the engine (the site takes some seconds), and then tells the app which one it is."""
        if self.getting == movie["from"]: self.say("Getting the video ..."); return   # he tapped twice
        self.getting = mine = movie["from"]
        self.say("Getting the video ..."); self.log("video: asked for")
        wanted = lambda: self.getting is mine and self.client is client and not self.ending
        done, out = threading.Event(), []
        def get():
            try: out.append(self.film(movie))
            except Exception as e:
                out.append(None); known = type(e).__name__ == "Trouble"   # video.Trouble: its text is for him
                self.log("video: %s" % (e if known else type(e).__name__))
                if wanted(): self.getting = None; self.say(str(e) if known else "This video could not be opened.")
            finally: done.set()
        def wait():
            end = time.monotonic() + FETCH
            while not done.wait(min(4, max(0, end - time.monotonic()))):
                if not wanted(): return
                if time.monotonic() >= end:
                    self.getting = None; self.say("This video could not be opened."); self.log("video: timed out"); return
                self.say("Getting the video ...")
            if out[0] and wanted(): self.getting = None; self.log("video: %s" % out[0]); client.line("film", out[0])
        threading.Thread(target=get, daemon=True).start(); threading.Thread(target=wait, daemon=True).start()

    def film(self, movie):
        """The number of this video on the list. One that is there already does not come twice."""
        films, trouble = self.films(), None
        old = next((f for f in films.all() if f.get("source") in movie["from"]), None)
        got, fresh = old, not old
        for source in [] if old else movie["from"]:
            try: got = films.add(source); break
            except Exception as e: trouble = trouble or e   # what the first one says is about the video itself
        if not got: raise trouble
        at, own = movie["at"] * 1000, not re.search(r"youtube\.com/", got["source"]) and got["source"] == movie["from"][0] and len(movie["from"]) > 1
        if (at > FAR * 1000 and not got.get("place_ms")) or (fresh and own and movie["title"]):
            with films.change() as every:
                for f in every:
                    if f["id"] != got["id"]: continue
                    if at > FAR * 1000 and not f.get("place_ms"): f["place_ms"] = at
                    if fresh and own and movie["title"]: f["title"] = " ".join(movie["title"].split())[:120]   # a file's own name says little
        return got["id"]

    def state_line(self, got, loading):
        return "back=%d forward=%d reader=%d canread=%d zoom=%s loading=%d scale=%d video=%d wide=%d" % (
            *(bool(got.get(k)) for k in ("back", "forward", "reader", "canread")), next((n for n, z in SIZES.items() if z == (self.usual if self.wide else self.zoom)), "2.0"), loading,
            self.page.larger() if self.page else 100, bool(got.get("video")), bool(self.wide))

    def live_box(self, box):   # from the film thread: stop at once, start only after the page is on the glass
        with self.cond:
            c = self.client
            if not c or not c.live: return
            with c.cond:
                if box[2]:
                    if not self.box: self.stands = time.time()
                    self.box = c.pending = box
                    c.cond.notify()
                else:
                    c.pending = None
                    c.line("live", "0 0 0 0")
                    self.after, self.box = self.box if time.time() - self.stands >= STOOD else None, None
                    self.soon(0, .3, 1); self.cond.notify()

    def still(self, client, bits, got=None):
        """In the box of a film that plays the Kindle draws by itself: there the picture before stays, or every look would send that part again. Not when the film
        lies elsewhere in the view than in the picture before: its old picture would stand in the page."""
        if got:
            was, self.film_at = self.film_at, got["film"] if got.get("film") is not None else -1e6 - (got.get("main") or got)["y"]
            if self.film_at != was: return bits
        if self.box and client.want:
            return picture.paste(bits, client.w, self.box, picture.cut_out(client.want, client.w, self.box))
        return bits

    def see(self):
        """Look at the page if it is time, and tell the Kindle what is new."""
        now, client, page = time.time(), self.client, self.page
        if not client or not page: return
        self.later, for_sure = [t for t in self.later if t > now], any(t <= now for t in self.later)
        if not for_sure and not (self.due and self.due <= now): return
        if self.moving() and (self.next_ahead() or now + 1) <= now: self.due = now; return   # his finger has its answer: the rows on its way come before another look
        self.due, self.looked = None, now
        # First what Chrome itself knows, because that also works while a page is busy.
        nav = getattr(page, "nav", None)
        st = page.status(); first = st
        self.left(st)
        self.tell(client, st, {k: self.last.get(k) for k in ("reader", "canread", "title", "video")} if self.last.get("url") == st["url"] else {})
        page.edges, page.inline, page.rows, keys = bool(client.ahead), client.live, client.rows, client.keys
        if getattr(self, "turn_by", 0):
            if now > self.turn_by or not page.turned: self.turn_by = 0
            elif self.film_full(page): self.turn_by = 0; self.soon(.1, .4)
        got = page.look()
        if not got: self.soon(0.1); return
        if got.get("told"):   # not every look becomes a picture: what this one says counts until one does
            was = self.moved if self.moved and self.moved[0] == page.arrived else (0, 0, 0)
            self.moved = page.arrived, was[1] + got["moves"][0], was[2] + got["moves"][1]
        st = first if nav is not None and getattr(page, "nav", None) == nav else page.status()   # once more: it must belong to the page that was looked at
        if st["url"] != first["url"]: self.soon(0); return
        self.last = {"url": st["url"], **got, "bits": None}
        self.tell(client, st, got)
        self.noticed(got)
        if self.reopening(page, st, got): return
        if not client.live: self.visited(got["tube"], client)
        which, kind = got["field"] or (None, None)
        spot = None
        if which: spot = " ".join(map(str, (keys, *(got["caret"] or ()))))   # `caret N` alone: where it is, is not known
        if which != client.field:
            client.field = which
            if which: client.line("caret", spot)   # first, so that the keys come up the right way
            client.line("field", "1 " + kind if which else "0")   # another field of the same kind is news too
        age = now - page.arrived
        if self.back_to:   # the saved place: the page may have to grow first. Its top is not shown before.
            if page.js("alpine.to(%d)" % self.back_to) or age > 8 or (not page.loading and age > 1): self.back_to = 0; self.soon(0)
            else: self.soon(0.2)
            if not self.back_to or age < 3: return
        if page.loading and age < 3 and got["bits"].count(b"\x00") == len(got["bits"]): self.soon(0.2); return   # still empty: do not flash a white screen
        bare = lambda bits: ahead.hollow(bits, client.w // 8, *got["still"][:2])
        if self.at not in ("drag", "held") and client.want and len(client.want) == len(got["bits"]) and bare(got["bits"]) and not bare(client.want):   # all gone at once: a list that is built again, or an app that changes its page
            self.bare = self.bare or now
            if now - self.bare < 1: self.soon(.12); return
        self.bare = 0
        at, self.at = self.at, "held" if self.at in ("drag", "held") else None   # each drag gets one answer
        slid = client.a.slid if client.a else 0; told, self.moved = self.moved and [ahead.rows_at(n, self.zoom) for n in self.moved[1:]], None
        row, dragged = None, page.dragged() if at == "drag" else at if at == "end" else None
        if at in ("drag", "held") and client.a and client.a.any and not page.base and got.get("bars"):   # has a list moved its parts under his finger? What counts is what he sees
            client.a.drift(ahead.rows_at(got["y"], self.zoom), *got["bars"], got["bits"], [(max(0, r[1]), min(client.h, r[1] + r[3])) for r in (*got["pictures"], *(got.get("floats") or ()), *(got.get("hides") or ()))], told)
            if at == "drag": dragged = dragged[0] + self.since(client), dragged[1]
            if client.a.ok: row = client.a.number(ahead.rows_at(got["y"], self.zoom) - client.a.slid)
        with self.cond:
            if client is not self.client: return
            got["bits"] = self.still(client, got["bits"], got)
            where = self.where(client, page, got, st, told) if at not in ("drag", "held") else None
            if client.a and client.a.ok: client.a.parted(*(told or (0, 0)), slid)
            if client.a and client.a.gone: client.forget(client.a)
            client.picture(got["bits"], at=dragged, place=where, spot=spot, fixed=self.fixed(client, page, got), row=row)
            if self.after and not self.box: client.clean([self.after]); self.after = None
        self.again = self.again + 1 if got.get("changes") else 0
        if 0 < self.again <= LOOKS: self.soon(.12)   # a bar was just growing or going: of its two places one is wrong, and what lies there would stand still under his next swipe
        self.remember(st["url"], got["y"])

    # ---- read ahead: the Kindle keeps rows of the page above and below its picture, so that a swipe is drawn from its own memory ----
    def where(self, client, page, got, st, told=None):
        """The `place` for the picture at rest: (V, P, L, T, B); None where the Kindle does not read ahead."""
        if getattr(page, "side", False): return None   # no read ahead sideways
        if not client.ahead: return None
        h = client.h
        if not client.a: client.a = ahead.Ahead(client.w, h, lambda: next(self.vs), client.rows, client.ahead == 2)
        z = self.zoom
        fits = not page.base and abs(page.scale - 1) < .005 and not got["reader"] and got.get("scrolls")   # not zoomed in with two fingers, not the reading view, the window scrolls
        main, key = got.get("main"), ((page.arrived, st["url"]), z, got["reader"], round(page.scale * 100), getattr(page, "dark", False))
        if client.rows: got, fits, key = {**got, "y": main["y"], "len": main["len"], "bars": main["bars"]} if main else got, bool(main) and not page.base and abs(page.scale - 1) < .005, (*key, main and main["id"])
        spans = [(max(0, y), min(h, y + b)) for x, y, a, b, *_ in got["pictures"]]
        return client.a.see(key, ahead.rows_at(got["y"], z), max(h, ahead.rows_at(got.get("len", 0), z)) if fits else 0,
                            *got.get("bars", (0, 0)), got["bits"], spans, fits, [(max(0, y), min(h, y + b)) for x, y, a, b in (*(got.get("floats") or ()), *(got.get("hides") or ()))], told)

    def since(self, client): return client.a.slid - self.slid if client.a else 0   # so many rows has the page moved by itself since his finger landed: it has to be scrolled that much less

    def fixed(self, client, page, got):
        """What does not go along with his finger, as lines: rows at the top and the bottom, columns at the left and the right, and boxes that float over the page (it goes on under them)."""
        if getattr(page, "side", False): return b"still %d 0 0 0\nfloats 0\nhides 0\n" % client.h
        boxes = lambda word: word + b" %s\n" % (b" ".join(b"%d %d %d %d" % tuple(b) for b in got.get(word.decode()) or ()) or b"0")
        t, b, l, r = got["still"]; t = min(t, client.h); b = min(b, client.h - t)   # a view of 724.5 px is a row more after rounding, and the app takes no bar that is higher than its view
        return b"still %d %d %d %d\n" % (t, b, l, r) + boxes(b"floats") + boxes(b"hides")   # hides: where they were a moment ago, too: no part of the page

    def words(self, page, client, n):
        """He chooses words with a finger: `mark X Y`, `mark to X Y`, `mark text`, `mark off`.
        The answers: `marked X Y W H ...`, a box for each line; before it `write X Y W H 0|1`, if one can write there (1: something stands in it, and `mark text` gives all of it); `link X Y W H ADDRESS`; `quote`."""
        to, x, y, what = n
        if what == "off": page.words("off"); return
        if what == "text":
            for part, text in (page.words("text") or {}).items():
                text = text.replace("\\", "\\\\").replace("\n", "\\n")
                for i in range(0, len(text), 900): client.line("quote", part + " " + text[i:i + 900])   # 900 letters are 3600 bytes at most
            client.line("quote", "end")
            return
        if not (x < client.w and y < client.h): return
        got = page.words("to" if to else "start", x, y)
        if got is None: client.line("marked", "same")
        elif got.get("link"): client.line("link", "%d %d %d %d " % tuple(got["box"]) + got["link"])
        else:
            if got.get("write"): client.line("write", "%d %d %d %d " % tuple(got["write"]) + ("1" if got["full"] else "0"))
            client.line("marked", " ".join("%d %d %d %d" % tuple(b) for b in got["boxes"]))

    def copies(self, text):
        try: self.copy(text)
        except Exception as e: self.log("copying failed: %s" % type(e).__name__)   # never the words

    def next_ahead(self):
        """When the next step of read ahead may run, or None: not now. It has to wait for everything that is more urgent, and for the page to settle.
        Who swipes on and on never lets it settle: there the steps go between the answers to his finger."""
        c, page, now = self.client, self.page, time.time(); moving = self.moving()
        if getattr(page, "side", False) or self.box and not self.live.apart() or not (c and page and c.a and c.a.plan(moving)) or self.inbox or self.back_to: return None
        settled = page.arrived + 1.5 if page.loading else 0
        if moving: return None if c.ready() else max(self.hold, settled)
        if self.at or not c.free(): return None
        if (self.due and self.due <= now or any(t <= now for t in self.later)) and not self.touched < now - .3 < self.looked: return None   # a look first; on a page that changes all the time a look and a step take turns
        return max(self.touched + (.15 if self.touched > self.lifted else 0), self.hold, settled)

    def moving(self):   # his finger takes the page along, and has its answer
        c, page = self.client, self.page
        return self.at == "held" and bool(c and page and c.a and c.a.any and not page.base)

    def ahead_run(self):
        """One step: the page goes to a place for one picture and back (browser.Page.away); the rows that are new go to the Kindle."""
        when, c, page = self.next_ahead(), self.client, self.page
        if when is None or when > time.time(): return
        a, z, w, h, moving = c.a, self.zoom, c.w, c.h, self.moving()
        step = a.plan(moving)
        if not step: return
        side, place, first, stop = step
        self.hold = time.time() + (0 if moving else .02)
        r = page.away(place / z)
        if moving and not r["home"]: self.hold = time.time() + .3; self.soon(0); return   # it moves by itself as well: his finger comes first
        if not r["home"]:   # it did not come back to where it was: this page is no use for read ahead
            self.log("read ahead: the page did not come back, off for this page"); a.give_up(); c.place(a.tell()); self.soon(0); return
        if ahead.rows_at(r["before"][1], z) != (a.at if moving else a.P) + a.slid: self.hold = time.time() + .3; self.soon(0); return   # it was not where the last look saw it: that comes first
        if r.get("slipped"):   # it is still being built there: once more in a moment, and not for ever
            a.steps += 1; self.hold = time.time() + .15; self.soon(0); return
        grey = picture.greys(r["png"], w, h); photos = [] if getattr(page, "dark", False) else None
        bits = picture.night(picture.sign(picture.to_dots(grey, w, h, r["pictures"], page.tones, page.verdicts, photos), w, h, r["signs"]), w, h, photos)
        if ahead.hollow(bits, w // 8, *r["bars"]) and self.bare_at != [place, 2]:   # nothing is there yet: twice more in a moment, then it is so
            self.bare_at = [place, self.bare_at[1] + 1 if self.bare_at[0] == place else 1]; self.hold = time.time() + .2; self.soon(0); return
        got = a.cut(side, ahead.rows_at(r["at"], z), *r["bars"], first, stop, bits, [(max(0, y), min(h, y + b)) for x, y, _, b, *_ in r["pictures"]])
        if got: c.strip(a.v, a.number(got[0]), got[1] - got[0], got[2])
        if not moving: c.place(a.tell())   # a bar that only shows here may have grown

    def next_move(self):   # when the picture that plays wants its next turn, or None
        page, client = self.page, self.client
        when = page and client and client.free() and not self.back_to and page.moving.due() and not getattr(page, "side", False)
        return max(when, max(self.acted, self.landed) + moving.CALM) if when else None

    def move(self):
        """Pictures that move: finds them in Chrome's previews, and gives the Kindle the next dots of the one that plays."""
        now, client, page = time.time(), self.client, self.page
        if not client or not page: return
        if self.peek and self.peek <= now:
            self.peek, self.peeked = None, now
            # a page that is just loading changes everywhere: that needs no comparing
            if page.loading and now - page.arrived < 5 or page.moving.peek():
                with self.cond: self.stir()
        when = self.next_move()
        if when and when <= now:
            i = page.moving.playing()
            if now >= i.until: page.moving.rest(i)
            else:
                i.last = now   # also when nothing comes of it
                bits = page.frame_of(i, lambda: len(self.inbox) > 0 or self.ending)
                if bits:
                    i.last = now
                    with self.cond:
                        if client is self.client: client.picture(self.still(client, bits), i.dots[0])   # from start to start, so that it stays at PACE
                elif not self.inbox: self.soon(0)   # it is somewhere else now
        if page.moving.cleans: client.clean(page.moving.cleans); page.moving.cleans = []

    def tell(self, client, st, got):
        side = bool(getattr(self.page, "side", False))
        client.line("side", "1" if side else "0", once=True)
        client.line("state", self.state_line({**got, **st}, self.page.loading), once=True)
        if st["url"] == "about:blank": return   # nothing is open yet
        was = client.told.get("url")
        client.line("url", browser.START if st["url"] == browser.START_URL else st["url"], once=True)
        if client.told["url"] != was: client.told["eye"] = line_of("eye", "0 0 0 0")   # with another address the app forgets where the film stands: live_state says it again
        client.line("title", got.get("title") or st["title"], once=True)
        self.live_state(client)

    # ---- the last page: its address and the scroll place, nothing else ----
    def load(self):
        try:
            with open(self.state) as f: s = json.load(f)
            if s["url"] == browser.START or re.match("https?://", s["url"], re.I): return browser.START_URL if s["url"] == browser.START else s["url"], max(0, int(s["y"]))
        except (OSError, ValueError, KeyError, TypeError, OverflowError): pass
        return browser.START_URL, 0

    def remember(self, url, y):
        s = {"url": browser.START if url == browser.START_URL else url, "y": round(y)}
        if s == self.remembered or self.page.failed or not (s["url"] == browser.START or re.match("https?://", url, re.I)) or self.page.loading and not y: return
        atomic.write(self.state, json.dumps(s))
        self.remembered = s

    # ---- sharing the page with the Mac: no queue, the page lives here ----
    def share_page(self, page, client):
        """`share`: the whole page as text, what he sees as a PNG, into ~/Kindle/From the Kindle (companion/share.py). Nothing of it is logged."""
        if not self.share: self.say("Sharing is not set up"); return
        if not self.sharing.acquire(blocking=False): self.say("Still sharing the last one"); return
        def work():
            try:
                self.share(page.share_view()); self.log("shared a page"); client.line("say", "Copied")
            except Exception as e:
                self.log("sharing failed: %s" % type(e).__name__); client.line("say", "The page could not be shared")
            finally: self.sharing.release()
        threading.Thread(target=work, daemon=True).start()

    # ---- saving ----
    def keep(self, page, client):
        if self.last.get("video") or page.js("alpine.video()"):
            self.keep_slides(page, client); return
        article = page.js("alpine.article()")
        if not article: self.say("No article was found on this page"); return
        if not self.saving.acquire(blocking=False): self.say("Still saving the last one"); return
        self.say("Saving...")
        def work():   # beside the engine: he can read on
            try:
                name = self.save(epub.file_name(article["title"]), epub.make(article, page.fetch))
                self.log("saved an article"); self.saved(name)
            except Exception as e:
                self.log("saving failed: %s" % type(e).__name__); self.say("The article could not be saved")
            finally: self.saving.release()
        threading.Thread(target=work, daemon=True).start()

    def saved(self, name):   # to the app that is there now: he may have turned the screen or closed Web since he asked
        with self.cond:
            if self.client: self.client.line("saved", name)
            else: self.unsaid.append(name)

    def keep_slides(self, page, client):
        if not self.saving.acquire(blocking=False): self.say("Still saving the last one"); return
        self.say("Making a book of slides. This takes a few minutes.")
        url = self.last.get("url") or page.status()["url"]
        def work():   # a child of its own, nice 10 (os.nice would slow down the whole service): he can read on
            folder = tempfile.mkdtemp(prefix="alpine-slides-")
            try:
                here = os.path.dirname(os.path.abspath(__file__))
                proc = subprocess.Popen(["nice", "-n", "10", sys.executable, os.path.join(here, "alpine"), "slides", url], cwd=folder,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace",
                                        start_new_session=True)
                path, lines = None, queue.Queue()
                def pump():
                    try:
                        for line in proc.stdout: lines.put(line)
                    finally: lines.put(None)
                threading.Thread(target=pump, daemon=True).start()
                end = time.monotonic() + SLIDES
                while True:   # progress lines, then the file's name
                    try: line = lines.get(timeout=max(0, end - time.monotonic()))
                    except queue.Empty:
                        proc.kill(); proc.wait(); raise OSError("no book")
                    if line is None: break
                    line = line.strip()
                    if line.endswith(".epub") and os.path.isfile(os.path.join(folder, line)): path = os.path.join(folder, line)
                    elif line: self.say(line)
                try: code = proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait(); raise OSError("no book")
                if code or not path: raise OSError("no book")
                name = os.path.splitext(os.path.basename(path))[0]
                with open(path, "rb") as f: data = f.read()
                saved = self.save(name, data)
                self.log("saved slides"); self.saved(saved)
            except Exception as e:
                self.log("saving slides failed: %s" % type(e).__name__); self.say("The slides could not be saved")
            finally:
                shutil.rmtree(folder, ignore_errors=True)
                self.saving.release()
        threading.Thread(target=work, daemon=True).start()
