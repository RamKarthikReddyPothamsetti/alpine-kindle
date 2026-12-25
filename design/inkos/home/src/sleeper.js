// The man asleep on the hour. He looks for his place himself: where the top is wide enough he lies on it, where it is narrow (1, 4) he sits. "sometimes he's floating in the air lol" (25 Dec 2026): he always touches what is under him.
const P = require('../../round2/src/pen.js'), INK = 1;
const stroke = (q, w = 4.8) => { P.pen(P.curve(q), { w: w + 8, v: 0, wob: .4 }); return () => P.pen(P.curve(q), { w, wob: .4 }); }, all = l => l.map(q => stroke(...q)).forEach(f => f());
const zs = (x, y, z, d = 1) => { if (z > 0) P.write('z', x, y, 1.4); if (z > 1) P.write('z', x + 28 * d, y - 22, 1.9); };
function head(x, y, r) { P.disc(x, y, r + 5, 0); P.oval(x, y, r, r, { w: 4.6, h: { gap: 9, w: 2.2 } }); }
// The place: the longest stretch of ink between x0 and x1 that is about as high as the highest; y: how high, w: how wide.
function place(x0, x1, y0, y1) {
  const g = P.grid, W = P.W, top = []; for (let x = x0; x < x1; x++) { let y = y0; while (y < y1 && !(g[y * W + x] && g[(y + 1) * W + x] && g[(y + 2) * W + x] && g[(y + 3) * W + x])) y++; top.push(y); }
  const high = Math.min(...top); if (high >= y1) return null; let best = [0, 0]; for (let i = 0; i < top.length;) { if (top[i] > high + 17) { i++; continue; } let j = i, holes = 0; while (j < top.length && (top[j] <= high + 17 || holes < 5)) holes = top[j] <= high + 17 ? 0 : holes + 1, j++; if (j - holes - i > best[1] - best[0] + (best[1] ? 14 : 0) /* about the same: the left one, there is more room */) best = [i, j - holes]; i = j + 1; }
  return { x: x0 + best[0], w: best[1] - best[0], y: high };
}
// s: the ground he lies on; up: he lifts his head (0 .. 1); z: how many z
function lying(x, s, up, z) { const n = [x + 38, s - 9], a = 2.9 - up * .8, h = [n[0] - 22 * Math.sin(a - Math.PI / 2 + 1.0), s - 17 - up * 16];
  all([[[n, [x + 58, s - 7], [x + 78, s - 6]], 7], [[[x + 78, s - 6], [x + 93, s - 27], [x + 104, s - 5], [x + 111, s - 6]]], [[[x + 78, s - 5], [x + 98, s - 4], [x + 118, s - 4], [x + 120, s - 11]]], [[[x + 46, s - 10], [x + 56, s - 21], [x + 68, s - 12]]]]); head(x + 19 + up * 5, h[1], 16); zs(x + 14, s - 46, z); }
function sitting(x, s, up, z, left) { // his knees drawn up, his head on them
  all([[[[x - 17, s - 7], [x - 21, s - 24], [x - 9, s - 40]], 7], [[[x - 17, s - 6], [x + 1, s - 20], [x + 14, s - 34]]], [[[x + 14, s - 34], [x + 13, s - 18], [x + 14, s - 4]]], [[[x + 14, s - 4], [x + 24, s - 4]]], [[[x - 9, s - 36], [x + 2, s - 22], [x + 14, s - 19]]]]); head(x + 5 - up * 8, s - 52 - up * 10, 16); left ? zs(x - 32, s - 62, z, -1) : zs(x + 27, s - 62, z); } // left: no room for his z on the right
function sleeper(x0, x1, y0, foot, { up = 0, z = 2 } = {}) { const p = y0 ? place(Math.max(0, x0), x1, y0, foot - 8) : null; /* y0 = 0: nothing stands, he lies on the ground */ if (!p) return lying(x0 + 20, foot - 1, up, z); const s = p.y + 7; p.w >= 104 ? lying(Math.min(Math.round(p.x + p.w / 2 - 60), x1 - 118), s, up, z) : sitting(Math.round(p.x + p.w / 2), s, up, z, p.x + p.w / 2 + 74 > x1); }
module.exports = { sleeper };
