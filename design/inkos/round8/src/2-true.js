// Idea 2: the rooms show what is true. While it charges, he pedals and the gears turn; what the Mac sends is carried in and lies in Files; a note more hangs on the wall.
const B = require('./base.js'), { P, page, snap, wipe, empty, film, still, pen, lines, shape, rect, oval, ring, hatch, fill, disc, man, run, reach, shoulder, FLOOR, BOX, GROUND, W } = B, F = 1440;
const gear = (cx, cy, r, n, t) => { const p = []; for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI + t, s = Math.PI / n; for (const [d, q] of [[-s * .62, .76], [-s * .4, 1], [s * .4, 1], [s * .62, .76]]) p.push([cx + r * q * Math.cos(a + d), cy + r * q * Math.sin(a + d)]); } shape(p, { w: 4.5 }); hatch(ring(cx, cy, r * .68, r * .68, 18), { gap: 9, from: .55 }); oval(cx, cy, r * .27, r * .27, { w: 4 }); };
// The bicycle on its stand; q: how far the pedals have turned (1 = once round).
function bike(x, f, q, o = {}) {
  const s = 46, a = q * 2 * Math.PI, hub = [x + 200, f - 40], crank = [x + 134, f - 34], saddle = [x + 152, f - 72], bar = [x + 86, f - 104], hip = [saddle[0] + 1, saddle[1] - 8], lean = .7; lines([[x + 90, f + 2], [x + 240, f + 2]], { w: 5 });
  P.reseed(410); gear(x + 330, f - 92, 66, 11, .1 + a * .42); gear(x + 428, f - 136, 34, 8, .3 - a * .8); // the belt: from the wheel to the big gear
  lines([[hub[0], hub[1] - 32], [x + 330, f - 112]], { w: 3.4 }); lines([[hub[0], hub[1] + 32], [x + 330, f - 72]], { w: 3.4 }); oval(x + 330, f - 92, 20, 20, { w: 4 });
  oval(hub[0], hub[1], 33, 33, { w: 5 }); for (let i = 0; i < 3; i++) { const b = a * 1.6 + i * Math.PI / 3; lines([[hub[0] - 28 * Math.cos(b), hub[1] - 28 * Math.sin(b)], [hub[0] + 28 * Math.cos(b), hub[1] + 28 * Math.sin(b)]], { w: 2.2, wob: .3 }); }
  lines([hub, crank, [x + 98, f - 70], saddle, hub], { w: 3.4 }); lines([crank, saddle], { w: 3.4 }); lines([[x + 98, f - 70], bar, [bar[0] - 14, bar[1] + 3]], { w: 5 }); lines([[x + 98, f - 70], [x + 84, f - 6]], { w: 5 }); lines([[x + 58, f - 4], [x + 110, f - 4]], { w: 6 }); lines([[saddle[0] - 14, saddle[1]], [saddle[0] + 16, saddle[1] - 2]], { w: 7 });
  const foot = i => [crank[0] + 11 * Math.cos(-a + i * Math.PI), crank[1] + 11 * Math.sin(-a + i * Math.PI)]; if (o.nobody) { lines([foot(0), foot(1)], { w: 4 }); return; }
  const sh = shoulder(hip, s, lean, -1), t = { d: -1, arm: 0, bend: 1 };
  lines([crank, foot(1)], { w: 4 }); man(hip[0], hip[1], s, { lean, tilt: -.35, foot: 0, ll: reach(hip, foot(1), s, t), lr: reach(hip, foot(0), s, t), al: reach(sh, bar, s, { d: -1, bend: -1 }), ar: reach(sh, [bar[0] - 6, bar[1] + 1], s, { d: -1, bend: -1 }) }, { d: -1, kind: 'bow', eyes: o.eyes || 1, gum: 0, w: 6 }); lines([crank, foot(0)], { w: 4 });
}
const box3 = (x, f) => { P.reseed(520); rect(x + 300, f - 148, 60, 46, { w: 4.5 }); lines([[x + 300, f - 136], [x + 360, f - 136]], { w: 3 }); rect(x + 318, f - 128, 24, 12, { w: 3 }); }; // the newest one on the pile
const parcel = (cx, cy) => { rect(cx - 30, cy - 23, 60, 46, { w: 4.5 }); lines([[cx - 30, cy - 11], [cx + 30, cy - 11]], { w: 3 }); rect(cx - 12, cy - 3, 24, 12, { w: 3 }); };
const sheet = (x, f, dy = 0) => { P.reseed(530); shape([[x + 104, f - 154 + dy], [x + 134, f - 158 + dy], [x + 136, f - 126 + dy], [x + 106, f - 124 + dy]], { w: 3 }); lines([[x + 112, f - 144 + dy], [x + 127, f - 145 + dy]], { w: 2 }); lines([[x + 112, f - 136 + dy], [x + 123, f - 137 + dy]], { w: 2 }); };
const HOUSE = page(), [fx, fw, , fh] = [BOX.Files[0], BOX.Files[1], 0, BOX.Files[3]], ff = fw + fh - 2, [nx, nw, , nh] = BOX.Notes, nf = nw + nh - 2;
const porter = (x, t, o = {}) => { P.reseed(77); const s = 40, r = t === null ? {} : run(t), hip = [x, F - FLOOR(s) + (r.bob || 0) * s], lean = t === null ? 0 : .12, sh = shoulder(hip, s, lean), at = o.at || [x + 30, hip[1] - 26]; if (o.empty) return man(...hip, s, r, { d: o.d || 1, kind: 'cap' }); parcel(...at); man(...hip, s, { ...r, lean, tip: 0, al: reach(sh, [at[0] - 26, at[1] + 20], s), ar: reach(sh, [at[0] - 8, at[1] + 24], s) }, { d: 1, kind: 'cap' }); };
const S = (o, f) => { P.put(HOUSE); if (o.bike !== undefined) { const [x, fl] = empty('Settings'); bike(x, fl, o.bike, o); } if (o.box) box3(fx, ff); if (o.note !== undefined) sheet(nx, nf, o.note); if (f) f(); return snap(); };
const L = [[HOUSE, 6]]; let q = 0; const ride = () => q += .125; const X = fx + 330;
for (let i = 0; i < 7; i++) L.push(S({ bike: ride() }));                                      // the cable is in: he rides
for (let i = 0; i < 7; i++) L.push(S({ bike: ride() }, () => porter(-30 + i * 62, i * .37)));   // a file comes from the Mac
L.push(S({ bike: ride() }, () => porter(X - 6, null, { at: [X, F - 128] }))); for (const y of [F - 176, 1262, 1170]) L.push(S({ bike: ride() }, () => { P.reseed(78); const s = 40, h = [X - 6, F - FLOOR(s)]; man(...h, s, { al: [-2.5, -2.8], ar: [2.4, 2.8], tilt: -.2 }, { kind: 'cap' }); P.reseed(79); parcel(X, y); }));
for (let i = 0; i < 7; i++) L.push(S({ bike: ride(), box: 1 }, () => porter(X - 40 - i * 62, i * .4, { empty: 1, d: -1 })));
for (const dy of [36, 14, -4, 0]) L.push(S({ bike: ride(), box: 1, note: dy })); for (let i = 0; i < 6; i++) L.push(S({ bike: ride(), box: 1, note: 0 }));
const end = S({ bike: q, box: 1, note: 0, eyes: 2 }); L.push([end, 10]); film('2-true', L); still('2-true-a', L[10]); still('2-true-b', end);
