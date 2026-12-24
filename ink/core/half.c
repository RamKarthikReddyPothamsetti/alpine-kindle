/* half.c: an app and its half on the computer. The app says on which channel of the line it speaks and what (TALK); what comes on that channel goes to the app as it came
 * (TALKED). Nobody here knows what they say to each other: Sonnet, Video and all that come later go the same way. A message below HALF_OWN is not theirs but Ink's own. */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "ink.h"

void half_open(ink *k) { for (int i = 0; i < LINE_CHANNELS; i++) k->half[i].fd = -1; }
static void drop(ink *k, int channel) { if (k->half[channel].fd >= 0) close(k->half[channel].fd); k->half[channel].fd = -1, k->half[channel].lost = 0; }
void half_close(ink *k) { for (int i = 0; i < LINE_CHANNELS; i++) drop(k, i); }

void half_tell(ink *k, int channel, wire m, int fd) {
    for (int i = 0; i < APPS; i++) if (k->apps[i].state == OPEN && k->apps[i].half == channel) apps_give(k, i, m, fd);
}
void half_talk(ink *k, int i, const wire *m) {
    const int near = m->value == LINE_PAGE && near_takes(k, m->value), here = near || (k->share.up && k->share.line.here);
    if (m->value < LINE_ASK || m->value > LINE_FILM || m->kind < 0 || m->kind > 127) return; /* the other channels are Ink's */
    k->apps[i].half = m->value;
    if (!m->kind || !here) apps_say(k, i, (wire){.what = WIRE_TALKED, .kind = here});
    else if (m->kind >= HALF_OWN && near) near_says(k, m->kind, m->text);
    else if (m->kind >= HALF_OWN && !line_say(&k->share.line, m->value, m->kind, m->text, (int)strlen(m->text))) k->apps[i].unsaid = 1;
}
/* The computer is there, but a message was lost: the connection has just broken, or is full. "It is there" at once would only make the app say it again, and again. It hears
 * that when the way is free: here, or with the new connection. */
void half_turn(ink *k) {
    const line *l = &k->share.line;
    for (int i = 0; i < APPS; i++) {
        app *a = &k->apps[i];
        if (!a->unsaid || !l->here || l->c.fd < 0 || l->ring[a->half].a < l->ring[a->half].b) continue;
        a->unsaid = 0, apps_say(k, i, (wire){.what = WIRE_TALKED, .kind = 1});
    }
}
/* What fits goes as it is. What is longer comes in pieces and goes on as a file without a name, with a 0 behind it. */
void half_hears(ink *k, int channel, int type, const void *d, int n, int more) {
    wire m = {.what = WIRE_TALKED, .kind = type, .value = n};
    int *fd = &k->half[channel].fd, *lost = &k->half[channel].lost;
    if (*fd < 0 && !*lost && !more && n < WIRE_TEXT) {
        if (n) memcpy(m.text, d, (size_t)n);
        half_tell(k, channel, m, -1);
        return;
    }
    if (*fd < 0 && !*lost) {
        char name[64];
        snprintf(name, sizeof name, SHM "/ink-half-%d", (int)getpid()), unlink(name);
        if ((*fd = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600)) >= 0) unlink(name);
    }
    if (*fd < 0 || write(*fd, d, (size_t)n) != n) drop(k, channel), *lost = 1; /* the rest of it is of no use either */
    if (more) return;
    if (!*lost && (m.value = (int)lseek(*fd, 0, SEEK_CUR)) > 0 && write(*fd, "", 1) == 1) half_tell(k, channel, m, *fd);
    drop(k, channel);
}
void half_line(ink *k, int what) { /* half a message never gets its end on a new connection */
    if (what == LINE_JOIN) half_close(k);
    if (what != LINE_AWAY && what != LINE_HERE && (what != LINE_JOIN || !k->share.line.here)) return; /* a JOIN out of nothing is followed by HERE */
    near_line(k);
    for (int i = 0; i < APPS; i++) k->apps[i].unsaid = 0;
    for (int c = LINE_ASK; c <= LINE_FILM; c++) if (!near_holds(k, c)) half_tell(k, c, (wire){.what = WIRE_TALKED, .kind = what != LINE_AWAY || near_can(k, c)}, -1); /* the app then says at once what it wants */
}
