"""Everything together on this machine, without a window: the real Ink on a pretend screen (core/sim.c), Video, the real line, and between them a way that can be slow, stand still or break;
   on the other end `line serve` and `film serve` as on his computer, with a silent mpv. Rig(BIN, FILMS folder)."""
import os, re, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); INK = os.path.join(HERE, '../../..'); HOST = os.path.join(INK, 'host/film')
sys.path[:0] = [os.path.join(HOST, 'test'), HOST]
FONTS = os.path.join(INK, '../third_party/inkwell-1.2.0/fonts'); W, H = 1072, 1448

def png(path, grey, w=W, h=H):
    raw = b''.join(b'\0' + grey[y * w:(y + 1) * w] for y in range(h))
    def chunk(n, d): return struct.pack('>I', len(d)) + n + d + struct.pack('>I', zlib.crc32(n + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

class Frames:
    """Where the line's frames end: length (2 bytes), channel, type, then so many bytes. A type above 127: its message goes on in the next frame."""
    def __init__(self): self.head, self.left = b'', 0
    def ends(self, d):
        at = 0
        while at < len(d):
            if len(self.head) < 4:
                n = min(4 - len(self.head), len(d) - at); self.head += d[at:at + n]; at += n
                if len(self.head) < 4: return
                self.left = self.head[0] + 256 * self.head[1]
            n = min(self.left, len(d) - at); self.left -= n; at += n
            if not self.left: channel, kind = self.head[2:]; self.head = b''; yield at, channel, kind

class Way:
    """The way between the two ends: `rate` bytes a second towards the Kindle (0: it stands), each piece up to `late` seconds later; `cut()`: broken; `cut_inside()`: broken when only a part of a picture has gone through."""
    def __init__(self, port):
        self.port, self.rate, self.open, self.pairs, self.bytes, self.inside, self.late = port, 0x7fffffff, True, [], 0, False, 0
        self.gate = socket.create_server(('127.0.0.1', 0)); self.at = self.gate.getsockname()[1]; threading.Thread(target=self.lets_in, daemon=True).start()
    def lets_in(self):
        while True:
            try: a = self.gate.accept()[0]
            except OSError: return
            if not self.open: a.close(); continue
            try: b = socket.create_connection(('127.0.0.1', self.port), 1)
            except OSError: a.close(); continue
            for s in (a, b): s.settimeout(None); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
            self.pairs.append((a, b))
            for x, y, down in ((a, b, True), (b, a, False)): threading.Thread(target=self.carries, args=(x, y, down), daemon=True).start()
    def carries(self, x, y, down):
        free, frames = 0, Frames()
        try:
            while True:
                d = x.recv(8192 if self.rate < 1e8 else 65536)
                if not d: break
                if down:
                    while self.rate < 1: time.sleep(.02)
                    if self.late: time.sleep(self.late)
                    self.bytes += len(d)
                    if self.rate < 1e8: free = max(free, time.monotonic()) + len(d) / self.rate; time.sleep(max(0, free - time.monotonic()))
                    for at, channel, kind in frames.ends(d):
                        if self.inside and channel == 6 and kind > 127: self.inside = False; y.sendall(d[:at]); self.cut(again=True); return
                y.sendall(d)
        except OSError: pass
        for s in (x, y):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    def cut(self, again=False):
        self.open = again
        for a, b in self.pairs:
            for s in (a, b):
                try: s.shutdown(socket.SHUT_RDWR)
                except OSError: pass
        self.pairs = []

class Rig:
    def __init__(self, bin, films=(), host=True, panel=True):
        self.bin, self.dir, self.p, self.line, self.film, self.failed, self.checks = bin, tempfile.mkdtemp(prefix='vid'), None, None, None, 0, 0; d = self.dir
        for n in ('cstate', 'fstate', 'from'): os.mkdir(d + '/' + n)
        for n in ('list', 'video', 'files'): os.symlink('%s/%s' % (bin, n), d + '/' + n)
        os.symlink(bin + '/list', d + '/home'); open(d + '/apps.txt', 'w').write(''.join('%s new %s/%s\n' % (n, d, n) for n in ('home', 'list', 'video', 'files')))
        if panel: open(d + '/panel', 'w').close()
        s = socket.socket(); s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]; s.close(); self.way = Way(self.port)
        self.env = {**os.environ, 'INK_FONTS': FONTS, 'INK_LINE_PORT': str(self.port), 'LINE_STATE': d + '/cstate', 'LINE_FILES': d + '/from', 'LINE_WAYS': 'tcp:127.0.0.1:%d' % self.way.at, 'FILM_STATE': d + '/fstate', 'FILM_SILENT': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
        for f in films: self.add(f)
        self.ink()
        if host: self.host()
    def add(self, f): return subprocess.run([HOST + '/film', 'add', f], env=self.env, check=True, stdout=subprocess.PIPE).stdout.decode()
    def ink(self): self.p = subprocess.Popen([self.bin + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=self.env)
    def host(self): self.serve_line(); self.serve_film()
    def serve_line(self): self.line = subprocess.Popen([sys.executable, INK + '/line/line.py', 'serve'], env=self.env, stdin=subprocess.DEVNULL, stdout=open(self.dir + '/line.log', 'a'), stderr=subprocess.STDOUT)
    def serve_film(self): self.film = subprocess.Popen([sys.executable, HOST + '/film.py', 'serve'], env=self.env, stdin=subprocess.DEVNULL, stdout=open(self.dir + '/film.log', 'a'), stderr=subprocess.STDOUT)

    def ok(self, good, what):
        self.checks += 1
        if not good: self.failed += 1; print('FAILED: ' + what, flush=True)
        return good
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self, word='state'):
        self.say(word); l = self.p.stdout.readline()
        if not l: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-3000:])
        return {k: int(v) if re.fullmatch(r'-?\d+', v) else v for k, v in (w.split('=', 1) for w in l.split() if '=' in w)}
    def movie(self): return self.state('film')
    def until(self, good, what, seconds=15, word='state'):
        end = time.monotonic() + seconds
        while True:
            s = self.state(word)
            if good(s): self.ok(True, what); return s
            if time.monotonic() > end: self.ok(False, '%s: %s' % (what, s)); return s
            time.sleep(.01)
    def plays(self, what='it plays', seconds=15): return self.until(lambda f: f['runs'] and f['shown'] > 8, what, seconds, 'film')
    def stands(self, what='it stands', seconds=5): return self.until(lambda f: not f['runs'], what, seconds, 'film')
    def tap(self, x, y, wait=.42): time.sleep(wait); self.say('down %d %d' % (x, y)); time.sleep(.06); self.say('up')
    def hold(self, x, y): time.sleep(.42); self.say('down %d %d' % (x, y)); time.sleep(.9); self.say('up'); time.sleep(.3)
    def swipe(self, x0, y0, x1, y1, ms=120):
        self.say('down %d %d' % (x0, y0))
        for i in range(1, 9): time.sleep(ms / 8000); self.say('move %d %d' % (x0 + (x1 - x0) * i // 8, y0 + (y1 - y0) * i // 8))
        self.say('up')
    def front(self, name): return self.until(lambda s: s['front'] == name and s['whole'] and not s['due'], name + ' is in front')
    def dump(self, what='page', path=None):
        f = self.dir + '/dump.pgm'; self.say('%s %s' % (what, f)); self.p.stdout.readline(); d = open(f, 'rb').read(); _, w, h, _ = d.split(b' ', 1)[0], *map(int, re.match(rb'P5 (\d+) (\d+) (255)', d).groups()); d = d[-w * h:]
        if path: png(path, d, w, h)
        return d
    def to_video(self): self.front('home'); time.sleep(.3); self.p.stdin.write('open video\n'); self.front('video')
    def log(self, n): return open('%s/%s' % (self.dir, n)).read()
    def end(self):
        if self.failed and self.film: print('\n'.join((self.log('film.log') + self.log('line.log')).split('\n')[-30:]))
        for p in (self.film, self.line):
            if p: p.terminate()
        try: self.say('end')
        except OSError: pass
        try: self.ok(self.p.wait(8) == 0, 'Ink ends well: ' + self.log('err')[-1500:])
        except subprocess.TimeoutExpired: self.p.kill(); self.ok(False, 'Ink does not end')
        for p in (self.film, self.line):
            try: p and p.wait(5)
            except subprocess.TimeoutExpired: p.kill()
        t = self.log('film.log') if self.film else ''
        self.ok('Traceback' not in t, 'the computer: ' + t[-2500:]); self.way.gate.close(); shutil.rmtree(self.dir, ignore_errors=True)
