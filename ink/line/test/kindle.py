"""One careful try with the real Kindle: our program in its /tmp, on a port of its own, taken away again at the end. kindle.py ARM_PROGRAM FOLDER [HOST FOR THE WAY IN]
Measures over each way in ~/.ssh/config that answers: there and back, a film's speed, a key beside a film, a file each way. Prints no address and no name."""
import os, shutil, struct, subprocess, sys, threading, time
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import keep, line
from line import CLIP, FILE, FILM, KEYS

program, top = sys.argv[1:3]; host = sys.argv[3] if len(sys.argv) > 3 else "kindle-usb"; PORT, AT = 18199, "/tmp/line-try"
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ControlPath=none", "-o", "ConnectTimeout=8", "-o", "LogLevel=ERROR", host]
class Pretend:
    clip = b""
    def copy(self, d): Pretend.clip = d
    def notify(self, *a): pass

shutil.rmtree(top, ignore_errors=True); os.makedirs(top)
if subprocess.run(SSH + ["mkdir %s && mkdir %s/s %s/f && cat > %s/k && chmod 755 %s/k" % ((AT,) * 5)], stdin=open(program, "rb"), stderr=subprocess.DEVNULL).returncode: sys.exit("no Kindle, or /tmp/line-try is there already")
try:
    k = subprocess.Popen(SSH + ["exec %s/k %d %s/s %s/f" % (AT, PORT, AT, AT)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); said = []
    threading.Thread(target=lambda: [said.append(l.decode("utf-8", "replace").strip()) for l in k.stdout], daemon=True).start()
    tell = lambda s: (k.stdin.write(s.encode() + b"\n"), k.stdin.flush())
    def until(f, s=20):
        end = time.monotonic() + s
        while not f() and time.monotonic() < end: time.sleep(.002)
        return bool(f())
    if not until(lambda: "open" in said): sys.exit("its end did not start")
    state = os.path.join(top, "state")
    for way in ("kindle-usb", "kindle*", "kindle-ts"):
        back, events = [], []
        l = line.Line(state, os.path.join(top, "files"), Pretend(), lambda c, t, d: back.append((time.monotonic() - struct.unpack("<d", d)[0]) * 1e3) if c == KEYS else None, lambda w, c, **m: events.append((w, c, m)), way, port=PORT)
        t = threading.Thread(target=l.run); t.start()
        try:
            if not until(lambda: any(e[0] == "join" for e in events), 15): print("%s: does not answer" % way.strip("*")); continue
            up = [e[2]["ms"] for e in events if e[0] == "join"][0]
            def keys(n):
                back.clear()
                for _ in range(n): l.say(KEYS, 1, struct.pack("<d", time.monotonic())); time.sleep(.04)
                until(lambda: len(back) == n, 3); b = sorted(back); return "%.1f ms (95 of 100: %.1f, worst %.1f, %d of %d came)" % (b[len(b) // 2], b[int(len(b) * .95)], b[-1], len(b), n)
            print("%s: connected in %d ms; a key there and back %s" % (way.strip("*"), up, keys(100)))
            on = [True]
            def film():
                while on[0]:
                    if not l.say(FILM, 1, bytes(194000)): time.sleep(.001)
            f = threading.Thread(target=film); f.start(); time.sleep(3)
            def stat(): n = len(said); tell("stat"); until(lambda: any(x.startswith("stat") for x in said[n:])); return [x for x in said[n:] if x.startswith("stat")][0].split()
            a, at = stat(), time.monotonic(); beside = keys(150); b = stat(); mb = (int(b[1]) - int(a[1])) / (time.monotonic() - at) / 1e6
            on[0] = False; f.join(); time.sleep(1.5); print("    beside a film of %.2f MB/s: %s; window %d KB" % (mb, beside, l.live.window // 1024 if l.live else 0))
            data = os.urandom(8_000_000 if mb > 2 else 3_000_000); p = os.path.join(top, "to"); open(p, "wb").write(data); at = time.monotonic(); keep.put(state, FILE, "try.bin", path=p)
            ok = until(lambda: any(e[0] == "sent" and e[1] == FILE for e in events), 90); a = time.monotonic() - at; n = [e.split("|")[-1] for e in said if e.startswith("got") and " 7 1 " in e]
            events.clear(); at = time.monotonic(); tell("put 7 back.bin %s -" % n[-1]); ok2 = until(lambda: any(e[0] == "got" and e[1] == FILE for e in events), 90); b = time.monotonic() - at
            got = [e[2]["path"] for e in events if e[0] == "got" and e[1] == FILE]; same = got and open(got[0], "rb").read() == data
            print("    a file of %d MB: there %.2f MB/s, back %.2f MB/s, %s" % (len(data) // 1_000_000, len(data) / a / 1e6, len(data) / b / 1e6, "the same after both ways" if ok and ok2 and same else "NOT RIGHT"))
            events.clear(); at = time.monotonic(); keep.put(state, CLIP, "", b"text"); until(lambda: any(e[0] == "sent" for e in events)); a = time.monotonic() - at
            at = time.monotonic(); tell("put 3 clip - chalk"); until(lambda: Pretend.clip == b"chalk"); print("    copy: to the Kindle and the answer %.0f ms, from the Kindle %.0f ms; its memory %s KB" % (a * 1e3, (time.monotonic() - at) * 1e3, stat()[5]))
            subprocess.run(SSH + ["rm -f %s/f/*" % AT], stderr=subprocess.DEVNULL)
        finally: l.stop(); t.join(5); l.lock.close(); time.sleep(.5)
    tell("quit"); k.wait(5)
finally:
    k.kill()
    r = subprocess.run(SSH + ["rm -rf %s; ls -d %s 2>/dev/null; ps | grep 'line-tr[y]/k' | wc -l" % (AT, AT)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); print("left on the Kindle: %s" % (r.stdout.decode().split() or "could not look"))
