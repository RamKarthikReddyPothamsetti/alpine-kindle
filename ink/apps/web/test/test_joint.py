"""Web in Ink together with its real half (host/web) and a real Chrome without a window, on made-up pages.
   python3 test_joint.py FOLDER_WITH_THE_PROGRAMS [PICTURES]           what he does, on a few pages
   python3 test_joint.py FOLDER_WITH_THE_PROGRAMS PICTURES tour [NAME ...]        every page of host/web/test: its beginning, after two quick swipes, and back up, with a picture of each
   python3 test_joint.py FOLDER_WITH_THE_PROGRAMS PICTURES films                  films in pages (it needs ffmpeg)
Ends with "N checks, M failed" """
import test_web as t # before joint.py: the other half has a file of that name, too
from joint import *
from test_web import ok, same, until, wrong, top, flick, Web, BACK, ADDRESS, SAVE, ZOOM, TO
BIN, OUT = os.path.abspath(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None
h = Real(); s = Web(BIN, h, open=False)
pic = lambda n: OUT and s.picture('%s/joint-%s.png' % (OUT, n))
at = lambda: h.paper.place
def right(what, lift={}):
    """What he sees is the page as the computer has painted it."""
    s.settled(.5); bad = []
    for _ in range(20): # the page may change by itself meanwhile
        f = h.web.page.field; cursor = range(f.cursor[2] - at(), f.cursor[2] - at() + f.cursor[4]) if f and f.cursor and not f.cursor[0] else () # that one is ours
        bad = [r for r in wrong(s, h, at(), lift=lift) if r not in cursor]
        if not bad: break
        time.sleep(.2)
    if h.notes: ok(False, '%s: the computer half says: %s' % (what, h.notes)); h.notes.clear()
    ok(not bad, '%s: %d rows are not the page: %s, he is at %d' % (what, len(bad), bad[:3], at()))
asked = [0, 0] # taps on the bar, and those that did nothing: Ink takes none in the first 0.2 s of a page that has come by itself
def tap_until(there, x, y):
    for i in range(6):
        if there(): return
        s.tap(x, y); s.settled(.35, 3); asked[0] += 1; asked[1] += not there()
    ok(False, 'six taps at %d %d do nothing' % (x, y))
signs = {}
def sees(sign): x, y, w, h = dict(bar=(890, 50, 80, 50), keys=(800, 1230, 240, 80))[sign]; d = s.page(); return b''.join(d[r * W + x:r * W + x + w] for r in range(y, y + h))
def learns(): # what "Aa" of the bar and "go" of the keyboard look like: a page may have black in the same place
    s.bar(); s.tap(*ADDRESS); s.type(h.site.at + 'long.html'); s.key(ENTER); until(lambda: 'long.html' in h.web.page.address and h.web.page.seen, 'the first page', 12); s.settled(.8); signs['bar'] = sees('bar'); s.tap(*ADDRESS); s.settled(); signs['keys'] = sees('keys'); s.back(); s.settled(); s.bar(); ok(sees('bar') != signs['bar'] and sees('keys') != signs['keys'], 'the bar and the keyboard come and go')
def address():
    s.settled(.35, 4); tap_until(lambda: sees('bar') == signs['bar'], 536, 30); tap_until(lambda: sees('keys') == signs['keys'], *ADDRESS)
def go(name, wait=.6):
    address(); k = len(h.said); s.type(h.site.at + name + '.html'); s.key(ENTER); good = until(lambda: name + '.html' in h.web.page.address and h.web.page.seen and not h.web.page.tab.loading, 'he gets to ' + name, 12)
    if not good: print('there it is %s, loading: %s; the app has said: %s' % (h.web.page.address, h.web.page.tab.loading, [m for m in h.said[k:] if m[0] not in ('got', 'at', 'want')][:9])); pic('lost-' + name)
    s.settled(wait, .5 if name.startswith('film') else 6); s.bar(); return good # a page with a film never rests, and the film would be over
def spot(where):
    x, y = h.js("(() => { const b = %s.getBoundingClientRect(); return (b.x + Math.min(b.width / 2, 60)) + ' ' + (b.y + b.height / 2) })()" % where).split(); return int(float(x) * 2), int(float(y) * 2)
def tour():
    for name in sys.argv[4:] or [n[:-5] for n in sorted(os.listdir(h.dir + '/site')) if n.endswith('.html') and n[:-5] not in ('asks', 'inside', 'asked', 'restless', 'ball')]: # a picture that never rests cannot be compared
        if not go(name): continue
        right(name); pic(name); flick(s); time.sleep(.3); flick(s); time.sleep(1.2); right(name + ', further down'); s.swipe(500, 400, 500, 1000); right(name + ', up again'); h.web.page.layers and pic(name + '-down')
def acts():
    go('long'); right('a long page'); pic('long'); s.swipe(500, 1100, 500, 500); right('a drag'); [flick(s) or time.sleep(.5) for i in range(4)]; right('after quick swipes'); ok(at() > 4000, 'he has come far: %d' % at()); s.swipe(500, 300, 500, 1100); right('up'); pic('far')
    go('bar-top'); right('a bar at the top'); s.swipe(500, 1100, 500, 500); right('and under it the page'); pic('bar'); go('bar-low'); s.swipe(500, 1100, 500, 500); right('one at the bottom'); go('bar-hides'); flick(s); time.sleep(1.2); right('one that goes away'); s.swipe(500, 500, 500, 900); right('and comes back')
    go('chat-button'); flick(s); time.sleep(1.2); right('a round button in front of it'); pic('button'); s.swipe(500, 500, 500, 900); right('up again'); go('list-inside'); k = len(h.heard('grab')); y = at(); g = h.web.page.others; ok(g, 'a list in the page')
    if g: x0, y0, w0, h0, ways = g[0]; s.swipe(x0 + 200, y0 + h0 - 60 - y, x0 + 200, y0 + 40 - y, 400); s.settled(); ok(len(h.heard('grab')) > k and at() == y, 'a finger moves it, and not the page'); right('the list')
    go('chat'); right('a talk between two bars'); s.swipe(500, 700, 500, 1000); right('moved'); go('sideways'); s.swipe(800, 700, 300, 700, 400); right('a wide table'); pic('table')
    go('words'); x, y = spot('two'); s.swipe(x, y, x + 300, y + 4, 300, hold=.8); s.settled(); ok(h.web.page.marks and h.web.page.marks[1], 'words are marked'); pic('words'); before = None; s.tap(500, 1330); s.settled(); x, y = spot('link'); s.hold(x, y); s.settled(); pic('link'); s.back(); right('and all is as before')
    x, y = spot('link'); s.say('down %d %d' % (x, y)); time.sleep(.3); s.say('up'); until(lambda: 'long.html' in h.web.page.address, 'a link leads on', 8); s.settled(.6); right('to another page'); s.back(); until(lambda: 'words.html' in h.web.page.address, 'and back', 8); s.settled(.6); right('to the one before')
    go('fields'); x, y = spot('empty'); s.tap(x, y); s.settled(.5); s.type('hello there'); until(lambda: h.js('empty.value') == 'hello there', 'he types: %r' % h.js('empty.value')); s.key(DELETE); until(lambda: h.js('empty.value') == 'hello ther', 'and takes one back'); s.settled(.8); pic('typing'); bad = wrong(s, h, at(), y1=840); ok(len(bad) <= 60, 'the field shows what the page has, and our cursor: %s' % bad[:3])
    s.back(); s.settled(.5); right('the keyboard goes'); x, y = spot('large'); s.tap(x, y); s.settled(.5); s.type('More '); until(lambda: 'More ' in h.js('large.value'), 'a large field'); s.back(); s.settled(); x, y = spot('rich'); s.tap(x, y); s.settled(.5); s.type('and more '); until(lambda: 'and more' in h.js('rich.textContent'), 'a rich one'); s.back(); s.settled(.5); right('at the end')
    go('long'); s.swipe(500, 1100, 500, 700); s.settled(); s.two(((500, 600), (500, 400)), ((560, 800), (560, 1000))); time.sleep(1.5); s.settled(.8); ok(h.web.page.w > W, 'two fingers make it larger: %d' % h.web.page.w); pic('larger'); s.swipe(800, 700, 500, 700, 400); s.settled(); s.two(((500, 300), (500, 600)), ((560, 1100), (560, 800))); time.sleep(1.5); s.settled(.8); same(h.web.page.w, W, 'and as wide as the glass again'); right('after that')
    s.bar(); s.tap(*SAVE); until(lambda: os.path.exists(s.dir + '/saved') and 'epub' in open(s.dir + '/saved').read(), 'saved as a book', 12); s.settled(1.8); s.tap(*TO); until(lambda: h.clips, "into the computer's folder", 8); s.settled(1.8); s.tap(*ZOOM); time.sleep(1.5); s.bar(); s.settled(.8); right('larger letters'); s.dark(); time.sleep(1); s.settled(.8); right('dark'); pic('dark'); s.swipe(500, 1100, 500, 600); right('and it moves'); s.home(); time.sleep(.5); s.open(); right('he comes back')
def plays(what, seconds=8):
    k = len(h.said); good = until(lambda: s.film()['runs'] and s.film()['whole'] == 15, what, seconds)
    if not good: F = h.web.films; print('there: %s; %s; part %s held %s starts %s covered %s shape %s; the glass: %s; Chrome: %s; said: %s' % (h.web.page.address, F.now and (F.now.number, F.now.box, F.now.state), F.part, F.held, F.starts, F.covered, F.shape, s.film(), h.js("[...document.querySelectorAll('video')].map(v => [v.paused, v.currentTime, v.readyState])"), [m for m in h.said[k:] if m[0] not in ('got', 'at')][-8:])); pic('still')
    return good
def stands(what): return until(lambda: h.js('v.paused') and not s.film()['runs'], what, 4)
def quick(x, y):
    time.sleep(.3)
    for i in range(2): s.say('down %d %d' % (x, y)); time.sleep(.06); s.say('up'); time.sleep(.1)
def films():
    place = lambda: h.web.page.films.now.box; mid = lambda: (500, place()[2] - at() + place()[4] // 2)
    go('film-long'); plays('a film plays by itself'); time.sleep(1.5); pic('film'); s.tap(*mid()); stands('a tap: it stands, in Chrome too'); time.sleep(1); right('and the page shows its last picture'); s.tap(*mid()); plays('on')
    y = at(); s.swipe(500, 1200, 500, 1000); until(lambda: at() > y + 150, 'he moves the page'); plays('it goes on when that rests'); ok(not h.js('v.paused'), 'in Chrome too'); a = at(); s.swipe(500, 1300, 500, 200); stands('out of sight it stands'); time.sleep(1.5); y = at(); right('the page without it'); same(at(), y, 'his place stays'); ok(y > a + 900, 'where he has gone')
    s.swipe(500, 300, 500, 1400); s.swipe(500, 300, 500, 1400); plays('back in sight it goes on'); t0 = h.js('v.currentTime'); quick(980, mid()[1]); until(lambda: h.js('v.currentTime') > t0 + 9, 'two quick taps: ten seconds on', 3); plays('there it plays')
    x, y = mid(); low = place()[2] - at() + place()[4] - 46; s.tap(x, low + 20); time.sleep(.5); pic('film-buttons'); s.tap(1008, low); until(lambda: s.film()['wide'] == W, 'as large as the glass'); plays('there'); time.sleep(.5); pic('film-large'); s.back(); until(lambda: s.film()['wide'] < W, 'and back'); plays('in the page')
    go('film-full'); plays('another one'); x, y = spot('f'); s.tap(x, y); until(lambda: h.js('!!document.fullscreenElement') and s.film()['wide'] == W, 'the page itself makes it large'); plays('and it plays'); s.back(); until(lambda: not h.js('!!document.fullscreenElement') and s.film()['wide'] < W, 'back: the page makes it small')
    go('film-skip'); plays('one with something over it'); time.sleep(.5); pic('film-skip'); x, y = spot('skip'); s.tap(x, y); until(lambda: h.js('document.title') == 'skipped', 'which he can press'); ok(not h.js('v.paused'), 'and the film plays on')
    go('film-words'); plays('one with words'); until(lambda: any(type == 32 for t, type, n in h.told), 'they come', 4); time.sleep(.3); pic('film-words')
    go('film-shorts'); plays('one below the other'); n, y = h.web.page.films.now.number, at(); flick(s, 1100, 800); until(lambda: h.web.page.films.now and h.web.page.films.now.number != n, 'a swipe: the next film', 5); plays('plays'); same(at(), y + H, 'a whole screen further'); pic('film-short')
    go('film-bar'); plays('one under a bar'); s.swipe(500, 1200, 500, 1000); plays('partly behind it'); pic('film-bar'); go('film-corner'); plays('one that stays in the corner'); k = len(h.heard('player')); s.swipe(500, 900, 500, 400); s.settled(.35, 1); same(len(h.heard('player')), k, 'plays while the page moves'); ok(s.film()['runs'], 'on and on'); pic('film-corner')
    go('moves-gif'); s.settled(); right('a picture that moves shows one moment of it'); time.sleep(2); n = s.state()['shows']; time.sleep(3); same(s.state()['shows'], n, 'and stands'); same(s.film()['stream'], -1, 'as no film')
try:
    s.linked(); s.open(); until(lambda: h.web.page and h.web.page.seen, 'Chrome has started', 20); s.settled(.6); same(s.state()['front'], 'web', 'the start page'); pic('start'); learns()
    {'tour': tour, 'films': films}.get(sys.argv[3] if len(sys.argv) > 3 else '', acts)()
    ok(not h.notes, 'the computer half has nothing to say: %s' % h.notes)
    print('%d taps on the bar, %d of them did nothing' % tuple(asked))
finally:
    code, err = s.end(); ok(code == 0 and 'ERROR' not in err, 'ends well: %s %s' % (code, err))
print('%d checks, %d failed' % (t.checks, t.failed)); sys.stdout.flush(); os._exit(t.failed > 0)
