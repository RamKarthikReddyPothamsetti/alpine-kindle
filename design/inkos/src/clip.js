// Ten seconds of Home at 8 pictures a second: the page stands still, only the people and the plane are drawn again.
const P = require('./home.js'), K = require('./parts.js'), { WHO, WAY, F1, F2 } = P, fps = +(process.env.FPS || 8), N = 10 * fps, PACK = process.env.PACK;
// Where Blot lands: [x, height above the floor]; between two that are not both on the same thing he jumps.
const A = [[-70, 0], [84, 0, 1], [134, 94], [248, 94, 1], [388, 150], [468, 150, 1], [596, 128], [684, 128, 1], [880, 150], [930, 146, 1], [1030, 0], [1160, 0]];
const B = [[1160, 0], [1040, 0, 1], [920, 130], [880, 130, 1], [700, 126], [628, 126, 1], [486, 116], [404, 112, 1], [258, 128], [140, 130, 1], [60, 0], [-80, 0]];
function at(W, d) { for (let i = 0; i < W.length - 1; i++) { const [x0, h0, j] = W[i], [x1, h1] = W[i + 1], l = Math.abs(x1 - x0); if (d <= l) { const t = d / l, hop = j ? 4 * t * (1 - t) * (34 + l * .22) : 0; return { x: x0 + (x1 - x0) * t, up: h0 + (h1 - h0) * t + hop, air: !!j }; } d -= l; } return null; }
const way = K.curve(WAY, 2), len = way.length;
P.scene({ empty: 1 }); const base = new Uint8Array(K.grid), tmp = K.work + 'home.raw', fd = K.fs.openSync(tmp, 'w'), NOTE = 'dt: 2 wait for you';
let most = 0, last = null, big = 0, count = 0; const bits = (g, x, y, w, h) => { const o = Buffer.alloc(w / 8 * h); for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (g[(y + j) * 1072 + x + i]) o[j * w / 8 + (i >> 3)] |= 128 >> (i & 7); return o; };
const pack = [], frame = g => { const list = last ? boxes(last, g) : [[0, 0, 1072, 1448]], head = Buffer.alloc(2); head.writeUInt16LE(list.length); pack.push(head); for (const [x, y, w, h] of list) { const b = Buffer.alloc(8); [x, y, w, h].forEach((v, i) => b.writeUInt16LE(v, i * 2)); pack.push(b, bits(g, x, y, w, h)); if (last) big = Math.max(big, w * h); } if (last) count = Math.max(count, list.length); };
// What changed, as a few boxes that do not touch each other.
function boxes(a, b) { let L = []; for (let y = 0; y < 1448; y += 8) for (let x = 0; x < 1072; x += 8) { let d = 0; for (let j = y; j < y + 8 && !d; j++) for (let i = x; i < x + 8; i++) if (a[j * 1072 + i] !== b[j * 1072 + i]) { d = 1; break; } if (d) L.push([x, y, 8, 8]); }
  for (let again = 1; again;) { again = 0; for (let i = 0; i < L.length; i++) for (let j = L.length - 1; j > i; j--) { const p = L[i], q = L[j], g = 16; if (p[0] - g < q[0] + q[2] && q[0] - g < p[0] + p[2] && p[1] - g < q[1] + q[3] && q[1] - g < p[1] + p[3]) { const x = Math.min(p[0], q[0]), y = Math.min(p[1], q[1]); L[i] = [x, y, Math.max(p[0] + p[2], q[0] + q[2]) - x, Math.max(p[1] + p[3], q[1] + q[3]) - y]; L.splice(j, 1); again = 1; } } } return L; }
for (let n = 0; n < N; n++) {
  const t = n / fps; K.put(base);
  const fly = (t - 4.2) / 2.6; // the plane starts when Blot is out of the picture's top row
  if (fly > 0) { const e = Math.min(1, fly), k = Math.floor(e * (len - 30)); K.reseed(400); for (let i = Math.max(0, fly > 1 ? Math.floor((fly - 1) * 2.2 * len) : 0); i < k - 20; i += 12) K.pen(way.slice(i, i + 6), { raw: 1, w: 3.4, wob: .5 });
    const a = way[Math.max(0, k - 8)], b = way[Math.min(len - 1, k + 8)]; K.reseed(500); if (fly < 1.5) K.plane(way[k][0], way[k][1], 34, Math.atan2(b[1] - a[1], b[0] - a[0])); if (fly > 1) { K.reseed(600); K.write(NOTE.slice(0, Math.ceil((fly - 1) * 2.6 * 9)), 112, 1404, 2.3); } }
  K.reseed(910); WHO.sleeper(Math.floor(t * 1.5) % 4); K.reseed(920); WHO.painter(Math.sin(t * 5)); 
  K.reseed(930); const c = (t % 5) / 5; c < .55 ? WHO.carrier(t * 1.1, 600 - c / .55 * 170) : WHO.carrier(t * 1.4, 430 + (c - .55) / .45 * 170, 1);
  K.reseed(940); WHO.pusher(t * .9, t * .35);
  const p = at(t < 5 ? A : B, (t % 5) * 290); if (p) { K.reseed(950); WHO.blot(p.x, p.air ? .28 : t * 2.1, p.up, t < 5 ? F1 : F2, t < 5 ? 1 : -1, p.air ? 2 : 1); }
  if (PACK) frame(K.grid); if (last) { let d = 0; for (let i = 0; i < last.length; i++) d += last[i] !== K.grid[i]; most = Math.max(most, d); } last = new Uint8Array(K.grid);
  if (PACK) ; else if (n === 13) K.png(K.work + 'f13.png'); else if (n === 44) K.png(K.work + 'f44.png'); else if (n === 66) K.png(K.work + 'f66.png');
  K.fs.writeSync(fd, K.grey());
}
K.fs.closeSync(fd); if (PACK) { const h = Buffer.from('INK1\0\0\0\0'); h.writeUInt16LE(fps, 4); h.writeUInt16LE(N, 6); K.fs.writeFileSync(PACK, Buffer.concat([h, ...pack])); K.fs.renameSync(tmp, PACK + '.raw'); console.log('boxes in one picture, at most', count, '; the largest covers', (big / 15522.56).toFixed(1), '% of the screen'); process.exit(); }
K.cp.execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1072x1448', '-r', '' + fps, '-i', tmp, '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', '-r', '24', K.out + 'home.mp4']); K.fs.unlinkSync(tmp);
console.log('dots that change from one picture to the next, at most:', (most / 15522.56).toFixed(2), '%');
