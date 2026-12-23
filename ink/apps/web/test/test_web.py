"""Web as a whole: the real program in the real Ink on a pretend screen, with a made-up computer (rig.py). Tests what he can rely on, not how it looks today.
   python3 test_web.py FOLDER_WITH_THE_PROGRAMS [only THIS]      ends with "N checks, M failed" """
import random
from rig import *
BIN = os.path.abspath(sys.argv[1]); ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what[:500], flush=True)
def same(got, want, what): ok(got == want, '%s: %r, not %r' % (what, got, want))
def until(good, what, seconds=5):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.03)
    ok(good(), what)
def over(s): code, err = s.end(); ok(code == 0 and 'ERROR' not in err and 'runtime error' not in err, 'everything ends well: %s %s' % (code, err))
def top(s): return int(s.state()['top'])
def whole(s, what):
    """What was painted bit by bit is the same as the page painted anew (the look goes to dark and back, that paints everything)."""
    s.rests(); a = s.page(); s.dark(); s.dark(); s.settled(); b = s.page(); bad = [y for y in range(H) if a[y * W:y * W + 1040] != b[y * W:y * W + 1040]]; ok(not bad, 'painted whole, %s: rows %s to %s differ' % (what, bad[:1], bad[-1:]))
def last(c, *words): l = c.lines(*words); return l[-1] if l else None
def web(c, **k): return Web(BIN, c, **k)
BACK, FORWARD, ADDRESS, RELOAD, SAVE, ZOOM, TO = [(x, 76) for x in (46, 138, 440, 746, 838, 930, 1024)]

# ---- the page as Ink's paper ----

def test_scroll():
    """The page goes with his finger, one to one, also over rows no picture showed yet; at rest the computer stands where he is."""
    c = Computer(); s = web(c); same(s.shows(c.page, 0), [], 'the page is there'); same(c.lines(), [], 'nothing is said without him'); ok(c.shown >= 1, 'the picture is confirmed')
    s.say('down 500 1100'); [(time.sleep(.02), s.say('move 500 %d' % y)) for y in range(1080, 480, -20)]; time.sleep(.4); mid = s.page(); s.say('up'); s.settled()
    t = top(s); ok(500 <= t <= 600, 'as far as his finger: %d' % t); same(s.shows(c.page, t, seen=mid), [], 'under his finger too'); same(s.shows(c.page, t), [], 'at rest'); same(last(c), 'scroll 1 %d' % t, 'the computer goes there'); same(c.page.y, t, 'and stands there')
    s.swift(500, 1200, 500, 600); s.settled(); t2 = top(s); ok(t2 > t + 900, 'a flick runs on: %d' % (t2 - t)); same(s.shows(c.page, t2), [], 'after the run-out'); same(c.page.y, t2, 'the computer has followed')
    for i in range(5): s.swift(500, 1200, 500, 300, 60)
    s.settled(); same(top(s), c.page.most(), 'at the end'); same(s.shows(c.page, c.page.most()), [], 'the last rows'); whole(s, 'at the end'); over(s)

def test_no_ahead():
    """A slow computer that sends nothing ahead: the page goes with his finger all the same. What is not here yet is empty, and never something else."""
    c = Computer(); s = web(c); c.ahead, c.slow = False, .12; c.go(Page(6)); s.settled(); s.say('down 500 1300'); wrong = 0
    for y in range(1290, 300, -15):
        time.sleep(.02); s.say('move 500 %d' % y)
        if y % 105 == 0: wrong += len(s.strange(c.page))
    s.say('up'); s.settled(.6); t = top(s); same(wrong, 0, 'never a wrong row on the way'); ok(t > 900, 'he gets there: %d' % t); same(s.shows(c.page, t), [], 'and all of it is there'); same(c.page.y, t, 'with the computer'); over(s)

def test_quick():
    """Swipe after swipe, the computer needs 0.3 s for an answer, and the page grows meanwhile: the page never sticks, nothing flashes, and what he comes to is soon there."""
    r = random.Random(7); c = Computer(page=Page(2, 40 * H)); s = web(c); s.settled(); c.slow = .3; stuck = empty = 0; f = s.state()['flashes']
    for i in range(10):
        a = top(s); s.say('down 500 1150'); [(time.sleep(.012), s.say('move 500 %d' % (1150 - 70 * k))) for k in range(1, 10)]; s.say('up'); time.sleep(.12); went = top(s) - a; os.environ.get('SAY') and print('went', went, 'empty', empty); stuck += went < 60
        if i % 4 == 2: c.page.rows += 3000; c.v += 1; c.show()
        time.sleep(r.uniform(.25, .5)); empty += len(s.shows(c.page, top(s)))
        ok(not s.strange(c.page), 'nothing that is not of the page')
    ok(not stuck, 'it goes with every swipe: %d times not' % stuck); same(s.state()['flashes'], f, 'no flash while he moves it')
    ok(empty < 4 * H, 'he seldom sees empty rows: %d' % empty); s.settled(.8); same(s.shows(c.page, top(s)), [], 'and in the end all is there'); over(s)

