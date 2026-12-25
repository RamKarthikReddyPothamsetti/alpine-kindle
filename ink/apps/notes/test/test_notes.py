"""Notes as a whole: the real program in the real Ink, on a pretend screen (ink.py). Tests what he can rely on, not how it looks today.
   python3 test_notes.py FOLDER_WITH_THE_PROGRAMS [only THIS]      ends with "N checks, M failed" """
import glob, os, random, shutil, signal, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ink import *
BIN = os.path.abspath(sys.argv[1]); ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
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
THREE = [('a.txt', 'Alpha\nfirst line here\nsecond line'), ('b.txt', 'Beta\nbread and butter'), ('c.txt', 'Gamma\ncheese')]
ROW = lambda i: 214 + 184 * i + 90
def dark(p, x0, y0, x1, y1): return sum(p[y * W + x] < 128 for y in range(y0, y1) for x in range(x0, x1))
UNDO, REDO, TRASH, NEW = (384, 119), (474, 119), (920, 119), (880, 119)
GREY = b'\0\xff' * 15 # the ground of chosen words, in every second row
def top(s): return int(s.state()['top'])

def whole(s, what):
    """What was painted bit by bit is the same as the page painted anew (the look goes to dark and back, that paints everything)."""
    s.rests(); a = s.page(); s.dark(); s.dark(); b = s.page(); bad = [y for y in range(H) if a[y * W:y * W + W] != b[y * W:y * W + W]]; ok(not bad, 'painted whole, %s: rows %s to %s differ' % (what, bad[:1], bad[-1:]))

def test_typing():
    s = Sim(BIN, THREE); s.open(); s.tap(400, ROW(0)); a = s.page(); s.tap(900, 420) # behind the last word of the last row
    s.type('Xylo'); s.rests(); s.key(ENTER); s.type('more words'); s.rests(); ok(s.page() != a, 'what is typed is seen'); whole(s, 'after typing')
    s.key(DELETE); until(lambda: s.read('a.txt') == 'Alpha\nfirst line here\nsecond lineXylo\nmore word', 'it saves by itself: %r' % s.read('a.txt'))
    same(sorted(s.read()), ['a.txt', 'b.txt', 'c.txt'], 'and leaves no other file'); same([f for f in os.listdir(s.notes) if f[0] == '.'], [], 'nor a hidden one')
    s.tap(60, 320); s.type('Q'); s.back(); s.back(); same(s.read('a.txt').split('\n')[1], 'Qfirst line here', 'a tap puts the cursor there, and leaving saves')
    b = s.page(); s.tap(400, ROW(0)); s.back(); ok(s.page() == b, 'without a change nothing changes')
    s.tap(400, ROW(0)); s.tap(400, 700); keys = s.page(); s.tap(400, 320); ok(dark(s.page(), 780, 1230, 1040, 1300) > 9000, 'a tap into the text leaves the keys open'); whole(s, 'after the cursor went to another row'); s.back(); ok(dark(s.page(), 780, 1230, 1040, 1300) < 3000, 'back closes them'); s.tap(400, 320); ok(dark(s.page(), 780, 1230, 1040, 1300) > 9000, 'a tap into the text opens them again'); s.tap(560, 60); s.rests(); ok(dark(s.page(), 780, 1230, 1040, 1300) < 3000, 'a tap on the header, where nothing is, closes them'); s.tap(400, 320); s.rests(); ok(dark(s.page(), 780, 1230, 1040, 1300) > 9000, 'and the text opens them'); s.back()
    ok(s.state()['front'] == 'notes' and s.page() != b, 'and only them'); s.back(); ok(s.page() == b, 'the next one leaves the note'); s.back(); same(s.state()['front'], 'home', 'and then Notes'); over(s)

