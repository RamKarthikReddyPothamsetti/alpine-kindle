// Idea 3: he does not open an app, he goes into the room. The room grows until it is the page; the first page of Books is that room: the book he reads, and his books on the boards.
const B = require('./base.js'), INS = require('../../round2/src/insides.js'), { P, draw, page, snap, thing, put, film, still, pen, lines, shape, rect, oval, hatch, fill, disc, write, man, BOX, W, H, OUT } = B, cp = require('child_process'), path = require('path');
const FONTS = path.join(__dirname, '../../../../third_party/inkwell-1.2.0/fonts/'), FACE = { text: 'Inter-Regular', bold: 'Inter-SemiBold' };
const letters = list => cp.execFileSync(path.join(__dirname, '../../work/type'), { input: list.map(([t, x, y, size, face = 'text', al = 'l']) => [FONTS + FACE[face] + '.ttf', size, x, y, al, t].join('|')).join('\n') + '\n', maxBuffer: 1e7 });
const type = (list, v = 1) => { const m = letters(list), g = P.grid; for (let i = 0; i < m.length; i++) if (m[i]) { if (v) for (let b = -5; b <= 5; b++) for (let a = -5; a <= 5; a++) if (B.PAPER[i + b * W + a] && !m[i + b * W + a]) g[i + b * W + a] = 0; } for (let i = 0; i < m.length; i++) if (m[i]) g[i] = v; };
// Letters that stand on their side, read from below to above, as on the back of a book: middle at cx, from the bottom y up.
const upright = (rows, cx, y, size, v) => { const m = letters(rows.map((t, i) => [t, 20, 100 + i * (size + 8), size, 'bold'])), g = P.grid, n = rows.length, mid = 100 + (n - 1) * (size + 8) / 2 - size * .36; for (let j = 0; j < 100 + n * (size + 8) + 20; j++) for (let i = 0; i < 700; i++) if (m[j * W + i]) { const X = Math.round(cx + j - mid), Y = Math.round(y - (i - 20)); if (Y > 0 && Y < H) g[Y * W + X] = v; } };
// The book on the board: x, y its lower left corner. done: how much of it he has read, as a ribbon that hangs out of the top.
const book = ([rows, w, h, dark, done], x, y, up = 0) => { y -= up; shape([[x, y - h], [x + w, y - h - 2], [x + w + 1, y], [x + 1, y]], { w: 5, f: dark ? 1 : 0 }); const v = dark ? 0 : 1; lines([[x + 8, y - h + 24], [x + w - 8, y - h + 23]], { w: 3, v }); lines([[x + 8, y - 24], [x + w - 8, y - 25]], { w: 3, v }); upright(rows, x + w / 2, y - 44, 27, v); if (done) { const l = 14 + 30 * done; shape([[x + w - 26, y - h - l], [x + w - 12, y - h - l - 1], [x + w - 12, y - h + 2], [x + w - 26, y - h + 2]], { w: 3, f: 1 }); } };
const ONE = [[['The Design of', 'Everyday Things'], 100, 316, 1, .8], [['Operating Systems'], 78, 348, 0, .2], [['Attention Is All', 'You Need'], 92, 282, 0, 1], [['Calvin and Hobbes'], 74, 330, 1, .05], [['Claude Code'], 66, 262, 0, 0], [['Deep Work'], 80, 300, 0, .4], [['Crime and', 'Punishment'], 104, 342, 1, 0]];
const TWO = [[['Three Easy Pieces'], 82, 330, 0, 0], [['Sapiens'], 88, 288, 1, .5], [['The Little Prince'], 70, 306, 0, 1], [['How Music Works'], 90, 344, 0, 0], [['Meditations'], 72, 270, 1, 0], [['Zero to One'], 76, 318, 0, .3]];
function reader(o = {}) { const k = 2.15, x = 250, f = 610; P.reseed(18); P.zoom(k, x, f); // the chair of the room, bigger
  shape([[-44, -118], [-22, -124], [-10, -52], [46, -52], [50, -14], [-34, -12]], { sharp: 1, w: 5, h: { gap: 9, w: 1.8 } }); lines([[-26, -12], [-28, -1]], { w: 5 }); lines([[42, -12], [44, -1]], { w: 5 });
  man(0, -54, 34, { lean: -.22, ll: [1.4, .25], lr: [1.5, .1], al: [.5, 1.9], ar: [.7 + (o.arm || 0), 2 + (o.arm || 0)], tilt: -.25 }, { kind: 'hatch', eyes: 0 }); shape([[18, -92], [42, -100], [48, -76], [24, -68]], { w: 3.6 });
  if (o.leaf) { const t = o.leaf * Math.PI / 5, dx = 26 * Math.cos(t), l = 9 * Math.sin(t); shape([[42, -100], [42 + dx, -103 - l], [48 + dx, -79 - l], [48, -76]], { w: 3 }); } P.zoom(); }
