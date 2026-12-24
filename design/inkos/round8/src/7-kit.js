// What the rooms 7 to 10 share: the head of a page, a button, a board, and the way in from Home.
const B = require('./base.js'), { type } = require('./3-room.js'), { P, page, snap, grow, pen, lines, shape, hatch, write, BOX, W } = B;
const HOUSE = page();
// An empty page with the arrow, its name and the line.
function head(name) {
  P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); P.reseed(11); P.bar(); write('9:41', W / 2, 29, 1.5, { align: 'center' });
  pen([[96, 112], [58, 146], [58, 146], [98, 178]], { w: 7 }); pen([[60, 146], [134, 143]], { w: 7 });
  write(name, 172, 172, 4.2); lines([[0, 216], [400, 214], [W, 216]], { w: 5.5 });
}
const floor = y => lines([[0, y + 2], [500, y], [W, y + 2]], { w: 5.5 });
const board = (y, s) => { P.reseed(s); shape([[40, y], [1032, y - 1], [1032, y + 20], [40, y + 21]], { w: 5 }); hatch([[40, y], [1032, y], [1032, y + 20], [40, y + 20]], { gap: 26, w: 2 }); };
// The button that finds a thing by its name, at the top of the page.
function find(on) {
  P.reseed(31); const v = on ? 0 : 1; shape([[806, 109], [1016, 106], [1014, 184], [809, 182]], { w: 5, f: on ? 1 : 0 });
  P.ring(852, 140, 17).forEach((q, i, a) => lines([q, a[(i + 1) % a.length]], { w: 4.5, v, wob: .4 })); lines([[865, 153], [880, 168]], { w: 7, v });
  write('Find', 900, 160, 2.3, { v });
}
// Where the house draws a room of the top or the lowest floor: its 0,0 on the page.
const origin = n => { const [x, y, w, h] = BOX[n]; return [x + w / 2 - 160, y + h - 2]; };
// Going in: the name is tapped, then the house grows until the dot from (on Home) lies at to, k times as big.
function enter(n, k, to, from = origin(n)) {
  const [x, y, w, h] = BOX[n], g = Uint8Array.from(HOUSE);
  for (let j = y + h + 6; j < y + h + 44; j++) for (let i = x + 8; i < x + w - 6; i++) g[j * W + i] ^= 1;
  return [[HOUSE, 6], g, ...[.3, .66, 1].map(t => grow(HOUSE, Math.pow(k, t), from, from.map((q, i) => q + (to[i] - q) * t)))];
}
module.exports = { ...B, get grid() { return P.grid; }, HOUSE, type, head, floor, board, find, enter, origin, snap };
