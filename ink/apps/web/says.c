/* says.c: what the computer says (host/web/PROTOCOL.md). A message that is too short or makes no sense is thrown away. */
#include "web.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

enum { PAGE_IS = 16, ROWS, LAYERS_ARE, MARKED, WORDS, FIELD, SAY, PRESSED_IS, SAVED, GRABS = 26, WHO, MOVED, LEAVE, LOADING, SHARED, CAPTION, SCREENS, READS, FILM, ALONE };

/* What is left of a message; short: it had less than was read from it. */
typedef struct { const uint8_t *at; int n, is_short; } bytes;
static uint32_t take(bytes *b, int size) {
    uint32_t v = 0;
    if (b->n < size) { b->is_short = 1, b->n = 0; return 0; }
    for (int i = 0; i < size; i++) v |= (uint32_t)b->at[i] << 8 * i;
    b->at += size, b->n -= size;
    return v;
}
static spot take_spot(bytes *b) {
    spot s;
    s.where = (int)take(b, 1), s.b.x = (int)take(b, 2);
    uint32_t row = take(b, 4);
    s.b.y = row < ROW_MOST ? (int)row : ROW_MOST, s.b.w = (int)take(b, 2), s.b.h = (int)take(b, 2);
    return s;
}
static const char *take_text(bytes *b, int *n) { /* up to its 0, or to the end */
    const char *s = (const char *)b->at;
    const uint8_t *end = b->n > 0 ? memchr(b->at, 0, (size_t)b->n) : 0;
    *n = end ? (int)(end - b->at) : b->n;
    b->at += *n + (end != 0), b->n -= *n + (end != 0);
    return s;
}
static void text_to(bytes *b, char *out, int room, int lines) {
    int n;
    const char *s = take_text(b, &n);
    int k = text_clean(out, room - 1, s, whole_text(s, n, room - 1), lines);
    if (k < 0) k = text_clean(out, room - 1, s, whole_text(s, n, (room - 1) / 3), lines); /* bytes that are no letters take three each */
    out[k > 0 ? k : 0] = 0;
}

/* ---- the page ---- */

