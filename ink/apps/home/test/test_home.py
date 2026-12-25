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

ROOMS = {'web': (300, 650), 'sonnet': (780, 650), 'books': (216, 900), 'notes': (536, 900), 'terminal': (850, 900), 'files': (300, 1150), 'settings': (780, 1150)}
LOW = {'sketch': (300, 340), 'clock': (820, 340), 'video': (500, 730), 'illusions': (300, 1130)}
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
        open(d + '/apps.txt', 'w').write(f'home new {d}/home\ninkwell old {d}/old.sh\nrub old {d}/not-there\n' + ''.join(f'{a} new {d}/list\n' for a in {*ROOMS, *LOW, *extra}))
        self.root = d + '/kindle'; b = self.root + '/sys/class/power_supply/max77696-battery'
        for p in (b, self.root + '/sys/class/net/wlan0', self.root + '/run/own'): os.makedirs(p)
        self.battery = b; self.put(b + '/capacity', 72), self.put(b + '/status', 'Discharging'), self.put(self.root + '/sys/class/net/wlan0/carrier', 1), self.put(self.root + '/dbm', -50)
        self.clock(*clock)
        self.p = subprocess.Popen([BIN + '/sim', d], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(d + '/err', 'a'), text=True, bufsize=1, env=dict(os.environ, HOME_ROOT=self.root))
    def put(self, path, what): open(path, 'w').write(f'{what}\n')
    def clock(self, h, m, s=5, day=0): # and the computer is linked
        t = MIDNIGHT + (day * 24 + h) * 3600 + m * 60 + s; self.put(self.root + '/ahead', '%.3f' % (t - time.time()))
        link = self.root + '/run/own/mac-link'; self.put(link, ''); os.utime(link, (t - 1, t - 1))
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
    for name, (x, y) in ROOMS.items(): s.tap(x, y); s.there(name, f'a tap opens {name}'); s.home(); s.there('home')
    s.tap(300, 1400), time.sleep(.3); ok(s.state()['front'] == 'home', 'nothing on the ground'); one = s.picture(); s.tap(536, 68); time.sleep(1.2); two = s.picture(); ok(len(dots(one, two, 600)) > 5000, 'the date shows the other house'); s.tap(536, 68); time.sleep(1.2); three = s.picture(); ok(len(dots(one, three, 600)) * 3 < len(dots(one, two, 600)), 'and the first one again')
    time.sleep(.5); a = s.picture(); s.say('down 216 900'); time.sleep(.3); b = s.picture(); s.say('move 216 960'); s.say('move 216 1040'); s.say('up')
    dark, light = [sum(v == 0 for y in range(820, 990) for v in p[y * W + 70:y * W + 360]) for p in (b, a)]; ok(dark > light * 1.8 and dark > 170 * 290 * .5, f'the room under his finger is dark: {light} {dark}'); ok(not dots(a, b, 1010, 1040), 'but not its name')
    s.end()
def test_cellar():
    s = Sim(); s.there('home'); time.sleep(.6)
    black = lambda p: sum(v < 128 for v in p[1400 * W:1448 * W])                          # the earth at the foot of the cellar is full of dots
    down = lambda: black(s.picture()) > 5000
    def rests(what, good):                                                                 # the sheet has moved, and rests: nothing wakes anybody any more
        time.sleep(.4); s.until(lambda q: q['top'] == '0' and q['rests'] == '1' and q['due'] == '0', what + ': it rests'); time.sleep(.5); ok(good(), what)
    up = lambda: not down()
    ok(up(), 'the house')
    for name, (x, y) in LOW.items(): s.tap(870, 1360); rests('more leads down', down); s.tap(x, y); s.there(name, f'under the house: {name}'); s.home(); s.there('home'); time.sleep(.3); ok(up(), 'back in the house')
    t = int(s.state()['turns']); time.sleep(1); t = int(s.state()['turns']) - t; ok(t < 200, f'and Ink sleeps: {t} turns in a second')
    for ms in (60, 300, 900): # a flick is over before the sheet is there; a slow finger is taken over
        s.swipe(500, 1100, 500, 600, ms); rests(f'pulled up in {ms} ms: the cellar', down); s.swipe(500, 600, 500, 1100, ms); rests(f'pulled down in {ms} ms: the house', up)
    s.say('down 500 1100'); [(s.say(f'move 500 {1100 - 20 * i}'), time.sleep(.04)) for i in range(1, 16)]; time.sleep(.3); ok(300 > int(s.state()['top']) > 60, f"the sheet hangs on his finger: {s.state()['top']}"); time.sleep(.5); s.say('up'); rests('not far enough: back to the house', up)
    s.tap(870, 1360); time.sleep(.7); s.home(); rests('the Home gesture on the way down', up)
    s.tap(870, 1360); time.sleep(.8); s.tap(500, 700, .05); rests('a tap on the way stops it, and it goes on', down)
    s.swipe(5, 700, 500, 700); rests('Back leads up', up); ok(s.state()['front'] == 'home', 'and stays at home'); s.end()
def test_clock():
    s = Sim(clock=(23, 59)); s.clock(23, 59, 38); s.there('home'); time.sleep(12); a = b = s.picture(); end = time.time() + 15
    while not dots(a, b, 505, 545) and time.time() < end: time.sleep(.1); b = s.picture()
    d = dots(a, b, 40); ok(d and all(y < 551 for _, y in d), 'midnight: the clock and the date change, and nothing below: %s' % d[:2])
    s.tap(300, 650); s.there('web'); time.sleep(.5); s.clock(1, 5, day=1); pid = s.pid(); time.sleep(.5); u = usage(pid); time.sleep(4); v = usage(pid)
    ok(pid and v['wakes'] - u['wakes'] == 0, f"behind another app it sleeps: {v['wakes'] - u['wakes']} wake-ups in 4 s")
    s.home(); s.there('home'); s.put(s.battery + '/capacity', 11); a = s.picture(); s.until(lambda t: dots(a, s.picture(), 0, 36), 'the bar follows the battery', 13)
    s.say('power'); s.until(lambda t: t['sleeps'] == '1', 'it sleeps', 9); s.there('home', 'and wakes'); s.end()
def test_often():
    s = Sim('home-quick'); s.there('home'); time.sleep(.3); s.tap(300, 650); s.there('web'); s.home(); s.there('home'); time.sleep(.3); pid = s.pid(); u = usage(pid); a = s.state()
    for i in range(100): (s.swipe(200, 1435, 700, 1430, 24) if i % 10 else s.tap(300, 650, .5)); s.there('web'); s.home(); s.there('home')
    time.sleep(.3); v = usage(pid); b = s.state(); ok(v['memory'] - u['memory'] < 600 << 10, f"100 times away and back: {(v['memory'] - u['memory']) >> 10} KB more"); ok(a['fds'] == b['fds'] and s.pid() == pid, 'nothing left open'); s.end()

if __name__ == '__main__':
    jobs = [test_rooms, test_cellar, test_clock, test_often]; only = sys.argv[2:]
    def run(f):
        try: f()
        except Exception as e: ok(False, f'{f.__name__}: {type(e).__name__} {e}')
    ts = [threading.Thread(target=run, args=(f,)) for f in jobs if not only or f.__name__[5:] in only]
    [t.start() for t in ts]; [t.join() for t in ts]
    print(f'{checks} checks, {failed} failed'); sys.exit(failed > 0)