def test_title():
    s = Sim(BIN, THREE); s.open(); s.tap(*NEW); s.type('My plan'); s.rests(); s.key(ENTER); s.type('begins'); s.rests(); s.back(); s.back()
    new = [f for f in s.read() if f.startswith('note-')]; same(len(new), 1, 'one new note'); same(s.read(new[0]), 'My plan\nbegins', 'title and text')
    s.tap(*NEW); s.back(); s.back(); same(len(s.read()), 4, 'an empty one is no note')
    s.tap(400, ROW(0)); s.tap(900, 250); s.type('s'); s.rests(); s.back(); s.back(); same(s.read(new[0]), 'My plans\nbegins', 'a title is changed in place')
    s.tap(400, ROW(0)); s.tap(60, 320); s.key(DELETE); s.type('!'); s.rests(); s.back(); s.back(); same(s.read(new[0]), 'My plans!\nbegins', 'delete at the start of the text goes up into the title')
    s.write('long.txt', 'x' * 118 + '\nbody', time.time() + 5); s.home(); s.open(); s.tap(400, ROW(0)); s.tap(1000, 330); a = s.page(); s.type('abc'); s.rests(); s.back(); s.back()
    ok(s.read('long.txt').split('\n')[1] == 'body', 'a full title takes nothing more, and the text is whole'); ok(len(s.read('long.txt').split('\n')[0]) == 118, 'and keeps what it had')
    over(s)

def test_marking():
    s = Sim(BIN, THREE); s.open(); s.tap(400, ROW(0)); a = s.page()
    s.swipe(180, 325, 260, 330, 200, hold=.75); m = s.page(); ok(m != a and GREY in m[303 * W:309 * W], 'held and slid: words are marked, with a menu'); whole(s, 'with a menu')
    s.tap(100, 440); until(lambda: os.path.exists(s.own + '/clip'), 'copied'); time.sleep(1.8); s.rests(); b = s.page(); ok(GREY not in b[230 * W:], '"Copied" goes away by itself, and the mark too')
    ok(b'\n\nline here\n' in open(s.own + '/clip', 'rb').read(), 'the words he meant: %r' % open(s.own + '/clip', 'rb').read()[:200])
    s.hold(80, 325); s.tap(230, 440); until(lambda: s.read('a.txt') == 'Alpha\n line here\nsecond line', 'cut: %r' % s.read('a.txt'))
    s.tap(900, 380); s.hold(500, 700); s.tap(90, 700 - 60) # the menu for an empty place stands at the cursor
    s.tap(*UNDO); until(lambda: s.read('a.txt').startswith('Alpha\nfirst line here\nsecond line'), 'undo brings the cut words back: %r' % s.read('a.txt'))
    s.tap(*REDO); until(lambda: s.read('a.txt').startswith('Alpha\n line here'), 'redo takes them again'); over(s)

def test_paste():
    s = Sim(BIN, THREE); s.open(); s.tap(400, ROW(0)); s.hold(80, 325); s.tap(100, 440); s.back(); s.tap(400, ROW(1)); s.hold(80, 325)
    s.tap(370, 440); until(lambda: s.read('b.txt') == 'Beta\nfirst and butter', 'copied in one note, pasted over words in another: %r' % s.read('b.txt')); s.end()
    s = Sim(BIN, THREE); s.open(); s.tap(400, ROW(0)); s.hold(80, 325); s.tap(100, 440); time.sleep(.3); s.home(); os.kill(s.pid()[0], signal.SIGKILL); time.sleep(.4)
    s.rests(); s.open(); s.rests(); s.hold(80, 325); s.tap(370, 440); s.back(); s.back(); s.back(); ok(s.read('a.txt').count('first') == 1 and s.read('a.txt').startswith('Alpha\nfirst line'), 'and it outlives the app: %r' % s.read('a.txt')); over(s)

def test_share():
    sys.path.insert(0, INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port)
    s = Sim(BIN, THREE, env={'INK_LINE_PORT': str(port)}); s.open(); s.tap(400, ROW(0)); s.swipe(180, 325, 260, 330, 200, hold=.75); s.tap(500, 440)
    texts = lambda: sorted(v.split('- kind: text\n- app: Notes\n- time: ')[-1][16:] + '|' + v.split('\n')[0] for v in c.notes().values())
    until(lambda: texts() == ['\n\n---\n\nline here\n|# Alpha'], 'marked words go to the computer: %r' % texts(), 8); time.sleep(1.8); s.rests()
    s.hold(80, 325); s.tap(100, 440); until(lambda: c.board == b'first', 'what he copies is on its clipboard: %r' % c.board)
    c.copy('from the computer'); until(lambda: os.path.exists(s.dir + '/line/clip'), 'and the other way', 8); time.sleep(.5); s.back(); s.tap(400, ROW(1)); s.hold(80, 325); s.tap(370, 440); until(lambda: s.read('b.txt') == 'Beta\nfrom the computer and butter', 'pasted: %r' % s.read('b.txt')); s.back(); same(s.state()['front'], 'notes', 'back in the list')
    s.hold(400, ROW(1)); s.tap(400, ROW(2)); s.tap(730, 119); until(lambda: len(c.notes()) == 3, 'two chosen notes: %s' % list(c.notes()), 8); ok('\n\n---\n\ncheese\n|# Gamma' in texts(), 'whole, the title above: %r' % texts()); time.sleep(1.8); s.rests()
    s.write('long.txt', 'Long\n' + 'words and words\n' * 9000, time.time() + 5); s.home(); s.open(); s.swipe(900, ROW(0), 500, ROW(0)); s.tap(714, ROW(0)); until(lambda: os.path.exists(c.files + '/Long.txt') and os.path.getsize(c.files + '/Long.txt') == 144005, 'a very long one as a file', 8)
    c.end(); over(s)

