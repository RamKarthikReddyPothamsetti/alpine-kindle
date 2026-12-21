// The insides of the apps, draft 1. His choice A: titles, buttons, icons and lists drawn by hand; what he reads and types in normal letters.
const P = require('./kit.js'), { W, H, pen, lines, shape, rect, oval, fill, hatch, write, width, man, disc, FLOOR, cp, path } = P, FONTS = path.join(__dirname, '../../../../third_party/inkwell-1.2.0/fonts/');
const FACE = { text: 'Inter-Regular', bold: 'Inter-SemiBold', serif: 'Cormorant-Bold', mono: 'JetBrainsMono-Regular' }; let todo = [], squares = null;
const type = (t, x, y, size = 30, o = {}) => todo.push([FONTS + FACE[o.face || 'text'] + '.ttf', size, x, y, o.align || 'l', t].join('|') + (o.white ? '\u0001' : ''));
function setType() { for (const white of [0, 1]) { const l = todo.filter(t => t.endsWith('\u0001') === !!white).map(t => t.replace('\u0001', '')); if (!l.length) continue; const m = cp.execFileSync(path.join(__dirname, '../../work/type'), { input: l.join('\n') + '\n', maxBuffer: 1e7 }); const G = P.grid; if (!white && squares) for (let i = 0; i < m.length; i++) if (m[i]) for (let b = -7; b <= 7; b++) for (let a = -7; a <= 7; a++) { const k = i + b * W + a; if (squares[k] === 1) { G[k] = 0; squares[k] = 2; } } // the squares keep away from what he reads
  for (let i = 0; i < m.length; i++) if (m[i]) G[i] = 1 - white; } todo = []; }
const START = (seed, o = {}) => { P.clear(); if (o.grid !== 0) P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); squares = o.grid === 0 ? null : Uint8Array.from(P.grid); P.reseed(seed); P.bar(); if (o.grid !== 0) write('9:41', W / 2, 29, 1.5, { align: 'center' }); };
// A white place on the squared paper, for what he reads.
const white = (x, y, w, h) => { for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) P.set(i, j, 0); };
// The head of every app: back, the name, and the person of that room on the line.
const LINE = 214;
function head(name, scene, k = 4.2) { pen([[96, 112], [58, 146], [58, 146], [98, 178]], { w: 7 }); pen([[60, 146], [134, 143]], { w: 7 }); write(name, 172, 172, k); lines([[0, LINE + 2], [400, LINE], [W, LINE + 2]], { w: 5.5 }); if (scene) scene(LINE - 2); }
const button = (t, x, y, w, h = 72, o = {}) => { shape([[x, y + 3], [x + w, y], [x + w - 2, y + h], [x + 3, y + h - 2]], { w: 5, f: o.f ? 1 : 0 }); write(t, x + w / 2 + (o.dx || 0), y + h / 2 + 14, o.k || 2.1, { align: 'center', v: o.f ? 0 : 1 }); };
// On or off: the same switch everywhere (Wi-Fi, Dark mode, Scroll in a book).
const toggle = (x, y, on, name, k = 2.5) => { shape([[x, y - 25], [x + 96, y - 27], [x + 97, y + 25], [x + 1, y + 27]], { w: 5, f: on ? 1 : 0 }); if (on) disc(x + 70, y, 17, 0); else disc(x + 27, y, 16); write(name, x + 118, y + 16, k); };
const rule = (y, x = 56, x2 = W - 56) => pen([[x, y], [(x + x2) / 2, y + 2], [x2, y - 1]], { w: 2.6 });
// People
const reader = (x, f, o = {}) => { const page = o.page || 0, arm = o.arm || 0;
  shape([[x - 44, f - 118], [x - 22, f - 124], [x - 10, f - 52], [x + 46, f - 52], [x + 50, f - 14], [x - 34, f - 12]], { sharp: 1, w: 5, h: { gap: 10 } });
  lines([[x - 26, f - 12], [x - 28, f - 1]], { w: 5 });
  lines([[x + 42, f - 12], [x + 44, f - 1]], { w: 5 });
  man(x, f - 54, 34, { lean: -.22, ll: [1.4, .25], lr: [1.5, .1], al: [.5, 1.9], ar: [.7 + arm, 2 + arm * .8], tilt: -.25 }, { kind: 'hatch', eyes: 0 });
  shape([[x + 18, f - 92], [x + 42, f - 100], [x + 48, f - 76], [x + 24, f - 68]], { w: 3.6 });
  if (page) { const th = page * Math.PI / 8, hx = x + 26, dx = 26 * Math.cos(th), lift = 8 * Math.sin(th);
    shape([[hx, f - 96], [hx + dx, f - 96 - lift + 4], [hx + dx, f - 72 - lift], [hx, f - 72]], { w: 3.2 }); } };
const blot = (x, f, o = {}) => { const arm = o.arm || 0, s = o.scribble || 0;
  const m = man(x, f - 4, 40, { lean: .16, ll: [1.5, .3], lr: [1.35, .05], al: [.6, 1.5], ar: [.9 + arm, 1.7 + arm * .7], tilt: .12 }, { foot: 0 });
  const tx = m.rh[0] + 18 + (o.tipx || 0), ty = m.rh[1] - 34 + (o.tipy || 0);
  lines([[m.rh[0] - 3, m.rh[1] + 6], [tx, ty]], { w: 4.5 });
  if (s) { const pts = []; for (let i = 0; i < 7; i++) { const a = i * 1.7 + s * .8; pts.push([x + 35 + i * 3.1 + Math.sin(a) * 1.4, f - 73 + Math.cos(a * 1.2) * 6 + (i % 2) * 4]); } pen(pts, { w: 3, wob: .4 }); }
  return m; };
