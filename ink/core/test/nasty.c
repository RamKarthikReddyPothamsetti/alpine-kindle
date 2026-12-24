/* Apps that misbehave. What they do is their name in apps.txt: crash, hang, flood, nonsense, slow, home, two, short;
 * and those that use one thing Ink offers: typist, turner, over, late, pinch, scribe, shows, comes, leaves, half, clip, wide. "dumb" never says what he looks at. */
#include "app.h"
#include "../../line/line.h"
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum { LINE = 96, HEAD = 120 };
static int is(const ink_app *a, const char *name) { return !strncmp(a->name, name, strlen(name)); }
static char typist[300];
static void asks(ink_app *, int on);
static void pause_ms(int ms) { nanosleep(&(struct timespec){ms / 1000, ms % 1000 * 1000000L}, 0); }

/* "turner": a page that may lie sideways. Its place: n, then where he tapped last. A tap below the middle opens the keyboard, or closes it. */
static const box BUTTON = {600, 300, 200, 100};
static int at_x, at_y, keys_open, arrivals;
static void turner_draw(const ink_app *a, paper *p) {
    char text[64];
    snprintf(text, sizeof text, "%d x %d %s", p->w, p->h, a->turned ? "turned" : "upright");
    kit_text(p, 0, 48, 56, 36, text, 0), kit_fill(p, (box){0, 0, 40, 20}, 0), kit_fill(p, (box){p->w - 60, p->h - 90, 60, 90}, 85), kit_fill(p, BUTTON, 170);
}
/* "wide": a paper of 500 lines and a keyboard on a page that may lie sideways. Each line says its number in twelve squares, black or white, and at its right end whether it is odd (a paper that scrolls has no grey). A tap in the header
 * opens the keyboard or closes it; the word "turn" turns the page without him. Its place: the line he tapped last, then what he typed. */
static int wide_line = -1, wide_turned;
static void wide_lay(ink_app *a) { box free = ink_free(a); wide_turned = a->turned, ink_paper(a, (box){0, HEAD, free.w, free.h - HEAD}, 500 * LINE, INK_STAY); }
static void wide_keys(ink_app *a, int on) { keys_open = on, ink_keys(a, on ? INK_PROSE : INK_NO_KEYS, typist, ""), wide_lay(a); }
static void wide_strip(paper *p, int from, int to) {
    for (int i = from / LINE; i * LINE < to; i++) {
        for (int bit = 0; bit < 12; bit++) kit_fill(p, (box){100 + bit * 40, i * LINE - from, 40, LINE}, i >> bit & 1 ? 0 : 255);
        kit_fill(p, (box){p->w - 40, i * LINE - from, 40, LINE}, i % 2 ? 255 : 0);
    }
}
/* "pinch": a page of squares, 60 dots large and each in a grey of its own, that two fingers make larger or smaller below its header. The sharp page comes 0.6 s after the
 * fingers have gone, in black and white. Its place: how often it was told of a pinch at least once, the last numbers. */
