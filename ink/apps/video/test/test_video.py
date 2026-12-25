"""Video as he uses it: see rig.py. test_video.py BIN FILMS OUT [NAME ...]. Ends with "N checks, M failed"; before that the numbers, the worst of each."""
import glob, os, random, shutil, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rig, films
BIN, FOLDER, OUT = map(os.path.abspath, sys.argv[1:4]); F = films.make(FOLDER); os.makedirs(OUT, exist_ok=True); W, H = 1072, 1448
BACK, ROW, PLAY, BEFORE, AFTER = (90, 120), [(500, 310 + 184 * i) for i in range(5)], (536, 1258), (210, 1258), (860, 1258)
MUTE, SPEED, FIELDS, LOOK = [(167 + 246 * i, 1364) for i in range(4)]; MIDDLE, LEFT, RIGHT, EDGE = (536, 620), (120, 620), (950, 620), (536, 900)
numbers = {}
def worst(name, v, unit, most=True):
    old = numbers.get(name); numbers[name] = (v if not old else (max if most else min)(old[0], v), unit)
def back(r): r.swipe(5, 700, 420, 700); time.sleep(.5)
def ms_until(r, good, word='film', seconds=3):
    t = time.monotonic()
    while not good(r.state(word)):
        if time.monotonic() - t > seconds: return 1e6
    return (time.monotonic() - t) * 1000
def panel(r, symbol): r.swipe(900, 30, 900, 400); r.until(lambda s: s['sheet'], 'the panel is there'); r.tap((290, 640, 880, 134, 282, 430, 786, 934)[symbol], 372 if symbol < 3 else 540); time.sleep(.2)
def panel_away(r): r.tap(900, 1400); r.until(lambda s: not s['sheet'] and not s['due'], 'the panel is away')
def same(r, what, turned=False):
    """The glass shows what the page says, dot for dot, and black and white only where the film is."""
    time.sleep(1.2); end = time.monotonic() + 5            # on a busy computer the last refresh comes later
    while True:
        g, p = r.dump('glass'), r.dump('page')
        if turned: p = bytes(p[(W - 1 - x) * H + y] for y in range(H) for x in range(W))
        wrong = sum(a >> 7 != b >> 7 for a, b in zip(g, p))
        if wrong < 40 or time.monotonic() > end: break
        time.sleep(.3)
    r.ok(wrong < 40, '%s: %d dots on the glass are not those of the page' % (what, wrong))
def begin(names, **k):
    r = rig.Rig(BIN, [F[n] for n in names], **k); r.to_video(); end = time.monotonic() + 12
    def empty(p): return sum(v < 100 for y in range(280, 340) for v in p[y * W + 60:y * W + 150]) < 400    # the sign of the first film; the squares of the paper have a few dots too
    while empty(r.dump()) and time.monotonic() < end: time.sleep(.1)
    r.ok(time.monotonic() < end, 'the list comes'); time.sleep(.5); return r
def film_opens(r, i=0): t = time.monotonic(); r.tap(*ROW[i]); f = r.until(lambda f: f['runs'] and f['shown'] > 4 and not f['covered'], 'film %d plays' % i, 15, 'film'); worst('ms from the tap to the moving film', (time.monotonic() - t) * 1000 - 480, 'most'); return f


def shown(r, turned=False):                               # are the buttons there?
    p = r.dump('page'); return sum(p[y * (H if turned else W) + x] < 128 for y in (range(980, 998) if turned else range(1212, 1230)) for x in range(60, 1010)) > 1500
def buttons(r):                                           # there, or shown by a tap near the lower edge of the film
    if not shown(r): r.tap(*EDGE); time.sleep(.6)