def test_send():
    """Two fingers up: the whole note as it stands, and what of it he saw."""
    sys.path.insert(0, INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port)
    rows = ['row %d of \u0c24\u0c46 "it"' % i for i in range(20000)]; s = Sim(BIN, (('long.txt', 'A/long "one"\n' + '\n'.join(rows)), ('empty.txt', '')), env={'INK_LINE_PORT': str(port)}); s.open(); s.tap(400, ROW(0)); s.swipe(500, 1200, 500, 500, 200); s.rests(); a = s.page()
    note, p = c.sent(s); seen, text = note.split('## On the screen\n\n')[1].split('\n\n## The whole text\n\n'); ok(note.startswith('# A/long "one"\n') and '- source: %s/long.txt\n' % s.notes in note, 'title and path: %r' % note[:200]); ok(text == '\n'.join(rows) + '\n', 'half a megabyte, whole'); ok(p[2] == a, 'the picture')
    seen = seen.split('\n'); first = rows.index(seen[1]); ok(5 < first < 60 and 12 < len(seen) < 32 and seen[1:-1] == rows[first:first + len(seen) - 2], 'what he saw: %r' % seen); s.tap(400, 700); s.type('not saved yet '); note, p = c.sent(s); ok('not saved yet' in note, 'also what he typed just now')
    s.back(); s.back(); s.rests(); note, p = c.sent(s); ok('# Notes\n' in note and 'only the picture' in note, 'the list: its picture: %r' % note[:200]); s.tap(400, ROW(1)); note, p = c.sent(s); ok('- app: Notes' in note and 'only the picture' in note, 'an empty note: %r' % note); c.end(); over(s)

def test_ask():
    sys.path.insert(0, INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port, claude=True)
    s = Sim(BIN, THREE, env={'INK_LINE_PORT': str(port)}); s.open(); s.tap(400, ROW(0)); a = s.page(); s.swipe(180, 325, 260, 330, 200, hold=.75); s.tap(360, 440); s.rests(); ok(s.state()['sheet'] == '1', 'Ask in the menu opens the sheet'); s.tap(210, 290)
    until(lambda: any(t[0] == 'sent' for t in c.told), 'Explain is answered', 12); t = c.asked()[0]; ok('<passage>\nline here\n</passage>' in t['text'] and 'I am reading: Alpha' in t['text'] and len(t['pictures']) == 1, 'the words, the note and a picture go along: %r' % t['text'][:300])
    s.rests(); s.tap(500, 1300); ok(s.read('a.txt').startswith('Alpha\nfirst line here'), 'the note is as it was'); c.end(); over(s)

