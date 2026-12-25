/* draw.c: what he sees of Wi-Fi, and where each thing is. All looks come from kit/. */
#include "wifi.h"
#include <stdio.h>
#include <string.h>

enum { CAMPUS_ROWS_Y = 420, SHOW_GAP = 70, COLUMNS = 24 };
static int page_w(const wifi *n) { return ink_all(n->a).w; }
static int wide(const wifi *n) { return page_w(n) - 2 * EDGE; }
/* A turned page is wide, but low: what else stands below each other stands side by side there. */
static int side_by_side(const wifi *n) { box all = ink_all(n->a); return all.w > all.h; }
static box column(const wifi *n, int i, int of, int y, int h) { int w = (wide(n) - (of - 1) * COLUMNS) / of; return (box){EDGE + i * (w + COLUMNS), y, w, h}; }

/* ---- the words of the top block ---- */
static const seen *seen_named(const wifi *n, const ssid *s) { for (int i = 0; i < n->n_net; i++) if (ssid_same(&n->net[i].name, s)) return &n->net[i]; return 0; }
static int connected(const wifi *n) { return !n->off && !strcmp(n->st.state, "COMPLETED") && n->st.name.n > 0; }
void wifi_lines(const wifi *n, char first[200], char second[200]) {
    char name[100];
    first[0] = second[0] = 0;
    if (n->off) { snprintf(first, 200, "Wi-Fi is off"); return; }
    if (!n->up) { snprintf(first, 200, "Wi-Fi is not running"); return; }
    if (n->j.phase == JOIN_WORKING) {
        snprintf(first, 200, "Joining %s...", n->joining);
        if (n->j.linked) snprintf(second, 200, "Getting an address...");
    } else if (connected(n)) {
        const seen *s = seen_named(n, &n->st.name);
        ssid_show(&n->st.name, name), snprintf(first, 200, "Connected to %s", name);
        snprintf(second, 200, "%s%s%s%s", n->online == 0 ? "No internet. " : "", s ? "Signal: " : "", s ? strength_words(s->level) : "", s ? "." : "");
    } else snprintf(first, 200, "Not connected");
    if (n->msg[0]) snprintf(second, 200, "%s", n->msg);
}

/* ---- the list ---- */
static int row_h(const wifi_row *r) { return r->kind == ROW_NET ? KIT.row_one : HEAD_H; }
int wifi_row_y(const wifi *n, int i) { int y = 0; for (int k = 0; k < i; k++) y += row_h(&n->row[k]); return y; }
box wifi_window(const wifi *n) { box all = ink_all(n->a); return (box){0, WINDOW_Y, all.w, all.h - WINDOW_Y}; }
int wifi_rows(const wifi *n) { int h = wifi_window(n).h, r = wifi_row_y(n, n->n_row); return r > h ? r : h; }
static box row_thing(const wifi *n, int i) { return kit_row_face((box){0, wifi_row_y(n, i), page_w(n), row_h(&n->row[i])}); }
box wifi_over(const wifi *n) {
    paper p = page_paper(n->a, n->over_h);
    return n->over ? kit_ask_changed(&p, &(kit_ask){.thing = row_thing(n, n->over_row)}) : (box){0, 0, 0, 0};
}
static void net_row(const wifi *n, int i, kit_row *r, char name[100]) {
    const seen *s = &n->net[n->row[i].net];
    ssid_show(&s->name, name);
    *r = (kit_row){.name = name, .sign = s->secure ? SIGN_LOCK : SIGN_WIFI, .right = connected(n) && ssid_same(&n->st.name, &s->name) ? "Connected" : strength_words(s->level), .last = i == n->n_row - 1 || n->row[i + 1].kind != ROW_NET};
}
void wifi_strip(ink_app *a, paper *p, int from, int to) {
    wifi *n = a->me;
    char name[100];
    if (!n->n_row) {
        const box b = {0, -from, p->w, 600};
        if (n->off || !n->up) {} /* the line above says so */
        else if (n->scan_at && n->read_at) kit_waits(p, b, "Looking for networks ...");
        else kit_empty(p, b, "No networks found.", 0);
    }
    for (int i = 0, y = 0; i < n->n_row; y += row_h(&n->row[i]), i++) {
        if (y + row_h(&n->row[i]) <= from || y >= to) continue;
        if (n->row[i].kind == ROW_NET) { kit_row r; net_row(n, i, &r, name), kit_row_draw(p, y - from, from, &r); continue; }
        const char *t = n->row[i].kind == ROW_HEAD_KNOWN ? "Known networks" : "Other networks";
        kit_ground(p, (box){0, y - from, p->w, HEAD_H}, from);
        kit_bare(p, (box){EDGE - 6, y - from + 28, kit_width(KIT_PLAIN, 30, t) + 12, 44}), kit_text(p, KIT_PLAIN, 30, EDGE, y - from + 32, t, kit_now()->hint);
    }
    if (n->over) { /* counted in rows of the paper, so it is drawn whole however the strips cut it */
        paper q = *p;
        q.px = p->px - (ptrdiff_t)from * p->stride, q.h = n->over_h, q.clip.y += from;
        kit_ask_draw(&q, &(kit_ask){.thing = row_thing(n, n->over_row), .question = "Forget this network?", .yes = "Forget", .no = "Cancel"});
    }
}

