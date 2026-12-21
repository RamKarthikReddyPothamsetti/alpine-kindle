"""Turn a lecture video (or a web address of one) into a book of slides: an EPUB for the Kindle's Books."""
import html, io, math, os, re, select, shutil, signal, struct, subprocess, sys, tempfile, threading, time, uuid, zipfile, zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import epub, lecture

YTDLP_LIMIT = 20 * 60          # seconds a download may take
MAX_BYTES = 3 * 1024 ** 3      # bytes yt-dlp may write
MAX_BOOK = 60 * 1000 * 1000    # bytes of the EPUB (under 60 MB)
TELL_EVERY = 10.0              # seconds between progress lines during a download
SLIDE_WIDTH, SLIDE_HEIGHT = 1072, 1408
MIN_SECONDS = 4.0
PORTRAIT_EVERY = 120.0         # a video without slides: one picture about every 2 minutes

X = "{http://www.w3.org/1999/xhtml}"
ET.register_namespace("", X[1:-1])
CSS = """body { font-family: serif; line-height: 1.35; margin: 0 4%; }
h1 { font-size: 1.55em; line-height: 1.15; margin: 0.5em 0 0.8em; }
img { display: block; width: 100%; max-width: 100%; height: auto; margin: 0 0 0.7em; }
p { margin: 0 0 0.7em; }
div.slide { margin: 0 0 2em; }
"""


