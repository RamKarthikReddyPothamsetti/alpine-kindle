#!/usr/bin/env python3
"""Checks for the film's fingers on the Mac's half (TASK.md d20-film-mac). No Chrome, no network.
Run: python3 companion/test_film.py [NAME ...]"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import live, service

TESTS = []
def test(fn): TESTS.append(fn); return fn


class FakeConn:
    def __init__(self): self.data = bytearray(); self.closed = False
    def sendall(self, b): self.data += b
    def shutdown(self, how): pass
    def settimeout(self, t): pass


@test
def film_lines_understood():
    good = ["film jump -10", "film jump 10", "film toggle", "film controls"] + ["film speed %d" % n for n in range(25, 301, 25)]
    for line in good:
        got = service.understand(line)
        assert got and got[0] == "film", (line, got)
    bad = ["film", "film jump 5", "film jump -20", "film jump 010", "film jump +10", "film speed 0", "film speed 30",
           "film speed 325", "film speed 100.0", "film speed 100 extra", "film toggle 1", "film controls 1", "film foo"]
    for line in bad:
        assert service.understand(line) is None, (line, service.understand(line))
    assert service.understand("film jump -10") == ("film", ("jump -10",))
    assert service.understand("film speed 150") == ("film", ("speed 150",))


@test
def client_starts_at_defaults_and_tells_once():
    a, b = socket.socketpair()
    c = service.Client(a, 16, 24)
    try:
        assert c.told["eye"] == service.line_of("eye", "0 0 0 0")
        assert c.told["speed"] == service.line_of("speed", "100")
        assert c.told["controls"] == service.line_of("controls", "0")
        c.line("eye", "0 0 0 0", once=True); c.line("speed", "100", once=True); c.line("controls", "0", once=True)
        b.settimeout(0.15)
        try: got = b.recv(4096)
        except socket.timeout: got = b""
        assert got == b"", got
        c.line("eye", "8 16 208 120", once=True)
        c.line("eye", "8 16 208 120", once=True)
        c.line("speed", "150", once=True)
        c.line("controls", "1", once=True)
        time.sleep(0.05); b.settimeout(1)
        data = b""
        while data.count(b"\n") < 3: data += b.recv(4096)
        assert data.splitlines() == [b"eye 8 16 208 120", b"speed 150", b"controls 1"], data
    finally:
        c.close(); b.close()


@test
def live_commands_ask_live_js_in_the_film_frame():
    class Chrome:
        def __init__(self): self.sent = []
        def send(self, method, params=None, session="page", then=None): self.sent.append((method, params, session))
    page = types.SimpleNamespace(chrome=Chrome())
    lv = live.Live.__new__(live.Live)
    lv.page, lv.log = page, lambda *a: None
    lv.eye, lv.eyes = ("s", 7), {("s", 7): {"s": "play"}}
    lv.jump(-10); lv.jump(10); lv.toggle(); lv.speed(150); lv.controls()
    exprs = [p["expression"] for _, p, _ in page.chrome.sent]
    assert exprs == ["globalThis.alpineLive?.jump(-10)", "globalThis.alpineLive?.jump(10)", "globalThis.alpineLive?.toggle()",
                     "globalThis.alpineLive?.speed(150)", "globalThis.alpineLive?.controls()"], exprs
    assert all(m == "Runtime.evaluate" and p["contextId"] == 7 and s == "s" for m, p, s in page.chrome.sent), page.chrome.sent
    n = len(page.chrome.sent)
    lv.eye = None
    lv.jump(10); lv.toggle(); lv.speed(50); lv.controls()
    assert len(page.chrome.sent) == n


class FakePage:
    def __init__(self):
        self.w, self.h, self.zoom = 1072, 1448, 2.0
        self.loading, self.base, self.scale, self.edges, self.inline = False, None, 1.0, False, False
        self.side, self.turned, self.backed, self.held = False, False, None, None
        self.arrived = time.time() - 10
        self.moving = types.SimpleNamespace(touched=lambda: None)
        self.js_calls = []
    def js(self, expr): self.js_calls.append(expr); return False
    def larger(self): return 100
    def status(self): return {"url": "https://a.test/", "title": "x", "back": False, "forward": False}


class FakeClient:
    def __init__(self):
        self.w, self.h, self.lines, self.pics = 1072, 1448, [], []
        self.field, self.ahead, self.live, self.keys = "", False, False, 0
    def line(self, word, text="", once=False): self.lines.append((word, text, once))
    def picture(self, *a, **k): self.pics.append((a, k))
    def clean(self, boxes): pass
    def wake(self): pass


class FakeLive:
    def __init__(self): self.calls = []
    def jump(self, s): self.calls.append(("jump", s))
    def toggle(self): self.calls.append(("toggle",))
    def speed(self, n): self.calls.append(("speed", n))
    def controls(self): self.calls.append(("controls",))


@test
def service_passes_film_lines_to_live():
    svc = service.Service.__new__(service.Service)
    svc.page, svc.client = FakePage(), FakeClient()
    svc.live, svc.last, svc.zoom = FakeLive(), {}, 2.0
    svc.later, svc.due, svc.cond = [], None, threading.Condition()
    svc.soon = lambda *a: svc.later.append(a)
    svc.at, svc.box, svc.back_to, svc.reopen, svc.exit = None, None, 0, None, None
    svc.getting, svc.wanted, svc.stands, svc.after, svc.acted, svc.touched = None, 0, 0, None, 0, 0
    svc.leaves = lambda *a: None
    svc.log = lambda *a: None
    svc.do("film", ("jump -10",)); svc.do("film", ("jump", "10")); svc.do("film", ("toggle",))
    svc.do("film", ("speed 150",)); svc.do("film", ("controls",))
    assert svc.live.calls == [("jump", -10), ("jump", 10), ("toggle",), ("speed", 150), ("controls",)], svc.live.calls
    assert svc.acted > 0 and svc.touched == 0  # acted changes; touched is set by take()


@test
def service_live_film_lines_and_new_link_state():
    a, b = socket.socketpair()
    c = service.Client(a, 1072, 1448)
    svc = service.Service.__new__(service.Service)
    svc.client, svc.cond, svc.soon, svc.later = c, threading.Condition(), lambda *a: None, []
    try:
        svc.live_film("eye", "8 16 208 120"); svc.live_film("eye", "8 16 208 120")
        svc.live_film("speed", "150"); svc.live_film("controls", "1")
        time.sleep(0.05); b.settimeout(1)
        data = b""
        while data.count(b"\n") < 3: data += b.recv(4096)
        assert data.splitlines() == [b"eye 8 16 208 120", b"speed 150", b"controls 1"], data
    finally:
        c.close(); b.close()
    # a new link learns the film's present place, speed and controls
    a2, b2 = socket.socketpair()
    c2 = service.Client(a2, 1072, 1448)
    svc.live = types.SimpleNamespace(eye_out=(8, 16, 208, 120), speed_out=150, controls_out=1)
    try:
        svc.live_state(c2)
        time.sleep(0.05); b2.settimeout(1)
        data = b""
        while data.count(b"\n") < 3: data += b2.recv(4096)
        assert data.splitlines() == [b"eye 8 16 208 120", b"speed 150", b"controls 1"], data
    finally:
        c2.close(); b2.close()


def bare_live(short=False):
    lv = live.Live.__new__(live.Live)
    lv.page = types.SimpleNamespace(w=1072, h=1448, zoom=2.0, side=False, short=short)
    lv.eye, lv.holds, lv.up = ("s", 1), {}, {}
    return lv


def film_state(x, y, w, h, **more):
    e = {"r": [x / 2, y / 2, w / 2, h / 2], "part": [0, 0, 1, 1], "over": [0, 0, 0], "film": [1920, 1080],
         "view": [0, 0, 536, 724, 1], "top": True, "s": "play", "pace": 1, "controls": 0}
    e.update(more)
    return e


@test
def live_eye_box_paused_short_and_half_hidden():
    lv = bare_live()
    # 400 x 300 glass dots at 20, 40: the same box as place()
    e = film_state(20, 40, 400, 300)
    box, _ = lv.place(e)
    assert box == (16, 40, 416, 300), box
    assert lv.eye_box(e) == box
    # paused: the same box
    e["s"] = "pause"
    assert lv.eye_box(e) == box
    # less than half shows (place refuses for playing) but 300 x 400 dots show: eye still told
    e = film_state(-500, 40, 800, 400)
    assert lv.place(e) is None and lv.eye_box(e) is not None, (lv.place(e), lv.eye_box(e))
    X, Y, W, H = lv.eye_box(e)
    assert (X, Y, W, H) == (0, 40, 304, 400), (X, Y, W, H)
    # under 200 x 120 dots: none
    assert lv.eye_box(film_state(20, 40, 198, 120)) == live.NONE
    assert lv.eye_box(film_state(20, 40, 200, 120)) != live.NONE
    assert lv.eye_box(film_state(20, 40, 400, 118)) == live.NONE
    # a YouTube Short: none
    lv2 = bare_live(short=True)
    assert lv2.eye_box(film_state(20, 40, 800, 500)) == live.NONE
    # top bar covering too much: none
    assert lv.eye_box(film_state(20, 40, 400, 300, over=[100, 0, 0])) == live.NONE


@test
def live_film_goes_on_above_our_strip():
    lv = bare_live()
    whole, part = lv.place(film_state(0, 96, 1072, 604))
    box, some = lv.place(film_state(0, 96, 1072, 604, controls=1, strip=52))   # 52 px of the page are 104 dots of the glass
    assert box[:3] == whole[:3] and whole[3] - 120 <= box[3] <= whole[3] - 88, (whole, box)
    assert abs(some[3] - (604 - 104) / 604) < .02 and some[:3] == part[:3], (part, some)
    assert lv.eye_box(film_state(0, 96, 1072, 604, controls=1, strip=52)) == lv.eye_box(film_state(0, 96, 1072, 604))   # his finger's film stays the whole one
    print("whole", whole, "with controls", box)


@test
def live_announces_eye_speed_controls_once():
    d = tempfile.mkdtemp(prefix="film-live-")
    got = []
    try:
        lv = live.Live(d, log=lambda *a: None, info=lambda what, text: got.append((what, text)))
        lv.ask = lambda *a: None; lv.rest_for = lambda app: None
        lv.page = types.SimpleNamespace(w=1072, h=1448, zoom=2.0, side=False, short=False)
        key = ("s", 1)
        e = film_state(20, 40, 400, 300)
        lv.eye, lv.eyes = key, {key: e}
        lv.web, lv.app, lv.film, lv.box, lv.was, lv.since, lv.asked, lv.waits = False, None, None, live.NONE, None, 0, {}, None
        lv.video, lv.most, lv.alone, lv.paused = None, 99, None, None
        lv.think()
        assert got == [("eye", "16 40 416 300")], got   # speed 100 and controls 0 are what a new link knows
        got.clear(); lv.think()
        assert got == [], got
        e["pace"] = 1.5; e["controls"] = 1; lv.think()
        assert got == [("speed", "150"), ("controls", "1")], got
        got.clear(); e["s"] = "pause"; lv.think()
        assert got == [], got
        got.clear(); lv.page.short = True; lv.think()
        assert got == [("eye", "0 0 0 0")], got
        got.clear(); lv.page.short = False; lv.eye = None; lv.eyes = {}; lv.think()
        assert got == [("speed", "100"), ("controls", "0")], got   # eye stays 0: it was 0 for the Short
    except AssertionError:
        raise
    finally:
        shutil.rmtree(d, ignore_errors=True)


@test
def live_announces_none_when_no_film():
    d = tempfile.mkdtemp(prefix="film-live-")
    got = []
    try:
        lv = live.Live(d, log=lambda *a: None, info=lambda what, text: got.append((what, text)))
        lv.ask = lambda *a: None; lv.rest_for = lambda app: None
        lv.page = types.SimpleNamespace(w=1072, h=1448, zoom=2.0, side=False, short=False)
        key = ("s", 1); e = film_state(20, 40, 400, 300, pace=1.5, controls=1)
        lv.eye, lv.eyes = key, {key: e}
        lv.web, lv.app, lv.film, lv.box, lv.was, lv.since, lv.asked, lv.waits = False, None, None, live.NONE, None, 0, {}, None
        lv.video, lv.most, lv.alone, lv.paused = None, 99, None, None
        lv.think(); got.clear()
        lv.eye, lv.eyes = None, {}
        lv.think()
        assert got == [("eye", "0 0 0 0"), ("speed", "100"), ("controls", "0")], got
    finally:
        shutil.rmtree(d, ignore_errors=True)


JS = r"""
'use strict';
const assert = require('assert'), fs = require('fs'), vm = require('vm'), path = require('path');
const { makeEnvironment, Element } = require(__FAKEDOM__);
const SOURCE = fs.readFileSync(__LIVEJS__, 'utf8');
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

