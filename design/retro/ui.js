// Parts every screen shares: the desk and status bar, panels, buttons.
const BODY = 'Sathu'; // the plain companion of the same Mac family, for small secondary lines

function panel(x, y, w, h, title, front) { // white card, black edge, small shadow. Returns the first free line.
  // As on the 1984 Mac, only one panel (the front one) has the striped title bar; the others have a plain one.
  rect(x + 2, y + 2, w, h, 1); rect(x, y, w, h, 0); box(x, y, w, h);
  if (!title) return y + 1;
  if (front) for (let i = 0; i < 6; i++) rect(x + 3, y + 4 + i * 2, w - 6, 1, 1);
  const tw = measure(title), cx = x + (w >> 1); rect(cx - (tw >> 1) - 8, y + 2, tw + 16, 15, 0); text(title, cx, y + 14, { align: 'center' }); rect(x, y + 18, w, 1, 1); return y + 19;
}
function balance(str, maxw, size = 12, maxLines = 2) { let lines = wrap(str, maxw, size, maxLines); if (lines.length === 2) for (let w = maxw - 4; w > 60; w -= 4) { const t = wrap(str, w, size, 99); if (t.length > 2) break; lines = t; } return lines; } // two even lines, no lonely last word
const dotted = (x, y, w) => { for (let i = x; i < x + w; i += 2) px(i, y, 1); };


// The top bar, as the Mac's menu bar: the name on the left; on the right the Mac link, Wi-Fi, battery, date and time.
// It only shows things (at 3.4 mm it is too small to tap); a swipe down from its right half opens the Control Panel.
const STATUS = { date: 'Fri 18 Dec', time: '3:42 PM', batt: 72, charging: false, wifi: true, mac: true };
function batteryIcon(x, y, pct, charging) { box(x, y, 18, 11); rect(x + 18, y + 3, 2, 5, 1); const w = Math.round(14 * pct / 100); if (w > 0 && !charging) rect(x + 2, y + 2, w, 7, 1);
  if (charging) for (const ink of [0, 1]) [0x07, 0x0E, 0x1C, 0x38, 0x7F, 0xFE, 0x1C, 0x38, 0x70, 0xE0].forEach((b, j) => { for (let i = 0; i < 8; i++) if (b & 0x80 >> i) ink ? rect(x + 5 + i, y + j, 1, 1, 1) : rect(x + 4 + i, y + j - 1, 3, 3, 0); }); }
function wifiIcon(cx, by, on = true) { const v = on ? 1 : P.g50; rect(cx, by - 1, 2, 2, 1); for (const R of [5, 9, 13]) for (let a = -48; a <= 48; a += 2) px(Math.round(cx + 0.5 + R * Math.sin(a * Math.PI / 180)), Math.round(by - R * Math.cos(a * Math.PI / 180)), v); }
function macIcon(x, y) { box(x + 1, y, 14, 13); box(x + 3, y + 2, 10, 7); rect(x + 9, y + 10, 4, 1, 1); rect(x, y + 14, 16, 2, 1); }
function statusBar(s) {
  if (window.LIVE) return; // on the Kindle, Desk draws this part itself from the real time, battery and links
  s = { ...s, ...(window.BAR || {}) }; // a status given in the address (index.html), for reference pictures
  let x = W - 14;
  x -= measure(s.time); text(s.time, x, 14); x -= 10;
  x -= measure(s.date); text(s.date, x, 14); x -= 16;
  const p = s.batt + '%'; x -= measure(p); text(p, x, 14); x -= 24; batteryIcon(x, 4, s.batt, s.charging); x -= 14;
  x -= 21; wifiIcon(x + 10, 16, s.wifi); x -= 12;
  if (s.mac) { x -= 16; macIcon(x, 1); }
}
function desk(s) { // grey desk, top bar, rounded screen corners. s: a status object; anything else means the sample status
  rect(0, 0, W, H, P.g50); rect(0, 0, W, 19, 0); rect(0, 19, W, 1, 1); text('Alpine', 14, 14); statusBar(s && typeof s === 'object' ? s : STATUS);
  for (const [cx, cy, sx, sy] of [[0, 0, 1, 1], [W - 1, 0, -1, 1], [0, H - 1, 1, -1], [W - 1, H - 1, -1, -1]]) for (let j = 0; j < 5; j++) for (let i = 0; i < 5 - j; i++) if (i + j < [5, 3, 2, 1, 1][j]) px(cx + i * sx, cy + j * sy, 1);
}
function button(x, y, w, h, label, o = {}) { // Mac button. main: the thick ring of the default button. off: greyed out, cannot be pressed.
  if (o.main) { rrect(x - 4, y - 4, w + 8, h + 8, 10, 1, 1); rrect(x - 1, y - 1, w + 2, h + 2, 8, 0, 0); }
  rrect(x, y, w, h, 7, 0, o.off ? P.g50 : 1); text(label, x + (w >> 1), y + (h >> 1) + 5, { align: 'center', v: o.off ? P.g50 : 1 });
}
function page(title, time, buttons) { // one app page: a front window, and the shelf below it holding the buttons (at least 7 mm tall)
  desk(time); const top = panel(14, 32, 508, 566, title, true); panel(14, 612, 508, 96);
  let xr = 508; buttons.forEach(([label, o], i) => { const w = 100; if (i > 0 && window.PROTO) o = { off: true }; // PROTO: the Kindle prototype greys every button that does nothing yet
    if (i === 0) button(32, 636, w, 48, label, o); else { button(xr - w, 636, w, 48, label, o || {}); xr -= w + 16; } }); // first on the left, the rest from the right
  return top;
}

function stateMark(s, cx, cy) { // 1 working: a wristwatch, the Mac's own "busy" sign. 0 waiting for him: a question mark. 2 done: a tick.
  if (s === 1) { rect(cx - 2, cy - 7, 5, 15, 1); rect(cx - 5, cy - 4, 11, 9, 1); rect(cx - 4, cy - 3, 9, 7, 0); rect(cx, cy - 2, 1, 3, 1); rect(cx, cy, 3, 1, 1); }
  else if (s === 0) text('?', cx, cy + 5, { align: 'center' });
  else path([[cx - 5, cy], [cx - 2, cy + 4], [cx + 5, cy - 5]], false, 1, 2);
}
