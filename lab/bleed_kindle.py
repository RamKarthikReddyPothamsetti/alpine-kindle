# Runs on the Kindle, code passed with `python3 -c`, pictures on stdin. Writes no files.
# Plays the opening four ways to compare how much of the old pictures shows through.
import fcntl, mmap, os, struct, sys, time, zlib
W, H, STRIDE, ROW = 1072, 1448, 1088, 134
SEND, WAIT, GC16, A2 = 0x4048462E, 0xC008462F, 2, 4
if not os.path.exists("/run/lab.pipe"):
    sys.exit("Lab is not open, so nothing was drawn")
raw = zlib.decompress(sys.stdin.buffer.read())
PIC = ROW * H
wide = [bytes(0 if b & (128 >> i) else 255 for i in range(8)) for b in range(256)]
DIGIT = {1: "00100 01100 00100 00100 00100 00100 01110", 2: "01110 10001 00001 00110 01000 10000 11111",
         3: "11110 00001 00001 01110 00001 00001 11110", 4: "00010 00110 01010 10010 11111 00010 00010"}
def picture(k, label):
    p = raw[k * PIC:(k + 1) * PIC]
    out = bytearray(b"".join(b"".join(map(wide.__getitem__, p[y * ROW:(y + 1) * ROW])) + b"\xff" * (STRIDE - W) for y in range(H)))
    for y in range(120):                                        # the version's number, bottom left
        line = DIGIT[label].split()[(y - 18) // 12] if 18 <= y < 102 else "00000"
        for c in range(7):
            on = 1 <= c <= 5 and line[c - 1] == "1"
            at = (H - 120 + y) * STRIDE + c * 12
            out[at:at + 12] = (b"\x00" if on else b"\xff") * 12
    return bytes(out)
n = len(raw) // PIC
t = time.time()
sets = {v: [picture(k, v) for k in range(n)] for v in DIGIT}
print("ready in %.1f s, %d pictures" % (time.time() - t, n), flush=True)
fd = os.open("/dev/fb0", os.O_RDWR)
fb = mmap.mmap(fd, STRIDE * H, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
before, marker = fb[:], 90000
def show(pic, wave, full):
    global marker
    marker += 1
    fb[:] = pic
    fcntl.ioctl(fd, SEND, struct.pack("<4I5IiI7I", 0, 0, W, H, wave, full, marker, 1, 2, 0x1000, 0, *[0] * 7))
    fcntl.ioctl(fd, WAIT, struct.pack("<2I", marker, 0))
white = b"\xff" * len(before)
try:
    for v, pics in sets.items():
        show(pics[0], GC16, 1)                                  # clean lock screen
        time.sleep(1.5)
        start = time.time()
        for k in range(1, n):
            last = k == n - 1
            if last and v == 4: show(white, A2, 0)              # 4: the white wipe he picked in Lab
            show(pics[k], GC16 if last and v == 2 else A2, 1 if v == 3 or (last and v in (2, 4)) else 0)
        print("version %d: opening took %.2f s" % (v, time.time() - start), flush=True)
        time.sleep(5)
finally:
    show(before, GC16, 1)