def test_bars():
    """Bars of the page stay, the rows between them go."""
    c = Computer(page=Page(1, top=88, bottom=120)); s = web(c); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); p = s.bits(); same(p[:88 * ROW], b'\xf0' * 88 * ROW, 'the bar on top stays'); same(p[(H - 120) * ROW:], b'\x0f' * 120 * ROW, 'the lower one, too')
    ok(300 < t <= 400, 'the page went: %d' % t); same(s.shows(c.page, t, 88, H - 120), [], 'between them the page'); s.swift(500, 1100, 500, 300); s.swift(500, 1100, 500, 300); [s.swift(500, 1100, 500, 200, 60) for i in range(4)]; s.settled(); same(top(s), c.page.most(), 'down to its end'); same(s.shows(c.page, c.page.most(), 88, H - 120), [], 'the last rows are above the lower bar')
    c.page.top = 0; c.show(); s.settled(); same(s.shows(c.page, c.page.most(), 0, H - 120), [], 'the upper bar goes: its place is page again'); whole(s, 'with a bar'); over(s)

def test_bar_goes(): # the site's own bar goes away just when he swipes on: the page gets a new window, and stays in his hand
    c = Computer(page=Page(1, 60 * H, top=100)); s = web(c); lost = []
    for i in range(12): # the news comes before, while and after he puts his finger down (swift() waits .2 s first)
        was, wait = top(s), .15 + i * .015; c.page.top = 0 if c.page.top else 100; c.v += 1; threading.Timer(wait, c.show).start(); s.swift(500, 1100, 500, 500); s.settled()
        if top(s) < was + 550: lost.append((round(wait, 3), top(s) - was))
    same(lost, [], 'no swipe is lost when the window changes'); over(s)
def test_live():
    """The page changes by itself: longer, another bit of it, another place, another page."""
    c = Computer(); s = web(c); s.swipe(500, 1100, 500, 600); s.settled(); t = top(s)
    c.page.rows += 3000; c.v += 1; c.show(); s.settled(); same(top(s), t, 'it grows below: he stays'); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); same(s.shows(c.page, t), [], 'and can go on')
    for r in range(t + 200, t + 260): c.page.new[r] = b'\x3c' * ROW
    c.v += 1; c.show(); s.settled(); same(s.shows(c.page, t), [], 'a part of it is new'); same(top(s), t, 'he stays')
    c.page.y = 4000; c.show(); s.settled(); same(top(s), 4000, 'the page went somewhere by itself'); same(s.shows(c.page, 4000), [], 'he sees that place')
    c.go(Page(5)); s.settled(); same(top(s), 0, 'another page begins at its top'); same(s.shows(c.page, 0), [], 'and nothing of the old one is left'); s.swipe(500, 1100, 500, 500); s.settled(); same(s.shows(c.page, top(s)), [], 'below either')
    c.page.rows = 900; c.page.y = 0; c.v += 1; c.show(); s.settled(); same((top(s), s.shows(c.page, 0)), (0, []), 'a page shorter than the glass'); whole(s, 'short'); over(s)

def test_late():
    """A picture from before the last `scroll` comes late: it does not pull him back. And a `scroll` that got lost is said again."""
    lost = []
    def answer(c, l):
        if l.startswith('scroll') and not lost: lost.append(l); c.frame(head=c.place()); return True
    c = Computer(answer); s = web(c); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); ok(300 < t <= 400, 'he is not pulled back: %d' % t); until(lambda: len(c.lines('scroll')) == 2, 'it is said again', 4); s.settled(); same((c.page.y, top(s), s.shows(c.page, t)), (t, t, []), 'and then all is one'); over(s)

