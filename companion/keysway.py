#!/usr/bin/env python3
"""Where a key of the computer goes on the Kindle. keys.py starts this instead of ssh and talks to it as to that ssh: lines in, "ready" and the answers to its
questions (`? ...`) out. In here are two ways, and the Kindle says at any moment which one is right:
  InkOS     over its one line, through the door of `line serve` (ink/line/door.py). The lines become messages: ink/line/PROTOCOL.md, "The keys".
  an old app   over the ssh of the command line, into the pipe /run/alpine/keys, exactly as before. Also when there is no line, or no InkOS at all.
So he may go from one app to any other, and the keyboard stays with the Kindle. When the old apps are gone, only the first way is left.
  keysway.py ssh ARGUMENTS ...        LINE_STATE: another state folder, for the tests"""
import importlib, os, select, struct, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "ink", "line"))
import door, line

TEXT, KEY, PASTE, ASKS, TAKES, MOUSE = 1, 2, 3, 4, 5, 6
UP, PRESS, HOLDS, LEFT = range(4)     # the button in a MOUSE
BEAT = .05                            # s: so often the mouse says that its button is still down
FULL, AGAIN, RARELY = 4096, .5, 5.0   # bytes that may wait for ssh; s between two tries of a way that is not there; the same for ssh while nobody needs it
NAMES = {"enter": "Enter", "tab": "Tab", "esc": "Esc", "back": "Backspace", "del": "Delete", "left": "Left", "right": "Right", "up": "Up", "down": "Down",
         "home": "Home", "end": "End", "pgup": "PageUp", "pgdn": "PageDown", **{"f%d" % i: "F%d" % i for i in range(1, 13)}, **{c: c for c in "abcdefghijklmnopqrstuvwxyz"}}
HELD = (("c", "Ctrl+"), ("a", "Alt+"), ("m", "Cmd+"), ("s", "Shift+"))


class Mouse:
    """Its lines as messages. Steps that come together are one step; a change of the button never moves its place among them."""
    def __init__(self): self.down, self.used, self.said, self.sum = False, False, 0, [0, 0, 0]
    def message(self, button):
        self.used, self.said = button != LEFT, time.monotonic()
        steps, self.sum = [max(-32768, min(32767, n)) for n in self.sum], [0, 0, 0]
        return MOUSE, struct.pack("<IBhhh", int(self.said * 1000) & 0xFFFFFFFF, button, *steps)
    def moved(self): return [self.message(HOLDS if self.down else UP)] if any(self.sum) else []    # what waits
    def hears(self, word, rest):
        """The messages that can go now. Those of a movement wait for `moved`."""
        try: n = [int(x) for x in rest.split()]
        except ValueError: return []
        if word == b"b" and len(n) == 1:
            out = self.moved()
            if bool(n[0]) != self.down: self.down = bool(n[0]); out.append(self.message(PRESS if self.down else UP))
            return out
        what = [n[0], n[1], 0] if word == b"m" and len(n) == 2 else [0, 0, n[0]] if word == b"w" and len(n) == 1 else [0, 0, 0]
        out = self.moved() if what[2] and any(self.sum[:2]) or self.sum[2] and any(what[:2]) else []      # first it moved, then the wheel turned
        self.sum = [a + b for a, b in zip(self.sum, what)]
        return out
    def leaves(self): self.down, self.sum = False, [0, 0, 0]; return [self.message(LEFT)] if self.used else []
    def beat(self): return [self.message(HOLDS)] if self.down and time.monotonic() - self.said >= BEAT else []


class Messages:
    """The lines of mackeys (apps/SPEC-mackeys.md 1, 3.1) as messages for the line. One paste is many lines there and one message here."""
    def __init__(self): self.pasting, self.mouse = None, Mouse()
    def of(self, l):
        """[(type, message) ...]: a key, and before it what the mouse did before it."""
        word, _, rest = l.partition(b" ")
        if word in (b"m", b"b", b"w"): return self.mouse.hears(word, rest)
        if l in (b"on", b"off"): return self.mouse.leaves()
        key = self.key(l)
        return self.mouse.moved() + [key] if key else []
    def key(self, l):
        """(type, message), or None."""
        word, _, rest = l.partition(b" ")
        if l == b"k v m": self.pasting = bytearray(); return None
        if l == b"k v cm":
            text, self.pasting = self.pasting, None
            return None if text is None else (PASTE, bytes(text))
        if self.pasting is not None and word == b"t": self.pasting += rest; return None
        if self.pasting is not None and l == b"k enter -": self.pasting += b"\n"; return None
        if word == b"t" and rest: return TEXT, rest
        if word == b"k" and rest.count(b" ") == 1:
            name, held = rest.decode("ascii", "replace").split(" ")
            if name in NAMES: return KEY, ("".join(long for short, long in HELD if short in held) + NAMES[name]).encode()
        return None                # signs of life


