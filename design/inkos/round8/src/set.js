// What the six IDEA folders share: the empty rooms, normal letters, the title line, the film. The house is ../../round2/src/life.js, unchanged; arms and cut-outs come from base.js.
const B = require('./base.js'), { P, W, H, PAPER, BOX, snap, page, pen, lines, write } = B, fs = require('fs'), path = require('path'), cp = require('child_process');
const DATE = 'Friday 25 December', HOME = page({ date: DATE }), BARE = page({ date: DATE, people: 0 }); // the house, and the house with nobody in it

// Puts one part of the picture g onto the page.
function paste(g, [x, y, w, h]) {
  for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) P.grid[j * W + i] = g[j * W + i];
}
// His finger is on a name: black and white change places.
function press([x, y, w, h]) {
  for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) P.grid[j * W + i] ^= 1;
}
const label = name => { const [x, y, w, h] = BOX[name]; return [x + 8, y + h + 6, w - 16, 38]; };
// Draws something of which only the part above the line y may be seen: somebody who climbs out of it.
function above(y, f) {
  const g = snap(); f();
  P.grid.set(g.subarray(y * W), y * W);
}
// Normal letters: [text, x, y, size, 'bold' or 'text', align]. The squares keep 7 dots away from them.
function type(list, v = 1) {
  const say = list.map(([t, x, y, size, face, al = 'l']) => [face === 'bold' ? 'HelveticaNeue-Bold' : 'HelveticaNeue', size, x, y, al, t].join('|')).join('\n') + '\n';
  const m = cp.execFileSync(path.join(__dirname, '../work/type'), { input: say, maxBuffer: 1e7 }), g = P.grid;
  if (v) for (let i = 0; i < m.length; i++) if (m[i]) for (let b = -7; b <= 7; b++) for (let a = -7; a <= 7; a++) { const k = i + b * W + a; if (PAPER[k]) g[k] = 0; }
  for (let i = 0; i < m.length; i++) if (m[i]) g[i] = v;
}
// The first page of an app: squares, bar, back, the name, the line under it.
function start(name) {
  P.put(PAPER); P.reseed(11); P.bar(); write('9:41', W / 2, 29, 1.5, { align: 'center' });
  pen([[96, 112], [58, 146], [58, 146], [98, 178]], { w: 7 }); pen([[60, 146], [134, 143]], { w: 7 });
  write(name, 172, 172, 4.2); lines([[0, 216], [400, 214], [W, 216]], { w: 5.5 });
}
// How much moves from one picture to the next: the squares of 16 x 16 dots in which anything changes, in percent of the page.
function moved(a, b) {
  const hit = new Set();
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) hit.add((Math.floor(i / W) >> 4) * 100 + (i % W >> 4));
  return hit.size * 256 / (W * H) * 100;
}
const ffmpeg = (args, input) => cp.execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', ...args], { input, maxBuffer: 1e9 });
// All pictures of a list small on one sheet, as grey: the overview, and a film to look through.
function sheet(file, list, cols, k) {
  const w = Math.floor(W / k), h = Math.floor(H / k), gap = 12, SW = cols * (w + gap) + gap, SH = Math.ceil(list.length / cols) * (h + gap) + gap, o = Buffer.alloc(SW * SH, 128);
  list.forEach((g, n) => {
    const X = gap + n % cols * (w + gap), Y = gap + Math.floor(n / cols) * (h + gap);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let s = 0; for (let b = 0; b < k; b++) for (let a = 0; a < k; a++) s += g[(y * k + b) * W + x * k + a]; o[(Y + y) * SW + X + x] = 255 - 255 * s / (k * k); }
  });
  ffmpeg(['-s', SW + 'x' + SH, '-i', '-', '-frames:v', '1', file], o);
}
// One idea: its film (pictures, or [picture, how many times], 6 a second as on the Kindle) and its stills.
function idea(folder, film, stills) {
  const dir = path.join(__dirname, '..', folder), work = path.join(__dirname, '../work'), list = film.map(q => Array.isArray(q) ? q : [q, 1]);
  fs.mkdirSync(dir, { recursive: true });
  const all = list.flatMap(([g, n]) => Array(n).fill(P.grey(g)));
  ffmpeg(['-s', W + 'x' + H, '-r', '6', '-i', '-', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', path.join(dir, 'film.mp4')], Buffer.concat(all));
  stills.forEach((g, i) => { P.put(g); P.png(path.join(dir, `picture-${i + 1}.png`)); });
  sheet(path.join(work, folder + '.png'), list.map(q => q[0]), 8, 4);
  const box = list.slice(1).map(([g], i) => moved(list[i][0], g));
  console.log(folder, all.length, 'pictures,', (all.length / 6).toFixed(1), 's; moves, % of the page:', box.map(v => v.toFixed(1)).join(' '));
}
module.exports = { ...B, get grid() { return P.grid; }, HOME, BARE, DATE, paste, press, label, above, type, start, sheet, idea };
