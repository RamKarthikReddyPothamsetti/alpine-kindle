"""Made-up books for the tests and the pictures, written by hand so that nothing private is ever needed: python3 files.py FOLDER"""
import os, sys, zipfile, zlib

LOREM = ('A page fault happens when a program touches memory that has no frame yet. The processor stops the program and calls the kernel, '
         'which looks up what belongs there. If the page lies on the disk, the kernel starts to read it and lets another program run in the meantime. '
         'Later the first program goes on as if nothing had happened. The scheduler decides who runs next, and a clock makes sure that it is asked often. ').split()

def widths(size): return size * .5 # Helvetica is about half as wide as high; good enough to set lines
def lines(words, wide, size):
    out, line = [], ''
    for w in words:
        if len(line) + 1 + len(w) > wide / widths(size): out.append(line); line = w
        else: line = (line + ' ' + w).strip()
    return out + [line]
def esc(s): return s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
def text(x, y, size, s, font='F1'): return 'BT /%s %g Tf %g %g Td (%s) Tj ET\n' % (font, size, x, y, esc(s))

class Pdf:
    """The least a PDF needs. pages: (width, height, drawing, more resources, links)"""
    def __init__(self): self.obj = []; self.pages = []
    def add(self, body): self.obj.append(body if isinstance(body, bytes) else body.encode('latin-1')); return len(self.obj)
    def stream(self, data, head=''): return self.add(b'<< %s /Length %d /Filter /FlateDecode >>\nstream\n' % (head.encode(), len(zlib.compress(data))) + zlib.compress(data) + b'\nendstream')
    def page(self, w, h, drawing, images='', links=()): self.pages.append((w, h, self.stream(drawing.encode('latin-1')), images, links))
    chapters = () # (title, page)
    levels = ()   # 0 a chapter, 1 a section in it
    def grey(self, w, h, dots): return self.stream(dots, '/Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray /BitsPerComponent 8' % (w, h))
    def save(self, path, title=''):
        fonts = '/F1 %d 0 R /F2 %d 0 R' % (self.add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'), self.add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>'))
        tree = len(self.obj) + len(self.pages) + 1; first = len(self.obj) + 1
        kids = [self.add('<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %g %g] /Contents %d 0 R /Resources << /Font << %s >> /XObject << %s >> >> /Annots [%s] >>' % (tree, w, h, c, fonts, im, ' '.join('<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%g %g %g %g] %s >>' % (*l[:4], '/A << /S /URI /URI (%s) >>' % l[4] if isinstance(l[4], str) else '/Dest [%d 0 R /XYZ 0 %g 0]' % (first + l[4], l[5])) for l in links))) for w, h, c, im, links in self.pages]
        self.add('<< /Type /Pages /Count %d /Kids [%s] >>' % (len(kids), ' '.join('%d 0 R' % k for k in kids)))
        o, c = len(self.obj) + 1, self.chapters; level = self.levels or [0] * len(c); at = lambda i: '%d 0 R' % (o if i is None else o + 1 + i)
        near = lambda i, way: next((j for j in range(i + way, len(c) if way > 0 else -1, way) if level[j] <= level[i]), None); beside = lambda i, way: (j := near(i, way)) is not None and level[j] == level[i] and j
        over = lambda i: next((j for j in range(i - 1, -1, -1) if level[j] < level[i]), None); under = lambda i: [j for j in range(len(c)) if over(j) == i]
        self.add('<< /Type /Outlines /First %s /Last %s /Count %d >>' % (at(under(None)[0]), at(under(None)[-1]), len(c)) if c else 'null')
        for i, (t, p) in enumerate(c): self.add('<< /Title (%s) /Parent %s /Dest [%d 0 R /Fit]%s >>' % (esc(t), at(over(i)), first + p, ''.join(' /%s %s' % (n, at(j)) for n, j in (('Prev', beside(i, -1)), ('Next', beside(i, 1))) if j is not False) + (' /First %s /Last %s /Count %d' % (at(under(i)[0]), at(under(i)[-1]), len(under(i))) if under(i) else '')))
        root = self.add('<< /Type /Catalog /Pages %d 0 R%s >>' % (tree, ' /Outlines %d 0 R' % o if self.chapters else '')); info = self.add('<< /Title (%s) >>' % esc(title))
        out, at = b'%PDF-1.5\n', []
        for i, o in enumerate(self.obj): at.append(len(out)); out += b'%d 0 obj\n' % (i + 1) + o + b'\nendobj\n'
        x = len(out); out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(at) + 1) + b''.join(b'%010d 00000 n \n' % a for a in at)
        out += b'trailer << /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(at) + 1, root, info, x)
        with open(path, 'wb') as f: f.write(out)