function rawEnv(opts = {}) {
  const told = [], intervals = new Map(); let nextId = 1, nowMs = 0;
  const perf = opts.performance || { now: () => nowMs };
  const setIntervalFake = (fn, ms) => { const id = nextId++; intervals.set(id, { fn, ms }); return id; };
  const clearIntervalFake = id => { intervals.delete(id); };
  const env = makeEnvironment({ ...opts, setInterval: setIntervalFake, clearInterval: clearIntervalFake, performance: perf });
  env.origin = 'https://other.test';
  env.alpineToMac = msg => { told.push(typeof msg === 'string' ? msg : JSON.stringify(msg)); };
  return { env, told, intervals, setNow: n => { nowMs = n; } };
}
function makeLive(opts = {}) {
  const r = rawEnv(opts);
  vm.runInNewContext(SOURCE, r.env);
  return r;
}
function video(env, extra = {}) {
  const doc = env.document;
  const v = new Element('video', doc, { rect: { left: 10, top: 20, width: 100, height: 50 } });
  Object.assign(v, { paused: false, ended: false, controls: true, muted: false, loop: false, currentSrc: 'https://example.test/v.mp4', src: 'https://example.test/v.mp4', crossOrigin: null, readyState: 4, videoWidth: 16, videoHeight: 16, duration: 100, currentTime: 0 }, extra);
  v.offsetWidth = 100; v.offsetHeight = 50; v.frames = [];
  v.requestVideoFrameCallback = cb => { v.frames.push(cb); return v.frames.length; };
  doc.body.append(v);
  v.dispatch('play', { bubbles: true });
  return v;
}
const ctrlOf = env => env.document.querySelector('[data-alpine="film-controls"]');
const lastState = told => JSON.parse([...told].reverse().find(m => m.startsWith('{')) || '{}');

