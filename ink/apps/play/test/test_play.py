"""test_play.py BIN OUT [name ...]: Cows and Buffalos, Dots and Boxes, Barrier and Ludo in the real Ink on a pretend screen (that of test_chess.py). What the rules allow is tested by play_test.c.
   Last line: "N checks, M failed"."""
import os, sys, time
BIN, OUT = sys.argv[1:3]; NAMES = sys.argv[3:]; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../../chess/test'); sys.argv = ['x', BIN, '/nowhere', OUT]
import test_chess as base; from test_chess import Sim, ok
BACK, TAKE, NEW, GIVE_UP = (90, 120), (826, 125), (950, 125), (920, 280)
class Play(Sim):
    def __init__(self, name, play=None, **env): self.name = name; super().__init__(first=name, play=play, **env)
    def kept(self): f = self.dir + '/%s.game' % self.name; return open(f).read().split() if os.path.exists(f) else []
    def did(self): k = self.kept(); return [int(m) for m in k[k.index('moves') + 1:]] if k else []
    def opts(self): return [int(m) for m in self.kept()[3:6]]
    def does(self, good, what, seconds=12):
        end = time.time() + seconds
        while time.time() < end and not good(self.did()): time.sleep(.03)
        d = self.did(); ok(good(d), '%s: %s' % (what, ' '.join(self.kept()[:60]))); return d
