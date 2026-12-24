// Round 8 (25 Dec 2026): new ideas for Home and the inside. What the six share. The house itself is round2/src/life.js, unchanged.
const path = require('path'), fs = require('fs'), cp = require('child_process'), LIFE = require('../../round2/src/life.js'), { P, draw, BOX, GROUND, TOP, ROOF } = LIFE;
const { W, H, pen, lines, shape, rect, oval, ring, fill, hatch, write, man, disc, run, FLOOR } = P, OUT = path.join(__dirname, '../out/');
P.dir = OUT;
const snap = () => Uint8Array.from(P.grid), page = (o = {}) => { draw(o); return snap(); };
// The empty squared paper, to take a room out of the house and put another one in.
P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); const PAPER = snap();
const wipe = (x, y, w, h) => { const g = P.grid; for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) g[j * W + i] = PAPER[j * W + i]; };
const empty = n => { const [x, y, w, h] = BOX[n]; wipe(x + 5, y + 4, w - 9, h - 8); return [x, y + h - 2]; }; // -> where its floor begins, as ROOM counts
// What a has and b has not, as a thing that can be moved: per row the dots from its first to its last one, so that it is not transparent.
function thing(a, b, [x0, y0, w, h]) { const rows = []; for (let y = y0; y < y0 + h; y++) { let l = -1, r = -1; for (let x = x0; x < x0 + w; x++) if (a[y * W + x] !== b[y * W + x]) { if (l < 0) l = x; r = x; } if (l >= 0) rows.push([y, l, a.slice(y * W + l, y * W + r + 1)]); } return rows; }
function put(rows, dx = 0, dy = 0, top = 41) { const g = P.grid; for (const [y, l, d] of rows) { const Y = Math.round(y + dy); if (Y < top || Y >= H) continue; for (let i = 0; i < d.length; i++) { const X = Math.round(l + dx) + i; if (X >= 0 && X < W) g[Y * W + X] = d[i]; } } }
// The page k times as big, so that the dot at from lies at to. A dot is black when enough of its part is.
function grow(g, k, [fx, fy], [tx, ty]) { const o = new Uint8Array(W * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { let s = 0; for (const b of [.25, .75]) for (const a of [.25, .75]) { const X = Math.floor(fx + (x + a - tx) / k), Y = Math.floor(fy + (y + b - ty) / k); if (X >= 0 && X < W && Y >= 0 && Y < H) s += g[Y * W + X]; } o[y * W + x] = s > 1 ? 1 : 0; } return o; }
// Arms and legs that reach a point: [upper, lower] for man(). bend 1 or -1: which way the knee or elbow goes. arm: from the shoulder, else from the hips.
function reach(from, to, s, { d = 1, bend = 1, arm = 1 } = {}) { const A = s * (arm ? .48 : .6), B = s * (arm ? .5 : .6), dx = d * (to[0] - from[0]), dy = to[1] - from[1], D = Math.max(Math.abs(A - B) + .5, Math.min(Math.hypot(dx, dy), A + B - .4)), u = Math.atan2(dx, dy) + bend * Math.acos(Math.max(-1, Math.min(1, (A * A + D * D - B * B) / (2 * A * D)))), k = D / Math.max(1, Math.hypot(dx, dy)); return [u, Math.atan2(dx * k - A * Math.sin(u), dy * k - A * Math.cos(u))]; }
const shoulder = (hip, s, lean, d = 1) => [hip[0] + d * Math.sin(Math.PI - lean) * s * .8, hip[1] + Math.cos(Math.PI - lean) * s * .8];
// A film: pictures (dots, or [dots, how many times]) at 6 a second, as on the Kindle.
function film(name, list, fps = 6) { const f = path.join(OUT, name + '.raw'), fd = fs.openSync(f, 'w'); let n = 0; for (const q of list) { const [g, k] = Array.isArray(q) ? q : [q, 1]; for (let i = 0; i < k; i++, n++) fs.writeSync(fd, P.grey(g)); } fs.closeSync(fd);
  cp.execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', W + 'x' + H, '-r', '' + fps, '-i', f, '-vf', 'scale=804:1086:flags=area', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-r', '24', '-movflags', '+faststart', OUT + name + '.mp4']); fs.unlinkSync(f); console.log(name, n, 'pictures', (n / fps).toFixed(1), 's'); }
const still = (name, g) => { P.put(g); P.png(OUT + name + '.png'); };
module.exports = { ...P, get grid() { return P.grid; }, P, LIFE, draw, page, snap, wipe, empty, thing, put, grow, reach, shoulder, film, still, BOX, GROUND, TOP, ROOF, OUT, PAPER, FLOOR };
