"""Clock inside the real Ink on a pretend screen (core/sim.c) with a pretend Kindle: its clock runs ahead by the seconds in the file `ahead`, so that a timer of five minutes
   rings within a second. Tests what he can do and what Ink does about it, not the picture; the pictures are written to OUT.
   python3 test_clock.py BIN_FOLDER OUT_FOLDER      ends with "N checks, M failed" """
import datetime, os, shutil, signal, struct, subprocess, sys, tempfile, time, zlib

BIN, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.environ['INK_FONTS'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../third_party/inkwell-1.2.0/fonts')
W, H = 1072, 1448
checks = failed = 0
os.makedirs(OUT, exist_ok=True)
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)

def png(path, grey):
    raw = b''.join(b'\0' + grey[y * W:(y + 1) * W] for y in range(H))
    def chunk(n, d): return struct.pack('>I', len(d)) + n + d + struct.pack('>I', zlib.crc32(n + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

def epoch(y, mo, d, h, mi, s=0): return int(datetime.datetime(y, mo, d, h, mi, s, tzinfo=IST).timestamp())
WED = (2026, 12, 23)                     # a Wednesday

class Sim:
    def __init__(self, panel=False, ring=None, at=(6, 50, 0), day=WED):
        self.dir = tempfile.mkdtemp(prefix='clk'); d = self.dir
        for a in ('home', 'clock'): os.symlink(BIN + '/' + a if a == 'clock' else BIN + '/clock-home', d + '/' + a)
        if panel: open(d + '/panel', 'w').close()
        open(d + '/apps.txt', 'w').write('home new %s/home\nclock new %s/clock\n' % (d, d))
        self.day = day
        self.ahead(*at)
        if ring: open(d + '/ring', 'w').write(ring(self))
        e = dict(os.environ, TZ='IST-5:30', INK_AHEAD=d + '/ahead', INK_CLOCK_FILE=d + '/clock.data')
        self.p = subprocess.Popen([BIN + '/sim', d], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(d + '/err', 'a'), text=True, bufsize=1, env=e)
    def ahead(self, h, m, s=0, day=None):
        t = epoch(*(day or self.day), h, m, s); open(self.dir + '/ahead', 'w').write('%d\n' % (t - time.time())); return t
    def now(self): return int(time.time() + int(float(open(self.dir + '/ahead').read())))
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-2000:])
        s = dict(w.split('=', 1) for w in line.split())
        for k in s:
            if k not in ('front', 'open'): s[k] = int(s[k])
        return s
    def until(self, good, what, seconds=6.0):
        end = time.time() + seconds
        while True:
            s = self.state()
            if good(s): ok(True, what); return s
            if time.time() > end: ok(False, what + ': ' + str(s)); return s
            time.sleep(.01)
    def tap(self, x, y, wait=.45): time.sleep(wait); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); time.sleep(.35)
    def hold(self, x, y): time.sleep(.45); self.say('down %d %d' % (x, y)); time.sleep(.9); self.say('up'); time.sleep(.4)
    def swipe(self, x0, y0, x1, y1, ms=120):
        self.say('down %d %d' % (x0, y0))
        for i in range(1, 9): time.sleep(ms / 8000); self.say('move %d %d' % (x0 + (x1 - x0) * i // 8, y0 + (y1 - y0) * i // 8))
        self.say('up')
    def front(self, name, what=None): return self.until(lambda s: s['front'] == name and s['whole'] and not s['due'], what or name + ' is in front')
    def dump(self, what='page'):
        path = self.dir + '/dump.pgm'; self.say('%s %s' % (what, path)); self.p.stdout.readline()
        return open(path, 'rb').read()[-W * H:]
    def settled(self): time.sleep(.7); return self.dump()
    def open_clock(self): self.front('home'); time.sleep(.4); self.tap(500, 700); self.front('clock'); return self.settled()
    def rings(self): return [l.split() for l in open(self.dir + '/ink.log') if ' rings ' in l]
    def ring_file(self): p = self.dir + '/ring'; return [l.rstrip('\n').split('\t') for l in open(p)] if os.path.exists(p) else []
    def data(self): return open(self.dir + '/clock.data').read().split('\n')
    def light(self): p = self.dir + '/light'; return open(p).read().split() if os.path.exists(p) else []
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

def rows(pic, y0, y1): return pic[y0 * W:y1 * W]
def mean(x): return sum(x) / len(x)
LESS, MORE = (160, 730), (910, 730)
QUICK = [(146, 848), (346, 848), (546, 848)]
GO, STOP_RIGHT = (840, 848), (782, 848)
PAUSE = (290, 848)
NEW = (900, 120)                          # "+ New alarm" in the header
def alarm_row(i): return 1056 + 112 * i
BACK = (90, 120)
HOUR = [(290, 648), (782, 648)]
MINUTE = [(167, 852), (413, 852), (659, 852), (905, 852)]
REPEAT = [(208, 1056), (536, 1056), (864, 1056)]
RING_STOP, RING_SNOOZE = (536, 760), (536, 920)

def test_pages():
    s = Sim(at=(6, 49, 54)); a = s.open_clock(); png(OUT + '/clock-light.png', a)
    ok(mean(rows(a, 226, 540)) < 253 and mean(a) > 200, 'light: the time is on white paper (mean %.0f)' % mean(a))
    end = time.time() + 12; b = a
    while b == a and time.time() < end: time.sleep(.3); b = s.dump()
    ok(b != a and rows(a, 0, 226) == rows(b, 0, 226) and rows(a, 550, H) == rows(b, 550, H), 'the next minute changes the time by itself, and only the time (the rest of the page stays quiet)')
    s.tap(*BACK); s.front('home', 'the arrow leads out of Clock'); s.tap(500, 700); s.front('clock'); ok(s.settled() != a, 'coming back: it shows the new time')
    old = rows(s.dump(), 226, 440); s.tap(*BACK); s.front('home'); s.ahead(8, 15); time.sleep(.45); s.say('down 500 700'); time.sleep(.07); s.say('up'); seen = []; end = time.time() + 1.2
    while time.time() < end: seen.append(rows(s.dump(), 226, 440))
    ok(len(set(seen)) > 1 and old not in seen, 'coming back later: never for a moment the time of before (%d pictures, %d of them the old time)' % (len(seen), seen.count(old)))
    s.end()
    s = Sim(panel=True); s.open_clock()
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'the panel is open'); time.sleep(.3)
    s.tap(640, 372); s.until(lambda t: t['sheet'] and not t['due'], 'dark'); time.sleep(.4)
    s.tap(1000, 700); s.until(lambda t: not t['sheet'] and not t['due'] and t['whole'], 'the panel is closed'); time.sleep(.7)
    d = s.dump(); png(OUT + '/clock-dark.png', d); ok(mean(d) < 70, 'dark: white on black (mean %.0f)' % mean(d))
    s.end()

def test_timer():
    s = Sim(); a = s.open_clock()
    s.tap(*MORE); m = s.settled(); ok(m != a and rows(m, 0, 630) == rows(a, 0, 630) and rows(m, 890, H) == rows(a, 890, H), '+1 min makes it 11 minutes: only the number and the chosen quick button change')
    s.tap(*LESS); s.tap(*LESS); ok(s.settled() != m, '- makes it shorter'); s.tap(*QUICK[0]); five = s.settled(); png(OUT + '/clock-timer-5.png', five)
    s.tap(*GO); s.until(lambda t: not t['due'], 'Start'); running = s.settled(); png(OUT + '/clock-timer-running.png', running)
    ok(running != five and s.data()[1].startswith('timer 1 '), 'it runs, and the file says so: ' + s.data()[1])
    ok([l[1] for l in s.ring_file()] == ['100'] and s.ring_file()[0][3] == 'Timer finished' and abs(int(s.ring_file()[0][0]) - (s.now() + 300)) <= 3, 'Ink keeps the end of it')
    s.tap(*PAUSE); paused = s.settled(); ok(paused != running and s.data()[1].startswith('timer 2 ') and s.ring_file() == [], 'Pause: Ink has nothing due, the seconds left are kept: ' + s.data()[1])
    s.ahead(6, 50, 0, day=(2026, 12, 24)); time.sleep(2); ok(s.rings() == [], 'a paused timer never rings')
    s.tap(*PAUSE); s.until(lambda t: not t['due'], 'Continue'); end = int(s.ring_file()[0][0]); ok(abs(end - (s.now() + 300)) <= 3, 'it goes on with the same time that was left')
    s.tap(*STOP_RIGHT); ok(s.ring_file() == [] and s.data()[1].startswith('timer 0 '), 'Stop: nothing is due, no timer'); ok(rows(s.settled(), 600, H) == rows(five, 600, H), 'and the page is as before Start')
    for _ in range(4): s.tap(*LESS)
    s.tap(*GO); s.until(lambda t: not t['due'], 'a timer of one minute'); time.sleep(.5); sec1 = s.dump(); time.sleep(3.3); sec2 = s.dump(); time.sleep(1.5); sec3 = s.dump()
    ok(sec1 != sec2 and sec2 != sec3, 'in the last minute the seconds run')
    s.end()

def test_rings():
    s = Sim(); s.open_clock(); s.tap(*QUICK[0]); s.tap(*GO); s.until(lambda t: not t['due'], 'a timer of 5 minutes is running')
    s.tap(*BACK); s.front('home', 'he goes Home meanwhile'); time.sleep(.5); home = s.dump(); fl = s.state()['flashes']
    end = int(s.ring_file()[0][0]); open(s.dir + '/ahead', 'w').write('%d\n' % (end - time.time() + 2)); 
    s.until(lambda t: t['front'] == 'clock' and not t['due'], 'when it is due, the Clock comes to the front, whatever he was doing', 8); time.sleep(.8); ring = s.dump(); png(OUT + '/clock-ring-timer.png', ring)
    ok(len(s.rings()) == 1 and s.rings()[0][1:4] == ['clock', 'rings', '100'], 'Ink says that it rings: ' + str(s.rings()))
    s.until(lambda t: t['flashes'] >= fl + 3, 'the screen flashes three times', 9)
    ok(s.light()[:1] == ['shine'], 'the light goes up')
    s.until(lambda t: True, 'a moment', 1); time.sleep(4.2); ok(s.light() == ['shine', 'back'], 'and comes down again: ' + str(s.light()))
    ok(ring != home and mean(rows(ring, 220, 300)) < 250, 'the page says that the timer is finished')
    s.tap(*RING_STOP); s.front('home', 'Stop: one tap, and he is back where he was'); ok(s.ring_file() == [] and s.data()[1].startswith('timer 0 '), 'nothing is due any more, the timer is over')
    ok(s.state()['flashes'] <= fl + 3 + 1, 'and the flashing stops')
    s.end()

def test_alarms():
    s = Sim(at=(6, 50, 0)); a = s.open_clock()
    s.tap(*NEW); s.front('clock'); e = s.settled(); png(OUT + '/clock-edit.png', e); ok(e != a, 'New alarm opens the page of an alarm')
    ok(len(s.ring_file()) == 1 and s.ring_file()[0][:3] == [str(epoch(*WED, 7, 0)), '1', 'clock'] and s.ring_file()[0][3] == 'Alarm 7:00 AM', 'it is 7:00 AM, once, and Ink keeps it at once: ' + str(s.ring_file()))
    s.tap(*HOUR[1]); s.tap(*MINUTE[3]); s.tap(*MINUTE[3]); s.tap(*MINUTE[1]); ok(s.ring_file()[0][0] == str(epoch(*WED, 8, 9)), '+1 hour, +10 minutes, -1 minute: 8:09')
    s.tap(*HOUR[0]); s.tap(*MINUTE[0])
    for _ in range(4): s.tap(*MINUTE[1])
    ok(s.ring_file()[0][0] == str(epoch(*WED, 7, 0)) and not s.ring_file()[0][3].endswith('9 AM'), 'and back to 7:00')
    s.tap(*REPEAT[1]); ok(s.data()[-2].endswith(' 7 0 1'), 'every day: ' + str(s.data()))
    s.tap(*BACK); s.front('clock'); lst = s.settled(); png(OUT + '/clock-alarm.png', lst)
    s.ahead(6, 59, 40); time.sleep(.5); s.until(lambda t: len(s.rings()) == 1 or not s.rings() == [], 'the alarm rings at 7:00', 30)
    s.until(lambda t: not t['due'], 'and the page is there', 5); time.sleep(.8); r = s.dump(); png(OUT + '/clock-ring-alarm.png', r); ok(r != lst, 'the page shows the alarm')
    ids = sorted(int(x[1]) for x in s.ring_file()); ok(ids == [1, 9], 'the next ring of a daily alarm is kept in the other place while this one rings: ' + str(s.ring_file()))
    nxt = [x for x in s.ring_file() if x[1] == '9'][0]; ok(nxt[0] == str(epoch(2026, 12, 24, 7, 0)), 'for tomorrow at 7:00')
    s.tap(*RING_SNOOZE); s.front('home', 'In 5 minutes: he is back where he was'); mine = [x for x in s.ring_file() if x[1] == '1'][0]; ok(abs(int(mine[0]) - (s.now() + 300)) <= 3, 'it rings again in 5 minutes')
    s.ahead(7, 5, 30); s.until(lambda t: t['front'] == 'clock' and not t['due'], 'it does ring again', 12); time.sleep(.6); s.tap(*RING_STOP); s.front('home')
    ok(sorted(x[1] for x in s.ring_file()) == ['9'], 'Stop: only tomorrow is left: ' + str(s.ring_file()))
    s.tap(500, 700); s.front('clock'); s.settled()
    s.tap(950, alarm_row(0)); time.sleep(.5); ok(s.ring_file() == [] and s.data()[-2].endswith(' 0 7 0 1'), 'the switch turns it off: nothing is due: ' + str(s.data()[-3:]))
    s.tap(950, alarm_row(0)); ok(len(s.ring_file()) == 1, 'and on: it is due again')
    s.end()

def test_once_and_weekdays():
    s = Sim(at=(6, 50, 0)); s.open_clock(); s.tap(*NEW); s.front('clock'); s.tap(*REPEAT[0]); s.tap(*BACK); s.front('clock'); s.settled()
    s.ahead(7, 0, 5); s.until(lambda t: t['front'] == 'clock' and len(s.rings()) == 1, 'a once-alarm rings', 12); time.sleep(.8)
    ok(s.data()[-2].startswith('alarm 0 7 0 0') and [x[1] for x in s.ring_file()] == ['1'], 'and turns itself off while it rings, nothing is kept for tomorrow: ' + str(s.data()[-2:]) + str(s.ring_file()))
    s.tap(*RING_STOP); s.front('home'); ok(s.ring_file() == [], 'Stop: nothing is due'); s.end()
    s = Sim(at=(20, 0, 0), day=(2026, 12, 25)); s.open_clock(); s.tap(*NEW); s.front('clock'); s.tap(*REPEAT[2])
    ok(s.ring_file()[0][0] == str(epoch(2026, 12, 28, 7, 0)), 'weekdays: on a Friday evening the next ring is Monday at 7:00'); s.end()

def test_list():
    s = Sim(); s.open_clock()
    for i in range(4):
        s.tap(*NEW); s.front('clock'); s.tap(*HOUR[1]); s.tap(*BACK); s.front('clock'); s.settled()
    full = s.settled(); png(OUT + '/clock-four.png', full); ok(len(s.ring_file()) == 4, 'four alarms are kept by Ink')
    s.tap(*NEW); time.sleep(.4); ok(s.dump() == full and len(s.ring_file()) == 4, 'there is no fifth one: the button for it is pale and does nothing')
    s.hold(300, alarm_row(1)); s.front('clock'); time.sleep(.5); menu = s.dump(); png(OUT + '/clock-delete.png', menu); ok(menu != full, 'holding an alarm opens a menu beside it')
    s.tap(100, 700); time.sleep(.5); ok(s.dump() == full and len(s.ring_file()) == 4, 'a tap beside the menu closes it, nothing is deleted')
    s.hold(300, alarm_row(1)); time.sleep(.5)
    s.tap(536, alarm_row(1) + 150); time.sleep(.6); ok(len(s.ring_file()) == 3 and sum(l.startswith('alarm') for l in s.data()) == 3, 'Delete removes it, and Ink forgets its ring: ' + str(s.ring_file()))
    s.end()

def planted(me): # an alarm at 6:30, and what Ink holds for it
    open(me.dir + '/clock.data', 'w').write('minutes 10\ntimer 0 0 0\nalarm 1 6 30 0\n')
    return '%d\t1\tclock\tAlarm 6:30 AM\n' % epoch(*WED, 6, 30)

def test_missed():
    s = Sim(at=(9, 0, 0), ring=planted); s.until(lambda t: t['front'] == 'clock' and not t['due'], 'the Kindle was off: it rings at the start, and Clock is in front', 10); time.sleep(.8)
    late = s.dump(); png(OUT + '/clock-ring-missed.png', late); s.end()
    s = Sim(at=(6, 30, 20), ring=planted); s.until(lambda t: t['front'] == 'clock' and not t['due'], 'on time it rings too', 10); time.sleep(.8)
    ok(s.dump() != late and rows(s.dump(), 0, 500) == rows(late, 0, 500), 'but only a late one says that it could not ring then (and that line is the only difference)'); s.end()

for t in [f for f in (test_pages, test_timer, test_rings, test_alarms, test_once_and_weekdays, test_list, test_missed) if not sys.argv[3:] or f.__name__ in sys.argv[3:]]:
    try: t()
    except Exception as e: ok(False, '%s: %r' % (t.__name__, e))
print('%d checks, %d failed' % (checks, failed))
sys.exit(1 if failed else 0)