def test_other_pages():
    """Where nothing scrolls (a map), the page takes his finger; a page that he has zoomed into, too."""
    def answer(c, l):
        w = l.split()
        if w[0] == 'drag': c.page.y -= int(w[3]) - moved[0]; moved[0] = int(w[3]); c.line('at %d 1%s' % (moved[0], ' ' + w[4] if len(w) > 4 else '')); c.frame(head=c.place()); return True
        if w[0] == 'swipe': moved[0] = 0; c.line('at end 1'); c.frame(head=c.place()); return True
    moved = [0]; c = Computer(answer, page=Page(1, scrolls=False)); c.page.y = 2000; s = web(c); s.say('down 500 1000'); [(time.sleep(.02), s.say('move 500 %d' % y)) for y in range(990, 590, -10)]; s.settled(); mid = s.page(); s.say('up'); s.settled(); y = c.page.y
    ok(2370 < y <= 2420, 'the computer moved it with his finger: %d' % y); ok(any(not s.shows(c.page, 2000 + k, 200, 900, mid) for k in range(385, 416)), 'he saw it move, all the way'); same(s.shows(c.page, y), [], 'and it stays'); ok(last(c).startswith('swipe 500 10'), 'the lift is told: ' + last(c)); same(top(s), 0, 'no paper of ours')
    n = len(c.lines('swipe')); c.page = Page(2); c.v += 1; c.show(); s.settled(); s.swipe(800, 700, 300, 710, 200); s.settled(); ok(last(c, 'swipe').startswith('swipe 800 70') and len(c.lines('swipe')) == n + 1, 'to the side on a page that scrolls: ' + last(c, 'swipe')); over(s)

def test_pinch():
    def answer(c, l):
        if l.startswith('pinch'): c.page.number += 1; c.state['scale'] = 200; c.tell(); c.line('at end 1'); c.frame(head=c.place()); return True
    c = Computer(answer); s = web(c); s.two(((450, 700), (300, 700)), ((620, 700), (770, 700))); s.settled(); l = last(c, 'pinch').split(); ok(2300 < int(l[3]) < 3000, 'how much larger: %s' % l); same(s.shows(c.page, 0), [], 'the sharp picture'); same(last(c), ' '.join(l), 'no tap comes of it')
    s.swipe(500, 1000, 500, 700); s.settled(); same(len(c.lines('drag')[-1].split()), 5, 'and then it goes with his finger to all sides'); over(s)

def test_marks():
    """What he touches turns dark, from the computer's answer; nothing outside of the page does."""
    def answer(c, l):
        if l.startswith('touch'): c.line('mark 300 480 200 60'); return True
    c = Computer(answer); s = web(c); a = s.page(); s.say('down 400 500'); time.sleep(.3); b = s.page('glass'); s.say('up'); d = sum(a[y * W + x] != b[y * W + x] for y in range(490, 530) for x in range(310, 490)); ok(d > 5000, 'dark: %d' % d); s.settled(); same(last(c), 'tap 400 500', 'and it is a tap'); over(s)

# ---- taps, the bar, ways through pages ----

def test_taps():
    c = Computer(); s = web(c); p = c.page
    for (x, y), l in (((500, 700), 'tap 500 700'), ((500, 121), 'tap 500 121'), ((500, 1320), 'tap 500 1320'), ((30, 700), 'tap 30 700')): s.tap(x, y); same(last(c), l, 'tap'); s.settled(.15)
    s.tap(500, 1400); s.settled(); same(last(c), 'page down 500 1400', 'near the lower edge'); same(top(s), H - 80, 'a page down'); s.tap(200, 60); s.settled(); same(last(c), 'page up 200 60', 'near the upper edge'); same(top(s), 0, 'and up')
    s.tap(500, 700); s.settled(); n = c.page.number; s.back(); s.settled(); same((last(c), c.page.number), ('back', n - 1), 'the edge goes back'); same(s.shows(c.page, 0), [], 'the page of before'); s.swipe(1068, 700, 600, 700, 120); s.settled(); same((last(c), c.page.number), ('forward', n), 'and the other edge on')
    c.back = []; c.tell(); s.back(); until(lambda: s.state()['front'] != 'web', 'with nothing left it leaves'); over(s)

def test_bar():
    c = Computer(); s = web(c); a = s.still(); s.bar(); same(c.lines(), [], 'the bar is no matter of the page'); b = s.still(); ok(b[:104 * W] != a[:104 * W] and b[104 * W:] == a[104 * W:], 'it lies over the page')
    for (x, l) in ((SAVE, 'save'), (ZOOM, 'zoom 2.5'), (TO, 'share'), (RELOAD, 'go https://www.example.com/page/1?q=1')): s.tap(*x); same(last(c), l, 'its tools')
    s.settled(); n = len(c.lines()); s.tap(*FORWARD); same(len(c.lines()), n + 0, 'what is pale does nothing'); s.tap(*BACK); s.settled(); same(last(c), 'back', 'back'); s.tap(*FORWARD); s.settled(); same(last(c), 'forward', 'forward')
    s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); same(s.shows(c.page, t, 104), [], 'the page scrolls under it'); s.bar(); same(s.shows(c.page, t), [], 'away again: the page has not moved')
    c.state['loading'] = 1; s.bar(); a = s.page(); c.tell(); s.settled(); ok(a != s.page(), 'it shows that a page is coming'); over(s)

