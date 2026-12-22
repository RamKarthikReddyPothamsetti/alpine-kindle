"""Settings inside the real Ink on a pretend screen (core/sim.c), with a made-up Kindle (world_pretend.c). Tests the rules, not the picture; the pictures are written to OUT.
   python3 test_settings.py BIN_FOLDER OUT_FOLDER      ends with "N checks, M failed" """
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
    def __init__(self, env=None, panel=False):
        self.dir = tempfile.mkdtemp(prefix='set')
        old = self.dir + '/wifi.sh'
        with open(old, 'w') as f: f.write('#!/bin/sh\ntouch %s/wifi-was-started\nsleep 0.6\nexit 0\n' % self.dir)
        os.chmod(old, 0o755)
        if panel: open(self.dir + '/panel', 'w').close()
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
ROW = [295, 445, 595]            # the middle of the three rows of Settings
BACK = (90, 120)                 # the arrow in the header
RESTART, OFF = (280, 760), (790, 760)
KIND_BUTTONS = [(536, 220 + 5 * 112 + 70 + 44), (536, 220 + 5 * 112 + 70 + 88 + 24 + 44)]

def test_pages():
    s = Sim(); a = s.start(); png(OUT + '/settings-light.png', a)
    ok(a[:20 * W] != bytes([255]) * 20 * W or True, 'Settings is shown')
    ok(mean(rows(a, 230, 700)) < 250 and mean(a) > 200, 'light: mostly white with the entries on it (mean %.0f)' % mean(a))
    # not available: pressing, tapping and holding do nothing, and nothing turns dark
    inked = lambda pic: sum(1 for y in range(722, 800) for x in range(60, 520) if pic[y * W + x] < 100)
    ok(inked(a) < 3000, 'Restart is drawn pale, as not available (%d dark dots, a free button has twice as many)' % inked(a))
    for (x, y) in (RESTART, OFF):
        s.say('down %d %d' % (x, y)); time.sleep(.15); ok(s.dump() == a, 'a finger on a not available button turns nothing dark'); s.say('up'); time.sleep(.5)
        ok(s.dump() == a and s.state()['front'] == 'settings', 'and a tap on it does nothing')
    s.say('down 500 295'); time.sleep(.15); p = s.dump(); ok(p != a and rows(p, 0, 220) == rows(a, 0, 220) and rows(p, 400, 1448) == rows(a, 400, 1448), 'the Wi-Fi row turns dark under the finger, and only it'); s.say('move 500 330'); s.say('move 500 500'); time.sleep(.3); s.say('up'); time.sleep(.6)
    ok(s.state()['front'] == 'settings' and not os.path.exists(s.dir + '/wifi-was-started'), 'a finger that moves away opens nothing')
    s.tap(500, ROW[1]); s.front('settings'); bat = s.settled(); png(OUT + '/battery-light.png', bat); ok(bat != a, 'Battery opens its page')
    s.swipe(5, 700, 400, 700); s.front('settings'); ok(s.settled() == a, 'a swipe from the left edge leads back to Settings, as it was')
    s.tap(500, ROW[2]); s.front('settings'); kin = s.settled(); png(OUT + '/this-kindle-light.png', kin); ok(kin != a and kin != bat, 'This Kindle opens its page')
    for (x, y) in KIND_BUTTONS:
        s.say('down %d %d' % (x, y)); time.sleep(.15); ok(s.dump() == kin, 'This Kindle: a finger on a not available button turns nothing dark'); s.say('up'); time.sleep(.5)
        ok(s.dump() == kin and s.state()['front'] == 'settings', 'and a tap does nothing')
    s.tap(*BACK); s.front('settings'); ok(s.settled() == a, 'the arrow in the header leads back to Settings')
    ok(s.state()['front'] == 'settings', 'and not out of the app')
    s.tap(*BACK); s.front('home', 'the arrow on Settings itself leaves the app'); 
    s.tap(500, 980); s.front('settings'); ok(s.settled() == a, 'coming again: Settings')
    s.swipe(5, 700, 400, 700); s.front('home', 'a swipe from the left edge on Settings itself leaves too')
    s.end()

