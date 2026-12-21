#!/usr/bin/env python3
"""Self-tests for apps/SPEC-session.md: the Terminal as front and session, on the Mac stand-in (sim/fake.c explains SIM_LOG and
SIM_SHELL). Uses out/sim-term (KEY_H as built) and, for memory and time, a build without sanitizers in its own temporary folder.
Every case has its own folder and its own session; at the end none of their processes is left.
    selftest_session.py [names]     prints failures, the measurements, then "N checks, M failed" """
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

APPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APPS)
TERM = os.path.join(APPS, 'out', 'sim-term')
BASE = tempfile.mkdtemp(prefix='ses-')
FAST = os.path.join(BASE, 'fast')  # without sanitizers
results, cases, notes = [], [], []

HOME = 'swipe 500 1430 500 1000 100'
WAYS = {'swipe': (HOME, 13), 'back': ('tap 68 95', 0), 'power': ('power', 0)}
PANEL = 'swipe 900 20 900 320 300'


def now():
    return time.clock_gettime(time.CLOCK_MONOTONIC) * 1000


def alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(r) and not r.startswith('Z')


def until(test, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.02)
    return bool(test())


class Case:
    """One folder with its session. plain=True: no session can be set up, so the stand-in is today's Terminal."""
    def __init__(self, name, plain=False, shell=None, prog=TERM, run=None):
        self.name, self.prog = name, prog
        self.dir = tempfile.mkdtemp(prefix='c', dir=BASE)
        self.run_dir = run or os.path.join(self.dir, 'r')
        self.log = os.path.join(self.dir, 'log')
        keep = {k: v for k, v in os.environ.items() if not k.startswith(('INK_', 'SIM_')) and k != 'ENV'}
        self.env = dict(keep, INK_SHELL_DIR=os.path.join(ROOT, 'desk', 'out'), SIM_PTY='1', SIM_LOG=self.log, ASAN_OPTIONS='quarantine_size_mb=1',
                        INK_SESSION_DIR='/nowhere/x' if plain else self.run_dir)
        if shell is not None:
            with open(self.f('rc'), 'w') as f:
                f.write(shell.replace('@', self.dir + '/'))
            self.env.update(SIM_SHELL='/bin/dash', ENV=self.f('rc'))
        cases.append(self)

    def f(self, n):
        return os.path.join(self.dir, n)

    def check(self, what, ok, got=''):
        results.append(ok := bool(ok))
        if not ok:
            print(f'FAIL {self.name}: {what}: {str(got)[:300]}  ({self.dir})', flush=True)
        return ok

    def start(self, *script):
        p = subprocess.Popen([self.prog], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env, cwd=self.dir, text=True, errors='replace')
        p.stdin.write('\n'.join(script) + '\n')
        p.stdin.close()
        p.stdin = None
        return p

    def finish(self, p, timeout=40):
        out, err = p.communicate(timeout=timeout)
        bad = [l for l in err.splitlines() if 'Sanitizer' in l or 'runtime error' in l or 'closed device' in l or 'cannot read' in l]
        if bad:
            self.check('no fault on stderr', False, bad[:2])
        return p.returncode, out.splitlines()

    def go(self, *script):
        return self.finish(self.start(*script))

    def pid(self):
        try:
            return int(open(os.path.join(self.run_dir, 'term.lock')).read())
        except (OSError, ValueError):
            return 0

    def sock(self):
        return os.path.exists(os.path.join(self.run_dir, 'term.sock'))

    def hidden(self):
        return self.sock() and alive(self.pid())

    def gone(self, what):
        pid = self.pid()
        self.check(f'{what}: the session has ended, its socket too', until(lambda: not alive(pid) and not self.sock(), 2), (alive(pid), self.sock()))

    def lines(self):
        return [l.split(' ', 2) for l in open(self.log, errors='replace').read().splitlines()]

    def page(self, n, top=40):
        """The dump's rows from top on (the bar shows the time, so it may differ)."""
        try:
            return open(self.f(n), 'rb').read()[-(1448 - top) * 1072:]
        except OSError:
            return None

    def quiet(self):
        """Nothing was drawn, lit, read or written by a session while its devices were closed."""
        shut = {}
        for pid, _, what in self.lines() if os.path.exists(self.log) else []:
            if what.startswith('FAULT'):
                return what
            if what.startswith('open screen'):
                shut[pid] = False
            elif what.startswith('close screen'):
                shut[pid] = True
            elif shut.get(pid) and not what.startswith(('close', 'exit', 'pty')): # pty: the answer to a program's question
                return what
        return ''

    def end(self):
        pid = self.pid()
        if pid and alive(pid):
            os.kill(pid, signal.SIGCONT)
            os.kill(pid, signal.SIGKILL)


