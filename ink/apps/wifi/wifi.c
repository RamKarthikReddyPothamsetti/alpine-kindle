/* wifi.c: the Wi-Fi app: what he does, and what happens. One list of networks, a page to type into, the campus login. See wifi.h.
 * Everything that talks to wpa_supplicant is in wpa.c and join.c; a join goes on in steps of half a second, so he can always go back. A search runs every 10 seconds,
 * only while this page is on the screen. Names and passwords are never written to a log. */
#include "wifi.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "store.h"

enum { TICK_MS = 500, SCAN_MS = 10000, READ_MS = 3000, STATUS_MS = 2000, PROBE_MS = 4000, PROBE_AGAIN_MS = 30000, MSG_MS = 15000 };
static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const char *from_env(const char *name, const char *otherwise) { const char *v = getenv(name); return v && *v ? v : otherwise; }
static void say(wifi *n, const char *words) { snprintf(n->msg, sizeof n->msg, "%s", words), n->msg_until = words[0] ? now_ms() + MSG_MS : 0; }
static void all_new(wifi *n) { ink_change(n->a, ink_all(n->a)); }
static void band_new(wifi *n, int y, int h) { ink_change(n->a, (box){0, y, ink_all(n->a).w, h}); }
static void block_new(wifi *n) { band_new(n, 0, WINDOW_Y); }
static void form_new(wifi *n) { band_new(n, wifi_field(n, 0).y - 50, 800); }

/* ---- what wpa_supplicant says ---- */
static void read_status(wifi *n) {
    char r[2048];
    n->st = (link_status){.id = -1};
    if (n->up && wpa_ask(&n->w, "STATUS", r, sizeof r, 500) > 0) status_parse(r, &n->st);
}
static void read_saved(wifi *n) {
    char r[8192];
    int got = n->up && wpa_ask(&n->w, "LIST_NETWORKS", r, sizeof r, 500) > 0 ? known_parse(r, n->saved, KNOWN_MOST) : -1;
    n->n_saved = got < 0 ? 0 : got;
}
static int saved_id(const wifi *n, const ssid *s) { for (int i = 0; i < n->n_saved; i++) if (n->saved[i].name.n && ssid_same(&n->saved[i].name, s)) return n->saved[i].id; return -1; }
static int is_current(const wifi *n, const seen *s) { return !n->off && !strcmp(n->st.state, "COMPLETED") && ssid_same(&n->st.name, &s->name); }

/* The list: known networks that are here, then the others. */
static unsigned long sig_of(const wifi *n) {
    unsigned long h = 5381;
    for (int i = 0; i < n->n_row; i++) {
        h = h * 33 + (unsigned long)n->row[i].kind;
        if (n->row[i].kind != ROW_NET) continue;
        const seen *s = &n->net[n->row[i].net];
        for (int k = 0; k < s->name.n; k++) h = h * 33 + s->name.b[k];
        h = h * 33 + (unsigned long)(kit_signal(0, s->level) * 4 + s->secure * 2 + is_current(n, s));
    }
    return h * 33 + (unsigned long)(n->off * 4 + n->up * 2 + (!n->n_row && n->scan_at > 0 && n->read_at > 0)); /* only an empty list says that it is looking */
}
static void rebuild(wifi *n) {
    int known_here = 0;
    n->n_row = 0;
    for (int i = 0; i < n->n_net; i++) known_here += saved_id(n, &n->net[i].name) >= 0;
    if (n->off) return;
    for (int pass = 0; pass < 2; pass++) {
        int count = pass == 0 ? known_here : n->n_net - known_here;
        if (!count) continue;
        if (known_here && known_here < n->n_net) n->row[n->n_row++] = (wifi_row){pass ? ROW_HEAD_OTHER : ROW_HEAD_KNOWN, -1};
        for (int i = 0; i < n->n_net; i++) if ((saved_id(n, &n->net[i].name) >= 0) == (pass == 0)) n->row[n->n_row++] = (wifi_row){ROW_NET, i};
    }
}
/* Paints only what differs from what he sees. */
static void paint_changes(wifi *n) {
    if (n->page != P_LIST) return;
    unsigned long was = n->sig;
    rebuild(n);
    n->sig = sig_of(n);
    if (n->sig != was) n->over = 0, ink_paper(n->a, wifi_window(n), wifi_rows(n), INK_STAY);
    char one[200], two[200];
    char now[420];
    wifi_lines(n, one, two);
    snprintf(now, sizeof now, "%s|%s|%d", one, two, n->j.phase == JOIN_WORKING);
    if (strcmp(now, n->block)) snprintf(n->block, sizeof n->block, "%s", now), block_new(n);
}
static void read_scan(wifi *n) {
    char r[16384];
    n->n_net = n->up && !n->off && wpa_ask(&n->w, "SCAN_RESULTS", r, sizeof r, 1000) > 0 ? seen_parse(r, n->net, SEEN_MOST) : 0;
}
static void refresh(wifi *n) { read_status(n), read_saved(n), read_scan(n), paint_changes(n); }