def test_address():
    c = Computer(); s = web(c); s.bar(); s.tap(*ADDRESS); s.settled(); n = c.page.number; s.type('example.org'); s.type('/ and more'); s.key(DELETE); s.rests(); same(c.lines(), [], 'nothing is said while he types'); s.key(ENTER); s.settled(); same(last(c), 'go example.org/ and mor', 'and then all of it'); same(s.shows(c.page, 0, 104), [], 'the new page, the keyboard has gone')
    s.tap(*ADDRESS); s.type('no'); n = len(c.lines()); s.tap(500, 500); s.settled(); same(len(c.lines()), n, 'a tap beside it: he does not want to'); s.tap(*ADDRESS); s.key(ENTER); s.settled(); same(len(c.lines()), n, 'an empty one goes nowhere')
    s.tap(*ADDRESS); s.type('x'); s.back(); s.settled(); same((len(c.lines()), s.state()['front']), (n, 'web'), 'back only closes the keyboard'); same(s.shows(c.page, 0, 104), [], 'the page stands as before'); over(s)

def test_favourites():
    c = Computer(start=True); s = web(c); a = s.page(); s.swipe(500, 1100, 500, 600); same(s.page(), a, 'they do not move'); s.tap(220, 380); same(last(c), 'go https://www.google.com', 'the first'); s.settled(); same(s.shows(c.page, 0), [], 'its page')
    c.start = True; c.show(); s.settled(); ok(s.page() == a, 'and here again'); s.tap(860, 1210); s.settled(); n = len(c.lines()); same(n, 1, 'where none is: nothing'); s.tap(80, 130); same(last(c), 'back', 'the arrow'); over(s)

def test_pull():
    c = Computer(); s = web(c); s.swipe(500, 300, 500, 700, 300, rest=.3); s.settled(); same(c.lines('go'), [], 'a short pull at the top does nothing'); s.swipe(500, 200, 500, 1300, 500, rest=.3); s.settled(.5); same(c.lines('go'), ['go https://www.example.com/page/1?q=1'], 'a long one loads the page again'); over(s)

# ---- typing into a page ----

def fields(c, l, kind='field 1 text', at=(300, 500)):
    """A page with one field, which remembers what is typed into it."""
    if l.startswith('tap') and int(l.split()[2]) in range(at[1] - 40 - c.page.y, at[1] + 80 - c.page.y): c.line(kind); c.n_keys = 0; c.text = ''; caret(c, at); c.show(); return True
    if l.startswith('blur'): c.line('field 0'); return True
    if l.startswith('type ') or l.startswith('key '):
        c.n_keys += 1; k = l[4:]; c.text = c.text + l[5:] if l.startswith('type ') else c.text[:-1] if k == 'delete' else c.text + '\n' if k == 'enter' else c.text
        if not getattr(c, 'mute', 0): caret(c, at); c.frame((0, at[1] - c.page.y, W, 40) if 0 <= at[1] - c.page.y < H - 40 else (0, 0, W, 8))
        return True
def caret(c, at): c.line('caret %d %d %d 40 %d 900 28' % (c.n_keys, at[0] + 14 * len(c.text), at[1] - c.page.y, at[0]))

def test_field():
    c = Computer(fields); s = web(c); s.tap(500, 510); s.settled(); same(last(c), 'tap 500 510', 'he taps a field'); a = s.page(); ok(s.shows(c.page, 0, 0, 840) == [], 'the page stays above the keyboard')
    s.type('hello'); s.key(DELETE, DELETE); s.type('p me'); s.settled(); same(c.text, 'help me', 'what he types arrives'); s.key(ENTER); s.settled(); same((c.text, last(c)), ('help me\n', 'key enter'), 'Enter, too'); ok(all(l.split()[0] in ('type', 'key') for l in c.lines()[1:]), 'nothing else is said')
    s.tap(500, 200); s.settled(); same(c.lines()[-2:], ['blur', 'tap 500 200'], 'a tap beside it closes the keyboard, and is a tap'); same(s.shows(c.page, 0), [], 'all of the page again'); whole(s, 'after typing'); over(s)

