"""One open film: its place, its clock, and its pictures on their way to the Kindle (DESIGN.md). It knows nothing about lists, addresses or the line: it is given a film and a
stream (source.py), a place on the glass, and three functions to speak with. A web page can use it in the same way."""
import collections, itertools, os, struct, subprocess, tempfile, time
import source
from dots import AS_FILMED, AUTO, Dots
from loop import kill, start
from sound import Sound
from system import Trouble

FILM, PICTURE, CLOCK = 1, 2, 3                    # to Ink, on the line
LEAST_ON_WAY, MOST_ON_WAY = 32 << 10, 192 << 10   # bytes that the Kindle has not confirmed: a quarter of a second on this line, so that the clock never waits long behind pictures
AHEAD = 8000                                      # ms of pictures it has in store at most
START, AGAIN, HOLE = 1000, 3000, 150              # ms in store: before it begins, before it goes on after a hole, and when a hole has come
LEAST = 5                                         # pictures a second: with fewer it is better to wait
NUMBERS = itertools.count(1)                      # of streams: no two in a row are the same, whoever plays
Place = collections.namedtuple("Place", "wide high turned fields rate room id")


class Player:
    """send(type, message): to Ink. changed(): `runs`, `notice`, `ended`, `failed` or `length` is another one now."""
    def __init__(self, loop, film, stream, place, at, send, changed, speed=1, mute=False, stops=0):
        self.loop, self.film, self.stream, self.place, self.send, self.tell = loop, film, stream, place, send, changed
        self.length, self.speed_now, self.mute_on, self.last_heard, self.stops = film["length"], speed, mute, None, stops
        self.wants, self.covered, self.filling, self.runs, self.ended, self.failed, self.notice = True, False, True, False, False, None, ""
        self.number, self.process, self.dots, self.pending, self.reads = 0, None, None, None, False
        self.base, self.since = at, None                                  # the clock: ms at the moment `since`; None: it stands
        self.errors = tempfile.TemporaryFile(); self.speed_of_line = 0
        self.sound = Sound(loop, stream, film["sound"], at, speed, mute, self.turn) if film["sound"] and stream["sound"] else None
        self.beat = loop.after(.25, self.beats)
        self.begin(at, START)

    # ---- the clock ----
    def at(self):
        t = self.base + ((time.monotonic() - self.since) * 1000 * self.speed_now if self.since is not None else 0)
        return min(t, self.length) if self.length else t
    def heard(self): return self.sound is not None and not self.sound.dead and not self.sound.ended
    def listen(self):
        """What the sound says about the place. While it begins, mpv names the place of what it has decoded, a fifth of a second too far; it is right once two answers fit each other."""
        if self.since is None or not self.heard() or not self.sound.place: return
        ms, then = self.sound.place; self.sound.place = None; old, self.last_heard = self.last_heard, (ms, then)
        if old and then > old[1] and abs((ms - old[0]) - (then - old[1]) * 1000 * self.speed_now) < 20 * max(1, self.speed_now): self.base, self.since = ms, then
    def say_clock(self):
        self.said = time.monotonic()
        self.send(CLOCK, struct.pack("<BBHIB", self.number, self.runs, round(self.speed_now * 100), int(max(0, self.at())), self.stops))

    # ---- his wishes ----
    def play(self):
        if self.ended: self.seek(0)
        self.wants = True; self.turn()
    def pause(self):
        """What stands on the glass then has its four fields from four moments: where it costs nothing he gets one whole picture instead, and the store behind it is full when he goes on.
        On a slow line it costs the seconds that are in store, and he would wait for them when he goes on."""
        ran, self.wants = self.runs, False; self.turn(); quick = self.mean * self.place.rate * START / 1000 < self.speed_of_line * .3
        if ran and quick and self.place.fields == 4 and not self.ended and not source.is_address(self.stream["picture"]): self.begin(self.at(), START)
    def cover(self, on): self.covered = on; self.turn()
    def seek(self, at):
        at = max(0, min(at, self.length - 1000 if self.length > 1000 else 0 if self.length else at)); self.stop(); self.ended = False
        if self.sound and not self.sound.dead: self.sound.seek(at)
        self.begin(at, START)
    def speed(self, v):
        at = self.at(); self.stop(); self.speed_now = v
        if self.sound and not self.sound.dead: self.sound.speed(v)
        self.begin(at, START)
    def mute(self, on):
        self.mute_on = on
        if self.sound and not self.sound.dead: self.sound.mute(on)
    def look(self, look): self.film["look"] = look; self.begin(self.at(), START)
    def moves(self, place): self.place = place; self.begin(self.at(), START)   # another rectangle, turned, or another way to show it
    def lost(self, number):
        if number == self.number: self.begin(self.at(), START)

    # ---- the pictures ----
    def begin(self, at, need):
        """Another stream, from this place on. It runs when enough is in store, the sound is ready, and he sees the first picture."""
        self.stop(); self.close_pictures(); self.base = at; self.number = next(NUMBERS) % 256
        (w, h), chain = source.place(self.film, self.place.wide, self.place.high, self.place.turned)
        self.dots = Dots(w, h, self.place.fields); self.turned_over = False
        self.first, self.taken, self.sent, self.share, self.over = at, 0, 0, 1.0, False       # taken: pictures from ffmpeg; sent: to the Kindle; share: of the part that goes
        self.step = 1000 / self.place.rate * self.speed_now                                   # ms of the film from picture to picture
        self.way, self.on_way, self.mean, self.store_to, self.idle, self.wait_since = collections.deque(), 0, self.dots.size / 4, at, True, time.monotonic()
        self.filling, self.need, self.grey, self.due, self.passed = True, need, bytearray(), 1.0, 0.0
        self.ahead = min(AHEAD * self.speed_now, self.place.room * 1024 / self.dots.size * .9 * self.step)
        self.need = min(self.need, self.ahead / 2)
        self.errors.seek(0); self.errors.truncate(); self.shown = 0
        self.process = start(source.pictures(self.stream, self.film, chain, at, self.place.rate, self.speed_now), stdout=subprocess.PIPE, stderr=self.errors)
        self.send(FILM, struct.pack("<BBBBHHI", self.number, self.place.fields, self.turned_over, 0, w, h, self.length))
        self.read(True); self.say_clock()
    def read(self, on):
        """Reads from ffmpeg, or lets it wait: then the pipe is full and it stands still."""
        if on == self.reads or (on and self.over): return
        self.reads = on
        if on: self.loop.read(self.process.stdout, self.comes)
        else: self.loop.forget(self.process.stdout)
    def comes(self):
        try: d = os.read(self.process.stdout.fileno(), self.dots.whole - len(self.grey))
        except BlockingIOError: return
        self.grey += d
        if not d: self.read(False); self.over = True; self.turn(); return
        if len(self.grey) == self.dots.whole: self.read(False); self.pump()
    def pump(self):
        """Sends the picture that is here, if the line and the store have room for it."""
        while len(self.grey) == self.dots.whole:
            ms = self.first + self.taken * self.step
            if self.on_way >= self.room_on_way() or ms - self.at() > self.ahead: return
            self.taken += 1; self.passed += 1000 / self.place.rate; self.due += self.share
            if self.due >= 1 or not self.sent:
                self.due = max(0, self.due - 1); turned = self.dots.take(bytes(self.grey), self.passed, AS_FILMED if self.film.get("look") == "film" else AUTO); self.passed = 0
                if turned != self.turned_over: self.turned_over = turned; self.tell()
                fields = range(self.place.fields) if not self.sent else [self.sent % self.place.fields]     # the first picture fills all fields, so that a still is whole at once
                for k in fields: self.put(k, ms)
            self.grey.clear(); self.read(True)
            if not self.reads: return
    def room_on_way(self): return max(LEAST_ON_WAY, min(MOST_ON_WAY, int(self.speed_of_line / 4))) if self.speed_of_line else LEAST_ON_WAY * 2
    def put(self, k, ms):
        packed = self.dots.field(k); m = struct.pack("<BBHII", self.number, k, 0, self.sent, int(ms)) + packed
        now = time.monotonic()
        if not self.way: self.busy_from = now
        self.way.append((self.sent, len(m), ms)); self.on_way += len(m); self.sent += 1; self.mean += (len(m) - self.mean) * .05
        self.send(PICTURE, m)
    def got(self, number, last, shown, left):
        """What the Kindle has. So we know how fast the line is: only while it had something to do all the time."""
        if number != self.number: return
        n = 0
        while self.way and self.way[0][0] <= last: _, size, self.store_to = self.way.popleft(); n += size
        self.on_way -= n; self.shown, self.left = shown, left; now = time.monotonic()
        if n >= 12288:
            fresh = n / max(.004, now - self.busy_from)
            self.speed_of_line = fresh if not self.speed_of_line else self.speed_of_line + (fresh - self.speed_of_line) * min(1, (now - self.busy_from) * 2)
        self.busy_from = now; self.adapt(); self.turn()
    def adapt(self):
        """One rule for the rate: what 80 % of the line carries, at the size of the last pictures; all of them while the Kindle has enough in store."""
        store = self.store_to - self.at(); all_of_them = self.speed_of_line * .8 / max(1, self.mean) / self.place.rate
        if store > min(3000, self.ahead * .6) or not self.speed_of_line: self.share = min(1, self.share + .02)
        else: self.share = max(LEAST / self.place.rate, min(1, all_of_them))
    def finished(self): return self.over and len(self.grey) < self.dots.whole and not self.way

    # ---- does it run? ----
    def stop(self):
        if self.runs: self.listen(); self.base, self.since, self.runs = self.at(), None, False; self.sound and not self.sound.dead and self.sound.pause(True)
    def go(self):
        self.runs, self.since, self.filling, self.last_heard = True, time.monotonic(), False, None
        if self.sound and not self.sound.dead: self.sound.pause(False)
    def turn(self):
        """Everything that may change whether it runs ends here."""
        if self.failed: return
        was, at = (self.runs, self.notice, self.ended, self.length), self.at(); now = time.monotonic()
        store = self.store_to - at; enough = store >= self.need or self.finished()
        if self.over and not self.sent and not self.ended: self.breaks(); return
        if self.over and self.length and self.sent and not self.way and self.store_to < self.length - 1500 and store < 1000 and self.net_broke(): return
        if self.runs:
            self.listen()
            if not self.wants or self.covered: self.stop()
            elif self.heard() and self.sound.hungry: self.stop(); self.filling, self.need = True, 0
            elif self.is_over(at): self.stop(); self.wants, self.ended = False, True; self.length = self.length or int(self.store_to); self.base = self.length
            elif store < HOLE and not self.finished(): self.stop(); self.filling, self.need, self.wait_since = True, min(AGAIN, self.ahead / 2), now
        elif self.wants and not self.covered and not self.ended:
            sound = not self.heard() or (self.sound.ready and not self.sound.hungry) or now - self.wait_since > 12
            seen = self.shown or now - self.wait_since > 5                      # the first picture is on the glass
            if enough and sound and seen and self.sent: self.go()
        late = not self.runs and self.filling and self.wants and not self.covered and now - self.wait_since > 1.5
        self.notice = "" if not late else "The connection is slow. The film goes on in a moment." if self.on_way else "Getting the film ..."
        if was[0] != self.runs or was[2] != self.ended: self.say_clock()
        if was != (self.runs, self.notice, self.ended, self.length): self.tell()
        self.pump()
    def is_over(self, at): return bool(self.length and at >= self.length - 40) or (self.finished() and at > self.store_to + 200 and not self.heard())
    def net_broke(self):
        """The pictures ended too early. From the net that is a fault (failed: whoever owns us may try it once more); a file ends there, unless its sound goes on."""
        if source.is_address(self.stream["picture"]): self.fail("The connection to the site has broken."); return True
        if not self.heard(): self.length = int(self.store_to + self.step)
        return False
    def breaks(self):
        """Not one picture came."""
        if self.first > 1000 and not source.is_address(self.stream["picture"]): self.length = int(self.first); self.stop(); self.ended, self.wants = True, False; self.say_clock(); self.tell()
        else: self.fail("The site did not give the film." if source.is_address(self.stream["picture"]) else "This film can't be read.")
    def fail(self, why): self.stop(); self.failed = why; self.tell()
    def complaint(self): self.errors.seek(0); return self.errors.read(4000).decode("utf-8", "replace")

    def beats(self):
        self.beat = self.loop.after(.25, self.beats)
        if self.runs and self.sound and not self.sound.dead: self.sound.ask()
        self.turn()
        if self.runs and time.monotonic() - self.said >= .5: self.say_clock()
    def close_pictures(self):
        if self.process: self.read(False); kill(self.process); self.process.stdout.close(); self.process = None
        if self.dots: self.dots.close(); self.dots = None
        self.reads = False
    def close(self):
        """Returns the place."""
        at = self.at(); self.failed = self.failed or "closed"; self.beat.cancel(); self.close_pictures()
        if self.sound: self.sound.close()
        self.errors.close(); return int(at)