/* ---- is there an internet behind it? A connection to a well-known address, without a name lookup, that is given 4 seconds. ---- */
static void probe_end(wifi *n) { if (n->probe_fd >= 0) close(n->probe_fd); n->probe_fd = -1; }
static void probe_start(wifi *n, double now) {
    struct sockaddr_in to = {.sin_family = AF_INET};
    char host[48];
    int port = 0;
    n->probe_at = now;
    if (sscanf(n->probe, "%47[^:]:%d", host, &port) != 2 || inet_pton(AF_INET, host, &to.sin_addr) != 1) return;
    to.sin_port = htons((unsigned short)port);
    n->probe_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (n->probe_fd < 0) return;
    fcntl(n->probe_fd, F_SETFL, O_NONBLOCK);
    if (connect(n->probe_fd, (struct sockaddr *)&to, sizeof to) && errno != EINPROGRESS) probe_end(n), n->online = 0;
}
static void probe_tick(wifi *n, double now) {
    int linked = !n->off && !strcmp(n->st.state, "COMPLETED") && n->st.ip[0];
    if (!linked) { probe_end(n), n->online = -1; return; }
    if (n->probe_fd < 0) { if (n->online < 0 || (n->online == 0 && now - n->probe_at >= PROBE_AGAIN_MS)) probe_start(n, now); return; }
    struct pollfd p = {n->probe_fd, POLLOUT, 0};
    int err = 0;
    socklen_t len = sizeof err;
    if (poll(&p, 1, 0) > 0) getsockopt(n->probe_fd, SOL_SOCKET, SO_ERROR, &err, &len), n->online = err == 0, probe_end(n);
    else if (now - n->probe_at > PROBE_MS) n->online = 0, probe_end(n);
}

