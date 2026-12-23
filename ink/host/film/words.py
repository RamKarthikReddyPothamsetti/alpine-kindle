"""Subtitles: SRT and VTT text to [(from ms, to ms, words)], in order, one at a time."""
import html, os, re

STAMP = r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)"
MOST = 380                                     # bytes: what one message to the app holds


def read(path):
    """A file somebody made: UTF-8, UTF-16 or an old Windows alphabet."""
    with open(path, "rb") as f: b = f.read(8 << 20)
    for coding in ("utf-16",) if b[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try: return b.decode(coding)
        except UnicodeDecodeError: pass
    return b.decode("latin-1")


def _ms(h, m, s, part): return (int(h or 0) * 3600 + int(m) * 60 + int(s)) * 1000 + int(part.ljust(3, "0")[:3])
def _plain(line): return " ".join(html.unescape(re.sub(r"<[^>]*>|\{[^}]*\}", "", line)).split())


def parse(text):
    """A damaged block is left out, the others stay."""
    found = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        m = re.search(STAMP + r"[ \t]*-->[ \t]*" + STAMP + r"[^\n]*\n(.*)", block, re.S)
        if not m: continue
        a, b = _ms(*m.groups()[:4]), _ms(*m.groups()[4:8]); lines = [l for l in map(_plain, m[9].split("\n")) if l]
        if lines and b > a: found.append((a, b, lines))
    return tidy(found)


def tidy(found):
    """What begins together is shown together; what overlaps ends when the next one begins. Words that a site heard by itself come as a roll, where each block begins
    with the last line of the one before: that line is not said twice."""
    out, before = [], []
    for a, b, lines in sorted(found, key=lambda c: c[0]):
        fresh = lines[1:] if before and len(lines) > 1 and lines[0] == before[-1] else lines
        if out and out[-1][1] > a and fresh == before: continue        # the same words once more
        before = lines
        if out and a - out[-1][0] < 50:
            out[-1] = (out[-1][0], max(b, out[-1][1]), out[-1][2] + [l for l in fresh if l not in out[-1][2]]); continue
        if out and out[-1][1] > a: out[-1] = (out[-1][0], a, out[-1][2])
        out.append((a, b, fresh))
    return [(a, b, "\n".join(l[:4]).encode()[:MOST].decode("utf-8", "ignore")) for a, b, l in out]


def beside(path):
    """The file of subtitles that lies beside a film."""
    base = os.path.splitext(path)[0]
    return next((x + e for e in (".en.srt", ".srt", ".en.vtt", ".vtt") for x in (base, path) if os.path.isfile(x + e)), None)
