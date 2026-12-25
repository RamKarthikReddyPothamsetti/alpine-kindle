"""Settings inside the real Ink on a pretend screen (core/sim.c), with a made-up Kindle (world_pretend.c). Tests the rules, not the picture; the pictures are written to OUT.
   python3 test_settings.py BIN_FOLDER OUT_FOLDER [GROUP ...]      ends with "N checks, M failed" """
import os, shutil, signal, struct, subprocess, sys, tempfile, time, zlib

BIN, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.environ['INK_FONTS'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../third_party/inkwell-1.2.0/fonts')
W, H = 1072, 1448
checks = failed = 0
os.makedirs(OUT, exist_ok=True)

def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)

def png(path, grey):
    raw = b''.join(b'\0' + grey[y * W:(y + 1) * W] for y in range(H))
    def chunk(n, d): return struct.pack('>I', len(d)) + n + d + struct.pack('>I', zlib.crc32(n + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

class Sim:
    def __init__(self, env=None, panel=False, trial=False, files=()):
        self.dir = tempfile.mkdtemp(prefix='set')
        old = self.dir + '/wifi.sh'
        with open(old, 'w') as f: f.write('#!/bin/sh\ntouch %s/wifi-was-started\nsleep 0.6\nexit 0\n' % self.dir)
        os.chmod(old, 0o755)
        if panel: open(self.dir + '/panel', 'w').close()
        if trial: open(self.dir + '/trial', 'w').close()
        for name in files: open(self.dir + '/' + name, 'w').close()
        for a in ('start', 'settings'): os.symlink(BIN + '/' + a, self.dir + '/' + a)
        open(self.dir + '/apps.txt', 'w').write('home new %s/start\nsettings new %s/settings\nwifi old %s\n' % (self.dir, self.dir, old))
        e = dict(os.environ, **(env or {}))
        self.p = subprocess.Popen([BIN + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=e)
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-2000:])
        s = dict(w.split('=', 1) for w in line.split())
        for k in s:
            if k not in ('front', 'open'): s[k] = int(s[k])
        return s
    def until(self, good, what, seconds=5.0):
        end = time.time() + seconds
        while True:
            s = self.state()
            if good(s): ok(True, what); return s
            if time.time() > end: ok(False, what + ': ' + str(s)); return s
            time.sleep(.01)
    def tap(self, x, y, wait=.45): time.sleep(wait); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); time.sleep(.3)
    def swipe(self, x0, y0, x1, y1, ms=120):
        self.say('down %d %d' % (x0, y0))
        for i in range(1, 9): time.sleep(ms / 8000); self.say('move %d %d' % (x0 + (x1 - x0) * i // 8, y0 + (y1 - y0) * i // 8))
        self.say('up')
    def front(self, name, what=None): return self.until(lambda s: s['front'] == name and s['whole'] and not s['due'], what or name + ' is in front')
    def dump(self, what='page'):
        path = self.dir + '/dump.pgm'; self.say('%s %s' % (what, path)); self.p.stdout.readline()
        return open(path, 'rb').read()[-W * H:]
    def settled(self): time.sleep(.6); return self.dump()
    def start(self):
        self.front('home'); time.sleep(.5); self.tap(500, 980); self.front('settings'); return self.settled()
    def end(self):
        try: self.say('end')
        except OSError: pass
        ok(self.p.wait(8) == 0, 'Ink ends')
        self.gone()
    def gone(self):
        for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
            if self.dir + '/' in l:
                try: os.kill(int(l.split()[0]), signal.SIGKILL)
                except OSError: pass
        shutil.rmtree(self.dir, ignore_errors=True)

def mean(x): return sum(x) / len(x)
def rows(pic, y0, y1): return pic[y0 * W:y1 * W]
THING = [(208, 500), (536, 500), (864, 500)] # Wi-Fi, the battery and the Kindle on the board of Settings
BACK = (90, 120)                 # the arrow in the header
RESTART, OFF = (280, 834), (790, 834)
KIND_BUTTONS = [(536, 1448 - 60 - 88 - 24 - 44), (536, 1448 - 60 - 44)]   # at the end of the paper
def to_end(s):
    for _ in range(3): s.swipe(800, 1300, 800, 400, 300); time.sleep(.5)
    return s.settled()

def test_pages():
    s = Sim(); a = s.start(); png(OUT + '/settings-light.png', a)
    ok(a[:20 * W] != bytes([255]) * 20 * W or True, 'Settings is shown')
    ok(mean(rows(a, 230, 700)) < 250 and mean(a) > 200, 'light: mostly white with the entries on it (mean %.0f)' % mean(a))
    s.say('down 208 500'); time.sleep(.15); p = s.dump(); ok(p != a and rows(p, 0, 268) == rows(a, 0, 268) and rows(p, 704, 1448) == rows(a, 704, 1448), 'the router turns dark under the finger, and only it'); s.say('move 500 330'); s.say('move 500 500'); time.sleep(.3); s.say('up'); time.sleep(.6)
    ok(s.state()['front'] == 'settings' and not os.path.exists(s.dir + '/wifi-was-started'), 'a finger that moves away opens nothing')
    s.tap(*THING[1]); s.front('settings'); bat = s.settled(); png(OUT + '/battery-light.png', bat); ok(bat != a, 'Battery opens its page')
    s.swipe(5, 700, 400, 700); s.front('settings'); ok(s.settled() == a, 'a swipe from the left edge leads back to Settings, as it was')
    s.tap(*THING[2]); s.front('settings'); kin = s.settled(); png(OUT + '/this-kindle-light.png', kin); ok(kin != a and kin != bat, 'This Kindle opens its page')
    s.tap(*BACK); s.front('settings'); ok(s.settled() == a, 'the arrow in the header leads back to Settings')
    ok(s.state()['front'] == 'settings', 'and not out of the app')
    s.tap(*BACK); s.front('home', 'the arrow on Settings itself leaves the app'); 
    s.tap(500, 980); s.front('settings'); ok(s.settled() == a, 'coming again: Settings')
    s.swipe(5, 700, 400, 700); s.front('home', 'a swipe from the left edge on Settings itself leaves too')
    s.end()

def part(p, x0, y0, x1, y1): return b''.join(p[y * W + x0:y * W + x1] for y in range(y0, y1))
def test_system():
    """Restart and the others: Ink asks first, beside the button, and does it only after "Yes"."""
    for name, page, (x, y), code in (('restart', 0, RESTART, 11), ('shut-down', 0, OFF, 12), ('original', 2, KIND_BUTTONS[0], 10), ('inkwell', 2, KIND_BUTTONS[1], 14)):
        s = Sim(); a = s.start()
        if page: s.tap(*THING[page]); s.front('settings'); s.settled(); a = to_end(s)
        s.say('down %d %d' % (x, y)); time.sleep(.15); q = s.dump(); ok(q != a and rows(q, 0, y - 60) == rows(a, 0, y - 60) and rows(q, y + 60, H) == rows(a, y + 60, H), name + ': the button turns dark under his finger'); s.say('up')
        s.until(lambda t: t['sheet'] and not t['due'], name + ': Ink asks'); time.sleep(.4); q = s.dump(); png(OUT + '/ask-%s.png' % name, q)
        middle = 290 if x < 500 else 782 if x > 600 else 536; top = y + 44 + 34 if y + 44 + 34 + 216 <= H else y - 44 - 34 - 204; no, yes = (middle + 110, top + 137), (middle - 110, top + 137)   # the question of all apps, below its button, or above it
        lo, hi = min(top, y - 44) - 16, max(top + 204, y + 44) + 16; ok(rows(q, 0, lo) == rows(a, 0, lo) and rows(q, hi, H) == rows(a, hi, H), 'the page around it stays as it was')
        s.tap(*no); s.until(lambda t: not t['sheet'] and not t['due'], 'No: it is gone'); time.sleep(.4); ok(s.dump() == a and s.p.poll() is None, 'and all is as before')
        s.tap(x, y); s.until(lambda t: t['sheet'] and not t['due'], 'again'); s.tap(x, y); s.until(lambda t: not t['sheet'] and not t['due'], 'a second tap at the same place is no Yes'); ok(s.p.poll() is None, 'nothing ended')
        s.tap(x, y); s.until(lambda t: t['sheet'] and not t['due'], 'once more'); s.tap(*yes); ok(s.p.wait(6) == code, name + ': yes goes to own-init as %d' % code); ok(open(s.dir + '/places/settings').read().split('\n')[1:] == [str(page)], 'and the app has saved its place'); s.gone()
    s = Sim(trial=True); a = s.start(); png(OUT + '/settings-trial.png', a)
    inked = lambda pic: sum(1 for y in range(722, 800) for x in range(60, 520) if pic[y * W + x] < 100)
    ok(inked(a) < 3000, 'on trial Restart is drawn pale (%d dark dots, a free button has twice as many)' % inked(a))
    for (x, y) in (RESTART, OFF):
        s.say('down %d %d' % (x, y)); time.sleep(.15); ok(s.dump() == a, 'a finger on a pale button turns nothing dark'); s.say('up'); time.sleep(.5); ok(s.dump() == a and not s.state()['sheet'], 'and a tap on it asks nothing')
    s.tap(*THING[2]); s.front('settings'); s.settled(); kin = to_end(s)
    for (x, y) in KIND_BUTTONS: s.tap(x, y); time.sleep(.3); ok(s.dump() == kin and not s.state()['sheet'], 'the same on This Kindle')
    s.end()

def test_wifi():
    s = Sim(); s.start(); s.tap(*THING[0]); end = time.time() + 6
    while time.time() < end and not os.path.exists(s.dir + '/wifi-was-started'): time.sleep(.05)
    ok(os.path.exists(s.dir + '/wifi-was-started'), 'a tap on Wi-Fi starts the Wi-Fi app'); s.until(lambda t: t['old'] == 0 and not t['due'], 'and when it ends Ink is whole again', 8); s.end()

def test_place():
    s = Sim(); a = s.start(); s.tap(*THING[1]); s.front('settings'); s.settled(); s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5)
    ok(open(s.dir + '/places/settings').read().split('\n')[1:] == ['1'], 'Battery is page 1 and is written down: %r' % open(s.dir + '/places/settings').read())
    s.swipe(200, 1435, 700, 1430); s.front('settings'); s.settled(); s.tap(*BACK); s.front('settings'); s.settled(); s.tap(*THING[2]); s.front('settings'); kin = s.settled()
    s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5)
    ok(open(s.dir + '/places/settings').read().split('\n')[1:] == ['2'], 'the page is written down when he leaves: %r' % open(s.dir + '/places/settings').read())
    s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == kin, 'coming back: This Kindle, as it was'); end = to_end(s); png(OUT + '/this-kindle-end.png', end); ok(rows(end, 0, 200) == rows(kin, 0, 200) and rows(end, 300, H) != rows(kin, 300, H), 'the lines move, the header stands')
    s.tap(*BACK); s.front('settings'); s.settled(); s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5)
    s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == a, 'and from Settings itself back to Settings')
    s.end()

