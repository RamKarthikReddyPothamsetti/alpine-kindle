"""Tests of companion/link.py: fake ssh (as in selftest.links) and a plain echo server, no Chrome, no Kindle."""
import os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
import link

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(os.path.dirname(HERE), ".tmp")
fails = []

def ok(name, value, more=""):
    print("%s  %s%s" % ("ok  " if value else "FAIL", name, "  " + str(more) if more != "" else ""), flush=True)
    if not value: fails.append(name)
    return value

def until(test, limit=8.0, gap=0.02):
    end = time.time() + limit
    while True:
        try: v = test()
        except OSError: v = None
        if v or time.time() > end: return v
        time.sleep(gap)

FAKE_SSH = r'''#!%s -u
import os, re, select, socket, sys, threading, time
home, args = %r, sys.argv[1:]
host = next((a for a in args if a.startswith("kindle")), "")
addr = next((a.split("=", 1)[1] for a in args if a.startswith("HostName=")), None)
key = "addr:" + addr if host == "kindle" and addr else host
def path(kind, k=None):
    return os.path.join(home, "targets", kind + ":" + (key if k is None else k).replace("/", "_"))
def read(kind, default=None):
    try: return open(path(kind)).read().strip()
    except OSError: return default
exists = lambda kind: os.path.exists(path(kind))
pdir = os.path.join(home, "procs"); os.makedirs(pdir, exist_ok=True)
pidfile = os.path.join(pdir, str(os.getpid()))
open(pidfile, "w").write(" ".join(args))
ear = None
try:
    if args[0] == "-G":
        d = read("gdelay")
        if d: time.sleep(float(d))
        port = read("port")
        if not port or port == "free": port = open(os.path.join(home, "freeport")).read().strip()
        print("hostname 127.0.0.1\nport " + port)
        open(os.path.join(home, "asked"), "a").write(" ".join(args) + "\n")
        sys.exit(0)
    open(os.path.join(home, "called"), "a").write(" ".join(args) + "\n")
    if "-O" in args:   # tell the ssh with this ControlPath to take a port: two files stand in for its socket
        way = next(a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")); open(way + ".ask", "w").write(args[args.index("-R") + 1]); end = time.time() + 2
        while time.time() < end and not os.path.exists(way + ".said"): time.sleep(0.005)
        said = open(way + ".said").read() if os.path.exists(way + ".said") else ""; os.path.exists(way + ".said") and os.unlink(way + ".said"); sys.exit(0 if said == "ok" else 255)
    if not exists("on"): sys.exit(255)
    if args[-1] == "true":
        d = read("truelag")
        if d: time.sleep(float(d))
        sys.exit(1 if exists("stranger") else 0)
    if exists("stranger"): sys.exit(255)
    d = read("lag")
    if d: time.sleep(float(d))
    way = next(a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")); port = re.search(r"link-(\d+)", args[-1]).group(1); holder = os.path.join(home, "holder-" + port); sock = None
    told = os.path.join(home, "told")
    print("up", open(told).read().strip() if os.path.exists(told) else "", flush=True)
    def join(a, b):
        try:
            while True:
                x = a.recv(65536)
                while exists("mute"): time.sleep(0.02)   # this way has fallen silent, without a word
                if not x: break
                b.sendall(x)
        except OSError: pass
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            try: s.close()
            except OSError: pass
    def serve():
        while True:
            while exists("mute"): time.sleep(0.02)
            try: a, _ = ear.accept()
            except OSError: break
            try: b = socket.socket(socket.AF_UNIX); b.connect(sock)
            except OSError:
                a.close(); continue
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=join, args=(x, y), daemon=True).start()
    m = re.search(r"\bt=(\d+)", args[-1])
    timeout = float(m.group(1)) if m else 20.0; last = time.time()
    while time.time() - last < timeout:
        if os.path.exists(way + ".ask"):
            time.sleep(0.01); sock = open(way + ".ask").read().split(":", 2)[2]; os.unlink(way + ".ask")
            try: ear = socket.create_server(("127.0.0.1", int(port))); threading.Thread(target=serve, daemon=True).start(); said = "ok"
            except OSError: said = "no"
            open(way + ".new", "w").write(said); os.rename(way + ".new", way + ".said")
        r, _, _ = select.select([0], [], [], 0.01)
        if not r or exists("mute"): continue
        try: chunk = os.read(0, 4096)
        except OSError: break
        if not chunk: break
        last = time.time()
        if b"mine" in chunk:
            try: other = int(open(holder).read()); other != os.getpid() and os.kill(other, 15)
            except (OSError, ValueError): pass
            open(holder, "w").write(str(os.getpid()))
        open(os.path.join(home, "beat"), "a").write("x"); print(flush=True)
finally:
    if ear:
        try: ear.close()
        except OSError: pass
    try: os.unlink(pidfile)
    except OSError: pass
'''


