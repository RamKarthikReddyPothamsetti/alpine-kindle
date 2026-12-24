#!/usr/bin/env python3
"""Small regression tests for the repairs in FINDINGS-mac.md and the companion scan. Run: python3 companion/test_repairs.py [NAME ...]"""
import contextlib, importlib.machinery, importlib.util, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
TESTS = []


def test(fn):
    TESTS.append(fn); return fn


@contextlib.contextmanager
def chdir(path):
    old = os.getcwd()
    os.chdir(path)
    try: yield
    finally: os.chdir(old)


def alpine_module():
    loader = importlib.machinery.SourceFileLoader("alpine_cli", os.path.join(HERE, "alpine"))
    spec = importlib.util.spec_from_loader("alpine_cli", loader)
    mod = importlib.util.module_from_spec(spec); loader.exec_module(mod); return mod


@test
def test_finding02_alpine_slides_unique_dest():
    import slides
    mod = alpine_module()
    d = tempfile.mkdtemp(prefix="repair-slides-"); old = os.getcwd()
    try:
        with open(os.path.join(d, "My Talk.epub"), "wb") as f: f.write(b"OLD BOOK")
        orig = slides.book
        def fake_book(source, work, tell):
            p = os.path.join(work, "My Talk.epub")
            with open(p, "wb") as f: f.write(b"NEW BOOK")
            return p
        slides.book = fake_book
        try:
            with chdir(d): rc = mod.slides_cmd("source")
        finally: slides.book = orig
        assert rc == 0
        assert open(os.path.join(d, "My Talk.epub"), "rb").read() == b"OLD BOOK", "existing EPUB overwritten"
        assert open(os.path.join(d, "My Talk 2.epub"), "rb").read() == b"NEW BOOK", sorted(os.listdir(d))
    finally:
        os.chdir(old); shutil.rmtree(d, ignore_errors=True)


@test
def test_finding04_video_broken_never_overwritten():
    import video
    d = tempfile.mkdtemp(prefix="repair-broken-")
    try:
        films = video.Films(d)
        for text, id in (("{first broken", "a"), ("{second broken", "b")):
            with open(films.path, "w") as f: f.write(text)
            with films.change() as l: l.append({"id": id})
        assert open(films.path + ".broken").read() == "{first broken"
        assert open(films.path + ".broken.2").read() == "{second broken"
    finally: shutil.rmtree(d, ignore_errors=True)


@test
def test_finding05_service_remember_fsync():
    import service
    d = tempfile.mkdtemp(prefix="repair-state-")
    try:
        svc = service.Service.__new__(service.Service)
        svc.state = os.path.join(d, "state.json"); svc.remembered = None
        svc.page = types.SimpleNamespace(failed=False, loading=False)
        calls = []
        orig = os.fsync
        def spy(fd): calls.append(fd); return orig(fd)
        os.fsync = spy
        try: svc.remember("https://example.com/a", 1234)
        finally: os.fsync = orig
        assert json.load(open(svc.state)) == {"url": "https://example.com/a", "y": 1234}
        assert calls, "no fsync before replace"
        assert os.listdir(d) == ["state.json"], os.listdir(d)
    finally: shutil.rmtree(d, ignore_errors=True)


@test
def test_finding06_video_cue_overflow():
    import video
    srt = "1\n9999999:00:00,000 --> 9999999:00:01,000\nHello\n\n2\n00:00:01,000 --> 00:00:02,000\nOk\n"
    cues = video.tidy(video.parse(srt))
    assert all(0 <= a <= b <= 0xffffffff for a, b, _ in cues), cues
    assert any(s == "Ok" for _, _, s in cues), cues
    # a bad cue given straight to the app must not end the sender thread
    class Pics:
        gen, at, rate, ahead, fields, cue = 1, 0, 12, 8000, 4, 0
        def __init__(self): self.have = [(0, 1000, b"\x00")]; self.sent = 0
        def take(self): return self.have.pop(0) if self.have else None
        def time_of(self, n): return 0
    class Clock:
        since = 0
        def guess(self): return 0
    a_sock, b_sock = socket.socketpair()
    try:
        app = video.App(a_sock)
        app.film = (Pics(), Clock(), [(0, 7200000000, "Hello"), (1000, 2000, "Fine")])
        app.wake()
        b_sock.settimeout(2)
        data = b_sock.recv(100000)
        assert data and data[:1] in (b"F", b"S"), "sender ended or sent nothing: %r" % (data[:20],)
    finally:
        for s in (a_sock, b_sock):
            try: s.close()
            except OSError: pass