static void page_says(web *w, bytes *b) {
    static const box above = {0, 0, WIRE_H, BAR_H};
    const uint32_t edition = take(b, 4), rows = take(b, 4);
    const int place = (int32_t)take(b, 4), wide = (int)take(b, 2), aside = (int)take(b, 2);
    take(b, 2);
    const int flags = (int)take(b, 2), by = flags & IS_ALONG ? place : 0;
    if (b->is_short || !edition || rows > ROW_MOST || wide < 8 || wide > WIDEST || place < -ROW_MOST || place > ROW_MOST) return;
    const int other = edition != w->s.edition || wide != w->s.wide, along = other && store_turns(&w->s, edition, wide);
    if (other && !along) {
        if (!w->s.edition || w->alone) w->s.layers = 0; /* of another shape; or the browser on the Kindle has none, and these are the computer's last ones */
        store_new(&w->s, edition, wide), w->inside_out = 0, w->many_grabs = 0;
    }
    if (other) sel_off(w);
    text_to(b, w->url, URL, 0), text_to(b, w->title, URL, 0);
    if (!w->alone || (w->url[0] && (other || (w->loading < 100 && !(flags & IS_LOADING))))) w->goes[0] = 0; /* the browser on the Kindle needs a while: when the computer is back before it has the page, or has said that none comes, he goes there instead */
    w->rows = (int)rows, w->flags = flags, w->pinched = 0;
    if (!(flags & IS_LOADING)) w->loading = 100;
    ink_change(w->a, w->bar ? above : loading_box(w));
    if (!w->url[0]) { if (w->shows != FAVS) shows(w, FAVS); return; }
    const int was = w->y, new = (other && !along) || w->shows != PAGE || w->waits;
    if (aside != 65535) w->x = aside;
    w->y = flags & IS_ALONG ? w->y + by : place, w->s.near = w->y, w->shows = PAGE, w->have = 1;
    if (new) { note(w, "", 0); if (!w->load.answer) w->load.answer = now_ms(); if (!w->waits) page_waits(w, READY); page_comes(w); return; }
    if (along && w->moving) { /* under his finger, or on its way: it goes on from there */
        if (w->laid.h) w->shift += by;
        w->hand.y += by, w->hand.y0 += by, w->hand.cy.from += by, w->hand.cy.end += by;
    } else if (w->y != was) w->moving = w->hand.runs = w->hand.is = 0;
    page_lay(w, along);
    if (!w->moving) page_rests(w);
}
static void rows_say(web *w, bytes *b) {
    const uint32_t number = take(b, 4), edition = take(b, 4);
    const int where = (int)take(b, 1);
    const uint32_t first = take(b, 4);
    const int many = (int)take(b, 2);
    int from, to;
    if (b->is_short) return;
    tell(w, SAY_GOT, "%u", number);
    if (!edition || edition != w->s.edition || first >= ROW_MOST) return;
    if (w->load.answer && !w->load.rows) w->load.rows = now_ms();
    if (!where) { if (store_put(&w->s, (int)first, many, b->at, b->n, &from, &to)) page_change(w, (spot){0, {0, from, w->s.wide, to - from}}); }
    else {
        int i = layer_put(&w->s, where, (int)first, many, b->at, b->n, &from, &to);
        if (i >= 0) page_lay(w, 0), page_change(w, (spot){where, {0, from, w->s.layer[i].w, to - from}});
    }
    if (w->comes && w->seen.cursor.where == where && (int)first < w->seen.cursor.b.y + w->seen.cursor.b.h && (int)first + many > w->seen.cursor.b.y) field_lands(w);
    page_comes(w), page_wants(w);
}
static int stays(const layer *l, const layer *all, int n) { for (int i = 0; i < n; i++) if (!memcmp(l, &all[i], offsetof(layer, at))) return 1; return 0; }
static void layers_say(web *w, bytes *b) {
    layer new[LAYERS], old[LAYERS];
    int n = 0, was = w->s.layers;
    memset(new, 0, sizeof new), memcpy(old, w->s.layer, sizeof old);
    for (int left = (int)take(b, 1); left > 0; left--) {
        layer l = {0};
        l.number = (int)take(b, 1), l.kind = (int)take(b, 1), l.x = (int)take(b, 2), l.y = (int)take(b, 2), l.w = (int)take(b, 2), l.h = (int)take(b, 2);
        if (b->is_short) return;
        if (n < LAYERS && l.number && l.w && l.w <= WIDEST && l.h) new[n++] = l;
    }
    for (int i = 0; i < was; i++) if (!stays(&old[i], new, n)) page_change(w, (spot){old[i].number, {0, 0, old[i].w, old[i].h}});
    layers_set(&w->s, new, n);
    for (int i = 0; i < n; i++) if (layer_here(&w->s.layer[i]) && !stays(&new[i], old, was)) page_change(w, (spot){new[i].number, {0, 0, new[i].w, new[i].h}});
    page_lay(w, 0), page_comes(w);
}
static void grabs_say(web *w, bytes *b) {
    grab new[255];
    int n = 0;
    for (int left = (int)take(b, 1); left > 0; left--) {
        grab g = {{0, {0, 0, 0, 0}}, 0};
        uint32_t x = take(b, 2), row = take(b, 4), wide = take(b, 2), high = take(b, 4);
        g.ways = (int)take(b, 1);
        if (b->is_short) return;
        if (row < ROW_MOST && high < ROW_MOST) g.at.b = (box){(int)x, (int)row, (int)wide, (int)high}, new[n++] = g;
    }
    memcpy(w->grabs, new, (size_t)n * sizeof *new), w->many_grabs = n, page_lay(w, 0);
}

/* ---- his finger ---- */

static void pressed_says(web *w, bytes *b) {
    const spot s = take_spot(b);
    if (b->is_short || w->shows != PAGE || w->waits || w->moving || !w->tap.on) return;
    box c = box_cut(glass_of(w, s), s.where ? ink_all(w->a) : page_window(w));
    const int inks = !s.where && w->laid.h;
    if (inks) c.y -= w->laid.y - w->a->place;       /* as rows of Ink's paper */
    ink_pressed(w->a, c, inks), w->tap.is = 1;
    if (w->tap.edge) page_tapped(w);                /* he has lifted already: so it was no page down */
}
static void marked_says(web *w, bytes *b) {
    spot new[BOXES];
    const int in_field = (int)take(b, 1);
    int n = 0;
    for (int left = (int)take(b, 2); left > 0; left--) { spot s = take_spot(b); if (b->is_short) return; if (n < BOXES) new[n++] = s; }
    if (w->sel.is == SEL_NONE && !in_field) n = 0;  /* he has let go of them */
    for (int i = 0; i < w->sel.n; i++) page_change(w, w->sel.box[i]);
    memcpy(w->sel.box, new, (size_t)n * sizeof *new), w->sel.n = n;
    for (int i = 0; i < n; i++) page_change(w, new[i]);
    text_to(b, w->sel.link, URL, 0), menu_open(w);
}
static void words_say(web *w, bytes *b) {
    int n[3];
    const char *s[3];
    for (int i = 0; i < 3; i++) s[i] = take_text(b, &n[i]);
    if (w->sel.is != SEL_HOLDS || !w->sel.lifted) return;
    w->quoted = clip_set(&w->out, "Web", w->title, w->url, time(0), s[0], whole_text(s[0], n[0], WORDS_MOST), s[1], n[1], s[2], n[2]) ? 1 : -1, menu_open(w);
}
static void field_says(web *w, bytes *b) {
    field f;
    memset(&f, 0, sizeof f), f.kind = (int)take(b, 1);
    const int tapped = (int)take(b, 1), upto = (int)take(b, 4);
    if (b->is_short || f.kind > 5 || upto < 0) return;
    if (f.kind) f.cursor = take_spot(b), f.box = take_spot(b), text_to(b, f.before, sizeof f.before, 1), text_to(b, f.after, sizeof f.after, 1);
    if (b->is_short) return;
    if (f.cursor.b.h > 200) f.cursor.b.h = 200;
    field_new(w, &f, tapped, upto);
}

