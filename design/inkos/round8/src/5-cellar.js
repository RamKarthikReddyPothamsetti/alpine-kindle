// Idea 5: "more" is under the house. He pulls the page up and the ground comes, and the cellar: one tall drawing instead of two pages.
const B = require('./base.js'), R = require('../../round2/src/rooms.js').ROOM, { P, page, snap, film, still, pen, lines, shape, rect, oval, ring, hatch, fill, disc, write, man, run, reach, shoulder, FLOOR, W, H, PAPER, GROUND } = B;
const L0 = 56, R0 = 1016, HOUSE = page({ more: 0 }), CUT = GROUND - 10; // so many rows the page goes up
const earth = [[24, 250], [30, 470], [22, 760], [34, 1010], [26, 1240], [1046, 330], [1040, 600], [1050, 860], [1042, 1130], [1048, 1330]];
const stone = (x, y, r) => shape([[x - r, y + r * .3], [x - r * .5, y - r * .7], [x + r * .5, y - r * .8], [x + r, y], [x + r * .5, y + r * .6], [x - r * .6, y + r * .7]], { sharp: 0, w: 4 });
function cellar(o = {}) { P.put(PAPER); const g = P.grid; for (let y = 0; y < 41; y++) for (let x = 0; x < W; x++) g[y * W + x] = HOUSE[y * W + x];
  // above: the foot of the house, as far as it is still to be seen
  const gy = 122; for (let y = 41; y < 130; y++) for (let x = 0; x < W; x++) g[y * W + x] = HOUSE[(y + GROUND - 118) * W + x];
  // the cellar: three floors, each as high as a third of the page
  const FL = [510, 910, 1310], RH = 336, ROW = [[['Sketch', 480], ['Clock', 480]], [['Video', 960]], [['Wi-Fi', 480], ['Illusions', 480]]];
  lines([[L0, gy + 48], [R0, gy + 48]], { w: 6 }); for (const x of [L0, R0]) lines([[x, gy + 48], [x + 1, FL[2] + 56]], { w: 6 });
  earth.forEach(([x, y], i) => { P.reseed(40 + i); if (i % 3 === 2) { lines([[x - 8, y], [x + 8, y - 3]], { w: 3.4 }); lines([[x - 5, y + 12], [x + 6, y + 10]], { w: 3.4 }); } else stone(x, y, i % 3 ? 9 : 13); }); for (const x of [150, 420, 640, 960]) { P.reseed(x); lines([[x, gy + 14], [x + 14, gy + 26]], { w: 3.4 }); lines([[x + 34, gy + 20], [x + 48, gy + 14]], { w: 3.4 }); }
  // the way down: a ladder through the ground
  P.reseed(90); fill([[578, gy + 4], [636, gy + 4], [636, gy + 51], [578, gy + 51]], 0); lines([[584, gy + 2], [586, FL[0] - 4]], { w: 5.5 }); lines([[630, gy + 2], [632, FL[0] - 4]], { w: 5.5 }); for (let y = gy + 22; y < FL[0] - 10; y += 30) lines([[586, y], [631, y - 1]], { w: 5 });
  ROW.forEach((r, j) => { let x = L0; const f = FL[j]; P.reseed(200 + j * 40); shape([[L0, f], [R0, f], [R0, f + 56], [L0, f + 56]], { w: 5.5 }); r.forEach(([n, w], i) => { if (i && j) lines([[x, f - RH - 8], [x + 1, f]], { w: 4.6 }); write(n, x + w / 2 + (j ? 0 : i ? 24 : -24), f + 41, 2.25, { align: 'center' }); P.reseed(300 + j * 40 + i * 17); THING[n](x, f - 2, o); x += w; }); });
  return snap(); }
