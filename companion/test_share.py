#!/usr/bin/env python3
"""Tests for companion/share.py: a pretend ssh (as in test_sync.py) runs the Kindle's commands in a folder that plays the tablet; the clipboard and the
notification are pretend too (nothing real is touched). Written by the author of the code.  Run: python3 companion/test_share.py [-v] [NAME ...]"""
import hashlib, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
if " " in HERE: os.environ.setdefault("SYNC_TEST_TMP", os.path.realpath(tempfile.gettempdir()))   # test_sync's pretend ssh cannot take a space in its path
import share, sync, test_sync
from test_sync import Sandbox, envset


def item(kind, title="T", frm="F", text="", path=None, app="Books"):
    head = "kind %s\napp %s\ntitle %s\nfrom %s\n" % (kind, app, title, frm) + ("path %s\n" % path if path else "")
    return (head + "\n" + text).encode()


class Base(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(); self.run_dir = os.path.join(self.sb.dir, "run"); self.clips, self.notes, self.logs, self.n = [], [], [], 0
        os.environ["FAKE_ROOT"] = self.sb.root; self.mk()
    def tearDown(self): self.sb.close()
    def mk(self):   # a new Sharer is a restart: it reads its state again
        self.sh = share.Sharer(self.sb.home, self.run_dir, self.logs.append, self.notes.append, self.clips.append, wall=lambda: time.struct_time((2026, 12, 20, 9, 5, 0, 5, 355, 0)))
    def put(self, data, name=None):
        self.n += 1; name = name or "%010d-%07d-%06d.item" % (1766000000 + self.n, 99, self.n)
        self.sb.put("to-mac/" + name, data); return name
    def queue(self): return sorted(os.listdir(self.sb.path("to-mac"))) if os.path.isdir(self.sb.path("to-mac")) else []
    def pending_items(self): return [n for n in self.queue() if n.endswith(".item")]
    def dest(self): d = os.path.join(self.sb.home, "Kindle", share.FOLDER); return sorted(n for n in os.listdir(d) if n != "LATEST.md" and not n.endswith(".md")) if os.path.isdir(d) else []
    def mds(self): d = os.path.join(self.sb.home, "Kindle", share.FOLDER); return sorted(n for n in os.listdir(d) if n.endswith(".md") and n != "LATEST.md") if os.path.isdir(d) else []
    def body(self, n): return self.read(n).decode().split("\n---\n\n", 1)[1].encode()
    def read(self, n):
        with open(os.path.join(self.sb.home, "Kindle", share.FOLDER, n), "rb") as f: return f.read()
    def hidden(self):
        d = os.path.join(self.sb.home, "Kindle", share.FOLDER); return [n for n in os.listdir(d) if n.startswith(".")] if os.path.isdir(d) else []
    def cycle(self, ssh=None): return self.sh.cycle(ssh or self.sb.ssh)


class Basics(Base):
    def test_text(self):
        self.put(item("text", "My Book", "page 3", "Hello\nworld"))
        self.assertEqual(self.cycle(), 1)
        self.assertEqual(self.mds(), ["2026-12-20 09.05 My Book.md"]); self.assertEqual(self.dest(), [])
        md = self.read(self.mds()[0]).decode()
        self.assertTrue(md.startswith("# My Book\n\n- kind: text\n- app: Books\n- source: page 3\n- time: 2026-12-20 09:05\n- file: "), md)
        self.assertEqual(self.body(self.mds()[0]), b"Hello\nworld\n")
        self.assertEqual(self.clips, ["Hello\nworld\n\n(My Book, page 3, Books)"]); self.assertEqual(self.notes, ["My Book"]); self.assertEqual(self.pending_items(), [])
        self.assertEqual(oct(os.stat(os.path.join(self.sb.home, "Kindle", share.FOLDER, self.mds()[0])).st_mode & 0o777), "0o644")
        self.assertEqual(self.read("LATEST.md"), self.read(self.mds()[0])); self.assertIn("- file: " + os.path.join(self.sb.home, "Kindle", share.FOLDER, self.mds()[0]), md)
        self.assertNotIn("Hello", " ".join(self.logs)); self.assertNotIn("My Book", " ".join(self.logs))

    def test_same_name_gets_2(self):
        for i in range(3): self.put(item("text", "Same", "F", "t%d" % i))
        self.cycle()
        self.assertEqual(self.mds(), ["2026-12-20 09.05 Same 2.md", "2026-12-20 09.05 Same 3.md", "2026-12-20 09.05 Same.md"])
        self.assertEqual([self.body(n) for n in self.mds()], [b"t1\n", b"t2\n", b"t0\n"])   # the first one keeps the plain name
        self.assertEqual(self.body("LATEST.md"), b"t2\n")

    def test_existing_file_not_overwritten(self):
        d = os.path.join(self.sb.home, "Kindle", share.FOLDER); os.makedirs(d)
        with open(os.path.join(d, "2026-12-20 09.05 Same.md"), "w") as f: f.write("mine")
        self.put(item("text", "Same", "F", "new")); self.cycle()
        self.assertEqual(self.read("2026-12-20 09.05 Same.md"), b"mine"); self.assertEqual(self.body("2026-12-20 09.05 Same 2.md"), b"new\n")

    def test_title_with_slash_and_empty(self):
        self.put(item("text", "a/b:c", "F", "x")); self.put(item("text", "", "F", "y")); self.cycle()
        self.assertEqual(self.mds(), ["2026-12-20 09.05 Text.md", "2026-12-20 09.05 a_b_c.md"]); self.assertEqual(self.notes, ["a/b:c", "a text"])

    def test_old_ask_items_are_refused_not_lost(self):
        n = self.put(item("ask", "Book", "page 9", "A passage")); self.cycle()
        self.assertEqual(self.mds(), []); self.assertEqual(self.pending_items(), []); self.assertTrue(os.path.exists(self.sb.path("to-mac/refused/" + n)))

    def test_a_picture_file_goes_on_the_clipboard(self):
        got = []; self.sh.picture = lambda path, text: got.append((os.path.basename(path), text))
        for n in ("Shot.PNG", "Paper.pdf"): self.sb.put("documents/" + n, b"x"); self.put(item("file", n, "Files", path="/mnt/us/documents/" + n))
        self.cycle(); self.assertEqual([n for n, _ in got], ["Shot.PNG"]); self.assertEqual(self.clips, []); self.assertEqual(self.pending_items(), [])
        def bad(path, text): raise OSError("no")
        self.sh.picture = bad; self.sb.put("documents/b.jpg", b"x"); self.put(item("file", "b", "Files", path="/mnt/us/documents/b.jpg")); self.assertEqual(self.cycle(), 1)
        self.assertIn("b.jpg", self.dest()); self.assertEqual(self.pending_items(), [])   # the file is there all the same

    def test_file_copied_and_stays_on_the_kindle(self):
        data = os.urandom(300000); self.sb.put("documents/Paper.pdf", data)
        self.put(item("file", "Paper", "Files", path="/mnt/us/documents/Paper.pdf")); self.assertEqual(self.cycle(), 1)
        self.assertEqual(self.dest(), ["Paper.pdf"]); self.assertEqual(self.read("Paper.pdf"), data); self.assertEqual(self.sb.get("documents/Paper.pdf"), data)
        self.assertEqual(self.mds(), ["2026-12-20 09.05 Paper.md"]); md = self.read(self.mds()[0]).decode()
        self.assertIn("- kind: file\n- app: Books\n- source: Files\n", md); self.assertIn("- file: " + os.path.join(self.sb.home, "Kindle", share.FOLDER, "Paper.pdf"), md); self.assertEqual(self.read("LATEST.md").decode(), md)
        self.assertEqual(self.pending_items(), [])
        self.put(item("file", "Paper", "Files", path="/mnt/us/documents/Paper.pdf")); self.cycle()
        self.assertEqual(self.dest(), ["Paper 2.pdf", "Paper.pdf"]); self.assertEqual(self.read("Paper 2.pdf"), data); self.assertEqual(len(self.mds()), 2)

    def test_order_of_names(self):
        self.put(item("text", "B", "F", "second"), "0000000002-0000001-000001.item"); self.put(item("text", "A", "F", "first"), "0000000001-0000001-000009.item")
        self.cycle(); self.assertEqual([c.split("\n")[0] for c in self.clips], ["first", "second"])

    def test_foreign_names_are_left_alone(self):
        self.sb.put("to-mac/notes.txt", "x"); self.sb.put("to-mac/.0000000001-1-1.part", "half"); self.sb.put("to-mac/bad name.item", "x")
        self.assertEqual(self.cycle(), 0); self.assertEqual(self.queue(), [".0000000001-1-1.part", "bad name.item", "notes.txt"])

    def test_no_queue_folder(self): self.assertEqual(self.cycle(), 0)


class ToKindle(Base):
    def cli(self, *args, stdin=""):
        env = {**os.environ, "ALPINE_DIR": self.sb.dir, "ALPINE_SSH": self.sb.ssh, "FAKE_ROOT": self.sb.root, "HOME": self.sb.home}
        return subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "send", *args], input=stdin, capture_output=True, text=True, env=env)
    def knotes(self): return sorted(os.listdir(self.sb.path("notes"))) if os.path.isdir(self.sb.path("notes")) else []
    def test_text_note_named_by_time_never_overwritten(self):
        wall = lambda: time.struct_time((2026, 12, 20, 9, 5, 0, 5, 355, 0))
        names = [share.send_text([self.sb.ssh], "hello \u00e9\nworld", wall) for _ in range(3)]
        self.assertEqual(names, ["From the Mac 2026-12-20 09.05.txt", "From the Mac 2026-12-20 09.05 2.txt", "From the Mac 2026-12-20 09.05 3.txt"])
        self.assertEqual(self.knotes(), sorted(names)); self.assertEqual(self.sb.get("notes/" + names[0]), "hello \u00e9\nworld\n".encode())
        self.assertFalse([n for n in os.listdir(self.sb.path("notes")) if n.startswith(".")])
    def test_empty_text_refused(self):
        with self.assertRaises(OSError): share.send_text([self.sb.ssh], "  \n")
        self.assertEqual(self.knotes(), [])
    def test_cli_stdin_note(self):
        r = self.cli("-", stdin="from the pipe"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertTrue(r.stdout.startswith("Sent to the Kindle's notes: From the Mac "))
        self.assertEqual(len(self.knotes()), 1); self.assertEqual(self.sb.get("notes/" + self.knotes()[0]), b"from the pipe\n")
        r = self.cli("-", stdin=" \n"); self.assertEqual(r.returncode, 1); self.assertEqual(len(self.knotes()), 1)
    def test_cli_address_left_for_the_browser_once(self):
        r = self.cli("https://example.com/a?b=1"); self.assertEqual(r.returncode, 0, r.stdout)
        run = os.path.join(self.sb.dir, "run"); self.assertEqual(open(os.path.join(run, "open-url")).read(), "https://example.com/a?b=1\n")
        self.cli("http://second.test/"); self.assertEqual(share.take_open(run), "http://second.test/"); self.assertIsNone(share.take_open(run)); self.assertEqual(os.listdir(run), [])
    def test_note_sync_before_mv_and_folder_after(self):
        order = os.path.join(self.sb.dir, "order.log")
        self.sb.bin("sync", '#!/bin/sh\nprintf "sync %s\\n" "$*" >> "$TEST_ORDER"\nexit 0\n')
        self.sb.bin("mv", '#!/bin/sh\nprintf "mv %s\\n" "$*" >> "$TEST_ORDER"\nexec /bin/mv "$@"\n')
        with envset({"FAKE_ROOT": self.sb.root, "TEST_ORDER": order}):
            name = share.send_text([self.sb.ssh], "hello")
        self.assertTrue(name.endswith(".txt"), name)
        lines = open(order).read().splitlines()
        mvs = [i for i, l in enumerate(lines) if l.startswith("mv ") and name in l]
        self.assertTrue(mvs, lines)
        i = mvs[0]
        self.assertTrue(any(l.startswith("sync ") and ".part" in l for l in lines[:i]), "no sync of the part before mv: %r" % lines)
        self.assertTrue(any(l.startswith("sync ") for l in lines[i + 1:]), "no sync after mv: %r" % lines)

    def test_note_interrupted_leaves_no_part_and_cleans_stale(self):
        notes = self.sb.path("notes"); os.makedirs(notes, exist_ok=True)
        old = time.time() - 600
        stale = os.path.join(notes, ".alpine-999.part"); open(stale, "w").write("half"); os.utime(stale, (old, old))
        user = os.path.join(notes, ".alpine-user.part"); open(user, "w").write("mine"); os.utime(user, (old, old))
        with envset({"FAKE_ROOT": self.sb.root}):
            share.send_text([self.sb.ssh], "hello")
        self.assertFalse(os.path.exists(stale), "stale .alpine-N.part not cleaned")
        self.assertEqual(open(user).read(), "mine", "user .alpine-user.part deleted")
        kill_note = os.path.join(self.sb.dir, "kill_note")
        with open(kill_note, "w") as f:
            f.write(r'''#!/usr/bin/env python3
import os, signal, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:]).replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
if "part=.alpine-$$.part" not in cmd or "cat >" not in cmd:
    sys.exit(subprocess.call(["/bin/sh", "-c", cmd], env=env))
p = subprocess.Popen(["/bin/sh", "-c", cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, start_new_session=True)
p.stdin.write(b"partial note"); p.stdin.flush(); time.sleep(0.1)
os.killpg(p.pid, signal.SIGINT)
try: out, _ = p.communicate(timeout=2)
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL); out, _ = p.communicate()
sys.stdout.buffer.write(out); sys.stdout.buffer.flush()
sys.exit(p.returncode if p.returncode >= 0 else 128 - p.returncode)
''')
        os.chmod(kill_note, 0o755)
        with envset({"FAKE_ROOT": self.sb.root}):
            with self.assertRaises(OSError): share.send_text([kill_note], "partial note")
        self.assertFalse([n for n in os.listdir(notes) if n.endswith(".part") and n != ".alpine-user.part"], os.listdir(notes))

    def test_bad_addresses(self):
        run = os.path.join(self.sb.dir, "run"); os.makedirs(run, exist_ok=True)
        for bad in ("https://", "https:// x", "ftp://a.b/", "https://a\nb"):
            with self.assertRaises(ValueError): share.want_open(run, bad)
        with open(os.path.join(run, "open-url"), "w") as f: f.write("javascript:alert(1)\n")
        self.assertIsNone(share.take_open(run))


class Shared(Base):
    def cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "shared", *args], capture_output=True, text=True, env={**os.environ, "HOME": self.sb.home})
    def test_none(self):
        r = self.cli(); self.assertEqual((r.returncode, r.stdout), (1, "Nothing has been shared from the Kindle yet.\n"))
    def test_newest_first_with_path_and_content(self):
        for i in range(3):
            self.put(item("text", "T%d" % i, "F", "body %d" % i)); self.cycle()
        for i in range(3):
            for n in self.mds():
                if n.endswith("T%d.md" % i): os.utime(os.path.join(self.sb.home, "Kindle", share.FOLDER, n), (1766000000 + i * 100,) * 2)
        r = self.cli(); self.assertEqual(r.returncode, 0); lines = r.stdout.split("\n")
        self.assertTrue(lines[0].endswith("T2.md") and lines[1] == "# T2" and "body 2" in r.stdout and "body 1" not in r.stdout, r.stdout)
        r = self.cli("2"); self.assertTrue("body 2" in r.stdout and "body 1" in r.stdout and "body 0" not in r.stdout)
        self.assertEqual(self.cli("0").returncode, 2); self.assertEqual(self.cli("x").returncode, 2)


