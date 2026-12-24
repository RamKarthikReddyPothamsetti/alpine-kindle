#!/usr/bin/env python3
"""Checks for companion/service.py findings, without a real Chrome. Run: python3 companion/tests/test_service.py [NAME ...]"""
import os, socket, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import service

TESTS = []
def test(fn): TESTS.append(fn); return fn


@test
def b17_see_drops_picture_when_url_changed_during_look():
    class Client:
        ahead, live, rows, a, want, keys, field, w, h = False, True, False, None, None, 0, "", 8, 8
        def __init__(self): self.lines, self.pics, self.cleans = [], [], []
        def line(self, *a, **k): self.lines.append(a)
        def picture(self, *a, **k): self.pics.append((a, k))
        def clean(self, boxes): self.cleans += boxes
    class Page:
        loading, arrived, base, scale, edges, inline = False, time.time() - 10, None, 1.0, False, False
        def __init__(self):
            self.calls = 0
        def status(self):
            self.calls += 1
            return {"url": "https://a.test/" if self.calls == 1 else "https://b.test/", "title": "x", "back": False, "forward": False}
        def look(self):
            return {"reader": False, "canread": True, "title": "a", "video": False, "tube": None, "field": None, "caret": None,
                    "bits": b"\x00" * 8, "y": 0, "still": (0, 0, 0, 0), "moves": None}
        def dragged(self): return (0, 0)
    svc = service.Service.__new__(service.Service)
    svc.client, svc.page = Client(), Page()
    svc.later, svc.due, svc.looked, svc.zoom = [], time.time() - 1, 0, 2.0
    svc.last, svc.at, svc.back_to, svc.box, svc.after, svc.moved = {}, None, 0, None, None, None
    svc.cond = threading.Condition()
    svc.left = lambda st: None
    told, soon, remembered = [], [], []
    svc.tell = lambda *a: told.append(a)
    svc.soon = lambda *a: soon.append(a)
    svc.noticed = lambda got: None
    svc.reopening = lambda *a: False
    svc.visited = lambda *a: None
    svc.where = lambda *a: None
    svc.remember = lambda *a: remembered.append(a)
    svc.still = lambda client, bits, got: bits; svc.fixed = lambda *a: None; svc.bare = svc.again = 0
    svc.see()
    assert not svc.client.pics, ("old picture published under the new URL", svc.client.pics)
    assert not svc.last and not remembered, (svc.last, remembered)
    assert soon, "no new look was asked for"


@test
def b18_cdp_trips_reuse_status_when_no_navigation():
    class Client:
        ahead, live, rows, a, want, keys, field, w, h = False, True, False, None, None, 0, "", 8, 8
        def line(self, *a, **k): pass
        def picture(self, *a, **k): pass
        def clean(self, boxes): pass
    class Page:
        loading, arrived, base, scale, edges, inline, nav = False, time.time() - 10, None, 1.0, False, False, 0
        def __init__(self): self.calls = 0
        def status(self):
            self.calls += 1
            return {"url": "https://a.test/", "title": "x", "back": False, "forward": False}
        def look(self):
            return {"reader": False, "canread": True, "title": "a", "video": False, "tube": None, "field": None, "caret": None,
                    "bits": b"\x00" * 8, "y": 0, "still": (0, 0, 0, 0), "moves": None}
        def dragged(self): return (0, 0)
    svc = service.Service.__new__(service.Service)
    svc.client, svc.page = Client(), Page()
    svc.later, svc.due, svc.looked, svc.zoom = [], time.time() - 1, 0, 2.0
    svc.last, svc.at, svc.back_to, svc.box, svc.after, svc.moved = {}, None, 0, None, None, None
    svc.cond = threading.Condition()
    for name in ("left", "noticed", "remember"): setattr(svc, name, lambda *a: None)
    svc.tell = lambda *a: None; svc.soon = lambda *a: None
    svc.reopening = lambda *a: False; svc.visited = lambda *a: None
    svc.where = lambda *a: None; svc.still = lambda client, bits, got: bits; svc.fixed = lambda *a: None; svc.bare = svc.again = 0
    svc.see()
    assert svc.page.calls == 1, ("getNavigationHistory more than once in one look", svc.page.calls)


