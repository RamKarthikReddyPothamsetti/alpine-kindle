"""The keeper alone, without Ink and without the app: what it promises to whoever speaks to it (../shells.h).
   python3 test_shells.py FOLDER_WITH_THE_PROGRAMS      ends with "N checks, M failed" """
import os, signal, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import Keeper
BIN = os.path.abspath(sys.argv[1]); checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)
def alive(p):
    try: os.kill(p, 0); return subprocess.run(['ps', '-o', 'stat=', '-p', str(p)], capture_output=True, text=True).stdout.strip()[:1] not in ('Z', '')
    except OSError: return False
def soon(good, seconds=8):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.05)
    return good()
def read(path):
    try: return open(path).read()
    except OSError: return ''
def fds(p): return len(subprocess.run(['lsof', '-nP', '-a', '-p', str(p), '-d', '0-255'], capture_output=True, text=True).stdout.splitlines())

k = Keeper(BIN); ok(k.code == 0 and len(k.pids()) == 1, 'it answers as soon as it listens, and stays in the background'); pid = k.pids()[0]
ok(os.stat(k.path).st_mode & 0o077 == 0, 'nobody else may speak to it'); ok(os.getsid(pid) != os.getsid(0), 'it does not belong to who started it')
k.join(); ok(k.until(lambda s: s == []), 'at first there is nothing'); k.say(k.NEW); ok(k.until(lambda s: len(s) == 1 and '#' in s[0]['text']), 'a shell'); one = k.shells()[0]['id']; idle = fds(pid)
k.say(k.TEXT, one, text='cd h* 2>/dev/null; mkdir -p garden; cd garden; echo $$ > ../pid; umask > ../umask\n'); ok(k.until(lambda s: s[0]['name'] == 'garden'), 'its folder is its name: %r' % k.shells()[0]['name']); ok(read(k.home + '/umask').strip() == '0022', 'the usual rights for new files: ' + read(k.home + '/umask'))
k.say(k.TEXT, one, text='sleep 30\n'); ok(k.until(lambda s: s[0]['name'] == 'sleep' and s[0]['runs']), 'then the program'); k.say(k.NAME, one, text='Tea'); ok(k.until(lambda s: s[0]['name'] == 'Tea'), 'or what he calls it'); k.say(k.KEY, one, text='Ctrl+c'); ok(k.until(lambda s: not s[0]['runs']), 'Ctrl+C')

# somebody else takes over, and the one before is forgotten
old = k.s; k.join(38); ok(k.until(lambda s: len(s) == 1 and s[0]['rows'] == 38 and s[0]['name'] == 'Tea'), 'a second app finds all of it, in its own size'); old.settimeout(5)
try: gone = old.recv(4096); gone = old.recv(4096) if gone else gone
except OSError: gone = b''
ok(gone == b'', 'the first one hears that it is over'); old.close()

# the page is turned: the program hears its new size, and the lines are broken anew
k.say(k.TEXT, one, text='clear; echo %s\n' % ('long ' * 19)); ok(k.until(lambda s: s[0]['text'].count('long') == 38), 'a long line'); k.say(k.ROWS, value=27, more=109); k.say(k.TEXT, one, text='stty size > ../size\n'); ok(soon(lambda: read(k.home + '/size') == '27 109\n') and k.until(lambda s: s[0]['cols'] == 109 and ('long ' * 19).strip() in s[0]['text']), 'turned: 27 rows of 109, and the long line in one: %r %r' % (read(k.home + '/size'), k.shells()[0]['text'])); k.say(k.ROWS, value=38, more=80); ok(k.until(lambda s: s[0]['cols'] == 80), 'and back')

# much text while nobody looks: it goes on, and says nothing
k.say(k.TEXT, one, text='clear; i=0; while [ $i -lt 30000 ]; do echo row $i; i=$((i+1)); done; echo ready > ../ready\n'); ok(soon(lambda: 'ready' in read(k.home + '/ready'), 60), 'a program does not wait for the app'); ok(k.until(lambda s: 'row 29999' in s[0]['text']), 'and the end is there'); s = k.shells()[0]
ok(s['hist'] - s['first'] == 2000 and s['line'](s['first']) .startswith('row ') and int(s['line'](s['first'] + 1)[4:]) == int(s['line'](s['first'])[4:]) + 1, '2,000 lines before the screen')

