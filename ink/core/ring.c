/* ring.c: alarms and timers. An app says what and when (DUE); a small file keeps it, so that it survives the app, a restart and a Kindle that is off. */
#include <fcntl.h>
#include <math.h>
#include <string.h>
#include <unistd.h>
#include "ink.h"

enum { FIRST_FLASH_MS = 700, BLOCKED_MS = 1000 }; /* the app's page is up before the first flash; the glass is not his just now: look again after so long */
static double wall(const ink *k) { return k->set.hw.wall(k->set.hw.me); }

/* ---- the file: one line each, "when TAB id TAB app TAB text". Written whole or not at all ---- */
static void save(ink *k) {
    char new[300];
    if (!k->set.ring_file) return;
    snprintf(new, sizeof new, "%s.new", k->set.ring_file);
    FILE *f = fopen(new, "we");
    int good = f != 0;
    for (int i = 0; good && i < k->ring.n; i++) good = fprintf(f, "%ld\t%d\t%s\t%s\n", k->ring.one[i].when, k->ring.one[i].id, k->ring.one[i].app, k->ring.one[i].text) > 0;
    if (f) good = good && !fflush(f) && !fsync(fileno(f)), good = !fclose(f) && good; /* on disk before it gets its name: the battery may run out any time */
    if (!good || rename(new, k->set.ring_file)) ink_log(k, "what is due cannot be kept", "ring", 0);
}
void ring_open(ink *k) {
    char line[300];
    FILE *f = k->set.ring_file ? fopen(k->set.ring_file, "re") : 0;
    while (f && fgets(line, sizeof line, f) && k->ring.n < RING_MOST) {
        ring_one e = {0};
        if (sscanf(line, "%ld\t%d\t%31[^\t]\t%95[^\n]", &e.when, &e.id, e.app, e.text) >= 3 && e.when > 0) k->ring.one[k->ring.n++] = e;
    }
    if (f) fclose(f);
}
static int find(const ink *k, const char *app, int id) {
    for (int i = 0; i < k->ring.n; i++) if (k->ring.one[i].id == id && !strcmp(k->ring.one[i].app, app)) return i;
    return -1;
}
static void forget(ink *k, int i) { memmove(k->ring.one + i, k->ring.one + i + 1, (size_t)(--k->ring.n - i) * sizeof *k->ring.one); }
void ring_hears(ink *k, int app, int kind, int id, long when, const char *text) {
    ring *r = &k->ring;
    int i = find(k, k->apps[app].name, id);
    if (kind == 1 || when <= 0) { if (i >= 0) forget(k, i), save(k); return; }
    if (i < 0 && r->n == RING_MOST) { ink_log(k, "too many things are due", k->apps[app].name, id); return; }
    if (i < 0) i = r->n++;
    r->one[i] = (ring_one){.id = id, .when = when};
    snprintf(r->one[i].app, sizeof r->one[i].app, "%s", k->apps[app].name);
    for (size_t j = 0; j < sizeof r->one[i].text - 1 && text[j]; j++) r->one[i].text[j] = (unsigned char)text[j] < ' ' ? ' ' : text[j]; /* no line break or tab in the file */
    save(k);
}
long ring_first(const ink *k) {
    long first = 0;
    for (int i = 0; i < k->ring.n; i++) if (k->ring.one[i].when > wall(k) && (!first || k->ring.one[i].when < first)) first = k->ring.one[i].when;
    return first;
}

/* ---- it is due ---- */
static void begins(ink *k, ring_one *e, double now) {
    ring *r = &k->ring;
    e->began = now, r->flashes = RING_FLASHES, r->flash_at = now + FIRST_FLASH_MS, r->shine_until = now + RING_SHINE_MS;
    k->active = now; /* it does not fall asleep while it rings */
    k->set.hw.light(k->set.hw.me, POWER_SHINE);
    if (k->share.up && line_say(&k->share.line, LINE_STATE, LINE_RINGS, e->text, (int)strlen(e->text))) ink_log(k, "tells the computer", e->app, e->id);
    ink_log(k, "rings", e->app, e->id);
}
static int app_index(const ink *k, const char *name) {
    for (int i = 0; i < APPS; i++) if (k->apps[i].state != FREE && !strcmp(k->apps[i].name, name)) return i;
    return -1;
}
/* The app is in front and knows. The app he was in is its `before`: when he is done there, one tap leads back. It is done once for each start of the app. */
static void brings(ink *k, ring_one *e) {
    int was = k->front, i = app_index(k, e->app);
    app *a = i >= 0 ? &k->apps[i] : 0;
    if (a && a->state == OPEN && a->pid == e->told) return;
    if (!a || a->state == KEPT || a->state == LEAVING) apps_open(k, e->app);
    else if (a->state == OPEN && k->front != i) apps_go(k, i, 1);
    if ((i = app_index(k, e->app)) < 0) { e->told = -1; return; } /* there is no such app: it rings without it, and is not asked again */
    if (k->front >= 0 && k->front != was && was >= 0) k->apps[k->front].before = was;
    if (k->apps[i].state != OPEN) return; /* it is starting: asked again in a moment */
    wire m = {.what = WIRE_RANG, .id = e->id, .value = (int32_t)(uint32_t)e->when};
    snprintf(m.text, sizeof m.text, "%s", e->text);
    apps_say(k, i, m), e->told = k->apps[i].pid;
}
void ring_turn(ink *k, double now) {
    ring *r = &k->ring;
    int any = 0;
    for (int i = 0; i < r->n; i++) {
        ring_one *e = &r->one[i];
        if (e->when > wall(k)) continue;
        if (!e->began && (k->night || k->old)) continue; /* the glass is not his now: it rings when it is */
        if (!e->began) begins(k, e, now);
        else if (now - e->began > RING_GIVE_UP_MS) { ink_log(k, "was not answered", e->app, e->id), forget(k, i--), save(k); continue; }
        any = 1, brings(k, e);
    }
    if (!box_empty(k->glass.flash)) r->flash_at = now + RING_FLASH_MS; /* the last one has not come yet: two would be one */
    if (any && r->flashes && now >= r->flash_at) glass_flash(&k->glass), r->flashes--, r->flash_at = now + RING_FLASH_MS;
    if (!any) r->flashes = 0;
    if (r->shine_until && (!any || now >= r->shine_until)) k->set.hw.light(k->set.hw.me, POWER_BACK), r->shine_until = 0;
}
double ring_next(const ink *k) {
    const ring *r = &k->ring;
    double now = ink_now((ink *)k), t = 1e18;
    for (int i = 0; i < r->n; i++) {
        const ring_one *e = &r->one[i];
        if (e->when > wall(k)) t = fmin(t, now + (e->when - wall(k)) * 1000 + 1);
        else if (!e->began) t = fmin(t, now + (k->night || k->old ? BLOCKED_MS : 0));
        else t = fmin(t, e->told ? e->began + RING_GIVE_UP_MS : now + RING_AGAIN_MS);
    }
    if (r->flashes) t = fmin(t, r->flash_at);
    return r->shine_until ? fmin(t, r->shine_until) : t;
}
