"""Light grounds (ground.h) and what lies on them (picture.py). Self-written. python3 test_ground.py"""
import os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import picture, video
W, H, bad = 640, 360, 0
def ok(good, what, seen=""):
    global bad
    bad += not good; print(("ok    " if good else "FAIL  ") + what + ("" if good else "  <%s>" % (seen,)))
def page(shade, w=W, h=H): return bytearray([shade]) * (w * h)
def box(g, x, y, w, h, shade, wide=W):
    for r in range(y, y + h): g[r * wide + x:r * wide + x + w] = bytes([shade]) * w
def letters(g, x, y, shade, n=20, wide=W):   # strokes, 3 px wide
    for i in range(n): box(g, x + i * 12, y, 3, 14, shade, wide); box(g, x + i * 12, y + 6, 8, 3, shade, wide)
def film(*pictures, paper=1, night=0):   # the share of black in each picture that comes out
    out = subprocess.run([video.film_tool(), str(W), str(H), "1", "2100", "0", "0", "1", "blue", "100", "8", str(paper), str(night)], input=b"".join(map(bytes, pictures)), stdout=subprocess.PIPE, check=True).stdout[20:]
    n = W * H // 8; return [sum(b.bit_count() for b in out[i:i + n]) / (W * H) for i in range(0, len(out), n)]
