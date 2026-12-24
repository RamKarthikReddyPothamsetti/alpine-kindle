"""Ink stays alive whatever the Kindle's own half of Web does. python3 test_near.py BIN: Ink, Web and the small programs of core/build.sh. In place of front.c stands a program that hangs, floods, dies in
the middle of a message, talks nonsense, or is not there at all. Then what he sees while a page is on its way, and when the computer comes back in the middle of that.
python3 test_near.py BIN NAME ...: only these (of FRONTS, `none`, `way`, `back`, `mute`)."""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE + '/../../apps/web/test']
import rig
FRONTS = {
    'proper': 'say(16, PAGE); [s.recv(4096) for _ in iter(int, 1)]',
    'hangs': 'say(16, PAGE); time.sleep(1000)',
    'floods': 'say(16, PAGE); d = rec(22, b"\\0" + b"x" * 300 + b"\\0") * 200\nwhile True: s.sendall(d)',
    'half': 's.recv(4096); say(16, PAGE); s.sendall(rec(17, b"y" * 5000)[:3000])',
    'nonsense': 's.recv(4096); s.sendall(b"\\xff" * 4000); time.sleep(1000)',
    'large': 'say(16, PAGE); d = rec(17, bytes(120000))\nwhile True: s.sendall(d); time.sleep(.01)',
}
HEAD = '''#!/usr/bin/env python3
import os, socket, struct, sys, time
open(os.path.dirname(sys.argv[0]) + "/starts", "a").write("%d\\n" % os.getpid())
s = socket.socket(fileno=0); rec = lambda t, d: struct.pack("<IBB", len(d), 5, t) + d; say = lambda t, d: s.sendall(rec(t, d))
PAGE = struct.pack("<IIiHHHH", 7, 1448, 0, 1072, 0, 200, 0) + b"\\0\\0"
'''
# A page with a field. A tap: the next one is on its way, and then END. It goes when it hears that a computer is there.
PAGES = '''
page = struct.pack("<IIiHHHH", 9, 1448, 0, 1072, 0, 200, 0) + b"https://a.example\\0A\\0"; at = struct.pack("<BHIHH", 0, 100, 700, 0, 40) + struct.pack("<BHIHH", 0, 90, 690, 800, 60); b = b""
while True:
    d = s.recv(4096); b += d
    if not d: os._exit(0)
    while len(b) >= 6:
        n, c, t = struct.unpack_from("<IBB", b)
        if len(b) < 6 + n: break
        b = b[6 + n:]
        if c == 0 and t: os._exit(0)
        if t == 16: say(36, b""); say(16, page); say(17, struct.pack("<IIBIH", 1, 9, 0, 0, 1448) + (b"\\xf9\\x55" + b"\\x83\\x00") * 1448)
        if t == 21: say(30, b"\\x28"); END
'''
ENDS = {'way': 'time.sleep(1); say(22, b"\\0This address was not found.\\0"); say(30, b"\\x64")', 'back': 'say(21, struct.pack("<BBI", 1, 1, 0) + at + b"\\0\\0")', 'mute': ''}
failed = checks = 0
def check(ok, what):
    global failed, checks
    checks += 1
    if not ok: failed += 1; print('FAILED:', what)
def alive(pid):
    try: os.kill(pid, 0); return True
    except OSError: return False
def ink(program, half=None):
    """Ink with this program in place of front.c, and the numbers of those that were started."""
    w = rig.Web(sys.argv[1], half, open=False, env={}); front = w.dir + '/front'; w.say('end'); w.p.wait(8); w.env['INK_NEAR'] = front
    if program:
        with open(front, 'w') as f: f.write(HEAD + program)
        os.chmod(front, 0o755)
    w.start(); return w, lambda: [int(x) for x in open(w.dir + '/starts')] if os.path.exists(w.dir + '/starts') else []
def until(what, seconds):
    end = time.time() + seconds
    while time.time() < end and not what(): time.sleep(.02)
    return what()
