#!/usr/bin/env python3
"""Scrolling lists (list.h; SPEC.md section 0, no. 11) in Files and Notes. Self-written."""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
APPS = os.path.dirname(os.path.abspath(__file__)); SIM = os.environ.get('SIM_DIR') or os.path.join(APPS, 'out')
W, H, BAR = 1072, 1448, 40
ROW = 112            # Files' rows; checked against the picture below
n = bad = 0


def check(what, ok, got=''):
    global n, bad
    n += 1
    if not ok:
        bad += 1
        print('FAIL', what, str(got)[:300])


class Run:
    def __init__(self, app, files, *steps, env=None):
        self.d = tempfile.mkdtemp(prefix='list-'); self.dumps = {}; self.raw = {}
        for p, b in files.items():
            os.makedirs(os.path.dirname(self.d + p), exist_ok=True); open(self.d + p, 'w').write(b)
        s = []
        for l in '\n'.join(steps).split('\n'):
            if l.startswith('dump '):
                self.dumps[l[5:]] = f'{self.d}/{l[5:]}.pgm'; l = f'dump {self.dumps[l[5:]]}'
            s.append(l)
        r = subprocess.run([f'{SIM}/sim-{app}'], input='\n'.join(s) + '\n', capture_output=True, text=True, timeout=100,
                           env={**os.environ, 'SIM_ROOT': self.d, 'INK_SHELL_DIR': APPS + '/../desk/out', **(env or {})})
        self.out, self.err = r.stdout.split('\n')[:-1], r.stderr
        check(f'{app}: no complaint from the sanitizers', 'ERROR' not in r.stderr and 'runtime error' not in r.stderr, r.stderr[-300:])

    def pic(self, k):
        if k not in self.raw:
            self.raw[k] = open(self.dumps[k], 'rb').read()[-W * H:]
        return self.raw[k]

    def refreshes(self):
        return [(int(a), int(b), w) for a, b, w in re.findall(r'refresh top=(\d+) bottom=(\d+) left=0 right=1071 wf=(\w+)', '\n'.join(self.out))]


# The hand-drawn look puts squared paper on the list (apps/hand.h: a dot every 4 rows and 48 columns, a dotted line every
# 48 rows) and draws a row's line by hand with a wobble that depends on its place on the screen. The paper stays put and the
# line changes shape when the list scrolls; neither is list content, so both are left out of the comparison below.
_NONWHITE = re.compile(rb'[^\xff]')
_info = {}


def grid_at(x, y):
    ay = y - 40  # the app's area starts below the blank top rows (there is no bar in apps)
    return (ay >= 0 and ay % 4 == 0 and (x - 36) % 48 == 0) or (ay > 0 and ay % 48 == 0 and x % 4 == 0)


def picture(p):
    """Non-white dots of each row (real row y: {x: value}) and the rows in a hand-drawn separator line's band."""
    got = _info.get(id(p))
    if got is not None and got[0] is p:
        return got[1], got[2]
    sparse, bands = [], set()
    for y in range(H):
        row = p[y * W:(y + 1) * W]
        sparse.append({m.start(): row[m.start()] for m in _NONWHITE.finditer(row[:1050])})
    for y, d in enumerate(sparse):
        xs = sorted(d)
        if not xs or not any(not grid_at(x, y) for x in xs):
            continue  # an empty row or the paper's dotted line alone
        s = p0 = xs[0]
        long_line = False
        for x in xs[1:]:
            if x - p0 > 9:  # pen dots at most 2 px apart, a gap of 4 px or more splits the pen's stroke
                if p0 - s >= 241:
                    long_line = True
                    break
                s = x
            p0 = x
        if not long_line and p0 - s >= 241:
            long_line = True
        if long_line:
            bands.update(range(max(0, y - 6), min(H, y + 7)))
    _info[id(p)] = (p, sparse, bands)
    return sparse, bands


class rows:
    """Lines a..b - 1 of a picture, without the squares' paper and the hand-drawn separator lines. Equal: no content dot
    differs by more than 2 of 255 (the icons' edges are rounded)."""
    def __init__(self, p, a, b, x1=1050):
        self.p, self.a, self.b, self.x1 = p, a, b, x1

    def __eq__(self, o):
        if self.b - self.a != o.b - o.a:
            return False
        sa, ba = picture(self.p)
        sb, bb = picture(o.p)
        for k in range(self.b - self.a):
            ya, yb = self.a + k, o.a + k
            if ya in ba or yb in bb:
                continue
            da, db = sa[ya], sb[yb]
            for x in da.keys() | db.keys():
                if x >= self.x1 or grid_at(x, ya) or grid_at(x, yb):
                    continue
                if abs(da.get(x, 255) - db.get(x, 255)) > 2:
                    return False
        return True

    def __ne__(self, o):
        return not self == o


