/* rules.c: what Files may do to the drive, without Ink: the rules of fsys.c and the pictures of picture.c, on made-up folders in a temporary place.
 * Ends with "N checks, M failed". The time of a folder of 2,000 files goes to the output too. */
#define _DARWIN_C_SOURCE
#include "../fsys.h"
#include "../picture.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <utime.h>

enum { STRIDE = 64 };
static int checks, failed;
#define OK(c, ...) do { checks++; if (!(c)) { failed++; printf("FAILED: "), printf(__VA_ARGS__), printf("\n"); } } while (0)
static char root[FS_PATH], trash[FS_PATH];
static fsys fs;

static void path(char *out, const char *a, const char *b) { snprintf(out, FS_PATH, "%s/%s", a, b); }
static void make(const char *dir, const char *name, const char *content) {
    char p[FS_PATH];
    path(p, dir, name);
    FILE *f = fopen(p, "w");
    if (f) fputs(content, f), fclose(f);
}
static void folder(const char *dir, const char *name) { char p[FS_PATH]; path(p, dir, name); mkdir(p, 0755); }
static int there(const char *dir, const char *name) { char p[FS_PATH]; struct stat st; path(p, dir, name); return !lstat(p, &st); }
static int has(const char *dir, const char *name) { /* exactly this name, not the drive's idea of it */
    DIR *d = opendir(dir);
    int is = 0;
    for (struct dirent *e; d && (e = readdir(d));) is |= !strcmp(e->d_name, name);
    if (d) closedir(d);
    return is;
}
static char *slurp(const char *dir, const char *name, char *out, size_t room) { char p[FS_PATH]; path(p, dir, name); FILE *f = fopen(p, "r"); size_t n = f ? fread(out, 1, room - 1, f) : 0; if (f) fclose(f); out[n] = 0; return out; }
static int said(const char *dir, const char *name, const char *want) { char b[256]; return !strcmp(slurp(dir, name, b, sizeof b), want); }
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static int find(const fs_item *it, int n, const char *name) { for (int i = 0; i < n; i++) if (!strcmp(it[i].name, name)) return i; return -1; }
static fs_item items[FS_MOST];
static fs_trashed junk[FS_MOST];

static void names(void) {
    OK(fs_valid_name("holiday.txt") && fs_valid_name("a b") && fs_valid_name("ünï.txt"), "ordinary names are good");
    OK(!fs_valid_name("") && !fs_valid_name(".hidden") && !fs_valid_name("a/b") && !fs_valid_name("a:b") && !fs_valid_name("a?") && !fs_valid_name("a\"b") && !fs_valid_name("x|y"), "names the drive cannot keep, or that would hide a thing");
    OK(!fs_valid_name("system") && !fs_valid_name("LINUX") && !fs_valid_name("wifi.conf") && !fs_valid_name("trailing "), "reserved names, and a space at the end");
    char long_name[300];
    memset(long_name, 'a', 255), long_name[255] = 0;
    OK(fs_valid_name(long_name), "255 bytes is the most");
    long_name[255] = 'a', long_name[256] = 0;
    OK(!fs_valid_name(long_name), "256 is too long");
    OK(fs_kind("a.TXT") == KIND_TEXT && fs_kind("a.pdf") == KIND_BOOK && fs_kind("page.html") == KIND_BOOK && fs_kind("a.PNG") == KIND_PICTURE && fs_kind("a.mp4") == KIND_FILM && fs_kind("a.zip") == KIND_OTHER && fs_kind("txt") == KIND_OTHER, "kinds by ending");
}

