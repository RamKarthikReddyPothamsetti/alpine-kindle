// 1-carved-b: the same true box in ink and wash: pale flat greys hold the shapes, pen lines that swell in the shadow and run out in the light lie on top. A ladder stands on the floor and leans on the back wall.
const K = require('./kit.js'), { PX, EYE, page, clamp, h2 } = K, W = 1072, H = 1448;
module.exports = () => {
  const D = 5 * PX, B = require('./box.js')({ depth: D, light: [.5, .46], soft: .03, sky: .4, bounce: .05, sun: 1.05 });
  // The ladder in the box: two rails and the rungs, round sticks [from, to, radius].
  const R = 7, foot = .45 * PX, X0 = 430, X1 = 580, top = 600, rail = (x, t) => [x + (x < 500 ? 6 : -6) * t, H - R - (H - top) * t, foot + (D - R - foot) * t], N = 9;
  const sticks = [[rail(X0, 0), rail(X0, 1), R], [rail(X1, 0), rail(X1, 1), R]]; for (let i = 0; i < N; i++) { const t = (i + .75) / (N + .35); sticks.push([rail(X0, t), rail(X1, t), 5]); }
  // How much of the lamp the ladder hides from a point: 37 rays, distance of each ray to each stick.
  const rays = []; for (let j = -3; j <= 3; j++) for (let i = -3; i <= 3; i++) if (i * i + j * j < 12) { const d = [-B.lx + B.soft * i / 3.3, -B.ly + B.soft * j / 3.3, -1], l = Math.hypot(...d); rays.push(d.map(q => q / l)); }
  const mid = rays[rays.length >> 1]; // the ray to the middle of the lamp: a stick far from it is far from all of them
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const near = (p, d, [a, b, r]) => { const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], w = [p[0] - a[0], p[1] - a[1], p[2] - a[2]], A = dot(u, u), Q = dot(u, d), C = dot(u, w), E = dot(d, w), s = clamp((C - Q * E) / (A - Q * Q)), t = Math.max(0, s * Q - E); return Math.hypot(w[0] + t * d[0] - s * u[0], w[1] + t * d[1] - s * u[1], w[2] + t * d[2] - s * u[2]) - r; }; // how far a ray passes from a stick; below 0 it is stopped
  const block = (x, y, z) => { if (x < X0 - 20 || x > X1 + D * .7 || y < top - 40) return 0; const p = [x, y, z], some = sticks.filter(s => near(p, mid, s) < 1.5 * B.soft * D); if (!some.length) return 0; let n = 0; for (const d of rays) if (some.some(s => near(p, d, s) < 0)) n++; return n / rays.length; };
  const eye = v => Math.pow(clamp(v), 1 / 2.2), L = new Float32Array(W * H), M = new Float32Array(W * H); // L: the empty box, M: with the ladder's shadow (that one is wash only, pen lines would cut it into dashes)
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const p = B.hit(x + .5, y + .5), i = y * W + x; L[i] = eye(B.lit(p)); M[i] = 255 * (1 - (1 - L[i]) * .74 - (L[i] - eye(B.lit(p, block))) * .95); }
  const at = (x, y) => L[clamp(Math.round(y), 0, H - 1) * W + clamp(Math.round(x), 0, W - 1)], g = page(W, H, 3);
  const wash = K.pencil(M, W); g.tone((x, y) => wash[Math.floor(y) * W + Math.floor(x)]);
  // tone -> width of the line, so that line and paper together have that tone
  const ink = (gap, white, much = .62) => (x, y) => { const k = 1 - clamp(at(x, y) / white); return k < .06 ? 0 : Math.max(1.2, gap * Math.min(.6, k * much)); };
  const c = [[0, 0], [W, 0], [W, H], [0, H]], b = c.map(q => B.see(...q, D)), [x0, y0] = b[0], [x1, y1] = b[2], onBack = (x, y) => x > x0 && x < x1 && y > y0 && y < y1;
  // Back wall: slanted lines, all in one direction.
  const gap = 10; g.reseed(100); g.clip(onBack);
  for (let q = x0 + y0, i = 0; q < x1 + y1; q += gap * 1.41 * (1 + .2 * (h2(i, 4) - .5)), i++) g.pen([[q - y0 + 9, y0 - 9], [q - y1 - 9, y1 + 9]], { w: ink(gap, .97), wob: 1.2 });
  // Side walls: lines that run into the depth, towards the point straight in front of the eye.
  const wall = (n, p, e, f) => { for (let i = 0; i <= n; i++) { const t = (i + .3 * (h2(i, p[0] + 7) - .5)) / n, a = [p[0] + (e[0] - p[0]) * t, p[1] + (e[1] - p[1]) * t]; g.pen([a, B.see(...a, D)], { w: ink(gap, f), wob: .8 }); } };
  g.clip((x, y) => !onBack(x, y)); wall(124, c[0], c[3], .9); wall(92, c[0], c[1], .9); wall(124, c[1], c[2], .72); wall(92, c[3], c[2], .72); g.clip(null);
  g.reseed(9); g.lines([...b, b[0]], { w: 4.5, wob: 1.2 }); c.forEach((q, i) => g.pen([q, b[i]], { w: 4.5, wob: 1 }));
  // The ladder itself: white wood with ink round it.
  g.reseed(60); for (const [p, q, r] of [...sticks.slice(2), ...sticks.slice(0, 2)]) { const A = B.see(...p), Z = B.see(...q), ra = r / (1 + p[2] / EYE), rz = r / (1 + q[2] / EYE), n = [Z[1] - A[1], A[0] - Z[0]], l = Math.hypot(...n), [u, v] = n.map(k => k / l); g.shape([[A[0] + u * ra, A[1] + v * ra], [Z[0] + u * rz, Z[1] + v * rz], [Z[0] - u * rz, Z[1] - v * rz], [A[0] - u * ra, A[1] - v * ra]], { w: 3.6, wob: .7 }); }
  return g.small();
};
