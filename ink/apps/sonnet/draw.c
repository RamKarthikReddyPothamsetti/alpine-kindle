/* draw.c: what he sees of Sonnet, and where each thing is. Places and sizes are those of v1.0; all looks come from kit/ and from text/talk.c. */
#include "sonnet.h"
#include "crab.h"
#include <stdio.h>
#include <string.h>
#include <time.h>
enum { UNDO_W = 170, SAYS_PX = 30, NAME_Y = TOP + LINE_H + 40 };
static const char *const tool_name[DOS] = {"Copy", "Ask", "Share", "Rename", "Share", "Remove"};

/* ---- where things are ---- */

static int has_line(const sonnet *s) { return s->page != LIST || s->says[0]; }
box says_box(const sonnet *s) { return (box){0, TOP, ink_all(s->a).w, LINE_H}; }
static box undo_box(const sonnet *s) { return (box){ink_all(s->a).w - KIT.edge - UNDO_W, TOP + 2, UNDO_W, LINE_H - 4}; }
box window_box(const sonnet *s) {
    int y = TOP + (has_line(s) ? LINE_H : 0);
    box free = ink_free(s->a);
    return (box){0, y, free.w, free.h - (s->page == TALK ? TYPE_ROOM : 0) - y};
}
box type_box(const sonnet *s) { return (box){text_left(s->a), s->page == RENAME ? NAME_Y : ink_free(s->a).h - TYPE_ROOM + 8, text_wide(s->a), TYPE_H}; }
box row_box(const sonnet *s, int i) { return (box){0, i * KIT.row_one, ink_all(s->a).w, KIT.row_one}; }
int paper_rows(const sonnet *s) {
    int h = window_box(s).h, rows = s->page == LIST ? s->k.many * KIT.row_one : s->page == TALK && s->said.t.len ? 2 * PAD + talk_rows(&s->said) * TALK_ROW : 0;
    return rows > h ? rows : h;
}
kit_field type_field(const sonnet *s) { return (kit_field){.at = type_box(s), .text = s->typed, .hint = s->page == RENAME ? "A name for this talk" : "Ask Sonnet", .cursor = s->keys ? s->line.cur : -1}; }
static kit_head head(const sonnet *s) {
    if (s->page == RENAME) return (kit_head){.title = "Rename", .tool = {0, "Cancel", "Save"}, .w = ink_all(s->a).w};
    return (kit_head){.title = "Sonnet", .tool = {0, 0, s->page == TALK && s->answering && s->computer ? "Stop" : "+ New talk"}, .w = ink_all(s->a).w};
}

/* ---- what lies over the paper ---- */

static paper glass(const sonnet *s) { paper p = page_paper(s->a, ink_free(s->a).h); return p.clip = ink_free(s->a), p; }
static kit_menu menu_of(const sonnet *s, const char *tool[DOS]) {
    for (int i = 0; i < s->menu_n; i++) tool[i] = tool_name[s->menu[i]];
    return (kit_menu){.thing = s->thing, .tool = tool, .n = s->menu_n, .w = 330};
}
box over_box(const sonnet *s) {
    const char *tool[DOS];
    paper g = glass(s);
    kit_menu m = menu_of(s, tool);
    return s->asks ? kit_ask_changed(&g, &(kit_ask){.thing = s->thing}) : s->menu_n ? kit_menu_changed(&g, &m) : s->word_until ? s->word_at : (box){0, 0, 0, 0};
}
static void over(const sonnet *s, paper *p) {
    const char *tool[DOS];
    paper q = glass(s);
    q.px = p->px, q.clip = p->clip;
    if (s->asks) kit_ask_draw(&q, &(kit_ask){.thing = s->thing});
    else if (s->menu_n) {
        kit_menu m = menu_of(s, tool);
        box all = q.clip, b = kit_menu_box(&q, &m), t = s->thing;
        if (s->row < 0) q.clip = box_cut(all, b.y > t.y ? (box){0, t.y + t.h, q.w, q.h} : (box){0, 0, q.w, t.y}); /* no ring around words: the grey shows what is meant */
        kit_menu_draw(&q, &m), q.clip = all;
    } else if (s->word_until) kit_words(&q, "Copied", s->word_at.x + s->word_at.w / 2, s->word_at.y + s->word_at.h / 2);
}

/* ---- the list ---- */

static void when_words(char *out, size_t room, time_t t) {
    struct tm a, b, c;
    time_t now = time(0), was = now - 86400;
    localtime_r(&t, &a), localtime_r(&now, &b), localtime_r(&was, &c);
    if (a.tm_year == b.tm_year && a.tm_yday == b.tm_yday) strftime(out, room, "%H:%M", &a);
    else if (a.tm_year == c.tm_year && a.tm_yday == c.tm_yday) snprintf(out, room, "yesterday");
    else strftime(out, room, a.tm_year == b.tm_year ? "%-d %b" : "%-d %b %Y", &a);
}
int hunts(const sonnet *s) { return s->page == LIST && !s->k.many && !s->k.raw_n && !s->computer; }
static void list_rows(const sonnet *s, paper *p, int from, int to) {
    if (!s->k.many) kit_empty(p, (box){0, -from, p->w, 600}, s->computer || s->k.raw_n ? "No talks yet. Tap + New talk to begin one." : "Your talks are on your computer. It isn't connected.", CRAB_X);
    if (hunts(s)) act_draw(p, ACT_WIFI, s->hunt.picture, p->w / 2, HUNT_FOOT - from, HUNT_DOT);
    for (int i = from / KIT.row_one; i < s->k.many && row_box(s, i).y < to; i++) {
        const talk_item *t = &s->k.item[i];
        char when[40];
        when_words(when, sizeof when, t->when);
        kit_row_draw(p, row_box(s, i).y - from, from, &(kit_row){.name = t->title[0] ? t->title : "Untitled", .right = t->waits && !s->computer ? "waiting" : when, .last = i == s->k.many - 1});
    }
}

