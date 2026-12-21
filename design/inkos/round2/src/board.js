// The three ideas side by side, each with its letter.
const P = require('./kit.js'), { W, cp, path } = P; const names = ['A  exercise book', 'B  house', 'C  contents page'];
names.forEach((t, i) => { P.clear(); P.reseed(5 + i); P.write(t, 30, 84, 4); P.png(P.dir + `label${i}.png`); });
const f = ['exercise.png', '../../house/out/house-9-rooms.png', 'contents.png'], a = []; f.forEach((x, i) => a.push('-i', P.dir + `label${i}.png`, '-i', P.dir + x));
cp.execFileSync('ffmpeg', ['-v', 'error', '-y', ...a, '-filter_complex', [0, 1, 2].map(i => `[${2 * i}]format=gray,crop=${W}:120:0:0[l${i}];[${2 * i + 1}]format=gray[p${i}];[l${i}][p${i}]vstack,pad=iw+40:ih:20:0:gray[c${i}]`).join(';') + ';[c0][c1][c2]hstack=3', '-frames:v', '1', P.dir + 'board.png']);
for (const i of [0, 1, 2]) P.fs.unlinkSync(P.dir + `label${i}.png`);
