"""When front.c starts the browser: at once when he waits for it, later while he reads a page that the computer sent.      python3 test_front.py
front.c is built for this computer: the Linux calls do nothing, and in place of the browser runs a program that only writes down that it was started."""
import os, socket, struct, subprocess, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); failed = checks = 0
LINUX = '''#include <sys/types.h>
struct loop_info64 { unsigned lo_flags; }; enum { LOOP_GET_STATUS64 = 1, LOOP_SET_FD, LOOP_SET_STATUS64, LOOP_CLR_FD, LO_FLAGS_AUTOCLEAR = 1, LO_FLAGS_READ_ONLY = 2, CLONE_NEWNS = 1, MS_REC = 1, MS_PRIVATE = 2, MS_RDONLY = 4, MS_NOSUID = 8, MS_NOEXEC = 16, MS_NODEV = 32, MS_BIND = 64, SO_SNDBUFFORCE = 0x1001 };
#define SOCK_CLOEXEC 0
#define makedev(a, b) 0
#define mount(...) (-1)
#define unshare(x) (-1)
'''
def started(d, edition, address=None, without=''):
    """The app says that it is open, with a page of this edition (0: none), then maybe an address. Seconds until the browser is started, at most 4."""
    mark = d + '/started'; ours, its = socket.socketpair()
    if os.path.exists(mark): os.unlink(mark)
    p = subprocess.Popen([d + '/front', 'image', 'folder'], stdin=its, stderr=subprocess.DEVNULL, env=dict(os.environ, NEAR_WITHOUT=without)); its.close(); t = time.time()
    for type, m in ((16, '1 0 200 1072 1448 %d 0' % edition), (26, address)):
        if m: ours.sendall(struct.pack('<IBB', len(m), 5, type) + m.encode())
    while not os.path.exists(mark) and time.time() < t + 4: time.sleep(.02)
    ours.close(); p.wait(5); return time.time() - t
def check(ok, what, got):
    global failed, checks
    checks += 1
    if not ok: failed += 1; print('FAILED: %s: %.1f s' % (what, got))
with tempfile.TemporaryDirectory() as d:
    for folder in ('linux', 'sys'): os.mkdir(d + '/' + folder)
    open(d + '/linux/loop.h', 'w').write(LINUX); open(d + '/sys/sysmacros.h', 'w').close(); open(d + '/engine', 'w').write('#!/bin/sh\n: > "$1"\nexec cat > /dev/null\n'); os.chmod(d + '/engine', 0o755)
    s = open(HERE + '/../front.c').read().replace('kill(-1, SIGKILL)', '(void)0').replace('becomes_browser(f, s[1]);', 'dup2(s[1], 0), execl("%s/engine", "engine", "%s/started", (char *)0);' % (d, d))
    s = s.replace('#include <linux/loop.h>\n', '').replace('#include <unistd.h>\n', '#include <unistd.h>\n#include <linux/loop.h>\n'); open(d + '/front.c', 'w').write(s)
    subprocess.run(['cc', '-w', '-g', '-fsanitize=address,undefined', '-I' + d, '-I' + HERE + '/..', '-D_GNU_SOURCE', '-o', d + '/front', d + '/front.c'], check=True)
    t = started(d, 0); check(t < 1.5, 'Web has opened, with no page: at once', t)
    t = started(d, 77, 'a.example'); check(t < 1.5, 'he wants a page: at once', t)
    t = started(d, 77); check(2.5 < t < 3.9, 'he reads a page of the computer, which may come back: later', t)
    t = started(d, 0, 'a.example', 'wait'); check(2.5 < t < 3.9, 'for measuring: later, as it was', t)
    # What a page says in a dialog comes as a sentence of up to 400 bytes (engine.c): all of it goes on, and nothing that lies behind it.
    ours, its = socket.socketpair(); words = b'x' * 400; open(d + '/engine', 'w').write('#!/usr/bin/env python3\nimport os, struct, time\nrec = lambda t, m: struct.pack("<IBB", len(m), 5, t) + m\nos.write(0, rec(27, b"") + rec(22, b"\\0" + b"x" * 400 + b"\\0")); time.sleep(2)\n')
    p = subprocess.Popen([d + '/front', 'image', 'folder'], stdin=its, stderr=subprocess.DEVNULL); its.close(); ours.settimeout(4); ours.sendall(struct.pack('<IBB', 25, 5, 16) + b'1 0 200 1072 1448 0 0     '[:25]); got = b''
    try:
        while words not in got and (more := ours.recv(4096)): got += more
    except OSError: pass
    ours.close(); p.wait(5); checks += 1
    if struct.pack('<IBB', 402, 5, 22) + b'\0' + words + b'\0' not in got: failed += 1; print('FAILED: a long sentence goes on whole')
print(checks, 'checks,', failed, 'failed'); raise SystemExit(failed > 0)
