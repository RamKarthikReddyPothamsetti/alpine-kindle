// What the Kindle's own browser asks of a page beside host/web/chrome.js (`ink`), which is loaded with it: where words, pictures and grounds lie, what stands on the glass, the field.
// All places are dots of the window; Z: dots in one unit of the page. Answers are plain texts, because the program that asks is written in C.
// WebKit does not know this name yet.
Document.prototype.caretPositionFromPoint ??= function (x, y) { const r = this.caretRangeFromPoint(x, y); return r && { offsetNode: r.startContainer, offset: r.startOffset }; };
globalThis.near = (() => {
  const SPLIT = '\x1f', LEAST = 32000;                         // dots: a smaller box is no ground for dots.c
  let Z = 2, items = [], stale = true, last = 0, seen = new Map(), count = 0, length = 0;
  // A picture has a number for as long as it shows the same; 0: it is not here yet, so nobody shall judge it.
  const numbers = new WeakMap(), number = e => { if (e.complete === false) return 0; const has = numbers.get(e), what = e.currentSrc ?? ''; if (has?.what === what) return has.n; numbers.set(e, { what, n: ++count }); return count; };

  // What the page places by the window would stand in front of the page wherever we look. So it is there only when the window stands at its beginning; what sticks to an edge lies where it lies in the page.
  const calm = new CSSStyleSheet(), away = new CSSStyleSheet();
  calm.replaceSync('[ink-sticks] { position: relative !important; inset: auto !important; }');
  away.replaceSync('[ink-stands], [ink-stands] * { visibility: hidden !important; }'); away.disabled = true; calm.insertRule('[ink-cut] ~ * { display: none !important; }');
  const sheets = () => { for (const s of [calm, away]) if (!document.adoptedStyleSheets.includes(s)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; };
  const marks = (e, name) => { if (!e.hasAttribute(name)) e.setAttribute(name, ''), ours++; };
  let ours = 0;                                                // changes that we have made ourselves

  const colour = c => { const m = c.match(/[\d.]+/g) ?? [0, 0, 0]; return m.slice(0, 3).map(Math.round); };
  const signs = /\p{Extended_Pictographic}/u;
  // Everything that shows something in the windows around this place, once for as long as the page does not change: { e, n: a text or null, kind, colour }. The rest of a long page is not looked at: it takes too long here.
  let from = 0, to = 0;                                        // rows of the page: what lies in between is in the list
  const lists = (place, h) => {
    items = []; from = place - h * 1.25; to = place + h * 3.5;
    const walk = (e, view, stands) => {      // stands: it stands on the glass, not in the page
      if (view === window) { const r = e.getBoundingClientRect(); if (r.height > 0 && ((r.top + Math.max(r.height, e.scrollHeight)) * Z + place < from || r.top * Z + place > to)) return; }
      const s = view.getComputedStyle(e); if (s.display === 'none') return;
      if (s.position === 'fixed') stands = true, marks(e, 'ink-stands'); else if (s.position === 'sticky' || s.position === '-webkit-sticky') marks(e, 'ink-sticks');
      const name = e.localName, picture = /^(img|video|canvas|svg|image)$/.test(name) || /url\(/.test(s.backgroundImage);
      if (picture) items.push({ e, stands, kind: 1 });
      if (!/^(rgba\(0, 0, 0, 0\)|transparent)$/.test(s.backgroundColor) || s.backgroundImage !== 'none' || parseFloat(s.borderTopWidth) + parseFloat(s.borderLeftWidth) > 0) items.push({ e, stands, kind: 2 });
      if (/^(input|textarea|select)$/.test(name)) { items.push({ e, stands, kind: 0, colour: colour(s.color) }); return; }
      if (name === 'svg') return;
      let ink = null;
      for (const c of (e.shadowRoot ?? e).childNodes) if (c.nodeType === 3) { if (/\S/.test(c.data)) items.push({ e, n: c, stands, kind: 0, colour: ink ??= colour(s.color), signs: signs.test(c.data) }); } else if (c.nodeType === 1) walk(c, view, stands);
      if (name === 'slot') for (const c of e.assignedNodes()) if (c.nodeType === 1) walk(c, view, stands);
      if (e.contentDocument?.documentElement) walk(e.contentDocument.documentElement, e.contentDocument.defaultView, stands);
    };
    if (document.documentElement) walk(document.documentElement, window, false);
    stale = false;
  };
  // What stands on the glass can belong to something far away in the page: it is found where it is seen.
  const nails = () => {
    for (const x of [.1, .5, .9]) for (const y of [.02, .5, .98]) for (let e = document.elementFromPoint(innerWidth * x, innerHeight * y); e && e !== document.documentElement; e = e.parentElement)
      if (!e.hasAttribute('ink-stands') && getComputedStyle(e).position === 'fixed') marks(e, 'ink-stands');
  };
  const off = doc => { let x = 0, y = 0; for (let f; (f = doc.defaultView?.frameElement); doc = f.ownerDocument) { const r = f.getBoundingClientRect(); x += r.left + f.clientLeft; y += r.top + f.clientTop; } return [x, y]; };
  const ruler = document.createRange();
  // Where each thing lies in the page now, and which rows of the page look different since the last time: [from, to] ...
  const lies = place => {
    const now = new Map(), rows = [], docs = new Map(), far = (a, b) => Math.abs(a - b) > 1;
    for (const i of items) {
      const doc = i.e.ownerDocument; if (!docs.has(doc)) docs.set(doc, doc === document ? [0, 0] : off(doc));
      const [dx, dy] = docs.get(doc); let r;
      if (i.n) { const own = doc === document ? ruler : doc.createRange(); own.selectNodeContents(i.n); r = own.getBoundingClientRect(); } else r = i.e.getBoundingClientRect();
      i.x = (r.left + dx) * Z; i.y = (r.top + dy) * Z + place; i.w = r.width * Z; i.h = r.height * Z;
      if (i.kind === 2 || !i.w || !i.h) continue;
      const key = i.n ?? i.e;
      if (i.stands && !away.disabled) { if (seen.has(key)) now.set(key, seen.get(key)), seen.delete(key); continue; }      // from here it cannot be seen
      const says = i.n ? i.n.data : i.kind === 1 ? (i.e.currentSrc ?? '') + i.e.complete + i.e.naturalWidth : i.e.value, was = seen.get(key); now.set(key, [i.y, i.y + i.h, says, i.x]);
      if (!was) rows.push([i.y, i.y + i.h]); else { if (far(was[0], i.y) || far(was[1], i.y + i.h) || far(was[3], i.x) || was[2] !== says) rows.push([was[0], was[1]], [i.y, i.y + i.h]); seen.delete(key); }
    }
    for (const [key, w] of seen) if (key.isConnected && (w[1] < from || w[0] > to)) now.set(key, w); else rows.push([w[0], w[1]]);
    seen = now; rows.sort((a, b) => a[0] - b[0]); const out = [];
    for (const [a, b] of rows) { const l = out.at(-1); if (l && a < l[1] + 64) l[1] = Math.max(l[1], b); else out.push([a, b]); }
    const long = document.documentElement.scrollHeight; if (long !== length) { if (from > 0) out.unshift([0, Math.max(0, from)]); out.push([to, 1e7]); length = long; }      // all that lies further away may have moved
    while (out.length > 12) { let k = 1; for (let i = 2; i < out.length; i++) if (out[i][0] - out[i - 1][1] < out[k][0] - out[k - 1][1]) k = i; out[k - 1][1] = Math.max(out[k - 1][1], out[k][1]); out.splice(k, 1); }
    return out;
  };

  // ---- a long page comes piece by piece ----
  // To lay out a whole article takes the Kindle a quarter of a minute, and he sees the first hundredth of it. So in the form without programs a page ends somewhere below him: `cut` is the last thing that is there,
  // what comes after it in the page waits, also what is still on its way. Whoever looks (look) makes sure that there is enough below.
  const plain = (() => { const t = document.createElement('template'); t.innerHTML = '<p onclick="1">'; return !t.content.firstChild.hasAttribute('onclick'); })();
  const without = globalThis.WITHOUT ?? '';                    // for measuring: engine.c
  const PIECE = 8000, WHOLE = 3000;                            // letters: so much at a time; a thing with fewer is not cut
  const FIRST = without.includes('short') ? PIECE : 3000, AHEAD = without.includes('short') ? 3.5 : 1.5;      // so much until he has the first picture, and so many windows: more than one, or it would not scroll
  let cut = null, met = false, ended = !plain || location.hash.length > 1 || (without.includes('place') && performance.getEntriesByType('navigation')[0]?.type === 'back_forward');      // met: he has the first picture
  if (plain && !without.includes('place')) history.scrollRestoration = 'manual';      // where he was is known to engine.c, and WebKit would look for it in a page that is still short
  const after = e => { for (; e && e !== document.body; e = e.parentElement) if (e.nextElementSibling) return e.nextElementSibling; return null; };
  const cuts = e => {
    for (const c of document.querySelectorAll('[ink-cut]')) c.removeAttribute('ink-cut');
    cut = e; for (; e && e !== document.body; e = e.parentElement) e.setAttribute('ink-cut', '');
  };
  const more = letters => {                                    // true: there was more
    if (ended || !document.body) return false;
    for (let e = cut ? after(cut) : document.body.firstElementChild; e;) {
      const n = e.textContent.length;
      if (n > Math.max(letters, WHOLE) && e.firstElementChild) { e = e.firstElementChild; continue; }
      letters -= n; if (letters <= 0) { cuts(e); return true; }
      e = after(e);
    }
    if (document.readyState === 'loading') return false;       // the rest is still on its way
    cuts(null); return ended = true;
  };
  const all = () => { if (!ended) ended = true, cuts(null), stirs(); };
  const enough = (place, h) => { const piece = met || place > 0 ? PIECE : FIRST; if (!cut && !more(piece)) return; while (!ended && document.documentElement.scrollHeight * Z < place + h * (met ? 3.5 : AHEAD) && more(piece)); };
  addEventListener('click', e => { if (e.composedPath?.().some(x => x.localName === 'a' && x.hash)) all(); }, true);      // to another place in this page

  const shows = home => { if (away.disabled !== home) { away.disabled = home; return true; } return false; };
  const frames = n => new Promise(done => { const late = setTimeout(done, 400), next = () => n-- ? requestAnimationFrame(next) : (clearTimeout(late), done()); next(); });

  // The window goes to a row of the page (-1: it stays) and tells what lies there, as numbers:
  // place, rows of the page, does it scroll, the rows of the window in which it scrolls (from, to), is there something at its lower edge that is only seen from here, things that a finger moves (how many: x, y, w, h, ways),
  // rows that have changed (how many: from, to), lines of words (x, y, w, h, r, g, b, signs), pictures (x, y, w, h, number), boxes (x, y, w, h)
  const look = async (to_, his, zoom, w, h) => {
    if (zoom !== Z) Z = zoom, stale = true;
    sheets();
    const step = Z % 1 ? 2 : 1;                                // units: the window stands on whole dots only
    if (shows(to_ === 0 || (to_ < 0 && scrollY === 0))) await frames(1);
    enough(to_ < 0 ? scrollY * Z : to_, h);
    if (!met && to_ > 0) await ink.go(null, false, step);      // it takes a place only in what it knows already
    const s = await ink.go(to_ < 0 ? null : to_ / Z, !!his, step), place = Math.round(s.place * Z), before = ours;
    const all = !s.lane && shows(true), fresh = stale || place - 60 < Math.max(0, from) || place + h + 60 > to;      // all: something lies over all of it: it is the page now
    if (fresh) lists(place, h);
    nails(); await frames(all || ours !== before ? 2 : 1);
    if (stale) lists(place, h);
    const changed = fresh || last !== items.length ? lies(place) : []; last = items.length;
    const letters = [], pictures = [], boxes = [], a = place - 60, b = place + h + 60;
    for (const i of items) {
      if (!(i.y < b && i.y + i.h > a && i.w > 0 && i.h > 0)) continue;
      const x = Math.round(i.x), y = Math.round(i.y - place), iw = Math.round(i.w), ih = Math.round(i.h);
      if (i.kind === 1) pictures.push(x, y, iw, ih, number(i.e));
      else if (i.kind === 2) { if (iw * ih >= LEAST && iw >= 20 && ih >= 20) boxes.push(x, y, iw, ih); }
      else if (!i.n) letters.push(x, y, iw, ih, ...i.colour, 0);
      else {
        const doc = i.n.ownerDocument, own = doc === document ? ruler : doc.createRange(), [dx, dy] = doc === document ? [0, 0] : off(doc); own.selectNodeContents(i.n);
        for (const r of own.getClientRects()) if (r.width > 0 && (r.top + dy) * Z < h + 60 && (r.bottom + dy) * Z > -60) letters.push(Math.round((r.left + dx) * Z), Math.round((r.top + dy) * Z), Math.round(r.width * Z), Math.round(r.height * Z), ...i.colour, +i.signs);
      }
    }
    const rows = s.lane ? Math.round(s.way * Z) + (s.box ? Math.round((s.box[3] - s.box[1]) * Z) + Math.round(s.box[1] * Z) : h) : h;
    const grabs = s.others.map(o => [Math.round(o[0] * Z), Math.round(o[1] * Z), Math.round((o[2] - o[0]) * Z), Math.round((o[3] - o[1]) * Z), o[4]]);
    const bar = away.disabled && s.lane && [...document.querySelectorAll('[ink-stands]')].some(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.bottom * Z > h - 60 && r.top * Z < h && e.checkVisibility({ opacityProperty: true, visibilityProperty: true }); });      // it lies at the lower edge, and from no other place can it be seen
    if (!ended) clearTimeout(soon), soon = setTimeout(() => { if (document.documentElement.scrollHeight * Z < place + h * 12 && more(PIECE * 2)) stirs(); }, 2500);      // he rests: a little more
    if (!met) { met = true; if (!ended && AHEAD < 3.5) stirs(); }      // the rest of what may be needed soon
    return [place, rows, +!!s.lane, s.box ? Math.round(s.box[1] * Z) : 0, s.box ? Math.round(s.box[3] * Z) : h, +!!bar,
      grabs.length, ...grabs.flat(), changed.length, ...changed.flat().map(v => Math.round(v)), letters.length / 8, ...letters, pictures.length / 5, ...pictures, boxes.length / 4, ...boxes].join(' ');
  };

  // Something may look different anywhere: said a moment later, once for all that happens meanwhile.
  let says = 0, soon = 0;
  const stirs = () => { stale = true; says ||= setTimeout(() => { says = 0; webkit.messageHandlers.stirs.postMessage(''); }, 150); };
  if (!ended) { sheets(); const first = new MutationObserver(() => { if (cut || ended || more(FIRST)) first.disconnect(), here(); }); first.observe(document, { subtree: true, childList: true }); }
  new MutationObserver(all => { if (all.some(m => !(m.type === 'attributes' && /^ink-/.test(m.attributeName)))) stirs(); }).observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  if (document.documentElement) new ResizeObserver(stirs).observe(document.documentElement);
  addEventListener('load', stirs, true); addEventListener('input', stirs, true); addEventListener('transitionend', stirs, true); addEventListener('animationend', stirs, true);
  document.fonts?.addEventListener('loadingdone', stirs);

  // The first picture can be taken as soon as there is enough to read, with its style, and WebKit has drawn it: that is so when it begins the second frame after. Said once, and again when the page comes back from memory.
  let said = without.includes('early') || !plain;
  const drawn = () => requestAnimationFrame(() => requestAnimationFrame(() => webkit.messageHandlers.stirs.postMessage('here')));
  const here = () => { if (!said && (cut || document.readyState !== 'loading') && [...document.querySelectorAll('link[rel~=stylesheet]')].every(l => l.sheet || l.disabled || !matchMedia(l.media).matches)) said = true, drawn(); };
  document.addEventListener('DOMContentLoaded', here); addEventListener('load', here, true); addEventListener('pageshow', e => { if (e.persisted) drawn(); });

  // His finger, in dots of the window. What it presses: a box (x0 y0 x1 y1, or nothing), then where to tap, and whether that is a field
  const press = (x, y) => { const [box, a, b, field] = ink.press(x / Z, y / Z); return [box ? 1 : 0, ...(box ?? [0, 0, 0, 0]).map(v => Math.round(v * Z)), Math.round(a * Z), Math.round(b * Z), +field].join(' '); };
  const told = () => { const m = ink.marked(); return m ? [m.boxes.length, ...m.boxes.flat().map(v => Math.round(v * Z))].join(' ') + SPLIT + (m.link ?? '') : '0' + SPLIT; };
  const hold = (x, y) => (ink.hold(x / Z, y / Z), told()), hold_to = (x, y) => (ink.hold_to(x / Z, y / Z), told());
  const words = () => ink.words().join(SPLIT);
  // One of the things that he moves with a finger, by so many dots
  let lane = null;
  const grab = (x, y, dx, dy, on) => {
    if (!lane) for (lane = document.elementFromPoint(x / Z, y / Z); lane && lane !== document.documentElement; lane = lane.parentElement ?? lane.getRootNode().host) {
      const s = getComputedStyle(lane), may = v => /auto|scroll/.test(v);
      if ((Math.abs(dx) >= Math.abs(dy) && lane.scrollWidth > lane.clientWidth + 1 && may(s.overflowX)) || (Math.abs(dy) >= Math.abs(dx) && lane.scrollHeight > lane.clientHeight + 1 && may(s.overflowY))) break;
    }
    lane?.scrollBy({ left: -dx / Z, top: -dy / Z, behavior: 'instant' }); if (!on) lane = null; stirs();
  };

  // The field that has the cursor: its kind (PROTOCOL.md, FIELD) and its box; 0: there is none. The rest comes from WebKit itself.
  const field = () => {
    let e = document.activeElement, dx = 0, dy = 0;
    for (;;) { if (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement; else if (e?.contentDocument?.activeElement) { const r = e.getBoundingClientRect(); dx += r.left; dy += r.top; e = e.contentDocument.activeElement; } else break; }
    if (!e?.matches(':read-write')) return '0';
    const wants = [e.type, e.inputMode, e.getAttribute('autocomplete')].join(' '), none = /email|url|username|one-time-code/.test(wants) || e.spellcheck === false;
    const kind = e.type === 'password' ? 5 : /number|numeric|decimal|tel|date|time|month|week/.test(wants) ? 4 : none ? 3 : e.localName === 'input' ? 1 : 2, r = e.getBoundingClientRect();
    return [kind, (r.left + dx) * Z, (r.top + dy) * Z, r.width * Z, r.height * Z].map(Math.round).join(' ');
  };
  // How many letters there are to read, counted up to so many.
  const letters = most => {
    const walk = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT); let n = 0;
    for (let t; n < most && (t = walk.nextNode());) if (/\S/.test(t.data) && !/^(script|style|noscript|template|title)$/.test(t.parentElement?.localName) && t.parentElement?.checkVisibility()) n += t.data.trim().length;
    return n;
  };
  return { look, letters, all, press, hold, hold_to, words, grab, field };
})();
