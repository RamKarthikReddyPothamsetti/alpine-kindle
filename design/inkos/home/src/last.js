// node last.js FOLDER: what stands on the glass while the Kindle restarts or shuts down, and stays there while it is off (ink/last). The sleeping house, and which lamp is on says the rest:
// it restarts: the wheels are being looked after; it shuts down: none. No time and no date: nobody could set them right. One file for each word and way to hold the Kindle: WxH dots, 1 is black.
const fs = require('fs'), path = require('path'), { P, W, SCREEN, WIDE, NIGHT, draw, HOUSE } = require('./home.js'), { write } = P, to = process.argv[2];
const WORDS = [['restarting', 'Restarting', 'Settings'], ['shutdown', 'Shutting down', null], ['stock', 'Off to the Kindle UI', 'Settings']];
for (const [name, words, lamp] of WORDS) {
  const g = draw({ ...NIGHT, top: {}, lamp, empty: 1, run() { P.reseed(260); write(words, W / 2, WIDE ? 236 : 330, WIDE ? 3 : 3.4, { align: 'center' }); } });
  const o = Buffer.alloc(W / 8 * SCREEN); for (let i = 0; i < W * SCREEN; i++) if (g[i]) o[i >> 3] |= 128 >> (i & 7);
  fs.writeFileSync(path.join(to, name + (WIDE ? '-wide' : '') + '.bin'), o);
}
