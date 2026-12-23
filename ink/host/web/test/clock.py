"""Where the time of Web's loop goes: it waits for Chrome, it computes, or this computer is busy with something else. For the tests only."""
import select, time
import chrome, talk

class Clock:
    """moments: {"painted" Chrome has told that the page shows something, "rows" the first of its rows have left: (when, waited until then, computed until then)}."""
    def __init__(self):
        self.waited, self.moments = 0, {}; hears, send = chrome.Tab.hears, talk.Talk.rows
        def tab_hears(tab, method, p):
            painted = tab.painted; hears(tab, method, p)
            if tab.painted and not painted: self.moments.pop("rows", None); self.now("painted")
        def rows(said, *what):
            send(said, *what)
            if "rows" not in self.moments: self.now("rows")
        chrome.Tab.hears, talk.Talk.rows, chrome.select = tab_hears, rows, self
    def select(self, *a):
        t = time.monotonic()
        try: return select.select(*a)
        finally: self.waited += time.monotonic() - t
    def now(self, name): self.moments[name] = (time.time(), self.waited, time.thread_time())
    def parts(self):
        """From painted to the first rows, in ms: waiting for Chrome, computing, taken by others on this computer."""
        all, waited, computed = ((y - x) * 1e3 for x, y in zip(self.moments["painted"], self.moments["rows"])); return waited, computed, max(0, all - waited - computed)
