/* engine.c: Web's half on the Kindle itself. WebKit draws the page into a window that nobody sees; what comes out is what the half on the computer would send (host/web/PROTOCOL.md).
 *   engine FOLDER     its input is a connection to front.c: records of length (4 bytes), channel (1), type (1), message. FOLDER: cookies and the like
 * One thing at a time is asked of the page (`asks`); the dots are made in a thread of their own, so that a finger is answered meanwhile. What does not work here is named in README.md.
 * For measuring, each thing that makes it faster can be left out: NEAR_WITHOUT="pages images" (the names: `with` below, near.js, front.c). */
#include "paper.h"
#include "room.h"
#include "../host/web/dots.h"
#include <gtk/gtk.h>
#include <webkit2/webkit2.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { CHANNEL = 5, HEAD = 6 };
enum { FULL = 14, PLAIN = 15, /* from front.c: this website comes with its programs; it is too heavy for them. No name: all are */ HERE = 16, AWAY, AT, WANT, TOUCH, TAP, HOLD, HOLD_TO, HOLD_OFF, WORDS, GO, DO, TYPE, KEY, REPLACE, MOVE, GRAB, LARGER, GOT };
enum { PAGE = 16, ROWS, LAYERS, MARKED, WORDS_ARE, FIELD, SAY, PRESSED, GRABS = 26, WHO, LEAVE = 29, LOADING, READS = 34 };
enum { BACK = 1, FORWARD = 2, UNDER_WAY_FLAG = 4, FLAT = 16, ALONG = 32 };
enum { FIRST = 700, CALM = 300, PATIENCE = 60000, LONGEST = 60000, UNPAINTED = 5000, STALE = 50 /* ms: a page that paints nothing is looked at after so long; what is painted sooner after a page has come may still be the one before */, SETTLES = 10000, HURRY = 1500, ENTERS = 3000, ENOUGH = 40, LETTERS = 4000, PICTURES = 400, BOXES = 1500, KNOWN = 1024, KEEP_ROOM = ROOM + (24 << 10) /* KB: with less, the page he leaves is not kept: the next one needs the memory */ }; /* ms: so long after a page has begun we look for the first time; until a change is looked at; twice as long each time, up to this; after a touch every change is its answer; so long after his tap a field may still get the cursor by it. LONGEST: so long a page may take; SETTLES: and so long the end of it, when it was stopped */
#define SPLIT "\x1f"

typedef struct { int what, n[6]; char *text; } deed;             /* what he did, and it is not done yet */
typedef struct engine {
    GtkWidget *window; WebKitWebView *view; WebKitInputMethodContext *pen;
    GByteArray *in;
    GQueue deeds;
    paper p;
    int w, h, size, dark, open;                                  /* the glass, the letters in %, is the app there */
    int asks;                                                    /* the page has been asked something, and has not answered */
    unsigned asked;                                              /* the number of this question: an older answer means nothing */
    int paints, painted; double committed;                       /* we take our picture; WebKit has painted since the page came, so what the window shows is that page */
    int fresh, seen, scrolls, top, low;                          /* another page is here, and has not been looked at; he has been told of it; it scrolls, in these rows of the window */
    int stood, looked_at;                                        /* where the window stands; the place of the last look */
    int stirred; double stirs_at, patience, touched, begun;      /* something may look different: when we look again */
    int rests, home;                                             /* he has come to rest; the page knows that he is there */
    int coming, stopped; guint late_id;                          /* the next page is on its way, and he still has the one before; it took too long, and was stopped; the clock for that */
    int loading, told_loading, told_flags; char *told_url, *told_title; int told_rows; uint32_t told_edition;
    GSList *needy, *heavy;                                       /* an address of each website that comes with its programs, and of each that is too heavy for that */
    int looks;                                                   /* since he did something, or the page came */
    int unread;                                                  /* a page has come without its programs: is there anything to read? */
    int ready;                                                   /* all of WebKit's processes run */
    struct { int pages, place, images, rest; } with;             /* the page he leaves stays in memory; back brings him to where he was; words come before pictures; the page he leaves is not looked at any more */
    WebKitBackForwardListItem *item; int back_to;                /* the page that is here, in the list of those he can go back to; the row where he was when he left it, -1: he was not here before */
    int start_due;                                               /* he shall see the start page, if no address comes with it */
    int typed, field, on_field; double tapped, field_at, field_until, rested; char *before, *after; int cx, cy, cw, ch, fx, fy, fw, fh; int field_due;    /* typing */
    char *grabs;                                                 /* told last */
    struct { int number, rows, photo; } known[KNOWN];            /* pictures that have been judged: by so many rows of them */
    guint next_id;
    struct work { struct engine *e; int busy, place, his, dark, w, h, clean0, clean1; uint32_t edition; cairo_surface_t *shot; letters *l; picture *pic; int *number, *seen; box *b; int nl, np, nb; uint8_t *out, *wide; } work;
    FILE *log;
} engine;

static double now(void) { return g_get_monotonic_time() / 1e3; }
static void think(engine *);
static void soon(engine *e);

/* ---- with or without its programs ----
 * They are most of what a page is today, but what there is to read stands in it all the same, mostly. So a page comes without them; when there is next to nothing to read then, or he loads it again, it comes
 * with them; and when that is too much for the memory, without them for good. */

enum { PLAIN_FIRST = 1, LITTLE = 100 };                      /* letters: with fewer there is nothing to read */
static const char *or_nothing(const char *s) { return s ? s : ""; }
static int same_house(const char *a, const char *b) {       /* news.example.org and static.example.org are */
    GUri *u = g_uri_parse(or_nothing(a), G_URI_FLAGS_NONE, 0), *v = g_uri_parse(or_nothing(b), G_URI_FLAGS_NONE, 0);
    const char *x = u ? g_uri_get_host(u) : 0, *y = v ? g_uri_get_host(v) : 0, *m = x ? soup_tld_get_base_domain(x, 0) : 0, *n = y ? soup_tld_get_base_domain(y, 0) : 0;
    const int same = !x || !y || !g_ascii_strcasecmp(m ? m : x, n ? n : y);
    if (u) g_uri_unref(u);
    if (v) g_uri_unref(v);
    return same;
}
static int one_of(GSList *l, const char *url) { for (; l; l = l->next) if (!*(char *)l->data || same_house(l->data, url)) return 1; return 0; }
static int full(const engine *e, const char *url) { return !one_of(e->heavy, url) && (!PLAIN_FIRST || one_of(e->needy, url)); }
/* ---- to the app ---- */

static void say(int type, const void *d, int n) {
    uint8_t head[HEAD] = {(uint8_t)n, (uint8_t)(n >> 8), (uint8_t)(n >> 16), 0, CHANNEL, (uint8_t)type};
    if (write(0, head, HEAD) != HEAD) exit(0);
    for (const uint8_t *p = d; n > 0;) { ssize_t k = write(0, p, (size_t)n); if (k <= 0) exit(0); p += k, n -= (int)k; }
}
typedef struct { uint8_t b[70000]; int n; } message;
static void put(message *m, unsigned v, int size) { while (size--) m->b[m->n++] = (uint8_t)v, v >>= 8; }
static void put_text(message *m, const char *s, int most) {
    int n = (int)strlen(s);
    if (n > most) { n = most; while (n > 0 && (s[n] & 0xc0) == 0x80) n--; }
    memcpy(m->b + m->n, s, (size_t)n), m->n += n, m->b[m->n++] = 0;
}
static void put_box(message *m, int x, int row, int w, int h) { put(m, 0, 1), put(m, (unsigned)MAX(x, 0), 2), put(m, (unsigned)MAX(row, 0), 4), put(m, (unsigned)MAX(w, 0), 2), put(m, (unsigned)MAX(h, 0), 2); }
static void sentence(const char *s, int stays) { message m = {.n = 0}; put(&m, (unsigned)stays, 1), put_text(&m, s, 400), say(SAY, m.b, m.n); }