/* ---- the header ---- */
static kit_head head_words(const wifi *n, char title[120]) {
    if (n->page == P_LIST) return n->j.phase == JOIN_WORKING ? (kit_head){.title = "Wi-Fi", .tool = {"Cancel"}} : (kit_head){.title = "Wi-Fi", .tool = {"Hidden", "Campus"}, .state = {n->off ? KIT_NOT : KIT_FREE, n->off ? KIT_NOT : KIT_FREE}};
    if (n->page == P_CAMPUS) return (kit_head){.title = "Campus login"};
    if (n->form == F_HIDDEN) title = "Hidden";
    else if (n->form == F_PASSWORD) snprintf(title, 120, "%s", n->target_name);
    else title = n->form == F_CAMPUS_HOST ? "Login server" : n->form == F_CAMPUS_USER ? "User name" : "Password";
    return (kit_head){.title = title, .tool = {"Cancel", "Join"}};
}
static kit_head head(const wifi *n, char title[120]) { kit_head h = head_words(n, title); h.w = page_w(n); return h; }
static kit_head form_head(const wifi *n, char title[120]) { kit_head h = head(n, title); if (n->form >= F_CAMPUS_USER) h.tool[1] = "Save"; return h; }

/* ---- the form ---- */
box wifi_field(const wifi *n, int i) { return side_by_side(n) ? column(n, i, n->nf, 294, FIELD_H) : (box){EDGE, 250 + i * FIELD_STEP + 44, wide(n), FIELD_H}; }
static int show_y(const wifi *n) { return side_by_side(n) ? 474 : 250 + n->nf * FIELD_STEP + SHOW_GAP; } /* the middle of the switch; all of a turned form lies above the keyboard */
static int has_show(const wifi *n) { return n->slot[n->nf - 1] == 1; }
static box form_line(const wifi *n) { /* what is wrong with an entry: below the switch, or beside it */
    if (!side_by_side(n)) return (box){EDGE, show_y(n) + 50, wide(n), 60};
    int x = has_show(n) ? EDGE + kit_switch_box(EDGE, 0, 0, "Show").w + 40 : EDGE;
    return (box){x, show_y(n) - 28, page_w(n) - EDGE - x, 60};
}
static void form_draw(wifi *n, paper *p) {
    for (int i = 0; i < n->nf; i++) {
        box f = wifi_field(n, i);
        kit_bare(p, (box){f.x - 6, f.y - 44, 500, 40}), kit_text(p, KIT_PLAIN, 30, f.x, f.y - 40, n->label[i], kit_now()->hint);
        kit_field_draw(p, &(kit_field){.at = f, .text = n->typed[n->slot[i]], .cursor = i == n->focus ? n->edit[n->slot[i]].cur : -1, .secret = n->slot[i] && !n->show});
    }
    if (has_show(n)) kit_switch(p, EDGE, show_y(n), 0, "Show", n->show ? KIT_ON : KIT_FREE);
    if (n->form_msg[0]) {
        char fit[200];
        box at = form_line(n);
        kit_fit(KIT_BOLD, 30, n->form_msg, at.w, fit, sizeof fit), kit_type(p, KIT_BOLD, 30, at.x, at.y + 12 + kit_above(KIT_BOLD, 30), fit, kit_now()->text);
    }
}

