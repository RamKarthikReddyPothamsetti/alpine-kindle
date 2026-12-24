#!/usr/bin/env python3
"""Checks for companion/browser.py findings, without a real Chrome. Run: python3 companion/tests/test_browser.py [NAME ...]"""
import base64, json, os, sys, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import browser
from browser import Chrome, ChromeDead, ChromeError, ChromeTimeout, Page

TESTS = []

def test(fn):
    TESTS.append(fn); return fn


@test
def b01_send_select_oserror_and_reader_survives():
    # send(): select on a closed fd must be ChromeDead, not OSError
    r, w = os.pipe(); os.close(w)
    c = Chrome.__new__(Chrome)
    c.w, c.r, c.lock, c.dead, c.gone, c.open, c.n, c.session = w, r, threading.Lock(), False, False, {}, 0, None
    try:
        try:
            c.send("Test.method", session=None)
            raise AssertionError("send returned")
        except ChromeDead:
            pass
        except OSError as e:
            raise AssertionError("send let OSError escape: %r" % (e,))
    finally:
        try: os.close(r)
        except OSError: pass
    # read(): a bad event or bad JSON must not kill the reader before dead/no_answers
    r, w = os.pipe()
    c = Chrome.__new__(Chrome)
    events = []
    def on_event(m):
        if m.get("method") == "boom": raise RuntimeError("bad event")
        events.append(m)
    c.r, c.w, c.lock, c.dead, c.gone, c.open, c.n = r, w, threading.Lock(), False, False, {}, 0
    c.on_event = on_event
    wait = browser.Wait("x", None)
    c.open[1] = wait
    c.reader = threading.Thread(target=c.read, daemon=True); c.reader.start()
    os.write(w, b'not json\0{"method":"boom"}\0{"method":"fine"}\0')
    os.close(w)
    c.reader.join(2)
    assert not c.reader.is_alive(), "reader did not end"
    assert c.dead and wait.done.is_set(), (c.dead, wait.done.is_set())
    assert {"method": "fine"} in events and {"method": "dead"} in events, events


@test
def b02_stop_keeps_fds_while_reader_blocked():
    r, w = os.pipe()
    helper = os.dup(w)   # a helper keeps the write end: os.read(r) stays blocked
    c = Chrome.__new__(Chrome)
    c.r, c.w, c.lock, c.dead, c.gone, c.open, c.n, c.session = r, w, threading.Lock(), False, False, {}, 0, None
    c.on_event = lambda m: None
    c.call = lambda *a, **k: (_ for _ in ()).throw(ChromeDead("no call in this test"))
    c.p = types.SimpleNamespace(pid=0, wait=lambda *a, **k: True, kill=lambda: None)
    old_killpg = browser.os.killpg
    browser.os.killpg = lambda *a: None
    wait = browser.Wait("x", None); c.open[1] = wait
    c.reader = threading.Thread(target=c.read, daemon=True); c.reader.start()
    time.sleep(.05)
    try:
        c.stop()
        assert c.dead and wait.done.is_set(), (c.dead, wait.done.is_set())
        for fd in (c.r, c.w):
            try: os.fstat(fd)
            except OSError as e: raise AssertionError("stop closed live reader fd %d: %r" % (fd, e))
        assert c.reader.is_alive(), "reader should still be blocked in this test"
    finally:
        browser.os.killpg = old_killpg
        os.close(helper)
        c.reader.join(2)
        for fd in (c.r, c.w):
            try: os.close(fd)
            except OSError: pass


@test
def b03_look_lock_timeout_and_share_js_outside_lock():
    p = Page.__new__(Page)
    p.looking = threading.Lock(); p.look_once = lambda: "ok"
    p.looking.acquire()
    threading.Timer(2.5, p.looking.release).start()
    t0 = time.monotonic(); busy = False
    try: got = p.look()
    except ChromeError as e: busy = bool(e.args and "busy" in str(e))
    elapsed = time.monotonic() - t0
    assert busy and elapsed >= 1.8, ("look did not time out as busy", busy, elapsed)
    # share_view: plain() runs before taking the looking lock; only the screenshot is under it
    p = Page.__new__(Page); p.looking = threading.Lock(); p.shot = None; p.leaving = False
    saw = []
    def js(expr):
        saw.append(p.looking.locked())
        return {"text": "hi"}
    p.js = js
    p.chrome = types.SimpleNamespace(send=lambda *a, **k: types.SimpleNamespace(get=lambda: {"data": base64.b64encode(b"png").decode()}))
    got = p.share_view()
    assert saw == [False], ("the JS ran under the looking lock", saw)
    assert got["text"] == "hi" and got["png"] == b"png", got


@test
def b04_close_page_marks_dead_and_send_refuses():
    calls = []
    p = types.SimpleNamespace(dead=False, stop=lambda: calls.append("stop"))
    svc = __import__("service").Service.__new__(__import__("service").Service)
    svc.page, svc.live = p, types.SimpleNamespace(open=lambda p: calls.append(("live", p)))
    svc.trail, svc.exit, svc.reopen = [1], 2, 3
    svc.close_page()
    assert svc.page is None and getattr(p, "dead", False) is True and calls == [("live", None), "stop"], (svc.page, getattr(p, "dead", None), calls)
    c = Chrome.__new__(Chrome)
    c.dead, c.gone, c.lock, c.open, c.n, c.session, c.w = True, False, threading.Lock(), {}, 0, None, -1
    try: c.send("Test.method", session=None)
    except ChromeDead: pass
    else: raise AssertionError("send on dead Chrome did not raise ChromeDead")


