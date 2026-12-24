// Checks for companion/page.js findings with node and a small fake DOM. Run: node companion/tests/test_page_js.js [NAME ...]
'use strict';
const assert = require('assert'), fs = require('fs'), vm = require('vm'), path = require('path');
const { makeEnvironment, inkCanvas, Element, Text } = require('./fakedom.js');
const SOURCE = ['tube.js', 'page.js'].map(f => fs.readFileSync(path.join(__dirname, '..', f), 'utf8')).join('\n');   // together, as browser.py loads them
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

function load(opts = {}) {
  const env = makeEnvironment(opts);
  vm.runInNewContext(SOURCE, env);
  return env;
}
function para(doc, i, extra) {
  const p = new Element('p', doc);
  p.append('Paragraph number ' + i + ' has plenty of words so that it counts as running text in the article finder and is longer than forty characters.');
  if (extra) p.append(extra);
  return p;
}
function article(env, n = 6) {
  const doc = env.document, div = new Element('div', doc, { class: 'page' });
  for (let i = 0; i < n; i++) div.append(para(doc, i));
  doc.body.append(div);
  return div;
}

test('p01_build_bad_hash_anchor', () => {
  const env = makeEnvironment(), doc = env.document;
  const div = new Element('div', doc, { class: 'page' });
  const a = new Element('a', doc, { href: '#%', text: 'bad' });
  div.append(para(doc, 0, a)); for (let i = 1; i < 6; i++) div.append(para(doc, i)); doc.body.append(div);
  vm.runInNewContext(SOURCE, env);
  let got;
  assert.doesNotThrow(() => { got = env.alpine.article(); });
  assert(got && !got.html.includes('href="#%'), got && got.html.slice(0, 300));
});

test('p02_tidy_non_string_ld_json', () => {
  const env = makeEnvironment(), doc = env.document;
  const div = article(env);
  const s = new Element('script', doc, { type: 'application/ld+json' });
  s.append(JSON.stringify({ datePublished: { '@value': '2024-01-01' }, author: { name: 42 } }));
  doc.head.append(s);
  vm.runInNewContext(SOURCE, env);
  let got;
  assert.doesNotThrow(() => { got = env.alpine.article(); });
  assert(got && typeof got.date === 'string' && got.date.length <= 10, got);
});

test('p03_sheet_bad_hash_click_no_uri_error', () => {
  const env = makeEnvironment(), doc = env.document;
  const div = new Element('div', doc, { class: 'page' });
  const a = new Element('a', doc, { href: '#%', text: 'bad' });
  div.append(para(doc, 0, a)); for (let i = 1; i < 6; i++) div.append(para(doc, i)); doc.body.append(div);
  vm.runInNewContext(SOURCE, env);
  assert.strictEqual(env.alpine.reader(true), true);
  const host = doc.documentElement.children.find(e => e.tagName === 'DIV' && e.shadowRoot);
  const link = host.shadowRoot.querySelectorAll('*').find(e => e.tagName === 'A');
  link.setAttribute('href', '#%');
  assert.doesNotThrow(() => link.dispatch('click', { bubbles: true }));
});

test('p04_caret_shadow_root_no_crash', () => {
  const env = makeEnvironment(), doc = env.document;
  const host = new Element('div', doc); doc.body.append(host);
  const shadow = host.attachShadow({ mode: 'open' });
  const inner = new Element('div', doc); inner.isContentEditable = true; inner.ownerDocument = doc;
  inner.rect = { left: 10, top: 20, width: 100, height: 30 }; inner.offsetWidth = 100; inner.offsetHeight = 30;
  inner.clientWidth = 100; inner.computed = { fontSize: '16px', lineHeight: '20px' };
  shadow.appendChild(inner); shadow.activeElement = inner; doc.activeElement = host;
  env.selection = { rangeCount: 1, isCollapsed: true, getRangeAt: () => ({ startContainer: shadow, startOffset: 0, getClientRects: () => [] }) };
  vm.runInNewContext(SOURCE, env);
  let got;
  assert.doesNotThrow(() => { got = env.alpine.look(2, []); });
  assert.strictEqual(got.caret, null);
});

test('p07_away_quiet_resets_on_scroll_error', () => {
  const now = { v: 0 };
  const env = makeEnvironment({ performance: { now: () => now.v, timeOrigin: 1000 }, scrollTo: () => { throw new Error('no scroll'); } });
  vm.runInNewContext(SOURCE, env);
  assert.throws(() => env.alpine.away(100, 2, false));
  now.v = 200;
  const ev = { target: env.document, stopped: false, stopImmediatePropagation() { ev.stopped = true; ev._stopped = true; } };
  env.dispatchWindow('scroll', ev);
  assert.strictEqual(ev.stopped, false, 'scroll handlers suppressed long after a failed away()');
});