def ptys(lines):
    return [l[4:] for l in lines if l.startswith('pty ')]


def find_keys():
    c = Case('keys', plain=True)
    _, out = c.go('wait 1000', 'keys', 'wait 100')
    k = {}
    for l in out:
        m = re.match(r'key (.+) (\d+) (\d+) (\d+) (\d+)$', l)
        if m:
            k[m[1]] = f'{(int(m[2]) + int(m[4])) // 2} {(int(m[3]) + int(m[5])) // 2}'
    c.check('the keys are found', all(x in k for x in ('a', 'c', 'del', 'ctrl', 'shift', 'enter', '\u2191')), sorted(k))
    return k


# ---- what he sees, with a scripted shell ----------------------------------------------------------------------------

def t_ways(k):
    """Every state, left by every way, comes back dot for dot, and works on as the Terminal that was never left."""
    text = [f'out line {i} of some text' for i in range(8)]
    states = {
        'normal': (text, ['tap ' + k['a']]),
        'alternate': (text + ['out \x1b[?1049h\x1b[2J\x1b[5;9Hfull \x1b[7mscreen\x1b[0m'], ['tap ' + k['a'], 'out \x1b[?1049l']),
        'cursor-mode': (text + ['out \x1b[?1h'], ['tap ' + k['\u2191']]),
        'scrolled': (text * 10 + ['wait 1000', 'swipe 500 300 500 600 300'], ['out one more']),
        'keys-closed': (text + ['tap 500 400'], ['tap 500 1300', 'wait 1000', 'tap ' + k['a']]),
        'ctrl-armed': (text + ['tap ' + k['ctrl']], ['tap ' + k['c']]),
        'shift': (text + ['tap ' + k['shift']], ['tap ' + k['a']]),
    }
    jobs = []
    for s, (pre, post) in states.items():
        ref = Case(f'{s}, never left', plain=True)
        _, out = ref.go(*pre, 'wait 4000', 'keys', *post, 'wait 4000', 'dump end', 'wait 10')
        want = ptys(out[out.index('keys end'):]), ref.page('end')
        jobs += [(s, way, pre, post, want) for way in WAYS]

    def one(job):
        s, way, pre, post, want = job
        c = Case(f'{s}, left by {way}')
        line, code = WAYS[way]
        rc, _ = c.go(*pre, 'wait 4000', 'dump a', line, 'wait 100')
        c.check('exit code', rc == code, (rc, code))
        c.check('the session is alive and hidden', c.hidden())
        _, out = c.go('wait 2000', 'dump b', 'wait 10', *post, 'wait 4000', 'dump end', 'wait 10')
        c.check('the same page again', c.page('a') and c.page('a') == c.page('b'))
        c.check('what it types then', ptys(out) == want[0], (ptys(out), want[0]))
        c.check('the page after that', c.page('end') == want[1])
        fl = [l for l in out if 'wf=GC16 full=1' in l]
        c.check('one flash, of the whole page', fl[:1] == ['refresh top=40 bottom=1447 left=0 right=1071 wf=GC16 full=1 wait=0'] and len(fl) == 1, fl)
        c.check('the script\'s end ends the session', not alive(c.pid()))
    pool(one, jobs)
    c = Case('left by a tap in the top rows')
    rc, _ = c.go('wait 2000', 'dump a', 'tap 60 20', 'wait 500', 'dump b')
    c.check('a tap in the top rows is no Go Home (no bar): still shown, same page, exit 0',
            rc == 0 and c.page('a') and c.page('a') == c.page('b'), (rc, c.page('a') == c.page('b')))


