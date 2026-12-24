// Films in a page, in the world of chrome.js: what plays, its pictures as the Kindle needs them, and its sound, later by as much as the pictures need on their way. It begins by itself in every document,
// also in those of other sites inside the page, and tells `ink_film` what happens; films.py decides. The page sees nothing of it but what a player hears when somebody stops it or makes it silent.
if (!ink.films) ink.films = (() => {
  const HIS = 1500, TICK = 250, REST = 12;      // ms: a film that begins so soon after a touch is his; how often we look; after so many looks without a film the loudspeaker may rest
  const all = new Map(), numbers = new WeakMap(), silenced = new WeakSet(), his = new WeakMap(), shut = new WeakSet(), chains = new WeakMap(), roots = new Set(), told = new Map(), stands = new Map(), done = new WeakMap(), halted = new WeakMap(), stills = new WeakMap();      // stands: those that he has stopped, and since when; done: the number of what films.py wanted of it last
  let count = 0, ticks = 0, touched = -1e9, elements = -1, job = null, ctx = null, late = 0, eye = null, said = '', idle = 0, asks = false, lay = '';      // asks: he has stopped it; lay: what lay over it; job: whose pictures are wanted, and how; eye: the one he watches; late: ms
  const now = () => performance.now(), wall = t => performance.timeOrigin + t, tell = o => globalThis.ink_film?.(JSON.stringify(o));
  const shows = v => v.videoWidth > 0, goes = v => !v.paused && !v.ended && !stands.has(v);

  // ---- what it is, and what it does ----
  const mute = v => v.muted && !silenced.has(v);
  // He has begun it, he can hear it or steer it, or it fills more than half of his window. Everything else that plays is a decoration or a preview: it stands, for on his glass it would be a flicker beside what he reads.
  const may = v => his.has(v) || v.controls || !mute(v) || v.clientWidth * v.clientHeight > .5 * innerWidth * innerHeight;
  // One that stands and was out of the window is painted a moment late. So its picture lies behind it, too: that is there at once, and the same each time.
  const still = v => {
    const s = getComputedStyle(v);
    if (v.readyState < 2 || !v.clientWidth || !v.clientHeight || stills.get(v)?.of === v.currentSrc) return;
    const mine = { of: v.currentSrc, was: v.style.background }, c = new OffscreenCanvas(v.videoWidth, v.videoHeight); stills.set(v, mine); c.getContext('2d').drawImage(v, 0, 0);
    c.convertToBlob({ type: 'image/webp', quality: .9 }).then(b => { if (stills.get(v) === mine) mine.url = URL.createObjectURL(b), v.style.background = `url(${mine.url}) ${s.objectPosition} / ${{ fill: '100% 100%', none: 'auto' }[s.objectFit] ?? s.objectFit.replace('scale-down', 'contain')} no-repeat`, tell({ n: numbers.get(v), still: true }); }, () => { });      // (of another site: then not)
  };
  const again = v => { const s = stills.get(v); if (s) stills.delete(v), v.style.background = s.was, s.url && URL.revokeObjectURL(s.url); if (!v.playbackRate) v.playbackRate = 1; };
  const halts = v => {
    if (may(v)) { again(v); return; }
    if (shows(v)) still(v);
    if (!goes(v) || !shows(v)) return;
    const h = halted.get(v) ?? { from: now(), times: 0 }; if (now() - h.from > 3000) h.from = now(), h.times = 0;
    halted.set(v, h); if (++h.times > 1) v.playbackRate = 0; else v.pause();      // (a page that never gives in may believe that it plays)
  };
  const state = (v, n) => ({ n, wants: goes(v), runs: goes(v) && !v.seeking && v.readyState > 2, seeking: v.seeking, speed: v.playbackRate, length: Number.isFinite(v.duration) ? Math.round(v.duration * 1000) : 0,
    live: v.duration === Infinity, round: v.loop, w: v.videoWidth, h: v.videoHeight, silent: mute(v), sound: v.webkitAudioDecodedByteCount > 0, own: /* its sound does not wait for its pictures */ shut.has(v) || chains.get(v) === null, texts: texts(v).length > 0,
    shut: shut.has(v), locked: !!v.mediaKeys, full: !!document.fullscreenElement?.contains(v), his: his.get(v) ?? 0, done: done.get(v) ?? 0, address: location.href, steers: may(v), alone: wholes.has(v) });
  const says = v => {
    const s = state(v, numbers.get(v)), words = JSON.stringify(s);
    if (told.get(s.n) !== words && globalThis.ink_film) told.set(s.n, words), tell({ ...s, at: v.currentTime * 1000, wall: wall(now()) });
  };
  const knows = v => { if (!numbers.has(v)) numbers.set(v, ++count), all.set(count, v); };
  const hears = e => {
    const v = e.target; if (!(v instanceof HTMLVideoElement)) return;
    if (e.type === 'play' && now() - touched < HIS) { his.set(v, wall(now())); if (touched > stands.get(v)) stands.delete(v); }      // (he has stopped it, and now he sets it going with a button of the page)
    if (e.type === 'play' && v === eye && !stands.has(v)) ctx?.resume();
    if (e.type === 'volumechange' && !v.muted) silenced.delete(v);
    if (e.type === 'seeking' && v === eye) empties(v);
    if (e.type === 'emptied') told.delete(numbers.get(v));
    if (e.type === 'emptied') gives_back(v);
    if (shows(v)) knows(v); halts(v); if (shows(v)) { if (/^(loadeddata|resize)$/.test(e.type) && top === self) whole(v); says(v); }
  };
  const EVENTS = ['play', 'playing', 'pause', 'ended', 'waiting', 'seeking', 'seeked', 'emptied', 'loadeddata', 'resize', 'ratechange', 'volumechange', 'durationchange'];
  const tree = root => {                                        // what happens in a shadow tree is told to nobody outside it, so each is listened to
    if (!roots.has(root)) roots.add(root), EVENTS.forEach(kind => root.addEventListener(kind, hears, true));
    for (const e of root.querySelectorAll('*')) { if (e.shadowRoot) tree(e.shadowRoot); if (e instanceof HTMLVideoElement && shows(e)) knows(e); }
  };
  addEventListener('pointerdown', e => {
    touched = now(); const v = document.elementsFromPoint(e.clientX, e.clientY).find(i => i instanceof HTMLImageElement && i.clientWidth * i.clientHeight > 1e4);
    if (v && !v.play) { if (!numbers.has(v)) numbers.set(v, ++count); asked.set(numbers.get(v), v); tell({ n: numbers.get(v), asks: v.currentSrc }); }
  }, true);
  document.addEventListener('fullscreenchange', () => all.forEach(says));
  setInterval(() => {
    const n = [...roots].reduce((n, r) => n + (r === document ? document.getElementsByTagName('*').length : r.childElementCount), 0);
    if (n !== elements) tree(document), elements = n;
    for (const [n, v] of all) if (v.isConnected && shows(v)) halts(v), says(v); else if (!v.isConnected && !goes(v)) all.delete(n), told.delete(n), tell({ n, gone: true });
    for (const v of stands.keys()) if (!v.isConnected) stands.delete(v); else if (!v.paused) v.pause();      // the page has set it going, not he (some pages never give in; no sound is heard meanwhile)
    if (eye) speaks(eye);
    if (++ticks % 2 === 0 && top === self) for (const v of new Set([...all.values(), ...wholes.keys()])) if (wholes.has(v) || (goes(v) && shows(v))) whole(v);
    if (eye && ticks % 4 === 0) { const o = JSON.stringify(over(numbers.get(eye))); if (o !== lay) lay = o, tell({ n: numbers.get(eye), over: true }); }
    if (ctx?.state === 'running' && (idle = [...all.values()].some(goes) ? 0 : idle + 1) > REST) ctx.suspend();
  }, TICK);

  // ---- a picture that moves (GIF, WebP ...) ----
  // It stands in every page (chrome.py). When he taps it, it plays in its place as a film does: chrome.py brings its file, and here the element gets what a film has, as far as it is needed. The page sees nothing of that.
  const asked = new Map(), sleep = ms => new Promise(done => setTimeout(done, ms));
  const moves = async (n, data, type) => {
    const v = asked.get(n), src = v?.currentSrc; asked.delete(n); if (!v?.isConnected || v.play || !globalThis.ImageDecoder) return;      // (only pages that came by https have a decoder)
    const d = new ImageDecoder({ data: Uint8Array.fromBase64(data), type }); await d.tracks.ready; const many = d.tracks.selectedTrack?.frameCount ?? 0; if (many < 2) return;
    let turn = 0, i = 0, time = 0, since = 0, calls = [], picture = (await d.decode({ frameIndex: 0 })).image;
    const runs = async () => {
      const mine = ++turn; since = now();
      for (;;) {
        const long = picture.duration > 1e4 ? picture.duration / 1000 : 100, next = (await d.decode({ frameIndex: (i + 1) % many })).image; await sleep(since + long - now());      // (as browsers do: a shorter time than 10 ms means none)
        if (mine !== turn || !v.isConnected || v.currentSrc !== src) { next.close(); break; }
        picture.close(); v.picture = picture = next; i = (i + 1) % many; time += long; since = Math.max(since + long, now() - long);
        const all = calls; calls = []; for (const f of all) f(now(), { mediaTime: time / 1000, expectedDisplayTime: now() });
      }
      if (mine === turn) v.pause(), all.delete(n), told.delete(n), tell({ n, gone: true }), delete v.play;      // the page shows something else there now
    };
    Object.assign(v, { picture, videoWidth: picture.displayWidth, videoHeight: picture.displayHeight, paused: true, ended: false, loop: false, muted: true, seeking: false, readyState: 4, playbackRate: 1, duration: Infinity, textTracks: [], seekable: [],
      requestVideoFrameCallback: f => calls.push(f), pause: () => { if (!v.paused) v.paused = true, turn++, time += now() - since; }, play: async () => { if (v.paused) v.paused = false, runs(); } });
    Object.defineProperty(v, 'currentTime', { configurable: true, get: () => (time + (v.paused ? 0 : now() - since)) / 1000, set: () => { } });
    all.set(n, v); his.set(v, wall(now())); v.play(); says(v);
  };

  // ---- where its picture lies in the element (within its border and what it keeps free around it), and which part of the picture that is: both as shares [x, y, w, h] ----
  const room = v => {                                            // that place, as [left, top, width, height] of the window; k: so much larger does the page show it
    const s = getComputedStyle(v), r = v.getBoundingClientRect(), k = r.width / v.offsetWidth || 1, p = side => parseFloat(s['padding' + side]) || 0;
    return [r.left + (v.clientLeft + p('Left')) * k, r.top + (v.clientTop + p('Top')) * k, (v.clientWidth - p('Left') - p('Right')) * k, (v.clientHeight - p('Top') - p('Bottom')) * k, k];
  };
  const lies = n => {
    const v = all.get(n), s = v && getComputedStyle(v), [, , W, H, k0] = v ? room(v) : [], w = W / k0, h = H / k0;
    if (!v?.isConnected || !(w > 0) || !(h > 0) || !shows(v) || !v.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return null;
    const { videoWidth: a, videoHeight: b } = v, [px, py] = s.objectPosition.match(/calc\([^)]*\)|\S+/g), fit = s.objectFit;      // each: 50%, 0px, or calc(100% - 10px)
    const begins = (p, free) => [...p.matchAll(/([+-] ?)?([\d.]+)(%|px)/g)].reduce((sum, [, sign, n, unit]) => sum + (sign?.[0] === '-' ? -n : +n) * (unit === '%' ? free / 100 : 1), 0);
    const inside = Math.min(w / a, h / b), k = fit === 'cover' ? Math.max(w / a, h / b) : fit === 'none' || (fit === 'scale-down' && inside > 1) ? 1 : inside;
    const one = (size, p, room) => { const o = begins(p, room - size), from = Math.max(0, o), to = Math.min(room, o + size); return [from / room, (to - from) / room, (from - o) / size, (to - from) / size]; };      // the whole picture lies from o on, in a room that can be smaller
    const [bx, bw, cx, cw] = one(fit === 'fill' ? w : a * k, px, w), [by, bh, cy, ch] = one(fit === 'fill' ? h : b * k, py, h);
    return { box: [bx, by, bw, bh], cut: [cx, cy, cw, ch] };
  };

  // ---- a page that is nothing but one film ----
  // Such a page fills its window with the film, cuts off what is too much, and lays its words and signs over it. He sees the film whole, in the largest place that those leave free. Its element stays where the page has it, only the picture in it gets smaller: so nothing of the page moves.
  const wholes = new Map(), SIDES = ['padding-top', 'padding-right', 'padding-bottom', 'padding-left'], OURS = [...SIDES, 'box-sizing', 'object-fit', 'object-position', 'background', 'width', 'height'], FREE = 6;      // FREE: so far from words and signs
  const rect = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, common = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])], size = b => Math.max(0, b[2] - b[0]) * Math.max(0, b[3] - b[1]);
  const around = v => { const all = []; for (let e = above(v); e && e !== document.body && e !== document.documentElement; e = above(e)) all.push(e); return all; };
  const alone = v => {                                           // he cannot go on from it to something else, only to the next one
    const long = e => e.scrollHeight - e.clientHeight > .5 * e.clientHeight, root = document.scrollingElement ?? document.documentElement;
    for (const e of around(v)) {
      const s = getComputedStyle(e);
      if (/auto|scroll/.test(s.overflowY) && long(e)) return ink.jumps(e);
      if (s.position === 'fixed') break;
    }
    return !long(root) || ink.locked('overflowY') || ink.jumps(root);
  };
  const frame = v => around(v).reduce((b, e) => getComputedStyle(e).overflowY === 'visible' ? b : common(b, rect(e)), common([0, 0, innerWidth, innerHeight], rect(v)));      // so much of its element can be seen
  // What has come up from below over it, such as what others say about it: [its top, the elements that make it]. When it is so high that hardly anything of the film is left, it gets lower, if all that is in it can still be reached then, and only for as long as the page itself wants it there.
  const lowered = new Map(), SHEET = .6, refuses = new WeakSet();      // SHEET: of the window. What scrolls in it still fills more than half of the window then, so that it goes with his finger as a page does (chrome.js, `find`)
  const sheet = (v, box) => {
    const all = []; for (const e of document.elementsFromPoint((box[0] + box[2]) / 2, box[3] - 8)) { if (e === v || e.contains(v)) break; const r = rect(e); if (r[2] - r[0] > .8 * (box[2] - box[0]) && r[1] > box[1] + .05 * (box[3] - box[1])) all.push(e); }
    const top = Math.min(...all.filter(hides).map(e => rect(e)[1])); return top < Infinity ? [top, all.filter(e => Math.abs(rect(e)[1] - top) < 40 && rect(e)[3] > box[3] - 2)] : null;
  };
  const PUTS = ['height', 'max-height', 'min-height', 'top', 'bottom'], keeps = (e, all) => all.map(p => [p, e.style.getPropertyValue(p), e.style.getPropertyPriority(p)]), back = (e, was) => { for (const [p, value, how] of was) e.style.removeProperty(p), value && e.style.setProperty(p, value, how); };
  const lowers = (v, box) => {
    for (const [e, was] of lowered) back(e, was); lowered.clear();
    const s = sheet(v, box), high = box[3] - box[1]; if (!s || s[0] - box[1] > (1 - SHEET) * high - 24 || s[1].some(e => refuses.has(e))) return;
    for (const e of s[1]) {
      lowered.set(e, keeps(e, PUTS)); const set = (p, value) => e.style.setProperty(p, value, 'important');
      set('height', SHEET * high + 'px'); set('max-height', 'none'); set('min-height', '0'); if (/absolute|fixed/.test(getComputedStyle(e).position)) set('top', 'auto'), set('bottom', '0');
    }
    const fits = s[1].every(e => Math.abs(rect(e)[3] - box[3]) < 3 && rect(e)[1] > box[1] + (1 - SHEET) * high - 3 && [...e.querySelectorAll('*')].every(i => !/auto|scroll/.test(getComputedStyle(i).overflowY) || rect(i)[3] < box[3] + 3));
    if (!fits) { for (const [e, was] of lowered) back(e, was), refuses.add(e); lowered.clear(); }
  };
  // What the page shows over it: lines of words, signs, things to press, and a sheet that has come up from below.
  const over_it = (v, box) => {
    const large = size(box) * .25, found = [], hidden = (e, x, y) => { const l = document.elementsFromPoint(x, y), i = l.indexOf(e), k = l.indexOf(v); return i < 0 || (k >= 0 && i > k); };
    const low = sheet(v, box)?.[0] ?? box[3]; let light = 0;
    const takes = (e, all) => { if (!size(all)) return false; const r = common(all, frame(e)), [x, y] = [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2]; if (size(r) > 0 && size(r) < large && x > box[0] && x < box[2] && y > box[1] && y < low && e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && !hidden(e, x, y)) { found.push(r); return true; } };
    for (const root of roots) {
      for (const e of root.querySelectorAll('svg, img, button, a, [role=button], [tabindex]')) takes(e, rect(e));
      const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      for (let n; (n = walk.nextNode());) if (/\S/.test(n.data) && size(rect(n.parentElement ?? root.host))) {
        const range = document.createRange(); range.selectNodeContents(n);
        for (const r of range.getClientRects()) if (takes(n.parentElement ?? root.host, [r.left, r.top, r.right, r.bottom])) { const c = getComputedStyle(n.parentElement ?? root.host).color.match(/[\d.]+/g); light += +c[0] + +c[1] + +c[2] > 383 ? 1 : -1; }
      }
    }
    return { found, low, light: light > 0 };
  };
  const place = (v, [x0, y0, x1, y1], found) => {                // the largest one for a picture of this shape, that touches nothing at the edges. What lies in the middle comes and goes
    const w = x1 - x0, h = y1 - y0, shape = v.videoWidth / v.videoHeight, mid = r => [(r[0] + r[2]) / 2 - x0, (r[1] + r[3]) / 2 - y0], some = (all, start) => [...new Set([start, ...all.map(Math.round)])];
    const left = found.filter(r => mid(r)[0] < .3 * w), right = found.filter(r => mid(r)[0] > .7 * w), top = found.filter(r => mid(r)[1] < .25 * h), low = found.filter(r => mid(r)[1] > .65 * h), edges = [...new Set([...left, ...right, ...top, ...low])]; let best = null;
    for (const a of some(left.map(r => r[2] + FREE), x0)) for (const c of some(right.map(r => r[0] - FREE), x1)) for (const b of some(top.map(r => r[3] + FREE), y0)) for (const d of some(low.map(r => r[1] - FREE), y1)) {
      const wide = Math.min(c - a, (d - b) * shape), box = [a, b, a + wide, b + wide / shape];
      if (wide > 0 && (!best || size(box) > size(best)) && !edges.some(r => size(common(r, box)))) best = box;
    }
    return best;
  };
  const gives_back = v => { const w = wholes.get(v); if (!w) return; wholes.delete(v); back(v, w.was); for (const [e, was] of lowered) back(e, was); lowered.clear(); };
  const whole = v => {
    const had = wholes.get(v), box = frame(v), large = size([0, 0, innerWidth, innerHeight]);
    if (had && Math.abs(rect(v)[1] - had.top) > 2 && v.isConnected && goes(v)) { had.top = rect(v)[1]; return; }      // it is on its way in or out
    if (!v.isConnected || document.fullscreenElement || size(box) < .8 * large || !alone(v) || !(had || v.videoHeight > v.videoWidth || getComputedStyle(v).objectFit === 'cover')) { gives_back(v); return; }
    if (!document.adoptedStyleSheets.includes(all_felt)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, all_felt];
    all_felt.disabled = false; try { fits_in(v, had, box, large); } finally { all_felt.disabled = true; }
  };
  // The browser tells what lies over what only for things that a finger can touch. So for this moment it can touch all of them.
  const all_felt = new CSSStyleSheet({ disabled: true }); all_felt.replaceSync('* { pointer-events: auto !important; }');
  const fits_in = (v, had, box, large) => {
    if (had) { const lay = () => [...lowered.keys()].map(e => rect(e)[1]).join(), was = lay(); ink.unheard(() => lowers(v, box)); if (lay() !== was) ink.stirs(); }
    const { found, low, light } = over_it(v, box), to = place(v, [box[0], box[1], box[2], low], found); if (!to || size(to) < .02 * large) return;
    const r = rect(v), k = (r[2] - r[0]) / v.offsetWidth || 1, side = [v.clientTop, v.offsetWidth - v.clientWidth - v.clientLeft, v.offsetHeight - v.clientHeight - v.clientTop, v.clientLeft], free = [to[1] - r[1], r[2] - to[2], r[3] - to[3], to[0] - r[0]].map((n, i) => Math.max(0, Math.round(n / k - side[i])));
    const now = [...free, light], still_ours = had && had.now.every((n, i) => i > 3 || v.style.getPropertyValue(SIDES[i]) === n + 'px');
    if (still_ours && now.every((n, i) => Math.abs(n - had.now[i]) < 3)) { had.next = null; return; }
    if (still_ours && JSON.stringify(now) !== had.next) { had.next = JSON.stringify(now); return; }      // twice the same: then nothing is on its way any more
    const mine = had ?? { was: keeps(v, OURS) }, set = (p, value) => v.style.setProperty(p, value, 'important'), [wide, high] = [v.offsetWidth, v.offsetHeight];
    wholes.set(v, Object.assign(mine, { now, next: null, top: r[1] }));
    set('box-sizing', 'border-box'); set('object-fit', 'contain'); set('object-position', '0 0'); set('background', light ? '#000' : '#fff'); SIDES.forEach((p, i) => set(p, free[i] + 'px'));      // the ground is what those words were made for
    if (Math.abs(v.offsetWidth - wide) > 1 || Math.abs(v.offsetHeight - high) > 1) set('width', wide + 'px'), set('height', high + 'px');
    says(v);
  };

  // ---- its pictures ----
  // As many as he can be shown, grey, of the size of their place on the glass. Where the browser gives them to nobody (they are of another site) we tell only their moments; films.py then takes them out of the window.
  const shoots = (n, id, w, h, cut, turned, gap) => {
    const v = all.get(n); if (!v) return false;
    const c = job?.w === w && job.h === h ? job.c : new OffscreenCanvas(w, h), j = job = { id, w, h, c, x: c.getContext('2d', { alpha: false }), v, gap, turn: -1 };
    const one = (at, when) => {
      if (shut.has(v)) { ink_shot(`${id} ${at} ${when} `); return; }
      const { x } = j, long = turned ? h : w, high = turned ? w : h;
      x.setTransform(...(turned ? [0, 1, -1, 0, w, 0] : [1, 0, 0, 1, 0, 0])); x.imageSmoothingQuality = 'medium';
      try {
        x.drawImage(v.picture ?? v, cut[0] * v.videoWidth, cut[1] * v.videoHeight, cut[2] * v.videoWidth, cut[3] * v.videoHeight, 0, 0, long, high);
        const d = new Uint32Array(x.getImageData(0, 0, w, h).data.buffer), g = new Uint8Array(w * h);
        for (let i = 0; i < g.length; i++) { const p = d[i]; g[i] = (p & 255) * 77 + (p >> 8 & 255) * 150 + (p >> 16 & 255) * 29 >> 8; }
        ink_shot(`${id} ${at} ${when} ${g.toBase64()}`); if (v === eye) chain(v);
      } catch { shut.add(v); says(v); }
    };
    const next = (t, m) => {
      if (job !== j) return;
      v.requestVideoFrameCallback(next);
      const turn = Math.floor(m.mediaTime * 1000 / (j.gap * v.playbackRate) + .01);
      if (turn !== j.turn) j.turn = turn, one(m.mediaTime * 1000, wall(m.expectedDisplayTime));
    };
    v.requestVideoFrameCallback(next); if (v.readyState > 1 && !v.seeking) one(v.currentTime * 1000, wall(now()));
    return true;
  };
  const rests = () => { job = null; };

  // ---- its sound ----
  // Only the film that he watches is heard, and later by `late`. Where the browser keeps the pictures to itself, it would make the sound silent, too: hands off then.
  const chain = v => {
    if (chains.has(v) || shut.has(v) || !job || job.v !== v) return;
    ctx ??= new AudioContext();
    if (ctx.state !== 'running') { ctx.resume(); return; }       // in one that stands still the film would stand still as well
    try { const from = ctx.createMediaElementSource(v), out = ctx.createGain(); from.connect(out); chains.set(v, { from, out }); empties(v); out.connect(ctx.destination); says(v); }
    catch { chains.set(v, null); }                               // the page has it in its own hands
  };
  const waits = () => Math.max(0, late / 1000 - (ctx.outputLatency || ctx.baseLatency || 0));      // the way to the loudspeaker counts, too
  const empties = v => {                                         // he has jumped: what is still under way is of before
    const c = chains.get(v); if (!c) return;
    c.from.disconnect(); c.delay?.disconnect(); c.delay = ctx.createDelay(3); c.delay.delayTime.value = waits(); c.from.connect(c.delay).connect(c.out);
  };
  const heard = (n, ms, share) => {                              // so late, and changing by at most this share of the time (0: at once)
    const v = all.get(n), d = (late = ms, chains.get(v)?.delay?.delayTime), t = ctx?.currentTime;
    if (!v) return false;
    eye = v; chain(v);
    if (silenced.delete(v)) v.muted = false;
    for (const o of all.values()) if (o !== v && goes(o) && !o.muted) silenced.add(o), o.muted = true;
    if (d) { const from = d.value, to = waits(); d.cancelScheduledValues(t); d.setValueAtTime(share ? from : to, t); d.linearRampToValueAtTime(to, t + (share ? Math.abs(to - from) / share : 0) + .001); }
    return !!chains.get(v);
  };

  // ---- what is said ----
  const texts = v => [...v.textTracks].filter(t => /captions|subtitles/.test(t.kind));
  const speaks = v => {
    const mine = texts(v), t = mine.find(t => t.mode === 'showing') ?? mine.find(t => /^en/i.test(t.language)) ?? mine[0];
    if (t && t.mode !== 'hidden') t.mode = 'hidden';             // read, and not drawn into the page
    const cues = [...t?.activeCues ?? []], words = cues.map(c => (c.getCueAsHTML?.() ?? { textContent: c.text ?? '' }).textContent).join('\n').trim();
    const s = words ? { n: numbers.get(v), from: Math.min(...cues.map(c => c.startTime)) * 1000, to: Math.min(...cues.map(c => c.endTime)) * 1000, words } : { n: numbers.get(v), words: '' };
    if (said !== JSON.stringify(s) && globalThis.ink_film) said = JSON.stringify(s), tell(s);
  };

  // ---- his hands ----
  const does = {
    play: v => { stands.delete(v); ctx?.resume(); if (v.ended) v.currentTime = 0; v.play().catch(() => { }); his.set(v, wall(now())); },
    pause: v => { stands.set(v, now()); v.pause(); ctx?.suspend(); },                  // what is on its way to the loudspeaker waits there
    free: v => stands.delete(v),                                                        // another one is watched now: this one does again what the page wants
    seek: (v, ms) => { const end = Number.isFinite(v.duration) ? v.duration : v.seekable.length ? v.seekable.end(v.seekable.length - 1) : 0; v.currentTime = Math.max(0, Math.min(ms / 1000, end - .1)); },
    speed: (v, k) => { v.preservesPitch = true; v.playbackRate = k; },
    mute: (v, on) => { v.muted = !!on; if (!on && !v.volume) v.volume = 1; },
    small: () => document.exitFullscreen?.().catch(() => { }),
  };

  // ---- what of the page lies over its picture and has to be seen ----
  // While it plays: only what reaches beyond the film, such as a bar of the page. All else would be a box in his film, so it is gone until he stops it (asks: he has); then he sees all that hides the film or can be pressed, such as "Skip". Boxes in shares of the picture's box.
  const above = e => e.assignedSlot || e.parentElement || e.getRootNode().host;
  const hides = e => { const s = getComputedStyle(e); return e instanceof HTMLImageElement || e instanceof HTMLIFrameElement || !/^rgba\(.*, 0?\.\d+\)$|, 0\)$|transparent/.test(s.backgroundColor); };
  const pressed = e => e.tabIndex >= 0 || getComputedStyle(e).cursor === 'pointer';
  const over = n => {
    const v = all.get(n), at = v && lies(n), r = at && room(v); if (!at) return [];
    const [x, y, w, h] = [r[0] + at.box[0] * r[2], r[1] + at.box[1] * r[3], at.box[2] * r[2], at.box[3] * r[3]], area = e => { const r = e.getBoundingClientRect(); return r.width * r.height; };
    const reaches = e => { const r = e.getBoundingClientRect(); return r.left < x - 2 || r.top < y - 2 || r.right > x + w + 2 || r.bottom > y + h + 2; };
    const mine = new Set(); for (let e = v; e; e = above(e)) mine.add(e);
    const deep = (a, b, root) => root.elementsFromPoint(a, b).flatMap(e => e.shadowRoot && e.shadowRoot !== root ? [...deep(a, b, e.shadowRoot), e] : [e]), found = new Set();
    for (let i = 0; i < 16; i++) for (let j = 0; j < 10; j++) for (const e of deep(x + (i + .5) * w / 16, y + (j + .5) * h / 10, document)) {
      if (e === v) break;
      if (mine.has(e) || found.has(e) || !(asks ? hides(e) || pressed(e) && area(e) < w * h / 2 : hides(e) && reaches(e) && !wholes.has(v)) || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      found.add(e);
    }
    const boxes = [...found].map(e => e.getBoundingClientRect()).map(r => [Math.max(0, (r.left - x) / w), Math.max(0, (r.top - y) / h), Math.min(1, (r.right - x) / w), Math.min(1, (r.bottom - y) / h)]);
    return boxes.filter((a, i) => a[2] > a[0] && a[3] > a[1] && !boxes.some((b, k) => k !== i && b[0] <= a[0] && b[1] <= a[1] && b[2] >= a[2] && b[3] >= a[3] && (k < i || b.some((s, m) => s !== a[m])))).slice(0, 12);
  };
  // The largest film in the window that has no picture yet: its place there, or null.
  const empty = () => {
    const [v] = [...document.querySelectorAll('video')].filter(v => (v.readyState < 2 || !shows(v)) && size(frame(v)) > .1 * innerWidth * innerHeight).sort((a, b) => size(frame(b)) - size(frame(a)));
    return v ? frame(v) : null;
  };
  const quiet = () => { for (const v of [...all.values(), ...document.querySelectorAll('audio')]) if (goes(v)) v.pause(); };      // Web is not in front of him any more
  // Where it is and what it shows: another film, or this one on its way, changes it.
  const sign = n => { const v = all.get(n); return v ? [location.href, v.currentSrc, Math.round(rect(v)[1]), v.isConnected].join(' ') : ''; };
  return { sign, moves, empty, lies, shoots, rests, heard, over: (n, he_asks) => (asks = he_asks, lay = JSON.stringify(over(n)), JSON.parse(lay)), quiet, does: (n, what, value, number) => { const v = all.get(n); if (v) does[what](v, value), done.set(v, number), says(v); return !!v; }, it: n => all.get(n) };
})();
