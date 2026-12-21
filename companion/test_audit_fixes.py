#!/usr/bin/env python3
"""Regression tests for AUDIT.md and FINDINGS-mac.md repairs. Run: python3 companion/test_audit_fixes.py [NAME ...]"""
import contextlib, importlib.machinery, importlib.util, io, json, math, os, plistlib, re, shlex, shutil, signal, socket, subprocess, sys, tempfile, threading, time, types, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import share, sync, live, picture, video, ai, service, epub, keepup
import test_share, test_sync

TESTS = []

def test(fn): TESTS.append(fn); return fn

@contextlib.contextmanager
def chdir(path):
    old = os.getcwd(); os.chdir(path)
    try: yield
    finally: os.chdir(old)

def load_mod(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec); loader.exec_module(mod); return mod

def alpine_module():
    d = tempfile.mkdtemp(prefix="audit-alpine-"); old = os.environ.get("ALPINE_DIR")
    os.environ["ALPINE_DIR"] = d
    try: return load_mod("alpine_audit", os.path.join(HERE, "alpine")), d
    finally:
        if old is None: os.environ.pop("ALPINE_DIR", None)
        else: os.environ["ALPINE_DIR"] = old

WALL = lambda: time.struct_time((2026, 12, 20, 9, 5, 0, 5, 355, 0))

@test
def test_audit_1_1_resume_collision():
    sb = test_sync.Sandbox(); oldenv = os.environ.get("FAKE_ROOT")
    try:
        os.environ["FAKE_ROOT"] = sb.root
        run = os.path.join(sb.dir, "run")
        data = b"OURS"
        sb.put("documents/photo.png", data)
        name = "0000000001-0000001-000001.item"
        sb.put("to-mac/" + name, test_share.item("file", "Photo", "Files", path="/mnt/us/documents/photo.png"))
        sh = share.Sharer(sb.home, run, lambda s: None, lambda s: None, lambda s: None, wall=WALL)
        dest = os.path.join(sb.home, "Kindle", share.FOLDER)
        orig = sync._receive_download; fired = [False]
        def recv(p, f):
            r = orig(p, f)
            if not fired[0]:
                fired[0] = True; os.makedirs(dest, exist_ok=True)
                with open(os.path.join(dest, "photo.png"), "wb") as g: g.write(b"OTHER")
            return r
        sync._receive_download = recv
        try:
            for _ in range(3):
                try: sh.cycle([sb.ssh])
                except Exception: pass
        finally: sync._receive_download = orig
        got = {n: open(os.path.join(dest, n), "rb").read() for n in os.listdir(dest) if os.path.isfile(os.path.join(dest, n))}
        assert b"OURS" in got.values(), got
        assert got.get("photo.png") == b"OTHER", got
    finally:
        if oldenv is None: os.environ.pop("FAKE_ROOT", None)
        else: os.environ["FAKE_ROOT"] = oldenv
        sb.close()

@test
def test_audit_1_1_resume_requires_note_id():
    sb = test_sync.Sandbox(); oldenv = os.environ.get("FAKE_ROOT")
    try:
        os.environ["FAKE_ROOT"] = sb.root
        run = os.path.join(sb.dir, "run"); os.makedirs(run)
        dest = os.path.join(sb.home, "Kindle", share.FOLDER); os.makedirs(dest)
        with open(os.path.join(dest, "photo.png"), "wb") as f: f.write(b"OTHER")
        data = b"OURS"; sb.put("documents/photo.png", data)
        name = "0000000001-0000001-000002.item"
        sb.put("to-mac/" + name, test_share.item("file", "Photo", "Files", path="/mnt/us/documents/photo.png"))
        sh = share.Sharer(sb.home, run, lambda s: None, lambda s: None, lambda s: None, wall=WALL)
        sh.pending[name] = [os.path.join(dest, "missing.md"), os.path.join(dest, "photo.png")]
        sh.save()
        try: sh.cycle([sb.ssh])
        except Exception: pass
        got = {n: open(os.path.join(dest, n), "rb").read() for n in os.listdir(dest) if os.path.isfile(os.path.join(dest, n))}
        assert b"OURS" in got.values(), got
        assert got.get("photo.png") == b"OTHER", got
    finally:
        if oldenv is None: os.environ.pop("FAKE_ROOT", None)
        else: os.environ["FAKE_ROOT"] = oldenv
        sb.close()

