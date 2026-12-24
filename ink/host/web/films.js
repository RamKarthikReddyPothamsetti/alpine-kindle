// Films in a page, in the world of chrome.js: what plays, its pictures as the Kindle needs them, and its sound, later by as much as the pictures need on their way. It begins by itself in every document,
// also in those of other sites inside the page, and tells `ink_film` what happens; films.py decides. The page sees nothing of it but what a player hears when somebody stops it or makes it silent.
if (!ink.films) ink.films = (() => {
  const HIS = 1500, TICK = 250, REST = 12, SETTLES = 4000;      // ms: a film that begins so soon after a touch is his; how often we look; after so many looks without a film the loudspeaker may rest; ms: what is still there over a film that has run for so long, untouched, belongs there (the buttons of a player have gone by then)
  const all = new Map(), numbers = new WeakMap(), silenced = new WeakSet(), his = new WeakMap(), shut = new WeakSet(), chains = new WeakMap(), roots = new Set(), told = new Map(), stands = new Map(), done = new WeakMap(), halted = new WeakMap(), stills = new WeakMap();      // stands: those that he has stopped, and since when; done: the number of what films.py wanted of it last
  let count = 0, ticks = 0, touched = -1e9, elements = -1, job = null, ctx = null, late = 0, eye = null, said = '', idle = 0, stood = 0, lay = '';      // stood: when the one he watches did not run last; lay: what lay over it; job: whose pictures are wanted, and how; eye: the one he watches; late: ms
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
    shut: shut.has(v), locked: !!v.mediaKeys, full: !!document.fullscreenElement?.contains(v), his: his.get(v) ?? 0, done: done.get(v) ?? 0, address: location.href, steers: may(v) });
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
    if (shows(v)) knows(v); halts(v); if (shows(v)) says(v);
  };
  const EVENTS = ['play', 'playing', 'pause', 'ended', 'waiting', 'seeking', 'seeked', 'emptied', 'loadeddata', 'resize', 'ratechange', 'volumechange', 'durationchange'];
  const tree = root => {                                        // what happens in a shadow tree is told to nobody outside it, so each is listened to
    if (!roots.has(root)) roots.add(root), EVENTS.forEach(kind => root.addEventListener(kind, hears, true));
    for (const e of root.querySelectorAll('*')) { if (e.shadowRoot) tree(e.shadowRoot); if (e instanceof HTMLVideoElement && shows(e)) knows(e); }
  };
  addEventListener('pointerdown', () => touched = now(), true);
  document.addEventListener('fullscreenchange', () => all.forEach(says));
  setInterval(() => {
    const n = [...roots].reduce((n, r) => n + (r === document ? document.getElementsByTagName('*').length : r.childElementCount), 0);
    if (n !== elements) tree(document), elements = n;
    for (const [n, v] of all) if (v.isConnected && shows(v)) halts(v), says(v); else if (!v.isConnected && !goes(v)) all.delete(n), told.delete(n), tell({ n, gone: true });
    for (const v of stands.keys()) if (!v.isConnected) stands.delete(v); else if (!v.paused) v.pause();      // the page has set it going, not he (some pages never give in; no sound is heard meanwhile)
    if (eye) speaks(eye), goes(eye) || (stood = now());
    if (eye && ++ticks % 4 === 0) { const o = JSON.stringify(over(numbers.get(eye))); if (o !== lay) lay = o, tell({ n: numbers.get(eye), over: true }); }
    if (ctx?.state === 'running' && (idle = [...all.values()].some(goes) ? 0 : idle + 1) > REST) ctx.suspend();
  }, TICK);

  // ---- where its picture lies in the element, and which part of the picture that is: both as shares [x, y, w, h] ----
  const lies = n => {
    const v = all.get(n), s = v && getComputedStyle(v), w = v?.clientWidth, h = v?.clientHeight;
    if (!v?.isConnected || !w || !h || !shows(v) || !v.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return null;
    const { videoWidth: a, videoHeight: b } = v, [px, py] = s.objectPosition.match(/calc\([^)]*\)|\S+/g), fit = s.objectFit;      // each: 50%, 0px, or calc(100% - 10px)
    const begins = (p, free) => [...p.matchAll(/([+-] ?)?([\d.]+)(%|px)/g)].reduce((sum, [, sign, n, unit]) => sum + (sign?.[0] === '-' ? -n : +n) * (unit === '%' ? free / 100 : 1), 0);
    const of = ([x, y, a, b], cut) => ({ box: [(v.clientLeft + x * w) / v.offsetWidth, (v.clientTop + y * h) / v.offsetHeight, a * w / v.offsetWidth, b * h / v.offsetHeight], cut });      // (with its border)
    const inside = Math.min(w / a, h / b), k = fit === 'cover' ? Math.max(w / a, h / b) : fit === 'none' || (fit === 'scale-down' && inside > 1) ? 1 : inside;
    const one = (size, p, room) => { const o = begins(p, room - size), from = Math.max(0, o), to = Math.min(room, o + size); return [from / room, (to - from) / room, (from - o) / size, (to - from) / size]; };      // the whole picture lies from o on, in a room that can be smaller
    const [bx, bw, cx, cw] = one(fit === 'fill' ? w : a * k, px, w), [by, bh, cy, ch] = one(fit === 'fill' ? h : b * k, py, h);
    return of([bx, by, bw, bh], [cx, cy, cw, ch]);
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
        x.drawImage(v, cut[0] * v.videoWidth, cut[1] * v.videoHeight, cut[2] * v.videoWidth, cut[3] * v.videoHeight, 0, 0, long, high);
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
  // What is not the player's own, at once; the player's own (buttons and shades that come and go) only when the film has run untouched for a while, such as "Skip". And only what hides the film or can be pressed. Boxes in shares of the picture's box.
  const above = e => e.assignedSlot || e.parentElement || e.getRootNode().host;
  const hides = e => { const s = getComputedStyle(e); return e instanceof HTMLImageElement || e instanceof HTMLIFrameElement || !/^rgba\(.*, 0?\.\d+\)$|, 0\)$|transparent/.test(s.backgroundColor); };
  const pressed = e => e.tabIndex >= 0 || getComputedStyle(e).cursor === 'pointer';
  const over = n => {
    const v = all.get(n), at = v && lies(n), r = v?.getBoundingClientRect(), calm = goes(v) && now() - Math.max(stood, touched) > SETTLES; if (!at) return [];
    const [x, y, w, h] = [r.left + at.box[0] * r.width, r.top + at.box[1] * r.height, at.box[2] * r.width, at.box[3] * r.height], area = e => { const r = e.getBoundingClientRect(); return r.width * r.height; };
    let own = v; for (let e = v; e; e = above(e)) if (area(e) <= area(v) * 1.35) own = e; else if (area(e)) break;
    const mine = new Set(); for (let e = v; e; e = above(e)) mine.add(e);
    const deep = (a, b, root) => root.elementsFromPoint(a, b).flatMap(e => e.shadowRoot && e.shadowRoot !== root ? [...deep(a, b, e.shadowRoot), e] : [e]), found = new Set();
    for (let i = 0; i < 16; i++) for (let j = 0; j < 10; j++) for (const e of deep(x + (i + .5) * w / 16, y + (j + .5) * h / 10, document)) {
      if (e === v) break;
      if (mine.has(e) || found.has(e) || own.contains(e) && !calm || !(hides(e) || pressed(e) && area(e) < w * h / 2) || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      found.add(e);
    }
    const boxes = [...found].map(e => e.getBoundingClientRect()).map(r => [Math.max(0, (r.left - x) / w), Math.max(0, (r.top - y) / h), Math.min(1, (r.right - x) / w), Math.min(1, (r.bottom - y) / h)]);
    return boxes.filter((a, i) => a[2] > a[0] && a[3] > a[1] && !boxes.some((b, k) => k !== i && b[0] <= a[0] && b[1] <= a[1] && b[2] >= a[2] && b[3] >= a[3] && (k < i || b.some((s, m) => s !== a[m])))).slice(0, 12);
  };
  const quiet = () => { for (const v of [...all.values(), ...document.querySelectorAll('audio')]) if (goes(v)) v.pause(); };      // Web is not in front of him any more
  return { lies, shoots, rests, heard, over: n => (lay = JSON.stringify(over(n)), JSON.parse(lay)), quiet, does: (n, what, value, number) => { const v = all.get(n); if (v) does[what](v, value), done.set(v, number), says(v); return !!v; }, it: n => all.get(n) };
})();
