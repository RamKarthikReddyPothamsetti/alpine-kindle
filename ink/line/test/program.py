"""`line serve` as he will use it: the real program, the real mac.py and linux.py, with stand-ins for ssh, the clipboards and the pop-ups (relay.py), and the
Kindle's end as a program. program.py PROGRAM FOLDER. Shows a use from start to end; prints "N checks, M failed" last."""
import json, os, shlex, shutil, stat, signal, socket, struct, subprocess, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import door
PROGRAM, top = sys.argv[1:3]; HERE = os.path.dirname(os.path.abspath(__file__)); LINE = os.path.join(os.path.dirname(HERE), "line")
checks = failed = 0


def check(what, ok):
    global checks, failed
    checks += 1; failed += not ok
    print(("ok      " if ok else "FAILED: ") + what)


def port():
    s = socket.create_server(("127.0.0.1", 0)); return s, s.getsockname()[1]


def one(system):
    d = os.path.join(top, system); shutil.rmtree(d, ignore_errors=True); [os.makedirs(os.path.join(d, n)) for n in ("ks", "kf", "cs", "cf", "bin", "src")]
    P = lambda *a: os.path.join(d, *a); read = lambda *a: open(P(*a), "rb").read() if os.path.exists(P(*a)) else None
    doors = {h: port() for h in ("cable", "wifi", "far")}; doors["cable"][0].close(); s, kport = port(); s.close()       # no cable yet
    tools = {"pbcopy": 'cat > "$D/clipboard"', "pbpaste": 'cat "$D/clipboard"', "osascript": 'for a; do printf "%s|" "$a"; done >> "$D/popups"; echo >> "$D/popups"',
             "afplay": 'echo "$@" >> "$D/sounds"', "paplay": 'echo "$@" >> "$D/sounds"', "wl-copy": 'cat > "$D/clipboard"', "wl-paste": 'cat "$D/clipboard"', "notify-send": 'for a; do printf "%s|" "$a"; done >> "$D/popups"; echo >> "$D/popups"',
             "ssh": 'if [ "$1" = -G ]; then echo "hostname 127.0.0.1"; echo "port $(cat "$D/port-$2")"; exit; fi\nfor h; do w=$v; v=$h; done; echo "$h $*" >> "$D/ssh"; exec python3 -I "%s" %d "$h"' % (os.path.join(HERE, "relay.py"), kport)}
    for n, t in tools.items(): open(P("bin", n), "w").write("#!/bin/sh\n" + t + "\n"); os.chmod(P("bin", n), 0o755)
    for h in doors: open(P("port-" + h), "w").write(str(doors[h][1]))
    env = {**os.environ, "PATH": P("bin") + ":" + os.environ["PATH"], "D": d, "LINE_SYSTEM": system, "LINE_STATE": P("cs"), "LINE_FILES": P("cf"), "LINE_WAYS": "cable wifi* far", "LINE_WAIT": "1", "WAYLAND_DISPLAY": "x", "LINE_TALKS": P("talks"), "LINE_ASK": shlex.join([sys.executable, os.path.join(os.path.dirname(HERE), "standin.py")]), "PYTHONDONTWRITEBYTECODE": "1"}
    k = subprocess.Popen([PROGRAM, str(kport), P("ks"), P("kf")], stdin=subprocess.PIPE, stdout=open(P("kindle.txt"), "w"), env={**os.environ, "PROGRESS": "1"})
    tell = lambda s: (k.stdin.write(s.encode() + b"\n"), k.stdin.flush()); said = lambda: [l for l in read("kindle.txt").decode("utf-8", "replace").splitlines() if l.strip()]
    def line(*a, **kw): r = subprocess.run([LINE, *a], env=env, stdout=subprocess.PIPE, timeout=60, **kw); return r.returncode, r.stdout.decode().strip()
    def until(f, s=10):
        end = time.monotonic() + s
        while not f():
            if time.monotonic() > end: return False
            time.sleep(.005)
        return True
    serve = lambda: subprocess.Popen([LINE, "serve"], env=env, stdout=open(P("computer.txt"), "a"), stderr=subprocess.STDOUT, start_new_session=True)
    try:
        check(system + ": without a line, copy says that it waits, not \"Copied\"", line("copy", "first") == (3, "Waiting: it goes when the Kindle is there."))
        c = serve()
        check(system + ": it takes Wi-Fi when there is no cable", until(lambda: line("status")[1] == "the Kindle is there, over wifi"))
        check(system + ": and what waited has arrived", until(lambda: read("ks", "clip") == b"first"))
        check(system + ": the ssh is told to ask nothing and to open no port", b"BatchMode=yes" in read("ssh") and b"-W 127.0.0.1:" in read("ssh"))
        check(system + ": a second one does not start", subprocess.run([LINE, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 1)
        text = "Größe: 5 µm, “quoted”\nand a second line"
        check(system + ": copy to the Kindle says Copied", line("copy", text) == (0, "Copied")); check(system + ": and it is there", read("ks", "clip").decode() == text)
        open(P("clipboard"), "w").write("from the clipboard"); check(system + ": the computer's own clipboard goes too", line("copy") == (0, "Copied") and read("ks", "clip") == b"from the clipboard")
        tell("put 3 clip - von der Tafel: äöü"); check(system + ": copy from the Kindle says sent", until(lambda: any(l.startswith("sent") and " 3 " in l for l in said())))
        check(system + ": and it is in the clipboard", read("clipboard").decode() == "von der Tafel: äöü")
        # a file each way, with a break in the middle
        big = os.urandom(12_000_000); open(P("src", "slides.pdf"), "wb").write(big); a = subprocess.Popen([LINE, "send", P("src", "slides.pdf")], env=env, stdout=subprocess.PIPE)
        going = lambda to: [float(l.split()[4]) for l in said() if l.startswith("progress") and l.split()[3] == str(to)]
        until(lambda: going(1) and going(1)[-1] > 2e6); at = going(1)[-1]; c.kill(); c.wait(); time.sleep(.2); n = len(going(1)); c = serve()
        check(system + ": send says Sent, after a break in the middle", a.wait(40) == 0 and a.stdout.read() == b"Sent\n"); check(system + ": the file is right", read("kf", "slides.pdf") == big)
        check(system + ": it went on at %.1f MB, not at 0" % (going(1)[n] / 1e6), going(1)[n] >= min(at, 12e6) * .9)
        b = os.urandom(9_000_000); open(P("src", "notes.epub"), "wb").write(b); tell("put 7 notes.epub %s -" % P("src", "notes.epub")); until(lambda: going(0) and going(0)[-1] > 2e6); at = going(0)[-1]
        c.kill(); c.wait(); time.sleep(.2); n = len(going(0)); c = serve()
        check(system + ": a file from the Kindle comes, after a break", until(lambda: any(l.startswith("sent") and " 7 " in l for l in said()), 40) and read("cf", "notes.epub") == b)
        check(system + ": it went on at %.1f MB" % (going(0)[n] / 1e6), going(0)[n] >= at * .9)
        check(system + ": and a word about it pops up", until(lambda: b"notes.epub" in (read("popups") or b"")))
        tell("ring Timer finished"); check(system + ": a ring on the Kindle plays a sound and shows its words", until(lambda: read("sounds") and b"Timer finished" in (read("popups") or b"")))
        tell("rest 1"); tell("ring Alarm 7:00 AM"); check(system + ": and the line goes on after the Kindle says that it saves power", until(lambda: b"Alarm 7:00 AM" in (read("popups") or b"")))
        # a page he sent: longer than any part of the line is, with its picture
        q = lambda n, t: b"%s %d\n%s" % (n, len(t), t); pic, body = b"\x89PNG" + os.urandom(90_000), "తె a long page\n".encode() * 90_000; head = b"# A \"title\"\n\n- kind: page\n- app: Books\n- source: /a/b's.pdf\n- time: 2026-01-02 03:04\n"
        open(P("src", "p"), "wb").write(q(b"name", b"2026-01-02 03.04 A title") + q(b"head", head) + q(b"body", body) + b"picture *\n" + pic); tell("put 7 page.parts %s -" % P("src", "p")); until(lambda: read("cf", "LATEST.md") and b"kind: page" in read("cf", "LATEST.md"))
        note = head + b"- picture: 2026-01-02 03.04 A title.png\n\n---\n\n" + body; check(system + ": a page he sent is a note and a picture, whole, and LATEST.md is the same", read("cf", "2026-01-02 03.04 A title.md") == note == read("cf", "LATEST.md") and read("cf", "2026-01-02 03.04 A title.png") == pic)
        if system == "mac": check(system + ": the picture goes to the clipboard with its words", until(lambda: "A title.png|A \"title\"\n/a/b's.pdf||".encode() in (read("popups") or b"")))
        else: check(system + ": the picture goes to the clipboard", until(lambda: read("clipboard") == pic))
        # another program uses the line through the door
        s, b = door.enter(P("cs")), bytearray(); s.settimeout(5)
        def comes(n):
            got = []
            while len(got) < n: b.extend(s.recv(1 << 16)); got += door.records(b)
            return got
        check(system + ": the door says at once that the Kindle is there", comes(1) == [(0, door.HERE, b"")] and stat.S_IMODE(os.stat(P("cs", "live")).st_mode) == 0o600)
        words = [(1, 1, "\u00e9".encode()), (1, 2, b"Alt+Left"), (1, 3, os.urandom(4000))]; s.sendall(b"".join(door.record(*w) for w in words))      # the Kindle's end in this test says back what comes on 1
        check(system + ": what goes in arrives there, whole and in order, and what comes back is heard", comes(3) == words)
        s.sendall(door.record(3, 1, b"x" * 40) + door.record(0, 5, b"xxxx") + door.record(9, 1, b"x") + door.record(*words[1]))
        check(system + ": things, the line's own channel and unknown ones are not taken from there", comes(1) == words[1:2])
        t = door.enter(P("cs")); t.sendall(b"\xff" * 40); t.settimeout(5); [None for _ in iter(lambda: t.recv(4096), b"")]; t.close(); s.sendall(door.record(*words[1])); check(system + ": nonsense is shown out, the others stay", comes(1) == words[1:2]); s.close()
        # an ask: the passage, what is around it, where it is from, a picture
        q = lambda n, t: b"%s %d\n%s" % (n, len(t.encode()), t.encode()); pic = os.urandom(150_000)
        open(P("src", "ask"), "wb").write(q(b"question", "What does this mean?") + q(b"passage", "the passage") + q(b"around", "words before the passage and words after") + q(b"source", "A book, chapter 3") + b"picture *\n" + pic)
        tell("put 4 ask %s -" % P("src", "ask")); until(lambda: any(l.startswith("got") and " 4 1 " in l for l in said()))
        ans = [f for f in os.listdir(P("ks", "answers")) if f[0] != "."]; ans = read("ks", "answers", ans[0]).decode() if ans else ""
        check(system + ": the answer knows everything that came with the question", "You asked: What does this mean?" in ans and "passage (11 bytes)" in ans and "picture (150000 bytes)" in ans and "source" in ans)
        w = [l.split()[0] for l in said()]; check(system + ": and could be watched while it was written", "piece" in w and w.index("piece") < len(w) - 1 - w[::-1].index("got"))
        open(P("src", "gone"), "w").write("x"); os.kill(c.pid, signal.SIGSTOP); a = subprocess.Popen([LINE, "send", P("src", "gone")], env=env, stdout=subprocess.PIPE); time.sleep(.5); os.unlink(P("src", "gone")); os.kill(c.pid, signal.SIGCONT)
        check(system + ": a file that was deleted before it went is not called sent", a.wait(20) == 1 and a.stdout.read().startswith(b"Not sent"))
        cable = socket.create_server(("127.0.0.1", doors["cable"][1])); check(system + ": it moves to the cable when it is plugged in", until(lambda: line("status")[1].endswith("cable"), 25))
        check(system + ": nobody was told \"away\" for that", [l.split()[0] for l in said() if l.split()[0] in ("away", "join")][-1] == "join")
        tell("rest 0"); line("copy", "words"); n = len(said()); open(P("mute-cable"), "w").close(); t = time.monotonic(); moved = until(lambda: line("status")[1].endswith("wifi"), 9)
        check(system + ": a cable that falls silent is left for Wi-Fi after %.1f s, and nobody was told \"away\"" % (time.monotonic() - t), moved and time.monotonic() - t < 5 and not any(l.startswith("away") for l in said()[n:]))
        os.unlink(P("mute-cable")); check(system + ": and it goes back when the cable answers again", until(lambda: line("status")[1].endswith("cable"), 25))
        t = time.monotonic(); k.send_signal(signal.SIGKILL); check(system + ": a Kindle that is gone is shown as gone after %.0f s" % 5, until(lambda: line("status")[1] == "no Kindle", 12) and 4 < time.monotonic() - t < 9)
        c.terminate(); check(system + ": it ends when it is told to", c.wait(5) == 0); cable.close()
        log = read("computer.txt").decode(); check(system + ": its log has no names, no texts, no errors", not any(w in log for w in ("slides", "notes", "Tafel", "Traceback", "127.0")))
    finally:
        for p in (k, c):
            if p.poll() is None: p.kill()
        for s, _ in doors.values(): s.close()


for s in ("mac", "linux"): one(s)
print("%d checks, %d failed" % (checks, failed))
