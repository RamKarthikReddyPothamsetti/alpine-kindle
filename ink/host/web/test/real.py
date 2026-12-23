"""Real websites as a second look, by hand: real.py OUT ADDRESS ... Windowless, with a throwaway profile; nothing is clicked."""
import os, re, shutil, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(here), here]
from chrome import Chrome, Gone, No
from parts import parts, shot
from take import opened, W, H, Z
out = sys.argv[1]; os.makedirs(out, exist_ok=True); profile = tempfile.mkdtemp(); c = Chrome(profile, W, H, Z)
try:
    p = opened(c)
    for url in sys.argv[2:]:
        name = re.sub(r"\W+", "-", url.split("//")[1])[:28].strip("-"); c.news.clear()
        try:
            c.call("Page.navigate", {"url": url}, p, 25); end = time.time() + 12
            while not any(m["method"] == "Page.loadEventFired" for m in c.news) and time.time() < end: c.turn(1)
            end = time.time() + 2.5
            while time.time() < end: c.turn(.2)
            for k, y in enumerate((0, 1100)):
                Y = round(c.call("Runtime.evaluate", {"expression": "scrollTo(0,%d);scrollY" % y}, p)["result"]["value"] * Z); time.sleep(.6)
                a = time.time(); png = shot(c, p); b = time.time(); letters, pictures, _ = parts(c, p); d = time.time()
                open("%s/%s-%d.png" % (out, name, k), "wb").write(png)
                near = lambda r: r[1] + r[3] > Y and r[1] < Y + H * Z
                with open("%s/%s-%d.parts" % (out, name, k), "w") as f:
                    f.write("at %d\n" % Y)
                    for r in filter(near, letters): f.write("letters %d %d %d %d %d %d %d %d\n" % (r[0], r[1] - Y, r[2] + 1, r[3] + 1, *(r[4] or (0, 0, 0)), r[5]))
                    for r in filter(near, pictures): f.write("picture %d %d %d %d\n" % (r[0], r[1] - Y, r[2], r[3]))
                print("%-30s %d  picture %4.0f ms, parts %4.0f ms, %d lines, %d pictures" % (name, k, (b - a) * 1e3, (d - b) * 1e3, len(letters), len(pictures)))
        except No as e: print(name, e)
except Gone as e: print("Chrome:", e)
finally: c.end(); shutil.rmtree(profile, ignore_errors=True)
