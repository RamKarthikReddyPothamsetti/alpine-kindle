// What the rooms of Home show when it is true (his pick, 25 Dec 2026, "Rooms show status"; first drawn in round8/src/2-true.js). One thing for each room, never more: Home gets no fuller.
// The rooms are those of round2/src/life.js; what is added is drawn after them, so that all else stays as it is, dot for dot.
//   Settings.bike: the cable is in, and he rides the gears round (how far). Files.parcel: something new from the computer lies there; Files.porter: it is just being carried in.
//   Sonnet.says: 'done!', an answer he has not seen. Sonnet.bubble 3: a question is under way. Web.snail: no computer. Notes.sheets: 0 to 3 of them on the wall.
const P = require('../../round2/src/kit.js'), { pen, lines, shape, rect, oval, ring, hatch, fill, disc, write, man, run, FLOOR } = P, { LIVE } = require('../../round2/src/life.js'), { reach, shoulder } = require('./limbs.js');
const gear = (cx, cy, r, n, t) => { const p = []; for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI + t, s = Math.PI / n; for (const [d, q] of [[-s * .62, .76], [-s * .4, 1], [s * .4, 1], [s * .62, .76]]) p.push([cx + r * q * Math.cos(a + d), cy + r * q * Math.sin(a + d)]); } shape(p, { w: 4.5 }); hatch(ring(cx, cy, r * .68, r * .68, 18), { gap: 9, from: .55 }); oval(cx, cy, r * .27, r * .27, { w: 4 }); };
// The bicycle on its stand; q: how far the pedals have turned (1: once round). The belt goes from its wheel to the large gear, and that one turns the small one.
function bike(x, f, q) {
  const s = 46, a = q * 2 * Math.PI, hub = [x + 200, f - 40], crank = [x + 134, f - 34], saddle = [x + 152, f - 72], bar = [x + 86, f - 104], hip = [saddle[0] + 1, saddle[1] - 8], lean = .7, big = [x + 318, f - 92];
  P.reseed(410); gear(...big, 62, 10, .1 + a * .2); gear(big[0] + 74, big[1] + 38, 30, 8, .3 - a * .25); P.reseed(420); lines([[x + 90, f - 1], [x + 240, f - 1]], { w: 5 });
  lines([[hub[0], hub[1] - 32], [big[0], big[1] - 20]], { w: 3.4 }); lines([[hub[0], hub[1] + 32], [big[0], big[1] + 20]], { w: 3.4 }); oval(...big, 20, 20, { w: 4 });
  oval(...hub, 33, 33, { w: 5 }); for (let i = 0; i < 3; i++) { const b = a * 1.5 + i * Math.PI / 3; lines([[hub[0] - 28 * Math.cos(b), hub[1] - 28 * Math.sin(b)], [hub[0] + 28 * Math.cos(b), hub[1] + 28 * Math.sin(b)]], { w: 2.2, wob: .3 }); }
  lines([hub, crank, [x + 98, f - 70], saddle, hub], { w: 3.4 }); lines([crank, saddle], { w: 3.4 }); lines([[x + 98, f - 70], bar, [bar[0] - 14, bar[1] + 3]], { w: 5 }); lines([[x + 98, f - 70], [x + 84, f - 6]], { w: 5 }); lines([[x + 58, f - 4], [x + 110, f - 4]], { w: 6 }); lines([[saddle[0] - 14, saddle[1]], [saddle[0] + 16, saddle[1] - 2]], { w: 7 });
  const foot = i => [crank[0] + 11 * Math.cos(-a + i * Math.PI), crank[1] + 11 * Math.sin(-a + i * Math.PI)], sh = shoulder(hip, s, lean, -1), t = { d: -1, arm: 0, bend: 1 };
  P.reseed(430); lines([crank, foot(1)], { w: 4 }); man(...hip, s, { lean, tilt: -.35, foot: 0, ll: reach(hip, foot(1), s, t), lr: reach(hip, foot(0), s, t), al: reach(sh, bar, s, { d: -1, bend: -1 }), ar: reach(sh, [bar[0] - 6, bar[1] + 1], s, { d: -1, bend: -1 }) }, { d: -1, kind: 'bow', eyes: 1, gum: 0, w: 6 }); lines([crank, foot(0)], { w: 4 });
}
const parcel = (cx, cy) => { P.reseed(520); rect(cx - 28, cy - 21, 56, 42, { w: 4.5 }); lines([[cx - 28, cy - 9], [cx + 28, cy - 9]], { w: 3 }); lines([[cx, cy - 20], [cx, cy - 9]], { w: 5 }); };
// He brings it from the right, puts it on the pile and goes. PILE: where it lies.
const PILE = [249, 124], CARRIES = [...[0, 1, 2, 3, 4].map(i => ({ at: 412 - i * 20, step: i, box: 412 - i * 20 })), { at: 322, box: 316 }, { at: 322, box: 282 }, { at: 322, box: PILE[0] }, { at: 322, box: PILE[0], glad: 1 }, ...[0, 1, 2, 3, 4].map(i => ({ at: 332 + i * 20, step: i, box: PILE[0], away: 1 }))];
function porter(x, f, o) { // only he; the parcel belongs to the room
  const s = 40, r = o.step === undefined ? {} : run(o.step * .3), hip = [x + o.at, f - FLOOR(s) + (r.bob || 0) * s], d = o.away ? 1 : -1, sh = shoulder(hip, s, 0, d), hold = !o.away && !o.glad && o.box > PILE[0]; P.reseed(77);
  man(...hip, s, { ...r, lean: 0, tip: 0, ...(hold ? { al: reach(sh, [x + o.box - 22, f - PILE[1] + 22], s, { d, bend: -1 }), ar: reach(sh, [x + o.box + 22, f - PILE[1] + 22], s, { d }) } : o.glad ? { al: [-2, -2.5], ar: [2, 2.5] } : o.away ? {} : { al: [1.7, 2], ar: [1.8, 2.1] }) }, { d, kind: 'cap', eyes: o.glad ? 2 : 1 });
}
const snail = (x, f) => { P.reseed(540); pen([[x - 30, f - 3], [x + 22, f - 3], [x + 38, f - 12], [x + 42, f - 30]], { w: 9 }); oval(x - 2, f - 27, 23, 22, { w: 4.5 }); pen([[x + 12, f - 20], [x + 6, f - 38], [x - 12, f - 36], [x - 14, f - 22], [x - 2, f - 18], [x + 1, f - 27]], { w: 3 }); lines([[x + 41, f - 32], [x + 36, f - 46]], { w: 3 }); lines([[x + 43, f - 32], [x + 51, f - 44]], { w: 3 }); disc(x + 36, f - 47, 3); disc(x + 52, f - 45, 3); };
const sheet = (x, f, a, b) => { shape([[x + a, f - b], [x + a + 30, f - b - 3], [x + a + 32, f - b + 28], [x + a + 2, f - b + 30]], { w: 3 }); lines([[x + a + 8, f - b + 10], [x + a + 22, f - b + 9]], { w: 2 }); lines([[x + a + 8, f - b + 18], [x + a + 18, f - b + 17]], { w: 2 }); };
const ROOMS = {
  Settings: (x, f, o) => o.bike === undefined ? LIVE.Settings(x, f, o) : bike(x - 84, f, o.bike),
  Files(x, f, o) { LIVE.Files(x, f, o); if (o.parcel || o.porter) parcel(x + (o.porter ? o.porter.box : PILE[0]), f - PILE[1]); },
  Sonnet(x, f, o) { LIVE.Sonnet(x, f, o.says ? { ...o, bubble: 0 } : o); if (o.says) { P.reseed(550); write(o.says, x + 248, f - 140, 1.4, { align: 'center' }); } },
  Web(x, f, o) { LIVE.Web(x, f, o); if (o.snail) snail(x + 278, f); },
  Notes(x, f, o) { LIVE.Notes(x, f, o); if (o.sheets === undefined) return; if (o.sheets < 2) fill([[x + 56, f - 168], [x + 104, f - 168], [x + 104, f - 124], [x + 56, f - 124]], 0); if (o.sheets < 1) fill([[x + 16, f - 160], [x + 60, f - 160], [x + 60, f - 114], [x + 16, f - 114]], 0); if (o.sheets > 2) { P.reseed(530); sheet(x, f, 104, 172); } },
};
// The hourglass beside the alarm clock while a timer runs; sand: 3 just begun, 2, 1 nearly over.
function hourglass(x, f, sand) { P.reseed(560); const w = 24, h = 50, y = f - 6 - h, half = u => [[x - w, y - u * h + u * 4], [x + w, y - u * h + u * 4], [x + 3, y], [x - 3, y]]; for (const u of [1, -1]) shape(half(u), { w: 4 }); const q = sand / 4, up = h - 4; if (q) fill([[x - w * q + 2, y - up * q], [x + w * q - 2, y - up * q], [x, y]], 1); const low = 1 - q; if (low) fill([[x - w + 4, f - 12], [x + w - 4, f - 12], [x + w * .35, f - 12 - (h - 14) * low], [x - w * .35, f - 12 - (h - 14) * low]], 1); for (const v of [f - 4, f - 8 - 2 * h + 4]) lines([[x - w - 5, v], [x + w + 5, v]], { w: 7 }); }
// Who walks in front of what stands in the room: drawn by himself, so that both stay closed things with a black side.
const FRONT = { Files: (x, f, o) => o.porter && porter(x, f, o.porter) };
module.exports = { ROOMS, FRONT, CARRIES, hourglass };
