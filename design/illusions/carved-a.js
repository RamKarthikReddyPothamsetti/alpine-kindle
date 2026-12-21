// 1-carved-a: a box 5 cm deep in soft grey; a stick man swings in it on one rope, 1.3 cm behind the glass.
const K = require('./kit.js'), { PX, EYE, page, clamp } = K, W = 1072, H = 1448;
module.exports = () => {
  const B = require('./box.js')({ depth: 5 * PX, light: [.42, .56], soft: .035, sky: .4, bounce: .05, sun: 1.05 }), z0 = 1.3 * PX, m = page(W, H, 2);
  // The man is drawn on a clear sheet that hangs 1.3 cm behind the glass; the same sheet makes the shadow.
  const draw = (g, gum, eyes) => {
    g.reseed(40); const a = -.13, top = B.see(560, 0, z0), at = l => [top[0] + Math.sin(a) * l, top[1] + Math.cos(a) * l], seat = at(690), s = 92;
    g.pen([at(-8), at(200), at(450), at(708)], { w: 6, wob: 1.6 }); g.disc(...at(712), 8);
    const c = Math.cos(-a), q = Math.sin(-a), P = (x, y) => [seat[0] + x * c - y * q, seat[1] + x * q + y * c];
    g.shape([P(-52, 0), P(52, 0), P(50, 13), P(-50, 13)], { w: 5, f: 0 });
    const hip = P(-20, -9), lean = -.34, sh = [hip[0] + Math.sin(lean) * s * .8, hip[1] - Math.cos(lean) * s * .8];
    g.man(...hip, s, { lean, tilt: .3, al: K.reach(sh, at(690 - 118), s), ar: K.reach(sh, at(690 - 88), s), ll: [1.42, .5], lr: [1.78, 1.3], flr: 2.2, fll: 1.6, tip: -.5 }, { w: 11, gum, eyes });
  };
  draw(m, null, 0); const flat = m.small(), sum = new Float64Array((W + 1) * (H + 1)); for (let y = 0; y < H; y++) { let r = 0; for (let x = 0; x < W; x++) { r += 1 - flat[y * W + x] / 255; sum[(y + 1) * (W + 1) + x + 1] = sum[y * (W + 1) + x + 1] + r; } }
  const area = (x0, y0, x1, y1) => { const s = (x, y) => { x = clamp(x, 0, W - .01); y = clamp(y, 0, H - .01); const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, q = j * (W + 1) + i; return (sum[q] * (1 - u) + sum[q + 1] * u) * (1 - v) + (sum[q + W + 1] * (1 - u) + sum[q + W + 2] * u) * v; }; return s(x1, y1) - s(x1, y0) - s(x0, y1) + s(x0, y0); };
  // Going back from a point to the lamp one crosses the man's sheet here; the farther behind him, the wider the patch of lamp.
  const block = (x, y, z) => { if (z <= z0) return 0; const [u, v] = B.see(x - B.lx * (z - z0), y - B.ly * (z - z0), z0), b = Math.max(1, B.soft * (z - z0) / (1 + z0 / EYE)); let t = 0; for (const [q, n] of [[1, .25], [.72, .4], [.4, .35]]) { const r = Math.max(1, b * q); t += n * area(u - r, v - r, u + r, v + r) / (4 * r * r); } return clamp(t); };
  const g = page(W, H, 3), L = new Float32Array(W * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) L[y * W + x] = 255 * Math.pow(clamp(B.lit(B.hit(x + .5, y + .5), block)), 1 / 2.2);
  const T = K.pencil(L, W); g.tone((x, y) => T[Math.floor(y) * W + Math.floor(x)]);
  g.reseed(9); const c = [[0, 0], [W, 0], [W, H], [0, H]], b = c.map(q => B.see(...q, B.depth)); g.lines([...b, b[0]], { w: 4, wob: 1.2 }); c.forEach((q, i) => g.pen([q, b[i]], { w: 4, wob: 1 }));
  draw(g, null, 1); return g.small();
};
