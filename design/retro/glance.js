#!/usr/bin/env node
// The Glance sheet: news headlines and the state of dt, pulled down over any app. Read only: any tap closes it.
//   node glance.js [data.json] [--out PREFIX] [--over SCREEN]
// Reads data.json (default glance-sample.json) and writes PREFIX.png, PREFIX.bit and PREFIX-over-app.png (default PREFIX out/glance):
//   PREFIX.bit           what the Kindle shows from real row 40: N rows of 134 bytes, 1 = black, the top bit is the left dot, no header
//   PREFIX-over-app.png  the sheet at its place over a page (SCREEN, default news), with the top bar above it
// data.json: { "as_of": ISO time or Unix seconds, "now": the same, optional (default: this moment; only to repeat a test),
//   "news":  [{ "title", "source", "age" }]  the first 5 are drawn; null or [] = no news,
//   "table": { "agents": [{ "state": working | waiting | done | failed, "name", "status" }], "counts": { state: number }, optional }  or null = no data }
// The date is always in the "as of" line, because the Kindle keeps the last sheet while the Mac is away. Data older than
// 2 hours when it is drawn gets a black label with its age.
const GL = { news: 44, agent: 36, maxAgents: 16, staleMs: 2 * 3600e3 }; // row heights in dots

// ---- the drawing (runs in the page, on kit.js and ui.js)
function glanceLines(str, maxw) { // at most 2 lines. Breaks at spaces, inside a word only when the word alone is too wide; "..." when it does not fit
  const words = []; for (let w of str.split(' ')) { while (measure(w) > maxw) { let n = 1; while (measure(w.slice(0, n + 1)) <= maxw) n++; words.push(w.slice(0, n)); w = w.slice(n); } if (w) words.push(w); }
  const lay = mw => { const out = []; let cur = ''; for (const w of words) { const t = cur ? cur + ' ' + w : w; if (measure(t) <= mw) cur = t; else { if (cur) out.push(cur); cur = w; } } if (cur) out.push(cur); return out; };
  let L = lay(maxw); if (L.length <= 1) return L;
  if (L.length === 2) { for (let mw = maxw - 4; mw > 60; mw -= 4) { const t = lay(mw); if (t.length > 2 || t.some(l => measure(l) > mw)) break; L = t; } return L; } // two even lines
  let t = L[1]; while (t.includes(' ') && measure(t + '...') > maxw) t = t.slice(0, t.lastIndexOf(' ')); // drop whole words first
  return [L[0], fit(t.replace(/[\s,;:.-]+$/, '') + '...', maxw)];
}
function glanceMark(state, cx, cy) {
  if (state === 'failed') { line(cx - 4, cy - 4, cx + 4, cy + 4, 1, 2); line(cx + 4, cy - 4, cx - 4, cy + 4, 1, 2); }
  else if (state === 'working') stateMark(1, cx, cy); else if (state === 'waiting') { rrect(cx - 7, cy - 8, 15, 16, 3, 1, 1); text('?', cx + 1, cy + 4, { align: 'center', v: 0 }); } else if (state === 'done') stateMark(2, cx, cy);
  else ring(cx, cy, 3, 3);
}
function glance(d) { // d is the cleaned data of the command line below. Sets the canvas to the sheet's own height.
  const news = d.news, all = d.agents || [], more = all.length > GL.maxAgents ? all.length - GL.maxAgents + 1 : 0, agents = more ? all.slice(0, GL.maxAgents - 1) : all;
  const cells = agents.length + (more ? 1 : 0), nh = 20 + (news.length ? news.length * GL.news : GL.news), rows = Math.ceil(cells / 2), th = 20 + (rows ? rows * GL.agent : GL.news) + 26;
  const NY = 10, TY = NY + nh + 12, H0 = TY + th + 15; init(W, H0);
  rect(0, 0, W, H, P.g50); rect(0, H - 3, W, 3, 1);
  // news
  let y = panel(14, NY, 508, nh, 'News', true);
  if (!news.length) text('No headlines.', W >> 1, y + 27, { align: 'center', font: BODY });
  const right = Math.min(120, Math.max(0, ...news.map(n => Math.max(measure(n.source), measure(n.age, 12, BODY))))), maxw = 512 - 48 - right - 18;
  news.forEach((n, i) => { const yy = y + i * GL.news; if (i) dotted(24, yy, 488); shape([[30, yy + 12], [34, yy + 8], [38, yy + 12], [34, yy + 16]], 1);
    glanceLines(n.title, maxw).forEach((ln, k) => text(ln, 48, yy + 17 + k * 16)); text(fit(n.source, 120), 512, yy + 17, { align: 'right' }); text(fit(n.age, 120, 12, BODY), 512, yy + 33, { align: 'right', font: BODY }); });
  // dt: the agents in two columns, then the counts and the age of everything on the sheet
  y = panel(14, TY, 508, th, 'dt');
  if (!rows) text(d.agents ? 'Nobody is at the table.' : 'No data from dt.', W >> 1, y + 27, { align: 'center', font: BODY });
  for (let i = 0; i < cells; i++) { const c = i & 1, yy = y + (i >> 1) * GL.agent, x = 14 + c * 254; if (!c && i) dotted(24, yy, 488);
    if (i === agents.length) { text('and ' + more + ' more', x + 34, yy + 23, { font: BODY }); continue; }
    const a = agents[i]; glanceMark(a.state, x + 20, yy + 18); text(fit(a.name, 206), x + 34, yy + 16); text(fit(a.status, 206, 12, BODY), x + 34, yy + 30, { font: BODY }); }
  if (cells > 1) for (let j = y + 6; j < y + rows * GL.agent - 4; j += 2) px(268, j, 1);
  const fy = TY + th - 26; rect(15, fy, 506, 1, 1);
  let x = 512; if (d.old) { const w = measure(d.old) + 12; x -= w; rect(x, fy + 4, w, 18, 1); text(d.old, x + 6, fy + 17, { v: 0 }); x -= 8; }
  text(d.asOf, x, fy + 17, { align: 'right', font: BODY }); x -= measure(d.asOf, 12, BODY) + 36; // what is left for the counts
  if (d.counts) text(fit(measure(d.counts, 12, BODY) > x ? d.counts.replace(' for you', '') : d.counts, x, 12, BODY), 24, fy + 17, { font: BODY });
}
const glanceBits = () => { let s = ''; for (let y = 0; y < H; y++) { let r = ''; for (let x = 0; x < W; x += 4) { let b = 0; for (let k = 0; k < 4; k++) b = b << 2 | (G[y * W + x + k] ? 3 : 0); r += String.fromCharCode(b); } s += r + r; } return btoa(s); }; // every dot as 2 x 2 real dots, packed
function glanceDump(d, page) { // for the command line: the sheet, then the sheet over the page that is drawn now
  const under = { W, H, G }; glance(d); const sheet = G, h = H, a = glanceBits(); ({ W, H, G } = under); G.set(sheet, 20 * W); document.body.innerHTML = `<pre id="glance">${h * 2} ${a} ${glanceBits()}</pre>`;
}

