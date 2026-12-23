"""The Kindle's end against a computer that is newer, older, somebody else, or talks nonsense. wire.py PROGRAM FOLDER"""
import os, random, shutil, socket, struct, subprocess, sys, time
PROGRAM, d = sys.argv[1:3]; checks = failed = 0
def check(what, ok):
    global checks, failed
    checks += 1; failed += not ok
    if not ok: print("FAILED: " + what)
s = socket.create_server(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); shutil.rmtree(d, ignore_errors=True); os.makedirs(d + "/s"); os.makedirs(d + "/f")
k = subprocess.Popen([PROGRAM, str(port), d + "/s", d + "/f"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=dict(os.environ, LINE_LINK=d + "/link")); k.stdout.readline(); os.set_blocking(k.stdout.fileno(), False)
frame = lambda c, t, b=b"": struct.pack("<HBB", len(b), c, t) + b
hello = lambda me=5, version=1, oldest=1, flags=0, more=b"", magic=b"CHLK": frame(0, 1, struct.pack("<4sHHQI16I4s", magic, version, oldest, me, flags, *[65536] * 16, b"\0" * 4) + more)
class C:
    def __init__(self, first=None): self.s = socket.create_connection(("127.0.0.1", port)); self.s.settimeout(3); self.b = b""; first and self.s.sendall(first)
    def next(self):
        try:
            while len(self.b) < 4 or len(self.b) < 4 + struct.unpack_from("<H", self.b)[0]:
                x = self.s.recv(65536)
                if not x: return None
                self.b += x
        except (socket.timeout, ConnectionError): return None
        n, c, t = struct.unpack_from("<HBB", self.b); m = self.b[4:4 + n]; self.b = self.b[4 + n:]; return c, t, m
    def key(self, text):      # sends a key; it must come back
        self.s.sendall(frame(1, 1, text))
        while True:
            m = self.next()
            if m is None or (m[0] == 1 and m[2] == text): return m is not None
stamp = lambda: os.stat(d + "/link").st_mtime if os.path.exists(d + "/link") else 0
age = lambda: time.time() - stamp() if stamp() else 1e9
said = lambda: (time.sleep(.15), (k.stdout.read() or b"").decode("utf-8", "replace"))[1]

a = C(hello()); m = a.next(); check("it answers a HELLO", m and m[:2] == (0, 1) and m[2][:4] == b"CHLK"); check("a key comes back", a.key(b"x"))
time.sleep(.3); check("while the computer is there the file for the programs that only look is fresh", age() < 2.5)
for i in range(3): time.sleep(1.2); a.key(b"beat")
check("and stays fresh, for as long as it is there (never older than 3 s)", age() < 3)
a.s.sendall(frame(1, 77, b"type nobody knows") + frame(12, 3, b"channel nobody knows" * 40) + frame(200, 9, b"number too high") + frame(0, 99, b"new control word") + frame(9, 1, bytes(65535)) + frame(5, 2, bytes(60000)))
check("what it does not know is skipped, long frames too", a.key(b"still here"))
for i in range(40): a.s.sendall(frame(12, 3, bytes(4000)))
given = 0
while given < 200000 and (m := a.next()):
    if m[:2] == (0, 4) and m[2][0] == 12: given = struct.unpack_from("<Q", m[2], 1)[0]
check("an unknown channel gets its credit back, or a newer computer would stand still", given >= 200000)
b = C(hello(me=6)); m = b.next(); check("another computer is told to wait while one is there", m == (0, 2, b"\2\0")); check("and the first goes on", a.key(b"mine"))
b = C(hello(me=6, flags=1)); check("unless he wants it", (b.next() or [0, 0])[1] == 1); check("then the first is hung up", not a.key(b"no"))
c = C(hello(me=6)); check("the same computer over a new way is taken at once", (c.next() or [0, 0])[1] == 1 and c.key(b"new way")); said()
v = C(hello(me=6, version=9, oldest=9)); check("a computer that is too new is told so", v.next() == (0, 2, b"\1\0")); check("and Ink hears it", "other" in said()); check("the line stands", c.key(b"stands"))
v = C(hello(me=6, version=9, oldest=1, more=b"something newer")); check("a newer one that still knows us is taken, with a longer HELLO", (v.next() or [0, 0])[1] == 1 and v.key(b"newer")); c = v
for junk in (b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n" + b"x" * 600, hello(magic=b"NOPE"), frame(0, 1, b"short"), b"\0"):
    j = C(junk); j.s.settimeout(7); check("nonsense is hung up", j.next() is None)
check("and disturbs nobody", c.key(b"calm"))
r = random.Random(3)
for i in range(60):                                      # a computer gone mad: true HELLO, then anything
    m = C(hello(me=6)); m.next(); out = b""
    for _ in range(40): out += frame(r.choice((0, 3, 4, 7, 7, 6, 5)), r.randrange(256), r.randbytes(r.choice((0, 7, 8, 9, 10, 16, 17, 20, 24, 100, 4096))))
    try: m.s.sendall(out + b"".join(frame(7, t, x) for i, n in ((r.randrange(1, 1 << 63), r.randbytes(12)),) for t, x in ((1, struct.pack("<QQI", i, 0, 0) + n), (3, struct.pack("<QQ", i, 0)), (5, struct.pack("<QI", i, 0)))))
    except OSError: pass
    m.s.close()
z = C(hello(me=6)); check("a mad computer does not bring it down", (z.next() or [0, 0])[1] == 1 and z.key(b"alive") and k.poll() is None)
names = os.listdir(os.fsencode(d) + b"/f"); check("no name on the disk is broken", all(n.decode("utf-8", "strict") and b"\n" not in n for n in names))
said(); k.stdin.write(b"ping\n"); k.stdin.flush(); z.s.settimeout(.2); t = time.monotonic(); out = ""
while "away" not in out and time.monotonic() - t < 8: out += said()
check("asked at once, it knows after 3 s that nobody is there", 2.5 < time.monotonic() - t < 4.5)
mt = stamp(); time.sleep(2.5); check("when nobody is there it is touched no more, so a reader counts it gone after 15 s", stamp() == mt)
k.stdin.write(b"quit\n"); k.stdin.flush(); check("it ends cleanly", k.wait(5) == 0)
print("%d checks, %d failed" % (checks, failed))
