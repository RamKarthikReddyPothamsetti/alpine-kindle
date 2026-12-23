"""The pieces a test puts together: a made-up clock, a made-up wpa_supplicant, a made-up firewall, the service, and its files in a temporary folder.
Every connection the service opens is written down, so that a test can say where nothing may ever be sent."""
import json
import os
import select
import socket
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("LOGIN_DIR") or os.path.dirname(HERE))   # LOGIN_DIR: a broken copy that a test must notice
import login  # noqa: E402
from gate import Gate  # noqa: E402

reached = []                                                # (host, port) of every connection the service made
_create = socket.create_connection
socket.create_connection = lambda address, *a, **k: (reached.append(tuple(address)), _create(address, *a, **k))[1]


class Checks:
    def __init__(self):
        self.count = self.failed = 0

    def __call__(self, what, ok, detail=""):
        self.count += 1
        if not ok:
            self.failed += 1
            print("FAILED: %s %s" % (what, detail), flush=True)
        return ok

    def finish(self):
        print("%d checks, %d failed" % (self.count, self.failed))
        return self.failed == 0


class Clock:
    """Time passes only while the service sleeps. `limit` ends a run; `at` schedules a happening."""

    def __init__(self):
        self.m, self.slept, self.offset, self.limit, self.events, self.wakes = 1000.0, 0.0, 1_800_000_000.0 - 1000.0, 1e18, [], []

    def mono(self):
        """The steady clock of the Kindle: it stops while the Kindle sleeps."""
        return self.m

    def real(self):
        """The time the firewall counts: it goes on."""
        return self.m + self.slept

    def wall(self):
        return self.m + self.slept + self.offset

    def sleep(self, seconds):
        """The Kindle sleeps: the wall clock and the firewall's time go on, the steady clock does not."""
        self.slept += seconds

    def at(self, seconds_from_now, action):
        self.events.append((self.m + seconds_from_now, action))

    def jump(self, seconds):
        """The wall clock is set (the network's time, or by hand)."""
        self.offset += seconds

    def wait(self, seconds, fds):
        end = self.m + max(0.0, seconds)
        while True:
            ready = select.select(fds, [], [], 0)[0] if fds else []
            if ready:
                self.wakes.append(self.m)
                return ready
            self.m = max(self.m, min([min(end, self.limit)] + [t for t, _ in self.events]))
            for event in sorted(e for e in self.events if e[0] <= self.m):
                self.events.remove(event)
                event[1]()
            if self.m >= end:
                self.wakes.append(self.m)
                return []
            if self.m >= self.limit:
                return []