def option(g, i, before=()): # the button i of a group; before: how many options the groups above it have
    y = 340 + sum((n + 2) // 3 * 124 + 96 for n in before); return 202 + i % 3 * 334, y + i // 3 * 124 + 50
def start(*groups): last = option(0, groups[-1] - 1, groups[:-1])[1] + 50; return 536, last + 130 + 60
def key(d): return 56 + (d + 9) % 10 * 97 + 44, 1366
DELETE, GUESS = (660, 1238), (900, 1238)
def fair(v, n): s = str(v).zfill(n); return len(s) == n and len(set(s)) == n
def test_cows():
    s = Play('cows'); s.png('cows-new'); ok(s.kept() == [], 'nothing is kept before the first game'); s.tap(*start(3, 3)); d = s.does(lambda d: len(d) == 1, 'the Kindle has thought of a number', 2); secret = d[0] - 1000000; ok(fair(secret, 4), 'four different digits'); s.png('cows-first')
    a = s.settled(); s.tap(*key(1)); s.tap(*key(2)); s.tap(*key(2)); s.tap(*GUESS); ok(len(s.did()) == 1, 'two digits are no guess'); s.tap(*key(3)); s.tap(*key(4)); s.png('cows-typed'); s.tap(*key(5)); s.tap(*DELETE); s.tap(*key(5)); s.tap(*GUESS); ok(s.did()[1:] == [1235], 'the guess is what he typed: %s' % s.did())
    for v in (5678, 9012, 3456): [s.tap(*key(int(c))) for c in '%04d' % v]; s.tap(*GUESS)
    s.png('cows-four'); [s.tap(*key(int(c))) for c in '%04d' % secret]; s.tap(*GUESS); s.png('cows-found'); b = s.settled(); s.tap(*key(1)); ok(s.settled() == b and len(s.did()) == 6, 'found: the game is over')
    s.say('open home'); s.there('home'); s.say('open cows'); s.there('cows'); ok(s.settled() == b, 'the page is as he left it'); s.end()
def test_cows_both():
    s = Play('cows', 'cows 1 options 1 1 1 moves 1004567 1001234'); s.png('cows-both'); [s.tap(*key(c)) for c in (9, 8, 7, 6)]; s.tap(*GUESS); s.does(lambda d: len(d) == 4, 'the Kindle guesses after him'); s.png('cows-both-1'); ok(fair(s.did()[3], 4), 'four different digits')
    s.tap(*GIVE_UP); ok(s.did()[4:] == [-1], 'he gives up'); s.png('cows-given-up'); s.end()
    s = Play('cows', 'cows 1 options 1 2 2 moves 1004567 1012345 13579 98765 24680 12340 13524 12354 90123 12345'); s.png('cows-lost'); s.end()
    s = Play('cows', 'cows 1 options 0 1 1 moves 1004567 ' + ' '.join(v for v in ('1234', '5678', '9012', '3456', '7890', '1357', '2468', '3579', '4680', '5791', '6802', '7913', '8024'))); s.png('cows-many'); s.end()
def test_cows_people():
    s = Play('cows', 'cows 1 options 2 1 0 moves'); s.png('cows-secret'); [s.tap(*key(c)) for c in (1, 2, 3)]; s.tap(*GUESS); ok(s.did() == [1000123], 'the first secret'); s.png('cows-secret-2'); [s.tap(*key(c)) for c in (0, 5, 6)]; s.tap(*GUESS); ok(s.did()[1:] == [1000056], 'the second one, with a nought'); [s.tap(*key(c)) for c in (0, 5, 6)]; s.tap(*GUESS); s.png('cows-people'); s.end()
def line(x, y, n=6): st = 920 // n; x0 = (1072 - st * n) // 2; return lambda up, r, c: (x0 + c * st + (0 if up else st // 2), 400 + r * st + (st // 2 if up else 0))
def test_boxes():
    s = Play('boxes'); s.png('boxes-new'); s.tap(*start(6, 3)); at = line(0, 0); s.png('boxes-first'); a = s.settled(); s.tap(*at(0, 2, 3)); d = s.does(lambda d: len(d) == 2, 'he draws a line, and the Kindle, too'); ok(d[0] == 15, 'the line under his finger: %s' % d); s.png('boxes-1'); s.tap(*at(0, 2, 3)); time.sleep(.6); ok(len(s.did()) == 2, 'a line is drawn once')
    s.tap(*TAKE); ok(s.did() == [], 'taken back') ; ok(s.settled() == a, 'as before'); s.end()
    s = Play('boxes', 'boxes 1 options 3 0 0 moves 0 20 21 4 1 22'); s.png('boxes-people'); s.tap(*line(0, 0, 4)(0, 1, 1)); d = s.did(); ok(d[-1] == 5, 'a box is closed'); s.png('boxes-closed'); s.end()
def test_boxes_hard():
    s = Play('boxes', 'boxes 1 options 2 2 0 moves'); at = line(0, 0, 8); t = time.time()
    for k in range(6): n = len(s.did()); s.tap(*at(k % 2, k + 1, (k * 3) % 7)); s.does(lambda d: len(d) >= n + 2, 'an answer')
    s.png('boxes-hard'); s.end()
def cell(r, c): return 69 + c * 106 + 44, 372 + r * 106 + 44
def test_barrier():
    s = Play('barrier'); s.png('barrier-new'); s.tap(*start(4)); s.png('barrier-first'); a = s.settled(); s.tap(*cell(7, 4)); d = s.does(lambda d: len(d) == 2, 'he steps, and the Kindle answers'); ok(d[0] == 67, 'one square up: %s' % d); s.tap(*cell(3, 0)); time.sleep(.5); ok(len(s.did()) == 2, 'one tap shows a wall and does not put it up')
    x, y = 69 + 2 * 106 - 9, 372 + 5 * 106 - 9; s.tap(x, y); s.png('barrier-ghost'); ok(len(s.did()) == 2, 'nor here'); s.tap(x, y); d = s.does(lambda d: len(d) == 4, 'the second tap puts it up'); ok(d[2] >= 100, 'a wall: %s' % d); s.png('barrier-wall')
    s.tap(*TAKE); s.tap(*TAKE); ok(s.did() == [] and s.settled() == a, 'taken back twice'); s.end()
    s = Play('barrier', 'barrier 1 options 3 0 0 moves 67 13 58 22 49 31 40 104 206 133 146'); s.png('barrier-people'); s.end()
def test_barrier_hard(): s = Play('barrier', 'barrier 1 options 2 0 0 moves 67 13'); s.tap(*cell(6, 4)); s.does(lambda d: len(d) == 4, 'an answer'); s.png('barrier-hard'); s.end()
def test_ludo():
    s = Play('ludo'); s.png('ludo-new'); s.tap(*start(6)); s.png('ludo-first'); die = (41 + int(66 * 3), 336 + int(66 * 12)); s.tap(*die); s.does(lambda d: len(d) > 1 and 100 < d[0] < 107, 'he rolls'); n = 0
    for _ in range(14):
        s.tap(*die); n = max(n, len(s.did()))
    ok(n > 12, 'the game goes on: %s' % n); s.png('ludo-later'); s.end()
    s = Play('ludo', 'ludo 1 options 2 0 0 moves 106 0 105 0 106 0 103 0 106 0 102 0 106 1 104 1 105 0 106 1 101 0 104 0 103 0'); s.png('ludo-four'); s.end()
SENT = 'ludo 1 options 3 0 0 moves 106 0 105 0 106 0 103 0 106 0 105 0 101 0 106 0 104 0 101 0 105'      # the only way: it is gone by itself, and throws a piece out
def films(s, seconds):
    end, got = time.time() + seconds, []
    while time.time() < end:
        d = s.dump()
        if not got or got[-1] != d: got.append(d)
        time.sleep(.02)
    return got
def test_ludo_moves():
    s = Play('ludo', SENT); got = films(s, 5.5); ok(len(got) > 18, 'it walks, throws the other one out, and that one runs home: %d pictures' % len(got)); end = s.settled(); ok(s.did()[-1] == 0, 'the piece has moved'); kept = ' '.join(s.kept()); s.end()
    s = Play('ludo', kept); ok(s.settled() == end, 'what stays when all has moved is the page as it is when it is opened'); s.end()
    s = Play('ludo', SENT); time.sleep(.9); s.tap(536, 1300); ok(s.settled() == end, 'a tap in the middle of a movement ends it, and does nothing else'); ok(' '.join(s.kept()) == kept, 'nothing was played'); s.end()
    s = Play('ludo', SENT); s.say('saver 2'); got = films(s, 2.5); ok(len(got) < 5, 'in ultra it only stands there: %d pictures' % len(got)); ok(s.settled() == end, 'the same page'); s.end()
    s = Play('ludo', 'ludo 1 options 3 0 0 moves 106 0 105 0 106 0 103 0 106'); time.sleep(1.6); s.png('ludo-choice'); d = s.settled(); n = len(s.did())
    for c, r in ((4.25, 9.7), (.75, 13.2), (4.25, 13.2)): x, y = int(41 + c * 66) + 6, int(336 + r * 66) + 6; dark = sum(v < 128 for l in range(56) for v in d[(y + l) * 1072 + x:(y + l) * 1072 + x + 56]); ok(dark > 250, 'a piece that may go is still seen in its frame: %d dark dots' % dark)
    s.tap(int(41 + 4.75 * 66), int(336 + 13.7 * 66)); ok(s.did()[n:] == [3], 'a tap on it moves it'); s.png('ludo-chosen'); s.end()
    s = Play('ludo', 'ludo 1 options 3 0 0 moves 106 0 106 1 105 0 106 0 103 0 105 1 101 0 106'); time.sleep(1.6); s.png('ludo-tower'); s.end()
def test_games(): s = Play('games'); s.png('games'); s.tap(536, 440); s.there('cows'); s.tap(*start(3, 3)); s.tap(*BACK); s.there('games'); s.end()
def square(i): return 86 + i % 3 * 300 + 143, 350 + i // 3 * 300 + 143
def test_tictac():
    s = Play('tictac'); s.png('tictac-new'); s.tap(*start(4, 2)); a = s.settled(); s.tap(*square(4)); d = s.does(lambda d: len(d) == 2, 'he puts an X, and the Kindle its O'); ok(d[0] == 4, 'in the middle'); s.tap(*square(4)); ok(s.did() == d, 'a square that is taken takes nothing')
    s.png('tictac-two'); s.tap(*TAKE); ok(s.did() == [] and s.settled() == a, 'taken back'); s.end()
    s = Play('tictac', 'tictac 1 options 1 0 0 moves 0 3 1 4'); s.tap(*square(2)); time.sleep(1.2); s.png('tictac-won'); b = s.settled(); s.tap(*square(8)); ok(len(s.did()) == 5 and s.settled() == b, 'the game is over'); kept = ' '.join(s.kept())
    s.tap(536, 1348); d = s.does(lambda d: len(d) == 1, 'Again: the other one begins, so the Kindle has moved'); ok(s.opts()[1] == 1, 'the choice says so'); s.end(); s = Play('tictac', kept); ok(s.settled() == b, 'opened again: the same page'); s.end()
    s = Play('tictac', 'tictac 1 options 3 0 0 moves 0 1 2 4 3 5 7 6'); s.tap(*square(8)); s.png('tictac-draw'); ok(len(s.did()) == 9, 'two people: a draw'); s.tap(536, 1348); s.does(lambda d: d == [], 'Again for two people'); s.end()
def test_how():
    s = Play('games'); a = s.settled(); s.tap(900, 125); s.png('how-list'); b = s.settled(); ok(a != b, 'How to play opens')
    for i, n in enumerate(('chess', 'cows', 'boxes', 'barrier', 'ludo', 'tictac')):
        s.tap(500, 370 + i * 183); s.png('how-' + n); ok(s.settled() not in (a, b), 'the rules of ' + n); s.tap(*BACK); ok(s.settled() == b, 'back to the list')
    s.tap(500, 370); s.tap(950, 125); s.there('chess'); s.tap(*BACK); s.there('games'); s.tap(*BACK); ok(s.settled() == b, 'back from the game, back to the list'); s.tap(*BACK); ok(s.settled() == a, 'and to the games')
    s.tap(*BACK); s.there('home'); s.end()
def test_dark():
    for n, m in (('cows', 'cows 1 options 1 1 1 moves 1004567 1001234 9876 1357 4576 2345'), ('boxes', 'boxes 1 options 5 0 0 moves 0 20 21 4 1 22 5 2 3 6 23 24'), ('barrier', 'barrier 1 options 3 0 0 moves 67 13 58 22 49 31 40 104 206'), ('ludo', 'ludo 1 options 5 0 0 moves 106 0 105 0 101 102 106 0 103 0 104'), ('games', None)):
        s = Play(n, m); a = s.settled(); s.say('dark 1'); time.sleep(.6); b = s.settled(); ok(sum(b) < sum(a) / 2, n + ': the page is dark'); n != 'cows' or ok(all(min(b[y * 1072 + 56 + d * 97 + 20:y * 1072 + 56 + d * 97 + 60]) != max(b[y * 1072 + 56 + d * 97 + 20:y * 1072 + 56 + d * 97 + 60]) for d in range(10) for y in (1368,)) , 'its digits can be read'); s.png('dark-' + n); s.end()
if __name__ == '__main__': base.everything(globals(), NAMES)
