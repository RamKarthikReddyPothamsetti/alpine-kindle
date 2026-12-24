#include <math.h>
#include <string.h>
#include <sys/mman.h>
#include "ink.h"
enum { PUT_FILM = 1, PUT_PICTURE, PUT_CLOCK, PUT_SHELL, SAY_PLACE = 1, SAY_GOT, SAY_LOST, SAY_COVER, SAY_STOP, OLD_WORD_MS = 5000 };
enum { LEAD = 94, LATE = 200, GOT_EVERY = 16384, BEHIND_MS = 1200, HOPE_MS = 600 }; /* ms: half of what a dot needs; more than this and it is left out; a word that says "earlier" counts after so long; so long a new place waits for its first pictures before the page is shown there */
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};

static int say(ink *k, int type, const void *d, int n) { return k->share.up && line_say(&k->share.line, LINE_FILM, type, d, n); }
static double at(const film *f, double now) { return f->place + (f->runs ? (now - f->since) * f->speed / 100 : 0); }
static const app *owner(const film *f, const ink *k) { return f->app >= 0 && !box_empty(f->at) ? &k->apps[f->app] : 0; }
/* The box of the picture as he holds it, and on the glass: in the middle of its place. */
static box held(const film *f) {
    int turned = f->turned, w = turned ? f->high : f->wide, h = turned ? f->wide : f->high;
    return (box){f->at.x + (f->at.w - w) / 2, f->at.y + (f->at.h - h) / 2, w, h};
}
static box on_glass(const film *f) {
    box b = held(f);
    return f->turned ? (box){WIRE_W - b.y - b.h, b.x, b.h, b.w} : b;
}
static int sees(const ink *k) { /* the page with the film is what he sees, and nothing of Ink lies over it */
    const film *f = &k->film;
    const app *a = owner(f, k);
    return a && f->app == k->front && a->state == OPEN && a->page >= 0 && !a->fresh && !k->due && !k->sheet && !k->cards && !k->zoom.is && !k->night && !k->old && a->turned == f->turned && k->turned == a->turned;
}

void film_open(ink *k) { k->film.app = k->film.stream = -1; }
/* The store is given back when no film is open. */
static void drop(film *f) {
    if (f->store) munmap(f->store, FILM_STORE), f->store = 0;
    f->stream = -1, f->runs = f->whole = f->again = f->later = f->many = f->primes = 0, f->in.skip = 1; /* the rest of a picture that is half here has no place any more */
}
/* The page itself where the film has not come, or is smaller than its place. */
static void hope_ends(ink *k) {
    if (!k->film.hopes) return;
    k->film.hopes = 0;
    if (sees(k)) view_show(k, k->film.at, VIEW_RESTS);
}
static void say_place(ink *k) {
    film *f = &k->film;
    const app *a = owner(f, k);
    uint8_t m[11] = {0};
    if (a) {
        box b = f->turned ? (box){0, 0, f->at.h, f->at.w} : f->at;
        int rate = (int)fmin(f->fields == 4 ? 240 : f->turned ? 150 : 160, 40000 / glass_film_ms(&k->glass, b)); /* more whole pictures than that nobody can draw in time */
        put16(m, (unsigned)f->at.w), put16(m + 2, (unsigned)f->at.h), m[4] = (uint8_t)f->turned, m[5] = (uint8_t)f->fields, put16(m + 6, (unsigned)rate), put16(m + 8, FILM_STORE >> 10), m[10] = (uint8_t)f->id;
    }
    f->placed = say(k, SAY_PLACE, m, sizeof m), f->covered = -1;
}
void film_place(ink *k, int i, const wire *m) {
    film *f = &k->film;
    box b = box_cut(m->at, wire_page(m->value == 1));
    if (!m->kind) { /* it stands at once, and not when the computer has heard of it. What the computer said before it heard that is old: the number tells */
        uint8_t n = (uint8_t)(f->stops + 1);
        if (f->app == i) { f->place = at(f, ink_now(k)), f->runs = 0; if (say(k, SAY_STOP, &n, 1)) f->stops = n, f->stopped = ink_now(k); }
        return;
    }
    if (box_empty(b) || b.w < 64 || b.h < 64 || (m->kind != 1 && m->kind != 4)) { film_gone(k, i); return; }
    if (f->app == i && f->id == m->id && f->fields == m->kind && f->turned == (m->value == 1) && !memcmp(&f->at, &b, sizeof b)) return; /* as before: it goes on */
    if (f->app != i || f->id != m->id) film_gone(k, f->app); else hope_ends(k);
    f->place = at(f, ink_now(k)), f->runs = f->many = f->primes = 0, f->in.skip = 1, f->stream = -1; /* what is in store was made for the place as it was */
    f->app = i, f->id = m->id, f->at = b, f->fields = m->kind, f->turned = m->value == 1, f->whole = f->again = f->later = 0, f->placed = 0;
    f->hopes = k->share.up && k->share.line.here ? ink_now(k) + HOPE_MS : 0;
}
void film_gone(ink *k, int i) {
    film *f = &k->film;
    if (i < 0 || f->app != i) return;
    hope_ends(k), f->app = -1, f->at = (box){0, 0, 0, 0}, drop(f), say_place(k), glass_film_end(&k->glass);
}
void film_line(ink *k) {
    film *f = &k->film;
    f->place = at(f, ink_now(k)), f->runs = f->many = f->placed = f->in.n = 0, f->in.skip = 1, f->stream = -1; /* half a message never gets its end; what is on the glass stays there */
}

