"""Claude (the program is called sonnet) inside the real Ink on a pretend screen, over the real line to a real computer's side with a stand-in for Claude: one test for each situation it meets.
   python3 test_sonnet.py BIN_FOLDER [only THIS]      ends with "N checks, M failed" """
import json, os, re, signal, sys, threading, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from rig import *
sys.path.insert(0, INK + '/kit/test'); import tools
def tool(s, name, y, middle=200): s.tap(*tools.tool('Copy Ask Share', name, y + 18, middle))
BIN, ONLY = os.path.abspath(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ''
checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)
def same(a, b, what): ok(a == b, '%s: %.300r, not %.300r' % (what, a, b))
def until(good, what, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if good(): ok(True, what); return True
        except (OSError, IndexError, ValueError): pass
        time.sleep(.05)
    ok(False, what); return False
def differ(p, q): # where two pages are not the same, for a failed check
    d = [i for i in range(len(p)) if p[i] != q[i]]; return d and 'x %d to %d, y %d to %d' % (min(i % W for i in d), max(i % W for i in d), d[0] // W, d[-1] // W)
def alike(p, q, what): ok(p == q, '%s: they differ at %s' % (what, differ(p, q)))
def nearly(p, q, what): d = sum(a != b for a, b in zip(p, q)); ok(d < 40, '%s: %d dots differ, at %s' % (what, d, differ(p, q))) # a page that came in strips: at a seam the pen's soft edge is made black or white without the row beyond it (kit_pure)
def over(s, *others):
    code, err = s.end(); ok(code == 0 and not err, 'it ends well: %s %s' % (code, err)); [c.end() for c in others]

def ink_in(p, y0, y1, x0=0, x1=1050): return sum(v < 128 for y in range(y0, y1) for v in p[y * W + x0:y * W + x1])
def greys(p, y0=TOP, y1=1340): return 16 * sum(p[y * W:y * W + W].count(b'\0\xff' * 4) for y in range(y0, y1)) # one dot in four
def own(s, name): return open(s.own + '/' + name).read()
def last(c, id): return c.talks.load(id)['turns'][-1]
def there(s, c): until(lambda: 'here' in [t[0] for t in c.told] and s.log().count('the computer is here'), 'the computer is there'); s.rests()
def started(*talks, open=True, **k): # a computer with these talks, and Sonnet in front
    port = free_port(); w = Wire(port); c = Mac(w.port)
    for i, t in enumerate(talks): c.talk(*t, when=time.time() - 100 * i - 60)
    s = Sim(BIN, port, **k); there(s, c)
    if open: s.open(); s.rests(still=.6)
    return s, c, w
ONE, TWO = ('one', 'The first talk', 'Hello there', 'Good day to you.'), ('two', 'The second talk', 'What is bread?', '# Bread\n\nFlour, water, salt and time.')

# ---- how many talks there are ----

def test_none():
    s, c, w = started(); p = s.page(); ok(ink_in(p, 260, 700) > 300, 'no talk yet: it says so'); s.hold(400, 500); alike(s.page(), p, 'there is nothing to hold'); s.tap(*TOOL); q = s.page()
    ok(ink_in(q, 900, 1300) > 5000, 'a new talk: with the keyboard'); s.back(); s.back(); alike(s.page(), p, 'a talk without a word in it leaves nothing behind'); same(os.listdir(c.talks.folder), ['gone'], 'nor on the computer')
    s.tap(*TOOL); s.ask('Who was Orla', keys=True); until(lambda: c.answers() == 1, 'the first question is answered'); s.rests(still=.6); a = s.page(); id, = [f[:-5] for f in os.listdir(c.talks.folder) if f.endswith('.json')]
    same([t['text'] for t in c.talks.load(id)['turns']][0], 'Who was Orla', 'the talk is on the computer'); ok(ink_in(a, 280, 740) > 1500, 'and on the page'); until(lambda: 'It means this' in own(s, id + '.talk'), 'and kept on the Kindle'); s.back(); s.back(); ok(s.page() != p, 'it stands in the list'); s.tap(400, s.row(0)); s.rests(still=.5); ok(ink_in(s.page(), 280, 1300) > 1500, 'and opens'); over(s, c)

def test_one():
    s, c, w = started(ONE); p = s.page(); ok(ink_in(p, 230, 330) > 300 and ink_in(p, 360, 1400) == ink_in(p, 360, 1400, 0, 40) + ink_in(p, 360, 1400, 40), 'one row'); s.tap(400, s.row(0)); a = s.page(); s.swipe(800, 700, 300, 700); alike(s.page(), a, 'no talk after it'); s.swipe(300, 700, 800, 700); alike(s.page(), a, 'and none before')
    s.back(); alike(s.page(), p, 'back is the list'); s.back(); same(s.state()['front'], 'home', 'and then where he came from'); over(s, c)

def test_many():
    s, c, w = started(*[('t%03d' % i, 'Talk number %d' % i, 'Question %d' % i, 'Answer %d' % i) for i in range(300)]); p = s.page(); same(own(s, 'list').count('\n'), 300, 'all 300 are listed')
    for _ in range(4): s.swipe(500, 1300, 500, 300, 60)
    q = s.page(); ok(q != p and int(s.state()['top']) > 1500, 'the list scrolls'); top = s.state()['top']; s.tap(400, 700); a = s.page(); ok(a != q, 'a row far down opens'); s.back(); same(s.state()['top'], top, 'back to the same place'); nearly(s.page(), q, 'the same rows')
    s.home(); s.open(); same(s.state()['top'], top, 'also after Home'); same([f for f in os.listdir(s.own) if f.endswith('.talk')], [], 'a talk that is not among the newest is not kept here')
    over(s, c)

# ---- what an answer can be ----

def test_long():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Tell me something long'); until(lambda: c.answers() == 1, 'a very long answer comes'); s.rests(still=.7); s.back(); s.rests(); rows = 60 * 3 * ROW
    first = int(s.state()['top']); ok(0 < first < 400, 'he begins to read at his question, not at the end: %d' % first); a = s.page(); [s.swipe(500, 1200, 500, 350, 60) for _ in range(14)]; ok(int(s.state()['top']) > rows * .6, 'it goes on for a long way: %s' % s.state()['top'])
    n = 0
    while n < 30 and (t := s.state()['top']) and s.swipe(500, 1200, 500, 350, 50) and s.state()['top'] != t: n += 1
    q = s.page(); ok(ink_in(q, 400, 1200) > 1000, 'down to its end'); over(s, c)

def test_huge():
    s, c, w = started(('big', 'Big', 'All of it', '\n'.join('# Part %d\nWords about part %d and bread.' % (i, i) for i in range(4500)))); s.tap(400, s.row(0)); s.rests(still=.8); p = s.page(); ok(ink_in(p, 280, 1300) > 3000, 'an answer of 200 000 letters is shown'); t = time.time(); s.swipe(500, 1200, 500, 350, 60); ok(s.page() != p, 'and scrolls')
    s.type('x'); ok(s.pid(), 'and it still lives'); over(s, c)

def test_contents():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Show me what is mixed'); until(lambda: c.answers() == 1, 'code, a table, lists, a formula, little pictures, Telugu and Hindi'); s.back(); s.rests(still=.6); t = last(c, 'one')['text']
    for want in ('# Mixed\n', '    int main(void) { return 0; } /* **not** bold */', 'Oslo  700 000', '- one\n  - two\n', '1. first', '$E = mc^2$ and a_1 * b_2 \u2264 \u221a2', '\u0c28\u0c2e\u0c38\u0c4d\u0c15\u0c3e\u0c30\u0c02', '\u0928\u092e\u0938\u094d\u0924\u0947'): ok(want in t, 'whole: %r' % want)
    p = s.page(); ok(ink_in(p, 280, 1340) > 4000, 'it is shown'); ok(ink_in(p, 280, 1340, 1036, 1046) < 1100, 'a word that is longer than the page is broken, not cut off'); s.hold(300, 500); s.back(); s.back(); s.tap(400, s.row(0)); s.rests(); alike(s.page(), p, 'the same once more'); same(own(s, 'one.talk').encode().count('नमस्ते'.encode()), 1, 'kept here as it is'); over(s, c)

def test_trouble():
    s, c, w = started(ONE); s.tap(400, s.row(0)); a = s.page(); s.ask('Reach the limit'); until(lambda: c.answers() == 1, 'an answer that fails'); s.rests(still=.6); same(last(c, 'one')['why'], "Claude's limit is used up for now.", 'the reason is kept'); p = s.page(); ok(p != a, 'and said'); s.ask('Now crash', keys=True); until(lambda: c.answers() == 2, 'one that breaks off'); s.rests(still=.6)
    same(last(c, 'one')['text'], 'The beginning.', 'what came is kept'); s.ask('And now again', keys=True); until(lambda: c.answers() == 3, 'and the next one is well'); ok('It means this' in last(c, 'one')['text'], 'whole'); over(s, c)

# ---- while it is written ----

def test_writing():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Write it slow'); until(lambda: c.asked(), 'it is asked'); same([t.split('Me: ')[-1] for t in [c.asked()[0]['text']]], ['Write it slow'], 'as he typed it'); ok('Good day to you.' in c.asked()[0]['text'], 'with the talk before it')
    time.sleep(1); a = s.page(); time.sleep(1.2); b = s.page(); ok(a != b, 'the answer grows while it is written'); same(a[:TOP * W], b[:TOP * W], 'the header rests'); s.type('next'); ok(s.page() != b, 'he can type meanwhile')
    s.tap(*TOOL); until(lambda: c.answers() == 1, 'Stop ends it'); s.rests(still=.6); ok('word3' in last(c, 'one')['text'] and 'word50' not in last(c, 'one')['text'] and c.talks.load('one')['turns'][-2]['why'] == 'Stopped.', 'what was there is kept: %r' % c.talks.load('one')['turns'][-2:]); over(s, c)

def test_search():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Please search far'); until(lambda: c.asked(), 'an answer that needs a search'); time.sleep(3); a = s.page(); early = c.answers()
    until(lambda: c.answers() == 1, 'it comes', 15); s.rests(still=.8); p = s.page(); same(early, 0, 'the first page was seen while it searched')
    if os.environ.get('PICTURES'): [open('%s/%s.pgm' % (os.environ['PICTURES'], n), 'wb').write(b'P5 %d %d 255\n' % (W, len(x) // W) + x) for n, x in (('searches', a), ('found', p))]
    ok(p != a and ink_in(a, 280, 1100) > 500, 'while it searches the page says so'); same(last(c, 'one')['text'], 'Let me look.\n\nIt is 7.4, says LWN.', 'nothing of the sign is in the talk')
    until(lambda: '7.4, says LWN' in own(s, 'one.talk') and '\x16' not in own(s, 'one.talk'), 'nor here'); over(s, c)

def test_two():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('First be slow'); s.ask('Then be quick', keys=True); until(lambda: len(c.asked()) == 1, 'two questions, one after the other'); same(own(s, 'asked').count('\nThen be quick\n'), 1, 'the second waits, and is written down'); until(lambda: c.answers() == 2, 'both are answered', 25); s.rests(still=.6)
    same([t['text'][:14] for t in c.talks.load('one')['turns'][2:]], ['First be slow', 'word0 word1 wo', 'Then be quick', '# A short answ'], 'in their order'); ok('word59' in c.asked()[1]['text'], 'the second knows the first answer'); ok(not os.path.exists(s.own + '/asked'), 'nothing waits any more'); over(s, c)

def test_title():
    s, c, w = started(('t', 'A name for it', 'Hello', '\n'.join('Line number %d' % i for i in range(60)))); s.tap(400, s.row(0)); a = s.page(); ok(ink_in(a, TOP + 2, TOP + NAME, 0, 700) == 0 and ink_in(a, TOP + PAD, TOP + PAD + ROW) > 100, 'a talk begins with his question, no title over it')
    s.swipe(500, 1200, 500, 700, 60); s.rests(still=.6); a = s.page(); rows = lambda p: [p[y * W:y * W + 1030] for y in range(TOP + NAME, 1300)]; c.types(paste='words ' * 900); until(lambda: s.page()[TOP * W:(TOP + NAME) * W] != a[TOP * W:(TOP + NAME) * W], 'a line tells him that it is too much'); s.rests(); ok(rows(s.page()) == rows(a), 'and what he reads stays where it is')
    until(lambda: s.page()[TOP * W:1300 * W] == a[TOP * W:1300 * W], 'the line goes: as before', 20); over(s, c)

def test_marking():
    s, c, w = started(('w', 'Words', 'Hello', 'Every spring the ferry carried bread.\nNobody rowed it but Orla.')); s.tap(400, s.row(0)); a = s.page(); y = TOP + PAD + 2 * ROW + 24
    s.swipe(180, y, 420, y + 4, 200, hold=.75); m = s.page(); ok(greys(m) > 3000 and m != a, 'chosen words are grey, with a menu'); s.tap(500, 1250); alike(s.page(), a, 'a tap beside it: as before'); s.hold(180, y); s.back(); alike(s.page(), a, 'and back as well')
    s.hold(200, y); tool(s, 'Copy', y); until(lambda: c.board == b'spring', 'Copy: %r' % c.board); time.sleep(1.8); s.rests(); alike(s.page(), a, '"Copied" goes by itself')
    s.swipe(200, y, 420, y + 4, 200, hold=.75); tool(s, 'Share', y, 300); until(lambda: any('spring the ferry' in t and '# Words' in t for t in c.notes().values()), 'Share: %r' % c.notes()); time.sleep(1.8); s.rests()
    s.hold(200, y); tool(s, 'Ask', y); s.rests(); same(s.state()['sheet'], '1', 'Ask: the sheet, as everywhere'); s.tap(210, 290); until(lambda: c.answers() == 1, 'and it answers'); ok('<passage>\nspring\n</passage>' in c.asked()[0]['text'] and 'Nobody rowed it' in c.asked()[0]['text'], 'with what stands around: %r' % c.asked()[0]['text']); s.rests(still=.6); s.tap(500, 1300); alike(s.page(), a, 'beside the sheet: the same page'); s.ask('Be slow'); time.sleep(1.2); s.tap(*TOOL); until(lambda: c.answers() == 2, "stopped"); over(s, c)

def test_marking_while_written():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Be slow'); time.sleep(1); s.back(); time.sleep(.2); y = TOP + PAD + 2 * ROW + 24; s.say('down 100 %d' % y); time.sleep(.75); s.say('up'); time.sleep(.5); m = s.page(); ok(greys(m) > 1500, 'he chooses words while more comes'); time.sleep(1); alike(s.page(), m, 'and nothing runs away'); s.back(); time.sleep(.6); ok(s.page() != m, 'then the rest is there'); s.tap(*TOOL); until(lambda: c.answers() == 1, "stopped"); over(s, c)

# ---- the line goes, and comes ----

def test_offline():
    s, c, w = started(ONE, TWO); s.tap(400, s.row(0)); s.back(); w.cut(); until(lambda: 'no computer' in s.log(), 'the line is cut', 15); s.rests(); s.tap(400, s.row(1)); ok(ink_in(s.page(), 280, 900) > 100, 'a talk that is only on the computer: it says so'); s.back()
    s.tap(400, s.row(0)); a = s.page(); ok(ink_in(a, 280, 900) > 500, 'one that he opened before is here'); s.ask('Can you hear me'); p = s.page(); ok(p != a, 'the question is shown, and that it waits'); same(own(s, 'asked').count('Can you hear me'), 1, 'it is written down'); s.back(); s.back(); q = s.page(); s.home()
    for x in s.pid(): os.kill(x, signal.SIGKILL)
    time.sleep(.4); s.open(); s.rests(); same(s.page()[TOP * W:], q[TOP * W:], 'also after the app was ended'); w.mend(); until(lambda: c.answers() == 1, 'the computer is back: it goes', 25); same(c.asked()[0]['text'].split('Me: ')[-1], 'Can you hear me', 'as it was'); s.rests(still=.8); s.tap(400, s.row(0)); s.rests(still=.5); ok(not os.path.exists(s.own + '/asked') and 'It means this' in own(s, 'one.talk'), 'the answer is here'); over(s, c)

def test_cut_in_the_middle():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Be slow'); until(lambda: c.asked(), 'an answer begins'); time.sleep(1.5); w.cut(); until(lambda: 'no computer' in s.log(), 'the line goes in the middle', 15); s.rests(); p = s.page(); time.sleep(1); alike(s.page(), p, 'it stands still'); ok(ink_in(p, 280, 740) > 1500, 'and what came is still there'); s.home(); s.tap(400, 400); s.rests()
    w.mend(); until(lambda: c.answers() == 1, 'it comes after all', 30); s.rests(still=.8); ok('word59' in last(c, 'one')['text'], 'nothing was lost'); until(lambda: 'word59' in own(s, 'one.talk'), 'and it is here'); over(s, c)

def test_computer_off():
    s, c, w = started(ONE); s.tap(400, s.row(0)); s.ask('Be slow'); until(lambda: c.asked(), 'an answer begins'); time.sleep(1); c.goes(); until(lambda: 'no computer' in s.log(), 'the computer is switched off in the middle', 15); s.rests(); c.comes(); until(lambda: c.answers() == 1, 'on again: it is asked once more', 40); s.rests(still=.8)
    same([t['who'] for t in c.talks.load('one')['turns']], ['me', 'ai', 'me', 'ai'], 'there is one answer'); ok('word59' in last(c, 'one')['text'] and 'why' not in c.talks.load('one')['turns'][2], 'and it is whole'); over(s, c)

def test_short_break(): # so short that Ink never says that the computer is away
    s, c, w = started(ONE, TWO); was = s.pid(); c.goes(); until(lambda: s.state()['front'] == 'sonnet', 'the connection has gone'); s.tap(400, s.row(1)); s.back(); s.tap(400, s.row(0)); time.sleep(.5); same(s.pid(), was, 'it lives'); ok('talks without end' not in s.log(), 'and does not say the same for ever')
    c.comes(); s.rests(still=.6); s.back(); s.tap(400, s.row(1)); s.rests(still=.6); until(lambda: os.path.exists(s.own + '/two.talk') and 'Flour' in own(s, 'two.talk'), 'what was lost is asked for again', 15); same(s.pid(), was, 'it is still the same one'); over(s, c)

def test_sleep():
    s, c, w = started(ONE); s.tap(400, s.row(0)); a = s.page(); s.say('power'); until(lambda: s.state()['sleeps'] == '1', 'asleep and awake again'); s.rests(still=.6); same(s.state()['front'], 'sonnet', 'the same app'); alike(s.page(), a, 'the same page'); s.ask('Be slow'); time.sleep(1); s.say('power'); until(lambda: s.state()['sleeps'] == '2', 'asleep while an answer is written'); s.rests(still=.6)
    until(lambda: c.answers() == 1, 'it is written all the same', 25); until(lambda: 'word59' in own(s, 'one.talk'), 'and is there when he wakes it'); over(s, c)

# ---- from the sheet "Ask" ----

def test_from_sheet():
    s, c, w = started(open=False); s.open('notes'); s.tap(400, 290); a = s.page(); s.swipe(180, 325, 600, 330, 200, hold=.75); s.tap(360, 440); s.rests(); open(s.dir + '/claude', 'w').write('haiku low\n'); s.tap(210, 290); until(lambda: c.answers() == 1, 'asked in the sheet'); l = c.asked()[0]['args']; same((l[l.index('--model') + 1], l[l.index('--effort') + 1]), ('haiku', 'low'), 'the sheet takes along what he chose in Claude'); s.rests(still=.6); s.tap(860, 290); s.rests(still=.8); same(s.state()['front'], 'sonnet', 'Continue leads here'); p = s.page(); ok(ink_in(p, 280, 1300) > 2500, 'the passage, the question and the answer')
    s.ask('And then'); until(lambda: c.answers() == 2, 'it goes on here'); ok('<passage>\nspring the ferry carried' in c.asked()[1]['text'] and len(c.asked()[1]['pictures']) == 1, 'with the passage and the picture of the beginning'); s.rests(still=.6); s.back(); s.back(); s.rests(); same(s.state()['front'], 'notes', 'and back leads to the note'); ok(open(s.dir + '/n/a.txt').read().startswith('The river\nEvery spring'), 'as it was')
    s.home(); s.open(); s.rests(still=.6); ok(s.pid(), 'from Home it is there as well'); over(s, c)

# ---- tools for a talk ----

def test_rename():
    s, c, w = started(ONE, TWO); a = s.page(); s.hold(400, s.row(1)); m = s.page(); ok(m != a, 'holding a talk opens its tools'); s.tap(500, 1300); alike(s.page(), a, 'beside it: away'); s.hold(400, s.row(1)); s.tap(500, s.row(1) + 150); ok(ink_in(s.page(), 900, 1300) > 5000, 'Rename: with the keyboard'); c.types(' of bread'); s.rests(); s.tap(*ENTER)
    until(lambda: c.talks.load('two')['title'] == 'The second talk of bread', 'the computer has the new name'); s.rests(still=.5); ok(s.page() != a, 'and the list'); s.hold(400, s.row(1)); s.tap(500, s.row(1) + 150); s.type('zzz'); s.back(); same(c.talks.load('two')['title'], 'The second talk of bread', 'back changes nothing'); b = s.page(); s.hold(400, s.row(1)); s.tap(500, s.row(1) + 150)
    for _ in range(26): s.say('down 980 1172'); time.sleep(.04); s.say('up'); time.sleep(.08)
    s.rests(); s.tap(*ENTER); same(c.talks.load('two')['title'], 'The second talk of bread', 'a talk needs a name'); s.back(); s.rests(); time.sleep(.3); alike(s.page(), b, 'and all is as before'); over(s, c)

def test_choice():
    """Which model answers and how long it may think: chosen beside the line he types in, kept, and taken along with every question."""
    s, c, w = started(ONE); s.tap(400, s.row(0)); a = s.page(); chosen = lambda: open(s.dir + '/claude').read(); given = lambda: (lambda l: (l[l.index('--model') + 1], l[l.index('--effort') + 1]))(c.asked()[-1]['args'])
    s.ask('First'); until(lambda: c.answers() == 1, 'answered'); same(given(), ('sonnet', 'medium'), 'nothing chosen yet'); s.back(); s.rests(still=.6); a = s.page()
    s.tap(*CHOICE); p = s.page(); ok(p != a and ink_in(p, 980, 1320) > 5000 and p[:900 * W] == a[:900 * W], 'the buttons open above it, and nothing else changes'); s.tap(*MODEL[2]); same(chosen(), 'opus medium\n', 'Opus'); s.tap(*EFFORT[2]); same(chosen(), 'opus high\n', 'High; it stays open for both')
    s.tap(500, 1000); same(chosen(), 'opus high\n', 'a tap between the buttons changes nothing'); s.tap(500, 500); q = s.page(); ok(ink_in(q, 980, 1320) == ink_in(a, 980, 1320) and q != a, 'a tap beside it closes it, and the line shows what was chosen')
    s.ask('Second'); until(lambda: c.answers() == 2, 'answered'); same(given(), ('opus', 'high'), 'the question takes it along'); s.back(); s.rests(still=.6)
    s.home(); [os.kill(i, signal.SIGKILL) for i in s.pid()]; s.open(); s.tap(400, s.row(0)); s.tap(*CHOICE); s.tap(*EFFORT[4]); same(chosen(), 'opus max\n', 'it is still there when the app is started anew'); s.back(); w.cut(); time.sleep(.5)
    s.tap(*CHOICE); s.tap(*MODEL[0]); s.back(); s.ask('Third'); s.back(); s.tap(*CHOICE); s.tap(*MODEL[1]); s.back(); w.mend(); until(lambda: c.answers() == 3, 'it waited for the computer', 25); same(given(), ('haiku', 'max'), 'a question that waited keeps what was chosen for it'); over(s, c)

def test_nap():
    """The crab falls asleep when nothing has happened for a minute, lies still, and wakes when he does something."""
    s, c, w = started(ONE, TWO); crab = lambda: b''.join(p[y * W + 500:y * W + 700] for p in [s.page()] for y in range(20, 190)); time.sleep(4); up = crab(); time.sleep(45); same(crab(), up, 'after three quarters of a minute it still stands')
    until(lambda: crab() != up, 'then it lies down', 25); time.sleep(11); down = crab(); ok(down != up, 'it sleeps'); time.sleep(2); same(crab(), down, 'and lies still: the display rests'); s.tap(400, 1200); s.rests(still=.6); same(crab(), up, 'he touches the page: it stands again'); over(s, c)

def test_taps():
    """A tap on the crab: it walks, juggles or searches, one after the other, and stands as before."""
    s, c, w = started(ONE); time.sleep(4); crab = lambda: b''.join(p[y * W + 460:y * W + 730] for p in [s.page()] for y in range(0, 190)); up, seen = crab(), []
    for i in range(3):
        time.sleep(.3); s.say('down 600 130'); time.sleep(.07); s.say('up'); time.sleep(1.2); seen.append(crab()); time.sleep(8.6); same(crab(), up, 'then it stands as before')
    same(len(set(seen + [up])), 4, 'each tap something else'); over(s, c)

def test_wave():
    """The crab greets him when he comes, and stands as before afterwards; it does nothing while he only looks."""
    s, c, w = started(ONE, TWO); crab = lambda: b''.join(p[y * W + 500:y * W + 700] for p in [s.page()] for y in range(70, 190))
    def film(seconds):
        out, end = [], time.time() + seconds
        while time.time() < end: out.append(crab()); time.sleep(.08)
        return out
    rest = film(1); same(len(set(rest)), 1, 'he stands still'); s.home(); time.sleep(.4); s.say('down 400 400'); time.sleep(.07); s.say('up'); f = film(4.5)
    ok(len(set(f)) >= 7, 'he waves when he comes in: %d pictures' % len(set(f))); ok(f[-1] == rest[0], 'and stands as before'); over(s, c)

def remove(s, i, sure=True): s.hold(400, s.row(i)); s.tap(500, s.row(i) + 330); s.tap(425 if sure else 648, s.row(i) + 228); return s.rests()
UNDO = (930, 246)
def test_remove():
    s, c, w = started(ONE, TWO); a = s.page(); remove(s, 1, False); alike(s.page(), a, 'Cancel: all is as before'); s.hold(400, s.row(1)); s.tap(500, s.row(1) + 330); s.tap(500, 1200); time.sleep(.5); alike(s.page(), a, 'beside the question is no, too'); ok(c.talks.load('two'), 'the talk is still there'); remove(s, 1); until(lambda: not c.talks.load('two') and os.path.exists(c.talks.gone + '/two.json'), 'Remove: into the trash of the computer'); ok(s.page() != a, 'it is gone from the list'); s.tap(*UNDO); until(lambda: c.talks.load('two'), 'Undo brings it back'); s.rests(still=.5); alike(s.page(), a, 'as it was'); remove(s, 0); time.sleep(8.4); s.rests(); p = s.page(); ok(ink_in(p, TOP, TOP + 20) > 4000 and p != a, 'the line goes by itself'); over(s, c)

def test_tools_offline():
    s, c, w = started(ONE, TWO); w.cut(); until(lambda: 'no computer' in s.log(), 'the line is cut', 15); s.rests(); remove(s, 0); s.hold(400, s.row(0) + NAME); s.tap(500, s.row(0) + NAME + 150); s.type('again'); s.tap(*ENTER); p = s.page(); ok(c.talks.load('one') and c.talks.load('two')['title'] == 'The second talk', 'the computer knows nothing of it yet')
    s.home()
    for x in s.pid(): os.kill(x, signal.SIGKILL)
    time.sleep(.4); s.open(); time.sleep(8); s.rests(); ok(ink_in(s.page(), 230, 330) > 300 and ink_in(s.page(), 360, 440, 60) < 1500, 'he sees both at once, also after the app was ended'); w.mend(); until(lambda: not c.talks.load('one') and c.talks.load('two')['title'] == 'The second talkagain', 'both are done as soon as it is back', 25); until(lambda: not os.path.exists(s.own + '/wishes'), 'and forgotten here'); over(s, c)

def test_removed_while_waiting():
    s, c, w = started(ONE, TWO); s.tap(400, s.row(0)); s.back(); w.cut(); until(lambda: 'no computer' in s.log(), 'the line is cut', 15); s.rests(); s.tap(400, s.row(0)); s.ask('Late'); s.back(); s.back(); remove(s, 0); w.mend(); until(lambda: c.answers() == 1, 'the question that waited goes all the same', 25); until(lambda: not c.talks.load('one'), 'but the talk stays removed'); s.rests(still=.6); until(lambda: 'one\t' not in own(s, 'list'), 'here too'); over(s, c)

def test_share():
    s, c, w = started(ONE, ('q', 'With a passage', 'x', 'y')); s.hold(400, s.row(0)); s.tap(500, s.row(0) + 240); until(lambda: any(t.startswith('# The first talk') and 'Me: Hello there\n\nClaude: Good day to you.' in t for t in c.notes().values()), 'a talk he never opened is fetched and shared: %r' % c.notes()); over(s, c)

def test_send():
    """Two fingers up in a talk: who said what, all of it, and the rows he saw."""
    long = '\n\n'.join('Part %d of a long answer.' % i for i in range(400)); s, c, w = started(('one', 'A "long" talk', 'Tell me', long), TWO); note, p = c.sent(s); ok('only the picture' in note, 'the list'); s.tap(400, s.row(0)); s.rests(still=.6); s.swipe(500, 1200, 500, 500, 200); s.rests(still=.5); a = s.page(); note, p = c.sent(s)
    ok(note.startswith('# A "long" talk\n') and 'Me: Tell me\n\nClaude: ' + long in note, 'the whole talk: %r' % note[:300]); seen = re.findall(r'Part (\d+)', note.split('## The whole text')[0]); ok(3 < len(seen) < 30 and seen == [str(int(seen[0]) + i) for i in range(len(seen))], 'what he saw: %s' % seen); alike(p[2], a, 'the picture'); over(s, c)

def test_gone_there():
    s, c, w = started(ONE, TWO); s.tap(400, s.row(0)); c.talks.move('one', False); s.home(); w.cut(); until(lambda: 'no computer' in s.log(), 'the line is cut', 15); w.mend(); until(lambda: s.log().count('the computer is here') == 2, 'and back', 25); s.open(); until(lambda: 'one\t' not in own(s, 'list') and not os.path.exists(s.own + '/one.talk'), 'a talk that was removed elsewhere is gone here'); s.rests(still=.6); s.tap(400, s.row(0)); ok(ink_in(s.page(), 280, 900) > 500, 'he stands in the list, and the other one opens'); over(s, c)

# ---- how much of his account is used ----

USE_H = 144                                                       # sonnet.h
def bar(p, x0, x1): # how much of a bar is full, in percent: its middle row
    r = p[(TOP + 74) * W + x0 + 6:(TOP + 74) * W + x1 - 6]; return round(100 * sum(v < 128 for v in r) / len(r))
def knows(c, five, week, ago=0, to=9000): c.talks.usage.said = c.talks.usage.said or ''; now = int(time.time()); json.dump({'at': now - ago, 'five': [five, now + to], 'week': [week, now + 300000]}, open(c.talks.folder + '/.usage', 'w'))
def test_usage():
    s, c, w = started(ONE, TWO, open=False); s.open(); s.rests(still=.6); a = s.page(); s.home(); knows(c, 50, 8); s.open(); until(lambda: 'five 50' in own(s, 'usage'), 'it is asked for when he comes'); s.rests(still=.6); p = s.page()
    ok(abs(bar(p, 56, 508) - 50) < 2 and abs(bar(p, 564, 1016) - 8) < 2, 'half of the five hours, a little of the week: %d and %d' % (bar(p, 56, 508), bar(p, 564, 1016)))
    same(p[(TOP + USE_H + 20) * W:(TOP + USE_H + 200) * W], a[(TOP + 20) * W:(TOP + 200) * W], 'the talks stand below it, as they were'); s.tap(300, TOP + 60); same(s.state()['front'], 'sonnet', 'nothing to tap'); alike(s.page(), p, 'and nothing happens')
    knows(c, 75, 9); until(lambda: 'five 75' in own(s, 'usage'), 'a new number comes by itself'); s.rests(still=.6); q = s.page(); ok(abs(bar(q, 56, 508) - 75) < 2, 'and is seen'); same(q[(TOP + USE_H) * W:], p[(TOP + USE_H) * W:], 'the rest stands still')
    s.tap(400, s.row(0) + USE_H); r = s.page(); ok(ink_in(r, 260, 700) > 500, 'the first talk is where he sees it'); s.ask('Now usage'); until(lambda: c.answers() == 1, 'an answer'); until(lambda: 'five 41' in own(s, 'usage') and 'week 29' in own(s, 'usage'), 'each answer says it, too')
    s.back(); s.back(); s.rests(still=.6); ok(abs(bar(s.page(), 56, 508) - 41) < 2, 'and it stands over the list: %d' % bar(s.page(), 56, 508)); s.hold(400, s.row(1) + USE_H); ok(s.page() != p, 'a held row has its menu'); s.tap(500, 1300)
    w.cut(); until(lambda: 'no computer' in s.log(), 'the line is cut', 15); s.rests(still=.6); ok(abs(bar(s.page(), 56, 508) - 41) < 2, 'without the computer it is what was known last'); over(s, c)
def test_usage_over():
    s, c, w = started(ONE, open=False); knows(c, 90, 8, 60, -5); s.open(); until(lambda: 'five 90' in own(s, 'usage'), 'the five hours are over'); s.rests(still=.6); same(bar(s.page(), 56, 508), 0, 'so nothing of the next is used'); over(s, c)
    s, c, w = started(ONE, open=False); s.open(); s.rests(still=.6); a = s.page(); over(s, c)
    for bad in (b'five x y\nat 5\n', b'at 5\n', b'five 101 4\nat 7\n', b'\n\n\n', b'five 3 -1\nat 0\n'):
        s, c, w = started(ONE, open=False); os.makedirs(s.own, exist_ok=True); open(s.own + '/usage', 'wb').write(bad); s.open(); s.rests(still=.6); p = s.page(); ok(all(p[y * W:y * W + 800] == a[y * W:y * W + 800] for y in range(TOP, H)), 'nonsense in the file: nothing is shown'); over(s, c)

# ---- between talks, looks, shapes ----

def test_beside():
    s, c, w = started(ONE, TWO, ('three', 'The third', 'a', 'b')); s.tap(400, s.row(0)); a = s.page(); s.swipe(800, 700, 300, 700); s.rests(still=.5); b = s.page(); ok(a != b, 'a swipe sideways is the next talk'); s.swipe(1069, 700, 700, 700); s.rests(still=.5); ok(s.page() not in (a, b), 'also from the right edge'); s.swipe(300, 700, 800, 700); s.rests(); alike(s.page(), b, 'the other way the one before'); s.swipe(500, 600, 530, 1000); s.back(); ok(s.page() != b, 'back is the list, not the talk before'); over(s, c)

def test_dark():
    s, c, w = started(TWO, open=False); s.open(); s.tap(400, s.row(0)); a = s.page(); s.dark(); s.rests(); d = s.page(); ok(d.count(0) > d.count(255) * 5, 'white on black'); words = lambda p, ink: [y for y in range(TOP + 6, TOP + PAD + 5 * ROW + 12) if ink in p[y * W + 60:y * W + 400]]; same(words(d, 255), words(a, 0), 'the same words in the same rows'); s.hold(120, 537 - NAME); ok(s.page() != d, 'a menu'); s.back(); alike(s.page(), d, 'also after a menu'); s.ask('More'); until(lambda: c.answers() == 1, 'and it answers'); s.dark(); s.rests(still=.5); ok(s.page().count(255) > 900000, 'and light again'); over(s, c)

def test_turned():
    s, c, w = started(TWO); s.tap(400, s.row(0)); s.rests(); a = s.page(); s.swipe(900, 30, 900, 400); s.tap(880, 372); s.rests(still=.5); same(s.state()['turned'], '1', 'a talk lies sideways'); s.say('rotate'); s.rests(still=.5); same((s.state()['turned'], s.page() == a), ('0', True), 'and upright again as it was'); over(s, c)

def test_keys():
    s, c, w = started(('k', 'Rows', 'Count', '\n'.join('Line number %d' % i for i in range(60)))); s.tap(400, s.row(0)); [(s.swipe(500, 1200, 500, 400, 60), s.rests(still=.6)) for _ in range(2)]; a, top = s.page(), int(s.state()['top']); s.tap(*TYPE); b = s.page(); same(int(s.state()['top']), top + 602, 'the keyboard comes: what stood over the line still does'); ok(all(b[y * W:y * W + 1030] == a[(y + 602) * W:(y + 602) * W + 1030] for y in range(TOP, TOP + 300)), 'to the dot')
    s.tap(400, 500); b = s.page(); same(int(s.state()['top']), top, 'a tap on the talk closes it: the same row'); ok(sum(x != y for x, y in zip(a, b)) < 12, 'and as before'); s.tap(*TYPE); s.type('half a question'); s.back(); s.back(); s.tap(400, s.row(0)); s.tap(*TYPE); s.tap(*ENTER); until(lambda: c.asked() and c.asked()[0]['text'].endswith('Me: half a question'), 'what he typed and left is still there'); over(s, c)

def test_computer_keys():
    s, c, w = started(ONE); s.tap(400, s.row(0)); c.types('Typed there'); s.rests(); c.types(key='Enter'); until(lambda: c.asked() and c.asked()[0]['text'].endswith('Me: Typed there'), 'his real keyboard writes, too'); c.types(paste='words ' * 900); s.rests(); ok(s.pid(), 'more than a question can hold'); c.types('ok?'); [c.types(key=k) for k in ('PageUp', 'PageDown', 'Cmd+a', 'Backspace', 'Esc', 'F5', 'Cmd+c')]; s.rests(); ok(s.pid(), 'keys that mean nothing here do no harm'); over(s, c)

# ---- accidents ----

def test_killed():
    s, c, w = started(ONE, TWO); s.tap(400, s.row(1)); s.tap(*TYPE); s.type('not lost'); s.home(); time.sleep(.3)
    for x in s.pid(): os.kill(x, signal.SIGKILL)
    time.sleep(.4); s.open(); s.rests(still=.6); s.tap(*ENTER); until(lambda: c.asked() and c.asked()[0]['text'].endswith('Me: not lost'), 'ended and started again: the same talk, with what he had typed'); over(s, c)

def test_bad_files():
    port = free_port(); s = Sim(BIN, port); os.makedirs(s.own, exist_ok=True)
    for name, b in (('list', b'one\t5\tGood\n../x\t5\tBad\nno tabs\n\t\t\n\xff\xfe\t9\tx\nlong%s\t1\ty\ntwo\t99999999999999999999\tHuge\nhalf\t3' % (b'g' * 300)), ('one.talk', b'talk 3\none' + b'title 999999999\nx'), ('asked', b'zz\n\0\1\2'), ('wishes', b'20\n99 one\n22 ../../x name\n'), ('draft', b'\xff' * 5000)): open(s.own + '/' + name, 'wb').write(b)
    s.open(); s.rests(); a = s.page(); ok(s.pid() and ink_in(a, 230, 330) > 200, 'broken files: what is good is shown'); s.tap(400, s.row(0)); s.back(); s.tap(400, s.row(1)); s.back(); ok(s.pid(), 'and nothing falls over'); over(s)

if __name__ == '__main__':
    tests = [(n, t) for n, t in list(globals().items()) if n.startswith('test_') and ONLY in n]
    def run(name, test):
        t = time.time()
        try: test()
        except BaseException as e: ok(False, '%s: %r, line %s' % (name, e, [f.lineno for f in traceback.extract_tb(e.__traceback__)]))
        print('%s: %.1f s' % (name[5:], time.time() - t), flush=True)
    todo, lock = list(reversed(tests)), threading.Lock()
    def worker(): # a few at a time: many look at the clock
        while True:
            with lock:
                if not todo: return
                one = todo.pop()
            run(*one)
    w = [threading.Thread(target=worker, daemon=True) for _ in range(int(os.environ.get('AT_ONCE', 4)))]
    for t in w: t.start()
    for t in w: t.join(240)
    if any(t.is_alive() for t in w): ok(False, 'it hangs')
    print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
