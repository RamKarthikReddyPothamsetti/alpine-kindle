/* highlightui.h: marking passages in Books. After the half-second hold
 * on a word, a drag stretches the selection to the word under the finger.
 * When the finger lifts a small hand-drawn menu opens right beside the
 * selection: Dictionary for one word (left out for a passage), Highlight
 * and Send to Mac. A tap elsewhere closes menu and selection. Highlights
 * are shaded grey on the page, with a dot after those that have a note.
 * Highlights in the menu lists them, to go to one, edit its note or delete
 * it, and exports every book's to Inkwell Clippings.txt in documents.
 * Part of books.c: include it there after look_up(). It uses the open
 * book (bk), the page's words, pick() and the book's state path. */
#ifndef HIGHLIGHTUI_H
#define HIGHLIGHTUI_H

#include "share.h"

#define CLIPPINGS DOCS "/Inkwell Clippings.txt"

static page_tokens page_toks;

static void notes_load(void) {
    char p[600];
    state_path_ext(bk.path, ".notes", p, sizeof p);
    hl_load(p);
}

static void notes_save(void) {
    char p[600];
    mkdir(STATE_DIR, 0755);
    state_path_ext(bk.path, ".notes", p, sizeof p);
    if (hl_save(p, bk.title, bk.author)) toast("The highlights could not be saved.");
}

static int in_sel(selection s, int k) { return k >= s.first && k <= s.last; }

/* Shows now in place of was: only the words that change are inverted and
 * refreshed. */
static void show_selection(selection was, selection now) {
    int empty = was.last < was.first;
    int lo = empty || now.first < was.first ? now.first : was.first, hi = empty || now.last > was.last ? now.last : was.last;
    rect u = {0, 0, 0, 0};
    int line = -1;
    for (int k = lo; k <= hi; k++) { /* one update a line, not one a word: fewer, and the display does them side by side */
        if (in_sel(was, k) == in_sel(now, k)) continue;
        rect r = words.w[k].r;
        invert(r.x, r.y, r.w, r.h);
        if (words.w[k].line == line) {
            int x1 = u.x + u.w > r.x + r.w ? u.x + u.w : r.x + r.w, y1 = u.y + u.h > r.y + r.h ? u.y + u.h : r.y + r.h;
            u.x = u.x < r.x ? u.x : r.x, u.y = u.y < r.y ? u.y : r.y, u.w = x1 - u.x, u.h = y1 - u.y;
        } else {
            if (line >= 0) refresh(u.x, u.y, u.w, u.h, WF_A2, 0, 0);
            u = r, line = words.w[k].line;
        }
    }
    if (line >= 0) refresh(u.x, u.y, u.w, u.h, WF_A2, 0, 0);
}

/* The finger rests on word anchor, which turns black, and a drag stretches
 * the selection from it to the word under the finger. Returns when the
 * finger lifts: 1 when it went to another word on the way, 0 when it
 * stayed on the first. */
static int drag_selection(int anchor, selection *out) {
    const selection a = word_selection(&words, anchor);
    selection s = a;
    int stretched = 0;
    show_selection((selection){0, -1}, s);
    int old_moves = want_moves;
    want_moves = 1;
    event e, kept = {EV_NONE, 0, 0, 0, 0};
    int places = 0, old = 0;
    long long slowest = 0;
    for (;;) {
        if (kept.type != EV_NONE) e = kept, kept.type = EV_NONE;
        else e = input_wait(-1);
        if (e.type == EV_TAP) break;
        if (e.type == EV_POWER) { sleep_now(); continue; }
        if (e.type != EV_MOVE) continue;
        while (input_has_waiting()) { /* only the finger's newest place counts: older ones would trail behind it */
            event n = input_wait(0);
            if (n.type == EV_MOVE) { e = n, old++; continue; }
            if (n.type != EV_NONE) kept = n;
            break;
        }
        int j = word_at(&words, e.x, e.y);
        if (j < 0) continue;
        selection b = word_selection(&words, j), now = {a.first < b.first ? a.first : b.first, a.last > b.last ? a.last : b.last};
        stretched |= b.first != a.first;
        long long t = kb_now_ms();
        show_selection(s, now);
        t = kb_now_ms() - t;
        if (t > slowest) slowest = t;
        places++;
        s = now;
    }
    want_moves = old_moves;
    fprintf(stderr, "books: selection, %d places, %d older ones skipped, slowest step %lld ms\n", places, old, slowest);
    *out = s;
    return stretched;
}

/* Shades the highlights on the page grey, with the gaps between words on
 * a line, and puts a dot after one that has a note. */