class Wpa:
    """The control socket of wpa_supplicant: ATTACH, STATUS, PING; `event` sends what it would send to those attached."""

    def __init__(self, path):
        self.path, self.ssid, self.address, self.state, self.mode = path, "Campus", True, "COMPLETED", "ok"   # ssid as wpa_supplicant prints it
        self.attached, self.commands, self.stopping = set(), [], threading.Event()
        self.open()

    def open(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        if os.path.exists(self.path):
            os.unlink(self.path)
        self.sock.bind(self.path)
        self.sock.settimeout(0.2)
        threading.Thread(target=self.listen, args=(self.sock,), daemon=True).start()

    def listen(self, sock):
        while not self.stopping.is_set():
            try:
                data, who = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            command = data.decode()
            self.commands.append(command)
            reply = {"ATTACH": "OK\n", "PING": "PONG\n", "STATUS": self.status()}.get(command, "FAIL\n")
            if command == "ATTACH":
                self.attached.add(who)
            if self.mode == "silent" or not who:
                continue
            sock.sendto((b"\xff\x00garbage" if self.mode == "garbage" and command == "STATUS" else reply.encode()), who)

    def status(self):
        text = "bssid=02:00:00:00:00:01\nssid=%s\nid=0\nwpa_state=%s\n" % (self.ssid, self.state) if self.state == "COMPLETED" else "wpa_state=%s\n" % self.state
        return text + ("ip_address=10.0.0.7\n" if self.address and self.state == "COMPLETED" else "")

    def event(self, text="CTRL-EVENT-CONNECTED - Connection to 02:00:00:00:00:01 completed [id=0 id_str=]"):
        for who in list(self.attached):
            self.sock.sendto(("<3>" + text).encode(), who)

    def restart(self):
        """wpa_supplicant was started again: nobody is attached, and the old socket is gone."""
        self.sock.close()
        self.attached.clear()
        self.open()

    def stop(self):
        self.stopping.set()
        self.sock.close()
        if os.path.exists(self.path):
            os.unlink(self.path)


class Files(login.Files):
    """The files of the service, and a list of every state it wrote."""

    def __init__(self, *a):
        super().__init__(*a)
        self.history = []

    def state(self, line):
        if not self.history or self.history[-1][1] != line:
            self.history.append((self.clock.mono(), line))
        super().state(line)


class World:
    def __init__(self, certs, **gate_options):
        self.dir = tempfile.mkdtemp(prefix="lg", dir="/tmp")     # short: a socket's address has a limit
        self.clock, self.certs = Clock(), certs
        self.gate = Gate(self.clock, certs)
        for k, v in gate_options.items():
            setattr(self.gate, k, v)
        self.wpa = Wpa(self.dir + "/wpa")
        self.conf = {"on": True, "ssid": "Campus", "user": self.gate.user, "password": self.gate.password, "host": "localhost", "pin": ""}
        self.config, self.state_path, self.log_path = self.dir + "/conf.json", self.dir + "/state", self.dir + "/log"
        self.save()
        self.files = Files(self.config, self.state_path, self.log_path, self.clock)
        self.svc = login.Service(self.files, self.clock, self.wpa.path, [self.gate.plain_url])
        self.svc.net.limit = 1.0                                 # a silent server costs this much real time
        self.alive, self.started, self.stopped = True, False, False
        reached.clear()

    def save(self, **changes):
        """What the Wi-Fi app does: a new file beside the old one, then a rename."""
        self.conf.update(changes)
        with open(self.config + ".tmp", "w") as f:
            json.dump(self.conf, f)
        os.replace(self.config + ".tmp", self.config)

    def run(self, seconds):
        """The service lives for this many seconds of made-up time. False when it ended by itself."""
        if not self.started:
            self.svc.start()
            self.started = True
        self.clock.limit = self.clock.m + seconds
        for _ in range(20000):                                   # a service that never sleeps is a fault
            if not self.alive or self.clock.m >= self.clock.limit:
                break
            self.alive = self.svc.cycle()
        else:
            raise RuntimeError("the service did not sleep")
        if not self.alive and not self.stopped:                  # as login.Service.run does it
            self.svc.stop()
            self.stopped = True
        return self.alive

    def poke(self):
        """What the Wi-Fi app does after it changed something: a datagram to the service."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(b"x", self.state_path + ".wake")
        s.close()

    def restart(self):
        """The service ends and starts again, with the same files."""
        self.svc.stop()
        self.svc = login.Service(self.files, self.clock, self.wpa.path, [self.gate.plain_url])
        self.svc.net.limit = 1.0
        self.svc.start()
        self.alive, self.stopped = True, False

    def state(self):
        return self.files.get(self.state_path).decode().strip()

    def words(self):
        """Every state that was written, in order, without repeats."""
        return [line for _, line in self.files.history]

    def log(self):
        return self.files.get(self.log_path).decode()

    def end(self):
        if self.alive:
            self.svc.stop()
            self.stopped = True
        self.gate.close()
        self.wpa.stop()

    def secrets(self):
        """What must never appear in a file the service writes: his name and password, and the digits that follow a ? in an address."""
        return [self.gate.user, self.gate.password] + sorted(self.gate.magics | self.gate.tokens)
