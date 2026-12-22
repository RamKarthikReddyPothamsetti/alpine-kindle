#include <string.h>
#include "ink.h"
_Static_assert(WIRE_KEYS_TOP == QUICK_Y, "app.h promises the apps where the keyboard begins");
static const box PLACE = {0, WIRE_KEYS_TOP, WIRE_W, WIRE_H - WIRE_KEYS_TOP};

void typing_open(ink *k, const char *words) { keys_open(&k->typing.k, words ? words : ""), k->typing.owner = -1; }
void typing_close(ink *k) { keys_close(&k->typing.k); }
int typing_there(const ink *k) { return !k->cards && !k->night && k->front >= 0 && k->apps[k->front].page >= 0 && !k->apps[k->front].turned && k->apps[k->front].typed.kind; }
double typing_next(const ink *k) { return k->typing.listens ? keys_next(&k->typing.k) : 1e18; }
box typing_box(const ink *k) { return k->typing.listens ? keys_box(&k->typing.k) : (box){0, 0, 0, 0}; }

static void field(ink *k, const app *a) {
    char before[WIRE_TEXT];
    memcpy(before, a->typed.text, sizeof before), before[a->typed.at] = 0;
    keys_show(&k->typing.k, a->typed.kind - 1, before, a->typed.text + a->typed.at);
}
static box draws(ink *k) { return keys_draw(&k->typing.k, &(paper){k->typing.page, WIRE_W, WIRE_H, WIRE_STRIDE, PLACE}); }
static void shows(ink *k) { box b = draws(k); if (!box_empty(b) && !k->due && !k->sheet && typing_there(k)) view_show(k, b, VIEW_PRESS); }

void typing_turn(ink *k) {
    typing *t = &k->typing;
    int owner = typing_there(k) ? k->front : -1, kind = owner < 0 ? 0 : k->apps[owner].typed.kind, listens = owner >= 0 && !k->sheet;
    if (owner == t->owner && kind == t->kind && listens == t->listens) { if (owner >= 0) shows(k); return; } /* shows: the look may be another one now */
    int came_or_went = (owner < 0) != (t->owner < 0) || owner != t->owner;
    if (t->listens) keys_hide(&t->k);
    t->owner = owner, t->kind = kind, t->listens = listens;
    if (owner < 0) { if (!k->due && !k->cards && !k->night) view_show(k, PLACE, VIEW_RESTS); return; }
    if (listens) field(k, &k->apps[owner]);
    if (came_or_went) keys_again(&t->k), draws(k);
    if (came_or_went && !k->due) view_show(k, PLACE, VIEW_RESTS);
    else shows(k);
}
void typing_says(ink *k, int i) { if (k->typing.listens && k->typing.owner == i && k->apps[i].typed.kind == k->typing.kind) field(k, &k->apps[i]), shows(k); }

static void tell(ink *k, const key_out *o, int n) {
    for (int i = 0; i < n; i++) {
        if (o[i].what == K_NONE || k->typing.owner < 0) continue;
        wire m = {.what = WIRE_TYPED, .kind = o[i].what, .value = o[i].n, .at = {o[i].dx, o[i].dy, 0, 0}};
        memcpy(m.text, o[i].text, sizeof o[i].text), apps_say(k, k->typing.owner, m);
    }
    if (n) apps_settle(k, k->typing.owner);
}
void typing_finger(ink *k, const touch_raw *r, int n) {
    key_out out[8];
    for (int i = 0; i < n && k->typing.listens; i++) tell(k, out, keys_touch(&k->typing.k, r[i], out));
    if (n && k->typing.listens) shows(k);
}
void typing_time(ink *k) {
    key_out out[8];
    if (!k->typing.listens) return;
    tell(k, out, keys_time(&k->typing.k, ink_now(k), out)), shows(k);
}
