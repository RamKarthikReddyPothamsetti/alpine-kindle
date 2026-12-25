// Ideas for the house around the clock of blocks (his ask of 25 Dec 2026, SPEC 298; the clock itself is settled). node src/around.js [TIME]: out/around-*.png
const HOUSE = require('./home.js'), { P, W, H, clock, above, BOX, BAND, ROOF, GROUND, draw } = HOUSE, { grid, mass } = require('./mass.js'), { LIVE } = require('../../round2/src/life.js'), { ROOM } = require('../../round2/src/rooms.js'), { lines, shape, write, man, FLOOR, fill } = P, T = process.argv[2] || '10:28';
const NAMES = [['Web', 'Sonnet'], ['Books', 'Notes', 'Terminal'], ['Files', 'Settings']];
const page = () => { P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); }, top = () => { clock(T); P.reseed(610); above(T, 5, {}); };
const sign = (y, x = 868) => { P.reseed(250); lines([[x, y + 6], [x, y + 118]], { w: 7 }); mass(grid(16, 5).r(0, 0, 15, 5).r(15, 1, 1, 3), x - 104, y + 88, 13, { seed: 9, dx: 16, dy: -8 }); write('more', x - 6, y + 70, 2.3, { align: 'center' }); };
const person = (x, f, s, pose = {}, o = {}) => man(x, f - FLOOR(s), s, pose, { kind: 'plain', eyes: 1, ...o });
// the things, on squares: 22 wide, 20 high at most; the foot is the last row
const THING = {
  Web: () => { const g = grid(20, 20).d(9, 9, 8.6); for (const [a, b] of [[9, 9]]) g.f((i, j, c) => { const x = i + .5 - a, y = j + .5 - b, r = Math.hypot(x, y); if (c === '.' || r > 8.4) return; if (Math.abs(x) < .6 || Math.abs(y) < .6 || Math.abs(Math.hypot(x / .55, y) - 7.6) < .75 || Math.abs(Math.abs(y) - 5) < .5) return '@'; }); return g.r(8, 17, 2, 2, 'b').r(5, 18, 8, 2, 'b'); },
  Sonnet: () => grid(22, 16).r(3, 0, 16, 12).r(0, 4, 3, 4).r(19, 4, 3, 4).r(3, 12, 2, 4).r(7, 12, 2, 4).r(13, 12, 2, 4).r(17, 12, 2, 4).l(6, 3, 8, 5).l(8, 5, 6, 7).l(15, 3, 13, 5).l(13, 5, 15, 7),
  Books: () => grid(20, 18).r(0, 2, 4, 16, 'a').r(4, 0, 3, 18, '@').r(7, 3, 4, 15, 'b').r(11, 1, 5, 17, 'c').r(16, 4, 3, 14, 'd').r(1, 4, 2, 2, '@').r(12, 4, 3, 1, '@').r(12, 6, 3, 1, '@').r(8, 13, 2, 3, '@').r(17, 6, 1, 6, '@'),
  Notes: () => grid(20, 18).r(0, 0, 14, 18, 'a').r(10, 0, 4, 4, '.').r(10, 3, 4, 1, 'b').r(10, 0, 1, 4, 'b').l(2, 4, 7, 4).l(2, 7, 11, 7).l(2, 10, 11, 10).l(2, 13, 8, 13).r(16, 1, 3, 2, 'e').r(16, 3, 3, 11, 'c').r(17, 3, 1, 11, '@').r(16, 14, 3, 2, 'd').r(17, 16, 1, 2, '@'),
  Terminal: () => grid(24, 19).r(0, 0, 24, 15).r(2, 2, 20, 11, '@').r(10, 15, 4, 2, 'b').r(6, 17, 12, 2, 'b').l(4, 4, 6, 6, 'w').l(6, 6, 4, 8, 'w').r(9, 9, 5, 1, 'w'),
  Files: () => grid(16, 20).r(0, 0, 16, 20, 'o').r(1, 1, 14, 5, 'a').r(1, 7, 14, 5, 'b').r(1, 13, 14, 5, 'c').r(6, 3, 4, 1, '@').r(6, 9, 4, 1, '@').r(6, 15, 4, 1, '@'),
  Settings: () => { const g = grid(20, 20).f((i, j) => { const x = i + .5 - 10, y = j + .5 - 10, r = Math.hypot(x, y), a = Math.atan2(y, x) / (Math.PI / 4), t = Math.abs(a - Math.round(a)); return r < 7.4 || (r < 10.3 && t < .24) ? '#' : 0; }); return g.d(10, 10, 3, '.'); },
};
const put = (n, cx, f, s, o) => { const G = THING[n](); mass(G, Math.round(cx - (G.w * s) / 2 - 5), Math.round(f), s, { seed: n.length * 9 + 3, dx: 12, dy: -6, soft: 1, rough: .6, line: 1.5, ...o }); return G; };
// What the pen drew gets the clock's black side: every closed thing that is larger than a head throws it to the right.
function deepen(what, far = 12) {
  const g = P.grid, page = Uint8Array.from(g), N = W * H; P.clear(); what(); const now = Uint8Array.from(g), out = new Uint8Array(N), stack = [0]; out[0] = 1;
  while (stack.length) { const k = stack.pop(), x = k % W; for (const q of [k - W, k + W, x ? k - 1 : -1, x < W - 1 ? k + 1 : -1]) if (q >= 0 && q < N && !out[q] && !now[q]) out[q] = 1, stack.push(q); }
  const solid = new Uint8Array(N), seen = new Uint8Array(N); for (let k = 0; k < N; k++) if (!out[k] && !now[k] && !seen[k]) { const all = [k]; seen[k] = 1; for (let i = 0; i < all.length; i++) for (const q of [all[i] - W, all[i] + W, all[i] - 1, all[i] + 1]) if (!out[q] && !now[q] && !seen[q]) seen[q] = 1, all.push(q); if (all.length > 950) for (const p of all) solid[p] = 1; }
  const wide = new Uint8Array(N); for (let k = 0; k < N; k++) if (solid[k]) for (let j = -4; j <= 4; j++) for (let i = -4; i <= 4; i++) { const q = k + j * W + i; if (now[q] || solid[q]) wide[q] = 1; }
  g.set(page); for (let y = 20; y < H; y++) for (let x = 20; x < W; x++) { const k = y * W + x; if (now[k] || !out[k]) { g[k] = now[k]; continue; } for (let t = 1; t <= far; t++) if (wide[k - t + (t >> 1) * W]) { g[k] = 1; break; } }
}
// the frame of the house, on the squares of the clock (13 dots): 74 wide, rooms 15 high, floors 4 high; its corners go in steps, as the 0 does
const S = 13, X0 = 55, ROWS = 61, FOOT = GROUND + 1, floorY = j => FOOT - (ROWS - 4 - (j + 1) * 19 + 0) * S, rooms = j => NAMES[j].length === 2 ? [[2, 34], [38, 34]] : [[2, 22], [26, 22], [50, 22]];
function frame() { const g = grid(74, ROWS).r(0, 0, 74, ROWS); for (let j = 0; j < 3; j++) for (const [x, w] of rooms(j)) { const y = 4 + j * 19; g.r(x, y, w, 15, '.'); for (const [a, b] of [[0, 0], [w - 1, 0], [0, 14], [w - 1, 14]]) g.r(x + a, y + b, 1, 1); } for (const [a, b] of [[0, 0], [73, 0]]) g.r(a, b, 1, 1, '.'); mass(g, X0, FOOT, S, { seed: 4 }); }
const place = (j, i) => { const [x, w] = rooms(j)[i]; return { cx: X0 + (x + w / 2) * S, f: FOOT - (ROWS - (4 + j * 19 + 15)) * S, w: w * S }; };
const names = () => NAMES.forEach((r, j) => r.forEach((n, i) => { const { cx, f } = place(j, i); P.reseed(104 + j * 40 + i * 12); write(n, cx, f + 38, 1.9, { align: 'center' }); }));
const ground = () => { P.reseed(240); lines([[-6, GROUND + 4], [300, GROUND + 3], [W + 6, GROUND + 4]], { w: 5.5 }); };
const people = { // who stands beside the things
  Web: (cx, f) => person(cx - 128, f, 34, { ar: [1.75, 1.9], al: [-.4, -.2], ll: [-.3, -.2], lr: [.25, .15] }), Settings: (cx, f) => person(cx + 132, f, 34, { ar: [1.9, 2.2], al: [1.2, 1.6], ll: [-.3, -.2], lr: [.25, .15] }, { d: -1, kind: 'bow', eyes: 2 }),
  Books: (cx, f) => person(cx + 104, f, 30, { al: [.9, 1.8], ar: [.7, 1.9], ll: [-.12, -.1], lr: [.12, .1] }, { d: -1, kind: 'hatch' }), Files: (cx, f) => person(cx + 112, f, 32, { al: [-2.2, -2.7], ar: [1.5, 1.7], ll: [-.2, -.1], lr: [.2, .1] }, { d: -1, kind: 'cap' }) };