static int flags(const engine *e) {
    return webkit_web_view_can_go_back(e->view) * BACK | webkit_web_view_can_go_forward(e->view) * FORWARD | e->loading * UNDER_WAY_FLAG | !e->scrolls * FLAT;
}
/* to: he is taken to that row; -1: he stays */
static void tell_page(engine *e, int to) {
    char *url = g_strdup(e->coming && e->told_url ? e->told_url : or_nothing(webkit_web_view_get_uri(e->view))); /* WebKit names the next page already */
    const char *title = or_nothing(webkit_web_view_get_title(e->view));
    const int f = flags(e);
    message m = {.n = 0};
    if (to < 0 && f == e->told_flags && e->p.rows == e->told_rows && e->p.edition == e->told_edition && !g_strcmp0(url, e->told_url) && !g_strcmp0(title, e->told_title)) { g_free(url); return; }
    e->told_flags = f, e->told_rows = e->p.rows, e->told_edition = e->p.edition, g_free(e->told_url), g_free(e->told_title), e->told_url = url, e->told_title = g_strdup(title);
    put(&m, e->p.edition, 4), put(&m, (unsigned)e->p.rows, 4), put(&m, (unsigned)(to < 0 ? 0 : to), 4), put(&m, (unsigned)e->w, 2), put(&m, 65535, 2), put(&m, (unsigned)e->size, 2), put(&m, (unsigned)(f | (to < 0 ? ALONG : 0)), 2);
    put_text(&m, strcmp(url, "about:blank") ? url : "", 4000), put_text(&m, title, 1000), say(PAGE, m.b, m.n);
}
static void tell_start(engine *e) { /* the start page: the app draws it itself */
    message m = {.n = 0};
    put(&m, ++e->p.edition, 4), put(&m, (unsigned)e->h, 4), put(&m, 0, 4), put(&m, (unsigned)e->w, 2), put(&m, 0, 2), put(&m, (unsigned)e->size, 2), put(&m, 0, 2), put_text(&m, "", 1), put_text(&m, "", 1), say(PAGE, m.b, m.n);
}
/* How much of the page on its way is here. It is on its way until he can see it, and no longer than LONGEST. */
static gboolean late(gpointer d);
static void tell_loading(engine *e) {
    const int comes = e->loading || e->fresh || (e->work.busy && !e->seen), waits = e->loading || (comes && e->open); /* a page that he does not look at is not made ready */
    const int share = comes ? CLAMP((int)(webkit_web_view_get_estimated_load_progress(e->view) * 100), 5, 99) : 100;
    const uint8_t b = (uint8_t)share;
    if (waits && !e->late_id) e->late_id = g_timeout_add(e->stopped ? SETTLES : LONGEST, late, e);
    if (!waits && e->late_id) g_source_remove(e->late_id), e->late_id = 0;
    if (!comes) e->stopped = 0;
    if (share == 100 ? e->told_loading != 100 : e->open && (share >= e->told_loading + 5 || share < e->told_loading)) e->told_loading = share, say(LOADING, &b, 1);
}
static gboolean late(gpointer d) {
    engine *e = d;
    e->late_id = 0;
    if (e->stopped || !e->loading) webkit_web_view_terminate_web_process(e->view); /* it does not even stop, or cannot be looked at: on_gone() says so */
    else e->stopped = 1, sentence(e->seen && !e->coming ? "The rest of this page took longer than a minute and was left out." : "This page took longer than a minute, so it was stopped.", !e->seen), webkit_web_view_stop_loading(e->view);
    tell_loading(e);
    return G_SOURCE_REMOVE;
}
static void tell_rows(engine *e) {
    static uint8_t raw[PIECE * ROW];
    static message m;
    int first, many;
    while (e->open && e->seen && paper_next(&e->p, now(), raw, &first, &many)) {
        m.n = 0, put(&m, e->p.number + 1, 4), put(&m, e->p.edition, 4), put(&m, 0, 1), put(&m, (unsigned)first, 4), put(&m, (unsigned)many, 2);
        m.n += rows_pack(raw, many * e->p.bytes, m.b + m.n), paper_sent(&e->p, now(), first, many, m.n), say(ROWS, m.b, m.n);
    }
}

/* ---- asking the page ---- */

typedef void (*answer)(engine *, char *text);                    /* text: 0 when the page could not answer */
typedef struct { engine *e; answer then; unsigned number; } question;
static void answered(GObject *v, GAsyncResult *r, gpointer d) {
    question *q = d;
    engine *e = q->e;
    GError *err = 0;
    JSCValue *x = webkit_web_view_call_async_javascript_function_finish(WEBKIT_WEB_VIEW(v), r, &err);
    char *s = x && jsc_value_is_string(x) ? jsc_value_to_string(x) : 0;
    if (err) fprintf(e->log, "no answer: %s\n", err->message), g_error_free(err);
    if (q->number == e->asked) e->asks = 0, q->then(e, s), soon(e);
    g_free(s), g_free(q);
    if (x) g_object_unref(x);
}
static void ask(engine *e, answer then, const char *fmt, ...) G_GNUC_PRINTF(3, 4);
static void ask(engine *e, answer then, const char *fmt, ...) {
    va_list ap;
    question *q = g_new(question, 1);
    va_start(ap, fmt);
    char *s = g_strdup_vprintf(fmt, ap), *body = g_strdup_printf("return String(await (%s))", s);
    va_end(ap), *q = (question){e, then, ++e->asked}, e->asks = 1;
    webkit_web_view_call_async_javascript_function(e->view, body, -1, 0, "ink", 0, 0, answered, q), g_free(s), g_free(body);
}
static int number(char **s) { return (int)strtol(*s, s, 10); }

/* ---- looking ---- */

