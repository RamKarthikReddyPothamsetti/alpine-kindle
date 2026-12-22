/* draw.c: what he sees of Books, and where each thing is. Places and sizes are those of v1.0; all looks come from kit/. */
#include "books.h"
#include "who.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

enum { MENU_H = 376, LETTERS_TOP = 160, LETTERS_ROW = 110, CARD_PX = 30, CARD_LINE = 42, CARD_TEXT = 212 };
static const float darker[] = {1, 1.4f, 1.8f};
static const char *const darker_name[] = {"Normal", "Dark", "Darker"};
static paper page_size(const books *n) { box all = ink_all(n->a); return (paper){0, all.w, all.h, wire_stride(n->a->turned), {0, 0, 0, 0}}; } /* for measuring */

/* ---- a longer text in lines ---- */

/* Draws what fits between y and foot, and gives where the rest begins; 0: that was all. p 0: only measured. */
static int lines(paper *p, int px, box at, int row, const char *text, int from) {
    const char *t = text + from;
    for (int y = at.y; *t; y += row) {
        if (y + row > at.y + at.h) return (int)(t - text);
        char line[400];
        int end = (int)strcspn(t, "\n"), n = kit_count(KIT_PLAIN, px, t, at.w);
        if (n >= (int)sizeof line) n = sizeof line - 1;
        if (n >= end) n = end;
        else { int k = n; while (k > 0 && t[k] != ' ') k--; if (k) n = k; else while (n > 1 && ((unsigned char)t[n] & 0xC0) == 0x80) n--; }
        memcpy(line, t, (size_t)n), line[n] = 0;
        if (p) kit_text(p, KIT_PLAIN, px, at.x, y, line, kit_now()->text);
        for (t += n ? n : *t != '\n'; *t == ' '; t++) {}
        t += *t == '\n' && n == end;
    }
    return 0;
}

/* ---- where things are ---- */

box rows_window(const books *n) { int y = TOP + (n->line[0] ? LINE_H : 0); return (box){0, y, WIRE_W, WIRE_H - y}; }
box row_on_page(const books *n, int i) { return (box){34, i * KIT.row_two + 5 + rows_window(n).y - n->a->place, WIRE_W - 68, KIT.row_two - 18}; }
box ask_box(const books *n) { paper p = page_size(n); return kit_ask_changed(&p, &(kit_ask){.thing = n->thing}); }
box menu_box(const books *n) { paper p = page_size(n); return kit_menu_changed(&p, &n->menu); }
static box top_box(const books *n, int hit) { /* the tools of the menu at the top */
    int w = ink_all(n->a).w;
    switch (hit) {
    case HIT_BACK: return (box){16, 18, 120, 104};
    case HIT_DICTIONARY: return (box){w - 330, 18, 100, 104};
    case HIT_LETTERS: return (box){w - 226, 18, 100, 104};
    case HIT_RIBBON: return (box){w - 122, 18, 100, 104};
    default: return (box){52, 272, 240, 84}; /* HIT_MARKS */
    }
}
kit_slide slider(const books *n) { return (kit_slide){.at = {34, 134, ink_all(n->a).w - 68, 88}, .level = n->slides_to >= 0 ? n->slides_to : n->b.page, .levels = n->b.pages > 1 ? n->b.pages - 1 : 1}; }
static box step_box(int more) { return (box){more ? 880 : 540, LETTERS_TOP + 14, 110, 84}; }
static box card_box(const books *n) {
    box all = ink_all(n->a);
    int w = all.w - 48 < 1100 ? all.w - 48 : 1100, h = all.h * 45 / 100;
    return (box){(all.w - w) / 2, n->card_low ? all.h - h - 24 : 24, w, h};
}
static box card_text(const books *n) { box c = card_box(n); return (box){c.x + 36, c.y + CARD_TEXT, c.w - 72, c.h - CARD_TEXT - 24}; }
static box card_button(const books *n, int hit) { box c = card_box(n); return hit == HIT_TYPE ? (box){c.x + 28, c.y + 112, 230, 80} : hit == HIT_MORE ? (box){c.x + 278, c.y + 112, 190, 80} : (box){c.x + c.w - 110, c.y + 16, 90, 84}; }
static const char *card_says(const books *n) { return n->entries ? n->entry[n->entry_now].text : n->d.books ? "This word isn't in your dictionary." : "There is no dictionary yet. Put a StarDict dictionary into the folder \"dictionaries\" in your documents."; }
int card_next(books *n) { return lines(0, CARD_PX, card_text(n), CARD_LINE, card_says(n), n->entry_from); }
static box passage_box(void) { return (box){KIT.edge, TOP + 20, WIRE_W - 2 * KIT.edge, 5 * 50}; }
static kit_field field(const books *n, char out[NOTE_MOST + 1]) {
    text_read(&n->typed, 0, n->typed.len, out, NOTE_MOST + 1);
    return (kit_field){.at = {KIT.edge, n->typing == FOR_NOTE ? 520 : TOP + 40, WIRE_W - 2 * KIT.edge, 100}, .text = out, .hint = n->typing == FOR_NOTE ? "Your note" : "A word to look up", .cursor = n->typed.cur};
}
static kit_head head(const books *n) {
    if (n->where == MARKS) return (kit_head){.title = "Marks", .tool = {0, 0, "Share all"}, .state = {0, 0, n->k.marks ? KIT_FREE : KIT_NOT}};
    if (n->where == TYPE) return (kit_head){.title = n->typing == FOR_NOTE ? "Note" : "Dictionary", .tool = {0, 0, n->typing == FOR_NOTE ? "Save" : "Look up"}};
    return (kit_head){.title = "Books", .who = &who, .who_x = 944};
}

