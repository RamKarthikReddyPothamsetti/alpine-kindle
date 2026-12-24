#!/usr/bin/env python3
"""Tests of `alpine on` (keepup.py), of its parts in alpine, and of the lazy start in appwin.py. Written by the author of the code.
Only small fake children, a fake clock where time matters, a fake HOME and a fake launchctl. No Kindle, no network, no real service.   test_on.py [-v]"""
import json, os, plistlib, shlex, signal, socket, stat, subprocess, sys, tempfile, textwrap, threading, time, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import warnings; warnings.simplefilter("ignore", ResourceWarning)
import keepup

ALPINE = os.path.join(HERE, "alpine")
PY = sys.executable
SLEEP = [PY, "-c", "import time; time.sleep(60)"]
def exits(code, text=""): return [PY, "-c", "import sys; print(%r); sys.exit(%d)" % (text, code)]
def watching(): return [PY, "-c", "import sys, time; sys.path.insert(0, %r); import keepup; keepup.watch_parent(); print('pid', __import__('os').getpid(), flush=True); time.sleep(60)" % HERE]
def gone(pid, wait=8):
    end = time.time() + wait
    while time.time() < end:
        try: os.kill(pid, 0)
        except OSError: return True
        time.sleep(.05)
    return False
def alive(pid): return not gone(pid, 0)
def until(fn, wait=8):
    end = time.time() + wait
    while time.time() < end:
        if fn(): return True
        time.sleep(.05)
    return False


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class Lines:
    def __init__(self): self.l = []
    def __call__(self, t): self.l.append(t)
    def has(self, text): return [l for l in self.l if text in l]


class Backoff(unittest.TestCase):
    def child(self, argv):
        self.log, self.out = Lines(), Lines(); self.r, self.w = os.pipe()
        self.c = keepup.Child("x", argv, self.log, self.out, self.r)
    def tearDown(self):
        c = getattr(self, "c", None)
        if c and c.p:
            c.p.kill(); c.p.wait()
    def cycle(self, clock):   # let the process end and see it
        self.c.p.wait(); self.c.poll(clock.t)

    def test_pauses_grow_to_60(self):
        clock = Clock(); self.child(exits(3)); waits = []
        for _ in range(9):
            self.c.poll(clock.t); self.cycle(clock)
            waits.append(round(self.c.next - clock.t)); clock.t = self.c.next
        self.assertEqual(waits, [2, 4, 8, 16, 32, 60, 60, 60, 60])

    def test_no_start_before_the_pause_is_over(self):
        clock = Clock(); self.child(exits(3)); self.c.poll(clock.t); self.cycle(clock)
        clock.t += 1; self.c.poll(clock.t); self.assertIsNone(self.c.p)
        clock.t += 1; self.c.poll(clock.t); self.assertIsNotNone(self.c.p)
        self.assertEqual(self.c.info()["restarts"], 1)

    def test_back_to_2_after_a_minute_of_health(self):
        clock = Clock(); self.child(SLEEP)
        self.c.delay = 32; self.c.poll(clock.t)
        clock.t += keepup.HEALTHY - 1; self.c.poll(clock.t); self.assertEqual(self.c.delay, 32)
        clock.t += 2; self.c.poll(clock.t); self.assertEqual(self.c.delay, 2)
        self.c.p.kill(); self.cycle(clock); self.assertEqual(round(self.c.next - clock.t), 2)

    def test_told_to_end_it_comes_back_at_once(self):
        for up, pause in ((keepup.ASKED + 1, 2), (1, 32)):
            clock = Clock(); self.child(SLEEP); self.c.delay = 32; self.c.poll(clock.t); clock.t += up; self.c.p.terminate(); self.cycle(clock); self.assertEqual(round(self.c.next - clock.t), pause)

    def test_elsewhere_is_said_once_and_looked_at_every_60_s(self):
        clock = Clock(); self.child(exits(1, "alpine run is already running."))
        for _ in range(4):
            self.c.poll(clock.t); self.cycle(clock)
            self.assertEqual(round(self.c.next - clock.t), 60); self.assertEqual(self.c.state, "elsewhere"); clock.t = self.c.next
        self.assertEqual(len(self.log.has("elsewhere")), 1)
        self.assertEqual(len(self.log.has("again in")), 0)

    def test_keys_without_the_permission_is_said_once_and_asked_again_every_10_minutes(self):
        clock = Clock(); self.child(exits(3)); self.c.name = "keys"
        for _ in range(4):
            self.c.poll(clock.t); self.cycle(clock)
            self.assertEqual(round(self.c.next - clock.t), 600); self.assertEqual(self.c.state, "needs you"); clock.t = self.c.next
        self.assertEqual(len(self.log.has("macOS permission")), 1)

    def test_every_part_is_a_command_of_alpine(self):
        text = open(ALPINE).read()
        for n in keepup.NAMES: self.assertTrue('args == ["%s"]' % n in text or 'args[:1] == ["%s"]' % n in text, n)

    def test_output_of_a_child_is_passed_on(self):
        clock = Clock(); self.child(exits(0, "hello from child")); self.c.poll(clock.t); self.cycle(clock)
        self.assertIn("hello from child", self.out.l)


