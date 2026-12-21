// Home, bigger: the house from edge to edge on squared paper, eight rooms, every thing as large as its room allows; "more" is the last room.
const P = require('./kit.js'), T = require('./things.js'), { W, H, pen, lines, shape, rect, oval, write, man, disc } = P, { ROOM } = require('./rooms.js'), { AI } = require('./calm.js');
const L = 24, R = 1048, ROOF = 494, BAND = 50, RH = 216, FL = [0, 1, 2].map(i => ROOF + BAND + RH + i * (RH + BAND)), GROUND = FL[2] + BAND, K = 1.14;
// more: a door, a little open, somebody looks out
const MORE = (x, f) => { shape([[x + 92, f - 176], [x + 236, f - 178], [x + 238, f - 2], [x + 92, f - 2]], { w: 6 }); P.fill([[x + 102, f - 166], [x + 228, f - 168], [x + 228, f - 4], [x + 102, f - 4]], 1); man(x + 196, f - 50, 38, { lean: .1, al: [.4, 1.2], ar: [1.1, 2.4] }, { d: 1, kind: 'plain', eyes: 2 }); shape([[x + 102, f - 168], [x + 176, f - 152], [x + 176, f + 2], [x + 102, f - 4]], { w: 5.5 }); disc(x + 162, f - 74, 6); lines([[x + 116, f - 146], [x + 162, f - 136], [x + 162, f - 98], [x + 116, f - 102], [x + 116, f - 146]], { w: 3 }); };
const PLAN = [[['Web', 560], ['AI', 464]], [['Books', 342], ['Notes', 341], ['Terminal', 341]], [['Files', 342], ['Settings', 341], ['more', 341]]];
// where the drawing in a room begins and ends, so that it can stand in the middle
const SPAN = { Web: [54, 252], AI: [64, 300], Books: [18, 292], Notes: [22, 300], Terminal: [24, 296], Files: [30, 296], Settings: [24, 314], more: [88, 242] };
function clock(t, h = 366) { const ds = [...t.replace(':', '')], n = ds.length, w = c => c === '1' ? (n > 3 ? 108 : 120) : n > 3 ? 196 : 244, gap = n > 3 ? 40 : 84, tot = ds.reduce((a, c) => a + w(c), 0) + 64 + (n - 1) * gap, y = ROOF - 5, at = []; let x = (W - tot) / 2; ds.forEach((c, i) => { if (i === n - 2) { oval(x + 4, y - 226, 23, 22, { f: 1 }); oval(x + 6, y - 78, 24, 22, { f: 1 }); x += 64; } if (i < n - 2) T.bricks(c, x, y, w(c), h); else if (i === n - 2) T.planks(c, x + 20, y - 4, w(c) - 40, h - 12); else T.pencils(c, x + 6, y, w(c) - 20, h); at.push(x); x += w(c) + gap; }); return at; }
function home(o = {}) {
  P.clear(); P.reseed(20); P.paper({ gap: 48, left: 84, margin: 0, top: 40 }); P.bar();
  const at = clock(o.time || '9:41'); if (!o.time) { const y = ROOF - 5 - 366; man(at[0] + 108, y - 12, 40, { lean: -1.28, tilt: .1, al: [-2.2, -2.9], ar: [.9, 1.75], ll: [2.35, .75], lr: [1.62, 1.5] }, { kind: 'hatch', eyes: 0 }); write('z', at[0] + 24, y - 24, 1.4); write('z', at[0] - 4, y - 44, 1.9); }
  shape([[L - 14, ROOF], [R + 14, ROOF - 1], [R + 14, ROOF + BAND], [L - 14, ROOF + BAND]], { w: 6 }); write('Sunday 20 December', W / 2, ROOF + 37, 1.9, { align: 'center' });
  PLAN.forEach((r, j) => { const top = j ? FL[j - 1] + BAND : ROOF + BAND; let x = L; shape([[L, FL[j]], [R, FL[j]], [R, FL[j] + BAND], [L, FL[j] + BAND]], { w: 5.5 }); r.forEach(([n, w], i) => { if (i) lines([[x, top], [x + 1, FL[j]]], { w: 4.6 }); write(n, x + w / 2, FL[j] + 37, 2, { align: 'center' }); const [a, b] = SPAN[n], f = FL[j] - 2; P.zoom(K, x + (w - K * (a + b)) / 2, f); (n === 'AI' ? AI : n === 'more' ? MORE : ROOM[n])(0, 0); P.zoom(); x += w; }); });
  for (const x of [L, R]) lines([[x, ROOF + BAND], [x + (x === L ? -1 : 1), GROUND]], { w: 7 });
  lines([[-6, GROUND + 4], [300, GROUND + 3], [W + 6, GROUND + 4]], { w: 6 });
  P.png(P.dir + (o.name || 'big.png'));
}
module.exports = { home, clock }; if (require.main === module) { home(); home({ time: '10:25', name: 'big-10-25.png' }); }
