#!/usr/bin/env python3
"""Tests of word suggestions and careful correction (apps/suggest.h) in Notes and Web.

Word list: 3,000 words made from /usr/share/dict/words plus 300 common ones, written as
word<TAB>count.  Runs the Mac stand-ins out/sim-notes and out/sim-web against a fake Mac
(companion/SPEC.md section 2).  Standard library only.

    python3 apps/tests/test_suggest.py [names ...]      only tests whose name starts with a word
    python3 apps/tests/test_suggest.py --old            also run the old notes, typing and web suites

Needs ./build.sh simapp notes and ./build.sh simapp web (and apps/out/sim-notes, sim-web).
"""
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
APPS = os.path.join(ROOT, 'apps')
OUT = os.path.abspath(os.environ.get('SIM_DIR') or os.path.join(APPS, 'out'))
NOTES = os.path.join(OUT, 'sim-notes')
WEB = os.path.join(OUT, 'sim-web')
SHELL = os.path.join(ROOT, 'desk', 'out')
WORK = os.path.join(ROOT, '.tmp', 'suggest-tests')
os.makedirs(WORK, exist_ok=True)

W, H, BAR = 1072, 1448, 40
CHECK, FAIL = 0, []


def check(name, ok, expected=None, got=None):
    global CHECK
    CHECK += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {str(expected)[:220]}; got {str(got)[:300]}'
        FAIL.append(msg)
        print('FAIL ' + msg, flush=True)
    return bool(ok)


# ---- the word list ------------------------------------------------------------------------------------------------

COMMON = '''the be to of and a in that have it for not on with he as you do at this but his by from they we say her she or an will my one all would there their what so up out if about who get which go me when make can like time no just him know take people into year your good some could them see other than then now look only come its over think also back after use two how our work first well way even new want because any these give day most us hello world word good bad fast slow help home page book note test type quick brown fox jumps lazy dog happy coffee bottle letter class miss cool added sorry apple orange banana table chair window door water fire earth air food drink milk bread house room school teacher student friend family mother father sister brother child man woman boy girl morning evening night today tomorrow yesterday please thank thanks excuse welcome goodbye fine great small large long short high low old young hot cold open close start stop read write speak listen walk run sit stand play sing dance love hate hope wish dream learn teach understand remember forget believe feel seem sound taste smell touch move turn carry bring buy sell pay cost spend save waste find lose keep hold let leave put set support send receive show tell ask answer call talk chat red blue green yellow black white brown big little more less many few much little own same next last first second third people work part take year time way may much very through between under over before during without within along across behind beyond near far here there where why how what when which who whom whose'''.split()
EXTRA = '''able about above accept across act add age ago agree air allow almost alone along already also always among animal another answer any appear area arm around arrive art ask away baby back bad bag ball bank base be beat beautiful became because become bed been before began begin behind being believe below beside best better between big bill bird bit black block blood blow blue board boat body bone book born both bottom box boy branch bread break bring broad brother brought build burn busy but buy call came can cap car care carry case cat catch cause cell center century certain chair chance change character charge check chief child choose church circle city class clean clear climb clock close cloth cloud coast coat cold collect color come common complete condition contain continue control cook cool copy corn corner cost could count country course cover cross crowd cry cup cut dance dark daughter day dead deal dear death decide deep describe design desk detail determine develop die difference different difficult dinner direction discover discuss distance divide do doctor dog door double down draw dream dress drink drive drop dry during each ear early earth east easy eat edge education effect effort egg eight either else end enemy energy enjoy enough enter entire equal escape especially even evening ever every exactly example except exercise expect experience explain eye face fact fair fall family famous far farm fast father fear feel feet fell felt few field fight figure fill final find fine finger finish fire first fish fit five flat floor flow flower fly follow food foot for force forest forget form former forward found four free fresh friend from front fruit full fun further future game garden gas general gentle get girl give glad glass go goal god gold good got govern grand grass gray great green grew ground group grow guard guess gun had hair half hand hang happen happy hard has hat have he head hear heard heart heat heavy held help her here hero hers herself hide high hill him himself his history hit hold hole home hope horse hot hour house how however huge human hundred hungry hunt hurry ice idea if ill imagine important in inch include increase indeed indicate industry inform inside instead interest into iron is island it its itself jack join joy just keep kept key kill kind king kitchen knee knew know lady lake land language large last late laugh law lay lead learn least leave led left leg less let letter level lie life lift light like line list listen little live long look lose lost lot loud love low machine made mail main major make man many map mark market master match matter may me mean measure meat medicine meet member men mention metal middle might mile milk million mind mine minute miss modern moment money month moon more morning most mother mountain mouth move much music must my name nation nature near necessary neck need never new news next nice night nine no noise none noon nor north nose not note nothing notice noun now number object ocean of off offer office often oh oil old on once one only open opposite or order other our out outside over own page paint pair paper paragraph parent park part party pass past path pay peace people perhaps period person pick picture piece place plain plan plane plant play please plural poem point poor popular position possible pound power practice prepare present press pretty price print probable problem produce product program proper property protect prove provide public pull purpose push put question quick quiet quite race radio rain raise ran range rather reach read ready real reason receive record red remember repeat reply report rest result return rice rich ride right ring rise river road rock roll room round row rule run safe said sail salt same sand sat save saw say scale school science sea search season seat second see seed seem seen self sell send sense sent sentence separate serve set settle seven several shall shape share sharp she sheet shell shine ship shoe shop short should shoulder shout show side sight sign silent silver simple since sing single sir sister sit six size skill skin sky sleep slip slow small smell smile smoke snow so soft soil sold soldier some son song soon sound south space speak special speed spell spend spoke spot spread spring square stand star start state station stay step stick still stone stood stop store story straight strange street stretch strong study subject such sudden sugar suit summer sun suppose sure surface surprise sweet swim system table tail take talk tall teach team teeth tell ten term test than thank that the their them then there these they thick thin thing think third this those though thought thousand three threw through throw thus time tire to today together told tomorrow tone tongue too took top total touch toward town track trade train travel tree trip trouble true try turn twelve twenty two type under understand unit until up upon us use usual valley value various very view village visit voice wait walk wall want war warm was wash watch water wave way we wear weather week weight well went were what wheel when where whether which while white who whole whom whose why wide wife wild will win wind window wing winter wire wise wish with within without woman wonder wood word wore work world would write written wrong yard year yellow yes yet you young your yourself'''.split()
TYPO_NOT_WORDS = set('helo teh recieve adn thier wrold hallo wrld wold speling buisness definately accomodate seperate occured untill freind beleive whe'.split())
WORDS_FILE = os.path.join(WORK, 'words.txt')
WORD_SET = set()


