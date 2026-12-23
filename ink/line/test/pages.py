"""What the computer does with a page he sent (keep.py, `page`): pages.py FOLDER. The Kindle's end is played by hand, the clipboard is a list. Prints "N checks, M failed" last."""
import errno, os, random, shutil, struct, sys, zlib
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import keep
from keep import FILE, CLIP, OFFER, HAVE, START, DATA, END, DONE, SAFE, FULL
top = sys.argv[1]; checks = failed = 0


def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print("FAILED: " + what)


class Board: # the clipboard, and the program that fills it, which takes its time
    def __init__(self): self.has, self.under_way = [], 0
    def copy(self, d):
        ok(not self.under_way, "a picture that is still on its way to the clipboard is waited for"); self.has.append(d)
    def picture(self, path, type, words):
        ok(not self.under_way, "one picture after the other"); self.under_way += 1; board = self
        class Going:
            def wait(self, seconds): board.under_way -= 1; board.has.append((os.path.basename(path), type, words))
        return Going()


class End: # one start of the computer's end
    def __init__(self, folder, new=True):
        if new: shutil.rmtree(folder, ignore_errors=True)
        self.files = os.path.join(folder, "files"); self.said, self.got, self.board = [], [], Board()
        self.k = keep.Keeper(os.path.join(folder, "state"), self.files, self.board, lambda c, t, d: self.said.append((c, t, d)), lambda c: 0, lambda what, c, **m: self.got.append((what, m.get("path"))))
        self.k.up()
    def takes(self, id, name, data, age=0, c=FILE): # as keep.c sends it; the answer
        self.said.clear(); self.k.hear(c, OFFER, struct.pack("<QQI", id, len(data), age) + name.encode())
        for _ in range(9): self.k.work()
        for _, t, d in list(self.said):
            if t == HAVE:
                have = struct.unpack_from("<Q", d, 8)[0]; have = have if zlib.crc32(data[:have]) == struct.unpack_from("<I", d, 16)[0] else 0
                self.k.hear(c, START, struct.pack("<QQ", id, have))
                for at in range(have, len(data), 4000): self.k.hear(c, DATA, struct.pack("<QQ", id, at) + data[at:at + 4000])
                self.k.hear(c, END, struct.pack("<QI", id, zlib.crc32(data)))
        return next((struct.unpack_from("<H", d, 8)[0] for _, t, d in self.said if t == DONE), None)
    def there(self): return sorted(os.listdir(self.files))
    def read(self, name): return open(os.path.join(self.files, name), "rb").read()


def bundle(name, body=b"Words.\n", picture=b"dots", title="The ferry", source="/books/a.pdf, page 3"):
    part = lambda n, d: b"%s %d\n%s" % (n, len(d), d); head = ("# %s\n\n- kind: page\n- app: Books\n- source: %s\n- time: 2026-01-02 03:04\n" % (title, source)).encode()
    return part(b"name", name.encode()) + part(b"head", head) + part(b"body", body) + (b"picture *\n" + picture if picture is not None else b"")


