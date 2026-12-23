"""Photographs the test pages: take.py PAGES OUT [name ...]. For each one the window at three places, with its parts, for dots to work on."""
import json, os, shutil, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(here), here]
from chrome import Chrome
from parts import parts, shot
import pages as made

W, H, Z = 536, 724, 2
def opened(c):
    t = [x for x in c.call("Target.getTargets")["targetInfos"] if x["type"] == "page"][0]["targetId"]
    p = c.call("Target.attachToTarget", {"targetId": t, "flatten": True})["sessionId"]
    c.call("Page.enable", page=p); c.call("Emulation.setDeviceMetricsOverride", {"width": W, "height": H, "deviceScaleFactor": Z, "mobile": False}, p)
    return p

def go(c, p, url):
    c.news.clear(); c.call("Page.navigate", {"url": url}, p); end = time.time() + 20
    while not any(m["method"] == "Page.loadEventFired" for m in c.news) and time.time() < end: c.turn(1)
    c.call("Runtime.evaluate", {"expression": "document.fonts.ready.then(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))", "awaitPromise": True}, p)

def main(folder, out, names):
    all_names = made.make(folder); names = names or all_names; os.makedirs(out, exist_ok=True)
    profile = tempfile.mkdtemp(); c = Chrome(profile, W, H, Z); spent = []
    try:
        p = opened(c)
        for name, source in (("shot", "table"), ("shot-night", "night")):
            go(c, p, "file://%s/%s.html" % (folder, source)); open("%s/%s.png" % (folder, name), "wb").write(shot(c, p))
        for name in names:
            go(c, p, "file://%s/%s.html" % (folder, name))
            for k, y in enumerate((0, 150, 500)):
                Y = round(c.call("Runtime.evaluate", {"expression": "scrollTo(0,%d);scrollY" % y}, p)["result"]["value"] * Z)    # in dots: at its end a page may stand on half a unit
                a = time.time(); png = shot(c, p); b = time.time(); letters, pictures, _ = parts(c, p); d = time.time(); spent.append((d - a, b - a, d - b, name))
                open("%s/%s-%d.png" % (out, name, k), "wb").write(png)
                near = lambda r: r[1] + r[3] > Y and r[1] < Y + H * Z
                with open("%s/%s-%d.parts" % (out, name, k), "w") as f:
                    f.write("at %d\n" % Y)
                    for r in filter(near, letters): f.write("letters %d %d %d %d %d %d %d %d\n" % (r[0], r[1] - Y, r[2] + 1, r[3] + 1, *(r[4] or (0, 0, 0)), r[5]))
                    for r in filter(near, pictures): f.write("picture %d %d %d %d\n" % (r[0], r[1] - Y, r[2], r[3]))
    finally: c.end(); shutil.rmtree(profile, ignore_errors=True)
    spent.sort(reverse=True); print("%d windows; worst: %s" % (len(spent), ", ".join("%s %.0f ms (picture %.0f, parts %.0f)" % (n, t * 1e3, s * 1e3, q * 1e3) for t, s, q, n in spent[:3])))

if __name__ == "__main__": main(os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:])