def test_field_low():
    """A field that the keyboard would hide is brought up, on a page that scrolls and on one that does not; and back."""
    c = Computer(lambda c, l: fields(c, l, at=(300, 1200))); s = web(c); s.tap(500, 1210); s.settled(); t = top(s); ok(1200 - t + 40 <= 846 and t < 1200, 'it is above the keyboard: %d' % (1200 - t)); same(s.shows(c.page, t, 0, 840), [], 'with the page around it'); until(lambda: c.page.y == t, 'the computer knows')
    s.type('ab'); s.settled(); same(c.text, 'ab', 'it is the field'); over(s)
    c = Computer(lambda c, l: fields(c, l, at=(300, 1200)), page=Page(3, scrolls=False)); s = web(c); a = s.page(); s.tap(500, 1210); s.settled(); b = s.page(); b = s.bits(0, 240, b); up = next((u for u in range(H) if all(b[y * ROW:y * ROW + 130] == c.page.row(u + y)[:130] for y in range(240))), None); ok(up is not None and 1240 - up <= 846, 'also where nothing scrolls: %s' % up); s.back(); s.settled(); same((last(c), s.page() == a), ('blur', True), 'back closes the keyboard first, and all is as before'); over(s)

def test_echo():
    """His letters are there before the computer has them; then they give way to its picture. A password is only told, never shown or kept."""
    c = Computer(fields); s = web(c); s.tap(500, 510); s.settled(); c.mute = 1; a = s.page(); s.type('mmm'); s.rests(); b = s.page(); box = lambda p: b''.join(p[y * W + 300:y * W + 420] for y in range(500, 540)); ok(box(a) != box(b), 'he sees them at once'); c.mute = 0; c.line('caret 9 342 500 40 300 900 28'); c.frame((0, 500, W, 40)); s.settled(); same(s.shows(c.page, 0, 0, 840), [], 'and then the picture'); over(s)
    c = Computer(lambda c, l: fields(c, l, 'field 1 password')); s = web(c); s.tap(500, 510); s.settled(); c.mute = 1; a = s.page(); s.type('mmm'); s.rests(); ok(a[:846 * W] == s.page()[:846 * W], 'a password shows nothing of ours'); s.settled(); same(c.text, 'mmm', 'but arrives'); over(s)

def test_focus():
    """The page itself opens and closes a field; from one to the next the keyboard stays."""
    c = Computer(); s = web(c); a = s.page(); c.line('field 1 email'); s.settled(); b = s.page(); ok(a != b, 'the keyboard comes'); c.line('field 0', 'field 1 text'); s.settled(); ok(s.shows(c.page, 0, 0, 840) == [] and s.page()[1000 * W:] != a[1000 * W:], 'to the next field: it stays'); c.line('field 0'); s.settled(); same(s.page(), a, 'and goes'); same(c.lines(), [], 'without a word from us'); s.bar(); s.tap(*ADDRESS); s.type('abc'); c.line('field 1 text'); s.settled(); s.key(ENTER); same(last(c), 'go abc', 'never over an address he types'); over(s)

def test_computer_keys():
    """The keyboard of his computer: without a field it moves the page, in a field it does what it does there."""
    sys.path.insert(0, ROOT + '/ink/line/test'); import computer; port = computer.free_port(); k = computer.Computer(port); c = Computer(fields); s = web(c, env={'INK_LINE_PORT': str(port)}); until(lambda: k.heard[-1:] == [(1, 5, b'\1')], 'the computer is there', 8)
    k.types(key='End'); s.settled(); same(top(s), c.page.most(), 'End'); k.types(key='Home'); s.settled(); same(top(s), 0, 'Home'); k.types(key='PageDown'); s.settled(); ok(1000 < top(s) < H, 'a page: %d' % top(s)); same(c.page.y, top(s), 'the computer goes along'); k.types(key='Cmd+l'); s.settled(); k.types('some.org'); time.sleep(.3); s.key(ENTER); s.settled(); same(last(c), 'go some.org', 'Cmd+L')
    s.tap(500, 510); s.settled(); k.types('ab'); k.types(key='Alt+Left'); k.types(key='Cmd+a'); until(lambda: c.lines()[-2:] == ['key left a', 'key all'], 'in a field: %r' % c.lines()[-3:]); k.types(key='Esc'); until(lambda: last(c) == 'blur', 'Esc'); k.end(); over(s)

# ---- choosing words ----

def words(c, l, link=0):
    if l == 'mark text': c.line('quote words Two words', 'quote before It says: ', 'quote after , and a \\\\ too.\\nNext', 'quote end'); return True
    if l == 'mark off': return True
    if l.startswith('mark'): _, *t = l.split(); c.line('link 300 480 200 40 https://www.example.com/there' if link and t[0] != 'to' else 'marked 300 480 %d 40' % (90 if t[0] != 'to' else max(90, int(t[1]) - 300))); return True
