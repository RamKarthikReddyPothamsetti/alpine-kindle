// Home, the house, for both ways to hold the Kindle (INK_WIDE=1: on its side). draw(state) gives one picture; what does not move comes out the same, dot for dot, in every picture.
// The rooms and the people are those of round2/src/life.js. The clock's digits are exactly those of before (SPEC.md 292: nothing crooked). New on 25 Dec 2026: the page on its side, the cellar in place of "More", clothes for a day (dress).
const LIFE = require('../../round2/src/life.js'), { P, LIVE, lie } = LIFE, { ROOM } = require('../../round2/src/rooms.js'), T = require('../../round2/src/things.js'), B = require('./blocks.js'), { sleeper } = require('./sleeper.js'), path = require('path');
const { WIDE, W, H, pen, lines, shape, rect, oval, ring, fill, hatch, write, man, disc, FLOOR } = P;
P.dir = path.join(__dirname, '../out/');
// ---- where everything is ----
const BAND = 50, RH = 200, L = WIDE ? 460 : 56, R = L + 960, ROOF = WIDE ? 140 : 500, FL = [0, 1, 2].map(i => ROOF + BAND + RH + i * (RH + BAND)), GROUND = FL[2] + BAND, LOW = H - 8, SIGN = L + 812; // LOW: the path in front
const PLAN = [[['Web', 480], ['Sonnet', 480]], [['Books', 320], ['Notes', 320], ['Terminal', 320]], [['Files', 480], ['Settings', 480]]], MID = .88;
const BOX = {}; PLAN.forEach((r, j) => { let x = L; r.forEach(([n, w]) => { BOX[n] = [x, j ? FL[j - 1] + BAND : ROOF + BAND, w, RH]; x += w; }); });
// On its side the clock stands beside the house: the hours on a shelf at its wall, the minutes on the ground.
const HC = WIDE ? 316 : 344, SHELF = 580, cellOf = n => WIDE || n > 3 ? 170 : 208;
const PLACE = (n, i) => { const c = cellOf(n), minute = i >= n - 2; if (WIDE) return minute ? [i === n - 1 ? 244 : 28, GROUND - 5] : [n === 3 ? 124 : i ? 244 : 28, SHELF - 5]; const gap = n > 3 ? 52 : 46; return [(W - (n * c + 64 + (n - 1) * gap)) / 2 + i * (c + gap) + (minute ? 64 : 0), ROOF - 5]; };
const SECONDS = WIDE ? [296, 296, GROUND + 66] : [956, 1018, ROOF - 5 - HC + 36]; // where the small seconds begin with three digits, with four; their foot
const CLOCK = WIDE ? [0, 40, 432, GROUND - 30] : [0, 40, W, ROOF - 35]; // x, y, w, h: nothing but the clock and its sky is in there
// ---- the clock ---- parts: how many pieces of each digit stand; fall: how far the newest one is still up
// What the hours, the tens and the ones are made of: bricks, planks, pencils (v1.0), or blocks (blocks.js, after a picture of his; DARK: black fronts, but "dont make them dark by default"; in dark mode the page is turned over, and so are they).
const OF = 'blocks blocks blocks'.split(' '), DARK = 0, stuff = (n, i) => OF[Math.max(0, i - n + 3)];
const PIECES = (n, i, c) => ({ bricks: 5, blocks: 5 })[stuff(n, i)] || T.S[c].length; // how many pieces a digit has
const slim = (n, i, c) => c === '1' && stuff(n, i) !== 'blocks' ? (cellOf(n) - 100) / 2 : 0; // every digit has the same room, so nothing jumps when the minute changes
function clock(t, parts = [9, 9, 9, 9], fall = 0) {
  const ds = [...t.replace(':', '')], n = ds.length; ds.forEach((c, i) => { const k = parts[i], [x0, y] = PLACE(n, i), x = x0 + slim(n, i, c), w = c === '1' ? 100 : cellOf(n), d = Array.isArray(fall) ? fall[i] : fall, of = stuff(n, i); if (k <= 0) return; P.reseed(700 + i * 50 + c.charCodeAt(0));
    if (!WIDE && i === n - 2) { oval(x0 - 54, y - 212, 21, 20, { f: 1 }); oval(x0 - 52, y - 74, 22, 20, { f: 1 }); }
    if (of === 'blocks') B.blocks(c, x0 + (cellOf(n) - B.COLS * B.SIDE) / 2 - (WIDE ? 14 : 8), y - 2 - d, DARK, Math.round(B.ROWS * Math.min(5, k) / 5), 3 + i * 7 + +c); else if (of === 'bricks') T.bricks(c, x, y, w, HC, Math.min(5, k), d); else if (of === 'planks') T.planks(c, x + 20, y - 4, w - 40, HC - 12, k, d); else T.pencils(c, x + 6, y, w - 20, HC, k, d); }); }
