/* draw.c: what he sees of Sonnet, and where each thing is. Places and sizes are those of v1.0; all looks come from kit/ and from text/talk.c. */
#include "sonnet.h"
#include "../../crab/crab.h"
#include <stdio.h>
#include <string.h>
#include <time.h>
enum { UNDO_W = 170, SAYS_PX = 30, NAME_Y = TOP + LINE_H + 40 };
static const char *const tool_name[DOS] = {"Copy", "Ask", "Share", "Rename", "Share", "Delete"};

/* ---- where things are ---- */

static int has_line(const sonnet *s) { return s->page == RENAME || s->says[0]; } /* a talk has no title: it would say its first question once more (his, 25 Dec 2026) */
box says_box(const sonnet *s) { return (box){0, TOP, ink_all(s->a).w, LINE_H}; }
static box undo_box(const sonnet *s) { return (box){ink_all(s->a).w - KIT.edge - UNDO_W, TOP + 2, UNDO_W, LINE_H - 4}; }
box window_box(const sonnet *s) {
    int y = TOP + (has_line(s) ? LINE_H : 0);
    box free = ink_free(s->a);
    return (box){0, y, free.w, free.h - (s->page == TALK ? TYPE_ROOM : 0) - y};
}
enum { CHOICE_W = 280 };
box type_box(const sonnet *s) { return s->page == RENAME ? (box){text_left(s->a), NAME_Y, text_wide(s->a), TYPE_H} : (box){text_left(s->a), ink_free(s->a).h - TYPE_ROOM + 8, text_wide(s->a) - CHOICE_W - 14, TYPE_H}; }
box choice_box(const sonnet *s) { return (box){text_left(s->a) + text_wide(s->a) - CHOICE_W, ink_free(s->a).h - TYPE_ROOM + 8, CHOICE_W, TYPE_H}; }
int use_rows(const sonnet *s) { return s->used.at ? USE_H : 0; }
box row_box(const sonnet *s, int i) { return (box){0, use_rows(s) + i * KIT.row_one, ink_all(s->a).w, KIT.row_one}; }
int paper_rows(const sonnet *s) {
    int h = window_box(s).h, rows = s->page == LIST ? use_rows(s) + s->k.many * KIT.row_one : s->page == TALK && s->said.t.len ? 2 * PAD + talk_rows(&s->said) * TALK_ROW : 0;
    return rows > h ? rows : h;
}
kit_field type_field(const sonnet *s) { return (kit_field){.at = type_box(s), .text = s->typed, .hint = s->page == RENAME ? "A name for this talk" : "Ask Claude", .cursor = s->keys ? s->line.cur : -1}; }
static kit_head head(const sonnet *s) {
    if (s->page == RENAME) return (kit_head){.title = "Rename", .tool = {0, "Cancel", "Save"}, .w = ink_all(s->a).w};
    return (kit_head){.title = "Claude", .tool = {0, 0, s->page == TALK && s->answering && s->computer ? "Stop" : "+ New talk"}, .w = ink_all(s->a).w};
}

/* ---- what lies over the paper ---- */