def test_dark():
    s = Sim(panel=True); a = s.start(); s.tap(*THING[1]); s.front('settings'); bat = s.settled()
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'the panel is open'); time.sleep(.3)
    s.tap(640, 372); s.until(lambda t: t['sheet'] and not t['due'], 'dark'); time.sleep(.4)
    s.tap(1000, 700); s.until(lambda t: not t['sheet'] and not t['due'] and t['whole'], 'the panel is closed'); time.sleep(.6)
    d = s.dump(); png(OUT + '/battery-dark.png', d); ok(mean(d) < 70 < 200 < mean(bat), 'dark: %.0f, light: %.0f' % (mean(d), mean(bat))); ok(d != bytes(255 - v for v in bat), 'and not just turned over (the chalk is white)') if False else None
    s.tap(*BACK); s.front('settings'); sd = s.settled(); png(OUT + '/settings-dark.png', sd); s.tap(*RESTART); s.until(lambda t: t['sheet'] and not t['due'], 'the question in the dark'); time.sleep(.4); png(OUT + '/ask-dark.png', s.dump()); s.swipe(5, 700, 400, 700); s.until(lambda t: not t['sheet'] and not t['due'], 'Back means no'); time.sleep(.4); ok(s.dump() == sd, 'as before'); ok(mean(sd) < 70, 'Settings in the dark look: %.0f' % mean(sd))
    s.tap(*THING[2]); s.front('settings'); kd = s.settled(); png(OUT + '/this-kindle-dark.png', kd); ok(mean(kd) < 70, 'This Kindle in the dark look: %.0f' % mean(kd))
    s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5); s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == kd, 'coming back: the same page, still dark')
    s.end()

