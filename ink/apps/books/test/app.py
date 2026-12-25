"""One Ink on a pretend screen with Books in it, for the tests and the pictures. The books are made up (files.py) and lie in a temporary folder; MuPDF is the real one."""
import os, shutil, signal, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, HERE + '/../../notes/test']
from ink import Sim, INK, ROOT, W, H, ENTER, DELETE
import files
MUTOOL = next((p for p in (os.environ.get('MUTOOL'), shutil.which('mutool'), ROOT + '/tools/mutool', os.path.expanduser('~/Kindle-agents/_mupdf/bin/mutool')) if p and os.path.exists(p)), None)

class Books(Sim):
    def __init__(self, bin, make=files.all_of, dark=False, env={}):
        """make(folder) fills the folder with books. Those made last are the newest."""
        self.bin, self.dir = bin, os.path.realpath(tempfile.mkdtemp(prefix='books')); d = self.dir
        os.mkdir(d + '/words'); shutil.copy(ROOT + '/apps/words/words.txt', d + '/words/')
        for a, b in (('books', 'books'), ('start', 'start'), ('list', 'list')): os.symlink(bin + '/' + b, d + '/' + a)
        with open(d + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, d, b) for a, b in (('home', 'start'), ('books', 'books'), ('list', 'list'))))
        open(d + '/panel', 'w').close()
        self.docs, self.own, self.before, self.trash = d + ('/files' if 'INK_LINE_PORT' in env else '/docs'), d + '/own', d + '/reader', d + '/trash'
        os.makedirs(self.docs); os.mkdir(self.before); make(self.docs); files.dictionary(d + '/dictionaries/small')
        for i, n in enumerate(sorted(os.listdir(self.docs))): os.utime(self.docs + '/' + n, (time.time() - 1000 - 60 * i,) * 2)
        self.env = dict(dict(os.environ, INK_BOOKS=self.docs, INK_BOOKS_OWN=self.own, INK_BOOKS_BEFORE=self.before, INK_TRASH=self.trash, INK_BOOKS_WORK=d + '/work', INK_BOOKS_SCRIPT=bin + '/books.js', INK_MUTOOL=MUTOOL,
                        INK_DICTIONARIES=d + '/dictionaries', INK_WORDS=d + '/words', INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts')), **env)
        self.start()
        if dark: self.dark()
    def start(self, *again):
        self.p = subprocess.Popen([self.bin + '/sim', self.dir, *again], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=self.env); self.rests()
    def swipe(self, x0, y0, x1, y1, ms=120, hold=0, steps=0, rest=0): return super().swipe(x0, y0, x1, y1, ms, hold, steps or max(8, ms // 15), rest) # as often as the glass tells: a finger that jumps is taken for two
    def open(self):
        self.tap(400, 500); end = time.time() + 12
        while self.state()['front'] != 'books' and time.time() < end: time.sleep(.05)
        return self.rests()
    def row(self, i): return 216 + 184 * i + 90 # of the list of marks and of what was found
    def at(self, i):
        """A book on the shelf: what he reads now stands alone on the top board, the others three beside each other (four on a turned page)."""
        turned = self.state()['turned'] == '1'; m, step, half = (4, 342, 155) if turned else (3, 330, 149); now = any(int(self.kept(n).get('opened', 0)) for n in os.listdir(self.docs))
        j = i - now; x, y = (56 + half, 0) if j < 0 else (56 + half + j % m * step, now * 396 + j // m * 384)
        return x, 216 + y + 276 - int(self.state()['top'])
    def tool(self, i, name): x, y = self.at(i); self.hold(x, y); self.tap(max(x, 296) + 40, y + 60 + 92 + 90 * ['Open', 'Share', 'Delete'].index(name))
    def sure(self, i, yes): x, y = self.at(i); self.tap(max(x, 291) + (-111 if yes else 109), y + 60 + 171)
    def order(self):
        """The files as they should stand on the shelf: what he read last, then the newest."""
        t = {n: (int(self.kept(n).get('opened', 0)), int(os.path.getmtime(self.docs + '/' + n))) for n in os.listdir(self.docs)}
        l = sorted(t, key=lambda n: (-max(t[n]), n.lower())); last = max(t, key=lambda n: t[n][0])
        return [last] + [n for n in l if n != last] if t[last][0] else l
    def book(self, name, waits=1):
        at = lambda: self.at(self.order().index(name))
        if at()[1] > 1420: self.swipe(500, 1300, 500, 300, 300, rest=.3)
        if at()[1] < 230: self.swipe(500, 400, 500, 1300, 300, rest=.3)
        self.tap(*at()); return self.settled() if waits else None
    def settled(self, still=.45):
        """The page he wants is there, and what is drawn ahead, too: the picture has not changed and MuPDF rests."""
        a, since, end = None, time.time(), time.time() + 15
        while time.time() < end:
            self.rests(); b = (self.page(), self.busy())
            if b != a: a, since = b, time.time()
            elif time.time() - since > still: break
            time.sleep(.05)
        return self.state()
    def busy(self): return subprocess.run('ps -axo time=,command= | grep "run %s/books.js" | grep -v grep' % self.bin, shell=True, capture_output=True, text=True).stdout
    def say(self, line):
        """Places are as he holds the Kindle: with a page that lies sideways its top is the right edge of the glass."""
        w = line.split()
        if w[0] in ('down', 'move') and self.side: line = ' '.join([w[0], str(W - 1 - int(w[2])), w[1]] + w[3:])
        super().say(line)
    side = False
    def pinch(self, x, y, times):
        """Two fingers around this place, until they are so many times as far from each other."""
        a = 120 if times > 1 else 300
        put = lambda what, d: (self.say('%s %d %d 0' % (what, x - d, y)), self.say('%s %d %d 1' % (what, x + d, y)))
        time.sleep(.2); put('down', a)
        for i in range(1, 13): time.sleep(.02); put('move', int(a + (a * times - a) * i / 12))
        time.sleep(.05); self.say('up 0'); self.say('up 1'); return self.settled()
    def rotate(self):
        """With Rotate in the Control Panel, which is pulled down from the right end of the upper edge."""
        self.side = self.state()['turned'] == '1'; wide = H if self.side else W
        self.swipe(wide - 150, 20, wide - 150, 400); self.tap(880 + (wide - W) // 2, 372); self.side = self.state()['turned'] == '1'; return self.settled(.3) # the panel goes by itself
    def next(self): self.tap(900, 700); return self.settled(.3)
    def prev(self): self.tap(100, 700); return self.settled(.3)
    def saved(self, name): time.sleep(2.3); return self.kept(name) # a new place is written two seconds after the last turn
    def kept(self, name):
        """What Books has written down about this file: {name: value}, marks as a list."""
        self.rests(); out = {'marks': []}
        for f in os.listdir(self.own) if os.path.isdir(self.own) else []:
            lines = open(self.own + '/' + f, encoding='utf-8').read().split('\n')
            if lines[0] != 'path ' + self.docs + '/' + name: continue
            for l in lines:
                if l[1:2] == '\t': out['marks'].append(l.split('\t'))
                elif ' ' in l: k, v = l.split(' ', 1); out[k] = v
        return out
    def end(self):
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); code = -99
        for a in ('books', 'start', 'list'):
            for p in self.pid(a): os.kill(p, signal.SIGKILL)
        e = self.err(); shutil.rmtree(self.dir, ignore_errors=True); return code, e