class Echo:
    """A plain echo server on a Unix socket: what the link forwards."""
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX); self.s.bind(path); self.s.listen(8); self.path = path
        threading.Thread(target=self.run, daemon=True).start()
    def run(self):
        while True:
            try: c, _ = self.s.accept()
            except OSError: return
            threading.Thread(target=self.client, args=(c,), daemon=True).start()
    def client(self, c):
        try:
            while True:
                d = c.recv(65536)
                if not d: break
                c.sendall(d)
        except OSError: pass
        finally: c.close()
    def close(self):
        try: self.s.close()
        except OSError: pass


def echo(port, msg=b"ping\n", limit=2.0):
    end = time.time() + limit
    while True:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.4) as s:
                s.sendall(msg); s.settimeout(0.5); got = b""
                while len(got) < len(msg):
                    d = s.recv(4096)
                    if not d: break
                    got += d
                return got == msg
        except OSError:
            if time.time() > end: return False
            time.sleep(0.02)


def free_ports(n):
    ss = [socket.create_server(("127.0.0.1", 0)) for _ in range(n)]
    ports = [s.getsockname()[1] for s in ss]
    for s in ss: s.close()
    return ports


class Env:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="link-", dir=TMP)
        self.home = os.path.join(self.dir, "home")
        os.makedirs(os.path.join(self.home, "targets"))
        self.bin = os.path.join(self.dir, "bin"); os.makedirs(self.bin)
        self.ssh = os.path.join(self.bin, "ssh")
        with open(self.ssh, "w") as f: f.write(FAKE_SSH % (sys.executable, self.home))
        os.chmod(self.ssh, 0o755)
        self.old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = self.bin + ":" + self.old_path
        self.old_addr = link.ADDRESS
        self.addr = os.path.join(self.dir, "run", "wifi-address")
        link.ADDRESS = self.addr
        self.door = socket.create_server(("127.0.0.1", 0))
        self.door_port = self.door.getsockname()[1]
        threading.Thread(target=self.drain, daemon=True).start()
        dead = socket.create_server(("127.0.0.1", 0)); self.free_port = dead.getsockname()[1]; dead.close()
        with open(os.path.join(self.home, "freeport"), "w") as f: f.write(str(self.free_port))
        self.offs = []

    def drain(self):
        while True:
            try: c, _ = self.door.accept(); c.close()
            except OSError: return

    def path(self, kind, key):
        return os.path.join(self.home, "targets", kind + ":" + key.replace("/", "_"))

    def put(self, kind, key, value):
        p = self.path(kind, key)
        if value is None:
            try: os.unlink(p)
            except OSError: pass
        else:
            with open(p, "w") as f: f.write(str(value))

    def on(self, key, yes=True, port=None, stranger=False, gdelay=None, lag=None, truelag=None, mute=False):
        self.put("port", key, port if port is not None else (self.door_port if yes else self.free_port))
        self.put("on", key, "1" if yes else None)
        self.put("stranger", key, "1" if stranger else None)
        self.put("gdelay", key, gdelay)
        self.put("lag", key, lag)
        self.put("truelag", key, truelag)
        self.put("mute", key, "1" if mute else None)

    def off_all(self):
        for p in os.listdir(os.path.join(self.home, "targets")):
            if p.startswith("on:"): os.unlink(os.path.join(self.home, "targets", p))

    def forget(self):
        try: os.unlink(self.addr)
        except OSError: pass

    def told(self, text):
        with open(os.path.join(self.home, "told"), "w") as f: f.write(text)

    def called(self):
        try: return open(os.path.join(self.home, "called")).read().splitlines()
        except OSError: return []

    def asked(self):
        try: return open(os.path.join(self.home, "asked")).read().splitlines()
        except OSError: return []

    def beats(self):
        try: return os.path.getsize(os.path.join(self.home, "beat"))
        except OSError: return 0

    def live(self, contains=None):
        d = os.path.join(self.home, "procs"); out = []
        try: names = os.listdir(d)
        except OSError: return out
        for n in names:
            p = os.path.join(d, n)
            try: pid = int(n); cmd = open(p).read()
            except (OSError, ValueError): continue
            if contains is not None and contains not in cmd: continue
            try: os.kill(pid, 0)
            except OSError:
                try: os.unlink(p)
                except OSError: pass
                continue
            out.append((pid, cmd))
        return out

    def kill(self, pid):
        try: os.kill(pid, signal.SIGKILL)
        except OSError: pass

    def close(self):
        for pid, _ in self.live(): self.kill(pid)
        link.ADDRESS = self.old_addr
        os.environ["PATH"] = self.old_path
        try: self.door.close()
        except OSError: pass
        # put permissions back before removal
        try: os.chmod(os.path.dirname(self.addr), 0o755)
        except OSError: pass
        try: os.chmod(os.path.join(self.home, "targets"), 0o755)
        except OSError: pass
        shutil.rmtree(self.dir, ignore_errors=True)


