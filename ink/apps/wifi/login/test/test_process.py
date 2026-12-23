"""The real program, started as the Wi-Fi app starts it, on the real clock, against the made-up firewall: one copy at a time, the file and the datagram that wake it,
the end by SIGTERM or by the settings, wrong arguments, and what it costs. Ends with "N checks, M failed"."""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time

from world import Checks, Wpa  # noqa: E402  (this puts the folder of login.py on the path)
from gate import Certs, Gate  # noqa: E402

check = Checks()
HERE = os.path.dirname(os.path.abspath(__file__))
LOGIN = os.path.join(os.environ.get("LOGIN_DIR") or os.path.dirname(HERE), "login.py")
tmp = tempfile.mkdtemp(prefix="lp", dir="/tmp")
certs = Certs(tmp)


class RealClock:
    def real(self):
        return time.monotonic()


gate = Gate(RealClock(), certs)
wpa = Wpa(tmp + "/wpa")
config, state, log = tmp + "/conf.json", tmp + "/state", tmp + "/log"
conf = {"on": True, "ssid": "Campus", "user": gate.user, "password": gate.password, "host": "localhost", "pin": ""}


def save(**changes):
    conf.update(changes)
    json.dump(conf, open(config + ".tmp", "w"))
    os.replace(config + ".tmp", config)


def start(*extra):
    args = ["--config", config, "--state", state, "--log", log, "--wpa", wpa.path, "--probe", gate.plain_url] + list(extra)
    return subprocess.Popen([sys.executable, LOGIN] + args, env=dict(os.environ, SSL_CERT_FILE=certs.ca), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def read():
    try:
        return open(state).read().strip()
    except OSError:
        return ""


def until(what, test, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.05)
    return check(what, False)


def poke():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.sendto(b"x", state + ".wake")
    s.close()


def posts():
    return len([r for r in gate.requests if r["step"] == "post"])


save()
first = start()
ok = until("the program logs in by itself", lambda: read().startswith("in "))
check("it logs in by itself, with the password in no argument", ok and gate.password not in subprocess.run(["ps", "-o", "args=", "-p", str(first.pid)], capture_output=True, text=True).stdout)
rss = int(subprocess.run(["ps", "-o", "rss=", "-p", str(first.pid)], capture_output=True, text=True).stdout)
print("NOTE: this Mac: %.1f MB resident" % (rss / 1024))
check("it is small", rss < 80 * 1024, rss)
before = read()
second = start()
code = second.wait(10)
check("J1: a second copy ends with 3 and leaves everything as it is", code == 3 and read() == before and first.poll() is None, (code, read()))
check("it is private: the lock", os.stat(state + ".lock").st_mode & 0o077 == 0, "")

gate.end_session()
open(state + ".now", "w").close()
at = time.time()
poke()
until("J7: 'now' and a datagram: it looks at once and logs in again", lambda: posts() == 2 and read().startswith("in "), 10)
check("J7: at once is within a second or two, and the file is gone", time.time() - at < 5 and not os.path.exists(state + ".now"), time.time() - at)

save(on=False)
poke()
code = None
until("the settings say off: it ends", lambda: first.poll() is not None, 10)
check("it ends with 0, and says off", first.returncode == 0 and read() == "off" and not os.path.exists(state + ".wake"), (first.returncode, read()))

save(on=True)
third = start()
until("it starts again, and finds itself online", lambda: read() in ("online", "trying") or read().startswith("in "))
third.send_signal(signal.SIGTERM)
until("J6: SIGTERM ends it", lambda: third.poll() is not None, 10)
check("J6: with 0, and 'off'", third.returncode == 0 and read() == "off", (third.returncode, read()))
text = open(log).read()
check("the log has no secret", gate.password not in text and not [m for m in gate.magics | gate.tokens if m in text], text[-300:])

for what, args in (("no arguments", []), ("a missing value", ["--config"]), ("an unknown option", ["--config", config, "--state", state, "--log", log, "--frobnicate", "1"]), ("no log", ["--config", config, "--state", state])):
    run = subprocess.run([sys.executable, LOGIN] + args, capture_output=True, timeout=20)
    check("J8: %s: ends with 2" % what, run.returncode == 2, run.returncode)
gate.close()
wpa.stop()
sys.exit(0 if check.finish() else 1)
