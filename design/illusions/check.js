// node check.js: measures the finished files in out/ (not the program that drew them). Written by the same hand as the pictures.
const fs = require('fs'), path = require('path'), OUT = path.join(__dirname, 'out'), PX = 300 / 2.54, EYE = 40 * PX; let bad = 0;
const say = (ok, t) => { if (!ok) bad++; console.log(ok ? 'ok  ' : 'BAD ', t); };
const read = n => { const b = fs.readFileSync(path.join(OUT, n + '.pgm')), m = /^P5\n(\d+) (\d+)\n255\n/.exec(b.subarray(0, 30).toString('latin1')); return { w: +m[1], h: +m[2], g: b.subarray(m[0].length) }; };
const P = {}; for (const n of ['1-carved-a', '1-carved-b', '2-turning-a', '2-turning-b', '3-stairs-a', '3-stairs-b']) { const p = P[n] = read(n); say(p.w === 1072 && p.h === 1448 && p.g.length === 1072 * 1448 && p.g.every(v => v % 17 === 0), n + ': 1072 x 1448, only the 16 greys'); }
for (let i = 1; i <= 6; i++) { const p = read('stripes-' + i); say(p.w === 900 && p.h === 700 && p.g.length === 630000 && p.g.every(v => v === 0 || v === 255), `stripes-${i}: 900 x 700, only black and white`); }

// 1: where the edge of the cast shadow lies on the back wall. By hand: the rim stands .1 cm in front of the screen, the wall is 5 cm behind it, so the shadow is light x 5.1 cm long; seen from 40 cm everything on the wall shrinks to 40 / 45.
const mean = (p, x0, x1, y0, y1) => { let s = 0, n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { s += p.g[y * p.w + x]; n++; } return s / n; };
const edge = (f, a, b) => { const lo = f(a), hi = f(b), mid = (lo + hi) / 2; for (let i = a; i < b; i++) if (f(i) >= mid) return i; return -1; };
for (const [n, lx, ly, y, x] of [['1-carved-a', .42, .56, 1150, 850], ['1-carved-b', .5, .46, 500, 850]]) {
  const p = P[n], want = (l, c) => c + (l * 5.1 * PX - c) * 40 / 45, wx = want(lx, 536), wy = want(ly, 724), gx = edge(i => mean(p, i, i + 1, y, y + 60), 200, 420), gy = edge(i => mean(p, x, x + 60, i, i + 1), 220, 480);
  say(Math.abs(gx - wx) < 8 && Math.abs(gy - wy) < 8, `${n}: shadow edge at x ${gx} (by hand ${wx.toFixed(0)}), y ${gy} (by hand ${wy.toFixed(0)})`);
  const cx = 536 - 536 * 40 / 45, cy = 724 - 724 * 40 / 45; let dark = 0; for (let y1 = 500; y1 < 900; y1++) { let m = 255; for (let q = -4; q <= 4; q++) m = Math.min(m, p.g[y1 * p.w + Math.round(1072 - cx) + q]); if (m < 60) dark++; } say(dark > 390, `${n}: the back wall ends at ${cx.toFixed(1)} and ${cy.toFixed(1)} dots from the edges (line found in ${dark} of 400 rows)`);
}
// 1-carved-a: his shadow lies (light x 3.7 cm) behind him; both seen in perspective. Compare the middle of the head with the middle of its shadow.
{ const p = P['1-carved-a'], mid = (x0, x1, y0, y1, a, b) => { let sx = 0, sy = 0, n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const v = p.g[y * p.w + x]; if (v >= a && v <= b) { sx += x; sy += y; n++; } } return [sx / n, sy / n]; };
  const h = mid(375, 462, 520, 612, 0, 20), s = mid(550, 634, 758, 846, 0, 190), see = (q, c, l) => { const X = c + (q - c) * (1 + 1.3 / 40); return c + (X + l * 3.7 * PX - c) * 40 / 45; }, w = [see(h[0], 536, .42), see(h[1], 724, .56)];
  say(Math.hypot(s[0] - w[0], s[1] - w[1]) < 8, `1-carved-a: shadow of the head at ${s.map(Math.round)}, by hand ${w.map(Math.round)}`); }

// 2: walk round every ring in the finished picture and read the steps.
{ const T = require('./turning.js'); for (const [n, f] of [['2-turning-a', T.A], ['2-turning-b', T.B]]) for (const w of f()) for (const b of w.bands) for (let i = 0; i < b.rings; i++) {
  const r = (b.at[i] + b.at[i + 1]) / 2, M = 40000, seq = [], len = []; for (let q = 0; q < M; q++) { const a = b.d * q / M * 2 * Math.PI, v = P[n].g[Math.round(w.y + r * Math.sin(a)) * 1072 + Math.round(w.x + r * Math.cos(a))], s = [0, 102, 255, 187].indexOf(v); if (s < 0) continue; if (seq[seq.length - 1] !== s) { seq.push(s); len.push(0); } len[len.length - 1]++; }
  // a dot on an edge has a grey between two steps and can pass for a third one: throw such crumbs away
  const clean = seq.filter((_, j) => len[j] > M / b.n / 25).filter((v, j, all) => v !== all[(j + all.length - 1) % all.length]), ok = clean.every((v, j) => clean[(j + 1) % clean.length] === (v + 1) % 4), deg = 2 * Math.PI * r / b.n / (EYE * Math.tan(Math.PI / 180));
  say(ok && clean.length === 4 * b.n, `${n}: wheel ${w.x},${w.y} ring ${i + 1}: ${clean.length / 4} times black, dark, white, light ${b.d > 0 ? 'clockwise' : 'against the clock'}; one repeat ${deg.toFixed(2)} degrees`); } }

// 3: go round the stairs: every step goes down by the same h, and the last one ends on the first.
{ const S = require('./stairs.js'); for (const [n, o] of [['3-stairs-a', { ...S.A, w: 1.4, wide: 940, top: 300 }], ['3-stairs-b', { ...S.B, w: 1.15, wide: 960, top: 440, flip: 1 }]]) { const L = S.loop(o), c = L.cells, a = L.S(0, 0, 0), e = L.S(L.end.x, L.end.y, L.end.z), even = c.every((q, i) => !i || Math.abs(c[i - 1].z - q.z - L.h) < 1e-9);
  say(even && Math.hypot(a[0] - e[0], a[1] - e[1]) < 1e-6, `${n}: ${L.N} steps, sides ${L.n.map(q => q + 1)}, each down ${(L.h * L.u).toFixed(1)} dots = ${(L.h * L.u / PX * 10).toFixed(1)} mm; start ${a.map(v => v.toFixed(2))}, end ${e.map(v => v.toFixed(2))}`);
  let white = 0; for (const q of c) { const t = L.S(q.x + q.sx * .72, q.y + q.sy * .72, q.z).map(Math.round); if (P[n].g[t[1] * 1072 + t[0]] >= 238) white++; } say(white === L.N, `${n}: ${white} white treads found in the picture where they should be`); } }
// stripes: the sixth goes over into the first: the six changes between neighbours are all of the same kind.
{ const s = [1, 2, 3, 4, 5, 6].map(i => read('stripes-' + i).g), d = s.map((a, i) => { const b = s[(i + 1) % 6]; let n = 0; for (let j = 0; j < a.length; j++) if (a[j] !== b[j]) n++; return n; }); say(d[5] < 1.25 * Math.max(...d.slice(0, 5)), 'stripes: dots that change 1>2, 2>3 ... 6>1: ' + d.join(' ')); }
console.log(bad ? bad + ' BAD' : 'all ok'); process.exit(bad ? 1 : 0);