@test
def b19_empty_frame_check_uses_count():
    class Bits:
        def __init__(self): self.iters = self.counts = 0
        def __iter__(self): self.iters += 1; return iter([0, 0, 0, 0, 0, 0, 0, 0])
        def __len__(self): return 8
        def count(self, value): self.counts += 1; return 8
    bits = Bits()
    class Client:
        ahead, live, rows, a, want, keys, field, w, h = False, True, False, None, None, 0, "", 8, 8
        def line(self, *a, **k): pass
        def picture(self, *a, **k): raise AssertionError("empty frame was published")
        def clean(self, boxes): pass
    class Page:
        loading, arrived, base, scale, edges, inline, nav = True, time.time(), None, 1.0, False, False, 0
        def status(self): return {"url": "https://a.test/", "title": "x", "back": False, "forward": False}
        def look(self):
            return {"reader": False, "canread": True, "title": "a", "video": False, "tube": None, "field": None, "caret": None,
                    "bits": bits, "y": 0, "still": (0, 0, 0, 0), "moves": None}
    svc = service.Service.__new__(service.Service)
    svc.client, svc.page = Client(), Page()
    svc.later, svc.due, svc.looked, svc.zoom = [], time.time() - 1, 0, 2.0
    svc.last, svc.at, svc.back_to, svc.box, svc.after, svc.moved = {}, None, 0, None, None, None
    svc.cond = threading.Condition()
    soon = []
    svc.left = lambda *a: None; svc.tell = lambda *a: None; svc.soon = lambda *a: soon.append(a)
    svc.noticed = lambda *a: None; svc.reopening = lambda *a: False; svc.visited = lambda *a: None
    svc.where = lambda *a: None; svc.still = lambda client, bits, got: bits; svc.fixed = lambda *a: None; svc.bare = svc.again = 0; svc.remember = lambda *a: None
    svc.see()
    assert bits.iters == 0 and bits.counts >= 1 and soon, ("empty frame walked with any()", bits.iters, bits.counts, soon)


