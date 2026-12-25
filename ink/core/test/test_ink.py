"""Ink as a whole: real programs, a real socket, a pretend screen (sim.c). Tests the rules, not a picture.
   python3 test_ink.py FOLDER_WITH_THE_BUILT_PROGRAMS [only THIS]      ends with "N checks, M failed"
   On the Mac all at once, each with an Ink of its own; on the Kindle one after the other. """
import glob, os, random, re, shutil, signal, struct, subprocess, sys, tempfile, threading, time, traceback

BIN = os.path.abspath(sys.argv[1])
ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
WORDS = tempfile.mkdtemp(prefix='inkwords'); # the list of today, only for the typing test: to load it takes a while; what is learned is written beside it
for d in ('../../../apps/words', '/root/chalk/words'):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), d)
    if os.path.exists(d + '/words.txt'): shutil.copy(d + '/words.txt', WORDS); break
os.environ.setdefault('INK_FONTS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../third_party/inkwell-1.2.0/fonts') if sys.platform == 'darwin' else '/usr/share/fonts/inkwell')
MAC = sys.platform == 'darwin'
SHM = '/tmp' if MAC else '/dev/shm'
W, H = 1072, 1448
checks = failed = 0

def ok(good, what):
    global checks, failed
    checks += 1
    if not good:
        failed += 1
        print('FAILED:', what, flush=True)

APPS = ['slow', 'crash', 'hang', 'flood', 'nonsense', 'badplace', 'short', 'two', 'plain1', 'plain2', 'plain3', 'plain4', 'plain5', 'typist', 'turner', 'over', 'late', 'pinch', 'scribe', 'shows', 'dumb', 'sonnet', 'home', 'wifi', 'comes', 'leaves', 'half', 'clip', 'wide']
REAL = [a for a in ('home', 'notes', 'books', 'web', 'sonnet', 'files', 'settings', 'clock', 'terminal', 'sketch', 'wifi', 'video', 'illusions') if os.path.exists(BIN + '/' + a)] # those of apps.txt
ICON = ['list', 'slow', 'crash', 'hang', 'flood', 'nonsense', 'old', 'badplace', 'short', 'two', 'plain1', 'plain2', 'plain3', 'plain4', 'plain5', 'typist', 'turner', 'over', 'late', 'pinch', 'scribe', 'comes', 'leaves', 'half', 'wide']

def processes():
    out = subprocess.run(['ps', '-axo', 'pid=,ppid=,command='] if MAC else ['ps', '-o', 'pid,ppid,args'], capture_output=True, text=True).stdout
    return [(int(p[0]), int(p[1]), p[2]) for p in (l.split() for l in out.splitlines()) if len(p) > 2 and p[0].isdigit()]