static void listing(void) {
    char sub[FS_PATH];
    folder(root, "Zeta"), folder(root, "alpha"), folder(root, "system"), folder(root, "linux"), folder(root, ".active-content-sandbox"), folder(root, ".trash"), folder(root, "Book.sdr"), folder(root, "x.sdr2");
    make(root, "b.txt", "b"), make(root, "A.txt", "a"), make(root, ".hidden", "h"), make(root, "wifi.conf", "secret"), make(root, "Nuts", "n");
    path(sub, root, "alpha"), symlink("/etc", (path(sub, root, "link"), sub));
    int total = 0, n = fs_list(&fs, root, items, FS_MOST, &total);
    OK(n == total && n == 10, "hidden names and .sdr folders are left out: %d", n);
    OK(find(items, n, ".hidden") < 0 && find(items, n, ".trash") < 0 && find(items, n, "Book.sdr") < 0 && find(items, n, "x.sdr2") >= 0, "which are hidden");
    OK(items[0].kind == KIND_FOLDER && !strcmp(items[0].name, "alpha") && !strcmp(items[1].name, "linux") && !strcmp(items[2].name, "system") && !strcmp(items[3].name, "x.sdr2") && !strcmp(items[4].name, "Zeta"), "folders first, by name, not by upper or lower case: %s %s %s", items[0].name, items[1].name, items[2].name);
    OK(!strcmp(items[5].name, "A.txt") && !strcmp(items[6].name, "b.txt") && !strcmp(items[7].name, "link") && !strcmp(items[8].name, "Nuts") && !strcmp(items[9].name, "wifi.conf"), "then the files: %s %s %s", items[5].name, items[6].name, items[7].name);
    OK(items[find(items, n, "system")].locked && items[find(items, n, "linux")].locked && items[find(items, n, "wifi.conf")].locked && !items[find(items, n, "alpha")].locked, "the system's things are locked");
    OK(items[find(items, n, "link")].kind == KIND_LINK, "a link is a link");
    path(sub, root, "linux"), make(sub, "boot.log", "x");
    n = fs_list(&fs, sub, items, FS_MOST, 0);
    OK(n == 1 && items[0].locked, "everything inside the system's folder is locked");
    path(sub, root, "alpha"), folder(sub, "inner"), make(sub, "f", "1"), make(sub, ".h", "1"), make(sub, "g.sdr", "1");
    fs_item f = {.kind = KIND_FOLDER};
    snprintf(f.name, sizeof f.name, "alpha");
    fs_info(&fs, root, &f);
    OK(f.known && f.count == 3, "a folder says how many things are in it, without the hidden ones: %d", f.count);
    snprintf(f.name, sizeof f.name, "b.txt"), f.kind = KIND_TEXT, fs_info(&fs, root, &f);
    OK(f.size == 1 && f.time > 1e9, "a file says its size and its time");
    OK(fs_list(&fs, "/nonexistent-folder", items, FS_MOST, 0) < 0, "a folder that is not there");
    path(sub, root, "link");
    OK(fs_list(&fs, sub, items, FS_MOST, 0) < 0, "a link is not entered");
}

static void ways(void) {
    char p[FS_PATH];
    OK(fs_inside(&fs, root) && fs_inside(&fs, (path(p, root, "alpha"), p)), "the root and what is under it");
    OK(!fs_inside(&fs, "/etc") && !fs_inside(&fs, (path(p, root, "../x"), p)) && !fs_inside(&fs, (path(p, root, "alpha/../b.txt"), p)) && !fs_inside(&fs, (path(p, root, "alpha/./f"), p)) && !fs_inside(&fs, (path(p, root, "alpha//f"), p)), "outside, and ways that wind");
    path(p, root, "link/passwd");
    OK(!fs_inside(&fs, p) && !fs_inside(&fs, (path(p, root, "link"), p)), "no way through a link");
    snprintf(p, sizeof p, "%s2", root);
    OK(!fs_inside(&fs, p), "a folder with the same beginning is not inside");
}

