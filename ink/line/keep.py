"""The computer's keeper: everything that must not get lost. The same rules and the same files as keep.c, where they are explained; here without a second
process, because this disk is quick. `system` is mac.py or linux.py."""
import mimetypes, os, re, secrets, shutil, struct, subprocess, time, zlib

CLIP, ASK, FILE = 3, 4, 7
OFFER, HAVE, START, DATA, END, DONE, GONE = range(1, 8)
SAFE, NOBODY, FULL, AGAIN = range(4)
CHUNK, READ, SYNC_EVERY, REMEMBER, ROOM = 4096 - 16, 1 << 18, 4 << 20, 512, 1 << 16
OLD_CLIP = 600                                  # s: a text or a picture that waited longer may not take the place of what he copied here since: it only becomes a file
PAGE = ".parts"                                 # a file with this end is a page he sent: a note and its picture (PROTOCOL.md)
ENTRY = re.compile(r"([0-9a-f]{16})-(\d+)\.thing")
PART = re.compile(r"\.line-[0-9a-f]{16}\.part")


def step(): pass                                # the tests end us here


def new_id(): return int(time.time() * 1000) << 20 | secrets.randbits(20)


def folder_sync(path):
    fd = os.open(path, os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)


def write(path, data, mode=0o600):
    """Whole or not at all, and through to the disk."""
    new = path + ".new"
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
    except OSError:                             # a full disk: no half file stays
        if os.path.lexists(new): os.unlink(new)
        raise
    step(); os.replace(new, path); step(); folder_sync(os.path.dirname(path))


def put(state, channel, name, data=b"", path="", id=None):
    """Into the outbox; from here on it goes by itself. Any program may call this, also while nobody serves. Gives the id."""
    id = id or new_id()
    if "\n" in name + path: raise ValueError("a line break in a name")
    os.makedirs(os.path.join(state, "outbox"), mode=0o700, exist_ok=True)
    write(os.path.join(state, "outbox", "%016x-%d.thing" % (id, channel)), ("made %d\nname %s\npath %s\n\n" % (time.time(), name[:120], path)).encode() + data)
    return id


def clean(name):
    name = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', "_", name)[:120].rstrip(" .") or "unnamed"
    return "_" + name[1:] if name[0] == "." else name


def parts(data):
    """The parts of an ask or a page: `NAME LENGTH\\n` and the bytes, again and again; LENGTH * is the rest."""
    out, at = {}, 0
    while at < len(data):
        end = data.index(b"\n", at); name, _, n = data[at:end].decode().rpartition(" "); at = end + 1
        n = len(data) - at if n == "*" else int(n)
        if n < 0 or at + n > len(data) or not re.fullmatch(r"[a-z]{1,20}", name): raise ValueError("not an ask")
        out[name] = data[at:at + n]; at += n
    return out


class Leaving:
    def __init__(self): self.id, self.state, self.f, self.src, self.again, self.tries = 0, "idle", None, None, 0, 0
    def shut(self):
        for f in (self.f, self.src):
            if f: f.close()
        self.f = self.src = None; self.state = "idle"
    def read(self, at, n):
        if at < self.inline: self.f.seek(self.head + at); return self.f.read(min(n, self.inline - at))
        if not self.src: return b""
        self.src.seek(at - self.inline); return self.src.read(n)
    def later(self): self.shut(); self.tries += 1; self.again = time.monotonic() + min(30, .2 * 2 ** self.tries)


class Coming:
    def __init__(self): self.id, self.state, self.f = 0, "idle", None
    def drop(self):
        if self.f: self.f.close()
        self.f, self.state = None, "idle"


