/* field.h: a field with text for the tests: does what the keyboard says and shows it the text again, at once or some changes late. */
#ifndef FIELD_H
#define FIELD_H
#include "../keys.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct { keys *k; touch t; int kind, cur, late, waits, enters; char s[4000], said[400]; char old[8][4000]; int oldc[8]; double now; } field;

static void field_show(field *f, const char *s, int cur) {
    static char b[4000];
    memcpy(b, s, (size_t)cur), b[cur] = 0;
    keys_show(f->k, f->kind, f->kind == KEYS_TERMINAL || f->kind == KEYS_PASSWORD ? "" : b, s + cur);
}
static int step(const char *s, int i, int by) {
    if (by > 0) { if (s[i]) do i++; while (((unsigned char)s[i] & 0xC0) == 0x80); }
    else if (i) do i--; while (i && ((unsigned char)s[i] & 0xC0) == 0x80);
    return i;
}
static void field_do(field *f, const key_out *o, int n) {
    for (int i = 0; i < n; i++, o++) {
        size_t l = strlen(f->said);
        snprintf(f->said + l, sizeof f->said - l, o->what == K_TEXT ? "[%5$s]" : o->what == K_DELETE ? "[-%2$d]" : o->what == K_REPLACE ? "[-%2$d+%5$s]" : o->what == K_ENTER ? "[enter]" : o->what == K_MOVE ? "[move %3$d %4$d]" : "[key %5$s]", 0, o->n, o->dx, o->dy, o->text);
        int from = f->cur, line = o->what == K_ENTER && f->kind == KEYS_PROSE; /* as in a note */
        f->enters += o->what == K_ENTER;
        if (o->what == K_DELETE || o->what == K_REPLACE) for (int c = 0; c < o->n; c++) from = step(f->s, from, -1);
        memmove(f->s + from, f->s + f->cur, strlen(f->s + f->cur) + 1), f->cur = from;
        if (o->what == K_TEXT || o->what == K_REPLACE || line) {
            const char *t = line ? "\n" : o->text;
            size_t m = strlen(t);
            memmove(f->s + f->cur + m, f->s + f->cur, strlen(f->s + f->cur) + 1), memcpy(f->s + f->cur, t, m), f->cur += (int)m;
        }
        if (o->what == K_MOVE) for (int c = abs(o->dx); c; c--) f->cur = step(f->s, f->cur, o->dx);
        for (int j = 7; j; j--) memcpy(f->old[j], f->old[j - 1], sizeof f->old[0]), f->oldc[j] = f->oldc[j - 1];
        memcpy(f->old[0], f->s, sizeof f->s), f->oldc[0] = f->cur;
        field_show(f, f->old[f->late], f->oldc[f->late]);
    }
}
static void field_time(field *f, double now) {
    key_out out[8]; gesture g[8]; touch_raw r[8];
    for (int i = 0; i < 5000; i++) {
        double at = fmin(keys_next(f->k), touch_next(&f->t));
        if (at > now) break;
        touch_time(&f->t, at, g);
        for (int j = 0, n = touch_keys(&f->t, r); j < n; j++) field_do(f, out, keys_touch(f->k, r[j], out));
        field_do(f, out, keys_time(f->k, at, out));
    }
    f->now = now;
}
/* One change of a finger, through touch.c as in Ink. */
static void field_raw(field *f, double ms, int slot, int down, int x, int y) {
    key_out out[8]; gesture g[8]; touch_raw r[8];
    field_time(f, ms - .001);
    touch_feed(&f->t, (touch_raw){ms, slot, down, x, y}, g);
    for (int j = 0, n = touch_keys(&f->t, r); j < n; j++) field_do(f, out, keys_touch(f->k, r[j], out));
}
static void field_new(field *f, keys *k, int kind, const char *s) {
    double now = f->now;
    touch_rules r = touch_usual();
    memset(f, 0, sizeof *f), f->k = k, f->kind = kind, f->now = now, f->cur = (int)strlen(s);
    snprintf(f->s, sizeof f->s, "%s", s);
    for (int i = 0; i < 8; i++) memcpy(f->old[i], f->s, sizeof f->s), f->oldc[i] = f->cur;
    r.keys = keys_box(k), touch_open(&f->t, &r);
    keys_show(k, KEYS_PASSWORD, "", ""), field_show(f, f->s, f->cur);
}
#endif