def t_hidden_output(k):
    """Output while hidden ends in the same page as output while shown."""
    many = [f'out {i} ' + 'x' * (i % 70) for i in range(3000)]
    sets = {'a little': ['out hidden one', 'out hidden two'], 'a lot': many, 'alternate on': ['out \x1b[?1049h\x1b[3;3Hprogram'], 'cut sequence': ['out \x1b[1mbold', 'out \x1b[0m\x1b[4;'],
            'scrolled back': many[:50]}

    def one(n):
        pre = ['out before'] + (many[:100] + ['wait 1000', 'swipe 500 300 500 600 300'] if n == 'scrolled back' else [])
        ref, c = Case(f'output, {n}, never left', plain=True), Case(f'output, {n}')
        ref.go(*pre, 'wait 3000', *sets[n], 'wait 5000', 'dump b', 'wait 10')
        c.go(*pre, 'wait 3000', HOME, 'wait 50', *sets[n], 'wait 100')
        c.go('wait 5000', 'dump b', 'wait 10')
        c.check('the same page', c.page('b') and c.page('b') == ref.page('b'))
    pool(one, sets)


def t_moments(k):
    """Leaving in the middle of something."""
    base = ['out text', 'wait 4000', 'dump a', 'wait 10']
    moments = {
        'a finger on a key': ['down ' + k['a'], 'wait 50', 'power', 'wait 50', 'up'],
        'del held': ['down ' + k['del'], 'wait 700', 'power', 'wait 50', 'up'],
        'panel open': [PANEL, 'wait 1000', 'power'],
        'panel open, Sure?': [PANEL, 'wait 1000', 'tap 600 430', 'wait 500', 'power'],
        'unfinished refresh': ['tap ' + k['a'], 'power'],
        'a drag': ['down 500 300', 'move 500 500', 'power', 'up'],
        'home finger still down': ['down 500 1430', 'move 500 1200', 'wait 50', 'move 500 900', 'up'],
    }

    def one(n):
        c = Case(f'leaving with {n}')
        rc, _ = c.go(*base, *moments[n], 'wait 100')
        c.check('exit code', rc == (13 if n.startswith('home') else 0), rc)
        _, out = c.go('wait 3000', 'dump b', 'keys', 'tap ' + k['a'], 'wait 1000')
        c.check('the page without anything pressed or open', c.page('a') and c.page('a') == c.page('b'))
        c.check('nothing typed by itself, then one key', ptys(out) == ['61'], ptys(out))
    pool(one, moments)

    c = Case('another app was touched meanwhile')
    c.go('wait 1000', 'tap 300 300', 'wait 1000', 'tap 300 300', 'wait 1000', HOME, 'wait 1000', 'tap 700 600', 'wait 100')
    _, out = c.go('wait 1000', 'tap 700 600', 'wait 1000', 'keys', 'wait 100')
    c.check('a tap where that app\'s last finger was closes the keys', not [l for l in out if l.startswith('key ')], out[-3:])
    c = Case('an hour hidden')
    c.go('wait 1000', 'dump a', HOME, 'wait 3600000')
    _, out = c.go('wait 30000', 'dump b', 'wait 600000')
    c.check('it does not fall asleep at once', 'sleep' not in out, out[-5:])
    c.check('no bar: after an hour hidden the page is the same', c.page('a') and c.page('a') == c.page('b'))


def t_ends(k):
    """Real ends, with codes 11 and 12; the next start is fresh."""
    def one(job):
        n, x, code = job
        c = Case(n)
        rc, _ = c.go('out old text', 'wait 1000', PANEL, 'wait 1000', f'tap {x} 430', 'wait 500', f'tap {x} 430', 'wait 100')
        c.check('exit code', rc == code, rc)
        c.gone(n)
        fresh(c)
    pool(one, [('Restart', 600, 11), ('Power off', 850, 12)])


def fresh(c):
    """The next start of c shows a new Terminal."""
    ref = Case(c.name + ', reference', plain=True)
    if 'SIM_SHELL' in c.env:
        ref.env.pop('SIM_SHELL', 0), c.env.pop('SIM_SHELL')
    ref.go('wait 3000', 'dump n', 'wait 10')
    c.go('wait 3000', 'dump n', 'wait 10')
    c.check('the next start is fresh', c.page('n') and c.page('n') == ref.page('n'))


# ---- sockets, files and killed processes -----------------------------------------------------------------------------

