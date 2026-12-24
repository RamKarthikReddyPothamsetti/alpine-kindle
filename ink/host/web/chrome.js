// What we ask of a page, in a world of its own: the page sees nothing of it, and it knows no site. Called by chrome.py. All numbers are the page's own units.
// Once for each document: a window that a page opens keeps its world when its first, empty document is replaced.
if (globalThis.ink?.of !== document) globalThis.ink = (() => {
  // Ink moves the paper. So nothing in the page glides, snaps or holds on to a place by itself. And Ink draws the cursor, and what is chosen.
  const calm = new CSSStyleSheet();
  calm.replaceSync(`* { scroll-behavior: auto !important; scroll-snap-type: none !important; overflow-anchor: none !important; caret-color: transparent !important; }
    *::selection { background: transparent !important; }
    select, ::picker(select) { appearance: base-select !important; }
    ::picker(select) { max-block-size: none !important; overflow: visible !important; position: absolute !important; }`);        // a list to choose from opens in the page itself, whole: Chrome's own is a window that we never see
  const quieten = () => {
    if (!document.adoptedStyleSheets.includes(calm)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, calm];
    for (const a of document.getAnimations()) {               // what will have come to its end in a moment is there now; what goes round and round stands
      const end = a.effect?.getComputedTiming().endTime;
      if (a.playState === 'running' && a.timeline === document.timeline) try { if (end === Infinity) a.pause(); else if (end - (a.currentTime ?? 0) < 2000) a.finish(); } catch { }
    }
  };

  // ---- what scrolls ----
  const root = () => document.scrollingElement || document.documentElement;
  const flow = (e, way = 'overflowY') => getComputedStyle(e)[way];
  const down = e => e.scrollHeight - e.clientHeight, aside = e => e.scrollWidth - e.clientWidth;
  const above = e => e.assignedSlot || e.parentElement || e.getRootNode().host || e.ownerDocument?.defaultView?.frameElement;      // also out of a shadow tree, and out of a page in the page
  const inside = e => e && e !== root() && e !== document.body && e !== document.documentElement;
  const touched = (x, y) => { let e = document.elementFromPoint(x, y); for (let i; (i = e?.shadowRoot?.elementFromPoint(x, y)) && i !== e;) e = i; return e; };
  // The same through pages of this site inside the page: { e, dx, dy }, dx and dy: how far the window of e lies from ours.
  const corner = (e, dx, dy) => { const r = e.getBoundingClientRect(); return [dx + r.left + e.clientLeft, dy + r.top + e.clientTop]; };
  const at = (x, y, doc = document, dx = 0, dy = 0) => {
    let e = doc.elementFromPoint(x - dx, y - dy);
    for (let i; (i = e?.shadowRoot?.elementFromPoint(x - dx, y - dy)) && i !== e;) e = i;
    return e?.contentDocument ? at(x, y, e.contentDocument, ...corner(e, dx, dy)) : { e, dx, dy };
  };
  const seen = e => { const r = e.getBoundingClientRect(); return [Math.max(0, r.left), Math.max(0, r.top), Math.min(innerWidth, r.right), Math.min(innerHeight, r.bottom)]; };
  const most = (e, share = .5) => { const [a, b, c, d] = seen(e); return c > a && d > b && (c - a) * (d - b) > share * innerWidth * innerHeight; };
  const locked = way => { const h = flow(document.documentElement, way); return /hidden|clip/.test(h) || (h === 'visible' && document.body && /hidden|clip/.test(flow(document.body, way))); };

  // Something in the page cuts it out, so it passes by with the page although it is fixed: a poster behind a hole in the page.
  const behind = e => { while (inside(e = above(e))) if (flow(e, 'clipPath') !== 'none' || flow(e, 'clip') !== 'auto' || flow(e, 'maskImage') !== 'none') return true; return false; };

  // The one thing here that goes up and down with his finger: the page itself, or a list that fills nearly half of the window or more; of several the one with the longest way.
  // null: something lies over all of it (a question), or nothing moves.
  const find = () => {
    let best = null, shut = 0;
    const better = e => { if (down(e) > 1 && (!best || down(e) > down(best))) best = e; };
    for (const share of [.5, .75, .25]) {
      let e = touched(innerWidth / 2, innerHeight * share), closed = false;
      for (; inside(e) && !closed; e = above(e)) {
        if (/auto|scroll/.test(flow(e)) && most(e, .4)) better(e);
        closed = e.matches(':modal') || (flow(e, 'position') === 'fixed' && most(e) && !behind(e));     // what lies under it cannot be reached
      }
      shut += closed;
    }
    if (shut < 2 && !locked('overflowY') && !(best && down(best) > down(root()))) best = root();
    return { lane: best, shut: shut > 1 && !best };
  };
  // Where a finger moves something else than the paper: [left, top, right, bottom, 1 up and down + 2 to the side]
  const others = lane => {
    const found = new Map();
    for (let i = 1; i < 6; i++) for (let j = 1; j < 12; j++)
      for (let e = touched(innerWidth * i / 6, innerHeight * j / 12); inside(e) && !found.has(e); e = above(e)) {
        const ways = (e !== lane && down(e) > 1 && /auto|scroll/.test(flow(e))) + 2 * (aside(e) > 1 && /auto|scroll/.test(flow(e, 'overflowX')));
        const [a, b, c, d] = seen(e);
        found.set(e, ways && c > a && d > b && [a, b, c, d, ways]);
      }
    if (aside(root()) > 1 && !locked('overflowX')) found.set(root(), [0, 0, innerWidth, innerHeight, 2]);
    return [...found.values()].filter(Boolean);
  };

  // Does it go from screen to screen, as the page wants it (we hold that off, see `calm`)? [the first place, from one to the next], or null. Its things lie one below the other, all alike, each nearly as high as the window.
  const forced = new WeakMap(), jumps = lane => {
    if (!forced.has(lane)) { calm.disabled = true; const kind = flow(lane, 'scrollSnapType'); calm.disabled = false; forced.set(lane, /mandatory/.test(kind) && !/^x|^inline/.test(kind)); }
    return forced.get(lane);
  };
  const screens = lane => {
    const [, top, , low] = lane === root() ? [0, 0, 0, innerHeight] : seen(lane);
    for (let e = touched(innerWidth / 2, (top + low) / 2); inside(e) && e !== lane; e = above(e)) {
      const way = flow(e, 'scrollSnapAlign').split(' ')[0], other = e.nextElementSibling ?? e.previousElementSibling; if (way === 'none' || !other) continue;
      const r = e.getBoundingClientRect(), step = Math.abs(other.getBoundingClientRect().top - r.top); if (step < .6 * (low - top) || !jumps(lane)) return null;
      return [((lane.scrollTop + r.top - top + (way === 'center' ? .5 : way === 'end' ? 1 : 0) * (r.height - low + top)) % step + step) % step, step];
    }
    return null;
  };

  // ---- the window goes to a place and tells how the page lies there ----
  const frames = n => new Promise(done => { const late = setTimeout(done, 300), next = () => n-- ? requestAnimationFrame(next) : (clearTimeout(late), done()); next(); });
  const numbers = new WeakMap(); let count = 0;
  const number = e => { if (!e) return 0; if (!numbers.has(e)) numbers.set(e, ++count); return numbers.get(e); };
  let stands = { lane: null, at: 0, aside: 0 }, told = 0, quiet = false, changed = false, refused = [];
  // The page hears of a scroll only when he has gone somewhere, never when we look ahead.
  for (const kind of ['scroll', 'scrollend']) addEventListener(kind, e => { if (quiet && (e.target === document || e.target === stands.lane)) e.stopImmediatePropagation(); }, true);
  // It may go to web addresses only: any other would start a program on the computer.
  globalThis.navigation?.addEventListener('navigate', e => {
    const kind = new URL(e.destination.url).protocol;
    if (!/^(https?|about|blob):$/.test(kind) && kind !== location.protocol) { e.preventDefault(); refused.push(kind); }
  });
  // still: nothing in the page has changed since the last time.  to: a place, or null: stay. his: he is there now. step: the window stands on multiples of it only. itself: where the page had gone by itself since we were here.
  const go = async (to, his, step) => {
    const { lane, shut } = find(), was = lane?.scrollTop ?? 0, whole = place => Math.floor(place / step + .001) * step, last = lane ? whole(down(lane)) : 0;
    const same = lane === stands.lane, itself = same && Math.abs(was - stands.at) > 1 && stands.at <= (lane ? down(lane) : 0) + 1 ? was : null;
    stands.lane = lane;
    const stays = to === null || !same;                        // a place in what scrolled before means nothing in this one
    to = Math.min(whole(stays ? was : to), last);
    if (!stays) quiet = !(his && Math.abs(to - told) > .5);
    if (lane && Math.abs(was - to) > .01) lane.scrollTo({ top: to, behavior: 'instant' });
    else if (lane && his && Math.abs(was - told) > .5) quiet = false, (lane === root() ? document : lane).dispatchEvent(new Event('scroll', { bubbles: lane === root() }));      // we stood there already, only the page did not know
    quieten();
    if (!stays) await frames(2), quieten();                    // the page may answer to a scroll. (Taking the picture draws once more by itself)
    stands.at = lane?.scrollTop ?? 0; stands.aside = lane?.scrollLeft ?? 0;
    if (his) told = stands.at, quiet = false;
    const box = lane && lane !== root() ? seen(lane) : null;
    const still = !changed; changed = false;
    return { still, place: stands.at, way: Math.max(last, stands.at), aside: stands.aside, lane: number(lane), box, gone: [scrollX, scrollY], shut, itself, others: others(lane), screens: lane && screens(lane), refused: refused.splice(0), writes: /* a field has the cursor */ !!(w => w && (w.contentWindow || w.matches(':read-write')))(writes().e) };
  };
  // Anything may have changed, also where he does not see it: said a moment later, once for all that happens meanwhile.
  let says = 0;
  const stirs = () => { changed = true; says ||= setTimeout(() => { says = 0; globalThis.ink_stirs?.(''); }, 100); };
  const watcher = new MutationObserver(stirs); watcher.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  const unheard = does => { if (watcher.takeRecords().length) stirs(); does(); watcher.takeRecords(); };      // what we do to the page ourselves is no news
  if (document.documentElement) new ResizeObserver(stirs).observe(document.documentElement);         // a picture has come: the page is longer, and nothing else tells it
  // Since `go`: 0 nothing, 1 the page has changed, 2 it has gone somewhere.
  const since = () => Math.abs((stands.lane?.scrollTop ?? 0) - stands.at) > .01 || Math.abs((stands.lane?.scrollLeft ?? 0) - stands.aside) > .01 ? 2 : +changed;

  // ---- under his finger ----
  // What a tap presses is what can be chosen with the keys or shows a hand. A finger is broad: a little beside counts, too.
  const button = e => {
    for (; inside(e); e = above(e)) {
      if (e.contentWindow) return null;                        // a page of another site: we cannot know
      if (e.tabIndex < 0 && flow(e, 'cursor') !== 'pointer') continue;
      while (e.tabIndex < 0 && inside(above(e)) && flow(above(e), 'cursor') === 'pointer') e = above(e);
      return most(e) ? null : e;
    }
    return null;
  };
  // [the box of it, or null (nothing to turn dark: also a field to write in), and where to tap, is it a field]
  const press = (x, y) => {
    for (const [far, ways] of [[0, 1], [8, 8], [14, 1]]) for (let i = 0; i < ways; i++) {      // (his thumbs land low: a little more above)
      const a = x + far * Math.sin(i / ways * 2 * Math.PI), b = y - far * Math.cos(i / ways * 2 * Math.PI), { e: hit, dx, dy } = at(a, b), e = button(hit);
      if (hit?.matches(':read-write')) return [null, a, b, true];
      if (!e) continue;
      const piece = [...e.getClientRects()].find(r => a - dx >= r.left - 1 && a - dx <= r.right + 1 && b - dy >= r.top - 1 && b - dy <= r.bottom + 1) ?? e.getBoundingClientRect();      // of a link over two lines the line he hit
      return [[piece.left + dx, piece.top + dy, piece.right + dx, piece.bottom + dy], a, b, false];
    }
    return [null, x, y, false];
  };

  // ---- letters that can be read, and where they stand ----
  const block = n => { let e = n.nodeType === 1 ? n : n.parentElement ?? n.parentNode.host; while (/^(inline|contents|ruby.*)$/.test(flow(e, 'display')) && above(e)) e = above(e); return e; };
  const shown = n => {
    const e = n.parentElement ?? n.parentNode.host, r = block(n).getBoundingClientRect();
    return r.width > 2 && r.height > 2 && e.checkVisibility({ opacityProperty: true, visibilityProperty: true });      // (smaller boxes hold words for those who listen to a page)
  };
  const free = n => flow(n.parentElement ?? n.parentNode.host, 'userSelect') !== 'none';      // can be chosen: numbers of lines, for example, cannot
  const piece = (a, m, b, n) => { const r = a.ownerDocument.createRange(); r.setStart(a, m); r.setEnd(b, n); return r; };
  const breaks = n => n.localName === 'br';
  // The text and the line breaks from a place on, as [node, from, to], in the order of the page; way -1: backwards. At most so many letters.
  const letters = (top, node, n, way, most) => {
    const walk = (top.ownerDocument ?? top).createTreeWalker(top, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT), found = []; let left = most;
    if (node.nodeType !== 3) {
      const c = node.childNodes[way > 0 ? n : n - 1]; let e = c ?? node; n = null;
      if (way > 0 ? !c : c) while (e.lastChild) e = e.lastChild;                 // behind all that lies in it
      walk.currentNode = e; node = c ? e : way > 0 ? walk.nextNode() : walk.previousNode();
    } else walk.currentNode = node;
    for (; node && left > 0; node = way > 0 ? walk.nextNode() : walk.previousNode(), n = null) {
      if (node.nodeType !== 3) { if (breaks(node)) found.push([node, 0, 0]); continue; }
      const all = node.data.length, a = way > 0 ? n ?? 0 : Math.max(0, (n ?? all) - left), b = way > 0 ? Math.min(all, a + left) : n ?? all;
      if (b > a && (/\S/.test(node.data) ? shown(node) : node.parentElement)) found.push([node, a, b]), left -= /\S/.test(node.data) ? b - a : 1;
    }
    return way > 0 ? found : found.reverse();
  };
  // Such a list as he would read it: a new line where another block begins, an empty one where there is a gap between them, a tab between two that stand beside each other.
  const told_as = list => {
    let out = '', last = null;
    for (const [n, a, b] of list) {
      if (breaks(n)) { out = out.replace(/ $/, '') + '\n'; continue; }
      const keeps = flow(block(n), 'whiteSpaceCollapse'), raw = n.data.slice(a, b); let words = keeps === 'collapse' ? raw.replace(/\s+/g, ' ') : keeps === 'preserve-breaks' ? raw.replace(/[^\S\n]+/g, ' ') : raw;
      if (last && block(last) !== block(n) && /\S/.test(raw)) {
        const p = [...piece(last, 0, last, last.data.length).getClientRects()].pop(), q = piece(n, a, n, b).getClientRects()[0];
        let cell = false; for (let e = block(n); e && !e.contains(last); e = above(e)) cell ||= flow(e, 'display') === 'table-cell';
        if (p && q) out = out.replace(/[ \n]+$/, '') + (Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > .5 * Math.min(p.height, q.height) ? '\t' : q.top - p.bottom > .6 * q.height && !cell ? '\n\n' : '\n');
      }
      if (keeps === 'collapse' && /(^|\s)$/.test(out)) words = words.trimStart();
      out += words; if (/\S/.test(raw)) last = n;
    }
    return out;
  };
  // The word at this letter: [from, to] in `text`. In every script, also in those without spaces. Where no word is, the nearest before it.
  const cutter = new Intl.Segmenter(undefined, { granularity: 'word' });
  const word_in = (text, n) => {
    const from = Math.max(0, n - 200); let best = null;                    // (a text can be very long)
    for (const s of cutter.segment(text.slice(from, n + 200))) {
      const a = from + s.index;
      if (a > n && best) break;
      if (s.isWordLike) best = [a, a + s.segment.length];
    }
    return best;
  };
  // Of the letters in e, the word nearest to his finger, as a Range with its distance: first the line, then the place in it.
  const nearest = (e, x, y) => {
    const walk = e.ownerDocument.createTreeWalker(e, NodeFilter.SHOW_TEXT); let best = null;
    for (let n; (n = walk.nextNode());) {
      if (!/\S/.test(n.data) || !shown(n)) continue;
      for (const r of piece(n, 0, n, n.data.length).getClientRects()) {
        const far = [Math.max(r.top - y, y - r.bottom, 0), Math.max(r.left - x, x - r.right, 0)];
        if (r.width > 0 && (!best || far[0] < best.far[0] || (far[0] === best.far[0] && far[1] < best.far[1]))) best = { n, r, far };
      }
    }
    if (!best) return null;
    const { n, r, far } = best, doc = n.ownerDocument, root = n.getRootNode();
    const c = doc.caretPositionFromPoint(Math.min(Math.max(x, r.left + .5), r.right - .5), (r.top + r.bottom) / 2, root === doc ? {} : { shadowRoots: [root] });
    // a word can go on in the next piece of the same block: <b>w</b>ord
    const run = [n], b = block(n), other = way => { const w = doc.createTreeWalker(b, NodeFilter.SHOW_TEXT); w.currentNode = way > 0 ? run.at(-1) : run[0]; const m = way > 0 ? w.nextNode() : w.previousNode(); return m && block(m) === b ? m : null; };
    for (let m; run.length < 9 && (m = other(-1)) && !/\s$/.test(m.data) && !/^\s/.test(run[0].data);) run.unshift(m);
    for (let m; run.length < 9 && (m = other(1)) && !/^\s/.test(m.data) && !/\s$/.test(run.at(-1).data);) run.push(m);
    const start = m => run.slice(0, run.indexOf(m)).reduce((all, m) => all + m.data.length, 0), hit = run.includes(c?.offsetNode) ? start(c.offsetNode) + c.offset : start(n);
    const text = run.map(m => m.data).join(''), place = k => { for (const m of run) { if (k <= m.data.length) return [m, k]; k -= m.data.length; } };
    // the letter under the finger can be the one before the cursor
    const near = k => { const w = word_in(text, Math.max(0, k)); if (!w) return null; const [p, q] = [place(w[0]), place(w[1])], range = piece(...(p[1] === p[0].data.length && p[0] !== q[0] ? [run[run.indexOf(p[0]) + 1], 0] : p), ...q);
      return { range, off: Math.min(...[...range.getClientRects()].map(r => Math.max(r.left - x, x - r.right, 0) + Math.max(r.top - y, y - r.bottom, 0))) }; };
    const all = [near(hit), near(hit - 1), near(hit + 1)].filter(Boolean).sort((a, b) => a.off - b.off)[0];
    return all ? { range: all.range, far: Math.max(Math.hypot(...far), all.off) } : null;
  };
  const word = (x, y, reach) => {
    let { e, dx, dy } = at(x, y);
    for (let i = 0; e && i < 40; e = above(e), i++) {
      if (e.contentWindow) return null;
      const w = nearest(e, x - dx, y - dy);
      if (w) return w.far <= reach ? w.range : null;
    }
    return null;
  };
  // The lines of a range as boxes of our window; what stands beside each other in a line is one.
  const boxes = range => {
    const out = [], [dx, dy] = off(range.startContainer.ownerDocument), top = range.commonAncestorContainer, walk = top.ownerDocument.createTreeWalker(top, NodeFilter.SHOW_TEXT);
    for (let n = top.nodeType === 3 ? top : walk.nextNode(); n && out.length < 2000; n = walk.nextNode()) {
      if (!range.intersectsNode(n) || !/\S/.test(n.data) || !shown(n) || !(loose || free(n))) continue;
      for (const r of piece(n, n === range.startContainer ? range.startOffset : 0, n, n === range.endContainer ? range.endOffset : n.data.length).getClientRects()) {
        if (r.width < 1) continue;
        const l = out.at(-1), same = l && Math.min(l[3], r.bottom + dy) - Math.max(l[1], r.top + dy) > .6 * Math.min(l[3] - l[1], r.height), gap = same && Math.max(l[0], r.left + dx) - Math.min(l[2], r.right + dx);
        if (same && gap < r.height) l[0] = Math.min(l[0], r.left + dx), l[1] = Math.min(l[1], r.top + dy), l[2] = Math.max(l[2], r.right + dx), l[3] = Math.max(l[3], r.bottom + dy);
        else out.push([r.left + dx, r.top + dy, r.right + dx, r.bottom + dy]);
      }
    }
    return out;
  };
  const off = doc => { let dx = 0, dy = 0; for (let f; (f = doc.defaultView?.frameElement); doc = f.ownerDocument) [dx, dy] = corner(f, dx, dy); return [dx, dy]; };

  // ---- words he marks ----
  // Nothing of it is seen by the page. Only in a field Chrome's own choice is used: what he types takes its place.
  let marks = null, loose = false;                             // { first, last: Ranges, link }, or { field, a, b } for a line to write in; loose: he began in letters that cannot be chosen otherwise
  const line_at = (x, y) => { const { e, dx, dy } = at(x, y); if (!e || !e.matches(':read-write') || !('value' in e) || e.selectionStart === null) return null; const w = word_in(e.value, e.ownerDocument.caretPositionFromPoint(x - dx, y - dy)?.offset ?? 0); return { e, w: w ?? [0, e.value.length] }; };
  const chooses = () => {
    if (marks.field) { marks.field.focus({ preventScroll: true }); marks.field.setSelectionRange(Math.min(marks.a[0], marks.b[0]), Math.max(marks.a[1], marks.b[1])); return; }
    let host = marks.first.startContainer.parentElement; if (!host?.isContentEditable) return;
    while (host.parentElement?.isContentEditable) host = host.parentElement;
    const r = joined(); marks.host = host; host.focus({ preventScroll: true }); host.ownerDocument.getSelection().setBaseAndExtent(r.startContainer, r.startOffset, r.endContainer, r.endOffset);
  };
  const joined = () => { const { first: a, last: b } = marks, back = b.compareBoundaryPoints(Range.START_TO_START, a) < 0, r = a.cloneRange(); if (back) r.setStart(b.startContainer, b.startOffset); if (b.compareBoundaryPoints(Range.END_TO_END, a) > 0) r.setEnd(b.endContainer, b.endOffset); return r; };
  const hold = (x, y) => {
    let { e } = at(x, y), link = null; marks = null;
    const l = line_at(x, y); if (l) { marks = { field: l.e, a: l.w, b: l.w }; chooses(); return; }
    for (; e && !link; e = above(e)) if (e.matches(':any-link')) link = String(e.href?.baseVal ?? e.href);
    const range = word(x, y, 24);
    if (range) loose = !free(range.startContainer);
    if (range || link) marks = { first: range, last: range, link: /^(https?|mailto|tel):/.test(link) ? link : null };
    if (range) chooses();
  };
  const hold_to = (x, y) => {
    if (marks?.field) { const l = line_at(x, y); if (l?.e === marks.field) marks.b = l.w, chooses(); return; }
    if (!marks?.first) return;
    const w = word(x, y, Infinity);
    if (w && w.startContainer.getRootNode() === marks.first.startContainer.getRootNode()) marks.last = w, marks.link = null, chooses();
  };
  const hold_off = () => {
    const f = marks?.field, h = marks?.host; marks = null; loose = false;
    if (f) f.setSelectionRange(f.selectionEnd, f.selectionEnd); else if (h) h.ownerDocument.getSelection().collapseToEnd();
  };
  // { boxes, link }, or null: nothing is marked (in a field: `field` tells it)
  const marked = () => {
    if (!marks || marks.field || marks.host) return null;
    const r = marks.first && joined();
    return r && (r.collapsed || !r.startContainer.isConnected) ? (marks = null) : { boxes: r ? boxes(r) : [], link: marks.link };
  };
  const AROUND = 2000;
  // [the words, what stands before, what stands after]
  const words = () => {
    const f = field(true); if (f?.chosen) return f.kind === 5 ? ['', '', ''] : [f.chosen, f.before, f.after];
    if (!marks?.first) return ['', '', ''];
    const r = joined(), root = r.startContainer.getRootNode(), end = r.endContainer, all = [], mine = list => told_as(list.filter(([n]) => loose || breaks(n) || free(n)));
    for (const l of letters(root, r.startContainer, r.startOffset, 1, 1e5)) {
      if (l[0] === end) { all.push([end, l[1], r.endOffset]); break; }
      if (!(end.compareDocumentPosition(l[0]) & Node.DOCUMENT_POSITION_PRECEDING)) break;
      all.push(l);
    }
    return [mine(all).trim(), mine(letters(root, r.startContainer, r.startOffset, -1, AROUND)), mine(letters(root, end, r.endOffset, 1, AROUND))];
  };

  // ---- the field he writes in ----
  const trees = new WeakMap(), secrets = new WeakSet();      // what Chrome itself has made inside a line to write in: only chrome.py can reach it, and gives it here
  let lent = null;                                             // an element that chrome.py asks for: a page of another site, or a field without its tree
  const other = (x, y) => { const { e, dx, dy } = at(x, y); return e?.contentWindow ? (lent = e, corner(e, dx, dy)) : null; };
  const writes = () => {
    let doc = document, dx = 0, dy = 0, e;
    for (;;) {
      e = doc.activeElement; for (let i; (i = e?.shadowRoot?.activeElement);) e = i;
      if (!e?.contentDocument) return { e, dx, dy };
      [dx, dy] = corner(e, dx, dy); doc = e.contentDocument;
    }
  };
  const cursor = (host, node, n) => {
    const r = piece(node, n, node, n), near = node.childNodes?.[n] ?? node.childNodes?.[n - 1];
    let b = [...r.getClientRects()].pop() ?? (near?.nodeType === 1 && near.getBoundingClientRect());
    if (b?.height) return [near && node.childNodes[n] !== near ? b.right : b.left, b.top, b.height];
    b = host.getBoundingClientRect(); const s = getComputedStyle(host), v = k => parseFloat(s[k]) || 0;      // an empty one: where the first letter will stand
    return [b.left + v('borderLeftWidth') + v('paddingLeft'), b.top + v('borderTopWidth') + v('paddingTop'), v('lineHeight') || v('fontSize') * 1.2];
  };
  // null: none. { frame }: it is in a page of another site, that one has to be asked. { asks }: chrome.py shall give its tree first.
  const field = whole => {
    const { e, dx, dy } = writes();
    lent = e;
    if (e?.contentWindow) return { frame: corner(e, dx, dy) };
    if (!e?.matches(':read-write')) return null;
    const line = 'value' in e; if (line && !trees.has(e)) return { asks: true };
    const tree = line ? trees.get(e) : e.getRootNode(), host = line ? [...tree.querySelectorAll('*')].find(h => getComputedStyle(h).webkitUserModify !== 'read-only') : e, view = e.ownerDocument.defaultView, how = view.getComputedStyle(e);
    if ([host, e].some(h => h && getComputedStyle(h).webkitTextSecurity !== 'none')) secrets.add(e);
    const wants = [e.type, e.inputMode, e.getAttribute('autocomplete')].join(' '), no_words = /email|url|username|one-time-code/.test(wants) || e.spellcheck === false || /off|none/.test([e.getAttribute('autocorrect'), e.getAttribute('autocapitalize')].join(' '));
    const kind = secrets.has(e) ? 5 : /number|numeric|decimal|tel|date|time|month|week/.test(wants) ? 4 : no_words ? 3 : line && !('rows' in e) ? 1 : 2;
    const r = e.getBoundingClientRect(), out = { kind, box: [r.left + dx, r.top + dy, r.right + dx, r.bottom + dy], cursor: null, before: '', after: '', chosen: '', boxes: [] };
    const s = host && (tree.getSelection ? tree : e.ownerDocument).getSelection(); if (!s?.rangeCount) return out;
    const range = s.getRangeAt(0), c = cursor(host, range.endContainer, range.endOffset);
    if (c[0] >= r.left - 2 && c[0] <= r.right + 2 && c[1] + c[2] > r.top && c[1] < r.bottom) out.cursor = [c[0] + dx, Math.max(c[1], r.top) + dy, Math.min(c[1] + c[2], r.bottom) - Math.max(c[1], r.top)];
    if (!range.collapsed) out.boxes = [...range.getClientRects()].map(b => [Math.max(b.left, r.left) + dx, Math.max(b.top, r.top) + dy, Math.min(b.right, r.right) + dx, Math.min(b.bottom, r.bottom) + dy]).filter(b => b[2] > b[0] && b[3] > b[1]);
    if (kind === 5) { out.chosen = range.collapsed ? '' : '\u2022'; return out; }
    const read = (node, n, way) => told_as(letters(host, node, n, way, whole ? AROUND : 200));
    out.before = read(range.startContainer, range.startOffset, -1); out.after = read(range.endContainer, range.endOffset, 1).replace(/\n$/, '');
    if (!range.collapsed) out.chosen = String(range);
    return out;
  };

  // ---- what lies between his fingers, to be found again when the page is laid out anew ----
  let kept = null;
  const keep = (x, y) => {
    const { e, dx, dy } = at(x, y); if (!e) { kept = null; return; }
    const w = word(x, y, 0), r = (w ?? e).getBoundingClientRect(), share = (v, a, b) => b > a ? (v - a) / (b - a) : 0;
    kept = [w ?? e, share(x - dx, r.left, r.right), share(y - dy, r.top, r.bottom)];
  };
  const found = () => {
    if (!kept) return null;
    const [what, a, b] = kept, [dx, dy] = off(what.ownerDocument ?? what.startContainer.ownerDocument), r = what.getBoundingClientRect(); kept = null;
    return [dx + r.left + a * r.width, dy + r.top + b * r.height];
  };

  const empties = () => document.documentElement.replaceChildren();

  // ---- the page as something to read ----
  const everything = () => letters(document.body, document.body, 0, 1, 1e6);
  const text = () => told_as(everything()).trim();
  const on_glass = () => told_as(everything().filter(([n, a, b]) => n.nodeType !== 3 || [...piece(n, a, n, b).getClientRects()].some(r => r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth))).trim();
  // Running text is a block of some length that is not mostly links. What holds nearly all of it on the page is what one reads there.
  const RUNNING = 60, LEAST = 400;
  const reading = () => {
    const own = new Map(), sums = new Map(), plus = (m, e, all, links) => { const v = m.get(e) ?? [0, 0]; m.set(e, [v[0] + all, v[1] + links]); };
    for (const [n] of everything()) if (n.nodeType === 3) { const all = n.data.replace(/\s+/g, ' ').length; plus(own, block(n), all, n.parentElement.closest(':any-link') ? all : 0); }
    for (const [b, [all, links]] of own) for (let e = b, runs = all >= RUNNING && links * 2 < all ? all : 0; e; e = e.parentElement) plus(sums, e, runs, 0);
    let top = document.body, sum = e => sums.get(e)?.[0] ?? 0;
    for (let next; (next = [...top.children].find(c => sum(c) > .75 * sum(top))) && !own.has(next);) top = next;
    return { top, letters: sum(top), own };
  };
  const reads = () => { const { top, letters: all } = reading(); return told_as(all < LEAST ? everything() : everything().filter(([n]) => top.contains(n))).trim(); };      // the words of what one reads there; of the whole page, if that is nothing
  const readable = () => reading().letters >= LEAST;
  const same_words = s => s.replace(/[\W_]+/g, '').toLowerCase() || s.trim();
  let pictures = [];
  // { title, language, body } as XHTML, null: there is nothing to read. How a thing looks says what it is, for many pages are made of nothing but boxes. A picture is <img id="pN"/>, chrome.py takes it from the window.
  const article = () => {
    const { top, letters: all, own } = reading(); if (all < LEAST) return null;
    const plain = s => s.replace(/[\0-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    const sizes = new Map(); for (const [b, [n]] of own) if (top.contains(b) && n >= RUNNING) { const s = parseFloat(flow(b, 'fontSize')); sizes.set(s, (sizes.get(s) ?? 0) + n); }
    const usual = [...sizes].sort((a, b) => b[1] - a[1])[0][0], out = []; pictures = [];
    const is = (e, way, v) => flow(e, way) === v, bold = e => +flow(e, 'fontWeight') >= 600, ruler = new OffscreenCanvas(1, 1).getContext('2d'), wide = c => ruler.measureText(c).width, fonts = new Map();
    const mono = e => { const f = flow(e, 'fontFamily'); if (!fonts.has(f)) ruler.font = '40px ' + f, fonts.set(f, Math.abs(wide('i') - wide('W')) < .1); return fonts.get(f); };      // every letter as wide as the others
    const picture = e => { const r = e.getBoundingClientRect(); return (/^(img|video|canvas|svg|math)$/i.test(e.localName) || /url\(/.test(flow(e, 'backgroundImage'))) && r.width > 80 && r.height > 50 && e.textContent.trim().length < 200; };
    const share = e => { let n = 0, links = 0; for (const [b, [x, y]] of own) if (e.contains(b)) n += x, links += y; return [n, links]; };
    const out_of_it = e => !e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) || /fixed|sticky/.test(flow(e, 'position')) || (!e.matches(':any-link') && (e.tabIndex >= 0 || is(e, 'cursor', 'pointer')) && e.textContent.trim().length < RUNNING);
    const inline = n => {
      if (n.nodeType === 3) return plain(n.data.replace(/\s+/g, ' ')); if (n.nodeType !== 1 || out_of_it(n)) return ''; if (breaks(n)) return '<br/>'; if (picture(n)) return ''; 
      let s = [...n.childNodes].map(inline).join(''); const p = n.parentElement; if (!s.trim()) return s;
      if (mono(n) && !mono(p)) s = `<code>${s}</code>`; if (bold(n) && !bold(p)) s = `<b>${s}</b>`; if (is(n, 'fontStyle', 'italic') && !is(p, 'fontStyle', 'italic')) s = `<i>${s}</i>`;
      for (const way of ['super', 'sub']) if (is(n, 'verticalAlign', way)) s = `<${way.slice(0, 3)}>${s}</${way.slice(0, 3)}>`;
      return n.matches(':any-link') && /^http/.test(n.href) ? `<a href="${plain(n.href)}">${s}</a>` : /^inline$/.test(flow(n, 'display')) ? s : ` ${s} `;
    };
    const flat = n => n.nodeType === 3 || (n.nodeType === 1 && /^(inline|contents|ruby)/.test(flow(n, 'display')) && !picture(n) && ![...n.querySelectorAll('*')].some(c => picture(c) || !/^(inline|contents|ruby|none)/.test(flow(c, 'display'))));
    const says = (e, s) => {      // a piece of running text: what is it?
      const words = s.replace(/<[^>]*>/g, '').trim(); if (!words) return; const large = parseFloat(flow(e, 'fontSize')) / usual;
      const tag = words.length > 200 ? 'p' : large >= 1.6 ? 'h2' : large >= 1.2 ? 'h3' : bold(e) && words.length < 100 ? 'h4' : 'p'; out.push(`<${tag}>${s.trim()}</${tag}>`);
    };
    const walk = e => {
      if (out_of_it(e)) return;
      if (picture(e)) { pictures.push(e); out.push(`<p><img id="p${pictures.length}"/></p>`); return; }
      const [n, links] = share(e); if (e !== top && links > .6 * n && (n > 20 || e.querySelectorAll(':any-link').length > 1)) return;                  // a list of other pages
      if (is(e, 'whiteSpaceCollapse', 'preserve') && n) { out.push(`<pre>${plain(told_as(letters(e, e, 0, 1, 1e6).filter(([m]) => breaks(m) || free(m))))}</pre>`); return; }
      if (/^(inline-)?table$/.test(flow(e, 'display'))) {
        const rows = [...e.querySelectorAll('*')].filter(r => is(r, 'display', 'table-row')).map(r => [...r.children].filter(c => is(c, 'display', 'table-cell')).map(c => `<td>${[...c.childNodes].map(inline).join('').trim()}</td>`).join('')); out.push(`<table>${rows.map(r => `<tr>${r}</tr>`).join('')}</table>`); return;
      }
      const items = [...e.children].some(c => is(c, 'display', 'list-item')) && (/decimal|alpha|roman/.test(flow([...e.children].find(c => is(c, 'display', 'list-item')), 'listStyleType')) ? 'ol' : 'ul'), item = is(e, 'display', 'list-item') && e !== top;
      if (items) out.push(`<${items}>`); if (item) out.push('<li>');
      let run = ''; const end = () => { if (run.trim()) says(e, run); run = ''; };
      for (const c of (e.shadowRoot ?? e).childNodes) if (flat(c)) run += inline(c); else if (c.nodeType === 1) { end(); walk(c); }
      end(); if (item) out.push('</li>'); if (items) out.push(`</${items}>`);
    };
    walk(top);
    // the title: the largest line that the page's own title has in it, too
    const heads = [...own.keys()].filter(b => b.textContent.length < 250 && same_words(b.textContent).length > 5 && same_words(document.title).includes(same_words(b.textContent))).sort((a, b) => parseFloat(flow(b, 'fontSize')) - parseFloat(flow(a, 'fontSize')));
    const title = (heads[0]?.textContent ?? document.title).replace(/\s+/g, ' ').trim() || location.hostname, first = out.findIndex(o => /^<h/.test(o));
    if (first >= 0 && same_words(out[first].replace(/<[^>]*>|&\w+;/g, '')) === same_words(title)) out.splice(first, 1);
    return { title, language: top.closest('[lang]')?.lang || document.documentElement.lang || '', body: out.join('\n').replace(/<(ul|ol)>\n<\/\1>\n?/g, ''), pictures: pictures.length };
  };
  // Where picture N lies in the window, once it can be seen: [left, top, right, bottom], null: it is no more.
  const picture = async n => {
    const e = pictures[n - 1]; if (!e?.isConnected) return null;
    await Promise.race([Promise.resolve(e.decode?.()).catch(() => { }), new Promise(done => setTimeout(done, 3000))]); await frames(2);
    const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom];
  };

  // The field he writes in has the cursor no more.
  const leave = () => writes().e?.blur();

  return { of: document, jumps, locked, unheard, stirs, empty: () => ink.films?.empty(), go, since, press, hold, hold_to, hold_off, marked, words, field, other, lent: () => lent, keep, found, text, on_glass, reads, readable, article, picture, empties, takes: tree => { trees.set(lent, tree); }, leave };
})();
