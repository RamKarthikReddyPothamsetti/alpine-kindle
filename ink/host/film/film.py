#!/usr/bin/env python3
"""Films for the Kindle (DESIGN.md).
  film serve          shows the films that he opens on the Kindle; one of these runs all the time, beside `line serve`
  film add SOURCE     puts a film into the list: a file, or an address
  film list           the list
  film remove ID      takes a film off the list; the file itself is never touched"""
import os, select, signal, socket, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "line"))
import door, dots, source, words
from loop import Loop
from player import Place, Player
from shelf import Shelf, begins_at
from system import FROM_KINDLE, LINE, STATE, Trouble

CHANNEL, SHELL = 6, 4
PLACE, GOT, LOST, COVER, STOP = 1, 2, 3, 4, 5                 # from Ink
APP = 32
FILM, WHOLE, PLAYS, WORDS, SAY, OVER = range(32, 38)          # to the app
KEEP, SPEEDS = 5, (50, 75, 100, 125, 150, 200)


class Opening:
    """From a film of the list, or a path, or an address, to (film, stream): done(film, stream) or done(Trouble, None). Whatever can take long is a program of its own."""
    def __init__(self, loop, shelf, film, done): self.loop, self.shelf, self.film, self.done, self.jobs, self.site = loop, shelf, film, done, [], None
    def begin(self):
        s = self.film["source"]
        if source.is_address(s): self.jobs.append(source.ask_site(self.loop, s, self.found)); return self
        if os.path.isfile(s): self.found(source.file_stream(s), None)
        else: self.loop.after(0, lambda: self.end(Trouble("The film is not on your computer any more.")))
        return self
    def found(self, stream, site):
        if not isinstance(stream, dict): return self.end(stream)
        self.stream, self.site = stream, site; self.jobs.append(source.probe(self.loop, stream, self.known))
    def known(self, film):
        if not isinstance(film, dict): return self.end(film)
        s = self.film["source"]
        if self.site: film.update(title=source.clean(self.site.get("title")), length=int((self.site.get("duration") or 0) * 1000) or film["length"], sound=int(bool(self.stream["sound"])))
        film["title"] = film["title"] or ("Film" if self.site else source.clean(os.path.splitext(os.path.basename(s))[0].replace("_", " "))) or "Film"
        self.film = {**self.film, **film}
        if "bars" in self.film or self.film["length"] < 2000: return self.kept(self.film.get("bars"))
        source.look_for_bars(self.loop, self.stream, self.film, self.kept)
    def kept(self, bars): self.film["bars"] = bars; self.film = self.shelf.put(self.film); self.end(self.film)
    def end(self, film):
        done, self.done = self.done, None
        if done: done(film, None if isinstance(film, Trouble) else self.stream)
    def stop(self): self.done = None; [j.stop() for j in self.jobs]


