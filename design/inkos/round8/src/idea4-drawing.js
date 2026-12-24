// Idea 4, DRAWING: what he draws in Sketch lives at the house. Any drawing: its ink is cut out, made small, and hops and leans as one piece.
const S = require('./set.js'), { P, W, H, draw, snap, paste, idea, reach, shoulder, PAPER, DATE, FLOOR, pen, lines, shape, disc, man, run, ROOF } = S, cp = require('child_process'), path = require('path');
const APP = cp.execFileSync('ffmpeg', ['-v', 'error', '-i', path.join(__dirname, '../../round2/out/app-sketch.png'), '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], { maxBuffer: 1e8 }).map(v => v < 128 ? 1 : 0), TOOLS = 178;
// His cat, as somebody draws with a finger: a few thick strokes.
const CAT = [
  [[330, 640], [330, 640], [318, 500], [318, 500], [392, 560], [470, 560], [470, 560], [540, 498], [540, 498], [534, 640], [520, 720], [430, 762], [346, 718], [330, 640]],
  [[372, 756], [352, 900], [356, 1050]], [[356, 1050], [404, 1052], [408, 930]], [[408, 930], [520, 944], [610, 930]], [[610, 930], [614, 1052], [668, 1050]], [[668, 1050], [676, 880], [628, 778], [510, 738]],
  [[390, 640], [391, 652]], [[472, 638], [473, 650]], [[412, 690], [432, 702], [452, 688]],
];
const TAIL = [[668, 860], [740, 850], [790, 770], [760, 690], [800, 640]];
function sketch(part) { P.put(PAPER); paste(APP, [0, 0, W, TOOLS]); CAT.forEach((s, i) => { P.reseed(860 + i); pen(s, { w: i > 5 ? 20 : 17, wob: 2 }); }); if (part) { P.reseed(880); pen(TAIL.slice(0, part + 1), { w: 17, wob: 2 }); } return snap(); }
// Any drawing as a small figure: only its ink, h dots high; a dot is black as soon as a quarter of it was, so that thin lines stay. Inside it is white.
function cut(g, h) {
  const ink = (x, y) => y > TOOLS && g[y * W + x] && !PAPER[y * W + x]; let l = W, r = 0, t = H, b = 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (ink(x, y)) { l = Math.min(l, x); r = Math.max(r, x); t = Math.min(t, y); b = Math.max(b, y); }
  const k = (b - t) / h, w = Math.ceil((r - l) / k), dots = new Uint8Array(w * h), out = new Uint8Array(w * h), n = Math.ceil(k);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let c = 0; for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) if (ink(Math.floor(l + x * k) + i, Math.floor(t + y * k) + j)) c++; dots[y * w + x] = c > n * n / 4 ? 1 : 0; }
  // what the outside cannot reach is inside
  const todo = []; for (let x = 0; x < w; x++) todo.push(x, (h - 1) * w + x); for (let y = 0; y < h; y++) todo.push(y * w, y * w + w - 1);
  while (todo.length) { const i = todo.pop(); if (out[i] || dots[i]) continue; out[i] = 1; const x = i % w; if (x) todo.push(i - 1); if (x < w - 1) todo.push(i + 1); if (i >= w) todo.push(i - w); if (i < w * (h - 1)) todo.push(i + w); }
  return { w, h, dots, out };
}
// x: its middle, y: what it stands on; lean: how far its top goes to the side; flip: it looks the other way.
function put({ w, h, dots, out }, x, y, lean = 0, flip = 0) { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (!out[j * w + i]) P.set(Math.round(x - w / 2 + (flip ? w - 1 - i : i) + lean * (h - j)), Math.round(y - h + j), dots[j * w + i]); }
const DONE = sketch(4), PET = cut(DONE, 104), F = 1436, s = 36, AT = 560;
const show = (x, y, lean, f, flip) => { draw({ date: DATE, run: () => { put(PET, x, y, lean, flip); if (f) f(); } }); return snap(); };
const walk = (x, t, d) => () => { P.reseed(890); const r = run(t); man(x, F - FLOOR(s) + r.bob * s, s, r, { d, kind: 'plain' }); };
// The hand goes along its back.
const pat = q => () => { P.reseed(890); const hip = [AT - 80, F - FLOOR(s)], sh = shoulder(hip, s, .15); man(...hip, s, { lean: .15, ar: reach(sh, [AT - 42, F - 62 - q], s), al: [-.3, -.1] }, { d: 1, kind: 'plain', eyes: 2 }); };
const hop = (x, d) => [show(x, F, -.1 * d), show(x + 22 * d, F - 24, .12 * d), show(x + 44 * d, F, 0)];
const L = [[sketch(0), 4], sketch(1), sketch(2), sketch(3), [DONE, 5], [show(AT - 132, F, 0), 4], ...hop(AT - 132, 1), ...hop(AT - 88, 1), ...hop(AT - 44, 1), [show(AT, F, 0), 3]];
for (let i = 0; i < 6; i++) L.push(show(AT, F, 0, walk(-20 + i * 80, i * .37, 1)));
for (const [q, lean] of [[0, 0], [10, .06], [0, .1], [10, .06], [0, .1], [6, 0]]) L.push([show(AT, F, lean, pat(q)), 2]);
for (let i = 0; i < 6; i++) L.push(show(AT, F, 0, walk(420 - i * 86, i * .4, -1)));
L.push([show(AT, F, 0), 8]);
idea('IDEA-4-DRAWING', L, [DONE, show(AT, F, .06, pat(4)), show(966, ROOF - 3, 0, null, 1)]);
