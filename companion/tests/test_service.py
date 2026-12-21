#!/usr/bin/env python3
"""Checks for companion/service.py findings, without a real Chrome. Run: python3 companion/tests/test_service.py [NAME ...]"""
import os, sys, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import service

TESTS = []
def test(fn): TESTS.append(fn); return fn


@test
def b17_see_drops_picture_when_url_changed_during_look():
    class Client:
        ahead, live, keys, field, w, h = False, True, 0, "", 8, 8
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
                    "bits": b"\x00" * 8, "y": 0}
        def dragged(self): return (0, 0)
    svc = service.Service.__new__(service.Service)
    svc.client, svc.page = Client(), Page()
    svc.later, svc.due, svc.looked, svc.zoom = [], time.time() - 1, 0, 2.0
    svc.last, svc.at, svc.back_to, svc.box, svc.after = {}, None, 0, None, None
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
    svc.still = lambda client, bits: bits
    svc.see()
    assert not svc.client.pics, ("old picture published under the new URL", svc.client.pics)
    assert not svc.last and not remembered, (svc.last, remembered)
    assert soon, "no new look was asked for"


@test
def b18_cdp_trips_reuse_status_when_no_navigation():
    class Client:
        ahead, live, keys, field, w, h = False, True, 0, "", 8, 8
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
                    "bits": b"\x00" * 8, "y": 0}
        def dragged(self): return (0, 0)
    svc = service.Service.__new__(service.Service)
    svc.client, svc.page = Client(), Page()
    svc.later, svc.due, svc.looked, svc.zoom = [], time.time() - 1, 0, 2.0
    svc.last, svc.at, svc.back_to, svc.box, svc.after = {}, None, 0, None, None
    svc.cond = threading.Condition()
    for name in ("left", "noticed", "remember"): setattr(svc, name, lambda *a: None)
    svc.tell = lambda *a: None; svc.soon = lambda *a: None
    svc.reopening = lambda *a: False; svc.visited = lambda *a: None
    svc.where = lambda *a: None; svc.still = lambda client, bits: bits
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
        ahead, live, keys, field, w, h = False, True, 0, "", 8, 8
        def line(self, *a, **k): pass
        def picture(self, *a, **k): raise AssertionError("empty frame was published")
        def clean(self, boxes): pass
    class Page:
        loading, arrived, base, scale, edges, inline, nav = True, time.time(), None, 1.0, False, False, 0
        def status(self): return {"url": "https://a.test/", "title": "x", "back": False, "forward": False}
        def look(self):
            return {"reader": False, "canread": True, "title": "a", "video": False, "tube": None, "field": None, "caret": None,
                    "bits": bits, "y": 0}
    svc = service.Service.__new__(service.Service)
    svc.client, svc.page = Client(), Page()
    svc.later, svc.due, svc.looked, svc.zoom = [], time.time() - 1, 0, 2.0
    svc.last, svc.at, svc.back_to, svc.box, svc.after = {}, None, 0, None, None
    svc.cond = threading.Condition()
    soon = []
    svc.left = lambda *a: None; svc.tell = lambda *a: None; svc.soon = lambda *a: soon.append(a)
    svc.noticed = lambda *a: None; svc.reopening = lambda *a: False; svc.visited = lambda *a: None
    svc.where = lambda *a: None; svc.still = lambda client, bits: bits; svc.remember = lambda *a: None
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


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