const THING = {
  Sketch(x, f) { P.zoom(1.62, x + 4, f); R.Sketch(0, 0); P.zoom(); },
  Clock(x, f, o) { const X = x + 322, y = f - 176; // a big wall clock, and somebody who winds it up
    oval(X, y, 104, 104, { w: 7 }); for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; lines([[X + 88 * Math.sin(a), y - 88 * Math.cos(a)], [X + (i % 3 ? 80 : 70) * Math.sin(a), y - (i % 3 ? 80 : 70) * Math.cos(a)]], { w: i % 3 ? 4 : 7 }); } lines([[X, y], [X - 46, y - 26]], { w: 8 }); lines([[X, y], [X + 26, y + 62]], { w: 6 }); disc(X, y, 8); for (const d of [-1, 1]) { lines([[X + d * 62, y + 88], [X + d * 78, f - 2]], { w: 7 }); oval(X + d * 60, y - 116, 26, 22, { w: 6 }); } lines([[X, y - 106], [X, y - 134]], { w: 6 });
    const s = 52, hip = [x + 160, f - FLOOR(s)], sh = shoulder(hip, s, .1); man(...hip, s, { lean: .1, ar: reach(sh, [x + 206, f - 112], s), al: [-.3, -.1] }, { kind: 'plain', eyes: 2 }); },
  Video(x, f, o) { // a small cinema
    shape([[x + 60, f - 300], [x + 520, f - 306], [x + 522, f - 78], [x + 62, f - 72]], { w: 7 }); shape([[x + 240, f - 244], [x + 350, f - 188], [x + 240, f - 132]], { w: 5, f: 1 });
    for (const [i, a] of [[0, 170], [1, 290], [2, 410]]) { P.reseed(360 + i); const k = ['plain', 'drop', 'hatch'][i]; man(x + a, f - 44, 44, { lean: -.06, tilt: -.05, al: [.3, .6], ar: [-.3, -.6], ll: [.2, 0], lr: [-.2, 0], foot: 0 }, { kind: k, eyes: 0 }); shape([[x + a - 38, f - 62], [x + a + 38, f - 63], [x + a + 40, f - 4], [x + a - 40, f - 3]], { w: 5 }); }
    lines([[x + 780, f - 124], [x + 748, f - 3]], { w: 6 }); lines([[x + 800, f - 124], [x + 836, f - 3]], { w: 6 }); rect(x + 740, f - 186, 108, 62, { w: 6, h: { gap: 10 } }); shape([[x + 740, f - 178], [x + 708, f - 190], [x + 708, f - 122], [x + 740, f - 134]], { w: 5.5 }); oval(x + 764, f - 216, 28, 28, { w: 5.5 }); oval(x + 826, f - 216, 28, 28, { w: 5.5 }); for (const c of [764, 826]) disc(x + c, f - 216, 6); lines([[x + 694, f - 176], [x + 542, f - 250]], { w: 3 }); lines([[x + 694, f - 140], [x + 542, f - 110]], { w: 3 }); },
  'Wi-Fi'(x, f) { const s = 58, X = x + 160, m = man(X, f - FLOOR(s), s, { al: [-.3, -.1], ar: [2.1, 2.5] }, { kind: 'plain', eyes: 2 }); lines([m.rh, [m.rh[0] + 22, m.rh[1] - 40]], { w: 6 }); disc(m.rh[0] + 23, m.rh[1] - 44, 8); for (const r of [40, 72, 104]) pen([.1, .85, 1.6].map(a => [m.rh[0] + 24 + r * Math.sin(a), m.rh[1] - 44 - r * Math.cos(a)]), { w: 6.5 }); },
  Illusions(x, f) { const X = x + 240, y = f - 168; for (let i = 0; i < 6; i++) { const r = 142 - i * 24; P.reseed(500 + i); shape(ring(X + (i % 2 ? 5 : -5) * (i / 3), y + i * 3, r, r * .98, 26), { sharp: 0, w: 4, f: i % 2 ? 0 : 1 }); } },
};
if (require.main === module) {
  const DOWN = cellar(), full = page(), tall = new Uint8Array(W * (H + CUT)); // the whole drawing, one below the other
  for (let y = 0; y < GROUND; y++) for (let x = 0; x < W; x++) tall[y * W + x] = HOUSE[y * W + x];
  const at = q => { const o = new Uint8Array(W * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const Y = y + q; let v; if (y < 41) v = full[y * W + x]; else if (Y < GROUND - 60) v = HOUSE[Y * W + x]; else { const c = Y - (GROUND - 118) ; v = c < 41 ? HOUSE[Math.min(Y, H - 1) * W + x] : c < H ? DOWN[c * W + x] : PAPER[y * W + x]; } o[y * W + x] = v; } return o; };
  const END = GROUND - 118, L = [[full, 7]]; for (const t of [.06, .2, .4, .6, .77, .9, .97]) L.push(at(Math.round(END * t))); L.push([DOWN, 14]); for (const t of [.94, .8, .55, .3, .12, .03]) L.push(at(Math.round(END * t))); L.push([full, 6]); film('5-cellar', L); still('5-cellar-a', at(Math.round(END * .42))); still('5-cellar-b', DOWN); }
