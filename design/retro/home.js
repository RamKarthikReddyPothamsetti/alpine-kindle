// Home: a dashboard made of panels. To add something later, add one panel() block and give it a place in the layout.
// All words and numbers here are samples.
function scene(ox, oy, w, h, T = 'afternoon') { clip(ox, oy, w, h, () => { // T: morning, afternoon, evening or night. Only the view outside changes.
  // Rules of this picture: big calm areas get a tone, small parts are only black or white, everything has a black outline.
  const L = p => p.map(([x, y]) => [ox + x, oy + y]), R = (x, y, ww, hh, v) => rect(ox + x, oy + y, ww, hh, v), S = (p, f, o, t) => shape(L(p), f, o, t), B = (x, y, ww, hh) => box(ox + x, oy + y, ww, hh), cl = (a, b, c) => Math.max(b, Math.min(c, a));
  const FLOOR = 128, SH = P.g50, DARK = P.g75;
  R(0, 0, w, FLOOR, tone((x, y) => 0.17 + 0.26 * cl((x - ox - 140) / 190, 0, 1)));   // wall, a little darker away from the window
  R(0, FLOOR, w, h - FLOOR, 0); R(0, FLOOR, w, 1, 1);                                   // desk: plain white
  // window: the view outside follows the time of day
  R(18, 10, 120, 112, 1); R(20, 12, 116, 108, 0); R(26, 18, 104, 96, 1);
  const night = T === 'night', gy = y => (y - oy - 19);
  clip(ox + 27, oy + 19, 102, 94, () => {
    if (T === 'morning') {          // pale sky, the sun coming up behind the roofs, with rays
      R(27, 19, 102, 94, tone((x, y) => 0.32 * cl(1 - gy(y) / 30, 0, 1)));
      for (const [cx, cy, rx, ry] of [[58, 33, 12, 3], [66, 30, 7, 4], [112, 37, 9, 3]]) oval(ox + cx, oy + cy, rx, ry, 0);
      for (let a = -170; a <= -10; a += 20) { const c = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180); line(ox + 37 + c * 14, oy + 92 + s * 14, ox + 37 + c * 20, oy + 92 + s * 20); }
      oval(ox + 37, oy + 92, 10, 10, 0); ring(ox + 37, oy + 92, 10, 10);
    } else if (T === 'afternoon') { // bright sky with clouds
      R(27, 19, 102, 94, tone((x, y) => 0.5 * cl(1 - gy(y) / 40, 0, 1)));
      for (const [cx, cy, rx, ry] of [[58, 37, 14, 4], [66, 33, 8, 5], [50, 35, 7, 3], [106, 50, 10, 3], [100, 47, 6, 4]]) oval(ox + cx, oy + cy, rx, ry, 0);
    } else if (T === 'evening') {   // sunset: dark bands that thin out towards the horizon, and a big low sun
      R(27, 19, 102, 94, 0); let yb = 19; [[9, 1], [7, 1], [6, 2], [5, 2], [4, 3], [3, 3], [2, 4], [2, 5], [1, 6], [1, 7]].forEach(([t, g]) => { R(27, yb, 102, t, 1); yb += t + g; });
      oval(ox + 47, oy + 84, 13, 13, 0); ring(ox + 47, oy + 84, 13, 13); R(36, 80, 23, 1, 1); R(35, 84, 25, 1, 1); R(36, 88, 23, 1, 1);
    } else {                        // night: black sky, stars, a thin moon
      R(27, 19, 102, 94, 1);
      for (const [x, y, big] of [[34, 27, 0], [47, 40, 1], [58, 24, 0], [68, 49, 0], [39, 58, 0], [53, 71, 0], [87, 28, 0], [96, 56, 1], [121, 24, 0], [124, 62, 0], [88, 74, 0], [112, 80, 0], [31, 80, 0], [66, 33, 0]]) { R(x, y, 1, 1, 0); if (big) { R(x - 1, y, 3, 1, 0); R(x, y - 1, 1, 3, 0); } }
      oval(ox + 106, oy + 40, 9, 9, 0); oval(ox + 110, oy + 37, 8, 8, 1);
    }
    // the roofs and the tower: black shapes by day, white outlines on the black sky at night
    const block = (x, y, ww, hh) => { R(x, y, ww, hh, 1); if (night) { R(x, y, ww, 1, 0); R(x, y, 1, hh, 0); R(x + ww - 1, y, 1, hh, 0); } };
    for (const [x, ww, hh] of [[27, 14, 15], [52, 10, 11], [41, 11, 26], [81, 48, 6], [86, 9, 10]]) block(x, 113 - hh, ww, hh);
    block(63, 80, 8, 33); S([[61, 80], [67, 70], [73, 80]], 1, night ? 0 : 1); R(66, 64, 1, 7, night ? 0 : 1);
    const lit = { morning: [[44, 97], [30, 102], [66, 86]], afternoon: [[44, 91], [48, 91], [44, 97], [48, 97], [44, 103], [48, 103], [30, 102], [35, 102], [66, 86]], evening: [[44, 91], [48, 97], [44, 103], [30, 102], [35, 102], [66, 86], [55, 105], [88, 106]], night: [[44, 91], [48, 91], [48, 97], [44, 103], [30, 102], [35, 106], [66, 86], [66, 94], [55, 105], [88, 106], [92, 106], [104, 109], [120, 109]] }[T];
    for (const [x, y] of lit) R(x, y, 2, 3, 0);
  });
  R(74, 19, 7, 94, 1); R(75, 19, 5, 94, 0); R(27, 61, 102, 7, 1); R(27, 62, 102, 5, 0); R(75, 62, 5, 5, 0);        // bars
  R(12, 120, 132, 7, 0); B(12, 120, 132, 7); R(14, 127, 128, 1, 1);
  // plant on the sill: a black shape against the day sky, lit by the room at night
  for (const [tx, ty, bw] of [[94, 94, 3], [99, 82, 4], [107, 74, 4], [115, 72, 4], [122, 80, 4], [127, 92, 3], [111, 86, 4]]) S([[111, 110], [(111 + tx) / 2 - bw, (110 + ty) / 2], [tx, ty], [(111 + tx) / 2 + bw, (110 + ty) / 2]], night ? 0 : 1, 1);
  S([[101, 107], [122, 107], [119, 120], [104, 120]], 0); R(101, 106, 22, 3, 1);
  // wall calendar
  R(274, 21, 42, 50, 1); R(271, 18, 42, 50, 0); B(271, 18, 42, 50); R(271, 18, 42, 13, 1); text('DEC', ox + 292, oy + 28, { align: 'center', v: 0, size: 10 }); text('18', ox + 292, oy + 59, { align: 'center', size: 24 }); R(291, 14, 2, 5, 1);
  // shadows, all falling to the right
  S([[228, 131], [242, 123], [298, 137], [286, 145], [242, 139]], SH, null);
  S([[316, 131], [322, 127], [336, 131], [329, 136]], SH, null);
  S([[300, 188], [307, 183], [324, 188], [317, 193]], SH, null);
  S([[244, 168], [244, 176], [256, 181], [254, 171]], SH, null); S([[272, 163], [272, 167], [279, 170], [278, 165]], SH, null);
  S([[51, 190], [104, 180], [114, 185], [61, 195]], SH, null);
  // the old computer
  S([[228, 44], [242, 36], [242, 123], [228, 131]], DARK); S([[158, 44], [172, 36], [242, 36], [228, 44]], 0);
  R(158, 44, 70, 87, 0); B(158, 44, 70, 87); R(158, 122, 70, 1, 1);
  rrect(ox + 165, oy + 51, 56, 44, 5, 1, 1); rrect(ox + 168, oy + 54, 50, 38, 4, 0, 0); rrect(ox + 169, oy + 55, 48, 36, 3, 1, 1);
  text('KTHK', ox + 193, oy + 75, { align: 'center', v: 0 }); R(175, 81, 6, 2, 0);
  R(198, 107, 22, 2, 1); R(205, 109, 8, 2, 1); R(166, 104, 6, 6, 1); R(168, 106, 2, 2, 0);
  for (let i = 0; i < 5; i++) R(166 + i * 4, 125, 2, 3, 1);
  // the Macintosh keyboard: a thick slab, keys sunk in a dark well, a coiled cord. And the boxy one-button mouse.
  path(L([[176, 131], [174, 134], [178, 136], [174, 138], [178, 140], [174, 142], [178, 144], [176, 146]]));
  S([[140, 146], [236, 146], [244, 168], [132, 168]], 0); S([[132, 168], [244, 168], [244, 175], [132, 175]], 0); R(132, 175, 113, 1, 1);
  S([[146, 149], [230, 149], [236, 166], [140, 166]], 1);
  for (let r = 0; r < 4; r++) { const yk = 150 + r * 4, xl = Math.round(147 - r * 1.5) + (r & 1 ? 2 : 0), xr = Math.round(229 + r * 1.5); if (r < 3) for (let x = xl; x + 4 <= xr; x += 5) R(x, yk, 4, 3, 0); else { for (let x = xl; x < 162; x += 5) R(x, yk, 4, 3, 0); R(166, yk, 45, 3, 0); for (let x = 214; x + 4 <= xr; x += 5) R(x, yk, 4, 3, 0); } }
  path(L([[258, 150], [257, 145], [251, 141], [241, 137], [233, 134]]));
  S([[250, 150], [266, 150], [272, 163], [254, 163]], 0); S([[254, 163], [272, 163], [272, 167], [254, 167]], 1); path(L([[252, 155], [268, 155]])); path(L([[259, 150], [260, 155]]));
  // three books at the back, seen from the same side as the computer
  S([[316, 96], [322, 92], [322, 127], [316, 131]], DARK); S([[272, 96], [278, 92], [322, 92], [316, 96]], 0);
  R(272, 119, 44, 12, 1); R(280, 121, 2, 8, 0); R(284, 121, 2, 8, 0); R(306, 122, 6, 6, 0);
  R(272, 107, 44, 12, 0); B(272, 107, 44, 13); R(280, 111, 16, 1, 1); R(280, 114, 10, 1, 1);
  R(272, 96, 44, 11, 0); B(272, 96, 44, 12); R(272, 96, 8, 11, 1); R(300, 99, 10, 1, 1); R(300, 102, 10, 1, 1);
  // mug with steam, in front
  R(280, 164, 20, 24, 0); B(280, 164, 20, 24); oval(ox + 290, oy + 164, 9, 2, 1); R(283, 168, 2, 16, 1);
  path(L([[300, 169], [305, 169], [307, 172], [307, 178], [305, 181], [300, 181]]), false, 1, 2);
  path(L([[286, 158], [288, 155], [285, 152], [287, 149]])); path(L([[294, 157], [296, 154], [293, 151]]));
  // the Kindle, lying on the desk
  S([[50, 186], [104, 176], [104, 180], [51, 190]], 1);
  S([[36, 160], [88, 152], [104, 176], [50, 186]], 0, 1); S([[43, 162], [86, 155], [97, 173], [53, 181]], 0, 1);
  for (let i = 0; i < 4; i++) path(L([[48 + i * 2.5, 166 + i * 4], [(i === 3 ? 70 : 83) + i * 2.6, 160 + i * 4]]));
}); }

