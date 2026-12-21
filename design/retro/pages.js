// The pages behind Home's panels. All words and numbers are samples.

function news() {
  let y = page('News', 'Fri 18 Dec  3:42 PM', [['Home', { main: true }], ['Next'], ['Previous', { off: true }]]);
  text('Friday 18 December', 28, y + 20); text('page 1 of 3', 508, y + 20, { align: 'right', font: BODY }); rect(15, y + 30, 506, 1, 1); y += 31;
  const NEWS = [
    ['E-paper panels that refresh four times faster reach hobby kits', 'A new driver board brings video-rate updates to small e-ink screens, at the cost of some ghosting.', 'Tech', '2 h'],
    ['Small open models now run a whole agent team on one laptop', 'Planner, builder and reviewer share one model and take turns, which keeps memory use low.', 'AI', '5 h'],
    ['Spring fest dates are out, and registrations open next week', 'Three days in March. The club stalls and the night concerts return.', 'Campus', 'today'],
    ['Old Macintosh typefaces get a free, faithful revival', 'The originals were redrawn dot by dot from scans of 1984 screens.', 'Design', 'yesterday'],
    ['Why a reader battery lasts for weeks', 'E-ink only uses power when the page changes, so reading costs almost nothing.', 'Science', 'yesterday'],
  ];
  NEWS.forEach(([head, sub, kind, age], i) => { const yy = y + i * 103; if (i) dotted(24, yy, 488); shape([[30, yy + 19], [34, yy + 15], [38, yy + 19], [34, yy + 23]], 1);
    const hl = balance(head, 380); hl.forEach((ln, k) => text(ln, 48, yy + 24 + k * 16)); wrap(sub, 380, 12, 2, BODY).forEach((ln, k) => text(ln, 48, yy + 24 + hl.length * 16 + 6 + k * 16, { font: BODY }));
    text(kind, 508, yy + 24, { align: 'right' }); text(age, 508, yy + 40, { align: 'right', font: BODY }); });
}

function table() {
  let y = page('Table', 'Fri 18 Dec  3:42 PM', [['Home', { main: true }], ['Refresh']]);
  const SEATS = [['Planner', 1, 'Splitting the page-turn work into steps', '12 min'], ['Builder', 1, 'Writing the fast refresh for dark pages', '8 min'], ['Reviewer', 0, 'Has a question for you', '3 min'], ['Tester', 2, 'All 14 checks passed', '1 h']];
  // the table, seen from above: one seat per agent
  clip(15, y, 506, 180, () => {
    rect(15, y, 506, 180, tone(0.2)); const cx = 268, cy = y + 90;
    oval(cx + 7, cy + 9, 118, 46, tone(0.55)); oval(cx, cy, 118, 46, 0); ring(cx, cy, 118, 46); ring(cx, cy, 112, 41);
    ring(cx, cy, 9, 5); oval(cx, cy, 3, 2, 1);                                                                   // a bowl in the middle
    [[-62, -1], [62, -1], [-62, 1], [62, 1]].forEach(([dx, side], i) => { const [name, s] = SEATS[i], sx = cx + dx, chairY = cy + side * 60;
      rrect(sx - 18, chairY - 11, 36, 22, 4, 0, 1); rrect(sx - 21, chairY + side * 14 - 3, 42, 7, 3, 1, 1);   // chair, its back on the outside
      ring(sx, cy + side * 24, 11, 7); if (s === 1) oval(sx, cy + side * 24, 7, 4, 1); else if (s === 2) path([[sx - 4, cy + side * 24], [sx - 1, cy + side * 24 + 3], [sx + 4, cy + side * 24 - 3]], false, 1, 1);   // plate: full, empty or cleared
      const tw = measure(name), tx = sx + (dx < 0 ? -34 - tw : 34), ty = chairY + 5; rect(tx - 5, ty - 13, tw + 10, 19, 0); box(tx - 5, ty - 13, tw + 10, 19); text(name, tx, ty); });
  });
  rect(15, y + 180, 506, 1, 1); y += 181;
  SEATS.forEach(([name, s, task, age], i) => { const yy = y + i * 58; if (i) dotted(24, yy, 488); stateMark(s, 34, yy + 21); text(name, 52, yy + 26); text(task, 52, yy + 44, { font: BODY }); text(['waiting', 'working', 'done'][s], 508, yy + 26, { align: 'right' }); text(age, 508, yy + 44, { align: 'right', font: BODY }); });
  y += 232; rect(15, y, 506, 1, 1);
  // what needs him
  box(28, y + 16, 44, 44); box(30, y + 18, 40, 40); text('?', 50, y + 50, { size: 28, align: 'center' });
  text('Reviewer is waiting for you', 88, y + 30); wrap('The white wipe removes the bleeding but adds 0.2 s to each page. Keep it for every page, or only for dark pages?', 410, 12, 3, BODY).forEach((ln, k) => text(ln, 88, y + 50 + k * 16, { font: BODY }));
  text('Answer on the Mac.', 508, y + 112, { align: 'right', font: BODY });
}

function note() {
  let y = page('Notes', 'Fri 18 Dec  3:42 PM', [['Home', { main: true }], ['Next'], ['Previous', { off: true }], ['All notes']]);
  for (let x = 34; x < 510; x += 20) { rect(x, y + 6, 6, 6, 1); rect(x + 2, y, 2, 9, 0); rect(x + 1, y, 1, 8, 1); rect(x + 4, y, 1, 8, 1); }   // the pad's binding
  rect(15, y + 14, 506, 1, 1); y += 15;
  text('Kindle ideas', 30, y + 34, { size: 18 }); text('Fri 18 Dec, 2:10 PM', 506, y + 34, { align: 'right', font: BODY }); rect(15, y + 48, 506, 1, 1); rect(15, y + 50, 506, 1, 1);
  const LINES = ['Letters fall, then land in a row.', 'Try the softer shading on the picture.', 'Ask Neon to speed up the page turn.', '', '#Home', '-News, Table and the latest note', '-Easy to add more panels later', '', '#Later', '-A sleeping screen that stays dark', '-A dark mode switch', '-Notes from the Mac, one way first'];
  for (let i = 0; i < 14; i++) { const yy = y + 84 + i * 28, ln = LINES[i] || ''; dotted(30, yy + 7, 476);
    if (ln[0] === '#') text(ln.slice(1), 32, yy); else if (ln[0] === '-') { rect(36, yy - 6, 4, 4, 1); text(ln.slice(1), 50, yy, { font: BODY, size: 14 }); } else text(ln, 32, yy, { font: BODY, size: 14 }); }
  text('note 1 of 12', 506, 584, { align: 'right', font: BODY });
}
