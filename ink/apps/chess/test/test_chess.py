"""test_chess.py BIN NETS OUT [name ...]: the whole app in the real Ink on a pretend screen. NETS: a folder with the nets and stockfish (chess/get.sh). Last line: "N checks, M failed"."""
import os, shutil, subprocess, sys, tempfile, threading, time
GAMES = ('chess', 'games', 'cows', 'boxes', 'barrier', 'ludo', 'tictac'); BIN, NETS, OUT = sys.argv[1:4]; W, H = 1072, 1448; ROOT = os.path.abspath(os.path.dirname(__file__) + '/../../../..'); os.makedirs(OUT, exist_ok=True); checks = failed = 0; lock = threading.Lock()
def ok(good, what):
    global checks, failed
    with lock:
        checks += 1
        if not good: failed += 1; print('FAILED:', what, flush=True)
class Sim:
    def __init__(self, game=None, nets=NETS, first='chess', play=None, **env):
        self.dir = tempfile.mkdtemp(prefix='chess'); self.file = self.dir + '/chess.game'
        if game: open(self.file, 'w').write(game + '\n')
        if play: open(self.dir + '/' + play.split()[0] + '.game', 'w').write(play + '\n')
        for a in ('start',) + GAMES: os.symlink(BIN + '/' + a, self.dir + '/' + a)
        open(self.dir + '/apps.txt', 'w').write('home new %s/start\n' % self.dir + ''.join('%s new %s/%s\n' % (a, self.dir, a) for a in GAMES))
        e = dict(os.environ, INK_CHESS=nets, INK_CHESS_FILE=self.file, INK_CHESS_DICE='7', INK_PLAY=self.dir, **dict({'INK_PLAY_DICE': '7'}, **env), INK_FONTS=ROOT + '/third_party/inkwell-1.2.0/fonts')
        self.p = subprocess.Popen([BIN + '/sim', self.dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.dir + '/err', 'a'), text=True, bufsize=1, env=e)
        self.until(lambda s: s['front'] == 'home' and not s['due'], 'Home'); time.sleep(.3); self.say('open ' + first); self.there(first)
    def there(self, name): return self.until(lambda s: s['front'] == name and s['whole'] and not s['due'], name + ' is there')
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-3000:])
        s = dict(w.split('=', 1) for w in line.split())
        for k in s:
            if k not in ('front', 'open'): s[k] = int(s[k])
        return s
    def until(self, good, what, seconds=8.0):
        end = time.time() + seconds
        while True:
            s = self.state()
            if good(s): ok(True, what); return s
            if time.time() > end: ok(False, what + ': ' + str(s)); return s
            time.sleep(.01)
    def tap(self, x, y): time.sleep(.4); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); time.sleep(.32)
    def dump(self): f = self.dir + '/d.pgm'; self.say('page ' + f); self.p.stdout.readline(); return open(f, 'rb').read()[-W * H:]
    def settled(self):
        time.sleep(.3); was = None
        for _ in range(60):
            d = self.dump()
            if d == was: return d
            was = d; time.sleep(.12)
        ok(False, 'it never rests'); return was
    def png(self, name): f = '%s/%s.pgm' % (OUT, name); open(f, 'wb').write(b'P5 %d %d 255\n' % (W, H) + self.settled())
    def at(self, q, black=False): c, r = ord(q[0]) - 97, int(q[1]) - 1; c, r = (7 - c, 7 - r) if black else (c, r); return 50 + c * 120 + 60, 336 + (7 - r) * 120 + 60
    def move(self, m, black=False): self.tap(*self.at(m[:2], black)); self.tap(*self.at(m[2:4], black))
    def game(self): return open(self.file).read().split() if os.path.exists(self.file) else []
    def moves(self): g = self.game(); return g[g.index('moves') + 1:] if g else []
    def waits(self, n, what, seconds=8):
        end = time.time() + seconds
        while time.time() < end and len(self.moves()) != n: time.sleep(.03)
        ok(len(self.moves()) == n, '%s: %s' % (what, ' '.join(self.game())))
    def end(self): self.say('end'); self.p.wait(8); err = open(self.dir + '/err').read(); ok('ERROR' not in err and 'runtime error' not in err, 'no error: ' + err[-1500:]); shutil.rmtree(self.dir, ignore_errors=True)
