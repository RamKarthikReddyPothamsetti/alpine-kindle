#!/usr/bin/env python3
"""Black-box test of campus.py against a local practice firewall."""
import hashlib
import html
import importlib.util
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urljoin, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_USER = "student9f3a"
TEST_PASS = "S3cretPass7b2c"
TEST_SSID = "campus"
TEST_HOST = "portal.example"
OTHER_HOST = "other.example"
RENEW = 17400
EXPIRE = 18000
WAIT_WRONG = 300

ALL_CASES = []
CANDIDATE = None
CERTS = {}
BASE_TMP = None


def wait_until(pred, timeout, interval=0.02):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            v = pred()
        except Exception:
            v = False
        if v:
            return v
        time.sleep(interval)
    try:
        return pred()
    except Exception:
        return False


def atomic_write(path, data):
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(data)
    os.replace(tmp, path)


def make_certs(d):
    os.makedirs(d, exist_ok=True)
    def run(args):
        subprocess.run(["openssl"] + args, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    def key(name):
        return ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                "-nodes", "-keyout", os.path.join(d, name + ".key")]
    subj = lambda cn: ["-subj", "/CN=" + cn]
    ca_key = os.path.join(d, "ca.key")
    ca_cert = os.path.join(d, "ca.pem")
    run(["req", "-x509"] + key("ca") + ["-out", ca_cert, "-days", "365"]
        + subj("Campus Test CA") +
        ["-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign"])
    def leaf(name, cn, san, ca=True, dates=None, selfsigned=False):
        cert = os.path.join(d, name + ".pem")
        keyf = os.path.join(d, name + ".key")
        if selfsigned:
            run(["req", "-x509"] + key(name) + ["-out", cert, "-days", "30"]
                + subj(cn) + ["-addext", "subjectAltName=DNS:" + san])
            return cert, keyf
        csr = os.path.join(d, name + ".csr")
        ext = os.path.join(d, name + ".ext")
        with open(ext, "w") as f:
            f.write("subjectAltName=DNS:%s\nextendedKeyUsage=serverAuth\n"
                    "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n" % san)
        run(["req"] + key(name) + ["-out", csr] + subj(cn)
            + ["-addext", "subjectAltName=DNS:" + san])
        args = ["x509", "-req", "-in", csr, "-CA", ca_cert, "-CAkey", ca_key,
                "-CAcreateserial", "-out", cert]
        if dates:
            args += ["-not_before", dates[0], "-not_after", dates[1]]
        else:
            args += ["-days", "30"]
        args += ["-extfile", ext]
        run(args)
        return cert, keyf
    out = {"ca": (ca_cert, None)}
    out["good"] = leaf("good", TEST_HOST, TEST_HOST)
    out["badname"] = leaf("badname", OTHER_HOST, OTHER_HOST)
    out["expired"] = leaf("expired", TEST_HOST, TEST_HOST,
                          dates=("20200101000000Z", "20200102000000Z"))
    out["self"] = leaf("self", TEST_HOST, TEST_HOST, selfsigned=True)
    certs = {}
    for name, (cert, keyf) in out.items():
        pem_text = open(cert).read()
        der = ssl.PEM_cert_to_DER_cert(pem_text)
        fp = hashlib.sha256(der).hexdigest()
        certs[name] = (cert, keyf, fp)
    return certs


def http_reason(code):
    return {200: "OK", 204: "No Content", 302: "Found", 400: "Bad Request"}.get(code, "OK")


class Listener:
    def __init__(self, label, fw, cert=None):
        self.label = label
        self.fw = fw
        self.is_http = cert is None
        self.port = None
        self.records = []
        self.lock = threading.Lock()
        self.active = set()
        self.alock = threading.Lock()
        self.stopped = False
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(50)
        self.sock.settimeout(0.1)
        self.port = self.sock.getsockname()[1]
        self.ctx = None
        if cert is not None:
            certfile, keyfile, _ = cert
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile, keyfile)
            self.ctx = ctx
        self.thread = threading.Thread(target=self._accept_loop, daemon=True)
        self.thread.start()

    def _add_active(self, s):
        with self.alock:
            self.active.add(s)

    def _del_active(self, s):
        with self.alock:
            self.active.discard(s)

    def _record(self, rec):
        with self.lock:
            self.records.append(rec)

    def snapshot(self):
        with self.lock:
            return list(self.records)

    def _accept_loop(self):
        while not self.stopped:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

    def _handle_conn(self, conn):
        self._add_active(conn)
        cur = conn
        partial = bytearray()
        emitted = False
        try:
            conn.settimeout(10.0)
            if self.ctx is not None:
                try:
                    cur = self.ctx.wrap_socket(conn, server_side=True)
                    self._del_active(conn)
                    self._add_active(cur)
                except Exception as e:
                    self._record({"label": self.label, "time": time.monotonic(),
                                  "raw": b"", "method": None, "tls_error": str(e)})
                    return
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = cur.recv(65536)
                if not chunk:
                    break
                data += chunk
                partial += chunk
                if len(data) > 300000:
                    break
            if b"\r\n\r\n" not in data:
                if data:
                    self._record({"label": self.label, "time": time.monotonic(),
                                  "raw": bytes(partial), "method": None,
                                  "partial": True})
                return
            head, rest = data.split(b"\r\n\r\n", 1)
            lines = head.split(b"\r\n")
            first = lines[0].decode("latin1", "replace")
            parts = first.split(" ")
            method = parts[0] if parts else ""
            target = parts[1] if len(parts) > 1 else "/"
            headers = {}
            for line in lines[1:]:
                if b":" in line:
                    k, v = line.split(b":", 1)
                    headers[k.strip().decode("latin1").lower()] = v.strip().decode("latin1")
            clen = 0
            try:
                clen = max(0, int(headers.get("content-length", "0")))
            except ValueError:
                clen = 0
            body = bytearray(rest)
            while len(body) < clen:
                chunk = cur.recv(min(65536, clen - len(body)))
                if not chunk:
                    break
                body += chunk
                partial += chunk
            raw = head + b"\r\n\r\n" + bytes(body)
            sp = urlsplit(target)
            rec = {"label": self.label, "time": time.monotonic(),
                   "wall": time.time(), "raw": raw, "method": method,
                   "target": target, "path": sp.path or "/", "query": sp.query,
                   "headers": headers, "body": bytes(body)}
            self._record(rec)
            emitted = True
            self.fw.handle(self, rec, cur)
        except Exception:
            if not emitted and partial:
                self._record({"label": self.label, "time": time.monotonic(),
                              "raw": bytes(partial), "method": None,
                              "partial": True})
        finally:
            self._del_active(conn)
            self._del_active(cur)
            for s in (cur, conn):
                try:
                    s.close()
                except Exception:
                    pass

    def stop(self):
        self.stopped = True
        self.fw.stop_event.set()
        try:
            self.sock.close()
        except Exception:
            pass
        with self.alock:
            for s in list(self.active):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                try:
                    s.close()
                except Exception:
                    pass


