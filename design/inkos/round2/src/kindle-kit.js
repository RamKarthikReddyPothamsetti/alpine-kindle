// What the Kindle needs to draw by itself: node kindle-kit.js DIR -> DIR/pen_font.h (the handwriting)
const P = require('./pen.js'), fs = require('fs'), dir = process.argv[2] || P.work;
const all = [], at = []; for (const c of Object.keys(P.F).sort((a, b) => a.codePointAt() - b.codePointAt())) { const g = P.F[c]; if (!g) continue; at.push([c.codePointAt(), all.length]); all.push(Math.round(g[0] * 10), g.length - 1); for (const z of g.slice(1)) { const a = z.split(' ').map(v => Math.round(v * 10)); all.push(a.length / 2, ...a); } }
const rows = (a, n) => { const o = []; for (let i = 0; i < a.length; i += n) o.push('    ' + a.slice(i, i + n).join(', ')); return o.join(',\n'); };
fs.writeFileSync(dir + '/pen_font.h', `/* Made by design/inkos/round2/src/kindle-kit.js out of pen.js: do not edit. Tenths; per letter: its room, how many strokes, per stroke how many places and x, y. */\n#define PEN_GLYPHS ${at.length}\nstatic const short pen_strokes[] = {\n${rows(all, 24)}};\nstatic const struct { int c, at; } pen_at[PEN_GLYPHS] = {\n${rows(at.map(([c, i]) => `{${c}, ${i}}`), 12)}};\n`);
// DIR/hand_pics.h: the people on the title lines and the icons, as pictures with a mask (black, white, untouched). y 0 of a person is the line it stands on.
const I = require('./insides.js'), { THING, ICON, FLOOR, man } = I, { W, H, disc, pen, lines, shape } = P, pics = [];
const take = (name, seed, f, x = 536, y = 724) => { P.clear(); P.put(new Uint8Array(W * H).fill(2)); P.reseed(seed); f(x, y); const g = P.grid; let a = W, b = H, c = 0, d = 0; for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) if (g[j * W + i] !== 2) { a = Math.min(a, i); c = Math.max(c, i); b = Math.min(b, j); d = Math.max(d, j); }
  a -= (a - x) & 7; const w = (c - a + 8) >> 3, h = d - b + 1, ink = [], mask = []; for (let j = b; j <= d; j++) for (let i = 0; i < w; i++) { let p = 0, m = 0; for (let k = 0; k < 8; k++) { const v = a + i * 8 + k < W ? g[j * W + a + i * 8 + k] : 2; if (v === 1) p |= 128 >> k; if (v !== 2) m |= 128 >> k; } ink.push(p); mask.push(m); } pics.push({ name, x: a - x, y: b - y, w, h, bits: [...ink, ...mask] }); };
