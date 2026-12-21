#!/usr/bin/env python3
"""Self-contained checks for lecture.py; makes its own videos with ffmpeg."""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
LECTURE = os.path.join(ROOT, "lecture.py")
TMP = os.path.join(ROOT, ".tmp")
WORK = None
CHECKS = 0
FAILS = 0


def check(cond, msg):
    global CHECKS, FAILS
    CHECKS += 1
    if not cond:
        FAILS += 1
        print("FAIL:", msg)


def write_video(path, w, h, fps, nframes, frame_fn, vf=None, x264=None):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
           "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "25"]
    if x264:
        cmd += x264
    cmd.append(path)
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(nframes):
            p.stdin.write(frame_fn(i, i / float(fps)))
    finally:
        p.stdin.close()
        rc = p.wait()
    if rc != 0:
        raise RuntimeError("ffmpeg failed making " + path)


def slide(kind, w=320, h=180):
    img = bytearray([250] * (w * h))
    if kind == 1:
        for y in range(20, min(80, h)):
            for x in range(20, min(300, w)):
                img[y * w + x] = 30
    elif kind == 2:
        img = bytearray([30] * (w * h))
        for y in range(20, min(160, h)):
            for x in range(20, min(300, w)):
                if x % 50 < 25 and y % 40 < 20:
                    img[y * w + x] = 220
    else:
        img = bytearray([120] * (w * h))
        for y in range(50, min(130, h)):
            for x in range(40, min(250, w)):
                img[y * w + x] = 240
    return bytes(img)


def make_plain(path, w=320, h=180, fps=25, dur=8.0, changes=(2.6, 5.4)):
    a, b, c = slide(1, w, h), slide(2, w, h), slide(3, w, h)

    def fr(i, t):
        k = a if t < changes[0] else (b if t < changes[1] else c)
        return k
    write_video(path, w, h, fps, int(round(fps * dur)), fr)


def make_build(path):
    w, h, fps = 320, 180, 25

    def base():
        img = bytearray([255] * (w * h))
        for y in range(10, 30):
            for x in range(20, 200):
                img[y * w + x] = 20
        return img

    def addlines(img, n):
        for k in range(n):
            y0 = 50 + k * 35
            for y in range(y0, y0 + 12):
                for x in range(30, 300):
                    img[y * w + x] = 0
            for y in range(y0 + 2, y0 + 10):
                for x in range(15, 23):
                    img[y * w + x] = 0

    stages = []
    for n in range(4):
        img = base()
        addlines(img, n)
        stages.append(bytes(img))

    def fr(i, t):
        n = 0 if t < 2 else (1 if t < 4 else (2 if t < 6 else 3))
        return stages[n]
    write_video(path, w, h, fps, 10 * fps, fr)