def t_setup(k):
    def stale():
        c = Case('session killed while hidden')
        c.go('out old', 'wait 1000', HOME, 'wait 10')
        os.kill(c.pid(), signal.SIGKILL)
        until(lambda: not alive(c.pid()))
        c.check('the stale socket is there', c.sock())
        fresh(c)

    def nosocket():
        c = Case('a plain file where the socket goes')
        os.makedirs(c.run_dir, 0o755)
        open(os.path.join(c.run_dir, 'term.sock'), 'w').close()
        rc, _ = c.go('wait 1000', HOME)
        c.check('replaced', rc == 13 and c.hidden(), rc)
        c.check('the folder is closed to others', os.stat(c.run_dir).st_mode & 0o777 == 0o700)

    def hung():
        c = Case('a session that hangs')
        c.go('out old', 'wait 1000', HOME, 'wait 10')
        pid = c.pid()
        os.kill(pid, signal.SIGSTOP)
        fresh(c)
        c.check('the old one is gone', until(lambda: not alive(pid)))

    def unwritable():
        c = Case('/run not writable')
        ro = c.f('ro')
        os.mkdir(ro, 0o500)
        for d in (os.path.join(ro, 'r'), os.path.join(ro, 'x' * 120)):
            c.env['INK_SESSION_DIR'] = d
            p = c.start('wait 1000', HOME)
            out, err = p.communicate(timeout=30)
            c.check('as today: one message, code 13', p.returncode == 13 and err.count('no session') == 1, (p.returncode, err[-200:]))
        c.check('one process did it all', len({pid for pid, _, _ in c.lines()}) == 2)
        os.chmod(ro, 0o700)
    pool(lambda f: f(), [stale, nosocket, hung, unwritable])


def shown(c, p):
    return until(lambda: os.path.exists(c.log) and any(w.startswith('refresh top=40') for _, _, w in c.lines()))


def t_killed(k):
    def front(sig):
        c = Case(f'front killed by {sig.name}', shell='echo $$ > @pid\n')
        p = c.start('wait 600', 'down ' + k['a'], 'wait 60000')
        shown(c, p), until(lambda: os.path.exists(c.f('pid')))
        time.sleep(0.8)
        t0 = now()
        os.kill(p.pid, sig)
        p.wait()
        c.check('it lets go of the screen', until(lambda: [1 for _, _, w in c.lines() if w == 'close power'], 2))
        took = max([float(t) for _, t, w in c.lines() if w.startswith('close')] or [1e18]) - t0
        c.check('within a second', took < 1000, took)
        c.check('session and shell live', c.hidden() and alive(int(open(c.f('pid')).read())))
        rc, out = c.go('wait 300', 'tap ' + k['a'], 'wait 300', HOME, 'wait 100')
        c.check('it comes back, with no finger down', rc == 13 and ptys(out) == ['61'], (rc, ptys(out)))

    def at_once():
        c = Case('front killed, new start at once', shell='')
        p = c.start('wait 60000')
        shown(c, p)
        os.kill(p.pid, signal.SIGKILL)
        p.wait()
        rc, _ = c.go('wait 300', HOME, 'wait 100')
        c.check('the same session', rc == 13 and len([1 for _, _, w in c.lines() if w == 'open screen']) == 2 and len({a for a, _, w in c.lines() if w == 'open screen'}) == 1, rc)

    def session(both):
        c = Case('front and session killed' if both else 'session killed while shown', shell='echo $$ > @pid\n')
        p = c.start('wait 60000')
        shown(c, p), until(lambda: os.path.exists(c.f('pid')))
        if both:
            os.kill(p.pid, signal.SIGKILL)
        os.kill(c.pid(), signal.SIGKILL)
        t0 = now()
        rc, _ = c.finish(p)
        c.check('the front ends', rc == (-9 if both else 0) and now() - t0 < 1000, (rc, now() - t0))
        c.check('the shell ends', until(lambda: not alive(int(open(c.f('pid')).read()))))
        fresh(c)

    def second():
        c = Case('second start while one shows', shell='')
        p = c.start('wait 2000', 'dump a', 'wait 10', HOME, 'wait 100')
        shown(c, p)
        n, t0 = len(c.lines()), now()
        rc, out = c.go('wait 10')
        c.check('ends at once with 0', rc == 0 and out == ['exit 0'] and now() - t0 < 500, (rc, out, now() - t0))
        c.check('and changes nothing', [w for _, _, w in c.lines()[n:]] == ['exit 0'], c.lines()[n:])
        c.check('the first goes on', c.finish(p)[0] == 13 and c.hidden())
    pool(lambda f: f(), [lambda: front(signal.SIGKILL), lambda: front(signal.SIGTERM), at_once, lambda: session(0), lambda: session(1), second])


# ---- a real shell -----------------------------------------------------------------------------------------------------

