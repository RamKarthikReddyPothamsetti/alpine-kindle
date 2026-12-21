// Home: the house cut open, second version. Eight rooms (his list, 20 Dec 2026): more is the attic, below it Web and AI, then Books, Notes, Terminal, then Files and Settings.
const P = require('./kit.js'), { W, H, pen, lines, shape, rect, oval, ring, fill, hatch, write, man, disc, burst, FLOOR, SIT, HANG } = P, { ROOM } = require('./rooms.js');
const T = require('./things.js');
const L = 56, R = 1016, RIDGE = 436, BEAM = 46, FL = [624, 870, 1116, 1362], GROUND = FL[3] + BEAM; // the floors of the attic and of the three storeys
// the time stands on the roof, built of things: hours of bricks, tens of planks, the last one of pencils
function clock(t) { const ds = [...t.replace(':', '')], n = ds.length, w = c => c === '1' ? 92 : n > 3 ? 160 : 190, tot = ds.reduce((a, c) => a + w(c), 0) + 60 + (n - 1) * 34, y = RIDGE - 5, h = 300, at = []; let x = (W - tot) / 2; ds.forEach((c, i) => { if (i === n - 2) { oval(x + 12, y - 178, 19, 18, { f: 1 }); oval(x + 14, y - 62, 20, 18, { f: 1 }); x += 60; } if (i < n - 2) T.bricks(c, x, y, w(c), h); else if (i === n - 2) T.planks(c, x + 20, y - 4, w(c) - 36, h - 12); else T.pencils(c, x + 6, y, w(c) - 20, h); at.push(x); x += w(c) + 34; }); return at; }
const box = (x, f, w, h, o = {}) => { rect(x, f - h, w, h, { w: 4.4, h: o.h ? { gap: 9, w: 2.2 } : null }); lines([[x, f - h + 13], [x + w, f - h + 13]], { w: 2.8 }); rect(x + w / 2 - 13, f - h + 22, 26, 12, { w: 2.6 }); };
const cobweb = (x, y, d, s = 1) => { for (const a of [.08, .5, .95, 1.4]) pen([[x, y], [x + d * Math.cos(a) * 62 * s, y + Math.sin(a) * 62 * s]], { w: 2.2 }); for (const r of [24, 42, 58]) pen([.08, .3, .5, .72, .95, 1.2, 1.4].map((a, i) => [x + d * Math.cos(a) * r * s * (i % 2 ? .88 : 1), y + Math.sin(a) * r * s * (i % 2 ? .88 : 1)]), { w: 2 }); };
const stool = (x, f, h = 44) => { lines([[x - 20, f - h], [x + 20, f - h]], { w: 6 }); lines([[x - 14, f - h], [x - 18, f - 3]], { w: 4 }); lines([[x + 14, f - h], [x + 18, f - 3]], { w: 4 }); };
const BIG = {
  Web(x, f, w) { ROOM.Web(x, f); // the globe and the one who turns it
    const a = x + 322, b = f - 178; shape([[a, b], [a + 150, b - 4], [a + 152, b + 96], [a + 2, b + 100]], { w: 4.6 }); // the map on the wall, with pins and a string
    for (const q of [[[18, 22], [44, 16], [56, 30], [44, 46], [36, 66], [26, 50], [14, 38]], [[76, 20], [102, 14], [132, 24], [126, 46], [104, 42], [96, 62], [84, 48]], [[112, 64], [134, 62], [136, 76], [118, 80]]]) shape(q.map(([i, j]) => [a + i, b + j]), { sharp: 0, w: 2.8, h: { gap: 7, w: 1.8 } });
    P.trail([[a + 36, b + 36], [a + 66, b + 10], [a + 108, b + 32]], 7, 7); disc(a + 36, b + 36, 5); disc(a + 108, b + 32, 5); cobweb(x + w - 3, f - 197, -1, .95); },
  AI(x, f, w) { const c = x + 92; // a robot that talks, and Blot who listens
    for (const d of [-13, 13]) { lines([[c + d, f - 44], [c + d, f - 8]], { w: 5 }); lines([[c + d - 9, f - 4], [c + d + 11, f - 4]], { w: 6 }); } rect(c - 30, f - 98, 60, 54, { w: 5 }); rect(c - 14, f - 84, 28, 16, { w: 2.8, h: { gap: 5, w: 2 } }); rect(c - 27, f - 146, 54, 42, { w: 5 }); disc(c - 9, f - 126, 5); disc(c + 13, f - 126, 5); lines([[c - 6, f - 113], [c + 12, f - 113]], { w: 3 }); lines([[c, f - 148], [c - 2, f - 166]], { w: 4 }); disc(c - 2, f - 170, 7);
    pen([[c + 31, f - 86], [c + 48, f - 78], [c + 58, f - 96]], { w: 4.6 }); pen([[c - 31, f - 86], [c - 44, f - 68], [c - 40, f - 52]], { w: 4.6 });
    shape([[x + 168, f - 186], [x + 262, f - 189], [x + 268, f - 132], [x + 192, f - 128], [x + 160, f - 108], [x + 170, f - 132]], { w: 4.6 }); const s = []; for (let i = 0; i < 8; i++) { const t = i * Math.PI / 4, q = i % 2 ? 7 : 24; s.push([x + 216 + q * Math.sin(t), f - 159 - q * Math.cos(t)]); } shape(s, { w: 2.4, f: 1 });
    stool(x + 318, f); man(x + 318, f - 50, 37, { ...SIT, al: [.5, 1.1], ar: [.8, 2.3], tip: .2 }, { d: -1, eyes: 2 }); },
  Files(x, f, w) { ROOM.Files(x, f); rect(x + 352, f - 172, 112, 168, { w: 5 }); for (const y of [f - 118, f - 62]) lines([[x + 352, y], [x + 464, y]], { w: 4.4 });
    for (const [a, y, b, h, k] of [[362, 121, 40, 34, 1], [410, 121, 44, 42, 0], [364, 65, 52, 40, 0], [422, 65, 32, 28, 1], [366, 7, 38, 30, 0], [408, 7, 46, 38, 1]]) { rect(x + a, f - y - h, b, h, { w: 3.4, h: k ? { gap: 8, w: 2 } : null }); lines([[x + a + b / 2 - 7, f - y - h / 2], [x + a + b / 2 + 7, f - y - h / 2]], { w: 3.4 }); } },
  Settings(x, f, w) { ROOM.Settings(x + 20, f); const a = x + 396; rect(a - 46, f - 182, 104, 108, { w: 5 }); oval(a + 6, f - 142, 25, 25, { w: 4 }); lines([[a + 6, f - 142], [a + 20, f - 156]], { w: 4 }); for (const [i, k] of [[-28, 20], [-2, 8], [24, 14]]) { lines([[a + i, f - 104], [a + i + 18, f - 104]], { w: 2.6 }); disc(a + i + k * .8, f - 104, 5); }
    for (const [d, b] of [[-20, 0], [6, 1], [32, 0]]) lines([[a + d, f - 74], [a + d, f - 40 + b * 12], [a + d - 26, f - 40 + b * 12], [a + d - 26, f - 4]].slice(0, b ? 2 : 4), { w: 4 }); },
  attic() { const f = FL[0] - 2; // the rest lives here as things: easel (Sketch), projector (Video), kite (Wi-Fi). No table: dt will be a kitchen, later
    box(96, f, 66, 50); box(108, f - 50, 44, 36, { h: 1 }); ROOM.Sketch(112, f); ROOM.Video(440, f);
    shape([[846, f - 172], [892, f - 122], [858, f - 44], [812, f - 108]], { w: 4.6, h: { gap: 13, w: 2.2, from: .5 } }); lines([[846, f - 172], [858, f - 44]], { w: 2.6 }); lines([[812, f - 108], [892, f - 122]], { w: 2.6 }); pen([[858, f - 44], [872, f - 32], [862, f - 20], [884, f - 8], [906, f - 14]], { w: 3 }); for (const [a, b] of [[868, 34], [866, 20]]) lines([[a - 8, f - b - 5], [a + 8, f - b + 5]], { w: 3.4 });
    box(926, f, 72, 46, { h: 1 }); },
};
const PLAN = [[['Web', 530], ['AI', 430]], [['Books', 320], ['Notes', 320], ['Terminal', 320]], [['Files', 490], ['Settings', 470]]];
function home(o = {}) {
  P.clear(); P.reseed(33); if (o.grid !== 0) P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); P.bar();
  write('Sunday 20 December', W / 2, 28, 1.3, { w: 2.8, align: 'center' });
  pen([[0, 20], [10, 4], [30, 6], [44, -12], [72, -10], [80, 6], [104, 6], [110, 20], [110, 20], [0, 20]].map(([a, b]) => [44 + a, 236 + b]), { w: 4 }); for (const [x, y] of [[930, 150], [972, 132], [1006, 160]]) pen([[x - 13, y - 5], [x - 5, y - 8], [x, y], [x, y], [x + 5, y - 8], [x + 13, y - 5]], { w: 3.2 });
  const at = clock(o.time || '9:41');
  if (!o.time) { const y = RIDGE - 5; // the ones who built it: one asleep on the 9, one brings a brick, one paints the pencil
    man(at[0] + 84, y - 300 - 10, 38, { lean: -1.28, tilt: .1, al: [-2.2, -2.9], ar: [.9, 1.75], ll: [2.35, .75], lr: [1.62, 1.5] }, { kind: 'hatch', eyes: 0 }); write('z', at[0] + 50, y - 352, 1.3); write('z', at[0] + 76, y - 366, 1.7);
    const c = man(at[1] + 92, y - FLOOR(31), 31, { lean: -.1, al: [1.25, 1.95], ar: [1.15, 1.9], ll: [-.3, -.35], lr: [.3, .1] }, { d: -1, kind: 'plain' }); P.brick(c.rh[0] - 30, c.rh[1] - 14, 38, 22, { d: 8, n: 2 });
    P.ladder([at[2] + 112, y], [at[2] + 88, y - 262], 40); const m = man(at[2] + 112, y - 188, 37, { lean: .1, al: [1.5, 2.2], ar: [1.7, 2.2], ll: [.7, -.35], lr: [.15, -.2] }, { d: -1, kind: 'cap' }); pen([m.rh, [m.rh[0] - 16, m.rh[1] - 10]], { w: 4 }); }
  // chimney, roof, walls
  shape([[950, 498], [950, 424], [992, 424], [992, 554]], { w: 5, h: { gap: 10, w: 2.2 } }); rect(942, 408, 58, 18, { w: 4.6, f: 1 }); pen([[968, 396], [958, 376], [976, 356], [964, 334], [982, 312]], { w: 3.6 }); pen([[986, 392], [996, 374], [988, 356], [1002, 338]], { w: 3 });
  shape([[168, RIDGE], [904, RIDGE - 1], [1046, FL[0]], [26, FL[0]]], { w: 7, f: null }); fill([[908, RIDGE + 16], [1030, FL[0] - 6], [900, FL[0] - 6], [880, RIDGE + 16]], (x, y) => P.grid[y * W + x] && x < 900 ? 1 : 0); lines([[904, RIDGE - 1], [1046, FL[0]]], { w: 7 }); shape([[150, RIDGE - 4], [922, RIDGE - 5], [926, RIDGE + 8], [146, RIDGE + 9]], { w: 4.5, f: 1 });
  BIG.attic();
  const beam = (y, a, b) => shape([[a, y], [b, y], [b, y + BEAM], [a, y + BEAM]], { w: 5 }), name = (t, x, y) => write(t, x, y + 36, 1.85, { align: 'center' });
  PLAN.forEach((r, j) => { const f = FL[j + 1], top = FL[j] + BEAM; let x = L; r.forEach(([n, w], i) => { if (i) lines([[x, top], [x + 1, f]], { w: 4.6 }); (BIG[n] || ((a, b) => ROOM[n](a, b)))(x, f - 2, w); x += w; }); });
  for (const x of [L, R]) lines([[x, FL[0] + BEAM], [x + (x === L ? -1 : 1), GROUND]], { w: 7 });
  beam(FL[0], 26, 1046); name('more', W / 2, FL[0]); PLAN.forEach((r, j) => { beam(FL[j + 1], L, R); let x = L; r.forEach(([n, w]) => { name(n, x + w / 2, FL[j + 1]); x += w; }); });
  lines([[-6, GROUND + 4], [420, GROUND + 3], [W + 6, GROUND + 5]], { w: 6 }); hatch([[-20, GROUND + 8], [W + 20, GROUND + 8], [W + 20, H + 20], [-20, H + 20]], { gap: 15, w: 2.6, a: -.8 });
  P.png(P.dir + (o.name || 'house.png'));
}
module.exports = { home, clock }; if (require.main === module) { home(); home({ time: '10:25', name: 'house-10-25.png' }); }