@test
def test_finding07_video_slower_no_lower_rate():
    import video
    svc = video.Service.__new__(video.Service)
    svc.most, svc.rate = 24, 12
    logs, began, held, said = [], [], [], []
    svc.log = logs.append
    svc.begin = lambda *a, **k: began.append((a, k))
    svc.hold = lambda *a, **k: held.append((a, k))
    svc.notice = said.append
    svc.clock = types.SimpleNamespace(place=lambda: 42000, guess=lambda: 42000)
    svc.slower()
    assert svc.rate == 12 and not began, (svc.rate, began)
    assert held, "no refill hold"
    assert not any("12 a second" in l for l in logs), logs


@test
def test_finding08_ai_disk_full_replies():
    import ai
    d = tempfile.mkdtemp(prefix="repair-ai-")
    try:
        svc = ai.Service(d, lambda s: None)
        tid = "abcd1234"
        with open(os.path.join(svc.ai_dir, tid + ".json"), "w") as f:
            json.dump({"id": tid, "title": "", "when": 0, "turns": []}, f)
        def bad(talk): raise OSError(28, "No space left on device")
        svc._write_talk = bad
        a_sock, b_sock = socket.socketpair()
        t = threading.Thread(target=svc.talk, args=(a_sock,), daemon=True); t.start()
        try:
            b_sock.settimeout(3)
            b_sock.sendall(json.dumps({"do": "hello", "v": 1}).encode() + b"\n")
            b_sock.sendall(json.dumps({"do": "ask", "id": tid, "text": "Question"}).encode() + b"\n")
            buf = b""
            end = time.monotonic() + 2
            while time.monotonic() < end and b"\n" not in buf:
                try: chunk = b_sock.recv(4096)
                except socket.timeout: break
                if not chunk: break
                buf += chunk
            got = [json.loads(l) for l in buf.decode().splitlines() if l]
            assert got, "connection closed with no reply"
            assert any((m.get("is") == "done" and m.get("ok") is False) or m.get("is") == "say" for m in got), got
        finally: b_sock.close()
    finally: shutil.rmtree(d, ignore_errors=True)


@test
def test_finding09_alpine_sync_send_exit_code():
    d = tempfile.mkdtemp(prefix="repair-alpine-")
    try:
        ssh = os.path.join(d, "fakessh"); open(ssh, "w").write("#!/bin/sh\nexit 255\n"); os.chmod(ssh, 0o755)
        home = os.path.join(d, "home"); os.makedirs(home)
        env = dict(os.environ, HOME=home, ALPINE_DIR=os.path.join(d, "run"), ALPINE_SSH=ssh)
        r = subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "sync"], capture_output=True, text=True, env=env, timeout=15)
        assert r.returncode != 0, (r.returncode, r.stdout)
        f = os.path.join(d, "a.txt"); open(f, "w").write("hello")
        r = subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "send", f], capture_output=True, text=True, env=env, timeout=15)
        assert r.returncode != 0, (r.returncode, r.stdout)
    finally: shutil.rmtree(d, ignore_errors=True)


@test
def test_finding10_ai_markdown_parentheses():
    import ai
    assert ai.markdown("[Foo](https://en.wikipedia.org/wiki/Foo_(bar))") == "Foo"
    assert ai.markdown("See [the page](https://example.com/a_(b)/c) today.") == "See the page today."
    assert ai.markdown("![pic](https://x.test/a_(1).png) done") == "pic done"


