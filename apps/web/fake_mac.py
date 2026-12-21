#!/usr/bin/env python3
"""The Mac's side of companion/SPEC.md section 2, without Chrome: for testing apps/web/web.c on this machine.

    python3 apps/web/fake_mac.py [PORT]     serves a small made-up page (default 18080) and prints what the Kindle says
    INK_WEB_PORT=PORT SIM_ROOT=DIR INK_SHELL_DIR=desk/out apps/out/sim-web < SCRIPT

In a test: mac = FakeMac(answer); mac.port; ...; mac.stop(). answer(conn, line) is called for each line of the Kindle and
returns True when it has dealt with it; else the made-up page answers. mac.said holds (connection, line) pairs.
FakeMac(ahead=True) reads ahead for a Kindle that says `ahead 1`: every picture at rest comes with `place V P L 0 0` (V = mac.v, L = 4 views), and
after it the rows of one view below, two below, one above and three below, as `ahead V P` and a frame 0 (mac.strips = False: places only).
Only 127.0.0.1, Python 3 standard library only.
"""
import functools
import socket
import sys
import threading

W, H = 1072, 1344
ROW = W // 8


@functools.lru_cache(64)
def pack(data):
    """PackBits, Apple's rules: runs of 3 and more as repeats, the rest as they are."""
    out, i, lit = bytearray(), 0, bytearray()

    def flush():
        for k in range(0, len(lit), 128):
            part = lit[k:k + 128]
            out.append(len(part) - 1)
            out.extend(part)
        lit.clear()

    while i < len(data):
        j = i
        while j < len(data) and j - i < 128 and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            flush()
            out.append(257 - (j - i))
            out.append(data[i])
            i = j
        else:
            lit.append(data[i])
            i += 1
    flush()
    return bytes(out)


