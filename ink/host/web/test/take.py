"""Photographs the test pages: take.py PAGES OUT [name ...]. For each one the window at three places, with its parts, for dots to work on."""
import base64, os, shutil, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(here), here]
from chrome import Engine, Gone, No
from page import boxes_in, letters_in, pictures_in
import pages as made

W, H, NEVER = 1072, 1448, float("inf")

def go(tab, url):
    tab.open(url); end = time.time() + 20
    while (tab.loading or not tab.painted or tab.fresh) and time.time() < end:
        tab.chrome.turn(1)
        if tab.fresh: tab.fresh = False

def shot(tab, to): open(to, "wb").write(base64.b64decode(tab.call("Page.captureScreenshot", {"format": "png"})["data"]))

def one(tab, name, folder, out):
    """Three windows of a page. Gives how long each look took."""
    spent = []; go(tab, "file://%s/%s.html" % (folder, name))
    for k, place in enumerate((0, 300, 1000)):
        stand = tab.go(place); a = time.time(); high, colours, parts = tab.look((-NEVER, NEVER)); spent.append((time.time() - a, name))
        open("%s/%s-%d.ppm" % (out, name, k), "wb").write(b"P6 %d %d 255\n" % (W, high) + colours)
        with open("%s/%s-%d.parts" % (out, name, k), "w") as f:
            f.write("at %d\n" % stand.place)
            for l in letters_in(parts.letters, 0, 0, W, high): f.write("letters %d %d %d %d %d %d %d %d\n" % l)
            for p in pictures_in(parts.pictures, 0, 0, W, high): f.write("picture %d %d %d %d\n" % p[:4])
            for b in [(0, -stand.place, W, stand.rows)] + boxes_in(parts.boxes, 0, 0, W, high): f.write("box %d %d %d %d\n" % b)
    return spent

def main(folder, out, names):
    all_names = made.make(folder); names = names or all_names; os.makedirs(out, exist_ok=True); profile = tempfile.mkdtemp(); engine = Engine(profile, W, H, 2); tab, spent = engine.first, []
    try:
        for name, source in made.SHOTS: go(tab, "file://%s/%s.html" % (folder, source)); shot(tab, "%s/%s.png" % (folder, name))
        for name in names:
            try: spent += one(tab, name, folder, out)
            except (No, Gone) as e: print("%s: once more, because Chrome said: %s" % (name, e)); engine.end(); engine = Engine(profile, W, H, 2); tab = engine.first; spent += one(tab, name, folder, out)      # (now and then a page of Chrome ends by itself)
    finally: engine.end(); shutil.rmtree(profile, ignore_errors=True)
    spent.sort(reverse=True); print("%d windows; the slowest looks: %s" % (len(spent), ", ".join("%s %.0f ms" % (n, t * 1e3) for t, n in spent[:3])))

if __name__ == "__main__": main(os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:])