@test
def test_audit_1_2_deposit_shared_stem_and_latest():
    d = tempfile.mkdtemp(prefix="audit-dep-")
    try:
        home = os.path.join(d, "home"); dest = os.path.join(home, "Kindle", share.FOLDER); os.makedirs(dest)
        old = os.path.join(dest, "2026-12-20 09.05 A Page.md")
        with open(old, "w") as f: f.write("OLD NOTE")
        page = {"title": "A Page", "url": "https://x.test/", "text": "hi", "png": b"PNG"}
        md = share.deposit_web(home, page, wall=WALL, notify=lambda *a: None, clip=lambda *a: None, picture=lambda *a: None)
        assert open(old).read() == "OLD NOTE"
        assert os.path.basename(md) == "2026-12-20 09.05 A Page 2.md", md
        assert os.path.isfile(os.path.join(dest, "2026-12-20 09.05 A Page 2.png"))
        assert not os.path.exists(os.path.join(dest, "2026-12-20 09.05 A Page.png"))
        # race on the note write leaves no orphan png and takes the next shared stem
        home2 = os.path.join(d, "home2"); dest2 = os.path.join(home2, "Kindle", share.FOLDER); os.makedirs(dest2)
        orig = share.Box.write; calls = [0]
        def bad(box, final, data, tmp_name=None):
            if final.endswith(".md"):
                calls[0] += 1
                if calls[0] == 1:
                    with open(final, "wb") as f: f.write(b"RACE")
                    raise FileExistsError(final)
            return orig(box, final, data, tmp_name)
        share.Box.write = bad
        try: md2 = share.deposit_web(home2, page, wall=WALL, notify=lambda *a: None, clip=lambda *a: None, picture=lambda *a: None)
        finally: share.Box.write = orig
        assert os.path.basename(md2) == "2026-12-20 09.05 A Page 2.md", md2
        assert not os.path.exists(os.path.join(dest2, "2026-12-20 09.05 A Page.png")), os.listdir(dest2)
        # latest syncs the folder too
        box = share.Box(home, WALL); n = [0]; orig_fsync = os.fsync
        def spy(fd): n[0] += 1; return orig_fsync(fd)
        os.fsync = spy
        try: box.latest("x")
        finally: os.fsync = orig_fsync
        assert n[0] >= 2, n
        # failure removes the temp
        orig_replace = os.replace
        def bad_replace(a, b): raise OSError("no")
        os.replace = bad_replace
        try:
            try: box.latest("y")
            except OSError: pass
        finally: os.replace = orig_replace
        assert not [x for x in os.listdir(dest) if x.startswith(".alpine-share-")], os.listdir(dest)
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_audit_1_2_take_file_temp_nofollow():
    sb = test_sync.Sandbox(); oldenv = os.environ.get("FAKE_ROOT")
    try:
        os.environ["FAKE_ROOT"] = sb.root
        run = os.path.join(sb.dir, "run"); dest = os.path.join(sb.home, "Kindle", share.FOLDER); os.makedirs(dest)
        victim = os.path.join(sb.dir, "victim"); open(victim, "wb").write(b"KEEP")
        data = b"DATA"; sb.put("documents/a.bin", data)
        name = "0000000001-0000001-000003.item"
        sb.put("to-mac/" + name, test_share.item("file", "A", "Files", path="/mnt/us/documents/a.bin"))
        sh = share.Sharer(sb.home, run, lambda s: None, lambda s: None, lambda s: None, wall=WALL)
        orig_hex = share.secrets.token_hex
        seq = iter(["0" * 8, "1" * 16, "0" * 16])
        share.secrets.token_hex = lambda n: next(seq, "2" * (n * 2))
        try:
            os.symlink(victim, os.path.join(dest, share.TMP + "0" * 16 + ".tmp"))
            try: sh.cycle([sb.ssh])
            except Exception: pass
        finally: share.secrets.token_hex = orig_hex
        assert open(victim, "rb").read() == b"KEEP", "symlink temp followed"
    finally:
        if oldenv is None: os.environ.pop("FAKE_ROOT", None)
        else: os.environ["FAKE_ROOT"] = oldenv
        sb.close()

@test
def test_audit_1_3_refuse_collision_keeps_item():
    sb = test_sync.Sandbox(); oldenv = os.environ.get("FAKE_ROOT")
    try:
        os.environ["FAKE_ROOT"] = sb.root
        run = os.path.join(sb.dir, "run")
        name = "0000000001-0000001-000001.item"
        sb.put("to-mac/" + name, b"junk item")
        sb.put("to-mac/refused/" + name, b"EARLIER REFUSED")
        sh = share.Sharer(sb.home, run, lambda s: None, lambda s: None, lambda s: None, wall=WALL)
        for _ in range(3):
            try: sh.cycle([sb.ssh])
            except Exception: pass
        ref = sb.path("to-mac/refused")
        got = {n: open(os.path.join(ref, n), "rb").read() for n in os.listdir(ref)}
        assert got.get(name) == b"EARLIER REFUSED", got
        assert b"junk item" in got.values(), got
        assert not os.path.exists(sb.path("to-mac/" + name)), "item still queued or lost"
    finally:
        if oldenv is None: os.environ.pop("FAKE_ROOT", None)
        else: os.environ["FAKE_ROOT"] = oldenv
        sb.close()