class Web(Base):
    def dep(self, **kw):
        page = {"title": "A Page", "url": "https://x.test/a?b=1", "text": "one\n\n--- on the screen when shared ---\n\ntwo\n\n--- on the screen when shared ---\n\nthree", "png": b"\x89PNG\r\n\x1a\nxx"}
        page.update(kw)
        return share.deposit_web(self.sb.home, page, wall=lambda: time.struct_time((2026, 12, 20, 9, 5, 0, 5, 355, 0)), notify=self.notes.append, clip=self.clips.append), page
    def test_web_page_puts_its_picture_on_the_clipboard(self):
        got = []; page = {"title": "A Page", "url": "https://x.test/", "text": "t", "png": b"\x89PNG fake"}; when = lambda: time.struct_time((2026, 12, 20, 9, 5, 0, 5, 355, 0))
        share.deposit_web(self.sb.home, page, wall=when, notify=self.notes.append, clip=self.clips.append, picture=lambda path, text: got.append((path, text)))
        self.assertEqual([(os.path.basename(p), t) for p, t in got], [("2026-12-20 09.05 A Page.png", "A Page\nhttps://x.test/")]); self.assertEqual(self.clips, [])
        def bad(path, text): raise OSError("no")
        share.deposit_web(self.sb.home, page, wall=when, notify=self.notes.append, clip=self.clips.append, picture=bad); self.assertEqual(self.clips, ["A Page\nhttps://x.test/"])   # else at least the words

    def test_page_png_note_latest_clipboard(self):
        md, page = self.dep()
        self.assertEqual(self.dest(), ["2026-12-20 09.05 A Page.png"]); self.assertEqual(self.mds(), ["2026-12-20 09.05 A Page.md"])
        self.assertEqual(self.read("2026-12-20 09.05 A Page.png"), page["png"]); note = self.read(self.mds()[0]).decode()
        self.assertTrue(note.startswith("# A Page\n\n- kind: web page\n- app: Web\n- source: https://x.test/a?b=1\n- time: 2026-12-20 09:05\n- screenshot: "), note)
        self.assertTrue(note.endswith(page["text"] + "\n")); self.assertEqual(self.read("LATEST.md").decode(), note)
        self.assertIn("- screenshot: " + os.path.join(self.sb.home, "Kindle", share.FOLDER, "2026-12-20 09.05 A Page.png"), note)
        self.assertEqual((self.clips, self.notes), (["A Page\nhttps://x.test/a?b=1"], ["A Page"]))
    def test_same_minute_twice_never_overwrites(self):
        self.dep(); self.dep(text="second"); self.assertEqual(self.mds(), ["2026-12-20 09.05 A Page 2.md", "2026-12-20 09.05 A Page.md"]); self.assertEqual(len(self.dest()), 2)
        self.assertIn("one", self.read("2026-12-20 09.05 A Page.md").decode()); self.assertTrue(self.read("2026-12-20 09.05 A Page 2.md").decode().endswith("second\n"))
    def test_no_text_and_odd_title(self):
        self.dep(text="", title="a/b: c"); self.assertEqual(self.mds(), ["2026-12-20 09.05 a_b_ c.md"]); self.assertIn("(no text was found", self.read(self.mds()[0]).decode())


