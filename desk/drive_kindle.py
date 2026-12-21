# Runs on the Kindle, code passed with `python3 -c`. Writes no files.
# Drives Desk without a finger: taps, then waits until Desk's log shows what happened, and stops at the first surprise.
# Steps: news table note home dead books terminal settings lab more, wait:SECONDS, N*step+step (repeat), gap:SECONDS
import fcntl, os, struct, sys, time
W, H, LOG = 1072, 1448, "/tmp/desk.log"
SPOT = {"news": (536, 692), "table": (276, 1034), "note": (796, 1034), "home": (164, 1320), "dead": (536, 10),
        "books": (130, 1300), "terminal": (332, 1300), "settings": (536, 1300), "lab": (738, 1300), "more": (942, 1300)}
fd = -1
for n in range(8):
    try:
        f = os.open("/dev/input/event%d" % n, os.O_RDWR)
        ax = struct.unpack("<6i", fcntl.ioctl(f, 0x80184540 + 0x35, bytes(24)))
        ay = struct.unpack("<6i", fcntl.ioctl(f, 0x80184540 + 0x36, bytes(24)))
        if ax[2] > ax[1] and ay[2] > ay[1]: fd = f; break
        os.close(f)
    except OSError:
        pass
if fd < 0: sys.exit("no touch panel found")
if os.system("pidof desk >/dev/null") != 0: sys.exit("Desk is not open")
def ev(kind, code, value): os.write(fd, struct.pack("<IIHHi", 0, 0, kind, code, value))
tid = int(time.time() * 10) % 60000 + 1
def tap(x, y):
    global tid
    tid += 1
    ev(3, 0x2f, 0); ev(3, 0x39, tid)
    ev(3, 0x35, ax[1] + x * (ax[2] - ax[1]) // (W - 1)); ev(3, 0x36, ay[1] + y * (ay[2] - ay[1]) // (H - 1))
    ev(0, 0, 0); time.sleep(0.05); ev(3, 0x39, -1); ev(0, 0, 0)
def lines(): return open(LOG).read().splitlines()
steps = []
for a in sys.argv[1:]:
    if "*" in a: n, seq = a.split("*"); steps += seq.split("+") * int(n)
    else: steps.append(a)
gap, done, t0 = 0.45, 0, time.time()
for s in steps:
    if s.startswith("wait:"): time.sleep(float(s[5:])); continue
    if s.startswith("gap:"): gap = float(s[4:]); continue
    before = len(lines())
    tap(*SPOT[s])
    want = {"news": "show news", "table": "show table", "note": "show note", "home": "show home-", "dead": ": none"}.get(s)
    end = time.time() + 3
    while True:
        new = lines()[before:]
        hit = [l for l in new if l.startswith("show ") or l.endswith(": none") or "dropped" in l or l.startswith("desk ends") or (want is None and l.startswith("tap "))]
        if hit or time.time() > end: break
        time.sleep(0.02)
    if want and not any(want in l for l in new):
        print("STOPPED at step %d (%s): expected '%s', the log says: %s" % (done + 1, s, want, new or "nothing")); sys.exit(1)
    done += 1
    if want is None: print("%s tapped: %s" % (s, new)); break   # an app or More: the caller looks at the screen next
    time.sleep(gap)
print("%d steps done in %.0f s" % (done, time.time() - t0))