def t_shell(k):
    def same_start():
        look = 'env | grep -v "^INK_SESSION_DIR\\|^SIM_LOG\\|^ENV=\\|^_=\\|^PWD" | sort > @env; { pwd; echo "$0 $-"; umask; ulimit -a; stty -a; trap; ls /dev/fd; } > @rest\n'
        a, b = Case('start of the shell, today', plain=True, shell=look), Case('start of the shell', shell=look)
        for c in (a, b):
            c.go('wait 1500')
        for n in ('env', 'rest'):
            x, y = (open(c.f(n)).read().replace(c.dir, '@') for c in (a, b))
            b.check(f'{n} as today', len(x) > 50 and x == y, (x, y))
        b.check('it has no file of ours', open(b.f('rest')).read().split('\n')[-5:-1][-4:][0] in ('0', '1'), open(b.f('rest')).read()[-40:])

    def size():
        ask = 'sleep 1; stty size > @size; stty raw -echo; printf "\\033[6n"; dd bs=1 count=6 of=@pos 2>/dev/null; stty sane; echo ok > @done\n'
        a, b = Case('size asked while shown', plain=True, shell=ask), Case('size asked while hidden', shell=ask)
        a.go('wait 2500')
        b.go('wait 400', HOME, 'wait 100')
        b.check('answered', until(lambda: os.path.exists(b.f('done'))))
        for n in ('size', 'pos'):
            b.check(f'{n}: the same answer', open(a.f(n), 'rb').read() == open(b.f(n), 'rb').read() != b'')

    def megabytes():
        lots = 'sleep 1; head -c 4000000 /dev/zero | tr "\\0" "x"; echo; i=0; while [ $i -lt 99 ]; do echo line $i; i=$((i+1)); done; echo ok > @done; sleep 100\n'
        a, b = Case('megabytes while shown', plain=True, shell=lots), Case('megabytes while hidden', shell=lots)
        p = a.start('wait 400', 'wait 12000', 'dump b', 'wait 10')
        b.go('wait 400', HOME, 'wait 100')
        b.check('the program gets to its end while hidden', until(lambda: os.path.exists(b.f('done')), 15))
        b.go('wait 3000', 'dump b', HOME, 'wait 10')
        a.finish(p)
        b.check('the same page', b.page('b') and b.page('b') == a.page('b'))

    def endless():
        c = Case('endless yes', shell='yes > /dev/null & kill -9 $!; echo $$ > @pid; (i=0; while sleep 0.1; do i=$((i+1)); echo $i > @beat; done) & yes\n')
        c.go('wait 700', HOME, 'wait 100')
        sh = int(open(c.f('pid')).read())
        cpu = lambda: subprocess.run(['sh', '-c', f'ps -o time= -p $(pgrep -P {sh} yes)'], capture_output=True, text=True).stdout.strip()
        x = cpu()
        time.sleep(2)
        c.check('it runs on while hidden', cpu() > x, (x, cpu()))
        t0 = now()
        rc, _ = c.go('wait 700', 'power', 'wait 10')
        first = [float(t) for _, t, w in c.lines() if w.startswith('refresh') and float(t) > t0][0] - t0
        c.check('it shows soon', rc == 0 and first < 1000, (rc, first))
        os.kill(c.pid(), signal.SIGKILL)
        c.check('no yes is left', until(lambda: not alive(sh) and not cpu()))

    def ends_hidden():
        c = Case('shell ends while hidden', shell='echo old; sleep 1; exit\n')
        c.go('wait 400', HOME, 'wait 10')
        c.check('alive before', c.hidden())
        time.sleep(1)
        c.gone('after the shell')
        fresh(c)

    def ends_shown():
        for way in ('swipe', 'back'):
            c = Case(f'shell ends while shown, left by {way}', shell='exit\n')
            rc, _ = c.go('wait 800', WAYS[way][0], 'wait 10')
            c.check('exit code', rc == WAYS[way][1], rc)
            c.gone('left after the shell\'s end')
        fresh(c)

    def again():
        c = Case('a new shell after the end', shell='[ -f @once ] || { : > @once; exit; }\necho $$ > @pid\n')
        rc, _ = c.go('wait 800', 'tap ' + k['enter'], 'wait 800', HOME, 'wait 10')
        c.check('the new shell lives on', rc == 13 and c.hidden() and alive(int(open(c.f('pid')).read())))
    pool(lambda f: f(), [same_start, size, megabytes, endless, ends_hidden, ends_shown, again])


