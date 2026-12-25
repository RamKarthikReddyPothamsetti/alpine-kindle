"""Illusions in the real Ink on a pretend screen.   python3 test_illusions.py FOLDER_WITH_THE_BUILT_PROGRAMS [FOLDER for pictures]      ends with "N checks, M failed" """
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); T = os.path.abspath(HERE + '/../../../core/test/test_ink.py'); OUT = sys.argv[2] if len(sys.argv) > 2 else ''
ns = {'__name__': 'ink', '__file__': T}; exec(compile(open(T).read(), T, 'exec'), ns); Sim, W, H, ok = (ns[k] for k in ('Sim', 'W', 'H', 'ok'))
NAMES = 'bulge wheels rings slant hidden dots grey longer stare'.split()
s = Sim(real=True); time.sleep(1); shots = 0
def shot(name, w=W, h=H):
    time.sleep(.45); p = s.dump()
    if OUT: open(f'{OUT}/{name}.pgm', 'wb').write(b'P5 %d %d 255\n' % (w, h) + p)
    return p
def opens(): s.tap(870, 1360, .6); s.tap(300, 1130, .7); s.shown('illusions', 'under the house: Illusions')
opens(); gallery = shot('0-gallery')
at = lambda i: (186 + i % 3 * 344, 300 + i // 3 * 420)
for i, n in enumerate(NAMES):
    s.tap(*at(i)); a = shot(f'{i + 1}-{n}'); ok(a != gallery, n + ' opens')
    if n in ('slant', 'hidden', 'longer'):
        s.swipe(700, 700, 860, 705, 250, rest=.3); b = shot(f'{i + 1}-{n}-pulled'); ok(a != b, n + ' follows his finger')
    if n == 'stare': s.tap(530, 600); time.sleep(2.2); ok(s.dump() != a, 'the seconds run')
    else:
        a = s.dump(); s.tap(530, 600); b = shot(f'{i + 1}-{n}-truth'); ok(a != b, n + ': the truth'); s.tap(530, 600)
        if n != 'hidden': ok(shot('x') == a, n + ' again as it was')
    s.swipe(4, 700, 500, 705); time.sleep(.3); ok(shot('x') == gallery, 'back in the gallery')
s.tap(*at(0)); time.sleep(.4); s.swipe(W - 4, 700, 500, 705); time.sleep(.4); s.home(); s.until(lambda t: t['front'] == 'home' and t['whole'] and not t['due'], 'Home'); opens(); ok(shot('x') != gallery, 'he comes back to the one he looked at')
s.swipe(4, 700, 500, 705); time.sleep(.3); s.say('rotate'); time.sleep(.6); ok(s.state()['turned'], 'it turns'); shot('0-wide', H, W)
s.end(); print('%d checks, %d failed' % (ns['checks'], ns['failed'])); sys.exit(ns['failed'] > 0)