names = sys.argv[2:] or [*FRONTS, 'none', *ENDS]
for name in [n if n in FRONTS else None for n in names if n not in ENDS]:
    w, pids = ink(name and FRONTS[name])
    try:
        w.open(); time.sleep(.8)
        before = w.state(); t = time.time()
        for i in range(30): w.say('text a'); w.tap(536, 700) if i % 10 == 0 else time.sleep(.05)      # he goes on using it
        for i in range(12): t0 = time.time(); s = w.state(); check(time.time() - t0 < .5, '%s: Ink answers at once' % name); time.sleep(.3)
        turns, cpu = int(s['turns']) - int(before['turns']), int(s['cpu']) - int(before['cpu']); print('%-9s starts %d, turns %d, computing %d ms in %.1f s, front %s, files %s -> %s' % (name, len(pids()), turns, cpu, time.time() - t, s['front'], before['fds'], s['fds']))
        check(s['front'] in ('web', 'home'), '%s: something stands on the glass' % name)
        check(abs(int(s['fds']) - int(before['fds'])) <= 2, '%s: nothing stays open' % name)
        if name in ('proper', 'large'):
            for p in w.pid(): os.kill(p, 9)
            time.sleep(1); w.state(); time.sleep(.1); check(not any(map(alive, pids())), '%s: it goes with the app' % name)
        w.home(); check(w.state()['front'] == 'home', '%s: he can go home' % name)
        if name is None: check(not pids(), 'without the program nothing is started')
        else: check(len(pids()) >= 1, '%s: it was started' % name)
        if name in ('half', 'nonsense'): check(2 <= len(pids()) <= 5, '%s: it is started again, but not at once' % name)
        if name == 'proper': check(len(pids()) == 1, 'proper: one is enough')
        check(sum(map(alive, pids())) <= 1, '%s: at most one of them runs' % name)
    finally:
        code, err = w.end(); time.sleep(.3)
        check(code == 0, '%s: Ink ends as it should: %s %s' % (name, code, err[-300:]))
SIGN = 1200 * rig.W; TOP = 20 * rig.W                                                                                      # the line for a page on its way lies at the top of the glass
for name in [n for n in names if n in ENDS]:
    half = rig.Half(rig.Page(5), connect=False); w, pids = ink(FRONTS['hangs'] if name == 'mute' else PAGES.replace('END', ENDS[name]), half)
    try:
        w.open(); before = w.page(); same = lambda: w.page() == before; tap = lambda: (w.say('down 500 700'), time.sleep(.07), w.say('up'))
        if name != 'mute': check(len(set(before)) > 1, name + ': there is a page')
        if name == 'way':
            tap(); check(until(lambda: w.page()[:TOP] != before[:TOP], .3), 'way: his tap has arrived: he sees it within 0.3 s'); check(w.page()[TOP:SIGN] == before[TOP:SIGN] and w.page()[SIGN:] != before[SIGN:], 'way: what he reads stays, and a small sign below says that a page is on its way'); t = time.time()
            check(until(lambda: w.page()[:TOP] == before[:TOP], 3) and time.time() - t > .5, 'way: the line goes when no page comes'); check(w.page()[TOP:] != before[TOP:], 'way: he is told why'); check(until(same, 7), 'way: then all is as it was')
        if name == 'back':
            tap(); check(until(lambda: w.page()[:TOP] != before[:TOP] and w.page()[rig.KEYS * rig.W:] != before[rig.KEYS * rig.W:], 3), 'back: a page is on its way, and the keyboard is open'); half.deaf = True; half.connect()
            check(until(lambda: half.heard('here'), 10), 'back: the computer hears from him'); check(until(same, 3), 'back: no line and no keyboard are left of it')
        if name == 'mute': tap(); half.connect(); check(until(lambda: half.heard('here'), 25), 'mute: it does not keep him from his computer') # Web asks again after 5 s, and 10 s later it has had its time
    finally:
        code, err = w.end(); check(code == 0, '%s: Ink ends as it should: %s %s' % (name, code, err[-300:]))
print(checks, 'checks,', failed, 'failed'); sys.exit(failed > 0)
