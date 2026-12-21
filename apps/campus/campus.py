#!/usr/bin/env python3
"""Keep one campus Wi-Fi login page logged in; see CONTRACT.md."""
import fcntl, json, os, re, select, signal, socket, ssl, sys, time
MAX_BODY = 200000
STATE_FILE = STATE_LAST = LOGGER = None
stopping = waking = False
wake_r = wake_w = -1

def _atomic_write(path, data, mode=0o600):
    folder = os.path.dirname(os.path.abspath(path)) or "."
    if isinstance(data, str): data = data.encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    for _ in range(100):
        tmp = os.path.join(folder, "." + os.path.basename(path) + "." + os.urandom(8).hex() + ".tmp")
        try: fd = os.open(tmp, flags, mode); break
        except FileExistsError: continue
    else: raise OSError("no free temp name")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path); tmp = None
        dfd = os.open(folder, os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        if tmp:
            try: os.unlink(tmp)
            except OSError: pass

def write_state(text):
    global STATE_LAST
    if text == STATE_LAST and os.path.exists(STATE_FILE): return
    _atomic_write(STATE_FILE, text + "\n")
    STATE_LAST = text

class Logger:
    MAX = 100 * 1024
    def __init__(self, path):
        self.path, self.last, self.secrets = path, None, set(); self._trim()
        try:
            with open(path, "rb") as f: f.seek(0, os.SEEK_END); f.seek(max(0, f.tell() - 4096)); tail = f.read().splitlines()
            if tail and len(tail[-1]) > 20: self.last = tail[-1].decode("utf-8", "replace")[20:]
        except OSError: pass
    def add_secret(self, s):
        if s: self.secrets.add(str(s))
    def _trim(self):
        try:
            if os.path.getsize(self.path) <= self.MAX: return
            with open(self.path, "rb") as f: data = f.read()
            data = data[len(data) // 2:]; cut = data.find(b"\n")
            if cut >= 0: data = data[cut + 1:]
            mode = os.stat(self.path).st_mode & 0o777
            _atomic_write(self.path, data, mode)
        except OSError: pass
    def log(self, text):
        for s in sorted(self.secrets, key=len, reverse=True): text = text.replace(s, "***")
        if text == self.last: return
        self.last = text
        try:
            with open(self.path, "a", encoding="utf-8", errors="replace") as f: f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
            self._trim()
        except OSError: pass

class _Timeout(Exception): pass
class _NoAnswer(Exception): pass
class _TooManyRedirects(Exception): pass
class _BadURL(Exception): pass
def _sha(der):
    import hashlib
    return hashlib.sha256(der).hexdigest()
class _CertError(Exception):
    def __init__(self, der): self.der, self.hash = der, _sha(der)
def _alarm(signum, frame): raise _Timeout()
class _Limit:
    def __enter__(self):
        self.old = signal.getsignal(signal.SIGALRM); signal.signal(signal.SIGALRM, _alarm); signal.setitimer(signal.ITIMER_REAL, 10.0); return self
    def __exit__(self, *a):
        signal.setitimer(signal.ITIMER_REAL, 0); signal.signal(signal.SIGALRM, self.old)
class Resp:
    __slots__ = ("status", "headers", "body", "url", "redirects")
    def __init__(self, status, headers, body, url): self.status, self.headers, self.body, self.url, self.redirects = status, headers, body, url, 0

class Net:
    def __init__(self, resolves, ca, pin=""):
        self.resolve = {}
        for item in resolves or []:
            if "=" in item: k, v = item.split("=", 1); self.resolve[k.lower()] = v
        self.ca, self.ctx, self.uctx, self.pin, self.pinned, self.def_loaded = ca, None, None, pin or "", None, None
    def set_pin(self, pin):
        pin = pin or ""
        if pin != self.pin: self.pin, self.pinned = pin, None
    def _make_ctx(self, defaults):
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); c.verify_mode, c.check_hostname = ssl.CERT_REQUIRED, True
        if defaults: c.load_default_certs()
        if self.ca: c.load_verify_locations(cafile=self.ca)
        return c
    def _connect(self, host, port, https):
        ip = self.resolve.get(host.lower(), host); raw = socket.create_connection((ip, port), timeout=10)
        if not https: return raw
        try:
            if self.ctx is None: self.ctx = self._make_ctx(not self.ca); self.def_loaded = not self.ca
            try: tls = self.ctx.wrap_socket(raw, server_hostname=host)
            except ssl.SSLCertVerificationError:
                tls = None
                if self.ca and not self.def_loaded:
                    raw.close(); raw = socket.create_connection((ip, port), timeout=10); self.ctx = self._make_ctx(True); self.def_loaded = True
                    try: tls = self.ctx.wrap_socket(raw, server_hostname=host)
                    except ssl.SSLCertVerificationError: tls = None
                if tls is None:
                    raw.close(); raw = socket.create_connection((ip, port), timeout=10)
                    if self.uctx is None: self.uctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); self.uctx.check_hostname, self.uctx.verify_mode = False, ssl.CERT_NONE
                    try: tls = self.uctx.wrap_socket(raw, server_hostname=host); der = tls.getpeercert(True)
                    except Exception: raw.close(); raise
                    if not der: tls.close(); raise OSError("no cert")
                    h = _sha(der)
                    if self.pin and self.pin == h: self.pinned = h; return tls
                    tls.close(); raise _CertError(der)
            if self.pin or self.pinned:
                der = tls.getpeercert(True); h = _sha(der)
                want = self.pinned or self.pin
                if want and h != want: tls.close(); raise _CertError(der)
                if self.pin and self.pin == h: self.pinned = h
            return tls
        except _CertError: raise
        except (OSError, ssl.SSLError, _Timeout):
            try: raw.close()
            except OSError: pass
            raise
    def _once(self, url, method, data, headers):
        try:
            with _Limit():
                u = urlsplit(url)
                if u.scheme not in ("http", "https") or not u.hostname: raise _BadURL()
                port = u.port or (443 if u.scheme == "https" else 80); path = (u.path or "/") + (("?" + u.query) if u.query else "")
                sock = self._connect(u.hostname, port, u.scheme == "https")
                try:
                    hdrs_in = headers or {}; hosthdr = u.netloc.rsplit("@", 1)[-1]
                    req = "%s %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n" % (method, path, hosthdr)
                    if data is not None: req += "Content-Length: %d\r\n" % len(data)
                    for k, v in hdrs_in.items(): req += "%s: %s\r\n" % (k, v)
                    sock.sendall((req + "\r\n").encode("latin-1", "replace"))
                    if data: sock.sendall(data)
                    buf = b""
                    while b"\r\n\r\n" not in buf:
                        chunk = sock.recv(4096)
                        if not chunk: break
                        buf += chunk
                        if len(buf) > 65536: raise _NoAnswer()
                    if b"\r\n\r\n" not in buf: raise _NoAnswer()
                    head, rest = buf.split(b"\r\n\r\n", 1); lines = head.split(b"\r\n"); parts = lines[0].split()
                    if len(parts) < 2 or not parts[1].isdigit(): raise ValueError()
                    status = int(parts[1]); hdrs = {}
                    for line in lines[1:]:
                        if b":" in line: k, v = line.split(b":", 1); hdrs[k.decode("latin-1").strip().lower()] = v.decode("latin-1").strip()
                    body = b""
                    if method != "HEAD" and status not in (204, 304) and not (100 <= status < 200):
                        te = hdrs.get("transfer-encoding", "").lower()
                        if "chunked" in te:
                            out, buf2 = bytearray(), rest
                            def more():
                                nonlocal buf2
                                c = sock.recv(8192)
                                if not c: raise EOFError()
                                buf2 += c
                            try:
                                while len(out) < MAX_BODY:
                                    while b"\r\n" not in buf2: more()
                                    line, buf2 = buf2.split(b"\r\n", 1); size = int(line.split(b";")[0].strip(), 16)
                                    if size == 0: break
                                    while len(buf2) < size + 2: more()
                                    out += buf2[:min(size, MAX_BODY - len(out))]; buf2 = buf2[size + 2:]
                            except (EOFError, ValueError): pass
                            body = bytes(out)
                        elif "content-length" in hdrs:
                            try: n = max(0, int(hdrs["content-length"]))
                            except ValueError: n = 0
                            remain = min(n, MAX_BODY); out = bytearray(rest[:remain])
                            while len(out) < remain:
                                chunk = sock.recv(min(8192, remain - len(out)))
                                if not chunk: break
                                out += chunk
                            body = bytes(out)
                        else:
                            out = bytearray(rest[:MAX_BODY])
                            while len(out) < MAX_BODY:
                                chunk = sock.recv(8192)
                                if not chunk: break
                                out += chunk[:MAX_BODY - len(out)]
                            body = bytes(out)
                    return Resp(status, hdrs, body, url)
                finally:
                    try: sock.close()
                    except Exception: pass
        except (_CertError, _BadURL): raise
        except _Timeout: raise _NoAnswer()
        except (OSError, ssl.SSLError, ssl.CertificateError, ValueError): raise _NoAnswer()
    def request(self, url, method="GET", data=None, headers=None, follow=True, max_redirects=5):
        current, cur_method, cur_data, cur_headers, redirects = url, method, data, headers, 0
        while True:
            resp = self._once(current, cur_method, cur_data, cur_headers); loc = resp.headers.get("location")
            if follow and resp.status in (301, 302, 303, 307, 308) and loc:
                if redirects >= max_redirects: raise _TooManyRedirects()
                current = urljoin(current, loc.strip()); redirects += 1; cur_method, cur_data, cur_headers = "GET", None, None  # no password to redirect target
                continue
            resp.redirects = redirects; return resp

