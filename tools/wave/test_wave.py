#!/usr/bin/env python3
"""Tests for own.py and wave.py on the Mac, with a file instead of the Kindle's memory. Needs the maker's table (~/Kindle-archive/waves/maker-table.bin.gz)."""
import gzip, io, contextlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own, wave
bad = n = 0
def ok(what, good, more=''):
    global bad, n
    n += 1
    if not good: bad += 1; print('FAIL', what, more)
def refuses(what, f):
    try: f()
    except AssertionError: ok(what, True)
    else: ok(what, False, 'not refused')
def poke(t, i, a, b, v): t = bytearray(t); t[i * 1024 + a * 32 + b] = v; return bytes(t)
for p in range(10, 18):
    f, s = own.build(p); last = len(s) // 1024 - 1
    for what, ff, ss in (('one push missing', poke(f, 3, 0, 28, 0), s), ('one push the wrong way', poke(f, 3, 0, 28, 2), s), ('a dot that stays', poke(f, 0, 0, 0, 1), s),
                         ('an unknown grey', poke(f, 0, 16, 30, 1), s), ('settling too much', f, poke(s, last - 1, 28, 30, 0 if s[(last - 1) * 1024 + 28 * 32 + 30] else 1)),
                         ('last frame', f, poke(s, last, 2, 0, 2)), ('a value that is no push', poke(f, 2, 0, 28, 3), s)): refuses('%d pushes, broken: %s' % (p, what), lambda: own.check(p, ff, ss))
refuses('8 pushes: too few for the greys', lambda: own.build(8)); refuses('18 pushes: not foreseen', lambda: own.build(18))
raw = gzip.open(os.path.expanduser('~/Kindle-archive/waves/maker-table.bin.gz')).read(); orig = raw[wave.HEAD:]
class Fake:
    def __init__(self, size): pass
    def read(self): return bytes(Fake.b)
    def write(self, at, data): Fake.b[at:at + len(data)] = data
wave.maker, wave.Memory = lambda: orig, Fake
def run(*a):
    with contextlib.redirect_stdout(io.StringIO()) as o: rc = wave.main([str(x) for x in a])
    return rc, o.getvalue()
Fake.b = bytearray(orig)
ok('untouched', run('check')[1].startswith("the maker's own"))
rc, o = run('own', 10, 13, 16); ok('own pulses go in', rc == 0 and 'checked' in o, o)
ok('only the free places changed', all(wave.allowed(orig, i, 8) for i in range(0, len(orig) - 8, 8) if Fake.b[i:i + 8] != orig[i:i + 8]))
for m in range(8):
    if m not in wave.FREE: ok('mode %d is as before' % m, all(Fake.b[a:a + k] == orig[a:a + k] for a, k in wave.places(orig, m)))
at = wave.ranges(orig, 4); ok('lengths', [struct.unpack_from('<Q', Fake.b, a)[0] for a in at[:6]] == [11, 12, 14, 12, 17, 12], [struct.unpack_from('<Q', Fake.b, a)[0] for a in at[:6]])
run('point', 4, 6); rc, o = run('maker'); ok("back to the maker's", rc == 0 and bytes(Fake.b) == orig, o)
Fake.b[at[0] - 3000000] ^= 1; ok('it stops when something else is different', run('own', 12)[0] == 1 and run('maker')[0] == 1)
Fake.b = bytearray(orig); refuses('a place that is not free', lambda: run('point', 6, 4)); ok('and nothing changed', bytes(Fake.b) == orig)
print(f'{n} checks, {bad} failed'); sys.exit(bad > 0)
