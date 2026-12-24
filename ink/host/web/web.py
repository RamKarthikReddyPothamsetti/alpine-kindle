#!/usr/bin/env python3
"""Web's half on the computer (DESIGN.md, PROTOCOL.md): Chrome draws the pages, the Kindle shows them.
  web serve [films]      one of these runs all the time, beside `line serve`; films: those in a page go the way of a film of Video (else the page shows them itself, as well as it can). The app on the Kindle has to know PART and PLAYER for that
  web signin [https://]  a normal Chrome window, in which he signs in to websites, once (SIGNIN.md)
One loop, no threads: it waits in chrome.turn(), for Chrome and for the line at once."""
import fcntl, json, math, os, re, select, signal, socket, subprocess, sys, time, traceback, urllib.parse
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "line")]
import door, epub, fast, keep, share, signin, system, talk
from chrome import ALONE, Engine, Gone, No
from films import Films
from page import Page

CHANNEL, FILM = 5, 6
SEARCH = system.settings().get("search", "")                            # his choice
FAULTS, AGAIN = 60, 5                                                   # seconds: when it falls a second time so soon, we begin with an empty page; so long between two tries when Chrome does not even start
MANY = 5                                                                # so many faults in that time cost him only the thing itself
SLOW = 10                                                               # seconds without an answer until he hears of it
KEEP = 2                                                                # seconds between two notes of his place
LONG_AGO = 5                    # seconds: a page that begins so long after his finger has nothing to do with it
DEEDS = {"touch", "tap", "hold", "hold_to", "hold_off", "words", "do", "type", "key", "replace", "move", "grab", "larger"}      # what the page does in its turn


def address(words):
    """What he typed: an address, or words to look for. None: an address of a kind that is not opened here."""
    words = words.strip()
    if not words: return "about:blank"                                  # the start page: the Kindle draws it itself
    if re.match(r"https?://[^\s/]", words, re.I): return words.replace(" ", "%20")
    if re.match(r"(?!localhost:)[a-z][a-z.+-]*:(?!\d+(/|$))\S", words, re.I): return None
    if re.match(r"(localhost|[^\s/:?#]+\.[^\s/:?#.]+|\[[0-9a-f:]+\])(:\d+)?([/?#]\S*)?$", words, re.I): return "https://" + words
    return SEARCH + urllib.parse.quote_plus(words)


def told(e):
    """Where a fault was; none of his words."""
    return "A fault: %s, %s" % (type(e).__name__, " < ".join("%s:%d" % (os.path.basename(f.filename), f.lineno) for f in reversed(traceback.extract_tb(e.__traceback__))))


