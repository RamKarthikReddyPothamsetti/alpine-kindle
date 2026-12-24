"""A quick finger that taps, swipes and types anywhere in the real apps, for hours if you like. Every few seconds it rests and looks: does Ink live, is every app still there,
does the display show the page that Ink wants, does Home come at once?   python3 core/test/quick_finger.py /tmp/chalk-m2 SEED SECONDS OUT   (OUT: a folder for what it finds)
Everything the apps read or write lies in a folder of its own; the Terminal starts `cat`, never a shell."""
import os, random, sys, time
BUILT, SEED, SECONDS, OUT = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
sys.argv = [sys.argv[0], BUILT, 'nothing']
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ink as T
W, H = T.W, T.H
R = random.Random(SEED)
ROWS = [('qwertyuiop', 58, 982), ('asdfghjkl', 111, 1076), ('zxcvbnm', 214, 1170), ('     ', 330, 1265)]

def world(d):
    """A folder with some notes, files and a book, and the settings that keep every app inside it."""
    for f in ('us/notes', 'us/documents', 'us/.trash', 'us/sketches', 'own', 'home', 'root', 'work'): os.makedirs(d + '/' + f, exist_ok=True)
    for i in range(14): open(d + '/us/notes/note %d.md' % i, 'w').write('Note %d\n\n' % i + 'Some words that fill a line or two of this note. ' * (3 + i * 9))
    for i in range(30): open(d + '/us/file %02d.txt' % i, 'w').write('line\n' * (i * 20))
    e = dict(INK_FILES_ROOT='us', INK_FILES_TRASH='us/.trash', INK_NOTES='us/notes', INK_TRASH='us/.trash', INK_NOTES_OWN='own/notes', INK_BOOKS='us/documents', INK_BOOKS_OWN='own/books', INK_BOOKS_BEFORE='own/reader',
             INK_BOOKS_WORK='work', INK_DICTIONARIES='own/none', INK_SKETCHES='us/sketches', INK_SKETCH_OWN='own/sketch', INK_SONNET_OWN='own/sonnet', INK_WEB_DOCS='us/documents', INK_WEB_SAVED='own/web.saved', INK_WEB_LAST='own/web.last',
             INK_WIFI_SOCKET='own/no-wifi', INK_WIFI_DIR='work', INK_WIFI_OFF='own/wifi.off', INK_CAMPUS_SETTINGS='own/none', INK_CAMPUS_STATE='own/campus', INK_CAMPUS_PROGRAM='own/none', INK_CAMPUS_LOG='own/log',
             INK_SHELL_HOME='home', HOME_ROOT='root', INK_CLOCK_FILE='own/clock')
    e = {k: d + '/' + v for k, v in e.items()}
    e.update(INK_SHELL='/bin/cat', INK_WIFI_PROBE='127.0.0.1:9', INK_BOOKS_SCRIPT=BUILT + '/books.js')
    os.environ.update(e)

def wrong(s):
    """How many dots of the display are more than two of its sixteen greys away from what Ink wants there."""
    glass = s.dump('glass'); time.sleep(1.5)
    if s.dump('glass') != glass: return 0 # a minute has gone by, or a drawing on Home moves: the next look will tell
    page = s.dump('page') # the last: to ask for it draws it anew
    return 0 if page == glass else sum(1 for a, b in zip(page, glass) if a != b and abs(a - b) > 40)

