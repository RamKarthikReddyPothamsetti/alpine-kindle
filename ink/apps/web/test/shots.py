"""Pictures of every page, light and dark: python3 shots.py FOLDER_WITH_THE_PROGRAMS OUT. To look at, no test."""
from rig import *
BIN, OUT = os.path.abspath(sys.argv[1]), sys.argv[2]; os.makedirs(OUT, exist_ok=True)
def words(c, l):
    if l == 'mark text' or l == 'mark off': return True
    if l.startswith('mark'): c.line('marked 300 480 500 26 26 528 420 26'); return True
def page(c): c.start = False; c.v += 1; c.show()
for dark in (0, 1):
    pic = lambda n: (s.settled(), s.picture('%s/%s%s.png' % (OUT, n, '-dark' * dark)))
    c = Computer(words, start=True); s = Web(BIN, c, dark=bool(dark)); pic('favourites'); page(c); s.settled(); s.bar(); pic('bar'); s.tap(440, 76); s.type('exa'); pic('address'); s.tap(500, 500); s.settled(); s.bar(); s.hold(400, 500); pic('words'); s.tap(500, 1000)
    c.line('say This is a longer sentence which certainly has no room at all in one single line of the page, so it needs two or three.'); pic('note'); s.end()
    s = Web(BIN, None, saved=['How the night train came back.epub', 'A long title about small computers which goes on and on and on.epub', 'Third.epub'], dark=bool(dark)); pic('offline'); s.end()
