"""Tests png.c: the PNG is read back with a decoder of our own (zlib + struct) and compared dot for dot. Usage: test_png.py PROGRAM"""
import os, random, struct, subprocess, sys, tempfile, zlib

prog = sys.argv[1]
checks = failed = 0
tmp = tempfile.mkdtemp()

def check(ok, what):
    global checks, failed
    checks += 1
    if not ok:
        failed += 1
        print("  FAIL", what)

def run(path, rows, w, h, stride, pad=0):
    raw = os.path.join(tmp, "raw")
    with open(raw, "wb") as f:
        for r in rows: f.write(bytes(r) + bytes([pad]) * (stride - w))
    out = subprocess.run([prog, "write", path, str(w), str(h), str(stride), raw], capture_output=True, text=True, timeout=60).stdout.split()
    return int(out[0]), int(out[1])

def decode(path):
    """returns (w, h, depth, rows) or raises; checks every chunk's crc and that IEND ends the file"""
    d = open(path, "rb").read()
    assert d[:8] == b"\x89PNG\r\n\x1a\n"
    i, chunks, idat = 8, [], b""
    while i < len(d):
        n, name = struct.unpack(">I4s", d[i:i + 8])
        body = d[i + 8:i + 8 + n]
        crc, = struct.unpack(">I", d[i + 8 + n:i + 12 + n])
        assert crc == zlib.crc32(name + body), "crc of " + name.decode()
        chunks.append(name)
        if name == b"IDAT": idat += body
        if name == b"IHDR": w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", body)
        i += 12 + n
    assert chunks[0] == b"IHDR" and chunks[-1] == b"IEND" and set(chunks[1:-1]) == {b"IDAT"}
    assert (ctype, comp, filt, inter) == (0, 0, 0, 0)
    raw = zlib.decompress(idat)           # also checks the adler-32 and that the stream ends where it should
    L = 1 + (w * depth + 7) // 8
    assert len(raw) == L * h, "length"
    rows = []
    for y in range(h):
        line = raw[y * L:(y + 1) * L]
        assert line[0] == 0, "filter"
        row = []
        used = w * depth
        assert used % 8 == 0 or line[-1] & ((1 << (8 - used % 8)) - 1) == 0, "padding bits of the row are not zero"
        for x in range(w):
            bit = x * depth
            v = (line[1 + bit // 8] >> (8 - depth - bit % 8)) & ((1 << depth) - 1)
            row.append(v * 255 // ((1 << depth) - 1))
        rows.append(row)
    return w, h, depth, rows

def case(name, rows, w, stride=None, depth=None, pad=0):
    h = len(rows)
    stride = stride or w
    path = os.path.join(tmp, "t.png")
    ret, _ = run(path, rows, w, h, stride, pad)
    check(ret == 0, name + ": returns 0")
    try:
        got = decode(path)
        check(got[3] == [list(r) for r in rows], name + ": every dot")
        if depth: check(got[2] == depth, "%s: depth %d, wanted %d" % (name, got[2], depth))
    except Exception as e:
        check(False, "%s: %r" % (name, e))
    check(not os.path.exists(path + ".part"), name + ": no .part left")

rnd = random.Random(7)
case("1x1 black", [[0]], 1, depth=1)
case("1x1 grey", [[100]], 1, depth=8)
case("1x8192", [[rnd.choice([0, 255]) for _ in range(1)] for _ in range(8192)], 1, depth=1)
case("8192x1", [[rnd.randrange(256) for _ in range(8192)]], 8192, depth=8)
case("8192x1 white", [[255] * 8192], 8192, depth=1)
for w in range(1, 18):
    case("w=%d two colours" % w, [[rnd.choice([0, 255]) for _ in range(w)] for _ in range(5)], w, depth=1)
    case("w=%d four greys" % w, [[rnd.choice([0, 85, 170, 255]) for _ in range(w)] for _ in range(5)], w, depth=2)
    case("w=%d noise" % w, [[rnd.randrange(256) for _ in range(w)] for _ in range(5)], w, depth=8)
case("stride bigger", [[rnd.randrange(256) for _ in range(30)] for _ in range(9)], 30, stride=64, depth=8)
case("noise, several chunks", [[rnd.randrange(256) for _ in range(500)] for _ in range(400)], 500, depth=8)
case("odd width, dirty stride", [[255, 0, 255, 255, 0]] * 7, 5, stride=9, depth=1, pad=255)
case("all white", [[255] * 100 for _ in range(100)], 100, depth=1)
case("all black", [[0] * 100 for _ in range(100)], 100, depth=1)
case("noise", [[rnd.randrange(256) for _ in range(300)] for _ in range(80)], 300, depth=8)
case("four greys", [[rnd.choice([0, 85, 170, 255]) for _ in range(300)] for _ in range(80)], 300, depth=2)
case("only 85 and 170", [[rnd.choice([85, 170]) for _ in range(40)] for _ in range(4)], 40, depth=2)
case("84 is not a 2-bit grey", [[0, 84, 255, 85]], 4, depth=8)
case("two colours", [[rnd.choice([0, 255]) for _ in range(300)] for _ in range(80)], 300, depth=1)
# long runs and equal rows: matches of 258 and the row above, over several chunks
case("long runs", [[(0 if (x // 700) % 2 else 255) for x in range(2000)] for _ in range(60)], 2000, depth=1)
case("same row 300 times", [[rnd.randrange(256) for _ in range(900)]] * 300, 900, depth=8)
page = []
for y in range(1448):
    if 100 <= y < 1348 and y % 40 < 22:
        page.append([0 if 80 <= x < 992 and (x * 7 + y // 40 * 13) % 29 < 11 and (x // 9 + y // 40) % 5 else 255 for x in range(1072)])
    else:
        page.append([255] * 1072)
case("text-like page 1072x1448 stride 1088", page, 1072, stride=1088, depth=1)
rnd2 = random.Random(99)
for k in range(300):
    w, h = rnd2.randint(1, 120), rnd2.randint(1, 40)
    pal = rnd2.choice([[0, 255], [0, 85, 170, 255], list(range(256)), [255], [0, 255, 7]])
    rows = [[rnd2.choice(pal) for _ in range(w)] for _ in range(h)]
    if rnd2.random() < .5 and h > 1: rows[1] = list(rows[0])
    case("random %d (%dx%d)" % (k, w, h), rows, w, stride=w + rnd2.randint(0, 9), pad=rnd2.choice([0, 255, 170]))

# refusals
bad = os.path.join(tmp, "t.png")
os.remove(bad)
for name, w, h, stride, path in [("w=0", 0, 1, 1, bad), ("h=0", 1, 0, 1, bad), ("w=8193", 8193, 1, 8193, bad), ("h=8193", 1, 8193, 1, bad),
                                 ("stride<w", 5, 1, 4, bad), ("long path", 1, 1, 1, os.path.join(tmp, "x" * 1001))]:
    # the helper cannot build such a picture file for w=0 etc, so give it a plain raw file and let png_write refuse
    open(os.path.join(tmp, "raw"), "wb").write(bytes(max(1, stride) * max(h, 1)))
    out = subprocess.run([prog, "write", path, str(w), str(h), str(stride), os.path.join(tmp, "raw")], capture_output=True, text=True).stdout.split()
    check(out[:2] == ["-1", "22"], name + ": EINVAL, got " + " ".join(out))
    check(not os.path.exists(path) and not os.path.exists(path + ".part"), name + ": nothing left")
ret, err = run(os.path.join(tmp, "nope", "t.png"), [[0]], 1, 1, 1)
check(ret == -1 and err == 2, "folder missing: -1 ENOENT, got %d %d" % (ret, err))
os.mkdir(os.path.join(tmp, "dir.png"))
ret, err = run(os.path.join(tmp, "dir.png"), [[0]], 1, 1, 1)
check(ret == -1 and err != 0, "path is a folder: -1, got %d %d" % (ret, err))
check(not os.path.exists(os.path.join(tmp, "dir.png.part")) and os.path.isdir(os.path.join(tmp, "dir.png")), "path is a folder: no .part, folder stays")
open(os.path.join(tmp, "old.png"), "wb").write(b"old")
ret, _ = run(os.path.join(tmp, "old.png"), [[0]], 1, 1, 1)
check(ret == 0 and open(os.path.join(tmp, "old.png"), "rb").read() != b"old", "an old file is replaced")

# time (built by test.sh without sanitizers): the program given as argv[2]
if len(sys.argv) > 2:
    t = os.path.join(tmp, "page.png")
    out = subprocess.run([sys.argv[2], "time", t], capture_output=True, text=True).stdout.split()
    print("page 1072x1448: %s bytes, %s ms (this Mac, -O2)" % (out[1], out[2]))
    check(out[0] == "0" and decode(t)[2] == 1, "timed page decodes")
print("%d checks, %d failed" % (checks, failed))
sys.exit(1 if failed else 0)
