"""What a film is, and how ffmpeg reads it. A film is a dict that JSON can hold:
  source  a path or an address       title    length  ms, 0: not known      w, h, shape  as it is seen (shape: width / height)
  picture, sound, texts, drawn       which tracks: the picture; the sound (its number among the sounds, 0: none); subtitles as text; as pictures
  laced   it is interlaced           bars     [w, h, x, y] inside black bars, None: there are none, missing: nobody has looked yet
A stream says where it comes from now: {"picture": path or address, "sound": the same or None, "head": what a site wants to hear, "until": when the address is too old}."""
import json, os, re, time
from loop import Job
import system
from system import Trouble, tool

LOOKS, LONG = 8, 1280               # places where bars are looked for; the long side of a picture from the net: 1280 x 720, and an upright one 720 x 1280
TEXTS = ("subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text")


def is_address(s): return bool(re.match(r"https?://|www\.", s))
def file_stream(path): return {"picture": path, "sound": path}
def given(s, at=None):
    """The input for ffmpeg and ffprobe. An address has a limit, so that a dead net ends in an error."""
    name, head, args = s["picture"], s.get("head") or {}, []
    if at: args += ["-ss", "%.3f" % (at / 1000)]
    if not is_address(name): return [*args, "-i", "file:" + name]
    for option, h in (("-user_agent", "User-Agent"), ("-referer", "Referer")):
        if head.get(h): args += [option, head[h]]
    return ["-rw_timeout", "12000000", *args, "-i", name]
def clean(text, most=180): return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", " ", str(text or "")).split()).encode("utf-8", "ignore")[:most].decode("utf-8", "ignore")


# ---- what is in it ----

def _ratio(text):
    m = re.fullmatch(r"(\d+):(\d+)", text or "")
    return int(m[1]) / int(m[2]) if m and int(m[1]) and int(m[2]) else 1
def _seconds(*values):
    for v in values:
        try: v = float(v)
        except (TypeError, ValueError): continue
        if 0 < v < 1e6: return v
    return 0
def _first(tracks):
    """English if somebody says so, else what the file calls the usual one, else the first."""
    english = [t for t in tracks if (t.get("tags", {}).get("language") or "").lower().startswith("en")]
    usual = [t for t in tracks if t.get("disposition", {}).get("default")]
    forced = lambda t: t.get("disposition", {}).get("forced", 0)
    return min(english or usual or tracks, key=forced)["index"] if tracks else None


def understand(d):
    """The film that ffprobe describes."""
    streams = d.get("streams") or []
    kind = lambda k: [x for x in streams if x.get("codec_type") == k]
    seen = [x for x in kind("video") if not x.get("disposition", {}).get("attached_pic") and x.get("width") and x.get("height")]
    if not seen: raise Trouble("This is not a film." if streams else "This film can't be read.")
    v = next((x for x in seen if x.get("disposition", {}).get("default")), seen[0]); w, h = v["width"], v["height"]
    shape = w / h * _ratio(v.get("sample_aspect_ratio"))
    if round(next((x["rotation"] for x in v.get("side_data_list", []) if "rotation" in x), 0) / 90) % 2: w, h, shape = h, w, 1 / shape
    sounds, subs, form = kind("audio"), kind("subtitle"), d.get("format") or {}
    usual = next((i for i, x in enumerate(sounds) if x.get("disposition", {}).get("default")), 0)
    texts, drawn = [x for x in subs if x.get("codec_name") in TEXTS], [x for x in subs if x.get("codec_name") not in TEXTS]
    wanted = lambda t: t if t is not None and (len(drawn) == 1 or any((x.get("tags", {}).get("language") or "").lower().startswith("en") for x in drawn)) else None
    return {"w": w, "h": h, "shape": shape, "picture": v["index"], "sound": usual + 1 if sounds else 0, "length": int(_seconds(form.get("duration"), v.get("duration")) * 1000),
            "laced": v.get("field_order", "progressive") not in ("progressive", "unknown"), "texts": _first(texts), "drawn": None if texts else wanted(_first(drawn)), "title": clean((form.get("tags") or {}).get("title"))}