class Supervised(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(prefix="on-", dir=os.path.join(HERE, ".tmp") if os.path.isdir(os.path.join(HERE, ".tmp")) else None); self.log = Lines()
    def tearDown(self):
        import shutil; shutil.rmtree(self.d, ignore_errors=True)
    def sup(self, argvs, **kw):
        s = keepup.Supervisor(self.d, argvs, self.log, Lines(), probe=kw.pop("probe", None), tick=.05, **kw)
        self.t = threading.Thread(target=s.run); self.t.start(); self.s = s; return s

    def test_one_crash_does_not_touch_the_others(self):
        s = self.sup({"good": SLEEP, "bad": exits(1), "other": SLEEP})
        good, other = s.children[0], s.children[2]
        self.assertTrue(until(lambda: good.p and other.p and s.children[1].spawns >= 2, 10))   # bad came back at least once (2 s)
        self.assertEqual((good.spawns, other.spawns), (1, 1))
        pids = (good.p.pid, other.p.pid)
        s.ending.set(); self.t.join(20)
        self.assertTrue(all(gone(p) for p in pids))
        self.assertFalse(os.path.exists(os.path.join(self.d, "on.json")))

    def test_stop_ends_all_and_kills_one_that_ignores_term(self):
        stubborn = [PY, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('up', flush=True); time.sleep(60)"]
        old, keepup.GRACE = keepup.GRACE, 1
        try:
            s = self.sup({"a": SLEEP, "b": stubborn}); time.sleep(.6)
            pids = [c.p.pid for c in s.children]; s.ending.set(); self.t.join(20)
        finally: keepup.GRACE = old
        self.assertTrue(all(gone(p) for p in pids)); self.assertTrue(self.log.has("b did not end; killed"))

    def test_status_file(self):
        s = self.sup({"a": SLEEP})
        self.assertTrue(until(lambda: os.path.exists(os.path.join(self.d, "on.json"))))
        info = json.load(open(os.path.join(self.d, "on.json")))
        self.assertEqual(info["children"]["a"]["restarts"], 0); self.assertEqual(info["children"]["a"]["state"], "up")
        s.ending.set(); self.t.join(20)

    def test_kill_9_of_the_supervisor_leaves_no_child(self):
        script = textwrap.dedent("""
            import sys, time, threading; sys.path.insert(0, %r); import keepup
            s = keepup.Supervisor(%r, {"a": %r, "b": %r}, print, print, probe=None, tick=.05)
            threading.Thread(target=s.run, daemon=True).start(); time.sleep(.8)
            print("pids", *[c.p.pid for c in s.children], flush=True); time.sleep(60)""") % (HERE, self.d, watching(), watching())
        p = subprocess.Popen([PY, "-c", script], stdout=subprocess.PIPE, text=True, start_new_session=True)
        try:
            pids = []
            for line in p.stdout:
                if line.startswith("pids"): pids = [int(v) for v in line.split()[1:]]; break
            self.assertEqual(len(pids), 2); self.assertTrue(all(alive(x) for x in pids))
            p.kill(); p.wait()
            self.assertTrue(all(gone(x, 10) for x in pids), "a child outlived the supervisor")
        finally:
            for x in pids:
                try: os.kill(x, signal.SIGKILL)
                except OSError: pass


class Syncing(unittest.TestCase):
    def make(self, run=None):
        self.clock, self.log, self.ssh, self.calls, self.gate = Clock(), Lines(), ["ssh", "x"], [], threading.Event()
        self.gate.set()
        def fake(ssh): self.calls.append(ssh); self.gate.wait(5); return (run or (lambda: ["copied: a", "updated: b", "sent: c -> d"]))()
        self.s = keepup.Syncer(lambda: self.ssh, fake, self.log, self.clock, lambda: 5.0)
    def tick(self, wait=True):
        self.s.tick()
        if wait and self.s.thread: self.s.thread.join(5)

    def test_runs_when_reachable_then_every_10_minutes(self):
        self.make(); self.tick(); self.assertEqual(len(self.calls), 1)
        self.clock.t += 599; self.tick(); self.assertEqual(len(self.calls), 1)
        self.clock.t += 16; self.tick(); self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.s.result, {"at": 5.0, "files": 3, "error": None}); self.assertIn("sync: 3 files", self.log.l)

    def test_never_while_unreachable_and_at_once_when_it_returns(self):
        self.make(); self.ssh = None
        for _ in range(5): self.clock.t += 700; self.tick()
        self.assertEqual(self.calls, [])
        self.ssh = ["ssh", "x"]; self.clock.t += 16; self.tick(); self.assertEqual(len(self.calls), 1)
        self.ssh = None; self.clock.t += 16; self.tick(); self.ssh = ["ssh", "x"]; self.clock.t += 16; self.tick()
        self.assertEqual(len(self.calls), 2)   # it went away and came back: a new one before the 10 minutes are over

    def test_a_slow_look_never_holds_up_the_supervisor(self):
        looks, go = [], threading.Event()
        s = keepup.Syncer(lambda: (looks.append(1), go.wait(5)) and None, lambda ssh: [], self.log if hasattr(self, "log") else print, lambda: 100.0)
        t = time.time()
        for _ in range(50): s.tick()
        self.assertLess(time.time() - t, .5); self.assertEqual(len(looks), 1); go.set(); s.thread.join(5)
        for _ in range(50): s.tick()
        self.assertEqual(len(looks), 1)   # and not again before LOOK seconds are over

    def test_a_child_of_a_child_is_left_alone(self):
        """The browser service starts `alpine slides` without our pipe: it must not take the missing pipe for our end."""
        r, w = os.pipe()
        code = "import os, subprocess, sys; sys.path.insert(0, %r); import keepup; keepup.watch_parent(); sys.exit(subprocess.run([sys.executable, '-c', 'import sys, time; sys.path.insert(0, %%r); import keepup; keepup.watch_parent(); time.sleep(.5); print(7)' %% %r]).returncode)" % (HERE, HERE)
        got = subprocess.run([sys.executable, "-c", code], pass_fds=(r,), env={**os.environ, "ALPINE_PARENT_FD": str(r)}, capture_output=True, text=True)
        os.close(r); os.close(w); self.assertEqual((got.returncode, got.stdout.strip()), (0, "7"))

    def test_never_two_at_once(self):
        self.make(); self.gate.clear(); self.tick(wait=False); time.sleep(.2)
        for _ in range(3): self.clock.t += 700; self.tick(wait=False)
        self.assertEqual(len(self.calls), 1); self.gate.set(); self.s.thread.join(5)

    def test_error_logs_only_the_kind(self):
        def boom(): raise OSError("secret/thesis.pdf broke")
        self.make(boom); self.tick()
        self.assertEqual(self.s.result["error"], "failed (OSError)")
        self.assertEqual(self.log.l, ["sync: failed (OSError)"])

    def test_problem_lines_are_counted_not_quoted(self):
        self.make(lambda: ["copied: a", "error: secret.pdf: no space", "not sent: x.pdf (full)"]); self.tick()
        self.assertEqual(self.s.result, {"at": 5.0, "files": 1, "error": "2 problems"})
        self.assertTrue(all("secret" not in l and "x.pdf" not in l for l in self.log.l))

    def test_another_sync_running(self):
        self.make(lambda: ["sync: another sync is already running"]); self.tick()
        self.assertEqual(self.s.result["error"], "another sync is already running")


class Commands(unittest.TestCase):
    """The real `alpine` with fake children, in a throw-away folder."""
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="on-cmd-", dir=os.path.join(HERE, ".tmp") if os.path.isdir(os.path.join(HERE, ".tmp")) else None)
        self.env = {**os.environ, "ALPINE_DIR": self.d, "ALPINE_ON_SYNC": "0", "HOME": self.d, "ALPINE_ON_CHILDREN": json.dumps({"run": watching(), "airun": watching()})}
        self.procs = []
    def tearDown(self):
        import shutil
        for p in self.procs:
            if p.poll() is None: p.kill(); p.wait()
        subprocess.run([PY, ALPINE, "off"], env=self.env, capture_output=True); shutil.rmtree(self.d, ignore_errors=True)
    def alpine(self, *a, **kw): return subprocess.run([PY, ALPINE, *a], env=self.env, capture_output=True, text=True, timeout=60, **kw)

    def test_on_status_second_on_off(self):
        p = subprocess.Popen([PY, ALPINE, "on"], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); self.procs.append(p); threading.Thread(target=p.wait, daemon=True).start()   # reaped like a shell would
        self.assertTrue(until(lambda: "airun" in self.alpine("status").stdout and "up since" in self.alpine("status").stdout, 15))
        out = self.alpine("status").stdout
        self.assertIn("alpine is not running", out)   # the old part is unchanged: no `alpine run` here
        self.assertIn("alpine on: running (process %d" % p.pid, out); self.assertIn("restarts 0", out); self.assertIn("sync      none yet", out)
        second = self.alpine("on"); self.assertEqual(second.returncode, 0); self.assertIn("already running", second.stderr)
        off = self.alpine("off"); self.assertEqual(off.returncode, 0, off.stdout)
        self.assertEqual(p.wait(20), 0)
        self.assertIn("alpine on: not running", self.alpine("status").stdout)

    def test_off_refuses_a_pid_that_is_not_alpine_on(self):
        lock = os.path.join(self.d, "run", "on.lock"); os.makedirs(os.path.dirname(lock), exist_ok=True)
        holder = subprocess.Popen([PY, "-c", "import fcntl, os, sys, time; f = open(%r, 'a+'); fcntl.flock(f, fcntl.LOCK_EX); f.truncate(0); f.write(str(os.getpid())); f.flush(); print('x', flush=True); time.sleep(30)" % lock],
                                  stdout=subprocess.PIPE, text=True); self.procs.append(holder); holder.stdout.readline()
        out = self.alpine("off"); self.assertEqual(out.returncode, 1); self.assertIn("not running", out.stdout); self.assertIsNone(holder.poll())

    def test_off_without_on(self):
        out = self.alpine("off"); self.assertEqual((out.returncode, out.stdout.strip()), (1, "alpine on is not running."))

    def test_log_stays_under_1mb(self):
        path = os.path.join(self.d, "on.log"); w = keepup.RotatingOut(path, limit=5000)
        for i in range(400): w.write("line %d\n" % i + "x" * 40 + "\n")
        self.assertLess(os.path.getsize(path), 5000); self.assertTrue(os.path.exists(path + ".old"))

    def test_login_with_fake_home_and_fake_launchctl_and_spaces(self):
        home = os.path.join(self.d, "fake home"); run = os.path.join(self.d, "a folder", "run"); script = os.path.join(self.d, "a folder", "alpine")
        os.makedirs(home); rec = os.path.join(self.d, "calls.txt"); fake = os.path.join(self.d, "fake launchctl")
        open(fake, "w").write("#!/bin/sh\nfor a in \"$@\"; do printf '[%%s]' \"$a\"; done >> %s; echo >> %s\nexit 0\n" % (rec.replace(" ", "\\ "), rec.replace(" ", "\\ ")))
        os.chmod(fake, 0o755)
        msg = keepup.login(True, home, script, run, (fake,), uid=501)
        path = keepup.plist_path(home); self.assertTrue(msg.startswith("Written") and "Loaded." in msg, msg)
        plist = plistlib.load(open(path, "rb"))
        self.assertEqual(plist["ProgramArguments"][1:], [script, "on"]); self.assertEqual(plist["KeepAlive"], {"SuccessfulExit": False}); self.assertTrue(plist["RunAtLoad"])
        self.assertEqual(plist["StandardOutPath"], os.path.join(run, "on.log")); self.assertEqual(plist["EnvironmentVariables"]["ALPINE_ON_LOG"], os.path.join(run, "on.log"))
        self.assertEqual(subprocess.run(["plutil", "-lint", path], capture_output=True, text=True).returncode, 0) if os.path.exists("/usr/bin/plutil") else None
        self.assertIn("[bootstrap][gui/501][%s]" % path, open(rec).read())
        keepup.login(False, home, script, run, (fake,), uid=501)
        self.assertFalse(os.path.exists(path)); self.assertIn("[bootout][gui/501/%s]" % keepup.LABEL, open(rec).read())
        self.assertIn("No login item", keepup.login(False, home, script, run, (fake,), uid=501))

    def test_login_command_uses_only_the_fake_home(self):
        fake = os.path.join(self.d, "lc"); open(fake, "w").write("#!/bin/sh\nexit 1\n"); os.chmod(fake, 0o755)
        self.env["ALPINE_LAUNCHCTL"] = shlex.quote(fake)   # the folder may have a space
        out = self.alpine("login", "on"); self.assertEqual(out.returncode, 0, out.stderr); self.assertIn("Not loaded now", out.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.d, "Library", "LaunchAgents", keepup.LABEL + ".plist")))
        self.assertIn("Removed", self.alpine("login", "off").stdout)
        self.assertNotEqual(self.alpine("login", "maybe").returncode, 0)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[1:]], verbosity=1, warnings="ignore")
