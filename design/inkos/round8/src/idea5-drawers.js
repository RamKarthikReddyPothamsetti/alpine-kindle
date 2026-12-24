// Idea 5, DRAWERS: the first page of Files is the cabinet of that room. A folder is a drawer; a tap pulls it down, and what is in it stands there like cards in a file.
const S = require('./set.js'), { P, snap, press, start, type, idea, HOME, label, BOX, FLOOR, lines, shape, rect, oval, disc, pen, man, reach, shoulder } = S, { THING } = require('../../round2/src/insides.js');
const L0 = 70, R0 = 690, TOP = 400, D = 192, FLOOR_Y = 1400;
const FOLDERS = [['Documents', 14], ['Saved Web', 8], ['Notes', 5], ['Sketches', 3], ['Screenshots', 22]];
const CARDS = ['A field guide to e-ink', 'How paper is made', 'The snail, a short history', 'Fixing a squeaky chair', 'Bread without a machine'], CARD = 115;
// The front of a drawer: a handle, and a plate with the name on it.
function front(i, y, wide = 0) {
  P.reseed(900 + i * 11); const l = L0 + 14 - wide, r = R0 - 14 + wide;
  shape([[l, y + 7], [r, y + 5], [r - 1, y + D - 7], [l + 1, y + D - 6]], { w: 5 });
  const mid = (l + r) / 2; lines([[mid - 46, y + 146], [mid + 46, y + 145]], { w: 11 });
  shape([[l + 34, y + 28], [r - 34, y + 26], [r - 34, y + 106], [l + 35, y + 107]], { w: 3.4 });
  return [[FOLDERS[i][0], l + 58, y + 80, 38, 'bold'], [FOLDERS[i][1] + '', r - 58, y + 79, 32, 'text', 'r']];
}
// One card behind the next; only its upper strip is seen, and that carries the name.
function card(n, y) {
  P.reseed(960 + n * 7); const l = L0 + 26, r = R0 - 26, t = l + 26 + n % 3 * 170;
  shape([[l, y + 16], [t, y + 16], [t + 12, y], [t + 118, y - 1], [t + 130, y + 15], [r, y + 15], [r, y + 170], [l, y + 171]], { w: 4 });
  return [CARDS[n], l + 28, y + 78, 33, 'text'];
}
// The one who files: a sheet in his hands, a little up or down.
function clerk(o = {}) {
  P.reseed(985); const s = 78, hip = [784, FLOOR_Y - FLOOR(s)], sh = shoulder(hip, s, .08), y = FLOOR_Y - 128 - (o.lift || 0);
  shape([[846, y - 58], [908, y - 62], [912, y + 22], [850, y + 26]], { w: 5 }); for (const k of [-36, -18]) lines([[860, y + k], [894, y + k - 2]], { w: 3 });
  man(...hip, s, { lean: .08, ar: reach(sh, [858, y + 8], s), al: reach(sh, [852, y - 6], s) }, { kind: 'cap', w: 6 });
}
function bin() { P.reseed(995); const x = 976, f = FLOOR_Y; for (const [a, b, r] of [[-22, 118, 19], [16, 122, 21]]) shape(P.ring(x + a, f - b, r, r, 7, a), { w: 4 }); shape([[x - 50, f - 106], [x + 50, f - 108], [x + 38, f - 2], [x - 38, f - 2]], { w: 5.5 }); for (const k of [-20, 0, 20]) lines([[x + k * 1.2, f - 92], [x + k, f - 16]], { w: 3.4 }); }
// open: which drawer; far: how many cards are out already.
function files({ open = -1, far = 0, on, lift } = {}) {
  start('Files'); P.reseed(890); const say = [];
  lines([[0, FLOOR_Y], [500, FLOOR_Y - 1], [1072, FLOOR_Y]], { w: 5.5 });
  shape([[L0, TOP - 6], [R0, TOP - 8], [R0, FLOOR_Y - 22], [L0, FLOOR_Y - 20]], { w: 6 }); for (const x of [L0 + 34, R0 - 34]) lines([[x, FLOOR_Y - 20], [x, FLOOR_Y - 4]], { w: 12 });
  // what lies in no folder stands on top
  THING.book(130, TOP - 58); THING.page(424, TOP - 50); say.push(['alice.epub', 186, TOP - 42, 33], ['todo.txt', 470, TOP - 42, 33]);
  FOLDERS.forEach((f, i) => { if (open < 0 || i < open) say.push(...front(i, TOP + 8 + i * D)); });
  if (open >= 0) {
    const y = TOP + 8 + open * D; FOLDERS.forEach((f, i) => { if (i > open && y + far * CARD + D <= TOP + 9 + i * D) say.push(...front(i, TOP + 8 + i * D)); });
    for (let n = 0; n < far; n++) { const c = card(n, y + 12 + n * CARD); say.push(c); }
    const at = y + far * CARD + 4; say.push(...front(open, at, 12));
  }
  clerk({ lift }); bin(); say.push(['Trash', 976, FLOOR_Y - 160, 33, 'text', 'c']); type(say);
  if (on !== undefined) press([L0 + 52, TOP + 8 + on * D + 31, R0 - L0 - 104, 72]);
  return snap();
}
const tapped = (() => { P.put(HOME); press(label('Files')); return snap(); })(), shut = files(), full = files({ open: 1, far: 5 });
const L = [[HOME, 5], tapped, [shut, 7], files({ lift: 12 }), files({ lift: 24 }), files({ lift: 12 }), [shut, 4], files({ on: 1 }), files({ open: 1, far: 1 }), files({ open: 1, far: 3 }), [full, 12], files({ open: 1, far: 3 }), files({ open: 1, far: 1 }), [shut, 6]];
idea('IDEA-5-DRAWERS', L, [shut, full]);
