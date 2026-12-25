"""The way to the Kindle: one ssh, started here, that makes port 18080 on the Kindle's own side lead to our Unix socket."""
import errno, itertools, os, re, select, shlex, socket, subprocess, tempfile, threading, time

HOSTS = tuple(os.environ.get("ALPINE_WAYS", "kindle-usb kindle kindle-ts").split())   # cable, Wi-Fi, Tailscale; the variable is for tests of one way
ADDRESS = os.path.join(os.environ.get("ALPINE_DIR") or os.path.dirname(os.path.abspath(__file__)), "run", "wifi-address")   # the router gives the Kindle a new address now and then: the last one it told us
PORT = 18080
WAITS = (0.5, 1, 1)                             # seconds before another try; short, so a link is back within 1.5 s of the Kindle waking; the last one again and again
REST, CALM = 10, 20                             # seconds between heartbeats while no app is connected, and so long after the last one went. Each heartbeat wakes the Kindle's radio: five links that beat
                                                # every second, each at its own moment, took 30 of 133 mA, more than the light (measured 25 Dec 2026). All links beat at the same moment of the clock now
BEAT, CABLE = 1, 10                             # seconds between heartbeats while one is, and between looks for a better way: the cable, or Wi-Fi without Tailscale (full-screen video over Tailscale comes up to 0.5 s late)
LATE = 1.5                                      # seconds without the answer to a heartbeat: then another way is made ready. If it is ready before the answer comes, we go there (measured 24 Dec 2026: 12 to 15 s of standstill before)
GRACE, LOOK = 0.3, 1.0                          # seconds a worse way waits for a better one, and the look at one way
OPTIONS = ["-T", "-o", "BatchMode=yes", "-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ConnectTimeout=8",
           "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2", "-o", "LogLevel=ERROR"]   # ssh's own sign of life: only for a line without our heartbeat, which notices much sooner
# On the Kindle: answer each heartbeat. "mine": end the ssh session that had this port before (its number is in the file) and note ours: so a new way is
# logged in while the old one still works, and a dead one does not keep the port. "rest": the next one comes late. After 12 s without a heartbeat (an 8 s weak Wi-Fi stall and some more; 30 s after "rest"), or
# when we close the line, end this ssh session (the shell's parent). Never the main dropbear, or nobody could log in any more.
# `: >` instead of `touch`: no program is started for it, five links a second on a small processor (measured 25 Dec 2026).
HEART = ("f=/run/own/link-%d; m=0; read m < /run/dropbear.pid; ends() { [ \"$1\" -gt 1 ] && [ \"$1\" != \"$m\" ] && kill $1; }; "
         "echo up $(ip -4 addr show wlan0 2>/dev/null | sed -n 's/.*inet \\([0-9.]*\\).*/\\1/p'); t=12; while read -t $t x; do t=12; [ \"$x\" = rest ] && t=30; "
         "if [ \"$x\" = mine ]; then o=0; [ -f $f ] && read o < $f; [ $o = $PPID ] || ends $o; echo $PPID > $f; fi; : > /run/own/mac-link; echo; done; "
         "o=0; [ -f $f ] && read o < $f; [ $o = $PPID ] && rm -f $f; ends $PPID")
# Saving: first under another name, so that nothing half-written is ever seen as a book; never over an existing file.
SAVE = """folder=%s; cd "$folder" || exit 1
part=.alpine-$$.part
cleanup() { [ -n "$part" ] && rm -f "$part"; }
trap cleanup EXIT
trap 'cleanup; exit 129' HUP
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
now=$(date +%%s)
for old in ./.alpine-*.part; do
  [ -f "$old" ] || continue
  [ "$old" = "./$part" ] && continue
  b=${old#./}; b=${b#.alpine-}; b=${b%%.part}
  case "$b" in ""|*[!0-9]*) continue;; esac
  st=$(stat -c %%Y "$old" 2>/dev/null) || st=$(stat -f %%m "$old" 2>/dev/null) || st=
  [ -n "$st" ] && [ $((now - st)) -ge 300 ] && rm -f "$old"
done
cat > "$part" && [ "$(wc -c < "$part")" -eq %d ] || { cleanup; exit 2; }
sync "$part" 2>/dev/null || sync
name=%s; file=$name.epub; i=2
while :; do
  if [ ! -e "./$file" ] && mv -n "$part" "./$file" 2>/dev/null && [ ! -e "$part" ]; then break; fi
  [ $i -gt 999 ] && { cleanup; exit 3; }
  file="$name $i.epub"; i=$((i + 1))
done
part=
sync "$folder" 2>/dev/null || sync
printf '%%s\\n' "$file" """

