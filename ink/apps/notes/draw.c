/* draw.c: what he sees of Notes, and where each thing is. Places and sizes are those of v1.0; all looks come from kit/. */
#include "notes.h"
#include "outside.h"
#include "who.h"
#include <stdio.h>
#include <string.h>

enum { SIGN_Y = 119, UNDO_X = 384, REDO_X = 474, MENU_SIZE = 34, MENU_PAD = 28 };
static const char *const item_name[ITEMS] = {[COPY] = "Copy", [CUT] = "Cut", [PASTE] = "Paste", [SHARE] = "Share", [ALL] = "Select all"};

/* ---- letters: the same width for finding a place and for drawing, one by one, so the cursor never stands inside a letter ---- */

static int put_letter(char out[5], uint32_t c) {
    int n = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
    static const uint8_t lead[5] = {0, 0, 0xC0, 0xE0, 0xF0};
    for (int i = n - 1; i > 0; i--, c >>= 6) out[i] = (char)(0x80 | (c & 63));
    out[0] = (char)(lead[n] | c), out[n] = 0;
    return n;
}
int letter_wide(void *me, uint32_t c) { /* me: the title is bold and larger */
    char s[5];
    if (c >= 0x300 && c < 0x370) return 0; /* an accent */
    if (c == '\t') return 4 * letter_wide(me, ' ');
    if (c < ' ') return 0;
    put_letter(s, c);
    return me ? kit_width(KIT_BOLD, TITLE_PX, s) : kit_width(KIT_PLAIN, TEXT_PX, s);
}
static void text_line(paper *p, const text *t, int a, int b, int x, int top) {
    int font = t->me ? KIT_BOLD : KIT_PLAIN, px = t->me ? TITLE_PX : TEXT_PX;
    char part[512], s[5];
    for (int n; a < b && x < p->w; a += n) {
        n = text_read(t, a, b, part, sizeof part);
        if (n < 1) return;
        for (const unsigned char *c = (const unsigned char *)part, *end = c + n; c < end;) {
            int k = *c < 0x80 ? 1 : *c >= 0xC2 && *c <= 0xDF ? 2 : (*c & 0xF0) == 0xE0 ? 3 : *c >= 0xF0 && *c <= 0xF4 ? 4 : 0;
            uint32_t v = k == 1 ? *c : k ? *c & (0x7Fu >> k) : 0xFFFD;
            for (int i = 1; i < k; i++) if (c + i >= end || (c[i] & 0xC0) != 0x80) k = 0, v = 0xFFFD; else v = v << 6 | (c[i] & 63);
            if ((k == 3 && (v < 0x800 || (v >= 0xD800 && v < 0xE000))) || (k == 4 && (v < 0x10000 || v > 0x10FFFF))) k = 0, v = 0xFFFD;
            if (v > ' ' && v != 0x7F) put_letter(s, v), kit_text(p, font, px, x, top, s, kit_now()->text);
            x += letter_wide(t->me, v), c += k ? k : 1;
        }
    }
}

/* ---- where things are ---- */

box notes_window(const notes *n) { int y = TOP + (n->line[0] ? LINE_H : 0); return (box){0, y, WIRE_W, (n->page == NOTE && n->keys ? WIRE_KEYS_TOP : WIRE_H) - y}; }
int body_top(const notes *n) { return PAD + text_rows(&n->title) * TITLE_ROW + TITLE_GAP; }
int notes_rows(const notes *n) {
    int h = notes_window(n).h, rows = n->page == NOTE ? body_top(n) + text_rows(&n->body) * TEXT_ROW + TAIL : LIST_PAD + n->many * KIT.row_two;
    return rows > h ? rows : h;
}
box cursor_box(notes *n) {
    int x, y;
    text_spot(n->on, n->on->cur, &x, &y);
    return n->on == &n->title ? (box){LEFT + x + 2, PAD + y + 5, 5, TITLE_ROW - 14} : (box){LEFT + x + 2, body_top(n) + y + 4, 4, TEXT_ROW - 6};
}
box signs_box(void) { return (box){UNDO_X - 40, SIGN_Y - 40, REDO_X - UNDO_X + 80, 80}; }
static box sign_box(int redo) { return (box){(redo ? REDO_X : UNDO_X) - 40, SIGN_Y - 40, 80, 80}; }
box row_box(const notes *n, int i) { (void)n; return (box){0, LIST_PAD + i * KIT.row_two, WIRE_W, KIT.row_two}; }
static box row_tool(int i, int delete) { return (box){delete ? 826 : 622, LIST_PAD + i * KIT.row_two + 44, 190, 90}; }