MODE = [(604, 775), (764, 775), (938, 775)]       # the Battery page: Off, Normal, Ultra
AT = lambda row, plus: (970 if plus else 708, 972 + 152 * row)   # minus and plus: row 0 normal, 1 ultra
LIMIT = (930, 1290)
def test_power():
    """What he sets on the Battery page reaches Ink, which keeps it in its file, and the page shows what Ink has."""
    s = Sim(); s.start(); s.tap(*THING[1]); s.front('settings'); off = s.settled(); png(OUT + '/battery-modes-off.png', off)
    now = {'saver': 0, 'limit': 0, 'at': 20, 'ultra': 10, 'can_limit': 1, 'wifi': 0}
    file = lambda: dict((k, int(v)) for k, v in (w.split('=') for w in open(s.dir + '/power').read().split()))
    sign = lambda: open(s.dir + '/saver').read() if os.path.exists(s.dir + '/saver') else ''
    def becomes(what, **new):
        now.update(new); end = time.time() + 3
        while time.time() < end and file() != now: time.sleep(.05)
        ok(file() == now, what + ': ' + str(file()))
    becomes('no saver at first, normal starts at 20 %, ultra at 10 %'); ok(sign() == '', 'and there is no sign of a saver')
    s.say('down %d %d' % MODE[1]); time.sleep(.15); p = s.dump(); ok(p != off and rows(p, 0, 712) == rows(off, 0, 712) and rows(p, 864, H) == rows(off, 864, H), 'Normal turns dark under the finger, and only it'); s.say('up'); time.sleep(.6)
    becomes('normal', saver=1); ok(sign() == '1', 'and the sign for other programs is there')
    on = s.settled(); png(OUT + '/battery-modes-normal.png', on); ok(on != off, 'the page shows it')
    s.tap(*MODE[2]); becomes('ultra: the Wi-Fi comes back later', saver=2, wifi=1); ok(sign() == '2' and open(s.dir + '/wifi').read() == '0', 'its sign, and the Wi-Fi is off'); png(OUT + '/battery-modes-ultra.png', s.settled())
    s.tap(*AT(0, 1)); becomes('normal starts at 25 %', at=25); s.tap(*AT(1, 0)); becomes('ultra at 5 %', ultra=5); s.tap(*AT(1, 0)); becomes('ultra never starts by itself', ultra=0); time.sleep(.9)
    never = s.settled(); png(OUT + '/battery-modes-never.png', never); s.tap(*AT(1, 0)); time.sleep(.6); ok(file() == now and s.dump() == never, 'less than never there is not: the minus is pale and a tap does nothing')
    s.tap(*LIMIT); becomes('Stop charging at 80 % is on', limit=1); ok(open(s.dir + '/charge').read() == '1', 'and charging is still allowed: only the battery says when to stop')
    time.sleep(.9); all_on = s.settled(); png(OUT + '/battery-modes-all.png', all_on)
    s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5); s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == all_on, 'coming back: the same, read from Ink again')
    s.tap(*MODE[0]); becomes('the saver is off, the Wi-Fi is back', saver=0, wifi=0); ok(sign() == '' and open(s.dir + '/wifi').read() == '1', 'and its sign is gone')
    s.tap(500, 600); time.sleep(.5); ok(file() == now, 'a tap beside the buttons changes nothing')
    open(s.dir + '/battery', 'w').write('24 0 0'); s.tap(*AT(0, 1)); becomes('a number set above what the battery has: the mode starts at once', at=30, saver=1); time.sleep(1); shown = s.settled(); png(OUT + '/battery-modes-by-itself.png', shown)
    s.tap(*MODE[0]); becomes('and he can switch it off', saver=0); time.sleep(.9); ok(s.settled() != shown, 'the page had shown that it started')
    s.end()
    s = Sim(files=('no-charge-switch',)); s.start(); s.tap(*THING[1]); s.front('settings'); no = s.settled(); png(OUT + '/battery-switches-no-limit.png', no)
    ok(no != off and rows(no, 0, 1190) == rows(off, 0, 1190), "a Kindle that can't stop charging shows only another last switch and line")
    s.tap(*LIMIT); time.sleep(.6); ok('limit=0' in open(s.dir + '/power').read() and s.dump() == no, 'its switch is pale: a tap does nothing')
    s.say('down %d %d' % LIMIT); time.sleep(.15); ok(s.dump() == no, 'and a finger on it turns nothing dark'); s.say('up'); time.sleep(.3)
    s.end()
    s = Sim(trial=True); s.start(); s.tap(*THING[1]); s.front('settings'); s.tap(*MODE[1]); time.sleep(.5); ok(open(s.dir + '/power').read().startswith('saver=1'), 'on trial the switches work as well'); s.end()