// ---- the command line
if (typeof window === 'undefined') {
  const fs = require('fs'), path_ = require('path'), zlib = require('zlib'), os = require('os'), { execFile } = require('child_process');
  const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', die = m => { console.error('glance.js: ' + m); process.exit(1); };
  let src = path_.join(__dirname, 'glance-sample.json'), out = path_.join(__dirname, 'out/glance'), over = 'news'; const A = process.argv.slice(2);
  while (A.length) { const a = A.shift(); if (a === '--out') out = A.shift() || die('--out needs a prefix'); else if (a === '--over') over = A.shift() || die('--over needs a screen'); else if (a.startsWith('-')) die('unknown option ' + a); else src = a; }
  let J; try { J = JSON.parse(fs.readFileSync(src, 'utf8')); } catch (e) { die(src + ': ' + e.message); }
  // plain letters only: the face has no curly quotes, long dashes or emoji
  const clean = s => String(s === undefined || s === null ? '' : s).normalize('NFC').replace(/[\u2018\u2019\u02bc]/g, "'").replace(/[\u201c\u201d]/g, '"').replace(/[\u2010-\u2015\u2212]/g, '-').replace(/\u2026/g, '...').replace(/\u20b9\s?/g, 'Rs ').replace(/[\p{Extended_Pictographic}\p{Cc}\p{Cf}\ufe0f]/gu, ' ').replace(/\s+/g, ' ').trim();
  const time = v => { const t = typeof v === 'number' ? v * 1000 : Date.parse(v); return Number.isFinite(t) ? t : null; };
  const now = J.now === undefined ? Date.now() : time(J.now), t = time(J.as_of); if (now === null) die('"now" is not a time');
  const two = n => String(n).padStart(2, '0'), stamp = ms => { const D = new Date(ms), h = D.getHours(); return `${'Sun Mon Tue Wed Thu Fri Sat'.split(' ')[D.getDay()]} ${D.getDate()} ${'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[D.getMonth()]}, ${h % 12 || 12}:${two(D.getMinutes())} ${h < 12 ? 'AM' : 'PM'}`; };
  const age = t === null ? 0 : now - t, hours = Math.floor(age / 3600e3), T = J.table, agents = T && Array.isArray(T.agents) ? T.agents.map(a => ({ state: clean(a.state).toLowerCase(), name: clean(a.name) || '?', status: clean(a.status) || clean(a.state) })) : null;
  const n = {}; for (const a of agents || []) n[a.state] = (n[a.state] || 0) + 1; Object.assign(n, T && T.counts);
  const data = {
    news: (Array.isArray(J.news) ? J.news : []).map(i => ({ title: clean(i.title), source: clean(i.source), age: clean(i.age) })).filter(i => i.title).slice(0, 5), agents,
    counts: agents ? [['waiting', 'waiting for you'], ['working'], ['done'], ['failed']].filter(([k]) => +n[k] > 0).map(([k, w]) => `${+n[k]} ${w || k}`).join(', ') : '',
    asOf: t === null ? 'age unknown' : 'as of ' + stamp(t), old: t === null ? 'check the Mac' : age > GL.staleMs ? (hours < 48 ? hours + ' h old' : Math.floor(hours / 24) + ' days old') : '',
  };
  const [barDate, barTime] = stamp(now).split(', '); // the sample page's bar shows the moment of drawing
  const q = `s=glance&bar=${encodeURIComponent(`${barDate}|${barTime}|72|0|1|1`)}&over=${encodeURIComponent(over)}&d=${encodeURIComponent(Buffer.from(JSON.stringify(data)).toString('base64'))}`, url = 'file://' + __dirname.split('/').map(encodeURIComponent).join('/') + '/index.html?' + q;
  const chrome = () => new Promise(ok => { const dir = fs.mkdtempSync(path_.join(os.tmpdir(), 'glance-')); execFile(CHROME, ['--headless=new', '--disable-gpu', '--no-first-run', '--user-data-dir=' + dir, '--force-device-scale-factor=1', '--virtual-time-budget=20000', '--dump-dom', url], { maxBuffer: 1 << 26, timeout: 60000 }, (e, so) => { try { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 3 }); } catch (_) {} ok((/<pre id="glance">(\d+) ([\w+/=]+) ([\w+/=]+)<\/pre>/.exec(so || '') || []).slice(1)); }); });
  const crc = b => { let c = ~0; for (const v of b) { c ^= v; for (let k = 0; k < 8; k++) c = c & 1 ? c >>> 1 ^ 0xedb88320 : c >>> 1; } return ~c >>> 0; };
  const png = bits => { const h = bits.length / 134, raw = Buffer.alloc(h * 135), part = (k, d) => { const b = Buffer.concat([Buffer.from(k), d]), l = Buffer.alloc(4), c = Buffer.alloc(4); l.writeUInt32BE(d.length); c.writeUInt32BE(crc(b)); return Buffer.concat([l, b, c]); }; for (let y = 0; y < h; y++) for (let x = 0; x < 134; x++) raw[y * 135 + 1 + x] = bits[y * 134 + x] ^ 255; const I = Buffer.alloc(13); I.writeUInt32BE(1072, 0); I.writeUInt32BE(h, 4); I[8] = 1; return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), part('IHDR', I), part('IDAT', zlib.deflateSync(raw)), part('IEND', Buffer.alloc(0))]); };
  const put = (f, b) => { fs.writeFileSync(f + '.tmp', b); fs.renameSync(f + '.tmp', f); }; // whole or not at all
  (async () => { for (let k = 0; k < 3; k++) { const [N, a, b] = await chrome(); if (!N) { console.error(`glance.js: Chrome drew nothing (try ${k + 1})`); continue; }
    const s = Buffer.from(a, 'base64'), o = Buffer.from(b, 'base64'); if (s.length !== 134 * N || N < 200 || N > 1280 || N % 2 || o.length !== 134 * 1448) die(`wrong size: ${N} rows, ${s.length} bytes`);
    put(out + '.bit', s); put(out + '.png', png(s)); put(out + '-over-app.png', png(o)); console.log(`${out}.bit  ${N} rows`); return; } die('no picture after three tries'); })();
}