def photo(w, h): # a soft ball on a slope of greys
    return bytes(int(max(30, min(235, 60 + 150 * x / w - (90 if (x - w / 2) ** 2 + (y - h / 2) ** 2 < (h / 3) ** 2 else 0)))) for y in range(h) for x in range(w))
def slides(path, w, h, n=16):
    """A dark first slide, then white ones with three points each; one has a photo, one a tinted ground."""
    p = Pdf(); im = p.grey(240, 160, photo(240, 160))
    for i in range(n):
        if i == 0: d = '.1 g 0 0 %g %g re f 1 g ' % (w, h) + text(w * .1, h * .55, h * .09, 'Operating systems', 'F2') + text(w * .1, h * .42, h * .05, 'Lecture 4: memory')
        else:
            d = ('.9 g 0 0 %g %g re f 0 g ' % (w, h) if i == 6 else '0 g ') + text(w * .06, h * .84, h * .075, 'Slide %d: what a page is' % (i + 1), 'F2')
            for k, s in enumerate(('Memory is cut into pages', 'A table says where each page lies', 'The kernel fills it when needed')): d += text(w * .08, h * (.66 - .13 * k), h * .05, '- ' + s)
            d += text(w * .9, h * .04, h * .03, str(i + 1))
        if i == 3: d += 'q %g 0 0 %g %g %g cm /Im %s Q ' % (h * .42, h * .28, w * .62, h * .1, 'Do')
        p.page(w, h, d.replace('/Im Do', '/Im1 Do'), '/Im1 %d 0 R' % im)
    p.save(path, 'Microsoft PowerPoint - lecture4_final')
def paper(path, n=24, left=(90, 60), right=(60, 90), top=80, cols=1, wide_at=(), short_at=()):
    """A4 with other margins on odd and even pages. wide_at: a figure goes over the margins; short_at: a page with two lines."""
    p = Pdf(); W, H, size = 595, 842, 10.5
    for i in range(n):
        x0, x1 = left[i % 2], W - right[i % 2]; d = ''; cw = (x1 - x0 - 20 * (cols - 1)) / cols
        for c in range(cols):
            y = H - top; words = LOREM[(i * 7 + c * 5) % 40:] + LOREM * 14; x = x0 + c * (cw + 20)
            if c == 0: d += text(x, y, 15, 'Section %d' % (i + 1), 'F2')
            y -= 26
            for l in lines(words, cw, size):
                if y < 90 or (i in short_at and y < H - top - 50): break
                d += text(x, y, size, l); y -= size * 1.35
        d += text(W / 2 - 5, 50, 9, str(i + 1))
        if i in wide_at: d += '2 w 20 300 555 120 re S '
        p.page(W, H, d)
    p.save(path, '')
def linked(path):
    """Twelve pages with chapters, a link to page 9, one to the web, the sign of a footnote on page 1, and an arrow without a word, as slides have."""
    p = Pdf(); W, H = 595, 842; p.chapters = [('The first part', 0), ('Of page faults', 4), ('The end', 9)]
    for i in range(12):
        d = text(80, 740, 18, 'Chapter page %d' % (i + 1), 'F2') + ''.join(text(80, 690 - 16 * k, 11, l) for k, l in enumerate(lines(LOREM[i * 5:] + LOREM * 6, 435, 11)[:30])); links = ()
        if i == 0:
            d = text(80, 740, 18, 'Contents', 'F2') + text(80, 690, 12, 'Go to the zebra page') + text(80, 650, 12, 'The site of nobody') + text(80, 610, 12, 'A claim that needs a proof') + text(222, 614, 7, '1') + text(80, 100, 9, '1. The proof is left to the reader.') + text(80, 160, 11, 'Another paragraph.')
            links = ((78, 686, 200, 702, 8, 700), (78, 646, 190, 662, 'http://example.org/nobody'), (221, 612, 227, 621, 0, 110), (400, 600, 500, 640, 5, 700))
        if i == 8: d += text(80, 720, 11, 'Here a zebra lives.')
        p.page(W, H, d, links=links)
    p.save(path, '')