@test
def test_audit_1_4_share_h_negative_time_and_paths():
    d = tempfile.mkdtemp(prefix="audit-shareh-")
    try:
        src = '''#include <time.h>
static time_t fake_time(time_t *t) { if (t) *t = -1; return -1; }
#define time fake_time
#include "share.h"
#include <stdio.h>
int main(int argc, char **argv) { printf("rc %d\\n", share_file_queued("Files", argv[1], "T", "F")); return 0; }
'''
        cpath = os.path.join(d, "t.c"); open(cpath, "w").write(src)
        exe = os.path.join(d, "t")
        apps = os.path.join(os.path.dirname(HERE), "apps")
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Wno-unused-function", "-I", apps, "-o", exe, cpath], check=True)
        root = os.path.join(d, "us"); os.makedirs(root); open(os.path.join(root, "f.txt"), "w").write("x")
        q = os.path.join(d, "q")
        env = {**os.environ, "SHARE_DIR": q, "SHARE_ROOT": root + "/", "SHARE_PORT": "1"}
        r = subprocess.run([exe, os.path.join(root, "f.txt")], env=env, capture_output=True, text=True, timeout=10)
        assert r.stdout.strip() == "rc 0", (r.stdout, r.stderr)
        names = os.listdir(q)
        assert len(names) == 1 and share.NAME.fullmatch(names[0]) and names[0].startswith("0000000000-"), names
        q2 = os.path.join(d, "q2"); env["SHARE_DIR"] = q2
        for bad in (root + "//f.txt", root + "/./f.txt"):
            r = subprocess.run([exe, bad], env=env, capture_output=True, text=True, timeout=10)
            assert r.stdout.strip() == "rc -1", (bad, r.stdout, r.stderr)
        assert not os.path.isdir(q2), os.listdir(q2) if os.path.isdir(q2) else []
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_audit_1_5_atomic_writes():
    d = tempfile.mkdtemp(prefix="audit-atomic-")
    try:
        # campus
        campus = load_mod("campus_audit", os.path.join(os.path.dirname(HERE), "apps", "campus", "campus.py"))
        campus.STATE_FILE = os.path.join(d, "state"); campus.STATE_LAST = None
        n = [0]; orig_fsync = os.fsync
        def spy(fd): n[0] += 1; return orig_fsync(fd)
        os.fsync = spy
        try: campus.write_state("online")
        finally: os.fsync = orig_fsync
        assert n[0] >= 2 and open(campus.STATE_FILE).read() == "online\n", n
        app = campus.App.__new__(campus.App); app.token_file = os.path.join(d, "tok"); app.token_url = None
        victim = os.path.join(d, "victim"); open(victim, "w").write("KEEP")
        os.symlink(victim, app.token_file + ".tmp")
        n[0] = 0; os.fsync = spy
        try: app.save_token("https://x/")
        finally: os.fsync = orig_fsync
        assert n[0] >= 2 and open(victim).read() == "KEEP" and open(app.token_file).read() == "https://x/\n", n
        big = os.path.join(d, "campus.log")
        with open(big, "w") as f: f.write("x" * (campus.Logger.MAX + 5000) + "\n")
        n[0] = 0; os.fsync = spy
        try: lg = campus.Logger(big)
        finally: os.fsync = orig_fsync
        assert n[0] >= 2 and os.path.getsize(big) <= campus.Logger.MAX, (n, os.path.getsize(big))
        # share want_open and save
        run = os.path.join(d, "run"); os.makedirs(run)
        victim2 = os.path.join(d, "victim2"); open(victim2, "w").write("KEEP")
        os.symlink(victim2, os.path.join(run, ".open-url.%d.abcd.tmp" % os.getpid()))
        orig_secrets = share.secrets
        share.secrets = types.SimpleNamespace(token_hex=lambda n: "abcd")
        try: share.want_open(run, "https://x.test/")
        finally: share.secrets = orig_secrets
        assert open(victim2).read() == "KEEP" and open(os.path.join(run, "open-url")).read() == "https://x.test/\n"
        sh = share.Sharer(os.path.join(d, "home"), run, lambda s: None, lambda s: None, lambda s: None, wall=WALL)
        n[0] = 0; os.fsync = spy
        try: sh.finish("0000000001-0000001-000001.item")
        finally: os.fsync = orig_fsync
        assert n[0] >= 2, n
        # keepup save and login
        folder = os.path.join(d, "onrun"); os.makedirs(folder)
        sup = keepup.Supervisor.__new__(keepup.Supervisor)
        sup.folder, sup.children, sup.syncer, sup.since, sup.last_json = folder, [], None, 0, None
        victim3 = os.path.join(d, "victim3"); open(victim3, "w").write("KEEP")
        os.symlink(victim3, os.path.join(folder, "on.json.part"))
        sup.save()
        assert open(victim3).read() == "KEEP" and os.path.isfile(os.path.join(folder, "on.json"))
        home = os.path.join(d, "home2"); os.makedirs(home)
        la = os.path.join(home, "Library", "LaunchAgents"); os.makedirs(la)
        victim4 = os.path.join(d, "victim4"); open(victim4, "w").write("KEEP")
        os.symlink(victim4, os.path.join(la, keepup.LABEL + ".plist.part"))
        keepup.login(True, home, os.path.join(HERE, "alpine"), folder, launchctl=("false",), uid=1)
        assert open(victim4).read() == "KEEP" and os.path.isfile(os.path.join(la, keepup.LABEL + ".plist"))
        # alpine status write, locks, log rotation
        mod, base = alpine_module(); os.makedirs(mod.RUN, 0o700, exist_ok=True)
        victim5 = os.path.join(d, "victim5"); open(victim5, "w").write("KEEP")
        tmpname = os.path.join(mod.RUN, ".status.%d.%d.tmp" % (os.getpid(), threading.get_ident()))
        os.symlink(victim5, tmpname)
        link_mod = load_mod("link_audit", os.path.join(HERE, "link.py")) if False else __import__("link")
        old_service, old_link = service.Service, link_mod.Link
        class FakeLive:
            def __init__(self, sock): self.sock, self.app = sock, None
        class FakeService:
            def __init__(self, *a, **k): self.live, self.client = FakeLive(os.path.join(base, "run", "live.sock")), None
            def start(self): pass
            def stop(self): pass
        class FakeLink:
            def __init__(self, *a, **k): self.host = None
            def start(self): raise SystemExit("stop")
            def stop(self): pass
            def save(self, *a, **k): pass
        old_flags = live.FLAGS; old_profiles = mod.profile_users
        service.Service, link_mod.Link, mod.profile_users = FakeService, FakeLink, lambda: []
        try:
            try: mod.run()
            except SystemExit: pass
        finally:
            service.Service, link_mod.Link = old_service, old_link; live.FLAGS = old_flags; mod.profile_users = old_profiles
        assert open(victim5).read() == "KEEP", "status temp followed symlink"
        assert os.path.isfile(mod.STATUS), "status not written"
        # log rotation race
        open(mod.LOG, "w").write("x" * 1000001)
        old_replace = os.replace
        def no_file(a, b): raise FileNotFoundError(a)
        os.replace = no_file
        try: mod.log("hello")
        finally: os.replace = old_replace
        assert "hello" in open(mod.LOG).read()
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_audit_1_5_alpine_locks_nofollow():
    mod, base = alpine_module()
    try:
        os.makedirs(mod.RUN, 0o700, exist_ok=True)
        old_video, old_ai = video.serve, ai.serve
        for name, call, owner in (("video.lock", mod.videorun, video), ("ai.lock", mod.airun, ai)):
            victim = os.path.join(base, "victim-" + name); open(victim, "w").write("KEEP")
            lp = os.path.join(mod.RUN, name); os.symlink(victim, lp)
            served = []; owner.serve = lambda *a, _s=served, **k: _s.append(1)
            try:
                try: call()
                except (SystemExit, OSError): pass
            finally:
                video.serve, ai.serve = old_video, old_ai
            assert open(victim).read() == "KEEP", name + " followed symlink"
            assert not served, name + " started serve despite symlink"
            os.unlink(lp)
        victim = os.path.join(base, "victim-on"); open(victim, "w").write("KEEP")
        os.symlink(victim, mod.ON_LOCK)
        class Sup:
            def __init__(self, *a, **k): pass
            def run(self): raise SystemExit("sup")
        old_sup = keepup.Supervisor; keepup.Supervisor = Sup
        try:
            try: mod.on()
            except SystemExit: pass
        finally: keepup.Supervisor = old_sup
        assert open(victim).read() == "KEEP", "ON_LOCK followed symlink"
    finally: shutil.rmtree(base, ignore_errors=True)

