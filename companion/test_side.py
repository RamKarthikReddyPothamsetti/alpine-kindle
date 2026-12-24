#!/usr/bin/env python3
"""Checks for the sideways film half (TASK.md d19-side-m). Run: python3 companion/test_side.py [NAME ...]"""
import base64, os, random, socket, sys, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import browser, live, moving, picture, service

TESTS = []
def test(fn): TESTS.append(fn); return fn


def slow_turn(bits, w, h):
    """Plain reference: glass x = h - 1 - page y, glass y = page x."""
    inrow, outrow = w // 8, h // 8
    out = bytearray(w * h // 8)
    for py in range(h):
        row = bits[py * inrow:(py + 1) * inrow]
        for px in range(w):
            if row[px >> 3] & (0x80 >> (px & 7)):
                gx, gy = h - 1 - py, px
                out[gy * outrow + (gx >> 3)] |= 0x80 >> (gx & 7)
    return bytes(out)


@test
def turn_matches_slow_and_is_fast():
    r = random.Random(7)
    for w, h in ((8, 8), (16, 8), (8, 16), (24, 16), (40, 24), (64, 32), (72, 40), (128, 96), (1448, 1072)):
        bits = r.randbytes(w * h // 8)
        got, want = picture.turn(bits, w, h), slow_turn(bits, w, h)
        assert got == want, ("turn differs", w, h)
        assert len(got) == h * w // 8
    big = r.randbytes(1448 * 1072 // 8)
    best = 1e9
    for _ in range(5):
        t = time.perf_counter(); got = picture.turn(big, 1448, 1072); best = min(best, time.perf_counter() - t)
    assert got == slow_turn(big, 1448, 1072)
    assert best < 0.080, ("turn too slow: %.1f ms" % (best * 1e3))


@test
def point_and_mark_at_corners_and_middle_and_back():
    def mk(side):
        p = browser.Page.__new__(browser.Page)
        p.w, p.h, p.zoom, p.scale, p.side = 1072, 1448, 2.0, 1.0, side
        return p
    p = mk(True)
    def page_of_glass(x, y): return y, p.w - 1 - x
    def glass_of_page(x, y): return p.w - 1 - y, x
    for gx, gy in ((0, 0), (p.w - 1, 0), (0, p.h - 1), (p.w - 1, p.h - 1), (p.w // 2, p.h // 2)):
        px, py = page_of_glass(gx, gy)
        at = p.point(gx, gy)
        assert at == {"x": px / p.zoom, "y": py / p.zoom}, (gx, gy, at)
        # there and back
        assert glass_of_page(round(at["x"] * p.zoom), round(at["y"] * p.zoom)) == (gx, gy)
    # mark: page box -> glass box, clamped to the page, and back
    ph = p.w   # page height = glass width (1072)
    boxes = [(0, 0, 100, 80), (1348, 0, 100, 80), (0, 992, 100, 80), (1348, 992, 100, 80), (674, 496, 100, 80)]
    for l, t, w, h in boxes:
        p.js = lambda expr, b=(l, t, w, h): list(b)
        got = p.mark(0, 0)
        want = (ph - (t + h), l, h, w)
        assert got == want, (l, t, w, h, got, want)
        gx, gy, gw, gh = got
        back = (gy, gy + gh, ph - gx - gw, ph - gx)   # page (l, r, t, b)
        assert back == (l, l + w, t, t + h), (back, (l, l + w, t, t + h))
    p.js = lambda expr: [0, 0, p.h, p.w]
    assert p.mark(0, 0) == (0, 0, p.w, p.h)
    # upright stays as it was
    u = mk(False)
    assert u.point(100, 200) == {"x": 50.0, "y": 100.0}
    u.js = lambda expr: [8, 16, 24, 32]
    assert u.mark(0, 0) == (8, 16, 24, 32)


@test
def place_turns_box_but_not_part():
    lv = live.Live.__new__(live.Live)
    lv.page = types.SimpleNamespace(w=1072, h=1448, zoom=2.0, side=True)
    lv.eye, lv.holds, lv.up = ("s", 1), {}, {}
    view = [0, 0, 1448 / 2, 1072 / 2, 1]

    def one(x, y, w, h, part=(0, 0, 1, 1)):
        e = {"r": [x / 2, y / 2, w / 2, h / 2], "part": list(part), "over": [0, 0, 0], "film": [1920, 1080],
             "view": view, "top": True}
        got = lv.place(e)
        assert got is not None, (x, y, w, h)
        box, gotpart = got
        # reference in page dots, then turn and steps of 8 / 16 / 2 and glass limits
        l, t = max(0, x), max(0, y); r, b = min(1448, x + w), min(1072, y + h)
        if l >= r or t >= b or (r - l) * (b - t) < w * h / 2: assert lv.place(e) is None
        l, t, r, b = 1072 - b, l, 1072 - t, r
        X, Y = int(l + .5) // 8 * 8, int(t + .5)
        W = min(int(r - X + 15.5) // 16 * 16, (1072 - X) // 16 * 16)
        H = min(int(b - Y + 1.5) // 2 * 2, (1448 - Y) // 2 * 2)
        assert box == (X, Y, W, H), (box, (X, Y, W, H))
        assert all(0 <= v for v in box) and box[0] + box[2] <= 1072 and box[1] + box[3] <= 1448
        return box, gotpart

    for x, y, w, h in ((20, 20, 300, 200), (1128, 20, 300, 200), (20, 852, 300, 200), (1128, 852, 300, 200), (574, 436, 300, 200)):
        box, part = one(x, y, w, h)
        assert part == [0, 0, 1, 1]
        X, Y, W, H = box
        inv = (Y, 1072 - X - W, Y + H, 1072 - X)   # glass -> page [l, r) x [t, b)
        assert inv[0] <= x and inv[1] <= y and inv[2] >= x + w and inv[3] >= y + h, (inv, (x, y, x + w, y + h))
        assert inv[0] >= x - 16 and inv[1] >= y - 16 and inv[2] <= x + w + 16 and inv[3] <= y + h + 16
    # part stays in the film's own directions when the view cuts the box
    box, part = one(-200, 100, 400, 300, (0.2, 0.3, 0.5, 0.5))
    assert part == [0.45, 0.3, 0.25, 0.5], part


def make_png(w, h):
    bits = bytes(((i * 73) ^ (i >> 3) * 19) & 0xFF for i in range(w * h // 8))
    return picture.to_png(bits, w, h), bits


class Shot:
    def __init__(self, png): self.png = png
    def get(self): return {"data": base64.b64encode(self.png).decode()}


class FakeChrome:
    def __init__(self, page):
        self.page, self.metrics, self.calls = page, [page.shape()], []
    def call(self, method, params=None, *a, **k):
        self.calls.append((method, params))
        if method == "Emulation.setDeviceMetricsOverride": self.metrics.append(params)
    def send(self, method, params=None, *a, **k):
        m = self.metrics[-1]
        w, h = round(m["width"] * m["deviceScaleFactor"]), round(m["height"] * m["deviceScaleFactor"])
        return Shot(make_png(w, h)[0])


@test
def look_once_sideways_back_and_high_film():
    p = browser.Page.__new__(browser.Page)
    p.w, p.h, p.zoom = 16, 24, 1.0
    p.turned, p.side, p.base = True, False, None
    p.leaving, p.shot, p.edges, p.inline, p.rows = False, None, False, False, False
    p.moves, p.told = [0, 0], False
    p.scale, p.lit, p.short, p.bits = 1.0, False, False, None
    p.moving, p.tones, p.verdicts = moving.Moving(), {}, picture.Verdicts()
    p.field = lambda got=None: None
    p.refuse = lambda scheme: None
    p.chrome = FakeChrome(p)
    state = {"full": True}
    def got():
        return {"reader": False, "canread": False, "title": "x", "video": False, "tube": None, "field": None, "caret": None,
                "place": (0, 0, 1.0), "there": [0, 0, 1.0, state["full"], 536, 724], "refused": [], "short": False, "thumbs": False, "lit": False, "pictures": [], "over": {}, "signs": [],
                "full": state["full"], "still": (0, 0)}
    def js(expr):
        there = got()["there"]
        return there if expr == "alpine.there()" else [there, [], [], None, {}] if expr.startswith("[alpine.there()") else got()
    p.js = js
    # turned on and film full screen: first look sets the side and asks for another one
    assert p.look_once() is None
    assert p.side is True and p.bits is None
    m = p.chrome.metrics[-1]
    assert m["width"] == 24 and m["height"] == 16 and m["screenOrientation"] == {"type": "landscapePrimary", "angle": 90}, m
    res = p.look_once()
    assert res is not None and p.side is True and p.bits is res["bits"]
    _, page_bits = make_png(24, 16)
    assert res["bits"] == picture.turn(page_bits, 24, 16) and len(res["bits"]) == 16 * 24 // 8
    # out of full screen: comes back upright
    state["full"] = False
    assert p.look_once() is None and p.side is False and p.bits is None
    m = p.chrome.metrics[-1]
    assert m["width"] == 16 and m["height"] == 24 and "screenOrientation" not in m, m
    res = p.look_once()
    _, up_bits = make_png(16, 24)
    assert res is not None and res["bits"] == up_bits and p.side is False
    # a film higher than wide in full screen stays upright
    n = len(p.chrome.metrics)
    state["full"] = False
    res = p.look_once()
    assert res is not None and p.side is False and len(p.chrome.metrics) == n


class FakeConn:
    def __init__(self): self.data = bytearray(); self.closed = False
    def sendall(self, b): self.data += b
    def shutdown(self, how): pass
    def settimeout(self, t): pass


def recv_until_frame(sock, timeout=3):
    sock.settimeout(timeout); buf = b""; lines = []
    while True:
        chunk = sock.recv(65536)
        if not chunk: raise RuntimeError("closed")
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if line.startswith(b"frame "):
                n = int(line.split()[-1])
                while len(buf) < n: buf += sock.recv(65536)
                return [x.decode() for x in lines], line.decode(), buf[:n]
            lines.append(line)


@test
def service_side_before_picture_and_new_client():
    page = types.SimpleNamespace(side=True, loading=False, larger=lambda: 100)
    svc = service.Service.__new__(service.Service)
    svc.page, svc.zoom = page, 2.0
    st = {"url": "https://a.test/", "title": "x", "back": False, "forward": False}
    got = {"reader": False, "canread": True, "title": "x", "video": False, "still": (5, 7, 0, 0)}
    bits1, bits2 = bytes(16 * 24 // 8), b"\xff" * (16 * 24 // 8)
    a, b = socket.socketpair()
    c1 = service.Client(a, 16, 24); svc.client = c1
    try:
        svc.tell(c1, st, got); c1.picture(bits1, fixed=svc.fixed(c1, page, got))
        lines, frame, data = recv_until_frame(b)
        raw = picture.unpackbits(data) if frame.split()[-2] == "pb" else data
        assert "side 1" in lines and frame.startswith("frame 1 ") and raw == bits1, (lines, frame)
        assert "still 24 0 0 0" in lines and "still 5 7 0 0" not in lines, lines
        # a change back to upright is told before the next picture
        c1.on_screen(1); page.side = False
        svc.tell(c1, st, got); c1.picture(bits2, fixed=svc.fixed(c1, page, got))
        lines2, frame2, data2 = recv_until_frame(b)
        raw2 = picture.unpackbits(data2) if frame2.split()[-2] == "pb" else data2
        assert "side 0" in lines2 and "still 5 7 0 0" in lines2 and frame2.startswith("frame 2 ") and raw2 == bits2, (lines2, frame2)
        # a new client while sideways is told side 1 before its first picture
        page.side = True
        a2, b2 = socket.socketpair(); c2 = service.Client(a2, 16, 24); svc.client = c2
        try:
            svc.tell(c2, st, got); c2.picture(bits1)
            lines3, frame3, _ = recv_until_frame(b2)
            assert lines3 and lines3[0] == "side 1" and frame3.startswith("frame 1 "), (lines3, frame3)
        finally:
            c2.close(); b2.close()
        # a new client upright gets no side line
        page.side = False
        a3, b3 = socket.socketpair(); c3 = service.Client(a3, 16, 24); svc.client = c3
        try:
            svc.tell(c3, st, got); c3.picture(bits1)
            lines4, frame4, _ = recv_until_frame(b3)
            assert not any(l.startswith("side ") for l in lines4), lines4
        finally:
            c3.close(); b3.close()
    finally:
        c1.close(); b.close()


@test
def dark_page_reaches_the_film_and_drawn_goes_with_the_picture():
    assert service.understand("dark 1") == ("dark", ("1",)) and service.understand("dark 2") is None
    page = FakePage(); svc = bare_service(page); got = {"still": (0, 0, 0, 0), "film": 100, "drawn": True}
    assert not live.dark(page); svc.do("dark", ("1",)); assert live.dark(page)
    # the film that plays begins anew when the page has become dark, and is told so
    lv, began = live.Live.__new__(live.Live), []
    e = {"s": "play", "top": 1, "over": (0, 0, 0), "cover": 0, "pace": 1, "film": (640, 360)}
    lv.eye, lv.eyes, lv.up, lv.page, lv.web, lv.waits, lv.alone, lv.paused = "k", {"k": e}, {}, page, True, None, None, None
    lv.app = types.SimpleNamespace(heard=time.monotonic(), view=[0, 0, 640, 360]); lv.box = (0, 0, 640, 360); lv.was, lv.since = ((0, 0, 640, 360), "part"), 0
    lv.place, lv.eye_box, lv.sharpen, lv.announce = lambda e: lv.was, lambda e: live.NONE, lambda *a: None, lambda *a: None
    lv.beat, lv.hold, lv.begin = lambda *a: None, lambda: None, lambda e, part: began.append(live.dark(lv.page))
    lv.film = types.SimpleNamespace(shut=False, pace=1, part="part", side=False, dark=False); lv.think()
    assert began == [True], began
    lv.film.dark = True; lv.think(); assert len(began) == 1
    # `drawn` is what the picture on the Kindle shows: while the film plays the old one stays in its place, and so does the word
    svc.film_at, svc.client.want = 100, None
    svc.still(svc.client, b"", got); assert svc.fixed(svc.client, page, got).endswith(b"drawn 1\n")
    svc.box, svc.client.want = (0, 0, 8, 1), bytes(1072 * 1448 // 8)
    svc.still(svc.client, svc.client.want, {**got, "drawn": False}); assert svc.fixed(svc.client, page, got).endswith(b"drawn 1\n")
    svc.box = None; svc.still(svc.client, svc.client.want, {**got, "drawn": False}); assert svc.fixed(svc.client, page, got).endswith(b"drawn 0\n")


class FakePage:
    def __init__(self):
        self.w, self.h, self.zoom = 1072, 1448, 2.0
        self.loading, self.base, self.scale, self.edges, self.inline = False, None, 1.0, False, False
        self.side, self.turned = False, False
        self.arrived = time.time() - 10
        self.moving = moving.Moving(); self.held = None; self.backed = None
        self.full_js = False; self.fs_queries = 0; self.exits = 0; self.js_calls = []
    def js(self, expr):
        self.js_calls.append(expr)
        if expr == "!!document.fullscreenElement": self.fs_queries += 1; return self.full_js
        if expr.startswith("document.exitFullscreen()"): self.exits += 1; return None
        raise AssertionError("unexpected js: " + expr)
    def larger(self): return 100
    def status(self): return {"url": "https://a.test/", "title": "x", "back": False, "forward": False}


class FakeLive:
    def __init__(self, playing=True): self.is_playing = playing; self.full_calls = 0
    def playing(self): return self.is_playing
    def full(self): self.full_calls += 1; return self.is_playing


def bare_service(page, live_obj=None):
    svc = service.Service.__new__(service.Service)
    svc.page, svc.client = page, FakeClient()
    svc.live, svc.last, svc.zoom = live_obj, {}, 2.0
    svc.later, svc.due, svc.cond = [], None, threading.Condition()
    svc.soon = lambda *a: svc.later.append(a)
    svc.at, svc.box, svc.back_to, svc.reopen, svc.exit = None, None, 0, None, None
    svc.getting, svc.wanted, svc.stands, svc.after, svc.acted = None, 0, 0, None, 0
    svc.leaves = lambda *a: None
    svc.back_calls = []
    svc.back = lambda page: (svc.back_calls.append(1), False)[1]
    svc.log = lambda *a: None
    return svc


class FakeClient:
    def __init__(self):
        self.w, self.h, self.lines, self.pics = 1072, 1448, [], []
        self.field, self.ahead, self.live, self.keys = "", False, False, 0
    def line(self, word, text="", once=False): self.lines.append((word, text, once))
    def picture(self, *a, **k): self.pics.append((a, k))
    def clean(self, boxes): pass
    def wake(self): pass


@test
def service_turn_all_states_and_back_from_full():
    page = FakePage(); live_obj = FakeLive(True); svc = bare_service(page, live_obj)
    # turn 1, film plays, not full screen: ask live.js full()
    svc.do("turn", ("1",))
    assert page.turned is True and live_obj.full_calls == 1
    assert svc.later and svc.later[-1][0] == 0, svc.later
    # turn 1 while already in full screen: no full request
    page.full_js = True; live_obj.full_calls = 0
    svc.do("turn", ("1",))
    assert page.turned is True and live_obj.full_calls == 0
    # turn 1 with no film playing: no full request
    page.full_js = False; live_obj.is_playing = False; live_obj.full_calls = 0
    svc.do("turn", ("1",))
    assert page.turned is True and live_obj.full_calls == 0
    # right after connecting the app only tells where Rotate stands: no full request, not later either
    live_obj.is_playing = True; svc.client.born = service.time.time(); svc.do("turn", ("1",))
    assert page.turned is True and live_obj.full_calls == 0 and svc.turn_by == 0
    svc.client.born = 0
    # turn 0: upright, no full request, look at once
    live_obj.is_playing = True; svc.later.clear()
    svc.do("turn", ("0",))
    assert page.turned is False and live_obj.full_calls == 0 and svc.later[-1][0] == 0
    assert service.understand("turn 1") == ("turn", ("1",)) and service.understand("turn 2") is None

    # back in full screen from the last look leaves it and nothing else
    page.full_js = False; page.exits = 0; svc.back_calls.clear(); svc.client.lines.clear()
    svc.last = {"full": True}
    svc.do("back", ())
    assert page.exits == 1 and not svc.back_calls and not svc.client.lines
    # back when the last look had no full, but the page says it is full now
    svc.last = {}; page.full_js = True; page.exits = 0
    svc.do("back", ())
    assert page.exits == 1 and not svc.back_calls
    # not full screen: the normal Back runs (and says leave when there is nothing before)
    page.full_js = False; page.exits = 0; svc.back_calls.clear(); svc.client.lines.clear()
    svc.do("back", ())
    assert page.exits == 0 and svc.back_calls and ("leave", "", False) in svc.client.lines
    # sideways: drag / swipe / pinch are ignored, turn on the page is a plain tap
    svc2 = bare_service(FakePage()); svc2.page.side = True
    called = []
    svc2.page.drag = lambda *a: called.append("drag"); svc2.page.swipe = lambda *a: called.append("swipe"); svc2.page.pinch = lambda *a: called.append("pinch")
    svc2.do("drag", ("1", "2", "3")); svc2.do("swipe", ("1", "2", "3", "4", "500")); svc2.do("pinch", ("1", "2", "1000", "3", "4"))
    assert not called and svc2.at is None
    # no read ahead while sideways
    svc3 = service.Service.__new__(service.Service); svc3.page = types.SimpleNamespace(side=True); svc3.zoom = 2.0
    cl = types.SimpleNamespace(ahead=True, a=None, h=1448, w=1072)
    assert svc3.where(cl, svc3.page, {}, {"url": "x"}) is None


@test
def live_full_asks_with_a_user_gesture():
    class Chrome:
        def __init__(self): self.sent = []
        def send(self, method, params=None, session="page", then=None): self.sent.append((method, params, session))
    page = types.SimpleNamespace(chrome=Chrome())
    lv = live.Live.__new__(live.Live)
    lv.page, lv.log = page, lambda *a: None
    lv.eye, lv.eyes = ("s", 7), {("s", 7): {"s": "play"}}
    assert lv.full() is True
    assert page.chrome.sent == [("Runtime.evaluate", {"expression": "alpineLive.full()", "contextId": 7, "userGesture": True}, "s")], page.chrome.sent
    # no film / not playing: nothing is asked
    lv.eyes[("s", 7)] = {"s": "pause"}
    assert lv.full() is False and len(page.chrome.sent) == 1
    lv.eye, lv.eyes = None, {}
    assert lv.full() is False and len(page.chrome.sent) == 1


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        t = time.monotonic()
        try: fn(); print("ok   %s (%.2f s)" % (fn.__name__, time.monotonic() - t), flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