static void paint_highlights(void) {
    int near = 0;
    for (int i = 0; i < nhls && !near; i++) near = hl_near(&hls[i], bk.page, bk.pages);
    if (!near) return;
    load_words(bk.page);
    tokens_build(&words, &page_toks);
    for (int i = 0; i < nhls; i++) {
        selection s;
        if (!hl_find(&page_toks, words.n, &hls[i], bk.page, bk.pages, &s)) continue;
        for (int k = s.first; k <= s.last; k++) {
            rect r = words.w[k].r;
            if (k < s.last && words.w[k + 1].line == words.w[k].line && words.w[k + 1].r.x > r.x) r.w = words.w[k + 1].r.x - r.x;
            for (int y = r.y < 0 ? 0 : r.y; y < r.y + r.h && y < VIEW_H; y++)
                for (int x = r.x < 0 ? 0 : r.x; x < r.x + r.w && x < W; x++) fb[y * PITCH + x] = fb[y * PITCH + x] * 3 / 4;
        }
        rect last = words.w[s.last].r;
        if (hls[i].note[0]) disc(last.x + last.w + 6, last.y + 4, 6, BLACK);
    }
}

/* Asks for a note, starting from note. 1 when one was typed. */
static int ask_note(char *note) {
    return text_entry("Note", "Type a note for this passage.", note, HL_NOTE, 0);
}

/* Sends the passage to the Mac (share.h). A toast says how it went. */
static void share_passage(const char *text) {
    char from[64];
    snprintf(from, sizeof from, "page %d", bk.page + 1);
    int rc = share_text("Books", bk.title, from, text);
    draw_page();
    flip();
    toast(share_toast(rc));
    poll(0, 0, 1200);
}

/* Dots behind the words of a selected passage, and a line by hand under each line. */
static void draw_passage_selection(selection s) {
    if (s.first < 0 || s.last >= words.n) return;
    for (int k = s.first; k <= s.last;) {
        int line = words.w[k].line, a = k, b = k;
        while (b + 1 <= s.last && words.w[b + 1].line == line) b++;
        rect r0 = words.w[a].r;
        int x0 = r0.x, x1 = r0.x + r0.w, y0 = r0.y, y1 = r0.y + r0.h;
        for (int j = a + 1; j <= b; j++) {
            rect r = words.w[j].r;
            if (r.x < x0) x0 = r.x;
            if (r.x + r.w > x1) x1 = r.x + r.w;
            if (r.y < y0) y0 = r.y;
            if (r.y + r.h > y1) y1 = r.y + r.h;
        }
        for (int y = y0 < 0 ? 0 : y0; y < y1 && y < VIEW_H; y++)
            if (y % 4 == 0)
                for (int x = x0 - 6 < 0 ? 0 : x0 - 6; x < x1 + 6 && x < W; x++)
                    if (x % 4 == (y >> 2) % 2 * 2) fb[(size_t)y * PITCH + x] = BLACK;
        hand_on(), pen_seed((unsigned)(660 + line));
        pen_line(PEN_P({x0 - 4.f, (float)y1 + 3.f}, {(x0 + x1) / 2.f, (float)y1 + 5.f}, {x1 + 4.f, (float)y1 + 2.f}), 4.5f, 1.3f, 1);
        k = b + 1;
    }
}

/* The selection s, whose text is text, is on the page. When the finger lifts
 * a small hand-drawn menu opens right beside it: above it where there is
 * room, else below, never at the bottom of the screen. Dictionary is there
 * only for one word. A tap elsewhere closes menu and selection. */
