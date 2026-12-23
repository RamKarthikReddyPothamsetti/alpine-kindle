"""Both ends on 127.0.0.1 with a man in the middle. run.py PROGRAM FOLDER random N | crash [EVERY] | odd | flow | long SECONDS. Prints "N checks, M failed" last."""
import collections, multiprocessing, os, random, select, shutil, signal, socket, struct, subprocess, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.dont_write_bytecode = True
import keep, line
from line import CLIP, ASK, FILE, KEYS, FILM

PROGRAM, FAST = "", 10


class Quick:                                     # a clock that runs FAST times as fast, so that waiting for a new try takes no time
    def __getattr__(self, n): return getattr(time, n)
    def monotonic(self): return time.monotonic() * FAST


class Pretend:                                   # a computer with a clipboard that is a file, and nothing that pops up
    def __init__(self, path): self.path = path
    def copy(self, data):
        with open(self.path, "ab") as f: f.write(struct.pack("<I", len(data)) + data)
    def copies(self):
        out, d = [], open(self.path, "rb").read() if os.path.exists(self.path) else b""
        while len(d) >= 4: n = struct.unpack_from("<I", d)[0]; out.append(d[4:4 + n]); d = d[4 + n:]
        return out
    def picture(self, path, type, words): self.copy(b"picture " + os.path.basename(path).encode() + b"\n" + words.encode())
    def notify(self, *a): pass