static gpointer dots_thread(gpointer d);
static gboolean dots_done(gpointer d);
static void known(engine *e, struct work *w, int after) {        /* what a picture was judged to be when more of it could be seen counts */
    for (int i = 0; i < w->np; i++) {
        picture *p = &w->pic[i];
        const int rows = MIN(p->y + p->h, w->h) - MAX(p->y, 0), k = w->number[i] % KNOWN, old = e->known[k].number == w->number[i];
        if (!w->number[i]) { p->photo = -1; continue; }
        if (!after) p->photo = old && e->known[k].rows >= rows + !e->known[k].photo ? e->known[k].photo : -1; /* (what looked like no photo may only not have been painted yet) */
        else if (!old || e->known[k].rows < rows) e->known[k].number = w->number[i], e->known[k].rows = rows, e->known[k].photo = p->photo;
    }
}
static void looked(engine *e, char *s) {
    struct work *w = &e->work;
    if (!s) { e->stirred = 1, e->stirs_at = now() + CALM; return; }
    const int place = number(&s), rows = number(&s), scrolls = number(&s), top = number(&s), low = number(&s), bar = number(&s), first = e->fresh || (scrolls != e->scrolls && e->seen);
    if (getenv("NEAR_LOG")) fprintf(e->log, "%.0f look: place %d rows %d scrolls %d window %d-%d\n", now() - e->begun, place, rows, scrolls, top, low);
    if (e->fresh && e->loading && place + EDGE < e->back_to) { e->stirs_at = now() + CALM; return; } /* the part where he was is not here yet */
    e->scrolls = scrolls, e->top = top, e->low = low, e->stood = place;
    if (first) paper_new(&e->p, e->w, e->h, rows, place), e->fresh = e->seen = 0, e->back_to = -1;
    else if (rows != e->p.rows) paper_length(&e->p, rows);
    message m = {.n = 0};
    const int grabs = number(&s);
    put(&m, (unsigned)MIN(grabs, 255), 1);
    for (int i = 0; i < grabs; i++) { const int x = number(&s), y = number(&s), gw = number(&s), gh = number(&s), ways = number(&s); if (i < 255) put(&m, (unsigned)MAX(x, 0), 2), put(&m, (unsigned)MAX(y + place, 0), 4), put(&m, (unsigned)gw, 2), put(&m, (unsigned)gh, 4), put(&m, (unsigned)ways, 1); }
    if (w->his && (first || !e->grabs || memcmp(e->grabs, m.b, (size_t)m.n))) g_free(e->grabs), e->grabs = g_malloc((size_t)m.n), memcpy(e->grabs, m.b, (size_t)m.n), say(GRABS, m.b, m.n);
    for (int n = number(&s); n > 0; n--) { const int a = number(&s), b = number(&s); if (!first) paper_dirty(&e->p, a - 8, b + 8); }
    w->nl = number(&s), w->l = g_new(letters, w->nl + 1);
    for (int i = 0; i < w->nl; i++) { letters *l = &w->l[i]; l->x = number(&s), l->y = number(&s), l->w = number(&s), l->h = number(&s), l->r = (uint8_t)number(&s), l->g = (uint8_t)number(&s), l->b = (uint8_t)number(&s), l->signs = (uint8_t)number(&s); }
    w->np = number(&s), w->pic = g_new(picture, w->np + 1), w->number = g_new(int, w->np + 1);
    for (int i = 0; i < w->np; i++) { picture *p = &w->pic[i]; p->x = number(&s), p->y = number(&s), p->w = number(&s), p->h = number(&s), w->number[i] = number(&s); }
    w->nb = number(&s) + 1, w->b = g_new(box, w->nb);
    for (int i = 1; i < w->nb; i++) { box *b = &w->b[i]; b->x = number(&s), b->y = number(&s), b->w = number(&s), b->h = number(&s); }
    w->b[0] = (box){0, -place, e->w, rows};
    w->e = e, w->busy = 1, w->place = place, w->dark = e->dark, w->w = e->w, w->h = e->h, w->edition = e->p.edition;
    w->clean0 = place == 0 ? 0 : top + EDGE, w->clean1 = bar || place + e->h >= rows ? e->h : low - EDGE;
    w->shot = cairo_image_surface_create(CAIRO_FORMAT_RGB24, e->w, e->h);
    cairo_t *c = cairo_create(w->shot);
    cairo_set_source_rgb(c, 1, 1, 1), cairo_paint(c), e->paints = 1, gtk_widget_draw(GTK_WIDGET(e->view), c), e->paints = 0, cairo_destroy(c), cairo_surface_flush(w->shot);
    known(e, w, 0), g_thread_unref(g_thread_new("dots", dots_thread, w));
}
static gpointer dots_thread(gpointer d) {
    struct work *w = d;
    const int stride = cairo_image_surface_get_stride(w->shot);
    const uint8_t *px = cairo_image_surface_get_data(w->shot);
    uint8_t *rgb = g_malloc((size_t)(w->w * w->h * 3)), *q = rgb, *one = g_malloc((size_t)(w->w * w->h));
    int *row = g_new(int, w->h);
    for (int y = 0; y < w->h; y++) {
        const uint32_t *p = (const uint32_t *)(const void *)(px + y * stride);
        row[y] = w->place + y;
        for (int x = 0; x < w->w; x++, q += 3) q[0] = (uint8_t)(p[x] >> 16), q[1] = (uint8_t)(p[x] >> 8), q[2] = (uint8_t)p[x];
    }
    cairo_surface_destroy(w->shot), w->wide = g_malloc((size_t)w->h), w->out = g_malloc0((size_t)((w->w + 7) / 8 * w->h));
    if (!dots_make(rgb, w->w, w->h, w->l, w->nl, w->pic, w->np, w->b, w->nb, row, w->dark ? DOTS_DARK : 0, one, w->wide)) rows_bits(one, w->w, w->h, w->out);
    g_free(rgb), g_free(one), g_free(row), g_idle_add(dots_done, w);
    return 0;
}
static void images(engine *e, int on) { if (e->with.images) webkit_settings_set_auto_load_images(webkit_web_view_get_settings(e->view), on); }
static gboolean dots_done(gpointer d) {
    struct work *w = d;
    engine *e = w->e;
    const int each = (w->w + 7) / 8;
    if (w->edition == e->p.edition && w->w == e->w && w->h == e->h && w->dark == e->dark && !e->fresh) {
        const int a = e->scrolls && w->place ? e->top : 0, b = e->scrolls && w->place + w->h < e->p.rows ? e->low : w->h;
        for (int y = a; y < b; y++) paper_paint(&e->p, w->place + y, w->out + y * each, (y >= w->clean0 && y < w->clean1) || !w->wide[y]);
        known(e, w, 1);
        if (!e->seen) e->seen = 1, tell_page(e, e->p.place), images(e, 1); else tell_page(e, -1);
        tell_rows(e);
        if (e->field_due) e->field_due = 2;
        if (getenv("NEAR_LOG")) fprintf(e->log, "%.0f painted %d\n", now() - e->begun, w->place);
    }
    g_free(w->l), g_free(w->pic), g_free(w->number), g_free(w->b), g_free(w->out), g_free(w->wide), w->busy = 0, tell_loading(e), think(e);
    return 0;
}
static void look(engine *e, int place, int his) {
    e->looks++;
    e->work.his = his, e->home = his, e->looked_at = place;
    ask(e, looked, "near.look(%d, %d, %g, %d, %d)", place, his, e->size / 100., e->w, e->h);
}
/* Where the window has to stand to show this row whole. */
static int place_for(const engine *e, int row) {
    const int step = e->size % 100 ? e->size / 50 : e->size / 100, last = MAX(0, e->p.rows - e->h);
    int p = row >= e->p.place ? row - e->top - EDGE : row - e->low + EDGE + 1;
    p = CLAMP(p, 0, last);
    return p == last ? p : p / step * step;
}

/* ---- typing: WebKit tells where the cursor stands and what is around it, and takes letters ---- */

typedef struct { WebKitInputMethodContext parent; engine *e; } Pen;
typedef struct { WebKitInputMethodContextClass parent; } PenClass;
G_DEFINE_TYPE(Pen, pen, WEBKIT_TYPE_INPUT_METHOD_CONTEXT)
static engine *of(WebKitInputMethodContext *c) { return ((Pen *)c)->e; }
static void pen_area(WebKitInputMethodContext *c, int x, int y, int w, int h) { engine *e = of(c); e->cx = x, e->cy = y, e->cw = w, e->ch = h, e->field_due = MAX(e->field_due, 1), soon(e); }
static void pen_around(WebKitInputMethodContext *c, const char *s, guint n, guint cursor, guint other) {
    engine *e = of(c);
    const guint a = MIN(MIN(cursor, other), n), b = MIN(MAX(cursor, other), n);
    g_free(e->before), g_free(e->after), e->before = g_strndup(s, a), e->after = g_strndup(s + b, n - b), e->field_due = MAX(e->field_due, 1), soon(e);
}
static void pen_focus(WebKitInputMethodContext *c) { engine *e = of(c); e->field_due = MAX(e->field_due, 1), e->field_until = now() + ENTERS, soon(e); }
static void pen_preedit(WebKitInputMethodContext *c, gboolean on) { (void)c, (void)on; }
static gboolean pen_keys(WebKitInputMethodContext *c, GdkEventKey *k) { (void)c, (void)k; return FALSE; }
static void pen_class_init(PenClass *k) {
    WebKitInputMethodContextClass *c = &k->parent;
    c->notify_cursor_area = pen_area, c->notify_surrounding = pen_around, c->notify_focus_in = c->notify_focus_out = pen_focus, c->set_enable_preedit = pen_preedit, c->filter_key_event = pen_keys;
}
static void pen_init(Pen *p) { p->e = 0; }