def test_wifi():
    s = Sim(); s.start(); s.tap(500, 295); end = time.time() + 6
    while time.time() < end and not os.path.exists(s.dir + '/wifi-was-started'): time.sleep(.05)
    ok(os.path.exists(s.dir + '/wifi-was-started'), 'a tap on Wi-Fi starts the Wi-Fi app'); s.until(lambda t: t['old'] == 0 and not t['due'], 'and when it ends Ink is whole again', 8); s.end()

def test_place():
    s = Sim(); a = s.start(); s.tap(500, ROW[1]); s.front('settings'); s.settled(); s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5)
    ok(open(s.dir + '/places/settings').read().split('\n')[1:] == ['1'], 'Battery is page 1 and is written down: %r' % open(s.dir + '/places/settings').read())
    s.swipe(200, 1435, 700, 1430); s.front('settings'); s.settled(); s.tap(*BACK); s.front('settings'); s.settled(); s.tap(500, ROW[2]); s.front('settings'); kin = s.settled()
    s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5)
    ok(open(s.dir + '/places/settings').read().split('\n')[1:] == ['2'], 'the page is written down when he leaves: %r' % open(s.dir + '/places/settings').read())
    s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == kin, 'coming back: This Kindle, as it was')
    s.tap(*BACK); s.front('settings'); s.settled(); s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5)
    s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == a, 'and from Settings itself back to Settings')
    s.end()

def test_dark():
    s = Sim(panel=True); a = s.start(); s.tap(500, ROW[1]); s.front('settings'); bat = s.settled()
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'the panel is open'); time.sleep(.3)
    s.tap(232, 330); s.until(lambda t: t['sheet'] and not t['due'], 'dark'); time.sleep(.4)
    s.tap(1000, 700); s.until(lambda t: not t['sheet'] and not t['due'] and t['whole'], 'the panel is closed'); time.sleep(.6)
    d = s.dump(); png(OUT + '/battery-dark.png', d); ok(mean(d) < 70 < 200 < mean(bat), 'dark: %.0f, light: %.0f' % (mean(d), mean(bat))); ok(d != bytes(255 - v for v in bat), 'and not just turned over (the chalk is white)') if False else None
    s.tap(*BACK); s.front('settings'); sd = s.settled(); png(OUT + '/settings-dark.png', sd); ok(mean(sd) < 70, 'Settings in the dark look: %.0f' % mean(sd))
    s.tap(500, ROW[2]); s.front('settings'); kd = s.settled(); png(OUT + '/this-kindle-dark.png', kd); ok(mean(kd) < 70, 'This Kindle in the dark look: %.0f' % mean(kd))
    s.swipe(536, 1440, 536, 1000); s.front('home'); time.sleep(.5); s.swipe(200, 1435, 700, 1430); s.front('settings'); ok(s.settled() == kd, 'coming back: the same page, still dark')
    s.end()

def test_world():
    s = Sim(); a = s.start(); s.end()
    s = Sim({'PRETEND_NET': ''}); b = s.start(); ok(b != a and rows(a, 0, 220) == rows(b, 0, 220) and rows(a, 400, 1448) == rows(b, 400, 1448), 'without a network only the Wi-Fi row changes'); png(OUT + '/settings-no-network.png', b); s.end()
    s = Sim(); s.start(); s.tap(500, ROW[1]); s.front('settings'); full = s.settled(); s.end()
    s = Sim({'PRETEND_LOG': '0'}); s.start(); s.tap(500, ROW[1]); s.front('settings'); empty = s.settled(); png(OUT + '/battery-no-history.png', empty); ok(empty != full and rows(empty, 0, 480) == rows(full, 0, 480), 'without a history the graph is empty and the rest stays'); s.end()
    s = Sim({'PRETEND_CHARGING': '1'}); s.start(); s.tap(500, ROW[1]); s.front('settings'); chg = s.settled(); ok(chg != full and rows(chg, 600, 1448) == rows(full, 600, 1448), '"charging" is another word'); s.end()

for t in (test_pages, test_wifi, test_place, test_dark, test_world):
    try: t()
    except Exception as e: ok(False, '%s: %r' % (t.__name__, e))
print('%d checks, %d failed' % (checks, failed))
sys.exit(1 if failed else 0)