class Firewall:
    def __init__(self, certs, *, scale, mode="redirect", main_cert="good",
                 form_action=None, custom_fields=False,
                 expected_user=TEST_USER, expected_password=TEST_PASS,
                 issue_token=True, post_behavior="normal", probe_behavior="normal",
                 fgtauth_behavior="form", initially_logged_in=False):
        self.certs = certs
        self.scale = scale
        self.mode = mode
        self.form_action = form_action
        self.custom_fields = custom_fields
        self.expected_user = expected_user
        self.expected_password = expected_password
        self.issue_token = issue_token
        self.post_behavior = post_behavior
        self.post_redirect = None
        self.probe_behavior = probe_behavior
        self.fgtauth_behavior = fgtauth_behavior
        self.MAGIC = secrets.token_hex(16)
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.listeners = []
        self.logged_in = bool(initially_logged_in)
        self.current_token = secrets.token_hex(16) if initially_logged_in else None
        self.expire_sec = EXPIRE / float(scale)
        self.expiry_at = time.monotonic() + self.expire_sec if initially_logged_in else 0
        self.login_count = 0
        self.login_epochs = []
        self.tokens_issued = []
        self.post_count = 0
        self.post_times = []
        self.refused_posts = 0
        self.valid_logout_times = []
        self.logout_requests = 0
        self.huge_sent = 0
        self.huge_total = 8_000_000
        self.http = Listener("http", self, None)
        self.listeners.append(self.http)
        self.https = self._new_listener("https", main_cert)
        self.advert_url = "https://%s:%d/fgtauth?%s" % (
            TEST_HOST, self.https.port, self.MAGIC)
        if custom_fields:
            self.user_field = "user_id"
            self.pass_field = "login_pass"
            self.hidden_fields = {"target_url": "/campus", "magic_value": self.MAGIC}
        else:
            self.user_field = "username"
            self.pass_field = "password"
            self.hidden_fields = {"4Tredir": "/", "magic": self.MAGIC}

    def _new_listener(self, label, cert_key):
        cert = self.certs[cert_key] if cert_key else None
        l = Listener(label, self, cert)
        self.listeners.append(l)
        return l

    def add_https(self, label, cert_key):
        return self._new_listener(label, cert_key)

    def stop(self):
        self.stop_event.set()
        for l in self.listeners:
            l.stop()

    def _origin_for(self, listener):
        if listener.label == "http":
            return "http://%s:%d" % (TEST_HOST, listener.port)
        host = OTHER_HOST if listener.label == "evil" else TEST_HOST
        return "https://%s:%d" % (host, listener.port)

    def _action_for(self, listener):
        if self.form_action is not None:
            return self.form_action
        return self._origin_for(listener) + "/"

    def _expected_action_path(self, listener):
        base = self._origin_for(listener) + "/fgtauth"
        return urlsplit(urljoin(base, self._action_for(listener))).path or "/"

    def _form_html(self, listener):
        action = html.escape(self._action_for(listener), quote=True)
        inputs = []
        for k, v in self.hidden_fields.items():
            inputs.append('<input type="hidden" name="%s" value="%s">' % (
                html.escape(k, quote=True), html.escape(v, quote=True)))
        inputs.append('<input type="text" name="%s" value="">' % self.user_field)
        inputs.append('<input type="password" name="%s" value="">' % self.pass_field)
        return ('<html><body><form action="%s" method="post">%s</form></body></html>'
                % (action, "".join(inputs)))

    def _logged_unlocked(self):
        if self.logged_in and time.monotonic() >= self.expiry_at:
            self.logged_in = False
            self.current_token = None
        return self.logged_in

    def is_logged_in(self):
        with self.lock:
            return self._logged_unlocked()

    def force_logout(self):
        with self.lock:
            self.logged_in = False
            self.current_token = None

    def _all_records(self):
        out = []
        for l in self.listeners:
            out.extend(l.snapshot())
        out.sort(key=lambda r: r["time"])
        return out

    def all_requests(self):
        return [r for r in self._all_records() if r.get("method")]

    def all_raw(self):
        b = bytearray()
        for r in self._all_records():
            b += r.get("raw", b"")
        return bytes(b)

    def _send(self, conn, code, headers, body=b""):
        head = "HTTP/1.1 %d %s\r\n" % (code, http_reason(code))
        for k, v in headers.items():
            head += "%s: %s\r\n" % (k, v)
        if "Content-Length" not in headers:
            head += "Content-Length: %d\r\n" % len(body)
        head += "Connection: close\r\n\r\n"
        try:
            conn.sendall(head.encode("latin1") + body)
        except Exception:
            pass

    def _send_form(self, conn, listener):
        if self.fgtauth_behavior == "binary":
            body = bytes(range(256)) * 16
            self._send(conn, 200, {"Content-Type": "application/octet-stream"}, body)
        else:
            body = self._form_html(listener).encode("utf-8")
            self._send(conn, 200, {"Content-Type": "text/html; charset=utf-8"}, body)

    def _send_advert(self, conn):
        url = self.advert_url
        if self.mode == "redirect":
            self._send(conn, 302, {"Location": url}, b"")
        elif self.mode == "window":
            body = '<html><script>window.location="%s";</script></html>' % url
            self._send(conn, 200, {"Content-Type": "text/html"}, body.encode("utf-8"))
        else:
            body = ('<html><head><meta http-equiv="refresh" content="0; url=%s">'
                    '</head></html>' % html.escape(url, quote=True))
            self._send(conn, 200, {"Content-Type": "text/html"}, body.encode("utf-8"))

    def _send_cut(self, conn):
        try:
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
                         b"Content-Length: 5000\r\nConnection: close\r\n\r\n<html>part")
        except Exception:
            pass

    def _send_huge(self, conn):
        total = self.huge_total
        head = ("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\n"
                "Connection: close\r\n\r\n" % total).encode("latin1")
        sent = 0
        try:
            conn.sendall(head)
            conn.settimeout(0.5)
            chunk = b"A" * 16384
            while sent < total and not self.stop_event.is_set():
                n = min(len(chunk), total - sent)
                conn.sendall(chunk[:n])
                sent += n
        except Exception:
            pass
        self.huge_sent = sent

    def _send_binary(self, conn):
        body = bytes(range(256)) * 16
        self._send(conn, 200, {"Content-Type": "text/html"}, body)

    def _is_login_route(self, listener, rec):
        path = rec["path"]
        if rec["method"] == "POST":
            return True
        if path in ("/fgtauth", "/logout", "/keepalive"):
            return True
        return False

    def _handle_probe(self, listener, rec, conn):
        if self.probe_behavior == "slow_probe":
            if self.stop_event.wait(12.0):
                return
            self._send_advert(conn)
            return
        if self.probe_behavior == "cut_probe":
            self._send_cut(conn)
            return
        if self.probe_behavior == "huge_probe":
            self._send_huge(conn)
            return
        if self.probe_behavior == "binary_probe":
            self._send_binary(conn)
            return
        if self.probe_behavior == "unclear":
            self._send(conn, 200, {"Content-Type": "text/html"}, b"<html>not a portal</html>")
            return
        if self.is_logged_in():
            self._send(conn, 204, {}, b"")
            return
        self._send_advert(conn)

    def _handle_logout(self, listener, rec, conn):
        rawq = rec["query"]
        token = ""
        if "=" in rawq:
            q = parse_qs(rawq)
            vals = []
            for k in ("token", "TOKEN"):
                if k in q:
                    vals = q[k]
                    break
            if not vals:
                vals = next(iter(q.values()), [""])
            token = vals[0] if vals else ""
        else:
            token = rawq
        with self.lock:
            self.logout_requests += 1
            valid = bool(self._logged_unlocked() and token and token == self.current_token)
            if valid:
                self.logged_in = False
                self.current_token = None
                self.valid_logout_times.append(time.time())
            rec["logout_valid"] = valid
        self._send(conn, 200, {"Content-Type": "text/html"}, b"<html>logged out</html>")

    def _handle_post(self, listener, rec, conn, path):
        with self.lock:
            self.post_count += 1
            self.post_times.append(time.time())
        if self.post_behavior == "slow":
            self.stop_event.wait(12.0)
            return
        if self.post_behavior == "redirect_after":
            self._send(conn, 302, {"Location": self.post_redirect}, b"")
            return
        try:
            rawbody = rec["body"].decode("latin1")
            form = parse_qs(rawbody, keep_blank_values=True)
        except Exception:
            form = {}
        def eq(name, val):
            return val in form.get(name, [])
        ok = path == self._expected_action_path(listener)
        for k, v in self.hidden_fields.items():
            if not eq(k, v):
                ok = False
        if not eq(self.user_field, self.expected_user):
            ok = False
        if not eq(self.pass_field, self.expected_password):
            ok = False
        if not ok:
            with self.lock:
                self.refused_posts += 1
            self._send_form(conn, listener)
            return
        token = secrets.token_hex(16)
        with self.lock:
            self.logged_in = True
            self.expiry_at = time.monotonic() + self.expire_sec
            self.login_count += 1
            self.login_epochs.append(time.time())
            if self.issue_token:
                self.current_token = token
                self.tokens_issued.append(token)
                url = "%s/keepalive?%s" % (self._origin_for(listener), token)
            else:
                self.current_token = None
                self.tokens_issued.append(None)
                url = "%s/keepalive" % self._origin_for(listener)
        body = ('<html><script>window.location="%s";</script></html>' % url).encode()
        self._send(conn, 200, {"Content-Type": "text/html"}, body)

    def handle(self, listener, rec, conn):
        method = rec["method"]
        path = rec["path"]
        try:
            if method == "POST":
                self._handle_post(listener, rec, conn, path)
                return
            if listener.is_http and not self._is_login_route(listener, rec):
                self._handle_probe(listener, rec, conn)
                return
            if method == "GET" and path == "/fgtauth":
                self._send_form(conn, listener)
                return
            if method == "GET" and path == "/logout":
                self._handle_logout(listener, rec, conn)
                return
            if method == "GET" and path == "/keepalive":
                self._send(conn, 200, {"Content-Type": "text/plain"}, b"ok")
                return
            self._send(conn, 200, {"Content-Type": "text/html"}, b"<html>other</html>")
        except Exception:
            pass


