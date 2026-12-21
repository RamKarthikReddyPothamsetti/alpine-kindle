// 3-stairs: stairs that go down for ever (Penrose), in exact isometry, drawn with the pen.
// One goes along x (side a), along y (b), back along x (c), back along y (d), always down by h. c and d are K treads longer than a and b, so after one round one stands at (-K, -K, -N h).
// In isometry (x - K, y - K, z - K) is the same dot as (x, y, z): with h = K / N the last step lands exactly on the first. That is the whole trick, nothing is bent.
const K = require('./kit.js'), { page, clamp } = K, W = 1072, H = 1448, C30 = Math.cos(Math.PI / 6);
// na, nb: treads between the corners of the short sides; k: K; w: how wide the stairs are, in treads; the drawing is `wide` dots wide, its highest dot is at y = top. flip: seen in a mirror.
function loop({ na, nb, k, w, wide, top, flip = 0 }) {
  const n = [na, nb, na + k, nb + k], N = 4 + n.reduce((a, b) => a + b), h = k / N, cells = [], dir = [[1, 0], [0, 1], [-1, 0], [0, -1]];
  let x = 0, y = 0, z = 0; for (let s = 0; s < 4; s++) { const [dx, dy] = dir[s]; cells.push({ s, i: cells.length, corner: 1, x, y, sx: w, sy: w, z }); z -= h; // x, y: the corner of the tread that is farthest from us
    for (let i = 0; i < n[s]; i++) { cells.push({ s, i: cells.length, x: dx > 0 ? x + w + i : dx < 0 ? x - 1 - i : x, y: dy > 0 ? y + w + i : dy < 0 ? y - 1 - i : y, sx: dx ? 1 : w, sy: dy ? 1 : w, z }); z -= h; }
    x += dx * (n[s] + w); y += dy * (n[s] + w); }
  const raw = (x, y, z) => [(flip ? -1 : 1) * C30 * (x - y), .5 * (x + y) - z], quad = (c, d = 0, e = 0) => { const p = c.sx < w && !c.corner ? e : 0, q = c.sy < w && !c.corner ? e : 0; return [[c.x + p, c.y + q], [c.x + c.sx - p, c.y + q], [c.x + c.sx - p, c.y + c.sy - q], [c.x + p, c.y + c.sy - q]].map(([a, b]) => [a, b, c.z - d]); };
  const all = cells.flatMap(c => quad(c).map(p => raw(...p))), xs = all.map(p => p[0]), x0 = Math.min(...xs), u = wide / (Math.max(...xs) - x0), ox = (W - wide) / 2 - x0 * u, oy = top - Math.min(...all.map(p => p[1])) * u;
  const S = (x, y, z) => { const p = raw(x, y, z); return [ox + p[0] * u, oy + p[1] * u]; };
  return { n, N, h, k, w, u, S, cells, flip, end: { x, y, z }, front: n[0] + n[1] + 2, quad, top: (c, d, e) => quad(c, d, e).map(p => S(...p)) };
}
// What must be drawn first: from the highest step both ways round to the front corner, so that the near tread covers the far one and the seam cannot be seen.
const order = L => { const f = L.front, N = L.N, o = [0]; for (let i = 1; i < Math.max(f, N - f); i++) { if (i < f) o.push(i); if (N - i > f) o.push(N - i); } o.push(f); return o.map(i => L.cells[i]); };
// The man who walks: he stands on the middle of a tread, a few strokes of shadow at his feet.
function walker(g, L, i, s, d, pose) { const c = L.cells[i], [x, y] = L.S(c.x + c.sx / 2, c.y + c.sy / 2, c.z); g.reseed(70); for (let q = 0; q < 4; q++) g.pen([[x + s * (.1 + q * .22), y + 2 + q * 4], [x + s * (.75 + q * .2), y - 3 + q * 4]], { w: 2.6, wob: .5, taper: 2 }); g.man(x, y - 1.17 * s, s, { lean: .1, ll: [-.5, -.75], lr: [.55, .12], al: [.6, 1.1], ar: [-.55, -.1], tip: -.35, fll: 1, ...pose }, { d, w: Math.max(5, s * .14), gw: 7 }); }