def chapters(path):
    """200 pages: four chapters, each with sections in it."""
    p = Pdf(); p.chapters = [('Chapter %d' % (i // 40 + 1) if i % 40 == 0 else 'Section %d' % i, i) for i in range(0, 200, 10)]; p.levels = [0 if i % 40 == 0 else 1 for i in range(0, 200, 10)]
    for i in range(200): p.page(595, 842, text(80, 740, 18, 'Page number %d' % (i + 1), 'F2') + text(80, 700, 11, 'A few words of it.'))
    p.save(path, '')
def scan(path, n=4):
    """Pages that are nothing but a grey picture of a page."""
    p = Pdf(); w, h = 620, 877
    for i in range(n):
        dots = bytearray(b'\xe6' * (w * h))
        for row in range(70, h - 90, 22):
            for x in range(60, w - 60):
                if (x * 7 + row * 13 + i) % 23 > 6 and (x // 40 + row) % 5: dots[row * w + x:row * w + x + 1] = b'\x28'; dots[(row + 5) * w + x:(row + 5) * w + x + 1] = b'\x28'
        im = p.grey(w, h, bytes(dots)); p.page(595, 842, 'q 595 0 0 842 0 0 cm /Im1 Do Q', '/Im1 %d 0 R' % im)
    p.save(path, '')
def article(path, title='How a kernel starts', paragraphs=40):
    body = ''.join('<h2>Part %d</h2>' % (i // 8 + 1) * (i % 8 == 0) + '<p>%s</p>' % ' '.join(LOREM[(i * 11) % 30:] + LOREM[:(i * 5) % 40]) for i in range(paragraphs))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo('mimetype'), 'application/epub+zip')
        z.writestr('META-INF/container.xml', '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="a.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr('a.opf', '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="i"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="i">made-up</dc:identifier><dc:title>%s</dc:title><dc:creator>Nobody</dc:creator><dc:language>en</dc:language></metadata><manifest><item id="t" href="t.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="t"/></spine></package>' % title)
        z.writestr('t.xhtml', '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title></head><body><h1>%s</h1>%s</body></html>' % (title, title, body))
def broken(path):
    with open(path, 'wb') as f: f.write(b'%PDF-1.5\n1 0 obj\n<< /Type /Catalog /Pages 99 0 R >>\nendobj\nnot a pdf any more')
def words(path):
    with open(path, 'w') as f: f.write('\n\n'.join(' '.join(LOREM) for _ in range(12)))
def dictionary(folder):
    """A StarDict dictionary of four words."""
    os.makedirs(folder, exist_ok=True); at, idx, text = 0, b'', b''
    for w, t in sorted({'page': 'page\n     n 1: one side of a sheet of paper\n     2: a block of memory of a fixed size', 'kernel': 'kernel\n     n 1: the inner part of a seed\n     2: the core of an operating system', 'memory': 'memory\n     n : what a computer remembers', 'touch': 'touch\n     v : to come into contact with ' + 'something, ' * 160}.items()):
        idx += w.encode() + b'\0' + at.to_bytes(4, 'big') + len(t).to_bytes(4, 'big'); text += t.encode(); at += len(t)
    for end, data in (('.idx', idx), ('.dict', text), ('.ifo', b"StarDict's dict ifo file\nversion=2.4.2\nbookname=Small words\nwordcount=4\nidxfilesize=%d\nsametypesequence=m\n" % len(idx))):
        with open(folder + '/small' + end, 'wb') as f: f.write(data)

def all_of(folder):
    os.makedirs(folder, exist_ok=True); f = lambda n: folder + '/' + n
    slides(f('OS_lecture_4.pdf'), 960, 540); slides(f('Networks 2.pdf'), 720, 540); paper(f('Course notes.pdf'), wide_at=(9,), short_at=(5, 14)); paper(f('Two columns.pdf'), n=6, left=(48, 48), right=(48, 48), top=60, cols=2)
    scan(f('Old exam.pdf')); article(f('kernel-start.epub')); broken(f('Torn.pdf')); words(f('plain.txt'))
if __name__ == '__main__': all_of(sys.argv[1]); dictionary(sys.argv[1] + '/dictionaries/small')
