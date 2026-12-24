// The page's half of a video that plays in its own page (contract: apps/SPEC-live.md; the Mac's half: live.py). Runs in every page and frame, in the world
// of page.js: the page sees nothing of it. It finds the video he watches, tells where it is and what it does, gives its pictures, and delays its sound.
globalThis.alpineLive ??= (() => {
  const tell = o => globalThis.alpineToMac?.(typeof o === 'string' ? o : JSON.stringify(o));
  const ids = new WeakMap(), hushed = new WeakSet(), voiced = new WeakSet(), quiet = new WeakSet(), keyed = new WeakSet(), lit = new WeakSet(), away = new WeakSet(), sound = new WeakMap(), roots = new Set(), frames = new Map();
  const now = () => performance.now(), runs = v => !v.paused && !v.ended;
  let count = 0, eye = null, paused = null, job = null, ctx = null, lag = 250, cover = null, tapped = -1e9, told = '', toldFrames = '', timer = 0, over = [0, 0, 0], overAt = -1e9, last = null, watch = 0, lookSig = null, same = 0;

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
    if (v !== eye) { const old = eye; if (ctrlShown) hideControls(false); stop(); eye = v; seen(v, ++watch); if (old && runs(old)) hush(old); }
    loud(v); hear(v);
    timer ||= setInterval(see, 100);
  };
  const seen = (v, n) => { last = null; const next = (t, m) => { if (n === watch) last = [m.mediaTime, m.expectedDisplayTime], v.requestVideoFrameCallback(next); }; v.requestVideoFrameCallback(next); };   // the picture that stands there now
  const drop = () => { const v = eye; if (ctrlShown) hideControls(false); stop(); eye = null; told = ''; if (v) { away.add(v); if (runs(v)) hush(v); } };   // another frame has the one he watches

  const heard = e => {
    const v = e.target, k = e.type;
    if (v.tagName !== 'VIDEO' && v.tagName !== 'AUDIO') return;
    if (paused === v && (k === 'play' || k === 'emptied' || k === 'ended')) paused = null;
    if (k === 'play' && v === eye) cover = null;   // it begins: at once, under the player's buttons or not
    if (k === 'volumechange' && !v.muted) hushed.delete(v);
    if (!v.muted && runs(v)) voiced.add(v), quiet.delete(v); else if (k === 'volumechange' && v.muted && voiced.has(v) && !hushed.has(v)) quiet.add(v);   // it was heard, and not we have silenced it: he did
    if (k === 'encrypted' || k === 'waitingforkey') keyed.add(v); else if (k === 'emptied') keyed.delete(v), lit.delete(v);
    if (k !== 'pause' && k !== 'ended') choose(v, k === 'play');
    if (v === eye) { if (k === 'seeked') lastHead = null; see(); if (k === 'pause' || k === 'ended') rest(); }
  };
  // ---- what the film is made of (colours, sizes, SVG signs of our own controls: one place for the designer) ----
  const look = {
    ink: '#000', paper: '#fff', frame: '1.5px solid #000', high: 52, press: 44, pad: 4, gap: 4, z: 2147483000,
    trackMin: 60, trackGap: 2,
    font: '400 20px/1 "Helvetica Neue", Helvetica, Arial, sans-serif', sign: 26, line: 2, done: 6, head: 16, radius: 8, stroke: 2.4, view: '0 0 24 24',
    signs: {
      play: { d: 'M8 5v14l11-7z' }, pause: { d: 'M6 5h4v14H6zm8 0h4v14h-4z' },
      sound: { d: 'M3 9h4l5-4v14l-5-4H3zM15 7.6l1.4-1.6a8 8 0 0 1 0 12L15 16.4a6 6 0 0 0 0-8.8z' },
      mute: { d: 'M3 9h4l5-4v14l-5-4H3zM4 3.6l1.4-1.4 16 16-1.4 1.4z' },
      cc: { d: 'M10 8.2a4 4 0 1 0 0 7.6M18 8.2a4 4 0 1 0 0 7.6', stroke: true },
      ccOff: { d: 'M10 8.2a4 4 0 1 0 0 7.6M18 8.2a4 4 0 1 0 0 7.6M4 4l16 16', stroke: true },
      full: { d: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', stroke: true },
      leave: { d: 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5', stroke: true }
    }
  };
  const scan = () => {   // what is inside open shadow roots tells the document nothing: they are looked for
    for (const r of roots) if (r.host && !r.host.isConnected) roots.delete(r);
    const sig = () => [document.getElementsByTagName('*').length, document.getElementsByTagName('video').length, document.getElementsByTagName('audio').length, roots.size].join();
    if (sig() === lookSig && ++same % 5) return;   // a shadow that an element gets later, and what changes inside one, is in none of these numbers: every fifth time all the same
    const all = [document]; let root;
    while ((root = all.pop())) {
      if (!roots.has(root)) { roots.add(root); for (const k of ['play', 'playing', 'pause', 'ended', 'waiting', 'seeking', 'seeked', 'emptied', 'loadedmetadata', 'resize', 'ratechange', 'volumechange', 'encrypted', 'waitingforkey']) root.addEventListener(k, heard, true); }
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
  const paint = e => { const s = getComputedStyle(e); return /^(img|canvas|iframe|video|svg)$/i.test(e.tagName) || s.backgroundImage !== 'none' || alpine.tint(s.backgroundColor)[3] > .252; };   // a quarter is 64 of 255
  const covers = (v, [x, y, w, h]) => {
    const box = player(v), mine = new Set(upward(v)), deep = (a, b, root = document) => root.elementsFromPoint(a, b).flatMap(e => e.shadowRoot && e.shadowRoot !== root ? [...deep(a, b, e.shadowRoot), e] : [e]);
    let top = 0, bottom = 0, n = 0, hit = 0;
    const [l, t, vw, vh] = view(), x0 = Math.max(x, l), x1 = Math.min(x + w, l + vw), y0 = Math.max(y, t), y1 = Math.min(y + h, t + vh);
    for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) {
      const a = x0 + (i + .5) * (x1 - x0) / 5, b = y0 + [.02, .25, .5, .75, .98][j] * (y1 - y0);
      for (const e of deep(a, b)) {
        if (e === v) break;
        if (mine.has(e) || ctrl?.contains(e) || [...upward(e)].includes(box) || !paint(e) || !shows(e)) continue;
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
    if (ctrl && ctrl.contains?.(e.target)) return;   // our own controls: not a tap on the page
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
    const f = document.fullscreenElement, r = v.getBoundingClientRect(), tall = innerHeight > innerWidth;
    const used = ctrlShown && v === eye && ctrlUnder ? look.high : 0;   // our controls under the film: captions under them, or in the picture above them
    const room = (f && f.contains(v) ? innerHeight - r.bottom : 0) - used;
    if (room < (tall ? 90 : 58) || f === v) { line?.remove(); return false; }
    if (!line) {
      line = document.createElement('div');
      for (const [k, c] of Object.entries({ position: 'fixed', left: '4vw', width: '92vw', height: 'auto', margin: 0, padding: 0, 'z-index': 2147483000, 'pointer-events': 'none', background: 'none', 'text-align': 'center',
        'white-space': 'pre-line', font: '300 20px/26px "Helvetica Neue", Helvetica, Arial, sans-serif' })) line.style.setProperty(k, c, 'important');
    }
    if (line.parentNode !== f) f.append(line);
    let c = '#fff'; for (let e = f; e; e = e.parentElement) { const g = alpine.ink(getComputedStyle(e).backgroundColor); if (g !== null) { c = g > 127 ? '#000' : '#fff'; break; } }
    line.style.setProperty('color', c, 'important'); line.style.setProperty('top', Math.round(r.bottom + used + (tall ? 14 : 4)) + 'px', 'important');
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

  // ---- our own controls (contract): one fixed strip, made once; every colour, size and sign is in `look` above ----
  const put = (e, css) => { for (const [k, v] of Object.entries(css)) e.style.setProperty(k, String(v), 'important'); return e; };
  let ctrl = null, ui = null, ctrlShown = false, ctrlUnder = false, ctrlTop = 0, ctrlAt = '', hideAt = 0, hideTimer = 0, headTimer = 0, timeTimer = 0, lastHead = null, headWidth = 0, lastTimeText = '', downSeen = false, actedDown = false;
  const fmt = t => { t = Math.max(0, Math.floor(Number.isFinite(t) ? t : 0)); return Math.floor(t / 60) + ':' + String(t % 60).padStart(2, '0'); };
  const makeIcon = name => {
    const ns = 'http://www.w3.org/2000/svg';
    const s = document.createElementNS ? document.createElementNS(ns, 'svg') : document.createElement('svg');
    s.setAttribute('viewBox', look.view); s.setAttribute('width', look.sign + 'px'); s.setAttribute('height', look.sign + 'px'); s.setAttribute('aria-hidden', 'true');
    put(s, { display: 'block', width: look.sign + 'px', height: look.sign + 'px', fill: look.ink });
    const p = document.createElementNS ? document.createElementNS(ns, 'path') : document.createElement('path');
    const set = n => {
      const q = look.signs[n];
      p.setAttribute('d', q.d);
      if (q.stroke) { p.setAttribute('fill', 'none'); p.setAttribute('stroke', look.ink); p.setAttribute('stroke-width', String(look.stroke)); p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round'); }
      else { p.setAttribute('fill', look.ink); p.removeAttribute('stroke'); p.removeAttribute('stroke-width'); p.removeAttribute('stroke-linecap'); p.removeAttribute('stroke-linejoin'); }
    };
    set(name); s.append(p);
    return { el: s, p, name, set };
  };
  const setSign = (icon, name) => { if (icon.name !== name) { icon.name = name; icon.set(name); } };
  const armHide = () => {
    hideAt = now() + 4000;
    if (hideTimer) clearTimeout(hideTimer);
    hideTimer = setTimeout(() => { hideTimer = 0; hideControls(); }, 4000);
  };
  const makeControls = () => {
    const root = document.createElement('div');
    root.setAttribute('role', 'toolbar'); root.setAttribute('aria-label', 'Film controls'); root.setAttribute('data-alpine', 'film-controls');
    put(root, { position: 'fixed', left: '0', top: '0', height: look.high + 'px', background: look.paper, 'border-top': look.frame, 'box-sizing': 'border-box', display: 'none', 'align-items': 'center', gap: look.gap + 'px',
      padding: '0 ' + look.pad + 'px', color: look.ink, font: look.font, 'z-index': String(look.z), 'user-select': 'none', 'touch-action': 'manipulation', cursor: 'default', overflow: 'hidden' });
    const button = (act, label, sign) => {
      const b = document.createElement('button');
      b.setAttribute('type', 'button'); b.setAttribute('data-act', act); b.setAttribute('aria-label', label);
      put(b, { padding: '0', margin: '0', border: '0', background: 'none', color: look.ink, height: look.press + 'px', 'min-width': look.press + 'px', width: look.press + 'px', display: 'flex',
        'align-items': 'center', 'justify-content': 'center', cursor: 'pointer', flex: '0 0 ' + look.press + 'px', 'box-sizing': 'border-box', font: 'inherit', 'line-height': '1' });
      const icon = makeIcon(sign); b.append(icon.el);
      return { btn: b, icon };
    };
    const play = button('toggle', 'Play', 'play');
    const track = document.createElement('div');
    track.setAttribute('data-act', 'line'); track.setAttribute('role', 'slider'); track.setAttribute('aria-label', 'Play head'); track.setAttribute('aria-valuemin', '0'); track.setAttribute('aria-valuemax', '100');
    put(track, { position: 'relative', flex: '1 1 auto', 'min-width': look.trackMin + 'px', height: look.press + 'px', margin: '0 ' + look.trackGap + 'px', cursor: 'pointer', background: 'none', 'box-sizing': 'border-box' });
    const lineEl = document.createElement('div'), doneEl = document.createElement('div'), headEl = document.createElement('div');
    put(lineEl, { position: 'absolute', left: '0', right: '0', top: ((look.press - look.line) / 2) + 'px', height: look.line + 'px', background: look.ink });
    put(doneEl, { position: 'absolute', left: '0', top: ((look.press - look.done) / 2) + 'px', height: look.done + 'px', background: look.ink, width: '0px' });
    put(headEl, { position: 'absolute', left: '0', top: ((look.press - look.head) / 2) + 'px', width: look.head + 'px', height: look.head + 'px', 'margin-left': (-look.head / 2) + 'px', 'border-radius': (look.head / 2) + 'px', background: look.ink });
    track.append(lineEl, doneEl, headEl);
    const time = document.createElement('span');
    put(time, { color: look.ink, font: look.font, 'white-space': 'nowrap', flex: '0 0 auto', 'font-variant-numeric': 'tabular-nums', 'pointer-events': 'none' });
    time.textContent = '0:00 / 0:00';
    const mute = button('mute', 'Mute', 'sound'), cc = button('cc', 'Captions', 'cc'), fullBtn = button('full', 'Full screen', 'full');
    root.append(play.btn, track, time, mute.btn, cc.btn, fullBtn.btn);
    const stop = e => { e.stopPropagation?.(); e.stopImmediatePropagation?.(); e.preventDefault?.(); };
    const actOn = e => {
      const t = e.target?.closest?.('[data-act]');
      if (!t) return;
      const act = t.getAttribute('data-act');
      if (act === 'toggle') { toggle(); syncSigns(); }
      else if (act === 'mute') toggleMute();
      else if (act === 'cc') toggleCC();
      else if (act === 'full') toggleFull();
      else if (act === 'line') {
        const v = eye; if (!v || !Number.isFinite(v.duration) || v.duration <= 0) return;
        const r = track.getBoundingClientRect(), f = r.width > 0 ? Math.max(0, Math.min(.999, (e.clientX - r.left) / r.width)) : 0;
        v.currentTime = f * v.duration;
        lastHead = null; updateHead(true); updateTime(); see();
      }
    };
    for (const k of ['pointerdown', 'mousedown', 'touchstart', 'pointerup', 'mouseup', 'touchend', 'click']) root.addEventListener(k, e => {
      stop(e);
      if (ctrlShown) armHide();
      if (k === 'pointerdown') { downSeen = true; actedDown = true; actOn(e); }
      else if (k === 'mousedown' || k === 'touchstart') { if (!downSeen) { actedDown = true; actOn(e); } }
      else if (k === 'click') { if (actedDown) actedDown = false; else actOn(e); }
    }, false);
    ui = { root, play, track, time, mute, cc, full: fullBtn, line: lineEl, done: doneEl, head: headEl };
    return ui;
  };
  const toggleMute = () => {
    const v = eye; if (!v) return;
    v.muted = !v.muted;
    if (v.muted) { if (tube) pressed.add(v.currentSrc || v.src); } else hushed.delete(v);
    syncSigns(); see();
  };
  const toggleCC = () => { spoken = !spoken; drawn = {}; syncSigns(); };
  const toggleFull = () => {
    if (document.fullscreenElement) { try { document.exitFullscreen?.(); } catch {} }
    else full(true);
    syncSigns();
  };
  const syncSigns = () => {
    if (!ui || !eye) return;
    const playing = runs(eye);
    setSign(ui.play.icon, playing ? 'pause' : 'play'); ui.play.btn.setAttribute('aria-label', playing ? 'Pause' : 'Play');
    setSign(ui.mute.icon, eye.muted ? 'mute' : 'sound'); ui.mute.btn.setAttribute('aria-label', eye.muted ? 'Unmute' : 'Mute');
    setSign(ui.cc.icon, spoken ? 'cc' : 'ccOff');
    const fs = !!document.fullscreenElement;
    setSign(ui.full.icon, fs ? 'leave' : 'full'); ui.full.btn.setAttribute('aria-label', fs ? 'Leave full screen' : 'Full screen');
  };
  const updateHead = force => {
    if (!ctrlShown || !ui || !eye) return;
    const v = eye, d = v.duration, w = ui.track.getBoundingClientRect().width || ui.track.clientWidth || ui.track.offsetWidth || 100;
    if (w !== headWidth) { lastHead = null; headWidth = w; }
    let x = 0;
    if (Number.isFinite(d) && d > 0) x = Math.max(0, Math.min(1, (v.currentTime || 0) / d)) * w;
    x = Math.round(x * 2) / 2;   // whole dots at zoom 2: half a px
    if (!force && runs(v) && !v.seeking && lastHead !== null) x = Math.max(x, lastHead);
    lastHead = x;
    ui.done.style.setProperty('width', x + 'px', 'important');
    ui.head.style.setProperty('left', x + 'px', 'important');
    ui.track.setAttribute('aria-valuenow', String(Number.isFinite(d) && d > 0 ? Math.round(x / w * 1000) / 10 : 0));
  };
  const updateTime = () => {
    if (!ctrlShown || !ui || !eye) return;
    const v = eye, d = Number.isFinite(v.duration) ? v.duration : 0, text = fmt(v.currentTime) + ' / ' + fmt(d);
    if (text !== lastTimeText) { lastTimeText = text; ui.time.textContent = text; }
  };
  const whereNow = r => [r.left, r.bottom, r.width, innerHeight].map(Math.round).join();
  // In full screen the film stands in the middle, as large as fits: what goes there is the player with all that a site has put around it, and that may begin at the top (X).
  let shifted = null;
  const middle = () => {
    const was = shifted; shifted = null;
    for (const k of ['transform-origin', 'scale', 'translate', 'transition']) was?.style.removeProperty(k);
    const f = document.fullscreenElement, up = e => e.parentNode?.host ?? e.parentNode; let c = eye;
    while (c && up(c) !== f) c = up(c);
    if (!f || !c) return;
    put(shifted = c, { transition: 'none' });   // else the place we measure is still the one from before
    const r = eye.getBoundingClientRect(), b = c.getBoundingClientRect(), k = Math.min(innerWidth / r.width, innerHeight / r.height), x = (innerWidth - r.width * k) / 2, y = (innerHeight - r.height * k) / 2;
    if (!r.width || !r.height || (Math.abs(r.x - x) < 2 && Math.abs(r.y - y) < 2)) return;
    put(c, { 'transform-origin': '0 0', scale: k, translate: (x - b.x - (r.x - b.x) * k) + 'px ' + (y - b.y - (r.y - b.y) * k) + 'px' });
  };
  const placeControls = () => {
    if (!ctrl || !ui || !eye) return;
    const f = document.fullscreenElement, r = eye.getBoundingClientRect();
    const room = f && f !== eye && f.contains(eye) ? innerHeight - r.bottom : 0;
    ctrlUnder = room >= look.high; ctrlTop = Math.round(ctrlUnder ? r.bottom : r.bottom - look.high); ctrlAt = whereNow(r);
    put(ctrl, { top: ctrlTop + 'px', left: Math.round(r.left) + 'px', width: Math.round(r.width) + 'px', height: look.high + 'px' });
    if (line?.isConnected) below(eye, line.textContent);
  };
  const hideControls = (report = true) => {
    if (!ctrlShown) return;
    ctrlShown = false;
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = 0; }
    if (headTimer) { clearInterval(headTimer); headTimer = 0; }
    if (timeTimer) { clearInterval(timeTimer); timeTimer = 0; }
    if (ctrl) ctrl.style.setProperty('display', 'none', 'important');
    lastHead = null; headWidth = 0;
    if (line?.isConnected && eye) below(eye, line.textContent);
    if (report) see();
  };
  const showControls = () => {
    if (!eye || !eye.isConnected) return;
    if (!ctrl) ctrl = makeControls().root;
    ctrlShown = true;
    const target = document.fullscreenElement || document.body || document.documentElement;
    if (ctrl.parentNode !== target) target.append(ctrl);
    placeControls();
    ctrl.style.setProperty('display', 'flex', 'important');
    armHide(); syncSigns(); updateHead(true); updateTime();
    if (!headTimer) headTimer = setInterval(() => {
      if (!ctrlShown) return;
      if (now() >= hideAt) { hideControls(); return; }
      updateHead(); syncSigns();
    }, 500);
    if (!timeTimer) timeTimer = setInterval(() => {
      if (!ctrlShown) return;
      if (now() >= hideAt) { hideControls(); return; }
      updateTime();
    }, 1000);
    see();
  };
  const controls = () => { if (eye && eye.isConnected) showControls(); };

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
    if (globalThis.alpine?.apart?.()) return;   // the page is elsewhere for one picture: the film stands where it stood
    for (const [name, e] of frames) if (!e.isConnected) frames.delete(name);
    const f = frames.size ? JSON.stringify({ frames: Object.fromEntries([...frames].map(([name, e]) => [name, round(inner(e))])), view: view() }) : '';
    if (f !== toldFrames) { toldFrames = f; tell(f || { frames: {}, view: view() }); }
    if (ctrlShown && (!eye || !eye.isConnected || now() >= hideAt)) hideControls(false);
    if (!eye) { if (!frames.size && timer) { clearInterval(timer); timer = 0; } return; }
    if (!eye.isConnected) { stop(); eye = null; told = ''; tell({ gone: 1 }); return; }
    voice(eye); if (line?.isConnected) below(eye, line.textContent);
    if (ctrlShown) { if (whereNow(eye.getBoundingClientRect()) !== ctrlAt) placeControls(); syncSigns(); }   // the page moves: the strip goes with the film
    const [r, part] = place(eye), s = state(eye);
    if (s === 'play' && now() - overAt > 1000) overAt = now(), over = round(covers(eye, r));
    ids.get(eye) ?? ids.set(eye, ++count);
    const o = JSON.stringify({ id: ids.get(eye), s, r: round(r), part: part.map(n => Math.round(n * 1e4) / 1e4), view: round(view()), over, cover: covered(), film: [eye.videoWidth, eye.videoHeight], ms: Number.isFinite(eye.duration) ? Math.round(eye.duration * 1000) : 0,
      pace: eye.playbackRate, sound: sound.get(eye) ? 'late' : 'own', his: now() - tapped < 2000, host: location.hostname, tube: tubeId(), top: self === top, controls: ctrlShown ? 1 : 0,
      strip: ctrlShown && !ctrlUnder ? Math.max(0, Math.round(r[1] + r[3] - ctrlTop)) : 0 });   // so many px of the picture's lower edge lie under our strip: the film goes on above it
    if (o !== told) tell(told = o);
  };
  const moved = () => { if (eye || frames.size) { overAt = -1e9; see(); } };
  addEventListener('scroll', moved, true); addEventListener('resize', () => { middle(); moved(); });   // page.js sends some when full screen begins and ends: players settle late
  document.addEventListener('fullscreenchange', () => {
    middle();
    if (!document.fullscreenElement) line?.remove();
    if (ctrl && ctrlShown) { const t = document.fullscreenElement || document.body || document.documentElement; if (ctrl.parentNode !== t) t.append(ctrl); placeControls(); syncSigns(); }
    moved();
  });
  visualViewport.addEventListener('scroll', moved); visualViewport.addEventListener('resize', moved);
  addEventListener('pagehide', () => { if (ctrlShown) hideControls(false); clearInterval(timer); timer = 0; stop(); eye = null; told = ''; tell({ gone: 1 }); });

  // ---- its pictures: w x h greys, at most `rate` in a second of the film ----
  const stop = () => { job = null; watch++; };
  const take = (w, h, part, rate, side, far) => {   // far: the page may not read its pictures (its files are another site's); live.py gives photographs of it (photo)
    if (!eye) return;
    const cv = new OffscreenCanvas(w, h), x = cv.getContext('2d', { willReadFrequently: true, alpha: false }); x.imageSmoothingQuality = 'medium';
    const j = job = { v: eye, w, h, part, rate, side: !!side, far: !!far, x, grey: new Uint8Array(w * h), last: NaN, was: NaN, gap: .04, dark: 0 };
    if (far) return;
    const next = (t, m) => { if (job !== j) return; j.v.requestVideoFrameCallback(next); shoot(j, m.mediaTime, m.expectedDisplayTime); };
    j.v.requestVideoFrameCallback(next);
    if (j.v.readyState >= 2) shoot(j, ...(last && Math.abs(last[0] - j.v.currentTime) < .3 ? last : [j.v.currentTime, now()]));   // the one that stands there: the next may take a while
  };
  const photo = (jpeg, x, y, w, h, wall) => {   // what the page looked like at `wall` (ms since 1970); the film lies at x y w h in it
    const j = job; if (!j?.far || j.busy || !runs(j.v)) return;
    const at = Math.max(0, j.v.currentTime - (Date.now() - wall) / 1000 * j.v.playbackRate), shown = wall - (Date.now() - now());
    j.busy = true;
    createImageBitmap(new Blob([Uint8Array.fromBase64(jpeg)]), x, y, w, h).then(b => { if (job === j) shoot(j, at, shown, b); b.close(); }).catch(() => {}).finally(() => { j.busy = false; });
  };
  const shoot = (j, at, shown, shot) => {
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
      if (shot) x.drawImage(shot, 0, 0, ww, hh); else x.drawImage(j.v, part[0] * fw, part[1] * fh, part[2] * fw, part[3] * fh, 0, 0, ww, hh);
      const t = shot && [...j.v.textTracks].some(t => t.mode === 'showing') ? '' : words(j.v, at);   // a photograph has the page's own captions in it
      write(x, ww, hh, below(j.v, t) ? '' : t, side);
      x.setTransform(1, 0, 0, 1, 0, 0);
    } catch { x.setTransform(1, 0, 0, 1, 0, 0); return; }
    let d; try { d = new Uint32Array(x.getImageData(0, 0, w, h).data.buffer); } catch { return refuse('foreign'); }
    let light = 0;
    for (let i = 0; i < d.length; i++) { const p = d[i]; light |= p; grey[i] = ((p & 255) * 77 + (p >> 8 & 255) * 150 + (p >> 16 & 255) * 29) >> 8; }
    // Where a player has only made ready for keys, Chrome gives the page nothing but black, also of a film that is not protected: then it is photographed. One whose own data are encrypted is protected.
    if (light & 0xf0f0f0) lit.add(j.v);
    const locked = keyed.has(j.v);
    if (lit.has(j.v) || !(locked || (j.v.mediaKeys && !j.far))) j.dark = 0; else if (!(j.dark ||= now()) || now() - j.dark > (locked ? 2000 : 500)) return refuse(locked ? 'protected' : 'foreign');
    tell('P ' + ids.get(j.v) + ' ' + Math.round(at * 1e6) + ' ' + Math.round(j.gap * 1e6) + ' ' + (Date.now() - now() + shown).toFixed(1) + ' ' + grey.toBase64());
  };
  const refuse = why => { stop(); tell({ no: why, id: ids.get(eye), src: (eye.currentSrc || eye.src).slice(0, 200) }); };

  // Resume only the element we actually stopped, even if the player changed in the meantime.
  const pause = () => { if (eye && runs(eye)) { paused = eye; eye.pause(); } };
  const play = () => { if (paused && paused === eye && eye.isConnected) eye.play().catch(() => {}); paused = null; };
  const jump = s => {
    const v = eye; if (!v) return;
    const d = v.duration, to = Math.max(0, (v.currentTime || 0) + s);
    v.currentTime = Number.isFinite(d) ? Math.min(d, to) : to;
    lastHead = null; if (ctrlShown) { updateHead(true); updateTime(); }
    see();
  };
  const toggle = () => {   // his own pause or play: never our pause for a sheet (paused)
    const v = eye; if (!v) return;
    tapped = now();
    // A film that began by itself without its sound: the first tap gives the sound, the next one stops it. What he has silenced himself stays silent.
    if (runs(v) && v.muted && !hushed.has(v) && !quiet.has(v) && v.webkitAudioDecodedByteCount > 0) { v.muted = false; v.volume ||= 1; }
    else if (runs(v)) { if (paused === v) paused = null; v.pause(); }
    else if (v.isConnected !== false) { paused = null; const p = v.play(); p?.catch?.(() => {}); }
    if (ctrlShown) syncSigns();
    see();
  };
  const speed = n => {
    const v = eye, rate = Number(n) / 100; if (!v || !(rate > 0)) return;
    v.preservesPitch = true; v.mozPreservesPitch = true; v.webkitPreservesPitch = true;
    v.playbackRate = rate;
    see();
  };
  const full = upright => {   // upright: its own button; a film that is higher than wide fills the screen as he holds it, and Rotate has nothing to do with it
    if (!eye || (eye.videoHeight > eye.videoWidth && (!upright || short()))) return false;
    if (tube) { const b = document.querySelector('.fullscreen-icon, .ytp-fullscreen-button, button[aria-label*="ull screen"], button[aria-label*="ullscreen"]'); if (b) { b.click(); return true; } }
    const p = player(eye);
    if (p?.requestFullscreen) p.requestFullscreen();
    else eye.requestFullscreen?.();
    return true;
  };
  scan(); setInterval(scan, 1000);
  return { take, photo, stop, words: (id, cues) => { said = { id, cues }; drawn = {}; }, late, drop, see: () => { told = toldFrames = ''; see(); }, pause, play, full, jump, toggle, speed, controls,
    follow: function (name) { frames.set(name, this); timer ||= setInterval(see, 100); see(); }, sound: () => sound.get(eye), ctx: () => ctx, eye: () => eye };
})();