/* The switch at the top of a page, and below its name how things are. */
static kit_row switch_row(const wifi *n, const char *says) { return (kit_row){.name = n->page == P_CAMPUS ? "Log in by itself" : "Wi-Fi", .second = says, .by_hand = 1, .toggle = 1 + ((n->page == P_CAMPUS ? n->cc.on : !n->off) ? KIT_ON : KIT_FREE)}; }
static int switch_hit(const wifi *n, int x, int y, box *dark) { const paper p = page_paper(n->a, ink_all(n->a).h); const kit_row r = switch_row(n, ""); return kit_row_hit(&p, KIT.header, &r, x, y, dark) >= 0; }

/* ---- the campus page ---- */
static const char *const CAMPUS_NAME[4] = {"Network", "User name", "Password", "Login server"};
static box campus_button(const wifi *n, int i) { return side_by_side(n) ? column(n, i, campus_badcert(n->cstate) ? 2 : 1, 884, 88) : (box){EDGE, 900 + i * 110, wide(n), 88}; }
static void campus_value(const wifi *n, int i, char out[140]) {
    const campus_conf *c = &n->cc;
    ssid s;
    out[0] = 0;
    if (i == 0 && c->ssid[0] && ssid_parse(c->ssid, &s) > 0) ssid_show(&s, out);
    else if (i == 1) snprintf(out, 140, "%s", c->user);
    else if (i == 2) for (int k = 0, m = (int)strlen(c->pass) < 12 ? (int)strlen(c->pass) : 12; k < m; k++) strcat(out, "\xe2\x80\xa2");
    else if (i == 3 && strcmp(c->host, CAMPUS_NO_HOST)) snprintf(out, 140, "%s", c->host);
    if (!out[0]) snprintf(out, 140, "Not set");
}
static void campus_draw(wifi *n, paper *p) {
    char words[64], value[4][140];
    const char *line = n->msg[0] ? n->msg : campus_words(&n->cc, &n->cp, n->cstate, n->casked, words, sizeof words);
    kit_row on = switch_row(n, line);
    kit_row_draw(p, KIT.header, 0, &on);
    for (int i = 0; i < 4; i++) campus_value(n, i, value[i]), kit_row_draw(p, CAMPUS_ROWS_Y + i * KIT.row_one, 0, &(kit_row){.name = CAMPUS_NAME[i], .right = value[i], .last = i == 3});
    kit_button(p, campus_button(n, 0), "Log in now", n->cc.on ? KIT_FREE : KIT_NOT);
    if (campus_badcert(n->cstate)) {
        char fp[60];
        kit_button(p, campus_button(n, 1), "Trust this certificate", KIT_FREE);
        snprintf(fp, sizeof fp, "Certificate %.24s...", campus_badcert(n->cstate));
        box b = campus_button(n, 1);
        kit_type(p, KIT_PLAIN, 28, b.x, b.y + 104 + kit_above(KIT_PLAIN, 28), fp, kit_now()->hint);
    }
    int y = side_by_side(n) ? 1010 : 1290;
    kit_type(p, KIT_PLAIN, 28, EDGE, y + 6 + kit_above(KIT_PLAIN, 28), "The password stays on this Kindle, in plain text.", kit_now()->hint);
}

