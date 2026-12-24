"""`alpine on`: keeps run, web, videorun, airun, sharerun, keys and line up, each as a child process of its own, and syncs while the tablet is reachable.
A child that ends by itself comes back after 2 s, 4 s ... 60 s. When the supervisor dies in any way (also kill -9) every child ends: see watch_parent."""
import json, os, plistlib, signal, subprocess, sys, threading, time
import atomic

MIN, MAX, HEALTHY = 2, 60, 60      # s: first pause, longest pause, uptime that counts as healthy (the pause starts again at MIN): he sits in front of it and waits
ASKED = 5                          # s: a child that was up so long and then ended because it was told to (a new version of it) comes back after MIN, too
ELSEWHERE = 60                     # s between looks when the child's own lock says another one runs
GRACE = 15                         # s a child gets to end after SIGTERM, then SIGKILL
EVERY, LOOK = 600, 15              # s between syncs while the tablet is reachable; between looks for the tablet
NAMES = ("run", "web", "videorun", "airun", "sharerun", "keys", "line", "film")   # web, line and film: InkOS (ink/host/web, ink/line, ink/host/film), beside the lines of today until its apps have moved over. keys: the Mac's keyboard on the Kindle (both Command keys); until 22 Dec 2026 nothing started it
NEEDS_HIM, ASK_AGAIN = 3, 600      # keys ends with 3 when it lacks the macOS permission: said once, looked at again every 10 min
LABEL = "local.alpine.on"
FILES = ("copied:", "updated:", "sent:")


def watch_parent():
    """For a child. macOS has no 'die with the parent', so the parent holds the write end of a pipe: when it is gone (kill -9 too),
    the read end gives end-of-file and we end the way a SIGTERM would, with SIGKILL after GRACE if that does not work."""
    fd = os.environ.pop("ALPINE_PARENT_FD", None)   # taken out: a child of ours that is `alpine` too (slides) has no such pipe and would end at once
    if not fd: return
    def wait():
        try: os.read(int(fd), 1)
        except OSError: pass
        os.kill(os.getpid(), signal.SIGTERM); time.sleep(GRACE); os.kill(os.getpid(), signal.SIGKILL)
    threading.Thread(target=wait, daemon=True).start()


