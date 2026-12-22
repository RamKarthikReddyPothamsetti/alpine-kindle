// render.js: what MuPDF does for Books. It runs as a program of its own (`mutool run render.js`), so a page that takes long, or a file that
// breaks MuPDF, never stops the app. MuPDF is AGPL-3.0, and so is this file; the app only talks to it through a pipe (PLAN.md, part 4).
//
// One command a line, fields split by tabs; readline() cuts a line at 255 bytes. Every command answers with ONE line, "ok ..." or "err why";
// whatever is longer goes into a file beside it. The app has set the folder: `book.pdf` there is a link to the file he reads.
//   open NAME W H EM     ok PAGES FLOWS TITLE AUTHOR   (W H EM: the page and the letters for a file that flows; style.css: how it looks)
//   box PAGE             ok W H                        its size in points; box.pgm: the page 240 dots wide, to find what is printed on it
//   draw PAGE S X Y W H  ok                            page.pgm: this part of the page, S dots a point
//   words PAGE           ok                            words.txt: "w LINE X0 Y0 X1 Y1 WORD", and "i X0 Y0 X1 Y1" for each picture. In points
var doc = null, kept = [], KEPT = 4, SMALL = 240;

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
    out.save("words.txt");
}
function style() { try { return readFile("style.css").asString(); } catch (e) { return ""; } }

var doing = {
    open: function (f) {
        kept = [];
        setUserCSS(style(), true);
        doc = Document.openDocument(f[1]);
        if (doc.needsPassword()) throw new Error("password");
        var flows = doc.isReflowable();
        if (flows) doc.layout(+f[2], +f[3], +f[4]);
        return [doc.countPages(), flows ? 1 : 0, clean(doc.getMetaData("info:Title")), clean(doc.getMetaData("info:Author"))];
    },
    box: function (f) {
        var p = page(+f[1]), s = SMALL / p.w;
        draw(p, s, 0, 0, SMALL, Math.max(1, Math.min(4 * SMALL, Math.round(p.h * s))), "box.pgm");
        return [p.w, p.h];
    },
    draw: function (f) { draw(page(+f[1]), +f[2], +f[3], +f[4], +f[5], +f[6], "page.pgm"); return []; },
    words: function (f) { words(page(+f[1])); return []; }
};
for (;;) {
    var line, answer;
    try { line = readline(); } catch (e) { break; } // the app has gone
    var f = String(line).split("\t");
    try { answer = ["ok"].concat(doing[f[0]](f)); } catch (e) { answer = ["err", clean(e)]; }
    gc(); // a page of dots looks tiny to the script's own housekeeping, and would stay
    print(answer.join("\t"));
}