test('p08_photo_stale_after_views_reset', async () => {
  let resolveDecode;
  const pending = new Promise(r => { resolveDecode = r; });
  const env = makeEnvironment({ Image: class { constructor() { this.src = ''; } decode() { return pending; } } });
  const doc = env.document, origCreate = doc.createElement.bind(doc);
  doc.createElement = tag => {
    const e = origCreate(tag);
    if (tag === 'canvas') {
      const data = new Uint8ClampedArray(1600 * 4);
      for (let px = 0; px < 1600; px++) { const v = (px % 2) ? 255 : 0; data[px * 4] = data[px * 4 + 1] = data[px * 4 + 2] = v; data[px * 4 + 3] = 255; }
      e.getContext = () => ({ drawImage() {}, getImageData: () => ({ data }) });
    }
    return e;
  };
  const div = article(env), canvas = new Element('canvas', doc, { rect: { left: 0, top: 300, width: 200, height: 100 } });
  div.append(canvas);
  vm.runInNewContext(SOURCE, env);
  assert.strictEqual(env.alpine.views().length, 1);
  const p = env.alpine.photo(0, 'data:image/png;base64,AA==');
  env.alpine.views();
  resolveDecode();
  assert.strictEqual(await p, false, 'photo wrote into the new views map');
});

test('p09_reopen_fingerprint_mismatch', () => {
  const env = makeEnvironment(), doc = env.document;
  const div = article(env);
  vm.runInNewContext(SOURCE, env);
  const layout = host => {
    const main = host.shadowRoot.querySelector('main');
    main.offsetHeight = 1000; main.rect = { left: 0, top: 0, width: 500, height: 1000 };
    main.children.forEach((e, i) => { e.offsetHeight = 100; e.rect = { left: 0, top: i * 100, width: 500, height: 100 }; });
  };
  const hostOf = () => doc.documentElement.children.find(e => e.tagName === 'DIV' && e.shadowRoot);
  doc.title = 'First Title';
  assert.strictEqual(env.alpine.reader(true), true); layout(hostOf());
  const place = env.alpine.exits(null);
  assert(place && place.length >= 3, 'exits has no fingerprint: ' + JSON.stringify(place));
  env.alpine.reader(false);
  doc.title = 'Second Title';
  assert.strictEqual(env.alpine.reader(true), true); layout(hostOf());
  const moved = env.alpine.reopen(...place);
  assert.strictEqual(moved, null, 'reopen trusted stale block index: ' + String(moved));
});

test('p11_button_ignores_inherited_body_cursor', () => {
  const env = makeEnvironment(), doc = env.document;
  const div = new Element('div', doc), p = new Element('p', doc, { text: 'Words' });
  div.append(p); doc.body.append(div);
  // CSS cursor inherits: body { cursor: pointer } gives every element pointer.
  doc.body.computed.cursor = 'pointer'; div.computed.cursor = 'pointer'; p.computed.cursor = 'pointer';
  doc.elementFromPoint = () => p;
  vm.runInNewContext(SOURCE, env);
  assert.strictEqual(env.alpine.button(10, 10), false, 'inherited body cursor counted as a button');
  assert.strictEqual(env.alpine.press(10, 10), null, 'press found a button under inherited pointer');
  const env2 = makeEnvironment(), doc2 = env2.document;
  const span = new Element('span', doc2, { text: 'Menu' });
  span.computed.cursor = 'pointer'; doc2.body.append(span);
  doc2.elementFromPoint = () => span;
  vm.runInNewContext(SOURCE, env2);
  assert.strictEqual(env2.alpine.button(10, 10), true, 'a real hand-cursor target was lost');
});

test('p12_article_find_throttled', () => {
  const perf = { v: 1000, timeOrigin: 1 };
  const env = makeEnvironment({ performance: { now: () => perf.v, timeOrigin: 1 } });
  const doc = env.document, div = article(env);
  const orig = Element.prototype.querySelectorAll;
  let finds = 0;
  Element.prototype.querySelectorAll = function (sel) {
    if (sel === 'h1, h2, h3') finds++;
    return orig.call(this, sel);
  };
  try {
    vm.runInNewContext(SOURCE, env);
    env.alpine.look(2, []);
    assert.strictEqual(finds, 1, 'first look should find the article');
    for (let i = 0; i < 30; i++) div.append(new Element('span', doc));
    perf.v = 1200; env.alpine.look(2, []);
    assert.strictEqual(finds, 1, 'article DOM walk ran again within a second: ' + finds);
    perf.v = 2500; env.alpine.look(2, []);
    assert.strictEqual(finds, 2, 'article DOM walk did not catch up after a second: ' + finds);
  } finally { Element.prototype.querySelectorAll = orig; }
});

