"""One Ink on a pretend screen with Web in it, and a made-up computer that speaks companion/SPEC.md, section 2 (`Computer`). The pages are made up; nothing goes to the net."""
import os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(HERE + '/../../../..'); sys.path[:0] = [HERE, HERE + '/../../notes/test']
from ink import Sim, W, H, ENTER, DELETE
ROW = W // 8
files_open = open
WHITE = b'\0' * ROW
BITS = bytes(48 + (v < 128) for v in range(256))
sys.set_int_max_str_digits(0) if hasattr(sys, 'set_int_max_str_digits') else None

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

def line_of(number, r):
    """Row r of page `number`: grey words in lines, and beside each line its own number in thick bars, so that every row says where it is."""
    n, y = divmod(r, 48)
    if y >= 24 or n % 9 == 8: return WHITE
    code = b''.join(b'\xff' if n >> b & 1 else b'\x18' for b in range(12)); body = (b'\0' * 2 + (b'\xaa' if r & 1 else b'\x55') * (5 + (n * 7 + number) % 9)) * 12
    return (b'\0' * 3 + code + b'\0' * 2 + bytes([number * 37 & 255]) * 2 + body)[:ROW - 4 - n % 5 * 6].ljust(ROW, b'\0')

class Page:
    def __init__(self, number, rows=6 * H, top=0, bottom=0, scrolls=True): self.number, self.rows, self.top, self.bottom, self.scrolls, self.y, self.new = number, rows, top, bottom, scrolls, 0, {}
    def row(self, r): return self.new.get(r) or (line_of(self.number, r) if 0 <= r < self.rows else WHITE)
    def view(self): return b''.join(b'\xf0' * ROW if y < self.top else b'\x0f' * ROW if y >= H - self.bottom else self.row(self.y + y) for y in range(H))
    def most(self): return max(0, self.rows - H)

