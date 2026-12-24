#!/usr/bin/env python3
"""Photos on black stay as they are, drawings on a dark ground turn light (picture.dark_drawing, verdict). All pictures are drawn here, by code.
Run: python3 companion/tests/test_picture_photo.py [NAME ...]   With SNAP=folder the pictures are kept there, as the Kindle would show them."""
import math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import moving, picture

W, H = 304, 200
TESTS = []
def test(fn): TESTS.append(fn); return fn

def noise(x, y, k): return ((x * 7349 + y * 9151 + x * y * 31) * 2654435761 >> 13) % (2 * k + 1) - k
def paint(shade): return bytes(min(255, max(0, int(shade(x, y)))) for y in range(H) for x in range(W))
def inside(x, y, x0, y0, x1, y1): return x0 <= x < x1 and y0 <= y < y1
def ball(x, y, cx, cy, r):   # how much light a ball gets at this dot, 0 to 1; None beside it
    a, b = (x - cx) / r, (y - cy) / r; up = 1 - a * a - b * b
    return None if up <= 0 else max(0, (-a - b + 2 * up ** .5) / 6 ** .5)
def glow(x, y, cx, cy, r): return math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (r * r))

FONT = {"A": "0e11111f111111", "E": "1f10101e10101f", "K": "11121418141211", "L": "1010101010101f", "N": "11191513111111", "O": "0e11111111110e", "T": "1f040404040404", "I": "0e04040404040e"}
def letters(x, y, x0, y0, text, dot):   # is a letter's ink here? each is 5 x 7 of these dots
    c, r = (x - x0) // dot, (y - y0) // dot
    return 0 <= r < 7 and 0 <= c < 6 * len(text) and c % 6 < 5 and text[c // 6] in FONT and int(FONT[text[c // 6]][r * 2:r * 2 + 2], 16) >> 4 - c % 6 & 1
def soft(shade): return lambda x, y: sum(shade(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9   # edges as after scaling

# ---- photos ----
def stars(x, y): return 120 + (x * y) % 130 if (x * 7349 + y * 9151 + x * y * 31) % 397 == 0 else 3
def globe(turn=0):
    def shade(x, y):
        light = ball(x, y, 152, 100, 44)
        if light is None: return stars(x, y)
        land = math.sin((x + turn) / 17 + math.sin(y / 13)) + math.sin(y / 11 + (x + turn) / 29); cloud = max(0, math.sin((x + turn) / 9 + y / 7) * math.sin(y / 5 - (x + turn) / 23))
        return light * (70 + 50 * (land > .5) + 130 * cloud) + 6
    return shade
def moon(x, y): light = ball(x, y, 150, 100, 60); return 2 if light is None else 40 + 170 * light - 45 * glow(x, y, 135, 80, 16) - 35 * glow(x, y, 170, 110, 20) + noise(x, y, 5)
def small_moon(x, y): light = ball(x, y, 200, 70, 24); return 4 if light is None else 50 + 190 * light + noise(x, y, 6)
def face(x, y):
    a, b = (x - 150) / 58, (y - 100) / 80; up = 1 - a * a - b * b
    if up <= 0: return 5
    return 30 + 175 * max(0, .25 - .6 * a + .6 * up ** .5) - 90 * glow(x, y, 128, 82, 9) - 80 * glow(x, y, 172, 82, 9) - 60 * glow(x, (y - 135) * 2, 150, 0, 15) + noise(x, y, 3)
def bottle(x, y):
    half = 34 if y > 80 else 12 + 22 * max(0, y - 55) / 25
    if not 15 < y < 185 or abs(x - 150) >= half: return 0
    a = (x - 150) / half; return 25 + 90 * (1 - a * a) + 130 * math.exp(-((a + .5) / .15) ** 2) + 40 * math.exp(-((a - .7) / .1) ** 2)
def still(x, y): return 0 if not 45 <= y < 155 else 8 + 175 * glow(x, y, 210, 100, 45) + 60 * glow(x, y, 60, 120, 50) + noise(x, y, 4)
def street(x, y):
    lamps = sum(230 * glow(x, y, a, b, r) for a, b, r in ((40, 60, 9), (90, 75, 7), (125, 84, 5), (260, 55, 12), (215, 72, 8)))
    return 6 + lamps + (0 if y < 110 else sum(110 * glow(x, y / 5, a, 28, r) for a, r in ((40, 14), (90, 11), (260, 18), (215, 12)))) + noise(x, y, 3)
def candle(x, y): return 3 + 235 * glow(x, y / 2.2, 150, 38, 11) + 90 * glow(x, y, 150, 85, 45) + (60 * max(0, 1 - ((x - 150) / 20) ** 2) if 110 < y and abs(x - 150) < 20 else 0)
def fruit(x, y):
    lights = [n for n in (ball(x, y, 110, 120, 45), ball(x, y, 190, 115, 50)) if n is not None]
    return 8 + noise(x, y, 2) + (max(lights) ** 1.5 * 200 + 10 if lights else 0)
def smoke(x, y): return 4 + 150 * math.exp(-((x - 150 - 30 * math.sin(y / 30)) / (8 + y / 9)) ** 2) * (.6 + .4 * math.sin(x / 6 + y / 11))
def eclipse(x, y): r = math.hypot(x - 150, y - 100); return 2 if r < 38 else 2 + 240 * math.exp(-(r - 38) / 13)
def pale(x, y): light = ball(x, y, 150, 100, 62); return 6 if light is None else 200 + 50 * light + noise(x, y, 2)
def grainy(x, y): light = ball(x, y, 160, 95, 65); return 10 + noise(x, y, 4) if light is None else 30 + 160 * light + noise(x, y, 22)
def vase(x, y): half = 25 + 14 * math.sin(y / 22); return 12 if not 30 < y < 180 or abs(x - 220) > half else 45 + 150 * (.5 - .5 * (x - 220) / half) * (.7 + .3 * math.sin(y / 9))
PHOTOS = {"globe": globe(), "moon": moon, "small moon": small_moon, "face": face, "bottle": bottle, "film still": still, "street": street, "candle": candle, "fruit": fruit,
          "smoke": smoke, "eclipse": eclipse, "pale ball": pale, "grainy": grainy, "vase": vase}

# ---- drawings ----
def graph(x, y): return 235 if abs(y - 100 - 50 * math.sin(x / 30)) < 2 and x > 20 else 150 if x in (20, 21) or y in (180, 181) else 60 if y % 40 == 0 else 20
def bars(x, y): n = (x - 20) // 34; return (90, 140, 200, 110, 230, 170, 125, 215)[n] if 0 <= n < 8 and (x - 20) % 34 < 24 and 180 - (n * 53 % 110 + 30) <= y < 180 else 200 if y == 180 else 22
def boxes(x, y):
    for x0, y0, fill in ((20, 30, 70), (120, 30, 95), (220, 30, 60), (120, 130, 110)):
        if inside(x, y, x0, y0, x0 + 66, y0 + 40): return 240 if letters(x, y, x0 + 8, y0 + 13, "NOTE", 2) else fill if inside(x, y, x0 + 2, y0 + 2, x0 + 64, y0 + 38) else 190
    return 170 if y in (50, 51) and 86 < x < 220 or x in (152, 153) and 70 < y < 130 else 25
def code(x, y): n = y // 18; return (215, 130, 170, 95)[(x // 48 + n) % 4] if n % 5 != 4 and x < 90 + n * 71 % 200 and letters(x, y, 8 + n % 3 * 24, n * 18 + 2, "LET NOTE TAKE LINE KEEN", 2) else 30
def logo(x, y): return 245 if letters(x, y, 40, 70, "KITE", 9) else 15
def button(x, y):   # words, and a button whose grey runs from one side to the other
    if inside(x, y, 95, 130, 205, 165): return 250 if letters(x, y, 128, 141, "TAKE", 2) else 90 + (x - 95) * .9
    return 235 if letters(x, y, 60, 30, "NOTE LINE", 3) else 150 if letters(x, y, 45, 70, "KEEN TO TAKE A NOTE", 2) or letters(x, y, 45, 90, "LET IT TAKE A LINE", 2) else 18
def pie(x, y): r = math.hypot(x - 150, y - 100); return 24 if r > 75 or r < 35 else (230, 100, 160, 200, 75)[int((math.atan2(y - 100, x - 150) + math.pi) / 2 / math.pi * 4.99)]
def table(x, y): return 80 if y % 28 == 0 or x % 100 == 0 else 45 if y < 28 and not letters(x, y, 12 + x // 100 * 100, 7, "TOTAL", 2) else 225 if letters(x, y, 12 + x // 100 * 100, y // 28 * 28 + 7, "LINE", 2) else 20
def video(x, y): return graph(x, y) + noise(x, y, 4)
def noisy_bars(x, y): return bars(x, y) + noise(x, y, 3)
def area(x, y): top = 110 + 40 * math.sin(x / 35); return 230 if abs(y - top) < 2 else 85 if y > top and y < 185 else 28
def rings(x, y): return 210 if math.hypot(x - 150, y - 100) % 22 < 2 else 12
def circles(x, y): return next((s for a, b, r, s in ((60, 60, 28, 200), (150, 60, 28, 120), (240, 60, 28, 160), (105, 145, 28, 90), (195, 145, 28, 235)) if math.hypot(x - a, y - b) < r), 20)
DRAWINGS = {"graph": graph, "bars": bars, "boxes": boxes, "code": soft(code), "logo": soft(logo), "button": soft(button), "pie": soft(pie), "table": table, "video": video,
            "noisy bars": noisy_bars, "area": area, "rings": soft(rings), "circles": soft(circles), "code, sharp": code}

def cut(grey, first=0, last=H): return picture.sample(grey, W, (0, first, W, last - first))
def on_page(name, grey):   # as the Kindle would show it, on a white page
    w, h, side = W + 16, H + 16, b"\xff" * 8
    page = side * w + b"".join(side + grey[y * W:y * W + W] + side for y in range(H)) + side * w
    return picture.to_dots(page, w, h, [(8, 8, W, H, name, 1, 0, 0, W, H)], {}, picture.Verdicts()), w, h
def pictures(): return [(name, paint(shade), kind == "photo") for kind, some in (("photo", PHOTOS), ("drawing", DRAWINGS)) for name, shade in some.items()]


@test
def photos_stay_and_drawings_turn():
    wrong, all_ = [], pictures()
    for name, grey, photo in all_:
        if (picture.dark_drawing(cut(grey)) is None) != photo: wrong.append(name)
        if os.environ.get("SNAP"):
            with open(os.path.join(os.environ["SNAP"], name.replace(" ", "_") + ".png"), "wb") as f: f.write(picture.to_png(*on_page(name, grey)))
    print("     %d of %d right" % (len(all_) - len(wrong), len(all_)))
    assert not wrong, wrong


@test
def a_turning_globe_never_becomes_a_negative():
    m, memory = moving.Moving(), picture.Verdicts(); m.w, m.h = W, H; m.items["g"] = item = moving.Item("g", (0, 0, W, H))
    for turn in range(0, 180, 15):
        bits = m.draw(item, paint(globe(turn)), bytes(W * H // 8), verdicts=memory)
        assert item.curve[2] is None and int.from_bytes(bits, "big").bit_count() > .6 * W * H, turn


@test
def a_strip_of_stars_is_not_yet_a_drawing():   # the globe comes in from below, its sky first; the lines of a graph are enough at once
    memory, sky, lines = picture.Verdicts(), paint(globe()), paint(graph)
    states = [(picture.verdict(memory, "g", cut(sky, 0, H * part // 20), part / 20, size=(W, H), still=True), memory["g"][0])[1] for part in range(1, 21)]
    assert "light" not in states and memory["g"] == ("never", None), states
    assert picture.verdict(memory, "l", cut(lines, H * 4 // 5), .2, size=(W, H)) == 20 and memory["l"][0] == "light", memory["l"]


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
