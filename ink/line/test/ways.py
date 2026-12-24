"""Three ways at the same time, without a socket: the cable has fallen silent, at Wi-Fi's address somebody else answers, Tailscale works. Prints "N checks, M failed"."""
import os, sys, types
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
print("1 checks, %d failed" % (not good))
