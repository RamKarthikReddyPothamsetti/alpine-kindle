/* join.c: see join.h. */
#include "join.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { LINK_MS = 30000, LIST_MS = 1500, REPLY_MS = 2000 };

static int status_of(wpa *w, link_status *s) { char r[2048]; return wpa_ask(w, "STATUS", r, sizeof r, REPLY_MS) > 0 && status_parse(r, s); }
static int list_of(wpa *w, known *k) { char r[8192]; return wpa_ask(w, "LIST_NETWORKS", r, sizeof r, REPLY_MS) > 0 ? known_parse(r, k, KNOWN_MOST) : -1; }
static int fail(join *j, int why) { j->phase = JOIN_FAILED, j->why = why; return JOIN_FAILED; }

/* Back to where he was. Never re-disables: only the daemon's own choice (after a failure) is left alone. */
void join_cancel(join *j, int off) {
    if (j->phase == JOIN_DONE || j->phase == JOIN_IDLE) return;
    wpa *w = j->w;
    if (j->added >= 0) {
        char c[40];
        snprintf(c, sizeof c, "REMOVE_NETWORK %d", j->added);
        if (!wpa_ok(w, c)) wpa_ok(w, "RECONFIGURE"); /* what was never saved is gone with a reload of the file */
    }
    if (j->phase == JOIN_WORKING || j->phase == JOIN_FAILED) {
        if (j->previous >= 0 && !off) { char c[40]; snprintf(c, sizeof c, "SELECT_NETWORK %d", j->previous), wpa_ok(w, c); }
        wpa_ok(w, "ENABLE_NETWORK all");
        if (j->moved_on && !off) dhcp_again(1);
        if (off) wpa_ok(w, "DISCONNECT");
    }
    j->added = -1, j->phase = JOIN_IDLE;
}

static int add(join *j, const join_target *t) {
    char r[32], hex[65];
    if (wpa_ask(j->w, "ADD_NETWORK", r, sizeof r, REPLY_MS) <= 0 || strspn(r, "0123456789") < 1) return 0;
    j->added = j->id = atoi(r);
    for (int i = 0; i < j->n_before; i++) if (j->before[i].id == j->id) return 0;
    ssid_hex(&t->name, hex);
    int ok = wpa_set(j->w, j->id, "ssid", hex, 0);
    if (ok && t->hidden) ok = wpa_set(j->w, j->id, "scan_ssid", "1", 0);
    if (ok && t->eap) {
        char nt[40] = "hash:";
        ok = t->user && t->password && nt_hash(t->password, nt + 5) && wpa_set(j->w, j->id, "key_mgmt", "WPA-EAP", 0) && wpa_set(j->w, j->id, "eap", "PEAP", 0) &&
             wpa_set(j->w, j->id, "phase2", "auth=MSCHAPV2", 1) && wpa_set(j->w, j->id, "identity", t->user, 1) && wpa_set(j->w, j->id, "password", nt, 0);
        wipe(nt, sizeof nt);
    } else if (ok && t->secure) ok = t->password && wpa_set(j->w, j->id, "psk", t->password, strlen(t->password) != 64);
    else if (ok) ok = wpa_set(j->w, j->id, "key_mgmt", "NONE", 0);
    return ok;
}

int join_begin(join *j, wpa *w, const join_target *t, double now) {
    link_status st;
    memset(j, 0, sizeof *j);
    j->w = w, j->added = j->previous = j->id = -1, j->began = now, j->level = t->level, j->secure = t->secure, j->patience = t->patience > 0 ? t->patience : LINK_MS, j->phase = JOIN_WORKING;
    if (!status_of(w, &st) || !*st.state) return fail(j, WHY_NOT_RUNNING);
    if ((j->n_before = list_of(w, j->before)) < 0) return fail(j, WHY_CHANGED);
    for (int i = 0; i < j->n_before; i++) {
        known *k = &j->before[i];
        if (!strcmp(st.state, "COMPLETED") && st.id == k->id && ssid_same(&st.name, &k->name)) j->previous = k->id;
        if (ssid_same(&k->name, &t->name)) j->id = k->id;
    }
    if (j->id < 0 && !add(j, t)) { join_cancel(j, 0); return fail(j, WHY_FAILED); }
    char c[40];
    snprintf(c, sizeof c, "SELECT_NETWORK %d", j->id);
    if (!wpa_ok(w, c)) { join_cancel(j, 0); return fail(j, WHY_FAILED); }
    j->moved_on = j->previous != j->id; /* also when there was no address yet: the other network's can still come after this */
    return JOIN_WORKING;
}

