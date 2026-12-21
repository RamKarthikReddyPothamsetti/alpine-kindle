// 2-turning: peripheral drift. Round every ring the four steps black, dark grey, white, light grey repeat; the eye sees the ring creep in that direction.
// Black and white are the narrow steps, the greys the wide ones; all edges hard. A ring has the same number of repeats as its neighbours, so the pieces grow with the distance from the middle.
const K = require('./kit.js'), { DEG, page } = K, W = 1072, H = 1448, TAU = 2 * Math.PI;
const STEP = [[.17, 0], [.5, 102], [.67, 255], [1, 187]], grey = p => { p -= Math.floor(p); for (const [e, v] of STEP) if (p < e) return v; return 187; };
// A band of rings: outside radius, how many rings, repeats round the ring, d: 1 creeps clockwise. slim: height of a piece against the length of one repeat. bulge: pieces bent like scales. Broken and bent edges drift more than long joined ones, so each ring is half a repeat off its neighbour.
const band = ({ r, rings, n, d = 1, slim = .85, bulge = .3, shift = .5 }) => { const q = 1 - TAU / n * slim, at = Array.from({ length: rings + 1 }, (_, i) => r * q ** i); return { r, n, d, at, rings, inner: at[rings], shift, grey: (rho, a) => { const i = Math.floor(Math.log(rho / r) / Math.log(q)); if (i < 0 || i >= rings) return -1; const t = (rho - at[i + 1]) / (at[i] - at[i + 1]); return grey(d * a / TAU * n + i * shift + bulge * 4 * t * (1 - t)); } }; };
function draw(wheels, extra) {
  const g = page(W, H, 3); g.tone((x, y) => { for (const { x: cx, y: cy, bands } of wheels) { const dx = x - cx, dy = y - cy, rho = Math.hypot(dx, dy); for (const b of bands) if (rho <= b.r && rho > b.inner) { const v = b.grey(rho, Math.atan2(dy, dx) + Math.PI); if (v >= 0) return v; } } return 255; });
  // A pen line holds the white pieces together at the rim.
  g.reseed(3); for (const { x, y, bands } of wheels) for (const b of bands) for (const r of [b.r, b.inner]) g.pen(K.ring(x, y, r, r, 721).map(([a, c], i, all) => i === 720 ? all[0] : [a, c]), { raw: 0, w: 4, wob: .45 });
  if (extra) extra(g); return g.small();
}
const A = () => [
  { x: 506, y: 512, bands: [band({ r: 476, rings: 4, n: 38, d: 1, slim: 1 })] },
  { x: 800, y: 1182, bands: [band({ r: 238, rings: 2, n: 20, d: -1, slim: 1 })] },
  { x: 300, y: 1196, bands: [band({ r: 132, rings: 2, n: 12, d: 1 })] }];
const B = () => [{ x: 536, y: 724, bands: [band({ r: 512, rings: 2, n: 40, d: 1 }), band({ r: 340, rings: 2, n: 28, d: -1 }), band({ r: 192, rings: 2, n: 18, d: 1 })] }];
module.exports = { a: () => draw(A(), g => { for (const { x, y } of A()) g.disc(x, y, 9); }), b: () => draw(B(), g => g.disc(536, 724, 10)), A, B, DEG };
if (require.main === module) for (const [n, f] of [['a', A], ['b', B]]) for (const w of f()) for (const b of w.bands) console.log('2-turning-' + n, `wheel ${w.x},${w.y}`, `${b.n} repeats, one repeat:`, b.at.slice(0, -1).map(r => (TAU * r / b.n / DEG).toFixed(2)).join(' '), 'degrees');