/* ---- a talk ---- */

static void talk_strip(sonnet *s, paper *p, int from, int to) {
    if (!s->said.t.len) {
        const box b = {0, -from, p->w, 600};
        if (s->fresh) {} else if (s->computer) kit_waits(p, b, "This talk is on its way from your computer.");
        else kit_empty(p, b, "This talk is on your computer. It isn't connected.", CRAB_X);
        return;
    }
    kit_bare(p, (box){0, 0, p->w, PAD + talk_rows(&s->said) * TALK_ROW + PAD / 2 - from}); /* the squares are only where nothing is written */
    talk_draw(&s->said, p, text_left(s->a), PAD - from, from - PAD, to - PAD);
}

/* ---- both ---- */

void sonnet_strip(ink_app *a, paper *p, int from, int to) { sonnet *s = a->me; if (s->page == LIST) { list_rows(s, p, from, to); if (hunts(s) && s->hunt.act) { box b = act_box(ACT_WIFI, p->w / 2, HUNT_FOOT, HUNT_DOT); ink_look(a, INK_FILM, (box){b.x, b.y - from, b.w, b.h}); } } else if (s->page == TALK) talk_strip(s, p, from, to); }
void sonnet_draw(ink_app *a, paper *p, box part) {
    sonnet *s = a->me;
    char fit[400];
    if (part.y < TOP) {
        kit_head h = head(s);
        kit_header(p, &h);
        if (s->act.act) act_draw(p, s->act.act - 1, s->act.picture, CRAB_X, crab_feet(), ACT_DOT), ink_look(a, INK_FILM, act_box(s->act.act - 1, CRAB_X, crab_feet(), ACT_DOT));
        else if (s->page != RENAME) crab_draw(p, s->waves - 1);
        if (s->waves) ink_look(a, INK_FILM, crab_box());
    }
    if (has_line(s) && part.y < TOP + LINE_H && part.y + part.h > TOP) {
        int at = keep_find(&s->k, s->id), says = s->says[0] != 0, x = s->page == LIST ? KIT.edge : text_left(a); /* over a talk it stands where its words begin */
        const char *t = says ? s->says : at >= 0 ? s->k.item[at].title : "New talk";
        kit_bare(p, says_box(s));
        kit_fit(says ? KIT_BOLD : KIT_PLAIN, SAYS_PX, t, p->w - 2 * x - (s->undo[0] ? UNDO_W + 20 : 0), fit, sizeof fit), kit_text(p, says ? KIT_BOLD : KIT_PLAIN, SAYS_PX, x, TOP + 12, fit, kit_now()->text);
        if (s->undo[0]) kit_button(p, undo_box(s), "Undo", KIT_FREE);
    }
    if (s->page == TALK) kit_bare(p, (box){0, ink_free(a).h - TYPE_ROOM, p->w, TYPE_ROOM});
    if (s->page != LIST) { kit_field f = type_field(s); kit_field_draw(p, &f); }
    over(s, p);
}
int sonnet_hit(sonnet *s, int x, int y, int row, box *dark, int *which) {
    const char *tool[DOS];
    paper g = glass(s);
    *which = 0, *dark = (box){0, 0, 0, 0};
    if (s->asks) return kit_ask_hit(&g, &(kit_ask){.thing = s->thing}, x, y, dark) == 1 ? HIT_YES : HIT_NO; /* beside it is no, too */
    if (s->menu_n) { kit_menu m = menu_of(s, tool); return (*which = kit_menu_hit(&g, &m, x, y, dark)) < 0 ? HIT_NONE : HIT_MENU; }
    if (row >= 0) {
        if (s->page != LIST) return HIT_PAPER;
        if ((*which = row / KIT.row_one) >= s->k.many) return HIT_NONE;
        *dark = row_box(s, *which);
        return HIT_ROW;
    }
    if (s->undo[0] && !kit_hit(undo_box(s), x, y)) { *dark = undo_box(s); return HIT_UNDO; }
    kit_field f = type_field(s);
    if (s->page != LIST && (*which = kit_field_hit(&f, x, y)) >= 0) return HIT_TYPE;
    kit_head h = head(s);
    if (s->page != RENAME && box_has(crab_box(), x, y)) return HIT_CRAB;
    int part = y < TOP ? kit_header_hit(&h, x, y, dark) : -1;
    if (part < 1) return part ? HIT_NONE : HIT_BACK;
    if (s->page == RENAME) return part == 2 ? HIT_CANCEL : HIT_SAVE;
    return s->page == TALK && s->answering && s->computer ? HIT_STOP : HIT_NEW;
}