/* ---- all of it ---- */
void wifi_draw(ink_app *a, paper *p, box part) {
    wifi *n = a->me;
    char title[120], one[200], two[200], fit[200];
    (void)part;
    if (n->page == P_FORM) { kit_head h = form_head(n, title); kit_header(p, &h); form_draw(n, p); return; }
    kit_head h = head(n, title);
    kit_header(p, &h);
    if (n->page == P_CAMPUS) { campus_draw(n, p); return; }
    wifi_lines(n, one, two);
    const size_t end = strlen(one);
    if (two[0] && end + strlen(two) + 3 < sizeof one) { /* both in one line, if they fit; else the second one stands below */
        snprintf(one + end, sizeof one - end, ". %s", two);
        if (kit_width(KIT_PLAIN, KIT.second_px, one) < wide(n) - 220) two[0] = 0; else one[end] = 0;
    }
    kit_row on = switch_row(n, one);
    kit_row_draw(p, KIT.header, 0, &on);
    if (two[0]) kit_fit(KIT_PLAIN, 30, two, wide(n) - 56, fit, sizeof fit), kit_type(p, KIT_PLAIN, 30, EDGE + 28, KIT.header + KIT.row_two + 32, fit, kit_now()->hint);
}

/* ---- what is hit ---- */
int wifi_hit(wifi *n, int x, int y, int row, box *dark, int *which) {
    char title[120];
    *dark = (box){0, 0, 0, 0}, *which = -1;
    if (n->page == P_LIST && row >= 0) {
        paper page = page_paper(n->a, n->over_h);
        if (n->over) { int r = kit_ask_hit(&page, &(kit_ask){.thing = row_thing(n, n->over_row)}, x, row, dark); return r < 0 ? H_NONE : r ? H_YES : H_NO; }
        for (int i = 0, at = 0; i < n->n_row; at += row_h(&n->row[i]), i++)
            if (row >= at && row < at + row_h(&n->row[i])) {
                if (n->row[i].kind != ROW_NET) return H_NONE;
                return *which = i, *dark = (box){0, at, page.w, row_h(&n->row[i])}, H_ROW;
            }
        return H_NONE;
    }
    kit_head h = n->page == P_FORM ? form_head(n, title) : head(n, title);
    int part = kit_header_hit(&h, x, y, dark);
    if (part >= 0) return H_BACK + part;
    if (n->page == P_LIST) {
        if (switch_hit(n, x, y, dark)) return H_SWITCH;
        return H_NONE;
    }
    if (n->page == P_FORM) {
        for (int i = 0; i < n->nf; i++) {
            int at = kit_field_hit(&(kit_field){.at = wifi_field(n, i), .text = n->typed[n->slot[i]], .cursor = 0, .secret = n->slot[i] && !n->show}, x, y);
            if (at >= 0) return *which = i * 1000 + at, H_FIELD;
        }
        box s = kit_switch_box(EDGE, show_y(n), 0, "Show");
        if (has_show(n) && !kit_hit(s, x, y)) return *dark = s, H_SHOW;
        return H_NONE;
    }
    if (switch_hit(n, x, y, dark)) return H_SWITCH;
    paper page = page_paper(n->a, ink_all(n->a).h);
    for (int i = 0; i < 4; i++) if (kit_row_hit(&page, CAMPUS_ROWS_Y + i * KIT.row_one, &(kit_row){.name = CAMPUS_NAME[i]}, x, y, dark) >= 0) return *which = i, H_CAMPUS_ROW;
    if (n->cc.on && !kit_hit(campus_button(n, 0), x, y)) return *dark = campus_button(n, 0), H_BUTTON;
    if (campus_badcert(n->cstate) && !kit_hit(campus_button(n, 1), x, y)) return *dark = campus_button(n, 1), H_BUTTON2;
    return H_NONE;
}
