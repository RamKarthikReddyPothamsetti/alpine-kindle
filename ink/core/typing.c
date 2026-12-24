#include <string.h>
#include "ink.h"
_Static_assert(WIRE_KEYS_TOP == QUICK_Y && WIRE_TURNED_KEYS_TOP == TURNED_QUICK_Y, "app.h promises the apps where the keyboard begins");
static box place(const ink *k) { box all = wire_page(k->turned); all.y = wire_keys_top(k->turned), all.h -= all.y; return all; }

void typing_open(ink *k, const char *words) { keys_open(&k->typing.k, words ? words : ""), k->typing.owner = k->typing.takes = -1; }
void typing_close(ink *k) { keys_close(&k->typing.k); }
/* Who has the keyboard now: an app, the open sheet, or nobody (-1). */
enum { SHEET = APPS };
static int writer(const ink *k) {
    if (k->cards || k->night) return -1;
    if (k->sheet && k->sheet->writes) return k->sheet->writes(k->sheet->me, 0, 0) ? SHEET : -1;
    return k->front >= 0 && k->apps[k->front].page >= 0 && k->apps[k->front].typed.kind ? k->front : -1;
}
int typing_there(const ink *k) { return writer(k) >= 0; }
double typing_next(const ink *k) { return k->typing.listens && !mouse_holds(k) ? keys_next(&k->typing.k) : 1e18; }
box typing_box(const ink *k) { return k->typing.listens ? keys_box(&k->typing.k) : (box){0, 0, 0, 0}; }

static void field(ink *k) { /* what stands around the cursor */
    char before[WIRE_TEXT] = "", after[WIRE_TEXT] = "";
    if (k->typing.owner == SHEET) k->sheet->writes(k->sheet->me, before, after);
    else {
        const app *a = &k->apps[k->typing.owner];
        memcpy(before, a->typed.text, sizeof before), before[a->typed.at] = 0;
        memcpy(after, a->typed.text + a->typed.at, sizeof after - (size_t)a->typed.at);
    }
    keys_show(&k->typing.k, k->typing.kind - 1, before, after);
}
static box draws(ink *k) { paper p = ink_paper(k, k->typing.page); p.clip = place(k); return keys_draw(&k->typing.k, &p); }
void typing_lies(ink *k) { keys_turn(&k->typing.k, k->turned); if (k->typing.owner >= 0) draws(k); }
static void shows(ink *k) { box b = draws(k); if (!box_empty(b) && !k->due && (!k->sheet || k->typing.owner == SHEET) && typing_there(k)) view_show(k, b, VIEW_PRESS); }

void typing_turn(ink *k) {
    typing *t = &k->typing;
    int owner = writer(k), kind = owner < 0 ? 0 : owner == SHEET ? 1 + KEYS_PROSE : k->apps[owner].typed.kind, listens = owner == SHEET || (owner >= 0 && !k->sheet);
    if (owner == t->owner && kind == t->kind && listens == t->listens) { if (owner >= 0) shows(k); return; } /* shows: the look may be another one now */
    int came_or_went = (owner < 0) != (t->owner < 0) || owner != t->owner;
    if (t->listens) keys_hide(&t->k);
    t->owner = owner, t->kind = kind, t->listens = listens;
    if (owner < 0) { if (!k->due && !k->cards && !k->night) view_show(k, place(k), VIEW_RESTS); return; }
    if (listens) field(k);
    if (came_or_went) keys_again(&t->k), draws(k);
    if (came_or_went && !k->due) view_show(k, place(k), VIEW_RESTS);
    else shows(k);
}
void typing_says(ink *k, int i) { if (k->typing.listens && k->typing.owner == i && k->apps[i].typed.kind == k->typing.kind) field(k), shows(k); }

static void gives(ink *k, int owner, const wire *m) {
    if (owner != SHEET) { apps_say(k, owner, *m); return; }
    ink_sheet_typed(k, m);
    if (k->typing.owner == SHEET && writer(k) == SHEET) field(k), shows(k); /* it answers at once */
}
static void tell(ink *k, const key_out *o, int n) {
    for (int i = 0; i < n; i++) {
        if (o[i].what == K_NONE || k->typing.owner < 0) continue;
        wire m = {.what = WIRE_TYPED, .kind = o[i].what, .value = o[i].n, .at = {o[i].dx, o[i].dy, 0, 0}};
        memcpy(m.text, o[i].text, sizeof o[i].text), gives(k, k->typing.owner, &m);
    }
    if (n && k->typing.owner >= 0 && k->typing.owner != SHEET) apps_settle(k, k->typing.owner);
}
void typing_finger(ink *k, const touch_raw *r, int n) {
    key_out out[8];
    for (int i = 0; i < n && k->typing.listens; i++) {
        touch_raw one = r[i];
        if (k->turned) one.x = r[i].y, one.y = WIRE_W - 1 - r[i].x; /* the keys, too, are counted as he holds them */
        if (one.down < 0) fingers_drop(&k->typing.k), one.down = 0; /* it is gone, and its key is not meant */
        tell(k, out, keys_touch(&k->typing.k, one, out));
    }
    if (n && k->typing.listens) shows(k);
}
void typing_time(ink *k) {
    key_out out[8];
    if (!k->typing.listens) return;
    tell(k, out, keys_time(&k->typing.k, mouse_clock(k, ink_now(k)), out)), shows(k);
}

