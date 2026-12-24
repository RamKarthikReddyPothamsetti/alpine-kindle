// Idea 1: every minute the old digit goes up on a rope and the new one comes down; a builder on the roof waves it in.
const B = require('./base.js'), { P, page, thing, put, snap, film, still, pen, lines, disc, oval, man, run, reach, shoulder, FLOOR, TOP, W } = B;
const none = page({ time: '9:41', parts: [9, 9, 0] }), one = page({ time: '9:41' }), two = page({ time: '9:42' }), box = [690, 44, 260, TOP - 44 + 4];
const span = (g, y0 = 44, y1 = TOP) => { let l = W, t = 2000, r = 0; for (let y = y0; y < y1; y++) for (let x = box[0]; x < box[0] + box[2]; x++) if (g[y * W + x] !== none[y * W + x]) { l = Math.min(l, x); r = Math.max(r, x); t = Math.min(t, y); } return { l, r, t, c: (l + r) / 2 }; };
const A = thing(one, none, box), C = thing(two, none, box), a = span(one), c = span(two), s = 46, F = TOP - 1;
// The rope: from under the bar to the hook, two strings to the thing.
const rope = (x, y, wide = 0) => { P.reseed(31); lines([[x, 42], [x, y - (wide ? 46 : 0)]], { w: 4, wob: .6 }); if (wide) { lines([[x, y - 46], [x - wide, y + 2]], { w: 3.2, wob: .4 }); lines([[x, y - 46], [x + wide, y + 2]], { w: 3.2, wob: .4 }); disc(x, y - 46, 6); } else { pen([[x, y], [x + 9, y + 10], [x + 1, y + 19], [x - 9, y + 11]], { w: 4.6 }); } };
const builder = (x, p, o = {}) => { P.reseed(77); return man(x, F - FLOOR(s) + (p.bob || 0) * s, s, p, { d: -1, kind: 'cap', eyes: 1, ...o }); };
const X = 962, up = q => ({ lean: -.1, tilt: -.2, al: [-1.95 + q, -2.35 + q], ar: [2 + q, 2.5 + q] }), wait = { al: [-.2, -.1], ar: [.25, .35], tilt: -.2 };
const at = (g, f) => { P.put(g); f(); return snap(); };
const L = [[one, 8]];
for (const [x, t] of [[1032, .1], [1000, .45]]) L.push(at(one, () => builder(x, run(t))));
for (const y of [70, a.t - 40]) L.push(at(one, () => { rope(a.c, y); builder(X, wait); }));
L.push(at(one, () => { rope(a.c, a.t, 26); builder(X, up(0)); }));
for (const dy of [-26, -120, -270, -440]) L.push(at(none, () => { put(A, 0, dy); if (a.t + dy > 60) rope(a.c, a.t + dy, 26); else lines([[a.c, 42], [a.c, 44]], { w: 4 }); builder(X, up(dy % 4 ? .15 : -.1)); }));
L.push(at(none, () => builder(X, { ...wait, ar: [1.2, 2.6] })));
const w = (c.r - c.l) * .3; let story = [];
for (const [i, dy] of [-400, -270, -150, -62, -20, 0].entries()) L.push(at(none, () => { put(C, 0, dy); if (dy < -8) { P.reseed(55); lines([[c.l + 16, TOP + 2 + dy], [c.r - 62, TOP + 1 + dy]], { w: 5 }); } if (c.t + dy > 60) rope(c.c, c.t + dy, w); const sh = shoulder([X, F - FLOOR(s)], s, .3, -1); builder(X, i < 3 ? up(i % 2 ? .15 : -.1) : { lean: .3, ar: reach(sh, [c.r + 6, F - 74 - (i === 3 ? 30 : 0)], s, { d: -1, bend: -1 }), al: reach(sh, [c.r + 6, F - 58], s, { d: -1, bend: -1 }), ll: [-.35, -.4], lr: [.4, .1] }); }));
L.push(at(two, () => { rope(c.c, c.t - 70); builder(X, wait, { eyes: 2 }); }));
L.push(at(two, () => builder(X, { al: [-2, -2.5], ar: [2, 2.5] }, { eyes: 2 })), at(two, () => builder(X, { al: [-2.3, -2.8], ar: [2.3, 2.8] }, { eyes: 2 })), at(two, () => builder(X, { al: [-2, -2.5], ar: [2, 2.5] }, { eyes: 2 })));
for (const [x, t] of [[996, .2], [1030, .55]]) L.push(at(two, () => builder(x, run(t), { d: 1 })));
L.push([two, 12]); film('1-rope', L); const g = L.map(q => Array.isArray(q) ? q[0] : q); still('1-rope-a', g[7]); still('1-rope-b', g[13]);