@test
def test_finding_01_stale_exact_names():
    sb = test_sync.Sandbox()
    try:
        sb.local_put("Notes/.alpine-sync-12345678.tmp", b"user8")
        sb.local_put("Send to Kindle/Sent/.alpine-send-abcdef12.tmp", b"user8")
        sb.local_put("Notes/.alpine-sync-0123456789abcdef.tmp", b"stale")
        out = sb.run()
        assert sb.local_get("Notes/.alpine-sync-12345678.tmp") == b"user8", out
        assert sb.local_get("Send to Kindle/Sent/.alpine-send-abcdef12.tmp") == b"user8", out
        assert not os.path.exists(sb.local("Notes/.alpine-sync-0123456789abcdef.tmp"))
    finally: sb.close()

@test
def test_finding_04_14_video_parts_and_non_utf8():
    d = tempfile.mkdtemp(prefix="audit-films-")
    try:
        films = video.Films(d)
        victim = os.path.join(d, "victim"); open(victim, "w").write("KEEP")
        os.symlink(victim, films.path + ".part")
        with films.change() as l: l.append({"id": "a"})
        assert open(victim).read() == "KEEP", "films.json.part followed symlink"
        assert films.get("a"), films.all()
        os.unlink(films.path + ".part") if os.path.islink(films.path + ".part") else None
        with open(films.path, "wb") as f: f.write(b"\xff")
        with films.change() as l: l.append({"id": "b"})
        assert not os.path.exists(films.path) or open(films.path, "rb").read() != b"\xff"
        assert open(films.path + ".broken", "rb").read() == b"\xff"
        assert films.get("b")
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_07_upload_lock_hangs():
    sb = test_sync.Sandbox()
    try:
        lock = sb.path("documents/.alpine-sync.lock")
        open(lock, "w").write("stale")
        old = time.time() - 600; os.utime(lock, (old, old))
        code = '''
import io, hashlib, sys, time
sys.path.insert(0, %r)
import sync
sync.LOCK_WAIT_STEPS, sync.LOCK_STALE, sync.IDLE_TIMEOUT, sync.HEARTBEAT = 1, 60, 1.0, 0.2
data = b"hello"
t = time.time()
rc, out = sync._upload([%r], io.BytesIO(data), "new.epub", len(data), hashlib.sha256(data).hexdigest())
print("rc", rc, "dt", round(time.time() - t, 2), "out", out)
''' % (HERE, sb.ssh)
        env = {**os.environ, "FAKE_ROOT": sb.root}
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, start_new_session=True)
        try:
            out, err = p.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid, signal.SIGKILL)
            except OSError: pass
            p.communicate()
            raise AssertionError("upload hung on stale lock")
        assert p.returncode == 0 and out.startswith("rc 16 "), (out, err)
        # a non-empty directory lock must not hang either
        shutil.rmtree(lock, ignore_errors=True) if os.path.isdir(lock) else os.unlink(lock)
        os.makedirs(lock); open(os.path.join(lock, "x"), "w").write("x"); os.utime(lock, (old, old))
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, start_new_session=True)
        try: out, err = p.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid, signal.SIGKILL)
            except OSError: pass
            p.communicate(); raise AssertionError("upload hung on dir lock")
        assert p.returncode == 0 and out.startswith("rc 16 "), (out, err)
    finally: sb.close()