// a: a tower. White treads, washed and hatched walls that run out into the paper, one level row of small windows: the stairs go down along it, the tower does not.
function towerA() {
  const L = loop({ na: 1, nb: 2, k: 4, w: 1.4, wide: 940, top: 300 }), { S, cells, w, h, n } = L, g = page(W, H, 3), side = s => cells.filter(c => c.s === s), [A, B, C, D] = [0, 1, 2, 3].map(side), [c1, c2, c3] = [B[0], C[0], D[0]];
  const fade = y => clamp((1390 - y) / 520), far = -14, wash = t => (x, y) => K.grain(255 - (255 - t) * fade(y), x, y);
  // A wall under a row of treads: its upper edge goes down with the steps.
  const wall = (pts, zb, tone, o) => { const e = pts[pts.length - 1], poly = [...pts.map(p => S(...p)), S(e[0], e[1], zb), S(pts[0][0], pts[0][1], zb)]; g.fill(poly, wash(tone)); g.hatch(poly, { ...o, w: (x, y) => o.w * Math.min(1, fade(y + 90 * K.n1(x / 60, 9)) * 1.5) }); };
  g.reseed(200); const inY = w, inX = L.end.x + w;
  wall([...A.slice(1), c1].flatMap(c => [[c.x, inY, c.z], [c.x + c.sx, inY, c.z]]), -8, 204, { a: Math.PI / 2 + .02, gap: 11, w: 2.4, ragged: .2 });
  wall([...D.slice(1).reverse()].flatMap(c => [[inX, c.y, c.z], [inX, c.y + c.sy, c.z]]), -14, 136, { a: Math.PI / 2 - .02, gap: 8, w: 3, ragged: .15 });
  wall([...B, c2].flatMap(c => [[c1.x + w, c.y, c.z], [c1.x + w, c.y + c.sy, c.z]]), far, 170, { a: -.95, gap: 10, w: 2.8, ragged: .5 });
  wall([...C, c3].flatMap(c => [[c.x + c.sx, c2.y + w, c.z], [c.x, c2.y + w, c.z]]), far, 238, { a: -.95, gap: 19, w: 1.9, ragged: 1.2 });
  const win = (P, a, z) => { const p = [[a - .2, z], [a - .2, z + .6]]; for (let i = 1; i < 16; i++) p.push([a - .2 * Math.cos(i * Math.PI / 16), z + .6 + .24 * Math.sin(i * Math.PI / 16)]); p.push([a + .2, z + .6], [a + .2, z]); g.shape(p.map(([v, zz]) => S(...P(v, zz))), { w: 3, f: 0, wob: .5 }); };
  for (const a of [1.1, 3.1, 5.1]) win((q, z) => [c3.x + q + .2, c2.y + w, z], a, -4.9);
  for (const c of order(L)) {
    if (c.i && c.i <= L.front) { const dx = c.s === 0 || c.i === n[0] + 1, p = dx ? [[c.x, c.y], [c.x, c.y + c.sy]] : [[c.x, c.y], [c.x + c.sx, c.y]]; g.shape([S(...p[0], c.z + h), S(...p[1], c.z + h), S(...p[1], c.z), S(...p[0], c.z)], { w: 3.4, f: dx ? 85 : 204, wob: .6 }); }
    g.shape(L.top(c), { w: 4.2, wob: .8 });
  }
  for (const [x, y, z] of [[c1.x + w, c1.y, c1.z], [c2.x + w, c2.y + w, c2.z], [c3.x, c3.y + w, c3.z]]) g.pen([S(x, y, z), S(x, y, far)], { w: (X, Y) => 5 * Math.min(1, fade(Y) * 2) });
  walker(g, L, D[3].i, 40, 1);
  return g.small();
}
// b: only the steps, fourteen loose slabs of stone in the air, the other way round.
function slabsB() {
  const L = loop({ na: 1, nb: 1, k: 3, w: 1.15, wide: 960, top: 440, flip: 1 }), g = page(W, H, 3), T = .5, e = .05; g.reseed(300);
  // A soft pencil cloud behind the stones: the white treads shine, and the middle is a hole and not one more white stone.
  const [mx, my] = [W / 2, 700], grey = (x, y) => { const r = Math.hypot((x - mx) / 640, (y - my) / 470) + .07 * K.n1(x / 210, 4) * K.n1(y / 170, 5), q = clamp((1 - r) / .75); return 255 - 108 * q * q * (3 - 2 * q); }; g.tone((x, y) => K.grain(grey(x, y), Math.floor(x), Math.floor(y)));
  for (const c of order(L)) { const t = L.top(c, 0, e), d = L.top(c, T, e); g.shape([t[1], t[2], d[2], d[1]], { w: 4, f: 238, wob: .7, h: { a: Math.PI / 2, gap: 17, w: 2, ragged: .8 } }); g.shape([t[3], t[2], d[2], d[3]], { w: 4, f: 136, wob: .7, h: { a: -.95, gap: 8, w: 2.8 } }); g.shape(t, { w: 4.8, wob: 1 }); }
  walker(g, L, L.cells.filter(c => c.s === 3)[2].i, 46, -1);
  return g.small();
}
module.exports = { loop, order, a: towerA, b: slabsB, A: { na: 1, nb: 2, k: 4 }, B: { na: 1, nb: 1, k: 3 } };