static int hit_box(box b, int x, int y, int hit, box *dark) { if (kit_hit(b, x, y)) return HIT_NONE; *dark = b; return hit; }
static int reading_hit(books *n, int x, int y, box *dark, int *which) {
    paper p = page_size(n);
    int hit;
    if (n->over == OVER_WORDS || n->over == OVER_MARK) return (*which = kit_menu_hit(&p, &n->menu, x, y, dark)) >= 0 ? HIT_MENU : HIT_NONE;
    if (n->over == OVER_CARD) {
        if ((hit = hit_box(card_button(n, HIT_TYPE), x, y, HIT_TYPE, dark)) || (hit = hit_box(card_button(n, HIT_CARD), x, y, HIT_CARD, dark))) return hit;
        if ((card_next(n) || n->entries > 1) && (hit = hit_box(card_button(n, HIT_MORE), x, y, HIT_MORE, dark))) return hit;
        return box_has(card_box(n), x, y) ? HIT_INSIDE : HIT_NONE;
    }
    if (n->over == OVER_LETTERS) {
        for (int more = 0; more < 2; more++) if (more ? n->k.h.look.darker < 2 : n->k.h.look.darker > 0) if ((hit = hit_box(step_box(more), x, y, more ? HIT_MORE : HIT_LESS, dark))) return hit;
        if (y < LETTERS_TOP && x < 150) return hit_box(top_box(n, HIT_BACK), x, y, HIT_BACK, dark);
        return y < LETTERS_TOP + LETTERS_ROW + 20 ? HIT_INSIDE : HIT_NONE;
    }
    if (n->over != OVER_TOP || y > MENU_H + 8) return HIT_NONE;
    static const int tool[] = {HIT_BACK, HIT_DICTIONARY, HIT_LETTERS, HIT_RIBBON, HIT_MARKS};
    box at[5];
    for (int i = 0; i < 5; i++) at[i] = top_box(n, tool[i]);
    int i = kit_nearest(at, 5, x, y);
    if (i >= 0) return *dark = at[i], tool[i];
    kit_slide s = slider(n);
    return (*which = n->b.pages > 1 ? kit_slider_hit(&s, x, y) : -1) >= 0 ? HIT_SLIDER : HIT_INSIDE;
}
int books_hit(books *n, int x, int y, int row, box *dark, int *which) {
    paper p = page_size(n);
    *dark = (box){0, 0, 0, 0}, *which = -1;
    if (n->asks) return (int[]){HIT_NONE, HIT_NO, HIT_YES}[1 + kit_ask_hit(&p, &(kit_ask){.thing = n->thing}, x, y, dark)];
    if (n->where == READ) return reading_hit(n, x, y, dark, which);
    if (n->row_menu) return (*which = kit_menu_hit(&p, &n->menu, x, y, dark)) >= 0 ? HIT_MENU : HIT_NONE;
    if (row >= 0) {
        int i = row / KIT.row_two;
        if (i >= (n->where == SHELF ? n->files : n->k.marks)) return HIT_NONE;
        return *which = i, *dark = (box){0, i * KIT.row_two, WIRE_W, KIT.row_two}, HIT_ROW;
    }
    kit_head h = head(n);
    int part = y < TOP ? kit_header_hit(&h, x, y, dark) : -1;
    if (part >= 0) return !part ? HIT_BACK : n->where == MARKS ? HIT_SHARE_ALL : HIT_SAVE;
    if (n->where != TYPE) return HIT_NONE;
    char t[NOTE_MOST + 1];
    kit_field f = field(n, t);
    return (*which = kit_field_hit(&f, x, y)) >= 0 ? HIT_FIELD : HIT_NONE;
}