class U:
    __slots__ = ("scheme", "netloc", "hostname", "port", "path", "query")
    def __init__(self, url):
        m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://([^/?#]*)([^?#]*)(?:\?([^#]*))?", url)
        if not m: raise ValueError("url")
        self.scheme, self.netloc = m.group(1).lower(), m.group(2); hp, self.port = self.netloc.rsplit("@", 1)[-1], None
        if hp.startswith("["):
            end = hp.find("]")
            if end < 0: raise ValueError("host")
            host = hp[1:end]
            if hp[end + 1:].startswith(":"): self.port = int(hp[end + 2:])
        elif ":" in hp:
            host, ps = hp.rsplit(":", 1)
            if ps: self.port = int(ps)
        else: host = hp
        self.hostname, self.path, self.query = host.lower() or None, m.group(3) or "/", m.group(4) or ""

def urlsplit(url): return U(url)

def urljoin(base, ref):
    ref = ref.strip()
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", ref): return ref
    b = urlsplit(base)
    if ref.startswith("//"): return b.scheme + ":" + ref
    if ref.startswith("/"): return b.scheme + "://" + b.netloc + ref
    if ref.startswith("?"): return b.scheme + "://" + b.netloc + b.path + ref
    if not ref or ref.startswith("#"): return base
    return b.scheme + "://" + b.netloc + (b.path if b.path.endswith("/") else b.path.rsplit("/", 1)[0] + "/") + ref

