/* Saving, opening and listing notes, in a folder of its own (argv 1). The power is cut after every single call to the system. */
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#include "../note.h"
#include <dirent.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/time.h>
#include <unistd.h>
static long checks, failed;
static int ok_at(int good, int line, const char *what) {
    checks++;
    if (!good && ++failed < 30) printf("FAILED line %d: %s\n", line, what);
    return good;
}
#define OK(x) ok_at(!!(x), __LINE__, #x)
static char root[300], dir[400], P[900];
static const char *in(const char *file) { snprintf(P, sizeof P, "%s/%s", dir, file); return P; }
static void folder(const char *name) { snprintf(dir, sizeof dir, "%s/%s", root, name); }
static void put(const char *file, const char *s, int n) { FILE *f = fopen(in(file), "wb"); if (OK(f)) fwrite(s, 1, (size_t)n, f), fclose(f); }
static int get(const char *file, char *out, int room) { FILE *f = fopen(in(file), "rb"); int n = f ? (int)fread(out, 1, (size_t)room - 1, f) : -1; if (f) fclose(f); out[n < 0 ? 0 : n] = 0; return n; }
static int has(const char *file, const char *s) { static char b[5000]; return get(file, b, sizeof b) == (int)strlen(s) && !strcmp(b, s); }
static int files(int hidden) { DIR *d = opendir(dir); int n = 0; for (struct dirent *e; d && (e = readdir(d));) n += (e->d_name[0] == '.') == hidden && strcmp(e->d_name, ".") && strcmp(e->d_name, ".."); if (d) closedir(d); return n; }
static int is(const text *t, const char *s) { static char b[5000]; return text_read(t, 0, t->len, b, sizeof b) == t->len && !strcmp(b, s); }