const above = (t, rows, a) => { const n = t.length - 1, [x0, y0] = PLACE(n, 0), w = cellOf(n); P.reseed(610); sleeper(x0 - 14, x0 + w + 26, rows ? Math.max(44, y0 - HC - 60) : 0, y0, a); }; // he sleeps through everything; the clock lifts him
// What the clock is made of, put down for the night.
function pile(what) { const [px, py, bx, by] = WIDE ? [-566, GROUND - 5, -142, SHELF - 5] : [0, ROOF - 5, 0, ROOF - 5]; if (OF.every(q => q === 'blocks')) { if (what.includes('bricks')) B.blocks('heap', WIDE ? 186 : 400, by - 2, DARK, B.ROWS, 5, 15); if (what.includes('planks')) B.blocks('heap', 650 + px, py - 2, DARK, B.ROWS, 6, 17); return; } if (what.includes('planks')) { P.reseed(640); T.plank([606 + px, py - 24], [866 + px, py - 26], 44, 1); T.plank([640 + px, py - 70], [880 + px, py - 72], 44, 2); T.pencil([906 + px, py - 108], [656 + px, py - 108], 44); }
  if (what.includes('bricks')) { P.reseed(660); T.brick(358 + bx, by - 50, 120, 50, 0, 0, true); T.brick(486 + bx, by - 50, 62, 50, .02, 0, true); T.brick(392 + bx, by - 100, 120, 50, -.02, 0, true); } }
const STARS = WIDE ? [[60, 90, 7], [180, 70, 5], [96, 250, 6], [200, 330, 5], [388, 300, 7], [60, 420, 5], [700, 84, 6], [980, 70, 7], [1250, 96, 6], [1400, 70, 5]] : [[150, 120, 9], [300, 210, 6], [470, 110, 7], [610, 190, 9], [700, 90, 6], [980, 260, 8], [96, 300, 6], [560, 300, 5]];
function moon() { const dx = WIDE ? -534 : 0, dy = WIDE ? 6 : 0, c = P.curve([[828, 96], [828, 96], [792, 132], [800, 188], [846, 214], [892, 200], [892, 200], [850, 180], [832, 142], [828, 96], [828, 96]].map(([x, y]) => [x + dx, y + dy])); fill(c, 1); pen(c, { raw: 1, w: 5 }); for (const [x, y, s] of STARS) { lines([[x - s, y], [x + s, y]], { w: 3 }); lines([[x, y - s], [x, y + s]], { w: 3 }); } }
const invert = (x, y, w, h) => { const g = P.grid; for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) g[j * W + i] ^= 1; };
// ---- clothes for a day ---- each: before the house is drawn, on it, in a room
const DRESS = {
  xmas: {
    roof() { const y = ROOF, p = [[L - 24, y + 4]]; for (let i = 0; i <= 24; i++) p.push([L - 24 + i * (R - L + 48) / 24, y - 8 - 9 * P.h2(i, 77)]); p.push([R + 24, y + 4]); for (let i = 14; i >= 0; i--) p.push([L - 24 + i * (R - L + 48) / 14, y + 2 + 7 * P.h2(i, 78)]); shape(p, { sharp: 0, w: 4 }); },
    garden() { const x = L + 92, f = LOW - 2, k = WIDE ? .8 : 1; oval(x, f - 34 * k, 40 * k, 34 * k, { w: 5 }); oval(x, f - 84 * k, 27 * k, 25 * k, { w: 5 }); for (const d of [-9, 9]) disc(x + d * k, f - 90 * k, 3.2); shape([[x, f - 84 * k], [x + 24 * k, f - 78 * k], [x + 1, f - 76 * k]], { w: 2.6 }); for (const d of [26, 42]) disc(x, f - d * k, 3); shape([[x - 24 * k, f - 104 * k], [x + 24 * k, f - 106 * k], [x + 24 * k, f - 111 * k], [x - 24 * k, f - 109 * k]], { w: 3, f: 1 }); shape([[x - 15 * k, f - 110 * k], [x + 15 * k, f - 111 * k], [x + 14 * k, f - 136 * k], [x - 14 * k, f - 135 * k]], { w: 3, f: 1 }); lines([[x - 25 * k, f - 82 * k], [x - 56 * k, f - 100 * k]], { w: 3.6 }); lines([[x + 25 * k, f - 82 * k], [x + 54 * k, f - 102 * k]], { w: 3.6 }); },
    Sonnet(x, f, o) { if (o.people === 0) return; const c = x + 139, d = o.hi ? o.hi.duck || 0 : 0, y = f - 111 - (o.wave ? 8 : 0) + d * 21; shape([[c - 52, y], [c - 30, y - 38], [c + 14, y - 44], [c + 34, y - 20], [c - 4, y - 24], [c + 2, y - 1]], { w: 4.6, f: 1 }); shape([[c - 58, y - 7], [c + 6, y - 8], [c + 8, y + 7], [c - 58, y + 8]], { sharp: 0, w: 4 }); disc(c + 36, y - 14, 9, 0); oval(c + 36, y - 14, 9, 9, { w: 4 }); },
  } };