def probe(loop, stream, done):
    """done(film) or done(Trouble)."""
    def ends(code, out, err):
        try: done(understand(json.loads(out or b"{}")))
        except Trouble as e: done(e)
        except (ValueError, KeyError, TypeError, AttributeError): done(Trouble("This film can't be read."))
    return Job(loop, [tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", *given(stream)], ends, 30)


# ---- black bars ----

def real_bars(boxes, w, h):
    """The box of the picture inside its bars, or None. `boxes`: what was not black in some places of the film, (left, top, right, bottom).
    Bars are the same everywhere, as wide on one side as on the other, and the picture fills the other direction. What is drawn on black, or happens at night, has another box each time."""
    if len(boxes) < 2: return None
    left, top, right, low = (f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
    same = sum(abs(b[0] - left) <= w * .01 and abs(b[1] - top) <= h * .01 and abs(b[2] - right) <= w * .01 and abs(b[3] - low) <= h * .01 for b in boxes)
    wide, high = right - left >= w * .985, low - top >= h * .985
    if same * 2 < len(boxes) or wide == high or abs(left - (w - right)) > w * .02 or abs(top - (h - low)) > h * .02 or (right - left) * (low - top) < w * h * .4: return None
    return [right - left, low - top, left, top]


def look_for_bars(loop, stream, film, done):
    """Looks at some places, at once; done(bars or None)."""
    boxes, left = [], [LOOKS]
    def looked(code, out, err):
        m = re.findall(rb"crop=(-?\d+):(-?\d+):(\d+):(\d+)", err)
        if m:
            w, h, x, y = map(int, m[-1])
            if w > 16 and h > 16: boxes.append((x, y, x + w, y + h))
        left[0] -= 1
        if not left[0]: done(real_bars(boxes, film["w"], film["h"]))
    for i in range(LOOKS):
        at = film["length"] * (i + .5) / LOOKS
        Job(loop, [tool("ffmpeg"), "-nostdin", "-hide_banner", *given(stream, at), "-map", "0:%d" % film["picture"], "-frames:v", "1", "-vf", "cropdetect=limit=24:round=2:skip=0:reset=1", "-f", "null", "-"], looked, 20)


# ---- the pictures ----

def place(film, wide, high, turned):
    """How the film fits into wide x high dots as he holds the Kindle: dots of the glass (w, h), and how ffmpeg gets there. Never stretched: what does not fit the steps of the
    glass (16 across, 2 down) is cut off at the edges. turned: he has turned the Kindle to the left, so the top of the film is the right edge of the glass."""
    bw, bh, bx, by = film.get("bars") or (film["w"], film["h"], 0, 0)
    shape = film["shape"] * (bw / film["w"]) / (bh / film["h"])
    h = min(high, wide / shape); w = h * shape
    steps = lambda v, room, by: max(16, min(round(v / by) * by, room // by * by))
    cw, ch = (steps(w, wide, 2), steps(h, high, 16)) if turned else (steps(w, wide, 16), steps(h, high, 2))
    sw, sh = (cw, max(ch, round(cw / shape))) if cw / ch > shape else (max(cw, round(ch * shape)), ch)
    chain = ["yadif=deint=interlaced"] if film.get("laced") else []
    if film.get("bars"): chain.append("crop=%d:%d:%d:%d" % (bw, bh, bx, by))
    chain += ["scale=%d:%d:flags=%s" % (sw, sh, "area" if sw < bw else "bicubic"), "crop=%d:%d" % (cw, ch), "format=gray"]
    if turned: chain.append("transpose=1")
    return ((ch, cw) if turned else (cw, ch)), ",".join(chain)


def pictures(stream, film, chain, at, rate, speed):
    """The program that gives grey pictures from this place on, one after the other: `rate` of them for each second he watches."""
    first = "setpts=PTS/%g,fps=%g:start_time=0" % (speed, rate)
    fast = ["-hwaccel", "auto"] if film["w"] * film["h"] > 1920 * 1088 else []
    if film.get("drawn") is not None: how = ["-filter_complex", "[0:%d][0:%d]overlay,%s,%s[out]" % (film["picture"], film["drawn"], first, chain), "-map", "[out]"]
    else: how = ["-map", "0:%d" % film["picture"], "-vf", first + "," + chain]
    return [tool("ffmpeg"), "-nostdin", "-v", "error", *fast, *given(stream, at), *how, "-an", "-sn", "-dn", "-pix_fmt", "gray", "-f", "rawvideo", "-"]


def texts(loop, stream, film, done):
    """The subtitles inside a file, as SRT: done(text)."""
    if film.get("texts") is None: return done("")
    Job(loop, [tool("ffmpeg"), "-nostdin", "-v", "error", *given(stream), "-map", "0:%d" % film["texts"], "-f", "srt", "-"], lambda code, out, err: done(out.decode("utf-8", "replace")), 300)


# ---- addresses ----

def _why(text):
    for pattern, says in ((r"resolve|getaddrinfo|nodename|unreachable|No route|timed out|Connection (refused|reset)|Unable to connect|Network is", "Your computer has no network, or the site does not answer."),
                          (r"[Uu]nsupported URL|not a valid URL|no video", "There is no film at this address."), (r"[Ss]ign in|log ?in|confirm your age|not a bot", "The site wants you to sign in for this film."),
                          (r"[Pp]rivate|unavailable|removed|not available|404", "This film is not there any more.")):
        if re.search(pattern, text): return says
    return "The site did not give the film."


def ask_site(loop, address, done):
    """yt-dlp finds the film behind an address: done(stream, what yt-dlp knows) or done(Trouble, None). Streams in pieces (m3u8) come first: the direct files of some sites are refused later."""
    fits = "[height<=%d][width<=%d]" % (LONG, LONG); form = "bv*%s[protocol*=m3u8]+ba[protocol*=m3u8]/b%s[protocol*=m3u8]/bv*%s+ba/b%s/bv*+ba/b" % ((fits,) * 4)
    def ends(code, out, err):
        try: d = json.loads(out)
        except ValueError: d = None
        if code is None: return done(Trouble("The site does not answer."), None)
        if isinstance(d, dict) and d.get("entries"): d = d["entries"][0]
        if not isinstance(d, dict): return done(Trouble(_why(err.decode("utf-8", "replace"))), None)
        if d.get("is_live"): return done(Trouble("This is a live film. Only films that are finished can be shown."), None)
        parts = d.get("requested_formats") or [d]
        seen = next((f for f in parts if f.get("vcodec") != "none" and f.get("url")), None); heard = next((f for f in reversed(parts) if f.get("acodec") != "none" and f.get("url")), None)
        if not seen: return done(Trouble("There is no film at this address."), None)
        ends_at = [int(m[1]) for f in (seen, heard) if f for m in [re.search(r"[?&/]expire[=/](\d{9,11})", f["url"])] if m]
        done({"picture": seen["url"], "sound": heard and heard["url"], "head": {k: v for k, v in (seen.get("http_headers") or {}).items() if k in ("User-Agent", "Referer")}, "until": min(ends_at + [time.time() + 3600]) - 300}, d)
    address = address if "://" in address else "https://" + address
    return Job(loop, [tool("yt-dlp"), "--ignore-config", "--no-playlist", "--no-warnings", "--socket-timeout", "10", "--retries", "1", "--extractor-retries", "1", "-f", form, "-J", "--", address], ends, 60)


# Captions come from a site that may refuse the first request and give them to the next. So they are asked for up to three times, and those that came are kept.
CAPTION_TRIES = (0, 12, 40)         # seconds from the first look at a film to each try
CAPTIONS_KEPT, CAPTIONS_ROOM = 40, 8_000_000   # films whose captions are kept, the last ones that he opened; letters in all (a film has about 100,000)


def _caption_key(d):
    """Which film this is for the site, or None."""
    site, id = d.get("extractor_key") or d.get("extractor"), d.get("id")
    return "%s:%s" % (site, id) if site and id else None


def _kept():
    """The kept captions, the oldest first: [[key, text], ...]. A file that makes no sense is nothing."""
    try:
        with open(os.path.join(system.STATE, "captions.json"), encoding="utf-8") as f: items = json.load(f)
    except (OSError, ValueError): return []
    return [i for i in items if isinstance(i, list) and len(i) == 2 and all(isinstance(x, str) for x in i)] if isinstance(items, list) else []


def _keep(key, text):
    """The film is now the newest one; text None: only that."""
    items = [i for i in _kept() if i[0] != key]
    if text: items.append([key, text])
    while items and sum(len(t) for _, t in items) > CAPTIONS_ROOM: items.pop(0)
    try: system.write(os.path.join(system.STATE, "captions.json"), json.dumps(items[-CAPTIONS_KEPT:], ensure_ascii=False).encode())
    except OSError: pass                                                             # nothing is kept, and the captions are shown all the same


class Captions:
    """Fetches the captions at `url`, up to len(CAPTION_TRIES) times; done(text), at the end done("") when none came. stop() ends it."""
    def __init__(self, loop, key, url, done):
        self.loop, self.key, self.url, self.done, self.job, self.clock, self.tries, self.began = loop, key, url, done, None, None, 0, time.monotonic()
        self.try_now()
    def try_now(self):
        self.clock = None
        self.job = Job(self.loop, [tool("curl"), "-sfL", "--max-time", "30", "--max-filesize", "8000000", "--proto", "=https,http", "--", self.url], self.came, 40)
    def came(self, code, out, err):
        text = out.decode("utf-8", "replace") if not code else ""
        if "-->" in text:                                                            # captions say when each line is shown; an error page does not
            if self.key: _keep(self.key, text)
            return self.done(text)
        self.tries += 1
        if self.tries >= len(CAPTION_TRIES): return self.done("")
        self.clock = self.loop.after(max(0, self.began + CAPTION_TRIES[self.tries] - time.monotonic()), self.try_now)
    def stop(self):
        if self.clock: self.clock.cancel()
        if self.job: self.job.stop()


def site_texts(loop, d, done):
    """The English subtitles that people wrote, else what the site heard: done(text). Kept ones come at once. Returns what has to be stopped, or None."""
    written, heard = d.get("subtitles") or {}, d.get("automatic_captions") or {}
    names = [(written, k) for k in written if k.split("-")[0] == "en"] + [(heard, k) for k in ("en-orig", "en") if k in heard]
    found = next((f["url"] for box, k in names for f in box[k] if f.get("ext") == "vtt" and f.get("url") and "m3u8" not in (f.get("protocol") or "")), None)
    key = _caption_key(d)
    kept = next((t for k, t in reversed(_kept()) if k == key), None) if key else None
    if kept: _keep(key, kept); return done(kept)
    if not found: return done("")
    return Captions(loop, key, found, done)
