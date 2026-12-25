"""An app turned a quarter, and back: python3 turned.py APP PROGRAM. The program is the real app with stand.c in the place of Ink (check.sh builds it).
For every page of the app: it fills the turned page, nothing lies beside it, his place is kept, and turned back it is dot for dot the page it was.
APP_left: what is left when something comes between: a file that cannot be read or written, the dark look, a line that breaks, two things at once."""
import os, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '../../..')
W, H = 1072, 1448
checks = failed = 0
KEEP = os.environ.get('KEEP')
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)

class Page:
    def __init__(self, path):
        raw = open(path, 'rb').read(); head, self.dots = raw.split(b'\n', 1); self.w, self.h = map(int, head.split()[1:3])
    def keep(self, path): open(path, 'wb').write(b'P5 %d %d 255\n' % (self.w, self.h) + self.dots)   # KEEP=FILE: a picture to look at
    def __eq__(self, other): return (self.w, self.dots) == (other.w, other.dots)
    def row(self, y, x0=0, x1=None): return self.dots[y * self.w + x0:y * self.w + (x1 or self.w)]
    def dark(self, x0, y0, x1, y1): return sum(sum(v < 128 for v in self.row(y, x0, x1)) for y in range(y0, y1))
    def reach(self, y0=0, y1=None): """the first and the last column with ink in these rows, and the last row"""; rows = [self.row(y) for y in range(y0, y1 or self.h)]; cols = [x for x in range(self.w) if any(r[x] < 128 for r in rows)]; return (cols[0], cols[-1]) if cols else (0, 0)

class App:
    def __init__(self, program, **env):
        self.dir = tempfile.mkdtemp(prefix='turned'); self.n = 0
        self.err = open(self.dir + '/err', 'w+')
        self.p = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, bufsize=1, cwd=self.dir,
                                  env=dict(os.environ, TZ='UTC', INK_FONTS=os.environ.get('INK_FONTS', ROOT + '/third_party/inkwell-1.2.0/fonts'), **{k: v.replace('DIR', self.dir) for k, v in env.items()}))
    def write(self, name, words, age=0):
        path = self.dir + '/' + name; os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(words if isinstance(words, bytes) else words.encode())
        when = 1766000000 - age; os.utime(path, (when, when)); return path # long ago: "today" would be another word tomorrow
    def say(self, line):
        self.p.stdin.write(line + '\n'); got = self.p.stdout.readline().strip()
        if not got or got[0] == '?': raise EOFError('%s: %s %s' % (line, got, open(self.dir + '/err').read()[-2500:]))
        return got
    def do(self, *lines):
        for l in lines: self.say(l)
        return self
    def tap(self, x, y): self.say('tap %d %d' % (x, y)); return self
    def state(self):
        words = self.say('state').split(' why='); s = dict(w.split('=', 1) for w in words[0].split()); s = {k: int(v) if v.lstrip('-').isdigit() else v for k, v in s.items()}; s['why'] = words[1]; return s
    def page(self): self.n += 1; path = '%s/%d.pgm' % (self.dir, self.n); self.say('page ' + path); return Page(path)
    def end(self):
        s = self.state(); ok(not s['bad'], 'never beside the page: %s (%s times)' % (s['why'], s['bad']))
        self.p.stdin.write('end\n'); self.p.stdin.close(); code = self.p.wait(10); ok(code == 0, 'it ends well: %s' % open(self.dir + '/err').read()[-2500:]); shutil.rmtree(self.dir, ignore_errors=True)

def first_word(a, name, first, step, tries=8):
    """For a text where a line may begin anywhere: the first whole word at the top upright stands in the same rows of the turned page, wherever in its line."""
    good = 0
    for i in range(tries):
        a.do('turn 0', 'go %d' % (first + i * step), 'wait 60'); p = a.page(); a.do('turn 1', 'wait 60'); q = a.page(); y = 0
        while any(v < 128 for v in p.row(y)): y += 1
        while not any(v < 128 for v in p.row(y)): y += 1
        rows = range(y, y + 30); ink = [x for x in range(W) if any(p.row(r)[x] < 128 for r in rows)]; x0 = ink[0]; x1 = next(x for x, z in zip(ink, ink[1:]) if z - x > 7) + 1
        r0 = max(rows, key=lambda r: p.dark(x0, r, x1, r + 1)); at = q.row(r0).find(p.row(r0, x0, x1))
        while at >= 0 and not all(q.row(r, at, at + x1 - x0) == p.row(r, x0, x1) for r in rows): at = q.row(r0).find(p.row(r0, x0, x1), at + 1)
        good += at >= 0
    a.say('turn 0'); ok(good == tries, '%s: the first word stays at the top (%d of %d times)' % (name, good, tries))