def dark(bits, x, y, w, h, wide=W): return sum(bits[r * wide // 8 + c // 8] >> (7 - c % 8) & 1 for r in range(y, y + h) for c in range(x, x + w)) / (w * h)

random.seed(1)
board = page(0); letters(board, 60, 60, 255); letters(board, 60, 200, 200)
half = page(0); box(half, 40, 0, 560, 170, 255); letters(half, 60, 40, 0); letters(half, 60, 100, 20); letters(half, 60, 260, 255)
slide = page(255); box(slide, 0, 0, 60, H, 0); box(slide, 580, 0, 60, H, 0); letters(slide, 100, 100, 0)
night = bytearray(min(255, max(0, int(random.gauss(22 + (x + y) / 40, 9)))) for y in range(H) for x in range(W))
empty, words = page(0), page(255); letters(words, 100, 100, 0)
b, h_, s, n, e = (film(x)[0] for x in (board, half, slide, night, empty))
ok(b < .1, "white letters on black: black letters on white", b); ok(h_ < .1, "half white, half black: all white", h_); ok(s < .1, "a slide between black bars: all white", s)
ok(n > .5, "a night that was filmed stays dark", n); ok(e > .99, "nothing but black stays black", e); ok(film(board, paper=0)[0] > .8, "as filmed, when he wants it so")
got = film(board, empty, empty, board, slide, half); ok(all(x < .1 for x in got), "paper stays paper from cut to cut, and black between two boards does not flash", ["%.2f" % x for x in got])
got = film(board, *[night] * 8, *[board] * 8); ok(all(a < b for a, b in zip(got[:6], got[1:7])) and got[0] < .1 and got[8] > .5 and all(a > b for a, b in zip(got[8:14], got[9:15])) and got[-1] < .1, "light to dark and back in a quick fade", ["%.2f" % x for x in got])
g = bytearray(half); r = picture.fast.ground(g, W, H, (0, 0, W, H)); ok(r and r[0] > 240 and 30 < r[1] < 60, "how much was paper", r); ok(g[300 * W + 300] > 240 and g[10 * W + 300] == 255 and any(g[100 * W + x] == 0 for x in range(34, 46)), "a line where the paper ends")
light, turned = film(board, half, night), film(board, half, night, night=1)   # on a dark page
ok(all(abs(a + b - 1) < .01 for a, b in zip(light[:2], turned)), "on a dark page a drawing on black is the same picture, turned: white ink on black", [light[:2], turned[:2]])
ok(film(night, words) == film(night, words, night=1), "and what was filmed, or stands on white, is as ever")
def view(g, *places): return picture.to_dots(bytes(g), W, H, places, {}, {})
for shade, name in ((15, "dark"), (100, "middle grey"), (190, "light grey"), (255, "white")):   # a sign on a flat ground: its box must not be seen
    g = page(shade); box(g, 110, 110, 20, 20, 255 if shade < 160 else 0); bits = view(g, (100, 100, 48, 48, "s", 1, False, 3, 48, 48)); inside, beside = dark(bits, 101, 101, 8, 46), dark(bits, 60, 101, 8, 46)
    ok(inside == beside, "a sign on %s has no box" % name, (inside, beside)); ok(dark(bits, 112, 112, 16, 16) == (0 if shade < 160 else 1), "  and is seen")
g = bytearray(board); box(g, 300, 280, 60, 40, 255); box(g, 315, 290, 20, 20, 0); bits = view(g, (0, 0, W, H, "f", 1, False, 2, W, H), (306, 284, 40, 32, "s", 1, False, 3, 40, 32)); ok(dark(bits, 307, 285, 5, 28) == dark(bits, 301, 285, 4, 28), "a sign on a film looks like the film round it")
g = page(255); box(g, 100, 100, 300, 200, 15); letters(g, 140, 160, 255); bits = view(g, (100, 100, 300, 200, "d", 1, True, 0, 300, 200)); ok(dark(bits, 110, 110, 20, 20) == 0, "a dark drawing on a white page is still turned light")
g = page(15); letters(g, 140, 160, 255); bits = view(g, (100, 100, 300, 200, "d", 1, True, 0, 300, 200)); ok(dark(bits, 110, 110, 20, 20) == 1, "a see-through one on a dark page follows the page")
memory, tones, face = {}, {}, bytearray(page(255)); at = (100, 100, 300, 200, "face", 1, True, 0, 300, 200)
for y in range(100, 300): face[y * W + 100:y * W + 400] = bytes(min(255, max(0, 60 + (x * 7 + y * 3) % 150)) for x in range(300))
soon = page(255); box(soon, 100, 100, 300, 200, 15); letters(soon, 300, 270, 255, 7); picture.to_dots(bytes(soon), W, H, [at], tones, memory); was = memory["face"][0]
picture.to_dots(bytes(face), W, H, [at], tones, memory); ok(was == "light" and memory["face"] == ("never", None), "a photo that was judged before it had come is no negative", (was, memory))
def stands(played): return dark(picture.to_dots(bytes(board), W, H, [(0, 0, W, H, "f", 1, False, 2, W, H)], {}, {("film", "f"): played} if played is not None else {}), 200, 250, 100, 60)
ok(stands(None) == 0 and stands(0) == 0 and stands(False) == 1, "a film that stands looks as it did when it played", [stands(x) for x in (None, 0, False)])
def own(g, kind=0, at=(0, 0, W, H)): p = []; picture.to_dots(bytes(g), W, H, [(*at, "f", 1, False, kind, at[2], at[3])], {}, {}, p); return p == [at]
plan = page(255); box(plan, 60, 60, 300, 6, 0); letters(plan, 80, 100, 0); letters(plan, 80, 200, 0)
ok([own(g, k) for g, k in ((night, 0), (night, 2), (board, 0), (board, 2), (plan, 0))] == [True, True, False, False, False], "on a dark page photos and filmed scenes keep their own light, drawings go with the page", [own(g, k) for g, k in ((night, 0), (night, 2), (board, 0), (board, 2), (plan, 0))])
ok(not own(night, 3) and not own(night, 1) and not own(night, 0, (100, 100, 40, 40)), "signs, frames and small pictures go with the page, too")
dots = bytes(random.randrange(256) for _ in range(W * H // 8)); two = picture.night(dots, W, H, [(3, 5, 101, 40), (50, 20, 200, 60)])
bit = lambda d, x, y: d[(y * W + x) // 8] >> (7 - x % 8) & 1
ok(all((bit(dots, x, y) != bit(two, x, y)) == (3 <= x < 104 and 5 <= y < 45 or 50 <= x < 250 and 20 <= y < 80) for y in range(0, 100) for x in range(0, 300)), "each dot of them is turned once, also where two lie on each other, and no other")
over = bytearray(board)   # a player's buttons lie over it now, in greys: judged anew it would be a photo
for y in range(120, H): over[y * W:y * W + W] = bytes(min(255, (y - 120) // 2 + random.randrange(60)) for _ in range(W))
def stood(dark): g = bytearray(over); return picture.fast.ground(g, W, H, (0, 0, W, H), dark)
ok(stood(None) is None and stood(0) == (255, 0), "also when a player's buttons lie over it", (stood(None), stood(0)))
print("test_ground:", "%d FAILED" % bad if bad else "all ok"); sys.exit(bad > 0)
