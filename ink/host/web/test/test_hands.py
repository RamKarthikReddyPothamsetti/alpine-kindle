"""What his hands do on a page, in a real Chrome without a window, with the pretend Kindle: words he marks, fields he writes in, two fingers. Situations 46 to 48 of SITUATIONS.md.
  test_hands.py [words] [fields] ...      without names: all"""
import io, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time, zipfile
from xml.etree import ElementTree
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
import hands
from kindle import H, W, web
from bench import Run, ends, note, ok
from website import Site, make

FIND = """(() => { const doc = %s, e = %s, text = %s, w = doc.createTreeWalker(e, NodeFilter.SHOW_TEXT), nodes = []; for (let n; (n = w.nextNode());) nodes.push(n);
  const all = nodes.map(n => n.data).join(''), i = all.indexOf(text); if (i < 0) throw new Error('no such words'); const at = k => { for (const n of nodes) { if (k <= n.data.length) return [n, k]; k -= n.data.length; } };
  const r = doc.createRange(); r.setStart(...at(i)); r.setEnd(...at(i + text.length)); let dx = 0, dy = 0; const f = doc.defaultView.frameElement; if (f) { const b = f.getBoundingClientRect(); dx = b.left + f.clientLeft; dy = b.top + f.clientTop; }
  return [...r.getClientRects()].filter(b => b.width > 0).map(b => [b.left + dx, b.top + dy, b.right + dx, b.bottom + dy]); })()"""


class Hands(Run):
    def find(self, words, inside="document.body", doc="document"):
        """Where these words stand: boxes of the paper (x0, row0, x1, row1), as the page itself measures them."""
        self.pair.calm(); all = self.js(FIND % (doc, inside, json.dumps(words))); s, place = self.pair.web.page.tab.scale, self.stands; return [(b[0] * s, b[1] * s + place, b[2] * s, b[3] * s + place) for b in all]
    def middle(self, words, *where): b = self.find(words, *where)[0]; return round((b[0] + b[2]) / 2), round((b[1] + b[3]) / 2)
    def waits(self, kind, since, limit=3):
        """Until such a message comes that is newer than the entry `since` of the log."""
        return self.pair.until(lambda: any(e[1] == kind for e in self.k.log[since:]), limit)
    def marks(self, first, last=None, *where):
        """Holds a word, slides on to another, asks for the words. Gives (words, before, after)."""
        k = self.k; a = first if isinstance(first, tuple) else self.middle(first, *where); b = last and (last if isinstance(last, tuple) else self.middle(last, *where)); n, t = len(k.log), time.time()
        k.marks = None; k.hold(*a); self.waits("marked", n); note("from a finger that holds to the marked word, ms", (k.log[-1][0] - t) * 1e3 if k.marks else 9e3, self.name)
        if b:
            for i in range(1, 5): k.hold_to(round(a[0] + (b[0] - a[0]) * i / 4), round(a[1] + (b[1] - a[1]) * i / 4)); time.sleep(.03)
            self.pair.calm()
        k.ask_words(); self.pair.until(lambda: k.words, 3); return k.words or ("", "", "")
    def fits(self, words, *where):
        """The boxes he has cover these words and nothing else."""
        should, has = self.find(words, *where), [(x, row, x + w, row + h) for _, x, row, w, h in self.k.marks[1]]; area = lambda all: sum((b[2] - b[0]) * (b[3] - b[1]) for b in all)
        both = sum(max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1])) for a in should for b in has)
        ok(both > .97 * area(should) and both > .8 * area(has), "%s: the marks lie on %r: %s, not %s" % (self.name, words[:40], has[:3], [tuple(map(round, b)) for b in should[:3]]))


