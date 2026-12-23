"""A made-up firewall for the tests of the login service. Everything here is invented: names, passwords, certificates.

Certs   a test authority and some certificates, made with the openssl program.
Gate    a firewall with a login page over real http (the plain address) and real https on this machine. It keeps one login, counts its time on the
        made-up clock, and can break any step (probe, hop, form, post, keepalive, logout) in many ways. Every request is written down."""
import hashlib
from html import escape
import os
import socket
import ssl
import subprocess
import threading
import time
from urllib.parse import parse_qsl


class Certs:
    def __init__(self, folder):
        self.dir = folder
        self.ca = folder + "/ca.pem"
        self.run("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "30",
                 "-subj", "/CN=Test CA", "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        for name, names, dates in (("good", "DNS:localhost,IP:127.0.0.1", ["-days", "30"]), ("wrongname", "DNS:other.example.net", ["-days", "30"]),
                                   ("expired", "DNS:localhost", ["-not_before", "20200101000000Z", "-not_after", "20200102000000Z"]),
                                   ("future", "DNS:localhost", ["-not_before", "20990101000000Z", "-not_after", "21000101000000Z"])):
            open(folder + "/ext.cnf", "w").write("subjectAltName=%s\nauthorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash\n" % names)
            self.run("req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", name + ".key", "-out", name + ".csr", "-subj", "/CN=localhost")
            self.run("x509", "-req", "-in", name + ".csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", name + ".pem", "-extfile", "ext.cnf", *dates)
        for name in ("selfsigned", "changed"):                   # nobody vouches for these
            self.run("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", name + ".key", "-out", name + ".pem",
                     "-days", "30", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost")

    def run(self, *args):
        subprocess.run(["openssl", *args], cwd=self.dir, check=True, capture_output=True)

    def context(self, name):
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.load_cert_chain("%s/%s.pem" % (self.dir, name), "%s/%s.key" % (self.dir, name))
        return c

    def sha(self, name):
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(open("%s/%s.pem" % (self.dir, name)).read())).hexdigest()


def html(body, title="Firewall"):
    return "<html><head><title>%s</title></head><body>%s</body></html>" % (title, body)


