"""Files as a whole: the real program in the real Ink, on a pretend screen (core/sim.c), with made-up folders. Tests what he can rely on: where he is, what happens
to his files, what is never allowed; not how it looks today (the pictures are looked at by eye: `python3 test_files.py BIN pictures FOLDER [SCENE ...]`).
   python3 test_files.py FOLDER_WITH_THE_PROGRAMS [only THIS]      ends with "N checks, M failed" """
import os, shutil, signal, struct, subprocess, sys, tempfile, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); INK = os.path.join(HERE, '../../..'); ROOT = os.path.join(INK, '..')
sys.path.insert(0, INK + '/apps/notes/test'); sys.path.insert(0, INK + '/line/test')
from ink import Sim, W, H, DELETE
BIN = os.path.abspath(sys.argv[1]); ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
PICTURES = sys.argv[3] if len(sys.argv) > 3 else ''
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
def over(s): code, err = s.end(); ok(code == 0 and 'ERROR' not in err and 'runtime error' not in err, 'everything ends well: %s %s' % (code, err))

ROW = lambda i: 214 + 184 * i + 90                    # the middle of row i of the list, when it is not scrolled
BACK, SELECT = (80, 119), (930, 119)
SHARE_, MOVE_, DELETE_ = (560, 119), (740, 119), (930, 119)    # while he chooses
CANCEL_MOVE, HERE = (640, 119), (890, 119)                       # while he moves
PUT_BACK, EMPTY = (580, 119), (870, 119)                         # in the trash
CANCEL_NAME, SAVE = (760, 119), (950, 119)
MENU = lambda i, row=0: (536, ROW(row) + 171 + 92 * i if row <= 2 else 184 * row - 239 + 92 * i)   # item i of the menu beside row `row`: below it, and above it from the fourth row on
OPEN, RENAME, MOVE, SHARE, DEL = range(5)
YES = lambda row=0: (425, 556 + 184 * row)                        # "Are you sure?" below row `row`: its two buttons
NO = lambda row=0: (647, 556 + 184 * row)
YES_UP, NO_UP = (697, 365), (919, 365)                            # the same below a button of the header
UNDO = (941, 254)                                                 # beside the line that says what was done; the rows are 76 dots lower while it is there