def save_script(folder, name, size): return SAVE % (shlex.quote(folder), size, shlex.quote(name))


HOME = re.compile(r"(10|172|192)(\.\d{1,3}){3}")   # only an address of a home or campus network
_UNSET = object()


def _home(address):
    return isinstance(address, str) and bool(HOME.fullmatch(address)) and all(int(x) < 256 for x in address.split("."))


def remembered():
    """The Wi-Fi address that the Kindle told last, or None."""
    try: a = open(ADDRESS).read().strip()
    except OSError: return None
    return a if _home(a) else None


def remember(address):
    if not _home(address) or address == remembered(): return
    part = ADDRESS + ".part.%d.%d" % (os.getpid(), threading.get_ident())
    try:
        os.makedirs(os.path.dirname(ADDRESS), exist_ok=True)
        with open(part, "w") as f:
            f.write(address + "\n"); f.flush(); os.fsync(f.fileno())
        os.replace(part, ADDRESS)
    except OSError:
        try: os.unlink(part)
        except OSError: pass   # then ~/.ssh/config is asked, as before


def _ssh_args(host, address=None):
    return [*OPTIONS, *(["-o", "HostName=" + address] if address else []), host]


def _addresses(host):
    """The address to try for a host: the remembered one first, then the ssh config; a bad one never hides the config."""
    if host != "kindle": return (None,)
    a = remembered()
    return (a, None) if a else (None,)


def to(host):
    """The ssh arguments for this host. The address may belong to another device by now: the host key (HostKeyAlias) tells, and ssh refuses."""
    return _ssh_args(host, remembered() if host == "kindle" else None)


def _stop_proc(p, grace=0.3):
    if p.poll() is not None: return
    try: p.terminate()
    except OSError: pass
    try: p.wait(grace)
    except subprocess.TimeoutExpired:
        try: p.kill()
        except OSError: pass
        try: p.wait(1.0)
        except subprocess.TimeoutExpired: pass


def _config(host, address, timeout=5.0, stop=None, spawn=None, release=None):
    args = ["ssh", "-G", *_ssh_args(host, address)[len(OPTIONS):]]
    try:
        p = spawn(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) if spawn else subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError: return None
    if not p: return None
    try:
        deadline = time.monotonic() + timeout
        while p.poll() is None:
            if (stop and stop()) or time.monotonic() > deadline:
                _stop_proc(p); return None
            time.sleep(0.02)
        out = p.stdout.read() or b""
        return dict(l.split(" ", 1) for l in out.decode("utf-8", "replace").splitlines() if " " in l)
    finally:
        try: p.stdout.close()
        except (OSError, AttributeError): pass
        if release: release(p)


def _tcp(host, port, limit, stop=None):
    end = time.monotonic() + limit
    try: infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError: return False
    for family, kind, proto, _, addr in infos:
        left = end - time.monotonic()
        if left <= 0 or (stop and stop()): return False
        s = socket.socket(family, kind, proto)
        try:
            s.setblocking(False)
            err = s.connect_ex(addr)
            if err == 0: return True
            if err not in (errno.EINPROGRESS, errno.EALREADY, errno.EWOULDBLOCK, errno.EAGAIN):
                continue
            while True:
                left = end - time.monotonic()
                if left <= 0 or (stop and stop()): return False
                step = min(0.05, left) if stop else left
                _, w, _ = select.select([], [s], [], step)
                if w:
                    if s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0: return True
                    break
        except OSError: pass
        finally: s.close()
    return False


def _reachable(host, address, limit=2.0, stop=None, spawn=None, release=None):
    config = _config(host, address, stop=stop, spawn=spawn, release=release)
    if not config: return False
    try: return _tcp(config["hostname"], int(config["port"]), limit, stop)
    except (KeyError, ValueError, TypeError): return False


def _ssh_true(host, address, timeout=8.0, stop=None, spawn=None, release=None):
    args = ["ssh", *_ssh_args(host, address), "true"]
    try:
        p = spawn(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) if spawn else subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError: return False
    if not p: return False
    try:
        deadline = time.monotonic() + timeout
        while p.poll() is None:
            if (stop and stop()) or time.monotonic() > deadline:
                _stop_proc(p); return False
            time.sleep(0.02)
        return p.returncode == 0
    finally:
        if release: release(p)