@test
def b05_run_finally_cleans_live_and_page():
    import service as sm
    calls = []
    svc = sm.Service.__new__(sm.Service)
    svc.ending, svc.cond, svc.inbox = False, threading.Condition(), __import__("collections").deque([("x", ())])
    svc.live = types.SimpleNamespace(stop=lambda: calls.append("live"))
    svc.ready = lambda got: (_ for _ in ()).throw(KeyboardInterrupt())
    svc.close_page = lambda: calls.append("page")
    try: svc.run()
    except KeyboardInterrupt: pass
    assert calls == ["live", "page"], calls


@test
def b14_leave_and_other_words_clear_held():
    p = Page.__new__(Page)
    p.leaving, p.held, p.backed = False, [1, 0, [0, 0], True, 0], "old"
    p.chrome = types.SimpleNamespace(give_up=lambda *a: None)
    p.leave()
    assert p.held is None, p.held
    # a drag held across a tap in service.do must be cleared by a word other than drag/swipe
    import service as sm
    class P:
        held = [3, 0, [0, 0], True, 0]
        moving = types.SimpleNamespace(touched=lambda: None)
        def tap(self, *a): pass
        def movie(self, *a): return None
        def mark(self, *a): return None
        def turn(self, *a): pass
    svc = sm.Service.__new__(sm.Service)
    pg = P(); cl = types.SimpleNamespace(w=100, h=100, line=lambda *a, **k: None, field="")
    svc.page, svc.client = pg, cl
    svc.acted = svc.touched = svc.hold = svc.vs = 0
    svc.last, svc.exit, svc.reopen, svc.trail, svc.visited = {}, None, None, [], 0
    svc.leaves = lambda *a: None
    svc.soon = lambda *a: None
    svc.films = None
    svc.do("tap", ("10", "10"))
    assert pg.held is None, pg.held


@test
def b16_request_blocks_bad_document_scheme():
    p = Page.__new__(Page)
    p.answer = lambda req: ("Fetch.continueRequest", {"requestId": req["requestId"]})
    sent = []
    p.chrome = types.SimpleNamespace(send=lambda *a, **k: sent.append((a, k)), session="sess")
    p.refuse = lambda scheme: sent.append(("refuse", scheme))
    # file:// top-level navigation at the Request stage must be failed, not continued
    p.request({"requestId": "1", "resourceType": "Document", "request": {"url": "file:///etc/passwd"}}, "sess")
    assert any(a[0] == "Fetch.failRequest" for a, k in sent if isinstance(a, tuple) and a[0] == "Fetch.failRequest"), sent
    # the one local start page still passes
    sent.clear()
    p.request({"requestId": "2", "resourceType": "Document", "request": {"url": browser.START_URL}}, "sess")
    assert any(a[0] == "Fetch.continueRequest" for a, k in sent if isinstance(a, tuple)), sent
    # an http request still goes to the test answer hook
    sent.clear()
    p.request({"requestId": "3", "resourceType": "Document", "request": {"url": "https://example.com/"}}, "sess")
    assert any(a[0] == "Fetch.continueRequest" for a, k in sent if isinstance(a, tuple)), sent


@test
def b22_field_prefers_last_frame():
    p = Page.__new__(Page)
    p.frames = {"a": 1, "b": 2}
    seen = []
    def js(expr, s):
        if expr == "alpine.field()": return "frame"
        seen.append(s)
        return ["[0]", "text"] if s == "b" else None
    p.js = js
    got = p.field("frame")
    assert got == ("b[0]", "text"), got
    seen.clear()
    got = p.field("frame")
    assert got == ("b[0]", "text") and seen == ["b"], ("every frame asked again", seen)


@test
def b20_fetch_missing_data_and_join():
    p = Page.__new__(Page)
    p.frame = "f"
    calls = []
    parts = [{"data": base64.b64encode(b"ab").decode(), "base64Encoded": True, "eof": False},
             {"base64Encoded": False, "eof": True},   # no data key
             {"data": base64.b64encode(b"cd").decode(), "base64Encoded": True, "eof": True}]
    class C:
        def call(self, method, params=None, *a, **k):
            calls.append(method)
            if method == "Network.loadNetworkResource": return {"resource": {"success": True, "stream": "h"}}
            if method == "IO.read": return parts.pop(0)
            if method == "Page.getResourceContent": raise ChromeError("no cache")
            return {}
    p.chrome = C()
    got = p.fetch("https://example.com/pic")
    assert got == b"ab", (got, calls)


@test
def b21_a_window_that_closes_itself_leaves_nobody_waiting():
    r, w = os.pipe()
    c = Chrome.__new__(Chrome)
    c.r, c.w, c.lock, c.dead, c.gone, c.open, c.n, c.session = r, w, threading.Lock(), False, False, {}, 0, "window"
    p = Page.__new__(Page)
    p.chrome, p.live, p.frames, p.worlds = c, None, {}, {}
    p.lost_tab, p.hidden_tab = lambda s: s == "window", lambda s: None
    asked, other = c.send("Runtime.evaluate"), c.send("Runtime.evaluate", session="behind")
    p.event({"method": "Target.detachedFromTarget", "params": {"sessionId": "window"}})
    try: asked.get(.2); raise AssertionError("an answer from a window that is gone")
    except ChromeError: pass   # and not ChromeTimeout
    assert not other.done.is_set(), "the page behind it still answers"
    os.close(r); os.close(w)


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed)
    return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
