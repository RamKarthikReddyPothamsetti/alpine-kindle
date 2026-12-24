"""Sketch as a whole: the real program in the real Ink, on a pretend screen (ink.py). Tests what he can rely on, not how it looks today.
   python3 test_sketch.py FOLDER_WITH_THE_PROGRAMS [only THIS]      ends with "N checks, M failed" """
import glob, hashlib, os, random, shutil, signal, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ink import *
BIN = os.path.abspath(sys.argv[1]); ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)
def same(got, want, what): ok(got == want, '%s: %r, not %r' % (what, got, want))
def until(good, what, seconds=4):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.03)
    ok(good(), what)
def over(s):
    code, err = s.end(); ok(code == 0 and 'ERROR' not in err and 'runtime error' not in err and 'AddressSanitizer' not in err, 'everything ends well: %s %s' % (code, err[-300:]))
def sha(path): return hashlib.sha256(open(path, 'rb').read()).hexdigest()
def canvas(page): return page[BAR * W:(BAR + CH) * W]
def line(x0, y0, x1, y1, n=30): return [(x0 + (x1 - x0) * i // n, y0 + (y1 - y0) * i // n) for i in range(n + 1)]
BASE = BASE_DARK = None
def blank_page(dark=False):
    """The page of a new drawing: tools and squares, no line."""
    s = Sim(BIN); s.open()
    if dark: s.dark()
    s.tap(*NEW); p = s.page(); s.end(); return p
def ink_near(page, x, y, r=6, dark=False):
    """Ink of the drawing within r dots of (x, y) of the page: dots that differ from the page of a new drawing."""
    base = BASE_DARK if dark else BASE
    return any((page[yy * W + xx] > base[yy * W + xx] + 60) if dark else (page[yy * W + xx] < base[yy * W + xx] - 60) for yy in range(y - r, y + r + 1) for xx in range(x - r, x + r + 1))
def width_at(dots, x, y0, y1): return sum((255 - dots[(y - BAR) * CW + x]) / 255 for y in range(y0, y1)) # y: of the page
def expected(dots, dark=False):
    """The canvas of a page that shows these dots: ink on the squares."""
    g = canvas(BASE_DARK if dark else BASE)
    return bytes(max(g[i], 255 - d) if dark else min(g[i], d) for i, d in enumerate(dots))
def saved(s, what='it is saved by itself', seconds=4):
    """The newest drawing file, once it is whole."""
    until(lambda: s.files() and read_ink(s.sk + '/' + s.files()[-1]), what, seconds)
    return read_ink(s.sk + '/' + s.files()[-1]) if s.files() else None
def kill(s):
    for p in s.pid(): os.kill(p, signal.SIGKILL)
    time.sleep(.4)
def blank(): return bytearray(b'\xff' * CW * CH)
def with_lines(rows, t=1700000000):
    d = blank()
    for y in rows:
        for x in range(100, 900): d[y * CW + x] = 0
    return bytes(d)
ROW = lambda i: 214 + 184 * i + 92     # the middle of a row of the list
HOLD_SHARE, HOLD_REMOVE, UNDO_REMOVE = (536, 488), (536, 580), (931, 244)
YES, NO = (425, 570), (648, 570)       # the question for the first row
MORE_CLEAR, MORE_SHARE, MORE_SQUARES = (858, 182), (858, 274), (858, 366)

def test_new():
    s = Sim(BIN); st = s.open(); same(st['front'], 'sketch', 'Sketch opens'); same(s.files(), [], 'no drawings yet'); a = s.page()
    s.tap(*NEW); b = s.page(); ok(b == BASE, 'a new drawing: the tools above, the squares below, nothing drawn'); same(s.files(), [], 'a drawing without a line is no file')
    s.back(); ok(s.page() == a, 'back leads to the list'); same(s.files(), [], 'and still no file'); s.back(); same(s.state()['front'], 'home', 'the next back leaves Sketch'); over(s)

def test_draw():
    s = Sim(BIN); s.open(); s.tap(*NEW); path = line(200, 400, 700, 700, 40); s.line(path); b = s.page()
    ok(b != BASE, 'a line is seen'); ok(all(ink_near(b, x, y) for x, y in path[::5]), 'along the whole way'); ok(ink_near(b, 200, 400, 4) and ink_near(b, 700, 700, 4), 'from where the finger landed to where it lifted')
    ok(not ink_near(b, 450, 400, 30) and not ink_near(b, 300, 600, 30), 'and nowhere else'); same(s.files(), [], 'it is not written the moment it is drawn'); d = saved(s)
    ok(d is not None, 'two seconds after the last line it is a file'); ok(canvas(b) == expected(d[2]), 'what he sees is what the file holds, dot for dot'); same([f for f in os.listdir(s.sk) if f[0] == '.'], [], 'and no hidden file stays')
    s.tap(300, 900); ok(ink_near(s.page(), 300, 900, 3), 'a tap leaves a dot'); s.tap(10, 1000); ok(not ink_near(s.page(), 10, 1000, 6), 'but not at the very edge, where a thumb rests')
    s.line(line(10, 900, 10, 1100, 10)); ok(not ink_near(s.page(), 10, 1000, 8), 'a line that begins there draws nothing'); a = s.page(); s.line(line(500, 60, 640, 60, 10)); ok(s.page() == a, 'and none that begins among the tools'); over(s)

def test_tools():
    s = Sim(BIN); s.open(); s.tap(*NEW); ys = {'fine': 300, 'pen': 400, 'marker': 520}
    for name, y in ys.items(): s.tap(*TOOLS[name]); s.line([(200 + 20 * i, y) for i in range(20)])
    b = s.page(); d = saved(s)[2]
    for (name, y), want in zip(ys.items(), (3, 7, 16)): got = width_at(d, 400, y - 20, y + 20); ok(abs(got - want) < 1.2, 'the %s is %d dots wide: %.2f' % (name, want, got))
    s.tap(*TOOLS['eraser']); s.line([(400, 380), (400, 450), (400, 520), (400, 590)]); c = s.page()
    ok(not ink_near(c, 400, 400, 2) and ink_near(c, 300, 400, 3) and ink_near(c, 500, 400, 3), 'the eraser makes the paper white where it goes, and only there')
    s.tap(*TOOLS['undo']); ok(canvas(s.page()) == canvas(b), 'Undo takes the last line back, dot for dot'); s.tap(*TOOLS['redo']); ok(s.page() == c, 'Redo does it again')
    for i in range(4): s.tap(*TOOLS['undo'])
    ok(canvas(s.page()) == canvas(BASE), 'four steps back and the page is as at the start'); a = s.page(); s.tap(*TOOLS['undo']); ok(s.page() == a, 'one step too many does nothing')
    for i in range(4): s.tap(*TOOLS['redo'])
    ok(s.page() == c, 'all of them again'); s.tap(*TOOLS['pen']); s.line(line(200, 800, 400, 820, 12)); ok(ink_near(s.page(), 300, 810, 5), 'a new line'); e = s.page(); s.tap(*TOOLS['redo']); ok(s.page() == e, 'ends what could be done again')
    s.tap(*TOOLS['more']); s.tap(*MORE_CLEAR); e = s.page(); ok(canvas(e) == canvas(BASE), 'Clear: all white')
    s.tap(*TOOLS['undo']); ok(ink_near(s.page(), 300, 400, 5) and ink_near(s.page(), 300, 810, 5), 'and one step back brings all of it'); over(s)

def test_cancel():
    s = Sim(BIN); s.open(); s.tap(*NEW); a = s.page(); time.sleep(.3)
    s.say('down 300 500 0')
    for i in range(1, 6): time.sleep(.012); s.say('move %d 500 0' % (300 + 12 * i))
    time.sleep(.02); s.say('down 600 800 1'); time.sleep(.3); s.say('up 1'); s.say('up 0'); s.rests()
    ok(s.page() == a, 'a second finger lands with the first: the line that was begun is no line'); s.tap(*TOOLS['undo']); ok(s.page() == a, 'and it was no step either')
    time.sleep(.3); s.say('down 300 700 0') # a thumb that lands later, while he draws, is nothing
    for i in range(1, 14): time.sleep(.012); s.say('move %d 700 0' % (300 + 12 * i))
    s.say('down 980 1200 1')
    for i in range(14, 24): time.sleep(.012); s.say('move %d 700 0' % (300 + 12 * i))
    s.say('up 1'); s.say('up 0'); s.rests(); ok(ink_near(s.page(), 400, 700, 4) and ink_near(s.page(), 570, 700, 4), 'but a thumb that lands later does not take the line away'); over(s)

def test_tap_moves():
    s = Sim(BIN); s.open(); s.tap(*NEW); s.swipe(*TOOLS['marker'], TOOLS['marker'][0] + 6, TOOLS['marker'][1] + 3, 60, steps=3); b = s.page()
    ok(b[:W * BAR] != BASE[:W * BAR], 'a finger that moves a little on a button taps it (the marker is chosen)'); s.line(line(200, 500, 500, 500, 12)); ok(width_at(saved(s)[2], 400, 470, 530) > 14, 'and it is the marker that draws')
    a = s.page(); s.tap(*TOOLS['more']); m = s.page(); s.swipe(858, 270, 878, 276, 50, steps=3); ok(s.page() != m and s.page() != a, 'in a menu, a finger that moves 20 dots takes the item (Share) all the same'); over(s)

def test_dark():
    s = Sim(BIN); s.open(); s.tap(*NEW); s.dark(); path = line(200, 500, 800, 650, 30); s.line(path); b = s.page(); d = saved(s)[2]
    ok(all(ink_near(b, x, y, 6, True) for x, y in path[::6]), 'dark: the line is there, white'); ok(canvas(b) == expected(d, True), 'on black; and the file is the same as in the light: dot for dot')
    ok(d[(575 - BAR) * CW + 500] < 128 or d[(574 - BAR) * CW + 500] < 128 or d[(576 - BAR) * CW + 500] < 128, 'black on white in the file')
    f = s.files()[-1]; h = sha(s.sk + '/' + f); s.dark(); l = s.page(); ok(all(ink_near(l, x, y) for x, y in path[::6]), 'back to light: black again'); ok(canvas(l) == expected(d), 'light, dot for dot')
    time.sleep(2.4); same(sha(s.sk + '/' + f), h, 'switching the look writes nothing'); s.dark(); ok(s.on_glass(), 'and the display has just what is on the page'); over(s)

def test_squares():
    s = Sim(BIN); s.open(); s.tap(*NEW); s.tap(*TOOLS['more']); s.tap(*MORE_SQUARES); b = canvas(s.page()); ok(b == b'\xff' * len(b), 'the squares can be switched off: plain white')
    s.line(line(200, 500, 500, 500, 10)); saved(s); s.home(); kill(s); s.open(); s.rests(); c = canvas(s.page()); ok(c.count(0) < 3000 and c != b'\xff' * len(c), 'a new start: still no squares, and his line is there'); over(s)

def test_place():
    s = Sim(BIN); s.open(); s.tap(*NEW); s.line(line(200, 500, 700, 800, 20)); a = s.page(); s.home(); s.open(); ok(s.page() == a, 'away and back: the same drawing, the same page')
    s.home(); kill(s); s.open(); ok(canvas(s.page()) == canvas(a), 'the app was ended meanwhile: it opens the same drawing'); s.back(); same(len(s.files()), 1, 'one file'); s.tap(400, ROW(0)); ok(canvas(s.page()) == canvas(a), 'and the list has it'); over(s)

def test_sleep():
    s = Sim(BIN); s.open(); s.tap(*NEW); s.line(line(200, 500, 700, 800, 20)); a = s.page(); s.say('power'); until(lambda: int(s.state()['sleeps']) == 1, 'the Kindle sleeps', 8)
    ok(s.files() and read_ink(s.sk + '/' + s.files()[0]) is not None, 'before it sleeps the line is in its file, not two seconds later'); time.sleep(2.2); s.rests(); ok(s.state()['front'] == 'sketch' and canvas(s.page()) == canvas(a), 'awake: the same drawing, the same page')
    s.line(line(200, 900, 700, 900, 20)); ok(ink_near(s.page(), 450, 900, 4) and ink_near(s.page(), 450, 650, 4), 'and he draws on'); over(s)

def test_list():
    s = Sim(BIN)
    for i in range(3): write_ink(s.sk + '/d%d.ink' % i, with_lines([300 + 100 * i]), 1700000000 + 100 * i)
    open(s.sk + '/broken.ink', 'wb').write(b'INKSKT1\nnot whole'); s.open(); a = s.page() # the broken one has the time of its file: it is the newest
    s.tap(400, ROW(0)); b = s.page(); ok(s.state()['front'] == 'sketch' and b[:W * 214] == a[:W * 214] and b != a, 'a file that is not whole is not opened: he stays, and is told')
    same(open(s.sk + '/broken.ink', 'rb').read(), b'INKSKT1\nnot whole', 'and it is never written over'); s.tap(400, ROW(1) + 58); pg = s.page()
    ok(pg != b and ink_near(pg, 500, 500 + BAR, 4) and not ink_near(pg, 500, 400 + BAR, 20), 'a row opens that drawing (the newest of the others: its line is at 500)'); s.back(); s.tap(400, ROW(3) + 58); ok(ink_near(s.page(), 500, 300 + BAR, 4), 'the oldest has its line at 300'); over(s)

def test_trash_share():
    s = Sim(BIN)
    for i in range(2): write_ink(s.sk + '/d%d.ink' % i, with_lines([300 + 200 * i]), 1700000000 + 1000 * i)
    s.open(); a = s.page(); s.hold(500, ROW(0)); b = s.page(); ok(b != a, 'held: a menu beside the row'); s.tap(*HOLD_REMOVE); q = s.page(); ok(q not in (a, b), 'Remove asks first'); same(len(s.files()), 2, 'nothing is gone yet')
    s.tap(*NO); ok(s.page() == a, 'Cancel: all is as before'); s.hold(500, ROW(0)); s.tap(*HOLD_REMOVE); s.tap(536, 1200); ok(s.page() == a, 'beside the question is no, too'); s.hold(500, ROW(0)); s.tap(*HOLD_REMOVE); s.back(); ok(s.page() == a and s.state()['front'] == 'sketch', 'Back is no, too'); same(len(s.files()), 2, 'both are still there')
    s.hold(500, ROW(0)); s.tap(*HOLD_REMOVE); s.dark(); s.dark(); ok(s.page() == a, 'the dark look and back: the question is gone'); s.tap(400, ROW(0)); ok(s.page() != a, 'and the list is awake'); s.back()
    s.hold(500, ROW(0)); s.tap(*HOLD_REMOVE); ok(s.page() == q, 'the same question again'); s.tap(*YES)
    same(s.files(), ['d0.ink'], 'Remove: the newer one is gone from the folder'); idx = open(s.trash + '/.index').read().rstrip('\n').split('\t'); ok(idx[2] == s.sk and idx[3] == 'd1.ink' and os.path.exists(s.trash + '/' + idx[0]), 'it lies in the trash of the whole Kindle, where Files can put it back: %r' % idx)
    kept = open(s.trash + '/' + idx[0], 'rb').read(); ok(s.page() != b, 'with a line and Undo'); s.tap(*UNDO_REMOVE); same(s.files(), ['d0.ink', 'd1.ink'], 'Undo puts it back'); same(open(s.sk + '/d1.ink', 'rb').read(), kept, 'as it was')
    s.hold(500, ROW(0)); s.tap(*HOLD_SHARE); shared = glob.glob(s.own + '/share/*.png'); same(len(shared), 1, 'Share makes a picture'); w, h, px = read_png(shared[0]); t, fl, dots = read_ink(s.sk + '/d1.ink')
    ok((w, h) == (CW, CH) and px == dots, 'a PNG of the drawing, dot for dot, black on white'); ok('sketch shares' in s.log() or 'sketch could not share' in s.log(), 'Ink was asked to send it')
    s.dark(); s.hold(500, ROW(0)); s.tap(*HOLD_SHARE); w, h, px2 = read_png(glob.glob(s.own + '/share/*.png')[0]); ok(px2 == dots, 'also in the dark look the picture is black on white'); over(s)

def test_import():
    s = Sim(BIN); sk = s.sk
    def art(h):
        d = bytearray(b'\xff' * CW * h)
        for y in range(200, min(h, 260)):
            for x in range(100, 900): d[y * CW + x] = 0
        for y in range(h): d[y * CW + 500] = 90
        return bytes(d)
    write_bmp(sk + '/canvas.bmp', art(1344)); write_bmp(sk + '/sketch-a.bmp', art(1298)); write_bmp(sk + '/sketch-b.bmp', art(1258)); write_bmp(sk + '/tall.bmp', art(1500)); write_bmp(sk + '/top.bmp', art(1344), up=False)
    write_bmp(sk + '/inv.bmp', bytes(255 - v for v in art(1344))); data = bytearray(open(sk + '/inv.bmp', 'rb').read()); data[54:54 + 1024] = b''.join(bytes([255 - i] * 3 + [0]) for i in range(256)); open(sk + '/inv.bmp', 'wb').write(data) # a palette that runs the other way
    open(sk + '/junk.bmp', 'wb').write(b'BM' + os.urandom(2000)); open(sk + '/small.bmp', 'wb').write(open(sk + '/canvas.bmp', 'rb').read()[:3000])
    for i, f in enumerate(sorted(glob.glob(sk + '/*.bmp'))): os.utime(f, (1700000000 + 100 * i, 1700000000 + 100 * i))
    before = {f: (sha(f), os.stat(f).st_mtime) for f in glob.glob(sk + '/*.bmp')}; s.open(); until(lambda: len(s.files()) == 6, 'the pictures of the old Sketch become drawings: %s' % s.files(), 12); s.rests()
    same({f: (sha(f), os.stat(f).st_mtime) for f in glob.glob(sk + '/*.bmp')}, before, 'and the pictures themselves are never changed')
    got = {f: read_ink(sk + '/' + f) for f in s.files()}; ok(all(got.values()) and all(g[1] == 1 for g in got.values()), 'all whole, and marked as copied from the old Sketch')
    want = sorted([art(1344)] * 3 + [art(1298) + b'\xff' * CW * 46, art(1258) + b'\xff' * CW * 86, art(1500)[:CW * 1344]]); ok(sorted(g[2] for g in got.values()) == want, 'top left to top left; a short picture is white below; a tall one is cut (and its file stays whole)')
    ok(all(g[0] in range(1700000000, 1700001000) for g in got.values()), 'each has the time of its picture')
    a = s.page(); ok(a[(214 + 30) * W:(214 + 150) * W] != b'\xff' * (120 * W), 'the list shows them with a small picture'); s.tap(400, ROW(1)); ok(canvas(s.page()) == expected(art(1500)[:CW * 1344]), 'newest first: the second newest is the tall picture, cut'); s.back()
    s.home(); kill(s); n = s.files(); s.open(); time.sleep(1.5); same(s.files(), n, 'a second start copies nothing again')
    s.hold(500, ROW(0)); s.tap(*HOLD_REMOVE); s.tap(*YES); gone = [f for f in n if f not in s.files()]; same(len(gone), 1, 'a copy can be removed'); s.home(); kill(s); s.open(); time.sleep(1.5); same(len(s.files()), 5, 'and it does not come back')
    write_bmp(sk + '/canvas.bmp', art(1298)); os.utime(sk + '/canvas.bmp', (1700009999, 1700009999)); s.home(); kill(s); s.open(); until(lambda: len(s.files()) == 6, 'a picture that the old Sketch changed later is copied again', 8); over(s)

def test_disk():
    """A drive with FAT, like the Kindle's, so full that nothing goes in any more."""
    d = tempfile.mkdtemp(prefix='full'); m = d + '/m'; os.mkdir(m)
    if subprocess.run(['hdiutil', 'create', '-size', '2m', '-fs', 'MS-DOS FAT12', '-layout', 'NONE', '-volname', 'SKETCH', '-ov', d + '/d.dmg'], capture_output=True).returncode or subprocess.run(['hdiutil', 'attach', '-nobrowse', '-mountpoint', m, d + '/d.dmg'], capture_output=True).returncode: ok(False, 'no small drive for the test'); return
    try:
        s = Sim(BIN, env={'INK_SKETCHES': m}); write_ink(m + '/mine.ink', blank()); old = sha(m + '/mine.ink'); s.open(); s.tap(400, ROW(0))
        def fill():
            for size in (65536, 4096, 512):
                try:
                    with open(m + '/fill%d' % size, 'wb', 0) as f:
                        while True: f.write(b'x' * size)
                except OSError: pass
        fill(); s.line(line(200, 500, 700, 800, 20)); spare = lambda: [f for f in glob.glob(s.own + '/spare/*.ink') if read_ink(f)]
        until(lambda: len(spare()) == 1, 'the drive is full: a copy on the system disk', 6); s.rests(); same(sha(m + '/mine.ink'), old, 'the old file is whole')
        ok(any(s.page()[y * W + x] < 100 for y in range(222, 262) for x in range(60, 700)) and s.page() != BASE, 'and he is told, beside the tools'); s.line(line(300, 900, 600, 900, 10)); until(lambda: spare() and read_ink(spare()[0])[2].count(0) > 3000, 'one copy, always the newest')
        s.back(); same(len(spare()), 1, 'he may leave: it waits')
        for f in glob.glob(m + '/fill*'): os.unlink(f)
        s.home(); kill(s); s.open(); until(lambda: not glob.glob(s.own + '/spare/*.ink'), 'there is room again: the copy becomes the drawing', 6); t = read_ink(m + '/mine.ink'); ok(t and t[2].count(0) > 3000, 'newer than the file it replaces'); over(s)
    finally: subprocess.run(['hdiutil', 'detach', '-force', m], capture_output=True); shutil.rmtree(d, ignore_errors=True)

def test_nowhere():
    s = Sim(BIN); os.symlink('/dev/null/x', s.own); s.open(); s.tap(*NEW); s.line(line(200, 500, 700, 800, 20)); os.chmod(s.sk, 0o555); time.sleep(2.6); s.back(); a = s.page()
    ok(s.state()['front'] == 'sketch' and ink_near(a, 450, 650, 8), 'neither the drive nor the system disk takes anything: he stays, and the line is there')
    os.chmod(s.sk, 0o755); time.sleep(.2); s.back(); until(lambda: s.files(), 'when it works again, he can leave, and the drawing is there', 6); ok(read_ink(s.sk + '/' + s.files()[0]) is not None, 'whole'); over(s)

def test_spare():
    """The drive takes nothing, he draws, the program ends, he comes back to the open drawing: his last lines are there, and nothing older is ever written over them."""
    s = Sim(BIN); write_ink(s.sk + '/mine.ink', with_lines([300])); s.open(); s.tap(400, ROW(0)); os.chmod(s.sk, 0o555); s.line(line(200, 604, 700, 604, 20)); spare = s.own + '/spare/mine.ink'
    until(lambda: os.path.exists(spare), 'nothing can be written there: a copy on the system disk', 6); s.home(); kill(s); s.open(); p = s.page(); ok(ink_near(p, 450, 604) and ink_near(p, 450, 404), 'he comes back: the last line is there, and the one before')
    s.line(line(200, 904, 700, 904, 20)); s.home(); kill(s); os.chmod(s.sk, 0o755); s.open(); p = s.page(); ok(all(ink_near(p, 450, y) for y in (404, 604, 904)), 'and again, now that the drive takes it')
    s.line(line(200, 1204, 700, 1204, 20)); s.back(); whole = lambda: [read_ink(s.sk + '/mine.ink')[2][(y - BAR) * CW + 450] < 60 for y in (404, 604, 904, 1204)]
    same(whole(), [True] * 4, 'back in the list: every line is in the file'); ok(not os.path.exists(spare), 'and the copy is gone'); s.home(); kill(s); s.open(); s.back(); same(whole(), [True] * 4, 'also after the next start'); over(s)

def test_kill():
    """kill -9 at any moment, with lines being drawn: what is older than two seconds is there, and the file is never half."""
    s = Sim(BIN); s.open()
    for turn in range(3):
        s.tap(*NEW); s.line(line(100 + 40 * turn, 400, 100 + 40 * turn, 700, 10)); time.sleep(2.4); mine = s.files()[-1]; first = read_ink(s.sk + '/' + mine)[2].count(0)
        end = time.time() + random.random() * 1.2
        while time.time() < end: s.line(line(300, 800 + int(random.random() * 100), 700, 800, 8), 6, False); time.sleep(.2)
        kill(s); good = [read_ink(s.sk + '/' + f) for f in s.files()]
        ok(all(good) and len(good) == turn + 1, 'killed: every file is whole (%d of %d)' % (len([g for g in good if g]), turn + 1)); ok(read_ink(s.sk + '/' + mine)[2].count(0) >= first > 0, 'and has what was older than two seconds'); s.open()
    over(s)

def held(x, y): return W - 1 - y, x    # where a place of the turned page lies on the glass
END = held(1172, 52)
def test_turned():
    """Rotate: the tools lie across the wide page, the drawing stays as it is: dot for dot, on its squares, and in its file."""
    s = Sim(BIN); s.open(); s.tap(*NEW); s.line(line(200, 400, 700, 1300)); d = saved(s)[2]; path = s.sk + '/' + s.files()[0]; h = sha(path); up = s.page(); LEFT, FAR = 192, 384 # the drawing begins there; its lower part lies so much higher
    def turn(): s.say('rotate'); s.rests()
    def file(): time.sleep(2.4); return read_ink(path)[2]
    def shows(dots, low, what, dark=False): p = s.page(); n = CH - FAR if low else W - BAR; ok(b''.join(p[y * H + LEFT:y * H + LEFT + CW] for y in range(BAR, BAR + n)) == expected(dots, dark)[FAR * low * CW:(FAR * low + n) * CW], what)
    def draws(low, what):
        way = line(500, 300, 1100, 800); s.line([held(*q) for q in way]); n = file(); ok(all(n[(y - BAR + FAR * low) * CW + x - LEFT] < 128 for x, y in way[::5]), what + ': the line is in the file where his finger was'); shows(n, low, what + ': and on the page')
    turn(); same(s.state()['turned'], '1', 'the drawing turns'); shows(d, 0, 'its upper part, dot for dot'); wide = s.page(); s.tap(*END); shows(d, 1, 'its lower part, down to the last row'); s.tap(*END); ok(s.page() == wide, 'and back')
    s.tap(*held(1356, 52)); ok(s.page() != wide, 'a menu'); turn(); ok(s.page() == up, 'turned back: the page as it was, without the menu'); time.sleep(2.4); same(sha(path), h, 'turning writes nothing'); turn()
    for x in (150, 1300): s.line([held(*q) for q in line(x, 300, x, 900)])
    ok(s.page() == wide, 'beside the drawing nothing is drawn'); draws(0, 'above'); s.tap(*END); draws(1, 'below'); d = file()
    turn(); ok(canvas(s.page()) == expected(d), 'upright again: all lines, dot for dot'); s.dark(); turn(); shows(d, 1, 'sideways in the dark look', True); turn(); s.dark(); turn(); s.swipe(*held(5, 500), *held(420, 500)); wide = s.page(); ok(sum(wide[y * H + x] < 128 for y in range(230, 380) for x in range(H - 220, H - 60)) > 600, 'the list is as wide as the page: the day stands at its right')
    s.tap(*held(NEW[0] + H - W, NEW[1])); shows(blank(), 0, 'and its button at the right opens a new drawing'); over(s)

def test_turned_undo():
    """What Undo takes away lies at the end of the drawing that he does not see: he is shown that end."""
    s = Sim(BIN); s.open(); s.tap(*NEW); s.line(line(300, 1300, 700, 1300)); s.say('rotate'); s.rests(); s.tap(*END); low = s.page(); s.tap(*END); s.tap(*held(*TOOLS['undo'])); p = s.page()
    row = lambda page, y: page[y * H + 192:y * H + 192 + CW]; ok(row(low, 916) != row(p, 916) == expected(blank())[1196 * CW:1197 * CW], 'the line is gone'); ok(row(p, 1067) == row(low, 1067), 'and he sees where it was'); over(s)

def test_soak():
    """Random lines, steps back and forward, tools and a Clear: the page is always what the file will say."""
    s = Sim(BIN); r = random.Random(11); s.open(); s.tap(*NEW)
    for turn in range(2):
        for i in range(7):
            k = r.randrange(10)
            if k < 5: s.tap(*TOOLS[r.choice(['fine', 'pen', 'marker', 'eraser'])]); s.line([(r.randrange(60, 1000), r.randrange(160, 1300)) for _ in range(r.randrange(2, 12))], 10, False)
            elif k < 7: s.tap(*TOOLS['undo'])
            elif k < 9: s.tap(*TOOLS['redo'])
            else: s.tap(*TOOLS['more']); s.tap(*MORE_CLEAR)
        s.rests(); p = s.page(); time.sleep(2.4); d = saved(s, 'saved'); ok(d and canvas(p) == expected(d[2]), 'soak %d: the page is what the file holds, dot for dot' % turn)
    over(s)

TESTS = [test_new, test_draw, test_tools, test_cancel, test_tap_moves, test_dark, test_squares, test_place, test_sleep, test_list, test_trash_share, test_import, test_disk, test_nowhere, test_spare, test_kill, test_turned, test_turned_undo, test_soak]
def bases():
    """The two pages of a new drawing take a while to make: when BASE_FOLDER is given, they are made once (`base`) and read by the others."""
    global BASE, BASE_DARK
    folder = os.environ.get('BASE_FOLDER')
    if folder and os.path.exists(folder + '/light'): BASE, BASE_DARK = open(folder + '/light', 'rb').read(), open(folder + '/dark', 'rb').read(); return
    BASE, BASE_DARK = blank_page(), blank_page(True)
    if folder: open(folder + '/light', 'wb').write(BASE), open(folder + '/dark', 'wb').write(BASE_DARK)
if __name__ == '__main__':
    bases()
    for t in TESTS:
        if ONLY == '' or t.__name__[5:] in ONLY.split(','):
            began = time.time()
            try: t()
            except Exception as e: ok(False, '%s raised %r' % (t.__name__, e))
            print('%s: %.1f s' % (t.__name__[5:], time.time() - began), file=sys.stderr)
    print('%d checks, %d failed' % (checks, failed)); sys.exit(failed != 0)