/* ---- the keyboard and the forms ---- */
static void keys_tell(wifi *n) {
    char before[220], after[220];
    if (n->page != P_FORM) { ink_keys(n->a, INK_NO_KEYS, "", ""); return; }
    int s = n->slot[n->focus];
    if (s) { ink_keys(n->a, INK_PASSWORD, "", ""); return; }
    text_near(&n->edit[0], before, after, sizeof before);
    ink_keys(n->a, INK_ADDRESS, before, after); /* not the one for prose: it would correct a name */
}
static void set_page(wifi *n, enum page page) {
    n->page = page, n->over = 0;
    if (page != P_LIST) ink_paper(n->a, (box){0, 0, 0, 0}, 0, INK_STAY);
    else n->sig = 0;
    keys_tell(n), all_new(n), ink_timer(n->a, page == P_FORM ? -1 : TICK_MS); /* nothing moves on its own while he types */
}
static void texts_clear(wifi *n) { for (int i = 0; i < 2; i++) text_set(&n->edit[i], "", 0), wipe(n->typed[i], sizeof n->typed[i]), n->typed[i][0] = 0; }
static void typed_new(wifi *n) {
    int s = n->slot[n->focus];
    text_read(&n->edit[s], 0, n->edit[s].len, n->typed[s], sizeof n->typed[s]);
    n->form_msg[0] = 0;
    form_new(n), keys_tell(n);
}
static void open_form(wifi *n, int kind, const char *prefill) {
    static const char *const hint[2] = {"User name", "Password"};
    texts_clear(n);
    n->form = kind, n->nf = 1, n->slot[0] = kind == F_CAMPUS_PASSWORD || kind == F_PASSWORD, n->focus = 0, n->show = 0, n->form_msg[0] = 0, n->from_page = n->page;
    snprintf(n->label[0], sizeof n->label[0], "%s", kind == F_CAMPUS_HOST ? "Login server, like fw.example" : kind == F_HIDDEN ? "Network name" : hint[n->slot[0]]);
    if (kind == F_HIDDEN || (kind == F_PASSWORD && n->target.eap)) {
        n->nf = 2, n->slot[0] = 0, n->slot[1] = 1, snprintf(n->label[0], sizeof n->label[0], "%s", kind == F_HIDDEN ? "Network name" : "User name");
        snprintf(n->label[1], sizeof n->label[1], "%s", kind == F_HIDDEN ? "Password, if it has one" : "Password");
    }
    if (prefill && *prefill) text_set(&n->edit[0], prefill, (int)strlen(prefill)), text_read(&n->edit[0], 0, n->edit[0].len, n->typed[0], sizeof n->typed[0]);
    set_page(n, P_FORM);
}

/* ---- Wi-Fi on and off ---- */
static void set_wifi(wifi *n, int on) {
    if (on ? unlink(n->off_flag) && errno != ENOENT : !store_write(n->off_flag, "", 0, 0644)) { say(n, on ? "Wi-Fi could not be turned on." : "Wi-Fi could not be turned off."), block_new(n); return; }
    if (!on) join_cancel(&n->j, 1);
    wpa_ok(&n->w, on ? "RECONNECT" : "DISCONNECT");
    n->off = !on, n->scan_at = on ? now_ms() : 0, n->read_at = 0, say(n, "");
    refresh(n), block_new(n);
}

