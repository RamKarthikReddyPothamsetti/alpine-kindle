#!/usr/bin/env python3
"""Tests for companion/sync.py: a pretend ssh runs the remote shell command in a folder that plays the tablet.
HOME is always a throw-away folder under .tmp.  Run: python3 companion/test_sync.py [NAME ...]"""
import contextlib, errno, hashlib, json, os, random, re, shlex, shutil, signal, stat, subprocess, sys, tempfile, time, traceback, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import sync

TMP = os.environ.get("SYNC_TEST_TMP") or os.path.join(ROOT, ".tmp")   # the pretend ssh cannot take a space in this path: set SYNC_TEST_TMP then
os.makedirs(TMP, exist_ok=True)

FAKE_BASH = r'''#!/bin/bash
root="$FAKE_ROOT"
cmd="$*"
if [ -n "$FAKE_LOG_DIR" ]; then
  n=0
  while [ -e "$FAKE_LOG_DIR/$n" ]; do n=$((n+1)); done
  printf '%s' "$cmd" > "$FAKE_LOG_DIR/$n"
fi
cmd="${cmd//\/mnt\/us/$root/mnt/us}"
export PATH="$root/bin:$PATH"
eval "$cmd"
'''

FAKE_CUT = r'''#!/usr/bin/env python3
import os, subprocess, sys
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:]).replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
match = os.environ.get("FAKE_CUT_MATCH", "")
cutout = int(os.environ.get("FAKE_CUT_STDOUT", "0") or 0)
cutin = int(os.environ.get("FAKE_CUT_STDIN", "0") or 0)
do = (not match or match in cmd)
if do and cutin:
    data = sys.stdin.buffer.read(cutin)
    p = subprocess.run(["/bin/sh", "-c", cmd], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    sys.stdout.buffer.write(p.stdout); sys.stdout.buffer.flush(); sys.exit(17)
if do and cutout:
    p = subprocess.run(["/bin/sh", "-c", cmd], stdin=sys.stdin.buffer, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    sys.stdout.buffer.write(p.stdout[:cutout]); sys.stdout.buffer.flush(); sys.exit(17)
sys.exit(subprocess.call(["/bin/sh", "-c", cmd], env=env))
'''


@contextlib.contextmanager
def envset(d):
    old = {k: os.environ.get(k) for k in d}
    os.environ.update({k: str(v) for k, v in d.items()})
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@contextlib.contextmanager
def fake_sleep(fn=lambda s: None):
    orig = sync.time.sleep
    sync.time.sleep = fn
    try:
        yield
    finally:
        sync.time.sleep = orig


