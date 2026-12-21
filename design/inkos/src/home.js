const P = require('./parts.js'), { W, H, pen, lines, write, man, run, ICON } = P;
const XS = [196, 428, 660, 900], R1 = 926, R2 = 1200, F1 = 996, F2 = 1270, G0 = 612; // icon rows, their floors, the ground of the clock
const APPS = [['dt', 'Notes', 'Books', 'Web'], ['Terminal', 'Sketch', 'Files', 'Settings']];
function scene(o = {}) { // everything that stands still
  P.clear(); P.reseed(10); if (process.env.GRID !== '0') P.paper(); P.bar();
  lines([[60, G0], [400, G0 + 2], [760, G0 - 2], [1030, G0]], { w: 5 });
  // 9: toy bricks of mixed sizes
  P.bricks(112, G0 - 2, [[[0, 3], [3, 2]], [[4, 1.5]], [[3.8, 1.5]], [[.2, 2], [2.2, 3.2]], [[0, 1.6], [3.9, 1.4]], [[.1, 1.4], [3.8, 1.6]], [[.3, 3], [3.3, 1.7]]], 40, 48);
  // the colon: two blots
  P.oval(398, 478, 17, 16, { f: 1 }); P.oval(400, 570, 18, 15, { f: 1 }); P.disc(424, 590, 4); P.disc(378, 494, 3);
  // 4: planks
  P.plank([610, 250], [478, 470], 40, { knot: .5 }); P.plank([462, 482], [708, 474], 42, { knot: .7 }); P.plank([636, 384], [632, 606], 42, { knot: .3 });
  // 1: a pencil that stands on its tip
  P.pencil(838, 232, G0 - 2, 74); pen([[838, G0 + 4], [862, G0 + 16], [900, G0 + 12], [930, G0 + 20], [974, G0 + 10]], { w: 4 });
  P.ladder([950, G0 - 2], [884, 296], 42);
  write('Sunday 20 December', 112, 712, 3.1); pen([[112, 732], [260, 728], [470, 735], [588, 730]], { w: 4, taper: 3 });
  APPS.forEach((r, j) => r.forEach((n, i) => { if (n !== 'Settings') ICON[n](XS[i], (j ? R2 : R1) + ({ Web: -14, Files: 8, Sketch: 6 }[n] || 0)); }));
  for (const f of [F1, F2]) lines([[60, f], [380, f + 2], [700, f - 2], [1030, f]], { w: 5 });
  APPS.forEach((r, j) => r.forEach((n, i) => write(n, XS[i], (j ? F2 : F1) + 42, 2.05, { align: 'center' })));
  if (!o.empty) write('dt: 2 wait for you', 112, 1404, 2.3);
  // the corner that turns the page
  P.shape([[W + 8, 1318], [W - 116, H + 8], [W + 8, H + 8]], { f: 0, w: 4 }); P.shape([[W + 6, 1322], [W - 112, H + 6], [W - 104, 1352]], { w: 5, h: { gap: 10, from: .5 } }); write('more', W - 128, 1420, 2, { align: 'right' });
}
// Who lives here. Every one of them is a small box on the screen, so it can move while the page stands still.
const WHO = {
  sleeper(z = 0) { man(214, 251, 42, { lean: -1.28, tilt: .1, al: [-2.2, -2.9], ar: [.9, 1.75], ll: [2.35, .75], lr: [1.62, 1.5] }, { kind: 'hatch', eyes: 0 }); [[176, 178, 1.1], [200, 148, 1.5], [232, 112, 2]].forEach(([x, y, k], i) => { if (i < 1 + z % 4) write('z', x, y, k); }); },
  painter(h = 0) { const c = man(906, 396, 38, { lean: .1, al: [1.5, 2.2], ar: [1.5 + .45 * h, 2 + .6 * h], ll: [.75, -.35], lr: [.15, -.2] }, { d: -1, kind: 'cap' }); pen([c.rh, [c.rh[0] - 20, c.rh[1] - 12]], { w: 4 }); P.shape([[c.rh[0] - 18, c.rh[1] - 18], [c.rh[0] - 15, c.rh[1] - 4], [c.rh[0] - 34, c.rh[1] - 14]], { w: 3, f: 1 }); },
  carrier(t = .1, x = 560, d = -1) { const r = run(t), m = a => a.map(v => v * .5), c = man(x, G0 - 41 + r.bob * 12, 33, d < 0 ? { lean: -.1, al: [1.25, 1.95], ar: [1.15, 1.9], ll: m(r.ll), lr: m(r.lr) } : { al: m(r.al), ar: m(r.ar), ll: m(r.ll), lr: m(r.lr) }, { d, kind: 'plain' }); if (d < 0) P.brick(c.rh[0] - 34, c.rh[1] - 14, 42, 22, { d: 8, n: 2 }); },
  pusher(t = .1, turn = 0) { ICON.Settings(XS[3] + 8, R2, turn); const r = run(t), m = a => a.map(v => v * .6 - .25); man(XS[3] - 92, F2 - 48, 40, { lean: .5, al: [1.45, 1.75], ar: [1.6, 1.5], ll: m(r.ll), lr: m(r.lr), tilt: -.2 }, { kind: 'bow', eyes: 2 }); },
  blot(x = 540, t = .3, up = 0, floor = F1, d = 1, eyes = 1) { const q = run(t); man(x, floor - 57 + q.bob * 44 - up, 46, q, { d, eyes }); },
};
module.exports = { scene, WHO, XS, R1, R2, F1, F2, G0 };
const WAY = [[520, 112], [640, 92], [780, 96], [930, 108], [1034, 190], [1044, 420], [1030, 610], [960, 742], [840, 800], [776, 900], [772, 1080], [770, 1260], [726, 1366], [602, 1392]];
module.exports.WAY = WAY;
if (require.main === module) { scene(); P.trail(WAY); P.plane(566, 1394, 34, Math.PI + .08); for (const k in WHO) WHO[k](k === 'sleeper' ? 2 : undefined); P.png(P.out + 'home.png'); }
