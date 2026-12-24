"""One Ink on a pretend screen (core/sim.c) with Notes in it, for the tests and the pictures. The notes are made up and lie in a temporary folder."""
import os, shutil, signal, subprocess, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); INK = os.path.join(HERE, '../../..'); ROOT = os.path.join(INK, '..')
W, H = 1072, 1448
ENTER, DELETE, SPACE = (910, 1266), (980, 1172), (490, 1266)

class Sim:
    def __init__(self, bin, notes=(), folder=None, dir=None, dark=False, env={}):
        self.bin, self.dir = bin, folder or tempfile.mkdtemp(prefix='notes')
        if not folder:
            os.mkdir(self.dir + '/words'); shutil.copy(ROOT + '/apps/words/words.txt', self.dir + '/words/')
            for a, b in (('notes', 'notes'), ('start', 'start'), ('list', 'list')): os.symlink(bin + '/' + b, self.dir + '/' + a)
            with open(self.dir + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, self.dir, b) for a, b in (('home', 'start'), ('notes', 'notes'), ('list', 'list'))))
            open(self.dir + '/panel', 'w').close()
        self.notes, self.trash, self.own = dir or self.dir + '/n', self.dir + '/trash', self.dir + '/own'
        os.makedirs(self.notes, exist_ok=True)
        for i, (name, text) in enumerate(notes): self.write(name, text, time.time() - 40 * i)
        e = dict(os.environ, INK_NOTES=self.notes, INK_TRASH=self.trash, INK_NOTES_OWN=self.own, INK_WORDS=self.dir + '/words', INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'), **env)
        self.p = subprocess.Popen([bin + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=e)
        self.rests(); self.tapped = 0
        if dark: self.dark()
    def write(self, name, text, when=None):
        with open(self.notes + '/' + name, 'wb') as f: f.write(text.encode() if isinstance(text, str) else text)
        if when: os.utime(self.notes + '/' + name, (when, when))
    def read(self, name=None):
        if name: return open(self.notes + '/' + name, 'rb').read().decode()
        return {f: open(self.notes + '/' + f, 'rb').read().decode() for f in os.listdir(self.notes) if f.endswith('.txt') and f[0] != '.'}
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + self.err())
        return dict(w.split('=', 1) for w in line.split())
    def err(self): return open(self.dir + '/err').read()[-3000:]
    def log(self): return open(self.dir + '/ink.log').read()
    def rests(self, seconds=12):
        """Until nothing changes any more: a page is there, and the display was given nothing new for a while."""
        end, last, since = time.time() + seconds, None, time.time()
        while time.time() < end:
            s = self.state(); key = (s['front'], s['shows'], s['top'], s['whole'])
            if key != last: last, since = key, time.time()
            if s['whole'] == '1' and s['due'] == '0' and s.get('rests', '1') == '1' and s['front'] != '-' and time.time() - since > .22: return s
            time.sleep(.01)
        return self.state()
    def tap(self, x, y): time.sleep(.21); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); return self.rests()
    def key(self, *k):
        for x, y in k: self.say('down %d %d' % (x, y)); time.sleep(.05); self.say('up'); time.sleep(.09)
    def type(self, words): self.say('text ' + words)
    def swipe(self, x0, y0, x1, y1, ms=120, hold=0, steps=8, rest=0):
        time.sleep(.2); self.say('down %d %d' % (x0, y0)); time.sleep(hold)
        for i in range(1, steps + 1): time.sleep(ms / 1000 / steps); self.say('move %d %d' % (x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps))
        time.sleep(rest); self.say('up'); return self.rests()
    def hold(self, x, y): return self.swipe(x, y, x, y, 1, .75, 1)
    def back(self): return self.swipe(5, 700, 420, 700)
    def home(self): return self.swipe(536, 1440, 536, 1000, 60)
    def open(self): # a program that was just built starts slowly the first time
        self.tap(400, 380); end = time.time() + 12
        while self.state()['front'] != 'notes' and time.time() < end: time.sleep(.05)
        return self.rests()
    def dark(self): self.swipe(900, 30, 900, 400); self.tap(232, 330); return self.tap(1000, 700)
    def page(self, what='page'):
        path = self.dir + '/dump.pgm'; self.say('%s %s' % (what, path)); self.p.stdout.readline(); return open(path, 'rb').read()[-W * H:]
    def on_glass(self, seconds=5):
        """The display was given just what is on the page. It comes in the fast mode, and is finished when it has been still for 0.6 s."""
        end = time.time() + seconds
        while time.time() < end:
            if self.page('glass') == self.page(): return True
            time.sleep(.05)
        return False
    def picture(self, path):
        raw = self.dir + '/show.pgm'; self.say('page ' + raw); self.p.stdout.readline(); subprocess.run(['sips', '-s', 'format', 'png', raw, '--out', path], stdout=subprocess.DEVNULL, check=True)
    def pid(self, name='notes'):
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
        return [int(l.split()[0]) for l in out.splitlines() if self.dir + '/' + name in l and l.split()[1].endswith('/' + name)]
    def end(self):
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); code = -99
        for a in ('notes', 'start', 'list'):
            for p in self.pid(a): os.kill(p, signal.SIGKILL)
        e = self.err(); shutil.rmtree(self.dir, ignore_errors=True); return code, e