static void field_is(engine *e, char *s) {
    message m = {.n = 0};
    const int kind = s ? number(&s) : 0;
    e->field_due = 0;
    if (!kind) { if (e->field) e->field = 0, put(&m, 0, 1), put(&m, 0, 1), put(&m, (unsigned)e->typed, 4), say(FIELD, m.b, m.n); if (now() < e->field_until) e->field_due = 1, e->field_at = now() + 100; return; } /* WebKit says that a field gets the cursor before the page knows it: so we ask again */
    const int x = number(&s), y = number(&s), w = number(&s), h = number(&s), in = e->cy + e->ch > y && e->cy < y + h && e->cx >= x - 4 && e->cx <= x + w + 4;
    const char *b = kind == 5 ? "" : or_nothing(e->before), *a = kind == 5 ? "" : or_nothing(e->after);
    if (strlen(b) > 200) { b += strlen(b) - 200; while ((*b & 0xc0) == 0x80) b++; }
    const int opens = now() < e->tapped + ENTERS && (e->on_field || !e->field); /* he tapped it, or something that led him into it (the sign for a search) */
    if (opens) e->tapped = 0;
    e->field = kind, put(&m, (unsigned)kind, 1), put(&m, (unsigned)opens, 1), put(&m, (unsigned)e->typed, 4);
    put_box(&m, e->cx, e->cy + e->stood, 0, in ? e->ch : 0), put_box(&m, x, y + e->stood, w, h), put_text(&m, b, 200), put_text(&m, a, 200), say(FIELD, m.b, m.n);
}

static void event(engine *e, GdkEvent *v) { gdk_event_set_device(v, v->type == GDK_KEY_PRESS || v->type == GDK_KEY_RELEASE ? gdk_seat_get_keyboard(gdk_display_get_default_seat(gdk_display_get_default())) : gdk_seat_get_pointer(gdk_display_get_default_seat(gdk_display_get_default()))); (void)e; gtk_main_do_event(v), gdk_event_free(v); }
static void finger(engine *e, GdkEventType t, int x, int y) {
    GdkEvent *v = gdk_event_new(t);
    GdkWindow *w = gtk_widget_get_window(GTK_WIDGET(e->view));
    if (t == GDK_MOTION_NOTIFY) v->motion.window = g_object_ref(w), v->motion.time = (guint32)now(), v->motion.x = v->motion.x_root = x, v->motion.y = v->motion.y_root = y;
    else v->button.window = g_object_ref(w), v->button.time = (guint32)now(), v->button.x = v->button.x_root = x, v->button.y = v->button.y_root = y, v->button.button = 1, v->button.state = t == GDK_BUTTON_RELEASE ? GDK_BUTTON1_MASK : 0;
    event(e, v);
}
static void key(engine *e, guint sym, guint state) {
    GdkKeymapKey *k = 0;
    int n = 0;
    guint16 code = 0;
    if (gdk_keymap_get_entries_for_keyval(gdk_keymap_get_for_display(gdk_display_get_default()), sym, &k, &n) && n) code = (guint16)k[0].keycode;
    g_free(k);
    for (int up = 0; up < 2; up++) {
        GdkEvent *v = gdk_event_new(up ? GDK_KEY_RELEASE : GDK_KEY_PRESS);
        v->key.window = g_object_ref(gtk_widget_get_window(GTK_WIDGET(e->view))), v->key.time = (guint32)now(), v->key.state = state, v->key.keyval = sym, v->key.hardware_keycode = code, event(e, v);
    }
}
static void named_key(engine *e, const char *s) { /* names as in line/PROTOCOL.md: Enter, Alt+Left ... */
    static const struct { const char *name; guint sym; } all[] = {{"Enter", GDK_KEY_Return}, {"Backspace", GDK_KEY_BackSpace}, {"Delete", GDK_KEY_Delete}, {"Tab", GDK_KEY_Tab}, {"Esc", GDK_KEY_Escape}, {"Left", GDK_KEY_Left}, {"Right", GDK_KEY_Right}, {"Up", GDK_KEY_Up}, {"Down", GDK_KEY_Down},
        {"Home", GDK_KEY_Home}, {"End", GDK_KEY_End}, {"PageUp", GDK_KEY_Page_Up}, {"PageDown", GDK_KEY_Page_Down}, {"Space", GDK_KEY_space}};
    guint state = 0;
    for (const char *plus; (plus = strchr(s, '+')) && plus[1]; s = plus + 1)
        state |= g_str_has_prefix(s, "Shift") ? GDK_SHIFT_MASK : g_str_has_prefix(s, "Alt") ? GDK_CONTROL_MASK : g_str_has_prefix(s, "Ctrl") || g_str_has_prefix(s, "Cmd") ? GDK_CONTROL_MASK : 0; /* (a word at a time is Ctrl here) */
    for (size_t i = 0; i < G_N_ELEMENTS(all); i++) if (!strcmp(s, all[i].name)) { key(e, all[i].sym, state); return; }
    if (s[0] && !s[1]) key(e, gdk_unicode_to_keyval((guint32)s[0]), state);
}

/* ---- what he does ---- */

static void nothing(engine *e, char *s) { (void)e, (void)s; }
static void pressed_is(engine *e, char *s) {
    message m = {.n = 0};
    if (!s || !number(&s)) return;
    const int x0 = number(&s), y0 = number(&s), x1 = number(&s), y1 = number(&s);
    put_box(&m, x0, y0 + e->stood, x1 - x0, y1 - y0), say(PRESSED, m.b, m.n);
}
static void taps(engine *e, char *s) {
    if (!s) return;
    for (int i = 0; i < 5; i++) number(&s);
    const int x = number(&s), y = number(&s);
    e->on_field = number(&s);
    gtk_widget_grab_focus(GTK_WIDGET(e->view));
    finger(e, GDK_MOTION_NOTIFY, x, y), finger(e, GDK_BUTTON_PRESS, x, y), finger(e, GDK_BUTTON_RELEASE, x, y);
    e->touched = now(), e->stirred = 1, e->stirs_at = now() + 60, e->patience = CALM, e->tapped = now(), e->field_due = 1, e->field_at = 0;
    if (e->on_field) e->field_until = now() + ENTERS;
}
static void marks_are(engine *e, char *s) {
    message m = {.n = 0};
    if (!s) return;
    char *link = strstr(s, SPLIT);
    const int all = number(&s), n = MIN(all, 200);
    put(&m, 0, 1), put(&m, (unsigned)n, 2);
    for (int i = 0; i < n; i++) { const int x0 = number(&s), y0 = number(&s), x1 = number(&s), y1 = number(&s); put_box(&m, x0, y0 + e->stood, x1 - x0, y1 - y0); }
    put_text(&m, link ? link + 1 : "", 4000), say(MARKED, m.b, m.n);
}
static void words_are(engine *e, char *s) {
    static message m;
    char **part = g_strsplit(or_nothing(s), SPLIT, 3);
    const int n = (int)g_strv_length(part);
    (void)e, m.n = 0;
    for (int i = 0; i < 3; i++) put_text(&m, i < n ? part[i] : "", i ? 4000 : 50000);
    say(WORDS_ARE, m.b, m.n), g_strfreev(part);
}
static void reads_are(engine *e, char *s) {
    static message m;
    s = s ? s : "";
    (void)e;
    for (int left = MIN((int)strlen(s), 100000), n; ; s += n, left -= n) {
        n = MIN(left, 30000);
        while (n > 0 && n < left && (s[n] & 0xc0) == 0x80) n--;
        char *piece = g_strndup(s, (gsize)n);
        m.n = 0, put(&m, n < left, 1), put_text(&m, piece, 30000), say(READS, m.b, m.n), g_free(piece);
        if (n >= left) return;
    }
}