@test
def test_finding_07_heartbeat_not_progress():
    d = tempfile.mkdtemp(prefix="audit-hb-")
    try:
        ssh = os.path.join(d, "ssh")
        open(ssh, "w").write("#!/bin/sh\nwhile :; do printf '.' >&2; sleep 0.1; done\n"); os.chmod(ssh, 0o755)
        code = '''
import io, hashlib, sys, time
sys.path.insert(0, %r)
import sync
sync.IDLE_TIMEOUT = 0.6
data = b"hello"
t = time.time()
rc, out = sync._upload([%r], io.BytesIO(data), "a.epub", len(data), hashlib.sha256(data).hexdigest())
print("rc", rc, "dt", round(time.time() - t, 2))
''' % (HERE, ssh)
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try: out, err = p.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid, signal.SIGKILL)
            except OSError: pass
            p.communicate(); raise AssertionError("heartbeat dots kept upload alive")
        assert p.returncode == 0 and out.startswith("rc 124 "), (out, err)
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_08_ai_talk_overlong_title():
    d = tempfile.mkdtemp(prefix="audit-ai-")
    try:
        svc = ai.Service(d, lambda s: None)
        code = '''
import json, sys
sys.path.insert(0, %r)
import ai
svc = ai.Service.__new__(ai.Service)
talk = {"id": "a", "title": "x" * 65470, "turns": [{"who": "me", "text": ""}]}
o = svc._talk_msg(talk)
print("ok", len(o["title"]), o["turns"])
''' % HERE
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=2)
        assert p.returncode == 0 and p.stdout.startswith("ok "), (p.stdout, p.stderr)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=2)
        assert r.returncode == 0
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_09_20_sync_lock_dir_and_symlink():
    for kind in ("dir", "symlink"):
        sb = test_sync.Sandbox()
        try:
            lp = os.path.join(sb.home, "Kindle", ".sync.lock")
            if kind == "dir": os.makedirs(lp)
            else:
                target = os.path.join(sb.dir, "outside_target")
                os.symlink(target, lp)
            try: out = sb.run()
            except Exception as e: raise AssertionError("%s lock raised %s: %s" % (kind, type(e).__name__, e))
            assert out == ["sync: another sync is already running"], (kind, out)
            if kind == "symlink": assert not os.path.exists(target), "symlink lock created outside file"
        finally: sb.close()