function room(o = {}) { P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); P.reseed(11); P.bar(); write('9:41', W / 2, 29, 1.5, { align: 'center' });
  pen([[96, 112], [58, 146], [58, 146], [98, 178]], { w: 7 }); pen([[60, 146], [134, 143]], { w: 7 }); write('Books', 172, 172, 4.2); lines([[0, 216], [400, 214], [W, 216]], { w: 5.5 });
  // a lamp, the reader, the book in his hands
  P.reseed(14); lines([[96, 606], [96, 330]], { w: 6 }); shape([[58, 392], [134, 390], [118, 322], [74, 322]], { w: 5.5, f: 1 }); lines([[62, 608], [130, 607]], { w: 7 }); for (const [a, b, c, d] of [[62, 412, 48, 440], [96, 414, 96, 444], [130, 410, 146, 438]]) lines([[a, b], [c, d]], { w: 3.4 });
  reader(o); type([['Reading now', 470, 322, 27], ['Alice in Wonderland', 470, 380, 44, 'bold'], ['Page 33 of 78', 470, 432, 29]]); lines([[472, 466], [1000, 465]], { w: 2.6 }); lines([[472, 466], [472 + 528 * .42, 465.6]], { w: 9 }); disc(472 + 528 * .42, 465.6, 10);
  P.reseed(16); shape([[470, 508], [716, 505], [714, 582], [473, 580]], { w: 5, f: o.on ? 1 : 0 }); write('Read on', 594, 558, 2.4, { align: 'center', v: o.on ? 0 : 1 });
  lines([[0, 612], [500, 610], [W, 612]], { w: 5.5 });
  // two boards; what does not fit is one swipe further down
  for (const [list, y, s] of [[ONE, 1010, 200], [TWO, 1406, 300]]) { let x = 74; list.forEach((b, i) => { P.reseed(s + i * 7); book(b, x, y - 4, o.pull && o.pull[0] === b ? o.pull[1] : 0); x += b[1] + (i === 4 ? 30 : 6); }); P.reseed(s + 90); shape([[40, y], [1032, y - 1], [1032, y + 20], [40, y + 21]], { w: 5 }); hatch([[40, y], [1032, y], [1032, y + 20], [40, y + 20]], { gap: 26, w: 2 }); }
  return snap(); }
module.exports = { type, letters, upright, room };
if (require.main !== module) return;
const HOUSE = page(), [bx, by, bw, bh] = BOX.Books, L = [[HOUSE, 6]];
// Going in: the house is drawn again, bigger each time, around the room.
const press = (() => { P.put(HOUSE); P.reseed(9); const g = P.grid; for (let j = by + bh + 6; j < by + bh + 44; j++) for (let i = bx + 8; i < bx + bw - 6; i++) g[j * W + i] ^= 1; return snap(); })(); L.push(press);
for (const t of [.3, .66, 1]) { const k = Math.pow(2.15 / .88, t), cx = 303, cy = by + bh, X = cx + (250 - cx) * t, Y = cy + (612 - cy) * t; // the chair lands where it stands on the page
  L.push(B.grow(HOUSE, k, [cx, cy], [X, Y])); }
const R = room(); L.push([R, 8]); for (const leaf of [1, 2, 3, 4]) L.push(room({ leaf, arm: leaf < 3 ? .12 * leaf : 0 })); L.push([R, 5]);
for (const u of [22, 54, 54, 54]) L.push(room({ pull: [ONE[1], u] })); L.push([R, 6]); film('3-room', L); still('3-room-a', L[3]); still('3-room-b', R);
