"""Books as a whole: the real program and the real MuPDF in the real Ink, on a pretend screen (app.py). Tests what he can rely on, not how it looks today.
   python3 test_books.py FOLDER_WITH_THE_PROGRAMS [only THIS]      ends with "N checks, M failed" """
import threading
from app import *
BIN = os.path.abspath(sys.argv[1]); ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)
def same(got, want, what): ok(got == want, '%s: %r, not %r' % (what, got, want))
def until(good, what, seconds=5):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.03)
    ok(good(), what)
def over(s): code, err = s.end(); ok(code == 0 and 'ERROR' not in err and 'runtime error' not in err, 'everything ends well: %s %s' % (code, err))
def slides(d): files.slides(d + '/A slides.pdf', 960, 540)
def notes(d): files.paper(d + '/Notes.pdf', wide_at=(9,), short_at=(5,))
def two(d): slides(d); notes(d)
GREY, MENU, RIBBON, MARKS = bytes([0xAA]) * 24, (536, 1000), (1000, 70), (172, 312)
def cols(p, y0=0, y1=H, w=W): c = [any(p[y * w + x] < 100 for y in range(y0, y1)) for x in range(w)]; return c.index(True), w - 1 - c[::-1].index(True)
def rows(p, x0=0, x1=W, w=W): c = [min(p[y * w + x0:y * w + x1]) < 100 for y in range(len(p) // w)]; return c.index(True), len(c) - 1 - c[::-1].index(True)
def greys(p): return sum(p[y * W:y * W + W].count(0xAA) for y in range(H))
def stop(s, sig): [os.kill(int(p), sig) for p in subprocess.run(['pgrep', '-f', 'run %s/books.js' % s.bin], capture_output=True, text=True).stdout.split() if s.dir in subprocess.run(['lsof', '-a', '-p', p, '-d', 'cwd', '-Fn'], capture_output=True, text=True).stdout]
def engines(s): return [p for p in subprocess.run(['pgrep', '-f', 'run %s/books.js' % s.bin], capture_output=True, text=True).stdout.split() if s.dir in subprocess.run(['lsof', '-a', '-p', p, '-d', 'cwd', '-Fn'], capture_output=True, text=True).stdout]
def whole(s, what):
    """What was painted bit by bit is the same as the page painted anew (the look goes to dark and back, that paints everything)."""
    s.rests(); a = s.page(); s.dark(); s.dark(); s.settled(.3); b = s.page(); bad = [y for y in range(H) if a[y * W:y * W + W] != b[y * W:y * W + W]]; ok(not bad, 'painted whole, %s: rows %s to %s differ' % (what, bad[:1], bad[-1:]))

def test_shelf():
    s = Books(BIN); s.open(); a = s.page(); same(s.state()['front'], 'books', 'the shelf is there')
    s.book('Two columns.pdf'); s.back(); b = s.page(); ok(b[216 * W:400 * W] != a[216 * W:400 * W], 'what he read last stands on top'); s.tap(400, s.row(0)); s.settled(); same(s.kept('Two columns.pdf').get('pages'), '6', 'and it is that book'); s.back()
    s.book('Networks 2.pdf'); s.back(); s.tap(400, s.row(1)); s.settled(); s.next(); s.back(); same(s.kept('Two columns.pdf')['page'], '1', 'the one before it comes second')
    over(s)

def test_new():
    def three(d): two(d); files.broken(d + '/Torn.pdf')
    s = Books(BIN, three); s.open()
    s.home(); files.article(s.docs + '/fresh.epub'); s.open(); s.book('fresh.epub'); same(s.saved('fresh.epub').get('title'), 'How a kernel starts', 'a new file is there when he comes back, and has its own title'); s.back()
    s.rests(); a = s.page(); s.book('Torn.pdf'); until(lambda: s.page()[216 * W:274 * W] != a[216 * W:274 * W] and s.page()[:190 * W] == a[:190 * W], 'a torn file: a line on the shelf says so'); same(s.saved('Torn.pdf'), {'marks': []}, 'and nothing is written about it')
    time.sleep(6.5); s.rests(); s.swipe(500, 500, 500, 1300, 300); ok(s.page() == a, 'the line goes by itself'); over(s)

def test_given():
    s = Books(BIN, two); s.open(); head = s.page()[:190 * W]; s.home(); os.makedirs(s.dir + '/open', exist_ok=True)
    def give(path): open(s.dir + '/open/books', 'w').write(path); s.open(); s.settled(.3)
    give(s.docs + '/Notes.pdf'); ok(s.saved('Notes.pdf').get('pages') and not os.path.exists(s.dir + '/open/books'), 'Files opens a book: it is there at once, and only once'); s.next(); a = s.page(); s.home(); s.open(); ok(s.page() == a, 'without a new file he comes back to where he was')
    s.home(); give(s.docs + '/A slides.pdf'); same(s.kept('Notes.pdf')['page'], '1', 'another file while he is in a book: his place there is kept'); ok(s.saved('A slides.pdf').get('pages'), 'and the other one is there')
    s.home(); give(s.docs + '/gone.pdf'); ok(s.state()['front'] == 'books' and s.page()[:190 * W] == head, 'one that is gone: the shelf'); over(s)

def test_delete():
    s = Books(BIN, two); s.open(); a = s.page(); s.hold(400, s.row(0)); m = s.page(); ok(m != a, 'holding a row opens its menu'); s.tap(400, 1300); ok(s.page() == a, 'a tap beside it puts it away')
    s.hold(400, s.row(0)); s.tap(400, s.row(0) + 390); ok(s.page() not in (a, m) and len(os.listdir(s.docs)) == 2, 'Delete asks first'); s.tap(660, s.row(0) + 250); ok(s.page() == a and len(os.listdir(s.docs)) == 2, 'Cancel')
    s.hold(400, s.row(0)); s.tap(400, s.row(0) + 390); s.tap(420, s.row(0) + 250); same(os.listdir(s.docs), ['Notes.pdf'], 'Remove'); i = open(s.trash + '/.index').read().rstrip('\n').split('\t'); same(i[2:], [s.docs, 'A slides.pdf'], 'the trash knows where it came from'); ok(os.path.getsize(s.trash + '/' + i[0]) > 5000, 'and has it whole')
    s.hold(400, s.row(0)); s.tap(400, s.row(0) + 200); s.settled(); same(s.saved('Notes.pdf').get('page'), '0', 'Open'); over(s)

def test_pages():
    s = Books(BIN, notes); s.open(); s.book('Notes.pdf'); p1 = s.page(); s.next(); s.settled(); p2 = s.page(); ok(p1 != p2, 'a tap on the right turns')
    stop(s, signal.SIGSTOP); s.tap(900, 700); p3 = s.page(); ok(p3 not in (p1, p2), 'the next page was drawn ahead: MuPDF is not needed for it'); stop(s, signal.SIGCONT); s.settled(); stop(s, signal.SIGSTOP); s.tap(100, 700); ok(s.page() == p2, 'the one before, too'); stop(s, signal.SIGCONT); s.settled()
    s.prev(); s.prev(); ok(s.saved('Notes.pdf')['page'] == '0', 'before the first page there is none')
    s.swipe(900, 700, 300, 700); s.swipe(300, 700, 900, 700); same(s.saved('Notes.pdf')['page'], '0', 'a swipe turns nothing')
    for i in range(6): s.say('down 900 700'); time.sleep(.06); s.say('up'); time.sleep(.1)
    s.settled(); same(s.saved('Notes.pdf')['page'], '6', 'six quick taps are six pages'); over(s)

def test_cut():
    s = Books(BIN, notes); s.open(); s.book('Notes.pdf'); s.settled(); p = [s.page()]
    for i in range(10): s.next(); p.append(s.page())
    ok(cols(p[1])[0] == cols(p[3])[0] == cols(p[5])[0], 'even pages begin at the same place: %s' % [cols(p[i])[0] for i in (1, 3, 5)]); ok(cols(p[2])[0] == cols(p[4])[0], 'odd ones, too')
    high = lambda q: rows(q[:60 * W], 0, W)[1] - rows(q[:60 * W], 0, W)[0]
    same([high(p[i]) for i in (2, 3, 5)], [high(p[1])] * 3, 'the letters are as large on every page, also on one with two lines'); ok(cols(p[1])[1] - cols(p[1])[0] > 760, 'and the margins are gone: %s' % (cols(p[1]),))
    a, b = cols(p[9], 700, 760); ok(a > 0 and b < W - 1 and b - a > 900 * high(p[9]) / high(p[1]), 'a figure that reaches into the margin is whole: %d to %d' % (a, b)); over(s)

def test_place():
    s = Books(BIN, two); s.open(); s.book('Notes.pdf'); [s.next() for i in range(3)]; a = s.page(); time.sleep(2.3); os.kill(s.pid('books')[0], signal.SIGKILL); until(lambda: not engines(s), 'when the app dies, MuPDF ends with it')
    s.rests(); s.open(); same(s.kept('Notes.pdf')['page'], '3', 'the place outlives the app'); s.tap(400, s.row(0)); s.settled(); ok(s.page() == a, 'the book is on top, and opens there'); s.back(); s.book('A slides.pdf'); s.next(); b = s.page(); s.home(); s.say('memory 1000'); until(lambda: not s.pid('books'), 'memory is short: the app is ended'); s.say('memory 900000')
    s.open(); s.settled(); ok(s.page() == b, 'he is back on the page he left'); s.back(); s.book('Notes.pdf'); ok(s.page() == a, 'each book has its own place'); s.next(); s.home(); s.say('end'); s.p.wait(8); s.start(); s.open(); s.settled(); same(s.kept('Notes.pdf')['page'], '4', 'after a restart of everything'); over(s)

def test_breaks():
    s = Books(BIN, notes); s.open(); s.book('Notes.pdf'); s.next(); a = s.page(); stop(s, signal.SIGKILL); s.next(); s.prev(); s.next(); s.settled(); ok(s.page() != a, 'MuPDF was killed: he reads on'); s.prev(); ok(s.page() == a, 'and back'); same(s.saved('Notes.pdf')['page'], '1', 'the place is right')
    s.home(); os.remove(s.docs + '/Notes.pdf'); s.open(); ok(s.state()['front'] == 'books', 'the file has gone meanwhile: the shelf'); over(s)

def test_menu():
    s = Books(BIN, slides); s.open(); s.book('A slides.pdf'); a = s.page(); s.tap(*MENU); m = s.page(); ok(m[:376 * W] != a[:376 * W] and m[400 * W:] == a[400 * W:], 'a tap in the middle opens the menu at the top'); s.tap(*MENU); ok(s.page() == a, 'and the next one closes it'); s.tap(*MENU)
    s.tap(536, 178); s.settled(); p = s.page(); ok(p[400 * W:] != a[400 * W:], 'the slider goes to another page, the menu stays'); s.swipe(536, 178, 1010, 178, 500, rest=.2); s.settled(); same(s.saved('A slides.pdf')['page'], '15', 'pulled to the end')
    s.tap(*RIBBON); same([m[0] for m in s.kept('A slides.pdf')['marks']], ['r'], 'the ribbon'); s.tap(*RIBBON); same(s.kept('A slides.pdf')['marks'], [], 'and away again')
    s.tap(890, 70); b = s.page(); s.tap(935, 216); ok(s.page()[500 * W:] != b[500 * W:], 'darker letters'); same(s.saved('A slides.pdf')['look'], '0 1', 'the file keeps that'); s.back(); s.tap(*MENU); s.tap(900, 700); s.tap(900, 700); s.tap(60, 70); time.sleep(.3); same(s.state()['front'], 'books', 'the end of the book is no accident'); over(s)

def more(d): two(d); files.slides(d + '/B slides.pdf', 720, 540)
def test_turned():
    s = Books(BIN, two); s.open(); s.book('A slides.pdf'); s.next(); s.rotate(); same(s.state()['turned'], '1', 'Rotate in the Control Panel lays the slide sideways'); p = s.page(); a, b = cols(p, 0, W, H); ok(b - a > 1370, 'and it fills the glass: %d to %d' % (a, b))
    s.tap(1300, 500); s.settled(.3); q = s.page(); ok(p != q, 'a tap on the right is the next slide'); s.tap(100, 500); s.settled(.3); ok(s.page() == p, 'on the left the one before'); s.tap(724, 500); ok(s.page()[:300 * H] != p[:300 * H], 'the menu as he holds it'); s.tap(724, 800)
    s.swipe(300, 462, 500, 462, 200, hold=.75); g = s.page(); ok(GREY in g[455 * H:470 * H], 'words are chosen there, too'); over(s)

def test_remembers():
    s = Books(BIN, more); s.open(); s.book('A slides.pdf'); s.next(); s.rotate(); p = s.page(); s.back(); s.side = False; same(s.state()['turned'], '0', 'the shelf is upright'); s.book('Notes.pdf'); same(s.state()['turned'], '0', 'a file with upright pages, too'); s.back()
    s.book('A slides.pdf'); s.side = True; same(s.state()['turned'], '1', 'the file remembers it'); ok(s.page() == p, 'the same slide'); s.back(); s.side = False; s.book('B slides.pdf'); same(s.state()['turned'], '1', 'and the next slides begin that way'); s.side = True; s.rotate(); same(s.state()['turned'], '0', 'upright again'); same(s.saved('B slides.pdf')['look'], '0 0', 'kept'); s.back(); s.book('A slides.pdf'); same(s.state()['turned'], '1', 'the other one stays as it was'); over(s)

def test_words():
    s = Books(BIN, notes, env={}); s.open(); s.book('Notes.pdf'); s.next(); a = s.page(); clip = lambda: open(s.dir + '/clip', 'rb').read().decode() if os.path.exists(s.dir + '/clip') else ''
    s.hold(548, 497); b = s.page(); ok(greys(b) > 600 and sum(x != y for x, y in zip(a[540 * W:900 * W], b[540 * W:900 * W])) > 9000, 'a word that is held turns grey, with a menu beside it'); s.tap(500, 1300); ok(s.page() == a, 'beside it: away')
    s.hold(548, 497); s.tap(500, 600); until(lambda: 'processor' in clip() or 'The' in clip(), 'Copy: %r' % clip()[:200]); c = clip(); ok('app Books' in c and 'title Notes' in c and 'from page 2' in c and 'touches memory' in c, 'with where it is from and what stands around it: %r' % c[:300]); time.sleep(1.8); s.rests(); ok(s.page() == a, '"Copied" goes by itself')
    s.say('down 300 607'); time.sleep(.75); seen = []
    for way in range(607, 670, 6), range(664, 606, -6):
        for y in way: s.say('move 500 %d' % y); time.sleep(.03)
        s.rests(); seen.append(greys(s.page()))
    ok(seen[0] > 20000 and seen[1] < 9000, 'the grey follows the finger, forward and back: %s' % seen); s.say('up'); s.rests(); s.tap(500, 1300)
    s.swipe(300, 600, 700, 660, 300, hold=.75); b = s.page(); ok(greys(b) > 20000, 'held and slid on: a passage'); whole(s, 'with a passage'); s.tap(520, 750); until(lambda: c != clip(), 'copied'); t = clip().split('\n\n', 1)[1].split('\n')[0]; ok(len(t.split()) > 15 and ' '.join(files.LOREM * 3).find(t) >= 0, 'whole words in their order: %r' % t)
    s.hold(200, 107); s.rests(); s.tap(200, 380); s.rests(); ok(s.page()[1300 * W:] != a[1300 * W:] and s.page()[100 * W:110 * W] != a[100 * W:110 * W], 'the dictionary opens in the other half, the word stays marked'); s.back(); ok(s.page() == a, 'back: away')
    s.tap(*MENU); s.tap(790, 70); s.type('pages'); s.rests(); s.key(ENTER); s.rests(); d = s.page(); s.tap(130, 180); s.rests(); s.back(); s.settled(.3); ok(d != a and s.page() == a, 'a word can be typed, too, and nothing stays behind'); over(s)

def marks(s): return s.kept('Notes.pdf')['marks']
def highlight(s, x0, y0, x1, y1): s.swipe(x0, y0, x1, y1, 300, hold=.75); s.tap(520, y1 + 275); s.rests()
def test_marks():
    s = Books(BIN, notes); s.open(); s.book('Notes.pdf'); s.next(); a = s.page()
    highlight(s, 300, 607, 700, 663); b = s.page(); ok(greys(b) > 20000 and len(marks(s)) == 1, 'a highlight stays on the page'); whole(s, 'with a highlight'); s.next(); s.prev(); ok(s.page() == b, 'also when he comes back to the page')
    s.tap(400, 635); m = s.page(); ok(m != b and greys(m) > 15000, 'a tap on it opens its menu'); s.tap(500, 940); s.rests(); same(marks(s), [], 'Remove takes it away'); ok(s.page() == a, 'and the page is clean')
    highlight(s, 300, 607, 700, 663); one = marks(s)[0][3]; highlight(s, 200, 663, 600, 690); same(len(marks(s)), 1, 'one that touches it joins it'); ok(marks(s)[0][3].startswith(one) and len(marks(s)[0][3]) > len(one) + 20, 'with all the words: %r' % marks(s)); over(s)

def test_notes():
    s = Books(BIN, notes); s.open(); s.book('Notes.pdf'); s.next(); a = s.page(); highlight(s, 300, 607, 700, 663)
    s.tap(400, 635); s.tap(500, 760); s.rests(); s.type('Ask'); s.rests(); s.back(); s.settled(.3); same(marks(s)[0][4], 'Ask', 'a note, kept when he goes back'); s.tap(400, 635); s.tap(500, 760); s.rests(); s.type('Again'); s.rests(); s.home(); os.kill(s.pid('books')[0], signal.SIGKILL); s.rests(); same(marks(s)[0][4], 'AskAgain', 'and also when he leaves in the middle of it'); s.open(); s.settled()
    s.next(); s.next(); s.tap(*MENU); s.tap(*RIBBON); s.tap(*MARKS); s.rests(); ok(s.page() != a, 'the list'); s.tap(400, s.row(0)); s.settled(.5); s.rests(); ok(greys(s.page()) > 15000, 'a tap goes to the highlight'); s.tap(*MENU); s.tap(*MARKS); s.rests(); s.hold(400, s.row(1)); s.tap(400, s.row(1) + 290); same([m[0] for m in marks(s)], ['h'], 'the bookmark is removed from the list')
    s.hold(400, s.row(0)); s.tap(400, s.row(0) + 290); same(len(marks(s)), 1, 'a highlight with a note: it asks'); s.tap(420, s.row(0) + 250); same(marks(s), [], 'then it goes'); s.back(); s.settled(.3); ok(greys(s.page()) == greys(a), 'from the page, too'); over(s)

def test_share():
    sys.path.insert(0, INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port); import keep
    s = Books(BIN, notes, env={'INK_LINE_PORT': str(port)}); s.open(); s.book('Notes.pdf'); s.next(); s.swipe(300, 607, 700, 663, 300, hold=.75); s.tap(500, 850); until(lambda: len(c.notes()) == 1, 'chosen words go to the computer', 8); t = ''.join(c.notes().values()); ok(t.startswith('# Notes\n') and '- source: page 2' in t and 'sure that it is asked' in t, 'with title and page: %r' % t); time.sleep(1.8); s.rests()
    s.swipe(300, 607, 700, 663, 300, hold=.75); s.tap(500, 940); s.rests(); s.next(); s.tap(*MENU); s.tap(*RIBBON); s.tap(*MARKS); s.rests(); time.sleep(1); s.tap(920, 119); until(lambda: any('**Page 2**\n\n> ' in v and '**Page 3**: bookmark' in v for v in c.notes().values()), 'all marks as Markdown: %r' % list(c.notes().values()), 8); s.back(); s.back(); s.rests(); time.sleep(1.8)
    s.hold(400, s.row(0)); s.tap(400, s.row(0) + 290); until(lambda: os.path.exists(c.files + '/Notes.pdf') and os.path.getsize(c.files + '/Notes.pdf') == os.path.getsize(s.docs + '/Notes.pdf'), 'a book as the file it is', 8); time.sleep(1.8); s.rests()
    a = s.page(); files.article(s.dir + '/new.epub'); keep.put(c.state, keep.FILE, 'From there.epub', open(s.dir + '/new.epub', 'rb').read()); c.line.wake(); until(lambda: os.path.exists(s.docs + '/From there.epub'), 'a new book comes', 8); time.sleep(.6); s.rests(); ok(s.page() != a, 'and appears on the shelf by itself'); c.end(); over(s)

def test_before():
    """What the Books of v1.0 kept is taken over, and not changed."""
    s = Books(BIN, two); path = s.docs + '/Notes.pdf'; h = 2166136261
    for b in path.encode(): h = ((h ^ b) * 16777619) & 0xffffffff
    text = 'If the page lies on the disk, the kernel starts to read it'; f = '%s/%08x' % (s.before, h); now = int(time.time()) - 5000
    def notes_file(*l): open(f + '.notes', 'w').write('# Inkwell highlights: h, place\ntitle Old title\nauthor \n' + ''.join('h\t%.9f\t%d\t%s\t%s\n' % x for x in l))
    open(f + '.txt', 'w').write('path %s\ntitle Old title\npage 7\npages 24\nem 30\nmode 0\npart 0\nopened %d\nscroll 0.000000\nppos %.17g\nmark 3\nmpos 0.125\nmark 1\n' % (path, now, 7 / 24)); notes_file((1.3 / 24, now, text, 'why?')); was = {n: open(s.before + '/' + n).read() for n in os.listdir(s.before)}
    s.open(); s.tap(400, s.row(0)); s.settled(); k = s.saved('Notes.pdf'); same(k.get('page'), '7', 'his place'); same([(m[0], m[3], m[4]) for m in k['marks']], [('r', '', ''), ('h', text, 'why?'), ('r', '', '')], 'highlights and bookmarks'); [s.prev() for i in range(6)]; p = s.page(); ok(greys(p) > 5000, 'the highlight is on its page: %d' % greys(p))
    y = next(y for y in range(H) if GREY in p[y * W:y * W + W]); s.tap(p.index(GREY, y * W) % W + 12, y + 12); s.rests(); s.back(); s.back(); s.rests()
    own = [n for n in os.listdir(s.own) if open(s.own + '/' + n).readline().strip() == 'path ' + path][0]; t = open(s.own + '/' + own).read().split('\n'); open(s.own + '/' + own, 'w').write('\n'.join(l for l in t if not l.startswith('h\t'))) # he removed it here
    s.home(); s.say('memory 1000'); until(lambda: not s.pid('books'), 'ended'); s.say('memory 900000'); s.open(); s.book('Notes.pdf'); same([m[0] for m in s.saved('Notes.pdf')['marks']], ['r', 'r'], 'what he removed does not come back'); same({n: open(s.before + '/' + n).read() for n in os.listdir(s.before)}, was, 'the old files are as they were')
    s.back(); notes_file((1.3 / 24, now, text, 'why?'), (.5, int(time.time()) + 5, 'lets another program run', '')); s.book('Notes.pdf'); same([m[3] for m in s.saved('Notes.pdf')['marks']], ['', '', 'lets another program run'], 'one that he made there later does come'); over(s)

def test_moved():
    s = Books(BIN, two); s.open(); s.book('Notes.pdf'); s.next(); s.tap(*MENU); s.tap(*RIBBON); s.home(); os.mkdir(s.docs + '/Course'); os.rename(s.docs + '/Notes.pdf', s.docs + '/Course/Renamed.pdf'); s.open(); s.rests(); k = s.kept('Course/Renamed.pdf'); same((k.get('page'), len(k['marks'])), ('1', 1), 'a book that was moved keeps its place and its marks'); over(s)

def test_locked():
    """The folder cannot be written: he hears of it, and does not lose the mark by leaving."""
    s = Books(BIN, notes); s.open(); s.book('Notes.pdf'); s.next(); s.settled(); time.sleep(2.3); os.chmod(s.own, 0o500); a = s.page(); s.swipe(300, 607, 700, 663, 300, hold=.75); s.tap(520, 940); s.rests(); ok(greys(s.page()) > 15000, 'the highlight is there'); b = s.page(); time.sleep(4.8); s.rests(); ok(s.page() != b, 'and a word says that it is not saved'); s.back(); s.rests(); ok(greys(s.page()) > 15000, 'he stays in the book'); os.chmod(s.own, 0o700); s.back(); s.rests(); same(len(s.kept('Notes.pdf')['marks']), 1, 'then it is saved'); over(s)

def test_dark():
    s = Books(BIN, slides); s.open(); s.book('A slides.pdf'); [s.next() for i in range(3)]; a = s.page(); s.dark(); s.settled(.3); p = s.page(); ok(p[10] == 0 and sum(p) < sum(a) / 2, 'a dark page'); box = lambda q: [q[y * W + 700:y * W + 970] for y in range(800, 960)]; ok(box(p) == box(a), 'a photo stays a photo'); ok(s.page('glass') != b'', 'shown'); s.next(); s.prev(); ok(s.page() == p, 'the same when he comes back'); s.dark(); s.settled(.3); ok(s.page() == a, 'light again: as it was'); over(s)

def kind(name, pages):
    s = Books(BIN); s.open(); s.book(name); a = s.page(); s.hold(500, 500); b = s.page(); s.tap(20, 1440); s.next(); c = s.page(); ok(a != b, 'in %s something happens when a word is held' % name); ok(c not in (a, b), '%s turns' % name); same(s.saved(name).get('pages'), pages, name); over(s)
def test_kind_epub(): kind('kernel-start.epub', '10')
def test_kind_text(): kind('plain.txt', '4')
def test_kind_scan(): kind('Old exam.pdf', '4')

few = threading.Semaphore(20)
def go(name, test):
    with few:
        t = time.time()
        try: test()
        except Exception as e: ok(False, ('%s: %r' % (name, e))[:300])
        print('%s: %.1f s' % (name[5:], time.time() - t), flush=True)
if not MUTOOL: print('no mutool: set MUTOOL, see test.sh\n1 checks, 1 failed'); sys.exit(1)
all_of_them = [threading.Thread(target=go, args=(n, t), name=n, daemon=True) for n, t in list(globals().items()) if n.startswith('test_') and ONLY in n]
for t in all_of_them: t.start()
end = time.time() + 200
for t in all_of_them:
    t.join(max(0, end - time.time()))
    if t.is_alive(): ok(False, 'it hangs: ' + t.name)
print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
