// Idea 10: Web is the room with the globe. His favourites are the arms of a signpost, so any name fits; what he saved to read without Wi-Fi is in the suitcase.
const K = require('./7-kit.js'), { P, snap, type, head, floor, enter, film, still, pen, lines, shape, ring, man, reach, shoulder } = K;
const Z = 2.4, X = -40, F = 1330, POST = 640;
const ARMS = [['Wikipedia', 1], ['Weather', -1], ['Hacker News', 1], ['Campus library', -1], ['Recipes', 1]];
// The scene of Home. spin: how far the globe has turned (1 = one line on), push: his arm goes with it.
function globe({ spin = 0, push = 0 } = {}) {
  P.reseed(20); P.zoom(Z, X, F); shape(ring(176, -98, 60, 60, 40), { w: 5 }); for (const i of [0, 1, 2, 3]) { const k = Math.cos(Math.PI * ((i + .5 + spin) % 4) / 4); pen([[176 + 4 * k, -157], [176 + 60 * k, -98], [176 + 4 * k, -39]], { w: 2 }); }
  for (const [a, b] of [[-34, 49], [0, 60], [34, 49]]) pen([[176 - b, -98 + a], [176, -92 + a], [176 + b, -98 + a]], { w: 2 });
  pen([[148, -168], [222, -160], [252, -98], [222, -36], [176, -26]], { w: 5 }); lines([[176, -28], [176, -4]], { w: 6 }); lines([[138, -4], [216, -4]], { w: 7 });
  const s = 36, hip = [86, -43], lean = .1 + .1 * push, sh = shoulder(hip, s, lean); man(...hip, s, { lean, ar: reach(sh, [121 + 4 * push, -65 + 7 * push], s), al: [-.4, -.2], ll: [-.3, -.2], lr: [.25, .15] }, { kind: 'plain', eyes: push ? 2 : 1 }); P.zoom();
}
function room(o = {}) {
  head('Web'); P.reseed(12); shape([[376, 116], [1016, 113], [1014, 178], [378, 180]], { w: 5 }); const say = [[o.address || 'Type an address or a question', 402, 157, 28]];
  globe(o); P.reseed(14); floor(F); P.reseed(30); shape([[POST - 11, 262], [POST + 11, 261], [POST + 12, F], [POST - 11, F]], { w: 5.5 });
  ARMS.forEach(([t, d], i) => { const y = 296 + i * 122, on = o.on === i; P.reseed(40 + i * 11); shape([[POST - d * 44, y], [POST + d * 300, y - 3], [POST + d * 352, y + 45], [POST + d * 302, y + 92], [POST - d * 42, y + 94]], { w: 6, f: on ? 1 : 0 }); if (!on) say.push([t, POST + d * 134, y + 59, 36, 'bold', 'c']); });
  P.reseed(120); shape([[760, F - 168], [1000, F - 170], [1002, F - 3], [762, F - 3]], { w: 6 }); pen([[846, F - 170], [848, F - 200], [848, F - 200], [914, F - 201], [914, F - 201], [916, F - 171]], { w: 7 }); for (const x of [792, 970]) lines([[x, F - 168], [x + 1, F - 4]], { w: 4 }); say.push(['Saved pages', 881, F - 78, 25, 'bold', 'c']);
  type(say); if (o.on !== undefined) type([[ARMS[o.on][0], POST + ARMS[o.on][1] * 134, 296 + o.on * 122 + 59, 36, 'bold', 'c']], 0); return snap();
}
const R = room(), L = [...enter('Web', Z, [X, F]), [R, 6]];
for (const [spin, push] of [[.25, .5], [.55, 1], [.8, 1], [.95, .5]]) L.push(room({ spin, push })); L.push([R, 7], [room({ on: 0 }), 2], [room({ on: 0, address: 'wikipedia.org' }), 7]);
film('10-web', L); still('10-web-a', R);