test('jump_clamps_and_adds_up', () => {
  const { env } = makeLive();
  const v = video(env, { currentTime: 5 });
  env.alpineLive.jump(-10); assert.strictEqual(v.currentTime, 0);
  env.alpineLive.jump(10); env.alpineLive.jump(10); assert.strictEqual(v.currentTime, 20);
  v.currentTime = 95; env.alpineLive.jump(10); assert.strictEqual(v.currentTime, 100);
  env.alpineLive.jump(-10); assert.strictEqual(v.currentTime, 90);
});

test('toggle_is_his_own_act', () => {
  const { env } = makeLive();
  const v = video(env);
  env.alpineLive.toggle(); assert.strictEqual(v.paused, true);
  env.alpineLive.play(); assert.strictEqual(v.paused, true, 'our play() resumed his pause');
  env.alpineLive.toggle(); assert.strictEqual(v.paused, false);
  env.alpineLive.pause(); assert.strictEqual(v.paused, true);
  env.alpineLive.play(); assert.strictEqual(v.paused, false, 'our play() did not resume our pause');
  env.alpineLive.pause(); env.alpineLive.toggle(); assert.strictEqual(v.paused, false);
  env.alpineLive.play(); assert.strictEqual(v.paused, false);
});

test('speed_sets_rate_keeps_pitch_and_delay', () => {
  class FakeCtx {
    constructor() { this.state = 'running'; this.currentTime = 0; this.outputLatency = 0; this.destination = {}; this.delay = null; }
    createMediaElementSource() { return { connect: n => n }; }
    createDelay() { this.delay = { delayTime: { value: 0, setValueAtTime() {}, linearRampToValueAtTime() {}, cancelScheduledValues() {} }, connect: n => n }; return this.delay; }
    createGain() { return { connect: n => n }; }
    resume() { return Promise.resolve(); }
    suspend() { return Promise.resolve(); }
  }
  const ctx = new FakeCtx();
  const { env } = makeLive({ AudioContext: class { constructor() { return ctx; } } });
  env.origin = 'https://example.test';
  const v = video(env);
  env.alpineLive.speed(150);
  assert.strictEqual(v.playbackRate, 1.5);
  assert.strictEqual(v.preservesPitch, true);
  const delay = ctx.delay && ctx.delay.delayTime.value;
  env.alpineLive.speed(25); assert.strictEqual(v.playbackRate, 0.25);
  env.alpineLive.toggle(); env.alpineLive.toggle();
  assert.strictEqual(v.playbackRate, 0.25, 'speed did not stay for the film');
  if (ctx.delay) assert.strictEqual(ctx.delay.delayTime.value, delay, 'speed disturbed the sound delay');
});

