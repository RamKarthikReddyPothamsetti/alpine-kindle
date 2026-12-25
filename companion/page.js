// Runs in every page and frame, in a world of its own: the page can neither see nor change it. Called by browser.py.
globalThis.alpine ??= (() => {
  const ids = new WeakMap(), refused = [];
  let count = 0, host = null, shadow = null, memo = {};

  // A page may only go to web addresses. Anything else (mailto:, tel:, ...) would start a program on the Mac.
  globalThis.navigation?.addEventListener('navigate', e => {
    const scheme = new URL(e.destination.url).protocol;
    if (!/^(https?|about|blob):$/.test(scheme) && e.destination.url !== location.href) { e.preventDefault(); if (refused.length < 20) refused.push(scheme); }
  });

  // Letters without grey edges, a caret that does not blink (each blink would be a screen refresh), and lists that are
  // drawn inside the page (Chrome draws them in a window of their own, which is in no picture).
  // A constructed sheet, because a page's security rules can forbid added <style> elements.
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`* { -webkit-font-smoothing: none !important; caret-animation: manual !important; }
    select:not([multiple], [size]), ::picker(select) { appearance: base-select !important; }
    *, ::before, ::after { transition-duration: .01ms !important; transition-delay: 0s !important; scroll-behavior: auto !important; }`);   // not 0: pages wait for the end
  const keep = () => { if (!document.adoptedStyleSheets.includes(sheet)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet]; };
  keep();

  // Dark sites in light colours (his, 21 Dec 2026): when most of the page stands on a dark ground, all of it is turned round, and photos, films and
  // frames, parts with a photo behind them and wide light parts are turned back. Whole pages only: a light page keeps its dark header.
  // Symbols (svg) turn with the page: a white one would vanish on white.
  // A little brighter: a blue button with white words would else end as black on black (picture.py cuts at 160).
  const PHOTOS = ':is(img:not([src*=".svg" i], [src^="data:image/svg"]), video, iframe, embed, object, [style*="url("], [alpine-own])';
  const lit = new CSSStyleSheet();
  lit.replaceSync(`html { filter: invert(1) brightness(1.25) !important; } ${PHOTOS} { filter: brightness(.8) invert(1) !important; } ${PHOTOS} ${PHOTOS} { filter: none !important; }
    *, ::before, ::after { backdrop-filter: none !important; }`);   // Chrome draws those white under a turned page
  const tints = new Map(), dot = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
  const tint = c => {   // a colour in any notation (rgb, oklch, color-mix ...) -> [red, green, blue: 0 to 255, how solid it is: 0 to 1]
    if (!tints.has(c)) {
      if (tints.size > 500) tints.clear();
      dot.clearRect(0, 0, 1, 1); dot.fillStyle = '#000'; dot.fillStyle = c; dot.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = dot.getImageData(0, 0, 1, 1).data;
      tints.set(c, [r, g, b, a / 255]);
    }
    return tints.get(c);
  };
  const light = c => { const [r, g, b] = tint(c); return .3 * r + .59 * g + .11 * b; };   // 0 to 255
  const ink = c => tint(c)[3] < .5 ? null : light(c);   // null: one sees through it
  let litAt = 0, litFrom = 0, litKey = null;
  const lighten = () => {
    if (window !== top || !document.body || !/html/.test(document.contentType)) return;
    const now = performance.now(), key = location.origin + location.pathname;
    if (key !== litKey) litKey = key, litFrom = now, litAt = 0;
    if (litAt && now - litAt < (now - litFrom < 8000 ? 600 : 4000)) return;
    litAt = now;
    const root = document.documentElement, rows = new Array(80).fill(255), tall = Math.max(root.scrollHeight, innerHeight), wide = [];
    const lay = (e, from, to) => {
      const s = getComputedStyle(e), v = ink(s.backgroundColor), photo = s.backgroundImage.includes('url(');
      if (v === null && !photo) return;
      if (e !== root && e !== document.body) wide.push([e, photo ? 255 : v, to - from]);
      if (v !== null) for (let i = Math.max(0, Math.round(from / tall * 80)); i < Math.min(80, Math.round(to / tall * 80)); i++) rows[i] = v;
    };
    lay(root, 0, tall); lay(document.body, 0, tall);   // the ground of the whole window
    let n = 0;
    for (const e of document.body.querySelectorAll('*')) {
      if (++n > 3000) break;
      const r = e.getBoundingClientRect();
      if (r.width >= innerWidth * .6 && r.height >= 40) lay(e, r.top + scrollY, r.bottom + scrollY);
    }
    const dark = rows.filter(v => v < 90).length > 44 && !globalThis.alpineTube.light(), on = document.adoptedStyleSheets.includes(lit);
    if (dark !== on) document.adoptedStyleSheets = dark ? [...document.adoptedStyleSheets, lit] : document.adoptedStyleSheets.filter(s => s !== lit);
    if (dark) for (const [e, v, h] of wide) if (v > 170 && h >= 80 && !e.closest('[alpine-own]')) e.setAttribute('alpine-own', '');
  };
  // The thin strip at the top of many articles that grows with every scroll (how far one has read): under our bar it looks like a mistake (he said so).
  let stripsKey = null;
  const strips = () => {
    const key = location.href + '\n' + scrollY;
    if (key === stripsKey) return;
    stripsKey = key;
    for (const e of new Set([...document.elementsFromPoint(1, .5), ...document.querySelectorAll('[class*=progress i], [id*=progress i], [role=progressbar]')])) {
      const r = e.getBoundingClientRect();
      if (r.height > 8 || r.top > 8 || r.top < -8 || e.textContent.trim()) continue;
      for (let up = e, n = 0; up && n < 3 && up.getBoundingClientRect().height <= 8; up = up.parentElement, n++)
        if (/fixed|sticky/.test(getComputedStyle(up).position)) { e.style.setProperty('visibility', 'hidden', 'important'); break; }
    }
  };

  const reading = () => !!host && host.isConnected;
  const place = () => [visualViewport.pageLeft, visualViewport.pageTop, visualViewport.scale];
  // Players measure themselves while the page is still changing (YouTube's film stayed too small or too low after full screen): they are asked again when it is done.
  document.addEventListener('fullscreenchange', () => { for (const t of [60, 300, 900]) setTimeout(() => dispatchEvent(new Event('resize')), t); }, true);
  const there = () => [...place(), !!document.fullscreenElement, innerWidth, innerHeight, lane ? lane.scrollTop : 0];   // the same before and after its photo, or the photo is of something in between

  // ---- read ahead (companion/SPEC.md section 2): the page is scrolled away for one picture and back at once; the page must not notice ----
  // A scroll event comes a frame or two after the scroll itself, so the quiet lasts a little longer than the scrolling (`quiet`: until then, performance.now()).
  // Added at document start, in the world that runs first: no listener of the page comes before it.
  let quiet = 0, apart = false, lane = null;   // apart: the page is at another place for one picture (away), but he sees it where it was;  lane: the list that scrolls instead of the window (`scroller`), null: the window does
  for (const kind of ['scroll', 'scrollend'])
    addEventListener(kind, e => { if (performance.now() < quiet && (e.target === document || e.target === document.documentElement || e.target === lane)) e.stopImmediatePropagation(); }, true);

  // ---- the text field that has the focus ----
  const KINDS = { text: 'text', search: 'search', url: 'url', email: 'email', password: 'password', number: 'number', tel: 'number',
    date: 'number', time: 'number', month: 'number', week: 'number', 'datetime-local': 'number' };
  const active = () => {
    let e = document.activeElement;
    for (;;) {
      const inner = e?.shadowRoot?.activeElement || (e?.tagName === 'IFRAME' && e.contentDocument?.activeElement);
      if (!inner) return e;
      e = inner;
    }
  };
  const kind = e => !e || e.disabled || e.readOnly ? '' : e.isContentEditable || e.tagName === 'TEXTAREA' ? 'area'
    : e.tagName === 'INPUT' ? KINDS[e.type] || '' : '';
  // null, [which element, its kind], or 'frame' when the focus is in a frame of another site
  const field = () => {
    const e = active();
    if (e?.tagName === 'IFRAME') return 'frame';
    if (!kind(e)) return null;
    if (!ids.has(e)) ids.set(e, ++count);
    return [performance.timeOrigin + ':' + ids.get(e), kind(e)];
  };

  // Where the cursor stands in that field, in Kindle dots: [x, y, height, left and right end of its lines, letter size]. The Kindle writes there what he
  // types until the next picture comes. null: not known (a password, another site's frame, right to left, turned or scaled ones): then it shows a box of its own.
  const STYLE = ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'fontStretch', 'fontVariant', 'letterSpacing', 'wordSpacing', 'textTransform', 'textIndent', 'lineHeight', 'tabSize',
    'textAlign', 'wordBreak', 'overflowWrap', 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft'];
  let ruler = null;
  const caret = z => {
    const e = active(), v = visualViewport, k = v.scale * z, sort = kind(e);
    if (!sort || sort === 'password' || reading() || e.ownerDocument !== document) return null;
    const r = e.getBoundingClientRect(), s = getComputedStyle(e), n = p => parseFloat(s[p]) || 0;
    if (r.width < 40 || Math.abs(r.width - e.offsetWidth) > 1 || s.direction === 'rtl' || s.writingMode !== 'horizontal-tb') return null;
    const one = e.tagName === 'INPUT', edge = r.left + n('borderLeftWidth'), top = r.top + n('borderTopWidth');   // for an input Chrome's client sizes leave the padding out
    const wide = one ? r.width - n('borderLeftWidth') - n('borderRightWidth') : e.clientWidth, high = r.height - n('borderTopWidth') - n('borderBottomWidth');
    let x, y, h, px = n('fontSize'), left = edge + n('paddingLeft'), right = edge + wide - n('paddingRight');
    if (e.isContentEditable) {
      const at = e.getRootNode().getSelection?.() || getSelection();
      if (!at.rangeCount || !at.isCollapsed) return null;
      const g = at.getRangeAt(0); let q = [...g.getClientRects()].pop(), o = g.startContainer, beside = null;
      if (o.nodeType === 1) { beside = o.childNodes[g.startOffset - 1]; if (!q?.height) o = o.childNodes[g.startOffset] || o; }
      while (o && o.nodeType !== 1) o = o.parentNode;
      if (!o) return null;
      if (o.tagName === 'BR') { o = o.parentNode; if (!o || o.nodeType !== 1) return null; }
      const t = getComputedStyle(o); px = parseFloat(t.fontSize);
      if (!q?.height) {   // an empty line has no box: its own element has
        const b = o.getBoundingClientRect(), line = parseFloat(t.lineHeight) || px * 1.2;
        if (beside && beside.nodeName !== 'BR' && beside.nodeType === 1 && o === beside.parentNode) { const c = beside.getBoundingClientRect(); q = { left: c.right, top: c.top, height: c.height }; }
        else q = { left: b.left + o.clientLeft + (parseFloat(t.paddingLeft) || 0), top: b.top + o.clientTop + (parseFloat(t.paddingTop) || 0), height: line };
      }
      [x, y, h] = [q.left, q.top, q.height];
    } else {   // Chrome does not tell it for these: the same text in the same letters, beside the page
      if (!ruler?.isConnected) { const at = document.createElement('div'); at.style.cssText = 'all: initial; position: fixed; left: 0; top: 0; width: 0; height: 0; overflow: hidden; visibility: hidden;';
        ruler = at; ruler.in = at.attachShadow({ mode: 'closed' }); document.documentElement.append(at); }
      const box = document.createElement('div'), mark = document.createElement('span'), text = e.value;
      let pos = text.length; try { if (e.selectionStart !== e.selectionEnd) return null; pos = e.selectionStart ?? pos; } catch { }
      for (const p of STYLE) box.style[p] = s[p];
      Object.assign(box.style, { position: 'absolute', left: 0, top: 0, boxSizing: 'border-box', width: wide + 'px', whiteSpace: one ? 'pre' : s.whiteSpace });
      mark.textContent = '\u200b'; box.append(text.slice(0, pos), mark, text.slice(pos) || ''); ruler.in.replaceChildren(box);
      x = edge + mark.offsetLeft - e.scrollLeft; h = mark.offsetHeight;
      y = one ? top + n('paddingTop') + (high - n('paddingTop') - n('paddingBottom') - h) / 2 : top + mark.offsetTop - e.scrollTop;
      ruler.in.replaceChildren();
    }
    const out = [x - v.offsetLeft, y - v.offsetTop, h, left - v.offsetLeft, right - v.offsetLeft, px].map(a => Math.round(a * k));
    return out.every(Number.isFinite) && out[5] >= 14 && out[5] <= 90 && out[2] >= 12 && out[2] < 200 && out[0] >= out[3] - 4 && out[0] <= out[4] + 8 && out[0] > -1 && Math.abs(out[1]) < 9000 ? out : null;
  };

  // ---- the page's main thing is a video? ----
  // One to watch: not the short films without sound that play round and round in an article (claude.dev), where Save must keep the article.
  const VIDEO_PAGES = /^(?:(?:www\.|m\.)?youtube(?:-nocookie)?\.com\/(?:watch|live|shorts|embed)\b|youtu\.be\/[\w-]+|(?:www\.|player\.)?vimeo\.com\/(?:video\/)?\d+)/i;
  const isVideo = () => {
    if (/^https?:$/.test(location.protocol) && VIDEO_PAGES.test(location.host + location.pathname)) return true;
    const w = visualViewport?.width || innerWidth;
    for (const v of document.querySelectorAll('video')) {
      if (v.loop || (v.autoplay && v.muted) || v.duration < 60) continue;
      if (v.checkVisibility && !v.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      const r = v.getBoundingClientRect();
      if (r.width >= w / 2 && r.height > 0 && r.bottom > 0 && r.top < innerHeight) return true;
    }
    return false;
  };

  // ---- where the pictures are on the screen, in Kindle dots, biggest first ----
  const named = new Map();
  // A bar or a player that stands still over the picture (at that height), and is not see-through: its box, or null. The picture goes on under it, and must not be judged by it.
  const lid = (e, r, x, y) => {
    for (const t of document.elementsFromPoint(x, y)) {
      if (t === e || t.contains(e) || e.contains(t)) return null;
      if (!/^(VIDEO|IMG|CANVAS|IFRAME)$/.test(t.tagName) && ink(getComputedStyle(t).backgroundColor) === null) continue;
      const b = t.getBoundingClientRect();
      const left = Math.max(r.left, 0), right = Math.min(r.right, innerWidth);
      if (Math.min(b.right, right) - Math.max(b.left, left) < .6 * (right - left)) continue;   // a film may be narrower than its player
      for (let u = t; u && !u.contains(e); u = u.parentElement) if (/fixed|sticky/.test(getComputedStyle(u).position)) return b;
    }
    return null;
  };
  const spot = (e, z) => {   // [x, y, w, h] of the part on the screen, and how much of it that is
    const v = visualViewport, k = v.scale * z, r = e.getBoundingClientRect(), x = Math.max(0, r.left - v.offsetLeft); let y = Math.max(0, r.top - v.offsetTop);
    const w = Math.min(v.width, r.right - v.offsetLeft) - x; let h = Math.min(v.height, r.bottom - v.offsetTop) - y;
    if (w * k >= 64 && h * k >= 64 && !reading()) {
      const mid = x + w / 2 + v.offsetLeft;   // one under the other: the top bar, the player, a row of buttons
      for (let n = 0, b; n < 5 && h > 0 && (b = lid(e, r, mid, y + v.offsetTop + 1)); n++) { const cut = Math.max(0, Math.min(h, b.bottom - v.offsetTop - y)); if (!cut) break; y += cut; h -= cut; }
      for (let n = 0, b; n < 5 && h > 0 && (b = lid(e, r, mid, y + h + v.offsetTop - 1)); n++) { const cut = Math.max(0, Math.min(h, y + h - (b.top - v.offsetTop))); if (!cut) break; h -= cut; }
    }
    return w * k >= 1 && h * k >= 1 ? [[x, y, w, h].map(n => Math.round(n * k)), w * h / (r.width * r.height)] : null;
  };
  // Can this one be a picture that moves? Not while it loads, never text, and no spinners (moving.py finds out if it does move).
  const can = (e, [, , w, h]) => w >= 64 && h >= 64 && e.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    && (e.tagName === 'IMG' ? e.complete : /^(video|svg)$/i.test(e.tagName) || (!/^(iframe|canvas)$/i.test(e.tagName) && !e.textContent.trim()));
  // Where a picture is now, and what lies over it (a menu, for example): the elements on top at 25 points.
  const where = (name, z) => {
    const e = named.get(name), at = e?.isConnected && spot(e, z);
    if (!at) return null;
    const v = visualViewport, k = v.scale * z, [x, y, w, h] = at[0], on = [];
    for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) {
      const top = under((x + (i + .5) * w / 5) / k + v.offsetLeft, (y + (j + .5) * h / 5) / k + v.offsetTop);
      if (top && !ids.has(top)) ids.set(top, ++count);
      on.push(top ? ids.get(top) : 0);
    }
    return [at[0], on.join()];
  };
  // Film is never turned: a frame, and a video with sound or controls or of a minute and more (not the looping, silent ones that are drawings).
  const film = e => e.tagName === 'VIDEO' && (e.controls || e.duration >= 60 || (!e.muted && !e.loop) || !!e.closest('#movie_player'));
  // Signs of the page itself: they look like what they lie on (picture.py). Drawn ones, up to a finger's size, and everything tiny.
  const symbol = (e, w, h) => Math.min(w, h) < 64 || (Math.min(w, h) < 170 && Math.max(w, h) < 420 && (e.tagName.toLowerCase() === 'svg' || /^data:image\/svg|\.svg([?#]|$)/i.test(e.currentSrc || '')));
  // Decoration over or under the page (a glow, a pattern, falling snow): a drawing nearly as wide as the window, high or fixed to it, with something else to touch nearly everywhere in it. No picture.
  const fixed = e => { for (let u = e; u; u = u.parentElement) if (getComputedStyle(u).position === 'fixed') return true; return false; };
  const behind = (e, r) => {
    if (/^(IMG|VIDEO|IFRAME)$/.test(e.tagName) || r.width < innerWidth * .8 || (r.height < innerHeight * .5 && !fixed(e))) return false;
    const x = Math.max(0, r.left), y = Math.max(0, r.top), w = Math.min(innerWidth, r.right) - x, h = Math.min(innerHeight, r.bottom) - y;
    let n = 0;
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { const t = document.elementFromPoint(x + (i + .5) * w / 4, y + (j + .5) * h / 4); if (t && (t === e || e.contains(t))) n++; }
    return n < 5;
  };
  const pictures = (z, store = true) => {
    const root = reading() ? shadow : document, found = new Set(root.querySelectorAll('img, video, canvas, svg, iframe')), asked = new Set(found), out = [];
    // Backgrounds: only the elements under a grid of points are asked, because asking every element is slow on a long page.
    for (let i = 0; i < 8; i++) for (let j = 0; j < 10; j++)
      for (const e of root.elementsFromPoint((i + .5) * innerWidth / 8, (j + .5) * innerHeight / 10))
        if (!asked.has(e)) { asked.add(e); if (getComputedStyle(e).backgroundImage.includes('url(')) found.add(e); }   // what holds the whole page lies under every point: asked once
    if (store) named.clear();
    for (const e of found) {
      const at = spot(e, z);
      if (at) { // the place, which picture it is, how much of it is on the screen (for its brightness: picture.py), and if it can move
        if (!ids.has(e)) ids.set(e, ++count);
        const src = e.currentSrc || '', name = performance.timeOrigin + ':' + ids.get(e) + ':' + (src.length > 300 ? src.length + src.slice(-100) : src);
        if (store) named.set(name, e);
        const r = e.getBoundingClientRect(), k = visualViewport.scale * z, w = Math.round(r.width * k), h = Math.round(r.height * k);   // and: what it is (picture.py: FRAME, FILM, SYMBOL); how big the whole picture is
        if (!e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || behind(e, r) || (e.tagName === 'IMG' && !(e.complete && e.naturalWidth))) continue;   // one that still loads shows the page behind it: nothing to judge yet
        out.push([...at[0], name, at[1], can(e, at[0]) && !taken(e) && !film(e), e.tagName === 'IFRAME' ? 1 : film(e) ? 2 : symbol(e, w, h) ? 3 : 0, w, h, ...(film(e) ? [Math.round(e.currentTime * 10)] : [])]);
      }
    }
    return out.sort((a, b) => b[2] * b[3] - a[2] * a[3]).slice(0, 80);
  };

  // ---- is there something to tap here? Cookie bars and menus sit at the edges, where a tap also turns the page. ----
  // The place to tap (a little beside the finger at most), or null. Frames of other sites can't be asked: one that is fixed to the window counts.
  const BUTTONS = 'a[href], area[href], button, input, select, textarea, label, summary, video[controls], [contenteditable=""], [contenteditable=true], [onclick], ' +
    ['button', 'link', 'checkbox', 'radio', 'switch', 'tab', 'menuitem', 'option', 'textbox', 'combobox'].map(r => `[role=${r}]`).join();
  const under = (x, y) => {
    let e = document.elementFromPoint(x, y);
    for (let inner; (inner = (e === host ? shadow : e?.shadowRoot)?.elementFromPoint(x, y)) && inner !== e;) e = inner;
    return e;
  };
  const button = (x, y) => {
    let e = under(x, y);
    if (!e) return false;
    if (getComputedStyle(e).cursor === 'pointer') {   // cursor inherits: a hand on the body does not make all of it a button
      let c = e;
      for (;;) { const up = c.assignedSlot || c.parentElement || c.getRootNode()?.host; if (!up || getComputedStyle(up).cursor !== 'pointer') break; c = up; }
      if (c !== document.body && c !== document.documentElement) return true;
    }
    const frame = e.tagName === 'IFRAME';
    for (; e; e = e.assignedSlot || e.parentElement || e.getRootNode().host)
      if (e.matches(BUTTONS) || (frame && /fixed|sticky/.test(getComputedStyle(e).position))) return true;
    return false;
  };
  const press = (x, y) => [[0, 0], [0, -8], [0, 8], [-8, 0], [8, 0]].map(([a, b]) => [x + a, y + b]).find(p => button(...p)) || null;

  // The box of the link or button that a tap there would hit, in Kindle dots: it turns black under his finger. null: none, a text field (the keys
  // open), or something so big that black would hide the page.
  const box = (x, y, z) => {
    const p = press(x, y), v = visualViewport, k = v.scale * z;
    if (!p) return null;
    let e = under(...p);
    while (e && !e.matches(BUTTONS) && getComputedStyle(e.assignedSlot || e.parentElement || e.getRootNode().host || e).cursor === 'pointer' && e.parentElement) e = e.assignedSlot || e.parentElement;
    for (let up = e; up; up = up.assignedSlot || up.parentElement || up.getRootNode().host) if (up.matches(BUTTONS)) { e = up; break; }
    if (!e || e.tagName === 'IFRAME' || kind(e)) return null;
    const at = r => p[0] >= r.left - 8 && p[0] <= r.right + 8 && p[1] >= r.top - 8 && p[1] <= r.bottom + 8;   // of a link over two lines: the line he hit
    const r = [...e.getClientRects()].find(r => r.width > 2 && r.height > 2 && at(r)) || e.getBoundingClientRect();
    const left = Math.max(0, r.left - v.offsetLeft - 2), top = Math.max(0, r.top - v.offsetTop - 2);   // only what is on the screen
    const [l, t, w, h] = [left, top, Math.min(v.width, r.right - v.offsetLeft + 2) - left, Math.min(v.height, r.bottom - v.offsetTop + 2) - top].map(n => Math.round(n * k));
    return w * h < v.width * v.height * k * k * 0.3 && w > 4 && h > 4 ? [l, t, w, h] : null;
  };

  // The page as on a computer: the column under his finger, [left, width] in px of what he sees: the widest thing there that is still clearly narrower than the page.
  const part = (x, y) => {
    const v = visualViewport, w = innerWidth;
    let best = null;
    for (let e = under(x + v.offsetLeft, y + v.offsetTop); e; e = e.assignedSlot || e.parentElement || e.getRootNode().host) {
      const r = e.getBoundingClientRect?.();
      if (r && r.width > w * .62) break;
      if (r && r.width >= 160 && r.right > 0 && r.left < w) best = r;
    }
    return best ? [best.left - v.offsetLeft, best.width] : [x - w * .22, w * .44];
  };

  // ---- a video to watch under his finger? Then the Kindle's Video app plays it (apps/SPEC-video.md), and the page is not pressed. ----
  const upward = function* (e) { for (; e; e = e.assignedSlot || e.parentElement || e.getRootNode().host) yield e; };
  const above = (e, what) => { for (const u of upward(e)) if (u.matches?.(what)) return u; return null; };
  const all = (x, y, root = document) => root.elementsFromPoint(x, y).flatMap(e => e.shadowRoot && e.shadowRoot !== root ? [...all(x, y, e.shadowRoot), e] : [e]);
  const tube = address => {   // the address of a YouTube video, whatever form it has, or null
    let u; try { u = new URL(address, location.href); } catch { return null; }
    if (!/^https?:$/.test(u.protocol)) return null;
    const m = /^(?:(?:www|m|music)\.)?youtube(?:-nocookie)?\.com$/.test(u.hostname) ? u.pathname === '/watch' ? u.searchParams.get('v') : /^\/(?:shorts|embed|live|v)\/([^/]+)/.exec(u.pathname)?.[1]
      : u.hostname === 'youtu.be' ? u.pathname.slice(1) : '';
    return /^[\w-]{11}$/.test(m || '') ? 'https://www.youtube.com/watch?v=' + m : null;
  };
  const web = u => /^https?:\/\//i.test(u || '') && u.length < 4000 ? u : null;
  // A drawing that plays by itself (round and round, or short and silent) is no film. A stream (blob:) is one, also when it begins without sound.
  const watched = v => !v.loop && (film(v) || /^blob:/.test(v.currentSrc || v.src));
  const PLAYER = '.html5-video-player, #movie_player, #player, #player-container-id, ytm-player, ytd-player';
  // The post a film belongs to, in a page with many: the nearest box around it that repeats, which is to say that beside it stands one of its kind, and each has an address of its own. A post's
  // address lies under its time, else under its heading, else it is the longest. What repeats once more inside the box (the answers below a post) has addresses too, but not the box's. null: none.
  const post = v => {
    const TITLE = 'h1, h2, h3, h4, h5, h6', page = location.href.split('#')[0], known = new Map();
    const once = (e, find) => { if (!known.has(e)) known.set(e, find()); return known.get(e); };
    const links = box => once(box, () => [...(box.matches('a[href]') ? [box] : []), ...box.querySelectorAll('a[href]')].filter(a => a.host === location.host && web(a.href) && !(a.hash && a.href.split('#')[0] === page))
      .map(a => ({ a, at: a.href, way: a.pathname.split('/').filter(Boolean), rank: a.querySelector('time') ? 2 : a.closest(TITLE) || a.querySelector(TITLE) ? 1 : 0 })));
    const alike = (a, b) => a.at !== b.at && a.rank === b.rank && (a.rank > 0 || (a.way.length === b.way.length && a.way.some((part, i) => part === b.way[i])));
    const names = e => (e.getAttribute('class') || '').split(/\s+/).filter(Boolean);
    const kin = e => [...(e.parentNode?.children || [])].filter(b => b !== e && b.tagName === e.tagName && (names(b).some(n => names(e).includes(n)) || !(names(b).length || names(e).length)));
    const inner = (l, box) => { for (let e = l.a; e && e !== box; e = e.parentElement) if (kin(e).some(b => links(b).some(m => alike(l, m)))) return true; return false; };
    const own = box => links(box).filter(l => !inner(l, box)).sort((a, b) => b.rank - a.rank || b.way.length - a.way.length)[0];
    for (const box of upward(v)) {
      if (links(box).length > 300) return null;   // no longer one of many, but most of the page
      const mine = own(box);
      if (mine && kin(box).some(b => { const other = own(b); return other && alike(mine, other); })) return mine.at;
    }
    return null;
  };
  // {from: addresses to try, in this order; at: seconds it has played; title}, or null. Small pictures of videos in a list are links: they stay links.
  const movie = (x, y, tapped) => {
    const top = !reading() && under(x, y);
    if (!top) return null;
    const answer = (from, v) => (from = [...new Set(from.filter(web))]).length ? { from, at: Math.floor(v?.currentTime || 0), title: document.title } : null;
    if (top.tagName === 'IFRAME') return answer([tube(top.src) || (/^https:\/\/player\.vimeo\.com\/video\/\d+/.test(top.src) && top.src)]);
    const lite = above(top, 'lite-youtube[videoid]');
    if (lite) return answer([tube('https://youtu.be/' + lite.getAttribute('videoid'))]);
    const v = all(x, y).find(e => e.tagName === 'VIDEO'), link = above(top, 'a[href]'), press = above(top, BUTTONS);
    if (/(^|\.)youtube(-nocookie)?\.com$/.test(location.hostname)) {
      const player = above(top, PLAYER) || (v && above(v, PLAYER)) || v, id = tube(location.href);
      if (!player || (press && press !== player && !player.contains(press)) || (link && tube(link.href) !== id)) return null;   // beside it, a button over it, or a link to another video
      return answer([id || tube([...player.querySelectorAll('a[href]')].map(a => a.href).find(tube))], v);
    }
    if (!v || link || !watched(v)) return null;
    let box = v; const size = r => r.width * r.height, mine = size(v.getBoundingClientRect());   // the player around it, with its own buttons
    while (box.parentElement && size(box.parentElement.getBoundingClientRect()) <= mine * 1.35) box = box.parentElement;
    if (press && press !== v && !box.contains(press)) return null;
    return answer([v.currentSrc || v.src, (tapped && post(v)) || location.href], v);   // its own address is surely this one; the page may have several
  };

  const taken = v => v === globalThis.alpineLive?.eye();

  // Where a play sign goes (picture.py draws it): in the middle of every video that a tap would give to the Video app. [x, y, half its size, first row, last row]
  const signs = (z, getBars) => {
    const out = [], v = visualViewport, k = v.scale * z;
    if (reading()) return out;
    for (const e of document.querySelectorAll('video, iframe, lite-youtube[videoid]')) {
      const r = e.getBoundingClientRect(), small = Math.min(r.width, r.height) * k;
      if (small < 120 || !spot(e, z) || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      const x = r.left + r.width / 2, y = r.top + r.height / 2, [left, top] = [v.offsetLeft, v.offsetTop];
      let rows = [0, Math.round(v.height * k)];
      if (!(x > left && x < left + v.width && y > top && y < top + v.height && movie(x, y))) {   // its middle is off the screen or under a bar: then only what shows of the sign
        const [t, b] = getBars(), y0 = Math.max(r.top, top + t / k), y1 = Math.min(r.bottom, top + v.height - b / k), x0 = Math.max(r.left, left), x1 = Math.min(r.right, left + v.width);
        if ((y > y0 && y < y1 && x > x0 && x < x1) || y1 - y0 < 2 || x1 - x0 < 2 || !movie((x0 + x1) / 2, (y0 + y1) / 2)) continue;
        rows = [t, rows[1] - b];
      }
      out.push([Math.round((x - left) * k), Math.round((y - top) * k), Math.round(Math.min(60, small * .3)), ...rows]);
    }
    return out;
  };

  // ---- can anything under this point still move up or down? ----
  const movable = (e, down) => down ? e.scrollTop + e.clientHeight < e.scrollHeight - 1 : e.scrollTop > 0;
  const flow = e => e ? getComputedStyle(e).overflowY : '';   // a drawing or a feed opened by itself (.svg, .xml) has no body
  const room = (x, y, down) => {
    if (reading()) return movable(host, down);
    const page = document.scrollingElement || document.documentElement;
    let e = document.elementFromPoint(x, y);
    for (let inner; (inner = e?.shadowRoot?.elementFromPoint(x, y)) && inner !== e;) e = inner;
    for (; e; e = e.assignedSlot || e.parentElement || e.getRootNode().host)
      if (e !== page && e !== document.body && /auto|scroll/.test(flow(e)) && movable(e, down)) return true;
    return flow(document.documentElement) !== 'hidden' && !(flow(document.documentElement) === 'visible' && flow(document.body) === 'hidden')
      && movable(page, down);
  };

  // A row that scrolls to the side under this point goes on by so much (px, to the right is more); one that stops at each picture goes on by at least one. False: there is no such row.
  const aside = (x, y, by) => {
    let there = false;
    for (let e = reading() ? null : under(x, y); e && e !== document.body && e !== document.documentElement; e = e.assignedSlot || e.parentElement || e.getRootNode().host) {
      if (e.nodeType !== 1 || e.scrollWidth <= e.clientWidth + 1) continue;
      const st = getComputedStyle(e); if (!/auto|scroll/.test(st.overflowX)) continue;
      there = true; const was = e.scrollLeft, w = e.clientWidth;
      e.scrollBy({ left: Math.sign(by) * Math.min(.9 * w, Math.max(1.5 * Math.abs(by), st.scrollSnapType !== 'none' ? .6 * w : 0)), behavior: 'instant' });
      if (Math.abs(e.scrollLeft - was) > .5) return true;
    }
    return there;
  };

  // ---- read ahead: what does not scroll with the page ----
  // [top, bottom] in dots: how far down a fixed or stuck element covers the top of the view, and how far up one covers its bottom. Found where such
  // things sit (some points near both edges); one that is higher than 60 % of the view is no bar but a sheet, and left out.
  // Of a thing that stands still only what one can see of it stands still: many sites lay a see-through box over the page, with a round button and a bar in it (X). Its parts with a
  // ground of their own, or itself. A bar from edge to edge counts in whole rows (bars); all others are boxes that float over the page (floats): the page goes on under them.
  const paints = st => tint(st.backgroundColor)[3] > .05 || st.backgroundImage !== 'none' || !!st.backdropFilter && st.backdropFilter !== 'none';
  // Signs and words without a ground count as well, and so does what sticks out of its ground (a bar that is just growing smaller). What cannot be seen is no part.
  // Signs that lie over half of the view together are one bar, with a ground or without: what holds them all. Gives [element, has it a ground].
  const inside = (r, o) => r.left > o.left - 2 && r.right < o.right + 2 && r.top > o.top - 2 && r.bottom < o.bottom + 2;
  const partsOf = e => {
    const out = []; let n = 0;
    const go = (c, over) => {   // over: the ground it lies on
      const st = getComputedStyle(c);
      if (++n > 120 || st.display === 'none' || +st.opacity < .1) return;
      const r = c.getBoundingClientRect(), picture = /^(IMG|VIDEO|CANVAS|svg)$/.test(c.tagName), seen = st.visibility !== 'hidden' && r.width >= 1 && r.height >= 1;
      const within = over && inside(r, over);
      const own = seen && !picture && paints(st), words = seen && (picture || [...c.childNodes].some(d => d.nodeType === 3 && d.data.trim()));
      if ((own || words) && !within) out.push([c, own]);
      if (!picture) for (const d of c.children) go(d, own && !within ? r : over);
    };
    go(e, null);
    const signs = out.filter(p => !p[1]).map(p => p[0]), at = signs.map(c => c.getBoundingClientRect());
    if (!signs.length || Math.max(...at.map(r => r.right)) - Math.min(...at.map(r => r.left)) < .5 * innerWidth) return out;
    let all = signs[0];
    while (all !== e && !signs.every(c => all.contains(c))) all = all.parentElement;
    const r = all.getBoundingClientRect();
    return [[all, true], ...out.filter(([c]) => c !== all && !(all.contains(c) && inside(c.getBoundingClientRect(), r)))];
  };
  let floating = [];   // the parts that float over the page in this view
  // The page's own ground, for a bar through which the page shines: on paper that is only dirt.
  const ground = () => { for (const e of [document.body, document.documentElement]) { const c = getComputedStyle(e).backgroundColor; if (tint(c)[3] === 1) return c; } return '#fff'; };
  const solid = e => {
    const st = getComputedStyle(e), own = tint(st.backgroundColor);
    if (st.backgroundImage !== 'none' || own[3] === 1) return;
    const words = [...e.querySelectorAll('*')].find(c => c.tagName === 'svg' || [...c.childNodes].some(d => d.nodeType === 3 && d.data.trim()));
    const paper = [ground(), own[3] > .05 && `rgb(${own.slice(0, 3)})`].find(c => c && Math.abs(light(c) - light(getComputedStyle(words || e).color)) > 90);
    if (!paper) return;   // its words could not be read on it
    e.style.setProperty('background-color', paper, 'important'); e.style.setProperty('backdrop-filter', 'none', 'important');
  };
  const floats = z => {
    const now = performance.now();
    return boxes(floating.map(e => { const r = e.getBoundingClientRect(); lay.set(e, [...(lay.get(e) || []).filter(q => q[0] > now - 400), [now, r]]); return r; }), z);
  };
  // Where they were in the last moment. One that grows or shrinks while he scrolls can still be on the picture at its old size: such a place is no part of the page.
  const lay = new WeakMap();
  const hides = z => boxes(floating.map(e => (lay.get(e) || []).map(q => q[1]).reduce((a, r) => ({ left: Math.min(a.left, r.left), top: Math.min(a.top, r.top), right: Math.max(a.right, r.right), bottom: Math.max(a.bottom, r.bottom) }),
    { left: 1e9, top: 1e9, right: -1e9, bottom: -1e9 })), z);
  const boxes = (all, z) => {
    const w = innerWidth, vh = innerHeight;
    return all.filter(r => r.right - r.left > 8 && r.bottom - r.top > 8 && r.right > 0 && r.left < w && r.bottom > 0 && r.top < vh).slice(0, 12)
      .map(r => { const x = Math.max(0, r.left), y = Math.max(0, r.top); return [Math.floor(x * z), Math.floor(y * z), Math.ceil((Math.min(w, r.right) - x) * z), Math.ceil((Math.min(vh, r.bottom) - y) * z)]; });
  };
  // For a picture of the page without them. Not `visibility`: what is in them would follow one picture later for each step inwards.
  const veiled = new Map();   // what its own style said meanwhile: many sites hide a thing in their style sheet and show it with `opacity: 1` here
  const unseen = on => {
    if (on) for (const e of floating) {
      if (!veiled.has(e)) veiled.set(e, ['opacity', 'transition'].map(k => [k, e.style.getPropertyValue(k), e.style.getPropertyPriority(k)]));
      e.style.setProperty('transition', 'none', 'important'); e.style.setProperty('opacity', '0', 'important');
    } else {
      for (const [e, [opacity, transition]] of veiled) { e.style.setProperty(...opacity); getComputedStyle(e).opacity; e.style.setProperty(...transition); }   // seen again at once
      veiled.clear();
    }
  };
  // A list that is built while one scrolls moves its lines once it knows how high they are: then the picture shows another place than the one we asked for. Where some things stood:
  let stood = { y: 0, at: [] };
  const lands = () => { stood = { y: scrollY, at: [.2, .4, .6, .8].map(a => under(innerWidth / 2, a * innerHeight)).filter(e => e && e !== document.body && e !== document.documentElement).map(e => [e, e.getBoundingClientRect().top]) }; };
  const bars = z => {
    const k = visualViewport.scale * z, vh = innerHeight, seen = new Set(), light = new Set();
    let top = 0, bottom = 0;
    for (const a of [.12, .5, .88]) for (const b of [.003, .03, .06, .1, .15, .22, .3]) for (const y of [b * vh, vh - b * vh])
      for (const hit of document.elementsFromPoint(a * innerWidth, y))
        for (let e = hit; e && e !== document.body && e !== document.documentElement && !seen.has(e); e = e.parentElement) {
          seen.add(e);
          const st = getComputedStyle(e);
          if (st.position !== 'fixed' && st.position !== 'sticky') continue;
          const r = e.getBoundingClientRect();
          if (r.height < 1 || r.width < 1 || r.height > .6 * vh) continue;
          const down = st.transform === 'none' ? 0 : new DOMMatrixReadOnly(st.transform).m42;   // a header that a site pushes out little by little is stuck all the same
          if (st.position === 'sticky' && !(st.top !== 'auto' && Math.abs(r.top - down - parseFloat(st.top)) < 1.5) && !(st.bottom !== 'auto' && Math.abs(vh - r.bottom + down - parseFloat(st.bottom)) < 1.5)) continue;   // not stuck
          const parts = partsOf(e);
          const count = q => { if (q.top < .15 * vh && q.bottom < .6 * vh) top = Math.max(top, q.bottom); else if (q.bottom > .85 * vh && q.top > .4 * vh) bottom = Math.max(bottom, vh - q.top); };
          for (const [c, own] of parts) {
            const q = c.getBoundingClientRect();
            if (own && q.width >= .5 * innerWidth) solid(c);
            if (q.width > innerWidth - 4) count(q); else if (q.height < .5 * vh) light.add(c);
          }
        }
    floating = [...light].filter(e => { const r = e.getBoundingClientRect(); return r.bottom > top + 1 && r.top < vh - bottom - 1 && ![...light].some(o => o !== e && o.contains(e) && inside(r, o.getBoundingClientRect())); });
    // What stands still right under those at the top, like YouTube's row of buttons under its player: else each strip that is read ahead carries it along.
    for (let n = 0, more = top > 0; more && n < 4; n++) {
      more = false;
      for (const hit of document.elementsFromPoint(innerWidth / 2, top + 4)) {
        let low = 0;   // YouTube's holder of that row has no height itself: what is in it counts
        for (let e = hit; e && e !== document.body && e !== document.documentElement; e = e.parentElement) {
          const st = getComputedStyle(e), r = e.getBoundingClientRect();
          if (r.top < top - 6 || r.top > top + 14) { if (r.height) low = low && r.top > top - 6 ? low : 0; continue; }
          if (r.width > .8 * innerWidth) low = Math.max(low, r.bottom);
          if (st.position !== 'fixed' && !(st.position === 'sticky' && Math.abs(r.top - parseFloat(st.top)) < 1.5)) continue;
          if (low > top + 4 && low < .7 * vh) top = low, more = true;
        }
      }
    }
    return [Math.ceil(top * k), Math.ceil(bottom * k)];
  };
  // Does the window itself scroll? (Not when a list inside the page does, or the page is shorter than its window.)
  const scrolls = () => {
    const root = document.scrollingElement || document.documentElement, own = flow(document.documentElement);
    return !reading() && root.scrollHeight > innerHeight + 1 && own !== 'hidden' && !(own === 'visible' && flow(document.body) === 'hidden');
  };

  // Rows at the top and at the bottom of the view that stay where they are when he scrolls: the Kindle moves only the others with his finger. Bars, or all that is outside of
  // a list that scrolls inside the page (comments in a panel); in a Short everything (it is no page: a swipe brings the next one).
  const stands = (z, getBars) => {
    const v = visualViewport, vh = innerHeight;
    if (reading() || v.scale > 1.01) return [0, 0, 0, 0];
    if (globalThis.alpineTube.short()) return [Math.round(vh * z), 0, 0, 0];
    const e = list();
    if (!e && covered()) { floating = []; return [Math.round(vh * z), 0, 0, 0]; }
    if (e) { floating = []; const r = e.getBoundingClientRect(); return [...around(e, z), Math.ceil(Math.max(0, r.left) * z), Math.ceil(Math.max(0, innerWidth - r.right) * z)]; }
    return scrolls() ? [...getBars(), ...sides(z)] : [0, 0, 0, 0];
  };
  // A large window lies over the page (cookies, a sign-in, a question): most of the view belongs to something fixed, or a good part of it to a fixed frame, of which nobody here can
  // know how far it scrolls. Then nothing goes along with his finger: what scrolls is in that window, and the pictures show it.
  const covered = () => {
    const w = innerWidth, vh = innerHeight; let most = 0;
    for (const y of [.3, .5, .7]) for (let e = under(w / 2, y * vh); e && e !== document.body && e !== document.documentElement; e = e.assignedSlot || e.parentElement || e.getRootNode().host) {
      if (e.nodeType !== 1 || getComputedStyle(e).position !== 'fixed') continue;
      const r = e.getBoundingClientRect(), high = Math.min(vh, r.bottom) - Math.max(0, r.top), wide = Math.min(w, r.right) - Math.max(0, r.left);
      if (wide < .5 * w) break;
      if (high > .6 * vh) most++;
      else if (high > .3 * vh && (e.tagName === 'IFRAME' || [...e.querySelectorAll('iframe')].some(f => { const q = f.getBoundingClientRect(); return q.width * q.height > .6 * wide * high; }))) return true;
      break;
    }
    return most === 3;
  };
  // The same at the left and at the right: a column that stands still while the page goes on beside it (a site's menu). Only where nothing that moves lies in that column, too.
  const sides = z => {
    const w = innerWidth, vh = innerHeight, seen = new Set(), wide = [0, 0];
    for (const b of [.25, .5, .75]) for (const a of [.02, .08, .2, .8, .92, .98]) for (const hit of document.elementsFromPoint(a * w, b * vh))
      for (let e = hit; e && e !== document.body && e !== document.documentElement && !seen.has(e); e = e.parentElement) {
        seen.add(e);
        const st = getComputedStyle(e);
        if (st.position !== 'fixed' && st.position !== 'sticky') continue;
        const r = e.getBoundingClientRect(), right = r.left > w / 2;
        if (r.height < .5 * vh || r.width < 8 || (right ? w - r.left : r.right) > .5 * w) continue;
        if (st.position === 'sticky' && !(st.top !== 'auto' && Math.abs(r.top - parseFloat(st.top)) < 1.5)) continue;   // it still goes along
        const x = (Math.max(0, r.left) + Math.min(w, r.right)) / 2;
        if ([.15, .3, .45, .6, .75, .9].every(y => { const t = document.elementFromPoint(x, y * vh); return !t || e.contains(t) || t.contains(e); })) wide[+right] = Math.max(wide[+right], right ? w - r.left : r.right);
      }
    return wide.map(n => Math.ceil(n * z));
  };
  // The big list that scrolls inside the page, where his finger most likely is; and how much of the view lies above and below it.
  const list = () => {
    const vh = innerHeight;
    for (let e = under(innerWidth / 2, vh * .75); e && e !== document.body && e !== document.documentElement; e = e.assignedSlot || e.parentElement || e.getRootNode().host) {
      if (e.nodeType !== 1 || e.scrollHeight <= e.clientHeight + 1 || !/auto|scroll/.test(getComputedStyle(e).overflowY)) continue;
      const r = e.getBoundingClientRect(), top = Math.max(0, r.top), end = Math.min(vh, r.bottom);
      if (r.width > .8 * innerWidth && end - top > .25 * vh) return e;
    }
    return null;
  };
  const around = (e, z) => { const r = e.getBoundingClientRect(); return [Math.ceil(Math.max(0, r.top) * z), Math.ceil((innerHeight - Math.min(innerHeight, r.bottom)) * z)]; };

  // ---- the one thing that scrolls up and down here, for a Kindle that said `rows 1`: the window when it has at least half a view to go, else the big list. null: nothing does ----
  const lanes = new WeakMap(); let laneCount = 0;
  // All of the page is on the view: nothing goes on below. (A large frame may scroll by itself, and nobody here knows how far.)
  const whole = root => !reading() && root.scrollHeight <= innerHeight + 1 && !covered() && ![...document.querySelectorAll('iframe, frame, embed, object')].some(e => { const r = e.getBoundingClientRect(); return r.width * r.height * 4 > innerWidth * innerHeight; });
  const scroller = (z, getBars) => {
    const root = document.scrollingElement || document.documentElement, e = reading() || globalThis.alpineTube.short() || (scrolls() && root.scrollHeight > 1.5 * innerHeight) ? null : list();
    if (!e) { lane = null; return (scrolls() || whole(root)) && !globalThis.alpineTube.short() ? { id: 0, y: scrollY, len: root.scrollHeight, bars: getBars() } : null; }
    lane = e;
    if (!lanes.has(e)) lanes.set(e, ++laneCount);
    const bars = around(e, z);
    return { id: lanes.get(e), y: e.scrollTop, len: e.scrollHeight + (bars[0] + bars[1]) / z, bars };
  };
  const laneAt = () => [lane ? lanes.get(lane) : 0, lane ? lane.scrollTop : scrollY, visualViewport.scale];
  const laneTo = y => { (lane || window).scrollTo({ top: y, behavior: 'instant' }); return laneAt(); };

  // ---- words he chooses: a finger rests on one, and slides on ----
  // A word ends at a space; where a language has none, Chrome's own list of words decides. x, y and all boxes count from the window's corner.
  const REACH = 20;   // px beside a word a finger still means it
  const NO_SPACES = /[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]/;
  const texts = root => document.createTreeWalker(root, NodeFilter.SHOW_TEXT, n => n.data && n.parentElement && !/^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|OPTION)$/.test(n.parentElement.tagName) && n.parentElement.checkVisibility() ? 1 : 2);
  const blockOf = n => { let e = n.parentElement; while (e?.parentElement && getComputedStyle(e).display.startsWith('inline')) e = e.parentElement; return e; };
  const range = (a, i, b, j) => { const r = document.createRange(); r.setStart(a, i); r.setEnd(b, j); return r; };
  const beside = (r, x, y) => { const dx = Math.max(r.left - x, 0, x - r.right), dy = Math.max(r.top - y, 0, y - r.bottom); return dx * dx + dy * dy <= REACH * REACH; };
  const wordAt = (x, y) => {
    const e = under(x, y), root = e?.getRootNode(), shadowRoots = root instanceof ShadowRoot ? [root] : [];
    for (const [dx, dy] of [[0, 0], [0, -10], [0, 10], [-12, 0], [12, 0]]) {
      const p = document.caretPositionFromPoint(x + dx, y + dy, { shadowRoots }), n = p?.offsetNode;
      if (n?.nodeType !== 3) continue;
      const block = blockOf(n), nodes = [], w = texts(block);   // a word may go through several pieces: a bold letter, a link
      let all = '', at = 0;
      for (let t; (t = w.nextNode());) { if (blockOf(t) !== block) { all += ' '; continue; } if (t === n) at = all.length + p.offset; nodes.push([t, all.length]); all += t.data; }
      if (at && !/\S/.test(all[at] ?? ' ')) at--;
      if (!/\S/.test(all[at] ?? ' ')) continue;
      let a = at, b = at + 1;
      while (a > 0 && /\S/.test(all[a - 1])) a--;
      while (b < all.length && /\S/.test(all[b])) b++;
      if (NO_SPACES.test(all.slice(a, b))) { const s = new Intl.Segmenter(undefined, { granularity: 'word' }).segment(all.slice(a, b)).containing(at - a); b = a + s.index + s.segment.length; a += s.index; }
      const put = i => { const [t, from] = nodes.findLast(([, f]) => f <= i); return [t, Math.min(i - from, t.length)]; }, last = put(b - 1);
      const r = range(...put(a), last[0], last[1] + 1);
      if ([...r.getClientRects()].some(c => beside(c, x, y))) return r;
    }
    return null;
  };
  let first = null, chosen = null, line = null;   // line: he holds a line to write in; its letters are in no text of the page
  // What one can write into at this place: also under a hint that lies over it, and the field that has the cursor counts wherever its box is.
  const writes = (x, y) => {
    for (const u of upward(under(x, y))) if (u.nodeType === 1 && kind(u)) { let e = u; while (e.isContentEditable && e.parentElement?.isContentEditable) e = e.parentElement; return e; }
    const e = active(), r = e?.tagName !== 'IFRAME' && kind(e) && e.getBoundingClientRect();
    return r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom ? e : null;
  };
  const pieces = r => {   // the parts of its text, one for each text node
    const out = [], w = texts(r.commonAncestorContainer.nodeType === 3 ? r.commonAncestorContainer.parentNode : r.commonAncestorContainer);
    w.currentNode = r.startContainer;
    for (let t = r.startContainer; t && out.length < 4000; t = w.nextNode()) { out.push([t, t === r.startContainer ? r.startOffset : 0, t === r.endContainer ? r.endOffset : t.length]); if (t === r.endContainer) break; }
    return out;
  };
  const lines = (r, z) => {   // a box for each line, in Kindle dots
    const v = visualViewport, k = v.scale * z, out = [];
    for (const [t, a, b] of pieces(r)) for (const c of range(t, a, t, b).getClientRects()) {
      const last = out.at(-1), high = Math.min(c.bottom, last?.[3]) - Math.max(c.top, last?.[1]);
      if (c.width < .5) continue;
      if (last && high > .5 * Math.min(c.height, last[3] - last[1]) && c.left < last[2] + 24 && c.right > last[0] - 24) { last[0] = Math.min(last[0], c.left); last[1] = Math.min(last[1], c.top); last[2] = Math.max(last[2], c.right); last[3] = Math.max(last[3], c.bottom); }
      else out.push([c.left, c.top, c.right, c.bottom]);
    }
    return out.map(([l, t, a, b]) => [Math.max(0, l - v.offsetLeft), Math.max(0, t - v.offsetTop), Math.min(v.width, a - v.offsetLeft), Math.min(v.height, b - v.offsetTop)].map(n => Math.round(n * k)))
      .filter(([l, t, a, b]) => a > l && b > t).map(([l, t, a, b]) => [l, t, a - l, b - t]).slice(0, 80);
  };
  const say = parts => {   // the words as he reads them: a new line for each block
    let out = '', was = null;
    for (const [t, a, b] of parts) { const block = blockOf(t); if (was && block !== was) out = out.trimEnd() + '\n'; was = block; const s = t.data.slice(a, b); out += /pre/.test(getComputedStyle(block).whiteSpace) ? s : s.replace(/\s+/g, ' ').replace(/^ /, /\s$/.test(out) ? '' : ' '); }
    return out;
  };
  const words = {
    start: (x, y, z) => {
      const p = press(x, y), a = p && under(...p)?.closest?.('a[href]'), r = [...a?.getClientRects() ?? []].find(c => beside(c, x, y)), v = visualViewport, k = v.scale * z;
      const into = writes(x, y), typed = into && !into.isContentEditable, b = into?.getBoundingClientRect();
      const write = into && { write: [Math.max(0, b.left - v.offsetLeft), Math.max(0, b.top - v.offsetTop), b.width, b.height].map(n => Math.round(n * k)), full: !!typed && kind(into) !== 'password' && !!into.value };
      line = typed ? into : null; chosen = first = typed ? null : wordAt(x, y);
      if (write) return { ...write, boxes: chosen ? lines(chosen, z) : [] };
      if (r && /^(https?|mailto):/.test(a.href)) return { link: a.href, box: [r.left - v.offsetLeft, r.top - v.offsetTop, r.width, r.height].map(n => Math.max(0, Math.round(n * k))) };
      return { boxes: chosen ? lines(chosen, z) : [] };
    },
    to: (x, y, z) => {
      const r = first?.startContainer.isConnected && wordAt(x, y);
      if (!r) return null;   // between the words: it stays as it was
      if (r.startContainer.getRootNode() !== first.startContainer.getRootNode()) return null;
      const up = r.compareBoundaryPoints(Range.START_TO_START, first) < 0, a = up ? r : first, b = r.compareBoundaryPoints(Range.END_TO_END, first) > 0 ? r : first;
      chosen = range(a.startContainer, a.startOffset, b.endContainer, b.endOffset);
      return { boxes: lines(chosen, z) };
    },
    text: most => {   // with the words before and after it, from the same page
      if (line?.isConnected) return { words: line.value.slice(0, 16000), before: '', after: '' };
      if (!chosen?.startContainer.isConnected) return null;
      const own = pieces(chosen), root = chosen.startContainer.getRootNode(), body = root === document ? document.body : root, side = way => {
        const w = texts(body), edge = own[way < 0 ? 0 : own.length - 1], out = [way < 0 ? [edge[0], 0, edge[1]] : [edge[0], edge[2], edge[0].length]];
        w.currentNode = edge[0];
        for (let t, n = 0; n < most && out.length < 2000 && (t = way < 0 ? w.previousNode() : w.nextNode()); n += t.length) out[way < 0 ? 'unshift' : 'push']([t, 0, t.length]);
        return say(out);
      };
      return { words: say(own).trim().slice(0, 16000), before: side(-1).slice(-most), after: side(1).slice(0, most) };
    },
    off: () => { first = chosen = line = null; },
  };
  // Words he pastes into the field that has the cursor. The page hears of it as of any other paste, and may take them itself. null: they are in; else what is still to be typed there.
  const paste = text => {
    const e = active();
    if (!kind(e)) return text;
    if (e.tagName === 'INPUT') text = text.trim().replace(/\s*\n\s*/g, ' ');
    const d = new DataTransfer(); d.setData('text/plain', text);
    if (!e.dispatchEvent(new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true, composed: true }))) return null;
    return e.isContentEditable && e.ownerDocument.execCommand('insertText', false, text) ? null : text;
  };

  // ---- the article of a page: the smallest element that holds most of its running text ----
  const SKIP = 'nav, footer, aside, form, dialog, menu, script, style, noscript, template, button, select, textarea, input, svg, iframe, object, '
    + 'video, audio, canvas, [role=navigation], [role=complementary], [role=banner], [role=contentinfo], [role=dialog], [role=search], [aria-hidden=true], [hidden]:not([hidden=until-found])';
  const JUNK = /(^|[-_ ])(comments?|sidebar|related|recirc|shar(e|ing)|social|promo|newsletter|subscribe|cookies?|consent|adverts?|ads?|sponsor(ed)?|breadcrumbs?|toc|menu|pagination|disqus|editsection|navbox|noprint|sr-only|visually-hidden)([-_ ]|$)/i;
  const INLINE = new Set(('A ABBR ACRONYM B BDI BDO BIG BR CITE CODE DATA DEL DFN EM FONT I INS KBD LABEL MARK NOBR Q S SAMP SMALL SPAN STRIKE STRONG SUB SUP '
    + 'TIME TT U VAR WBR IMG PICTURE').split(' '));
  const name = e => (e.id || '') + ' ' + (typeof e.className === 'string' ? e.className : '');
  const skip = e => e.matches(SKIP) || (JUNK.test(name(e)) && !e.querySelector('article, main'));
  // Parts that are only folded up (Wikipedia on a phone, "details") belong to the article.
  const seen = e => e.checkVisibility() || !!e.closest('[hidden=until-found], details:not([open])');
  const tidy = s => String(s ?? '').replace(/\s+/g, ' ').trim();
  const find = () => {
    if (!document.body) return null;
    const prose = new Map();
    const weigh = e => {
      let own = 0, sum = 0;
      for (const n of e.childNodes) {
        if (n.nodeType === 3) own += tidy(n.data).length;
        else if (n.nodeType === 1 && !skip(n)) {
          if (!INLINE.has(n.tagName) || n.querySelector('p, div, li, table')) sum += weigh(n);
          else if (n.tagName !== 'A') own += tidy(n.textContent).length;
        }
      }
      if (own >= 40 && seen(e)) sum += own;   // shorter pieces are labels, not running text
      prose.set(e, sum);
      return sum;
    };
    const all = weigh(document.body);
    if (all < 500) return null;
    let root = document.body;
    for (;;) {
      const next = [...root.children].find(c => prose.get(c) >= .8 * prose.get(root));
      if (!next || /^(P|PRE|LI|TD|SPAN|FONT|UL|OL|DL|TABLE|TBODY|TR|BLOCKQUOTE|DETAILS)$/.test(next.tagName)) break;   // a long list in a text is not the text
      root = next;
    }
    // A list of articles (a feed, search results, a blog's front page) is not an article.
    const parts = [...root.querySelectorAll('article')].map(a => prose.get(a) || 0);
    if (parts.length > 2 && Math.max(...parts) < .5 * prose.get(root)) return null;
    const heads = [...root.querySelectorAll('h1, h2, h3')].filter(h => tidy(h.textContent));
    // The same when the items are cards: whole boxes that are links, with most of the words in them.
    const cards = [...root.querySelectorAll('a[href]')].filter(a => a.pathname !== location.pathname && [...a.children].some(c => !INLINE.has(c.tagName)) && seen(a));
    if (cards.length > 2 && cards.reduce((n, a) => n + tidy(a.textContent).length, 0) > .5 * tidy(root.innerText).length) return null;
    const links = heads.filter(h => { const a = h.querySelector('a[href]') || h.closest('a[href]');
      return a && !a.getAttribute('href').startsWith('#') && a.pathname !== location.pathname && tidy(a.textContent).length > .7 * tidy(h.textContent).length; });
    return links.length > 2 && links.length > .6 * heads.length ? null : root;
  };
  const article = () => {   // looked for again when the page has become another one
    const n = document.getElementsByTagName('*').length, now = performance.now();
    if (document.readyState !== 'loading' && (memo.href !== location.href || (memo.root && !memo.root.isConnected)
        || (Math.abs(n - memo.n) > memo.n / 10 && now - (memo.at || 0) >= 1000)))
      memo = { href: location.href, n, root: find(), at: now };
    return memo.href === location.href ? memo.root : null;
  };

  // ---- the article as clean elements, for the reading view and for the EPUB ----
  const TAGS = { H1: 'h2', H2: 'h2', H3: 'h3', H4: 'h4', H5: 'h4', H6: 'h4', P: 'p', UL: 'ul', OL: 'ol', LI: 'li', PRE: 'pre', CODE: 'code', KBD: 'code',
    SAMP: 'code', TT: 'code', BLOCKQUOTE: 'blockquote', TABLE: 'table', CAPTION: 'caption', THEAD: 'thead', TBODY: 'tbody', TFOOT: 'tfoot', TR: 'tr', TD: 'td',
    TH: 'th', STRONG: 'strong', B: 'b', EM: 'em', I: 'i', CITE: 'i', SUB: 'sub', SUP: 'sup', DL: 'dl', DT: 'dt', DD: 'dd', FIGURE: 'figure',
    FIGCAPTION: 'figcaption', A: 'a', S: 's', DEL: 's' };
  const el = (tag, text) => { const e = document.createElement(tag); if (text) e.textContent = text; return e; };
  const image = n => {
    const last = s => (s || '').split(/,\s+/).pop().trim().split(/\s+/)[0];   // the biggest one of a srcset
    const real = [n.dataset.src, n.dataset.original, n.dataset.lazySrc, last(n.dataset.srcset)].find(Boolean);
    const src = /^data:/.test(n.currentSrc || n.src || 'data:') && real ? real : n.currentSrc || n.src || last(n.srcset) || real;
    if (!src || (n.complete && n.naturalWidth && n.naturalWidth < 48 && n.naturalHeight < 48)) return null;   // icons and counters
    const e = el('img');
    try { e.src = new URL(src, document.baseURI).href; } catch { return null; }
    e.alt = tidy(n.alt);
    if (n.naturalWidth) { e.width = n.naturalWidth; e.height = n.naturalHeight; }   // keeps its place free, so the text does not jump when it arrives
    return e;
  };
  // ---- what cannot be copied is photographed: films, drawings, diagrams made of boxes, players (browser.py takes the pictures, before the sheet is up) ----
  const VISUAL = 'video, canvas, svg, object, embed, iframe, [role=img]', PLAYERS = /(youtube|youtube-nocookie|vimeo|loom|ted|datawrapper|flourish|codepen|observablehq|spotify|soundcloud)\./i;
  let photos = new Map();   // the box in the page -> its picture as a data: address
  const area = e => { const r = e.getBoundingClientRect(); return { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }; };
  const views = () => {
    if (reading()) return [];   // the sheet lies over them
    photos = new Map();
    const root = article(), got = [];
    if (!root) return got;
    for (let e of root.querySelectorAll(VISUAL)) {
      const r = area(e);
      if (r.w < 120 || r.h < 60 || !e.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true }) || got.some(g => g.contains(e))) continue;
      if (e.tagName === 'IFRAME' && !e.allowFullscreen && !PLAYERS.test(e.src)) continue;
      let p = e.parentElement;
      for (; p && p !== root; p = p.parentElement) if ((p.matches(SKIP) && !p.matches('[aria-hidden=true]')) || JUNK.test(name(p))) break;   // part of a menu or an advert
      if (p !== root) continue;
      // The whole diagram, with the words that lie over the drawing: as long as the box around it is hardly larger and holds no text to read.
      for (p = e.parentElement; p !== root && p.tagName !== 'FIGURE' && !p.querySelector('p, h1, h2, h3, h4, h5, h6, pre, ul, ol, table, figcaption, blockquote'); p = p.parentElement) {
        const q = area(p);
        if (q.w * q.h > 1.6 * r.w * r.h) break;
        e = p;
      }
      got.push(e);
    }
    const list = got.filter(e => !got.some(g => g !== e && g.contains(e))).slice(0, 24);
    list.forEach(e => photos.set(e, null));
    return list.map(area);
  };
  // The picture of the i-th of them; false: it shows nothing (a film that has not loaded).
  const photo = async (i, data) => {
    const map = photos, e = [...map.keys()][i], m = new Image(), c = document.createElement('canvas'), g = c.getContext('2d', { willReadFrequently: true });
    if (!e) return false;
    m.src = data;
    try { await m.decode(); } catch { return false; }
    c.width = c.height = 48; g.drawImage(m, 0, 0, 48, 48);
    const d = g.getImageData(4, 4, 40, 40).data;
    let low = 255, high = 0;
    for (let k = 0; k < d.length; k += 4) { const v = (d[k] + d[k + 1] + d[k + 2]) / 3; low = Math.min(low, v); high = Math.max(high, v); }
    if (high - low < 12) return false;
    if (map !== photos || !map.has(e)) return false;
    map.set(e, data);
    return true;
  };
  const picture = n => {
    const e = el('img'), r = area(n), film = n.matches('video, iframe') ? n : n.querySelector('video, iframe');
    e.src = photos.get(n); e.width = Math.round(r.w); e.height = Math.round(r.h);
    e.alt = tidy(n.getAttribute('aria-label') || n.title || n.querySelector('[aria-label]')?.getAttribute('aria-label') || '');
    if (film?.tagName !== 'IFRAME' || !/^https?:/.test(film.src)) return e;
    const a = el('a'); a.href = film.src; a.append(e);   // a tap opens the player
    return a;
  };

  const build = () => {
    const root = article();
    if (!root) return null;
    const meta = (...names) => { for (const n of names) { const c = tidy(document.querySelector(`meta[name="${n}"], meta[property="${n}"]`)?.content); if (c) return c; } return ''; };
    const text = css => tidy(document.querySelector(css)?.textContent);
    let data = {};   // what the page tells search engines about itself
    for (const s of document.querySelectorAll('script[type="application/ld+json"]'))
      try { for (const d of [JSON.parse(s.textContent)].flat().flatMap(d => d['@graph'] || d)) if (d.datePublished || d.author) data = { ...d, ...data }; } catch {}
    const heads = [...root.querySelectorAll('h1'), ...document.querySelectorAll('h1')].filter(h => tidy(h.textContent));
    const title = tidy(heads[0]?.textContent) || meta('og:title') || tidy(document.title) || location.hostname;
    const who = [data.author].flat().map(a => tidy(a?.name || (typeof a === 'string' ? a : ''))).filter(Boolean).join(', ');
    const author = (who || meta('author') || text('[rel=author], [itemprop=author]') || meta('article:author')).replace(/^https?:.*$/, '').slice(0, 120);
    const date = (tidy(data.datePublished) || meta('article:published_time', 'date') || document.querySelector('time[datetime]')?.getAttribute('datetime')
      || text('time')).slice(0, 10);
    const body = el('div');
    // How the page's running text looks: what stands out from it is bold, slanted, a heading or a frame there too, whatever the tag is called.
    const css = getComputedStyle, plain = [...root.querySelectorAll('p, li, div')].find(p => [...p.childNodes].reduce((n, c) => n + (c.nodeType === 3 ? tidy(c.data).length : 0), 0) > 80) || root;
    const size = parseFloat(css(plain).fontSize), heavy = c => +c.fontWeight >= 600, slanted = c => c.fontStyle !== 'normal';
    const ground = e => { for (; e; e = e.parentElement) { const c = css(e).backgroundColor; if (!/, 0\)$|^transparent$/.test(c)) return c; } return 'rgb(255, 255, 255)'; };
    const paper = ground(root), wide = root.getBoundingClientRect().width;
    const framed = (n, c) => {   // a note, a tip, a warning: a box of its own in the text
      const r = n.getBoundingClientRect(), lines = ['Top', 'Right', 'Bottom', 'Left'].filter(s => parseFloat(c['border' + s + 'Width']) && c['border' + s + 'Style'] !== 'none').length;
      return r.width > .5 * wide && r.height < 2 * innerHeight && tidy(n.textContent).length > 20 && !n.querySelector('h1')
        && ![...n.querySelectorAll('pre, table, .cm-content, .CodeMirror-code, .ace_content, .view-lines')].some(p => tidy(p.textContent).length > tidy(n.textContent).length - 60)   // code and tables have a frame already
         && (lines === 4 || (lines === 1 && parseFloat(c.borderLeftWidth) >= 2) || (!/, 0\)$/.test(c.backgroundColor) && c.backgroundColor !== paper));
    };
    const unseen = n => n.offsetWidth <= 1 || /(^|[-_ ])(sr-only|visually-hidden)([-_ ]|$)/i.test(name(n));
    // "38 <icon>min</icon><for the blind>minutes": one of the two says it. The one that is seen, if it has words.
    const twin = n => [n.previousElementSibling, n.nextElementSibling].find(s => s && (n.matches('[aria-hidden=true]') ? unseen(s) && tidy(s.textContent) : s.matches('[aria-hidden=true]') && s.offsetWidth > 1 && !tidy(s.textContent) && unseen(n)));
    const typed = c => /^(pre|break-spaces)/.test(c.whiteSpace) && /mono|courier|consolas|menlo/i.test(c.fontFamily);   // an editor in the page: code, whatever its tags are
    const copy = (from, to, inside) => {
      const code = inside || !!from.closest('pre'), around = css(from);
      for (const n of from.childNodes) {
        if (n.nodeType === 3) { to.append(n.data); continue; }
        if (n.nodeType !== 1) continue;
        if (photos.has(n)) { if (photos.get(n)) to.append(picture(n)); continue; }
        if (skip(n) && n.tagName !== 'INPUT' && !code && !n.closest('.katex, mjx-container') && n.tagName !== 'svg' && tidy(n.textContent) && twin(n)) { to.append(n.textContent); continue; }
        if (n.tagName === 'INPUT' && n.type === 'checkbox' && from.closest('li')) { to.append(n.checked ? '\u2611 ' : '\u2610 '); continue; }   // a list to tick off
        if (n.matches('svg[aria-label], [role=img][aria-label]') && !n.matches('[aria-hidden=true]') && seen(n)) { to.append('[' + tidy(n.getAttribute('aria-label')) + ']'); continue; }   // an icon in a sentence: its name
        if (skip(n)) {
          if (n.matches('[aria-hidden=true]')) for (const [p, data] of photos) if (data && n.contains(p)) to.append(picture(p));
          continue;
        }
        if (n.tagName !== 'BR' && !seen(n)) continue;
        if (n.tagName === 'IMG') { const e = image(n); if (e) to.append(e); continue; }
        if (code && n.tagName === 'BR') { to.append('\n'); continue; }
        if (n.tagName === 'BR' || n.tagName === 'HR') { to.append(el(n.tagName.toLowerCase())); continue; }
        const words = tidy(n.textContent);
        if (/^H[1-6]$/.test(n.tagName) && words === title) continue;
        if (n.tagName === 'A' && from.closest('h1, h2, h3, h4') && /^[#¶§🔗]?$/u.test(words) && !n.querySelector('img')) continue;
        // A box with words of its own is a paragraph; other boxes only hold things.
        let tag = TAGS[n.tagName];
        if (!tag && !INLINE.has(n.tagName) && [...n.childNodes].some(c => (c.nodeType === 3 && c.data.trim()) || (c.nodeType === 1 && INLINE.has(c.tagName) && tidy(c.textContent))))
          tag = [...n.querySelectorAll('*')].some(c => !INLINE.has(c.tagName)) ? 'div' : 'p';
        const look = css(n), block = !/^(inline|contents|none|ruby)/.test(look.display);
        if (code) {   // lines that are boxes: each ends its line
          if (tag !== 'code') tag = undefined;
          if (n.tagName === 'SPAN' && look.userSelect === 'none' && /^\s*\d+\s*$/.test(n.textContent)) continue;   // the numbers of the lines
          if (block && tag === undefined) { if (to.textContent && !to.textContent.endsWith('\n')) to.append('\n'); copy(n, to, code); if (!to.textContent.endsWith('\n')) to.append('\n'); continue; }
        } else if (block && (!tag || INLINE.has(n.tagName))) to.append(' ');   // words of two boxes are two words
        else if (!block && tag !== 'code' && parseFloat(look.marginLeft) >= 4 && /\S$/.test(to.textContent)) to.append(' ');
        if (!code && block && !INLINE.has(n.tagName) && n.tagName !== 'PRE' && words.length > 1 && typed(look)) {
          const p = el('pre'); copy(n, p, true); p.textContent = p.textContent.replace(/[\u200b\ufeff]/g, '').replace(/^\n+|\s+$/g, ''); to.append(p); continue;
        }
        if (!code && words && words.length < 140 && (tag === 'p' || (tag === 'div' && !n.querySelector('p'))) && parseFloat(look.fontSize) >= 1.2 * size && !from.closest('li, td, th, blockquote, figure'))
          tag = parseFloat(look.fontSize) >= 1.5 * size ? 'h2' : 'h3';   // a heading by its looks
        let e = tag ? el(tag) : to;
        if (tag && n.id) e.id = n.id;
        if (tag === 'ol') for (const a of ['start', 'reversed', 'type']) if (n.hasAttribute(a)) e.setAttribute(a, n.getAttribute(a));
        if (tag === 'li' && n.hasAttribute('value')) e.setAttribute('value', n.getAttribute('value'));
        const whole = e;
        if (!code && words && !/^(h\d|b|strong|i|em|code|th|pre|table|ul|ol|thead|tbody|tfoot|tr|a|figcaption|caption|dt|blockquote)$/.test(tag || '') && (tag || INLINE.has(n.tagName))) {
          if (heavy(look) && !heavy(around)) { const b = el('b'); e.append(b); e = b; }
          if (slanted(look) && !slanted(around)) { const i = el('i'); e.append(i); e = i; }
        }
        if (!code && !INLINE.has(n.tagName) && /^(DIV|ASIDE|SECTION)$/.test(n.tagName) && n !== root && !from.closest('table, figure, [data-alpine-box]') && framed(n, look)) {
          const f = el('div'); f.className = 'box'; to.append(f); if (tag && n.id) f.id = n.id;
          copy(n, f); if (!tidy(f.textContent) && !f.querySelector('img')) f.remove(); continue;
        }
        if (tag === 'a') {
          const same = n.hash && n.pathname === location.pathname && n.host === location.host && n.search === location.search;
          if (same) e.setAttribute('href', n.hash); else if (/^https?:$/.test(n.protocol)) e.href = n.href;
        }
        for (const a of ['colspan', 'rowspan']) if ((tag === 'td' || tag === 'th') && n.getAttribute(a)) e.setAttribute(a, n.getAttribute(a));
        copy(n, e, code);
        if (tag && (/^(td|th|tr)$/.test(tag) || whole.id || tidy(whole.textContent) || whole.querySelector('img'))) to.append(whole);
        if (!tag && block && !code) to.append(' ');
      }
    };
    copy(root, body);
    for (const a of body.querySelectorAll('a[href^="#"]')) {   // a jump to something that was left out is no link
      let id = ''; try { id = decodeURIComponent(a.getAttribute('href').slice(1)); } catch {}
      if (!id || !body.querySelector('#' + CSS.escape(id))) a.removeAttribute('href');
    }
    return { title, author, date, body };
  };

  // ---- the reading view: a white sheet over the page, which stays as it is below ----
  const READER = `* { -webkit-font-smoothing: none; box-sizing: border-box; }
    main { display: block; padding: 24px min(var(--side, 26px), 15vw) 60px; font: var(--fs, 19px)/var(--lh, 1.5) Georgia, serif; color: #000; overflow-wrap: anywhere; }
    h1 { font-size: calc(28px * var(--k, 1)); line-height: 1.2; margin: 40px 0 8px; } h2 { font-size: calc(23px * var(--k, 1)); line-height: 1.25; margin: 30px 0 10px; }
    h3 { font-size: calc(20px * var(--k, 1)); margin: 24px 0 8px; } h4 { font-size: calc(19px * var(--k, 1)); margin: 20px 0 6px; }
    .by { font-size: calc(15px * var(--k, 1)); margin: 0 0 22px; padding: 0 0 12px; border-bottom: 2px solid #000; }
    p, div.figure, figure { margin: 0 0 16px; } figcaption, caption { font-size: calc(15px * var(--k, 1)); font-style: italic; text-align: left; }
    a { color: #000; text-decoration: underline; } img { display: block; max-width: 100%; height: auto; margin: 0 auto 8px; }
    pre { white-space: pre-wrap; border: 1px solid #000; padding: 10px; margin: 0 0 16px; font: calc(15px * var(--k, 1))/1.4 Menlo, monospace; }
    code { font: 0.85em Menlo, monospace; } pre code { font-size: 1em; }
    blockquote { margin: 0 0 16px; padding: 0 0 0 14px; border-left: 3px solid #000; } ul, ol { margin: 0 0 16px; padding: 0 0 0 26px; } li { margin: 0 0 6px; }
    table { border-collapse: collapse; width: 100%; margin: 0 0 16px; font-size: calc(16px * var(--k, 1)); } td, th { border: 1px solid #000; padding: 4px 6px; text-align: left; vertical-align: top; }
    hr { border: 0; border-top: 1px solid #000; margin: 22px 0; }
    td, th { overflow-wrap: break-word; } .tight td, .tight th { overflow-wrap: anywhere; } h2 a[href^="#"], h3 a[href^="#"], h4 a[href^="#"] { text-decoration: none; }
    .box { border: 1px solid #000; padding: 12px 14px 0; margin: 0 0 16px; } .box > :first-child { margin-top: 0; } .box .box, .box:has(> pre:first-child) { border: 0; padding: 0; }`;
  // Aa and its rows hang from a line of no height at the top of the view: opening them moves no text. Plain black on white, 56 px high targets.
  const CONTROLS = `.tools { position: sticky; top: 0; height: 0; z-index: 2; font: 18px Georgia, serif; color: #000; }
    .tools button { font: bold 20px Georgia, serif; color: #000; background: #fff; border: 2px solid #000; border-radius: 0; padding: 0; margin: 0; outline: 0; height: 56px; min-width: 56px; }
    .tools .aa { position: absolute; top: 4px; right: 8px; width: 64px; } .tools .aa[aria-pressed=true] { background: #000; color: #fff; }
    .rows { position: absolute; top: 0; left: 0; right: 0; background: #fff; border-bottom: 3px solid #000; padding: 4px 80px 4px 12px; } .rows[hidden] { display: none; }
    .row { display: flex; align-items: center; height: 56px; margin: 0 0 8px; } .row:last-child { margin: 0; } .row b { width: 96px; }
    .row output { width: 64px; text-align: center; font-size: 20px; } .row button { font-size: 30px; line-height: 1; } .row button[disabled] { border-style: dashed; }`;
  // ---- the sheet's own parts: his text settings (Aa), and Back inside it ----
  // Steps, not free values: one tap is one step, and the middle one of each is what the sheet always had (the sizes of headings follow the letter size).
  const STEPS = [[16, 19, 22, 26, 30, 36], [1.3, 1.5, 1.7, 1.9], [12, 26, 48, 80]], LABELS = ['Text', 'Lines', 'Margins'];
  let steps = [1, 1, 1], trail = [], main = null, tools = null;   // the step of each; places he jumped from by a "#" link; the sheet's text; the Aa button and its rows
  const fit = () => { for (const t of main.querySelectorAll('table')) { t.classList.remove('tight'); t.classList.toggle('tight', t.offsetWidth > t.parentElement.clientWidth + 1); } };   // words are broken only where a table would be too wide
  const dress = () => {
    const [s, l, m] = steps.map((i, r) => STEPS[r][i]);
    for (const [k, v] of Object.entries({ '--fs': s + 'px', '--lh': l, '--side': m + 'px', '--k': +(s / 19).toFixed(4) })) main.style.setProperty(k, v);
    tools.vals.forEach(([less, out, more], r) => { out.textContent = STEPS[r][steps[r]]; less.disabled = !steps[r]; more.disabled = steps[r] === STEPS[r].length - 1; });
    fit();
  };
  const controls = () => {
    const aa = el('button', 'Aa'), rows = el('div'), node = el('div'), vals = [];
    node.className = 'tools'; aa.className = 'aa'; rows.className = 'rows'; rows.hidden = true; aa.setAttribute('aria-pressed', 'false');
    LABELS.forEach((name, r) => {
      const row = el('div'), out = el('output'), [less, more] = ['\u2212', '+'].map((t, i) => { const b = el('button', t); b.dataset.row = r; b.dataset.by = i * 2 - 1; return b; });
      row.className = 'row'; row.append(el('b', name), less, out, more); rows.append(row); vals.push([less, out, more]);
    });
    node.append(rows, aa);
    return { node, aa, rows, vals };
  };
  // Heights below are in the sheet's own px: when the page is scaled (it was wider than the screen) the sheet is zoomed to look as at scale 1, and rects count in the page's px.
  const unit = () => parseFloat(getComputedStyle(host).zoom) || 1;   // not a measured ratio: the sheet's size is a whole number, and far away places would be off by px
  const rect = e => { const r = e.getBoundingClientRect(), u = unit(); return { top: r.top / u, bottom: r.bottom / u, height: r.height / u }; };
  // The place he is at: the innermost block on the line at height y of the view, and how far down in it that is.
  const leaf = y => {
    let e = main;
    for (let c; (c = [...e.children].find(k => k.offsetHeight && rect(k).bottom > y));) {
      e = c;
      if (![...c.children].some(k => !getComputedStyle(k).display.startsWith('inline'))) break;
    }
    const r = rect(e);
    return { e, px: y - r.top, f: Math.min(1, Math.max(0, (y - r.top) / (r.height || 1))) };
  };
  // Puts that place at height y again: exactly (the same text), or in proportion (the text was set again, so its block has another size). How far the sheet really moved.
  const settle = (a, y, same) => {
    const r = rect(a.e), was = host.scrollTop;
    host.scrollTop += r.top + (same || a.px < 0 ? a.px : a.f * r.height) - y;
    return Math.abs(host.scrollTop - was) >= .5 ? host.scrollTop - was : 0;
  };
  const change = (r, by) => {
    const i = steps[r] + by;
    if (i < 0 || i >= STEPS[r].length) return;
    const y = rect(tools.rows).bottom + 8, at = leaf(y);   // the text just under the rows stays where it is
    steps[r] = i; dress(); settle(at, y, false);
  };
  const show = on => { tools.rows.hidden = !on; tools.aa.setAttribute('aria-pressed', String(on)); };
  const tune = e => {   // a tap for the controls; a tap anywhere else only closes the rows, so that it does not open a link by mistake
    const b = e.target.closest?.('button'), open = !tools.rows.hidden;
    if (b === tools.aa) show(!open);
    else if (b?.dataset.row) change(+b.dataset.row, +b.dataset.by);
    else if (open && !e.target.closest('.rows')) show(false);
    else return;
    e.preventDefault(); e.stopImmediatePropagation();
  };
  // A "#" link: the sheet moves there, and Back comes back to the place it left (if it moved at all).
  const jump = id => {
    const was = host.scrollTop, at = leaf(1);
    shadow.getElementById(id)?.scrollIntoView();
    if (Math.abs(host.scrollTop - was) >= .5) trail = [...trail.slice(-49), at];
  };
  const undo = () => {
    const a = reading() && trail.pop();
    if (a?.e.isConnected) settle(a, 1, true);
    return !!a;
  };
  // For service.py, which keeps these over a page change: a tap at x, y (near: one at the screen's edge, which looks for a link beside it) on a link that leaves the
  // article, or (x null) any way out: the place at the top of the sheet as [the block's number, how far down in it]. null: not such a tap.
  const exits = (x, y, near) => {
    if (!reading()) return null;
    if (x !== null) {
      const p = near ? press(x, y) || [x, y] : [x, y], link = under(...p)?.closest?.('a[href]');
      if (!link || link.getAttribute('href').startsWith('#')) return null;
    }
    const at = leaf(1), stamp = n => n.tagName + ':' + tidy(n.textContent).slice(0, 40);
    return [[main, ...main.querySelectorAll('*')].indexOf(at.e), at.px, stamp(at.e)];
  };
  const reopen = (i, px, fp) => {   // the place again, in a sheet that has been built anew: how far it had to move (images that come late move it again), null: no such block
    const e = [main, ...main.querySelectorAll('*')][i];
    if (fp !== undefined && (!e || e.tagName + ':' + tidy(e.textContent).slice(0, 40) !== fp)) return null;
    return reading() && e ? settle({ e, px }, 1, true) : null;
  };

  const reader = (on, style) => {
    if (!on) { restore(); host?.remove(); host = shadow = main = tools = null; trail = []; return false; }
    if (reading()) return true;
    const a = build();
    if (!a) return false;
    active()?.blur?.();
    host = document.createElement('div');
    shadow = host.attachShadow({ mode: 'closed' });
    const look = new CSSStyleSheet(); look.replaceSync(READER + CONTROLS); shadow.adoptedStyleSheets = [look];
    steps = STEPS.map((s, r) => { const i = Array.isArray(style) ? style[r] : 1; return Number.isInteger(i) && i >= 0 && i < s.length ? i : 1; });
    trail = [];
    main = el('main'); tools = controls();
    const by = el('p', [a.author, a.date, location.hostname].filter(Boolean).join(' · '));
    by.className = 'by';
    main.append(el('h1', a.title), by, ...a.body.childNodes);
    for (const l of main.querySelectorAll('a[href]')) l.target = '_self';
    dress();
    shadow.append(tools.node, main);
    shadow.addEventListener('click', tune);
    shadow.addEventListener('click', e => {   // a jump inside the article: the browser does not look for its target in here
      const to = e.target.closest?.('a[href^="#"]')?.getAttribute('href');
      if (to) { e.preventDefault(); let id; try { id = decodeURIComponent(to.slice(1)); } catch { return; } if (id) jump(id); }
    });
    for (const [k, v] of Object.entries({ all: 'initial', display: 'block', position: 'fixed', inset: '0', width: '100%', height: '100%', 'max-width': 'none',
      'max-height': 'none', margin: '0', padding: '0', border: '0', background: '#fff', 'overflow-x': 'hidden', 'overflow-y': 'auto', 'overscroll-behavior': 'contain',
      'z-index': '2147483647', zoom: String(1 / visualViewport.scale) })) host.style.setProperty(k, v, 'important');
    host.popover = 'manual';   // above everything, also above a page's own menus and dialogs
    document.documentElement.append(host);
    host.showPopover();
    fit();
    return true;
  };

  // ---- zoomed in with two fingers ----
  // Many pages forbid it. (browser.py also has to change the window's size for a moment: only then Chrome reads this again.)
  const viewports = new Map();
  const restore = () => { for (const [m, c] of viewports) if (m.isConnected) m.content = c; viewports.clear(); };
  const loose = () => { for (const m of document.querySelectorAll('meta[name=viewport i]')) { if (!viewports.has(m)) viewports.set(m, m.content); m.content = m.content.split(/[,;]/).filter(p => !/^\s*(user-scalable|m\w+mum-scale)/i.test(p)).join(); } };
  addEventListener('pagehide', restore);
  // A place where the wheel moves the whole page, and no list inside it: [x, y] on the screen.
  const still = () => {
    const v = visualViewport, page = document.scrollingElement || document.documentElement;
    for (const b of [.5, .25, .75, .05, .95]) for (const a of [.5, .1, .9]) {
      let e = under(a * v.width + v.offsetLeft, b * v.height + v.offsetTop);
      for (; e; e = e.assignedSlot || e.parentElement || e.getRootNode().host)
        if (e.tagName === 'IFRAME' || (e !== page && e !== document.body && /auto|scroll/.test(getComputedStyle(e).overflow) && (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1))) break;
      if (!e) return [a * v.width, b * v.height];
    }
    return [v.width / 2, v.height / 2];
  };
  // browser.py counts from the corner of the screen, the page from the corner of its window: not the same place in a page he has zoomed into.
  const here = f => (x, y, ...more) => f(x + visualViewport.offsetLeft, y + visualViewport.offsetTop, ...more);

  // Has a part of the page moved, for a picture has come or a list is being built? The rows that the Kindle keeps from there are wrong then. Some things in the view and beside it are
  // remembered with their place in the page. Gives how far the page has moved since the last time just above the view, and just below it (px); null: nothing is known.
  const marks = new Map(); let marked = null;
  const moves = () => {
    const off = lane ? lane.scrollTop : scrollY, vh = innerHeight, at = [], stuck = e => /fixed|sticky/.test(getComputedStyle(e).position);
    if (marked !== lane) { marks.clear(); marked = lane; }
    for (const [e, was] of marks) {
      const r = e.isConnected && e.getBoundingClientRect();
      if (!r || !r.height) { marks.delete(e); continue; }
      marks.set(e, r.top + off); at.push([r.top, r.top + off - was]);
    }
    for (const y of [.1, .35, .6, .85]) {
      const way = []; let e = under(innerWidth / 2, y * vh);
      for (; e && e !== document.body && e !== document.documentElement && e !== lane; e = e.parentElement) { if (stuck(e)) break; way.push(e); }
      if (e && e !== document.body && e !== document.documentElement && e !== lane) continue;   // a bar
      for (const p of way.slice(0, 16)) for (const next of ['previousElementSibling', 'nextElementSibling'])
        for (let s = p, n = 0; s && n < 4; s = s[next], n++) if (!marks.has(s) && !stuck(s)) { const r = s.getBoundingClientRect(); if (r.height) marks.set(s, r.top + off); }
    }
    for (const e of marks.keys()) { if (marks.size <= 120) break; marks.delete(e); }
    if (!at.length) return null;
    const most = side => {   // of the five that are nearest to that end of the view, what most of them say
      const beyond = at.filter(a => side < 0 ? a[0] <= 0 : a[0] >= vh), from = beyond.length ? beyond : at, end = side < 0 ? 0 : vh, n = {};
      for (const [, by] of from.sort((a, b) => Math.abs(a[0] - end) - Math.abs(b[0] - end)).slice(0, 5)) n[Math.round(by)] = (n[Math.round(by)] || 0) + 1;
      return +Object.keys(n).sort((a, b) => n[b] - n[a])[0];
    };
    return [most(-1), most(1)];
  };

  let mark = null;
  return {
    moves, place, field, tint, ink, loose, still, room: here(room), aside: here(aside), button: here(button), box: here(box), where, reader, undo, reopen, exits: (x, y, near) => x === null ? exits(null) : here(exits)(x, y, near), video: isVideo, movie: here((x, y) => movie(x, y, true)),
    pause: () => { for (const v of document.querySelectorAll('video')) v.pause(); },
    press: (x, y) => { const p = here(press)(x, y); return p && [p[0] - visualViewport.offsetLeft, p[1] - visualViewport.offsetTop]; },
    look: (z, moving, ahead, live, rows) => {
      keep(); globalThis.alpineTube.keep(); strips(); lighten();
      if (!kind(active()) && ruler) { ruler.remove(); ruler = null; }
      const all = pictures(z);
      let gotBars = null; const getBars = () => gotBars || (gotBars = bars(z));
      const film = globalThis.alpineLive?.eye();
      const main = rows ? scroller(z, getBars) : (lane = null);
      const still = stands(z, getBars);
      return { main, still, eye: film && [...named].find(([, e]) => e === film)?.[0], film: film ? Math.round(film.getBoundingClientRect().top * z) : null, floats: still[0] >= innerHeight * z - 1 || visualViewport.scale > 1.01 || reading() || !gotBars ? [] : floats(z), there: there(), full: !!document.fullscreenElement && (!film || film.videoWidth >= film.videoHeight), short: globalThis.alpineTube.short(), thumbs: !!globalThis.alpineTube.thumbs, place: place(), lit: document.adoptedStyleSheets.includes(lit), y: scrollY, field: field(), caret: caret(z), reader: reading(), canread: !!article(), type: reading() ? steps : null, video: isVideo(), tube: tube(location.href), title: document.title, pictures: all, signs: live ? [] : signs(z, getBars), over: Object.fromEntries(moving.map(n => [n, where(n, z)?.[1]])), refused: refused.splice(0),
        ...(ahead && { len: (document.scrollingElement || document.documentElement).scrollHeight, scrolls: scrolls(), bars: getBars() }) };
    },
    // Read ahead: to y (a page's own px) for one picture, with what that place holds; and back. Nothing else moves in between.
    apart: () => apart && performance.now() < quiet,
    away: (y, z, live) => { quiet = performance.now() + 3000, apart = true;
      try { const before = place(); scrollTo({ top: y, behavior: 'instant' }); const b = bars(z); unseen(true); lands(); return { before, at: scrollY, pictures: pictures(z, false), signs: live ? [] : signs(z, () => b), bars: b }; }
      catch (e) { quiet = performance.now() + 150, apart = false; throw e; } },
    there,
    floats: z => floats(z), hides: z => hides(z),
    lie: z => Object.fromEntries([...named].map(([name, e]) => [name, spot(e, z)?.[0]])),   // where the pictures of the last look are now
    slipped: () => stood.y !== scrollY || stood.at.some(([e, top]) => !e.isConnected || Math.abs(e.getBoundingClientRect().top - top) > .5),
    back: y => { try { unseen(false); scrollTo({ top: y, behavior: 'instant' }); return place(); } finally { quiet = performance.now() + 150, apart = false; } },
    lane: laneAt, laneTo,
    laneAway: (y, z, live) => { quiet = performance.now() + 3000, apart = true;
      try { const [, at] = laneTo(y), b = lane ? around(lane, z) : bars(z); unseen(true); return { at, pictures: pictures(z, false), signs: live ? [] : signs(z, () => b), bars: b }; }
      catch (e) { quiet = performance.now() + 150, apart = false; throw e; } },
    laneBack: y => { try { unseen(false); return laneTo(y); } finally { quiet = performance.now() + 150, apart = false; } },
    words: { ...words, start: here(words.start), to: here(words.to) }, paste,
    to: y => { scrollTo({ top: y, behavior: 'instant' }); return Math.abs(scrollY - y) < 2; },
    blur: () => active()?.blur?.(),
    // Another letter size, or a page turned on its side, moves everything: remember which spot of the text was on top, and put it there again. The spot lies in the innermost
    // thing there that fits into the window and does not stand still itself: of a larger one (between two paragraphs one meets what holds them all) nobody knows where its middle goes.
    hold: () => {
      const r = reading() ? shadow : document, still = e => { for (; e; e = e.parentElement) if (/fixed|sticky/.test(getComputedStyle(e).position)) return true; return false; };
      let best = null;
      for (let y = innerHeight / 6; y < innerHeight; y += 12) {
        const e = r.elementsFromPoint(innerWidth / 2, y).find(e => !tools?.node.contains(e) && !still(e)), b = e?.getBoundingClientRect();
        if (b) best ||= [e, (y - b.top) / (b.height || 1), y / innerHeight];
        if (b?.height <= innerHeight) { best = [e, (y - b.top) / (b.height || 1), y / innerHeight]; break; }
      }
      mark = best;
    },
    put: () => {
      const [e, part, y] = mark ?? [], b = e?.isConnected && e.getBoundingClientRect(); mark = null;
      if (b) (reading() ? host : document.scrollingElement || document.documentElement).scrollBy({ top: b.top + part * b.height - y * innerHeight, behavior: 'instant' });
    },
    // The text of the whole page for an agent: the article if one is found, else the whole body; one block of text per paragraph (list item, heading, ...), and the blocks
    // that are on the screen now between two marker lines.
    plain: () => {
      const BLOCK = 'P,LI,H1,H2,H3,H4,H5,H6,PRE,BLOCKQUOTE,TD,TH,DT,DD,FIGCAPTION,CAPTION,DIV,SECTION,ARTICLE,MAIN,HEADER,TR,UL,OL,TABLE,DL,FIGURE';
      const out = [], root = article() || document.body;
      let size = 0, first = -1, last = -1;
      const walk = n => {
        if (size > 2e6) return;
        if (n !== root && (n.matches(SKIP) || !seen(n))) return;
        const inner = [...n.children].some(c => c.matches(BLOCK));
        if (inner) { for (const c of n.children) walk(c); return; }
        const t = (n.innerText || '').replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
        if (!t) return;
        const r = n.getBoundingClientRect(), tag = n.tagName, mark = /^H[1-6]$/.test(tag) ? '#'.repeat(+tag[1]) + ' ' : tag === 'LI' ? '- ' : tag === 'BLOCKQUOTE' ? '> ' : '';
        if (r.bottom > 0 && r.top < innerHeight && r.height > 0) { if (first < 0) first = out.length; last = out.length; }
        out.push(mark + t); size += t.length;
      };
      walk(root);
      let text = out.join('\n\n');
      if (!text) { text = (document.body.innerText || '').trim(); first = -1; }
      else if (first >= 0) { out.splice(last + 1, 0, '--- on the screen when shared ---'); out.splice(first, 0, '--- on the screen when shared ---'); text = out.join('\n\n'); }
      return { title: tidy(document.title) || location.hostname, url: location.href, text: text.slice(0, 2e6), marked: first >= 0 };
    },
    // For the tests (selftest.py): one element of the sheet, which is closed to everyone else: where its first box is (the sheet's px), how far the sheet has scrolled and is too wide, some computed styles.
    sheet: (css, props = []) => { const e = shadow?.querySelector(css); if (!e) return null; const r = e.getClientRects()[0] || e.getBoundingClientRect(), c = getComputedStyle(e), u = unit();
      return { x: r.x / u, y: r.y / u, w: r.width / u, h: r.height / u, top: host.scrollTop, wide: host.scrollWidth - host.clientWidth, text: e.textContent, css: props.map(p => c[p]) }; },
    views, photo, part,
    article: () => { const a = build(); return a && { title: a.title, author: a.author, date: a.date, url: location.href, lang: document.documentElement.lang || 'en',
      html: new XMLSerializer().serializeToString(a.body), images: [...new Set([...a.body.querySelectorAll('img')].map(i => i.src))] }; },
  };
})();