/* ---- joining ---- */
static void join_start(wifi *n, const join_target *t, const char *name) {
    snprintf(n->joining, sizeof n->joining, "%s", name), say(n, "");
    if (join_begin(&n->j, &n->w, t, now_ms()) == JOIN_FAILED) say(n, join_words(n->j.why, n->joining, (char[200]){0})), n->j.phase = JOIN_IDLE;
    set_page(n, P_LIST), paint_changes(n), block_new(n);
}
static void join_ended(wifi *n, int result) {
    if (result == JOIN_FAILED) say(n, join_words(n->j.why, n->joining, (char[200]){0})), n->j.phase = JOIN_IDLE;
    else n->online = -1, say(n, "");
    refresh(n), block_new(n), band_new(n, 0, 220); /* the header's tools change */
}
static const seen *net_of_row(const wifi *n, int i) { return &n->net[n->row[i].net]; }
static void row_tapped(wifi *n, int i) {
    const seen *s = net_of_row(n, i);
    char name[100];
    if (is_current(n, s) || n->j.phase == JOIN_WORKING) return;
    ssid_show(&s->name, name);
    n->target = (join_target){.name = s->name, .secure = s->secure, .eap = s->eap, .level = s->level, .patience = n->patience};
    snprintf(n->target_name, sizeof n->target_name, "%s", name);
    if (saved_id(n, &s->name) >= 0 || !s->secure) { join_start(n, &n->target, name); band_new(n, 0, 220); return; }
    open_form(n, F_PASSWORD, 0);
}
static void form_error(wifi *n, const char *words) { snprintf(n->form_msg, sizeof n->form_msg, "%s", words), form_new(n); }
static void campus_changed(wifi *n, int saved) { say(n, saved ? "" : "The settings could not be saved."), set_page(n, P_CAMPUS); }
/* The Join (or Save) of a form. A wrong entry stays on the page and says what is wrong. */
static void submit(wifi *n) {
    char first[130], second[130];
    snprintf(first, sizeof first, "%s", n->typed[0]), snprintf(second, sizeof second, "%s", n->typed[1]);
    const char *sec = n->slot[n->nf - 1] ? second : first; /* the password, if there is one */
    if (n->form == F_PASSWORD || n->form == F_HIDDEN) {
        join_target t = n->target;
        t.patience = n->patience;
        int hidden = n->form == F_HIDDEN, eap = !hidden && t.eap;
        if (hidden) {
            int len = (int)strlen(first), known_net = -1;
            if (len < 1 || len > 32) { form_error(n, "A network name has 1 to 32 letters."); goto out; }
            t = (join_target){0};
            memcpy(t.name.b, first, (size_t)len), t.name.n = len, t.hidden = 1, t.secure = second[0] != 0;
            for (int i = 0; i < n->n_net; i++) if (ssid_same(&n->net[i].name, &t.name)) known_net = i;
            if (known_net >= 0) t.hidden = 0, t.secure = n->net[known_net].secure, t.eap = n->net[known_net].eap, t.level = n->net[known_net].level;
            if (t.eap) { form_error(n, "This network needs a user name. Join it from the list."); goto out; }
            snprintf(n->target_name, sizeof n->target_name, "%s", first);
        }
        if (eap && !first[0]) { form_error(n, "Enter the user name."); goto out; }
        if (eap && !second[0]) { form_error(n, "Enter the password."); goto out; }
        char nt[33];
        if (eap && !nt_hash(second, nt)) { form_error(n, "That password can't be used."); goto out; }
        int bad = t.secure && !eap ? password_check(sec) : PASSWORD_OK;
        if (bad) { form_error(n, bad == PASSWORD_SHORT ? "A password has at least 8 letters." : bad == PASSWORD_LONG ? "A password has at most 63 letters." : "That password can't be used."); goto out; }
        t.password = t.secure ? sec : 0, t.user = eap ? first : 0;
        char name[100];
        snprintf(name, sizeof name, "%s", n->target_name);
        texts_clear(n);
        join_start(n, &t, name);
    } else {
        char *to = n->form == F_CAMPUS_USER ? n->cc.user : n->form == F_CAMPUS_PASSWORD ? n->cc.pass : n->cc.host, old[128];
        if (n->form == F_CAMPUS_HOST) {
            for (char *c = first; *c; c++) *c = (char)(*c >= 'A' && *c <= 'Z' ? *c + 32 : *c);
            if (!first[0] || strspn(first, "abcdefghijklmnopqrstuvwxyz0123456789.-") != strlen(first) || strlen(first) >= sizeof n->cc.host) { form_error(n, "Use a name like fw.example."); goto out; }
        }
        const char *v = n->slot[0] ? second : first; /* a single field lies in its own slot */
        if (strlen(v) >= sizeof n->cc.user) { form_error(n, "That is too long."); goto out; }
        snprintf(old, sizeof old, "%s", to), snprintf(to, sizeof n->cc.user, "%s", v);
        char oldpin[sizeof n->cc.pin];
        snprintf(oldpin, sizeof oldpin, "%s", n->cc.pin);
        if (n->form == F_CAMPUS_HOST) n->cc.pin[0] = 0; /* a pin belongs to one server's certificate */
        int saved = campus_save(&n->cc, &n->cp);
        if (!saved) snprintf(to, sizeof n->cc.user, "%s", old), snprintf(n->cc.pin, sizeof n->cc.pin, "%s", oldpin);
        texts_clear(n);
        campus_changed(n, saved);
        wipe(old, sizeof old);
    }
out:
    wipe(first, sizeof first), wipe(second, sizeof second);
}

