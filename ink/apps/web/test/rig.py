"""One Ink on a pretend screen with Web in it, and at the other end of the real line a pretended half of the computer (`Half`), which speaks host/web/PROTOCOL.md. The pages are made up; nothing goes to the net."""
import os, shutil, signal, struct, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(HERE + '/../../../..'); sys.path[:0] = [HERE, HERE + '/../../notes/test', HERE + '/../../../line/test']
from ink import Sim, W, H, ENTER, DELETE
from computer import Computer, free_port
sys.set_int_max_str_digits(0) if hasattr(sys, 'set_int_max_str_digits') else None
ROW, KEYS, BAR, STORE = W // 8, 846, 104, 16384
files_open = open
HERE_, AWAY, AT, WANT, TOUCH, TAP, HOLD, HOLD_TO, HOLD_OFF, WORDS_, GO, DO, TYPE, KEY, REPLACE, MOVE, GRAB, LARGER, GOT = range(16, 35)
NAMES = 'here away at want touch tap hold hold_to hold_off words go do type key replace move grab larger got'.split()
PAGE, ROWS, LAYERS, MARKED, WORDS, FIELD, SAY, PRESSED, SAVED, _, GRABS, WHO, MOVED, LEAVE, LOADING, SHARED, _, SCREENS, READS = range(16, 35)
CAN_BACK, FORWARD, LOADS, BOOK, FLAT, ALONG = 1, 2, 4, 8, 16, 32

def pack(data):
    """PackBits by Apple's rules."""
    out, i, lit = bytearray(), 0, bytearray()
    def flush():
        for k in range(0, len(lit), 128): part = lit[k:k + 128]; out.append(len(part) - 1); out.extend(part)
        lit.clear()
    while i < len(data):
        j = i
        while j < len(data) and j - i < 128 and data[j] == data[i]: j += 1
        if j - i >= 3: flush(); out.append(257 - (j - i)); out.append(data[i]); i = j
        else: lit.append(data[i]); i += 1
    flush(); return bytes(out)

