// A day of the house: rest, falling asleep, night, waking up with every movement within 10 seconds, still, then single pieces now and then. 6 pictures a second, as on the Kindle.
// node clip.js -> out/day.mp4, out/story.png, ../work/day.ink (for ../kindle/play.c) and ../work/day.ink.raw (every picture, for the test)
const { P, draw, NIGHT } = require('./life.js'), { fs, cp, path } = P, fps = 6, WORK = path.join(__dirname, '../../work/'), S = [], say = [];
const add = (o, n = 1, flash = 0) => { for (let i = 0; i < n; i++) S.push({ o, flash: flash && !i }); }, part = t => say.push([S.length, t]);
const { MOVE, HOME, window } = require('./moves.js');
part('rest'); add({}, 6);
part('falling asleep'); const D1 = ['Files', 'Settings'], D2 = [...D1, 'Notes', 'Terminal'], D3 = [...D2, 'Web', 'AI'];
add({ parts: [9, 9, 9], fall: [0, 0, -30] }); add({ parts: [5, 3, 0], dark: D1 }); add({ parts: [4, 2, 0], dark: D1 }); add({ parts: [3, 1, 0], dark: D2 }); add({ parts: [2, 0, 0], dark: D2, pile: 'planks' }); add({ parts: [1, 0, 0], dark: D3, pile: 'planks' }); add(NIGHT, 1, 1);
part('asleep'); add(NIGHT, 11);
part('waking up'); const w = window(HOME); if (w.length > 60) throw Error('longer than 10 seconds: ' + w.length); w.forEach((o, i) => add(o, 1, !i));
part('still'); add({}, 18);
// Nobody touches it: now and then one piece moves, never the same twice in a row. On the Kindle a pause is 20 to 40 s; here 2.5 s, to see it.
for (const n of ['gears', 'sleeper', 'runner', 'screen']) { part('alone: ' + n); for (const o of MOVE[n]) add(o); add({}, 15); }

const W = 1072, H = 1448, pack = [], raw = fs.openSync(WORK + 'day.ink.raw', 'w'); let last = null, most = 0, many = 0, big = 0;
const bits = (g, x, y, w, h) => { const o = Buffer.alloc(w / 8 * h); for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (g[(y + j) * W + x + i]) o[j * w / 8 + (i >> 3)] |= 128 >> (i & 7); return o; };
// What changed, as a few boxes that do not touch each other.
function boxes(a, b) { let L = []; for (let y = 0; y < H; y += 8) for (let x = 0; x < W; x += 8) { let d = 0; for (let j = y; j < y + 8 && !d; j++) for (let i = x; i < x + 8; i++) if (a[j * W + i] !== b[j * W + i]) { d = 1; break; } if (d) { const l = L[L.length - 1]; if (l && l[1] === y && l[0] + l[2] >= x - 16) l[2] = x + 8 - l[0]; else L.push([x, y, 8, 8]); } }
  for (let again = 1; again;) { again = 0; for (let i = 0; i < L.length; i++) for (let j = L.length - 1; j > i; j--) { const p = L[i], q = L[j], m = 16; if (p[0] - m < q[0] + q[2] && q[0] - m < p[0] + p[2] && p[1] - m < q[1] + q[3] && q[1] - m < p[1] + p[3]) { const x = Math.min(p[0], q[0]), y = Math.min(p[1], q[1]); L[i] = [x, y, Math.max(p[0] + p[2], q[0] + q[2]) - x, Math.max(p[1] + p[3], q[1] + q[3]) - y]; L.splice(j, 1); again = 1; } } } return L; }
const seen = new Map(), story = []; S.forEach(({ o, flash }, n) => {
  let pic = seen.get(o); if (!pic) { draw(o); pic = { g: Uint8Array.from(P.grid), grey: P.grey() }; seen.clear(); seen.set(o, pic); }
  const full = !last || flash, list = full ? [[0, 0, W, H]] : boxes(last, pic.g), head = Buffer.alloc(2); head.writeUInt16LE(full && n ? 0xFFFF : list.length); pack.push(head); for (const b of list) { const c = Buffer.alloc(8); b.forEach((v, i) => c.writeUInt16LE(v, i * 2)); pack.push(c, bits(pic.g, ...b)); if (!full) big = Math.max(big, b[2] * b[3]); }
  if (!full) { many = Math.max(many, list.length); if (!o.night) { let d = 0; for (let i = 0; i < last.length; i++) d += last[i] !== pic.g[i]; most = Math.max(most, d); } } last = pic.g; fs.writeSync(raw, pic.grey); });
fs.closeSync(raw); const h = Buffer.from('INK1\0\0\0\0'); h.writeUInt16LE(fps, 4); h.writeUInt16LE(S.length, 6); fs.writeFileSync(WORK + 'day.ink', Buffer.concat([h, ...pack]));
const ff = a => cp.execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', W + 'x' + H, '-r', '' + fps, '-i', WORK + 'day.ink.raw', ...a]);
ff(['-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', '-r', '24', P.dir + 'day.mp4']);
console.log(S.length, 'pictures,', (S.length / fps).toFixed(1), 's; boxes in one picture at most', many, '; largest box', (big / (W * H) * 100).toFixed(0), '% ; dots that change by day at most', (most / (W * H) * 100).toFixed(1), '%'); console.log(say.map(([n, t]) => n + ' ' + t).join(', '));