def start(sock, port, **kw):
    lk = link.Link(sock, port=port, **kw)
    lk.start()
    return lk


def stopped(env, lk):
    lk.stop()
    return until(lambda: not env.live(), 1.5)


def test_ways(env, echoes):
    env.off_all(); env.forget(); sock = echoes[0].path
    # cable's ssh -G hangs: Tailscale must still be taken after the short grace, not after 2 s
    env.on("kindle-usb", True, gdelay=2.0); env.on("kindle", False); env.on("kindle-ts", True)
    p = free_ports(1)[0]; t = time.time(); lk = start(sock, p)
    ok("only Tailscale reached while cable's config hangs: link up fast", until(lambda: lk.host == "kindle-ts", 2.5))
    dt = time.time() - t
    ok("link up within 1.5 s (plus ssh's own time)", dt < 1.5, "%.2f s" % dt)
    ok("an app talks through it", echo(p, b"tailscale\n"))
    ok("no HostName on the Tailscale way", not any("HostName" in l for l in env.asked() if "kindle-ts" in l))
    ok("stop while a cancelled probe was pending leaves no ssh", stopped(env, lk))

    env.off_all(); env.forget(); env.on("kindle", True)
    p = free_ports(1)[0]; lk = start(sock, p)
    ok("only Wi-Fi: link up", until(lambda: lk.host == "kindle", 2.0) and echo(p, b"wifi\n"))
    ok("no address told: no HostName in ssh's settings", not any("HostName" in l for l in env.called()))
    stopped(env, lk)

    env.off_all(); env.forget(); env.on("kindle-usb", True); env.on("kindle", True); env.on("kindle-ts", True)
    p = free_ports(1)[0]; lk = start(sock, p)
    ok("all three answer: cable wins", until(lambda: lk.host == "kindle-usb", 2.0))
    stopped(env, lk)

    # Wi-Fi answers at once, cable 0.15 s later: wait for the cable (within 0.3 s)
    env.off_all(); env.forget(); env.on("kindle-usb", True, gdelay=0.15); env.on("kindle", True); env.on("kindle-ts", True)
    p = free_ports(1)[0]; lk = start(sock, p)
    ok("cable 0.15 s after Wi-Fi: cable still wins", until(lambda: lk.host == "kindle-usb", 2.0))
    stopped(env, lk)

    # Wi-Fi answers at once, cable 0.8 s later: Wi-Fi is taken after at most 0.3 s more
    env.off_all(); env.forget(); env.on("kindle-usb", True, gdelay=0.8); env.on("kindle", True); env.on("kindle-ts", True)
    p = free_ports(1)[0]; t = time.time(); lk = start(sock, p)
    ok("cable 0.8 s after Wi-Fi: Wi-Fi wins", until(lambda: lk.host == "kindle", 2.0))
    dt = time.time() - t
    ok("and only the 0.3 s grace was waited", dt < 0.7, "%.2f s" % dt)
    ok("stop kills the still-pending better probe", stopped(env, lk))


