// render.js: what MuPDF does for Books. It runs as a program of its own (`mutool run render.js`), so a page that takes long, or a file that
// breaks MuPDF, never stops the app. MuPDF is AGPL-3.0, and so is this file; the app only talks to it through a pipe (PLAN.md, part 4).
//
// One command a line, fields split by tabs; readline() cuts a line at 255 bytes. Every command answers with ONE line, "ok ..." or "err why";
// whatever is longer goes into a file beside it. The app has set the folder: `book.pdf` there is a link to the file he reads.
//   open NAME W H EM EDGE  ok PAGES FLOWS TITLE AUTHOR (W H EM EDGE: the page, the letters and the white above for a file that flows; style.css: how it looks)
//   box PAGE             ok W H                        its size in points; box.pgm: the page 240 dots wide, to find what is printed on it
//   draw PAGE S X Y W H  ok                            page.pgm: this part of the page, S dots a point
//   words PAGE           ok                            words.txt: "w LINE X0 Y0 X1 Y1 WORD", "i X0 Y0 X1 Y1" for each picture, "l X0 Y0 X1 Y1 NUMBER" for each link. In points
//   sizes                ok                            sizes.txt: "W H" of every page
//   chapters             ok                            chapters.txt: "LEVEL PAGE TITLE"
//   find PAGE TEXT       ok NEXT LETTERS               looks for a sixth of a second from PAGE on. find.txt: "PAGE PLACE WORDS AROUND" for each hit. NEXT -1: that was the end. LETTERS 1: there were some
//   text FROM TO         ok NEXT                       text.txt: all the text of pages FROM to TO, TO not; reads for a sixth of a second, and says where it goes on
//   link PAGE NUMBER NOTE  ok go PAGE PLACE | ok note PAGE PLACE | ok out    NOTE 1: it looks like the sign of a footnote. link.txt: the note, or the address outside
var doc = null, edge = 0, kept = [], KEPT = 4, SMALL = 240;

function clean(s) { return String(s || "").replace(/\s+/g, " ").replace(/^ | $/g, "").substring(0, 190); }

// Reading a page is most of the work, so the last few stay as lists of what is to be drawn: box, draw and words use the same one.
function page(n) {
    for (var i = 0; i < kept.length; i++) if (kept[i].n === n) return kept[i];
    if (kept.length === KEPT) kept.shift();
    var p = doc.loadPage(n), b = p.getBounds();
    kept.push({ n: n, list: p.toDisplayList(), x: b[0], y: b[1], w: b[2] - b[0], h: b[3] - b[1] });
    return kept[kept.length - 1];
}
function draw(p, s, x, y, w, h, file) {
    var dots = new Pixmap(ColorSpace.DeviceGray, [x, y, x + w, y + h], false);
    dots.clear(255);
    var pen = new DrawDevice([1, 0, 0, 1, 0, 0], dots);
    p.list.run(pen, [s, 0, 0, s, -p.x * s, -p.y * s]);
    pen.close();
    dots.saveAsPNM(file);
}
function words(p) {
    var out = new Buffer(), line = -1, word = "", even, x0, y0, x1, y1, top, foot;
    function put() {
        if (word) out.writeLine("w\t" + line + "\t" + x0.toFixed(1) + "\t" + y0.toFixed(1) + "\t" + x1.toFixed(1) + "\t" + y1.toFixed(1) + "\t" + word);
        word = "";
    }
    p.list.toStructuredText("preserve-images").walk({
        beginLine: function (b, upright, way) { put(); line++; even = !upright && way[0] > 0.99; top = b[1] - p.y; foot = b[3] - p.y; },
        onChar: function (c, origin, font, size, q) { // thousands of times a page: the usual line, which runs to the right, does as little as it can
            if (c <= " " || c === "\u00a0") { if (word) put(); return; }
            if (even) {
                if (!word) x0 = q[0] - p.x, y0 = top, y1 = foot;
                x1 = q[2] - p.x;
            } else {
                var a = Math.min(q[0], q[2], q[4], q[6]) - p.x, b = Math.min(q[1], q[3], q[5], q[7]) - p.y, c1 = Math.max(q[0], q[2], q[4], q[6]) - p.x, d = Math.max(q[1], q[3], q[5], q[7]) - p.y;
                if (!word) x0 = a, y0 = b, x1 = c1, y1 = d;
                else x0 = Math.min(x0, a), y0 = Math.min(y0, b), x1 = Math.max(x1, c1), y1 = Math.max(y1, d);
            }
            word += c;
        },
        endLine: put,
        onImageBlock: function (b) { out.writeLine(["i", (b[0] - p.x).toFixed(1), (b[1] - p.y).toFixed(1), (b[2] - p.x).toFixed(1), (b[3] - p.y).toFixed(1)].join("\t")); }
    });
    doc.loadPage(p.n).getLinks().forEach(function (l, i) { var b = l.getBounds(); out.writeLine(["l", (b[0] - p.x).toFixed(1), (b[1] - p.y).toFixed(1), (b[2] - p.x).toFixed(1), (b[3] - p.y).toFixed(1), i].join("\t")); });
    out.save("words.txt");
}
function save(lines, file) { var b = new Buffer(); lines.forEach(function (l) { b.writeLine(l); }); b.save(file); }
function flat(s) { return s.replace(/[\u00ad\u2010-]\n/g, "").replace(/\s+/g, " "); } // a word that a line end cuts in two is one
function chapters(list, level, out) {
    (list || []).forEach(function (c) {
        var at = -1;
        try { at = doc.resolveLink(c.uri); } catch (e) { } // one that leads nowhere is left out
        if (at >= 0 && out.length < 1000) out.push([level, at, clean(c.title)].join("\t"));
        chapters(c.down, level + 1, out);
    });
}
function find(from, what, out) {
    var began = Date.now(), pages = doc.countPages(), letters = 0;
    what = flat(what).toLowerCase();
    if (!what) return [-1, 1];
    for (var n = from; n < pages && Date.now() - began < 160; n++) {
        var text = flat(doc.loadPage(n).toStructuredText().asText()), low = text.toLowerCase();
        letters |= text.length > 1;
        for (var at = low.indexOf(what); at >= 0; at = low.indexOf(what, at + what.length)) {
            var a = text.lastIndexOf(" ", at) + 1, b = text.indexOf(" ", at + what.length - 1);
            if (b < 0) b = text.length;
            out.push([n, (at / text.length).toFixed(5), text.substring(a, b).substring(0, 200), text.substring(text.indexOf(" ", Math.max(0, a - 24)) + 1, b + 80)].join("\t"));
        }
    }
    return [n < pages ? n : -1, letters];
}
// The paragraph a link leads to. In a file that flows MuPDF counts from below the white above, to the foot of the line.
function paragraph(page, x, y) {
    var out = "", block = 0, taken = 0, on = false;
    doc.loadPage(page).toStructuredText().walk({
        beginTextBlock: function () { block++; },
        beginLine: function (b) { on = taken ? taken === block : (edge ? b[3] : (b[1] + b[3]) / 2) > y && b[2] > x + 1; if (on) taken = block, out += out ? "\n" : ""; },
        onChar: function (c) { if (on && out.length < 1500) out += c; }
    });
    return flat(out);
}
function style() { try { return readFile("style.css").asString(); } catch (e) { return ""; } }

