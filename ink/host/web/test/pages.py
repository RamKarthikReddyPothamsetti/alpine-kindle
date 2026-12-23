"""Makes the pages of SITUATIONS.md 1 to 25: python3 pages.py FOLDER. Nothing in them comes from the net."""
import math, os, random, shutil, sys

WORDS = ("The harbour was quiet that morning and the boats lay still in the grey water while two men carried nets along the pier. A bell rang somewhere behind the "
         "warehouses. Nobody looked up. The ferry would not come before noon, and until then there was nothing to do but mend, paint, talk about the weather and wait. ").split()
def text(n, seed=1):
    k = seed * 7 % len(WORDS); return " ".join((WORDS * (n // len(WORDS) + 2))[k:k + n])
def paragraphs(n, words=60): return "".join("<p>%s</p>" % text(words, i + 1) for i in range(n))
def photo(name, style="width:100%"): return '<img src="photos/%s.jpg" style="%s">' % (name, style)
def svg(w, h, inner, style=""): return '<svg viewBox="0 0 %d %d" style="width:100%%;%s">%s</svg>' % (w, h, style, inner)
def line(points, colour, width): return '<polyline fill="none" stroke="%s" stroke-width="%s" points="%s"/>' % (colour, width, " ".join("%.1f,%.1f" % p for p in points))

def chart(ink="#333", grid="#e4e4e4"):
    r = random.Random(3); out = "".join('<line x1="40" x2="500" y1="%d" y2="%d" stroke="%s"/><text x="8" y="%d" font-size="11" fill="#888">%d</text>' % (y, y, grid, y + 4, 300 - y) for y in range(20, 281, 40))
    for colour, base in (("#1f77b4", 200), ("#ff7f0e", 150), ("#2ca02c", 90)):
        out += line([(40 + i * 11.5, base + 25 * math.sin(i / 4 + base) + r.uniform(-8, 8)) for i in range(41)], colour, 2)
    return svg(520, 300, out + '<line x1="40" x2="500" y1="280" y2="280" stroke="%s"/>' % ink)

def drawing(ink="#111", fill="#f6c453"):
    return svg(520, 340, '<circle cx="150" cy="150" r="90" fill="%s" stroke="%s" stroke-width="5"/><circle cx="120" cy="130" r="9" fill="%s"/><circle cx="180" cy="130" r="9" fill="%s"/>'
        '<path d="M105 180 Q150 220 195 180" fill="none" stroke="%s" stroke-width="5"/><rect x="290" y="90" width="170" height="130" rx="14" fill="#7fc4e8" stroke="%s" stroke-width="4"/>'
        '<path d="M290 90 L375 30 L460 90" fill="#e8604c" stroke="%s" stroke-width="4"/><text x="320" y="300" font-size="22" fill="%s">Home, sweet home</text>' % ((fill,) + (ink,) * 7))

CARDS = [("spring", "center"), ("tetons", "top"), ("earth", "center"), ("pearl", "top"), ("walk", "center"), ("spring", "left"), ("tetons", "bottom"), ("pearl", "center"), ("earth", "top"), ("spring", "right"), ("walk", "bottom"), ("tetons", "left")]
CODE = """def nearest(points, here):
    # the closest one wins
    best, far = None, 1e9
    for p in points:
        d = hypot(p.x - here.x, p.y - here.y)
        if d < far:
            best, far = p, d
    return best or "none"
"""
def coloured(code, dark):
    a, b, c = ("#c678dd", "#98c379", "#7f848e") if dark else ("#a626a4", "#50a14f", "#a0a1a7")
    out = []
    for l in code.split("\n"):
        if l.strip().startswith("#"): out.append('<span style="color:%s">%s</span>' % (c, l)); continue
        for w in ("def", "for", "in", "if", "return", "or"): l = l.replace(w + " ", '<b style="font-weight:500;color:%s">%s</b> ' % (a, w))
        out.append(l.replace('"none"', '<span style="color:%s">"none"</span>' % b))
    return "<pre>%s</pre>" % "\n".join(out)

def world(seed=5):
    r = random.Random(seed); out = '<rect width="520" height="420" fill="#aadaff"/><path d="M0 0H520V300Q400 330 300 290T120 330T0 300Z" fill="#f2efe9"/><path d="M60 60Q130 30 180 80T160 180T50 150Z" fill="#c8e6b9"/>'
    for i in range(16): x, y = r.uniform(0, 520), r.uniform(0, 280); out += line([(x, y), (x + r.uniform(-200, 200), y + r.uniform(-150, 150))], "#ffffff", 7) + line([(x, y), (x + r.uniform(-60, 60), y + r.uniform(-60, 60))], "#dadada", 1.5)
    out += line([(0, 200), (180, 170), (330, 220), (520, 120)], "#fcd676", 9)
    for i, n in enumerate(("Old Town", "Market Street", "Harbour", "Station", "Mill Lane")): out += '<text x="%d" y="%d" font-size="13" fill="#555" stroke="#fff" stroke-width="3" paint-order="stroke">%s</text>' % (40 + i * 90, 60 + i * 47, n)
    return svg(520, 420, out)

def pages():
    yield "article", "", "<h1>The ferry at noon</h1><p style='color:#666'>By nobody, 3 minutes</p>" + paragraphs(9)
    yield "grey", "background:#f2f2f0;color:#8a8a8a", "<h2 style='color:#777'>Quiet colours</h2>" + paragraphs(5) + "<p style='color:#b5b5b5'>%s</p>" % text(40) + "<p style='color:#6b7280'>%s</p>" % text(60)
    yield "night", "background:#0d1117;color:#e6edf3", "<h1>At night</h1>" + paragraphs(4) + "<p style='color:#7d8590'>%s</p><p><a href='#' style='color:#4493f8'>a link in blue</a> %s</p>" % (text(50), text(30)) + "<div style='background:#161b22;border:1px solid #30363d;border-radius:6px;padding:16px'>%s</div>" % text(40)
    yield "boxes", "", "<h2>Coloured boxes</h2>" + "".join("<div style='background:%s;color:%s;padding:14px 18px;margin:10px 0;border-radius:8px'>%s</div>" % (b, f, text(22, i)) for i, (b, f) in enumerate(
        [("#1d4ed8", "#fff"), ("#dc2626", "#fee2e2"), ("#16a34a", "#052e16"), ("#fde047", "#713f12"), ("#fce7f3", "#be185d"), ("#ef4444", "#22c55e"), ("#111", "#fff"), ("#e5e7eb", "#6b7280"), ("#7c3aed", "#ddd6fe")])) + \
        "<p>" + " ".join("<span style='background:%s;color:%s;padding:3px 9px;border-radius:99px;font-size:12px'>%s</span>" % t for t in (("#dbeafe", "#1e40af", "new"), ("#16a34a", "#fff", "open"), ("#6b7280", "#fff", "draft"), ("#fef3c7", "#92400e", "waiting"), ("#000", "#fff", "OK"))) + \
        "</p><p><button style='background:#2563eb;color:#fff;border:0;padding:12px 22px;border-radius:6px;font-size:16px'>Sign up</button> <button style='background:#fff;border:1px solid #ccc;padding:12px 22px;border-radius:6px;font-size:16px'>Cancel</button></p>"
    yield "over-photo", "margin:0", "<div style='background:url(photos/tetons.jpg) center/cover;height:420px;display:flex;flex-direction:column;justify-content:flex-end;padding:22px;color:#fff'><h1 style='margin:0'>Into the valley</h1><p>%s</p></div>" % text(22) + "<div style='background:linear-gradient(#0008,#0008),url(photos/spring.jpg) center/cover;height:300px;padding:22px;color:#fff'><h2>Hot springs</h2><p>%s</p></div>" % text(40) + "<div style='padding:20px'>%s</div>" % paragraphs(3)
    yield "sky", "", photo("spring") + "<p>%s</p>" % text(40) + photo("tetons") + paragraphs(2)
    yield "dark-photo", "", photo("earth") + "<p>%s</p>" % text(30) + photo("walk") + paragraphs(1)
    yield "grey-photo", "", "<h2>In black and white</h2>" + photo("tetons") + "<p>%s</p>" % text(30) + photo("pearl", "width:60%;filter:grayscale(1)")
    yield "grid", "margin:8px", "<div style='display:grid;grid-template-columns:repeat(3,1fr);gap:6px'>%s</div>" % "".join("<div>%s<small>%s</small></div>" % (photo(n, "width:100%%;aspect-ratio:1;object-fit:cover;object-position:%s" % p), text(4, i)) for i, (n, p) in enumerate(CARDS))
    yield "drawing", "", drawing() + paragraphs(3)
    yield "drawing-night", "background:#1b1b1f;color:#ddd", drawing("#eee", "#5b4a12") + paragraphs(3)
    yield "see-through", "background:#fdf6e3", drawing() + "<div style='background:#073642;color:#eee;padding:10px'>%s</div>" % drawing("#eee", "none") + paragraphs(1)
    yield "chart", "", "<h3>Boats per day</h3>" + chart() + "<p>%s</p>" % text(30) + "<div style='background:#0b1020;padding:8px'>%s</div>" % chart("#ccc", "#26304a")
    yield "screenshot", "", "<p>%s</p>" % text(25) + "<img src='shot.png' style='width:100%;border:1px solid #ddd;border-radius:6px'>" + "<p>%s</p>" % text(25) + "<img src='shot-night.png' style='width:100%'>" + paragraphs(1) + "<img src='shot-map.png' style='width:83%'>"
    yield "code", "", "<p>%s</p>" % text(20) + "<div style='background:#fafafa;border:1px solid #eee;padding:2px 14px;font-size:13px'>%s</div>" % coloured(CODE, 0) + "<p>%s</p>" % text(20) + "<div style='background:#282c34;color:#abb2bf;padding:2px 14px;border-radius:8px;font-size:13px'>%s</div>" % coloured(CODE, 1) + "<p>A <code style='background:#eff1f3;padding:2px 5px;border-radius:4px;font-size:14px'>word</code> of code in a line, %s</p>" % text(30)
    yield "table", "", "<style>table{border-collapse:collapse;width:100%%;font-size:14px}td,th{border-bottom:1px solid #e5e5e5;padding:8px;text-align:left}.b td{border:1px solid #d0d7de}.b tr:nth-child(2n){background:#f6f8fa}</style><table><tr><th>Boat</th><th>Leaves</th><th>Seats</th></tr>%s</table><br><table class=b>%s</table>" % (
        "".join("<tr><td>%s</td><td>%d:%02d</td><td>%d</td></tr>" % (text(2, i), 6 + i, i * 7 % 60, 20 + i * 13) for i in range(8)), "".join("<tr><td>%s</td><td>%s</td><td>%d</td></tr>" % (text(1, i), text(3, i + 2), i * i) for i in range(9)))
    yield "formulas", "", "<p>%s</p>" % text(20) + "<math display=block style='font-size:24px'><mi>x</mi><mo>=</mo><mfrac><mrow><mo>-</mo><mi>b</mi><mo>±</mo><msqrt><msup><mi>b</mi><mn>2</mn></msup><mo>-</mo><mn>4</mn><mi>a</mi><mi>c</mi></msqrt></mrow><mrow><mn>2</mn><mi>a</mi></mrow></mfrac></math>" + "<math display=block style='font-size:22px'><msubsup><mo>∫</mo><mn>0</mn><mi>∞</mi></msubsup><msup><mi>e</mi><mrow><mo>-</mo><msup><mi>x</mi><mn>2</mn></msup></mrow></msup><mi>d</mi><mi>x</mi><mo>=</mo><mfrac><msqrt><mi>π</mi></msqrt><mn>2</mn></mfrac></math>" + paragraphs(4)
    yield "map", "margin:0", world() + "<div style='padding:12px'>%s</div>" % paragraphs(1) + world(9)
    yield "gradient", "background:linear-gradient(160deg,#fbc2eb,#a6c1ee 60%,#fdfbfb);min-height:1448px", "<h1>Over a gradient</h1>" + paragraphs(4) + "<div style='background:#fffc;border-radius:16px;padding:18px'>%s</div>" % text(40) + "<h2 style='color:#fff'>White on colour</h2><p style='color:#fff'>%s</p>" % text(30)
    yield "pattern", "background:#fff radial-gradient(#ddd 1px,transparent 1.5px) 0 0/16px 16px", "<h1>Over a pattern</h1>" + paragraphs(4) + "<div style='background:repeating-linear-gradient(45deg,#fff,#fff 10px,#f3f3f3 10px,#f3f3f3 20px);padding:16px'>%s</div>" % text(50)
    r = random.Random(8); snow = "".join("<i style='position:fixed;left:%d%%;top:%d%%;width:%dpx;height:%dpx;border-radius:50%%;background:#9ab'></i>" % (r.uniform(0, 99), r.uniform(0, 99), d, d) for d in [r.choice((3, 5, 7)) for _ in range(60)])
    yield "snow", "", snow + "<canvas id=c width=1072 height=1448 style='position:fixed;left:0;top:0;width:100vw;height:100vh;pointer-events:none'></canvas><h1>It snows</h1>" + paragraphs(5) + photo("spring") + "<script>c=document.getElementById('c').getContext('2d');c.fillStyle='#b8c4d0';for(i=0;i<70;i++){c.beginPath();c.arc(i*197%1072,i*331%1448,3+i%6,0,7);c.fill()}</script>"
    yield "sizes", "", "".join("<div style='font-size:%dpx;line-height:1.25'>%s</div>" % (s, text(n, s)) for s, n in ((9, 50), (11, 40), (13, 30), (16, 20), (22, 12), (36, 6), (64, 3), (110, 1), (220, 1))) + "<p style='font-size:90px;font-weight:900;color:#e11;margin:0'>BOLD</p><p style='font-weight:100;font-size:30px'>%s</p>" % text(8)
    yield "scripts", "", "<p lang=hi>सुबह बंदरगाह शांत था और नावें धूसर पानी में स्थिर खड़ी थीं। दो आदमी घाट पर जाल ले जा रहे थे।</p><p lang=te>ఆ ఉదయం ఓడరేవు నిశ్శబ్దంగా ఉంది, పడవలు బూడిద రంగు నీటిలో కదలకుండా ఉన్నాయి.</p><p lang=zh>那天早晨港口很安静，船静静地停在灰色的水面上，两个人沿着码头搬运渔网。</p><p lang=ja>その朝、港は静かで、船は灰色の水に浮かんでいた。</p><p dir=rtl lang=ar>كان الميناء هادئًا ذلك الصباح، والقوارب ساكنة في الماء الرمادي.</p><p lang=ko>그날 아침 항구는 조용했다.</p><p lang=ru>В то утро гавань была тихой.</p>" * 2
    yield "signs", "", "<p style='font-size:22px'>😀 🎉 ❤️ 👍 🚢 🌍 ☀️ ⚓ 🔥 ✅</p><p>In a line 😀 with words 👍🏽 and flags 🇮🇳 too.</p><p style='font-size:60px;margin:0'>🐟🦉</p><p>★★★☆☆ ← → ↑ ↓ ⌘ ⌥ ✓ ✗ • ◦ ‣ © ™ ½ ₹</p><p>%s</p>" % "".join(
        svg(24, 24, "<path d='%s' fill='none' stroke='%s' stroke-width='2'/>" % (d, c), "width:24px;margin-right:12px") for c in ("#555", "#999", "#ccc") for d in ("M4 6h16M4 12h16M4 18h16", "M12 5v14M5 12h14", "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5", "M4 12l6 6L20 6")) + paragraphs(2)
    yield "halves", "margin:0", "<div style='display:grid;grid-template-columns:1fr 1fr'><div style='background:#000;color:#fff;padding:16px;min-height:600px'>%s</div><div style='padding:16px'>%s</div></div><div style='background:#222;color:#aaa;padding:20px'>%s%s</div>" % (paragraphs(2, 40), paragraphs(2, 40), paragraphs(2), photo("pearl", "width:50%"))
    yield "frames", "padding:0;background:linear-gradient(#cfe3d6,#b9b3d9)", "<div style='display:grid;grid-template-columns:1fr 1fr;gap:13px;padding:13px'>%s</div>" % "".join("<div style='background:%s;border:2px solid #666;padding:14px'>%s</div>" % (c, photo(n, "width:100%;height:330px;object-fit:cover")) for n, c in
        (("tetons", "#d8c7a1"), ("spring", "#8fa3b8"), ("earth", "#51606e"), ("walk", "#e8e1cf"), ("pearl", "#a6b89b"), ("tetons", "#c9a3a3"))) + "<div style='padding:13px'>%s</div>" % "".join("<p><input style='width:%dpx;font-size:17px;padding:8px;color:%s;background:%s' %s='%s'></p>" % (w, c, g, how, text(n, n)) for w, c, g, how, n in
        ((250, "#aaa", "#fff", "value", 4), (330, "#fff", "#4867ea", "value", 5), (300, "#222", "#fff", "placeholder", 5), (280, "#fff", "#111", "placeholder", 4)))

FRAME = "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>%s</title><style>body{font:17px/1.55 -apple-system,'Noto Sans',sans-serif;margin:0;padding:18px;color:#1c1c1c;background:#fff}img{display:block}p{margin:14px 0}pre{line-height:1.45}</style><body style=\"%s\">%s"
SHOTS = (("shot", "table"), ("shot-night", "night"), ("shot-map", "map"))      # pictures of our own pages, for "screenshot": (name, page)
def make(folder):
    here = os.path.dirname(os.path.abspath(__file__)); shutil.copytree(os.path.join(here, "pages/photos"), os.path.join(folder, "photos"), dirs_exist_ok=True); names = []
    for name, style, body in pages():
        with open(os.path.join(folder, name + ".html"), "w") as f: f.write(FRAME % (name, style, body))
        names.append(name)
    return names

if __name__ == "__main__": print(len(make(sys.argv[1])), "pages")