static int told[6];
static void pinch_draw(paper *p) {
    kit_fill(p, (box){0, HEAD - 4, p->w, 4}, 0);
    for (int y = HEAD; y < p->h; y += 60) for (int x = 0; x < p->w; x += 60) kit_fill(p, (box){x, y, 60, 60}, (uint8_t)(told[0] == 2 ? (x / 60 + y / 60) % 2 * 255 : 40 + (x / 60 * 7 + y / 60 * 31) % 200));
}
/* "over": a list where a tap on a row puts something over it, half over the header; a tap in the header goes to row 300. Its place: how many rows it had to paint for that. */
static const box SECRET = {300, 700, 200, 100}; /* of "shows" and "dumb" */
static const box OVER = {200, 60, 500, 340};
static int painted, over_row = -2;
static char pasted[300];
static void draw(ink_app *a, paper *p, box part) {
    if (is(a, "turner")) { turner_draw(a, p); return; }
    if (is(a, "pinch")) { pinch_draw(p); return; }
    if (is(a, "wide")) { kit_text(p, 0, 48, 56, 36, typist, 0), kit_fill(p, (box){p->w - 60, 0, 60, 20}, 0); return; }
    if (is(a, "over") && !box_empty(a->cover)) kit_fill(p, (box){250, 90, 400, 200}, 85);
    int *n = a->me;
    char text[64];
    (void)part;
    snprintf(text, sizeof text, "%s %d", a->name, *n);
    if (is(a, "typist") || is(a, "scribe")) snprintf(text, sizeof text, "%.60s|", typist);
    kit_text(p, 0, 48, 56, 36, text, 0);
    if (is(a, "two")) { /* top and bottom always carry the same grey: a page shown half would have two */
        kit_fill(p, (box){0, 200, 500, 8}, (uint8_t)(*n % 200)), pause_ms(8), kit_fill(p, (box){0, 1400, 500, 8}, (uint8_t)(*n % 200));
    }
    if (is(a, "shows") || is(a, "dumb")) kit_fill(p, SECRET, 170);
    if (is(a, "clip")) ink_look(a, INK_FILM, ink_all(a)), kit_fill(p, (box){100 + *n % 8 * 100, 700, 100, 100}, 0), kit_fill(p, (box){0, 0, 9, p->h}, 0), kit_fill(p, (box){p->w - 9, 0, 9, p->h}, 0); /* all of it is a film, as on Home: from 0.7 s on something moves */
    if (is(a, "home")) ink_look(a, INK_PICTURE, (box){0, 256, WIRE_W, 640}), kit_fill(p, (box){100, 256, 872, 640}, 120);
}
static void strip(ink_app *a, paper *p, int from, int to) {
    static int strips;
    if (is(a, "crash") && ++strips > 8) abort();
    if (is(a, "slow")) pause_ms(300);
    painted += to - from;
    if (is(a, "wide")) { wide_strip(p, from, to); return; }
    for (int i = from / LINE; i * LINE < to; i++) {
        char text[40];
        snprintf(text, sizeof text, "row %d", i);
        kit_text(p, 0, 36, 56, i * LINE - from + 30, text, 0);
        kit_fill(p, (box){56, i * LINE - from + LINE - 2, 900, 2}, 0);
    }
}
static void show(ink_app *a, const char *place, int kind) {
    if (kind == WIRE_AGAIN && (is(a, "comes") || is(a, "leaves"))) ++*(int *)a->me, pause_ms(300), ink_change(a, ink_all(a)); /* slow to paint what is new */
    if (kind == WIRE_NIGHT) *(int *)a->me = 999;
    if (kind == WIRE_NEW && *place) *(int *)a->me = atoi(place);
    if (kind == WIRE_NEW && (is(a, "crash") || is(a, "slow") || is(a, "hang") || is(a, "over"))) ink_paper(a, (box){0, HEAD, WIRE_W, WIRE_H - HEAD}, 500 * LINE, INK_STAY);
    if (is(a, "badplace") && *place) abort();
    if (is(a, "two")) ink_timer(a, 5);
    if (is(a, "clip")) ink_timer(a, 700);
    if (is(a, "turner") && kind == WIRE_NEW) ink_can_turn(a, 1);
    if (is(a, "wide")) { ink_can_turn(a, 1); if (kind == WIRE_NEW || a->turned != wide_turned) wide_lay(a); }
    if (is(a, "typist") && kind == WIRE_NEW) asks(a, 1);
    if (is(a, "sonnet")) ink_file_given(a, typist, sizeof typist); /* keeps the talk it was opened with */
    if (is(a, "pinch") && kind == WIRE_NEW) ink_can_turn(a, 1);
    if (is(a, "pinch")) ink_can_pinch(a, (box){0, HEAD, WIRE_H, WIRE_H});
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    if (is(a, "late")) pause_ms(2200);
    if (is(a, "leaves")) ink_leaves(a);
    if (is(a, "turner")) snprintf(place, WIRE_TEXT, "%d %d %d", *(int *)a->me, at_x, at_y);
    else if (is(a, "wide")) snprintf(place, WIRE_TEXT, "%d %s", wide_line, typist);
    else if (is(a, "pinch")) snprintf(place, WIRE_TEXT, "%d %d %d %d %d", told[1], told[2], told[3], told[4], told[5]);
    else if (is(a, "over")) snprintf(place, WIRE_TEXT, "%d %d", painted, over_row);
    else if (is(a, "plain")) snprintf(place, WIRE_TEXT, "%d %d", *(int *)a->me, arrivals);
    else if (is(a, "scribe")) snprintf(place, WIRE_TEXT, "%s%s", typist, pasted);
    else if (is(a, "typist") || is(a, "sonnet")) snprintf(place, WIRE_TEXT, "%s", typist); else snprintf(place, WIRE_TEXT, "%d", *(int *)a->me);
}
static void arrived(ink_app *a, const char *folder) { (void)a; arrivals += !strcmp(folder, "files"); }
static box thing(ink_app *a, int x, int y, int row) { if (is(a, "wide")) return row < 0 || x < 600 ? (box){0, 0, 0, 0} : (box){600, row / LINE * LINE, 200, LINE}; return is(a, "turner") && box_has(BUTTON, x, y) ? BUTTON : (box){0, 0, 0, 0}; }
static int tap_keys(ink_app *a, box *free) { if (is(a, "wide") && keys_open) *free = (box){0, 0, ink_all(a).w, HEAD}; return is(a, "wide") && !keys_open; }
static void keys_asked(ink_app *a, int open) { wide_keys(a, open); }
static void clip(ink_app *a, int fd) {
    char b[600];
    ssize_t n = read(fd, b, sizeof b - 1);
    (void)a, b[n > 0 ? n : 0] = 0;
    char *text = strstr(b, "\n\n");
    char *many = strstr(b, "\ntext ");
    if (text && many) snprintf(pasted, sizeof pasted, "%.*s", atoi(many + 6), text + 2);
}
/* "shows": what he looks at is what lies in the files shows.title, .from, .missing, .seen, .text beside Ink's socket; a tap opens the keyboard for passwords, and then a part of the
 * page is a password in plain letters. */
