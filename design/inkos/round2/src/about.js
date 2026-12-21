// Six drafts for the icon of "This Kindle", each as big as in the list of Settings, and large beside it.
const P = require('./kit.js'), { W, H, pen, lines, shape, rect, oval, fill, hatch, write, disc, man } = P;
const body = (x, y, o = {}) => { shape([[x - 27, y - 38], [x + 27, y - 39], [x + 28, y + 38], [x - 27, y + 39]], { w: 5 }); if (!o.bare) rect(x - 18, y - 29, 36, 46, { w: 3 }); };
const DRAFT = [
  ['a face', (x, y) => { body(x, y); disc(x - 7, y - 10, 3.4); disc(x + 8, y - 10, 3.4); pen([[x - 8, y + 2], [x, y + 8], [x + 9, y + 1]], { w: 3.2 }); }],
  ['an i', (x, y) => { body(x, y, { bare: 1 }); disc(x, y - 18, 5.5); lines([[x - 7, y - 4], [x + 1, y - 5], [x + 1, y + 20]], { w: 6 }); lines([[x - 9, y + 21], [x + 11, y + 20]], { w: 5.5 }); }],
  ['a magnifier', (x, y) => { body(x - 8, y); oval(x + 14, y + 8, 19, 19, { w: 5 }); lines([[x + 28, y + 22], [x + 42, y + 37]], { w: 8.5 }); }],
  ['a name tag', (x, y) => { pen([[x - 24, y - 40], [x, y - 20], [x + 25, y - 41]], { w: 4 }); shape([[x - 36, y - 18], [x + 35, y - 20], [x + 37, y + 34], [x - 35, y + 35]], { w: 5 }); rect(x - 26, y - 8, 22, 30, { w: 3.2 }); lines([[x + 6, y - 3], [x + 27, y - 4]], { w: 3.6 }); lines([[x + 6, y + 9], [x + 27, y + 8]], { w: 3.6 }); lines([[x + 6, y + 20], [x + 18, y + 20]], { w: 3.6 }); }],
  ['arms and legs', (x, y) => { const z = y - 7; shape([[x - 20, z - 31], [x + 20, z - 32], [x + 21, z + 24], [x - 20, z + 25]], { w: 4.6 }); disc(x - 6, z - 12, 3.2); disc(x + 7, z - 12, 3.2); pen([[x - 7, z], [x, z + 5], [x + 8, z - 1]], { w: 3 }); pen([[x + 22, z - 4], [x + 33, z - 12], [x + 36, z - 27]], { w: 4.2 }); pen([[x - 21, z - 2], [x - 33, z + 6], [x - 31, z + 18]], { w: 4.2 }); lines([[x - 9, z + 26], [x - 10, z + 44], [x - 18, z + 45]], { w: 4.2 }); lines([[x + 9, z + 26], [x + 10, z + 44], [x + 19, z + 44]], { w: 4.2 }); }],
  ['a look inside', (x, y) => { body(x, y, { bare: 1 }); rect(x - 17, y - 28, 34, 24, { w: 3, h: { gap: 7 } }); rect(x - 17, y + 5, 14, 14, { w: 3, f: 1 }); lines([[x + 4, y + 8], [x + 17, y + 8]], { w: 3 }); lines([[x + 4, y + 17], [x + 17, y + 16]], { w: 3 }); for (const [a, b] of [[-20, 30], [20, 30]]) disc(x + a, y + b, 2.6); }],
];
P.clear(); P.paper({ gap: 48, left: 84, margin: 0, top: 0 }); P.reseed(9);
DRAFT.forEach(([n, d], i) => { const y = 30 + i * 234, m = y + 110; P.reseed(20 + i * 30); write(i + 1 + '', 60, m + 18, 3); P.reseed(21 + i * 30); d(220, m); write('This Kindle', 300, m + 18, 2.7); P.reseed(21 + i * 30); P.zoom(2.1, 720, m); d(0, 0); P.zoom(); write(n, 1030, m + 14, 1.9, { align: 'right' }); if (i < 5) pen([[56, y + 232], [536, y + 234], [1016, y + 231]], { w: 2.6 }); });
P.png(P.dir + 'about-icons.png');