static void renaming(void) {
    char out[FS_NAME], b[256];
    make(root, "one.txt", "ONE"), make(root, "two.txt", "TWO"), make(root, "Three.TXT", "THREE");
    OK(fs_rename(&fs, root, "one.txt", "uno.txt", out) == FS_OK && !strcmp(out, "uno.txt") && there(root, "uno.txt") && !there(root, "one.txt"), "a plain rename");
    OK(fs_rename(&fs, root, "uno.txt", "two.txt", out) == FS_OK && !strcmp(out, "two 2.txt") && said(root, "two.txt", "TWO") && said(root, "two 2.txt", "ONE"), "a taken name gets a number, and nothing is written over: %s", out);
    OK(fs_rename(&fs, root, "two 2.txt", "three.txt", out) == FS_OK && !strcmp(out, "three 2.txt") && said(root, "Three.TXT", "THREE"), "the same name in other letters is taken, too: %s", out);
    OK(fs_rename(&fs, root, "three 2.txt", "THREE 2.txt", out) == FS_OK && !strcmp(out, "THREE 2.txt") && has(root, "THREE 2.txt") && !has(root, "three 2.txt"), "only the letters change: %s", out);
    OK(fs_rename(&fs, root, "b.txt", "b.txt", out) == FS_OK && !strcmp(out, "b.txt"), "the same name: nothing happens");
    OK(fs_rename(&fs, root, "b.txt", "a/b", out) == FS_BAD_NAME && there(root, "b.txt") && fs_rename(&fs, root, "b.txt", ".b", out) == FS_BAD_NAME && fs_rename(&fs, root, "b.txt", "", out) == FS_BAD_NAME, "bad names");
    OK(fs_rename(&fs, root, "system", "sys", out) == FS_LOCKED && fs_rename(&fs, root, "linux", "l", out) == FS_LOCKED && fs_rename(&fs, root, "wifi.conf", "w", out) == FS_LOCKED && there(root, "system"), "the system's things stay");
    folder(root, "box"), path(b, root, "box"), make(b, "wifi.conf", "k");
    OK(fs_rename(&fs, root, "box", "crate", out) == FS_LOCKED && there(root, "box"), "a folder with a key in it stays");
    folder(b, "deeper"), path(b, root, "box/deeper"), make(b, "authorized_keys", "k");
    OK(fs_rename(&fs, root, "box", "crate", out) == FS_LOCKED, "also when the key lies deeper");
    OK(fs_rename(&fs, root, "nothing", "x", out) == FS_MISSING, "a thing that is gone");
    path(b, root, "link");
    OK(fs_rename(&fs, root, "link", "link2", out) == FS_OK && there(root, "link2") && !there(root, "link"), "a link may be renamed: the link, not what it points to");
    rename((path(b, root, "link2"), b), (path(out, root, "link"), out));
    path(b, root, "link");
    OK(fs_rename(&fs, b, "passwd", "x", out) == FS_ELSEWHERE, "nothing through a link");
}

static void moving(void) {
    char out[FS_NAME], a[FS_PATH], b[FS_PATH];
    folder(root, "to"), folder(root, "from"), path(a, root, "from"), path(b, root, "to");
    make(a, "f.txt", "FROM"), make(b, "f.txt", "TO"), make(a, "g.txt", "G"), folder(a, "sub"), make(a, ".h", "x");
    OK(fs_move(&fs, a, "f.txt", b, out) == FS_OK && !strcmp(out, "f 2.txt") && said(b, "f.txt", "TO") && said(b, "f 2.txt", "FROM") && !there(a, "f.txt"), "a taken name in the other folder gets a number: %s", out);
    OK(fs_move(&fs, a, "g.txt", b, out) == FS_OK && !strcmp(out, "g.txt") && said(b, "g.txt", "G"), "a plain move");
    OK(fs_move(&fs, a, "sub", b, out) == FS_OK && there(b, "sub") && !there(a, "sub"), "a folder");
    OK(fs_move(&fs, root, "to", b, out) == FS_ELSEWHERE && there(root, "to"), "a folder cannot go into itself");
    folder(b, "in"), path(a, b, "in");
    OK(fs_move(&fs, root, "to", a, out) == FS_ELSEWHERE, "nor into what lies in it");
    path(a, root, "from");
    OK(fs_move(&fs, a, "g.txt", b, out) == FS_MISSING, "a thing that is gone");
    OK(fs_move(&fs, root, "system", b, out) == FS_LOCKED && fs_move(&fs, root, "wifi.conf", b, out) == FS_LOCKED && fs_move(&fs, root, "linux", b, out) == FS_LOCKED, "the system's things stay");
    path(a, root, "linux");
    OK(fs_move(&fs, root, "b.txt", a, out) == FS_LOCKED && !there(a, "b.txt"), "nothing goes into the system's folders");
    OK(fs_move(&fs, root, "b.txt", trash, out) == FS_ELSEWHERE || fs_move(&fs, root, "b.txt", trash, out) == FS_LOCKED, "nor into the trash by hand");
    path(a, root, "link");
    OK(fs_move(&fs, root, "b.txt", a, out) == FS_ELSEWHERE && there(root, "b.txt"), "nor through a link");
    OK(fs_move(&fs, root, "b.txt", root, out) == FS_OK && there(root, "b.txt"), "to where it is: nothing");
    OK(fs_move(&fs, "/etc", "hosts", root, out) == FS_ELSEWHERE, "nothing from outside");
}