var doing = {
    open: function (f) {
        kept = [];
        setUserCSS(style(), true);
        doc = Document.openDocument(f[1]);
        if (doc.needsPassword()) throw new Error("password");
        var flows = doc.isReflowable();
        edge = flows ? +f[5] : 0;
        if (flows) doc.layout(+f[2], +f[3], +f[4]);
        return [doc.countPages(), flows ? 1 : 0, clean(doc.getMetaData("info:Title")), clean(doc.getMetaData("info:Author"))];
    },
    box: function (f) {
        var p = page(+f[1]), s = SMALL / p.w;
        draw(p, s, 0, 0, SMALL, Math.max(1, Math.min(4 * SMALL, Math.round(p.h * s))), "box.pgm");
        return [p.w, p.h];
    },
    draw: function (f) { draw(page(+f[1]), +f[2], +f[3], +f[4], +f[5], +f[6], "page.pgm"); return []; },
    words: function (f) { words(page(+f[1])); return []; },
    sizes: function () {
        var out = [];
        for (var i = 0, n = doc.countPages(); i < n; i++) { var b = doc.loadPage(i).getBounds(); out.push((b[2] - b[0]) + " " + (b[3] - b[1])); }
        save(out, "sizes.txt");
        return [];
    },
    chapters: function () { var out = []; chapters(doc.loadOutline(), 0, out); save(out, "chapters.txt"); return []; },
    find: function (f) { var out = [], r = find(+f[1], f[2], out); save(out, "find.txt"); return r; },
    text: function (f) {
        var out = new Buffer(), began = Date.now(), n = +f[1];
        do {
            out.writeLine("[Page " + (n + 1) + "]");
            try { out.write(doc.loadPage(n).toStructuredText().asText().replace(/[\u00ad\u2010-]\n/g, "")); } catch (e) { out.writeLine("(This page can't be read.)"); }
            out.writeLine("");
        } while (++n < +f[2] && Date.now() - began < 160);
        out.save("text.txt");
        return [n];
    },
    link: function (f) {
        var l = doc.loadPage(+f[1]).getLinks()[+f[2]], uri = l.getURI();
        if (l.isExternal()) { save([clean(uri)], "link.txt"); return ["out"]; }
        var to = doc.resolveLinkDestination(uri), n = doc.resolveLink(uri), b = doc.loadPage(n).getBounds(), y = (to.y > 0 ? to.y : 0) + edge, note = +f[3] ? paragraph(n, to.x > 0 ? to.x : 0, y) : "";
        save([note], "link.txt");
        return [note ? "note" : "go", n, Math.min(0.999, Math.max(0, (y - b[1]) / (b[3] - b[1])))];
    }
};
for (;;) {
    var line, answer;
    try { line = readline(); } catch (e) { break; } // the app has gone
    var f = String(line).split("\t");
    try { answer = ["ok"].concat(doing[f[0]](f)); } catch (e) { answer = ["err", clean(e)]; }
    gc(); // a page of dots looks tiny to the script's own housekeeping, and would stay
    print(answer.join("\t"));
}