def test_addresses(env, echoes):
    sock = echoes[0].path
    env.forget()
    ok("no file: no remembered address", link.remembered() is None)
    link.remember("192.168.7.12")
    ok("remembered reads back", link.remembered() == "192.168.7.12")
    with open(link.ADDRESS, "w") as f: f.write("")
    ok("empty file: none", link.remembered() is None)
    link.remember("-oProxyCommand=x")
    ok("an injection is not remembered", link.remembered() is None)
    with open(link.ADDRESS, "w") as f: f.write("192.168.999.1\n")
    ok("an impossible address is not remembered", link.remembered() is None)

    # wrong but valid address: default ssh config still used
    env.off_all(); env.forget(); env.on("kindle", True)
    with open(link.ADDRESS, "w") as f: f.write("192.168.9.9\n")
    p = free_ports(1)[0]; t = time.time(); lk = start(sock, p)
    ok("wrong address: link still comes up over the default", until(lambda: lk.host == "kindle", 2.0) and echo(p, b"wrong\n"))
    dt = time.time() - t
    ok("wrong address is no slower than none", dt < 1.0, "%.2f s" % dt)
    ok("the fallback used no HostName", not any("HostName" in l for l in env.called() if l.endswith(" echo") or "echo up" in l))
    stopped(env, lk)
    ok("reachable/works also fall back past the wrong address", link.reachable("kindle", 1.5) and link.works("kindle"))

    # address belongs to another device (ssh refuses): fall back to the default address
    env.off_all(); env.forget(); env.on("addr:192.168.7.12", True, stranger=True); env.on("kindle", True)
    with open(link.ADDRESS, "w") as f: f.write("192.168.7.12\n")
    p = free_ports(1)[0]; t = time.time(); lk = start(sock, p)
    ok("another device at remembered address: default still works", until(lambda: lk.host == "kindle", 2.5) and echo(p, b"other\n"))
    dt = time.time() - t
    lines = env.called()
    ok("it tried the remembered address, was refused, then used the default",
       any("HostName=192.168.7.12 kindle f=" in l for l in lines) and any("echo up" in l and "HostName=" not in l for l in lines), "%.2f s" % dt)
    ok("refusal fallback is fast", dt < 1.5, "%.2f s" % dt)
    stopped(env, lk)

    # another device and no working default: the link stays on Tailscale instead
    env.off_all(); env.forget(); env.on("addr:192.168.7.12", True, stranger=True); env.on("kindle", False); env.on("kindle-ts", True)
    with open(link.ADDRESS, "w") as f: f.write("192.168.7.12\n")
    p = free_ports(1)[0]; lk = start(sock, p)
    ok("another device at remembered address: link stays on Tailscale", until(lambda: lk.host == "kindle-ts", 2.5))
    stopped(env, lk)

    # read-only file and folder: remembers fail silently, link still works
    env.off_all(); env.forget(); env.on("kindle", False); env.on("kindle-ts", True)
    run = os.path.dirname(link.ADDRESS); os.makedirs(run, exist_ok=True)
    with open(link.ADDRESS, "w") as f: f.write("192.168.9.9\n")
    env.told("192.168.7.55")
    os.chmod(link.ADDRESS, 0o444); os.chmod(run, 0o555)
    try:
        link.remember("192.168.7.66")
        ok("read-only: remember does not raise and keeps the old file", link.remembered() == "192.168.9.9")
        p = free_ports(1)[0]; lk = start(sock, p)
        ok("read-only: link still comes up via Tailscale", until(lambda: lk.host == "kindle-ts", 2.5) and echo(p, b"ro\n"))
        ok("read-only: no .part litter", all(not n.startswith("wifi-address.part") for n in os.listdir(run)))
        stopped(env, lk)
    finally:
        os.chmod(run, 0o755); os.chmod(link.ADDRESS, 0o644)
    env.told("")