static void trashing(void) {
    char ids[8][FS_ID], a[FS_PATH], out[FS_NAME];
    const char *name[8];
    folder(root, "bin"), path(a, root, "bin");
    make(a, "keep.txt", "KEEP"), make(a, "tab\tname%.txt", "TAB"), make(a, "new\nline.txt", "NL"), folder(a, "dir"), path(out, a, "dir"), make(out, "inside.txt", "IN");
    name[0] = "keep.txt", name[1] = "tab\tname%.txt", name[2] = "new\nline.txt", name[3] = "dir", name[4] = "gone.txt";
    OK(fs_trash_put(&fs, a, name, 5, ids) == 4 && !ids[4][0] && ids[0][0] && strcmp(ids[0], ids[1]), "four go, the one that is not there does not");
    OK(!there(a, "keep.txt") && !there(a, "dir") && there(trash, ids[0]) && there(trash, ids[3]), "they are in the trash");
    int n = fs_trash_list(&fs, junk, FS_MOST);
    int k = -1, t = -1;
    for (int i = 0; i < n; i++) k = !strcmp(junk[i].name, "keep.txt") ? i : k, t = !strcmp(junk[i].name, "tab\tname%.txt") ? i : t;
    OK(n == 4 && k >= 0 && !strcmp(junk[k].from, "bin") && t >= 0, "the list knows names, also odd ones, and where from: %d", n);
    OK(fs_trash_count(&fs) == 4, "four things");
    const char *back[3] = {ids[0], ids[1], ids[3]};
    make(a, "keep.txt", "NEW KEEP");
    int elsewhere = -1;
    OK(fs_trash_back(&fs, back, 3, &elsewhere) == 3 && elsewhere == 0, "three come back");
    OK(said(a, "keep.txt", "NEW KEEP") && said(a, "keep 2.txt", "KEEP") && said(a, "tab\tname%.txt", "TAB") && there(a, "dir") && said((path(out, a, "dir"), out), "inside.txt", "IN"), "back, with a number where the name was taken, a folder whole");
    OK(fs_trash_count(&fs) == 1 && fs_trash_list(&fs, junk, FS_MOST) == 1 && !strcmp(junk[0].name, "new\nline.txt"), "and one waits");
    /* a folder that is gone */
    folder(root, "short"), path(a, root, "short"), make(a, "s.txt", "S");
    name[0] = "s.txt";
    fs_trash_put(&fs, a, name, 1, ids);
    rmdir(a);
    back[0] = ids[0];
    OK(fs_trash_back(&fs, back, 1, &elsewhere) == 1 && elsewhere == 1 && said(root, "s.txt", "S"), "if its folder is gone it comes back to the top");
    /* the system's own are not deleted */
    name[0] = "system", name[1] = "wifi.conf", name[2] = "linux", name[3] = "box";
    OK(fs_trash_put(&fs, root, name, 4, ids) == 0 && there(root, "system") && there(root, "wifi.conf") && there(root, "box"), "the system's things and folders with keys are never deleted");
    OK(fs_trash_put(&fs, "/etc", (const char *[]){"hosts"}, 1, ids) == 0, "nothing from outside");
    path(a, root, "linux"), make(a, "x", "x");
    OK(fs_trash_put(&fs, a, (const char *[]){"x"}, 1, ids) == 0 && there(a, "x"), "nor from the system's folder");
}