static void word_menu(selection s, const char *text) {
    enum { WM_DICT, WM_HL, WM_SEND };
    const char *labels[3];
    int act[3], n = 0;
    int one = s.first == s.last || (s.last == s.first + 1 && hyphen_break(&words, s.first));
    if (one) { labels[n] = "Dictionary"; act[n++] = WM_DICT; }
    labels[n] = "Highlight"; act[n++] = WM_HL;
    labels[n] = "Send to Mac"; act[n++] = WM_SEND;
    int left = W, right = 0, top = VIEW_H, bottom = 0;
    for (int k = s.first; k <= s.last && k < words.n; k++) {
        rect r = words.w[k].r;
        if (r.x < left) left = r.x;
        if (r.x + r.w > right) right = r.x + r.w;
        if (r.y < top) top = r.y < 0 ? 0 : r.y;
        if (r.y + r.h > bottom) bottom = r.y + r.h;
    }
    const int bh = 84, pointer = 20, away = 16;
    int cw[3], bw = 0;
    for (int i = 0; i < n; i++) {
        cw[i] = hand_width(labels[i], 2.2f) + 52;
        if (cw[i] < 190) cw[i] = 190;
        bw += cw[i];
    }
    if (bw > W - 48) bw = W - 48;
    int bx = (left + right) / 2 - bw / 2;
    if (bx < 24) bx = 24;
    if (bx + bw > W - 24) bx = W - 24 - bw;
    int tipx = (left + right) / 2;
    if (tipx < bx + 50) tipx = bx + 50;
    if (tipx > bx + bw - 50) tipx = bx + bw - 50;
    int above = 1, by;
    int up_y = top - away - pointer - bh, down_y = bottom + away + pointer;
    if (up_y >= 8) by = up_y;
    else if (down_y + bh <= VIEW_H - 8) { above = 0; by = down_y; }
    else { above = 1; by = 8; } /* no room on either side: never docked at the bottom of the screen */
    rect b[3];
    int cx = bx;
    for (int i = 0; i < n; i++) {
        int wi = cw[i];
        if (wi > bw - (cx - bx)) wi = bw - (cx - bx);
        b[i] = (rect){cx, by, wi, bh};
        cx += wi;
    }
    if (n > 0) b[n - 1].w = bx + bw - b[n - 1].x;

    draw_page();
    hand_paper = 0;
    draw_passage_selection(s);
    fill(bx - 12, by - 12, bw + 24, bh + 24, WHITE);
    hand_on(), pen_seed(640);
    float x = bx, y = by, w = bw, h = bh, e = 22, where = (float)tipx;
    if (above)
        pen_shape(PEN_P({x, y + 2}, {x + w, y}, {x + w - 2, y + h}, {where + e, y + h - 1}, {where, y + h + pointer}, {where - e, y + h - 1}, {x + 2, y + h - 1}), 6, 0);
    else
        pen_shape(PEN_P({x + 2, y}, {where - e, y + 1}, {where, y - pointer}, {where + e, y + 1}, {x + w, y}, {x + w - 2, y + h}, {x + 2, y + h - 1}), 6, 0);
    for (int i = 0; i < n; i++) {
        rect col = b[i];
        if (i) {
            hand_on(), pen_seed((unsigned)(670 + i));
            pen_line(PEN_P({(float)col.x, y + 16.f}, {(float)col.x + 1.f, y + h - 16.f}), 3, 1.3f, 1);
        }
        char fit[96];
        hand_fit(labels[i], 2.4f, col.w - 24, fit, sizeof fit);
        hand_write(fit, col.x + col.w / 2, by + 56, 2.4f, 1, 1);
    }
    refresh(0, 0, W, H, WF_GC16, 0, 0);
    int chosen = -1;
    for (;;) {
        event ev = input_wait(-1);
        if (ev.type == EV_POWER) { sleep_now(); continue; }
        if (ev.type == EV_DOWN) { for (int i = 0; i < n; i++) if (hit(b[i], ev.x, ev.y)) press_on(b[i]); continue; }
        if (ev.type != EV_TAP) continue;
        if (gest_nav(&ev) == 1) { press_forget(); break; }
        if (gest_moved(&ev)) { press_off(); continue; }
        for (int i = 0; i < n; i++) if (hit(b[i], ev.x, ev.y)) chosen = act[i];
        break;
    }
    press_forget();
    if (chosen == WM_DICT) { draw_page(); look_up(text, words.w[s.last].r.y > VIEW_H / 2, 1); return; }
    if (chosen == WM_SEND) { share_passage(text); return; }
    if (chosen == WM_HL) {
        if (scroll_mode) { draw_page(); flip(); toast("Highlights are off in scroll mode."); return; }
        double pos = page_pos(bk.page, bk.pages, s.first, words.n);
        if (hl_add(pos, text, "") < 0) toast("This book has as many highlights as it can keep.");
        else notes_save();
    }
    draw_page();
    flip();
}

/* ---- the list ------------------------------------------------------------------ */

static int wrap_y;
static void wrap_line(const char *line, int n, void *ctx) {
    char t[400];
    font *f = ctx;
    if (wrap_y > H - 70) return;
    snprintf(t, sizeof t, "%.*s", n, line);
    text(f, 36, MARGIN, wrap_y, t, BLACK);
    wrap_y += 52;
}

/* One highlight, with its note, and Go to, Note and Delete; Delete opens the
 * remove box beside its button. Returns 1 for Go to, 0 for Back or once it is
 * deleted. */
