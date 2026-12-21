"""Real films on the Kindle (contract: apps/SPEC-video.md): ffmpeg reads the film, film.c makes dots of it, mpv plays the sound here on
the Mac and is the clock. One line of processes for each place in the film: a jump ends the old one and starts a new one."""
import atomic, collections, contextlib, fcntl, hashlib, json, math, os, re, secrets, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time
import lecture

PORT = 18081
LINE = 1000                        # bytes in a line from the app
RATES = (24, 18, 12)               # fields a second; the app may ask for fewer (`view`): its display is slower with strong dots and in the cold
SPEEDS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)   # playback speeds the player offers
def rates(most): return [most, *(r for r in RATES if r < most * .9)] if most < RATES[0] else list(RATES)
FIELDS = 4
AHEAD, START, REFILL = 8000, 1000, 2000   # ms of fields: at most ahead of the sound; before it starts; before it goes on after a hole
STORE = 12 << 20                   # bytes of fields that the app has room for (it keeps 14 MB)
BEAT, KEEP = 0.5, 5.0              # seconds between two clock messages, and between two notes of the place
HIGH = 720                         # lines of a picture from the net
LOOKS = 6                          # places where black bars are looked for
WAIT = 60                          # seconds that yt-dlp may take
SITE = "https?://"
Z = signal.SIGKILL                 # nothing here has anything to save


class Trouble(Exception): """Its text is for him, in plain English."""


def tool(name):
    path = os.environ.get("ALPINE_" + name.upper().replace("-", "")) or shutil.which(name) or "/opt/homebrew/bin/" + name
    if not os.access(path, os.X_OK): raise Trouble("%s is missing on the Mac." % name)
    return path

def film_tool():
    """film.c, compiled once into the cache folder."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "film.c")
    with open(src, "rb") as f, open(os.path.join(os.path.dirname(src), "ground.h"), "rb") as g: name = "film-" + hashlib.sha1(f.read() + g.read()).hexdigest()[:12]
    folder = os.environ.get("ALPINE_CACHE") or os.environ.get("ALPINE_CACHE_DIR") or os.path.expanduser("~/Library/Caches/alpine")
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
        try:
            subprocess.run(["cc", "-O3", "-Wall", "-o", tmp, src, "-lm"], check=True, timeout=60, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.replace(tmp, path)
        except (OSError, subprocess.SubprocessError): raise Trouble("The film program could not be made on the Mac (cc).")
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    return path

def start(cmd, **more):
    """A child in a group of its own, so that Ctrl-C reaches only us and we end it in good order."""
    return subprocess.Popen(cmd, **{"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL, "start_new_session": True, **more})

def kill(p):
    if p.poll() is None:
        try: os.killpg(p.pid, Z)
        except OSError: pass
    try: p.wait(timeout=2)
    except subprocess.TimeoutExpired: pass

def clean(text, most=190):
    """One line without odd characters, not longer than `most` bytes."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", text or "").strip()
    return text.encode("utf-8", "ignore")[:most].decode("utf-8", "ignore")

def for_log(text): return clean(re.sub(r"\w+://\S+", "(address)", text), 300)   # addresses of streams carry keys


# ---- what a film is ---------------------------------------------------------------------------------------------------

def given(head):   # what a site wants to hear, for ffmpeg
    out = []
    if head.get("User-Agent"): out += ["-user_agent", head["User-Agent"]]
    if head.get("Referer"): out += ["-referer", head["Referer"]]
    return out

def source_args(s):
    """The input for ffmpeg and ffprobe. An address gets a limit, so that a dead net ends in an error."""
    if s["net"]: return ["-rw_timeout", "12000000", *given(s.get("head", {})), "-i", s["picture"]]
    return ["-i", "file:" + s["picture"]]

def probe(s):
    """What ffprobe knows: size as it is seen, sound, text tracks, length."""
    args = source_args(s)
    try: got = subprocess.run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired: raise Trouble("The film does not answer.")
    try: d = json.loads(got.stdout or b"{}")
    except ValueError: d = {}
    video = [x for x in d.get("streams", []) if x.get("codec_type") == "video" and not x.get("disposition", {}).get("attached_pic") and x.get("width") and x.get("height")]
    if not video: raise Trouble("This is not a film that I can read.")
    v = video[0]
    w, h = v["width"], v["height"]
    try: a, b = map(int, v.get("sample_aspect_ratio", "1:1").split(":")); sar = a / b if a > 0 and b > 0 else 1
    except (ValueError, ZeroDivisionError): sar = 1
    turn = next((x["rotation"] for x in v.get("side_data_list", []) if "rotation" in x), 0)
    if round(turn / 90) % 2: w, h, sar = h, w, 1 / sar
    length = 0
    for x in (d.get("format", {}).get("duration"), v.get("duration")):
        try: length = length or float(x)
        except (TypeError, ValueError): pass
    try: length_ms = int(length * 1000)
    except (OverflowError, ValueError): length_ms = MAX_MS
    if length_ms > MAX_MS: length_ms = MAX_MS
    if length_ms < 0: length_ms = 0
    texts = [x for x in d["streams"] if x.get("codec_type") == "subtitle" and x.get("codec_name") in ("subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text")]
    lang = lambda x: (x.get("tags", {}).get("language") or "").lower()
    english = [x for x in texts if lang(x).startswith("en")] or [x for x in texts if lang(x) in ("", "und")]
    english.sort(key=lambda x: (x.get("disposition", {}).get("forced", 0), x.get("disposition", {}).get("hearing_impaired", 0)))
    return {"w": w, "h": h, "sar": sar, "track": v["index"], "length_ms": length_ms, "sound": any(x.get("codec_type") == "audio" for x in d["streams"]),
            "laced": v.get("field_order", "progressive") not in ("progressive", "unknown"), "text": english[0]["index"] if english else None,
            "title": (d.get("format", {}).get("tags") or {}).get("title", "")}

def is_board(grey):
    """One flat dark shade over most of the picture: black slides, a black drawing board, a dark code editor (film.c: board()), with
    something on it: a black picture says nothing."""
    n = [0] * 320
    for g in grey: n[g] += 1
    most, at = max((sum(n[max(0, i - 6):i + 7]), i) for i in range(71))
    return most > len(grey) * .55 and sum(n[at + 50:]) >= len(grey) * .002

