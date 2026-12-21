#!/usr/bin/env python3
"""SELF-WRITTEN TESTS: written by the same agent that made the fixes, NOT an independent test from the contract.
Reproductions of the findings in apps/REVIEW-neon.md, one or more checks each. Before the fixes the checks of the real
findings failed; after them they pass. Run from anywhere:
    python3 apps/selftest_review.py            (builds the stand-ins first with ./build.sh sim)
    python3 apps/selftest_review.py --no-build
Needs desk/out (panel.bit, font.json) and, for finding 7, zig in tools/."""
import os, re, subprocess, sys, tempfile

APPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APPS)
SHELL_DIR = os.path.join(ROOT, 'desk', 'out')
UI = os.path.join(APPS, 'build', 'src', 'ui')
ZIG = os.path.join(ROOT, 'tools', 'zig-aarch64-macos-0.17.1', 'zig')
TMP = tempfile.mkdtemp(prefix='selftest-review-')
fails = total = 0


def check(name, ok, detail=''):
    global fails, total
    total += 1
    fails += not ok
    print(('pass  ' if ok else 'FAIL  ') + name + ('' if ok else '\n      ' + str(detail)[:2000]))


def run(exe, script, args=(), timeout=60, env=None):
    """Runs a stand-in with the script on stdin. Returns (stdout lines, stderr, exit code); code None = timed out."""
    e = {**os.environ, 'INK_SHELL_DIR': SHELL_DIR, **(env or {})}
    e.pop('INK_NO_SHELL', None)
    try:
        p = subprocess.run([exe, *args], input=script, capture_output=True, text=True, timeout=timeout, env=e)
        return p.stdout.splitlines(), p.stderr, p.returncode
    except subprocess.TimeoutExpired as t:
        out = t.stdout.decode() if isinstance(t.stdout, bytes) else (t.stdout or '')
        return out.splitlines(), '', None


def cc_sim(src, name):
    """Compiles a stand-in harness exactly as build.sh's sim() does."""
    path = os.path.join(TMP, name + '.c')
    open(path, 'w').write(src)
    exe = os.path.join(TMP, name)
    ldir = os.path.join(TMP, 'shim', 'linux')
    os.makedirs(ldir, exist_ok=True)
    open(os.path.join(ldir, 'wireless.h'), 'w').write('#ifndef SHIM_IW\n#define SHIM_IW\n#define SIOCGIWESSID 0x8B1B\nstruct iwreq { char ifr_name[16]; union { struct { char *pointer; unsigned short length; } essid; } u; };\n#endif\n')
    cmd = ['cc', '-std=gnu11', '-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-Wall', '-Wextra',
           '-Wno-unused-function', '-DINK_SIM_FONT_DIR="%s/third_party/inkwell-1.2.0/fonts"' % ROOT,
           '-I' + os.path.join(TMP, 'shim'), '-I' + os.path.join(APPS, 'sim', 'shim'), '-I' + os.path.join(APPS, 'sim'), '-I' + APPS, '-I' + os.path.join(ROOT, 'desk'),
           '-I' + UI, '-I' + os.path.join(APPS, 'build', 'third_party', 'stb'), '-o', exe, path, '-lm']
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode or p.stderr.strip():
        print('compile of %s: rc=%d\n%s' % (name, p.returncode, p.stderr))
    return exe if p.returncode == 0 else None


def after(lines, marker):
    return lines[lines.index(marker) + 1:] if marker in lines else []


PANEL_OPEN = 'refresh top=64 bottom=503 left=0 right=1071 wf=A2 full=0 wait=1'
BUTTONS = 'refresh top=366 bottom=495 left=0 right=1071 wf=A2 full=0 wait=1'
OPEN = 'wait 1000\nswipe 900 20 900 320 300\nwait 1500\n'   # opens the panel (as build.sh's preview does)


