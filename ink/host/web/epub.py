"""A page as a book (EPUB): one text with its pictures, for Books on the Kindle. It names its language, so that Books can part words at the end of a line."""
import html, io, re, time, uuid, zipfile

STYLE = "body{margin:0 4%;line-height:1.35}h1{font-size:1.5em}h2{font-size:1.25em}h3,h4{font-size:1.1em}img{display:block}pre{white-space:pre-wrap;font-size:.85em}table{border-collapse:collapse}td{border:1px solid;padding:.2em .4em}.from{font-size:.85em}"
CONTAINER = '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'


def make(title, language, address, body, pictures, now=None):
    """body: as chrome.js has it, with <img id="pN"/> where picture N stands; pictures: {N: (so much of the page's width in %, its pieces from top to bottom, JPEG)}. Gives the bytes of the file."""
    e, day = html.escape, time.strftime("%Y-%m-%d", now or time.localtime()); language = language if re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]+)*", language) else "und"; chapters = []
    def picture(m): share, all = pictures.get(int(m[1]), (0, ())); return "".join('<img src="p%s-%d.jpg" alt="" style="width:%d%%"/>' % (m[1], i, share) for i in range(len(all)))      # (without a width MuPDF makes it so small that it fits into the rest of the page)
    def chapter(m): chapters.append(html.unescape(re.sub(r"<[^>]*>", "", m[2]))); return '<%s id="c%d">%s</%s>' % (m[1], len(chapters), m[2], m[1])
    body = re.sub(r"<(h[23])>(.*?)</\1>", chapter, re.sub(r'<img id="p(\d+)"/>', picture, body), flags=re.S).replace("<p></p>", "")
    head = '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" xml:lang="%s" lang="%s"><head><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>' % (language, language, e(title))
    page = head + '<h1>%s</h1>\n<p class="from"><a href="%s">%s</a>, %s</p>\n%s\n</body></html>' % (e(title), e(address), e(re.sub(r"^https?://(www\.)?", "", address).split("/")[0]), day, body)
    names, id = ["p%d-%d.jpg" % (n, i) for n, (_, all) in sorted(pictures.items()) for i in range(len(all))], uuid.uuid5(uuid.NAMESPACE_URL, address)
    book = '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:uuid:%s</dc:identifier><dc:title>%s</dc:title><dc:language>%s</dc:language><dc:date>%s</dc:date><dc:source>%s</dc:source></metadata>' \
        '<manifest><item id="page" href="page.xhtml" media-type="application/xhtml+xml"/><item id="style" href="style.css" media-type="text/css"/><item id="ncx" href="chapters.ncx" media-type="application/x-dtbncx+xml"/>%s</manifest><spine toc="ncx"><itemref idref="page"/></spine></package>' \
        % (id, e(title), language, day, e(address), "".join('<item id="%s" href="%s" media-type="image/jpeg"/>' % (n[:-4], n) for n in names))
    points = "".join('<navPoint id="n%d" playOrder="%d"><navLabel><text>%s</text></navLabel><content src="page.xhtml%s"/></navPoint>' % (i, i + 1, e(t.strip()), "#c%d" % i if i else "") for i, t in enumerate([title, *chapters]))
    ncx = '<?xml version="1.0" encoding="utf-8"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="urn:uuid:%s"/></head><docTitle><text>%s</text></docTitle><navMap>%s</navMap></ncx>' % (id, e(title), points)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)              # first, and not packed: so says the format
        for name, data in (("META-INF/container.xml", CONTAINER), ("book.opf", book), ("chapters.ncx", ncx), ("style.css", STYLE), ("page.xhtml", page)): z.writestr(name, data)
        for n, (_, all) in pictures.items():
            for i, data in enumerate(all): z.writestr("p%d-%d.jpg" % (n, i), data, zipfile.ZIP_STORED)
    return out.getvalue()
