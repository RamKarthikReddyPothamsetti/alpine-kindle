"""The Terminal as a whole: the real app and the real keeper in the real Ink, on a pretend screen (rig.py), with the shell of this computer in a temporary folder.
Tests what he can rely on, not how it looks today.   python3 test_terminal.py FOLDER_WITH_THE_PROGRAMS [only THIS]      ends with "N checks, M failed" """
import os, signal, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import *
BIN = os.path.abspath(sys.argv[1]); ONLY = sys.argv[2] if len(sys.argv) > 2 else ''
checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)
def same(got, want, what): ok(got == want, '%s: %.200r, not %.200r' % (what, got, want))
def until(good, what, seconds=8):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.05)
    ok(good(), what)
def over(s): code, err = s.end(); ok(code == 0 and 'ERROR' not in err and 'runtime error' not in err, 'everything ends well: %s %s' % (code, err)); same(s.left, [], 'the app has gone with Ink')
def head(p): return hash(p[:104 * W])
def band(p, a, b): return p[a * W:b * W]
def ink_in(p, x0, y0, x1, y1): return sum(p[y * W + x] < 128 for y in range(y0, y1) for x in range(x0, x1))
def same_page(a, b, what): bad = [y for y in range(len(a) // W) if a[y * W:y * W + W] != b[y * W:y * W + W]]; ok(not bad, '%s: rows %s to %s differ' % (what, bad[:1], bad[-1:]))
def whole(s, what):
    """What was painted bit by bit is the same as the page painted anew (the look goes to dark and back, that paints everything)."""
    s.quiet(); a = s.page(); s.dark(); s.dark(); same_page(a, s.page(), 'painted whole, ' + what)
ENTER = ink.ENTER; CTRL, ESC, TAB, UP, C, D = (340, 884), (80, 884), (206, 884), (945, 884), (426, 1172), (330, 1078)
def top(s): return int(s.state()['top'])

def test_shell():
    s = Term(BIN); s.open(); s.line('stty size > size; echo "$TERM $PATH $HOME" > env; tty > tty')
    same(s.file('size'), '21 80\n', 'lines and columns above the keyboard'); e = s.file('env'); ok(e.startswith('xterm-256color /') and '/usr/local/bin' in e and e.strip().endswith('/h'), 'its surroundings: ' + e); ok('/dev/' in s.file('tty'), 'a real terminal')
    s.line('printf "\\033[1;31mbold\\033[0m \\342\\224\\214\\342\\224\\200\\342\\224\\220 \\346\\261\\211 e\\314\\201\\n"'); whole(s, 'letters, frames and wide ones'); a = s.page()
    s.back(); ok(s.state()['front'] == 'terminal', 'back closes the keyboard'); s.quiet(); b = s.page(); ok(ink_in(b, 20, 860, 1040, 1410) < 2000, 'and it is gone')
    s.tap(500, 1000); s.quiet(); ok(ink_in(s.page(), 20, 860, 1040, 1410) < 2000, 'a tap on the text does not open it'); s.tap(500, 1300); s.quiet(); s.line('stty size > size3'); same(s.file('size3'), '21 80\n', 'a tap in the lowest rows opens it')
    s.tap(500, 400); s.quiet(); ok(ink_in(s.page(), 20, 860, 1040, 1410) < 2000, 'a tap on the text closes it'); s.tap(500, 1300); s.quiet(); ok(ink_in(s.page(), 780, 1230, 1040, 1300) > 9000, 'and the lowest rows open it again')
    s.tap(500, 835); s.quiet(); ok(ink_in(s.page(), 780, 1230, 1040, 1300) > 9000, 'a tap just above the keys is a missed key, not a closing'); s.back(); s.quiet(); s.back(); same(s.state()['front'], 'home', 'the next one leaves'); over(s)

def test_keys():
    s = Term(BIN); s.open(); s.line('cat -v > keys'); s.key(ESC, TAB, UP); s.typed('a|b'); s.key(ink.DELETE); s.key(ENTER); s.key(CTRL, D); s.line('echo $? > code'); same(s.file('code'), '0\n', 'Ctrl+D ends it')
    s.line('cat -v keys > seen'); got = s.file('seen'); ok(got in ('^[\t^[[Aa|\n', '^[\t^[OAa|\n'), 'Esc, Tab, an arrow, delete: %r' % got)
    s.line('sleep 77'); s.key(CTRL, C); s.line('echo free > free'); same(s.file('free'), 'free\n', 'Ctrl+C frees the line'); whole(s, 'after keys'); over(s)

def test_sizes():
    s = Term(BIN); s.open(); open(s.home_dir + '/watch', 'w').write("trap 'stty size >> sizes' WINCH; while :; do sleep .1; done"); s.line('sh watch'); s.quiet(); s.back(); until(lambda: s.file('sizes', 1).endswith('38 80\n'), 'closing the keyboard gives lines: %r' % s.file('sizes', .1)); s.tap(500, 1300)
    until(lambda: s.file('sizes', 1).endswith('21 80\n'), 'and opening it takes them: %r' % s.file('sizes', .1)); s.key(CTRL, C)
    s.line('i=0; while [ $i -lt 400 ]; do echo line $i of many; i=$((i+1)); done; echo end > end'); s.back(); s.tap(500, 1300); s.back(); s.file('end', 20); whole(s, 'new sizes in the middle of output'); over(s)

def test_many():
    s = Term(BIN); s.open(); s.line('PS1="one "; echo 1 > w; echo first'); s.file('w'); s.quiet(); one = s.page()
    s.tap(*PLUS); s.quiet(); s.line('echo $$ > second; cd hills; echo second'); ok(s.file('second'), 'another shell'); s.quiet(); two = s.page(); ok(band(two, 0, 100) != band(one, 0, 100), 'dots and the folder stand above it'); ok(band(two, 130, 800) != band(one, 130, 800), 'its own screen')
    s.swipe(300, 500, 800, 505); s.quiet(); b = s.page(); same_page(one[130 * W:], b[130 * W:], 'a swipe to the right shows the one before')
    s.swipe(300, 500, 800, 505); same(s.page(), b, 'there is none before the first'); s.swipe(1068, 500, 500, 505); s.quiet(); same_page(two, s.page(), 'from the right edge: the next'); s.swipe(800, 500, 300, 500); same_page(two, s.page(), 'none after the last')
    for i in range(5): s.tap(*PLUS); s.quiet(.3)
    same(len([p for p in s.under()]), 6, 'six at most'); six = s.page(); s.line('exit'); until(lambda: len(s.under()) == 5, 'exit ends one'); s.quiet(); ok(s.page() != six, 'and the one beside it is there'); s.line('echo alive > alive'); same(s.file('alive'), 'alive\n', 'and works')
    s.hold(*NAME); s.tap(300, 270); s.quiet(); same(len(s.under()), 4, 'hold the name, Close'); s.line('sleep 60'); s.quiet(.8); before = s.page(); s.hold(*NAME); s.tap(300, 270); same(len(s.under()), 5, 'one with a program in it: it asks'); s.tap(800, 700); s.quiet(); same_page(before, s.page(), 'beside it is no')
    s.hold(*NAME); s.tap(300, 270); s.tap(330, 255); until(lambda: len(s.under()) == 3, 'yes ends both: %s' % s.under()); whole(s, 'after many')
    for i in range(3): s.line('exit'); s.quiet()
    until(lambda: s.state()['front'] == 'home', 'the last one ended: he is where he came from'); until(lambda: not s.keeper(), 'and the keeper has gone'); s.quiet(); s.open(); s.line('echo again > again'); same(s.file('again'), 'again\n', 'it can be opened again'); over(s)

def test_name():
    s = Term(BIN); s.open(); a = s.page(); s.line('sleep 50'); s.quiet(1); ok(head(s.page()) != head(a), 'the program gives the name'); s.key(CTRL, C); s.quiet(1); same_page(band(a, 0, 100), band(s.page(), 0, 100), 'until it ends')
    s.hold(*NAME); s.tap(300, 175); s.typed('Garden'); s.rests(); s.key(ENTER); s.quiet(); g = s.page(); ok(head(g) != head(a), 'a name of his own'); s.line('sleep 50'); s.quiet(1); same(head(s.page()), head(g), 'stays'); s.key(CTRL, C)
    s.hold(*NAME); s.tap(300, 175); s.typed('xyz'); s.back(); s.quiet(); same(head(s.page()), head(g), 'back: it was not meant'); s.line('echo k > k'); same(s.file('k'), 'k\n', 'and the keys are the terminal\'s again'); over(s)

def test_lives():
    s = Term(BIN); s.open(); s.line('echo remember; i=0; while :; do i=$((i+1)); echo $i > count; sleep .1; done'); s.file('count'); s.quiet(); a = s.page(); keeper = s.keeper(); pid = s.pid()
    s.home(); time.sleep(.5); s.say('memory 1000'); until(lambda: not s.pid(), 'Ink ends the app for memory'); n = int(s.file('count')); s.say('memory 900000'); time.sleep(.5); ok(int(s.file('count')) > n, 'what runs goes on'); s.open(); same_page(band(a, TOP, H), band(s.page(), TOP, H), 'the same page again'); ok(s.pid() and s.pid() != pid, 'from a new app')
    os.kill(s.pid()[0], signal.SIGKILL); time.sleep(.6); s.rests(); s.open(); same_page(band(a, TOP, H), band(s.page(), TOP, H), 'also after a crash'); same(s.keeper(), keeper, 'with the same keeper'); s.key(CTRL, C); s.line('echo good > good'); same(s.file('good'), 'good\n', 'it takes keys')
    k = s.keeper()[0]; os.kill(k, signal.SIGKILL); s.quiet(1); same(s.state()['front'], 'terminal', 'the keeper itself is ended: the app says so'); until(lambda: not [p for p in s.under()], 'its shells have gone, too'); s.tap(500, 600); s.quiet(1); s.line('echo new > new'); same(s.file('new'), 'new\n', 'and a tap starts a new one'); over(s)

def test_back_lines():
    s = Term(BIN); s.open(); s.line('PS1=": "; clear; i=1; while [ $i -le 2600 ]; do echo "number $i"; i=$((i+1)); done; echo done > done'); s.file('done', 40); s.quiet(1); end = s.page(); t = top(s); ok(2000 * LINE <= t <= 2410 * LINE, '2,000 lines can be scrolled back: %d' % (t // LINE)); whole(s, 'after many lines')
    s.swipe(500, 300, 500, 700, 300, rest=.4); ok(top(s) < t, 'he scrolls back'); s.quiet(); 
    s.typed('x'); s.quiet(); same(top(s), t, 'a key brings him to the newest line'); s.key(ink.DELETE); s.quiet(); same_page(end, s.page(), 'as it was')
    s.line('clear; printf first; sleep .6; printf "\\rsecond\\n%s\\n" "$(jot 24)"'); s.quiet(1); s.swipe(500, 300, 500, 460, 300, rest=.4); whole(s, 'a line that changed and left the screen at once'); s.tap(500, 835); s.quiet(); t = top(s) # just above the keys: a tap that does not close them
    s.line('(sleep 3; for i in 1 2 3 4 5 6 7 8 9; do echo late $i; done; echo x > late) &'); time.sleep(.4); s.swipe(500, 300, 500, 700, 300, rest=.4); s.quiet(); u, p = top(s), s.page(); s.file('late'); s.quiet(1); same(top(s), u, 'new lines do not move him while he reads'); same(sum(a != b for a, b in zip(band(p, TOP, 830)[::W] + band(p, TOP, 830)[100::W], band(s.page(), TOP, 830)[::W] + band(s.page(), TOP, 830)[100::W])), 0, 'nor what he reads')
    s.tap(500, 835); s.quiet(); ok(top(s) > u, 'a tap brings him down'); whole(s, 'after that'); s.line('clear'); s.quiet(); ok(top(s) < 45 * LINE, 'clear takes the old lines, too: %d' % top(s)); over(s)

def test_whole_screen():
    s = Term(BIN); s.open(); open(s.home_dir + '/long', 'w').write(''.join('paragraph %d of a long text\n' % i for i in range(300))); s.line('echo before'); s.quiet(); a = s.page(); s.line('less long'); s.quiet(1); p = s.page(); same(top(s), 0, 'a program of the whole screen has no lines before it')
    s.swipe(500, 700, 500, 700 - 5 * LINE - 10, 400, rest=.2); s.quiet(); q = s.page(); same_page(band(p, TOP + 5 * LINE, TOP + 20 * LINE), band(q, TOP, TOP + 15 * LINE), 'the finger scrolls in it, line by line')
    s.swipe(500, 300, 500, 300 + 5 * LINE + 10, 400, rest=.2); s.quiet(); same_page(band(p, TOP, TOP + 20 * LINE), band(s.page(), TOP, TOP + 20 * LINE), 'and back'); whole(s, 'in less'); s.typed('q'); s.quiet(); ok(ink_in(s.page(), 0, 130, W, 250) > 100, 'after it, the shell is there again')
    s.line('printf "\\033[?1049h\\033[?1000h\\033[?1006h"; stty raw -echo; dd bs=1 count=30 of=wheel 2>/dev/null; stty sane; printf "\\033[?1000l\\033[?1049l"; echo w > w'); s.quiet(1); s.swipe(500, 700, 500, 700 - 9 * LINE - 10, 400, rest=.2); s.quiet(); s.typed('........................................'); got = s.file('wheel', size=30); ok(got.startswith('\033[<65;') and 'M' in got, 'one that asked for the mouse gets the wheel: %r' % got); over(s)

def test_copy():
    sys.path.insert(0, ink.INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port)
    s = Term(BIN, env={'INK_LINE_PORT': str(port)}); s.open(); s.line('PS1=": "; clear; echo /usr/share/some-thing.txt and more words; echo below'); s.quiet(1); a = s.page()
    s.hold(*at(8, 0)); m = s.page(); ok(m != a and 40 < band(m, TOP + 2, TOP + 3)[14:334].count(0) + band(m, TOP + 3, TOP + 4)[14:334].count(0) < 200, 'a held word is marked, with a menu'); whole(s, 'with a menu'); s.back(); s.quiet(); same_page(a, s.page(), 'back takes both away')
    s.hold(*at(8, 0)); s.tap(330, 235); until(lambda: c.board == b'/usr/share/some-thing.txt', 'a path is one word: %r' % c.board); s.quiet(2); same_page(a, s.page(), '"Copied" goes away by itself')
    s.swipe(*at(27, 0), *at(2, 1), 300, hold=.75); s.tap(540, 480); until(lambda: any('and more words\nbelow' in v for v in c.notes().values()), 'marked over two lines, shared: %r' % c.notes()); s.quiet(2)
    s.line('cat > pasted'); s.hold(*at(60, 6)); s.tap(800, 410); s.key(ENTER); until(lambda: s.file('pasted', .1) == 'and more words\nbelow\n', 'pasted: %r' % s.file('pasted')); s.key(CTRL, C)
    s.line('printf "\\033[?2004h"; cat -v > told'); s.hold(*at(60, 10)); s.tap(800, 545); s.key(ENTER); s.key(CTRL, D); until(lambda: '^[[200~and more words' in s.file('told', .1) and 'below^[[201~' in s.file('told', .1), 'a program that asked is told what is pasted: %r' % s.file('told')); c.end(); over(s)

def test_send():
    sys.path.insert(0, ink.INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port)
    s = Term(BIN, env={'INK_LINE_PORT': str(port)}); s.open(); s.line('PS1=": "; clear; for i in $(jot 900); do echo "number $i"; done; echo done > done'); s.file('done', 30); s.quiet(1); note, p = c.sent(s); seen, text = note.split('## On the screen\n\n')[1].split('## The whole text\n\n')
    rows = ['number %d' % i for i in range(1, 901)]; ok('\n'.join(rows) in text, 'every line it still has: %r' % text[:100]); got = [l for l in seen.split('\n') if l.startswith('number')]; ok(8 < len(got) < 41 and got == rows[-len(got):], 'the last ones are what he saw: %r' % got); ok('- app: Terminal' in note, 'its name'); c.end(); over(s)

def test_ask():
    sys.path.insert(0, ink.INK + '/line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port, claude=True)
    s = Term(BIN, env={'INK_LINE_PORT': str(port)}); s.open(); s.line('PS1=": "; clear; echo the line above; echo no such-file; echo the line below'); s.quiet(1); a = s.page(); s.hold(*at(5, 1)); s.tap(330, at(0, 1)[1] + 210); s.quiet(1); s.tap(210, 290)
    until(lambda: any(t[0] == 'sent' for t in c.told), 'Ask, and Explain is answered'); t = c.asked()[0]; page = t['text'].split('<page>')[1].split('</page>')[0]; ok('<passage>\nsuch-file\n</passage>' in t['text'] and 'the line above' in page and 'the line below' in page and len(t['pictures']) == 1, 'the words, the lines around them and a picture go along: %r' % t['text'][:400])
    s.quiet(1); s.tap(500, 1300); s.quiet(1); same_page(a, s.page(), 'beside it: the same page'); c.end(); over(s)

def test_flood():
    s = Term(BIN); s.open(); open(s.home_dir + '/tick', 'w').write('$| = 1; while (1) { print "\\rtick ", $n++; select(undef, undef, undef, .01) }'); s.line('perl tick'); time.sleep(1.5); a = int(s.state()['shows']); t = time.time(); time.sleep(2); n = (int(s.state()['shows']) - a) / (time.time() - t); ok(1 < n <= 12, 'what changes all the time is painted at most 10 times a second: %.1f' % n); s.key(CTRL, C); s.line('yes "all work and no play"'); time.sleep(1.5)
    t = time.time(); s.say('down 340 884'); time.sleep(.05); s.say('up'); time.sleep(.1); s.say('down 426 1172'); time.sleep(.05); s.say('up'); s.typed('echo stopped > stopped'); s.key(ENTER); ok(s.file('stopped') == 'stopped\n' and time.time() - t < 5, 'Ctrl+C reaches it at once: %.1f s' % (time.time() - t)); whole(s, 'after a flood')
    s.line('yes'); time.sleep(.5); t = time.time(); s.home(); ok(time.time() - t < 4 and s.state()['front'] == 'home', 'and he can leave it'); s.open(); s.key(CTRL, C); s.line('echo b > b'); same(s.file('b'), 'b\n', 'it is still there'); over(s)

def run(name, test):
    t = time.time()
    try: test()
    except Exception as e: ok(False, ('%s: %r line %s' % (name, e, sys.exc_info()[2].tb_next.tb_lineno))[:300])
    print('%s: %.1f s' % (name[5:], time.time() - t), flush=True)
all_of_them = [threading.Thread(target=run, args=(n, t), name=n, daemon=True) for n, t in list(globals().items()) if n.startswith('test_') and ONLY in n]
for t in all_of_them: t.start(); time.sleep(.3)
end = time.time() + 150
for t in all_of_them:
    t.join(max(0, end - time.time()))
    if t.is_alive(): ok(False, 'it hangs: ' + t.name)
print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