def main():
    if '--no-build' not in sys.argv:
        subprocess.run(['./build.sh', 'sim'], cwd=APPS, check=True, capture_output=True)
    probe = os.path.join(APPS, 'out', 'sim-probe')
    term = os.path.join(APPS, 'out', 'sim-term')

    # ---- 1. "Sure?" survives a sleep: after the wake its time-out draws the panel's buttons over the app.
    out, err, rc = run(probe, OPEN + 'tap 600 430\nwait 500\npower\nwait 70000\n')
    check('F1 panel armed (Restart), power button sleeps: the panel opened and Restart armed', PANEL_OPEN in out and BUTTONS in out, out)
    check('F1 after the wake no button band is drawn or refreshed (the panel is closed)', 'wake' in out and BUTTONS not in after(out, 'wake'), out)
    out, err, rc = run(probe, OPEN + 'tap 900 430\nwait 500\npower\nwait 70000\n')
    check('F1 the same with Power off armed', 'wake' in out and BUTTONS not in after(out, 'wake'), out)

    # ---- 2. Two fingers. Upstream eink.h ignores ABS_MT_SLOT: a second finger's places overwrite the first's.
    # a. Finger 1 held at the bar's right part, finger 2 lands lower down: the panel must not open by itself.
    out, err, rc = run(probe, 'wait 1000\ndown 900 20\nwait 50\nslot 1\ndown 400 600\nwait 50\nup\nslot 0\nwait 50\nup\nwait 1500\n')
    check('F2a held finger + a second finger lower down: the panel does not open', PANEL_OPEN not in out and rc == 0, out)
    check('F2a the app gets nothing (finger 1 is a bar landing: swallowed; finger 2 is ignored)', not [l for l in out if l.startswith('app ')], out)
    # b. Panel open, finger 1 on the slider, finger 2 taps Close: the slider must not jump, the panel stays open.
    out, err, rc = run(probe, OPEN + 'down 200 180\nwait 300\nslot 1\ndown 900 800\nwait 60\nup\nslot 0\nwait 300\nup\nwait 1500\n')
    lights = [l for l in out if l.startswith('light ')]
    check('F2b slider held by finger 1, finger 2 taps below: the light follows finger 1 only (level 1 = 41)', lights == ['light 41'], lights)
    check('F2b the panel stays open (no closing refresh)', not [l for l in after(out, PANEL_OPEN) if 'wf=GC16' in l], out)
    check('F2b the lift of finger 1 is saved', 'touchfile 200 180' in out, out)
    # c. One finger, second finger moves: the app sees finger 1's own tap, not a mix.
    out, err, rc = run(probe, 'wait 1000\ndown 300 700\nwait 100\nslot 1\ndown 500 900\nwait 60\nmove 520 950\nwait 60\nup\nslot 0\nwait 100\nup\nwait 1500\n', args=['moves'])
    app = [l for l in out if l.startswith('app ')]
    check('F2c second finger lands: two fingers decided, the app\'s finger is cancelled (no tap of its own)',
          app == ['app down 300 660', 'app tap -1000 -1000 -1000 -1000'], app)
    # d. A lost lift (a new tracking id while the finger is still down). Held finger: the panel must not open.
    out, err, rc = run(probe, 'wait 1000\ndown 900 20\nwait 100\ndown 400 600\nwait 60\nup\nwait 1500\n')
    app = [l for l in out if l.startswith('app ')]
    check('F2d lost lift of a held finger, the next finger lands lower: no panel', PANEL_OPEN not in out, out)
    check('F2d the next finger is a tap of its own', app == ['app down 400 560', 'app tap 400 560 400 560'], app)
    # e. A lost lift of an app finger: the app gets its tap, then the new finger as a finger of its own.
    out, err, rc = run(probe, 'wait 1000\ndown 300 700\nwait 100\ndown 500 900\nwait 60\nup\nwait 1500\n')
    app = [l for l in out if l.startswith('app ')]
    check('F2e lost lift of an app finger: tap of finger 1 at its last place, then finger 2 on its own',
          app == ['app down 300 660', 'app tap 300 660 300 660', 'app down 500 860', 'app tap 500 860 500 860'], app)
    # f. One finger only (no slot records): unchanged.
    out, err, rc = run(probe, 'wait 1000\ntap 300 700\nwait 1500\n')
    check('F2f one finger, no slot records: as before', [l for l in out if l.startswith('app ')] == ['app down 300 660', 'app tap 300 660 300 660'], out)

    # ---- 3. sim_poll with timeout 0 and a dump / keys / end due now: endless loop.
    out, err, rc = run(term, 'out hello\n', timeout=20)
    check('F3 sim-term "out hello" ends (no hang)', rc == 0 and out[-1:] == ['end'], (rc, out[-3:]))
    out, err, rc = run(term, 'out hello\ndump %s/f3.pgm\n' % TMP, timeout=20)
    check('F3 sim-term "out hello" then "dump" ends and writes the dump', rc == 0 and os.path.exists(TMP + '/f3.pgm'), (rc, out[-3:]))

    # ---- 4. errno after a poll that failed: the Kindle's own device code (not the stand-in) reads files in sh_tick.
    src4 = r'''
#include <poll.h>
#include <errno.h>
static int h_poll(struct pollfd *p, nfds_t n, int t) { (void)p, (void)n, (void)t; errno = EINTR; return -1; }
#define poll h_poll /* eink.h's ink_sys_poll calls this: a signal interrupts the wait */
#include "eink.h"
int main(void) {
    ink_on = 1, sh_next_bar = 0; /* the bar's check is due: sh_tick reads the battery and link files */
    errno = 0;
    int r = ink_poll(0, 0, 1000);
    printf("r=%d errno=%s\n", r, errno == EINTR ? "EINTR" : strerror(errno));
    return 0;
}
'''
    exe = cc_sim(src4, 'f4')
    out, err, rc = run(exe, '') if exe else ([], '', None)
    check('F4 ink_poll returns -1 with the poll\'s own errno (EINTR) after sh_tick read the device files', out == ['r=-1 errno=EINTR'], (out, err))

    # ---- 5. input_drain() while the panel is open and a finger drags the slider.
    src5 = r'''
#include "fake.h"
#include "ui.h"
#include "fake.c"
/* sim-probe's loop, but every time input_wait() returns nothing the app drains its input (as chess.c does after
 * thinking, or home.c after a child app). */
static int drain_main(void) {
    sim_start();
    if (fb_open() || fonts_load()) return 1;
    input_open();
    fill(0, 0, W, H, WHITE);
    flip_flash();
    for (;;) {
        event e = input_wait(1000);
        if (e.type == EV_TAP) sim_out("app tap %d %d %d %d", e.x, e.y, e.ux, e.uy);
        else if (e.type == EV_NONE) sim_out("app drains"), input_drain();
    }
}
int main(void) { sim_exit(drain_main()); }
'''
    exe = cc_sim(src5, 'f5')
    out, err, rc = run(exe, OPEN + 'down 200 180\nwait 1500\nmove 800 180\nwait 300\nmove 950 180\nwait 300\nup\nwait 1500\n') if exe else ([], '', None)
    lights = [l for l in out if l.startswith('light ')]
    check('F5 the app drains while the slider is held: the drain happened', 'app drains' in after(out, 'light 41'), out)
    check('F5 the slider keeps following the finger after the drain (41, 3317, 4095)', lights == ['light 41', 'light 3317', 'light 4095'], lights)
    check('F5 the lift is saved', 'touchfile 950 180' in out, out)

    # ---- 6. Panel's Sleep pressed with landing and lift in one read: the lift's place must still be saved.
    out, err, rc = run(probe, OPEN + 'down 400 430\nup\nwait 70000\n')
    check('F6 Sleep from the panel happened', 'sleep' in out and 'wake' in out, out)
    check('F6 the lift that came in the same read is saved (touchfile 400 430)', 'touchfile 400 430' in out, out)

    # ---- 7. "#define poll ink_poll" is object-like: every app of Inkwell must still compile with the patched eink.h.
    srcs = sorted(f for f in os.listdir(UI) if f.endswith('.c'))
    bad = [] if os.path.exists(ZIG) else [('no ARM compiler here', ZIG)]  # it fails, and the checks after it still run
    for f in [] if bad else srcs:
        p = subprocess.run([ZIG, 'cc', '-target', 'arm-linux-musleabihf', '-mcpu=cortex_a9', '-O2', '-c', '-o', os.path.join(TMP, f + '.o'), '-Wall', '-Wno-unused-function',
                            '-I' + APPS, '-I' + os.path.join(ROOT, 'desk'), '-I' + UI, '-I' + os.path.join(APPS, 'build', 'third_party', 'stb'),
                            os.path.join(UI, f)], capture_output=True, text=True,
                           env={**os.environ, 'ZIG_GLOBAL_CACHE_DIR': ROOT + '/tools/zig-cache', 'ZIG_LOCAL_CACHE_DIR': ROOT + '/tools/zig-cache'})
        if p.returncode: bad.append((f, p.stderr[-600:]))
    check('F7 every app source in the patched tree compiles for ARM (%s)' % ' '.join(srcs), not bad, bad)
    eh = open(os.path.join(UI, 'eink.h')).read()
    check('F7 the patched eink.h redirects poll with a function-like macro', re.search(r'#define poll\(p, n, t\) ink_poll\(', eh) is not None,
          [l for l in eh.splitlines() if 'define poll' in l])
    uses = []
    for f in sorted(os.listdir(os.path.join(ROOT, 'third_party', 'inkwell-1.2.0', 'src', 'ui'))):
        for i, line in enumerate(open(os.path.join(ROOT, 'third_party', 'inkwell-1.2.0', 'src', 'ui', f), errors='replace'), 1):
            for m in re.finditer(r'\bpoll\b', line):
                if not re.match(r'\s*\(', line[m.end():]) and '#include <poll.h>' not in line: uses.append('%s:%d: %s' % (f, i, line.strip()))
    check('F7 no upstream source uses the word poll other than as a call', not uses, uses)

    print('%d checks, %d failed (self-written)' % (total, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
