// Idea 7: Files is the room with the cabinet. The newest files stand open on the board, what the computer sent today is a parcel; a folder is a drawer or a box.
const K = require('./7-kit.js'), { INS, P, snap, type, head, floor, board, find, enter, film, still, pen, lines, shape, rect, oval, W } = { ...K, INS: require('../../round2/src/insides.js') };
const Z = 2.9, X = -22, F = 1400, at = (a, b) => [X + Z * a, F + Z * b], box = (a, b, w, h, o) => rect(...at(a, b), w * Z, h * Z, o);
const NEW = [['todo.txt', 'today, 9:15'], ['lecture-12.pdf', 'today, 8:02'], ['cat.png', 'yesterday']];
const CARDS = [['budget.txt', '3 Dec'], ['campus-map.pdf', '18 Nov'], ['essay-draft.txt', '12 Dec'], ['exam-dates.txt', '9 Dec'], ['lecture-11.pdf', '13 Dec'], ['lecture-12.pdf', 'today'], ['library-card.pdf', '2 Nov'], ['recipes.txt', '30 Nov'], ['timetable.pdf', '4 Nov'], ['todo.txt', 'today']];
// What stands on a sheet, under its name: a list, a page with a figure, a picture.
const INSIDE = [
  (x, y) => { for (const [i, w] of [[0, 96], [1, 118], [2, 74]]) { rect(x + 22, y + i * 42, 20, 20, { w: 3 }); lines([[x + 58, y + 12 + i * 42], [x + 58 + w, y + 11 + i * 42]], { w: 3 }); } lines([[x + 26, y + 8], [x + 32, y + 16], [x + 46, y - 6]], { w: 4 }); },
  (x, y) => { for (const [i, w] of [[0, 154], [1, 140], [4, 150], [5, 104]]) lines([[x + 24, y + i * 24], [x + 24 + w, y - 1 + i * 24]], { w: 3 }); lines([[x + 40, y + 48], [x + 40, y + 78], [x + 160, y + 78]], { w: 3 }); lines([[x + 48, y + 72], [x + 90, y + 58], [x + 150, y + 44]], { w: 4 }); },
  (x, y) => { oval(x + 102, y + 66, 46, 40, { w: 4.5 }); for (const d of [-1, 1]) { shape([[x + 102 + d * 40, y + 46], [x + 102 + d * 38, y - 2], [x + 102 + d * 12, y + 28]], { w: 4.5 }); P.disc(x + 102 + d * 17, y + 60, 4.5); lines([[x + 102 + d * 32, y + 78], [x + 102 + d * 66, y + 74 ]], { w: 2.6 }); } lines([[x + 95, y + 78], [x + 102, y + 84], [x + 109, y + 78]], { w: 3 }); },
];
function parcel(x, y, up = 0) {
  y -= up; P.reseed(41); shape([[x, y - 188], [x + 270, y - 191], [x + 272, y], [x + 2, y]], { w: 6 });
  lines([[x + 62, y - 188], [x + 63, y - 2]], { w: 4 }); lines([[x + 3, y - 150], [x + 270, y - 152]], { w: 4 }); // the string and its knot
  P.disc(x + 62, y - 151, 8); for (const [a, b] of [[30, -26], [36, 14]]) lines([[x + 62, y - 151], [x + 62 + a, y - 151 + b]], { w: 4 });
  shape([[x + 16, y - 120], [x + 255, y - 122], [x + 256, y - 24], [x + 17, y - 23]], { w: 3.6 });
  return [['From the computer', x + 136, y - 82, 23, 'bold', 'c'], ['today, 3 files', x + 136, y - 44, 23, 'text', 'c']];
}
// The cabinet and the boxes, as they stand on Home. pull: how far the drawer of the documents comes out.
function cabinet(pull = 0) {
  P.reseed(50); box(34, -166, 92, 162, { w: 7 }); for (const y of [-158, -54]) box(42, y, 76, 44, { w: 5 }); lines([at(68, -20), at(92, -20)], { w: 9 });
  const s = 1 + pull * .05, o = (a, b) => at(101 + (a - 101) * s + pull * 5, -128 + (b + 128) * s); // it grows down and to the right, so that no name is covered
  for (const i of [0, 1, 2]) shape([o(62 + i * 18, -124 - i * 2), o(100 + i * 18, -126 - i * 2), o(100 + i * 18, -96), o(62 + i * 18, -96)], { w: 4.5 });
  shape([o(54, -102), o(148, -104), o(148, -58), o(54, -58)], { w: 6.5 }); lines([o(88, -68), o(114, -68)], { w: 9 });
  P.reseed(60); for (const [a, b, w, h] of [[206, -54, 84, 50], [216, -102, 66, 48]]) { box(a, b, w, h, { w: 6.5 }); lines([at(a, b + 11), at(a + w, b + 11)], { w: 4 }); box(a + 5, b + 18, w - 10, 19, { w: 4 }); }
  const name = (t, a, b) => [t, ...at(a, b).map(Math.round), 27, 'bold', 'c'];
  return [name('Saved Web', 80, -139), name('Documents', ...(q => [(q[0] - X) / Z, (q[1] - F) / Z])(o(101, -82))), name('Notes', 80, -33), name('Screenshots', 248, -23.5), name('Sketches', 249, -71.5)];
}
function room(o = {}) {
  head('Files'); find(); board(690, 40); const say = parcel(66, 687, o.up); say.push(['Newest', 372, 352, 27]);
  NEW.forEach(([t, d], i) => { const x = 372 + i * 218, k = [-3, 2, -2][i]; P.reseed(70 + i * 9); shape([[x, 386 + k], [x + 204, 386 - k], [x + 204, 687], [x, 687]], { w: 5 }); INSIDE[i](x, 474); say.push([t, x + 18, 432, 25, 'bold'], [d, x + 18, 666, 22]); });
  say.push(...cabinet(o.pull)); P.reseed(80); floor(F - 10); P.reseed(90); P.zoom(1.7, 926, F - 72); INS.THING.bin(0, 0); P.zoom(); say.push(['Trash', 926, F - 152, 27, 'bold', 'c']);
  type(say); return snap();
}
// A drawer from the front: its files stand in it one behind the other from A to Z, every name in sight.
function drawer(o = {}) {
  head('Documents'); find(); const say = [];
  P.reseed(100); for (const [a, b] of [[104, 34], [968, 1038]]) lines([[a, 292], [b, 1236]], { w: 5 });
  CARDS.forEach(([t, d], i) => { const x = 122 - i * 7, r = W - x, y = 270 + i * 92 - (o.pull && o.pull[0] === i ? o.pull[1] : 0); P.reseed(110 + i * 7); shape([[x, y + 14], [x + 14, y], [r - 14, y - 1], [r, y + 13], [r, y + 140], [x, y + 140]], { w: 5 }); say.push([[t, x + 32, y + 62, 34, 'bold'], [d, r - 32, y + 60, 26, 'text', 'r']]); });
  P.reseed(190); shape([[34, 1204], [1038, 1202], [1036, 1404], [37, 1405]], { w: 7 }); lines([[456, 1350], [616, 1349]], { w: 13 }); type([...say.flat(), ['1 to 10 of 14 files', W / 2, 1282, 29, 'text', 'c']]); return snap();
}
const R = room(), L = [...enter('Files', Z, [X, F]), [R, 8]];
for (const pull of [1, 2, 3]) L.push(room({ pull }));
const D = drawer(); L.push([D, 9]); L.push(drawer({ pull: [5, 10] }), [drawer({ pull: [5, 18] }), 7]);
film('7-files', L); still('7-files-a', R); still('7-files-b', D);