def test_computer_keys():
    """The keyboard of his computer: letters, the menu's words by their Cmd, and the keys ours does not have."""
    sys.path.insert(0, INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port)
    s = Sim(BIN, THREE, env={'INK_LINE_PORT': str(port)}); until(lambda: c.heard[-1:] == [(1, 5, b'\1')], 'the computer is there', 8); s.open(); s.tap(400, ROW(0)); now = lambda: s.read('a.txt'); first = now(); body = first.split('\n', 1)[1]
    def keys(*names): [c.types(key=k) for k in names]
    c.types('Q'); until(lambda: now().count('Q') == 1, 'he writes without ever touching the page: %r' % now()); keys('Cmd+z'); until(lambda: now() == first, 'Cmd+Z takes it back: %r' % now()); keys('Cmd+Shift+z'); until(lambda: now().count('Q') == 1, 'and Shift brings it again'); keys('Cmd+z')
    keys('Cmd+Up', 'Alt+Right'); c.types('+'); until(lambda: now() == first.replace('first', 'first+', 1), 'to the start and one word on: %r' % now()); keys('Backspace', 'Alt+Backspace'); until(lambda: now() == first.replace('first', '', 1), 'Option deletes a word: %r' % now())
    keys('Cmd+z', 'Cmd+z', 'Cmd+z'); until(lambda: now() == first, 'all of it back: %r' % now())
    keys('Cmd+a', 'Cmd+c'); until(lambda: c.board.decode() == body.rstrip('\n') or c.board.decode() == body, 'all of it copied, and on the clipboard there: %r' % c.board); keys('Cmd+Down', 'Enter', 'Cmd+v'); until(lambda: now().count('first') == 2, 'pasted at the end: %r' % now())
    keys('Cmd+a', 'Cmd+x'); until(lambda: now().strip() == 'Alpha', 'cut: %r' % now()); c.types(paste='from there\nand more'); until(lambda: now().endswith('from there\nand more'), 'what he pastes there comes over: %r' % now()); keys('Cmd+z'); until(lambda: now().strip() == 'Alpha', 'as one step'); keys('Cmd+Shift+z')
    keys('Cmd+Up', 'Backspace'); c.types('!'); keys('Tab', 'F5', 'Alt+x'); until(lambda: now().startswith('Alpha!\nfrom'), 'from the text back into the title: %r' % now()); keys('Shift+Enter'); c.types('>'); until(lambda: now().startswith('Alpha!\n>from'), 'and on: %r' % now())
    c.types(paste='row\n' * 200); until(lambda: now().count('row') == 200, 'a long one'); s.rests(); low = int(s.state()['top']); keys('PageUp'); s.rests(); up = int(s.state()['top']); ok(low - up > 700, 'PageUp: %d %d' % (low, up)); keys('PageDown'); s.rests(); same(int(s.state()['top']), low, 'PageDown')
    s.back(); a = now(); c.types('zz'); keys('Cmd+a', 'Backspace'); time.sleep(.5); ok(now() == a and len(s.read()) == 3, 'in the list the keys do nothing'); c.end(); over(s)

def test_undo():
    s = Sim(BIN, [('a.txt', 'T\nx')]); s.open(); s.tap(400, ROW(0)); s.tap(900, 320); s.type(' one'); s.type(' two'); s.rests(); s.tap(900, 250); s.type('itle'); s.rests(); s.tap(900, 320); s.type(' three'); s.rests()
    now = lambda: s.read('a.txt'); until(lambda: now() == 'Title\nxonetwothree', 'typed in both: %r' % now())
    for want in ('Title\nxonetwo', 'T\nxonetwo'): s.tap(*UNDO); until(lambda: now() == want, 'undo goes over title and text, the last first: %r, not %r' % (now(), want))
    for i in range(4): s.tap(*UNDO)
    until(lambda: now() == 'T\nx', 'back to the beginning: %r' % now()); a = s.page(); s.tap(*UNDO); ok(s.page() == a, 'and no further')
    for i in range(6): s.tap(*REDO)
    until(lambda: now() == 'Title\nxonetwothree', 'and all of it again: %r' % now()); over(s)

def test_list():
    s = Sim(BIN, THREE); s.open(); a = s.page(); s.swipe(900, ROW(1), 500, ROW(1) + 5); p = s.page(); ok(p[214 * W:396 * W] == a[214 * W:396 * W] and p[584 * W:] == a[584 * W:] and p != a, 'a row swiped to the left shows its tools, and only that row')
    s.tap(400, ROW(0)); ok(s.page() == a, 'a tap elsewhere puts them away, and opens nothing')
    s.swipe(1068, ROW(1), 600, ROW(1)); ok(s.page() == p, 'it may begin at the right edge'); s.swipe(300, ROW(1), 700, ROW(1)); ok(s.page() == a, 'back to the right: away')
    s.swipe(900, ROW(1), 500, ROW(1)); s.tap(920, ROW(1)); ok(s.page() != p and len(s.read()) == 3, 'delete asks first'); s.tap(660, ROW(1) + 260); same(len(s.read()), 3, 'Cancel'); ok(s.page() == a, 'as before')
    s.swipe(900, ROW(1), 500, ROW(1)); s.tap(920, ROW(1)); s.tap(420, ROW(1) + 260); same(sorted(s.read()), ['a.txt', 'c.txt'], 'Remove'); i = open(s.trash + '/.index').read().rstrip('\n').split('\t')
    same(i[2:], [s.notes, 'b.txt'], 'the trash knows where it came from'); same(open(s.trash + '/' + i[0]).read(), THREE[1][1], 'and has it whole')
    s.hold(400, ROW(0)); p = s.page(); ok(p != a and s.state()['front'] == 'notes', 'holding a row begins choosing'); s.tap(400, ROW(1)); ok(s.page() != p, 'a tap chooses one more'); s.tap(400, ROW(1)); ok(s.page() == p, 'or not'); s.back(); s.hold(400, ROW(0)); s.tap(400, ROW(1))
    whole(s, 'while choosing'); s.tap(*TRASH); whole(s, 'while it asks'); s.tap(700, 330); same(s.read(), {}, 'both go'); same(len(open(s.trash + '/.index').read().splitlines()), 3, 'the list of the trash grows'); ok(s.state()['front'] == 'notes', 'the empty list is there'); over(s)

