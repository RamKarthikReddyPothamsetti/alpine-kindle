#!/usr/bin/env python3
"""The computer's end of the one line to the Kindle (PROTOCOL.md). As a library: Line. As a program:
  line serve            keeps the line up; one of these runs all the time
  line copy [TEXT]      puts TEXT (or `-`: what comes in; or nothing: this computer's clipboard) into the Kindle's clipboard
  line send FILE ...    puts files on the Kindle
  line status           is the Kindle there, over which way
copy and send say "Copied" and "Sent" only when it is safe on the Kindle. Python 3.9 or newer, nothing else."""
import collections, fcntl, importlib, json, os, re, secrets, select, shlex, shutil, signal, socket, struct, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import door, keep, road

VERSION = OLDEST = 1
CONTROL, KEYS, STATE, CLIP, ASK, PAGE, FILM, FILE = range(8)
def asks(c, type): return c == KEYS and type in (4, 5)      # "does the page take keys?" and its answer: nobody uses the line for that, it may rest
HELLO, REFUSE, SEEN, GIVE, PING, CALM, MORE = 1, 2, 3, 4, 5, 6, 128
PIECE, STOP, TALK = 16, 17, 19                  # on ASK
RINGS = 3                                       # on STATE: a timer or an alarm rings; the text
CHUNK, FLOOR, TOP, CREDIT, OUT = 4096, 8192, 1 << 20, 65536, 16384
WEIGHT = {PAGE: 4, FILM: 4, FILE: 1}
THINGS = (CLIP, ASK, FILE)
NO, LOOKS = b"\x15", b"\x16"                      # in an answer: here it ends, and the rest says why; here Claude searches the web
ROOM = {KEYS: 1 << 16, STATE: 1 << 16, PAGE: 1 << 20, FILM: 1 << 20, ASK: 1 << 18}      # bytes that may wait here, per live channel
HEAD, BIG = struct.Struct("<HBB"), 1 << 22      # BIG: the longest message we put together
SYSTEM = os.environ.get("LINE_SYSTEM") or ("mac" if sys.platform == "darwin" else "linux")


LATE = 1.5                                      # s without an answer: then another way is made ready. The first that answers has the line
SILENT, PATIENT = 4, 12                         # s that a new way may say nothing: while nothing else works, the next one soon gets its turn; when all were tried, and beside a line that works, a slow one has its time
def credit(c): return CREDIT                    # what may be under way to us, per channel


