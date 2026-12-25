// node lower.js: every picture of the movements on the lower floors, one sheet for each room, in ../out/lower-NAME.pgm (INK_WIDE=1: the page on its side).
const { HOUSE, P, W, draw } = require('./home.js'), { LOWER } = require('./moves.js');
for (const n of process.argv[2] ? [process.argv[2]] : Object.keys(LOWER)) { const [x, y, w, h] = HOUSE.BOX[n], A = LOWER[n], cols = n === 'Video' ? 3 : 6, rows = Math.ceil(A.length / cols), g = Buffer.alloc((w + 8) * cols * (h + 8) * rows, 255);
  A.forEach((o, i) => { draw({ ...o, date: '', parts: [0, 0, 0, 0], top: null }); for (let j = 0; j < h; j++) for (let k = 0; k < w; k++) g[((i / cols | 0) * (h + 8) + j) * (w + 8) * cols + i % cols * (w + 8) + k] = P.grid[(y + j) * W + x + k] ? 0 : 255; });
  P.fs.writeFileSync(P.dir + 'lower-' + n + '.pgm', Buffer.concat([Buffer.from(`P5 ${(w + 8) * cols} ${(h + 8) * rows} 255\n`), g])); }