/* ---- all of it ---- */

static void saved_says(web *w, bytes *b) {
    char line[NAME + 32] = "Saved in Books: ", name[NAME];
    text_to(b, name, NAME, 0);
    if (!name[0] || name[0] == '.' || strchr(name, '/')) return;
    shelf_add(w, name), shelf_title(name, line + 16, NAME), note(w, line, NOTE);
}
static void film_says(web *w, bytes *b) {
    film_news n;
    memset(&n, 0, sizeof n), n.number = take(b, 4), n.at = take_spot(b), n.flags = (int)take(b, 2), n.speed = (int)take(b, 2), n.length = (int)(take(b, 4) & 0x7FFFFFFF);
    for (int left = (int)take(b, 1); left > 0; left--) {
        box o;
        o.x = (int)take(b, 2), o.y = (int)take(b, 2), o.w = (int)take(b, 2), o.h = (int)take(b, 2);
        if (n.overs < OVERS) n.over[n.overs++] = o;
    }
    n.last = (int)take(b, 1);
    if (!b->is_short) film_is(w, &n);
}
static void caption_says(web *w, bytes *b) {
    char words[SAID_MOST];
    const int from = (int)(take(b, 4) & 0x7FFFFFFF), to = (int)(take(b, 4) & 0x7FFFFFFF);
    if (b->is_short) return;
    text_to(b, words, sizeof words, 0), film_said(w, from, to, words);
}
static void screens_say(web *w, bytes *b) {
    const double first = take(b, 4) / 100., step = take(b, 4) / 100.;
    if (!b->is_short) w->screens.first = first, w->screens.step = step, page_lay(w, 0);
}
static void reads_say(web *w, bytes *b) {
    const int more = (int)take(b, 1);
    int n;
    const char *s = take_text(b, &n);
    if (b->is_short || !w->sends) return;
    n = whole_text(s, n, READS_MOST - w->read), memcpy(w->reads + w->read, s, (size_t)n), w->read += n;
    if (!more) sends(w, 1);
}
void web_hears(web *w, int type, const uint8_t *at, int n) {
    bytes b = {at, n, 0};
    if (type < PAGE_IS) { line_says(w, type); return; }
    if (!w->there) w->there = w->near = 1, line_new(w);
    w->silent = 0;
    if ((type == SAY || type == LOADING) && !w->alone) w->goes[0] = 0;
    switch (type) {
    case PAGE_IS: page_says(w, &b); break;
    case ROWS: rows_say(w, &b); break;
    case LAYERS_ARE: layers_say(w, &b); break;
    case GRABS: grabs_say(w, &b); break;
    case MOVED: {
        const uint32_t old = take(&b, 4), new = take(&b, 4);
        const int many = (int)take(&b, 2);
        if (!b.is_short && many * 12 <= b.n) store_moved(&w->s, old, new, b.at, many);
        break;
    }
    case MARKED: marked_says(w, &b); break;
    case WORDS: words_say(w, &b); break;
    case FIELD: field_says(w, &b); break;
    case PRESSED_IS: pressed_says(w, &b); break;
    case SAY: {
        const int stands = (int)take(&b, 1);
        char s[sizeof w->says];
        text_to(&b, s, sizeof s, 0);
        if (stands) memcpy(w->says, s, sizeof s), shows(w, SAYS);
        else { if (w->shows == SAYS && w->have) shows(w, PAGE); if (!white_says(w, s)) note(w, s, NOTE); }
        break;
    }
    case SAVED: saved_says(w, &b); break;
    case CAPTION: caption_says(w, &b); break;
    case SCREENS: screens_say(w, &b); break;
    case READS: reads_say(w, &b); break;
    case FILM: film_says(w, &b); break;
    case ALONE: if (!w->alone) field_gone(w);
        w->alone = 1; break;
    case WHO: here(w); break;
    case LEAVE: if (w->keys != KEYS_ADDRESS) ink_leave(w->a); break; /* else he wants to go somewhere else by now */
    case LOADING: loads(w, within((int)take(&b, 1), 0, 100)); break;
    case SHARED: note(w, "Sent", SHORT_NOTE); break;
    default: break;                                 /* a newer half says things we do not know yet */
    }
}