class Sandbox:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="test-sync-", dir=TMP)
        self.root = os.path.join(self.dir, "tablet")
        for rel in ("notes", "sketches", "screenshots", "documents", "linux/reader"):
            os.makedirs(self.path(rel), exist_ok=True)
        os.makedirs(os.path.join(self.root, "bin"), exist_ok=True)
        fast_sync = os.path.join(self.root, "bin", "sync")
        with open(fast_sync, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(fast_sync, 0o755)
        self.home = os.path.join(self.dir, "home")
        os.makedirs(os.path.join(self.home, "Kindle"), exist_ok=True)
        self.logdir = os.path.join(self.dir, "log")
        os.makedirs(self.logdir)
        self.ssh = os.path.join(self.dir, "fake_ssh")
        self.cutssh = os.path.join(self.dir, "fake_cut_ssh")
        for p, body in ((self.ssh, FAKE_BASH), (self.cutssh, FAKE_CUT)):
            with open(p, "w") as f:
                f.write(body)
            os.chmod(p, 0o755)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, rel):
        return os.path.join(self.root, "mnt/us", rel)

    def put(self, rel, data):
        p = self.path(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(data, str):
            data = data.encode()
        with open(p, "wb") as f:
            f.write(data)
        return p

    def get(self, rel):
        with open(self.path(rel), "rb") as f:
            return f.read()

    def local(self, rel):
        return os.path.join(self.home, "Kindle", rel)

    def local_put(self, rel, data):
        p = self.local(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(data, str):
            data = data.encode()
        with open(p, "wb") as f:
            f.write(data)
        return p

    def local_get(self, rel):
        with open(self.local(rel), "rb") as f:
            return f.read()

    def clear_log(self):
        for f in os.listdir(self.logdir):
            os.unlink(os.path.join(self.logdir, f))

    def log(self):
        files = sorted(os.listdir(self.logdir), key=int)
        return [open(os.path.join(self.logdir, f), "r").read() for f in files]

    def run(self, ssh=None, env=None, home=None):
        e = {"FAKE_ROOT": self.root, "FAKE_LOG_DIR": self.logdir}
        if env:
            e.update(env)
        with envset(e):
            return sync.run([ssh or self.ssh], home or self.home)

    def send(self, files, ssh=None, env=None):
        e = {"FAKE_ROOT": self.root, "FAKE_LOG_DIR": self.logdir}
        if env:
            e.update(env)
        with envset(e):
            return sync.send([ssh or self.ssh], self.home, files)

    def send_file(self, name, data):
        return self.local_put("Send to Kindle/" + name, data)

    def all_contents(self):
        out = set()
        base = os.path.join(self.home, "Kindle")
        for dp, dn, fn in os.walk(base):
            if ".older" in dp.split(os.sep) or True:
                for n in fn:
                    if n.startswith(".sync") or n.startswith(".alpine-"):
                        continue
                    try:
                        with open(os.path.join(dp, n), "rb") as f:
                            out.add(f.read())
                    except OSError:
                        pass
        return out

    def set_df(self, free_kb):
        p = os.path.join(self.root, "bin", "df")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write('#!/bin/sh\necho "Filesystem 1024-blocks Used Available Capacity Mounted on"\n')
            f.write('echo "fake 999999999 0 ${FAKE_FREE_KB:-1000000} 0% /mnt/us"\n')
        os.chmod(p, 0o755)

    def state(self):
        with open(self.local(".sync.json")) as f:
            return json.load(f)

    def bin(self, name, body):
        p = os.path.join(self.root, "bin", name)
        with open(p, "w") as f:
            f.write(body)
        os.chmod(p, 0o755)
        return p


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def write_script(path, body):
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, 0o755)
    return path


def stop_group(pidfile):
    try:
        with open(pidfile) as f:
            pid = int(f.read().strip())
        os.killpg(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass


def test_pull_all_and_unchanged(sb):
    sb.put("notes/a.txt", b"note a")
    sb.put("notes/empty.txt", b"")
    sb.put("sketches/canvas.bmp", b"bmpdata")
    sb.put("screenshots/shot1.png", b"pngdata")
    sb.put("linux/reader/0123abcd.txt", b"state txt")
    sb.put("linux/reader/0123abcd.notes", b"highlights")
    sb.put("linux/reader/ignored.tmp", b"no")
    sb.put("documents/Inkwell Clippings.txt", b"clipping")
    out = sb.run()
    check(any("copied" in l for l in out), out)
    check(sb.local_get("Notes/a.txt") == b"note a", "note")
    check(sb.local_get("Notes/empty.txt") == b"", "empty note")
    check(sb.local_get("Sketches/canvas.bmp") == b"bmpdata", "sketch")
    check(sb.local_get("Screenshots/shot1.png") == b"pngdata", "shot")
    check(sb.local_get("Reading/0123abcd.txt") == b"state txt", "reader txt")
    check(sb.local_get("Reading/0123abcd.notes") == b"highlights", "reader notes")
    check(sb.local_get("Reading/Inkwell Clippings.txt") == b"clipping", "clippings")
    check(not os.path.exists(sb.local("Reading/ignored.tmp")), "non .txt/.notes ignored")
    st = sb.state()
    check("Notes/a.txt" in st["files"] and st["files"]["Notes/a.txt"]["size"] == 6, st)
    check(all(k in st["files"]["Notes/a.txt"] for k in ("path", "size", "hash", "time")), "state fields")
    sb.clear_log()
    out = sb.run()
    check(out == [], "unchanged run says nothing: %r" % out)
    calls = sb.log()
    # Files created within 2 s of sync re-hash once (FAT 2-second guard); older files use 1 command.
    check(len(calls) in (1, 2), "fresh files use at most 2 commands (FAT 2s guard), got %d" % len(calls))
    old_t = int(time.time()) - 60
    for rel in ("notes/a.txt", "notes/empty.txt", "sketches/canvas.bmp", "screenshots/shot1.png",
                "linux/reader/0123abcd.txt", "linux/reader/0123abcd.notes", "documents/Inkwell Clippings.txt"):
        os.utime(sb.path(rel), (old_t, old_t))
    st = sb.state()
    for v in st["files"].values():
        v["mtime"] = old_t
    with open(sb.local(".sync.json"), "w") as f:
        json.dump(st, f)
    sb.clear_log()
    out = sb.run()
    check(out == [], "older unchanged run says nothing: %r" % out)
    calls = sb.log()
    check(len(calls) == 1, "older unchanged run uses one command, got %d" % len(calls))
    check("sha256sum" not in calls[0], "unchanged run does not hash")


def test_update_backup_and_daily_hash(sb):
    p = sb.put("notes/f.txt", b"version 1")
    p2 = sb.put("notes/g.txt", b"other")
    old_t = int(time.time()) - 60
    os.utime(p, (old_t, old_t))
    os.utime(p2, (old_t, old_t))
    sb.run()
    t = os.stat(p).st_mtime
    # same size and same old time (> 2 s before sync): only the daily full hash check finds this change
    sb.put("notes/f.txt", b"version 2")
    os.utime(p, (t, t))
    out = sb.run()
    check(sb.local_get("Notes/f.txt") == b"version 1", "same size/time hidden until daily hashes")
    st = sb.state()
    old = time.time() - 2 * 86400
    st["full"] = old
    st["files"]["Notes/f.txt"]["time"] = old
    with open(sb.local(".sync.json"), "w") as f:
        json.dump(st, f)
    sb.clear_log()
    out = sb.run()
    check(sb.local_get("Notes/f.txt") == b"version 2", "daily hash finds change: %r" % out)
    calls = sb.log()
    check(len(calls) == 3, "daily check lists, hashes and copies: %d" % len(calls))
    # old copy was moved to .older with the stamped name
    odir = sb.local(".older/Notes")
    names = os.listdir(odir)
    check(len(names) == 1, names)
    check(re.fullmatch(r"f \d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d\.txt", names[0]), names[0])
    with open(os.path.join(odir, names[0]), "rb") as f:
        check(f.read() == b"version 1", "older copy content")
    # a metadata change hashes only the changed file
    sb.put("notes/f.txt", b"version 3 longer")
    sb.clear_log()
    out = sb.run()
    calls = sb.log()
    check(len(calls) == 3, calls)
    check("/mnt/us/notes/f.txt" in calls[1], "hash only f")
    check("/mnt/us/notes/g.txt" not in calls[1], "does not hash unchanged g")
    check(sb.local_get("Notes/f.txt") == b"version 3 longer", "f updated")
    # clock jump backwards must not hide a change either
    p2 = sb.path("notes/g.txt")
    t2 = os.stat(p2).st_mtime
    sb.put("notes/g.txt", b"OTHER")
    os.utime(p2, (t2, t2))
    st = sb.state()
    st["files"]["Notes/g.txt"]["time"] = time.time() + 100000
    st["full"] = time.time() + 100000
    with open(sb.local(".sync.json"), "w") as f:
        json.dump(st, f)
    sb.run()
    check(sb.local_get("Notes/g.txt") == b"OTHER", "backward clock jump still checks hash")
    # tablet file gone: Mac copy stays
    os.unlink(sb.path("notes/f.txt"))
    sb.run()
    check(sb.local_get("Notes/f.txt") == b"version 3 longer", "gone on tablet stays on Mac")


def test_mac_edit_conflict(sb):
    sb.put("notes/f.txt", b"v1")
    sb.run()
    check(sb.local_get("Notes/f.txt") == b"v1", "first copy")
    sb.local_put("Notes/f.txt", b"mac edited")
    out = sb.run()
    check(sb.local_get("Notes/f.txt") == b"mac edited", "Mac edit never overwritten")
    check(sb.local_get("Notes/f (Kindle).txt") == b"v1", "tablet one put beside: %r" % out)
    n_before = len(os.listdir(sb.local("Notes")))
    out = sb.run()
    check(len(os.listdir(sb.local("Notes"))) == n_before, "no repeated sidecar")
    sb.put("notes/f.txt", b"v2 tablet")
    out = sb.run()
    check(sb.local_get("Notes/f.txt") == b"mac edited", "Mac edit still kept")
    check(sb.local_get("Notes/f (Kindle).txt") == b"v1", "first sidecar kept")
    check(sb.local_get("Notes/f (Kindle 2).txt") == b"v2 tablet", "new tablet beside: %r" % out)
    # a fresh conflict with no old state
    sb.local_put("Notes/g.txt", b"Mac own")
    sb.put("notes/g.txt", b"tablet g")
    sb.run()
    check(sb.local_get("Notes/g.txt") == b"Mac own", "unknown local kept")
    check(sb.local_get("Notes/g (Kindle).txt") == b"tablet g", "tablet g beside")
    # broken state: compare by hash, lose nothing
    with open(sb.local(".sync.json"), "w") as f:
        f.write("{broken")
    sb.put("notes/g.txt", b"tablet g2")
    out = sb.run()
    check(sb.local_get("Notes/g.txt") == b"Mac own", "broken state does not overwrite")
    check(sb.local_get("Notes/g (Kindle).txt") == b"tablet g", "old sidecar kept")
    check(sb.local_get("Notes/g (Kindle 2).txt") == b"tablet g2", "broken state puts new beside")
    # state missing, same content: no copy, state rebuilt
    os.unlink(sb.local(".sync.json"))
    sb.clear_log()
    sb.run()
    check(sb.local_get("Notes/g.txt") == b"Mac own", "still kept")
    check(os.path.exists(sb.local(".sync.json")), "state rebuilt")


def test_weird_names_and_unicode(sb):
    names = ["a'b.txt", 'a"b.txt', 'a$b.txt', 'a\\b.txt', 'a\nb.txt', "-dash.txt",
             "😀 emoji.txt", "Grüße.txt", "L" * 200 + ".txt", "a`b;c&d.txt"]
    for i, n in enumerate(names):
        sb.put("notes/" + n, ("data %d" % i).encode())
    out = sb.run()
    check(len([l for l in out if l.startswith("copied")]) == len(names), out)
    got = os.listdir(sb.local("Notes"))
    norm = {unicodedata.normalize("NFC", n) for n in got}
    for n in names:
        check(unicodedata.normalize("NFC", n) in norm, "pulled name %r" % n)
    # NFC on tablet, NFD on Mac: same file, no duplicate
    nfc = unicodedata.normalize("NFC", "Café.txt")
    nfd = unicodedata.normalize("NFD", "Café.txt")
    sb.local_put("Notes/" + nfd, b"same")
    sb.put("notes/" + nfc, b"same")
    sb.run()
    entries = [n for n in os.listdir(sb.local("Notes")) if unicodedata.normalize("NFC", n) == unicodedata.normalize("NFC", "Café.txt")]
    check(len(entries) == 1, "normalised name is one file: %r" % entries)
    # edited Mac NFD, changed tablet NFC -> sidecar beside, still one file per name
    sb.local_put("Notes/" + nfd, b"mac cafe")
    sb.put("notes/" + nfc, b"tablet cafe")
    sb.run()
    check(sb.local_get("Notes/" + nfd) == b"mac cafe", "NFD Mac file kept")
    side = [n for n in os.listdir(sb.local("Notes")) if unicodedata.normalize("NFC", n) == unicodedata.normalize("NFC", "Café (Kindle).txt")]
    check(len(side) == 1, "sidecar normalised name %r" % side)
    check(sb.local_get("Notes/" + side[0]) == b"tablet cafe", "sidecar content")
    # the same awkward names go to the tablet from Send to Kindle
    unames = ["u'a.txt", 'u"b.txt', 'u$b.txt', 'u\\b.txt', 'u\nb.txt', '-udash.txt',
              "😀 uemoji.txt", "Grüße2.txt", "U" * 180 + ".txt"]
    with fake_sleep():
        for i, n in enumerate(unames):
            sb.send_file(n, ("up %d" % i).encode())
        # NFC on the tablet, NFD on the Mac: another content gets " 2"
        sb.put("documents/Sendé.txt", b"tablet")
        sb.send_file(unicodedata.normalize("NFD", "Sendé.txt"), b"macccc")
        out = sb.run()
        check(not any(l.startswith("error") for l in out), out)
    sent = os.listdir(sb.local("Send to Kindle/Sent"))
    for n in unames:
        check(n in sent, "awkward name moved to Sent: %r" % n)
    docs = os.listdir(sb.path("documents"))
    check(not [n for n in docs if any(c in n for c in ':?*"<>|\n\r')], "uploaded names cleaned: %r" % docs)
    for i in range(len(unames)):
        check(("up %d" % i).encode() in {open(os.path.join(sb.path("documents"), n), "rb").read() for n in docs}, "uploaded content %d" % i)
    check(sb.get("documents/Sendé.txt") == b"tablet", "NFC tablet name kept")
    check(sb.get("documents/Sendé 2.txt") == b"macccc", "NFD upload beside it as 2")


def test_send_rules(sb):
    with fake_sleep():
        exts = [".epub", ".pdf", ".txt", ".md", ".mobi", ".cbz", ".png", ".jpg"]
        for i, e in enumerate(exts):
            sb.send_file("book%d%s" % (i, e), ("book %d" % i).encode())
        sb.send_file("skip.gif", b"gif")
        out = sb.run()
        for i, e in enumerate(exts):
            check(sb.get("documents/book%d%s" % (i, e)) == ("book %d" % i).encode(), "sent " + e)
            check(not os.path.exists(os.path.join(sb.home, "Kindle", "Send to Kindle", "book%d%s" % (i, e))), "moved")
            check(os.path.exists(sb.local("Send to Kindle/Sent/book%d%s" % (i, e))), "in Sent")
        check(sb.local_get("Send to Kindle/skip.gif") == b"gif", "other kind stays")
        check(any("skip.gif" in l for l in out), "other kind named in output")
        # existing name with other content gets " 2"
        sb.put("documents/dup.epub", b"old")
        sb.send_file("dup.epub", b"new book")
        sb.run()
        check(sb.get("documents/dup.epub") == b"old", "old untouched")
        check(sb.get("documents/dup 2.epub") == b"new book", "suffix 2")
        # existing name with same content: no duplicate, moved to Sent
        sb.put("documents/same.txt", b"SAME")
        sb.send_file("same.txt", b"SAME")
        out = sb.run()
        check(sb.get("documents/same.txt") == b"SAME", "same content unchanged")
        check(not os.path.exists(sb.path("documents/same 2.txt")), "no duplicate same content")
        check(os.path.exists(sb.local("Send to Kindle/Sent/same.txt")), "same moved to Sent")
        # FAT-illegal characters are cleaned
        sb.send_file("bad:name?*.epub", b"fat")
        sb.run()
        names = os.listdir(sb.path("documents"))
        bad = [n for n in names if any(c in n for c in ':?*"<>|')]
        check(not bad, "illegal chars cleaned: %r" % bad)
        cleaned = [n for n in names if n.startswith("bad_name") and n.endswith(".epub")]
        check(len(cleaned) == 1 and sb.get("documents/" + cleaned[0]) == b"fat", "cleaned name")
        # Sent never overwritten
        sb.local_put("Send to Kindle/Sent/col.epub", b"older sent")
        sb.send_file("col.epub", b"new sent")
        sb.run()
        check(sb.local_get("Send to Kindle/Sent/col.epub") == b"older sent", "old Sent kept")
        check(sb.local_get("Send to Kindle/Sent/col 2.epub") == b"new sent", "new Sent renamed")
        check(sb.get("documents/col.epub") == b"new sent", "col sent")
        # send specific file, moved to Sent
        outside = os.path.join(sb.dir, "outside.epub")
        with open(outside, "wb") as f:
            f.write(b"outside")
        out = sb.send([outside])
        check(sb.get("documents/outside.epub") == b"outside", "send FILE")
        check(os.path.exists(sb.local("Send to Kindle/Sent/outside.epub")), "moved to Sent")


def test_send_waits_and_space(sb):
    # size changes during the 2 s look: waits
    p = sb.send_file("live.txt", b"one")

    def grow(_s):
        with open(p, "ab") as f:
            f.write(b" more")

    with fake_sleep(grow):
        out = sb.run()
    check(any("waited" in l and "live.txt" in l for l in out), out)
    check(sb.local("Send to Kindle/live.txt") and not os.path.exists(sb.path("documents/live.txt")), "still in Send")
    with fake_sleep():
        out = sb.run()
    check(sb.get("documents/live.txt") == b"one more", "sent once stable")
    with fake_sleep():
        out = sb.send([sb.local("Send to Kindle/nope.epub")])
        check(any("no such file" in l for l in out), out)
    # pretend full disk: below 300 MB stays
    sb.set_df(300 * 1024 + 1)
    sb.send_file("big.epub", b"x" * 4096)
    with fake_sleep(), envset({"FAKE_FREE_KB": 300 * 1024 + 1}):
        out = sb.run()
    check(any("big.epub" in l and "300 MB" in l for l in out), out)
    check(os.path.exists(sb.local("Send to Kindle/big.epub")), "stays in Send")
    check(not os.path.exists(sb.path("documents/big.epub")), "not on tablet")
    with fake_sleep(), envset({"FAKE_FREE_KB": 500 * 1024}):
        out = sb.run()
    check(sb.get("documents/big.epub") == b"x" * 4096, "sent when space free")
    check(os.path.exists(sb.local("Send to Kindle/Sent/big.epub")), "moved after send")


def test_cuts(sb):
    data = bytes(range(256)) * 8
    sb.put("notes/cut.bin.txt", data)
    # cut the listing itself
    out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": 11})
    check(not os.path.exists(sb.local("Notes/cut.bin.txt")), "no file from cut list")
    # cut the download at many byte positions: no real file, no Mac temp
    for n in (1, 7, 100, len(data) // 2, len(data) - 1):
        out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": n, "FAKE_CUT_MATCH": "cat "})
        check(not os.path.exists(sb.local("Notes/cut.bin.txt")), "no half file at cut %d" % n)
        temp = [x for x in os.listdir(sb.local("Notes")) if x.startswith(".alpine-sync")]
        check(not temp, "temp removed after cut: %r" % temp)
    out = sb.run()
    check(sb.local_get("Notes/cut.bin.txt") == data, "full download after cuts")
    # cut during an update: the old Mac copy stays in place until the new one is complete
    sb.put("notes/cut.bin.txt", data + b"NEW")
    for n in (1, len(data) // 2):
        out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": n, "FAKE_CUT_MATCH": "cat "})
        check(sb.local_get("Notes/cut.bin.txt") == data, "old copy stays at main on cut %d" % n)
        temp = [x for x in os.listdir(sb.local("Notes")) if x.startswith(".alpine-sync")]
        check(not temp, "temp removed after update cut")
    out = sb.run()
    check(sb.local_get("Notes/cut.bin.txt") == data + b"NEW", "updated after cuts")
    old_dir = sb.local(".older/Notes")
    check(any(open(os.path.join(old_dir, n), "rb").read() == data for n in os.listdir(old_dir)), "old copy moved to .older")
    # cut the upload stdin at many positions: stays in Send, no real docs file
    up = b"UPLOAD" * 500
    sb.send_file("up.epub", up)
    for n in (1, len(up) // 2, len(up) - 1):
        with fake_sleep():
            out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDIN": n, "FAKE_CUT_MATCH": "alpine-sync-"})
        check(os.path.exists(sb.local("Send to Kindle/up.epub")), "up stays after cut %d" % n)
        check(not os.path.exists(sb.path("documents/up.epub")), "no real upload at cut %d" % n)
        docs = os.listdir(sb.path("documents"))
        check("up.epub" not in docs, "no half name")
    # cut the output after the tablet already renamed it: Mac keeps local; next run recognises same content
    with fake_sleep():
        out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": 1, "FAKE_CUT_MATCH": "alpine-sync-"})
    check(sb.get("documents/up.epub") == up, "tablet file complete")
    check(os.path.exists(sb.local("Send to Kindle/up.epub")), "local kept after lost answer")
    with fake_sleep():
        out = sb.run()
    check(sb.get("documents/up.epub") == up, "still one copy")
    check(not os.path.exists(sb.path("documents/up 2.epub")), "no duplicate")
    check(os.path.exists(sb.local("Send to Kindle/Sent/up.epub")), "moved once confirmed")


def test_lock(sb):
    code = ("import sys,time; sys.path.insert(0, %r); import sync; "
            "lk=sync._Lock(sys.argv[1]); lk.__enter__(); print('locked', flush=True); time.sleep(1.5); lk.__exit__()") % HERE
    p = subprocess.Popen([sys.executable, "-c", code, sb.home], stdout=subprocess.PIPE, text=True)
    try:
        check(p.stdout.readline().strip() == "locked", "child holds lock")
        sb.put("notes/l.txt", b"during lock")
        out = sb.run()
        check(any("already running" in l for l in out), out)
        check(not os.path.exists(sb.local("Notes/l.txt")), "second run did nothing")
    finally:
        p.wait()
    out = sb.run()
    check(sb.local_get("Notes/l.txt") == b"during lock", "runs after lock is free")


def test_500_files(sb):
    old_t = int(time.time()) - 60
    for i in range(500):
        p = sb.put("notes/f%03d.txt" % i, ("file %d " % i + "x" * (i % 31)).encode())
        os.utime(p, (old_t, old_t))
    out = sb.run()
    check(sum(1 for l in out if l.startswith("copied")) == 500, "copied 500")
    for i in range(500):
        check(sb.local_get("Notes/f%03d.txt" % i) == ("file %d " % i + "x" * (i % 31)).encode(), "file %d" % i)
    sb.clear_log()
    out = sb.run()
    check(out == [], "unchanged 500 silent")
    check(len(sb.log()) == 1, "unchanged 500 one listing command")


def test_random_histories(sb):
    rng = random.Random(20261220)
    names = ["a.txt", "b.txt", "c.txt"]
    for hist in range(300):
        d = os.path.join(sb.dir, "h%d" % hist)
        # fresh tablet and home per history, sharing the fake ssh
        root = os.path.join(d, "tablet")
        home = os.path.join(d, "home")
        os.makedirs(os.path.join(home, "Kindle"))
        for rel in ("notes", "sketches", "screenshots", "documents", "linux/reader"):
            os.makedirs(os.path.join(root, "mnt/us", rel))
        os.makedirs(os.path.join(root, "bin"))
        with open(os.path.join(root, "bin", "sync"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(root, "bin", "sync"), 0o755)
        sb.root, sb.home = root, home
        protected = set()
        sent_protected = set()
        steps = rng.choice([1, 1, 1, 1, 2])
        for step in range(steps):
            kind = rng.choice(["tnew", "twrite", "twrite", "tdel", "medit", "send", "noop"])
            name = rng.choice(names)
            tp = os.path.join(root, "mnt/us/notes", name)
            mp = os.path.join(home, "Kindle/Notes", name)
            if kind in ("tnew", "twrite"):
                blob = ("hist %d step %d %s %d" % (hist, step, name, rng.randrange(10000))).encode()
                if kind == "tnew" and os.path.exists(tp):
                    blob += b" new"
                with open(tp, "wb") as f:
                    f.write(blob)
                # give each history write its own second, as an edit after a sync would
                stamp = 1700000000 + step * 5
                os.utime(tp, (stamp, stamp))
            elif kind == "tdel":
                if os.path.exists(tp):
                    os.unlink(tp)
            elif kind == "medit":
                if os.path.exists(mp):
                    with open(mp, "rb") as f:
                        old = f.read()
                    # the test user overwrites the Mac file: if no tablet copy is left, that was the user's own loss
                    on_tablet = False
                    for tn in names:
                        q = os.path.join(root, "mnt/us/notes", tn)
                        if os.path.exists(q):
                            with open(q, "rb") as f:
                                if f.read() == old:
                                    on_tablet = True
                    if not on_tablet:
                        protected.discard(old)
                    with open(mp, "wb") as f:
                        f.write(("mac edit %d %d" % (hist, step)).encode())
            elif kind == "send":
                sn = "s%d_%d.txt" % (hist, step)
                send = os.path.join(home, "Kindle/Send to Kindle")
                os.makedirs(send, exist_ok=True)
                blob = ("sent %d %d" % (hist, step)).encode()
                with open(os.path.join(send, sn), "wb") as f:
                    f.write(blob)
                sent_protected.add(blob)
            with fake_sleep():
                out = sb.run(env={"FAKE_LOG_DIR": ""})
            check(not any(l.startswith("error") for l in out), (hist, step, kind, out))
            # every tablet file that was synced stays on the Mac (main, sidecar or .older)
            for n in names:
                p = os.path.join(root, "mnt/us/notes", n)
                if os.path.exists(p):
                    with open(p, "rb") as f:
                        protected.add(f.read())
            contents = sb.all_contents()
            for blob in protected:
                check(blob in contents, ("lost tablet content", hist, step, kind, blob[:40], sorted(contents)[:5]))
            for blob in sent_protected:
                check(blob in contents, ("lost sent content", hist, step, blob))
                # and it is on the tablet too (unless name collision; different names here)
                found = False
                dd = os.path.join(root, "mnt/us/documents")
                for dn, _, fn in os.walk(dd):
                    for n in fn:
                        with open(os.path.join(dn, n), "rb") as f:
                            if f.read() == blob:
                                found = True
                check(found, ("sent content not on tablet", hist, step, blob))


def test_finding01_list_never_drops_folder(sb):
    # a stat that fails on a vanished file or too many arguments (small ARG_MAX)
    sb.bin("stat", r"""#!/bin/sh
[ $# -gt 55 ] && exit 1
for a in "$@"; do case "$a" in *vanish.txt) exit 1;; esac; done
exec /usr/bin/stat "$@"
""")
    for i in range(120):
        sb.put("notes/n%03d.txt" % i, ("note %d" % i).encode())
    sb.put("notes/vanish.txt", b"gone")
    out = sb.run()
    check(sum(1 for l in out if l.startswith("copied")) == 120, out)
    for i in range(120):
        check(sb.local_get("Notes/n%03d.txt" % i) == ("note %d" % i).encode(), "note %d" % i)
    # _list_remote_dir must not drop the document folder either
    for i in range(120):
        sb.put("documents/d%03d.epub" % i, ("doc %d" % i).encode())
    sb.put("documents/vanish.txt", b"gone")
    sb.send_file("d001.epub", b"doc 1")
    with fake_sleep():
        out = sb.run()
    check(not os.path.exists(sb.path("documents/d001 2.epub")), "duplicate made: %r" % out)
    check(os.path.exists(sb.local("Send to Kindle/Sent/d001.epub")), "matched doc moved to Sent: %r" % out)



def test_finding02_case_only_collision(sb):
    sb.put("notes/Diary.txt", b"Entry 1")
    sb.run()
    check(sb.local_get("Notes/Diary.txt") == b"Entry 1", "first copied")
    os.unlink(sb.path("notes/Diary.txt"))
    sb.put("notes/diary.txt", b"Entry 1\nEntry 2 - tax receipts")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), "no error on case-only name: %r" % out)
    check(sb.local_get("Notes/Diary.txt") == b"Entry 1", "old Mac file kept")
    new = [n for n in os.listdir(sb.local("Notes"))
           if unicodedata.normalize("NFC", n).casefold() not in ("diary.txt",)]
    check(len([n for n in new if b"tax receipts" in open(os.path.join(sb.local("Notes"), n), "rb").read()]) == 1,
          "new tablet copy saved beside: %r %r" % (new, out))
    n_before = len(os.listdir(sb.local("Notes")))
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(len(os.listdir(sb.local("Notes"))) == n_before, "no repeat sidecar")



def test_finding03_ssh_time_limits(sb):
    # a pretend ssh that sleeps, hangs mid-download, or trickles slowly
    slow_ssh = os.path.join(sb.dir, "slow_ssh")
    with open(slow_ssh, "w") as f:
        f.write(r'''#!/usr/bin/env python3
import os, shlex, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
mode = os.environ.get("TEST_SSH_MODE", "")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
if mode == "sleep":
    time.sleep(3.0); sys.exit(1)
if cmd.startswith("cat ") and mode in ("hang", "slow"):
    path = shlex.split(cmd)[1].replace("/mnt/us", root + "/mnt/us")
    data = open(path, "rb").read()
    if mode == "hang":
        sys.stdout.buffer.write(data[:1]); sys.stdout.buffer.flush(); time.sleep(3.0); sys.exit(0)
    step = 65536
    for i in range(0, len(data), step):
        sys.stdout.buffer.write(data[i:i+step]); sys.stdout.buffer.flush(); time.sleep(0.08)
    sys.exit(0)
real = cmd.replace("/mnt/us", root + "/mnt/us")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    os.chmod(slow_ssh, 0o755)
    old_call, old_idle = getattr(sync, "CALL_TIMEOUT", None), getattr(sync, "IDLE_TIMEOUT", None)
    sync.CALL_TIMEOUT, sync.IDLE_TIMEOUT = 1.0, 1.0
    try:
        # a sleeping ssh command must not hold the lock forever
        t0 = time.time()
        out = sb.run(ssh=slow_ssh, env={"TEST_SSH_MODE": "sleep"})
        check(time.time() - t0 < 2.0, "list hung: %.1fs" % (time.time() - t0))
        check(any("sync:" in l for l in out), out)
        sb.put("notes/after.txt", b"after")
        check(sb.local_get("Notes/after.txt") == b"after", "lock released after timeout") if False else None
        out = sb.run()
        check(sb.local_get("Notes/after.txt") == b"after", "later run works: %r" % out)
        # hung download is cut, leaves no temp and frees the lock
        sb.put("notes/hang.txt", b"abcdef")
        t0 = time.time()
        out = sb.run(ssh=slow_ssh, env={"TEST_SSH_MODE": "hang"})
        check(time.time() - t0 < 2.0, "download hung: %.1fs" % (time.time() - t0))
        check(not os.path.exists(sb.local("Notes/hang.txt")), "no half file")
        check(not [n for n in os.listdir(sb.local("Notes")) if n.startswith(".alpine-sync")], "no temp")
        # a big download that keeps making progress gets through
        sb.put("notes/slow.txt", b"S" * (400 * 1024))
        t0 = time.time()
        out = sb.run(ssh=slow_ssh, env={"TEST_SSH_MODE": "slow"})
        check(time.time() - t0 > 0.4, "was actually slow")
        check(sb.local_get("Notes/slow.txt") == b"S" * (400 * 1024), "slow download: %r" % out)
        # a big upload that keeps making progress gets through
        sb.bin("cat", r"""#!/usr/bin/env python3
import sys, time
while True:
    b = sys.stdin.buffer.read(16384)
    if not b: break
    sys.stdout.buffer.write(b); sys.stdout.buffer.flush()
    time.sleep(0.08)
""")
        sb.send_file("slow.epub", b"U" * (400 * 1024))
        with fake_sleep():
            t0 = time.time()
            out = sb.run()
        check(sb.get("documents/slow.epub") == b"U" * (400 * 1024), "slow upload: %r" % out)
        check(os.path.exists(sb.local("Send to Kindle/Sent/slow.epub")), "slow upload moved")
        # a hung upload gives up and leaves the file in Send
        hang_ssh = os.path.join(sb.dir, "hang_upload_ssh")
        with open(hang_ssh, "w") as f:
            f.write(r'''#!/usr/bin/env python3
import sys, time
cmd = " ".join(sys.argv[1:])
if "alpine-sync-" in cmd and "cat >" in cmd and "wc -c" in cmd and "sha256sum" in cmd and "mv " in cmd and "tmp=" in cmd:
    sys.stdin.buffer.read(10); sys.stdout.buffer.flush(); time.sleep(3.0); sys.exit(0)
import os, subprocess
root = os.environ["FAKE_ROOT"]
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
        os.chmod(hang_ssh, 0o755)
        sb.local_put("Send to Kindle/hang.epub", b"h" * 1000)
        with fake_sleep():
            t0 = time.time()
            out = sb.run(ssh=hang_ssh)
        check(time.time() - t0 < 2.0, "upload hung: %.1fs" % (time.time() - t0))
        check(os.path.exists(sb.local("Send to Kindle/hang.epub")), "hung upload stays in Send: %r" % out)
        check(not os.path.exists(sb.path("documents/hang.epub")), "no hung upload file")
    finally:
        sync.CALL_TIMEOUT, sync.IDLE_TIMEOUT = old_call, old_idle
        try: os.unlink(os.path.join(sb.root, "bin", "cat"))
        except OSError: pass



def test_finding04_send_replaced_while_checking(sb):
    replace_ssh = os.path.join(sb.dir, "replace_ssh")
    with open(replace_ssh, "w") as f:
        f.write(r'''#!/usr/bin/env python3
import os, subprocess, sys
cmd = " ".join(sys.argv[1:])
root = os.environ["FAKE_ROOT"]
trig = os.environ.get("TEST_TRIGGER", "")
if os.environ.get("TEST_REPLACE") and (
        (trig == "upload" and "alpine-sync-" in cmd and "sha256sum" in cmd and "cat >" in cmd) or
        (trig == "hash" and "sha256sum" in cmd and "alpine-sync-" not in cmd)):
    path = os.environ["TEST_REPLACE"]
    tmp = path + ".new"
    with open(tmp, "wb") as out:
        out.write(os.environ["TEST_NEW"].encode())
    os.replace(tmp, path)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    os.chmod(replace_ssh, 0o755)
    # replaced while the upload is in flight: old version goes to tablet, new one stays in Send
    local = sb.send_file("thesis.pdf", b"Draft with typo")
    with fake_sleep():
        out = sb.run(ssh=replace_ssh, env={"TEST_TRIGGER": "upload", "TEST_REPLACE": local,
                                           "TEST_NEW": "Corrected final"})
    check(sb.get("documents/thesis.pdf") == b"Draft with typo", "v1 uploaded")
    check(os.path.exists(local), "new v2 not moved to Sent: %r" % out)
    check(open(local, "rb").read() == b"Corrected final", "v2 still in Send")
    check(not os.path.exists(sb.local("Send to Kindle/Sent/thesis.pdf")), "Sent must not have v2")
    with fake_sleep():
        out = sb.run()
    check(sb.get("documents/thesis 2.pdf") == b"Corrected final", "v2 sent next run: %r" % out)
    check(open(sb.local("Send to Kindle/Sent/thesis.pdf"), "rb").read() == b"Corrected final", "v2 in Sent")
    # replaced while the tablet hash of the existing same-size copy is in flight
    sb.put("documents/paper.pdf", b"OLD1")
    p2 = sb.send_file("paper.pdf", b"OLD1")
    with fake_sleep():
        out = sb.run(ssh=replace_ssh, env={"TEST_TRIGGER": "hash", "TEST_REPLACE": p2,
                                           "TEST_NEW": "NEW2"})
    check(open(p2, "rb").read() == b"NEW2", "replacement kept")
    check(os.path.exists(p2), "not moved as already on Kindle: %r" % out)
    check(not os.path.exists(sb.local("Send to Kindle/Sent/paper.pdf")), "paper not falsely in Sent")
    with fake_sleep():
        out = sb.run()
    check(sb.get("documents/paper 2.pdf") == b"NEW2", "changed paper sent next run: %r" % out)



def test_finding05_mac_edit_during_download(sb):
    edit_ssh = os.path.join(sb.dir, "edit_ssh")
    with open(edit_ssh, "w") as f:
        f.write(r'''#!/usr/bin/env python3
import os, subprocess, sys
cmd = " ".join(sys.argv[1:])
root = os.environ["FAKE_ROOT"]
if cmd.startswith("cat ") and os.environ.get("TEST_EDIT_LOCAL"):
    path = os.environ["TEST_EDIT_LOCAL"]
    tmp = path + ".edit"
    with open(tmp, "wb") as out:
        out.write(os.environ["TEST_EDIT_NEW"].encode())
    os.replace(tmp, path)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    os.chmod(edit_ssh, 0o755)
    sb.put("notes/book-notes.txt", b"Ch 1")
    sb.run()
    sb.put("notes/book-notes.txt", b"Ch 1\nTablet margin note")
    lp = sb.local("Notes/book-notes.txt")
    out = sb.run(ssh=edit_ssh, env={"TEST_EDIT_LOCAL": lp, "TEST_EDIT_NEW": "Ch 1\nMy Mac rewrite"})
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/book-notes.txt") == b"Ch 1\nMy Mac rewrite", "Mac save kept: %r" % out)
    check(sb.local_get("Notes/book-notes (Kindle).txt") == b"Ch 1\nTablet margin note", "tablet copy beside")
    check(not any(b"My Mac rewrite" in open(os.path.join(dp, n), "rb").read()
                  for dp, _, fn in os.walk(sb.local(".older")) for n in fn), "Mac edit not in .older")
    # tmp must not leak if something fails after the download
    sb.put("notes/leak.txt", b"v1")
    sb.run()
    sb.put("notes/leak.txt", b"version 2")
    orig_older = sync._older_name
    def boom(*a):
        raise OSError("boom")
    sync._older_name = boom
    try:
        out = sb.run()
    finally:
        sync._older_name = orig_older
    check(any("error" in l and "leak.txt" in l for l in out), out)
    check(not [n for n in os.listdir(sb.local("Notes")) if n.startswith(".alpine-sync")], "temp cleaned")



def test_finding06_bad_local_file_and_crash_keep_state(sb):
    sb.put("notes/a.txt", b"a v1")
    sb.put("notes/b.txt", b"b v1")
    sb.run()
    bp = sb.local("Notes/b.txt")
    os.chmod(bp, 0)
    try:
        sb.put("notes/a.txt", b"a version 2 longer")
        sb.put("notes/z.txt", b"vital new note")
        out = sb.run()
        check(sb.local_get("Notes/a.txt") == b"a version 2 longer", "a updated despite bad b: %r" % out)
        check(sb.local_get("Notes/z.txt") == b"vital new note", "z copied despite bad b: %r" % out)
        st = sb.state()
        check(st["files"]["Notes/a.txt"]["hash"] == hashlib.sha256(b"a version 2 longer").hexdigest(), "a state saved")
        check(st["files"]["Notes/z.txt"]["hash"] == hashlib.sha256(b"vital new note").hexdigest(), "z state saved")
    finally:
        os.chmod(bp, 0o600)
    # a crash in the middle of the loop must not lose what was already committed
    sb.put("notes/m1.txt", b"m one")
    sb.put("notes/m2.txt", b"m two")
    orig_download = sync._download
    calls = {"n": 0}
    def crash_second(*a, **k):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise KeyboardInterrupt("lid closed")
        return orig_download(*a, **k)
    sync._download = crash_second
    try:
        try:
            sb.run()
        except KeyboardInterrupt:
            pass
    finally:
        sync._download = orig_download
    st = sb.state()
    check("Notes/m1.txt" in st["files"], "committed m1 saved before crash: %r" % st["files"].keys())



def test_finding07_fat_same_tick_and_full_advance(sb):
    p = sb.put("notes/fixed.txt", b"page=12")
    sb.run()
    t = os.stat(p).st_mtime
    sb.put("notes/fixed.txt", b"page=13")   # same size, same FAT 2-second tick
    os.utime(p, (t, t))
    out = sb.run()
    check(sb.local_get("Notes/fixed.txt") == b"page=13", "same-tick edit found: %r" % out)
    old = [n for n in os.listdir(sb.local(".older/Notes")) if n.startswith("fixed ")]
    check(len(old) == 1 and sb.local_get("Notes/fixed.txt") == b"page=13", "old copy kept in .older")
    # a failed download during the daily full check must not move full forward
    sb.put("notes/b.txt", b"b1")
    sb.run()
    st = sb.state()
    st["full"] = 0
    with open(sb.local(".sync.json"), "w") as f:
        json.dump(st, f)
    sb.put("notes/b.txt", b"b version 2 longer")
    out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": 3, "FAKE_CUT_MATCH": "cat "})
    check(any("error" in l and "b.txt" in l for l in out), out)
    check(sb.state()["full"] == 0, "full advanced after failed download: %r" % sb.state()["full"])
    out = sb.run()
    check(sb.local_get("Notes/b.txt") == b"b version 2 longer", "retry after failure: %r" % out)



def test_finding08_upload_sync_after_mv_and_traps(sb):
    order = os.path.join(sb.dir, "order.log")
    sb.bin("sync", "#!/bin/sh\nprintf 'sync %s\\n' \"$*\" >> \"$TEST_ORDER\"\nexit 0\n")
    sb.bin("mv", "#!/bin/sh\nprintf 'mv %s\\n' \"$*\" >> \"$TEST_ORDER\"\nexec /bin/mv \"$@\"\n")
    sb.send_file("manual.pdf", b"device specs")
    with fake_sleep():
        out = sb.run(env={"TEST_ORDER": order})
    check(sb.get("documents/manual.pdf") == b"device specs", out)
    lines = open(order).read().splitlines()
    check(any(l.startswith("mv ") and "manual.pdf" in l for l in lines), lines)
    mv_at = next(i for i, l in enumerate(lines) if l.startswith("mv ") and "manual.pdf" in l)
    check(any(l.startswith("sync ") for l in lines[mv_at + 1:]), "no sync after mv: %r" % lines)
    # SIGINT during upload sends the remote trap to clean the hidden temp file
    kill_ssh = os.path.join(sb.dir, "kill_ssh")
    with open(kill_ssh, "w") as f:
        f.write(r'''#!/usr/bin/env python3
import os, signal, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
if "alpine-sync-" in cmd and "cat >" in cmd and "sha256sum" in cmd and "mv " in cmd and "tmp=" in cmd:
    real = cmd.replace("/mnt/us", root + "/mnt/us")
    p = subprocess.Popen(["/bin/sh", "-c", real], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=env, start_new_session=True)
    p.stdin.write(b"partial"); p.stdin.flush()
    time.sleep(0.1)
    os.killpg(p.pid, signal.SIGINT)
    try:
        out, _ = p.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL); out, _ = p.communicate()
    sys.stdout.buffer.write(out); sys.stdout.buffer.flush()
    sys.exit(p.returncode if p.returncode >= 0 else 128 - p.returncode)
real = cmd.replace("/mnt/us", root + "/mnt/us")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    os.chmod(kill_ssh, 0o755)
    sb.send_file("big.pdf", b"B" * 500)
    with fake_sleep():
        out = sb.run(ssh=kill_ssh)
    check(not os.path.exists(sb.path("documents/big.pdf")), "no uploaded file on cut")
    check(not [n for n in os.listdir(sb.path("documents")) if n.startswith(".alpine-sync-")],
          "upload temp cleaned on SIGINT: %r" % os.listdir(sb.path("documents")))
    check(os.path.exists(sb.local("Send to Kindle/big.pdf")), "file stays in Send")



def test_finding09_long_names_fit_and_no_leak(sb):
    # tablet note whose backup name would pass 255 bytes
    n1 = "n" * 238 + ".txt"
    sb.put("notes/" + n1, b"v1")
    sb.run()
    sb.put("notes/" + n1, b"version 2")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/" + n1) == b"version 2", "long note updated: %r" % out)
    odir = sb.local(".older/Notes")
    check(any(open(os.path.join(odir, n), "rb").read() == b"v1" for n in os.listdir(odir)), "old long copy kept")
    # Mac edit + tablet change needs a sidecar that also fits
    n2 = "s" * 246 + ".txt"
    sb.put("notes/" + n2, b"v1")
    sb.run()
    sb.local_put("Notes/" + n2, b"mac edit")
    sb.put("notes/" + n2, b"tablet v2")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/" + n2) == b"mac edit", "Mac edit kept")
    side = [n for n in os.listdir(sb.local("Notes"))
            if n not in (n1, n2) and open(os.path.join(sb.local("Notes"), n), "rb").read() == b"tablet v2"]
    check(len(side) == 1 and len(side[0].encode()) <= 255 and side[0].endswith(".txt"), "sidecar fits: %r" % side)
    # a 254-byte name in Sent must not overflow or leak a full copy there
    long_send = "e" * 249 + ".epub"
    sb.local_put("Send to Kindle/Sent/" + long_send, b"older sent")
    sb.send_file(long_send, b"long book")
    with fake_sleep():
        out = sb.run()
    check(not any(l.startswith("error") or "could not" in l for l in out), out)
    check(sb.get("documents/" + long_send) == b"long book", "long sent to tablet")
    sent = os.listdir(sb.local("Send to Kindle/Sent"))
    check(long_send in sent and open(sb.local("Send to Kindle/Sent/" + long_send), "rb").read() == b"older sent", "old Sent kept")
    moved = [n for n in sent if n != long_send and open(os.path.join(sb.local("Send to Kindle/Sent"), n), "rb").read() == b"long book"]
    check(len(moved) == 1 and len(moved[0].encode()) <= 255, "new Sent name fits: %r" % moved)
    check(not [n for n in sent if n.startswith(".alpine-send")], "no leaked Sent temp: %r" % sent)
    check(not os.path.exists(sb.local("Send to Kindle/" + long_send)), "moved out of Send")
    # NFD German name must become NFC and at most 255 bytes for the tablet
    nfd = unicodedata.normalize("NFD", "ü" * 100) + ".txt"
    clean = sync._clean_fat(nfd)
    check(unicodedata.is_normalized("NFC", clean), "cleaned name is NFC: %r" % clean)
    check(len(clean.encode("utf-8")) <= 255 and clean.endswith(".txt"), "cleaned name fits: %d" % len(clean.encode()))



def test_finding10_concurrent_place_and_uploads(sb):
    # Mac: a file appears between the existence check and the rename
    folder = os.path.join(sb.dir, "race")
    os.makedirs(folder)
    tmp = os.path.join(folder, ".tmp")
    final = os.path.join(folder, "plan.txt")
    with open(tmp, "wb") as f:
        f.write(b"ours")
    real_replace, real_link = os.replace, os.link
    raced = {"done": False}
    def race_replace(a, b):
        if b == final and not raced["done"]:
            raced["done"] = True
            with open(final, "wb") as f:
                f.write(b"concurrent")
        return real_replace(a, b)
    def race_link(a, b):
        if b == final and not raced["done"]:
            raced["done"] = True
            with open(final, "wb") as f:
                f.write(b"concurrent")
        return real_link(a, b)
    sync.os.replace = race_replace
    sync.os.link = race_link
    placed = False
    try:
        try:
            sync._place_temp(tmp, final)
            placed = True
        except OSError:
            pass
    finally:
        sync.os.replace, sync.os.link = real_replace, real_link
    with open(final, "rb") as f:
        check(f.read() == b"concurrent", "concurrent Mac file overwritten")
    check(not placed, "place must fail when target exists")
    check(not os.path.exists(tmp), "tmp removed after race")
    # Tablet: two Macs send the same new name at the same time
    barrier = os.path.join(sb.dir, "barrier")
    os.makedirs(barrier)
    sb.bin("mv", r"""#!/usr/bin/env python3
import os, sys, time
d = os.environ.get("TEST_BARRIER")
if d:
    open(os.path.join(d, "seen.%d" % os.getpid()), "w").close()
    end = time.time() + 0.8
    while time.time() < end:
        if len([n for n in os.listdir(d) if n.startswith("seen.")]) >= 2:
            break
        time.sleep(0.02)
os.execv("/bin/mv", ["/bin/mv"] + sys.argv[1:])
""")
    sb.send_file("essay.epub", b"from mac one")
    home2 = os.path.join(sb.dir, "home2")
    p2 = os.path.join(home2, "Kindle", "Send to Kindle", "essay.epub")
    os.makedirs(os.path.dirname(p2))
    with open(p2, "wb") as f:
        f.write(b"from mac two")
    code = ("import sys; sys.path.insert(0, %r); import sync; sync.time.sleep=lambda s: None; "
            "print('\\n'.join(sync.run([sys.argv[3]], sys.argv[1])))") % HERE
    env1 = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir, TEST_BARRIER=barrier)
    log2 = os.path.join(sb.dir, "log2"); os.makedirs(log2)
    env2 = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=log2, TEST_BARRIER=barrier)
    p1 = subprocess.Popen([sys.executable, "-c", code, sb.home, sb.logdir, sb.ssh],
                          env=env1, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    p2p = subprocess.Popen([sys.executable, "-c", code, home2, log2, sb.ssh],
                           env=env2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    o1, e1 = p1.communicate(timeout=20)
    o2, e2 = p2p.communicate(timeout=20)
    contents = {open(os.path.join(sb.path("documents"), n), "rb").read()
                for n in os.listdir(sb.path("documents")) if not n.startswith(".")}
    check(contents == {b"from mac one", b"from mac two"},
          "both concurrent uploads survive: %r %r %r %r %r" % (o1, o2, e1, e2, contents))



def test_finding11_subdirs_clippings_and_name_pairs(sb):
    sb.put("notes/work/roadmap.txt", b"Q3 targets")
    sb.put("notes/work/deep/idea.txt", b"deep idea")
    sb.put("linux/reader/Inkwell Clippings.txt", b"reader own")
    sb.put("documents/Inkwell Clippings.txt", b"all my book highlights")
    sb.put("linux/reader/STATE.TXT", b"upper state")
    sb.put("linux/reader/HILITES.NOTES", b"upper notes")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/work/roadmap.txt") == b"Q3 targets", "subdir copied: %r" % out)
    check(sb.local_get("Notes/work/deep/idea.txt") == b"deep idea", "deep subdir copied")
    check("Notes/work/roadmap.txt" in sb.state()["files"], "nested key in state")
    contents_R = {open(os.path.join(sb.local("Reading"), n), "rb").read()
                  for n in os.listdir(sb.local("Reading"))}
    check(b"reader own" in contents_R, "reader clippings kept")
    check(b"all my book highlights" in contents_R, "documents clippings kept: %r" % out)
    check(sb.local_get("Reading/STATE.TXT") == b"upper state", "uppercase .TXT kept")
    check(sb.local_get("Reading/HILITES.NOTES") == b"upper notes", "uppercase .NOTES kept")
    # two tablet files whose names differ only by NFC/NFD (possible on Linux FAT)
    nfc = unicodedata.normalize("NFC", "Café.txt")
    nfd = unicodedata.normalize("NFD", "Café.txt")
    sb.put("notes/.store1", b"nfc data")
    sb.put("notes/.store2", b"nfd data")
    dupe_ssh = os.path.join(sb.dir, "dupe_ssh")
    with open(dupe_ssh, "w") as f:
        f.write(r'''#!/usr/bin/env python3
import hashlib, os, shlex, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
notes = root + "/mnt/us/notes/"
nfc = %r
nfd = %r
def which(path):
    if path.endswith(nfc): return notes + ".store1"
    if path.endswith(nfd): return notes + ".store2"
    return None
if "printf 'NOW" in cmd:
    out = b"NOW\0\0" + b"0\0" + str(int(time.time())).encode() + b"\0"
    for n in (nfc, nfd):
        st = os.stat(which(n))
        out += b"Notes\0" + n.encode() + b"\0" + str(st.st_size).encode() + b"\0" + str(int(st.st_mtime)).encode() + b"\0"
    sys.stdout.buffer.write(out); sys.exit(0)
if "for f in " in cmd and "sha256sum" in cmd:
    part = cmd.split("for f in ", 1)[1].split("; do", 1)[0]
    out = b""
    for pth in shlex.split(part):
        q = which(pth)
        h = hashlib.sha256(open(q, "rb").read()).hexdigest() if q else ""
        out += h.encode() + b"\0"
    sys.stdout.buffer.write(out); sys.exit(0)
if cmd.startswith("cat "):
    pth = shlex.split(cmd)[1]
    q = which(pth)
    if q:
        sys.stdout.buffer.write(open(q, "rb").read()); sys.exit(0)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''' % (nfc, nfd))
    os.chmod(dupe_ssh, 0o755)
    out = sb.run(ssh=dupe_ssh)
    check(not any(l.startswith("error") for l in out), out)
    got = {}
    for n in os.listdir(sb.local("Notes")):
        if not os.path.isfile(os.path.join(sb.local("Notes"), n)):
            continue
        with open(os.path.join(sb.local("Notes"), n), "rb") as f:
            b = f.read()
        if b in (b"nfc data", b"nfd data"):
            got[b] = unicodedata.normalize("NFC", n)
    check(got.get(b"nfc data") == unicodedata.normalize("NFC", "Café.txt"), "NFC copy: %r" % got)
    check(got.get(b"nfd data") == unicodedata.normalize("NFC", "Café (2).txt"), "NFD copy beside: %r" % got)



def test_finding12_cross_fs_move_safe(sb):
    local = sb.send_file("rare-book.epub", b"OUT-OF-PRINT SCAN")
    real_rename, real_link = os.rename, os.link
    def exdev_rename(a, b):
        if os.path.abspath(a) == os.path.abspath(local):
            raise OSError(errno.EXDEV, "cross-device link")
        return real_rename(a, b)
    def exdev_link(a, b):
        if os.path.abspath(a) == os.path.abspath(local):
            raise OSError(errno.EXDEV, "cross-device link")
        return real_link(a, b)
    sync.os.rename, sync.os.link = exdev_rename, exdev_link
    try:
        with fake_sleep():
            out = sb.send([local])
    finally:
        sync.os.rename, sync.os.link = real_rename, real_link
    check(sb.get("documents/rare-book.epub") == b"OUT-OF-PRINT SCAN", out)
    check(os.path.exists(local), "cross-fs source left on the Mac: %r" % out)
    sent = sb.local("Send to Kindle/Sent/rare-book.epub")
    check(open(sent, "rb").read() == b"OUT-OF-PRINT SCAN", "verified copy in Sent")
    check(not [n for n in os.listdir(sb.local("Send to Kindle/Sent")) if n.startswith(".alpine-send")], "no temp")
    # a non-EXDEV error must not be treated as another filesystem
    denied = sb.send_file("denied.epub", b"denied book")
    def eacces(a, b):
        if os.path.abspath(a) == os.path.abspath(denied):
            raise PermissionError(errno.EACCES, "denied")
        return real_link(a, b)
    def eacces_rename(a, b):
        if os.path.abspath(a) == os.path.abspath(denied):
            raise PermissionError(errno.EACCES, "denied")
        return real_rename(a, b)
    sync.os.link, sync.os.rename = eacces, eacces_rename
    try:
        with fake_sleep():
            out = sb.send([denied])
    finally:
        sync.os.link, sync.os.rename = real_link, real_rename
    check(os.path.exists(denied), "denied file stays: %r" % out)
    check(not os.path.exists(sb.local("Send to Kindle/Sent/denied.epub")), "no copy on EACCES")
    check(not [n for n in os.listdir(sb.local("Send to Kindle/Sent")) if n.startswith(".alpine-send")], "no temp on EACCES")
    # a source that changes during the cross-fs copy must not be replaced by a bad copy
    corrupt = sb.send_file("corrupt.epub", b"CORRECT BOOK")
    def mutate_exdev(a, b):
        if os.path.abspath(a) == os.path.abspath(corrupt):
            with open(corrupt, "wb") as f:
                f.write(b"BROKEN COPY!!")
            raise OSError(errno.EXDEV, "cross-device link")
        return real_link(a, b)
    def mutate_rename(a, b):
        if os.path.abspath(a) == os.path.abspath(corrupt):
            with open(corrupt, "wb") as f:
                f.write(b"BROKEN COPY!!")
            raise OSError(errno.EXDEV, "cross-device link")
        return real_rename(a, b)
    sync.os.link, sync.os.rename = mutate_exdev, mutate_rename
    try:
        with fake_sleep():
            out = sb.send([corrupt])
    finally:
        sync.os.link, sync.os.rename = real_link, real_rename
    check(os.path.exists(corrupt), "changed source not deleted: %r" % out)
    check(not os.path.exists(sb.local("Send to Kindle/Sent/corrupt.epub")), "bad copy not in Sent")
    check(not [n for n in os.listdir(sb.local("Send to Kindle/Sent")) if n.startswith(".alpine-send")], "no temp after bad copy")



def test_contract_backward_clock_small(sb):
    p = sb.put("notes/f.txt", b"version 1")
    sb.run()
    t = os.stat(p).st_mtime
    sb.put("notes/f.txt", b"version 2")
    os.utime(p, (t, t))
    st = sb.state()
    st["full"] = time.time()
    st["files"]["Notes/f.txt"]["time"] = time.time() + 100
    st["files"]["Notes/f.txt"]["tablet_time"] = t + 1000
    with open(sb.local(".sync.json"), "w") as f:
        json.dump(st, f)
    out = sb.run()
    check(sb.local_get("Notes/f.txt") == b"version 2", "small backward clock jump hides change: %r" % out)


def test_contract_send_stability(sb):
    p = sb.send_file("same.txt", b"one")
    def rewrite(_s):
        with open(p, "wb") as f:
            f.write(b"two")
    with fake_sleep(rewrite):
        out = sb.run()
    check(any("waited" in l and "same.txt" in l for l in out), out)
    check(not os.path.exists(sb.path("documents/same.txt")), "changed during 2 s wait not sent")
    # a change while an earlier file uploads is also caught
    a = sb.send_file("a.epub", b"AAA")
    b = sb.send_file("b.epub", b"BBB")
    touch_ssh = os.path.join(sb.dir, "touch_ssh")
    with open(touch_ssh, "w") as f:
        f.write(r'''#!/usr/bin/env python3
import os, subprocess, sys
cmd = " ".join(sys.argv[1:])
root = os.environ["FAKE_ROOT"]
if "alpine-sync-" in cmd and "cat >" in cmd and os.environ.get("TEST_TOUCH"):
    p = os.environ["TEST_TOUCH"]
    if not os.path.exists(p + ".done"):
        with open(p, "wb") as out:
            out.write(b"NEW")
        open(p + ".done", "w").close()
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    os.chmod(touch_ssh, 0o755)
    with fake_sleep():
        out = sb.run(ssh=touch_ssh, env={"TEST_TOUCH": b})
    check(sb.get("documents/a.epub") == b"AAA", "a sent: %r" % out)
    check(not os.path.exists(sb.path("documents/b.epub")), "b not sent while changing")
    check(os.path.exists(b) and open(b, "rb").read() == b"NEW", "b kept in Send")


def test_contract_df_wrapped(sb):
    sb.bin("df", r"""#!/bin/sh
case "$*" in *-P*) exit 1;; esac
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/mapper/very-long-device-name-that-wraps"
echo " 999999 0 ${FAKE_FREE_KB:-1000000} 1% /mnt/us"
""")
    sb.send_file("book.epub", b"book")
    with fake_sleep(), envset({"FAKE_FREE_KB": 500 * 1024}):
        out = sb.run()
    check(sb.get("documents/book.epub") == b"book", "sent with wrapped df: %r" % out)


def test_contract_casefold_docmap(sb):
    sb.put("documents/Book.epub", b"same content")
    sb.send_file("book.epub", b"same content")
    with fake_sleep():
        out = sb.run()
    check(not os.path.exists(sb.path("documents/book 2.epub")), "no needless 2 duplicate: %r" % out)
    check(os.path.exists(sb.local("Send to Kindle/Sent/book.epub")), "same file moved to Sent")
    check(sb.get("documents/Book.epub") == b"same content", "original stays")


def test_contract_queue_names_dirs(sb):
    d = sb.local("Send to Kindle/My.pages")
    os.makedirs(d)
    with open(os.path.join(d, "x.txt"), "wb") as f:
        f.write(b"bundle")
    with fake_sleep():
        out = sb.run()
    check(any("My.pages" in l for l in out), "directory named in output: %r" % out)
    check(os.path.isdir(d), "directory stays")


def test_contract_gnu_sha256_names(sb):
    sb.bin("sha256sum", r"""#!/usr/bin/env python3
import hashlib, sys
args = sys.argv[1:]
if not args:
    h = hashlib.sha256(sys.stdin.buffer.read()).hexdigest()
    print(h + "  -"); sys.exit(0)
p = args[-1]
h = hashlib.sha256(open(p, "rb").read()).hexdigest()
if "\\" in p or "\n" in p:
    print("\\" + h + "  " + p.replace("\\", "\\\\").replace("\n", "\\n"))
else:
    print(h + "  " + p)
""")
    sb.put("notes/back\\slash.txt", b"bs")
    sb.put("notes/new\nline.txt", b"nl")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/back\\slash.txt") == b"bs", "backslash name hashed")
    check(sb.local_get("Notes/new\nline.txt") == b"nl", "newline name hashed")
    check(sync._clean_fat("a\\b.txt") == "a_b.txt", "backslash cleaned for FAT")
    nfd = unicodedata.normalize("NFD", "ü" * 100) + ".txt"
    sb.send_file(nfd, b"german long")
    with fake_sleep():
        out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    names = [n for n in os.listdir(sb.path("documents"))
             if open(os.path.join(sb.path("documents"), n), "rb").read() == b"german long"]
    check(len(names) == 1 and unicodedata.is_normalized("NFC", names[0]) and len(names[0].encode()) <= 255,
          "german long name normalized and fits: %r" % names)



def test_loss01_kill_during_download(sb):
    sb.put("notes/big.txt", b"v1")
    sb.run()
    data2 = b"V2" * 5000
    sb.put("notes/big.txt", data2)
    pidfile = os.path.join(sb.dir, "dl.pid")
    ssh = write_script(os.path.join(sb.dir, "kill_dl_ssh"), r'''#!/usr/bin/env python3
import os, shlex, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
if cmd.startswith("cat "):
    with open(os.environ["TEST_PID"], "w") as f: f.write(str(os.getpid()))
    path = shlex.split(cmd)[1].replace("/mnt/us", root + "/mnt/us")
    data = open(path, "rb").read()
    sys.stdout.buffer.write(data[:100]); sys.stdout.buffer.flush()
    time.sleep(30); sys.exit(0)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    code = ("import sys; sys.path.insert(0, %r); import sync; "
            "sync.time.sleep=lambda s: None; print('\\n'.join(sync.run([sys.argv[1]], sys.argv[2])))") % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir, TEST_PID=pidfile)
    p = subprocess.Popen([sys.executable, "-c", code, ssh, sb.home], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        check(wait_for(lambda: os.path.exists(pidfile) and any(
            n.startswith(".alpine-sync-") for n in os.listdir(sb.local("Notes")))), "download started")
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        stop_group(pidfile)
        check(sb.local_get("Notes/big.txt") == b"v1", "old copy intact after kill")
        out = sb.run()
        check(sb.local_get("Notes/big.txt") == data2, "next run completes: %r" % out)
        check(not [n for n in os.listdir(sb.local("Notes")) if n.startswith(".alpine-sync-")],
              "stale download temp cleaned")
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        stop_group(pidfile)


def test_loss02_kill_during_placement(sb):
    sb.put("notes/place.txt", b"v1")
    sb.run()
    sb.put("notes/place.txt", b"version two longer")
    marker = os.path.join(sb.dir, "place.marker")
    code = r"""import sys, time
sys.path.insert(0, %r)
import sync
orig = sync._place_temp
def slow(tmp, final):
    open(sys.argv[3], "w").write(tmp)
    time.sleep(30)
    return orig(tmp, final)
sync._place_temp = slow
print("\n".join(sync.run([sys.argv[1]], sys.argv[2])))
""" % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir)
    p = subprocess.Popen([sys.executable, "-c", code, sb.ssh, sb.home, marker], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        check(wait_for(lambda: os.path.exists(marker)), "placement reached")
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        check(b"v1" in sb.all_contents(), "old contents somewhere after kill")
        out = sb.run()
        check(sb.local_get("Notes/place.txt") == b"version two longer", "next run places new: %r" % out)
        check(b"v1" in sb.all_contents(), "old copy still kept")
        check(not [n for n in os.listdir(sb.local("Notes")) if n.startswith(".alpine-sync-")],
              "stale placement temp cleaned")
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass


def test_loss03_kill_during_upload(sb):
    sb.bin("cat", r"""#!/usr/bin/env python3
import sys, time
while True:
    b = sys.stdin.buffer.read(8192)
    if not b: break
    sys.stdout.buffer.write(b); sys.stdout.buffer.flush()
    time.sleep(0.05)
""")
    pidfile = os.path.join(sb.dir, "up.pid")
    slow = write_script(os.path.join(sb.dir, "kill_up_ssh"), r'''#!/usr/bin/env python3
import os, subprocess, sys
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
if "alpine-sync-" in cmd and "cat >" in cmd and "sha256sum" in cmd:
    with open(os.environ["TEST_PID"], "w") as f: f.write(str(os.getpid()))
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    data = b"B" * 100000
    local = sb.send_file("big.epub", data)
    code = ("import sys; sys.path.insert(0, %r); import sync; "
            "sync.time.sleep=lambda s: None; print('\\n'.join(sync.run([sys.argv[1]], sys.argv[2])))") % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir, TEST_PID=pidfile)
    p = subprocess.Popen([sys.executable, "-c", code, slow, sb.home], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        check(wait_for(lambda: os.path.exists(pidfile) and any(
            n.startswith(".alpine-sync-") for n in os.listdir(sb.path("documents")))), "upload started")
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        stop_group(pidfile)
        check(os.path.exists(local) and open(local, "rb").read() == data, "Send file intact after kill")
        check(not os.path.exists(sb.path("documents/big.epub")), "no half document")
        for n in os.listdir(sb.path("documents")):
            if n.startswith(".alpine-sync-"):
                os.utime(os.path.join(sb.path("documents"), n), (time.time() - 1000, time.time() - 1000))
        try: os.unlink(os.path.join(sb.root, "bin", "cat"))
        except OSError: pass
        with fake_sleep():
            out = sb.run()
        check(sb.get("documents/big.epub") == data, "next run sends whole file: %r" % out)
        check(os.path.exists(sb.local("Send to Kindle/Sent/big.epub")), "moved to Sent")
        check(not [n for n in os.listdir(sb.path("documents")) if n.startswith(".alpine-sync-")],
              "old tablet temp cleaned: %r" % os.listdir(sb.path("documents")))
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        stop_group(pidfile)


def test_loss04_full_disk_download(sb):
    old = b"A" * 100
    sb.put("notes/disk.txt", old)
    sb.run()
    new = b"B" * 5000
    sb.put("notes/disk.txt", new)
    code = r"""import resource, signal, sys
sys.path.insert(0, %r)
import sync
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (1024, 1024))
print("\n".join(sync.run([sys.argv[1]], sys.argv[2])))
""" % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir)
    p = subprocess.run([sys.executable, "-c", code, sb.ssh, sb.home], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
    check(p.returncode == 0, p.stderr)
    check(sb.local_get("Notes/disk.txt") == old, "old Mac file survives full disk: %s" % p.stdout)
    check(not [n for n in os.listdir(sb.local("Notes")) if n.startswith(".alpine-sync-")],
          "no temp after full disk")
    check(sb.state()["files"]["Notes/disk.txt"]["hash"] == hashlib.sha256(old).hexdigest(), "state not advanced")
    out = sb.run()
    check(sb.local_get("Notes/disk.txt") == new, "retry after space free: %r" % out)
    check(old in sb.all_contents(), "old copy in .older")


def test_loss05_tablet_file_changes_during_copy(sb):
    v1 = b"version 1"
    v2 = b"V2 data " * 50
    v3 = b"V3 final " * 500
    sb.put("notes/change.txt", v1)
    sb.run()
    sb.put("notes/change.txt", v2)
    marker = os.path.join(sb.dir, "changed.once")
    ssh = write_script(os.path.join(sb.dir, "change_ssh"), r'''#!/usr/bin/env python3
import os, shlex, subprocess, sys
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
marker = os.environ["TEST_CHANGE"]
if cmd.startswith("cat ") and not os.path.exists(marker):
    path = shlex.split(cmd)[1].replace("/mnt/us", root + "/mnt/us")
    if path.endswith("change.txt"):
        data = open(path, "rb").read()
        sys.stdout.buffer.write(data); sys.stdout.buffer.flush()
        tmp = path + ".new"
        with open(tmp, "wb") as f: f.write(os.environ["TEST_V3"].encode())
        os.replace(tmp, path)
        open(marker, "w").close()
        sys.exit(0)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir, TEST_CHANGE=marker,
               TEST_V3=v3.decode())
    with envset(env):
        out1 = sync.run([ssh], sb.home)
    check(not any(l.startswith("error") for l in out1), out1)
    check(sb.local_get("Notes/change.txt") == v2, "v2 copied complete while tablet changed")
    out2 = sb.run()
    check(not any(l.startswith("error") for l in out2), out2)
    check(sb.local_get("Notes/change.txt") == v3, "v3 copied next: %r" % out2)
    contents = sb.all_contents()
    for blob in (v1, v2, v3):
        check(blob in contents, "all versions kept: %r" % out2)


def test_loss06_case_and_accent_names(sb):
    sb.local_put("Notes/CAFÉ.txt", b"Mac version")
    sb.put("notes/Café.txt", b"Tablet version")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/CAFÉ.txt") == b"Mac version", "Mac accented/case file kept")
    got = {open(os.path.join(sb.local("Notes"), n), "rb").read()
           for n in os.listdir(sb.local("Notes")) if os.path.isfile(os.path.join(sb.local("Notes"), n))}
    check(b"Tablet version" in got, "tablet version beside it: %r" % out)
    sb.local_put("Notes/report.txt", b"same content")
    sb.put("notes/Report.txt", b"same content")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    same = [n for n in os.listdir(sb.local("Notes"))
            if os.path.isfile(os.path.join(sb.local("Notes"), n))
            and open(os.path.join(sb.local("Notes"), n), "rb").read() == b"same content"]
    check(len(same) == 1 and same[0] == "report.txt", "same content case-only is one file: %r" % same)


def test_loss07_full_disk_tablet_upload(sb):
    data = b"D" * 4096
    local = sb.send_file("full.epub", data)
    sb.bin("cat", r"""#!/usr/bin/env python3
import sys
b = sys.stdin.buffer.read(100)
sys.stderr.write("No space left on device\n")
sys.exit(1)
""")
    with fake_sleep():
        out = sb.run()
    check(any("error" in l for l in out), out)
    check(os.path.exists(local) and open(local, "rb").read() == data, "Send file stays")
    check(not os.path.exists(sb.path("documents/full.epub")), "no document on failed upload")
    check(not [n for n in os.listdir(sb.path("documents")) if n.startswith(".alpine-sync-")],
          "no tablet temp on failed upload")
    os.unlink(os.path.join(sb.root, "bin", "cat"))
    with fake_sleep():
        out = sb.run()
    check(sb.get("documents/full.epub") == data, "sent after space free: %r" % out)
    check(os.path.exists(sb.local("Send to Kindle/Sent/full.epub")), "moved to Sent")


def test_loss08_two_runs_same_home(sb):
    marker = os.path.join(sb.dir, "locked.upload")
    slow = write_script(os.path.join(sb.dir, "slow_up_ssh"), r'''#!/usr/bin/env python3
import os, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
if "alpine-sync-" in cmd and "cat >" in cmd and "sha256sum" in cmd:
    open(os.environ["TEST_MARK"], "w").close()
    time.sleep(0.8)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    data = b"L" * 10000
    sb.send_file("locked.epub", data)
    log2 = os.path.join(sb.dir, "log2"); os.makedirs(log2)
    code = ("import sys; sys.path.insert(0, %r); import sync; "
            "sync.time.sleep=lambda s: None; print('\\n'.join(sync.run([sys.argv[1]], sys.argv[2])))") % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=log2, TEST_MARK=marker)
    p = subprocess.Popen([sys.executable, "-c", code, slow, sb.home], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        check(wait_for(lambda: os.path.exists(marker)), "first run uploading")
        sb.put("notes/while.txt", b"during lock")
        out = sb.run()
        check(any("already running" in l for l in out), out)
        check(not os.path.exists(sb.local("Notes/while.txt")), "second run did nothing")
        o, e = p.communicate(timeout=20)
        check(p.returncode == 0, e)
        check(sb.get("documents/locked.epub") == data, "first upload complete")
        check(os.path.exists(sb.local("Send to Kindle/Sent/locked.epub")), "first moved to Sent")
        out = sb.run()
        check(sb.local_get("Notes/while.txt") == b"during lock", "later run copies note: %r" % out)
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass


def test_loss09_two_runs_different_homes(sb):
    marker = os.path.join(sb.dir, "slow.upload")
    slow = write_script(os.path.join(sb.dir, "slow_up2_ssh"), r'''#!/usr/bin/env python3
import os, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
if "alpine-sync-" in cmd and "cat >" in cmd and "sha256sum" in cmd:
    open(os.environ["TEST_MARK"], "w").close()
    time.sleep(0.7)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    home2 = os.path.join(sb.dir, "home2")
    p2 = os.path.join(home2, "Kindle", "Send to Kindle", "shared.epub")
    os.makedirs(os.path.dirname(p2))
    up = b"SHARED" * 1000
    with open(p2, "wb") as f:
        f.write(up)
    sb.put("notes/fromtablet.txt", b"hello from tablet")
    log2 = os.path.join(sb.dir, "log2"); os.makedirs(log2)
    code = ("import sys; sys.path.insert(0, %r); import sync; "
            "sync.time.sleep=lambda s: None; print('\\n'.join(sync.run([sys.argv[1]], sys.argv[2])))") % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=log2, TEST_MARK=marker)
    p = subprocess.Popen([sys.executable, "-c", code, slow, home2], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        check(wait_for(lambda: os.path.exists(marker)), "second home uploading")
        out = sb.run()
        check(not any(l.startswith("error") for l in out), out)
        check(sb.local_get("Notes/fromtablet.txt") == b"hello from tablet", "home one pulls during upload")
        o, e = p.communicate(timeout=20)
        check(p.returncode == 0, e)
        check(sb.get("documents/shared.epub") == up, "upload complete")
        check(os.path.exists(os.path.join(home2, "Kindle", "Send to Kindle", "Sent", "shared.epub")),
              "second home moved its copy to Sent")
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass


def test_loss10_kill_during_list_and_stale_temps(sb):
    sb.put("notes/a.txt", b"a")
    pidfile = os.path.join(sb.dir, "ls.pid")
    ssh = write_script(os.path.join(sb.dir, "kill_ls_ssh"), r'''#!/usr/bin/env python3
import os, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
if "printf 'NOW" in cmd:
    with open(os.environ["TEST_PID"], "w") as f: f.write(str(os.getpid()))
    time.sleep(30); sys.exit(0)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    code = ("import sys; sys.path.insert(0, %r); import sync; "
            "sync.time.sleep=lambda s: None; print('\\n'.join(sync.run([sys.argv[1]], sys.argv[2])))") % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir, TEST_PID=pidfile)
    p = subprocess.Popen([sys.executable, "-c", code, ssh, sb.home], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        check(wait_for(lambda: os.path.exists(pidfile)), "listing started")
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        stop_group(pidfile)
        check(not os.path.exists(sb.local("Notes/a.txt")), "nothing half made")
        os.makedirs(sb.local("Notes"), exist_ok=True)
        stale1 = sb.local_put("Notes/.alpine-sync-00000000deadbeef.tmp", b"half")
        stale2 = sb.local_put(".sync.json.999.abcd1234.tmp", b"{half")
        out = sb.run()
        check(sb.local_get("Notes/a.txt") == b"a", "runs after killed listing: %r" % out)
        check(not os.path.exists(stale1) and not os.path.exists(stale2), "stale temps cleaned")
        check(not [n for n in os.listdir(sb.local("Notes")) if n.startswith(".alpine-sync-")], "no temp")
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        stop_group(pidfile)


def test_loss11_concurrent_replace_during_move_to_sent(sb):
    # Replace Send to Kindle file right between link and unlink (old code destroyed v2)
    p1 = sb.send_file("race1.epub", b"v1 first")
    orig_link = sync.os.link
    hit1 = [False]
    def race_link(a, b):
        r = orig_link(a, b)
        if not hit1[0] and os.path.abspath(a) == os.path.abspath(p1) and "Sent" in b:
            hit1[0] = True
            with open(p1 + ".new", "wb") as f: f.write(b"v2 must survive")
            os.replace(p1 + ".new", p1)
        return r
    sync.os.link = race_link
    try:
        with fake_sleep():
            sb.run()
    finally:
        sync.os.link = orig_link
    if hit1[0]:
        check(b"v2 must survive" in sb.all_contents(), "v2 destroyed between link and unlink")
    # Replace Send to Kindle file right between _still_same and _move_to_sent
    p2 = sb.send_file("race2.epub", b"v1 uploaded")
    orig_move = sync._move_to_sent
    hit2 = [False]
    def race_move(home, lp, *a, **k):
        if not hit2[0] and os.path.abspath(lp) == os.path.abspath(p2):
            hit2[0] = True
            with open(p2 + ".new", "wb") as f: f.write(b"v2 newer unsent")
            os.replace(p2 + ".new", p2)
        return orig_move(home, lp, *a, **k)
    sync._move_to_sent = race_move
    try:
        with fake_sleep():
            out = sb.run()
    finally:
        sync._move_to_sent = orig_move
    check(hit2[0], "race triggered")
    check(sb.get("documents/race2.epub") == b"v1 uploaded", "v1 on tablet")
    check(os.path.exists(p2) and open(p2, "rb").read() == b"v2 newer unsent", "unsent v2 put back in Send: %r" % out)
    check(not os.path.exists(sb.local("Send to Kindle/Sent/race2.epub")), "v2 must not sit unsent in Sent")
    with fake_sleep():
        sb.run()
    check(sb.get("documents/race2 2.epub") == b"v2 newer unsent", "v2 sent next run")


def test_loss12_concurrent_mac_edit_during_pull_update(sb):
    # Replace local file between old link+unlink (old code destroyed Mac edit) and around _move_excl
    sb.put("notes/n1.txt", b"v1")
    sb.run()
    sb.put("notes/n1.txt", b"tablet v2 longer")
    lp = sb.local("Notes/n1.txt")
    orig_link = sync.os.link
    orig_move = getattr(sync, "_move_excl", None)
    hit = [False]
    def race_link(a, b):
        r = orig_link(a, b)
        if not hit[0] and os.path.abspath(a) == os.path.abspath(lp) and ".older" in b:
            hit[0] = True
            with open(lp + ".new", "wb") as f: f.write(b"MY MAC EDIT")
            os.replace(lp + ".new", lp)
        return r
    def race_move(a, b):
        if not hit[0] and os.path.abspath(a) == os.path.abspath(lp) and ".older" in b:
            hit[0] = True
            with open(lp + ".new", "wb") as f: f.write(b"MY MAC EDIT")
            os.replace(lp + ".new", lp)
        return orig_move(a, b)
    sync.os.link = race_link
    if orig_move is not None:
        sync._move_excl = race_move
    try:
        out = sb.run()
    finally:
        sync.os.link = orig_link
        if orig_move is not None:
            sync._move_excl = orig_move
    check(hit[0], "pull race triggered")
    check(sb.local_get("Notes/n1.txt") == b"MY MAC EDIT", "Mac edit kept in place: %r" % out)
    check(b"tablet v2 longer" in sb.all_contents(), "tablet copy also kept")


def test_loss13_tablet_lock_not_stolen_while_busy(sb):
    # First uploader holds the tablet lock for 1.9s (> old 1.5s steal limit); second must wait, not overwrite
    barrier = os.path.join(sb.dir, "lock_barrier")
    os.makedirs(barrier)
    sb.bin("mv", r"""#!/usr/bin/env python3
import os, sys, time
d = os.environ.get("TEST_LOCK_BARRIER")
if d:
    me = os.path.join(d, "seen.%d" % os.getpid())
    open(me, "w").close()
    seen = sorted(n for n in os.listdir(d) if n.startswith("seen."))
    if seen and seen[0] == os.path.basename(me):
        time.sleep(1.9)
os.execv("/bin/mv", ["/bin/mv"] + sys.argv[1:])
""")
    sb.send_file("busy.epub", b"book from mac one")
    home2 = os.path.join(sb.dir, "home2")
    p2 = os.path.join(home2, "Kindle", "Send to Kindle", "busy.epub")
    os.makedirs(os.path.dirname(p2))
    with open(p2, "wb") as f:
        f.write(b"book from mac two")
    code = ("import sys; sys.path.insert(0, %r); import sync; sync.time.sleep=lambda s: None; "
            "print('\\n'.join(sync.run([sys.argv[3]], sys.argv[1])))") % HERE
    log2 = os.path.join(sb.dir, "log2"); os.makedirs(log2)
    env1 = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=sb.logdir, TEST_LOCK_BARRIER=barrier)
    env2 = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR=log2, TEST_LOCK_BARRIER=barrier)
    p1 = subprocess.Popen([sys.executable, "-c", code, sb.home, sb.logdir, sb.ssh],
                          env=env1, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    p2p = subprocess.Popen([sys.executable, "-c", code, home2, log2, sb.ssh],
                           env=env2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    o1, e1 = p1.communicate(timeout=20)
    o2, e2 = p2p.communicate(timeout=20)
    contents = {open(os.path.join(sb.path("documents"), n), "rb").read()
                for n in os.listdir(sb.path("documents")) if not n.startswith(".")}
    check(contents == {b"book from mac one", b"book from mac two"},
          "live tablet lock stolen and book overwritten: %r %r %r" % (o1, o2, contents))


def test_loss14_long_extension_name_fits(sb):
    # Dot early in a long title makes os.path.splitext return a huge ext; must still fit <= 255 bytes
    nm = "2026.12.20 " + "a" * 230
    sb.put("notes/" + nm, b"v1")
    sb.run()
    sb.put("notes/" + nm, b"version 2")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/" + nm) == b"version 2", "updated long-ext note: %r" % out)
    check(b"v1" in sb.all_contents(), "old copy in .older")
    nm2 = "2026.12.20 " + "b" * 230
    sb.put("notes/" + nm2, b"t1")
    sb.run()
    sb.local_put("Notes/" + nm2, b"mac edit")
    sb.put("notes/" + nm2, b"t2")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/" + nm2) == b"mac edit", "Mac edit kept")
    check(b"t2" in sb.all_contents(), "tablet sidecar saved")


def test_loss15_broken_symlink_and_file_dir_swap(sb):
    # Broken symlink at target path must not permanently block backing up tablet note
    os.makedirs(sb.local("Notes"), exist_ok=True)
    os.symlink("/nonexistent/target", sb.local("Notes/sym.txt"))
    sb.put("notes/sym.txt", b"tablet note")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(os.path.islink(sb.local("Notes/sym.txt")), "symlink untouched")
    check(b"tablet note" in sb.all_contents(), "tablet note saved beside symlink: %r" % out)
    n_before = len(os.listdir(sb.local("Notes")))
    sb.run()
    check(len(os.listdir(sb.local("Notes"))) == n_before, "no repeat sidecar beside symlink")
    # File -> directory swap on tablet must keep Mac file and still back up nested tablet file
    sb.put("notes/work", b"old work note")
    sb.run()
    os.unlink(sb.path("notes/work"))
    sb.put("notes/work/plan.txt", b"Q4 plan")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/work") == b"old work note", "Mac file kept")
    check(b"Q4 plan" in sb.all_contents(), "nested tablet file backed up: %r" % out)
    # Directory -> file swap on tablet must keep Mac dir and still back up new tablet file
    sb.put("notes/box/item.txt", b"inside box")
    sb.run()
    shutil.rmtree(sb.path("notes/box"))
    sb.put("notes/box", b"box file note")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes/box/item.txt") == b"inside box", "Mac dir kept")
    check(b"box file note" in sb.all_contents(), "tablet file backed up beside dir: %r" % out)


def test_loss16_tablet_clock_cut_list_and_sent_dir(sb):
    # 1. Old unchanged file uses 1 SSH command (tablet_time must not stay 0)
    clock_file = os.path.join(sb.dir, "tclock")
    open(clock_file, "w").write("1700003600\n")
    sb.bin("date", '#!/bin/sh\nif [ "$1" = "+%s" ]; then cat ' + shlex.quote(clock_file) + '; else /bin/date "$@"; fi\n')
    p = sb.put("notes/old.txt", b"hello 1")
    os.utime(p, (1700000000, 1700000000))
    sb.run()
    sb.clear_log()
    out = sb.run()
    check(out == [], "unchanged old file silent: %r" % out)
    check(len(sb.log()) == 1, "unchanged old file uses 1 SSH cmd, got %d" % len(sb.log()))
    # 2. Tablet clock jumps backwards -> same-size same-mtime edit outside 2s window is still caught
    open(clock_file, "w").write("1700000010\n")
    sb.put("notes/old.txt", b"hello 2")
    os.utime(p, (1700000000, 1700000000))
    out = sb.run()
    check(sb.local_get("Notes/old.txt") == b"hello 2", "backward tablet clock edit caught: %r" % out)
    # 3. Truncated LIST missing NOW sentinel with rc=0 must be rejected, not silently accepted
    trunc_ssh = write_script(os.path.join(sb.dir, "trunc_list_ssh"), r'''#!/usr/bin/env python3
import os, subprocess, sys
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
p = subprocess.run(["/bin/sh", "-c", real], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
out = p.stdout
if "printf 'NOW" in cmd:
    idx = out.rfind(b"NOW\0")
    if idx >= 0: out = out[:idx]
sys.stdout.buffer.write(out); sys.stdout.buffer.flush(); sys.exit(0)
''')
    out = sb.run(ssh=trunc_ssh)
    check(any("cut list" in l for l in out), "truncated rc=0 list rejected: %r" % out)
    # 4. Sent directory inside Send to Kindle must not produce spurious output
    sb.send_file("book.epub", b"book data")
    with fake_sleep():
        sb.run()
        out2 = sb.run()
    check(not any("Sent" in l for l in out2), "Sent dir must not be reported: %r" % out2)


def test_loss17_full_disk_state_save_no_crash(sb):
    nm = "n" * 238 + ".txt"
    sb.put("notes/" + nm, b"small")
    code = r"""import resource, signal, sys
sys.path.insert(0, %r)
import sync
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))
print("\n".join(sync.run([sys.argv[1]], sys.argv[2])))
""" % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR="")
    p = subprocess.run([sys.executable, "-c", code, sb.ssh, sb.home], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
    check(p.returncode == 0, "state save ENOSPC/EFBIG crashed sync: %s" % p.stderr)
    check(sb.local_get("Notes/" + nm) == b"small", "copied file kept")
    out = sb.run()
    check(not any(l.startswith("error") for l in out), out)


def test_review03_slow_large_files_and_no_dup_loop(sb):
    # Slow tablet sha256sum (~10 MB/s on a large book): takes 0.9s (> 0.6s limit) under /bin/dash
    sb.bin("sha256sum", r"""#!/usr/bin/env python3
import hashlib, os, sys, time
time.sleep(float(os.environ.get("TEST_HASH_DELAY", "0.25")))
args = sys.argv[1:]
data = open(args[-1], "rb").read() if args else sys.stdin.buffer.read()
print(hashlib.sha256(data).hexdigest() + "  " + (args[-1] if args else "-"))
""")
    dash = "/bin/dash" if os.path.exists("/bin/dash") else "/bin/sh"
    dash_ssh = write_script(os.path.join(sb.dir, "dash_ssh"),
        '#!/bin/bash\nroot="$FAKE_ROOT"\ncmd="$*"\ncmd="${cmd//\\/mnt\\/us/$root/mnt/us}"\nexport PATH="$root/bin:$PATH"\nexec ' + dash + ' -c "$cmd"\n')
    old_call, old_idle = sync.CALL_TIMEOUT, sync.IDLE_TIMEOUT
    old_hb = getattr(sync, "HEARTBEAT", None)
    sync.CALL_TIMEOUT, sync.IDLE_TIMEOUT = 0.6, 0.6
    if old_hb is not None:
        sync.HEARTBEAT = 0.15
    try:
        # A. Tablet->Mac: 4 files x 0.25s = 1.0s total, plus 1 single file taking 0.9s -> must pull all
        old_t = time.time() - 3600
        for i in range(4):
            p = sb.put("notes/f%d.txt" % i, ("note %d" % i).encode())
            os.utime(p, (old_t, old_t))
        out = sb.run(ssh=dash_ssh, env={"TEST_HASH_DELAY": "0.25"})
        check(not any(l.startswith("error") for l in out), "slow batch failed: %r" % out)
        for i in range(4):
            check(sb.local_get("Notes/f%d.txt" % i) == ("note %d" % i).encode(), "pulled f%d" % i)
        p = sb.put("notes/huge.txt", b"huge book note")
        os.utime(p, (old_t, old_t))
        out = sb.run(ssh=dash_ssh, env={"TEST_HASH_DELAY": "0.9"})
        check(not any(l.startswith("error") for l in out), "single slow hash failed: %r" % out)
        check(sb.local_get("Notes/huge.txt") == b"huge book note", "pulled single slow file")
        # B. Mac->Tablet: upload whose remote sha256sum takes 0.9s (> 0.6s) must succeed without duplicating
        sb.send_file("big.pdf", b"BIG BOOK DATA")
        with fake_sleep():
            out = sb.run(ssh=dash_ssh, env={"TEST_HASH_DELAY": "0.9"})
        check(not any(l.startswith("error") for l in out), "slow upload failed: %r" % out)
        check(sb.get("documents/big.pdf") == b"BIG BOOK DATA", "big.pdf uploaded")
        check(os.path.exists(sb.local("Send to Kindle/Sent/big.pdf")), "big.pdf moved to Sent")
        check(not os.path.exists(sb.path("documents/big 2.pdf")), "no duplicate big 2.pdf")
        # C. Lost 'ok' answer on slow large book: next run recognizes it, never sends twice
        sb.send_file("lostok.pdf", b"LOST OK BOOK")
        with fake_sleep():
            sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": 1, "FAKE_CUT_MATCH": "alpine-sync-", "TEST_HASH_DELAY": "0.01"})
        check(sb.get("documents/lostok.pdf") == b"LOST OK BOOK", "tablet received lostok.pdf")
        check(os.path.exists(sb.local("Send to Kindle/lostok.pdf")), "still in Send after lost answer")
        with fake_sleep():
            out = sb.run(ssh=dash_ssh, env={"TEST_HASH_DELAY": "0.9"})
        check(not any(l.startswith("error") for l in out), "dedup after lost answer failed: %r" % out)
        check(not os.path.exists(sb.path("documents/lostok 2.pdf")), "must not send lostok.pdf twice")
        check(os.path.exists(sb.local("Send to Kindle/Sent/lostok.pdf")), "recognized and moved to Sent")
        # D. Real network cut during dedup hash must NOT blindly upload 'dup 2.pdf'
        sb.put("documents/dup.pdf", b"SAME CONTENT")
        sb.send_file("dup.pdf", b"SAME CONTENT")
        with fake_sleep():
            out = sb.run(ssh=sb.cutssh, env={"FAKE_CUT_STDOUT": 1, "FAKE_CUT_MATCH": "sha256sum", "TEST_HASH_DELAY": "0.01"})
        check(not os.path.exists(sb.path("documents/dup 2.pdf")), "cut dedup hash must not create dup 2.pdf: %r" % out)
        check(os.path.exists(sb.local("Send to Kindle/dup.pdf")), "dup.pdf stays in Send after failed check")
        # E. True silence during hash still times out promptly
        silent_ssh = write_script(os.path.join(sb.dir, "silent_ssh"), "#!/bin/sh\nsleep 5\n")
        t0 = time.monotonic()
        rc, _, _ = sync._call([silent_ssh], "true")
        check(rc == 124 and time.monotonic() - t0 < 1.5, "silent call did not time out: rc=%d" % rc)
    finally:
        sync.CALL_TIMEOUT, sync.IDLE_TIMEOUT = old_call, old_idle
        if old_hb is not None:
            sync.HEARTBEAT = old_hb


def test_review02_deleted_collision_not_displaced(sb):
    # Two distinct tablet paths share destination Reading/Inkwell Clippings.txt
    sb.put("linux/reader/Inkwell Clippings.txt", b"reader archive A")
    sb.put("documents/Inkwell Clippings.txt", b"book highlights B")
    out1 = sb.run()
    check(not any(l.startswith("error") for l in out1), out1)
    check(sb.local_get("Reading/Inkwell Clippings.txt") == b"reader archive A", "A at base path")
    # Delete A on tablet: Mac copy is user's only copy and must NOT be displaced into .older/ by B
    os.unlink(sb.path("linux/reader/Inkwell Clippings.txt"))
    out2 = sb.run()
    check(not any(l.startswith("error") for l in out2), out2)
    check(sb.local_get("Reading/Inkwell Clippings.txt") == b"reader archive A",
          "A displaced by different tablet path B: %r" % out2)
    check(b"book highlights B" in sb.all_contents(), "B still preserved")
    # Third sync must not spam duplicate sidecars or displace A even if B changes
    sb.put("documents/Inkwell Clippings.txt", b"book highlights B2")
    out3 = sb.run()
    check(sb.local_get("Reading/Inkwell Clippings.txt") == b"reader archive A", "A still in place")
    check(b"book highlights B2" in sb.all_contents(), "B2 preserved")


def test_review04_stale_lock_after_backward_clock_jump(sb):
    # A leftover lock whose mtime is > 60s in the future (tablet rebooted with clock back) must not deadlock uploads
    dash = "/bin/dash" if os.path.exists("/bin/dash") else "/bin/sh"
    dash_ssh = write_script(os.path.join(sb.dir, "dash_ssh"),
        '#!/bin/bash\nroot="$FAKE_ROOT"\ncmd="$*"\ncmd="${cmd//\\/mnt\\/us/$root/mnt/us}"\nexport PATH="$root/bin:$PATH"\nexec ' + dash + ' -c "$cmd"\n')
    sb.bin("sleep", '#!/bin/sh\ncase "$1" in 0.05) exit 0;; esac\nexec /bin/sleep "$@"\n')
    sb.bin("date", '#!/bin/sh\nif [ "$1" = "+%s" ]; then echo 1700000000; else /bin/date "$@"; fi\n')
    lock = sb.path("documents/.alpine-sync.lock")
    os.mkdir(lock)
    future = 1700003600
    os.utime(lock, (future, future))
    sb.send_file("after_reboot.epub", b"book after reboot")
    with fake_sleep():
        out = sb.run(ssh=dash_ssh)
    check(not any(l.startswith("error") for l in out), "upload deadlocked on future lock: %r" % out)
    check(sb.get("documents/after_reboot.epub") == b"book after reboot", "book uploaded after clearing future lock")
    check(os.path.exists(sb.local("Send to Kindle/Sent/after_reboot.epub")), "moved to Sent")


def test_review05_list_partial_failure_not_silent(sb):
    dash = "/bin/dash" if os.path.exists("/bin/dash") else "/bin/sh"
    dash_ssh = write_script(os.path.join(sb.dir, "dash_ssh"),
        '#!/bin/bash\nroot="$FAKE_ROOT"\ncmd="$*"\ncmd="${cmd//\\/mnt\\/us/$root/mnt/us}"\nexport PATH="$root/bin:$PATH"\nexec ' + dash + ' -c "$cmd"\n')
    # A. Unmounted /mnt/us (empty mountpoint): must report sync error and NOT advance state["full"]
    sb.put("notes/a.txt", b"a1")
    sb.run(ssh=dash_ssh)
    st = sb.state(); st["full"] = 0
    with open(sb.local(".sync.json"), "w") as f: json.dump(st, f)
    empty_root = os.path.join(sb.dir, "unmounted")
    os.makedirs(os.path.join(empty_root, "mnt/us"), exist_ok=True)
    os.makedirs(os.path.join(empty_root, "bin"), exist_ok=True)
    out = sb.run(ssh=dash_ssh, env={"FAKE_ROOT": empty_root})
    check(any("sync:" in l for l in out), "unmounted /mnt/us must fail visibly: %r" % out)
    check(sb.state()["full"] == 0, "unmounted /mnt/us must not advance full")
    # B. Stray stdout banner (e.g. /etc/profile) must not silently drop the first file
    banner_ssh = write_script(os.path.join(sb.dir, "banner_ssh"),
        '#!/bin/bash\nroot="$FAKE_ROOT"\ncmd="$*"\ncmd="${cmd//\\/mnt\\/us/$root/mnt/us}"\nexport PATH="$root/bin:$PATH"\n'
        'case "$cmd" in *"printf \'NOW"*) printf "Welcome to Kindle\\n";; esac\nexec ' + dash + ' -c "$cmd"\n')
    out = sb.run(ssh=banner_ssh)
    check(any("sync:" in l for l in out), "stray banner must fail visibly instead of dropping first file: %r" % out)
    # C. Unreadable subdirectory must fail visibly instead of silently skipping files inside
    sub = sb.path("notes/secret")
    os.makedirs(sub, exist_ok=True)
    sb.put("notes/secret/hidden.txt", b"secret")
    os.chmod(sub, 0)
    try:
        st = sb.state(); st["full"] = 0
        with open(sb.local(".sync.json"), "w") as f: json.dump(st, f)
        out = sb.run(ssh=dash_ssh)
        check(any("sync:" in l or "error:" in l for l in out), "unreadable subdir silently skipped: %r" % out)
        check(sb.state()["full"] == 0, "unreadable subdir must not advance full")
    finally:
        os.chmod(sub, 0o700)
    # D. _parse_list must reject output missing trailing NUL
    bad = False
    try:
        sync._parse_list(b"Notes\0a.txt\01\01700000000")
    except ValueError:
        bad = True
    check(bad, "_parse_list accepted stream without trailing NUL")


def test_review06_concurrent_edit_and_verified_tmp_kept(sb):
    # (a) M1 saved right before _move_excl(local->older), then M2 created at local before rollback:
    # M1 must be restored visibly in Notes/ (not silently stranded in hidden .older/)
    sb.put("notes/a.txt", b"v1")
    sb.run()
    sb.put("notes/a.txt", b"tablet v2 longer")
    lp = sb.local("Notes/a.txt")
    orig_move = sync._move_excl
    stage = [0]
    def race_two_edits(a, b):
        if stage[0] == 0 and os.path.abspath(a) == os.path.abspath(lp) and ".older" in b:
            stage[0] = 1
            with open(lp + ".m1", "wb") as f: f.write(b"MAC EDIT M1")
            os.replace(lp + ".m1", lp)
            res = orig_move(a, b)
            with open(lp + ".m2", "wb") as f: f.write(b"MAC EDIT M2")
            os.replace(lp + ".m2", lp)
            return res
        return orig_move(a, b)
    sync._move_excl = race_two_edits
    try:
        out = sb.run()
    finally:
        sync._move_excl = orig_move
    check(stage[0] == 1, "race (a) triggered")
    visible = {open(os.path.join(sb.local("Notes"), n), "rb").read()
               for n in os.listdir(sb.local("Notes")) if os.path.isfile(os.path.join(sb.local("Notes"), n))}
    check(b"MAC EDIT M2" in visible and b"MAC EDIT M1" in visible and b"tablet v2 longer" in visible,
          "M1 silently stranded in .older instead of visible Notes/: %r %r" % (visible, out))
    # (c) After moving local to .older, a new Mac file appears AND tablet file vanishes before placement:
    # must place the ALREADY-VERIFIED tmp into sidecar without re-downloading from the tablet
    sb.put("notes/b.txt", b"bv1")
    sb.run()
    sb.put("notes/b.txt", b"tablet bv2 verified")
    lp2 = sb.local("Notes/b.txt")
    tp2 = sb.path("notes/b.txt")
    orig_move2 = sync._move_excl
    hit_c = [False]
    def race_appear_and_vanish(a, b):
        res = orig_move2(a, b)
        if not hit_c[0] and os.path.abspath(a) == os.path.abspath(lp2) and ".older" in b:
            hit_c[0] = True
            with open(lp2, "wb") as f: f.write(b"NEW MAC FILE")
            os.unlink(tp2)   # tablet file gone; re-download would fail!
        return res
    sync._move_excl = race_appear_and_vanish
    try:
        out = sb.run()
    finally:
        sync._move_excl = orig_move2
    check(hit_c[0], "race (c) triggered")
    check(not any(l.startswith("error") for l in out), "discarded verified tmp and failed: %r" % out)
    check(sb.local_get("Notes/b.txt") == b"NEW MAC FILE", "new Mac file kept")
    check(b"tablet bv2 verified" in sb.all_contents(), "already-verified tablet copy lost!")


def test_review07_nondir_top_folder_no_crash(sb):
    # A regular file at Kindle/Notes must not crash run(); Notes goes to Notes (Kindle) and other folders + Send work
    sb.local_put("Notes", b"my file named Notes")
    sb.put("notes/a.txt", b"tablet note")
    sb.put("sketches/s.bmp", b"sketch")
    sb.send_file("book.epub", b"book data")
    with fake_sleep():
        out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    check(sb.local_get("Notes") == b"my file named Notes", "Mac file Notes untouched")
    check(sb.local_get("Notes (Kindle)/a.txt") == b"tablet note", "tablet note saved in Notes (Kindle)")
    check(sb.local_get("Sketches/s.bmp") == b"sketch", "other folders still synced")
    check(sb.get("documents/book.epub") == b"book data", "Send to Kindle still ran")


def test_review08_edge_names_and_non_apfs_move(sb):
    # A. Non-UTF-8 bytes in tablet filename (surrogateescape) must not fail permanently on macOS APFS
    sb.put("notes/.raw1", b"non-utf8 note")
    raw_ssh = write_script(os.path.join(sb.dir, "raw_ssh"), r'''#!/usr/bin/env python3
import hashlib, os, shlex, subprocess, sys, time
root = os.environ["FAKE_ROOT"]
cmd = " ".join(sys.argv[1:])
src = root + "/mnt/us/notes/.raw1"
bad = b"bad\xffname.txt"
if "printf 'NOW" in cmd:
    st = os.stat(src)
    out = b"Notes\0" + bad + b"\0" + str(st.st_size).encode() + b"\0" + str(int(st.st_mtime)).encode() + b"\0"
    out += b"NOW\0\0" + b"0\0" + str(int(time.time())).encode() + b"\0"
    sys.stdout.buffer.write(out); sys.exit(0)
if "for f in " in cmd and "sha256sum" in cmd:
    h = hashlib.sha256(open(src, "rb").read()).hexdigest()
    sys.stdout.buffer.write(h.encode() + b"\0"); sys.exit(0)
if cmd.startswith("cat "):
    sys.stdout.buffer.write(open(src, "rb").read()); sys.exit(0)
real = cmd.replace("/mnt/us", root + "/mnt/us")
env = os.environ.copy(); env["PATH"] = root + "/bin:" + env.get("PATH", "")
sys.exit(subprocess.call(["/bin/sh", "-c", real], env=env))
''')
    out = sb.run(ssh=raw_ssh)
    check(not any(l.startswith("error") for l in out), "non-UTF-8 tablet name failed: %r" % out)
    check(b"non-utf8 note" in sb.all_contents(), "non-UTF-8 note not backed up")
    # B. _move_excl fallback when renamex_np returns ENOTSUP (non-APFS volume like ExFAT/SMB)
    if getattr(sync, "_RENAMEX_NP", None) is not None:
        orig_rx = sync._RENAMEX_NP
        def enotsup(a, b, f):
            sync.ctypes.set_errno(errno.ENOTSUP)
            return -1
        sync._RENAMEX_NP = enotsup
        try:
            sb.put("notes/exfat.txt", b"v1")
            sb.run()
            sb.put("notes/exfat.txt", b"v2 updated")
            out = sb.run()
            check(not any(l.startswith("error") for l in out), "ENOTSUP broke update: %r" % out)
            check(sb.local_get("Notes/exfat.txt") == b"v2 updated", "ENOTSUP update succeeded")
        finally:
            sync._RENAMEX_NP = orig_rx
    # C. Dot-only filename '.pdf' must keep its .pdf extension on collision
    sb.put("documents/.pdf", b"old dot pdf")
    sb.put("documents/file.pdf", b"old file pdf")
    sb.send_file(".pdf", b"new dot pdf")
    with fake_sleep():
        out = sb.run()
    check(not any(l.startswith("error") for l in out), out)
    found = [n for n in os.listdir(sb.path("documents"))
             if open(os.path.join(sb.path("documents"), n), "rb").read() == b"new dot pdf"]
    check(len(found) == 1 and found[0].lower().endswith(".pdf"),
          "dot-only .pdf lost extension: %r" % found)


def test_review09_queue_error_sidecar_time_and_crossfs_sent(sb):
    # A. Unreadable Send to Kindle directory must report an error instead of silently returning []
    send_dir = sb.local("Send to Kindle")
    os.makedirs(send_dir, exist_ok=True)
    sb.send_file("queued.epub", b"queued book")
    os.chmod(send_dir, 0)
    try:
        out = sb.run()
        check(any("error:" in l and "Send to Kindle" in l for l in out),
              "unreadable Send to Kindle silently skipped: %r" % out)
    finally:
        os.chmod(send_dir, 0o700)
    # B. Existing sidecar beside a broken symlink must NOT advance st["time"] when file wasn't hashed
    os.makedirs(sb.local("Notes"), exist_ok=True)
    os.symlink("/nonexistent/sym", sb.local("Notes/sym2.txt"))
    p = sb.put("notes/sym2.txt", b"sym data")
    old_t = time.time() - 3600
    os.utime(p, (old_t, old_t))
    sb.run()
    st = sb.state()
    old_stamp = time.time() - 1000
    st["files"]["Notes/sym2.txt"]["time"] = old_stamp
    with open(sb.local(".sync.json"), "w") as f: json.dump(st, f)
    sb.run()
    check(sb.state()["files"]["Notes/sym2.txt"]["time"] == old_stamp,
          "unverified sidecar wrongly refreshed st['time']")
    # C. Repeated cross-FS (EXDEV) runs must NOT spam Sent with 'dup 2.epub', 'dup 3.epub'
    local = sb.send_file("xfsdup.epub", b"CROSS FS BOOK")
    real_rename, real_link = os.rename, os.link
    def exdev_r(a, b):
        if os.path.abspath(a) == os.path.abspath(local):
            raise OSError(errno.EXDEV, "cross-device")
        return real_rename(a, b)
    def exdev_l(a, b):
        if os.path.abspath(a) == os.path.abspath(local):
            raise OSError(errno.EXDEV, "cross-device")
        return real_link(a, b)
    sync.os.rename, sync.os.link = exdev_r, exdev_l
    try:
        with fake_sleep():
            sb.run()
            sb.run()
    finally:
        sync.os.rename, sync.os.link = real_rename, real_link
    sent_files = [n for n in os.listdir(sb.local("Send to Kindle/Sent")) if "xfsdup" in n]
    check(sent_files == ["xfsdup.epub"], "cross-FS Sent duplicated file: %r" % sent_files)


def test_review01_stale_lock_race_and_no_clobber_mv(sb):
    dash = "/bin/dash" if os.path.exists("/bin/dash") else "/bin/sh"
    dash_ssh = write_script(os.path.join(sb.dir, "dash_ssh"),
        '#!/bin/bash\nroot="$FAKE_ROOT"\ncmd="$*"\ncmd="${cmd//\\/mnt\\/us/$root/mnt/us}"\nexport PATH="$root/bin:$PATH"\nexec ' + dash + ' -c "$cmd"\n')
    # Path A: two uploaders hit a stale lock simultaneously; without atomic reaping, B removes A's fresh lock
    sb.bin("sleep", '#!/bin/sh\ncase "$1" in 0.05) exec /bin/sleep 0.005;; esac\nexec /bin/sleep "$@"\n')
    barrier = os.path.join(sb.dir, "reap_barrier")
    os.makedirs(barrier)
    # Pause the second rmdir until after the first acquires a fresh lock and reaches mv
    sb.bin("rmdir", r"""#!/usr/bin/env python3
import os, sys, time
d = os.environ.get("TEST_REAP_BARRIER", "")
if d and any(a.endswith(".alpine-sync.lock") for a in sys.argv[1:]):
    tag = os.path.join(d, "rm.%d" % os.getpid())
    if not os.path.exists(tag):
        open(tag, "w").close()
        rms = sorted(n for n in os.listdir(d) if n.startswith("rm."))
        if len(rms) >= 2 and rms[1] == os.path.basename(tag):
            end = time.time() + 1.5
            while time.time() < end and not any(n.startswith("mv.") for n in os.listdir(d)):
                time.sleep(0.01)
os.execv("/bin/rmdir", ["/bin/rmdir"] + sys.argv[1:])
""")
    sb.bin("mv", r"""#!/usr/bin/env python3
import os, sys, time
d = os.environ.get("TEST_REAP_BARRIER", "")
if d:
    open(os.path.join(d, "mv.%d" % os.getpid()), "w").close()
    time.sleep(0.4)
os.execv("/bin/mv", ["/bin/mv"] + sys.argv[1:])
""")
    lock = sb.path("documents/.alpine-sync.lock")
    os.mkdir(lock)
    old = time.time() - 300
    os.utime(lock, (old, old))
    sb.send_file("stale.epub", b"STALE BOOK ONE")
    home2 = os.path.join(sb.dir, "home2")
    p2 = os.path.join(home2, "Kindle", "Send to Kindle", "stale.epub")
    os.makedirs(os.path.dirname(p2))
    with open(p2, "wb") as f: f.write(b"STALE BOOK TWO")
    code = ("import sys; sys.path.insert(0, %r); import sync; sync.time.sleep=lambda s: None; "
            "print('\\n'.join(sync.run([sys.argv[2]], sys.argv[1])))") % HERE
    env = dict(os.environ, FAKE_ROOT=sb.root, FAKE_LOG_DIR="", TEST_REAP_BARRIER=barrier)
    p1 = subprocess.Popen([sys.executable, "-c", code, sb.home, dash_ssh],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    p2p = subprocess.Popen([sys.executable, "-c", code, home2, dash_ssh],
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    o1, e1 = p1.communicate(timeout=20)
    o2, e2 = p2p.communicate(timeout=20)
    contents = {open(os.path.join(sb.path("documents"), n), "rb").read()
                for n in os.listdir(sb.path("documents")) if not n.startswith(".")}
    check(contents == {b"STALE BOOK ONE", b"STALE BOOK TWO"},
          "stale-lock reap race overwrote upload: %r %r %r" % (o1, o2, contents))
    # Path B: tablet app creates destination right between [ -e "$final" ] and mv
    os.unlink(os.path.join(sb.root, "bin", "rmdir"))
    sb.bin("mv", r"""#!/usr/bin/env python3
import os, sys
dst = sys.argv[-1]
if dst.endswith("tablet_race.epub") and not os.path.exists(dst):
    with open(dst, "wb") as f: f.write(b"TABLET APP FILE")
os.execv("/bin/mv", ["/bin/mv"] + sys.argv[1:])
""")
    sb.send_file("tablet_race.epub", b"MAC UPLOADED BOOK")
    with fake_sleep():
        out = sb.run(ssh=dash_ssh)
    check(sb.get("documents/tablet_race.epub") == b"TABLET APP FILE",
          "mv clobbered concurrently created tablet file: %r" % out)
    check(sb.get("documents/tablet_race 2.epub") == b"MAC UPLOADED BOOK",
          "Mac upload did not retry as ' 2': %r" % out)


def test_task3_rename_away_and_back_with_old_mtime(sb):
    # Rename away (case or Unicode) or delete, sync, then rename back/recreate with same size & old mtime
    old_t = int(time.time()) - 3600
    p = sb.put("notes/a.txt", b"version 11111")
    os.utime(p, (old_t, old_t))
    sb.run()
    # Case rename away -> sync -> case rename back with same-size old-mtime edit
    os.rename(sb.path("notes/a.txt"), sb.path("notes/A.TXT"))
    sb.run()
    os.rename(sb.path("notes/A.TXT"), sb.path("notes/a.txt"))
    p = sb.put("notes/a.txt", b"VERSION 22222")
    os.utime(p, (old_t, old_t))
    out = sb.run()
    check(b"VERSION 22222" in sb.all_contents(),
          "rename-away-and-back with old mtime missed: %r" % out)
    # Unicode NFC -> NFD + same-size old-mtime edit between two runs
    g = sb.put("notes/Grüße.txt", b"grusse v11111")
    os.utime(g, (old_t, old_t))
    sb.run()
    nfd = unicodedata.normalize("NFD", "Grüße.txt")
    os.rename(sb.path("notes/Grüße.txt"), sb.path("notes/" + nfd))
    g2 = sb.put("notes/" + nfd, b"GRUSSE V22222")
    os.utime(g2, (old_t, old_t))
    out2 = sb.run()
    check(b"GRUSSE V22222" in sb.all_contents(),
          "NFC->NFD rename with old mtime missed: %r" % out2)
    # Delete -> sync -> recreate with preserved old mtime & same size
    d = sb.put("notes/del.txt", b"deleted 11111")
    os.utime(d, (old_t, old_t))
    sb.run()
    os.unlink(d)
    sb.run()
    d2 = sb.put("notes/del.txt", b"NEWFILE 22222")
    os.utime(d2, (old_t, old_t))
    out3 = sb.run()
    check(b"NEWFILE 22222" in sb.all_contents(),
          "delete-and-recreate with old mtime missed: %r" % out3)



def test_space_when_df_fails(sb):
    """The real Kindle (20 Dec 2026): df ends with an error for /mnt/us, stat -f knows the free space."""
    def answer(text, rc):
        p = os.path.join(sb_dir, "ssh"); open(p, "w").write("#!/bin/sh\ncat <<'X'\n%s\nX\nexit %d\n" % (text, rc)); os.chmod(p, 0o755); return [p]
    with tempfile.TemporaryDirectory(dir=TMP) as sb_dir:
        head = "Filesystem 1024-blocks Used Available Capacity Mounted on"
        assert sync._free_kb(answer("free 176662 8192\n" + head, 1)) == 1413296
        assert sync._free_kb(answer(head, 1)) is None
        assert sync._free_kb(answer(head + "\n/dev/loop0 2000 500 1500 25% /mnt/us", 0)) == 1500



def test_finding_stale_cleanup_keeps_user_files(sb):
    sb.put("notes/.alpine-sync-user.tmp", b"tablet v1")
    out = sb.run()
    check(sb.local_get("Notes/.alpine-sync-user.tmp") == b"tablet v1", out)
    sb.local_put("Notes/.alpine-sync-user.tmp", b"mac edit")
    sb.local_put("Send to Kindle/.alpine-send-myfile.tmp", b"mine")
    sb.local_put("Send to Kindle/.alpine-send-0123456789ab.tmp", b"mac-only")
    sb.local_put("Notes/.alpine-send-0123456789ab.tmp", b"wrong folder send")
    sb.local_put("Notes/.sync.json.999.abcd1234.tmp", b"wrong folder state")
    out = sb.run()
    check(sb.local_get("Notes/.alpine-sync-user.tmp") == b"mac edit", "user file deleted or overwritten: %r" % out)
    check(os.path.exists(sb.local("Notes/.alpine-sync-user (Kindle).tmp")), "tablet copy kept beside: %r" % os.listdir(sb.local("Notes")))
    check(sb.local_get("Send to Kindle/.alpine-send-myfile.tmp") == b"mine", "Mac-only .tmp deleted")
    check(sb.local_get("Send to Kindle/.alpine-send-0123456789ab.tmp") == b"mac-only", "send-pattern cleaned outside Sent")
    check(sb.local_get("Notes/.alpine-send-0123456789ab.tmp") == b"wrong folder send", "send-pattern cleaned in Notes")
    check(sb.local_get("Notes/.sync.json.999.abcd1234.tmp") == b"wrong folder state", "state-pattern cleaned in Notes")
    sb.local_put("Notes/.alpine-sync-0123456789abcdef.tmp", b"orphan")
    sb.run()
    check(not os.path.exists(sb.local("Notes/.alpine-sync-0123456789abcdef.tmp")), "stale exact temp not cleaned")


def test_finding_stale_cleanup_keeps_state_referenced_temp(sb):
    name = ".alpine-sync-0123456789abcdef.tmp"
    sb.put("notes/" + name, b"tablet exact")
    out = sb.run()
    check(sb.local_get("Notes/" + name) == b"tablet exact", out)
    sb.local_put("Notes/" + name, b"mac exact")
    out = sb.run()
    check(sb.local_get("Notes/" + name) == b"mac exact", "state-referenced temp deleted: %r" % out)


def test_scan_upload_cleanup_keeps_user_temps(sb):
    u1 = sb.put("documents/.alpine-sync-user.tmp", b"user one")
    u2 = sb.put("documents/.alpine-sync-alpine-user.tmp", b"user two")
    stale = sb.put("documents/.alpine-sync-alpine-0123456789abcdef.tmp", b"stale")
    old = time.time() - 600
    for p in (u1, u2, stale): os.utime(p, (old, old))
    sb.send_file("new.epub", b"NEW BOOK")
    with fake_sleep():
        out = sb.run()
    check(sb.get("documents/new.epub") == b"NEW BOOK", out)
    check(sb.get("documents/.alpine-sync-user.tmp") == b"user one", "tablet user temp deleted")
    check(sb.get("documents/.alpine-sync-alpine-user.tmp") == b"user two", "tablet user temp deleted")
    check(not os.path.exists(stale), "stale upload temp not cleaned")

TESTS = [test_space_when_df_fails, test_pull_all_and_unchanged, test_update_backup_and_daily_hash, test_mac_edit_conflict,
         test_weird_names_and_unicode, test_send_rules, test_send_waits_and_space, test_cuts,
         test_lock, test_500_files, test_random_histories, test_finding01_list_never_drops_folder, test_finding02_case_only_collision, test_finding03_ssh_time_limits, test_finding04_send_replaced_while_checking, test_finding05_mac_edit_during_download, test_finding06_bad_local_file_and_crash_keep_state, test_finding07_fat_same_tick_and_full_advance, test_finding08_upload_sync_after_mv_and_traps, test_finding09_long_names_fit_and_no_leak, test_finding10_concurrent_place_and_uploads, test_finding11_subdirs_clippings_and_name_pairs, test_finding12_cross_fs_move_safe, test_contract_backward_clock_small, test_contract_send_stability, test_contract_df_wrapped, test_contract_casefold_docmap, test_contract_queue_names_dirs, test_contract_gnu_sha256_names, test_loss01_kill_during_download, test_loss02_kill_during_placement, test_loss03_kill_during_upload, test_loss04_full_disk_download, test_loss05_tablet_file_changes_during_copy, test_loss06_case_and_accent_names, test_loss07_full_disk_tablet_upload, test_loss08_two_runs_same_home, test_loss09_two_runs_different_homes, test_loss10_kill_during_list_and_stale_temps, test_loss11_concurrent_replace_during_move_to_sent, test_loss12_concurrent_mac_edit_during_pull_update, test_loss13_tablet_lock_not_stolen_while_busy, test_loss14_long_extension_name_fits, test_loss15_broken_symlink_and_file_dir_swap, test_loss16_tablet_clock_cut_list_and_sent_dir, test_loss17_full_disk_state_save_no_crash, test_review03_slow_large_files_and_no_dup_loop, test_review02_deleted_collision_not_displaced, test_review04_stale_lock_after_backward_clock_jump, test_review05_list_partial_failure_not_silent, test_review06_concurrent_edit_and_verified_tmp_kept, test_review07_nondir_top_folder_no_crash, test_review08_edge_names_and_non_apfs_move, test_review09_queue_error_sidecar_time_and_crossfs_sent, test_review01_stale_lock_race_and_no_clobber_mv, test_task3_rename_away_and_back_with_old_mtime, test_finding_stale_cleanup_keeps_user_files, test_finding_stale_cleanup_keeps_state_referenced_temp, test_scan_upload_cleanup_keeps_user_temps]


def main():
    wants = sys.argv[1:]
    failed = 0
    for t in TESTS:
        if wants and t.__name__ not in wants:
            continue
        sb = Sandbox()
        t0 = time.time()
        try:
            t(sb)
            print("ok   %-34s %.1fs" % (t.__name__, time.time() - t0), flush=True)
        except Exception:
            failed += 1
            print("FAIL %-34s %.1fs" % (t.__name__, time.time() - t0), flush=True)
            traceback.print_exc()
        finally:
            sb.close()
    print("failed: %d" % failed)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
