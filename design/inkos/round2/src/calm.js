// Home: the house he liked (../../house), with his eight entries and the clock built of things. One thing and at most one person in a room; much white.
const P = require('./kit.js'), T = require('./things.js'), { W, H, pen, lines, shape, rect, oval, write, man, disc, FLOOR } = P, { ROOM } = require('./rooms.js');
const L = 56, R = 1016, ROOF = 500, BAND = 50, RH = 188, FL = [0, 1, 2].map(i => ROOF + BAND + RH + i * (RH + BAND)), GROUND = FL[2] + BAND;
const AI = (x, f) => { const c = x + 112; for (const d of [-14, 14]) { lines([[c + d, f - 46], [c + d, f - 8]], { w: 5 }); lines([[c + d - 10, f - 4], [c + d + 11, f - 4]], { w: 6 }); } rect(c - 32, f - 102, 64, 56, { w: 5 }); rect(c - 28, f - 152, 56, 44, { w: 5 }); disc(c - 9, f - 131, 5.5); disc(c + 14, f - 131, 5.5); lines([[c - 5, f - 117], [c + 12, f - 117]], { w: 3 }); lines([[c, f - 154], [c - 2, f - 168]], { w: 4 }); disc(c - 2, f - 172, 7);
  pen([[c + 33, f - 90], [c + 52, f - 82], [c + 62, f - 102]], { w: 5 }); pen([[c - 33, f - 90], [c - 46, f - 70], [c - 42, f - 54]], { w: 5 });
  shape([[c + 88, f - 170], [c + 182, f - 173], [c + 187, f - 112], [c + 112, f - 108], [c + 80, f - 88], [c + 90, f - 112]], { w: 4.8 }); const s = []; for (let i = 0; i < 8; i++) { const t = i * Math.PI / 4, q = i % 2 ? 7 : 24; s.push([c + 137 + q * Math.sin(t), f - 141 - q * Math.cos(t)]); } shape(s, { w: 2.4, f: 1 }); };
const PLAN = [[['Web', 480], ['AI', 480]], [['Books', 320], ['Notes', 320], ['Terminal', 320]], [['Files', 480], ['Settings', 480]]];
// hours of bricks, tens of planks, the last digit of pencils
function clock(t, h = 344) { const ds = [...t.replace(':', '')], n = ds.length, w = c => c === '1' ? 100 : n > 3 ? 178 : 208, gap = n > 3 ? 34 : 52, tot = ds.reduce((a, c) => a + w(c), 0) + 64 + (n - 1) * gap, y = ROOF - 5, at = []; let x = (W - tot) / 2; ds.forEach((c, i) => { if (i === n - 2) { oval(x + 10, y - 212, 21, 20, { f: 1 }); oval(x + 12, y - 74, 22, 20, { f: 1 }); x += 64; } if (i < n - 2) T.bricks(c, x, y, w(c), h); else if (i === n - 2) T.planks(c, x + 20, y - 4, w(c) - 40, h - 12); else T.pencils(c, x + 6, y, w(c) - 20, h); at.push(x); x += w(c) + gap; }); return at; }
function home(o = {}) {
  P.clear(); P.reseed(20); if (o.grid) P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); P.bar();
  const at = clock(o.time || '9:41'); if (!o.time) { const y = ROOF - 5 - 344; man(at[0] + 92, y - 12, 40, { lean: -1.28, tilt: .1, al: [-2.2, -2.9], ar: [.9, 1.75], ll: [2.35, .75], lr: [1.62, 1.5] }, { kind: 'hatch', eyes: 0 }); write('z', at[0] + 58, y - 56, 1.4); write('z', at[0] + 86, y - 78, 1.9); }
  shape([[L - 22, ROOF], [R + 22, ROOF - 1], [R + 22, ROOF + BAND], [L - 22, ROOF + BAND]], { w: 5.5 }); write('Sunday 20 December', W / 2, ROOF + 37, 1.85, { align: 'center' });
  PLAN.forEach((r, j) => { const top = j ? FL[j - 1] + BAND : ROOF + BAND; let x = L; shape([[L, FL[j]], [R, FL[j]], [R, FL[j] + BAND], [L, FL[j] + BAND]], { w: 5 }); r.forEach(([n, w], i) => { if (i) lines([[x, top], [x + 1, FL[j]]], { w: 4.2 }); write(n, x + w / 2, FL[j] + 37, 1.9, { align: 'center' }); (n === 'AI' ? AI : ROOM[n])(x + (w - 320) / 2, FL[j] - 2); x += w; }); });
  for (const x of [L, R]) lines([[x, ROOF + BAND], [x + (x === L ? -1 : 1), GROUND]], { w: 6 });
  lines([[-6, GROUND + 4], [300, GROUND + 3], [W + 6, GROUND + 4]], { w: 5.5 }); // the garden: a sign to everything else
  lines([[868, GROUND + 6], [868, GROUND + 118]], { w: 7 }); shape([[778, GROUND + 30], [954, GROUND + 28], [986, GROUND + 61], [956, GROUND + 94], [780, GROUND + 96]], { w: 5.5 }); write('more', 862, GROUND + 74, 2.3, { align: 'center' }); pen([[860, GROUND + 122], [876, GROUND + 121]], { w: 4 }); 
  P.png(P.dir + (o.name || 'calm.png'));
}
module.exports = { home, clock, AI }; if (require.main === module) { home(); home({ time: '10:25', name: 'calm-10-25.png' }); home({ grid: 1, name: 'calm-grid.png' }); }
