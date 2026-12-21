// Home as a page of a maths exercise book. The time is coloured in on the squares; the apps are the exercises, five squares each.
const P = require('./kit.js'), { W, H, pen, lines, shape, rect, oval, fill, hatch, write, man, disc, burst, FLOOR, SIT, HANG, icon, h2 } = P;
const Q = 48, X0 = 132, Y0 = 208, FL = Y0 + 7 * Q;
const D = { 0: '### #.# #.# #.# #.# #.# ###', 1: '.#. ##. .#. .#. .#. .#. ###', 2: '### ..# ..# ### #.. #.. ###', 3: '### ..# ..# .## ..# ..# ###', 4: '#.# #.# #.# ### ..# ..# ..#', 5: '### #.. #.. ### ..# ..# ###', 6: '### #.. #.. ### #.# #.# ###', 7: '### ..# ..# .#. .#. .#. .#.', 8: '### #.# #.# ### #.# #.# ###', 9: '### #.# #.# ### ..# ..# ###' };
// One coloured square. how: the way this digit is filled; every square a little different.
function sq(x, y, how, k) { const j = n => (h2(k, n) - .5) * 5, p = [[x + 2 + j(1), y + 2 + j(2)], [x + Q - 2 + j(3), y + 2 + j(4)], [x + Q - 2 + j(5), y + Q - 2 + j(6)], [x + 2 + j(7), y + Q - 2 + j(8)]]; fill(p, 0);
  if (how === 'ink') { fill(p, 1); if (h2(k, 9) > .45) pen([[x + 9, y + 12 + j(1) * 2], [x + 20, y + 9]], { w: 2.4, v: 0 }); if (h2(k, 12) > .6) pen([[x + 24, y + 40], [x + 38, y + 36 + j(2)]], { w: 2.2, v: 0 }); }
  if (how === 'hatch') hatch(p, { gap: 7.5, w: 3.4, a: -.85 + j(3) * .03, skip: 0 });
  if (how === 'cross') { hatch(p, { gap: 9.5, w: 2.8, a: -.8, skip: 0 }); hatch(p, { gap: 9.5, w: 2.8, a: .78, skip: 0 }); }
  if (how === 'loops') { const c = []; for (let i = 0; i < 26; i++) c.push([x + 8 + i * 1.28 + 5 * Math.cos(i * 1.9), y + Q / 2 + (Q / 2 - 7) * Math.sin(i * 1.9)]); pen(c, { w: 3.2 }); }
  pen([p[0], p[0], p[1], p[1], p[2], p[2], p[3], p[3], p[0]], { w: 4.2 }); }
function digit(c, col, how, skip = -1) { let n = 0; D[c].split(' ').forEach((r, j) => [...r].forEach((b, i) => { if (b === '#') { if (n++ !== skip) sq(X0 + (col + i) * Q, Y0 + j * Q, how, col * 40 + j * 3 + i); } })); }
const APPS = ['dt', 'Web', 'Books', 'Notes', 'Files', 'Terminal', 'Sketch', 'Video', 'AI', 'Wi-Fi', 'Settings'];
P.clear(); P.reseed(40); P.paper({ gap: Q, left: 84, margin: 1, top: 40 + 24 }); P.bar();
write('Sunday 20th December', 108, 148, 2.5); lines([[104, 161], [672, 159]], { w: 4.4 });
digit('0', 0, 'ink'); digit('9', 4, 'hatch'); digit('4', 10, 'cross'); digit('1', 14, 'ink', 9);
oval(X0 + 8.5 * Q, Y0 + 2.5 * Q, 17, 17, { w: 4, f: 1 }); oval(X0 + 8.5 * Q, Y0 + 4.9 * Q, 18, 16, { w: 4, f: 1 });
pen([[60, FL + 2], [400, FL + 1], [1050, FL + 3]], { w: 6 });
// the last square of the 1 is still being coloured in
{ const x = X0 + 16 * Q, y = Y0 + 6 * Q, p = [[x + 2, y + 2], [x + 46, y + 1], [x + 46, y + 46], [x + 2, y + 46]]; fill(p, 0); for (let i = 0; i < 5; i++) pen([[x + 5, y + 10 + i * 8], [x + 22 + h2(i, 3) * 8, y + 5 + i * 8]], { w: 3 }); pen([p[0], p[0], p[1], p[1], p[2], p[2], p[3], p[3], p[0]], { w: 3 }); }
{ const s = 42, m = man(1018, FL - FLOOR(s), s, { lean: .16, al: [.5, .9], ar: [.75, 1], ll: [-.35, -.1], lr: [.3, 0] }, { d: -1, kind: 'cap' }), [a, b] = m.rh, t = [938, FL - 22], L = Math.hypot(a - t[0], b - t[1]), u = [(a - t[0]) / L, (b - t[1]) / L], q = (k, z) => [t[0] + u[0] * k - u[1] * z, t[1] + u[1] * k + u[0] * z]; shape([q(0, 0), q(17, -7), q(L + 16, -7), q(L + 16, 7), q(17, 7)], { w: 3.4 }); fill([q(0, 0), q(8, -4), q(8, 4)], 1); lines([q(17, -7), q(17, 7)], { w: 2.6 }); disc(a, b, 5); }
{ const s = 40; man(X0 + 11.5 * Q, Y0 + 3 * Q - 5, s, { ...SIT, ar: [2.7, 2.9] }, { eyes: 2 }); }
{ const s = 36; man(X0 + 8.4 * Q, 161 + s * 1.78, s, HANG, { kind: 'plain', d: -1 }); }
{ const s = 31; man(X0 + 1.34 * Q, FL - Q - 6, s, { lean: -.12, tilt: .35, al: [.4, .9], ar: [.6, 1.2], ll: [2.2, .35], lr: [2, .2], foot: 0 }, { kind: 'plain', eyes: 0 }); write('z', X0 + 1.5 * Q, Y0 + 3.35 * Q, 1.4); write('z', X0 + 1.2 * Q, Y0 + 2.5 * Q, 1.8); }
APPS.forEach((n, i) => { const x = 204 + (i % 4) * 240, y = 640 + (i / 4 | 0) * 240; icon(n, x, y + 86); write(n, x, y + 210, 2.1, { align: 'center' }); });
// the twelfth square: the battery of today, as a graph; somebody slides down on it
{ const x = 828, y = 1120; lines([[x + 14, y + 16], [x + 14, y + 162], [x + 190, y + 160]], { w: 4.6 }); lines([[x + 8, y + 26], [x + 14, y + 14], [x + 21, y + 26]], { w: 4 }); lines([[x + 180, y + 153], [x + 192, y + 160], [x + 181, y + 168]], { w: 4 }); pen([[x + 16, y + 40], [x + 60, y + 48], [x + 100, y + 84], [x + 176, y + 104]], { w: 5.5 }); man(x + 92, y + 64, 26, { lean: -.5, ll: [1.15, 1.1], lr: [1, 1.2], al: [2.4, 2.6], ar: [2.1, 2.5] }, { kind: 'bow', eyes: 2 }); write('57%', x + 128, y + 76, 1.5); write('battery', 924, y + 210, 2.1, { align: 'center' }); }
P.png(P.dir + 'exercise.png');
