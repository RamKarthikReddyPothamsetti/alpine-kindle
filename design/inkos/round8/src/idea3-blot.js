// Idea 3, BLOT: Blot is ink, so he can run inside the lines of the house. He goes with him from room to room and stays where he stopped; a tap on Blot goes straight back there.
const S = require('./set.js'), { P, draw, snap, paste, press, label, above, idea, reach, shoulder, HOME, BARE, BOX, DATE, FLOOR, lines, shape, disc, man, write } = S, { MOVE } = require('../../round2/src/moves.js');
const F1 = 1000, F2 = 1250, WALL = 1016, s = 34, STOOL = 466;
const room = n => { const [x, y, w, h] = BOX[n]; return [x + 4, y + 4, w - 8, h - 7]; };
// The desk without him: the lamp is off, his notes still hang there.
const desk = () => { paste(BARE, room('Notes')); paste(HOME, [412, 858, 36, 40]); P.reseed(845); shape([[452, 857], [479, 854], [481, 881], [454, 883]], { w: 2.8 }); lines([[459, 866], [472, 865]], { w: 2 }); lines([[459, 873], [468, 872]], { w: 2 }); };
// A drop on its way: x, y on the line, dx, dy where it runs to.
function drop(x, y, dx, dy) {
  if (dx) y -= 8; // he keeps off the names under the floor
  const q = (a, b) => [x + dx * a - dy * b, y + dy * a + dx * b];
  P.fill([q(4, -12), q(4, 12), q(-22, 5), q(-46, 0), q(-22, -5)], 1); disc(x, y, 13);
  for (const b of [-5, 5]) disc(...(dx ? [x + dx * 5 + b, y - 3] : [x + b, y + dy * 5]), 2.6, 0);
}
// He stands in a room, or as far as he is out of the floor yet: up from 0 to 1.
const stand = (x, floor, up, pose, o = {}) => above(floor - 1, () => { P.reseed(850); const hip = [x, floor - 2 - FLOOR(s) + (1 - up) * 112], m = man(...hip, s, pose(hip), o); if (o.sheet && up === 1) shape([[m.rh[0] - 4, m.rh[1] - 26], [m.rh[0] + 20, m.rh[1] - 30], [m.rh[0] + 24, m.rh[1] - 2], [m.rh[0], m.rh[1] + 2]], { w: 3.4 }); });
const types = hip => { const sh = shoulder(hip, s, .12); return { lean: .12, ar: reach(sh, [hip[0] + 34, F1 - 46], s), al: reach(sh, [hip[0] + 29, F1 - 44], s) }; };
const reads = () => ({ lean: 0, tilt: .15, ar: [.6, 1.7], al: [.3, 1.5] }), still = () => ({});
const TERM = 724, FILES = 468;
const show = (f, house = {}) => { draw({ date: DATE, ...house, run: () => { desk(); f(); } }); return snap(); };
const atTerm = (up = 1, house) => show(() => stand(TERM, F1, up, up === 1 ? types : still), house), atFiles = (up = 1) => show(() => stand(FILES, F2, up, up === 1 ? reads : still, { sheet: 1 }));
const go = (list, name) => list.map(([x, y, dx, dy], i) => show(() => { drop(x, y, dx, dy); if (name && i < 2) press(label(name)); }));
const seat = up => show(() => stand(STOOL, F1, up, still));
const rest = (() => { draw({ date: DATE }); return snap(); })(), tap = (() => { P.put(rest); press(label('Terminal')); return snap(); })();
const L = [[rest, 6], tap, seat(.55), seat(.2), ...go([[500, F1, 1, 0], [570, F1, 1, 0], [640, F1, 1, 0], [702, F1, 1, 0]]), atTerm(.25), atTerm(.65), atTerm(), ...MOVE.screen.map(m => atTerm(1, m)), [atTerm(), 6]];
const tap2 = (() => { P.put(atTerm()); press(label('Files')); return snap(); })();
L.push(tap2, atTerm(.55), atTerm(.2), ...go([[790, F1, 1, 0], [890, F1, 1, 0], [980, F1, 1, 0], [WALL, 1070, 0, 1], [WALL, 1170, 0, 1], [980, F2, -1, 0], [860, F2, -1, 0], [740, F2, -1, 0], [620, F2, -1, 0], [510, F2, -1, 0]]), atFiles(.25), atFiles(.65), [atFiles(), 9]);
idea('IDEA-3-BLOT', L, [go([[582, F1, 1, 0]])[0], atTerm(), atFiles()]);
