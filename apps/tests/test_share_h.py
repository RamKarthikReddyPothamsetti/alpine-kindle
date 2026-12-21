#!/usr/bin/env python3
"""share.h against a fake folder and a fake Mac (apps/SPEC-share.md section 4). Self-written. Run: python3 apps/tests/test_share_h.py"""
import os, resource, shutil, socket, subprocess, sys, tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__)); APPS = os.path.dirname(HERE); ROOT = os.path.dirname(APPS)
TMP = os.path.join(ROOT, ".tmp"); os.makedirs(TMP, exist_ok=True)
BIN = os.path.join(tempfile.mkdtemp(prefix="share-h-", dir=TMP), "share_test")


def build():
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-I", APPS, "-o", BIN, os.path.join(HERE, "share_test.c")], check=True)


class FakeMac:
    """Listens on a free port. mode: ok (answers ok), slow (answers after 1 s), silent (never), shut (closes at once), junk."""
    def __init__(self, mode):
        self.mode, self.got = mode, []
        self.s = socket.socket(); self.s.bind(("127.0.0.1", 0)); self.s.listen(8); self.port = self.s.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()
    def loop(self):
        while True:
            try: c, _ = self.s.accept()
            except OSError: return
            threading.Thread(target=self.one, args=(c,), daemon=True).start()
    def one(self, c):
        try:
            if self.mode == "shut": return
            data = c.recv(100); self.got.append(data)
            if self.mode == "ok": c.sendall(b"ok\n")
            elif self.mode == "here": c.sendall(b"here\n")
            elif self.mode == "slow": time.sleep(1); c.sendall(b"ok\n")
            elif self.mode == "junk": c.sendall(b"no\n")
            elif self.mode == "silent": time.sleep(2)
        except OSError: pass
        finally: c.close()
    def close(self): self.s.close()


