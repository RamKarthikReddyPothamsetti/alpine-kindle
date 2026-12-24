// Idea 2, HATCH: what he saves in Web is let down through a hatch into Books. What lies on top of the shelf is saved and not yet read.
const S = require('./set.js'), { P, draw, snap, paste, press, label, idea, reach, shoulder, HOME, BARE, BOX, DATE, FLOOR, lines, shape, disc, man } = S, { MOVE } = require('../../round2/src/moves.js');
const X = 165, L = 130, R = 200, UP = 750, LOW = 800, SHELF = 847, s = 36, web = [BOX.Web[0] + 5, BOX.Web[1] + 4, 190, 192];
const lying = (y, n, x = X) => { P.reseed(830 + n * 9); shape([[x - 28, y - 13], [x + 26, y - 14], [x + 27, y - 1], [x - 27, y - 1]], { w: 3.6 }); lines([[x + 15, y - 13], [x + 15, y - 2]], { w: 3 }); }; // a thin book, flat
const pile = n => { for (let i = 0; i < n; i++) lying(SHELF - 3 - i * 14, i, X - 6 + i * 7 % 12); };
function hatch(open) {
  P.reseed(820);
  if (!open) { lines([[L, UP + 3], [L, LOW - 3]], { w: 4 }); lines([[R, UP + 3], [R, LOW - 3]], { w: 4 }); lines([[X, UP + 3], [X, LOW - 3]], { w: 3 }); for (const d of [-10, 10]) disc(X + d, UP + 26, 3.6); return; }
  P.fill([[L, UP - 5], [R, UP - 5], [R, LOW + 5], [L, LOW + 5]], 0);
  lines([[L, UP], [L, LOW]], { w: 5 }); lines([[R, UP], [R, LOW]], { w: 5 });
  for (const [x, d] of [[L, -1], [R, 1]]) shape([[x - 4, LOW], [x + 4, LOW], [x + 4 + d * 7, LOW + 33], [x - 4 + d * 7, LOW + 33]], { w: 3.4 }); // its two doors hang down
}
// The one from the globe, turned to the hatch; hand: where he holds the string.
function helper(hand, lean) { P.reseed(840); const hip = [232, UP - 2 - FLOOR(s)], sh = shoulder(hip, s, lean, -1), to = q => reach(sh, q, s, { d: -1, bend: -1 }); return man(...hip, s, { lean, al: to([hand[0] + 6, hand[1] + 9]), ar: to(hand), ll: [-.3, -.25], lr: [.3, .05] }, { d: -1, kind: 'plain' }); }
// o.book: how far down the parcel is; o.string: the end of the empty string; n: how many lie there.
const show = (n, o = {}) => { draw({ date: DATE, ...o.house, run: () => {
  if (o.work) paste(BARE, web);
  hatch(o.open); pile(n);
  if (o.work) { const hand = [196, 690 + (o.pull || 0)], m = helper(hand, .42), end = o.book || o.string; if (end) lines([m.rh, [X + 4, hand[1] - 2], [X, end - 14]], { w: 3, wob: .4 }); if (o.book) { lying(o.book, 7); lines([[X, o.book - 14], [X, o.book - 2]], { w: 3 }); } }
  if (o.on) press(label('Web'));
} }); return snap(); };
const film = [[show(1), 6], show(1, { work: 1, book: 726 }), show(1, { work: 1, book: 726, open: 1 })];
[744, 766, 788, 810, 830].forEach((book, i) => film.push(show(1, { work: 1, open: 1, book, pull: i % 2 * 8 })));
film.push([show(2, { work: 1, open: 1, string: 830 }), 2]);
[790, 740].forEach((string, i) => film.push(show(2, { work: 1, open: 1, string, pull: i ? 0 : 8 })));
film.push([show(2, { work: 1 }), 1], [show(2), 5]);
for (const m of MOVE.reader) film.push(show(2, { house: m })); // the reader turns his page and goes on
film.push([show(2), 8]);
idea('IDEA-2-HATCH', film, [show(1, { work: 1, open: 1, book: 832 }), show(2)]);
