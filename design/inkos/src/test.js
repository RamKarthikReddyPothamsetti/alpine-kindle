const P = require('./pen.js'); P.clear(); P.paper();
P.write('InkOS abcdefghijklmnopqrstuvwxyz', 110, 160, 2.4); P.write('ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789', 110, 240, 2.2); P.write("It's 9:41! (72%) > ready? a-b, c/d + e_", 110, 320, 2.2); P.write('Sunday 20 December', 110, 420, 4);
[0, .12, .25, .37, .5, .62, .75, .87].forEach((t, i) => { const r = P.run(t); P.man(150 + i * 120, 600 + r.bob * 70, 70, r); });
['drop', 'plain', 'hatch', 'dots', 'stripe', 'cap', 'bow'].forEach((k, i) => P.man(160 + i * 130, 820, 64, {}, { kind: k, eyes: i % 3 }));
P.lines([[80, 899], [1000, 899]]); P.rect(120, 960, 200, 160, { h: true }); P.oval(460, 1040, 90, 90, { h: { gap: 9 } }); P.shape([[600, 960], [760, 990], [740, 1120], [610, 1110]], { f: P.tone(.3) });
P.man(880, 1060, 130, { ar: [2.6, 2.9] }, { eyes: 2 });
P.png(P.work + 'test.png');
