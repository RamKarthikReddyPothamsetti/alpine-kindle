"""The Mac's keyboard on the Kindle (apps/SPEC-mackeys.md section 1).

`alpine keys` builds companion/keys/mackeys.swift and keeps ONE mackeys running (so that the flick is always seen: with no
app on the Kindle it only shows "No app on the Kindle takes keys"). Beside it, one ssh to the Kindle opens the pipe
/run/alpine/keys for writing; that open waits until an app on the Kindle has the pipe open, then a reply from the app itself proves it is reading.
Then keys.py tells mackeys `line ok` on its stdin, and carries the lines mackeys writes into the pipe. When the line ends
(ssh gone, no app that answers for QUIET seconds) it tells mackeys `line gone` FIRST: the Mac has its keyboard back at once.
An app that opens, closes or redraws a page answers nobody for a second or two: until 20 Dec 2026 that gave the Mac its mouse back at every change of app.
Since 23 Dec 2026 keysway.py stands between keys.py and that ssh: when InkOS is in front the lines go over its own line instead.
The way back by hand, both Command keys, is mackeys' own and needs no line.
"""
import fcntl, os, re, select, signal, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
if HERE not in sys.path: sys.path.insert(0, HERE)
import link

TRY = os.environ.get("ALPINE_DIR")
BASE = os.path.abspath(TRY) if TRY else HERE
RUN = os.path.join(BASE, "run")
SWIFT = os.path.join(HERE, "keys", "mackeys.swift")
SSH = "ssh"
LOCK = os.path.join(RUN, "keys.lock")
FAST = ["-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2"]  # before link's 15 x 2. While the keyboard is in use the questions below notice a dead Wi-Fi within 5 s
BEAT = 1.0   # idle newline
PROBE = 0.5  # between two questions to the app ("are you reading?")
REST, CALM = 10, 20   # the same while nobody has used the keyboard on the Kindle for so long: each question wakes its radio, twice a second all day long (measured 25 Dec 2026)
ALIVE = 0.2  # between two signs to mackeys that all is well (it gives up by itself 0.6 s after the last)
FIRST = 1.0  # the first answer of an app
QUIET = 5.0  # once linked: so long may the app say nothing, or ssh take nothing

# Only rk_next can answer a probe. Keep the reply channel open until the input copier exits.
REMOTE = """umask 077
[ -d /run/alpine ] || mkdir /run/alpine || exit 1
chmod 700 /run/alpine || exit 1
[ -p /run/alpine/keys ] || mkfifo -m 600 /run/alpine/keys 2>/dev/null || [ -p /run/alpine/keys ] || exit 1
[ -p /run/alpine/keys.ack ] || mkfifo -m 600 /run/alpine/keys.ack || exit 1
if [ -f /run/alpine/keys.pid ]; then
    old=$(cat /run/alpine/keys.pid 2>/dev/null)
    case "$old" in
        ''|*[!0-9]*) ;;
        *) if [ "$old" != "$$" ]; then
            kill -TERM -"$old" 2>/dev/null || kill -TERM "$old" 2>/dev/null
            kill -KILL -"$old" 2>/dev/null || kill -KILL "$old" 2>/dev/null
        fi ;;
    esac
fi
echo $$ > /run/alpine/keys.pid
reader=
cleanup() { [ -n "$reader" ] && kill "$reader" 2>/dev/null; [ -n "$reader" ] && wait "$reader" 2>/dev/null; [ "$(cat /run/alpine/keys.pid 2>/dev/null)" = "$$" ] && rm -f /run/alpine/keys.pid; }
trap cleanup EXIT HUP INT TERM
exec 3>/run/alpine/keys || { rm -f /run/alpine/keys.pid; exit 1; }
exec 4<>/run/alpine/keys.ack || { rm -f /run/alpine/keys.pid; exit 1; }
cat <&4 3>&- &
reader=$!
echo >&3
echo ready
cat >&3
"""


def build(force=False):
    """Compiles mackeys.swift (swiftc -O) into RUN once; gives the binary path."""
    os.makedirs(RUN, 0o700, exist_ok=True)
    os.chmod(RUN, 0o700)
    exe = os.path.join(RUN, "mackeys")
    if not force and os.path.isfile(exe) and os.path.getmtime(exe) >= os.path.getmtime(SWIFT):
        return exe
    part = exe + ".%d.part" % os.getpid()
    r = subprocess.run(["swiftc", "-O", "-warnings-as-errors", SWIFT, "-o", part], capture_output=True, text=True)
    if r.returncode:
        try: os.unlink(part)
        except OSError: pass
        raise RuntimeError((r.stderr or r.stdout or "swiftc failed").strip())
    os.replace(part, exe)
    return exe


def ssh_argv(host):
    return [SSH, *FAST, *link.to(host), REMOTE]


def way_argv(host):
    """The program that knows where a key goes now: over the line of InkOS, or through that ssh into the pipe of an old app."""
    return [sys.executable, os.path.join(HERE, "keysway.py"), *ssh_argv(host)]


def close_stream(stream):
    if stream is not None:
        try: stream.close()
        except OSError: pass


