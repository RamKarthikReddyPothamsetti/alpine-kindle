// near.js on a made-up page: how much of a long page is there for the first picture, when that can be taken, and what "back" does.      node test_page.js
// The page is only paragraphs, one below the other: each line of 60 letters is 20 units high, and what comes after [ink-cut] is not there. What WebKit itself does (painting, pages kept in memory) cannot be tried here.
const fs = require('fs'), vm = require('vm'), W = 1072, H = 1448, Z = 2, source = fs.readFileSync(__dirname + '/../near.js', 'utf8');
let checks = 0, failed = 0;
const check = (ok, what, got = '') => { checks++; if (!ok) failed++, console.log('FAILED:', what, got); };

const open = ({ without = '', type = 'navigate', style = null, state = 'loading' } = {}) => {
  const heard = [], hears = {}, frames = [], timers = [], observers = [], box = (top, height) => ({ left: 0, top, width: W / Z, height, right: W / Z, bottom: top + height });
  class Element {
    constructor(localName, parent) { Object.assign(this, { localName, parentElement: parent, childNodes: [], marks: new Set(), nodeType: 1 }); }
    get firstElementChild() { return this.childNodes.find(c => c.nodeType === 1) ?? null; }
    get nextElementSibling() { const all = this.parentElement.childNodes; return all[all.indexOf(this) + 1] ?? null; }
    get textContent() { return this.childNodes.map(c => c.data ?? c.textContent).join(''); }
    get ownerDocument() { return document; }
    get isConnected() { return this === root || this === body || body.childNodes.includes(this); }
    hasAttribute(n) { return this.marks.has(n); }
    setAttribute(n) { this.marks.add(n); }
    removeAttribute(n) { this.marks.delete(n); }
    getBoundingClientRect() {
      if (this.localName !== 'p') return box(-window.scrollY, root.scrollHeight);
      const all = there(), i = all.indexOf(this); return i < 0 ? box(0, 0) : box(all.slice(0, i).reduce((y, p) => y + high(p), 0) - window.scrollY, high(this));
    }
    get scrollHeight() { return there().reduce((y, p) => y + high(p), 0); }
  }
  const high = p => Math.ceil(p.textContent.length / 60) * 20, root = new Element('html', null), body = new Element('body', root); root.childNodes.push(body);
  const there = () => { const end = body.childNodes.findIndex(p => p.marks.has('ink-cut')); return end < 0 ? body.childNodes : body.childNodes.slice(0, end + 1); };
  for (let i = 0; i < 400; i++) { const p = new Element('p', body); p.childNodes.push({ nodeType: 3, data: 'words to read '.repeat(30), parentElement: p, get ownerDocument() { return document; }, get isConnected() { return p.isConnected; } }); body.childNodes.push(p); }
  const listens = (k, f) => (hears[k] ??= []).push(f);
  class Document { }
  const document = Object.assign(new Document, { documentElement: root, body, readyState: state, adoptedStyleSheets: [], elementFromPoint: () => null, addEventListener: listens,
    createRange: () => ({ selectNodeContents(n) { this.p = n.parentElement; }, getBoundingClientRect() { return this.p.getBoundingClientRect(); }, getClientRects() { return [this.p.getBoundingClientRect()]; } }),
    createElement: () => ({ content: { firstChild: { hasAttribute: () => false } } }),                 // (it comes without its programs)
    querySelectorAll: s => s.startsWith('link') ? (style ? [style] : []) : s === '[ink-cut]' ? [body, ...body.childNodes].filter(e => e.marks.has('ink-cut')) : [] });
  const window = { scrollY: 0, Document, document, WITHOUT: without, history: {}, location: { hash: '' }, innerWidth: W / Z, innerHeight: H / Z, NodeFilter: {}, addEventListener: listens, matchMedia: () => ({ matches: true }),
    CSSStyleSheet: class { replaceSync() { } insertRule() { } }, ResizeObserver: class { observe() { } },
    MutationObserver: class { constructor(f) { this.f = f; observers.push(this); } observe() { } disconnect() { this.f = () => { }; } },
    performance: { getEntriesByType: () => [{ type }] }, webkit: { messageHandlers: { stirs: { postMessage: m => heard.push(m) } } },
    requestAnimationFrame: f => frames.push(f), setTimeout: (f, ms) => timers.push({ f, ms }), clearTimeout: n => { if (n) timers[n - 1].f = () => { }; },
    getComputedStyle: () => ({ display: 'block', position: 'static', backgroundImage: 'none', backgroundColor: 'transparent', borderTopWidth: '0', borderLeftWidth: '0', color: 'rgb(0, 0, 0)' }) };
  let met = false;                                             // as chrome.js: the first time it stays where it is
  const go = async to => {
    if (met && to !== null) window.scrollY = Math.max(0, Math.min(to, root.scrollHeight - H / Z));
    met = true; return { place: window.scrollY, way: root.scrollHeight - H / Z, lane: 1, box: null, others: [] };
  };
  window.ink = { go }; window.window = window; vm.runInNewContext(source, window);
  const draws = () => { for (const f of frames.splice(0)) f(); };
  const look = async place => {
    const p = window.near.look(place, 1, Z, W, H); let done = false; p.finally(() => { done = true; });
    while (!done) { draws(); await null; }
    return (await p).split(' ').map(Number);
  };
  return { body, stirs: () => observers.at(-1).f([{ type: 'childList' }]), heard, draws, look, waits: () => timers.forEach(t => { if (t.ms === 150) t.f(); }), parsed: () => observers[0].f([]), tells: (k, e = {}) => (hears[k] ?? []).forEach(f => f(e)), rows: () => root.scrollHeight * Z };
};