class Service:
    def __init__(self, loop, shelf, line, log):
        self.loop, self.shelf, self.line, self.log, self.place, self.player, self.opening, self.film, self.cues, self.door = loop, shelf, line, log, None, None, None, None, [], None
        self.speed, self.mute, self.covered, self.wants, self.again, self.jobs, self.b, self.stamp, self.told = 1.0, False, False, True, False, [], bytearray(), shelf.stamp(), None
        self.here = False; self.enters(); self.keeps()

    # ---- the line ----
    def enters(self):
        try: self.door = door.enter(self.line)
        except OSError: self.loop.after(1, self.enters); return
        self.b.clear(); self.loop.read(self.door, self.hears); self.door.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 20)
    def leaves(self):
        self.loop.forget(self.door); self.door.close(); self.door = None; self.away(); self.loop.after(1, self.enters)
    def hears(self):
        try: d = self.door.recv(1 << 16)
        except BlockingIOError: return
        except OSError: d = b""
        if not d: return self.leaves()
        self.b += d
        for channel, type, m in door.records(self.b):
            if channel == door.CONTROL: self.arrives() if type == door.HERE else self.away()
            elif channel == CHANNEL: self.asked(type, m)
    def send(self, type, m=b""):
        """The door never lets us wait long: what is on the way is limited by the player, and the socket holds more than that."""
        if not self.door or not self.here: return
        r = memoryview(door.record(CHANNEL, type, m))
        try:
            while r:
                try: r = r[self.door.send(r):]
                except BlockingIOError: select.select([], [self.door], [], 1)
        except OSError: self.loop.after(0, lambda: self.door and self.leaves())
    def tell(self, type, text): self.send(type, text.encode())
    stops = 0                                                 # his last stop, as Ink counts them
    def arrives(self): self.here, self.stops = True, 0; self.send(SHELL)     # Ink says PLACE again, if a film is there; then it goes on
    def away(self):
        """The line has gone: the film stands at its place, and nothing runs."""
        self.here = False
        if self.player: self.wants = self.player.wants; self.keep(self.player.close()); self.player = None
        self.place = None

    # ---- what Ink and the app say ----
    def asked(self, type, m):
        try:
            if type == PLACE: self.placed(*struct.unpack_from("<HHBBHHB", m))
            elif type == GOT and self.player: self.player.got(*struct.unpack_from("<BIII", m))
            elif type == LOST and self.player: self.player.lost(m[0])
            elif type == COVER:
                self.covered = bool(m[0])
                if self.player: self.player.cover(self.covered)
            elif type == STOP:
                self.stops = m[0]
                if self.player: self.player.stops = m[0]
                self.pause("")
            elif type >= APP:
                word, _, rest = m.decode("utf-8", "replace").partition(" ")
                if word in self.WISHES: self.WISHES[word](self, rest)
        except (struct.error, IndexError, ValueError): pass   # somebody spoke nonsense
        except Trouble as e: self.over(str(e))
    def placed(self, wide, high, turned, fields, rate, room, id):
        """Ink says it whenever it needs the pictures from anew, also when nothing has changed but the connection."""
        if wide and not (64 <= wide <= 2048 and 64 <= high <= 2048 and fields in (1, 4) and 10 <= rate <= 300 and room >= 256): return
        self.place = Place(wide, high, turned, fields, rate / 10, room, id) if wide else None
        if not self.place: self.close() if self.player else None
        elif self.player: self.player.moves(self.place)
        elif self.film: self.shows()

    def lists(self, _=""):
        self.stamp = self.shelf.stamp(); films = self.shelf.all()[:200]
        for f in films: self.tell(FILM, "%s\t%d\t%d\t%d\t%s" % (f["id"], f["length"], begins_at(f), f["seen"], source.clean(f["title"])))
        self.tell(WHOLE, str(len(films)))
    def opens(self, rest):
        """ID, or `ID still`: it stands at his place. The one that is open already goes on as it is."""
        id, _, still = rest.partition(" ")
        if self.film and self.film.get("id") == id and (self.player or self.opening or self.place):
            self.told = self.said = None
            if still: self.pause("")
            return self.changed() if self.player else None if self.opening else self.shows()
        self.close(); film = self.shelf.get(id)
        if not film: raise Trouble("This film is not in the list any more.")
        self.finds(film); self.wants = not still
    def given(self, rest):
        """A film that he opened in Files on the Kindle: NAME, a tab, its size."""
        self.close(); name, _, size = rest.partition("\t"); path = self.shelf.by_name(os.path.basename(name), int(size or 0), FROM_KINDLE)
        if not path: raise Trouble("This film is not on your computer yet. Share it in Files first, then open it here.")
        self.finds(next((f for f in self.shelf.all() if f["source"] == path), {"source": path}))
    def finds(self, film):
        self.wants, self.again = True, False; self.film = film; self.say("Getting the film ...")
        self.opening = Opening(self.loop, self.shelf, film, self.found).begin()
    def found(self, film, stream):
        site, self.opening = self.opening.site, None
        if isinstance(film, Trouble): return self.over(str(film))
        self.film, self.stream, self.at, self.cues, self.cue = film, stream, begins_at(film), [], None
        self.log("a film is open, %d s long" % (film["length"] // 1000)); self.finds_words(site); self.shows()
    def shows(self):
        if not self.place or self.opening or not self.film.get("id"): return
        self.told = None; self.player = Player(self.loop, self.film, self.stream, self.place, self.at, self.send, self.changed, self.speed, self.mute, self.stops)
        self.player.covered, self.player.wants = self.covered, self.wants; self.changed()
    def changed(self):
        p, f = self.player, self.film
        if not p: return
        if p.failed:
            why, address = p.failed, source.is_address(f["source"]); self.log("it failed: " + why)
            if address and not self.again: self.at = int(p.close()); self.player, self.again = None, True; self.opening = Opening(self.loop, self.shelf, f, self.fresh).begin(); return self.say("Getting the film ...")
            return self.over(why)
        if p.ended and not f["seen"]: f["seen"] = True; self.shelf.note(f["id"], seen=True); self.stamp = self.shelf.stamp()
        self.say(p.notice)
        now = "%s\t%d\t%s\t%d\t%d\t%s" % (f["id"], p.length, f["look"], p.turned_over, p.mute_on, source.clean(f["title"]))
        if now != self.told: self.told = now; self.tell(PLAYS, now)
    def fresh(self, film, stream):
        """The site has given new addresses for the same film."""
        self.opening = None
        if isinstance(film, Trouble): return self.over(str(film))
        self.stream = stream; self.shows()
    def say(self, text):
        if text != getattr(self, "said", ""): self.said = text; self.tell(SAY, text)
    def over(self, why): self.close(); self.tell(OVER, why)
    def close(self, _=""):
        if self.opening: self.opening.stop(); self.opening = None
        for j in self.jobs: j.stop()
        if self.player: self.keep(self.player.close())
        self.player, self.film, self.jobs, self.cues = None, None, [], []; self.say("")
    def keep(self, at):
        self.at = at
        if self.film and self.film.get("id"): self.shelf.note(self.film["id"], place=at); self.stamp = self.shelf.stamp()

    # ---- the words ----
    def finds_words(self, site):
        film, path = self.film, None if site else words.beside(self.film["source"])
        def came(text):
            if film is self.film and text: self.cues = words.parse(text); self.log("%d subtitles" % len(self.cues))
        if path:
            try: came(words.read(path))
            except OSError: pass
        elif site: self.jobs.append(source.site_texts(self.loop, site, came))
        else: self.jobs.append(source.texts(self.loop, self.stream, film, came))
        self.jobs = [j for j in self.jobs if j]
    def says_words(self):
        """The one that is on now. The app takes it away at its end by itself."""
        p, at = self.player, self.player.at(); now = next((c for c in self.cues if c[0] <= at + 300 and at < c[1]), None)
        if now != self.cue or p.number != self.cue_of: self.cue, self.cue_of = now, p.number; self.tell(WORDS, "%d %d %s" % now if now else "0 0 ")
    cue = cue_of = None

    def keeps(self):
        self.clock = getattr(self, "clock", 0) + 1; self.loop.after(.2, self.keeps); p = self.player
        if p: self.says_words()
        if p and p.runs and not self.clock % (KEEP * 5): self.keep(int(p.at()))
        elif not p and self.here and not self.clock % 5 and self.shelf.stamp() != self.stamp: self.lists()            # `film add` has put one there

    def with_player(what): return lambda self, rest: what(self.player, rest) if self.player else None
    def play(self, _): self.wants = True; self.player and self.player.play()
    def pause(self, _): self.wants = False; self.player and self.player.pause()
    def speeds(self, rest):
        if int(rest) in SPEEDS: self.speed = int(rest) / 100; self.player and self.player.speed(self.speed)
    def mutes(self, rest): self.mute = rest == "1"; self.player and (self.player.mute(self.mute), self.changed())
    def looks(self, rest):
        if self.player and rest in ("auto", "film"): self.shelf.note(self.film["id"], look=rest); self.stamp = self.shelf.stamp(); self.player.look(rest); self.changed()
    def forgets(self, id):
        if self.film and self.film.get("id") == id: self.close()
        self.shelf.remove(id); self.lists()
    WISHES = {"list": lists, "open": opens, "given": given, "close": close, "play": play, "pause": pause, "seek": with_player(lambda p, r: p.seek(int(r))), "speed": speeds, "mute": mutes, "look": looks, "forget": forgets}


def add(shelf, what):
    loop, got = Loop(), []
    if not source.is_address(what):
        what = os.path.realpath(os.path.expanduser(what))
        if not os.path.isfile(what): print("There is no such file."); return 1
    elif "://" not in what: what = "https://" + what
    Opening(loop, shelf, next((f for f in shelf.all() if f["source"] == what), {"source": what}), lambda film, _: got.append(film)).begin()
    while not got: loop.turn()
    if isinstance(got[0], Trouble): print(got[0]); return 1
    print("Added: " + got[0]["title"]); return 0


def main(args):
    shelf = Shelf(STATE)
    if args == ["serve"]:
        import fcntl
        lock = open(os.path.join(STATE, "lock"), "w")
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: print("film is already running."); return 1
        loop = Loop()
        for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, lambda *_: setattr(loop, "ending", True))           # first of all: the next step can take seconds
        dots.library(); service = Service(loop, shelf, LINE, lambda text: print(text, flush=True))      # no titles, no addresses
        loop.run(); service.close(); return 0
    if args[:1] == ["add"] and len(args) == 2: return add(shelf, args[1])
    if args == ["list"]:
        for f in shelf.all(): print("%s  %3d min  %-8s  %s" % (f["id"], (f["length"] + 30000) // 60000, "%d min" % (begins_at(f) // 60000) if begins_at(f) else "watched" if f["seen"] else "new", f["title"]))
        return 0
    if args[:1] == ["remove"] and len(args) == 2:
        gone = shelf.remove(args[1]); print("Removed: " + gone["title"] if gone else "There is no film with this number."); return not gone
    print(__doc__); return 2


if __name__ == "__main__":
    try: sys.exit(main(sys.argv[1:]))
    except Trouble as e: sys.exit(str(e))
