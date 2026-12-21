// Round 2: what both sketches share. pen.js and parts.js are the newer kit of ../../house/src, with zoom().
const P = require('./parts.js'), { W, H, pen, lines, shape, rect, oval, ring, fill, hatch, write, man, disc, burst } = P;
P.dir = P.path.join(__dirname, '../out/');
const FLOOR = s => 1.2 * s + 3; // how far the hips are above the floor a person stands on
const SIT = { lean: -.08, ll: [1.45, .12], lr: [1.3, -.05], al: [.5, .9], ar: [.35, 1.1] };
const HANG = { lean: 0, al: [Math.PI - .62, Math.PI + .1], ar: [Math.PI + .62, Math.PI - .1], ll: [-.12, -.5], lr: [.2, -.1] };
// More things, drawn as the others are: about 130 wide, their middle at x, y.
const MORE = {
  Video(x, y) { shape([[x - 66, y - 44], [x + 62, y - 48], [x + 66, y + 46], [x - 62, y + 50]], { w: 5.5 }); for (let i = 0; i < 6; i++) for (const b of [-38, 34]) rect(x - 54 + i * 20, y + b - i * .4, 10, 8, { w: 2.6, f: 1 }); shape([[x - 16, y - 20], [x + 24, y], [x - 15, y + 22]], { w: 4.5, f: 1 }); },
  AI(x, y) { shape([[x - 60, y - 52], [x + 56, y - 56], [x + 64, y - 4], [x + 52, y + 32], [x - 6, y + 34], [x - 34, y + 62], [x - 32, y + 34], [x - 58, y + 30]], { sharp: 1, w: 5.5 }); for (const [a, b, r] of [[-12, -10, 30], [30, 8, 13]]) { const s = []; for (let i = 0; i < 8; i++) { const t = i * Math.PI / 4, q = i % 2 ? r * .28 : r; s.push([x + a + q * Math.sin(t), y + b - q * Math.cos(t)]); } shape(s, { w: 2.6, f: 1 }); } },
  'Wi-Fi'(x, y) { const m = man(x - 30, y + 60 - FLOOR(38), 38, { lean: .05, al: [-.3, -.1], ar: [1.5, 2.1] }, { kind: 'plain', d: 1, eyes: 2 }); lines([[m.rh[0] - 5, m.rh[1] + 16], [x + 18, y - 34]], { w: 4.5 }); disc(x + 18, y - 36, 6); for (const r of [20, 36, 52]) pen([-.5, 0, .5].map(a => [x + 18 + r * Math.sin(a + .75), y - 36 - r * Math.cos(a + .75)]), { w: 4.6 }); pen([[x - 60, y + 60], [x + 60, y + 59]], { w: 4 }); },
};
const icon = (n, x, y) => (MORE[n] || P.ICON[n])(x, y);
// A picture drawn at k times its size: draw on an empty page, then shrink (a dot is black when enough of its dots were).
function small(draw, x, y, r, k) { const keep = Uint8Array.from(P.grid); P.clear(); draw(W / 2, H / 2); const g = Uint8Array.from(P.grid), n = Math.round(r * k), put = []; P.put(keep);
  for (let j = -n; j <= n; j++) for (let i = -n; i <= n; i++) { let s = 0, c = 0; for (let b = 0; b < 4; b++) for (let a = 0; a < 4; a++) { const X = W / 2 + (i + a / 4) / k | 0, Y = H / 2 + (j + b / 4) / k | 0; s += g[Y * W + X]; c++; } if (s / c > .36) put.push([i, j]); }
  const S = new Set(put.map(([i, j]) => i + ',' + j)); for (const [i, j] of put) for (let b = -3; b <= 3; b++) for (let a = -3; a <= 3; a++) if (!S.has((i + a) + ',' + (j + b))) P.set(x + i + a, y + j + b, 0); for (const [i, j] of put) P.set(x + i, y + j, 1); }
module.exports = { ...P, FLOOR, SIT, HANG, icon, small, get grid() { return P.grid; } };
