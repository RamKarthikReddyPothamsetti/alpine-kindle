"""One web request with a limit of time and a limit of size. It follows no redirect and decides nothing about passwords: login.py does.
A certificate is good when it is valid for the name (the system's list; SSL_CERT_FILE may name another), or when its SHA-256 is the pin he accepted."""
import hashlib
import http.client
import re
import socket
import ssl
import threading
from urllib.parse import urlencode, urlsplit

AGENT = "Mozilla/5.0 (X11; Linux armv7l) InkOS"


class NoAnswer(Exception):
    """Nothing came, or not all of it, in time."""


class TooBig(Exception):
    """The answer is longer than a login page can be."""


class BadCert(Exception):
    """The server's certificate is neither valid nor the pinned one. No request was sent to it."""

    def __init__(self, sha256):
        super().__init__("certificate")
        self.sha256 = sha256


class Head:
    """Hands the head of an answer to http.client, and notes whether the stream ended before the head did: http.client takes that for the end of the head."""

    def __init__(self, fp):
        self.fp, self.cut = fp, False

    def readline(self, *args):
        line = self.fp.readline(*args)
        self.cut = self.cut or not line
        return line

    def __getattr__(self, name):
        return getattr(self.fp, name)


class Answer(http.client.HTTPResponse):
    def begin(self):
        self.fp = head = Head(self.fp)
        super().begin()
        self.fp = head.fp
        if head.cut:
            raise NoAnswer()


class Reply:
    def __init__(self, url, status, location, body):
        self.url, self.status, self.location, self.body = url, status, location or "", body


class Net:
    def __init__(self, limit=10.0, size=200_000):
        self.limit, self.size, self.pin, self.jar = limit, size, "", {}
        self.sure = self.any = None                    # the two ways to shake hands, made when first needed
        self.sock = None                               # the connection of the request that is running; the timer may shut it

    def set_pin(self, pin):
        self.pin = re.sub("[^0-9a-f]", "", pin.lower())

    def forget(self):
        """The cookies belong to one login only."""
        self.jar.clear()

    def get(self, url, referer=None):
        return self.ask("GET", url, None, referer)

    def post(self, url, pairs, referer):
        return self.ask("POST", url, urlencode(pairs).encode(), referer)

    def ask(self, method, url, body, referer):
        timer = threading.Timer(self.limit, self.cut)  # one limit for the whole request, however slowly the bytes come
        timer.daemon = True
        timer.start()
        try:
            return self.exchange(method, url, body, referer)
        except (OSError, http.client.HTTPException, ValueError):  # a cut, a refusal, a broken answer, an address that is none
            raise NoAnswer() from None
        finally:
            timer.cancel()
            if self.sock:
                self.sock.close()
            self.sock = None

    def exchange(self, method, url, body, referer):
        u = urlsplit(url)
        host, secure = (u.hostname or "").rstrip("."), u.scheme == "https"  # a name with a dot at its end is the same name
        if u.scheme not in ("http", "https") or not host:
            raise NoAnswer()
        if secure and not self.sure:                    # the list of authorities is read when first needed: a plain look at the network does not need it
            self.sure = ssl.create_default_context()
            self.any = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            self.any.check_hostname, self.any.verify_mode = False, ssl.CERT_NONE
        conn = http.client.HTTPSConnection(host, u.port, timeout=self.limit, context=self.sure) if secure else http.client.HTTPConnection(host, u.port, timeout=self.limit)
        conn.response_class = Answer
        conn.sock = self.connect(host, u.port or (443 if secure else 80), secure)
        jar = self.jar.setdefault((host, secure), {})   # a cookie of a secure page never goes over plain http
        headers = {"User-Agent": AGENT, "Accept": "text/html,*/*", "Connection": "close"}
        if jar:
            headers["Cookie"] = "; ".join("%s=%s" % pair for pair in jar.items())
        if referer:
            headers["Referer"] = referer
        if body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request(method, (u.path or "/") + ("?" + u.query if u.query else ""), body, headers)
        answer = conn.getresponse()
        data = answer.read(self.size + 1)
        if len(data) > self.size:
            raise TooBig()
        if answer.length:                               # it said more would come
            raise NoAnswer()
        for line in answer.msg.get_all("Set-Cookie") or []:
            name, _, value = line.split(";")[0].partition("=")
            jar[name.strip()] = value.strip()
        return Reply(url, answer.status, answer.getheader("Location"), data)

    def cut(self):
        try:
            socket.socket.shutdown(self.sock, socket.SHUT_RDWR)  # the plain call: an SSL socket would drop its state under the reader
        except (OSError, TypeError):                   # no connection yet, or it is gone
            pass

    def open(self, host, port):
        self.sock = socket.create_connection((host, port), self.limit)
        return self.sock

    def connect(self, host, port, secure):
        sock = self.open(host, port)
        if not secure:
            return sock
        try:
            self.sock = self.sure.wrap_socket(sock, server_hostname=host)
            return self.sock
        except ssl.SSLCertVerificationError:
            sock.close()
        # Not valid. A failed handshake cannot go on, so a second one reads the certificate; it sends no request, and is used only if it is the pinned one.
        self.sock = peer = self.any.wrap_socket(self.open(host, port), server_hostname=host)
        sha = hashlib.sha256(peer.getpeercert(True)).hexdigest()
        if sha != self.pin:
            raise BadCert(sha)
        return peer
