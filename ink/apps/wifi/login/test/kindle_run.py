"""Measures the login service on the device it will run on: time, processor and memory of the real program against a made-up firewall that runs beside it.
It needs the four files of the service, gate.py and world.py beside it, and a folder of certificates made elsewhere (good.pem, good.key, ca.pem: this device has no openssl).
    python3 kindle_run.py CERT_FOLDER
Everything lies in a temporary folder; the Wi-Fi is a made-up one (a socket of its own); nothing outside it is read or written."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

from world import Wpa  # noqa: E402
from gate import Certs, Gate  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


class RealClock:
    def real(self):
        return time.monotonic()


def usage(pid):
    """(resident KB, peak KB, processor seconds)"""
    status = dict(line.split(":", 1) for line in open("/proc/%d/status" % pid).read().splitlines() if ":" in line)
    stat = open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()
    ticks = os.sysconf("SC_CLK_TCK")
    return int(status["VmRSS"].split()[0]), int(status["VmHWM"].split()[0]), (int(stat[11]) + int(stat[12])) / ticks


def until(test, seconds=60):
    start = time.time()
    while time.time() - start < seconds:
        if test():
            return time.time() - start
        time.sleep(0.02)
    raise SystemExit("timed out")


certs = Certs.__new__(Certs)
certs.dir = sys.argv[1]
tmp = tempfile.mkdtemp(prefix="lk", dir="/tmp")
gate, wpa = Gate(RealClock(), certs), Wpa(tmp + "/wpa")
config, state = tmp + "/conf.json", tmp + "/state"
json.dump({"on": True, "ssid": "Campus", "user": gate.user, "password": gate.password, "host": "localhost", "pin": ""}, open(config, "w"))
idle = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
time.sleep(1)
print("KINDLE: python3 alone: %d KB resident" % usage(idle.pid)[0])
idle.kill()
service = os.path.join(os.environ.get("LOGIN_DIR") or os.path.dirname(HERE), "login.py")
gate.in_until = time.monotonic() + 3600                                    # first: already online, so that nothing secure is needed
quiet = subprocess.Popen([sys.executable, service, "--config", config, "--state", state, "--log", tmp + "/log", "--wpa", wpa.path, "--probe", gate.plain_url])
until(lambda: os.path.exists(state) and open(state).read().startswith("online"))
time.sleep(1)
rss0, peak0, cpu0 = usage(quiet.pid)
print("KINDLE: online at the start (a look at the plain address only): %.2f s of processor, %d KB resident" % (cpu0, rss0))
quiet.send_signal(signal.SIGTERM)
quiet.wait(10)
gate.in_until = None
start = time.time()
run = subprocess.Popen(["nice", "-n", "19", sys.executable, service, "--config", config, "--state", state, "--log", tmp + "/log", "--wpa", wpa.path, "--probe", gate.plain_url],
                       env=dict(os.environ, SSL_CERT_FILE=certs.dir + "/ca.pem"))
took = until(lambda: open(state).read().startswith("in ") if os.path.exists(state) else False)
rss, peak, cpu = usage(run.pid)
print("KINDLE: first login, from the start of the program to 'in': %.2f s, %.2f s of processor, %d KB resident, %d KB at most" % (took, cpu, rss, peak))
time.sleep(5)
rss2, peak2, cpu2 = usage(run.pid)
print("KINDLE: five seconds idle: %.2f s of processor, %d KB resident" % (cpu2 - cpu, rss2))
gate.end_session()
open(state + ".now", "w").close()
import socket  # noqa: E402
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
before, t0 = len([r for r in gate.requests if r["step"] == "post"]), time.time()
s.sendto(b"x", state + ".wake")
took = until(lambda: len([r for r in gate.requests if r["step"] == "post"]) > before and open(state).read().startswith("in "))
time.sleep(0.5)
rss3, peak3, cpu3 = usage(run.pid)
print("KINDLE: a second login (asked by the file and the datagram): %.2f s from the datagram to 'in', %.2f s of processor, %d KB resident, %d KB at most" % (took, cpu3 - cpu2, rss3, peak3))
run.send_signal(signal.SIGTERM)
run.wait(10)
print("KINDLE: ended with %d, state '%s'" % (run.returncode, open(state).read().strip()))
gate.close()
wpa.stop()