test('p13_strips_cached_same_scroll', () => {
  const env = makeEnvironment(), doc = env.document; article(env);
  const orig = doc.querySelectorAll.bind(doc); let scans = 0;
  doc.querySelectorAll = sel => { if (String(sel).includes('progress')) scans++; return orig(sel); };
  vm.runInNewContext(SOURCE, env);
  env.alpine.look(2, []); env.alpine.look(2, []);
  assert.strictEqual(scans, 1, 'strips() rescanned attributes on every look: ' + scans);
});

test('p14_bars_computed_once_per_look', () => {
  const env = makeEnvironment({ visualViewport: { pageLeft: 0, pageTop: 0, scale: 1, offsetLeft: 0, offsetTop: 0, width: 535, height: 672 } });
  const doc = env.document, add = i => { const v = new Element('video', doc, { rect: { left: i * 120, top: 100, width: 100, height: 100 } }); v.controls = true; doc.body.append(v); };
  add(0);
  let points = 0; doc.elementsFromPoint = () => { points++; return []; };
  vm.runInNewContext(SOURCE, env);
  points = 0; env.alpine.look(2, []);
  const one = points; for (let i = 1; i < 4; i++) add(i);
  points = 0; env.alpine.look(2, []);
  assert(points < one + 40, 'bars() rescanned per video in one look: ' + one + ', then ' + points);   // it asks at 42 points
});

test('p18_refused_capped', () => {
  const env = makeEnvironment(); vm.runInNewContext(SOURCE, env);
  for (let i = 0; i < 100; i++) env.navigation.dispatch('mailto:a@b');
  const refused = env.alpine.look(2, []).refused;
  assert(refused.length <= 20, 'refused list is unbounded: ' + refused.length);
});

test('p19_caret_ruler_removed_when_no_field', () => {
  const env = makeEnvironment(), doc = env.document;
  const input = new Element('input', doc, { type: 'text', rect: { left: 0, top: 0, width: 100, height: 30 } });
  input.type = 'text'; input.offsetWidth = 100; input.offsetHeight = 30; input.computed = { fontSize: '16px', lineHeight: '20px' };
  input.value = 'abc'; input.selectionStart = input.selectionEnd = 3; doc.body.append(input); doc.activeElement = input;
  vm.runInNewContext(SOURCE, env);
  env.alpine.look(2, []);
  const ruler = doc.documentElement.children.find(e => e.tagName === 'DIV' && String(e.style.cssText).includes('all: initial'));
  assert(ruler, 'ruler was not created for the input');
  doc.activeElement = doc.body;
  env.alpine.look(2, []);
  assert(!doc.documentElement.children.includes(ruler), 'caret ruler stayed in the page DOM');
});

test('p20_loose_restores_viewport_meta', () => {
  const env = makeEnvironment(), doc = env.document;
  const meta = new Element('meta', doc, { name: 'viewport', content: 'width=device-width, user-scalable=no' });
  doc.head.append(meta);
  vm.runInNewContext(SOURCE, env);
  const orig = meta.content;
  env.alpine.loose(); assert.notStrictEqual(meta.content, orig);
  env.alpine.reader(false);
  assert.strictEqual(meta.content, orig, 'viewport meta was left rewritten');
  env.alpine.loose(); env.dispatchWindow('pagehide');
  assert.strictEqual(meta.content, orig, 'viewport meta was not restored on pagehide');
});

test('p21_hidden_photo_not_duplicated', async () => {
  let resolveDecode;
  const pending = new Promise(r => { resolveDecode = r; });
  const env = makeEnvironment({ Image: class { constructor() { this.src = ''; } decode() { return pending; } } });
  const doc = env.document, origCreate = doc.createElement.bind(doc);
  doc.createElement = tag => {
    const e = origCreate(tag);
    if (tag === 'canvas') {
      const data = new Uint8ClampedArray(1600 * 4);
      for (let px = 0; px < 1600; px++) { const v = (px % 2) ? 255 : 0; data[px * 4] = data[px * 4 + 1] = data[px * 4 + 2] = v; data[px * 4 + 3] = 255; }
      e.getContext = () => ({ drawImage() {}, getImageData: () => ({ data }) });
    }
    return e;
  };
  const div = article(env), fig = new Element('figure', doc, { 'aria-hidden': 'true' });
  const canvas = new Element('canvas', doc, { rect: { left: 0, top: 300, width: 200, height: 100 } });
  fig.append(canvas); div.append(fig);
  vm.runInNewContext(SOURCE, env);
  assert.strictEqual(env.alpine.views().length, 1);
  const p = env.alpine.photo(0, 'data:image/png;base64,AA=='); resolveDecode();
  assert.strictEqual(await p, true);
  const html = env.alpine.article().html;
  assert.strictEqual((html.match(/<img /g) || []).length, 1, html);
});

