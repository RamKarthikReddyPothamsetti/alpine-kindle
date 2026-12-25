"""Web as a whole: the real program in the real Ink on a pretend screen, with a pretended half of the computer (rig.py). What he can rely on, by the numbers of SITUATIONS.md; not how it looks today.
   python3 test_web.py FOLDER_WITH_THE_PROGRAMS [NAME ...]      only those tests; `names`: which there are      ends with "N checks, M failed" """
import random
from rig import *
checks = failed = 0; OUT = os.environ.get('OUT') # a folder for a few pictures, to look at
class Enough(BaseException): """ONE=1, for broken copies: the first thing that fails proves it"""
opened = []
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what[:600], flush=True)
    if not good and os.environ.get('ONE'): raise Enough
    return good
def same(got, want, what): return ok(got == want, '%s: %.250r, not %.250r' % (what, got, want))
def until(good, what, seconds=5):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.02)
    return ok(good(), what)
def over(s): code, err = s.end(); ok(code == 0 and 'ERROR' not in err and 'runtime error' not in err, 'everything ends well: %s %s' % (code, err))
def web(h, **k): opened.append(Web(BIN, h, **k)); return opened[-1]
BACK, FORWARD, ADDRESS, RELOAD, SAVE, ZOOM, TO = [(x, 76) for x in (46, 138, 440, 746, 838, 930, 1024)]