static kit_head head(const notes *n, char title[40]) {
    if (n->page == NOTE) return (kit_head){.title = "Note", .who = &who, .who_x = 560, .tool = {0, "Share", "Delete"}, .state = {0, CAN_SHARE ? KIT_FREE : KIT_NOT, KIT_FREE}};
    if (!n->choosing) return (kit_head){.title = "Notes", .who = &who, .who_x = 610, .tool = {0, 0, "+ New note"}};
    snprintf(title, 40, "%d chosen", n->count);
    return (kit_head){.title = title, .who = &who, .who_x = 560, .tool = {0, "Share", "Delete"}, .state = {0, CAN_SHARE && n->count ? KIT_FREE : KIT_NOT, n->count ? KIT_FREE : KIT_NOT}};
}
box tool_box(const notes *n, int tool) { char t[40]; kit_head h = head(n, t); return kit_header_box(&h, tool); }

static int item_wide(int item) { return (int)kit_hand_width(item_name[item], MENU_SIZE) + 2 * MENU_PAD; }
/* One line of words beside what is marked: below it, above it without room, and only if there is none at all over its beginning. */
void menu_place(notes *n, int rests) {
    text *t = n->on;
    int y0 = t == &n->title ? PAD : body_top(n), h = t->row_h, a = text_row_of(t, t->mark_a), b = text_row_of(t, t->mark_b > t->mark_a ? t->mark_b - 1 : t->mark_b), x0, x1, w = 20, top = n->a->place;
    int need = KIT.menu_row + 2 * KIT.menu_pad + KIT.menu_away;
    n->menu_h = top + notes_window(n).h;
    int last = y0 + (b + 1) * h, first = y0 + a * h, at = b;
    if (last + need + 12 > n->menu_h && first - need < top) at = (rests - y0) / h, at = at < a ? a : at > b ? b : at, first = y0 + at * h, last = first + h; /* more is marked than he sees */
    else if (last + need + 12 > n->menu_h) at = a;
    if (!text_row_mark(t, at, &x0, &x1)) { box c = cursor_box(n); x0 = c.x - LEFT, x1 = x0 + 4; }
    for (int i = 0; i < n->menu_n; i++) w += item_wide(n->menu[i]);
    n->menu_at = (kit_menu){.thing = {LEFT + x0, first, x1 - x0, last - first}, .n = 1, .w = w, .where = LEFT + (x0 + x1) / 2};
}
static paper menu_paper(const notes *n) { return (paper){0, WIRE_W, n->menu_h, WIRE_STRIDE, {0, 0, 0, 0}}; } /* for measuring */
static int menu_hit(const notes *n, int x, int row, box *dark) {
    paper p = menu_paper(n);
    box b = kit_menu_box(&p, &n->menu_at);
    if (!box_has(b, x, row)) return -1;
    for (int i = 0, l = b.x + 10, w; i < n->menu_n; i++, l += w) {
        w = item_wide(n->menu[i]);
        if (x >= l + w && i < n->menu_n - 1) continue;
        if (n->menu[i] == SHARE && !CAN_SHARE) return -2;
        *dark = (box){l + 4, b.y + 12, w - 8, b.h - 24};
        return i;
    }
    return -2;
}

int notes_hit(notes *n, int x, int y, int row, box *dark, int *which) {
    char title[40];
    paper page = {0, WIRE_W, WIRE_H, WIRE_STRIDE, {0, 0, 0, 0}};
    *dark = (box){0, 0, 0, 0}, *which = -1;
    if (n->asks) return (int[]){HIT_NONE, HIT_NO, HIT_YES}[1 + kit_ask_hit(&page, &(kit_ask){.thing = n->ask_at}, x, y, dark)];
    if (row < 0) {
        kit_head h = head(n, title);
        if (y >= TOP) return HIT_NONE;
        if (n->page == NOTE) for (int i = 0; i < 2; i++) if (box_has(sign_box(i), x, y)) { if (!(can_undo(n) >> i & 1)) return HIT_NONE; *dark = sign_box(i); return HIT_UNDO + i; }
        int part = kit_header_hit(&h, x, y, dark);
        return part < 0 ? HIT_NONE : HIT_BACK + part;
    }
    if (n->page == NOTE) {
        if (n->menu_n && (*which = menu_hit(n, x, row, dark)) != -1) return *which < 0 ? HIT_NONE : HIT_MENU;
        return HIT_WORDS;
    }
    int i = (row - LIST_PAD) / KIT.row_two;
    if (i >= n->many) return HIT_NONE;
    *which = i;
    if (i == n->swiped) {
        int tool = kit_nearest((box[]){row_tool(i, 0), row_tool(i, 1)}, 2, x, row);
        if (tool == 0 && !CAN_SHARE) return HIT_NONE;
        if (tool >= 0) { *dark = row_tool(i, tool); return HIT_SHARE + tool; }
    }
    *dark = row_box(n, i);
    return HIT_ROW;
}