def stop_process(p, timeout=1.0, by_stdin=False):
    if p is None: return
    if p.poll() is None:
        if by_stdin:
            close_stream(p.stdin)
        else:
            try: p.terminate()
            except OSError: pass
        try: p.wait(timeout)
        except subprocess.TimeoutExpired:
            try: p.terminate()
            except OSError: pass
            try: p.wait(0.5)
            except subprocess.TimeoutExpired:
                try: p.kill()
                except OSError: pass
                try: p.wait(0.5)
                except subprocess.TimeoutExpired: pass
    for s in (p.stdin, p.stdout, p.stderr): close_stream(s)


MOVE, WHEEL = re.compile(rb"m (-?\d+) (-?\d+)"), re.compile(rb"w (-?\d+)")


def merge_into(outbuf, data, mid=False):
    """Appends the whole lines in `data` to `outbuf`. A waiting `m DX DY` (or `w DY`) line directly followed by one of its own kind
    becomes one line with the sums (a slow line must not carry a queue of small steps). Never across any other line (a button, a key,
    a beat, a probe), so the order stays; nothing is lost: the sums are exact and a sum of 0 leaves no line.
    `mid`: ssh has taken the first part of the first line already: that line is not touched."""
    for line in data.split(b"\n")[:-1]:
        cut = outbuf.rfind(b"\n", 0, len(outbuf) - 1) + 1 if outbuf else 0
        tail = bytes(outbuf[cut:-1]) if outbuf else b""
        for rx in (MOVE, WHEEL):
            a, b = rx.fullmatch(tail), rx.fullmatch(line)
            if a and b and not (mid and cut == 0):
                del outbuf[cut:]
                sums = [int(x) + int(y) for x, y in zip(a.groups(), b.groups())]
                if any(sums): outbuf.extend((line[:1].decode() + "".join(" %d" % n for n in sums) + "\n").encode())
                break
        else:
            outbuf.extend(line + b"\n")


def release(exe):
    """`mackeys --release` gives the pointer back: one more way, after a mackeys that ended hard. Only for the binary build() made."""
    if os.path.abspath(exe) != os.path.join(RUN, "mackeys"): return
    try: subprocess.run([exe, "--release"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError): pass


def start_mackeys(exe):
    mx = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None, start_new_session=True)
    for f in (mx.stdin, mx.stdout):
        try: os.set_blocking(f.fileno(), False)
        except OSError: pass
    return mx


def tell(mx, text):
    """One control line to mackeys. Never blocks: a mackeys that does not read is seen by its own rules."""
    try: os.write(mx.stdin.fileno(), (text + "\n").encode())
    except (OSError, ValueError): pass


def drain(mx):
    """Reads and throws away what mackeys wrote (there is no line to carry it to). False when mackeys has ended."""
    try:
        while True:
            data = os.read(mx.stdout.fileno(), 4096)
            if not data: return False
    except BlockingIOError: return True
    except (OSError, ValueError): return False


def idle(ending, mx, seconds):
    """Waits (at most `seconds`) while keeping mackeys' pipe empty. Returns early when `ending` is set or mackeys ends."""
    end = time.monotonic() + seconds
    while not ending.is_set() and time.monotonic() < end:
        try: select.select([mx.stdout], [], [], min(0.1, max(0.0, end - time.monotonic())))
        except (OSError, ValueError): return
        if not drain(mx): return


