"""The other end as it really is: the line (ink/line), Web's half (ink/host/web) and a Chrome of its own without a window, on the made-up pages of host/web/test. Nothing goes to the net, nothing is heard, and his clipboard, his folder and his profile are never touched.
   WEB_HOST: another folder with the computer's half than ink/host/web; FILMS: a folder that keeps the made-up films for the next time."""
from rig import *
HOST = os.environ.get('WEB_HOST', ROOT + '/ink/host/web'); sys.path[:0] = [HOST, HOST + '/test', ROOT + '/ink/line']; WITH_FILMS = os.path.exists(HOST + '/films.py')
import door, hands, web as host
from website import Site, make
from pages import FRAME

OFFLINE = '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'      # a tap that lands on one of his favourites leads nowhere

class Real:
    """What test_web.py wants of a Half, taken from the page as the computer has it."""
    def __init__(self):
        self.port = free_port(); self.computer = c = Computer(self.port); self.dir = tempfile.mkdtemp(prefix='webhost'); self.said, self.times, self.told = [], [], []; os.makedirs(self.dir + '/site')
        make(self.dir + '/site'); [open('%s/site/%s.html' % (self.dir, n), 'w').write(FRAME % (n, style, body)) for n, (style, body) in hands.PAGES.items()]
        if WITH_FILMS:
            import players; keep = os.environ.get('FILMS'); keep and (os.makedirs(keep + '/films', exist_ok=True), os.symlink(keep + '/films', self.dir + '/site/films')); players.make(self.dir + '/site'); players.write(self.dir + '/site'); open(self.dir + '/site/film-long.html', 'w').write(FRAME % ('film-long', '', '<h2>A film</h2>' + players.player('long') + players.words()))
        self.site = Site(self.dir + '/site')
        self.inside = door.Door(c.state, c.line.say); c.line.got = lambda *m: self.inside.tell(*m); usual = c.line.event
        def event(what, ch, **more): what in ('here', 'away', 'join') and self.inside.here(what != 'away'); usual(what, ch, **more)
        c.line.event = event; self.inside.here(any(w == 'here' for w, _ in c.told)); self.clips = []; host.system.FILES, host.system.to_clipboard = self.dir + '/shared', lambda png, words: self.clips.append((png, words))
        self.notes = []; self.web = host.Web(self.dir, c.state, lambda words: words.startswith(('a page, ms', 'he waits for', 'a film:')) or self.notes.append(words), keys=(*host.ALONE, OFFLINE), **({'with_films': True} if WITH_FILMS else {})); said, send = self.web.said, self.web.send; self.bytes = 0
        def hears(name, v): self.said.append((name, *v)); self.times.append((time.time(), name, *v)); said(name, v)
        def says(type, m, *channel): self.bytes += len(m) + 5; channel or self.told.append((time.time(), type, len(m))); send(type, m, *channel)
        self.web.said, self.web.send = hears, says; self.web.talk.send = says; self.ends = False; self.thread = threading.Thread(target=self.loop, daemon=True); self.thread.start()
    def loop(self):
        while not self.ends: self.web.turn(.1)
    def js(self, what):
        """Asked in the page itself. Chrome answers only its own thread, so the loop stands still meanwhile."""
        self.ends = True; self.thread.join(15)
        try: return self.web.page.tab.chrome.call('Runtime.evaluate', {'expression': what, 'returnByValue': True}, self.web.page.tab.session)['result'].get('value')
        finally: self.ends = False; self.thread = threading.Thread(target=self.loop, daemon=True); self.thread.start()
    @property
    def paper(self): return self.web.page.paper
    @property
    def page(self): return self
    def row(self, r): return self.paper.painted.get(r, bytes(self.paper.row))
    @property
    def layers(self): return [type('Stands', (), dict(number=i + 1, kind=l.kind, x=l.x, y=l.y, w=l.w, h=l.h, rows=lambda self, l=l: l.rows))() for i, l in enumerate(self.web.page.layers)]
    def heard(self, *names): return [m for m in list(self.said) if m[0] in names] if names else [m for m in list(self.said) if m[0] not in ('here', 'at', 'want', 'got', 'touch')]
    def stop(self):
        self.ends = True; self.thread.join(15); self.web.stops(); self.web.door and self.web.leaves(); self.inside.close(); self.site.server.shutdown(); self.computer.end(); shutil.rmtree(self.dir, ignore_errors=True)
