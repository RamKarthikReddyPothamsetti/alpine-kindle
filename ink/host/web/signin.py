"""Signing in to websites. The profile (cookies and all) belongs to one Chrome at a time: to ours, which shows nothing, or to a normal window that he opens for a moment. Two locks say whose turn it is; a program that falls lets
go of them by itself."""
import fcntl, os, signal, subprocess, time
import system


def take(state, name, wait=0):
    """A lock in Web's folder, or None: somebody else has it, also after `wait` seconds."""
    os.makedirs(state, 0o700, exist_ok=True); f, end = open(os.path.join(state, name), "w"), time.monotonic() + wait
    while True:
        try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
        except OSError:
            if time.monotonic() >= end: f.close(); return None
            time.sleep(.1)


class Profile:
    """Our own turn. It ends when he wants to sign in."""
    def __init__(self, state): self.state, self.looked = state, time.monotonic(); self.mine = None if self.wanted() else take(state, "profile.lock")
    def wanted(self):
        f = take(self.state, "signin.lock")
        if f: f.close()
        return not f
    def still(self):
        if time.monotonic() < self.looked + .5: return True
        self.looked = time.monotonic(); return not self.wanted()
    def ends(self):
        if self.mine: self.mine.close(); self.mine = None


def window(state, addresses):
    wish = take(state, "signin.lock", 1)                             # (Web looks at it now and then, for a moment)
    if not wish: print("The window for signing in is already open."); return 1
    mine = take(state, "profile.lock", 20)
    if not mine: print("Web still uses this profile. Stop `web serve` and try again."); return 1
    print("A Chrome window opens. Sign in to the websites that you want on the Kindle.\nThen quit that Chrome (Cmd+Q on a Mac): closing only its window is not enough.", flush=True)
    p = subprocess.Popen([system.CHROME, "--user-data-dir=" + os.path.join(state, "profile"), "--no-first-run", "--no-default-browser-check", *system.KEYS, *(addresses or ["about:blank"])],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    signal.signal(signal.SIGINT, lambda *_: print("Quit the Chrome window first."))      # else Web would take the profile back while the window is still there
    p.wait(); print("Closed. The Kindle uses these sign-ins from now on."); return 0
