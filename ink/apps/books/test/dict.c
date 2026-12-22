/* The dictionary alone, with a made-up one (files.py): dict FOLDER. Exit 0: all is right. */
#include "../dict.h"
#include <stdio.h>
#include <string.h>
static int finds(dict *d, const char *word, const char *head) { /* head 0: there is none */
    dict_entry e[DICT_MOST];
    int n = dict_find(d, word, e), good = head ? n > 0 && !strcmp(e[0].head, head) && e[0].text[0] : !n;
    if (!good) printf("FAILED: %s: %d found, first %s\n", word, n, n ? e[0].head : "-");
    return good;
}
int main(int many, char **arg) {
    static dict d;
    if (many < 2 || !dict_any(&d, arg[1])) return puts("FAILED: no dictionary"), 1;
    int good = finds(&d, "page", "page") & finds(&d, "pages", "page") & finds(&d, "Kernels", "kernel") & finds(&d, "Touching", "touch") & finds(&d, "“Memory,”", "memory") & finds(&d, "zebra", 0) & finds(&d, "…", 0) & finds(&d, "", 0);
    return dict_close(&d), !good;
}