const gears = (x, f, k = 1, o = {}) => { const turn = o.turn || 0, g = (cx, cy, r, n, t) => { const p = []; for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI + t, s = Math.PI / n; for (const [d, q] of [[-s * .62, .76], [-s * .4, 1], [s * .4, 1], [s * .62, .76]]) p.push([cx + r * q * Math.cos(a + d), cy + r * q * Math.sin(a + d)]); } shape(p, { w: 4.5 }); oval(cx, cy, r * .27, r * .27, { w: 4 }); }; g(x, f - 56, 54, 10, .1 + turn); g(x + 74, f - 92, 30, 8, .3 - turn * 1.25); man(x - 74, f - FLOOR(35), 35, { ar: [1.5, 1.8], al: [1.1, 1.5], lean: .1 }, { kind: 'bow', eyes: 2 }); };
const globe = (x, f, o = {}) => { const r = 54, y = f - 72, spin = o.spin || 0, push = o.push || 0;
  oval(x, y, r, r, { w: 5 });
  for (const k of (spin ? [.92 * Math.sin(spin), .92 * Math.sin(spin + 1.1), .92 * Math.sin(spin + 2.2)] : [-.7, 0, .7])) pen([[x, y - r], [x + r * k, y], [x, y + r]], { w: 2.4 });
  for (const b of [-.5, 0, .5]) pen([[x - r * Math.sqrt(1 - b * b), y + b * r], [x, y + b * r + 6], [x + r * Math.sqrt(1 - b * b), y + b * r]], { w: 2.4 });
  lines([[x, f - 18], [x, f - 4]], { w: 6 }); lines([[x - 36, f - 3], [x + 38, f - 3]], { w: 7 });
  man(x - 96, f - FLOOR(34), 34, { lean: .1 + push * .12, ar: [1.6 + push * .35, 1.8 + push * .3] }, { kind: 'plain' }); };