/* ---- the shelf and the marks ---- */

static const uint8_t no_ink[2];
static const kit_pic no_pic = {0, 0, 0, 0, no_ink}; /* moves the words aside: the place is for the book */
static void cover(paper *p, int y, long from, const char *title) { /* a book keeps its cover: lines, hatched or a circle, with a white or a black back */
    unsigned kind = 0;
    while (*title) kind = kind * 31 + (unsigned char)*title++;
    kind %= 6;
    float back = 64 + (18 + kind % 3 * 8) * .6f, Y = y;
    kit_pen k = kit_take(p, 40 + kind * 20);
    k.from = from;
    kit_shape(&k, KIT_P({64, Y + 22}, {134, Y + 18}, {136, Y + 128}, {66, Y + 132}), 5, 0);
    kit_shape(&k, KIT_P({64, Y + 22}, {back, Y + 21}, {back + 1, Y + 131}, {66, Y + 132}), 3.6f, kind / 3);
    if (kind % 3 == 0) kit_line(&k, KIT_P({92, Y + 48}, {118, Y + 47}), 4, 1.3f, 1);
    if (kind % 3 == 1) for (int i = 0; i < 3; i++) kit_line(&k, KIT_P({86 + 10.f * i, Y + 70}, {103 + 11.f * i, Y + 41}), 3.2f, 1, 1);
    if (kind % 3 == 2) kit_oval(&k, 106, Y + 60, 12, 12, 3.4f, -1);
}
static void progress(paper *p, int y, long from, int page, int pages) {
    float x0 = 690, x1 = 1004, Y = y, at = x0 + (x1 - x0) * (page + 1) / pages;
    kit_pen k = kit_take(p, 900 + (unsigned)(from + y) % 97);
    k.from = from;
    kit_bare(p, (box){680, y - 12, 334, 24});
    kit_line(&k, KIT_P({x0, Y}, {(x0 + x1) / 2, Y + 1}, {x1, Y - 1}), KIT.pen_part, 1.3f, 1);
    kit_line(&k, KIT_P({x0, Y}, {(x0 + at) / 2, Y + 1.5f}, {at, Y}), 9, 1.3f, 1);
}
static void shelf_rows(const books *n, paper *p, int from, int to) {
    if (!n->files) kit_empty(p, (box){0, 100 - from, WIRE_W, 300}, "No books yet. Send a PDF or an EPUB from your computer.", 0);
    for (int i = from / KIT.row_two; i < n->files && i * KIT.row_two < to; i++) {
        const shelf_file *f = &n->file[i];
        char kind[8] = "", title[210];
        int y = i * KIT.row_two - from;
        for (const char *e = file_end(f->path); *e; e++) kind[e - file_end(f->path)] = *e >= 'a' && *e <= 'z' ? (char)(*e - 32) : *e;
        snprintf(title, sizeof title, "%s", f->title);
        kit_row_draw(p, y, from, &(kit_row){.name = title, .second = kind, .pic = &no_pic, .last = i == n->files - 1});
        cover(p, y + 6, from, f->title);
        if (f->pages > 0) progress(p, y + 114, from, f->page, f->pages);
        else kit_hand(p, "new", 1004, y + 124, 32, KIT_RIGHT);
    }
}
static void mark_rows(const books *n, paper *p, int from, int to) {
    if (!n->k.marks) kit_empty(p, (box){0, 100 - from, WIRE_W, 300}, "Hold a word and slide on to highlight.", 0);
    for (int i = from / KIT.row_two; i < n->k.marks && i * KIT.row_two < to; i++) {
        const kept_mark *m = &n->k.mark[i];
        const char *text = n->k.room + m->text, *note = n->k.room + m->note;
        char page[40], line[300];
        int y = i * KIT.row_two - from;
        snprintf(page, sizeof page, "page %d", kept_page(&n->k.h, m->at) + 1);
        snprintf(line, sizeof line, "%.290s", m->kind == MARK_RIBBON ? "Bookmark" : *note ? note : "Highlight");
        kit_row_draw(p, y, from, &(kit_row){.name = *text ? text : page, .second = line, .right = *text ? page : 0, .last = i == n->k.marks - 1});
    }
}
void books_strip(ink_app *a, paper *p, int from, int to) { books *n = a->me; if (n->where == SHELF) shelf_rows(n, p, from, to); if (n->where == MARKS) mark_rows(n, p, from, to); }

