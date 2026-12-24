// Idea 9: Sonnet at home. The first page is a new talk already: the typing line is there, the last talks stand as what he asked. While Sonnet thinks it juggles the three dots.
const K = require('./7-kit.js'), { ICON, sonnet } = require('../../round2/src/insides.js'), { P, snap, type, head, floor, enter, origin, film, still, shape, disc, write, W } = K;
const Z = 2.8, X = 300, F = 612; // sonnet() is .7 of its own measure, the one on Home .84
const TALKS = [['Why is the sky blue?', 'Sunlight is a mix of all colours. Air scatters the …', 'today, 8:50'], ['A quick supper with eggs and spinach', 'Fry an onion, add the spinach, then break four …', 'yesterday'], ['What does fork() do?', 'It makes a second copy of the running program.', '14 Dec']];
// What he said: a bubble with its tail at the lower right, as he sits on that side.
const his = (x, y, h, s) => { P.reseed(s); shape([[x, y + 2], [1012, y], [1016, y + h], [1000, y + h + 1], [1014, y + h + 28], [962, y + h + 2], [x + 2, y + h]], { w: 5 }); };
const said = (t, x, y, w, h, k, s) => { P.reseed(s); shape([[x, y + 2], [x + w, y], [x + w + 3, y + h], [x + 60, y + h + 2], [x - 34, y + h + 34], [x + 4, y + h - 34]], { w: 6 }); write(t, x + w / 2 + 2, y + h / 2 + 6 * k, k, { align: 'center' }); };
const line = t => { P.reseed(84); shape([[40, 1336], [930, 1332], [932, 1414], [42, 1416]], { w: 5 }); P.zoom(.95, 996, 1374); ICON['To Mac'](0, 0); P.zoom(); return [t, 72, 1386, 32]; };
function room(o = {}) {
  head('Sonnet'); P.reseed(20); floor(F); P.reseed(21); P.zoom(Z, X, F); sonnet(0, 0, o); P.zoom(); said('uwu', 560, 306, 270, 140, 4.6, 24);
  const say = [line('Ask something')]; TALKS.forEach(([q, a, d], i) => { const y = 660 + i * 216; his(60, y, 158, 40 + i * 9); say.push([q, 92, y + 62, 36, 'bold'], [a, 92, y + 116, 28], [d, 984, y + 60, 24, 'text', 'r']); });
  type(say); return snap();
}
const SECOND = 'And why is it red in the evening?', ANSWER = ['Sunlight is a mix of all colours. Air scatters the', 'short blue waves far more than the long red ones,', 'so blue light reaches you from every side.'], NEXT = ['In the evening the light comes in low and has a', 'longer way through the air. Most of the blue is lost', 'on that way, and the red is left.'];
// A talk. juggle: how far the three dots are on their round, else Sonnet stands still.
function talk(o = {}) {
  head('Sonnet'); P.reseed(22); const x = 800, f = 212, q = o.juggle; sonnet(x, f, q === undefined ? o : { wave: Math.sin(q * 6 * Math.PI) }); if (o.uwu) said('uwu', x + 108, 66, 104, 54, 1.9, 25);
  if (q !== undefined) for (const i of [0, 1, 2]) { const t = 2 * ((q + i / 3) % 1), u = t % 1; disc(x + (t < 1 ? 1 : -1) * (132 * u - 66), 126 - (t < 1 ? 270 : 170) * u * (1 - u), 9); } // from hand to hand: high to the right, lower back
  const g = P.grid; for (let i = 222 * W; i < g.length; i++) g[i] = 0; // plain white where he reads
  const say = [line(o.typed || 'Ask something')]; his(590, 262, 88, 60); say.push(['Why is the sky blue?', 622, 318, 34]); ANSWER.forEach((t, i) => say.push([t, 60, 456 + i * 54, 35]));
  if (o.asked !== 0) { his(418, 640, 88, 70); say.push([SECOND, 450, 696, 34]); } NEXT.slice(0, o.lines || 0).forEach((t, i) => say.push([t, 60, 834 + i * 54, 35]));
  type(say); return snap();
}
const [hx, hy] = origin('Sonnet'), R = room(), T = talk({ juggle: .25 });
const L = [...enter('Sonnet', .7 * Z / .84, [X, F - 3 * Z], [hx + 139, hy - 5]), [R, 4], room({ blink: 1 }), [R, 2], room({ wave: 1 }), room({ wave: -1 }), [R, 2]];
L.push([talk({ asked: 0 }), 4], [talk({ asked: 0, typed: SECOND }), 3]); // he opens the first talk and asks on
for (let i = 0; i < 10; i++) L.push(talk({ juggle: .25 + i / 9 })); L.push(talk({ lines: 1 }), talk({ lines: 2 }), [talk({ lines: 3, uwu: 1 }), 8]);
film('9-sonnet', L); still('9-sonnet-a', R); still('9-sonnet-b', T);