const stand = (x, f, o, k, d) => man(x, f - FLOOR(34), 34, o, { kind: k, eyes: 2, d });
// One figure: the still picture and its moving pictures share one box; the same seed in each, so only what moves changes.
const whoMoves = [];
const takeWho = (name, seed, draw, frames) => {
  const ax = 536, ay = 724, render = o => { P.clear(); P.put(new Uint8Array(W * H).fill(2)); P.reseed(seed); draw(ax, ay, o); return Uint8Array.from(P.grid); };
  const imgs = [render(undefined), ...frames.map(o => render(o))];
  let a = W, b = H, c = 0, d = 0;
  for (const g of imgs) for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) if (g[j * W + i] !== 2) { a = Math.min(a, i); c = Math.max(c, i); b = Math.min(b, j); d = Math.max(d, j); }
  a -= (a - ax) & 7; const w = (c - a + 8) >> 3, h = d - b + 1;
  const pack = g => { const ink = [], mask = []; for (let j = b; j <= d; j++) for (let i = 0; i < w; i++) { let p = 0, m = 0; for (let k = 0; k < 8; k++) { const X = a + i * 8 + k, v = X < W ? g[j * W + X] : 2; if (v === 1) p |= 128 >> k; if (v !== 2) m |= 128 >> k; } ink.push(p); mask.push(m); } return [...ink, ...mask]; };
  const names = imgs.map((g, i) => { const nm = i ? `${name}_${i}` : name; pics.push({ name: nm, x: a - ax, y: b - ay, w, h, bits: pack(g) }); return nm; });
  whoMoves.push({ still: name, frames: names.slice(1), w: w * 8, h });
};
const M = (n, seed, draw, frames) => takeWho(n, seed, draw, frames);
M('who_Books', 1101, I.reader, [1, 2, 3, 4, 5, 6, 7].map(i => ({ page: i, arm: [-.02, -.04, -.07, -.09, -.06, -.03, 0][i - 1] })));
M('who_Notes', 1102, I.blot, [{ scribble: 1, arm: .12, tipx: -2, tipy: 2 }, { scribble: 2, arm: .22, tipx: -4, tipy: 6 }, { scribble: 3, arm: .28, tipx: -3, tipy: 10 }, { scribble: 4, arm: .2, tipx: 0, tipy: 6 }, { scribble: 5, arm: .05, tipx: 0, tipy: 0 }, { scribble: 6, arm: -.08, tipx: -2, tipy: -4 }, { scribble: 7, arm: .04, tipx: -1, tipy: 2 }]);
M('who_Files', 1103, I.porter, [{ lift: 2, tilt: -.04, ar: .1, al: .08, lean: -.14 }, { lift: 5, tilt: -.1, ar: .22, al: .18, lean: -.16 }, { lift: 9, tilt: -.16, ar: .34, al: .28, lean: -.18 }, { lift: 12, tilt: .12, ar: .42, al: .34, lean: -.14 }, { lift: 6, tilt: .32, ar: .14, al: .1, lean: -.05 }, { lift: 9, tilt: -.06, ar: .3, al: .24, lean: -.16 }, { lift: 3, tilt: -.02, ar: .12, al: .1, lean: -.14 }]);
M('who_Settings', 1104, (x, f, o) => I.gears(x, f, 1, o), [1, 2, 3, 4, 5, 6, 7].map(i => ({ turn: i * .12 })));
M('who_AI', 1105, I.sonnet, [{ hop: 0, wave: .6, blink: 0 }, { hop: 4, wave: 1, blink: 0 }, { hop: 8, wave: .2, blink: 0 }, { hop: 10, wave: -.8, blink: 1 }, { hop: 6, wave: -1, blink: 0 }, { hop: 2, wave: -.5, blink: 1 }, { hop: 0, wave: .3, blink: 0 }]);
M('who_Web', 1106, I.globe, [.35, .75, 1.15, 1.55, 1.95, 2.35, 2.75].map((spin, i) => ({ spin, push: [-.1, .2, .6, .9, .7, .4, .1][i] })));
M('who_WiFi', 1107, I.wifiWho, [{ wave: -.32, arcs: [], arm: -.05 }, { wave: .32, arcs: [14], arm: .05 }, { wave: -.28, arcs: [14, 26], arm: 0 }, { wave: .28, arcs: [26], arm: .08 }, { wave: -.2, arcs: [14], arm: -.04 }, { wave: .22, arcs: [14, 26], arm: .04 }, { wave: .12, arcs: [14, 26], arm: 0 }]);
M('who_Video', 1108, I.videoWho, [{ ll: [1.9, .7], lr: [1.3, .1], al: [.8, 1.2], ar: [1.25, 1.58] }, { ll: [2.2, .8], lr: [1.3, .1], al: [.55, 1.0], ar: [1.45, 1.75] }, { ll: [1.45, .5], lr: [2.0, .7], al: [1.0, 1.35], ar: [1.15, 1.45] }, { ll: [2.1, .7], lr: [1.9, .6], al: [.9, 1.25], ar: [1.3, 1.62] }, { ll: [1.45, .5], lr: [2.2, .8], al: [.6, 1.05], ar: [1.4, 1.7] }, { ll: [1.8, .6], lr: [1.2, .1], al: [1.0, 1.35], ar: [1.15, 1.45] }, { ll: [1.45, .5], lr: [1.35, .15], al: [.8, 1.2], ar: [1.3, 1.6] }]);
M('who_Battery', 1109, I.batteryWho, [{ pump: 0, charge: .35, pose: { ar: [1.2, 1.5], al: [.9, 1.2] } }, { pump: 2, charge: .5, pose: { ar: [1.8, 2.1], al: [1.4, 1.8] } }, { pump: 4, charge: .65, pose: { ar: [2.1, 2.4], al: [1.7, 2.1] } }, { pump: 1, charge: .78, pose: { ar: [1.5, 1.8], al: [1.2, 1.5] } }, { pump: 3, charge: .9, pose: { ar: [2.0, 2.3], al: [1.6, 2.0] } }, { pump: 0, charge: 1, pose: { ar: [1.3, 1.6], al: [1.0, 1.3] } }, { pump: 1, charge: .85, pose: { ar: [1.6, 1.9], al: [1.3, 1.6] } }]);
M('who_Kindle', 1110, (x, f, o) => { P.zoom(1.5, x, f - 59); THING.kindle(0, 0, o); P.zoom(); }, [-1, -.7, -.3, .1, .5, .8, 1].map(turn => ({ turn })));
for (const n of Object.keys(THING)) take('thing_' + n, 1200 + n.length * 7, (x, y) => THING[n](x, y));
for (const n of Object.keys(ICON)) take('icon_' + n.replace(' ', ''), 1300 + n.length * 7, (x, y) => { P.zoom(.62, x, y); ICON[n](0, 0); P.zoom(); });
for (const n of ['ToMac']) take('big_' + n, 1400, (x, y) => ICON['To Mac'](x, y));
const all8 = [], bitsAt = {}, list = pics.map(p => { const i = all8.length; bitsAt[p.name] = i; all8.push(...p.bits); return `static const hand_pic ${p.name} PEN_U = {${p.x}, ${p.y}, ${p.w}, ${p.h}, hand_bits + ${i}};`; });
const movesC = whoMoves.map(m => `static const unsigned char *const ${m.still}_moves[] = {${m.frames.map(n => 'hand_bits + ' + bitsAt[n]).join(', ')}};`).join('\n');
const movesT = `static const struct { const hand_pic *still; const unsigned char *const *moves; int n; } hand_who_moves[] = {\n${whoMoves.map(m => `    {&${m.still}, ${m.still}_moves, ${m.frames.length}}`).join(',\n')}\n};`;
fs.writeFileSync(dir + '/hand_pics.h', `/* Made by design/inkos/round2/src/kindle-kit.js: do not edit. Left and top from the place it is put at, bytes a row, rows; first the ink, then the mask (what it covers). */\ntypedef struct { short x, y, w, h; const unsigned char *bits; } hand_pic;\nstatic const unsigned char hand_bits[] = {\n${rows(all8, 40)}};\n${list.join('\n')}\n${movesC}\n${movesT}\n`);
for (const m of whoMoves) console.log(`${m.still} ${m.w}x${m.h} + ${m.frames.length} moves, ${(m.frames.length + 1) * (m.w >> 3) * m.h * 2} bytes`);
console.log(`${pics.length} pictures, ${all8.length} bytes (table)`);