def _esc(s):
    return xml_escape(re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", s or ""), {'"': "&quot;"})


# ---- source: a file, or a download with yt-dlp -----------------------------------------------------------

def _size_arg(n):
    for unit, div in (("G", 1024 ** 3), ("M", 1024 ** 2), ("K", 1024)):
        if n >= div and n % div == 0: return "%d%s" % (n // div, unit)
    return str(int(n))


def _ytdlp():
    path = shutil.which("yt-dlp")
    if path: return path
    path = "/opt/homebrew/bin/yt-dlp"
    if os.path.isfile(path) and os.access(path, os.X_OK): return path
    raise ValueError("yt-dlp was not found")


def _is_address(source):
    return bool(re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*://", source)) or source.startswith("www.")


def _dir_size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try: total += os.path.getsize(os.path.join(root, name))
            except OSError: pass
    return total


def _kill(proc):
    try: os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try: proc.kill()
        except OSError: pass
    try: proc.wait(timeout=5)
    except Exception:
        pass


def _download(source, work, report):
    """Runs yt-dlp without a shell; returns (video path, vtt path or None)."""
    cmd = [_ytdlp(), "--no-playlist", "--no-warnings", "--newline",
           "--max-filesize", _size_arg(MAX_BYTES),
           # In pieces (m3u8) first: YouTube refuses the direct files (403) whenever its player is newer than yt-dlp (seen 20 Dec 2026).
           "-f", "bestvideo[height<=720][protocol^=m3u8]/bestvideo[height<=720]/best[height<=720]/best", "-N", "4",
           # English ones only, not those that YouTube translates from another language (en-es-...): for too many questions it refuses them all.
           "--write-subs", "--write-auto-subs", "--sub-langs", "en,en-orig,en-(?![a-z]{2}-).*", "--ignore-errors",
           "--sub-format", "vtt", "--convert-subs", "vtt",
           "-o", os.path.join(work, "%(title)s.%(ext)s"), "--", source]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                cwd=work, start_new_session=True, bufsize=0)
    except OSError as e:
        raise ValueError("cannot run yt-dlp: %s" % e)
    fd, buf, tail = proc.stdout.fileno(), b"", ""
    os.set_blocking(fd, False)
    start = time.monotonic()
    deadline = start + YTDLP_LIMIT
    last_size = 0.0
    too_big = timed_out = False
    progress_told = 0.0

    def line(text):
        nonlocal tail, progress_told
        text = text.strip()
        if not text: return
        tail = text
        m = re.search(r"\[download\]\s+(\d+(?:\.\d+)?)\s*%", text)
        if not m: m = re.match(r"(\d+(?:\.\d+)?)\s*%", text)
        if m:
            pct = int(round(float(m.group(1))))
            now = time.monotonic()
            if progress_told == 0.0 or now - progress_told >= TELL_EVERY:
                progress_told = now
                report.progress("Getting the video: %d %%" % pct)

    try:
        while True:
            now = time.monotonic()
            if now >= deadline:
                timed_out = True
                _kill(proc)
                break
            if now - last_size >= 0.15:
                last_size = now
                if _dir_size(work) > MAX_BYTES:
                    too_big = True
                    _kill(proc)
                    break
            ready, _, _ = select.select([fd], [], [], min(0.05, max(0.0, deadline - now)))
            if ready:
                try: chunk = os.read(fd, 65536)
                except BlockingIOError: chunk = None
                except OSError: chunk = b""
                if chunk == b"":
                    # end of output: wait for the process, unless it hangs with the pipe closed
                    while proc.poll() is None and time.monotonic() < deadline:
                        if time.monotonic() - last_size >= 0.15:
                            last_size = time.monotonic()
                            if _dir_size(work) > MAX_BYTES: too_big = True; _kill(proc); break
                        time.sleep(0.02)
                    break
                if chunk:
                    buf += chunk
                    parts = re.split(rb"[\r\n]+", buf)
                    buf = parts.pop()
                    for part in parts:
                        line(part.decode("utf-8", "replace"))
            elif proc.poll() is not None:
                # process gone: read what is left in the pipe
                while True:
                    try: chunk = os.read(fd, 65536)
                    except (BlockingIOError, OSError): break
                    if not chunk: break
                    buf += chunk
                break
            if proc.poll() is not None:
                while True:
                    try: chunk = os.read(fd, 65536)
                    except (BlockingIOError, OSError): break
                    if not chunk: break
                    buf += chunk
                break
        if buf:
            for part in re.split(rb"[\r\n]+", buf):
                line(part.decode("utf-8", "replace"))
        if not timed_out and not too_big:
            try: rc = proc.wait(timeout=max(0.05, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                timed_out = True; _kill(proc); rc = -1
        else:
            rc = proc.poll()
    finally:
        try: proc.stdout.close()
        except OSError: pass
        if proc.poll() is None: _kill(proc)

    if timed_out: raise ValueError("yt-dlp took too long (limit %s seconds)" % YTDLP_LIMIT)
    if too_big or _dir_size(work) > MAX_BYTES: raise ValueError("the video is larger than %s" % _size_arg(MAX_BYTES))
    if not progress_told and rc == 0:
        report.progress("Getting the video: 100 %")
    files = []
    for root, _dirs, names in os.walk(work):
        for name in names: files.append(os.path.join(root, name))
    vtts = [p for p in files if p.lower().endswith(".vtt")]
    skip = (".vtt", ".srt", ".json", ".part", ".ytdl", ".description", ".jpg", ".jpeg", ".webp", ".png", ".txt")
    exts = (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".flv", ".ts", ".3gp", ".mpg", ".mpeg", ".ogv")
    videos = [p for p in files if p.lower().endswith(exts)]
    if not videos:
        for p in files:
            if p.lower().endswith(skip): continue
            try: lecture.probe(p); videos.append(p)
            except ValueError: pass
    if not videos: raise ValueError("yt-dlp failed: %s" % (tail or ("exit code %s" % rc)) if rc else "yt-dlp gave no video")
    video = max(videos, key=lambda p: (os.path.getsize(p), p))
    vtt = None
    if vtts:
        def pref(p):
            n = os.path.basename(p).lower()
            auto = "-orig." in n or ".orig." in n or ".auto." in n or "automatic" in n
            return (0 if auto else 1, 0 if ".en." in n else 1, -len(n), p)
        vtt = max(vtts, key=pref)
    return video, vtt


def _parse_vtt(path):
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f: return lecture.parse_vtt(f.read())
    except OSError:
        return []


# ---- subtitles: repeats of automatic captions become one line, words become whole sentences ----------------

def _norm_word(w): return lecture._norm_word(w)


def clean_cues(cues):
    """Drop rolling repeats: cue N+1 that starts with the end of what is already said keeps only the news."""
    return lecture.clean_cues(cues)


PAUSE = 0.5            # seconds of silence (more than the word needs) that end a sentence in text without punctuation
LONG_SENTENCE = 60     # words; a sentence of automatic captions is cut at the next pause after this
PARA_MIN, PARA_MAX = 60, 120   # words in a paragraph
FILLERS = {"um", "uh", "umm", "uhh", "uhm", "er", "erm", "hmm", "mm", "mmm"}
SOUNDS = re.compile(r"^\(?(?:laughter|laughs|applause|music|silence|noise|inaudible|crosstalk|sighs?|coughs?|chuckles?|"
                    r"clears throat|squeaking|clicking|rustling|typing|beeping)\)?[.,]?$", re.I)
# words after which a sentence does not end (so a pause there is only a breath)
NOEND = set("a an the of to for in on at by with from and or but so that which who whom whose is are was were be been am i we they "
            "my our your their his her its as if than because while when where about into onto over under have has had will would can could should "
            "do does did".split())
ABBREV = {"mr.", "mrs.", "ms.", "dr.", "prof.", "e.g.", "i.e.", "etc.", "vs.", "fig.", "no.", "st.", "approx."}


class Tokens(list):
    """Words of the talk; cue_mode: their times were spread over whole cues (a gap between cues is then a good place for a sentence end)."""
    cue_mode = False


def make_tokens(cues=None, words=None):
    """The talk as [(start second, word, silence before it)]. words (with their own times) win over cues (times spread over the cue)."""
    toks = Tokens()
    toks.cue_mode = not words
    if words:
        prev = None
        for t, w in words:
            pause = 0.0
            if prev is not None:
                pt, pw = prev
                pause = max(0.0, (t - pt) - (0.12 + 0.065 * len(re.sub(r"\W", "", pw))))
            toks.append((t, w, pause))
            prev = (t, w)
    else:
        last_end = None
        for a, b, text in cues or []:
            ws = text.split()
            for i, w in enumerate(ws):
                pause = 0.0
                if i == 0 and last_end is not None:
                    pause = max(0.0, a - last_end)
                toks.append((a + (b - a) * i / float(len(ws)), w, pause))
            last_end = b
    # sounds in brackets, music notes, speaker marks and fillers are no speech
    out, i, carry = Tokens(), 0, 0.0
    out.cue_mode = toks.cue_mode
    while i < len(toks):
        t, w, p = toks[i]
        skip = 0
        if w.startswith("["):
            for j in range(i, min(len(toks), i + 8)):
                if toks[j][1].endswith("]") or "]" in toks[j][1]:
                    skip = j - i + 1
                    break
        elif w.startswith("(") and not w.endswith(")"):
            for j in range(i + 1, min(len(toks), i + 4)):
                if toks[j][1].endswith(")") and SOUNDS.match(" ".join(x[1] for x in toks[i:j + 1])):
                    skip = j - i + 1
                    break
        elif SOUNDS.match(w) and w.startswith("("):
            skip = 1
        elif "\u266a" in w or w in (">>", ">>>"):
            skip = 1
        elif re.sub(r"[^\w]", "", w).lower() in FILLERS:
            skip = 1
        if skip:
            carry = max(carry, p)
            i += skip
            continue
        out.append((t, w, max(p, carry)))
        carry = 0.0
        i += 1
    return out


def _ends_sentence(w, nxt):
    if not w or w[-1] not in ".?!" and not re.search(r"[.?!][\"')\]]$", w):
        return False
    core = w.rstrip("\"')]")
    if core[-1:] in "?!":
        return True
    if core.lower() in ABBREV or re.match(r"^\d+\.$", core) or re.search(r"\w\.\w", core):
        return False
    return True


def sentences(tokens):
    """[(start second, text)]: by the punctuation when there is some, else by the pauses (text of automatic captions has none)."""
    if not tokens:
        return []
    ends = sum(1 for _t, w, _p in tokens if w[-1:] in ".?!")
    punctuated = ends >= max(3, len(tokens) / 80.0)
    out, cur = [], []

    def close():
        if not cur: return
        text = " ".join(w for _t, w, _p in cur)
        if not punctuated or not re.search(r"[.?!][\"')\]]*$", text):
            m = re.search(r"[A-Za-z]", text)
            if m and not punctuated:
                text = text[:m.start()] + text[m.start()].upper() + text[m.start() + 1:]
            text = re.sub(r"[,;:]$", "", text) + ("." if not re.search(r"[.?!][\"')\]]*$", text) else "")
        out.append((cur[0][0], text))
        cur.clear()

    for i, (t, w, p) in enumerate(tokens):
        if cur and not punctuated:
            n = len(cur)
            last = re.sub(r"[^\w']", "", cur[-1][1]).lower()
            cue = getattr(tokens, "cue_mode", False)
            if n >= 2 * LONG_SENTENCE or (last not in NOEND and ((cue and p >= 0.3 and n >= 2) or (p >= PAUSE and n >= 5) or (p >= 0.3 and n >= 25) or (p >= 0.15 and n >= LONG_SENTENCE))):
                close()
        cur.append((t, w, p))
        if punctuated:
            nxt = tokens[i + 1][1] if i + 1 < len(tokens) else ""
            if _ends_sentence(w, nxt) or len(cur) >= 2 * LONG_SENTENCE and w.endswith(","):
                close()
    close()
    return out


def paragraphs_of(sents):
    """Sentences (never cut) into paragraphs of about 60 to 120 words."""
    paras, cur, n = [], [], 0
    for text in sents:
        k = len(text.split())
        if cur and n >= PARA_MIN - 20 and n + k > PARA_MAX:
            paras.append(cur); cur, n = [], 0
        cur.append(text); n += k
        if n >= PARA_MIN:
            paras.append(cur); cur, n = [], 0
    if cur:
        if paras and n < 25 and sum(len(x.split()) for x in paras[-1]) + n <= PARA_MAX + 20:
            paras[-1].extend(cur)
        else:
            paras.append(cur)
    return [" ".join(p) for p in paras]


def _fill_text(sections, tokens):
    """A sentence belongs to the section in which it begins (words before the first section go to it); paragraphs of whole sentences."""
    import bisect
    starts = [sec["start"] for sec in sections]
    got = [[] for _ in sections]
    for t, text in sentences(tokens):
        k = max(0, bisect.bisect_right(starts, t + 1e-6) - 1)
        got[k].append(text)
    for sec, mine in zip(sections, got):
        pars = paragraphs_of(mine)
        sec["paragraphs"], sec["text"] = pars, " ".join(pars)


# ---- PNG: read a grey slide and write fewer levels ---------------------------------------------------------

def _read_png_grey(path):
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError("not a PNG: " + path)
    at, idat = 8, bytearray()
    w = h = depth = ctype = None
    while at + 8 <= len(data):
        n, tag = struct.unpack(">I4s", data[at:at + 8])
        payload = data[at + 8:at + 8 + n]
        at += 12 + n
        if tag == b"IHDR": w, h, depth, ctype = struct.unpack(">IIBB", payload[:10])
        elif tag == b"IDAT": idat += payload
        elif tag == b"IEND": break
    if depth != 8 or ctype != 0 or not w or not h: raise ValueError("slide is not 8-bit grey PNG: " + path)
    raw = zlib.decompress(bytes(idat))
    stride, out, prev, pos = w, bytearray(), bytearray(w), 0
    for _y in range(h):
        f = raw[pos]; pos += 1
        row = bytearray(raw[pos:pos + stride]); pos += stride
        if f == 1:
            for i in range(1, stride): row[i] = (row[i] + row[i - 1]) & 255
        elif f == 2:
            for i in range(stride): row[i] = (row[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                a = row[i - 1] if i else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = row[i - 1] if i else 0; b = prev[i]; c = prev[i - 1] if i else 0
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 255
        elif f != 0:
            raise ValueError("unknown PNG filter")
        out += row; prev = row
    return w, h, bytes(out)


def _read_talk(path):
    """(cues, words) of a subtitle file: words with their own times when the file has them, else cues without rolling repeats."""
    if not path: return [], []
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f: text = f.read()
    except OSError:
        return [], []
    cues = clean_cues((lecture.parse_srt if path.lower().endswith(".srt") else lecture.parse_vtt)(text))
    return cues, ([] if path.lower().endswith(".srt") else lecture.parse_vtt_words(text))


# ---- the EPUB -----------------------------------------------------------------------------------------------

def _time_text(t):
    t = max(0, int(round(t)))
    h, t = divmod(t, 3600)
    m, s = divmod(t, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def _first_words(text, count=5):
    words = text.split()
    return " ".join(words[:count])


def _make_epub(title, sections):
    title = title or "Slides"
    page = ['<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title>'
            '<link rel="stylesheet" type="text/css" href="style.css"/></head><body>\n<h1>%s</h1>\n' % (_esc(title), _esc(title))]
    images, image_names, image_by_path = [], {}, {}
    points = []
    for i, sec in enumerate(sections, 1):
        img_path = sec["image"]
        if img_path not in image_by_path:
            n = len(images) + 1
            name = "img/%02d.png" % n
            image_names[img_path] = name
            image_by_path[img_path] = name
            images.append((name, open(img_path, "rb").read()))
        name = image_names[img_path]
        sid = "s%d" % i
        page.append('<div class="slide" id="%s"><img src="%s" alt="Slide %d"/>' % (sid, name, i))
        for para in sec.get("paragraphs") or []:
            if para.strip(): page.append("<p>%s</p>" % _esc(para))
        page.append("</div>\n")
        words = _first_words(sec.get("text") or "")
        label = _time_text(sec["start"]) + ((" " + words) if words else "")
        points.append((i, sid, label))
    page.append("</body></html>\n")
    page = "".join(page)

    ident = "urn:uuid:%s" % uuid.uuid5(uuid.NAMESPACE_URL, "alpine-slides:" + title)
    items = "".join('<item id="i%d" href="%s" media-type="image/png"/>' % (n, name) for n, (name, _d) in enumerate(images, 1))
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:language>en</dc:language>'
           '<dc:identifier id="id">%s</dc:identifier></metadata><manifest><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
           '<item id="page" href="page.xhtml" media-type="application/xhtml+xml"/><item id="css" href="style.css" media-type="text/css"/>%s</manifest>'
           '<spine toc="ncx"><itemref idref="page"/></spine></package>\n') % (_esc(title), _esc(ident), items)
    ncx = ('<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head>'
           '<meta name="dtb:uid" content="%s"/></head><docTitle><text>%s</text></docTitle><navMap>%s</navMap></ncx>\n') % (
        _esc(ident), _esc(title),
        "".join('<navPoint id="n%d" playOrder="%d"><navLabel><text>%s</text></navLabel><content src="page.xhtml#%s"/></navPoint>'
                % (i, i, _esc(label), sid) for i, sid, label in points))
    box = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
           '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    for text in (page, opf, ncx):
        ET.fromstring(text.encode("utf-8"))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        for name, data in (("META-INF/container.xml", box), ("OEBPS/content.opf", opf), ("OEBPS/toc.ncx", ncx),
                           ("OEBPS/page.xhtml", page), ("OEBPS/style.css", CSS)):
            z.writestr(name, data, zipfile.ZIP_DEFLATED)
        for name, data in images:
            z.writestr("OEBPS/" + name, data, zipfile.ZIP_STORED)
    return out.getvalue()


# ---- movie analysis: slides or a talking person -----------------------------------------------------------

def _moving_ratio(video, duration):
    """Share of 1 s samples whose mean grey picture changes by more than 2 % of the picture."""
    if not duration or duration < 2.0: return 0.0
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", video, "-an", "-sn", "-dn",
           "-vf", "fps=1,scale=64:36:flags=area,format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return 0.0
    size = 64 * 36
    frames = [p.stdout[i:i + size] for i in range(0, len(p.stdout) - size + 1, size)]
    if len(frames) < 2: return 0.0
    changed = 0
    for a, b in zip(frames, frames[1:]):
        diff = sum(1 for x, y in zip(a, b) if abs(x - y) > 20)
        if diff >= size * 0.02: changed += 1
    return changed / float(len(frames) - 1)


class _Progress:
    def __init__(self, tell):
        self.tell = tell
        self.last = 0.0
        self.last_text = None

    def phase(self, text):
        if not self.tell or text == self.last_text: return
        self.last_text, self.last = text, time.monotonic()
        self.tell(text)

    def progress(self, text):
        if not self.tell: return
        now = time.monotonic()
        if self.last_text is None or not self.last_text.startswith("Getting the video") or now - self.last >= TELL_EVERY:
            self.last, self.last_text = now, text
            self.tell(text)


def _title_of(video, source):
    stem = os.path.splitext(os.path.basename(video))[0]
    if "%(" in stem or not stem.strip():
        stem = os.path.splitext(os.path.basename(source.split("?")[0].rstrip("/")))[0] or "Slides"
    title = epub.file_name(stem)
    return title or "Slides"


def _out_path(folder, title):
    base, i = title, 2
    path = os.path.join(folder, base + ".epub")
    while os.path.lexists(path):
        path = os.path.join(folder, "%s %d.epub" % (base, i)); i += 1
    return path


def book(source, folder, tell):
    """Make an EPUB from a video file or web address; returns its path. tell(text) gets short progress lines."""
    source = str(source)
    folder = str(folder)
    report = _Progress(tell)
    made_folder = not os.path.exists(folder)
    os.makedirs(folder, exist_ok=True)
    work = tempfile.mkdtemp(prefix=".slides-", dir=folder)
    temp_out = out_path = None
    done = placed = False
    old_handlers = {}
    if threading.current_thread() is threading.main_thread():
        def stopped(_sig, _frame): raise KeyboardInterrupt
        for sig in (signal.SIGTERM, signal.SIGHUP):
            try: old_handlers[sig] = signal.signal(sig, stopped)
            except (ValueError, OSError): pass
    try:
        if _is_address(source):
            video, vtt = _download(source, work, report)
            title = _title_of(video, source)
        else:
            if not os.path.isfile(source): raise ValueError("file not found: " + source)
            video = source
            vtt = lecture.find_subtitles(video)
            title = _title_of(video, source)
        cues, words = _read_talk(vtt)
        tokens = make_tokens(cues, words)
        w, h, duration = lecture.probe(video)
        report.phase("Looking for slides")
        slides_dir = os.path.join(work, "slides")
        data = None
        build_error = None
        try:
            data = lecture.build_slides(video, slides_dir, SLIDE_WIDTH, SLIDE_HEIGHT, book=True, cues=cues)
        except ValueError as e:
            build_error = e
        # a film without slides whose picture keeps moving: stills are no use, one picture every PORTRAIT_EVERY seconds instead
        no_slides = False
        total = float((data or {}).get("seconds") or duration or 0)
        if data is not None and data.get("film") == "board" and total and _moving_ratio(video, total) >= 0.5:
            no_slides = True
        elif data is None and build_error is not None:
            if total and _moving_ratio(video, total) >= 0.5: no_slides = True
            else: raise build_error
        sections = []
        if not no_slides:
            if not data or not data.get("slides"): raise build_error or ValueError("no slides were found in the video")
            raw = []
            for s in data["slides"]:
                img = os.path.join(slides_dir, s["file"])
                if not os.path.isfile(img): raise ValueError("a slide picture is missing")
                raw.append({"start": float(s["start"]), "end": float(s["end"]), "image": img})
            _fill_text(raw, tokens)
            for sec in raw:
                if sec["end"] - sec["start"] < MIN_SECONDS - 1e-6 and not sec["text"].strip(): continue
                sections.append(sec)
        else:
            dur = float(duration or (data or {}).get("seconds") or 0)
            if dur <= 0: raise ValueError("video length is unknown")
            pdir = os.path.join(work, "portrait")
            os.makedirs(pdir, exist_ok=True)
            n = max(1, int(dur // float(PORTRAIT_EVERY)))
            if dur - n * float(PORTRAIT_EVERY) >= 0.25 * PORTRAIT_EVERY: n += 1  # a short rest is not a stretch of its own
            for i in range(n):
                start = i * float(PORTRAIT_EVERY)
                end = dur if i == n - 1 else min(dur, start + float(PORTRAIT_EVERY))
                t = max(start, end - 1.0)  # the end of the stretch: the board is fullest then, and the first frame of a film is often black
                img = os.path.join(pdir, "%04d.png" % (i + 1))
                lecture.book_picture(video, min(t, max(0.0, dur - 0.01)), w, h, SLIDE_WIDTH, img)
                sections.append({"start": start, "end": end, "image": img})
            _fill_text(sections, tokens)
        report.phase("Saving")
        images = []
        for sec in sections:
            if sec["image"] not in images: images.append(sec["image"])
        levels = 16
        blob = _make_epub(title, sections)
        while len(blob) >= MAX_BOOK and levels > 2:
            levels //= 2
            for img in images:
                iw, ih, px = _read_png_grey(img)
                lecture.write_png(img, px, iw, ih, levels=levels)
            blob = _make_epub(title, sections)
        if len(blob) >= MAX_BOOK:
            raise ValueError("the book is still over %d bytes with the fewest greys" % MAX_BOOK)
        fd, temp_out = tempfile.mkstemp(prefix=".slides-", suffix=".epub.part", dir=folder)
        with os.fdopen(fd, "wb") as f:
            f.write(blob); f.flush(); os.fsync(f.fileno())
        while True:
            out_path = _out_path(folder, title)
            try:
                os.link(temp_out, out_path); placed = True; break
            except FileExistsError:
                continue
        os.unlink(temp_out); temp_out = None
        done = True
        return out_path
    finally:
        for sig, handler in old_handlers.items():
            try: signal.signal(sig, handler)
            except (ValueError, OSError): pass
        if temp_out:
            try: os.unlink(temp_out)
            except OSError: pass
        if not done and placed and out_path:
            try: os.unlink(out_path)
            except OSError: pass
        shutil.rmtree(work, ignore_errors=True)
        if not done and made_folder:
            try: os.rmdir(folder)
            except OSError: pass
