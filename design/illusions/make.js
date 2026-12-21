// node make.js [NAME ...]: draws the pictures again -> out/NAME.pgm, out/NAME.png; work/NAME-third.png is the view from the chair. "stripes" = the six steps and their sheet.
const K = require('./kit.js'), fs = K.fs;
const ALL = { '1-carved-a': () => require('./carved-a.js')(), '1-carved-b': () => require('./carved-b.js')(), '2-turning-a': () => require('./turning.js').a(), '2-turning-b': () => require('./turning.js').b(), '3-stairs-a': () => require('./stairs.js').a(), '3-stairs-b': () => require('./stairs.js').b(), stripes: null };
fs.mkdirSync(K.OUT, { recursive: true }); fs.mkdirSync(K.WORK, { recursive: true });
for (const n of process.argv.length > 2 ? process.argv.slice(2) : Object.keys(ALL)) { const t = Date.now(); if (n === 'stripes') require('./stripes.js').save(); else K.save(n, ALL[n](), 1072, 1448); console.log(n, Date.now() - t, 'ms'); }
