"""wave.py: reads and changes the display's waveform table in the Kindle's memory, while everything runs (FOUNDATION.md, step 1b).
Runs on the Kindle. The driver keeps the maker's table at the address in mxc_epdc_wvaddr; the display reads it again for every refresh.
A restart of the Kindle brings the maker's table back. Nothing is ever written to the display's own chip.
  wave.py check           is the table in memory the maker's?
  wave.py point 4 6       mode 4 of the table (REAGL) uses the pulses of mode 6 (A2), in every temperature range
  wave.py own 10 13 16    our own pulses (own.py) go into mode 4: told 0 and 3 degrees = the first one, moving and settling; told 6 and 9 = the second; ...
                          (which range is taken is said with every refresh, so one mode can hold seven pairs side by side; for tests)
  wave.py maker           everything as the maker made it
Only the places of REAGL (4) and REAGLD (5) may be changed: they are copies of GL16 (3), and nothing of ours uses them."""
import hashlib, mmap, os, struct, sys
WV = '/sys/devices/platform/imx_epdc_fb/mxc_epdc_wvaddr'
HEAD, RANGES, MODES, FREE = 63, 14, 8, (4, 5)
MAKER = '/root/wave/maker.bin'; MAKER_SHA = 'e0165a9b769f6842'
def maker():
    b = open(MAKER, 'rb').read()
    assert hashlib.sha256(b).hexdigest()[:16] == MAKER_SHA, 'the saved table of the maker is damaged'
    return b[HEAD:]
class Memory:
    def __init__(self, size):
        at = int(open(WV).read(), 16); assert at % 4096 == 0
        self.fd = os.open('/dev/mem', os.O_RDWR | os.O_SYNC); self.n = size
        self.m = mmap.mmap(self.fd, (size + 4095) // 4096 * 4096, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=at)
    def read(self): return self.m[:self.n]
    def write(self, at, data): self.m[at:at + len(data)] = data
def modes(t): return struct.unpack_from('<%dQ' % MODES, t, 0)
def ranges(t, mode): return struct.unpack_from('<%dQ' % RANGES, t, modes(t)[mode])
def places(t, mode):
    """The parts of the table that belong to one mode: its list of ranges, and each range's pulses."""
    out = [(modes(t)[mode], 8 * RANGES)]
    for a in ranges(t, mode): out.append((a, 8 + 1024 * struct.unpack_from('<Q', t, a)[0]))
    return out
def allowed(t, at, n): return any(a <= at and at + n <= a + k for mode in FREE for a, k in places(t, mode))
def put(mem, orig, at, data):
    assert allowed(orig, at, len(data)), 'not one of the two free places: %x' % at
    mem.write(at, data)
def main(a):
    orig = maker(); mem = Memory(len(orig)); now = mem.read()
    other = [i for i in range(0, len(orig), 8) if now[i:i + 8] != orig[i:i + 8]]
    bad = [i for i in other if not allowed(orig, i, min(8, len(orig) - i))]
    if bad: print('STOP: the table differs outside the two free places, first at %x (%d places)' % (bad[0], len(bad))); return 1
    if a[:1] == ['point']:
        to, of = int(a[1]), int(a[2]); assert to in FREE and 0 < of < MODES
        put(mem, orig, modes(orig)[to], struct.pack('<%dQ' % RANGES, *ranges(orig, of)))
        print('mode %d now uses the pulses of mode %d' % (to, of))
    elif a[:1] == ['own']:
        import own
        got = [own.build(int(p)) for p in a[1:]]; assert 1 <= len(got) <= 7                # build() follows every dot and stops at the first push too many
        at = ranges(orig, 4)
        for i, t in enumerate(t for pair in got for t in pair):
            size = struct.unpack_from('<Q', orig, at[i])[0] * 1024; assert len(t) <= size
            put(mem, orig, at[i], struct.pack('<Q', len(t) // 1024) + t)
        now = mem.read()
        for i, t in enumerate(t for pair in got for t in pair):
            n = struct.unpack_from('<Q', now, at[i])[0]; assert now[at[i] + 8:at[i] + 8 + n * 1024] == t, 'it did not arrive whole'
        for i, p in enumerate(a[1:]): own.check(int(p), *(now[at[k] + 8:at[k] + 8 + 1024 * struct.unpack_from('<Q', now, at[k])[0]] for k in (2 * i, 2 * i + 1)))
        print('own pulses are in, read back and checked:', ' '.join('%s = told %d and %d' % (p, 6 * i, 6 * i + 3) for i, p in enumerate(a[1:])))
    elif a[:1] == ['maker']:
        for mode in FREE:
            for at, n in places(orig, mode):
                if now[at:at + n] != orig[at:at + n]: put(mem, orig, at, orig[at:at + n])
        print('as the maker made it:', mem.read() == orig)
    elif a[:1] == ['check']: print("the maker's own table" if now == orig else 'changed in %d places of 8 bytes, all in the free ones' % len(other))
    else: print(__doc__); return 2
    return 0
if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