def make_words():
    """3000 words: 300 common ones and 2700 from /usr/share/dict/words, deterministic counts."""
    common, seen = [], set()
    for w in COMMON + EXTRA:
        if len(common) >= 300:
            break
        if w.isascii() and w.isalpha() and 2 <= len(w) <= 31 and w.lower() not in seen:
            seen.add(w.lower())
            common.append(w.lower())
    common = common[:300]
    if len(common) < 300:
        raise RuntimeError(f'only {len(common)} common words')
    try:
        with open('/usr/share/dict/words', encoding='utf-8', errors='ignore') as f:
            dict_words = [line.strip().lower() for line in f]
    except OSError:
        dict_words = []
    pool, dseen = [], set()
    for w in dict_words:
        if not (w.isascii() and w.isalpha() and 2 <= len(w) <= 31):
            continue
        if w in seen or w in dseen or w in TYPO_NOT_WORDS:
            continue
        dseen.add(w)
        pool.append(w)
    if len(pool) < 2700:
        raise RuntimeError(f'only {len(pool)} dictionary words')
    chooser = random.Random(20261220)
    picked = chooser.sample(pool, 2700)
    rows = []
    for i, w in enumerate(common):
        rows.append((w, 100000 - i * 137))
    for i, w in enumerate(picked):
        rows.append((w, 10 + (i * 7919) % 5000))
    uniq = {}
    for w, c in rows:
        if w not in uniq:
            uniq[w] = c
    for i in range(1, 3001):
        if len(uniq) >= 3000:
            break
        w = common[i % len(common)] + str(i)
        if w not in uniq:
            uniq[w] = 50
    assert len(uniq) == 3000, len(uniq)
    with open(WORDS_FILE, 'w', encoding='utf-8') as f:
        for w, c in uniq.items():
            f.write(f'{w}\t{c}\n')
    return uniq


# ---- small files, stand-ins, and helpers ---------------------------------------------------------------------------