def make_cam(path):
    w, h, fps = 320, 180, 25
    slides = [slide(1, w, h), slide(2, w, h), slide(3, w, h)]

    def box(t):
        cw, ch = 110, 80
        bx = bytearray(cw * ch)
        for y in range(ch):
            for x in range(cw):
                v = (((x + int(t * 90)) // 8) + ((y + int(t * 60)) // 8)) % 2
                bx[y * cw + x] = 230 if v else 20
        return bx

    def fr(i, t):
        img = bytearray(slides[0 if t < 3 else (1 if t < 6 else 2)])
        bx = box(t)
        for y in range(80):
            img[y * w + w - 110:y * w + w] = bx[y * 110:(y + 1) * 110]
        return bytes(img)
    write_video(path, w, h, fps, 10 * fps, fr)


def make_pointer(path):
    w, h, fps = 320, 180, 25
    s1, s2 = slide(1, w, h), slide(2, w, h)

    def fr(i, t):
        img = bytearray(s1 if t < 4 else s2)
        cx = int(40 + (w - 100) * (0.5 + 0.5 * math.sin(t * 2.0)))
        cy = int(100 + (h - 130) * (0.5 + 0.5 * math.cos(t * 1.7)))
        for dy in range(11):
            for dx in range(min(7, dy + 1)):
                x, y = cx + dx, cy + dy
                if 0 <= x < w and 0 <= y < h:
                    img[y * w + x] = 0
        return bytes(img)
    write_video(path, w, h, fps, 9 * fps, fr)


def make_noise(path):
    w, h, fps = 320, 180, 25
    s1, s2 = slide(1, w, h), slide(2, w, h)
    write_video(path, w, h, fps, 9 * fps, lambda i, t: s1 if t < 4 else s2,
                vf="noise=alls=18:allf=t", x264=["-crf", "35"])


def make_fade(path):
    w, h, fps = 320, 180, 25
    a, b = bytearray(slide(2, w, h)), bytearray(slide(3, w, h))

    def fr(i, t):
        if t < 3:
            return bytes(a)
        if t < 6:
            k = (t - 3.0) / 3.0
            return bytes(int(a[j] * (1 - k) + b[j] * k) for j in range(w * h))
        return bytes(b)
    write_video(path, w, h, fps, 9 * fps, fr)


def make_back(path):
    w, h, fps = 320, 180, 25
    a, b = slide(1, w, h), slide(2, w, h)
    write_video(path, w, h, fps, 10 * fps,
                lambda i, t: a if (t < 3 or t >= 6) else b)


def make_motion(path):
    w, h, fps = 320, 180, 25
    a, b = slide(1, w, h), slide(2, w, h)

    def moving(t):
        img = bytearray(w * h)
        for y in range(h):
            for x in range(w):
                v = (((x + int(t * 70)) // 10) + ((y + int(t * 45)) // 10)) % 2
                img[y * w + x] = 200 if v else 30
        return bytes(img)

    def fr(i, t):
        if t < 3:
            return a
        if t < 7:
            return moving(t)
        return b
    write_video(path, w, h, fps, 10 * fps, fr)


def make_vfr(path):
    w, h = 320, 180
    src = os.path.join(WORK, "vfr_src.mp4")
    frames = [slide(1, w, h) if i < 50 else (slide(2, w, h) if i < 90 else slide(3, w, h))
              for i in range(150)]
    write_video(src, w, h, 25, 150, lambda i, t: frames[i])
    expr = "if(lt(N,50),N/25,if(lt(N,90),2+(N-50)/10,6+(N-90)/30))/TB"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", f"setpts='{expr}'",
                    "-fps_mode", "vfr", "-c:v", "libx264", "-crf", "18", "-pix_fmt",
                    "yuv420p", "-video_track_timescale", "90000", path], check=True)


def make_static10(path):
    w, h, fps = 320, 180, 25
    s = slide(3, w, h)
    write_video(path, w, h, fps, 10 * fps, lambda i, t: s)


def make_audio(path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=1", "-c:a", "aac", path], check=True)


def run_lecture(video, outdir, width=None, height=None):
    cmd = [sys.executable, LECTURE, video, outdir]
    if width is not None:
        cmd += ["--width", str(width)]
    if height is not None:
        cmd += ["--height", str(height)]
    return subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=70)


def load_json(outdir):
    with open(os.path.join(outdir, "slides.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def read_png(path):
    d = open(path, "rb").read()
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not png")
    pos = 8
    w = h = depth = ctype = None
    idat = b""
    while pos < len(d):
        ln = struct.unpack(">I", d[pos:pos + 4])[0]
        tag = d[pos + 4:pos + 8]
        pl = d[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", pl[:10])
        elif tag == b"IDAT":
            idat += pl
    raw = zlib.decompress(idat)
    rows = [raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(h)]
    return w, h, depth, ctype, rows


def content_box(rows, w, h):
    top = None
    bot = None
    for y in range(h):
        if any(rows[y]):
            if top is None:
                top = y
            bot = y
    left = None
    right = None
    for x in range(w):
        found = False
        for y in range(top, bot + 1):
            if rows[y][x]:
                found = True
                break
        if found:
            if left is None:
                left = x
            right = x
    return left, top, right, bot


def check_times(slides, expected, label):
    check(len(slides) == len(expected), f"{label}: expected {len(expected)} slides, got {len(slides)}")
    for i, s in enumerate(slides):
        check(s.get("n") == i + 1, f"{label}: slide n {i + 1}")
        if i < len(expected):
            check(abs(s["start"] - expected[i]) <= 0.6,
                  f"{label}: slide {i + 1} start {s['start']} vs {expected[i]}")
        if i + 1 < len(expected):
            check(abs(s["end"] - expected[i + 1]) <= 0.6,
                  f"{label}: slide {i + 1} end {s['end']} vs {expected[i + 1]}")


def check_slides_ready(d, outdir, label, expected_total=None):
    check(isinstance(d.get("slides"), list) and len(d["slides"]) > 0, f"{label}: slides list")
    check(d.get("video") == label + ".mp4", f"{label}: video name")
    if expected_total is not None:
        check(abs(d.get("seconds", -1) - expected_total) <= 0.3,
              f"{label}: seconds {d.get('seconds')} vs {expected_total}")
    for s in d["slides"]:
        p = os.path.join(outdir, s["file"])
        check(os.path.isfile(p), f"{label}: file {s['file']} exists")
        check(isinstance(s.get("text"), str), f"{label}: text is string")
        check(s["end"] >= s["start"], f"{label}: end >= start")


def test_plain():
    v = os.path.join(WORK, "plain.mp4")
    make_plain(v)
    out = os.path.join(WORK, "out_plain")
    check(not os.path.exists(out), "plain: outdir starts missing")
    r = run_lecture(v, out)
    check(r.returncode == 0, "plain: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_slides_ready(d, out, "plain", 8.0)
    check_times(d["slides"], [0.0, 2.6, 5.4], "plain")
    for s in d["slides"]:
        check(s["text"] == "", "plain: no subtitle gives empty text")
    w, h, depth, ctype, rows = read_png(os.path.join(out, "0001.png"))
    check((w, h) == (1072, 1408), f"plain: default PNG size {w}x{h}")
    check((depth, ctype) == (8, 0), "plain: 8-bit grey colour type 0")
    vals = set()
    for row in rows:
        vals.update(row)
    check(len(vals) <= 16 and all(v % 17 == 0 for v in vals), "plain: 16 levels of grey")
    l, t, r2, b = content_box([bytes(row) for row in rows], w, h)
    check(abs((r2 - l + 1) - 1072) <= 2, "plain: 16:9 fills width")
    ch = b - t + 1
    check(abs(ch - 603) <= 3, f"plain: 16:9 fitted height {ch} near 603")
    check(abs((r2 - l + 1) / float(ch) - 16.0 / 9.0) < 0.03, "plain: 16:9 shape kept")
    # explicit width/height options
    out2 = os.path.join(WORK, "out_plain_small")
    r2 = run_lecture(v, out2, 300, 400)
    check(r2.returncode == 0, "plain: custom size exit 0")
    d2 = load_json(out2)
    w2, h2, depth2, ctype2, _ = read_png(os.path.join(out2, d2["slides"][0]["file"]))
    check((w2, h2) == (300, 400) and (depth2, ctype2) == (8, 0), "plain: custom PNG size")


def test_build():
    v = os.path.join(WORK, "build.mp4")
    make_build(v)
    out = os.path.join(WORK, "out_build")
    os.makedirs(out)
    with open(os.path.join(out, "keep.txt"), "w") as f:
        f.write("not ours")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "build: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0], "build")
    check(d["slides"][0]["end"] == 10.0, "build: covers whole clip")
    check(os.path.isfile(os.path.join(out, "keep.txt")) and
          open(os.path.join(out, "keep.txt")).read() == "not ours",
          "build: unrelated file kept")
    w, h, depth, ctype, rows = read_png(os.path.join(out, d["slides"][0]["file"]))
    dark_rows = [sum(1 for v in row if v < 100) for row in rows]
    bands = 0
    inband = False
    for c in dark_rows:
        if c > 60 and not inband:
            bands += 1
            inband = True
        elif c <= 60:
            inband = False
    check(bands >= 4, f"build: final picture contains added lines ({bands} bands)")


def test_camera():
    v = os.path.join(WORK, "cam.mp4")
    make_cam(v)
    out = os.path.join(WORK, "out_cam")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "cam: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 3.0, 6.0], "cam")
    check(len({s["file"] for s in d["slides"]}) == 3, "cam: three different files")


def test_pointer():
    v = os.path.join(WORK, "ptr.mp4")
    make_pointer(v)
    out = os.path.join(WORK, "out_ptr")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "pointer: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 4.0], "pointer")


def test_noise():
    v = os.path.join(WORK, "noise.mp4")
    make_noise(v)
    out = os.path.join(WORK, "out_noise")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "noise: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 4.0], "noise")


def test_fade():
    v = os.path.join(WORK, "fade.mp4")
    make_fade(v)
    out = os.path.join(WORK, "out_fade")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "fade: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0], "fade")
    check(d["slides"][0]["end"] == 9.0, "fade: goes to end")


def test_back():
    v = os.path.join(WORK, "back.mp4")
    make_back(v)
    out = os.path.join(WORK, "out_back")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "back: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 3.0, 6.0], "back")
    files = [s["file"] for s in d["slides"]]
    check(len(files) == 3 and files[0] == files[2] and files[0] != files[1],
          "back: earlier slide reuses same file")
    pngs = sorted(x for x in os.listdir(out) if x.endswith(".png"))
    check(len(pngs) == 2, f"back: only two picture files ({pngs})")


def test_motion():
    v = os.path.join(WORK, "motion.mp4")
    make_motion(v)
    out = os.path.join(WORK, "out_motion")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "motion: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 3.0, 7.0], "motion")
    files = [s["file"] for s in d["slides"]]
    check(len(set(files)) == 3, "motion: three different files")
    blobs = [open(os.path.join(out, f), "rb").read() for f in files]
    check(blobs[0] != blobs[1] and blobs[1] != blobs[2], "motion: speaker stretch is its own picture")


def test_four3():
    v = os.path.join(WORK, "four3.mp4")
    make_plain(v, w=320, h=240, fps=25, dur=8.0, changes=(3.0, 5.5))
    out = os.path.join(WORK, "out_four3")
    r = run_lecture(v, out)
    check(r.returncode == 0, "four3: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 3.0, 5.5], "four3")
    w, h, depth, ctype, rows = read_png(os.path.join(out, d["slides"][0]["file"]))
    check((w, h) == (1072, 1408) and (depth, ctype) == (8, 0), "four3: default PNG size")
    l, t, r2, b = content_box([bytes(row) for row in rows], w, h)
    ch = b - t + 1
    check(abs(ch - 804) <= 3, f"four3: fitted height {ch} near 804")
    check(abs((r2 - l + 1) / float(ch) - 4.0 / 3.0) < 0.03, "four3: 4:3 shape kept")


def test_vfr():
    v = os.path.join(WORK, "vfr.mp4")
    make_vfr(v)
    out = os.path.join(WORK, "out_vfr")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "vfr: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0, 2.0, 6.0], "vfr")
    check(abs(d["slides"][-1]["end"] - d["seconds"]) < 0.05, "vfr: last slide ends at total")


def test_static10():
    v = os.path.join(WORK, "static10.mp4")
    make_static10(v)
    out = os.path.join(WORK, "out_static10")
    r = run_lecture(v, out, 268, 352)
    check(r.returncode == 0, "static10: exit 0 " + r.stderr.decode())
    d = load_json(out)
    check_times(d["slides"], [0.0], "static10")
    check(d["slides"][0]["end"] == 10.0, "static10: ends at 10 s")


def test_subtitles():
    src = os.path.join(WORK, "plain.mp4")
    v1 = os.path.join(WORK, "subs_srt.mp4")
    shutil.copyfile(src, v1)
    with open(os.path.join(WORK, "subs_srt.srt"), "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,000 --> 00:00:01,500\nFirst <b>thing</b>\n\n"
                "2\n00:00:02,000 --> 00:00:03,000\nAcross cut\n\n"
                "3\n00:00:03,100 --> 00:00:05,000\nSecond cue\n\n"
                "4\n00:00:05,500 --> 00:00:07,500\nLast cue\n")
    out = os.path.join(WORK, "out_srt")
    r = run_lecture(v1, out, 268, 352)
    check(r.returncode == 0, "subtitles srt: exit 0 " + r.stderr.decode())
    d = load_json(out)
    texts = [s["text"] for s in d["slides"]]
    check(texts == ["First thing Across cut", "Across cut Second cue", "Last cue"],
          f"subtitles srt: texts {texts}")
    v2 = os.path.join(WORK, "subs_vtt.mp4")
    shutil.copyfile(src, v2)
    with open(os.path.join(WORK, "subs_vtt.vtt"), "w", encoding="utf-8") as f:
        f.write("WEBVTT\n\nNOTE test\n\n00:00.500 --> 00:02.500\nVtt line\n")
    out2 = os.path.join(WORK, "out_vtt")
    r2 = run_lecture(v2, out2, 268, 352)
    check(r2.returncode == 0, "subtitles vtt: exit 0 " + r2.stderr.decode())
    d2 = load_json(out2)
    check(d2["slides"][0]["text"] == "Vtt line" and d2["slides"][1]["text"] == "",
          "subtitles vtt: text in its time")


def test_broken():
    src = os.path.join(WORK, "plain.mp4")
    bad = os.path.join(WORK, "bad.mp4")
    with open(bad, "wb") as f:
        f.write(b"this is not a video" * 200)
    r = run_lecture(bad, os.path.join(WORK, "out_bad"))
    msg = (r.stdout + r.stderr).decode(errors="replace").lower()
    check(r.returncode != 0 and ("error" in msg or "broken" in msg or "video" in msg),
          "broken: clear error for bad file")
    aud = os.path.join(WORK, "audio.mp4")
    make_audio(aud)
    r2 = run_lecture(aud, os.path.join(WORK, "out_aud"))
    msg2 = (r2.stdout + r2.stderr).decode(errors="replace").lower()
    check(r2.returncode != 0 and "no video" in msg2, "broken: clear error for file without video")
    fs = os.path.join(WORK, "faststart.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-c", "copy",
                    "-movflags", "+faststart", fs], check=True)
    cut = os.path.join(WORK, "cut.mp4")
    data = open(fs, "rb").read()
    with open(cut, "wb") as f:
        f.write(data[:len(data) // 2])
    r3 = run_lecture(cut, os.path.join(WORK, "out_cut"))
    msg3 = (r3.stdout + r3.stderr).decode(errors="replace").lower()
    check(r3.returncode != 0 and ("cut" in msg3 or "broken" in msg3),
          "broken: clear error for cut file")


# ---- book mode (job of 20 Dec 2026: only slides, bars cut, one slide once). Written by the author of the code, from JOB.md. ----

def texture(w, h, seed=1):
    """A picture of a room: smooth, many greys, no flat areas (what a camera sees)."""
    img = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            v = 128 + 55 * math.sin((x + seed * 13) / 9.0) + 40 * math.sin((y * 1.3 + x * 0.4) / 7.0 + seed) + ((x * 7 + y * 13 + seed) % 11) * 2
            img[y * w + x] = max(0, min(255, int(v)))
    return bytes(img)


def shifted(w, h, t):
    return texture(w, h, 1 + int(t * 6))


def make_with_camera(path):
    """slide A, still room, A again, moving room, slide B."""
    w, h, fps = 320, 180, 10
    a, b, room = slide(1, w, h), slide(3, w, h), texture(w, h)

    def fr(i, t):
        if t < 6: return a
        if t < 12: return room
        if t < 18: return a
        if t < 24: return shifted(w, h, t)
        return b
    write_video(path, w, h, fps, 30 * fps, fr)


def make_bars(path, dark=False):
    """A 4:3 slide (240 x 180) between black bars in a 320 x 180 picture, a thin light frame at the left edge."""
    w, h, fps = 320, 180, 10
    s1, s2 = slide(2 if dark else 1, 240, 180), slide(3, 240, 180)

    def fr(i, t):
        s = s1 if t < 5 else s2
        img = bytearray([16] * (w * h))
        for y in range(h):
            img[y * w + 40:y * w + 280] = s[y * 240:(y + 1) * 240]
            img[y * w:y * w + 3] = bytes([150, 150, 150])
        return bytes(img)
    write_video(path, w, h, fps, 10 * fps, fr)


def lines_slide(w, h):
    """white slide with lines of text-like dark bars"""
    img = bytearray([250] * (w * h))
    for i in range(12):
        for y in range(14 + i * 13, 14 + i * 13 + 6):
            for x in range(20, 20 + 60 + (i * 37) % 200):
                img[y * w + x] = 30
    return bytes(img)


def make_dimmed(path):
    """a slide of text lines, the same slide dimmed with a bright disc (a spotlight), the slide again, then slide 3."""
    w, h, fps = 320, 180, 10
    s1, s3 = lines_slide(w, h), slide(3, w, h)
    dim = bytearray(int(v * 0.25 + 30) for v in s1)
    for y in range(h):
        for x in range(w):
            if (x - 150) ** 2 + (y - 60) ** 2 < 35 ** 2:
                dim[y * w + x] = s1[y * w + x]
    dim = bytes(dim)

    def fr(i, t):
        if t < 5: return s1
        if t < 9: return dim
        if t < 14: return s1
        return s3
    write_video(path, w, h, fps, 20 * fps, fr)


def make_ring(path):
    """a text slide; from 5 s a thick ring is drawn round part of it (a highlighted circle), then slide 3"""
    w, h, fps = 320, 180, 10
    s1, s3 = lines_slide(w, h), slide(3, w, h)
    ring = bytearray(s1)
    for y in range(h):
        for x in range(w):
            r2 = (x - 150) ** 2 + (y - 90) ** 2
            if 55 ** 2 < r2 < 62 ** 2:
                ring[y * w + x] = 120
    ring = bytes(ring)
    write_video(path, w, h, fps, 18 * fps, lambda i, t: s1 if t < 5 else (ring if t < 12 else s3))


def make_blank(path):
    w, h, fps = 320, 180, 10
    a, c = slide(1, w, h), slide(3, w, h)
    write_video(path, w, h, fps, 14 * fps, lambda i, t: a if t < 5 else (bytes(w * h) if t < 8 else c))


def make_board(path):
    """Only a room: the picture gets a little chalk every 5 s for 30 s."""
    w, h, fps = 320, 180, 10
    base = bytearray(texture(w, h, 3))
    stages = []
    for k in range(7):
        img = bytearray(base)
        for j in range(k):
            for y in range(20 + j * 20, 30 + j * 20):
                for x in range(30, 100):
                    img[y * w + x] = 250
        stages.append(bytes(img))
    write_video(path, w, h, fps, 35 * fps, lambda i, t: stages[min(6, int(t // 5))])


def run_book(video, outdir, width=1072, cues=None):
    sys.path.insert(0, ROOT)
    import lecture
    return lecture.build_slides(video, outdir, width, 1408, book=True, cues=cues)


def png_rows(path):
    w, h, depth, ctype, rows = read_png(path)
    return w, h, rows


def test_book_camera():
    v = os.path.join(WORK, "bookcam.mp4")
    make_with_camera(v)
    out = os.path.join(WORK, "out_bookcam")
    d = run_book(v, out)
    check(d.get("film") == "slides", f"book camera: film kind {d.get('film')}")
    sl = d["slides"]
    check([round(s["start"]) for s in sl] == [0, 24], f"book camera: starts {[s['start'] for s in sl]} (slide A once, then B)")
    check(all(s["kind"] == "slide" for s in sl), "book camera: no camera picture kept")
    check(abs(sl[0]["end"] - 24) <= 0.6 and abs(sl[-1]["end"] - 30) <= 0.6, "book camera: the room's time goes to the slide before")
    check(len({s["file"] for s in sl}) == 2, "book camera: two pictures")
    check(sl[0]["file"] != sl[1]["file"], "book camera: A is not B")
    # the old mode keeps every still picture
    out2 = os.path.join(WORK, "out_bookcam_old")
    import lecture
    d2 = lecture.build_slides(v, out2, 268, 352)
    check(len(d2["slides"]) >= 4, "book camera: old mode still keeps the room pictures")
    # command line flag
    out3 = os.path.join(WORK, "out_bookcam_cli")
    r = subprocess.run([sys.executable, LECTURE, v, out3, "--book"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=70)
    check(r.returncode == 0 and len(load_json(out3)["slides"]) == 2, "book camera: --book works from the command line " + r.stderr.decode()[-200:])


def test_book_bars():
    v = os.path.join(WORK, "bookbars.mp4")
    make_bars(v)
    out = os.path.join(WORK, "out_bookbars")
    d = run_book(v, out)
    check(len(d["slides"]) == 2, f"book bars: two slides, got {len(d['slides'])}")
    w, h, rows = png_rows(os.path.join(out, d["slides"][0]["file"]))
    check(abs(w - 472) <= 8 and abs(h - 2 * 176) <= 8 and w <= 480 and h <= 360, f"book bars: slide cut free of bars and 2x at most: {w}x{h} (want about 472x352, never above 480x360)")
    w, h, rows = png_rows(os.path.join(out, d["slides"][1]["file"]))
    first = [r[0] for r in rows]
    last = [r[-1] for r in rows]
    check(min(first) > 100 and min(last) > 100, "book bars: no black column at the sides (%d, %d)" % (min(first), min(last)))
    # a picture that is wider than 1072 / 2 is made 1072 wide at most
    out2 = os.path.join(WORK, "out_bookbars_narrow")
    d2 = run_book(v, out2, width=300)
    w2, h2, _ = png_rows(os.path.join(out2, d2["slides"][0]["file"]))
    check(w2 == 300 and abs(h2 - 229) <= 3, f"book bars: width option is the widest ({w2}x{h2})")


def test_book_dark():
    v = os.path.join(WORK, "bookdark.mp4")
    make_bars(v, dark=True)
    out = os.path.join(WORK, "out_bookdark")
    d = run_book(v, out)
    w, h, rows = png_rows(os.path.join(out, d["slides"][0]["file"]))
    mean = sum(sum(r) for r in rows) / float(w * h)
    check(mean > 128, f"book dark: white-on-dark slide becomes dark-on-white (mean grey {mean:.0f})")
    w, h, rows = png_rows(os.path.join(out, d["slides"][1]["file"]))
    check(sum(sum(r) for r in rows) / float(w * h) > 90, "book dark: the mid grey slide is left as it is")


def test_book_dimmed():
    v = os.path.join(WORK, "bookdim.mp4")
    make_dimmed(v)
    out = os.path.join(WORK, "out_bookdim")
    d = run_book(v, out)
    sl = d["slides"]
    check([round(s["start"]) for s in sl] == [0, 14], f"book dim: a spotlight on the slide makes no new slide: starts {[s['start'] for s in sl]}")
    w, h, rows = png_rows(os.path.join(out, sl[0]["file"]))
    check(sum(sum(r) for r in rows) / float(w * h) > 150, "book dim: the picture kept is the bright one")


def test_book_ring():
    v = os.path.join(WORK, "bookring.mp4")
    make_ring(v)
    d = run_book(v, os.path.join(WORK, "out_bookring"))
    check([round(s["start"]) for s in d["slides"]] == [0, 12], f"book ring: a ring round part of the slide makes no new slide: {[s['start'] for s in d['slides']]}")


def test_book_blank():
    v = os.path.join(WORK, "bookblank.mp4")
    make_blank(v)
    out = os.path.join(WORK, "out_bookblank")
    d = run_book(v, out)
    check([round(s["start"]) for s in d["slides"]] == [0, 8], f"book blank: an empty black frame is no slide: {[s['start'] for s in d['slides']]}")


def test_book_pointer():
    v = os.path.join(WORK, "bookptr.mp4")
    make_pointer(v)
    d = run_book(v, os.path.join(WORK, "out_bookptr"))
    check([round(s["start"]) for s in d["slides"]] == [0, 4], f"book pointer: moving pointer makes no slide: {[s['start'] for s in d['slides']]}")


def test_book_grew():
    v = os.path.join(WORK, "bookgrow.mp4")
    make_build(v)
    words = lambda n: " ".join(["word"] * n)
    out = os.path.join(WORK, "out_bookgrow")
    d = run_book(v, out, cues=[(0.1, 1.9, words(45)), (2.1, 3.9, words(10)), (4.1, 5.9, words(10)), (6.1, 9.9, words(5))])
    check([round(s["start"]) for s in d["slides"]] == [0, 2], f"book grew: earlier state with 45 words stays, those with 10 are replaced: {[s['start'] for s in d['slides']]}")
    w, h, rows = png_rows(os.path.join(out, d["slides"][1]["file"]))
    bands, inband = 0, False
    for r in rows:
        c = sum(1 for x in r if x < 100)
        if c > 60 and not inband: bands += 1; inband = True
        elif c <= 60: inband = False
    check(bands >= 4, f"book grew: the picture kept is the grown one ({bands} bands)")
    # every state with 45 words stays
    d = run_book(v, os.path.join(WORK, "out_bookgrow3"), cues=[(0.1, 1.9, words(45)), (2.1, 3.9, words(45)), (4.1, 5.9, words(45)), (6.1, 9.9, words(45))])
    check(len(d["slides"]) == 4, f"book grew: long states all stay: {len(d['slides'])}")
    d = run_book(v, os.path.join(WORK, "out_bookgrow4"))
    check(len(d["slides"]) == 1, f"book grew: without words one grown slide: {len(d['slides'])}")


def test_book_board():
    v = os.path.join(WORK, "bookboard.mp4")
    make_board(v)
    sys.path.insert(0, ROOT)
    import lecture
    old = lecture.BOARD_EVERY
    lecture.BOARD_EVERY = 12.0
    try:
        d = run_book(v, os.path.join(WORK, "out_bookboard"))
    finally:
        lecture.BOARD_EVERY = old
    check(d.get("film") == "board", f"book board: a film of one room is a board film ({d.get('film')})")
    check(all(s["kind"] == "camera" for s in d["slides"]) and len(d["slides"]) >= 1, "book board: the room pictures are kept")
    check(len(d["slides"]) <= 4, f"book board: not a picture for every little change ({len(d['slides'])})")
    check(abs(d["slides"][0]["start"]) < 0.01 and abs(d["slides"][-1]["end"] - d["seconds"]) < 0.3, "book board: the pictures cover the whole film")


def main():
    global WORK
    os.makedirs(TMP, exist_ok=True)
    WORK = tempfile.mkdtemp(prefix="lecture_test_", dir=TMP)
    try:
        for fn in (test_plain, test_build, test_camera, test_pointer, test_noise,
                   test_fade, test_back, test_motion, test_four3, test_vfr,
                   test_static10, test_subtitles, test_broken,
                   test_book_camera, test_book_bars, test_book_dark, test_book_dimmed, test_book_ring, test_book_blank,
                   test_book_pointer, test_book_grew, test_book_board):
            fn()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"{CHECKS} checks, {FAILS} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
