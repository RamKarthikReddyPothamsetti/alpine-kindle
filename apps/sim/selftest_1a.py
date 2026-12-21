#!/usr/bin/env python3
"""SELF-WRITTEN TESTS: written by the same agent that wrote the code, NOT an independent test from the contract.
Short reproductions of desk/SPEC-1A.md, section by section, on both stand-ins: sim-probe and sim-term (apps) and Desk.
    python3 apps/sim/selftest_1a.py [--no-build] [-v] [WORD ...]      -v: print the passed checks too; WORD: only the checks with it in their name
Needs desk/out (panel.bit, font.json and the pages)."""
import concurrent.futures as cf, glob, hashlib, os, re, shutil, struct, subprocess, sys, tempfile, zlib

SIM = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.dirname(SIM)
ROOT = os.path.dirname(APPS)
DESK = os.path.join(ROOT, 'desk')
PROBE, TERM = os.path.join(APPS, 'out', 'sim-probe'), os.path.join(APPS, 'out', 'sim-term')
TMP = tempfile.mkdtemp(prefix='selftest-1a-')
DSIM = os.path.join(TMP, 'desk-sim')
W, H = 1072, 1448
results = []
words = [a for a in sys.argv[1:] if not a.startswith('-')]


def check(name, ok, detail=''):
    if words and not any(w in name for w in words): return
    results.append(bool(ok))
    if not ok or '-v' in sys.argv: print(('pass  ' if ok else 'FAIL  ') + name + ('' if ok else '\n      ' + str(detail)[:1500]))


# ---- shell folders: without a Glance picture, with one of 400 rows, with one that cannot be read -------------------
GL = b''.join((hashlib.sha256(b'%d' % r).digest() * 5)[:134] for r in range(400))


def folder(name, glance=None, mode=None):
    d = os.path.join(TMP, name)
    os.mkdir(d)
    for f in glob.glob(os.path.join(DESK, 'out', '*')):
        if os.path.basename(f) == 'glance.bit' or not os.path.isfile(f): continue
        if f.endswith(('.bit', '.json')) or f.endswith('house.bin'): shutil.copy(f, d)
    if glance is not None:
        p = os.path.join(d, 'glance.bit')
        open(p, 'wb').write(glance)
        if mode is not None: os.chmod(p, mode)
    return d


PLAIN, GLANCE, LOCKED, BADSIZE = folder('plain'), folder('glance', GL), folder('locked', GL, 0), folder('badsize', GL + b'x')


class Run:
    """One run of a stand-in. out: stdout lines; err: stderr; rc; shots: the pictures' folder."""
    n = 0

    def __init__(self, script, exe=PROBE, args=(), dir=PLAIN, env=None, shots=None):
        Run.n += 1
        self.shots = shots or os.path.join(TMP, 'shots%d' % Run.n)
        e = {**os.environ, 'INK_SHELL_DIR': dir, 'INK_SHOT_DIR': self.shots, **(env or {})}
        e.pop('INK_NO_SHELL', None)
        if exe == DSIM:
            path = os.path.join(TMP, 'script%d' % Run.n)
            open(path, 'w').write(script)
            e['DESK_SIM_SCRIPT'] = path
            p = subprocess.run([exe, dir], capture_output=True, text=True, env=e, timeout=60)
        else:
            p = subprocess.run([exe, *args], input=script, capture_output=True, text=True, env=e, timeout=60)
        self.out, self.err, self.rc = p.stdout.splitlines(), p.stderr, p.returncode
        if 'Sanitizer' in self.err or 'runtime error' in self.err: check('no sanitizer report in run %d' % Run.n, False, self.err[-1500:])
        self.app = [l[4:] for l in self.out if l.startswith('app ')]
        self.refresh = [l for l in self.out if l.startswith('refresh ')]
        self.desk = [(int(m[1]), m[2]) for m in (re.match(r'\[ *(\d+)\] (.*)', l) for l in self.out) if m]

    def __repr__(self): return 'rc=%s\n%s\n--stderr--\n%s' % (self.rc, '\n'.join(self.out[-40:]), self.err[-900:])
    def log(self, word): return (self.err + '\n'.join(self.out)).count(word)
    def ds(self, word): return [(t, l) for t, l in self.desk if word in l]


def png(path):
    """Width, height and the dots as grey levels 0..15."""
    b, at, data, hdr = open(path, 'rb').read(), 8, b'', None
    assert b[:8] == b'\x89PNG\r\n\x1a\n'
    while at < len(b):
        n, kind = struct.unpack('>I4s', b[at:at + 8])
        body = b[at + 8:at + 8 + n]
        assert zlib.crc32(kind + body) == struct.unpack('>I', b[at + 8 + n:at + 12 + n])[0]
        if kind == b'IHDR': hdr = struct.unpack('>IIBBBBB', body)
        if kind == b'IDAT': data += body
        at += 12 + n
    w, h, depth = hdr[:3]
    raw, row, prev, px = zlib.decompress(data), (w * depth + 7) // 8, None, []
    prev = bytes(row)
    for y in range(h):
        f, line = raw[y * (row + 1)], raw[y * (row + 1) + 1:(y + 1) * (row + 1)]
        prev = bytes((a + b) & 255 for a, b in zip(line, prev)) if f == 2 else line
        px += [(v >> (7 - i) & 1) * 15 for v in prev for i in range(8)][:w] if depth == 1 else [n for v in prev for n in (v >> 4, v & 15)][:w]
    return w, h, px