def greys(s, page=None): p = page or s.page(); return sum(p[y * W:y * W + W].count(0xAA) for y in range(440, 540))

def test_words():
    """Hold, slide, lift: grey, then the menu; Copy and Share take the words with their page."""
    c = Computer(words); s = web(c); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); a = s.page(); s.say('down 400 500'); time.sleep(.8); same(last(c), 'mark 400 500', 'a held word'); g = greys(s); ok(g > 500, 'it is grey while he holds: %d' % g)
    s.say('move 600 505'); time.sleep(.05); s.say('move 700 510'); time.sleep(.3); g2 = greys(s); ok(g2 > g * 2, 'more with his finger: %d' % g2); ok(last(c, 'mark').startswith('mark to 700 51'), 'to where he is: ' + last(c, 'mark')); s.say('up'); s.settled(); b = s.page(); ok(a[600 * W:800 * W] != b[600 * W:800 * W] or a[300 * W:470 * W] != b[300 * W:470 * W], 'the menu'); same(last(c), 'mark text', 'the words are asked for'); same(top(s), t, 'the page stood still')
    s.tap(500, 1000); s.settled(); same((last(c), s.page() == a), ('mark off', True), 'a tap beside it: all as before'); s.swipe(400, 500, 700, 510, 200, hold=.75); s.settled(); y = menu(s, a, 0); s.tap(540, y); s.settled(.3); ok(b'Two words' in clip(s), 'Copy: %r' % clip(s)[-300:]); same(last(c), 'mark off', 'and the grey goes'); same(greys(s), 0, 'from here, too'); over(s)

def test_ask():
    sys.path.insert(0, ROOT + '/ink/line/test'); import computer; port = computer.free_port(); k = computer.Computer(port, claude=True)
    c = Computer(words); s = web(c, env={'INK_LINE_PORT': str(port)}); s.swipe(500, 1100, 500, 700); s.settled(); a = s.page(); s.swipe(400, 500, 700, 510, 200, hold=.75); s.settled(); y = menu(s, a, 1); s.tap(540, y); s.settled(.6); same(last(c), 'mark off', 'Ask: the grey goes'); s.tap(210, 290)
    until(lambda: any(t[0] == 'sent' for t in k.told), 'Explain is answered'); t = k.asked()[0]; ok('Two words' in t['text'].split('<passage>')[1] and 'https://www.example.com/' in t['text'] and len(t['pictures']) == 1, 'the words, the address and a picture go along: %r' % t['text'][:300])
    s.settled(); s.tap(500, 1300); s.settled(); ok(s.page() == a, 'beside it: the same page'); k.end(); over(s)

def test_send():
    sys.path.insert(0, ROOT + '/ink/line/test'); import computer; port = computer.free_port(); k = computer.Computer(port); c = Computer(); s = web(c, env={'INK_LINE_PORT': str(port)}); s.swipe(500, 1100, 500, 700); s.settled(); a = s.page(); note, p = k.sent(s)
    ok(note.startswith('# Example page %d\n' % c.page.number) and '- source: https://www.example.com/page/%d?q=1\n' % c.page.number in note and 'The text of the page is not here' in note, 'title, address, and that the text is not there: %r' % note); ok(p[2] == a, 'and what he saw'); k.end(); over(s)

def menu(s, before, i): # the middle of its row i
    p = s.page(); r = [y for y in range(H - 200) if (y < 470 or y > 545) and p[y * W + 330:y * W + 740] != before[y * W + 330:y * W + 740]]; return r[0] + 14 + 44 + 88 * i if r else 700
def clip(s): # what Ink holds as the copied text
    out = b''
    for d, _, f in os.walk(s.dir):
        for n in f:
            if n.startswith('clip'): out += open(d + '/' + n, 'rb').read()
    return out

def test_link():
    c = Computer(lambda c, l: words(c, l, 1)); s = web(c); a = s.page(); s.hold(400, 500); s.settled(); y = menu(s, a, 0); s.tap(540, y); s.settled(); same(last(c), 'tap 400 500', 'Open'); s.back(); s.settled(); a = s.page(); s.hold(400, 500); s.settled(); s.tap(540, menu(s, a, 1)); s.settled(.3); ok(b'https://www.example.com/there' in clip(s), 'Copy address'); same(last(c), 'mark off', 'and nothing is opened')
    s.swipe(400, 500, 700, 500, 200, hold=.75); s.settled(); same(last(c), 'mark text', 'he slides on: words after all'); s.back(); s.settled(); same(last(c), 'mark off', 'back takes them away'); s.hold(400, 500); s.settled(); c.page = Page(9); c.v += 1; c.show(); s.settled(); same(s.shows(c.page, 0), [], 'another page comes: the menu goes'); over(s)