class RotatingOut:
    """stdout for launchd runs: one file that stays under `limit` bytes (the old half goes to PATH.old)."""
    def __init__(self, path, limit=1_000_000):
        self.path, self.limit, self.lock, self.f = path, limit, threading.Lock(), None
        self.open()
    def open(self): self.f = open(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a")
    def write(self, text):
        with self.lock:
            if os.fstat(self.f.fileno()).st_size + len(text.encode()) > self.limit: self.f.close(); os.replace(self.path, self.path + ".old"); self.open()
            self.f.write(text); self.f.flush()
    def flush(self): pass
    def isatty(self): return False


class Child:
    def __init__(self, name, argv, log, echo, pipe):
        self.name, self.argv, self.log, self.echo, self.pipe = name, argv, log, echo, pipe
        self.p, self.reader, self.began, self.up_since, self.spawns = None, None, 0, None, 0
        self.delay, self.next, self.state, self.told, self.running_elsewhere, self.asked = MIN, 0, "waiting", False, False, False

    def pump(self, p):   # a child's lines go through us: one place for the log file, and we see "already running"
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if "already running" in line: self.running_elsewhere = True
            self.echo(line)

    def spawn(self, now):
        self.spawns += 1; self.running_elsewhere = False
        try:
            self.p = p = subprocess.Popen(self.argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                                          pass_fds=(self.pipe,), env={**os.environ, "ALPINE_PARENT_FD": str(self.pipe)})
        except OSError as e:
            self.log("on: %s could not start (%s)" % (self.name, type(e).__name__)); self.later(now, False); return
        self.asked, self.began, self.up_since, self.state = self.state == "needs you", now, time.time(), "up"
        self.reader = threading.Thread(target=self.pump, args=(p,), daemon=True); self.reader.start()
        self.log("on: %s started (process %d)" % (self.name, p.pid))

    def later(self, now, elsewhere, rc=None):
        if rc == NEEDS_HIM and self.name == "keys":
            if not self.asked: self.log("on: %s needs a macOS permission; looking again every %d min" % (self.name, ASK_AGAIN // 60))
            self.next, self.state = now + ASK_AGAIN, "needs you"
        elif elsewhere:
            if not self.told: self.told = True; self.log("on: %s runs elsewhere already; looking again every %d s" % (self.name, ELSEWHERE))
            self.next, self.state = now + ELSEWHERE, "elsewhere"
        else:
            self.told, self.next, self.state = False, now + self.delay, "waiting"
            self.log("on: %s ended; again in %d s" % (self.name, self.delay)); self.delay = min(MAX, self.delay * 2)

    def poll(self, now):
        if self.p:
            rc = self.p.poll()
            if rc is None:
                if now - self.began >= HEALTHY: self.delay = MIN
                return
            self.reader.join(2); self.p.stdout.close(); self.p, self.up_since = None, None
            if now - self.began >= (ASKED if rc in (0, -signal.SIGTERM) else HEALTHY): self.delay = MIN
            self.later(now, self.running_elsewhere and rc != 0, rc)
        elif now >= self.next: self.spawn(now)

    def signal(self, sig):
        try: self.p and os.kill(self.p.pid, sig)
        except OSError: pass

    def info(self): return {"state": self.state, "up_since": self.up_since, "restarts": max(0, self.spawns - 1)}


class Syncer:
    """One sync when the tablet becomes reachable, then every EVERY s while it is; never two at once. probe() gives the ssh command or None
    (it must not wake a sleeping tablet: a sleeping one just does not answer); run(ssh) gives sync's lines."""
    def __init__(self, probe, run, log, clock=time.monotonic, wall=time.time, every=EVERY):
        self.probe, self.run, self.log, self.clock, self.wall, self.every = probe, run, log, clock, wall, every
        self.was_up, self.last, self.thread, self.result, self.next = False, None, None, None, None

    def tick(self):   # the look for the tablet can take seconds when it sleeps: in the thread, never in the supervisor's own turn
        now = self.clock()
        if self.thread and self.thread.is_alive() or self.next is not None and now < self.next: return
        self.next = now + LOOK
        self.thread = threading.Thread(target=self.look, args=(now,), daemon=True); self.thread.start()

    def look(self, now):
        ssh = self.probe()
        if not ssh: self.was_up = False; return
        due = not self.was_up or self.last is None or now - self.last >= self.every
        self.was_up = True
        if due: self.last = now; self.go(ssh)

    def go(self, ssh):
        try: lines = self.run(ssh)
        except Exception as e:   # only the kind of error: its text may hold a file name
            self.result = {"at": self.wall(), "files": 0, "error": "failed (%s)" % type(e).__name__}
        else:
            files = sum(l.startswith(FILES) for l in lines)
            bad = sum(l.startswith(("error:", "sync:", "not sent:")) for l in lines)   # counted, never quoted: they name files
            error = "another sync is already running" if "sync: another sync is already running" in lines else ("%d problem%s" % (bad, "s" * (bad != 1))) if bad else None
            self.result = {"at": self.wall(), "files": files, "error": error}
        r = self.result
        self.log("sync: %s" % (r["error"] if (r["error"] or "").startswith("failed") else "%d file%s%s" % (r["files"], "s" * (r["files"] != 1), ", " + r["error"] if r["error"] else "")))


class Supervisor:
    def __init__(self, folder, argvs, log, echo=print, probe=lambda: None, sync_run=lambda ssh: [], clock=time.monotonic, tick=1):
        self.folder, self.log, self.clock, self.tick, self.ending = folder, log, clock, tick, threading.Event()
        self.r, self.w = os.pipe()   # we keep w; the children inherit r; w goes away with us
        self.children = [Child(n, a, log, echo, self.r) for n, a in argvs.items()]
        self.syncer = Syncer(probe, sync_run, log, clock) if probe else None
        self.since, self.last_json = time.time(), None

    def step(self):
        now = self.clock()
        for c in self.children: c.poll(now)
        if self.syncer: self.syncer.tick()
        self.save()

    def save(self):
        s = {"pid": os.getpid(), "since": self.since, "children": {c.name: c.info() for c in self.children}, "sync": self.syncer and self.syncer.result}
        text = json.dumps(s, sort_keys=True)
        if text == self.last_json: return
        self.last_json, path = text, os.path.join(self.folder, "on.json")
        atomic.write(path, text)

    def run(self):
        self.log("on: started")
        while not self.ending.wait(self.tick): self.step()
        self.stop()

    def stop(self):
        if self.syncer:
            try:
                import sync
                sync.kill_running()
            except Exception: pass
        for c in self.children: c.signal(signal.SIGTERM)
        end = time.monotonic() + GRACE
        while time.monotonic() < end and any(c.p and c.p.poll() is None for c in self.children): time.sleep(.05)
        for c in self.children:
            if c.p and c.p.poll() is None:
                self.log("on: %s did not end; killed" % c.name)
                try: os.killpg(c.p.pid, signal.SIGKILL)
                except OSError: pass
            if c.p: c.p.wait(); c.reader.join(2); c.p.stdout.close()
        try: os.unlink(os.path.join(self.folder, "on.json"))
        except OSError: pass
        os.close(self.w); os.close(self.r)
        self.log("on: ended")


# ---- login: a LaunchAgent that starts `alpine on` ----
def plist_path(home): return os.path.join(home, "Library", "LaunchAgents", LABEL + ".plist")

def login(on, home, script, run_dir, launchctl=("launchctl",), uid=None, python=None, env=None):
    """on=True writes the plist and loads it; False unloads and removes it. Gives a line to show."""
    uid, path = os.getuid() if uid is None else uid, plist_path(home)
    if on:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {"Label": LABEL, "ProgramArguments": [python or sys.executable, script, "on"], "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False},
                "ThrottleInterval": 10, "WorkingDirectory": os.path.dirname(script), "StandardOutPath": os.path.join(run_dir, "on.log"),
                "StandardErrorPath": os.path.join(run_dir, "on.log"),
                "EnvironmentVariables": {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin", "ALPINE_ON_LOG": os.path.join(run_dir, "on.log"), **(env or {})}}
        os.makedirs(run_dir, 0o700, exist_ok=True)
        atomic.write(path, plistlib.dumps(data))
        got = subprocess.run([*launchctl, "bootstrap", "gui/%d" % uid, path], capture_output=True)
        return "Written %s. %s" % (path, "Loaded." if got.returncode == 0 else "Not loaded now (code %d); it starts at your next login." % got.returncode)
    got = subprocess.run([*launchctl, "bootout", "gui/%d/%s" % (uid, LABEL)], capture_output=True)
    existed = os.path.exists(path)
    if existed: os.unlink(path)
    return "%s %s" % ("Removed %s." % path if existed else "No login item was there.", "Unloaded." if got.returncode == 0 else "")