static void orphans(void) {
    char ids[2][FS_ID], a[FS_PATH];
    /* a line without a thing (the power went after the list was written), a thing without a line, a list that is broken */
    path(a, trash, ".index");
    FILE *f = fopen(a, "a");
    fputs("t-1-1\t1\t/x\tghost.txt\nnot a line at all\n\n%ZZ\t1\t/x\tbad\n", f), fclose(f);
    make(trash, "lonely.txt", "L");
    int n = fs_trash_list(&fs, junk, FS_MOST), lonely = -1;
    for (int i = 0; i < n; i++) { OK(strcmp(junk[i].name, "ghost.txt") && strcmp(junk[i].name, "bad"), "a line without a thing, or a bad one, is left out"); if (!strcmp(junk[i].name, "lonely.txt")) lonely = i; }
    OK(lonely >= 0 && !junk[lonely].from[0], "a thing without a line is found");
    const char *back[1] = {"lonely.txt"};
    OK(fs_trash_back(&fs, back, 1, 0) == 1 && said(root, "lonely.txt", "L"), "and put back");
    /* the list cannot grow (a full drive): the thing goes into the trash all the same */
    path(a, trash, ".index.tmp"), mkdir(a, 0755);
    make(root, "full.txt", "FULL");
    OK(fs_trash_put(&fs, root, (const char *[]){"full.txt"}, 1, ids) == 1 && !there(root, "full.txt") && !strcmp(ids[0], "full.txt") && there(trash, "full.txt"), "a list that cannot grow does not keep him from deleting");
    rmdir(a);
    back[0] = ids[0];
    OK(fs_trash_back(&fs, back, 1, 0) == 1 && said(root, "full.txt", "FULL"), "and from getting it back");
    char longer[100];
    memset(longer, 'n', 60), longer[60] = 0, strcat(longer, ".txt");
    make(root, longer, "LONG");
    path(a, trash, ".index.tmp"), mkdir(a, 0755);
    OK(fs_trash_put(&fs, root, (const char *[]){longer}, 1, ids) == 0 && there(root, longer), "a name too long to be found again stays where it is");
    rmdir(a);
}

static int count_files(const char *dir) { DIR *d = opendir(dir); int n = 0; for (struct dirent *e; d && (e = readdir(d));) n += strcmp(e->d_name, ".") && strcmp(e->d_name, ".."); if (d) closedir(d); return n; }
static void emptying(void) {
    char outside[FS_PATH], a[FS_PATH], b[FS_PATH];
    snprintf(outside, sizeof outside, "%s2", root), mkdir(outside, 0755), make(outside, "precious.txt", "P");
    make(root, "e1.txt", "1"), folder(root, "e2"), path(a, root, "e2"), make(a, "x.txt", "2"), folder(a, "d"), path(b, a, "d"), make(b, "y", "3");
    path(b, trash, "sneaky"), symlink(outside, b);
    fs_trash_put(&fs, root, (const char *[]){"e1.txt", "e2"}, 2, (char (*)[FS_ID])(char[2][FS_ID]){{0}});
    OK(fs_trash_count(&fs) >= 3, "there is something to empty");
    OK(fs_trash_empty(&fs) == 0 && fs_trash_count(&fs) == 0 && count_files(trash) == 0, "all is gone, also the list");
    OK(said(outside, "precious.txt", "P") && there(root, "system") && there(root, "wifi.conf") && there(root, "b.txt"), "and nothing that lies outside the trash");
    unlink((path(a, outside, "precious.txt"), a)), rmdir(outside);
}