class FSim(Sim):
    """The Sim of Notes, with Files as the app, and a made-up drive in `us`. tree: path -> text, bytes, or None for a folder."""
    def __init__(self, tree=(), env={}, apps=('books', 'video')):
        self.dir = tempfile.mkdtemp(prefix='files'); self.bin = BIN
        os.mkdir(self.dir + '/words'); shutil.copy(ROOT + '/apps/words/words.txt', self.dir + '/words/')
        for name in ('files', 'start', 'list'): os.symlink(BIN + '/' + name, self.dir + '/' + name)
        with open(self.dir + '/apps.txt', 'w') as f: f.write(''.join('%s new %s/%s\n' % (a, self.dir, b) for a, b in [('home', 'start'), ('files', 'files'), ('list', 'list')] + [(x, 'list') for x in apps]))
        open(self.dir + '/panel', 'w').close()
        self.us, self.own = self.dir + '/us', self.dir + '/own'
        os.makedirs(self.us)
        for path, what in dict(tree).items(): self.make(path, what)
        e = dict(os.environ, INK_FILES_ROOT=self.us, INK_FILES_TRASH=self.us + '/.trash', INK_WORDS=self.dir + '/words', INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'), **env)
        self.p = subprocess.Popen([BIN + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=e)
        self.rests(); self.tapped = 0
    def make(self, path, what=''):
        at = self.us + '/' + path
        if what is None: os.makedirs(at, exist_ok=True); return
        os.makedirs(os.path.dirname(at), exist_ok=True)
        with open(at, 'wb') as f: f.write(what if isinstance(what, bytes) else what.encode())
    def read(self, path): return open(self.us + '/' + path, 'rb').read().decode()
    def names(self, path=''): return sorted(n for n in os.listdir(self.us + '/' + path) if n != '.trash' or path)
    def open(self):
        self.tap(400, 860); end = time.time() + 12
        while self.state()['front'] != 'files' and time.time() < end: time.sleep(.05)
        return self.rests()
    def where(self):
        """Where he is: what Files tells Ink when he leaves (his place, kept in a small file); he is back at once."""
        self.home(); time.sleep(.2); place = open(self.dir + '/places/files').read().split('\n', 1)[-1] if os.path.exists(self.dir + '/places/files') else ''
        self.open(); return place.replace(self.us, '~')
    def pid(self, name='files'): return Sim.pid(self, name)
    def end(self):
        try: self.say('end')
        except OSError: pass
        try: code = self.p.wait(8)
        except Exception: self.p.kill(); code = -99
        for a in ('files', 'start', 'list'):
            for p in self.pid(a): os.kill(p, signal.SIGKILL)
        e = self.err(); shutil.rmtree(self.dir, ignore_errors=True); return code, e
    def front(self): return self.state()['front']
    def trash(self): return sorted(n for n in os.listdir(self.us + '/.trash') if not n.startswith('.index')) if os.path.isdir(self.us + '/.trash') else []
    def hold_menu(self, row, item, y=None):
        self.hold(400, ROW(row) if y is None else y); self.tap(*MENU(item, row))


def dark(p, x0, y0, x1, y1): return sum(p[y * W + x] < 128 for y in range(y0, y1) for x in range(x0, x1))
def told(s): return dark(s.page(), 56, 238, 1000, 252) > 300      # the line that says what happened lies under the header: its words are there, and no row's words are
def whole(s, what):
    """What was painted bit by bit is the same as the page painted anew (the look goes to dark and back, that paints everything)."""
    s.rests(); a = s.page(); s.dark(); s.dark(); b = s.page(); bad = [y for y in range(H) if a[y * W:y * W + W] != b[y * W:y * W + W]]; ok(not bad, 'painted whole, %s: rows %s to %s differ' % (what, bad[:1], bad[-1:]))

BASIC = {'Docs/a.txt': 'A', 'Docs/b.txt': 'B', 'Pics/p.png': b'x', 'readme.txt': 'README', 'z.txt': 'Z', '.hidden': 'h', 'Book.sdr/x': 'x'}

def test_browse():
    s = FSim(BASIC); s.open(); same(s.front(), 'files', 'Files is open'); a = s.page()
    s.tap(400, ROW(0)); same(s.where(), 'list ~/Docs', 'a tap on a folder goes into it'); ok(s.page() != a, 'and the page shows it'); whole(s, 'a folder')
    s.tap(*BACK); same(s.where(), 'list ~', 'the arrow goes out'); ok(s.page() == a, 'to the same page')
    s.tap(400, ROW(1)); s.back(); same(s.where(), 'list ~', 'the swipe from the left edge goes out, too')
    s.tap(400, ROW(4)); same(s.where(), 'trash', 'the Trash is the row after the last: hidden files and .sdr folders do not count')
    s.tap(*BACK); same(s.where(), 'list ~', 'out of the Trash'); s.back(); same(s.front(), 'home', 'out of the first page: to where he came from'); over(s)

def test_place():
    s = FSim({'many/d%02d/x' % i: 'x' for i in range(1, 41)}); s.open(); s.tap(400, ROW(0))
    for _ in range(3): s.swipe(536, 1200, 536, 300, 150)
    top = int(s.state()['top']); ok(top > 1000, 'it scrolls: %d' % top)
    row = (top + 700 - 214) // 184                      # a folder in the middle of the screen
    s.tap(400, 214 + 184 * row + 90 - top); s.rests(); same(s.where(), 'list ~/many/d%02d' % (row + 1), 'the one he touched'); s.back(); s.rests()
    ok(abs(int(s.state()['top']) - (row - 1) * 184) < 4, 'back, the list stands so that the folder he came from is the second row: %s, not %d' % (s.state()['top'], (row - 1) * 184))
    s.home(); s.open(); ok(abs(int(s.state()['top']) - (row - 1) * 184) < 4, 'and when he comes back to the app'); over(s)

def test_open():
    s = FSim({'a.pdf': 'P', 'b.mp4': 'V', 'c.html': 'H', 'd.zip': 'Z'}); s.open()
    for row, app, name in ((0, 'books', 'a.pdf'), (1, 'video', 'b.mp4'), (2, 'books', 'c.html')):
        s.tap(400, ROW(row)); until(lambda: s.front() == app, '%s opens in %s' % (name, app))
        path = s.dir + '/open/' + app; until(lambda: os.path.exists(path), 'and the path is handed over')
        same(open(path).read(), s.us + '/' + name, 'the path'); os.unlink(path); s.back(); s.rests(); same(s.front(), 'files', 'back swipe to Files')
    s.tap(400, ROW(3)); s.rests(); same(s.front(), 'files', 'of a kind he cannot open: nothing opens'); ok(told(s), 'he is told so'); over(s)
    s = FSim({'wifi.conf': '\n'.join('key %d' % i for i in range(300))}); os.symlink('/etc/hosts', s.us + '/link.txt'); s.open()
    for row, what in ((0, 'a link is not followed'), (1, 'a file with a key in it is not opened')):
        s.tap(400, ROW(row)); s.rests(); s.swipe(536, 1200, 536, 300, 150); same(s.state()['top'], '0', '%s (it would be a text of 300 lines)' % what); ok(told(s), 'he is told so'); quiet(s)
    same(sorted(os.listdir(s.dir + '/open')) if os.path.isdir(s.dir + '/open') else [], [], 'nothing is handed over for any of these'); over(s)

def test_read():
    body = 'first line\n' + 'word ' * 120 + '\n\tindented\tby tabs\n\xff\xfe broken bytes \n' + '\n'.join('line %d' % i for i in range(300))
    s = FSim({'Docs/a.txt': 'A', 'long.txt': body.encode('latin-1')}); s.open(); a = s.page(); s.tap(400, ROW(1)); s.rests(); r = s.page()
    ok(r != a and dark(r, 0, 220, W, 700) > 1500, 'a text opens, with its words on the page'); whole(s, 'a text')
    s.swipe(536, 1200, 536, 300, 150); ok(int(s.state()['top']) > 500, 'and scrolls'); s.tap(*BACK); s.rests(); same(s.where(), 'list ~', 'back to the list'); ok(s.page() == a, 'which is as it was')
    same(open(s.us + '/long.txt', 'rb').read(), body.encode('latin-1'), 'the file is not changed')
    s.make('empty.txt', ''); s.make('big.txt', 'x' * 20 + '\n' * 5 + 'y' * 300000); s.home(); s.open(); s.tap(400, ROW(1)); s.rests(); ok(dark(s.page(), 0, 220, W, 292) > 0, 'a big file is cut, and he is told'); s.back(); s.rests(); s.tap(400, ROW(2)); s.rests(); same(s.front(), 'files', 'an empty one is shown empty'); over(s)

def png(path, w, h, grey):
    rows, prev = [], bytes(w)
    for y in range(h):
        row = bytes(grey(x, y) for x in range(w)); f = y % 3
        rows.append(bytes([f]) + (row if f == 0 else bytes((row[i] - (row[i - 1] if i else 0)) & 255 for i in range(w)) if f == 1 else bytes((row[i] - prev[i]) & 255 for i in range(w)))); prev = row
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b''))
def test_picture():
    s = FSim({'q.txt': 'x'}); png(s.us + '/wide.png', 2000, 1500, lambda x, y: x * 255 // 2000); s.open(); s.tap(400, ROW(1)); s.rests(); p = s.page()
    row = lambda y: [p[y * W + x] for x in range(W)]
    ground = row(100); ok(row(300) == ground and len(set(ground)) < 4, 'above the picture there is only the ground (it is 804 rows high, in the middle)'); mid = row(724)
    ok(mid[2] < 10 and mid[1069] > 240 and all(mid[i] <= mid[i + 8] + 3 for i in range(0, 1060, 8)), 'a compressed PNG with its filters, from black to white, over the whole width: %s %s' % (mid[2], mid[1069]))
    ok(abs(mid[536] - 127) < 10, 'its middle is grey: %d' % mid[536]); whole(s, 'a picture'); s.tap(500, 700); s.rests(); same(s.where(), 'list ~', 'a tap leaves it')
    s.make('bad.png', b'\x89PNG\r\n\x1a\nbroken'); s.make('bad.bmp', b'BM' + bytes(100)); png(s.us + '/huge.png', 3000, 2000, lambda x, y: 0); s.home(); s.open()
    for i in range(3): s.tap(400, ROW(i)); s.rests(); same(s.where(), 'list ~', 'a picture that is broken or too big is only said to be so'); ok(told(s), 'with a line')
    over(s)

def quiet(s): s.tap(536, 1400); s.rests()          # a tap on nothing: the line that says what was done goes away, and the rows are where they were
def name_it(s, row, old, new, save=True):
    quiet(s); s.hold_menu(row, RENAME); s.rests(); [s.key(DELETE) for _ in range(len(old))]; s.type(new); s.rests()
    if save: s.tap(*SAVE); s.rests()
def contents(s): return sorted(open(os.path.join(d, f), 'rb').read().decode() for d, _, fs in os.walk(s.us) for f in fs)
def test_rename():
    s = FSim({'a.txt': 'AAA', 'b.txt': 'BBB', 'Dir/x': 'x'}); s.open(); a = s.page()
    s.hold_menu(1, RENAME); s.rests(); ok(dark(s.page(), 0, 1200, W, 1400) > 3000, 'the keyboard is there'); whole(s, 'the name'); s.tap(*CANCEL_NAME); s.rests(); same(s.names(), ['Dir', 'a.txt', 'b.txt'], 'cancel changes nothing'); ok(s.page() == a, 'and the page is as it was')
    name_it(s, 1, 'a.txt', 'new.txt'); same(s.names(), ['Dir', 'b.txt', 'new.txt'], 'renamed'); same(s.read('new.txt'), 'AAA', 'with what was in it'); same(s.where(), 'list ~', 'and the list again')
    name_it(s, 2, 'new.txt', 'b.txt'); same(s.names(), ['Dir', 'b 2.txt', 'b.txt'], 'a name that is taken gets a number'); same((s.read('b.txt'), s.read('b 2.txt')), ('BBB', 'AAA'), 'and nothing is written over'); ok(told(s), 'he is told')
    name_it(s, 1, 'b 2.txt', 'B.TXT'); same(contents(s), ['AAA', 'BBB', 'x'], 'the same name in other letters is a name that is taken: the drive does not tell them apart, and nothing is written over'); same(len(s.names()), 3, 'and nothing is lost')
    quiet(s); s.hold_menu(1, RENAME); s.rests(); [s.key(DELETE) for _ in range(8)]; s.type('a/b'); s.rests(); s.tap(*SAVE); s.rests(); ok(told(s), 'a name with a / is refused with a word, and he stays on the page'); s.tap(*CANCEL_NAME); same(len(s.names()), 3, 'and nothing changes')
    quiet(s); s.hold_menu(1, RENAME); s.rests(); [s.key(DELETE) for _ in range(8)]; s.rests(); s.tap(*SAVE); s.rests(); ok(told(s), 'an empty name is refused, too'); s.tap(*CANCEL_NAME); s.rests()
    name_it(s, 0, 'Dir', 'Folder'); ok(os.path.isdir(s.us + '/Folder') and s.read('Folder/x') == 'x', 'a folder, with what was in it'); over(s)

def go_move(s, row, *path):
    """Hold a row, choose Move, then into the folders of `path` (rows of the list of folders)."""
    quiet(s); s.hold_menu(row, MOVE); s.rests()
    for r in path: s.tap(400, ROW(r)); s.rests()
def test_move():
    s = FSim({'A/inner/x': 'x', 'B/f.txt': 'THERE', 'f.txt': 'HERE', 'g.txt': 'G'}); s.open()
    go_move(s, 2, 1); whole(s, 'where to'); s.tap(*HERE); s.rests()
    same((s.names(), s.names('B')), (['A', 'B', 'g.txt'], ['f 2.txt', 'f.txt']), 'moved, and where the name was taken: with a number'); same((s.read('B/f.txt'), s.read('B/f 2.txt')), ('THERE', 'HERE'), 'nothing is written over'); same(s.where(), 'list ~/B', 'he sees it arrive')
    s.tap(*BACK); go_move(s, 2); ok(dark(s.page(), 740, 90, 1030, 150) > 0, 'a move to where it is: no button'); s.tap(*HERE); s.rests(); same(s.names(), ['A', 'B', 'g.txt'], 'which does nothing'); s.tap(*CANCEL_MOVE); s.rests(); same(s.where(), 'list ~', 'cancel: back where he was')
    go_move(s, 0); s.tap(400, ROW(0)); s.rests(); s.tap(*HERE); s.rests(); same(s.names(), ['B', 'g.txt'], 'a folder that is moving is not in the list of places, so it cannot go into itself: it goes into the other one'); same(s.names('B'), ['A', 'f 2.txt', 'f.txt'], 'with what is in it'); same(s.read('B/A/inner/x'), 'x', 'whole')
    s.tap(*BACK); go_move(s, 0, 0); s.back(); s.rests(); s.back(); s.rests(); same(s.where(), 'list ~', 'back out of the folders cancels')
    over(s)

def test_delete():
    s = FSim({'x1.txt': '1', 'x2.txt': '2', 'x3.txt': '3', 'Dir/y': 'y'}); s.open(); a = s.page()
    s.tap(*SELECT); s.rests(); s.tap(400, ROW(1)); s.tap(400, ROW(3)); s.rests(); whole(s, 'two chosen'); s.tap(*DELETE_); s.rests(); same(s.names(), ['Dir', 'x1.txt', 'x2.txt', 'x3.txt'], 'asked first'); whole(s, 'the question'); s.tap(*NO_UP); s.rests(); same(s.names(), ['Dir', 'x1.txt', 'x2.txt', 'x3.txt'], 'and "no" means no')
    s.tap(*DELETE_); s.rests(); s.tap(*YES_UP); s.rests(); same(s.names(), ['Dir', 'x2.txt'], 'the two chosen are gone from the list'); same(len(s.trash()), 2, 'and are in the trash, not deleted'); whole(s, 'the line with Undo')
    s.tap(*UNDO); s.rests(); same(s.names(), ['Dir', 'x1.txt', 'x2.txt', 'x3.txt'], 'Undo brings them back'); same((s.read('x1.txt'), s.read('x3.txt')), ('1', '3'), 'whole'); same(s.trash(), [], 'the trash is empty again')
    quiet(s); s.hold_menu(1, DEL); s.rests(); same(s.names(), ['Dir', 'x1.txt', 'x2.txt', 'x3.txt'], 'from the menu: asked first'); s.tap(*YES(1)); s.rests(); same(s.names(), ['Dir', 'x2.txt', 'x3.txt'], 'one thing'); same(len(s.trash()), 1, 'in the trash')
    quiet(s); s.swipe(900, ROW(0), 500, ROW(0)); s.rests(); s.tap(921, ROW(0) - 1); s.rests(); s.tap(*NO()); s.rests(); same(s.names(), ['Dir', 'x2.txt', 'x3.txt'], 'a swiped row: its Delete asks as well')
    s.tap(921, ROW(0) - 1); s.rests(); s.tap(*YES()); s.rests(); same(s.names(), ['x2.txt', 'x3.txt'], 'a folder, with all that is in it'); same(len(s.trash()), 2, 'in the trash')
    quiet(s); s.tap(400, ROW(2)); s.rests(); same(s.where(), 'trash', 'the Trash'); whole(s, 'the trash')
    s.tap(400, ROW(0)); s.tap(*PUT_BACK); s.rests(); same(len(s.trash()), 1, 'put back what he chose'); same(s.where(), 'trash', 'he stays in the trash')
    s.tap(*EMPTY); s.rests(); same(len(s.trash()), 1, 'emptying asks first'); s.tap(*NO_UP); s.rests(); same(len(s.trash()), 1, 'and no means no'); s.tap(*EMPTY); s.rests(); s.tap(*YES_UP); s.rests(); same(s.trash(), [], 'the trash is empty'); same(s.names(), ['Dir', 'x2.txt', 'x3.txt'], 'only the first of the two (the newer) came back, the other is gone for good, nothing else is touched')
    over(s)

def test_share():
    from computer import Computer, free_port
    port = free_port(); c = Computer(port)
    s = FSim({'Dir/y': 'y', 'a.txt': 'AAA', 'b.txt': 'BBB', 'c.txt': 'CCC'}, env={'INK_LINE_PORT': str(port)}); s.open()
    got = lambda: sorted(os.listdir(c.files)) if os.path.isdir(c.files) else []
    s.hold_menu(1, SHARE); until(lambda: got() == ['a.txt'], 'from the menu: the file arrives under its name: %s' % got(), 8); same(open(c.files + '/a.txt').read(), 'AAA', 'as it is'); time.sleep(1.8); s.rests()
    quiet(s); s.swipe(900, ROW(2), 500, ROW(2)); s.rests(); s.tap(717, ROW(2) - 1); until(lambda: got() == ['a.txt', 'b.txt'], 'a swiped row: its Share', 8); time.sleep(1.8); s.rests()
    quiet(s); s.tap(*SELECT); s.rests(); s.tap(400, ROW(0)); s.tap(400, ROW(3)); s.tap(*SHARE_); until(lambda: got() == ['a.txt', 'b.txt', 'c.txt'], 'chosen, a folder and a file: the file goes, the folder does not: %s' % got(), 8); s.rests()
    ok(told(s), 'and he is told that only files can be shared'); same(s.names(), ['Dir', 'a.txt', 'b.txt', 'c.txt'], 'nothing is taken from the drive')
    quiet(s); s.hold_menu(0, SHARE); s.rests(); ok(told(s), 'a folder alone: the same word'); same(got(), ['a.txt', 'b.txt', 'c.txt'], 'and nothing is sent'); c.end(); over(s)

def test_send():
    """Two fingers up: the whole file, though the page holds only a part; a picture; the folder."""
    from computer import Computer, free_port
    port = free_port(); c = Computer(port); body = ''.join('line %d\n' % i for i in range(40000))
    s = FSim({'Dir/a "b".md': body, 'odd.txt': b'\xff one\x00two', 'pic.png': ''}, env={'INK_LINE_PORT': str(port)}); png(s.us + '/pic.png', 300, 200, lambda x, y: x % 256); s.open(); note, p = c.sent(s); ok('only the picture' in note, 'the drive: %r' % note[:200])
    s.tap(400, ROW(0)); s.tap(400, ROW(0)); s.rests(); s.swipe(536, 1200, 536, 300, 150); s.rests(); a = s.page(); note, p = c.sent(s); ok(note.startswith('# a "b".md\n') and '- source: %s/Dir/a "b".md\n' % s.us in note and note.endswith('## The whole text\n\n' + body + '\n') and ' missing' not in note, 'the whole file: %r %r' % (note[:200], note[-80:])); n = sum(abs(x - y) > 128 for x, y in zip(p[2], a)); ok(len(p[2]) == len(a) and n < 12, 'and the picture, with its soft edges: %d' % n)
    seen = note.split('## On the screen\n\n')[1].split('\n\n## The')[0].split('\n'); ok(8 < len(seen) < 60 and seen[0] != 'line 0' and all(x == 'line %d' % (int(seen[0][5:]) + i) for i, x in enumerate(seen)), 'what he saw: %r' % seen)
    s.back(); s.back(); s.rests(); s.tap(400, ROW(1)); s.rests(); note, p = c.sent(s); ok('\ufffd one two' in note, 'signs that are none: %r' % note[-200:]); s.back(); s.rests(); s.tap(400, ROW(2)); s.rests(); note, p = c.sent(s); ok(note.startswith('# pic.png\n') and '/pic.png\n' in note, 'a picture he looks at: %r' % note[:200]); c.end(); over(s)

def test_protected():
    s = FSim({'system/boot.log': 'x', 'linux/conf/wifi.conf': 'key', 'wifi.conf': 'key', 'Docs/wifi.conf': 'k', 'Docs/a.txt': 'a', 'plain.txt': 'p', 'other.txt': 'o', '.active-content-sandbox/x': 'x'}); s.open()
    keep = lambda: sorted(os.path.join(d, f)[len(s.us):] for d, _, fs in os.walk(s.us) for f in fs if '.trash' not in d)
    same(s.names(), ['.active-content-sandbox', 'Docs', 'linux', 'other.txt', 'plain.txt', 'system', 'wifi.conf'], 'what there is')     # rows: Docs, linux, system, other.txt, plain.txt, wifi.conf
    s.tap(*SELECT); s.rests(); [s.tap(400, ROW(i)) for i in range(6)]; s.tap(*DELETE_); s.rests(); s.tap(*YES_UP); s.rests()
    same(s.names(), ['.active-content-sandbox', 'Docs', 'linux', 'system', 'wifi.conf'], 'of all that he chose only the two ordinary files went to the trash: not the system\'s, not the folder with a key in it'); same(len(s.trash()), 2, 'two'); ok(told(s), 'and he is told')
    before = keep(); quiet(s); s.tap(*SELECT); s.rests(); [s.tap(400, ROW(i)) for i in range(4)]; s.tap(*MOVE_); s.rests(); ok(told(s), 'nothing of it can be moved, and he is told'); same(s.where(), 'list ~', 'he is not asked where to'); s.back(); s.rests()
    name_it(s, 0, 'Docs', 'Papers'); same(s.names()[1], 'Docs', 'the folder with a key in it is not renamed'); ok(told(s), 'and he is told')
    quiet(s); a = s.page(); s.hold(400, ROW(1)); s.rests(); s.tap(*MENU(1, 1)); s.rests(); ok(s.page() == a, 'the system\'s folder has no Rename in its menu: where it would be, nothing happens')
    s.tap(536, ROW(5)); s.rests(); same(s.where(), 'list ~', 'a key is not opened'); same(keep(), before, 'nothing of the system\'s was touched')
    quiet(s); s.swipe(900, ROW(2), 500, ROW(2)); s.rests(); p = s.page(); ok(dark(p, 626, 640, 806, 706) > 600 and dark(p, 830, 640, 1010, 706) < 300, 'a swiped system folder shows Share and no Delete (the squares of the paper are about 150 dots here)'); quiet(s)
    s.make('mine.txt', 'm'); quiet(s); s.rests(); s.hold_menu(3, MOVE); s.rests(); s.tap(400, ROW(2)); s.rests(); s.tap(*HERE); s.rests(); same(s.read('mine.txt'), 'm', 'nothing can be moved into it'); over(s)

def test_arrive():
    s = FSim({'a.txt': 'A'}); s.open(); a = s.page(); s.make('b.txt', 'B'); time.sleep(.2); until(lambda: s.page() != a, 'a file that arrives while he looks is in the list', 6)
    s.tap(*SELECT); s.rests(); s.tap(400, ROW(0)); b = s.page(); s.make('c.txt', 'C'); time.sleep(4.5); s.rests(); ok(s.page() == b, 'but not while he is choosing: the rows would move under his finger'); s.back(); s.rests(); until(lambda: s.page() != b, 'it comes when he is done', 6)
    a = s.page(); s.make('d/e.txt', 'E'); time.sleep(2.6); s.rests(); same(s.page() != a, True, 'a new folder'); s.tap(400, ROW(0)); s.rests(); same(s.where(), 'list ~/d', 'is there'); a = s.page(); s.make('d/f.txt', 'F'); until(lambda: s.page() != a, 'and a file that arrives in a folder', 6); over(s)

def test_links():
    outside = tempfile.mkdtemp(prefix='outside'); open(outside + '/precious.txt', 'w').write('P')
    s = FSim({'plain.txt': 'p'}); os.symlink(outside, s.us + '/out'); s.open()
    s.tap(400, ROW(0)); s.rests(); same(s.where(), 'list ~', 'a link to a folder is not entered'); quiet(s)
    s.hold(400, ROW(0)); s.rests(); s.tap(*MENU(2)); s.rests(); s.tap(*YES(0)); s.rests()
    same(s.names(), ['plain.txt'], 'the link itself goes to the trash'); same(os.listdir(outside), ['precious.txt'], 'what it pointed at is not touched'); quiet(s); s.tap(400, ROW(1)); s.rests(); s.tap(*EMPTY); s.rests(); s.tap(*YES_UP); s.rests()
    same(os.listdir(outside), ['precious.txt'], 'nor when the trash is emptied'); shutil.rmtree(outside); over(s)

def test_many():
    s = FSim({'big/f%04d.txt' % ((i * 7919) % 2000): 'x' for i in range(2000)}); s.open(); t = time.time(); s.tap(400, ROW(0)); s.rests(); took = time.time() - t
    print('2,000 files in one folder: tap to the page at rest %.2f s (on this Mac, with checks on)' % took); same(s.where(), 'list ~/big', 'a folder of 2,000 files opens'); ok(took < 4, 'in a few seconds even with all the checks on: %.1f' % took)
    top = int(s.state()['top']); s.swipe(536, 1200, 536, 300, 150); ok(int(s.state()['top']) > top, 'and scrolls'); over(s)

def test_dark():
    s = FSim(BASIC, ); s.open(); s.dark(); same(s.front(), 'files', 'dark mode'); whole(s, 'the list, dark'); s.hold(400, ROW(0)); whole(s, 'a menu, dark'); s.tap(*MENU(0)); s.rests(); whole(s, 'a folder, dark'); over(s)

def test_pictures():
    """Not a test: pictures of every page, light and dark, into the folder given as the third word (python3 test_files.py BIN pictures FOLDER)."""
    tree = dict(BASIC, **{'a-long.txt': ('A text.\n' + 'words and more words ' * 30 + '\n') * 12, 'c-film.mp4': 'x', 'system/boot.log': 'x', 'Empty': None,
                          'd-A very long file name that cannot fit on one line of the screen at all.pdf': 'x'})   # rows: Docs, Empty, Pics, system, a-long.txt, b-gradient.png, c-film.mp4, d-A very long ...
    small = {'a.txt': 'a', 'b.txt': 'b', 'Dir/x': 'x'}                    # rows: Dir, a.txt, b.txt, Trash
    scenes = {
        'list': (None, lambda s: None),
        'menu': (None, lambda s: s.hold(400, ROW(2))),
        'menu-file': (None, lambda s: s.hold(400, ROW(4))),
        'swiped': (None, lambda s: s.swipe(900, ROW(3), 500, ROW(3))),
        'chosen': (None, lambda s: (s.tap(*SELECT), s.tap(400, ROW(2)), s.tap(400, ROW(4)))),
        'ask': (None, lambda s: (s.tap(*SELECT), s.tap(400, ROW(2)), s.tap(*DELETE_))),
        'ask-row': (None, lambda s: s.hold_menu(1, DEL)),
        'undo': (None, lambda s: (s.hold_menu(1, DEL), s.tap(*YES(1)))),
        'empty-folder': (None, lambda s: s.tap(400, ROW(1))),
        'inside-system': (None, lambda s: s.tap(400, ROW(3))),
        'move': (None, lambda s: s.hold_menu(4, MOVE)),
        'text': (None, lambda s: s.tap(400, ROW(4))),
        'picture': (None, lambda s: s.tap(400, ROW(5))),
        'rename': (None, lambda s: s.hold_menu(4, RENAME)),
        'rename-taken': (small, lambda s: (s.hold_menu(1, RENAME), [s.key(DELETE) for _ in range(5)], s.type('b.txt'), s.tap(*SAVE))),
        'bad-name': (small, lambda s: (s.hold_menu(1, RENAME), [s.key(DELETE) for _ in range(5)], s.type('a?b'), s.tap(*SAVE))),
        'trash': (small, lambda s: (s.hold_menu(1, DEL), s.tap(*YES(1)), s.tap(536, 1400), s.tap(400, ROW(2)), s.tap(400, ROW(0)))),
        'ask-empty': (small, lambda s: (s.hold_menu(1, DEL), s.tap(*YES(1)), s.tap(536, 1400), s.tap(400, ROW(2)), s.tap(*EMPTY))),
        'trash-empty': (small, lambda s: s.tap(400, ROW(3))),
        'link': (dict(small, **{'zz': None}), lambda s: (os.symlink('/etc', s.us + '/zzz'), s.home(), s.open(), s.tap(400, ROW(4)))),
    }
    os.makedirs(PICTURES, exist_ok=True)
    for look in ('light', 'dark'):
        for name, (own, steps) in scenes.items():
            if len(sys.argv) > 4 and name not in sys.argv[4:]: continue
            s = FSim(own or tree)
            if not own: png(s.us + '/b-gradient.png', 800, 600, lambda x, y: (x + y) * 255 // 1400)
            s.home(); s.open()
            if look == 'dark': s.dark()
            steps(s); s.rests(); s.picture('%s/%s-%s.png' % (PICTURES, name, look)); s.end()

if __name__ == '__main__':
    for name, fn in sorted((n, f) for n, f in globals().items() if n.startswith('test_') and callable(f)):
        if (not ONLY and name != 'test_pictures') or ONLY == name[5:]:
            try: fn()
            except Exception as e: ok(False, '%s: %s: %s' % (name, type(e).__name__, e))
    print('%d checks, %d failed' % (checks, failed))
    sys.exit(failed != 0)