def urlencode(pairs):
    def q(s):
        return "".join(chr(b) if chr(b).isalnum() or chr(b) in "_.-~" else ("+" if chr(b) == " " else "%%%02X" % b) for b in str(s).encode())
    return "&".join(q(k) + "=" + q(v) for k, v in pairs)

def parse_form(body, page_url):
    fm = re.search(r"<form\b([^>]*)>(.*?)</form\s*>", body.decode("utf-8", "replace"), re.I | re.S)
    if not fm:
        u = urlsplit(page_url); magic = u.query if re.fullmatch(r"[0-9A-Fa-f]+", u.query or "") else ""
        return "%s://%s/" % (u.scheme, u.netloc), "post", [("4Tredir", ""), ("magic", magic)], "username", "password"
    def attrs(s):
        d = {}
        for m in re.finditer(r"([^\s=/>]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", s): d[m.group(1).lower()] = next((g for g in m.groups()[1:] if g is not None), "")
        return d
    fa, hidden, textn, passn = attrs(fm.group(1)), [], None, None
    for im in re.finditer(r"<input\b([^>]*)>", fm.group(2), re.I):
        d = attrs(im.group(1)); name, typ = d.get("name"), (d.get("type") or "text").lower()
        if not name: continue
        if typ == "hidden": hidden.append((name, d.get("value") or ""))
        elif typ == "password" and passn is None: passn = name
        elif typ in ("text", "") and textn is None: textn = name
    action = urljoin(page_url, fa.get("action", "").strip()) if fa.get("action", "").strip() else page_url
    return action, (fa.get("method", "").strip().lower() or "post"), hidden, textn or "username", passn or "password"

