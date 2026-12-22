/* dict.c: see dict.h. Carried over from v1.0 (apps/books/stardict.h); new: the index is not copied into memory, and all forms of a word are looked for in one go. */
#define _DARWIN_C_SOURCE
#include "dict.h"
#include "../../../third_party/puff/puff.h"
#include <ctype.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

enum { FORMS = 24 };
static int ends(const char *s, const char *tail) { size_t a = strlen(s), b = strlen(tail); return a >= b && !strcmp(s + a - b, tail); }
static long long number(const unsigned char *p, int n) { long long v = 0; while (n-- > 0) v = v << 8 | *p++; return v; } /* the high byte first */

/* ---- which there are ---- */
static void add(dict *d, const char *ifo) {
    char line[700], at[620];
    struct stat s;
    int base = (int)strlen(ifo) - 4;
    if (d->books >= DICT_MOST || !ends(ifo, ".ifo")) return;
    FILE *f = fopen(ifo, "re");
    if (!f) return;
    dict_book b = {.packed = 1};
    int good = fgets(line, sizeof line, f) && !strncmp(line, "StarDict's dict ifo file", 24);
    while (good && fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0;
        char *v = strchr(line, '=');
        if (!v) continue;
        *v++ = 0;
        if (!strcmp(line, "bookname")) snprintf(b.name, sizeof b.name, "%s", v);
        else if (!strcmp(line, "sametypesequence")) snprintf(b.types, sizeof b.types, "%s", v);
        else if (!strcmp(line, "idxoffsetbits")) b.wide = atoi(v) == 64;
    }
    fclose(f);
    snprintf(b.file, sizeof b.file, "%.*s.dict.dz", base, ifo);
    if (stat(b.file, &s)) b.packed = 0, snprintf(b.file, sizeof b.file, "%.*s.dict", base, ifo);
    snprintf(at, sizeof at, "%.*s.idx", base, ifo);
    int fd = good && !access(b.file, R_OK) ? open(at, O_RDONLY | O_CLOEXEC) : -1;
    if (fd < 0) return;
    void *all = !fstat(fd, &s) && s.st_size > 0 ? mmap(0, (size_t)s.st_size, PROT_READ, MAP_PRIVATE, fd, 0) : MAP_FAILED;
    close(fd);
    if (all == MAP_FAILED) return;
    b.index = all, b.index_n = (long)s.st_size;
    if (!b.name[0]) { const char *slash = strrchr(ifo, '/') + 1; snprintf(b.name, sizeof b.name, "%.*s", (int)(ifo + base - slash), slash); }
    int i = d->books++;
    for (; i > 0 && strcasecmp(d->book[i - 1].name, b.name) > 0; i--) d->book[i] = d->book[i - 1];
    d->book[i] = b;
}
static void look(dict *d, const char *folder, int depth) {
    DIR *f = opendir(folder);
    struct stat s;
    char at[600];
    for (struct dirent *e; f && (e = readdir(f));) {
        if (e->d_name[0] == '.' || snprintf(at, sizeof at, "%s/%s", folder, e->d_name) >= (int)sizeof at || stat(at, &s)) continue;
        if (S_ISREG(s.st_mode)) add(d, at);
        else if (S_ISDIR(s.st_mode) && depth < 2) look(d, at, depth + 1);
    }
    if (f) closedir(f);
}
int dict_any(dict *d, const char *folders) {
    char one[600];
    for (const char *p = folders; !d->looked && *p; p += strcspn(p, ":"), p += *p == ':') snprintf(one, sizeof one, "%.*s", (int)strcspn(p, ":"), p), look(d, one, 0);
    return d->looked = 1, d->books;
}
void dict_close(dict *d) { for (int i = 0; i < d->books; i++) munmap((void *)(uintptr_t)d->book[i].index, (size_t)d->book[i].index_n); d->books = d->looked = 0; }

/* ---- reading an entry ---- */
/* The table of chunks stands in the header of the gzip file, in the extra field "RA": length of a chunk, how many, and the packed size of each. Every chunk ends with a full
 * flush, so it unpacks by itself once an empty last block is put behind it. */
