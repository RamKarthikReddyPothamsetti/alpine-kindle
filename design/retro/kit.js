// Dot-by-dot drawing kit. One grid (536 x 724), every dot is 2 x 2 real dots on the Kindle. Only black and white.
// Nothing here is smoothed: lines, shapes and letters are placed on whole dots, as in MacPaint.
let W = 536, H = 724, G = new Uint8Array(W * H), CLIP = null;
function init(w, h) { W = w; H = h; G = new Uint8Array(W * H); CLIP = null; }
const ink = (v, x, y) => typeof v === 'function' ? v(x, y) : v;
function px(x, y, v = 1) { if (x < 0 || y < 0 || x >= W || y >= H) return; if (CLIP && (x < CLIP[0] || y < CLIP[1] || x >= CLIP[2] || y >= CLIP[3])) return; const c = ink(v, x, y); if (c === 0 || c === 1) G[y * W + x] = c; }
const get = (x, y) => (x < 0 || y < 0 || x >= W || y >= H) ? 0 : G[y * W + x];
function clip(x, y, w, h, fn) { const old = CLIP; CLIP = [x, y, x + w, y + h]; fn(); CLIP = old; }

// ---- tones. Flat tones are the classic Mac patterns; smooth shading uses blue noise.
const P = {
  white: 0, black: 1,
  g12: (x, y) => ((y & 3) === 0 && (x & 3) === 0) || ((y & 3) === 2 && (x & 3) === 2) ? 1 : 0,
  g25: (x, y) => ((y & 1) === 0 && (x & 3) === 0) || ((y & 1) === 1 && (x & 3) === 2) ? 1 : 0,
  g50: (x, y) => (x + y) & 1,
  g75: (x, y) => ((y & 1) === 0 && (x & 3) === 0) || ((y & 1) === 1 && (x & 3) === 2) ? 0 : 1,
  g88: (x, y) => ((y & 3) === 0 && (x & 3) === 0) || ((y & 3) === 2 && (x & 3) === 2) ? 0 : 1,
  rows: (x, y) => y & 1, cols: (x, y) => x & 1,
  hatch: (x, y) => ((x + y) & 3) === 0 ? 1 : 0, hatch2: (x, y) => ((x - y) & 3) === 0 ? 1 : 0,
  bricks: (x, y) => (y & 3) === 3 || ((x + ((y >> 2) & 1) * 4) & 7) === 7 ? 1 : 0,
};
const BN = (() => { // 64 x 64 blue noise, by filling the largest gap again and again
  const N = 64, R = 6, E = new Float32Array(N * N), rank = new Float32Array(N * N), used = new Uint8Array(N * N), K = [];
  for (let dy = -R; dy <= R; dy++) for (let dx = -R; dx <= R; dx++) K.push([dx, dy, Math.exp(-(dx * dx + dy * dy) / (2 * 1.5 * 1.5))]);
  let s = 12345; const rnd = () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
  for (let i = 0; i < N * N; i++) E[i] = rnd() * 1e-4;
  for (let n = 0; n < N * N; n++) { let b = -1, be = 1e9; for (let i = 0; i < N * N; i++) if (!used[i] && E[i] < be) { be = E[i]; b = i; } used[b] = 1; rank[b] = (n + 0.5) / (N * N); const bx = b % N, by = (b / N) | 0; for (const [dx, dy, k] of K) E[((by + dy + N) % N) * N + (bx + dx + N) % N] += k; }
  return rank;
})();
const tone = t => typeof t === 'function' ? (x, y) => t(x, y) > BN[(y & 63) * 64 + (x & 63)] ? 1 : 0 : (x, y) => t > BN[(y & 63) * 64 + (x & 63)] ? 1 : 0; // t: 0 white .. 1 black
const grad = (x0, y0, x1, y1, t0, t1) => { const dx = x1 - x0, dy = y1 - y0, L = dx * dx + dy * dy; return tone((x, y) => { const u = Math.max(0, Math.min(1, ((x - x0) * dx + (y - y0) * dy) / L)); return t0 + (t1 - t0) * u; }); };

