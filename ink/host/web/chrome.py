"""One Chrome without a window, spoken to through two pipes. No threads: turn() takes in what has come, call() waits for one answer and keeps the rest for later."""
import json, os, select, signal, subprocess, sys, time

if sys.platform == "darwin": PLACES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"]
else: PLACES = ["/usr/bin/" + n for n in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")]
FLAGS = ("--headless=new --remote-debugging-pipe --no-first-run --no-default-browser-check --hide-scrollbars --disable-smooth-scrolling --mute-audio "
         "--disable-background-networking --disable-component-update --disable-sync --password-store=basic --use-mock-keychain").split()


class Gone(Exception): "Chrome has ended, or takes and says nothing any more."
class No(Exception): "Chrome answered: this cannot be done now."


class Chrome:
    def __init__(self, profile, width, height, scale, program=None, flags=()):
        program = program or next((p for p in PLACES if os.path.exists(p)), None)
        if not program: raise Gone("there is no Chrome on this computer")
        ours_r, theirs_w = os.pipe(); theirs_r, ours_w = os.pipe()
        # Chrome wants its pipes as numbers 3 and 4; sh puts them there and closes the others
        self.process = subprocess.Popen(["/bin/sh", "-c", 'exec 8<&"$1" 9>&"$2"; exec 3<&8 4>&9 8<&- 9>&-; shift 2; exec "$@"', "sh", str(theirs_r), str(theirs_w), program, *FLAGS,
            "--user-data-dir=" + profile, "--force-device-scale-factor=%g" % scale, "--window-size=%d,%d" % (width, height), *flags, "about:blank"],
            pass_fds=(theirs_r, theirs_w), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        os.close(theirs_r); os.close(theirs_w); os.set_blocking(ours_w, False)
        self.read_end, self.write_end, self.rest, self.number, self.answers, self.waiting, self.news = ours_r, ours_w, [], 0, {}, {}, []

    def fileno(self): return self.read_end      # for select()

    def turn(self, wait=0):
        """Takes in what Chrome has said, for at most `wait` seconds until there is something. The news (events) gathers in self.news."""
        if not select.select([self.read_end], [], [], max(0, wait))[0]: return False
        data = os.read(self.read_end, 1 << 20)
        if not data: raise Gone("Chrome has ended")
        *whole, last = data.split(b"\0")
        if whole: whole[0] = b"".join(self.rest) + whole[0]; self.rest = [last]
        else: self.rest.append(last)
        for m in map(json.loads, whole):
            if "id" not in m: self.news.append(m)
            elif m["id"] in self.waiting:
                then = self.waiting.pop(m["id"])
                if then: then(m)
                else: self.answers[m["id"]] = m
        return True

    def send(self, method, params=None, page=None, then=None):
        """Says it and does not wait. then(answer) is called from turn(); an answer nobody asked for is thrown away."""
        self.number += 1
        m = {"id": self.number, "method": method, "params": params or {}}
        if page: m["sessionId"] = page
        if then: self.waiting[self.number] = then
        data, end = memoryview(json.dumps(m).encode() + b"\0"), time.monotonic() + 10
        while data:
            if not select.select([], [self.write_end], [], max(0, end - time.monotonic()))[1]: raise Gone("Chrome takes nothing more")
            try: data = data[os.write(self.write_end, data):]
            except OSError: raise Gone("Chrome has ended")
        return self.number

    def call(self, method, params=None, page=None, limit=10):
        n = self.send(method, params, page); self.waiting[n] = None; end = time.monotonic() + limit
        while n not in self.answers:
            left = end - time.monotonic()
            if left <= 0: self.waiting.pop(n, None); raise Gone("no answer to %s in %d s" % (method, limit))
            self.turn(left)
        m = self.answers.pop(n)
        if "error" in m: raise No("%s: %s" % (method, m["error"].get("message")))
        return m["result"]

    def end(self):
        try: self.call("Browser.close", limit=3); self.process.wait(5)
        except (Gone, No, subprocess.TimeoutExpired): pass
        try: os.killpg(self.process.pid, signal.SIGKILL)       # its helpers live in the same group
        except (ProcessLookupError, PermissionError): pass
        self.process.wait()
        for fd in (self.read_end, self.write_end): os.close(fd)