k.until(lambda s: False, 1); k.say(k.TEXT, one, text='for i in 1 2 3 4 5 6; do echo $i; sleep .1; done\n'); k.s.settimeout(1.5); heard = 0
try:
    while True: k.hear(); heard += 1
except TimeoutError: pass
ok(heard == 1, 'it says once that there is something new, and then waits until the app has looked: %d' % heard); k.say(k.LOOKED)

# half a megabyte pasted, into a program that reads slowly
f = tempfile.TemporaryFile(); text = ''.join('pasted line %d\n' % i for i in range(30000)); f.write((text + 'x\x1b[201~\x07y\n').encode()); f.flush()
k.say(k.TEXT, one, text='sleep .5; cat > ../paste\n'); time.sleep(.2); k.say(k.PASTE, one, fd=f.fileno()); f.close(); k.say(k.KEY, one, text='Ctrl+d'); whole = lambda: read(k.home + '/paste') == text + 'x[201~y\n'
ok(soon(lambda: (k.until(lambda s: False, .1), whole())[1], 40), 'all of a long paste arrives, without what could be a command: %d of %d' % (len(read(k.home + '/paste')), len(text)))

# many: open, close, what does not want to end
for i in range(8): k.say(k.NEW)
ok(k.until(lambda s: len(s) == 6), 'six at most'); two = k.shells()[1]['id']; k.say(k.TEXT, two, text="sh -c 'trap \"\" HUP TERM; echo $$ > ../stubborn; echo $$ > %s/stubborn; while :; do sleep .2; done'\n" % k.home); ok(soon(lambda: read(k.home + '/stubborn').strip()), 'one that hears nothing'); p = int(read(k.home + '/stubborn'))
k.say(k.CLOSE, two); ok(k.until(lambda s: len(s) == 5 and two not in [x['id'] for x in s]), 'closed'); ok(len({x['id'] for x in k.shells()}) == 5 and k.shells()[0]['id'] == one, 'the others stay, in their order')
ok(soon(lambda: not alive(p)), 'and that one ends, too')
for x in k.shells()[1:]: k.say(k.CLOSE, x['id'])
ok(k.until(lambda s: len(s) == 1), 'one is left'); ok(soon(lambda: fds(pid) == idle), 'nothing stays open: %d files, %d at the start' % (fds(pid), idle)); below = lambda: [l.split() for l in subprocess.run(['ps', '-axo', 'pid=,ppid=,stat='], capture_output=True, text=True).stdout.splitlines() if l.split()[1] == str(pid)]; ok(soon(lambda: len(below()) == 1), 'nor any program: %s' % below())
k.s.sendall(b'\x24\0\x63\0' + bytes(32)); k.say(k.KEY, one, text='Hyper+q'); k.say(k.TEXT, 999, text='rm'); k.say(k.ROWS, value=4000, more=80); k.say(k.ROWS, value=30, more=4000); k.say(k.WHEEL, one, value=99999); k.say(k.TEXT, one, text='echo $((40+2))\n'); ok(k.until(lambda s: '\n42' in s[0]['text'] and s[0]['rows'] == 38), 'nonsense does nothing')
t = subprocess.run(['ps', '-o', 'time=', '-p', str(pid)], capture_output=True, text=True).stdout; time.sleep(1.5); ok(t == subprocess.run(['ps', '-o', 'time=', '-p', str(pid)], capture_output=True, text=True).stdout, 'at rest it does nothing')
shell = int(read(k.home + '/pid')); k.s.sendall(b'\x01\0\x01\0'); ok(soon(lambda: alive(pid) and alive(shell)), 'an app that talks nonsense is let go, and the shells live'); k.join(); ok(k.until(lambda s: len(s) == 1), 'the next one is welcome')
k.say(k.TEXT, one, text='exit\n'); ok(soon(lambda: not alive(pid)), 'with the last shell it ends'); ok(not os.path.exists(k.path), 'and takes its door along')
e = k.end(); ok('ERROR' not in e and 'runtime' not in e, e[-1500:])
print('%d checks, %d failed' % (checks, failed)); sys.exit(failed > 0)