static int unpack(dict *d, FILE *f, long long at, long size) {
    static const unsigned char last[5] = {1, 0, 0, 0xff, 0xff};
    unsigned char *h = d->head, *table = 0;
    if (fread(h, 1, 12, f) != 12 || h[0] != 0x1f || h[1] != 0x8b || h[2] != 8 || !(h[3] & 4)) return 0;
    int flags = h[3], extra = h[10] | h[11] << 8, chunks = 0;
    if (fread(h, 1, (size_t)extra, f) != (size_t)extra) return 0;
    for (int i = 0; i + 10 <= extra; i += 4 + (h[i + 2] | h[i + 3] << 8)) if (h[i] == 'R' && h[i + 1] == 'A') { table = h + i + 6; break; }
    if (!table) return 0;
    long one = table[0] | table[1] << 8;
    chunks = table[2] | table[3] << 8;
    if (!one || table + 4 + 2 * chunks > h + extra) return 0;
    if (flags & 8) while (fgetc(f) > 0) {}  /* the name of the file, a comment, a sum */
    if (flags & 16) while (fgetc(f) > 0) {}
    if (flags & 2) fseek(f, 2, SEEK_CUR);
    long long place = ftello(f);
    unsigned char *out = d->raw;
    for (long k = 0; size > 0; k++) {
        if (k >= chunks) return 0;
        unsigned long n = table[4 + 2 * k] | table[5 + 2 * k] << 8, in = n + 5, got = sizeof d->chunk;
        if ((k + 1) * (long long)one > at) {
            if (fseeko(f, place, SEEK_SET) || fread(d->packed, 1, n, f) != n) return 0;
            memcpy(d->packed + n, last, 5);
            long from = (long)(at - k * (long long)one);
            if (puff(d->chunk, &got, d->packed, &in) || (long)got <= from) return 0;
            long part = (long)got - from < size ? (long)got - from : size;
            memcpy(out, d->chunk + from, (size_t)part), out += part, at += part, size -= part;
        }
        place += (long long)n;
    }
    return 1;
}
static int fetch(dict *d, const dict_book *b, long long at, long size) { /* into `raw` */
    FILE *f = fopen(b->file, "re");
    int good = f && size > 0 && (b->packed ? unpack(d, f, at, size) : !fseeko(f, at, SEEK_SET) && fread(d->raw, 1, (size_t)size, f) == (size_t)size);
    if (f) fclose(f);
    return good;
}

/* ---- the text of an entry ---- */
static void put(dict *d, const char *s, long n) { if (n > 0 && n < DICT_TEXT - d->text_n) memcpy(d->text + d->text_n, s, (size_t)n), d->text_n += (int)n; }
static void put_letter(dict *d, unsigned c) {
    char s[4];
    int n = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
    static const unsigned lead[5] = {0, 0, 0xC0, 0xE0, 0xF0};
    if (c > 0x10FFFF) return;
    for (int i = n - 1; i > 0; i--, c >>= 6) s[i] = (char)(0x80 | (c & 63));
    s[0] = (char)(lead[n] | c), put(d, s, n);
}
/* HTML, XDXF or Pango as plain text: the tags that end a line become line ends, the others go. In HTML a line end in the source is only a space. */
static void marked_up(dict *d, const char *s, long n, int html) {
    static const char *const breaks[] = {"br", "p", "/p", "div", "/div", "li", "/li", "tr", "/tr", "/h1", "/h2", "/h3", "/h4", "blockquote", "/blockquote"};
    static const struct { const char *name; unsigned c; } names[] = {{"amp", '&'}, {"lt", '<'}, {"gt", '>'}, {"quot", '"'}, {"apos", '\''}, {"nbsp", ' '}};
    for (long i = 0; i < n; i++) {
        const char *c = s + i, *end;
        if (*c == '<' && (end = memchr(c, '>', (size_t)(n - i)))) {
            char tag[16] = "";
            for (int k = 0; k < 15 && c + 1 + k < end && (isalnum((unsigned char)c[1 + k]) || (!k && c[1] == '/')); k++) tag[k] = (char)tolower((unsigned char)c[1 + k]);
            for (size_t b = 0; b < sizeof breaks / sizeof *breaks; b++) if (!strcmp(tag, breaks[b])) { put(d, "\v", 1); break; }
            i = end - s;
        } else if (*c == '&' && (end = memchr(c, ';', (size_t)(n - i < 10 ? n - i : 10)))) {
            unsigned v = c[1] == '#' ? (unsigned)strtoul(c + 2 + (c[2] == 'x'), 0, c[2] == 'x' ? 16 : 10) : 0;
            for (size_t k = 0; !v && k < sizeof names / sizeof *names; k++) if ((long)strlen(names[k].name) == end - c - 1 && !strncmp(c + 1, names[k].name, (size_t)(end - c - 1))) v = names[k].c;
            if (v) put_letter(d, v), i = end - s; else put(d, "&", 1);
        } else put(d, html && *c == '\n' ? " " : c, 1);
    }
}
/* One space at a time, none at the ends of lines, one empty line at most. Many texts were cut into
 * lines of about 70 letters: where the next word had no more room, the line goes on. \v: a line end that a tag asked for. */
