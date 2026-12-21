// InkOS drawing kit: one uneven pen, hatching, our own handwriting and the stick people. Page 1072 x 1448, 1 = black. No outside pictures or fonts.
const fs = require('fs'), cp = require('child_process'), path = require('path');
const W = 1072, H = 1448;
let G = new Uint8Array(W * H), INK = 1;
const h2 = (a, b) => { let n = Math.imul(a | 0, 374761393) + Math.imul(b | 0, 668265263); n = Math.imul(n ^ (n >>> 13), 1274126177); return ((n ^ (n >>> 16)) & 65535) / 65535; };
const n1 = (x, s) => { const i = Math.floor(x); let u = x - i; u = u * u * (3 - 2 * u); return (h2(i, s) * (1 - u) + h2(i + 1, s) * u) * 2 - 1; };
let seed = 1; const next = () => ++seed;
const set = (x, y, v) => { if (x >= 0 && y >= 0 && x < W && y < H) G[y * W + x] = v; };
// Everything that is drawn can be made bigger: zoom(k, x, y) puts 0,0 at x,y and k times the size; lines grow by the root of k. zoom() ends it.
let ZK = 1, ZX = 0, ZY = 0, ZL = 1; const zoom = (k = 1, x = 0, y = 0) => { ZK = k; ZX = x; ZY = y; ZL = Math.sqrt(k); };
function disc(x, y, r, v = INK) { if (ZK !== 1 || ZX || ZY) { x = ZX + ZK * x; y = ZY + ZK * y; r *= r > 9 ? ZK : ZL; } for (let j = Math.ceil(y - r); j <= y + r; j++) for (let i = Math.ceil(x - r); i <= x + r; i++) if ((i - x) ** 2 + (j - y) ** 2 <= r * r) set(i, j, v); }
// A line through the points; a point given twice is a corner.
function curve(p, step = 2 / Math.max(1, ZK)) {
  const out = []; let a = 0;
  const part = q => { if (q.length < 2) return; for (let i = 0; i < q.length - 1; i++) { const A = q[i - 1] || q[i], B = q[i], C = q[i + 1], D = q[i + 2] || C, n = Math.max(1, Math.ceil(Math.hypot(C[0] - B[0], C[1] - B[1]) / step));
    for (let k = 0; k < n; k++) { const t = k / n, t2 = t * t, t3 = t2 * t; out.push([0, 1].map(z => .5 * (2 * B[z] + (C[z] - A[z]) * t + (2 * A[z] - 5 * B[z] + 4 * C[z] - D[z]) * t2 + (3 * B[z] - A[z] - 3 * C[z] + D[z]) * t3))); } } out.push(q[q.length - 1]); };
  for (let i = 1; i < p.length; i++) if (p[i][0] === p[i - 1][0] && p[i][1] === p[i - 1][1]) { part(p.slice(a, i)); a = i; }
  part(p.slice(a)); return out;
}
const straight = p => { const o = []; p.forEach((q, i) => { o.push(q); if (i && i < p.length - 1) o.push(q); }); return o; };
// The pen. w: width, wob: how far the hand shakes, taper: thin ends.
function pen(p, o = {}) {
  const { w = 5, wob = 1.3, v = INK, taper = 0, s = next(), raw } = o, c = raw ? p : curve(p); let d = 0; const L = c.reduce((a, q, i) => i ? a + Math.hypot(q[0] - c[i - 1][0], q[1] - c[i - 1][1]) : 0, 0);
  c.forEach((q, i) => { if (i) d += Math.hypot(q[0] - c[i - 1][0], q[1] - c[i - 1][1]); let r = w / 2 * (1 + .2 * n1(d / 34, s + 7000)); if (taper) r *= Math.min(1, .35 + Math.min(d, L - d) / (taper * w)); disc(q[0] + wob * n1(d / 46, s), q[1] + wob * n1(d / 46, s + 3000), Math.max(.6, r), v); });
}
const lines = (p, o) => pen(straight(p), o);
function inside(poly, y) { const xs = []; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const a = poly[i], b = poly[j]; if ((a[1] > y) !== (b[1] > y)) xs.push(a[0] + (y - a[1]) / (b[1] - a[1]) * (b[0] - a[0])); } return xs.sort((a, b) => a - b); }
function fill(poly, v = 0) { if (ZK !== 1 || ZX || ZY) poly = poly.map(([a, b]) => [ZX + ZK * a, ZY + ZK * b]); const f = typeof v === 'function' ? v : () => v, ys = poly.map(q => q[1]); for (let y = Math.max(0, Math.ceil(Math.min(...ys))); y <= Math.min(H - 1, Math.max(...ys)); y++) { const xs = inside(poly, y + .01); for (let i = 0; i + 1 < xs.length; i += 2) for (let x = Math.ceil(xs[i]); x <= xs[i + 1]; x++) set(x, y, f(x, y)); } }
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
const tone = t => (x, y) => +(BAYER[(y & 3) * 4 + (x & 3)] / 16 < t);
// Hatching: short pen lines at an angle, clipped to the shape, not all the same length.
function hatch(poly, o = {}) {
  const { gap = 11, a = -.9, w = 2.2, v = INK, skip = .06, from = 0, to = 1 } = o, ca = Math.cos(a), sa = Math.sin(a), q = poly.map(([x, y]) => [x * ca + y * sa, -x * sa + y * ca]), ys = q.map(z => z[1]), lo = Math.min(...ys), hi = Math.max(...ys); const k = next();
  for (let y = lo + (hi - lo) * from + gap * .6, i = 0; y < lo + (hi - lo) * to; y += gap * (1 + .25 * n1(i, k)), i++) { const xs = inside(q, y); for (let j = 0; j + 1 < xs.length; j += 2) { if (h2(i, k + j) < skip) continue; const l = xs[j + 1] - xs[j], x0 = xs[j] + 3 + l * .12 * h2(i, k + 5), x1 = xs[j + 1] - 3 - l * .16 * h2(i, k + 9); if (x1 - x0 < 4) continue; pen([[x0, y], [x1, y + n1(i, k + 2) * 2]].map(([X, Y]) => [X * ca - Y * sa, X * sa + Y * ca]), { w, v, wob: .7, taper: 2 }); } }
}
// A drawn thing: white (or toned) inside, pen around it.
function shape(p, o = {}) { const { sharp = 1, w = 5, f = 1 - INK, h, wob } = o, q = [...p, p[0]], c = curve(sharp ? straight(q) : q); if (!sharp) { const z = curve([p[p.length - 1], ...p, p[0], p[1]]); c.length = 0; c.push(...z.slice(Math.round(Math.hypot(p[0][0] - p[p.length - 1][0], p[0][1] - p[p.length - 1][1]) / 2))); } if (f !== null) fill(c, f); if (h) hatch(c, h === true ? {} : h); pen(c, { w, wob, raw: 1, v: o.v }); return c; }
const rect = (x, y, w, h, o) => shape([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], o);
const ring = (x, y, rx, ry = rx, n = 10, r = 0) => Array.from({ length: n }, (_, i) => { const a = i / n * 2 * Math.PI + r; return [x + rx * Math.cos(a), y + ry * Math.sin(a)]; });
const oval = (x, y, rx, ry = rx, o = {}) => shape(ring(x, y, rx, ry), { sharp: 0, ...o });
// Handwriting: strokes on a grid, baseline 0, small letters 10 high, capitals 16.
const F = {
 a: [8.5, '7 -8 4 -10 1 -7 1 -3 3 0 6 -2 7 -5', '7 -10 7 -3 8.5 0'], b: [8.5, '1 -16 1 0', '1 -6 4 -10 8 -7 7 -2 4 0 1 -2'], c: [8, '7 -8 4 -10 1 -6 2 -1 5 0 8 -2'], d: [8.5, '7 -7 4 -10 1 -6 2 -1 5 0 7 -4', '7.3 -16 7 0'], e: [8, '1 -5 4 -5 7 -6 6 -9 4 -10 1 -7 1 -3 3.5 0 7.5 -1.5'],
 f: [6, '7 -15 4.5 -16 3 -12 3 0', '0 -9 6 -10'], g: [8.5, '7 -8 4 -10 1 -7 2 -2 5 -1 7 -4', '7 -10 7.2 2 5 5 1 4'], h: [8.5, '1 -16 1 0', '1 -6 4 -10 7 -8 7.3 0'], i: [2.5, '1 -10 1.2 0', '1 -14.5 1.2 -14'], j: [4, '3 -10 3 3 1 5 -1 4', '3 -14.5 3.2 -14'],
 k: [8, '1 -16 1 0', '7 -10 1 -4', '3 -6 7.5 0'], l: [3.5, '1 -16 1 -2 3 0'], m: [12.5, '1 -10 1 0', '1 -6 3.5 -10 6 -8 6 0', '6 -6 8.5 -10 11 -8 11.2 0'], n: [8.5, '1 -10 1 0', '1 -6 4 -10 7 -8 7.3 0'], o: [8.5, '4.5 -10 1 -7 1 -3 4 0 7.5 -3 7.5 -7 4 -10 3 -9.6'],
 p: [8.5, '1 -10 1 6', '1 -7 4 -10 8 -7 7 -2 4 0 1 -2'], q: [9, '7 -8 4 -10 1 -7 2 -1 5 0 7 -4', '7 -10 7 6 9 4'], r: [6.5, '1 -10 1 0', '1 -6 3 -9 6 -10'], s: [7, '6 -9 3 -10 1 -8 3 -6 6 -4 6 -1 3 0 0 -1'], t: [7, '3 -15 3 -2 5 0 7 -1', '0 -10 6.5 -10.4'],
 u: [8.5, '1 -10 1 -3 3 0 6 -2 7 -5', '7 -10 7.3 0'], v: [7.5, '0 -10 3.5 0 3.5 0 7 -10'], w: [11.5, '0 -10 3 0 3 0 5.5 -8 5.5 -8 8 0 8 0 11 -10'], x: [7.5, '0 -10 7 0', '7 -10 0 0'], y: [8, '0 -10 4 -1', '8 -10 3 4 0 5'], z: [7.5, '0 -10 7 -10 7 -10 0 0 0 0 7.3 0'],
 A: [10.5, '0 0 5 -16 5 -16 10 0', '2 -6 8 -6'], B: [9, '1 -16 1 0', '1 -16 7 -15 7 -10 1 -9', '1 -9 8 -8 8 -1 1 0'], C: [9.5, '9 -13 6 -16 1 -11 1 -5 5 0 9 -3'], D: [10, '1 -16 1 0', '1 -16 8 -13 9 -6 6 -1 1 0'], E: [8.5, '8 -16 1 -16 1 -16 1 0 1 0 8 0', '1 -8 7 -8'], F: [8, '8 -16 1 -16 1 -16 1 0', '1 -8 7 -8'],
 G: [10, '9 -13 6 -16 1 -11 1 -5 5 0 9 -3 9 -7 9 -7 6 -7'], H: [10, '1 -16 1 0', '9 -16 9 0', '1 -8 9 -8'], I: [2.5, '1 -16 1.2 0'], J: [8, '7 -16 7 -3 4 0 1 -3'], K: [9.5, '1 -16 1 0', '8 -16 1 -7', '3 -9 9 0'], L: [8.5, '1 -16 1 0 1 0 8 0'], M: [12, '1 0 2 -16 2 -16 6 -5 6 -5 10 -16 10 -16 11 0'],
 N: [10, '1 0 1 -16 1 -16 9 0 9 0 9 -16'], O: [10.5, '5 -16 1 -11 1 -4 5 0 9 -4 9 -11 5 -16 3 -15'], P: [9, '1 -16 1 0', '1 -16 8 -14 7 -8 1 -7'], Q: [11, '5 -16 1 -11 1 -4 5 0 9 -4 9 -11 5 -16', '6 -4 10 1'], R: [9.5, '1 -16 1 0', '1 -16 8 -14 7 -8 1 -7', '4 -7 9 0'], S: [9, '8 -14 5 -16 1 -13 4 -9 8 -5 6 -1 3 0 0 -2'],
 T: [10, '0 -16 10 -16', '5 -16 5 0'], U: [10, '1 -16 1 -4 4 0 8 -2 9 -6 9 -16'], V: [10, '0 -16 5 0 5 0 10 -16'], W: [14, '0 -16 3.5 0 3.5 0 7 -12 7 -12 10.5 0 10.5 0 14 -16'], X: [9, '0 -16 9 0', '9 -16 0 0'], Y: [9, '0 -16 5 -8', '9 -16 4 0'], Z: [9, '0 -16 9 -16 9 -16 0 0 0 0 9 0'],
 0: [9, '4.5 -16 1 -11 1 -4 4.5 0 8 -4 8 -11 4.5 -16 3 -15'], 1: [5, '0 -12 4 -16 4 -16 4 0'], 2: [8.5, '1 -13 4 -16 8 -13 6 -7 0 0 0 0 8.5 0'], 3: [8, '1 -15 5 -16 7 -12 3 -9 3 -9 8 -6 6 -1 0 -1'], 4: [9, '6 -16 0 -5 0 -5 9 -5', '6.5 -10 6.3 0'], 5: [8.5, '8 -16 2 -16 2 -16 1 -9 1 -9 6 -10 8 -5 5 0 0 -1'], 6: [8.5, '7 -16 2 -9 1 -3 4 0 8 -3 6 -8 1 -5'], 7: [8, '0 -16 8 -16 8 -16 3 0'], 8: [8.5, '7 -13 4 -16 1 -13 4 -9 8 -5 4 0 1 -4 4 -9 7 -13'], 9: [8.5, '7 -12 4 -16 1 -12 3 -8 7 -10 7 -13 6 0'],
 '.': [3, '1 -.5 1.3 0'], ',': [3, '1.5 -1 .5 3'], ':': [3, '1 -8 1.3 -7.5', '1 -1 1.3 -.5'], "'": [3, '1.5 -16 1 -12'], '!': [3, '1 -16 1 -5', '1 -.5 1.3 0'], '?': [8, '1 -13 4 -16 7 -13 4 -8 4 -5', '4 -.5 4.3 0'], '-': [6.5, '0 -6 5.5 -6.3'], '+': [8, '0 -6 7 -6', '3.5 -10 3.5 -2'], '%': [11, '10 -16 0 0', '3 -15 1 -13 3 -10 5 -13 3 -15', '8 -5 6 -3 8 0 10 -3 8 -5'], '/': [7, '6 -17 0 1'], '(': [4, '4 -17 1 -8 4 2'], ')': [4, '0 -17 3 -8 0 2'], '>': [7.5, '0 -11 7 -6 7 -6 0 -1'], '_': [9, '0 1 8 1'], ' ': [5.5], '&': [10, '9 0 2 -11 2 -11 4 -16 6 -13 1 -5 2 0 6 -1 9 -6'], '=': [8, '0 -8 7 -8', '0 -3.5 7 -3.5'], '"': [5, '1 -16 1 -12', '4 -16 4 -12'], '<': [7.5, '7 -11 0 -6 0 -6 7 -1'], '@': [12, '8 -8 5 -9 4 -5 6 -4 8 -8 8 -8 9 -4 11 -7 9 -13 4 -13 1 -7 3 -1 9 0'], '₹': [9, '0 -16 9 -16', '0 -11.5 9 -11.5', '0 -16 5 -15 6 -10 1 -7 1 -7 7 0'], '·': [3, '1 -6 1.3 -5.5'],
};
for (const [c, b, ...m] of [['é', 'e', '3 -12 6 -15'], ['è', 'e', '5 -12 2 -15'], ['á', 'a', '3 -12 6 -15'], ['ñ', 'n', '1 -13 3 -14.5 5 -13 7 -14.5'], ['ü', 'u', '2 -13.5 2.2 -13', '6 -13.5 6.2 -13'], ['ö', 'o', '2.5 -13.5 2.7 -13', '6 -13.5 6.2 -13'], ['ä', 'a', '2.5 -13.5 2.7 -13', '6 -13.5 6.2 -13'], ['ç', 'c', '5 0 5 3 3 4']]) F[c] = [...F[b], ...m];
// The signs of the keyboard (21 Dec 2026: "rigid look of the keys with handwritten letters").
Object.assign(F, { '#': [10, '3.5 -14 2 -1', '7.5 -14 6 -1', '.5 -10 9.5 -10.5', '0 -5 9 -5.5'], '$': [9, '8 -13 5 -15 1 -12 4 -8.5 8 -5 6 -1.5 3 -1 0 -3', '4.6 -18 4 2'], '^': [8, '.5 -11 4 -16 4 -16 7.5 -11'], '*': [8, '4 -15 4 -7', '.8 -13 7.2 -9', '7.2 -13 .8 -9'], '[': [4.5, '4 -17 1 -17 1 -17 1 2 1 2 4 2'], ']': [4.5, '.5 -17 3.5 -17 3.5 -17 3.5 2 3.5 2 .5 2'],
 '{': [5.5, '5 -17 2.5 -16 3 -10 .5 -7.5 3 -5 2.5 1 5 2'], '}': [5.5, '.5 -17 3 -16 2.5 -10 5 -7.5 2.5 -5 3 1 .5 2'], ';': [3, '1 -8 1.3 -7.5', '1.5 -1 .5 3'], '\\': [7, '0 -17 6 1'], '|': [2.5, '1.2 -17 1.2 2'], '~': [9, '.5 -6 2.5 -8.5 5.5 -5.5 8 -8'], '`': [4, '1 -16 3 -12.5'], '@': [13.5, '9.5 -10 7 -11 4 -8 4.5 -4 7 -4 9 -7', '9.8 -11 9.3 -5 11 -4 13 -8 11 -14 6 -15.5 1 -11 1 -4 5 1 11 0'],
 '→': [12, '0 -6 11 -6', '7 -10 11 -6 11 -6 7 -2'], '←': [12, '11 -6 0 -6', '4 -10 0 -6 0 -6 4 -2'], '↑': [9, '4.5 0 4.5 -13', '1 -9 4.5 -13 4.5 -13 8 -9'], '↓': [9, '4.5 -13 4.5 0', '1 -4 4.5 0 4.5 0 8 -4'], '·': [3, '1 -6 1.3 -5.5'], '–': [8.5, '0 -6 7.5 -6.2'], '’': [3, '1.5 -16 1 -12'], '°': [5.5, '2.5 -16 .5 -14 2.5 -12 4.5 -14 2.5 -16'], '…': [10, '1 -.5 1.3 0', '4.5 -.5 4.8 0', '8 -.5 8.3 0'], '×': [8, '1 -10 7 -3', '7 -10 1 -3'] });