def test_trash_open():
    s = Sim(BIN, THREE); os.mkdir(s.trash); open(s.trash + '/.index', 'w').write('t-1-1\t1\t/x\told%25.txt'); open(s.trash + '/t-1-1', 'w').write('old'); s.open(); s.tap(400, ROW(0)); s.tap(900, 420); s.type('zz'); s.tap(*TRASH); s.tap(700, 330)
    same(sorted(s.read()), ['b.txt', 'c.txt'], 'the open note goes to the trash'); l = open(s.trash + '/.index').read().splitlines(); same(l[0], 't-1-1\t1\t/x\told%25.txt', 'what lay there stays'); ok(open(s.trash + '/' + l[1].split('\t')[0]).read().endswith('linezz'), 'with the last letters he typed'); over(s)

def test_disk():
    """A drive with FAT, like the Kindle's, so full that nothing goes in any more."""
    d = tempfile.mkdtemp(prefix='full'); m = d + '/m'; os.mkdir(m)
    if subprocess.run(['hdiutil', 'create', '-size', '2m', '-fs', 'MS-DOS FAT12', '-layout', 'NONE', '-volname', 'NOTES', '-ov', d + '/d.dmg'], capture_output=True).returncode or subprocess.run(['hdiutil', 'attach', '-nobrowse', '-mountpoint', m, d + '/d.dmg'], capture_output=True).returncode: ok(False, 'no small drive for the test'); return
    try:
        os.mkdir(m + '/n'); s = Sim(BIN, [('a.txt', 'Alpha\nhere')], dir=m + '/n'); s.open(); s.tap(400, ROW(0)); s.tap(900, 320)
        def fill():
            for size in (65536, 4096, 512):
                try:
                    with open(m + '/fill%d' % size, 'wb', 0) as f:
                        while True: f.write(b'x' * size)
                except OSError: pass
        fill(); a = s.page(); s.type('safe'); copies = lambda: [open(f).read() for f in glob.glob(s.own + '/keep-*/*.txt')]
        until(lambda: copies() == ['Alpha\nheresafe'], 'the drive is full: a copy on the system disk: %r' % copies()); s.rests(); same(s.read('a.txt'), 'Alpha\nhere', 'the old note is whole'); ok(dark(s.page(), 56, 222, 900, 265) > 900, 'and he is told')
        s.type('r'); until(lambda: copies() == ['Alpha\nheresafer'], 'one copy, always the newest: %r' % copies())
        s.back(); s.back(); ok(copies() == ['Alpha\nheresafer'], 'he may leave: it waits'); ok(dark(s.page(), 56, 222, 900, 265) > 900, 'the list says so')
        for f in glob.glob(m + '/fill*'): os.unlink(f)
        s.home(); s.open(); same(sorted(s.read().values()), ['Alpha\nhere', 'Alpha\nheresafer'], 'there is room again: it is a note, beside the old one'); same(copies(), [], 'and no copy any more'); over(s)
    finally: subprocess.run(['hdiutil', 'detach', '-force', m], capture_output=True); shutil.rmtree(d, ignore_errors=True)

def test_nowhere():
    s = Sim(BIN, THREE); os.symlink('/dev/null/x', s.own); s.open(); s.tap(400, ROW(0)); s.tap(900, 420); os.chmod(s.notes, 0o555); s.type('gold'); time.sleep(2.4); s.back(); s.back(); s.back(); a = s.page()
    s.home(); os.chmod(s.notes, 0o755); s.open(); s.back(); s.back(); ok(s.read('a.txt').endswith('linegold'), 'neither drive takes anything: he stays in the note, and nothing is lost: %r' % s.read('a.txt')); over(s)