def test_wake(env, echoes):
    keep = link.WAITS, link.BEAT, link.CABLE
    try:
        link.WAITS, link.BEAT, link.CABLE = (0.5, 1, 1), 2, 10
        env.off_all(); env.forget(); env.on("kindle-ts", True); env.told("")
        s = re.search(r"ServerAliveInterval=(\d+)", " ".join(link.OPTIONS))
        c = re.search(r"ServerAliveCountMax=(\d+)", " ".join(link.OPTIONS))
        keepalive = int(s.group(1)) * int(c.group(1))
        ok("ssh's own keepalive outlasts the longest pause between two heartbeats and 8 s of weak Wi-Fi", keepalive > link.REST + 8, keepalive)
        h, late = (int(x) for x in re.findall(r"\bt=(\d+)", link.HEART)[-2:])
        ok("heartbeat timeout covers 8 s weak Wi-Fi and frees the port before 20 s", h > link.BEAT + 8 and h < 20, h)
        ok("after \"rest\" it covers the long pause as well", link.REST + 8 < late <= 30, late)
        ok("retry waits bring the link back within 1.5 s after waking", max(link.WAITS) <= 1.0, link.WAITS)
        sock = echoes[0].path; p = free_ports(1)[0]; lk = start(sock, p)
        ok("link up before sleep", until(lambda: lk.host == "kindle-ts", 2.5))
        old = [pid for pid, cmd in env.live("link-%d;" % p)]
        ok("one fake ssh for the link", len(old) == 1, old)
        env.on("kindle-ts", False)
        for pid in old: env.kill(pid)
        ok("the Mac notices the drop", until(lambda: lk.host is None, 3.0))
        time.sleep(3.2)   # tablet asleep, several failed tries
        t = time.time(); env.on("kindle-ts", True)
        ok("after waking the link is back by itself", until(lambda: lk.host == "kindle-ts", 3.0) and echo(p, b"woke\n"))
        dt = time.time() - t
        ok("and within 1.5 s plus ssh's own time", dt < 1.5, "%.2f s" % dt)
        stopped(env, lk)
    finally:
        link.WAITS, link.BEAT, link.CABLE = keep


def test_silent(env, echoes):
    """A way that says nothing any more, though nobody has closed it: the case that costs him seconds."""
    sock = echoes[0].path; keep = link.LATE, link.CABLE
    link.LATE, link.CABLE = 0.4, 0.5
    busy = [True]; log = []
    env.off_all(); env.forget(); env.told(""); env.on("kindle-usb", True); env.on("kindle", True)
    p = free_ports(1)[0]; lk = start(sock, p, log=log.append, busy=lambda: busy[0])
    try:
        ok("the cable first", until(lambda: lk.host == "kindle-usb") and echo(p))
        env.on("kindle-usb", True, mute=True); time.sleep(0.25); env.on("kindle-usb", True); time.sleep(1)
        ok("a short silence changes nothing", lk.host == "kindle-usb" and len(env.live("link-")) == 1 and echo(p), log)
        env.on("kindle-usb", True, mute=True); t = time.time()
        ok("the cable falls silent: Wi-Fi takes over, though an app is connected", until(lambda: lk.host == "kindle", 3) and echo(p), "%.2f s" % (time.time() - t))
        ok("and soon", time.time() - t < link.LATE + link.BEAT + 1, "%.2f s" % (time.time() - t))
        ok("it was never without a way", "link: no Kindle, trying again" not in log, log)
        env.on("kindle-usb", True); time.sleep(1.2); ok("the cable is back: an app is connected, nothing moves", lk.host == "kindle")
        busy[0] = False; ok("without an app it moves back", until(lambda: lk.host == "kindle-usb", 3) and echo(p))
        ok("again without a break", "link: no Kindle, trying again" not in log, log); ok("one ssh is left", until(lambda: len(env.live("link-")) == 1), env.live("link-"))
        n = len(env.called()); env.on("kindle-usb", True, mute=True); env.on("kindle", True, mute=True); env.on("kindle", False); time.sleep(1.5)
        ok("both silent: it holds on to what it has", lk.host == "kindle-usb" and len(env.live("link-")) == 1); env.on("kindle-usb", True)
        ok("and goes on when it answers", until(lambda: echo(p)) and lk.host == "kindle-usb" and len(env.called()) - n <= 3, len(env.called()) - n)
    finally:
        link.LATE, link.CABLE = keep; stopped(env, lk)