static void tidy(char *s) {
    enum { CUT = 58 };
    char *w = s, *line = s;
    int ends = 0, asked = 0, space = 0;
    for (const char *r = s; *r; r++) {
        if (*r == '\n' || *r == '\v') { ends++, asked |= *r == '\v', space = 0; continue; }
        if (*r == ' ' || *r == '\t' || *r == '\r') { space = 1; continue; }
        if (w > s && ends == 1 && !asked && !isdigit((unsigned char)*r) && w - line + (long)strcspn(r, " \n") >= CUT) *w++ = ' ', line = w;
        else if (w > s && ends) for (int k = 0; k < (ends > 2 ? 2 : ends); k++) *w++ = '\n', line = w;
        else if (w > s && space) *w++ = ' ';
        ends = asked = space = 0, *w++ = *r;
    }
    *w = 0;
}
/* A small letter as type is text that ends in a zero byte, a capital is data behind its 4-byte size, and the last field of a fixed sequence has neither: it goes to the end. */
static const char *read_entry(dict *d, const dict_book *b, long size, const char *head) {
    int from = d->text_n;
    const unsigned char *p = d->raw, *end = p + size;
    for (const char *next = b->types; p < end;) {
        int type = *b->types ? (unsigned char)*next++ : *p++, last = *b->types && !*next;
        if (!type) break;
        long n = end - p;
        if (islower(type) && !last) n = (long)strnlen((const char *)p, (size_t)n);
        else if (isupper(type) && !last) {
            n = end - p < 4 ? 0 : (long)number(p, 4), p += end - p < 4 ? end - p : 4;
            if (n > end - p) n = end - p;
        }
        if (strchr("hgxk", type)) marked_up(d, (const char *)p, n, type == 'h');
        else if (type == 't') put(d, "/", 1), put(d, (const char *)p, n), put(d, "/", 1);
        else if (islower(type) && type != 'r') put(d, (const char *)p, n); /* pictures and sounds are left out */
        put(d, "\n", 1), p += n + (islower(type) && !last);
    }
    char *t = d->text + from;
    d->text[d->text_n] = 0, tidy(t);
    size_t n = strlen(head), skip = 0; /* the card says the word above: lines at the start that only repeat it go (WordNet has two) */
    while (!strncasecmp(t + skip, head, n) && (t[skip + n] == '\n' || !t[skip + n])) for (skip += n; t[skip] == '\n';) skip++;
    if (!t[skip]) skip = 0;
    return d->text_n = from + (int)strlen(t) + 1, t + skip;
}