@test
def test_finding_10_11_picture_changed_guards():
    for old, new, w in ((b"\0", b"\1", 1), (b"\0", b"\1", 0), (b"\0\0", b"\0", 8), (b"\0", b"\1", 2147483648)):
        assert picture.changed(old, new, w) is None, (len(old), len(new), w)

@test
def test_finding_12_13_picture_pack_and_odd_width():
    assert picture.pack(b"\x01") == b"\x80", picture.pack(b"\x01")
    assert picture.pack(b"\x01" * 9) == b"\xff\x80", picture.pack(b"\x01" * 9)
    assert picture.pack(b"\0" * 8) == b"\0"
    assert picture.to_dots(b"\0", 1, 1) == b"\x80", picture.to_dots(b"\0", 1, 1)
    bits = picture.to_dots(b"\0", 1, 1, [(0, 0, 1, 1)])
    assert isinstance(bits, bytes) and len(bits) == 1, bits

@test
def test_finding_15_service_load_infinite_y():
    d = tempfile.mkdtemp(prefix="audit-state-")
    try:
        for bad in ('{"url":"http://a","y":1e999}', '{"url":"http://a","y":-1e999}', '{"url":"http://a","y":Infinity}'):
            svc = service.Service.__new__(service.Service); svc.state = os.path.join(d, "state.json")
            open(svc.state, "w").write(bad)
            assert svc.load() == (service.browser.START_URL, 0), bad
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_16_future_clock_hash_guard():
    sb = test_sync.Sandbox()
    try:
        clock = os.path.join(sb.dir, "tclock"); open(clock, "w").write("2000000000\n")
        sb.bin("date", "#!/bin/sh\nif [ \"$1\" = \"+%s\" ]; then cat " + shlex.quote(clock) + "; else /bin/date \"$@\"; fi\n")
        p = sb.put("notes/f.txt", b"AAAA"); t = 1700000000; os.utime(p, (t, t))
        sb.run(); assert sb.local_get("Notes/f.txt") == b"AAAA"
        sb.put("notes/f.txt", b"BBBB"); os.utime(p, (t, t))
        out = sb.run()
        assert sb.local_get("Notes/f.txt") == b"BBBB", out
    finally: sb.close()

@test
def test_finding_17_video_send_list_malformed():
    d = tempfile.mkdtemp(prefix="audit-films2-")
    try:
        films = video.Films(d)
        open(films.path, "w").write(json.dumps([{"id": "x"}, {"id": "bad\ttab", "title": "T", "length_ms": 5000, "source": "/a"}, {"id": 7}, "junk"]))
        rows = films.all()
        assert rows and all(isinstance(r, dict) and r.get("id") and "\t" not in r["id"] and "\n" not in r["id"] for r in rows), rows
        svc = video.Service.__new__(video.Service); svc.films = films; svc.stamp = None
        sent = []; svc.client = types.SimpleNamespace(say=sent.append)
        svc.send_list()
        assert sent and sent[0][:1] == b"L", sent
        lines = sent[0][1:].decode().splitlines()
        assert len(lines) == len(rows), (lines, rows)
        for line in lines:
            parts = line.split("\t"); assert len(parts) == 4 and parts[2].isdigit() and parts[3].isdigit(), line
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_18_epub_root_img():
    article = {"html": '<img xmlns="http://www.w3.org/1999/xhtml" src="x.png"/>', "title": "T", "author": "A", "url": "https://x.test/", "date": "", "lang": "en"}
    data = epub.make(article, lambda src: None)
    assert data[:2] == b"PK"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert "OEBPS/page.xhtml" in z.namelist()
        import xml.etree.ElementTree as ET
        ET.fromstring(z.read("OEBPS/page.xhtml"))

