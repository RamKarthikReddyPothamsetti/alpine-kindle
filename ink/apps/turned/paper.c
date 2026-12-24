/* paper.c: stands in for books/engine.c, for the check of the turned page: instead of MuPDF it reads made-up books, and answers what render.js would, in the same files. Every book has
 * the same 9000 words: 30 fixed pages (.pdf), or a text that is laid out anew for each size of the page (.epub), with a new page for each chapter. test_books.py has the real MuPDF. */
#include "../books/engine.h"
#include "kit.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { WORDS = 9000, PAGES_MOST = 2000, CHAPTER = 1700, PARAGRAPH = 47 };
typedef struct { int word; float x, y, w, h; } placed;
static struct { int flows, w, h, em, edge, pages, first[PAGES_MOST + 1]; } b;

static void word_of(int k, char out[12]) { /* no two passages are alike */
    unsigned v = (unsigned)k * 2654435761u + 12345u;
    int n = 2 + (int)(v >> 28) % 8;
    for (int i = 0; i < n; i++) v = v * 1103515245u + 12345u, out[i] = "etaoinshrdlucmfw"[v >> 28];
    out[n] = 0;
}
/* The words of one page, from this one on. Gives how many there are. */
static int lay(int from, placed *at) {
    float px = b.flows ? (float)b.em : 11, side = b.flows ? px : 70, top = b.flows ? (float)b.edge : 80, wide = b.flows ? (float)b.w : 595, high = b.flows ? (float)b.h : 842, x = side, y = top;
    int n = 0;
    for (int k = from; k < WORDS && (k == from || k % CHAPTER) && n < 2000; k++, n++) {
        char t[12];
        word_of(k, t);
        float w = b.flows ? (float)kit_width(KIT_PLAIN, b.em, t) : kit_width(KIT_PLAIN, 44, t) / 4.f;
        if (x > side && (x + w > wide - side || k % PARAGRAPH == 0)) x = side, y += px * 1.4f;
        if (y + px * 1.4f > high - top) break;
        at[n] = (placed){k, x, y, w, px * 1.2f}, x += w + px * .3f;
    }
    return n;
}
static void picture(const char *path, int page, float s, int x, int y, int w, int h) { /* s dots a point, or a dot */
    static placed at[2000];
    paper p = {malloc((size_t)w * (size_t)h), w, h, w, {0, 0, w, h}};
    kit_fill(&p, p.clip, 255);
    for (int i = 0, n = lay(b.first[page], at); i < n; i++) {
        char t[12];
        word_of(at[i].word, t);
        kit_text(&p, KIT_PLAIN, (int)(at[i].h / 1.2f * s + .5f) < 6 ? 6 : (int)(at[i].h / 1.2f * s + .5f), (int)(at[i].x * s) - x, (int)(at[i].y * s) - y, t, 0);
    }
    FILE *f = fopen(path, "w");
    if (f) fprintf(f, "P5 %d %d 255\n", w, h), fwrite(p.px, 1, (size_t)w * (size_t)h, f), fclose(f);
    free(p.px);
}
static void find(const char *path, int from, const char *what) { /* two spaces never come, so each word begins behind one */
    FILE *f = fopen(path, "w");
    for (int page = from; f && page < b.pages; page++) {
        static char text[1 << 16];
        int n = 0;
        for (int k = b.first[page]; k < b.first[page + 1]; k++) { char t[12]; word_of(k, t), n += snprintf(text + n, sizeof text - (size_t)n, "%s ", t); }
        const char *hit = strstr(text, what);
        if (hit) fprintf(f, "%d\t%.5f\t%s\t%s\n", page, (double)(hit - text) / n, what, what);
    }
    if (f) fclose(f);
}
static void answer(const char *dir, char *q, char *out, size_t room) {
    static placed at[2000];
    char *f[8] = {0}, path[300];
    int page = 0, k = 0;
    for (char *t = q; t && k < 8; k++) { f[k] = t, t = strchr(t, '\t'); if (t) *t++ = 0; }
    if (f[1]) page = atoi(f[1]);
#define AT(name) (snprintf(path, sizeof path, "%s/%s", dir, name), path)
    snprintf(out, room, "ok\n");
    if (!strcmp(f[0], "open")) {
        b.flows = strstr(f[1], ".epub") != 0, b.w = atoi(f[2]), b.h = atoi(f[3]), b.em = atoi(f[4]), b.edge = atoi(f[5]), b.pages = 0;
        for (int from = 0; from < WORDS && b.pages < PAGES_MOST; from += lay(from, at)) b.first[b.pages++] = from;
        b.first[b.pages] = WORDS, snprintf(out, room, "ok\t%d\t%d\t\t\n", b.pages, b.flows);
    } else if (!strcmp(f[0], "box")) picture(AT("box.pgm"), page, 240 / 595.f, 0, 0, 240, 340), snprintf(out, room, "ok\t595\t842\n");
    else if (!strcmp(f[0], "draw")) picture(AT("page.pgm"), page, (float)atof(f[2]), atoi(f[3]), atoi(f[4]), atoi(f[5]), atoi(f[6]));
    else if (!strcmp(f[0], "find")) find(AT("find.txt"), page, f[2]), snprintf(out, room, "ok\t-1\t1\n");
    else {
        FILE *to = fopen(AT(!strcmp(f[0], "words") ? "words.txt" : !strcmp(f[0], "sizes") ? "sizes.txt" : "chapters.txt"), "w");
        if (!strcmp(f[0], "words")) for (int i = 0, n = lay(b.first[page], at); i < n; i++) { char t[12]; word_of(at[i].word, t), fprintf(to, "w\t%d\t%.1f\t%.1f\t%.1f\t%.1f\t%s\n", (int)at[i].y, (double)at[i].x, (double)at[i].y, (double)(at[i].x + at[i].w), (double)(at[i].y + at[i].h), t); }
        else if (!strcmp(f[0], "sizes")) for (int i = 0; i < b.pages; i++) fprintf(to, "595 842\n");
        else for (int i = 0; i < b.pages; i++) { if (b.flows ? b.first[i] % CHAPTER == 0 : i % 3 == 0) fprintf(to, "0\t%d\tA chapter, page %d\n", i, i + 1); }
        fclose(to);
    }
}

/* ---- as engine.c: the answer comes a moment later, and `from` tells when ---- */
static int waits[2] = {-1, -1};
int engine_start(engine *e) { if (!e->child) { if (waits[0] < 0 && pipe(waits)) return 0; e->to = waits[1], e->from = waits[0], e->child = 1, e->n = e->asked = 0; } return 1; }
void engine_stop(engine *e) { char c; if (e->asked && read(e->from, &c, 1) != 1) {} e->child = e->asked = e->n = 0, e->to = e->from = -1; }
int engine_ask(engine *e, double now, const char *question) {
    char q[260];
    if (strlen(question) >= 254 || !e->child) return 0;
    snprintf(q, sizeof q, "%s", question), answer(e->dir, q, e->line, sizeof e->line), e->asked = 1, e->since = now;
    return write(e->to, "", 1) == 1;
}
int engine_answer(engine *e, char *out, int room) {
    char c;
    if (!e->child) return -1;
    if (!e->asked) return 0;
    if (read(e->from, &c, 1) != 1) return -1;
    return e->asked = 0, snprintf(out, (size_t)room, "%.*s", (int)strcspn(e->line, "\n"), e->line), 1;
}