/* ---- the page of the book ---- */

typedef struct { uint8_t plain[256], marked[256]; } inks; /* 0 ink to 255 paper: how it looks, and how under the marker */
static void inks_make(inks *k, float gamma) {
    const kit_look *l = kit_now();
    for (int v = 0; v < 256; v++) {
        float t = powf(v / 255.f, gamma);
        k->plain[v] = (uint8_t)lroundf(l->text + (l->board - l->text) * t), k->marked[v] = (uint8_t)lroundf(l->text + (l->mark - l->text) * t);
    }
}
static void dots(const sheet *s, paper *p, box b, const uint8_t *table) { /* table 0: as they are */
    b = box_cut(box_cut(b, s->at), p->clip);
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *from = s->dots + (long)(y - s->at.y) * s->at.w + b.x - s->at.x;
        uint8_t *to = p->px + (long)y * p->stride + b.x;
        if (!table) memcpy(to, from, (size_t)b.w); else for (int x = 0; x < b.w; x++) to[x] = table[from[x]];
    }
}
static void marked(const sheet *s, paper *p, run r, const inks *k) { box b[PIECES]; for (int i = 0, m = run_lines(s, r, b, PIECES); i < m; i++) dots(s, p, b[i], k->marked); }
static void page_draw(books *n, paper *p, box part) {
    const sheet *s = n->b.shown;
    inks k;
    inks_make(&k, darker[n->k.h.look.darker % 3]);
    kit_bare(p, part);
    if (!s) return;
    if (s->bad) { kit_empty(p, (box){0, p->h / 2 - 160, p->w, 300}, "This page can't be shown.", 0); return; }
    dots(s, p, s->at, k.plain);
    if (n->a->dark) for (int i = 0; i < s->pictures; i++) { /* a photo stays a photo in dark mode; a scan, which is one picture from edge to edge, is read like any page */
        box b = box_cut(book_box(s, s->picture[i]), s->at);
        if ((long)b.w * b.h < (long)s->at.w * s->at.h * 7 / 10) dots(s, p, b, 0);
    }
    for (int i = 0; i < n->k.marks; i++) marked(s, p, mark_run(n, s, i), &k);
    marked(s, p, n->chosen, &k);
    box rich = box_cut(s->rich, part);
    if (!box_empty(rich)) ink_look(n->a, INK_PICTURE, rich);
}