class World:
    """The Kindle's end (a program), the computer's end (a fork of this one) and the way between them, which we hold in our hands."""
    def __init__(self, folder, seed, fast=FAST, rate=0, delay=0, rough=True):
        self.r, self.fast, self.rate, self.delay, self.rough, self.dir = random.Random(seed), fast, rate, delay, rough, folder
        shutil.rmtree(folder, ignore_errors=True)
        self.kstate, self.kfiles, self.cstate, self.cfiles, self.src = [os.path.join(folder, n) for n in ("ks", "kf", "cs", "cf", "src")]
        for d in (self.kstate, self.kfiles, self.cstate, self.cfiles, self.src): os.makedirs(d)
        self.system = Pretend(os.path.join(folder, "clipboard")); self.events, self.cevents = [], []
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.kport = s.getsockname()[1]; s.close()
        self.gate = socket.create_server(("127.0.0.1", 0)); self.gate.setblocking(False)
        self.pairs, self.k, self.c, self.stall, self.bad, self.cout = [], None, None, 0, [], -1
        self.start_k(); self.start_c()

    def start_k(self, die=None, tell=False):
        env = {**os.environ, **({"LINE_DIE_AT": str(die)} if die else {}), **({"PROGRESS": "1"} if tell else {})}
        for _ in range(50):
            self.k = subprocess.Popen([PROGRAM, str(self.kport), self.kstate, self.kfiles, str(self.fast)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
            if self.k.stdout.readline() == b"open\n": break
            self.k.wait(); time.sleep(.02)       # the port of the one we killed
        else: raise SystemExit("the Kindle's end does not start")
        os.set_blocking(self.k.stdout.fileno(), False); self.kbuf = b""
    def start_c(self, die=None, got=None):
        r, w = os.pipe(); r2, self.cin = os.pipe(); pid = os.fork()
        if not pid:
            try:
                os.close(r); os.close(self.cin)
                for p in self.pairs: [s.close() for s in p.socks]
                if self.fast != 1: line.time = keep.time = Quick()
                if die:
                    n = [0]
                    def step():
                        n[0] += 1
                        if n[0] == die: os._exit(9)
                    keep.step = step
                def event(what, c, **m): os.write(w, (" ".join([what, "%016x" % m.get("id", 0), str(c), m.get("name", "")]) + "\n").encode()) if what != "progress" else None
                l = line.Line(self.cstate, self.cfiles, self.system, event=event, ways="tcp:127.0.0.1:%d" % self.gate.getsockname()[1], ask=["/bin/cat", "question"], got=got(w) if got else lambda *a: None)
                self.child(l, r2); l.run()
            except BaseException as e:
                if not isinstance(e, (SystemExit, BrokenPipeError)): traceback.print_exc()
            finally: os._exit(0)
        os.close(w); os.close(r2); os.set_blocking(r, False); self.c, self.cout, self.cbuf = pid, r, b""
    def child(self, l, fd): pass
    def kill_k(self): self.k.kill(); self.k.wait(); self.pump(.001); self.k.stdout.close(); self.k.stdin.close(); self.k = None
    def kill_c(self): os.kill(self.c, signal.SIGKILL); os.waitpid(self.c, 0); self.pump(.001); os.close(self.cout); os.close(self.cin); self.cout = -1
    def cut(self):
        for p in self.pairs: p.close()
        self.pairs = []
    def close(self): self.kill_c(); self.kill_k(); self.cut(); self.gate.close()

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while True:
            now = time.monotonic(); self.pairs = [p for p in self.pairs if not p.over]
            kout = self.k.stdout.fileno() if self.k else -1; read = [f for f in (self.gate, kout, self.cout) if f != -1]
            for p in self.pairs: read += [s for i, s in enumerate(p.socks) if len(p.hold[i]) < 800]
            try: got = select.select(read, [], [], max(0, min(end - now, .0005 if any(p.hold[0] or p.hold[1] for p in self.pairs) else .02)))[0]
            except (OSError, ValueError): got = []
            now = time.monotonic()
            if self.gate in got: self.pairs.append(Pair(self, self.gate.accept()[0]))
            for p in self.pairs: p.move(got, now)
            self.kbuf = self.lines(kout, self.kbuf, self.kindle); self.cbuf = self.lines(self.cout, self.cbuf, self.computer)
            if now >= end: return
    def lines(self, fd, buf, to):
        try: d = os.read(fd, 1 << 16)
        except (BlockingIOError, ValueError, OSError): return buf
        *l, buf = (buf + d).split(b"\n")
        for x in l: to(x.decode())
        return buf
    def kindle(self, l):
        self.events.append(l); w = l.split(" ")
        if w[0] == "sent": self.must_be(int(w[1], 16), int(w[2]), True)
    def computer(self, l):
        self.cevents.append(l); w = l.split(" ")
        if w[0] == "sent": self.must_be(int(w[1], 16), int(w[2]), False)
    def must_be(self, id, c, from_kindle): pass
    def tell(self, s): self.k.stdin.write(s.encode() + b"\n"); self.k.stdin.flush()
    def until(self, true, seconds=30):
        end = time.monotonic() + seconds
        while not true():
            if time.monotonic() > end: return False
            self.pump(.004)
        return True


class Pair:                                      # one connection: bytes are held, cut in odd pieces, joined again, or let through at a given speed
    def __init__(self, w, a):
        self.w, self.over, self.hold, self.free = w, False, [collections.deque(), collections.deque()], [0, 0]
        try: b = socket.create_connection(("127.0.0.1", w.kport), 1)
        except OSError: a.close(); self.over = True; self.socks = []; return
        self.socks = [a, b]
        for s in self.socks: s.setblocking(False); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    def close(self): [s.close() for s in self.socks]; self.over = True
    def move(self, got, now):
        if self.over: return
        w = self.w
        for i, s in enumerate(self.socks):
            if s in got:
                try: d = s.recv(1 << 14)
                except BlockingIOError: d = None
                except OSError: d = b""
                if d == b"": self.close(); return
                while d:
                    n = w.r.choice((1, 2, 3, 5, 700, 4096, 1 << 14, 1 << 14, 1 << 14)) if w.rough else 1400          # as the network does
                    at = max(now, self.free[i]) + (len(d[:n]) / w.rate if w.rate else 0); self.free[i] = at
                    self.hold[i].append((at + w.delay + (w.r.random() * .003 if w.rough else 0), d[:n])); d = d[n:]
            out = b""
            while self.hold[i] and self.hold[i][0][0] <= now and now >= w.stall: out += self.hold[i].popleft()[1]
            if out:
                try: n = self.socks[1 - i].send(out)
                except BlockingIOError: n = 0
                except OSError: self.close(); return
                if n < len(out): self.hold[i].appendleft((0, out[n:]))


class Things(World):
    """Sends things both ways and knows what must have come."""
    def __init__(self, *a, **k): self.old, self.early, self.late = set(), set(), {}; super().__init__(*a, **k); self.n, self.want, self.maybe = 0, {}, {}
    def data(self, small=False):
        self.n += 1; size = self.r.choice((0, 1, 300, 4079, 4080, 4081, 20000) if small else (0, 1, 4080, 70000, 300000, 600000)); return (b"%d:" % self.n + self.r.randbytes(size)) if size else b"%d:" % self.n
    def send_k(self, c):
        d = self.data(c != FILE); path = "-"
        if c == FILE: path = os.path.join(self.src, "k%d.bin" % self.n); open(path, "wb").write(d); text, name = "-", "same.name.epub"
        elif c == ASK: d = d.hex().encode(); text, name = "-", "ask"; path = os.path.join(self.src, "k%d.ask" % self.n); open(path, "wb").write(b"question %d\n" % len(d) + d + b"picture *\n" + self.r.randbytes(self.r.choice((0, 9000, 200000))))
        else: d = d.hex().encode(); text, name = d.decode(), "clip"
        for _ in range(200):                     # 0: too busy just now, say it again
            at = len(self.events); self.tell("put %d %s %s %s" % (c, name, path, text)); ids = lambda: [int(e[3:], 16) for e in self.events[at:] if e.startswith("id ")]
            if not self.until(ids, 5): return
            if ids()[0]:                         # "kept" may have come in one breath with the number
                id = ids()[0]; (self.want if any(e.startswith("kept %016x" % id) for e in self.events[at:]) else self.maybe)[id] = (c, d, True); return
            self.pump(.01)
    def send_c(self, c):
        d = self.data(c != FILE)
        if c == FILE: p = os.path.join(self.src, "c%d.bin" % self.n); open(p, "wb").write(d); id = keep.put(self.cstate, FILE, "same.name.epub", path=p)
        else: id = keep.put(self.cstate, CLIP, "", d)
        self.want[id] = (c, d, False)
    def kindle(self, l):
        w = l.split(" ")
        if w[0] == "kept" and int(w[1], 16) in self.maybe: self.want[int(w[1], 16)] = self.maybe.pop(int(w[1], 16))
        if w[0] == "failed" and int(w[1], 16) not in self.late: self.bad.append(l)
        super().kindle(l)
    def files(self, d): return [open(os.path.join(d, n), "rb").read() for n in os.listdir(d) if not n.startswith(".line-")]
    def there(self, id):
        c, d, from_k = self.want.get(id) or self.maybe.get(id)
        if c == FILE: return self.files(self.cfiles if from_k else self.kfiles).count(d)
        if c == CLIP: return min(1, self.system.copies().count(d)) if from_k else 1
        return int(os.path.exists(os.path.join(self.cstate, "asks", "%016x.ask" % id)) or os.path.exists(os.path.join(self.cstate, "outbox", "%016x-4.thing" % (id | 1 << 63))) or os.path.exists(os.path.join(self.kstate, "answers", "%016x" % id)))
    def must_be(self, id, c, from_kindle):
        if id >> 63: return
        if id in self.old: return                # the word came after we had looked and cleaned up
        if id not in self.want and id not in self.maybe: self.early.add(id); return      # it can come in one breath with its number; check() looks
        if self.there(id) != 1: self.bad.append("said sent, is not there: %d" % c)
    def quiet(self):
        if any(n.endswith(".thing") for s in (self.kstate, self.cstate) for n in os.listdir(os.path.join(s, "outbox"))) or os.listdir(os.path.join(self.cstate, "asks")): return False
        return True
    def check(self):
        """What must be there is there once, nothing else is, and nothing half is left over."""
        bad = self.bad + ["sent, but nobody knows it" for i in self.early if i not in self.want and i not in self.old]; self.bad, self.early = [], set()
        for id, (c, d, from_k) in self.want.items():
            if c == ASK:
                p = os.path.join(self.kstate, "answers", "%016x" % id)
                if not os.path.exists(p) or open(p, "rb").read() != d: bad.append("no right answer")
            elif self.there(id) != 1: bad.append("channel %d: %d times" % (c, self.there(id)))
        for c, folder in ((True, self.cfiles), (False, self.kfiles)):
            know = [d for ch, d, k in [*self.want.values(), *self.maybe.values(), *self.late.values()] if ch == FILE and k == c]
            for f in self.files(folder):
                if f not in know: bad.append("a file nobody sent, or twice")
                else: know.remove(f)
            if any(n.startswith(".line-") for n in os.listdir(folder)): bad.append("a half file left over")
        clips = [(i, d) for i, (c, d, k) in self.want.items() if c == CLIP and not k]
        if clips and open(os.path.join(self.kstate, "clip"), "rb").read() != max(clips)[1]: bad.append("not the last text on the Kindle")
        return bad
    def forget(self):                            # begin anew, so that the check stays quick
        for d in (self.cfiles, self.kfiles, self.src, os.path.join(self.kstate, "answers")): [os.unlink(os.path.join(d, n)) for n in os.listdir(d)]
        if os.path.exists(self.system.path): os.unlink(self.system.path)
        self.old = {*self.want, *self.maybe}
        self.late.update(self.maybe)             # Ink was killed before it said "kept": its keeper may still have written it down, and it may come later, once, or not at all
        self.want, self.maybe, self.events, self.cevents = {}, {}, self.events[-3:], self.cevents[-3:]


def random_runs(a):
    folder, seed, n = a; w, bad, faults = Things(os.path.join(folder, "w%d" % seed), seed), [], collections.Counter()
    for run in range(n):
        try:
            for _ in range(w.r.randint(1, 4)):
                if w.r.random() < .5: w.send_k(w.r.choice((CLIP, ASK, FILE)))
                else: w.send_c(w.r.choice((CLIP, FILE)))
                w.pump(w.r.random() * .01)
            for _ in range(w.r.choice((0, 1, 1, 2, 3))):
                w.pump(w.r.random() ** 2 * .12); f = w.r.choice(("cut", "stall", "kindle", "computer")); faults[f] += 1
                if f == "cut": w.cut()
                elif f == "stall": w.stall = time.monotonic() + w.r.random() * .1
                elif f == "kindle": w.kill_k(); w.start_k()
                else: w.kill_c(); w.start_c()
            ok = w.until(w.quiet, 8); w.pump(.01)
            b = w.check() if ok else ["not finished: %s | %s | %s %s" % (os.listdir(w.kstate + "/outbox"), os.listdir(w.cstate + "/outbox"), w.events[-6:], w.cevents[-6:])]
        except Exception: b = [traceback.format_exc()]
        if b:
            bad.append("seed %d run %d: %s" % (seed, run, "; ".join(b[:3])))
            if len(bad) > 3: break
            w.kill_k(); w.kill_c(); w = Things(os.path.join(folder, "w%d" % seed), seed * 1000 + run)
        else: w.forget()
    size = [len(open(os.path.join(s, "done")).readlines()) for s in (w.kstate, w.cstate)]
    w.close(); return n, bad, faults, size


def crash_one(a):
    folder, side, at = a; w = Things(os.path.join(folder, "%s%d" % (side, at)), at); w.kill_k(); w.kill_c(); w.events, ended = [], False
    w.start_k(at if side == "kindle" else None); w.start_c(at if side == "computer" else None)
    w.r.choice = lambda s: s[-2] if len(s) == 6 else s[1] if len(s) == 3 else s[-1]        # a middling file each, the same in every try
    for c in (FILE, CLIP, ASK): w.send_k(c)
    w.send_c(FILE); w.send_c(CLIP); end = time.monotonic() + (3 if side == "kindle" else 15)
    while time.monotonic() < end and not w.quiet():
        w.pump(.005)
        if side == "computer" and not ended and os.waitpid(w.c, os.WNOHANG)[0]: ended = True; os.close(w.cout); os.close(w.cin); w.start_c()
    w.pump(.02)
    if side == "kindle": ended = sum(e.startswith("join") for e in w.events) > 1 or not w.quiet(); w.kill_k(); w.start_k()   # its keeper came back and ended at the same step again and again; now one that lives
    ok = w.until(w.quiet, 15); w.pump(.02); b = w.check() + ([] if ok else ["not finished"])
    w.close()
    return side, at, ended, b


def crash(folder, every=1):
    """Each end ends at its first, second, third ... step that touches the disk or the line, and starts again. Every step there is."""
    n, bad = 0, []
    with multiprocessing.get_context("fork").Pool(8) as p:
        for side in ("kindle", "computer"):
            for first in range(1, 2000, 24):
                r = p.map(crash_one, [(folder, side, at) for at in range(first + first // 24 % every, first + 24, every)], 1); n += sum(x[2] for x in r)
                bad += ["%s, step %d: %s" % (x[0], x[1], "; ".join(x[3])) for x in r if x[3]]
                if not any(x[2] for x in r): break
            print("crash: %s, all places up to %d" % (side, first - 1))
    return n, bad


def odd(folder):
    """What a disk and a person can do to a half file."""
    bad, n = [], 0
    for what in ("the beginning was lost with the power", "he changed the file meanwhile", "he changes it while it goes"):
        for from_k in (True, False):
            w = Things(os.path.join(folder, "o"), 5, rate=4e6, rough=False); src, to = os.path.join(w.src, "big"), w.cfiles if from_k else w.kfiles
            open(src, "wb").write(w.r.randbytes(900000))
            if from_k: w.tell("put 7 big %s -" % src)
            else: keep.put(w.cstate, FILE, "big", path=src)
            half = lambda: [os.path.join(to, f) for f in os.listdir(to) if f.startswith(".line-") and os.path.getsize(os.path.join(to, f)) > 300000]
            if not w.until(half, 10): bad.append(what + ": never half there"); w.close(); continue
            if not what.startswith("he changes"):
                w.kill_c() if from_k else w.kill_k()
                if what.startswith("the"): f = open(half()[0], "r+b"); f.seek(70000); f.write(bytes(5000)); f.close()
            if what.startswith("he"): f = open(src, "r+b"); f.seek(100); f.write(b"changed" * 20); f.close()
            if not what.startswith("he changes"): w.start_c() if from_k else w.start_k()
            n += 1; done = w.until(w.quiet, 20); w.pump(.05); got = w.files(to)
            if not done or got != [open(src, "rb").read()]: bad.append("%s, %s: %s" % (what, "from the Kindle" if from_k else "to the Kindle", "wrong" if done else "not finished"))
            w.close()
    w = Things(os.path.join(folder, "o"), 6); w.kill_c(); right = w.system.copy
    def no(data): raise OSError("no clipboard")
    w.system.copy = no; w.start_c(); w.tell("put 3 clip - hello"); w.until(lambda: any(e.startswith("waits") for e in w.events), 5); n += 1
    if any(e.startswith("sent") for e in w.events) or not any(e.startswith("waits") for e in w.events): bad.append("a clipboard that refuses, and still it says sent")
    w.close(); return n, bad


class Flow(World):
    def child(self, l, fd):                      # a film and a key, from inside the computer's end; orders come through a pipe
        import threading
        def run():
            film, stop, n = 0, False, 0
            while True:
                r = select.select([fd], [], [], .0005 if film else None)[0]
                if r:
                    o = os.read(fd, 1)
                    if o == b"f": film = 1
                    elif o == b"s": film = 0
                    elif o == b"k": l.say(KEYS, 1, struct.pack("<d", time.monotonic()))
                if film: l.say(FILM, 1, bytes(194000))
        threading.Thread(target=run, daemon=True).start()


def flow(folder, short=False):
    """A key goes there and back while a film goes as fast as it can: how much later does it come?"""
    n, bad = 0, []
    def got(w): return lambda c, t, d: os.write(w, b"key %f\n" % ((time.monotonic() - struct.unpack("<d", d)[0]) * 1e3)) if c == KEYS else None
    for name, rate, delay in (("fast cable, 5.7 MB/s", 5.7e6, .0005), ("Tailscale, 1.2 MB/s, 10 ms", 1.2e6, .005), ("weak, 0.4 MB/s, 40 ms", .4e6, .02))[1 if short else 0:2 if short else 3]:
        w = Flow(os.path.join(folder, "f"), 1, fast=1, rate=rate, delay=delay, rough=False); w.kill_c(); w.start_c(got=got)
        w.until(lambda: any(e.startswith("here") for e in w.events), 5)
        def keys(m):
            a = len(w.cevents)
            for i in range(m): os.write(w.cin, b"k"); w.pump(.031)
            w.pump(.4); return sorted(float(e[4:]) for e in w.cevents[a:] if e.startswith("key"))
        alone = keys(40)
        for slow in ("film as fast as it goes", "film nobody takes"):
            w.tell("slow %d" % (-1 if slow[5] == "a" else 0)); os.write(w.cin, b"f"); w.pump(1.5); w.tell("stat"); w.pump(.05); a = w.events[-1].split(); t = time.monotonic()
            many = keys(100); w.tell("stat"); w.pump(.05); b = w.events[-1].split(); mb = (int(b[1]) - int(a[1])) / (time.monotonic() - t) / 1e6
            os.write(w.cin, b"s"); w.tell("slow -1"); w.pump(1)
            mid = many[len(many) // 2] - alone[len(alone) // 2]; late = many[int(len(many) * .95)] - alone[len(alone) // 2]; n += 3
            print("flow: %s, %s: a key alone %.1f ms (worst %.1f), with it +%.1f (half of them), +%.1f (95 of 100), worst +%.1f; the film gets %.2f MB/s" % (name, slow, alone[len(alone) // 2], alone[-1], mid, late, many[-1] - alone[len(alone) // 2], mb))
            if len(many) != 100: bad.append("%s: %d keys of 100" % (name, len(many)))
            if late > 20: bad.append("%s, %s: a key comes %.1f ms later" % (name, slow, late))
            if slow[5] == "a" and mb < rate * .6 / 1e6: bad.append("%s: the film gets only %.2f MB/s" % (name, mb))
        w.close()
    return n, bad


def memory(pid): return int(subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], stdout=subprocess.PIPE).stdout or 0)
def long(folder, seconds):
    w, end, sizes, n = Things(os.path.join(folder, "l"), 7, rough=False), time.monotonic() + seconds, [], 0
    fds = lambda: [len(subprocess.run(["lsof", "-p", str(p)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.splitlines()) for p in (w.k.pid, w.c)]
    while time.monotonic() < end:
        for _ in range(20): w.send_k(w.r.choice((CLIP, ASK, FILE))); w.send_c(w.r.choice((CLIP, FILE))); n += 2
        if not n % 200: w.cut()
        if not w.until(lambda: w.quiet() and not w.maybe, 60): return 1, ["stuck after %d things" % n]
        w.pump(.01); b = w.check()
        if b: return 1, b
        w.forget(); sizes.append((memory(w.k.pid), memory(w.c), *[os.path.getsize(os.path.join(s, "done")) for s in (w.kstate, w.cstate)], *(fds() if not n % 200 or len(sizes) == 5 else (0, 0))))
    third, last = sizes[len(sizes) // 3], sizes[-1]; w.close(); bad = []
    print("long: %d things; memory KB, notes in bytes: after a third %s, at the end %s" % (n, third[:4], last[:4]))
    f = [s[4:] for s in sizes if s[4]]
    if last[0] > third[0] * 1.15 + 500 or last[1] > third[1] * 1.15 + 500: bad.append("memory grows")
    if max(max(s[2:4]) for s in sizes) > 9 * 512 * 60: bad.append("the notes grow")
    if f and (f[-1][0] > f[0][0] + 1 or f[-1][1] > f[0][1] + 1): bad.append("open files grow: %s" % f)
    return 3, bad


if __name__ == "__main__":
    PROGRAM, folder, what = sys.argv[1:4]
    if what == "random":
        n, cores = int(sys.argv[4]), max(2, min(10, (os.cpu_count() or 4) - 1)); seed = int(sys.argv[5]) if len(sys.argv) > 5 else 1
        with multiprocessing.get_context("fork").Pool(cores) as p: r = p.map(random_runs, [(folder, seed + i, n // cores + (i < n % cores)) for i in range(cores)])
        checks, bad = n, [b for x in r for b in x[1]]; print("random: %d runs, %s; lines in the notes at most %d" % (n, dict(sum((x[2] for x in r), collections.Counter())), max(max(x[3]) for x in r)))
    elif what == "crash": checks, bad = crash(folder, int(sys.argv[4]) if len(sys.argv) > 4 else 1)
    elif what == "odd": checks, bad = odd(folder)
    elif what == "flow": checks, bad = flow(folder, len(sys.argv) > 4)
    else: checks, bad = long(folder, float(sys.argv[4]))
    for b in bad: print("FAILED: " + b)
    print("%d checks, %d failed" % (checks, len(bad)))
