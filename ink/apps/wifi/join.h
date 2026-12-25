/* join.h: joining a network, step by step, and forgetting one. A join never blocks for more than a reply of wpa_supplicant: the app calls join_step() every half second.
 * What it changes in wpa_supplicant it takes back when it fails or is cancelled, so he is where he was; nothing is saved unless the network works and has an address.
 * The secrets are used once, in join_begin(), and are not kept. */
#ifndef WIFI_JOIN_H
#define WIFI_JOIN_H
#include "wpa.h"

enum { JOIN_IDLE, JOIN_WORKING, JOIN_DONE, JOIN_FAILED };
enum { WHY_NONE, WHY_WRONG_PASSWORD, WHY_NO_ANSWER, WHY_TOO_WEAK, WHY_NO_ADDRESS, WHY_NOT_RUNNING, WHY_CHANGED, WHY_NOT_SAVED, WHY_FAILED };
typedef struct {
    ssid name; int secure, eap, hidden, level;
    const char *password;   /* text; for eap: the one for the login */
    const char *user;       /* eap only */
    double patience;        /* ms a join may take before "did not answer"; 0: 30 seconds */
} join_target;
typedef struct {
    wpa *w; int phase, why, id, added, previous, saw_link, moved_on, level, missed; /* missed: the last question had no answer */
    double began, linked, last_list;
    known before[KNOWN_MOST]; int n_before;
    int secure; double patience;
} join;

int  join_begin(join *, wpa *, const join_target *, double now); /* JOIN_WORKING or JOIN_FAILED; the reason is in ->why */
int  join_step(join *, double now);
void join_cancel(join *, int wifi_off);                            /* back to the network he was on (not when Wi-Fi is off meanwhile) */
int  join_forget(wpa *, int id);                                   /* 1 forgotten and saved; 0 nothing changed */
const char *join_words(int why, const char *name, char room[200]);  /* what he reads; name may be 0 */
#endif