@test
def test_finding_19_ai_nonfinite_when():
    d = tempfile.mkdtemp(prefix="audit-ai2-")
    try:
        svc = ai.Service(d, lambda s: None)
        for i, text in enumerate(('{"turns":[],"when":1e999}', '{"turns":[],"when":-1e999}')):
            tid = "t%d" % i; path = os.path.join(svc.ai_dir, tid + ".json")
            open(path, "w").write(text)
            assert svc._load_talk(tid) is None
            assert not os.path.exists(path) and os.path.exists(path + ".broken"), text
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_21_understand_c1():
    assert service.understand("type a\x85b") is None
    assert service.understand("go a\x9fb") is None
    assert service.understand("type a\u2028b") is None
    assert service.understand("type ok") == ("type", ("ok",))

@test
def test_audit_2_2_live_tiny_view_and_zero_size():
    l = live.Live.__new__(live.Live)
    l.eye = "k"; l.app = types.SimpleNamespace(view=(0, 0, 24, 100, 0, 2, 21, 4), forget=lambda: None, say=lambda *a: None)
    l.most = 21; l.gen, l.paper, l.votes, l.done, l.told = 0, 0, [], None, 0
    l.ask = lambda *a: None
    orig = live.Film
    def fail(*a, **k): raise AssertionError("Film should not start")
    live.Film = fail
    try: l.begin({"pace": 0.05, "ms": 0}, [0, 0, 1, 1])
    finally: live.Film = orig
    f = live.Film.__new__(live.Film)
    f.size, f.times, f.fields, f.off, f.shut = 0, [], 4, False, False
    f.p = types.SimpleNamespace(stdout=io.BytesIO(b""))
    calls = []
    def done(*a): calls.append(1); raise AssertionError("read called done for size 0")
    f.done = done
    f.read()
    assert not calls

@test
def test_audit_2_3_live_event_safe_and_pace_and_gone():
    l = live.Live.__new__(live.Live)
    l.cond, l.inbox, l.news, l.film, l.page = threading.Condition(), __import__("collections").deque(), False, None, None
    l.eye, l.was, l.since, l.asked = None, None, 0, {}
    l.worlds, l.eyes, l.holds, l.up = {}, {}, {}, {}
    l.log = lambda s: None
    l.event({"method": "Runtime.executionContextCreated", "params": {"context": {"name": "alpine", "id": 1, "auxData": {}}}, "sessionId": "s"})
    l.event({"method": "Runtime.bindingCalled", "params": {"name": live.BINDING, "executionContextId": 1, "payload": "{bad"}, "sessionId": "s"})
    # pace 0 must not divide by zero
    l.eye = "k"; l.app = types.SimpleNamespace(view=(0, 0, 1072, 100, 0, 1, 21, 4), forget=lambda: None, say=lambda *a: None)
    l.most = 21; l.gen, l.paper, l.votes, l.done, l.told = 0, 0, [], None, 0
    l.ask = lambda *a: None
    seen = []
    orig = live.Film
    def fake_film(*a, **k): seen.append(a[5]); return types.SimpleNamespace(part=None, stop=lambda: None)
    live.Film = fake_film
    try: l.begin({"pace": 0, "ms": 1000}, [0, 0, 1, 1])
    finally: live.Film = orig
    assert seen and seen[0] >= 0.05, seen
    # gone clears eye and holds
    key = ("s", 1); film = types.SimpleNamespace(key=key); stopped = []
    l = live.Live.__new__(live.Live); l.eye = key; l.eyes = {key: {"s": "play"}}; l.holds = {key: {"frames": {}}}; l.film = film
    l.app = None; l.ask = lambda *a: None; l.done = None; l.votes = []
    class FF:
        def stop(self): stopped.append(1)
    FF.key = key
    l.film = FF()
    l.said(key, {"gone": 1})
    assert l.eye is None and l.film is None and stopped, (l.eye, l.film, stopped)

@test
def test_audit_2_9_alpine_log_rotation_race():
    mod, base = alpine_module()
    try:
        open(mod.LOG, "w").write("x" * 1000001)
        old_replace = os.replace
        def no_file(a, b): raise FileNotFoundError(a)
        os.replace = no_file
        try: mod.log("hello")
        finally: os.replace = old_replace
        assert "hello" in open(mod.LOG).read()
    finally: shutil.rmtree(base, ignore_errors=True)