class Web:
    def __init__(self, state, line, log, keys=ALONE, with_films=False):
        self.keys, self.lock = keys, None                               # lock: while our Chrome uses the profile, no other may
        self.state, self.line, self.log, self.door, self.b, self.next_try = state, line, log, None, bytearray(), 0
        self.engine = self.page = self.shape = self.open = None         # shape: (w, h, scale, dark) of the Kindle; open: is the app in front there?
        self.reads = False                                              # it has a page there
        self.talk, self.kept, self.kept_at, self.share_at, self.begun, self.slow_at = talk.Talk(self.send), self.saved(), 0, 0, 0, math.inf
        self.hole = -math.inf                                           # when we last wrote that he waits for rows
        self.finger, self.load = -math.inf, None                       # when he did something last; for the log: {what of the next page was when}
        self.forgets()
        self.faults = []                                                # when there was one of late
        self.fell, self.next_start = -FAULTS, 0; self.films = Films(lambda type, m: self.send(type, m, FILM), self.talk, lambda: self.page, with_films); self.films.log = log

    # ---- the line ----
    def enters(self):
        if time.monotonic() < self.next_try: return
        self.next_try = time.monotonic() + 1
        try: self.door = door.enter(self.line)
        except OSError: return
        self.b.clear(); self.door.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 20); self.beside()
    def beside(self):
        if self.engine: self.engine.chrome.beside = {self.door: self.hears} if self.door else {}
    def leaves(self): self.door.close(); self.door, self.open = None, False; self.beside()
    def hears(self):
        try: d = self.door.recv(1 << 16)
        except OSError: d = b""
        if not d: self.leaves(); return
        self.b += d
        for channel, type, m in door.records(self.b):
            if channel == door.CONTROL:
                self.open = False                                       # a new line, or we are new: if Web is open there, it says so
                if type == door.HERE: self.talk.who(); self.films.line_begins()
                else: self.films.here(False)
            elif channel == CHANNEL:
                what = talk.heard(type, m)
                if what: self.safely(self.said, *what)
            elif channel == FILM: self.safely(self.films.asked, type, m)
        self.safely(self.sends)
    def safely(self, does, *values):
        """A fault of ours costs him this one thing: it is left out and written down, and Web goes on. When there is one after the other, Chrome starts anew (`falls`)."""
        try: return does(*values)
        except Gone: raise
        except No: return None                                          # it was not possible in this moment
        except Exception as e:
            now = time.monotonic(); self.faults = [t for t in self.faults if now < t + FAULTS] + [now]
            if len(self.faults) > MANY: self.faults = []; raise
            self.log(told(e))
    def send(self, type, m, channel=CHANNEL):
        """What is under way is limited (paper.py), and the socket holds more than that: this never waits long."""
        r = memoryview(door.record(channel, type, m))
        try:
            while self.door and r: r = r[self.door.send(r):]
        except OSError: self.leaves()

    # ---- what the Kindle says: about the paper at once, also while Chrome thinks; what he does in its turn ----
    def said(self, name, v):
        page = self.page
        if name in ("tap", "go", "do"): self.finger = time.monotonic()
        if name == "here": self.here(*v)
        elif name == "away": self.open = False; self.films.here(False, for_good=True)
        elif not page:
            if name == "go": self.kept = v[0], 0                        # Chrome is only starting: it begins there
        elif name == "got": page.paper.got(v[0])
        elif name == "at": page.at(*v)
        elif name == "want": self.logs_hole(page, *v); page.want(*v)
        elif name == "go": self.goes(v[0])
        elif name == "part": self.films.sees(*v)
        elif name == "player": self.films.wishes(*v)
        elif name in DEEDS: page.deeds.append((name, v))
    def here(self, version, dark, size, w, h, edition, place):
        shape = (min(max(w, 200), 2000), min(max(h, 200), 2000), min(max(size, 100), 500) / 100, bool(dark))
        self.open, self.reads = True, bool(edition); self.forgets(); self.films.here(True)
        if self.page:
            self.page.paper.here(edition); self.page.at(edition, place, 0, 0)      # he may have gone on while there was no line
            if shape != self.shape: self.page.deeds.append(("shape", shape))
        elif edition and self.kept[0]: self.kept = self.kept[0], place          # we are new, and he has gone on in what he had: we begin where he is
        self.shape = shape
    def forgets(self): self.told = self.layers = self.grabs = self.screens = self.marks = self.field = self.share = self.standing = False      # what the Kindle was told last. False: nothing, so all of it is new. standing: the sentence that stands in the place of the page
    def goes(self, words):
        to = address(words)
        if not to: self.talk.say("Only addresses of websites can be opened here."); return
        kept = [d for d in self.page.deeds if d[0] == "shape"]; self.page.deeds.clear(); self.page.deeds.extend([*kept, ("go", (to,))])

    # ---- what goes to him ----
    def sends(self):
        """All that is new, the most urgent first. Nothing in a shape that he does not have any more."""
        page = self.page
        if not (self.open and page and page.looks() == self.shape): return
        for s in self.engine.says + page.tab.says: self.talk.say(s)
        self.engine.says.clear(); page.tab.says.clear()
        paper, T, share = page.paper, self.talk, page.tab.progress()
        if page.tab.begun != self.begun: self.load = {"begun": time.monotonic()} if time.monotonic() < self.finger + LONG_AGO else None
        if page.tab.begun != self.begun: self.begun, self.share, self.slow_at = page.tab.begun, False, time.monotonic() + SLOW       # he waits for the end of this one, however soon it comes
        if share != self.share and (share == 100 or time.monotonic() > self.share_at + .2): self.share, self.share_at = share, time.monotonic(); T.loading(share)
        if page.tab.loading and not page.tab.answered and time.monotonic() > self.slow_at: self.slow_at = math.inf; self.talk.say("The website has not answered yet.")
        if self.field and self.field[1] and not page.field: self.field = page.written, None; T.field(page.written, False)      # also when another page is on its way: the keyboard closes
        if page.seen:                                                   # else he keeps what he sees until the next page shows something
            flags = page.back * T.BACK + page.forward * T.FORWARD + page.flat * T.FLAT + bool(page.readable) * T.BOOK
            now = paper.edition, paper.rows, round(page.tab.scale * 100), flags, page.address, page.title, page.tab.loading
            while paper.moved: T.moved(*paper.moved.pop(0))
            if now != self.told or page.goes: self.sends_page(now, *(page.goes or ("by", 0))); page.goes = None
            if paper.layer_lost: paper.layer_lost, self.layers = False, False
            self.sends_layers(); self.films.tells()
            if self.marks != page.marks or page.held: self.marks, page.held = page.marks, False; T.marked(*(page.marks or ()))
            if self.field != (page.written, page.field) or page.tapped: self.field = page.written, page.field; T.field(page.written, page.tapped, page.field); page.tapped = False
            while True:
                m = paper.next()
                if not m: break
                T.rows(paper.edition, 0, *m)
                if self.load and page.tab.answered: self.load.setdefault("first rows", time.monotonic())
            if self.load: self.logs_load(page)
        elif self.told and self.told[-1] != page.tab.loading: self.sends_page((*self.told[:-1], page.tab.loading), "by", 0)
    def logs_load(self, page):
        """How long he waits for a page, in one line: ms after his finger."""
        l, p = self.load, page.paper
        if page.tab.answered: l.setdefault("answer", time.monotonic())
        if "first rows" in l and all(r in p.painted and not p.due(r) for r in range(p.place, min(p.place + p.view, p.rows))):
            l["all in sight"] = time.monotonic(); self.load = None; self.log("a page, ms after his finger: " + ", ".join("%s %d" % (k, (t - self.finger) * 1000) for k, t in l.items()))
    def logs_hole(self, page, edition, first, to):
        """He stands in front of rows that he does not have. Why? Not more than once in a while."""
        p, now = page.paper, time.monotonic()
        if edition != p.edition or now < self.hole + 1: return
        self.hole = now; rows = range(max(0, first), min(to, p.rows)); flying = {r for _, _, some, _ in p.under_way for r in some or ()}; there = [r for r in rows if r in p.painted]
        self.log("he waits for %d rows, %d below the first he sees: %d not painted yet, %d under way (the first since %d ms, %d kB in all), %d painted and not sent, %d sent and not taken" % (len(rows), first - p.place, len(rows) - len(there), sum(r in flying for r in there), max((now - m[3] for m in p.under_way if set(m[2] or ()) & set(rows)), default=0) * 1000, sum(m[1] for m in p.under_way) >> 10, sum(p.due(r) and r not in flying for r in there), sum(not p.due(r) and r not in flying for r in there)))
    def sends_page(self, now, how, much):
        page = self.page; self.told = now; aside, page.aside = page.aside, None; edition, rows, size, flags, address, title, loading = now; self.talk.page(edition, rows, much, page.w, self.talk.STAYS if aside is None else aside, size, flags | loading * self.talk.UNDER_WAY | (how == "by") * self.talk.ALONG, address, title); self.standing = None
        if page.seen and page.tab.failed: self.talk.say(page.tab.failed, stays=True)
    def sends_layers(self):
        page, shapes = self.page, lambda all: [l[:5] for l in all]
        if self.layers is False or shapes(self.layers) != shapes(page.layers): self.talk.layers(page.layers)
        for i, l in enumerate(page.layers):
            had = self.layers[i].rows if self.layers and i < len(self.layers) and self.layers[i][3:5] == l[3:5] else [None] * l.h
            other = [r for r in range(l.h) if had[r] != l.rows[r]]
            if other: a, n = other[0], other[-1] - other[0] + 1; packed = fast.pack(b"".join(l.rows[a:a + n])); self.talk.rows(page.paper.edition, i + 1, page.paper.also(len(packed)), a, n, packed)
        self.layers = page.layers
        if self.grabs != page.others: self.grabs = page.others; self.talk.grabs(page.others)
        if self.screens != page.screens: self.screens = page.screens; self.talk.screens(*(page.screens or (0, 0)))

    # ---- what leaves Web: a book for the Kindle, a page for his computer ----
    def hands_over(self, kind, title, *rest):
        try:
            if kind == "book": language, address, body, pictures = rest; name = keep.clean(title[:100]) + ".epub"; keep.put(self.line, keep.FILE, name, epub.make(title, language, address, body, {n: (share, [data for _, data in all]) for n, (share, all) in pictures.items()})); self.talk.saved(name)
            else:
                address, seen, words, png = rest; _, picture = share.put(system.FILES, title, address, seen, words, png); self.talk.shared(title)
                try: system.to_clipboard(picture, "%s\n%s" % (title, address))
                except (OSError, subprocess.SubprocessError): self.log("The picture did not get into the clipboard.")
        except OSError as e: self.log("Not kept: %s" % e.strerror); self.talk.say("Your computer could not save this page.")

    # ---- his place, over a restart ----
    def saved(self):
        try:
            with open(os.path.join(self.state, "place.json")) as f: d = json.load(f); return str(d["address"]), int(d["place"])
        except (OSError, ValueError, KeyError, TypeError): return "", 0
    def keeps(self, at_once=False):
        now = (self.page.address, self.page.paper.place) if self.page and self.page.seen else self.kept
        if now != self.kept and (at_once or time.monotonic() > self.kept_at + KEEP): self.kept, self.kept_at = now, time.monotonic(); system.write(os.path.join(self.state, "place.json"), json.dumps({"address": now[0], "place": now[1]}).encode())

    # ---- the loop ----
    def turn(self, most=1.0):
        """One thing, or a wait of at most so long. Whatever goes wrong with one page, he can go on to others."""
        try:
            if not self.door: self.enters()
            if not self.engine and self.shape and time.monotonic() >= self.next_start: self.starts()
            if self.engine: self.works(most)
            elif self.door:
                if select.select([self.door], [], [], most)[0]: self.hears()
            else: time.sleep(min(most, .2))
        except Gone as e: self.falls("Chrome has gone: %s" % e)
        except Exception as e: self.falls(told(e))
    def works(self, most):
        self.engine.chrome.turn(0)                                      # what has come meanwhile may change what is next
        while self.page.things: self.hands_over(*self.page.things.pop(0))
        while self.engine.opened: self.page.opens(self.engine.opened.pop(0))
        due = self.safely(self.films.turn) or 0
        if self.open and self.safely(self.page.turn): self.safely(self.sends); return
        if not self.lock.still(): self.log("Chrome ends: he signs in."); self.stops(); return
        self.safely(self.sends); self.keeps(); self.engine.chrome.turn(min(most, due, self.page.due() if self.open else most))
    def falls(self, words):
        """Chrome has gone, or there is a fault of ours: it starts anew where he was. If it falls again soon, it is this page."""
        self.log(words); again, self.fell = self.page and time.monotonic() < self.fell + FAULTS, time.monotonic(); self.stops()
        if again: self.kept = "", 0; self.talk.say("This page cannot be shown.")
    def starts(self):
        w, h, scale, dark = self.shape; self.lock = signin.Profile(self.state)
        if not self.lock.mine: self.next_start = time.monotonic() + 1; self.waits("You are signing in on your computer. Web goes on when that window is closed."); return
        self.waits("Chrome is starting on your computer ...", not self.reads)      # (what he can read he keeps meanwhile)
        try: self.engine = Engine(os.path.join(self.state, "profile"), w, h, scale, self.keys, self.films.on); self.engine.shot, self.engine.film, self.engine.window = (lambda *a, does=does: self.safely(does, *a) for does in (self.films.shot, self.films.hears, self.films.window)); self.beside()
        except (Gone, OSError) as e: self.lock.ends(); self.log("Chrome does not start: %s" % e); self.next_start = time.monotonic() + AGAIN; self.waits("Chrome does not start on your computer. Web tries again."); return
        self.page = Page(self.engine.first, self.talk, w, h, dark, self.films); self.page.go(address(self.kept[0]) or "about:blank", self.kept[1])
    def stops(self):
        self.keeps(at_once=True)
        self.films.ends(); self.films.said_in.ends()
        if self.engine: self.engine.end(); self.lock.ends()
        self.engine = self.page = None
    def waits(self, words, stands=True):
        if self.open and self.standing != words: self.standing = words; self.talk.say(words, stays=stands)


def main(args):
    if args[:1] == ["signin"] and all(re.match(r"https?://", a) for a in args[1:]): return signin.window(system.STATE, args[1:])
    if args not in (["serve"], ["serve", "films"]): print(__doc__); return 2
    os.makedirs(system.STATE, 0o700, exist_ok=True); lock = open(os.path.join(system.STATE, "lock"), "w"); ends = []
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print("web is already running."); return 1
    for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, lambda *_: ends.append(1))
    web = Web(system.STATE, system.LINE, lambda words: print(words, flush=True), system.KEYS, "films" in args)      # no titles, no addresses
    try:
        while not ends: web.turn()
    finally: web.stops()
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
