"""Ink stays alive whatever the Kindle's own half of Web does. python3 test_near.py BIN: Ink, Web and the small programs of core/build.sh. In place of front.c stands a program that hangs, floods, dies in
the middle of a message, talks nonsense, or is not there at all."""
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
failed = checks = 0
def check(ok, what):
    global failed, checks
    checks += 1
    if not ok: failed += 1; print('FAILED:', what)
def alive(pid):
    try: os.kill(pid, 0); return True
    except OSError: return False
for name in (sys.argv[2:] or [*FRONTS, None]):
    w = rig.Web(sys.argv[1], None, open=False, env={})
    front, pids = w.dir + '/front', lambda: [int(x) for x in open(w.dir + '/starts')] if os.path.exists(w.dir + '/starts') else []
    w.say('end'); w.p.wait(8); w.env['INK_NEAR'] = front
    if name:
        with open(front, 'w') as f: f.write(HEAD + FRONTS[name])
        os.chmod(front, 0o755)
    w.start()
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
print(checks, 'checks,', failed, 'failed'); sys.exit(failed > 0)