/* ---- what lies over it ---- */

static void ribbon(paper *p, box b, int on) {
    float x = b.x + b.w / 2.f - 18, y = b.y + 20;
    kit_pen k = kit_take(p, 702);
    kit_shape(&k, KIT_P({x, y + 1}, {x + 36, y}, {x + 37, y + 67}, {x + 18, y + 51}, {x + 1, y + 68}), 5, on);
}
static void back_arrow(paper *p) {
    kit_pen k = kit_take(p, 90);
    kit_line(&k, KIT_P({78, 41}, {40, 74}, {40, 74}, {80, 106}), 7, 1.3f, 1), kit_line(&k, KIT_P({42, 74}, {114, 71}), 7, 1.3f, 1);
}
static void dictionary_sign(paper *p, box b) { /* a small thick book, as in v1.0 */
    float x = b.x + b.w / 2.f - 3, y = b.y + 50;
    kit_pen k = kit_take(p, 701);
    kit_shape(&k, KIT_P({x - 20, y - 26}, {x + 20, y - 30}, {x + 27, y - 24}, {x + 27, y + 30}, {x + 17, y + 35}, {x - 19, y + 31}), 5.5f, 0);
    kit_line(&k, KIT_P({x - 10, y - 25}, {x - 10, y + 30}), 7, 1.3f, 1), kit_line(&k, KIT_P({x + 17, y - 24}, {x + 18, y + 29}), 3.6f, 1.3f, 1);
    for (int i = 0; i < 3; i++) kit_line(&k, KIT_P({x - 1, y - 11 + 12 * i}, {x + 10, y - 13 + 12 * i}), 4.5f, 1.3f, 1);
}
static void top_sheet(paper *p, int h) {
    kit_bare(p, (box){0, 0, p->w, h + 6});
    kit_pen k = kit_take(p, 691);
    kit_line(&k, KIT_P({0, (float)h}, {p->w / 2.f, h + 1.5f}, {(float)p->w, (float)h}), KIT.pen_carry, 1.3f, 1);
}
static void top_menu(const books *n, paper *p) {
    char t[220], line[60];
    kit_slide s = slider(n);
    box letters = top_box(n, HIT_LETTERS);
    int ribbons = 0, up = kit_above(KIT_BOLD, 38);
    for (int i = 0; i < n->k.marks; i++) ribbons |= n->k.mark[i].kind == MARK_RIBBON && kept_page(&n->k.h, n->k.mark[i].at) == n->b.page;
    top_sheet(p, MENU_H), back_arrow(p);
    kit_fit(KIT_BOLD, 38, n->k.h.title, p->w - 144 - 350, t, sizeof t), kit_text(p, KIT_BOLD, 38, 144, 88 - up, t, kit_now()->text);
    dictionary_sign(p, top_box(n, HIT_DICTIONARY)), kit_hand(p, "Aa", letters.x + letters.w / 2.f, 90, 50, KIT_MIDDLE), ribbon(p, top_box(n, HIT_RIBBON), ribbons);
    kit_slider(p, &s);
    snprintf(line, sizeof line, "page %d of %d", (n->b.pages > 1 ? s.level : 0) + 1, n->b.pages), kit_text(p, KIT_PLAIN, 28, 60, 222, line, kit_now()->text);
    kit_button(p, top_box(n, HIT_MARKS), "Marks", KIT_FREE);
}
static void letters_sheet(const books *n, paper *p) {
    int v = n->k.h.look.darker % 3;
    top_sheet(p, LETTERS_TOP + LETTERS_ROW + 14), back_arrow(p), kit_hand(p, "Letters", 144, 98, 50, KIT_LEFT);
    kit_hand(p, "Darkness", 60, LETTERS_TOP + 72, 41, KIT_LEFT);
    kit_button(p, step_box(0), "-", v > 0 ? KIT_FREE : KIT_NOT), kit_button(p, step_box(1), "+", v < 2 ? KIT_FREE : KIT_NOT);
    kit_text(p, KIT_BOLD, 40, 765 - kit_width(KIT_BOLD, 40, darker_name[v]) / 2, LETTERS_TOP + 34, darker_name[v], kit_now()->text);
}
static void words_menu(const books *n, paper *p) { /* without the ring: the marker shows already what it is about */
    paper q = *p;
    box b = kit_menu_box(p, &n->menu), t = n->menu.thing;
    if (b.y >= t.y + t.h) q.clip = box_cut(p->clip, (box){0, t.y + t.h, p->w, p->h});
    else if (b.y + b.h <= t.y) q.clip = box_cut(p->clip, (box){0, 0, p->w, t.y});
    kit_menu_draw(&q, &n->menu);
}
static void card(books *n, paper *p) {
    box c = card_box(n), t = card_text(n), shut = card_button(n, HIT_CARD);
    char word[WORD_LETTERS * 2], line[200];
    kit_bare(p, (box){c.x - 10, c.y - 10, c.w + 20, c.h + 20}), kit_sheet(p, c);
    if (n->entries) snprintf(word, sizeof word, "%s", n->entry[n->entry_now].head); else dict_plain(n->asked, word, sizeof word);
    kit_fit(KIT_BOLD, 44, word, c.w - 190, line, sizeof line), kit_text(p, KIT_BOLD, 44, c.x + 36, c.y + 34, line, kit_now()->text);
    kit_pen k = kit_take(p, 705);
    kit_sign(&k, SIGN_CLOSE, shut.x + shut.w / 2.f, shut.y + shut.h / 2.f);
    kit_button(p, card_button(n, HIT_TYPE), "Look up", KIT_FREE);
    if (card_next(n) || n->entries > 1) kit_button(p, card_button(n, HIT_MORE), "More", KIT_FREE);
    if (n->entries) kit_fit(KIT_PLAIN, 28, n->entry[n->entry_now].from, c.w - 540, line, sizeof line), kit_text(p, KIT_PLAIN, 28, c.x + c.w - 36 - kit_width(KIT_PLAIN, 28, line), c.y + 138, line, kit_now()->hint);
    lines(p, CARD_PX, t, CARD_LINE, card_says(n), n->entry_from);
}