test('controls_look_dom_and_once', () => {
  const { env, told } = makeLive();
  const v = video(env, { currentTime: 25 });
  env.alpineLive.controls();
  const c = ctrlOf(env); assert(c, 'no controls element');
  assert.strictEqual(env.document.querySelectorAll('[data-alpine="film-controls"]').length, 1);
  assert.strictEqual(c.style.getPropertyValue('position'), 'fixed');
  assert.strictEqual(c.style.getPropertyValue('height'), '52px');
  assert.strictEqual(c.style.getPropertyValue('background'), '#fff');
  assert.strictEqual(c.style.getPropertyValue('border-top'), '1.5px solid #000');
  assert.strictEqual(c.style.getPropertyValue('display'), 'flex');
  assert.strictEqual(c.style.getPropertyValue('top'), '18px');   // 20 + 50 - 52, over the film's bottom edge
  assert.strictEqual(c.style.getPropertyValue('left'), '10px');
  assert.strictEqual(c.style.getPropertyValue('width'), '100px');
  const btns = c.querySelectorAll('button'); assert.strictEqual(btns.length, 4);
  for (const b of btns) {
    assert.strictEqual(b.style.getPropertyValue('min-width'), '44px');
    assert.strictEqual(b.style.getPropertyValue('width'), '44px');
    const svg = b.querySelector('svg'); assert(svg, 'button without inline svg');
    assert(svg.querySelector('path').getAttribute('d'), 'svg without sign');
  }
  const track = c.querySelector('[data-act="line"]');
  assert(track.querySelector('[role]') === null);
  const kids = track.childNodes;
  assert.strictEqual(kids[0].style.getPropertyValue('height'), '2px');   // 2-px line
  assert.strictEqual(kids[1].style.getPropertyValue('height'), '6px');   // thicker done part
  assert.strictEqual(kids[2].style.getPropertyValue('width'), '16px');
  assert.strictEqual(kids[2].style.getPropertyValue('border-radius'), '8px');
  const time = c.querySelector('span'); assert(time && time.textContent.includes('/'));
  env.alpineLive.controls();
  assert.strictEqual(env.document.querySelectorAll('[data-alpine="film-controls"]').length, 1, 'controls made twice');
  assert(lastState(told).controls === 1);
});

