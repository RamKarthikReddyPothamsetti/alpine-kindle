"""How long he waits, on the pretend Kindle: python3 times.py FOLDER_WITH_THE_PROGRAMS (built without the checks of the compiler, or they are what it measures). Nothing but numbers; ms, the worst of so many tries first.
Until Ink has given the display something new: what the display itself needs comes on top of it (host/web and ink/glass know those times)."""
from test_web import *
from test_web import Field
BIN = os.path.abspath(sys.argv[1]); TRIES = 10
def show(what, times): times = sorted(1000 * t for t in times); print('%-46s worst %5.0f, middle %5.0f   (%d tries)' % (what, times[-1], times[len(times) // 2], len(times)), flush=True)
def shows(s): return int(s.state()['shows'])
def waits(s, good, most=3):
    t = time.time()
    while not good() and time.time() < t + most: pass
    return time.time() - t
def moves(s):
    """From the first dots that his finger moves to the page that has moved."""
    out = []
    for i in range(TRIES):
        s.settled(.7); n = shows(s); s.say('down 500 %d' % (1000 if i % 2 else 400)); time.sleep(.06); n = shows(s); t = time.time()
        for k in range(1, 60):
            s.say('move 500 %d' % ((1000 - 15 * k) if i % 2 else (400 + 15 * k)))
            if waits(s, lambda: shows(s) > n, .012) < .012: break
        out.append(time.time() - t); s.say('up')
    return out
def main():
    h = Half(Page(1, 60 * H)); s = Web(BIN, h); s.swipe(500, 1200, 500, 300); show("a finger moves: the page has moved", moves(s))
    h.layers = [Layer(1, 0, 0, 0, W, 88), Layer(2, 2, 800, 1100, 200, 160, 0x99)]; h.tell_layers(); show('the same, with a button in front of the page', moves(s)); h.layers = []; h.tell_layers(); s.settled()
    h.answer = lambda h, name, v: name == 'touch' and (h.pressed(0, v[1] - 60, v[2] - 20, 160, 44) or True) or name == 'tap'; out = []
    for i in range(TRIES): s.settled(.7); n = shows(s); s.say('down 500 %d' % (500 + 40 * (i % 5))); out.append(waits(s, lambda: shows(s) > n)); time.sleep(.1); s.say('up')
    show('a finger lands on a link: it is dark', out); s.end()
    h = Half(Page(1, 6 * H)); f = Field(h); f.slow = .5; h.answer = f.answer; s = Web(BIN, h); s.tap(300, 330); s.settled(.7); out = []
    for i in range(TRIES): # a, s, d ... of our keyboard
        s.settled(.7); a = s.bits(300, 360); t = time.time(); s.say('down %d 1077' % (124 + 102 * (i % 9))); time.sleep(.05); s.say('up'); waits(s, lambda: s.bits(300, 360) != a); out.append(time.time() - t)
    show('a finger lands on a key, for 50 ms: its letter is there', out); s.end()
    h = Half(Page(1, 60 * H)); s = Web(BIN, h); s.settled(1); n, f, b, t = shows(s), int(s.state()['flashes']), h.bytes, place(h); up = sum(len(' '.join(map(str, m))) for m in h.said); said = len(h.said)
    for i in range(10): s.swift(500, 1200, 500, 300, 60); time.sleep(.25)
    s.settled(1); print('ten quick swipes: %d rows, %d refreshes, %d flashes, %.0f KB to the Kindle (%.0f of them for the rows that he went over), %d messages and %.1f KB back, %d times rows were missing' % (place(h) - t, shows(s) - n, int(s.state()['flashes']) - f, (h.bytes - b) / 1000, 0 if not h.bytes else sum(len(pack(h.page.row(r))) for r in range(t + H, place(h) + H)) / 1000, len(h.said) - said, (sum(len(' '.join(map(str, m))) for m in h.said) - up) / 1000, len(h.heard('want')))); s.end()
if __name__ == '__main__': main(); sys.stdout.flush(); os._exit(0)
