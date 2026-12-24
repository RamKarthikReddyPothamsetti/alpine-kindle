"""The Terminal in the real Ink on a pretend screen (as Notes has it: ../../notes/test/ink.py), and somebody who speaks to the keeper alone."""
import array, mmap, os, shutil, signal, socket, struct, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../notes/test'))
import ink
from ink import W, H
ink.ROOT = os.path.abspath(ink.ROOT)
LEFT, TOP, CELL, LINE, KEYS, ALL = 12, 118, 13, 34, 21, 38          # as in terminal.h
PLUS, NAME, BACK = (1010, 54), (300, 54), (76, 54)
at = lambda col, row: (LEFT + col * CELL + 6, TOP + row * LINE + 17)

class Term(ink.Sim):
    def __init__(self, bin, dark=False, env={}):
        d = tempfile.mkdtemp(prefix='term'); self.home_dir = d + '/h'
        for f in ('words', 'h', 'h/hills'): os.mkdir(d + '/' + f)
        open(d + '/h/.profile', 'w').write("PS1='\\w # '\n")
        shutil.copy(ink.ROOT + '/apps/words/words.txt', d + '/words/')
        for f in ('terminal', 'shells', 'start', 'list'): os.symlink(bin + '/' + f, d + '/' + f)
        with open(d + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, d, b) for a, b in (('home', 'start'), ('terminal', 'terminal'), ('list', 'list'))))
        open(d + '/panel', 'w').close()
        super().__init__(bin, folder=d, dark=dark, env=dict(INK_SHELL_HOME=self.home_dir, **env))
    def open(self):
        self.tap(400, 740); end = time.time() + 20
        while (self.state()['front'] != 'terminal' or not self.keeper()) and time.time() < end: time.sleep(.05)
        return self.quiet()
    def quiet(self, seconds=.5): # the keeper speaks later than the app rests
        time.sleep(seconds); return self.rests()
    def line(self, words): self.typed(words); self.key(ink.ENTER)
    def typed(self, words):
        for i in range(0, len(words), 60): self.type(words[i:i + 60])
        time.sleep(.05)
    def file(self, name, seconds=8, size=1): # what a program in the shell wrote
        end = time.time() + seconds
        while time.time() < end:
            try:
                b = open(self.home_dir + '/' + name, 'rb').read()
                if len(b) >= size: return b.decode(errors='replace')
            except OSError: pass
            time.sleep(.05)
        return ''
    def keeper(self): return self.pid('shells')
    def under(self): # everything that runs below the keeper
        out = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True, text=True).stdout; below = {}
        for l in out.splitlines(): p, q = map(int, l.split()); below.setdefault(q, []).append(p)
        found, look = [], self.keeper()
        while look: q = below.get(look.pop(), []); found += q; look += q
        return found
    def pid(self, name='terminal'):
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
        return [int(l.split()[0]) for l in out.splitlines() if self.dir + '/' + name in l and l.split()[1].endswith('/' + name)]
    def end(self):
        mine = self.under(); code, err = 0, ''
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(10)
        except subprocess.TimeoutExpired: self.p.kill(); code = -99
        self.left = self.pid('terminal') # the keeper lives on: that is its purpose
        for p in self.keeper(): os.kill(p, signal.SIGTERM)
        for p in self.left + self.pid('start') + self.pid('list'): os.kill(p, signal.SIGKILL)
        time.sleep(.3)
        for p in mine:
            try: os.kill(p, signal.SIGKILL)
            except OSError: pass
        err = self.err(); shutil.rmtree(self.dir, ignore_errors=True); return code, err

CELLS = 109 * 8 # the bytes of a line: shells.h
class Keeper:
    """The keeper alone: what the app says, and what it reads."""
    HELLO, NEW, CLOSE, ROWS, TEXT, KEY, PASTE, WHEEL, NAME, LOOKED = range(1, 11)
    def __init__(self, bin):
        self.dir = tempfile.mkdtemp(prefix='shells'); self.home = self.dir + '/h'; os.mkdir(self.home); open(self.home + '/.profile', 'w').write("PS1='\\w # '\n"); self.path = self.dir + '/s'; self.memory = None
        self.log = open(self.dir + '/err', 'w'); self.code = subprocess.run([bin + '/shells', self.path], env=dict(os.environ, INK_SHELL_HOME=self.home), stdout=subprocess.DEVNULL, stderr=self.log, timeout=20).returncode
    def join(self, rows=21, cols=80): self.s = socket.socket(socket.AF_UNIX); self.s.connect(self.path); self.s.settimeout(8); self.buf = b''; self.say(self.HELLO, value=rows, more=cols)
    def say(self, what, id=0, value=0, text='', x=0, y=0, fd=None, more=0):
        t = text.encode() + b'\0' if text else b''; m = struct.pack('<HHiiiiiiii', 36 + len(t), what, id, 0, x, y, 0, 0, value, more) + t
        if fd is None: self.s.sendall(m)
        else: socket.send_fds(self.s, [m], [fd])
    def hear(self): # 64 with the memory, or 65
        while len(self.buf) < 4 or len(self.buf) < struct.unpack('<H', self.buf[:2])[0]:
            b, fds, _, _ = socket.recv_fds(self.s, 4096, 4)
            if not b: raise EOFError
            self.buf += b
            for f in fds: self.memory = mmap.mmap(f, 0, prot=mmap.PROT_READ); os.close(f)
        n, what = struct.unpack('<HH', self.buf[:4]); self.buf = self.buf[n:]; return what
    def shells(self):
        m = self.memory; many, *order = struct.unpack('<7i', m[:28]); size = (len(m) - 32) // 6; out = []
        for i in order[:many]:
            b = 32 + i * size; f = struct.unpack('<10i', m[b:b + 40]); first, hist = struct.unpack('<qq', m[b + 40:b + 56]); name = m[b + 56:b + 120].split(b'\0')[0].decode()
            lines = (size - 132) // CELLS
            def line(n, b=b, lines=lines): o = b + 132 + n % lines * CELLS; a = array.array('I', m[o:o + CELLS]); return ''.join(chr(c & 0x1FFFFF or 32) for c in a[::2]).rstrip()
            out.append(dict(id=f[0], rows=f[1], cols=f[9], alt=f[5], mouse=f[6], runs=f[8], first=first, hist=hist, name=name, line=line, text='\n'.join(line(hist + r) for r in range(f[1]))))
        return out
    def until(self, good, seconds=12):
        """Looks on, as the app does, until it is so."""
        end = time.time() + seconds
        while time.time() < end:
            if self.memory and good(self.shells()): return True
            try: self.s.settimeout(.3); what = self.hear()
            except TimeoutError: continue
            if what == 65: self.say(self.LOOKED)
        return False
    def pids(self):
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout; return [int(l.split()[0]) for l in out.splitlines() if 'shells ' + self.path in l]
    def end(self):
        for p in self.pids(): os.kill(p, signal.SIGKILL)
        self.log.close(); e = open(self.dir + '/err').read(); shutil.rmtree(self.dir, ignore_errors=True); return e