test('controls_presses_seek_mute_cc_full_and_stop', () => {
  const { env } = makeLive();
  const v = video(env, { currentTime: 0 });
  let requested = 0, exited = 0;
  v.requestFullscreen = () => { requested++; };
  env.alpineLive.controls();
  const c = ctrlOf(env);
  const play = c.querySelector('[data-act="toggle"]'), track = c.querySelector('[data-act="line"]');
  track.rect = { left: 100, top: 0, width: 200, height: 44 };
  let stopped = 0;
  const ev = (x) => ({ bubbles: true, clientX: x, stopPropagation() { stopped++; }, stopImmediatePropagation() {}, preventDefault() {} });
  play.dispatch('pointerdown', ev(0));
  assert.strictEqual(v.paused, true);
  play.dispatch('click', ev(0)); assert.strictEqual(v.paused, true, 'click after pointerdown acted twice');
  track.dispatch('pointerdown', ev(200));
  assert.strictEqual(v.currentTime, 50);
  assert.strictEqual(track.childNodes[1].style.getPropertyValue('width'), '100px');
  assert.strictEqual(track.childNodes[2].style.getPropertyValue('left'), '100px');
  const mute = c.querySelector('[data-act="mute"]');
  mute.dispatch('pointerdown', ev(0)); assert.strictEqual(v.muted, true);
  mute.dispatch('pointerdown', ev(0)); assert.strictEqual(v.muted, false);
  const cc = c.querySelector('[data-act="cc"]');
  const ccPath = cc.querySelector('path').getAttribute('d');
  cc.dispatch('pointerdown', ev(0)); assert.notStrictEqual(cc.querySelector('path').getAttribute('d'), ccPath);
  const full = c.querySelector('[data-act="full"]');
  full.dispatch('pointerdown', ev(0)); assert.strictEqual(requested, 1);
  env.document.fullscreenElement = v;
  env.document.exitFullscreen = () => { exited++; };
  full.dispatch('pointerdown', ev(0)); assert.strictEqual(exited, 1);
  assert(stopped >= 5, 'presses did not stop propagation');
});

