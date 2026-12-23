/* campus.h: the settings of the login service for a Wi-Fi with a web login page (login/login.py), exactly as today's file: the same keys, the same state line (see login/login.py for its words).
 * The service reads the settings file and writes one state line; this part keeps the file and starts the service. The password lies in the file in plain text (his decision).
 * A change of the settings, "now" and a start while it runs all end in a datagram to STATE.wake, so that the service looks at once and need not look every few seconds. */
#ifndef WIFI_CAMPUS_H
#define WIFI_CAMPUS_H
#include <stddef.h>
#include <time.h>

typedef struct { char settings[200], state[200], program[200], log[200]; } campus_paths;
typedef struct { int on, bad; char ssid[130], user[128], pass[128], host[128], pin[72]; } campus_conf; /* bad: the file was broken and is kept as .bad when we write */
extern const char CAMPUS_NO_HOST[];                 /* what the server name says until he sets it */

void campus_load(campus_conf *, const campus_paths *);
int  campus_save(campus_conf *, const campus_paths *);                                         /* 1 good */
int  campus_parse(campus_conf *, const char *json);                                            /* 0: not what we wrote */
size_t campus_format(const campus_conf *, char *out, size_t room);
int  campus_state(const campus_paths *, char line[96]);                                        /* the service's line; 1 if it differs from `line` */
const char *campus_badcert(const char *state);                                                 /* the 64 digits of the certificate, or 0 */
const char *campus_words(const campus_conf *, const campus_paths *, const char *state, time_t asked, char *out, size_t room); /* asked: when we asked it to run */
void campus_start(const campus_paths *);                                                       /* unless it runs; never waits for it */
int  campus_running(const campus_paths *);
const char *campus_why_not(const campus_conf *);                                                /* what is missing before it can be switched on, or 0 */
int  campus_ask_now(const campus_paths *);
#endif