class Refused(Base):
    def refused(self): return sorted(os.listdir(self.sb.path("to-mac/refused"))) if os.path.isdir(self.sb.path("to-mac/refused")) else []
    def test_bad_paths(self):
        self.sb.put("documents/f.txt", "ok"); outside = os.path.join(self.sb.dir, "secret"); open(outside, "w").write("s")
        os.symlink(outside, self.sb.path("documents/link.txt")); os.symlink(os.path.dirname(outside), self.sb.path("documents/dirlink")); os.mkdir(self.sb.path("documents/adir"))
        paths = ["/mnt/us/documents/../../etc/hosts", "/etc/hosts", "relative.txt", "/mnt/us/documents/link.txt", "/mnt/us/documents/dirlink/secret", "/mnt/us/documents/adir",
                 "/mnt/us/documents/missing.txt", "/mnt/us/documents/./f.txt", "/mnt/us/documents//f.txt", "/mnt/usx/f", "/mnt/us", "/mnt/us/documents/f\x01.txt"]
        names = [self.put(item("file", "T", "F", path=p)) for p in paths]
        self.assertEqual(self.cycle(), len(paths)); self.assertEqual(self.dest(), []); self.assertEqual(self.refused(), sorted(names)); self.assertEqual(self.pending_items(), [])
        self.assertEqual(self.notes, []); self.assertFalse(any("etc" in l or "secret" in l for l in self.logs))
        self.assertEqual(open(outside).read(), "s")

    def test_bad_items_are_moved_not_deleted(self):
        bad = [b"no empty line", b"kind text\ntitle T\nfrom F\n\n   \n", b"kind nope\n\nx", b"kind text\nkind text\n\nx", b"kind text\ntitle T\n\n\xff\xfe", b"kind file\npath /mnt/us/f\n\nstray text",
               b"kind text\npath /mnt/us/f\n\nx", b"kind text\nfoo bar\n\nx", b"kind text\n\n" + b"a" * 70000]
        names = [self.put(b) for b in bad]
        self.cycle(); self.assertEqual(self.refused(), sorted(names)); self.assertEqual(self.dest(), []); self.assertEqual(self.clips, [])
        self.assertEqual(self.sb.get("to-mac/refused/" + names[0]), bad[0])

    def test_good_item_after_a_bad_one(self):
        self.put(b"junk"); self.put(item("text", "T", "F", "fine")); self.assertEqual(self.cycle(), 2); self.assertEqual([c.split("\n")[0] for c in self.clips], ["fine"])