test('controls_fullscreen_room_and_playhead_and_time', () => {
  const { env, intervals, setNow, told } = makeLive();
  const v = video(env, { currentTime: 25, duration: 766 });
  const wrap = env.document.createElement('div'); wrap.append(v); env.document.body.append(wrap);
  env.document.fullscreenElement = wrap;
  env.alpineLive.controls();
  const c = ctrlOf(env);
  assert.strictEqual(c.parentNode, wrap, 'controls not appended to the fullscreen element');
  assert.strictEqual(c.style.getPropertyValue('top'), '70px', 'not right under the film with room');
  const track = c.querySelector('[data-act="line"]'); track.rect = { left: 0, top: 0, width: 200, height: 44 };
  const ms = [...intervals.values()].map(i => i.ms);
  assert(ms.includes(500) && ms.includes(1000), ms);
  const headInt = [...intervals.values()].find(i => i.ms === 500), timeInts = [...intervals.values()].filter(i => i.ms === 1000);
  const tickTime = () => timeInts.forEach(i => i.fn());
  const time = c.querySelector('span');
  assert.strictEqual(time.textContent, '0:25 / 12:46');
  v.currentTime = 10.2; headInt.fn();
  assert.strictEqual(track.childNodes[2].style.getPropertyValue('left'), '2.5px');   // 10.2/766*200=2.66 -> 2.5 px (whole dots)
  assert.strictEqual(track.childNodes[1].style.getPropertyValue('width'), '2.5px');
  v.currentTime = 20; headInt.fn();
  const at20 = track.childNodes[2].style.getPropertyValue('left');
  v.currentTime = 19; headInt.fn();
  assert.strictEqual(track.childNodes[2].style.getPropertyValue('left'), at20, 'play head went backwards while playing');
  v.paused = true; v.currentTime = 5; headInt.fn();
  assert.notStrictEqual(track.childNodes[2].style.getPropertyValue('left'), at20);
  v.paused = false; v.currentTime = 83.4; tickTime();
  assert.strictEqual(time.textContent, '1:23 / 12:46');
  // the film goes on while the controls show
  assert.strictEqual(v.paused, false);
  // hide 4 s after the last touch on it
  setNow(3000); c.querySelector('[data-act="mute"]').dispatch('pointerdown', { bubbles: true, stopPropagation() {}, stopImmediatePropagation() {}, preventDefault() {} });
  setNow(4000); [...intervals.values()].find(i => i.ms === 100).fn();
  assert.strictEqual(c.style.getPropertyValue('display'), 'flex', 'hidden before 4 s after the touch');
  setNow(7000); [...intervals.values()].find(i => i.ms === 100).fn();
  assert.strictEqual(c.style.getPropertyValue('display'), 'none');
  assert.strictEqual(lastState(told).controls, 0);
  assert(![...intervals.values()].some(i => i.ms === 500), 'play head timer kept running');
  assert.strictEqual([...intervals.values()].filter(i => i.ms === 1000).length, 1, 'time timer kept running');
});

test('controls_in_fullscreen_small_room_overlays_film', () => {
  const { env } = makeLive({ innerHeight: 80, innerWidth: 535 });
  const v = video(env, { rect: { left: 0, top: 0, width: 100, height: 60 } });
  const wrap = env.document.createElement('div'); wrap.append(v); env.document.body.append(wrap);
  env.document.fullscreenElement = wrap;
  env.alpineLive.controls();
  const c = ctrlOf(env);
  assert.strictEqual(c.style.getPropertyValue('top'), '8px');   // 60 - 52
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log('ok   ' + name); }
    catch (e) { failed++; console.log('FAIL ' + name + ': ' + String(e && e.message || e).replace(/\n/g, ' | ')); }
  }
  console.log('failed: ' + failed);
  process.exit(failed ? 1 : 0);
})();
"""


@test
def live_js_controls_and_film_actions():
    node = shutil.which("node")
    assert node, "node is needed for the live.js checks"
    script = JS.replace("__FAKEDOM__", json.dumps(os.path.join(HERE, "tests", "fakedom.js"))).replace("__LIVEJS__", json.dumps(os.path.join(HERE, "live.js")))
    p = subprocess.run([node, "-"], input=script, text=True, capture_output=True, timeout=30)
    if p.returncode:
        raise AssertionError((p.stdout + p.stderr).strip())
    print(p.stdout.strip())


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        t = time.monotonic()
        try: fn(); print("ok   %s (%.2f s)" % (fn.__name__, time.monotonic() - t), flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
