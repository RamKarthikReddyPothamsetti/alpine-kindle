// Home v3 (SPEC.md 5.1): the top bar; one big picture (real rows 40..795); a 3 x 3 grid of icons with names on plain paper
// under a double rule (real rows 796..1447). The only live information is in the top bar.
// The picture is a slot: any 1-bit picture of 1072 x 756 real dots fits (PIC=file.png ./render3.sh ...). The desk scene is our own.
// More opens as a folder window in the place of the picture (more3); the grid below stays and keeps working.
const SLOT = { y: 20, h: 378 };                                                       // in grid dots
const GRID3 = { x: [89, 268, 447], y: [421, 529, 636], iw: 60, ih: 52, label: 67 };   // icon centres, icon tops, where the name's baseline is below the top
const HOME3_APPS = ['Notes', 'dt', 'News', 'Books', 'Web', 'Terminal', 'Settings', 'Sketch', 'More'], MORE3_APPS = ['Files', 'AI', 'Wi-Fi', 'Inkwell'];

// The desk scene (536 x 378). Its coordinates start 12 dots above the slot: the wall's top row is y = 12. T: morning, afternoon, evening or night; only the view changes.
// Rules as in scene(): big calm areas get a tone, small parts are only black or white, everything has a black outline.
function scene3(ox, oy, T = 'afternoon') { const w = 536, h = SLOT.h + 12; clip(ox, oy, w, SLOT.h, () => { oy -= 12;
  const L = p => p.map(([x, y]) => [ox + x, oy + y]), R = (x, y, ww, hh, v) => rect(ox + x, oy + y, ww, hh, v), S = (p, f, o, t) => shape(L(p), f, o, t), B = (x, y, ww, hh) => box(ox + x, oy + y, ww, hh), cl = (a, b, c) => Math.max(b, Math.min(c, a));
  const FLOOR = 282, SH = P.g50, DARK = P.g75, night = T === 'night';
  R(0, 0, w, FLOOR, tone((x, y) => 0.15 + 0.28 * cl((x - ox - 240) / 280, 0, 1)));          // wall, darker away from the window
  R(0, FLOOR, w, h - FLOOR, 0); R(0, FLOOR, w, 1, 1);                                           // desk top: plain white

  // ---- window: frame, then the view (it follows the time of day), then the bars
  R(30, 22, 196, 232, 1); R(32, 24, 192, 228, 0); R(40, 32, 176, 212, 1);
  const VX = 41, VY = 33, VW = 174, VH = 210, BASE = VY + VH, gy = y => y - oy - VY;
  clip(ox + VX, oy + VY, VW, VH, () => {
    if (T === 'morning') {          // pale sky, the sun coming up behind the roofs, with rays
      R(VX, VY, VW, VH, tone((x, y) => 0.34 * cl(1 - gy(y) / 80, 0, 1)));
      for (const [cx, cy, rx, ry] of [[92, 62, 20, 5], [104, 57, 11, 6], [84, 60, 9, 4], [178, 80, 14, 4], [170, 77, 8, 5]]) oval(ox + cx, oy + cy, rx, ry, 0);
      const sx = 56, sy = 197; for (let a = -170; a <= -10; a += 20) { const c = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180); line(ox + sx + c * 20, oy + sy + s * 20, ox + sx + c * 29, oy + sy + s * 29, 1, 2); }
      oval(ox + sx, oy + sy, 14, 14, 0); ring(ox + sx, oy + sy, 14, 14);
    } else if (T === 'afternoon') { // bright sky with clouds
      R(VX, VY, VW, VH, tone((x, y) => 0.52 * cl(1 - gy(y) / 120, 0, 1)));
      for (const [cx, cy, rx, ry] of [[92, 66, 22, 6], [104, 60, 13, 8], [80, 63, 11, 5], [176, 88, 16, 5], [166, 84, 9, 6], [62, 140, 9, 3], [176, 150, 8, 3]]) oval(ox + cx, oy + cy, rx, ry, 0);
    } else if (T === 'evening') {   // sunset: dark bands that thin out towards the horizon, and a big low sun with stripes
      R(VX, VY, VW, VH, 0); let yb = VY; [[16, 2], [13, 2], [11, 3], [9, 4], [8, 5], [6, 6], [5, 7], [4, 8], [3, 10], [2, 11], [2, 13], [1, 16]].forEach(([t, g]) => { R(VX, yb, VW, t, 1); yb += t + g; });
      const sx = 58, sy = 170; oval(ox + sx, oy + sy, 20, 20, 0); ring(ox + sx, oy + sy, 20, 20);
      for (const [dy, t] of [[-4, 1], [2, 2], [8, 2], [14, 3]]) R(sx - 19, sy + dy, 39, t, 1);
    } else {                        // night: black sky, stars, a thin moon
      R(VX, VY, VW, VH, 1);
      for (const [x, y, big] of [[52, 46, 0], [74, 70, 1], [96, 42, 0], [112, 88, 0], [60, 104, 0], [88, 136, 0], [150, 48, 0], [166, 104, 1], [204, 44, 0], [208, 118, 0], [146, 140, 0], [200, 158, 0], [50, 160, 0], [112, 58, 0], [140, 74, 0], [184, 62, 0], [60, 182, 0]]) { R(x, y, 1, 1, 0); if (big) { R(x - 1, y, 3, 1, 0); R(x, y - 1, 1, 3, 0); } }
      oval(ox + 180, oy + 70, 14, 14, 0); oval(ox + 187, oy + 65, 13, 13, 1);
    }
    // the roofs and the tower: black shapes by day, white outlines on the black sky at night
    const fg = night ? 0 : 1, edge = pts => S(pts, 1, fg);
    const block = (x, y, ww, hh) => { R(x, y, ww, hh, 1); if (night) { R(x, y, ww, 1, 0); R(x, y, 1, hh, 0); R(x + ww - 1, y, 1, hh, 0); } };
    const gable = (x, ww, hh, peak) => { block(x, BASE - hh, ww, hh); edge([[x - 1, BASE - hh], [x + (ww >> 1), BASE - hh - peak], [x + ww, BASE - hh]]); };
    block(41, BASE - 44, 30, 44); block(47, BASE - 52, 5, 9);                                   // flat block with a chimney
    block(87, BASE - 90, 4, 20); gable(71, 24, 66, 14);                                         // tall house, gable, chimney
    block(132, BASE - 16, 83, 16); gable(146, 22, 32, 10); block(170, BASE - 24, 26, 24); gable(196, 20, 38, 10);
    block(100, BASE - 122, 16, 122); edge([[97, BASE - 122], [108, BASE - 150], [119, BASE - 122]]); R(108, BASE - 166, 1, 17, fg); // the tower
    oval(ox + 108, oy + BASE - 104, 5, 5, 1 - fg); ring(ox + 108, oy + BASE - 104, 5, 5, fg); R(108, BASE - 107, 1, 3, fg); R(108, BASE - 104, 3, 1, fg); // its clock face
    const lit = { morning: [[78, 190], [92, 210], [50, 214], [154, 226], [106, 178]], afternoon: [[78, 190], [86, 190], [78, 202], [86, 202], [78, 214], [86, 214], [50, 214], [58, 214], [154, 226], [176, 230], [106, 178]],
      evening: [[78, 190], [86, 202], [78, 214], [50, 214], [58, 224], [106, 178], [154, 226], [176, 230], [202, 216]], night: [[78, 190], [86, 190], [86, 202], [78, 214], [50, 214], [58, 224], [106, 178], [106, 194], [154, 226], [160, 232], [176, 230], [184, 230], [202, 216], [208, 228], [138, 234]] }[T];
    for (const [x, y] of lit) R(x, y, 3, 5, 0);
  });
  R(124, 32, 9, 212, 1); R(125, 32, 7, 212, 0); R(40, 118, 176, 9, 1); R(40, 119, 176, 7, 0); R(125, 119, 7, 7, 0);   // bars
  R(22, 252, 212, 10, 0); B(22, 252, 212, 10); R(24, 262, 208, 1, 1); R(26, 263, 204, 1, P.g50);                       // sill
  // plant on the sill: a black shape against the day sky, lit by the room at night
  const px0 = 190, py0 = 236;
  for (const [tx, ty, bw] of [[160, 200, 4], [164, 176, 5], [174, 156, 5], [190, 144, 5], [205, 152, 5], [214, 172, 5], [220, 198, 4], [186, 170, 5]]) S([[px0, py0], [(px0 + tx) / 2 - bw, (py0 + ty) / 2], [tx, ty], [(px0 + tx) / 2 + bw, (py0 + ty) / 2]], night ? 0 : 1, 1);
  S([[176, 232], [204, 232], [200, 252], [180, 252]], 0); R(176, 231, 28, 4, 1); R(184, 239, 2, 10, 1);

  // ---- wall calendar on a nail: a seaside picture on top, the month as a grid of dots (no date to go stale)
  const cx0 = 411, cy0 = 54;
  R(cx0 + 3, cy0 + 3, 62, 86, 1); R(cx0, cy0, 62, 86, 0); B(cx0, cy0, 62, 86); R(cx0 + 30, cy0 - 7, 2, 8, 1); line(ox + cx0 + 8, oy + cy0, ox + cx0 + 30, oy + cy0 - 6); line(ox + cx0 + 54, oy + cy0, ox + cx0 + 32, oy + cy0 - 6);
  R(cx0 + 5, cy0 + 5, 52, 24, tone(0.3)); R(cx0 + 5, cy0 + 29, 52, 10, P.rows); oval(ox + cx0 + 42, oy + cy0 + 17, 5, 5, 0); ring(ox + cx0 + 42, oy + cy0 + 17, 5, 5);
  S([[cx0 + 20, cy0 + 11], [cx0 + 20, cy0 + 30], [cx0 + 31, cy0 + 30]], 0); R(cx0 + 20, cy0 + 11, 1, 20, 1);
  S([[cx0 + 12, cy0 + 31], [cx0 + 33, cy0 + 31], [cx0 + 29, cy0 + 35], [cx0 + 16, cy0 + 35]], 1); B(cx0 + 5, cy0 + 5, 52, 34);
  for (let r = 0; r < 5; r++) for (let c = 0; c < 7; c++) if (!(r === 0 && c < 2) && !(r === 4 && c > 4)) R(cx0 + 7 + c * 7, cy0 + 48 + r * 7, 3, 3, P.g50);
  R(cx0 + 5, cy0 + 43, 52, 1, 1);

  // ---- shadows, all falling to the right
  S([[375, 283], [424, 283], [452, 290], [436, 298], [392, 293]], SH, null);                 // the Mac's
  S([[470, 283], [508, 283], [516, 286], [504, 291], [478, 289]], SH, null);                             // the books'
  S([[494, 360], [504, 352], [528, 360], [518, 368]], SH, null);                             // the mug's
  S([[397, 320], [397, 347], [412, 352], [410, 326]], SH, null); S([[449, 322], [449, 340], [460, 344], [458, 326]], SH, null); // keyboard's, mouse's
  S([[86, 372], [176, 354], [192, 362], [102, 380]], SH, null);                              // the Kindle's

  // ---- the old computer: front, side in shade, top in light
  S([[374, 140], [396, 126], [396, 270], [374, 282]], DARK); S([[262, 140], [284, 126], [396, 126], [374, 140]], 0);
  R(262, 140, 112, 142, 0); B(262, 140, 112, 142); R(262, 268, 112, 1, 1);
  rrect(ox + 273, oy + 151, 90, 72, 8, 1, 1); rrect(ox + 277, oy + 155, 82, 64, 6, 0, 0); rrect(ox + 279, oy + 157, 78, 60, 5, 1, 1);
  text('KTHK', ox + 318, oy + 192, { align: 'center', v: 0, size: 18 }); R(290, 200, 9, 3, 0);
  R(320, 242, 38, 3, 1); R(332, 245, 14, 3, 1); R(274, 238, 10, 10, 1); R(277, 241, 4, 4, 0);
  for (let i = 0; i < 6; i++) R(276 + i * 6, 273, 3, 5, 1);

  // ---- three books at the back right, seen from the same side as the computer
  S([[474, 218], [482, 212], [482, 274], [474, 282]], DARK); S([[402, 218], [410, 212], [482, 212], [474, 218]], 0);
  R(402, 262, 72, 20, 1); R(414, 265, 3, 14, 0); R(420, 265, 3, 14, 0); R(456, 266, 10, 10, 0);
  R(402, 240, 72, 22, 0); B(402, 240, 72, 23); R(414, 247, 28, 2, 1); R(414, 252, 18, 2, 1); R(460, 240, 2, 22, 1);
  R(402, 218, 72, 22, 0); B(402, 218, 72, 23); R(402, 218, 12, 22, 1); R(434, 224, 18, 2, 1); R(434, 229, 18, 2, 1);

  // ---- the Macintosh keyboard: a thick slab, keys sunk in a dark well, a coiled cord; the boxy one-button mouse
  path(L([[300, 282], [297, 286], [303, 289], [297, 292], [303, 295], [297, 298], [303, 301], [300, 305]]));
  S([[236, 304], [384, 304], [396, 336], [224, 336]], 0); S([[224, 336], [396, 336], [396, 347], [224, 347]], 0); R(224, 347, 173, 1, 1);
  S([[245, 308], [375, 308], [385, 333], [235, 333]], 1);
  for (let r = 0; r < 5; r++) { const yk = 309 + r * 5, sl = (yk + 2 - 308) * 10 / 25, xl = Math.round(246 - sl) + (r & 1 ? 3 : 0), xr = Math.round(374 + sl);
    if (r < 4) for (let x = xl; x + 6 <= xr; x += 8) R(x, yk, 6, 4, 0);
    else { for (let x = xl; x < 268; x += 8) R(x, yk, 6, 4, 0); R(274, yk, 70, 4, 0); for (let x = 350; x + 6 <= xr; x += 8) R(x, yk, 6, 4, 0); } }
  path(L([[426, 312], [425, 304], [418, 296], [404, 290], [394, 285]]));
  S([[414, 312], [440, 312], [448, 334], [420, 334]], 0); S([[420, 334], [448, 334], [448, 340], [420, 340]], 1); path(L([[417, 320], [443, 320]])); path(L([[427, 312], [429, 320]]));

  // ---- mug with steam, in front
  R(462, 318, 32, 40, 0); B(462, 318, 32, 40); oval(ox + 478, oy + 318, 15, 3, 1); R(467, 324, 3, 28, 1);
  path(L([[494, 326], [502, 326], [505, 331], [505, 342], [502, 347], [494, 347]]), false, 1, 3);
  path(L([[472, 310], [475, 305], [470, 300], [473, 294], [470, 289]])); path(L([[484, 309], [487, 304], [482, 299], [485, 293]]));

  // ---- the Kindle, lying on the desk, with a page of text
  S([[84, 368], [176, 350], [176, 356], [86, 374]], 1);
  S([[60, 326], [148, 312], [176, 350], [84, 368]], 0, 1); S([[72, 330], [144, 318], [164, 346], [88, 359]], 0, 1);
  for (let i = 0; i < 6; i++) path(L([[80 + i * 3.1, 334 + i * 4.2], [(i === 5 ? 118 : 138) + i * 3.1, (i === 5 ? 326.8 : 323) + i * 4.2]]));
}); }