static char *shows_file(const char *name, int *n) {
    char path[400];
    snprintf(path, sizeof path, "%s", getenv("INK_SOCKET")), snprintf(strrchr(path, '/'), 40, "/shows.%s", name);
    FILE *f = fopen(path, "r");
    char *b = calloc(1, 5 << 20);
    *n = f && b ? (int)fread(b, 1, (5 << 20) - 1, f) : 0;
    if (f) fclose(f);
    return b;
}
static void sends(ink_app *a, int id) {
    ink_seen s = {.secret = keys_open ? SECRET : (box){0, 0, 0, 0}};
    int n;
    char *t[] = {shows_file("title", &n), shows_file("from", &n), shows_file("missing", &n), shows_file("seen", &s.seen_n), shows_file("text", &s.text_n)};
    s.title = t[0], s.from = t[1], s.missing = t[2], s.seen = t[3], s.text = t[4];
    ink_send(a, id, &s);
    for (int i = 0; i < 5; i++) free(t[i]);
}
static void dumb(ink_app *a, int id) { (void)a, (void)id; }
static void other(ink_app *a, const wire *m) {
    if (is(a, "over") && m->kind == WIRE_DRAG_BEGIN && m->at.x > 900) { ink_over(a, (box){0, 0, 0, 0}), ink_change(a, ink_all(a)); return; } /* a short word goes with the first finger */
    if (!is(a, "pinch") || m->kind < WIRE_PINCH_BEGIN || m->kind > WIRE_PINCH_END) return;
    told[1]++, told[2] = m->at.x, told[3] = m->at.y, told[4] = m->at.x - m->at.w, told[5] = m->more;
    if (m->kind == WIRE_PINCH) ink_change(a, ink_all(a)); /* nobody shall see this one */
    if (m->kind == WIRE_PINCH_END) ink_timer(a, 600);
}
static void timer(ink_app *a) {
    if (is(a, "pinch")) { told[0] = told[5] > 200 ? 2 : 0; if (told[5] > 200) ink_change(a, ink_all(a)); return; }
    if (is(a, "clip")) { ++*(int *)a->me, ink_change(a, (box){100, 700, 800, 100}), ink_timer(a, 167); return; }
    ++*(int *)a->me, ink_change(a, ink_all(a)), ink_timer(a, 5);
}
static void tapped(ink_app *a, int x, int y, int row) {
    static const char *const icon[] = {"list", "slow", "crash", "hang", "flood", "nonsense", "old", "badplace", "short", "two", "plain1", "plain2", "plain3", "plain4", "plain5", "typist", "turner", "over", "late", "pinch", "scribe", "comes", "leaves", "half", "wide"};
    if (is(a, "home")) { if (y > 900) ink_open_app(a, icon[(y - 900) / 100 * 5 + x / 215]); return; }
    if (is(a, "turner")) {
        at_x = x, at_y = y, *(int *)a->me += box_has(BUTTON, x, y);
        if (y > 500 && x < 400) keys_open = !keys_open, ink_keys(a, keys_open ? INK_PROSE : INK_NO_KEYS, "", "");
        else if (y > 500 && x > 1000) ink_share_file(a, "/nothing", "nothing", 0);
        else if (y < 100 && x > 1300) { static const char b[] = "kind clip\napp Turner\ntitle\nfrom\ntime 1766400000\ntext 5\nbefore 0\nafter 0\n\nferry\n\n\n"; ink_ask(a, b, sizeof b - 1); }
        return;
    }
    if (is(a, "wide")) { if (row < 0) wide_keys(a, !keys_open); else wide_line = row / LINE; return; }
    if (is(a, "over")) {
        if (!box_empty(a->cover)) { over_row = row; if (row >= 0) ink_over(a, (box){0, 0, 0, 0}); }
        else if (row >= 0) ink_over(a, OVER);
        else painted = 0, ink_rows(a, 350, 450), ink_go(a, 300);
        return;
    }
    if (is(a, "typist") && y < HEAD) { /* from left to right: share these words, share a file, open an old app, copy, paste, ask */
        char b[600], path[400];
        int n = snprintf(b, sizeof b, "kind clip\napp Typist\ntitle A: title\nfrom page 3\ntime 1766400000\ntext %d\nbefore 0\nafter 0\n\n%s\n\n\n", (int)strlen(typist), typist);
        if (x < 200) ink_share(a, b, n, 0);
        else if (x < 400) snprintf(path, sizeof path, "%s/a file", getenv("INK_SOCKET")), *strrchr(path, '/') = 0, snprintf(strrchr(path, '/'), 20, "/a file"), ink_share_file(a, path, "Its name.txt", 0);
        else if (x < 600) ink_open_app(a, "old");
        else if (x < 800) ink_copy(a, b, n);
        else if (x > 1000) ink_ask(a, b, n);
        else snprintf(typist, sizeof typist, "%s", pasted), ink_change(a, ink_all(a));
        return;
    }
    if (is(a, "typist")) { static int off; asks(a, off), off = !off; return; }
    if (is(a, "shows") || is(a, "dumb")) { keys_open = !keys_open, ink_keys(a, keys_open ? INK_PASSWORD : INK_NO_KEYS, "", ""); return; }
    if (is(a, "hang")) for (;;) pause_ms(1000);
    if (is(a, "short")) { int fd = a->memory_file; if (ftruncate(fd, 4096)) {} }
    if (is(a, "flood")) for (;;) if (wire_send(a->sock, &(wire){.what = WIRE_FRAME, .kind = 7, .id = 1}, -1) < 0) exit(1);
    if (is(a, "nonsense")) {
        srand((unsigned)x);
        for (int i = 0; i < 400; i++) { /* the right shape, wild numbers: Ink must bear it */
            wire m = {.what = (uint16_t)(rand() % (WIRE_SENDS + 2)), .id = rand() % 9 - 2, .kind = rand() % 5 - 1, .at = {rand() - rand(), rand() - rand(), rand() - rand(), rand() - rand()}, .value = rand() - rand(), .more = rand() - rand()};
            if (m.what == WIRE_OPEN || m.what == WIRE_LEAVE || m.what == WIRE_SAVED || m.what == WIRE_SYSTEM || m.what == WIRE_DUE) continue; /* what is due would open it again */
            memset(m.text, rand() % 256, sizeof m.text);
            if (wire_send(a->sock, &m, -1) < 0) break;
            if (i % 50 == 49) pause_ms(60);
        }
        if (y > 700) { /* and a message that is no message */
            uint8_t junk[200];
            memset(junk, 255, sizeof junk);
            if (send(a->sock, junk, sizeof junk, 0) < 0) {}
        }
        return;
    }
    if (is(a, "pinch")) told[0] = 0;
    ++*(int *)a->me, ink_change(a, (box){0, 0, WIRE_W, HEAD});
}
/* "typist": a text at which the keyboard types; its text is its place, so the test can read it. A tap in the page opens and closes the keyboard. */
static void asks(ink_app *a, int on) { ink_keys(a, on ? INK_PROSE : INK_NO_KEYS, typist, ""); }
static void typed(ink_app *a, int what, int n, int dx, int dy, const char *text) {
    if (is(a, "scribe")) { size_t have = strlen(typist); snprintf(typist + have, sizeof typist - have, "%d %d %d %d %s;", what, n, dx, dy, text), ink_change(a, ink_all(a)); return; } /* writes down what it hears */
    if (!is(a, "typist") && !is(a, "wide")) { *(int *)a->me += (int)strlen(text), ink_change(a, ink_all(a)); return; }
    size_t have = strlen(typist);
    if (what == 2 || what == 3) have = have > (size_t)n ? have - (size_t)n : 0, typist[have] = 0;
    if (!what) snprintf(typist, sizeof typist, "%s", text); /* from the test itself */
    if (what == 1 || what == 3) snprintf(typist + have, sizeof typist - have, "%s", text);
    if (is(a, "wide") && what == 5 && have < sizeof typist - 1) typist[have] = dx < 0 ? '<' : '>', typist[have + 1] = 0; /* the space bar as a cursor: that it came, and which way */
    asks(a, 1), ink_change(a, (box){0, 0, WIRE_H, HEAD});
}

