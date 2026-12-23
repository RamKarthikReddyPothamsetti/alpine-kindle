/* rules.h: what Wi-Fi knows without a screen or a socket: names as bytes, the lists wpa_supplicant prints, the hash a login needs, words for a signal.
 * Nothing here prints a name or a password. */
#ifndef WIFI_RULES_H
#define WIFI_RULES_H
#include <stddef.h>

enum { SEEN_MOST = 48, KNOWN_MOST = 48 };
typedef struct { unsigned char b[32]; int n; } ssid;                 /* the bytes of a network's name, as the air carries them */
typedef struct { ssid name; int level, secure, eap; } seen;          /* level: dBm. eap: it wants a user name and a password, not only a password */
typedef struct { int id; ssid name; int off, temp, current; } known;  /* off: switched off by him; temp: wpa_supplicant waits after a failure */
typedef struct { char state[24], ip[40]; ssid name; int id; } link_status; /* id -1: none */

int  ssid_parse(const char *escaped, ssid *out);       /* the form wpa_supplicant prints. Length of the name; 0 empty or all zero (hidden); -1 broken */
int  ssid_same(const ssid *, const ssid *);
void ssid_hex(const ssid *, char out[65]);
void ssid_escape(const ssid *, char out[140]);        /* the form wpa_supplicant prints (\xNN ...) */
void ssid_show(const ssid *, char out[100]);          /* for the screen: broken letters and control characters become "?" */
int  seen_parse(const char *scan_results, seen *out, int most);      /* each network once, with its strongest signal, strongest first */
int  known_parse(const char *list_networks, known *out, int most);   /* -1 if it is not a list at all */
int  status_parse(const char *status, link_status *);                /* 0 if it has no state */
int  value_of(const char *text, const char *key, char *out, size_t room); /* "key=value" at the start of a line */

enum { HOPELESS = -82 };                                /* dBm; below it, a network that does not answer is too far away */
const char *strength_words(int level);                 /* "Strong", "Fair", "Weak" */

enum { PASSWORD_OK, PASSWORD_SHORT, PASSWORD_LONG, PASSWORD_BAD };
int  password_check(const char *pw);                   /* 8 to 63 bytes, or 64 hex digits; no control characters */
int  nt_hash(const char *pw, char hex[33]);            /* the hash a login with MSCHAPV2 wants; 0 if the password is no UTF-8 */
void wipe(void *, size_t);
#endif