def line_of(number, r, wide=W, dark=0):
    """Row r of page `number`: grey words in lines, and beside each line its own number in thick bars, so that every row says where it is."""
    n, y = divmod(r, 48); size = (wide + 7) // 8
    if y >= 24 or n % 9 == 8: d = b'\0' * size
    else:
        code = b''.join(b'\xff' if n >> b & 1 else b'\x18' for b in range(12)); body = (b'\0' * 2 + (b'\xaa' if r & 1 else b'\x55') * (5 + (n * 7 + number) % 9)) * (size // 7 + 2)
        d = (b'\0' * 3 + code + b'\0' * 2 + bytes([number * 37 & 255]) * 2 + body)[:size - 4 - n % 5 * 6].ljust(size, b'\0')
    return bytes(255 - b for b in d) if dark else d

class Page:
    """rows of it; `new`: rows that look different from line_of(); number: what makes it another page."""
    def __init__(self, number, rows=6 * H, wide=W, **k): self.number, self.rows, self.wide, self.new, self.dark = number, rows, wide, {}, 0; self.moved = [(0, rows, 0)]; self.__dict__.update(k)
    def row(self, r):
        if r in self.new: return self.new[r]
        for a, n, to in self.moved: # what came in above has pushed them down
            if to <= r < to + n: return line_of(self.number, r - to + a, self.wide, self.dark) if r - to + a < self.rows else self.blank()
        return self.blank()
    def blank(self): return (b'\xff' if self.dark else b'\0') * ((self.wide + 7) // 8)
    def most(self): return max(0, self.rows - H)

class Layer:
    def __init__(self, number, kind, x, y, w, h, pattern=0xF0): self.number, self.kind, self.x, self.y, self.w, self.h, self.pattern = number, kind, x, y, w, h, pattern
    def rows(self): return [bytes([self.pattern]) * ((self.w + 7) // 8)] * self.h

class Half:
    """answer(half, name, values) -> True when a test has dealt with a message itself. deaf: it hears, and answers nothing. slow: seconds before each answer."""
    def __init__(self, page=None, answer=None, ahead=True, slow=0, address='https://www.example.com/page', connect=True):
        self.page, self.answer, self.ahead, self.slow, self.address = page or Page(1), answer, ahead, slow, address
        self.port, self.edition, self.number, self.has, self.place, self.said, self.open, self.under_way = free_port(), 7, 1000, {}, 0, [], False, {}
        self.layers, self.grabs, self.flags, self.field, self.written, self.back, self.forward, self.next, self.deaf, self.size, self.bytes, self.times, self.w, self.h, self.loses = [], [], BOOK, None, 0, [], [], 1, False, 200, 0, [], W, H, False
        self.lock, self.computer = threading.RLock(), None
        if connect: self.connect()
    def connect(self): self.computer = Computer(self.port); self.computer.line.got = self.hears; self.computer.line.event = self.happens
    def cut(self): c, self.computer = self.computer, None; c and c.end()
    stop = cut
    def happens(self, what, c, **more): self.computer and self.computer.told.append((what, c))
    # ---- what it says ----
    def say(self, type, data=b''):
        c = self.computer
        if c: self.bytes += len(data) + 5; c.line.say(5, type, data)
    def tell_page(self, place=0, along=True, aside=65535, flags=None, title=None, edition=None, address=None):
        f = (self.flags if flags is None else flags) | bool(self.back) * CAN_BACK | bool(self.forward) * FORWARD | along * ALONG
        a = self.address + (str(self.page.number) if self.address else '') if address is None else address
        self.say(PAGE, struct.pack('<IIiHHHH', self.edition if edition is None else edition, self.page.rows, place, self.page.wide, aside, self.size, f) + a.encode() + b'\0' + (title or 'Example page %d' % self.page.number).encode() + b'\0')
    def tell_layers(self, rows=True):
        self.say(LAYERS, bytes([len(self.layers)]) + b''.join(struct.pack('<BBHHHH', l.number, l.kind, l.x, l.y, l.w, l.h) for l in self.layers))
        for l in self.layers if rows else (): self.tell_rows(0, l.rows(), l.number)
    def tell_rows(self, first, rows, layer=0, edition=None):
        self.number += 1; d = pack(b''.join(rows)); self.under_way[self.number] = len(d)
        if self.loses: return self.number
        self.say(ROWS, struct.pack('<IIBIH', self.number, self.edition if edition is None else edition, layer, first, len(rows)) + d); return self.number
    def tell_grabs(self): self.say(GRABS, bytes([len(self.grabs)]) + b''.join(struct.pack('<HIHIB', *g) for g in self.grabs))
    def tell_field(self, tapped=0):
        f = self.field
        if not f: self.say(FIELD, struct.pack('<BBI', 0, 0, self.written)); return
        self.say(FIELD, struct.pack('<BBI', f['kind'], tapped, self.written) + struct.pack('<BHIHH', *f['cursor']) + struct.pack('<BHIHH', *f['box']) + f.get('before', '').encode() + b'\0' + f.get('after', '').encode() + b'\0')
    def tell_marked(self, *boxes, link='', in_field=0): self.say(MARKED, struct.pack('<BH', in_field, len(boxes)) + b''.join(struct.pack('<BHIHH', *b) for b in boxes) + link.encode() + b'\0')
    def tell_words(self, *t): self.say(WORDS, b''.join(x.encode() + b'\0' for x in t))
    def pressed(self, *box): self.say(PRESSED, struct.pack('<BHIHH', *box))
    def sentence(self, words, stands=0): self.say(SAY, bytes([stands]) + words.encode() + b'\0')
    def sends(self, first, to):
        """Those of these rows that he does not have."""
        r, to = max(0, first), min(to, self.page.rows); due = lambda r: self.has.get(r % STORE) != (r, self.page.row(r))
        while r < to:
            if not due(r): r += 1; continue
            n = 0
            while n < 64 and r + n < to and due(r + n): self.has[(r + n) % STORE] = r + n, self.page.row(r + n); n += 1
            self.tell_rows(r, [self.page.row(r + i) for i in range(n)]); r += n
    def rows_due(self, way=1):
        p, v = self.place, self.h; self.sends(p, p + v)
        if self.ahead:
            for a, b in ((p + v, p + 3 * v), (p - v, p)) if way >= 0 else ((p - 2 * v, p), (p + v, p + 2 * v)): self.sends(a, b)
    def all(self, place=0, along=True, tapped=0): self.tell_page(place, along); self.tell_layers(); self.tell_grabs(); self.tell_field(tapped); self.rows_due()
    def changes(self): self.rows_due() # the page looks different here and there
    def new(self, page=None, place=0, along=False):
        """Another page, or this one laid out anew."""
        with self.lock: self.page = page or self.page; self.edition += 1; self.has = {}; self.place = self.place + place if along else place; self.all(place, along)
    def inserts(self, at, n, by=None, edition=True):
        """n rows come in at row `at`, all below them only have another place."""
        with self.lock:
            p, old = self.page, self.edition; p.moved = [(a, min(m, max(0, at - to)), to) for a, m, to in p.moved] + [(a + max(0, at - to), m - max(0, at - to), max(to, at) + n) for a, m, to in p.moved]; p.moved = [q for q in p.moved if q[1] > 0]
            p.new = {r + n * (r >= at): d for r, d in p.new.items()}; p.rows += n; self.edition += 1
            has = sorted(self.has.values()); self.has = {(r + n * (r >= at)) % STORE: (r + n * (r >= at), d) for r, d in has}; self.say(MOVED, struct.pack('<IIH', old, self.edition, 2) + struct.pack('<IIIIII', 0, at, 0, at, 1 << 24, at + n))
            by = n * (at < self.place + 1) if by is None else by; self.place += by; self.tell_page(by); self.rows_due()
    def go(self, page): self.back.append((self.page, self.place)); self.forward = []; self.new(page)
    # ---- what it hears ----
    def hears(self, channel, type, m):
        if channel != 5 or type < 16: return
        name, t = NAMES[type - 16], m.decode(); n = {HERE_: 7, AT: 4, WANT: 3, TOUCH: 4, TAP: 4, HOLD: 4, HOLD_TO: 4, DO: 1, MOVE: 3, GRAB: 6, LARGER: 5, GOT: 1, TYPE: 1, KEY: 1, REPLACE: 2}.get(type, 0)
        v = t.split(' ', n) if n else [t]; v = [int(x) for x in v[:n]] + v[n:] if n else ([t] if t else [])
        self.said.append((name, *v)); self.times.append((time.time(), name, *v))
        if type == GOT: self.under_way.pop(v[0], None); return
        if self.deaf: return
        if self.slow: time.sleep(self.slow)
        with self.lock:
            if not (self.answer and self.answer(self, name, v)): self.usual(name, v)
    def usual(self, name, v):
        if name == 'here':
            if self.loses: self.loses, self.has = False, {} # a new beginning: what was not confirmed is lost
            shape = v[1], v[2], v[3], v[4]; self.open = True; other = shape != getattr(self, 'shape', shape); self.shape, self.size, self.w, self.h = shape, v[2], v[3], v[4]
            if self.page.dark != v[1]: self.page.dark = v[1]; other = True
            if self.page.wide < v[3] or other: self.page.wide = max(v[3], self.page.wide if v[3] == W else 0)
            if other: self.edition += 1
            if v[5] != self.edition: self.has = {}
            elif v[5]: self.place = v[6]
            self.all(self.place, False)
        elif name == 'at' and v[0] == self.edition: self.place = max(0, min(v[1], max(0, self.page.rows - 1))); self.rows_due(v[2] or 1)
        elif name == 'want' and self.loses: pass # as the real one: what is under way is not sent twice
        elif name == 'want' and v[0] == self.edition:
            for r in range(max(0, v[1]), min(v[2], self.page.rows)): self.has.pop(r % STORE, None)
            self.sends(v[1], v[2])
        elif name in ('tap', 'go'): self.next += 1; self.go(Page(self.next, dark=self.page.dark, wide=self.page.wide))
        elif name == 'do' and v[0] == 1:
            if self.back: self.forward.append((self.page, self.place)); page, place = self.back.pop(); self.new(page, place)
            else: self.say(LEAVE)
        elif name == 'do' and v[0] == 2 and self.forward: self.back.append((self.page, self.place)); page, place = self.forward.pop(); self.new(page, place)
        elif name == 'do' and v[0] == 3: self.new()
    def heard(self, *names): return [m for m in list(self.said) if m[0] in names] if names else [m for m in list(self.said) if m[0] not in ('here', 'at', 'want', 'got', 'touch')]

class Web(Sim):
    def __init__(self, bin, half=None, dark=False, saved=(), env={}, open=True):
        self.bin, self.dir, self.half = bin, os.path.realpath(tempfile.mkdtemp(prefix='web')), half; d = self.dir
        os.mkdir(d + '/words'); shutil.copy(ROOT + '/apps/words/words.txt', d + '/words/'); os.mkdir(d + '/docs')
        for a in ('web', 'start', 'list'): os.symlink(bin + '/' + a, d + '/' + a)
        with files_open(d + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, d, b) for a, b in (('home', 'start'), ('web', 'web'), ('books', 'list'))))
        files_open(d + '/panel', 'w').close()
        for n in saved: files_open(d + '/docs/' + n, 'w').close()
        with files_open(d + '/saved', 'w') as f: f.write(''.join(n + '\n' for n in saved))
        self.env = dict(os.environ, INK_LINE_PORT=str(half.port if half else free_port()), INK_WEB_DOCS=d + '/docs', INK_WEB_SAVED=d + '/saved', INK_WEB_LAST=d + '/last', INK_WORDS=d + '/words', INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'), **env)
        self.start(); half and half.computer and self.linked()
        if dark: self.dark()
        if open: self.open()
    def start(self, *again): self.p = subprocess.Popen([self.bin + '/sim', self.dir, *again], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=files_open(self.dir + '/err', 'a'), text=True, bufsize=1, env=self.env); self.rests()
    def linked(self): # the computer's end tries again and again
        end = time.time() + 10
        while not any(w == 'here' for w, _ in self.half.computer.told) and time.time() < end: time.sleep(.02)
    def open(self):
        self.tap(400, 620); end = time.time() + 12
        while self.state()['front'] != 'web' and time.time() < end: time.sleep(.05)
        return self.settled()
    def settled(self, still=.35, most=8):
        """What he sees has not changed for a while."""
        a, since, end = None, time.time(), time.time() + most
        while time.time() < end:
            self.rests(); b = self.page()
            if b != a: a, since = b, time.time()
            elif time.time() - since > still: break
            time.sleep(.04)
        return self.state()
    def swipe(self, x0, y0, x1, y1, ms=300, hold=0, steps=0, rest=.25): return super().swipe(x0, y0, x1, y1, ms, hold, steps or max(8, ms // 15), rest)
    def swift(self, x0, y0, x1, y1, ms=90): return super().swipe(x0, y0, x1, y1, ms, 0, max(6, ms // 12), 0)
    def bits(self, y0=0, y1=H, page=None):
        """What he sees as the computer packs it: one bit a dot, 1 is black."""
        p = (page or self.page())[y0 * W:y1 * W].translate(BITS); return int(p, 2).to_bytes(len(p) // 8, 'big') if p else b''
    def bar(self): self.tap(536, 30); return self.settled()
    def two(self, a, b, steps=12, ms=360):
        """Two fingers: a and b are ((x0, y0), (x1, y1))."""
        time.sleep(.2); self.say('down %d %d 0' % a[0]); self.say('down %d %d 1' % b[0]); time.sleep(.05)
        for i in range(1, steps + 1):
            time.sleep(ms / 1000 / steps)
            for slot, (p, q) in enumerate((a, b)): self.say('move %d %d %d' % (p[0] + (q[0] - p[0]) * i // steps, p[1] + (q[1] - p[1]) * i // steps, slot))
        self.say('up 0'); self.say('up 1'); return self.rests()
    def pid(self, name='web'): return super().pid(name)
    def end(self):
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); code = -99
        for a in ('web', 'start', 'list'):
            for p in self.pid(a): os.kill(p, signal.SIGKILL)
        e = self.err(); shutil.rmtree(self.dir, ignore_errors=True)
        if self.half: self.half.stop()
        return code, e
BITS = bytes(48 + (v < 128) for v in range(256))