def leak(blob, secret):
    if isinstance(blob, str):
        blob = blob.encode("utf-8", "ignore")
    s = secret.encode()
    return s in blob or s.lower() in blob.lower()


def process_args(pid):
    try:
        r = subprocess.run(["ps", "-ww", "-o", "args=", "-p", str(pid)],
                           capture_output=True, text=True, timeout=3)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
    except Exception:
        pass
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            return f.read().replace(b"\0", b" ").decode("utf-8", "replace")
    except Exception:
        pass
    try:
        r = subprocess.run(["/usr/bin/pgrep", "-lf", ".*"],
                           capture_output=True, text=True, timeout=3)
        pref = str(pid) + " "
        for ln in r.stdout.splitlines():
            if ln.startswith(pref):
                return ln[len(str(pid)) + 1:] + "\n"
    except Exception:
        pass
    return ""


def parse_in(state):
    m = re.fullmatch(r"in (\d+)", state)
    return int(m.group(1)) if m else None


def line_ok(blob):
    if not blob:
        return False
    lines = blob.splitlines()
    if not lines:
        return False
    for ln in lines:
        if not re.match(rb"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} .+$", ln):
            return False
    return True


class Case:
    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(BASE_TMP, name)
        os.makedirs(self.dir, exist_ok=True)
        self.config = os.path.join(self.dir, "config.json")
        self.state = os.path.join(self.dir, "state")
        self.log = os.path.join(self.dir, "campus.log")
        self.ssid = os.path.join(self.dir, "ssid.txt")
        self.results = []
        self.procs = []
        self.firewalls = []
        atomic_write(self.ssid, TEST_SSID)
        self.write_config()

    def add(self, desc, ok, expected, got):
        self.results.append({"case": self.name, "desc": desc, "ok": bool(ok),
                             "expected": expected, "got": got})
        return bool(ok)

    def write_config(self, **overrides):
        cfg = {"on": True, "ssid": TEST_SSID, "user": TEST_USER,
               "password": TEST_PASS, "host": TEST_HOST, "pin": ""}
        cfg.update(overrides)
        atomic_write(self.config, json.dumps(cfg))

    def write_ssid(self, value):
        atomic_write(self.ssid, value)

    def state_text(self):
        try:
            with open(self.state, "r", encoding="latin-1") as f:
                return f.read().strip()
        except OSError:
            return ""

    def log_text(self):
        try:
            with open(self.log, "rb") as f:
                return f.read()
        except OSError:
            return b""

    def fw(self, **kw):
        fw = Firewall(CERTS, **kw)
        self.firewalls.append(fw)
        return fw

    def spawn(self, fw, *, scale, once, env_extra=None, net_cmd=None,
              probes=None, resolves=None):
        args = [sys.executable, CANDIDATE, "--config", self.config,
                "--state", self.state, "--log", self.log,
                "--net", net_cmd or ("cat " + shlex.quote(self.ssid))]
        for p in (probes or ["http://%s:%d/probe" % (TEST_HOST, fw.http.port)]):
            args += ["--probe", p]
        args += ["--ca", CERTS["ca"][0]]
        for r in (resolves or ["%s=127.0.0.1" % TEST_HOST,
                               "%s=127.0.0.1" % OTHER_HOST]):
            args += ["--resolve", r]
        args += ["--scale", str(scale)]
        if once:
            args.append("--once")
        env = os.environ.copy()
        if env_extra:
            env.update(env_extra)
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=env, cwd=self.dir)
        self.procs.append(proc)
        return proc

    def run_once(self, fw, *, scale, timeout=12.0, env_extra=None, net_cmd=None,
                 probes=None):
        t0 = time.monotonic()
        proc = self.spawn(fw, scale=scale, once=True, env_extra=env_extra,
                          net_cmd=net_cmd, probes=probes)
        timed_out = False
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            out, err = proc.communicate()
        return {"proc": proc, "rc": proc.returncode, "out": out, "err": err,
                "timed_out": timed_out, "elapsed": time.monotonic() - t0}

    def stop(self, proc, timeout=6.0):
        if proc.poll() is None:
            proc.terminate()
        timed_out = False
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            out, err = proc.communicate()
        return {"rc": proc.returncode, "out": out, "err": err,
                "timed_out": timed_out}

    def cleanup(self):
        for p in self.procs:
            try:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.communicate(timeout=1.5)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.communicate()
                else:
                    for s in (p.stdout, p.stderr):
                        try:
                            if s:
                                s.close()
                        except Exception:
                            pass
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        for fw in self.firewalls:
            fw.stop()


