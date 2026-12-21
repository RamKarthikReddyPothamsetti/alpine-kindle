// The icons of Home v3 and of the More window: 60 x 52 dots each, drawn by hand on the grid. x, y is the top left corner.
// One hand for all: one-dot outlines, solid black for weight, a black foot or shadow at the bottom right, the Mac's
// patterns only where something is in shade or is paint. The old 44 x 38 set stays in home.js.
const ICONS3 = {
  Notes(x, y) { // a spiral notepad with writing on it, and a pencil lying across the corner
    const L = p => p.map(([i, j]) => [x + i, y + j]);
    rect(x + 6, y + 8, 43, 44, 1); rect(x + 4, y + 6, 43, 44, 0); box(x + 4, y + 6, 43, 44);
    rect(x + 4, y + 14, 43, 1, 1);
    for (let i = 0; i < 8; i++) { const X = x + 7 + i * 5; rect(X, y + 1, 3, 10, 1); rect(X + 1, y + 2, 1, 7, 0); }
    for (const [ly, ...ws] of [[20, 9, 5, 12], [26, 5, 14, 8], [32, 11, 7], [38, 6, 9], [44, 8]]) { let X = x + 9; for (const w of ws) { rect(X, y + ly, w, 1, 1); X += w + 3; } }
    shape(L([[25, 48], [28, 36], [37, 45]]), 0); poly(L([[25, 49], [26, 44], [30, 47]]), 1);
    shape(L([[28, 36], [48, 16], [57, 25], [37, 45]]), 0); poly(L([[34, 42], [54, 22], [57, 25], [37, 45]]), 1); path(L([[31, 39], [51, 19]]));
    shape(L([[48, 16], [51, 13], [60, 22], [57, 25]]), 0); path(L([[50, 15], [58, 23]]));
    shape(L([[51, 13], [53, 11], [57, 13], [60, 17], [60, 22]]), 1);
  },
  dt(x, y) { // the dining table: three ladder-back chairs behind a black round table, four white plates on it, each with its fork and knife
    for (const c of [11, 30, 49]) { const X = x + c; rect(X - 7, y, 15, 3, 1); rect(X - 7, y, 2, 24, 1); rect(X + 6, y, 2, 24, 1); rect(X - 5, y + 7, 11, 2, 1); rect(X - 5, y + 13, 11, 2, 1); }
    for (const [lx, t] of [[5, 52], [52, 52], [19, 48], [38, 48]]) rect(x + lx, y + 32, 3, t - 32, 1);
    oval(x + 30, y + 32, 29, 11, 1); oval(x + 30, y + 29, 29, 11, 0); oval(x + 30, y + 28, 29, 11, 1);
    for (const [c, r] of [[30, 21], [13, 28], [47, 28], [30, 34]]) { const X = x + c, Y = y + r; oval(X, Y, 6, 3, 0); oval(X, Y, 3, 1, P.g50); rect(X - 8, Y - 2, 1, 5, 0); rect(X + 8, Y - 2, 1, 5, 0); } // plate, fork and knife
  },
  News(x, y) { // a folded newspaper: the name in white on black, a photo, columns of text
    rect(x + 14, y + 6, 42, 46, 1); rect(x + 12, y + 4, 42, 46, 0); box(x + 12, y + 4, 42, 46); for (let j = 10; j < 46; j += 4) rect(x + 49, y + j, 4, 1, 1); // the page behind
    rect(x + 4, y, 44, 49, 0); box(x + 4, y, 44, 49); rect(x + 48, y + 2, 1, 47, 1);
    rect(x + 7, y + 3, 38, 13, 1); text('News', x + 26, y + 14, { align: 'center', v: 0 });
    rect(x + 7, y + 18, 38, 1, 1);
    rect(x + 7, y + 21, 18, 14, 0); for (const j of [31, 33]) rect(x + 8, y + j, 16, 1, 1); poly([[x + 15, y + 22], [x + 15, y + 29], [x + 22, y + 29]], 1); poly([[x + 13, y + 24], [x + 13, y + 29], [x + 10, y + 29]], 1); poly([[x + 9, y + 30], [x + 23, y + 30], [x + 21, y + 33], [x + 11, y + 33]], 1); box(x + 7, y + 21, 18, 14); // the photo: a sailing boat
    for (let j = 0; j < 9; j++) rect(x + 28, y + 21 + j * 3, j === 8 ? 10 : 17, 1, 1);
    for (let j = 0; j < 4; j++) rect(x + 7, y + 36 + j * 3, j === 3 ? 11 : 18, 1, 1);
  },
  Books(x, y) { // a shelf: a white, a black and a grey book, and one leaning on them
    const L = p => p.map(([i, j]) => [x + i, y + j]);
    rect(x + 2, y + 4, 14, 45, 0); box(x + 2, y + 4, 14, 45); rect(x + 2, y + 9, 14, 3, 1); rect(x + 2, y + 41, 14, 3, 1); for (let j = 17; j < 37; j += 3) rect(x + 7, y + j, 4, 2, 1);
    rect(x + 16, y + 11, 10, 38, 1); rect(x + 18, y + 15, 6, 11, 0); rect(x + 20, y + 17, 2, 7, 1); rect(x + 18, y + 43, 6, 1, 0); rect(x + 18, y + 40, 6, 1, 0);
    rect(x + 26, y + 7, 11, 42, P.g50); box(x + 26, y + 7, 11, 42); rect(x + 29, y + 13, 5, 15, 0); box(x + 29, y + 13, 5, 15);
    shape(L([[38, 10], [48, 6], [59, 45], [49, 49]]), 0); poly(L([[40, 17], [50, 13], [51, 16], [41, 20]]), 1); poly(L([[47, 41], [57, 37], [58, 40], [48, 44]]), 1); path(L([[46, 23], [50, 35]]), false, 1, 2);
    rect(x, y + 49, 60, 3, 1);
  },
  Web(x, y) { // a desk globe: Africa, Europe and Asia, in its half ring on a foot
    const cx = x + 27, cy = y + 22, r = 18, L = p => p.map(([i, j]) => [cx + i, cy + j]);
    for (let j = -26; j <= 26; j++) for (let i = -26; i <= 26; i++) { const d = Math.hypot(i, j), a = Math.atan2(j, i) * 180 / Math.PI; if (d >= 20.6 && d < 23.4 && a >= -78 && a <= 90) px(cx + i, cy + j, 1); }
    rect(cx - 1, y + 43, 4, 5, 1); poly([[cx - 10, y + 52], [cx - 7, y + 48], [cx + 12, y + 48], [cx + 15, y + 52]], 1);
    oval(cx, cy, r, r, 0);
    const land = (X, Y) => (X - cx) * (X - cx) + (Y - cy) * (Y - cy) <= r * r ? 1 : null;
    for (const p of [[[-15, -2], [-11, -6], [-5, -6], [-2, -4], [1, 1], [4, 1], [1, 6], [-1, 11], [-4, 15], [-7, 13], [-8, 5], [-13, 4]], [[-13, -8], [-11, -12], [-8, -13], [-6, -17], [-2, -17], [-3, -13], [0, -12], [-3, -9], [-5, -10], [-9, -8]],
      [[0, -11], [3, -19], [14, -19], [22, -8], [15, -2], [12, 3], [10, 0], [8, 0], [7, 5], [5, 2], [3, -1], [2, -3], [-1, -5], [-1, -8]], [[8, 9], [13, 7], [14, 10], [10, 13]]]) poly(L(p), land);
    ring(cx, cy, r, r); rect(cx - 1, cy + r, 3, 4, 1); rect(cx + 3, cy - r - 3, 3, 4, 1);
  },
  Terminal(x, y) { // a desk monitor with a prompt
    rrect(x + 3, y, 54, 41, 5, 0, 1); rect(x + 57, y + 5, 1, 32, 1); rect(x + 8, y + 41, 45, 1, 1);
    rrect(x + 7, y + 4, 46, 30, 4, 1, 1);
    path([[x + 14, y + 11], [x + 20, y + 16], [x + 14, y + 21]], false, 0, 3); rect(x + 25, y + 20, 11, 3, 0);
    for (const [lx, w] of [[13, 6], [21, 12], [35, 4]]) rect(x + lx, y + 28, w, 1, 0);
    rect(x + 44, y + 37, 6, 2, 1); for (let i = 0; i < 5; i++) rect(x + 10 + i * 3, y + 36, 1, 3, 1);
    rect(x + 20, y + 41, 21, 5, 1); rect(x + 10, y + 46, 41, 5, 0); box(x + 10, y + 46, 41, 5); rect(x + 10, y + 50, 42, 2, 1);
  },
  Settings(x, y) { // a control panel: a dial and two sliders
    rect(x + 2, y + 3, 56, 45, 0); box(x + 2, y + 3, 56, 45); rect(x + 2, y + 47, 56, 5, 1); rect(x + 58, y + 5, 1, 47, 1);
    for (let a = -210; a <= 30; a += 40) { const c = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180); rect(x + 20 + Math.round(c * 14), y + 25 + Math.round(s * 14), 2, 2, 1); }
    oval(x + 20, y + 25, 10, 10, 1); oval(x + 20, y + 25, 8, 8, 0); oval(x + 20, y + 25, 6, 6, 1); line(x + 20, y + 25, x + 24, y + 19, 0, 2);
    for (const [sx, k] of [[38, 28], [49, 14]]) { rect(x + sx, y + 9, 2, 33, 1); rect(x + sx - 4, y + k, 10, 8, 1); rect(x + sx - 2, y + k + 3, 6, 2, 0); }
  },
  Sketch(x, y) { // a painter's palette; the paints are the Mac's own patterns. A brush lies over it
    const L = p => p.map(([i, j]) => [x + i, y + j]);
    oval(x + 28, y + 33, 27, 18, 1); oval(x + 27, y + 30, 27, 18, 1); oval(x + 27, y + 30, 26, 17, 0);
    for (const [c, r, v] of [[10, 30, 1], [15, 20, P.g50], [28, 18, P.g25], [17, 40, P.hatch2]]) { oval(x + c, y + r, 5, 4, v); ring(x + c, y + r, 5, 4); }
    oval(x + 42, y + 37, 5, 4, 1); oval(x + 42, y + 38, 4, 2, 0); ring(x + 42, y + 37, 5, 4); // the thumb hole, its far edge thick
    poly(L([[21, 40], [27, 25], [37, 34]]), 0); poly(L([[23, 38], [28, 27], [35, 33]]), 1);                       // the brush: hair,
    shape(L([[28, 26], [32, 22], [39, 29], [35, 33]]), 0); poly(L([[32, 21], [35, 18], [43, 25], [39, 29]]), 1);    // ferrule,
    poly(L([[35, 18], [55, 0], [60, 4], [42, 26]]), 1); path(L([[39, 18], [54, 4]]), false, 0);                     // black handle with a glint
  },
  More(x, y, open) { // a folder with papers in it, three dots on its front; open: its front flap leans forward
    const L = p => p.map(([i, j]) => [x + i, y + j]);
    shape(L([[3, 48], [3, 9], [6, 4], [23, 4], [26, 9], [55, 9], [55, 48]]), 0); rect(x + 8, y + 7, 13, 1, 1);
    rect(x + 30, y + 5, 20, 20, 0); box(x + 30, y + 5, 20, 20); for (const j of [9, 12]) rect(x + 34, y + j, 12, 1, 1);
    if (open) { rect(x + 8, y + 12, 38, 18, 0); box(x + 8, y + 12, 38, 18); for (const [j, w] of [[16, 26], [19, 30]]) rect(x + 12, y + j, w, 1, 1);
      shape(L([[3, 49], [11, 24], [60, 24], [54, 49]]), 0); rect(x + 3, y + 49, 53, 3, 1); for (const i of [23, 31, 39]) rect(x + i, y + 35, 4, 4, 1); return; }
    rect(x + 3, y + 15, 54, 34, 0); box(x + 3, y + 15, 54, 34); rect(x + 57, y + 17, 1, 33, 1); rect(x + 3, y + 49, 55, 3, 1); for (const i of [20, 28, 36]) rect(x + i, y + 30, 4, 4, 1);
  },
  Files(x, y) { // a filing cabinet, seen from the same side as the computer in the scene; the lower drawer is open a little
    const L = p => p.map(([i, j]) => [x + i, y + j]);
    shape(L([[8, 7], [18, 0], [52, 0], [42, 7]]), 0); shape(L([[42, 7], [52, 0], [52, 43], [42, 50]]), P.g75);
    rect(x + 8, y + 7, 35, 44, 0); box(x + 8, y + 7, 35, 44); rect(x + 8, y + 50, 35, 2, 1);
    for (const j of [10, 30]) { box(x + 11, y + j, 29, 18); rect(x + 12, y + j + 18, 29, 1, 1); rect(x + 40, y + j + 1, 1, 18, 1); box(x + 19, y + j + 3, 13, 6); rect(x + 22, y + j + 5, 7, 1, 1); rect(x + 18, y + j + 12, 15, 3, 1); rect(x + 20, y + j + 13, 11, 1, 0); }
  },
  AI(x, y) { // a tin toy robot
    oval(x + 30, y + 3, 3, 3, 1); rect(x + 29, y + 6, 3, 6, 1); rect(x + 24, y + 10, 13, 2, 1);
    rect(x + 6, y + 20, 5, 12, 1); rect(x + 50, y + 20, 5, 12, 1); rect(x + 3, y + 23, 3, 6, 1); rect(x + 55, y + 23, 3, 6, 1);
    rrect(x + 11, y + 12, 39, 30, 4, 0, 1); rect(x + 14, y + 42, 34, 1, 1); rect(x + 50, y + 15, 1, 24, 1);
    for (const c of [21, 39]) { oval(x + c, y + 23, 6, 6, 1); oval(x + c, y + 23, 4, 4, 0); oval(x + c, y + 23, 2, 2, 1); px(x + c - 1, y + 22, 0); }
    rect(x + 19, y + 33, 23, 6, 1); for (let i = 0; i < 5; i++) rect(x + 21 + i * 4, y + 34, 3, 4, 0);
    rect(x + 25, y + 43, 11, 3, 1); shape([[x + 12, y + 51], [x + 18, y + 46], [x + 42, y + 46], [x + 48, y + 51]], 0); rect(x + 12, y + 50, 37, 2, 1); for (const i of [24, 29, 34]) rect(x + i, y + 48, 2, 1, 1);
  },
  'Wi-Fi'(x, y) { // a little radio box with two lamps, its waves above
    for (let j = 0; j < 40; j++) for (let i = -30; i <= 30; i++) { const dy = 37 - j, d = Math.hypot(i, dy); if (Math.abs(i) <= dy * 1.03) for (const R of [11, 21, 31]) if (d >= R - 1.6 && d < R + 1.6) px(x + 30 + i, y + j + 1, 1); }
    oval(x + 30, y + 36, 3, 3, 1); rect(x + 29, y + 38, 3, 5, 1);
    rect(x + 8, y + 42, 44, 8, 0); box(x + 8, y + 42, 44, 8); rect(x + 8, y + 49, 45, 3, 1); rect(x + 52, y + 43, 1, 8, 1); rect(x + 12, y + 45, 3, 2, 1); rect(x + 17, y + 45, 3, 2, 1); for (let i = 0; i < 6; i++) rect(x + 34 + i * 3, y + 45, 1, 2, 1);
  },
  Inkwell(x, y) { // an ink bottle with a quill standing in it
    const L = p => p.map(([i, j]) => [x + i, y + j]);
    shape(L([[27, 20], [31, 9], [39, 2], [52, 0], [58, 1], [56, 8], [48, 16], [38, 20], [30, 22]]), 0); path(L([[21, 26], [56, 2]])); path(L([[22, 26], [40, 13]]), false, 1, 2);
    for (const [a, b, c, d] of [[34, 15, 37, 7], [39, 12, 43, 5], [44, 9, 49, 4], [36, 16, 45, 15], [42, 12, 51, 10]]) path(L([[a, b], [c, d]]));
    shape(L([[4, 34], [12, 28], [34, 28], [42, 34], [42, 48], [39, 51], [7, 51], [4, 48]]), 0); poly(L([[4, 37], [42, 37], [42, 49], [39, 52], [7, 52], [4, 49]]), 1);
    rect(x + 13, y + 22, 21, 7, 0); box(x + 13, y + 22, 21, 7); rect(x + 11, y + 21, 25, 3, 1);
    rect(x + 8, y + 40, 2, 7, 0); rect(x + 8, y + 49, 2, 1, 0); rect(x + 15, y + 39, 17, 9, 0); rect(x + 18, y + 42, 11, 1, 1); rect(x + 20, y + 45, 7, 1, 1);
  },
};
function iconSheet() { // all icons on one page, to judge the set (index.html?s=icons3)
  rect(0, 0, W, H, 0); Object.keys(ICONS3).forEach((n, i) => { const cx = 67 + (i & 3) * 134, y = 24 + (i >> 2) * 110; ICONS3[n](cx - 30, y); text(n, cx, y + 68, { align: 'center' }); });
  ICONS3.More(67 + 134 - 30, 24 + 330, true); text('More, open', 201, 24 + 330 + 68, { align: 'center' });
}
