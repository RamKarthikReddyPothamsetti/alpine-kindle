/* film.h: a rectangle of a page in which a film plays. The app says where (FILM); the pictures come over the
 * line straight to Ink and never touch the app. host/film/DESIGN.md has the messages, glass/glass_film.c the refreshes.
 * Ink keeps some seconds of pictures, because Wi-Fi stops now and then, and shows each when the clock of the sound says so. */
#ifndef INK_FILM_H
#define INK_FILM_H
#include "../app/wire.h"
struct ink;
enum { FILM_STORE = 8 << 20, FILM_SLOTS = 448, FILM_BITS = WIRE_W * WIRE_H / 8 };
typedef struct {
    int app, id, fields, turned; box at;            /* whose film; the place in its page as he holds it, empty: none; what the app calls it */
    int covered, placed;                    /* what the computer was told: he does not see it; the place (0: not yet) */
    int stream, wide, high, size, slots;    /* the stream (-1: none), its size on the glass, the bytes of a field, how many fit into the store */
    int expected, fresh, shown, left, primes; double said; /* the next picture's number; bytes since the last GOT; the numbers in it; pictures that go out at once, without the clock */
    struct { int skip, field, at, plain, n; uint32_t ms; } in; /* the picture that is arriving, maybe in several parts */
    struct { uint32_t ms; uint8_t field; } slot[FILM_SLOTS]; int first, many; uint8_t *store;
    double hopes;                           /* until then the page around it is shown without its place, because its first pictures are on their way. 0: no more */
    int stops; double stopped;              /* how often he stopped it, as the computer has to have heard it; when the last time */
    int runs, speed, behind_n; double place, since, behind, behind_since; /* the clock. behind: the smallest delay of the words that said it is earlier */
    int total, total_left; double late;     /* for tests: shown and left out in all; the latest one of those shown, ms */
    int whole, again, later; double next;   /* bits: which fields are on the glass; which have to go there once more, not before then; which need it only if no new picture of them comes */
    uint8_t last[FILM_BITS], on[FILM_BITS], out[FILM_BITS]; /* as they came; as they are shown; with what lies over them */
} film;
void   film_open(struct ink *);
void   film_place(struct ink *, int app, const wire *);   /* FILM */
void   film_gone(struct ink *, int app);                  /* this app has ended */
void   film_hears(struct ink *, int type, const uint8_t *, int n, int more); /* the channel of the line */
void   film_line(struct ink *);                           /* the line is new, or it has gone */
void   film_turn(struct ink *, double now);
double film_next(const struct ink *, double now);
void   film_draw(const struct ink *, int app, paper *);   /* as it stands now, into the page of this app */
box    film_live(const struct ink *);                     /* here the film draws by itself: nobody else shows anything there. As he holds it; empty: nowhere */
box    film_begins(const struct ink *);                   /* here it is about to: it needs the place in peace, so nothing small may move there now */
void   film_again(struct ink *);                          /* something that lies over it has changed */
void   film_later(struct ink *);                          /* the arrow has: while it runs its next pictures bring that */
#endif