static int highlight_screen(int i) {
    const int bw = (1016 - MARGIN - 40) / 3;
    const rect go_b = {MARGIN, 170, bw, 84}, note_b = {MARGIN + bw + 20, 170, bw, 84}, del_b = {MARGIN + 2 * (bw + 20), 170, bw, 84};
    for (;;) {
        header("Highlight");
        pill(go_b, "Go to", 0);
        pill(note_b, hls[i].note[0] ? "Edit note" : "Add note", 0);
        pill(del_b, "Delete", 0);
        wrap_y = 286;
        text_wrap(&f_ui, 36, hls[i].text, W - 2 * MARGIN, wrap_line, &f_ui);
        if (hls[i].note[0]) {
            wrap_y += 26;
            hand_rule(56, W - 56, wrap_y, 2.6f);
            wrap_y += 36;
            text_wrap(&f_ui, 34, hls[i].note, W - 2 * MARGIN, wrap_line, &f_ui);
        }
        flip();
        for (int redraw = 0; !redraw;) {
            event e = input_wait(-1);
            if (e.type == EV_POWER) { sleep_now(); continue; }
            const rect *bs[] = {&back_btn, &go_b, &note_b, &del_b};
            if (e.type == EV_DOWN) { for (int k = 0; k < 4; k++) if (hit(*bs[k], e.x, e.y)) press_on(*bs[k]); continue; }
            if (e.type != EV_TAP) continue;
            if (gest_nav(&e) == 1) { press_forget(); return 0; }
            if (gest_moved(&e)) { press_off(); continue; }
            if (hit(back_btn, e.x, e.y)) { press_forget(); return 0; }
            if (hit(go_b, e.x, e.y)) { press_forget(); return 1; }
            if (hit(note_b, e.x, e.y)) {
                press_forget();
                char note[HL_NOTE];
                snprintf(note, sizeof note, "%s", hls[i].note);
                if (ask_note(note)) { snprintf(hls[i].note, sizeof hls[i].note, "%s", note); hl_clean(hls[i].note); notes_save(); }
                redraw = 1;
            } else if (hit(del_b, e.x, e.y)) {
                press_off();
                if (remove_box(del_b, 0)) { hl_delete(i); notes_save(); return 0; }
            } else press_off();
        }
    }
}

/* The page highlight i is on now: its saved place, and for a book that
 * reflows, the nearest page around it where its words are. */
static int highlight_page(int i) {
    int est = (int)clampd(hls[i].pos * bk.pages, 0.0, bk.pages > 0 ? bk.pages - 1 : 0), at = est, reach = (int)hl_reach(bk.pages);
    if (bk.reflow) toast("Finding the highlight...");
    for (int d = 0, found = 0; bk.reflow && d <= 2 * reach && !found; d++) {
        selection s;
        int page = est + (d % 2 ? (d + 1) / 2 : -d / 2); /* est, est + 1, est - 1, est + 2, ... */
        if (page < 0 || page >= bk.pages) continue;
        load_words(page);
        tokens_build(&words, &page_toks);
        found = hl_find(&page_toks, words.n, &hls[i], page, bk.pages, &s);
        if (found) at = page;
    }
    return at < 0 ? 0 : at >= bk.pages ? bk.pages - 1 : at;
}

/* The book's highlights, after a row that exports every book's. Returns
 * the page to go to, or -1. */
static void highlight_delete(int i) { hl_delete(i); notes_save(); }

static int show_highlights(void) {
    static item it[HL_MAX];
    for (;;) {
        int n = 0;
        for (int i = 0; i < nhls; i++, n++) {
            it[n] = (item){"", "", i, 1};
            snprintf(it[n].label, sizeof it[n].label, "%s", hls[i].text);
            snprintf(it[n].sub, sizeof it[n].sub, "%spage %d", hls[i].note[0] ? "note  " : "",
                     (int)clampd(hls[i].pos * bk.pages, 0.0, bk.pages > 0 ? bk.pages - 1 : 0) + 1);
        }
        int k = pick("Highlights", it, n, "No highlights yet. Hold a word, drag over a passage and lift.", NULL, LIST_Y,
                     nhls ? "Export to Inkwell Clippings.txt" : NULL, "Are you sure?", highlight_delete);
        if (k == -3) continue;
        if (k == -1) return -1;
        if (k == -2) {
            toast(clippings_export(STATE_DIR, CLIPPINGS) ? "The export failed." : "Saved as Inkwell Clippings.txt in documents.");
            poll(0, 0, 2000);
        } else if (highlight_screen(it[k].value)) {
            return highlight_page(it[k].value);
        }
    }
}

#endif
