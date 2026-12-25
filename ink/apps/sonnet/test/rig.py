"""One Ink on a pretend screen (core/sim.c) with the app Claude in it, and a computer with a stand-in for Claude whose line can be cut, for the tests and the pictures. All talks are made up."""
import os, shutil, signal, socket, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); INK = os.path.join(HERE, '../../..'); ROOT = os.path.join(INK, '..')
sys.path.insert(0, INK + '/line/test')
import computer, line
W, H = 1072, 1448
TOP, NAME, ROW_ONE, ROW, PAD = 216, 58, 112, 54, 24                             # sonnet.h, text/talk.h, kit/parts.c
TOOL, BACK, ENTER, TYPE, TYPE_KEYS = (920, 119), (80, 119), (910, 1266), (500, 1390), (500, 790)
CHOICE = (893, 1394)                                                            # the model and its steps, at the end of the line he types in; above it the buttons
MODEL, EFFORT = [(x, 1076) for x in (228, 531, 834)], [(x, 1236) for x in (168, 350, 532, 714, 896)]
free_port = computer.free_port

class Wire:
    """Lies between the computer and the Kindle, and can be cut: nobody hears that the other has gone, as with Wi-Fi."""
    def __init__(self, to):
        self.to, self.port, self.whole, self.ends = to, free_port(), True, []
        self.sock = socket.socket(); self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); self.sock.bind(('127.0.0.1', self.port)); self.sock.listen(8)
        threading.Thread(target=self.take, daemon=True).start()
    def take(self):
        while True:
            a, _ = self.sock.accept()
            if not self.whole: a.close(); continue
            try: b = socket.create_connection(('127.0.0.1', self.to), 2)
            except OSError: a.close(); continue
            b.settimeout(None) # a line on which nobody speaks for a while is not broken
            self.ends += [a, b]
            for x, y in ((a, b), (b, a)): threading.Thread(target=self.carry, args=(x, y), daemon=True).start()
    def carry(self, x, y):
        try:
            while True:
                d = x.recv(65536)
                if not d or not self.whole: break
                y.sendall(d)
        except OSError: pass
        for s in (x, y):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    def cut(self):
        self.whole = False
        for s in self.ends:
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.ends = []
    def mend(self): self.whole = True

class Mac(computer.Computer):
    """The computer of the tests of the line. It can go away in the middle of anything and come back with all it has on its disk."""
    def __init__(self, port):
        real = line.Line
        def noted(*a, **k): self.made = a, k; return real(*a, **k)
        line.Line = noted
        try: super().__init__(port, claude=True)
        finally: line.Line = real
    def goes(self): self.line.stop(); self.thread.join(8); self.line.lock.close() # a real one is a program of its own: its lock goes with it
    def comes(self): a, k = self.made; self.line = line.Line(*a, **k); self.thread = threading.Thread(target=self.line.run, daemon=True); self.thread.start()
    def talk(self, id, title, *said, when=None): # he, Sonnet, he ...
        self.talks.save({'id': id, 'title': title, 'when': int(when or time.time()), 'turns': [{'who': 'ai' if i % 2 else 'me', 'text': t} for i, t in enumerate(said)]})
    def answers(self): return sum(t[0] == 'sent' and t[1] == line.ASK for t in self.told)

