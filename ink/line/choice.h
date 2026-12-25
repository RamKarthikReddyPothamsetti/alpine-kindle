/* choice.h: which Claude answers, and how long it may think. One line in a small file on the Kindle, "sonnet medium": the app Claude writes it, and every question takes it along
 * as the parts `model` and `effort` (PROTOCOL.md), those of the sheet "Ask" too. So it holds without the computer as well, and a question that waits keeps what was chosen for it. */
#ifndef INK_CHOICE_H
#define INK_CHOICE_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { MODELS = 3, EFFORTS = 5 };
typedef struct { int model, effort; } choice;
static const char *const model_word[MODELS] = {"haiku", "sonnet", "opus"}, *const effort_word[EFFORTS] = {"low", "medium", "high", "xhigh", "max"}; /* as the program `claude` calls them */
static inline const char *choice_file(void) { const char *f = getenv("INK_CLAUDE_FILE"); return f && *f ? f : "/root/chalk/claude"; }
static inline choice choice_read(void) { /* no file, or nonsense in it: Sonnet, medium */
    choice c = {1, 1};
    char m[16] = "", e[16] = "";
    FILE *f = fopen(choice_file(), "re");
    if (f && fscanf(f, "%15s %15s", m, e) == 2) {
        for (int i = 0; i < MODELS; i++) if (!strcmp(m, model_word[i])) c.model = i;
        for (int i = 0; i < EFFORTS; i++) if (!strcmp(e, effort_word[i])) c.effort = i;
    }
    if (f) fclose(f);
    return c;
}
static inline int choice_write(choice c) { /* whole or not at all; 0: it did not work */
    char new[300];
    snprintf(new, sizeof new, "%s.new", choice_file());
    FILE *f = fopen(new, "we");
    int good = f && fprintf(f, "%s %s\n", model_word[c.model], effort_word[c.effort]) > 0;
    if (f) good = !fclose(f) && good;
    return good && !rename(new, choice_file());
}
#endif