def test_several(env, echoes):
    env.off_all(); env.forget(); env.on("kindle-usb", True); env.on("kindle", True); env.on("kindle-ts", True)
    ports = free_ports(4); socks = [Echo(os.path.join(env.dir, "m%d" % i)) for i in range(4)]
    logs = [[] for _ in range(4)]
    links = [start(socks[i].path, ports[i], log=logs[i].append) for i in range(4)]
    try:
        ok("four links at once all come up", until(lambda: all(l.host == "kindle-usb" for l in links), 4.0))
        ok("each forwards its own echo server", all(echo(ports[i], b"link%d\n" % i) for i in range(4)))
        before = []
        for i in range(4):
            pids = [pid for pid, cmd in env.live("link-%d;" % ports[i])]
            before.append(pids)
            ok("link %d had one ssh" % i, len(pids) == 1, pids)
        for i in range(4): env.kill(before[i][0])
        def renewed():
            for i in range(4):
                now = [pid for pid, cmd in env.live("link-%d;" % ports[i])]
                if len(now) != 1 or now == before[i]: return False
            return all(l.host == "kindle-usb" for l in links)
        ok("after an abrupt drop all four are back, each with a new ssh", until(renewed, 4.0))
        ok("and all four echo again", all(echo(ports[i], b"again%d\n" % i) for i in range(4)))
        env.off_all()
        for i in range(4):
            for pid, cmd in env.live("link-%d;" % ports[i]): env.kill(pid)
        ok("all four see the Tablet gone", until(lambda: all(l.host is None for l in links), 3.0))
        ok("their ssh processes are reaped", until(lambda: not env.live(), 2.0))
        def can_bind(p):
            s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try: s.bind(("127.0.0.1", p)); return True
            except OSError: return False
            finally: s.close()
        ok("no port stays taken on the tablet's side", all(can_bind(p) for p in ports), ports)
        env.on("kindle-usb", True); env.on("kindle", True); env.on("kindle-ts", True)
        ok("all four come back when the tablet is there again", until(lambda: all(l.host == "kindle-usb" for l in links), 4.0))
        ok("all four echo after return", all(echo(ports[i], b"return%d\n" % i) for i in range(4)))
    finally:
        for l in links: l.stop()
        for s in socks: s.close()
        ok("after stop no fake ssh of the four remains", until(lambda: not env.live(), 2.0))

    # a busy port (dead session still holding it): ssh refuses, the next try waits and succeeds later
    env.off_all(); env.forget(); env.on("kindle-ts", True)
    p = free_ports(1)[0]; blocker = socket.create_server(("127.0.0.1", p)); sock = Echo(os.path.join(env.dir, "sbusy"))
    lk = link.Link(sock.path, port=p, hosts=("kindle-ts",), log=lambda s: None)
    try:
        lk.start(); time.sleep(0.6)
        ok("while the port is taken the link is not up and keeps trying", lk.host is None and lk.is_alive())
        blocker.close(); t = time.time()
        ok("once the old session lets go the next try gets it", until(lambda: lk.host == "kindle-ts", 2.0) and echo(p, b"busy\n"))
        ok("port retry is quick", time.time() - t < 1.5, "%.2f s" % (time.time() - t))
    finally:
        lk.stop(); blocker.close(); sock.close()


def test_stopping(env, echoes):
    sock = echoes[0].path
    def one(name, setup, when):
        env.off_all(); env.forget(); env.told("")
        setup()
        p = free_ports(1)[0]; lk = start(sock, p, log=lambda s: None); when(lk, p)
        t = time.time(); lk.stop(); dt = time.time() - t
        ok("stop in %s: ends within 5 s" % name, dt < 5.0, "%.2f s" % dt)
        ok("stop in %s: no ssh left behind" % name, until(lambda: not env.live(), 1.5), env.live()[:2])
        ok("stop in %s: thread gone" % name, not lk.is_alive())

    one("probing", lambda: env.on("kindle-usb", True, gdelay=5), lambda lk, p: until(lambda: env.live("kindle-usb"), 1.5) and time.sleep(0.1))
    def wait_up_line(lk, p): until(lambda: env.live("127.0.0.1:%d:" % p), 1.5); time.sleep(0.15)
    one("connecting", lambda: env.on("kindle-ts", True, lag=5), wait_up_line)
    def while_up(lk, p): until(lambda: lk.host == "kindle-ts", 2.5)
    one("up", lambda: env.on("kindle-ts", True), while_up)
    one("retry wait", lambda: None, lambda lk, p: time.sleep(0.35))
    def in_works(lk, p):
        env.on("kindle-ts", True); until(lambda: lk.host == "kindle-ts", 2.5)
        env.on("kindle-usb", True, truelag=5)
        until(lambda: env.live("true"), 2.0)
    one("better-way check", lambda: None, in_works)