class Conn:
    """One connection: frames, flow control, heartbeat. The rules are line.c's; the reasons stand there."""
    def __init__(self, way, sock, process, me, now, take_over=False):
        self.way, self.sock, self.process, self.ready, self.refused = way, sock, process, False, 0
        sock.setblocking(False)
        if sock.family == socket.AF_INET: sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.out, self.inn = bytearray(), bytearray()
        self.q, self.waiting = {c: collections.deque() for c in range(1, 8)}, [0] * 8
        self.sent, self.limit, self.taken, self.told = [0] * 16, [0] * 16, [0] * 16, [credit(c) for c in range(16)]
        self.probe, self.probed = 0, now
        self.vt, self.vt_now, self.begun = [0] * 8, 0, {}
        self.in_all = self.in_other = self.in_told = self.out_all = self.seen_all = 0
        self.window, self.calm, self.base, self.last, self.grew, self.cut, self.limited = 4 * FLOOR, False, -1, [9e9] * 3, -9e9, -9e9, False
        self.beat = 2                                                    # the pause until the next PING, as the Kindle was told
        self.rest = False                                                # the Kindle saves its battery: look in seldom
        self.marks, self.heard, self.spoke, self.used, self.born, self.rtt = collections.deque(), now, now, now, now, 0
        p = struct.pack("<4sHHQI16I4s", b"CHLK", VERSION, OLDEST, me, int(take_over), *[credit(c) for c in range(16)], b"\0" * 4)
        self.out += HEAD.pack(len(p), 0, HELLO) + p

    def close(self): road.end(self.sock, self.process)
    def late(self, now):
        """Something of ours has waited too long for its answer, and nothing else came either: the way may be dead."""
        return bool(self.marks) and now - self.marks[0][1] > LATE and now - self.heard > LATE

    # out
    def say(self, c, type, data):
        """Puts a message into the queue, in pieces of 4 KB at most."""
        for at in range(0, len(data) or 1, CHUNK):
            d = data[at:at + CHUNK]; self.q[c].append(HEAD.pack(len(d), c, type | (MORE if at + CHUNK < len(data) else 0)) + d); self.waiting[c] += len(d) + 4
    def control(self, type, data): self.out += HEAD.pack(len(data), 0, type) + data; self.out_all += 4 + len(data)

    def fill(self, now):
        if not self.ready: return
        asks, clean = False, False
        if self.limited and self.probe == 0 and now - self.probed > 10: self.probe = 1
        if self.in_other != self.in_told: self.control(SEEN, struct.pack("<Q", self.in_all)); self.in_told = self.in_other
        for c in range(1, 16):
            if self.taken[c] + credit(c) >= self.told[c] + credit(c) // 4: self.told[c] = self.taken[c] + credit(c); self.control(GIVE, struct.pack("<BQ", c, self.told[c])); asks = True
        beat = 30 if self.rest else 10 if now - self.used > 60 else 2        # nobody uses it, or the Kindle saves power: let its radio rest
        if now - self.spoke >= min(beat, self.beat): self.control(PING, struct.pack("<I", beat * 1000)); self.spoke = now; self.beat = beat; asks = True   # a longer pause is said before it is made
        while len(self.out) < OUT:
            best = 0
            for c in range(1, 8):
                if not self.q[c]: continue
                n = len(self.q[c][0])
                if self.sent[c] + n > self.limit[c]: continue
                way = self.out_all - self.seen_all
                if c >= CLIP and (way + n > self.window if not self.probe else self.probe == 2 or way > 256): self.limited = True; continue
                if c < PAGE: best = c; break
                self.vt[c] = max(self.vt[c], self.vt_now)
                if not best or self.vt[c] < self.vt[best]: best = c
            if not best: break
            if self.probe == 1 and best >= CLIP: self.probe, clean = 2, True
            f = self.q[best].popleft(); n = len(f); self.waiting[best] -= n; self.out += f; self.out_all += n; self.sent[best] += n; asks = True
            if best >= PAGE: self.vt_now = self.vt[best]; self.vt[best] += n * 4 // WEIGHT[best]
        if asks: self.marks.append((self.out_all, now, clean)); self.spoke = now

    def write(self, now):
        for _ in range(8):
            self.fill(now)
            while self.out:
                try: n = self.sock.send(self.out)
                except (BlockingIOError, InterruptedError): return
                except OSError as e:
                    if e.errno == 55: return      # macOS: no buffer just now
                    raise
                del self.out[:n]
            if self.out_all - self.seen_all >= self.window or not any(self.waiting): return

    def seen(self, all, now):
        if all > self.out_all or all < self.seen_all: return
        self.seen_all, r, clean = all, -1, False
        while self.marks and self.marks[0][0] <= all: _, at, k = self.marks.popleft(); clean |= k; r = (now - at) * 1e3
        if r < 0: return
        if self.base < 0 or r < self.base or clean: self.base = r
        if clean: self.probe, self.probed = 0, now
        self.last = [*self.last[1:], r]; self.rtt = r = min(self.last)
        if r - self.base > 10:
            if (now - self.cut) * 1e3 >= r: self.window = max(FLOOR, int(self.window * (self.base + 6) / r)); self.cut, self.calm = now, True
        elif r - self.base < 4 and self.limited and (now - self.grew) * 1e3 >= self.base:
            self.window = min(TOP, self.window + (max(2048, self.window // 16) if self.calm else self.window // 4)); self.grew, self.limited = now, False

    # in
    def read(self, now):
        """What came, as (channel, type, message). OSError or EOFError: it is over."""
        got = []
        for _ in range(4):
            try: d = self.sock.recv(1 << 16)
            except (BlockingIOError, InterruptedError): break
            if not d: raise EOFError
            self.inn += d; self.heard = now
        at, b = 0, self.inn
        while len(b) - at >= 4:
            n, c, type = HEAD.unpack_from(b, at)
            if len(b) - at < 4 + n: break
            d = bytes(b[at + 4:at + 4 + n]); at += 4 + n
            if not self.ready:
                if c == 0 and type == REFUSE and n >= 2: self.refused = d[0]; raise EOFError
                if c or type != HELLO or n < 88 or d[:4] != b"CHLK": raise EOFError
                version, oldest = struct.unpack_from("<HH", d, 4)
                if version < OLDEST or oldest > VERSION: self.refused = 1; raise EOFError
                self.limit = list(struct.unpack_from("<16I", d, 20)); self.address = d[84:88]; self.ready = True; self.spoke = -9e9; continue
            self.in_all += 4 + n
            if c or type != SEEN: self.in_other += 4 + n
            if c == 0:
                if type == SEEN and n >= 8: self.seen(struct.unpack_from("<Q", d)[0], now)
                elif type == CALM and n >= 1: self.rest = bool(d[0])
                elif type == GIVE and n >= 9 and d[0] < 16: self.limit[d[0]] = max(self.limit[d[0]], struct.unpack_from("<Q", d, 1)[0])
                continue
            if c >= 16: continue
            self.taken[c] += 4 + n
            if type & MORE or c in self.begun:
                m = self.begun.setdefault(c, bytearray()); m += d
                if len(m) > BIG: raise EOFError
                if type & MORE: continue
                d = bytes(self.begun.pop(c))
            got.append((c, type & 127, d))
        del b[:at]
        return got


def rings(system, channel, type, data):
    """A timer or an alarm rings on the Kindle: a sound and a small notice, nothing that opens a window. True when that was it."""
    if channel != STATE or type != RINGS: return False
    system.sound(); system.notify("InkOS", data.decode("utf-8", "replace"))
    return True


class Line:
    """The one line. got(channel, type, message) for live channels, event(what, channel, **more) for the rest; run() until stop(). All of it in one thread;
    say() and stop() may be called from others."""
    slow = False                                                       # all ways were tried in vain: from now on each gets more time
    def __init__(self, state, files, system, got=lambda *a: None, event=lambda *a, **k: None, ways=road.WAYS, ask=None, busy=lambda: False, take_over=False, port=road.PORT, talks=None):
        os.makedirs(state, mode=0o700, exist_ok=True)
        self.lock = open(os.path.join(state, "lock"), "w")
        try: fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: raise SystemExit("line is already running.")
        self.state, self.system, self.got, self.event, self.busy, self.take_over = state, system, got, event, busy, take_over
        self.me = self.identity(); self.live = self.trying = None
        self.keeper = keep.Keeper(state, files, system, lambda c, t, d: self.live.say(c, t, d), lambda c: self.live.waiting[c], event)
        self.wake_r, self.wake_w = os.pipe(); [os.set_blocking(f, False) for f in (self.wake_r, self.wake_w)]
        self.road, self.ending, self.mutex, self.outside = road.Road(state, ways, self.wake, port), False, threading.Lock(), collections.deque()
        self.next_look = self.tries = self.hurry = 0; self.skip, self.there, self.last, self.lost = set(), False, -9e9, time.monotonic()
        self.command = ask or [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "standin.py")]
        self.talks = talks                                             # of ../host/ask/talks.py, or None: nobody keeps any
        self.asking = None; self.ask_again = {}; self.next_news = 0

    def identity(self):
        p = os.path.join(self.state, "me")
        try: return int(open(p).read(), 16) or 1
        except (OSError, ValueError): n = secrets.randbits(63) | 1; keep.write(p, b"%x" % n); return n

    def wake(self):
        try: os.write(self.wake_w, b".")
        except BlockingIOError: pass
    def stop(self): self.ending = True; self.wake()
    def say(self, c, type, data):
        """A live message. False: no line, or too much is waiting already; a film leaves this picture out then, and nothing piles up."""
        with self.mutex:
            l = self.live
            if not l or c not in ROOM or not 0 < type < MORE or (c == ASK and type < 16) or l.waiting[c] + sum(len(d) for k, _, d in self.outside if k == c) + len(data) > ROOM[c]: return False
            self.outside.append((c, type, data))
        self.wake(); return True

    # the connection
    def drop(self, now):
        l, self.live = self.live, None
        if l: l.close(); self.keeper.down(); self.lost = now; self.next_look = now; self.tries = 0
        with self.mutex: self.outside.clear()
    def give_up(self, now, why):
        t, self.trying = self.trying, None; t.close()
        late = bool(self.live) and self.live.late(now)
        if self.live and not late: self.next_look = now + 10; return
        self.skip.add(t.way)                                        # another way may do better; when all were tried we begin again
        if late: return                                             # look() asks for the next one
        self.next_look = now; self.refused = t.refused
        if t.refused: self.event("refused", 0, why="versions" if t.refused == 1 else "another computer"); self.skip.clear(); self.next_look = now + 30
    def look(self, now):
        """Looks for a way, or for a better one: only while nothing live is under way, so that a change never costs him a key or a picture. When this one does
        not answer, any other one is better."""
        a, late = self.road.answer(), bool(self.live) and self.live.late(now)
        if a is not False:
            if a and (not self.live or late or (a[0][0] < self.live.way[0] and self.quiet(now))): self.trying = Conn(*a, self.me, now, self.take_over)
            else:
                if a: road.end(*a[1:])
                self.next_look = now + (10 if self.live else (.5, 1, 1, 1)[min(self.tries, 3)] if now - self.lost < 600 else 3)
                if self.skip: self.slow = True; self.next_look = now + min(30, 1 + self.tries)  # it is awake but nobody listens: each try costs it half a second of work
                self.tries += 1; self.skip.clear()
        if late and not self.trying and not self.road.asking and now >= self.hurry:
            self.hurry = now + 1; rank, host, _ = self.live.way
            self.road.ask(None, frozenset(self.skip | {(rank, host, a) for a in (None, self.road.remembered())})); return
        if self.trying or self.road.asking or now < self.next_look: return
        if self.live:
            if self.live.way[0] == 0 or not self.quiet(now): self.next_look = now + 3; return
            self.road.ask(self.live.way[0])
        else: self.road.ask(None, frozenset(self.skip))
    def quiet(self, now): return not self.busy() and now - self.last > 3 and not any(self.live.waiting[c] for c in (KEYS, PAGE, FILM))

    def turn(self, now):
        self.look(now)
        t, came = self.trying, []
        if t:
            try: came = t.read(now); t.write(now)      # its first things can come together with its HELLO
            except (OSError, EOFError): self.give_up(now, "closed")
            else:
                if t.ready:
                    old, self.live, self.trying = self.live, t, None
                    if old: old.close()
                    self.keeper.up(); self.skip.clear(); self.slow = False; self.tries = 0; self.next_look = now + 10; self.road.remember(t.address)
                    self.event("join", 0, way=t.way[1].split(":")[0], ms=round((now - t.born) * 1e3)); t.write(now)
                elif now - t.born > (PATIENT if self.slow or (self.live and not self.live.late(now)) else SILENT): self.give_up(now, "silent")
        l = self.live
        if l:
            try:
                for c, type, d in came + l.read(now):
                    if c in THINGS and type < 16: self.keeper.hear(c, type, d)
                    elif c == ASK: self.about(type, d)
                    elif c < 8: self.got(c, type, d)
                    if not asks(c, type): l.used = now; self.last = now if c in (KEYS, PAGE, FILM) else self.last
                with self.mutex: mine, self.outside = self.outside, collections.deque()
                for c, type, d in mine:
                    l.say(c, type, d)
                    if not asks(c, type): l.used = now; self.last = now if c in (KEYS, PAGE, FILM) else self.last
                for _ in range(8):
                    if not self.keeper.work(): break
                    l.used = now
                self.answer(now)
                l.write(time.monotonic())
                if now - l.heard > max(5, l.beat * 2.5) + 7: raise EOFError
            except (OSError, EOFError): self.drop(now)
        else: self.answer(now)
        if self.talks and self.live and now >= self.next_news:      # his account: a new number goes to the Kindle by itself
            self.next_news = now + 1; new = self.talks.usage.news()
            if new and self.live.waiting[ASK] < ROOM[ASK]: self.live.say(ASK, *new)
        there = bool(self.live) and now - self.live.heard < max(5, self.live.beat * 2.5) if self.live else self.there and now - self.lost < 5
        if there != self.there: self.there = there; self.event("here" if there else "away", 0)

    def run(self):
        while not self.ending:
            p = select.poll(); p.register(self.wake_r, select.POLLIN); l = self.live
            for c in (l, self.trying):
                if c: p.register(c.sock, select.POLLIN | (select.POLLOUT if c.out else 0))
            if self.asking: p.register(self.asking[1].stdout, select.POLLIN)
            busy = self.live and any(o.state in ("sending", "checking") for o in self.keeper.out.values()) and all(self.live.waiting[c] < keep.ROOM for c in THINGS) or any(t.state == "checking" for t in self.keeper.into.values())
            p.poll(0 if busy else 200)
            try: os.read(self.wake_r, 4096)
            except BlockingIOError: pass
            self.turn(time.monotonic())
        for c in (self.live, self.trying):
            if c: c.close()
        if self.asking: self.ends(self.asking[1])
        if self.talks: self.talks.usage.end()

    # asks: a program of its own answers, one after the other
    def ends(self, q):
        """It may write down what it has, and end what it has started."""
        q.terminate()
        try: q.wait(3)
        except subprocess.TimeoutExpired: q.kill(); q.wait()
        q.stdout.close()
    def about(self, type, d):
        """He says Stop, or wants to see his talks."""
        n = self.asking[0] if self.asking else ""
        if type == STOP:
            w = d.decode("latin-1") + ".ask"
            if w == n: self.asking[1].terminate(); self.asking[4] = True
            elif re.fullmatch(r"[0-9a-f]{16}\.ask", w) and os.path.exists(os.path.join(self.keeper.asks, w)): self.answered(w, NO + b"Stopped.")
            return
        if not self.talks: return
        back = self.talks.hear(type, d, n[:16])
        if back and self.live and self.live.waiting[ASK] < ROOM[ASK]: self.live.say(ASK, *back)
        if type == TALK and self.asking: self.asking[3] = 0      # and once more what has come of the answer so far
    def answer(self, now):
        if not self.asking:
            for n in sorted(os.listdir(self.keeper.asks)):
                if n.endswith(".ask") and now >= self.ask_again.get(n, (0, 0))[0]: break
            else: return
            path = os.path.join(self.keeper.asks, n); folder = path[:-4] + ".d"
            shutil.rmtree(folder, ignore_errors=True); os.mkdir(folder, 0o700)
            try:
                for name, data in keep.parts(open(path, "rb").read()).items(): open(os.path.join(folder, name), "wb").write(data)
                q = subprocess.Popen(self.command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     env={**os.environ, "ASK_TALKS": self.talks.folder} if self.talks else None)
            except (ValueError, OSError): self.answered(n, NO + b"Your computer couldn't read this question."); return
            os.set_blocking(q.stdout.fileno(), False); self.asking = [n, q, bytearray(), 0, False]; return
        n, q, text, said, stopped = self.asking
        try: d = os.read(q.stdout.fileno(), 1 << 16)
        except BlockingIOError: d = None
        if d: text += d
        end = len(text)
        if d != b"":
            while end > said and text[end - 1] & 0xC0 == 0x80: end -= 1       # not half a letter
            if end > said and text[end - 1] >= 0xC0: end -= 1
        for at in range(said, end, 4000):                                      # only to watch it grow; the whole answer comes as a thing
            if self.live and self.live.waiting[ASK] < ROOM[ASK]: self.live.say(ASK, PIECE, struct.pack("<QI", int(n[:16], 16), at) + bytes(text[at:min(end, at + 4000)]))
        self.asking[3] = end
        if d != b"": return
        bad = q.wait(); q.stdout.close(); self.asking = None; tries = self.ask_again.get(n, (0, 0))[1] + 1
        if bad and tries < 3 and not stopped: self.ask_again[n] = now + 5 * tries, tries; return
        self.answered(n, bytes(text) if not bad else bytes(text) + NO + b"Stopped." if stopped else NO + b"Your computer couldn't answer.")
    def answered(self, n, text):
        text = text.replace(LOOKS, b"")
        keep.put(self.state, ASK, n[:16], text, id=int(n[:16], 16) | 1 << 63)   # always the same id: answered twice after a crash, it arrives once
        keep.step(); os.unlink(os.path.join(self.keeper.asks, n)); shutil.rmtree(os.path.join(self.keeper.asks, n[:-4] + ".d"), ignore_errors=True); self.ask_again.pop(n, None)


def latest(files, path):
    """LATEST.md is always the newest note from the Kindle: an agent that knows nothing else finds it. The form of a note: PROTOCOL.md, "Notes"."""
    if not path.endswith(".md") or os.path.basename(path) == "LATEST.md": return
    with open(path, "rb") as f: note = f.read()
    if note.startswith(b"# ") and b"\n- kind: " in note[:2000]: keep.write(os.path.join(files, "LATEST.md"), note, 0o644)


def main(args):
    system = importlib.import_module(SYSTEM)
    state = os.environ.get("LINE_STATE") or system.STATE; files = os.environ.get("LINE_FILES") or os.path.expanduser("~/Kindle/From the Kindle")
    status, here = os.path.join(state, "status.json"), os.path.dirname(os.path.abspath(__file__))
    if args == ["serve"]:
        asks = os.path.join(here, "../host/ask"); sys.path.append(asks); import talks
        know, inside = {"there": False, "way": None}, None
        def event(what, c, **m):
            if what == "progress": return
            if what in ("here", "away", "join"):
                if inside: inside.here(what != "away")
                know.update(there=what != "away", since=time.time(), pid=os.getpid()); know.update(way=m["way"]) if what == "join" else None; keep.write(status, json.dumps(know).encode())
            if what == "got" and c == FILE: latest(files, m["path"]); system.notify("From the Kindle", os.path.basename(m["path"]))
            print(what, {CLIP: "text", ASK: "question", FILE: "file"}.get(c, ""), m.get("way", ""), flush=True)       # no names, no texts
        line = Line(state, files, system, got=lambda *m: rings(system, *m) or (inside.tell(*m) if inside else None), event=event, ways=os.environ.get("LINE_WAYS") or road.WAYS,
                    talks=talks.at_home(state),
                    ask=shlex.split(os.environ["LINE_ASK"]) if os.environ.get("LINE_ASK") else [sys.executable, os.path.join(asks, "answer.py")])
        inside = door.Door(state, line.say); event("away", 0)
        for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, lambda *_: line.stop())
        line.run(); event("away", 0); inside.close(); return 0
    if args == ["status"]:
        try: k = json.load(open(status)); os.kill(k["pid"], 0)
        except (OSError, ValueError, KeyError): print("not running (start it with: line serve)"); return 1
        print("the Kindle is there, over %s" % k["way"] if k["there"] else "no Kindle"); return 0 if k["there"] else 1
    if args[:1] == ["copy"] and len(args) < 3:
        data = args[1].encode() if len(args) == 2 and args[1] != "-" else sys.stdin.buffer.read() if len(args) == 2 else system.paste()
        if not data: print("nothing to copy"); return 1
        ids, word = [(CLIP, keep.put(state, CLIP, "", data))], "Copied"
    elif args[:1] == ["send"] and len(args) > 1:
        paths = [os.path.abspath(a) for a in args[1:]]
        for p in paths:
            if not os.path.isfile(p): print("not a file: " + p); return 1
        ids, word = [(FILE, keep.put(state, FILE, os.path.basename(p), path=p)) for p in paths], "Sent"
    else: print(__doc__); return 2
    left = lambda: [i for c, i in ids if os.path.exists(os.path.join(state, "outbox", "%016x-%d.thing" % (i, c)))]
    seen = time.monotonic()
    while left() and time.monotonic() - seen < float(os.environ.get("LINE_WAIT", 10)):      # s without a Kindle; while it is there we stay until the end
        time.sleep(.05)
        try: seen = time.monotonic() if json.load(open(status))["there"] else seen
        except (OSError, ValueError, KeyError): pass
    if left(): print("Waiting: it goes when the Kindle is there."); return 3
    failed = [i for _, i in ids if os.path.exists(os.path.join(state, "failed", "%016x" % i))]
    print("Not sent: %d of %d" % (len(failed), len(ids)) if failed else word); return 1 if failed else 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
