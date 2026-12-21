// The pen of the system (design-ref/pen.js: same shake, same uneven width, same stick man), but on grey paper and drawn at three times the size, so edges are soft instead of stepped.
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const PX = 300 / 2.54, EYE = 40 * PX, DEG = EYE * Math.tan(Math.PI / 180); // dots in a cm, the eye in dots, dots in one degree of the eye
const h2 = (a, b) => { let n = Math.imul(a | 0, 374761393) + Math.imul(b | 0, 668265263); n = Math.imul(n ^ (n >>> 13), 1274126177); return ((n ^ (n >>> 16)) & 65535) / 65535; };
const n1 = (x, s) => { const i = Math.floor(x); let u = x - i; u = u * u * (3 - 2 * u); return (h2(i, s) * (1 - u) + h2(i + 1, s) * u) * 2 - 1; };
const clamp = (v, a = 0, b = 1) => v < a ? a : v > b ? b : v, mix = (a, b, t) => a + (b - a) * t;
// A line through the points; a point given twice is a corner.
function curve(p, step = 1) {
  const out = []; let a = 0;
  const part = q => { if (q.length < 2) return; for (let i = 0; i < q.length - 1; i++) { const A = q[i - 1] || q[i], B = q[i], C = q[i + 1], D = q[i + 2] || C, n = Math.max(1, Math.ceil(Math.hypot(C[0] - B[0], C[1] - B[1]) / step));
    for (let k = 0; k < n; k++) { const t = k / n, t2 = t * t, t3 = t2 * t; out.push([0, 1].map(z => .5 * (2 * B[z] + (C[z] - A[z]) * t + (2 * A[z] - 5 * B[z] + 4 * C[z] - D[z]) * t2 + (3 * B[z] - A[z] - 3 * C[z] + D[z]) * t3))); } } out.push(q[q.length - 1]); };
  for (let i = 1; i < p.length; i++) if (p[i][0] === p[i - 1][0] && p[i][1] === p[i - 1][1]) { part(p.slice(a, i)); a = i; }
  part(p.slice(a)); return out;
}
const straight = p => { const o = []; p.forEach((q, i) => { o.push(q); if (i && i < p.length - 1) o.push(q); }); return o; };
const ring = (x, y, rx, ry = rx, n = 10, r = 0) => Array.from({ length: n }, (_, i) => { const a = i / n * 2 * Math.PI + r; return [x + rx * Math.cos(a), y + ry * Math.sin(a)]; });
function inside(poly, y) { const xs = []; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const a = poly[i], b = poly[j]; if ((a[1] > y) !== (b[1] > y)) xs.push(a[0] + (y - a[1]) / (b[1] - a[1]) * (b[0] - a[0])); } return xs.sort((a, b) => a - b); }

