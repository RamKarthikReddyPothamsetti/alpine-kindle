// Home, the house, for both ways to hold the Kindle (INK_WIDE=1: on its side). draw(state) gives one picture; what does not move comes out the same, dot for dot, in every picture.
// The page is longer than the screen and scrolls as every other one. The rooms and the people are those of round2/src/life.js, the house blockhouse.js, the clock blocks.js.
const SIDEWAYS = process.env.INK_WIDE === '1', SCREEN = SIDEWAYS ? 1072 : 1448, GROUND = SIDEWAYS ? 900 : 1207 /* the end of the upper floors */, TALL = GROUND + (SIDEWAYS ? 791 : 1167); process.env.INK_TALL = TALL;
const LIFE = require('../../round2/src/life.js'), { P } = LIFE, T = require('../../round2/src/things.js'), B = require('./blocks.js'), { sleeper } = require('./sleeper.js'), path = require('path');
const { WIDE, W, H, pen, lines, oval, fill, write } = P;
P.dir = path.join(__dirname, '../out/');
// ---- where everything is ----
const L = WIDE ? 56 : 50 /* the house with its black side stands in the middle */, STAND = GROUND - (WIDE ? 497 : 731) /* the roof; what lies there at night */, CY = STAND - (WIDE ? 26 : 31) /* the clock's foot: there is some air between it and the house */;
// The clock: SIDE, one of its squares; DEEP, its black side. It stands in the middle by its ink and not by its places: a 1 in front is narrow, the black sides count, and the small seconds beside it weigh a third ("the time is not really centered", 25 Dec 2026).
const SIDE = WIDE ? 7 : 10, DEEP = WIDE ? 10 : 14, DIGIT = B.COLS * SIDE, HC = B.ROWS * SIDE, GAP = WIDE ? 15 : 22, COLON = WIDE ? 54 : 78, SMALL = 50 /* the seconds */, AWAY = 16;
const ONE = B.reach('1'), X = {}, END = {};
for (const n of [3, 4]) {
  const ink = n === 4 ? (ONE[1] - ONE[0] + 1) * SIDE : 0, x = n === 4 ? [-ONE[0] * SIDE, ink + DEEP + GAP] : [0]; x.push(x[n - 3] + DIGIT + DEEP + COLON); x.push(x[n - 2] + DIGIT + DEEP + GAP); // n = 4: the hour's 1 begins where its ink does
  const all = x[n - 1] + DIGIT + DEEP, left = Math.round((W - all - (AWAY + SMALL) / 3) / 2); X[n] = x.map(a => a + left); END[n] = left + all; }
const PLACE = (n, i) => [X[n][i], CY - 5];
const SECONDS = [END[3] + AWAY, END[4] + AWAY, CY - 7 - HC + 36]; // where the small seconds begin with three digits, with four; their foot
const CLOCK = [0, 40, W, STAND - 30]; // x, y, w, h: nothing but the clock and its sky is in there
// ---- the clock ---- parts: how many pieces of each digit stand (5 are all of it); fall: how far the newest one is still up. White blocks; in dark mode the page is turned over, and so are they
const PIECES = 5;
function clock(t, parts = [9, 9, 9, 9], fall = 0) {
  const ds = [...t.replace(':', '')], n = ds.length; ds.forEach((c, i) => { const k = parts[i], [x, y] = PLACE(n, i), d = Array.isArray(fall) ? fall[i] : fall; if (k <= 0) return; P.reseed(700 + i * 50 + c.charCodeAt(0));
    if (i === n - 2) for (const [up, r] of [[.62, 0], [.22, 1]]) oval(x - COLON / 2 + r, y - HC * up, WIDE ? 11.5 : 15.5, WIDE ? 11 : 15, { f: 1 });
    B.blocks(c, x, y - 2 - d, 0, Math.round(B.ROWS * Math.min(PIECES, k) / PIECES), 3 + i * 7 + +c, SIDE, DEEP, 2, 2.1); }); }
const above = (t, rows, a) => { const n = t.length - 1, [x0, y0] = PLACE(n, 0); P.reseed(610); sleeper(x0 - (rows || !WIDE ? 14 : 60), x0 + DIGIT + DEEP, rows ? Math.max(44, y0 - HC - 60) : 0, rows ? y0 : STAND, a); }; // he sleeps through everything; the clock lifts him
// What the clock is made of, put down for the night.
function pile(what) { if (what.includes('bricks')) B.blocks('heap', WIDE ? 560 : 370, STAND - 2, 0, B.ROWS, 5, 13, DEEP); if (what.includes('planks')) B.blocks('heap', WIDE ? 740 : 570, STAND - 2, 0, B.ROWS, 6, 15, DEEP); }
const STARS = WIDE ? [[60, 90, 7], [180, 70, 5], [96, 250, 6], [200, 330, 5], [388, 300, 7], [60, 420, 5], [700, 84, 6], [980, 70, 7], [1250, 96, 6], [1400, 70, 5]] : [[150, 120, 9], [300, 210, 6], [470, 110, 7], [610, 190, 9], [700, 90, 6], [980, 260, 8], [96, 300, 6], [560, 300, 5]];
function moon() { const dx = WIDE ? -534 : 0, dy = WIDE ? 6 : 0, c = P.curve([[828, 96], [828, 96], [792, 132], [800, 188], [846, 214], [892, 200], [892, 200], [850, 180], [832, 142], [828, 96], [828, 96]].map(([x, y]) => [x + dx, y + dy])); fill(c, 1); pen(c, { raw: 1, w: 5 }); for (const [x, y, s] of STARS) { lines([[x - s, y], [x + s, y]], { w: 3 }); lines([[x, y - s], [x, y + s]], { w: 3 }); } }
const invert = (x, y, w, h) => { const g = P.grid; for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) g[j * W + i] ^= 1; };
const HOUSE = require('./blockhouse.js')({ L, GROUND }), { BOX } = HOUSE;
// ---- one picture, as long as the whole house ----
function draw(o = {}) {
  const night = !!o.night, t = o.time || '9:41'; P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); HOUSE.house(o);
  if (o.pile) pile(o.pile); clock(t, o.parts, o.fall); if (night) { P.reseed(620); moon(); }
  P.reseed(610); if (o.top !== null) above(t, Math.min(5, (o.parts || [9])[0]), o.top || {}); // he sleeps through everything; the blocks lift him
  if (o.date !== '') write(o.date || 'Friday 25 December', ...HOUSE.DATE, 1.85, { align: 'center' }); if (o.run) P.reseed(260), o.run();
  if (night) invert(0, 0, W, H); if (night && o.lamp !== null) { const [x, y, w, h] = BOX[o.lamp || 'Books']; invert(x + 5, y + 18, w - 10, h - 35); invert(x + 18, y + 5, w - 36, 13); invert(x + 18, y + h - 17, w - 36, 5); } // the reader's lamp is still on; lamp: another room, null: none
  return P.grid; }
const NIGHT = { night: 1, pile: 'bricks planks', people: 0, parts: [0, 0, 0, 0], date: '' };
module.exports = { HOUSE, SCREEN, STAND, PIECES, P, W, H, WIDE, GROUND, CLOCK, END, SECONDS, BOX, NIGHT, draw };
if (require.main === module) { const f = WIDE ? 'wide' : 'tall', all = [[{ time: '9:41' }, 'day'], [{ time: '10:28', dig: 1, found: 'chest' }, '10-28'], [NIGHT, 'night']]; for (const [o, n] of all) { draw(o); P.png(P.dir + f + '-' + n + '.png'); } }