def closed_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls): build()
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="t-", dir=TMP); self.q = os.path.join(self.d, "to-mac"); self.root = os.path.join(self.d, "us"); os.mkdir(self.root)
    def tearDown(self): shutil.rmtree(self.d, ignore_errors=True)

    def run_c(self, *args, port=None, limit=None):
        env = {**os.environ, "SHARE_DIR": self.q, "SHARE_PORT": str(port or closed_port()), "SHARE_ROOT": self.root + "/"}
        pre = (lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))) if limit else None
        t = time.time()
        out = subprocess.run([BIN, *args], env=env, capture_output=True, text=True, preexec_fn=pre, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip(), time.time() - t

    def text(self, app, title, frm, text, **kw):
        p = os.path.join(self.d, "in.txt")
        with open(p, "wb") as f: f.write(text if isinstance(text, bytes) else text.encode())
        return self.run_c("text", app, title, frm, p, **kw)

    def items(self): return sorted(n for n in os.listdir(self.q)) if os.path.isdir(self.q) else []
    def read(self, name):
        with open(os.path.join(self.q, name), "rb") as f: return f.read()

    def test_ok_text(self):
        m = FakeMac("ok")
        out, _ = self.text("Books", "My Book", "page 3", "Hello\nworld", port=m.port); m.close()
        self.assertEqual(out, "rc 0: Copied"); self.assertEqual(m.got, [b"go\n"])
        (name,) = self.items(); self.assertRegex(name, r"^\d{10}-\d{7}-\d{6}\.item$")
        self.assertEqual(self.read(name), b"kind text\napp Books\ntitle My Book\nfrom page 3\n\nHello\nworld")

    def test_here_is_copied_at_once(self):
        m = FakeMac("here"); out, took = self.text("Books", "T", "F", "a", port=m.port); m.close()
        self.assertEqual(out, "rc 0: Copied"); self.assertLess(took, .25)

    def test_null_text_refused(self):
        out, _ = self.text("Books", "T", "F", ""); self.assertEqual(out, "rc -1: Could not be saved"); self.assertEqual(self.items(), [])

    def test_no_mac_refused_waits(self):
        out, took = self.text("Books", "T", "F", "a"); self.assertEqual(out, "rc 1: Waits for the Mac"); self.assertLess(took, 1); self.assertEqual(len(self.items()), 1)

    def test_slow_mac_gives_up_in_300ms(self):
        m = FakeMac("slow"); out, took = self.text("Books", "T", "F", "a", port=m.port); m.close()
        self.assertEqual(out, "rc 1: Waits for the Mac"); self.assertGreater(took, .25); self.assertLess(took, .8); self.assertEqual(len(self.items()), 1)

    def test_silent_shut_junk(self):
        for mode in ("silent", "shut", "junk"):
            m = FakeMac(mode); out, took = self.text("Books", "T", "F", "a", port=m.port); m.close()
            self.assertEqual(out, "rc 1: Waits for the Mac", mode); self.assertLess(took, .8, mode)
        self.assertEqual(len(self.items()), 3)

    def test_full_disk(self):
        out, _ = self.text("Books", "T", "F", "x" * 20000, limit=5000)
        self.assertEqual(out, "rc -1: Could not be saved"); self.assertEqual(self.items(), [])   # not even a .part stays

    def test_200_items(self):
        for i in range(200): out, _ = self.text("Books", "T", "F", "n%d" % i); self.assertTrue(out.startswith("rc 1"), out)
        self.assertEqual(len(self.items()), 200)
        out, _ = self.text("Books", "T", "F", "one more"); self.assertEqual(out, "rc -1: The queue to the Mac is full"); self.assertEqual(len(self.items()), 200)
        os.unlink(os.path.join(self.q, self.items()[0]))
        out, _ = self.text("Books", "T", "F", "now fits"); self.assertTrue(out.startswith("rc 1"))

    def test_names_unique_and_ordered(self):
        for i in range(30): self.text("Books", "T", "F", "n%d" % i)
        names = self.items(); self.assertEqual(len(set(names)), 30)
        order = [self.read(n).split(b"\n\n", 1)[1] for n in names]
        self.assertEqual(sorted(order), sorted(b"n%d" % i for i in range(30)))
        # the same second and the same process: the counter keeps names apart, and in the order of writing
        by_time = [n for n in names if n[:10] == names[0][:10]]
        got = [int(self.read(n).split(b"\n\n", 1)[1][1:]) for n in by_time]; self.assertEqual(got, sorted(got))

    def test_name_taken_is_not_overwritten(self):
        self.text("Books", "T", "F", "first")
        (name,) = self.items()
        for i in range(5): self.text("Books", "T", "F", "again %d" % i)
        self.assertEqual(self.read(name).split(b"\n\n", 1)[1], b"first")   # a new process may reuse a counter only with another pid or second

    def test_broken_utf8_and_controls(self):
        self.text("Books", "Ti\ntle\r", "Fr\x07om", b"ok \xff\xfe bad \xc3\x28 \xe2\x82 \xed\xa0\x80 end\x01\ttab \xf0\x9f\x98\x80 \xc0\x80")
        body = self.read(self.items()[0]); body.decode("utf-8")   # valid UTF-8
        head, text = body.split(b"\n\n", 1)
        self.assertEqual(head.split(b"\n"), [b"kind text", b"app Books", b"title Ti tle ", b"from Fr om"])
        self.assertIn("\U0001F600".encode(), text); self.assertIn("\ttab".encode(), text); self.assertNotIn(b"\x01", text); self.assertIn(b"\xef\xbf\xbd", text)

    def test_title_long_cut_at_letter(self):
        self.text("Books", "é" * 300, "F", "x"); head = self.read(self.items()[0]).split(b"\n")[1]
        head.decode("utf-8"); self.assertLessEqual(len(head), 206)

    def test_size_limits(self):
        out, _ = self.text("Books", "T", "F", "a" * 65536); self.assertTrue(out.startswith("rc 1"))
        out, _ = self.text("Books", "T", "F", "a" * 65537); self.assertEqual(out, "rc -1: Too long to send")
        out, _ = self.text("Books", "T", "F", ""); self.assertEqual(out, "rc -1: Could not be saved")
        self.assertEqual(len(self.items()), 1)

    def test_file_item(self):
        p = os.path.join(self.root, "a b.pdf"); open(p, "w").write("x")
        out, _ = self.run_c("file", "Files", p, "A Title", "pg"); self.assertEqual(out, "rc 1: Waits for the Mac")
        self.assertEqual(self.read(self.items()[0]), ("kind file\napp Files\ntitle A Title\nfrom pg\npath %s\n\n" % p).encode())

    def test_file_refused_when_not_ok(self):
        d = os.path.join(self.root, "dir"); os.mkdir(d); open(os.path.join(self.root, "f"), "w").write("x")
        for p in (d, os.path.join(self.root, "missing"), "/etc/hosts", "relative.txt", os.path.join(self.root, "x", "..", "f"), os.path.join(self.root, "f\n")):
            out, _ = self.run_c("file", "Files", p, "T", "F"); self.assertEqual(out, "rc -1: Could not be saved", p)
        self.assertEqual(self.items(), [])

    def test_leftover_part_is_ignored(self):
        os.makedirs(self.q); open(os.path.join(self.q, ".x.part"), "w").write("half")
        self.text("Books", "T", "F", "a"); self.assertEqual(len([n for n in self.items() if n.endswith(".item")]), 1)


if __name__ == "__main__":
    try: unittest.main(verbosity=1)
    finally: shutil.rmtree(os.path.dirname(BIN), ignore_errors=True)