static void roomy(void) {
    char big[FS_PATH], p[FS_PATH];
    folder(root, "big"), path(big, root, "big");
    for (int i = 0; i < 2000; i++) { char name[40]; snprintf(name, sizeof name, "file %04d.txt", (i * 7919) % 2000); make(big, name, "x"); }
    double t0 = ms();
    int total = 0, n = fs_list(&fs, big, items, FS_MOST, &total);
    double t1 = ms();
    for (int i = 0; i < 12; i++) fs_info(&fs, big, &items[i]);
    double t2 = ms();
    OK(n == 2000 && total == 2000 && !strcmp(items[0].name, "file 0000.txt") && !strcmp(items[1999].name, "file 1999.txt"), "2,000 files, in order");
    printf("2,000 files: list %.1f ms, the first twelve rows' sizes %.1f ms\n", t1 - t0, t2 - t1);
    OK(t1 - t0 < 300, "the list opens quickly: %.1f ms", t1 - t0);
    int more = fs_list(&fs, big, items, 100, &total);
    OK(more == 100 && total == 2000, "with room for fewer, it says how many there were");
    /* what arrives is noticed */
    long long before = fs_stamp(big);
    struct utimbuf old = {1000000000, 1000000000};
    utime(big, &old);
    before = fs_stamp(big);
    make(big, "new.txt", "n");
    OK(fs_stamp(big) != before, "a new file changes the stamp");
    path(p, big, "new.txt"), unlink(p);
    OK(fs_stamp("/nonexistent-folder") < 0, "no stamp for what is not there");
}