/* ---- all of it ---- */

void books_draw(ink_app *a, paper *p, box part) {
    books *n = a->me;
    if (n->where == READ) {
        page_draw(n, p, part);
        if (n->over == OVER_TOP) top_menu(n, p);
        if (n->over == OVER_LETTERS) letters_sheet(n, p);
        if (n->over == OVER_WORDS || n->over == OVER_MARK) words_menu(n, p);
        if (n->over == OVER_CARD) card(n, p);
    } else {
        kit_head h = head(n);
        if (part.y < TOP) kit_header(p, &h);
        if (n->line[0]) kit_bare(p, (box){0, TOP, WIRE_W, LINE_H}), kit_text(p, KIT_BOLD, 30, KIT.edge, TOP + 10, n->line, kit_now()->text);
        if (n->where == TYPE) {
            char t[NOTE_MOST + 1];
            kit_field f = field(n, t);
            if (n->typing == FOR_NOTE) kit_bare(p, passage_box()), lines(p, 34, passage_box(), 50, n->passage, 0);
            kit_field_draw(p, &f);
        }
        if (n->row_menu && !n->asks) kit_menu_draw(p, &n->menu);
    }
    if (n->asks) kit_ask_draw(p, &(kit_ask){.thing = n->thing});
    if (n->word[0]) kit_words(p, n->word, n->word_x, n->word_y);
}