/* ---- the header ---- */

static void undo_sign(paper *p, int redo, int can) {
    float x = redo ? REDO_X : UNDO_X, y = SIGN_Y, s = redo ? -1 : 1;
    kit_pen k = kit_take(p, 70 + (unsigned)redo);
    k.pale = !can;
    kit_line(&k, KIT_P({x + s * 4, y + 21}, {x + s * 21, y + 12}, {x + s * 19, y - 5}, {x + s * 2, y - 10}, {x - s * 20, y - 9}), 5, .8f, 1);
    kit_lines(&k, KIT_P({x - s * 8, y - 23}, {x - s * 22, y - 9}, {x - s * 7, y + 4}), 5, .8f, 1);
}
static void signs(const notes *n, paper *p) { int can = can_undo(n); for (int i = 0; i < 2; i++) undo_sign(p, i, can >> i & 1); }

/* ---- the list ---- */

static void when_words(char *out, size_t room, time_t t, time_t now) {
    struct tm a, b, c;
    time_t was = now - 86400;
    localtime_r(&t, &a), localtime_r(&now, &b), localtime_r(&was, &c);
    if (a.tm_year == b.tm_year && a.tm_yday == b.tm_yday) strftime(out, room, "today, %H:%M", &a);
    else if (a.tm_year == c.tm_year && a.tm_yday == c.tm_yday) snprintf(out, room, "yesterday");
    else strftime(out, room, "%-d %b", &a);
}
static void choose_mark(paper *p, int y, long from, int on) {
    float x = KIT.picture_x;
    kit_pen k = kit_take(p, 77);
    k.from = from;
    kit_shape(&k, KIT_P({x - 23, y - 22.f}, {x + 24, y - 23.f}, {x + 23, y + 23.f}, {x - 24, y + 22.f}), KIT.pen_hold, on);
    if (on) kit_lines(&k, KIT_P({x - 12, y + 1.f}, {x - 3, y + 11.f}, {x + 13, y - 11.f}), 5.5f, .8f, 0);
}
static void list_rows(const notes *n, paper *p, int from, int to) {
    static const uint8_t nothing[2];
    static const kit_pic no_pic = {0, 0, 0, 0, nothing}; /* moves the words aside: the place is for the mark */
    time_t now = time(0);
    if (!n->many) kit_empty(p, (box){0, 100 - from, WIRE_W, 300}, "No notes yet. Tap + New note to write one.", 0);
    for (int i = (from - LIST_PAD) / KIT.row_two; i < n->many && row_box(n, i).y < to; i++) {
        const note_item *t = &n->item[i];
        char when[40], title[180], line[180];
        int y = row_box(n, i).y - from, tools = i == n->swiped;
        when_words(when, sizeof when, (time_t)t->time, now);
        kit_row r = {.name = t->title[0] ? t->title : "Untitled", .second = t->line, .right = when, .last = i == n->many - 1, .pic = n->choosing ? &no_pic : 0};
        if (tools) kit_fit(KIT_BOLD, KIT.name_px, r.name, TOOLS_X - 74, title, sizeof title), kit_fit(KIT_PLAIN, KIT.second_px, r.second, TOOLS_X - 74, line, sizeof line), r.name = title, r.second = line, r.right = 0;
        kit_row_draw(p, y, from, &r);
        if (n->choosing) choose_mark(p, y + 86, from, n->chosen[i]);
        for (int k = 0; tools && k < 2; k++) { box b = row_tool(i, k); b.y -= from, kit_button(p, b, k ? "Delete" : "Share", k || CAN_SHARE ? KIT_FREE : KIT_NOT); }
    }
}

/* ---- a note ---- */