def _urls_in(body, base):
    text, out = body.decode("utf-8", "ignore"), []
    for m in re.finditer(r'window\.location(?:\.href)?\s*=\s*["\']([^"\']+)["\']', text, re.I): out.append(urljoin(base, m.group(1).replace("\\/", "/")))
    for m in re.finditer(r"<meta\b[^>]*>", text, re.I):
        tag = m.group(0)
        if re.search(r"http-equiv\s*=\s*[\"']?refresh", tag, re.I):
            cm = re.search(r"content\s*=\s*[\"']([^\"']*)[\"']", tag, re.I); mm = re.search(r"url\s*=\s*([^;\s>]+)", cm.group(1), re.I) if cm else None
            if mm: out.append(urljoin(base, mm.group(1).strip("\"'")))
    return out

def extract_login_url(resp, base):
    loc = resp.headers.get("location")
    if loc:
        u = urljoin(base, loc.strip())
        if "/fgtauth?" in u: return u
    for u in _urls_in(resp.body, base):
        if "/fgtauth?" in u: return u
    return None

def find_keepalive(body, base):
    cands = [base] + _urls_in(body, base)
    for m in re.finditer(r'https?://[^\s"\'<>]+/keepalive\?[0-9A-Fa-f]+', body.decode("utf-8", "ignore")): cands.append(m.group(0))
    for c in cands:
        u = urlsplit(c)
        if u.path.rstrip("/").endswith("/keepalive") and re.fullmatch(r"[0-9A-Fa-f]+", u.query or ""): return c, u.query
    return None

