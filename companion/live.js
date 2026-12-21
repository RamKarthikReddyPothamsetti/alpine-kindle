// The page's half of a video that plays in its own page (contract: apps/SPEC-live.md; the Mac's half: live.py). Runs in every page and frame, in the world
// of page.js: the page sees nothing of it. It finds the video he watches, tells where it is and what it does, gives its pictures, and delays its sound.
globalThis.alpineLive ??= (() => {
  const tell = o => globalThis.alpineToMac?.(typeof o === 'string' ? o : JSON.stringify(o));
  const ids = new WeakMap(), hushed = new WeakSet(), away = new WeakSet(), sound = new WeakMap(), roots = new Set(), frames = new Map();
  const now = () => performance.now(), runs = v => !v.paused && !v.ended;
  let count = 0, eye = null, paused = null, job = null, ctx = null, lag = 250, cover = null, tapped = -1e9, told = '', toldFrames = '', timer = 0, over = [0, 0, 0], overAt = -1e9, last = null, watch = 0, lookSig = null;

  // ---- which one he watches ----
  // As in page.js: drawings that play round and round are none; on YouTube only the page's own video, not the moving samples in a list.
  const tube = /(^|\.)youtube(-nocookie)?\.com$/.test(location.hostname);
  const short = () => tube && /^\/shorts\b/.test(location.pathname);   // these repeat, and are no drawings
  const watched = v => v.tagName === 'VIDEO' && (!v.loop || short()) && (v.controls || v.duration >= 60 || !v.muted || hushed.has(v) || /^blob:/.test(v.currentSrc || v.src))
    && (!tube || /^\/(watch|shorts|embed|live|v)\b/.test(location.pathname));
  const size = v => { const r = v.getBoundingClientRect(); return r.width * r.height; };
  const hush = v => { if (!v.muted) { hushed.add(v); v.muted = true; } };
  const loud = v => { if (hushed.delete(v)) v.muted = false; };
  const choose = (v, begins) => {   // v plays: is it the one? All others are silent, sound without a picture does not exist here.
    if (!runs(v)) return;
    const his = begins && now() - tapped < 2000;
    if (!watched(v) || (away.has(v) && !his) || (v !== eye && eye?.isConnected && runs(eye) && !his && size(v) < 2 * size(eye))) { if (v !== eye) hush(v); return; }
    away.delete(v);
    if (v !== eye) { const old = eye; stop(); eye = v; seen(v, ++watch); if (old && runs(old)) hush(old); }
    loud(v); hear(v);
    timer ||= setInterval(see, 100);
  };
  const seen = (v, n) => { last = null; const next = (t, m) => { if (n === watch) last = [m.mediaTime, m.expectedDisplayTime], v.requestVideoFrameCallback(next); }; v.requestVideoFrameCallback(next); };   // the picture that stands there now
  const drop = () => { const v = eye; stop(); eye = null; told = ''; if (v) { away.add(v); if (runs(v)) hush(v); } };   // another frame has the one he watches

  const heard = e => {
    const v = e.target, k = e.type;
    if (v.tagName !== 'VIDEO' && v.tagName !== 'AUDIO') return;
    if (paused === v && (k === 'play' || k === 'emptied' || k === 'ended')) paused = null;
    if (k === 'play' && v === eye) cover = null;   // it begins: at once, under the player's buttons or not
    if (k === 'volumechange' && !v.muted) hushed.delete(v);
    if (k !== 'pause' && k !== 'ended') choose(v, k === 'play');
    if (v === eye) { see(); if (k === 'pause' || k === 'ended') rest(); }
  };
  const look = () => {   // what is inside open shadow roots tells the document nothing: they are looked for
    for (const r of roots) if (r.host && !r.host.isConnected) roots.delete(r);
    const sig = () => [document.getElementsByTagName('*').length, document.getElementsByTagName('video').length, document.getElementsByTagName('audio').length, roots.size].join();
    if (sig() === lookSig) return;
    const all = [document]; let root;
    while ((root = all.pop())) {
      if (!roots.has(root)) { roots.add(root); for (const k of ['play', 'playing', 'pause', 'ended', 'waiting', 'seeking', 'seeked', 'emptied', 'loadedmetadata', 'resize', 'ratechange', 'volumechange']) root.addEventListener(k, heard, true); }
      for (const e of root.querySelectorAll('*')) { if (e.shadowRoot) all.push(e.shadowRoot); if (e !== eye && (e.tagName === 'VIDEO' || e.tagName === 'AUDIO') && runs(e)) choose(e); }
    }
    lookSig = sig();
  };

  // ---- its sound: late by `lag`, so that it is heard when the Kindle shows its picture ----
  // Where the site's files are not for us (another site, no permission) the browser would give silence: hands off. The same videos give no pictures either.
  const ours = v => { const u = v.currentSrc || v.src; if (/^(blob|data):/.test(u) || v.srcObject || v.crossOrigin !== null) return true; try { return new URL(u).origin === self.origin; } catch { return false; } };
  const hear = v => {
    if (sound.has(v)) { ctx?.resume(); return; }
    if (!ours(v)) return;
    ctx ??= new AudioContext();
    if (ctx.state !== 'running') { ctx.resume().then(() => { if (v === eye && ctx.state === 'running') hear(v); }, () => {}); return; }   // one that may not run would stop the video
    try {
      const from = ctx.createMediaElementSource(v), delay = ctx.createDelay(4), out = ctx.createGain();
      delay.delayTime.value = wait(); from.connect(delay).connect(out).connect(ctx.destination); sound.set(v, { delay, out });
    } catch { sound.set(v, null); }   // the page has its sound in its own hands
    see();
  };
  const wait = () => Math.max(0, lag / 1000 - (ctx.outputLatency || ctx.baseLatency || 0));   // the way to the loudspeaker counts too
  const late = (ms, jump) => {   // another lag: 5 % faster or slower until it is there; live.py (Lag) counts the same way
    lag = ms;
    const d = sound.get(eye)?.delay.delayTime, to = ctx && wait(), t = ctx?.currentTime, from = d?.value;
    if (d && Math.abs(from - to) > .004) { d.cancelScheduledValues(t); d.setValueAtTime(jump ? to : from, t); d.linearRampToValueAtTime(to, t + Math.abs(to - from) / .05); }
  };
  const rest = () => setTimeout(() => { if (ctx && !(eye && runs(eye))) ctx.suspend(); }, lag + 1000);   // an open loudspeaker keeps the Mac awake

  // ---- where it is ----
  const upward = function* (e) { for (; e; e = e.assignedSlot || e.parentElement || e.getRootNode().host) yield e; };
  const shows = e => e.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const inner = e => {   // the content box on the page, without border and padding
    const r = e.getBoundingClientRect(), s = getComputedStyle(e), k = r.width / (e.offsetWidth || r.width || 1), px = n => (parseFloat(s[n]) || 0) * k;
    const l = px('borderLeftWidth') + px('paddingLeft'), t = px('borderTopWidth') + px('paddingTop');
    return [r.left + l, r.top + t, r.width - l - px('borderRightWidth') - px('paddingRight'), r.height - t - px('borderBottomWidth') - px('paddingBottom')];
  };
  const place = v => {   // [the picture's box on the page, the part of the film that it shows: shares of it, as its size may change while it plays]
    let [x, y, w, h] = inner(v); const fw = v.videoWidth, fh = v.videoHeight, fit = getComputedStyle(v).objectFit; let part = [0, 0, 1, 1];
    if (w <= 0 || h <= 0 || !fw || !fh || fit === 'fill') return [[x, y, w, h], part];
    const wide = w / h > fw / fh;
    if (fit === 'cover') { const a = wide ? fw : fh * w / h, b = wide ? fw * h / w : fh; part = [(1 - a / fw) / 2, (1 - b / fh) / 2, a / fw, b / fh]; }
    else if (wide) { const a = h * fw / fh; x += (w - a) / 2; w = a; } else { const b = w * fh / fw; y += (h - b) / 2; h = b; }
    return [[x, y, w, h], part];
  };
  const view = () => { const v = visualViewport; return self === top ? [v.offsetLeft, v.offsetTop, v.width, v.height, v.scale] : [0, 0, innerWidth, innerHeight, 1]; };

  // What the page has laid over it and what is not the player's own: [rows covered at its top, at its bottom (a bar that stands still), share of the rest].
  const player = v => { let box = v; for (const u of upward(v)) if (size(u) <= size(v) * 1.35) box = u; else if (size(u)) break; return box; };
  const paint = e => { const s = getComputedStyle(e); return /^(img|canvas|iframe|video|svg)$/i.test(e.tagName) || s.backgroundImage !== 'none' || (s.backgroundColor.startsWith('rgba') ? parseFloat(s.backgroundColor.split(',')[3]) > .25 : true); };
  const covers = (v, [x, y, w, h]) => {
    const box = player(v), mine = new Set(upward(v)), deep = (a, b, root = document) => root.elementsFromPoint(a, b).flatMap(e => e.shadowRoot && e.shadowRoot !== root ? [...deep(a, b, e.shadowRoot), e] : [e]);
    let top = 0, bottom = 0, n = 0, hit = 0;
    const [l, t, vw, vh] = view(), x0 = Math.max(x, l), x1 = Math.min(x + w, l + vw), y0 = Math.max(y, t), y1 = Math.min(y + h, t + vh);
    for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) {
      const a = x0 + (i + .5) * (x1 - x0) / 5, b = y0 + [.02, .25, .5, .75, .98][j] * (y1 - y0);
      for (const e of deep(a, b)) {
        if (e === v) break;
        if (mine.has(e) || [...upward(e)].includes(box) || !paint(e) || !shows(e)) continue;
        const r = e.getBoundingClientRect(), bar = r.left <= x0 + 2 && r.right >= x1 - 2 && r.height < (y1 - y0) / 2;
        if (bar && r.top <= y0 + 1) top = Math.max(top, r.bottom - y); else if (bar && r.bottom >= y1 - 1) bottom = Math.max(bottom, y + h - r.top); else hit++;
        break;
      }
      n++;
    }
    return [top, bottom, hit / n];
  };

  // ---- the player's buttons: after a tap on the moving picture he sees the page itself, until they are gone again ----
  const BUTTONS = 'button, [role=button], [role=slider], input[type=range], [role=menuitem], [role=menu]';
  const buttons = v => { const p = v.getBoundingClientRect(); return [...player(v).querySelectorAll(BUTTONS)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 7 && r.height > 7 && r.left < p.right && r.right > p.left && r.top < p.bottom && r.bottom > p.top && shows(e); }).length; };
  addEventListener('pointerdown', e => {
    tapped = now();
    if (!eye || !(job || cover)) return;
    const r = eye.getBoundingClientRect();
    if (!cover && !(e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom)) return;
    cover ??= { n: buttons(eye), rose: false }; cover.at = now();
    setTimeout(see);
  }, true);
  const covered = () => {
    if (!cover) return false;
    const t = now() - cover.at, more = buttons(eye) > cover.n;
    cover.rose ||= more;
    if (more ? t > 12000 : t > (cover.rose ? 600 : 3000)) cover = null;   // it never showed any: the browser's own buttons, which nobody can ask; they go after 3 s
    return !!cover;
  };

  // ---- what is said, as white letters with a black rim in the picture itself: on by default (his, 21 Dec 2026). The page's own would lie under the moving picture. ----
  const tubeId = () => tube ? /^\/(?:shorts|embed|live|v)\/([\w-]{11})/.exec(location.pathname)?.[1] || new URLSearchParams(location.search).get('v') || '' : '';
  let said = null, spoken = true, drawn = {};   // said: {id, cues: [[from, to, words] ...] in ms}, from live.py
  addEventListener('click', e => { if (e.target.closest?.('ytm-closed-captioning-button, yt-closed-captions-toggle-button, .ytp-subtitles-button')) spoken = !spoken; }, true);   // the player's own CC button
  const words = (v, at) => {
    if (!spoken || (tube && v.closest('.ad-showing, .ad-interrupting'))) return '';   // an advertisement has its own clock: the film's words do not belong to it
    if (said && said.id === tubeId()) { const t = at * 1000; return said.cues.find(c => t >= c[0] && t < c[1])?.[2] || ''; }
    if (tube) return '';
    const all = [...v.textTracks].filter(t => /captions|subtitles/.test(t.kind)), track = all.find(t => t.mode === 'showing') || all.find(t => /^en/.test(t.language)) || all[0];
    if (track?.mode === 'disabled') track.mode = 'hidden';   // read, not drawn by the browser
    return [...track?.activeCues || []].map(c => (c.text || '').replace(/<[^>]*>/g, '')).join('\n').trim();
  };
  // A film in full screen on an upright Kindle has room under it: there the words lie on nothing (his, 21 Dec 2026). Else they are in the picture.
  let line = null;
  const below = (v, text) => {
    const f = document.fullscreenElement, r = v.getBoundingClientRect(), room = f && f.contains(v) ? innerHeight - r.bottom : 0, tall = innerHeight > innerWidth;
    if (room < (tall ? 90 : 58) || f === v) { line?.remove(); return false; }
    if (!line) {
      line = document.createElement('div');
      for (const [k, c] of Object.entries({ position: 'fixed', left: '4vw', width: '92vw', height: 'auto', margin: 0, padding: 0, 'z-index': 2147483000, 'pointer-events': 'none', background: 'none', 'text-align': 'center',
        'white-space': 'pre-line', font: '300 20px/26px "Helvetica Neue", Helvetica, Arial, sans-serif' })) line.style.setProperty(k, c, 'important');
    }
    if (line.parentNode !== f) f.append(line);
    let c = '#fff'; for (let e = f; e; e = e.parentElement) { const g = getComputedStyle(e).backgroundColor.match(/[\d.]+/g); if (g && g[3] !== '0') { c = +g[0] > 127 ? '#000' : '#fff'; break; } }
    line.style.setProperty('color', c, 'important'); line.style.setProperty('top', Math.round(r.bottom + (tall ? 14 : 4)) + 'px', 'important');
    text = text.replace(/\s+/g, ' ').trim(); if (line.textContent !== text) line.textContent = text;
    return true;
  };
  const write = (x, w, h, text, side) => {
    if (!text) { drawn = {}; return; }
    if (drawn.text !== text || drawn.w !== w || drawn.h !== h) {
      const px = Math.round(Math.max(18, Math.min(34, w / (h > w ? 26 : 33)))), high = Math.round(px * 1.25), c = new OffscreenCanvas(w, high * 3 + px), y = c.getContext('2d'), lines = [];
      y.font = `300 ${px}px "Helvetica Neue", Helvetica, Arial, sans-serif`; y.textAlign = 'center'; y.lineJoin = 'round'; y.lineWidth = px * .2;
      for (const word of text.split(/\s+/)) { const now = lines.at(-1); if (now !== undefined && y.measureText(now + ' ' + word).width < w * .92) lines[lines.length - 1] = now + ' ' + word; else lines.push(word); }
      const three = lines.slice(-3), top = Math.round(h - high * three.length - px * .1), spot = new OffscreenCanvas(8, 2).getContext('2d', { willReadFrequently: true });
      const sx = w * .1, sy = top, sw = w * .8, sh = high * three.length;
      if (side ?? (x.canvas.width !== w || x.canvas.height !== h)) spot.drawImage(x.canvas, x.canvas.width - sy - sh, sx, sh, sw, 0, 0, 8, 2);   // sideways: page rectangle -> glass canvas
      else spot.drawImage(x.canvas, sx, sy, sw, sh, 0, 0, 8, 2);
      const g = spot.getImageData(0, 0, 8, 2).data, light = g.reduce((a, v, i) => i % 4 === 1 ? a + v : a, 0) / 16 > 170;   // on white paper: black with a white rim
      y.fillStyle = light ? '#000' : '#fff'; y.strokeStyle = light ? '#fff' : '#000';
      three.forEach((l, i) => { y.strokeText(l, w / 2, high * i + px * 1.1); y.fillText(l, w / 2, high * i + px * 1.1); });
      drawn = { text, w, h, c, top };
    }
    x.drawImage(drawn.c, 0, drawn.top);
  };

  // ---- everything that live.py has to know; told when it has changed ----
  const state = v => v.ended ? 'end' : v.paused ? 'pause' : v.seeking ? 'seek' : v.readyState < 3 ? 'wait' : 'play';
  const round = a => a.map(n => Math.round(n * 100) / 100);
  // YouTube begins without its sound and shows a button for it, which the moving picture covers here: it is pressed for him, once for each film. Muted later is his own wish.
  const pressed = new Set();
  const voice = v => {
    const film = v.currentSrc || v.src;
    if (!tube || !v.muted || hushed.has(v) || v.paused || pressed.has(film)) return;
    const b = v.closest('.html5-video-player')?.querySelector('.ytp-unmute');
    if (b && (short() || b.checkVisibility())) pressed.add(film), b.click();   // a Short has it too, but hidden
  };
  const see = () => {
    for (const [name, e] of frames) if (!e.isConnected) frames.delete(name);
    const f = frames.size ? JSON.stringify({ frames: Object.fromEntries([...frames].map(([name, e]) => [name, round(inner(e))])), view: view() }) : '';
    if (f !== toldFrames) { toldFrames = f; tell(f || { frames: {}, view: view() }); }
    if (!eye) { if (!frames.size && timer) { clearInterval(timer); timer = 0; } return; }
    if (!eye.isConnected) { stop(); eye = null; told = ''; tell({ gone: 1 }); return; }
    voice(eye); if (line?.isConnected) below(eye, line.textContent);
    const [r, part] = place(eye), s = state(eye);
    if (s === 'play' && now() - overAt > 1000) overAt = now(), over = round(covers(eye, r));
    ids.get(eye) ?? ids.set(eye, ++count);
    const o = JSON.stringify({ id: ids.get(eye), s, r: round(r), part: part.map(n => Math.round(n * 1e4) / 1e4), view: round(view()), over, cover: covered(), film: [eye.videoWidth, eye.videoHeight], ms: Number.isFinite(eye.duration) ? Math.round(eye.duration * 1000) : 0,
      pace: eye.playbackRate, sound: sound.get(eye) ? 'late' : 'own', his: now() - tapped < 2000, host: location.hostname, tube: tubeId(), top: self === top });
    if (o !== told) tell(told = o);
  };
  const moved = () => { if (eye || frames.size) { overAt = -1e9; see(); } };
  addEventListener('scroll', moved, true); addEventListener('resize', moved); document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) line?.remove(); moved(); }); visualViewport.addEventListener('scroll', moved); visualViewport.addEventListener('resize', moved);
  addEventListener('pagehide', () => { clearInterval(timer); timer = 0; stop(); eye = null; told = ''; tell({ gone: 1 }); });

  // ---- its pictures: w x h greys, at most `rate` in a second of the film ----
  const stop = () => { job = null; watch++; };
  const take = (w, h, part, rate, side) => {
    if (!eye) return;
    const cv = new OffscreenCanvas(w, h), x = cv.getContext('2d', { willReadFrequently: true, alpha: false }); x.imageSmoothingQuality = 'medium';
    const j = job = { v: eye, w, h, part, rate, side: !!side, x, grey: new Uint8Array(w * h), last: NaN, was: NaN, gap: .04, dark: 0 };
    const next = (t, m) => { if (job !== j) return; j.v.requestVideoFrameCallback(next); shoot(j, m.mediaTime, m.expectedDisplayTime); };
    j.v.requestVideoFrameCallback(next);
    if (j.v.readyState >= 2) shoot(j, ...(last && Math.abs(last[0] - j.v.currentTime) < .3 ? last : [j.v.currentTime, now()]));   // the one that stands there: the next may take a while
  };
  const shoot = (j, at, shown) => {
    if (!j.v.isConnected || !j.v.videoWidth || !j.v.videoHeight) return;
    // One for each turn, the picture nearest to it (live.py counts the turns in the same way).
    const gap = at - j.was; j.was = at; if (gap > .005 && gap < 1) j.gap = gap < j.gap ? gap : j.gap * .9 + gap * .1;
    const k = Math.floor((at + Math.min(j.gap, 1 / j.rate) / 2) * j.rate);
    if (k === j.last) return;
    j.last = k;
    const { w, h, x, grey, part, side } = j;
    const fw = j.v.videoWidth, fh = j.v.videoHeight;
    const ww = side ? h : w, hh = side ? w : h;
    try {
      x.setTransform(1, 0, 0, 1, 0, 0);
      if (side) x.setTransform(0, 1, -1, 0, w, 0);
      x.drawImage(j.v, part[0] * fw, part[1] * fh, part[2] * fw, part[3] * fh, 0, 0, ww, hh);
      const t = words(j.v, at);
      write(x, ww, hh, below(j.v, t) ? '' : t, side);
      x.setTransform(1, 0, 0, 1, 0, 0);
    } catch { x.setTransform(1, 0, 0, 1, 0, 0); return; }
    let d; try { d = new Uint32Array(x.getImageData(0, 0, w, h).data.buffer); } catch { return refuse('foreign'); }
    let light = 0;
    for (let i = 0; i < d.length; i++) { const p = d[i]; light |= p; grey[i] = ((p & 255) * 77 + (p >> 8 & 255) * 150 + (p >> 16 & 255) * 29) >> 8; }
    if (light & 0xf0f0f0 || !j.v.mediaKeys) j.dark = 0; else if (!(j.dark ||= now()) || now() - j.dark > 2000) return refuse('protected');   // a film may begin black; only one with keys can be protected
    tell('P ' + ids.get(j.v) + ' ' + Math.round(at * 1e6) + ' ' + Math.round(j.gap * 1e6) + ' ' + (Date.now() - now() + shown).toFixed(1) + ' ' + grey.toBase64());
  };
  const refuse = why => { stop(); tell({ no: why, id: ids.get(eye), src: (eye.currentSrc || eye.src).slice(0, 200) }); };

  // Resume only the element we actually stopped, even if the player changed in the meantime.
  const pause = () => { if (eye && runs(eye)) { paused = eye; eye.pause(); } };
  const play = () => { if (paused && paused === eye && eye.isConnected) eye.play().catch(() => {}); paused = null; };
  const full = () => {
    if (!eye || eye.videoHeight > eye.videoWidth) return false;
    if (tube) { const b = document.querySelector('.fullscreen-icon, .ytp-fullscreen-button, button[aria-label*="ull screen"], button[aria-label*="ullscreen"]'); if (b) { b.click(); return true; } }
    const p = player(eye);
    if (p?.requestFullscreen) p.requestFullscreen();
    else eye.requestFullscreen?.();
    return true;
  };
  look(); setInterval(look, 1000);
  return { take, stop, words: (id, cues) => { said = { id, cues }; drawn = {}; }, late, drop, see: () => { told = toldFrames = ''; see(); }, pause, play, full,
    follow: function (name) { frames.set(name, this); timer ||= setInterval(see, 100); see(); }, sound: () => sound.get(eye), ctx: () => ctx, eye: () => eye };
})();