/* ---- words ---- */
static int sign_at(const char *s) { /* the length of a sign that is no letter, or 0 */
    static const char *const signs[] = {"\u2018", "\u2019", "\u201C", "\u201D", "\u2013", "\u2014", "\u2026", "\u00AB", "\u00BB", "\u00BF", "\u00A1", "\u2022"};
    if ((unsigned char)*s < 0x80) return ispunct((unsigned char)*s) != 0;
    for (size_t i = 0; i < sizeof signs / sizeof *signs; i++) if (!strncmp(s, signs[i], strlen(signs[i]))) return (int)strlen(signs[i]);
    return 0;
}
void dict_plain(const char *t, char *out, int room) {
    int k = 0, whole = 0;
    for (int m; *t && (m = sign_at(t));) t += m;
    for (int m, w; *t; t += w) {
        m = sign_at(t), w = m ? m : (unsigned char)*t < 0x80 ? 1 : (unsigned char)*t < 0xE0 ? 2 : (unsigned char)*t < 0xF0 ? 3 : 4;
        if ((int)strnlen(t, 4) < w || k + w >= room) break;
        if (!strncmp(t, "\u2019", 3)) out[k++] = '\''; else memcpy(out + k, t, (size_t)w), k += w;
        if (!m) whole = k; /* signs count only when a letter follows */
    }
    out[whole] = 0;
}
static int forms(const char *word, char f[FORMS][WORD_LETTERS]) { /* itself, then without 's, the plural, -ed, -ing, -ly */
    static const struct { const char *end, *add; int keeps; } rule[] = {{"'s", "", 1}, {"ies", "y", 1}, {"es", "", 1}, {"s", "", 1}, {"ied", "y", 1}, {"ed", "", 0}, {"ed", "e", 1}, {"ing", "", 0}, {"ing", "e", 1}, {"ly", "", 1}};
    int n = 0, len = (int)strlen(word);
    snprintf(f[n++], WORD_LETTERS, "%s", word);
    for (size_t i = 0; i < sizeof rule / sizeof *rule; i++) {
        int cut = len - (int)strlen(rule[i].end);
        if (cut < 2 || strcasecmp(word + cut, rule[i].end) || (!strcmp(rule[i].end, "s") && tolower((unsigned char)word[cut - 1]) == 's')) continue;
        snprintf(f[n++], WORD_LETTERS, "%.*s%s", cut, word, rule[i].add);
        if (!rule[i].keeps && cut >= 3 && word[cut - 1] == word[cut - 2]) snprintf(f[n++], WORD_LETTERS, "%.*s", cut - 1, word); /* stopped, running */
    }
    return n;
}
typedef struct { int form; long long at; long size; char head[WORD_LETTERS * 2]; } found;
static found index_find(const dict_book *b, char f[FORMS][WORD_LETTERS], int n) { /* the first of the forms; written exactly so rather than with other capitals */
    found best = {2 * n, 0, 0, ""}; /* form: twice its number, and 1 more when only the capitals differ */
    int width = b->wide ? 8 : 4, first[FORMS];
    for (int i = 0; i < n; i++) first[i] = tolower((unsigned char)f[i][0]);
    for (const char *p = b->index, *end = p + b->index_n; p < end && best.form;) {
        const char *z = memchr(p, 0, (size_t)(end - p));
        if (!z || end - z - 1 < width + 4) break;
        int c = tolower((unsigned char)*p);
        for (int i = 0; 2 * i < best.form; i++) {
            if (c != first[i] || strcasecmp(p, f[i])) continue;
            int form = 2 * i + (strcmp(p, f[i]) != 0);
            if (form >= best.form) break;
            best = (found){form, number((const unsigned char *)z + 1, width), (long)number((const unsigned char *)z + 1 + width, 4), ""}, snprintf(best.head, sizeof best.head, "%s", p);
            break;
        }
        p = z + 1 + width + 4;
    }
    return best;
}
int dict_find(dict *d, const char *word, dict_entry out[DICT_MOST]) {
    char plain[WORD_LETTERS], f[FORMS][WORD_LETTERS];
    found in[DICT_MOST];
    int best = 2 * FORMS, n = 0;
    dict_plain(word, plain, sizeof plain), d->text_n = 0;
    if (!plain[0]) return 0;
    int many = forms(plain, f);
    for (int i = 0; i < d->books; i++) { in[i] = index_find(&d->book[i], f, many); if (in[i].form / 2 < best / 2) best = in[i].form; }
    for (int i = 0; i < d->books; i++) {
        long size = in[i].size < DICT_TEXT - 1 ? in[i].size : DICT_TEXT - 1;
        if (in[i].form / 2 != best / 2 || in[i].form >= 2 * many || !fetch(d, &d->book[i], in[i].at, size)) continue;
        memcpy(out[n].head, in[i].head, sizeof out[n].head), out[n].from = d->book[i].name, out[n].text = read_entry(d, &d->book[i], size, out[n].head), n++;
    }
    return n;
}