@test
def b21_video_fetch_and_slides_timeout():
    import subprocess, tempfile, shutil
    # fetch(): a film lookup that never returns must stop the repeating message and free self.getting
    svc = service.Service.__new__(service.Service)
    svc.getting, svc.ending, svc.films, svc.client = None, False, None, object()
    said, logs = [], []
    svc.say, svc.log = said.append, logs.append
    gate = threading.Event()
    def stuck_film(movie):
        gate.wait(2); raise RuntimeError("still stuck")
    svc.film = stuck_film
    old_fetch = getattr(service, "FETCH", None)
    service.FETCH = .08
    try:
        svc.fetch({"from": ["https://v.test/1"], "at": 0, "title": ""}, svc.client)
        end = time.monotonic() + .5
        while time.monotonic() < end and svc.getting is not None: time.sleep(.01)
        assert svc.getting is None, ("fetch never gave up", svc.getting)
        assert any("could not be opened" in s for s in said), said
    finally:
        gate.set()
        if old_fetch is None: del service.FETCH
        else: service.FETCH = old_fetch
    # keep_slides(): a slide maker that hangs must be killed and the saving lock released
    svc = service.Service.__new__(service.Service)
    said2, logs2 = [], []
    svc.saving, svc.last, svc.say, svc.log = threading.Lock(), {"url": "https://v.test/1"}, said2.append, logs2.append
    svc.save = lambda name, data: name
    client = types.SimpleNamespace(line=lambda *a: None)
    page = types.SimpleNamespace(status=lambda: {"url": "https://v.test/1"})
    orig_popen = subprocess.Popen; started = []
    def fake_popen(*a, **k):
        p = orig_popen([sys.executable, "-c", "import time; time.sleep(10)"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        started.append(p); return p
    old_slides = getattr(service, "SLIDES", None)
    service.SLIDES = .08
    subprocess.Popen = fake_popen
    try:
        svc.keep_slides(page, client)
        end = time.monotonic() + .6
        while time.monotonic() < end and svc.saving.locked(): time.sleep(.01)
        assert not svc.saving.locked(), "saving lock still held after hung slides child"
        assert any("slides could not be saved" in s for s in said2), said2
    finally:
        subprocess.Popen = orig_popen
        if old_slides is None: del service.SLIDES
        else: service.SLIDES = old_slides
        for p in started:
            if p.poll() is None: p.kill(); p.wait()


class Page:
    """As much of browser.Page as do(), ready() and tell() ask for."""
    loading, side, base, held, short, zoom, dead, fetch = False, False, None, None, False, 2.0, False, None
    def __init__(self, *a, **k): self.w, self.h, self.turned, self.moving = 16, 24, False, types.SimpleNamespace(touched=lambda: None)
    def watch(self, on): pass
    def first(self): pass
    def stop(self): pass
    def pulled(self, *a): return False
    def swipe(self, *a): pass
    def larger(self): return 100
    def js(self, what): return False

def whole(page=None):
    """A service with a client whose other end is `ear`: no socket file, no Chrome, no engine."""
    folder = tempfile.TemporaryDirectory()
    svc = service.Service("", "", os.path.join(folder.name, "state.json"), log=lambda *a: None, page=Page)
    svc.folder, svc.page = folder, page
    svc.live = types.SimpleNamespace(eye_out=(8, 100, 400, 300), open=lambda page: None, stop=lambda: None, playing=lambda: False)
    a, svc.ear = socket.socketpair(); svc.ear.settimeout(.3); svc.client = service.Client(a, 16, 24)
    return svc

def heard(svc):   # the lines that have come, until nothing more does
    got = b""
    try:
        while True: got += svc.ear.recv(65536)
    except socket.timeout: return got.decode().splitlines()


@test
def b22_every_swipe_is_answered():
    """A quick swipe at the page's end: no `drag` came before it and nothing moves. Without an answer the Kindle waits on, and no film begins there."""
    svc = whole(Page()); c = svc.client
    svc.do("swipe", ("8", "20", "8", "4", "300"))
    c.want = c.have = bytes(48); c.full = False
    c.picture(bytes(48), at=svc.at)
    assert "at end 0" in heard(svc), svc.at


@test
def b23_a_new_link_starts_upright():
    """Rotate on and off again: the second one is a new link, that says nothing of Rotate."""
    page = Page(); svc = whole(page); page.turned = True
    svc.do("hello", ())
    assert page.turned is False


@test
def b24_a_new_link_starts_without_a_finger():
    """The link broke while his finger was down: its lift never comes, and `held` would keep the place and all rows for later back."""
    svc = whole(Page()); svc.at = "held"
    svc.do("hello", ())
    assert svc.at is None, svc.at


@test
def b25_a_chrome_that_starts_again_knows_rotate():
    svc = whole(Page()); svc.do("turn", ("1",))
    svc.page = None; svc.open = lambda url: None
    assert svc.ready(None) and svc.page.turned is True


@test
def b26_the_films_place_is_told_again_after_another_address():
    svc = whole(Page()); st = {"url": "https://a.test/1", "title": "x", "back": False, "forward": False}
    svc.tell(svc.client, st, {}); svc.tell(svc.client, st, {})
    assert heard(svc).count("eye 8 100 400 300") == 1
    svc.tell(svc.client, {**st, "url": "https://a.test/2"}, {}); lines = heard(svc)
    assert "eye 8 100 400 300" in lines[lines.index("url https://a.test/2"):], lines


@test
def b27_a_saved_book_is_told_to_the_app_that_is_there():
    """He turned the screen while the article was made: the link that asked is gone."""
    svc = whole(Page()); asked, gate = svc.client, threading.Event()
    svc.page.js = lambda what: {"title": "Book"} if "article" in what else False
    svc.save = lambda name, data: gate.wait(3) and "Book.epub"
    make, service.epub.make = service.epub.make, lambda *a: b""
    try:
        svc.keep(svc.page, asked); other = whole(); svc.client = other.client; gate.set()
        assert "saved Book.epub" in heard(other)
        svc.client = None; svc.saved("Two.epub"); svc.client = other.client; svc.do("hello", ())   # or he had closed Web
        assert "saved Two.epub" in heard(other)
    finally: service.epub.make = make


@test
def b28_chrome_that_dies_twice_in_a_minute_waits():
    svc = whole(); svc.died = time.time() - 30
    svc.lost()
    assert svc.down is True, "started again and again"


@test
def b29_no_page_no_hurry():
    """The sign-in window is open and a look was due: the engine waits, and does not run round and round."""
    asked = []; svc = whole(); svc.signing_in = lambda: asked.append(1) or True
    svc.due, svc.down = time.time() - 1, "sign-in"
    t = threading.Thread(target=svc.run, daemon=True); t.start(); time.sleep(.4)
    with svc.cond: svc.ending = True; svc.cond.notify()
    t.join(3); assert len(asked) < 5, len(asked)


@test
def b30_reload_with_a_place_in_the_address():
    """Reload is `go` with the page's own address. With a `#` in it Chrome would only jump there."""
    did = []
    class Page:
        held, moving = None, types.SimpleNamespace(touched=lambda: None)
        def reload(self): did.append("reload")
        def open(self, url): did.append(url)
    svc = service.Service.__new__(service.Service)
    svc.page, svc.films, svc.acted, svc.touched, svc.last, svc.exit, svc.reopen, svc.wide = Page(), None, 0, 0, {}, None, None, None
    svc.client = types.SimpleNamespace(w=100, h=100, field="", told={"url": service.line_of("url", "https://a.test/x#part")})
    svc.leaves = svc.soon = svc.log = lambda *a: None
    for go in ("https://a.test/x#part", "https://a.test/x#other", "https://a.test/x"): svc.do("go", (go,))
    assert did == ["reload", "https://a.test/x#other", "https://a.test/x"], did


@test
def b31_a_look_that_shows_nothing_new_keeps_what_moved():
    """A list is built again: for one look nothing at all is there, and in that look everything has moved by 300. That picture is not shown, but the next one has to know of it."""
    W, H = 16, 400; full, empty = b"\x5a" * (W // 8 * H), bytes(W // 8 * H); page = Page(); page.arrived, page.scale, page.nav = time.time() - 10, 1.0, 0
    looks = [(empty, [300, 300]), (full, [0, 0])]; heard_of = []
    def look():
        bits, by = looks.pop(0)
        return {"bits": bits, "still": [0, 0, 0, 0], "y": 0, "moves": by, "told": True, "field": None, "caret": None, "tube": None, "pictures": [], "reader": False, "canread": False, "title": "a", "video": False}
    page.look, page.status, page.js = look, lambda: {"url": "https://a.test/", "title": "a", "back": False, "forward": False}, lambda what: None
    svc = whole(page); svc.zoom = 2.0; c = svc.client; c.w, c.h, c.want, c.ahead = W, H, full, 2
    svc.where = lambda client, page, got, st, told: heard_of.append(told)
    for name in ("left", "noticed", "remember", "tell", "visited"): setattr(svc, name, lambda *a: None)
    svc.reopening = lambda *a: False
    for _ in range(2): svc.later, svc.due = [], time.time() - 1; svc.see()
    assert not looks and heard_of == [[600, 600]], heard_of   # rows: twice as many as px


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
