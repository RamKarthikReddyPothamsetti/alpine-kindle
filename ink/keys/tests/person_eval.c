/* person_eval.c: what it is worth that the keyboard learns. A made-up person writes the same few lines again and again, with names of two and three words and
 * spellings of their own, and puts right what comes out wrong: from the row if it is there, else delete and typed anew with care. In the middle the
 * keyboard starts again from its file. ./person_eval DIR type|slide rounds scatter slips seed [-v]    DIR must have no learned.txt that is still needed. */
#include <unistd.h>
#include "hand.h"
static const char *const lines[] = {
    "please ask zorvan telmik about the plan", "i will be there tonite with ilsa quorvane brandt", "thanx for the book and the notes", "we hav to go now",
    "did marlo vint call you", "it was a gud day for the team", "the train is late again", "send the paper to zorvan telmik", "i hav seen the film",
    "ilsa quorvane brandt has the key", "see you tonite after the game", "marlo vint is a gud friend", "can you read this for me", "thanx and see you soon"};
static const char *const special[] = {"zorvan", "telmik", "ilsa", "quorvane", "brandt", "marlo", "vint", "tonite", "thanx", "hav", "gud"};
static keys k; static field f; static word_hand start; static double now = 1000;
static int is_special(const char *w) { for (int i = 0; i < 11; i++) if (!strcmp(w, special[i])) return 1; return 0; }
static int stands(int from, const char *w) { const char *s = f.s + from; s += *s == ' '; return !strncmp(s, w, strlen(w)) && !strcmp(s + strlen(w), " "); }
static void write_word(const char *w, int slid, double scatter, int slips) {
    char t[80];
    if (slid && turns(w)) { slide(&f, &now, &start, w, scatter); return; }
    slip(w, slips, t);
    for (const char *c = t; *c; c++) { int x, y; aim(&start, *c, 1, scatter, &x, &y), tap(&f, &now, x, y); }
    press(&f, &now, ' ');
}
static int from_row(const char *w) { for (int i = 0; i < k.cells; i++) if (!strcmp(k.cell[i], w)) { press(&f, &now, C_WORD - i); return 1; } return 0; }
int main(int c, char **v) {
    char file[300], w[80];
    if (c < 7) return 2;
    snprintf(file, sizeof file, "%s/learned.txt", v[1]), unlink(file);
    if (!keys_open(&k, v[1])) return 2;
    int slid = !strcmp(v[2], "slide"), rounds = atoi(v[3]), slips = atoi(v[5]), all[5][2] = {{0}}, right[5][2] = {{0}}, lost = 0;
    double scatter = atof(v[4]);
    layout_hand(&start, 0), seed = (unsigned)atoi(v[6]);
    for (int r = 0; r < rounds; r++) {
        int part = r < 1 ? 0 : r < 3 ? 1 : r < 6 ? 2 : r < rounds / 2 ? 3 : 4;
        if (r == rounds / 2) keys_close(&k), keys_open(&k, v[1]);
        for (size_t l = 0; l < sizeof lines / sizeof *lines; l++) {
            field_new(&f, &k, KEYS_PROSE, "");
            for (const char *p = lines[l]; *p; p += strlen(w), p += *p == ' ') {
                sscanf(p, "%79s", w);
                int own = is_special(w), from = (int)strlen(f.s);
                from -= from && f.s[from - 1] == ' ';
                write_word(w, slid, scatter, slips);
                int good = stands(from, w);
                all[part][own]++, right[part][own] += good;
                if (!good && c > 7) printf("round %d: %s: got \"%s\" (%s, %s, %s)\n", r + 1, w, f.s + from, k.cells > 0 ? k.cell[0] : "", k.cells > 1 ? k.cell[1] : "", k.cells > 2 ? k.cell[2] : "");
                for (int i = 0; i < 4 && !stands(from, w); i++) {
                    if (from_row(w)) continue;
                    while ((int)strlen(f.s) > from + (from > 0)) press(&f, &now, C_DELETE);
                    if (from && f.s[strlen(f.s) - 1] != ' ') press(&f, &now, ' ');
                    if (!from_row(w)) write_word(w, 0, 3, 0);
                }
                lost += !stands(from, w);
            }
        }
    }
    static const char *const name[] = {"round 1", "2 to 3", "4 to 6", "to the restart", "after it"};
    for (int i = 0; i < 5; i++) if (all[i][0]) printf("%-15s own words right at once %5.1f %%, others %5.1f %%\n", name[i], 100. * right[i][1] / all[i][1], 100. * right[i][0] / all[i][0]);
    if (lost) printf("NOT PUT RIGHT %d\n", lost);
    keys_close(&k), unlink(file);
}
