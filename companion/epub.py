"""An article (from page.js) as an EPUB for the Kindle's Books (MuPDF). The layout comes from web/make_epub.py."""
import html, io, re, subprocess, time, uuid, zipfile
import xml.etree.ElementTree as ET
import picture

X = "{http://www.w3.org/1999/xhtml}"
ET.register_namespace("", X[1:-1])
CSS = """body { font-family: serif; line-height: 1.35; margin: 0 4%; }
h1 { font-size: 1.6em; line-height: 1.15; margin: 0.6em 0 0.3em; }
h2 { font-size: 1.15em; margin: 1.6em 0 0.4em; }
h3, h4 { font-size: 1.05em; margin: 1.2em 0 0.3em; }
p { margin: 0 0 0.7em; }
p.src { font-size: 0.8em; }
figcaption { font-size: 0.8em; font-style: italic; text-align: center; margin: 0.2em 6% 1em; }
img { max-width: 100%; }
pre { font-family: monospace; font-size: 0.72em; line-height: 1.3; white-space: pre-wrap; border: 1px solid black; padding: 0.5em; margin: 0.6em 0 1em; }
code { font-family: monospace; font-size: 0.9em; }
table { border-collapse: collapse; margin: 0.6em 0 1em; font-size: 0.85em; width: 100%; }
th, td { border: 1px solid black; padding: 0.3em 0.4em; text-align: left; vertical-align: top; }
li { margin: 0 0 0.35em; }
"""
TYPES = {"png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml"}


def file_name(title, limit=120):
    """A name that FAT takes, without the ending."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]+', " ", title)
    name = re.sub(r"\s+", " ", name).strip(" .")[:limit]
    while len(name.encode()) > 200: name = name[:-1]   # FAT counts letters, Linux counts bytes
    return name.strip(" .") or "Article"


def small(data):
    """An image as the Kindle needs it: grey, at most as wide as its screen, PNG or JPEG. (bytes, ending), or None."""
    if re.search(rb"<svg[\s>]", data[:2000]):
        try: return (data, "svg") if ET.fromstring(data).tag.endswith("svg") else None
        except ET.ParseError: return None
    end, code = ("png", ["-c:v", "png"]) if data[:4] in (b"\x89PNG", b"GIF8") else ("jpg", ["-c:v", "mjpeg", "-q:v", "4"])
    graph = ("[0]scale='min(1072,iw)':-2:flags=area,format=rgba,split[a][b];[a]drawbox=c=white:t=fill:replace=1[w];"   # see-through parts become white
             "[w][b]overlay=format=auto,format=gray")
    try: out = picture.ffmpeg(["-i", "-", "-filter_complex", graph, "-frames:v", "1", *code, "-f", "image2pipe", "-"], data)
    except (OSError, subprocess.SubprocessError): return None
    return (out, end) if out else None


def make(article, fetch):
    """article: what alpine.article() gives. fetch(address) -> bytes or None. Returns the EPUB's bytes."""
    esc = lambda s: html.escape(re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", s), True)
    body = ET.fromstring(re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", article["html"]))   # letters XML forbids
    files, names = [], {}
    parents = {e: parent for parent in body.iter() for e in parent}
    for img in list(body.iter(X + "img")):
        src = img.get("src") or ""
        if src not in names:
            got = small(fetch(src) or b"") if len(files) < 80 else None
            names[src] = "img/%02d.%s" % (len(files) + 1, got[1]) if got else None
            if got: files.append((names[src], got[0]))
        for size in ("width", "height"): img.attrib.pop(size, None)   # of the original; in the book it is as wide as the screen at most
        if names[src]: img.set("src", names[src]); continue
        parent = parents.get(img)   # an image that cannot be had: its words stay
        if parent is None: continue  # the root element has no parent to remove it from
        at, words = list(parent).index(img), ("[%s]" % img.get("alt") if img.get("alt") else "") + (img.tail or "")
        parent.remove(img)
        if at: parent[at - 1].tail = (parent[at - 1].tail or "") + words
        else: parent.text = (parent.text or "") + words
    heads = []
    for e in body.iter(X + "h2"):
        if not e.get("id"): e.set("id", "part%d" % (len(heads) + 1))
        heads.append((e.get("id"), " ".join("".join(e.itertext()).split())))
    title, author, url = article["title"], article["author"], article["url"]
    by = " · ".join(esc(s) for s in (author, article["date"]) if s)
    ident = "urn:uuid:%s" % uuid.uuid5(uuid.NAMESPACE_URL, url)
    page = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title>'
            '<link rel="stylesheet" type="text/css" href="style.css"/></head><body>\n<h1>%s</h1>\n%s%s\n<p class="src">Source: %s (saved %s)</p>\n</body></html>\n'
            % (esc(title), esc(title), "<p class=\"src\">%s</p>\n" % by if by else "", ET.tostring(body, encoding="unicode"), esc(url), time.strftime("%-d %b %Y")))
    items = "".join('<item id="i%d" href="%s" media-type="%s"/>' % (n, name, TYPES[name.rsplit(".", 1)[1]]) for n, (name, _) in enumerate(files))
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>%s</dc:language>'
           '<dc:identifier id="id">%s</dc:identifier></metadata><manifest><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
           '<item id="page" href="page.xhtml" media-type="application/xhtml+xml"/><item id="css" href="style.css" media-type="text/css"/>%s</manifest>'
           '<spine toc="ncx"><itemref idref="page"/></spine></package>\n') % (esc(title), esc(author), esc(article["lang"][:20]), ident, items)
    points = "".join('<navPoint id="n%d" playOrder="%d"><navLabel><text>%s</text></navLabel><content src="page.xhtml#%s"/></navPoint>' % (i, i, esc(t), esc(h))
                     for i, (h, t) in enumerate([("", title)] + heads, 1)).replace('page.xhtml#"', 'page.xhtml"')
    ncx = ('<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="%s"/></head>'
           '<docTitle><text>%s</text></docTitle><navMap>%s</navMap></ncx>\n') % (ident, esc(title), points)
    box = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
           '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    for text in (page, opf, ncx): ET.fromstring(text.encode())   # must be well-formed, or Books shows nothing
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")   # first and not compressed, as the format asks
        for name, data in (("META-INF/container.xml", box), ("OEBPS/content.opf", opf), ("OEBPS/toc.ncx", ncx), ("OEBPS/page.xhtml", page), ("OEBPS/style.css", CSS)):
            z.writestr(name, data, zipfile.ZIP_DEFLATED)
        for name, data in files: z.writestr("OEBPS/" + name, data, zipfile.ZIP_STORED)
    return out.getvalue()
