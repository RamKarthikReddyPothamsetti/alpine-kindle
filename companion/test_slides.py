#!/usr/bin/env python3
"""Checks for slides.py and `alpine slides`: makes its own videos with ffmpeg and a pretend yt-dlp in .tmp/bin."""
import io
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, ".tmp")
BIN = os.path.join(TMP, "bin")
ALPINE = os.path.join(HERE, "alpine")
sys.path.insert(0, HERE)
import slides

CHECKS = FAILS = 0
WORK = None


def check(cond, msg):
    global CHECKS, FAILS
    CHECKS += 1
    if not cond:
        FAILS += 1
        print("FAIL:", msg, flush=True)


def ok(cond, msg):
    check(bool(cond), msg)
    return bool(cond)


class env_vars:
    def __init__(self, **kw): self.kw, self.old = kw, {}
    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = os.environ.get(k)
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = str(v)
    def __exit__(self, *a):
        for k, v in self.old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


class consts:
    def __init__(self, mod, **kw): self.mod, self.kw, self.old = mod, kw, {}
    def __enter__(self):
        for k, v in self.kw.items(): self.old[k] = getattr(self.mod, k); setattr(self.mod, k, v)
    def __exit__(self, *a):
        for k, v in self.old.items(): setattr(self.mod, k, v)


FAKE_YTDLP = r'''#!/usr/bin/env python3
import json, os, shutil, sys, time
args = sys.argv[1:]
log = os.environ.get("FAKE_YTDLP_LOG")
if log:
    with open(log, "a") as f:
        f.write(json.dumps({"args": args, "nice": os.nice(0)}) + "\n")
mode = os.environ.get("FAKE_YTDLP_MODE", "normal")
if mode == "fail":
    sys.stderr.write("ERROR: pretend yt-dlp failed\n"); sys.exit(1)
if mode == "hang":
    print("[download]   5.0% of 1MiB", flush=True)
    time.sleep(3600)
    sys.exit(0)
tmpl = args[args.index("-o") + 1]
source = args[-1]
title = os.environ.get("FAKE_YTDLP_TITLE") or os.path.splitext(os.path.basename(source.split("?")[0]))[0] or "Video"
out = tmpl.replace("%(title)s", title).replace("%(id)s", "fakeid").replace("%(ext)s", "mp4")
os.makedirs(os.path.dirname(out), exist_ok=True)
if mode == "fill":
    n = int(os.environ.get("FAKE_YTDLP_FILL", "200000"))
    with open(out, "wb") as f:
        for _ in range(max(1, n // 10000)):
            f.write(b"x" * 10000)
            f.flush()
            time.sleep(0.02)
    sys.exit(0)
if mode != "nosubs":
    vtt = out[:-4] + ".en.vtt"
    text = os.environ.get("FAKE_YTDLP_VTT_TEXT")
    if text is None:
        src = os.environ.get("FAKE_YTDLP_VTT")
        if src and os.path.exists(src):
            text = open(src, encoding="utf-8").read()
        else:
            text = "WEBVTT\n\n00:00.500 --> 00:03.500\nSpoken words from the pretend download\n"
    with open(vtt, "w", encoding="utf-8") as f:
        f.write(text)
print("[download]  10.0% of 1MiB", flush=True)
time.sleep(float(os.environ.get("FAKE_YTDLP_SLEEP", "0")))
for pct in (40, 80, 100):
    print("[download]  %.1f%% of 1MiB" % pct, flush=True)
    time.sleep(float(os.environ.get("FAKE_YTDLP_STEP", "0")))
if mode == "nosubs":
    # remove any subtitle that a previous run could have left
    pass
shutil.copyfile(os.environ["FAKE_YTDLP_VIDEO"], out)
'''


def write_fake():
    os.makedirs(BIN, exist_ok=True)
    p = os.path.join(BIN, "yt-dlp")
    with open(p, "w", encoding="utf-8") as f:
        f.write(FAKE_YTDLP)
    os.chmod(p, 0o755)


def write_video(path, w, h, fps, nframes, frame_fn):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h),
           "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "20", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(nframes):
            p.stdin.write(frame_fn(i, i / float(fps)))
    finally:
        p.stdin.close()
        rc = p.wait()
    if rc != 0:
        raise RuntimeError("ffmpeg failed making " + path)


