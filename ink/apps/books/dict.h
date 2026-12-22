/* dict.h: looks a word up in StarDict dictionaries, the format of KOReader and GoldenDict: three files with one name. .ifo: its name and how entries are stored; .idx: every
 * word and where its entry lies; .dict, or .dict.dz, which is gzip in chunks (dictzip), so one entry can be read without the rest. */
#ifndef BOOKS_DICT_H
#define BOOKS_DICT_H
enum { DICT_MOST = 8, WORD_LETTERS = 64, DICT_TEXT = 1 << 16, DICT_HEAD = (1 << 16) + 64 };
typedef struct { char name[120], file[600], types[16]; int wide, packed; const char *index; long index_n; } dict_book; /* types: the fields of every entry, or "" when each names its own. wide: 8 bytes for a place, not 4 */
typedef struct { const char *from, *text; char head[WORD_LETTERS * 2]; } dict_entry; /* from: the name of the dictionary */
typedef struct {
    dict_book book[DICT_MOST]; int books, looked;
    unsigned char head[DICT_HEAD], packed[1 << 17], chunk[1 << 16], raw[DICT_TEXT]; /* room to work */
    char text[DICT_TEXT]; int text_n;               /* of the entries found last */
} dict;
int  dict_any(dict *, const char *folders);         /* how many there are; folders: "a:b:c", each two levels deep. Looks only once */
int  dict_find(dict *, const char *word, dict_entry out[DICT_MOST]); /* the first form of the word that a dictionary knows ("pages": "page"). They hold until the next call */
void dict_plain(const char *text, char *out, int room); /* the word as a dictionary writes it, without what stands around it */
void dict_close(dict *);
#endif