/* ---- pictures ---- */
static void write_file(const char *dir, const char *name, const void *b, size_t n) { char p[FS_PATH]; path(p, dir, name); FILE *f = fopen(p, "wb"); if (f) fwrite(b, 1, n, f), fclose(f); }
static void put32(uint8_t *b, uint32_t v) { b[0] = (uint8_t)(v >> 24), b[1] = (uint8_t)(v >> 16), b[2] = (uint8_t)(v >> 8), b[3] = (uint8_t)v; }
static size_t png_of(uint8_t *out, int w, int h, int type, int interlaced, const uint8_t *rows, size_t bytes) { /* stored blocks only: no CRC and no Adler, which are not looked at */
    size_t at = 8;
    memcpy(out, "\x89PNG\r\n\x1a\n", 8);
    put32(out + at, 13), memcpy(out + at + 4, "IHDR", 4), put32(out + at + 8, (uint32_t)w), put32(out + at + 12, (uint32_t)h), out[at + 16] = 8, out[at + 17] = (uint8_t)type, out[at + 18] = out[at + 19] = 0, out[at + 20] = (uint8_t)interlaced, at += 12 + 13;
    size_t raw = (bytes + 1) * (size_t)h, z = 2 + 5 + raw + 4;
    put32(out + at, (uint32_t)z), memcpy(out + at + 4, "IDAT", 4), out[at + 8] = 0x78, out[at + 9] = 1, out[at + 10] = 1, out[at + 11] = (uint8_t)raw, out[at + 12] = (uint8_t)(raw >> 8), out[at + 13] = (uint8_t)~raw, out[at + 14] = (uint8_t)(~raw >> 8);
    for (int y = 0; y < h; y++) out[at + 15 + (size_t)y * (bytes + 1)] = 0, memcpy(out + at + 16 + (size_t)y * (bytes + 1), rows + (size_t)y * bytes, bytes);
    at += 8 + z + 4;
    put32(out + at, 0), memcpy(out + at + 4, "IEND", 4), at += 12;
    return at;
}
static void pictures(void) {
    static picture pic;
    uint8_t file[4096], grey[6] = {0, 85, 170, 255, 10, 20}, rgb[2 * 3 * 2] = {255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255};
    OK(picture_open(&pic), "memory for pictures");
    write_file(root, "g.png", file, png_of(file, 3, 2, 0, 0, grey, 3));
    OK(picture_load(&pic, "/dev/null") != PIC_OK && picture_load(&pic, "/nonexistent") == PIC_UNREADABLE, "nothing is not a picture");
    char p[FS_PATH];
    path(p, root, "g.png");
    OK(picture_load(&pic, p) == PIC_OK && pic.w == 3 && pic.h == 2 && !memcmp(pic.grey, grey, 6), "a grey PNG");
    write_file(root, "c.png", file, png_of(file, 2, 2, 2, 0, rgb, 6));
    path(p, root, "c.png");
    OK(picture_load(&pic, p) == PIC_OK && pic.w == 2 && pic.grey[0] > 70 && pic.grey[0] < 80 && pic.grey[1] > 145 && pic.grey[1] < 155 && pic.grey[2] > 25 && pic.grey[2] < 35 && pic.grey[3] >= 253, "a colour PNG becomes grey as the eye sees it: %d %d %d %d", pic.grey[0], pic.grey[1], pic.grey[2], pic.grey[3]);
    write_file(root, "i.png", file, png_of(file, 3, 2, 0, 1, grey, 3));
    path(p, root, "i.png");
    OK(picture_load(&pic, p) == PIC_BAD && pic.w == 0, "an interlaced PNG is said to be bad, not guessed");
    uint8_t bmp[54 + 8] = {'B', 'M', 62, 0, 0, 0, 0, 0, 0, 0, 54, 0, 0, 0, 40, 0, 0, 0, 2, 0, 0, 0, 2, 0, 0, 0, 1, 0, 24, 0}; /* 2 x 2, 24 bits, bottom row first, rows of 8 bytes */
    uint8_t pix[16] = {255, 255, 255, 0, 0, 0, 0, 0, 0, 0, 255, 255, 255, 255, 0, 0}; /* bottom: white, black. top: red (blue 0, green 0, red 255), white */
    memcpy(file, bmp, 54), memcpy(file + 54, pix, 16);
    write_file(root, "b.bmp", file, 70);
    path(p, root, "b.bmp");
    OK(picture_load(&pic, p) == PIC_OK && pic.w == 2 && pic.h == 2 && pic.grey[2] == 255 && pic.grey[3] == 0 && pic.grey[1] == 255 && pic.grey[0] > 70 && pic.grey[0] < 80, "a BMP, upright: %d %d %d %d", pic.grey[0], pic.grey[1], pic.grey[2], pic.grey[3]);
    srand(7);
    int bad = 0;
    for (int round = 0; round < 300; round++) { /* a broken file must never be more than "bad" */
        size_t n = 50 + (size_t)(rand() % 300);
        for (size_t i = 0; i < n; i++) file[i] = (uint8_t)rand();
        if (round % 2) memcpy(file, "\x89PNG\r\n\x1a\n", 8); else memcpy(file, "BM", 2);
        write_file(root, "junk.png", file, n), path(p, root, "junk.png");
        bad += picture_load(&pic, p) == PIC_OK;
    }
    OK(bad < 5, "random bytes are not pictures: %d took", bad);
    path(p, root, "b.bmp");
    picture_load(&pic, p);
    static uint8_t px[STRIDE * 100];
    memset(px, 7, sizeof px);
    paper on = {px, 40, 40, STRIDE, {0, 0, 40, 40}};
    picture_draw(&pic, &on, (box){0, 0, 40, 40});
    OK(px[20 * STRIDE + 20] != 7 && px[0] != 7, "it is drawn, with the ground around it");
    path(p, root, "i.png");
    picture_load(&pic, p);
    picture_draw(&pic, &on, (box){0, 0, 40, 40}); /* nothing to draw: only the ground */
    OK(px[20 * STRIDE + 20] == px[0], "no picture: only the ground");
}

int main(void) {
    char tmp[] = "/tmp/files-rules-XXXXXX";
    if (!mkdtemp(tmp)) return 2;
    snprintf(root, sizeof root, "%s/us", tmp), mkdir(root, 0755);
    snprintf(trash, sizeof trash, "%s/.trash", root);
    fs_open(&fs, root, trash);
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : ".");
    names(), listing(), ways(), renaming(), moving(), trashing(), orphans(), emptying(), roomy(), pictures();
    char cmd[FS_PATH + 16];
    snprintf(cmd, sizeof cmd, "rm -rf '%s'", tmp);
    if (system(cmd)) printf("(could not remove %s)\n", tmp);
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