def pgm(path):
    b = open(path, 'rb').read()
    return [(v + 8) // 17 for v in b[-W * H:]]


WHOLE = 'refresh top=0 bottom=1447 left=0 right=1071 wf=GC16 full=1 wait=1'
BARLINE = 'refresh top=0 bottom=39 left=0 right=1071 wf=A2 full=0 wait=1'
PANEL = 'refresh top=64 bottom=503 left=0 right=1071 wf=A2 full=0 wait=1'
SHUT = 'refresh top=64 bottom=503 left=0 right=1071 wf=GC16 full=1 wait=0'
GOPEN = 'refresh top=40 bottom=439 left=0 right=1071 wf=A2 full=0 wait=1'
GSHUT = 'refresh top=40 bottom=439 left=0 right=1071 wf=GC16 full=1 wait=0'
OPEN = 'wait 1000\nswipe 900 60 900 260 200\nwait 900\n'


def fingers(places, dy=130, steps=4, first=0, wait=30, lift=True, before=''):
    """A swipe down with one finger per place; every finger reports on its own."""
    s = before
    for i, (x, y) in enumerate(places, first): s += 'slot %d\ndown %d %d\nwait 20\n' % (i, x, y)
    for k in range(1, steps + 1):
        for i, (x, y) in enumerate(places, first): s += 'slot %d\nmove %d %d\n' % (i, x, y + dy * k // steps)
        s += 'wait %d\n' % wait
    if lift:
        for i, _ in enumerate(places, first): s += 'slot %d\nup\nwait 10\n' % i
    return s


THREE = [(300, 600), (500, 620)]  # the panel reports two of his three fingers: SHOT_FINGERS 2, SHOT_DOWN 60 (section 7, 10:10)
still = lambda app: [l for l in app if not l.startswith('move ')]  # the app has the first one's moves until both are 24 px down


def bar():  # ---- section 3: there is no bar in an app (SPEC-shell2 1)
    r = Run('wait 1000\ntap 80 20\nwait 1500\n')
    check('3 a tap in the top rows: the place is saved once, no Go Home, the app goes on',
          r.rc == 0 and r.out[-2:] == ['touchfile 80 20', 'end'] and r.out.count('touchfile 80 20') == 1
          and not r.app and len(r.refresh) == 2 and r.log('Go Home') == 0, r)
    check('3 the top rows are no bar button and log no bar tap', r.log('bar 80,20') == 0, r)
    for x, y, iny in ((159, 39, 1), (160, 39, 1), (0, 0, 1), (159, 40, 0)):
        r = Run('wait 1000\ntap %d %d\nwait 1500\n' % (x, y), dir=GLANCE)
        check('3 tap %d,%d: %s' % (x, y, 'nothing in the top rows' if iny else 'the app\'s'),
              r.rc == 0 and (bool(r.app) == (not iny)) and (len(r.refresh) == 2 if iny else True), r)
    for d in (23, 24):
        r = Run('wait 1000\ndown 80 10\nwait 40\nmove 80 %d\nwait 40\nmove 80 10\nwait 40\nup\nwait 1500\n' % (10 + d))
        check('3 a finger in the top rows that moved %d px and came back: no Go Home, the app gets nothing' % d, r.rc == 0 and not r.app, r)
    pair = lambda dx, dy, ms, x=500, more='': Run('wait 1000\ntap %d 5\nwait %d\ntap %d %d\n%swait 900\n' % (x, ms, x + dx, 5 + dy, more))
    for dx, dy, ms in ((0, 0, 400), (0, 0, 401), (48, 0, 100), (49, 0, 100), (0, 34, 100), (-48, 0, 100)):
        r = pair(dx, dy, ms)
        check('3 two taps %+d,%+d after %d ms: no Clean Screen, no exit, the app gets nothing' % (dx, dy, ms),
              r.refresh.count(WHOLE) == 0 and r.rc == 0 and not r.app, r)
    r = pair(0, 0, 100, more='wait 100\ntap 500 5\n')
    check('3 three taps: no Clean Screen', r.refresh.count(WHOLE) == 0, r)
    r = pair(0, 0, 100, more='wait 100\ntap 500 5\nwait 100\ntap 500 5\n')
    check('3 four taps: no Clean Screen', r.refresh.count(WHOLE) == 0, r)
    r = pair(0, 0, 100, x=160)
    check('3 two taps at x 160: no Clean Screen and no exit', r.refresh.count(WHOLE) == 0 and r.rc == 0, r)
    for what, mid in (('an app tap', 'tap 500 700\n'), ('a drag in the top rows', 'swipe 500 5 560 5 50\n')):
        r = Run('wait 1000\ntap 500 5\nwait 50\n%swait 50\ntap 500 5\nwait 900\n' % mid)
        check('3 %s between the two taps: still no Clean Screen' % what, r.refresh.count(WHOLE) == 0, r)
    r = Run('wait 1000\ntap 900 5\nwait 100\ntap 900 5\nwait 900\n', dir=GLANCE)
    check('3 two taps in the Control Panel zone open no panel and clean nothing', r.refresh.count(WHOLE) == 0 and PANEL not in r.out, r)
    r = Run(OPEN + 'tap 150 430\nwait 500\n')
    check('2 the Control Panel\'s Clean screen button: one full flash and the panel stays', r.refresh.count(WHOLE) == 1 and not r.app, r)
    r = Run(OPEN + 'tap 500 5\nwait 100\ntap 500 5\nwait 900\n')
    check('2 a tap in the top rows when the panel is open is the panel\'s: it closes and never cleans', r.refresh.count(SHUT) == 1 and r.refresh.count(WHOLE) == 0, r)
    r = Run(OPEN + 'tap 80 5\nwait 900\n')
    check('2 a tap on the old Alpine place when the panel is open closes the panel and does not go Home', r.refresh.count(SHUT) == 1 and r.rc == 0, r)


def home():  # ---- sections 4, 5 and 8
    r = Run('wait 1000\nswipe 500 1440 500 1300 200\nwait 900\n', args=['moves'])
    i = r.out.index('exit 13') if 'exit 13' in r.out else 0
    check('4 a swipe up of 140 px: exit 13 at the first place 120 px up or more (a report every 7 px), while the finger is down, and the app gets nothing', r.rc == 13 and r.out[i - 1] == 'touchfile 500 1314' and not r.app, r)
    r = Run('wait 1000\nswipe 500 1440 558 1320 200\nwait 900\n')
    check('4 a slope just steeper than 2:1 still goes Home', r.rc == 13, r)
    r = Run('wait 1000\ndown 500 1440\nmove 500 1318\nup\nwait 900\n', args=['moves'])
    check('4 all in one read: exit 13, the place saved once', r.rc == 13 and r.out[-2:] == ['touchfile 500 1318', 'exit 13'] and r.out.count('touchfile 500 1318') == 1, r)
    r = Run('wait 1000\ndown 500 1440\nwait 30\nmove 500 1430\nwait 30\nmove 540 1430\nwait 30\nmove 600 1420\nwait 30\nup\nwait 900\n', args=['moves'])
    check('4 sideways: given up at its first place 24 px away, then an ordinary app finger', r.app == ['down 500 1400', 'move 540 1390', 'move 600 1380', 'tap 500 1400 600 1380'], r)
    r = Run('wait 1000\ndown 500 1400\nwait 30\nmove 500 1423\nwait 30\nmove 500 1424\nwait 30\nup\nwait 900\n', args=['moves'])
    check('4 24 px straight down: given up too', r.app == ['down 500 1360', 'move 500 1384', 'tap 500 1360 500 1384'], r)
    r = Run('wait 1000\ndown 500 1400\nwait 400\nup\nwait 900\n', args=['ticker'])
    check('4 a tap in the zone: down and tap at the lift', r.app == ['down 500 1360', 'tap 500 1360 500 1360'], r)
    r = Run('wait 1000\ndown 500 1400\nwait 30\nmove 505 1380\nwait 30\nup\nwait 900\n', args=['moves'])
    check('4 a tap that slipped 20 px is a tap, without moves', r.app == ['down 500 1360', 'tap 500 1360 505 1340'], r)
    r = Run('wait 1000\nswipe 500 1440 500 1330 200\nwait 900\n', args=['moves'])
    check('4 110 px up, then the lift: swallowed', r.rc == 0 and not r.app, r)
    r = Run('wait 1000\ntap 500 1379\nwait 900\nswipe 500 1379 500 1200 200\nwait 900\n')
    check('4 a landing at y 1379 is the app\'s', r.rc == 0 and r.app[:2] == ['down 500 1339', 'tap 500 1339 500 1339'] and r.app[-1] == 'tap 500 1339 500 1160', r)
    for line, rc in (('kb 1', 13), ('kb 1\nkb 0', 13),  # kb 1: y 1440 is below the keys, the usual rule
                      ('homeswipe 0', 0), ('homeswipe 0\nhomeswipe 1', 13)):
        r = Run('wait 1000\n%s\nwait 100\nswipe 500 1440 500 1300 200\nwait 900\n' % line)
        check('8 %s: the swipe up %s' % (line.replace('\n', ', '), 'goes Home' if rc else 'is the app\'s'), r.rc == rc and (rc == 13 or r.app == ['down 500 1400', 'tap 500 1400 500 1260']), r)
    r = Run('wait 1000\nkb 1\ntap 80 20\nwait 900\n')
    check('8 with the keys open, a tap in the top rows still does not go Home (no bar)', r.rc == 0 and not r.app, r)
    r = Run('wait 1000\ndown 500 1440\nwait 60\npower\nwait 61000\nmove 500 1300\nwait 100\nup\nwait 900\n', args=['moves'])
    check('4 a sleep\'s quiet read drops the held finger', r.rc == 0 and r.app == ['power'], r)


def glance():  # ---- section 6
    r = Run('wait 1000\nswipe 300 20 300 119 200\nwait 900\nswipe 300 20 300 120 200\nwait 900\ntap 500 800\nwait 900\n', dir=GLANCE)
    check('6 the sheet opens at 100 px, not at 99 (A2, full 0), and any landing closes it', r.refresh[2:] == [GOPEN, GSHUT] and not r.app and r.log('glance opens: 400 rows') == 1, r)
    d1, d2, d3 = (os.path.join(TMP, 'gl%d.pgm' % i) for i in (1, 2, 3))
    r = Run('wait 1000\ndump %s\nwait 10\nswipe 300 20 300 160 200\nwait 900\ndump %s\nwait 10\ntap 300 20\nwait 900\ndump %s\nwait 10\n' % (d1, d2, d3), dir=GLANCE)
    a, b, c = pgm(d1), pgm(d2), pgm(d3)
    want = [0 if GL[y * 134 + x // 8] & (0x80 >> (x & 7)) else 15 for y in range(400) for x in range(W)]
    check('6 the sheet is the picture, dot for dot, on rows 40..439; the rest stays', b[40 * W:440 * W] == want and b[:40 * W] == a[:40 * W] and b[440 * W:] == a[440 * W:], r)
    check('6 after closing, the page is back dot for dot', a == c, r)
    r = Run('wait 1000\nswipe 300 20 300 160 200\nwait 1200\ntap 500 800\nwait 900\n', args=['ticker'], dir=GLANCE)
    after = [l for l in r.out[r.out.index(GOPEN) + 1:] if not l.startswith('finish ')]  # with SIM_TEMP the sheet's own dots get their last pushes
    check('6 the app drew meanwhile: nothing is sent, and the close refreshes 40..1447', after[0] == 'touchfile 300 160' and after[1] == 'refresh top=40 bottom=1447 left=0 right=1071 wf=GC16 full=1 wait=0', r)
    for name, dir in (('that cannot be read when the sheet opens', LOCKED), ('of a wrong size', BADSIZE), ('that is missing', PLAIN)):
        r = Run('wait 1000\nswipe 300 60 300 200 200\nwait 900\n', dir=dir)
        check('6 a picture %s: nothing opens, one log line' % name, len(r.refresh) == 2 + (dir != LOCKED) and r.log('glance: no picture') == 1 and (dir != LOCKED) == bool(r.app), r)
    r = Run('wait 1000\ntap 300 20\nwait 900\ntap 300 60\nwait 900\nswipe 300 60 300 159 200\nwait 900\nswipe 300 120 300 400 200\nwait 900\n')
    check('6 short touches and landings below the band log nothing', r.log('glance: no picture') == 0, r)
    r = Run('wait 1000\nswipe 300 20 300 119 200\nwait 900\nswipe 300 20 300 120 200\nwait 900\n')
    check('6 a pull on the bar without a picture: swallowed, one line at 100 px', r.log('glance: no picture') == 1 and not r.app, r)


def shot_shared():  # a screenshot also goes to the queue for the Mac, at once, and the swipe answer is not held up
    import socket, threading
    root = tempfile.mkdtemp(prefix='share-shot-', dir=TMP)  # under TMP, allowed as INK_SESSION_DIR for the stand-in
    q = os.path.join(root, 'q')
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(4); told = []
    def serve():
        while True:
            try: c, _ = srv.accept()
            except OSError: return
            told.append(c.recv(8)); c.sendall(b'ok\n'); c.close()
    threading.Thread(target=serve, daemon=True).start()
    env = {'SHARE_DIR': q, 'SHARE_ROOT': root + '/', 'SHARE_PORT': str(srv.getsockname()[1]), 'INK_SESSION_DIR': root}
    r = Run('wait 1000\ntap 500 900\nwait 900\nswipe 900 60 900 260 200\nwait 900\ntap 800 300\nwait 3000\n', shots=root + '/shots', env=env)
    items = sorted(os.listdir(q)) if os.path.isdir(q) else []
    pics = os.listdir(r.shots) if os.path.isdir(r.shots) else []
    body = open(os.path.join(q, items[0]), errors='replace').read() if items else ''
    check('7 a screenshot is queued for the Mac as a picture item, once', len(items) == 1 and len(pics) == 1 and body.startswith('kind file\napp Screenshot\n') and ('path ' + r.shots + '/' + pics[0]) in body, (items, pics, body[:200]))
    check('7 the Mac is told once', told == [b'go\n'], told)
    r = Run('wait 1000\ntap 500 900\nwait 900\nswipe 900 60 900 260 200\nwait 900\ntap 800 300\nwait 3000\n', shots=root + '/shots2', env={**env, 'SHARE_PORT': '1'})
    check('7 with the Mac away the picture still waits in the queue and the shot is written', len(os.listdir(q)) == 2 and len(os.listdir(r.shots)) == 1, os.listdir(q))
    srv.close(); shutil.rmtree(root, ignore_errors=True)


def shots():  # ---- section 7, apps
    d = os.path.join(TMP, 'b.pgm')
    r = Run('wait 1000\ntap 500 900\nwait 900\ndump %s\nwait 10\nswipe 900 60 900 260 200\nwait 900\ntap 800 300\nwait 3000\n' % d)
    line = [l for l in r.out if l.startswith('shot ')]
    f = line[0].split()[1] if line else ''
    i = r.out.index(line[0]) if line else 0
    check('7 the button: picture, then the panel\'s closing refresh, and nothing more (no bar note)', len(line) == 1 and r.out[i + 1] == SHUT and BARLINE not in r.out and line[0].endswith(' 1072 1448'), r)
    check('7 no bar note refresh comes in the app', r.refresh[-1:] == [SHUT] and BARLINE not in r.refresh, r)
    check('7 the file is named after the local time', re.fullmatch(r'2026-12-18_1542\d\d\.png', os.path.basename(f)), f)
    check('7 the picture is the page (rows 0..39 blank), without the panel', f and png(f) == (W, H, pgm(d)), f)
    check('7 no hidden file is left', os.listdir(r.shots) == [os.path.basename(f)], os.listdir(r.shots))
    d1, d2 = os.path.join(TMP, 'n1.pgm'), os.path.join(TMP, 'n2.pgm')
    r = Run(OPEN + 'tap 800 300\nwait 500\ndump %s\nwait 2500\ndump %s\nwait 10\n' % (d1, d2))
    a, b = pgm(d1), pgm(d2)
    check('7 no note in rows 0..39 (all blank) and the whole screen stays as it was', a == b and a[:40 * W] == [15] * (40 * W), [i for i in range(W * H) if a[i] != b[i]][:8])
    r = Run(OPEN + 'tap 600 430\nwait 300\ntap 800 300\nwait 900\n')
    check('7 while "Sure?" is armed the button only disarms', not [l for l in r.out if l.startswith('shot')] and SHUT not in r.out, r)
    blocked = os.path.join(TMP, 'file')
    open(blocked, 'w').close()
    r = Run(OPEN + 'tap 800 300\nwait 3000\n', shots=blocked + '/x')
    check('7 a folder that cannot be made: "shot failed", the panel closes, and no bar note comes', 'shot failed' in r.out and r.refresh[-1:] == [SHUT] and BARLINE not in r.refresh, r)

    r = Run('wait 1000\n' + fingers(THREE) + 'wait 3000\n', args=['moves'])
    check('7 three fingers: the app sees neither finger (no down, no cancel)', r.app == [], r.app)
    s = [i for i, l in enumerate(r.out) if l.startswith('shot ')]
    check('7 one picture and no bar note refresh', len(s) == 1 and BARLINE not in r.refresh and len(r.refresh) == 2, r)
    r = Run('wait 1000\n' + fingers(THREE, dy=59) + 'wait 900\n', args=['moves'])
    check('7 59 px is not enough: no picture and the app sees neither finger', not r.log('shot') and r.app == [], r)
    r = Run('wait 1000\n' + fingers(THREE[:1]) + 'wait 900\n')
    check('7 one finger takes no picture', not r.log('shot ') and r.app == ['down 300 560', 'tap 300 560 300 690'], r)
    for what, places in (('the Control Panel zone', [(900, 60), (600, 600), (700, 600)]), ('the bar', [(900, 10), (600, 600), (700, 600)]), ('Glance', [(300, 60), (500, 60), (700, 60)])):
        r = Run('wait 1000\n' + fingers(places) + 'wait 900\n', dir=GLANCE)
        check('7 a finger held at %s is dropped by the third one: a picture, no sheet' % what, r.log('shot ') == 1 and not r.app and GOPEN not in r.out and PANEL not in r.out, r)
    r = Run('wait 1000\n' + fingers([(80, 10), (500, 600), (700, 600)], dy=0) + 'wait 900\n')
    check('7 a finger in the top rows is no button though others rest on the glass', r.rc == 0 and not r.app, r)
    r = Run('wait 1000\ndown 500 1440\nwait 20\nslot 1\ndown 300 600\nwait 20\nslot 2\ndown 700 600\nwait 20\nslot 0\nmove 500 1300\nwait 20\nup\nwait 900\n')
    check('7 two fingers with one in the Home zone and others resting: no Go Home, the app sees neither', r.rc == 0 and not r.app, r)
    r = Run('wait 1000\n' + fingers(THREE, lift=False) + 'slot 0\nup\nwait 10\ndown 400 900\nwait 60\nup\nslot 1\nup\nslot 2\nup\nwait 900\nslot 0\ntap 400 800\nwait 900\n')
    check('7 nothing from the screenshot fingers reaches the app; after all lift a tap works', r.app == ['down 400 760', 'tap 400 760 400 760'], r.app)
    d = os.path.join(TMP, 'p.pgm')
    r = Run('wait 1000\ndump %s\nwait 10\n' % d + fingers(THREE) + 'wait 130\nslot 0\ntap 500 900\nwait 900\n')
    s = [l for l in r.out if l.startswith('shot ')]
    check('7 a landing before the 300 ms are over: the picture comes first and shows the old page', len(s) == 1 and r.out.index(s[0]) < r.out.index('app down 500 860') and png(s[0].split()[1])[2] == pgm(d), r)
    for what, dir, op in (('Glance', GLANCE, 'wait 1000\nswipe 300 20 300 160 200\nwait 900\n'), ('the panel', PLAIN, OPEN)):
        r = Run(op + fingers([(300, 700), (500, 700)]) + 'wait 900\n', dir=dir)
        check('7 no picture from two fingers that land on %s: the first one closes it' % what, not r.log('shot ') and not r.app, r)
    same = os.path.join(TMP, 'same')
    for i in range(3): r = Run(OPEN + 'tap 800 300\nwait 900\n', shots=same)
    names = sorted(os.listdir(same))
    base = names[0][:-4]
    check('7 the same second three times: name, _2, _3', names == [base + '.png', base + '_2.png', base + '_3.png'], names)
    r = Run('wait 1000\n' + fingers(THREE) + 'wait 1000\nslot 0\nswipe 900 60 900 260 200\nwait 300\ntap 800 300\nwait 3000\n')
    s = [l.split()[1] for l in r.out if l.startswith('shot ')]
    check('7 a second picture while the note shows does not have the note in it', len(s) == 2 and png(s[0])[2][:40 * W] == png(s[1])[2][:40 * W], s)


def sleep():  # ---- section 9
    r = Run('wait 1000\nswipe 300 20 300 160 200\nwait 900\npower\nwait 62000\ntap 500 700\nwait 900\n', dir=GLANCE)
    check('9 Glance is closed after a sleep: the next tap is the app\'s', r.app == ['power', 'down 500 660', 'tap 500 660 500 660'] and r.refresh.count(WHOLE) == 2, r)
    r = Run('wait 1000\n' + fingers(THREE) + 'power\nwait 70000\n')
    check('9 a pending picture is gone after a sleep', 'wake' in r.out and not r.log('shot '), r)
    r = Run(OPEN + 'tap 800 300\nwait 300\npower\nwait 70000\n')
    check('9 the note is gone after a sleep, without a refresh of its own', r.refresh[-2:] == [WHOLE, WHOLE], r)
    r = Run('wait 1000\nwake 100\ntap 500 5\nwait 10\npower\ntap 500 5\nwait 900\n')
    check('9 a remembered bar tap is gone after a sleep', r.refresh.count(WHOLE) == 2, r)
    # lost lifts: three fingers take a picture, then their lifts never come
    stuck = fingers(THREE, lift=False) + 'wait 500\n'
    tail = 'slot 0\ntap 400 800\nwait 900\n'
    want = ['down 400 760', 'tap 400 760 400 760']
    r = Run('wait 1000\n' + stuck + tail.replace('tap 400 800', 'down 400 800\nwait 60\nup') )
    check('9 (control) without the reset, fingers still down keep the touch blocked', r.app == [], r.app)
    r = Run('wait 1000\n' + stuck + 'lost\nwait 50\n' + tail)
    check('9 after SYN_DROPPED the lost lifts do not block the touch', r.app == want, r)
    r = Run('wait 1000\n' + stuck + 'power\nwait 62000\n' + tail)
    check('9 after a sleep the lost lifts do not block the touch', r.app == ['power'] + want, r)
    r = Run('wait 1000\nslot 1\ndown 300 600\nwait 50\nlost\nwait 50\n' + tail, args=['moves'])
    check('9 a lost lift in another slot: the app\'s finger is cancelled, the next tap works', r.app == ['down 300 560', 'tap -1000 -1000 -1000 -1000'] + want, r)
    r = Run('wait 1000\nslot 1\ndown 900 60\nwait 50\nlost\nwait 50\n' + tail)
    check('9 a lost lift of a held finger: no tap, no panel, the next tap works', r.app == want and PANEL not in r.out, r)


def term():  # ---- the Terminal with the present space.patch
    r = Run('out hello\nwait 3000\ntap 80 20\nwait 900\n', exe=TERM)
    check('T a tap in the top rows does not end the Terminal (no bar)', r.rc == 0 and not [l for l in r.out if l.startswith('exit')] and not [l for l in r.out if l.startswith('pty')], r)
    r = Run('wait 3000\nkeys\nwait 10\n', exe=TERM)
    keys = {l.split()[1]: list(map(int, l.split()[2:])) for l in r.out if l.startswith('key ') and len(l.split()) == 6}
    sp, q = keys['space'], keys['q']
    cx, cy = (sp[0] + sp[2]) // 2, (sp[1] + sp[3]) // 2
    r = Run('wait 3000\ntap %d %d\nwait 900\ntap %d %d\nwait 900\n' % (cx, cy, (q[0] + q[2]) // 2, (q[1] + q[3]) // 2), exe=TERM, env={'SIM_PTY': '1'})
    check('T the space bar and a letter still type (space bar rows %d..%d)' % (sp[1], sp[3]), [l for l in r.out if l.startswith('pty')] == ['pty 20', 'pty 71'], r)
    r = Run('wait 3000\ndown %d %d\nwait 50\nmove %d %d\nwait 100\nup\nwait 900\n' % (cx, cy, cx + 75, cy), exe=TERM, env={'SIM_PTY': '1'})
    check('T the space-bar slide still sends three cursor keys', ''.join(l[4:] for l in r.out if l.startswith('pty')) == '1b5b43' * 3, r)
    low = 1400 # in the bottom edge's 68 px: held back, unless the Terminal says that its keys are open
    r = Run('wait 3000\ntap %d %d\nwait 900\ndown %d %d\nwait 50\nmove %d %d\nwait 100\nup\nwait 900\n' % (cx, low, cx, low, cx + 75, low), exe=TERM, env={'SIM_PTY': '1'})
    check('T the lower part of the space bar types and slides too', ''.join(l[4:] for l in r.out if l.startswith('pty')) == '20' + '1b5b43' * 3 and r.rc == 0, r)
    r = Run('wait 3000\n' + fingers(THREE) + 'wait 3000\n', exe=TERM, env={'SIM_PTY': '1'})
    check('T three fingers on the text: a picture, nothing typed', r.log('shot ') == 1 and not [l for l in r.out if l.startswith('pty')] and r.rc == 0, r)
    r = Run('wait 3000\n' + fingers([((q[0] + q[2]) // 2, q[1] + 10), (500, 600), (700, 600)], dy=110) + 'wait 3000\n', exe=TERM, env={'SIM_PTY': '1'})
    check('T a first finger on a key types nothing when three take a picture', r.log('shot ') == 1 and not [l for l in r.out if l.startswith('pty')], r)


# ---- the Kindle's own code paths, and the two-finger build, as C harnesses on the Mac ----------------------------------
READER = r'''
/* Desk's device code (not its stand-in): input_next() reads 16-byte kernel records, here from a pipe. */
#define main desk_main
#include "desk.c"
#undef main
static int fds[2], bad;
static double T = 5000;
static void rec(int type, int code, int v) { struct record r = {(uint32_t)(T / 1000), (uint32_t)((long)T % 1000) * 1000, (uint16_t)type, (uint16_t)code, v}; if (write(fds[1], &r, 16) != 16) abort(); }
static void slot(int s) { rec(R_ABS, R_SLOT, s); }
static void at(int x, int y) { rec(R_ABS, R_X, x), rec(R_ABS, R_Y, y); }
static void id(int v) { rec(R_ABS, R_ID, v); }
static void syn(void) { rec(R_SYN, R_REPORT, 0); }
static void expect(const char *name, const char *want) {
    char got[2000] = "";
    report r;
    static const char *const word[] = {"", "down", "move", "up", "lost", "power"};
    while (input_next(&r)) snprintf(got + strlen(got), sizeof got - strlen(got), "%s%d %d,%d @%.0f; ", word[r.what], r.slot, r.x, r.y, r.when);
    if (strcmp(got, want)) bad++, printf("%s\n  want %s\n  got  %s\n", name, want, got);
}
int main(void) {
    if (pipe(fds) || fcntl(fds[0], F_SETFL, O_NONBLOCK)) return 9;
    logf_ = sh_log = stderr, touchfd = fds[0], touch_init(&panel, 0, W - 1, 0, H - 1), touch_set(&panel, 7, 8);
    id(1), syn();
    expect("a landing without a place uses the one handed over", "down0 7,8 @5000; ");
    at(100, 200), syn(), rec(R_ABS, R_Y, 210), id(-1), syn();
    expect("a place in the same report as the lift comes with the lift", "move0 100,200 @5000; up0 100,210 @5000; ");
    id(2), at(1, 2), slot(1), id(3), at(3, 4), slot(2), id(4), at(5, 6), syn();
    expect("three fingers landing in one report are three landings", "down0 1,2 @5000; down1 3,4 @5000; down2 5,6 @5000; ");
    slot(0), at(1, 102), slot(1), at(3, 104), T = 5040, syn(), slot(2), id(-1), T = 5050, syn();
    expect("two move in one report, then the third lifts", "move0 1,102 @5040; move1 3,104 @5040; up2 5,6 @5040; ");
    slot(1), id(9), at(30, 40), syn();
    expect("a new landing in a slot that never lifted: the lift comes first", "up1 3,104 @5050; down1 30,40 @5050; ");
    id(-1), id(10), id(-1), syn();
    expect("a finger that lands and lifts within one report", "up1 30,40 @5050; down1 30,40 @5050; up1 30,40 @5050; ");
    for (int i = 0; i < 70; i++) slot(0), at(1 + i, 103 + i), syn();
    report r; int n = 0, last = 0;
    while (input_next(&r)) n += r.what == MOVE, last = r.x;
    if (n != 70 || last != 70) bad++, printf("280 records in one go: %d moves, last x %d\n", n, last);
    rec(R_SYN, R_DROPPED, 0), rec(R_ABS, R_Y, 500), syn();
    expect("lost records", "lost0 70,172 @5050; ");
    touch_set(&panel, 11, 12);
    id(-1), syn(), id(11), syn();
    expect("after a loss: the place we saw ourselves wins, the missing one comes from the file", "down0 11,500 @5050; ");
    /* the whole chain: two fingers down, then 60 px lower */
    static uint8_t screen[1088 * H];
    fb = screen, pitch = 1088, shown = HOME, shown_at = -1e9;
    id(-1), syn(), slot(1), id(-1), syn(), input_drop();
    for (int i = 0; i < 2; i++) slot(i), id(20 + i), at(300 + 100 * i, 600), syn();
    for (int i = 0; i < 2; i++) slot(i), at(300 + 100 * i, i ? 659 : 700), syn();
    while (input_next(&r)) if (handle(&r)) bad++;
    if (sh_shot_due) bad++, printf("a picture although one finger is at 59 px\n");
    slot(1), at(400, 700), syn();
    while (input_next(&r)) if (handle(&r)) bad++;
    if (!sh_shot_due || !sh_fingers.done) bad++, printf("no picture at 100 px\n");
    for (int i = 0; i < 3; i++) slot(i), id(-1), syn();
    while (input_next(&r)) if (handle(&r)) bad++;
    if (sh_fingers.done || followed != -1) bad++, printf("the fingers are not over after their lifts\n");
    return bad;
}
'''


def harness():
    c, exe = os.path.join(TMP, 'reader.c'), os.path.join(TMP, 'reader')
    open(c, 'w').write(READER)
    shim = os.path.join(TMP, 'shim', 'linux')
    os.makedirs(shim, exist_ok=True)
    open(os.path.join(shim, 'wireless.h'), 'w').write('#ifndef SHIM_IW\n#define SHIM_IW\n#define SIOCGIWESSID 0x8B1B\nstruct iwreq { char ifr_name[16]; union { struct { char *pointer; unsigned short length; } essid; } u; };\n#endif\n')
    p = subprocess.run(['cc', '-g', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-Wno-unused-function', '-I' + DESK, '-I' + os.path.join(TMP, 'shim'), '-I' + os.path.join(SIM, 'shim'), '-o', exe, c], capture_output=True, text=True)
    r = subprocess.run([exe], capture_output=True, text=True) if p.returncode == 0 else p
    check('K Desk\'s device code reads the kernel\'s records in order', p.returncode == 0 and not p.stderr and r.returncode == 0, p.stderr + r.stdout + r.stderr)
    two = os.path.join(TMP, 'desk-two')
    subprocess.run(['cc', '-DDESK_SIM', '-DSH_SHOT_FINGERS=2', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-Werror', '-o', two, os.path.join(DESK, 'desk.c')], check=True)
    path = os.path.join(TMP, 'two.txt')
    open(path, 'w').write('clock 15:42\nafter 1000\nswipe 60 60 60 125 260\nswipe 120 60 120 125 260\nafter 4000\ntap 471 650\n')
    r = subprocess.run([two, PLAIN], capture_output=True, text=True, env={**os.environ, 'DESK_SIM_SCRIPT': path, 'INK_SHOT_DIR': os.path.join(TMP, 'two')})
    check('1 built for two fingers, two take a picture', r.returncode == 14 and r.stdout.count('] shot ') == 1, r.stdout + r.stderr)


# ---- Desk ------------------------------------------------------------------------------------------------------------
def D(script, **k): return Run('clock 15:42\nafter 1000\n' + script, exe=DSIM, **k)


NEWS, HOMEBTN, MORE = 'tap 268 346\nafter 1500\n', 'tap 82 660\n', 'tap 471 650\n'


def screens(r): return [(l.split()[1], l.split('picture=')[1].split(' dump=')[0]) for _, l in r.ds('screen ')]


def desk_home():
    A = 'home'
    r = D('tap 40 10\nafter 1500\ntap 40 10\nafter 1500\n' + MORE)
    check('5 Desk: a tap on InkOS on Home does nothing; Desk does not end with 13', screens(r) == [('GC16', A)] and r.rc == 14 and r.log('it is Home already') == 2, r)
    r = D('swipe 250 720 250 640 200\nafter 1500\n' + MORE)
    check('4 Desk: no Home zone on Home: a swipe up from the bottom edge does nothing', screens(r) == [('GC16', A)] and r.rc == 14 and not r.ds('start '), r)
    r = D('installed /root/apps/web\napp 0 10\ntap 134 350\nafter 1500\n' + MORE)
    check('5 Desk: a room tap while the house comes home opens its app at once', [l for _, l in r.ds('start ')] == ['start /root/apps/web'] and screens(r)[:2] == [('GC16', A), ('GC16', A)], r)
    r = D('installed /root/apps/books\napp 0 10\ndown 0 216 924\nafter 50\nup 0\nafter 1500\n' + MORE)
    check('4 Desk: a room tap acts at its lift', r.ds('start ') == [(1050, 'start /root/apps/books')], r)
    r = D('installed /root/apps/web\napp 0 4000\ntap 134 350\nafter 9000\n' + MORE)
    r2 = Run('clock 15:42\ninstalled /root/apps/web\napp 13 4000\nafter 1000\ntap 134 350\nafter 9000\n' + MORE, exe=DSIM)
    check('5 Desk: an app that ends with 13 brings Home, as any other', screens(r2) == [('GC16', A), ('GC16', A)] and r2.rc == 14 and screens(r) == screens(r2), r2)
    for code in (10, 11, 12):
        r = Run('clock 15:42\ninstalled /root/apps/web\napp %d 4000\nafter 1000\ntap 134 350\nafter 9000\n' % code, exe=DSIM)
        check('5 Desk: an app\'s %d is handed on' % code, r.rc == code, r)
    for have, want in (([], None), (['/usr/local/bin/term'], '/usr/local/bin/term'), (['/root/term-small/term', '/usr/local/bin/term'], '/root/term-small/term'),
                       (['/root/term-small/term', '/usr/local/bin/term', '/root/apps/term'], '/root/apps/term')):
        r = Run('clock 15:42\n' + ''.join('installed %s\n' % p for p in have) + 'after 1000\ntap 428 462\nafter 9000\n' + MORE, exe=DSIM)
        if want:
            check('D the Terminal room starts %s' % want, [l for _, l in r.ds('start ')] == ['start ' + want], r)
        else:
            check('D the Terminal room with no program at all: a log line, nothing else', not r.ds('start ') and r.log('no app for Terminal') == 1, r)
    r = Run('clock 15:42\ninstalled /root/apps/books\ninstalled /usr/local/bin/settings\nafter 1000\ntap 108 462\nafter 9000\ntap 388 588\nafter 9000\n' + MORE, exe=DSIM)
    check('D Books from /root/apps, Settings from its old place', [l for _, l in r.ds('start ')] == ['start /root/apps/books', 'start /usr/local/bin/settings'], r)


def desk_bar():
    r = D('tap 250 5\nafter 200\ntap 250 5\nafter 1500\n' + MORE)
    check('3 Desk: a double tap on the bar flashes the page', screens(r) == [('GC16', 'home')] * 2, r)
    r = D('tap 250 5\nafter 451\ntap 250 5\nafter 1500\n' + MORE)
    check('3 Desk: the second landing 401 ms after the first lift is too late', len(screens(r)) == 1, r)
    cycle = lambda: 'swipe 400 10 400 75 260\nafter 1000\ntap 268 300\nafter 1000\n'
    s = cycle() * 8 + 'tap 250 5\nafter 200\ntap 250 5\nafter 1000\n' + cycle() * 12 + MORE
    k = [w for w, _ in screens(D(s))]
    check('3 Desk: after the double tap the count to 12 starts again', [i for i, w in enumerate(k) if w == 'GC16'] == [0, 9, 21], k)


def desk_glance():
    dump = os.path.join(TMP, 'deskdump')
    r = D('after 11000\nswipe 100 10 100 70 240\nafter 1500\ntap 300 300\nafter 1500\n' + MORE, dir=GLANCE, env={'DESK_SIM_DUMP': dump})
    p = r.ds('part ')
    check('6 Desk: Glance opens at 100 px and closes with a page change', len(p) == 1 and p[0][0] == 12200 and 'rows=40-439 what=glance' in p[0][1] and screens(r) == [('GC16', 'home'), ('A2', 'home')], r)
    a, b, c = (open('%s/%04d.bit' % (dump, i), 'rb').read() for i in (1, 2, 3))
    check('6 Desk: the sheet is the picture, the rest stays, and the page comes back', b[40 * 134:440 * 134] == GL and b[:40 * 134] == a[:40 * 134] and b[440 * 134:] == a[440 * 134:] and c == a, r)
    r = D('swipe 100 10 100 70 240\nafter 1500\n' + MORE)
    check('6 Desk: without a picture nothing opens, one log line', not r.ds('part ') and r.log('glance: no picture') == 1, r)


def desk_shots():
    three = lambda x, y, dy=65: ''.join('swipe %d %d %d %d 260\n' % (x + 60 * i, y, x + 60 * i, y + dy) for i in range(3))
    dump = os.path.join(TMP, 'deskdump2')
    r = D('after 11000\n' + three(60, 60) + 'after 4000\n' + MORE, env={'DESK_SIM_DUMP': dump})
    s = r.ds('shot ')
    page = open(dump + '/0001.bit', 'rb').read()
    want = [0 if page[y * 134 + x // 8] & (0x80 >> (x & 7)) else 15 for y in range(H) for x in range(W)]
    check('7 Desk: three fingers on the picture: one file, 300 ms after 60 px, the page dot for dot', len(s) == 1 and 12420 <= s[0][0] <= 12440 and png(s[0][1].split()[1]) == (W, H, want), r)
    p = r.ds('part ')
    check('7 Desk: the note comes and goes: two bar refreshes about 2 s apart', [l.split()[2:4] for _, l in p] == [['rows=0-39', 'what=bar']] * 2 and 2000 <= p[1][0] - p[0][0] <= 2250, p)
    check('7 Desk: the three fingers are no taps', screens(r) == [('GC16', 'home')], r)
    r = D('swipe 60 60 60 125 260\nafter 10\nswipe 268 300 268 365 260\nafter 10\nswipe 268 480 268 545 260\nafter 4000\n' + MORE)
    check('7 Desk: only the first finger must land on a free place', len(r.ds('shot ')) == 1 and len(screens(r)) == 1, r)
    r = D('down 0 120 120\nafter 100\ndown 1 536 692\nafter 10\ndown 2 536 1040\nafter 50\nup 1\nup 2\nup 0\nafter 1500\n' + MORE)
    check('D a three-finger tap presses nothing', len(screens(r)) == 1, r)
    r = D('installed /root/apps/ai\napp 0 10\ndown 0 120 120\nafter 400\ntap 268 346\nafter 1500\nup 0\nafter 1500\n' + MORE)
    check('D a thumb resting on the glass does not block taps: they act at their lift', [l for _, l in r.ds('start ')] == ['start /root/apps/ai'] and r.ds('start ')[0][0] == 1450, r)
    r = D('swipe 400 10 400 75 260\nafter 1500\ntap 400 150\nafter 4000\n' + MORE)
    o = [l for _, l in r.desk]
    i = next((i for i, l in enumerate(o) if l.startswith('shot ')), 0)
    check('7 Desk: the button: picture, page, note', i and o[i + 1].startswith('screen A2') and 'what=bar' in o[i + 2], r)
    r = D('after 11000\nswipe 400 10 400 75 260\nafter 800\ntap 400 150\nafter 600\nswipe 400 10 400 75 260\nafter 800\ntap 268 300\nafter 1500\n' + MORE)
    check('7 Desk: a page change removes the note: no bar refresh of its own', len(r.ds('what=bar')) == 1 and screens(r)[-1] == ('A2', 'home'), r)
    stuck = ''.join('down %d %d 200\n' % (i, 200 + 100 * i) for i in range(3)) + 'after 50\n' + ''.join('move %d %d 320\n' % (i, 200 + 100 * i) for i in range(3)) + 'after 500\n'
    r = D('installed /root/apps/ai\napp 0 10\n' + stuck + 'down 3 536 692\nafter 50\nup 3\nafter 1500\npower\n')
    r2 = D('installed /root/apps/ai\napp 0 10\n' + stuck + 'lost\nafter 50\ndown 3 536 692\nafter 50\nup 3\nafter 1500\npower\n')
    check('9 Desk: after SYN_DROPPED the lost lifts do not block the touch (and they did before it)', not r.ds('start ') and [l for _, l in r2.ds('start ')] == ['start /root/apps/ai'], (r, r2))
    r = D('installed /root/apps/ai\napp 0 10\nwake 2000\nswipe 400 10 400 75 260\nafter 1500\ntap 200 215\nafter 5000\ntap 268 346\nafter 1500\npower\n')
    check('9 Desk: after the panel\'s Sleep, taps work', 'wake' in [l for _, l in r.desk] and [l for _, l in r.ds('start ')] == ['start /root/apps/ai'] and screens(r)[-1] == ('GC16', 'home'), r)

if __name__ == '__main__':
    jobs = [subprocess.Popen(['cc', '-DDESK_SIM', '-g', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-Werror', '-o', DSIM, os.path.join(DESK, 'desk.c')])]
    if '--no-build' not in sys.argv: jobs.append(subprocess.Popen(['./build.sh', 'sim'], cwd=APPS, stdout=subprocess.DEVNULL))
    if any(j.wait() for j in jobs): sys.exit('build failed')
    with cf.ThreadPoolExecutor(8) as pool:
        for f in [pool.submit(g) for g in (bar, home, glance, shots, shot_shared, sleep, term, harness, desk_home, desk_bar, desk_glance, desk_shots)]:
            try: f.result()
            except Exception as e: check('a group ran to its end', False, repr(e)); __import__('traceback').print_exc()
    bad = results.count(False)
    print('%d checks, %d failed (self-written)' % (len(results), bad))
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(bad > 0)