class Sim:
    def __init__(self, again=False, folder=None, starter=False, plain=(), words=False, port=0, real=False):
        self.dir = folder or tempfile.mkdtemp(prefix='ink')
        if not folder:
            old = self.dir + '/old.sh'
            with open(old, 'w') as f: f.write('#!/bin/sh\nsleep 0.6\n[ ! -f %s/copies ] || mv %s/copies %s/clip\nexit $(cat %s/code)\n' % ((self.dir,) * 4))
            os.chmod(old, 0o755)
            self.old_code(0)
            for name in plain: open(self.dir + '/' + name, 'w').close()
            for a in ('nasty', 'list'): os.symlink(BIN + '/' + a, self.dir + '/' + a) # so ps tells whose they are
            for a in REAL + ['home.bin', 'home-wide.bin'] if real else []: os.symlink(BIN + '/' + a, self.dir + '/' + a)
            with open(self.dir + '/apps.txt', 'w') as f:
                if real: f.write(''.join('%s new %s/%s\n' % (a, self.dir, a) for a in REAL))
                else: f.write('# test\nlist new %s/list\nold old %s\nplain5 here %s\n' % (self.dir, old, old) + ''.join('%s new %s/nasty\n' % (a, self.dir) for a in APPS))
        cmd = ([BIN + '/starter'] if starter else []) + [BIN + '/sim', self.dir] + (['again'] if again else [])
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=dict(os.environ, **({'INK_WORDS': WORDS} if words else {}), **({'INK_LINE_PORT': str(port)} if port else {})))
    def apps(self): return sorted(p for p, _, c in processes() if c.startswith(self.dir + '/') and not c.endswith('.sh'))
    def old_code(self, n):
        with open(self.dir + '/code', 'w') as f: f.write(str(n))
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state')
        line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-3000:])
        s = dict(w.split('=', 1) for w in line.split())
        for k in s:
            if k not in ('front', 'open'): s[k] = int(s[k])
        s['open'] = [a for a in s['open'].split(',') if a]
        return s
    def until(self, good, what, seconds=4.0):
        end = time.time() + seconds
        while True:
            s = self.state()
            if good(s): ok(True, what); return s
            if time.time() > end: ok(False, '%s: %s\n%s' % (what, s, self.log()[-400:])); return s
            time.sleep(.004)
    def log(self): return open(self.dir + '/ink.log').read()
    def tap(self, x, y, wait=.25):
        """wait: Ink rightly ignores a tap that comes too soon after a new page."""
        time.sleep(wait); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up')
    def swipe(self, x0, y0, x1, y1, ms=120, rest=0):
        self.say('down %d %d' % (x0, y0))
        for i in range(1, 9):
            time.sleep(ms / 8000); self.say('move %d %d' % (x0 + (x1 - x0) * i // 8, y0 + (y1 - y0) * i // 8))
        time.sleep(rest); self.say('up')
    def home(self): self.swipe(536, 1440, 536, 1000, 60)
    def before(self): self.swipe(200, 1435, 700, 1430, 80)
    def after(self): self.swipe(800, 1435, 300, 1430, 80)
    def switcher(self): self.swipe(536, 1440, 536, 1000, 60, rest=.45)
    def open(self, name):
        i = ICON.index(name); self.tap(i % 5 * 215 + 100, 900 + i // 5 * 100 + 50, .43) # longer: on the same spot as before
    def at_home(self, what='Home is there'): return self.until(lambda s: s['front'] == 'home' and s['whole'] and not s['due'], what)
    def shown(self, name, what=None): return self.until(lambda s: s['front'] == name and s['whole'] and not s['due'], what or name + ' is shown')
    def cards(self, what='the open apps'): self.switcher(); return self.until(lambda s: s['cards'] and not s['due'], what)
    def dump(self, what='page'):
        """glass: what the display was given, some moments later. page: what Ink wants to be there."""
        path = self.dir + '/dump.pgm'; self.say('%s %s' % (what, path)); self.p.stdout.readline()
        return open(path, 'rb').read()[-W * H:]
    def sent(self):
        """How many dots are not finished now, and the refreshes since the last call: (the display's mode, how much of the screen)."""
        self.say('sent'); pale, all = self.p.stdout.readline().rstrip('\n').split(' sent=')
        r = [[int(v) for v in re.split('[:,]', one)] for one in all.split()]
        return int(pale[5:]), [(m, w * h / W / H) for m, x, y, w, h in r]
    def comes(self, name, seconds=9):
        """Opens it. What was sent until it was there, and how many dots were not finished then."""
        self.sent(); self.say('open ' + name); end = time.time() + seconds; all = []
        while time.time() < end:
            t = self.state(); pale, r = self.sent(); all += r
            if t['front'] == name and t['whole'] and not t['due'] and (any(part > .75 for _, part in all) or name == 'illusions' and sum(part for _, part in all) > 1): return pale, all # nine pictures and their names come in parts
            time.sleep(.004)
        ok(False, '%s does not come: %s' % (name, all)); return 0, all
    def on_glass(self, p, seconds=5):
        """The display was given just this. It comes in the fast mode, and is finished when it has been still for 0.6 s."""
        end = time.time() + seconds
        while self.dump('glass')[:len(p)] != p and time.time() < end: time.sleep(.05)
        return self.dump('glass')[:len(p)] == p
    def file(self, name, p):
        w = H if name.startswith('turned') else W
        if os.environ.get('INK_KEEP'): open(os.environ['INK_KEEP'] + '/%s.pgm' % name, 'wb').write(b'P5 %d %d 255\n' % (w, len(p) // w) + p)
    def end(self, code=0):
        try: self.say('end')
        except OSError: pass
        got = self.p.wait(8)
        ok(got == code, 'Ink ends with %s: %s %s' % (code, got, open(self.dir + '/err').read()[-3000:]))
        self.gone()
    def gone(self):
        for p in self.apps():
            try: os.kill(p, signal.SIGKILL)
            except OSError: pass
        shutil.rmtree(self.dir, ignore_errors=True)

def row_dark(picture, y, x0=0, x1=1050): return sum(picture[y * W + x0:y * W + x1]) < (x1 - x0) * 128

def test_basic():
    s = Sim(); s.at_home()
    s.open('list'); st = s.shown('list'); ok(st['open'] == ['list'], 'the list is open'); time.sleep(.5)
    p = s.dump(); ok(row_dark(p, 117), "the header's line is there"); ok(not row_dark(p, 122), 'line 1 is not marked')
    a = s.dump(); s.say('down 500 276'); time.sleep(.09); p = s.dump()
    ok(all(x ^ 255 == y for x, y in zip(a[216 * W:311 * W], p[216 * W:311 * W])) and p[:216 * W] == a[:216 * W] and p[311 * W:] == a[311 * W:], 'the line under his finger turns dark, and only that')
    s.say('move 500 330'); s.say('move 500 400'); time.sleep(.3); s.say('up'); s.swipe(500, 400, 500, 1200, 300); s.until(lambda t: t['rests'] and t['top'] == 0, 'back at the top'); time.sleep(.4)
    ok(s.dump() == a, 'a finger that moves on presses nothing')
    s.tap(500, 180); time.sleep(.6)
    p = s.dump(); ok(row_dark(p, 122), 'a tap marks line 1'); ok(not row_dark(p, 122 + 96), 'and only that')
    time.sleep(1.5); ok(s.on_glass(s.dump()), 'the display was given just that')
    s.swipe(500, 1100, 500, 500, 100)
    s.until(lambda t: t['rests'] and t['top'] > 700, 'a flick runs on after the finger')
    time.sleep(.2); st = s.state(); top = st['top']; ok(st['places'] == top, 'and the app knows where it stopped')
    s.home(); s.at_home(); s.open('list'); st = s.shown('list'); ok(st['top'] == top, 'it is where he left it')
    s.swipe(300, 700, 306, 760, 300, rest=.4); time.sleep(.3); st = s.until(lambda t: t['rests'], 'at rest'); ok(20 < top - st['top'] < 70, 'a slow finger moves it, and it stays: %d %d' % (st['top'], top))
    s.swipe(5, 700, 400, 700); s.at_home('Back from an app that has nowhere to go leads Home')
    s.open('plain1'); s.shown('plain1'); s.say('text hello'); time.sleep(.3); a = s.dump(); s.say('text hello'); time.sleep(.3); ok(a != s.dump(), 'typed text reaches the app')
    s.end()

def test_order():
    s = Sim(); s.at_home()
    for a in ('plain1', 'plain2', 'plain3'): s.open(a); s.shown(a); s.home(); s.at_home()
    ok(s.state()['open'] == ['plain3', 'plain2', 'plain1'], 'the last used first')
    s.before(); s.shown('plain3', 'from Home to the last app'); s.before(); s.shown('plain2'); s.before(); s.shown('plain1')
    ok(s.state()['open'][0] == 'plain3', 'leafing keeps the order'); s.before(); time.sleep(.2); s.shown('plain1', 'the oldest is the end')
    s.after(); s.shown('plain2'); s.tap(500, 700); s.until(lambda t: t['open'][0] == 'plain2', 'using one makes it the last used')
    s.before(); s.shown('plain3')
    s.cards('up and hold: the open apps'); p = s.dump(); ok(len(set(p)) > 2, 'with pictures of them')
    s.tap(772, 400); s.shown('plain3', 'a tap opens the second card')
    s.cards(); s.swipe(280, 500, 285, 150); st = s.until(lambda t: 'plain3' not in t['open'], 'a card pushed up is closed'); ok(st['cards'] and len(st['open']) == 2, 'the others stay')
    s.home(); s.at_home('Home leads out of the cards')
    s.end()

def test_card_place():
    """A card pushed up: the app ends, also the one he comes from, and the next start finds the place."""
    s = Sim(); s.at_home(); s.open('plain1'); s.shown('plain1'); s.tap(500, 700); s.home(); s.at_home(); s.open('list'); s.shown('list'); s.tap(500, 180); s.swipe(500, 1100, 500, 500, 100); s.until(lambda t: t['rests'] and t['top'] > 700, 'scrolled'); time.sleep(.4); top = s.state()['top']; a = s.dump()
    s.cards(); s.swipe(280, 500, 285, 420); time.sleep(.3); st = s.state(); ok(st['cards'] and st['open'] == ['list', 'plain1'], 'a short push does nothing'); s.swipe(280, 500, 285, 150); st = s.until(lambda t: t['open'] == ['plain1'] and not t['due'], 'the app he comes from is closed'); ok(st['cards'], 'the other card stays')
    s.swipe(280, 500, 285, 150); s.until(lambda t: t['open'] == [] and not t['due'], 'and the last one'); s.file('no-cards', s.dump()); s.until(lambda t: len(s.apps()) == 1, 'their programs have ended', 5); s.home(); s.at_home()
    s.open('list'); st = s.shown('list', 'started anew'); time.sleep(.5); ok(s.state()['top'] == top and s.dump() == a, 'it is where he left it: %d %d' % (s.state()['top'], top)); s.end()

def test_zoom():
    """A pinch that he sees: larger or smaller around his fingers, at once; the sharp page comes from the app."""
    HEADER, GREY = 120, lambda x, y: 40 + (x // 60 * 7 + y // 60 * 31) % 200
    s = Sim(plain=('panel',)); s.at_home(); s.open('pinch'); s.shown('pinch'); time.sleep(.4); a = s.dump(); at = lambda p, x, y: p[y * W + x]
    def fingers(steps, up=True): # each: x0 y0 x1 y1
        for i, (x0, y0, x1, y1) in enumerate(steps): s.say('%s %d %d 0' % (('down', 'move')[i > 0], x0, y0)); s.say('%s %d %d 1' % (('down', 'move')[i > 0], x1, y1)); time.sleep(.05)
        if up: s.say('up 0'); s.say('up 1')
    line = lambda a, b, n: [tuple(p + (q - p) * i // n for p, q in zip(a, b)) for i in range(n + 1)]
    def fits(p, mx, my, nx, ny, scale, what): # every 37th dot: the one that lay there before, or the ground
        bad = [(x, y) for y in range(HEADER, H, 37) for x in range(0, W, 41) for X, Y in [(mx + (x + .5 - nx) / scale, my + (y + .5 - ny) / scale)] if (0 <= X < W and HEADER <= Y < H) and min(X % 60, 60 - X % 60, (Y - 120) % 60, 60 - (Y - 120) % 60) > 1 and at(p, x, y) != GREY(int(X), int(Y))]
        ok(not bad, what + ': every dot is where it belongs, %d are not, %s' % (len(bad), bad[:3])); ok(p[:HEADER * W] == a[:HEADER * W], 'and the header stays')
    fingers(line((400, 700, 600, 700), (300, 800, 740, 800), 6), up=False); time.sleep(.3); p = s.dump(); s.file('zoom', p); fits(p, 500, 700, 520, 800, 2.2, 'larger'); n = s.state()['shows']; ok(n > 3, 'it went in steps')
    s.say('up 0'); s.say('up 1'); time.sleep(.25); ok(s.dump() == p, 'the fingers have gone: it stays until the app is ready'); time.sleep(.9); q = s.dump(); s.file('zoom-sharp', q); ok(set(q[HEADER * W:]) == {0, 255}, 'then the sharp page takes its place'); time.sleep(1.2); ok(s.on_glass(q), 'and the display has it')
    s.tap(500, 60, .5); time.sleep(.3); s.home(); s.at_home(); time.sleep(.3); got = open(s.dir + '/places/pinch').read().split(); ok(int(got[1]) > 3 and got[2:5] == ['520', '800', '500'] and abs(int(got[5]) - 2200) < 9, 'the app had the numbers: %s' % got)
    s.before(); s.shown('pinch'); time.sleep(.3); s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'a sheet'); s.tap(500, 1000); s.until(lambda t: not t['sheet'] and not t['due'], 'closed'); time.sleep(.3)
    s.end()
    s = Sim(plain=('panel',)); s.at_home(); s.open('pinch'); s.shown('pinch'); time.sleep(.4)
    fingers(line((200, 400, 900, 1100), (410, 610, 690, 890), 6), up=False); time.sleep(.3); p = s.dump(); s.file('zoom-small', p); fits(p, 550, 750, 550, 750, .4, 'smaller'); ok(at(p, 5, 700) == 255 and at(p, 550, 1440) == 255, 'with white around it'); s.say('up 0'); s.say('up 1'); time.sleep(1.2); ok(set(s.dump()[HEADER * W:]) == {0, 255}, 'sharp')
    fingers(line((400, 700, 600, 700), (300, 700, 700, 700), 4), up=False); time.sleep(.2); s.say('power'); s.until(lambda t: t['sleeps'] == 1, 'asleep in the middle of it', 6); s.say('up 0'); s.say('up 1'); s.shown('pinch', 'and awake'); time.sleep(.6); ok(set(s.dump()[HEADER * W:]) == {0, 255}, 'its page is whole')
    s.home(); s.at_home(); s.open('plain1'); s.shown('plain1'); a = s.dump(); fingers(line((400, 700, 600, 700), (300, 700, 700, 700), 4)); time.sleep(.3); ok(s.dump() == a, 'an app that did not ask for it stays as it is')
    s.home(); s.at_home(); s.before(); s.shown('plain1'); s.before(); s.shown('pinch'); h = Side(s); rotate(s, 'the panel'); s.until(lambda t: t['turned'] and not t['due'] and not t['sheet'], 'turned'); time.sleep(.4)
    fingers([(W - 1 - y0, x0, W - 1 - y1, x1) for x0, y0, x1, y1 in line((600, 500, 800, 500), (500, 500, 900, 500), 6)], up=False); time.sleep(.3); p = s.dump(); s.file('turned-zoom', p)
    bad = [(x, y) for y in range(HEADER, W, 37) for x in range(0, H, 41) for X, Y in [(700 + (x + .5 - 700) / 2, 500 + (y + .5 - 500) / 2)] if Y >= HEADER and min(X % 60, 60 - X % 60, (Y - 120) % 60, 60 - (Y - 120) % 60) > 1 and p[y * H + x] != (int(X) // 60 + int(Y) // 60) % 2 * 255]
    ok(not bad, 'on a turned page as well: %d wrong, %s' % (len(bad), bad[:3])); s.say('up 0'); s.say('up 1'); time.sleep(1); s.end()

def test_nasty():
    s = Sim(); s.at_home()
    s.open('crash'); s.shown('crash'); s.swipe(500, 1200, 500, 200, 80); time.sleep(.3); s.swipe(500, 1200, 500, 200, 80)
    st = s.at_home('an app that crashes while it scrolls: Home'); ok('crash' not in st['open'], 'and it is gone')
    s.open('short'); s.shown('short'); s.tap(500, 500); time.sleep(.3); s.home(); s.at_home('an app that cuts its memory off hurts nobody')
    s.open('nonsense'); s.shown('nonsense')
    for x in (501, 77, 212): s.tap(x, 300); time.sleep(.7); s.state()
    s.tap(77, 780); s.at_home('nonsense: it goes')
    s.open('flood'); s.shown('flood'); s.tap(500, 500); s.at_home('one that talks without end goes'); ok('talks without end' in s.log(), 'for that reason')
    s.open('plain1'); s.shown('plain1', 'the others still work')
    s.home(); s.at_home(); s.open('hang'); s.shown('hang'); s.tap(500, 500); time.sleep(.2); t = time.time()
    s.home(); st = s.at_home('one that hangs cannot keep him'); ok(time.time() - t < 1, 'he leaves at once'); ok('hang' in st['open'], 'it has its time')
    s.until(lambda t: 'hang' not in t['open'], 'after 10 s without an answer it is ended', 12)
    s.open('badplace'); s.shown('badplace'); s.home(); s.at_home(); s.cards(); s.swipe(280, 500, 285, 150); time.sleep(.2); s.home(); s.at_home()
    s.open('badplace'); s.until(lambda t: 'badplace has gone' in s.log(), 'a place that kills the app'); s.at_home(); s.open('badplace'); s.shown('badplace', 'is forgotten')
    s.end()

def test_slow():
    s = Sim(); s.at_home(); s.open('slow'); st = s.shown('slow'); time.sleep(1.2)
    s.swipe(500, 1200, 500, 300, 100); tops = []; end = time.time() + 6
    while time.time() < end:
        st = s.state()
        if not tops or tops[-1] != st['top']: tops.append(st['top'])
        if st['rests'] and st['top'] > 1000: break
        time.sleep(.02)
    ok(st['rests'] and st['top'] > 1500, 'a slow app: the paper gets there: %s' % tops); ok(tops == sorted(tops), 'and never goes back'); ok(len(tops) > 5, 'it moves with what is there: %s' % tops)
    t = time.time(); s.home(); s.at_home(); ok(time.time() - t < .6, 'and Home does not wait for it')
    s.end()

def test_whole():
    s = Sim(); s.at_home(); s.open('two'); s.shown('two'); seen = set(); torn = 0
    for i in range(2000):
        p = s.dump(); a, b = p[203 * W + 100], p[1403 * W + 100]; torn += a != b; seen.add(a)
    ok(not torn, 'a page is never shown half: %d of 2000' % torn); ok(len(seen) > 10, 'while it changes all the time: %d' % len(seen))
    s.home(); s.at_home(); time.sleep(3); a = s.state()['shows']; time.sleep(.5); ok(s.state()['shows'] == a, 'in the background it draws nothing')
    s.end()

def test_comes_back():
    """An app he comes back to is there at once, as he left it, however slow it is to paint what is new. But a page that he will not find again is not shown first."""
    s = Sim(); s.at_home(); seen = {}
    for a in ('comes', 'leaves'):
        seen[a] = []; s.open(a); s.shown(a); time.sleep(.3)
        for i in range(3):
            time.sleep(.4); kept = s.dump(); s.home(); s.at_home(); time.sleep(.3); s.open(a); t0 = time.time(); same = [] # three times: a busy computer is late now and then
            while time.time() < t0 + .8: same.append((time.time() - t0, s.dump() == kept)); time.sleep(.004)
            seen[a] += [t for t, is_it in same if is_it][:1]; ok(not same[-1][1], a + ': what is new comes after it')
        s.home(); s.at_home()
    ok(len(seen['comes']) == 3 and min(seen['comes']) < .05, 'at once as he left it: %s' % seen['comes']); ok(not seen['leaves'], 'the page that is gone is never seen: %s' % seen['leaves'])
    s.end()

DU4, GC16 = 7, 2
def test_pages():
    """A page comes in one clean refresh, also when all of it is a film (Home, the Terminal), and what moves on it begins after that. Never in the fast mode, which leaves it unfinished."""
    s = Sim(); s.at_home()
    for i in range(4):
        s.until(lambda t: not s.sent()[0], 'all is finished'); pale, r = s.comes('clip')
        ok([m for m, part in r] in ([DU4], [GC16]) and not pale, 'a page that is all film comes in one refresh, and nothing is left to do: %s, %d dots' % (r, pale))
        time.sleep(1.2 + i / 5); r = s.sent()[1]; ok(r and max(part for m, part in r) < .1, 'and then only what moves on it: %s' % r); s.home(); s.at_home()
    s.end()
def test_real_pages():
    if 'home' not in REAL: return
    s = Sim(real=True); s.at_home()
    for a in REAL[1:] * 2:
        for go in (a, 'home'):
            time.sleep(random.uniform(.3, 1.2)); r = s.comes(go)[1]
            ok({m for m, part in r if part > .75} <= {DU4, GC16}, '%s comes clean: %s' % (go, r))
    s.end()

def test_memory():
    s = Sim(); s.at_home()
    s.open('list'); s.shown('list'); s.tap(500, 180); time.sleep(.3); s.swipe(500, 1200, 500, 300, 100); s.until(lambda t: t['rests'] and t['top'] > 800, 'scrolled'); time.sleep(.3); top = s.state()['top']; s.home(); s.at_home()
    s.open('plain1'); s.shown('plain1'); s.tap(500, 700); s.home(); s.at_home()
    s.say('memory 1000'); s.until(lambda t: t['open'] == ['plain1*', 'list*'], 'memory is short: the apps are ended, and stay in the list'); ok(s.log().find('list makes room') < s.log().find('plain1 makes room'), 'the one unused the longest first')
    s.say('memory 900000'); s.cards(); p = s.dump(); ok(min(p[y * W + x] for y in range(100, 640) for x in range(580, 960)) < 200, 'their pictures are still there')
    s.tap(772, 400); st = s.shown('list', 'a tap starts it again'); ok(st['top'] == top, 'at its place: %d %d' % (st['top'], top))
    for i in range(3): s.swipe(500, 300, 500, 1300, 60); time.sleep(.5)
    s.until(lambda t: t['rests'] and t['top'] == 0, 'the top'); time.sleep(.3); ok(row_dark(s.dump(), 122), 'and with its mark')
    s.end()

def test_leak():
    s = Sim(); s.at_home()
    for a in ('list', 'plain1'): s.open(a); s.shown(a); s.home(); s.at_home()
    before = s.state(); names = lambda: set(glob.glob(SHM + '/ink-*')); files = names()
    rss = lambda: int(subprocess.run(['ps', '-o', 'rss=', '-p', str(s.p.pid)], capture_output=True, text=True).stdout or 0) if MAC else int([l for l in open('/proc/%d/status' % s.p.pid) if 'VmRSS' in l][0].split()[1])
    m = 0
    for i in range(67): # Home, an app, the other one, Home: 201 switches
        s.before(); a = s.until(lambda t: t['front'] != 'home' and not t['due'], 'switch %d' % i, 2)['front']
        s.before(); s.until(lambda t: t['front'] not in ('home', a) and not t['due'], 'and on', 2)
        s.home(); s.at_home()
        if i == 20: m = rss()
    after = s.state(); ok(after['fds'] == before['fds'], 'no file stays open: %d, %d' % (before['fds'], after['fds'])); ok(names() == files, 'nothing in shared memory')
    ok(rss() - m < 3000, 'no memory gets lost: %d KB, then %d' % (m, rss())); ok(len(s.apps()) == 3, 'three apps run: %s' % s.apps())
    s.end()

def test_close():
    s = Sim(); s.at_home(); s.open('list'); s.shown('list'); s.home(); s.at_home(); before = s.state()['fds']
    for i in range(6):
        s.open('plain2'); s.shown('plain2'); s.cards(); s.swipe(280, 500, 285, 150); s.until(lambda t: 'plain2' not in t['open'], 'closed'); s.home(); s.at_home()
    s.until(lambda t: t['fds'] == before, 'six starts and ends leave no file open'); ok(len(s.apps()) == 2, 'and no program')
    s.end()

def test_again_keys():
    """An app whose keyboard was open has it again when Ink comes back: else it would think it is open, and no tap could open it."""
    s = Sim(); s.at_home(); s.open('typist'); s.shown('typist'); time.sleep(.6); dark = row_dark(s.dump(), 1266, 860, 1040); s.p.kill(); s.p.wait(); n = Sim(again=True, folder=s.dir)
    n.shown('typist', 'the app is in front again'); time.sleep(1); ok(dark and row_dark(n.dump(), 1266, 860, 1040), 'and its keyboard is there, as before'); n.end()
def test_again():
    s = Sim(); s.at_home(); s.open('plain1'); s.shown('plain1'); s.home(); s.at_home(); s.open('list'); s.shown('list'); time.sleep(.2)
    s.swipe(500, 1200, 500, 300, 100); s.until(lambda t: t['rests'] and t['top'] > 800, 'scrolled'); time.sleep(1.2); st = s.state(); picture = s.dump(); kids = s.apps()
    s.p.kill(); s.p.wait(); t = time.time(); n = Sim(again=True, folder=s.dir)
    n.shown('list', 'after kill -9 the app in front is in front again'); print('  the picture is back %.0f ms after the new start' % (1000 * (time.time() - t)))
    st2 = n.until(lambda t: len(t['open']) == 2, 'the others too')
    ok(st2['open'] == st['open'], 'in the same order: %s %s' % (st['open'], st2['open'])); ok(st2['top'] == st['top'], 'at the same place'); time.sleep(.8); ok(n.dump() == picture, 'with the same picture')
    ok(s.apps() == kids, 'and nothing was started twice')
    n.home(); n.at_home(); n.before(); n.shown('list'); n.tap(500, 500); time.sleep(.5); ok(n.dump() != picture, 'and it answers'); n.end()

def test_sheet():
    s = Sim(); s.at_home(); s.open('list'); s.shown('list'); time.sleep(.4); a = s.dump(); s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'], 'down from the top right: the sheet'); p = s.dump(); ok(p[:700 * W] == bytes([200]) * 700 * W, 'whole and sharp')
    beside = a[700 * W:]; ok(p[700 * W:] == beside, 'everything beside it stays as it was')
    s.tap(500, 300); time.sleep(.2); p = s.dump(); ok(p[0] == 150 and p[700 * W:] == beside, 'a tap is for the sheet, not for the page under it')
    s.tap(500, 1000); s.until(lambda t: not t['sheet'] and not t['due'], 'a tap beside it closes it'); ok(s.dump() == a, 'the page is as before')
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'], 'again'); s.home(); st = s.until(lambda t: not t['sheet'], 'Home closes it'); ok(st['front'] == 'list', 'and only it')
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'], 'again'); s.tap(50, 300); ok(s.p.wait(4) == 11, '"restart" goes to own-init'); s.gone()

def test_ultra():
    """The hard battery saver: what needs the Wi-Fi or only moves does not open, and nothing runs on by itself."""
    s = Sim(); s.at_home(); d = s.dir; wifi = lambda: open(d + '/wifi').read().strip() if os.path.exists(d + '/wifi') else '1'
    with open(d + '/apps.txt', 'a') as f: f.write(''.join('%s new %s/list\n' % (a, d) for a in ('video', 'web', 'books')))
    def opens(a): s.say('open ' + a); s.shown(a)
    def asked(a, front): s.say('open ' + a); t = s.until(lambda t: t['sheet'] and not t['due'], a + ': he is asked'); ok(t['front'] == front and a not in t['open'], a + ' does not open: %s' % t); time.sleep(.3)
    opens('video'); opens('books'); s.say('saver 2'); s.until(lambda t: wifi() == '0', 'ultra: the Wi-Fi is off'); time.sleep(.6); ok(sum(c.startswith(d + '/list') for _, _, c in processes()) == 1, 'what lay open behind the page has ended')
    a = s.dump(); asked('video', 'books'); s.file('ultra asks', s.dump()); ok(s.dump() != a, 'he sees the question'); s.tap(500, 1400); s.until(lambda t: not t['sheet'] and not t['due'], 'a tap beside it: no'); ok(s.dump() == a and s.state()['front'] == 'books', 'and the page is as before')
    s.tap(500, 180); s.until(lambda t: t['rests'] and t['whole'], 'a long page'); time.sleep(.4)
    s.swipe(500, 1100, 500, 700, 90); t = [(time.sleep(.1), s.state()['top'])[1] for _ in range(9)]; ok(600 < t[-1] < 1800 and len(set(t)) <= 3 and t[-1] == t[-5], 'the page is at once where it would have rolled to: %s' % t)
    asked('web', 'books'); s.home(); s.until(lambda t: not t['sheet'], 'the Home gesture closes the question'); open(d + '/wifi', 'w').write('1'); opens('web'); open(d + '/wifi', 'w').write('0'); s.home(); s.at_home()
    s.tap(500, 700); time.sleep(.5); s.home(); s.at_home(); asked('video', 'home'); q = s.dump(); yes = question_yes(q); s.tap(*yes); s.shown('video'); ok(open(d + '/power').read().startswith('saver=1'), 'Use Normal: the saver goes on as normal, and the app opens'); ok(wifi() == '1', 'with the Wi-Fi back')
    s.home(); s.at_home(); s.say('saver 0'); s.quit() if hasattr(s, 'quit') else (s.p.kill(), s.gone())
def question_yes(p): # the left one of the two buttons: found by the long lines of their upper edges
    best = [(sum(v < 100 for v in p[y * W + x:y * W + x + 150]), y, x) for y in range(100, H - 100, 2) for x in range(40, W - 190, 40)]; top = [b for b in best if b[0] > 135]; y = max(b[1] for b in top) if top else 700
    x = min(b[2] for b in top if b[1] > y - 12) if top else 300; return x + 80, y - 30
def test_soft():
    """What moved is on the display as it is on the page when it rests. Home scrolls, and what scrolls is pure black and white."""
    s = Sim(real=True); s.at_home(); end, still = time.time() + 60, 0
    while still < 5 and time.time() < end: still = 0 if s.state()['cells'] else still + 1; time.sleep(.4)
    glass, page = s.dump('glass'), s.dump('page')
    hard = sum(1 for a, b in zip(page, glass) if a != b and abs(a - b) > 40)
    ok(not any(60 < b < 200 for b in page) and sum(b < 60 for b in page) > 50000, 'Home is there, in pure black and white'); ok(not hard, 'and so has the display after the show: %d dots are hard' % hard)
    s.quit() if hasattr(s, 'quit') else (s.p.kill(), s.gone())
def test_panel():
    """The real Control Panel, and the dark look."""
    s = Sim(plain=('panel',)); s.at_home(); s.open('list'); s.shown('list'); s.tap(500, 180); s.swipe(500, 1100, 500, 500, 100); s.until(lambda t: t['rests'] and t['top'] > 700, 'scrolled'); time.sleep(.5); a = s.dump()
    def pull(): s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'the panel is open'); time.sleep(.3); return s.dump()
    def closed(what): s.until(lambda t: not t['sheet'] and not t['due'] and t['whole'], what); time.sleep(.4)
    p = pull(); ok(p[640 * W:] == a[640 * W:], 'the page beside it stays as it was')
    s.tap(300, 202); time.sleep(.3); q = s.dump(); ok(q[130 * W:270 * W] != p[130 * W:270 * W] and q[290 * W:] == p[290 * W:], 'a tap on the light moves the knob, and nothing else')
    s.swipe(300, 202, 700, 202, 300); time.sleep(.4); ok(s.dump()[130 * W:270 * W] != q[130 * W:270 * W], 'and a finger drags it'); ok(s.state()['sheet'], 'which does not close it')
    s.tap(1000, 700); closed('a tap beside it closes it'); ok(s.dump() == a, 'the page is as before')
    p = pull(); s.tap(640, 372); s.until(lambda t: t['sheet'] and not t['due'], 'dark'); time.sleep(.5); q = s.dump(); mean = lambda x: sum(x) / len(x)
    ok(mean(q) < 60 < 195 < mean(p), 'dark: %.0f, light: %.0f' % (mean(q), mean(p)))
    s.tap(1000, 700); closed('closed'); d = s.dump(); st = s.state(); ok(st['top'] > 700, 'he is where he was'); ok(mean(d) < 60, 'the page is dark: %.0f' % mean(d)); ok(s.on_glass(d), 'and the display has just that')
    s.home(); s.at_home(); time.sleep(.6); s.before(); s.shown('list'); time.sleep(.5); ok(s.dump() == d, 'coming back: still the same')
    pull(); s.tap(640, 372); s.until(lambda t: t['sheet'] and not t['due'], 'light again'); time.sleep(.5); s.tap(1000, 700); closed('closed'); ok(s.dump() == a, 'as it was in the beginning, mark and place too')
    pull(); s.tap(134, 540); closed('a picture: the panel goes first'); ok(open(s.dir + '/shot.pgm', 'rb').read()[-W * 1448:] == a, 'and is not in it') # W: a row of the file
    def hold(x, y): s.say('down %d %d' % (x, y)); time.sleep(.85); s.say('up'); time.sleep(.3)
    p = pull(); s.tap(290, 372); time.sleep(.3); q = s.dump(); ok(s.state()['sheet'] and q != p, 'a tap on Wi-Fi switches it, and the panel stays'); s.tap(290, 372); time.sleep(2.4); ok(s.dump() == p, 'and again, once the network is read anew')
    hold(640, 372); ok(s.state()['sheet'] and s.state()['front'] == 'list', 'holding another symbol does nothing'); ok(s.dump() == p, 'it stays as it was')
    hold(290, 372); s.until(lambda t: t['front'] == 'wifi' and not t['sheet'], 'holding Wi-Fi closes the panel and opens the networks'); s.shown('wifi'); s.home(); s.at_home(); s.open('list'); s.shown('list')
    p = pull(); s.tap(786, 540); time.sleep(.3); ok(s.state()['sheet'] and s.dump() != p, 'restart asks first'); s.tap(820, 210); time.sleep(.3); ok(s.dump() == p, 'no: as before')
    s.tap(786, 540); time.sleep(.3); s.tap(600, 210); ok(s.p.wait(4) == 11, 'yes: it goes to own-init'); s.gone()

def test_goodbye():
    """Ink ends on purpose: the apps save and go at once."""
    s = Sim(); s.at_home(); s.open('list'); s.shown('list'); s.tap(500, 180); s.tap(500, 380); time.sleep(.3); s.say('end'); s.p.wait(4); t = time.time()
    while s.apps() and time.time() - t < 3: time.sleep(.05)
    ok(not s.apps(), 'nobody stays: %s' % s.apps()); ok(open(s.dir + '/places/list').read().split()[1:3] == ['0', '2'], 'and its place is kept: ' + open(s.dir + '/places/list').read()); s.gone()

def test_typing():
    """The keyboard under an app: fingers on the real keys, through touch/, keys/ and the socket into the app's text."""
    s = Sim(words=True); s.at_home(); s.open('typist'); s.shown('typist'); time.sleep(.5); a = s.dump(); TOP = 846
    ok(a[TOP * W:] != bytes([255]) * (H - TOP) * W and row_dark(a, 1266, 860, 1040), 'the keyboard is there, with its black return key')
    rows = [('qwertyuiop', 22, 942), ('asdfghjkl', 73, 1036), ('zxcvbnm', 176, 1130)]
    def key(c):
        if c == ' ': return 500, 1266
        for letters, x, y in rows:
            if c in letters: return x + 103 * letters.index(c) + 46, y + 42
    def write(text):
        for c in text: x, y = key(c); s.say('down %d %d' % (x, y)); time.sleep(.05); s.say('up'); time.sleep(.09)
    def place(): s.home(); s.at_home(); time.sleep(.2); return open(s.dir + '/places/typist').read()
    s.say('down %d %d' % key('h')); time.sleep(.12); p = s.dump(); x, y = key('h'); ok(p[(y - 30) * W + x - 30] != a[(y - 30) * W + x - 30], 'a key under a finger turns dark'); s.say('up'); time.sleep(.1)
    write('ello world'); time.sleep(.5); p = s.dump(); ok(p[:120 * W] != a[:120 * W], 'the app shows the letters'); ok(s.on_glass(p[:120 * W]), 'the display too')
    got = place(); ok(got.split('\n', 1)[-1].strip().lower() == 'hello world', 'typed: %r' % got)
    s.before(); s.shown('typist'); time.sleep(.5); ok(s.dump()[TOP * W:] != bytes([255]) * (H - TOP) * W and row_dark(s.dump(), 1266, 860, 1040), 'coming back: the keyboard is there again')
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'], 'a sheet over it'); s.tap(*key('q')); s.until(lambda t: not t['sheet'] and not t['due'], 'a tap beside the sheet closes it'); time.sleep(.3)
    s.tap(500, 400); time.sleep(.4); ok(not row_dark(s.dump(), 1266, 860, 1040), 'the app closes the keyboard: the page is there again')
    s.tap(500, 400); time.sleep(.4); write('s'); time.sleep(.3); got2 = place(); ok(len(got2) == len(got) + 1, 'the tap beside the sheet typed nothing: %r' % got2); s.end()

def turned(p): # the page he sees, as dots of the glass
    out = bytearray(W * H)
    for y in range(W): out[W - 1 - y::W] = p[y * H:y * H + H]
    return bytes(out)
class Side: # fingers as he holds it: x from 0 to 1447, y from 0 to 1071
    def __init__(self, s): self.s = s
    def tap(self, x, y, wait=.25): self.s.tap(W - 1 - y, x, wait)
    def swipe(self, x0, y0, x1, y1, ms=120, rest=0): self.s.swipe(W - 1 - y0, x0, W - 1 - y1, x1, ms, rest)
    def pull(self, what): self.swipe(1300, 30, 1300, 400); self.s.until(lambda t: t['sheet'] and not t['due'], what); time.sleep(.3)

def rotate(s, what): s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], what); time.sleep(.3); s.tap(880, 372)
def test_turn_page():
    """A page that lies sideways: he turns it in the Control Panel, and everything goes with it."""
    s = Sim(plain=('panel',)); h = Side(s); s.at_home(); LOOK = lambda p, x, y: p[y * H + x]
    s.open('plain1'); s.shown('plain1'); rotate(s, 'the panel over an app that cannot turn'); time.sleep(.3); st = s.state(); ok(st['sheet'] and not st['turned'], 'the page stays, and the panel shows the switch'); s.tap(500, 1000); s.until(lambda t: not t['sheet'], 'closed'); s.say('rotate'); time.sleep(.2); s.home(); s.at_home()
    s.open('turner'); s.shown('turner'); time.sleep(.4); up = s.dump(); s.file('upright', up); rotate(s, 'the panel over one that can'); s.until(lambda t: t['turned'] and not t['sheet'] and not t['due'], 'Rotate turns it, and the panel goes'); time.sleep(.5)
    p = s.dump(); s.file('turned', p); ok(LOOK(p, 1420, 1000) == 85 and LOOK(p, 5, 5) == 0 and LOOK(p, 700, 350) == 170, 'the app has painted a page of 1448 x 1072'); time.sleep(1.2); ok(s.on_glass(turned(p)), 'the glass has it, its top at the right edge')
    def at(x, y): return W - 1 - y, x
    s.say('down %d %d' % at(700, 350)); time.sleep(.12); q = s.dump(); ok(LOOK(q, 700, 350) == 85 and LOOK(q, 700, 420) == LOOK(p, 700, 420), 'the button under his finger turns dark'); s.say('up'); time.sleep(.4); ok(s.dump() == p, 'and light again')
    h.tap(1100, 300)
    h.pull('the panel comes from the top as he holds it'); q = s.dump(); s.file('turned-panel', q); ok(q[640 * H:] == p[640 * H:], 'the page beside it stays as it was'); time.sleep(1.2); ok(s.on_glass(turned(q)), 'the glass has just that')
    h.tap(300 + 188, 202); time.sleep(.3); ok(s.dump()[130 * H:270 * H] != q[130 * H:270 * H] and s.state()['sheet'], 'a tap on the light moves the knob'); h.tap(100, 200); s.until(lambda t: not t['sheet'] and not t['due'], 'a tap beside it, at its left, closes it'); time.sleep(.3); ok(s.dump() == p, 'the page is as before')
    h.pull('again'); h.tap(134 + 188, 540); s.until(lambda t: not t['sheet'] and not t['due'], 'a picture'); time.sleep(.3); shot = open(s.dir + '/shot.pgm', 'rb').read(); ok(shot[:12] == b'P5 1448 1072' and shot[-W * H:] == p, 'is as he saw it')
    h.tap(1400, 50); s.until(lambda t: t['sheet'] and not t['due'], 'the sheet "Ask"'); time.sleep(.4); q = s.dump(); s.file('turned-ask', q); st = s.state(); ok(st['turned'], 'the page stays turned'); at_ = [i for i in range(W) if q[i * H:i * H + H] != p[i * H:i * H + H]]; ok(at_ and at_[-1] < 620 and at_[-1] - at_[0] > 250, 'it lies across the turned page, and changes only its own place: rows %s' % [at_ and at_[0], at_ and at_[-1]]); time.sleep(1.2); ok(s.on_glass(turned(q)), 'the glass has just that')
    h.tap(1300, 1000); s.until(lambda t: not t['sheet'] and not t['due'], 'a tap below it puts it away'); time.sleep(.3); ok(s.dump() == p and s.state()['turned'], 'the page is as before')
    h.tap(1200, 800); time.sleep(.3); q = s.dump(); s.file('turned-word', q); ok(sum(LOOK(q, x, y) == 0 for y in range(760, 840) for x in range(1050, 1340)) > 150, "Ink's word lies beside his finger"); time.sleep(2.7); ok(s.dump() == p, 'and goes')
    h.swipe(724, 1064, 724, 620, 60, rest=.45); s.until(lambda t: t['cards'] and not t['due'], 'the open apps'); q = s.dump(); s.file('turned-cards', q); ok(LOOK(q, 41 + 700 * 428 // 1448, 339 + 350 * 317 // 1072) == 170, 'a turned page has a wide card'); ok(q[H * 500 + 510:H * 500 + 930] != q[H * 180 + 510:H * 180 + 930], 'the other one a high card beside it')
    h.tap(700, 500); s.shown('plain1', 'a tap opens that'); ok(not s.state()['turned'], 'which is upright'); s.cards('and the other way'); s.file('cards', s.dump()); s.tap(772, 350); s.shown('turner'); time.sleep(.3); ok(s.state()['turned'] and s.dump() == p, 'the turned one is as he left it')
    h.tap(200, 900); time.sleep(.6); q = s.dump(); s.file('turned-keys', q); ok(s.state()['turned'] and sum(q[906 * H + 1040:906 * H + 1420]) < 380 * 128 and q[:528 * H] == p[:528 * H], 'it opens the keyboard: the page stays turned, with the keys under it'); h.tap(200, 510); time.sleep(.6); ok(s.dump() == p, 'it closes it: as before'); h.tap(900, 620); time.sleep(.2)
    h.swipe(724, 1064, 724, 620, 60); s.at_home('Home, from the lower edge as he holds it'); ok(not s.state()['turned'], 'Home is upright'); got = open(s.dir + '/places/turner').read(); ok(got == '0\n1 900 620', 'the taps were where he meant: %r' % got)
    s.end()
def test_turn_kept():
    s = Sim(plain=('panel',)); h = Side(s); s.at_home(); s.open('turner'); s.shown('turner'); time.sleep(.4); up = s.dump(); rotate(s, 'the panel'); s.until(lambda t: t['turned'] and not t['due'], 'turned'); time.sleep(.4); p = s.dump(); h.swipe(724, 1064, 724, 620, 60); s.at_home()
    s.say('memory 1000'); s.until(lambda t: t['open'] == ['turner*'], 'memory is short: it is ended'); s.say('memory 900000'); s.cards(); s.tap(280, 350); s.shown('turner'); time.sleep(.4); ok(s.state()['turned'] and s.dump() == p, 'started again: still turned')
    h.swipe(5, 500, 420, 500); s.at_home('Back, from the left edge as he holds it'); s.before(); s.shown('turner'); time.sleep(.3); s.p.kill(); s.p.wait(); n = Sim(again=True, folder=s.dir); n.shown('turner', 'after a crash of Ink'); time.sleep(.5); ok(n.state()['turned'] and n.dump() == p, 'still turned')
    n.swipe(W - 30, 1300, W - 400, 1300); n.until(lambda t: t['sheet'] and not t['due'], 'the panel'); time.sleep(.3); n.tap(W - 372, 880 + 188); n.until(lambda t: not t['turned'] and not t['due'] and not t['sheet'], 'Rotate again: upright'); time.sleep(.4); ok(n.dump() == up, 'as in the beginning'); n.end()

class Wide: # the app "wide": which line stands where
    TOP, LINE, KEYS = 120, 96, {'qwertyuiop': (24, 660), 'asdfghjkl': (94, 742), 'zxcvbnm': (228, 824)}
    def __init__(self, s): self.s, self.h = s, Side(s)
    def whole(self, p, turned, top, end, what): # every 7th row is that of the paper which belongs there, over the whole width
        w = H if turned else W; bad = []
        for y in range(self.TOP, end, 7):
            line = (top + y - self.TOP) // self.LINE; row = p[y * w:y * w + w]; is_ = sum((row[120 + 40 * b] < 128) << b for b in range(12))
            if is_ != line or row[w - 34] != line % 2 * 255: bad.append((y, line, is_, row[w - 34]))
        ok(not bad and p[10 * w + w - 30] == 0, '%s: %d rows are wrong, such as %s' % (what, len(bad), bad[:3]))
    def rests(self, what): self.s.until(lambda t: t['rests'] and not t['due'] and t['whole'], what); time.sleep(.3); return self.s.state()
    def key(self, c): return next((x + 141 * r.index(c) + 65, y) for r, (x, y) in self.KEYS.items() if c in r) if c != ' ' else (700, 906)
    def write(self, text):
        for c in text: x, y = self.key(c); self.s.say('down %d %d' % (W - 1 - y, x)); time.sleep(.05); self.s.say('up'); time.sleep(.09)

def test_turn_paper():
    """A paper that scrolls on a turned page: the finger, the run after it, the ring many times round, the thing under his finger, turning while it moves."""
    s = Sim(plain=('panel',)); w = Wide(s); h = w.h; s.at_home(); s.open('wide'); s.shown('wide'); time.sleep(.4); s.swipe(500, 1200, 500, 500, 100); top = w.rests('scrolled')['top']; ok(top > 700, 'it runs'); w.whole(s.dump(), 0, top, H, 'upright')
    rotate(s, 'the panel over a paper'); s.until(lambda t: t['turned'] and not t['due'] and not t['sheet'], 'Rotate turns it'); st = w.rests('it stands'); p = s.dump(); s.file('turned-paper', p); ok(st['top'] == top, 'the same row'); w.whole(p, 1, top, W, 'turned'); time.sleep(1.2); ok(s.on_glass(turned(p)), 'the glass has it')
    s.say('down %d %d' % (W - 1 - 700, 700)); time.sleep(.12); q = s.dump(); y = 700 - (700 - w.TOP + top) % 96; ok([i for i in range(W) if q[i * H:i * H + H] != p[i * H:i * H + H]] == list(range(y, y + 96)) and q[(y + 9) * H + 600] == p[(y + 9) * H + 600] ^ 255, 'the thing under his finger turns dark, where it is'); s.say('up'); time.sleep(.4); line = (top + 700 - w.TOP) // 96
    s.say('down %d %d' % (W - 1 - 900, 700)); time.sleep(.06)
    for y in range(880, 480, -20): s.say('move %d %d' % (W - 1 - y, 700)); time.sleep(.02)
    time.sleep(.4); st = s.state(); ok(330 < st['top'] - top <= 400, 'the paper follows his finger, from where it surely moved: %d' % (st['top'] - top)); w.whole(s.dump(), 1, st['top'], W, 'under his finger'); s.say('up'); st = w.rests('and stays'); far = st['top']
    for i in range(9): # more than twice round the ring; what he sees on the way is always whole
        h.swipe(700, 1000, 700, 300, 90); time.sleep(.25)
        if i % 3 == 2: a = s.state()['top']; p = s.dump(); b = s.state()['top']; a == b and w.whole(p, 1, a, W, 'on the way')
    st = w.rests('far down'); ok(st['top'] > far + 2 * 3216, 'far down: %d' % st['top']); w.whole(s.dump(), 1, st['top'], W, 'round the ring'); h.swipe(700, 300, 700, 900, 90); st = w.rests('back up'); w.whole(s.dump(), 1, st['top'], W, 'and back'); q = s.dump(); time.sleep(1.2); ok(s.on_glass(turned(q)), 'on the glass, too')
    for how in ('turned', 'upright', 'turned'): # in the middle of a run, without him: the new page stands, whole
        now = s.state()['turned']; (h if now else s).swipe(500, 900, 500, 300, 60); time.sleep(.2); st = s.state(); ok(not st['rests'], 'it runs'); s.say('rotate'); s.until(lambda t: t['turned'] != now and not t['due'], 'turned while it runs'); st = w.rests('then it stands'); w.whole(s.dump(), st['turned'], st['top'], W if st['turned'] else H, 'after a turn in the middle of a run')
    now = s.state()['turned']; s.say('down 500 700'); time.sleep(.05)
    for i in range(8): s.say('move %d %d' % (500 + 25 * i, 700 + 25 * i)); time.sleep(.02)
    s.say('rotate'); s.until(lambda t: t['turned'] != now and not t['due'], 'turned under his finger'); s.say('move 600 600'); time.sleep(.05); s.say('move 500 500'); s.say('up'); st = w.rests('the finger that began before means nothing now'); w.whole(s.dump(), st['turned'], st['top'], W if st['turned'] else H, 'whole again')
    if not st['turned']: s.say('rotate'); s.until(lambda t: t['turned'] and not t['due'], 'turned'); w.rests('at rest')
    p = s.dump(); time.sleep(.3); h.swipe(724, 1064, 724, 620, 60, rest=.45); s.until(lambda t: t['cards'] and not t['due'], 'the open apps'); s.file('turned-paper-card', s.dump()); h.tap(250, 500); s.shown('wide'); time.sleep(.4); ok(s.state()['turned'] and s.dump() == p, 'and back: as he left it')
    h.swipe(724, 1064, 724, 620, 60); s.at_home(); time.sleep(.2); ok(open(s.dir + '/places/wide').read().split()[1] == str(line), 'he tapped the line he saw: %d' % line); s.end()

def test_turn_typing():
    """The keyboard on a turned page: typed, slid, the space bar as a cursor, held; opened and closed by a tap; and turned while it is open."""
    s = Sim(plain=('panel',), words=True); w = Wide(s); h = w.h; s.at_home(); s.open('wide'); s.shown('wide'); time.sleep(.4); rotate(s, 'the panel'); s.until(lambda t: t['turned'] and not t['due'] and not t['sheet'], 'turned'); w.rests('at rest'); a = s.dump()
    h.tap(500, 1000); time.sleep(.6); p = s.dump(); s.file('turned-typing', p); w.whole(p, 1, 0, 528, 'a tap in the lowest rows opens the keyboard: 528 rows are free'); ok(p[528 * H:] != a[528 * H:] and sum(p[906 * H + 1040:906 * H + 1420]) < 380 * 128, 'and below them are the keys, the black one at the right'); time.sleep(1); ok(s.on_glass(turned(p)), 'on the glass as well')
    said = lambda: open(s.dir + '/places/wide').read().split('\n', 1)[1].split(' ', 1)[1]
    def place(): h.swipe(724, 1064, 724, 620, 60); s.at_home(); time.sleep(.2); t = said(); s.before(); s.shown('wide'); time.sleep(.4); return t
    x, y = w.key('h'); s.say('down %d %d' % (W - 1 - y, x)); time.sleep(.12); q = s.dump(); ok(q[(y - 25) * H + x - 45] == p[(y - 25) * H + x - 45] ^ 255, 'the key under his finger turns dark'); s.say('up'); time.sleep(.1); w.write('ello world'); time.sleep(.4); got = place(); ok(got.lower() == 'hello world', 'typed: %r' % got)
    w.write(' '); path = [w.key(c) for c in 'water']; s.say('down %d %d' % (W - 1 - path[0][1], path[0][0])) # one slide over the letters
    for (x0, y0), (x1, y1) in zip(path, path[1:]):
        for i in range(1, 13): s.say('move %d %d' % (W - 1 - (y0 + (y1 - y0) * i // 12), x0 + (x1 - x0) * i // 12)); time.sleep(.012)
    time.sleep(.03); s.say('up'); time.sleep(.4); got = place(); ok(got.lower() == 'hello world water ', 'slid: %r' % got)
    h.swipe(700, 906, 800, 906, 200, rest=.1); time.sleep(.3); got = place(); ok(got.endswith('>') and '<' not in got, 'the space bar moves the cursor to the right: %r' % got); x, y = w.key('q'); s.say('down %d %d' % (W - 1 - y, x)); time.sleep(.65); s.say('up'); time.sleep(.3); got = place(); ok(got.endswith('1'), 'a held letter gives its sign: %r' % got)
    h.swipe(700, 500, 700, 200, 90); st = w.rests('the paper above the keys scrolls'); ok(st['top'] > 200, 'by %d' % st['top']); w.whole(s.dump(), 1, st['top'], 528, 'above the keys'); top = st['top']
    s.say('rotate'); s.until(lambda t: not t['turned'] and not t['due'], 'turned upright with the keyboard open'); w.rests('at rest'); p = s.dump(); ok(row_dark(p, 1266, 860, 1040), 'the keys lie as on every upright page'); w.whole(p, 0, top, 846, 'and the paper above them'); s.tap(22 + 46, 942 + 42); time.sleep(.3); s.say('rotate'); s.until(lambda t: t['turned'] and not t['due'], 'and back'); w.rests('at rest'); w.write('w'); time.sleep(.3); got = place(); ok(got[-2:].lower() == 'qw', 'he types on in both: %r' % got)
    h.tap(700, 60); w.rests('a tap in the free part closes it'); st = s.state(); w.whole(s.dump(), 1, st['top'], W, 'the paper has the whole page again'); s.end()

def test_turn_ask():
    """Ink's own sheet on a turned page: he can type into it."""
    s = Sim(plain=('panel',), words=True); w = Wide(s); h = w.h; s.at_home(); s.open('turner'); s.shown('turner'); time.sleep(.4); rotate(s, 'the panel'); s.until(lambda t: t['turned'] and not t['due'] and not t['sheet'], 'turned'); time.sleep(.4); p = s.dump()
    h.tap(1400, 50); s.until(lambda t: t['sheet'] and not t['due'], 'the sheet "Ask"'); time.sleep(.4); a = s.dump(); h.tap(700, 400); time.sleep(.6); b = s.dump(); s.file('turned-ask-keys', b); ok(b[528 * H:] != a[528 * H:] and sum(b[906 * H + 1040:906 * H + 1420]) < 380 * 128 and b[:350 * H] == a[:350 * H], 'a tap on its line brings the keys, and the sheet ends above them')
    w.write('why'); time.sleep(.4); q = s.dump(); s.file('turned-ask-typed', q); ok([y for y in range(528) if q[y * H:y * H + H] != b[y * H:y * H + H]] != [], 'he types into the sheet'); h.tap(100, 300); s.until(lambda t: not t['sheet'] and not t['due'], 'a tap beside it closes it'); time.sleep(.4); ok(s.dump() == p, 'the page is as before, without the keys'); s.end()

def test_over():
    """A thing that lies over the paper, and going to a place without painting everything again."""
    s = Sim(); s.at_home(); s.open('over'); s.shown('over'); time.sleep(.6); a = s.dump(); s.tap(500, 700); time.sleep(.4); p = s.dump(); s.file('over', p)
    box = lambda q, x0, y0, x1, y1: b''.join(q[y * W + x0:y * W + x1] for y in range(y0, y1))
    ok(set(box(p, 250, 90, 650, 290)) == {0}, 'it lies over the header and over the paper'); ok(box(p, 0, 0, 250, H) == box(a, 0, 0, 250, H) and box(p, 650, 0, W, H) == box(a, 650, 0, W, H) and box(p, 0, 290, W, H) == box(a, 0, 290, W, H), 'and around it all is as before')
    s.tap(400, 200); time.sleep(.3); ok(s.dump() == p, 'a tap on it is not for the row under it'); s.swipe(500, 1200, 500, 500, 100); time.sleep(.5); ok(s.state()['top'] == 0 and s.dump() == p, 'the paper stands still')
    s.home(); s.at_home(); ok(open(s.dir + '/places/over').read().split()[-1] == '-1', 'the app knows that he tapped the thing'); s.before(); s.shown('over'); time.sleep(.4); ok(s.dump() == p, 'coming back: still there')
    s.tap(500, 700, .43); time.sleep(.4); ok(s.dump() == a, 'gone without a trace'); s.swipe(500, 1200, 500, 900, 300, rest=.3); s.until(lambda t: t['rests'] and t['top'] > 200, 'and the paper scrolls again')
    s.swipe(500, 500, 500, 1300, 100); s.until(lambda t: t['rests'] and t['top'] == 0, 'the top'); time.sleep(.5)
    s.tap(900, 60); st = s.until(lambda t: t['top'] == 300 and t['rests'], 'it goes to a place'); time.sleep(.6); s.home(); s.at_home(); n = int(open(s.dir + '/places/over').read().split()[1]); ok(100 <= n < 600, 'and paints only what is missing: %d rows' % n)
    s.before(); s.shown('over'); time.sleep(.3); s.swipe(500, 1200, 500, 300, 60); time.sleep(.12); s.say('down 500 700'); time.sleep(.06); s.say('up'); time.sleep(.2); s.tap(500, 700); s.until(lambda t: t['rests'], 'at rest'); time.sleep(.4); p = s.dump(); s.tap(500, 1000); time.sleep(.4); a = s.dump()
    ok(set(box(p, 250, 90, 650, 290)) == {0} and box(p, 650, 0, W, H) == box(a, 650, 0, W, H) and box(p, 200, 290, 650, 400) == box(a, 200, 290, 650, 400), 'after a flick too: the rows around it are the right ones')
    s.swipe(500, 500, 500, 1300, 100); time.sleep(.6); there = lambda: set(box(s.dump(), 250, 90, 650, 290)) == {0}
    if not there(): s.tap(500, 700); time.sleep(.4)
    ok(there(), 'it lies over the paper again'); b = s.state()['top']; s.say('down 950 1200'); [(s.say('move 950 %d' % y), time.sleep(.03)) for y in range(1190, 700, -20)]; t = s.state()['top'] - b; s.say('up'); ok(250 < t < 480, 'what goes with the first finger does not stop him: the paper is with him in the same swipe: %d' % t); time.sleep(.6); ok(not there(), 'and it is gone'); s.end()

def wait_for(good, what, seconds=8.0):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.02)
    ok(good(), what)
def test_share():
    """Copy, paste and share: from app to app, to the computer and back."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); from computer import Computer, free_port; port = free_port()
    WORD = lambda p: sum(p[y * W + x] == 0 for y in range(240, 320) for x in range(60, 400)) # black dots where the word stands: below the header
    s = Sim(port=port); s.at_home(); s.open('typist'); s.shown('typist'); time.sleep(.4)
    s.say('text First words'); time.sleep(.3)
    s.tap(100, 60); time.sleep(.35); quiet = WORD(s.dump()); time.sleep(.8); p = s.dump(); ok(WORD(p) > quiet + 150, 'without a computer: the word beside his finger'); s.file('waits', p)
    time.sleep(2.6); ok(WORD(s.dump()) == quiet, 'it goes by itself')
    s.tap(700, 60); time.sleep(.3) # copy
    c = Computer(port); wait_for(lambda: c.board == b'First words', 'what he copied is on the clipboard of the computer: %r' % c.board)
    wait_for(lambda: any(n.endswith(' A_ title.md') for n in os.listdir(c.files)), 'and what waited has come: %s' % os.listdir(c.files))
    note, words = list(c.notes()), ''.join(c.notes().values())
    ok(re.fullmatch(r'# A: title\n\n- kind: text\n- app: Typist\n- source: page 3\n- time: \d{4}-\d\d-\d\d \d\d:\d\d\n\n---\n\nFirst words\n', words) is not None, 'as a note: %r' % words)
    ok(bool(note) and re.fullmatch(r'\d{4}-\d\d-\d\d \d\d\.\d\d A_ title\.md', note[0]) is not None, 'under its name: %s' % note)
    with open(s.dir + '/a file', 'wb') as f: f.write(bytes(range(256)) * 900)
    s.tap(300, 60); wait_for(lambda: os.path.exists(c.files + '/Its name.txt'), 'a file'); time.sleep(.25); p = s.dump(); s.file('sent', p)
    ok(open(c.files + '/Its name.txt', 'rb').read() == bytes(range(256)) * 900, 'it is whole'); ok(sum(p[y * W + x] == 0 for y in range(240, 320) for x in range(200, 420)) > 150, '"Sent" below the header')
    c.copy('Grüße from there'); time.sleep(1.2)
    s.tap(900, 60); time.sleep(.4); s.home(); s.at_home(); time.sleep(.2); got = open(s.dir + '/places/typist').read(); ok(got.split('\n', 1)[-1].strip() == 'Grüße from there', 'what the computer copied can be pasted: %r' % got)
    s.open('plain1'); s.shown('plain1'); s.home(); s.at_home(); import keep; keep.put(c.state, keep.FILE, 'new book.txt', b'words'); c.line.wake(); wait_for(lambda: os.path.exists(s.dir + '/files/new book.txt'), 'a file from the computer'); time.sleep(.5)
    s.before(); s.shown('plain1'); s.home(); s.at_home(); time.sleep(.2); got = open(s.dir + '/places/plain1').read(); ok(got.split()[-1] == '1', 'an app he does not see hears the name of its folder, once: %r' % got); c.end(); ok(s.log().count('the computer is here') == 1, 'one line, once'); s.end()
    s = Sim(); s.at_home(); s.open('typist'); s.shown('typist'); time.sleep(.3); s.say('text Alone'); time.sleep(.3); s.tap(700, 60); time.sleep(.3); s.tap(100, 60); time.sleep(.3)
    ok(b'Alone' in open(s.dir + '/clip', 'rb').read(), 'without any line he can still copy'); s.end()

class Sends:
    """For the tests of "two fingers up": the fingers, what the app "shows" reads, and the notes on the computer."""
    def __init__(self, **how):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); import computer
        self.picture, self.Computer, self.port, self.n = computer.picture, computer.Computer, computer.free_port(), 0; self.s = Sim(port=self.port, **how); self.s.at_home()
    def begin(self, app): self.s.say('open ' + app); self.s.shown(app); time.sleep(.5); return self.s.dump()
    def fingers(self, at=((400, 640), (620, 660)), way=(0, -300)): # as two fingers go, each a little behind the other
        for i in range(7):
            for f, (x, y) in enumerate(at): self.s.say('%s %d %d %d' % ('move' if i else 'down', x + way[0] * i // 6, y + way[1] * i // 6, f))
            time.sleep(.02)
        self.s.say('up 0'); self.s.say('up 1'); time.sleep(.12)
    def gives(self, **w): # the files the app "shows" reads
        for n in ('title', 'from', 'missing', 'seen', 'text'): t = w.get(n, b''); open(self.s.dir + '/shows.' + n, 'wb').write(t if isinstance(t, bytes) else t.encode())
    def here(self, what, more=1, seconds=9): # so many more notes have come
        self.n += more; n = self.n; wait_for(lambda: len(self.c.notes()) >= n, what + ', there are %d of %d' % (len(self.c.notes()), n), seconds); time.sleep(.1); ok(len(self.c.notes()) == n, what + ', and only that')
        name = max((f for f in os.listdir(self.c.files) if f.endswith('.md')), key=lambda f: os.stat(self.c.files + '/' + f).st_mtime_ns); return name[:-3], open(self.c.files + '/' + name, encoding='utf-8').read()
    def form(self, name, note, title, app, source, body): return re.fullmatch(re.escape('# %s\n\n- kind: page\n- app: %s\n%s- time: ' % (title, app, '- source: %s\n' % source if source else '')) + r'\d{4}-\d\d-\d\d \d\d:\d\d\n' + re.escape('- picture: %s.png\n\n---\n\n%s' % (name, body)), note) is not None
    def shot(self, name): return self.picture(open(self.c.files + '/' + name + '.png', 'rb').read())
    def left(self): return glob.glob(self.s.dir + '/line/sight-*')

def test_send():
    """Two fingers up: what he looks at goes to the computer, from every app, whatever its texts are."""
    t = Sends(); s = t.s
    # without a computer: it waits. The word goes beside his fingers, and stands in no picture
    t.gives(title='The ferry', **{'from': 'https://example.org/a?b=c'}, seen='Every spring', text='Winter.\nEvery spring\nthe ferry came.'); a = t.begin('shows'); t.fingers(); time.sleep(1); ok(s.dump() != a, 'a word beside his fingers')
    t.fingers(); wait_for(lambda: s.dump() == a, 'it goes by itself'); wait_for(lambda: len(glob.glob(s.dir + '/line/sight-*.parts')) == 2, 'two wait: %s' % t.left())
    c = t.c = t.Computer(t.port); name, note = t.here('both come when the computer is there', 2); ok(re.fullmatch(r'\d{4}-\d\d-\d\d \d\d\.\d\d The ferry( 2)?', name) is not None, 'under names of their own: %s' % os.listdir(c.files))
    ok(t.form(name, note, 'The ferry', 'Shows', 'https://example.org/a?b=c', '## On the screen\n\nEvery spring\n\n## The whole text\n\nWinter.\nEvery spring\nthe ferry came.\n'), 'the form of the note: %r' % note)
    ok(all(t.shot(n[:-3]) == (W, H, a) for n in c.notes()), 'the pictures are the page, dot for dot, without the word'); wait_for(lambda: c.pictures and c.pictures[-1] == (name + '.png', 'The ferry\nhttps://example.org/a?b=c'), 'and on the clipboard, with title and address: %s' % c.pictures)
    wait_for(lambda: not t.left(), 'nothing of it stays on the Kindle: %s' % t.left())
    # chance: names and texts nobody has seen before
    import random; r = random.Random(); seed = r.randrange(1 << 30); r.seed(seed)
    signs = ['a', 'Z', ' ', ' ', '/', '\\', '"', "'", ':', '*', '?', '<', '|', '.', '#', '-', '\n', '\t', '%s', '\u0c24\u0c46', '\u0c32\u0c41\u0c17\u0c41', '\U0001f642', '\U0001f468\u200d\U0001f469\u200d\U0001f467', '\u00e9', 'e\u0301', '\u4e2d', '\r\n', '\x07', '- source: ', '\n---\n']
    some = lambda most: ''.join(r.choice(signs) for _ in range(r.randrange(most)))
    flat = lambda x: re.sub(r'[\x00-\x1f]', ' ', x.replace('\r\n', '\n')); long = lambda x: re.sub(r'[\x00-\x08\x0b-\x1f]', ' ', x.replace('\r\n', '\n'))
    for i in range(16):
        w = dict(title=some(60), seen=some(200), text=some(3000), missing=some(9), **{'from': some(40)}); t.gives(**w); t.fingers(); name, note = t.here('chance %d of seed %d' % (i, seed)); x = {k: (long if k in ('seen', 'text') else flat)(v) for k, v in w.items()}
        body = ('## On the screen\n\n%s\n' % x['seen'] if x['seen'] else '') + ('%s## The whole text\n\n%s\n' % ('\n' if x['seen'] else '', x['text']) if x['text'] else '')
        body += ('\n' if body else '') + '(%s)\n' % x['missing'] if x['missing'] else '' if body else '(There is no text, only the picture.)\n'
        ok(t.form(name, note, x['title'] or 'Shows', 'Shows', x['from'], body), 'chance %d of seed %d: %r became %r %r' % (i, seed, w, name, note)); ok(t.shot(name)[2] == a, 'with its picture')
    t.gives(title=b'broken \xff\xc3', text=b'\xf0\x9f and \xff'); t.fingers(); name, note = t.here('letters that are broken'); ok('broken \ufffd' in note and ' and \ufffd' in note, 'show as such: %r' % note)
    big = ''.join('%d. Every spring the ferry came \u0c24\u0c46\n' % i for i in range(70000)); t.gives(title='Long', text=big); t.fingers(); name, note = t.here('a text of 3 MB', 1, 20); ok(big in note, 'is whole')
    t.gives(title='Same', text='x', seen='x'); t.fingers(); t.fingers(); t.here('one right after the other', 2); ok(sum('# Same\n' in x and x.endswith('---\n\n## On the screen\n\nx\n') for x in c.notes().values()) == 2, 'what is all on the screen is there once'); c.end(); s.end()

def test_send_pages():
    """The same from pages of every kind, and from those that send nothing."""
    t = Sends(plain=('panel',)); s = t.s; c = t.c = t.Computer(t.port); t.gives(title='Kinds', text='all of it'); a = t.begin('shows'); s.until(lambda x: 'the computer is here' in s.log(), 'the computer')
    s.tap(500, 300); time.sleep(.8); b = s.dump(); t.fingers(); name, note = t.here('with the keyboard open'); d = t.shot(name)[2]; ok(all(d[y * W + 300:y * W + 500] == bytes(200) for y in range(700, 800)) and d[:700 * W] == b[:700 * W] and d[800 * W:] == b[800 * W:], 'the password is black, all else is as he saw it'); s.tap(500, 300); time.sleep(.5)
    s.swipe(900, 30, 900, 400); s.until(lambda x: x['sheet'] and not x['due'], 'the panel'); t.fingers(); s.tap(1000, 1300); s.until(lambda x: not x['sheet'], 'closed'); s.cards(); t.fingers(); time.sleep(.8); s.tap(1060, 1300, .4); s.shown('shows'); ok(len(c.notes()) == t.n, 'over a sheet or the open apps nothing is sent')
    s.swipe(900, 30, 900, 400); s.until(lambda x: x['sheet'] and not x['due'], 'the panel'); time.sleep(.3); s.tap(640, 372); time.sleep(.8); s.tap(1000, 1300); s.until(lambda x: not x['sheet'], 'closed'); time.sleep(.5); b = s.dump(); t.fingers(); name, note = t.here('in the dark'); ok(b != a and t.shot(name)[2] == b, 'as he sees it')
    s.until(lambda x: s.dump() != b, 'a word is on the page'); t.fingers(); name, note = t.here('while it is there'); ok(t.shot(name)[2] == b, 'the word is not in the next picture')
    s.say('open turner'); s.shown('turner'); time.sleep(.4); rotate(s, 'the panel'); s.until(lambda x: x['turned'] and not x['due'] and not x['sheet'], 'turned'); time.sleep(.5); b = s.dump(); t.fingers(((700, 700), (700, 900)), (300, 0)); name, note = t.here('turned, up as he holds it'); ok(t.shot(name) == (H, W, b), 'the picture lies as he holds it'); ok(t.form(name, note, 'Turner', 'Turner', '', '(There is no text, only the picture.)\n'), 'an app that says nothing: its name %r' % note)
    c.end(); s.end()

def test_send_ends():
    """He goes on at once, or something does not answer: it arrives all the same."""
    t = Sends(); s = t.s; c = t.c = t.Computer(t.port); s.until(lambda x: 'the computer is here' in s.log(), 'the computer')
    t.gives(title='Closed', text='all of it'); t.begin('shows'); t.fingers(); s.cards(); s.swipe(280, 500, 285, 150); s.until(lambda x: 'shows' not in x['open'], 'closed at once'); name, note = t.here('it still comes'); ok('all of it' in note, 'with its text'); s.home(); s.at_home()
    b = t.begin('dumb'); t.fingers(); time.sleep(.2); s.home(); s.at_home('he goes on meanwhile'); t.begin('hang'); s.tap(500, 500); time.sleep(.2); t.fingers(); t0 = time.time(); name, note = t.here('one that hangs', 1, 14); ok('# Hang\n' in note and time.time() - t0 < 13, 'has gone after 10 s: its name and the picture')
    name, note = t.here('one that never answers', 1, 12); ok('# Dumb\n' in note and t.shot(name)[2] == b, 'the page as it was when the fingers moved')
    t.begin('dumb'); s.tap(500, 300); time.sleep(.6); t.fingers(); s.say('end'); s.p.wait(9); time.sleep(.2); s = t.s = Sim(again=True, folder=s.dir, port=t.port); name, note = t.here('Ink ends in the middle of it, and the next one brings it', 1, 15); ok('because a password was being typed' in note and '- picture' not in note, 'without a picture, for nobody said where the password is')
    wait_for(lambda: not t.left(), 'nothing stays: %s' % t.left()); odd = [f for f in os.listdir(c.files) if not re.search('[.](md|png)$', f)]; ok(not odd and sum(f.endswith('.png') for f in os.listdir(c.files)) == t.n - 1, 'and no other files there: %s' % odd); c.end(); s.end()

def test_ask():
    """The sheet "Ask": over the page, with an answer of the computer, which here is a stand-in."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); from computer import Computer, free_port; port = free_port(); import struct, zlib
    FIRST, SECOND, THIRD, CUT = (210, 290), (536, 290), (860, 290), 64 * W # the buttons; from here on lies the sheet
    def dark(p, y0, y1): return sum(v < 128 for y in range(y0, y1) for v in p[y * W + 60:y * W + 1000]) # dots of ink
    def rests(): # nothing changes any more
        p = s.dump(); end = time.time() + 6
        while time.time() < end:
            time.sleep(.45); q = s.dump()
            if q == p: return p
            p = q
        ok(False, 'the page never rests'); return p
    def done(n, what): wait_for(lambda: sum(t[0] == 'sent' for t in c.told) >= n, what); return rests()
    s = Sim(port=port, words=True); s.at_home(); s.open('typist'); s.shown('typist'); time.sleep(.4); s.say('text Every spring the ferry came'); s.tap(500, 400, .6); page = rests()
    def asks(): s.tap(1040, 60, .5); s.until(lambda t: t['sheet'] and not t['due'], 'the sheet comes'); return rests()
    a = asks(); s.file('ask', a); ok(a[:CUT] == page[:CUT] and a[500 * W:] == page[500 * W:], 'only its own place has changed'); ok(dark(a, 90, 480) > 2000, 'it says something')
    s.tap(500, 1300); s.until(lambda t: not t['sheet'], 'a tap beside it puts it away'); ok(rests() == page, 'and the page is as it was')
    asks(); s.swipe(500, 450, 500, 900); s.until(lambda t: not t['sheet'], 'a pull down as well'); ok(rests() == page, 'the same page'); asks(); s.swipe(3, 700, 500, 700); s.until(lambda t: not t['sheet'], 'and back'); s.shown('typist')
    asks(); s.tap(*FIRST); time.sleep(.6); p = rests(); s.file('ask waits', p); ok(p != a and dark(p, 356, 520) > 300, 'without a computer it says that the question waits'); ok(dark(p, 252, 330) == 0, 'and nothing can be stopped')
    s.tap(500, 1300); s.until(lambda t: not t['sheet'], 'he goes on reading'); ok(rests() == page, 'as before')
    c = Computer(port, claude=True); done(1, 'the question goes when the computer is there: %s' % c.told); q = c.asked()[0]
    ok(rests() == page, 'the answer comes to nobody who is not there'); ok('Every spring the ferry came' in q['text'] and 'A: title, page 3' in q['text'] and 'Explain' in q['text'], 'passage, source and question go along: %r' % q['text'])
    import base64; png = base64.b64decode(q['pictures'][0]); w, h = struct.unpack('>II', png[16:24]); ok(png[:8] == b'\x89PNG\r\n\x1a\n' and (w, h) == (W, H), 'and a picture of the page'); at, data = 8, b''
    while at < len(png): n, kind = struct.unpack('>I4s', png[at:at + 8]); data += png[at + 8:at + 8 + n] if kind == b'IDAT' else b''; at += n + 12
    raw, bits = zlib.decompress(data), png[24]; per, most, wide = 8 // bits, (1 << bits) - 1, 1 + (W * bits + 7) // 8; one = [bytes((v >> (8 - bits * (i + 1)) & most) * 255 // most for i in range(per)) for v in range(256)]
    ok(png[25] == 0 and all(raw[y * wide] == 0 for y in range(H)) and b''.join(b''.join(one[v] for v in raw[y * wide + 1:(y + 1) * wide])[:W] for y in range(H)) == page, 'the page without the sheet, dot for dot')
    ok(not glob.glob(s.dir + '/**/ask-*.png', recursive=True), 'which is not left lying about'); ok(c.talks.list().count(b'\n') == 1, 'the talk is kept')
    asks(); s.tap(*SECOND); p = done(2, 'the second'); s.file('ask done', p); ok(dark(p, 356, 800) > 1500, 'the answer is there'); s.tap(*FIRST); wait_for(lambda: b'It means this, and:' in c.board, 'Copy: %r' % c.board); s.tap(*SECOND); wait_for(lambda: any('It means this' in t for t in c.notes().values()), 'Share: %s' % c.notes())
    s.tap(*THIRD); s.shown('sonnet', 'Continue opens Sonnet'); s.swipe(3, 700, 500, 700); s.shown('typist', 'and back leads to the page'); wait_for(lambda: os.path.exists(s.dir + '/places/sonnet'), 'its place'); talk = open(s.dir + '/places/sonnet').read().split('\n', 1)[-1].strip(); ok(re.fullmatch('[0-9a-f]{8}', talk) is not None and talk.encode() in c.talks.list(), 'with this talk: %r in %r' % (talk, c.talks.list())); rests()
    asks(); s.tap(400, 400); s.until(lambda t: t['keys'], 'our keyboard for his own question') if 'keys' in s.state() else time.sleep(.6); b = rests(); s.file('ask keys', b); ok(dark(b, 860, 1300) > dark(a, 860, 1300), 'the keyboard is there'); s.tap(127, 1080); time.sleep(.3); c.types(' who is slow'); wait_for(lambda: s.dump() != b, 'both keyboards write'); c.types(key='Enter'); time.sleep(1.8); s.file('ask writes', s.dump())
    wait_for(lambda: len(c.asked()) == 3, 'it is asked'); ok('Me: a who is slow' in c.asked()[-1]['text'], 'as he typed it: %r' % c.asked()[-1]['text'][-60:]); m = s.dump(); time.sleep(1); ok(s.dump() != m, 'the answer grows while it is written'); s.tap(*FIRST); p = done(3, 'Stop ends it'); s.file('ask stopped', p); ok(time.time() and dark(p, 356, 520) > 300, 'what was there stays')
    s.tap(500, 1300); asks(); s.tap(400, 400); time.sleep(.6); c.types('make it long'); c.types(key='Enter'); wait_for(lambda: len(c.asked()) == 4, 'a long one'); p = done(4, 'is there'); s.swipe(500, 900, 500, 500); q = rests(); s.file('ask long', q); ok(q != p and q[:350 * W] == p[:350 * W] and s.state()['sheet'], 'it scrolls, the head stays'); s.swipe(500, 500, 500, 700, 300); ok(rests() != q and s.state()['sheet'], 'also back, without closing')
    s.tap(500, 1300); asks(); s.tap(400, 400); time.sleep(.6); c.types('limit'); c.types(key='Enter'); wait_for(lambda: len(c.asked()) == 5, 'one that fails'); p = done(5, 'has an end, too'); s.file('ask failed', p); ok(dark(p, 356, 520) > 300, 'and says why'); s.tap(*FIRST); wait_for(lambda: len(c.asked()) == 6, 'Try again')
    c.end(); s.end()

def test_computer_keys():
    """The keyboard of his computer types into the app in front, as ours does."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); from computer import Computer, free_port; port = free_port()
    s = Sim(port=port); s.at_home(); c = Computer(port); wait_for(lambda: c.heard[-1:] == [(1, 5, b'\1')], 'Ink says that it takes the keys: %r' % c.heard)
    c.types('nobody'); s.open('scribe'); s.shown('scribe'); a = s.dump()
    c.types('Gr\u00fc\u00dfe'); [c.types(key=k) for k in ('Enter', 'Backspace', 'Left', 'Right', 'Up', 'Down', 'Tab', 'Alt+Left', 'Ctrl+c', 'F5', 'Shift+Enter', 'Cmd+z')]; wait_for(lambda: s.dump() != a, 'it is seen')
    c.types(paste='one\ntwo ' + 'x' * 20000); time.sleep(.5); c.line.say(1, 4, b'1234'); wait_for(lambda: c.heard[-1] == (1, 5, b'\x011234'), 'a question is answered with its own bytes')
    for bad in ((1, b'\1\2'), (2, b''), (77, b'x'), (1, b'y' * 3000), (2, b'\xff')): c.line.say(1, *bad)
    time.sleep(.3); s.cards(); c.types('cards'); s.home(); s.at_home(); time.sleep(.3)
    got = open(s.dir + '/places/scribe', encoding='utf-8').read().split('\n', 1)[1]; want = '1 0 0 0 Gr\u00fc\u00dfe;4 0 0 0 ;2 1 0 0 ;5 0 -1 0 ;5 0 1 0 ;5 0 0 -1 ;5 0 0 1 ;6 0 0 0 Tab;6 0 0 0 Alt+Left;6 0 0 0 Ctrl+c;6 0 0 0 F5;6 0 0 0 Shift+Enter;6 0 0 0 Cmd+z;6 0 0 0 Cmd+v;'
    ok(got.startswith(want), 'every key as ours says it, or by its name, in order: %r' % got); ok(re.fullmatch('(1 0 0 0 [^;]?[^;]?;|6 0 0 0 .;)*one\ntwo.*', got[len(want):], re.S) is not None, 'nonsense does no harm, and the pasted words are in the clipboard: %r' % got[len(want):][:90])
    ok(b'x' * 20000 in open(s.dir + '/clip', 'rb').read(), 'all of them')
    s.open('typist'); s.shown('typist'); s.tap(500, 400); time.sleep(.3); s.tap(500, 400); time.sleep(.3); s.tap(500, 400); time.sleep(.3); c.types('closed '); c.types(paste='') # our keyboard is closed; the last one: paste what is there
    time.sleep(.3); s.home(); s.at_home(); time.sleep(.3); ok('closed' in open(s.dir + '/places/typist').read(), 'also when our own keyboard is closed')
    n = len(c.heard); s.open('old'); wait_for(lambda: (1, 5, b'\0') in c.heard[n:], 'an old app has the screen: the computer hears it at once'); c.types('lost'); s.until(lambda t: t['old'] == 0, 'it ends'); wait_for(lambda: c.heard[-1] == (1, 5, b'\1'), 'and that they are for us again'); s.at_home()
    c.end(); s.end()

def test_half():
    """What the computer's half of an app says arrives byte for byte, in order, whatever it is: nothing, a 0, a short word, a long one in pieces, a hundred at once. And the answers go back."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); from computer import Computer, free_port; port = free_port()
    s = Sim(port=port); s.at_home(); c = Computer(port); wait_for(lambda: c.heard[-1:] == [(1, 5, b'\1')], 'the line'); rng = random.Random(); PAGES = 5
    s.open('half'); s.shown('half'); time.sleep(.3); answers = lambda: [(t, b.decode()) for ch, t, b in list(c.heard) if ch == PAGES and t >= 16]
    def says(d):
        n = 0
        for b in d: n = (n * 31 + b + 1) & 0xffffffff
        return '%d %d' % (len(d), n)
    for many in [1, 100, 1, 33, 64] + [rng.randint(1, 100) for _ in range(12)]:
        was = len(answers()); out = []
        for i in range(many):
            size = rng.choice((0, 1, rng.randint(2, 439), 439, 440, rng.randint(441, 9000) if i % 10 == 0 else 7)); kind = rng.randint(16, 127)
            d = bytes(rng.choice((0, 0, rng.randrange(256))) for _ in range(size)); out.append((kind, says(d))); c.line.say(PAGES, kind, d)
        end = time.time() + 5
        while len(answers()) - was < many and time.time() < end: time.sleep(.01)
        got = answers()[was:]; ok(got == out, '%d at once: %d came back, and the first that is wrong is no. %s' % (many, len(got), next((i for i, (a, b) in enumerate(zip(got, out)) if a != b), len(got)))); time.sleep(.25)
    c.end(); s.end()

def test_mouse():
    """The mouse of his computer over the real line: a click, Back, Home, the Control Panel, the wheel; and how long each takes to the display."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); from computer import Computer, free_port; port = free_port()
    s = Sim(port=port); s.at_home(); c = Computer(port); wait_for(lambda: c.heard[-1:] == [(1, 5, b'\1')], 'the line')
    def mouse(button=0, dx=0, dy=0, wheel=0): c.line.say(1, 6, struct.pack('<IBhhh', int(time.monotonic() * 1000) & 0xffffffff, button, dx, dy, wheel))
    def place(x, y): mouse(0, -3000, -3000); mouse(0, round(x / 1.6), round(y / 1.6)); time.sleep(.3)
    def click(): mouse(1); time.sleep(.05); mouse(0)
    s.open('list'); s.shown('list'); place(700, 700); time.sleep(4.5); a = s.dump(); took = []
    for i in range(5): n = s.state()['shows']; t = time.monotonic(); mouse(0, 9, 9); s.until(lambda q: q['shows'] > n, 'it is drawn'); took.append(time.monotonic() - t); time.sleep(.5)
    ok(s.dump() == a, 'the page itself never has the arrow')
    top = s.state()['top']
    for i in range(20): mouse(0, 0, 0, 20); time.sleep(.01)
    s.until(lambda q: q['top'] == top + 640, 'the wheel goes as far as it turned'); time.sleep(.3)
    place(300, 700); click(); s.until(lambda q: s.dump() != a, 'a click is a tap'); mouse(0, -40, 0); time.sleep(.3)
    place(500, 0); click(); s.until(lambda q: q['sheet'] and not q['due'], 'a click at the very top: the Control Panel'); time.sleep(.3); c.types(key='Esc'); s.until(lambda q: not q['sheet'], 'the right button closes it')
    mouse(1); time.sleep(.1); front = s.state()['front']; mouse(3); time.sleep(.2); ok(s.state()['front'] == front, 'the switch ends in a press: nothing')
    c.types(key='Esc'); s.at_home('the right button is Back')
    s.open('list'); s.shown('list'); c.types(key='Cmd+h'); s.at_home('Cmd+h is Home'); c.end(); s.end()
    print('mouse: from the message to the display %.0f ms, at worst %.0f, with the questions of this test' % (sum(took) * 200, max(took) * 1000))

def test_idle():
    s = Sim(); s.at_home(); s.open('list'); s.shown('list'); s.home(); s.at_home(); time.sleep(3)
    a = s.state(); time.sleep(2); b = s.state(); ok(b['turns'] - a['turns'] <= 2, 'nothing happens: Ink sleeps, %d turns in 2 s' % (b['turns'] - a['turns'])); s.end()

def test_panel_facts():
    """The panel shows how strong the Wi-Fi is (three steps, with some tolerance), the percent beside the battery, and whether the computer is linked."""
    s = Sim(plain=('panel',)); s.at_home(); s.open('list'); s.shown('list')
    def put(name, text): open(s.dir + '/' + name, 'w').write(text)
    put('dbm', '-50'); s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'the panel is open'); time.sleep(.3)
    sign = lambda p: b''.join(p[y * W + 60:y * W + 160] for y in range(240, 340))
    steps = {}
    for level, dbm in ((3, -50), (2, -69), (1, -85)):
        put('dbm', str(dbm)); time.sleep(2.4); steps[level] = sign(s.dump())
    ok(len(set(steps.values())) == 3, 'three steps look different'); put('dbm', '-50'); time.sleep(2.4); ok(sign(s.dump()) == steps[3], 'and strong is strong again')
    def want(d): return 1 + (d >= -75) + (d >= -63)
    now, rng = 3, random.Random()
    for d in [rng.randint(-95, -40) for _ in range(5)] + [-64, -62, -64, -62, -66, -67, -78, -79, -73]: # the last ones: a signal that trembles round a limit
        put('dbm', str(d)); time.sleep(2.3); got = [l for l in steps if steps[l] == sign(s.dump())]
        near = -3 <= d + 63 < 3 or -3 <= d + 75 < 3 # within the tolerance of a limit, where it may stay as it was
        ok(got and (got[0] == want(d) or (near and got[0] == now)), 'at %d dBm: step %s, it should be %d%s' % (d, got, want(d), ' or stay %d' % now if near else '')); now = got[0] if got else now
    a = s.dump(); s.file('panel-facts', a); mark = lambda p: sum(p[y * W + x] < 128 for y in range(96, 130) for x in range(900, 962))
    ok(mark(a) > 60, 'percent stand beside the battery: %d' % mark(a)); put('link', ''); time.sleep(2.4); b = s.dump()
    s.file('panel-linked', b); ok(b != a and b[150 * W:] == a[150 * W:] and b[:60 * W] == a[:60 * W], 'the computer is linked: its sign appears on the line of the time, and nothing else changes')
    os.unlink(s.dir + '/link'); time.sleep(2.4); ok(s.dump() == a, 'and goes when it is not')
    s.end()

def test_starter():
    s = Sim(starter=True); s.at_home(); s.open('plain1'); s.shown('plain1')
    def kill_ink():
        for p, up, _ in processes():
            if up == s.p.pid: os.kill(p, signal.SIGKILL)
    kill_ink(); time.sleep(.6); s.shown('plain1', 'starter.c brings Ink back, and the app with it')
    for i in range(4): kill_ink(); time.sleep(.4)
    ok(s.p.wait(3) == 13, 'five crashes in a row: given up with 13'); s.gone()

def test_begin():
    d = tempfile.mkdtemp()
    for name, does in (('begin', 'sleep .2; echo . >> %s/began' % d), ('prog', 'echo . >> %s/runs; [ $(grep -c . %s/runs) = 3 ]' % (d, d))): open(d + '/' + name, 'w').write('#!/bin/sh\n%s\n' % does); os.chmod(d + '/' + name, 0o755)
    ok(subprocess.run([BIN + '/starter', d + '/prog'], stderr=subprocess.DEVNULL, timeout=9).returncode == 0, 'the program ends well the third time'); time.sleep(.5); ok(open(d + '/began').read() == '.\n', 'what runs beside Ink began once'); shutil.rmtree(d)

def test_old_copies():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../line/test')); from computer import Computer, free_port
    port = 21000 + os.getpid() % 9000; s = Sim(port=port); c = Computer(port); s.at_home(); s.open('typist'); s.shown('typist'); time.sleep(.4)
    s.say('text First words'); time.sleep(.3); s.tap(700, 60); wait_for(lambda: c.board == b'First words', 'he copies in one of our apps'); before = c.board
    with open(s.dir + '/copies', 'wb') as f: f.write(b'kind clip\napp Web\ntitle\nfrom\ntime 1766400000\ntext 11\nbefore 0\nafter 0\n\nfrom an old\n\n\n')
    s.tap(500, 100); s.until(lambda t: t['old'], 'an old app'); s.until(lambda t: not t['old'], 'in which he copies'); s.shown('typist'); time.sleep(.4)
    s.tap(900, 60); time.sleep(.4); s.home(); s.at_home(); time.sleep(.2); got = open(s.dir + '/places/typist').read(); ok(got.split('\n', 1)[-1].strip() == 'from an old', 'it can be pasted in ours: %r' % got)
    ok(c.board == before, 'the computer had it from the old app itself: it does not get it twice'); c.end(); s.end()

def test_old():
    s = Sim(); s.at_home(); s.open('old'); s.until(lambda t: t['old'], 'the old app has the screen'); s.swipe(900, 30, 900, 400); ok(not s.state()['sheet'], 'no sheet comes over it'); s.tap(100, 960, 0); s.until(lambda t: not t['old'], 'it has ended'); s.at_home('and Home is back'); time.sleep(.3); ok(s.state()['open'] == [], 'fingers of the old app mean nothing to Ink')
    s.open('typist'); s.shown('typist'); s.tap(500, 100); s.until(lambda t: t['old'], 'an app opens an old one'); s.until(lambda t: not t['old'], 'it goes back'); s.shown('typist', 'to the app that opened it'); time.sleep(.3)
    s.old_code(13); s.tap(500, 100); s.until(lambda t: t['old'], 'once more'); s.until(lambda t: not t['old'], 'it goes home'); s.at_home('and home it is'); time.sleep(.3)
    s.old_code(11); s.open('old'); ok(s.p.wait(4) == 11, 'its "restart" is handed on to own-init'); s.gone()
    s = Sim(); s.at_home(); s.open('plain1'); s.shown('plain1'); time.sleep(.5); a = s.dump(); s.say('power'); s.until(lambda t: t['sleeps'] == 1, 'the power button: sleep', 6); s.shown('plain1', 'and after it the same app'); time.sleep(.5); ok(s.dump() == a, 'with its page')
    s.say('power'); time.sleep(.4); ok(s.state()['sleeps'] == 1, 'the press that woke it does not send it to sleep again'); s.home(); s.at_home()
    s.open('late'); s.shown('late'); time.sleep(1.5); s.say('power'); t0 = time.time(); s.until(lambda t: t['sleeps'] == 2, 'sleep again', 8); t0 = time.time() - t0; ok(os.path.exists(s.dir + '/places/late') and 2.1 < t0 < 4, 'the Kindle waits for an app that needs 2.2 s to save: %.1f s' % t0); s.shown('late', 'and the app is shown again'); s.end()

if __name__ == '__main__': # quick_finger.py takes the rest of this file, too
    for a in ('sim', 'nasty', 'list'): subprocess.run([BIN + '/' + a], env=dict(os.environ, INK_SOCKET='/nowhere'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) # the Mac looks through a new program at its first start, which can take seconds
    def run(name, test):
        t = time.time()
        try: test()
        except Exception as e: ok(False, '%s: %r, line %s' % (name, e, [f.lineno for f in traceback.extract_tb(e.__traceback__)]))
        print('%s: %.1f s' % (name[5:], time.time() - t), flush=True)
    all_of_them = [threading.Thread(target=run, args=(n, t), name=n, daemon=True) for n, t in list(globals().items()) if n.startswith('test_') and ONLY in n]
    for t in all_of_them:
        t.start()
        if not MAC: t.join(240)
    end = time.time() + 100
    for t in all_of_them:
        t.join(max(0, end - time.time()))
        if t.is_alive(): ok(False, 'it hangs: ' + t.name)
    print('%d checks, %d failed' % (checks, failed))
    sys.stdout.flush()
    os._exit(failed > 0)
