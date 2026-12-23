"""Web in Ink together with the true computer's half (companion/) and a Chrome of its own, on made-up pages of companion/selftest.py. Takes about a minute; test.sh runs it when asked (sh test.sh joint).
   python3 test_joint.py FOLDER_WITH_THE_PROGRAMS [PICTURES]      ends with "N checks, M failed" """
from rig import *
sys.path.insert(0, ROOT + '/companion'); import selftest as st
OUT = sys.argv[2] if len(sys.argv) > 2 else None; checks = failed = 0
def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what[:500], flush=True)
class Wire:
    """Carries the bytes between the app and the service, as ssh does, and keeps what the app says."""
    def __init__(self, where):
        self.to, self.said, self.ear = where, [], socket.create_server(('127.0.0.1', 0)); self.port = self.ear.getsockname()[1]; threading.Thread(target=self.listen, daemon=True).start()
    def listen(self):
        while True:
            try: s, _ = self.ear.accept()
            except OSError: return
            u = socket.socket(socket.AF_UNIX); u.connect(self.to); threading.Thread(target=self.carry, args=(s, u, self.said), daemon=True).start(); threading.Thread(target=self.carry, args=(u, s, None), daemon=True).start()
    def carry(self, a, b, keep):
        while True:
            try: d = a.recv(65536)
            except OSError: d = b''
            if keep is not None: keep += [l for l in d.decode(errors='replace').split('\n') if l]
            try: b.sendall(d) if d else b.shutdown(socket.SHUT_WR)
            except OSError: return
            if not d: return
    def stop(self): self.ear.close()
def until(good, seconds=10):
    end = time.time() + seconds
    while not good() and time.time() < end: time.sleep(.05)
    return good()
mac = st.Mac(); wire = Wire(mac.sock); s = Web(BIN := os.path.abspath(sys.argv[1]), wire); pic = lambda n: OUT and s.picture('%s/joint-%s.png' % (OUT, n))
top = lambda: int(s.state()['top']); js = mac.js
def go(url, title):
    s.settled(); s.bar(); s.tap(440, 76); s.type(url); s.key(ENTER); good = until(lambda: js('document.title') == title); s.settled(.6, 12); s.bar(); ok(good, 'he gets to ' + url)
def right(what):
    """What he sees, put together of what came ahead, is what a new picture of the page shows."""
    s.settled(.8); a, t = s.still(), top(); s.home(); time.sleep(.3); s.open(); s.settled(.8); b = s.still(); bad = [y for y in range(H) if a[y * W:y * W + W] != b[y * W:y * W + W]]; ok(top() == t and len(bad) < 30, '%s: %d and %d, %d rows differ, from %s' % (what, t, top(), len(bad), bad[:1]))
try:
    s.settled(.8); pic('start'); go('https://long.test/', 'Long'); pic('long'); s.swipe(500, 1100, 500, 500); s.settled(); t = top(); ok(t > 450 and until(lambda: js('scrollY') * 2 == t), 'Chrome stands where he is: %s, %s' % (t, js('scrollY'))); right('after a drag')
    for i in range(3): s.swift(500, 1200, 500, 400, 70)
    s.settled(); t2 = top(); ok(t2 > t + 2500 and until(lambda: js('scrollY') * 2 == t2), 'and after flicks: %s, %s' % (t2, js('scrollY'))); right('after flicks'); pic('far')
    for i in range(3): s.swift(500, 400, 500, 1200, 70)
    s.settled(); right('back up'); go('https://sticky.test/', 'Sticky'); s.swipe(500, 1100, 500, 500); s.swift(500, 1100, 500, 500); s.settled(); right('with a bar that stays'); pic('bar')
    go('https://winlist.test/', 'Both'); s.swipe(500, 1100, 500, 700); s.settled(); ok(until(lambda: js("document.querySelector('#list').scrollTop") * 2 == top()) and js('scrollY') == 0, 'a list in the page is the paper: %s' % top()); right('the list')
    go('https://words.test/', 'Words'); x, y = st.spot(mac, '#a b'); s.swipe(x, y, x + 420, y + 5, 300, hold=.8); s.settled(); pic('words'); ok('mark text' in wire.said, 'words are chosen: %s' % wire.said[-4:]); p = s.page(); ok(sum(p[(y + k) * W:(y + k) * W + W].count(0xAA) for k in range(-15, 15)) > 3000, 'and grey')
    s.tap(500, 1300); s.settled(); x, y = st.spot(mac, '#b a'); s.hold(x, y); s.settled(); pic('link'); s.back(); s.settled()
    go('https://form.test/', 'Form'); x, y = st.spot(mac, '#t'); s.tap(x, y); s.settled(.6); s.type('hello there'); s.key(DELETE); ok(until(lambda: js("document.querySelector('#t').value") == 'hello ther'), 'typing: %r' % js("document.querySelector('#t').value")); s.settled(); pic('typing'); s.tap(1000, 200); s.settled()
    x, y = st.spot(mac, '#c'); s.tap(x, y); s.settled(.6); s.type('below'); s.settled(.6); ok(until(lambda: 'below' in js("document.querySelector('#c').textContent")), 'a field further down'); pic('typing-low'); s.back(); s.settled(); n = len(wire.said); s.back(); s.settled(.8); ok(js('document.title') == 'Words', 'back: ' + js('document.title'))
    s.dark(); s.settled(); pic('dark')
finally:
    code, err = s.end(); ok(code == 0 and 'ERROR' not in err, 'ends well: %s %s' % (code, err)); mac.stop()
print('%d checks, %d failed' % (checks, failed)); sys.stdout.flush(); os._exit(failed > 0)