class Way:
    def __init__(self, ssh, state):
        self.ssh, self.state = ssh, state
        self.door, self.door_in, self.door_again = None, bytearray(), 0
        self.p, self.p_in, self.p_out, self.p_ready, self.p_again = None, b"", bytearray(), False, 0
        self.ours = False          # InkOS takes the keys now
        self.ready, self.asked, self.over, self.messages, self.half = False, [], [], Messages(), b""

    # ---- both ways: opened, and opened again
    def look(self, now):
        if not self.door and now >= self.door_again:
            self.door_again = now + 2 * AGAIN
            try: self.door = door.enter(self.state); self.door_in.clear(); self.door.settimeout(2)
            except OSError: pass
        if not self.p and now >= self.p_again:
            self.p = subprocess.Popen(self.ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.p_in, self.p_ready = b"", False; self.p_out.clear(); os.set_blocking(self.p.stdin.fileno(), False)
    def door_gone(self):
        if self.door: self.door.close()
        self.door, self.ours = None, False
    def p_gone(self):
        p, self.p, self.p_ready = self.p, None, False
        self.p_again = time.monotonic() + (RARELY if self.ours else AGAIN if self.door else 0)
        if not p: return
        for f in (p.stdin, p.stdout):
            try: f.close()
            except OSError: pass
        try: p.wait(.5)
        except subprocess.TimeoutExpired: p.kill(); p.wait()

    # ---- to keys.py
    def say(self, l): sys.stdout.buffer.write(l + b"\n"); sys.stdout.buffer.flush()
    def usable(self):
        if not self.ready and (self.ours or self.p_ready): self.ready = True; self.say(b"ready")
    def answered(self, question):       # a late answer from the other way is dropped: keys.py has forgotten the question. What nobody asked is for keys.py to judge
        if question in self.asked: n = self.asked.index(question) + 1; self.over = (self.over + self.asked[:n])[-40:]; del self.asked[:n]
        elif question in self.over: return
        self.say(question)

    # ---- what comes in
    def from_keys(self, data):
        *lines, self.half = (self.half + data).split(b"\n")
        for l in lines:
            if l.startswith(b"? "): self.asked = self.asked[-19:] + [l]
            if self.door and l.startswith(b"? "): self.tell(ASKS, l[2:])        # always: so an answer that got lost puts us right again
            if self.ours:
                for m in self.messages.of(l): self.tell(*m)
            elif self.p_ready: self.p_out += l + b"\n"      # else nobody is there yet; a key that arrives late goes into the wrong place
        if self.ours: self.mouse_says(self.messages.mouse.moved())
    def mouse_says(self, messages):
        for m in messages: self.tell(*m)
    def tell(self, type, message):
        try: self.door.sendall(door.record(line.KEYS, type, message))
        except (OSError, AttributeError): self.door_gone()
    def from_door(self):
        try:
            d = self.door.recv(1 << 16)
            if not d: raise OSError
            self.door_in += d; got = door.records(self.door_in)
        except (OSError, ValueError): self.door_gone(); return
        for c, type, m in got:
            if c == door.CONTROL and type == door.AWAY: self.ours = False
            elif c == door.CONTROL: self.tell(ASKS, b"")
            elif c == line.KEYS and type == TAKES and m:
                if self.ours != bool(m[0]): self.ours, self.messages = bool(m[0]), Messages(); self.p_again = 0
                # An old app needs a moment to open the pipe, and ssh dies of a line that nobody reads: until then a new one waits for the app.
                self.usable()
                if self.ours and len(m) > 1: self.answered(b"? " + m[1:])
    def from_ssh(self):
        d = os.read(self.p.stdout.fileno(), 4096)
        if not d: self.p_gone(); return
        *lines, self.p_in = (self.p_in + d).split(b"\n")
        for l in lines:
            if l == b"ready": self.p_ready = True; self.usable()
            elif not self.ours: self.answered(l)
    def to_ssh(self):
        try: del self.p_out[:os.write(self.p.stdin.fileno(), self.p_out)]
        except BlockingIOError: pass
        except OSError: self.p_gone()

    def run(self):
        while True:
            self.look(time.monotonic())
            reads = [f for f in (self.door, self.p and self.p.stdout, sys.stdin if len(self.p_out) < FULL else None) if f]
            r, w, _ = select.select(reads, [self.p.stdin] if self.p and self.p_out else [], [], BEAT if self.ours and self.messages.mouse.down else AGAIN / 2)
            if self.door in r: self.from_door()
            if self.p and self.p.stdout in r: self.from_ssh()
            if self.p and self.p.stdin in w: self.to_ssh()
            if not self.p and not self.ours and not (self.door and self.ready): return      # as before: keys.py looks for another way to the Kindle
            if sys.stdin in r:
                d = os.read(0, 4096)
                if not d: break
                self.from_keys(d)
            if self.ours: self.mouse_says(self.messages.mouse.beat())
        end = time.monotonic() + .5                          # the last lines ("off") still go
        while self.p and self.p_out and time.monotonic() < end: select.select([], [self.p.stdin], [], .05); self.to_ssh()

    def close(self):
        if self.door and self.ours: self.mouse_says(self.messages.mouse.leaves())
        self.door_gone(); self.p_gone()


if __name__ == "__main__":
    way = Way(sys.argv[1:], os.environ.get("LINE_STATE") or importlib.import_module(line.SYSTEM).STATE)
    try: way.run()
    except (BrokenPipeError, KeyboardInterrupt): pass
    finally: way.close()