@test
def test_audit_2_10_no_umask():
    d = tempfile.mkdtemp(prefix="audit-umask-")
    orig_umask, orig_run = os.umask, live.video.subprocess.run
    def bad(m): raise AssertionError("os.umask called")
    os.umask = bad
    try:
        live.video.subprocess.run = lambda *a, **k: None
        l = live.Live(os.path.join(d, "l")); os.makedirs(os.path.join(d, "l"))
        l.start(); assert (os.stat(l.sock).st_mode & 0o777) == 0o600; l.stop()
        svc = service.Service(os.path.join(d, "s.sock"), os.path.join(d, "prof"), os.path.join(d, "state.json"), lambda s: None)
        svc.start(); assert (os.stat(svc.sock).st_mode & 0o777) == 0o600; svc.stop()
        a = ai.Service(os.path.join(d, "ai"), lambda s: None); a.guard_start = lambda: None; a.guard_stop = lambda: None
        a.start(); assert (os.stat(a.sock).st_mode & 0o777) == 0o600; a.stop()
    finally:
        os.umask = orig_umask; live.video.subprocess.run = orig_run; shutil.rmtree(d, ignore_errors=True)

@test
def test_audit_3_4_alpine_on_pid_and_syncer_stop():
    mod, base = alpine_module()
    d = tempfile.mkdtemp(prefix="audit-on-")
    try:
        os.makedirs(mod.RUN, 0o700, exist_ok=True)
        lockpath = os.path.join(base, "on.lock"); mod.ON_LOCK = lockpath
        fd = os.open(lockpath, os.O_RDWR | os.O_CREAT, 0o600); __import__("fcntl").flock(fd, __import__("fcntl").LOCK_EX); os.write(fd, b"123\n")
        old_run = mod.subprocess.run
        def fake_ps(out): return types.SimpleNamespace(stdout=out)
        try:
            for text, expect in (("single", None), ("python3 /x/alpine on", 123), ("python3 /x/alpine --flag on", 123)):
                mod.subprocess.run = lambda *a, _o=text, **k: fake_ps(_o)
                try: got = mod.on_pid()
                except Exception as e: raise AssertionError("on_pid(%r) raised %s" % (text, type(e).__name__))
                assert got == expect, (text, got, expect)
        finally: mod.subprocess.run = old_run; os.close(fd)
        # Supervisor.stop kills a running Syncer child
        pidfile = os.path.join(d, "pid"); script = os.path.join(d, "slowsync")
        open(script, "w").write("#!/bin/sh\necho $$ > " + shlex.quote(pidfile) + "\nexec sleep 60\n"); os.chmod(script, 0o755)
        old_env = os.environ.get("AUDIT_PID")
        def sync_run(ssh):
            sync._call(ssh, "anything"); return []
        sup = keepup.Supervisor(d, {}, lambda s: None, lambda s: None, probe=lambda: [script], sync_run=sync_run, tick=.05)
        t = threading.Thread(target=sup.run); t.start()
        end = time.time() + 5
        while time.time() < end and not os.path.exists(pidfile): time.sleep(.05)
        assert os.path.exists(pidfile), "sync child never started"
        pid = int(open(pidfile).read().strip())
        sup.ending.set(); t.join(5)
        gone = False
        for _ in range(40):
            try: os.kill(pid, 0)
            except OSError: gone = True; break
            time.sleep(.05)
        if not gone:
            try: os.killpg(pid, signal.SIGKILL)
            except OSError: pass
            raise AssertionError("Syncer child still running after stop")
    finally:
        shutil.rmtree(base, ignore_errors=True); shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_03_service_state_symlink():
    d = tempfile.mkdtemp(prefix="audit-state2-")
    try:
        svc = service.Service.__new__(service.Service)
        svc.state = os.path.join(d, "state.json"); svc.remembered = None
        svc.page = types.SimpleNamespace(failed=False, loading=False)
        victim = os.path.join(d, "victim"); open(victim, "w").write("KEEP")
        os.symlink(victim, svc.state + ".part")
        n = [0]; orig = os.fsync
        def spy(fd): n[0] += 1; return orig(fd)
        os.fsync = spy
        try: svc.remember("https://example.com/a", 12)
        finally: os.fsync = orig
        assert open(victim).read() == "KEEP" and n[0] >= 2, n
    finally: shutil.rmtree(d, ignore_errors=True)

@test
def test_finding_05_keys_lock_not_touched_by_us():
    pass  # companion/keys.py belongs to another worker; see REPORT.md

def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed)
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