/* What he typed: an address, or words to look for. 0: an address of a kind that is not opened here. */
static char *address(const char *s) {
    while (*s == ' ') s++;
    if (g_regex_match_simple("^https?://[^\\s/]", s, G_REGEX_CASELESS, 0)) return g_strdup(s);
    if (g_regex_match_simple("^(?!localhost:)[a-z][a-z.+-]*:(?!\\d+(/|$))\\S", s, G_REGEX_CASELESS, 0)) return 0;
    if (g_regex_match_simple("^(localhost|[^\\s/:?#]+\\.[^\\s/:?#.]+|\\[[0-9a-f:]+\\])(:\\d+)?([/?#]\\S*)?$", s, G_REGEX_CASELESS, 0)) return g_strconcat("https://", s, NULL);
    char *q = g_uri_escape_string(s, 0, FALSE), *all = g_strconcat("https://duckduckgo.com/html/?q=", q, NULL);
    g_free(q);
    return all;
}
static void goes(engine *e, const char *s) {
    while (*s == ' ') s++;
    if (!*s) { webkit_web_view_load_uri(e->view, "about:blank"); return; }
    char *to = address(s);
    if (to) webkit_web_view_load_uri(e->view, to); else sentence("Only addresses of websites can be opened here.", 0);
    g_free(to);
}
static void does(engine *e, int what) {
    if (what == 1 && e->coming) webkit_web_view_stop_loading(e->view); /* he still has the page to which that would bring him */
    else if (what == 1) { if (webkit_web_view_can_go_back(e->view)) webkit_web_view_go_back(e->view); else say(LEAVE, "", 0); }
    else if (what == 2) webkit_web_view_go_forward(e->view);
    else if (what == 3) { const char *url = webkit_web_view_get_uri(e->view); if (url && !full(e, url)) e->needy = g_slist_prepend(e->needy, g_strdup(url)); webkit_web_view_reload(e->view); }
    else if (what == 4) webkit_web_view_stop_loading(e->view);
    else if (what == 5 || what == 7) sentence("This needs your computer, and it isn't connected.", 0);
    else if (what == 6) e->field_due = 1, ask(e, nothing, "ink.leave()");
    else if (what == 8) ask(e, reads_are, "near.all(), ink.reads()");
}
static void do_one(engine *e, deed *d) {
    const int *n = d->n, x = n[1], y = n[2] - e->stood;
    switch (d->what) {
    case TOUCH: e->touched = now(), ask(e, pressed_is, "near.press(%d, %d)", x, y); break;
    case TAP: ask(e, taps, "near.press(%d, %d)", x, y); break;
    case HOLD: ask(e, marks_are, "near.hold(%d, %d)", x, y); break;
    case HOLD_TO: ask(e, marks_are, "near.hold_to(%d, %d)", x, y); break;
    case HOLD_OFF: ask(e, nothing, "ink.hold_off()"); break;
    case WORDS: ask(e, words_are, "near.words()"); break;
    case DO: does(e, n[0]); break;
    case GRAB: ask(e, nothing, "near.grab(%d, %d, %d, %d, %d)", x, y, n[3], n[4], n[5]); break;
    case LARGER: e->told_flags = -1, tell_page(e, e->p.place), sentence("Two fingers can't make a page larger here. Aa makes the letters larger.", 0); break;
    case TYPE: g_signal_emit_by_name(e->pen, "committed", d->text); break;
    case REPLACE: if (n[1]) g_signal_emit_by_name(e->pen, "delete-surrounding", -n[1], (guint)n[1]); if (d->text[0]) g_signal_emit_by_name(e->pen, "committed", d->text); break;
    case KEY: named_key(e, d->text); break;
    case MOVE: for (int i = abs(n[1]); i > 0; i--) key(e, n[1] > 0 ? GDK_KEY_Right : GDK_KEY_Left, 0); for (int i = abs(n[2]); i > 0; i--) key(e, n[2] > 0 ? GDK_KEY_Down : GDK_KEY_Up, 0); break;
    default: break;
    }
    if (d->what == TYPE || d->what == REPLACE || d->what == KEY || d->what == MOVE) e->typed = n[0], e->field_due = MAX(e->field_due, 1), e->touched = now(), e->stirred = 1, e->stirs_at = now() + 60, e->patience = CALM;
}
/* These need the window where the finger is: the row has to be in it. */
static int needs_place(const deed *d) { return d->what == TOUCH || d->what == TAP || d->what == HOLD || d->what == HOLD_TO || d->what == GRAB; }

/* ---- what next: the most urgent thing, and one at a time ---- */

static gboolean on_time(gpointer d) { engine *e = d; e->next_id = 0, think(e); return 0; }
static void letters_are(engine *e, char *s) {
    const char *url = webkit_web_view_get_uri(e->view);
    const int n = s ? number(&s) : LITTLE;
    if (n >= LITTLE || !url || !strcmp(url, "about:blank")) return;
    if (!one_of(e->heavy, url)) { e->needy = g_slist_prepend(e->needy, g_strdup(url)), sentence("There is little to read on this page in its simpler form. It is opened again in its full form ...", 0), webkit_web_view_load_uri(e->view, url); return; }
    if (n < 10) sentence("This website needs more than this Kindle can do alone. It can be opened when your computer is connected.", 1);
}
static void later(engine *e, double ms) { if (e->next_id) g_source_remove(e->next_id); e->next_id = g_timeout_add((guint)MAX(ms, 1), on_time, e); }
static void soon(engine *e) { later(e, 1); }
static void think(engine *e) {
    const double t = now();
    if (e->start_due && e->open && !e->loading) e->start_due = 0, tell_start(e);
    if (e->asks || !e->w) return;
    deed *d = g_queue_peek_head(&e->deeds);
    if (d && needs_place(d) && !e->fresh && !e->seen && !e->work.busy) { /* the page under his finger is only a picture: its half in WebKit has ended */
        if (d->what == TAP) sentence("This page has ended. Load it again to go on.", 0);
        g_queue_pop_head(&e->deeds), g_free(d->text), g_free(d), soon(e);
        return;
    }
    if (d && !(needs_place(d) && (e->fresh || !e->seen))) {
        if (needs_place(d)) {
            const int y = d->n[2] - e->stood;
            if ((uint32_t)d->n[0] != e->p.edition) { g_queue_pop_head(&e->deeds), g_free(d->text), g_free(d), soon(e); return; }
            if ((y < e->top || y >= e->low) && e->scrolls) { if (!e->work.busy) look(e, e->p.place, 1); return; }
        }
        g_queue_pop_head(&e->deeds), do_one(e, d), g_free(d->text), g_free(d), soon(e);
        return;
    }
    if (e->work.busy || !e->open) return;
    if (e->fresh && !e->painted && t < e->committed + UNPAINTED) { later(e, 50); return; } /* the window still shows the page of before */
    if (e->fresh) { if (t >= e->stirs_at) look(e, e->back_to, 1); else later(e, e->stirs_at - t); return; }
    if (!e->seen) return;
    tell_rows(e);
    if (e->unread && !e->loading) { e->unread = 0, ask(e, letters_are, "near.letters(%d)", LITTLE); return; }
    if (e->field_due && t >= e->field_at) { ask(e, field_is, "near.field()"); return; }
    const int leaving = e->with.rest && e->coming;               /* the next page needs the Kindle: of this one only what he sees and has not got */
    if (!leaving && e->rests && e->stirred && t >= e->stirs_at) { e->stirred = 0, e->patience = t < e->touched + HURRY ? CALM : MIN(PATIENCE, e->patience * 2), paper_dirty(&e->p, e->p.place, e->p.place + e->h), look(e, e->p.place, 1); return; }
    if (e->looks > ENOUGH && t < e->rested + CALM * 20) { later(e, e->rested + CALM * 20 - t); return; } /* a page that never comes to rest: the Kindle does */
    e->rested = t;
    const int row = e->scrolls ? paper_due(&e->p) : -1;
    if (leaving && !((row >= e->p.place && row < e->p.place + e->h) || (row >= e->p.want && row < e->p.want_to))) return; /* (when it does not come, on_loading() goes on here) */
    if (row >= 0) {
        const int p = place_for(e, row);
        if (p == e->looked_at && p == e->stood) { slot *s = &e->p.s[row % STORE]; if (s->row == row) s->clean = 1; else e->looked_at = -1; soon(e); return; } /* looked at from there already: it does not get better */
        look(e, p, p == e->p.place && e->rests);
        return;
    }
    if (e->rests && e->scrolls && !e->home) { look(e, e->p.place, 1); return; }
    if (e->stirred || e->field_due) later(e, MIN(e->stirred ? e->stirs_at : INFINITY, e->field_due ? e->field_at : INFINITY) - t);
}