def bars(s, f):
    """The part of the picture without black bars [w, h, x, y], or None; and whether it is mostly white ink on a black board.
    Several places are looked at: one dark scene says nothing."""
    def look(i):
        at = f["length_ms"] / 1000 * (i + 0.5) / LOOKS
        return start([tool("ffmpeg"), "-nostdin", "-hide_banner", "-ss", "%.3f" % at, *source_args(s), "-map", "0:%d" % f["track"], "-frames:v", "6", "-vf", "cropdetect=limit=24:round=2:skip=0:reset=1", "-f", "null", "-",
                      "-map", "0:%d" % f["track"], "-frames:v", "1", "-vf", "scale=160:90:flags=area,format=gray", "-f", "rawvideo", "pipe:1"],
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    kids, boxes, boards, seen, end = [], [], 0, 0, time.time() + 25
    try:
        for i in range(LOOKS): kids.append(look(i))
        for p in kids:
            try: grey, err = p.communicate(timeout=max(0.1, end - time.time()))
            except subprocess.TimeoutExpired: continue
            seen += 1; boards += is_board(grey)
            for m in re.finditer(rb"crop=(-?\d+):(-?\d+):(\d+):(\d+)", err):
                w, h, x, y = map(int, m.groups())
                if w > 16 and h > 16: boxes.append((x, y, x + w, y + h))
    finally:
        for p in kids: kill(p); p.stderr.close(); p.stdout.close()
    board = seen > 0 and boards * 2 >= seen
    if not boxes: return None, board
    x, y, x2, y2 = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    w, h = x2 - x, y2 - y
    return real_bars(w, h, x, y, f["w"], f["h"], board), board

def real_bars(w, h, x, y, W, H, board):
    """[w, h, x, y] if what lies around that part are bars of the film, else None. Bars are as wide on one side as on the other, and the picture fills
    the other direction. A drawing on a black ground is cut nowhere: its empty ground looks like bars, and what is drawn there later was cut off (his, 21 Dec 2026)."""
    full_w, full_h = w >= W * 0.985, h >= H * 0.985
    even = abs(x - (W - w - x)) <= W * 0.02 and abs(y - (H - h - y)) <= H * 0.02
    if board or w > W or h > H or w * h < W * H * 0.45 or full_w == full_h or not even: return None   # dark scenes only, no bars, or a part of the picture
    return [w, h, x, y]


# ---- addresses -----------------------------------------------------------------------------------------------------------

def is_address(source): return bool(re.match(SITE, source)) or source.startswith("www.")

def site_trouble(text):
    """What yt-dlp complains about, for him."""
    for pattern, say in ((r"resolve|getaddrinfo|nodename|unreachable|No route|timed out|Connection (refused|reset)|Unable to connect|Network is", "The Mac has no network, or the site does not answer."),
                         (r"[Pp]rivate|unavailable|removed|not available|404", "This film is not there (any more)."), (r"[Ss]ign in|log ?in|age|bot", "The site wants a sign-in for this film."),
                         (r"Unsupported URL|not a valid URL", "I find no film at this address.")):
        if re.search(pattern, text): return say
    return "The site did not give the film."

def pick(d):
    """Which streams: at most 720 lines, in pieces (m3u8) first: YouTube refuses the direct files whenever its player is newer than yt-dlp."""
    forms = [f for f in d.get("formats") or [d] if re.match(SITE, f.get("url") or "") and not f.get("has_drm") and f.get("protocol") != "mhtml" and f.get("ext") != "mhtml"]
    pieces = lambda f: "m3u8" in (f.get("protocol") or "")
    seen = [(i, f) for i, f in enumerate(forms) if f.get("vcodec") != "none" and f.get("resolution") != "audio only"]
    if not seen: raise Trouble("I find no film at this address.")
    small = [x for x in seen if min(x[1].get("height") or 0, x[1].get("width") or 1e9) <= HIGH] or [min(seen, key=lambda x: x[1].get("height") or 0)]
    picture = max(small, key=lambda x: (pieces(x[1]), x[1].get("height") or 0, (x[1].get("vcodec") or "").startswith("avc"), x[0]))[1]
    heard = [(i, f) for i, f in enumerate(forms) if f.get("vcodec") == "none" or f.get("resolution") == "audio only"]
    heard = [x for x in heard if x[1].get("acodec") != "none" or pieces(x[1])]
    sound = None
    if picture.get("acodec") in (None, "none") and heard: sound = max(heard, key=lambda x: (x[1].get("language_preference") or -1, pieces(x[1]), x[0]))[1]
    elif picture.get("acodec") != "none": sound = picture
    return picture, sound

def resolve(source, held=lambda p: None):
    """Asks yt-dlp for a film behind an address: its streams, and all that yt-dlp knows. held(p) gets the process, so that it can be ended."""
    if source.startswith("www."): source = "https://" + source
    p = start([tool("yt-dlp"), "--ignore-config", "--no-playlist", "--no-warnings", "--socket-timeout", "10", "--retries", "1", "--extractor-retries", "1", "--ignore-no-formats-error", "-J", "--", source], stderr=subprocess.PIPE)
    held(p)
    try: out, err = p.communicate(timeout=WAIT)
    except subprocess.TimeoutExpired: raise Trouble("The site does not answer.")
    finally: kill(p)
    try: d = json.loads(out)
    except ValueError: d = None
    if not isinstance(d, dict): raise Trouble(site_trouble(err.decode("utf-8", "replace")))
    if d.get("entries") is not None:
        if not d["entries"]: raise Trouble("I find no film at this address.")
        d = d["entries"][0]
    if d.get("is_live"): raise Trouble("This is live: only finished films work.")
    if not d.get("formats") and not d.get("url"): raise Trouble(site_trouble(err.decode("utf-8", "replace")))
    picture, sound = pick(d)
    ends = [int(m[1]) for f in (picture, sound) if f for m in [re.search(r"[?&/]expire[=/](\d{9,11})", f["url"])] if m]
    return {"net": True, "picture": picture["url"], "sound": sound and sound["url"], "head": picture.get("http_headers") or {}, "until": min(ends + [time.time() + 3600]) - 300}, d


# ---- the list of films ----------------------------------------------------------------------------------------------------

class Films:
    """run/films.json, newest first. The service and `alpine video` both write it: every change is made under a lock."""
    def __init__(self, folder):
        os.makedirs(folder, 0o700, exist_ok=True); os.chmod(folder, 0o700)
        self.path = os.path.join(folder, "films.json")

    def all(self):
        try:
            with open(self.path, encoding="utf-8") as f: raw = json.load(f)
        except (OSError, ValueError, TypeError, UnicodeError): return []
        if not isinstance(raw, list): return []
        out = []
        for x in raw:
            if not isinstance(x, dict) or not isinstance(x.get("id"), str): continue
            id = re.sub(r"[\x00-\x1f\x7f-\x9f\t\r\n]", "", x["id"])
            if not id: continue
            title = x.get("title") if isinstance(x.get("title"), str) else "Film"
            try:   # a crop from before 21 Dec 2026 may have cut off a part of the picture
                if x.get("bars") and not real_bars(*x["bars"], x["w"], x["h"], x.get("board")): x["bars"] = None
            except (TypeError, KeyError, ValueError): x["bars"] = None
            length = x.get("length_ms")
            if isinstance(length, bool) or not isinstance(length, (int, float)) or not math.isfinite(length) or length < 0: length = 0
            else: length = int(length)
            source = x.get("source") if isinstance(x.get("source"), str) else ""
            place = x.get("place_ms", 0)
            if isinstance(place, bool) or not isinstance(place, (int, float)) or not math.isfinite(place) or place < 0: place = 0
            else: place = int(place)
            row = dict(x); row.update({"id": id, "title": title, "length_ms": length, "source": source, "place_ms": place})
            out.append(row)
        return out

    def get(self, id): return next((f for f in self.all() if f["id"] == id), None)

    @contextlib.contextmanager
    def change(self):
        with open(os.open(self.path + ".lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600), "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if os.path.lexists(self.path) and not self.all():
                bad = False
                try:
                    with open(self.path, encoding="utf-8") as f: text = f.read().strip()
                    if text != "[]": bad = True
                except (OSError, ValueError, TypeError, UnicodeError): bad = True
                if bad:
                    dest, i = self.path + ".broken", 2
                    while os.path.lexists(dest):
                        dest = self.path + ".broken.%d" % i; i += 1
                    try: os.replace(self.path, dest)   # never write over what we cannot read
                    except OSError: pass
            films = self.all()
            yield films
            atomic.write(self.path, json.dumps(films, ensure_ascii=False, indent=1))

    def place(self, id, ms):
        with self.change() as films:
            for f in films:
                if f["id"] == id: f["place_ms"] = int(ms)

    def ink(self, id, ink):
        with self.change() as films:
            for f in films:
                if f["id"] == id: f["ink"] = ink

    def remove(self, id):
        """Takes a film off the list; its file or address is never touched."""
        with self.change() as films:
            gone = next((f for f in films if f["id"] == id), None)
            if gone: films[:] = [f for f in films if f["id"] != id]
        return gone

    def mark_seen(self, id):
        with self.change() as films:
            for f in films:
                if f["id"] == id: f["seen"] = True

    def stamp(self):
        try: s = os.stat(self.path); return s.st_mtime_ns, s.st_size
        except OSError: return None

    def add(self, source):
        """Adds a film; it comes to the top, with its old place when it was there already."""
        if is_address(source):
            s, d = resolve(source)
            f = probe(s)
            f["length_ms"] = int((d.get("duration") or 0) * 1000) or f["length_ms"]
            f["title"], f["sound"] = d.get("title") or "Film", bool(s["sound"])
            if source.startswith("www."): source = "https://" + source
        else:
            source = os.path.realpath(os.path.expanduser(source))
            if not os.path.isfile(source): raise Trouble("There is no such file.")
            s = {"net": False, "picture": source, "sound": source}
            f = probe(s)
            f["title"] = f["title"] or os.path.splitext(os.path.basename(source))[0].replace("_", " ")
        if f["length_ms"] < 500: raise Trouble("This film has no length (live, or broken).")
        f["title"], f["source"], (f["bars"], f["board"]) = clean(f["title"]) or "Film", source, bars(s, f)
        with self.change() as films:
            old = next((x for x in films if x.get("source") == source), {})
            films[:] = [{"id": old.get("id") or secrets.token_hex(4), **f, "place_ms": old.get("place_ms", 0)}] + [x for x in films if x is not old]
        return films[0]

def begin_at(f):
    """Where he left it; from the beginning when almost nothing was left."""
    left = f["length_ms"] - f.get("place_ms", 0)
    return 0 if left < 20000 or left < f["length_ms"] * 0.03 else max(0, f.get("place_ms", 0))


# ---- subtitles --------------------------------------------------------------------------------------------------------------

MAX_MS = 0xffffffff
STAMP = r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)"
def parse(text):
    """SRT or VTT as [(from ms, to ms, text)]; the lines stay lines."""
    out = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        m = re.search(STAMP + r"[ \t]*-->[ \t]*" + STAMP + r"[^\n]*(?:\n(.*))?$", block, re.S)
        if not m: continue
        ms = lambda h, mi, s, t: (int(h or 0) * 3600 + int(mi) * 60 + int(s)) * 1000 + int(t.ljust(3, "0")[:3])
        a, b = ms(*m.groups()[:4]), ms(*m.groups()[4:8])
        if a < 0: a = 0
        if b > MAX_MS: b = MAX_MS
        if a >= MAX_MS: continue
        lines = [lecture.clean_cue(re.sub(r"\{\\[^}]*\}", "", l)) for l in (m[9] or "").split("\n")]
        said = "\n".join([l for l in lines if l][:4])
        if said and b > a: out.append((a, b, said))
    return out

def tidy(cues):
    """In order, one at a time: what begins together is shown together, what overlaps ends when the next one begins."""
    out = []
    for a, b, s in sorted(cues, key=lambda c: c[0]):
        a, b = max(0, min(int(a), MAX_MS)), max(0, min(int(b), MAX_MS))
        if b <= a: continue
        if out and a - out[-1][0] < 50:
            if s not in out[-1][2].split("\n"): out[-1] = (out[-1][0], max(b, out[-1][1]), out[-1][2] + "\n" + s)
            continue
        if out and out[-1][1] > a: out[-1] = (out[-1][0], a, out[-1][2])
        out.append((a, b, s.encode("utf-8", "ignore")[:380].decode("utf-8", "ignore")))
    return out

def read_text(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f: return f.read()

def file_cues(f, held):
    base = os.path.splitext(f["source"])[0]
    for path in [x + y for y in (".en.srt", ".srt", ".en.vtt", ".vtt") for x in (base, f["source"])]:
        if os.path.isfile(path): return tidy(parse(read_text(path)))
    if f.get("text") is None: return []
    p = start([tool("ffmpeg"), "-nostdin", "-v", "error", "-i", "file:" + f["source"], "-map", "0:%d" % f["text"], "-f", "srt", "-"])
    held(p)
    try: return tidy(parse(p.communicate(timeout=300)[0].decode("utf-8", "replace")))
    except subprocess.TimeoutExpired: return []
    finally: kill(p)

def net_cues(d, held):
    """The English ones that people wrote, else those that the site heard itself. yt-dlp gets them from what it already knows."""
    written = [k for k in d.get("subtitles") or {} if k == "en" or k.startswith("en-")]
    heard = [k for k in ("en-orig", "en") if k in (d.get("automatic_captions") or {}) and (k == "en-orig" or (d.get("language") or "en").startswith("en"))]
    if not written and not heard: return []
    folder = tempfile.mkdtemp(prefix="alpine-video-")
    try:
        with open(os.path.join(folder, "info.json"), "w") as f: json.dump(d, f)
        p = start([tool("yt-dlp"), "--ignore-config", "--no-warnings", "--socket-timeout", "10", "--skip-download", "--load-info-json", "info.json", "--write-subs" if written else "--write-auto-subs", "--sub-langs", (written or heard)[0],
                   "--sub-format", "vtt", "--ignore-no-formats-error", "-o", "text.%(ext)s"], cwd=folder, stdout=subprocess.DEVNULL)
        held(p)
        try: p.wait(WAIT)
        except subprocess.TimeoutExpired: pass
        finally: kill(p)
        names = [n for n in os.listdir(folder) if n.endswith(".vtt")]
        if not names: return []
        if written: return tidy(parse(read_text(os.path.join(folder, names[0]))))
        import slides
        return tidy([(int(a * 1000), int(b * 1000), s) for a, b, s in slides.clean_cues(lecture.parse_vtt(read_text(os.path.join(folder, names[0]))))])
    finally: shutil.rmtree(folder, ignore_errors=True)


# ---- the picture ------------------------------------------------------------------------------------------------------------

def fit(f, view):
    """Where the film lies in the box, in dots of the screen's memory, and how ffmpeg gets it there. Never stretched: the few dots that
    do not fit the steps of 16 are cut off at the edges."""
    X, Y, W, H, turned, dot = view
    bw, bh, bx, by = f["bars"] or (f["w"], f["h"], 0, 0)
    shape, left = bw * f["sar"] / bh, (X + 7) // 8 * 8
    most_w, most_h = (X + W - left) // dot, H // dot
    long, short = (most_h, most_w) if turned else (most_w, most_h)   # the room as the film sees it
    h = min(short, long / shape); w = h * shape
    if turned: w, h = h, w
    w = max(16, min(round(w / 16) * 16, most_w // 16 * 16)); h = max(2, min(round(h / 2) * 2, most_h // 2 * 2))
    x = min(left + ((X + W - left) - w * dot) // 2 // 8 * 8, X + W - w * dot); y = Y + (H - h * dot) // 2
    cw, ch = (h, w) if turned else (w, h)
    sw, sh = (cw, max(ch, round(cw / shape))) if cw / ch > shape else (max(cw, round(ch * shape)), ch)
    steps = ["yadif=deint=interlaced"] if f.get("laced") else []
    if f["bars"]: steps.append("crop=%d:%d:%d:%d" % (bw, bh, bx, by))
    steps += ["fps=%RATE%:start_time=0", "format=gray", "scale=%d:%d:flags=%s" % (sw, sh, "area" if sw < bw else "bicubic"), "crop=%d:%d" % (cw, ch)]
    if turned: steps.append("transpose=1")
    return {"x": x, "y": y, "w": w, "h": h, "dot": dot, "turned": turned, "steps": ",".join(steps + ["format=gray"])}


PAPER = 1

def paper(f):
    """film.c's way with white ink on black: 0 as filmed, 1 what is drawn on black becomes black ink on white paper, picture by picture, 2 every dark scene does (he asked for it)."""
    return {"paper": 2, "film": 0}.get(f.get("ink"), PAPER)


class Pictures:
    """The fields from one place on: ffmpeg -> film -> a thread that reads them. It holds about 2 s; then the pipes are full and all wait."""
    ROOM = 48
    def __init__(self, gen, s, f, box, rate, at, notify, fields=FIELDS, speed=1):
        self.gen, self.at, self.rate, self.box, self.notify, self.fields, self.speed = gen, at, rate, box, notify, fields, speed
        self.size = box["w"] // 8 * box["h"] // (4 if fields == 4 else 1)
        self.ahead = min(AHEAD, STORE * 1000 // (self.size * rate))
        self.have, self.cond, self.n, self.sent, self.over, self.off = collections.deque(), threading.Condition(), 0, 0, False, False
        self.cue = 0                                       # subtitles sent so far
        self.born = time.monotonic()
        self.err = tempfile.TemporaryFile()
        steps = box["steps"].replace("%RATE%", str(rate))
        if speed != 1: steps = steps.replace("fps=", "setpts=PTS/%g,fps=" % speed, 1)   # one output picture is `speed` times further in the film
        self.ff = start([tool("ffmpeg"), "-nostdin", "-v", "error", "-ss", "%.3f" % (at / 1000), *source_args(s), "-map", "0:%d" % f["track"], "-vf", steps, "-f", "rawvideo", "-"], stderr=self.err)
        try: self.dots = start([film_tool(), *map(str, (box["w"], box["h"], fields, rate * 100, box["x"], box["y"], box["dot"], os.environ.get("ALPINE_DOTS", "blue"), 100, 8 if fields == 4 else 16, paper(f)))], stdin=self.ff.stdout)
        except BaseException: kill(self.ff); raise
        finally: self.ff.stdout.close()                    # only film holds it: when one of the two ends, so does the other; also when we are killed
        threading.Thread(target=self.read, daemon=True).start()

    def time_of(self, n): return self.at + round(n * 1000 / self.rate * self.speed)

    def read(self):
        out = self.dots.stdout
        try:
            out.read(20)                                   # the head: for tools/still.py
            while True:
                b = out.read(self.size)
                if len(b) < self.size: break
                with self.cond:
                    while len(self.have) >= self.ROOM and not self.off: self.cond.wait()
                    if self.off: break
                    self.have.append((self.n % self.fields, self.time_of(self.n), b)); self.n += 1
                self.notify()
        except (OSError, ValueError): pass
        finally:
            out.close()
            self.over = True
            self.notify()

    def take(self):
        with self.cond:
            if not self.have: return None
            self.cond.notify()
            return self.have.popleft()

    def until(self): return self.time_of(self.sent)        # the fields that are sent reach to here
    def done(self): return self.over and not self.have

    def complaint(self):
        try: self.err.seek(0); return for_log(self.err.read(4000).decode("utf-8", "replace"))
        except (OSError, ValueError): return ""

    def stop(self):
        with self.cond: self.off = True; self.have.clear(); self.cond.notify()
        kill(self.ff); kill(self.dots); self.err.close()


# ---- the sound ----------------------------------------------------------------------------------------------------------------

class Sound:
    """mpv without a picture. It is talked to over a line that only the two of us have: when we are gone, it ends by itself."""
    def __init__(self, s, at, log=print, speed=1, mute=False):
        ours, its = socket.socketpair()
        head = s.get("head", {})
        more = ["--user-agent=" + head["User-Agent"]] if head.get("User-Agent") else []
        if head.get("Referer"): more.append("--referrer=" + head["Referer"])
        if os.environ.get("ALPINE_AO"): more.append("--ao=" + os.environ["ALPINE_AO"])   # the tests are silent
        if speed != 1: more.append("--speed=%g" % speed)
        if mute: more.append("--mute=yes")
        try: self.p = start([tool("mpv"), "--no-config", "--no-video", "--no-terminal", "--load-scripts=no", "--ytdl=no", "--sid=no", "--input-media-keys=no", "--input-default-bindings=no", "--keep-open=yes", "--hr-seek=yes", "--pause",
                             "--start=%.3f" % (at / 1000), "--input-ipc-client=fd://%d" % its.fileno(), *more, "--", s["sound"]], stdout=subprocess.DEVNULL, pass_fds=(its.fileno(),))
        except BaseException: ours.close(); raise
        finally: its.close()
        self.line, self.lock, self.n, self.answers = ours, threading.Lock(), 0, {}
        self.loaded, self.want, self.waiting = False, None, True    # waiting: not yet at the place it was sent to
        self.ended, self.starved, self.dead = False, False, False
        threading.Thread(target=self.listen, daemon=True).start()
        for i, name in enumerate(("eof-reached", "paused-for-cache")): self.say("observe_property", i + 1, name)

    def say(self, *command, id=0):
        try:
            with self.lock: self.line.sendall(json.dumps({"command": command, "request_id": id}).encode() + b"\n")
        except OSError: self.dead = True

    def ask(self, name, limit=0.5):
        """A value of mpv and the moment it was true (the middle of the question's way), or (None, 0)."""
        there = threading.Event()
        with self.lock: self.n += 1; id = self.n; self.answers[id] = [there, None, 0]
        t0 = time.monotonic(); self.say("get_property", name, id=id)
        there.wait(limit if not self.dead else 0)
        got = self.answers.pop(id)
        return (got[1], (t0 + got[2]) / 2) if got[2] else (None, 0)

    def listen(self):
        buf = b""
        while True:
            try: more = self.line.recv(65536)
            except OSError: more = b""
            if not more: break
            *lines, buf = (buf + more).split(b"\n")
            for l in lines:
                try: m = json.loads(l)
                except ValueError: continue
                a = self.answers.get(m.get("request_id"))
                if a and "event" not in m: a[1], a[2] = m.get("data") if m.get("error") == "success" else None, time.monotonic(); a[0].set()
                e = m.get("event")
                if e == "property-change":
                    if m.get("name") == "eof-reached": self.ended = m.get("data") is True
                    else: self.starved = m.get("data") is True
                elif e == "playback-restart":
                    self.loaded = True
                    if self.want is not None: at, self.want = self.want, None; self.seek(at)
                    else: self.waiting = False
                elif e == "end-file" and m.get("reason") == "error": self.dead = True
        self.dead = True
        for a in list(self.answers.values()): a[0].set()

    def seek(self, at):
        self.waiting, self.ended = True, False
        if self.loaded: self.say("seek", at / 1000, "absolute+exact")
        else: self.want = at

    def pause(self, yes): self.say("set_property", "pause", yes)
    def set_speed(self, speed): self.say("set_property", "speed", speed)
    def set_mute(self, yes): self.say("set_property", "mute", yes)   # it runs on, so the picture keeps its clock

    def stop(self):
        kill(self.p)
        try: self.line.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.line.close()


class Clock:
    """Where the film is. The sound says it; where there is no sound (none in the film, or it ended before the picture) our own clock runs."""
    def __init__(self, s, at, log=print, speed=1, mute=False):
        self.log, self.base, self.since, self.lock = log, at, None, threading.RLock()   # since: None while it stands
        self.asked = self.moved = time.monotonic()   # asked: the last look by the engine
        self.speed = speed
        self.sound = Sound(s, at, speed=speed, mute=mute) if s.get("sound") else None
        self.heard = self.sound is not None                # the sound is the clock

    def guess(self):
        """Without asking."""
        with self.lock: return self.base + ((time.monotonic() - self.since) * 1000 * getattr(self, "speed", 1) if self.since is not None else 0)

    def place(self, limit=0.05):
        """Asks mpv. In ms."""
        if not self.heard or self.since is None: return self.guess()
        value, at = self.sound.ask("audio-pts", limit)
        with self.lock:
            if value is not None and self.since is not None: self.base, self.since = value * 1000, at
            if self.sound.ended or self.sound.dead:        # it ended, the picture may go on
                if self.sound.dead: self.log("video: the sound stopped working")
                self.base, self.since, self.heard = self.guess(), time.monotonic() if self.since is not None else None, False
        return self.guess()

    def starved(self): return self.heard and self.sound.starved

    def ready(self):
        """Is the sound where it was sent to? After 12 s it goes on without it."""
        if not self.heard or not self.sound.waiting: return True
        if self.sound.dead or self.sound.ended or time.monotonic() - self.moved > 12: self.heard = False; self.log("video: no sound from here on"); return True
        return False

    def seek(self, at):
        with self.lock: self.base, self.since, self.moved = at, None, time.monotonic()
        if self.sound and not self.sound.dead: self.heard = True; self.sound.pause(True); self.sound.seek(at)

    def play(self):
        if self.heard: self.sound.pause(False)
        with self.lock:
            if self.since is None: self.since = time.monotonic()
        # While it stood, mpv called the place of what it had decoded, about 0.2 s too far on; it is right as soon as it runs evenly.
        first, old, end = True, (None, 0), time.monotonic() + 0.5
        sp = getattr(self, "speed", 1)
        while self.heard and time.monotonic() < end:
            new = self.sound.ask("audio-pts", 0.5 if first else 0.05)
            first = False
            if new[0] is not None and old[0] is not None and 0.015 * sp < new[0] - old[0] + 0.005 * sp and abs((new[0] - old[0]) - (new[1] - old[1]) * sp) < 0.012 * max(1.0, sp): break
            old = new; time.sleep(0.025)
        self.place()

    def set_speed(self, speed):
        with self.lock:
            if self.since is not None: self.base, self.since = self.guess(), time.monotonic()
            self.speed = speed
        if self.sound and not self.sound.dead and hasattr(self.sound, "set_speed"): self.sound.set_speed(speed)

    def pause(self):
        at = self.place()                                  # before it stands, see play()
        if self.heard: self.sound.pause(True)
        with self.lock: self.base, self.since = at, None

    def stop(self):
        if self.sound: self.sound.stop()


# ---- the app's line --------------------------------------------------------------------------------------------------------------

def message(kind, body): return kind + struct.pack("<I", len(body)) + body

class App:
    """One app on the Kindle. A thread sends: first what is said to it, then fields; nobody else ever waits for a slow Kindle."""
    def __init__(self, conn):
        self.conn, self.cond, self.said, self.closed = conn, threading.Condition(), collections.deque(), False
        self.film = None                                   # (Pictures, Clock, cues): the fields to send
        self.wait_until, self.hungry = 0, False            # hungry: the sender would send, but there are no fields
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 32768)   # little on the way: a clock message must not be old when it comes
        threading.Thread(target=self.sender, daemon=True).start()

    def say(self, *what):
        """bytes, or a function that makes them at the last moment."""
        with self.cond: self.said += what; self.cond.notify()

    def show(self, film, *what):
        """Other fields from now on; `what` goes before them, and what the old film still wanted to say is gone."""
        with self.cond: self.film = film; self.said += what; self.cond.notify()

    def wake(self):
        with self.cond: self.cond.notify()

    def due(self):
        """In how many seconds the next field may go; None: there is none."""
        if not self.film: return None
        pics, clock, _ = self.film
        self.hungry = not pics.have
        if self.hungry: return None
        ahead = pics.time_of(pics.sent) - clock.guess()
        if ahead >= pics.ahead: return (ahead - pics.ahead) / 1000 if clock.since is not None else None
        return max(0, self.wait_until - time.monotonic()) if ahead > REFILL + 500 else 0   # with enough ahead, in small steps: the line stays free

    def sender(self):
        try:
            while True:
                out = None
                with self.cond:
                    while not self.closed and not self.said:
                        wait = self.due()
                        if wait is not None and wait <= 0: break
                        self.cond.wait(wait if wait is None else max(wait, 0.002))
                    if self.closed: return
                    if self.said: out = self.said.popleft()
                    else: pics, clock, cues = self.film
                if out is not None:
                    if callable(out): out = out()
                    if out: self.conn.sendall(out)
                    continue
                got = pics.take()
                if not got: continue
                field, ms, dots = got
                head = b""
                while pics.cue < len(cues) and cues[pics.cue][0] <= ms + 100:
                    a, b, text = cues[pics.cue]; pics.cue += 1
                    if not (0 <= a <= b <= MAX_MS): continue
                    if b > max(pics.at, clock.guess()):
                        try: head += message(b"S", struct.pack("<BBHII", pics.gen, 0, 0, a, b) + text.encode())
                        except struct.error: continue
                self.conn.sendall(head + message(b"F", struct.pack("<BBHI", pics.gen, field, 0, ms) + dots))
                pics.sent += 1
                self.wait_until = time.monotonic() + 0.3 / pics.rate
        except (OSError, ValueError): self.close()

    def close(self):
        with self.cond: self.closed = True; self.film = None; self.cond.notify()
        try: self.conn.shutdown(socket.SHUT_RDWR)
        except OSError: pass


LINES = {"list": r"list", "open": r"open ([\w-]{1,39})", "view": r"view (\d{1,4}) (\d{1,4}) (\d{1,4}) (\d{1,4}) ([01]) ([12])(?: (\d{1,2})(?: ([14]))?)?", "speed": r"speed (0\.5|0\.75|1|1\.25|1\.5|2)", "mute": r"mute ([01])", "play": r"play", "pause": r"pause", "ink": r"ink (auto|paper|film)", "seek": r"seek (-?\d{1,9})", "close": r"close", "forget": r"forget ([\w-]{1,39})", "state": r"state (\d{1,9}) (\d{1,9}) (-?\d{1,9})"}
LINES = {k: re.compile(v) for k, v in LINES.items()}

def understand(line):
    word = line.split(" ", 1)[0]
    m = LINES[word].fullmatch(line) if word in LINES else None
    return (word, m.groups()) if m else None


class Service:
    """One engine thread does everything that he asks for, in its order; whatever can take long is done beside it."""
    def __init__(self, folder, log=print, changed=lambda: None):
        self.films, self.sock, self.log, self.changed = Films(folder), os.path.join(folder, "video.sock"), log, changed
        self.client, self.cond, self.inbox, self.ending = None, threading.Condition(), collections.deque(), False
        self.fields = FIELDS                               # 4: they take turns; 1: whole pictures (the app lets each dot turn when it is free)
        self.view, self.most, self.gen, self.film, self.streams = None, RATES[0], 0, None, {}   # streams: what yt-dlp found, by film
        self.mute = False                                  # the sound is off; it stays so for the next film
        self.speed = 1.0                                   # the film plays, and the sound follows at this speed
        self.token, self.kids, self.kids_lock = 0, set(), threading.Lock()  # token: counts openings; kids: helpers of the present one
        self.pics = self.clock = None
        self.stamp = self.films.stamp()

    # ---- connections ----
    def start(self):
        film_tool()                                        # now, not when he waits for a film
        try: os.unlink(self.sock)
        except FileNotFoundError: pass
        self.ear = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        try: self.ear.bind(self.sock)
        finally: os.umask(old)
        self.ear.listen(8)
        threading.Thread(target=self.listen, daemon=True).start()
        self.engine = threading.Thread(target=self.run, daemon=True); self.engine.start()

    def stop(self):
        with self.cond: self.ending = True; self.cond.notify()
        self.engine.join(10)
        try: self.ear.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.ear.close()
        if self.client: self.client.close()
        try: os.unlink(self.sock)
        except FileNotFoundError: pass

    def listen(self):
        while True:
            try: conn, _ = self.ear.accept()
            except OSError: return
            threading.Thread(target=self.talk, args=(conn,), daemon=True).start()

    def put(self, *what):
        with self.cond: self.inbox.append(what); self.cond.notify()

    def talk(self, conn):
        app, buf = None, b""
        try:
            conn.settimeout(10)                            # only for the first line
            while True:
                more = conn.recv(65536)
                if not more: return
                *lines, buf = (buf + more).split(b"\n")
                if len(buf) >= LINE: return
                for raw in lines:
                    if len(raw) >= LINE: return
                    line = raw.decode("utf-8")
                    if app:
                        got = understand(line)
                        if got: self.put(app, *got)
                        continue
                    if line != "video 1": return
                    conn.settimeout(None)
                    app = App(conn)
                    self.put(app, "hello", ())
        except (OSError, UnicodeDecodeError): pass
        finally:
            if app: app.close(); self.put(app, "bye", ())
            else: conn.close()

    # ---- the engine ----
    def run(self):
        while True:
            with self.cond:
                if not self.inbox and not self.ending: self.cond.wait(0.05 if self.film else 1)
                if self.ending: break
                jobs, self.inbox = list(self.inbox), collections.deque()
            jobs = [j for i, j in enumerate(jobs) if not (j[1] == "seek" and any(k[1] in ("seek", "open", "close") for k in jobs[i + 1:]))]   # only the last jump counts
            for job in jobs + [(self.client, "tick", ())]:
                try: self.do(*job)
                except Trouble as e: self.fail(str(e))
                except Exception as e:                     # one film may fail, the service never
                    self.log("video: %s: %s" % (type(e).__name__, for_log(str(e)))); self.fail("The Mac could not show this film.")
        self.shut()

    def do(self, app, word, parts):
        if word == "opened": return self.opened(*parts)
        if word == "hello":
            old, self.client = self.client, app
            self.shut()
            if old: old.close()
            self.view, self.gen, self.speed, self.mute = None, 0, 1.0, False
            self.log("video app: connected"); self.changed(); return
        if app is not self.client or not app: return       # what a replaced app still wanted
        if word == "bye": self.shut(); self.client = None; self.log("video app: gone"); self.changed()
        elif word == "tick": self.tick()
        elif word == "list": self.send_list()
        elif word == "view": self.look(tuple(map(int, parts[:6])), max(8, min(int(parts[6] or RATES[0]), RATES[0])), int(parts[7] or FIELDS))
        elif word == "speed": self.set_speed(float(parts[0]))
        elif word == "mute":
            self.mute = parts[0] == "1"
            if self.clock and self.clock.sound and not self.clock.sound.dead: self.clock.sound.set_mute(self.mute)
        elif word == "open": self.open(parts[0])
        elif word == "close": self.shut()
        elif word == "forget":
            if self.film and self.film["id"] == parts[0]: self.shut()
            self.films.remove(parts[0]); self.send_list()
        elif not self.film: return
        elif word == "state": self.state(*map(int, parts))
        elif word == "play":
            if not self.going and self.pics and self.over(): self.begin(0)
            self.going = True
        elif word == "pause":
            self.going = False
            if self.pics: self.hold()
            self.tell_clock()
        elif word == "ink":
            self.film["ink"] = None if parts[0] == "auto" else parts[0]; self.films.ink(self.film["id"], self.film["ink"])
            if self.pics: self.begin(self.clock.place())
        elif word == "seek":
            at = max(0, min(int(parts[0]), self.film["length_ms"] - 1000))
            if self.pics: self.begin(at)
            else: self.at = at

    def send_list(self):
        self.stamp = self.films.stamp()
        rows = ["%s\t%s\t%d\t%d\n" % (clean(f["id"], 64), clean(f["title"]), f["length_ms"], f["length_ms"] if f.get("seen") else begin_at(f)) for f in self.films.all()[:200]]
        self.client.say(message(b"L", "".join(rows).encode()))

    def notice(self, text):
        if text != self.noticed: self.noticed = text; self.client.say(message(b"I", clean(text, 280).encode()))

    def fail(self, text):
        self.log("video: " + text)
        self.shut()
        if self.client: self.client.say(message(b"E", clean(text, 280).encode()))

    def look(self, view, most=RATES[0], fields=FIELDS):
        x, y, w, h, _, dot = view
        if not (64 <= w <= 4096 and 64 <= h <= 4096): return
        if most != self.most: self.rate = most             # another way to show it: what the line could not carry before is tried anew
        same, self.view, self.most, self.fields = (view, most, fields) == (self.view, self.most, self.fields), view, most, fields
        if self.film and self.pics and not same: self.begin(self.clock.place())

    # ---- opening and closing ----
    def hold_kid(self, token):
        def held(p):
            with self.kids_lock:
                if token == self.token: self.kids.add(p); return
            kill(p)                                        # he is somewhere else already
        return held

    def open(self, id):
        self.shut()
        film = self.films.get(id)
        if not film: raise Trouble("This film is not in the list any more.")
        if not self.view: return self.log("video: open without a view")
        self.film, self.going, self.at, self.rate, self.noticed, self.again = film, True, begin_at(film), self.most, "", False
        self.cues, self.noted, self.lows, self.lost, self.counts, self.told = [], time.monotonic(), 0, 0, None, 0
        self.filling, self.need, self.paused_told, self.went = True, START, None, 0
        self.log("video: opening %s" % film["id"])
        self.find()

    def find(self, fresh=False):
        """Where the film comes from; for an address this asks the site, beside the engine."""
        film, token = self.film, self.token
        if not is_address(film["source"]):
            if not os.path.isfile(film["source"]): raise Trouble("The film is not on the Mac any more, or its disk is missing.")
            s = {"net": False, "picture": film["source"], "sound": film["source"] if film["sound"] else None}
            self.beside(token, lambda: file_cues(film, self.hold_kid(token)))
            return self.opened(token, s, None)
        old = self.streams.get(film["id"])
        if old and not fresh and time.time() < old[0]["until"]: return self.opened(token, *old)
        self.notice("Getting the film ...")
        def work():
            try: s, d = resolve(film["source"], self.hold_kid(token))
            except Trouble as e: return self.put(None, "opened", (token, None, str(e)))
            except Exception as e: self.log("video: %s" % type(e).__name__); return self.put(None, "opened", (token, None, "The site did not give the film."))
            self.put(None, "opened", (token, s, d))
        threading.Thread(target=work, daemon=True).start()

    def beside(self, token, get):
        def work():
            try: cues = get()
            except Exception as e: return self.log("video: no subtitles (%s)" % type(e).__name__)
            if token == self.token and cues: self.cues[:] = cues; self.log("video: %d subtitles" % len(cues))
        threading.Thread(target=work, daemon=True).start()

    def opened(self, token, s, d):
        if token != self.token: return
        if not s: raise Trouble(d)
        self.s, self.fresh = s, self.streams.get(self.film["id"], (None,))[0] is not s
        if s["net"]:
            self.streams[self.film["id"]] = (s, d)
            if not self.cues: self.beside(token, lambda: net_cues(d, self.hold_kid(token)))
        if self.clock: self.clock.stop()
        self.clock = Clock(s, self.at, self.log, speed=getattr(self, "speed", 1.0), mute=getattr(self, "mute", False))
        self.begin(self.at, sought=True)

    def shut(self):
        """Back to the list; the place is kept, and no helper stays."""
        with self.kids_lock: self.token += 1; kids, self.kids = self.kids, set()
        for p in kids: kill(p)
        if self.client: self.client.show(None)
        film, clock, pics = self.film, self.clock, self.pics
        self.film = self.clock = self.pics = None
        if pics: pics.stop()
        if clock: self.films.place(film["id"], clock.guess()); self.stamp = self.films.stamp(); clock.stop()

    # ---- while a film runs ----
    def begin(self, at, sought=False, need=START):
        """From this place on: new fields, and the sound goes there too."""
        at = int(max(0, at)); old, self.gen = self.pics, (self.gen + 1) % 256
        self.client.show(None)
        if old: old.stop()
        if not sought: self.clock.seek(at)
        box = fit(self.film, self.view)
        self.pics = Pictures(self.gen, self.s, self.film, box, self.rate, at, self.client.wake, self.fields, getattr(self, "speed", 1.0))
        self.filling, self.need, self.paused_told, self.lows, self.lost, self.counts = True, need, None, 0, 0, None
        self.client.show((self.pics, self.clock, self.cues), message(b"M", struct.pack("<BBBBHHHHHHI", self.gen, self.fields, box["dot"], box["turned"], box["x"], box["y"], box["w"], box["h"], self.rate * 100, 1 if paper(self.film) else 0, self.film["length_ms"]) + clean(self.film["title"]).encode()))
        self.tell_clock()

    def tell_clock(self):
        """The sound is HERE now: asked at the moment of sending."""
        if not self.pics: return
        clock, gen, paused = self.clock, self.gen, self.filling or not self.going or self.clock.starved()
        self.paused_told, self.told = paused, time.monotonic()
        self.client.say(lambda: message(b"C", struct.pack("<BBHI", gen, paused, 0, max(0, int(clock.place(0.5))))))

    def hold(self, need=START):
        """The sound stands."""
        self.clock.pause(); self.filling, self.need = True, need

    def set_speed(self, speed):
        """Play the film and its sound faster or slower from the same place."""
        if speed not in SPEEDS: return
        self.speed = speed
        if not self.film or not self.pics or not self.clock: return
        if getattr(self.clock, "speed", 1) == speed: return
        at = int(max(0, self.clock.place()))
        self.clock.pause()
        self.clock.set_speed(speed)
        self.begin(at, sought=True)
        self.tell_clock()

    def ahead(self): return self.pics.until() - self.clock.guess()

    def over(self): return self.clock.guess() >= self.film["length_ms"] - 60 or (self.pics.done() and not self.s["net"] and self.ahead() < -500 and not self.clock.heard)

    def tick(self):
        if not self.film:
            if self.client and self.films.stamp() != self.stamp: self.send_list()   # `alpine video` added one
            return
        if not self.pics: return
        now, pics, clock = time.monotonic(), self.pics, self.clock
        if now - self.noted >= KEEP: self.noted = now; self.films.place(self.film["id"], clock.guess()); self.stamp = self.films.stamp()
        short = pics.done() and self.s["net"] and pics.until() < self.film["length_ms"] - 3000 and self.ahead() < 300
        if (pics.over and not pics.n and pics.at < self.film["length_ms"] - 3000) or short: return self.broke()
        if self.filling:
            if self.going and not self.over() and (self.ahead() >= self.need or pics.done()) and clock.ready():
                self.filling = False; clock.play(); self.went = now; self.notice(""); self.tell_clock()
                if self.need == START: self.log("video: runs from %d ms, %d a second, %.0f ms after the jump" % (pics.at, self.rate, (now - pics.born) * 1000))
            elif self.going and now - pics.born > 2.5 and not pics.n: self.notice("Getting the film ...")
            return
        if now - clock.asked > 0.2: clock.asked = now; clock.place(0.05)   # a sound that waits for the net must not run on in our heads
        if clock.starved() != self.paused_told: self.tell_clock()
        elif now - self.told >= (BEAT if now - self.went > 1 else 0.2) and not self.paused_told: self.tell_clock()   # more often at first: the sound takes a moment to start
        if self.over():
            self.going = False; self.hold(); self.tell_clock(); self.log("video: the end")
            if not self.film.get("seen"): self.film["seen"] = True; self.films.mark_seen(self.film["id"])
        elif self.ahead() < 150 and not pics.done():       # a hole: the fields do not keep up
            if self.client.hungry: self.hold(REFILL); self.notice("Waiting for the film ..."); self.tell_clock(); self.log("video: waiting for the film")
            else: self.slower()

    def broke(self):
        """The fields ended too early: the net was gone, or the address is too old. Once more from the site, then it is an error."""
        why, at = self.pics.complaint(), self.clock.guess()
        self.log("video: broke off at %d ms: %s" % (at, why))
        if self.s["net"] and not self.again:
            self.again, self.at = True, at
            self.client.show(None); self.pics.stop(); self.clock.stop(); self.pics = self.clock = None
            return self.find(fresh=True)
        raise Trouble("The film broke off. Is the Mac on the net?" if self.s["net"] else "The Mac cannot read this film.")

    def slower(self):
        lower = next((r for r in rates(self.most) if r < self.rate), None)
        if lower is None:
            self.hold(REFILL); self.notice("The line to the Kindle is slow. One moment ...")
            return
        self.rate = lower
        self.log("video: the line is slow, %d a second now" % self.rate)
        at = self.clock.place()
        self.begin(at, need=REFILL); self.notice("The line to the Kindle is slow. One moment ...")

    def state(self, shown, left_out, ahead):
        """What the app tells every 2 s."""
        if self.filling or not self.pics or time.monotonic() - self.went < 3: self.counts = None; return
        old, self.counts = self.counts, (shown, left_out)
        if os.environ.get("ALPINE_COUNTS"): self.log("video: shown %d, left out %d, ahead %d ms" % (shown, left_out, ahead))
        if self.pics.done(): return
        self.lows = self.lows + 1 if ahead < 200 else 0
        if old and shown >= old[0]:
            new, lost = shown - old[0], left_out - old[1]
            self.lost = self.lost + 1 if lost > 0.25 * max(1, new + lost) else 0
        if self.lows >= 2 or (self.lost >= 2 and self.rate != rates(self.most)[-1]):
            self.log("video: shown %d, left out %d, ahead %d ms" % (shown, left_out, ahead)); self.slower()


def clock_text(ms): s = ms // 1000; return "%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)

def command(folder, *args):
    """`alpine video [SOURCE]` or `alpine video remove ID`"""
    films = Films(folder)
    if args[:1] == ("remove",):
        if len(args) != 2: print("Use: alpine video remove ID", file=sys.stderr); return 2
        gone = films.remove(args[1])
        if not gone: print("Error: no film with that ID.", file=sys.stderr); return 1
        print("Removed: %s" % gone["title"]); return 0
    if len(args) > 1: print("Use: alpine video [SOURCE]", file=sys.stderr); return 2
    source = args[0] if args else None
    if source:
        try: f = films.add(source)
        except Trouble as e: print("Error: %s" % e, file=sys.stderr); return 1
        print("Added: %s (%s)" % (f["title"], clock_text(f["length_ms"]))); return 0
    for f in films.all():
        shown = "seen" if f.get("seen") else "%s of %s" % (clock_text(begin_at(f)), clock_text(f["length_ms"])) if begin_at(f) else clock_text(f["length_ms"])
        print("%s  %s  %s" % (f["id"], shown, f["title"]))
    if not films.all(): print("No films yet. Add one with: companion/alpine video FILE-OR-ADDRESS")
    return 0

def serve(folder, log, with_link=True, ending=None):
    """Runs until a signal. Without the link it is for tries on the Mac."""
    ending = ending or threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP): signal.signal(s, lambda *a: ending.set())
    serv = Service(folder, log); serv.start(); lk = None
    if with_link: import link; lk = link.Link(serv.sock, lambda: serv.client is not None, log, port=PORT); lk.start()
    log("video: started")
    while not ending.wait(1): pass
    if lk: lk.stop()
    serv.stop(); log("video: ended")


if __name__ == "__main__":   # video.py FOLDER: the service without the Kindle, its socket in FOLDER
    serve(sys.argv[1], lambda t: print(t, flush=True), with_link=False)