const inside = () => NAMES.forEach((r, j) => r.forEach((n, i) => { const { cx, f } = place(j, i), k = j === 1 ? .8 : .94; P.reseed(300 + j * 90 + i * 30); P.zoom(k, cx - 160 * k + 8, f - 10); (LIVE[n] || ROOM[n])(0, 0, {}); P.zoom(); }));
const IDEA = {
  2() { page(); frame(); ground(); names(); NAMES.forEach((r, j) => r.forEach((n, i) => { const { cx, f } = place(j, i), two = people[n] && j !== 1; P.reseed(300 + j * 90 + i * 30); put(n, cx + (two ? (n === 'Web' ? 40 : -40) : 6), f - 12, 7.5); if (two) people[n](cx + (n === 'Web' ? 20 : -20), f - 10); })); sign(GROUND); write('Friday 25 December', W / 2 + 4, FOOT - (ROWS - 4) * S - 15, 1.85, { align: 'center' }); top(); },
  3() { page(); const Y = [762, 1018, 1274]; mass(grid(74, 4).r(0, 0, 74, 4), X0, ROOF + 47, S, { seed: 4 }); write('Friday 25 December', W / 2 + 4, ROOF + 33, 1.85, { align: 'center' });
    NAMES.forEach((r, j) => { mass(grid(74, 1).r(0, 0, 74, 1), X0, Y[j], S, { seed: 14 + j }); r.forEach((n, i) => { const c = r.length === 2 ? 296 + i * 480 : 216 + i * 320; P.reseed(300 + j * 90 + i * 30); put(n, c + (people[n] && j !== 1 ? (n === 'Web' ? 40 : -40) : 0), Y[j] - S - 4, 8.6, { dx: 16, dy: -8 }); if (people[n] && j !== 1) people[n](c + (n === 'Web' ? 24 : -20), Y[j] - S - 3); P.reseed(104 + j * 40 + i * 12); write(n, c, Y[j] + 46, 1.9, { align: 'center' }); }); }); sign(1318, 940); top(); },
  4() { draw({ time: T }); deepen(() => NAMES.forEach((r, j) => r.forEach((n, i) => { const [x, y, w, h] = BOX[n], k = j === 1 ? .88 : 1; P.reseed(300 + j * 90 + i * 30); P.zoom(k, x + w / 2 - 160 * k, y + h - 2); (LIVE[n] || ROOM[n])(0, 0, {}); P.zoom(); })));
    const side = (x, y0, y1, d) => fill([[x, y0], [x + d, y0 - d / 2], [x + d, y1 - d / 2], [x, y1]], 1); side(1038, ROOF, ROOF + BAND + 2, 20); side(1019, ROOF + BAND, GROUND + 10, 20); for (const [x, y, w, h] of Object.values(BOX)) { fill([[x + 2, y + 2], [x + 16, y + 2], [x + 16, y + h - 9], [x + 2, y + h - 2]], 1); } },
  1() { page(); frame(); ground(); names(); deepen(inside); sign(GROUND); write('Friday 25 December', W / 2 + 4, FOOT - (ROWS - 4) * S - 15, 1.85, { align: 'center' }); top(); },
};
for (const n in IDEA) { IDEA[n](); P.reseed(9); write(n, 24, 106, 3.4); P.png(P.dir + 'around-' + n + '.png'); }