// A page with one film, from [tag, class, address or null, ...what is in it]; 'film' is the film, 'time' the time a link may hold. Gives the address the Video app is sent to, if the film's own does not play.
function belongs(page, href = 'https://a.test/') {
  const u = new URL(href), env = makeEnvironment({ location: { href, protocol: u.protocol, host: u.host, hostname: u.hostname, pathname: u.pathname, search: '', hash: '' } }), doc = env.document;
  let film; doc.baseURI = href;
  const build = p => {
    if (p === 'film') { film = new Element('video', doc, { src: 'https://cdn.test/f.mp4', rect: { left: 0, top: 0, width: 300, height: 200 } }); return film; }
    if (typeof p === 'string') return new Element(p, doc);
    const [tag, name, to, ...inside] = p, e = new Element(tag, doc, { ...(name && { class: name }), ...(to && { href: to }) });
    e.append(...inside.map(build)); return e;
  };
  doc.body.append(...page.map(build));
  doc.elementFromPoint = () => film; doc.elementsFromPoint = () => [film];
  vm.runInNewContext(SOURCE, env);
  return env.alpine.movie(10, 10).from[1];
}
const timed = (who, n, ...more) => ['div', 'cell', null, ['article', 'x', null, ['a', '', `/${who}`], ['div', 'top', null, ['a', '', `/${who}/status/${n}`, 'time'], ['a', '', `/${who}/status/${n}/numbers`]], ...more]];

test('p22_a_film_belongs_to_its_post', () => {
  const quote = ['div', 'quote', null, 'time', 'film'];
  assert.strictEqual(belongs([['div', 'feed', null, timed('bo', 2), timed('al', 1, ['div', 'body', null, 'film']), timed('cy', 3)]]), 'https://a.test/al/status/1', 'under its time');
  assert.strictEqual(belongs([['div', 'feed', null, timed('bo', 2), timed('al', 1, quote)]]), 'https://a.test/al/status/1', 'a film in what it quotes');
  assert.strictEqual(belongs([['ul', '', null, ['li', '', null, ['h3', '', null, ['a', '', '/one']], 'film'], ['li', '', null, ['h3', '', null, ['a', '', '/two']]]]]), 'https://a.test/one', 'under its heading');
  assert.strictEqual(belongs([['main', '', null, ['p-post', '', null, ['a', '', '/u/al'], ['a', '', '/u/al/p/1'], 'film'], ['hr', ''], ['p-post', '', null, ['a', '', '/u/bo'], ['a', '', '/u/bo/p/2']]]]), 'https://a.test/u/al/p/1', 'the longest address');
  const news = 'https://a.test/news/today';
  assert.strictEqual(belongs([['div', 'text', null, 'film', ['p', '', null, ['a', '', '/news/b']], ['p', '', null, ['a', '', '/news/c']]], ['div', 'more', null, ['a', '', '/news/d']]], news), news, 'one film in one article is the page');
});

test('p23_a_film_in_a_list_in_a_list', () => {
  const said = (n, ...more) => ['li', '', null, ['a', '', `/al/status/1/answer/${n}`, 'time'], ...more], answers = (...film) => ['ul', '', null, said(7), said(8, ...film)];
  assert.strictEqual(belongs([['div', 'feed', null, timed('al', 1, answers(), 'film'), timed('bo', 2, answers())]]), 'https://a.test/al/status/1', 'beside the answers');
  assert.strictEqual(belongs([['div', 'feed', null, timed('al', 1, answers('film')), timed('bo', 2, answers())]]), 'https://a.test/al/status/1/answer/8', 'in one of the answers');
});

test('p24_rows_sent_ahead_have_no_floating_button', () => {
  const env = makeEnvironment(), doc = env.document;
  const round = new Element('button', doc, { text: '+', rect: { left: 460, top: 560, width: 56, height: 56 } }); Object.assign(round.computed, { position: 'fixed', transform: 'none' }); doc.body.append(round);
  doc.elementsFromPoint = (x, y) => x > 460 && y > 560 && y < 616 ? [round] : [];
  doc.documentElement.scrollHeight = 5000;
  vm.runInNewContext(SOURCE, env);
  env.alpine.look(2, [], true, false, true);
  env.alpine.laneAway(900, 2, false); assert.strictEqual(round.style.getPropertyValue('opacity'), '0', 'it is in the rows, and once more on the screen');
  env.alpine.laneBack(0); assert.strictEqual(round.style.getPropertyValue('opacity'), '', 'it did not come back');
});

