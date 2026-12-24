/* wifi.h: the Wi-Fi app. One page of networks; a page to type a password (or a name, or a login); the page of the campus login.
 *   wifi.c   what he does and what happens      draw.c  what he sees, and where it is
 *   rules.c  names, lists, hash                 wpa.c   the control socket     join.c  joining and forgetting     campus.c  the login service's settings
 * Where files live comes from the environment, so that the tests can use made-up ones (INK_WIFI_*, INK_CAMPUS_*); the defaults are the Kindle's. */
#ifndef WIFI_H
#define WIFI_H
#include "app.h"
#include "campus.h"
#include "join.h"
#include "shape.h"
#include "text.h"

enum { WINDOW_Y = 440, HEAD_H = 80, EDGE = 56, FIELD_H = 120, FIELD_STEP = 190 };
enum page { P_LIST, P_FORM, P_CAMPUS };
enum form_kind { F_PASSWORD, F_HIDDEN, F_CAMPUS_USER, F_CAMPUS_PASSWORD, F_CAMPUS_HOST };
enum { ROW_NET, ROW_HEAD_KNOWN, ROW_HEAD_OTHER };
typedef struct { int kind, net; } wifi_row;

typedef struct {
    ink_app *a;
    char socket[200], dir[200], off_flag[200], probe[64];
    campus_paths cp; campus_conf cc; char cstate[96]; time_t casked;
    wpa w; int up;                                     /* up: the control socket is open */
    enum page page;
    int here, turned;                                  /* here: he has not left since the last `show`; turned: how the page was then */

    seen net[SEEN_MOST]; int n_net;                    /* what the air shows, strongest first */
    known saved[KNOWN_MOST]; int n_saved;              /* what is saved (not necessarily here) */
    link_status st; int off;
    wifi_row row[SEEN_MOST + 2]; int n_row; unsigned long sig; /* what the list shows; sig: so that a list that did not change is not painted again */
    char block[420]; double patience; /* what the top block says now; ms a join may take, 0: the usual */
    double scan_at, read_at, status_at, probe_at;
    int online, probe_fd;                              /* -1 not known yet, 0 no, 1 yes */
    char msg[160]; double msg_until;
    ssid forget; int over, over_row, over_h;                        /* "Forget?" beside a row of the list */

    join j; char joining[100];

    text edit[2]; char typed[2][130]; int form, nf, slot[2], focus, show, from_page; /* slot 0 is plain, slot 1 is secret */
    char label[2][40], form_msg[120]; join_target target; char target_name[100];
} wifi;

void wifi_start(wifi *, ink_app *);
extern const ink_calls wifi_calls;

/* draw.c */
enum { H_NONE, H_BACK, H_TOOL1, H_TOOL2, H_SWITCH, H_ROW, H_YES, H_NO, H_FIELD, H_SHOW, H_BUTTON, H_BUTTON2, H_CAMPUS_ROW };
void wifi_draw(ink_app *, paper *, box part);
void wifi_strip(ink_app *, paper *, int from, int to);
int  wifi_hit(wifi *, int x, int y, int row, box *dark, int *which);
int  wifi_row_y(const wifi *, int i);                  /* in rows of the paper */
int  wifi_rows(const wifi *);
box  wifi_window(const wifi *);
box  wifi_field(const wifi *, int i);
box  wifi_over(const wifi *);                          /* what "Forget?" covers, in rows of the paper */
void wifi_lines(const wifi *, char first[200], char second[200]);
#endif