/* ---- the campus page ---- */
static void campus_open(wifi *n) {
    campus_load(&n->cc, &n->cp), n->cstate[0] = 0, campus_state(&n->cp, n->cstate), n->casked = time(0), say(n, "");
    set_page(n, P_CAMPUS);
}
static void campus_tapped(wifi *n, int hit, int which) {
    const char *why = 0;
    if (hit == H_SWITCH) {
        if (!n->cc.on && (why = campus_why_not(&n->cc))) { say(n, why); all_new(n); return; }
        n->cc.on = !n->cc.on;
        if (!campus_save(&n->cc, &n->cp)) n->cc.on = !n->cc.on, why = "The settings could not be saved.";
        else if (n->cc.on) n->casked = time(0), campus_start(&n->cp);
    } else if (hit == H_CAMPUS_ROW && which == 0) {
        char old[130];
        read_status(n);
        if (strcmp(n->st.state, "COMPLETED") || !n->st.name.n) why = "Join the campus Wi-Fi first.";
        else {
            snprintf(old, sizeof old, "%s", n->cc.ssid), ssid_escape(&n->st.name, n->cc.ssid);
            if (!campus_save(&n->cc, &n->cp)) snprintf(n->cc.ssid, sizeof n->cc.ssid, "%s", old), why = "The settings could not be saved.";
        }
    } else if (hit == H_CAMPUS_ROW) {
        int kind = which == 1 ? F_CAMPUS_USER : which == 2 ? F_CAMPUS_PASSWORD : F_CAMPUS_HOST;
        open_form(n, kind, kind == F_CAMPUS_USER ? n->cc.user : kind == F_CAMPUS_HOST && strcmp(n->cc.host, CAMPUS_NO_HOST) ? n->cc.host : 0);
        return;
    } else if (hit == H_BUTTON) why = campus_ask_now(&n->cp) ? "Logging in..." : "The login could not be asked for.";
    else if (hit == H_BUTTON2 && campus_badcert(n->cstate)) {
        char old[sizeof n->cc.pin];
        snprintf(old, sizeof old, "%s", n->cc.pin), snprintf(n->cc.pin, sizeof n->cc.pin, "%s", campus_badcert(n->cstate));
        why = campus_save(&n->cc, &n->cp) ? "The certificate is trusted now." : (snprintf(n->cc.pin, sizeof n->cc.pin, "%s", old), "The settings could not be saved.");
    }
    say(n, why ? why : ""), all_new(n);
}

/* ---- time ---- */
static void tick(ink_app *a) {
    wifi *n = a->me;
    double now = now_ms();
    if (!a->visible || n->page == P_FORM) { ink_timer(a, -1); return; }
    if (n->msg_until && now >= n->msg_until) say(n, ""), all_new(n);
    if (n->page == P_CAMPUS) {
        if (campus_state(&n->cp, n->cstate)) all_new(n);
        ink_timer(a, 4 * TICK_MS);
        return;
    }
    if (n->j.phase == JOIN_WORKING) {
        int r = join_step(&n->j, now);
        if (r != JOIN_WORKING) join_ended(n, r);
        else paint_changes(n);
    } else if (n->up && !n->off) {
        if (now >= n->status_at) n->status_at = now + STATUS_MS, read_status(n);
        if (n->scan_at && now >= n->scan_at) wpa_ok(&n->w, "SCAN"), n->scan_at = now + SCAN_MS, n->read_at = now + READ_MS;
        if (n->read_at && now >= n->read_at) n->read_at = 0, read_saved(n), read_scan(n);
        probe_tick(n, now), paint_changes(n);
    }
    ink_timer(a, TICK_MS);
}