def _parallel_any(cands, check):
    """True when any candidate answers yes; the others are stopped at once."""
    if not cands: return False
    if len(cands) == 1: return check(cands[0], lambda: False)
    cancel, cond, got = threading.Event(), threading.Condition(), {}
    def one(a):
        try: ok = check(a, cancel.is_set)
        except Exception: ok = False
        with cond:
            got[a] = ok
            if ok: cancel.set()
            cond.notify_all()
    ts = [threading.Thread(target=one, args=(a,), daemon=True) for a in cands]
    for t in ts: t.start()
    result = False
    with cond:
        while True:
            if any(got.values()): result = True; break
            if len(got) == len(cands): break
            cond.wait(0.05)
    if result:
        end = time.monotonic() + 0.5
        for t in ts:
            left = end - time.monotonic()
            if left <= 0: break
            t.join(left)
    return result


def reachable(host, limit=2.0):
    """Can port 22 of this host be reached? Only a TCP connect: the Kindle does not answer ping."""
    return _parallel_any(_addresses(host), lambda a, stop: _reachable(host, a, limit, stop=stop))


def works(host):
    """Does ssh get in there? An address can be reached and belong to another device."""
    return _parallel_any(_addresses(host), lambda a, stop: _reachable(host, a, 2.0, stop=stop) and not stop() and _ssh_true(host, a, 8.0, stop=stop))


_numbers = itertools.count(1)


def _room():
    """A folder of ours alone for the sockets by which a running ssh is told to take a port. Short: such a name may have 104 letters."""
    d = os.path.join(tempfile.gettempdir(), "alpine-%d" % os.getuid())
    os.makedirs(d, 0o700, exist_ok=True)
    st = os.lstat(d)
    if st.st_uid != os.getuid() or st.st_mode & 0o077: raise PermissionError("not ours alone: " + d)
    return d