class Gate:
    def __init__(self, clock, certs, cert="good"):
        self.clock, self.certs, self.cert, self.name = clock, certs, cert, "localhost"
        self.user, self.password, self.names = "student", "pa55 w0rd", ("username", "password")   # what it accepts, and the names of its two fields
        self.lifetime, self.extends, self.hard = 14400, False, None   # a login lasts this long; the keepalive page makes it last again; the server ends it after `hard` anyway
        self.probe_style, self.result_style, self.wrong_style, self.online_style = "r302", "script", "form", "204"
        self.closed_until = 0                                     # the plain address still shows the login page until then (the firewall needs a moment)
        self.form_html, self.keepalive_html, self.expect = None, None, {}   # own pages; hidden fields that must come back exactly
        self.cookie, self.number = False, True                      # the form page sets a cookie that the post must send back; the keepalive page says its number
        self.in_until = self.born = None
        self.requests, self.connections, self.faults, self.hooks, self.magics, self.tokens = [], 0, {}, {}, set(), set()
        self.stopping, self.other_port = threading.Event(), 1
        self.plain, self.secure = self.listen(False), self.listen(True)

    # ---- sockets ----
    def listen(self, tls):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(16)
        s.settimeout(0.2)
        threading.Thread(target=self.accept, args=(s, tls), daemon=True).start()
        return s

    @property
    def plain_url(self):
        return "http://127.0.0.1:%d/generate_204" % self.plain.getsockname()[1]   # another name than the login server's, as in life

    @property
    def base(self):
        return "https://%s:%d" % (self.name, self.secure.getsockname()[1])

    def accept(self, s, tls):
        while not self.stopping.is_set():
            try:
                conn, _ = s.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self.serve, args=(conn, tls), daemon=True).start()

    def close(self):
        self.stopping.set()
        self.plain.close(), self.secure.close()

    def serve(self, conn, tls):
        try:
            conn.settimeout(5)
            if tls:
                conn = self.certs.context(self.cert).wrap_socket(conn, server_side=True)
            head = b""
            while b"\r\n\r\n" not in head:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                head += chunk
            head, body = head.split(b"\r\n\r\n", 1)
            lines = head.decode("latin-1").split("\r\n")
            method, path, _ = lines[0].split(" ", 2)
            headers = {k.lower(): v for k, v in (line.split(": ", 1) for line in lines[1:] if ": " in line)}
            while len(body) < int(headers.get("content-length", 0)):
                body += conn.recv(4096)
            self.respond(conn, tls, method, path, headers, body.decode("utf-8"))
        except (OSError, ssl.SSLError, ValueError):
            pass
        finally:
            conn.close()

    # ---- the firewall ----
    def respond(self, conn, tls, method, path, headers, body):
        step = ("post" if method == "POST" else "form" if path.startswith("/fgtauth") else "keepalive" if path.startswith("/keepalive")
                else "logout" if path.startswith("/logout") else "hop" if path.startswith("/hop") else "other") if tls else "probe"
        self.requests.append(dict(step=step, method=method, path=path, headers=headers, body=body, tls=tls, at=self.clock.real()))
        if step in self.hooks:
            self.hooks[step]()
        broken = self.faults.get(step)
        if broken:
            how, times = broken
            if times == 1:
                del self.faults[step]
            elif times:
                self.faults[step] = (how, times - 1)
            return self.misbehave(conn, how)
        getattr(self, "on_" + step)(conn, path, headers, body)

    def fault(self, step, how, times=None):
        self.faults[step] = (how, times)

    def say(self, conn, status=200, body="", headers=()):
        data = body.encode()
        head = "HTTP/1.1 %d X\r\nContent-Type: text/html\r\nContent-Length: %d\r\nConnection: close\r\n%s\r\n" % (status, len(data), "".join("%s: %s\r\n" % h for h in headers))
        conn.sendall(head.encode() + data)

    def misbehave(self, conn, how):
        whole = b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\nConnection: close\r\n\r\n" + b"x" * 1000
        if how == "silent":
            self.stopping.wait(6)
        elif how == "cut_head":
            conn.sendall(whole[:30])
        elif how == "cut_body":
            conn.sendall(whole[:150])
        elif how == "cut_chunk":
            conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n64\r\n" + b"y" * 40)
        elif how == "garbage":
            conn.sendall(b"This is not a web server.\r\n\r\nnothing\r\n")
        elif how == "nostatus":
            conn.sendall(b"200 OK\r\n\r\n")
        elif how == "no_end_of_head":
            conn.sendall(b"HTTP/1.1 200 OK\r\nX-A: b\r\n")
            self.stopping.wait(6)
        elif how == "huge":
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 50000000\r\nConnection: close\r\n\r\n")
            for _ in range(800):
                conn.sendall(b"z" * 65536)
        elif how == "endless":
            conn.sendall(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n")
            while True:
                conn.sendall(b"z" * 65536)
        elif how == "drip":
            for byte in whole[:200]:
                conn.sendall(bytes([byte]))
                time.sleep(0.05)
        elif how == "500":
            self.say(conn, 500, html("Internal error"))
        elif how == "empty":
            self.say(conn, 200, "")
        # "close": nothing is sent at all

    def end_session(self):
        self.in_until = None

    def logged_in(self):
        return self.in_until is not None and self.clock.real() < self.in_until and (not self.hard or self.clock.real() < self.born + self.hard)

    def left(self):
        return max(0, int(self.in_until - self.clock.real())) if self.logged_in() else 0

    def new_magic(self):
        magic = os.urandom(8).hex()
        self.magics.add(magic)
        return magic

    def login_address(self):
        return "%s/fgtauth?%s" % (self.base, self.new_magic())

    def on_probe(self, conn, path, headers, body):
        if self.logged_in() and self.clock.real() >= self.closed_until:
            return self.say(conn, 204) if self.online_style == "204" else self.say(conn, 200, html("Success"))
        target, style = self.login_address(), self.probe_style
        port = self.plain.getsockname()[1]
        scripts = {"script": 'window.location="%s";', "script_href": "location.href='%s';", "script_replace": 'location.replace("%s");'}
        redirects = {"r301": 301, "r302": 302, "r303": 303, "r307": 307, "r308": 308}
        leads = {"other": "https://127.0.0.1:%d/fgtauth?abc" % self.other_port, "userinfo": "https://%s@127.0.0.1:%d/fgtauth?abc" % (self.name, self.other_port),
                 "sub": target.replace("localhost", "localhost.example.net"), "caps": target.replace("localhost", "LocalHost"), "dot": target.replace("localhost", "localhost."),
                 "http": target.replace("https:", "http:"), "empty": "", "broken": "https://[::1/x", "relative": "/fgtauth?abc", "long": "https://%s/%s" % (self.name, "a" * 5000),
                 "chain": self.base + "/hop1", "loop": self.base + "/hop0", "long_chain": self.base + "/hop1"}
        if style in redirects:
            return self.say(conn, redirects[style], "", [("Location", target)])
        if style in leads:
            return self.say(conn, 302, "", [("Location", leads[style])])
        if style in scripts:
            return self.say(conn, 200, html("<script>" + scripts[style] % target + "</script>"))
        if style == "script_escaped":
            return self.say(conn, 200, html('<script>window.location = "%s";</script>' % target.replace("/", "\\/")))
        if style == "meta":
            return self.say(conn, 200, '<HTML><HEAD><META HTTP-EQUIV="Refresh" CONTENT="0; URL=%s"></HEAD></HTML>' % target)
        if style == "meta_quoted":
            return self.say(conn, 200, "<meta http-equiv='refresh' content=\"0;url='%s'\">" % target)
        if style == "form":                                       # the login form itself, on the plain address
            return self.say(conn, 200, self.login_page(self.new_magic()))
        if style == "nohint":
            return self.say(conn, 200, html("Welcome to our hotel. Please ask at the desk for the code."))
        raise ValueError(style)

    def on_hop(self, conn, path, headers, body):
        n = int(path[4:])
        to = self.base + "/hop0" if self.probe_style == "loop" else "%s/hop%d" % (self.base, n + 1) if self.probe_style == "long_chain" and n < 6 else self.login_address()
        self.say(conn, 302, "", [("Location", to)])

    def login_page(self, magic):
        user, password = self.names
        hidden = "".join('<input type="hidden" name="%s" value="%s">' % (k, escape(v, True)) for k, v in [("4Tredir", "https://example.net/")] + list(self.expect.items()) + [("magic", magic)])
        return self.form_html(magic) if self.form_html else html('<form action="/" method="post">%s<input type="text" name="%s"><input type="password" name="%s">'
                                                                 '<input type="submit" value="Continue"></form>' % (hidden, user, password), "Login")

    def on_form(self, conn, path, headers, body):
        magic = path.split("?", 1)[1] if "?" in path else ""
        if magic not in self.magics:
            return self.say(conn, 200, html("This page is out of date."))
        self.say(conn, 200, self.login_page(magic), [("Set-Cookie", "sid=cookie1; Path=/; Secure; HttpOnly")] if self.cookie else ())

    def on_post(self, conn, path, headers, body):
        fields = parse_qsl(body, keep_blank_values=True, encoding="utf-8")
        self.posts = getattr(self, "posts", []) + [fields]
        sent = dict(fields)
        right = (sent.get("magic") in self.magics and sent.get(self.names[0]) == self.user and sent.get(self.names[1]) == self.password
                 and all(sent.get(k) == v for k, v in self.expect.items()) and (not self.cookie or "sid=cookie1" in headers.get("cookie", "")))
        if not right:
            wrong = {"form": lambda: self.login_page(self.new_magic()), "sentence": lambda: html("Authentication failed. Please try again."),
                     "500": lambda: html("Error"), "empty": lambda: ""}[self.wrong_style]()
            return self.say(conn, 500 if self.wrong_style == "500" else 200, wrong)
        token = os.urandom(8).hex()
        self.tokens.add(token)
        self.in_until, self.born = self.clock.real() + self.lifetime, self.clock.real()
        to = "%s/keepalive?%s" % (self.base, token)
        style = self.result_style
        if style == "script":
            return self.say(conn, 200, html('<script>window.location="%s";</script>' % to))
        if style == "r302":
            return self.say(conn, 302, "", [("Location", to)])
        if style == "r303_relative":
            return self.say(conn, 303, "", [("Location", "/keepalive?" + token)])
        if style == "other_host":
            return self.say(conn, 302, "", [("Location", "https://127.0.0.1:%d/keepalive?x" % self.other_port)])
        self.say(conn, 200, html("Thank you."))                  # "nothing": a page that is no keepalive page

    def on_keepalive(self, conn, path, headers, body):
        token = path.split("?", 1)[1] if "?" in path else ""
        if token not in self.tokens or not self.logged_in():
            return self.say(conn, 302, "", [("Location", self.login_address())])
        if self.extends:
            self.in_until = self.clock.real() + self.lifetime
        if self.keepalive_html:
            return self.say(conn, 200, self.keepalive_html(token, self.left()))
        words = "Authentication refresh in %d seconds" % self.left() if self.number else "Authentication refresh soon"
        self.say(conn, 200, html('<h1>%s</h1><a href="/logout?%s">Logout</a>' % (words, token), "Authentication Keepalive"))

    def on_logout(self, conn, path, headers, body):
        if path.split("?", 1)[-1] in self.tokens:
            self.in_until = None
        self.say(conn, 200, html("You have been logged out."))

    def posted(self):
        """The requests that carried the password, anywhere."""
        return [r for r in self.requests if self.password in r["body"] or self.password in r["path"]]
