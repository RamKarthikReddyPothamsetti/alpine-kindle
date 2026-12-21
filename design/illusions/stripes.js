// stripes-1 .. 6: one walk round and round, seen from the side, to be shown through a moving grating (5-dot slits, one slit every 6 x 5 = 30 dots). Pure black on white.
// A black shape does not show which leg is the near one. So the six steps cover HALF a walk: after it the left leg is where the right one was, the shape is the same, and 6 goes over into 1.
// A slit shows 5 of every 30 dots across: whatever is narrower than 30 dots can fall between the slits. Arms and legs are 40 wide.
const K = require('./kit.js'), W = 900, H = 700, TAU = 2 * Math.PI, N = 6;
const S = 168, LIMB = 40, FLOOR = 640;
// A leg at the time q (0..1 is a whole walk): the heel strikes in front, the leg goes back straight, then the knee folds and the foot swings through high.
const leg = q => { q -= Math.floor(q); const a = q * TAU, up = .62 * Math.cos(a) + .1 * Math.sin(2 * a) + (q > .5 ? .95 * Math.sin((q - .5) * TAU) ** 1.3 : 0), fold = q > .47 ? 1.75 * Math.sin(Math.min(1, (q - .47) / .5) * Math.PI) ** 1.1 : .12 * Math.sin(q / .42 * Math.PI); return [up, up - fold]; };
const arm = q => { const a = (q - .05) * TAU, u = -1.05 * Math.cos(a) + .1; return [u, u + .75 + .5 * Math.max(0, -Math.cos(a))]; }; // a little behind the legs, so the two arms never lie on each other
const SHIN = .62;
const reachDown = ([a, b]) => S * SHIN * (Math.cos(a) + Math.cos(b)) + Math.max(0, S * .3 * Math.cos(b + 1.42)); // how far the lowest part of the foot is below the hips: that one stands on the line
function step(i) {
  const t = i / N / 2, g = K.page(W, H, 2), L = leg(t), R = leg(t + .5), low = Math.max(reachDown(L), reachDown(R)), hip = [430, FLOOR + 16 - LIMB / 2 - low], o = { w: LIMB, wob: 1.5 };
  const at = (p, a, l) => [p[0] + Math.sin(a) * l, p[1] + Math.cos(a) * l], sway = Math.sin(2 * TAU * t), lean = .13 + .05 * sway, neck = at(hip, Math.PI - lean, S * .92), sh = at(hip, Math.PI - lean, S * .76);
  g.reseed(5); g.lines([[70, FLOOR + 22], [830, FLOOR + 22]], { w: 18, wob: 1.5, s: 900 });
  for (const q of [L, R]) { const knee = at(hip, q[0], S * SHIN), foot = at(knee, q[1], S * SHIN), toe = at(foot, q[1] + 1.42, S * .3); g.lines([hip, knee, foot, toe], { ...o, s: 10 }); }
  for (const q of [arm(t), arm(t + .5)]) { const el = at(sh, q[0], S * .5); g.lines([sh, el, at(el, q[1], S * .52)], { ...o, w: 38, s: 20 }); }
  g.pen([hip, neck], { ...o, w: 44, s: 30 });
  // The drop head nods twice a walk, its point flaps after it.
  const nod = -.1 + .16 * Math.sin(2 * TAU * t - .9), r = S * .44, hc = at(neck, Math.PI - lean - nod, r * .9), up = Math.PI - lean - nod, tip = -.62 + .42 * Math.sin(2 * TAU * t - 2.2), rot = (a, l) => at(hc, up - a, l) /* forwards is positive */;
  g.fill(K.curve([rot(tip, r * 2.05), rot(tip, r * 2.05), rot(tip + .55, r * 1.12), rot((tip + 2.05) / 2, r * 1.07), rot(1.5, r), rot(2.4, r), rot(Math.PI, r), rot(-2.4, r), rot(-1.7, r), rot(tip - .5, r * 1.15), rot(tip, r * 2.05), rot(tip, r * 2.05)]), 0);
  const e = rot(1.2, r * .46); g.pen([[e[0], e[1] - 11], [e[0], e[1] + 11]], { w: 32, v: 255, wob: 0 }); // one big eye
  return Uint8Array.from(g.small(), v => v < 128 ? 0 : 255);
}
const all = () => Array.from({ length: N }, (_, i) => step(i));
// What one sees: the six steps woven together (column x belongs to step x / 5 mod 6), and behind the grating moved to step i.
const woven = p => Uint8Array.from({ length: W * H }, (_, i) => p[Math.floor(i % W / 5) % N][i]), through = (v, i) => v.map((q, j) => Math.floor(j % W / 5) % N === i ? q : 0);
const sheet = (p, cols = 3, k = 2) => { const w = W / k, h = H / k, gap = 10, sw = cols * w + (cols + 1) * gap, sh = Math.ceil(p.length / cols) * (h + gap) + gap, o = new Uint8Array(sw * sh).fill(170); p.forEach((q, n) => { const [s] = K.shrink(q, W, H, k), x0 = gap + n % cols * (w + gap), y0 = gap + Math.floor(n / cols) * (h + gap); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) o[(y0 + y) * sw + x0 + x] = s[y * w + x]; }); return [o, sw, sh]; };
function save() { const p = all(); p.forEach((q, i) => K.pgm(K.path.join(K.OUT, `stripes-${i + 1}.pgm`), q, W, H)); K.png(K.path.join(K.OUT, 'stripes.png'), ...sheet(p)); const v = woven(p); K.png(K.path.join(K.WORK, 'stripes-grating.png'), ...sheet(p.map((_, i) => through(v, i)))); }
module.exports = { save, all, step, woven, through, W, H, N };