def turns(a, name, place=True, back=True, wide=True):
    """Turned: the page and its paper are as wide as they should be, something reaches into the part that is new. Turned back: the same dots. Gives the turned page."""
    was, p = a.state(), a.page(); a.say('turn 1'); s, q = a.state(), a.page()
    ok((q.w, q.h) == (H, W), '%s: turned it is %d x %d' % (name, q.w, q.h)); ok(not was['high'] or (s['wide'] == H and s['y'] + s['high'] <= W), '%s: the paper fills the turned page: %s' % (name, s)); ok(not wide or q.reach()[1] > W, '%s: it uses the width: %s' % (name, q.reach(),))
    a.say('turn 0'); b = a.state()
    if place: ok(b['place'] == was['place'], '%s: turned back, his place is %d, not %d' % (name, b['place'], was['place']))
    if back: ok(a.page() == p, '%s: turned back it is the page it was' % name)
    return q

def stays(a, name, *what):
    """The app lays its list anew (`what`) while his finger moves it, and the app knows only where it was: it stays under his finger."""
    a.do('go 100', 'runs 250', *what); ok(a.state()['place'] == 250, '%s does not jump back under his finger: %s' % (name, a.state()))

def same_words(a, name, first, step, left, tall, tries=9):
    """The words at the top stay there: where a paragraph begins at the top, its first words are the same dots, only further to the right. `left`: how far."""
    found = moved = 0
    for i in range(tries): # one of a few rows is the first of its paragraph
        a.say('turn 0'); a.say('go %d' % (first + i * step)); s, p = a.state(), a.page(); a.say('turn 1'); t, q = a.state(), a.page(); y = s['y']
        found += all(p.row(y + r, 56, 700) == q.row(y + r, 56 + left, 700 + left) for r in range(tall)) and p.dark(56, y, 700, y + tall) > 200; moved += s['place'] != t['place']
    a.say('turn 0'); ok(found >= tries // 4 and moved, '%s: the same words are at the top (%d of %d rows begin a paragraph; %d lie elsewhere on the turned paper)' % (name, found, tries, moved))

LONG = ''.join('Paragraph %d says a little about paper and ink, ' % i + 'and goes on for longer than a line of the page has room, ' * (i % 4 + 1) + 'then it ends.\n' for i in range(60)) # so that lines break elsewhere on a turned page
def notes(program):
    a = App(program, INK_NOTES='DIR/n', INK_TRASH='DIR/trash', INK_NOTES_OWN='DIR/own')
    a.write('n/a.txt', 'A long one\n' + LONG); [a.write('n/n%02d.txt' % i, 'Note %d\nwith a line' % i, 90000 * (i + 1)) for i in range(30)]
    a.do('show'); stays(a, 'the list', 'show'); a.say('go 900'); q = turns(a, 'the list'); a.say('turn 1'); a.say('tap 1300 119'); ok(a.state()['keys'], 'the button at the right edge of a turned header works'); a.do('back', 'back', 'turn 0')
    a.do('go 0', 'tap 400 300'); turns(a, 'a note'); a.say('go 1803'); turns(a, 'far down in a note'); same_words(a, 'a note', 88 + 54 * 40, 54, 68, 50)
    a.say('turn 1'); one = a.state()['place']; a.say('turn 0'); a.say('turn 1'); ok(a.state()['place'] == one, 'to and fro is the same row'); a.say('go %d' % (one + 540)); two = a.state()['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == two, 'also after he scrolled the turned page')
    a.do('tap 700 400', 'type Xy'); s = a.state(); ok(s['keys'] and s['y'] + s['high'] == 528, 'he types on the turned page, above the keyboard: %s' % s); a.do('turn 0'); s = a.state(); ok(s['keys'] and s['y'] + s['high'] == 846, 'and goes on upright: %s' % s)
    a.do('turn 1', 'back', 'hold 700 400', 'turn 0', 'turn 1', 'back', 'back', 'show'); ok('Xy' in open(a.dir + '/n/a.txt').read(), 'what he typed is kept'); a.end()

def words(p, y0, y1): return p.dark(0, y0, W, y1) - (y1 - y0) // 48 * p.dark(0, 1368, W, 1416) # more than the squares of the paper, which come every 48 rows; there is nothing else at the end of the page
def notes_left(program):
    a = App(program, INK_NOTES='DIR/n', INK_TRASH='DIR/trash', INK_NOTES_OWN='DIR/own'); os.mkdir(a.dir + '/n', 0); a.do('show'); p = a.page(); os.chmod(a.dir + '/n', 0o755)
    ok(words(p, 216, 264) and not words(p, 312, 888), 'a folder that cannot be read: it does not say that there are no notes'); a.end()

def sketch_left(program):
    sys.path.insert(0, HERE + '/../sketch/test'); from ink import CW, CH, read_png, write_ink
    a = App(program, INK_SKETCHES='DIR/sk', INK_TRASH='DIR/trash', INK_SKETCH_OWN='DIR/own'); os.mkdir(a.dir + '/sk', 0); a.do('show'); p = a.page(); os.chmod(a.dir + '/sk', 0o755)
    ok(words(p, 216, 264) and not words(p, 312, 888), 'a folder that cannot be read: it does not say that there are no drawings')
    for i in range(2): write_ink(a.dir + '/sk/d%d.ink' % i, bytes([90 * i]) * CW * CH, 1700000000 + i)
    def share(i): a.do('hold %d 458' % (192 + 344 * i), 'tap %d 730' % (296, 536)[i]); return a.say('told').split('[share ')[1].split(' as ')[0]
    a.do('show'); a.say('told'); one = share(0); os.utime(one, (time.time() - 2 * 86400,) * 2); two = share(1)
    ok(os.path.exists(one) and [read_png(f)[2][0] for f in (one, two)] == [90, 0], 'two drawings of one minute, shared while the computer is away for days: both pictures wait for it'); a.end()

part = lambda name, data: '%s %d\n%s' % (name, len(data.encode()), data)
def sonnet_files(a):
    a.write('own/list', ''.join('talk%02d\t%d\tTalk number %d\n' % (i, 1766000000 - 90000 * i, i) for i in range(30)))
    a.write('own/talk00.talk', part('talk', 'talk00') + ''.join(part('me', 'What about number %d? ' % i + 'Tell me more. ' * (i % 5 * 3)) + part('ai', '# Answer %d\n' % i + LONG[i * 700:i * 700 + 900]) for i in range(12)))
def sonnet(program):
    a = App(program, INK_SONNET_OWN='DIR/own'); sonnet_files(a)
    a.do('show', 'wait 3000'); stays(a, 'the list', 'talk 1 '); a.do('talk 0 ', 'go 500'); turns(a, 'the list'); a.do('go 0', 'tap 400 270'); turns(a, 'a talk, at its last question')
    a.say('go 2000'); turns(a, 'far up in a talk'); same_words(a, 'a talk', 24 + 54 * 40, 54, 68, 48, 24)
    a.do('turn 1', 'tap 700 1010', 'type Hello'); s = a.state(); ok(s['keys'] and s['y'] + s['high'] <= 528, 'he types on the turned page, above the keyboard: %s' % s); a.do('turn 0'); s = a.state(); ok(s['keys'] and s['y'] + s['high'] <= 846, 'and goes on upright: %s' % s)
    a.do('turn 1', 'hold 400 330'); s = a.state(); ok(s['cover'] and not s['keys'], 'marked above the keys of a turned page: they make room for the menu: %s' % s); a.page(); a.do('turn 0'); ok(not a.state()['cover'], 'a menu goes when he turns the page'); a.do('back')
    a.do('turn 1', 'hold 400 500'); q = a.page(); ok(a.state()['cover'] == 1, 'a menu in the turned list'); a.end()

def sonnet_left(program):
    talk = lambda i: (part('talk', 'talk%02d' % i) + part('title', 'T') + part('me', 'Hi') + part('ai', 'Yes')).replace('\n', '\\n'); menu = lambda y, down=0: ('hold 400 %d' % (270 + down), 'tap 536 %d' % (y + down)); RENAME, SHARE, REMOVE = 418, 510, 602
    a = App(program, INK_SONNET_OWN='DIR/own'); a.write('own/list', ''.join('talk%02d\t%d\tTalk number %d\n' % (i, 1766000000 - 90000 * i, i) for i in range(70)))
    a.do('show', 'talk 1 ', 'go %d' % (112 * 55)); a.say('told'); a.do(*menu(SHARE)); got = a.say('told'); a.do('talk 19 ' + talk(55)); ok(got.endswith('[talk 19 talk55]') and '[share' in a.say('told'), 'a talk far down in the list, that is not kept here: it is shared when it has come')
    a.do(*menu(SHARE)); p = a.page(); a.do('talk 0 '); ok(a.page().row(245) != p.row(245), 'the computer goes before the talk has come: he is told'); a.say('told'); a.do('talk 1 ', 'talk 19 ' + talk(55)); ok('[share' not in a.say('told'), 'and it is not shared behind his back later')
    a.do('go 0', 'tap 400 270', 'tap 500 1400', 'type One', 'fails 1', 'enter', 'fails 0'); a.say('told'); a.do('enter'); ok('[ask' in a.say('told'), 'a question that could not be handed over can be sent again')
    a.do('type  Two', 'asked 5', 'enter'); ok('question 3 Twomodel ' in a.say('told'), 'what he types behind a question that is just going stays in the line'); a.end()
    a = App(program, INK_SONNET_OWN='DIR/own'); sonnet_files(a); a.write('own/wishes', ''.join('20 gone%02d \n' % i for i in range(64))); a.do('show', *menu(RENAME), 'type x', 'enter'); p = a.page(); a.do(*menu(REMOVE, 58), 'tap 425 558')
    ok(all(a.page().row(y) == p.row(y) for y in range(216, 264)), 'too many changes wait: a talk that cannot be removed is not said to be in the trash'); a.end()

def terminal_files(a): a.write('text', ''.join('%d %s%s\r\n' % (i, 'and some words that make it longer ' * (i % 4 + 1), '.') if i % 25 else '=' * 80 + '\r\n' for i in range(400)) + '$ ')
def terminal(program):
    a = App(program); terminal_files(a); size = lambda: open(a.dir + '/size').read()
    a.do('show', 'wait 300'); s = a.state(); ok(size() == '21 80' and s['keys'] and s['high'] == 21 * 34, 'upright with the keyboard, as always: %s %s' % (size(), s))
    a.do('back', 'wait 300'); ok(size() == '38 80', 'and without it: ' + size()); q = turns(a, 'the newest lines'); ok(size() == '38 80', 'the program hears that it is upright again: ' + size())
    a.say('turn 1'); ok(size() == '27 109' and a.state()['high'] == 27 * 34, 'more letters and fewer lines, and the program is told: ' + size())
    p = a.page(); a.do('tap 700 1000', 'wait 300'); s = a.state(); ok(size() == '11 109' and s['keys'] and s['y'] + s['high'] <= 528, 'with the keyboard: %s %s' % (size(), s)); a.do('type Hello', 'wait 300'); ok(a.page().row(400) != p.row(400), 'what he types is seen'); a.do('back', 'wait 300')
    a.do('turn 0'); a.say('go %d' % (34 * 200 + 7)); turns(a, 'far up'); same_words(a, 'far up', 34 * 100, 34, 0, 34, 24)
    a.do('go %d' % (34 * 200), 'turn 1'); one = a.state()['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == one, 'to and fro is the same line'); a.say('go %d' % (one + 340)); two = a.state()['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == two, 'also after he scrolled the turned page')
    a.do('hold 85 600'); ok(a.state()['cover'], 'a menu'); a.page(); a.say('turn 0'); ok(not a.state()['cover'], 'a menu goes when he turns the page'); a.do('turn 1', 'hold 400 50'); ok(a.state()['cover'], 'the menu of the name'); a.page(); a.do('back', 'tap 1390 50'); a.end()

def terminal_left(program):
    for what, then in (('Close', ('hold 400 50', 'wait 600', 'tap 350 278')), ('a new name', ('hold 400 50', 'tap 350 186', 'type x', 'wait 600', 'enter'))):
        a = App(program); terminal_files(a); a.do('show', 'wait 300', 'tap 1010 50', 'wait 300', 'type exit', *then); a.say('wait 100'); done = os.path.exists(a.dir + '/done') and open(a.dir + '/done').read()
        ok(not done, 'the shell ends by itself while he chooses %s for it: the one that takes its place is left alone: %s' % (what, done)); a.end()
    a = App(program); terminal_files(a); a.do('show', 'wait 300', 'tap 1010 50', 'wait 300', 'hold 400 50', 'tap 350 278', 'wait 100'); ok(open(a.dir + '/done').read() == 'close 2\n', 'one that is still there is closed'); a.end()

def files_files(a):
    [a.write('us/f%02d/x%d.txt' % (i, i), 'x') for i in range(6)]; [a.write('us/n%02d.txt' % i, 'Note %d' % i, 90000 * i) for i in range(20)]
    a.write('us/a long one.txt', LONG); a.write('us/pic.bmp', b'BM' + (54 + 1200 * 300).to_bytes(4, 'little') + bytes(4) + (54).to_bytes(4, 'little') + (40).to_bytes(4, 'little') + (400).to_bytes(4, 'little') + (300).to_bytes(4, 'little') + (1).to_bytes(2, 'little') + (24).to_bytes(2, 'little') + bytes(24) + bytes(i * 7 % 256 for i in range(1200 * 300)))
    [os.utime(a.dir + '/us/f%02d' % i, (1766000000, 1766000000)) for i in range(6)]
def files(program):
    a = App(program, INK_FILES_ROOT='DIR/us', INK_FILES_TRASH='DIR/us/.trash'); files_files(a); y = lambda i: 230 + i * 132 + 60
    a.do('show'); stays(a, 'the list', 'show'); a.say('go 500'); q = turns(a, 'the list'); a.do('go 0', 'turn 1', 'tap 1300 119'); ok(a.page().row(119) != q.row(119), 'the button at the right edge of a turned header works'); a.do('tap 1300 %d' % y(1)); one = a.page(); ok(one.dark(40, y(1) - 40, 150, y(1) + 80) != one.dark(40, y(2) - 40, 150, y(2) + 80), 'he chooses with a tap at the right end of a row'); a.say('turn 0'); a.say('turn 1'); ok(a.page() == one, 'what he has chosen stays chosen'); a.do('back', 'turn 0')
    a.do('tap 400 %d' % y(6)); turns(a, 'a text'); a.say('go 1803'); turns(a, 'far down in a text'); same_words(a, 'a text', 46 + 46 * 40, 46, 68, 40)
    a.do('go 1803', 'turn 1'); one = a.state()['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == one, 'to and fro is the same row'); a.say('go %d' % (one + 460)); two = a.state()['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == two, 'also after he scrolled the turned page'); a.do('turn 0', 'back')
    a.do('hold 400 %d' % y(1), 'turn 1'); p = a.page(); a.do('hold 400 %d' % y(1)); ok(a.page() != p, 'a menu goes when he turns the page, and opens there, too'); a.do('back', 'turn 0')
    a.do('go 0', 'hold 400 %d' % y(1), 'tap 536 %d' % (y(1) + 244)); s = a.state(); ok(s['keys'], 'a new name'); turns(a, 'a new name'); a.do('turn 1', 'type Xy'); p = a.page(); ok(a.state()['keys'] and p.dark(56, 436, 1392, 456) > 3000, 'the field is above the keyboard'); a.do('turn 0', 'back')
    a.do('go 500', 'tap 400 %d' % (y(6) - 500), 'go 1803'); left = a.say('hide').split(' ', 1); b = App(program, INK_FILES_ROOT=a.dir + '/us', INK_FILES_TRASH=a.dir + '/us/.trash')
    b.say('show ' + left[1]); ok(left[0] == '1803' and b.state()['place'] == 500, 'left from inside a text, and started anew: the list is where it was, not where the text was: %s, %d' % (left, b.state()['place'])); b.end(); a.end()


def settings_files(a): pass
def settings(program):
    a = App(program); a.say('show'); turns(a, 'Settings'); a.do('turn 1', 'tap 723 500'); q = a.page(); a.do('back', 'turn 0', 'tap 536 500'); ok(turns(a, 'Battery') == q, 'the things on the board lie where they are seen, both ways')
    a.do('turn 1', 'tap 1140 270'); p = a.page(); ok(p.row(270, 1090, 1190) != q.row(270, 1090, 1190), 'a button beside the graph works'); KEEP and p.keep(KEEP); a.do('turn 0', 'back')
    a.do('tap 864 500'); stays(a, 'This Kindle', 'show'); a.say('go 300'); turns(a, 'This Kindle'); a.do('turn 1', 'go 5000'); q = a.page(); ok(q.reach(W - 300, W)[1] > H - 80, 'its buttons are as wide as the page'); a.end()

WIFI = dict(INK_WIFI_DIR='DIR', INK_WIFI_OFF='DIR/off', INK_WIFI_PROBE='none', INK_CAMPUS_SETTINGS='DIR/campus.conf', INK_CAMPUS_STATE='DIR/campus', INK_CAMPUS_PROGRAM='DIR/none', INK_CAMPUS_LOG='DIR/log')
def wifi_files(a): a.write('campus', 'badcert ' + 'ab' * 32 + '\n')
def wifi(program):
    a = App(program, **WIFI); wifi_files(a); above = lambda p, y: p.dark(56, y, H - 56, y + 40)
    a.do('show', 'go 300'); turns(a, 'the list'); a.do('go 0', 'hold 400 570'); p = a.page(); a.do('turn 1'); q = a.page(); a.do('hold 400 570'); ok(a.page() != q, '"Forget?" opens on a turned page'); a.do('back'); ok(a.page() == q, 'and goes'); a.do('turn 0', 'tap 700 119')
    a.do('type Attic'); turns(a, 'a hidden network'); ok(a.state()['keys'], 'the keyboard stays'); a.do('turn 1'); p = a.page(); a.do('tap 1000 350', 'type secret99'); q = a.page(); ok(p.row(354, 0, 700) != p.row(354, 724) and q != p, 'both fields lie beside each other, and both can be typed into')
    a.do('tap 100 474'); r = a.page(); ok(r != q, 'Show is above the keyboard'); a.do('turn 0', 'turn 1'); ok(a.page() == r, 'what he typed is still there'); a.do('key Cmd+a', 'key Backspace', 'type a', 'enter'); ok(a.page() != r and a.state()['keys'], 'too short: he hears it'); a.do('back', 'turn 0')
    a.do('tap 950 119'); turns(a, 'the campus page'); a.end()

def wifi_left(program):
    a = App(program, **WIFI); a.do('show'); quiet = a.page(); a.do('tap 700 119', 'type Attic'); p = a.page(); a.do('dark 1', 'dark 0'); ok(a.state()['keys'] and a.page() == p, 'the dark look while he types a name: what he typed is still there')
    a.do('enter', 'enter'); p = a.page(); a.do('dark 1', 'dark 0'); ok(p != quiet and a.page() == p, 'the dark look while a network is joined: that goes on')
    a.write('mute', ''); a.do('wait 1200'); ok(not os.path.exists(a.dir + '/mute') and a.page() == p, 'one answer that is missing does not end it, and leaves nothing half done'); a.end()

CLOCK = dict(INK_CLOCK_FILE='DIR/alarms')
def clock_files(a): a.write('alarms', 'minutes 99\ntimer 0 0 0\nalarm 1 7 0 1\nalarm 0 12 55 2\nalarm 1 22 30 0\n')
def clock(program):
    a = App(program, **CLOCK); clock_files(a); a.do('show'); turns(a, 'the first page')
    a.do('turn 1'); p = a.page(); a.do('tap 1340 370'); ok(a.page() != p, 'the switch of an alarm at the right works'); a.do('tap 1340 370'); ok(a.page() == p, 'and back'); a.do('tap 640 598', 'tap 640 598'); q = a.page(); ok(q == p, '99 minutes are the most'); a.do('tap 150 598'); ok(a.page() != p, 'a minute less'); a.do('tap 640 598')
    a.do('hold 900 370'); q = a.page(); ok(q != p, 'a menu'); a.do('turn 0', 'turn 1'); ok(a.page() == p, 'a menu goes when he turns the page'); a.do('tap 900 670'); q = a.page(); a.do('back'); r = a.page(); ok(q != p and r != p and r.dark(786, 720, H - 56, 770) > 200, 'the fourth alarm is there, and there is room for no more'); a.do('turn 0')
    a.do('tap 400 1010'); turns(a, 'an alarm'); a.do('back', 'ring 1'); turns(a, 'it rings'); a.do('tap 500 760', 'ring 100'); turns(a, 'the timer rings'); a.end()

def clock_left(program):
    a = App(program, INK_AHEAD='DIR/ahead', **CLOCK); clock_files(a); a.do('show'); now = int(time.time())
    a.say('ring 1 %d' % now); p = a.page(); a.write('ahead', '200'); a.do('hide', 'show'); ok(a.page() == p, 'he looks at it again after three minutes: it still rang on time')
    a.say('told'); a.say('ring 100 %d' % (now + 200)); p = a.page(); a.do('tap 500 760'); got, q = a.say('told'), a.page(); ok('[ring 100 0 ]' in got and '[leave]' not in got and q != p, 'the timer ends while an alarm rings: Stop ends the timer, and he sees the alarm that still rings: ' + got)
    a.do('tap 500 760'); got = a.say('told'); ok('[ring 1 0 ]' in got and '[leave]' in got, 'Stop again ends that one, too: ' + got); a.end()
    a = App(program, INK_CLOCK_FILE='DIR/none/alarms'); a.do('show'); p = a.page(); a.do('ring 1'); ok(a.page() != p, 'an alarm that Ink knows and the file does not: it rings all the same'); a.end()

CHESS = dict(INK_CHESS='DIR/none', INK_CHESS_FILE='DIR/chess.game')
def chess(program):
    a = App(program, **CHESS); a.do('show'); turns(a, 'New game'); a.do('turn 1', 'tap 724 640'); a.do('turn 1', 'tap 724 1000'); ok('level 9' in open(a.dir + '/chess.game').read(), 'Two players, Start: on its side'); a.do('turn 0'); turns(a, 'the board')
    a.do('turn 1'); p = a.page(); at = lambda q: 'tap %d %d' % (56 + (ord(q[0]) - 97) * 98 + 49, 252 + (8 - int(q[1])) * 98 + 49); a.do(at('e2')); q = a.page(); ok(q != p, 'a piece is chosen'); a.do('turn 0'); turns(a, 'a piece is chosen'); a.do('turn 1', at('e4')); KEEP and a.page().keep(KEEP); ok(' e2e4' in open(a.dir + '/chess.game').read(), 'and goes there')
    a.do('turn 0'); r = a.page(); a.do('turn 1', 'turn 0'); ok(a.page() == r, 'to and fro'); a.end()

def games(program): a = App(program, **CHESS); a.do('show'); turns(a, 'Games'); a.end()

def played(program, name, title, moves): # a game for two: its page New, and a game that is going on
    d = tempfile.mkdtemp(); open(d + '/%s.game' % name, 'w').write('%s 1 options %s\n' % (name, moves)); a = App(program, INK_PLAY=d, INK_PLAY_DICE='7'); a.do('show'); turns(a, title); a.end()
def cows(program): played(program, 'cows', 'Cows and Buffalos', '1 1 1 moves 1004567 1001234 9876 1357 4576 2345')
def boxes(program): played(program, 'boxes', 'Dots and Boxes', '3 0 0 moves 0 20 21 4 1 22')
def barrier(program): played(program, 'barrier', 'Barrier', '3 0 0 moves 67 13 58 22 49 31 40 104 206')
def ludo(program): played(program, 'ludo', 'Ludo', '5 0 0 moves 106 0 105 0 101 102 106 0 103 0 104')
def tictac(program): played(program, 'tictac', 'Tic-Tac-Toe', '3 0 0 moves 0 1 2 4 3')

BOOKS = dict(INK_BOOKS='DIR/docs', INK_BOOKS_OWN='DIR/own', INK_BOOKS_BEFORE='DIR/reader', INK_TRASH='DIR/trash', INK_BOOKS_WORK='DIR/work', INK_DICTIONARIES='DIR/none')
def books_files(a):
    a.write('docs/Letters.pdf', '%PDF letters', 1); a.write('docs/A novel.epub', 'PK novel', 2); [a.write('docs/Another book %02d.pdf' % i, '%%PDF %d' % i, 10 + i) for i in range(18)]; os.makedirs(a.dir + '/own'); os.makedirs(a.dir + '/reader')
def books(program):
    a = App(program, **BOOKS); books_files(a); row = lambda i: (440, 812)[i]; wide = lambda: a.state()['turned']
    a.do('show', 'go 700'); turns(a, 'the shelf'); a.do('go 0', 'turn 1', 'hold 205 440'); p = a.page(); a.do('turn 0', 'turn 1'); ok(a.page() != p, 'a menu goes when he turns the page'); a.do('tap 205 440', 'wait 100'); ok(wide(), 'Rotate is one switch: a file lies as the shelf did'); a.do('tap 540 900', 'tap 130 74'); ok(wide(), 'and so does the shelf'); a.say('turn 0')
    for name, i in (('a PDF', 0), ('a text', 1)):
        a.do('tap 205 %d' % row(i), 'wait 200'); turns(a, name + ', page by page', wide=i == 1); a.do('tap 540 900', 'tap 800 314', 'wait 300'); s = a.state(); ok(s['high'] == W + 376, name + ' scrolls: %s' % s)
        all_rows = s['rows']; a.do('go 9000', 'wait 300'); q = turns(a, name + ' that scrolls'); a.say('turn 1'); t = a.state(); ok(t['rows'] != all_rows and q.dark(0, 0, H, W) > 20000, name + ' is laid out for the turned page: %d rows, not %d' % (t['rows'], all_rows))
        if i == 0: was, now = all_rows // 30, t['rows'] // 30; page, deep = 9000 // was, 9000 % was; want = page * now + deep * (now - 44) / (was - 44); ok(abs(want - t['place']) < 3 + page, 'the same lines are at the top: %d, about %d' % (t['place'], want))
        one = t['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == one, name + ': to and fro is the same row'); a.do('go %d' % (one + 700), 'wait 200'); two = a.state()['place']; a.do('turn 0', 'turn 1'); ok(a.state()['place'] == two, name + ': also after he scrolled the turned page'); a.do('go 9000', 'wait 200', 'turn 0', 'wait 200')
        if i == 1: first_word(a, name, 9000, 777)
        a.do('go 9000', 'wait 300', 'tap 540 700', 'tap 300 240', 'wait 100'); s = a.state(); ok(s['y'] == 216, 'the chapters: %s' % s); turns(a, 'the chapters'); a.do('turn 1', 'back', 'wait 300'); s = a.state(); ok(s['y'] == 0 and s['wide'] == H and abs(s['place'] - (one if i else t['place'])) < 1500, name + ': turned in the chapters, he is where he was: %s, %d' % (s, one))
        a.do('turn 0', 'wait 200', 'go 9000', 'wait 200'); a.do('tap 540 700', 'tap 350 314'); ok(a.state()['keys'], 'Find'); turns(a, 'Find', back=False); a.do('turn 1', 'type ta'); p = a.page(); ok(p.dark(56, 330, 1392, 360) > 1500, 'the field is above the keyboard'); a.do('back', 'turn 0', 'wait 300', 'tap 540 700', 'tap 80 74'); ok(a.state()['y'] == 216, 'the shelf again')
    a.end()

if __name__ == '__main__':
    t = time.time()
    for name in (sys.argv[1], sys.argv[1] + '_left'):
        try: name in globals() and globals()[name](os.path.abspath(sys.argv[2]))
        except Exception as e: ok(False, ('%s: %r' % (name, e))[:3000])
    print('turned: %.1f s' % (time.time() - t)); print('%d checks, %d failed' % (checks, failed)); sys.exit(failed > 0)