def drag(y0, y1, x=500, parts=4, ms=100, end=250, lift=True):
    s = [f'down {x} {y0}', 'wait 60']
    for i in range(1, parts + 1):
        s += [f'move {x} {y0 + (y1 - y0) * i // parts}', f'wait {ms}']
    return '\n'.join(s + [f'wait {end}'] + (['up', 'wait 500'] if lift else []))


DOCS = '\n'.join(['wait 100', 'tap 400 {}', 'wait 300'])
MANY = {f'/mnt/us/documents/f{i:02}.txt': f'content of file {i}\n' for i in range(40)}
FEW = {f'/mnt/us/documents/f{i:02}.txt': 'x\n' for i in range(5)}


def home_row():
    """Where "Documents" is on the first screen: the first place below the header whose tap opens another page."""
    for y in range(230, 420, 40):
        r = Run('files', MANY, 'wait 100', 'dump a', f'tap 400 {y}', 'wait 300', 'dump b')
        if sum(x != y_ for x, y_ in zip(r.pic('a')[::97], r.pic('b')[::97])) > 100:
            return y
    raise SystemExit('Documents not found')


def t_drag():
    for by in (30, 112, 333, 700):
        r = Run('files', MANY, GO, 'dump a', drag(1200, 1200 - by), 'dump b', drag(600, 600 + by), 'dump c')
        a, b, c = r.pic('a'), r.pic('b'), r.pic('c')
        check(f'{by} px up: what is shown moves by exactly that', rows(a, TOP + by, H) == rows(b, TOP, H - by), '')
        blank = all(v == 255 for y in range(BAR) for v in a[y * W:(y + 1) * W])
        check(f'{by} px up: the blank top rows (no bar) and the header stay',
              blank and all(v == 255 for y in range(BAR) for v in b[y * W:(y + 1) * W]) and
              a[BAR * W:TOP * W] == b[BAR * W:TOP * W])
        check(f'{by} px and back: as before', a == c)
        f = [x for x in r.refreshes() if x[0] == TOP]
        check(f'{by} px: fast refreshes while the finger moves, a clean one at each lift, all of the list only',
              f and all(x[1] == H - 1 for x in f) and f[-1][2] == 'GL16' and [x[2] for x in f].count('GL16') == 2 and 'A2' in [x[2] for x in f], f)
    r = Run('files', MANY, GO, 'dump a', drag(1200, 1180), 'dump b')
    check('20 px is no scroll', r.pic('a') == r.pic('b') or rows(r.pic('b'), TOP, TOP + 5) == rows(r.pic('a'), TOP, TOP + 5))


def t_follow():
    r = Run('files', MANY, GO, 'dump a', 'down 500 1200', 'wait 60', 'move 500 1100', 'wait 400', 'dump b', 'move 500 900', 'wait 400', 'dump c',
            'move 500 1000', 'wait 400', 'dump d', 'up', 'wait 300')
    a = r.pic('a')
    for k, by in (('b', 100), ('c', 300), ('d', 200)):
        check(f'the finger still down at {by} px: the list is there too', rows(a, TOP + by, H) == rows(r.pic(k), TOP, H - by))
    many = ['down 500 1250', 'wait 30'] + sum(([f'move 500 {1250 - 10 * i}', 'wait 10'] for i in range(1, 90)), []) + ['wait 300', 'dump e', 'up', 'wait 400']
    r = Run('files', MANY, GO, *many)
    f = [x for x in r.refreshes() if x[0] == TOP and x[2] == 'A2']
    check('89 moves in 0.9 s: at most one refresh in 200 ms, none left out at the end', 3 <= len(f) <= 7, len(f))
    check('... and it ends where the finger is', rows(a, TOP + 890, H) == rows(r.pic('e'), TOP, H - 890))


def t_ends():
    r = Run('files', MANY, GO, 'dump a', drag(600, 1200), 'dump b', *[drag(1300, 300)] * 6, 'dump c', drag(1300, 300), 'dump d')
    check('down at the top: nothing moves', r.pic('a') == r.pic('b'))
    check('up at the end: nothing moves', r.pic('c') == r.pic('d') and r.pic('c') != r.pic('a'))
    r = Run('files', MANY, GO, *[drag(1300, 300)] * 6, f'tap 400 {H - 24 - 60}', 'wait 600', 'dump t', 'swipe 60 700 500 700 200', 'wait 500', 'dump l')
    s = Run('files', {'/mnt/us/documents/f39.txt': MANY['/mnt/us/documents/f39.txt']}, GO, f'tap 400 {TOP + 60}', 'wait 600', 'dump t')
    check('the last row is whole at the end, and a tap on it opens the last file', r.pic('t') == s.pic('t'))
    check('back from the file: the list is where it was', rows(r.pic('l'), TOP, H) == rows(Run('files', MANY, GO, *[drag(1300, 300)] * 6, 'dump c').pic('c'), TOP, H))
    r = Run('files', FEW, GO, 'dump a', drag(1200, 700), 'dump b', drag(700, 1200), 'dump c')
    check('a short folder does not scroll', r.pic('a') == r.pic('b') == r.pic('c'))


