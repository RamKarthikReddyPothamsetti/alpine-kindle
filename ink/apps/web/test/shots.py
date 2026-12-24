"""Pictures of every page, light and dark: python3 shots.py FOLDER_WITH_THE_PROGRAMS OUT. To look at, no test."""
from test_web import *
from test_web import Field
BIN, OUT = os.path.abspath(sys.argv[1]), sys.argv[2]; os.makedirs(OUT, exist_ok=True)
for dark in (0, 1):
    pic = lambda n: (s.settled(.6), s.picture('%s/%s%s.png' % (OUT, n, '-dark' * dark)))
    def answer(h, name, v):
        if name == 'hold': h.tell_marked((0, 300, 480, 500, 26), (0, 26, 528, 420, 26), link=link[0])
        if name == 'words': h.tell_words('some words', '', '')
        return name in ('hold', 'words', 'touch') or f.answer(h, name, v)
    link = ['']; h = Half(Page(9, 0)); h.address = ''; f = Field(h, row=600); h.answer = answer; s = Web(BIN, h, dark=bool(dark)); pic('favourites'); s.bar(); pic('favourites-bar'); s.bar()
    h.address = 'https://www.example.com/page1'; h.new(Page(1, dark=dark)); s.settled(); s.bar(); pic('bar'); h.say(LOADING, b'\x32'); pic('loading'); h.say(LOADING, b'\x64'); s.tap(*ADDRESS); s.type('exa'); pic('address'); s.tap(500, 700); s.settled(); s.bar()
    s.hold(400, 500); pic('words'); s.tap(500, 1100); s.settled(); link[0] = 'https://www.example.com/x'; s.hold(400, 500); pic('link'); s.tap(500, 1100); s.settled()
    h.sentence('This is a longer sentence which certainly has no room at all in one single line of the page, so it needs two or three.'); pic('note'); s.tap(500, 1000); s.settled()
    s.tap(300, 630); s.settled(); f.slow = 9; s.type('typed'); pic('typing'); f.slow = 0; s.end()
    h = Half(Page(1, dark=dark)); h.layers = [Layer(1, 0, 0, 0, W, 88), Layer(2, 2, 800, 1100, 200, 160, 0x99)]; s = Web(BIN, h, dark=bool(dark)); s.swipe(500, 1100, 500, 700); pic('stands'); h.sentence('You are signing in on your computer. Web goes on when that window is closed.', 1); pic('sentence'); s.end()
    s = Web(BIN, None, saved=['How the night train came back.epub', 'A long title about small computers which goes on and on and on.epub', 'Third.epub'], dark=bool(dark)); pic('offline'); s.end()
os._exit(0)
