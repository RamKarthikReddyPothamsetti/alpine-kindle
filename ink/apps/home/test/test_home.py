"""Home as he meets it: the real program, the real Ink, a pretend screen (ink/core/sim.c); and beside it today's program under its own pretend Kindle.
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
MORE = ['sketch', 'wifi', 'video', 'illusions']
MIDNIGHT = 1797532200 # Friday 18 December 2026 begins for him: the day of today's pretend Kindle

class Usage(ctypes.Structure): _fields_ = [('uuid', ctypes.c_uint8 * 16), ('n', ctypes.c_uint64 * 40)] # rusage_info_v0: user, system, idle wake-ups, interrupt wake-ups, page-ins, wired, resident, footprint
def usage(pid):
    u = Usage(); ctypes.CDLL(None).proc_pid_rusage(pid, 0, ctypes.byref(u)); return {'wakes': u.n[2] + u.n[3], 'memory': u.n[7]}

class Sim:
    def __init__(self, program='home', clock=(15, 42), extra=()):
        self.dir = tempfile.mkdtemp(prefix='home'); d = self.dir
        for a in ('list', program): os.symlink(f'{BIN}/{a}', f'{d}/{"home" if a == program else a}')
        os.symlink(ROOT + '/ink/apps/home/build/house.bin', d + '/house.bin')
        open(d + '/old.sh', 'w').write('#!/bin/sh\nexit 14\n'); os.chmod(d + '/old.sh', 0o755)
        open(d + '/apps.txt', 'w').write(f'home new {d}/home\ninkwell old {d}/old.sh\nrub old {d}/not-there\n' + ''.join(f'{a} new {d}/list\n' for a in [*ROOMS, *MORE, *extra]))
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
        for i in range(1, 9): time.sleep(ms / 8000); self.say(f'move {x0 + (x1 - x0) * i // 8} {y0 + (y1 - y0) * i // 8}')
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

def dots(a, b, y0=0, y1=H):
    """Where Home differs from today's page b, which has no greys: Home has them, but only where black and white meet."""
    edge = lambda i: {b[j] for r in (-W, 0, W) for j in (i + r - 1, i + r, i + r + 1) if 0 <= j < W * H} == {0, 255}
    return [(i % W, i // W) for i in range(y0 * W, y1 * W) if a[i] != b[i] and not (a[i] in (85, 170) and edge(i))] if a[y0 * W:y1 * W] != b[y0 * W:y1 * W] else []

today = None
def desk(clock, script):
    """What today's program shows: its refreshes of the whole screen, as pictures."""
    d = tempfile.mkdtemp(prefix='desk'); open(d + '/s', 'w').write('clock %d:%02d\nrssi -50\nmac 1\n%s' % (*clock, script))
    r = subprocess.run([today, ROOT + '/desk/out'], env=dict(os.environ, DESK_SIM_SCRIPT=d + '/s', DESK_SIM_DUMP=d + '/d'), capture_output=True, text=True)
    out = [(w, open(f'{d}/d/{n}.bit', 'rb').read()) for w, n in re.findall(r'screen \S+ full=\d picture=(\S+) dump=(\d+)', r.stdout)]
    shutil.rmtree(d); return [(w, b''.join(bytes(0 if v >> (7 - k) & 1 else 255 for k in range(8)) for v in p)) for w, p in out]

def test_as_today(clock):
    old = desk(clock, 'after 1500\npower\nafter 3000\n'); s = Sim(clock=clock); s.there('home')
    a = s.picture(); d = dots(a, old[0][1]); ok(old[0][0] == 'home' and not d, 'the page at %d:%02d is that of today, bar and all: %d dots, %s' % (*clock, len(d), d[:3]))
    s.say('power'); s.until(lambda t: t['sleeps'] == '1', 'it sleeps', 9) # the pretend sleep lasts no time: the picture was shown before
    s.end()
def test_night(clock):
    old = [p for w, p in desk(clock, 'after 1500\npower\nafter 3000\n') if w == 'asleep'][0]; s = Sim(clock=clock); s.there('home')
    s.say('power'); t = time.time(); d = [1]
    while d and time.time() - t < 5 and s.state()['sleeps'] == '0': d = dots(s.picture(), old)
    ok(not d, 'the picture for the sleep at %d:%02d is that of today: %s' % (*clock, d[:3])); s.until(lambda t: t['sleeps'] == '1', 'then it sleeps', 9)
    time.sleep(3); d = dots(s.picture(), desk(clock, 'after 100\n')[0][1], 40, 500); ok(not d, 'awake: the clock is built again: %s' % d[:3]); s.end()

def test_rooms():
    s = Sim(extra=('clock',)); s.there('home'); rest = s.picture()
    for name, (x, y) in ROOMS.items():
        s.tap(x, y); s.there(name, f'a tap opens {name}'); s.home(); s.there('home')
    s.tap(300, 1400), time.sleep(.3); ok(s.state()['front'] == 'home', 'nothing on the ground')
    s.tap(536, 300); s.there('clock', 'a tap on the clock opens Clock'); s.home(); s.there('home'); s.tap(536, 100); s.there('clock', 'and on the sky around it'); s.home(); s.there('home')
    time.sleep(.5); a = s.picture(); s.say('down 216 900'); time.sleep(.3); b = s.picture(); s.say('move 216 960'); s.say('move 216 1040'); s.say('up')
    dark = sum(v == 0 for y in range(820, 990) for v in b[y * W + 70:y * W + 360]); light = sum(v == 0 for y in range(820, 990) for v in a[y * W + 70:y * W + 360])
    ok(dark > light * 2 and dark > 170 * 290 * .5, f'the room under his finger is dark: {light} {dark}'); ok(not dots(a, b, 1010, 1040), 'but not its name')
    s.end()
def test_more():
    s = Sim(); s.there('home'); time.sleep(.3); s.tap(870, 1360); time.sleep(.5); a = s.picture(); ok(sum(v == 0 for v in a[188 * W:191 * W]) > 2 * W, 'more: its header')
    mine = subprocess.run([ROOT + '/apps/out/sim-more'], input=f'wait 500\ndump {s.dir}/old.pgm\nwait 100\n', capture_output=True, text=True, env=dict(os.environ, INK_SHELL_DIR=ROOT + '/desk/out', SIM_ROOT=fake(s.dir))) if os.path.exists(ROOT + '/apps/out/sim-more') else None
    if mine: d = dots(a, open(s.dir + '/old.pgm', 'rb').read()[-W * H:], 0, 1375); ok(not d, 'more is as today, but for the letters at the bottom: %d %s' % (len(d), d[:3]))
    else: print('not compared with today: apps/out/sim-more is missing (apps/build.sh simapp more)')
    for i, name in enumerate(MORE): s.tap(700, 230 + 285 * i); s.there(name, f'more opens {name}'); s.home(); s.there('home'); s.tap(870, 1360); time.sleep(.3)
    s.swipe(5, 700, 500, 700); time.sleep(.6); ok(sum(v == 0 for v in s.picture()[1300 * W:1306 * W]) > 3 * W, 'the swipe from the left edge leads back to the house'); ok(s.state()['front'] == 'home', 'and stays at Home')
    s.tap(870, 1360); time.sleep(.5); ok(sum(v == 0 for v in s.picture()[188 * W:191 * W]) > 2 * W, 'more again'); s.home(); time.sleep(.6); ok(sum(v == 0 for v in s.picture()[1300 * W:1306 * W]) > 3 * W, 'the Home gesture leads from More to the house')
    s.tap(870, 1360); s.tap(80, 1400); ok(s.p.wait(5) == 14, "Inkwell's own home: Ink ends with 14"); shutil.rmtree(s.dir, ignore_errors=True)
def fake(d):
    for p in 'root/apps tmp run etc mnt/us usr/local/bin bin'.split(): os.makedirs(f'{d}/more/{p}')
    for a in MORE: open(f'{d}/more/root/apps/{a}', 'w').write('#!/bin/sh\n'); os.chmod(f'{d}/more/root/apps/{a}', 0o755)
    return d + '/more'

def test_clock():
    s = Sim(clock=(23, 59)); s.clock(23, 59, 38); s.there('home'); time.sleep(12); a = b = s.picture(); end = time.time() + 15 # all has moved, the first piece comes after midnight
    while a[40 * W:] == b[40 * W:] and time.time() < end: time.sleep(.1); b = s.picture() # the bar may change at any time
    d = dots(a, b)
    ok(d and any(y < 500 for _, y in d) and any(505 < y < 551 for _, y in d) and all(y < 551 for _, y in d), 'midnight: the clock and the date change, and nothing else: %s' % d[:2])
    s.tap(300, 650); s.there('web'); time.sleep(.5); s.clock(1, 5, day=1); pid = s.pid(); time.sleep(.5); u = usage(pid); time.sleep(4); v = usage(pid)
    ok(pid and v['wakes'] - u['wakes'] == 0, f"behind another app it sleeps: {v['wakes'] - u['wakes']} wake-ups in 4 s")
    s.home(); s.there('home'); d = dots(s.picture(), desk((1, 5), 'after 100\n')[0][1], 40, 500); ok(not d, 'back after an hour: the clock is right at once: %d' % len(d))
    s.put(s.battery + '/capacity', 11); a = s.picture(); s.until(lambda t: dots(a, s.picture(), 0, 36), 'the bar follows the battery', 13); s.end()
def test_often():
    s = Sim('home-quick'); s.there('home'); time.sleep(.3); s.tap(300, 650); s.there('web'); s.home(); s.there('home'); time.sleep(.3); pid = s.pid(); u = usage(pid); a = s.state()
    for i in range(100): (s.swipe(200, 1435, 700, 1430, 24) if i % 10 else s.tap(300, 650, .5)); s.there('web'); s.home(); s.there('home')
    time.sleep(.3); v = usage(pid); b = s.state(); ok(v['memory'] - u['memory'] < 600 << 10, f"100 times away and back: {(v['memory'] - u['memory']) >> 10} KB more"); ok(a['fds'] == b['fds'] and s.pid() == pid, 'nothing left open, and still the same Home')
    n = len(subprocess.run(['lsof', '-p', str(pid)], capture_output=True, text=True).stdout.splitlines()); ok(n < 25, f'few open files: {n}'); s.end()

if __name__ == '__main__':
    sys.path.insert(0, ROOT + '/apps/tests'); import common
    td = tempfile.mkdtemp(); today = td + '/desk-sim'; err = common.build_desk_sim(today)
    if err: print('today\'s program does not build:', err[-800:]); print('1 checks, 1 failed'); sys.exit(1)
    jobs = [(test_as_today, (c,)) for c in ((0, 5), (7, 30), (13, 7), (18, 48))] + [(test_night, ((22, 10),)), (test_rooms, ()), (test_more, ()), (test_clock, ()), (test_often, ())]
    only = sys.argv[2:]
    def run(f, a):
        t = time.time()
        try: f(*a)
        except Exception as e: ok(False, f'{f.__name__}{a}: {type(e).__name__} {e}')
        if '-v' in only: print(f.__name__, '%.1f s' % (time.time() - t))
    ts = [threading.Thread(target=run, args=j) for j in jobs if not set(only) - {'-v'} or j[0].__name__[5:] in only]
    [t.start() for t in ts]; [t.join() for t in ts]; shutil.rmtree(td)
    print(f'{checks} checks, {failed} failed'); sys.exit(failed > 0)