class Computer:
    """answer(c, line) -> True when a test has dealt with a line itself. ahead: rows are sent ahead while the page rests. slow: seconds until a picture is ready."""
    def __init__(self, answer=None, page=None, ahead=True, slow=0, start=False, port=0):
        self.answer, self.page, self.ahead, self.slow, self.said, self.conns, self.v, self.n = answer, page or Page(1), ahead, slow, [], 0, 1, 0
        self.start, self.next, self.state, self.sock, self.lock, self.back, self.forward, self.shown = start, 2, dict(loading=0, scale=100, zoom='2.0', canread=1, video=0), None, threading.RLock(), [], [], 0
        self.ear = socket.create_server(('127.0.0.1', port)); self.port = self.ear.getsockname()[1]; threading.Thread(target=self.listen, daemon=True).start()
    def listen(self):
        while True:
            try: s, _ = self.ear.accept()
            except OSError: return
            if self.sock: self.drop()
            self.sock = s; self.conns += 1; threading.Thread(target=self.talk, args=(s,), daemon=True).start()
    def talk(self, s):
        rest = b''
        while True:
            try: got = s.recv(65536)
            except OSError: got = b''
            if not got: return
            *lines, rest = (rest + got).split(b'\n')
            for l in lines:
                l = l.decode(); self.said.append(l)
                if not (self.answer and self.answer(self, l)): self.usual(l)
    def send(self, data):
        with self.lock:
            try: self.sock.sendall(data)
            except (OSError, AttributeError): pass
    def line(self, *l): self.send(''.join(x + '\n' for x in l).encode())
    def drop(self):
        try: self.sock.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.sock.close()
    def stop(self):
        self.ear.close()
        if self.sock: self.drop()
    def tell(self): self.line('state back=%d forward=%d reader=0 %s' % (bool(self.back), bool(self.forward), ' '.join('%s=%s' % i for i in self.state.items())), 'url ' + ('start.html' if self.start else 'https://www.example.com/page/%d?q=1' % self.page.number), 'title Example page %d' % self.page.number)
    def place(self): p = self.page; return b'place %d %d %d %d %d\n' % ((self.v, p.y, p.rows, p.top, p.bottom) if p.scrolls and self.state['scale'] == 100 else (self.v, p.y, 0, 0, 0))
    def frame(self, box=(0, 0, W, H), head=b'', data=None):
        x, y, w, h = box; view = self.page.view(); data = data or b''.join(view[r * ROW + x // 8:r * ROW + (x + w) // 8] for r in range(y, y + h)); small = pack(data); self.n += 1
        self.send(head + b'frame %d %d %d %d %d pb %d\n' % (self.n, x, y, w, h, len(small)) + small)
    def show(self, head=b''):
        if self.slow: time.sleep(self.slow)
        self.tell(); self.frame(head=self.place() + head)
        if self.ahead and self.page.scrolls and self.state['scale'] == 100: self.rows_ahead()
    def rows_ahead(self, order=((1, 1), (1, 2), (-1, 1), (1, 3))):
        p = self.page; s = H - p.top - p.bottom
        for way, k in order:
            a = p.y + p.top + k * s if way > 0 else p.y + p.top - k * s; self.strip(max(p.top, a), min(p.rows - p.bottom, a + s))
    def strip(self, a, b, v=None):
        if a >= b: return
        small = pack(b''.join(self.page.row(r) for r in range(a, b))); self.send(b'ahead %d %d\nframe 0 0 0 %d %d pb %d\n' % (v or self.v, a, W, b - a, len(small)) + small)
    def go(self, page): self.back.append(self.page); self.page, self.forward = page, []; self.start = False; self.v += 1; self.show()
    def usual(self, l):
        w, _, t = l.partition(' '); p = self.page
        if w == 'alpine': self.line('ok'); self.tell()
        elif w == 'shown': self.shown = int(t)
        elif w == 'look': self.show()
        elif w == 'scroll':
            v, y = map(int, t.split())
            if v == self.v: p.y = min(p.most(), y); self.show()
        elif w in ('tap', 'go'): self.next += 1; self.go(Page(self.next, p.rows, p.top, p.bottom))
        elif w == 'page': p.y = max(0, min(p.most(), p.y + (H - 80) * (1 if t.startswith('down') else -1))); self.show()
        elif w == 'back':
            if self.back: self.forward.append(p); self.page = self.back.pop(); self.v += 1; self.show()
            else: self.line('leave')
        elif w == 'forward' and self.forward: self.back.append(p); self.page = self.forward.pop(); self.v += 1; self.show()
    def lines(self, *words): return [l for l in self.said if l.split(' ')[0] in words] if words else [l for l in self.said if l.split(' ')[0] not in ('alpine', 'ahead', 'rows', 'look', 'shown', 'touch')]

class Web(Sim):
    def __init__(self, bin, computer=None, dark=False, saved=(), env={}, open=True, port=1):
        self.bin, self.dir, self.computer = bin, os.path.realpath(tempfile.mkdtemp(prefix='web')), computer; d = self.dir
        os.mkdir(d + '/words'); shutil.copy(ROOT + '/apps/words/words.txt', d + '/words/'); os.mkdir(d + '/docs')
        for a in ('web', 'start', 'list'): os.symlink(bin + '/' + a, d + '/' + a)
        with files_open(d + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, d, b) for a, b in (('home', 'start'), ('web', 'web'), ('books', 'list'))))
        files_open(d + '/panel', 'w').close()
        for n in saved: files_open(d + '/docs/' + n, 'w').close()
        with files_open(d + '/saved', 'w') as f: f.write(''.join(n + '\n' for n in saved))
        self.env = dict(os.environ, INK_WEB_PORT=str(computer.port if computer else port), INK_WEB_DOCS=d + '/docs', INK_WEB_SAVED=d + '/saved', INK_WEB_LAST=d + '/last', INK_WORDS=d + '/words', INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'), **env)
        self.start()
        if dark: self.dark()
        if open: self.open()
    def start(self, *again): self.p = subprocess.Popen([self.bin + '/sim', self.dir, *again], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=files_open(self.dir + '/err', 'a'), text=True, bufsize=1, env=self.env); self.rests()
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
        """What he sees as the computer packs it: one bit a dot, 1 is ink."""
        p = (page or self.page())[y0 * W:y1 * W].translate(BITS); return int(p, 2).to_bytes(len(p) // 8, 'big') if p else b''
    def shows(self, page, first, y0=0, y1=H, seen=None):
        """Does he see these rows of the page, from `first` at the top of the glass?"""
        seen = seen or self.page(); got = self.bits(y0, y1, seen); return [y for y in range(y0, y1) if got[(y - y0) * ROW:(y - y0) * ROW + 130] != page.row(first + y)[:130]] # beside that Ink draws its mark of how far he is
    def wrong(self, page):
        """Rows he sees now, while the page moves, that are not those of the page."""
        while 1:
            t = int(self.state()['top']); seen = self.page()
            if int(self.state()['top']) == t: return self.shows(page, t, seen=seen)
    def strange(self, page):
        """The same, but a row that is not here yet may be empty: the page goes with his finger and does not wait for the computer."""
        while 1:
            t = int(self.state()['top']); seen = self.page()
            if int(self.state()['top']) == t: return [y for y in self.shows(page, t, seen=seen) if any(self.bits(y, y + 1, seen)[:130])]
    def bar(self): self.tap(536, 30); return self.settled()
    def still(self):
        """What he sees, without Ink's mark at the right edge, which goes by itself."""
        p = bytearray(self.page())
        for y in range(H): p[y * W + 1040:y * W + W] = b'\xff' * 32
        return bytes(p)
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
        if self.computer: self.computer.stop()
        return code, e