class App:
    def __init__(self, a):
        self.scale = s = a.scale if a.scale and a.scale > 0 else 1.0
        self.probes = a.probe or ["http://captive.apple.com/", "http://connectivitycheck.gstatic.com/generate_204"]
        self.net, self.logger, self.token_file = Net(a.resolve, a.ca), LOGGER, a.state + ".token"; self.cfg = None
        self.poll, self.poll_idle, self.internet_interval, self.renew_after = 5.0 / s, 30.0 / s, 300.0 / s, 17400.0 / s
        self.wake_guard, self.refused_wait = 120.0 / s, 300.0 / s; self.noans_base, self.noans_cap, self.noans_delay = 10.0 / s, 300.0 / s, 10.0 / s
        self.next_probe_mono = 0.0; self.token_url = self.session_until = self.last_login_url = None
        self.next_retry_mono = self.next_refused_mono = self.last_wake_mono = None
        self.refused_count, self.stopped, self.retry_renew, self.renew_wait = 0, False, False, False
    def write_state(self, text): write_state(text)
    def safe_origin(self, url, host):
        u = urlsplit(url); return u.scheme == "https" and (u.hostname or "") == host.lower()
    def load_persisted(self):
        try: text = open(STATE_FILE, encoding="utf-8").read().strip()
        except OSError: text = ""
        try:
            if text.startswith("in "): self.session_until = int(text[3:])
            elif text.startswith("refused "): self.refused_count = int(text[8:]); self.next_refused_mono = time.monotonic() + self.refused_wait
            elif text == "stopped": self.stopped = True
        except ValueError: pass
        try:
            with open(self.token_file, encoding="utf-8") as f: u = f.read().strip()
            if u: self.token_url = u; self.logger.add_secret(urlsplit(u).query)
        except OSError: pass
    def save_token(self, url):
        _atomic_write(self.token_file, (url + "\n").encode(), 0o600)
        self.token_url = url
    def drop_token(self):
        try: os.unlink(self.token_file)
        except OSError: pass
        self.token_url = None
    def set_config(self, cfg):
        self.cfg = cfg; self.logger.add_secret(cfg.get("user", "")); self.logger.add_secret(cfg.get("password", "")); self.net.set_pin(cfg.get("pin", ""))
    def unstop(self):
        if self.stopped: self.stopped, self.refused_count, self.next_refused_mono = False, 0, None
    def config_changed(self):
        self.stopped, self.refused_count, self.next_refused_mono = False, 0, None
    def fetch(self, *a, **kw):
        try: return self.net.request(*a, **kw), None
        except _TooManyRedirects: return None, ("unclear", None)
        except _CertError as e: return None, ("badcert", e.hash)
        except (_NoAnswer, _BadURL): return None, ("noanswer", None)
    def check_internet(self):
        unclear = False
        for p in self.probes:
            resp, err = self.fetch(p, follow=False)
            if err:
                if err[0] == "badcert": return "badcert", err[1]
                continue
            if resp.status == 204 or (resp.status == 200 and b"Success" in resp.body): return "online", None
            url = extract_login_url(resp, p)
            if url: return "login", url
            unclear = True
        return ("unclear", None) if unclear else ("noanswer", None)
    def post_login_probes(self):
        last = "noanswer"
        for i in range(3):
            if i: time.sleep(1.0 / self.scale)
            kind, data = self.check_internet()
            if kind in ("online", "badcert"): return kind, data
            last = "noanswer" if kind == "noanswer" else "unclear"
        return last, None
    def login(self, login_url):
        self.write_state("trying"); self.logger.log("login"); q = urlsplit(login_url).query; self.logger.add_secret(q)
        for piece in re.findall(r"[0-9A-Fa-f]{4,}", q): self.logger.add_secret(piece)
        resp, err = self.fetch(login_url, follow=True, max_redirects=5)
        if err: return self.finish(*err)
        if not self.safe_origin(resp.url, self.cfg["host"]): return self.finish("unclear")
        action, method, hidden, text_name, pass_name = parse_form(resp.body, resp.url)
        if method != "post" or not self.safe_origin(action, self.cfg["host"]): return self.finish("unclear")
        for name, value in hidden:
            if name.lower() == "magic": self.logger.add_secret(value)
        data = urlencode(list(hidden) + [(text_name, self.cfg["user"]), (pass_name, self.cfg["password"])]).encode()
        resp, err = self.fetch(action, method="POST", data=data, follow=True, max_redirects=5, headers={"Content-Type": "application/x-www-form-urlencoded"})
        if err: return self.finish(*err)
        keep, low = find_keepalive(resp.body, resp.url), resp.body.lower()
        if keep:
            url, token = keep; u = urlsplit(url)
            if u.scheme != "https" or (u.hostname or "") != self.cfg["host"].lower(): return self.finish("unclear")
            self.logger.add_secret(token); self.save_token("%s://%s/logout?%s" % (u.scheme, u.netloc, token)); self.session_until = int(time.time() + self.renew_after) + 1
            self.last_login_url, self.refused_count, self.stopped = login_url, 0, False; self.next_refused_mono = self.next_retry_mono = None; self.renew_wait, self.retry_renew = False, False
            kind, data = self.post_login_probes()
            if kind == "online": self.reset_backoff(); self.write_state("in %d" % self.session_until); self.logger.log("logged in"); return "success"
            return self.finish(kind, data)
        if re.search(rb"<form\b", resp.body, re.I) or b"failed" in low or b"invalid" in low: return self.finish("refused")
        return self.finish("unclear")
    def do_renew(self, nowm):
        if self.last_wake_mono is not None:
            rem = self.wake_guard - (nowm - self.last_wake_mono)
            if rem > 0:
                new_until = int(time.time() + rem) + 1; self.session_until = new_until; self.write_state("in %d" % new_until); self.logger.log("renew deferred after wake"); self.next_probe_mono = nowm + rem; return True
        if not self.safe_origin(self.token_url, self.cfg["host"]): self.drop_token(); self.session_until, self.renew_wait = None, True; return False
        self.logger.add_secret(urlsplit(self.token_url).query); self.write_state("trying"); self.logger.log("renew"); self.retry_renew = False
        resp, err = self.fetch(self.token_url, follow=True, max_redirects=5)
        if err:
            if err[0] == "noanswer": self.schedule_noanswer(); self.retry_renew = True; self.next_probe_mono = self.next_retry_mono
            else: self.finish(*err)
            return True
        self.drop_token(); self.session_until, self.renew_wait = None, False; self.reset_backoff()
        login_url = resp.url if "/fgtauth?" in resp.url else extract_login_url(resp, resp.url)
        if not login_url: login_url = self.last_login_url
        if not login_url:
            for p in self.probes:
                r2, e2 = self.fetch(p, follow=False)
                if e2: continue
                login_url = extract_login_url(r2, p); break
        if login_url: self.login(login_url)
        else: self.finish("unclear")
        return True
    def reset_backoff(self): self.noans_delay, self.next_retry_mono, self.retry_renew = self.noans_base, None, False
    def schedule_noanswer(self):
        self.next_retry_mono = self.next_probe_mono = time.monotonic() + self.noans_delay; self.noans_delay = min(self.noans_cap, self.noans_delay * 2); self.write_state("noanswer"); self.logger.log("noanswer")
    def finish(self, kind, data=None):
        if kind == "noanswer": self.schedule_noanswer()
        elif kind == "badcert": self.reset_backoff(); self.write_state("badcert " + data); self.logger.log("badcert")
        elif kind == "refused":
            self.reset_backoff(); self.drop_token(); self.session_until, self.renew_wait = None, False; self.refused_count += 1
            if self.refused_count >= 3: self.stopped, self.next_refused_mono = True, None; self.write_state("stopped"); self.logger.log("stopped")
            else: self.next_refused_mono = self.next_probe_mono = time.monotonic() + self.refused_wait; self.write_state("refused %d" % self.refused_count); self.logger.log("refused")
        elif kind == "unclear": self.reset_backoff(); self.write_state("unclear"); self.logger.log("unclear")
        return kind
    def may_attempt_login(self):
        return not self.stopped and not (self.refused_count > 0 and self.next_refused_mono is not None and time.monotonic() < self.next_refused_mono)
    def do_check(self):
        kind, data = self.check_internet()
        if kind == "online":
            self.reset_backoff(); self.refused_count, self.next_refused_mono = 0, None
            self.write_state(("in %d" % self.session_until) if self.session_until and time.time() < self.session_until else "online"); self.logger.log("online")
        elif kind == "login":
            self.reset_backoff()
            if not self.may_attempt_login():
                if not self.stopped: self.write_state("refused %d" % self.refused_count)
                self.next_probe_mono = self.next_refused_mono or time.monotonic(); return
            self.login(data)
        else: self.finish(kind, data)
        self.next_probe_mono = self.next_retry_mono if self.next_retry_mono is not None else (self.next_refused_mono if self.next_refused_mono is not None else time.monotonic() + self.internet_interval)

