# Runs on the Kindle, code passed with `python3 -c`, pictures on stdin. Writes no files.
# Changes between the retro screens six ways, to compare leftovers of the old page ("bleeding") and speed.
import fcntl, mmap, os, struct, sys, time, zlib
W, H, STRIDE, ROW = 1072, 1448, 1088, 134
SEND, WAIT = 0x4048462E, 0xC008462F
DU, GC16, A2, GL16, REAGL = 1, 2, 4, 5, 8
if not os.path.exists("/run/lab.pipe"):
    sys.exit("Lab is not open, so nothing was drawn")
raw = zlib.decompress(sys.stdin.buffer.read())
PIC = ROW * H
wide = [bytes(0 if b & (128 >> i) else 255 for i in range(8)) for b in range(256)]
t = time.time()
pics = [b"".join(b"".join(map(wide.__getitem__, raw[k * PIC + y * ROW:k * PIC + (y + 1) * ROW])) + b"\xff" * (STRIDE - W) for y in range(H)) for k in range(len(raw) // PIC)]
print("ready in %.1f s, %d pictures" % (time.time() - t, len(pics)), flush=True)
DIGIT = {1: "00100 01100 00100 00100 00100 00100 01110", 2: "01110 10001 00001 00110 01000 10000 11111",
         3: "11110 00001 00001 01110 00001 00001 11110", 4: "00010 00110 01010 10010 11111 00010 00010",
         5: "11111 10000 11110 00001 00001 10001 01110", 6: "00110 01000 10000 11110 10001 10001 01110",
         7: "11111 00001 00010 00100 01000 01000 01000", 8: "01110 10001 10001 01110 10001 10001 01110",
         9: "01110 10001 10001 01111 00001 00010 01100", 0: "01110 10001 10011 10101 11001 10001 01110"}
# number: (name, mode, full update, white wipe first)
WAYS = {1: ("A2 alone", A2, 0, 0), 2: ("white wipe, then A2", A2, 0, 1), 3: ("DU", DU, 0, 0),
        4: ("REAGL", REAGL, 1, 0), 5: ("GL16", GL16, 0, 0), 6: ("GC16 with a flash", GC16, 1, 0)}
fd = os.open("/dev/fb0", os.O_RDWR)
fb = mmap.mmap(fd, STRIDE * H, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
before, marker = fb[:], 91000
def label(v):                                                   # a number in a white box, bottom left
    digits = [int(c) for c in str(v)]
    for y in range(86):
        row = b""
        for d in digits:
            line = DIGIT[d].split()[(y - 8) // 10] if 8 <= y < 78 else "00000"
            row += b"".join((b"\x00" if 1 <= c <= 5 and line[c - 1] == "1" else b"\xff") * 10 for c in range(7))
        at = (H - 86 + y) * STRIDE
        fb[at:at + len(row)] = row
def show(pic, wave, full, v=None):
    global marker
    marker += 1
    fb[:] = pic
    if v is not None: label(v)
    fcntl.ioctl(fd, SEND, struct.pack("<4I5IiI7I", 0, 0, W, H, wave, full, marker, 1, 2, 0x1000, 0, *[0] * 7))
    fcntl.ioctl(fd, WAIT, struct.pack("<2I", marker, 0))
white = b"\xff" * len(before)
long_run = int(sys.argv[2]) if sys.argv[1:2] == ["long"] else 0
only = [] if long_run else [int(a) for a in sys.argv[1:]] or list(WAYS)
try:
    if long_run:                                                # many A2 changes in a row, no cleaning: the counter shows how many
        show(pics[0], GC16, 1, 0)
        time.sleep(1.5)
        start = time.time()
        for k in range(1, long_run + 1):
            show(pics[k % len(pics)], A2, 0, k)
            time.sleep(1.5)
        print("long run: %d A2 page changes in %.0f s" % (long_run, time.time() - start), flush=True)
        time.sleep(4)
    for v in only:
        name, wave, full, wipe = WAYS[v]
        show(pics[0], GC16, 1, v)                               # every way starts from a clean screen
        time.sleep(1.5)
        took = []
        try:
            for pic in pics[1:]:
                start = time.time()
                if wipe: show(white, A2, 0)
                show(pic, wave, full, v)
                took.append(time.time() - start)
                time.sleep(2.5)
            print("way %d (%s): %s ms per page change" % (v, name, " ".join("%.0f" % (s * 1000) for s in took)), flush=True)
        except OSError as e:
            print("way %d (%s): the screen refused this mode: %s" % (v, name, e), flush=True)
        time.sleep(2)
finally:
    show(before, GC16, 1)
