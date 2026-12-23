"""kill -9 while a drawing is being written again and again: the file is always one of the pictures that were written, whole.
   python3 store_kill.py STORE_TEST_PROGRAM      ends with "N checks, M failed" """
import os, random, shutil, signal, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ink import *
BIN = os.path.abspath(sys.argv[1]); checks = failed = 0
def picture(seed):
    d = bytearray(b'\xff' * CW * CH)
    for i in range(40):
        for x in range(50, 1000): d[(100 + 30 * i + seed % 17) * CW + x] = (i * 6 + seed) & 255
    return bytes(d)
PICS = {1700000000 + i: picture(i) for i in range(5)}
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)
d = tempfile.mkdtemp(prefix='kill'); parts = missing = 0; r = random.Random(7)
for turn in range(25):
    p = subprocess.Popen([BIN, 'loop', d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(.35 + r.random() * .25) if turn == 0 else time.sleep(.3 + r.random() * .3)
    p.kill(); p.wait()
    path = d + '/d.ink'; got = read_ink(path) if os.path.exists(path) else None
    parts += any(f.endswith('.part') for f in os.listdir(d)); missing += got is None
    if os.path.exists(path): ok(got is not None and got[2] == PICS.get(got[0]), 'turn %d: the file is whole, and one of the pictures (%s)' % (turn, got and got[0]))
    for f in os.listdir(d):
        if f.endswith('.part'): os.unlink(d + '/' + f)
ok(parts >= 3, 'the kills did land in the middle of a write (%d of 25 left a half file beside the whole one)' % parts)
shutil.rmtree(d, ignore_errors=True)
print('%d checks, %d failed' % (checks, failed)); sys.exit(failed != 0)