class Keeper:
    """say(channel, type, bytes) puts a frame on the line; queued(channel) tells how many bytes still wait there; event(what, channel, **more) is for whoever looks on."""
    def __init__(self, state, files, system, say, queued, event):
        self.state, self.files, self.system, self.say, self.queued, self.event = state, files, system, say, queued, event
        self.asks = os.path.join(state, "asks"); self.outbox = os.path.join(state, "outbox")
        self.failed = os.path.join(state, "failed")
        for d in (self.asks, self.outbox, self.failed): os.makedirs(d, mode=0o700, exist_ok=True)
        os.makedirs(files, exist_ok=True)
        self.is_up, self.looked, self.showing = False, {}, None
        self.out, self.into = {c: Leaving() for c in (CLIP, ASK, FILE)}, {c: Coming() for c in (CLIP, ASK, FILE)}
        for d in (self.asks, files):
            for e in os.scandir(d):
                if PART.fullmatch(e.name) and time.time() - e.stat().st_mtime > 14 * 86400: os.unlink(e.path)
        for e in os.scandir(self.asks):
            if e.name.endswith(".d"): shutil.rmtree(e.path, ignore_errors=True)       # we ended while an answer was being written
        for e in os.scandir(self.failed):
            if time.time() - e.stat().st_mtime > 86400: os.unlink(e.path)
        self.log = None; self.notes_open()

    # what is done
    def notes_open(self):
        path = os.path.join(self.state, "done")
        if self.log: self.log.close()
        self.done, self.half = [], {}
        try: raw = open(path, "rb").read()
        except FileNotFoundError: raw = b""
        *lines, torn = raw.split(b"\n")
        for l in lines:
            w, _, rest = l.decode("utf-8", "replace").partition(" ")
            if not re.match(r"[0-9a-f]{16}", rest): continue
            if w == "D": self.done.append(int(rest[:16], 16))
            elif w == "I": self.half.setdefault(int(rest[:16], 16), []).append(rest[17:])
        self.half = {k: v for k, v in list(self.half.items())[-8:] if k not in self.done}
        self.done = self.done[-REMEMBER:]; self.lines = len(lines)
        if torn or len(lines) > 4 * REMEMBER:
            write(path, "".join(["D %016x\n" % d for d in self.done] + ["I %016x %s\n" % (k, n) for k, v in self.half.items() for n in v]).encode()); self.lines = len(self.done)
        self.log = open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "ab")

    def note(self, what, id, name=""):
        step(); self.log.write(("%s %016x %s" % (what, id, name)).rstrip().encode() + b"\n"); self.log.flush(); os.fsync(self.log.fileno()); step(); self.lines += 1
        if what == "D": self.done = (self.done + [id])[-REMEMBER:]

    # the line comes and goes
    def up(self): self.down(); self.is_up = True; self.looked = {}
    def down(self):
        self.is_up = False
        for o in self.out.values(): o.shut(); o.again = o.tries = 0
        for c in self.into.values(): c.drop()

    def work(self):
        """One piece of each; True while there is more to do at once."""
        if not self.is_up: return False
        busy = False
        for c in (CLIP, ASK, FILE): busy |= self.come(c) | self.go(c)
        return busy

    # things that go
    def path(self, c, id): return os.path.join(self.outbox, "%016x-%d.thing" % (id, c))
    def gone(self, c, what):
        o = self.out[c]; step()
        if what == "failed": open(os.path.join(self.failed, "%016x" % o.id), "w").close()       # for who waits in another program
        try: os.unlink(self.path(c, o.id))
        except FileNotFoundError: pass
        folder_sync(self.outbox); step()
        self.event(what, c, id=o.id, name=o.name); o.shut(); o.tries = 0; self.looked.pop(c, None)

    def next(self, c):
        o, stamp = self.out[c], os.stat(self.outbox).st_mtime_ns
        if self.looked.get(c) == stamp and time.time_ns() - stamp > 2e9: return False       # nothing new; a fresh folder is always looked at: two changes can carry one time
        self.looked[c] = stamp
        ids = sorted(int(m[1], 16) for m in map(ENTRY.fullmatch, os.listdir(self.outbox)) if m and int(m[2]) == c)
        if not ids: return False
        if ids[0] != o.id: o.tries = 0
        o.id, o.name = ids[0], ""
        o.f = open(self.path(c, o.id), "rb"); head = o.f.read(4096)
        try:
            top = head[:head.index(b"\n\n")].decode(); made, name, path = (l.partition(" ")[2] for l in top.split("\n"))
            o.name, o.head, made = name, len(top.encode()) + 2, int(made)
        except ValueError: self.gone(c, "failed"); return True
        o.inline = o.size = os.fstat(o.f.fileno()).st_size - o.head
        if path:
            try: o.src = open(path, "rb"); o.stat = os.fstat(o.src.fileno()); o.size += o.stat.st_size
            except OSError: self.say(c, GONE, struct.pack("<Q", o.id)); self.gone(c, "failed"); return True
        o.state = "offered"
        self.say(c, OFFER, struct.pack("<QQI", o.id, o.size, max(0, int(time.time() - made))) + clean(name).encode()[:480]); return True

    def go(self, c):
        o = self.out[c]
        if o.state == "idle":
            if o.again and time.monotonic() < o.again: return False
            if o.again: self.looked.pop(c, None)
            o.again = 0; return self.next(c)
        if o.state == "checking":
            d = o.read(o.at, min(READ, o.upto - o.at)) if o.at < o.upto else b""
            if d: o.crc = zlib.crc32(d, o.crc); o.at += len(d); return True
            if o.at != o.upto or o.crc != o.want: o.at = o.crc = 0
            o.state = "sending"; self.say(c, START, struct.pack("<QQ", o.id, o.at)); return True
        if o.state != "sending" or self.queued(c) >= ROOM: return False
        if o.at < o.size:
            d = o.read(o.at, min(CHUNK, o.size - o.at))
            if not d: o.later(); return True
            step(); self.say(c, DATA, struct.pack("<QQ", o.id, o.at) + d); o.crc = zlib.crc32(d, o.crc); o.at += len(d)
            self.event("progress", c, id=o.id, name=o.name, done=o.at, size=o.size); return True
        if o.src:
            s = os.fstat(o.src.fileno())
            if (s.st_size, s.st_mtime_ns) != (o.stat.st_size, o.stat.st_mtime_ns): o.later(); return True
        o.state = "ended"; self.say(c, END, struct.pack("<QI", o.id, o.crc)); return False

    # things that come
    def part(self, c, id): return os.path.join(self.asks if c == ASK else self.files, ".line-%016x.part" % id)
    def reply(self, c, code): self.say(c, DONE, struct.pack("<QH", self.into[c].id, code))
    def come(self, c):
        t = self.into[c]
        if t.state != "checking": return False
        d = t.f.read(READ)
        if d: t.crc = zlib.crc32(d, t.crc); t.have += len(d); return True
        t.synced, t.state = t.have, "offered"
        self.say(c, HAVE, struct.pack("<QQI", t.id, t.have, t.crc)); return False

    def offered(self, c, d):
        t = self.into[c]; t.drop(); t.id, t.size, age = struct.unpack_from("<QQI", d); t.name = clean(d[20:].decode("utf-8", "replace")); t.crc = t.have = 0; t.age = age
        p = self.part(c, t.id)
        if t.id in self.done:                   # we may have ended just before a page's bundle was thrown away
            if os.path.lexists(p): os.unlink(p)
            self.reply(c, SAFE); return
        if not os.path.lexists(p):
            for n in self.half.get(t.id, ()):
                f = os.path.join(self.files, n)
                if os.path.isfile(f) and os.path.getsize(f) == t.size: folder_sync(self.files); self.landed(c, f); return
        try:
            t.f = open(os.open(p, os.O_RDWR | os.O_CREAT, 0o600), "r+b")
            size = os.fstat(t.f.fileno()).st_size
            if size > t.size: t.f.truncate(0); size = 0
            if shutil.disk_usage(self.files).free < t.size - size + (64 << 20): raise OSError("full")
        except OSError: self.reply(c, FULL); t.drop(); return
        t.state = "checking"

    def landed(self, c, path):
        t = self.into[c]; self.note("D", t.id); self.reply(c, SAFE); t.drop()
        if self.lines > 8 * REMEMBER: self.notes_open()
        self.event("got", c, id=t.id, name=t.name, path=path)

    def shows(self, path, words):
        """A fresh picture goes on the clipboard, too. The file is safe already: without a clipboard it is only a file."""
        type = mimetypes.guess_type(path)[0] or ""
        if self.into[FILE].age > OLD_CLIP or not type.startswith("image/"): return
        try: self.shown(); self.showing = self.system.picture(path, type, words)
        except (OSError, subprocess.SubprocessError): pass
    def shown(self):                            # what was copied last must win: the one before is finished first. It takes a fifth of a second
        p, self.showing = self.showing, None
        if p:
            try: p.wait(5)
            except subprocess.TimeoutExpired: p.kill(); p.wait()

    def page(self, p):
        """A page he sent, its bundle at `p`: the picture and the note get their names together, and the note says that of the picture. After a crash in the middle the same names are
        found again, so it is there once."""
        with open(p, "rb") as f: part = parts(f.read())
        t = self.into[FILE]; name, picture = clean(part["name"].decode("utf-8", "replace")), part.get("picture"); n = 0
        while True:
            n += 1; stem = os.path.join(self.files, name if n == 1 else "%s %d" % (name, n)); named = os.path.basename(stem)
            note = part["head"] + (b"- picture: %s.png\n" % named.encode() if picture else b"") + b"\n---\n\n" + part["body"]
            two = [(stem + ".png", picture)] * (picture is not None) + [(stem + ".md", note)]
            if not any(os.path.lexists(f) for f, _ in two): break
            if named in self.half.get(t.id, ()) and all(not os.path.lexists(f) or open(f, "rb").read() == d for f, d in two): break
        if named not in self.half.get(t.id, ()): self.note("I", t.id, named); self.half.setdefault(t.id, []).append(named)
        for f, d in two:
            if not os.path.lexists(f): write(f, d, 0o644)
        words = b"\n".join([part["head"].split(b"\n")[0][2:]] + [l[10:] for l in part["head"].split(b"\n") if l.startswith(b"- source: ")]).decode("utf-8", "replace")
        self.landed(FILE, stem + ".md"); os.unlink(p); self.half.pop(t.id, None)
        if picture: self.shows(stem + ".png", words)

    def land(self, c):
        t, p = self.into[c], self.part(c, self.into[c].id)
        try:
            t.f.flush(); os.fsync(t.f.fileno()); step()
            if c == CLIP and t.age <= OLD_CLIP:
                t.f.seek(0); self.shown(); self.system.copy(t.f.read()); step()                # twice the same text is the same clipboard
                os.unlink(p); self.landed(c, ""); return
            if c == FILE and t.name.endswith(PAGE):
                try: self.page(p); return
                except (ValueError, KeyError): pass                              # not one of ours: a file like any other
            if c == ASK: f = os.path.join(self.asks, "%016x.ask" % t.id)
            else:
                if c == CLIP: t.name = time.strftime("Copied %Y-%m-%d %H.%M.txt", time.localtime(time.time() - t.age))
                stem, dot = os.path.splitext(t.name); n = 1; f = os.path.join(self.files, t.name)
                while os.path.lexists(f): n += 1; f = os.path.join(self.files, "%s %d%s" % (stem, n, dot))
                self.note("I", t.id, os.path.basename(f)); self.half.setdefault(t.id, []).append(os.path.basename(f))
            os.chmod(p, 0o600 if c == ASK else 0o644); os.rename(p, f); step(); folder_sync(os.path.dirname(f)); self.landed(c, f); self.half.pop(t.id, None)
            if c == FILE: self.shows(f, os.path.basename(f))
        except (OSError, subprocess.SubprocessError): self.reply(c, FULL); t.drop()      # also: no clipboard to put it in. Not safe, so not "Copied"

    def hear(self, c, type, d):
        o, t = self.out[c], self.into[c]
        if len(d) < 8: return
        id = struct.unpack_from("<Q", d)[0]
        if type == OFFER and len(d) >= 20 and id: self.offered(c, d)
        elif type == HAVE and len(d) >= 20 and o.state == "offered" and id == o.id:
            _, o.upto, o.want = struct.unpack_from("<QQI", d); o.at = o.crc = 0; o.state = "checking"
            if o.upto > o.size: o.upto = 0
        elif type == DONE and len(d) >= 10 and o.state != "idle" and id == o.id:
            code = struct.unpack_from("<H", d, 8)[0]
            if code == SAFE: self.gone(c, "sent")
            elif code == NOBODY: self.gone(c, "failed")
            elif code == FULL: self.event("waits", c, id=o.id, name=o.name); o.shut(); o.again = time.monotonic() + 60
            else: o.later()
        elif id != t.id or t.state == "idle": return
        elif type == START and len(d) >= 16:
            if struct.unpack_from("<Q", d, 8)[0] != t.have: t.have = t.synced = t.crc = 0; t.f.truncate(0); t.f.seek(0)
            t.state = "sending"
        elif type == DATA and t.state == "sending" and struct.unpack_from("<Q", d, 8)[0] == t.have:
            d = d[16:]
            if t.have + len(d) > t.size: t.drop(); return
            step()
            try: t.f.write(d)
            except OSError: self.reply(c, FULL); t.drop(); return
            t.crc = zlib.crc32(d, t.crc); t.have += len(d)
            if t.have - t.synced >= SYNC_EVERY: t.f.flush(); os.fsync(t.f.fileno()); t.synced = t.have
            self.event("progress", c, id=id, name=t.name, done=t.have, size=t.size, coming=True)
        elif type == END and len(d) >= 12 and t.state == "sending":
            if t.have == t.size and struct.unpack_from("<I", d, 8)[0] == t.crc: self.land(c)
            else: t.f.truncate(0); self.reply(c, AGAIN); t.drop()
        elif type == GONE:
            t.drop()
            try: os.unlink(self.part(c, id))
            except FileNotFoundError: pass