def read_config(path):
    try:
        raw = open(path, "rb").read(); cfg = json.loads(raw.decode("utf-8"))
        if (not isinstance(cfg, dict) or cfg.get("on") is not True or any(not isinstance(cfg.get(k), str) for k in ("ssid", "user", "password", "host")) or not isinstance(cfg.get("pin", ""), str)): return None, raw
        return cfg, raw
    except Exception: return None, b""

def _run_cmd(cmd):
    r, w = os.pipe()
    try: pid = os.fork()
    except OSError: os.close(r); os.close(w); return None
    if pid == 0:
        try:
            os.setsid(); os.close(r); os.dup2(w, 1); os.close(w); dn = os.open(os.devnull, os.O_WRONLY); os.dup2(dn, 2); os.close(dn); os.execv("/bin/sh", ["/bin/sh", "-c", cmd])
        except Exception: pass
        os._exit(127)
    os.close(w); out = b""
    try:
        with _Limit():
            while True:
                chunk = os.read(r, 4096)
                if not chunk: break
                if len(out) < 65536: out += chunk
            p, status = os.waitpid(pid, 0)
    except _Timeout:
        try: os.killpg(pid, signal.SIGKILL)
        except OSError: pass
        try: os.waitpid(pid, 0)
        except OSError: pass
        os.close(r); return None
    os.close(r); return out if os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0 else None

def get_ssid(cmd):
    if cmd is None:
        try:
            with open("/sys/class/net/wlan0/operstate", encoding="utf-8") as f:
                if f.read().strip() != "up": return None
        except OSError: pass
    out = _run_cmd("wpa_cli -p /var/run/wpa_supplicant -i wlan0 status" if cmd is None else cmd)
    if out is None: return None
    text = out.decode("utf-8", "replace")
    if cmd is not None: return text.strip() or None
    vals = {}
    for line in text.splitlines():
        if "=" in line: k, v = line.split("=", 1); vals[k.strip()] = v
    return vals.get("ssid") if vals.get("wpa_state") == "COMPLETED" and vals.get("ssid") else None