// A thing that stands still in the window, on a page that scrolls.
function stuck(env, tag, rect, computed, style = {}) {
  const doc = env.document, e = new Element(tag, doc, { text: 'Menu', rect, computed: { position: 'fixed', transform: 'none', ...computed } });
  for (const [k, v] of Object.entries(style)) e.style.setProperty(k, v);
  doc.body.append(e); doc.documentElement.scrollHeight = 5000;
  doc.elementsFromPoint = (x, y) => x >= rect.left && x < rect.left + rect.width && y >= rect.top && y < rect.top + rect.height ? [e] : [];
  return e;
}

test('p25_a_page_without_a_body_can_be_looked_at', () => {   // a tall drawing (.svg) or a feed (.xml) that is opened by itself
  const env = makeEnvironment(), doc = env.document; doc.body = null; doc.documentElement.scrollHeight = 5000;
  vm.runInNewContext(SOURCE, env);
  assert.strictEqual(env.alpine.look(2, [], true, false, true).scrolls, true);
});

test('p26_read_ahead_leaves_the_pages_own_opacity', () => {   // jQuery's fadeIn and many others leave `opacity: 1` on what their style sheet hides
  const env = makeEnvironment(), e = stuck(env, 'button', { left: 460, top: 560, width: 56, height: 56 }, {}, { opacity: '1', transition: 'opacity 1s' });
  vm.runInNewContext(SOURCE, env);
  env.alpine.look(2, [], true, false, true); env.alpine.laneAway(900, 2, false); assert.strictEqual(e.style.getPropertyValue('opacity'), '0');
  env.alpine.laneBack(0); env.alpine.laneBack(0);   // browser.py asks up to three times
  assert.deepStrictEqual(['opacity', 'transition'].map(k => [e.style.getPropertyValue(k), e.style.getPropertyPriority(k)]), [['1', ''], ['opacity 1s', '']]);
});

test('p27_a_bar_in_any_notation_of_colours_keeps_its_words', () => {   // white words on a dark bar one sees through: on white paper they would be gone
  const known = { 'oklab(0.2 0 0 / 0.8)': [22, 22, 22, 204], 'oklch(1 0 0)': [255, 255, 255, 255], '#fff': [255, 255, 255, 255] };
  const paper = (backgroundColor, color) => { const env = makeEnvironment({ ctx: inkCanvas(known) }), e = stuck(env, 'header', { left: 0, top: 0, width: 535, height: 50 }, { backgroundColor, color });
    vm.runInNewContext(SOURCE, env); env.alpine.look(2, [], true, false, true); return e.style.getPropertyValue('background-color'); };
  assert.strictEqual(paper('rgba(22, 22, 22, 0.8)', 'rgb(255, 255, 255)'), 'rgb(22,22,22)');
  assert.strictEqual(paper('oklab(0.2 0 0 / 0.8)', 'oklch(1 0 0)'), 'rgb(22,22,22)');
});

test('p28_a_background_is_asked_for_once_in_a_look', () => {   // 80 points, and what holds the whole page lies under all of them
  const env = makeEnvironment(), doc = env.document, whole = { left: 0, top: 0, width: 535, height: 672 };
  const photo = new Element('div', doc, { rect: whole, computed: { backgroundImage: 'url("a.jpg")' } }), plain = new Element('div', doc, { rect: whole }); doc.body.append(photo, plain);
  doc.elementsFromPoint = () => [plain, photo]; doc.elementFromPoint = () => photo;
  let asked = 0; const style = env.getComputedStyle; env.getComputedStyle = e => { if (e === plain) asked++; return style(e); };
  vm.runInNewContext(SOURCE, env); const got = env.alpine.look(2, []);
  assert.strictEqual(got.pictures.length, 1); assert(asked < 10, 'asked ' + asked + ' times');
});

(async () => {
  const names = process.argv.slice(2); let failed = 0;
  for (const [name, fn] of tests) {
    if (names.length && !names.includes(name)) continue;
    try { await fn(); console.log('ok   ' + name); }
    catch (e) { failed++; console.log('FAIL ' + name + ': ' + String(e && e.message || e).replace(/\n/g, ' | ')); }
  }
  console.log('failed: ' + failed);
  process.exit(failed ? 1 : 0);
})();
