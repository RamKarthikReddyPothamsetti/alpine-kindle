"""What the computer does when the Kindle's timer or alarm rings, and that it asks for fewer beats when the Kindle saves its battery. Prints "N checks, M failed"."""
import os, sys, time
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import line

checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print("FAILED:", what)

class Pretend:                       # the computer is only noted down
    def __init__(self): self.said = []
    def sound(self): self.said.append("sound")
    def notify(self, title, text): self.said.append((title, text))

s = Pretend()
ok(line.rings(s, line.STATE, line.RINGS, "Timer finished".encode()) and s.said == ["sound", ("InkOS", "Timer finished")], "a ring gives a sound and a notice with its words")
s = Pretend()
ok(not line.rings(s, line.STATE, 1, b"x") and not line.rings(s, line.KEYS, line.RINGS, b"x") and s.said == [], "other news and other channels are not a ring")
ok(line.rings(Pretend(), line.STATE, line.RINGS, b"\xff\xfe 6:30") and True, "words that are not UTF-8 do not break it")
ok(line.CALM == 6 and line.RINGS == 3, "the numbers are those of PROTOCOL.md")
import socket
a, b = socket.socketpair()
c = line.Conn("pretend", a, None, 1, 0.0); c.ready, c.limit, c.used, c.spoke = True, [1 << 20] * 16, 0, -9e9
def beat(now):                       # the milliseconds that the next PING promises
    c.out.clear(); c.spoke = -9e9; c.fill(now)
    at = 0
    while at < len(c.out):             # other frames (SEEN) may come first
        n, ch, t = line.HEAD.unpack_from(c.out, at)
        if ch == 0 and t == line.PING: return line.struct.unpack_from("<I", c.out, at + 4)[0]
        at += 4 + n
ok(beat(1000.0) == 10000, "nobody uses the line: a beat every 10 seconds")
b.send(line.HEAD.pack(1, 0, line.CALM) + b"\x01"); time.sleep(.05); c.read(1000.0)
ok(beat(1000.0) == 30000, "the Kindle saves power: a beat every 30 seconds")
b.send(line.HEAD.pack(1, 0, line.CALM) + b"\x00"); time.sleep(.05); c.read(1000.0); c.used = 995.0
ok(beat(1000.0) == 2000, "and when it says no, and he uses the line, every 2 seconds again")
print("%d checks, %d failed" % (checks, failed))
sys.exit(1 if failed else 0)