/* ---- what comes ---- */

static void lost(ink *k) { uint8_t s = (uint8_t)k->film.stream; if (say(k, SAY_LOST, &s, 1)) k->film.stream = -1; else k->film.expected = -1; }
static void begins(ink *k, const uint8_t *d) {
    film *f = &k->film;
    int fields = d[1], w = (int)get16(d + 4), h = (int)get16(d + 6), was = f->stream;
    const app *a = owner(f, k);
    if (!a || fields != f->fields || w % 16 || h % 2 || w < 16 || h < 2 || w > (f->turned ? f->at.h : f->at.w) || h > (f->turned ? f->at.w : f->at.h)) return;
    if (!f->store && (f->store = mmap(0, FILM_STORE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0)) == MAP_FAILED) { f->store = 0; return; }
    if (w != f->wide || h != f->high) {
        box old = f->whole ? held(f) : (box){0, 0, 0, 0};
        f->whole = f->later = 0, f->wide = w, f->high = h;
        if (!box_empty(old) && sees(k)) view_show(k, old, VIEW_RESTS);
    }
    f->stream = d[0], f->size = w * h / 8 / fields, f->slots = FILM_STORE / f->size < FILM_SLOTS ? FILM_STORE / f->size : FILM_SLOTS;
    f->first = f->many = f->expected = f->fresh = f->shown = f->left = f->behind_n = 0, f->primes = fields, f->in.skip = 1, f->said = ink_now(k);
    if (was < 0) f->runs = 0;
    memset(f->last, 0, sizeof f->last);
}
static void clock_says(ink *k, const uint8_t *d, int n) {
    film *f = &k->film;
    double now = ink_now(k), ms = get32(d + 4), off = ms - at(f, now);
    if (d[0] != f->stream || (n > 8 && d[8] != f->stops && now < f->stopped + OLD_WORD_MS)) return;
    if (f->runs && d[1] && off < -20) { /* held up on the way? only if all say so for a while */
        if (!f->behind_n++ || off > f->behind) f->behind = off;
        if (f->behind_n == 1) f->behind_since = now;
        if (now - f->behind_since < BEHIND_MS || f->behind_n < 3) return;
        ms = at(f, now) + f->behind;
    }
    f->behind_n = 0, f->runs = d[1] != 0, f->speed = (int)get16(d + 2), f->place = ms, f->since = now;
    if (owner(f, k)) apps_say(k, f->app, (wire){.what = WIRE_CLOCK, .kind = f->runs, .id = f->id, .value = (int)ms, .more = f->speed, .at = f->wide ? held(f) : f->at});
}
/* Packed: a byte c above 127 leaves c - 127 bytes of the field as they were, one below is followed by c + 1 bytes, each XORed. Any part of it may be missing yet. */
static void picture(ink *k, const uint8_t *d, int n, int first, int more) {
    film *f = &k->film;
    if (first) {
        f->in.skip = n < 12 || d[0] != f->stream || d[1] >= f->fields;
        if (f->in.skip) return;
        if ((int)get32(d + 4) != f->expected || f->many == f->slots) { f->in.skip = 1, lost(k); return; }
        f->in.field = d[1], f->in.ms = get32(d + 8), f->in.at = f->in.plain = f->in.n = 0, d += 12, n -= 12, f->fresh += 18;
    }
    if (f->in.skip) return;
    uint8_t *to = f->last + f->in.field * f->size;
    f->fresh += n;
    while (n > 0) {
        if (!f->in.plain) {
            int c = *d++; n--;
            if (c > 127) f->in.at += c - 127; else f->in.plain = c + 1;
            if (f->in.at + f->in.plain > f->size) { f->in.skip = 1, lost(k); return; }
            continue;
        }
        int m = f->in.plain < n ? f->in.plain : n;
        for (int i = 0; i < m; i++) to[f->in.at + i] ^= d[i];
        f->in.at += m, f->in.plain -= m, d += m, n -= m;
    }
    if (more) return;
    f->in.skip = 1;
    if (f->in.at != f->size || f->in.plain) { lost(k); return; }
    int s = (f->first + f->many++) % f->slots;
    f->slot[s].ms = f->in.ms, f->slot[s].field = (uint8_t)f->in.field, memcpy(f->store + (long)s * f->size, to, (size_t)f->size), f->expected++;
}
void film_hears(ink *k, int type, const uint8_t *d, int n, int more) {
    film *f = &k->film;
    int first = !f->in.n; /* parts of one message come one after the other: a channel is a queue */
    f->in.n = more;
    if (type >= HALF_OWN) { half_hears(k, LINE_FILM, type, d, n, more); return; }
    if (type == PUT_PICTURE) { picture(k, d, n, first, more); f->in.n = more; return; }
    if (!first || more) return;
    if (type == PUT_FILM && n >= 12) begins(k, d);
    else if (type == PUT_CLOCK && n >= 8) clock_says(k, d, n);
    else if (type == PUT_SHELL) f->placed = f->stops = 0, half_tell(k, LINE_FILM, (wire){.what = WIRE_TALKED, .kind = 2}, -1);
}