/* ---- his fingers ---- */
static int go_back(wifi *n) { /* one thing at a time, the last one first. 0: there is nothing to go back to */
    if (n->over) { box b = wifi_over(n); n->over = 0, ink_rows(n->a, b.y, b.y + b.h); return 1; }
    if (n->page == P_FORM) { texts_clear(n), set_page(n, n->from_page); return 1; }
    if (n->page == P_CAMPUS) { say(n, ""), set_page(n, P_LIST); return 1; }
    if (n->j.phase == JOIN_WORKING) { join_cancel(&n->j, n->off), say(n, ""), refresh(n), block_new(n), band_new(n, 0, 220); return 1; }
    return 0;
}
static int back(ink_app *a) { return go_back(a->me); }
static box thing(ink_app *a, int x, int y, int row) {
    wifi *n = a->me;
    box dark;
    int which, hit = wifi_hit(n, x, y, row, &dark, &which);
    return n->j.phase == JOIN_WORKING && (hit == H_ROW || hit == H_SWITCH) ? (box){0, 0, 0, 0} : dark;
}
static void tapped(ink_app *a, int x, int y, int row) {
    wifi *n = a->me;
    box dark;
    int which, hit = wifi_hit(n, x, y, row, &dark, &which);
    if (n->j.phase == JOIN_WORKING && hit != H_BACK && hit != H_TOOL1) return;
    if (n->over) {
        int ask = hit == H_YES, at = n->over_row;
        box b = wifi_over(n);
        n->over = 0, ink_rows(a, b.y, b.y + b.h);
        if (ask) {
            read_saved(n);
            int id = saved_id(n, &n->forget);
            say(n, id >= 0 && join_forget(&n->w, id) ? "The network was forgotten." : "The network could not be forgotten. Nothing was changed.");
            (void)at, refresh(n), block_new(n);
        }
        return;
    }
    if (hit == H_BACK) { if (!go_back(n)) ink_leave(a); return; }
    if (n->msg[0] && n->page == P_LIST) say(n, ""), block_new(n);
    if (n->page == P_CAMPUS) { campus_tapped(n, hit, which); return; }
    if (n->page == P_FORM) {
        if (hit == H_TOOL1) go_back(n);
        else if (hit == H_TOOL2) submit(n);
        else if (hit == H_SHOW) n->show = !n->show, all_new(n);
        else if (hit == H_FIELD) {
            n->focus = which / 1000, text_unmark(&n->edit[n->slot[n->focus]]), text_place(&n->edit[n->slot[n->focus]], which % 1000), typed_new(n);
        }
        return;
    }
    if (hit == H_SWITCH) set_wifi(n, n->off);
    else if (hit == H_TOOL1 && n->j.phase == JOIN_WORKING) go_back(n);
    else if (hit == H_TOOL1) { n->target = (join_target){0}, open_form(n, F_HIDDEN, 0); }
    else if (hit == H_TOOL2) campus_open(n);
    else if (hit == H_ROW) row_tapped(n, which);
}
static void held(ink_app *a, int x, int y, int row) {
    wifi *n = a->me;
    box dark;
    int which, hit = wifi_hit(n, x, y, row, &dark, &which);
    if (n->page != P_LIST || n->over || n->j.phase == JOIN_WORKING || hit != H_ROW) return;
    const seen *s = net_of_row(n, which);
    if (saved_id(n, &s->name) < 0) return; /* only what is saved can be forgotten */
    n->forget = s->name, n->over = 1, n->over_row = which, n->over_h = a->place + wifi_window(n).h;
    box b = wifi_over(n);
    ink_rows(a, b.y, b.y + b.h);
}
static void typed(ink_app *a, int what, int count, int dx, int dy, const char *s) {
    wifi *n = a->me;
    (void)dy;
    if (n->page != P_FORM) return;
    text *t = &n->edit[n->slot[n->focus]];
    int k = (int)strlen(s), did = 1;
    if (what == TYPED_ENTER) { if (n->focus < n->nf - 1) n->focus++, keys_tell(n), all_new(n); else submit(n); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) did = text_put(t, now_ms(), s, k);
    else if (what == TYPED_DELETE) did = text_back(t, now_ms(), count > 0 ? count : 1);
    else if (what == TYPED_REPLACE) did = text_swap(t, now_ms(), count, s, k);
    else if (what == TYPED_MOVE) text_step(t, dx, 0);
    else if (what == TYPED_KEY) text_key(t, now_ms(), s);
    if (!did && k && what != TYPED_KEY) { form_error(n, "That is too long."); return; }
    typed_new(n);
}

