/* wpa.h: the one conversation with wpa_supplicant, over its control socket (as core/world.c does). No program is started, no shell sees a name or a password.
 * dhcp_*.c: the address of the new network; the Kindle signals its client, the tests write down what was asked. */
#ifndef WIFI_WPA_H
#define WIFI_WPA_H
#include <stddef.h>
#include "rules.h"

typedef struct { int fd; char mine[108]; } wpa;
int  wpa_open(wpa *, const char *server, const char *own_dir); /* 0 good. Our own address is a file in own_dir, taken away again by wpa_close */
void wpa_close(wpa *);
int  wpa_ask(wpa *, const char *command, char *reply, size_t room, int ms); /* the length of the reply, -1 without one in time. The command is wiped after use */
int  wpa_ok(wpa *, const char *command);                                   /* the reply is "OK" */
int  wpa_set(wpa *, int id, const char *key, const char *value, int quoted); /* SET_NETWORK, with a value exactly as given */

void dhcp_again(int other_network); /* ask for an address again; for another network first give the old one up */
#endif