def test_no_words():
    c = Computer(lambda c, l: l.startswith('mark') and (c.line('marked'), True)[1]); s = web(c); a = s.page(); s.hold(400, 500); s.settled(); same((s.page() == a, c.lines()), (True, ['mark 400 500', 'mark off']), 'nothing there: nothing happens'); s.hold(500, 20); same(len(c.lines()), 2, 'the edge is no page'); over(s)

# ---- the line ----

def test_offline():
    """No computer: he hears it, and has his saved articles. When it comes, Web goes on by itself."""
    s = Web(BIN, None, saved=('Old one.epub', 'New one.epub')); s.settled(); a = s.page(); ok(sum(a[y * W:y * W + W].count(0) for y in range(420, 700)) > 500, 'the articles are there'); s.tap(400, 500); until(lambda: s.state()['front'] == 'books', 'one opens in Books'); s.back(); until(lambda: s.state()['front'] == 'web', 'and back')
    s.end(); c = Computer(); p = c.port; c.stop(); s = Web(BIN, port=p); s.settled(); a = s.page(); c = Computer(port=p); until(lambda: s.page() != a, 'it comes by itself', 8); s.settled(); same(s.shows(c.page, 0), [], 'the page'); s.computer = c
    c.stop(); until(lambda: s.page()[:200 * W] == a[:200 * W], 'and goes', 8); s.back(); until(lambda: s.state()['front'] != 'web', 'back leaves then'); over(s)
    c = Computer(lambda c, l: l.startswith('alpine') and (c.line('no Another Kindle is connected.'), True)[1]); s = web(c); s.settled(); ok(s.page()[312 * W:350 * W] != a[312 * W:350 * W], 'its reason is told'); over(s)

def test_reconnect():
    """The computer's side is started again: the page stays, and he can go on. Away from Web there is no line."""
    c = Computer(); s = web(c); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); time.sleep(5.2); c.drop(); until(lambda: c.conns == 2, 'a new line at once'); s.settled(); same((top(s), s.shows(c.page, t)), (t, []), 'he sees the same'); s.swipe(500, 1100, 500, 700); s.settled(); same(s.shows(c.page, top(s)), [], 'and goes on')
    s.home(); until(lambda: s.state()['front'] == 'home', 'home'); time.sleep(.3); a = c.conns; c.show(); time.sleep(.3); same(c.conns, a, 'no line while he is away'); s.open(); until(lambda: c.conns == a + 1, 'and one again'); s.settled(); same(s.shows(c.page, top(s)), [], 'with his page'); over(s)

def test_silent():
    """It takes his touch and never answers: Web asks, and after a while says so."""
    c = Computer(); s = web(c); c.answer = lambda c, l: True; s.tap(500, 700); a = s.page(); until(lambda: 'look' in c.said[c.said.index('tap 500 700'):], 'it asks', 7); ok(s.page() == a, 'the page is still there'); until(lambda: s.page() != a, 'then it says that nobody is there', 12); over(s)

def test_wrong():
    """Whatever comes, Web lives, and nothing wrong is shown: the line ends, and a new one begins."""
    c = Computer(); s = web(c); a = s.page(); c.send(b'frame 1 0 0 1072 1449 pb 10\n'); until(lambda: s.page() != a or c.conns > 1, 'a wrong line ends it', 7); ok(s.pid() != [], 'and Web lives'); over(s) # all kinds of them: link_test.c
    c = Computer(); s = web(c); a = s.page(); c.line('what is this', 'place 1 2', 'place 1 2 3 4000 9', 'mark 5000 1 1 1', 'marked 1 1', 'caret x', 'state', 'still 9999 9', 'link', 'at', 'at 5', 'saved ../../etc/x', 'saved .x', 'quote words nobody asked', 'quote end', 'linked'); s.settled(); same((s.page() == a, c.conns), (True, 1), 'lines it does not know or cannot use do nothing'); over(s)

def test_cut():
    """The bytes come in any pieces."""
    c = Computer(); s = web(c); real = c.send; c.page = Page(7); c.v += 1; got = []; c.send = got.append; c.show(); c.send = real; data = b''.join(got); r = random.Random(4); i = 0
    while i < len(data): n = r.choice((1, 2, 3, 700, 9000)); c.send(data[i:i + n]); i += n; time.sleep(.0005)
    s.settled(); same(s.shows(c.page, 0), [], 'the picture is right'); s.swipe(500, 1200, 500, 300); s.settled(); same(s.shows(c.page, top(s)), [], 'and what came ahead'); over(s)