const ICONS = {
  Books(x, y) { rect(x + 3, y + 5, 10, 31, 0); box(x + 3, y + 5, 10, 31); rect(x + 3, y + 10, 10, 2, 1); rect(x + 3, y + 29, 10, 2, 1); rect(x + 13, y + 9, 8, 27, 1); rect(x + 15, y + 13, 4, 2, 0); rect(x + 15, y + 30, 4, 2, 0); shape([[x + 25, y + 6], [x + 35, y + 3], [x + 42, y + 33], [x + 32, y + 36]], 0); line(x + 27, y + 12, x + 36, y + 9); line(x + 32, y + 30, x + 41, y + 27); rect(x, y + 36, 44, 2, 1); },
  Terminal(x, y) { rrect(x + 2, y + 2, 40, 30, 4, 0, 1); rrect(x + 5, y + 5, 34, 22, 3, 1, 1); path([[x + 10, y + 10], [x + 15, y + 14], [x + 10, y + 18]], false, 0, 2); rect(x + 19, y + 18, 9, 2, 0); rect(x + 30, y + 28, 6, 1, 1); rect(x + 12, y + 32, 20, 3, 1); rect(x + 6, y + 35, 32, 3, 0); box(x + 6, y + 35, 32, 3); },
  Settings(x, y) { rect(x + 2, y + 3, 40, 31, 0); box(x + 2, y + 3, 40, 31); rect(x + 2, y + 34, 40, 3, 1); ring(x + 13, y + 17, 7, 7); oval(x + 13, y + 17, 2, 2, 1); line(x + 13, y + 17, x + 17, y + 12, 1, 2); for (const [dx, dy] of [[-9, 0], [0, -9], [9, 0]]) rect(x + 13 + dx, y + 17 + dy, 1, 1, 1); for (const [sx, k] of [[28, 20], [36, 11]]) { rect(x + sx, y + 8, 1, 22, 1); rect(x + sx - 3, y + k, 7, 5, 1); rect(x + sx - 1, y + k + 2, 3, 1, 0); } },
  Lab(x, y) { shape([[x + 17, y + 3], [x + 27, y + 3], [x + 27, y + 14], [x + 39, y + 34], [x + 37, y + 37], [x + 7, y + 37], [x + 5, y + 34], [x + 17, y + 14]], 0); poly([[x + 12, y + 24], [x + 32, y + 24], [x + 38, y + 34], [x + 36, y + 36], [x + 8, y + 36], [x + 6, y + 34]], P.g50); rect(x + 14, y + 2, 16, 2, 1); ring(x + 20, y + 20, 2, 2); ring(x + 25, y + 15, 1, 1); rect(x + 12, y + 24, 20, 1, 1); },
  More(x, y) { shape([[x + 3, y + 12], [x + 6, y + 6], [x + 19, y + 6], [x + 22, y + 12]], 0); rect(x + 3, y + 12, 39, 23, 0); box(x + 3, y + 12, 39, 23); rect(x + 3, y + 35, 39, 2, 1); rect(x + 4, y + 16, 37, 1, 1); rect(x + 9, y + 8, 7, 1, 1); },
};