def words(site):
    r = Hands(site); k = r.k
    def marked(what, first, last, should, *where, link=""):
        r.name = "words: " + what; got = r.marks(first, last, *where); ok(got[0] == should, "%s: %r, not %r" % (r.name, got[0], should)); ok((k.marks or [0, 0, ""])[2] == link, "%s: the address %r" % (r.name, k.marks and k.marks[2])); return got
    try:
        r.open("words"); r.pair.calm()
        got = marked("one", "paints", None, "paints"); r.fits("paints"); ok(got[1].endswith("Marking words\n\nInk moves the paper while the computer ") and got[2].startswith(", and a finger that rests"), "words: what stands around them: %r %r" % (got[1][-60:], got[2][:40]))
        ok("listeners" not in got[2] and "Hidden" not in got[2] and "Never" not in got[2] and "Shadow" not in got[2] and "Bread\ttwo euros\nButter\tthree euros" in got[2].replace("\n\n", "\n"), "words: only what can be read stands around them: %r" % got[2][300:900])
        marked("on over lines", "paints", "begun", "paints, and a finger that rests on one word marks it at once, long before the next line has begun"); r.fits("paints, and a finger that rests on one word marks it at once, long before the next line has begun")
        marked("upwards", "begun", "paints", "paints, and a finger that rests on one word marks it at once, long before the next line has begun")
        marked("over two paragraphs", "reads", "second", "reads along here.\n\nThe second")
        marked("into the next column", "Column", "harbour", "Column words start here and run down the left side until the browser has had enough of them. Then they go on to the right, where the harbour")
        marked("into the box beside it", "Left", "others", "Left box with some words.\tRight box with others")
        marked("along a table", "Bread", "three", "Bread\ttwo euros\nButter\tthree")
        marked("of pieces", "onder", None, "wonderful"); r.fits("wonderful")
        marked("a link", "goes", None, "goes", link=site.at + "long.html?from=here"); marked("a link, and on", "goes", "piece", "goes elsewhere and a wonderful piece")
        b = r.js("(() => { const b = picture.firstChild.getBoundingClientRect(); return [(b.left + b.right) / 2, (b.top + b.bottom) / 2] })()"); marked("a picture that is a link", (round(b[0] * 2), round(b[1] * 2) + k.place), None, "", link=site.at + "long.html"); ok(k.marks and not k.marks[1], "words: a picture has no marks")
        b = r.find("Bread")[0]; marked("nothing under the finger", (900, round(b[1])), None, "")
        b = r.find("Ink")[0]; marked("beside a line", (4, round(b[3]) - 2), None, "Ink"); marked("a little too low", (round(b[0]) + 9, round(b[3]) + 5), None, "Ink")
        marked("right to left", "\u0627\u0644\u0635\u063a\u064a\u0631", None, "\u0627\u0644\u0635\u063a\u064a\u0631"); r.fits("\u0627\u0644\u0635\u063a\u064a\u0631"); marked("right to left, and on", "\u0627\u0644\u0635\u063a\u064a\u0631", "\u0641\u064a", "\u0627\u0644\u0635\u063a\u064a\u0631 \u064a\u0646\u062a\u0638\u0631 \u0641\u064a"); r.fits("\u0627\u0644\u0635\u063a\u064a\u0631 \u064a\u0646\u062a\u0638\u0631 \u0641\u064a")
        marked("without spaces", "\u6e2f", None, "\u6e2f\u53e3"); marked("Hindi", "\u092c\u0902\u0926\u0930\u0917\u093e\u0939", None, "\u092c\u0902\u0926\u0930\u0917\u093e\u0939")
        marked("code", "wind", "sail", "wind:\n    sail"); marked("numbers of lines, on purpose", "1", None, "1", "code")
        marked("in a shadow tree", "trees", "words", "trees hold words", "shade.shadowRoot.firstChild")
        for frame in ("same", "stranger"):
            b = r.js("(() => { const b = %s.getBoundingClientRect(); return [b.left, b.top] })()" % frame); x, row = round(b[0] * 2) + 110, round(b[1] * 2) + k.place + 32
            got = r.marks((x, row), (x + 330, row)); ok("the frame stand" in got[0] and k.marks and k.marks[1] and abs(k.marks[1][0][2] - row) < 40, "words: in a page inside (%s): %r at %s" % (frame, got[0], k.marks))
        ok(r.js("noticed") == 0 and r.js("String(getSelection())") == "", "words: the page notices nothing: %s" % r.js("noticed"))
        r.name = "words: all the marks go along"; r.marks("harbour", "wait"); r.js("head.style.height = '333px'"); r.pair.calm(); r.fits("harbour lies and the boats wait")
        r.js("cols.remove()"); r.pair.calm(); ok(k.marks == (0, [], ""), "words: what is no more has no marks: %s" % (k.marks,))
        r.marks("Ink", "finger"); k.hold_off(); r.pair.until(lambda: k.marks == (0, [], ""), 2); ok(k.marks == (0, [], ""), "words: HOLD OFF")
        r.name = "words: seven screens"; first = r.middle("Ink"); k.jump(9000); r.pair.calm(); t = time.time(); k.hold(*first); k.hold_to(500, 9700); r.pair.calm(); k.ask_words(); r.pair.until(lambda: k.words, 5); note("seven screens marked, s", time.time() - t, r.name)
        ok(k.words and len(k.words[0]) > 4000 and k.words[0].startswith("Ink moves") and len(k.marks[1]) > 60, "%s: %d letters, %d boxes" % (r.name, len(k.words[0]) if k.words else 0, len(k.marks[1])))
        for what, values in (("larger letters", {"size": 250}), ("turned", {"w": H, "h": W, "size": 200})):
            r.name = "words: " + what; k.jump(0); k.shape(**values); r.pair.until(lambda: k.edition and k.has(0, 900)); r.pair.calm(); marked(what, "paints", "marks it", "paints, and a finger that rests on one word marks"); r.fits("paints, and a finger that rests on one word marks")
        k.shape(w=W, h=H); r.open("words-bar"); r.name = "words: in a bar"; r.pair.calm(); k.jump(2000); r.pair.calm(); b = r.js(FIND % ("document", "bar", '"news"'))[0]; k.marks = None; k.hold(round(b[0] + b[2]), round(b[1] + b[3]), 1); r.pair.until(lambda: k.marks, 2); k.ask_words(); r.pair.until(lambda: k.words, 2)
        ok(k.words and k.words[0] == "news" and k.marks[1][0][0] == 1 and abs(k.marks[1][0][2] - 2 * b[1]) < 3, "%s: %s %s" % (r.name, k.words and k.words[0], k.marks))
        ok(not k.strange and not r.pair.notes, "words: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()


def fields(site):
    r = Hands(site); k = r.k
    def value(id): return r.js("(e => e.value ?? e.textContent)(%s)" % id)
    def calm(what=None):
        """Until all he has written is in the page and comes back from there."""
        t = r.pair.until(lambda: k.right_up_to == k.written, 5); ok(t is not None, "%s: %s: the page has letter %d of %d" % (r.name, what, k.right_up_to, k.written)); r.pair.calm()
    def taps(id, doc="document"):
        """On a field; gives it as the Kindle knows it then."""
        r.pair.calm(); b = r.js("(() => { const b = %s.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom] })()" % id); s = k.size / 100; k.keys = False; n = len(k.log); t = time.time()
        layer = next((l for l in k.layers if l["y"] <= b[1] * s < l["y"] + l["h"]), None); x, row = round((b[2] - 12) * s), round((b[1] + b[3]) / 2 * s); k.tap(x, row - layer["y"] if layer else row + k.place, layer["number"] if layer else 0)
        opens = r.pair.until(lambda: k.keys, 3); ok(opens is not None, "%s: a tap on %s opens the keyboard" % (r.name, id)); note("from a tap on a field to the keyboard, ms", (time.time() - t) * 1e3 if opens is not None else 3e3, r.name + " " + id); r.pair.calm(); return k.field or {}
    def cursor(id, at):
        """Is the cursor where the page would draw it: behind letter `at` of this element's text?"""
        b = r.js(FIND % ("document", id, json.dumps(at)))[-1]; s = k.size / 100; w, x, row, _, h = k.field["cursor"]; ok(abs(x - b[2] * s) < 4 and row - 4 <= b[3] * s + k.place - 6 <= row + h + 4 and h > 20, "%s: the cursor is at %s, not at %s" % (r.name, k.field["cursor"], [round(v * s) for v in b]))
    try:
        r.open("fields"); r.pair.calm(); r.name = "fields"; ok(k.field is None and not k.keys, "fields: none has the cursor")
        for id, kind, before, after in (("line", 1, "The wind is fair today", ""), ("mail", 3, "a@b.example", ""), ("number", 4, "", ""), ("secret", 5, "", ""), ("empty", 1, "", ""), ("rich", 2, "Rich words here", ""), ("send", 1, "", "")):
            f = taps(id); ok((f.get("kind"), f.get("before"), f.get("after")) == (kind, before, after) and f["cursor"][4] > 20, "fields: %s is %s" % (id, f))
            b = r.js("(() => { const b = %s.getBoundingClientRect(); return [b.left, b.top, b.right - b.left, b.bottom - b.top] })()" % id); ok(all(abs(p - q) < 3 for p, q in zip(f["box"][1:], (b[0] * 2, b[1] * 2 + k.place, b[2] * 2, b[3] * 2))), "fields: %s lies at %s, not at %s" % (id, f["box"], b))
        k.keys = False; taps("send"); k.tap(500, r.middle("Some words above", "above")[1]); r.pair.until(lambda: not k.field, 3); ok(k.field is None and not k.keys, "fields: a tap beside it closes the keyboard")
        x, y = r.middle("Write something"); k.tap(x, y); ok(r.pair.until(lambda: k.keys and k.field and k.field["kind"] == 1, 3) is not None, "fields: a button gives a field the cursor"); r.pair.calm()

        # writing
        n = len(k.log); sent = {}; words = "a quick word or two."
        for c in words: sent[k.types(c)] = time.time(); time.sleep(.08)
        calm("fast typing"); came = {}
        for e in k.log[n:]:
            if e[1] == "field":
                for number in [i for i in sent if i <= e[3] and i not in came]: came[number] = e[0]
        for i in sent: note("from a letter until the page has it, ms", (came.get(i, 9e9) - sent[i]) * 1e3, "20 letters at 80 ms")
        ok(value("empty") == words and k.field["before"] == words, "fields: he wrote %r, and it is %r" % (words, value("empty")))
        t = time.time(); k.replaces(4, "four."); r.pair.until(lambda: k.right_up_to == k.written, 5); note("from a letter until the page has it, ms", (time.time() - t) * 1e3, "a corrected word"); calm("a corrected word"); ok(value("empty") == "a quick word or four." and k.field["before"] == "a quick word or four.", "fields: a corrected word: %r" % value("empty"))
        k.moves(-5, 0); calm("the space bar"); ok(k.field["before"] == "a quick word or " and k.field["after"] == "four.", "fields: the cursor has gone: %s" % k.field)
        for _ in range(6): k.key("Backspace"); time.sleep(.05)
        calm("delete held down"); ok(value("empty") == "a quick wofour.", "fields: six letters deleted: %r" % value("empty")); k.key("Cmd+a"); calm("all"); ok(k.marks[0] == 1 and k.marks[1] and k.marks[1][0][3] > 100, "fields: all is chosen: %s" % (k.marks,)); k.types("n"); calm("over what was chosen"); ok(value("empty") == "n" and k.marks == (0, [], ""), "fields: what was chosen is replaced: %r %s" % (value("empty"), k.marks))
        k.key("Backspace"); calm("the last letter"); ok(value("empty") == "" and k.field["cursor"][4] > 20, "fields: empty again: %s" % k.field)
        for c in "\u00e9\u0928\u5c0f'.,&%(": k.types(c)
        calm("other letters"); ok(value("empty") == "\u00e9\u0928\u5c0f'.,&%(", "fields: other letters: %r" % value("empty"))
        f = taps("mail"); k.replaces(7, "mail.example"); calm(); ok(value("mail") == "a@b.mail.example", "fields: a corrected address: %r" % value("mail"))
        long = "Pasted words, again and again. " * 97; f = taps("large"); k.key("Cmd+a")
        for i in range(0, len(long), 400): k.types(long[i:i + 400])
        calm("a pasted text"); ok(value("large") == long and k.field["after"] == "" and len(k.field["before"]) == 200, "fields: a pasted text: %d letters of %d" % (len(value("large")), len(long)))

        # the cursor
        r.open("fields"); r.pair.calm(); r.name = "fields: the cursor"; taps("large"); k.key("Cmd+Up"); k.moves(0, 1); k.moves(9, 0); calm(); ok(k.field["before"].endswith("line\nA second "), "%s: %r" % (r.name, k.field["before"])); up = k.field["cursor"][2]
        k.moves(0, 1); calm(); ok(k.field["cursor"][2] > up + 20 and "First line" in k.field["before"] and "After" in k.field["after"], r.name + ": a line further down, in the same paragraph: %s" % k.field)
        for _ in range(6): k.moves(0, 1)
        k.key("Cmd+Up"); k.moves(0, 3); calm(); empty = k.field["cursor"]; ok(k.field["cursor"][4] > 20, r.name + ": in an empty line it has a height: %s" % (empty,))
        r.js("large.scrollTop = 0"); taps("line"); k.key("Cmd+Left"); k.moves(3, 0); calm(); cursor_at = r.js("(() => { const b = line.getBoundingClientRect(); return b.left })()"); ok(k.field["before"] == "The" and 0 < k.field["cursor"][1] - cursor_at * 2 < 110, "%s: behind three letters: %s" % (r.name, k.field["cursor"]))
        k.types(" word" * 30); calm(); ok(k.field["cursor"][1] <= k.field["box"][1] + k.field["box"][3], r.name + ": in a line longer than its field: %s" % k.field)
        taps("rich"); k.key("Enter"); k.types("Two"); calm(); cursor("rich", "Two"); ok(k.field["before"].endswith("here\nTwo"), r.name + ": a new line in a rich field: %r" % k.field["before"])

        # words marked in a field
        r.name = "fields: words in one"; b = r.js("(() => { const b = line.getBoundingClientRect(); return [b.left, b.top, b.bottom] })()"); line = r.js("line.value"); r.js("line.scrollLeft = 0; line.value = 'The wind is fair today'"); k.marks = None; k.hold(round(b[0] * 2) + 95, round(b[1] + b[2]) + k.place); r.pair.until(lambda: k.marks, 3); r.pair.calm()
        k.ask_words(); r.pair.until(lambda: k.words, 3); ok(k.marks[0] == 1 and k.words == ("wind", "The ", " is fair today"), "%s: %s %s" % (r.name, k.marks, k.words)); k.types("rain"); calm(); ok(value("line") == "The rain is fair today", r.name + ": and replaced: %r" % value("line"))
        x, y = r.middle("here", "rich"); k.marks = None; k.hold(x, y); r.pair.until(lambda: k.marks, 3); r.pair.calm(); k.types("there"); calm(); ok("words there" in r.js("rich.textContent"), r.name + ": in a rich one: %r" % r.js("rich.textContent"))

        # the page answers
        r.name = "fields: the page"; taps("send"); k.types("hello"); k.key("Enter"); calm("Enter"); ok(r.js("sent.textContent") == "Sent: hello" and k.field and k.field["before"] == "", "%s empties it: %s, %s" % (r.name, r.js("sent.textContent"), k.field))
        taps("phone")
        for c in "12345678": k.types(c)
        calm("a number with spaces"); ok(k.field["before"] == "123 456 78", "%s puts spaces in: %r" % (r.name, k.field["before"]))
        r.js("phone.value = '999'"); r.pair.until(lambda: k.field and k.field["before"] == "999", 4); ok(k.field and k.field["before"] == "999", "%s changes it by itself: %r" % (r.name, k.field and k.field["before"]))
        taps("code"); k.types("1"); calm("a code"); k.types("2"); calm("a code"); ok((value("code"), value("next")) == ("1", "2"), "%s goes on to the next field: %s" % (r.name, (value("code"), value("next"))))
        r.js("next.remove()"); r.pair.until(lambda: not k.field, 4); ok(k.field is None and not k.keys, r.name + " takes the field away")
        ok(r.js("keys.filter(k => k.length > 1 && !['Enter', 'Backspace'].includes(k)).join()") == "", "fields: the page has heard no other keys: %s" % r.js("keys.filter(k => k.length > 1).join()"))

        # what nobody may keep
        r.name = "fields: a password"; secret = "Zx9-never-%d" % time.time(); taps("secret"); k.types(secret[:9])
        for c in secret[9:]: k.types(c)
        calm("a password"); ok(value("secret") == secret and k.field["kind"] == 5 and k.field["before"] == k.field["after"] == "", "%s: %s" % (r.name, k.field)); k.key("Cmd+a"); calm(); k.ask_words(); r.pair.until(lambda: k.words is not None, 3); ok(k.words == ("", "", ""), "%s is not among the words: %s" % (r.name, k.words))
        r.js("secret.type = 'text'"); r.pair.calm(); time.sleep(.6); r.pair.calm(); ok(not k.field or k.field["before"] == k.field["after"] == "", r.name + ", also when the page shows it: %s" % k.field); time.sleep(2.2)
        b = r.js("(() => { const b = stranger.getBoundingClientRect(); return [b.left, b.top] })()"); k.keys = False; k.tap(round(b[0] * 2) + 100, round(b[1] * 2) + 40 + k.place); ok(r.pair.until(lambda: k.keys and k.field["kind"] == 5, 3) is not None, "fields: a password in a page of another site: %s" % k.field); r.pair.calm()
        ok(abs(k.field["cursor"][2] - (b[1] * 2 + 40 + k.place)) < 40, "fields: its cursor lies in that page: %s, the page at %s" % (k.field["cursor"], b)); k.types(secret); calm(); k.key("Backspace"); calm()
        r.pair.halts(); r.pair.web.keeps(at_once=True); held = [f for d, _, all in os.walk(r.pair.folder) for f in all if os.path.isfile(d + "/" + f) and secret[3:9].encode() in open(d + "/" + f, "rb").read()]; r.pair.runs(); ok(not held and not any("never" in n for n in r.pair.notes), "fields: the password is in %s, %s" % (held, r.pair.notes))

        # fields that a page opens with, and one at the bottom
        r.open("starts-inside"); r.pair.calm(); ok(k.field and k.field["kind"] == 3 and not k.keys, "fields: the page gives it the cursor, the keyboard stays closed: %s" % k.field); taps("who"); ok(k.keys, "fields: a tap on a field that has the cursor")
        r.open("talk"); r.name = "fields: at the bottom"; f = taps("write"); ok(f and f["kind"] == 2 and f["cursor"][0] == 1, "%s: it lies in the bar: %s" % (r.name, f)); k.types("Good morning"); calm(); ok(k.field["before"] == "Good morning", r.name); k.key("Enter"); calm(); ok(k.field["before"] == "" and r.js("list.lastChild.textContent") == "Good morning", "%s: Enter sends: %s" % (r.name, k.field))
        r.open("words"); ok(k.field is None and not k.keys, "fields: another page has none"); ok(not k.strange and not r.pair.notes, "fields: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()


def larger(site):
    r = Hands(site); k = r.k
    def fingers(much, x, y, limit=6):
        """Two fingers at this place of the glass; until he sees it sharp."""
        e, t = k.edition, time.time(); k.larger(x + k.aside, y + k.place, much); done = r.pair.until(lambda: k.edition != e and k.has(k.place, k.place + k.h), limit); ok(done is not None, "%s: it comes" % r.name); note("from two fingers until it is sharp, s", 9 if done is None else done, r.name); r.pair.calm()
    def at(words, *where): b = r.find(words, *where)[0]; return (b[0] + b[2]) / 2 - k.aside, (b[1] + b[3]) / 2 - k.place
    try:
        r.open("words"); r.name = "larger"; k.jump(300); r.pair.calm(); lines = lambda: r.js("one.getClientRects().length + one.getBoundingClientRect().height"); was = lines()
        for much, times in ((2000, 2), (1300, 2.625), (1900, 5), (1500, 5), (300, 1.5), (300, 1)):
            r.name = "larger: %g times" % times; x, y = at("browser has"); fingers(much, round(x), round(y)); u, v = at("browser has")
            ok(abs(k.wide / k.w - times) < .01 and k.size_there == round(200 * times), "%s: %.2f, %d %%" % (r.name, k.wide / k.w, k.size_there)); ok((abs(u - x) < 4 or k.aside in (0, k.wide - k.w)) and (abs(v - y) < 4 * times or k.place in (0, k.rows - k.h)), "%s: what lay under them at %d, %d lies at %d, %d now" % (r.name, x, y, u, v))
            ok(lines() == was, r.name + ": the lines are the same"); r.first_rows = 0; r.right()
            if os.environ.get("SHOTS"): k.picture("%s/larger-%g.pbm" % (os.environ["SHOTS"], times))
        r.name = "larger: hardly"; e = k.edition; fingers(1050, 500, 700); ok(k.wide == k.w and k.edition != e, "%s, but it is answered" % r.name)
        r.name = "larger: words and a field"; k.jump(0); r.pair.calm(); fingers(2200, 300, 400); r.marks("paints", "marks"); r.fits("paints, and a finger that rests on one word marks"); ok(k.words and k.words[0] == "paints, and a finger that rests on one word marks", "%s: %s" % (r.name, k.words))
        r.name = "larger: dark"; k.shape(dark=1); r.pair.until(lambda: k.edition and k.has(k.place, k.place + k.h)); r.first_rows = 0; r.right(); ok(k.wide > 2 * k.w, "%s: it stays larger" % r.name); k.shape(dark=0)
        r.open("words-bar"); r.name = "larger: another page"; ok(k.wide == k.w and k.aside == 0, r.name + " is as large as ever"); k.jump(3000); r.pair.calm(); r.name = "larger: a bar"; fingers(1500, 536, 724); ok([(l["kind"], l["w"]) for l in k.layers] == [(0, k.wide)] and len(k.layers[0]["rows"]) == k.layers[0]["h"], "%s: it is as wide as the paper: %s, %d" % (r.name, [(l["kind"], l["w"]) for l in k.layers], k.wide)); r.first_rows = 0; r.right(); r.swipes(3, 1); r.rest()
        r.open("forbids"); r.name = "larger: a page that forbids it"; r.pair.calm(); fingers(2000, 500, 500); ok(k.wide == 2 * k.w, r.name); r.first_rows = 0; r.right()
        r.open("sideways"); r.name = "larger: a wide one"; r.pair.calm(); fingers(1500, 500, 900); ok(k.wide > k.w and any(g[4] == 2 for g in k.grabs), "%s: %s" % (r.name, k.grabs)); r.first_rows = 0; r.right()
        r.open("opener"); r.name = "larger: a page opens another"; k.jump(1200); r.pair.calm(); fingers(2000, 500, 500); r.taps("Another page"); r.pair.until(lambda: k.title == "long" and k.has(0, k.h)); ok(k.title == "long" and k.wide == k.w, "%s: %s, %d" % (r.name, k.title, k.wide)); r.pair.calm(); k.do(1); r.pair.until(lambda: k.title == "opener"); r.pair.calm(); ok(k.wide == k.w, "%s, and back: %s" % (r.name, r.pair.notes)); r.first_rows = 0; r.right()
        ok(not k.strange and not r.pair.notes, "larger: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()


def ways(site):
    """Back and forward: 17, 18, 49, 50 and 96."""
    r = Hands(site); k = r.k
    def back(title, place=None, what=1):
        k.do(what); done = r.pair.until(lambda: k.title == title and k.has(k.place, k.place + k.h) and (place is None or abs(k.place - place) < 3), 20); r.pair.calm()
        ok(done is not None, "%s: %s at %s is there, not %s at %d" % (r.name, title, place, k.title, k.place)); note("back or forward, s", 20 if done is None else done, r.name)
    try:
        r.name = "ways"; ok(k.address == "" and not k.flags & 1, "ways: the start page is first, with no way back")
        r.open("long"); k.jump(9000); r.rest(); r.open("table"); r.name = "ways: back and forward"; back("long", 9000); ok(k.flags & 3 == 3, r.name + ": both ways are open"); back("table", 0, 2); ok(k.flags & 3 == 1, r.name + ": only back"); back("long", 9000)
        k.do(1); ok(r.pair.until(lambda: k.address == "" and not k.flags & 1, 4) is not None, "ways: back to the start page: %r" % k.address); r.pair.calm(); n = len(k.log); k.do(1); ok(r.pair.until(lambda: any(e[1] == "leave" for e in k.log[n:]), 3) is not None, "ways: one more leaves Web")
        r.open("words"); r.name = "ways: over a page that only sends him on"; k.go(site.at + "check.html"); r.pair.until(lambda: k.title == "long", 6); r.pair.calm(); back("words")
        r.name = "ways: over one that he has answered"; k.go(site.at + "check-tap.html"); r.pair.until(lambda: k.title == "check-tap", 5); r.taps("Yes"); r.pair.until(lambda: k.title == "long", 5); r.pair.calm(); back("check-tap"); back("words")
        r.name = "ways: over a page that adds to the history"; k.go(site.at + "pushes.html"); r.pair.until(lambda: k.address.endswith("?more"), 5); r.pair.calm(); back("words")
        r.name = "ways: another address while one is loading"; k.go(site.at + "hangs.html"); time.sleep(.5); t = time.time(); k.go(site.at + "table.html"); ok(r.pair.until(lambda: k.title == "table" and k.has(0, k.h), 5) is not None and time.time() - t < 2, "%s: %s after %.1f s" % (r.name, k.title, time.time() - t)); r.pair.calm(); time.sleep(4); ok(k.title == "table", r.name + ": the old one does not come later")
        r.name = "ways: loaded again"; r.open("long"); k.jump(5000); r.pair.calm(); e = k.edition; k.do(3); ok(r.pair.until(lambda: k.edition != e and k.has(5000, 5000 + k.h), 5) is not None and k.place == 5000, "%s: at his place, %d" % (r.name, k.place)); r.first_rows = 0; r.right()
        r.name = "ways: Chrome begins to go back and does nothing"; r.open("long"); r.open("table"); r.pair.calm(); chrome = r.pair.web.engine.chrome; real, tab, lost = chrome.send, r.pair.web.page.tab, []
        def send(method, *a, **k):
            if method == "Page.navigateToHistoryEntry" and not lost: lost.append(1); tab.leaving = True; return 0
            return real(method, *a, **k)
        chrome.send = send; back("long"); ok(lost, r.name); del chrome.send
        ok(not k.strange and not r.pair.notes, "ways: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()


def alone(site):
    """What the page does by itself while he rests: 51 to 53, 56, 57; its own bar for how far he has read (29); how far it has loaded (30)."""
    r = Hands(site); k = r.k
    def watch(seconds):
        """The rows and bytes that come meanwhile."""
        n, b = len(k.log), k.bytes; time.sleep(seconds); return [e for e in k.log[n:] if e[1] == "rows"], (k.bytes - b) / seconds
    try:
        for name, height in (("reads", 102), ("reads-alone", 0), ("reads-by-style", 0)):
            r.open(name); k.jump(4000); r.pair.calm(); k.jump(9000); r.pair.calm(); time.sleep(.5); r.pair.calm(); shown = [(l["kind"], l["h"]) for l in k.layers]; ok(shown == ([(0, height)] if height else []), "alone: %s: no bar of its own: %s" % (name, shown))
            if height: ok(sum(r2.count(b"\xff") for y, r2 in k.layers[0]["rows"].items() if y < 98) < 200 and k.layers[0]["rows"][97].count(b"\xff") == 0, "alone: %s: its line is gone" % name)
        k.loads.clear(); r.open("late"); r.pair.until(lambda: k.loads and k.loads[-1][1] == 100, 8); up = [v for _, v in k.loads]; r.name = "alone: loading"; ok(up[-1] == 100 and up == sorted(up) and len(set(up)) > 2 and up[0] <= 25, "%s goes up to 100: %s" % (r.name, up))
        k.loads.clear(); k.do(3); r.pair.until(lambda: k.loads and k.loads[-1][1] == 100, 8); up = [v for _, v in k.loads]; ok(up and up[-1] == 100, "%s again: %s" % (r.name, up))
        r.open("advert"); r.pair.calm(); e, place = k.edition, k.place; ad = [round(v * 2) for v in r.js("(() => { const b = ad.getBoundingClientRect(); return [b.top, b.bottom] })()")]; rows, rate = watch(6.5); note("a changing advert, bytes a second", rate, "advert"); ok(len(rows) >= 3 and all_in(rows, ad) and (k.edition, k.place) == (e, place), "alone: an advert every 2 s: only its rows come: %s, it lies at %s" % ([(x[3], x[4]) for x in rows], ad))
        r.open("counter"); r.pair.calm(); rows, rate = watch(6); note("a counter, bytes a second", rate, "counter"); ok(len(rows) >= 4 and rate < 2000 and all(x[4] < 100 for x in rows), "alone: a counter goes on: %d times in 6 s, %.0f bytes a second" % (len(rows), rate))
        r.open("ball"); r.pair.calm(1); box = [round(v * 2) for v in r.js("(() => { const b = document.images[0].getBoundingClientRect(); return [b.top, b.bottom] })()")]; ink = sum(bin(int.from_bytes(k.store[y][1], "big")).count("1") for y in range(box[0] + 40, box[1] - 40)); share = ink / ((box[1] - box[0] - 80) * k.w); ok(share > .02, "alone: a moving picture is there: %.1f %% ink" % (share * 100))
        first, _ = watch(14); turns = {round(x[0], 1) for x in first}; then, rate = watch(8); times = {round(x[0], 1) for x in then}; note("a moving picture after a while, bytes a second", rate, "ball"); ok(1 < len(turns) <= 9 and not k.film.film and rate < 20000 and len(times) <= 4, "alone: it moves now and then, and more and more seldom: %d, then %d changes" % (len(turns), len(times)))
        r.open("messages"); r.pair.calm(); time.sleep(2); ok(k.place == k.rows - k.h, "alone: he is at the last message: %d of %d" % (k.place, k.rows)); had, t = k.rows, time.time(); r.pair.until(lambda: k.rows > had and k.place == k.rows - k.h and k.has(k.place, k.rows), 5); ok(k.place == k.rows - k.h and k.rows > had, "alone: a message comes, and he goes along: %d of %d" % (k.place, k.rows))
        k.jump(500); time.sleep(4); ok(k.place == 500 and k.has(500, 500 + k.h), "alone: he reads further up, and stays there: %d" % k.place)
        r.open("reloads"); k.jump(3000); r.pair.calm(); e = k.edition; r.pair.until(lambda: k.edition != e, 5); time.sleep(.6); ok(k.place == 3000 and k.has(3000, 3000 + k.h), "alone: a page loads itself again, and he stays: %d" % k.place)
        ok(not k.strange and not r.pair.notes, "alone: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()
def all_in(rows, box): return all(box[0] - 70 <= x[3] and x[3] + x[4] <= box[1] + 70 for x in rows)


def keeps(site):
    """A page as a book, and a page for his computer: 25, 61, 73, 97."""
    r = Hands(site); k = r.k; title = "Boats & nets: a <quiet> morning"
    def out(): return sorted(f for f in os.listdir(r.pair.folder + "/outbox")) if os.path.isdir(r.pair.folder + "/outbox") else []
    try:
        k.go(site.at + "story.html"); r.pair.until(lambda: k.title.startswith("Boats") and k.has(0, k.h), 6); r.name = "a book"; r.pair.until(lambda: k.flags & 8, 6); ok(k.flags & 8, "a book: the page can be saved"); k.jump(2000); r.pair.calm(); edition = k.edition; t = time.time(); k.do(5); time.sleep(.05); k.swipe(rest=.5); place = k.place
        ok(r.pair.until(lambda: k.saved, 15) is not None, "a book: it comes"); note("a page with two pictures as a book, s", time.time() - t, "story"); ok(k.saved == ["Boats & nets_ a _quiet_ morning.epub"], "a book: its name: %s" % k.saved); k.jump(k.place); r.pair.calm(); ok(k.edition == edition and k.place == place, "a book: he stays where he is"); r.first_rows = 0; r.name = "story"; r.right()
        things = out(); data = open(r.pair.folder + "/outbox/" + things[0], "rb").read(); head, book = data.split(b"\n\n", 1); z = zipfile.ZipFile(io.BytesIO(book)); names = z.namelist(); pages = {n: ElementTree.fromstring(z.read(n)) for n in names if n.endswith(("xhtml", "opf", "ncx", "xml"))}
        ok(names[0] == "mimetype" and z.infolist()[0].compress_type == 0 and z.testzip() is None and b"name Boats" in head, "a book: whole, and in order: %s" % names); page = z.read("page.xhtml").decode(); words = " ".join("".join(pages["page.xhtml"].itertext()).split())
        for part in ("<h1>Boats &amp; nets: a &lt;quiet&gt; morning</h1>", 'lang="en-GB"', "<b>bold</b>", "<i>slanted</i>", "H<sub>2</sub>O", "<code>x = 1</code>", 'long.html">a link</a>', '<h3 id="c1">The first part</h3>', "Mountains, far away.", "<ol>\n<li>\n<p>Bread</p>", "<b>knots</b>", "<td>Anna</td><td>6:30</td>", "if wind:\n    sail(4)</pre>"): ok(part in page, "a book: %r is in it" % part)
        for part in ("Sign in", "Share", "Imprint", "Ten boats", "World"): ok(part not in words, "a book: %r is not in it" % part)
        ok(page.count("Boats &amp; nets") == 2 and b"<dc:language>en-GB" in z.read("book.opf") and z.read("chapters.ncx").count(b"<navPoint") == 3, "a book: title once, language, chapters"); shots = [n for n in names if n.endswith(".jpg")]; ok(len(shots) >= 3 and shots[0].startswith("p1-") and all(z.read(n)[:2] == b"\xff\xd8" and len(z.read(n)) > 10000 for n in shots), "a book: a picture, and a high one in pieces: %s" % shots)
        if os.environ.get("SHOTS"): open(os.environ["SHOTS"] + "/story.epub", "wb").write(book)
        k.do(5); r.pair.until(lambda: len(k.saved) > 1, 15); ok(len(out()) == 2, "a book: saved again, it is a second one"); r.open("pictures"); r.pair.calm(); time.sleep(.5); ok(not k.flags & 8, "a book: a page without text cannot be saved"); k.says.clear(); k.do(5); r.pair.until(lambda: k.says, 4); ok(k.says == ["There is nothing to read on this page that could be saved."], "a book: %s" % k.says)
        r.open("words"); k.jump(600); r.pair.calm(); r.name = "to the computer"; k.do(7); r.pair.until(lambda: k.shared, 5); folder = r.pair.folder + "/shared/"; files = sorted(os.listdir(folder)); note_ = open(folder + files[0]).read(); ok(k.shared == ["words"] and len(files) == 3 and files[2] == "LATEST.md" and files[0].endswith(" words.md") and files[1].endswith(" words.png"), "%s: %s" % (r.name, files))
        seen, whole = note_.split("## The whole page"); ok(note_.startswith("# words\n\n- kind: web page\n") and "- source: %swords.html" % site.at in note_ and "Marking words" in whole and "listeners" not in whole and "Marking words" not in seen.split("## On the screen")[1] and "Bread\ttwo euros" in seen, "%s: %s" % (r.name, seen[:300]))
        ok(open(folder + files[1], "rb").read()[:4] == b"\x89PNG" and open(folder + "LATEST.md").read() == note_ and r.pair.clip == [(folder + files[1], "words\n%swords.html" % site.at)], "%s: the picture, also for the clipboard" % r.name); k.do(7); r.pair.until(lambda: len(k.shared) > 1, 5); ok(len(os.listdir(folder)) == 5, "%s: a second time, beside the first" % r.name)
        ok(not any(w in n for n in r.pair.notes for w in ("words", "Boats", "http")), "nothing of a page is in the log: %s" % r.pair.notes); ok(not k.strange and not r.pair.notes, "keeps: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()


def lists(site):
    """A list to choose from: Chrome's own would open in a window that nobody sees."""
    r = Hands(site); k = r.k; middle = lambda e: [round(v * 2) for v in r.js("(() => { const b = %s.getBoundingClientRect(); return [(b.left + b.right) / 2, (b.top + b.bottom) / 2 + scrollY]; })()" % e)]
    try:
        r.open("choose"); r.pair.calm(); short = k.rows; k.tap(*middle("s")); ok(r.pair.until(lambda: k.rows > short + 4000, 3) is not None, "lists: it opens, whole: %d rows, now %d" % (short, k.rows)); r.pair.calm(); x, y = middle("s.options[80]"); k.jump(y - 700); r.rest(); r.first_rows = 0; r.right()
        k.tap(x, y); ok(r.pair.until(lambda: k.title == "Harbour 80" and k.rows == short, 4) is not None, "lists: he picks one, and it closes: %r, %d rows" % (k.title, k.rows)); r.pair.calm(); k.says.clear(); k.tap(*middle("f")); r.pair.until(lambda: k.says, 2); ok(k.says == ["Files can't be sent from here."], "lists: %s" % k.says)
    finally: r.pair.end()


def poster(site):
    """A thing as large as the window that stands still behind a hole in the page (advertisements do that): he passes it as anything else, and nothing of it stays on his glass."""
    r = Hands(site); k = r.k
    try:
        r.open("poster"); r.pair.calm(); rows, stood = k.rows, []; ok(rows > 12000 and not k.layers, "poster: the page is whole: %d rows" % rows)
        while k.place < 9000 and len(stood) < 12: before = k.place; k.swipe(1, rest=.7); k.jump(k.place); r.pair.calm(); stood.append((k.rows, len(k.layers))); ok(k.place > before, "poster: he goes on, from %d" % before)
        ok(set(stood) == {(rows, 0)}, "poster: nothing stands, and the page stays as long as it is: %s" % set(stood))
        r.open("over-a-photo"); r.pair.calm(); low = dict(k.layers[0], rows=dict(k.layers[0]["rows"])); dots = [low["rows"][y] for y in range(4, 40)]; k.jump(4000); r.pair.calm()
        ok(low["h"] == 400 and all(d == bytes(len(d)) for d in dots), "what stands over a photo is white like any ground, not a piece of the photo"); ok(k.layers[0]["rows"] == low["rows"], "and looks the same when the photo is gone")
    finally: r.pair.end()


def fails(site):
    """What goes wrong between Chrome and the world: 61, 64 to 67, 103."""
    r = Hands(site); k = r.k; white = lambda: not any(map(any, k.view()))
    def closed():
        s = socket.socket(); s.bind(("127.0.0.1", 0)); n = s.getsockname()[1]; s.close(); return "http://127.0.0.1:%d/" % n
    try:
        for name, to, why in (("no such address", "http://nothing.invalid/", "There is no website at this address."), ("nobody answers", closed(), "The website does not answer."), ("it hangs up", site.at + "hangs-up", "The website does not answer."), ("in circles", site.at + "circle", "The website sends you round in circles."),
                              ("the website refuses", site.at + "refuses", "The website has nothing at this address."), ("no proof", site.at.replace("http:", "https:"), "The reason: ssl protocol error."), ("a port that is not for pages", "http://127.0.0.1:1/", "The reason: unsafe port.")):
            r.open("long"); r.pair.calm(); r.name = name; t = time.time(); k.go(to); r.pair.until(lambda: k.sentence, 6); note("told that a page does not come, s", time.time() - t, name); r.pair.calm()
            ok(k.sentence == "This page did not open. " + why, "%s: %r" % (name, k.sentence)); ok(k.address == to and k.rows == k.h and white() and not k.flags & 4 and k.loads[-1][1] == 100, "%s: an empty page with this address: %r, %d rows, %s, %d, %s" % (name, k.address, k.rows, white(), k.flags, k.loads[-3:]))
            k.tap(500, 700); k.do(3); r.pair.until(lambda: not k.sentence, 4); ok(r.pair.until(lambda: k.sentence, 6) is not None, name + ": loaded again, it is told again"); k.do(1); ok(r.pair.until(lambda: k.title == "long" and not k.sentence and k.has(0, k.h), 20) is not None, "%s: back to the page before: %r at %r, %r, %s" % (name, k.title, k.address, k.sentence, k.loads[-4:]))
        r.name = "turned while no page came"; k.go("http://nothing.invalid/"); r.pair.until(lambda: k.sentence, 5); k.shape(w=1448, h=1072); r.pair.until(lambda: k.rows == 1072, 4); r.pair.calm(); ok(k.sentence.startswith("This page did not") and white(), "%s: %r" % (r.name, k.sentence)); k.shape(w=1072, h=1448); r.open("long"); r.pair.calm()
        for name, to, said in (("an answer without a page", site.at + "nothing", []), ("a file", site.at + "file.zip", ["Files can't be downloaded here."]), ("no address", "http://[bad/", ["This is not an address that can be opened."]), ("a program", "mailto:a@b.c", ["Only addresses of websites can be opened here."])):
            k.says.clear(); before = k.view(); k.go(to); r.pair.until(lambda: said and k.says, 3); time.sleep(.4); r.pair.calm(); ok(k.says == said and k.view() == before and k.title == "long" and not k.flags & 4, "%s: he keeps his page: %s" % (name, k.says))
        r.name = "a site that thinks"; k.says.clear(); t = time.time(); k.go(site.at + "hangs-long.html"); r.pair.until(lambda: k.says, 12); note("told that a website has not answered yet, s", time.time() - t, "10"); ok(k.says == ["The website has not answered yet."] and k.title == "long", "%s: %s" % (r.name, k.says)); r.pair.until(lambda: k.flags & 4 == 0, 6); ok(len(k.says) == 1, r.name + ": once")
        r.open("dialogs"); r.name = "dialogs"; r.pair.calm(); k.says.clear(); r.taps("Ask"); r.pair.until(lambda: k.title == "answered", 4); ok(k.says == ["The page says: Really?", "The page says: Your name?"], "%s: %s" % (r.name, k.says))
        r.open("pops"); r.name = "a window by itself"; time.sleep(1.2); ok(k.title == "pops" and not r.pair.web.engine.opened, r.name + " does not open"); r.taps("Sign in"); ok(r.pair.until(lambda: k.title == "table", 5) is not None, "a window after his tap opens"); k.do(1); ok(r.pair.until(lambda: k.title == "pops", 5) is not None, "and Back leads out of it")
        r.open("script"); r.name = "a script without an end"; x0, y0, x1, y1 = r.find("Work")[0]; work = int(x0 + x1) // 2, int(y0 + y1) // 2; r.pair.calm(); k.tap(*work); time.sleep(.2); t = time.time(); k.swipe(rest=.3); k.do(3); r.first_rows = 0; ok(r.pair.until(lambda: k.loads and k.loads[-1][1] == 100 and k.has(0, k.h), 15) is not None, r.name + ": he gets out of it"); note("out of a script without an end, s", time.time() - t, "load again")
        r.pair.calm(); ok(k.says[-1:] == ["A script on this page did not end, so it was stopped."], "%s: %s" % (r.name, k.says)); k.tap(*work); time.sleep(.2); k.go(site.at + "table.html"); r.pair.until(lambda: k.title == "table", 15); ok(k.title == "table", r.name + ": he goes elsewhere: %s, %s" % (k.title, r.pair.notes)); r.pair.notes.clear()
        # signing in, and a Chrome that takes its time
        r.open("long"); k.jump(7000); r.rest(); state = r.pair.folder; fake = state + "/chrome.sh"; open(fake, "w").write('#!/bin/sh\necho "$@" > %s/asked\nwhile [ ! -e %s/quit ]; do sleep .1; done\n' % (state, state)); os.chmod(fake, 0o700); r.name = "signing in"
        p = subprocess.Popen([sys.executable, here + "/../web.py", "signin", site.at], env={**os.environ, "WEB_STATE": state, "WEB_CHROME": fake}, stdout=subprocess.PIPE, text=True); ok(r.pair.until(lambda: os.path.exists(state + "/asked"), 8) is not None, r.name + ": the window opens"); r.pair.until(lambda: k.sentence, 3)
        asked = open(state + "/asked").read(); ok("--user-data-dir=%s/profile " % state in asked and "headless" not in asked and "keychain" not in asked and asked.strip().endswith(site.at), "%s: %s" % (r.name, asked)); ok(k.sentence.startswith("You are signing in") and not r.pair.web.engine, "%s: Web waits: %r" % (r.name, k.sentence))
        q = subprocess.run([sys.executable, here + "/../web.py", "signin"], env={**os.environ, "WEB_STATE": state, "WEB_CHROME": fake}, stdout=subprocess.PIPE, text=True); ok(q.returncode == 1 and "already open" in q.stdout, r.name + ": only one window")
        open(state + "/quit", "w").close(); p.wait(5); t = time.time(); ok(r.pair.until(lambda: not k.sentence and k.title == "long" and k.has(k.place, k.h), 10) is not None and abs(k.place - 7000) < 60, "%s: and Web goes on at his place: %d" % (r.name, k.place)); note("Web is back after signing in, s", time.time() - t, "long"); ok(r.pair.notes == ["Chrome ends: he signs in."], "%s: %s" % (r.name, r.pair.notes)); r.pair.notes.clear()
        r.name = "Chrome starts slowly"; r.pair.halts(); slow = state + "/slow.sh"; open(slow, "w").write('#!/bin/sh\nsleep 3\nexec "%s" "$@"\n' % web.system.CHROME); os.chmod(slow, 0o700); real, web.system.CHROME = web.system.CHROME, slow; r.pair.web.stops(); r.pair.web.told = False; t = time.time(); r.pair.runs(); r.pair.until(lambda: k.sentence, 3); note("told that Chrome is starting, s", time.time() - t, "slowly")
        ok(k.sentence == "Chrome is starting on your computer ...", "%s: %r" % (r.name, k.sentence)); k.go(site.at + "table.html"); ok(r.pair.until(lambda: k.title == "table" and not k.sentence and k.has(0, k.h), 15) is not None, r.name + ": what he typed meanwhile opens: %r" % k.title); web.system.CHROME = real
        ok(not k.strange and not r.pair.notes, "fails: %d strange messages, %s" % (k.strange, r.pair.notes))
        kept = os.stat(r.pair.folder + "/place.json").st_mode & 0o777; ok(kept == 0o600, "his place is for his eyes only: %o" % kept)
    finally: r.pair.end()


def moves(site):
    """Something comes in, or goes, above him or below: what he has of the page goes along, and nothing is sent twice. Then his fingers: slow ones, up and down at once, a tap while it runs. 35, 39, 41, 42, 154."""
    r = Hands(site); k = r.k
    def comes(where, html, name, moved, whole=True):                                                       # (moved: but for the space between two paragraphs)
        r.name = name; r.pair.calm(); before, place, n, edition = k.view(), k.place, k.bytes, k.edition; r.js("void(%s.innerHTML = %s)" % (where, json.dumps(html))); r.pair.until(lambda: k.edition != edition, 3); r.pair.calm(); sent = k.bytes - n
        other = sum(a != b for a, b in zip(k.view(), before)); ok((k.edition > edition or not moved) and other <= (0 if whole else 400), "%s: he sees what he saw, but for %d rows" % (name, other)); ok(abs(k.place - place - moved) <= 29, "%s: %d rows further, not %d" % (name, k.place - place, moved)); r.first_rows = 0; r.right(); return sent
    try:
        r.open("comes"); k.jump(6000); r.rest(); all = k.bytes; box = "<div style='height:300px;background:#ddd'>Buy now</div>"
        for where, html, name, moved in (("a", box, "above him", 600), ("a", "", "gone above him", -600), ("b", box, "below him", 0), ("a", box * 2, "above him again", 1200), ("b", "", "gone below him", 0)):
            sent = comes(where, html, name, moved); note("sent when something comes in or goes, kB", sent / 1000, name); ok(sent < 2000, "%s: %d bytes" % (name, sent))
        sent = comes("a", box.replace("300", "461.4"), "above him, no whole number of rows", -277, False); note("sent when something comes in or goes, kB", sent / 1000, "no whole number of rows")      # Chrome then draws a few lines a row higher or lower than the others
        r.name = "a tap on what has moved"; edition, place = k.edition, k.place; r.js("void(a.innerHTML = '')"); r.pair.until(lambda: k.edition != edition, 3); k.say(22, edition, 500, place + 500, 0); r.pair.until(lambda: k.marks[1], 3); r.pair.calm(); at = k.marks[1] and k.marks[1][0]; ok(at and abs(at[2] - (k.place + 500)) < 90, "%s: %s at %d" % (r.name, at, k.place)); k.hold_off()
        r.name = "another page in the same document"; r.pair.calm(); edition, before = k.edition, k.view(); r.js("void(document.body.innerHTML = [...document.querySelectorAll('p')].reverse().map(p => '<p>' + p.textContent.split(' ').reverse().join(' ') + '</p>').join(''))"); r.pair.until(lambda: k.edition != edition, 3); r.pair.calm(); ok(k.edition > edition and k.view() != before, r.name); r.right()
        r.name = "the same page, made anew"; r.pair.calm(); edition, before, n = k.edition, k.view(), k.bytes; r.js("void(document.body.innerHTML = document.body.innerHTML)"); time.sleep(1); r.pair.calm(); ok(k.edition == edition and k.view() == before and k.bytes - n < 2000, "%s: %d bytes" % (r.name, k.bytes - n)); r.right()
        # his fingers
        r.open("long"); r.name = "a slow finger"; r.pair.calm(); n = len(k.met); t0 = k.place
        for i in range(120): k.goes(k.place + 24); time.sleep(.016)
        k.jump(k.place); ok(k.place == t0 + 2880 and not any(w for _, w in k.met[n:]), "%s: no white rows: %s" % (r.name, k.met[n:])); r.rest(); r.name = "up and down"; n = len(k.met)
        for way in (1, -1, 1, 1, -1, -1, 1, -1): k.swipe(way, rest=.05)
        k.jump(k.place); r.rest(); white = [w for _, w in k.met[n:] if w]; note("white rows, up and down at once, s", max(white, default=0), "8 swipes"); r.right()
        r.open("rows-of-links"); r.name = "a tap while it runs"; r.pair.calm(); x0, y0, x1, y1 = r.find("Link 40")[0]; k.jump(int(y0) - 700); r.pair.calm(); k.pressed.clear(); k.swipe(1, finger=60, hold=.05, speed=900); k.tap(int(x0 + x1) // 2, int(y0 + y1) // 2); ok(r.pair.until(lambda: k.title == "Link 40", 4) is not None, "%s: it hits what lay there: %r" % (r.name, k.title))
        ok(not k.strange and not r.pair.notes, "moves: %d strange messages, %s" % (k.strange, r.pair.notes))
    finally: r.pair.end()


def wire(site):
    """The line, sleep, a Chrome that stands still, a page that is far too long: 58, 60, 62, 68."""
    r = Hands(site); k = r.k
    try:
        r.open("counter"); k.jump(400); r.rest(); r.name = "he puts it down"; k.hides(); time.sleep(.3); n, looks = k.bytes, r.pair.web.page.looked; time.sleep(6); ok(k.bytes == n and r.pair.web.page.looked == looks, "%s: nothing goes to him, nothing is painted: %d bytes" % (r.name, k.bytes - n))
        k.opens(); t = r.pair.until(lambda: k.bytes > n, 3); note("awake again, until the first news, s", 9 if t is None else t, "counter"); r.pair.calm(1); r.first_rows = 0; r.right()
        r.open("long"); r.name = "cut in the middle"
        for i in range(6): k.jump(9000 + 5000 * i); time.sleep(.02 * i); k.cut(); time.sleep(.2); k.heals(); r.rest()
        r.pair.calm(); r.first_rows = 0; r.right()
        r.name = "Chrome stands still"; k.jump(3000); r.rest(); old = r.pair.web.page; pid = r.pair.web.engine.chrome.process.pid; os.kill(pid, signal.SIGSTOP); t = time.time(); k.jump(20000); r.pair.until(lambda: r.pair.notes, 20); ok(r.pair.notes and r.pair.notes[0].startswith("Chrome has gone"), "%s: %s" % (r.name, r.pair.notes)); r.pair.notes.clear()
        r.pair.until(lambda: r.pair.web.page not in (None, old) and r.pair.web.page.seen and k.edition == r.pair.web.page.paper.edition and k.has(k.place, k.h + k.place), 20); note("back after Chrome stood still, s", time.time() - t, "long"); ok(k.has(k.place, k.place + k.h) and abs(k.place - 20000) < 60, "%s: he is where he was: %d" % (r.name, k.place)); r.pair.notes.clear()
        r.name = "100 MB"; t = time.time(); k.go(site.at + "huge.html"); there = r.pair.until(lambda: k.title == "huge" and k.has(0, k.h), 60); note("a page of 100 MB: the first rows, s", 99 if there is None else there, "huge"); ok(there is not None, "%s: it shows something: %s %s" % (r.name, k.says, r.pair.notes))
        k.swipe(1, rest=.7); k.jump(k.place); there = r.pair.until(lambda: k.has(k.place, k.place + k.h), 60); note("a page of 100 MB: rows after a swipe, s", 99 if there is None else there, "huge"); t = time.time(); k.do(1); ok(r.pair.until(lambda: k.title == "long", 40) is not None, "%s: he gets out: %s %s" % (r.name, k.says, r.pair.notes)); note("out of a page of 100 MB, s", time.time() - t, "huge")
        ok(not r.pair.notes and not k.strange, "wire: %d strange messages" % k.strange)
    finally: r.pair.end()


def given(site):
    """What the Kindle's half has found: a tap that leads away before it is answered, round corners, the words of a page for "two fingers up"."""
    import chrome
    r = Hands(site); k = r.k; real = chrome.Tab.tap
    def leads_away(tab, x, y):
        """The next page is already on its way when Chrome should answer the tap."""
        for kind, at in (("touchStart", [{"x": x, "y": y}]), ("touchEnd", [])): tab.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": at})
        end = time.time() + 3
        while not tab.gone_on() and time.time() < end: tab.chrome.turn(.01)
        raise chrome.No("the page is becoming another one")
    try:
        r.name = "back after a tap that has no answer"; r.open("ball"); r.open("leads"); chrome.Tab.tap = leads_away; k.tap(*r.middle("Onwards")); ok(r.pair.until(lambda: k.title == "long", 6) is not None, r.name + ": the link leads on"); chrome.Tab.tap = real
        r.pair.calm(); k.do(1); r.pair.until(lambda: k.title != "long", 6); ok(k.title == "leads", "%s: %s, not leads" % (r.name, k.title))
        for dark in (0, 1):
            r.name = "round things" + " in the dark" * dark; k.shape(dark=dark); r.open("rounds"); r.pair.calm(); time.sleep(.3); ok(len(k.layers) == 3, "%s: %d things stand" % (r.name, len(k.layers)))
            for l in k.layers:
                w, h, n = l["w"], l["h"], -l["w"] % 8; bit = lambda x, y: (int.from_bytes(l["rows"][y], "big") >> n + w - 1 - x & 1) ^ dark; round_ = h / 2
                far = lambda x, y: ((max(round_ - x - .5, x + .5 - w + round_, 0)) ** 2 + (y + .5 - h / 2) ** 2) ** .5 - round_
                outside = [(x, y) for y in range(h) for x in range(w) if far(x, y) > 3]; edge = [(x, y) for y in range(h) for x in range(w) if -4 < far(x, y) < 1.5]; ink = sum(bit(*p) for p in outside); line = {(x * 12 // w, y * 6 // h) for x, y in edge if bit(x, y)}; whole = {(x * 12 // w, y * 6 // h) for x, y in edge}
                ok(len(outside) > 200 and not ink, "%s: nothing lies beside the round corners of the one at %d: %d dots" % (r.name, l["x"], ink)); ok(len(line) > .9 * len(whole), "%s: a line goes around the one at %d: %d of %d" % (r.name, l["x"], len(line), len(whole)))
                ok(sum(bit(x, y) for y in range(h // 4, h * 3 // 4) for x in range(h // 2, w - h // 2 + 1)) > 60 if w > h else sum(bit(x, y) for y in range(h // 4, h * 3 // 4) for x in range(w // 4, w * 3 // 4)) > 60, "%s: what is written in it stays" % r.name)
        k.shape(dark=0); r.name = "the words of the page"; k.go(site.at + "story.html"); r.pair.until(lambda: k.address.endswith("story.html") and k.flags & 8, 8); r.pair.calm(); k.reads = None; k.do(8); ok(r.pair.until(lambda: k.reads and not k.reads[0], 5) is not None, r.name + " come"); words = k.reads[1] if k.reads else ""; body = r.pair.web.page.tab.article()["body"]
        plain = lambda s: re.sub(r"\W+", " ", s); own = plain(re.sub(r"&\w+;", " ", re.sub(r"<[^>]+>", " ", body))).split(); has = set(plain(words).split()); ok(len(words) > 400 and sum(w in has for w in own) > .97 * len(own), "%s: those that a book of it has: %d letters, %d of %d words" % (r.name, len(words), sum(w in has for w in own), len(own)))
        r.js("document.body.innerHTML = '<p>' + 'A harbour at \u00e4 night. '.repeat(9000) + '</p>'"); r.pair.calm(); k.reads = None; k.do(8); r.pair.until(lambda: k.reads and not k.reads[0], 8); ok(k.reads and 90_000 < len(k.reads[1].encode()) <= 100_000 and k.reads[2] == 4 and k.reads[1].startswith("A harbour at \u00e4 night."), "%s: a long one comes in pieces, and not all of it: %s" % (r.name, k.reads and (len(k.reads[1]), k.reads[2])))
    finally: chrome.Tab.tap = real; r.pair.end()


PARTS = {"given": given, "words": words, "fields": fields, "larger": larger, "ways": ways, "alone": alone, "keeps": keeps, "fails": fails, "moves": moves, "wire": wire, "lists": lists, "poster": poster}
folder = tempfile.mkdtemp()
try:
    make(folder); hands.make(folder); site = Site(folder)
    for name, does in PARTS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]: does(site)
finally: shutil.rmtree(folder, ignore_errors=True)
ends()