/* "half": has a half on the computer, on the channel of the pages, and says back what it heard: so many bytes, and a sum in which each has its place. */
static void talked(ink_app *a, int type, const char *text, int n) {
    char b[40];
    uint32_t sum = 0;
    for (int i = 0; i < n; i++) sum = sum * 31 + (uint8_t)text[i] + 1;
    if (type >= 16) snprintf(b, sizeof b, "%d %u", n, sum), ink_talk(a, LINE_PAGE, type, b);
}
static void half_show(ink_app *a, const char *place, int kind) { show(a, place, kind), ink_talk(a, LINE_PAGE, 0, ""); }

int main(void) {
    static ink_app app;
    static int n;
    const char *name = getenv("INK_APP");
    if (name && !strcmp(name, "mute")) for (;;) pause_ms(1000); /* never even connects */
    static const ink_calls all = {.show = show, .draw = draw, .strip = strip, .tapped = tapped, .hide = hide, .timer = timer, .typed = typed, .clip = clip, .thing = thing, .arrived = arrived, .tap_keys = tap_keys, .keys_asked = keys_asked};
    static ink_calls more;
    more = all, more.other = other;
    if (name && !strcmp(name, "shows")) more.other = 0, more.send = sends;
    if (name && !strcmp(name, "dumb")) more.other = 0, more.send = dumb;
    if (name && !strcmp(name, "half")) more.other = 0, more.show = half_show, more.talked = talked;
    return ink_run(&app, name && (!strcmp(name, "pinch") || !strcmp(name, "over") || more.send || more.talked) ? &more : &all, &n);
}