NAME, id = "2026-01-02 03.04 The ferry", 1 << 40; at = os.path.join(top, "a"); e = End(at)
ok(e.takes(id, "page.parts", bundle(NAME)) == SAFE and e.there() == [NAME + ".md", NAME + ".png"], "a note and its picture: %s" % e.there())
ok(e.read(NAME + ".md") == ("# The ferry\n\n- kind: page\n- app: Books\n- source: /books/a.pdf, page 3\n- time: 2026-01-02 03:04\n- picture: %s.png\n\n---\n\nWords.\n" % NAME).encode() and e.read(NAME + ".png") == b"dots", "the note names the picture: %r" % e.read(NAME + ".md"))
e.k.shown(); ok(e.board.has == [(NAME + ".png", "image/png", "The ferry\n/books/a.pdf, page 3")], "the clipboard: %s" % e.board.has); ok(e.got[-1] == ("got", os.path.join(e.files, NAME + ".md")), "what is told of is the note")
ok(e.takes(id, "page.parts", bundle(NAME)) == SAFE and len(e.there()) == 2, "the same one again is not there twice")
ok(e.takes(id + 1, "page.parts", bundle(NAME, b"Others.\n")) == SAFE and b"- picture: %s 2.png" % NAME.encode() in e.read(NAME + " 2.md") and e.read(NAME + ".md").endswith(b"Words.\n"), "a name that is taken: %s" % e.there())
open(os.path.join(e.files, NAME + " 3.png"), "w").write("his own"); ok(e.takes(id + 2, "page.parts", bundle(NAME)) == SAFE and e.read(NAME + " 3.png") == b"his own" and NAME + " 4.md" in e.there() and NAME + " 3.md" not in e.there(), "a name of which only the picture is taken")
ok(e.takes(id + 3, "page.parts", bundle("No picture", picture=None)) == SAFE and b"picture" not in e.read("No picture.md") and "No picture.png" not in e.there(), "one without a picture")
e.k.shown(); n = len(e.board.has); ok(n == 3, "three pictures were on the clipboard, one after the other")
ok(e.takes(id + 4, "page.parts", bundle("Old"), age=keep.OLD_CLIP + 1) == SAFE and "Old.png" in e.there(), "one that waited long comes"); e.k.shown(); ok(len(e.board.has) == n, "but leaves the clipboard alone")
ok(e.takes(id + 5, "photo.png", b"a picture") == SAFE and e.takes(id + 6, "list.txt", b"no picture") == SAFE, "files"); ok(e.takes(id + 7, "Copied", b"words", c=CLIP) == SAFE and e.board.has[n:] == [("photo.png", "image/png", "photo.png"), b"words"], "a shared picture goes there, too, and what he copied after it wins: %s" % e.board.has[n:])
for i, d in enumerate((b"no bundle at all", b"", b"name 5\nab", b"name 1\nx", bundle("Torn")[:60], b"head 99999999999\nx", os.urandom(500))): ok(e.takes(id + 10 + i, "odd%d.parts" % i, d) == SAFE and e.read("odd%d.parts" % i) == d, "a file that only has that name is a file: %r" % d[:20])
ok(e.takes(id + 30, "page.parts", bundle("../../out/side")) == SAFE and e.takes(id + 31, "page.parts", bundle(".hidden")) == SAFE and not os.path.exists(os.path.join(top, "out")) and "_hidden.md" in e.there(), "no name leads out of the folder: %s" % e.there())
def no(*a): raise FileNotFoundError("no such program")
e.board.picture = no; ok(e.takes(id + 32, "page.parts", bundle("No board")) == SAFE and "No board.png" in e.there(), "a computer without a clipboard: a file, and no fault"); ok(not [f for f in e.there() if f.startswith(".line") or f.endswith(".new")], "nothing half stays")

# a full disk at every moment: it is not safe, nothing half can be seen, and later it comes once
real = os.fsync; full = 0
for n in range(1, 60):
    e = End(at); count = [0]
    def sync(fd):
        count[0] += 1
        if count[0] == n: raise OSError(errno.ENOSPC, "full")
        real(fd)
    e.said.clear(); os.fsync = sync
    try: r = e.takes(id, "page.parts", bundle(NAME))
    except OSError: r = "ends" # the notes of the line itself: the program ends and begins anew
    os.fsync = real
    if count[0] < n: break
    full += 1; ok(r in (FULL, "ends") and not [f for f in e.there() if f.endswith(".new")], "full at %d: it says so: %s %s" % (n, r, e.there()))
    e = End(at, False); ok(e.takes(id, "page.parts", bundle(NAME)) == SAFE and e.there() == [NAME + ".md", NAME + ".png"], "full at %d, then room: there once: %s" % (n, e.there()))
ok(full > 4, "there were such moments: %d" % full)

# the computer goes off at every step, twice
r = random.Random(); seed = r.randrange(1 << 30); r.seed(seed); steps = 0
for n in range(1, 80):
    shutil.rmtree(at, ignore_errors=True); gone = []
    for die in (n, r.randrange(1, 12)):
        pid = os.fork()
        if not pid:
            left = [die]
            def step():
                left[0] -= 1
                if not left[0]: os._exit(9)
            keep.step = step; End(at, False).takes(id, "page.parts", bundle(NAME)); os._exit(0)
        gone.append(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
    e = End(at, False); ok(e.takes(id, "page.parts", bundle(NAME)) == SAFE and [f for f in e.there() if f[0] != "."] == [NAME + ".md", NAME + ".png"] and e.read(NAME + ".md").endswith(b"Words.\n") and e.read(NAME + ".png") == b"dots", "off at step %d (seed %d): there once: %s" % (n, seed, e.there()))
    ok(not [f for f in e.there() if f[0] == "." or f.endswith(".new")], "off at step %d: nothing half stays: %s" % (n, e.there()))
    if not gone[0]: break
    steps += 1
ok(steps > 6, "there were such steps: %d" % steps)
shutil.rmtree(top, ignore_errors=True); print("%d checks, %d failed" % (checks, failed))
