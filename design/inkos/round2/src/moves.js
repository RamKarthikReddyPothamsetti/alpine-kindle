// The movements of the house, each a list of states for draw() in life.js. After the last one everything is back as it stood.
const { P, GROUND } = require('./life.js'), { man, run, FLOOR } = P, s = 33, F = 1440;
const go = (x, t, d) => () => { const r = run(t); man(x, F - FLOOR(s) + r.bob * s, s, r, { d, kind: 'plain' }); }, stay = (d, p = {}) => () => man(716, F - FLOOR(s), s, p, { d, kind: 'plain', eyes: 2 }), MOVE = {};
let g = 0; MOVE.globe = [{ push: 1 }, ...[.7, .6, .5, .45, .35, .25, .15].map(v => { g += v; return { globe: g, push: g < 1.4 ? 1 : 0 }; })];
MOVE.sleeper = [{ z: 0, up: .25 }, { z: 0, up: .45 }, { z: 0, up: .2 }, { z: 1 }, { z: 1 }].map(top => ({ top }));
// The lever goes from off (right) to on (left): he takes a run-up, throws his weight on it, it snaps over, and only then do the gears turn. At the end he puts it back.
MOVE.gears = [[{ a: .62, hip: 95, lean: -.12 }, 0], [{ a: .1, hip: 80, lean: .3 }, 0], [{ a: -.32, hip: 65, lean: .62 }, .3], [{ a: -.75, hip: 70, lean: .4, hold: 0 }, 1], ...[2.2, 3.6, 5, 6.4, 7.8].map((g, i) => [{ a: -.75, hip: 92, lean: i % 2 ? .02 : -.06, hold: 0 }, g]), [{ a: -.32, hip: 65, lean: .62 }, 9], [{ a: .1, hip: 80, lean: .3 }, 9.7], [{ a: .56, hip: 94, lean: -.05 }, 10]].map(([lever, g]) => ({ lever, gear: g / 10 * 2 * Math.PI / 10 }));
MOVE.robot = [[0, 0], [1, 0], [2, 0], [3, 0], [3, 0], [4, 1], [4, 0], [4, 1]].map(([bubble, wave]) => ({ bubble, wave }));
MOVE.wave = [[.5], [1], [.7], [0, .35, 1], [0, .9, 1], [0, 1.05, 1], [0, .45, 1], [0, 1.05, 1], [0, .45, 1], [0, 1.05, 1], [0, .45, 1], [0, 1.05, 1], [0, .9, 1], [0, .35, 1], [.6, 0, 1], [.3]].map(([duck, arm = 0, smile = 0]) => ({ hi: { duck, arm, smile } }));
MOVE.reader = [1, 2, 3].map(page => ({ page }));
MOVE.drawer = [1, 2, 2, 1].map(drawer => ({ drawer }));
MOVE.pencil = [1, 2, 3, 1, 2, 3].map(pencil => ({ pencil }));
MOVE.screen = [[0, 1], [1, 1], [2, 1], [3, 1], [4, 1], [4, 0], [4, 1], [0, 1]].map(([typed, cursor]) => ({ typed, cursor }));
MOVE.runner = []; for (let i = 0; i < 10; i++) MOVE.runner.push({ run: go(-40 + i * 76, i * .37, 1) });
MOVE.runner.push({ run: stay(1, { lean: .25, al: [1.3, 1.5], ar: [1.5, 1.6] }), swing: .13 }, { run: stay(1), swing: -.09 }, { run: stay(1), swing: .05 }, { run: stay(-1) }, { run: stay(-1) }); for (let i = 0; i < 9; i++) MOVE.runner.push({ run: go(650 - i * 84, i * .4, -1) });
// The clock is built again on waking: 12 pictures, the first with the clean flash.
MOVE.build = [[[0, 0, 0], 0, 'bricks planks'], [[0, 0, 0], 0, 'bricks planks'], [[1, 0, 0], 0, 'planks'], [[2, 0, 0], 0, 'planks'], [[3, 0, 0], 0, 'planks'], [[4, 1, 0], 0], [[5, 2, 0], 0], [[5, 3, 0], 0], [[5, 3, 1], [0, 0, 110]], [[5, 3, 1], 0], [[5, 3, 1], [0, 0, 22]], [[5, 3, 1], 0]].map(([parts, fall, pile]) => ({ parts, fall, pile }));
// Coming Home: which movement starts at which picture. 6 pictures a second, at most 60 (his rule: 10 seconds), at most two at a time.
const HOME = [['build', 0], ['globe', 11], ['drawer', 18], ['robot', 21], ['pencil', 28], ['runner', 30], ['gears', 33], ['reader', 45], ['screen', 47], ['sleeper', 55]];
const window = list => { const out = []; for (const [n, at] of list) MOVE[n].forEach((m, i) => { out[at + i] = { ...out[at + i], ...m }; }); for (let i = 0; i < out.length; i++) out[i] = out[i] || {}; return out; };
module.exports = { MOVE, HOME, window };