// ---- one picture ----
function draw(o = {}) {
  const night = !!o.night, dress = DRESS[o.dress] || {}, t = o.time || '9:41'; P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 40 });
  if (WIDE) { P.reseed(680); shape([[8, SHELF], [L - 4, SHELF - 2], [L - 4, SHELF + 15], [9, SHELF + 16]], { w: 4.5 }); lines([[L - 3, SHELF + 74], [L - 58, SHELF + 18]], { w: 5 }); }
  if (o.pile) pile(o.pile); clock(t, o.parts, o.fall); if (night) { P.reseed(620); moon(); }
  P.reseed(610); if (o.top !== null) above(t, Math.min(5, (o.parts || [9])[0]), o.top || {}); // he sleeps through everything; the bricks lift him
  P.reseed(20); shape([[L - 22, ROOF], [R + 22, ROOF - 1], [R + 22, ROOF + BAND], [L - 22, ROOF + BAND]], { w: 5.5 }); if (o.date !== '') write(o.date || 'Friday 25 December', (L + R) / 2, ROOF + 37, 1.85, { align: 'center' });
  PLAN.forEach((r, j) => { let x = L; P.reseed(100 + j * 40); shape([[L, FL[j]], [R, FL[j]], [R, FL[j] + BAND], [L, FL[j] + BAND]], { w: 5 });
    r.forEach(([name, w], i) => { P.reseed(104 + j * 40 + i * 12); if (i) lines([[x, BOX[name][1]], [x + 1, FL[j]]], { w: 4.2 }); if (!night) write(name, x + w / 2 + (name === 'Sonnet' ? -6 : 0), FL[j] + 37, 1.9, { align: 'center' }); P.reseed(300 + j * 90 + i * 30); const k = j === 1 ? MID : 1; P.zoom(k, x + w / 2 - 160 * k, FL[j] - 2); (LIVE[name] || ROOM[name])(0, 0, o); if (dress[name]) P.reseed(350 + j * 90 + i * 30), dress[name](0, 0, o); P.zoom(); x += w; }); });
  P.reseed(240); for (const x of [L, R]) lines([[x, ROOF + BAND], [x + (x === L ? -1 : 1), GROUND]], { w: 6 });
  if (dress.roof) P.reseed(270), dress.roof(), P.reseed(242);
  lines([[-6, GROUND + 4], [300, GROUND + 3], [W + 6, GROUND + 4]], { w: 5.5 }); if (dress.garden) P.reseed(280), dress.garden();
  if (o.more !== 0) { const q = o.swing || 0, s = ([a, b]) => [SIGN + a, b + q * a]; P.reseed(250); lines([[SIGN, GROUND + 6], [SIGN, GROUND + 118]], { w: 7 }); shape([[-90, GROUND + 30], [86, GROUND + 28], [118, GROUND + 61], [88, GROUND + 94], [-88, GROUND + 96]].map(s), { w: 5.5 }); write('more', SIGN - 6, GROUND + 74, 2.3, { align: 'center', tilt: q }); pen([[SIGN - 8, GROUND + 122], [SIGN + 8, GROUND + 121]], { w: 4 }); }
  if (o.run) P.reseed(260), o.run();
  if (night) { invert(0, 0, W, H); const [x, y, w, h] = BOX.Books; invert(x + 4, y + 3, w - 8, h - 6); } // the reader's lamp is still on
  return P.grid; }
const NIGHT = { night: 1, pile: 'bricks planks', people: 0, parts: [0, 0, 0, 0], more: 0, date: '' };
module.exports = { PIECES, P, W, H, WIDE, L, R, ROOF, BAND, GROUND, LOW, SIGN, CLOCK, SECONDS, BOX, NIGHT, DRESS, draw, invert };
if (require.main === module) { const f = WIDE ? 'wide' : 'tall', all = [[{ time: '9:41', dress: 'xmas' }, 'day'], [{ time: '10:28' }, '10-28'], [NIGHT, 'night']]; for (const [o, n] of all) { draw(o); P.png(P.dir + f + '-' + n + '.png'); } }