def test_save_and_remember():
    d = tempfile.mkdtemp(prefix="link-save-", dir=TMP)
    old_path = os.environ.get("PATH", "")
    try:
        folder = os.path.join(d, "docs"); os.makedirs(folder)
        binf = os.path.join(d, "bin"); os.makedirs(binf)
        order = os.path.join(d, "order.log")
        for name, body in (("sync", '#!/bin/sh\nprintf "sync %s\\n" "$*" >> "$TEST_ORDER"\nexit 0\n'),
                           ("mv", '#!/bin/sh\nprintf "mv %s\\n" "$*" >> "$TEST_ORDER"\nexec /bin/mv "$@"\n')):
            q = os.path.join(binf, name)
            with open(q, "w") as f: f.write(body)
            os.chmod(q, 0o755)
        os.environ["PATH"] = binf + ":" + old_path
        with open(os.path.join(folder, "My Book.epub"), "wb") as f: f.write(b"OWNER")
        old = time.time() - 600
        stale = os.path.join(folder, ".alpine-999.part")
        with open(stale, "w") as f: f.write("half")
        os.utime(stale, (old, old))
        user = os.path.join(folder, ".alpine-user.part")
        with open(user, "w") as f: f.write("mine")
        os.utime(user, (old, old))
        env = dict(os.environ, TEST_ORDER=order)
        script = link.save_script(folder, "My Book", 3)
        r = subprocess.run(["/bin/sh", "-c", script], input=b"NEW", stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        ok("save exits 0", r.returncode == 0, r.stderr)
        ok("never overwrites an existing EPUB", open(os.path.join(folder, "My Book.epub"), "rb").read() == b"OWNER")
        ok("saved under the next free name", r.stdout.decode().strip() == "My Book 2.epub" and open(os.path.join(folder, "My Book 2.epub"), "rb").read() == b"NEW", r.stdout)
        with open(order) as f: lines = f.read().splitlines()
        mvs = [i for i, l in enumerate(lines) if l.startswith("mv ") and "My Book 2.epub" in l]
        ok("mv of the saved file seen", bool(mvs), lines)
        if mvs:
            i = mvs[0]
            ok("sync of the part before mv", any(l.startswith("sync ") and ".part" in l for l in lines[:i]), lines)
            ok("sync of the folder after mv", any(l.startswith("sync ") for l in lines[i + 1:]), lines)
        ok("stale .alpine-N.part cleaned", not os.path.exists(stale))
        ok("user .alpine-user.part kept", os.path.exists(user) and open(user).read() == "mine")
        # interrupted save leaves no part
        kill = os.path.join(d, "kill_save")
        with open(kill, "w") as f:
            f.write(r'''#!/usr/bin/env python3
import os, signal, subprocess, sys, time
cmd = sys.argv[-1]
p = subprocess.Popen(["/bin/sh", "-c", cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
p.stdin.write(b"par"); p.stdin.flush(); time.sleep(0.1)
os.killpg(p.pid, signal.SIGINT)
try: out, _ = p.communicate(timeout=2)
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL); out, _ = p.communicate()
sys.stdout.buffer.write(out); sys.stdout.buffer.flush()
sys.exit(p.returncode if p.returncode >= 0 else 128 - p.returncode)
''')
        os.chmod(kill, 0o755)
        kfolder = os.path.join(d, "killed"); os.makedirs(kfolder)
        subprocess.run([kill, link.save_script(kfolder, "Killed", 100)], timeout=10)
        ok("interrupted save leaves no .alpine part", not [n for n in os.listdir(kfolder) if n.startswith(".alpine-")], os.listdir(kfolder))
        # link.remember writes with fsync before replace
        old_addr = link.ADDRESS
        link.ADDRESS = os.path.join(d, "run", "wifi-address")
        calls = []
        orig = os.fsync
        def spy(fd): calls.append(fd); return orig(fd)
        os.fsync = spy
        try: link.remember("192.168.7.12")
        finally: os.fsync = orig
        ok("link.remember fsyncs before replace", bool(calls) and link.remembered() == "192.168.7.12", calls)
        link.ADDRESS = old_addr
    finally:
        os.environ["PATH"] = old_path
        shutil.rmtree(d, ignore_errors=True)


def test_heartbeat():
    # Exercise only the remote read loop, with a private path and no ssh.
    whole = link.HEART % 5; loop = whole[whole.index("t=12; while read"):whole.index("; o=0; [ -f $f ] && read o < $f; [ $o = $PPID ] && rm")]
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        script = 'f=holder; ends() { echo "$1" >> ended; }; ' + loop.replace("/run/own/mac-link", "mac-link")
        with open(os.path.join(d, "holder"), "w") as f: f.write("77\n")
        out = subprocess.run(["bash", "-c", script], input=b"\nmine\nmine\n", stdout=subprocess.PIPE, cwd=d, timeout=3).stdout
        ok("each heartbeat is answered; the port's old session is ended once, and then it is ours", out == b"\n\n\n" and open(os.path.join(d, "ended")).read() == "77\n"
           and open(os.path.join(d, "holder")).read() == "%d\n" % os.getpid(), out)
        for i in range(2):
            p = subprocess.run(["bash", "-c", script], input=b"\n", cwd=d, timeout=3)
            path = os.path.join(d, "mac-link")
            if not ok("heartbeat creates or refreshes the Mac link", not p.returncode and
                      os.path.isfile(path) and os.stat(path).st_mtime > 1): return
            os.utime(path, (1, 1))


def test_answers_again():
    """The way was silent, a worse one has just been made ready, and the good one answers in the same moment: it stays. A better one is taken."""
    class Way:
        def __init__(self, way):
            self.way, (r, self.w) = way, os.pipe(); self.stdout, self.stdin, self.left = os.fdopen(r, "rb", 0), self, 60
        def write(self, b): pass
        def flush(self): pass
        def poll(self): self.left -= 1; return None if self.left > 0 else 0
    def hold(has, other, silent):
        lk, p, q = link.Link("s", hosts=("kindle-usb", "kindle", "kindle-ts"), log=lambda text: None), Way(has), Way(other)
        lk._best_candidate = lambda skip, cancel: (other, None)
        def enter(host, address, cancel):
            if silent: os.write(p.w, b"\n")   # its answer comes now
            return q
        lk._enter, lk._close = enter, lambda q, wait=0: None
        return lk._hold(p)[0]
    keep = link.LATE, link.CABLE
    try:
        link.LATE, link.CABLE = 0.3, 99; got = hold("kindle-usb", "kindle-ts", True); ok("the good way answers again: no move to a worse one", got is None, got and got.way)
        link.LATE, link.CABLE = 99, 0.3; got = hold("kindle-ts", "kindle-usb", False); ok("a better one is taken", got and got.way == "kindle-usb")
    finally: link.LATE, link.CABLE = keep


def main():
    test_answers_again()
    test_heartbeat()
    saved = link.BEAT, link.CABLE, link.WAITS
    link.BEAT, link.CABLE, link.WAITS = 0.2, 0.2, (0.1, 0.2, 0.2)
    env = Env(); e0 = Echo(os.path.join(env.dir, "s0")); echoes = [e0]
    try:
        test_ways(env, echoes)
        test_addresses(env, echoes)
        test_wake(env, echoes)
        test_silent(env, echoes)
        test_several(env, echoes)
        test_stopping(env, echoes)
        test_save_and_remember()
    finally:
        e0.close()
        env.close()
        link.BEAT, link.CABLE, link.WAITS = saved
    print("%s: %d failed%s" % ("FAIL" if fails else "ok", len(fails), (": " + ", ".join(fails)) if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
