"""One Ink on a pretend screen (core/sim.c) with Sketch in it, for the tests and the pictures. Drawings, trash and the rest lie in a temporary folder.
   Also: what a file of Sketch holds (read from outside, so the test does not trust the program's own reader), and a reader for PNG and BMP."""
import os, shutil, signal, struct, subprocess, tempfile, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '../../../..')
W, H, BAR, CW, CH = 1072, 1448, 104, 1072, 1344
BACK_BUTTON, NEW = (52, 52), (880, 119)
TOOLS = {'back': (52, 52), 'fine': (174, 52), 'pen': (262, 52), 'marker': (350, 52), 'eraser': (438, 52), 'undo': (600, 52), 'redo': (688, 52), 'more': (980, 52)}

def read_ink(path):
    """(time, flags, dots) of a drawing, or None if it is not whole. Dots: CW * CH bytes, 255 paper."""
    d = open(path, 'rb').read()
    if len(d) < 32 + 18000 + 4 or d[:8] != b'INKSKT1\n': return None
    w, h, t, _, flags, tw, th, n = struct.unpack('<HHIIIHHI', d[8:32])
    if (w, h, tw, th) != (CW, CH, 120, 150) or 32 + 18000 + n + 4 != len(d): return None
    h32 = 2166136261
    for b in d[:-4]: h32 = ((h32 ^ b) * 16777619) & 0xFFFFFFFF
    if h32 != struct.unpack('<I', d[-4:])[0]: return None
    out = bytearray()
    for i in range(32 + 18000, 32 + 18000 + n, 2): out += bytes([d[i]]) * d[i + 1]
    return (t, flags, bytes(out)) if len(out) == CW * CH else None

def write_ink(path, dots, t=1700000000, flags=0):
    """A file as Sketch writes it, made here: for tests that need one that was not written by the program."""
    out = bytearray(); i = 0
    while i < len(dots):
        j = i
        while j < len(dots) and dots[j] == dots[i] and j - i < 255: j += 1
        out += bytes([dots[i], j - i]); i = j
    head = b'INKSKT1\n' + struct.pack('<HHIIIHHI', CW, CH, t, 0, flags, 120, 150, len(out)) + bytes([255]) * 18000
    body = head + bytes(out); h32 = 2166136261
    for b in body: h32 = ((h32 ^ b) * 16777619) & 0xFFFFFFFF
    open(path, 'wb').write(body + struct.pack('<I', h32))

def write_bmp(path, dots, up=True):
    """An 8 bit BMP as the old Sketch writes it: rows from the bottom, a grey palette. dots: CW * h bytes."""
    h = len(dots) // CW; stride = (CW + 3) & ~3; pal = b''.join(bytes([i, i, i, 0]) for i in range(256)); img = bytearray()
    rows = [dots[y * CW:(y + 1) * CW] + bytes(stride - CW) for y in range(h)]
    for r in (reversed(rows) if up else rows): img += r
    hdr = 14 + 40 + 1024
    open(path, 'wb').write(b'BM' + struct.pack('<IHHI', hdr + len(img), 0, 0, hdr) + struct.pack('<IiiHHIIiiII', 40, CW, h if up else -h, 1, 8, 0, len(img), 11811, 11811, 256, 256) + pal + bytes(img))

