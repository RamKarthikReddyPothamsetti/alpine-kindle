// What stands on the floors further down (blockhouse.js), and what the digger finds. Each draws at x, with its feet at f, in a room w wide.
const P = require('../../round2/src/kit.js'), { WIDE, pen, lines, shape, rect, oval, disc, man, ring, FLOOR } = P, { ROOM } = require('../../round2/src/rooms.js'), { reach, shoulder } = require('./limbs.js');
const stone = (x, y, r) => shape([[x - r, y + r * .3], [x - r * .5, y - r * .7], [x + r * .5, y - r * .8], [x + r, y], [x + r * .5, y + r * .6], [x - r * .6, y + r * .7]], { sharp: 0, w: 4 });
const bone = (x, y, a, s = 1) => { const d = [Math.cos(a) * 17 * s, Math.sin(a) * 17 * s], n = [-Math.sin(a) * 5 * s, Math.cos(a) * 5 * s]; lines([[x - d[0], y - d[1]], [x + d[0], y + d[1]]], { w: 9 * s }); lines([[x - d[0], y - d[1]], [x + d[0], y + d[1]]], { w: 3.4 * s, v: 0 }); for (const q of [-1, 1]) for (const z of [-1, 1]) { const c = [x + q * d[0] + z * n[0], y + q * d[1] + z * n[1]]; oval(c[0], c[1], 5.4 * s, 5.4 * s, { w: 3 }); } };
const worm = (x, y) => { pen([[x, y], [x + 9, y - 8], [x + 19, y - 1], [x + 28, y - 9]], { w: 9, wob: .4 }); pen([[x + 1, y], [x + 9, y - 8], [x + 19, y - 1], [x + 27, y - 9]], { w: 4, wob: .4, v: 0 }); disc(x + 28, y - 11, 1.8); };
// How he dances: his arms and legs (upper, lower), how he leans, how high he jumps.
const DANCE = [[[-1.45, -2.2], [1.1, .4], [-.35, -.1], [.3, .1], -.1, 0], [[-1.4, -2.4], [1.4, 2.4], [-.25, .2], [.25, -.2], 0, 10], [[-1.1, -.4], [1.45, 2.2], [-.3, -.1], [.35, .1], .1, 0], [[-1.4, -2.4], [1.4, 2.4], [-.45, -.7], [.45, .7], 0, 10]];
const THING = {
  Clock(x, f, w) { const c = x + w / 2 + 82, y = f - 176; oval(c, y, 104, 104, { w: 7 }); for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6, r = i % 3 ? 80 : 70; lines([[c + 88 * Math.sin(a), y - 88 * Math.cos(a)], [c + r * Math.sin(a), y - r * Math.cos(a)]], { w: i % 3 ? 4 : 7 }); } lines([[c, y], [c - 46, y - 26]], { w: 8 }); lines([[c, y], [c + 26, y + 62]], { w: 6 }); disc(c, y, 8);
    for (const d of [-1, 1]) { lines([[c + d * 62, y + 88], [c + d * 78, f - 2]], { w: 7 }); oval(c + d * 60, y - 116, 26, 22, { w: 6 }); } lines([[c, y - 106], [c, y - 134]], { w: 6 }); const s = 52, hip = [c - 162, f - FLOOR(s)]; man(...hip, s, { lean: .06, ar: [1.75, 2.1], al: [-.3, -.1] }, { kind: 'plain', eyes: 2 }); },
  Video(x, f, w, { k }) { P.zoom(k, x + (w - 900 * k) / 2 - 10, f); // a small cinema
    shape([[40, -300], [500, -306], [502, -78], [42, -72]], { w: 7 }); shape([[220, -244], [330, -188], [220, -132]], { w: 5, f: 1 }); for (const [i, a] of [[0, 150], [1, 270], [2, 390]]) { P.reseed(360 + i); man(a, -44, 44, { lean: -.06, tilt: -.05, al: [.3, .6], ar: [-.3, -.6], ll: [.2, 0], lr: [-.2, 0], foot: 0 }, { kind: ['plain', 'drop', 'hatch'][i], eyes: 0 }); shape([[a - 38, -62], [a + 38, -63], [a + 40, -4], [a - 40, -3]], { w: 5 }); }
    lines([[760, -124], [728, -3]], { w: 6 }); lines([[780, -124], [816, -3]], { w: 6 }); rect(720, -186, 108, 62, { w: 6, h: { gap: 10 } }); shape([[720, -178], [688, -190], [688, -122], [720, -134]], { w: 5.5 }); oval(744, -216, 28, 28, { w: 5.5 }); oval(806, -216, 28, 28, { w: 5.5 }); for (const c of [744, 806]) disc(c, -216, 6); lines([[674, -176], [522, -250]], { w: 3 }); lines([[674, -140], [522, -110]], { w: 3 }); P.zoom(); },
  // dig: how far the shovel is; hole: how deep he stands in it already; dance: which step. The ball over him: blockhouse.js
  ''(x, f, w, o) { const h = o.high, hole = o.hole || 0, X = x + w * .42;
    P.reseed(570); shape([[x + w - 176, f - 2], [x + w - 150, f - 44], [x + w - 118, f - 72 - hole * 3], [x + w - 84, f - 40], [x + w - 52, f - 4]], { sharp: 0, w: 5 }); for (const [a, b] of [[-128, -26], [-106, -48], [-90, -18]]) disc(x + w + a, f + b, 3.4);
    if (o.dance !== undefined) { // the ball turns: his shovel stands in the heap, and he dances
      const [al, ar, ll, lr, lean, up] = DANCE[o.dance]; P.reseed(580); man(X, f - FLOOR(50) - up, 50, { lean, tilt: lean * 2, al, ar, ll, lr }, { kind: 'cap', eyes: 2 }); lines([[x + w - 112, f - 60], [x + w - 126, f - 138]], { w: 5 }); lines([[x + w - 136, f - 138], [x + w - 116, f - 141]], { w: 6 });
      if (o.found) { P.reseed(590); FIND[o.found](x + 72, f - 4); } return; }
    const q = o.dig || 0, s = 50, lean = [.42, .62, .05][q], hip = [X, f - FLOOR(s) + hole * 8], sh = shoulder(hip, s, lean), tip = [[X + 78, f - 16], [X + 74, f + 1], [X + 92, f - 92]][q], end = [[X + 4, f - 112], [X + 14, f - 104], [X - 18, f - 70]][q].map((z, i) => z + (i ? hole * 5 : 0)), on = k => [end[0] + (tip[0] - end[0]) * k, end[1] + (tip[1] - end[1]) * k];
    P.reseed(580); man(...hip, s, { lean, tilt: -.1, al: reach(sh, on(.12), s), ar: reach(sh, on(.5), s), ll: [-.4, -.3], lr: [.35, .05] }, { kind: 'cap', eyes: 1 }); lines([end, on(.86)], { w: 5 }); const u = [(tip[0] - end[0]), (tip[1] - end[1])], m = Math.hypot(...u), n = [-u[1] / m * 13, u[0] / m * 13], a = on(.8), b = on(1.12); shape([[a[0] + n[0], a[1] + n[1]], [a[0] - n[0], a[1] - n[1]], [b[0] - n[0] * .7, b[1] - n[1] * .7], [b[0] + n[0] * .7, b[1] + n[1] * .7]], { w: 4, f: 1 }); if (q === 2) for (const [i, z] of [[96, -122], [118, -108], [108, -140]]) disc(X + i, f + z, 4.4);
    if (o.found) { P.reseed(590); FIND[o.found](x + 72, f - 4); } },
};
// What he finds, one thing after the other, if somebody keeps him going.
const FIND = {
  bone: (x, f) => bone(x, f - 12, -.25, 1.3),
  boot: (x, f) => shape([[x - 24, f - 52], [x - 2, f - 54], [x, f - 24], [x + 26, f - 16], [x + 27, f], [x - 24, f]], { w: 5, h: { gap: 9 } }),
  phone: (x, f) => { rect(x - 15, f - 58, 30, 56, { w: 5 }); rect(x - 9, f - 51, 18, 15, { w: 3, f: 1 }); for (let i = 0; i < 9; i++) disc(x - 8 + (i % 3) * 8, f - 28 + (i / 3 | 0) * 8, 2.4); lines([[x + 11, f - 58], [x + 12, f - 74]], { w: 5 }); },
  chest: (x, f) => { rect(x - 34, f - 36, 68, 34, { w: 5 }); shape([[x - 34, f - 38], [x - 28, f - 62], [x + 28, f - 64], [x + 34, f - 38]], { w: 5, h: { gap: 9 } }); disc(x, f - 34, 6); for (const [a, b] of [[-46, -78], [0, -92], [44, -80]]) lines([[x + a * .8, f + b * .86], [x + a, f + b]], { w: 3.4 }); },
};
module.exports = { THING, FIND, stone, bone, worm };
