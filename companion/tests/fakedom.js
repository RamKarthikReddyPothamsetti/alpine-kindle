// Small fake DOM for checking companion/page.js and live.js with node (no Chrome).
'use strict';

function camel(s) { return s.replace(/-([a-z])/g, (_, c) => c.toUpperCase()); }

class Style {
  constructor(owner) { this.owner = owner; this._props = {}; this._important = {}; this.cssText = ''; }
  setProperty(k, v, p) { this._props[k] = String(v); this._important[k] = p || ''; if (k.startsWith('--')) this[k] = String(v); }
  getPropertyValue(k) { return this._props[k] || ''; }
  getPropertyPriority(k) { return this._props[k] ? this._important[k] || '' : ''; }
  removeProperty(k) { delete this._props[k]; }
  set cssText(v) { this._css = v; }
  get cssText() { return this._css || ''; }
}
function styleProxy(st) {
  return new Proxy(st, {
    get(t, p) {
      if (p in t) return t[p];
      if (typeof p === 'string') return t._props[p] ?? '';
      return undefined;
    },
    set(t, p, v) {
      if (p === 'cssText') { t._css = v; return true; }
      if (typeof p === 'string') { t._props[p] = String(v); }
      return true;
    }
  });
}

let nextId = 1;
class Node {
  constructor(nodeType) { this.nodeType = nodeType; this.parentNode = null; this.childNodes = []; this._listeners = {}; }
  get isConnected() { let n = this; while (n) { if (n === n.ownerDocument?.documentElement || n === n.ownerDocument) return true; n = n.parentNode; } return false; }
  get children() { return this.childNodes.filter(n => n.nodeType === 1); }
  get firstChild() { return this.childNodes[0] || null; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  get previousElementSibling() { if (!this.parentNode) return null; const s = this.parentNode.children; return s[s.indexOf(this) - 1] || null; }
  get nextElementSibling() { if (!this.parentNode) return null; const s = this.parentNode.children; return s[s.indexOf(this) + 1] || null; }
  append(...nodes) { for (const n of nodes) this.appendChild(typeof n === 'string' ? new Text(n, this.ownerDocument) : n); }
  appendChild(n) {
    if (n.nodeType === 11) { for (const c of [...n.childNodes]) this.appendChild(c); return n; }
    if (n.parentNode) n.parentNode.removeChild(n);
    n.parentNode = this; n.ownerDocument = this.ownerDocument || this; this.childNodes.push(n); return n;
  }
  removeChild(n) { const i = this.childNodes.indexOf(n); if (i >= 0) this.childNodes.splice(i, 1); n.parentNode = null; return n; }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  replaceChildren(...nodes) { for (const c of this.childNodes) c.parentNode = null; this.childNodes = []; this.append(...nodes); }
  addEventListener(k, f, cap) { (this._listeners[k] ||= []).push(f); }
  removeEventListener(k, f) { const a = this._listeners[k] || []; const i = a.indexOf(f); if (i >= 0) a.splice(i, 1); }
  dispatch(type, ev = {}) {
    ev.type = type; ev.target = ev.target || this; ev.currentTarget = this;
    ev.preventDefault ||= () => { ev.defaultPrevented = true; };
    ev.stopImmediatePropagation ||= () => { ev._stopped = true; };
    for (const f of [...(this._listeners[type] || [])]) { f.call(this, ev); if (ev._stopped) break; }
    if (ev.bubbles !== false && this.parentNode?.dispatch) this.parentNode.dispatch(type, ev);
    return !ev.defaultPrevented;
  }
}
class Text extends Node {
  constructor(data, doc) { super(3); this.data = String(data); this.nodeName = '#text'; this.ownerDocument = doc; }
  get textContent() { return this.data; }
  set textContent(v) { this.data = String(v); }
  get nodeValue() { return this.data; }
  get innerText() { return this.data; }
}
class ShadowRoot extends Node {
  constructor(host, mode) { super(11); this.host = host; this.mode = mode; this.activeElement = null; this.adoptedStyleSheets = []; this.ownerDocument = host.ownerDocument; this.parentNode = null; }
  querySelector(s) { return queryFirst(this, s); }
  querySelectorAll(s) { return queryAll(this, s); }
  getElementById(id) { return this.querySelectorAll('*').find(e => e.id === id) || null; }
}
function splitSel(sel) {
  const out = []; let cur = '', depth = 0, quote = '';
  for (const ch of sel) {
    if (quote) { cur += ch; if (ch === quote) quote = ''; continue; }
    if (ch === '"' || ch === "'") { quote = ch; cur += ch; continue; }
    if (ch === '(' || ch === '[') depth++;
    else if (ch === ')' || ch === ']') depth--;
    if (ch === ',' && depth === 0) { out.push(cur.trim()); cur = ''; } else cur += ch;
  }
  if (cur.trim()) out.push(cur.trim());
  return out;
}
function matchSimple(el, sel) {
  sel = sel.trim().replace(/\s+[is](?=\])/g, '');
  if (!sel || sel === '*') return true;
  if (sel === '#') throw new SyntaxError('SyntaxError: "#" is not a valid selector');
  if (sel.includes(':not(')) {
    const m = sel.match(/^(.*):not\((.*)\)$/);
    if (m) return matchSimple(el, m[1].trim()) && !matchSimple(el, m[2].trim());
  }
  let rest = sel;
  // tag
  const tm = rest.match(/^([a-zA-Z][\w-]*|\*)/);
  if (tm) { if (tm[1] !== '*' && el.tagName !== tm[1].toUpperCase()) return false; rest = rest.slice(tm[0].length); }
  while (rest.length) {
    let m;
    if ((m = rest.match(/^#([\w-]*)/))) { if ((el.id || '') !== m[1]) return false; rest = rest.slice(m[0].length); }
    else if ((m = rest.match(/^\.([\w-]+)/))) { const classes = (typeof el.className === 'string' ? el.className : '').split(/\s+/); if (!classes.includes(m[1])) return false; rest = rest.slice(m[0].length); }
    else if ((m = rest.match(/^\[([\w-]+)(?:([*^$~|]?=)(?:"([^"]*)"|'([^']*)'|([^\]]*)))?(?:\s+[is])?\]/))) {
      const name = m[1].toLowerCase(); const op = m[2]; const val = m[3] ?? m[4] ?? m[5];
      if (!el.hasAttribute(name)) return false;
      if (op) {
        const got = String(el.getAttribute(name));
        if (op === '=' && got !== val) return false;
        if (op === '*=' && !got.includes(val)) return false;
        if (op === '^=' && !got.startsWith(val)) return false;
        if (op === '$=' && !got.endsWith(val)) return false;
        if (op === '~=' && !got.split(/\s+/).includes(val)) return false;
      }
      rest = rest.slice(m[0].length);
    } else if ((m = rest.match(/^:[\w-]+(?:\([^)]*\))?/))) rest = rest.slice(m[0].length);
    else return false;
  }
  return true;
}
function splitDesc(part) {
  const out = []; let cur = '', depth = 0, quote = '';
  for (const ch of part) {
    if (quote) { cur += ch; if (ch === quote) quote = ''; continue; }
    if (ch === '"' || ch === "'") { quote = ch; cur += ch; continue; }
    if (ch === '(' || ch === '[') depth++;
    else if (ch === ')' || ch === ']') depth--;
    if (/\s/.test(ch) && depth === 0) { if (cur) out.push(cur); cur = ''; } else cur += ch;
  }
  if (cur) out.push(cur);
  return out;
}
function matchSel(el, sel) {
  for (const part of splitSel(sel)) {
    const tokens = splitDesc(part);
    if (tokens.length === 1) { if (matchSimple(el, tokens[0])) return true; }
    else { // descendant: last token on el, earlier on ancestors
      let ok = matchSimple(el, tokens[tokens.length - 1]);
      if (ok) {
        let a = el.parentNode, idx = tokens.length - 2;
        while (a && idx >= 0) { if (a.nodeType === 1 && matchSimple(a, tokens[idx])) idx--; a = a.parentNode; }
        ok = idx < 0;
      }
      if (ok) return true;
    }
  }
  return false;
}
function descendants(root, out = []) {
  for (const n of root.childNodes) if (n.nodeType === 1) { out.push(n); descendants(n, out); }
  return out;
}
function queryAll(root, sel) {
  if (sel === '#') throw new SyntaxError('SyntaxError: "#" is not a valid selector');
  return descendants(root).filter(e => matchSel(e, sel));
}
function queryFirst(root, sel) { return queryAll(root, sel)[0] || null; }

function parseUnits(v) { return parseFloat(v) || 0; }
function defaultComputed(el) {
  return {
    display: /^(SPAN|A|B|I|EM|STRONG|CODE|SMALL|SUB|SUP|LABEL)$/.test(el.tagName) ? 'inline' : 'block',
    position: 'static', cursor: 'auto', backgroundColor: 'rgba(0, 0, 0, 0)', backgroundImage: 'none',
    color: 'rgb(0, 0, 0)', fontSize: '16px', fontWeight: '400', fontStyle: 'normal', fontFamily: 'serif',
    fontStretch: 'normal', fontVariant: 'normal', letterSpacing: 'normal', wordSpacing: 'normal',
    textTransform: 'none', textIndent: '0px', lineHeight: 'normal', tabSize: '4', textAlign: 'start',
    wordBreak: 'normal', overflowWrap: 'normal', whiteSpace: 'normal', direction: 'ltr', writingMode: 'horizontal-tb',
    paddingTop: '0px', paddingRight: '0px', paddingBottom: '0px', paddingLeft: '0px',
    borderTopWidth: '0px', borderRightWidth: '0px', borderBottomWidth: '0px', borderLeftWidth: '0px',
    borderTopStyle: 'none', borderRightStyle: 'none', borderBottomStyle: 'none', borderLeftStyle: 'none',
    marginTop: '0px', marginRight: '0px', marginBottom: '0px', marginLeft: '0px',
    overflowX: 'visible', overflowY: 'visible', overflow: 'visible', top: 'auto', right: 'auto', bottom: 'auto', left: 'auto',
    width: 'auto', height: 'auto', userSelect: 'auto', objectFit: 'fill', zoom: '1', visibility: 'visible', opacity: '1',
    boxSizing: 'content-box', verticalAlign: 'baseline'
  };
}
function makeRect(r) {
  r = r || {};
  const left = r.left ?? r.x ?? 0, top = r.top ?? r.y ?? 0, width = r.width ?? 0, height = r.height ?? 0;
  return { left, top, width, height, x: left, y: top, right: left + width, bottom: top + height };
}
class Element extends Node {
  constructor(tag, doc, attrs = {}) {
    super(1);
    this.ownerDocument = doc; this.tagName = tag.toUpperCase(); this.nodeName = this.tagName;
    this._attrs = new Map(); this.style = styleProxy(new Style(this)); this.computed = {}; this.rect = null; this._rects = null;
    this.scrollTop = 0; this.scrollLeft = 0; this.scrollHeight = 0; this.scrollWidth = 0; this.clientHeight = 0; this.clientWidth = 0;
    this.offsetWidth = 0; this.offsetHeight = 0; this.offsetLeft = 0; this.offsetTop = 0; this.clientLeft = 0; this.clientTop = 0;
    this.dataset = new Proxy({}, { get: (_, k) => this.getAttribute('data-' + String(k).replace(/[A-Z]/g, m => '-' + m.toLowerCase())), set: (_, k, v) => { this.setAttribute('data-' + String(k).replace(/[A-Z]/g, m => '-' + m.toLowerCase()), v); return true; } });
    this.classList = { add: (...c) => { const s = new Set((this.className || '').split(/\s+/).filter(Boolean)); c.forEach(x => s.add(x)); this.className = [...s].join(' '); },
      remove: (...c) => { const s = new Set((this.className || '').split(/\s+/).filter(Boolean)); c.forEach(x => s.delete(x)); this.className = [...s].join(' '); },
      toggle: (c, force) => { const has = (this.className || '').split(/\s+/).includes(c); const want = force ?? !has; if (want && !has) this.classList.add(c); if (!want && has) this.classList.remove(c); return want; },
      contains: c => (this.className || '').split(/\s+/).includes(c) };
    this.shadowRoot = null; this.value = ''; this.checked = false; this.type = ''; this.disabled = false; this.readOnly = false;
    this.isContentEditable = false; this.offsetParent = null; this.contentDocument = null; this.currentSrc = ''; this.naturalWidth = 0; this.naturalHeight = 0;
    this.complete = true; this.duration = 0; this.paused = true; this.ended = false; this.muted = false; this.loop = false; this.autoplay = false;
    this.controls = false; this.videoWidth = 0; this.videoHeight = 0; this.readyState = 4; this.seeking = false; this.playbackRate = 1; this.mediaKeys = null;
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'text') this.textContent = v; else if (k === 'style') Object.assign(this.style, v); else if (k === 'rect') this.rect = makeRect(v); else if (k === 'computed') Object.assign(this.computed, v); else if (k === 'children') this.append(...v); else this.setAttribute(k, v);
    }
  }
  get content() { return this.getAttribute('content') || ''; }
  set content(v) { this.setAttribute('content', v); }
  get id() { return this.getAttribute('id') || ''; }
  set id(v) { this.setAttribute('id', v); }
  get className() { return this.getAttribute('class') || ''; }
  set className(v) { this.setAttribute('class', v); }
  get href() { const v = this.getAttribute('href') ?? ''; try { return new URL(v, this.ownerDocument.baseURI).href; } catch { return v; } }
  set href(v) { this.setAttribute('href', v); }
  get src() { const v = this.getAttribute('src') ?? ''; try { return new URL(v, this.ownerDocument.baseURI).href; } catch { return v; } }
  set src(v) { this.setAttribute('src', v); }
  get pathname() { try { return new URL(this.href).pathname; } catch { return ''; } }
  get host() { try { return new URL(this.href).host; } catch { return ''; } }
  get search() { try { return new URL(this.href).search; } catch { return ''; } }
  get hash() { try { return new URL(this.href).hash; } catch { return ''; } }
  get protocol() { try { return new URL(this.href).protocol; } catch { return ''; } }
  get textContent() { return this.childNodes.map(n => n.textContent).join(''); }
  set textContent(v) { this.replaceChildren(); if (v !== '' && v != null) this.appendChild(new Text(v, this.ownerDocument)); }
  get innerText() { return this.textContent; }
  set innerText(v) { this.textContent = v; }
  getAttribute(k) { k = k.toLowerCase(); return this._attrs.has(k) ? this._attrs.get(k) : null; }
  setAttribute(k, v) { this._attrs.set(String(k).toLowerCase(), String(v)); }
  hasAttribute(k) { return this._attrs.has(String(k).toLowerCase()); }
  removeAttribute(k) { this._attrs.delete(String(k).toLowerCase()); }
  matches(sel) { return matchSel(this, sel); }
  closest(sel) { for (let e = this; e && e.nodeType === 1; e = e.parentNode) if (matchSel(e, sel)) return e; return null; }
  querySelector(sel) { return queryFirst(this, sel); }
  querySelectorAll(sel) { return queryAll(this, sel); }
  getElementById(id) { return this.querySelectorAll('*').find(e => e.id === id) || null; }
  contains(n) { while (n) { if (n === this) return true; n = n.parentNode; } return false; }
  getBoundingClientRect() { return makeRect(this.rect || { left: 0, top: 0, width: this.offsetWidth || 0, height: this.offsetHeight || 0 }); }
  getClientRects() { return this._rects ? this._rects.map(makeRect) : [this.getBoundingClientRect()]; }
  checkVisibility() { return !this.hidden; }
  attachShadow(opts) { const r = new ShadowRoot(this, opts.mode); this.shadowRoot = r; return r; }
  showPopover() { this._open = true; }
  hidePopover() { this._open = false; }
  blur() { if (this.ownerDocument.activeElement === this) this.ownerDocument.activeElement = this.ownerDocument.body; }
  focus() { this.ownerDocument.activeElement = this; }
  click() { this.dispatch('click', { bubbles: true }); }
  scrollIntoView() { const host = this.ownerDocument; const top = this.getBoundingClientRect().top; (this.closest('main') || host.scrollingElement || host.documentElement).scrollTop += top; }
  scrollBy(o) { this.scrollTop += o.top || 0; this.scrollLeft += o.left || 0; }
  pause() { this.paused = true; }
  play() { this.paused = false; return Promise.resolve(); }
  getRootNode() { let n = this; while (n.parentNode) n = n.parentNode; return n; }
  getContext() { return { drawImage() {}, getImageData: (x, y, w, h) => ({ data: new Uint8ClampedArray(w * h * 4).fill(128) }) }; }
}
function allElements(root, tag) {
  const list = descendants(root);
  if (tag === '*') return list;
  return list.filter(e => e.tagName === tag.toUpperCase());
}
class Document extends Node {
  constructor() {
    super(9); this.ownerDocument = this;
    this.documentElement = new Element('html', this); this.head = new Element('head', this, { children: [] }); this.body = new Element('body', this);
    this.documentElement.append(this.head); this.documentElement.append(this.body); this.childNodes = [this.documentElement]; this.documentElement.parentNode = this;
    this.readyState = 'complete'; this.title = ''; this.adoptedStyleSheets = []; this.activeElement = this.body; this.baseURI = 'https://example.test/page';
    this.scrollingElement = this.documentElement;
  }
  createElement(tag) { const e = new Element(tag, this); if (tag.toLowerCase() === 'canvas') { e.getContext = () => ({ drawImage() {}, getImageData: () => ({ data: new Uint8ClampedArray(1600 * 4).fill(128) }) }); } return e; }
  createTextNode(t) { return new Text(t, this); }
  querySelector(s) { return queryFirst(this.documentElement, s); }
  querySelectorAll(s) { return queryAll(this.documentElement, s); }
  getElementById(id) { return this.documentElement.querySelectorAll('*').find(e => e.id === id) || null; }
  getElementsByTagName(t) { return allElements(this.documentElement, t); }
  elementsFromPoint() { return []; }
  hasFocus() { return true; }
}
// A canvas of one dot that knows colours as Chrome does: rgb(), and those of `known` ({ 'oklch(1 0 0)': [255, 255, 255, 255] }).
function inkCanvas(known) {
  const read = c => known[c] ?? (([r, g, b, a = 1]) => [+r, +g, +b, Math.round(a * 255)])(c.match(/[\d.]+/g) ?? [0, 0, 0]);
  return () => ({ fillStyle: '', clearRect() {}, fillRect() {}, drawImage() {}, getImageData() { return { data: read(this.fillStyle) }; } });
}
function makeEnvironment(opts = {}) {
  const listeners = {};
  const vv = opts.visualViewport || { pageLeft: 0, pageTop: 0, scale: 1, offsetLeft: 0, offsetTop: 0, width: opts.innerWidth || 535, height: opts.innerHeight || 672 };
  vv.addEventListener ||= () => {}; vv.removeEventListener ||= () => {};
  const doc = new Document();
  doc.elementFromPoint = opts.elementFromPoint || (() => null);
  doc.elementsFromPoint = opts.elementsFromPoint || (() => []);
  if (opts.body) for (const c of opts.body) doc.body.appendChild(c);
  const nav = { listeners: [], addEventListener(k, f) { this.listeners.push(f); }, dispatch(url) { const dest = { url }; const ev = { destination: dest, preventDefault() { this.defaultPrevented = true; } }; for (const f of this.listeners) f(ev); return !!ev.defaultPrevented; } };
  const location = opts.location || { href: 'https://example.test/page', protocol: 'https:', host: 'example.test', hostname: 'example.test', pathname: '/page', search: '', hash: '' };
  const sandbox = {
    console, setTimeout, clearTimeout, setInterval: opts.setInterval || setInterval, clearInterval: opts.clearInterval || clearInterval,
    URL, URLSearchParams, Blob: class Blob { constructor(a) { this.a = a; } }, Uint8Array, Uint32Array, Uint8ClampedArray, Float32Array, Math, JSON, Number, Object, Array, Set, Map, WeakMap, WeakSet, String, Boolean, Error, TypeError, SyntaxError, Promise, Symbol, RegExp, Date, isFinite, parseFloat, parseInt,
    decodeURIComponent, encodeURIComponent, base64Encode: s => Buffer.from(s, 'binary').toString('base64'),
    document: doc, location, visualViewport: vv, navigation: nav,
    innerWidth: opts.innerWidth || 535, innerHeight: opts.innerHeight || 672, scrollX: 0, scrollY: 0,
    pageXOffset: 0, pageYOffset: 0,
    performance: opts.performance || { now: () => 0, timeOrigin: 1000 },
    CSSStyleSheet: class CSSStyleSheet { constructor() { this.css = ''; } replaceSync(s) { this.css = s; } },
    CSS: { escape: s => { s = String(s); if (s === '') return ''; return s.replace(/[^a-zA-Z0-9_-]/g, c => '\\' + c.codePointAt(0).toString(16) + ' '); } },
    XMLSerializer: class XMLSerializer { serializeToString(n) { return serialize(n); } },
    Image: opts.Image || class Image { constructor() { this.src = ''; } decode() { return opts.decode ? opts.decode(this) : Promise.resolve(); } },
    OffscreenCanvas: opts.OffscreenCanvas || class OffscreenCanvas { constructor(w, h) { this.width = w; this.height = h; } getContext() { return opts.ctx ? opts.ctx(this) : { clearRect() {}, fillRect() {}, drawImage() {}, getImageData: () => ({ data: new Uint8ClampedArray(this.width * this.height * 4) }) }; } },
    AudioContext: opts.AudioContext,
    MutationObserver: opts.MutationObserver, fetch: opts.fetch,
    addEventListener(k, f) { (listeners[k] ||= []).push(f); },
    removeEventListener(k, f) { const a = listeners[k] || []; const i = a.indexOf(f); if (i >= 0) a.splice(i, 1); },
    dispatchWindow(k, ev = {}) { ev.target = doc; ev.addEventListener = null; for (const f of [...(listeners[k] || [])]) { f.call(sandbox, ev); if (ev._stopped) break; } },
    getSelection: () => sandbox.selection || opts.selection || { rangeCount: 0 },
    getComputedStyle: e => {
      if (!e) throw new TypeError("Failed to execute 'getComputedStyle' on 'Window': parameter 1 is not of type 'Element'.");
      const d = defaultComputed(e), extra = e.computed;
      return new Proxy({ ...d, ...extra }, { get: (t, p) => {
        if (p in t) return t[p];
        if (p === 'getPropertyValue') return k => t[k] || '';
        return '';
      }});
    },
    scrollTo(a, b) {
      if (typeof scrollToHook === 'function') return scrollToHook(a, b);
      let top = typeof a === 'object' ? a.top : b; if (top != null) { sandbox.scrollY = Number(top); doc.documentElement.scrollTop = Number(top); doc.body.scrollTop = Number(top); }
    },
    listeners
  };
  let scrollToHook = opts.scrollTo || null;
  sandbox.setScrollTo = f => { scrollToHook = f; };
  sandbox.window = sandbox; sandbox.self = sandbox; sandbox.top = sandbox;
  sandbox.Element = Element; sandbox.Text = Text; sandbox.Document = Document; sandbox.ShadowRoot = ShadowRoot;
  doc.defaultView = sandbox;
  sandbox.documentElement = doc.documentElement; sandbox.body = doc.body;
  sandbox.ownKeys = undefined;
  return sandbox;
}
function serialize(n) {
  if (n.nodeType === 3) return n.data;
  if (n.nodeType !== 1) return '';
  const tag = n.tagName.toLowerCase();
  let attrs = '';
  for (const [k, v] of n._attrs) attrs += ` ${k}="${String(v).replace(/"/g, '&quot;')}"`;
  return `<${tag}${attrs}>${n.childNodes.map(serialize).join('')}</${tag}>`;
}
module.exports = { makeEnvironment, inkCanvas, Element, Text, Document, ShadowRoot, serialize };