def test_fuzz():
    """Broken copies of a true stream."""
    r = random.Random(11); c = Computer(); s = web(c)
    for i in range(20):
        got = []; real = c.send; c.send = got.append; c.page = Page(20 + i, 2 * H); c.show(); c.send = real; d = bytearray(b''.join(got))
        for k in range(r.randint(1, 6)): d[r.randrange(len(d)) if r.random() < .5 else r.randrange(120)] = r.randrange(256)
        c.send(bytes(d)); time.sleep(.04)
        if i % 10 == 9: time.sleep(.3); s.swift(500, 1100, 500, 500); ok(s.pid() != [], 'Web lives after %d' % i)
    time.sleep(.5); ok('ERROR' not in s.err(), s.err()); over(s)

def test_says():
    c = Computer(); s = web(c); a = s.page(); c.line('say Copied'); s.settled(); ok(s.page() != a, 'a short word'); time.sleep(1.6); s.rests(); same(s.page(), a, 'goes by itself'); c.line('say This is a longer sentence which certainly has no room at all in one single line of the page, so it needs two or three.'); s.settled(); b = s.page(); ok(b != a, 'a sentence'); s.tap(500, 700); s.settled(); same(s.shows(c.page, 0), [], 'goes with his next touch')
    c.line('saved An article.epub'); s.settled(); until(lambda: 'An article.epub' in open(s.dir + '/saved').read(), 'a saved article is kept in the list'); s.swipe(500, 1100, 500, 700); s.settled(); time.sleep(5); s.settled(); same(s.shows(c.page, top(s)), [], 'the page can move under it'); over(s)

def test_dark():
    c = Computer(words); s = web(c, dark=True); p = s.bits(); same([y for y in range(H) if any(p[y * ROW + i] ^ 255 != c.page.row(y)[i] for i in range(130))], [], 'ink and ground change places'); s.bar(); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); p = s.bits(104); same([y for y in range(104, H) if any(p[(y - 104) * ROW + i] ^ 255 != c.page.row(t + y)[i] for i in range(130))], [], 'also after scrolling'); a = s.still(); s.dark(); s.dark(); s.settled(); ok(s.still() == a, 'and back'); over(s)

def test_monkey():
    """Many quick things in any order: it lives, and in the end he sees the page as it is."""
    r = random.Random(3); c = Computer(lambda c, l: words(c, l) or fields(c, l)); s = web(c); end = time.time() + 15
    while time.time() < end:
        k = r.randrange(8)
        if s.state()['front'] != 'web': s.open()
        if k < 3: s.swift(500, r.randint(900, 1300), 500, r.randint(200, 700), r.randint(50, 200))
        elif k == 3: s.swift(500, 400, 500, 1200, 80)
        elif k == 4: s.say('down %d %d' % (r.randint(60, 1000), r.randint(10, 1440))); time.sleep(.05); s.say('up')
        elif k == 5: s.hold(r.randint(100, 900), r.randint(200, 1300))
        elif k == 6: s.bar()
        else: c.page.rows = r.choice((900, 3000, 9000)); c.page.y = min(c.page.y, c.page.most()); c.page.top = r.choice((0, 0, 64)); c.v += 1; c.show()
    s.rests(); c.answer = None; c.start = False; c.page = Page(3); c.v += 1
    if s.state()['front'] == 'web': s.home()
    s.open(); s.settled(.6); bad = s.shows(c.page, 0, 104); ok(not bad, 'the page of the end is right: at %d, %d rows from %s' % (top(s), len(bad), bad[:1])); os.environ.get('SHOT') and bad and s.picture(os.environ['SHOT']); over(s)

few = threading.Semaphore(24)
def go(name, test):
    with few:
        t = time.time()
        try: test()
        except Exception as e: import traceback; ok(False, '%s: %r, line %d' % (name, e, next((f.lineno for f in reversed(traceback.extract_tb(e.__traceback__)) if 'test_web' in f.filename), 0)))
        print('%s: %.1f s' % (name[5:], time.time() - t), flush=True)
all_of_them = [threading.Thread(target=go, args=(n, t), name=n, daemon=True) for n, t in list(globals().items()) if n.startswith('test_') and ONLY in n]
for t in all_of_them: t.start()
end = time.time() + 150
for t in all_of_them:
    t.join(max(0, end - time.time()))
    if t.is_alive(): ok(False, 'it hangs: ' + t.name)
print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