def t_tap():
    one = lambda i: Run('files', {f'/mnt/us/documents/f{i:02}.txt': MANY[f'/mnt/us/documents/f{i:02}.txt']}, GO, f'tap 400 {TOP + 60}', 'wait 600', 'dump t').pic('t')
    for by, y in ((500, TOP + 5), (500, 1000), (50, TOP + 3), (777, H - 3)):
        i = (y - TOP + by) // ROW
        r = Run('files', MANY, GO, drag(1200, 1200 - by), f'tap 400 {y}', 'wait 600', 'dump t')
        check(f'scrolled {by} px, a tap at y {y} opens f{i:02}', r.pic('t') == one(i))
    r = Run('files', MANY, GO, 'dump a', drag(1200, 1199 - 24), 'wait 900', 'dump b', drag(700, 725), 'wait 900', 'dump c')
    check('a drag opens nothing and no menu', r.pic('a') == r.pic('c'))
    r = Run('files', MANY, GO, 'dump a', 'down 400 700', 'wait 300', 'move 400 600', 'wait 1200', 'dump b', 'move 400 700', 'wait 300', 'up', 'wait 500', 'dump c')
    check('a long drag is no long press', rows(r.pic('a'), TOP + 100, H) == rows(r.pic('b'), TOP, H - 100) and r.pic('a') == r.pic('c'))
    a = Run('files', MANY, GO, 'down 400 700', 'wait 1200', 'up', 'wait 300', 'dump m').pic('m')
    b = Run('files', MANY, GO, drag(1200, 1200 - ROW), 'down 400 700', 'wait 1200', 'up', 'wait 300', 'dump m').pic('m')
    check('a long press still opens the menu, also after a scroll', a != Run('files', MANY, GO, 'dump a').pic('a') and a != b)


def t_flick():
    flick = lambda px, ms, y=1200: f'down 500 {y}\n' + ''.join(f'wait {ms // 8}\nmove 500 {y - px * i // 8}\n' for i in range(1, 9)) + 'up'
    way = lambda a, b: next((k for k in range(0, 3400) if k < H - TOP - 100 and rows(a, TOP + k, TOP + k + 100) == rows(b, TOP, TOP + 100)), None)
    r = Run('files', MANY, GO, 'dump a', flick(100, 160), 'wait 2600', 'dump b')
    by = way(r.pic('a'), r.pic('b'))
    check('a flick of 100 px at 0.6 px/ms goes on by 270 px, slower and slower', by and 300 <= by <= 430, by)
    check('... in many small steps', len([x for x in r.refreshes() if x[2] == 'A2']) >= 6, r.refreshes())
    s = Run('files', MANY, GO, flick(100, 160), 'wait 250', 'dump a', 'wait 2500', 'dump b')
    check('... and it is still going after 250 ms', s.pic('a') != s.pic('b') and s.pic('b') == r.pic('b'))
    r = Run('files', MANY, GO, flick(300, 160), 'wait 300', 'down 400 800', 'wait 60', 'up', 'wait 400', 'dump a', 'wait 2500', 'dump b', 'tap 400 800', 'wait 900', 'dump c')
    check('a touch stops it at once and opens nothing; the next one opens', r.pic('a') == r.pic('b') != r.pic('c'))
    r = Run('files', MANY, GO, flick(300, 160), 'wait 200', 'down 400 800', 'wait 30', 'move 400 760', 'wait 30', 'move 400 700', 'wait 700', 'up', 'wait 1500', 'dump a', 'wait 900', 'dump b')
    check('a finger that stops it can go on dragging', r.pic('a') == r.pic('b'))
    r = Run('files', MANY, GO, *[flick(400, 120)] * 6, 'wait 3500', 'dump c', *[drag(1300, 300)] * 2, 'dump d')
    check('it comes to rest at the end', r.pic('c') == r.pic('d'))
    r = Run('files', MANY, GO, 'dump a', flick(200, 120), 'wait 200', flick(-400, 120, 500), 'wait 3500', 'dump b')
    check('and at the top', r.pic('a') == r.pic('b'))
    r = Run('files', MANY, GO, 'dump a', 'down 500 1200', 'wait 20', 'move 500 900', 'wait 600', 'up', 'wait 400', 'dump b')
    check('a finger that rests before it lifts: no more than its way', rows(r.pic('a'), TOP + 300, H) == rows(r.pic('b'), TOP, H - 300))


