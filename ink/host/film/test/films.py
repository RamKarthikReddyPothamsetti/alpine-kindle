"""Makes the films of the tests: nothing is downloaded, and every machine makes the same ones. make(folder) returns {name: path}; what is there already is kept."""
import os, random, subprocess, sys

FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
PHOTO = "gradients=s={0}:n=6:speed=0.02:seed=7:r={1},format=gray,noise=alls=3:allf=t"                # soft, moving shades
SCENE = "[0:v]format=gray[a];[1:v]scale={0},format=gray[b];[a][b]blend=all_mode=softlight,vignette"        # shades with things in front of them


def slide(path, w, h, seed, ink, ground, lines=9, big=5):
    """A page with words of made-up letters, a line below the title, and a diagram."""
    r = random.Random(seed); px = bytearray([ground]) * (w * h)
    def fill(x, y, a, b):
        for j in range(max(0, y), min(h, y + b)): px[j * w + max(0, x):j * w + min(w, x + a)] = bytes([ink]) * max(0, min(w, x + a) - max(0, x))
    def words(x, y, s, end):
        while x < end:
            for _ in range(r.randint(2, 8)):
                if x >= end: break
                for gy in range(7):
                    for gx in range(5):
                        if r.random() < .42: fill(x + gx * s, y + gy * s, s, s)
                x += 6 * s
            x += 5 * s
    k = max(1, w * big // 1280)
    words(w // 12, h // 12, k + 1, w * 3 // 4); fill(w // 12, h // 12 + 10 * k, w * 5 // 6, k)
    for i in range(lines): words(w // 12, h // 4 + i * h // (lines + 4), max(1, k * 3 // 5), w // 2)
    for i in range(3): x = w * 5 // 8 + i * w // 10; fill(x, h * 2 // 3 - i * h // 9, w // 14, k); fill(x, h * 2 // 3 - i * h // 9, k, i * h // 9 + h // 12); fill(x + w // 14, h * 2 // 3 - i * h // 9, k, i * h // 9 + h // 12)
    with open(path, "wb") as f: f.write(b"P5 %d %d 255\n" % (w, h) + px)



def make(folder):
    os.makedirs(folder, exist_ok=True); at = lambda n: os.path.join(folder, n); films = {}
    x264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p"]; tone = ["-f", "lavfi", "-i", "sine=f=330:r=44100"]
    def film(name, *args, end=".mp4"):
        path = films[name] = at(name + end)
        if not os.path.exists(path): subprocess.run([*FF, *args, path + ".new" + end], check=True); os.replace(path + ".new" + end, path)
        return path
    def shades(name, size="1280x720", rate="24", seconds=6, extra="", more=(), sound=True, end=".mp4", out=None):
        filt = PHOTO.format(size, rate) + "[g];mandelbrot=s=640x360:r=%s:start_scale=.05:end_scale=.004,format=gray,scale=%s[m];[g][m]blend=all_mode=average%s" % (rate, size.replace("x", ":"), extra)
        return film(name, "-f", "lavfi", "-i", filt, *(tone if sound else []), "-t", str(seconds), *more, *(out or x264), end=end)
    def pages(name, ink, ground, rate="25", seconds=6, each=60, end=".mp4", n=2):
        for i in range(n):
            if not os.path.exists(at("%s%d.pgm" % (name, i))): slide(at("%s%d.pgm" % (name, i)), 1280, 720, i + len(name), ink, ground)
        return film(name, "-framerate", "1/%g" % each, "-start_number", "0", "-i", at(name + "%d.pgm"), *tone, "-t", str(seconds), "-vf", "tpad=stop_mode=clone:stop_duration=%d,fps=%s" % (seconds, rate), *x264, end=end)
    # speeds
    for r in ("5", "12", "24", "25", "30000/1001", "50", "60"): shades("speed-" + r.replace("/", "_"), rate=r)
    shades("speed-uneven", rate="30", extra=",select='lt(random(3),.5)'", more=["-fps_mode", "vfr"], end=".mkv")
    # shapes and sizes
    for name, size in (("4x3", "960x720"), ("16x9", "1280x720"), ("21x9", "1680x720"), ("upright", "720x1280"), ("square", "720x720"), ("tiny", "64x48"), ("odd", "426x238"), ("huge", "3840x2160")): shades("shape-" + name, size, seconds=5)
    shades("shape-wide-dots", "720x576", extra=",setsar=64/45", seconds=5)
    shades("shape-marked-turned", "1280x720", seconds=5); film("shape-turned", "-display_rotation", "90", "-i", at("shape-marked-turned.mp4"), "-c", "copy"); films.pop("shape-marked-turned")
    # bars
    shades("bars-above", "1280x544", extra=",pad=1280:720:0:88"); shades("bars-beside", "960x720", extra=",pad=1280:720:160:0"); shades("bars-none-dark", extra=",lutyuv=y=val*.16+16,crop=iw:ih*3/4,pad=1280:720:0:0:color=0x030303", rate="25")
    # contents
    pages("drawn-on-white", 20, 250); pages("drawn-on-black", 235, 14); pages("drawn-on-blue-board", 230, 48); pages("slides-a-minute", 30, 245, seconds=130); pages("slides-fast", 30, 245, each=.5, seconds=6, n=12)
    shades("content-cuts", extra=",negate=enable='lt(mod(t,.8),.4)'"); shades("content-fades", extra=",fade=in:0:60,fade=out:80:60", rate="24")
    shades("content-grain", extra=",noise=alls=28:allf=t"); shades("content-very-dark", extra=",lutyuv=y=val*.16+16"); shades("content-very-bright", extra=",lutyuv=y=val*.2+185")
    film("content-one-shade", "-f", "lavfi", "-i", "color=gray:s=1280x720:r=24", "-t", "4", *x264); film("content-black", "-f", "lavfi", "-i", "color=black:s=1280x720:r=24", "-t", "4", *x264)
    film("content-chart", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30", *tone, "-t", "6", *x264); shades("content-colour", extra=",format=yuv444p,geq=lum=lum(X\\,Y):cb=128+90*sin(X/90+T):cr=128+90*cos(Y/70-T)"); shades("content-interlaced", "720x576", rate="50", extra=",tinterlace=interleave_top,fieldorder=tff", out=["-c:v", "mpeg2video", "-q:v", "3", "-flags", "+ilme+ildct"], end=".mpg")
    # sound
    shades("sound-none", sound=False); shades("sound-short", more=["-af", "atrim=0:2"]); shades("sound-late", more=["-af", "adelay=1500"])
    film("sound-two", "-i", at("speed-24.mp4"), "-f", "lavfi", "-i", "sine=f=700", "-map", "0:v", "-map", "0:a", "-map", "1:a", "-c:v", "copy", "-shortest", "-disposition:a:0", "0", "-disposition:a:1", "default", end=".mkv")
    # length
    shades("length-1s", seconds=1); shades("length-5s", seconds=5); film("length-20s", "-stream_loop", "3", "-i", at("speed-24.mp4"), "-t", "20", "-c", "copy"); film("length-60s", "-stream_loop", "10", "-i", at("speed-24.mp4"), "-t", "60", "-c", "copy"); film("length-long", "-stream_loop", "2000", "-i", at("shape-tiny.mp4"), "-c", "copy")
    # subtitles
    with open(at("words.srt"), "w") as f: f.write("1\n00:00:01,000 --> 00:00:02,500\nThe first <i>words</i>\nin two lines\n\n2\n00:00:02,000 --> nonsense\nbroken\n\n3\n00:00:03,000 --> 00:00:04,000\nZwei &amp; drei: \u00e4\u00f6\n")
    film("words-inside", "-i", at("speed-24.mp4"), "-i", at("words.srt"), "-map", "0", "-map", "1", "-c:v", "copy", "-c:a", "copy", "-c:s", "srt", end=".mkv")
    shades("words-beside", seconds=5); open(at("words-beside.srt"), "w", encoding="utf-16").write(open(at("words.srt")).read())
    # damage
    def damaged(name, change, end=".mp4"):
        path = films[name] = at(name + end)
        if not os.path.exists(path): b = bytearray(open(at("whole.mkv" if end == ".mkv" else "speed-24.mp4"), "rb").read()); open(path, "wb").write(change(b))
    shades("whole", end=".mkv"); films.pop("whole")
    damaged("damage-ends-early", lambda b: b[:len(b) // 2], ".mkv")
    def holes(b):
        r = random.Random(3)
        for _ in range(60): i = r.randrange(len(b) // 6, len(b) - 400); b[i:i + 300] = r.randbytes(300)
        return b
    damaged("damage-holes", holes, ".mkv"); damaged("damage-no-end", lambda b: b[:len(b) * 3 // 4]); damaged("damage-empty", lambda b: b""); damaged("damage-noise", lambda b: random.Random(5).randbytes(90000))
    films["damage-words"] = at("words.srt"); film("damage-only-sound", *tone, "-t", "3", end=".m4a"); films["damage-gone"] = at("nowhere.mp4")
    return films


if __name__ == "__main__":
    for n, p in make(sys.argv[1]).items(): print("%-24s %s" % (n, p))