def case_reg(name):
    def deco(fn):
        ALL_CASES.append((name, fn))
        return fn
    return deco


# ---------------- happy path and form parsing ----------------

def run_happy(case, mode):
    scale = 5
    fw = case.fw(scale=scale, mode=mode)
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("login posted once", fw.login_count == 1, 1, fw.login_count)
    st = case.state_text()
    until = parse_in(st)
    case.add("state after login", until is not None, "in <epoch>", st)
    if until is not None and fw.login_epochs:
        want = fw.login_epochs[0] + RENEW / float(scale)
        case.add("renewal time in state", abs(until - want) <= 5.0,
                 "about %d" % int(want), until)
    case.add("password sent to portal", leak(fw.all_raw(), TEST_PASS), True, False)
    if fw.tokens_issued and fw.tokens_issued[0]:
        tok = fw.tokens_issued[0]
        case.add("no secret in log", not any(leak(case.log_text(), s)
                for s in (TEST_USER, TEST_PASS, fw.MAGIC, tok)), "no secrets",
                case.log_text()[-300:])


for _nm, _mode in (("happy_redirect", "redirect"),
                   ("happy_window", "window"),
                   ("happy_meta", "meta")):
    def _mk(name, mode):
        def fn(case):
            run_happy(case, mode)
        return fn
    case_reg(_nm)(_mk(_nm, _mode))


@case_reg("changed_form")
def changed_form(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", main_cert="good",
                 form_action="do_login", custom_fields=True)
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("custom form accepted", fw.login_count == 1, 1, fw.login_count)
    posts = [x for x in fw.all_requests() if x["method"] == "POST"]
    case.add("posted to relative action path",
             bool(posts) and posts[-1]["path"] == "/do_login",
             "/do_login", posts[-1]["path"] if posts else None)
    if posts:
        body = posts[-1]["body"].decode("latin1")
        form = parse_qs(body, keep_blank_values=True)
        for k in ("target_url", "magic_value", "user_id", "login_pass"):
            case.add("form field %s sent" % k, k in form, True, sorted(form))
    st = case.state_text()
    case.add("state after login", parse_in(st) is not None, "in <epoch>", st)


@case_reg("already_online")
def already_online(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", initially_logged_in=True)
    r = case.run_once(fw, scale=scale, timeout=10)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("no login when already online", fw.login_count == 0, 0, fw.login_count)
    case.add("state online", case.state_text() == "online", "online", case.state_text())


# ---------------- renewal and expiry ----------------

@case_reg("renew")
def renew(case):
    scale = 800
    fw = case.fw(scale=scale, mode="redirect")
    proc = case.spawn(fw, scale=scale, once=False)
    want_gap = RENEW / float(scale)
    expiry = EXPIRE / float(scale)
    ok = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                    8.0)
    case.add("initial login", ok, True, "login_count=%d state=%r" %
             (fw.login_count, case.state_text()))
    if not ok:
        case.stop(proc)
        return
    st1 = case.state_text()
    u1 = parse_in(st1)
    t1 = fw.login_epochs[0]
    tok1 = fw.tokens_issued[0] if fw.tokens_issued else None
    if u1 is not None:
        case.add("initial UNTIL", abs(u1 - (t1 + want_gap)) <= 2.0,
                 "about %d" % int(t1 + want_gap), u1)
    done = wait_until(lambda: fw.login_count >= 2 and len(fw.valid_logout_times) >= 1,
                      30.0, 0.02)
    case.add("renewal happened", done, True,
             "logins=%d logouts=%d" % (fw.login_count, len(fw.valid_logout_times)))
    if done:
        tlogout = fw.valid_logout_times[0]
        t2 = fw.login_epochs[1]
        gap = tlogout - t1
        case.add("logout near 4h50 scaled", want_gap - 0.8 <= gap <= want_gap + 1.2,
                 "%.2f..%.2f" % (want_gap - 0.8, want_gap + 1.2), round(gap, 2))
        case.add("renewed before old login ends", tlogout < t1 + expiry and t2 < t1 + expiry + 0.05,
                 "before %.2f" % (t1 + expiry), "logout %.2f login %.2f" % (tlogout, t2))
        case.add("login right after logout", 0 <= t2 - tlogout <= 2.0,
                 "0..2 s", round(t2 - tlogout, 3))
        tok2 = fw.tokens_issued[-1]
        case.add("new token", tok2 and tok2 != tok1, "new hex token", tok2)
        reqs = fw.all_requests()
        li = None
        for i, rec in enumerate(reqs):
            if rec["path"] == "/logout" and rec.get("logout_valid"):
                li = i
                break
        between_probe = None
        if li is not None:
            between_probe = False
            for rec in reqs[li + 1:]:
                if rec["label"] == "https" and (rec["method"] == "POST" or rec["path"] == "/fgtauth"):
                    break
                if rec["label"] == "http":
                    between_probe = True
        case.add("no probe between logout and login", li is not None and between_probe is False,
                 "logout then https login without http probe", between_probe)
        wait_until(lambda: (parse_in(case.state_text()) or 0) > (u1 or 0), 2.0)
        st2 = case.state_text()
        u2 = parse_in(st2)
        case.add("state renewed", u2 is not None and u2 > (u1 or 0) and
                 abs(u2 - (t2 + want_gap)) <= 2.0,
                 "new in <epoch> about %d" % int(t2 + want_gap), st2)
    case.stop(proc)


@case_reg("expired_login")
def expired_login(case):
    scale = 1500
    fw = case.fw(scale=scale, mode="redirect", initially_logged_in=True)
    t0 = time.time()
    proc = case.spawn(fw, scale=scale, once=False)
    expiry = EXPIRE / float(scale)
    ok = wait_until(lambda: case.state_text() == "online", 3.0)
    case.add("state online with someone else's login", ok, "online", case.state_text())
    case.add("no login while still valid", fw.login_count == 0, 0, fw.login_count)
    done = wait_until(lambda: fw.login_count >= 1, expiry + 6.0, 0.03)
    case.add("login after old login expired", done, True, "logins=%d" % fw.login_count)
    if done:
        t1 = fw.login_epochs[0]
        case.add("waited for expiry", t1 - t0 >= expiry - 0.6,
                 ">= %.2f s" % (expiry - 0.6), round(t1 - t0, 2))
        case.add("expired login renewed promptly", t1 - t0 <= expiry + 4.0,
                 "<= %.2f s" % (expiry + 4.0), round(t1 - t0, 2))
        wait_until(lambda: parse_in(case.state_text()) is not None, 1.0)
        st = case.state_text()
        u = parse_in(st)
        case.add("state in after expired re-login", u is not None, "in <epoch>", st)
        case.add("no logout with no token", fw.logout_requests == 0, 0, fw.logout_requests)
        leaks = [(r["label"], r["method"]) for r in fw.all_requests()
                 if leak(r["raw"], TEST_PASS)]
        case.add("password only in legitimate POST",
                 bool(leaks) and all(x == ("https", "POST") for x in leaks),
                 "only portal POST", leaks)
    case.stop(proc)


