"""Pages made by chance: grounds and writing of any colour, boxes in boxes, columns, tables, layers, sizes. A number gives the same page again.
  chance.py [FIRST LAST] [OUT]     each page as dots, light and dark, against the truth: the same page drawn once more as plain black letters on white. With OUT: pictures of those that fail
What is asked: every line of letters that a person can read in colours can be read in dots (its ink is where the letters are, and nowhere else), on any ground; and nothing is asked twice in another way for any page."""
import base64, ctypes, json, os, random, shutil, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
import fast
from chrome import Engine
from page import boxes_in, letters_in, pictures_in
from pages import FRAME, text
from take import go

PHOTOS = ("spring", "tetons", "earth", "pearl", "walk"); FAMILIES = ("Helvetica", "Georgia", "Menlo", "Verdana", "Palatino")


class Maker:
    def __init__(self, seed): self.r, self.n = random.Random(seed), seed * 100
    def one(self, *all): return self.r.choice(all)
    def may(self, share): return self.r.random() < share
    def colour(self, alpha=0): r = self.r; c = [r.randrange(256)] * 3 if self.may(.4) else [r.randrange(256) for _ in range(3)]; return "rgba(%d,%d,%d,%.2f)" % (*c, r.uniform(.1, 1)) if self.may(alpha) else "#%02x%02x%02x" % tuple(c)
    def ground(self):
        """What a box may stand on: most often nothing of its own."""
        a, b, n = self.colour(.2), self.colour(.2), self.r.randrange(4, 40)
        return self.r.choices(("", "background:%s" % a, "background:linear-gradient(%ddeg,%s,%s)" % (self.r.randrange(360), a, b), "background:radial-gradient(circle,%s,%s)" % (a, b), "background:repeating-linear-gradient(%ddeg,%s 0 %dpx,%s %dpx %dpx)" % (self.r.randrange(180), a, n, b, n, 2 * n),
                               "background:%s url(photos/%s.jpg) center/cover" % (a, self.one(*PHOTOS))), (50, 30, 6, 2, 1, 2))[0]
    def words(self, n):
        self.n += 1; w = text(n, self.n).split()
        for _ in range(n // 12): i = self.r.randrange(len(w)); w[i] = self.one("<b>%s</b>", "<i>%s</i>", "<a href='#'>%s</a>", "<span style='color:%s'>%%s</span>" % self.colour(), "<mark>%s</mark>", "<code>%s</code>", "<span style='background:%s;color:%s;padding:2px 6px;border-radius:9px'>%%s</span>" % (self.colour(), self.colour()), "<small>%s</small>") % w[i]
        return " ".join(w)
    def edge(self): return self.one("", "", "", "border:%dpx %s %s" % (self.r.randrange(1, 7), self.one("solid", "solid", "dashed", "dotted", "double"), self.colour(.2)), "border-left:%dpx solid %s" % (self.r.randrange(1, 9), self.colour()), "box-shadow:0 %dpx %dpx %s" % (self.r.randrange(8), self.r.randrange(1, 30), self.colour(1)))
    def drawing(self):
        r, out = self.r, ""
        for _ in range(r.randrange(2, 12)):
            x, y, a, b, c, d = r.randrange(300), r.randrange(140), r.randrange(5, 120), r.randrange(5, 80), self.colour(), self.colour(); w = r.choice((1, 2, 3, 6))
            out += self.one("<rect x=%d y=%d width=%d height=%d fill='%s' stroke='%s' stroke-width=%d />" % (x, y, a, b, c, d, w), "<circle cx=%d cy=%d r=%d fill='%s' stroke='%s'/>" % (x, y, b, c, d), "<path d='M%d %dQ%d %d %d %d' fill=none stroke='%s' stroke-width=%d />" % (x, y, a, b, y + a, x // 2, c, w))
        return "<svg viewBox='0 0 300 140' style='width:%d%%;display:block'>%s</svg>" % (r.randrange(20, 101), out)
    def leaf(self):
        r = self.r; what = r.choices(("p", "h", "list", "button", "field", "code", "photo", "drawing", "line", "badge"), (40, 14, 8, 8, 5, 4, 6, 6, 3, 6))[0]
        if what == "p": return "<p>%s</p>" % self.words(r.randrange(5, 60))
        if what == "h": return "<div style='font-size:%dpx;font-weight:%d;line-height:%.2f;margin:12px 0%s'>%s</div>" % (r.randrange(18, 70), r.choice((300, 500, 700, 900)), r.uniform(1, 1.5), ";text-transform:uppercase" * self.may(.2), self.words(r.randrange(1, 8)))
        if what == "list": return "<ul>%s</ul>" % "".join("<li>%s</li>" % self.words(r.randrange(2, 12)) for _ in range(r.randrange(2, 6)))
        if what == "button": return " ".join("<button style='background:%s;color:%s;border:%dpx solid %s;border-radius:%dpx;padding:%dpx %dpx;font-size:%dpx'>%s</button>" % (self.colour(.2), self.colour(), r.randrange(3), self.colour(), r.randrange(24), r.randrange(3, 14), r.randrange(6, 24), r.randrange(11, 20), text(r.randrange(1, 4), self.n + i)) for i in range(r.randrange(1, 4)))
        if what == "field": wide = r.randrange(30, 95); return "<input style='width:%d%%;font-size:%dpx;padding:8px;color:%s;background:%s' %s='%s'>" % (wide, r.randrange(13, 24), self.colour(), self.colour(), "value" if wide % 3 else "placeholder", text(4, self.n))
        if what == "code": return "<pre style='background:%s;color:%s;padding:10px;font-size:%dpx;overflow:auto'>%s</pre>" % (self.colour(), self.colour(), r.randrange(10, 16), "\n".join("  " * r.randrange(4) + text(r.randrange(1, 6), i + self.n) for i in range(r.randrange(2, 9))))
        if what == "photo": return "<img src='photos/%s.jpg' style='width:%d%%;border-radius:%dpx;opacity:%.1f'>" % (self.one(*PHOTOS), r.randrange(20, 101), r.choice((0, 0, 8, 60)), r.choice((1, 1, 1, .6)))
        if what == "drawing": return self.drawing()
        if what == "line": return "<hr style='border:0;height:%dpx;background:%s'>" % (r.randrange(1, 6), self.colour())
        return "<div style='position:relative;height:%dpx'><span style='position:absolute;%s:%dpx;top:%dpx;background:%s;color:%s;padding:4px 10px;font-size:%dpx'>%s</span></div>" % (r.randrange(30, 90), self.one("left", "right"), r.randrange(60), r.randrange(20), self.colour(.3), self.colour(), r.randrange(10, 20), text(2, self.n))
    def box(self, deep):
        r = self.r; own = self.ground(); style = ";".join(filter(None, (own, "color:%s" % self.colour() if own or self.may(.1) else "", "padding:%dpx %dpx" % (r.randrange(30), r.randrange(24)), self.edge(), "border-radius:%dpx" % r.choice((0, 0, 0, 6, 20)), "margin:%dpx 0" % r.randrange(20),
            "font-size:%dpx" % r.randrange(10, 26) if self.may(.3) else "", "font-family:%s" % self.one(*FAMILIES) if self.may(.3) else "", "text-align:%s" % self.one("center", "right", "justify") if self.may(.2) else "", "opacity:%.2f" % r.uniform(.3, 1) if self.may(.04) else "", "transform:rotate(%.1fdeg)" % r.uniform(-8, 8) if self.may(.02) else "")))
        inside = [self.box(deep + 1) if deep < 4 and self.may(.35) else self.leaf() for _ in range(r.randrange(1, 5))]
        how = r.choices(("", "display:flex;gap:%dpx" % r.randrange(20), "display:grid;grid-template-columns:repeat(%d,1fr);gap:%dpx" % (r.randrange(2, 4), r.randrange(16)), "column-count:2"), (70, 12, 8, 6))[0]
        return "<div style='%s;%s'>%s</div>" % (style, how, "".join("<div style='min-width:0;flex:1'>%s</div>" % i for i in inside) if "flex" in how or "grid" in how else "".join(inside))
    def layer(self):
        r = self.r; own = self.colour(.15), self.colour(); return "<div style='position:fixed;%s;background:%s;color:%s;%s;padding:%dpx 12px;font-size:%dpx;z-index:9'>%s</div>" % (self.one("left:0;right:0;top:0", "left:0;right:0;bottom:0", "right:%dpx;bottom:%dpx" % (r.randrange(60), r.randrange(200))), *own, self.edge(), r.randrange(4, 26), r.randrange(12, 22), text(r.randrange(1, 6), self.n + 7))
    def page(self, layers=True):
        own = self.one("", "background:#fff;color:#111", "background:%s;color:%s" % (self.colour(), self.colour())); return own, "".join(self.box(0) for _ in range(self.r.randrange(4, 14))) + "".join(self.layer() for _ in range(self.r.choice((0, 0, 1, 1, 2)) * layers))


def write(folder, seed, layers=True, plain=False):
    """The page of this number as chance-N.html. plain: without grounds of stripes, which look a little different wherever the window cuts them."""
    style, body = Maker(seed).page(layers); body = body.replace("repeating-linear", "linear") if plain else body; open("%s/chance-%d.html" % (folder, seed), "w").write(FRAME % ("chance-%d" % seed, "overflow-wrap:break-word;" + style, body))


# ---- each page against its own truth ----
READABLE = 24      # of 255: a colour that is nearer to its ground cannot be read by a person either
ONE = [bytes(b >> i & 1 for i in range(7, -1, -1)) for b in range(256)]
PLAIN = "*,*::before,*::after{background:none!important;border-color:transparent!important;box-shadow:none!important;text-shadow:none!important;color:#000!important;-webkit-text-fill-color:#000!important;opacity:1!important;caret-color:transparent!important;outline:none!important;text-decoration-color:#000!important}html{background:#fff!important}img,svg,canvas,hr{visibility:hidden!important}*::marker{color:transparent!important}"
BARE = "*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;text-decoration:none!important}*::marker{color:transparent!important}"

class Truth:
    def __init__(self, w):
        self.w, folder = w, tempfile.mkdtemp(); subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC", "-o", folder + "/truth.so", here + "/truth.c"], check=True); self.c = ctypes.CDLL(folder + "/truth.so"); shutil.rmtree(folder)
    def of(self, high, colours, lines, photos, dots, plain, bare):
        """For every line of letters: (how much of it can be seen, how calm its ground, how far its colour from that, how much is missing in dots, how much too much, its ink)."""
        class Answer(ctypes.Structure): _fields_ = [(n, ctypes.c_float) for n in ("shown", "calm", "far", "lack", "more")] + [("ink", ctypes.c_int)]
        out = (Answer * len(lines))(); self.c.truth_lines(colours, plain, bare, photos, dots, self.w, high, (fast.Letters * len(lines))(*lines), len(lines), out); return out


def main(first, last, out):
    W, H = 1072, 1448; checks = bad = pale = 0; folder, profile = tempfile.mkdtemp(), tempfile.mkdtemp(); shutil.copytree(os.path.join(here, "pages/photos"), folder + "/photos"); engine = Engine(profile, W, H, 2); tab = engine.first; faults, truth, never = {}, Truth(W), float("inf")
    try:
        for seed in range(first, last):
            write(folder, seed, layers=False); go(tab, "file://%s/chance-%d.html" % (folder, seed)); worst = []
            for place in (0, 1500):
                stand = tab.go(place); high, colours, parts = tab.look((-never, never)); pictures = pictures_in(parts.pictures, 0, 0, W, high); lines = letters_in(parts.letters, 0, 0, W, high)
                def drawn(css):
                    tab.call("Runtime.evaluate", {"expression": "(s => { s.id = 'truth'; s.textContent = %s; document.head.append(s); })(document.getElementById('truth') ?? document.createElement('style'))" % json.dumps(css)}); tab.go(None)
                    return fast.colours(base64.b64decode(tab.call("Page.captureScreenshot", {"format": "png"})["data"]), W)[1]
                plain, bare = drawn(PLAIN), drawn(BARE); tab.call("Runtime.evaluate", {"expression": "document.getElementById('truth').remove()"})
                for dark in (False, True):
                    bits, are, _ = fast.dots(colours, W, high, lines, [(*p[:4], -1) for p in pictures], [(0, -stand.place, W, stand.rows)] + boxes_in(parts.boxes, 0, 0, W, high), range(stand.place, stand.place + high), dark); dots = bytearray(b"".join(ONE[b] for b in bits)); photos = bytearray(W * high)
                    if dark: dots = bytearray(b"".join(ONE[b ^ 255] for b in bits))
                    for (x, y, w, h, _), photo in zip(pictures, are):
                        for row in range(max(y, 0), min(y + h, high)) if photo else (): photos[row * W + max(x, 0):row * W + min(x + w, W)] = b"\1" * (min(x + w, W) - max(x, 0))
                    for l, a in zip(lines, truth.of(high, colours, lines, bytes(photos), bytes(dots), plain, bare)):
                        if any(m is not l and min(l[0] + l[2], m[0] + m[2]) - max(l[0], m[0]) > 4 and min(l[1] + l[3], m[1] + m[3]) - max(l[1], m[1]) > .5 * min(l[3], m[3]) for m in lines): continue      # writing on top of writing
                        if a.ink < 20 or a.shown < .9 or a.calm < .9: continue                                 # it lies on a photo, under something, or across an edge
                        if a.far < READABLE: pale += 1; continue
                        checks += 1
                        if a.lack > .06 or a.more > .1: bad += 1; worst.append((max(a.lack, a.more), "page %d%s, row %d, x %d, %d high: %.0f %% of the letters are missing, %.0f %% too much; colour %s, %d from its ground" % (seed, " dark" * dark, l[1] + stand.place, l[0], l[3], a.lack * 100, a.more * 100, l[4:7], a.far)))
                    if out and worst and not dark: os.makedirs(out, exist_ok=True); pair(colours, dots, W, high, "%s/%d-%d.ppm" % (out, seed, place))
            for _, words in sorted(worst, reverse=True)[:2]: print("FAILED:", words, flush=True)
            if worst: faults[seed] = len(worst)
    finally: engine.end(); shutil.rmtree(profile, ignore_errors=True); shutil.rmtree(folder, ignore_errors=True)
    print("%d pages by chance: %d lines of letters, %d more that nobody could read in colours; faults on %d pages: %s" % (last - first, checks, pale, len(faults), sorted(faults, key=faults.get, reverse=True)[:12])); print("%d checks, %d failed" % (checks, bad)); return bool(bad)


def pair(colours, dots, w, h, to):
    """The page and its dots side by side."""
    grey = b"".join((b"\0\0\0" if d else b"\xff\xff\xff") for d in dots)
    with open(to, "wb") as f: f.write(b"P6 %d %d 255\n" % (2 * w, h) + b"".join(colours[y * w * 3:(y + 1) * w * 3] + grey[y * w * 3:(y + 1) * w * 3] for y in range(h)))


if __name__ == "__main__": a = [int(v) for v in sys.argv[1:3]] or [0, 12]; sys.exit(main(*a, sys.argv[3] if len(sys.argv) > 3 else None))