class Cuts(Base):
    def test_cut_stdout_of_the_fetch(self):
        self.put(item("text", "T", "F", "x" * 3000))
        for cut in (1, 41, 100, 1000, 3000):
            with envset({"FAKE_ROOT": self.sb.root, "FAKE_CUT_STDOUT": cut, "FAKE_CUT_MATCH": "cat"}):
                with self.assertRaises(share.Retry): self.cycle(self.sb.cutssh)
            self.assertEqual(self.mds(), []); self.assertEqual(len(self.pending_items()), 1)
        with envset({"FAKE_ROOT": self.sb.root}): self.assertEqual(self.cycle(), 1)
        self.assertEqual(len(self.mds()), 1)

    def test_cut_file_download(self):
        data = os.urandom(200000); self.sb.put("documents/b.bin", data); self.put(item("file", "T", "F", path="/mnt/us/documents/b.bin"))
        for cut in (5, 100000, 199999):
            with envset({"FAKE_ROOT": self.sb.root, "FAKE_CUT_STDOUT": cut, "FAKE_CUT_MATCH": 'cat "$p"'}):
                with self.assertRaises(share.Retry): self.cycle(self.sb.cutssh)
            self.assertEqual(self.dest(), []); self.assertEqual(len(self.pending_items()), 1)
            self.assertEqual(self.hidden(), [])   # no half file stays
        with envset({"FAKE_ROOT": self.sb.root}): self.cycle()
        self.assertEqual(self.read("b.bin"), data)

    def test_cut_at_every_step_nothing_lost_nothing_doubled(self):
        """A fault at the k-th step (a call to the Kindle, a save of the state, the move of a file, a removal), before it or after it, for every k; then a restart."""
        data = os.urandom(5000)
        def fill():
            self.sb.put("documents/p.pdf", data)
            self.put(item("text", "A", "F", "alpha")); self.put(item("text", "B", "F", "beta")); self.put(item("file", "C", "F", path="/mnt/us/documents/p.pdf"))
        class Cut(Exception): pass
        points = [(sync, "_call"), (share.Sharer, "save"), (sync, "_place_temp"), (share.Sharer, "remove")]
        def go(k, after):
            """Runs one pass with the fault at step k; gives how many steps there were."""
            count, real = [0], {}
            def wrap(owner, name):
                fn = real[(owner, name)] = getattr(owner, name)
                def f(*a, **kw):
                    count[0] += 1
                    if count[0] == k and not after: raise Cut()
                    r = fn(*a, **kw)
                    if count[0] == k and after: raise Cut()
                    return r
                setattr(owner, name, f)
            for o, n in points: wrap(o, n)
            try:
                try: self.cycle()
                except (Cut, share.Retry, OSError): pass
            finally:
                for (o, n), fn in real.items(): setattr(o, n, fn)
            return count[0]
        self.tearDown(); self.setUp(); fill(); steps = go(10 ** 6, False)
        self.assertGreater(steps, 20)
        for after in (False, True):
            for k in range(1, steps + 1):
                self.tearDown(); self.setUp(); fill(); go(k, after)
                for again in range(3):   # a restart (a new Sharer), until everything is through
                    self.mk()
                    try: self.cycle()
                    except (share.Retry, OSError): pass
                where = "k=%d after=%s" % (k, after)
                texts = sorted(self.body(n) for n in self.mds() if b"- kind: text" in self.read(n)); files = [n for n in self.dest() if n.endswith(".pdf")]
                self.assertEqual(texts, [b"alpha\n", b"beta\n"], where); self.assertEqual(len(self.mds()), 3, where); self.assertEqual(files, ["p.pdf"], where); self.assertEqual(self.read("p.pdf"), data, where)
                self.assertEqual(self.pending_items(), [], where); self.assertEqual(self.hidden(), [], where)

    def test_removal_cut_then_same_item_is_not_taken_twice(self):
        n = self.put(item("text", "T", "F", "once"))
        orig = share.Sharer.remove
        def bad(self_, ssh, name): raise share.Retry("remove")
        share.Sharer.remove = bad
        try:
            with self.assertRaises(share.Retry): self.cycle()
        finally: share.Sharer.remove = orig
        self.assertEqual(len(self.mds()), 1); self.assertEqual(self.pending_items(), [n])
        self.mk(); self.assertEqual(self.cycle(), 1)   # only the removing is done now
        self.assertEqual(len(self.mds()), 1); self.assertEqual(self.pending_items(), []); self.assertEqual([c.split("\n")[0] for c in self.clips], ["once"])

    def test_state_keeps_500(self):
        for i in range(520): self.sh.finish("%010d-1-1.item" % i)
        self.mk(); self.assertEqual(len(self.sh.done), 500); self.assertEqual(self.sh.done[-1], "0000000519-1-1.item")

    def test_broken_state_file(self):
        os.makedirs(self.run_dir); open(os.path.join(self.run_dir, "share.json"), "w").write("{not json"); self.mk()
        self.put(item("text", "T", "F", "x")); self.assertEqual(self.cycle(), 1)