def test_plays():
    r = begin(['drawn-on-black', 'length-60s']); r.dump(path=OUT + '/list.png'); film_opens(r)
    r.dump(path=OUT + '/player.png'); time.sleep(1); a = r.movie(); t = time.monotonic(); c0 = r.state()['cpu']; time.sleep(5); b = r.movie(); s = time.monotonic() - t; rate = (b['shown'] - a['shown']) / s
    worst('pictures a second (the pretend ink is 24 degrees warm: 17 are possible)', rate, 'least', False); worst('% left out', 100 * (b['left'] - a['left']) / max(1, b['shown'] - a['shown']), 'most'); worst('% of this processor for Ink, checks included', (r.state()['cpu'] - c0) / s / 10, 'most')
    r.ok(rate > 15.5 and b['left'] - a['left'] <= 3, 'only %.1f a second, %d left out' % (rate, b['left'] - a['left'])); r.ok(abs(b['ms'] - a['ms'] - s * 1000) < 120, 'the clock: %d in %d ms' % (b['ms'] - a['ms'], s * 1000))
    r.dump(path=OUT + '/alone.png'); r.tap(*EDGE); time.sleep(.5)            # the buttons come back
    for i in range(6):                                    # his finger, while pictures come: he stops it, it goes on
        time.sleep(.8); r.say('down %d %d' % PLAY); time.sleep(.05); r.say('up'); worst('ms from the tap to the standing film', ms_until(r, lambda f: not f['runs']), 'most'); time.sleep(.6)
        r.say('down %d %d' % PLAY); time.sleep(.05); r.say('up'); before = r.movie(); on = ms_until(r, lambda f: f['runs']); r.ok(on < 1500, 'tap %d: it does not go on: %s, then %s' % (i, before, r.movie())); worst('ms from the tap until it goes on', on, 'most')
    r.ok(numbers['ms from the tap to the standing film'][0] < 120, 'it stands only after %.0f ms' % numbers['ms from the tap to the standing film'][0])
    dark = []
    for i in range(7):                                    # a button turns dark under his finger, while the film moves
        time.sleep(1.5); before = r.dump('glass'); r.say('down %d %d' % MUTE); t = time.monotonic()
        x, y = MUTE; at = (y - 30) * W + x - 80
        while r.dump('glass')[at] == before[at] and time.monotonic() - t < 1: pass
        dark.append((time.monotonic() - t) * 1000); r.say('up'); time.sleep(.1)
    worst('ms until a button is dark under the finger (as slow without a film)', sorted(dark)[3], 'middle of 7'); r.ok(sorted(dark)[3] < 150, 'the button is dark only after %.0f ms' % sorted(dark)[3])
    r.end()

