"""Three ways at the same time, without a socket: the cable has fallen silent, at Wi-Fi's address somebody else answers, Tailscale works. Prints "N checks, M failed"."""
import os, sys, threading, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.dont_write_bytecode = True
import line

CABLE, WIFI, FAR = (0, "cable", None), (1, "wifi", None), (2, "far", None)


class Road:                                      # answers at once with the best way that is not left out
    asking, found = False, False
    def answer(self):
        a, self.found = self.found, False
        if a is not False: self.asking = False
        return a
    def remembered(self): return None
    def ask(self, limit, skip=()): self.asking = True; self.found = next(((w, None, None) for w in (CABLE, WIFI, FAR) if w not in skip), None)


Conn = line.Conn
line.Conn = lambda way, *a: types.SimpleNamespace(way=way, refused=0, close=lambda: None)
l = line.Line.__new__(line.Line)
l.road, l.live = Road(), types.SimpleNamespace(way=CABLE, late=lambda now: True)
l.me, l.take_over, l.trying, l.skip, l.next_look, l.tries, l.hurry = 1, False, None, set(), 1e9, 0, 0
tried = []
for i in range(25):                              # five seconds
    l.look(100 + i / 5)
    if l.trying: tried.append(l.trying.way); l.give_up(100 + i / 5, "closed")
good = tried[:3] == [WIFI, FAR, WIFI]            # and when all were tried it begins again
if not good: print("FAILED: the way that works has its turn, too:", [w[1] for w in tried])

# A new way that says nothing: beside a dead line, or without any, the next one soon gets its turn; when all were tried they get more time, and so does a better one beside a line that works.
def silent(live, slow):                          # after how many seconds it is given up
    t = types.SimpleNamespace(way=WIFI, refused=0, ready=False, born=100, read=lambda now: [], write=lambda now: None, close=lambda: None)
    l = line.Line.__new__(line.Line)
    l.look, l.answer, l.live, l.trying, l.slow, l.skip, l.there, l.lost = lambda now: None, lambda now: None, live, t, slow, set(), False, 0
    l.talks = None
    now = 100
    while l.trying and now < 200: now += .5; l.turn(now)
    return now - 100
class Old:                                       # the line that is there
    way, beat, heard = CABLE, 2, 1e9
    def __init__(self, late): self.is_late = late
    def late(self, now): return self.is_late
    def read(self, now): return []
    def write(self, now): pass
line.Line.keeper = types.SimpleNamespace(work=lambda: False)
line.Line.mutex, line.Line.outside, line.Line.event = threading.Lock(), (), lambda *a, **k: None
got = [silent(None, False), silent(Old(True), False), silent(None, True), silent(Old(False), False)]
soon = got[0] < 5 and got[1] < 5 and got[2] > 10 and got[3] > 10
if not soon: print("FAILED: a silent way is given up after", got)

# The pauses between two signs of life: each one is told to the Kindle before it is made, or it believes that nobody is there (it did, 25 Dec 2026).
import socket, struct, time
def pauses(what):                                # what(conn, second) for 200 seconds; the longest pause, and by how much one was longer than told
    a, b = socket.socketpair(); c = Conn(CABLE, a, None, 1, 0.); c.ready = True; last, told, longest, late = 0, 2, 0, 0
    for i in range(2000):
        now = i / 10; what(c, now); c.out.clear(); c.fill(now); d = bytes(c.out)
        while d:
            n, _, type = line.HEAD.unpack_from(d); body, d = d[line.HEAD.size:line.HEAD.size + n], d[line.HEAD.size + n:]
            if type == line.PING: longest, late, last, told = max(longest, now - last), max(late, now - last - told), now, struct.unpack("<I", body)[0] / 1000
    a.close(); b.close(); return longest, late
rests = [pauses(lambda c, s: None), pauses(lambda c, s: setattr(c, "rest", 50 < s < 120)), pauses(lambda c, s: setattr(c, "used", s if s < 10 or s > 100 else c.used))]
calm = rests[0][0] > 9 and rests[1][0] > 29 and rests[2][0] > 9 and all(late < .3 for _, late in rests)
if not calm: print("FAILED: a longer pause is told before it is made:", rests)
print("3 checks, %d failed" % ((not good) + (not soon) + (not calm)))
