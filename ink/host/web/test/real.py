"""Real websites as a second look, by hand: real.py OUT ADDRESS ... For each one what he would see on the Kindle, at the beginning and after three swipes, side by side in OUT; what stands on the glass has a red frame.
Chrome has no window and a throwaway profile; nothing is touched and nobody signs in."""
import os, re, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
from kindle import Pair

def glass(k, to):
    """What he sees as a picture, half as large."""
    k.picture(to + ".pbm"); frames = ["drawbox=%d:%d:%d:%d:red:6" % (l["x"], l["y"], l["w"], l["h"]) for l in k.layers]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", to + ".pbm", "-vf", ",".join(["format=rgb24", *frames, "scale=536:-1:flags=area", "pad=iw+8:ih+8:4:4:gray"]), to + ".png"], check=True); os.unlink(to + ".pbm")

out = sys.argv[1]; os.makedirs(out, exist_ok=True); pair = Pair(size=int(os.environ.get("SIZE", 200)), dark=int(os.environ.get("DARK", 0))); k = pair.kindle
try:
    pair.until(lambda: pair.web.page and pair.web.page.seen, 30); pair.calm()
    for url in sys.argv[2:]:
        name = re.sub(r"\W+", "-", url.split("//")[-1])[:40].strip("-"); n, e, t = len(k.log), k.edition, time.time(); k.met.clear(); k.go(url)
        first = pair.until(lambda: k.address != "" and any(l[1] == "rows" and l[2] == k.edition > e for l in k.log[n:]), 25)
        if first is None: print("%-40s nothing came. %s" % (name, " ".join(k.says)), flush=True); k.says.clear(); continue
        rest = pair.calm(12); glass(k, out + "/a"); rows = k.rows
        for _ in range(3): k.swipe(rest=.7)
        k.jump(k.place); again = pair.calm(12); glass(k, out + "/b")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out + "/a.png", "-i", out + "/b.png", "-filter_complex", "hstack", "%s/%s.png" % (out, name)], check=True)
        print("%-40s first rows %4.1f s, at rest %s, %6d rows (then %d), %2d editions, white %s, stands %s %s" % (name, first, "never" if rest is None or again is None else "%.1f s" % rest, rows, k.rows, k.edition - e, [w for w, _ in k.met],
            [(l["kind"], l["w"], l["h"]) for l in k.layers], " ".join(k.says + pair.notes)), flush=True); k.says.clear(); pair.notes.clear()
    for f in ("a.png", "b.png"): os.unlink(out + "/" + f)
finally: pair.end()
