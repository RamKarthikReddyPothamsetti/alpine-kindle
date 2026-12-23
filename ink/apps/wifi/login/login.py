#!/usr/bin/env python3
"""Keeps one Wi-Fi with a web login page logged in. Read SITUATIONS.md beside this file for what it meets and does.

    python3 login.py --config FILE --state FILE --log FILE [--wpa SOCKET] [--probe URL]...

CONFIG       his settings (JSON: on, ssid, user, password, host, pin). Missing, broken or "on" not true: the service ends.
STATE        one line the Wi-Fi app shows: off away online trying in SECONDS refused N stopped unclear unsafe noanswer badcert SHA256
STATE.now    a file: try now.   STATE.wake  a socket: any datagram means look at the settings and the network now.   STATE.lock  one copy runs.
The address of the keepalive page is as good as a password: it lives in memory only, never in a file or a log.
It sleeps until something happens: the network changes (wpa_supplicant says so), the file or the datagram, the end of the login, or TICK seconds."""
import fcntl
import json
import os
import select
import signal
import socket
import sys
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

import link
import net
import page

TICK = 900              # a look now and then while nothing happens: the server may have ended our login
QUIET = 45              # after waking or a new network the Wi-Fi needs seconds: no "no answer" before that
BLIP = 30               # a first failure may be a blip: it is not said before this
RETRY = 300             # between two tries with a password that was refused
TRIES = 3               # then it stops: his account must not be locked
HOPS = 3                # redirects followed
MARGIN = 600            # the login is renewed this long before its end (a tenth of it, when it is short)
FOUR_HOURS, LEAST, MOST = 4 * 3600, 600, 7 * 86400
SOON = 60               # a renewal due within this long is done now
FLOOR = 1800            # a login that the server ended early is never planned shorter than this
JUMP = 30               # the wall clock differs from the steady one by more than this: the Kindle slept, or the clock was set
PROBES = ["http://connectivitycheck.gstatic.com/generate_204", "http://captive.apple.com/"]
WPA = "/run/wpa_supplicant/wlan0"


class Unsafe(Exception):
    """An address nothing may be sent to."""


class Unclear(Exception):
    """A page that cannot be read."""


class Changed(Exception):
    """The network or the settings changed while we worked."""


class Clock:
    def mono(self):
        return time.monotonic()

    def wall(self):
        return time.time()

    def wait(self, seconds, fds):
        return select.select(fds, [], [], max(0.0, seconds))[0]


class Files:
    """Every write is whole or not at all (a .tmp, then a rename). A write that fails is no reason to stop."""

    def __init__(self, config, state, log, clock):
        self.config, self.state_path, self.log_path, self.clock = config, state, log, clock
        self.shown = self.logged = None

    def get(self, path):
        try:
            with open(path, "rb") as f:
                return f.read(65536)
        except OSError:
            return b""

    def put(self, path, text, mode=0o600):
        try:
            with os.fdopen(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(path + ".tmp", path)
            return True
        except OSError:
            return False

    def drop(self, path):
        try:
            os.unlink(path)
        except OSError:
            pass

    def state(self, line):
        if line != self.shown:
            if not self.put(self.state_path, line + "\n", 0o644):
                self.log("the state can't be written")
            self.shown = line

    def log(self, text):
        """One line, never a secret: only words written in this program, and names of errors."""
        if text == self.logged:
            return
        self.logged = text
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock.wall()))
        try:
            big = os.path.getsize(self.log_path) > 65536
        except OSError:
            big = False
        if big:                                          # keep the newer half, from a line start
            old = self.get(self.log_path)[-32768:]
            self.put(self.log_path, old[old.find(b"\n") + 1:].decode("utf-8", "replace"), 0o644)
        try:
            with open(self.log_path, "a") as f:
                f.write("%s %s\n" % (stamp, text))
        except OSError:
            pass