/* ---- what goes to the glass ---- */

/* In this box of the page the dots of p take the place of the film's own. p begins at at_x, at_y of the page; a dot there that is `clear` leaves the film as it is. */
static void lay(film *f, int field, box over, const paper *p, int at_x, int at_y, int clear) {
    box all = held(f);
    int step = f->fields == 4 ? 2 : 1, fx = step == 2 ? FX[field] : 0, fy = step == 2 ? FY[field] : 0;
    over = box_cut(over, all), over.x -= all.x, over.y -= all.y; /* now as he holds the picture; in dots of the glass: */
    box g = f->turned ? (box){f->wide - over.y - over.h, over.x, over.h, over.w} : over;
    for (int y = g.y; y < g.y + g.h; y++) {
        if ((y - fy) % step) continue;
        uint8_t *row = f->out + (y - fy) / step * (f->wide / step / 8);
        for (int x = g.x; x < g.x + g.w; x++) {
            if ((x - fx) % step) continue;
            int i = (x - fx) / step, px = all.x + (f->turned ? y : x), py = all.y + (f->turned ? f->wide - 1 - x : y), dot = p->px[(long)(py - at_y) * p->stride + px - at_x];
            if (dot == clear) continue;
            row[i >> 3] = (uint8_t)((row[i >> 3] & ~(128 >> (i & 7))) | (dot < 128 ? 128 >> (i & 7) : 0));
        }
    }
}
/* What lies over the film: what the app says (OVER), and the arrow of the mouse. */
static const uint8_t *with_cover(ink *k, const uint8_t *bits, int field) {
    enum { CLEAR = 128 };
    film *f = &k->film;
    uint8_t dots[KIT_ARROW_W * KIT_ARROW_H];
    paper page = ink_paper(k, k->screen), arrow = {dots, KIT_ARROW_W, KIT_ARROW_H, KIT_ARROW_W, {0, 0, KIT_ARROW_W, KIT_ARROW_H}};
    int x, y, seen = mouse_seen(k, &x, &y);
    box over = k->apps[f->app].cover, tip = {x - KIT_ARROW_TIP, y - KIT_ARROW_TIP, seen ? KIT_ARROW_W : 0, KIT_ARROW_H};
    if (box_empty(box_cut(over, held(f))) && box_empty(box_cut(tip, held(f)))) return bits;
    memcpy(f->out, bits, (size_t)f->size);
    lay(f, field, over, &page, 0, 0, -1);
    if (seen) memset(dots, CLEAR, sizeof dots), kit_arrow(&arrow, KIT_ARROW_TIP, KIT_ARROW_TIP), lay(f, field, tip, &arrow, tip.x, tip.y, CLEAR);
    return f->out;
}
/* 0: it is on its way to the glass, or never will be. Else when to try again. */
static double to_glass(ink *k, const uint8_t *bits, int field) {
    film *f = &k->film;
    double again = glass_film(&k->glass, on_glass(f), f->fields, field, with_cover(k, bits, field));
    if (again > 0) return again;
    uint8_t *on = f->on + field * f->size;
    if (on != bits) memcpy(on, bits, (size_t)f->size);
    f->whole |= 1 << field, f->again &= ~(1 << field), f->later &= ~(1 << field);
    if (glass_film_owes(&k->glass)) f->again |= 1, f->next = ink_now(k) + glass_film_ms(&k->glass, on_glass(f)) / 2;
    return 0;
}
void film_later(ink *k) { k->film.later = k->film.whole; }
static int comes(const film *f) { return f->runs && f->many; }
void film_again(ink *k) { film *f = &k->film; if (f->whole) f->again = f->whole, f->next = 0; }
box film_live(const ink *k) { return sees(k) && k->film.whole == (1 << k->film.fields) - 1 ? held(&k->film) : (box){0, 0, 0, 0}; }
/* Without its first pictures, how large it will be is not known: then it is all of its place, but not for long. */
box film_begins(const ink *k) {
    const film *f = &k->film;
    if (!sees(k) || f->whole == (1 << f->fields) - 1) return (box){0, 0, 0, 0};
    return f->stream >= 0 && f->many ? held(f) : f->hopes ? f->at : (box){0, 0, 0, 0};
}
void film_draw(const ink *k, int i, paper *p) {
    const film *f = &k->film;
    if (f->app != i || !f->whole || !owner(f, k)) return;
    const box b = held(f), part = box_cut(b, p->clip);
    const int turned = f->turned, step = f->fields == 4 ? 2 : 1, wide = f->wide / step / 8;
    for (int y = part.y; y < part.y + part.h; y++) {
        uint8_t *row = p->px + (long)y * p->stride;
        for (int x = part.x; x < part.x + part.w; x++) {
            int gx = turned ? f->wide - 1 - (y - b.y) : x - b.x, gy = turned ? x - b.x : y - b.y, field = step == 1 ? 0 : gy & 1 ? gx & 1 ? 1 : 3 : gx & 1 ? 2 : 0;
            gx /= step, gy /= step;
            if (f->whole >> field & 1) row[x] = f->on[field * f->size + gy * wide + (gx >> 3)] >> (7 - (gx & 7)) & 1 ? 0 : 255;
        }
    }
}
/* The next one that is due, or 0. One that is too late is left out, if there are enough for all fields behind it. */
static int due(film *f, double now) {
    for (; f->many && !f->primes; f->first = (f->first + 1) % f->slots, f->many--, f->left++, f->total_left++) {
        double wait = f->slot[f->first].ms - (double)LEAD - at(f, now);
        if (!f->runs || wait > 0) return 0;
        if (-wait <= LATE || f->many <= f->fields) return 1;
    }
    return f->many > 0;
}
void film_turn(ink *k, double now) {
    film *f = &k->film;
    if (!owner(f, k)) return;
    int there = sees(k);
    if (!f->placed && k->share.up && k->share.line.here && k->apps[f->app].turned == f->turned && k->apps[f->app].page >= 0) say_place(k);
    if (f->placed && f->covered != !there) { uint8_t c = !there; if (say(k, SAY_COVER, &c, 1)) f->covered = c; }
    if (f->expected < 0 && f->stream >= 0) lost(k);
    if (f->hopes && (now >= f->hopes || f->whole == (1 << f->fields) - 1)) hope_ends(k);
    if (f->stream >= 0 && f->expected > 0 && (f->fresh >= GOT_EVERY || now - f->said >= 1000)) {
        uint8_t m[13] = {(uint8_t)f->stream};
        put32(m + 1, (uint32_t)f->expected - 1), put32(m + 5, (uint32_t)f->shown), put32(m + 9, (uint32_t)f->left);
        if (say(k, SAY_GOT, m, sizeof m)) f->fresh = 0, f->said = now;
    }
    if (!there) return;
    if (f->runs) k->active = now; /* he watches: the Kindle does not fall asleep */
    if (f->later && !comes(f)) f->again |= f->later, f->later = 0;
    if (now < f->next) return;
    f->next = 0;
    while (due(f, now)) {
        int s = f->first;
        double late = f->primes ? 0 : at(f, now) - (f->slot[s].ms - (double)LEAD);
        if ((f->next = to_glass(k, f->store + (long)s * f->size, f->slot[s].field)) > 0) return;
        f->first = (s + 1) % f->slots, f->many--, f->shown++, f->total++, f->late = fmax(f->late, late);
        if (f->primes && !--f->primes) f->fresh = GOT_EVERY; /* the computer waits for this before it lets the sound begin */
    }
    for (int i = 0; i < f->fields; i++) if (f->again >> i & 1 && !f->next && (f->next = to_glass(k, f->on + i * f->size, i)) > 0) return;
}
double film_next(const ink *k, double now) {
    const film *f = &k->film;
    double t = f->stream >= 0 && f->expected > 0 ? f->said + 1000 : 1e18;
    if (f->hopes) t = f->whole == (1 << f->fields) - 1 ? now : fmin(t, f->hopes);
    if (!sees(k)) return t;
    if (f->next > now) return fmin(t, f->next);
    if (f->again || (f->later && !comes(f)) || (f->primes && f->many)) return fmin(t, now);
    if (f->runs && f->many) t = fmin(t, now + (f->slot[f->first].ms - (double)LEAD - at(f, now)) * 100 / (f->speed > 0 ? f->speed : 100));
    return t;
}