/* ---- what the app says ---- */

static void shape(engine *e, int dark, int size, int w, int h) {
    const int other = w != e->w || h != e->h || size != e->size, light = dark != e->dark;
    if (w < 200 || h < 200 || w > WIDEST || h > WIDEST || size < 100 || size > 400) return;
    e->dark = dark, e->size = size, e->w = w, e->h = h;
    if (other) gtk_window_resize(GTK_WINDOW(e->window), w, h), gtk_widget_set_size_request(GTK_WIDGET(e->view), w, h), webkit_web_view_set_zoom_level(e->view, size / 100.);
    if ((other || light) && (e->seen || e->fresh)) e->fresh = 1, e->seen = 0, e->stirs_at = now() + (other ? CALM : 0);
}
static void leaves(engine *e) { while (!g_queue_is_empty(&e->deeds)) { deed *o = g_queue_pop_head(&e->deeds); g_free(o->text), g_free(o); } } /* what he did on the page before means nothing any more */
static void hears(engine *e, int type, char *s) {
    char *all = s;
    if (type != GOT) e->looks = 0;
    deed d = {.what = type};
    switch (type) {
    case HERE: {
        const int version = number(&s), dark = number(&s), size = number(&s), w = number(&s), h = number(&s); const uint32_t edition = (uint32_t)strtoul(s, &s, 10); const int place = number(&s);
        (void)version, shape(e, dark, size, w, h), e->open = 1, paper_here(&e->p, edition), g_free(e->grabs), e->grabs = 0, e->told_flags = -1, e->field_due = 1, e->told_loading = 100; /* he begins with that */
        if (edition == e->p.edition && e->seen) e->p.place = CLAMP(place, 0, MAX(0, e->p.rows - e->h));
        const char *url = webkit_web_view_get_uri(e->view);
        if (!url || !strcmp(url, "about:blank")) e->start_due = 1; else if (e->seen) tell_page(e, edition == e->p.edition ? -1 : e->p.place);
        tell_loading(e);
        break; }
    case AWAY: e->open = 0, tell_loading(e); break;
    case FULL: e->needy = g_slist_prepend(e->needy, g_strdup(s)); break;
    case PLAIN: e->heavy = g_slist_prepend(e->heavy, g_strdup(s)); break;
    case AT: {
        const uint32_t edition = (uint32_t)strtoul(s, &s, 10); const int place = number(&s), speed = number(&s), how = number(&s);
        if (edition != e->p.edition) break;
        if (speed) e->p.down = speed > 0;
        if (place != e->p.place) e->home = 0, e->patience = CALM;
        e->p.place = CLAMP(place, 0, MAX(0, e->p.rows - e->h)), e->rests = !how;
        break; }
    case WANT: { const uint32_t edition = (uint32_t)strtoul(s, &s, 10); const int a = number(&s), b = number(&s); if (edition == e->p.edition) paper_wants(&e->p, now(), a, b); break; }
    case GOT: paper_got(&e->p, (uint32_t)strtoul(s, &s, 10)), tell_rows(e); return;
    case GO: leaves(e), e->told_loading = 1 /* front.c has said it already */, goes(e, s), tell_loading(e); break;
    default: {
        if (type == DO && atoi(s) <= 4) { leaves(e), does(e, atoi(s)); break; } /* back, forward, again, stop: they do not wait for the page he leaves */
        static const int numbers[] = {[TOUCH] = 4, [TAP] = 4, [HOLD] = 4, [HOLD_TO] = 4, [HOLD_OFF] = 0, [WORDS] = 0, [DO] = 1, [TYPE] = 1, [KEY] = 1, [REPLACE] = 2, [MOVE] = 3, [GRAB] = 6, [LARGER] = 5};
        if (type < TOUCH || type > LARGER) return;
        for (int i = 0; i < numbers[type]; i++) d.n[i] = i ? number(&s) : (int)strtoul(s, &s, 10);
        if (*s == ' ' && numbers[type]) s++;
        d.text = g_strdup(s), g_queue_push_tail(&e->deeds, g_memdup2(&d, sizeof d)); }
    }
    (void)all, soon(e);
}
static gboolean reads(GIOChannel *io, GIOCondition c, gpointer d) {
    engine *e = d;
    uint8_t b[8192];
    const ssize_t n = read(0, b, sizeof b);
    (void)io, (void)c;
    if (n <= 0) exit(0);                                         /* front.c has gone, and so do we */
    g_byte_array_append(e->in, b, (guint)n);
    while (e->in->len >= HEAD) {
        const uint8_t *p = e->in->data;
        const guint k = p[0] | (guint)p[1] << 8 | (guint)p[2] << 16 | (guint)p[3] << 24;
        if (k > 65536) exit(1);
        if (e->in->len < HEAD + k) break;
        char *s = g_strndup((const char *)p + HEAD, k);
        if (p[4] == CHANNEL) hears(e, p[5], s);
        g_free(s), g_byte_array_remove_range(e->in, 0, HEAD + k);
    }
    return 1;
}

/* ---- what WebKit says ---- */