class Finger:
    def __init__(self, s): self.s, self.did = s, []
    def do(self, what, *a): self.did.append('%.2f %s %s' % (time.time() - self.t0 if hasattr(self, 't0') else 0, what, a)); getattr(self, what)(*a)
    def tap(self, x, y, down=.05): self.s.say('down %d %d' % (x, y)); time.sleep(down); self.s.say('up')
    def swipe(self, x0, y0, x1, y1, ms, rest=0): self.s.swipe(x0, y0, x1, y1, ms, rest)
    def word(self, n):
        for _ in range(n): row, x, y = R.choice(ROWS); self.tap(x + 105 * R.randrange(len(row)) + R.randrange(-20, 20), y + R.randrange(-20, 30), .04); time.sleep(R.uniform(.03, .12))
    def turn(self): self.swipe(900, 20, 880, 420, 120); time.sleep(R.uniform(.1, .5)); self.tap(346, 297)
    def one(self):
        w = R.random(); x, y = R.randrange(30, W - 30), R.randrange(20, H - 10)
        if w < .34: self.do('tap', x, y)
        elif w < .42: self.do('tap', x, y); time.sleep(.09); self.do('tap', x, y)
        elif w < .62: up = R.choice((1, 1, -1)); d = R.randrange(150, 800); a = R.randrange(200, 1300); self.do('swipe', x, a, x + R.randrange(-60, 60), max(5, min(H - 5, a - up * d)), R.randrange(60, 260))
        elif w < .70: self.do('swipe', 3, y, 420, y, R.randrange(60, 200))
        elif w < .77: self.do('swipe', 536, 1440, 536, 1000, 60)
        elif w < .80: self.do('swipe', 536, 1440, 536, 1000, 60, .45)
        elif w < .83: self.do('swipe', R.choice((200, 800)), 1435, 500, 1430, 80)
        elif w < .86: self.do('swipe', 900, 20, 880, 420, 120)
        elif w < .89: self.do('tap', x, y, .8)
        elif w < .97: self.do('word', R.randrange(2, 9))
        else: self.do('turn')
        time.sleep(R.choice((.02, .05, .1, .2, .35, .6)))

def main():
    end, found, runs, looks = time.time() + SECONDS, 0, 0, 0
    os.makedirs(OUT, exist_ok=True)
    while time.time() < end and found < 5:
        d = T.tempfile.mkdtemp(prefix='inkworld'); world(d); s = T.Sim(real=True, words=True); f = Finger(s); f.t0 = time.time(); runs += 1; seen = 0
        def tells(what, pictures=False):
            nonlocal found; found += 1; n = '%s/%d-%d' % (OUT, SEED, found)
            if pictures:
                for k in ('glass', 'page'): open('%s-%s.pgm' % (n, k), 'wb').write(b'P5 %d %d 255\n' % (W, H) + s.dump(k))
            err = open(s.dir + '/err').read()
            open(n + '.txt', 'w').write('%s\nseed %d\n\n%s\n\nLAST OF ink.log\n%s\n\nLAST OF err\n%s\n' % (what, SEED, '\n'.join(f.did[-60:]), s.log()[-3000:], err[-6000:])); print('FOUND %s: %s' % (n, what), flush=True)
        try:
            s.at_home()
            while time.time() < end:
                for _ in range(R.randrange(12, 40)):
                    f.one()
                    if s.p.poll() is not None: break
                if s.p.poll() is not None: break
                log = s.log(); new = [l for l in log[seen:].splitlines() if 'has gone' in l or 'ended before' in l or 'never' in l]; seen = len(log); looks += 1
                if new: tells('an app went: %s' % new); break
                until = time.time() + 6
                while time.time() < until and (s.state()['due'] or not s.state()['whole']): time.sleep(.1)
                time.sleep(1.2); st = s.state()
                late = time.time() + 45 # what lies beside moving drawings is finished when they pause: on Home after 10 s, on a busy Mac later
                still = 0 # two seconds without a dot to finish: a page may just be coming
                while still < 4 and time.time() < late: still = 0 if s.state()['cells'] else still + 1; time.sleep(.5)
                n = wrong(s) # once: then all is cleaned again
                if n >= 700 * W and n < 712 * W: n = 0 # the simulator's own panel is a grey box
                if n or still < 4:
                    tells('the display does not show the page: %d dots, %s' % (n, s.state()), True); break
                if st['due'] or not (st['whole'] or st['cards']): # beside the cards no app's page is waited for
                    tells('never finished: %s' % st, True); break
                if R.random() < .5:
                    t = time.time(); f.do('swipe', 536, 1440, 536, 1000, 60)
                    if st['sheet'] or st['cards']: time.sleep(.6); f.do('swipe', 536, 1440, 536, 1000, 60)
                    while s.state()['front'] != 'home' and time.time() < t + 4: time.sleep(.02)
                    if s.state()['front'] != 'home': tells('Home does not come: %s' % s.state(), True); break
        except (EOFError, BrokenPipeError, OSError) as e: pass
        code = s.p.poll(); err = open(s.dir + '/err').read()
        if 'Sanitizer' in err or 'runtime error' in err or (code is not None and (code < 0 or code == 1)): tells('Ink or an app broke, code %s' % code)
        if code is None: s.p.kill(); s.p.wait()
        s.gone(); T.shutil.rmtree(d, ignore_errors=True)
    print('seed %d: %d starts, %d looks, %d found' % (SEED, runs, looks, found))
main()