class Args: pass

def parse_args(argv):
    d = {"config": None, "state": None, "log": None, "net": None, "probe": [], "ca": None, "resolve": [], "once": False, "scale": 1.0}; i = 0
    while i < len(argv):
        a = argv[i]; i += 1; k, eq, v = a.partition("=")
        if k in ("--probe", "--resolve"):
            if not eq: v = argv[i]; i += 1
            d[k[2:]].append(v)
        elif k == "--once": d["once"] = True
        elif k in ("--config", "--state", "--log", "--net", "--ca", "--scale"):
            if not eq: v = argv[i]; i += 1
            d[k[2:]] = float(v) if k == "--scale" else v
    if not all(d[x] for x in ("config", "state", "log")): raise SystemExit(2)
    a = Args(); a.__dict__.update(d); return a

def _on_term(signum, frame):
    global stopping
    stopping = True

def _on_usr1(signum, frame):
    global waking
    waking = True

def _nap(seconds):
    if seconds <= 0: return
    end = time.monotonic() + seconds
    while not stopping and not waking:
        rem = end - time.monotonic()
        if rem <= 0: break
        try: r, _, _ = select.select([wake_r], [], [], rem)
        except (OSError, ValueError): time.sleep(min(rem, 0.05)); break
        if r:
            try: os.read(wake_r, 64)
            except OSError: pass
            break

def main():
    global STATE_FILE, LOGGER, stopping, waking, wake_r, wake_w
    a = parse_args(sys.argv[1:]); STATE_FILE = a.state; LOGGER = Logger(a.log); lock_fd = open(a.state + ".lock", "a+")
    try: fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: os._exit(3)
    wake_r, wake_w = os.pipe()
    for fd in (wake_r, wake_w): os.set_blocking(fd, False)
    signal.set_wakeup_fd(wake_w)
    signal.signal(signal.SIGTERM, _on_term); signal.signal(signal.SIGUSR1, _on_usr1); cfg, raw = read_config(a.config)
    if cfg is None: write_state("off"); return 0
    app = App(a); app.set_config(cfg); app.load_persisted(); prev_raw, prev_ssid = raw, object(); last_offset, immediate = time.time() - time.monotonic(), True
    while True:
        if stopping:
            write_state("off"); LOGGER.log("off"); return 0
        if waking: waking = False; immediate = True
        nowm, wall = time.monotonic(), time.time(); off = wall - nowm
        if off - last_offset > 30.0: app.last_wake_mono = nowm; immediate = True
        last_offset = off; cfg, raw = read_config(a.config)
        if cfg is None: write_state("off"); LOGGER.log("off"); return 0
        if raw != prev_raw: prev_raw = raw; app.set_config(cfg); app.config_changed(); immediate = True
        now_path = a.state + ".now"
        try:
            if os.path.exists(now_path): os.unlink(now_path); app.unstop(); immediate = True
        except OSError: pass
        ssid = get_ssid(a.net)
        if ssid != cfg["ssid"]:
            write_state("away"); LOGGER.log("away")
            if a.once: return 0
            prev_ssid = ssid; _nap(app.poll_idle); continue
        if prev_ssid != ssid: immediate = True
        if app.stopped: write_state("stopped"); LOGGER.log("stopped")
        else:
            handled = False
            if app.session_until is not None and wall >= app.session_until and not app.renew_wait:
                if app.token_url:
                    if app.retry_renew and app.next_retry_mono is not None and nowm < app.next_retry_mono: handled = True
                    else:
                        if not app.do_renew(nowm): immediate = True
                        handled = True
                else: app.renew_wait = True; immediate = True
            if handled: immediate = False
            else:
                retry_due = app.next_retry_mono is not None and nowm >= app.next_retry_mono
                if immediate or retry_due or nowm >= app.next_probe_mono: app.do_check(); immediate = False
        if a.once: return 0
        prev_ssid = ssid
        idle = (STATE_LAST or "") == "online" or (STATE_LAST or "").startswith("in ")
        _nap(app.poll_idle if idle else app.poll)

if __name__ == "__main__":
    sys.exit(main())