def box(w, h, value):
    return bytes([value]) * (w // 8 * h)


class Page:
    """A page 4 views long: a black band with its number, and grey bars in place of words."""
    def __init__(self, number):
        self.number, self.y, self.reader = number, 0, 0

    def picture(self, zoom):
        return drawn(self.number, self.y, self.reader, zoom)


@functools.lru_cache(64)
def drawn(number, top, reader, zoom):
    rows = []
    for y in range(top, top + H):
        if y < 120:
            ink = b"\xff" * (ROW - 8 * number) + b"\x00" * 8 * number
        elif reader and y % 64 < 4:
            ink = b"\x00" * 8 + b"\xff" * (ROW - 16) + b"\x00" * 8
        elif y % 48 < (24 if zoom == "2.5" else 16) and y // 48 % 7:
            words = 5 + y // 48 * 7 % 11
            ink = (b"\x00" * 4 + (b"\xaa" if y % 2 else b"\x55") * words) * 20
            ink = ink[:ROW - 6 - y // 48 % 5 * 8]
            ink += b"\x00" * (ROW - len(ink))
        else:
            ink = b"\x00" * ROW
        rows.append(ink[:ROW])
    return b"".join(rows)


class Conn:
    """One connection. frame() follows the flow rule: one under way, then only the newest."""
    def __init__(self, mac, sock, number):
        self.mac, self.sock, self.number = mac, sock, number
        self.n, self.under_way, self.next, self.ahead = 0, False, None, False

    def send(self, data):
        try:
            self.sock.sendall(data)
            return True
        except OSError:
            return False

    def line(self, *texts):
        return self.send("".join(t + "\n" for t in texts).encode())

    def frame(self, x, y, w, h, data, code="pb", at=None, place=b""):
        if self.under_way:
            self.next = (x, y, w, h, data, code, at, place)
            return
        self.n += 1
        self.under_way = True
        body = pack(data) if code == "pb" else data
        self.send(place + (b"" if at is None else b"at %d 1 %d\n" % at if isinstance(at, tuple) else b"at %s 1\n" % str(at).encode()) + b"frame %d %d %d %d %d %s %d\n" % (self.n, x, y, w, h, code.encode(), len(body)) + body)

    def rows(self, v, first, data, code="pb"):
        """Rows for later: `ahead V P` and its frame 0 (as many rows as data holds)."""
        body = pack(data) if code == "pb" else data
        return self.send(b"ahead %d %d\nframe 0 0 0 %d %d %s %d\n" % (v, first, W, len(data) // ROW, code.encode(), len(body)) + body)

    def shown(self):
        self.under_way = False
        if self.next:
            self.frame(*self.next)
            self.next = None

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class FakeMac:
    def __init__(self, answer=None, port=0, log=False, ahead=False):
        self.answer, self.log = answer or (lambda conn, line: False), log
        self.said, self.conns, self.ended = [], 0, 0
        self.ahead, self.strips, self.v, self.dir = ahead, True, 1, 1   # see the head of this file
        self.back, self.here, self.forward, self.zoom, self.scale = [], Page(1), [], "2.0", 100
        self.now = self.held = None  # held: where the page stood when the finger landed
        self.server = socket.create_server(("127.0.0.1", port), backlog=16)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def stop(self):
        try:
            self.server.shutdown(socket.SHUT_RDWR)  # wakes accept()
        except OSError:
            pass
        self.server.close()
        if self.now:
            self.now.close()

    def lines(self, quiet=("look", "shown", "drag", "touch"), conn=None):
        """What the Kindle said, without its hello and without the lines that only keep the pictures going."""
        said = [l for c, l in self.said if l.split(" ")[0] not in quiet + ("alpine", "ahead", "live") and conn in (None, c)]
        return [l.rsplit(" ", 1)[0] if l.startswith("swipe") and l.count(" ") == 5 else l for l in said]  # its time is tested by `flick`

    def _accept(self):
        while True:
            try:
                sock, _ = self.server.accept()
            except OSError:
                return
            if self.now:
                self.now.close()  # a new client replaces the old one
            self.conns += 1
            self.now = Conn(self, sock, self.conns)
            threading.Thread(target=self._serve, args=(self.now,), daemon=True).start()

    def _serve(self, conn):
        rest = b""
        while True:
            try:
                data = conn.sock.recv(65536)
            except OSError:
                data = b""
            if not data:
                self.ended += 1
                return
            *lines, rest = (rest + data).split(b"\n")
            for raw in lines:
                line = raw.decode()
                self.said.append((conn.number, line))
                if self.log:
                    print(f"{conn.number}: {line}", flush=True)
                if not self.answer(conn, line):
                    self.page_answer(conn, line)

    # ---- the made-up page

    def state(self, conn):
        conn.line(f"state back={int(bool(self.back))} forward={int(bool(self.forward))} reader={self.here.reader} canread=1 "
                  f"zoom={self.zoom} loading=0 scale={self.scale}", f"url https://example.com/page/{self.here.number}", f"title Example page {self.here.number}")

    def L(self): return 4 * H if self.scale <= 100 else 0

    def show(self, conn, at=None):
        self.state(conn)
        rest = conn.ahead and self.ahead and (at is None or at == "end")
        conn.frame(0, 0, W, H, self.here.picture(self.zoom), at=at, place=b"place %d %d %d 0 0\n" % (self.v, self.here.y, self.L()) if rest else b"")
        if rest and self.strips and self.L(): self.send_rows(conn)

    def send_rows(self, conn):
        """One view below, two below, one above, three below (the other way round after a swipe down): what the page holds there."""
        y, page = self.here.y, self.here
        for side, k in ((self.dir, 1), (self.dir, 2), (-self.dir, 1), (self.dir, 3)):
            a = y + H * k if side > 0 else y - H * k
            a, b = max(0, a), min(self.L(), a + H)
            if a < b: conn.rows(self.v, a, drawn(page.number, a, page.reader, self.zoom)[:(b - a) * ROW])

    def page_answer(self, conn, line):
        word, _, rest = line.partition(" ")
        page = self.here
        if word == "alpine":
            if line.split()[1:3] != ["1", "web"]:
                return conn.close()
            conn.line("ok")
            return self.state(conn)
        if word == "ahead":
            conn.ahead = True
            return None
        if word == "shown":
            return conn.shown()
        if word == "swipe":
            x, y, ux, uy = map(int, rest.split()[:4])
            from_, self.held = page.y if self.held is None else self.held, None
            page.y = max(0, min(3 * H, from_ + y - uy))
            self.dir = 1 if y > uy else -1
            return self.show(conn, "end")
        elif word == "drag":
            if self.held is None:
                self.held = page.y
            d, *e = map(int, rest.split()[2:])
            page.y = max(0, min(3 * H, self.held - d))
            return self.show(conn, f"{self.held - page.y}" if not e else (self.held - page.y, e[0]))
        elif word == "pinch":
            self.scale = max(100, min(500, self.scale * int(rest.split()[2]) // 1000))
            return self.show(conn, "end")
        elif word == "page":
            page.y = max(0, min(3 * H, page.y + (H - 80 if rest.startswith("down") else 80 - H)))
        elif word in ("tap", "go"):
            self.back.append(page)
            self.here, self.forward = Page(page.number % 9 + 1), []
        elif word == "back" and self.back:
            self.forward.append(page)
            self.here = self.back.pop()
        elif word == "forward" and self.forward:
            self.back.append(page)
            self.here = self.forward.pop()
        elif word == "reader":
            page.reader = int(rest)
        elif word == "zoom":
            self.zoom = rest
        elif word != "look":
            return None
        return self.show(conn)


if __name__ == "__main__":
    mac = FakeMac(port=int(sys.argv[1]) if len(sys.argv) > 1 else 18080, log=True)
    print(f"127.0.0.1:{mac.port}, Ctrl-C ends it", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        mac.stop()