def crop(d, x, w):
    """w dots of a row from dot x on, as bytes; what lies outside is white."""
    n = len(d) * 8; v = int.from_bytes(d, 'big')
    if x < 0: w0 = w; d2 = crop(d, 0, w + x); return (int.from_bytes(d2, 'big')).to_bytes((w + 7) // 8, 'big') if w % 8 == 0 else d2
    v = v >> (n - x - w) if x + w <= n else v << (x + w - n); return (v & (1 << w) - 1).to_bytes((w + 7) // 8, 'big')
def glass(h, y, x=0, w=W, high=H, lift={}):
    """What he should see when the page's row y and dot x are at the corner of the glass: its rows, and what stands above them."""
    out = [crop(h.page.row(y + i), x, w) for i in range(high)]
    for l in h.layers:
        for i, d in enumerate(l.rows()):
            r, at = l.y - lift.get(l.number, 0) + i, l.x - x
            if not 0 <= r < high: continue
            a, b = max(0, at), min(w, at + l.w)
            if a < b: v, m = int.from_bytes(out[r], 'big'), (1 << b - a) - 1 << w - b; out[r] = (v & ~m | int.from_bytes(crop(d, a - at, b - a), 'big') << w - b).to_bytes(w // 8, 'big')
    return out
def wrong(s, h, y, x=0, y0=0, y1=H, page=None, lift={}):
    """The rows of the glass that are not as they should be. Beside them Ink draws how far he is; so the last dots do not count."""
    got, want = s.bits(0, H, page), glass(h, y, x, lift=lift); return [r for r in range(y0, y1) if got[r * ROW:r * ROW + ROW - 4] != want[r][:ROW - 4]]
def flick(s, y0=1200, y1=300, x=500):
    s.say('down %d %d' % (x, y0))
    for i in range(1, 7): time.sleep(.01); s.say('move %d %d' % (x, y0 + (y1 - y0) * i // 6))
    s.say('up')
def top(s): return int(s.state()['top'])
def place(h): return (h.heard('at') or [(0, 0, 0)])[-1][2]
def whole(s, what):
    """What was painted bit by bit is the same as all of it painted anew."""
    s.settled(); a = s.page(); s.home(); s.open(); s.bar(); s.bar(); b = s.settled() and s.page(); bad = [y for y in range(H) if a[y * W:y * W + 1040] != b[y * W:y * W + 1040]]; ok(not bad, 'painted whole, %s: rows %s to %s differ' % (what, bad[:1], bad[-1:]))
def calm(s, h, what):
    """All that was sent has been taken (54), and the display is given nothing more."""
    s.settled(); until(lambda: not h.under_way, '%s: every ROWS is answered: %s' % (what, list(h.under_way)[:3])); time.sleep(.5)
    def rests(): a = s.state()['shows']; time.sleep(1.2); return s.state()['shows'] == a # its last cleaning may come late when much runs at once
    until(rests, what + ': nothing is refreshed while nothing changes', 5)

# ---- coming and going ----

def test_begins():
    """1, 6, 13"""
    h = Half(); s = web(h); same(h.said[0], ('here', 1, 0, 200, W, H, 0, 0), 'it says that it is open, and what it has'); same(wrong(s, h, 0), [], 'the page is there'); same(h.heard(), [], 'nothing is said without him'); calm(s, h, 'at rest')
    s.swipe(500, 1100, 500, 700); s.settled(); y = place(h); a = s.page(); n = s.state()['shows']; s.home(); until(lambda: h.said[-1][0] == 'away', 'he leaves: the computer may rest'); h.deaf = True; k = len(h.said)
    s.tap(400, 620); t = time.time()
    while s.state()['front'] != 'web' and time.time() < t + 5: pass
    until(lambda: s.page() == a, 'the page as he left it, before the computer has said a word', .5); same(h.said[k][0], 'here', 'and the computer hears of it'); same(h.said[k][6:], (h.edition, y), 'with what is here'); over(s)

def test_nobody():
    """2, 8, 9"""
    h = Half(connect=False); s = web(h, saved=['An article.epub', 'gone.epub']); s.tap(500, 470); until(lambda: s.state()['front'] == 'books', 'nobody is there: he can read what he has saved'); s.home(); s.open()
    h.connect(); until(lambda: h.open, 'the computer comes', 8); s.settled(); same(wrong(s, h, 0), [], 'and the page with it'); s.swipe(500, 1100, 500, 700); s.settled(); y = place(h); a = s.page()
    h.cut(); time.sleep(6.5); s.settled(); same(s.page(), a, 'the line breaks: he reads on'); s.swipe(500, 1100, 500, 700); s.settled(); y2 = y + 400; same(wrong(s, h, top(s)), [], 'also the rows that are here already'); ok(y2 - 150 < top(s) <= y2, 'he goes on: %d' % top(s))
    y = top(s); k = len(h.said); h.connect(); until(lambda: len(h.said) > k and h.said[k][0] == 'here', 'and it comes back', 8); same(h.said[k][6:], (h.edition, y), 'it hears where he is'); h.happens = None; s.settled(); same(top(s), y, 'he stays there')
    h.say(WHO); k = len(h.said); until(lambda: len(h.said) > k and h.said[k][0] == 'here', 'a half that has just started asks, and is told'); over(s)

def test_silence():
    """3, 7"""
    h = Half(); s = web(h); s.swipe(500, 1100, 500, 700); y = place(h); s.settled(); a = s.bits(0, H); s.home(); [os.kill(p, signal.SIGKILL) for p in s.pid()]; time.sleep(.5); h.deaf = True; k = len(h.said); s.open(); got = s.bits(0, H); same([r for r in range(H) if a[r * ROW:r * ROW + ROW - 4] != got[r * ROW:r * ROW + ROW - 4]], [], 'the app was ended: the last picture is there at once'); same(h.said[k], ('here', 1, 0, 200, W, H, 0, 0), 'it has no rows of any edition')
    until(lambda: len(h.heard('here')) > 2, 'nobody answers: it asks again', 7); h.deaf = False; h.all(y, False); s.settled(); same(wrong(s, h, y), [], 'and the page is there, when he has started'); over(s)

def test_sentence():
    """4, 5, 48"""
    h = Half(); s = web(h); a = s.page(); h.sentence('Chrome is starting on your computer ...', 1); time.sleep(.3); s.settled(); b = s.page(); ok(a != b, 'a sentence stands where the page would be'); same(s.bits(1000, H), b'\0' * ROW * 448, 'and nothing else'); time.sleep(5.5); same(s.page(), b, 'it stays')
    h.new(Page(3)); s.settled(); same(wrong(s, h, 0), [], 'then the page comes'); h.sentence('The website has not answered yet.'); time.sleep(.3); s.settled(); ok(wrong(s, h, 0), 'a word for a moment'); s.swipe(500, 1100, 500, 700); s.settled(); same(wrong(s, h, place(h)), [], 'goes with his next touch')
    h.page = Page(9, 0); h.address = ''; h.new(); s.settled(); h.address = 'https://b.example/'; s.tap(216, 326); s.settled(); same(h.heard('go')[-1:], [('go', 'https://www.google.com')], 'the start page: his favourites')
    same(wrong(s, h, 0), [], 'and from there to a page'); h.back = []; s.back(); until(lambda: s.state()['front'] != 'web', 'back, and no page is before: Web closes'); over(s)

# ---- the page moves ----

def test_scroll():
    """10, 11, 13"""
    h = Half(Page(1, 40 * H)); s = web(h); n = int(s.state()['flashes']); s.say('down 500 1100'); [(time.sleep(.02), s.say('move 500 %d' % y)) for y in range(1080, 480, -20)]; time.sleep(.4); mid = s.page(); s.say('up'); s.settled()
    t = top(s); ok(500 <= t <= 600, 'as far as his finger: %d' % t); same(wrong(s, h, t, page=mid), [], 'under his finger too'); same(wrong(s, h, t), [], 'at rest'); same(place(h), t, 'the computer knows where he is'); same(h.heard('at')[-1][3:], (0, 0), 'and that he rests')
    s.swift(500, 1200, 500, 600); s.settled(); t2 = top(s); ok(t2 > t + 900, 'a flick runs on: %d' % (t2 - t)); same(wrong(s, h, t2), [], 'after the run-out'); ok(any(m[3] > 1500 and m[4] == 2 for m in h.heard('at')), 'the computer hears how fast it runs'); same(h.heard('want'), [], 'nothing was missing')
    for i in range(10): s.swift(500, 1200, 500, 300, 60)
    s.settled(); t = top(s); ok(t > 10000, 'ten quick swipes: %d' % t); same(wrong(s, h, t), [], 'and all is there'); same(int(s.state()['flashes']), n, 'without a flash'); calm(s, h, 'after them'); same(len(set(m[1] for m in h.heard('got'))), len(h.heard('got')), 'nothing is confirmed twice'); over(s)

def test_missing():
    """12, 55, 56: a slow computer that sends nothing ahead; then one whose rows are lost on the way"""
    h = Half(Page(1, 40 * H), ahead=False, slow=.15); s = web(h); s.settled(.6); s.say('down 500 1300'); stuck = strange = 0; was = 0
    for y in range(1290, 300, -15): time.sleep(.02); s.say('move 500 %d' % y)
    time.sleep(.2); t = top(s); ok(t > 850, 'the page goes with his finger all the same: %d' % t); got, want = s.bits(), glass(h, t)
    if top(s) == t: same([r for r in range(H) if any(got[r * ROW:r * ROW + ROW - 4]) and got[r * ROW:r * ROW + ROW - 4] != want[r][:ROW - 4]], [], 'what is not here is empty, and never something else')
    s.say('up'); s.settled(.8); ok(h.heard('want'), 'it is asked for'); y = top(s); until(lambda: not wrong(s, h, y), 'and then it is there'); n = len(h.heard('want')); ok(n < 40, 'not again and again: %d' % n)
    h.deaf = True; s.swipe(500, 1200, 500, 300); k = len(h.heard('want')); time.sleep(2.5); ok(1 <= len(h.heard('want')) - k + 1 <= 4, 'no answer: once a second it asks again: %d' % (len(h.heard('want')) - k)); h.deaf = False; time.sleep(1.3); s.settled(); same(wrong(s, h, top(s)), [], 'until it comes')
    n = len(h.heard('here')); h.loses = True; s.swipe(500, 1200, 500, 300); s.settled(); y = top(s); ok(wrong(s, h, y), 'rows are lost on the way'); until(lambda: not wrong(s, h, y), 'the computer hears what he has, and they come', 6); same((len(h.heard('here')) - n, top(s)), (1, y), 'once, and he stays where he is')
    p = s.pid(); h.loses = True; h.new(place=9000); time.sleep(2); same(s.pid(), p, 'far down in a page of which nothing is here: the app lives on'); until(lambda: not wrong(s, h, 9000), 'and the page comes', 6); over(s)

def test_length():
    """14, 53"""
    h = Half(Page(1, 3 * H)); s = web(h); s.swipe(500, 1100, 500, 600); s.settled(); t = top(s); h.page.rows += 9000; h.page.moved = [(0, h.page.rows, 0)]; h.tell_page(); h.rows_due(); s.settled(); same(top(s), t, 'it grows: he stays'); same(wrong(s, h, t), [], 'with what he sees')
    for i in range(4): s.swift(500, 1200, 500, 300, 60)
    s.settled(); t = top(s); ok(t > 2 * H + 200, 'and goes on into the new part: %d' % t); same(wrong(s, h, t), [], 'which is there'); h.page.rows = 2 * H; h.page.moved = [(0, 2 * H, 0)]; h.tell_page(); s.settled(); same(top(s), H, 'shorter than where he stands: its end'); same(wrong(s, h, H), [], 'and that is right')
    for r in range(H + 200, H + 260): h.page.new[r] = b'\x3c' * ROW
    a = int(s.state()['shows']); h.changes(); time.sleep(.3); s.settled(); same(wrong(s, h, H), [], 'a part of it is new'); same(top(s), H, 'he stays'); h.new(Page(2, 900)); s.settled(); same(wrong(s, h, 0), [], 'shorter than the glass'); s.swipe(500, 1100, 500, 600); s.settled(); same(wrong(s, h, 0), [], 'it does not move')
    h.new(Page(3, 1)); s.settled(); same(wrong(s, h, 0), [], 'one row'); h.new(Page(4, 0)); s.settled(); same(wrong(s, h, 0), [], 'none'); h.new(Page(5, 1000000), 998000); s.settled(); same(wrong(s, h, 998000), [], 'a million, near the end'); s.swift(500, 300, 500, 1200); s.settled(); same(wrong(s, h, place(h)), [], 'and up from there'); over(s)

def test_moved():
    """15"""
    h = Half(Page(1, 30 * H)); s = web(h); s.swipe(500, 1200, 500, 300); s.settled(); t = top(s); n = h.bytes; h.inserts(100, 700); s.settled(); same(wrong(s, h, t + 700), [], 'something comes in above: he sees what he saw'); ok(h.bytes - n < 80000, 'with few bytes: %d' % (h.bytes - n)); same(h.heard('want'), [], 'no row is lost')
    until(lambda: place(h) == t + 700, 'and the computer knows: %d, not %d' % (place(h), t + 700), 2); h.inserts(place(h) + 300, 333); s.settled(); same(wrong(s, h, t + 700), [], 'in the middle of what he sees'); same([m for m in h.heard('want') if m[2] < t + 1000 or m[3] > t + 1000 + 333], [], 'and nothing is lost')
    with h.lock: h.inserts(0, 48, edition=1); h.inserts(5000, 96); h.inserts(20, 10)
    s.settled(); y = t + 700 + 58; same(wrong(s, h, y), [], 'three times at once')
    s.swipe(500, 300, 500, 1000); s.settled(); same(wrong(s, h, place(h)), [], 'up again, over the new rows'); y = place(h); n = int(s.state()['top']) # and now while he scrolls
    s.say('down 500 1200'); seen = []
    for i in range(60):
        time.sleep(.02); s.say('move 500 %d' % (1200 - 14 * i))
        if i == 25: h.inserts(10, 500)
    time.sleep(.5); s.say('up'); s.settled(); ok(abs(place(h) - (y + 500 + 14 * 59)) < 60, 'he scrolls on under his finger: %d, not %d' % (place(h), y + 500 + 14 * 59)); same(wrong(s, h, place(h)), [], 'and all is right'); y = place(h)
    s.swift(500, 1200, 500, 400, 80); time.sleep(.2); h.inserts(10, 96); s.settled(); ok(place(h) > y + 96 + 1000, 'and while it runs: %d' % (place(h) - y)); same(wrong(s, h, place(h)), [], 'the same'); s.swift(500, 300, 500, 1300, 80); [s.swift(500, 300, 500, 1300, 50) for i in range(9)]; s.settled(1.8); same((place(h), wrong(s, h, 0)), (0, []), 'back to the first row'); whole(s, 'after all that'); over(s)

def test_pages():
    """16, 17"""
    h = Half(); s = web(h); s.swipe(500, 1100, 500, 500); s.settled(); h.new(Page(2)); s.settled(); same(wrong(s, h, 0), [], 'another page begins at its top'); s.swipe(500, 1100, 500, 700); s.settled(); y = place(h)
    a = s.page(); h.edition += 1; h.page = Page(3); h.has = {}; h.deaf = True; h.tell_page(0, False); time.sleep(.2); ok(s.page() == a, 'a page of which nothing is here yet: he sees the one before'); time.sleep(.5); s.settled(); b = s.bits(); same([r for r in range(H) if any(b[r * ROW:r * ROW + ROW - 4]) and not 680 < r < 768][:3], [], 'but not for long; then it is white, with words why')
    h.deaf = False; h.place = 0; h.has = {}; h.rows_due(); s.settled(); same(wrong(s, h, 0), [], 'and then it is there'); s.swipe(500, 1100, 500, 700); s.settled(); y = place(h); a = s.page(); n = int(s.state()['shows']); h.new(place=0, along=True); s.settled(); same(s.page(), a, 'the same page, made anew: he stays'); same(int(s.state()['shows']), n, 'and the display has nothing to do')
    h.place = 5000; h.tell_page(5000, False); h.rows_due(); s.settled(); same(place(h), 5000, 'a place in the page: there it goes'); same(wrong(s, h, 5000), [], 'with all of it'); h.place = 600; h.tell_page(600, False); h.rows_due(); s.settled(); same(wrong(s, h, 600), [], 'and back'); over(s)

def test_edges():
    """18, 19"""
    h = Half(Page(1, 5 * H)); s = web(h); s.tap(500, 1400); s.settled(); same((place(h), h.heard()), (H - 80, []), 'a tap near the lower edge is a page down'); same(wrong(s, h, H - 80), [], 'as it should'); s.tap(500, 90); s.settled(); same((place(h), h.heard()), (0, []), 'and up'); s.tap(500, 90); s.settled(); same(h.heard()[-1][:1], ('tap',), 'at the first row it is a tap')
    h.answer = lambda h, name, v: name == 'tap' or (name == 'touch' and v[2] - h.place > 1300 and h.pressed(0, 300, v[2] - 20, 200, 40)) or name == 'touch'; h.new(Page(1, 5 * H)); s.settled(); n = len(h.heard('tap')); s.tap(500, 1400); s.settled(); same((place(h), len(h.heard('tap')) - n), (0, 1), 'something lies there: it is a tap')
    def late(h, name, v): return name == 'tap' or name == 'touch' and (time.sleep(.05) or h.pressed(0, 300, v[2] - 20, 200, 40) or True)
    h.answer = late; n = len(h.heard('tap')); time.sleep(.3); s.say('down 500 1400'); time.sleep(.02); s.say('up'); s.settled(); same((place(h), len(h.heard('tap')) - n), (0, 1), 'also when that is heard only after he has let go'); h.answer = None
    s.swift(500, 300, 500, 900); s.settled(); same(h.heard('do'), [], 'a small pull is nothing'); s.swipe(500, 200, 500, 1200); s.settled(); same(h.heard('do'), [('do', 3)], 'pulled down at its top: loaded again'); over(s)

# ---- what stands on the glass ----

def test_bars():
    """20, 21, 23, 24"""
    h = Half(Page(1, 6 * H)); h.layers = [Layer(1, 0, 0, 0, W, 88), Layer(2, 1, 0, H - 120, W, 120, 0x0F)]; s = web(h); same(wrong(s, h, 0), [], 'bars and page'); s.swipe(500, 1100, 500, 700); s.settled(); t = top(s); ok(300 < t <= 400, 'the page goes between them: %d' % t); same(wrong(s, h, t), [], 'they stay')
    [s.swift(500, 1100, 500, 200, 60) for i in range(8)]; s.settled(); same(place(h), h.page.most(), 'down to its end'); same(wrong(s, h, h.page.most()), [], 'the last rows are above the lower bar'); t = place(h)
    h.layers[0].pattern = 0xF1; k = h.bytes; h.tell_rows(20, [b'\xF1' * ROW] * 30, 1); h.layers[0].rows = lambda: [b'\xF0' * ROW] * 20 + [b'\xF1' * ROW] * 30 + [b'\xF0' * ROW] * 38; s.settled(); same(wrong(s, h, t), [], 'a word in a bar changes'); h.tell_rows(80, [b'\xAA' * ROW] * 30, 1); h.tell_rows(0, [b'\xAA' * 10] * 3, 1); h.tell_rows(0, [b'\xAA' * ROW], 9); s.settled(); same(wrong(s, h, t), [], 'rows that do not fit it are thrown away'); calm(s, h, 'bars')
    h.layers = h.layers[1:]; h.tell_layers(); s.settled(); same(wrong(s, h, t), [], 'the upper one goes: its place is page again'); h.layers = [Layer(1, 0, 0, 0, W, 60), Layer(3, 0, 0, 60, W, 50, 0x81)] + h.layers; h.tell_layers(); s.settled(); same(wrong(s, h, t), [], 'two, one below the other'); s.swipe(500, 500, 500, 900); s.settled(); same(wrong(s, h, place(h)), [], 'and he can go on')
    whole(s, 'bars'); over(s)

def test_bar_goes():
    """21"""
    lost = []; h = Half(Page(1, 60 * H)); s = web(h)
    for i in range(6): # the page's own bar goes away just when he swipes on
        was, h.layers = place(h), [] if h.layers else [Layer(1, 0, 0, 0, W, 100)]; threading.Timer(.15 + i * .03, h.tell_layers).start(); s.swift(500, 1100, 500, 500); s.settled()
        if place(h) < was + 550 or wrong(s, h, place(h)): lost.append((i, place(h) - was, wrong(s, h, place(h))[:2]))
    same(lost, [], 'no swipe is lost when a bar comes or goes'); whole(s, 'a bar that goes'); over(s)

def test_sticker():
    """22, 52"""
    h = Half(Page(1, 20 * H)); h.layers = [Layer(1, 0, 0, 0, W, 88), Layer(2, 2, 800, 1100, 200, 160, 0x99)]; s = web(h); same(wrong(s, h, 0), [], 'something small in front of the page'); s.say('down 500 1100'); [(time.sleep(.02), s.say('move 500 %d' % y)) for y in range(1080, 480, -20)]; time.sleep(.5); mid = s.page(); s.say('up'); s.settled()
    t = place(h); ok(500 <= t <= 620, 'the page goes with his finger: %d' % t); same(wrong(s, h, t, page=mid), [], 'under it'); same(wrong(s, h, t), [], 'at rest, too'); s.swift(500, 1200, 500, 500); s.settled(); t2 = place(h); ok(t2 > t + 900, 'a flick runs on: %d' % (t2 - t)); same(wrong(s, h, t2), [], 'and stops as it should')
    flick(s); time.sleep(.15); s.say('down 500 700'); time.sleep(.3); a = place(h); s.say('up'); s.settled(); ok(t2 + 300 < a and abs(place(h) - a) < 5 and not h.heard('tap'), 'a finger stops it, and presses nothing: %d, %d' % (a, place(h))); s.tap(500, 1400); s.settled(); same(place(h), a + H - 88 - 80, 'a page down')
    h.has, h.ahead = {}, False; h.edition += 1; h.new(); s.settled(); h.layers.append(Layer(3, 2, 100, 300, 333, 77, 0x55)); h.tell_layers(); s.settled(); same(wrong(s, h, 0), [], 'one more, of any width'); h.layers.pop(); h.tell_layers(); s.settled(); same(wrong(s, h, 0), [], 'it goes: there is the page again'); h.layers = []; h.tell_layers(); s.settled(); same(wrong(s, h, 0), [], 'they go'); s.swipe(500, 1100, 500, 700); same(wrong(s, h, top(s)), [], "and it is Ink's paper again: %d" % top(s)); ok(top(s) > 300, 'which moves')
    h.layers = [Layer(i + 1, 2, 50 * i, 60 * i, 40, 50, 0xAA) for i in range(20)]; h.tell_layers(); s.settled(); h.layers = h.layers[:16]; same(wrong(s, h, place(h)), [], 'more than there is room for: the first ones'); h.layers = [Layer(1, 2, 0, 0, W, H), Layer(2, 2, 0, 0, W, H // 4, 0x33), Layer(3, 2, 10, 10, W - 20, H)]; h.tell_layers(); s.settled(); h.layers = h.layers[:2]; same(wrong(s, h, place(h)), [], 'and more dots, too'); over(s)

def test_grabs():
    """25 to 28"""
    h = Half(Page(1, 8 * H)); h.grabs = [(0, 600, W, 300, 2), (100, 2 * H, 600, 700, 1)]; s = web(h); s.swipe(800, 700, 400, 720); s.settled(); g = h.heard('grab'); ok(g and (sum(m[4] for m in g), g[0][1:4], g[-1][6]) == (-400, (h.edition, 800, 700), 0) and all(m[6] for m in g[:-1]), 'a table to the side: %s' % g[-3:]); same(place(h), 0, 'and the page stays')
    s.swipe(500, 700, 500, 400); s.settled(); t = place(h); ok(200 < t <= 300 and len(h.heard('grab')) == len(g), 'up and down there it is the page: %d' % t); s.swipe(500, 1300, 100, 1300); s.settled(); same(len(h.heard('grab')), len(g), 'beside it nothing goes to the side')
    h.tell_page(2 * H - 300, False); h.place = 2 * H - 300; h.rows_due(); s.settled(); k = len(h.heard('grab')); s.swipe(300, 800, 300, 500); s.settled(); g = h.heard('grab')[k:]; ok(g and sum(m[5] for m in g) == -300 and g[0][2:4] == (300, 2 * H + 500) and sum(m[4] for m in g) == 0, 'a list up and down: %s' % g[-2:]); same(place(h), 2 * H - 300, 'and the page stays')
    s.swipe(900, 800, 900, 500); s.settled(); same(place(h), 2 * H, 'beside it he moves the page'); same(wrong(s, h, 2 * H), [], 'and all is right'); s.swipe(900, 1200, 900, 200); s.settled(); s.swipe(900, 1200, 900, 1000); s.settled(); same(wrong(s, h, place(h)), [], 'when it is out of sight, too')
    h.flags, h.grabs = FLAT, []; h.new(Page(6, H)); s.settled(); k = len(h.heard('grab')); s.swipe(300, 300, 700, 900); s.settled(); g = h.heard('grab')[k:]; same((sum(m[4] for m in g), sum(m[5] for m in g)), (400, 600), 'a flat page: every finger'); same(wrong(s, h, 0), [], 'which stays'); ok(len(g) < 9, 'and not a word for each dot: %d' % len(g)); over(s)

# ---- another shape ----

def test_larger():
    """29"""
    h = Half(Page(1, 8 * H)); wide = []
    def answer(h, name, v):
        if name != 'larger': return False
        wide.append(v); time.sleep(.2); p = Page(1, 16 * H, 2 * W, dark=h.page.dark) if v[3] > 1080 else Page(1, 8 * H, dark=h.page.dark) if v[3] < 920 else h.page
        if p is not h.page: h.edition += 1; h.has = {}
        h.page, h.place = p, 1000; h.tell_page(1000, False, 300 if p.wide > W else 0); h.tell_layers(); h.rows_due(); return True
    h.answer = answer; s = web(h); s.two(((500, 600), (500, 300)), ((560, 800), (560, 1100))); s.settled(.7); same(len(wide), 1, 'two fingers are told once'); ok(wide and abs(wide[0][1] - 530) < 40 and abs(wide[0][2] - 700) < 40 and wide[0][3] > 2000, 'where and how much: %s' % wide); same(wrong(s, h, 1000, 300), [], 'the larger page, where the computer says')
    s.swipe(800, 700, 400, 700, 400); s.settled(); ok(h.heard('at')[-1][2] == 1000, 'to the side: its rows stay'); x = [x for x in range(600, 760) if not wrong(s, h, 1000, x, 0, 200)]; ok(x, 'he sees more of it to the right'); s.swipe(500, 1100, 506, 700, 400); s.settled(); y = place(h); ok(1300 < y <= 1400, 'down: %d' % y); ok(x and not wrong(s, h, y, x[0]), 'and it does not sway'); s.swipe(200, 300, 600, 900, 400); s.settled(); y = place(h); ok(700 < y < 900, 'across: %d' % y); ok(any(not wrong(s, h, y, k) for k in range(x[0] - 420 if x else 0, x[0] - 330 if x else 1)), 'both at once')
    s.swift(500, 1200, 500, 500); s.settled(); ok(place(h) > y + 900, 'a flick runs on'); n = len(wide); s.two(((500, 600), (500, 580)), ((560, 800), (560, 820)), ms=250); s.settled(.7)
    s.two(((500, 200), (500, 500)), ((560, 1200), (560, 900))); s.settled(.7); ok(len(wide) > n, 'smaller'); same(wrong(s, h, 1000), [], 'the page as wide as the glass'); s.swipe(500, 1100, 500, 700); same(wrong(s, h, top(s)), [], "and Ink's paper"); h.answer = lambda h, name, v: name == 'larger'; s.two(((500, 600), (500, 300)), ((560, 800), (560, 1100))); time.sleep(3); s.settled(); same(wrong(s, h, place(h)), [], 'no answer: as before'); over(s)

def test_looks():
    """30, 31, 32"""
    h = Half(Page(1, 8 * H)); h.layers = [Layer(1, 0, 0, 0, W, 88)]; s = web(h); s.swipe(500, 1100, 500, 700); s.settled(); y = place(h); s.bar(); k = len(h.said); h.slow = .4; s.tap(*ZOOM); t = time.time(); until(lambda: any(m[0] == 'here' and m[3] == 250 for m in h.said[k:]), 'larger letters are asked for'); time.sleep(.1); same(wrong(s, h, y, y0=BAR + 6), [], 'meanwhile he sees the page as it was'); h.slow = 0; time.sleep(.6); s.bar(); s.settled(); same(wrong(s, h, place(h)), [], 'and then the new one')
    s.dark(); s.settled(.6); same(h.said and [m for m in h.said if m[0] == 'here'][-1][2:4], (1, 250), 'dark: told'); same(h.page.dark, 1, 'the page is black'); same(wrong(s, h, place(h)), [], 'as the computer has made it'); s.swipe(500, 1100, 500, 700); s.settled(); same(wrong(s, h, place(h)), [], 'and it moves')
    s.home(); k = len(h.said); [os.kill(p, signal.SIGKILL) for p in s.pid()]; time.sleep(.4); s.open(); same(h.said[k:] and [m for m in h.said[k:] if m[0] == 'here'][0][3], 250, 'the size of the letters stays, also when the app was ended'); s.settled(); same(wrong(s, h, place(h)), [], 'and the page'); over(s)

def test_turned():
    """32: Rotate, on a page that we move ourselves"""
    h = Half(Page(1, 8 * H)); h.layers = [Layer(1, 0, 0, 0, W, 88), Layer(2, 2, 800, 1100, 200, 160, 0x99)]; s = web(h); s.swipe(900, 30, 900, 400); s.tap(880, 372); s.tap(1000, 1300); s.settled(.6); same(s.state()['turned'], '1', 'Rotate turns the page'); same([m for m in h.said if m[0] == 'here'][-1][4:6], (H, W), 'the computer hears of the new shape'); a = s.page()
    s.swipe(300, 700, 700, 700); s.settled(); ok(place(h) > 300, 'he scrolls it as he holds it: %d' % place(h)); s.swipe(1040, 900, 640, 900); time.sleep(.3); over(s)

# ---- what he taps and holds ----

def test_pressed():
    """33, 34, 42 of the list there"""
    def answer(h, name, v):
        if name == 'touch' and v[2] - (h.place if not v[3] else 0) < 700: time.sleep(late[0]); h.pressed(v[3], v[1] - 60, v[2] - 20, 160, 44) if v[3] != 1 else h.pressed(1, 20, 10, 100, 50); return True
        return name in ('touch', 'tap')
    late = [0]; h = Half(Page(1, 6 * H), answer); h.layers = [Layer(1, 0, 0, 0, W, 88)]; s = web(h); s.swipe(500, 1100, 500, 700); s.settled(); y = place(h); a = s.bits()
    for late[0] in (0, .1):
        s.say('down 500 500'); time.sleep(.35); b = s.bits(); s.say('up'); s.settled(); dark = [r for r in range(H) if a[r * ROW:r * ROW + ROW] != b[r * ROW:r * ROW + ROW]]; same((dark[:1], dark[-1:]), ([480], [523]), 'what lies under his finger turns dark'); same(h.heard()[-1], ('tap', h.edition, 500, y + 500, 0), 'and he taps it'); same(s.bits(), a, 'it is as before')
    s.say('down 100 30'); time.sleep(.3); b = s.bits(); s.say('up'); s.settled(); dark = [r for r in range(H) if a[r * ROW:r * ROW + ROW] != b[r * ROW:r * ROW + ROW]]; same((dark[:1], dark[-1:]), ([10], [59]), 'in a bar, too'); same(h.heard()[-1], ('tap', h.edition, 100, 30, 1), 'there it counts from the corner of the bar')
    s.say('down 500 900'); time.sleep(.3); same(s.bits(), a, 'nothing lies there: nothing turns dark'); s.say('up'); s.settled(); same(h.heard()[-1][:1], ('tap',), 'but it is told'); over(s)

def test_words():
    """35, 36"""
    link = ['']
    def answer(h, name, v):
        if name in ('hold', 'hold_to'): # as the real one: after HOLD always an answer, after HOLD TO only when the marks have changed
            was, boxes[:] = list(boxes), [(v[3], 100, (y + 600) - 20, 400, 40), (v[3], 60, (y + 600) + 28, 300, 40)][:1 + (name == 'hold_to' and v[1] > 400)]; time.sleep(.05)
            if name == 'hold' or was != boxes: h.tell_marked(*boxes, link=link[0])
            return True
        if name == 'words': time.sleep(late[0]); h.tell_words('two words\nand more', 'before them', 'after them'); return True
    late, boxes, y = [0], [], 0; h = Half(Page(1, 6 * H, new={}), answer); s = web(h); s.swipe(500, 1100, 500, 700); s.settled(); y = place(h); a = s.page(); s.swipe(300, 600, 500, 660, 300, hold=.8); s.settled(); b = s.page()
    grey = lambda r: any(b'\0\xff' * 4 in b[q * W + 120:q * W + 137] for q in (r, r + 1)) and a[r * W + 120:r * W + 137] == b'\xff' * 17; ok(all(map(grey, [*range(582, 617), *range(630, 649)])) and not any(map(grey, [*range(540, 578), *range(621, 626)])), 'the words he slides over are marked: %s' % h.heard()[-3:]); ok(len(h.heard('hold_to')) < 14 and h.heard('hold_to')[-1][2:4] == (500, y + 660), 'not a question for every dot, and the last one is where he lifts: %s' % h.heard('hold_to')[-2:]); same(len(boxes), 2, 'two lines are marked')
    late[0] = .6; same(h.heard()[-1][0], 'words', 'the words are fetched when the menu opens')
    rows = kit_menu(s, a); s.tap(*rows[0]); until(lambda: h.computer.board == b'two words\nand more', 'Copy: %r' % h.computer.board, 4); s.settled(2); same(h.heard()[-1], ('hold_off',), 'and the marks go'); same(s.page(), a, 'all is as before')
    s.hold(300, 600); s.settled(); s.tap(*kit_menu(s, a)[2]); until(lambda: any('two words' in t for t in h.computer.notes().values()), 'Share: a note on the computer', 8); note = ' '.join(h.computer.notes().values()); ok('Example page 1' in note and 'https://www.example.com/page1' in note, 'with title and address'); s.settled(2.5)
    link[0] = 'https://c.example/x'; s.hold(300, 600); s.settled(); r = kit_menu(s, a, ('Open', 'Copy address')); OUT and s.picture(OUT + '/link.png'); same(len(r), 2, 'a link: Open, Copy address'); s.tap(*r[1]); until(lambda: h.computer.board == b'https://c.example/x', 'its address', 4); s.settled(2); s.hold(300, 600); s.settled(); h.answer = lambda h, name, v: name == 'tap'; s.tap(*kit_menu(s, a)[0]); s.settled(); same([m for m in h.heard() if m[0] == 'tap'][-1:], [('tap', h.edition, 300, y + 600, 0)], 'Open is a tap on it')
    h.answer = answer; link[0] = ''; s.hold(300, 600); s.settled(); h.new(Page(2)); s.settled(); same(wrong(s, h, 0), [], 'another page: the marks go with the old one'); s.back(); s.settled(); over(s)
sys.path.insert(0, ROOT + '/ink/kit/test'); import tools
def kit_menu(s, before, names=('Copy', 'Ask', 'Share')):
    """The middle of each tool in the row that has come up, by its lower edge."""
    now = s.page(); new = [r for r in range(H) if now[r * W:r * W + W] != before[r * W:r * W + W]]; r = new[-1] - 60 # through the words of the row; its frame is the first and the last black there that was not
    at = [x for x in range(W) if now[r * W + x] == 0 and before[r * W + x] != 0]; x, wide = at[0], at[-1] - at[0]
    ok(abs(20 + sum(tools.PART[n] for n in names) - wide) < 60, 'the row is as wide as its tools: %d' % wide); return [(x + tools.part(names, n), r) for n in names]

# ---- typing ----

class Field:
    """A field of the page with real letters in it, as the computer draws them: here each letter is a box of its own, so that every row says what stands there."""
    def __init__(self, h, x=200, row=300, wide=600, where=0, kind=1): self.h, self.x, self.row, self.wide, self.where, self.kind, self.before, self.after, self.on = h, x, row, wide, where, kind, '', '', False
    def tell(self, tapped=0):
        f = self; f.h.field = dict(kind=f.kind, cursor=(f.where, f.x + 16 * len(f.before), f.row + 10, 0, 40), box=(f.where, f.x, f.row, f.wide, 60), before='' if f.kind == 5 else f.before, after='' if f.kind == 5 else f.after) if f.on else None; f.h.tell_field(tapped)
    def draws(self):
        d = bytearray(ROW)
        for i, c in enumerate((self.before + self.after)[:40]): d[self.x // 8 + 2 * i] = 0xFF if self.kind == 5 else ord(c) & 255
        for r in range(self.row + 14, self.row + 44): self.h.page.new[r] = bytes(d)
        self.h.changes()
    def answer(self, h, name, v):
        if name == 'tap': self.on = v[3] == self.where and self.x <= v[1] < self.x + self.wide and self.row <= v[2] < self.row + 60; self.tell(1); return True
        if name == 'do' and v[0] == 6: self.on = False; self.tell(); return True
        if name not in ('type', 'key', 'replace', 'move'): return False
        h.written = v[0]
        if name == 'type': self.before += v[1]
        elif name == 'replace': self.before = self.before[:len(self.before) - v[1]] + v[2]
        elif name == 'move': n = max(0, min(len(self.before + self.after), len(self.before) + v[1])); self.before, self.after = (self.before + self.after)[:n], (self.before + self.after)[n:]
        elif v[1] == 'Backspace': self.before = self.before[:-1]
        elif v[1] == 'Enter' and self.kind == 2: self.before += '\n'
        time.sleep(self.slow); self.tell(); self.draws(); return True
    slow = 0

def test_typing():
    """37, 39, 41, 42, 47"""
    h = Half(Page(1, 6 * H)); f = Field(h); h.answer = f.answer; s = web(h); s.tap(300, 330); s.settled(); same(s.page()[1300 * W:] == b'\xff' * W * 148, False, 'the keyboard is there'); a = s.bits(0, 840)
    s.type('hello'); until(lambda: f.before == 'hello', 'letters'); s.settled(); same(wrong(s, h, 0, y0=0, y1=300) + wrong(s, h, 0, y0=370, y1=840), [], 'around it nothing changes'); s.key(DELETE); until(lambda: f.before == 'hell', 'Backspace: %r' % f.before); s.type('o wor'); until(lambda: f.before == 'hello wor', 'and on: %r' % f.before); s.settled()
    cursor = lambda n: [r for r in range(300, 360) if s.page()[r * W + f.x + 16 * n + 1] < 60]; ok(len(cursor(9)) >= 30, 'the cursor stands behind it: %s' % cursor(9)[:2])
    f.slow = .8; black = lambda: (lambda p: sum(p[r * W + x] < 100 for r in range(312, 348) for x in range(f.x + 148, f.x + 164)))(s.page()); n = black(); s.type('X'); time.sleep(.3); ok(black() > n + 30 and not h.page.new[320][(f.x + 144) // 8], 'a letter is seen before the page has it: %d, %d' % (n, black())); time.sleep(1); s.settled(); b = s.bits(0, 840); want = glass(h, 0); same([r for r in range(840) if not 310 <= r < 350 and b[r * ROW:r * ROW + ROW - 4] != want[r][:ROW - 4]], [], 'then it is the page itself')
    f.slow = 0; n = len(f.before); h.computer.types(key='Left'); until(lambda: len(f.before) == n - 1, 'the cursor goes'); s.type('Y'); until(lambda: (f.before[-1:], f.after) == ('Y', 'X'), 'and a letter comes in there: %r %r' % (f.before, f.after)); h.computer.types(key='Alt+Left'); until(lambda: h.heard('key')[-1][2] == 'Alt+Left', 'keys of his computer go as they are')
    x = [m[1] for m in h.heard('type', 'key', 'replace', 'move')]; same(x, list(range(x[0], x[0] + len(x))), 'every message has its number'); s.key(ENTER); until(lambda: h.heard('key')[-1][2] == 'Enter', 'Enter'); h.computer.types(paste='pasted words ' * 90); until(lambda: 'pasted words ' * 90 in f.before, 'a long paste, all of it: %d' % len(f.before), 8)
    s.tap(300, 700); s.settled(); same(wrong(s, h, 0, y0=370), [], 'a tap beside it: the keyboard goes'); over(s)

def test_low_field():
    """38: under the keyboard, in the page and in a bar"""
    h = Half(Page(1, 6 * H)); f = Field(h, row=1200); h.answer = f.answer; s = web(h); s.tap(300, 1230); s.settled(); y = place(h); ok(400 < y < 700, 'the page goes up until he sees the field: %d' % y); same(wrong(s, h, y, y0=0, y1=1190 - y), [], 'as it should'); s.type('seen'); until(lambda: f.before == 'seen', 'and he types'); s.settled(); same(place(h), y, 'it stays there')
    s.back(); s.settled(); same(h.heard('do')[-1:], [('do', 6)], 'he closes the keyboard: the field loses the cursor'); same(wrong(s, h, place(h)), [], 'and the page is whole')
    h.layers = [Layer(1, 1, 0, H - 200, W, 200)]; f = Field(h, row=60, where=1); h.answer = f.answer; h.tell_layers(); s.settled(); y = place(h); s.tap(300, H - 110); s.settled(); lift = 200 - 0 + KEYS * 0; got = [k for k in range(300, 700) if not wrong(s, h, y, y0=0, y1=840, lift={1: k})]; ok(got, 'a field in the lower bar: the bar stands above the keyboard, the page above it'); s.tap(300, 300); s.settled(); same(wrong(s, h, place(h)), [], 'and goes back'); over(s)

def test_other_mind():
    """40: the page makes something else of it. 37: a password, a number, a large field"""
    h = Half(Page(1, 6 * H)); f = Field(h); h.answer = f.answer; s = web(h); usual = f.answer
    def shouts(h, name, v):
        if name == 'type': v = [v[0], v[1].upper()]
        return usual(h, name, v)
    h.answer = shouts; s.tap(300, 330); s.settled(); s.type('abc'); until(lambda: f.before == 'ABC', 'it takes capitals'); s.settled(); same(wrong(s, h, 0, y0=0, y1=310) + [r for r in wrong(s, h, 0, y0=310, y1=360) if s.bits(r, r + 1)[:f.x // 8 + 5] != h.page.row(r)[:f.x // 8 + 5]], [], 'and that is what he sees')
    h.answer = usual; f.on = False; f.tell(); s.settled(); f.kind, f.before = 5, ''; s.tap(300, 330); s.settled(); f.slow = .6; n = s.page()[300 * W:360 * W]; s.type('Q'); time.sleep(.3); now = s.page(); same([r for r in range(60) if n[r * W + f.x + 6:r * W + f.x + 40] != now[(300 + r) * W + f.x + 6:(300 + r) * W + f.x + 40]], [], 'a password: we show no letter of it'); time.sleep(.7); f.slow = 0
    f.on = False; f.tell(); s.settled(); f.kind, f.before = 2, ''; s.tap(300, 330); s.settled(); s.type('ab'); s.key(ENTER); s.type('cd'); until(lambda: f.before == 'ab\ncd', 'a large field: %r' % f.before); s.settled(); over(s)

def test_address():
    """43, 44, 45, 46"""
    h = Half(); s = web(h); s.bar(); s.tap(*ADDRESS); s.settled(); s.type('news.example/a b'); s.settled(); s.key(ENTER); until(lambda: h.heard('go') == [('go', 'news.example/a b')], 'an address: %s' % h.heard()); s.settled(); h.answer = lambda h, name, v: name == 'do'
    s.tap(*BACK); s.tap(*FORWARD); s.tap(*RELOAD); s.tap(*SAVE); s.tap(*TO); same(h.heard('do'), [('do', 1), ('do', 3), ('do', 5), ('do', 7)], 'the tools; Forward is grey'); h.forward = [(Page(1), 0)]; h.tell_page(); s.settled(1.8); s.tap(*FORWARD); same(h.heard('do')[-1], ('do', 2), 'and then it is not')
    a = s.page()[:120 * W]; h.say(LOADING, b'\x32'); s.settled(); b = s.page()[:120 * W]; line = [x for x in range(W) if a[98 * W + x] > 200 > b[98 * W + x] or a[94 * W + x] > 200 > b[94 * W + x] or a[103 * W + x] > 200 > b[103 * W + x]]; ok(line and 480 < max(line) < 580, 'half of it is here: %s' % line[-1:]); h.say(LOADING, b'\x64'); s.settled(); n = sum(x != y for x, y in zip(s.page()[:120 * W], a)); ok(n < 12, 'all of it: %d dots differ' % n)
    h.say(SAVED, b'A fine article.epub\0'); s.settled(); same(open(s.dir + '/saved').read(), 'A fine article.epub\n', 'saved: it is in his list'); h.say(SAVED, b'../x.epub\0'); time.sleep(.3); same(open(s.dir + '/saved').read(), 'A fine article.epub\n', 'but no name that leads elsewhere'); over(s)

def test_typed():
    """57: whatever the page does while he types an address, at any letter: loads itself again, goes on, falls, gets another title, a field, a word, closes, and the line breaks"""
    c = random.Random(int(os.environ.get('CHANCE', 0)) or 5); h = Half(Page(1, 6 * H)); s = web(h); n = [1]
    def other(): n[0] += 1; h.new(Page(n[0], c.choice((0, 700, 6 * H, 30 * H)), dark=h.page.dark), c.randrange(300))
    def field(tapped): h.field = dict(kind=c.choice((1, 2, 5)), cursor=(0, 300, 500, 0, 40), box=(0, 200, 490, 600, 60), before='what the page has', after=' there'); h.tell_field(tapped)
    def nothing(): h.field = None; h.tell_field()
    def breaks(): h.cut(); time.sleep(c.random() * .3); h.connect()
    does = dict(again=h.new, other=other, title=lambda: h.tell_page(0, title='Now it is called so'), above=lambda: h.inserts(0, 48), falls=lambda: h.sentence('The website does not answer.', 1), word=lambda: h.sentence('Still loading.'), start=lambda: h.tell_page(0, False, address=''),
                field=lambda: field(0), tapped=lambda: field(1), nothing=nothing, closes=lambda: h.say(LEAVE), loads=lambda: h.say(LOADING, bytes([c.randrange(101)])), sticks=lambda: (h.layers.append(Layer(1 + len(h.layers), 2, 700, 300, 200, 100)) if len(h.layers) < 3 else h.layers.clear()) or h.tell_layers(), breaks=breaks)
    todo = list(does) * 2; c.shuffle(todo)
    for i in range(0, len(todo), 7):
        words, now = 'www.example%d.org/a/way?b=%d' % (i, i * i), todo[i:i + 7]; nothing(); h.layers.clear(); h.new(Page(100 + i, 6 * H)); s.settled(); s.bar(); s.tap(*ADDRESS); at = sorted(c.randrange(1, len(words)) for _ in now); k = 0
        for j, a in enumerate(words):
            while k < len(now) and at[k] == j: does[now[k]](); k += 1; time.sleep(c.random() * .15)
            s.type(a if a != 'w' else 'wx'); a == 'w' and s.key(DELETE); time.sleep(c.random() * .03)
        until(lambda: h.computer and any(w == 'here' for w, _ in h.computer.told), 'the line is there', 8); s.key(ENTER)
        if not until(lambda: h.heard('go')[-1:] == [('go', words)], 'while %s: %s, not %s' % (now, h.heard('go')[-1:], words), 3): break
        s.settled(); s.bar()
    over(s)

def test_goes():
    """8, 57: an address when the line breaks: before he presses go, and after"""
    h = Half(); s = web(h); here = lambda: until(lambda: h.computer and any(w == 'here' for w, _ in h.computer.told), 'the line is there', 8)
    s.bar(); s.tap(*ADDRESS); s.type('www.exam'); h.cut(); s.type('ple.org'); s.key(ENTER); time.sleep(.3); s.tap(500, 700); h.connect(); here(); until(lambda: h.heard('go')[-1:] == [('go', 'www.example.org')], 'he presses go before anybody knows that the line is broken, and taps the page because nothing happens: it goes when it is back: %s' % h.heard('go')[-1:], 4)
    s.settled(); k = len(h.heard('go')); h.cut(); time.sleep(.3); h.connect(); here(); s.settled(); same(len(h.heard('go')), k, 'but only once')
    s.tap(*ADDRESS); s.type('news.exam'); k0 = files_open(s.dir + '/ink.log').read().count('no computer'); h.cut(); until(lambda: files_open(s.dir + '/ink.log').read().count('no computer') > k0, 'the line is known to be broken', 40); s.type('ple'); s.key(ENTER); s.settled(); h.connect(); here(); s.settled(); same(len(h.heard('go')), k, 'nobody could hear it')
    s.key(ENTER); until(lambda: h.heard('go')[-1:] == [('go', 'news.example')], 'but what he has typed is still there: %s' % h.heard('go')[-1:]); over(s)

def test_away():
    """8: what needs the computer, when it is not there"""
    h = Half(); s = web(h, saved=['An article.epub']); open(s.dir + '/docs/An article.epub', 'w').close(); s.bar(); s.settled(); h.cut(); time.sleep(6.5); s.settled(); a = s.page(); s.tap(*RELOAD); same(s.page(), a, 'its tools are grey'); s.tap(500, 700); s.settled(); ok(s.page() != a, 'a tap on the page: he is told'); time.sleep(5.2); same(s.page(), a, 'for a moment'); s.back(); s.settled(); s.tap(500, 470); until(lambda: s.state()['front'] == 'books', 'Back leads to what he has saved'); over(s)

def test_white(): # 67
    for way in ('nobody is there', 'somebody is there, and says nothing'):
        h = Half(Page(1, 9 * H), ahead=False); s = web(h); quiet = way.startswith('some')
        if quiet: h.deaf = True
        else: h.cut()
        for _ in range(12):
            if top(s) < 2 * H: s.swipe(500, 1200, 500, 200, 200)
        s.settled(); time.sleep(1.6); dark = lambda: [y for y in range(H) if any(s.bits(y, y + 1)[:ROW - 4])]
        a = dark(); ok(a and a[-1] - a[0] < 100 and 300 < a[0] < 1000, way + ': one line in the middle of the white says so: %s' % a[:3])
        y = top(s); s.swipe(500, 1200, 500, 700); s.settled(); ok(top(s) > y + 300, way + ': he can go on in the white: from %d to %d' % (y, top(s))); time.sleep(1.4); ok(dark(), way + ': and is told again'); y = top(s)
        if quiet: h.deaf = False
        else: h.connect()
        until(lambda: not wrong(s, h, top(s)), way + ': the rows come by themselves, and nothing else is there', 12); same(top(s), y, way + ': he is where he was'); over(s)
def test_send():
    """47: two fingers up: Ink's own way, with the words of the page"""
    words = 'The first line, with an \u00e9.\n\nAnother paragraph. ' * 1500; d = words.encode(); pieces = [d[i:i + 29999] for i in range(0, len(d), 29999)]
    def reads(h, name, v): return name == 'do' and v[0] == 8 and ([h.say(READS, bytes([i < len(pieces) - 1]) + x + b'\0') for i, x in enumerate(pieces)] or True)
    h = Half(answer=reads); s = web(h); note, picture = h.computer.sent(s); ok('Example page 1' in note and 'https://www.example.com/page1' in note, 'title and address are in it: %r' % note[:200]); ok(picture, 'and the picture')
    ok(words.strip() in note.replace('\r', ''), 'and all words of the page: %d of %d' % (len(note), len(words))); h.say(SHARED, b'Example\0'); s.settled()
    h.answer = lambda h, name, v: name == 'do'; note, picture = h.computer.sent(s); ok('The text of the page is not here.' in note, 'the computer does not answer: it says so: %r' % note[-200:]); over(s)

# ---- films ----

def film(s, h, **k):
    """A film that plays, and that he sees."""
    f = Film(h, **k); until(lambda: s.film()['whole'] == 15, 'its picture is on the glass'); return f
def black(s, x, y, w, high): p = s.page(); d = b''.join(p[(y + r) * W + x:(y + r) * W + x + w] for r in range(0, high, 7)); return sum(v < 128 for v in d) / len(d)
def parts(h): return [list(m[2:]) for m in h.said if m[0] == 'part']
def quick(s, *at):
    time.sleep(.3)
    for x, y in at: s.say('down %d %d' % (x, y)); time.sleep(.06); s.say('up'); time.sleep(.1)
    time.sleep(.5)

def test_film():
    """57, 58, 60: his finger on a film"""
    h = Half(Page(1, 6 * H)); s = web(h); f = film(s, h); same(parts(h)[-1], [0, 0, W, 600, 0], 'the computer hears where it is seen'); until(lambda: black(s, 0, 300, W, 600) > .99, 'and he sees it'); same(wrong(s, h, 0, y1=300) + wrong(s, h, 0, y0=900), [], 'in the page')
    s.tap(500, 500); x = s.film(); same(x['runs'], 0, 'a tap: it stands at once'); until(lambda: f.happened, 'the computer hears it'); what, at = f.happened[-1]; same(what, 2, 'stop'); ok(abs(at - x['ms']) < 60, 'where it stands on the glass: %d, %d' % (at, x['ms']))
    f.flags |= WANTS; f.tells(last=0); time.sleep(.3); f.flags &= ~WANTS; s.tap(500, 500); until(lambda: f.happened[-1] == (1, 0), 'a word from before his finger changes nothing: the next tap sets it going: %s' % f.happened); until(lambda: s.film()['runs'], 'and it goes')
    f.flags &= ~WANTS; f.goes(); f.tells(); time.sleep(.3); s.tap(500, 500); until(lambda: f.happened[-1] == (1, 0) and len(f.happened) == 3, 'the page itself had stopped it, and he sees that: %s' % f.happened); same(h.heard('tap', 'touch'), [], 'nothing of that is a tap on the page')
    n = f.now(); quick(s, (950, 500), (950, 500), (950, 500)); got = [(a, round(b - n, -4)) for a, b in f.happened[3:]]; same(got, [(3, 10000), (3, 20000)], 'two quick taps at the right: ten seconds on, and another tap ten more'); quick(s, (90, 500), (90, 500)); ok(f.happened[-1][0] == 3 and f.now() < n + 17000, 'at the left: back')
    k = len(f.happened); s.say('down 500 500'); time.sleep(.8); a = black(s, 400, 540, 272, 120); s.say('move 675 500'); time.sleep(.2); s.say('up'); same(f.happened[k:], [(4, 150)] if len(f.happened) == k + 1 else [(4, 125), (4, 150)], 'he holds it, and his finger goes to the right: faster'); ok(a < .97, 'the speed stands over the film: %.2f' % a); time.sleep(1.2); ok(black(s, 0, 300, W, 600) > .99, 'and goes')
    over(s)

def test_buttons():
    """58"""
    h = Half(Page(1, 6 * H)); s = web(h); f = film(s, h); strip = lambda: black(s, 0, 810, W, 88) < .5; ok(not strip(), 'no buttons without his finger'); s.tap(500, 880); until(strip, 'a tap at its lower edge brings them'); same(f.happened, [], 'and does nothing else'); time.sleep(4.2); ok(not strip(), 'after four seconds they go')
    s.tap(500, 880); s.tap(844, 854); s.tap(932, 854); same(f.happened, [(5, 1), (6, 0)], 'silent; without the words'); s.tap(400, 854); what, at = f.happened[-1]; ok(what == 3 and 200000 < at < 400000, 'a tap on the line goes there: %s' % f.happened)
    s.swipe(300, 854, 600, 854); what, at2 = f.happened[-1]; same(len(f.happened), 4, 'his finger on the line: only where it lifts'); ok(what == 3 and at2 > at, 'goes there: %s' % f.happened); s.tap(52, 854); same(f.happened[-1][0], 2, 'stop'); time.sleep(4.5); ok(strip(), 'while it stands they stay'); s.tap(52, 854); same(f.happened[-1], (1, 0), 'on'); time.sleep(4.5); ok(not strip(), 'and go')
    f.box = [0, 100, 300, 260, 160]; f.tells(); until(lambda: s.film()['wide'] == 256, 'a small film'); s.tap(230, 450); time.sleep(.3); same([m for m in f.happened[6:]], [], 'has no room for them'); s.tap(230, 340); same(f.happened[-1][0], 2, 'and stops as any other'); over(s)

def test_film_away():
    """59: what he does not see stands, and his place in the page is never changed by it"""
    h = Half(Page(1, 8 * H)); s = web(h); f = film(s, h); s.swipe(500, 1200, 500, 1000); same([bool(p[2]) for p in parts(h)], [True, False, True], 'he moves the page: nothing of it is seen, so the computer lets it stand, and then it is there again: %s' % parts(h)); until(lambda: s.film()['runs'], 'and goes on')
    y = place(h); ok(180 <= y <= 260, 'as far as his finger: %d' % y); same(parts(h)[-1], [0, max(0, y - 300), W, 600 - max(0, y - 300), 0], 'the part that he sees'); until(lambda: s.film()['whole'] == 15 and black(s, 0, 300 - y, W, 600) > .99, 'is on the glass'); same(wrong(s, h, y, y1=max(0, 300 - y)) + wrong(s, h, y, y0=900 - y), [], 'and the page around it')
    s.swipe(500, 1300, 500, 300); time.sleep(.6); same((f.since, s.film()['runs']), (None, 0), 'he scrolls it away: it stands'); same(parts(h)[-1], [0, 0, 0, 0, 0], 'nothing of it is seen'); y = place(h); s.settled(); same(wrong(s, h, y), [], 'the page is there'); time.sleep(1); same((place(h), top(s)), (y, y), 'at its place')
    s.swift(500, 300, 500, 1400); s.swift(500, 300, 500, 1400); until(lambda: s.film()['runs'], 'back again: it goes on', 8); same(f.happened, [], 'all that was not his doing, and we do not say that it was'); s.tap(500, 500); k = len(f.happened); s.swipe(500, 1300, 500, 200); s.settled(); s.swift(500, 300, 500, 1400); s.swift(500, 300, 500, 1400); s.settled(); time.sleep(.5); same((f.happened[k:], s.film()['runs']), ([], 0), 'he had stopped it himself: then it stays so')
    s.tap(500, 500); until(lambda: s.film()['runs'], 'on'); k = len(f.happened); s.swipe(900, 30, 900, 400); until(lambda: f.covered and not s.film()['runs'], 'a sheet: Ink says it'); s.tap(1000, 1300); until(lambda: not f.covered and s.film()['runs'], 'and that it is gone'); same(f.happened[k:], [], 'we say nothing of it')
    s.bar(); until(lambda: parts(h)[-1][1] == 0 and s.film()['runs'], 'our bar'); s.home(); until(lambda: h.said[-1][0] == 'away', 'he goes elsewhere'); time.sleep(.3); same(s.film()['runs'], 0, 'it stands'); s.open(); time.sleep(.5); same((s.film()['runs'], f.happened[k:]), (0, []), 'and stands still when he comes back'); s.tap(500, 500); same(f.happened[-1], (1, 0), 'until he lets it go'); over(s)

def test_large():
    """61: as large as the glass"""
    h = Half(Page(1, 8 * H)); s = web(h); s.swipe(500, 900, 500, 800); y = place(h); f = film(s, h, row=y + 300); n = len(h.heard('here')); s.tap(500, 880); s.tap(1020, 854); until(lambda: parts(h)[-1] == [0, 0, W, H, 1], 'the button'); until(lambda: s.film()['whole'] == 15 and black(s, 0, 424, W, 600) > .99, 'it stands in the middle'); same(black(s, 0, 0, W, 400) + black(s, 0, 1150, W, 290), 0, 'on nothing')
    s.swipe(500, 1200, 500, 600); s.tap(500, 700); same(f.happened[-1][0], 2, 'a tap stops it'); s.tap(500, 700); s.back(); until(lambda: parts(h)[-1] == [0, 0, W, 600, 0], 'back: it lies in the page again: %s' % parts(h)[-1]); s.settled(); same((place(h), wrong(s, h, y, y1=300) + wrong(s, h, y, y0=900)), (y, []), 'which is as it was'); same([a for a, b in f.happened], [2, 1], 'the page need not hear of that')
    f.flags |= LARGE; f.tells(); until(lambda: parts(h)[-1] == [0, 0, W, H, 1], 'the page shows it large: so do we'); s.back(); until(lambda: f.happened[-1] == (7, 0), 'back: the page has to do it, too'); until(lambda: parts(h)[-1] == [0, 0, W, 600, 0], 'and it lies in it')
    s.swipe(900, 30, 900, 400); s.tap(880, 372); until(lambda: s.film()['turned'] and parts(h)[-1] == [0, 0, H, W, 1], 'Rotate turns the film, and it is large: %s' % parts(h)[-1]); until(lambda: s.film()['whole'] == 15, 'its picture'); same(len(h.heard('here')), n, 'the page has not changed its shape'); s.swipe(536, 5, 536, 420); until(lambda: parts(h)[-1][4] == 0, 'back, from the left edge as he holds it now: %s' % parts(h)[-1]); s.settled(); same(s.state()['turned'], '1', 'Rotate is one switch: the page lies sideways, too'); s.say('rotate'); s.settled(.6); y = place(h); f = s.film(); same((s.state()['turned'], wrong(s, h, y, y1=max(0, parts(h)[-1][1]))), ('0', []), 'and upright again: %s, %s' % (parts(h)[-1], y)); over(s)

def test_said():
    """62: what is said in it"""
    h = Half(Page(1, 6 * H)); s = web(h); f = film(s, h); t = int(f.now()); low = lambda: black(s, 0, 845, W, 55); f.says(t + 1000, t + 3000, 'The first words.'); time.sleep(.3); ok(low() > .99, 'it came early'); until(lambda: low() < .98, 'at its time it is there', 1.4); f.says(t + 3000, t + 60000, 'And now others, which are longer.'); a = low(); until(lambda: low() < a - .02, 'then the next', 3); ok(black(s, 0, 300, W, 540) > .99, 'only at the lower edge')
    f.flags &= ~SAID; f.tells(); until(lambda: low() > .99, 'he does not want them'); f.flags |= SAID; f.tells(); until(lambda: low() < .98, 'he does'); s.tap(500, 880); s.tap(1020, 854); until(lambda: parts(h)[-1][4] == 1 and s.film()['whole'] == 15 and black(s, 0, 424, W, 600) > .99, 'large: they do not lie on it'); s.settled(); ok(black(s, 0, 1026, W, 60) > .005, 'but below'); over(s)

def test_over():
    """63, 64: what is not the film's; a film in a bar"""
    h = Half(Page(1, 6 * H)); s = web(h); h.answer = lambda h, name, v: name == 'tap'; f = film(s, h, over=[(800, 40, 200, 80)]); s.tap(900, 380); until(lambda: h.heard('tap')[-1:] == [('tap', h.edition, 900, 380, 0)], '"Skip" is the page\'s'); same(f.happened, [], 'and not the film\'s'); s.tap(700, 380); same(f.happened[-1][0], 2, 'beside it is the film')
    f.number += 1; f.flags = WANTS; f.tells(); until(lambda: s.film()['stream'] == 2 and s.film()['whole'] == 15, 'a picture that only moves'); k = len(f.happened); s.tap(500, 500); same((h.heard('tap')[-1][2:], len(f.happened)), ((500, 500, 0), k), 'a tap on it is the page\'s'); s.swipe(500, 1200, 500, 1000); s.settled(); same(len(f.happened), k, 'and it is never told to stand'); f.lives = False
    h.layers = [Layer(1, 0, 0, 0, W, 700)]; h.new(Page(2, 8 * H)); s.settled(); f = film(s, h, where=1, row=60, high=600, number=90); s.swipe(500, 1300, 500, 900, hold=0, rest=.5); s.settled(); same((f.happened, s.film()['runs']), ([], 1), 'in a bar it plays on while the page moves'); ok(place(h) > 300, 'and that moves: %d' % place(h)); same(wrong(s, h, place(h), y0=700), [], 'below it'); over(s)

def test_screens():
    """66: a page that goes from screen to screen"""
    h = Half(Page(1, 9 * H)); s = web(h); h.say(SCREENS, struct.pack('<II', 5000, 140050)); time.sleep(.2); goes = [round(50 + i * 1400.5) for i in range(6)]; near = lambda y, what: until(lambda: abs(place(h) - y) <= 1 and h.heard('at')[-1][4] == 0, '%s: %d, not %d' % (what, place(h), y), 3)
    s.swipe(500, 900, 500, 840, 600, rest=.4); near(goes[0], 'the first one'); s.swift(500, 1200, 500, 900); near(goes[1], 'a short swipe: the next'); s.swift(500, 1300, 500, 100); near(goes[2], 'a long one: the next, and no more'); s.swipe(500, 1200, 500, 900, 600, rest=.4); near(goes[2], 'a slow finger, not half of the way: it stays'); s.swipe(500, 1300, 500, 400, 700, rest=.4); near(goes[3], 'more than half: the next')
    s.settled(); same(wrong(s, h, place(h)), [], 'and it is there'); s.swift(500, 500, 500, 900); near(goes[2], 'and back'); s.tap(1000, 1400); near(goes[3], 'a tap at the lower edge'); h.say(SCREENS, struct.pack('<II', 0, 0)); s.swipe(500, 900, 500, 700); s.settled(); ok(abs(place(h) - goes[3] - 200) < 60, 'then it runs freely again: %d' % place(h)); over(s)

# ---- what goes wrong ----

def test_chance():
    """50 to 54: anything, in any order, cut short, twice, for the wrong edition; and then all is right again"""
    for seed in (random.randrange(1 << 30),) if os.environ.get('CHANCE') else (7, 8):
        r = random.Random(seed); h = Half(Page(1, 20 * H)); s = web(h); made = []; say = h.say
        def keeps(type, data=b''): made.append((type, data)); say(type, data)
        h.say = keeps; box = lambda: (r.randrange(3), r.randrange(1100), r.choice([r.randrange(9000), 1 << 31]), r.randrange(1100), r.randrange(900))
        things = [lambda: h.new(Page(r.randrange(9), r.choice([0, 1, 900, 5000, 90000]), dark=h.page.dark), r.choice([0, 700])), lambda: h.inserts(r.randrange(h.page.rows + 1), r.randrange(1, 900)), lambda: h.tell_marked(*[box() for _ in range(r.randrange(200))]), lambda: h.pressed(*box()),
                  lambda: h.say(r.randrange(256), r.randbytes(r.randrange(600))), lambda: h.say(r.randrange(16, 32), r.randbytes(r.randrange(90))), lambda: made and h.say(*r.choice(made)), lambda: made and (lambda m: h.say(m[0], m[1][:r.randrange(len(m[1]) + 1)]))(r.choice(made)), lambda: h.tell_rows(r.randrange(9000), [r.randbytes(ROW)] * 9, r.randrange(4), r.randrange(20)),
                  lambda: (h.layers.clear(), h.layers.extend(Layer(i + 1, r.randrange(3), r.randrange(900), r.randrange(1400), r.randrange(1, 300), r.randrange(1, 300)) for i in range(r.randrange(6))), h.tell_layers()), lambda: h.say(FIELD, struct.pack('<BBI', r.randrange(6), r.randrange(2), r.randrange(50)) + r.randbytes(r.randrange(60))),
                  lambda: h.say(GRABS, bytes([r.randrange(5)]) + r.randbytes(40)), lambda: h.say(MOVED, struct.pack('<IIH', h.edition, h.edition + 1, 3) + r.randbytes(36)), lambda: s.say('down %d %d' % (r.randrange(150, 900), r.randrange(100, 1300))), lambda: s.say('move %d %d' % (r.randrange(150, 900), r.randrange(100, 1300))), lambda: s.say('up')]
        for i in range(250): r.choice(things)(); time.sleep(r.choice([0, 0, .01, .03]))
        s.say('up'); h.say = say; h.layers.clear(); h.grabs = []; h.field = None; h.flags = 0; h.address = 'https://www.example.com/page'; time.sleep(.5); s.state()['front'] == 'web' or s.open(); h.under_way.clear(); h.sentence('x'); h.new(Page(3, 20 * H, dark=h.page.dark)); s.settled(1); time.sleep(5); s.settled()
        if s.state()['front'] != 'web': s.open()
        same(wrong(s, h, 0), [], 'after %d: a new page is right' % seed); s.swipe(500, 1100, 500, 700); s.settled(); ok(place(h) > 300 and not wrong(s, h, place(h)), 'and moves: %d' % place(h)); same(list(h.under_way), [], 'every ROWS was answered'); over(s)

if __name__ == '__main__':
    BIN, only = os.path.abspath(sys.argv[1]), sys.argv[2:]; tests = [n for n in globals() if n.startswith('test_')]
    if only: tests = [n for n in tests if n[5:] in only]
    if only == ['names']: print('\n'.join(n[5:] for n in globals() if n.startswith('test_'))); sys.exit()
    for name in tests:
        t, bad = time.time(), failed
        try: globals()[name]()
        except Enough: s = opened.pop(); s.p.poll() is None and s.end(); break
        except Exception as e: failed += 1; checks += 1; import traceback; print('FAILED: %s: %r %s' % (name, e, traceback.format_exc()[-300:]), flush=True)
        if os.environ.get('SAY') or failed > bad: print('%s: %.1f s, %d failed' % (name, time.time() - t, failed - bad), flush=True)
    print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
