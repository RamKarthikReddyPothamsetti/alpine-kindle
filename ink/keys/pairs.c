/* pairs.c: which word often follows which. pairs.bin is made by apps/words/pairs.py from a public list of word pairs and lies there as described; it is
 * read once, as it is. Only pairs that come more often than by chance are in it: a word that is not in it is worth what it is worth alone. */
#include "words.h"
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static const float COUNTS = .8f;                 /* how much of what the pair list says is believed, up to PAIR_MOST. Both set with tests/sentence_eval.c */

void pairs_close(word_pairs *p) { free(p->file), free(p->word), memset(p, 0, sizeof *p); }
/* The whole file, or 0. */
static uint8_t *read_all(const char *file, size_t *size) {
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    struct stat st;
    if (fd < 0) return 0;
    uint8_t *b = !fstat(fd, &st) && st.st_size > 16 && st.st_size < 1 << 23 ? malloc((size_t)st.st_size) : 0;
    ssize_t r;
    for (*size = 0; b && *size < (size_t)st.st_size && (r = read(fd, b + *size, (size_t)st.st_size - *size)) > 0;) *size += (size_t)r;
    close(fd);
    return b;
}
int pairs_open(word_store *s, const char *file) {
    word_pairs *p = &s->pairs;
    size_t size = 0;
    pairs_close(p);
    if (!s->pool || !(p->file = read_all(file, &size))) return 0;
    uint32_t head[2] = {0, 0};
    if (size > 16) memcpy(head, p->file + 8, sizeof head);
    uint32_t words = head[0], pairs = head[1];
    if (size <= 16 || memcmp(p->file, "PAIRS 1\n", 8) || words < 2 || words > 65535 || pairs > size || size < 16 + 4 * (words + 1) + 3 * (size_t)pairs) { pairs_close(p); return 0; }
    p->first = (const uint32_t *)(void *)(p->file + 16), p->next = (const uint16_t *)(p->first + words + 1), p->more = (const uint8_t *)(p->next + pairs);
    const uint8_t *q = p->more + pairs, *end = p->file + size;
    int good = p->first[0] == 0 && p->first[words] == pairs && (p->word = calloc(words, sizeof *p->word));
    for (uint32_t i = 0; good && i < words; i++) good = p->first[i] <= p->first[i + 1];
    for (uint32_t i = 0; good && i < pairs; i++) good = p->next[i] < words;
    for (uint32_t i = 1; good && i < words; i++) if ((good = q < end && q + *q < end)) p->word[i] = words_place(s, q + 1, *q), q += *q + 1;
    if (!good) { pairs_close(p); return 0; }
    p->words = words;
    return 1;
}
int pairs_number(const word_store *s, const char *t) {
    uint8_t w[WORD_LONG];
    uint32_t at = words_place(s, w, words_codes(t, w));
    for (uint32_t i = 1; at && i < s->pairs.words; i++) if (s->pairs.word[i] == at) return (int)i;
    return 0;
}
int pairs_before(const word_store *s, const char *before) {
    int n = before && *before ? pairs_number(s, before) : 0;
    return !s->pairs.words || !before || (*before && !n) ? -1 : n;
}
static int worth(int more) { int n = (int)((float)more * COUNTS); return n < PAIR_MOST ? n : PAIR_MOST; }
word_next pairs_next(const word_store *s, int before, uint32_t i) {
    const word_pairs *p = &s->pairs;
    if (before < 0 || (i += p->first[before]) >= p->first[before + 1]) return (word_next){0, -1};
    return (word_next){p->word[p->next[i]], worth(p->more[i])};
}
int pairs_more(const word_store *s, int before, int number) {
    const word_pairs *p = &s->pairs;
    if (before < 0 || number <= 0) return 0;
    uint32_t lo = p->first[before], end = p->first[before + 1], hi = end;
    while (lo < hi) { uint32_t mid = (lo + hi) / 2; if (p->next[mid] < number) lo = mid + 1; else hi = mid; }
    return lo < end && p->next[lo] == number ? worth(p->more[lo]) : 0;
}
int pairs_his(const word_store *s, const word_two *o, int before) {
    const word_mine *m = words_own(s, o->b);
    int his = o->n < 2 ? 0 : o->n < 3 ? PAIR_MOST / 2 : PAIR_MOST, more = m ? pairs_more(s, before, m->pair) : 0;
    return his > more ? his : more;
}
int pairs_all(const word_store *s, int number, const char *before, const char *t) {
    for (const word_two *o = 0; (o = words_two(s, TWO_PAIR, before, o));) if (!strcmp(o->b, t)) return pairs_his(s, o, number);
    return number < 0 ? 0 : pairs_more(s, number, pairs_number(s, t));
}