const TIMES = { morning: ['8:10', 'AM'], afternoon: ['3:42', 'PM'], evening: ['6:25', 'PM'], night: ['11:48', 'PM'] };
// layout: what sits beside the picture now that time, battery, Wi-Fi and the Mac link live in the top bar.
//   'roster'   the Table roster beside the picture, and the latest note across the full width
//   'calendar' a month calendar beside the picture; Table and the note stay side by side
const SEATS = [['Planner', 'working', 1], ['Builder', 'working', 1], ['Reviewer', 'waiting', 0], ['Tester', 'done', 2]];
const NOTE_TEXT = 'Letters fall, then land in a row. Try the softer shading on the picture. Ask Neon to speed up the page turn. Draw the keyboard before any code. Dark pages need a full flash when they come and go.';
function home(T = 'afternoon', layout = 'roster') {
  desk({ ...STATUS, time: TIMES[T][0] + ' ' + TIMES[T][1] });

  // the picture
  let y = panel(14, 32, 340, 218, 'Friday ' + T, true); scene(15, y, 338, 198, T);

  if (layout === 'calendar') { // December 2026: the 1st is a Tuesday; weeks start on Monday
    y = panel(366, 32, 156, 218, 'December');
    'MTWTFSS'.split('').forEach((d, i) => text(d, 378 + i * 21, y + 18, { align: 'center', font: BODY })); rect(367, y + 24, 154, 1, 1);
    for (let d = 1; d <= 31; d++) { const k = d, col = k % 7, row = (k / 7) | 0, cx = 378 + col * 21, cy = y + 34 + row * 31;
      if (d === 18) { rect(cx - 10, cy - 3, 21, 21, 1); text(String(d), cx, cy + 13, { align: 'center', v: 0 }); } else text(String(d), cx, cy + 13, { align: 'center', font: BODY }); }
  } else { // the Table roster
    y = panel(366, 32, 156, 218, 'Table');
    SEATS.forEach(([name, state, s], i) => { const yy = y + 2 + i * 39; if (i) dotted(374, yy, 140); stateMark(s, 383, yy + 20); text(name, 400, yy + 17); text(state, 400, yy + 32, { font: BODY }); });
    rect(367, y + 160, 154, 1, 1); text('1 waiting for you', 444, y + 180, { align: 'center', font: BODY });
  }

  // news
  y = panel(14, 264, 508, 164, 'News');
  const NEWS = [['E-paper panels that refresh four times faster reach hobby kits', 'Tech', '2 h'], ['Small open models now run a whole agent team on one laptop', 'AI', '5 h'], ['Spring fest dates are out, and registrations open next week', 'Campus', 'today']];
  NEWS.forEach(([head, kind, age], i) => { const yy = y + i * 48; if (i) dotted(24, yy, 488); shape([[30, yy + 13], [34, yy + 9], [38, yy + 13], [34, yy + 17]], 1); balance(head, 396).forEach((ln, k) => text(ln, 48, yy + 18 + k * 16)); text(kind, 512, yy + 18, { align: 'right' }); text(age, 512, yy + 34, { align: 'right', font: BODY }); });

  if (layout === 'calendar') {
  // table: the agents
  y = panel(14, 440, 248, 154, 'Table');
  SEATS.forEach(([name, state, s], i) => { const yy = y + 4 + i * 26; if (i) dotted(24, yy - 1, 228); stateMark(s, 31, yy + 12); text(name, 46, yy + 17); text(state, 252, yy + 17, { align: 'right', font: BODY }); });
  rect(15, y + 108, 246, 1, 1); text('2 working, 1 waiting for you', 24, y + 124, { font: BODY });

  // latest note
  y = panel(274, 440, 248, 154, 'Latest note');
  text('Kindle ideas', 286, y + 20); const NOTE = wrap('Letters fall, then land in a row. Try the softer shading on the picture. Ask Neon to speed up the page turn.', 224, 12, 4);
  NOTE.forEach((ln, i) => text(ln, 286, y + 42 + i * 17, { font: BODY }));
  rect(275, y + 108, 246, 1, 1); text('today, 2:10 PM', 512, y + 124, { align: 'right', font: BODY });

  } else { // the latest note, as a sheet of the notepad across the full width
    y = panel(14, 440, 508, 154, 'Latest note');
    text('Kindle ideas', 30, y + 22); text('today, 2:10 PM', 506, y + 22, { align: 'right', font: BODY }); rect(15, y + 31, 506, 1, 1);
    wrap(NOTE_TEXT, 470, 12, 4, BODY).forEach((ln, i) => { text(ln, 30, y + 53 + i * 24, { font: BODY }); dotted(30, y + 60 + i * 24, 476); });
  }

  // the shelf: the other apps. More opens the full list, so the shelf never fills up.
  panel(14, 606, 508, 102, 'Apps');
  ['Books', 'Terminal', 'Settings', 'Lab', 'More'].forEach((name, i) => { const cx = 14 + 51 + i * 101.5 | 0; ICONS[name](cx - 22, 632); text(name, cx, 692, { align: 'center' }); });
}
