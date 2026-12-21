// The box behind the screen: true one-point perspective for an eye 40 cm in front of the middle, and the light in it. All lengths in dots.
// rim: the black frame stands 1 mm in front of the screen, so the light comes in there and not at the glass.
const { EYE, clamp } = require('./kit.js');
module.exports = function box({ W = 1072, H = 1448, depth, light: [lx, ly], soft, sky = .5, sun = .95, bounce = .07, rim = 12 }) {
  const cx = W / 2, cy = H / 2, k = 1 + depth / EYE, len = Math.hypot(lx, ly, 1);
  const see = (x, y, z) => [cx + (x - cx) / (1 + z / EYE), cy + (y - cy) / (1 + z / EYE)]; // a point in the box -> its dot on the screen
  // A dot on the screen -> the point of the box one sees there: [x, y, z, wall]; walls: 0 back, 1 left, 2 right, 3 top, 4 bottom
  const hit = (sx, sy) => { const dx = sx - cx, dy = sy - cy, kx = cx / Math.max(1e-6, Math.abs(dx)), ky = cy / Math.max(1e-6, Math.abs(dy)), q = Math.min(k, kx, ky); return [cx + dx * q, cy + dy * q, (q - 1) * EYE, q === k ? 0 : kx < ky ? (dx < 0 ? 1 : 2) : dy < 0 ? 3 : 4]; };
  const S = t => t <= -1 ? 0 : t >= 1 ? 1 : .5 + .5 * Math.sin(t * Math.PI / 2); // how much of the round-ish lamp looks past an edge
  // The part of the lamp that a point sees through the opening. The lamp is a patch of the sky, `soft` wide each way.
  const open = (x, y, z) => { z += rim; const b = Math.max(1, soft * z), u = x - lx * z, v = y - ly * z; return S(u / b) * S((W - u) / b) * S(v / b) * S((H - v) / b); };
  // The part of the grey room one sees through the opening, exact (Lambert's formula for a rectangle).
  const C = [[0, 0], [W, 0], [W, H], [0, H]], N = [[0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]];
  const room = (x, y, z, w) => {
    const n = N[w]; z += rim; const v = C.map(c => { const a = c[0] - x, b = c[1] - y, l = Math.hypot(a, b, z); return [a / l, b / l, -z / l]; }); let s = 0;
    for (let i = 0; i < 4; i++) { const a = v[i], b = v[(i + 1) % 4], g = Math.acos(clamp(a[0] * b[0] + a[1] * b[1] + a[2] * b[2], -1, 1)), c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], l = Math.hypot(...c) || 1; s += g * (c[0] * n[0] + c[1] * n[1] + c[2] * n[2]) / l; }
    return Math.abs(s) / (2 * Math.PI);
  };
  const face = [1 / len, 0, lx / len, 0, ly / len]; // how squarely the light falls on each wall
  // Light on a point, 0 to about 1. block(x, y, z): how much of the lamp the thing in the box hides.
  const lit = ([x, y, z, w], block) => { const d = face[w] ? open(x, y, z) * face[w] * (block ? 1 - block(x, y, z) : 1) : 0; return sky * room(x, y, z, w) + sun * d + bounce; };
  return { W, H, depth, lx, ly, soft, k, see, hit, open, room, lit, S };
};
