// Checks for companion/live.js findings with node and a small fake DOM. Run: node companion/tests/test_live_js.js [NAME ...]
'use strict';
const assert = require('assert'), fs = require('fs'), vm = require('vm'), path = require('path');
const { makeEnvironment, Element } = require('./fakedom.js');
const SOURCE = fs.readFileSync(path.join(__dirname, '..', 'live.js'), 'utf8');
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

function rawEnv(opts = {}) {
  const told = [], intervals = new Map(); let nextId = 1;
  const setIntervalFake = opts.setInterval || ((fn, ms) => { const id = nextId++; intervals.set(id, { fn, ms }); return id; });
  const clearIntervalFake = opts.clearInterval || (id => { intervals.delete(id); });
  const env = makeEnvironment({ ...opts, setInterval: setIntervalFake, clearInterval: clearIntervalFake });
  env.origin = 'https://other.test';
  env.alpineToMac = msg => { told.push(typeof msg === 'string' ? msg : JSON.stringify(msg)); };
  return { env, told, intervals };
}
function makeLive(opts = {}) {
  const r = rawEnv(opts);
  vm.runInNewContext(SOURCE, r.env);
  return r;
}
function video(env, extra = {}) {
  const doc = env.document;
  const v = new Element('video', doc, { rect: { left: 10, top: 20, width: 100, height: 50 } });
  Object.assign(v, { paused: false, ended: false, controls: true, muted: false, loop: false, currentSrc: 'https://example.test/v.mp4', src: 'https://example.test/v.mp4', crossOrigin: null, readyState: 2, videoWidth: 16, videoHeight: 16 }, extra);
  v.offsetWidth = 100; v.offsetHeight = 50;
  v.frames = [];
  v.requestVideoFrameCallback = cb => { v.frames.push(cb); return v.frames.length; };
  doc.body.append(v);
  return v;
}

test('l05_live_shoot_guard_zero_video', () => {
  const { env, told } = rawEnv({ OffscreenCanvas: class { constructor(w, h) { this.width = w; this.height = h; } getContext() { return { drawImage() { throw new Error('IndexSizeError'); }, getImageData: () => ({ data: new Uint8ClampedArray(this.width * this.height * 4) }) }; } } });
  const v = video(env, { paused: true }); // not chosen yet; set eye below after loading
  vm.runInNewContext(SOURCE, env);
  // make it the one he watches (no gate needed): set via play event while eye picks it
  v.paused = false; v.dispatch('play', { bubbles: true });
  v.videoWidth = 0; v.videoHeight = 0;
  assert.doesNotThrow(() => env.alpineLive.take(16, 16, [0, 0, 1, 1], 10));
  assert(!told.some(m => m.startsWith('P ')), 'a picture was sent for a zero-size video');
});

test('l06_live_follow_uses_element_this', () => {
  const { env, told } = rawEnv({ OffscreenCanvas: class {} });
  const el = new Element('iframe', env.document, { rect: { left: 10, top: 20, width: 100, height: 50 } });
  el.offsetWidth = 100; el.offsetHeight = 50; env.document.body.append(el);
  vm.runInNewContext(SOURCE, env);
  el.offsetWidth = 100; el.offsetHeight = 50;
  env.alpineLive.follow.call(el, 'f');
  const msgs = told.join('\n');
  assert(msgs.includes('"f":[10,20,100,50]'), 'frame box not reported: ' + msgs.slice(-200));
});

test('l15_live_timer_cleared_when_idle_and_pagehide', () => {
  const { env, intervals } = rawEnv();
  const v = video(env);
  // load after video is in the document
  vm.runInNewContext(SOURCE, env);
  assert([...intervals.values()].some(i => i.ms === 100), 'see timer was not started');
  env.alpineLive.drop();
  env.alpineLive.see();
  assert(![...intervals.values()].some(i => i.ms === 100), 'see timer kept running with no video');
  env.alpineLive.follow.call(v, 'f');
  assert([...intervals.values()].some(i => i.ms === 100), 'see timer did not restart for frames');
  env.dispatchWindow('pagehide');
  assert(![...intervals.values()].some(i => i.ms === 100), 'pagehide left the see timer running');
});

test('l16_live_drop_stops_seen_chain', () => {
  const { env } = rawEnv();
  const v = video(env);
  vm.runInNewContext(SOURCE, env);
  assert(v.frames.length >= 1, 'video frame callback was not registered');
  const n = v.frames.length;
  env.alpineLive.drop();
  v.frames[0](0, { mediaTime: 0, expectedDisplayTime: 0 });
  assert.strictEqual(v.frames.length, n, 'abandoned video frame callback re-registered');
});

test('l17_live_look_skips_unchanged_dom', () => {
  const intervals = new Map(); let nextId = 1;
  const env = makeEnvironment({ setInterval: (fn, ms) => { const id = nextId++; intervals.set(id, { fn, ms }); return id; }, clearInterval: id => intervals.delete(id) });
  env.origin = 'https://other.test'; env.alpineToMac = () => {};
  const doc = env.document; const orig = doc.querySelectorAll.bind(doc); let scans = 0;
  doc.querySelectorAll = sel => { if (sel === '*') scans++; return orig(sel); };
  vm.runInNewContext(SOURCE, env);
  scans = 0;
  const look = [...intervals.values()].find(i => i.ms === 1000);
  assert(look, 'look interval missing');
  look.fn(); look.fn();
  assert.strictEqual(scans, 0, 'look() walked the whole DOM with no changes: ' + scans);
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
