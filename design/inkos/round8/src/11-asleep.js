// Idea 11: the clock has gone to bed. A brick, a plank and a pencil, what the time is made of all day, lie under one blanket: whoever sees it knows that no time is told now.
const B = require('./base.js'), T = require('../../round2/src/things.js'), { P, LIFE, page, snap, film, still, pen, lines, shape, hatch, write, W } = B, F = 1250;
// Two eyes in a face: open they are dots, closed they are bows.
const eyes = (x, y, d, open) => { for (const m of [-1, 1]) if (open) P.disc(x + m * d, y, 6.5); else pen([[x + m * d - 10, y - 3], [x + m * d, y + 5], [x + m * d + 10, y - 3]], { w: 5 }); };
// low: how far the blanket still has to come up; open: they are awake; z: how many z.
function bed({ low = 0, open = 0, z = 2 } = {}) {
  P.put(B.PAPER); P.reseed(10); lines([[0, F + 2], [500, F], [W, F + 2]], { w: 5.5 });
  for (const x of [150, 890]) shape([[x, 690], [x + 32, 690], [x + 32, F], [x, F]], { w: 6 });
  shape([[182, 726], [360, 700], [536, 692], [712, 700], [890, 726], [890, 1130], [182, 1130]], { w: 6 });
  P.reseed(20); for (const x of [302, 536, 770]) shape([[x - 100, 800], [x, 788], [x + 100, 800], [x + 106, 860], [x + 100, 960], [x - 100, 960], [x - 106, 860]], { sharp: 0, w: 5 });
  P.reseed(30); T.brick(238, 800, 120, 290, 0, 0, true); eyes(298, 862, 26, open);
  T.plank([536, 744], [536, 1080], 104, 2); eyes(536, 850, 31, open);
  T.pencil([770, 1090], [770, 716], 96); eyes(770, 880, 32, open);
  P.reseed(40); const y = 930 + low; shape([[170, y], [400, y - 8], [660, y - 8], [902, y], [912, 1186], [160, 1186]], { w: 6 }); hatch([[690, y + 90], [896, y + 90], [900, 1176], [690, 1176]], { gap: 26, w: 2.6 }); shape([[170, y], [400, y - 8], [660, y - 8], [902, y], [905, y + 52], [660, y + 44], [400, y + 44], [167, y + 52]], { w: 6 });
  P.reseed(60); LIFE.lie(552, 680, 40, 'hatch'); for (let i = 0; i < z; i++) write('z', 518 + i * 28, 636 - i * 22, 1.4 + i * .5); // on top of the clock, as all day
  return snap();
}
const HOUSE = page(), END = bed(), L = [[HOUSE, 6]];
for (const parts of [[3, 3, 9], [1, 0, 9]]) L.push([page({ parts }), 2]);
L.push([page({ parts: [0, 0, 0], pile: 'bricks planks' }), 4], [bed({ low: 150, open: 1, z: 0 }), 4], bed({ low: 100, open: 1, z: 0 }), bed({ low: 50, open: 1, z: 0 }), [bed({ open: 1, z: 0 }), 4], [bed({ z: 0 }), 3], [bed({ z: 1 }), 3], [END, 9]);
film('11-asleep', L); still('11-asleep-a', END);
