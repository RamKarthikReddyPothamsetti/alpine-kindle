"""Finds the way to the Kindle and opens it: `ssh -W` ties its own input and output to the Kindle's port on 127.0.0.1, so no port opens anywhere, no key is
needed that is not there today, and when ssh ends the line ends. A thread of its own, because ssh and name lookups can take seconds."""
import ipaddress, os, queue, socket, subprocess, threading, time

PORT = 18099
WAYS = "kindle-usb kindle* kindle-ts"           # best first; names in ~/.ssh/config. *: its address changes, the last one the Kindle told us is tried too
LOOK, GRACE = 1.0, .3                           # s: a look at one way, and how long a worse one that answered waits for a better one
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ConnectTimeout=8", "-o", "LogLevel=ERROR"]


class Road(threading.Thread):
    """ask(limit): look for a way better than number `limit` (None: any). The answer comes into `found` as (number, socket, process) or None, and wake() is called."""
    def __init__(self, state, ways, wake, port=PORT):
        super().__init__(daemon=True)
        self.ways, self.wake, self.port, self.memory = ways.split(), wake, port, os.path.join(state, "wifi-address")
        self.asked, self.found, self.asking, self.config = queue.Queue(), queue.Queue(), False, {}
        self.start()

    def ask(self, limit=None, skip=()): self.asking = True; self.asked.put((limit, skip))
    def answer(self):
        try: a = self.found.get_nowait()
        except queue.Empty: return False
        self.asking = False; return a

    def remember(self, packed):
        a = ipaddress.ip_address(packed)
        if not a.is_private or a.is_unspecified or a.is_loopback or a.is_link_local or str(a) == self.remembered(): return
        with open(os.open(self.memory + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: f.write(str(a))
        os.replace(self.memory + ".new", self.memory)
    def remembered(self):
        try: a = ipaddress.ip_address(open(self.memory).read().strip()); return str(a) if a.is_private else None
        except (OSError, ValueError): return None

    def run(self):
        while True:
            limit, skip = self.asked.get()
            try: a = self.look(limit, skip)
            except Exception: a = None          # whatever goes wrong out there, somebody waits for this answer
            self.found.put(a); self.wake()

    def where(self, host):                      # what ~/.ssh/config says, asked once a minute at most
        at, got = self.config.get(host, (0, None))
        if not got or time.monotonic() - at > 60:
            out = subprocess.run(["ssh", "-G", host], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout.decode()
            d = dict(l.split(" ", 1) for l in out.splitlines() if " " in l); got = d["hostname"], int(d["port"]); self.config[host] = time.monotonic(), got
        return got

    def look(self, limit, skip):
        c = []                                  # (rank, host, address or None)
        for i, w in enumerate(self.ways[:limit]):
            if w.endswith("*") and self.remembered(): c.append((i, w[:-1], self.remembered()))
            c.append((i, w.rstrip("*"), None))
        c = [x for x in c if x not in skip]
        if not c: return None
        got, done, change = {}, threading.Event(), threading.Condition()
        def probe(x):
            try:
                if x[1].startswith("tcp:"): host, port = x[1][4:].split(":")
                else: host, port = self.where(x[1])
                socket.create_connection((x[2] or host, int(port)), LOOK).close(); ok = True
            except (OSError, ValueError, KeyError, subprocess.SubprocessError): ok = False
            with change: got[x] = ok; change.notify()
        if len(c) == 1: got[c[0]] = True        # nothing to choose
        else:
            for x in c: threading.Thread(target=probe, args=(x,), daemon=True).start()
        end, first = time.monotonic() + LOOK + 6, None
        with change:
            while len(got) < len(c) and time.monotonic() < end:
                good = [x for x in c if got.get(x)]
                if good:
                    first = first or time.monotonic()
                    if all(x in got for x in c[:c.index(good[0])]) or time.monotonic() - first >= GRACE: break
                change.wait(.05)
            good = [x for x in c if got.get(x)]
        return self.open(good[0]) if good else None

    def open(self, x):
        rank, host, address = x
        if host.startswith("tcp:"):             # for the tests, on this machine
            h, p = host[4:].split(":")
            if h != "127.0.0.1": raise ValueError("only ssh leaves this machine")
            return x, socket.create_connection((h, int(p)), LOOK), None
        ours, its = socket.socketpair()
        try: p = subprocess.Popen(SSH + (["-o", "HostName=" + address] if address else []) + ["-W", "127.0.0.1:%d" % self.port, host], stdin=its, stdout=its, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError: ours.close(); raise
        finally: its.close()
        return x, ours, p


def end(sock, p):
    """Closes a way. ssh ends by itself when its input ends; if it does not, it is told to."""
    sock.close()
    if not p: return
    def wait():
        for kill in (p.terminate, p.kill, lambda: None):
            try: p.wait(2); return
            except subprocess.TimeoutExpired: kill()
    threading.Thread(target=wait, daemon=True).start()
