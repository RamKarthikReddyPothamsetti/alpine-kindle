// Home as the contents page of a notebook. Big words, dotted lines, a small drawing where the page number would be. Room for any number of apps.
const P = require('./kit.js'), { W, H, pen, lines, shape, rect, oval, fill, hatch, write, width, man, disc, burst, FLOOR, SIT, HANG, icon, small } = P;
const APPS = ['dt', 'Web', 'Books', 'Notes', 'Files', 'Terminal', 'Sketch', 'Video', 'AI', 'Wi-Fi', 'Settings'], R = 96, Y = 352, K = 3.5;
P.clear(); P.reseed(12); P.paper({ gap: 48, left: 84, margin: 1, top: 64 }); P.bar();
write('9:41', 120, 290, 12.2, { w: 15 }); write('Sunday', 640, 214, 3); write('20 December', 640, 284, 3);
const base = i => Y + i * R + 72;
APPS.forEach((n, i) => { const y = base(i), e = 132 + width(n, K); write(n, 132, y, K); for (let x = e + 34, k = 0; x < 908; x += 24, k++) if (!(i === 3 && x > 700 && x < 800)) disc(x, y - 3 + P.n1(k, i) * 1.6, 3.4); small((a, b) => icon(n, a, b), 976, y - 26, 80, .6); });
// the words are their playground
{ const s = 34, r = P.run(.2); man(560, base(3) - FLOOR(s) + 2, s, { ...r, bob: 0 }, { kind: 'drop', eyes: 2 }); disc(742, base(3) - 46, 4); P.trail([[620, base(3) - 10], [680, base(3) - 60], [742, base(3) - 46]], 8, 9); }
{ const x = 650, y = base(2); man(x - 6, y - 12, 33, { ...SIT, al: [.7, 1.6], ar: [.6, 1.5] }, { kind: 'plain' }); shape([[x + 22, y - 44], [x + 42, y - 50], [x + 46, y - 26], [x + 26, y - 20]], { w: 3 }); }
{ const s = 30, x = 520, y = base(9); man(x, y - 10, s, { lean: -1.45, al: [-1.2, -1.5], ar: [1.5, 1.6], ll: [1.5, 1.6], lr: [2, 1.2], foot: 0 }, { kind: 'hatch', eyes: 0 }); write('z', x - 60, y - 40, 1.4); write('z', x - 44, y - 62, 1.7); }
{ const s = 32, x = 132 + width('Terminal', K) + 60; man(x, base(5) + 6 + s * 1.78, s, HANG, { kind: 'cap' }); }
P.png(P.dir + 'contents.png');