class Session:
    """The login we made: where its keepalive page and its logout are, how long it was meant to last (`span`), and what the page said last (`left`, read at `seen`)."""

    def __init__(self, keepalive, logout, now, seconds):
        self.keepalive, self.logout, self.login_at, self.clean = keepalive, logout, now, True
        self.span = FOUR_HOURS if seconds is None else max(LEAST, min(MOST, seconds))
        self.left, self.seen = self.span, now

    def read(self, seconds, now):
        self.left, self.seen = max(0, min(MOST, seconds)), now

    def older(self, seconds):
        """The Kindle slept: the server went on counting."""
        self.seen -= seconds
        self.login_at -= seconds

    def margin(self):
        return min(MARGIN, self.span / 10)


class Service:
    def __init__(self, files, clock, wpa=WPA, probes=PROBES):
        self.files, self.clock, self.probes, self.net = files, clock, probes, net.Net()
        self.link, self.inbox = link.Link(wpa, os.path.dirname(os.path.abspath(files.state_path))), None
        self.conf = self.raw = self.session = self.cap = None   # cap: how long the server lets a login live, when it ended one early
        self.tries, self.pause, self.sent, self.refusal = 0, 0.0, False, "unclear"  # refusals in a row; no try before `pause`; the password went out in this round
        self.due, self.quiet, self.down, self.fails = 0.0, 0.0, None, 0
        self.offset = clock.wall() - clock.mono()
        self.wake_path, self.now_path = files.state_path + ".wake", files.state_path + ".now"

    # ---- the loop ----
    def run(self):
        self.start()
        try:
            while self.cycle():
                pass
        finally:
            self.stop()

    def cycle(self):
        """One pass, then sleep until something happens. False when the service is to end."""
        try:
            if not self.step():
                return False
        except Exception as e:                                   # a fault is logged and tried again later; it is never the end of the service
            self.files.log("error %s" % type(e).__name__)
            self.due = self.clock.mono() + 60
        self.clock.wait(max(1.0, self.due - self.clock.mono()), [s for s in (self.inbox, self.link.sock) if s])   # never faster than once a second, whatever goes wrong
        return True

    def stop(self):
        self.files.state("off")
        self.files.log("off")
        self.link.close()
        if self.inbox:
            self.inbox.close()
            self.files.drop(self.wake_path)

    def start(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.files.state_path)), exist_ok=True)
        self.files.drop(self.wake_path)
        try:
            self.inbox = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.inbox.bind(self.wake_path)
            self.inbox.setblocking(False)
        except OSError:                                          # a path too long: the check every TICK seconds still works
            self.inbox = None
        self.quiet = self.clock.mono() + QUIET
        self.files.log("start")

    def step(self):
        """One pass: what happened, then what is due. False when the service is to end."""
        now = self.clock.mono()
        why = self.news()
        if why is None:
            return False
        if not (why or now >= self.due):                         # noise: nothing to do
            return True
        ssid, address = self.link.status()
        if ssid != self.conf.ssid:
            self.say("away")
            self.due = now + (TICK if self.link.sock else 30)  # without wpa_supplicant there is nothing to listen to
        elif not address:
            self.silent()                                        # joined, but the address is not there yet
        else:
            self.work()
        return True

    def news(self):
        """The reasons for a new look, or None when the settings say: off."""
        why, now = set(), self.clock.mono()
        if self.link.events():
            why.add("link")
        try:
            while self.inbox and self.inbox.recv(64):
                pass
        except BlockingIOError:
            pass
        if os.path.exists(self.now_path):
            self.files.drop(self.now_path)
            self.tries, self.pause = 0, 0.0
            why.add("now")
        offset = self.clock.wall() - now
        jump, self.offset = offset - self.offset, offset
        if abs(jump) > JUMP:
            why.add("jump")
            if jump > 0 and self.session:
                self.session.older(jump)
        if why & {"link", "jump"}:
            self.quiet = now + QUIET
            if self.session:
                self.session.clean = False                      # what ends it now is not the server's doing
            self.files.log("the network or the clock changed")
        raw = self.files.get(self.files.config)
        if raw != self.raw:
            self.settings(raw)
            why.add("settings")
        return why if self.conf else None

    def settings(self, raw):
        old, self.raw = self.conf, raw
        try:
            c = json.loads(raw) if len(raw) <= 4096 else None
            values = {k: c.get(k, "") for k in ("ssid", "user", "password", "host", "pin")}
            ok = c.get("on") is True and all(isinstance(v, str) for v in values.values())
        except (ValueError, RecursionError, AttributeError):    # not JSON, not an object, too deep
            ok = False
        self.conf = None
        if not ok:
            return
        self.conf = SimpleNamespace(ssid=link.unescape(values["ssid"].encode()), user=values["user"], password=values["password"],
                                    host=values["host"].lower().rstrip("."), pin=values["pin"])
        self.net.set_pin(self.conf.pin)
        self.tries, self.pause = 0, 0.0                          # he changed something: new tries
        if old and old.host != self.conf.host:
            self.session = None

    # ---- what is to be done ----
    def work(self):
        now = self.clock.mono()
        if self.tries >= TRIES:
            self.say("stopped")
            self.due = now + TICK
            return
        if self.tries and now < self.pause:                      # a refused password is not tried again sooner
            self.say(self.refusal)
            self.due = self.pause
            return
        self.sent = False
        try:
            if self.session and now >= self.act_at():
                self.renew()
            else:
                self.check()
        except net.NoAnswer:
            self.silent()
        except net.BadCert as e:
            self.say("badcert " + e.sha256)
            self.due = now + TICK
        except (Unsafe, Unclear, net.TooBig) as e:
            word = "unsafe" if isinstance(e, Unsafe) else "unclear"
            if self.sent:                                        # the server has seen the password: that is a try
                self.refused(word)
            else:
                self.say(word)
                self.due = now + TICK
        except Changed:
            self.due = now + 1

    def check(self):
        """Asks a plain address: the answer says that we are out, or points to the login page."""
        answer = self.probe()
        if answer.online:
            self.tries, self.pause = 0, 0.0
            if self.session:
                self.say_in()
            else:
                self.say("online")
            return self.rest()
        if self.session and answer.kind in ("go", "form"):
            self.cut_short()
            self.session = None
        self.login(answer)

    def probe(self):
        for url in self.probes:
            try:
                return page.Page(self.net.get(url))
            except net.NoAnswer:
                pass
        raise net.NoAnswer()

    def login(self, start):
        """From the page that sent us on to the keepalive page. The password goes in one POST, after every check."""
        self.say("trying")
        self.net.forget()
        form_page = self.reach(start)
        form = form_page.form
        if not form:
            raise Unclear()
        self.allow(form_page.url)                                # the form came from there, too
        self.allow(form.action)
        if form.method != "post":                                # a GET would put the password in the address
            raise Unsafe()
        self.guard()
        answer = self.net.post(form.action, form.fill(self.conf.user, self.conf.password), form_page.url)
        self.sent = True
        done = self.reach(page.Page(answer))
        if done.kind in ("form", "refused"):
            return self.refused("refused")
        if done.kind != "keepalive":
            raise Unclear()
        self.session = Session(done.url, done.logout if self.safe(done.logout) else None, self.clock.mono(), done.seconds)
        self.tries = 0
        for i in range(3):                                       # the firewall may need a moment before it lets us through
            try:
                if self.probe().online:
                    break
            except net.NoAnswer:                                 # no internet behind the login: the login itself worked
                break
            if i < 2:
                self.clock.wait(2, [])
        else:
            self.say("unclear")
            return self.rest()
        self.say_in()
        self.rest()

    def reach(self, p):
        """Follows what a page says (a redirect, a script, a meta refresh) to a page that says something else."""
        for _ in range(HOPS + 1):
            if p.kind != "go":
                return p
            self.allow(p.go)
            p = self.fetch(p.go, p.url)
        raise Unclear()

    def fetch(self, address, referer):
        """A page that does not answer is asked twice more: after the password, a lost answer would lose the login."""
        for attempt in range(3):
            try:
                return page.Page(self.net.get(address, referer))
            except net.NoAnswer:
                if attempt == 2:
                    raise
                self.clock.wait(2, [])

    def safe(self, address):
        """The password, and every address that belongs to the login, are for one server: https, exactly the name he entered, any port."""
        try:
            u = urlsplit(address)
            host = (u.hostname or "").rstrip(".")
            u.port                                               # raises for a port that is none
        except (ValueError, AttributeError):
            return False
        return u.scheme == "https" and bool(host) and host == self.conf.host

    def allow(self, address):
        if not self.safe(address):
            raise Unsafe()

    def guard(self):
        """Just before the password goes out: still the same Wi-Fi, still the same settings."""
        ssid, address = self.link.status()
        if ssid != self.conf.ssid or not address or self.files.get(self.files.config) != self.raw:
            raise Changed()

    def refused(self, word):
        """The server has seen the password and did not let us in."""
        self.tries += 1
        self.pause = self.due = self.clock.mono() + RETRY
        self.refusal = "stopped" if self.tries >= TRIES else "refused %d" % self.tries if word == "refused" else word
        self.say(self.refusal)

    # ---- the login lasts ----
    def ends(self):
        s = self.session
        return min(s.seen + s.left, s.login_at + self.cap) if self.cap else s.seen + s.left

    def act_at(self):
        return self.ends() - self.session.margin()

    def capped(self):
        s = self.session
        return bool(self.cap) and s.login_at + self.cap < s.seen + s.left

    def rest(self):
        """All is as it should be: the failures are forgotten, and the next look is planned."""
        self.down, self.fails = None, 0
        self.due = self.clock.mono() + TICK
        if self.session:
            self.due = min(self.due, self.act_at())

    def say_in(self):
        self.say("in %d" % (self.clock.wall() + self.ends() - self.clock.mono()))

    def renew(self):
        """Near the end: ask the keepalive page. If its number went up, the page lengthens the login and that is all; if not, log out and in again."""
        s, now = self.session, self.clock.mono()
        if not self.capped():                                    # (a login that the server ends earlier than the page says: no page helps)
            self.allow(s.keepalive)
            kept = page.Page(self.net.get(s.keepalive))
            if kept.kind != "keepalive":                         # it is over already
                return self.lost()
            if kept.seconds is not None:
                s.read(kept.seconds, now)
                if self.act_at() > now + SOON:
                    self.files.log("renewed")
                    self.say_in()
                    return self.rest()
        if s.logout:
            self.net.get(s.logout, s.keepalive)
        self.files.log("logging out to log in again")
        self.lost()

    def lost(self):
        self.session = None
        self.check()

    def cut_short(self):
        """The server ended our login before the end it gave. If nothing else can have ended it, the next ones are planned shorter."""
        s = self.session
        lived = self.clock.mono() - s.login_at - TICK            # it was found out up to TICK seconds late
        if s.clean and FLOOR <= lived < s.seen + s.left - s.login_at:
            self.cap = min(self.cap or lived, lived)
            self.files.log("the server ended the login early")

    # ---- what we say ----
    def say(self, line):
        self.files.state(line)
        self.files.log(line)

    def silent(self):
        """Nothing answered. Right after waking, or at the first failure, that is no news; later the tries get further apart."""
        now = self.clock.mono()
        if self.down is None:
            self.down = now
        if now < max(self.quiet, self.down + BLIP):
            self.due = now + 3
            return
        self.fails += 1
        self.say("noanswer")
        self.due = now + min(300, 5 * 2 ** (self.fails - 1))


def options(argv):
    """The arguments as a dict, or None when one is wrong or one of the three is missing."""
    given, args = {"probe": []}, iter(argv)
    for key in args:
        value = next(args, None)
        if key not in ("--config", "--state", "--log", "--wpa", "--probe") or value is None:
            return None
        if key == "--probe":
            given["probe"].append(value)
        else:
            given[key[2:]] = value
    return given if {"config", "state", "log"} <= given.keys() else None


def main(argv):
    given = options(argv)
    if not given:
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(given["state"])), exist_ok=True)
    lock = os.open(given["state"] + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:                                              # one copy runs
        return 3
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    clock = Clock()
    Service(Files(given["config"], given["state"], given["log"], clock), clock, given.get("wpa", WPA), given["probe"] or PROBES).run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
