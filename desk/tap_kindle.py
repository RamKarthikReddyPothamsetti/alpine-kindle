# Runs on the Kindle, code passed with `python3 -c`. Writes no files.
# Sends taps to the touch panel's input device, as if a finger had touched the screen: for tests without a finger.
# Arguments: X,Y in screen dots (1072 x 1448) = a tap; X,Y>X2,Y2[>X3,Y3...][:MS][@REST] = a swipe (after a rest); a number = seconds to wait.
# Example: 416,1080 2.5 900,60>900,400:300
import fcntl, os, struct, sys, time
W, H = 1072, 1448
fd = -1
for n in range(8):                                   # the touch panel is the device that reports multi-touch positions
    try:
        f = os.open("/dev/input/event%d" % n, os.O_RDWR)
        ax = struct.unpack("<6i", fcntl.ioctl(f, 0x80184540 + 0x35, bytes(24)))
        ay = struct.unpack("<6i", fcntl.ioctl(f, 0x80184540 + 0x36, bytes(24)))
        if ax[2] > ax[1] and ay[2] > ay[1]: fd = f; break
        os.close(f)
    except OSError:
        pass
if fd < 0: sys.exit("no touch panel found")
def ev(kind, code, value): os.write(fd, struct.pack("<IIHHi", 0, 0, kind, code, value))
tid = int(time.time() * 10) % 60000 + 1
def at(x, y): ev(3, 0x35, ax[1] + x * (ax[2] - ax[1]) // (W - 1)); ev(3, 0x36, ay[1] + y * (ay[2] - ay[1]) // (H - 1))
for a in sys.argv[1:]:
    if "," not in a: time.sleep(float(a)); continue
    rest = 0                                         # X,Y>X2,Y2:MS@REST: the finger rests REST ms before it moves
    if "@" in a: a, t = a.split("@"); rest = int(t)
    ms = 300                                         # a swipe: X,Y>X2,Y2 or X,Y>X2,Y2:MS (how long the finger takes)
    if ":" in a: a, t = a.split(":"); ms = int(t)
    ends = [tuple(int(v) for v in p.split(",")) for p in a.split(">")]
    for x, y in ends: assert 0 <= x < W and 0 <= y < H, a
    (x, y), (x2, y2) = ends[0], ends[-1]
    tid += 1
    ev(3, 0x2f, 0); ev(3, 0x39, tid)                 # slot 0, a new finger
    at(x, y); ev(0, 0, 0)                            # end of this report: the finger is down
    if len(ends) == 1: time.sleep(0.06)
    else:
        time.sleep(rest / 1000); n = max(1, ms // 20)
        legs = len(ends) - 1                         # more places in between: the same time for each leg
        for i in range(1, n + 1):
            k = min(i * legs // n, legs - 1); f = i * legs - k * n; (p, q), (r, t) = ends[k], ends[k + 1]
            time.sleep(0.02); at(p + (r - p) * f // n, q + (t - q) * f // n); ev(0, 0, 0)
    ev(3, 0x39, -1); ev(0, 0, 0)                     # the finger lifts
    print("%s %s at %.3f" % ("tap" if len(ends) == 1 else "swipe", a, time.time()), flush=True)