LEVEL = [(202, 390), (536, 390), (870, 390), (202, 514), (536, 514), (870, 514), (202, 638), (536, 638), (870, 638), (536, 762)]
SIDE = [(202, 1082), (536, 1082), (870, 1082)]; START = (536, 1280); BACK, TAKE, NEW = (90, 120), (735, 125), (950, 125)
def test_first():
    s = Sim(); s.png('new'); ok(s.game() == [], 'nothing is kept before the first game'); s.tap(*LEVEL[3]); s.tap(*START); s.waits(0, 'a game begins'); ok(s.game()[:6] == ['chess', '1', 'level', '3', 'side', '0'], 'against 1500, white'); s.png('start')
    a = s.settled(); s.tap(*s.at('e4')); ok(s.settled() == a, 'an empty square does nothing'); s.tap(*s.at('e7')); ok(s.settled() == a, "a piece of the other side does nothing")
    s.tap(*s.at('e2')); s.png('picked'); b = s.settled(); ok(b != a, 'his pawn is chosen'); s.tap(*s.at('e2')); ok(s.settled() == a, 'and let go'); s.tap(*s.at('e2')); s.tap(*s.at('e5')); ok(s.settled() == a and not s.moves(), 'it cannot go there: let go'); s.tap(*s.at('e2')); s.tap(*s.at('b1')); ok(s.settled() != b, 'another piece is chosen instead'); s.tap(*s.at('b1'))
    s.move('e2e4'); s.waits(2, 'he moves, and an answer comes'); ok(s.moves()[0] == 'e2e4', 'his move is kept'); s.png('answer'); c = s.settled()
    s.say('open home'); s.until(lambda t: t['front'] == 'home' and not t['due'], 'away'); s.say('open chess'); s.until(lambda t: t['front'] == 'chess' and not t['due'], 'and back'); ok(s.settled() == c, 'the page is as he left it')
    s.tap(*TAKE); s.waits(0, 'take back: both moves are gone'); ok(s.settled() == a, 'and the page is the first one again'); s.tap(*NEW); s.png('new-again'); s.tap(*BACK); ok(s.settled() == a, 'New, and back: the game is still there'); s.end()
def test_black():
    s = Sim(); s.tap(*LEVEL[0]); s.tap(*SIDE[1]); s.png('new-black'); s.tap(*START); s.waits(1, 'he plays black: the beginner begins'); s.png('black'); m = s.moves()[0]; ok(m[1] in '12', 'with a white piece'); s.move('e7e5', True); s.waits(3, 'and answers'); s.tap(*TAKE); s.waits(1, 'take back: only to his turn'); a = s.settled(); s.tap(*TAKE); ok(s.moves() == [m] and s.settled() == a, 'the first move cannot be taken back'); s.end()
def engine(level):
    s = Sim('chess 1 level %d side 0 moves e2e4 e7e5' % level); s.move('g1f3'); s.waits(4, 'level %d answers' % level, 12); s.move('b1c3'); s.waits(6, 'and again', 12); s.png('engine-%d' % level)
    s.move('a2a3'); s.tap(*TAKE); s.waits(6, 'taken back while it thinks'); time.sleep(3); ok(len(s.moves()) == 6, 'and it does not answer any more'); s.end()