function icon3(name, cx, y, open) { // an icon with its name. open: its window is on the screen, so the name is turned black, as in the Finder
  ICONS3[name](cx - (GRID3.iw >> 1), y, open); const w = measure(name); if (open) rect(cx - (w >> 1) - 4, y + GRID3.label - 12, w + 8, 16, 1); text(name, cx, y + GRID3.label, { align: 'center', v: open ? 0 : 1 });
}
function home3(T = 'afternoon', variant = 'a', more = false) { // variant: only 'a' is left (20 Dec 2026)
  desk({ ...STATUS, time: TIMES[T][0] + ' ' + TIMES[T][1] });
  if (more) more3(); else scene3(0, SLOT.y, T); // index.html pastes a real picture over the scene when one is given
  const top = SLOT.y + SLOT.h; rect(0, top, W, H - top, 0); rect(0, top, W, 2, 1); rect(0, top + 4, W, 1, 1);
  HOME3_APPS.forEach((name, i) => icon3(name, GRID3.x[i % 3], GRID3.y[i / 3 | 0], more && name === 'More'));
  for (const [cx, sx] of [[0, 1], [W - 1, -1]]) for (let j = 0; j < 5; j++) for (let i = 0; i < 5 - j; i++) if (i + j < [5, 3, 2, 1, 1][j]) px(cx + i * sx, H - 1 - j, 1); // the rounded corners at the bottom, as desk() draws them
}
function more3() { // the folder window, in the slot. Its columns stand over those of the grid. It closes with the close box, the title bar or a second tap on More
  clip(0, SLOT.y, W, SLOT.h, () => { rect(0, SLOT.y, W, SLOT.h, P.g50);
    const rows = Math.ceil(MORE3_APPS.length / 3), h = 19 + 22 + rows * 107 + 8, y0 = SLOT.y + ((SLOT.h - h) >> 1), y = panel(14, y0, 508, h, 'More', true);
    rect(23, y0 + 3, 13, 13, 0); box(24, y0 + 4, 11, 11);
    text(MORE3_APPS.length + ' items', 26, y + 14, { font: BODY }); rect(15, y + 19, 506, 1, 1); rect(15, y + 21, 506, 1, 1);
    MORE3_APPS.forEach((name, i) => icon3(name, GRID3.x[i % 3], y + 34 + (i / 3 | 0) * 107)); });
}
