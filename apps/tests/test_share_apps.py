#!/usr/bin/env python3
"""The five buttons of Books' passage bar, Files' "Send to Mac" and Notes' "To Mac" through the Mac stand-ins (sim-books, sim-files, sim-notes), with a
fake Mac on a free port and a fake `web` that only records its argument. Self-written. Needs ./build.sh simapp books|files|notes first.
    python3 apps/tests/test_share_apps.py [books|files|notes ...]"""
import os, shutil, socket, stat, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import test_books_new as tb
import test_notes as tn
import re, subprocess
from common import SIM_DIR, W, H, BAR

CHECKS, FAILS = 0, []
FAKE_WEB = '#!/bin/sh\nprintf "%s\\n" "$1" >> "$SHARE_WEB_LOG"\nexit ${SHARE_WEB_EXIT:-0}\n'


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(name); print("FAIL %s%s" % (name, "" if expected is None else ": expected %r; got %r" % (expected, got)), flush=True)
    return bool(ok)


class Mac:
    """A fake Mac on 127.0.0.1: answers ok to `go`. Counts the calls."""
    def __init__(self, answer=b"ok\n"):
        self.answer, self.calls = answer, 0
        self.s = socket.socket(); self.s.bind(("127.0.0.1", 0)); self.s.listen(8); self.port = self.s.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()
    def loop(self):
        while True:
            try: c, _ = self.s.accept()
            except OSError: return
            try:
                c.recv(10); self.calls += 1
                if self.answer: c.sendall(self.answer)
            except OSError: pass
            c.close()
    def close(self): self.s.close()


class R(tb.Run):
    """A run of a stand-in whose /mnt/us and /root/apps/web are inside its own root (the stand-in maps them): a fake web records its argument,
    the Mac is on `mac`'s port (the network is not mapped), `full` items are in the queue before. Reading: items(), item(i), web_calls()."""
    def __init__(self, name, script, app=None, mac=None, web_exit=0, web=True, full=0, **kw):
        self.web_exit, self.web, self.full = web_exit, web, full
        self.saved = {k: os.environ.get(k) for k in ("SHARE_PORT", "SHARE_WEB_EXIT")}
        os.environ["SHARE_PORT"] = str(mac.port if mac else 1); os.environ["SHARE_WEB_EXIT"] = str(web_exit)
        try: super().__init__(name, script, **kw)
        finally:
            for k, v in self.saved.items(): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    def put(self, p, text):
        super().put(p, text)
        if p == "helper.json":   # the root is made: now our things
            self.web_log = os.path.join(self.root, "web.log"); open(self.web_log, "w").close()
            os.environ["SHARE_WEB_LOG"] = self.web_log
            if self.web:
                with open(self.at("bin/web"), "w") as f: f.write(FAKE_WEB)
                os.chmod(self.at("bin/web"), 0o755)
            q = self.at("mnt/us/to-mac"); os.makedirs(q, exist_ok=True)
            for i in range(self.full): open(os.path.join(q, "%010d-0000001-%06d.item" % (1, i)), "w").write("kind text\n\nx")
    def items(self):
        q = self.at("mnt/us/to-mac"); return sorted(n for n in os.listdir(q) if n.endswith(".item") and not n.startswith("0000000001-")) if os.path.isdir(q) else []
    def item(self, i=0):
        with open(os.path.join(self.at("mnt/us/to-mac"), self.items()[i]), "rb") as f: return f.read().decode()
    def web_calls(self): return open(self.web_log).read().split()


def books():
    sel = ['wait 600', 'dump {ROOT}/tmp/before.pgm', 'down 200 270', 'wait 600', 'move 200 470', 'wait 200', 'up', 'wait 800', 'dump {ROOT}/tmp/bar.pgm']
    # bar at the bottom: row A (Highlight, Note, Look up) y 1290, row B (To Mac) y 1174
    mac = Mac()
    # the toast sits at y 639..822 for a moment: that part is left out
    same = lambda a: bool(a.shot("after")) and tb.diff_region(a.shot("before"), a.shot("after"), 0, BAR, W, 630) + tb.diff_region(a.shot("before"), a.shot("after"), 0, 830, W, 1100) < 50
    a = R("share-b1", sel + ['tap 536 1174', 'wait 900', 'dump {ROOT}/tmp/after.pgm'], mac=mac)
    check("books: To Mac queues one item", a.clean and len(a.items()) == 1, 1, (len(a.items()), a.err[-300:]))
    if a.items(): check("books: the item is the passage with book and page", a.item() == "kind text\napp Books\ntitle Coded\nfrom page 1\n\nhello world", "text item", a.item())
    check("books: the Mac was told once", mac.calls == 1, 1, mac.calls)
    check("books: the page is back after To Mac", same(a), "same page")
    check("books: the bar had five buttons drawn", tb.diff_region(a.shot("before"), a.shot("bar"), 0, 1090, W, 1350) > 2000)
    a = R("share-b4", sel + ['tap 536 1174', 'wait 1500'], mac=mac, full=200)
    check("books: a full queue is told and loses nothing", len(os.listdir(a.at("mnt/us/to-mac"))) == 200 and a.clean, 200, len(os.listdir(a.at("mnt/us/to-mac"))))
    mac.calls = 0
    a = R("share-b7", sel + ['tap 204 1290', 'wait 800'], mac=mac)   # the old three keep working at their places
    lines = [l for l in a.notes().splitlines() if l.startswith("h\t")]
    check("books: Highlight still works and sends nothing", len(lines) == 1 and a.items() == [] and mac.calls == 0, (1, 0), (len(lines), len(a.items()), mac.calls))
    mac.close()