/* ---- the keyboard of his computer ---- */

static void computer_key(ink *k, int to, const char *name) { /* what our own keyboard says in another way is said that way */
    static const struct { const char *name; wire m; } own[] = {{"Enter", {.kind = K_ENTER}}, {"Backspace", {.kind = K_DELETE, .value = 1}}, {"Left", {.kind = K_MOVE, .at = {-1, 0, 0, 0}}}, {"Right", {.kind = K_MOVE, .at = {1, 0, 0, 0}}},
        {"Up", {.kind = K_MOVE, .at = {0, -1, 0, 0}}}, {"Down", {.kind = K_MOVE, .at = {0, 1, 0, 0}}}};
    wire m = {.kind = K_KEY};
    for (size_t i = 0; i < sizeof own / sizeof *own; i++) if (!strcmp(name, own[i].name)) m = own[i].m;
    if (m.kind == K_KEY) snprintf(m.text, sizeof m.text, "%s", name);
    m.what = WIRE_TYPED, gives(k, to, &m);
}
/* What a finger does from the edge: Cmd+h is Home, and Esc is Back where no app (app.c makes it Back there) and no sheet that he types in hears it. */
static int is_ours(ink *k, const char *name) {
    int what = !strcmp(name, "Cmd+h") ? HOME : !strcmp(name, "Esc") && (k->cards || (k->sheet && !k->sheet->typed)) ? BACK : 0;
    if (what && !k->old) ink_gesture(k, &(gesture){.what = what, .scale = 1});
    return what != 0;
}
static void says(ink *k, const uint8_t *with, int n) { /* `with`: what it asked with */
    uint8_t out[33] = {(uint8_t)(k->typing.takes == 1)};
    if (n > 0) memcpy(out + 1, with, (size_t)n);
    if (!line_say(&k->share.line, LINE_KEYS, COMPUTER_HERE, out, n + 1)) k->typing.takes = -1; /* no room now: again in a moment */
}
void typing_told(ink *k) {
    int takes = !k->old;
    if (k->share.line.here && k->typing.takes != takes) k->typing.takes = takes, says(k, 0, 0);
}
void typing_computer(ink *k, int type, const uint8_t *d, int n, int more) {
    typing *t = &k->typing;
    int to = k->sheet && k->sheet->typed ? SHEET : k->sheet ? -1 : k->front, sees = to >= 0 && k->front >= 0 && k->apps[k->front].state == OPEN && !k->old && !k->night && !k->cards;
    if (type == COMPUTER_ASKS) { typing_told(k), says(k, d, n < 32 ? n : 32); return; }
    if (type < COMPUTER_TEXT || type > COMPUTER_MOUSE || type == COMPUTER_HERE) return;
    k->active = t->typed = ink_now(k), power_touched(k, k->active); /* it does not fall asleep while he writes there */
    if (type == COMPUTER_MOUSE) { mouse_hears(k, d, n); return; }
    if (type == COMPUTER_PASTE) {
        if (t->pasted + n > PASTE_MOST) n = PASTE_MOST - t->pasted;
        memcpy(t->paste + t->pasted, d, (size_t)n), t->pasted += n;
        if (more) return;
        n = t->pasted, t->pasted = 0;
        if (n && !share_pasted(k, t->paste, n)) return; /* it lies in our clipboard now, too, and the app has been told */
        if (sees) apps_settle(k, k->front), computer_key(k, to, "Cmd+v");
        return;
    }
    if (more) return; /* no key is so long */
    wire m = {.what = WIRE_TYPED, .kind = K_TEXT};
    int have = text_clean(m.text, WIRE_TEXT, (const char *)d, n, 0);
    if (have <= 0 || have >= WIRE_TEXT) return;
    m.text[have] = 0;
    if ((type == COMPUTER_KEY && is_ours(k, m.text)) || !sees) return;
    apps_settle(k, k->front);
    if (type == COMPUTER_TEXT) gives(k, to, &m); else computer_key(k, to, m.text);
}
