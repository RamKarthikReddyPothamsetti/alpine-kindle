/* kept.c: see kept.h */
#include "kept.h"
#include <stdio.h>
#include <unistd.h>
void kept_write(const char *path, const game *g, int level, int side) {
    char fresh[200], t[6];
    snprintf(fresh, sizeof fresh, "%s.new", path);
    FILE *f = fopen(fresh, "we");
    if (!f) return;
    fprintf(f, "chess 1 level %d side %d moves", level, side);
    for (int i = 0; i < g->n; i++) chess_text(g->did[i], t), fprintf(f, " %s", t);
    int good = fprintf(f, "\n") > 0 && !fflush(f) && !fsync(fileno(f));
    if (!fclose(f) && good && !rename(fresh, path)) return;
    unlink(fresh);
}
int kept_read(const char *path, game *g, int *level, int *side) {
    char w[8];
    int l, s;
    game_start(g), *level = 1, *side = HE_WHITE;
    FILE *f = fopen(path, "re");
    if (!f) return 0;
    if (fscanf(f, "chess 1 level %d side %d moves", &l, &s) == 2 && l >= 0 && l < LEVELS && (s == HE_WHITE || s == HE_BLACK)) {
        *level = l, *side = s;
        for (move m; fscanf(f, "%7s", w) == 1 && chess_read(&g->at[g->n], w, &m) && game_do(g, m);) {}
    }
    fclose(f);
    return 1;
}
