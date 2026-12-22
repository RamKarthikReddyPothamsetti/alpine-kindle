"""How another program on this computer uses the one line: `line serve` holds it and keeps a door open, a socket called `live` in its state folder, which only this user
can enter. Live channels only (keys, pages, films); things go through the outbox, as `line copy` and `line send` do it.
A record is length (4 bytes), channel (1), type (1), then the message, little-endian, in both directions: what comes in goes to the Kindle, and everything live from the
Kindle goes to everybody inside. On channel 0 only the door speaks: type 1 the Kindle is there, 0 it is not. That comes first, and again when it changes."""
import os, socket, struct, threading
HEAD, MOST = struct.Struct("<IBB"), 1 << 20
CONTROL, AWAY, HERE = 0, 0, 1


def enter(state):
    """A socket to the line, or OSError: no `line serve` runs."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try: s.connect(os.path.join(state, "live"))
    except OSError: s.close(); raise
    return s


def record(channel, type, data=b""): return HEAD.pack(len(data), channel, type) + data
def records(b):
    """Takes the whole records out of the bytearray `b`. ValueError: nonsense."""
    got = []
    while len(b) >= HEAD.size:
        n, c, type = HEAD.unpack_from(b)
        if n > MOST: raise ValueError(n)
        if len(b) < HEAD.size + n: break
        got.append((c, type, bytes(b[HEAD.size:HEAD.size + n]))); del b[:HEAD.size + n]
    return got


class Door:
    """say(channel, type, message): what somebody inside wants to have said on the line."""
    def __init__(self, state, say):
        self.path, self.say, self.inside, self.there, self.mutex = os.path.join(state, "live"), say, set(), False, threading.Lock()
        try: os.unlink(self.path)               # of a `line serve` that died; only one runs at a time
        except FileNotFoundError: pass
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(self.path); os.chmod(self.path, 0o600); self.sock.listen(8)
        threading.Thread(target=self.opens, daemon=True).start()

    def opens(self):
        while True:
            try: s, _ = self.sock.accept()
            except OSError: return
            s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 18)
            with self.mutex: self.inside.add(s); self.give(s, record(CONTROL, HERE if self.there else AWAY))
            threading.Thread(target=self.hears, args=(s,), daemon=True).start()
    def hears(self, s):
        b = bytearray()
        try:
            while True:
                d = s.recv(1 << 16)
                if not d: break
                b += d
                for c, type, m in records(b): self.say(c, type, m)      # no line now, or it is full: live is gone then
        except (OSError, ValueError): pass
        with self.mutex: self.inside.discard(s)
        s.close()
    def give(self, s, r):                       # never waits: somebody who does not listen may not hold up the line
        try: whole = s.send(r, socket.MSG_DONTWAIT) == len(r)
        except OSError: whole = False
        if not whole: self.inside.discard(s); s.shutdown(socket.SHUT_RDWR) if s.fileno() >= 0 else None
    def tell(self, channel, type, message=b""):
        with self.mutex:
            for s in list(self.inside): self.give(s, record(channel, type, message))
    def here(self, there): self.there = there; self.tell(CONTROL, HERE if there else AWAY)
    def close(self):
        self.sock.close()
        try: os.unlink(self.path)
        except OSError: pass
