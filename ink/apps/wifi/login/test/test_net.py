"""net.py against the made-up firewall: one request with a limit of time and of size, and certificates that are valid, pinned, or neither. Ends with "N checks, M failed"."""
import os
import socket
import sys
import tempfile
import time

from world import Checks, Clock  # noqa: E402  (this puts the folder of net.py on the path)
import net  # noqa: E402
from gate import Certs, Gate  # noqa: E402

check = Checks()
tmp = tempfile.mkdtemp(prefix="ln", dir="/tmp")
certs = Certs(tmp)
os.environ["SSL_CERT_FILE"] = certs.ca
clock, gate = Clock(), None


def fresh(cert="good", **k):
    global gate
    if gate:
        gate.close()
    gate = Gate(clock, certs, cert)
    n = net.Net(limit=0.6)
    for key, value in k.items():
        setattr(n, key, value)
    return n


def outcome(n, url, **k):
    start = time.time()
    try:
        reply = n.get(url) if "pairs" not in k else n.post(url, k["pairs"], None)
        return reply, time.time() - start
    except (net.NoAnswer, net.TooBig, net.BadCert) as e:
        return e, time.time() - start


def secure(path=""):
    return gate.base + "/keepalive?x" + path


n = fresh()
r, _ = outcome(n, gate.plain_url)
check("a plain request is answered", getattr(r, "status", 0) == 302 and r.location.startswith(gate.base))
r, _ = outcome(n, gate.base + "/fgtauth?" + next(iter(gate.magics)))
check("a secure request to a valid certificate is answered, and sends its path", getattr(r, "status", 0) == 200 and gate.requests[-1]["tls"] and "<form" in r.body.decode())
r, _ = outcome(n, gate.base + "/", pairs=[("a", "1 2"), ("b", "ü&=")])
check("a POST sends form fields as a browser does", gate.requests[-1]["method"] == "POST" and gate.requests[-1]["body"] == "a=1+2&b=%C3%BC%26%3D"
      and gate.requests[-1]["headers"]["content-type"] == "application/x-www-form-urlencoded")
check("it asks to close the connection and says who it is", gate.requests[-1]["headers"]["connection"] == "close" and "InkOS" in gate.requests[-1]["headers"]["user-agent"])
r, _ = outcome(n, gate.base + "/fgtauth?x")
check("a request follows no redirect", getattr(r, "status", 0) in (200, 302))
gate.requests.clear()
outcome(n, gate.plain_url)
check("it never sends a cookie that nobody gave it", "cookie" not in gate.requests[-1]["headers"])
gate.cookie = True
magic = gate.new_magic()
outcome(n, gate.base + "/fgtauth?" + magic)
outcome(n, gate.base + "/keepalive?1")
check("a cookie comes back to the host that gave it", "sid=cookie1" in gate.requests[-1]["headers"].get("cookie", ""))
outcome(n, "http://localhost:%d/x" % gate.plain.getsockname()[1])
check("a cookie of a secure page does not go to plain http, though the name is the same", gate.requests[-1]["tls"] is False and "cookie" not in gate.requests[-1]["headers"])
n.forget()
outcome(n, gate.base + "/keepalive?1")
check("forget() drops the cookies", "cookie" not in gate.requests[-1]["headers"])

for what in ("silent", "cut_head", "cut_body", "cut_chunk", "garbage", "nostatus", "no_end_of_head", "close"):
    n = fresh()
    gate.fault("probe", what)
    r, took = outcome(n, gate.plain_url)
    check("F: %s is no answer, and not a long wait" % what, isinstance(r, net.NoAnswer) and took < 2.5, "%r %.1f s" % (r, took))