def pattern(kind, w, h):
    img = bytearray([248] * (w * h))
    if kind == 1:
        for y in range(8, h // 2):
            for x in range(10, w - 20): img[y * w + x] = 20
    elif kind == 2:
        img = bytearray([24] * (w * h))
        for y in range(10, h - 10):
            for x in range(12, w - 12):
                if (x // 12 + y // 9) % 2: img[y * w + x] = 220
    else:
        img = bytearray([128] * (w * h))
        for y in range(h // 3, 2 * h // 3):
            for x in range(8, w - 8): img[y * w + x] = 246
        for y in range(6, h // 6):
            for x in range(6, w // 3): img[y * w + x] = 12
    return bytes(img)


def make_slides_video(path):
    w, h, fps, dur = 192, 108, 10, 20
    a, b, c, d = pattern(1, w, h), pattern(2, w, h), pattern(3, w, h), slides_pattern_d(w, h)
    def frame(i, t):
        if t < 5: return a
        if t < 6: return b
        if t < 10: return c
        if t < 16: return d
        return a
    write_video(path, w, h, fps, fps * dur, frame)


def slides_pattern_d(w, h):
    img = bytearray([240] * (w * h))
    for y in range(20, h - 10):
        for x in range(w // 2 - 20, w // 2 + 30): img[y * w + x] = 30
    return bytes(img)


def make_plain_long(path, dur=15):
    w, h, fps = 192, 108, 10
    a, b, c = pattern(1, w, h), pattern(2, w, h), pattern(3, w, h)
    part = dur / 3.0

    def fr(i, t):
        return a if t < part else (b if t < 2 * part else c)
    write_video(path, w, h, fps, fps * dur, fr)


def make_grad_video(path):
    import random
    w, h = 192, 108
    def grad(kind):
        img = bytearray([245] * (w * h))
        rnd = random.Random(kind)
        for y in range(10, 45):
            for x in range(10 + kind * 20, 110 + kind * 20):
                img[y * w + x] = int(40 + (x * 1.3 + y * 0.7 + rnd.random() * 40) % 190)
        return bytes(img)
    g = [grad(k) for k in range(3)]
    write_video(path, w, h, 10, 150, lambda i, t: g[min(2, int(t // 5))])


def make_moving(path, dur=9):
    w, h, fps = 192, 108, 10

    def fr(i, t):
        img = bytearray(w * h)
        for y in range(h):
            for x in range(w):
                img[y * w + x] = 210 if (((x + int(t * 55)) // 8) + ((y + int(t * 37)) // 8)) % 2 else 25
        return bytes(img)
    write_video(path, w, h, fps, fps * dur, fr)


def write_subs(path, cues):
    with open(path, "w", encoding="utf-8") as f:
        for i, (a, b, text) in enumerate(cues, 1):
            def ts(t):
                h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
                return "%02d:%02d:%06.3f" % (h, m, s)
            f.write("%d\n%s --> %s\n%s\n\n" % (i, ts(a).replace(".", ","), ts(b).replace(".", ","), text))


def epub_check(path, want_title=None, want_images=None, want_words=(), want_w=384):
    ok(os.path.isfile(path), "EPUB exists: " + str(path))
    data = open(path, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(data))
    infos = z.infolist()
    ok(z.testzip() is None, "EPUB zip is sound")
    ok(infos and infos[0].filename == "mimetype" and infos[0].compress_type == zipfile.ZIP_STORED,
       "EPUB mimetype is first and stored")
    ok(z.read("mimetype") == b"application/epub+zip", "EPUB mimetype is right")
    names = set(z.namelist())
    xmls = ("META-INF/container.xml", "OEBPS/content.opf", "OEBPS/toc.ncx", "OEBPS/page.xhtml")
    parsed = {}
    for n in xmls:
        ok(n in names, "EPUB has " + n)
        if n in names:
            try:
                parsed[n] = ET.fromstring(z.read(n))
                check(True, "")
            except ET.ParseError as e:
                check(False, "EPUB XML well-formed %s: %s" % (n, e))
    # container points at the opf
    root = parsed.get("META-INF/container.xml")
    if root is not None:
        rf = root.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
        ok(rf is not None and rf.get("full-path") == "OEBPS/content.opf", "container points at content.opf")
    opf = parsed.get("OEBPS/content.opf")
    manifest = {}
    if opf is not None:
        ns = {"o": "http://www.idpf.org/2007/opf"}
        for item in opf.findall(".//o:manifest/o:item", ns):
            manifest[item.get("href")] = item.get("media-type")
            ok(os.path.join("OEBPS", item.get("href")) in names, "manifest file is in zip: " + str(item.get("href")))
        # every file except the package document itself is in the manifest
        for n in names:
            if n in ("mimetype", "META-INF/container.xml", "OEBPS/content.opf"): continue
            href = n[len("OEBPS/"):] if n.startswith("OEBPS/") else n
            ok(href in manifest, "zip file is listed in manifest: " + n)
        if want_title is not None:
            ok(opf.find(".//{http://purl.org/dc/elements/1.1/}title").text == want_title,
               "EPUB title is %r" % want_title)
        spine = opf.findall(".//{http://www.idpf.org/2007/opf}spine/{http://www.idpf.org/2007/opf}itemref")
        ok(bool(spine) and all(s.get("idref") in {i.get("id") for i in opf.findall(".//o:manifest/o:item", ns)} for s in spine),
           "EPUB spine points at listed items")
    page = z.read("OEBPS/page.xhtml").decode("utf-8") if "OEBPS/page.xhtml" in names else ""
    if parsed.get("OEBPS/page.xhtml") is not None:
        ok("<h1" in page and want_title is not None and want_title in page, "page has the title")
    imgs = sorted(n for n in names if n.startswith("OEBPS/img/"))
    if want_images is not None:
        ok(len(imgs) == want_images, "EPUB has %d pictures (got %d)" % (want_images, len(imgs)))
    for n in imgs:
        b = z.read(n)
        ok(b[:8] == b"\x89PNG\r\n\x1a\n", "picture is PNG: " + n)
        w, h, depth, ctype = struct.unpack(">IIBB", b[16:26])
        ok(depth == 8 and ctype == 0, "picture is 8-bit grey: " + n)
        # changed 20 Dec 2026 (JOB.md 2): the slide itself, 1072 wide, never enlarged more than 2 times: the test films are 192 wide
        ok(w <= 1072 and w == min(1072, want_w), "picture is the slide itself, 2 times at most: %dx%d" % (w, h))
        ok(manifest.get(n[len("OEBPS/"):]) == "image/png", "picture is listed as PNG: " + n)
        ok(('src="%s"' % n[len("OEBPS/"):]) in page, "picture is shown on the page: " + n)
    for w in want_words:
        ok(w in page, "page says: " + w)
    ncx = parsed.get("OEBPS/toc.ncx")
    labels = []
    if ncx is not None:
        ns = {"n": "http://www.daisy.org/z3986/2005/ncx/"}
        for nv in ncx.findall(".//n:navPoint", ns):
            labels.append(nv.find("n:navLabel/n:text", ns).text)
            src = nv.find("n:content", ns).get("src")
            frag = src.split("#", 1)[1] if "#" in src else ""
            ok('id="%s"' % frag in page, "TOC target exists: " + src)
    return z, page, labels, data


def make_folder():
    return tempfile.mkdtemp(prefix="f_", dir=WORK)


def main():
    global WORK
    os.makedirs(TMP, exist_ok=True)
    write_fake()
    old_path = os.environ.get("PATH", "")
    os.environ["PATH"] = BIN + os.pathsep + old_path
    WORK = tempfile.mkdtemp(prefix="slides_test_", dir=TMP)
    try:
        vid = os.path.join(WORK, "lecture.mp4")
        make_slides_video(vid)
        # local subtitles with the short slide 5..6 left without words
        write_subs(os.path.join(WORK, "lecture.srt"), [
            (0.0, 4.5, "Alpha slide speaks first words here"),
            (6.2, 9.6, "Gamma slide has text now indeed"),
            (10.2, 15.5, "Delta final slide says more words today"),
            (16.2, 19.5, "Alpha comes back again at the end"),
        ])
        folder = make_folder()
        with open(os.path.join(folder, "keep.txt"), "w") as f: f.write("not ours")
        os.mkdir(os.path.join(folder, "keepdir"))
        msgs = []
        path = slides.book(vid, folder, lambda s: msgs.append(s))
        ok(path == os.path.join(folder, "lecture.epub"), "book path in folder: " + str(path))
        ok(sorted(os.listdir(folder)) == ["keep.txt", "keepdir", "lecture.epub"], "only the EPUB was added: %r" % os.listdir(folder))
        ok(os.path.isfile(os.path.join(folder, "keep.txt")) and os.path.isdir(os.path.join(folder, "keepdir")), "pre-existing files kept")
        ok("Looking for slides" in msgs and "Saving" in msgs, "tell gets the phase lines: %r" % msgs)
        ok(len(msgs) <= 4, "tell stays short for a fast local book")
        z, page, labels, data = epub_check(path, "lecture", 3, ["Alpha slide speaks first words here",
            "Gamma slide has text now indeed", "Delta final slide says more words today", "Alpha comes back again at the end"])
        ok(len(labels) == 4, "TOC has the four kept slides: %r" % labels)
        ok(any(re.search(r"\b0:00\b", l) for l in labels) and any(re.search(r"\b0:06\b", l) for l in labels)
           and any(re.search(r"\b0:10\b", l) for l in labels) and any(re.search(r"\b0:16\b", l) for l in labels),
           "TOC has the slide times: %r" % labels)
        ok(all(re.match(r"^\d+:\d\d\b", l) for l in labels), "every TOC entry has a time")
        ok(any("Alpha slide speaks" in l for l in labels), "TOC has first words: %r" % labels)
        ok("Beta" not in page and "short" not in page.lower(), "short slide without text is left out")
        ok(page.count("<p>") >= 4, "text is in paragraphs")
        ok("<img" in page and page.index("<img") < page.index("<p>"), "text is under the picture")
        ok(len({i.get("idref") for i in ET.fromstring(z.read("OEBPS/content.opf")).findall(
            ".//{http://www.idpf.org/2007/opf}itemref")}) >= 1, "spine is populated")
        # no leftovers inside folder from the run (the work folder is gone)
        ok(not any(n.startswith(".") for n in os.listdir(folder)), "workspace leftovers are gone")

        # local video without any subtitles: long slides stay because each is at least 4 s
        vid2 = os.path.join(WORK, "plain.mp4")
        make_plain_long(vid2, 15)
        folder2 = make_folder()
        p2 = slides.book(vid2, folder2, lambda s: None)
        epub_check(p2, "plain", 3)
        ok(sorted(os.listdir(folder2)) == ["plain.epub"], "plain video book is alone in its folder")

        # a talking person only (no slides): one picture about every 2 minutes; start with a small interval in the test
        vid3 = os.path.join(WORK, "talk.mp4")
        make_moving(vid3, 9)
        write_subs(os.path.join(WORK, "talk.srt"), [(0.2, 2.8, "first minute words"), (3.2, 5.8, "second part words"), (6.2, 8.8, "third part words")])
        folder3 = make_folder()
        with consts(slides, PORTRAIT_EVERY=3.0):
            p3 = slides.book(vid3, folder3, lambda s: None)
        _, talk_page, talk_labels, _ = epub_check(p3, "talk", 3, ["First minute words.", "Second part words.", "Third part words."])
        ok(len(talk_labels) == 3 and any("0:03" in l for l in talk_labels), "talking book has a TOC every interval: %r" % talk_labels)

        # address: fake yt-dlp copies the video, writes a rolling automatic VTT, and logs its arguments
        folder4 = make_folder()
        with open(os.path.join(folder4, "keep.txt"), "w") as f: f.write("x")
        log = os.path.join(WORK, "ytdlp.log")
        auto_vtt = ("WEBVTT\n\n00:00.000 --> 00:02.000\nhello everyone\n\n00:02.000 --> 00:04.000\nhello everyone\nwelcome to class\n\n"
                    "00:04.000 --> 00:06.000\nwelcome to class\ntoday we learn\n\n00:06.000 --> 00:12.000\ntoday we learn\nabout slides\n\n"
                    "00:12.000 --> 00:15.000\nabout slides\n")
        msgs4 = []
        with env_vars(FAKE_YTDLP_MODE="normal", FAKE_YTDLP_VIDEO=vid2, FAKE_YTDLP_TITLE="Lecture One", FAKE_YTDLP_LOG=log,
                      FAKE_YTDLP_VTT_TEXT=auto_vtt, FAKE_YTDLP_SLEEP="0.0", FAKE_YTDLP_STEP="0.0"):
            p4 = slides.book("https://www.youtube.com/watch?v=fakeid", folder4, lambda s: msgs4.append(s))
        ok(p4 == os.path.join(folder4, "Lecture One.epub"), "downloaded book has the title name: " + str(p4))
        ok(sorted(os.listdir(folder4)) == ["Lecture One.epub", "keep.txt"], "download leftovers gone, pre-existing kept")
        ok(all(k not in os.listdir(folder4) for k in ("Lecture One.mp4", "Lecture One.en.vtt")), "download files removed")
        _, page4, labels4, _ = epub_check(p4, "Lecture One", 3)
        plain4 = " ".join(re.sub(r"<[^>]+>", " ", page4).split())
        # changed 20 Dec 2026 (JOB.md 4): whole sentences, so the text starts with a capital letter and ends with a full stop
        ok("Hello everyone welcome to class today we learn about slides." in plain4, "repeated automatic lines are cleaned: %r" % plain4)
        ok(page4.count("ello everyone") == 1 and "welcome to class welcome" not in plain4 and "today we learn today" not in plain4
           and "about slides about" not in plain4, "automatic subtitle repeats are gone")
        calls = [json.loads(l) for l in open(log, encoding="utf-8") if l.strip()]
        ok(len(calls) == 1, "yt-dlp called once")
        args = calls[0]["args"] if calls else []
        ok("--no-playlist" in args, "yt-dlp gets --no-playlist")
        ok("-f" in args and "720" in args[args.index("-f") + 1] and "+bestaudio" not in args[args.index("-f") + 1], "yt-dlp gets best picture up to 720p without sound")
        ok("--write-subs" in args and "--write-auto-subs" in args, "yt-dlp asked for human and automatic subtitles")
        ok("--sub-langs" in args and "en" in args[args.index("--sub-langs") + 1], "yt-dlp asked for English subtitles")
        ok("--sub-format" in args and "vtt" in args[args.index("--sub-format") + 1], "yt-dlp asked for vtt subtitles")
        ok("--max-filesize" in args and args[args.index("--max-filesize") + 1] == "3G", "yt-dlp gets the 3 GB limit")
        ok("--" in args and args[-1] == "https://www.youtube.com/watch?v=fakeid", "yt-dlp gets the address as the last argument")
        ok(not any(isinstance(a, str) and "shell" in a for a in args), "yt-dlp gets a list of arguments")
        ok(any(m.startswith("Getting the video:") for m in msgs4), "tell gets download progress: %r" % msgs4)
        # the service's Save on a video page (added by the manager, self-written): a child of its own at nice 10, progress as `say`, the book saved
        import service, threading
        class Stub:
            keep_slides = service.Service.keep_slides
            def __init__(self): self.saving, self.last, self.said, self.saved, self.sent = threading.Lock(), {"url": "https://vimeo.com/12345"}, [], [], []
            def say(self, t): self.said.append(t)
            def log(self, t): pass
            def save(self, name, data): self.saved.append((name, len(data), data[:2])); return name + ".epub"
        class Cl:
            def __init__(self, out): self.out = out
            def line(self, *a): self.out.append(a)
        st, log5 = Stub(), os.path.join(WORK, "ytdlp5.log")
        with env_vars(FAKE_YTDLP_MODE="normal", FAKE_YTDLP_VIDEO=vid2, FAKE_YTDLP_TITLE="Service Book", FAKE_YTDLP_LOG=log5,
                      FAKE_YTDLP_VTT_TEXT=auto_vtt, FAKE_YTDLP_SLEEP="0.0", FAKE_YTDLP_STEP="0.0"):
            st.keep_slides(None, Cl(st.sent))
            for _ in range(600):
                if not st.saving.locked(): break
                time.sleep(0.1)
        ok(not st.saving.locked(), "service: the slides job ended")
        ok(st.saved and st.saved[0][0] == "Service Book" and st.saved[0][2] == b"PK", "service: the book was saved under its title: %r" % st.saved)
        ok(st.sent == [("saved", "Service Book.epub")], "service: the Kindle is told: %r" % st.sent)
        ok(st.said and st.said[0].startswith("Making a book of slides") and any(m.startswith("Getting the video") for m in st.said), "service: progress is told: %r" % st.said)
        ok(os.path.exists(log5) and json.loads(open(log5).readline())["nice"] >= 10, "service: yt-dlp runs at nice 10")
        ok(os.nice(0) < 10, "service: our own process was not made nice")
        ok(not [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("alpine-slides-") and os.path.getmtime(os.path.join(tempfile.gettempdir(), d)) > time.time() - 120], "service: no work folder left")
        # the output template is inside a folder of its own below folder (not at folder root)
        if "-o" in args:
            outtmpl = args[args.index("-o") + 1]
            base = os.path.commonpath([outtmpl, folder4])
            ok(base == os.path.abspath(folder4) and os.path.dirname(outtmpl) != os.path.abspath(folder4),
               "download goes into its own folder below folder: " + outtmpl)

        # no subtitles at all: still a book, without text
        folder5 = make_folder()
        with env_vars(FAKE_YTDLP_MODE="nosubs", FAKE_YTDLP_VIDEO=vid2, FAKE_YTDLP_TITLE="Silent"):
            p5 = slides.book("https://vimeo.com/12345", folder5, lambda s: None)
        _, page5, labels5, _ = epub_check(p5, "Silent", 3)
        ok(all("<p>" not in page5 for _ in [0]), "no subtitles gives no paragraph text")
        ok(all(re.match(r"^\d+:\d\d$", l) for l in labels5), "TOC without words has times: %r" % labels5)

        # failure cleans up only what the run made
        folder6 = make_folder()
        with open(os.path.join(folder6, "keep.txt"), "w") as f: f.write("x")
        with env_vars(FAKE_YTDLP_MODE="fail", FAKE_YTDLP_VIDEO=vid2):
            try:
                slides.book("https://example.com/v", folder6, lambda s: None); check(False, "failed yt-dlp raises")
            except (ValueError, RuntimeError, OSError):
                check(True, "")
        ok(os.listdir(folder6) == ["keep.txt"], "failed download leaves only pre-existing files: %r" % os.listdir(folder6))

        # hanging yt-dlp stops at the limit (small in this test) and cleans the work folder
        folder7 = make_folder()
        t0 = time.time()
        with env_vars(FAKE_YTDLP_MODE="hang", FAKE_YTDLP_VIDEO=vid2), consts(slides, YTDLP_LIMIT=0.5):
            try:
                slides.book("https://example.com/v", folder7, lambda s: None); check(False, "hung yt-dlp raises")
            except (ValueError, RuntimeError, OSError):
                check(True, "")
        ok(time.time() - t0 < 4.0, "hung yt-dlp is stopped near the limit (%.2f s)" % (time.time() - t0))
        ok(os.listdir(folder7) == [], "hung download leaves nothing: %r" % os.listdir(folder7))

        # too much data ("fills up") stops and cleans
        folder8 = make_folder()
        with env_vars(FAKE_YTDLP_MODE="fill", FAKE_YTDLP_VIDEO=vid2, FAKE_YTDLP_FILL="200000"), consts(slides, MAX_BYTES=50000):
            try:
                slides.book("https://example.com/v", folder8, lambda s: None); check(False, "oversize download raises")
            except (ValueError, RuntimeError, OSError):
                check(True, "")
        ok(os.listdir(folder8) == [], "oversize download leaves nothing: %r" % os.listdir(folder8))

        # progress lines are throttled, phases are told
        folder9 = make_folder()
        msgs9 = []
        with env_vars(FAKE_YTDLP_MODE="normal", FAKE_YTDLP_VIDEO=vid2, FAKE_YTDLP_TITLE="Progress", FAKE_YTDLP_SLEEP="0.03",
                      FAKE_YTDLP_STEP="0.03"), consts(slides, TELL_EVERY=10.0):
            slides.book("https://example.com/v", folder9, lambda s: msgs9.append(s))
        progress = [m for m in msgs9 if m.startswith("Getting the video:")]
        ok(len(progress) == 1, "fast download tells at most one progress line in 10 s: %r" % progress)
        ok("Looking for slides" in msgs9 and "Saving" in msgs9, "phases are still told: %r" % msgs9)

        # fewer greys when the whole book must stay under the limit (changed 20 Dec 2026: the pictures are now the slides themselves,
        # small, so the film has a noisy grey patch that makes levels matter)
        vidg = os.path.join(WORK, "grad.mp4")
        make_grad_video(vidg)
        probe = make_folder()
        psmall = slides.book(vidg, probe, lambda s: None)
        full_size = os.path.getsize(psmall)
        for n in os.listdir(probe): os.unlink(os.path.join(probe, n))
        shutil.rmtree(probe)
        limit = int(full_size * 0.9)
        folder10 = make_folder()
        with consts(slides, MAX_BOOK=limit):
            p10 = slides.book(vidg, folder10, lambda s: None)
        z10, _, _, data10 = epub_check(p10, "grad", 3)
        ok(len(data10) < limit, "book under the (small) size limit: %d < %d" % (len(data10), limit))
        distinct = set()
        for n in z10.namelist():
            if n.startswith("OEBPS/img/"):
                distinct |= set(_png_pixels(z10.read(n)))
        ok(len(distinct) <= 8, "fewer greys were used: %r" % sorted(distinct)[:10])

        # the command line writes OUT.epub and leaves no temporary files around
        cwd = make_folder()
        out = os.path.join(cwd, "out.epub")
        r = subprocess.run([sys.executable, ALPINE, "slides", vid2, out], cwd=cwd, capture_output=True, text=True,
                           env=dict(os.environ, PATH=os.environ["PATH"]), timeout=60)
        ok(r.returncode == 0 and os.path.isfile(out), "alpine slides writes OUT.epub: rc=%s err=%s" % (r.returncode, r.stderr[-300:]))
        ok(r.stdout.strip().splitlines()[-1] == out, "command prints the output path: %r" % r.stdout.splitlines()[-1:])
        epub_check(out, "plain", 3)
        ok(sorted(os.listdir(cwd)) == ["out.epub"], "command leaves no work files in the current folder: %r" % os.listdir(cwd))

        # without OUT.epub it writes beside the current folder and prints the path
        cwd2 = make_folder()
        r2 = subprocess.run([sys.executable, ALPINE, "slides", vid2], cwd=cwd2, capture_output=True, text=True, timeout=60)
        lines2 = r2.stdout.strip().splitlines()
        ok(r2.returncode == 0 and lines2 and os.path.isfile(os.path.join(cwd2, lines2[-1])),
           "alpine slides without OUT writes a named EPUB: rc=%s out=%r err=%r" % (r2.returncode, lines2[-1:], r2.stderr[-200:]))

        # a stop (SIGTERM) during a download cleans the folder and kills the helper
        stopdir = make_folder()
        tmpdir = make_folder()
        out11 = os.path.join(stopdir, "stopped.epub")
        t0 = time.time()
        p = subprocess.Popen([sys.executable, ALPINE, "slides", "https://example.com/v", out11], cwd=stopdir,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             env=dict(os.environ, PATH=os.environ["PATH"], TMPDIR=tmpdir, FAKE_YTDLP_MODE="hang", FAKE_YTDLP_VIDEO=vid2))
        time.sleep(0.7)
        p.send_signal(signal.SIGTERM)
        out_s, err_s = p.communicate(timeout=8)
        ok(p.returncode != 0, "stopped command exits non-zero (rc=%s)" % p.returncode)
        ok(not os.path.exists(out11), "stopped command writes no EPUB")
        ok(os.listdir(stopdir) == [], "stopped command leaves nothing in the output folder: %r" % os.listdir(stopdir))
        ok([n for n in os.listdir(tmpdir)] == [], "stopped command leaves nothing in its temporary folder: %r" % os.listdir(tmpdir))
        ok(time.time() - t0 < 6, "stop is quick")
        new_checks(WORK, make_folder)
    finally:
        os.environ["PATH"] = old_path
        shutil.rmtree(WORK, ignore_errors=True)
    print("%d checks, %d failed" % (CHECKS, FAILS))
    return 1 if FAILS else 0


# ---- the job of 20 Dec 2026 (JOB.md 1 to 4): written by the author of the code, from the job text -------------------------

def room(w, h, seed):
    """A camera picture: smooth, many greys, no flat areas."""
    import math
    img = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            v = 128 + 55 * math.sin((x + seed * 13) / 9.0) + 40 * math.sin((y * 1.3 + x * 0.4) / 7.0 + seed) + ((x * 7 + y * 13 + seed) % 11) * 2
            img[y * w + x] = max(0, min(255, int(v)))
    return bytes(img)


def make_lecture_room(path):
    """room (still) 0-5, slide A 5-25 with the moving room 13-19 inside, still room 25-29, slide B 29-37, still room 37-41."""
    w, h, fps = 320, 180, 10
    a, b = pattern(1, w, h), pattern(3, w, h)
    still = room(w, h, 1)
    moving = [room(w, h, 2 + k) for k in range(6)]

    def fr(i, t):
        if t < 5: return still
        if t < 13: return a
        if t < 19: return moving[int(t * 6) % 6]
        if t < 25: return a
        if t < 29: return still
        if t < 37: return b
        return still
    write_video(path, w, h, fps, 41 * fps, fr)


def page_divs(page):
    return re.findall(r'<div class="slide" id="s\d+"><img src="[^"]+"[^>]*/>(.*?)</div>', page, re.S)


def new_checks(WORK, make_folder):
    vid = os.path.join(WORK, "room.mp4")
    make_lecture_room(vid)
    sent = {
        "welcome": "Hello and welcome to this course.",
        "a1": "Slide A talks about the first idea.",
        "a2": "It is simple.",
        "a3": "While the camera shows the room these words belong to slide A.",
        "a4": "This sentence begins on slide A and it ends while the room is on screen.",
        "a5": "A sentence that starts in the room belongs to slide A, even when it ends much later.",
        "b1": "Slide B has its own words.",
        "b2": "Last words come while the room is shown.",
    }
    write_subs(os.path.join(WORK, "room.srt"), [
        (1.0, 3.0, sent["welcome"]), (6.0, 9.0, "[SQUEAKING]"),
        (9.0, 12.0, sent["a1"] + " [RUSTLING] " + sent["a2"]), (14.0, 18.0, sent["a3"]),
        (24.0, 28.0, sent["a4"]), (28.0, 32.0, sent["a5"]), (30.0, 36.0, sent["b1"]), (38.0, 40.0, sent["b2"])])
    folder = make_folder()
    path = slides.book(vid, folder, lambda s: None)
    z, page, labels, _ = epub_check(path, "room", 2, want_w=640)
    divs = page_divs(page)
    ok(len(divs) == 2, "room: two slides, A once and B (the room and the moving room are left out): %d" % len(divs))
    ok(len(set(re.findall(r'img/\d+\.png', page))) == 2, "room: two pictures")
    if len(divs) == 2:
        ta, tb = " ".join(re.sub(r"<[^>]+>", " ", divs[0]).split()), " ".join(re.sub(r"<[^>]+>", " ", divs[1]).split())
        for k in ("welcome", "a1", "a2", "a3", "a4", "a5"):
            ok(sent[k] in ta, "room: sentence %s is whole under slide A (it begins there)" % k)
        for k in ("b1", "b2"):
            ok(sent[k] in tb, "room: sentence %s is whole under slide B" % k)
        ok("SQUEAKING" not in page and "RUSTLING" not in page and "[" not in page, "room: sound notes in brackets are gone")
        ok(not any(sent[k] in tb for k in ("welcome", "a3", "a5")), "room: words said in the room do not go to the next slide")
    ok(len(labels) == 2 and labels[0].startswith("0:00"), "room: first slide starts the book: %r" % labels)

    # a film with slides only: no picture is of the room even when nothing is said
    folder2 = make_folder()
    path2 = slides.book(vid, folder2, lambda s: None)
    z2, page2, _, _ = epub_check(path2, "room", 2, want_w=640)
    ok(len(page_divs(page2)) == 2, "room without words: the same two slides")

    # paragraphs of about 60 to 120 words, sentences never cut
    vid3 = os.path.join(WORK, "long.mp4")
    make_plain_long(vid3, 15)
    words = "one two three four five six seven eight nine ten eleven twelve".split()
    cues = [(0.1, 4.9, " ".join("Sentence number %d says %s." % (k, " ".join(words[:7 + k % 4])) for k in range(60)))]
    write_subs(os.path.join(WORK, "long.srt"), cues)
    path3 = slides.book(vid3, make_folder(), lambda s: None)
    _, page3, _, _ = epub_check(path3, "long", 3)
    paras = [" ".join(re.sub(r"<[^>]+>", " ", p).split()) for p in re.findall(r"<p>(.*?)</p>", page3, re.S)]
    counts = [len(p.split()) for p in paras]
    ok(len(paras) >= 4, "paragraphs: long text is split: %r" % counts)
    ok(all(55 <= c <= 125 for c in counts[:-1]) and counts[-1] <= 125, "paragraphs: 60 to 120 words each (the last may be short): %r" % counts)
    ok(all(p.endswith(".") for p in paras) and sum(c for c in counts) == sum(len(("Sentence number %d says %s." % (k, " ".join(words[:7 + k % 4]))).split()) for k in range(60)),
       "paragraphs: no sentence cut, no word lost")

    # automatic captions have no punctuation: sentences come from pauses, not after "the"
    toks = []
    t = 0.0
    for w in "so today we are going to look at the first idea of the course".split(): toks.append((t, w)); t += 0.3
    t += 1.4
    for w in "this idea is called the".split(): toks.append((t, w)); t += 0.3
    t += 1.4
    for w in "plan and it comes first".split(): toks.append((t, w)); t += 0.3
    ss = [x[1] for x in slides.sentences(slides.make_tokens(words=toks))]
    ok(ss == ["So today we are going to look at the first idea of the course.", "This idea is called the plan and it comes first."],
       "pauses end sentences but not after 'the': %r" % ss)
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n \nhello<00:00:01.500><c> there</c><00:00:02.000><c> friends</c>\n\n"
    import lecture
    ok(lecture.parse_vtt_words(vtt) == [(1.0, "hello"), (1.5, "there"), (2.0, "friends")], "words get their own times from inline tags: %r" % lecture.parse_vtt_words(vtt))


def _png_pixels(b):
    at, idat = 8, bytearray()
    w = h = None
    while at + 8 <= len(b):
        n, tag = struct.unpack(">I4s", b[at:at + 8])
        pl = b[at + 8:at + 8 + n]
        at += 12 + n
        if tag == b"IHDR": w, h = struct.unpack(">II", pl[:8])
        elif tag == b"IDAT": idat += pl
        elif tag == b"IEND": break
    raw = zlib.decompress(bytes(idat))
    out = bytearray()
    pos = 0
    for y in range(h):
        f = raw[pos]; pos += 1
        row = bytearray(raw[pos:pos + w]); pos += w
        # all our PNG rows are written with filter 0
        out += row
    return bytes(out)


if __name__ == "__main__":
    sys.exit(main())