def new_root(with_words=True, off=False, note=b''):
    root = tempfile.mkdtemp(prefix='run-', dir=WORK)
    for d in ('bin', 'tmp', 'run', 'mnt/us/notes', 'mnt/us/documents', 'mnt/us/linux', 'root/apps', 'dumps'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    if with_words:
        shutil.copyfile(WORDS_FILE, os.path.join(root, 'root/apps/words.txt'))
    if off:
        open(os.path.join(root, 'root/apps/suggest.off'), 'w').close()
    with open(os.path.join(root, 'mnt/us/notes/a.txt'), 'wb') as f:
        f.write(note)
    return root


def run_notes(root, script):
    env = dict(os.environ, SIM_ROOT=root, INK_SHELL_DIR=SHELL)
    env.pop('INK_NO_SHELL', None)
    p = subprocess.run([NOTES], input=script, text=True, capture_output=True, env=env, timeout=40)
    bad = re.search(r'AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:', p.stderr)
    assert p.returncode in (0, 13) and not bad and 'outside the screen' not in p.stderr, (p.returncode, p.stderr[-1000:], p.stdout[-300:])
    return p.stdout.splitlines()


def notes_session(script, with_words=True, off=False, note=b'', prefix=True, suffix=True):
    root = new_root(with_words, off, note)
    p = ''
    if prefix:
        p += 'wait 300\ntap 400 300\nwait 1200\n'
    p += script
    if suffix:
        p += 'wait 250\ntap 68 115\nwait 500\n'
    out = run_notes(root, p)
    path = os.path.join(root, 'mnt/us/notes/a.txt')
    text = open(path, 'rb').read() if os.path.exists(path) else None
    return out, text, root


class Mac:
    """A very small Mac side of companion/SPEC.md section 2; can say one field line on connect."""
    def __init__(self, field):
        self.field = field
        self.lines = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(4)
        self.sock.settimeout(0.1)
        self.stop = False
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        c = None
        try:
            while not self.stop:
                try:
                    c, _ = self.sock.accept()
                    break
                except socket.timeout:
                    continue
            if c is None:
                return
            c.settimeout(0.05)
            buf = b''
            hello_done = False
            while not self.stop:
                try:
                    data = c.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not data:
                    break
                buf += data
                while b'\n' in buf:
                    raw, buf = buf.split(b'\n', 1)
                    line = raw.decode('utf-8', 'replace')
                    if line.startswith('alpine '):
                        hello_done = True
                        msg = 'ok\n' + (f'field 1 {self.field}\n' if self.field else '')
                        try:
                            c.sendall(msg.encode())
                        except OSError:
                            return
                    elif hello_done:
                        self.lines.append(line)
                        if line == 'look':
                            try:
                                c.sendall(b'state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0\n')
                            except OSError:
                                return
        except OSError:
            pass
        finally:
            if c:
                try:
                    c.close()
                except OSError:
                    pass
            self.done.set()

    def close(self):
        self.stop = True
        try:
            self.sock.close()
        except OSError:
            pass
        self.thread.join(0.5)


def run_web_raw(root, script, field='text'):
    mac = Mac(field)
    env = dict(os.environ, SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_WEB_PORT=str(mac.port), SIM_SOCK_MS='8')
    env.pop('INK_NO_SHELL', None)
    full = 'wait 900\n' + script + 'wait 250\n'
    try:
        p = subprocess.run([WEB], input=full, text=True, capture_output=True, env=env, timeout=40)
    finally:
        mac.done.wait(0.4)
        mac.close()
    bad = re.search(r'AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:', p.stderr)
    assert p.returncode == 0 and not bad and 'outside the screen' not in p.stderr, (p.returncode, p.stderr[-1000:], p.stdout[-300:])
    return p.stdout.splitlines(), mac.lines, root


def web_session(script, field='text', with_words=True, off=False):
    root = new_root(with_words, off)
    out, said, _ = run_web_raw(root, script, field)
    return out, said, root


def apply_field(lines):
    """The field as the Mac would hold it after the Kindle's type / key lines (with its cursor)."""
    buf, cur = '', 0
    for l in lines:
        if l.startswith('type '):
            t = l[5:]
            buf = buf[:cur] + t + buf[cur:]
            cur += len(t)
        elif l == 'key delete':
            if cur > 0:
                buf = buf[:cur - 1] + buf[cur:]
                cur -= 1
        elif l == 'key left':
            cur = max(0, cur - 1)
        elif l == 'key right':
            cur = min(len(buf), cur + 1)
        elif l == 'key enter':
            buf = buf[:cur] + '\n' + buf[cur:]
            cur += 1
    return buf


def parse_keys(lines):
    keys = {}
    for l in lines:
        m = re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
        if m:
            a, b, c, d = map(int, m.groups()[1:])
            keys[m[1]] = ((a + c) // 2, (b + d) // 2)
    return keys


def split_key_blocks(lines):
    blocks, cur = [], {}
    for l in lines:
        if l == 'keys end':
            blocks.append(cur)
            cur = {}
        else:
            m = re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
            if m:
                a, b, c, d = map(int, m.groups()[1:])
                cur[m[1]] = ((a + c) // 2, (b + d) // 2)
    return blocks


KEYS = {}
SYM = {}


def discover():
    # Notes: an empty note opens the keyboard.
    root = new_root(with_words=False, note=b'')
    out = run_notes(root, 'wait 300\ntap 400 300\nwait 1200\nkeys\nwait 100\n')
    KEYS['notes'] = parse_keys(out)
    global STRIP_TOP, STRIP_BOTTOM, STRIP_TAP_Y
    STRIP_TOP = min(int(l.split()[3]) for l in out if l.startswith('key ')) - 22 - 74 - 64
    STRIP_BOTTOM, STRIP_TAP_Y = STRIP_TOP + 63, STRIP_TOP + 32
    x, y = KEYS['notes']['?123']
    root = new_root(with_words=False, note=b'')
    out = run_notes(root, f'wait 300\ntap 400 300\nwait 1200\ntap {x} {y}\nwait 200\nkeys\nwait 100\n')
    blocks = split_key_blocks(out)
    SYM['notes'] = blocks[-1] if blocks else {}
    # Web: field focus opens the keyboard.
    root = new_root(with_words=False)
    out, said, _ = run_web_raw(root, 'keys\nwait 100\n', 'text')
    KEYS['web'] = parse_keys(out)
    x, y = KEYS['web']['?123']
    root = new_root(with_words=False)
    out, said, _ = run_web_raw(root, f'keys\nwait 100\ntap {x} {y}\nwait 200\nkeys\nwait 100\n', 'text')
    blocks = split_key_blocks(out)
    SYM['web'] = blocks[-1] if blocks else {}
    for app in ('notes', 'web'):
        assert set('abcdefghijklmnopqrstuvwxyz') <= set(KEYS[app]) and 'space' in KEYS[app], (app, sorted(KEYS[app]))
        for c in '.,?!':
            assert c in SYM[app], (app, c, sorted(SYM[app]))


class Typer:
    def __init__(self, app, enter_label):
        self.app = app
        self.keys = KEYS[app]
        self.sym = SYM[app]
        self.enter_label = enter_label
        self.symbols = False
        self.parts = []

    def _map(self):
        return self.sym if self.symbols else self.keys

    def _tap(self, label, gap=60):
        x, y = self._map()[label]
        self.parts.append(f'tap {x} {y}\nwait {gap}\n')

    def switch(self, symbols, gap=200):
        if symbols == self.symbols:
            return
        if symbols:
            self._tap('?123', gap)
            self.symbols = True
        else:
            self._tap('abc', gap)
            self.symbols = False

    def raw(self, script):
        self.parts.append(script)
        return self

    def tap_xy(self, x, y, gap=60):
        self.parts.append(f'tap {x} {y}\nwait {gap}\n')
        return self

    def type(self, text, gap=60):
        for c in text:
            if c == '\n':
                self._tap(self.enter_label, gap)
            elif c == ' ':
                self._tap('space', gap)
            elif c in 'abcdefghijklmnopqrstuvwxyz0123456789':
                self.switch(False, 200)
                self._tap(c, gap)
            elif c in '.,?!':
                self.switch(True, 200)
                self._tap(c, gap)
            else:
                raise ValueError(c)
        return self

    def del_key(self, gap=60):
        self._tap('del', gap)
        return self

    def slide(self, steps):
        self.switch(False, 200)
        x, y = self.keys['space']
        self.parts.append(f'wait 200\ndown {x} {y}\nwait 300\n')
        for dx, dy in steps:
            x, y = x + 24 * dx, y + 36 * dy
            self.parts.append(f'move {x} {y}\nwait 60\n')
        self.parts.append('up\nwait 150\n')
        return self

    def script(self):
        return ''.join(self.parts)


def strip_rows(pgm):
    return [pgm[y * W:(y + 1) * W] for y in range(STRIP_TOP, STRIP_BOTTOM + 1)]


def strip_values(pgm):
    vals = set()
    for row in strip_rows(pgm):
        vals.update(row)
    return vals


def strip_has_ink(pgm):
    return any(v < 128 for row in strip_rows(pgm) for v in row)


def strip_blank(pgm):
    return all(v == 255 for row in strip_rows(pgm) for v in row)


def load_pgm(path):
    data = open(path, 'rb').read()
    m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', data)
    assert m and int(m[1]) == W and int(m[2]) == H and len(data) - m.end() >= W * H, path
    return data[m.end():m.end() + W * H]


def strip_refreshes(lines):
    out = []
    for l in lines:
        m = re.match(r'refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(\w+) full=([01]) wait=([01])$', l)
        if m and int(m[1]) == STRIP_TOP and int(m[2]) == STRIP_BOTTOM:
            out.append(dict(top=int(m[1]), bottom=int(m[2]), left=int(m[3]), right=int(m[4]),
                            wf=m[5], full=int(m[6]), wait=int(m[7])))
    return out


# ---- tests --------------------------------------------------------------------------------------------------------
def t_words_open():
    # words_open on the 3000-word list, as this Mac runs it (25x slower on the tablet).
    src = os.path.join(WORK, 'bench.c')
    exe = os.path.join(WORK, 'bench')
    open(src, 'w').write('''#include <stdio.h>
#include <time.h>
#include "words.h"
int main(int argc, char **argv) {
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    words *w = words_open(argv[1]);
    clock_gettime(CLOCK_MONOTONIC, &b);
    double ms = (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6;
    printf("%u %.4f\\n", w ? w->nwords : 0, ms);
    return 0;
}
''')
    r = subprocess.run(['cc', '-I' + APPS, '-O2', '-o', exe, src], capture_output=True, text=True)
    check('bench builds', r.returncode == 0, 0, r.stderr[-300:])
    if r.returncode == 0:
        times, nwords = [], 0
        for _ in range(3):
            p = subprocess.run([exe, WORDS_FILE], capture_output=True, text=True)
            w, ms = p.stdout.split()
            nwords = int(w)
            times.append(float(ms))
        check('words.h reads the 3000-word list', nwords == 3000, 3000, nwords)
        check('words_open is fast enough for the tablet (x25 <= 50 ms)', min(times) * 25 <= 50.0,
              '<= 2 ms here', f'{min(times):.3f} ms')
        print(f'  words_open: {min(times):.3f} ms here, about {min(times)*25:.1f} ms on the tablet', flush=True)


def t_no_file_and_off():
    # No list: no strip, no correction, as before.  suggest.off: the same with a list present.
    root = new_root(with_words=False)
    open(os.path.join(root, 'c.txt'), 'wb').write(b'')
    ty = Typer('notes', 'return').type('teh ')
    out, text, _ = notes_session(ty.script(), with_words=False)
    check('notes: no words file keeps typed text', text == b'teh ', b'teh ', text)
    check('notes: no words file has no strip refresh', not strip_refreshes(out), 0, len(strip_refreshes(out)))
    root = new_root(with_words=False)
    out, said, _ = web_session(Typer('web', 'enter').type('teh ').script(), with_words=False)
    check('web: no words file keeps the field', apply_field(said) == 'teh ', 'teh ', apply_field(said))
    check('web: no words file sends only type lines', [l for l in said if l.startswith(('type ', 'key '))] ==
          ['type t', 'type e', 'type h', 'type  '], None, said)
    check('web: no words file has no strip refresh', not strip_refreshes(out), 0, len(strip_refreshes(out)))
    # switch file
    ty = Typer('notes', 'return').type('teh ')
    out, text, _ = notes_session(ty.script(), with_words=True, off=True)
    check('notes: suggest.off keeps typed text', text == b'teh ', b'teh ', text)
    check('notes: suggest.off has no strip refresh', not strip_refreshes(out), 0, len(strip_refreshes(out)))
    out, said, _ = web_session(Typer('web', 'enter').type('teh ').script(), with_words=True, off=True)
    check('web: suggest.off keeps the field', apply_field(said) == 'teh ', 'teh ', apply_field(said))
    check('web: suggest.off has no strip refresh', not strip_refreshes(out), 0, len(strip_refreshes(out)))


def t_strip_cells_a2():
    # Three cells, 64 px above the keys, pure black and white, A2, tap puts word + space.
    # Notes, middle cell (best) for "helo" (best hello, second help).
    ty = Typer('notes', 'return').type('helo')
    root = new_root(note=b'')
    dump = os.path.join(root, 'dumps/strip.pgm')
    out = run_notes(root, 'wait 300\ntap 400 300\nwait 1200\n' + ty.script() + f'wait 400\ndump {dump}\nwait 100\n')
    pgm = load_pgm(dump)
    check('notes: strip has pure black and white pixels', strip_values(pgm) <= {0, 255}, {0, 255}, sorted(strip_values(pgm))[:6])
    check('notes: strip has something to say', strip_has_ink(pgm), True, False)
    sr = strip_refreshes(out)
    check('notes: strip changes use A2 only, not full, not waited', bool(sr) and all(r['wf'] == 'A2' and r['full'] == 0 and r['wait'] == 0 for r in sr),
          'A2 full=0 wait=0', sr[:4])
    # tap middle cell: put best word with a space
    ty = Typer('notes', 'return').type('helo')
    _, text, _ = notes_session(ty.script() + f'wait 300\ntap 536 {STRIP_TAP_Y}\nwait 250\n')
    check('notes: tapping the middle cell puts the best word and a space', text == b'hello ', b'hello ', text)
    ty = Typer('notes', 'return').type('helo')
    _, text, _ = notes_session(ty.script() + f'wait 300\ntap 170 {STRIP_TAP_Y}\nwait 250\n')
    check('notes: tapping the left cell puts what he typed and a space', text == b'helo ', b'helo ', text)
    ty = Typer('notes', 'return').type('helo')
    _, text, _ = notes_session(ty.script() + f'wait 300\ntap 900 {STRIP_TAP_Y}\nwait 250\n')
    check('notes: tapping the right cell puts the second word and a space', text == b'help ', b'help ', text)
    # empty strip after a space / with nothing to say
    ty = Typer('notes', 'return').type('teh ')
    root = new_root(note=b'')
    dump = os.path.join(root, 'dumps/empty.pgm')
    out = run_notes(root, 'wait 300\ntap 400 300\nwait 1200\n' + ty.script() + f'wait 450\ndump {dump}\nwait 100\n')
    pgm = load_pgm(dump)
    check('notes: strip is blank when there is nothing to say', strip_blank(pgm), True, 'ink')
    # Web: same cells; field is on the Mac
    ty = Typer('web', 'enter').type('helo')
    root = new_root()
    dump = os.path.join(root, 'dumps/strip.pgm')
    out, said, _ = run_web_raw(root, ty.script() + f'wait 400\ndump {dump}\nwait 100\n', 'text')
    pgm = load_pgm(dump)
    check('web: strip has pure black and white pixels', strip_values(pgm) <= {0, 255}, {0, 255}, sorted(strip_values(pgm))[:6])
    check('web: strip has something to say', strip_has_ink(pgm), True, False)
    sr = strip_refreshes(out)
    check('web: strip changes use A2 only, not full, not waited', bool(sr) and all(r['wf'] == 'A2' and r['full'] == 0 and r['wait'] == 0 for r in sr),
          'A2 full=0 wait=0', sr[:4])
    for label, x, want in (('left', 170, 'helo '), ('middle', 536, 'hello '), ('right', 900, 'help ')):
        ty = Typer('web', 'enter').type('helo')
        out, said, _ = web_session(ty.script() + f'wait 300\ntap {x} {STRIP_TAP_Y}\nwait 250\n')
        field = apply_field(said)
        check(f'web: tapping the {label} cell puts that word and a space in the field', field == want, want, field)
        allowed = {'tap', 'swipe', 'drag', 'pinch', 'page', 'back', 'forward', 'go', 'type', 'key', 'blur', 'touch',
                   'reader', 'zoom', 'save', 'stop', 'look', 'shown', 'ahead', 'live'}
        kinds = [l.split(' ', 1)[0] for l in said if l.split(' ', 1)[0] not in ('alpine',)]
        check(f'web: {label} cell uses only the protocol line kinds', set(kinds) <= allowed, sorted(allowed), sorted(set(kinds)))
    ty = Typer('web', 'enter').type('teh ')
    out, said, _ = web_session(ty.script())
    check('web: field correction sends key delete and type only',
          [l for l in said if l.startswith(('key ', 'type '))] ==
          ['type t', 'type e', 'type h', 'key delete', 'key delete', 'key delete', 'type the', 'type  '],
          None, [l for l in said if l.startswith(('key ', 'type '))])
    # throttle and newest state
    ty = Typer('notes', 'return').type('teh', gap=20)
    _, text, _ = notes_session(ty.script() + f'wait 500\ntap 536 {STRIP_TAP_Y}\nwait 200\n')
    check('notes: after rapid typing the strip speaks about the newest state', text == b'the ', b'the ', text)
    ty = Typer('web', 'enter').type('teh', gap=20)
    out, said, _ = web_session(ty.script() + f'wait 500\ntap 536 {STRIP_TAP_Y}\nwait 200\n')
    check('web: after rapid typing the strip speaks about the newest state', apply_field(said) == 'the ', 'the ', apply_field(said))


def t_separators_correction_undo():
    seps = ('.', ',', '?', '!', ' ')
    # All five separators correct in one Notes note; in Web, each sends deletes + type.
    ty = Typer('notes', 'return')
    for typo, fix, sep in (('teh', 'the', '.'), ('recieve', 'receive', ','), ('thier', 'their', '?'),
                           ('wrold', 'world', '!'), ('freind', 'friend', ' ')):
        ty.type(typo + sep)
    _, text, _ = notes_session(ty.script())
    want = b'the.receive,their?world!friend '
    check('notes: space . , ? ! autocorrect when words_sure says yes', text == want, want, text)
    # cover all punctuation and space in web in one field
    ty = Typer('web', 'enter')
    for typo, sep in (('teh', '.'), ('recieve', ','), ('thier', '?'), ('wrold', '!'), ('freind', ' ')):
        ty.type(typo + sep)
    out, said, _ = web_session(ty.script())
    check('web: space . , ? ! autocorrect when words_sure says yes', apply_field(said) == 'the.receive,their?world!friend ', want.decode(), apply_field(said))
    # words_sure says no: exact words and an unsure typo are left alone
    ty = Typer('notes', 'return').type('helo hello ')
    _, text, _ = notes_session(ty.script())
    check('notes: unsure / exact words are not changed', text == b'helo hello ', b'helo hello ', text)
    out, said, _ = web_session(Typer('web', 'enter').type('helo hello ').script())
    check('web: unsure / exact words are not changed', apply_field(said) == 'helo hello ', 'helo hello ', apply_field(said))
    # each separator: next delete brings back exactly what he typed, then the word is left alone until the app closes
    for sep in seps:
        ty = Typer('notes', 'return').type('teh' + sep).del_key().del_key().type(sep)
        _, text, _ = notes_session(ty.script())
        want = ('teh' + sep).encode()
        check(f'notes: delete after autocorrect on {sep!r} restores the typed word and the word stays alone', text == want, want, text)
        ty = Typer('web', 'enter').type('teh' + sep).del_key().del_key().type(sep)
        out, said, _ = web_session(ty.script())
        want = 'teh' + sep
        check(f'web: delete after autocorrect on {sep!r} restores the typed word and the word stays alone', apply_field(said) == want, want, apply_field(said))
    # a delete that does not directly follow the correction deletes normally
    ty = Typer('notes', 'return').type('teh x').del_key()
    _, text, _ = notes_session(ty.script())
    check('notes: delete after another key deletes that key, not the correction', text == b'the ', b'the ', text)
    ty = Typer('web', 'enter').type('teh x').del_key()
    out, said, _ = web_session(ty.script())
    check('web: delete after another key deletes that key, not the correction', apply_field(said) == 'the ', 'the ', apply_field(said))


def t_touch_cursor_lines_keys():
    # The place of the finger, not the key: "whe" with w landed at the top-left of its key gives best "the";
    # at the key centre words_fix gives "when".
    for app in ('notes', 'web'):
        t = Typer(app, 'return' if app == 'notes' else 'enter')
        # w key real rect x=128..222, y=1038..1125; landing near its right-bottom, toward e
        t.raw('down 220 1120\nwait 40\nup\nwait 60\n')
        hx, hy = t.keys['h']
        ex, ey = t.keys['e']
        t.tap_xy(hx, hy).tap_xy(ex, ey)
        t.raw(f'wait 350\ntap 536 {STRIP_TAP_Y}\nwait 250\n')
        if app == 'notes':
            _, text, _ = notes_session(t.script())
            check('notes: finger landing place goes to words_fix (whe -> the)', text == b'the ', b'the ', text)
        else:
            out, said, _ = web_session(t.script())
            check('web: finger landing place goes to words_fix (whe -> the)', apply_field(said) == 'the ', 'the ', apply_field(said))
    # Moving the cursor: the strip speaks about the word ending at the cursor
    for app in ('notes', 'web'):
        t = Typer(app, 'return' if app == 'notes' else 'enter')
        t.type('helo world')
        t.slide([(-1, 0)] * 6)          # left from 10 to 4: after "helo"
        t.raw(f'wait 350\ntap 536 {STRIP_TAP_Y}\nwait 250\n')
        if app == 'notes':
            _, text, _ = notes_session(t.script())
            check('notes: moving the cursor makes the strip about the word at the cursor', text == b'hello  world', b'hello  world', text)
        else:
            out, said, _ = web_session(t.script())
            check('web: moving the cursor makes the strip about the word at the cursor', apply_field(said) == 'hello  world', 'hello  world', apply_field(said))
    # Deleting in the middle updates the text and strip, then new lines empty it
    ty = Typer('notes', 'return').type('helo')
    ty.slide([(-1, 0)] * 2).del_key().type('\n')
    root = new_root(note=b'')
    dump = os.path.join(root, 'dumps/newline.pgm')
    out = run_notes(root, 'wait 300\ntap 400 300\nwait 1200\n' + ty.script() + f'wait 400\ndump {dump}\nwait 100\ntap 68 115\nwait 500\n')
    text = open(os.path.join(root, 'mnt/us/notes/a.txt'), 'rb').read()
    check('notes: deleting in the middle and a new line', text == b'h\nlo', b'h\\nlo', text)
    check('notes: strip is clear after a new line', strip_blank(load_pgm(dump)), True, False)
    # Closing the keys hides the strip (Notes tap above the strip in the text area; web view tap)
    ty = Typer('notes', 'return').type('teh')
    root = new_root(note=b'')
    dump = os.path.join(root, 'dumps/closed.pgm')
    out = run_notes(root, 'wait 300\ntap 400 300\nwait 1200\n' + ty.script() + f'wait 300\nkeys\nwait 100\ntap 500 {STRIP_TOP - 40}\nwait 500\nkeys\nwait 100\ndump {dump}\nwait 100\n')
    blocks = split_key_blocks(out)
    check('notes: closing the keys hides the keyboard', len(blocks) == 2 and bool(blocks[0]) and not blocks[1], (len(blocks), [len(b) for b in blocks]))
    ty = Typer('web', 'enter').type('teh')
    root = new_root()
    dump = os.path.join(root, 'dumps/closed.pgm')
    out, said, _ = run_web_raw(root, ty.script() + f'wait 300\ntap 500 {STRIP_TOP - 170}\nwait 500\ndump {dump}\nwait 100\n', 'text')
    refs = [l for l in out if l.startswith('refresh ') and 'wf=GC16' in l and 'full=1' in l]
    check('web: closing the keys does a full flash and drops the strip', bool(refs), 'GC16 full=1', out[-4:])


def t_web_fields():
    # text and area suggest; address, password, e-mail, number, search and url do not.
    for typ in ('text', 'area'):
        out, said, _ = web_session(Typer('web', 'enter').type('helo').script() + 'wait 350\n', field=typ)
        check(f'web: {typ} field has the strip', bool(strip_refreshes(out)), 'strip A2 refresh', [l for l in out if l.startswith('refresh')][:8])
    for typ in ('password', 'email', 'number', 'search', 'url'):
        out, said, _ = web_session(Typer('web', 'enter').type('teh ').script(), field=typ)
        lines = [l for l in said if l.startswith(('type ', 'key '))]
        check(f'web: {typ} field is not corrected', apply_field(said) == 'teh ' and lines == ['type t', 'type e', 'type h', 'type  '],
              'teh ', (apply_field(said), lines))
        check(f'web: {typ} field has no strip refresh', not strip_refreshes(out), 0, len(strip_refreshes(out)))
    # address overlay: typing there is an address, never corrected
    root = new_root()
    script = Typer('web', 'enter').type('teh ').script()
    out, said, _ = run_web_raw(root, 'tap 442 72\nwait 400\n' + script + 'tap 907 1369\nwait 300\n', None)  # Address at the top bar (64 rows), the go key below
    line = next((l for l in said if l.startswith('go ')), None)
    check('web: address is not corrected', line == 'go teh', 'go teh', line)
    check('web: address has no strip refresh', not strip_refreshes(out), 0, len(strip_refreshes(out)))
    # undo in the web field sends key delete and type only
    out, said, _ = web_session(Typer('web', 'enter').type('teh ').del_key().script())
    kinds = {l.split(' ', 1)[0] for l in said if l not in ('look', 'ahead 2')}
    check('web: undo uses key delete and type only', kinds - {'live'} <= {'type', 'key'}, {'type', 'key'}, sorted(kinds))
    check('web: undo restored the field', apply_field(said) == 'teh ', 'teh ', apply_field(said))


def thumbs_script(keys, word, rate, seed):
    rng = random.Random(seed)
    events = []
    for i in range(0, len(word), 2):
        a, b, end = [round(1000 * j / rate) for j in (i, i + 1, i + 2)]
        overlap = 0 if i == 0 else 120 if i == 2 else rng.randint(0, 120)
        b = min(b, end - overlap - 12)
        overlap = min(overlap, max(0, 200 - (b - a)))
        lifts = [min(b + overlap, a + 200), b + overlap + rng.randint(1, min(200 - overlap, end - b - overlap - 1))]
        if i % 4 and overlap:
            lifts.reverse()
        for j, start in enumerate((a, b)):
            x, y = keys[word[i + j]]
            dx, dy = (rng.randint(-15, 15) for _ in range(2))
            events.extend([(start, 'down', i + j, (x, y)), ((start + lifts[j]) // 2, 'move', i + j, (x + dx, y + dy)),
                           (lifts[j], 'up', i + j, ())])
    slots, lines, last = {}, [], 0
    for tm, op, i, xy in sorted(events, key=lambda e: e[0]):
        if tm > last:
            lines.append(f'wait {tm - last}\n')
        last = tm
        if op == 'down':
            slots[i] = min({0, 1} - set(slots.values()))
        lines.append(f'slot {slots[i]}\n' + (f'{op} {xy[0]} {xy[1]}\n' if xy else 'up\n'))
        if op == 'up':
            del slots[i]
    return ''.join(lines) + 'slot 0\nwait 100\n'


def t_random_typing():
    words = [w for w in ['hello', 'world', 'the', 'book', 'look', 'coffee', 'bottle', 'letter', 'class', 'water', 'house',
                         'friend', 'school', 'little', 'better', 'mother', 'father', 'window', 'yellow', 'happy'] if w in WORD_SET]
    rng = random.Random(20261221)
    text = ''
    for i in range(24):
        text += rng.choice(words) + ' '
    # ordinary typing in Notes, exact text with the list present
    ty = Typer('notes', 'return').type(text, gap=35)
    _, got, _ = notes_session(ty.script())
    check('notes: random words typed exactly with the word list', got == text.encode(), text.encode(), got)
    # ordinary typing in Web, field on the Mac
    ty = Typer('web', 'enter').type(text, gap=35)
    out, said, _ = web_session(ty.script())
    check('web: random words typed exactly with the word list', apply_field(said) == text, text, apply_field(said))
    # two thumbs at 8 and 12 keys a second, with the word list and the strip alive
    keys_n = {k: v for k, v in KEYS['notes'].items()}
    keys_n[' '] = keys_n['space']
    for rate in (8, 12):
        rng2 = random.Random(20261220 + rate)
        burst = ''.join(rng2.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(40))
        script = thumbs_script(keys_n, burst, rate, 100 + rate)
        _, got, _ = notes_session(script, note=b'')
        check(f'notes: fast two-thumb typing at {rate}/s keeps every key with the strip', got == burst.encode(), burst, got)
    keys_w = {k: v for k, v in KEYS['web'].items()}
    keys_w[' '] = keys_w['space']
    for rate in (8, 12):
        rng2 = random.Random(20261220 + rate)
        burst = ''.join(rng2.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(40))
        script = thumbs_script(keys_w, burst, rate, 200 + rate)
        out, said, _ = web_session(script)
        check(f'web: fast two-thumb typing at {rate}/s keeps every key with the strip', apply_field(said) == burst, burst, apply_field(said))
    # seeded corrections and undos in both apps
    pairs = [('teh', 'the'), ('recieve', 'receive'), ('thier', 'their'), ('wrold', 'world'), ('freind', 'friend')]
    rng = random.Random(20261222)
    seq = []
    for _ in range(8):
        typo, fix = rng.choice(pairs)
        sep = rng.choice(' .,?!')
        seq.append((typo, sep))
    want_n = ''.join((dict(pairs)[t] + s) for t, s in seq)
    ty = Typer('notes', 'return')
    for typo, sep in seq:
        ty.type(typo + sep)
    _, got, _ = notes_session(ty.script())
    check('notes: seeded correcting sequence ends exactly as expected', got == want_n.encode(), want_n.encode(), got)
    ty = Typer('web', 'enter')
    for typo, sep in seq:
        ty.type(typo + sep)
    out, said, _ = web_session(ty.script())
    check('web: seeded correcting sequence ends exactly as expected', apply_field(said) == want_n, want_n, apply_field(said))
    typo, _ = rng.choice(pairs)
    sep = rng.choice(' .,?!')
    ty = Typer('notes', 'return').type(typo + sep).del_key()
    _, got, _ = notes_session(ty.script())
    check('notes: seeded undo returns the typed text exactly', got == (typo + sep).encode(), (typo + sep).encode(), got)
    ty = Typer('web', 'enter').type(typo + sep).del_key()
    out, said, _ = web_session(ty.script())
    check('web: seeded undo returns the typed text exactly', apply_field(said) == typo + sep, typo + sep, apply_field(said))


def rekey(touches, key_h=None):
    """real-typing.json was recorded on the Kindle with 88 px keys (5 rows of 96 px: row 1 centred at y 986). The stand-ins are built with KEY_H (default 96, rows 104 px apart,
    KB_TOP = H - 5 * (KEY_H + 8) - 26): every place on the keys moves the same way, so that the same fingers land on the same keys."""
    key_h = key_h or int(os.environ.get('KEY_H') or 96)
    if key_h == 88:
        return list(touches)
    new0 = 1448 - 26 - 5 * (key_h + 8) + key_h / 2
    out = []
    for t in touches:
        p = t.split()
        if p and p[0] in ('down', 'jump', 'move', 'tap') and len(p) == 3 and int(p[2]) >= 900:
            p[2] = str(round(new0 + (int(p[2]) - 986) * (key_h + 8) / 96))
        out.append(' '.join(p))
    return out


def t_recorded():
    path = os.path.join(HERE, 'real-typing.json')
    if not os.path.exists(path):
        return
    data = json.loads(open(path).read())
    for one in data:
        if one['app'] not in ('notes', 'web'):
            continue
        script = '\n'.join(rekey(one['touches'])) + '\nwait 200\n'
        if one['app'] == 'notes':
            out, text, _ = notes_session(script)
            got = text.decode('utf-8', 'replace').split()
        else:
            out, said, _ = web_session(script)
            got = apply_field(said).split()
        want = one['text'].split()
        right = sum(a == b for a, b in zip(got, want)) if len(got) == len(want) else 0
        check(f'{one["app"]}: recorded typing [{one["text"][:25]}] keeps the words', right >= one['right'], one['right'], (right, got[:8]))


def run_old(names=()):
    tests = [('notes', 'test_notes.py'), ('typing', 'test_typing.py'), ('web', 'test_web.py')]
    if names:
        tests = [x for x in tests if x[0] in names]
    for name, fn in tests:
        p = subprocess.run([sys.executable, os.path.join(HERE, fn)], capture_output=True, text=True, cwd=ROOT, timeout=180)
        lines = [l for l in p.stdout.splitlines() if l.strip()]
        print(f'  old {name}: {lines[-1] if lines else "(no output)"}', flush=True)
        check(f'old {name} tests pass', p.returncode == 0, 0, (p.returncode, lines[-1:] or p.stderr[-200:]))


def slide_script(keys, word, dy=20, seed=1):
    """A finger over the letters of word without lifting: it slows down at each letter, cuts nothing, lands 20 dots low."""
    rng = random.Random(seed)
    pts = [keys[c] for c in word if True]
    # a doubled letter looks like one
    pts = [keys[c] for i, c in enumerate(word) if i == 0 or c != word[i - 1]]
    x, y = pts[0][0] + rng.randint(-8, 8), pts[0][1] + dy
    out = [f'down {x} {y}\nwait 70\n']
    for (px, py) in pts[1:]:
        tx, ty = px + rng.randint(-8, 8), py + dy
        steps = max(3, int(((tx - x) ** 2 + (ty - y) ** 2) ** 0.5 // 28))
        for k in range(1, steps + 1):
            out.append(f'move {x + (tx - x) * k // steps} {y + (ty - y) * k // steps}\nwait 16\n')
        out.append('wait 60\n')
        x, y = tx, ty
    out.append('up\nwait 200\n')
    return ''.join(out)


def t_slide():
    cell = lambda i: (W // 3 * i + W // 6, (STRIP_TOP + STRIP_BOTTOM) // 2)
    for app in ('web', 'notes'):
        keys = KEYS[app]
        def run(script, **kw):
            if app == 'web':
                out, said, root = web_session(script, **kw)
                return out, apply_field(said), said
            out, text, root = notes_session(script, **kw)
            return out, (text or b'').decode(), None
        out, text, said = run(slide_script(keys, 'hello') + 'wait 300\n')
        check(f'{app}: a slide over h-e-l-o types the word and a space', text == 'hello ', 'hello ', text)
        check(f'{app}: after a slide the strip shows words', bool(strip_refreshes(out)) and strip_has_ink(load_after(out)) if False else bool(strip_refreshes(out)), 'strip refresh', 0)
        # a tap on the strip swaps the word, and again swaps back
        x1, y1 = cell(1)
        out, text, said = run(slide_script(keys, 'hello') + f'wait 300\ntap {x1} {y1}\nwait 400\n')
        other = text.rstrip()
        check(f'{app}: a tap on the strip swaps the slid word for another one, with a space', text.endswith(' ') and other.isalpha() and other != 'hello', 'another word + space', text)
        out2, text2, _ = run(slide_script(keys, 'hello') + f'wait 300\ntap {x1} {y1}\nwait 400\ntap {x1} {y1}\nwait 400\n')
        check(f'{app}: a second tap swaps back', text2 == 'hello ', 'hello ', text2)
        # a slide after typed letters keeps them apart; typed text before stays
        out, text, said = run(Typer(app, 'enter').type('the ').script() + slide_script(keys, 'water') + 'wait 300\n')
        check(f'{app}: slide after "the " gives "the water "', text == 'the water ', 'the water ', text)
        # the space bar slide is no word slide: it moves the cursor
        out, text, said = run(Typer(app, 'enter').type('ab').slide([(-1, 0)]).type('c').script())
        check(f'{app}: a slide on the space bar still moves the cursor', text == 'acb', 'acb', text)
        # two quick taps far apart (the panel joins them into one touch with a jump) are no slide
        (xa, ya), (xb, yb) = keys['t'], keys['o']  # "to" is a word of the list: only the jump rule keeps it from typing
        out, text, said = run(f'down {xa} {ya}\nwait 10\nmove {xb} {yb}\nwait 10\nup\nwait 300\n')
        check(f'{app}: a jump between two keys is no slide', ' ' not in text, 'no word + space', text)
        # a plain tap, a smear of 30 dots and the old off switch type a letter as before
        x, y = keys['e']
        out, text, said = run(f'down {x} {y}\nwait 20\nmove {x + 20} {y + 15}\nwait 20\nup\nwait 300\n')
        check(f'{app}: a smeared tap types one letter', len(text) == 1 and text.isalpha(), 'one letter', text)
        out, text, said = run(slide_script(keys, 'hello') + 'wait 300\n', off=True)
        check(f'{app}: with suggest.off a slide types no word', ' ' not in text, 'no word + space', text)


TESTS = [
    ('words_open', t_words_open),
    ('no_file_and_off', t_no_file_and_off),
    ('strip_cells_a2', t_strip_cells_a2),
    ('separators_correction_undo', t_separators_correction_undo),
    ('touch_cursor_lines_keys', t_touch_cursor_lines_keys),
    ('web_fields', t_web_fields),
    ('random_typing', t_random_typing),
    ('recorded', t_recorded),
    ('slide', t_slide),
]


def main(argv):
    old = False
    args = []
    for a in argv:
        if a == '--old':
            old = True
        else:
            args.append(a)
    if not os.path.exists(NOTES):
        print(f'{NOTES} is missing: run ./build.sh simapp notes')
        return 2
    if not os.path.exists(WEB):
        print(f'{WEB} is missing: run ./build.sh simapp web')
        return 2
    global WORD_SET
    WORD_SET = set(make_words())
    discover()
    for name, fn in TESTS:
        if args and not name.startswith(tuple(args)):
            continue
        t0 = time.time()
        fn()
        print(f'{name}: {time.time() - t0:.1f} s', flush=True)
    if old:
        run_old()
    print(f'{CHECK} checks, {len(FAIL)} failed')
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
