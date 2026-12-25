// Things of square blocks with depth, as the clock's digits are (blocks.js), but of any shape. A grid of letters: '.' nothing, '@' a black front, any other letter a white front; two different letters have a pen line between them.
const P = require('../../round2/src/pen.js');
function grid(w, h) { // a small page of squares to draw a thing on
  const g = Array.from({ length: h }, () => Array(w).fill('.')), put = (x, y, c) => { if (x >= 0 && y >= 0 && x < w && y < h) g[y][x] = c; };
  return { g, w, h, r(x, y, a, b, c = '#') { for (let j = y; j < y + b; j++) for (let i = x; i < x + a; i++) put(i, j, c); return this; },
    d(cx, cy, r, c = '#', q = 0) { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const e = Math.hypot(i + .5 - cx, j + .5 - cy); if (e <= r && e >= q) put(i, j, c); } return this; },
    l(x0, y0, x1, y1, c = '@') { const n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)) || 1; for (let k = 0; k <= n; k++) put(Math.round(x0 + (x1 - x0) * k / n), Math.round(y0 + (y1 - y0) * k / n), c); return this; },
    f(t) { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const c = t(i, j, g[j][i]); if (c) g[j][i] = c; } return this; } }; }
// x: its left; y: its foot; s: a block's side
function mass(G, x, y, s = 13, { dx = 24, dy = -12, soft = 3, rough = .9, seed = 1, line = 2.4 } = {}) {
  const { g, w: cols, h: rows } = G, W = Math.ceil(cols * s) + dx + 12, H = Math.ceil(rows * s) - dy + 12, X0 = Math.round(x) - 6, Y0 = Math.round(y - rows * s + dy) - 6, names = [...new Set(g.flat())].filter(c => c !== '.'), NK = names.length + 3, kind = new Uint8Array(W * H), out = new Uint8Array(W * H);
  const cell = (u, v) => { const a = Math.floor(u / s), b = Math.floor(v / s); return a >= 0 && b >= 0 && a < cols && b < rows && g[b][a] !== '.' ? names.indexOf(g[b][a]) + 1 : 0; };
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const u = X0 + i - x + 1.3 * P.n1((Y0 + j) / 37, seed) + .5, v = Y0 + j - (y - rows * s) + 1.3 * P.n1((X0 + i) / 37, seed + 50) + .5;
    for (let t = 0; t <= dx; t++) { const a = u - t, b = v - t * dy / dx, k = cell(a, b); if (!k) continue; if (!t) { kind[j * W + i] = 2 + k; break; } const top = !cell(a + .001, b - s * .5) && b - Math.floor(b / s) * s < 1.6, right = !cell(a + s * .5, b) && Math.ceil(a / s) * s - a < 1.9; kind[j * W + i] = top && !(right && Math.ceil(a / s) * s - a < b - Math.floor(b / s) * s) ? 1 : 2; break; } }
  const n = new Int32Array(NK + 1);
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const X = X0 + i, Y = Y0 + j, cx = Math.round(i + rough * P.n1(Y / 11, seed + 7) + .6 * rough * P.n1(Y / 4.3, seed + 17)), cy = Math.round(j + rough * P.n1(X / 11, seed + 27) + .6 * rough * P.n1(X / 4.3, seed + 37));
    const a = Math.max(0, cx - soft), b = Math.max(0, cy - soft), c = Math.min(W - 1, cx + soft), d = Math.min(H - 1, cy + soft), first = kind[Math.min(H - 1, Math.max(0, cy)) * W + Math.min(W - 1, Math.max(0, cx))]; if (a > c || b > d) continue;
    if (kind[b * W + a] === first && kind[b * W + c] === first && kind[d * W + a] === first && kind[d * W + c] === first && kind[cy * W + a] === first && kind[b * W + cx] === first) { out[j * W + i] = first; continue; }
    n.fill(0); for (let p = b; p <= d; p++) for (let q = a; q <= c; q++) n[kind[p * W + q]]++; let best = 0; for (let q = 1; q <= NK; q++) if (n[q] > n[best]) best = q; out[j * W + i] = best; }
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const q = out[j * W + i], X = X0 + i, Y = Y0 + j; if (q && X >= 0 && Y >= 0 && X < P.W && Y < P.H) P.grid[Y * P.W + X] = q === 2 || (q > 2 && names[q - 3] === '@') ? 1 : 0; }
  for (let j = 1; j < H - 1; j++) for (let i = 1; i < W - 1; i++) { const q = out[j * W + i]; if (q !== out[j * W + i + 1] || q !== out[j * W + W + i]) P.disc(X0 + i + .5, Y0 + j + .5, Math.max(1.6, line + .9 * P.n1((i + j) / 23, seed + 90) + .4 * P.n1((i - j) / 7, seed + 95)), 1); }
}
module.exports = { grid, mass };