def queue(root):
    q = os.path.join(root, "mnt/us/to-mac")
    return sorted(n for n in os.listdir(q) if n.endswith(".item")) if os.path.isdir(q) else []


def item(root, i=0):
    with open(os.path.join(root, "mnt/us/to-mac", queue(root)[i]), "rb") as f: return f.read().decode()


def with_port(mac, fn):
    old = os.environ.get("SHARE_PORT"); os.environ["SHARE_PORT"] = str(mac.port if mac else 1)
    try: return fn()
    finally: os.environ.pop("SHARE_PORT", None) if old is None else os.environ.__setitem__("SHARE_PORT", old)


def notes():
    mac = Mac()
    tap = ['tap 499 120', 'wait 900']   # To Mac, left of the person and Delete
    body = b"First line\nsecond line \xc3\xa9"
    r = with_port(mac, lambda: tn.Run("share-n1", tn.OPEN + ["wait 300"] + tap + ["wait 300"], files={"a.txt": body}))
    check("notes: To Mac sends the open note as text, titled by its first line", r.clean and queue(r.dir) == queue(r.dir)[:1] and len(queue(r.dir)) == 1 and
          item(r.dir) == "kind text\napp Notes\ntitle First line\nfrom \n\nFirst line\nsecond line \u00e9", "one text item", (queue(r.dir), r.err[-200:]))
    check("notes: the Mac was told and the note is unchanged on disk", mac.calls == 1 and r.files() == {"a.txt": body}, 1, (mac.calls, list(r.files())))
    r = with_port(None, lambda: tn.Run("share-n2", tn.OPEN + ["wait 300"] + tap + ["wait 300"], files={"a.txt": body}))
    check("notes: without a Mac the item waits in the queue", len(queue(r.dir)) == 1)
    r = with_port(mac, lambda: tn.Run("share-n3", tn.NEW + ["wait 300"] + tap + ["wait 300"] + tn.BACK))
    check("notes: an empty new note sends nothing", queue(r.dir) == [] and r.clean, [], queue(r.dir))
    r = with_port(mac, lambda: tn.Run("share-n4", tn.OPEN + ["wait 300"] + tap + ["wait 300"] + tn.DEL + tn.DEL, files={"a.txt": body}))
    check("notes: Delete still needs its two taps after To Mac", r.files() == {} and len(queue(r.dir)) == 1, "deleted, item kept", (list(r.files()), queue(r.dir)))
    mac.close()


def files():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "files"))
    import selftest_files as sf
    mac = Mac()
    def run(name, send=True, make=None):
        root = os.path.join(tb.WORK, name); shutil.rmtree(root, ignore_errors=True)
        for d in ("bin", "tmp", "etc", "run", "proc", "sys", "mnt/us/documents"): os.makedirs(os.path.join(root, d))
        (make or (lambda r: open(os.path.join(r, "mnt/us/documents/alpha.txt"), "w").write("hello")))(root)
        script = "tap %d %d\nwait 600\ntap %d %d\nwait 600\ndump %s/tmp/menu.pgm\n" % (*sf.home_row_xy(0), sf.DOTS_X, sf.fold_row_y(0), root)
        if send: script += "tap %d %d\nwait 700\n" % (sf.MENU_X, sf.MENU_CY + 148 + 3 * 106 + 44 + sf.BAR)
        script += "dump %s/tmp/end.pgm\n" % root
        lines, err, rc = with_port(mac, lambda: sf.run_files(script, root, tag=name))
        return root, err
    root, err = run("share-f1")
    check("files: Send to Mac queues the file itself", len(queue(root)) == 1 and item(root) == "kind file\napp Files\ntitle alpha.txt\nfrom \npath /mnt/us/documents/alpha.txt\n\n", "file item", (queue(root), err[-200:]))
    check("files: the file stays where it is and the Mac was told", open(os.path.join(root, "mnt/us/documents/alpha.txt")).read() == "hello" and mac.calls == 1, 1, mac.calls)
    root, err = run("share-f2", send=False)
    check("files: the menu offers Send to Mac, below Delete and above Cancel", sf.load_pgm(os.path.join(root, "tmp/menu.pgm")) is not None and queue(root) == [])
    def folder(r):
        os.makedirs(os.path.join(r, "mnt/us/documents/sub"))
    root, err = run("share-f3", make=folder)
    check("files: a folder is not sent", queue(root) == [], [], queue(root))
    def link(r):
        os.symlink("/etc/hosts", os.path.join(r, "mnt/us/documents/alpha.txt"))
    root, err = run("share-f4", make=link)
    check("files: a symbolic link is not sent", queue(root) == [], [], queue(root))
    mac.close()


SUITES = {"books": books, "notes": notes, "files": files}

if __name__ == "__main__":
    names = sys.argv[1:] or list(SUITES)
    for n in names:
        if n not in SUITES: sys.exit("unknown suite " + n)
        SUITES[n]()
    print("%d checks, %d failed" % (CHECKS, len(FAILS)))
    sys.exit(1 if FAILS else 0)