@test
def test_finding11_picture_flat_grey():
    import picture
    w = h = 64
    grey = bytes(150 if 16 <= x < 48 and 16 <= y < 48 else 100 for y in range(h) for x in range(w))   # of the page's own shade it would be a hole in the page, and black as that
    bits = picture.to_dots(grey, w, h, [(16, 16, 32, 32)])
    row = w // 8
    def black(x, y): return (bits[y * row + x // 8] >> (7 - x % 8)) & 1
    inside = sum(black(x, y) for y in range(16, 48) for x in range(16, 48))
    outside = sum(black(x, y) for y in range(0, w) for x in range(0, w) if not (16 <= x < 48 and 16 <= y < 48))
    assert outside == 3072, outside
    assert 0 < inside < 1024, "inside flat grey box is %d/1024 black" % inside


@test
def test_scan_lecture_keeps_existing_files():
    import lecture
    d = tempfile.mkdtemp(prefix="repair-lecture-")
    try:
        with open(os.path.join(d, "0001.png"), "wb") as f: f.write(b"OWNER PNG")
        with open(os.path.join(d, "slides.json"), "wb") as f: f.write(b"OWNER JSON")
        class A:
            def __init__(self, *a): self.entries = []
            N = 64; nb = 1
            def run(self): pass
            def finish(self):
                self.entries = [{"start": 0.0, "end": 1.0, "final_time": 0.0, "final_frame": b"x" * 64, "final_mask": 0}]
                return 1.0
            def sig_of(self, frame): return [0.0]
            def compare_masked(self, a, b, mask): return 0
        orig = lecture.probe, lecture.Analyzer, lecture.extract_frame
        lecture.probe, lecture.Analyzer = lambda v: (8, 8, 1.0), A
        lecture.extract_frame = lambda video, t, w, h: bytes([120]) * (w * h)
        try: data = lecture.build_slides("fake.mp4", d, 8, 8)
        finally: lecture.probe, lecture.Analyzer, lecture.extract_frame = orig
        assert open(os.path.join(d, "0001.png"), "rb").read() == b"OWNER PNG", "owner PNG overwritten"
        assert open(os.path.join(d, "slides.json"), "rb").read() == b"OWNER JSON", "owner slides.json overwritten"
        assert data["slides"][0]["file"] != "0001.png" and os.path.isfile(os.path.join(d, data["slides"][0]["file"])), data["slides"]
        assert os.path.isfile(os.path.join(d, "slides 2.json")), sorted(os.listdir(d))
    finally: shutil.rmtree(d, ignore_errors=True)


@test
def test_scan_slides_book_keeps_existing_epub():
    import slides, lecture
    d = tempfile.mkdtemp(prefix="repair-slides-book-")
    try:
        src = os.path.join(d, "Lecture.mp4")
        with open(src, "wb") as f: f.write(b"x")
        folder = os.path.join(d, "out"); os.makedirs(folder)
        with open(os.path.join(folder, "Lecture.epub"), "wb") as f: f.write(b"OWNER BOOK")
        saved = slides._is_address, lecture.probe, lecture.build_slides, slides._read_talk, slides.make_tokens, slides._fill_text, slides._make_epub
        slides._is_address = lambda s: False
        lecture.probe = lambda v: (8, 8, 4.0)
        def build(video, outdir, w, h, book=False, cues=None):
            os.makedirs(outdir, exist_ok=True)
            with open(os.path.join(outdir, "0001.png"), "wb") as f: f.write(b"PNG")
            return {"slides": [{"start": 0.0, "end": 4.0, "file": "0001.png"}], "seconds": 4.0}
        lecture.build_slides = build
        slides._read_talk = lambda p: ([], [])
        slides.make_tokens = lambda c, w: []
        slides._fill_text = lambda secs, toks: None
        slides._make_epub = lambda title, sections: b"NEW BOOK"
        folder2 = os.path.join(d, "out2"); os.makedirs(folder2)
        os.symlink("missing", os.path.join(folder2, "Lecture.epub"))
        try:
            p = slides.book(src, folder, lambda s: None)
            p2 = slides.book(src, folder2, lambda s: None)
        finally:
            slides._is_address, lecture.probe, lecture.build_slides, slides._read_talk, slides.make_tokens, slides._fill_text, slides._make_epub = saved
        assert open(os.path.join(folder, "Lecture.epub"), "rb").read() == b"OWNER BOOK", "existing EPUB overwritten"
        assert p == os.path.join(folder, "Lecture 2.epub") and open(p, "rb").read() == b"NEW BOOK", p
        assert not [n for n in os.listdir(folder) if n.endswith(".part")], os.listdir(folder)
        assert os.path.islink(os.path.join(folder2, "Lecture.epub")), "existing symlink replaced"
        assert p2 == os.path.join(folder2, "Lecture 2.epub") and open(p2, "rb").read() == b"NEW BOOK", p2
    finally:
        shutil.rmtree(d, ignore_errors=True)


@test
def test_scan_alpine_check_keeps_existing_png():
    import browser, picture
    mod = alpine_module()
    d = tempfile.mkdtemp(prefix="repair-alpine-check-")
    out = os.path.join(d, "page.png")
    with open(out, "wb") as f: f.write(b"OWNER PNG")
    class Page:
        def __init__(self, *a, **k): self.loading = False
        def open(self, url): pass
        def look(self): return {"bits": b"\x00" * 8, "canread": True}
        def status(self): return {"url": "https://example.com/"}
        def stop(self): pass
    saved = browser.address, browser.Page, browser.clean, picture.to_png, picture.packbits
    browser.address, browser.Page, browser.clean = lambda u: (None, u), Page, lambda u: u
    picture.to_png, picture.packbits = lambda *a: b"NEW PNG", lambda b: b""
    try:
        mod.check("https://example.com/", out)
        assert open(out, "rb").read() == b"OWNER PNG", "existing PNG overwritten"
        assert open(os.path.join(d, "page 2.png"), "rb").read() == b"NEW PNG", sorted(os.listdir(d))
        assert not [n for n in os.listdir(d) if n.endswith(".part")], os.listdir(d)
        out2 = os.path.join(d, "fresh.png")
        mod.check("https://example.com/", out2)
        assert open(out2, "rb").read() == b"NEW PNG"
    finally:
        browser.address, browser.Page, browser.clean, picture.to_png, picture.packbits = saved
        shutil.rmtree(d, ignore_errors=True)


def main():
    names = sys.argv[1:]
    failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try:
            fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