def test_fish_a(): engine(6)
def test_fish_b(): engine(7)
def test_fish_c(): engine(8)
def test_broken():
    s = Sim('chess 1 level 8 side 0 moves', nets='/nowhere'); a = s.settled(); s.move('e2e4'); time.sleep(1); s.png('no-engine'); ok(s.moves() == ['e2e4'] and s.state()['front'] == 'chess', 'no engine: the page says so, the game stays'); s.tap(*TAKE); s.waits(0, 'take back works'); ok(s.settled() == a, 'and it says nothing of it any more'); s.end()
    s = Sim('chess 1 level 2 side 0 moves', nets='/nowhere'); s.move('e2e4'); time.sleep(1); ok(s.moves() == ['e2e4'], 'no net: the same'); s.end()
    for bad in ('nonsense', 'chess 1 level 77 side 0 moves e2e4', 'chess 1 level 9 side 0 moves e2e4 e2e4 d7d5', 'chess 1 level 9 side 0 moves e2'): s = Sim(bad); s.settled(); ok(s.state()['front'] == 'chess', 'a broken file: ' + bad); s.end()
    s = Sim('chess 1 level 9 side 0 moves e2e4 e2e4 d7d5'); s.move('d7d5'); s.waits(2, 'what could be read of it goes on'); s.end()
def test_two():
    s = Sim(); s.tap(*LEVEL[9]); s.png('new-two'); s.tap(*START); a = s.settled()
    for i, m in enumerate(('f2f3', 'e7e5', 'g2g4', 'd8h4')): s.move(m); s.waits(i + 1, m)
    s.png('mate'); b = s.settled(); s.tap(*s.at('e1')); ok(s.settled() == b, 'after the end nothing moves'); s.tap(*TAKE); s.waits(3, 'take back: one move'); s.end()
    s = Sim('chess 1 level 9 side 0 moves a2a4 b7b5 a4b5 a7a6 b5a6 c8b7 a6b7 h7h5'); a = s.settled(); s.move('b7a8'); s.png('becomes'); ok(len(s.moves()) == 8, 'first he is asked'); s.tap(536, 1400); ok(s.settled() != a and len(s.moves()) == 8, 'beside it: no'); s.move('b7a8'); s.png('becomes-2'); s.end()
def test_castle():
    s = Sim('chess 1 level 9 side 0 moves e2e4 e7e5 g1f3 g8f6 f1c4 f8c5'); s.move('e1g1'); s.waits(7, 'castling: the king goes two steps'); s.png('castle'); s.move('e8g8'); s.waits(8, 'black, too'); s.end()
    s = Sim('chess 1 level 9 side 0 moves e2e4 a7a6 e4e5 d7d5'); s.move('e5d6'); s.waits(5, 'a pawn is taken in passing'); s.png('passing'); s.end()
def test_games():
    s = Sim(first='games'); s.png('games-none'); a = s.settled(); s.tap(200, 440); s.there('chess'); s.tap(*LEVEL[9]); s.tap(*START); s.move('e2e4'); s.waits(1, 'a move'); s.tap(*BACK); s.there('games'); b = s.settled(); ok(b != a, 'Games shows the game he is in'); s.png('games')
    s.tap(800, 700); ok(s.settled() == b, 'beside it nothing happens'); s.tap(200, 640); s.there('chess'); s.tap(*BACK); s.there('games'); s.tap(*BACK); s.there('home'); s.end()
def test_looks():
    s = Sim('chess 1 level 5 side 0 moves e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6'); s.say('dark 1'); time.sleep(.6); s.png('dark'); s.tap(*NEW); s.png('dark-new'); s.end()
def everything(tests, names):
    def run(n):
        try: tests['test_' + n]()
        except Exception as e: ok(False, n + ': ' + repr(e)[:600])
    threads = [threading.Thread(target=run, args=(n,)) for n in names or [n[5:] for n in list(tests) if n.startswith('test_')]]; [t.start() for t in threads]; [t.join() for t in threads]
    print('%d checks, %d failed' % (checks, failed))
if __name__ == '__main__': everything(globals(), sys.argv[4:])
