/* For the Kindle, in /tmp: only computes and prints. Built with the compiler of apps/build.sh. */
#define _GNU_SOURCE
#include "../note.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
static int width(void *me, uint32_t c) { (void)me; return 10 + (int)(c % 14); }
static void line(const char *what, double sum, double worst, int n) { printf("%-52s %8.3f ms, slowest %8.3f\n", what, sum / n, worst); }
#define TIME(what, n, ...) do { double sum = 0, worst = 0; for (int i = 0; i < (n); i++) { double a = ms(); __VA_ARGS__; a = ms() - a; sum += a; if (a > worst) worst = a; } line(what, sum, worst, n); } while (0)
static void of_size(text *t, int size, int ends) {
    static char s[TEXT_MOST];
    static char out[4000];
    int f, to, sh, x, y;
    for (int i = 0; i < size; i++) s[i] = ends && i % ends == ends - 1 ? '\n' : i % 6 == 5 ? ' ' : (char)('a' + i * 7 % 26);
    printf("-- %d KB, a line end every %d letters\n", size / 1024, ends);
    TIME("opened: all rows", 3, text_set(t, s, size));
    printf("%d rows\n", text_rows(t));
    text_place(t, size / 2);
    TIME("the first letter in the middle", 1, text_put(t, 0, "x", 1); text_news(t, &f, &to, &sh));
    TIME("a letter in the middle, rows and news, cursor", 500, text_put(t, i * 100, i % 7 ? "e" : " ", 1); text_news(t, &f, &to, &sh); text_spot(t, t->cur, &x, &y));
    TIME("Backspace there", 500, text_back(t, 0, 1); text_news(t, &f, &to, &sh));
    TIME("a letter at the front, then one at the end", 10, text_place(t, 0); text_put(t, 0, "x", 1); text_place(t, t->len); text_put(t, 0, "x", 1));
    TIME("undo", 10, text_undo(t));
    TIME("a paste of 2 KB in the middle", 10, text_place(t, size / 2); text_put(t, 0, s, 2000));
    text_hold(t, 300, 54 * (text_rows(t) / 2));
    TIME("a finger that marks, one place", 200, text_slide(t, i * 37 % 900, 54 * (text_rows(t) / 2 + i % 20)));
    TIME("a finger's place to a letter", 200, text_at(t, i * 37 % 900, 54 * (i % 20)));
    TIME("all marked, deleted, undone", 1, text_all(t); text_back(t, 0, 1); text_undo(t));
    (void)out;
}
int main(void) {
    static text t;
    text_open(&t, TEXT_MOST, 0), text_shape(&t, 952, 54, width, 0);
    of_size(&t, 100 << 10, 300), of_size(&t, 100 << 10, 0), of_size(&t, 1000 << 10, 300);
    char dir[] = "/tmp/ink-text-XXXXXX", p[80];
    static note_item l[600];
    if (!mkdtemp(dir)) return 1;
    for (int i = 0; i < 500; i++) { snprintf(p, sizeof p, "%s/n%d.txt", dir, i); FILE *f = fopen(p, "w"); if (f) fprintf(f, "Title %d\nThis is the first line of it.\n", i), fclose(f); }
    int n = 0;
    TIME("a list of 500 notes (in memory, not on the flash)", 5, n = note_list(dir, l, 600));
    note no = {0};
    text_set(&t, "", 0);
    for (int i = 0; i < 100 << 10; i += 6) text_put(&t, 0, "words ", 6);
    note_new(&no, dir, &t, time(0));
    for (int i = 0; i < 100 << 10; i += 6) text_put(&t, 0, "words ", 6);
    TIME("a note of 100 KB saved (in memory)", 5, text_put(&t, 0, "x", 1); note_save(&no, &t));
    snprintf(p, sizeof p, "%s/%s", dir, no.file), unlink(p);
    for (int i = 0; i < 500; i++) snprintf(p, sizeof p, "%s/n%d.txt", dir, i), unlink(p);
    rmdir(dir);
    printf("%d notes\n", n);
}
