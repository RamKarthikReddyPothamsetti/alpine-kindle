"""Turns the saved blog post (post.html) into an EPUB for Inkwell's Books (MuPDF). Usage: make_epub.py POST_DIR OUT.epub"""
import html, os, re, sys, zipfile
from html.parser import HTMLParser

src_dir, out_path = sys.argv[1], sys.argv[2]
page = open(os.path.join(src_dir, "post.html"), encoding="utf-8", errors="replace").read()

BLOCK = {"h1", "h2", "h3", "h4", "p", "li", "pre", "td", "th", "blockquote"}
KEEP = BLOCK | {"ul", "ol", "table", "thead", "tbody", "tr", "strong", "b", "em", "i", "code", "br"}
SKIP = {"script", "style", "noscript", "svg", "button", "figcaption", "video", "aside", "nav", "footer", "form"}
VOID = {"img", "br", "hr", "meta", "link", "input", "source", "track", "wbr"}

class Post(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip, self.on, self.blocks, self.images, self.heads, self.pre = [], [], 0, 0, 0, [], [], 0
    def handle_starttag(self, t, a):
        a = dict(a)
        if t not in VOID: self.stack.append(t)
        if t in SKIP: self.skip += 1; return
        if self.skip: return
        if t == "h1" and not self.on: self.on = 1          # the post starts at its title
        if not self.on: return
        if t == "img":
            src = a.get("src") or ""
            if "/media/" not in src: return
            name = "img/%02d%s" % (len(self.images) + 1, os.path.splitext(src.split("?")[0])[1] or ".png")
            self.images.append((src, name))
            alt = (a.get("alt") or "").strip()
            self.out.append('<div class="fig"><img src="%s" alt="%s"/></div>\n' % (name, html.escape(alt, True)))
            if alt: self.out.append('<p class="cap">%s</p>\n' % html.escape(alt))
            return
        if t not in KEEP: return
        if t == "br": self.out.append("<br/>"); return
        if t in BLOCK: self.blocks += 1
        if t == "pre": self.pre += 1
        if t == "h2":
            self.heads.append(["h%d" % (len(self.heads) + 1), ""])
            self.out.append('<h2 id="%s">' % self.heads[-1][0]); return
        self.out.append("<%s>" % t)
    def handle_endtag(self, t):
        if t in self.stack:
            while self.stack and self.stack.pop() != t: pass
        if t in SKIP: self.skip = max(0, self.skip - 1); return
        if self.skip or not self.on or t not in KEEP or t == "br": return
        if t in BLOCK: self.blocks = max(0, self.blocks - 1)
        if t == "pre": self.pre = max(0, self.pre - 1)
        self.out.append("</%s>%s" % (t, "" if t in ("strong", "b", "em", "i", "code") else "\n"))
    def handle_data(self, d):
        if self.skip or not self.on or not self.blocks: return   # text outside a paragraph, heading, cell or code block is page furniture
        if "h2" in self.stack and self.heads: self.heads[-1][1] += d
        self.out.append(html.escape(d, False) if self.pre else html.escape(re.sub(r"\s+", " ", d), False))

p = Post(); p.feed(page)
body = "".join(p.out)
title = html.unescape(re.sub(r"<[^>]+>", "", re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S).group(1))).strip()
meta = lambda n: (re.search(r'<meta[^>]+(?:name|property)="%s"[^>]+content="([^"]*)"' % n, page) or [None, ""])[1]
author = html.unescape(meta("author") or meta("article:author") or "claude.dev")
date = meta("article:published_time") or meta("date") or ""
print("title:", title, "| author:", author, "| date:", date)
print("headings:", len(p.heads), "| images:", len(p.images), "| paragraphs:", body.count("<p>"), "| code blocks:", body.count("<pre>"), "| tables:", body.count("<table>"))
open(os.path.join(src_dir, "images.txt"), "w").write("".join("%s %s\n" % i for i in p.images))
if "--list" in sys.argv: sys.exit(0)

CSS = """body { font-family: serif; line-height: 1.35; margin: 0 4%; }
h1 { font-size: 1.6em; line-height: 1.15; margin: 0.6em 0 0.3em; }
h2 { font-size: 1.15em; margin: 1.6em 0 0.4em; page-break-before: always; }
h3 { font-size: 1.05em; margin: 1.2em 0 0.3em; }
p { margin: 0 0 0.7em; }
p.src { font-size: 0.8em; }
p.cap { font-size: 0.8em; font-style: italic; text-align: center; margin: 0.2em 6% 1em; }
div.fig { text-align: center; margin: 0; page-break-before: always; }
div.fig img { width: 100%; }
pre { font-family: monospace; font-size: 0.72em; line-height: 1.3; white-space: pre-wrap; border: 1px solid black; padding: 0.5em; margin: 0.6em 0 1em; }
code { font-family: monospace; font-size: 0.9em; }
table { border-collapse: collapse; margin: 0.6em 0 1em; font-size: 0.85em; width: 100%; }
th, td { border: 1px solid black; padding: 0.3em 0.4em; text-align: left; vertical-align: top; }
li { margin: 0 0 0.35em; }
"""
esc = lambda s: html.escape(s, True)
xhtml = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
         '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>\n%s'
         '<p class="src">Source: https://claude.dev/blog/rethinking-claude-code-best-practices/ (saved 20 Dec 2026)</p>\n</body></html>\n') % (esc(title), body)
items = "".join('<item id="i%d" href="%s" media-type="image/%s"/>' % (n, name, "jpeg" if name.endswith((".jpg", ".jpeg")) else name.rsplit(".", 1)[1]) for n, (_, name) in enumerate(p.images))
opf = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
       '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>en</dc:language>'
       '<dc:identifier id="id">claude-dev-rethinking-best-practices</dc:identifier></metadata>'
       '<manifest><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="post" href="post.xhtml" media-type="application/xhtml+xml"/>'
       '<item id="css" href="style.css" media-type="text/css"/>%s</manifest><spine toc="ncx"><itemref idref="post"/></spine></package>\n') % (esc(title), esc(author), items)
points = "".join('<navPoint id="n%d" playOrder="%d"><navLabel><text>%s</text></navLabel><content src="post.xhtml#%s"/></navPoint>' % (i + 1, i + 1, esc(" ".join(t.split()).capitalize()), hid) for i, (hid, t) in enumerate(p.heads))
ncx = ('<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="claude-dev-rethinking-best-practices"/></head>'
       '<docTitle><text>%s</text></docTitle><navMap>%s</navMap></ncx>\n') % (esc(title), points)
with zipfile.ZipFile(out_path, "w") as z:
    z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")   # first and not compressed, as the format asks
    z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>', zipfile.ZIP_DEFLATED)
    for name, data in (("content.opf", opf), ("toc.ncx", ncx), ("post.xhtml", xhtml), ("style.css", CSS)): z.writestr("OEBPS/" + name, data, zipfile.ZIP_DEFLATED)
    for _, name in p.images: z.write(os.path.join(src_dir, name), "OEBPS/" + name, zipfile.ZIP_DEFLATED)
import xml.dom.minidom
for name in ("post.xhtml", "content.opf", "toc.ncx"): xml.dom.minidom.parseString(zipfile.ZipFile(out_path).read("OEBPS/" + name))  # must be well-formed, or the reader shows nothing
print("wrote", out_path, os.path.getsize(out_path), "bytes")
