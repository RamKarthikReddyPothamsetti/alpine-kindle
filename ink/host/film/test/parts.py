"""Pictures made of parts, through dots.c: drawn on white, on black, both, with a photograph in it; films with dark and bright sections; and how it goes on when they change.
Ends with "N checks, M failed". parts.py show FOLDER: writes what goes in and what comes out as pictures."""
import math, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); os.environ.setdefault("FILM_STATE", tempfile.gettempdir() + "/ink-film-state"); sys.path.insert(0, os.path.dirname(HERE))
from dots import AS_FILMED, AUTO, Dots, unpack
W, H = 640, 352; checks = failed = 0
FOLDER = sys.argv[2] if sys.argv[1:2] == ["show"] else None


def check(what, good):
    global checks, failed
    checks += 1; failed += not good
    if not good: print("FAILED: " + what)


def letters(x, y): return (x // 3 * 7 + y // 3 % 12 * 13) % 5 < 3 and x // 3 % 14 < 9 and y // 3 % 12 < 7                        # strokes of 3 dots
def photo(x, y): return 118 + 80 * math.sin(x / 45) * math.cos(y / 38) + 26 * math.sin(x / 7 + y / 9)                      # soft shades from about 20 to 220, and something small
def picture(f): return bytes(max(0, min(255, int(f(x, y)))) for y in range(H) for x in range(W))
def on(ground, ink): return lambda x, y: ink if letters(x, y) else ground


def slide(white=None, shot=None, ground=12, ink=235, at=(0, 0)):
    """A slide: letters on `ground`; `white`, `shot`: boxes (x0, y0, x1, y1) with a white paper, with a photograph."""
    board = on(ground, ink); paper = on(246, 22)
    def f(x, y):
        if shot and shot[0] <= x < shot[2] and shot[1] <= y < shot[3]: return photo(x - shot[0], y - shot[1])
        if white and white[0] <= x < white[2] and white[1] <= y < white[3]: return paper(x, y)
        return board(x, y) if y < 150 or x > 560 else ground
    return picture(f)


class Film:
    def __init__(self, fields=1): self.d = Dots(W, H, fields); self.fields = fields; self.last = [bytearray(W * H // 8 // fields) for _ in range(fields)]
    def show(self, p, times=1, ms=62.5, way=AUTO, name=None):
        for _ in range(times):
            self.turned = self.d.take(p, ms, way)
            for k in range(self.fields): unpack(self.d.field(k), self.last[k])
        if name and FOLDER:
            for n, b in ((name + "-in", b"P5\n%d %d\n255\n" % (W, H) + p), (name + "-out", b"P4\n%d %d\n" % (W, H) + bytes(self.last[0]))): open("%s/%s.pnm" % (FOLDER, n.replace(" ", "-")), "wb").write(b)
        return self
    def black(self, x, y): b = self.last[0]; return b[(y * W + x) >> 3] >> (7 - x % 8) & 1
    def white(self, x0, y0, x1, y1):                                                                                      # % of the dots that are white
        return 100 - 100 * sum(self.black(x, y) for y in range(y0, y1) for x in range(x0, x1)) / ((x1 - x0) * (y1 - y0))
    def like(self, box, f, n=16):                                                                                         # 1: light and dark lie as in f, -1: the other way round
        x0, y0, x1, y1 = box; a = []; b = []
        for y in range(y0, y1 - n + 1, n):
            for x in range(x0, x1 - n + 1, n): a.append(self.white(x, y, x + n, y + n)); b.append(sum(f(i, j) for j in range(y, y + n, 3) for i in range(x, x + n, 3)))
        ma, mb = sum(a) / len(a), sum(b) / len(b); return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / (math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b)) or 1)


def drawings():
    half = picture(lambda x, y: on(12, 235)(x, y) if x < W // 2 else on(246, 22)(x, y)); f = Film().show(half, 5, name="half")
    check("half black, half white: the black half is %.0f %% white" % f.white(0, 0, 312, H), f.white(0, 0, 312, H) > 65); check("the white half stays white", f.white(328, 0, W, H) > 65)
    free = [y for y in range(0, H) if not any(letters(x, y) for x in range(312, 332))]; line = sum(any(f.black(x, y) for x in range(W // 2 - 1, W // 2 + 4)) for y in free)
    check("a thin line where the paper ends: in %d of %d rows" % (line, len(free)), line > .9 * len(free)); check("a thin one", all(sum(f.black(x, y) for x in range(312, 332)) <= 3 for y in free))
    f.show(half, 5, way=AS_FILMED); check("as filmed: the black half is black again", f.white(0, 0, 312, H) < 35 and not f.turned)
    box, paper = (200, 176, 480, 330), (40, 170, 180, 340); shot = lambda x, y: photo(x - box[0], y - box[1])
    f = Film().show(slide(shot=box), 5, name="board with a photograph"); check("a photograph on a black slide is no negative (%.2f)" % f.like(box, shot), f.like(box, shot) > .8)
    check("the slide around it is white", f.white(0, 160, 190, H) > 99 and f.white(490, 160, 556, H) > 99); check("no black rim around it", f.white(192, 170, 199, 336) > 97 and f.white(196, 168, 484, 175) > 97 and f.white(481, 170, 488, 336) > 97)
    f = Film().show(slide(shot=box, ground=246, ink=20), 5, name="paper with a photograph"); check("a photograph on a white slide (%.2f)" % f.like(box, shot), f.like(box, shot) > .8); check("the paper around it is white", f.white(0, 160, 190, H) > 99 and not f.turned)
    f = Film().show(slide(white=paper, shot=box), 5, name="board with both"); check("a white box on a black slide stays white", f.white(paper[0] + 8, paper[1] + 8, paper[2] - 8, paper[3] - 8) > 65)
    check("and has a line around it", sum(f.black(x, y) for y in range(200, 300) for x in range(36, 44)) > 90); check("beside it a photograph as filmed", f.like(box, shot) > .8)
    f = Film().show(slide(shot=(205, 173, 483, 333)), 5); check("nothing black beside it, wherever its edge lies", f.white(198, 173, 204, 333) > 97 and f.white(484, 173, 490, 333) > 97 and f.white(205, 166, 483, 172) > 97 and f.white(205, 334, 483, 340) > 97)
    f = Film().show(slide(shot=(208, 168, 496, 328)), 5); g = Film().show(slide(shot=(203, 171, 491, 331)), 5); check("it does not matter where the photograph lies", abs(f.white(208, 168, 496, 328) - g.white(203, 171, 491, 331)) < 4)
    shade = lambda y: 200 if y < 170 else 216 if y < 262 else 233; soft = lambda x, y: shade(y) + (45 - shade(y)) * sum(letters(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)) / 9 * (x < 420)          # as films have them
    p = picture(soft); f = Film().show(p, 5, name="a table of three shades"); plain = [(x, y) for y in range(250, 276) if abs(y - 262) > 3 for x in range(8, 400) if p[y * W + x] == shade(y)]
    dirt = 100 * sum(f.black(x, y) for x, y in plain) / len(plain); check("no stray dots between soft letters beside a line (%.2f %%)" % dirt, dirt < .5)
    thin = lambda x, y: y % 24 < 13 and x % 60 < 48 and (x % 12 < 2 or y % 24 in (5, 6) and x % 24 < 12); dim = picture(lambda x, y: (12 if y < 150 else 40) if x < 500 and thin(x, y) else 48)             # a slide that was made dark
    f = Film().show(dim, 5, name="faint writing beside strong"); ink = [(x, y) for y in range(168, H - 20) for x in range(20, 480) if thin(x, y)]; seen = 100 * sum(f.black(x, y) for x, y in ink) / len(ink)
    check("beside strong writing the faint can be read (%.0f %% black)" % seen, seen > 25); check("and its ground is white", f.white(510, 20, 630, 330) > 99)
    inside = lambda x, y: 203 <= x < 437 and 178 <= y < 322; full = picture(lambda x, y: (246 if letters(x, y) else 22) if inside(x, y) else (22 if letters(x, y) and y < 330 and x < 600 else 246))                  # a dark box, full of
    f = Film().show(full, 5, name="writing up to the edge of a box"); spots = [(x, y) for y in range(180, 320) for x in range(205, 435)]; ink = [f.black(x, y) for x, y in spots if letters(x, y)]; plain = [f.black(x, y) for x, y in spots if not letters(x, y)]
    check("writing in the colour of the page up to the edge of a box (%.0f, %.0f %% black)" % (100 * sum(ink) / len(ink), 100 * sum(plain) / len(plain)), sum(ink) > .9 * len(ink) and sum(plain) < .1 * len(plain))
    leaves = [(20 + i % 11 * 60 + i // 11 % 2 * 22, 24 + i // 11 * 50, 15 + i * 7 % 10, 70 + i * 53 % 180) for i in range(77)]
    def scene(x, y): return next((v for a, b, r, v in leaves if (x - a) ** 2 + (y - b) ** 2 < r * r), 12)                         # a drawn night scene: full of shapes
    f = Film().show(picture(scene), 8, name="a drawn night scene"); check("a night scene full of shapes is no negative", sum(f.black(x, y) for y in range(H) for x in range(W) if scene(x, y) == 12) > .8 * sum(scene(x, y) == 12 for y in range(H) for x in range(W)))
    f = Film(4).show(half, 5); check("in four fields too", 100 - 100 * sum(bin(b).count("1") for l in f.last for b in l) / (W * H) > 65)


def films():
    window = lambda x, y: 205 + 26 * math.sin(x / 11) if 400 < x < 560 and 60 < y < 220 else 22 + 9 * math.sin(x / 13 + y / 17) + 7 * math.sin(y / 40)     # a dark room with a bright window: something small in both
    f = Film().show(picture(window), 5, name="dark room"); room, w = (16, 32, 368, 320), (408, 64, 552, 208)
    check("a dark room with a bright window stays a film", not f.turned and f.white(*room) < 45); check("in the dark there is something to see (%.2f)" % f.like(room, window, 8), f.like(room, window, 8) > .75)
    cells = [f.white(x, y, x + 8, y + 8) for y in range(room[1], room[3], 8) for x in range(room[0], room[2], 8)]; mean = sum(cells) / len(cells); spread = math.sqrt(sum((v - mean) ** 2 for v in cells) / len(cells))
    check("and it is clear (%.1f)" % spread, spread > 10)
    check("in the window too (%.2f)" % f.like(w, window, 8), f.like(w, window, 8) > .6); check("and the window is the lightest", f.white(*w) > f.white(*room) + 25)
    man = lambda x, y: (6 if (x - 300) ** 2 / 60 ** 2 + (y - 200) ** 2 / 150 ** 2 < 1 else 226 + 14 * math.sin(x / 80) * math.sin(y / 60)); f = Film().show(picture(man), 5, name="against the light")
    check("a man against the light stays black (%.0f %% white)" % f.white(270, 120, 330, 280), not f.turned and f.white(270, 120, 330, 280) < 3)
    night = lambda x, y: 14 + 10 * math.sin(x / 60) * math.sin(y / 50) + (200 if (x // 40 * 7 + y // 40 * 3) % 23 == 0 and x % 40 < 5 and y % 40 < 5 else 0); f = Film().show(picture(night), 5, name="lights at night")
    check("lights at night are no drawing", not f.turned and f.white(0, 0, W, H) < 45)
    f = Film().show(picture(lambda x, y: 9), 5); check("nothing but black is black", f.white(0, 0, W, H) < 1); f = Film().show(picture(lambda x, y: 250), 5); check("nothing but white is white", f.white(0, 0, W, H) > 99)


def changes():
    board, empty, paper = slide(), picture(lambda x, y: 12), slide(ground=246, ink=20)
    f = Film().show(board, 5); f.show(empty, 8); check("the letters go: the board stays white", f.white(0, 0, W, H) > 99); f.show(board, 1); check("they come back: at once on white", f.white(0, 160, 500, H) > 99)
    f.show(paper, 6); check("a white slide after a black one is white", f.white(0, 160, 500, H) > 99)
    f = Film().show(picture(photo), 5); f.show(board, 1); first = f.white(0, 160, 500, H); f.show(board, 6); check("from a film to a black slide: it fades (%.0f %% at first), then it is white" % first, first < 97 and f.white(0, 160, 500, H) > 99)
    f = Film().show(board, 5); f.show(picture(photo), 1); f.show(board, 6); check("one picture of something else, and on it goes", f.white(0, 160, 500, H) > 99)
    line = picture(lambda x, y: 200 if y > 300 and letters(x, y) else 12); f = Film().show(empty, 5); f.show(line, 1); check("one picture with writing on black turns nothing yet", not f.turned)
    f.show(line, 14); check("when it stays, the ground becomes white", f.turned and f.white(0, 0, W, 290) > 99)
    f = Film().show(slide(), 5); at, bad, worst = [], 0, 1
    for i in range(12):                                                                                                  # a photograph flies in, 24 dots from picture to picture
        x = 40 + 24 * i; box = (x, 180, x + 256, 332); f.show(slide(shot=box)); v = f.like(box, lambda i, j: photo(i - box[0], j - box[1])); worst = min(worst, v); bad += f.white(4, 340, 556, 350) < 99
    check("a photograph that flies in is never a negative (worst %.2f)" % worst, worst > .5); check("the slide stays white meanwhile", bad == 0)
    f = Film().show(board, 5); f.show(slide(shot=(200, 176, 480, 330)), 1); a = f.white(200, 176, 480, 330); b = Film().show(slide(shot=(200, 176, 480, 330)), 5).white(200, 176, 480, 330); check("a new photograph is at once as light as it should be (%.0f, %.0f %%)" % (a, b), abs(a - b) < 6)


drawings(); films(); changes()
print("%d checks, %d failed" % (checks, failed)); sys.exit(failed > 0)
