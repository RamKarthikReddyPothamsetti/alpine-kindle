/* The file of a book alone: what cannot be read is never written over. keep FOLDER (an empty one). Exit 0: all is right. */
#include "../keep.h"
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static int good = 1;
static void check(int ok, const char *what) { if (!ok) printf("FAILED: %s\n", what), good = 0; }
int main(int many, char **arg) {
    static kept k;
    static const char book[] = "/books/a.epub";
    char name[32], at[700];
    if (many < 2 || chdir(arg[1])) return puts("FAILED: no folder"), 1;
    check(!kept_load(&k, "own", "old", book) && kept_add(&k, MARK_PASSAGE, .5, 1, "his words", "") == 0 && !kept_save(&k, "own"), "a book without a file gets one");
    kept_name(book, name), snprintf(at, sizeof at, "own/%s", name);
    chmod(at, 0), kept_load(&k, "own", "old", book), check(kept_save(&k, "own"), "a file that cannot be opened is not written over"), chmod(at, 0600);
    kept_load(&k, "own", "old", book), check(k.marks == 1 && !kept_save(&k, "own"), "his mark is still there, and it is saved again as ever");
    rename(at, "own/aside"), mkdir(at, 0700); /* opens, but every read fails */
    kept_load(&k, "own", "old", book), check(k.unread && kept_save(&k, "own"), "nor one that opens and cannot be read"), rmdir(at);
    return !good;
}
