// Idea 1, SNAIL: a quiet timer. He taps the flag, and a snail needs 25 minutes to get there; one small step a minute. When it arrives, the sleeper on the roof wakes up.
const S = require('./set.js'), { P, draw, snap, press, idea, DATE, pen, lines, shape, oval, disc, write, man, TOP } = S;
const Y = 1420, X0 = 96, X1 = 572, POLE = 660, FLAG = [POLE + 3, Y - 101, 76, 42], at = min => X0 + (X1 - X0) * min / 25;
// x: the middle of its shell; out: how far the head is out of it, 0 to 1; long: how far it stretches ahead.
function snail(x, out, long = 0) {
  const f = Y - 4, n = x + 34 + 26 * out + long;
  P.reseed(810);
  if (out) {
    shape([[x - 52, f], [x - 52, f], [x - 20, f - 16], [x + 20, f - 18], [n - 14, f - 24], [n - 8, f - 48], [n + 8, f - 50], [n + 13, f - 34], [n + 8, f - 8], [n - 4, f], [n - 4, f]], { sharp: 0, w: 4.5 });
    for (const [a, b] of [[-4, -8], [6, 6]]) { lines([[n + a, f - 48], [n + a + b, f - 66]], { w: 3.6 }); disc(n + a + b, f - 68, 4.4); }
    disc(n + 4, f - 36, 2.8);
  }
  oval(x, f - 34, 34, 33, { w: 5 });
  const c = []; for (let i = 0; i <= 26; i++) { const a = i * .42, r = 25 - i * .9; c.push([x + r * Math.cos(a + .9), f - 33 + r * Math.sin(a + .9)]); }
  pen(c, { w: 3.6 });
}
// The way: thin ahead, thick where the snail has been; a mark every five minutes.
function garden(min, { out = 1, long = 0, on = 0 } = {}) {
  P.reseed(800); lines([[X0 - 52, Y], [POLE + 14, Y]], { w: 3 });
  for (let m = 5; m < 25; m += 5) lines([[at(m), Y + 2], [at(m), Y + 13]], { w: 3 });
  if (min) lines([[X0 - 52, Y], [at(min) - 40, Y]], { w: 9 });
  lines([[POLE, Y], [POLE, Y - 104]], { w: 6 });
  shape([[POLE, Y - 104], [POLE + 80, Y - 102], [POLE + 78, Y - 56], [POLE, Y - 54]], { w: 5 }); write('25', POLE + 40, Y - 65, 1.9, { align: 'center' });
  if (on) press(FLAG);
  snail(at(min), out, long);
}
// He sits up on his brick and waves with both arms.
const awake = up => { P.reseed(612); man(250, TOP - 350, 34, { lean: -.05, ll: [1.45, .12], lr: [1.3, -.05], al: [-1.35, -2.2 - up], ar: [1.35, 2.2 + up] }, { kind: 'hatch', eyes: 2 }); };
const show = (time, min, o = {}, wave) => { draw({ time, date: DATE, ...(wave === undefined ? {} : { top: null }), run: () => { garden(min, o); if (wave !== undefined) awake(wave); } }); return snap(); };
// One minute: it stretches, then the shell follows; the minute of the clock changes with it.
const step = (before, after, min) => [show(before, min - 1, { long: 14 }), show(before, min - .5, { long: 12 }), [show(after, min), 4]];
const L = [[show('9:20', 0, { out: 0 }), 6], show('9:20', 0, { out: 0, on: 1 }), show('9:20', 0, { out: .4 }), [show('9:20', 0), 4], ...step('9:20', '9:21', 1), ...step('9:21', '9:22', 2), ...step('9:32', '9:33', 13), ...step('9:43', '9:44', 24), ...step('9:44', '9:45', 25)];
for (const w of [0, .35, 0, .35, 0]) L.push([show('9:45', 25, {}, w), 2]);
L.push([show('9:45', 25), 6]);
idea('IDEA-1-SNAIL', L, [show('9:33', 13), show('9:45', 25, {}, .35)]);