function page(W = 1072, H = 1448, S = 3) {
  const w3 = W * S, h3 = H * S, G = new Uint8Array(w3 * h3).fill(255); let seed = 1; const next = () => ++seed;
  let clip = null; // clip: a function (x, y) -> may the ink go here
  function disc(x, y, r, v = 0) { x *= S; y *= S; r *= S; for (let j = Math.max(0, Math.ceil(y - r)); j <= Math.min(h3 - 1, y + r); j++) { const q = Math.sqrt(Math.max(0, r * r - (j - y) ** 2)); for (let i = Math.max(0, Math.ceil(x - q)); i <= Math.min(w3 - 1, x + q); i++) if (!clip || clip(i / S, j / S)) G[j * w3 + i] = v; } }
  // The pen. w: width (or a function of x, y: 0 lifts the pen), wob: how far the hand shakes, taper: thin ends.
  function pen(p, o = {}) {
    const { w = 5, wob = 1.3, v = 0, taper = 0, s = next(), raw } = o, c = raw ? p : curve(p, .7); let d = 0; const L = c.reduce((a, q, i) => i ? a + Math.hypot(q[0] - c[i - 1][0], q[1] - c[i - 1][1]) : 0, 0);
    c.forEach((q, i) => { if (i) d += Math.hypot(q[0] - c[i - 1][0], q[1] - c[i - 1][1]); const x = q[0] + wob * n1(d / 46, s), y = q[1] + wob * n1(d / 46, s + 3000), W0 = typeof w === 'function' ? w(x, y) : w; if (W0 <= .5) return; let r = W0 / 2 * (1 + .2 * n1(d / 34, s + 7000)); if (taper) r *= Math.min(1, .35 + Math.min(d, L - d) / (taper * W0)); disc(x, y, Math.max(.35, r), v); });
  }
  const lines = (p, o) => pen(straight(p), o);
  function fill(poly, v = 255) { const f = typeof v === 'function' ? v : null, q = poly.map(([a, b]) => [a * S, b * S]), ys = q.map(z => z[1]); for (let y = Math.max(0, Math.ceil(Math.min(...ys))); y <= Math.min(h3 - 1, Math.max(...ys)); y++) { const xs = inside(q, y + .01); for (let i = 0; i + 1 < xs.length; i += 2) for (let x = Math.max(0, Math.ceil(xs[i])); x <= Math.min(w3 - 1, xs[i + 1]); x++) if (!clip || clip(x / S, y / S)) G[y * w3 + x] = f ? f(x / S, y / S) : v; } }
  function hatch(poly, o = {}) {
    const { gap = 11, a = -.9, w = 2.2, v = 0, skip = .06, from = 0, to = 1, wob = .7, even = 0, ragged = 1 } = o, ca = Math.cos(a), sa = Math.sin(a), q = poly.map(([x, y]) => [x * ca + y * sa, -x * sa + y * ca]), ys = q.map(z => z[1]), lo = Math.min(...ys), hi = Math.max(...ys), k = next();
    for (let y = lo + (hi - lo) * from + gap * .6, i = 0; y < lo + (hi - lo) * to; y += gap * (1 + (even ? .1 : .25) * n1(i, k)), i++) { const xs = inside(q, y); for (let j = 0; j + 1 < xs.length; j += 2) { if (h2(i, k + j) < skip) continue; const l = xs[j + 1] - xs[j], x0 = xs[j] + 3 + ragged * l * .12 * h2(i, k + 5), x1 = xs[j + 1] - 3 - ragged * l * .16 * h2(i, k + 9); if (x1 - x0 < 4) continue; pen([[x0, y], [x1, y + n1(i, k + 2) * 2]].map(([X, Y]) => [X * ca - Y * sa, X * sa + Y * ca]), { w, v, wob, taper: 2 }); } }
  }
  function shape(p, o = {}) { const { w = 5, f = 255, h, wob, v = 0 } = o, c = curve(straight([...p, p[0]]), .7); if (f !== null) fill(c, f); if (h) hatch(c, h); if (w) pen(c, { w, wob, raw: 1, v }); return c; }
  // The stick person of pen.js. x, y: the hips. d: 1 looks right. Angles from hanging straight down, forwards is positive; [upper, lower].
  function man(x, y, s, pose = {}, o = {}) {
    const p = { lean: 0, al: [-.25, -.1], ar: [.25, .35], ll: [-.16, -.1], lr: [.16, .1], tilt: 0, ...pose }, { d = 1, w = Math.max(3.4, s * .115), v = 0, eyes = 1, gum = 255, foot = .17, order = ['al', 'll', 'lr', 'body', 'ar'], rk = .4, wob = .5, head = 1, gw = 9 } = o;
    const at = (q, a, l) => [q[0] + d * Math.sin(a) * l, q[1] + Math.cos(a) * l], hip = [x, y], neck = at(hip, Math.PI - p.lean, s * .95), sh = at(hip, Math.PI - p.lean, s * .8), R = s * rk, hc = at(neck, Math.PI - p.lean - p.tilt, R * .95);
    const limb = (from, [a, b], l1, l2) => { const m = at(from, a, l1); return [from, m, at(m, b, l2)]; };
    const L = { ll: limb(hip, p.ll, s * .6, s * .6), lr: limb(hip, p.lr, s * .6, s * .6), al: limb(sh, p.al, s * .48, s * .5), ar: limb(sh, p.ar, s * .48, s * .5) };
    const way = k => k === 'body' ? [hip, neck] : k[0] === 'l' && foot ? [...L[k], L[k][2], at(L[k][2], p['f' + k] === undefined ? 1.35 : p['f' + k], s * foot)] : L[k];
    const draw = (W2, V) => order.forEach((k, i) => pen(way(k), { w: W2, v: V, wob, s: seed + 50 + i }));
    if (gum !== null) draw(w + gw, gum); draw(w, v); seed += 60;
    if (head) { const up = Math.PI - p.lean - p.tilt, tip = p.tip || 0, rot = (a, r) => at(hc, up + a, r), c = curve([rot(tip, R * 2), rot(tip, R * 2), rot(-.62, R * 1.12), rot(-1.5, R), rot(-2.4, R), rot(Math.PI, R), rot(2.4, R), rot(1.5, R), rot(.62, R * 1.12), rot(tip, R * 2), rot(tip, R * 2)], .7);
      if (gum !== null) pen(c, { raw: 1, w: gw - 1, v: gum, wob: 0 }); fill(c, v); pen(c, { raw: 1, w: 3, v, wob: .4 });
      if (eyes) [-.1, .55].forEach(m => { const q = [hc[0] + d * R * m, hc[1] - R * .02 + (p.look || 0) * R]; disc(q[0], q[1] - R * .08, R * .13, 255); disc(q[0], q[1] + R * .08, R * .13, 255); }); }
    return { hip, neck, sh, head: hc, R, lh: L.al[2], rh: L.ar[2], lf: L.ll[2], rf: L.lr[2] };
  }
  // Down to the size of the screen: the mean of S x S dots.
  const small = () => { const o = new Float32Array(W * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { let s = 0; for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) s += G[(y * S + j) * w3 + x * S + i]; o[y * W + x] = s / (S * S); } return o; };
  return { W, H, S, G, disc, pen, lines, fill, hatch, shape, man, small, reseed(n) { seed = n; }, clip(f) { clip = f; }, tone(f) { for (let y = 0; y < h3; y++) for (let x = 0; x < w3; x++) G[y * w3 + x] = f((x + .5) / S, (y + .5) / S); } };
}
// Between two neighbouring greys the pencil decides: slanted, shaky strokes, never dots. m: how much it may decide.
const grain = (v, x, y, m = 1, gap = 6, a = -.9) => { const l = x * Math.cos(a) + y * Math.sin(a), r = (-x * Math.sin(a) + y * Math.cos(a)) / gap + .7 * n1(l / 70, 5) + .35 * n1(l / 19, 6), k = Math.floor(r), t = .5 + m * (.42 * (Math.abs(r - k - .5) * 4 - 1) + .22 * n1(l / 46 + 9 * h2(k, 3), k)), q = clamp(v / 17, 0, 15), f = Math.floor(q); return 17 * Math.min(15, f + (q - f > clamp(t, .04, .96) ? 1 : 0)); };
// A whole page of it. On a steep edge it presses only half as hard: full strokes make teeth there, none leave rings.
const pencil = (g, W) => Uint8Array.from(g, (v, i) => { const at = j => g[j] === undefined ? v : g[j], e = Math.abs(at(i + 2) - at(i - 2)) + Math.abs(at(i + 2 * W) - at(i - 2 * W)); return grain(v, i % W, i / W | 0, clamp(1.25 - e / 7, .5)); });
// The arm of a man who looks right, so that his hand lies on the point q: [upper, lower].
const reach = (sh, q, s, bend = -1) => { const A = s * .48, B = s * .5, dx = q[0] - sh[0], dy = q[1] - sh[1], D = Math.min(Math.hypot(dx, dy), A + B - .3), u = Math.atan2(dx, dy) + bend * Math.acos(clamp((A * A + D * D - B * B) / (2 * A * D), -1, 1)), r = D / Math.hypot(dx, dy); return [u, Math.atan2(dx * r - A * Math.sin(u), dy * r - A * Math.cos(u))]; };
// Files. Only the 16 greys the screen has.
const to16 = g => Uint8Array.from(g, v => clamp(Math.round(v / 17), 0, 15) * 17);
function png(file, g, W, H) {
  const raw = Buffer.alloc((W + 1) * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) raw[y * (W + 1) + 1 + x] = g[y * W + x];
  const part = (t, b) => { const q = Buffer.concat([Buffer.from(t), b]), l = Buffer.alloc(4), c = Buffer.alloc(4); l.writeUInt32BE(b.length); c.writeUInt32BE(zlib.crc32(q)); return Buffer.concat([l, q, c]); }, h = Buffer.alloc(13); h.writeUInt32BE(W, 0); h.writeUInt32BE(H, 4); h[8] = 8;
  fs.writeFileSync(file, Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), part('IHDR', h), part('IDAT', zlib.deflateSync(raw)), part('IEND', Buffer.alloc(0))]));
}
const pgm = (file, g, W, H) => fs.writeFileSync(file, Buffer.concat([Buffer.from(`P5\n${W} ${H}\n255\n`), Buffer.from(g)]));
function shrink(g, W, H, k) { const w = Math.floor(W / k), h = Math.floor(H / k), o = new Uint8Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let s = 0; for (let j = 0; j < k; j++) for (let i = 0; i < k; i++) s += g[(y * k + j) * W + x * k + i]; o[y * w + x] = s / (k * k); } return [o, w, h]; }
const OUT = path.join(__dirname, 'out'), WORK = path.join(__dirname, 'work');
// NAME.pgm and NAME.png for the screen; work/NAME-third.png = how it looks from the chair.
function save(name, g, W, H) { g = to16(g); pgm(path.join(OUT, name + '.pgm'), g, W, H); png(path.join(OUT, name + '.png'), g, W, H); png(path.join(WORK, name + '-third.png'), ...shrink(g, W, H, 3)); return g; }
module.exports = { PX, EYE, DEG, h2, n1, clamp, mix, curve, straight, ring, page, grain, pencil, reach, to16, png, pgm, shrink, save, OUT, WORK, fs, path };