/* Whatever brings another page (an address, a link, back, a form), WebKit says so here at once, and also when it is over, whether something came or not. */
static void on_loading(GObject *v, GParamSpec *s, gpointer d) {
    engine *e = d;
    (void)v, (void)s, e->loading = e->coming = webkit_web_view_is_loading(e->view);
    if (!e->loading && e->seen) e->told_flags = -1, tell_page(e, -1), images(e, 1); /* what he has is the page now */
    tell_loading(e), soon(e);
}
static void on_progress(GObject *v, GParamSpec *s, gpointer d) { (void)v, (void)s, tell_loading(d); }
static gboolean on_draw(GtkWidget *v, cairo_t *c, gpointer d) { engine *e = d; (void)v, (void)c; if (!e->paints && now() > e->committed + STALE) e->painted = 1; return FALSE; }
/* Another page is here. Where he was stays with the one he leaves. */
static void turns_to(engine *e, WebKitBackForwardListItem *to) {
    static const char PLACE[] = "place";
    if (e->item && e->seen) g_object_set_data(G_OBJECT(e->item), PLACE, GINT_TO_POINTER(e->p.place + 1));
    e->back_to = e->with.place && to && to != e->item ? GPOINTER_TO_INT(g_object_get_data(G_OBJECT(to), PLACE)) - 1 : -1; /* (the same one: loaded again) */
    g_set_object(&e->item, to);
}
static void on_load(WebKitWebView *v, WebKitLoadEvent w, gpointer d) {
    engine *e = d;
    if (w == WEBKIT_LOAD_STARTED) { /* also when the one before was still on its way */
        e->loading = e->coming = 1, e->stopped = 0, e->begun = now();
        if (e->late_id) g_source_remove(e->late_id), e->late_id = 0;
    }
    if (w == WEBKIT_LOAD_STARTED || w == WEBKIT_LOAD_REDIRECTED) webkit_settings_set_enable_javascript_markup(webkit_web_view_get_settings(v), full(e, webkit_web_view_get_uri(v)));
    if (w == WEBKIT_LOAD_STARTED) {
        const long left = room();
        webkit_settings_set_enable_page_cache(webkit_web_view_get_settings(v), e->with.pages && left > KEEP_ROOM), images(e, 0);
        if (getenv("NEAR_LOG")) fprintf(e->log, "%ld KB free: the page he leaves is %s\n", left, e->with.pages && left > KEEP_ROOM ? "kept" : "not kept");
    }
    if (w == WEBKIT_LOAD_COMMITTED) {
        const char *url = webkit_web_view_get_uri(v);
        turns_to(e, webkit_back_forward_list_get_current_item(webkit_web_view_get_back_forward_list(v)));
        e->painted = 0, e->committed = now(), e->unread = !full(e, url), e->coming = 0, e->asks = 0, e->asked++, e->seen = 0, e->patience = CALM, e->stood = 0, e->looked_at = -1, e->rests = 1;
        if (!url || !strcmp(url, "about:blank")) e->fresh = 0, e->start_due = 1; else e->start_due = 0, e->fresh = 1, e->stirs_at = now() + FIRST;
        field_is(e, 0), e->tapped = 0, e->field_due = 1; /* the field of the page before is gone with it */
    }
    if (w == WEBKIT_LOAD_FINISHED && !e->ready) { e->ready = 1, say(WHO, "", 0); } /* the empty page: all its processes run, and it is what lies before his first address */
    if (w == WEBKIT_LOAD_FINISHED) { e->loading = 0, e->stirred = 1, e->stirs_at = now(); if (e->fresh) e->stirs_at = now(); if (e->seen) tell_page(e, -1); }
    if (getenv("NEAR_LOG")) fprintf(e->log, "%.0f load %d\n", now() - e->begun, w);
    tell_loading(e), soon(e);
}
static gboolean on_fail(WebKitWebView *v, WebKitLoadEvent w, char *url, GError *err, gpointer d) {
    engine *e = d;
    char line[400];
    (void)v, (void)w, (void)url;
    if (g_error_matches(err, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED) || g_error_matches(err, WEBKIT_POLICY_ERROR, WEBKIT_POLICY_ERROR_FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE)) return TRUE;
    const size_t n = strlen(err->message);
    snprintf(line, sizeof line, "This page didn't open: %s%s", err->message, n && err->message[n - 1] == '.' ? "" : ".");
    sentence(!g_network_monitor_get_network_available(g_network_monitor_get_default()) ? "There is no Wi-Fi. Connect the Kindle and open the page again."
           : g_error_matches(err, G_RESOLVER_ERROR, G_RESOLVER_ERROR_NOT_FOUND) ? "This address was not found. Is it spelled correctly?"
           : err->domain == G_RESOLVER_ERROR ? "This address could not be looked up. The Wi-Fi may have no internet." : line, !e->seen);
    return TRUE;
}
static gboolean on_tls(WebKitWebView *v, char *url, GTlsCertificate *c, GTlsCertificateFlags f, gpointer d) { (void)v, (void)url, (void)c, (void)f; sentence("This website can't prove that it is the right one, so it was not opened.", !((engine *)d)->seen); return TRUE; }
static void on_stirs(WebKitUserContentManager *m, WebKitJavascriptResult *r, gpointer d) {
    engine *e = d;
    (void)m;
    char *s = jsc_value_to_string(webkit_javascript_result_get_js_value(r));
    const int here = !strcmp(s, "here");                         /* WebKit has painted the page: it can be looked at */
    g_free(s);
    if (here) { if (e->fresh) e->painted = 1, e->stirs_at = now(), soon(e); return; }
    if (!e->stirred) e->stirred = 1, e->stirs_at = now() + (now() < e->touched + HURRY ? 60 : e->patience), soon(e);
}
static GtkWidget *on_create(WebKitWebView *v, WebKitNavigationAction *a, gpointer d) { /* a page that a page opens takes its place */
    (void)d, webkit_web_view_load_uri(v, webkit_uri_request_get_uri(webkit_navigation_action_get_request(a)));
    return 0;
}
static gboolean on_policy(WebKitWebView *v, WebKitPolicyDecision *p, WebKitPolicyDecisionType t, gpointer d) {
    (void)d;
    if (t == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION) { /* into an app that a phone would have: twitter:// */
        const char *to = webkit_uri_request_get_uri(webkit_navigation_action_get_request(webkit_navigation_policy_decision_get_navigation_action(WEBKIT_NAVIGATION_POLICY_DECISION(p))));
        if (!g_regex_match_simple("^(https?|about|data|blob|javascript):", or_nothing(to), G_REGEX_CASELESS, 0)) { webkit_policy_decision_ignore(p); return TRUE; }
        return FALSE;
    }
    if (t == WEBKIT_POLICY_DECISION_TYPE_RESPONSE && !webkit_response_policy_decision_is_main_frame_main_resource(WEBKIT_RESPONSE_POLICY_DECISION(p))
        && !same_house(webkit_uri_request_get_uri(webkit_response_policy_decision_get_request(WEBKIT_RESPONSE_POLICY_DECISION(p))), webkit_web_view_get_uri(v))) { if (getenv("NEAR_LOG")) fprintf(stderr, "left out: %.80s\n", webkit_uri_request_get_uri(webkit_response_policy_decision_get_request(WEBKIT_RESPONSE_POLICY_DECISION(p)))); webkit_policy_decision_ignore(p); return TRUE; } /* somebody else's page in this page: mostly something to buy, or a film, and there is no room for them here */
    if (t == WEBKIT_POLICY_DECISION_TYPE_RESPONSE && !webkit_response_policy_decision_is_mime_type_supported(WEBKIT_RESPONSE_POLICY_DECISION(p))) { sentence("This is a file, not a page. It can be opened when your computer is connected.", 0), webkit_policy_decision_ignore(p); return TRUE; }
    return FALSE;
}
/* What a page asks in a window of its own is told to him, and answered with no, as the computer does it: only "Leave this page?" is what he has just asked for. */
static gboolean no_dialog(WebKitWebView *v, WebKitScriptDialog *s, gpointer d) {
    (void)v, (void)d;
    WebKitScriptDialogType t = webkit_script_dialog_get_dialog_type(s);
    if (t == WEBKIT_SCRIPT_DIALOG_BEFORE_UNLOAD_CONFIRM) webkit_script_dialog_confirm_set_confirmed(s, TRUE);
    else {
        if (t == WEBKIT_SCRIPT_DIALOG_CONFIRM) webkit_script_dialog_confirm_set_confirmed(s, FALSE);
        sentence(webkit_script_dialog_get_message(s), 0);
    }
    return TRUE;
}
static gboolean no_permission(WebKitWebView *v, WebKitPermissionRequest *r, gpointer d) { (void)v, (void)d, webkit_permission_request_deny(r); return TRUE; }
static gboolean no_menu(void) { return TRUE; }
static gboolean on_gone(WebKitWebView *v, WebKitWebProcessTerminationReason why, gpointer d) {
    engine *e = d;
    const char *url = webkit_web_view_get_uri(v);
    const int stays = !e->seen;
    e->asks = 0, e->asked++, e->seen = e->fresh = e->loading = e->coming = 0, e->work.edition = 0 /* dots that are still being made */, tell_loading(e);
    if (why == WEBKIT_WEB_PROCESS_EXCEEDED_MEMORY_LIMIT && full(e, url)) { e->heavy = g_slist_prepend(e->heavy, g_strdup(url)), sentence("This page is too large for this Kindle. It is opened in a simpler form ...", stays), webkit_web_view_load_uri(v, url); return FALSE; }
    sentence(why == WEBKIT_WEB_PROCESS_EXCEEDED_MEMORY_LIMIT ? "This page is too large for the Kindle alone. It can be opened when your computer is connected." : "This page can't be shown here. It can be opened when your computer is connected.", stays);
    return FALSE;
}

/* ---- the beginning ---- */