def test_keys():
    r = begin(['drawn-on-black', 'length-60s']); film_opens(r); time.sleep(.5)
    a = r.movie()['ms']; r.tap(*AFTER); r.until(lambda f: f['ms'] > a + 9000 and f['runs'], '+10 s', 5, 'film'); r.tap(*BEFORE); r.until(lambda f: f['ms'] < 9500 and f['runs'], '-10 s', 5, 'film')
    time.sleep(.4); r.tap(*RIGHT); time.sleep(.12); r.tap(*RIGHT, wait=0); time.sleep(.35); g, p = r.dump('glass'), r.dump(path=OUT + '/jump.png'); wrong = sum(g[y * W + x] >> 7 != p[y * W + x] >> 7 for y in range(598, 654) for x in range(855, 1000)); r.ok(wrong < 80, 'the small word over the film is on the glass: %d dots are not' % wrong); time.sleep(1.5); a = r.movie()['left']; r.until(lambda f: f['ms'] > 10000 and f['runs'], 'two quick taps at the right side', 5, 'film')
    r.tap(*LEFT); time.sleep(.12); r.tap(*LEFT, wait=0); r.until(lambda f: f['ms'] < 9500 and f['runs'], 'two quick taps at the left side', 5, 'film')
    time.sleep(1.5); r.ok(r.movie()['left'] - a <= 6, 'words that come and go over the film hold it up: %d pictures left out' % (r.movie()['left'] - a)); buttons(r); r.swipe(230, 1161, 700, 1161, 400); r.until(lambda f: 35000 < f['ms'] < 55000 and f['runs'], 'he slides along the line', 5, 'film'); r.tap(250, 1161); r.until(lambda f: f['ms'] < 9000 and f['runs'], 'a tap on the line', 5, 'film')
    r.tap(*SPEED); r.until(lambda f: f['speed'] == 125 and f['runs'], 'faster', 5, 'film'); a, t = r.movie()['ms'], time.monotonic(); time.sleep(2); b = r.movie()['ms']; r.ok(abs((b - a) / (time.monotonic() - t) / 1250 - 1) < .06, 'it is as fast as it says')
    def holds(dots): # he rests his finger on the film, moves it sideways and lifts it
        time.sleep(.42); x, y = MIDDLE; r.say('down %d %d' % (x, y)); time.sleep(.7)
        for i in range(1, 9): time.sleep(.03); r.say('move %d %d' % (x + dots * i // 8, y))
        time.sleep(.3)
    holds(160); r.until(lambda f: f['speed'] == 200 and f['runs'], 'held and moved to the right: two steps faster, while he still holds it', 5, 'film'); a = r.dump(); r.say('up'); time.sleep(1.3); r.ok(r.dump() != a, 'the word over the film goes'); r.ok(r.movie()['speed'] == 200 and r.movie()['runs'], 'and the speed stays, it plays on')
    holds(-480); r.until(lambda f: f['speed'] == 50, 'to the left: slower, down to half', 5, 'film'); r.say('up'); holds(160); r.until(lambda f: f['speed'] == 100, 'and back', 5, 'film'); r.say('up'); buttons(r) # the buttons have gone meanwhile
    r.tap(*FIELDS); r.until(lambda f: f['fields'] == 1 and f['runs'] and f['whole'] == 1, 'whole pictures', 5, 'film'); time.sleep(1.5); r.tap(*PLAY); r.stands(); same(r, 'whole pictures'); r.dump(path=OUT + '/whole.png')
    r.tap(*FIELDS); r.until(lambda f: f['fields'] == 4 and f['whole'] == 15, 'four fields again', 5, 'film'); r.ok(not r.movie()['runs'], 'it does not begin by itself'); same(r, 'four fields'); r.tap(*PLAY); r.plays()
    back(r); r.until(lambda f: f['stream'] == -1, 'back: no film any more', 5, 'film'); r.ok(r.state()['front'] == 'video', 'back leads to the list')
    film_opens(r, 1); time.sleep(1); light = r.dump(); r.tap(*LOOK); time.sleep(1.5); dark = r.dump(path=OUT + '/as-filmed.png'); at = [(y, x) for y in range(360, 860, 7) for x in range(30, 1040, 7)]; m = lambda d: sum(d[y * W + x] for y, x in at) / len(at)
    r.ok(m(light) > 200 and m(dark) < 60, 'white on black: shown on white (%.0f), and as filmed (%.0f)' % (m(light), m(dark))); r.tap(*LOOK); time.sleep(1.5); r.ok(m(r.dump()) > 200, 'and on white again')
    back(r); r.until(lambda s: s['front'] == 'video', 'the list'); back(r); r.front('home'); r.end()

def test_taps():
    """His rule: a tap on the film stops it or lets it go on; one near its lower edge or below it brings the buttons. Taps by chance, against that rule."""
    r = begin(['length-60s']); film_opens(r); by = random.Random(135); kinds = {}
    def taps(turned, times):
        came = False                                      # the buttons came with a pause
        for i in range(times):
            time.sleep(by.choice([.9, 1.1, 4.6])); there, runs = shown(r, turned), r.movie()['runs']; on = by.random() < .5; x = by.randint(60, 1010)
            y = by.randint(*((40, 620) if turned else (350, 780)) if on else ((680, 900) if turned else (825, 1100)))
            if on: goes_then, now_then = not runs, bool(runs or not came); came = not there if runs else came
            else: goes_then, now_then = runs, not (there and runs); came = came and there
            r.tap(*((W - 1 - y, x) if turned else (x, y))); end = time.monotonic() + 3; time.sleep(.5)
            while (r.movie()['runs'] != goes_then or shown(r, turned) != now_then) and time.monotonic() < end: time.sleep(.05)
            now, goes = shown(r, turned), r.movie()['runs']
            what = (turned, on, there, runs); kinds[what] = kinds.get(what, 0) + 1
            r.ok(goes == goes_then and now == now_then, 'tap %d at %d, %d (%s, buttons %d, plays %d): it plays %d, not %d; the buttons are there: %d, not %d' % (i, x, y, 'turned' if turned else 'upright', there, runs, goes, goes_then, now, now_then))
            if r.movie()['ms'] > 45000: buttons(r); r.tap(250, 1161) if not turned else r.tap(W - 1 - 948, 260); time.sleep(.6); came = False; goes and r.plays('from another place', 10)
        if not r.movie()['runs']: r.tap(*((W - 1 - 300, 536) if turned else MIDDLE)); r.plays()
    time.sleep(4.5); r.ok(not shown(r), 'the buttons go while it plays'); r.tap(500, 100); time.sleep(.5); r.ok(not shown(r) and r.movie()['runs'], 'a tap above the film does nothing')
    taps(False, 26); time.sleep(1); panel(r, 2); r.until(lambda f: f['turned'] and f['runs'] and f['whole'] == 15, 'turned', 8, 'film'); taps(True, 14); r.ok(len(kinds) >= 10, 'only %d kinds of taps' % len(kinds)); r.end()

def test_away():
    r = begin(['length-20s']); film_opens(r); time.sleep(3)
    panel(r, 1); r.until(lambda f: f['covered'] and not f['runs'], 'under a sheet it stands', 5, 'film'); at = r.movie()['ms']; time.sleep(1); r.ok(r.movie()['ms'] == at, 'it stays there'); panel_away(r); r.plays('then it goes on by itself, in the dark'); r.dump(path=OUT + '/dark.png')
    panel(r, 2); r.until(lambda f: f['turned'] and f['runs'] and f['whole'] == 15, 'turned', 8, 'film'); time.sleep(1.5); r.dump(path=OUT + '/turned.png')
    r.say('down 52 340'); time.sleep(.05); r.say('up'); r.stands('Pause on the turned page', 4); same(r, 'turned', True)
    time.sleep(.5); panel_turn(r); r.until(lambda f: not f['turned'] and f['whole'] == 15, 'upright again, still there', 8, 'film'); r.tap(*PLAY); r.plays(); time.sleep(1)
    at = r.movie()['ms']; r.say('open list'); r.front('list'); r.until(lambda f: not f['runs'], 'he went to another app: it stands', 5, 'film'); time.sleep(1); r.say('open video'); r.front('video'); r.until(lambda f: f['whole'] == 15 and not f['covered'], 'he comes back: the picture is there', 6, 'film')
    time.sleep(.8); f = r.movie(); r.ok(not f['runs'] and -400 < f['ms'] - at < 1500, 'it stands where he left it: %d, %d' % (f['ms'], at)); same(r, 'back from another app'); r.tap(*PLAY); r.plays(); time.sleep(1.5)
    at = r.movie()['ms']; r.say('power'); r.until(lambda s: s['sleeps'] == 1, 'it sleeps', 8); r.until(lambda s: s['front'] == 'video' and not s['due'], 'awake', 8); f = r.until(lambda f: f['whole'] == 15 and not f['covered'], 'after the sleep the picture is there', 8, 'film'); r.ok(not f['runs'] and abs(f['ms'] - at) < 1500, 'after the sleep it stands where it was: %s, %d' % (f, at))
    for p in subprocess.run(['pgrep', '-f', r.dir + '/video'], stdout=subprocess.PIPE).stdout.split(): os.kill(int(p), signal.SIGKILL)
    r.front('home'); r.say('open video'); f = r.until(lambda f: f['whole'] == 15 and f['stream'] >= 0, 'Video crashed: it finds the film again', 10, 'film'); r.ok(not f['runs'] and abs(f['ms'] - at) < 6000, 'and about the place: %d, %d' % (f['ms'], at)); r.end()
def panel_turn(r):                                        # the page lies sideways: the top right corner of the page is the bottom right one of the glass
    r.swipe(W - 30, 1250, W - 400, 1250); r.until(lambda s: s['sheet'], 'the panel, turned'); r.tap(W - 1 - 372, (H - W) // 2 + 880); time.sleep(.3)

def test_late():
    """A far computer: what it says is a third of a second old. When he has stopped the film an old word must not set it going, nor may Video believe that he wants it to play."""
    r = begin(['length-60s']); film_opens(r); r.way.late = .3; time.sleep(1); went = never = 0
    for i in range(12):
        time.sleep(1 + i % 5 * .1); r.tap(*MIDDLE, wait=0); end = time.monotonic() + 3
        while r.movie()['runs'] and time.monotonic() < end: time.sleep(.005)
        end = time.monotonic() + 1.3
        while time.monotonic() < end: went += r.movie()['runs']; time.sleep(.02)
        r.tap(*MIDDLE, wait=0); on = ms_until(r, lambda f: f['runs'], seconds=12); never += on > 12000; worst('ms from the tap until it goes on, on a slow line', on, 'most')
    r.ok(not went, 'he stopped it, and it went on by itself (%d times seen)' % went); r.ok(not never, 'after %d of 12 stops his tap did not set it going again' % never); r.end()

def test_line():
    r = begin(['length-20s']); time.sleep(.5); r.way.rate = 0; r.tap(400, 300); time.sleep(5.5); late = r.dump(); r.ok(sum(late[y * W + x] < 128 for y in range(80, 160) for x in range(40, 140)) > 200, 'it takes long to open: the way back is still there'); r.way.rate = 2e6; r.plays('then it comes', 15); time.sleep(2)
    r.way.rate = 0; time.sleep(1.6); r.ok(r.movie()['runs'], 'the way stands for 1.6 s: nobody sees it'); r.way.rate = 2e6; r.plays()
    r.way.rate = 0; r.stands('for longer: it stands', 12); r.way.rate = 2e6; r.plays('and goes on', 12)
    at = r.movie()['ms']; r.way.cut(again=True); r.until(lambda f: f['stream'] >= 0 and f['runs'], 'the line broke: it goes on by itself', 15, 'film'); r.ok(r.movie()['ms'] - at < 9000, 'from about the same place')
    for i in range(3):
        r.plays(); r.way.inside = True; r.until(lambda f: not r.way.inside, 'the line breaks in the middle of a picture', 10, 'film'); time.sleep(.3)
        r.until(lambda f: f['stream'] >= 0 and f['shown'] > 0 and f['runs'], 'and the film goes on by itself', 15, 'film')
    r.film.kill(); r.film.wait(); time.sleep(1); r.serve_film(); r.until(lambda f: f['stream'] >= 0 and f['shown'] > 0 and f['whole'] == 15 and f['runs'], 'the program on the computer ended and began again', 15, 'film')
    r.way.cut(); time.sleep(7); r.dump(path=OUT + '/no-computer.png'); r.ok(not r.movie()['runs'], 'no computer: it stands'); r.tap(*BACK); time.sleep(.6); r.ok(r.state()['front'] == 'video', 'he can leave it'); r.way.open = True; time.sleep(4); r.until(lambda s: True, ''); film_opens(r); r.end()

def test_list():
    r = begin(['length-5s', 'words-inside']); film_opens(r, 1)
    r.until(lambda f: not f['runs'] and f['ms'] >= 4950, 'it plays to its end', 12, 'film'); time.sleep(.5); r.dump(path=OUT + '/end.png'); r.tap(*PLAY); r.until(lambda f: f['runs'] and f['ms'] < 2500, 'play after the end: from the beginning', 6, 'film'); back(r); time.sleep(1.2); r.dump(path=OUT + '/watched.png')
    r.ok('"seen": true' in open(r.dir + '/fstate/films.json').read(), 'it is marked as watched')
    r.hold(*ROW[1]); time.sleep(.8); r.dump(path=OUT + '/remove.png'); r.tap(424, 760); time.sleep(1.2); left = open(r.dir + '/fstate/films.json').read(); r.ok('words-inside' not in left and 'length-5s' in left and os.path.exists(F['words-inside']), 'removed from the list, and the file is still there')
    r.add(F['content-colour']); time.sleep(2.5); film_opens(r, 0); back(r); time.sleep(1); r.add(F['speed-24']); os.rename(F['speed-24'], F['speed-24'] + '.away')
    try: time.sleep(2.5); r.tap(*ROW[0]); time.sleep(2); r.dump(path=OUT + '/gone.png'); r.ok(r.movie()['stream'] == -1, 'the file has gone: no film'); r.tap(*BACK); time.sleep(1); film_opens(r, 1)
    finally: os.rename(F['speed-24'] + '.away', F['speed-24'])
    r.end()

def test_given():
    """A film that he opens in Files: Files leaves its path, as ink_open_file() does."""
    r = rig.Rig(BIN); r.front('home'); time.sleep(1); os.makedirs(r.dir + '/open', exist_ok=True); shutil.copy(F['shape-4x3'], r.dir + '/A film.mp4')
    def give(): open(r.dir + '/open/video', 'w').write(r.dir + '/A film.mp4'); r.say('open video'); r.front('video')
    give(); time.sleep(2.5); r.dump(path=OUT + '/not-there.png'); r.ok(r.movie()['stream'] == -1, 'it is not on the computer: he is told'); r.say('open list'); r.front('list')
    shutil.copy(F['shape-4x3'], r.dir + '/from/A film.mp4'); give(); r.plays('it came from the Kindle: it plays'); back(r); time.sleep(1.5); r.dump(path=OUT + '/given.png'); r.end()


if __name__ == '__main__':
    checks = failed = 0
    for n, f in list(globals().items()):
        if n.startswith('test_') and (len(sys.argv) < 5 or n[5:] in sys.argv[4:]):
            made, init = [], rig.Rig.__init__
            def note(self, *a, **k): made.append(self); init(self, *a, **k)
            rig.Rig.__init__ = note; t = time.monotonic()
            try: f()
            except Exception as e:
                failed += 1; checks += 1; print('FAILED: %s: %r' % (n, e), flush=True); import traceback; traceback.print_exc()
                for r in made:
                    for p in (r.p, r.film, r.line): p and p.poll() is None and p.kill()
            finally: rig.Rig.__init__ = init
            for r in made: checks += r.checks; failed += r.failed
            print('%s: %.0f s' % (n, time.monotonic() - t), flush=True)
    for n, (v, how) in numbers.items(): print('  %-72s %7.1f (%s)' % (n, v, how))
    print('%d checks, %d failed' % (checks, failed)); sys.exit(failed > 0)