def test_other():
    s = Sim(BIN, THREE); s.open(); s.tap(400, ROW(0)); s.tap(900, 420); s.type('mine'); s.write('a.txt', 'Alpha\ntheirs'); until(lambda: len(s.read()) == 4, 'both are kept'); same(sorted(v for k, v in s.read().items() if k[0] == 'a'), ['Alpha\nfirst line here\nsecond linemine', 'Alpha\ntheirs'], 'word for word')
    s.type('2'); s.back(); s.back(); same(sorted(v for k, v in s.read().items() if k[0] == 'a'), ['Alpha\nfirst line here\nsecond linemine2', 'Alpha\ntheirs'], 'he goes on in his own')
    s.tap(400, ROW(3)); s.home(); s.write('c.txt', 'Gamma\nbrie and stilton'); a = s.read(); s.open(); s.tap(900, 320); s.type('ok'); s.back(); s.back(); same(s.read('c.txt'), 'Gamma\nbrie and stiltonok', 'changed while he was away: he sees the new text'); same(len(s.read()), 4, 'and no second one'); over(s)

def test_kill():
    """kill -9 at any moment, while he types without a pause: what is older than 2 seconds is there, and the file is never half."""
    s = Sim(BIN, [('a.txt', 'Diary\n')]); s.open(); s.rests()
    for turn in range(3):
        s.tap(400, ROW(0)) if turn == 0 else None
        s.tap(900, 1400 if turn == 0 else 320); before = s.read('a.txt'); times = []; i = 0; end = time.time() + 2.6 + random.random() * 2
        while time.time() < end: w = '%d%c' % (turn, 97 + i % 26); s.type(w); times.append((time.time(), w)); i += 1; time.sleep(.03)
        dead = time.time(); os.kill(s.pid()[0], signal.SIGKILL); time.sleep(.5); got = s.read('a.txt'); had = ''.join(w for t, w in times if t < dead - 2.3)
        ok(got.startswith('Diary\n') and had in got and len(had) > 10, 'killed: at most the last 2 seconds are missing: %d of %d letters there' % (len(got) - len(before), 2 * i)); same([f for f in s.read() if f != 'a.txt'], [], 'no other note'); s.rests(); s.open(); s.rests()
        if turn < 3 and s.state()['front'] == 'notes': s.tap(400, ROW(0))
    s.end()

def test_soak():
    s = Sim(BIN, [('a.txt', 'Soak\n' + ' '.join('word%d' % i for i in range(60)))]); r = random.Random(5); s.open(); s.tap(400, ROW(0)); s.tap(400, 500)
    for turn in range(3):
        for i in range(14):
            k = r.randrange(9)
            if k < 3: s.type(r.choice(['a', 'long words come here', 'x y z', 'W']))
            elif k == 3: s.key(ENTER)
            elif k == 4: s.key(DELETE)
            elif k == 5: s.tap(r.randrange(60, 1000), r.randrange(230, 820))
            elif k == 6: s.tap(*r.choice([UNDO, UNDO, REDO]))
            elif k == 7: s.swipe(r.randrange(60, 900), r.randrange(230, 700), r.randrange(60, 900), r.randrange(230, 820), 200, hold=.75)
            else: s.swipe(500, 700, 500, r.choice([400, 820]), 150)
        whole(s, 'soak %d' % turn)
    over(s)

def test_place():
    s = Sim(BIN, [('n%d.txt' % i, 'Note %d\n' % i + '\n'.join('row %d of it' % k for k in range(200))) for i in range(3)]); s.open(); s.tap(400, ROW(1)); s.swipe(500, 1200, 500, 500, 200); s.rests(); s.tap(130, 600); s.swipe(500, 700, 500, 500, 300, rest=.3); st = top(s); a = s.page(); ok(st > 300, 'scrolled: %d' % st)
    s.home(); s.say('memory 1000'); until(lambda: not s.pid(), 'memory is short: the app is ended'); s.say('memory 900000'); s.open(); same(top(s), st, 'back at its place'); ok(sum(x != y for x, y in zip(s.page(), a)) < 12, 'the same note, place, cursor and keys')
    s.type('HERE'); s.back(); s.back(); ok('HERE' in s.read('n1.txt') and not s.read('n1.txt').endswith('HERE'), 'he types on where he was'); over(s)

