"""Home as he meets it: the real program, the real Ink, a pretend screen (ink/core/sim.c). What it draws is tested in rules.c.
   python3 test_home.py FOLDER_WITH_THE_BUILT_PROGRAMS      ends with "N checks, M failed" """
import ctypes, glob, os, re, shutil, struct, subprocess, sys, tempfile, threading, time
BIN = os.path.abspath(sys.argv[1]); HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(HERE + '/../../../..')
W, H = 1072, 1448
checks = failed = 0; lock = threading.Lock()
def ok(good, what):
    global checks, failed
    with lock:
        checks += 1
        if not good: failed += 1; print('FAILED:', what, flush=True)

def places(name='home'):
    """The rooms, in the order house.h names them, from the drawing itself: the middle of each in dots of the house; and how far it scrolls."""
    b = open(ROOT + '/ink/apps/home/build/' + name + '.bin', 'rb').read(); n = struct.unpack_from('<19i', b, 4); count = n[18]
    at = struct.unpack_from(f'<{count * 8}i', b, 4 + 19 * 4); names = ['web', 'sonnet', 'books', 'notes', 'terminal', 'files', 'settings', 'sketch', 'clock', 'video', 'illusions', 'digger', 'sky', 'date']
    return {a: (at[i * 8] + at[i * 8 + 2] // 2, at[i * 8 + 1] + at[i * 8 + 3] // 2) for i, a in enumerate(names)}, n[3] - n[2], n[15:17]
PLACES, FAR, HANDS = places()
ROOMS = [a for a in PLACES if a not in ('digger', 'sky', 'date')]
MIDNIGHT = 1797532200 # Friday 18 December 2026 begins for him

class Usage(ctypes.Structure): _fields_ = [('uuid', ctypes.c_uint8 * 16), ('n', ctypes.c_uint64 * 40)] # rusage_info_v0: user, system, idle wake-ups, interrupt wake-ups, page-ins, wired, resident, footprint
def usage(pid):
    u = Usage(); ctypes.CDLL(None).proc_pid_rusage(pid, 0, ctypes.byref(u)); return {'wakes': u.n[2] + u.n[3], 'memory': u.n[7]}

class Sim:
    def __init__(self, program='home', clock=(15, 42), extra=()):
        self.dir = tempfile.mkdtemp(prefix='home'); d = self.dir
        for a in ('list', program): os.symlink(f'{BIN}/{a}', f'{d}/{"home" if a == program else a}')
        [os.symlink(f, d + '/' + os.path.basename(f)) for f in glob.glob(ROOT + '/ink/apps/home/build/home*.bin')]
        open(d + '/old.sh', 'w').write('#!/bin/sh\nexit 14\n'); os.chmod(d + '/old.sh', 0o755)
        open(d + '/apps.txt', 'w').write(f'home new {d}/home\ninkwell old {d}/old.sh\nrub old {d}/not-there\n' + ''.join(f'{a} new {d}/list\n' for a in {*ROOMS, *extra}))
        self.root = d + '/kindle'; b = self.root + '/sys/class/power_supply/max77696-battery'
        for p in (b, self.root + '/sys/class/net/wlan0', self.root + '/run/own'): os.makedirs(p)
        self.battery = b; self.put(b + '/capacity', 72), self.put(b + '/status', 'Discharging'), self.put(self.root + '/sys/class/net/wlan0/carrier', 1), self.put(self.root + '/dbm', -50)
        self.clock(*clock)
        self.p = subprocess.Popen([BIN + '/sim', d], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(d + '/err', 'a'), text=True, bufsize=1, env=dict(os.environ, HOME_ROOT=self.root))
    def put(self, path, what): open(path, 'w').write(f'{what}\n')
    def clock(self, h, m, s=5, day=0): # and the computer is linked
        t = MIDNIGHT + (day * 24 + h) * 3600 + m * 60 + s; self.put(self.root + '/ahead', '%.3f' % (t - time.time()))
        link = self.root + '/run/own/mac-link'; self.put(link, ''); os.utime(link, (t - 1, t - 1))
    def beat(self): # the computer is still there: without a beat for 15 s the snail comes
        link = self.root + '/run/own/mac-link'; t = time.time() + float(open(self.root + '/ahead').read()); os.utime(link, (t - 1, t - 1))
    def pid(self, name='home'): return next((int(l.split()[0]) for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines() if l.split()[1:2] == [f'{self.dir}/{name}']), 0)
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-2000:])
        return dict(w.split('=', 1) for w in line.split())
    def until(self, good, what, seconds=6):
        end = time.time() + seconds
        while True:
            s = self.state()
            if good(s): ok(True, what); return s
            if time.time() > end: ok(False, f'{what}: {s}'); return s
            time.sleep(.005)
    def there(self, name, what=None): return self.until(lambda s: s['front'] == name and s['whole'] == '1' and s['due'] == '0', what or name + ' is there')
    def tap(self, x, y, wait=.45): time.sleep(wait); self.say(f'down {x} {y}'); time.sleep(.07); self.say('up')
    def swipe(self, x0, y0, x1, y1, ms=80):
        self.say(f'down {x0} {y0}')
        n = max(8, ms // 15) # a longer jump would be two quick taps
        for i in range(1, n + 1): time.sleep(ms / n / 1000); self.say(f'move {x0 + (x1 - x0) * i // n} {y0 + (y1 - y0) * i // n}')
        self.say('up')
    def home(self): self.swipe(536, 1440, 536, 1000, 60)
    def rests(self, what='it rests'): time.sleep(.1); return self.until(lambda q: q['rests'] == '1' and q['due'] == '0', what)
    def room(self, name): # scrolls until the room can be seen, and gives its place on the screen
        for _ in range(12):
            x, y = PLACES[name]; y -= int(self.state()['top'])
            if 150 < y < 1330: break
            way = 1 if y > 700 else -1; self.swipe(536, 700 + way * 250, 536, 700 - way * 250, 420); self.rests()
        return x, y
    def picture(self, what='page'):
        p = self.dir + '/dump.pgm'; self.say(f'{what} {p}'); self.p.stdout.readline(); return open(p, 'rb').read()[-W * H:]
    def end(self, code=0):
        try: self.say('end')
        except OSError: pass
        got = self.p.wait(8); ok(got == code, f'Ink ends with {code}: {got}'); err = open(self.dir + '/err').read(); ok(not err.strip(), 'nobody complains: ' + err[-1500:])
        time.sleep(.3); left = self.pid()
        if left: os.kill(left, 9)
        shutil.rmtree(self.dir, ignore_errors=True)

def dots(a, b, y0=0, y1=H): return [(i % W, i // W) for i in range(y0 * W, y1 * W) if a[i] != b[i]] if a[y0 * W:y1 * W] != b[y0 * W:y1 * W] else []

def test_rooms():
    s = Sim(); s.there('home')
    for name in ROOMS: s.tap(*s.room(name)); s.there(name, f'a tap opens {name}'); s.home(); s.there('home')
    s.home(); s.rests(); s.tap(*PLACES['date']); s.there('clock', 'the date opens Clock'); s.home(); s.there('home')
    x, y = s.room('books'); time.sleep(.5); a = s.picture(); s.say(f'down {x} {y}'); time.sleep(.3); b = s.picture(); s.say('up'); s.there('books')
    dark, light = [sum(v == 0 for r in range(y - 60, y + 60) for v in p[r * W + x - 100:r * W + x + 100]) for p in (b, a)]; ok(abs(dark - (120 * 200 - light)) < 900 and dark > light * 1.3, f'the room under his finger is dark: {light} {dark}')
    s.end()
def test_scroll():
    s = Sim(); s.there('home'); time.sleep(.6); at = lambda: int(s.state()['top'])
    ok(at() == 0, 'it begins at the top'); first = s.picture()
    s.say('down 500 1100'); [(s.say(f'move 500 {1100 - 20 * i}'), time.sleep(.04)) for i in range(1, 16)]; time.sleep(.4); ok(230 < at() <= 300, f'the house hangs on his finger: {at()}'); s.say('up'); s.rests(); a = at(); time.sleep(.6); ok(at() == a > 200, f'and stays where he leaves it: {a}')
    b = s.picture(); y = 700; n = sum(p != q for p, q in zip(b[y * W:(y + 200) * W], first[(y + a) * W:(y + a + 200) * W])); ok(n < 6000, f'the same rooms, further up; only who moves is elsewhere: {n}')
    for ms in (60, 300): [(s.swipe(500, 1200, 500, 500, ms), s.rests()) for _ in range(5)]; ok(at() == FAR, f'the end of the house: {at()}, {FAR}')
    t = int(s.state()['turns']); time.sleep(1); t = int(s.state()['turns']) - t; ok(t < 200, f'and Ink sleeps: {t} turns in a second')
    s.tap(*s.room('sketch')); s.there('sketch'); a = at(); s.home(); s.there('home'); time.sleep(.3); ok(at() == FAR, f'from another app: where he was: {at()}')
    s.home(); s.until(lambda q: q['top'] == '0', 'the Home gesture: up to the clock'); s.rests()
    s.swipe(500, 1200, 500, 500, 60); s.rests(); s.swipe(5, 700, 500, 700); s.until(lambda q: q['top'] == '0', 'Back, too'); ok(s.state()['front'] == 'home', 'and stays at home'); s.end()
def test_clock():
    s = Sim(clock=(23, 59)); s.clock(23, 59, 38); s.there('home'); [(time.sleep(1), s.beat()) for _ in range(12)]; a = b = s.picture(); end = time.time() + 15
    while not dots(a, b, 505, 545) and time.time() < end: time.sleep(.1); s.beat(); b = s.picture()
    d = dots(a, b, 40); hx, hy = HANDS; ok(d and all(y < 551 or abs(x - hx) < 74 and abs(y - hy) < 74 for x, y in d), 'midnight: the clock, the date and the hands of the alarm clock change, and nothing else: %s' % [q for q in d if q[1] > 550][:2])
    s.tap(*PLACES['web']); s.there('web'); time.sleep(.5); s.clock(1, 5, day=1); pid = s.pid(); time.sleep(.5); u = usage(pid); time.sleep(4); v = usage(pid)
    ok(pid and v['wakes'] - u['wakes'] == 0, f"behind another app it sleeps: {v['wakes'] - u['wakes']} wake-ups in 4 s")
    s.home(); s.there('home'); s.put(s.battery + '/capacity', 11); a = s.picture(); s.until(lambda t: dots(a, s.picture(), 0, 36), 'the bar follows the battery', 13)
    s.say('power'); s.until(lambda t: t['sleeps'] == '1', 'it sleeps', 9); s.there('home', 'and wakes'); s.end()
def test_often():
    s = Sim('home-quick'); s.there('home'); time.sleep(.3); s.tap(*PLACES['web']); s.there('web'); s.home(); s.there('home'); time.sleep(.3); pid = s.pid(); u = usage(pid); a = s.state()
    for i in range(100): (s.swipe(200, 1435, 700, 1430, 24) if i % 10 else s.tap(*PLACES['web'], .5)); s.there('web'); s.home(); s.there('home')
    time.sleep(.3); v = usage(pid); b = s.state(); ok(v['memory'] - u['memory'] < 600 << 10, f"100 times away and back: {(v['memory'] - u['memory']) >> 10} KB more"); ok(a['fds'] == b['fds'] and s.pid() == pid, 'nothing left open'); s.end()

if __name__ == '__main__':
    jobs = [test_rooms, test_scroll, test_clock, test_often]; only = sys.argv[2:]
    def run(f):
        try: f()
        except Exception as e: ok(False, f'{f.__name__}: {type(e).__name__} {e}')
    ts = [threading.Thread(target=run, args=(f,)) for f in jobs if not only or f.__name__[5:] in only]
    [t.start() for t in ts]; [t.join() for t in ts]
    print(f'{checks} checks, {failed} failed'); sys.exit(failed > 0)