static void filter_is(GObject *store, GAsyncResult *r, gpointer m) {
    WebKitUserContentFilter *f = webkit_user_content_filter_store_save_finish(WEBKIT_USER_CONTENT_FILTER_STORE(store), r, 0);
    if (f) webkit_user_content_manager_add_filter(m, f), webkit_user_content_filter_unref(f);
}
static char *file(const char *name) { char *s = 0; if (!g_file_get_contents(name, &s, 0, 0)) { fprintf(stderr, "%s is missing\n", name); exit(1); } return s; }
int main(int c, char **a) {
    static engine E;
    engine *e = &E;
    const char *without = or_nothing(getenv("NEAR_WITHOUT"));
    if (c < 2 || !gtk_init_check(&c, &a)) { fputs("engine FOLDER, with a screen\n", stderr); return 1; }
    e->log = stderr, e->in = g_byte_array_new(), e->size = 200, e->patience = CALM, e->rests = 1, e->told_flags = -1, e->told_loading = 100, setvbuf(stderr, 0, _IOLBF, 0), g_queue_init(&e->deeds);
    e->with.pages = !strstr(without, "pages"), e->with.place = !strstr(without, "place"), e->with.images = !strstr(without, "images"), e->with.rest = !strstr(without, "rest"), e->back_to = -1;
    if (!strstr(without, "motion")) g_object_set(gtk_settings_get_default(), "gtk-enable-animations", FALSE, NULL); /* pages that ask are told that he wants no motion */
    paper_new(&e->p, 1072, 1448, 1448, 0), e->p.edition = 1u << 30 | (g_random_int() >> 3), e->p.number = g_random_int() >> 1; /* by chance: what is left from before means nothing */
    char *data = g_build_filename(a[1], "data", NULL), *cache = g_build_filename(a[1], "cache", NULL), *jar = g_build_filename(a[1], "cookies", NULL);
    WebKitWebsiteDataManager *keeps = webkit_website_data_manager_new("base-data-directory", data, "base-cache-directory", cache, NULL);
    WebKitMemoryPressureSettings *press = webkit_memory_pressure_settings_new();
    webkit_memory_pressure_settings_set_memory_limit(press, 230), webkit_memory_pressure_settings_set_conservative_threshold(press, .4), webkit_memory_pressure_settings_set_strict_threshold(press, .6), webkit_memory_pressure_settings_set_kill_threshold(press, 1.2), webkit_memory_pressure_settings_set_poll_interval(press, 5);
    WebKitWebContext *x = g_object_new(WEBKIT_TYPE_WEB_CONTEXT, "website-data-manager", keeps, "memory-pressure-settings", press, NULL);
    webkit_web_context_set_cache_model(x, WEBKIT_CACHE_MODEL_DOCUMENT_BROWSER), webkit_web_context_set_spell_checking_enabled(x, FALSE);
    webkit_cookie_manager_set_persistent_storage(webkit_website_data_manager_get_cookie_manager(keeps), jar, WEBKIT_COOKIE_PERSISTENT_STORAGE_SQLITE), webkit_website_data_manager_set_itp_enabled(keeps, TRUE);
    WebKitUserContentManager *m = webkit_user_content_manager_new();
    if (!strstr(without, "fonts")) { /* the letters of a page's own would come over the Wi-Fi, and its words wait for them */
        static const char rule[] = "[{\"trigger\": {\"url-filter\": \".*\", \"resource-type\": [\"font\"]}, \"action\": {\"type\": \"block\"}}]";
        char *filters = g_build_filename(a[1], "filters", NULL);
        GBytes *b = g_bytes_new_static(rule, sizeof rule - 1);
        webkit_user_content_filter_store_save(webkit_user_content_filter_store_new(filters), "fonts", b, 0, filter_is, m), g_bytes_unref(b), g_free(filters);
    }
    char *names = g_strescape(without, 0), *told = g_strdup_printf("globalThis.WITHOUT = \"%s\";", names);
    webkit_user_content_manager_add_script(m, webkit_user_script_new_for_world(told, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME, WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, "ink", 0, 0)), g_free(names), g_free(told);
    static const char *const files[] = {"/usr/share/near/near.js", "/usr/share/near/chrome.js"};
    for (int i = 0; i < 2; i++) webkit_user_content_manager_add_script(m, webkit_user_script_new_for_world(file(files[i]), WEBKIT_USER_CONTENT_INJECT_TOP_FRAME, WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, "ink", 0, 0));
    webkit_user_content_manager_add_style_sheet(m, webkit_user_style_sheet_new("::-webkit-scrollbar { display: none !important; }", WEBKIT_USER_CONTENT_INJECT_ALL_FRAMES, WEBKIT_USER_STYLE_LEVEL_USER, 0, 0));
    webkit_user_content_manager_register_script_message_handler_in_world(m, "stirs", "ink"), g_signal_connect(m, "script-message-received::stirs", G_CALLBACK(on_stirs), e);
    WebKitSettings *s = webkit_settings_new();
    g_object_set(s, "hardware-acceleration-policy", WEBKIT_HARDWARE_ACCELERATION_POLICY_NEVER, "enable-webgl", FALSE, "enable-webaudio", FALSE, "enable-media", FALSE, "enable-smooth-scrolling", FALSE, "enable-back-forward-navigation-gestures", FALSE,
                 "enable-dns-prefetching", FALSE, "enable-html5-database", FALSE, "default-font-family", "Liberation Sans", "serif-font-family", "Liberation Serif", "sans-serif-font-family", "Liberation Sans", "monospace-font-family", "Liberation Mono",
                 "user-agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1", "enable-write-console-messages-to-stdout", g_getenv("NEAR_LOG") != 0, NULL);
    e->view = g_object_new(WEBKIT_TYPE_WEB_VIEW, "web-context", x, "user-content-manager", m, "settings", s, NULL);
    e->pen = g_object_new(pen_get_type(), "input-purpose", GTK_INPUT_PURPOSE_FREE_FORM, NULL), ((Pen *)e->pen)->e = e, webkit_web_view_set_input_method_context(e->view, e->pen);
    g_signal_connect(e->view, "load-changed", G_CALLBACK(on_load), e), g_signal_connect(e->view, "load-failed", G_CALLBACK(on_fail), e), g_signal_connect(e->view, "load-failed-with-tls-errors", G_CALLBACK(on_tls), e);
    g_signal_connect(e->view, "draw", G_CALLBACK(on_draw), e), g_signal_connect(e->view, "notify::is-loading", G_CALLBACK(on_loading), e), g_signal_connect(e->view, "notify::estimated-load-progress", G_CALLBACK(on_progress), e), g_signal_connect(e->view, "create", G_CALLBACK(on_create), e), g_signal_connect(e->view, "decide-policy", G_CALLBACK(on_policy), e);
    g_signal_connect(e->view, "script-dialog", G_CALLBACK(no_dialog), e), g_signal_connect(e->view, "permission-request", G_CALLBACK(no_permission), e), g_signal_connect(e->view, "web-process-terminated", G_CALLBACK(on_gone), e);
    g_signal_connect(e->view, "context-menu", G_CALLBACK(no_menu), e), g_signal_connect(e->view, "run-file-chooser", G_CALLBACK(no_menu), e), g_signal_connect(e->view, "print", G_CALLBACK(no_menu), e);
    e->window = gtk_window_new(GTK_WINDOW_TOPLEVEL), gtk_window_set_decorated(GTK_WINDOW(e->window), FALSE), gtk_window_set_default_size(GTK_WINDOW(e->window), 1072, 1448);
    gtk_container_add(GTK_CONTAINER(e->window), GTK_WIDGET(e->view)), webkit_web_view_set_zoom_level(e->view, 2), gtk_widget_show_all(e->window), gtk_widget_grab_focus(GTK_WIDGET(e->view));
    while (gtk_events_pending()) gtk_main_iteration();
    gdk_window_focus(gtk_widget_get_window(e->window), GDK_CURRENT_TIME);
    g_io_add_watch(g_io_channel_unix_new(0), G_IO_IN | G_IO_HUP, reads, e);
    webkit_web_view_load_uri(e->view, "about:blank"), gtk_main();
    return 0;
}