class Link(threading.Thread):
    """Keeps the link up until stop(). busy() tells if an app is connected; changed() is called when `host` changes."""
    def __init__(self, sock, busy=lambda: False, log=print, changed=lambda: None, hosts=HOSTS, port=PORT):
        super().__init__(daemon=True)
        self.sock, self.busy, self.log, self.changed, self.hosts, self.port = sock, busy, log, changed, hosts, port
        self.host, self.p, self.ending, self.up_ms = None, None, threading.Event(), None
        self.told = "nothing yet"
        self._lock, self._all, self._helpers = threading.Lock(), set(), set()

    def _halted(self, cancel=None):
        return self.ending.is_set() or (cancel is not None and cancel.is_set())

    def _spawn(self, args, **kw):
        try: p = subprocess.Popen(args, **kw)
        except OSError: return None
        with self._lock: self._all.add(p)
        if self.ending.is_set():
            _stop_proc(p, 0.1)
            with self._lock: self._all.discard(p)
            return None
        return p

    def _unspawn(self, p):
        with self._lock: self._all.discard(p)

    def _spawn_helper(self, fn, *args):
        box = [None]
        def wrap():
            try: fn(*args)
            finally:
                with self._lock: self._helpers.discard(box[0])
        t = threading.Thread(target=wrap, daemon=True)
        box[0] = t
        with self._lock:
            if self.ending.is_set(): return None
            self._helpers.add(t)
        t.start()
        return t

    def _probe(self, host, address, limit=LOOK, cancel=None):
        stop = lambda: self._halted(cancel)
        return _reachable(host, address, limit, stop=stop, spawn=self._spawn, release=self._unspawn)

    def run(self):
        tries = 0
        while not self.ending.is_set():
            up = self._attempt()
            if up: tries = 0
            if self.ending.wait(WAITS[min(tries, len(WAITS) - 1)]): break
            tries += 1

    def _best_candidate(self, skip=(), stop=None):
        """Look at all ways side by side; a worse answer waits at most GRACE for a better one."""
        cands = []
        for hi, h in enumerate(self.hosts):
            addrs = [a for a in _addresses(h) if (h, a) not in skip]
            for ai, a in enumerate(addrs): cands.append((hi, ai, h, a))
        if not cands: return None
        keys = [(hi, ai) for hi, ai, _, _ in cands]
        cancel, cond, got = threading.Event(), threading.Condition(), {}
        def probe(hi, ai, h, a):
            ok = self._probe(h, a, LOOK, cancel)
            with cond:
                got[(hi, ai)] = ok
                cond.notify_all()
        for hi, ai, h, a in cands: self._spawn_helper(probe, hi, ai, h, a)
        chosen, first = None, None
        try:
            while not self._halted(stop):
                with cond:
                    yes = sorted(k for k, v in got.items() if v)
                    if yes:
                        best = yes[0]
                        if first is None: first = time.monotonic()
                        if not any(k < best and k not in got for k in keys):
                            chosen = (cands[keys.index(best)][2], cands[keys.index(best)][3]); break
                        left = first + GRACE - time.monotonic()
                        if left <= 0:
                            chosen = (cands[keys.index(best)][2], cands[keys.index(best)][3]); break
                        cond.wait(min(left, 0.05))
                    elif len(got) == len(keys):
                        break
                    else:
                        cond.wait(0.05)
        finally:
            cancel.set()
        return chosen

    def _attempt(self):
        skip = set()
        while not self.ending.is_set():
            got = self._best_candidate(skip)
            if not got: return False
            host, address = got
            if self.connect(host, address): return True
            if self.ending.is_set(): return False
            skip.add((host, address))
        return False

    def tell(self, state):   # one line for each change of state; a sleeping Kindle is normal
        if state != self.told: self.told = state; self.log(state)

    def _first_line(self, p, limit, cancel=None):
        fd = p.stdout.fileno()
        buf, end = b"", time.monotonic() + limit
        while not self._halted(cancel):
            left = end - time.monotonic()
            if left <= 0: return None
            try: r, _, _ = select.select([fd], [], [], min(0.05, left))
            except (OSError, ValueError): return None
            if not r: continue
            try: chunk = os.read(fd, 4096)
            except OSError: return None
            if not chunk: return None
            buf += chunk
            if b"\n" in buf: return buf.split(b"\n", 1)[0]
        return None

    def _enter(self, host, address, cancel=None):
        """Logs in there, and no more: the port still belongs to the way that has it. The ssh, or None."""
        path = os.path.join(_room(), "%d-%d" % (os.getpid(), next(_numbers)))
        p = self._spawn(["ssh", "-o", "ControlMaster=yes", "-o", "ControlPath=" + path, *_ssh_args(host, address), HEART % self.port],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)   # its errors name addresses: not for the log
        if not p: return None
        p.way, p.path = host, path
        line = self._first_line(p, 12, cancel)
        said = line.split() if line else []
        if said[:1] != [b"up"]: self._close(p); return None
        remember(b"".join(said[1:2]).decode("ascii", "replace"))
        return p

    def _take(self, p):
        """The port on the Kindle leads to us through this ssh from now on. The one that had it is ended there."""
        try: p.stdin.write(b"mine\n"); p.stdin.flush()
        except (OSError, ValueError): return False
        end = time.monotonic() + 3
        while p.poll() is None and not self.ending.is_set():
            q = self._spawn(["ssh", "-o", "ControlPath=" + p.path, "-O", "forward", "-R", "127.0.0.1:%d:%s" % (self.port, self.sock), p.way],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if not q: return False
            try: done = q.wait(3) == 0
            except subprocess.TimeoutExpired: _stop_proc(q); done = False
            self._unspawn(q)
            if done: return True
            if time.monotonic() > end: return False   # somebody else has the port: a Mac that went away without a word keeps it for 12 s
            time.sleep(0.05)
        return False

    def connect(self, host, address=_UNSET):
        """One link, from start to end, and the ways it moves to meanwhile. True if it was up."""
        began, up = time.monotonic(), False
        if address is _UNSET: address = remembered() if host == "kindle" else None
        p = self._enter(host, address)
        while p and not self.ending.is_set():
            old, self.p = self.p, p
            if not self._take(p): p = None
            if old: self._close(old, 0)
            if not p: break
            up, self.host, self.up_ms = True, p.way, (time.monotonic() - began) * 1e3
            self.tell("link: up over %s (%.0f ms)" % (p.way, self.up_ms)); self.changed()
            p, began = self._hold(p)
        self.end()
        self.host = None; self.tell("link: no Kindle, trying again")
        if up: self.changed()
        return up

    def _hold(self, p):
        """Beats until the line ends or another way is ready: a better one while no app is connected, any other one when this one does not answer.
        (That ssh, when the change began), or (None, 0)."""
        looks, box = None, []   # the look at another way that goes on: (thread, its cancel, is it because this one is silent)
        def seek(silent, cancel):
            hosts = [h for h in self.hosts if h != p.way] if silent else self.hosts[:self.hosts.index(p.way)]
            skip = {(h, a) for h in self.hosts if h not in hosts for a in _addresses(h)}
            while not self._halted(cancel):
                got = self._best_candidate(skip, cancel)
                if not got: return
                q = self._enter(*got, cancel)
                if q: box.append(q); return
                skip.add(got)   # it can be reached, but it is not the Kindle
        now = time.monotonic(); beat, sent, heard, looked, used = 0, now, now, now, now
        try:
            while p.poll() is None and not self.ending.is_set():
                now = time.monotonic()
                if self.busy():
                    if now - used > CALM: beat = 0   # an app has come: is this line still good?
                    used = now
                if now >= beat:
                    rests = now - used > CALM
                    try: p.stdin.write(b"rest\n" if rests else b"\n"); p.stdin.flush()
                    except (OSError, ValueError): break
                    each = REST if rests else BEAT
                    beat = now + each - time.time() % each if each >= 1 else now + each
                    if heard >= sent: sent = now   # the oldest one without an answer counts
                try:
                    if select.select([p.stdout], [], [], 0.05)[0]:
                        if not os.read(p.stdout.fileno(), 4096): break
                        heard = time.monotonic()
                except (OSError, ValueError): break
                now = time.monotonic(); silent = heard < sent and now - sent > LATE
                if looks and looks[2] and not silent: looks[1].set(); looks = None   # it was only a moment of weak Wi-Fi
                if looks and not looks[2] and silent: looks[1].set(); looks = None
                if looks and not looks[0].is_alive() and not box: looks = None
                if box:
                    if silent or (not self.busy() and self.hosts.index(box[0].way) < self.hosts.index(p.way)):   # a worse one was sought while this one was silent: it is not wanted when this one answers again
                        self.log("link: %s, moving to %s" % ("no answer", box[0].way) if silent else "link: %s is there, moving to it" % box[0].way)
                        return box.pop(), now
                    self._close(box.pop()); looks = None
                if not looks and (now - looked >= 1 if silent else p.way != self.hosts[0] and now - looked >= CABLE and not self.busy()):
                    looked, cancel = now, threading.Event()
                    t = self._spawn_helper(seek, silent, cancel)
                    if t: looks = (t, cancel, silent)
            if looks and looks[2]: looks[0].join(3)   # it ended while another way was being made ready
            return (box.pop(), now) if box and not self.ending.is_set() else (None, 0)
        finally:
            if looks:
                looks[1].set(); looks[0].join(0.5)
            for q in box: self._close(q)

    def _close(self, p, wait=1.5):
        """wait: seconds for the far side to end by itself. 0: it does not answer, or it has been told to go."""
        try: p.stdin.close()
        except (OSError, AttributeError): pass
        try: p.wait(wait)   # closing the line ends the far shell, and with it ssh
        except subprocess.TimeoutExpired: _stop_proc(p, 0.5)
        try: p.stdout.close()
        except (OSError, AttributeError): pass
        self._unspawn(p)
        try: os.unlink(p.path)
        except (OSError, AttributeError): pass

    def end(self):
        p, self.p = self.p, None
        if p: self._close(p)

    def _kill_all(self, timeout):
        with self._lock: ps = [p for p in self._all if p.poll() is None]
        for p in ps:
            try: p.terminate()
            except OSError: pass
        end = time.monotonic() + timeout
        for p in ps:
            left = end - time.monotonic()
            if left <= 0: break
            try: p.wait(min(left, 0.1))
            except subprocess.TimeoutExpired: pass
        for p in ps:
            if p.poll() is None:
                try: p.kill()
                except OSError: pass
        for p in ps:
            try: p.wait(0.05)
            except subprocess.TimeoutExpired: pass

    def stop(self):
        deadline = time.monotonic() + 4.7
        left = lambda: max(0.0, deadline - time.monotonic())
        self.ending.set()
        if self.is_alive(): self.join(min(3.2, left()))
        self._kill_all(min(0.4, left()))
        with self._lock: helpers = list(self._helpers)
        for t in helpers:
            if left() <= 0: break
            t.join(min(0.05, left()))
        if self.is_alive(): self.join(min(0.2, left()))
        self._kill_all(min(0.3, left()))
        with self._lock: helpers = list(self._helpers)
        for t in helpers:
            if left() <= 0: break
            t.join(min(0.02, left()))
        self._kill_all(min(0.1, left()))

    def save(self, name, data, folder="/mnt/us/documents"):
        """Puts an EPUB on the Kindle; gives the name it got."""
        host = self.host
        if not host: raise OSError("no link")
        out = subprocess.run(["ssh", *to(host), save_script(folder, name, len(data))], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90)
        if out.returncode or not out.stdout.strip(): raise OSError("the Kindle did not take the file (%d)" % out.returncode)
        return out.stdout.decode().strip()