static paper glass(const sonnet *s) { paper p = page_paper(s->a, ink_free(s->a).h); return p.clip = ink_free(s->a), p; }
static kit_menu menu_of(const sonnet *s, const char *tool[DOS]) {
    for (int i = 0; i < s->menu_n; i++) tool[i] = tool_name[s->menu[i]];
    return (kit_menu){.thing = s->thing, .tool = tool, .n = s->menu_n, .w = 330, .line = s->row < 0}; /* beside marked words, not beside a talk */
}
static const char *const model_name[MODELS] = {"Haiku", "Sonnet", "Opus"}, *const effort_name[EFFORTS] = {"Low", "Medium", "High", "Extra", "Max"};
static kit_pick pick_of(const sonnet *s, kit_group g[2]) {
    g[0] = (kit_group){"Model", model_name, MODELS, s->which.model}, g[1] = (kit_group){"Effort", effort_name, EFFORTS, s->which.effort};
    return (kit_pick){.thing = choice_box(s), .group = g, .n = 2};
}
/* The model's name, and five steps for how long it may think: as many are full as he has chosen. */
static void choice_draw(const sonnet *s, paper *p) {
    const box b = choice_box(s), f = kit_front(b, kit_deep(b.h));
    kit_button(p, b, "", KIT_FREE);
    kit_hand(p, model_name[s->which.model], (float)f.x + 20, (float)f.y + (float)f.h / 2 + 17, 34, KIT_LEFT);
    kit_pen k = kit_take(p, 71);
    k.calm = 1;
    for (int i = 0; i < EFFORTS; i++) {
        const float x = (float)(f.x + f.w - 88 + i * 15), foot = (float)f.y + (float)f.h / 2 + 18, h = (float)(10 + i * 7);
        kit_shape(&k, KIT_P({x, foot - h}, {x + 9, foot - h}, {x + 9, foot}, {x, foot}), 2.4f, i <= s->which.effort);
    }
}
box over_box(const sonnet *s) {
    const char *tool[DOS];
    paper g = glass(s);
    kit_group two[2];
    const kit_pick pick = pick_of(s, two);
    if (s->picks) return kit_pick_changed(&g, &pick);
    kit_menu m = menu_of(s, tool);
    return s->asks ? kit_ask_changed(&g, &(kit_ask){.thing = s->thing}) : s->menu_n ? kit_menu_changed(&g, &m) : s->word_until ? s->word_at : (box){0, 0, 0, 0};
}
static void over(const sonnet *s, paper *p) {
    const char *tool[DOS];
    paper q = glass(s);
    q.px = p->px, q.clip = p->clip;
    if (s->picks) { kit_group two[2]; const kit_pick pick = pick_of(s, two); kit_pick_draw(&q, &pick); }
    else if (s->asks) kit_ask_draw(&q, &(kit_ask){.thing = s->thing});
    else if (s->menu_n) {
        kit_menu m = menu_of(s, tool);
        kit_menu_draw(&q, &m);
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
/* How much of his account is used: the five hours and the week beside each other, each with its share, a bar, and when it begins anew. It goes away with the list. */
static void used_one(const sonnet *s, paper *p, int x, int w, int y, const char *name, int share, long anew, unsigned seed) {
    const time_t now = time(0), was = s->used.at, then = anew;
    char part[16], line[80] = "";
    struct tm d, today;
    localtime_r(&now, &today);
    if (anew && now >= then) share = 0, snprintf(line, sizeof line, "Starts with your next question"); /* that time is over, and nobody has asked since, as far as we know */
    else if (now - was > 3600) localtime_r(&was, &d), strftime(line, sizeof line, d.tm_yday == today.tm_yday && d.tm_year == today.tm_year ? "As of %H:%M" : "As of %-d %b, %H:%M", &d);
    else if (anew) localtime_r(&then, &d), strftime(line, sizeof line, then - now < 86400 ? "Resets at %H:%M" : "Resets %A, %H:%M", &d);
    snprintf(part, sizeof part, "%d%%", share);
    kit_hand(p, name, (float)x, (float)y + 46, KIT.label, KIT_LEFT), kit_hand(p, part, (float)(x + w), (float)y + 46, KIT.label, KIT_RIGHT);
    kit_pen k = kit_take(p, seed);
    k.calm = 1;
    const float top = (float)y + 62, foot = top + 24, left = (float)x + 2, right = (float)(x + w) - 2, at = left + (right - left) * (float)share / 100;
    kit_shape(&k, KIT_P({left, top}, {right, top}, {right, foot}, {left, foot}), KIT.pen_part, 0);
    if (share) kit_shape(&k, KIT_P({left, top}, {at < left + 5 ? left + 5 : at, top}, {at < left + 5 ? left + 5 : at, foot}, {left, foot}), KIT.pen_part, 1);
    if (line[0]) kit_type(p, KIT_PLAIN, KIT.time_px, x, y + 122, line, kit_now()->text);
}
static void used_draw(const sonnet *s, paper *p, int y) {
    const int gap = 56, w = (p->w - 2 * KIT.edge - gap) / 2, both = s->used.five >= 0 && s->used.week >= 0;
    if (s->used.five >= 0) used_one(s, p, KIT.edge, w, y, "5 hours", s->used.five, s->used.five_at, 811);
    if (s->used.week >= 0) used_one(s, p, KIT.edge + (both ? w + gap : 0), w, y, "This week", s->used.week, s->used.week_at, 821);
}
box crab_box(int move) { return crab_covers(move, CRAB_X, CRAB_FOOT, CRAB_BIG); }
box hunt_box(const sonnet *s) { return crab_covers(CRAB_SEARCHES, ink_all(s->a).w / 2, HUNT_FOOT, HUNT_BIG); }
int hunts(const sonnet *s) { return s->page == LIST && !s->k.many && !s->k.raw_n && !s->computer; }
static void list_rows(const sonnet *s, paper *p, int from, int to) {
    if (!s->k.many) kit_empty(p, (box){0, -from, p->w, 600}, s->computer || s->k.raw_n ? "No talks yet. Tap + New talk to begin one." : "Your talks are on your computer. It isn't connected.", CRAB_X);
    if (hunts(s)) {
        const int foot = HUNT_FOOT - from, middle = p->w / 2;
        kit_rule(p, middle - 300, middle + 300, foot + 3, KIT.pen_hold, 620);
        crab_draw(p, s->hunt.move ? s->hunt.move - 1 : -1, s->hunt.picture, middle, foot, HUNT_BIG);
    }
    if (use_rows(s) > from) used_draw(s, p, -from);
    for (int i = from > use_rows(s) ? (from - use_rows(s)) / KIT.row_one : 0; i < s->k.many && row_box(s, i).y < to; i++) {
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

void sonnet_strip(ink_app *a, paper *p, int from, int to) { sonnet *s = a->me; if (s->page == LIST) { list_rows(s, p, from, to); if (hunts(s) && s->hunt.move) { box b = hunt_box(s); ink_look(a, INK_FILM, (box){b.x, b.y - from, b.w, b.h}); } } else if (s->page == TALK) talk_strip(s, p, from, to); }
void sonnet_draw(ink_app *a, paper *p, box part) {
    sonnet *s = a->me;
    char fit[400];
    if (part.y < TOP) {
        kit_head h = head(s);
        kit_header(p, &h);
        if (s->page != RENAME) crab_draw(p, s->asleep ? CRAB_SLEEPS : s->crab.move - 1, s->asleep ? crab_pictures(CRAB_SLEEPS) - 1 : s->crab.picture, CRAB_X, CRAB_FOOT, CRAB_BIG);
        if (s->crab.move) ink_look(a, INK_FILM, crab_box(s->crab.move - 1));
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
    if (s->page == TALK) choice_draw(s, p);
    over(s, p);
}
int sonnet_hit(sonnet *s, int x, int y, int row, box *dark, int *which) {
    const char *tool[DOS];
    paper g = glass(s);
    *which = 0, *dark = (box){0, 0, 0, 0};
    if (s->picks) {
        kit_group two[2];
        const kit_pick pick = pick_of(s, two);
        *which = kit_pick_hit(&g, &pick, x, y, dark);
        return *which == -1 ? HIT_NONE : HIT_PICK;
    }
    if (s->asks) return kit_ask_hit(&g, &(kit_ask){.thing = s->thing}, x, y, dark) == 1 ? HIT_YES : HIT_NO; /* beside it is no, too */
    if (s->menu_n) { kit_menu m = menu_of(s, tool); return (*which = kit_menu_hit(&g, &m, x, y, dark)) < 0 ? HIT_NONE : HIT_MENU; }
    if (row >= 0) {
        if (s->page != LIST) return HIT_PAPER;
        if (row < use_rows(s) || (*which = (row - use_rows(s)) / KIT.row_one) >= s->k.many) return *which = 0, HIT_NONE;
        *dark = row_box(s, *which);
        return HIT_ROW;
    }
    if (s->undo[0] && !kit_hit(undo_box(s), x, y)) { *dark = undo_box(s); return HIT_UNDO; }
    if (s->page == TALK && !kit_hit(choice_box(s), x, y)) return *dark = choice_box(s), HIT_CHOICE;
    kit_field f = type_field(s);
    if (s->page != LIST && (*which = kit_field_hit(&f, x, y)) >= 0) return HIT_TYPE;
    kit_head h = head(s);
    if (s->page != RENAME && box_has(crab_box(CRAB_WAVES), x, y)) return HIT_CRAB;
    int part = y < TOP ? kit_header_hit(&h, x, y, dark) : -1;
    if (part < 1) return part ? HIT_NONE : HIT_BACK;
    if (s->page == RENAME) return part == 2 ? HIT_CANCEL : HIT_SAVE;
    return s->page == TALK && s->answering && s->computer ? HIT_STOP : HIT_NEW;
}