int join_step(join *j, double now) {
    if (j->phase != JOIN_WORKING) return j->phase;
    link_status st;
    wpa *w = j->w;
    if (!status_of(w, &st)) return j->missed++ ? fail(j, WHY_NOT_RUNNING) : JOIN_WORKING; /* one that is only busy answers the next time */
    j->missed = 0;
    int ours = st.id == j->id;
    if (!strcmp(st.state, "ASSOCIATING") || !strcmp(st.state, "ASSOCIATED") || !strcmp(st.state, "4WAY_HANDSHAKE") || !strcmp(st.state, "GROUP_HANDSHAKE")) j->saw_link = 1;
    if (!strcmp(st.state, "COMPLETED") && ours) {
        if (!j->linked) {
            j->linked = now;
            if (j->moved_on || !st.ip[0]) dhcp_again(j->moved_on);
            if (j->moved_on) return JOIN_WORKING; /* what stands there is still the address from the other network */
        }
        if (!st.ip[0]) return now - j->linked > j->patience / 2 ? (join_cancel(j, 0), fail(j, WHY_NO_ADDRESS)) : JOIN_WORKING;
        wpa_ok(w, "ENABLE_NETWORK all");
        if (j->added >= 0) { /* only now, and only if nothing else changed meanwhile */
            known now_list[KNOWN_MOST];
            int n = list_of(w, now_list), have = 0;
            for (int i = 0; n >= 0 && i < n; i++) for (int b = 0; b < j->n_before; b++) have += now_list[i].id == j->before[b].id;
            int added_here = 0;
            for (int i = 0; i < n; i++) added_here += now_list[i].id == j->added;
            if (n != j->n_before + 1 || have != j->n_before || !added_here) { join_cancel(j, 0); return fail(j, WHY_CHANGED); }
            if (!wpa_ok(w, "SAVE_CONFIG")) { join_cancel(j, 0); return fail(j, WHY_NOT_SAVED); }
        }
        j->added = -1, j->phase = JOIN_DONE;
        return JOIN_DONE;
    }
    if (now - j->last_list >= LIST_MS) {
        known k[KNOWN_MOST];
        int n = list_of(w, k);
        j->last_list = now;
        for (int i = 0; i < n; i++) if (k[i].id == j->id && (k[i].temp || k[i].off) && j->saw_link) { join_cancel(j, 0); return fail(j, j->secure ? WHY_WRONG_PASSWORD : WHY_FAILED); }
    }
    if (now - j->began > j->patience) {
        int weak = j->level < HOPELESS;
        join_cancel(j, 0);
        return fail(j, weak ? WHY_TOO_WEAK : j->saw_link ? WHY_FAILED : WHY_NO_ANSWER);
    }
    return JOIN_WORKING;
}

int join_forget(wpa *w, int id) {
    known before[KNOWN_MOST], after[KNOWN_MOST];
    char c[40];
    int n = list_of(w, before), have = 0;
    for (int i = 0; i < n; i++) have += before[i].id == id;
    if (n < 0 || !have) return 0;
    snprintf(c, sizeof c, "REMOVE_NETWORK %d", id);
    int m = wpa_ok(w, c) ? list_of(w, after) : -1, same = m == n - 1;
    for (int i = 0; same && i < m; i++) same = after[i].id != id;
    if (!same || !wpa_ok(w, "SAVE_CONFIG")) { wpa_ok(w, "RECONFIGURE"); return 0; } /* nothing was saved: the file brings it back */
    return 1;
}

const char *join_words(int why, const char *name, char t[200]) {
    const char *n = name && *name ? name : "this network";
    switch (why) {
    case WHY_WRONG_PASSWORD: return "That password was not accepted.";
    case WHY_NO_ANSWER: snprintf(t, 200, "%s did not answer. Try again in a moment.", n); return t;
    case WHY_TOO_WEAK: snprintf(t, 200, "The signal of %s is too weak. Move closer.", n); return t;
    case WHY_NO_ADDRESS: return "Joined, but no address came. Try again.";
    case WHY_NOT_RUNNING: return "Wi-Fi is not running.";
    case WHY_CHANGED: return "The networks changed meanwhile. Nothing was saved.";
    case WHY_NOT_SAVED: return "The network could not be saved. Nothing was changed.";
    case WHY_FAILED: snprintf(t, 200, "Could not join %s.", n); return t;
    default: return "";
    }
}