# ---------------- wrong password ----------------

@case_reg("wrong_password")
def wrong_password(case):
    scale = 150
    wait = WAIT_WRONG / float(scale)
    fw = case.fw(scale=scale, mode="redirect")
    case.write_config(password="WrongPass9f3a")
    proc = case.spawn(fw, scale=scale, once=False)
    ok = wait_until(lambda: fw.post_count >= 3, 12.0, 0.03)
    case.add("three tries made", ok, "3", fw.post_count)
    if ok:
        ts = fw.post_times[:3]
        gaps = [ts[i + 1] - ts[i] for i in range(2)]
        case.add("wait between try 1 and 2", wait * 0.85 <= gaps[0] <= wait + 0.9,
                 "%.2f..%.2f s" % (wait * 0.85, wait + 0.9), round(gaps[0], 2))
        case.add("wait between try 2 and 3", wait * 0.85 <= gaps[1] <= wait + 0.9,
                 "%.2f..%.2f s" % (wait * 0.85, wait + 0.9), round(gaps[1], 2))
        got_stopped = wait_until(lambda: case.state_text() == "stopped", 2.0)
        case.add("state stopped after 3 tries", got_stopped, "stopped", case.state_text())
        time.sleep(wait + 0.6)
        case.add("stays stopped without a 4th try", fw.post_count == 3, 3, fw.post_count)
        now_path = case.state + ".now"
        with open(now_path, "w") as f:
            f.write("")
        gone = wait_until(lambda: not os.path.exists(now_path), 2.0, 0.03)
        case.add(".now is deleted", gone, True, os.path.exists(now_path))
        retried = wait_until(lambda: fw.post_count >= 4, 2.0, 0.03)
        case.add(".now ends stopped and tries", retried, 4, fw.post_count)
        if retried:
            wait_until(lambda: case.state_text() == "refused 1", 1.0, 0.02)
            st = case.state_text()
            case.add("state refused 1 after new failure", st == "refused 1",
                     "refused 1", st)
            t_change = time.time()
            case.write_config(password=TEST_PASS)
            ok2 = wait_until(lambda: fw.login_count >= 1, 2.0, 0.03)
            dt = fw.post_times[4] - t_change if len(fw.post_times) > 4 else 99
            case.add("config change triggers immediate try", ok2 and dt <= 1.5,
                     "login within 1.5 s", "ok=%s dt=%.2f" % (ok2, dt))
            case.add("login after config change", fw.login_count == 1, 1, fw.login_count)
            wait_until(lambda: parse_in(case.state_text()) is not None, 1.0)
            st2 = case.state_text()
            case.add("state in after success", parse_in(st2) is not None,
                     "in <epoch>", st2)
    case.stop(proc)


# ---------------- password safety ----------------

