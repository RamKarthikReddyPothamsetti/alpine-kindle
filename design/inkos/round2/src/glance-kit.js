// The sheet from the top left (his, 21 Dec 2026): a template for Dining Table updates and a little trending news. node glance-kit.js DIR -> DIR/glance.bit, DIR/glance.png
const P = require('./pen.js'), { W, H, pen, lines, shape, rect, oval, disc, write } = P, fs = require('fs'), dir = process.argv[2] || P.work, ROWS = 640;
const empty = (x, y, to) => { for (let i = x; i < to; i += 22) lines([[i, y], [Math.min(i + 9, to), y]], { w: 2.6 }); }; // where a line of text will stand
P.clear(); P.reseed(2100);
// the dining table: a cloth over it, a dish under its cover, steam, a plate on each side
shape([[66, 236], [398, 232], [404, 252], [62, 256]], { w: 5 });
for (const x of [104, 356]) lines([[x, 256], [x + (x < 200 ? -8 : 8), 306]], { w: 6 });
pen([[86, 256], [112, 272], [140, 257], [170, 274], [200, 257], [232, 274], [264, 257], [296, 273], [326, 256], [352, 271], [380, 255]], { w: 3.4 });
pen([[162, 222], [166, 176], [196, 142], [234, 131], [272, 142], [301, 175], [306, 221]], { w: 5 }); lines([[146, 225], [322, 223]], { w: 6 }); disc(234, 120, 7);
pen([[186, 192], [194, 172], [210, 158]], { w: 3 });
for (const [x, y] of [[206, 100], [236, 92], [266, 100]]) pen([[x, y], [x - 8, y - 14], [x + 6, y - 28], [x - 2, y - 42]], { w: 3 });
for (const x of [104, 360]) { lines([[x - 26, 228], [x + 26, 227]], { w: 5 }); }
write('Dining table', 460, 108, 2.3); [158, 208, 258].forEach((y, i) => { disc(472, y - 5, 4); empty(496, y, i === 2 ? 850 : 1000); });
pen([[56, 344], [400, 341], [720, 345], [1016, 342]], { w: 2.6 });
// the newspaper
shape([[112, 398], [330, 390], [340, 566], [120, 574]], { w: 5 }); pen([[330, 398], [356, 402], [364, 556], [341, 566]], { w: 4 });
write('NEWS', 226, 440, 1.7, { align: 'center' }); lines([[134, 456], [318, 450]], { w: 4 });
rect(138, 474, 76, 62, { w: 4 }); pen([[142, 530], [164, 502], [180, 518], [196, 494], [212, 526]], { w: 3 });
for (const [i, y] of [476, 494, 512, 530].entries()) lines([[232, y], [i === 3 ? 290 : 318, y - 2]], { w: 3 });
write('Trending', 460, 438, 2.3); [488, 538].forEach((y, i) => { disc(472, y - 5, 4); empty(496, y, i ? 850 : 1000); });
// the sheet's lower edge
pen([[-6, 626], [300, 623], [700, 627], [W + 6, 624]], { w: 6 });
const g = P.grid, out = Buffer.alloc(ROWS * W / 8); let ink = 0; for (let y = 0; y < ROWS; y++) for (let x = 0; x < W; x++) if (g[y * W + x] === 1) out[y * (W / 8) + (x >> 3)] |= 128 >> (x & 7), ink++;
fs.writeFileSync(dir + '/glance.bit', out); P.png(dir + '/glance.png'); console.log(ROWS, 'rows, ink', (ink / ROWS / W).toFixed(3));