def run_once(host, mx, ending, say=None):
    """One ssh to the Kindle with mackeys `mx` (already running) beside it. Returns stopped / noline / ended / mxdead."""
    if say is None: say = lambda *a: None
    sshp = subprocess.Popen(way_argv(host), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    mfd, sfd, s_out = mx.stdout.fileno(), sshp.stdin.fileno(), sshp.stdout.fileno()
    for fd in (sfd, s_out):
        try: os.set_blocking(fd, False)
        except OSError: pass
    ready = linked = mx_done = stopping = False
    heard = partial = b""
    outbuf = bytearray()
    mid = False  # ssh took the first part of the first line in outbuf
    probes, answered, told = [], time.monotonic(), 0   # questions without an answer; the last answer; the last sign to mackeys
    deadline = stop_deadline = None
    next_probe = 0
    last_data = used = time.monotonic()   # the last line to the Kindle; the last one that came from the keyboard or the mouse
    result = "ended"
    try:
        while True:
            now = time.monotonic()
            if ending.is_set() and not stopping:
                stopping = True
                stop_deadline = now + 1.5
                if mx.poll() is None:
                    try: mx.terminate()
                    except OSError: pass
            limit = QUIET if linked else FIRST
            if linked and now - told >= ALIVE: told = now; tell(mx, "alive")
            if ready and now >= next_probe and not stopping and not mx_done:   # also while one is open: an app that opens throws away what was in the pipe
                probe = b"? " + os.urandom(8).hex().encode()
                if not probes: answered = answered if linked and now - answered < limit else now   # after a rest the time for an answer begins with the question
                probes = probes[-19:] + [probe]
                if not outbuf: deadline = now + limit
                if linked and now - used <= CALM and not outbuf and not partial and now - last_data >= BEAT:
                    outbuf.extend(b"\n")
                    last_data = now
                outbuf.extend(probe + b"\n")
                next_probe = now + (REST - time.time() % REST if linked and now - used > CALM else PROBE)
            reads = [s_out]
            if not mx_done and len(outbuf) < 4096: reads.append(mfd)
            try: r, w, _ = select.select(reads, [sfd] if outbuf else [], [], 0.015)
            except (OSError, ValueError): break
            now = time.monotonic()
            if (probes and now >= answered + limit) or (outbuf and now >= deadline): break
            if mfd in r:
                try: data = os.read(mfd, 4096)
                except BlockingIOError: data = None
                except OSError: data = b""
                if data and linked:
                    # Insert probes only between complete lines, even on split pipe reads.
                    full, sep, partial = (partial + data).rpartition(b"\n")
                    if len(partial) > 200: break
                    if sep:
                        if not outbuf: deadline = now + limit
                        merge_into(outbuf, full + sep, mid)
                        if full.strip():
                            if now - used > CALM: next_probe = now   # he comes back: ask at once
                            used = now
                        last_data = now
                elif data == b"":
                    mx_done = True
            if s_out in r:
                try: sd = os.read(s_out, 4096)
                except BlockingIOError: sd = None
                except OSError: sd = b""
                if sd == b"": break
                if sd:
                    heard += sd
                    if len(heard) > 4096: break
                    bad = False
                    while b"\n" in heard and not bad:
                        line, heard = heard.split(b"\n", 1)
                        if not ready and line == b"ready":
                            ready = True
                        elif line in probes:
                            del probes[:probes.index(line) + 1]
                            answered = told = now
                            tell(mx, "alive" if linked else "line ok")
                            if not linked:
                                linked = True
                                say("Keys: linked over %s" % host)
                        else: bad = True
                    if bad: break
            if sfd in w and outbuf:
                try: n = os.write(sfd, outbuf)
                except BlockingIOError: n = 0
                except OSError: break
                if n:
                    mid = outbuf[n - 1] != 10
                    del outbuf[:n]
                    if not outbuf: deadline = None
            if sshp.poll() is not None or (mx_done and not outbuf): break
            if stopping and now > stop_deadline: break
        if stopping or ending.is_set(): result = "stopped"
        elif mx_done: result = "mxdead"
        else: result = "ended" if linked else "noline"
    finally:
        # The Mac's keyboard first, then the cleaning up.
        if linked and mx.poll() is None and not mx_done:
            tell(mx, "line gone")
            idle(ending, mx, 0.05)  # release a writer blocked by backpressure, discarding the old line
        close_stream(sshp.stdin)
        try: sshp.wait(1.0)
        except subprocess.TimeoutExpired:
            stop_process(sshp, timeout=0.5)
        close_stream(sshp.stdout)
        close_stream(sshp.stderr)
    return result


def serve(ending, exe, hosts=None, reach=None, say=print):
    hosts = hosts or link.HOSTS
    reach = reach or link.reachable
    waits = link.WAITS
    tries, told = 0, None
    mx, starts = None, []
    try:
        while not ending.is_set():
            if mx is not None and mx.poll() is not None:
                rc = mx.returncode
                stop_process(mx, timeout=0.2)
                mx = None
                if rc: release(exe)                    # it ended hard: the pointer first
                if rc == 3:                            # no permission: trying again would not help
                    say("Keys: macOS does not let us have the keys and the mouse (Accessibility permission). Stopped.")
                    return 3
            if mx is None:
                t = time.monotonic()
                starts = [s for s in starts if t - s < 30] + [t]
                if len(starts) > 5:
                    say("Keys: the Mac half keeps ending; stopping.")
                    return 1
                mx = start_mackeys(exe)
            host = None
            for h in hosts:
                if ending.is_set(): break
                if reach(h): host = h; break
            if host is None:
                if told != "wait":
                    told = "wait"
                    say("Keys: no Kindle, trying again.")
                idle(ending, mx, waits[min(tries, len(waits) - 1)])
                tries += 1
                continue
            res = run_once(host, mx, ending, say)
            if res == "stopped" or ending.is_set(): break
            if res == "mxdead":
                try: mx.wait(1.0)
                except subprocess.TimeoutExpired: pass
                continue
            if told != "down":
                told = "down"
                say("Keys: the line ended, trying again.")
            if res == "ended": tries = 0
            idle(ending, mx, waits[min(tries, len(waits) - 1)])
            if res != "ended": tries += 1
    finally:
        if mx is not None:
            if mx.poll() is None:
                try: mx.terminate()
                except OSError: pass
            stop_process(mx, timeout=1.5)
        release(exe)
    return 0


def main():
    ending = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGTSTP):
        signal.signal(s, lambda *a: ending.set())
    try:
        exe = build()
    except (RuntimeError, OSError) as e:
        print("Error: %s" % e, file=sys.stderr)
        return 1
    os.makedirs(RUN, 0o700, exist_ok=True)
    os.chmod(RUN, 0o700)
    lock = open(LOCK, "w")
    try:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: sys.exit("alpine keys is already running.")
        if ending.is_set(): return 0
        return serve(ending, exe)
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
