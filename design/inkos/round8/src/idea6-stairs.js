// Idea 6, STAIRS: on the first page of Books the book he reads is a flight of stairs, one step a chapter, as long as the chapter is. The reader stands where he stopped; at the top his chair waits. On the Kindle a tap on a step goes to that chapter.
const S = require('./set.js'), { P, W, HOME, snap, press, label, start, type, idea, FLOOR, lines, shape, rect, oval, hatch, disc, man, run, write } = S;
const X0 = 60, X1 = 900, BASE = 940, RISE = 306;
const ALICE = { title: 'Alice in Wonderland', chapter: ['Down the Rabbit-Hole', 'The Pool of Tears', 'A Caucus-Race and a Long Tale', 'The Rabbit Sends in a Little Bill', 'Advice from a Caterpillar', 'Pig and Pepper'], len: [6, 6, 5, 7, 7, 7, 7, 7, 7, 6, 6, 7] };
const SYSTEMS = { title: 'Operating Systems', chapter: { 7: 'The Multi-Level Feedback Queue' }, len: Array.from({ length: 50 }, (_, i) => 8 + i * 7 % 9) };
const steps = b => { const all = b.len.reduce((a, c) => a + c), out = []; let x = X0; b.len.forEach((l, i) => { const w = (X1 - X0) * l / all; out.push([x, BASE - 84 - RISE * i / (b.len.length - 1), w]); x += w; }); return out; };
// at: how far he is, in chapters (4.5 = in the middle of the fifth). Read steps are hatched.
function stairs(b, at) {
  const q = steps(b), few = b.len.length < 20; P.reseed(1000);
  const top = q.flatMap(([x, y, w]) => [[x, y], [x + w, y]]);
  P.fill([[X0, BASE], ...top, [1012, top[top.length - 1][1]], [1012, BASE]], 0);
  q.forEach(([x, y, w], i) => { const part = Math.max(0, Math.min(1, at - i)); if (part) { P.reseed(1010 + i); hatch([[x, y + 3], [x + w * part, y + 3], [x + w * part, few ? BASE - 48 : BASE - 4], [x, few ? BASE - 48 : BASE - 4]], { gap: 15, w: 2.4, skip: 0 }); } if (few && i) { P.reseed(1040 + i); lines([[x, y], [x, BASE - 2]], { w: 2.6 }); } });
  P.reseed(1080); lines([[X0, BASE], ...top], { w: few ? 5.5 : 4.5, wob: .7 });
  q.forEach(([x, , w], i) => { if (few || i % 10 === 9) { P.reseed(1090 + i); if (few) write(i + 1 + '', x + w / 2, BASE - 14, 1.7, { align: 'center' }); else write(i + 1 + '', x + w / 2, BASE + 40, 1.7, { align: 'center' }); } });
  P.reseed(1120); const y = q[q.length - 1][1]; lines([[X1, y], [1012, y]], { w: 5.5 }); lines([[1012, y], [1012, BASE]], { w: 5.5 }); lines([[0, BASE], [500, BASE + 1], [W, BASE]], { w: 5.5 }); // the landing, and his chair on it
  P.zoom(1.05, 962, y - 3); shape([[-44, -118], [-22, -124], [-10, -52], [38, -52], [42, -14], [-34, -12]].map(([a, c]) => [-a, c]), { w: 5, h: { gap: 10 } }); lines([[26, -12], [28, -1]], { w: 5 }); lines([[-36, -12], [-38, -1]], { w: 5 }); P.zoom();
}
const s = 44;
// Where he stands: on the step of his chapter, as far along it as he has read.
const foot = (b, at) => { const q = steps(b)[Math.floor(at)]; return [q[0] + q[2] * (at % 1), q[1]]; };
function reader(x, y, walk) {
  P.reseed(1130); const p = walk === undefined ? { ll: [-.16, -.1], lr: [.16, .1] } : { ll: walk ? [-.4, -.55] : [-.1, -.2], lr: walk ? [.75, .1] : [.2, .1] };
  const m = man(x, y - 2 - FLOOR(s), s, { ...p, lean: .06, tilt: .12, al: [.45, 1.6], ar: [.7, 1.75] }, { kind: 'hatch', eyes: 0 });
  shape([[m.rh[0] - 4, m.rh[1] - 25], [m.rh[0] + 21, m.rh[1] - 30], [m.rh[0] + 26, m.rh[1] - 1], [m.rh[0], m.rh[1] + 4]], { w: 3.6 });
}
// The other books, their covers to the front: [title, what is drawn on it]. x, y: the middle of the drawing.
const COVERS = {
  door: [['The Design', 'of Everyday', 'Things'], (x, y) => { rect(x - 24, y - 40, 50, 80, { w: 4 }); disc(x + 14, y + 4, 5); }],
  bricks: [['Operating', 'Systems'], (x, y) => { for (const k of [0, 1, 2]) rect(x - 50 + k * 14, y + 14 - k * 26, 70, 26, { w: 3.4 }); }],
  hole: [['Alice in', 'Wonderland'], (x, y) => { oval(x, y + 10, 50, 22, { w: 4, f: 1 }); }],
  ball: [['Calvin and', 'Hobbes'], (x, y) => { oval(x, y, 34, 34, { w: 4.5, h: { gap: 13, w: 3.4 } }); }],
  lines: [['Attention', 'Is All You', 'Need'], (x, y) => { for (const k of [0, 22, 44]) lines([[x - 58, y - 14 + k], [x + 58 - k, y - 15 + k]], { w: 6 }); }],
};
const place = i => [66 + i * 244, 1096 + [8, 0, 14, 4][i]];
function cover([rows, art], i) {
  const [x, y] = place(i), w = 204, h = 1376 - y; P.reseed(1200 + i * 20);
  shape([[x, y + 2], [x + w, y], [x + w + 1, y + h], [x + 1, y + h]], { w: 5 }); lines([[x + 20, y + 2], [x + 20, y + h]], { w: 3.4 });
  art(x + 112, y + 206);
  return rows.map((t, n) => [t, x + 38, y + 56 + n * 34, 26, 'bold']);
}
function page(b, at, o = {}) {
  start('Books'); const say = [], n = Math.floor(at), here = o.xy || foot(b, at);
  stairs(b, at);
  P.reseed(1150); P.shape([[60, 418], [290, 415], [288, 492], [62, 490]], { w: 5 }); write('Read on', 175, 468, 2.3, { align: 'center' });
  reader(...here, o.walk);
  say.push([b.title, 60, 312, 46, 'bold'], [`Chapter ${n + 1}: ${b.chapter[n]}`, 60, 366, 31]);
  [COVERS.door, b === SYSTEMS ? COVERS.hole : COVERS.bricks, COVERS.ball, COVERS.lines].forEach((c, i) => say.push(...cover(c, i)));
  P.reseed(1300); shape([[36, 1380], [1036, 1379], [1036, 1400], [36, 1401]], { w: 5 });
  type(say); if (o.cover) { const [x, y] = place(o.cover); press([x + 26, y + 8, 172, 1360 - y]); }
  return snap();
}
const tapped = (() => { P.put(HOME); press(label('Books')); return snap(); })(), A = 4.35, B = 5.45, before = page(ALICE, A), after = page(ALICE, B), other = page(SYSTEMS, 7.5);
const [ax, ay] = foot(ALICE, A), [bx, by] = foot(ALICE, B), edge = steps(ALICE)[5][0], up = [];
for (const [x, y, at, walk] of [[ax + 16, ay, 4.6, 1], [edge - 16, ay, 4.8, 0], [edge + 6, (ay + by) / 2, 5, 1], [bx - 8, by, 5.2, 0]]) up.push(page(ALICE, at, { xy: [x, y], walk }));
const L = [[HOME, 5], tapped, [before, 7], ...up, [after, 9], page(ALICE, B, { cover: 1 }), [other, 12]];
idea('IDEA-6-STAIRS', L, [after, other]);