@case_reg("login_other_host")
def login_other_host(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect")
    evil = fw.add_https("evil", "badname")
    fw.advert_url = "https://%s:%d/fgtauth?%s" % (OTHER_HOST, evil.port, fw.MAGIC)
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("state unclear", case.state_text() == "unclear", "unclear", case.state_text())
    case.add("password reached nobody else", not leak(fw.all_raw(), TEST_PASS),
             "no password bytes on any server", "found password")
    case.add("no login", fw.login_count == 0, 0, fw.login_count)


@case_reg("login_on_http")
def login_on_http(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect")
    fw.advert_url = "http://%s:%d/fgtauth?%s" % (TEST_HOST, fw.http.port, fw.MAGIC)
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("state unclear", case.state_text() == "unclear", "unclear", case.state_text())
    case.add("password reached nobody else", not leak(fw.all_raw(), TEST_PASS),
             "no password bytes on any server", "found password")
    case.add("no login", fw.login_count == 0, 0, fw.login_count)


@case_reg("redirect_after_post")
def redirect_after_post(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", post_behavior="redirect_after")
    evil = fw.add_https("evil", "badname")
    fw.post_redirect = "https://%s:%d/steal" % (OTHER_HOST, evil.port)
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    portal_posts = [x for x in fw.https.snapshot()
                    if x.get("method") == "POST" and leak(x["raw"], TEST_PASS)]
    case.add("password sent once to portal", len(portal_posts) == 1, 1, len(portal_posts))
    bad = []
    for l in fw.listeners:
        for rec in l.snapshot():
            if leak(rec.get("raw", b""), TEST_PASS):
                if not (l.label == "https" and rec.get("method") == "POST"):
                    bad.append((l.label, rec.get("method"), rec.get("path")))
    case.add("password reached nobody else", not bad,
             "only portal POST has password", bad)
    case.add("state unclear, not logged in", case.state_text() == "unclear",
             "unclear", case.state_text())
    case.add("no login", fw.login_count == 0, 0, fw.login_count)


# ---------------- certificates ----------------

def run_badcert(case, cert_name, pin="", expect_good=False):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", main_cert=cert_name)
    case.write_config(pin=pin)
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    st = case.state_text()
    fp = CERTS[cert_name][2]
    if expect_good:
        case.add("login with matching pin", fw.login_count == 1, 1, fw.login_count)
        case.add("state in", parse_in(st) is not None, "in <epoch>", st)
        case.add("password sent over pinned cert", leak(fw.all_raw(), TEST_PASS), True, False)
    else:
        case.add("state badcert with leaf SHA-256", st == "badcert " + fp,
                 "badcert " + fp, st)
        case.add("nothing sent", not leak(fw.all_raw(), TEST_PASS),
                 "no password bytes", "found password")
        case.add("no login", fw.login_count == 0, 0, fw.login_count)


for _cn in ("badname", "expired", "self"):
    def _mk(cn):
        def fn(case):
            run_badcert(case, cn)
        return fn
    case_reg("badcert_" + _cn)(_mk(_cn))


@case_reg("pin_right")
def pin_right(case):
    run_badcert(case, "self", pin=CERTS["self"][2], expect_good=True)


@case_reg("pin_wrong")
def pin_wrong(case):
    run_badcert(case, "self", pin="1" * 64, expect_good=False)


@case_reg("pin_wrong_system_ca")
def pin_wrong_system_ca(case):
    # The portal cert chains to a trusted CA (the test CA) but is not the pinned cert: the pin must still refuse it.
    run_badcert(case, "good", pin=CERTS["self"][2], expect_good=False)


# ---------------- malformed answers ----------------

@case_reg("slow_probe")
def slow_probe(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", probe_behavior="slow_probe")
    r = case.run_once(fw, scale=scale, timeout=14)
    case.add("exit without hanging", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s elapsed=%.2f" % (r["timed_out"], r["rc"], r["elapsed"]))
    case.add("network timeout obeys 10 s", r["elapsed"] <= 13.0, "<= 13 s", round(r["elapsed"], 2))
    case.add("timeout is noanswer, never a login", case.state_text() == "noanswer",
             "noanswer", case.state_text())
    case.add("no login", fw.login_count == 0, 0, fw.login_count)
    case.add("no password", not leak(fw.all_raw(), TEST_PASS), "none", "password")


@case_reg("slow_post")
def slow_post(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", post_behavior="slow")
    r = case.run_once(fw, scale=scale, timeout=14)
    case.add("exit without hanging", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s elapsed=%.2f" % (r["timed_out"], r["rc"], r["elapsed"]))
    case.add("network timeout obeys 10 s", r["elapsed"] <= 13.0, "<= 13 s", round(r["elapsed"], 2))
    st = case.state_text()
    case.add("timeout is never a login", st not in ("online", "trying") and parse_in(st) is None,
             "noanswer (not in/online)", st)
    case.add("state noanswer", st == "noanswer", "noanswer", st)
    case.add("no login accepted", fw.login_count == 0, 0, fw.login_count)


@case_reg("cut_answer")
def cut_answer(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", probe_behavior="cut_probe")
    r = case.run_once(fw, scale=scale, timeout=6)
    case.add("exit without hanging", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s elapsed=%.2f" % (r["timed_out"], r["rc"], r["elapsed"]))
    case.add("cut answer finishes quickly", r["elapsed"] <= 4.0, "<= 4 s", round(r["elapsed"], 2))
    st = case.state_text()
    case.add("cut answer is unclear or noanswer", st in ("unclear", "noanswer"),
             "unclear or noanswer", st)
    case.add("no login", fw.login_count == 0, 0, fw.login_count)
    case.add("no password", not leak(fw.all_raw(), TEST_PASS), "none", "password")


@case_reg("huge_answer")
def huge_answer(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", probe_behavior="huge_probe")
    r = case.run_once(fw, scale=scale, timeout=6)
    case.add("exit without hanging", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s elapsed=%.2f" % (r["timed_out"], r["rc"], r["elapsed"]))
    case.add("huge answer finishes quickly", r["elapsed"] <= 4.0, "<= 4 s", round(r["elapsed"], 2))
    case.add("read capped at 200 KB", fw.huge_sent < fw.huge_total - 500000,
             "< %d bytes sent" % (fw.huge_total - 500000), fw.huge_sent)
    st = case.state_text()
    case.add("huge answer is unclear or noanswer", st in ("unclear", "noanswer"),
             "unclear or noanswer", st)
    case.add("no login", fw.login_count == 0, 0, fw.login_count)
    case.add("no password", not leak(fw.all_raw(), TEST_PASS), "none", "password")


@case_reg("binary_answer")
def binary_answer(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect", probe_behavior="binary_probe")
    r = case.run_once(fw, scale=scale, timeout=6)
    case.add("exit without hanging", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("binary answer finishes quickly", r["elapsed"] <= 4.0, "<= 4 s", round(r["elapsed"], 2))
    case.add("binary answer is unclear", case.state_text() == "unclear",
             "unclear", case.state_text())
    case.add("no login", fw.login_count == 0, 0, fw.login_count)
    case.add("no password", not leak(fw.all_raw(), TEST_PASS), "none", "password")


@case_reg("probe1_unclear")
def probe1_unclear(case):
    scale = 5
    first = case.fw(scale=scale, mode="redirect", probe_behavior="unclear")
    fw = case.fw(scale=scale, mode="redirect")
    probes = ["http://%s:%d/probe" % (TEST_HOST, first.http.port),
              "http://%s:%d/probe" % (TEST_HOST, fw.http.port)]
    r = case.run_once(fw, scale=scale, timeout=12, probes=probes)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("second probe still tried and logged in", fw.login_count == 1,
             1, fw.login_count)
    case.add("state in after login", parse_in(case.state_text()) is not None,
             "in <epoch>", case.state_text())


@case_reg("sigterm_handler_clean")
def sigterm_handler_clean(case):
    # The signal handler must only ask the main loop to stop; it must not write state/log or exit inside the handler.
    spec = importlib.util.spec_from_file_location("campus_candidate_handler", CANDIDATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    calls = []
    class FakeLogger:
        def log(self, text): calls.append(("log", text))
    class FakeOS:
        def _exit(self, code): calls.append(("exit", code)); raise SystemExit(code)
    old_ws, old_logger, old_os = mod.write_state, mod.LOGGER, mod.os
    try:
        mod.write_state = lambda text: calls.append(("state", text))
        mod.LOGGER = FakeLogger()
        mod.os = FakeOS()
        try:
            mod._on_term(signal.SIGTERM, None)
        except SystemExit:
            pass
        stopped = bool(getattr(mod, "stopping", False))
    finally:
        mod.write_state, mod.LOGGER, mod.os = old_ws, old_logger, old_os
    case.add("handler only sets stopping", calls == [] and stopped,
             "no IO or exit in handler, stopping set", {"calls": calls, "stopping": stopped})


# ---------------- SSID and clock ----------------

@case_reg("wrong_ssid")
def wrong_ssid(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect")
    case.write_ssid("other-wifi")
    r = case.run_once(fw, scale=scale, timeout=8)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("state away", case.state_text() == "away", "away", case.state_text())
    case.add("no network request on wrong SSID", not fw.all_requests(), 0, len(fw.all_requests()))


@case_reg("poll_backoff")
def poll_backoff(case):
    scale = 10
    logp = os.path.join(case.dir, "net.log")
    net = "echo x >> %s; cat %s" % (shlex.quote(logp), shlex.quote(case.ssid))
    fw = case.fw(scale=scale, mode="redirect")
    case.write_ssid("other-wifi")
    proc = case.spawn(fw, scale=scale, once=False, net_cmd=net)
    ok = wait_until(lambda: case.state_text() == "away", 6.0)
    case.add("away state reached", ok, "away", case.state_text())
    open(logp, "w").close()
    time.sleep(4.0)
    n_away = len(open(logp).read().splitlines())
    case.add("away poll backs off", proc.poll() is None and n_away <= 3,
             "<= 3 calls in 4 s", n_away)
    case.stop(proc)
    case.write_ssid(TEST_SSID)
    open(logp, "w").close()
    fw2 = case.fw(scale=scale, mode="redirect", initially_logged_in=True)
    proc = case.spawn(fw2, scale=scale, once=False, net_cmd=net)
    ok2 = wait_until(lambda: case.state_text() == "online", 6.0)
    case.add("online state reached", ok2, "online", case.state_text())
    open(logp, "w").close()
    time.sleep(4.0)
    n_online = len(open(logp).read().splitlines())
    case.add("online poll backs off", proc.poll() is None and n_online <= 3,
             "<= 3 calls in 4 s", n_online)
    case.stop(proc)


@case_reg("sigusr1_wake")
def sigusr1_wake(case):
    scale = 1
    fw = case.fw(scale=scale, mode="redirect")
    case.write_ssid("other-wifi")
    proc = case.spawn(fw, scale=scale, once=False)
    ok = wait_until(lambda: case.state_text() == "away", 6.0)
    case.add("away before signal", ok and proc.poll() is None, "running away",
             "ok=%s poll=%s" % (ok, proc.poll()))
    if ok and proc.poll() is None:
        case.write_ssid(TEST_SSID)
        t0 = time.monotonic()
        proc.send_signal(signal.SIGUSR1)
        joined = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None, 2.5)
        dt = time.monotonic() - t0
        case.add("SIGUSR1 wakes at once and logs in", joined and dt <= 2.5,
                 "login within 2.5 s", "ok=%s dt=%.2f logins=%d state=%r" % (joined, dt, fw.login_count, case.state_text()))
    case.stop(proc)


@case_reg("no_ssid")
def no_ssid(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect")
    case.write_ssid("")
    r = case.run_once(fw, scale=scale, timeout=8)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    case.add("state away with no SSID", case.state_text() == "away",
             "away", case.state_text())
    case.add("no network request with no SSID", not fw.all_requests(), 0, len(fw.all_requests()))


@case_reg("ssid_changes")
def ssid_changes(case):
    scale = 20
    fw = case.fw(scale=scale, mode="redirect")
    case.write_ssid("other-wifi")
    proc = case.spawn(fw, scale=scale, once=False)
    time.sleep(0.8)
    case.add("starts away on other SSID", case.state_text() == "away", "away", case.state_text())
    case.add("no requests while away", not fw.all_requests(), 0, len(fw.all_requests()))
    case.write_ssid(TEST_SSID)
    joined = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                        3.0)
    case.add("logs in right after joining right SSID", joined, True,
             "logins=%d state=%r" % (fw.login_count, case.state_text()))
    case.write_ssid("other2")
    away = wait_until(lambda: case.state_text() == "away", 2.0)
    case.add("goes away when SSID changes", away, "away", case.state_text())
    if away:
        nhttp = len([x for x in fw.all_requests() if x["label"] == "http"])
        nlog = fw.login_count
        time.sleep(1.3)
        nhttp2 = len([x for x in fw.all_requests() if x["label"] == "http"])
        case.add("stops probing while away", nhttp2 == nhttp,
                 nhttp, nhttp2)
        case.add("no login while away", fw.login_count == nlog, nlog, fw.login_count)
    fw.force_logout()
    t_join = time.time()
    case.write_ssid(TEST_SSID)
    rejoined = wait_until(lambda: fw.login_count >= 2 and parse_in(case.state_text()) is not None,
                          3.0)
    dt = time.time() - t_join
    case.add("rejoined SSID triggers immediate probe and login", rejoined and dt <= 3.0,
             "login within 3 s", "ok=%s dt=%.2f logins=%d" % (rejoined, dt, fw.login_count))
    case.stop(proc)


CLOCK_SITECUSTOMIZE = r'''
import os, time
_p = os.environ.get("FAKE_TIME_FILE")
if _p:
    _real_time = time.time
    _real_ns = time.time_ns
    def _off():
        try:
            with open(_p) as f:
                return float(f.read().strip() or 0)
        except Exception:
            return 0.0
    def _time():
        return _real_time() + _off()
    def _time_ns():
        return _real_ns() + int(_off() * 1000000000)
    time.time = _time
    time.time_ns = _time_ns
    try:
        import datetime as _dt
        _Orig = _dt.datetime
        class _FakeDT(_Orig):
            @classmethod
            def now(cls, tz=None):
                return _Orig.now(tz) + _dt.timedelta(seconds=_off())
            @classmethod
            def utcnow(cls):
                return _Orig.utcnow() + _dt.timedelta(seconds=_off())
            @classmethod
            def today(cls):
                return cls.now()
        _dt.datetime = _FakeDT
    except Exception:
        pass
'''


@case_reg("clock_jump")
def clock_jump(case):
    scale = 20
    wrapdir = os.path.join(case.dir, "wrap")
    os.makedirs(wrapdir, exist_ok=True)
    with open(os.path.join(wrapdir, "sitecustomize.py"), "w") as f:
        f.write(CLOCK_SITECUSTOMIZE)
    offpath = os.path.join(case.dir, "offset.txt")
    with open(offpath, "w") as f:
        f.write("0")
    old_pp = os.environ.get("PYTHONPATH", "")
    pp = wrapdir + (os.pathsep + old_pp if old_pp else "")
    fw = case.fw(scale=scale, mode="redirect")
    proc = case.spawn(fw, scale=scale, once=False,
                      env_extra={"PYTHONPATH": pp, "FAKE_TIME_FILE": offpath})
    ok = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                    4.0)
    case.add("initial login", ok, True, "logins=%d state=%r" %
             (fw.login_count, case.state_text()))
    if not ok:
        case.stop(proc)
        return
    time.sleep(0.5)
    u1 = parse_in(case.state_text())
    fw.force_logout()
    nlogin = fw.login_count
    nprobe = len([x for x in fw.all_requests() if x["label"] == "http"])
    time.sleep(1.5)
    case.add("no probe before jump", fw.login_count == nlogin,
             nlogin, fw.login_count)
    nprobe2 = len([x for x in fw.all_requests() if x["label"] == "http"])
    case.add("probe waits for its 5 min interval", nprobe2 == nprobe, nprobe, nprobe2)
    t_jump = time.time()
    atomic_write(offpath, "45")
    jumped = wait_until(lambda: fw.login_count >= 2 and parse_in(case.state_text()) is not None,
                        3.5)
    dt = time.time() - t_jump
    case.add("clock jump wakes and checks at once", jumped and dt <= 3.5,
             "re-login within 3.5 s", "ok=%s dt=%.2f logins=%d" % (jumped, dt, fw.login_count))
    if jumped:
        u2 = parse_in(case.state_text())
        case.add("UNTIL follows fake clock", u1 is not None and u2 is not None and
                 u2 > u1 + 30, "UNTIL shifted by about 45 s",
                 "%s -> %s" % (u1, u2))
    case.stop(proc)


# ---------------- copies, signals, config, secrets, log ----------------

@case_reg("two_copies")
def two_copies(case):
    scale = 20
    fw = case.fw(scale=scale, mode="redirect")
    p1 = case.spawn(fw, scale=scale, once=False)
    ok = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                    4.0)
    case.add("first copy running", ok and p1.poll() is None,
             "running and logged in", "ok=%s poll=%s" % (ok, p1.poll()))
    t0 = time.monotonic()
    p2 = case.spawn(fw, scale=scale, once=False)
    timed_out = False
    try:
        out, err = p2.communicate(timeout=3.0)
    except subprocess.TimeoutExpired:
        timed_out = True
        p2.kill()
        out, err = p2.communicate()
    dt = time.monotonic() - t0
    case.add("second copy exits 3 at once", not timed_out and p2.returncode == 3 and dt <= 2.5,
             "rc 3 within 2.5 s", "timeout=%s rc=%s dt=%.2f" %
             (timed_out, p2.returncode, dt))
    case.add("first copy still runs", p1.poll() is None, "running", p1.poll())
    case.stop(p1)


@case_reg("sigterm")
def sigterm(case):
    scale = 20
    fw = case.fw(scale=scale, mode="redirect")
    proc = case.spawn(fw, scale=scale, once=False)
    ok = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                    4.0)
    case.add("running before SIGTERM", ok and proc.poll() is None, True,
             "ok=%s poll=%s" % (ok, proc.poll()))
    t0 = time.monotonic()
    res = case.stop(proc, timeout=6.5)
    dt = time.monotonic() - t0
    case.add("SIGTERM exits 0 within 6 s", not res["timed_out"] and res["rc"] == 0 and dt <= 6.0,
             "rc 0 within 6 s", "timeout=%s rc=%s dt=%.2f" %
             (res["timed_out"], res["rc"], dt))
    case.add("state off after SIGTERM", case.state_text() == "off",
             "off", case.state_text())


@case_reg("on_off")
def on_off(case):
    scale = 20
    fw = case.fw(scale=scale, mode="redirect")
    proc = case.spawn(fw, scale=scale, once=False)
    ok = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                    4.0)
    case.add("running before config off", ok and proc.poll() is None, True,
             "ok=%s poll=%s" % (ok, proc.poll()))
    t0 = time.monotonic()
    case.write_config(on=False)
    timed_out = False
    try:
        out, err = proc.communicate(timeout=6.5)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        out, err = proc.communicate()
    dt = time.monotonic() - t0
    case.add("on -> off exits 0 within 6 s", not timed_out and proc.returncode == 0 and dt <= 6.0,
             "rc 0 within 6 s", "timeout=%s rc=%s dt=%.2f" %
             (timed_out, proc.returncode, dt))
    case.add("state off after on -> off", case.state_text() == "off",
             "off", case.state_text())


@case_reg("secrets")
def secrets_case(case):
    scale = 20
    fw = case.fw(scale=scale, mode="redirect")
    proc = case.spawn(fw, scale=scale, once=False)
    ok = wait_until(lambda: fw.login_count >= 1 and parse_in(case.state_text()) is not None,
                    4.0)
    case.add("logged in for secret check", ok and proc.poll() is None, True,
             "ok=%s poll=%s" % (ok, proc.poll()))
    if not ok:
        case.stop(proc)
        return
    tok = fw.tokens_issued[-1] if fw.tokens_issued else None
    case.add("token issued", bool(tok), "hex token", tok)
    secrets_list = [("user", TEST_USER), ("password", TEST_PASS),
                    ("magic", fw.MAGIC), ("token", tok or "")]
    logb = case.log_text()
    try:
        stateb = open(case.state, "rb").read()
    except OSError:
        stateb = b""
    argsb = process_args(proc.pid).encode()
    case.add("arguments readable (ps)", CANDIDATE.encode() in argsb,
             "candidate path in process arguments", argsb[:200])
    case.add("log line format", line_ok(logb), "YYYY-MM-DD HH:MM:SS text",
             logb[:200])
    for kind, val in secrets_list:
        case.add("no %s in log" % kind, not leak(logb, val), "no secret", "found")
        case.add("no %s in state" % kind, not leak(stateb, val), "no secret", "found")
        case.add("no %s in arguments" % kind, not leak(argsb, val), "no secret", "found")
    tokpath = case.state + ".token"
    if os.path.exists(tokpath):
        mode = os.stat(tokpath).st_mode & 0o777
        case.add(".token mode is 600", mode == 0o600, "600", oct(mode))
    res = case.stop(proc, timeout=6.0)
    errb = res["err"] or b""
    for kind, val in secrets_list:
        case.add("no %s in stderr" % kind, not leak(errb, val), "no secret", "found")
    case.add("stderr has no secrets", not any(leak(errb, s) for s in
             (TEST_USER, TEST_PASS, fw.MAGIC, tok or "")), "clean", errb[:200])


@case_reg("log_limit")
def log_limit(case):
    scale = 5
    fw = case.fw(scale=scale, mode="redirect")
    old_lines = []
    i = 0
    total = 0
    while total < 150000:
        ln = "2000-01-01 00:00:00 old line %05d\n" % i
        old_lines.append(ln)
        total += len(ln)
        i += 1
    with open(case.log, "w") as f:
        f.write("".join(old_lines))
    r = case.run_once(fw, scale=scale, timeout=12)
    case.add("exit", not r["timed_out"] and r["rc"] == 0, "exit 0",
             "timeout=%s rc=%s" % (r["timed_out"], r["rc"]))
    logb = case.log_text()
    case.add("log at most 100 KB", len(logb) <= 102400, "<= 102400", len(logb))
    case.add("log cut to newest half", len(logb) <= 90000, "<= 90000", len(logb))
    case.add("oldest lines trimmed", old_lines[0].encode() not in logb, "first old line gone",
             old_lines[0].encode() in logb)
    case.add("newest old line kept", old_lines[-1].encode() in logb, "last old line kept",
             old_lines[-1].encode() in logb)
    case.add("new entry logged", any(not ln.startswith(b"2000-01-01") for ln in logb.splitlines()),
             "new timestamp line", logb[-200:])
    case.add("all lines formatted", line_ok(logb), "YYYY-MM-DD HH:MM:SS text",
             logb[:200])
    case.add("state in after login", parse_in(case.state_text()) is not None,
             "in <epoch>", case.state_text())


def main():
    global CANDIDATE, BASE_TMP, CERTS
    if len(sys.argv) < 2:
        print("usage: python3 test_campus.py PATH/TO/campus.py [name...]", file=sys.stderr)
        return 2
    CANDIDATE = os.path.abspath(sys.argv[1])
    names = sys.argv[2:]
    registry = dict(ALL_CASES)
    if names:
        unknown = [n for n in names if n not in registry]
        if unknown:
            print("unknown case(s): " + " ".join(unknown), file=sys.stderr)
            return 2
        selected = [(n, registry[n]) for n in names]
    else:
        selected = list(ALL_CASES)
    BASE_TMP = os.path.join(HERE, ".tmp", "campus-tests-%d-%d" % (os.getpid(), int(time.time())))
    os.makedirs(BASE_TMP, exist_ok=True)
    try:
        CERTS = make_certs(os.path.join(BASE_TMP, "certs"))
        collected = {}
        active = {}
        def worker(name, fn):
            case = Case(name)
            active[name] = case
            try:
                fn(case)
            except Exception as e:
                case.add("case ran without test error", False, "no exception",
                         "%s: %s" % (type(e).__name__, e))
            finally:
                try:
                    case.cleanup()
                except Exception:
                    pass
            collected[name] = case.results
        threads = [threading.Thread(target=worker, args=(n, f), daemon=True)
                   for n, f in selected]
        t0 = time.monotonic()
        for t in threads:
            t.start()
        for t in threads:
            t.join(max(0.1, 88.0 - (time.monotonic() - t0)))
        for t, (n, _) in zip(threads, selected):
            if t.is_alive():
                try:
                    c = active.get(n)
                    if c is not None:
                        c.cleanup()
                except Exception:
                    pass
        total = 0
        failed = 0
        for n, _ in selected:
            res = collected.get(n)
            if res is None:
                total += 1
                failed += 1
                print("FAIL [%s] case timed out: expected completed checks, got no result" % n)
                continue
            for r in res:
                total += 1
                if not r["ok"]:
                    failed += 1
                    print("FAIL [%s] %s: expected %s, got %s" %
                          (r["case"], r["desc"], r["expected"], r["got"]))
        print("%d checks, %d failed" % (total, failed))
        return 1 if failed else 0
    finally:
        try:
            shutil.rmtree(BASE_TMP, ignore_errors=True)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