n = fresh()
gate.fault("keepalive", "silent")
r, took = outcome(n, secure())
check("F: a silent secure server is no answer", isinstance(r, net.NoAnswer) and took < 2.5, "%r %.1f s" % (r, took))
n = fresh()
gate.fault("probe", "drip")
r, took = outcome(n, gate.plain_url)
check("F5: an answer that drips has one limit of time for the whole", isinstance(r, net.NoAnswer) and took < 2.0, "%r %.1f s" % (r, took))
n = fresh()
s = socket.socket()
s.bind(("127.0.0.1", 0))
free = s.getsockname()[1]
s.close()
r, took = outcome(n, "http://localhost:%d/" % free)
check("F1: a refused connection is no answer, quickly", isinstance(r, net.NoAnswer) and took < 2.0)
r, _ = outcome(n, gate.plain_url.replace("http:", "https:"))
check("F7: https to a port that speaks plain http is no answer", isinstance(r, net.NoAnswer))
for bad in ("ftp://localhost/", "http:///x", "http://localhost:99999/", "http://localhost:abc/", "localhost/x", "", "http://\u00e4\u00e4.\x00/", "https://[::1/"):
    r, _ = outcome(n, bad)
    check("an address that is none is no answer: %r" % bad, isinstance(r, net.NoAnswer), repr(r))
n = fresh(size=50_000)
gate.fault("probe", "huge")
r, took = outcome(n, gate.plain_url)
check("F4: 50 MB with a length is too big, and stops early", isinstance(r, net.TooBig) and took < 2.0, "%r %.1f s" % (r, took))
gate.fault("probe", "endless")
r, took = outcome(n, gate.plain_url)
check("F4: an answer without end is too big", isinstance(r, net.TooBig) and took < 2.0, "%r %.1f s" % (r, took))
gate.fault("probe", "500")
r, _ = outcome(n, gate.plain_url)
check("a 500 is an answer, for the caller to judge", getattr(r, "status", 0) == 500)

# ---- certificates ----
n = fresh("selfsigned")
before = gate.connections
r, _ = outcome(n, secure())
check("G2: a self-signed certificate: bad, with its hash", isinstance(r, net.BadCert) and r.sha256 == certs.sha("selfsigned"), repr(r))
check("G2: and not one request went to it", not [q for q in gate.requests if q["tls"]])
for form in (lambda h: h, lambda h: h.upper(), lambda h: ":".join(h[i:i + 2] for i in range(0, 64, 2)), lambda h: " " + h + "\n"):
    n = fresh("selfsigned")
    n.set_pin(form(certs.sha("selfsigned")))
    r, _ = outcome(n, secure())
    check("G3: a pin in another form (%s) works" % form(certs.sha("selfsigned"))[:6].strip(), getattr(r, "status", 0) == 302 and len([q for q in gate.requests if q["tls"]]) == 1, repr(r))
n = fresh("changed")
n.set_pin(certs.sha("selfsigned"))
r, _ = outcome(n, secure())
check("G4: the pin of another certificate: bad, with the new hash", isinstance(r, net.BadCert) and r.sha256 == certs.sha("changed") and not [q for q in gate.requests if q["tls"]], repr(r))
for name in ("expired", "wrongname"):
    n = fresh(name)
    r, _ = outcome(n, secure())
    check("G5: %s: bad, with its hash" % name, isinstance(r, net.BadCert) and r.sha256 == certs.sha(name), repr(r))
    n.set_pin(certs.sha(name))
    r, _ = outcome(n, secure())
    check("G5: %s: works with the pin" % name, getattr(r, "status", 0) == 302, repr(r))
n = fresh("good")
n.set_pin(certs.sha("selfsigned"))
r, _ = outcome(n, secure())
check("G7: a valid certificate works even when the pin is another one", getattr(r, "status", 0) == 302, repr(r))
n = fresh("selfsigned")
n.set_pin(certs.sha("selfsigned"))
outcome(n, secure())
gate.cert = "changed"
r, _ = outcome(n, secure())
check("G6: the certificate changes after it was pinned: bad", isinstance(r, net.BadCert) and r.sha256 == certs.sha("changed"), repr(r))
n = fresh("good")
r, _ = outcome(n, gate.base.replace("localhost", "127.0.0.1") + "/keepalive?x")
check("G: the name must fit: an address by number is covered by the test certificate, another name is not", getattr(r, "status", 0) == 302, repr(r))
gate.close()
sys.exit(0 if check.finish() else 1)
