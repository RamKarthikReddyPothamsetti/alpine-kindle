"""How much of his Claude account is used: of the five hours, and of the week. In one small file, `.usage` in the folder of the talks:
  {"at": when it was so, "five": [percent, when it begins anew], "week": [...]}
Each answer says it (answer.py: the line rate_limit_event), which costs nothing. Before he has asked anything, the program `claude` is asked by itself, `/usage`: that costs nothing of his account
either, but the computer works for 25 s on it (it reads all sessions once), so only when he opens the app Claude, at most every 15 minutes, and behind everything else that runs."""
import json, os, re, subprocess, sys, time
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../line"))
import keep

USAGE, OLD, SLOW = 23, 900, 120                             # the live message (ink/line/PROTOCOL.md); seconds
WINDOWS = {"five": "five_hour", "week": "seven_day"}


def read(folder):
    try:
        with open(os.path.join(folder, ".usage"), encoding="utf-8") as f: d = json.load(f)
        return {"at": int(d["at"]), **{k: [min(100, max(0, int(d[k][0]))), int(d[k][1])] for k in WINDOWS if k in d}}
    except (OSError, ValueError, TypeError, KeyError, IndexError): return {}
def write(folder, new):
    """new: {"five": [percent, when], ...}. What it does not say stays, unless its time is over."""
    now = int(time.time()); was = {k: v for k, v in read(folder).items() if k in WINDOWS and v[1] > now}
    if new: keep.write(os.path.join(folder, ".usage"), json.dumps({**was, **new, "at": now}).encode())
def from_event(info):
    """rate_limit_info, as the program `claude` writes it: {"unifiedWindows": {"five_hour": {"utilization": 0.07, "resetsAt": 1798228800}, ...}}"""
    new, all = {}, info.get("unifiedWindows") if isinstance(info, dict) else None
    for k, name in WINDOWS.items():
        w = all.get(name) if isinstance(all, dict) else None
        try: new[k] = [round(float(w["utilization"]) * 100), int(w["resetsAt"])]
        except (TypeError, KeyError, ValueError, OverflowError): pass
    return new
def from_words(text, now=None):
    """What /usage says: "Current session: 7% used · 9m of 5h · resets Dec 26 at 1:30am (Asia/Calcutta)", and "Current week (all models): ..." """
    now, new = now or datetime.now(), {}
    for k, name in (("five", r"Current session"), ("week", r"Current week \(all models\)")):
        m = re.search(name + r": (\d+)% used(.*)", text)
        if not m: continue
        t, when = re.search(r"resets (?:([A-Z][a-z]{2}) (\d+)(?: at |, ))?(\d+)(?::(\d\d))?(am|pm)", m[2]), 0
        if t:
            hour = int(t[3]) % 12 + 12 * (t[5] == "pm")
            try: d = now.replace(hour=hour, minute=int(t[4] or 0), second=0, microsecond=0)
            except ValueError: continue
            if t[1]:
                try: d = d.replace(month=datetime.strptime(t[1], "%b").month, day=int(t[2]))
                except ValueError: continue
                if d < now - timedelta(days=30): d = d.replace(year=d.year + 1)
            elif d < now: d += timedelta(days=1)
            when = int(d.timestamp())
        new[k] = [int(m[1]), when]
    return new


class Usage:
    """For the line: what is known, and somebody who finds it out."""
    def __init__(self, folder, command=None): self.folder, self.command, self.p, self.tried, self.said = folder, command, None, -9e9, None
    def words(self):
        """`five PERCENT WHEN`, `week PERCENT WHEN`, `at WHEN`: a line each; empty when nothing is known."""
        d = read(self.folder); self.said = "".join("%s %d %d\n" % (k, *d[k]) for k in WINDOWS if k in d) + "at %d\n" % d["at"] if len(d) > 1 else ""
        return self.said.encode()
    def ask(self):
        """He has opened the app."""
        if self.command and not self.p and time.monotonic() - self.tried > OLD and time.time() - read(self.folder).get("at", 0) > OLD:
            self.tried = time.monotonic()
            try: self.p = subprocess.Popen(self.command + [self.folder], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError: pass
        return USAGE, self.words()
    def news(self):
        """What he has not been told yet, or None."""
        if self.p and self.p.poll() is not None: self.p = None
        was = self.said
        return (USAGE, new) if (new := self.words()) and was is not None and new.decode() != was else None
    def end(self):
        if self.p: self.p.terminate(); self.p.wait(); self.p = None


def main(folder):
    import answer, signal
    os.nice(19); claude = answer.program()
    if not claude: return 1
    p = subprocess.Popen([claude, "-p", "/usage", "--no-session-persistence", "--tools", "", "--strict-mcp-config", "--setting-sources", ""], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         env={k: os.environ[k] for k in ("HOME", "PATH", "USER", "LANG", "TZ") if k in os.environ}, start_new_session=True)
    end = lambda *a: (os.killpg(p.pid, signal.SIGKILL), os._exit(1))
    signal.signal(signal.SIGTERM, end)
    try: text = p.communicate(timeout=SLOW)[0].decode("utf-8", "replace")
    except subprocess.TimeoutExpired: end()
    write(folder, from_words(text)); return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1]))