/* The watch: counts, writes down, stops the program or lets a call fail. */
typedef struct { int calls, stop_at, fail_at, why, few; const char *only; char log[4000]; } spy;
static int spying(void *me, const char *call) {
    spy *s = me;
    if (s->calls++ == s->stop_at) _exit(9);
    if (!s->only || !strcmp(s->only, call)) { if (s->fail_at-- == 0) return -s->why; }
    strcat(s->log, call), strcat(s->log, ";");
    return s->few && !strcmp(call, "write") ? s->few : 0;
}
static text t;
static void round_trip(const char *file, const char *title, const char *body, const char *as) {
    note n = {0};
    put("r.txt", file, (int)strlen(file));
    OK(note_load(&n, dir, "r.txt", &t) == NOTE_OPEN && !strcmp(n.title, title) && is(&t, body));
    OK(note_save(&n, &t) == NOTE_SAME && has("r.txt", file)); /* opened is not changed */
    text_put(&t, 0, "x", 1), OK(note_save(&n, &t) == NOTE_SAVED);
    text_back(&t, 0, 1), OK(note_save(&n, &t) == NOTE_SAVED && has("r.txt", as));
    OK(note_load(&n, dir, "r.txt", &t) == NOTE_OPEN && !strcmp(n.title, title) && is(&t, body));
}
static void formats(void) {
    static char s[3000], q[3000];
    folder("formats"), mkdir(dir, 0755);
    round_trip("Title\nbody\nmore\n", "Title", "body\nmore\n", "Title\nbody\nmore\n");
    round_trip("Title", "Title", "", "Title"), round_trip("Title\n", "Title", "", "Title"), round_trip("", "", "", "");
    round_trip("\nbody", "", "body", "\nbody"), round_trip("\n\nbody", "", "\nbody", "\n\nbody"), round_trip("Title\n\nbody", "Title", "\nbody", "Title\n\nbody");
    round_trip("Title\r\nbody\r\n", "Title", "body\r\n", "Title\r\nbody\r\n");
    round_trip("caf\xC3\xA9 \xFF\nb\xE9", "caf\xC3\xA9 \xFF", "b\xE9", "caf\xC3\xA9 \xFF\nb\xE9"); /* broken bytes come back as they were */
    memset(s, 'x', 121), strcpy(s + 121, "\nbody"), round_trip(s, "", s, s); /* no title but text */
    snprintf(q, sizeof q, "\n%s", s), round_trip(q, "", s, s);
    s[120] = '\n', strcpy(s + 121, "body"), strncpy(q, s, 120), q[120] = 0, round_trip(s, q, "body", s);
    for (int i = 0; i < 120; i++) memcpy(s + 4 * i, "\xF0\x9F\x98\x80", 4);
    strcpy(s + 480, "\nbody"), memcpy(q, s, 480), q[480] = 0, round_trip(s, q, "body", s);
    memset(s, 0x80, 600), strcpy(s + 600, "\nb"), round_trip(s, "", s, s);
    note n = {0};
    note_title(&n, "a\nb", 3), OK(!strcmp(n.title, "a"));
    memset(s, 'y', 200), note_title(&n, s, 200), OK(strlen(n.title) == 120), note_title(&n, s, 120), OK(strlen(n.title) == 120), note_title(&n, "", 0), OK(!n.title[0]);
    put("zero.txt", "a\0b\nc", 5), OK(note_load(&n, dir, "zero.txt", &t) == NOTE_OPEN && t.len == 5 && !n.title[0]);
    n.watch = 0, put("t.txt", "Old\nbody", 8), note_load(&n, dir, "t.txt", &t), note_title(&n, "New", 3), OK(note_save(&n, &t) == NOTE_SAVED && has("t.txt", "New\nbody")); /* only the title is new */
    text_all(&t), text_back(&t, 0, 1), note_title(&n, "", 0), OK(note_save(&n, &t) == NOTE_SAVED && has("t.txt", "")); /* emptied: the file stays */
}
static void both_kept(void) {
    note n = {0}, m = {0};
    static text u;
    folder("both"), mkdir(dir, 0755);
    OK(text_open(&u, 5000, 0));
    put("Note.txt", "T\none", 5), note_load(&n, dir, "Note.txt", &t), note_load(&m, dir, "Note.txt", &u);
    text_put(&t, 0, "+a", 2), OK(note_save(&n, &t) == NOTE_SAVED);
    put("nOTE-2.TXT", "taken", 5); /* on FAT this is the name Note-2.txt */
    text_put(&u, 0, "+b", 2), OK(note_save(&m, &u) == NOTE_BOTH && !strcmp(m.file, "Note-3.txt"));
    OK(has("Note.txt", "T\none+a") && has("Note-3.txt", "T\none+b") && has("nOTE-2.TXT", "taken"));
    text_put(&u, 0, "c", 1), OK(note_save(&m, &u) == NOTE_SAVED && has("Note-3.txt", "T\none+bc") && files(0) == 3);
    unlink(in("Note.txt")), text_put(&t, 0, "d", 1), OK(note_save(&n, &t) == NOTE_SAVED && has("Note.txt", "T\none+ad")); /* gone meanwhile: his text comes back */
    put("Note.txt", "T\nONE+ad", 8), text_put(&t, 0, "e", 1), OK(note_save(&n, &t) == NOTE_BOTH && has("Note.txt", "T\nONE+ad")); /* as long as before, but not the same */
    put(n.file, "theirs", 6), text_all(&t), text_back(&t, 0, 1), note_title(&n, "", 0), OK(note_save(&n, &t) == NOTE_SAME && has(n.file, "theirs"));
    /* a new note: a free name, no file before there is something in it, never over one that came meanwhile */
    time_t now = 1766400000;
    note_new(&n, dir, &t, now);
    int k = files(0);
    OK(!strncmp(n.file, "note-2025", 9) && strlen(n.file) == 24 && note_save(&n, &t) == NOTE_SAME && files(0) == k);
    text_put(&t, 0, "hello", 5), put(n.file, "other", 5), OK(note_save(&n, &t) == NOTE_BOTH && files(0) == k + 2 && has(n.file, "\nhello"));
    note_new(&m, dir, &u, now), OK(strcmp(m.file, n.file) && strstr(m.file, "-3.txt"));
    /* too long, or not to be read: never written */
    static char big[TEXT_MOST + 3000];
    memset(big, 'z', sizeof big), put("big.txt", big, sizeof big);
    static text w;
    OK(text_open(&w, TEXT_MOST, 0) && note_load(&n, dir, "big.txt", &w) == NOTE_LONG && w.len == TEXT_MOST && !text_put(&w, 0, "a", 1));
    w.frozen = 0, text_go(&w, TEXT_END), text_back(&w, 0, 1), OK(note_save(&n, &w) == NOTE_SAME);
    memcpy(big, "Title\n", 6), put("big.txt", big, TEXT_MOST + 6), OK(note_load(&n, dir, "big.txt", &w) == NOTE_OPEN && w.len == TEXT_MOST);
    text_back(&w, 0, 1), OK(note_save(&n, &w) == NOTE_SAVED && note_load(&n, dir, "big.txt", &w) == NOTE_OPEN && w.len == TEXT_MOST - 1);
    spy s = {.stop_at = -1, .fail_at = 0, .why = EIO, .only = "read"};
    n.watch = spying, n.me = &s, OK(note_load(&n, dir, "Note.txt", &t) == NOTE_LOCKED && n.why == EIO && !text_put(&t, 0, "a", 1) && note_save(&n, &t) == NOTE_SAME);
    n.watch = 0, OK(note_load(&n, dir, "nothing.txt", &t) == NOTE_OPEN && t.len == 0);
    text_close(&u), text_close(&w);
}
static void troubles(void) { /* every call fails once: the old note is whole, nothing is left over, and the next save works */
    static const int why[] = {ENOSPC, EIO, EROFS};
    folder("trouble"), mkdir(dir, 0755);
    int calls = 1;
    for (int w = 0; w < 3; w++) for (int at = 0; at < calls; at++) {
        note n = {0};
        spy s = {.stop_at = -1, .fail_at = -1};
        put("n.txt", "T\nold", 5), n.watch = spying, n.me = &s;
        note_load(&n, dir, "n.txt", &t), text_put(&t, 0, " and new", 8);
        s.calls = 0, s.fail_at = at, s.why = why[w], s.few = 3, s.log[0] = 0;
        int r = note_save(&n, &t);
        if (at == 0 && w == 0) { spy c = s; c.fail_at = -1, c.calls = 0, c.log[0] = 0, n.me = &c; text_put(&t, 0, "!", 1), note_save(&n, &t), calls = c.calls, n.me = &s; OK(calls > 9); put("n.txt", "T\nold", 5), note_load(&n, dir, "n.txt", &t), text_put(&t, 0, " and new", 8), s.fail_at = 0, r = note_save(&n, &t); }
        int renamed = strstr(s.log, "rename;") != 0;
        OK(r == NOTE_FAILED && n.why == why[w]);
        OK(has("n.txt", renamed ? "T\nold and new" : "T\nold")), OK(files(0) == 1 && files(1) == 0);
        s.fail_at = -1, OK(note_save(&n, &t) == NOTE_SAVED && has("n.txt", "T\nold and new") && files(0) == 1 && files(1) == 0);
    }
    /* full after so many bytes: here a disk that takes 5 more */
    note n = {0};
    spy s = {.stop_at = -1, .fail_at = 2, .why = ENOSPC, .only = "write", .few = 2};
    put("n.txt", "T\nold", 5), note_load(&n, dir, "n.txt", &t), text_put(&t, 0, " and new", 8), n.watch = spying, n.me = &s;
    OK(note_save(&n, &t) == NOTE_FAILED && has("n.txt", "T\nold") && files(1) == 0);
    n.watch = 0, folder("rescue"), OK(note_keep(&n, &t, dir) == NOTE_SAVED && has("n.txt", "T\nold and new"));
    char from[400];
    strcpy(from, dir), put("half.tmp", "x", 1), folder("trouble");
    OK(note_bring_back(&n, from, dir) == 1 && has("n.txt", "T\nold") && has("n-2.txt", "T\nold and new") && note_bring_back(&n, from, dir) == 0 && files(0) == 2);
}
/* The power goes. What was not written through may be gone: a file without its fsync is taken as empty. */
static void cuts(void) {
    static const char *const now[] = {"T\nold", "T\nold and new", "T\ntheirs"};
    spy *s = mmap(0, sizeof *s, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANON, -1, 0);
    char name[32];
    for (int kind = 0; kind < 3; kind++) { /* over the old one; the first save of a new note; somebody else changed it */
        int at = 0, over = 0;
        for (; !over; at++) {
            snprintf(name, sizeof name, "cut%d-%d", kind, at), folder(name), mkdir(dir, 0755);
            if (kind != 1) put("n.txt", now[0], 5);
            memset(s, 0, sizeof *s), s->stop_at = -1, s->fail_at = -1;
            fflush(stdout);
            pid_t p = fork();
            if (!p) {
                note n = {.watch = spying, .me = s};
                note_load(&n, dir, "n.txt", &t);
                text_put(&t, 0, kind == 1 ? "T\nold and new" : " and new", kind == 1 ? 13 : 8);
                if (kind == 1) note_title(&n, "T", 1), text_set(&t, "old and new", 11);
                if (kind == 2) put("n.txt", now[2], 8);
                s->calls = 0, s->stop_at = at, s->few = 4, s->log[0] = 0;
                int r = note_save(&n, &t);
                _exit(r == (kind == 2 ? NOTE_BOTH : NOTE_SAVED) ? 0 : 1);
            }
            int st;
            waitpid(p, &st, 0);
            OK(WIFEXITED(st) && (WEXITSTATUS(st) == 9 || WEXITSTATUS(st) == 0));
            over = WEXITSTATUS(st) == 0;
            const char *f = strstr(s->log, "fsync;"), *r = strstr(s->log, "rename;"), *mine = kind == 2 ? "n-2.txt" : "n.txt";
            if (r && !(f && f < r)) put(mine, "", 0);
            if (over) OK(r && !strcmp(r, "rename;fsync;open;fsync folder;")); /* before it says "saved" */
            int new_there = has(mine, now[1]);
            if (kind == 0) OK(new_there || has("n.txt", now[0]));
            if (kind == 1) OK(new_there || files(0) == 0);
            if (kind == 2) OK(has("n.txt", now[2]) && files(0) == (new_there ? 2 : 1));
            OK(new_there == (r != 0) && (!over || new_there));
            note n = {0}; /* the next day: what lies around does not disturb, and is not touched */
            int left = files(1);
            OK(left == (strstr(s->log, "create;") && !r));
            note_load(&n, dir, mine, &t), text_put(&t, 0, "?", 1), OK(note_save(&n, &t) == NOTE_SAVED && files(1) == left);
            note_item l[4];
            OK(note_list(dir, l, 4) == files(0));
        }
        OK(at > 9);
    }
}
static void lists(void) {
    static note_item l[600];
    char name[64], s[700];
    folder("list"), OK(note_list(dir, l, 600) == 0), mkdir(dir, 0755);
    for (int i = 0; i < 500; i++) {
        snprintf(name, sizeof name, "note-%03d.txt", i);
        put(name, s, snprintf(s, sizeof s, "Title %d\n\n  first line %d\nsecond", i, i));
        struct timeval tv[2] = {{1700000000 + i * 37 % 500, 0}, {1700000000 + i * 37 % 500, 0}};
        utimes(in(name), tv);
    }
    put("._note.txt", "x", 1), put("a.md", "x", 1), snprintf(P, sizeof P, "%s/folder.txt", dir), mkdir(P, 0755);
    OK(note_list(dir, l, 600) == 500);
    int good = 1;
    for (int i = 0; i < 500; i++) {
        int k = atoi(l[i].file + 5);
        good &= l[i].time == 1700000499 - i && k * 37 % 500 == 499 - i;
        snprintf(s, sizeof s, "Title %d", k), good &= !strcmp(l[i].title, s);
        snprintf(s, sizeof s, "first line %d", k), good &= !strncmp(l[i].lines, s, strlen(s));
    }
    OK(good);
    OK(note_list(dir, l, 40) == 40);
    for (int i = 0; i < 40; i++) OK(l[i].time == 1700000499 - i); /* more than there is room for: the newest stay */
    OK(note_list(dir, l, 0) == 0);
    folder("list2"), mkdir(dir, 0755);
    put("a.txt", "", 0), OK(note_list(dir, l, 9) == 1 && !l[0].title[0] && !l[0].lines[0]);
    put("a.txt", "\nhi\r\n", 5), OK(note_list(dir, l, 9) == 1 && !l[0].title[0] && !strcmp(l[0].lines, "hi"));
    put("a.txt", "\xEF\xBB\xBFTi\ttle\r\nx\xFF", 14), OK(note_list(dir, l, 9) == 1 && !strcmp(l[0].title, "Ti tle") && !strcmp(l[0].lines, "x\xEF\xBF\xBD"));
    for (int i = 0; i < 660; i += 3) memcpy(s + i, "\xE0\xB0\x95", 3);
    put("a.txt", s, 660), OK(note_list(dir, l, 9) == 1 && !l[0].title[0] && strlen(l[0].lines) == 258);
    put("a.txt", "Shop\n\nmilk\r\n  bread \n\n\nfour\nfive\nsix\nseven", 45), OK(note_list(dir, l, 9) == 1 && !strcmp(l[0].title, "Shop") && !strcmp(l[0].lines, "milk\nbread\nfour\nfive\nsix"));
    for (int i = 0; i < 640; i++) s[i] = i % 100 == 99 ? '\n' : 'x';
    put("a.txt", s, 640), OK(note_list(dir, l, 9) == 1 && strlen(l[0].lines) < sizeof l[0].lines); /* long lines: as many as there is room for */
}
static void clips(void) {
    static char work[9000];
    text_clip c, d;
    note n = {0};
    folder("clip"), OK(clip_open(&c, 500) && clip_open(&d, 500));
    OK(clip_set(&c, "Books", "T", "page 3", 9, "passage", 7, "before ", 7, " after", 6) && clip_save(&n, &c, dir, "clip", work, sizeof work) && clip_save(&n, &c, dir, "clip", work, sizeof work));
    OK(files(0) == 1 && files(1) == 0 && clip_load(&d, in("clip"), work, sizeof work) && !strcmp(d.text, "passage") && !strcmp(d.before, "before ") && !strcmp(d.after, " after"));
    OK(!clip_load(&d, in("none"), work, sizeof work) && !strcmp(d.text, "passage") && !clip_save(&n, &c, dir, "clip", work, 20));
    clip_close(&c), clip_close(&d);
}
int main(int argc, char **argv) {
    if (argc < 2) return 2;
    snprintf(root, sizeof root, "%s", argv[1]), mkdir(root, 0755);
    OK(text_open(&t, 5000, 0));
    formats(), both_kept(), troubles(), cuts(), lists(), clips();
    text_close(&t);
    printf("%ld checks, %ld failed\n", checks, failed);
    return failed != 0;
}
