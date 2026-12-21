// The controls panel: the 1984 Mac's Control Panel, as a window that drops from the top of any page.
// It covers the top row (x 14..522, y 32..250), so the striped title bar of the page below is hidden: only one front window.
// state: { level: 0..10 (brightness), wifi: true/false, armed: 'Restart' | 'Power off' | null }
// The switch row holds Wi-Fi and the Screenshot push button (20 Dec 2026, in place of the greyed Dark mode box: no dead controls).
const CTL = { x: 14, y: 32, w: 508, h: 218, x0: 82, step: 34, knobY: 34, rowB: 102, btnY: 162, btnW: 110, btnH: 44, btnX: [30, 152, 274, 396], names: ['Clean screen', 'Sleep', 'Restart', 'Power off'], shot: [274, 131, 232, 44] }; // shot: the Screenshot button, x y w h

function sun(cx, cy, r, ray) { // a sun: a disc and eight rays
  oval(cx, cy, r, r, 1); oval(cx, cy, r - 2, r - 2, 0);
  for (let a = 0; a < 8; a++) { const c = Math.cos(a * Math.PI / 4), s = Math.sin(a * Math.PI / 4); line(cx + Math.round(c * (r + 3)), cy + Math.round(s * (r + 3)), cx + Math.round(c * (r + 2 + ray)), cy + Math.round(s * (r + 2 + ray)), 1, r > 3 ? 2 : 1); }
}
function knob(level) { const x = CTL.x0 + level * CTL.step - 8, y = CTL.y + CTL.knobY; rect(x + 2, y + 2, 17, 34, 1); rect(x, y, 17, 34, 0); box(x, y, 17, 34); for (let i = 0; i < 3; i++) rect(x + 4, y + 13 + i * 3, 9, 1, 1); } // the slider's handle, with three grip lines
function checkbox(x, y, on, off) { const v = off ? P.g50 : 1; rect(x, y, 20, 20, 0); box(x, y, 20, 20, v, 2); if (on) { line(x + 4, y + 4, x + 15, y + 15, v, 2); line(x + 15, y + 4, x + 4, y + 15, v, 2); } }
function wifiMark(cx, by, v = 1) { rect(cx - 1, by - 2, 3, 3, v); for (const R of [6, 11, 16]) for (let a = -46; a <= 46; a += 1) { const X = Math.round(cx + R * Math.sin(a * Math.PI / 180)), Y = Math.round(by - 1 - R * Math.cos(a * Math.PI / 180)); px(X, Y, v); px(X, Y + 1, v); } }
function cameraMark(x, y, v = 1) { // a small camera, 26 x 20 dots: body with a finder hump, lens with a glint, flash, shutter button
  rect(x + 3, y + 1, 5, 2, v); shape([[x + 8, y + 3], [x + 10, y], [x + 16, y], [x + 18, y + 3]], 0, v); rrect(x, y + 3, 26, 17, 2, 0, v);
  oval(x + 13, y + 11, 6, 6, v); oval(x + 13, y + 11, 4, 4, 0); oval(x + 13, y + 11, 2, 2, v); px(x + 12, y + 10, 0); rect(x + 21, y + 6, 3, 2, v); rect(x + 1, y + 11, 5, 1, v); rect(x + 20, y + 11, 5, 1, v);
}
function moonMark(cx, cy, v = 1) { for (let dy = -9; dy <= 9; dy++) for (let dx = -9; dx <= 9; dx++) if (dx * dx + dy * dy <= 84 && (dx - 5) * (dx - 5) + (dy + 3) * (dy + 3) > 62) px(cx + dx, cy + dy, v); }

function controlsPanel(st = {}) {
  const { x, y, w, h } = CTL, level = st.level === undefined ? 7 : st.level, wifi = st.wifi !== false;
  const top = panel(x, y, w, h, 'Control Panel', true);
  rect(x + 9, y + 3, 13, 13, 0); box(x + 10, y + 4, 11, 11);                                   // the close box
  // brightness: a small sun, the track with eleven stops, a big sun
  const ty = y + CTL.knobY + 14;
  sun(x + 34, ty + 3, 4, 2); sun(x + w - 36, ty + 3, 7, 4);
  rect(CTL.x0 - 6, ty, 10 * CTL.step + 13, 7, 0); box(CTL.x0 - 6, ty, 10 * CTL.step + 13, 7); rect(CTL.x0 - 4, ty + 2, level * CTL.step + 4, 3, 1); // the groove, filled up to the handle
  for (let i = 0; i <= 10; i++) rect(CTL.x0 + i * CTL.step, ty + 24, 1, i % 5 ? 4 : 7, 1);       // stops
  knob(level);
  dotted(x + 12, y + 92, w - 24);
  // switch row: Wi-Fi, and the Screenshot button lined up with the two buttons under it
  const by = y + CTL.rowB;
  checkbox(x + 20, by + 8, wifi); wifiMark(x + 66, by + 26); text('Wi-Fi', x + 92, by + 23);
  text(wifi ? 'on' : 'off', x + 238, by + 23, { align: 'right', font: BODY });
  for (let j = by + 2; j < by + 36; j += 2) px(x + (w >> 1), j, 1);
  const [sx, sy, sw, sh] = CTL.shot, sl = sx + ((sw - 26 - 10 - measure('Screenshot')) >> 1); button(sx, sy, sw, sh, ''); cameraMark(sl, sy + 12); text('Screenshot', sl + 36, sy + (sh >> 1) + 5);
  dotted(x + 12, y + 150, w - 24);
  // actions
  CTL.names.forEach((name, i) => { const bx = CTL.btnX[i], bY = y + CTL.btnY; if (st.armed === name) { rrect(bx, bY, CTL.btnW, CTL.btnH, 7, 1, 1); text('Sure?', bx + (CTL.btnW >> 1), bY + (CTL.btnH >> 1) + 5, { align: 'center', v: 0 }); } else button(bx, bY, CTL.btnW, CTL.btnH, name); });
}
function controls(T = 'afternoon', st) { home(T); controlsPanel(st); }

// The screen shown while the Kindle sleeps from the Control Panel: the Mac's alert box on the bare desk.
// A stopgap until the real sleeping screen is designed. The top bar shows no status: it would go stale.
function asleep() {
  const live = window.LIVE; window.LIVE = true; desk(); window.LIVE = live;
  const x = 88, y = 276, w = 360, h = 132;
  rect(x + 3, y + 3, w, h, 1); rect(x, y, w, h, 0); box(x, y, w, h, 1, 3); box(x + 5, y + 5, w - 10, h - 10);
  const cx = x + 66, cy = y + 68; for (let dy = -24; dy <= 24; dy++) for (let dx = -24; dx <= 24; dx++) if (dx * dx + dy * dy <= 24 * 24 && (dx - 12) * (dx - 12) + (dy + 8) * (dy + 8) > 21 * 21) px(cx + dx, cy + dy, 1);
  text('z', cx + 16, cy - 8); text('z', cx + 26, cy - 20, { size: 16 });
  text('Asleep', x + 130, y + 62, { size: 24 }); text('Press the power button to wake.', x + 130, y + 90, { font: BODY, size: 14 });
}
