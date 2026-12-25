// The block digits of Home's clock, smaller, for the app Clock: the same squares, the same pen (blocks.js). Writes ink/apps/clock/digits.h. Run: node clock-digits.js
const P = require('../../round2/src/kit.js'), B = require('./blocks.js'), fs = require('fs'), path = require('path');
const S = 7, DX = 14, X = 40, FOOT = 400, W = B.COLS * S + DX + 13, H = B.ROWS * S + DX / 2 + 12, BYTES = Math.ceil(W / 8), COLON = 44, out = [];
for (let c = 0; c < 10; c++) { P.clear(); P.grid.fill(0); B.blocks(String(c), X, FOOT, false, B.ROWS, 3 + c * 8, S, DX, 1, 1.5, .4);
  const bits = []; for (let y = FOOT + 6 - H; y < FOOT + 6; y++) for (let b = 0; b < BYTES; b++) { let v = 0; for (let i = 0; i < 8; i++) if (b * 8 + i < W && P.grid[y * P.W + X - 6 + b * 8 + i]) v |= 128 >> i; bits.push(v); }
  out.push('{' + bits.join(',') + '}'); }
fs.writeFileSync(path.join(__dirname, '../../../../ink/apps/clock/digits.h'), `/* Made by design/inkos/home/src/clock-digits.js: the block digits of Home's clock, smaller. One bit for each dot, 1 is ink. */
enum { DIGIT_W = ${W}, DIGIT_H = ${H}, DIGIT_BYTES = ${BYTES}, DIGIT_CELL = ${B.COLS * S}, DIGIT_LEFT = 6, DIGIT_FOOT = ${H - 6} };
static const unsigned char digit_bits[10][DIGIT_H * DIGIT_BYTES] = {\n${out.join(',\n')}};\n`);