class Sim:
    def __init__(self, bin, port=1, folder=None, dark=False, env={}):
        self.bin, self.dir = bin, folder or tempfile.mkdtemp(prefix='sonnet')
        if not folder:
            os.mkdir(self.dir + '/words'); shutil.copy(ROOT + '/apps/words/words.txt', self.dir + '/words/')
            apps = (('home', 'sonnet-home'), ('sonnet', 'sonnet'), ('notes', 'notes'))
            for a, b in apps: os.symlink(bin + '/' + b, self.dir + '/' + a)
            with open(self.dir + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, self.dir, a) for a, b in apps))
            open(self.dir + '/panel', 'w').close(); os.mkdir(self.dir + '/n'); open(self.dir + '/n/a.txt', 'w').write('The river\nEvery spring the ferry carried bread across the river.\nNobody rowed it but Orla, who knew each stone.')
        self.own = self.dir + '/own'
        e = dict(os.environ, INK_SONNET_OWN=self.own, INK_CLAUDE_FILE=self.dir + '/claude', INK_NOTES=self.dir + '/n', INK_NOTES_OWN=self.dir + '/no', INK_TRASH=self.dir + '/trash', INK_WORDS=self.dir + '/words', INK_LINE_PORT=str(port), INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'), **env)
        self.p = subprocess.Popen([bin + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=e)
        self.rests()
        if dark: self.dark()
    def say(self, l): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if l[:2] in ('do', 'mo', 'up') else '') + l + '\n')
    def state(self):
        self.say('state'); l = self.p.stdout.readline()
        if not l: raise EOFError('Ink has gone: ' + self.err())
        return dict(w.split('=', 1) for w in l.split())
    def err(self): return open(self.dir + '/err').read()[-3000:]
    def log(self): return open(self.dir + '/ink.log').read()
    def rests(self, seconds=12, still=.25):
        """Until the display was given nothing new for a while."""
        end, last, since = time.time() + seconds, None, time.time()
        while time.time() < end:
            s = self.state(); key = (s['front'], s['shows'], s['top'], s['whole'])
            if key != last: last, since = key, time.time()
            if s['whole'] == '1' and s['due'] == '0' and s.get('rests', '1') == '1' and s['front'] != '-' and time.time() - since > still: return s
            time.sleep(.01)
        return self.state()
    def tap(self, x, y): time.sleep(.21); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); return self.rests()
    def type(self, words): self.say('text ' + words); time.sleep(.1); return self.rests()
    def swipe(self, x0, y0, x1, y1, ms=120, hold=0, steps=8, rest=0):
        time.sleep(.2); self.say('down %d %d' % (x0, y0)); time.sleep(hold)
        for i in range(1, steps + 1): time.sleep(ms / 1000 / steps); self.say('move %d %d' % (x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps))
        time.sleep(rest); self.say('up'); return self.rests()
    def hold(self, x, y): return self.swipe(x, y, x, y, 1, .75, 1)
    def back(self): return self.swipe(5, 700, 420, 700)
    def home(self): return self.swipe(536, 1440, 536, 1000, 60)
    def open(self, name='sonnet'):
        self.tap(400, 400 if name == 'sonnet' else 1000); end = time.time() + 12
        while self.state()['front'] != name and time.time() < end: time.sleep(.05)
        return self.rests()
    def ask(self, words, keys=False): # the keyboard is open?
        if not keys: self.tap(*TYPE)
        self.type(words); return self.tap(*ENTER)
    def row(self, i): return TOP + i * ROW_ONE + 50
    def dark(self): self.swipe(900, 30, 900, 400); self.tap(640, 372); return self.tap(1000, 700)
    def page(self): path = self.dir + '/dump.pgm'; self.say('page ' + path); self.p.stdout.readline(); return open(path, 'rb').read()[-W * H:]
    def picture(self, path): raw = self.dir + '/show.pgm'; self.say('page ' + raw); self.p.stdout.readline(); subprocess.run(['sips', '-s', 'format', 'png', raw, '--out', path], stdout=subprocess.DEVNULL, check=True)
    def pid(self, name='sonnet'):
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
        return [int(l.split()[0]) for l in out.splitlines() if len(l.split()) > 1 and l.split()[1] == self.dir + '/' + name]
    def end(self, keep=False):
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); code = -99
        for a in ('home', 'sonnet', 'notes'):
            for p in self.pid(a): os.kill(p, signal.SIGKILL)
        e = self.err()
        if not keep: shutil.rmtree(self.dir, ignore_errors=True)
        return code, e
