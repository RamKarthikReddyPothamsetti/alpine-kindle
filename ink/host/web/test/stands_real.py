"""Which things stay on the glass, on real websites: stands_real.py OUT ADDRESS ... A second look by hand: they are drawn into the picture as red frames."""
import os, re, shutil, subprocess, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(here), here]
from chrome import Chrome, No
from parts import parts, shot, stands
from take import opened, W, H, Z
out = sys.argv[1]; os.makedirs(out, exist_ok=True); profile = tempfile.mkdtemp(); c = Chrome(profile, W, H, Z)
try:
    p = opened(c); goes = lambda y: round(c.call("Runtime.evaluate", {"expression": "scrollTo(0,%d);scrollY" % y}, p)["result"]["value"] * Z)
    for url in sys.argv[2:]:
        name = re.sub(r"\W+", "-", url.split("//")[1])[:28].strip("-"); c.news.clear()
        try:
            c.call("Page.navigate", {"url": url}, p, 25); end = time.time() + 12
            while not any(m["method"] == "Page.loadEventFired" for m in c.news) and time.time() < end: c.turn(1)
            end = time.time() + 2.5
            while time.time() < end: c.turn(.2)
            a = goes(600); time.sleep(.6); before = parts(c, p); b = goes(1000); time.sleep(.6); now = parts(c, p); t = time.time(); found = stands(before, now, b - a, W * Z, H * Z, b); t = time.time() - t
            open(out + "/w.png", "wb").write(shot(c, p))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out + "/w.png", "-vf", ",".join(["drawbox=%d:%d:%d:%d:red:8" % (x, y, u - x, v - y) for x, y, u, v in found] + ["scale=300:-1,pad=iw+6:ih+6:3:3:gray"]), out + "/" + name + ".jpg"])
            print("%-30s %4.1f ms %5d boxes: %s" % (name, t * 1e3, len(now.boxes), " ".join("%d,%d-%d,%d" % f for f in found)))
        except No as e: print(name, e)
finally: c.end(); shutil.rmtree(profile, ignore_errors=True)
