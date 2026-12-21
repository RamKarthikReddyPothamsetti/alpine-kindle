#!/usr/bin/env node
// Checks the drawings. Needs only ffmpeg.
//   node check.js [--size WxH] [--slot] a.png b.png ...     only black and white, every 2 x 2 block uniform, the size (default 1072x1448)
//                                                           --slot: a pasted picture fills real rows 40..795, so blocks are not checked there
//   node check.js --bit out/glance.bit ...                  N rows of 134 bytes, 200 <= N <= 1280, N even, every 2 x 2 block uniform
//   node check.js --diff before.png after.png X0 Y0 X1 Y1   dots that differ outside the given dot rectangle (inclusive); must be 0
const { execFileSync } = require('child_process'), fs = require('fs');
function load(f) { const b = fs.readFileSync(f), w = b.readUInt32BE(16), h = b.readUInt32BE(20); return { w, h, d: execFileSync('ffmpeg', ['-v', 'error', '-i', f, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], { maxBuffer: 1 << 28 }) }; }
const A = process.argv.slice(2); let bad = 0; const say = (f, problems, info) => { if (problems.length) bad++; console.log((problems.length ? 'BAD ' : 'ok  ') + f + '  ' + info + (problems.length ? '  ' + problems.join('; ') : '')); };
if (A[0] === '--diff') { const a = load(A[1]), b = load(A[2]), [x0, y0, x1, y1] = A.slice(3).map(Number); let out = 0, inn = 0, box = [1e9, 1e9, -1, -1];
  if (a.w !== b.w || a.h !== b.h) { console.log('BAD sizes differ'); process.exit(1); }
  for (let y = 0; y < a.h; y++) for (let x = 0; x < a.w; x++) { const i = (y * a.w + x) * 3; if (a.d[i] !== b.d[i] || a.d[i + 1] !== b.d[i + 1] || a.d[i + 2] !== b.d[i + 2]) { const gx = x >> 1, gy = y >> 1; if (gx >= x0 && gx <= x1 && gy >= y0 && gy <= y1) { inn++; box = [Math.min(box[0], gx), Math.min(box[1], gy), Math.max(box[2], gx), Math.max(box[3], gy)]; } else out++; } }
  say(A[2], out ? [out + ' real dots differ outside'] : [], `differs inside: ${inn} real dots, box ${box}`);
} else if (A[0] === '--bit') { for (const f of A.slice(1)) { const b = fs.readFileSync(f), n = b.length / 134, p = []; if (n % 1 || n < 200 || n > 1280 || n % 2) p.push('rows ' + n); let u = 0; const bit = (x, y) => b[y * 134 + (x >> 3)] >> (7 - (x & 7)) & 1;
    for (let y = 0; y + 1 < n; y += 2) for (let x = 0; x < 1072; x += 2) { const v = bit(x, y); if (bit(x + 1, y) !== v || bit(x, y + 1) !== v || bit(x + 1, y + 1) !== v) u++; } if (u) p.push(u + ' mixed blocks'); say(f, p, `${n} rows x 134 bytes`); }
} else { let size = [1072, 1448], slot = false; while (A[0] && A[0].startsWith('--')) { const o = A.shift(); if (o === '--size') size = A.shift().split('x').map(Number); else if (o === '--slot') slot = true; else throw new Error('unknown ' + o); }
  for (const f of A) { const { w, h, d } = load(f), p = []; if (w !== size[0] || h !== size[1]) p.push('size'); let grey = 0, mixed = 0, black = 0; const at = (x, y) => d[(y * w + x) * 3];
    for (let i = 0; i < d.length; i += 3) { if (!((d[i] === 0 || d[i] === 255) && d[i] === d[i + 1] && d[i] === d[i + 2])) grey++; if (!d[i]) black++; }
    for (let y = 0; y + 1 < h; y += 2) { if (slot && y >= 40 && y < 796) continue; for (let x = 0; x + 1 < w; x += 2) { const v = at(x, y); if (at(x + 1, y) !== v || at(x, y + 1) !== v || at(x + 1, y + 1) !== v) mixed++; } }
    if (!black || black === w * h) p.push('blank'); if (grey) p.push(grey + ' grey dots'); if (mixed) p.push(mixed + ' mixed blocks'); say(f, p, `${w} x ${h}, ${Math.round(black / w / h * 100)} % black${slot ? ', slot not block-checked' : ''}`); } }
process.exit(bad ? 1 : 0);
