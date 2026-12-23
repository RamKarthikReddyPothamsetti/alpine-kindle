"""One thread, one loop: descriptors, clocks, and programs that we start. Nothing in this folder ever waits anywhere else."""
import heapq, itertools, os, selectors, signal, subprocess, time


class Loop:
    def __init__(self): self.select, self.clocks, self.count, self.jobs, self.ending = selectors.DefaultSelector(), [], itertools.count(), set(), False
    def read(self, file, call): os.set_blocking(file if isinstance(file, int) else file.fileno(), False); self.select.register(file, selectors.EVENT_READ, call)
    def forget(self, file):
        try: self.select.unregister(file)
        except (KeyError, ValueError): pass
    def after(self, seconds, call):
        """call() once, after so long. cancel() what comes back, or let it be."""
        c = Clock(call); heapq.heappush(self.clocks, (time.monotonic() + seconds, next(self.count), c)); return c
    def turn(self, most=1.0):
        while self.clocks and not self.clocks[0][2].call: heapq.heappop(self.clocks)
        wait = min(most, max(0, self.clocks[0][0] - time.monotonic())) if self.clocks else most
        for key, _ in self.select.select(wait):
            if self.select.get_map() and key.fd in self.select.get_map(): key.data()
        now = time.monotonic()
        while self.clocks and self.clocks[0][0] <= now:
            c = heapq.heappop(self.clocks)[2]; call, c.call = c.call, None
            if call: call()
    def run(self):
        while not self.ending: self.turn()
        for j in list(self.jobs): j.stop()


class Clock:
    def __init__(self, call): self.call = call
    def cancel(self): self.call = None


def start(args, **more):
    """A program in a group of its own, so that all it starts ends with it."""
    return subprocess.Popen(args, stdin=more.pop("stdin", subprocess.DEVNULL), start_new_session=True, **more)
def kill(p):
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGKILL)       # nothing here has anything to save
        except OSError: pass
    p.wait()


class Job:
    """Runs a program to its end: done(code, out, err). code None: it took too long."""
    def __init__(self, loop, args, done, seconds=60):
        self.loop, self.done, self.open, self.got = loop, done, 2, [bytearray(), bytearray()]
        self.p = start(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE); self.pipes = (self.p.stdout, self.p.stderr)
        for i, f in enumerate(self.pipes): loop.read(f, lambda i=i: self.hears(i))
        self.clock = loop.after(seconds, lambda: self.ends(None)); loop.jobs.add(self)
    def hears(self, i):
        try: d = os.read(self.pipes[i].fileno(), 1 << 16)
        except BlockingIOError: return
        self.got[i] += d
        if d and len(self.got[i]) < 64 << 20: return
        self.loop.forget(self.pipes[i]); self.open -= 1
        if not self.open: self.ends(self.p.wait())
    def ends(self, code):
        done = self.done; self.stop(); done(code, bytes(self.got[0]), bytes(self.got[1]))
    def stop(self):
        if self not in self.loop.jobs: return
        self.loop.jobs.discard(self); self.clock.cancel(); kill(self.p)
        for f in self.pipes: self.loop.forget(f); f.close()
