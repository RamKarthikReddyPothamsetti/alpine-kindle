// Idea 8: Settings is the room with the gears. He pulls the lever, the gears turn; what can be set stands on two boards, each as the thing it is.
const K = require('./7-kit.js'), { THING } = require('../../round2/src/insides.js'), { P, snap, type, head, floor, board, enter, film, still, pen, lines, shape, rect, ring, hatch, disc, fill, write, man, reach, shoulder } = K;
const Z = 1.95, X = 222, F = 612;
function gear(cx, cy, r, n, t) {
  const p = []; for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI + t, s = Math.PI / n; for (const [d, q] of [[-s * .62, .76], [-s * .4, 1], [s * .4, 1], [s * .62, .76]]) p.push([cx + r * q * Math.cos(a + d), cy + r * q * Math.sin(a + d)]); }
  shape(p, { w: 4.5 }); hatch(ring(cx, cy, r * .68, r * .68, 18), { gap: 9, from: .55, w: 1.8 }); shape(ring(cx, cy, r * .27, r * .27, 24), { w: 4 });
}
// The scene of Home. a: how the lever leans, turn: how far the big gear is.
function works({ a = .49, turn = 0, lean = .06 } = {}) {
  P.reseed(20); P.zoom(Z, X, F); gear(208, -108, 62, 10, .1 + turn); gear(122, -136, 34, 8, .3 - turn * 1.25); gear(274, -46, 36, 8, .2 - turn * 1.25);
  const s = 35, hip = [92, -43], sh = shoulder(hip, s, lean, -1), grip = q => [30 + q * Math.sin(a), -18 - q * Math.cos(a)], arm = q => reach(sh, grip(q), s, { d: -1, bend: -1 });
  man(...hip, s, { lean, ar: arm(62), al: arm(46) }, { d: -1, kind: 'bow', eyes: 2 });
  lines([grip(0), grip(64)], { w: 5 }); disc(...grip(66), 8); rect(12, -20, 38, 17, { w: 4, f: 1 }); P.zoom();
}
// Each stands on the board at y, its middle at x.
const SET = [
  ['Wi-Fi', 'HomeWiFi', (x, y) => { rect(x - 78, y - 52, 156, 48, { w: 6 }); for (const k of [-48, -22]) disc(x + k, y - 28, 6); lines([[x + 48, y - 54], [x + 48, y - 116]], { w: 6 }); disc(x + 48, y - 120, 8); for (const r of [30, 54]) for (const d of [-1, 1]) pen([-.6, 0, .6].map(b => [x + 48 + d * r * Math.cos(b), y - 120 + r * Math.sin(b)]), { w: 5.5 }); }],
  ['Battery', '91 %', (x, y) => { rect(x - 20, y - 190, 40, 22, { w: 6, f: 1 }); rect(x - 48, y - 170, 96, 166, { w: 6 }); fill([[x - 36, y - 145], [x + 36, y - 147], [x + 36, y - 16], [x - 36, y - 16]], 1); }],
  ['Reading', 'Inter, size 37', (x, y) => { for (const d of [-1, 1]) shape([[x, y - 136], [x + d * 40, y - 152], [x + d * 112, y - 142], [x + d * 112, y - 14], [x + d * 40, y - 22], [x, y - 5]], { w: 6 }); write('Aa', x - 88, y - 62, 3.1); for (const k of [0, 1, 2, 3]) lines([[x + 24, y - 118 + k * 24], [x + (k === 3 ? 62 : 90), y - 122 + k * 24]], { w: 4 }); }],
  ['Keyboard', 'English', (x, y) => { shape([[x - 112, y - 130], [x + 110, y - 132], [x + 122, y - 4], [x - 122, y - 4]], { w: 6 }); for (const [j, n] of [[0, 6], [1, 5]]) for (let i = 0; i < n; i++) rect(x - (n * 34 - 8) / 2 + i * 34, y - 114 + j * 36, 25, 24, { w: 3.6 }); rect(x - 60, y - 40, 120, 22, { w: 3.6 }); }],
  ['This Kindle', '1.4 GB free', (x, y, o) => { P.zoom(2.1, x, y - 83); THING.kindle(0, 0, o); P.zoom(); }],
];
const PLACE = [[204, 900], [536, 900], [868, 900], [204, 1266], [536, 1266]];
function room(o = {}) {
  head('Settings'); works(o); P.reseed(30); floor(F); const say = []; for (const y of [900, 1266]) board(y, y);
  SET.forEach(([n, value, thing], i) => { const [x, y] = PLACE[i]; P.reseed(200 + i * 20); thing(x, y, o); write(n, x, y + 72, 2.5, { align: 'center' }); say.push([value, x, y + 116, 27, 'text', 'c']); });
  type(say); return snap();
}
const R = room(), L = [...enter('Settings', Z, [X, F]), [R, 7]], N = 8;
for (let i = 1; i <= N; i++) { const q = Math.sin(Math.PI * i / N); L.push(room({ a: .49 + .3 * q, lean: .06 - .16 * q, turn: 2 * Math.PI / 10 * i / N })); } // one tooth on: the last picture is the first one again
L.push([R, 12]);
film('8-settings', L); still('8-settings-a', R);