(async () => {
  const now = open(), was = open({ without: 'short early place' }); let got;
  for (const p of [now, was]) p.parsed();
  now.draws(); check(!now.heard.length, 'the first picture: not before WebKit has drawn'); now.draws(); was.draws(); was.draws();
  check(now.heard.includes('here'), 'then the page says that it can be taken'); check(!was.heard.includes('here'), 'without `early` it does not');
  const a = (await now.look(-1))[1], b = (await was.look(-1))[1]; check(a >= 1.4 * H && a < .7 * b, 'for that there is more than one window of the page, and much less than there was', [a, b]);
  now.waits(); check(now.heard.includes(''), 'it wants to be looked at again'); got = (await now.look(0))[1]; check(got >= 3.4 * H, 'and what he may need soon comes', got);

  const style = { sheet: null, media: '' }, late = open({ style }); late.parsed(); late.draws(); late.draws(); check(!late.heard.includes('here'), 'no picture before the page has its style');
  style.sheet = {}; late.tells('load'); late.draws(); late.draws(); check(late.heard.includes('here'), 'and one when it has come');

  const far = 6 * H, again = { type: 'back_forward', state: 'complete' }, back = open(again), all = open({ ...again, without: 'place' });
  got = await back.look(far); check(got[0] === far, 'back: the first look stands where he was', got[0]); check(back.rows() >= far + H && back.rows() < all.rows() / 2, 'back: the rest of the page waits', [back.rows(), all.rows()]);
  now.heard.length = 0; now.tells('pageshow', { persisted: true }); now.draws(); now.draws(); check(now.heard.includes('here'), 'a page that comes back from memory says so, too');

  // A list that throws away what he has passed (most endless ones do): what has left the page must not stay in memory for as long as the page is open.
  require('v8').setFlagsFromString('--expose_gc'); const endless = open({ ...again, without: 'place' });
  await endless.look(0); const gone = (() => endless.body.childNodes.splice(0, 8).map(p => new WeakRef(p)))(); endless.stirs();
  await endless.look(20 * H); await endless.look(20 * H); await new Promise(r => setTimeout(r)); vm.runInNewContext('gc')();
  check(gone.every(p => !p.deref()), 'things that have left the page are forgotten', gone.filter(p => p.deref()).length);
  console.log(checks, 'checks,', failed, 'failed'); process.exit(failed ? 1 : 0);
})();