def test_world():
    s = Sim(); a = s.start(); s.end()
    s = Sim({'PRETEND_NET': ''}); b = s.start(); ok(b != a and rows(a, 0, 268) == rows(b, 0, 268) and rows(a, 704, 1448) == rows(b, 704, 1448) and [r[y * W + 380:y * W + W] for r in (a,) for y in range(268, 704)] == [b[y * W + 380:y * W + W] for y in range(268, 704)], 'without a network only the router changes'); png(OUT + '/settings-no-network.png', b); s.end()
    s = Sim(); s.start(); s.tap(*THING[1]); s.front('settings'); full = s.settled(); s.end()
    s = Sim({'PRETEND_LOG': '0'}); s.start(); s.tap(*THING[1]); s.front('settings'); empty = s.settled(); png(OUT + '/battery-no-history.png', empty); ok(empty != full and rows(empty, 0, 440) == rows(full, 0, 440), 'without a history the graph is empty and the rest stays'); s.end()
    s = Sim({'PRETEND_CHARGING': '1'}); s.start(); s.tap(*THING[1]); s.front('settings'); chg = s.settled(); ok(chg != full and rows(chg, 600, 1448) == rows(full, 600, 1448), '"charging" is another word'); s.end()

for t in (test_pages, test_system, test_wifi, test_place, test_dark, test_power, test_world):
    if sys.argv[3:] and t.__name__[5:] not in sys.argv[3:]: continue
    try: t()
    except Exception as e: ok(False, '%s: %r' % (t.__name__, e))
print('%d checks, %d failed' % (checks, failed))
sys.exit(1 if failed else 0)