/* ---- coming and going ---- */
static void show(ink_app *a, const char *place, int kind) {
    wifi *n = a->me;
    (void)place, (void)kind;
    ink_can_turn(a, 1);
    int only_turned = n->here && n->turned != a->turned;
    n->here = 1, n->turned = a->turned;
    if (only_turned) { /* he is where he was: what he typed, and a join that goes on, stay */
        int most = wifi_rows(n) - wifi_window(n).h;
        n->over = 0;
        if (n->page == P_LIST) ink_paper(a, wifi_window(n), wifi_rows(n), a->place < most ? a->place : most);
        all_new(n);
        return;
    }
    n->page = P_LIST, n->over = 0, n->sig = 0, n->online = -1, n->msg[0] = 0, n->status_at = 0, n->j.phase = JOIN_IDLE;
    n->up = wpa_open(&n->w, n->socket, n->dir) == 0, n->off = access(n->off_flag, F_OK) == 0;
    n->scan_at = now_ms(), n->read_at = 0;
    refresh(n);
    ink_paper(a, wifi_window(n), wifi_rows(n), 0);
    all_new(n), keys_tell(n), tick(a);
}
static void hide(ink_app *a, char place[WIRE_TEXT]) { /* what he typed is not kept; a join that is not finished is taken back, and he stays where he was */
    wifi *n = a->me;
    (void)place;
    n->here = 0;
    if (n->page != P_LIST || n->over) ink_leaves(a); /* he comes back to the list, and nobody sees a password */
    join_cancel(&n->j, n->off), probe_end(n), texts_clear(n), wpa_close(&n->w), n->up = 0, n->page = P_LIST, ink_timer(a, -1);
}
static void quit(ink_app *a) { char p[WIRE_TEXT]; hide(a, p); }

static void send_page(ink_app *a, int id) { /* the picture alone; a password that he has made visible is black in it */
    const wifi *n = a->me;
    ink_send(a, id, &(ink_seen){.secret = n->page == P_FORM && n->show && n->slot[n->nf - 1] ? wifi_field(n, n->nf - 1) : (box){0, 0, 0, 0}});
}
const ink_calls wifi_calls = {.show = show, .draw = wifi_draw, .strip = wifi_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .typed = typed, .hide = hide, .quit = quit, .timer = tick, .send = send_page};
void wifi_start(wifi *n, ink_app *a) {
    n->a = a, n->probe_fd = -1, n->online = -1, n->patience = atof(from_env("INK_WIFI_PATIENCE", "0"));
    snprintf(n->socket, sizeof n->socket, "%s", from_env("INK_WIFI_SOCKET", "/run/wpa_supplicant/wlan0"));
    snprintf(n->dir, sizeof n->dir, "%s", from_env("INK_WIFI_DIR", "/tmp"));
    snprintf(n->off_flag, sizeof n->off_flag, "%s", from_env("INK_WIFI_OFF", "/mnt/us/linux/wifi.off"));
    snprintf(n->probe, sizeof n->probe, "%s", from_env("INK_WIFI_PROBE", "1.1.1.1:443"));
    snprintf(n->cp.settings, sizeof n->cp.settings, "%s", from_env("INK_CAMPUS_SETTINGS", "/root/.campus.conf"));
    snprintf(n->cp.state, sizeof n->cp.state, "%s", from_env("INK_CAMPUS_STATE", "/run/own/campus"));
    snprintf(n->cp.program, sizeof n->cp.program, "%s", from_env("INK_CAMPUS_PROGRAM", "/root/chalk/login/login.py"));
    snprintf(n->cp.log, sizeof n->cp.log, "%s", from_env("INK_CAMPUS_LOG", "/var/log/campus.log"));
    text_open(&n->edit[0], 127, TEXT_ONE_LINE), text_open(&n->edit[1], 127, TEXT_ONE_LINE | TEXT_SECRET);
}
int main(void) {
    static ink_app a;
    static wifi n;
    kit_open(from_env("INK_FONTS", "/root/chalk/fonts"));
    wifi_start(&n, &a);
    return ink_run(&a, &wifi_calls, &n);
}