def t_others():
    r = Run('files', MANY, GO, drag(1200, 900), 'swipe 500 1440 500 1100 150', 'wait 300')
    check('a flick up from the bottom edge still goes Home', r.out[-1:] == ['exit 13'], r.out[-3:])
    r = Run('files', MANY, GO, drag(1200, 900), 'swipe 60 700 500 720 200', 'wait 500', 'dump h')
    check('a swipe to the right is still Back', rows(r.pic('h'), BAR, 1300) == rows(Run('files', MANY, 'wait 400', 'dump h').pic('h'), BAR, 1300))  # below: the free space of the Mac
    r = Run('files', MANY, GO, 'dump a', 'down 400 600', 'slot 1', 'down 700 600', 'wait 20', 'slot 0', 'move 400 690', 'slot 1', 'move 700 690', 'wait 500',
            'up', 'slot 0', 'up', 'wait 900', 'dump b', drag(1200, 1000), 'dump c')
    check('a two-finger screenshot does not scroll, and scrolling works after it', rows(r.pic('b'), TOP, H) == rows(r.pic('a'), TOP, H) and
          rows(r.pic('c'), TOP, H - 200) == rows(r.pic('a'), TOP + 200, H), [l for l in r.out if 'shot' in l])


def t_text():
    body = ''.join(f'line number {i}\n' for i in range(200))
    f = {'/mnt/us/documents/long.txt': body}
    op = f'{GO}\ntap 400 {TOP + 60}\nwait 600'
    r = Run('files', f, op, 'dump a', drag(1200, 900), 'dump b', 'tap 800 800', 'wait 400', 'dump c', 'tap 100 800', 'wait 400', 'dump d')
    t = next(y for y in range(BAR + 100, 400) if rows(r.pic('a'), y, y + 1) != rows(r.pic('b'), y, y + 1))
    a, b = r.pic('a'), r.pic('b')
    check('a text scrolls with the finger', any(rows(a, t + k, t + k + 600) == rows(b, t, t + 600) for k in range(295, 306)), t)
    check('a tap on the right goes on, one on the left goes back', r.pic('c') != b and r.pic('d') == b)


def t_notes():
    f = {f'/mnt/us/notes/n{i:02}.txt': f'Note {i}\nbody {i}\n' for i in range(25)}
    r = Run('notes', f, 'wait 200', 'dump a', drag(1200, 900), 'dump b', drag(700, 1000), 'dump c', *[drag(1300, 400)] * 6, 'dump e', 'tap 400 1390', 'wait 600', 'dump o')
    a, b = r.pic('a'), r.pic('b')
    top = min(x[0] for x in r.refreshes() if x[1] == H - 1 and x[2] in ('A2', 'GL16') and x[0] > BAR)
    check('Notes: the list moves by exactly what the finger does', rows(a, top + 300, H) == rows(b, top, H - 300) and a == r.pic('c'))
    check('Notes: the part above stays', a[:top * W] == b[:top * W])
    check('Notes: the last note is reached and opens', r.pic('e') != b and r.pic('o')[:top * W] != r.pic('e')[:top * W])
    r = Run('notes', f, 'wait 200', drag(1200, 900), 'dump b', 'tap 400 700', 'wait 700', 'swipe 60 400 500 400 200', 'wait 700', 'dump c')
    check('Notes: back from a note, the list is where it was', rows(r.pic('b'), 0, H) == rows(r.pic('c'), 0, H))


def main():
    global GO, TOP
    GO = DOCS.format(home_row())
    r = Run('files', MANY, GO, 'dump a', drag(1200, 1200 - 333), 'dump b')
    a, b = r.pic('a'), r.pic('b')
    TOP = [x[0] for x in r.refreshes() if x[2] == 'A2' and x[1] == H - 1][0]
    check('the list begins below the header', 150 < TOP < 260, TOP)
    with ThreadPoolExecutor(6) as ex:
        for f in [ex.submit(t) for t in (t_drag, t_follow, t_ends, t_tap, t_flick, t_others, t_text, t_notes)]:
            try:
                f.result()
            except Exception as e:
                check(f'a test ran to its end: {type(e).__name__} {e}', False)
    print(f'{n} checks, {bad} failed (self-written)')
    return bad > 0


sys.exit(main())