def read_png(path):
    """(w, h, dots) of a grey PNG of any bit depth, scaled to 0..255 (the writer takes the fewest bits that hold the greys)."""
    d = open(path, 'rb').read(); assert d[:8] == b'\x89PNG\r\n\x1a\n'; i, idat, w, h, depth = 8, b'', 0, 0, 8
    while i < len(d):
        n, kind = struct.unpack('>I4s', d[i:i + 8]); body = d[i + 8:i + 8 + n]
        if kind == b'IHDR': w, h = struct.unpack('>II', body[:8]); depth = body[8]; assert body[9] == 0 and depth in (1, 2, 4, 8)
        if kind == b'IDAT': idat += body
        i += 12 + n
    raw = zlib.decompress(idat); size = (w * depth + 7) // 8; out = bytearray(); prev = bytearray(size)
    for y in range(h):
        f = raw[y * (size + 1)]; row = bytearray(raw[y * (size + 1) + 1:(y + 1) * (size + 1)])
        bpp = 1
        for x in range(size):
            a = row[x - bpp] if x >= bpp else 0; b = prev[x]; c = prev[x - bpp] if x >= bpp else 0
            if f == 1: row[x] = (row[x] + a) & 255
            elif f == 2: row[x] = (row[x] + b) & 255
            elif f == 3: row[x] = (row[x] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[x] = (row[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = row; top = (1 << depth) - 1
        out += bytes((row[x * depth // 8] >> (8 - depth - (x * depth) % 8) & top) * 255 // top for x in range(w))
    return w, h, bytes(out)

class Sim:
    def __init__(self, bin, drawings=None, dark=False, env={}, folder=None):
        self.bin, self.dir = bin, tempfile.mkdtemp(prefix='sketch')
        self.sk, self.trash, self.own = self.dir + '/sk', self.dir + '/trash', self.dir + '/own'
        os.makedirs(self.sk, exist_ok=True)
        for a, b in (('sketch', 'sketch'), ('home', 'home')): os.symlink(bin + '/' + b, self.dir + '/' + a)
        open(self.dir + '/apps.txt', 'w').write(''.join('%s new %s/%s\n' % (a, self.dir, a) for a in ('home', 'sketch')))
        open(self.dir + '/panel', 'w').close()
        self.env = dict(os.environ, INK_SKETCHES=self.sk, INK_TRASH=self.trash, INK_SKETCH_OWN=self.own, INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'))
        self.env.update(env)
        self.p = subprocess.Popen([bin + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=self.env)
        self.rests()
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + self.err())
        return dict(w.split('=', 1) for w in line.split())
    def err(self): return open(self.dir + '/err').read()[-3000:]
    def log(self): return open(self.dir + '/ink.log').read()
    def rests(self, seconds=12):
        end, last, since = time.time() + seconds, None, time.time()
        while time.time() < end:
            s = self.state(); key = (s['front'], s['shows'], s['top'], s['whole'])
            if key != last: last, since = key, time.time()
            if s['whole'] == '1' and s['due'] == '0' and s.get('rests', '1') == '1' and s['front'] != '-' and time.time() - since > .22: return s
            time.sleep(.01)
        return self.state()
    def tap(self, x, y): time.sleep(.21); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); return self.rests()
    def swipe(self, x0, y0, x1, y1, ms=120, hold=0, steps=8, rest=0):
        time.sleep(.2); self.say('down %d %d' % (x0, y0)); time.sleep(hold)
        for i in range(1, steps + 1): time.sleep(ms / 1000 / steps); self.say('move %d %d' % (x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps))
        time.sleep(rest); self.say('up'); return self.rests()
    def hold(self, x, y): return self.swipe(x, y, x, y, 1, .75, 1)
    def line(self, points, every=12, settle=True):
        """One finger over these places, one every `every` ms."""
        time.sleep(.2); x, y = points[0]; self.say('down %d %d' % (x, y))
        for x, y in points[1:]: time.sleep(every / 1000); self.say('move %d %d' % (x, y))
        time.sleep(every / 1000); self.say('up')
        return self.rests() if settle else None
    def back(self): return self.swipe(5, 700, 420, 700)
    def home(self): return self.swipe(536, 1440, 536, 1000, 60)
    def open(self):
        self.say('open sketch'); end = time.time() + 12
        while self.state()['front'] != 'sketch' and time.time() < end: time.sleep(.05)
        return self.rests()
    def dark(self): self.swipe(900, 30, 900, 400); self.tap(640, 372); return self.tap(1000, 700)
    def on_glass(self, seconds=5):
        """The display was given just what is on the page. It comes in the fast mode, and is finished when it has been still for 0.6 s."""
        end = time.time() + seconds
        while time.time() < end:
            if self.page('glass') == self.page(): return True
            time.sleep(.05)
        return False
    def page(self, what='page'):
        path = self.dir + '/dump.pgm'; self.say('%s %s' % (what, path)); self.p.stdout.readline(); return open(path, 'rb').read()[-W * H:]
    def picture(self, path, what='page'):
        raw = self.dir + '/show.pgm'; self.say('%s %s' % (what, raw)); self.p.stdout.readline(); subprocess.run(['sips', '-s', 'format', 'png', raw, '--out', path], stdout=subprocess.DEVNULL, check=True)
    def files(self): return sorted(f for f in os.listdir(self.sk) if f.endswith('.ink'))
    def pid(self, name='sketch'):
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
        return [int(l.split()[0]) for l in out.splitlines() if self.dir + '/' + name in l and l.split()[1].endswith('/' + name)]
    def end(self):
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); code = -99
        for a in ('sketch', 'home'):
            for p in self.pid(a): os.kill(p, signal.SIGKILL)
        e = self.err(); shutil.rmtree(self.dir, ignore_errors=True); return code, e