const width = (t, k) => [...t].reduce((a, c) => a + ((F[c] || F['?'])[0] + 2.6) * k, 0) - 2.6 * k;
function write(t, x, y, k = 2, o = {}) { const { align = 'left', w = 1.15 + k * 1.05, v, tilt = 0 } = o; if (align === 'center') x -= width(t, k) / 2; if (align === 'right') x -= width(t, k); const x0 = x; for (const c of t) { const g = F[c] || F['?'], s = next(), dy = n1(s * .37, 5) * .5 * k; for (const z of g.slice(1)) { const a = z.split(' ').map(Number), p = []; for (let i = 0; i < a.length; i += 2) { const X = x + (a[i] - a[i + 1] * .06) * k, Y = y + a[i + 1] * k + dy; p.push([X, Y + (X - x0) * tilt]); } pen(p, { w, wob: .28 * k, v }); } x += (g[0] + 2.6) * k; } return x; }
// A stick person. x, y: the hips. d: 1 looks right, -1 left. Angles from hanging straight down, forwards is positive; [upper, lower].
const STAND = { lean: 0, al: [-.25, -.1], ar: [.25, .35], ll: [-.16, -.1], lr: [.16, .1], tilt: 0 };
function man(x, y, s, pose = {}, o = {}) {
  const p = { ...STAND, ...pose }, { d = 1, kind = 'drop', w = Math.max(3.4, s * .115), v = INK, eyes = 1, look = 0, gum = 1 } = o, at = (q, a, l) => [q[0] + d * Math.sin(a) * l, q[1] + Math.cos(a) * l], hip = [x, y], neck = at(hip, Math.PI - p.lean, s * .95), sh = at(hip, Math.PI - p.lean, s * .8), R = s * .4, hc = at(neck, Math.PI - p.lean - p.tilt, R * .95), j = {};
  const limb = (from, [a, b], l1, l2) => { const m = at(from, a, l1), e = at(m, b, l2); return [from, m, e]; };
  const L = { ll: limb(hip, p.ll, s * .6, s * .6), lr: limb(hip, p.lr, s * .6, s * .6), al: limb(sh, p.al, s * .48, s * .5), ar: limb(sh, p.ar, s * .48, s * .5) }, foot = p.foot === undefined ? 1 : p.foot;
  const dl = (q, W2, V) => pen(q, { w: W2, v: V, wob: .5 }), parts = ['al', 'll', 'lr', 'body', 'ar'];
  const path2 = k => k === 'body' ? [hip, neck] : k[0] === 'l' && foot ? [...L[k], L[k][2], at(L[k][2], 1.35, s * .17)] : L[k];
  if (gum) { const z = seed; parts.forEach(k => dl(path2(k), w + 9, 1 - v)); seed = z; }
  parts.forEach(k => dl(path2(k), w, v));
  const up = Math.PI - p.lean - p.tilt, tip = p.tip || 0; // the drop: its point leans back when the person runs
  const rot = (a, r) => at(hc, up + a, r);
  if (kind === 'drop') { const c = curve([rot(tip, R * 2), rot(tip, R * 2), rot(-.62, R * 1.12), rot(-1.5, R), rot(-2.4, R), rot(Math.PI, R), rot(2.4, R), rot(1.5, R), rot(.62, R * 1.12), rot(tip, R * 2), rot(tip, R * 2)]); if (gum) pen(c, { raw: 1, w: 8, v: 1 - v, wob: 0 }); fill(c, v); pen(c, { raw: 1, w: 3, v, wob: .4 }); }
  else { const c = curve([...ring(hc[0], hc[1], R, R, 8), ring(hc[0], hc[1], R, R, 8)[0]]); if (gum) pen(c, { raw: 1, w: w + 8, v: 1 - v, wob: 0 }); fill(c, 1 - v); if (kind === 'hatch') hatch(c, { gap: 7, w: 2, v }); if (kind === 'dots') fill(c, (X, Y) => ((X % 8 < 3) && (Y % 8 < 3)) ? v : 1 - v); if (kind === 'stripe') hatch(c, { gap: 9, w: 3.4, a: 0, v, skip: 0 }); pen(c, { raw: 1, w, v, wob: .5 }); if (kind === 'cap') { const q = [rot(-1.5, R * 1.02), rot(-.8, R * 1.15), rot(0, R * 1.2), rot(.8, R * 1.15), rot(1.5, R * 1.02)]; fill(curve([...q, q[0], q[0]]), v); pen([rot(-1.5, R * 1.02), rot(-1.45, R * 1.8)], { w: w * 1.1, v }); } if (kind === 'bow') { const b = rot(.35, R * 1.25); [-1, 1].forEach(m => fill([b, [b[0] + m * R * .7, b[1] - R * .45], [b[0] + m * R * .7, b[1] + R * .4]], v)); disc(b[0], b[1], R * .2, v); } }
  const ev = kind === 'drop' ? 1 - v : v, e1 = kind === 'hatch' || kind === 'dots' || kind === 'stripe' ? 1 : 0; [-.1, .55].forEach((m, i) => { const q = [hc[0] + d * R * m + look * R * .12, hc[1] - R * .02]; if (e1) disc(q[0], q[1], R * .26, 1 - v); if (eyes === 1) { disc(q[0], q[1] - R * .08, R * .13, ev); disc(q[0], q[1] + R * .08, R * .13, ev); } else if (eyes === 2) pen([[q[0] - R * .17, q[1] + R * .07], [q[0], q[1] - R * .1], [q[0] + R * .17, q[1] + R * .07]], { w: Math.max(2, R * .13), v: ev, wob: .2 }); else pen([[q[0] - R * .17, q[1]], [q[0], q[1] + R * .08], [q[0] + R * .17, q[1]]], { w: Math.max(2, R * .13), v: ev, wob: .2 }); });
  return { hip, neck, sh, head: hc, R, lh: L.al[2], rh: L.ar[2], lf: L.ll[2], rf: L.lr[2] };
}
// Running: t in steps (1 = a full cycle). Returns a pose and how high the hips are.
function run(t) { const a = t * 2 * Math.PI, leg = q => { const u = Math.sin(q) * .95 + .12; return [u, u - .35 - .95 * Math.max(0, Math.cos(q + .5))]; }, arm = q => { const u = Math.sin(q) * .9; return [u, u + 1.25]; }; return { lean: .24, ll: leg(a), lr: leg(a + Math.PI), al: arm(a + Math.PI), ar: arm(a), tip: .55 + .12 * Math.sin(2 * a), bob: -Math.abs(Math.sin(a)) * .14 }; }
const grey = (p = G) => { const b = Buffer.alloc(p.length); for (let i = 0; i < p.length; i++) b[i] = p[i] ? 0 : 255; return b; };
const png = f => cp.execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', W + 'x' + H, '-i', '-', '-frames:v', '1', f], { input: grey(), maxBuffer: 1e8 });
// The squares: a dot every 4 ("make the grid a bit darker just a little bit", 20 Dec 2026; was 6).
const paper = (o = {}) => { const { gap = 48, left = 84, margin = 1, top = 64, step = 4 } = o; for (let y = top + gap; y < H; y += gap) for (let x = 0; x < W; x += step) set(x, y, INK); for (let x = left % gap; x < W; x += gap) for (let y = top; y < H; y += step) set(x, y, INK); if (margin) for (const m of [left, left + 5]) for (let y = top; y < H; y++) if (y % 5 < 3) set(m, y, INK); };
module.exports = { zoom, F, W, H, fs, path, cp, h2, n1, set, disc, curve, straight, pen, lines, fill, tone, hatch, shape, rect, ring, oval, write, width, man, run, STAND, paper, png, grey, clear(v = 0) { G.fill(v); INK = 1 - v; }, reseed(n) { seed = n; }, get grid() { return G; }, put(g) { G.set(g); }, out: path.join(__dirname, '../out/'), work: path.join(__dirname, '../work/') };
