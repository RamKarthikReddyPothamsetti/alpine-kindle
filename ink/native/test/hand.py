"""A pretended app for the engine: says what the app would say, keeps the rows, writes them as a picture. No test by itself: see tour.py."""
import socket, struct, time, zlib

NAMES = {16: "page", 17: "rows", 18: "layers", 19: "marked", 20: "words", 21: "field", 22: "say", 23: "pressed", 26: "grabs", 27: "who", 28: "moved", 29: "leave", 30: "loading", 34: "reads"}


def unpack(b):
    out, i = bytearray(), 0
    while i < len(b):
        k = b[i]; i += 1
        if k < 128: out += b[i:i + k + 1]; i += k + 1
        elif k > 128: out += b[i:i + 1] * (257 - k); i += 1
    return bytes(out)


class App:
    def __init__(self, address, w=1072, h=1448, size=200, dark=0, port=2001, sock=None):
        self.s = sock or socket.create_connection((address, port)); self.b = bytearray(); self.w, self.h, self.size, self.dark = w, h, size, dark
        self.edition, self.rows, self.place, self.dots, self.url, self.title, self.flags, self.loading, self.n = 0, 0, 0, {}, "", "", 0, 100, 0; self.log, self.last, self.begun = [], {}, time.time(); self.here()
    def say(self, type, *numbers, text=None):
        m = (" ".join(map(str, numbers)) + (("" if not numbers else " ") + text if text is not None else "")).encode(); self.s.sendall(struct.pack("<IBB", len(m), 5, type) + m)
    def here(self): self.say(16, 1, self.dark, self.size, self.w, self.h, self.edition, self.place)
    def go(self, to): self.begun = time.time(); self.say(26, text=to)
    def at(self, place, speed=0, how=0): self.place = place; self.say(18, self.edition, place, speed, how)
    def tap(self, x, y): self.say(20, self.edition, x, y, 0); self.say(21, self.edition, x, y, 0)
    def type(self, text): self.n += 1; self.say(28, self.n, text=text)
    def key(self, name): self.n += 1; self.say(29, self.n, text=name)
    def hear(self, seconds=.1):
        """All that comes in so long; the kinds of messages, in their order."""
        end, got = time.time() + seconds, []
        while time.time() < end:
            self.s.settimeout(max(.01, end - time.time()))
            try: d = self.s.recv(1 << 16)
            except (TimeoutError, socket.timeout): break
            if not d: raise EOFError("it has gone")
            self.b += d
            while len(self.b) >= 6:
                n, c, t = struct.unpack_from("<IBB", self.b)
                if len(self.b) < 6 + n: break
                m = bytes(self.b[6:6 + n]); del self.b[:6 + n]; self.heard(t, m); got.append(NAMES.get(t, t))
        return got
    def until(self, what, seconds=20):
        """Waits until what() is true; how long that took, None: it never was."""
        t = time.time()
        while time.time() < t + seconds:
            if what(): return time.time() - t
            self.hear(.05)
        return None
    def heard(self, t, m):
        self.last[NAMES.get(t, t)] = m; text = lambda b: b.split(b"\0")[0].decode("utf-8", "replace")
        if t == 16:
            edition, rows, place, wide, aside, size, flags = struct.unpack_from("<IIiHHHH", m); url, title = [x.decode() for x in m[20:].split(b"\0")[:2]]
            if edition != self.edition: self.dots = {}
            self.edition, self.rows, self.flags, self.url, self.title = edition, rows, flags, url, title; self.place = self.place + place if flags & 32 else place
            self.note("page", edition, rows, place, flags, url, title)
        elif t == 17:
            number, edition, layer, first, count = struct.unpack_from("<IIBIH", m); self.say(34, number)
            if edition != self.edition: return
            raw, each = unpack(m[15:]), (self.w + 7) // 8; assert len(raw) == each * count, (len(raw), count)
            for i in range(count): self.dots[first + i] = raw[i * each:(i + 1) * each]
        elif t == 22: self.note("say", m[0], text(m[1:]))
        elif t == 27: self.here()
        elif t == 30: self.loading = m[0]
        elif t == 21: self.note("field", m[0], m[1], *struct.unpack_from("<I", m, 2), *struct.unpack_from("<BHIHHBHIHH", m, 6) if len(m) > 7 else "", m[28:])
        elif t == 23: self.note("pressed", *struct.unpack("<BHIHH", m))
        elif t not in (26,): self.note(NAMES.get(t, t), m[:80])
    def note(self, *what): self.log.append((round(time.time() - self.begun, 2), *what)); print(*self.log[-1])
    def whole(self, a=None, b=None):
        a = self.place if a is None else a; b = min(a + self.h if b is None else b, self.rows); return all(r in self.dots for r in range(a, b))
    def picture(self, path, a=None, n=None):
        a = self.place if a is None else a; n = n or self.h; each = (self.w + 7) // 8; raw = b"".join(b"\0" + bytes(255 - x for x in self.dots.get(r, b"\x55" * each)) for r in range(a, a + n)); part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        with open(path, "wb") as f: f.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", self.w, n, 1, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw, 6)) + part(b"IEND", b""))
