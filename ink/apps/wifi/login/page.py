"""What one answer from a web server says: where it sends us, a login form, a logout link, a countdown, a refusal.
This reads and decides nothing: whether an address may be used is the business of login.py."""
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

MOVED = (301, 302, 303, 307, 308)
GO_SCRIPT = re.compile(r"""location(?:\.href)?\s*=\s*["']([^"']{1,2000})["']|location\.(?:replace|assign)\(\s*["']([^"']{1,2000})["']""", re.I)
GO_META = re.compile(r"""url\s*=\s*["']?([^"';]{1,2000})""", re.I)
SECONDS = re.compile(r"(\d{1,12})\s*seconds?\b", re.I)
REFUSED = re.compile(r"fail|invalid|incorrect|wrong|denied|not valid|try again|unsuccessful", re.I)
LOGOUT = re.compile(r"log\s?out|sign\s?out", re.I)
LOGOUT_WORD = re.compile(r"""["']([^"'<>\s]*logout[^"'<>\s]*)["']""", re.I)   # a logout that is no link but a button with a script
TEXT_FIELDS = ("text", "email", "tel", "search", "url", "number")


class Form:
    """The first form with a password field. `inputs` are (kind, name, value) of what a browser would send: hidden, text, password, ticked boxes."""

    def __init__(self, action, method):
        self.action, self.method, self.inputs = action, (method or "get").lower(), []

    def fill(self, user, password):
        """The pairs to send: the text field just before the password field is the user name, a password field the password, the rest as the page has them."""
        kinds = [kind for kind, _, _ in self.inputs]
        texts = [i for i, kind in enumerate(kinds) if kind == "text"]
        at = max([i for i in texts if i < kinds.index("password")] or texts[:1], default=-1)
        return [(name, password if kind == "password" else user if i == at else value) for i, (kind, name, value) in enumerate(self.inputs)]


class Reader(HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url, self.forms, self.form, self.text, self.script = url, [], None, [], []
        self.meta = self.logout = self.link = self.hidden = None
        self.words = []                                # the words of the link that is open

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style"):
            self.hidden = tag
        elif tag == "form":
            self.form = Form(urljoin(self.url, a.get("action", "").strip()), a.get("method"))
            self.forms.append(self.form)
        elif tag == "input" and self.form is not None and a.get("name"):
            kind = (a.get("type") or "text").lower()
            kind = "text" if kind in TEXT_FIELDS else "check" if kind in ("checkbox", "radio") and "checked" in a else kind
            if kind in ("hidden", "text", "password", "check"):
                self.form.inputs.append((kind, a["name"], a.get("value") or ("on" if kind == "check" else "")))
        elif tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            self.meta = GO_META.search(a.get("content", ""))
        elif tag == "a":
            self.link, self.words = a.get("href", ""), []

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        elif tag == "form":
            self.form = None
        elif tag == "a" and self.link is not None:
            if not self.logout and (LOGOUT.search(self.link) or LOGOUT.search(" ".join(self.words))):
                self.logout = urljoin(self.url, self.link.strip())
            self.link = None

    def handle_data(self, data):
        (self.script if self.hidden else self.text).append(data)
        if self.link is not None:
            self.words.append(data)


class Page:
    """kind: 'form' (a login form), 'keepalive' (a page with a logout link), 'go' (it sends us on), 'refused' (words of a refusal), 'other'."""

    def __init__(self, reply):
        self.url, self.form, self.go, self.logout, self.seconds, self.failed = reply.url, None, None, None, None, reply.status in (401, 403)
        self.online = reply.status == 204 or (reply.status == 200 and b"Success" in reply.body)
        if reply.status in MOVED and 0 < len(reply.location.strip()) <= 2000:
            self.go = self.absolute(reply.location)
        elif reply.status < 400:
            self.read_body(reply.body.decode("utf-8", "replace"))

    def absolute(self, address):
        try:
            return urljoin(self.url, address.strip().replace("\\/", "/"))
        except ValueError:                             # an address that is not one
            return None

    def read_body(self, html):
        reader = Reader(self.url)
        try:
            reader.feed(html)
            reader.close()
        except Exception:                              # a broken page must never stop the service; what was read so far stands
            pass
        text, script = " ".join(reader.text), " ".join(reader.script)
        self.form = next((f for f in reader.forms if any(kind == "password" for kind, _, _ in f.inputs)), None)
        self.logout = reader.logout or (self.absolute(m.group(1)) if (m := LOGOUT_WORD.search(html)) else None)
        hint = reader.meta.group(1) if reader.meta else next((m.group(1) or m.group(2) for m in GO_SCRIPT.finditer(script)), None)
        self.go = self.absolute(hint) if hint and hint.strip() else None
        seconds = SECONDS.search(text) or SECONDS.search(script)
        self.seconds = int(seconds.group(1)) if seconds else None
        self.failed = bool(REFUSED.search(text))

    @property
    def kind(self):
        if self.form:
            return "form"
        if self.logout:
            return "keepalive"                         # it may reload itself by a script: that is no way on
        return "go" if self.go and self.go != self.url else "refused" if self.failed else "other"