static void ruled(paper *p, int y) { box c = box_cut(p->clip, (box){0, 0, p->w, p->h}); if (y >= c.y && y < c.y + c.h) for (int x = LEFT; x < LEFT + WIDE; x += 6) kit_fill(p, (box){x, y, 1, 1}, kit_now()->text); }
static void text_rows_draw(text *t, paper *p, int y0, int from, int to) {
    for (int r = from > y0 ? (from - y0) / t->row_h : 0; r < text_rows(t) && y0 + r * t->row_h < to; r++) {
        int a, b, x0, x1, y = y0 + r * t->row_h - from;
        if (text_row_mark(t, r, &x0, &x1)) kit_mark(p, (box){LEFT + x0, y + 1, x1 - x0, t->row_h - 3});
        text_row(t, r, &a, &b), text_line(p, t, a, b, LEFT, y + (t->me ? 4 : 0));
    }
}
static void menu_draw(const notes *n, paper *p, int from) {
    paper q = *p; /* the same dots, counted in rows of the paper: so it is drawn whole, however the strips cut it */
    q.px = p->px - (ptrdiff_t)from * p->stride, q.h = n->menu_h, q.clip = p->clip, q.clip.y += from;
    if (n->menu_n) {
        kit_menu m = n->menu_at;
        box b = kit_menu_box(&q, &m), whole = q.clip;
        m.tool = (const char *const[]){""};
        if (b.y > m.thing.y) q.clip = box_cut(whole, (box){0, m.thing.y + m.thing.h, WIRE_W, WIRE_H}); /* without the ring: what is marked shows that already */
        else q.clip = box_cut(whole, (box){0, b.y - 20, WIRE_W, m.thing.y - b.y + 20});
        kit_menu_draw(&q, &m), q.clip = whole;
        kit_pen k = kit_take(&q, 650);
        for (int i = 0, x = b.x + 10; i < n->menu_n; i++) {
            int w = item_wide(n->menu[i]);
            k.pale = n->menu[i] == SHARE && !CAN_SHARE;
            kit_write(&k, item_name[n->menu[i]], x + w / 2.f, b.y + b.h / 2.f + MENU_SIZE * .4125f, MENU_SIZE, KIT_MIDDLE, 0, 1);
            k.pale = 0, x += w;
            if (i < n->menu_n - 1) kit_lines(&k, KIT_P({(float)x, b.y + 26.f}, {(float)x, b.y + b.h - 26.f}), KIT.pen_part, .8f, 1);
        }
    }
    if (n->word[0]) kit_words(&q, n->word, n->word_at.x + n->word_at.w / 2, n->word_at.y + n->word_at.h / 2);
}
static void note_rows(notes *n, paper *p, int from, int to) {
    int y0 = body_top(n), up = kit_above(KIT_PLAIN, TEXT_PX);
    kit_bare(p, (box){0, 0, p->w, p->h}, from);
    if (from < y0) {
        text_rows_draw(&n->title, p, PAD, from, to);
        if (!n->title.len) kit_text(p, KIT_BOLD, TITLE_PX, LEFT, PAD + 4 - from, "Title", kit_now()->hint);
    }
    text_rows_draw(&n->body, p, y0, from, to);
    for (int r = from > y0 ? (from - y0) / TEXT_ROW : 0; y0 + r * TEXT_ROW < to; r++) ruled(p, y0 + r * TEXT_ROW + up + 14 - from);
    if (!n->body.frozen && n->on->mark_a == n->on->mark_b) { box c = cursor_box(n); c.y -= from, kit_fill(p, c, kit_now()->text); }
    menu_draw(n, p, from);
}

/* ---- both ---- */

static void paint(notes *n, paper *p, int from, int to) { if (n->page == NOTE) note_rows(n, p, from, to); else list_rows(n, p, from, to); }
void notes_strip(ink_app *a, paper *p, int from, int to) { paint(a->me, p, from, to); }
void notes_draw(ink_app *a, paper *p, box part) {
    notes *n = a->me;
    char title[40];
    box w = notes_window(n);
    if (part.y < TOP) {
        kit_head h = head(n, title);
        box s = signs_box();
        int few = part.x >= s.x && part.y >= s.y && part.x + part.w <= s.x + s.w && part.y + part.h <= s.y + s.h; /* only the two signs: the rest of the header is not worked out for that */
        if (!few) kit_header(p, &h);
        if (n->page == NOTE) signs(n, p);
    }
    if (n->line[0] && part.y < w.y && part.y + part.h > TOP) kit_bare(p, (box){0, TOP, WIRE_W, LINE_H}, 0), kit_text(p, KIT_BOLD, 30, LEFT, TOP + 10, n->line, kit_now()->text);
    if (!n->flat) return;
    paper q = {p->px + (ptrdiff_t)w.y * p->stride, p->w, w.h, p->stride, box_cut(p->clip, w)};
    q.clip.y -= w.y;
    if (!box_empty(q.clip)) kit_ground(&q, q.clip, a->place), paint(n, &q, a->place, a->place + w.h);
    kit_ask_draw(p, &(kit_ask){.thing = n->ask_at});
    if (n->flat == 1) ink_timer(a, 1); /* as soon as this page is with Ink, the paper can go (notes.c) */
}