# ---- memory and time, without sanitizers ---------------------------------------------------------------------------------

def rss(pid):
    return int(subprocess.run(['ps', '-o', 'rss=', '-p', str(pid)], capture_output=True, text=True).stdout)


def fds(pid):
    return subprocess.run(['lsof', '-n', '-P', '-a', '-p', str(pid), '-d', '0-255'], capture_output=True, text=True).stdout.count('\n') - 1


def t_measure(k):
    c = Case('200 times', prog=FAST)
    c.go(*[f'out {i} ' + 'y' * 60 for i in range(2500)], 'wait 3000', HOME, 'wait 10')
    pid, seen = c.pid(), []
    for i in range(200):
        rc, _ = c.go('wait 300', list(WAYS.values())[i % len(WAYS)][0], 'wait 10')
        if rc not in (0, 13) or c.pid() != pid:
            c.check('every round', False, (i, rc))
            break
        if i in (19, 109, 199):
            seen.append((rss(pid), fds(pid)))
    # The Mac may keep two freed screen pictures (1.6 MB each) once: the page, and the page under the peeking bar; a leak grows in both halves.
    grow = [b[0] - a[0] for a, b in zip(seen, seen[1:])]
    c.check('no more memory, no more files', len(seen) == 3 and min(grow) < 150 and max(grow) < 3400 and seen[2][1] == seen[0][1], seen)
    c.check('no child is left', not subprocess.run(['pgrep', '-P', str(pid)], capture_output=True, text=True).stdout)
    notes.append(f'hidden session with 2000 kept lines: {seen[-1][0]} KB resident on the Mac, {seen[-1][1]} files open')
    c = Case('new session', prog=FAST)
    c.go('wait 3000', HOME, 'wait 10')
    notes.append(f'hidden session, new: {rss(c.pid())} KB')

    def first(kind):
        x = Case('time', plain=kind == 'plain', prog=FAST)
        if kind == 'return':
            x.go('wait 500', HOME, 'wait 10')
        n = len(x.lines()) if os.path.exists(x.log) else 0
        t0 = now()
        x.go('wait 300')
        return next(float(a) for _, a, w in x.lines()[n:] if w.startswith('refresh')) - t0
    kinds = ('plain', 'new', 'return')
    rounds = [[first(n) for n in kinds] for _ in range(25)]  # in turn, so that other work on the Mac hits all three alike
    t = dict(zip(kinds, (statistics.median(x) for x in zip(*rounds))))
    notes.append('start to first refresh, median (best) of 25: ' + ', '.join(f'{n} {t[n]:.1f} ({min(x):.1f}) ms' for n, x in zip(kinds, zip(*rounds))))
    c.check('no more than 100 ms slower', max(t['new'], t['return']) - t['plain'] < 100, t)


def pool(f, jobs):
    with ThreadPoolExecutor(8) as ex:
        for r in [ex.submit(f, j) for j in jobs]:
            r.result()


def build_fast():
    up = os.path.join(ROOT, 'third_party', 'inkwell-1.2.0')
    return subprocess.run(['cc', '-std=gnu11', '-O2', '-Wno-unused-function', f'-DINK_SIM_FONT_DIR="{up}/fonts"', '-Isim/shim', '-I.', '-I../desk',
                           '-Ibuild/src/ui', '-Ibuild/third_party/stb', '-o', FAST, 'sim/sim-term.c', '-lm'], cwd=APPS).returncode


def main():
    tests = [f for n, f in globals().items() if n.startswith('t_')]
    want = [f for f in tests if not sys.argv[1:] or f.__name__[2:] in sys.argv[1:]]
    try:
        if build_fast():
            return 2
        k = find_keys()
        for f in want:
            if f is not t_measure:
                f(k)
        if t_measure in want:
            t_measure(k) # alone, so that the times mean something
        for c in cases:
            c.check('silent while hidden', not c.quiet(), c.quiet())
    finally:
        for c in cases:
            c.end()
        time.sleep(0.3)
        left = subprocess.run(['pgrep', '-f', BASE], capture_output=True, text=True).stdout.split()
        results.append(not left)
        if left:
            print('FAIL processes left:', left)
        if all(results):
            shutil.rmtree(BASE, ignore_errors=True)
    print('\n'.join(notes))
    print(f'{len(results)} checks, {results.count(False)} failed (self-written)')
    return 1 if False in results else 0


if __name__ == '__main__':
    sys.exit(main())