// --- Books
function books() {
  START(11); head('Books', f => reader(944, f));
  const L = [['Alice in Wonderland', 'EPUB', 42], ['The Design of Everyday Things', 'EPUB', 81], ['Operating Systems: Three Easy Pieces', 'PDF', 17], ['Attention Is All You Need', 'PDF', 100], ['Calvin and Hobbes', 'CBZ', 5], ['Claude Code: best practices', 'saved page', 0]];
  L.forEach(([t, kind, pc], i) => { const y = 250 + i * 176; P.reseed(40 + i * 20); const b = 18 + i % 3 * 8; // a book that stands, thicker or thinner
    shape([[64, y + 22], [64 + 70, y + 18], [64 + 72, y + 128], [64 + 2, y + 132]], { w: 5 }); shape([[64, y + 22], [64 + b * .6, y + 21], [64 + b * .6 + 1, y + 131], [66, y + 132]], { w: 3.6, f: i % 2 ? 1 : 0 }); if (i % 3 === 0) lines([[92, y + 48], [118, y + 47]], { w: 4 }); if (i % 3 === 1) hatch([[84, y + 40], [124, y + 38], [124, y + 70], [84, y + 72]], { gap: 8 }); if (i % 3 === 2) oval(106, y + 60, 12, 12, { w: 3.4 });
    type(t, 176, y + 66, 37, { face: 'bold' }); type(kind, 176, y + 116, 27); if (pc) { const x0 = 690, x1 = 1004; lines([[x0, y + 108], [x1, y + 107]], { w: 2.6 }); lines([[x0, y + 108], [x0 + (x1 - x0) * pc / 100, y + 107.5]], { w: 9 }); if (pc < 100) disc(x0 + (x1 - x0) * pc / 100, y + 107, 10); } else write('new', 1004, y + 116, 2, { align: 'right' });
    if (i < L.length - 1) rule(y + 164); });
  setType(); P.png(P.dir + 'app-books.png');
}
// --- the keyboard: "a bit too wacky" (21 Dec 2026) -> nothing drawn by hand: straight even keys, normal letters
const box = (x, y, w, h, r, f) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const a = Math.max(r - i - .5, i + .5 - (w - r), 0), b = Math.max(r - j - .5, j + .5 - (h - r), 0), d = Math.min(i + .5, j + .5, w - i - .5, h - j - .5, a || b ? r - Math.hypot(a, b) : 1e3); if (d > 0) P.set(x + i, y + j, f || d < 2.2 ? 1 : 0); } };
const KEYS_H = 96, EXTRA_H = 74;
function keys(top, extra) {
  white(0, top, W, H - top); for (let x = 0; x < W; x++) for (let k = 0; k < 3; k++) P.set(x, top + k, 1); const unit = 104, left = 16, gap = 4; let y = top + 14;
  const key = (t, x, w, o = {}) => { const h = o.h || KEYS_H; box(x + gap, y + gap, w - 2 * gap, h - 2 * gap, 11, o.f); const d = t ? '←↓↑→'.indexOf(t) : -1, cx = x + w / 2, cy = y + h / 2; if (t && d < 0) type(t, cx, cy + (o.s || 40) * .34, o.s || 40, { align: 'c', white: o.f, face: o.s ? 'bold' : 'text' }); if (d >= 0) { const [a, b] = [[-1, 0], [0, 1], [0, -1], [1, 0]][d]; for (let i = -13; i <= 13; i++) for (let k = -1; k <= 1; k++) P.set(cx + a * i + b * k | 0, cy + b * i + a * k | 0, 1); for (let i = 0; i <= 9; i++) for (const m of [-1, 1]) for (let k = 0; k < 3; k++) P.set(cx + a * (13 - i - k) + b * m * i | 0, cy + b * (13 - i - k) + a * m * i | 0, 1); } };
  if (extra) { const w = 1040 / extra.length; extra.forEach((t, i) => key(t, Math.round(left + i * w), Math.round(w), { s: 25, h: EXTRA_H })); y += EXTRA_H; }
  ['1234567890', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm'].forEach((r, j) => { const x0 = left + (10 - r.length) * unit / 2; if (j === 3) { key('shift', left, unit * 1.5, { s: 27 }); key('del', left + unit * 8.5, unit * 1.5, { s: 27 }); } [...r].forEach((c, i) => key(c, x0 + i * unit, unit)); y += KEYS_H; });
  key('?123', left, unit * 1.8, { s: 27 }); key('', Math.round(left + unit * 1.8), Math.round(unit * 5.4)); for (let x = 0; x < 120; x++) for (let k = 0; k < 4; k++) P.set(464 + x, y + 54 + k, 1); key('return', Math.round(left + unit * 7.2), Math.round(unit * 2.8), { s: 29, f: 1 });
}
// --- one note, open
function note() {
  START(21); head('Note', f => blot(700, f)); button('Delete', 830, 112, 190);
  const T = 950; white(0, LINE + 6, W, T - LINE - 6); for (let y = 330; y < T - 20; y += 66) for (let x = 56; x < W - 56; x += 6) P.set(x, y, 1);
  type('Kindle ideas', 60, 314, 42, { face: 'bold' }); ['Pages should open in one tap, not in three.', 'Ask the Mac for the big pictures, draw the small', 'ones here. Nothing moves while I read.', '', 'For the house: somebody who waters the plants?'].forEach((t, i) => type(t, 60, 382 + i * 66, 34)); lines([[862, 618], [862, 656]], { w: 5, wob: .3 });
  P.reseed(480); keys(T); setType(); P.png(P.dir + 'app-note.png');
}
// --- Web: the buttons on top, as slim as today (64 dots), the address in the middle, then nothing but the page
function web() {
  START(31, { grid: 0 }); const B = 64; white(0, 0, W, H); P.zoom(.62, 56, 33); ICON.Back(0, 0); P.zoom(.62, 136, 33); ICON.Forward(0, 0); P.zoom(); P.reseed(62); shape([[190, 9], [716, 7], [720, 54], [188, 56]], { w: 4 }); type('eink-field-guide.org', 212, 42, 27);
  ['Save', 'Zoom', 'Clean', 'To Mac'].forEach((n, i) => { P.reseed(70 + i * 12); P.zoom(.6, 778 + i * 82, 33); ICON[n](0, 0); }); P.zoom(); P.reseed(66); lines([[0, B], [W, B + 1]], { w: 4.5 });
  type('A field guide to e-ink', 60, 182, 62, { face: 'serif' }); type('12 December 2026  ·  8 min read', 60, 234, 26); for (let x = 60; x < W - 60; x++) for (let k = 0; k < 2; k++) P.set(x, 264 + k, 1);
  ['Electronic paper does not glow. It is made of tiny', 'capsules, and in each of them black and white grains', 'change places when a voltage asks them to. Once they', 'have moved they stay, without any power at all.', '', 'That is why a page can rest for weeks on one charge,', 'and why every change costs a moment. A slow change', 'brings out sixteen shades of grey; a quick one knows', 'only black and white, and leaves a faint trace of what', 'was there before.', '', 'Good software for such a screen draws little, draws it', 'once, and keeps still while somebody is reading.', '', 'A slow change is also the clean one: it lifts every', 'grain off its old place and puts all of them down', 'anew. That is the short black flash you know from', 'book readers. Do it too often and it tires the eye;', 'never do it, and old pages shine through the new.', '', 'Cold makes the grains lazy. Below ten degrees a'].forEach((l, i) => type(l, 60, 334 + i * 54, 36));
  setType(); P.png(P.dir + 'app-web.png');
}
const ICON = {
  Back(x, y) { pen([[x - 4, y - 30], [x - 34, y], [x - 34, y], [x - 2, y + 30]], { w: 6.5 }); pen([[x - 32, y], [x + 36, y - 2]], { w: 6.5 }); },
  Forward(x, y) { pen([[x + 4, y - 30], [x + 34, y], [x + 34, y], [x + 2, y + 30]], { w: 6.5 }); pen([[x + 32, y], [x - 36, y - 2]], { w: 6.5 }); },
  Address(x, y) { oval(x, y, 33, 33, { w: 5 }); pen([[x, y - 33], [x - 14, y], [x, y + 33]], { w: 3 }); pen([[x, y - 33], [x + 14, y], [x, y + 33]], { w: 3 }); lines([[x - 32, y + 1], [x + 32, y]], { w: 3 }); },
  Save(x, y) { pen([[x, y + 26], [x - 24, y + 16], [x - 42, y + 24], [x - 42, y + 24], [x - 42, y - 22], [x - 42, y - 22], [x - 24, y - 30], [x, y - 18], [x, y - 18], [x + 24, y - 30], [x + 42, y - 22], [x + 42, y - 22], [x + 42, y + 24], [x + 42, y + 24], [x + 24, y + 16], [x, y + 26]], { w: 5 }); lines([[x, y - 18], [x, y + 25]], { w: 4 }); },
  Zoom(x, y) { oval(x - 8, y - 8, 25, 25, { w: 5.5 }); lines([[x + 12, y + 12], [x + 36, y + 36]], { w: 9 }); lines([[x - 18, y - 8], [x + 2, y - 8]], { w: 4 }); lines([[x - 8, y - 18], [x - 8, y + 2]], { w: 4 }); },
  Clean(x, y) { lines([[x + 34, y - 38], [x + 2, y + 2]], { w: 6 }); shape([[x - 8, y - 8], [x + 12, y + 10], [x - 2, y + 34], [x - 40, y + 30], [x - 34, y + 8]], { w: 4.5 }); for (const [a, b] of [[-26, 14], [-16, 18], [-6, 22]]) lines([[x + a + 8, y + b - 10], [x + a - 2, y + b + 10]], { w: 3 }); },
  'To Mac'(x, y) { shape([[x - 40, y + 4], [x + 42, y - 34], [x + 14, y + 34], [x - 8, y + 14]], { sharp: 1, w: 5 }); lines([[x + 40, y - 32], [x - 8, y + 14]], { w: 4 }); lines([[x - 8, y + 14], [x - 10, y + 36], [x + 4, y + 24]], { w: 4 }); },
};
// A row that leads to a page of its own.
const arrow = (x, y) => pen([[x - 8, y - 15], [x + 8, y], [x + 8, y], [x - 8, y + 15]], { w: 5 });
const leaf = (x, y, s = 1) => { shape([[x - 26 * s, y - 34 * s], [x + 14 * s, y - 35 * s], [x + 28 * s, y - 20 * s], [x + 27 * s, y + 35 * s], [x - 27 * s, y + 34 * s]], { w: 4.5 }); for (const k of [-8, 6, 20]) lines([[x - 15 * s, y + k * s], [x + (k > 15 ? 4 : 15) * s, y + k * s]], { w: 3 }); };
const THING = {
  wifi(x, y) { disc(x, y + 24, 6); for (const r of [20, 37, 54]) pen([-.72, 0, .72].map(a => [x + r * Math.sin(a), y + 26 - r * Math.cos(a)]), { w: 5.5 }); },
  battery(x, y, o = {}) { shape([[x - 36, y - 18], [x + 30, y - 19], [x + 31, y + 19], [x - 35, y + 20]], { w: 5 }); lines([[x + 38, y - 7], [x + 38, y + 8]], { w: 6 }); const r = o.charge === undefined ? 17 : -28 + 45 * o.charge; fill([[x - 28, y - 11], [x + r, y - 11], [x + r, y + 12], [x - 28, y + 12]], 1); },
  // "This Kindle" is the Kindle itself, with arms and legs (his pick out of six, 21 Dec 2026, about.js no. 5)
  kindle(x, y, o = {}) { const z = y - 7, t = o.turn || 0; shape([[x - 20 + t * 5, z - 31], [x + 20 + t * 5, z - 32], [x + 21 - t * 3, z + 24], [x - 20 - t * 3, z + 25]], { w: 4.6 }); disc(x - 6 + t * 7, z - 12, 3.2); disc(x + 7 + t * 7, z - 12, 3.2); pen([[x - 7 + t * 7, z], [x + t * 7, z + 5], [x + 8 + t * 7, z - 1]], { w: 3 }); pen([[x + 22, z - 4], [x + 33, z - 12], [x + 36, z - 27]], { w: 4.2 }); pen([[x - 21, z - 2], [x - 33, z + 6], [x - 31, z + 18]], { w: 4.2 }); lines([[x - 9, z + 26], [x - 10, z + 44], [x - 18, z + 45]], { w: 4.2 }); lines([[x + 9, z + 26], [x + 10, z + 44], [x + 19, z + 44]], { w: 4.2 }); },
  folder(x, y) { shape([[x - 38, y - 24], [x - 12, y - 26], [x - 4, y - 14], [x + 37, y - 15], [x + 36, y + 28], [x - 37, y + 29]], { w: 5 }); },
  picture(x, y) { rect(x - 36, y - 28, 72, 56, { w: 5 }); pen([[x - 28, y + 20], [x - 10, y - 4], [x - 10, y - 4], [x + 4, y + 12], [x + 14, y + 2], [x + 28, y + 20]], { w: 4 }); disc(x + 16, y - 14, 5); },
  page(x, y) { leaf(x, y, .95); }, book(x, y) { P.zoom(.9, x, y); ICON.Save(0, 0); P.zoom(); },
  bin(x, y) { shape([[x - 24, y - 18], [x + 24, y - 19], [x + 19, y + 34], [x - 19, y + 34]], { w: 5 }); lines([[x - 34, y - 22], [x + 34, y - 23]], { w: 5.5 }); pen([[x - 9, y - 24], [x - 8, y - 34], [x + 9, y - 34], [x + 10, y - 24]], { w: 4 }); for (const k of [-7, 7]) lines([[x + k, y - 6], [x + k * .9, y + 22]], { w: 3.5 }); },
  film(x, y) { shape([[x - 38, y - 27], [x + 37, y - 28], [x + 38, y + 27], [x - 37, y + 28]], { w: 5 }); shape([[x - 10, y - 13], [x + 15, y], [x - 9, y + 14]], { w: 4, f: 1 }); },
};
const row = (y, h, thing, name, right, o = {}) => { P.reseed(o.seed || y); if (thing) THING[thing](104, y + h / 2); if (o.hand) write(name, 180, y + h / 2 + 18, 2.7); else type(name, 180, y + h / 2 + (o.sub ? -4 : 13), 37, { face: 'bold' }); if (o.sub) type(o.sub, 180, y + h / 2 + 42, 27); if (right) type(right, o.go ? 970 : 1008, y + h / 2 + 12, 30, { align: 'r' }); if (o.go) arrow(1000, y + h / 2); if (!o.last) rule(y + h); };
// --- Settings: four rows, two buttons. The battery's curve and the numbers have pages of their own.
function settings() {
  START(51); head('Settings', f => gears(900, f)); row(262, 150, 'wifi', 'Wi-Fi', 'HomeWiFi', { hand: 1, go: 1 }); row(412, 150, 'battery', 'Battery', '91 %', { hand: 1, go: 1 }); row(562, 150, 'kindle', 'This Kindle', '1.4 GB free', { hand: 1, go: 1, last: 1 });
  P.reseed(150); button('Restart', 56, 772, 464, 88); button('Power off', 552, 772, 464, 88); setType(); P.png(P.dir + 'app-settings.png');
}
function battery() {
  START(52); head('Battery', f => { const x = 900; THING.battery(x, f - 44); man(x - 92, f - FLOOR(34), 34, { ar: [1.5, 1.7], al: [1.2, 1.5], lean: .15 }, { kind: 'plain', eyes: 2 }); });
  write('91 %', 60, 400, 6.6); type('not charging', 64, 466, 32); P.reseed(90); const X = 140, Y = 1010, w = 868, h = 380; pen([[X, Y - h], [X, Y], [X, Y], [X + w, Y]], { w: 5.5 }); for (const v of [100, 50]) { type(v + '', X - 20, Y - h * v / 100 + 10, 28, { align: 'r' }); for (let x = X + 8; x < X + w; x += 9) { P.set(x, Y - h * v / 100 | 0, 1); P.set(x + 1, Y - h * v / 100 | 0, 1); } }
  const p = [[0, 88], [.18, 74], [.4, 52], [.5, 40], [.62, 78], [.72, 99], [.86, 97], [1, 91]].map(([a, v]) => [X + a * w, Y - h * v / 100]); hatch([p[3], p[4], p[5], [p[5][0], Y - 5], [p[3][0], Y - 5]], { gap: 15 }); pen(p, { w: 8 }); type('24 hours ago', X, Y + 48, 28); type('now', X + w, Y + 48, 28, { align: 'r' }); write('charging', X + .5 * w, Y - h * .4 + 62 - 190, 2, { align: 'right' }); setType(); P.png(P.dir + 'app-battery.png');
}
function about() {
  START(53); head('This Kindle', f => { P.zoom(1.5, 930, f - 59); THING.kindle(0, 0); P.zoom(); });
  [['System', 'InkOS on Alpine 3.21'], ['Storage', '1.4 GB free'], ['Memory', '144 of 512 MB used'], ['Up for', '1 day 22 h'], ['Battery age', '42 cycles']].forEach(([a, b], i) => { const y = 324 + i * 116; type(a, 60, y, 34); type(b, 1012, y, 34, { align: 'r', face: 'bold' }); P.reseed(120 + i * 3); if (i < 4) rule(y + 46); }); P.reseed(150); button('Open the old Kindle screen once', 56, 930, 960, 88); setType(); P.png(P.dir + 'app-about.png');
}
// --- Notes, the list
function notes() {
  START(22); head('Notes', f => blot(640, f)); button('+ New note', 760, 106, 256, 78);
  [['Kindle ideas', 'today, 21:10', 'Pages should open in one tap, not in three.'], ['Groceries', 'today, 15:32', 'Milk, bread, coffee, apples'], ['Back to campus', 'yesterday', 'Pack the charger and the spare cable.'], ['Reading list', '16 Dec', 'Three Easy Pieces, chapter 5 to 9'], ['Untitled', '14 Dec', 'fork() returns twice. Once in each.']].forEach(([t, d, l], i, a) => { const y = 240 + i * 184; type(t, 60, y + 68, 40, { face: 'bold' }); type(d, 1012, y + 66, 27, { align: 'r' }); type(l, 60, y + 124, 31); P.reseed(200 + i); if (i < a.length - 1) rule(y + 178); }); setType(); P.png(P.dir + 'app-notes.png');
}
// --- Files. The person carries a box.
const porter = (x, f, o = {}) => { const lift = o.lift || 0, tilt = o.tilt || 0, ar = o.ar || 0, al = o.al || 0, lean = o.lean === undefined ? -.12 : o.lean;
  const r = man(x, f - FLOOR(36), 36, { lean, al: [1.1 + al, 1.75 + al], ar: [1.2 + ar, 1.8 + ar], ll: [-.35, -.5], lr: [.35, .2] }, { kind: 'cap' });
  const y = -lift, c = Math.cos(tilt), s = Math.sin(tilt), b = [[22, -108 + y], [88, -112 + y], [90, -62 + y], [24, -58 + y]], cx = x + 56, cy = f - 86 + y, q = b.map(([a, e]) => [x + a, f + e]);
  const rot = q.map(([px, py]) => [cx + (px - cx) * c - (py - cy) * s, cy + (px - cx) * s + (py - cy) * c]);
  shape(rot, { w: 5 }); lines([[x + 23, f - 92 + y], [x + 89, f - 96 + y]], { w: 3 }); return r; };
function files(menu) {
  START(61); head('Files', f => porter(900, f)); const L = [['folder', 'Documents', '14'], ['folder', 'Notes', '5'], ['folder', 'Sketches', '3'], ['folder', 'Screenshots', '22'], ['folder', 'Saved Web', '8'], ['book', 'alice.epub', '1.2 MB'], ['page', 'todo.txt', '2 kB'], ['bin', 'Trash', '4']]; L.forEach(([a, b, c], i) => row(232 + i * 146, 146, a, b, c, { last: i === L.length - 1, seed: 300 + i * 9 }));
  if (menu) menuBeside(['Send to Mac', 'Rename', 'Move', 'Delete'], menu === 1 ? 232 + 6 * 146 : 232 + 146, 146, 700); setType(); P.png(P.dir + (menu ? `app-menu${menu > 1 ? '-2' : ''}.png` : 'app-files.png'));
}
// His menu rule (21 Dec 2026): the tools for one thing open right beside it, below it or, without room, above it, and never over it. tip: where the thing is.
function bubble(x, y, w, h, tip, up) { const e = 22, t = Math.max(x + 50, Math.min(x + w - 50, tip[0])); P.reseed(640); const top = up ? [[t - e, y], tip, [t + e, y + 1]] : [], low = up ? [] : [[t + e, y + h], tip, [t - e, y + h - 1]], q = [[x, y + 2], ...top, [x + w, y], [x + w - 2, y + h], ...low, [x + 2, y + h - 1]]; white(x - 12, y - 12, W - x + 12, h + 24); shape(q, { sharp: 1, w: 6 }); }
function menuBeside(items, y, h, tipx) { setType(); squares = null; P.reseed(630); lines([[40, y + 8], [1032, y + 5], [1030, y + h - 8], [43, y + h - 6], [40, y + 6]], { w: 5 }); const n = items.length * 92 + 20, up = y + h + n + 40 < H, T = up ? y + h + 34 : y - n - 34; bubble(520, T, 480, n, [tipx, up ? y + h + 2 : y - 2], up); items.forEach((t, i) => { const q = T + 10 + i * 92; if (i) rule(q, 548, 972); write(t, 560, q + 62, 2.6); }); }
// --- Terminal
function terminal() {
  START(71, { grid: 0 }); pen([[72, 70], [42, 94], [42, 94], [74, 118]], { w: 6 }); pen([[44, 94], [100, 92]], { w: 6 }); write('Terminal', 130, 112, 2.9); lines([[0, 142], [W, 143]], { w: 5 }); P.reseed(72); { const x = 985, f = 140; shape([[x - 38, f - 80], [x + 36, f - 82], [x + 38, f - 26], [x - 36, f - 24]], { w: 4.5 }); fill([[x - 29, f - 72], [x + 28, f - 74], [x + 29, f - 34], [x - 28, f - 32]], 1); lines([[x - 18, f - 62], [x - 8, f - 54], [x - 18, f - 46]], { w: 4, v: 0 }); lines([[x - 2, f - 45], [x + 14, f - 45]], { w: 4, v: 0 }); shape([[x - 14, f - 24], [x + 14, f - 24], [x + 20, f - 8], [x - 20, f - 8]], { w: 4 }); }
  ['~ # ls', 'bin   dev  home  media  opt   root  sbin  sys  usr', 'boot  etc  lib   mnt    proc  run   srv   tmp  var', '~ # uname -m', 'armv7l', '~ # df -h /mnt/us', 'Filesystem      Size   Used  Available  Use%', '/dev/loop0      3.1G   1.7G       1.4G   55%', '~ # python3 -c "print(2 ** 64)"', '18446744073709551616', '~ # '].forEach((t, i) => type(t, 24, 196 + i * 46, 31, { face: 'mono' })); fill([[108, 630], [126, 630], [126, 664], [108, 664]], 1); P.reseed(480); keys(876, ['esc', 'tab', 'ctrl', '~', '/', '-', '<', '>', '←', '↓', '↑', '→']); setType(); P.png(P.dir + 'app-terminal.png');
}
// --- AI: the robot sits on the line; what he asks stands in a bubble of his own
const robot = (x, f) => { for (const d of [-10, 10]) lines([[x + d, f - 24], [x + d, f - 3]], { w: 4.5 }); rect(x - 24, f - 66, 48, 42, { w: 4.5 }); rect(x - 21, f - 106, 42, 34, { w: 4.5 }); disc(x - 7, f - 90, 4.5); disc(x + 9, f - 90, 4.5); lines([[x - 4, f - 80], [x + 8, f - 80]], { w: 2.6 }); lines([[x, f - 107], [x - 1, f - 118]], { w: 3.5 }); disc(x - 1, f - 121, 5.5); pen([[x + 25, f - 58], [x + 38, f - 52], [x + 46, f - 68]], { w: 4.5 }); pen([[x - 25, f - 58], [x - 35, f - 44], [x - 32, f - 32]], { w: 4.5 }); };
// Sonnet: Claude's mascot by hand (his wish, 21 Dec 2026), a little one for the title line, with a blush
const sonnet = (x, f, o = {}) => { const k = .7, hop = o.hop || 0, wave = o.wave || 0, blink = o.blink || 0, P1 = ([a, b]) => [x + a * k, f - 3 + b * k - hop], wa = wave * 11;
  shape([[-66, -127], [66, -127], [66, -95 - wa], [80, -95 - wa], [80, -65 - wa], [66, -65 - wa], [66, 0], [52, 0], [52, -32], [36, -32], [36, 0], [22, 0], [22, -32], [-22, -32], [-22, 0], [-36, 0], [-36, -32], [-52, -32], [-52, 0], [-66, 0], [-66, -65 + wa], [-80, -65 + wa], [-80, -95 + wa], [-66, -95 + wa]].map(P1), { w: 4.5 });
  for (const d of [-1, 1]) { lines((blink ? [[d * 53, -90], [d * 34, -90]] : [[d * 53, -102], [d * 34, -90], [d * 53, -78]]).map(P1), { w: 5 }); for (const e of [0, 12]) lines([[d * (34 + e) + 4, -66], [d * (34 + e) - 4, -56]].map(P1), { w: 2.4 }); } };
function ai() {
  START(81); head('AI', f => robot(640, f)); button('New talk', 786, 106, 230, 78); white(0, LINE + 6, W, H - LINE - 6); squares = null; P.reseed(82);
  shape([[300, 258], [1014, 254], [1018, 372], [1000, 374], [1016, 404], [960, 375], [302, 376]], { sharp: 1, w: 5 }); type('Why does e-ink flash black', 334, 306, 34); type('when a page turns?', 334, 352, 34);
  ['To clean up. Every dot is a tiny capsule with black', 'and white grains. A quick change leaves some of them', 'behind, and you see a faint copy of the last page.', '', 'The flash drives all grains to one side and back, so', 'the new page starts from an even ground.', '', 'Most readers do it every few pages, as a trade: fewer', 'flashes are calmer, more flashes are cleaner.'].forEach((t, i) => type(t, 60, 486 + i * 54, 35));
  P.reseed(83); shape([[486, 1010], [1014, 1007], [1018, 1086], [1000, 1088], [1016, 1116], [960, 1089], [488, 1090]], { sharp: 1, w: 5 }); type('And how often do we do it?', 520, 1060, 34); for (let i = 0; i < 3; i++) disc(70 + i * 34, 1180, 8); write('thinking', 190, 1192, 2); P.reseed(84); shape([[40, 1336], [930, 1332], [932, 1414], [42, 1416]], { w: 5 }); type('Type a question', 72, 1386, 32); P.zoom(.95, 996, 1374); ICON['To Mac'](0, 0); P.zoom(); setType(); P.png(P.dir + 'app-ai.png');
}
// --- Wi-Fi: somebody holds the aerial up
const bars = (x, y, n) => [0, 1, 2, 3].forEach(i => rect(x + i * 17, y - 12 - i * 11, 10, 12 + i * 11, { w: 3, f: i < n ? 1 : 0 }));
function wifi() {
  START(91); head('Wi-Fi', f => { const m = man(890, f - FLOOR(36), 36, { al: [-.3, -.1], ar: [2.2, 2.7] }, { kind: 'plain', eyes: 2 }); lines([m.rh, [m.rh[0] + 10, m.rh[1] - 18]], { w: 4.5 }); for (const r of [16, 30]) pen([-.2, .6, 1.4].map(a => [m.rh[0] + 12 + r * Math.sin(a), m.rh[1] - 18 - r * Math.cos(a)]), { w: 4 }); });
  type('Connected to HomeWiFi', 60, 290, 34, { face: 'bold' }); ['Scan', 'Forget', 'Turn off'].forEach((t, i) => { P.reseed(92 + i * 4); button(t, 56 + i * 328, 326, 304, 82); });
  [['HomeWiFi', 'connected', 4], ['CafeGuest', 'open', 3], ['Library5G', 'locked', 2], ['NeighborNet', 'locked', 1]].forEach(([n, s, b], i) => { const y = 450 + i * 140; type(n, 60, y + 84, 38, { face: i ? 'text' : 'bold' }); type(s, 910, y + 82, 28, { align: 'r' }); P.reseed(400 + i * 10); bars(944, y + 84, b); if (i < 3) rule(y + 138); }); P.reseed(98); button('Campus login', 466, 106, 306, 78); setType(); P.png(P.dir + 'app-wifi.png');
}
// --- Video
function video() {
  START(101); head('Video', f => { const x = 880; shape([[x - 48, f - 112], [x + 74, f - 116], [x + 76, f - 40], [x - 46, f - 38]], { w: 5 }); shape([[x - 2, f - 94], [x + 30, f - 78], [x - 1, f - 60]], { w: 4, f: 1 }); lines([[x - 20, f - 38], [x - 32, f - 2]], { w: 5 }); lines([[x + 48, f - 39], [x + 60, f - 2]], { w: 5 }); man(x - 118, f - 4, 36, { lean: -.2, ll: [1.45, .5], lr: [1.3, .1], al: [-.6, -.3], ar: [-.4, -.1] }, { kind: 'hatch', foot: 0, eyes: 1 }); });
  [['Lecture 12: Page tables', '52 min', 'watched to 31:40'], ['Big Buck Bunny', '10 min', 'new'], ['How a Kindle screen works', '18 min', 'new'], ['Touch the Sky', '1 min', 'watched']].forEach(([t, a, b], i, l) => { row(240 + i * 176, 172, 'film', t, a, { sub: b, seed: 500 + i * 8, last: i === l.length - 1 }); }); setType(); P.png(P.dir + 'app-video.png');
}
// The title-line figures of Wi-Fi, Video and Battery, with a pose; the defaults are the still pictures.
const wifiWho = (x, f, o = {}) => { const wave = o.wave || 0, m = man(x, f - FLOOR(34), 34, { al: [-.3, -.1], ar: o.arm ? [2.2 + o.arm, 2.7 + o.arm] : [2.2, 2.7] }, { kind: 'plain', eyes: 2 });
  const ca = Math.cos(wave), sa = Math.sin(wave), tx = wave ? m.rh[0] + 10 * ca + 16 * sa : m.rh[0] + 10, ty = wave ? m.rh[1] + 10 * sa - 16 * ca : m.rh[1] - 16;
  const cx = wave ? tx + 2 : m.rh[0] + 12, cy = wave ? ty + 2 : m.rh[1] - 14;
  lines([m.rh, [tx, ty]], { w: 4.5 });
  for (const r of (o.arcs || [14, 26])) pen([-.2, .6, 1.4].map(a => [cx + r * Math.sin(a), cy - r * Math.cos(a)]), { w: 4 }); };
const videoWho = (x, f, o = {}) => { shape([[x - 48, f - 112], [x + 74, f - 116], [x + 76, f - 40], [x - 46, f - 38]], { w: 5 });
  shape([[x - 2, f - 94], [x + 30, f - 78], [x - 1, f - 60]], { w: 4, f: 1 });
  lines([[x - 20, f - 38], [x - 32, f - 2]], { w: 5 }); lines([[x + 48, f - 39], [x + 60, f - 2]], { w: 5 });
  man(x - 118, f - 4, 36, { lean: o.lean === undefined ? -.2 : o.lean, ll: o.ll || [1.45, .5], lr: o.lr || [1.3, .1], al: o.al || [-.6, -.3], ar: o.ar || [-.4, -.1] }, { kind: 'hatch', foot: 0, eyes: 1 }); };
const batteryWho = (x, f, o = {}) => { const p = o.pose || {}; THING.battery(x, f - 44 - (o.pump || 0), o.charge === undefined ? {} : { charge: o.charge });
  man(x - 92, f - FLOOR(34), 34, { ar: p.ar || [1.5, 1.7], al: p.al || [1.2, 1.5], lean: p.lean === undefined ? .15 : p.lean }, { kind: 'plain', eyes: 2 }); };
// --- Sketch: a table with pens, the rest is paper
function sketch() {
  START(111); pen([[96, 74], [58, 106], [58, 106], [98, 138]], { w: 7 }); pen([[60, 106], [134, 103]], { w: 7 }); [4, 8, 14].forEach((r, i) => { const x = 250 + i * 92; if (i === 1) oval(x, 106, 34, 33, { w: 4 }); disc(x, 106, r); }); shape([[512, 92], [560, 76], [578, 104], [530, 122]], { w: 4.5 }); lines([[534, 84], [551, 114]], { w: 3.5 }); button('Clear', 660, 68, 168, 76); button('Save', 850, 68, 168, 76); lines([[0, 172], [W, 173]], { w: 5.5 });
  P.reseed(640); const c = [520, 800]; oval(c[0], c[1] - 150, 120, 104, { w: 8 }); pen([[430, 574], [404, 470], [404, 470], [496, 552]], { w: 8 }); pen([[546, 550], [634, 466], [634, 466], [612, 576]], { w: 8 }); disc(478, 640, 11); disc(562, 638, 11); pen([[508, 676], [520, 688], [532, 676]], { w: 7 }); for (const d of [-1, 1]) for (const k of [0, 22]) pen([[520 + d * 44, 682 + k], [520 + d * 170, 662 + k * 1.8]], { w: 5 }); pen([[440, 728], [380, 900], [430, 1050], [520, 1066], [620, 1046], [664, 900], [602, 728]], { w: 8 }); pen([[654, 1000], [770, 1010], [820, 900], [790, 820]], { w: 9 }); pen([[300, 1068], [520, 1074], [860, 1064]], { w: 6 }); setType(); P.png(P.dir + 'app-sketch.png');
}
// --- more: you walk around the house, and there they stand in the garden
function more() {
  START(121); head('more', null); const G = [520, 900, 1280]; P.reseed(122);
  const ground = (y, x1, x2) => lines([[x1, y], [(x1 + x2) / 2, y + 2], [x2, y - 1]], { w: 5 });
  { const x = 300, f = G[0]; ground(f, 90, 640); lines([[x - 60, f - 176], [x - 96, f]], { w: 5.5 }); lines([[x + 56, f - 178], [x + 94, f]], { w: 5.5 }); shape([[x - 92, f - 214], [x + 88, f - 218], [x + 92, f - 84], [x - 90, f - 80]], { w: 5.5 }); pen([[x - 60, f - 112], [x - 24, f - 176], [x + 10, f - 120], [x + 34, f - 152], [x + 62, f - 112]], { w: 5 }); const m = man(x + 190, f - FLOOR(48), 48, { ar: [1.5, 1.9], lean: .08 }, { d: -1, kind: 'cap' }); lines([[m.rh[0] + 4, m.rh[1] + 3], [m.rh[0] - 34, m.rh[1] - 14]], { w: 5 }); write('Sketch', 720, f - 40, 4); }
  { const x = 300, f = G[1]; P.reseed(140); ground(f, 90, 640); shape([[x - 110, f - 214], [x + 106, f - 218], [x + 110, f - 70], [x - 108, f - 66]], { w: 5.5 }); shape([[x - 22, f - 178], [x + 34, f - 144], [x - 20, f - 108]], { w: 5, f: 1 }); lines([[x - 70, f - 66], [x - 82, f]], { w: 5.5 }); lines([[x + 72, f - 68], [x + 84, f]], { w: 5.5 }); man(x + 226, f - 5, 46, { lean: -.2, ll: [1.45, .6], lr: [1.3, .15], al: [-.6, -.3], ar: [-.4, -.1] }, { d: -1, kind: 'hatch', foot: 0 }); write('Video', 720, f - 40, 4); }
  { const x = 300, f = G[2]; P.reseed(160); ground(f, 90, 640); const m = man(x, f - FLOOR(52), 52, { al: [-.3, -.1], ar: [2.1, 2.6] }, { kind: 'plain', eyes: 2 }); lines([m.rh, [m.rh[0] + 18, m.rh[1] - 34]], { w: 5.5 }); for (const r of [26, 50, 74]) pen([-.1, .7, 1.5].map(a => [m.rh[0] + 22 + r * Math.sin(a), m.rh[1] - 36 - r * Math.cos(a)]), { w: 5.5 }); write('Wi-Fi', 720, f - 40, 4); }
  setType(); P.png(P.dir + 'app-more.png');
}
// --- A book, open, with the sheet for the letters
const PAGE = ['Alice was beginning to get very tired of sitting by', 'her sister on the bank, and of having nothing to do:', 'once or twice she had peeped into the book her', 'sister was reading, but it had no pictures or', 'conversations in it, “and what is the use of a book,”', 'thought Alice “without pictures or conversations?”', '', 'So she was considering in her own mind (as well as', 'she could, for the hot day made her feel very sleepy', 'and stupid), whether the pleasure of making a', 'daisy-chain would be worth the trouble of getting up', 'and picking the daisies, when suddenly a White', 'Rabbit with pink eyes ran close by her.', '', 'There was nothing so very remarkable in that; nor', 'did Alice think it so very much out of the way to', 'hear the Rabbit say to itself, “Oh dear! Oh dear! I', 'shall be late!”'];
function page(sheet) {
  START(131, { grid: 0 }); white(0, 0, W, H); type('Chapter I', W / 2, 150, 34, { align: 'c', face: 'serif' }); type('Down the Rabbit-Hole', W / 2, 222, 58, { align: 'c', face: 'serif' }); PAGE.forEach((t, i) => type(t, 84, 330 + i * 58, 37)); type('33 of 78', W / 2, 1410, 25, { align: 'c' });
  if (sheet) { setType(); const T = 560; white(0, 0, W, T + 34); P.reseed(132); lines([[0, T], [W, T + 2]], { w: 7 }); const R = (i, n) => { const y = 88 + i * 102; write(n, 60, y, 2.5); return y - 16; };
    let y = R(0, 'Font size'); const step = (y, v) => { lines([[560, y], [600, y]], { w: 7 }); type(v, 752, y + 14, 40, { align: 'c', face: 'bold' }); lines([[900, y], [944, y]], { w: 7 }); lines([[922, y - 22], [922, y + 22]], { w: 7 }); }; step(y, '37'); y = R(1, 'Line spacing'); step(y, '1.6'); y = R(2, 'Margins'); step(y, '84'); y = R(3, 'Font'); type('Inter', 560, y + 14, 38); arrow(930, y); y = R(4, 'Weight'); type('Regular', 560, y + 14, 38); arrow(930, y); }
  setType(); P.png(P.dir + (sheet ? 'app-letters.png' : 'app-page.png'));
}
// A marked passage: dots behind the words, and its tools right above it.
function passage() {
  page(0); const G = P.grid, at = i => 330 + i * 58; for (const [l, a, b] of [[10, 84, 770]]) for (let y = at(l) - 36; y < at(l) + 14; y++) for (let x = a - 6; x < b; x++) if (y % 4 === 0 && x % 4 === (y >> 2) % 2 * 2) G[y * W + x] = 1; P.reseed(660); pen([[80, at(10) + 12], [420, at(10) + 15], [768, at(10) + 11]], { w: 4.5 });
  const y = at(10) - 156; white(0, y - 14, W, 128); bubble(60, y, 952, 90, [420, at(10) - 42], false); ['Highlight', 'Note', 'Look up', 'To Mac'].forEach((t, i) => { const x = 60 + 238 * i; P.reseed(670 + i); write(t, x + 119, y + 60, 2.4, { align: 'center' }); if (i) lines([[x, y + 20], [x + 1, y + 72]], { w: 3 }); }); P.png(P.dir + 'app-passage.png');
}
// The whole book: one tap in the middle of the page, everything at the top.
function bookmenu() {
  page(0); todo = []; squares = null; const T = 376; white(0, 0, W, T + 40); P.reseed(680); lines([[0, T], [W, T + 2]], { w: 7 }); pen([[72, 48], [40, 74], [40, 74], [74, 100]], { w: 6.5 }); pen([[42, 74], [108, 72]], { w: 6.5 }); type('Alice in Wonderland', 144, 88, 38, { face: 'bold' }); oval(796, 66, 21, 21, { w: 5.5 }); lines([[812, 82], [832, 103]], { w: 9 }); write('Aa', 884, 92, 3.1); shape([[990, 40], [1026, 39], [1027, 106], [1008, 90], [991, 107]], { sharp: 1, w: 5 });
  P.reseed(690); lines([[60, 182], [1012, 181]], { w: 4 }); lines([[60, 182], [448, 181]], { w: 11 }); disc(448, 181, 25, 0); oval(448, 181, 22, 22, { w: 5.5 }); type('page 33 of 78', 60, 246, 28); ['Contents', 'Bookmarks', 'Highlights'].forEach((t, i) => { P.reseed(700 + i * 4); button(t, 40 + i * 251, 270, 239, 74, { k: 2 }); }); P.reseed(716); toggle(806, 307, 0, 'Scroll', 2.1); setType(); P.png(P.dir + 'app-bookmenu.png');
}
// --- The two sheets that he pulls down.
function over(bg, b, draw, name) { bg(); const G = P.grid, at = 40; todo = []; P.reseed(180); squares = null; white(0, at + 3, W, b - at); lines([[0, b], [W, b + 2]], { w: 7 }); draw(); setType(); P.png(P.dir + name); }
function controls() {
  over(books, 560, () => { const sun = (x, y, r) => { oval(x, y, r, r, { w: 5 }); for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; lines([[x + (r + 9) * Math.cos(a), y + (r + 9) * Math.sin(a)], [x + (r + 20) * Math.cos(a), y + (r + 20) * Math.sin(a)]], { w: 4.5 }); } }; sun(94, 144, 14); sun(976, 144, 24); lines([[170, 144], [880, 143]], { w: 4 }); lines([[170, 144], [690, 143]], { w: 12 }); disc(690, 143, 27, 0); oval(690, 143, 24, 24, { w: 5.5 }); rule(226);
    toggle(60, 293, 1, 'Wi-Fi'); toggle(560, 293, 0, 'Dark mode'); rule(364); ['Clean', 'Sleep', 'Restart', 'Power off'].forEach((t, i) => { P.reseed(190 + i * 4); button(t, 40 + i * 251, 412, 239, 92, { k: 1.95 }); }); }, 'app-controls.png');
}
function glance() {
  over(books, 640, () => { write('Go on with', 60, 124, 3); [['book', 'Alice in Wonderland', 'page 33 of 78'], ['page', 'Kindle ideas', 'today, 21:10'], ['picture', 'A field guide to e-ink', 'web page, half read']].forEach(([a, b, c], i) => { row(160 + i * 156, 152, a, b, '', { sub: c, go: 1, last: i === 2, seed: 600 + i * 8 }); }); }, 'app-glance.png');
}
function dark() { books(); for (let i = 0; i < W * H; i++) P.grid[i] ^= 1; P.png(P.dir + 'app-dark.png'); }
const ALL = { books, note, web, settings, battery, about, notes, files: () => files(0), menu: () => files(1), menu2: () => files(2), passage, bookmenu, terminal, ai, wifi, video, sketch, more, page: () => page(0), letters: () => page(1), controls, glance, dark }; const want = process.argv.slice(2); module.exports = { P, ICON, THING, reader, blot, gears, globe, porter, robot, bars, FLOOR, man }; if (require.main === module) for (const n of want.length ? want : Object.keys(ALL)) { todo = []; ALL[n](); }
Object.assign(module.exports, { sonnet, wifiWho, videoWho, batteryWho });