// ---- shapes
function rect(x, y, w, h, v = 1) { for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) px(i, j, v); }
function box(x, y, w, h, v = 1, t = 1) { rect(x, y, w, t, v); rect(x, y + h - t, w, t, v); rect(x, y, t, h, v); rect(x + w - t, y, t, h, v); }
function line(x0, y0, x1, y1, v = 1, t = 1) { x0 = Math.round(x0); y0 = Math.round(y0); x1 = Math.round(x1); y1 = Math.round(y1); const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1; let e = dx + dy; for (;;) { if (t === 1) px(x0, y0, v); else rect(x0 - ((t - 1) >> 1), y0 - ((t - 1) >> 1), t, t, v); if (x0 === x1 && y0 === y1) break; const e2 = 2 * e; if (e2 >= dy) { e += dy; x0 += sx; } if (e2 <= dx) { e += dx; y0 += sy; } } }
function path(pts, closed = false, v = 1, t = 1) { for (let i = 0; i + 1 < pts.length; i++) line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], v, t); if (closed) line(pts[pts.length - 1][0], pts[pts.length - 1][1], pts[0][0], pts[0][1], v, t); }
function poly(pts, v = 1) { let y0 = 1e9, y1 = -1e9; for (const p of pts) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); } for (let y = Math.floor(y0); y <= Math.ceil(y1); y++) { const xs = [], yc = y + 0.5; for (let i = 0; i < pts.length; i++) { const a = pts[i], b = pts[(i + 1) % pts.length]; if ((a[1] <= yc && b[1] > yc) || (b[1] <= yc && a[1] > yc)) xs.push(a[0] + (yc - a[1]) / (b[1] - a[1]) * (b[0] - a[0])); } xs.sort((a, b) => a - b); for (let i = 0; i + 1 < xs.length; i += 2) for (let x = Math.ceil(xs[i] - 0.5); x <= Math.floor(xs[i + 1] - 0.5); x++) px(x, y, v); } }
function shape(pts, fill, outline = 1, t = 1) { if (fill !== null && fill !== undefined) poly(pts, fill); if (outline !== null) path(pts, true, outline, t); }
function oval(cx, cy, rx, ry, v = 1) { for (let dy = -ry; dy <= ry; dy++) { const hw = Math.round(rx * Math.sqrt(Math.max(0, 1 - (dy * dy) / (ry * ry + ry)))); for (let x = cx - hw; x <= cx + hw; x++) px(x, cy + dy, v); } }
function ring(cx, cy, rx, ry, v = 1) { const inside = (x, y, a, b) => (x * x) / (a * a + a) + (y * y) / (b * b + b) <= 1; for (let dy = -ry; dy <= ry; dy++) for (let dx = -rx; dx <= rx; dx++) if (inside(dx, dy, rx, ry) && !(inside(dx - 1, dy, rx, ry) && inside(dx + 1, dy, rx, ry) && inside(dx, dy - 1, rx, ry) && inside(dx, dy + 1, rx, ry))) px(cx + dx, cy + dy, v); }
function rrect(x, y, w, h, r, fill, outline = 1) { const c = (i, j) => { const ax = i < x + r ? x + r : i >= x + w - r ? x + w - r - 1 : i, ay = j < y + r ? y + r : j >= y + h - r ? y + h - r - 1 : j; return (i - ax) * (i - ax) + (j - ay) * (j - ay) <= r * r + r * 0.5; }; for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) if (c(i, j)) { const edge = !(c(i - 1, j) && c(i + 1, j) && c(i, j - 1) && c(i, j + 1)); if (edge && outline !== null) px(i, j, outline); else if (fill !== null && fill !== undefined) px(i, j, fill); } }

// ---- letters: the Mac's own Chicago-style face (Krungthep), snapped to whole dots.
// Every letter is drawn alone on whole dots, so the same letter always has the same shape and weight.
const FONT = 'Krungthep', _tc = document.createElement('canvas').getContext('2d', { willReadFrequently: true }), _cache = new Map();
function glyph(ch, size, font) { const key = font + '|' + size + '|' + ch; let g = _cache.get(key); if (g) return g; _tc.font = `${size}px ${font}`; const adv = ch === ' ' ? Math.round(size / 3) : Math.max(1, Math.round(_tc.measureText(ch).width)), w = adv + Math.ceil(size / 2) + 4, h = Math.ceil(size * 1.6) + 4, base = Math.round(size * 1.15) + 2; _tc.canvas.width = w; _tc.canvas.height = h; _tc.font = `${size}px ${font}`; _tc.textBaseline = 'alphabetic'; _tc.fillStyle = '#000'; _tc.fillText(ch, 2, base); const d = _tc.getImageData(0, 0, w, h).data, bits = []; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] >= 118) bits.push([x - 2, y - base]); g = { adv, bits }; _cache.set(key, g); return g; }
function measure(str, size = 12, font = FONT) { let w = 0; for (const ch of str) w += glyph(ch, size, font).adv; return w; }
function text(str, x, y, o = {}) { const size = o.size || 12, font = o.font || FONT, v = o.v === undefined ? 1 : o.v, w = measure(str, size, font); if (o.align === 'center') x -= w >> 1; else if (o.align === 'right') x -= w; for (const ch of str) { const g = glyph(ch, size, font); for (const [i, j] of g.bits) px(x + i, y + j, v); x += g.adv; } return w; } // y is the baseline
function fit(str, maxw, size = 12, font = FONT) { if (measure(str, size, font) <= maxw) return str; let t = str; while (t.length > 1 && measure(t + '...', size, font) > maxw) t = t.slice(0, -1); return t.trimEnd() + '...'; }
function wrap(str, maxw, size = 12, maxLines = 99, font = FONT) { const out = []; let cur = ''; for (const w of str.split(' ')) { const t = cur ? cur + ' ' + w : w; if (measure(t, size, font) <= maxw) cur = t; else { out.push(cur); cur = w; } } if (cur) out.push(cur); if (out.length > maxLines) { const rest = out.slice(maxLines - 1).join(' '); out.length = maxLines - 1; out.push(fit(rest, maxw, size, font)); } return out; }

// ---- to the screen: every dot becomes 2 x 2 real dots
function show() { const c = document.createElement('canvas'); c.width = W * 2; c.height = H * 2; const g = c.getContext('2d'), im = g.createImageData(W * 2, H * 2), d = new Uint32Array(im.data.buffer); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const v = G[y * W + x] ? 0xff000000 : 0xffffffff, i = (y * 2) * W * 2 + x * 2; d[i] = d[i + 1] = d[i + W * 2] = d[i + W * 2 + 1] = v; } g.putImageData(im, 0, 0); document.body.appendChild(c); }