class Wire(Base):
    def start(self, ssh="ok", give=3):
        share.GIVE = give; self.addCleanup(setattr, share, "GIVE", .25)
        self.svc = share.Service(os.path.join(self.sb.dir, "s.sock"), self.sh, lambda: self.sb.ssh if ssh == "ok" else None, self.logs.append); share.EVERY = 3600
        self.svc.start(); self.addCleanup(self.svc.stop)
    def go(self):
        s = socket.socket(socket.AF_UNIX); s.settimeout(5); s.connect(self.svc.sock); t = time.time(); s.sendall(b"go\n"); got = s.recv(20); s.close(); return got, time.time() - t
    def settled(self, want=0):
        for _ in range(100):
            if len(self.pending_items()) == want: return True
            time.sleep(.05)
        return False
    def test_go_says_here_at_once_and_fetches(self):
        self.start(); self.put(item("text", "T", "F", "via go"))
        with envset({"FAKE_ROOT": self.sb.root}):
            got, took = self.go()
            self.assertEqual(got, b"here\n"); self.assertLess(took, .2); self.assertTrue(self.settled())
        self.assertEqual([c.split("\n")[0] for c in self.clips], ["via go"])
    def test_go_with_nothing_queued_is_here(self):
        self.start()
        with envset({"FAKE_ROOT": self.sb.root}): self.assertEqual(self.go()[0], b"here\n")
    def test_no_link_says_wait_in_time(self):
        self.start("none", .25); self.put(item("text", "T", "F", "x")); got, took = self.go()
        self.assertEqual(got, b"wait\n"); self.assertLess(took, .6); self.assertEqual(len(self.pending_items()), 1)
    def test_slow_fetch_says_here_and_goes_on(self):
        self.start(give=.25); self.put(item("text", "T", "F", "slow one"))
        real = sync._call
        def slow(*a, **k): time.sleep(.5); return real(*a, **k)
        sync._call = slow
        try:
            with envset({"FAKE_ROOT": self.sb.root}):
                got, took = self.go(); self.assertEqual(got, b"here\n"); self.assertLess(took, .2)
                for _ in range(100):
                    if self.clips: break
                    time.sleep(.2)
        finally: sync._call = real
        self.assertEqual([c.split("\n")[0] for c in self.clips], ["slow one"])
    def test_after_a_pass_that_failed_it_never_says_here(self):
        """22 Dec 2026: the link was up, no item came through, and the Kindle said "Copied" each time."""
        self.start(give=.25); self.put(item("text", "T", "F", "late")); real = sync._call
        sync._call = lambda *a, **k: (255, b"", b"refused")
        try:
            with envset({"FAKE_ROOT": self.sb.root}):
                self.assertEqual(self.go()[0], b"here\n"); time.sleep(.2)   # nobody knew yet
                for _ in range(2): self.assertEqual(self.go()[0], b"wait\n")
        finally: sync._call = real
        self.assertTrue(any("not whole (list)" in str(l) for l in self.logs), self.logs)   # the log says which step
        with envset({"FAKE_ROOT": self.sb.root}):
            self.assertIn(self.go()[0], (b"ok\n", b"wait\n")); self.assertTrue(self.settled()); self.assertEqual(self.go()[0], b"here\n")
    def test_the_way_is_the_links_own_address(self):
        import link
        real, link.remembered = link.remembered, lambda: "192.0.2.77"
        try:
            class Up: host = "kindle"
            class Cable: host = "kindle-usb"
            class Down: host = None
            self.assertIn("HostName=192.0.2.77", share.way(Up)); self.assertEqual(share.way(Up)[-1], "kindle")
            self.assertNotIn("HostName=192.0.2.77", share.way(Cable)); self.assertIsNone(share.way(Down)); self.assertIsNone(share.way(None))
        finally: link.remembered = real
    def test_junk_on_the_socket_is_ignored(self):
        self.start()
        for junk in (b"", b"hello\n", b"x" * 500, b"\x00\xff\n"):
            s = socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect(self.svc.sock); s.sendall(junk)
            try: s.shutdown(socket.SHUT_WR)
            except OSError: pass
            try: self.assertEqual(s.recv(10), b"")
            except (ConnectionResetError, socket.timeout): pass
            s.close()
        self.assertEqual(self.clips, [])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args: sys.argv[1:] = [a for a in sys.argv[1:] if a.startswith("-")] + args
    unittest.main(verbosity=1 if "-v" not in sys.argv else 2)