def test_follow():
    s = Sim(BIN, [('a.txt', 'Long\nx')]); s.open(); s.tap(400, ROW(0)); s.tap(900, 320)
    for i in range(16): s.key(ENTER); s.type('line%d' % i)
    s.rests(); whole(s, 'after many new rows'); ok(top(s) > 100, 'the page goes along with the cursor'); p = s.page(); ok(dark(p, 56, 300, 300, 840) > 1500, 'and he sees what he writes')
    s.back(); s.back(); same(s.read('a.txt'), 'Long\nx' + ''.join('\nline%d' % i for i in range(16)), 'every row is there')
    s.tap(400, ROW(0)); s.tap(900, 250); s.type('er'); t = s.read(); s.swipe(490, 1266, 490, 1330, 300, hold=.6, rest=.2); s.type('DOWN'); s.back(); s.back(); a = s.read('a.txt'); ok('DOWN' in a and 'DOWN' not in a.split('\n')[0], 'the space bar leads from the title down into the text: %r' % a[:60]); over(s)

def test_dark():
    s = Sim(BIN, THREE); s.open(); s.tap(400, ROW(0)); s.tap(900, 420); s.swipe(180, 325, 260, 330, 200, hold=.75); a = s.page(); s.dark(); p = s.page(); ok(sum(p) < sum(a) / 3, 'dark'); ok(sum(25 < p[y * W + 140:y * W + 270].count(255) < 100 for y in range(300, 360)) > 20, 'what is marked stays marked'); ok(s.on_glass(), 'and the display has just that')
    s.dark(); time.sleep(.3); ok(s.page() == a, 'light again: as it was'); over(s)

def test_many():
    s = Sim(BIN, [('n%03d.txt' % i, 'Note number %d\nwith a line' % i) for i in range(500)]); s.open(); s.home(); t = time.time(); s.open(); ok(time.time() - t < 4, '500 notes: %.1f s' % (time.time() - t)); a = s.page()
    for i in range(3): s.swipe(500, 1300, 500, 200, 60)
    ok(top(s) > 3000, 'the list scrolls'); st = top(s); s.tap(400, 700); s.back(); same(top(s), st, 'back from a note: the same place'); s.hold(400, 700); s.tap(400, 900); s.tap(*TRASH); s.tap(700, 330); same(len(s.read()), 498, 'two of 500 are gone'); same(top(s), st, 'and he is where he was'); over(s)

def test_strange():
    raw = bytes([65, 10, 0xFF, 0xC3, 9, 66, 0xE2, 0x82, 10]) + 'नमस्ते é 👋🏽'.encode() + b'\r\nend'; s = Sim(BIN, [('a.txt', raw), ('big.txt', 'Big\n' + 'words and words\n' * 80000), ('odd name; $(x) %d.txt', '')]); s.open()
    s.tap(400, ROW(0)); s.tap(60, 320); s.type('Z'); s.back(); s.back(); same(open(s.notes + '/a.txt', 'rb').read(), raw[:2] + b'Z' + raw[2:], 'strange bytes stay as they are'); size = os.path.getsize(s.notes + '/big.txt')
    s.tap(400, ROW(1)); s.tap(400, 500); s.type('no'); s.rests(); s.back(); same(os.path.getsize(s.notes + '/big.txt'), size, 'one that is too long is only shown')
    s.tap(400, ROW(2)); s.tap(400, 500); s.type('yes'); s.home(); s.say('memory 1000'); until(lambda: not s.pid(), 'ended'); s.say('memory 900000'); s.open(); s.type('too'); s.back(); s.back(); same(s.read('odd name; $(x) %d.txt'), '\nyestoo', 'an odd name, also when it comes back'); over(s)

def run(name, test):
    t = time.time()
    try: test()
    except Exception as e: ok(False, ('%s: %r' % (name, e))[:300])
    print('%s: %.1f s' % (name[5:], time.time() - t), flush=True)
all_of_them = [threading.Thread(target=run, args=(n, t), name=n, daemon=True) for n, t in list(globals().items()) if n.startswith('test_') and ONLY in n]
for t in all_of_them: t.start()
end = time.time() + 100
for t in all_of_them:
    t.join(max(0, end - time.time()))
    if t.is_alive(): ok(False, 'it hangs: ' + t.name)
print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
