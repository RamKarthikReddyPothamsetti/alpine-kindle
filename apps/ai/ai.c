/* ai: the Kindle half of AI chat (apps/SPEC-ai.md sections 1 and 3).
 *
 * The Mac runs our own program; here are the Talk list, a talk that scrolls, the one-line field with our
 * keyboard, and the saved copy of seen talks for when the Mac is away. The line is JSON, one object a line,
 * read by ai/json.h. Nothing waits but poll() over touch, the keys and the line. */
#include "ui.h"
#include "kbd.h"
#include "list.h"
/* list.h now coasts by itself (coast.h); this app does its own drag and glide, so it keeps its own two numbers */
#define LIST_FLICK 1.0     /* px per ms: a lift this fast carries on... */
#define LIST_GLIDE_MS 300  /* ...for this long, at most one screen */
#include "ai/json.h"
#include <arpa/inet.h>
#include <dirent.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/stat.h>

enum { AI_FIELD_H = 138, TALK_TOP = HEADER_H + 10, TALK_LINE_H = 96, TALK_PAD = 36,
       FIELD_BOX_X = 40, FIELD_BOX_W = 892, FIELD_BOX_H = 80,
       BUB_R = 1018, BUB_PAD_L = 34, BUB_PAD_R = 52, BUB_MAX_W = 718, BUB_WRAP = 440, BUB_TOP = 13, BUB_BOTTOM = 17, THINK_EXTRA = 132 };
#define RETRY_MS 1000
#define STREAM_MS 250           /* at most 4 pieces a second reach the screen */
#define DRAG_MS LIST_A2_MS      /* a drag draws no more often than the panel can show */
#define TALK_GLIDE COAST_PAGE   /* as in Web */
#define SAY_MS 5000
#define HOLD_MS 600
#define LIST_ROW_H 132
#define LIST_TOP (HEADER_H + 26)
#define LIST_BOTTOM (H - 20)
#define AI_DIR "/mnt/us/linux/ai"
#define MAX_LINE (1024 * 1024)
#define TALK_MAX (4 * 1024 * 1024) /* the largest saved talk read_whole loads */
#define IDs 512
#define TITLES 1024
#define TYPED_CAP 32004        /* 8000 characters may take 4 bytes each */
#define OUT_CAP 70000

static double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static int clampi(int v, int a, int b) { return v < a ? a : v > b ? b : v; }
static int sooner(int wait, double when, double now) { return when - now >= wait ? wait : when > now ? (int)ceil(when - now) : 0; }

/* ---- small copies of text ----------------------------------------------------------------------------------------- */

static int utf8_chars(const char *s) {
    int n = 0;
    while (*s) {
        if ((*s & 0xC0) != 0x80) n++;
        s++;
    }
    return n;
}
static void copy_z(char *to, int cap, const char *s, int len, int one_line) {
    int n = 0;
    if (len < 0) len = (int)strlen(s);
    for (int i = 0; i < len && n + 1 < cap;) {
        unsigned char c = (unsigned char)s[i];
        if (one_line && (c == '\n' || c == '\r' || c == '\t')) { to[n++] = ' '; i++; continue; }
        if (c == 0) { to[n++] = ' '; i++; continue; }
        int k = c < 0x80 ? 1 : c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC0 ? 2 : 1;
        if (i + k > len) break;
        if (n + k >= cap) break;
        memcpy(to + n, s + i, (size_t)k), n += k, i += k;
    }
    to[n] = 0;
}
static int text_clean_append(char **buf, int *n, int *cap, const char *s, int len) {
    for (int i = 0; i < len;) {
        unsigned char c = (unsigned char)s[i];
        char tmp[4];
        int k = 1;
        if (c == 0) tmp[0] = ' ', i++;
        else if (c == '\r') {
            if (i + 1 < len && s[i + 1] == '\n') i++;
            tmp[0] = '\n', i++;
        } else if (c == '\t') memcpy(tmp, "    ", 4), k = 4, i++;
        else if (c < 0x20 && c != '\n') tmp[0] = ' ', i++;
        else if (c == 0x7F) tmp[0] = ' ', i++;
        else if (c < 0x80) tmp[0] = (char)c, i++;
        else {
            k = c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC0 ? 2 : 1;
            if (i + k > len) k = len - i;
            if (k > 4) k = 4;
            memcpy(tmp, s + i, (size_t)k), i += k;
        }
        if (*n + k + 1 > *cap) {
            int nc = *cap ? *cap * 2 : 64;
            while (nc < *n + k + 1) nc *= 2;
            char *p = realloc(*buf, (size_t)nc);
            if (!p) return -1;
            *buf = p, *cap = nc;
        }
        memcpy(*buf + *n, tmp, (size_t)k), *n += k, (*buf)[*n] = 0;
    }
    return 0;
}

/* ---- the line to the Mac ------------------------------------------------------------------------------------------- */

enum { NET_OFF, NET_CONNECTING, NET_ON };
static int net_fd = -1, net_st = NET_OFF, net_broken;
static char net_out[OUT_CAP];
static int net_out_n;
static char net_line[MAX_LINE + 1];
static int net_line_n;
static double next_try;
enum { RETRY = RETRY_MS };

static int online(void) { return net_st == NET_ON && !net_broken; }
static void net_close(void) {
    if (net_fd >= 0) close(net_fd);
    net_fd = -1, net_st = NET_OFF, net_broken = 0, net_out_n = 0, net_line_n = 0;
}
static void net_flush(void) {
    while (net_fd >= 0 && net_out_n > 0 && !net_broken) {
        ssize_t n = write(net_fd, net_out, (size_t)net_out_n);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
        if (n <= 0) { net_broken = 1; return; }
        memmove(net_out, net_out + n, (size_t)(net_out_n - n));
        net_out_n -= (int)n;
    }
}
static void net_send(const char *s, int n) {
    if (net_st != NET_ON || net_broken) return;
    if (n < 0) n = (int)strlen(s);
    if (net_out_n + n > (int)sizeof net_out) { net_broken = 1; return; }
    memcpy(net_out + net_out_n, s, (size_t)n), net_out_n += n;
    net_flush();
}
static int json_esc_len(const char *p, int n) {
    int out = 0;
    for (int i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        if (c == '"' || c == '\\' || c == '\b' || c == '\f' || c == '\n' || c == '\r' || c == '\t') out += 2;
        else if (c < 0x20) out += 6;
        else out++;
    }
    return out;
}
static int json_esc_put(char *to, int cap, const char *p, int n) {
    int at = 0;
    for (int i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        char tmp[8];
        int k;
        if (c == '"' || c == '\\') tmp[0] = '\\', tmp[1] = (char)c, k = 2;
        else if (c == '\b') memcpy(tmp, "\\b", 2), k = 2;
        else if (c == '\f') memcpy(tmp, "\\f", 2), k = 2;
        else if (c == '\n') memcpy(tmp, "\\n", 2), k = 2;
        else if (c == '\r') memcpy(tmp, "\\r", 2), k = 2;
        else if (c == '\t') memcpy(tmp, "\\t", 2), k = 2;
        else if (c < 0x20) k = snprintf(tmp, sizeof tmp, "\\u%04x", c);
        else tmp[0] = (char)c, k = 1;
        if (at + k >= cap) return -1;
        memcpy(to + at, tmp, (size_t)k), at += k;
    }
    to[at] = 0;
    return at;
}
/* One command line of our own. */
static void net_do(const char *do_, const char *id, const char *text) {
    static char line[OUT_CAP];
    int at = snprintf(line, sizeof line, "{\"do\":\"%s\"", do_);
    if (id) {
        int n = (int)strlen(id);
        if (at + json_esc_len(id, n) + 16 >= (int)sizeof line) return;
        memcpy(line + at, ",\"id\":\"", 7), at += 7;
        int k = json_esc_put(line + at, (int)sizeof line - at, id, n);
        if (k < 0) return;
        at += k, line[at++] = '"', line[at] = 0;
    }
    if (text) {
        int n = (int)strlen(text);
        if (at + json_esc_len(text, n) + 16 >= (int)sizeof line) return;
        memcpy(line + at, ",\"text\":\"", 9), at += 9;
        int k = json_esc_put(line + at, (int)sizeof line - at, text, n);
        if (k < 0) return;
        at += k, line[at++] = '"', line[at] = 0;
    }
    if (at + 2 < (int)sizeof line) line[at++] = '}', line[at++] = '\n', line[at] = 0;
    net_send(line, at);
}

/* ---- what the app knows -------------------------------------------------------------------------------------------- */

enum { SCR_LIST, SCR_TALK };
static int screen = SCR_LIST;

typedef struct { char *id, *title; long long when; } TalkItem;
enum { MAX_TALKS = 200 };
static TalkItem talks[MAX_TALKS];
static int ntalks;
static int visible_change(TalkItem *next, int n);
static int talks_replace(TalkItem *next, int n) {
    int changed = visible_change(next, n);
    for (int i = 0; i < ntalks; i++) free(talks[i].id), free(talks[i].title);
    memcpy(talks, next, (size_t)n * sizeof *next);
    ntalks = n;
    return changed;
}
static char *dup_clean_z(const char *p, int n, int one_line) {
    if (n < 0) n = (int)strlen(p); /* -1 = a C string: without this the copy was empty and a row lost its title */
    char *s = malloc((size_t)n + 1);
    if (!s) return 0;
    copy_z(s, n + 1, p, n, one_line);
    return s;
}
static char remove_wait[MAX_TALKS][IDs];
static int nremove_wait;
static int removed(const char *id) {
    for (int i = 0; i < nremove_wait; i++) if (!strcmp(remove_wait[i], id)) return 1;
    return 0;
}
static int talks_from_msg(const jmsg *m) {
    TalkItem next[MAX_TALKS];
    int n = 0;
    for (int i = 0; i < m->ntalks && n < MAX_TALKS; i++) {
        if (removed(m->talks[i].id.p)) continue;
        next[n].id = dup_clean_z(m->talks[i].id.p, m->talks[i].id.n, 1);
        next[n].title = dup_clean_z(m->talks[i].title.p, m->talks[i].title.n, 1);
        next[n].when = m->talks[i].when;
        if (!next[n].id || !next[n].title) {
            for (int j = 0; j <= n; j++) free(next[j].id), free(next[j].title);
            return 0;
        }
        n++;
    }
    return talks_replace(next, n);
}

/* ---- the layout of a talk ---------------------------------------------------------------------------------------- */

typedef struct { int who; char *p; int len, cap, bw; } Turn;
static Turn *turns;
static int nturns, turn_cap;
static char talk_id[IDs], talk_title[TITLES];
static int talk_dirty; /* the model has changes of his or the Mac's since it was last written: a talk only read is not written */
static int answering, stopping, talk_ready, pending_new;
static int new_blank;    /* the new-talk page is open and has had no question yet */
static int pending_send; /* Enter or Send was pressed before the link or id was there */
static double new_offline_since;
static int status_shown_kind = -1;
static int drag_on, drag_changed, drag_need_a2, drag_start_scroll, drag_start_y;
static double drag_last_move, drag_last_draw;
static coast talk_run;          /* the page goes on after a swipe; no flash anywhere on its way (his, 21 Dec 2026: "as seamless as in the web") */
static int talk_unrest;         /* it moves, or its last place is not shown yet */
static void talk_still(void) { drag_on = drag_changed = drag_need_a2 = talk_unrest = 0, coast_stop(&talk_run); }

/* forward declarations of the shared drawing and flow */
static void draw_header(void);
static void draw_title_extras(void);
static void talk_draw_view(void);
static void draw_field(void);
static void talk_page_show(int wf, int full);
static void talk_show_view(int wf, int full);
static void line_box_draw(void);
static rect field_box_rect(void);
static rect send_rect(void);
static rect stop_rect_screen(void);
static int think_visible(void);
static void field_text_draw(rect r, int editing);
static void plane_draw(int y);
static void save_talk(void);
static int load_saved_list(void);
static void list_page_show(int wf, int full);
static void list_after_change(void);
static void net_lost(void);
static int apply_stream_text(void);
static void service_net(int revents);
static int talk_max_scroll(void);
static int talk_at_bottom(void);

enum { ST_ME, ST_AI, ST_CODE, ST_HEAD, ST_LIST, ST_NOTICE };
typedef struct { font *f; int px, h, x, maxw, wrap; } Style;
static Style style_of(int st) {
    switch (st) {
    case ST_ME: return (Style){&f_ui_bold, 34, 46, MARGIN, W - 2 * MARGIN, 1};
    case ST_CODE: return (Style){&f_mono, 29, 42, MARGIN, W - 2 * MARGIN, 0};
    case ST_HEAD: return (Style){&f_serif_bold, 44, 60, MARGIN, W - 2 * MARGIN, 1};
    case ST_LIST: return (Style){&f_ui, 34, 46, MARGIN + 24, W - 2 * MARGIN - 24, 1};
    case ST_NOTICE: return (Style){&f_ui, 30, 44, MARGIN, W - 2 * MARGIN, 1};
    default: return (Style){&f_ui, 34, 54, MARGIN, W - 2 * MARGIN, 1};
    }
}

enum { L_TEXT, L_GAP, L_RULE };
typedef struct { int turn, off, len, y, h; short kind, style; } TLine;
static TLine *lines;
static int nlines, caplines, doc_h;
typedef struct { int ti, x, y, w, h; } Bubble;
static Bubble *bubbles;
static int nbubbles, capbubbles;
static void bubble_add(int ti, int x, int y, int w, int h) {
    if (nbubbles == capbubbles) {
        int nc = capbubbles ? capbubbles * 2 : 32;
        Bubble *v = realloc(bubbles, (size_t)nc * sizeof *v);
        if (!v) return;
        bubbles = v, capbubbles = nc;
    }
    bubbles[nbubbles++] = (Bubble){ti, x, y, w, h};
}

typedef struct { int ti, fed, raw_start, style, cur, line_off, last_space, width, started; } Feed;
static Feed stream_feed;
static int stream_feed_on;

static void line_add(int ti, int off, int len, int kind, int style, int h) {
    if (nlines == caplines) {
        int nc = caplines ? caplines * 2 : 256;
        TLine *v = realloc(lines, (size_t)nc * sizeof *v);
        if (!v) return;
        lines = v, caplines = nc;
    }
    lines[nlines] = (TLine){ti, off, len, doc_h, h, (short)kind, (short)style};
    doc_h += h, nlines++;
}
static void gap_add(int h) { if (h > 0) line_add(-1, 0, 0, L_GAP, 0, h); }
static int style_pick(int ti, int start, int end) {
    Turn *t = &turns[ti];
    if (t->who == 0) return ST_ME;
    if (t->who == 2) return ST_NOTICE;
    const char *p = t->p;
    int n = end - start;
    if (n >= 4 && p[start] == ' ' && p[start + 1] == ' ' && p[start + 2] == ' ' && p[start + 3] == ' ') return ST_CODE;
    if (n >= 2 && p[start] == '#' && p[start + 1] == ' ') return ST_HEAD;
    if (n >= 2 && p[start] == '-' && p[start + 1] == ' ') return ST_LIST;
    if (n >= 3 && p[start] >= '0' && p[start] <= '9' && p[start + 1] == '.' && p[start + 2] == ' ') return ST_LIST;
    if (n >= 4 && p[start] >= '0' && p[start] <= '9' && p[start + 1] >= '0' && p[start + 1] <= '9' && p[start + 2] == '.' && p[start + 3] == ' ') return ST_LIST;
    return ST_AI;
}
static int measure_run(const char *p, int n, Style st) {
    int w = 0;
    const char *q = p, *end = p + n;
    while (q < end) {
        const char *before = q;
        int cp = utf8_next(&q);
        if (q > end) { q = before + 1; continue; }
        w += glyph_get(st.f, st.px, cp)->adv;
    }
    return w;
}
/* A question stands in a bubble at the right: the bubble hugs a short question and wraps a long one. */
static int bubble_width(int ti) {
    Turn *t = &turns[ti];
    if (t->bw) return t->bw;
    Style base = style_of(ST_ME);
    int most = 0;
    for (int i = 0; i < t->len;) {
        int start = i;
        while (i < t->len && t->p[i] != '\n' && t->p[i] != '\r') i++;
        int w = measure_run(t->p + start, i - start, base);
        if (w > most) most = w;
        while (i < t->len && (t->p[i] == '\n' || t->p[i] == '\r')) i++;
    }
    int bw = most + BUB_PAD_L + BUB_PAD_R;
    if (bw > BUB_MAX_W) bw = BUB_MAX_W;
    if (bw < 160) bw = 160;
    t->bw = bw;
    return bw;
}
static Style style_for(int st, int ti) {
    Style s = style_of(st);
    if (st == ST_ME && ti >= 0 && ti < nturns && turns[ti].who == 0) {
        int bw = bubble_width(ti), inner = bw - BUB_PAD_L - BUB_PAD_R;
        s.x = BUB_R - bw + BUB_PAD_L;
        s.maxw = inner < BUB_WRAP ? inner : BUB_WRAP;
    }
    return s;
}
/* Feeds the bytes of turn ti from f->fed on; earlier lines stay as they are. */
static void feed_turn(Feed *f, int ti, int len) {
    Turn *t = &turns[ti];
    const char *text = t->p;
    int i = f->fed;
    while (i < len) {
        const char *q = text + i;
        int cp = utf8_next(&q);
        int blen = (int)(q - (text + i));
        if (blen < 1 || i + blen > len) break;
        if (cp == '\r') { i += blen, f->fed = i; continue; }
        if (cp == '\n') {
            if (!f->started) {
                int st = style_pick(ti, f->raw_start, i);
                Style sy = style_for(st, ti);
                line_add(ti, i, 0, L_TEXT, st, st == ST_AI ? sy.h : sy.h / 2 < 24 ? 24 : sy.h / 2);
            }
            f->cur = -1, f->started = 0, f->style = -1, f->last_space = -1, f->width = 0;
            i += blen, f->raw_start = i, f->line_off = i, f->fed = i;
            continue;
        }
        if (f->cur < 0) {
            int st = f->style >= 0 ? f->style : style_pick(ti, f->raw_start, len);
            f->style = st;
            Style sy = style_for(st, ti);
            if (st == ST_HEAD && i + 1 < len && text[i] == '#' && text[i + 1] == ' ') i += 2, f->fed = i; /* the mark is not shown */
            if (i >= len) break;
            line_add(ti, i, 0, L_TEXT, st, sy.h);
            f->cur = nlines - 1, f->line_off = i, f->width = 0, f->last_space = -1, f->started = 1;
            q = text + i;
            cp = utf8_next(&q);
            blen = (int)(q - (text + i));
            if (blen < 1 || i + blen > len) break;
        }
        Style st = style_for(f->style, ti);
        int adv = glyph_get(st.f, st.px, cp)->adv;
        if (f->width + adv <= st.maxw || lines[f->cur].len == 0) {
            lines[f->cur].len += blen, f->width += adv;
            if (cp == ' ') f->last_space = i;
            i += blen, f->fed = i;
            continue;
        }
        if (st.wrap && cp == ' ') {
            f->cur = -1, f->width = 0, f->last_space = -1;
            i += blen, f->fed = i;
            continue;
        }
        if (st.wrap && f->last_space > f->line_off) {
            int ls = f->last_space, tail_start = ls + 1, tail_len = i - tail_start;
            lines[f->cur].len = ls - f->line_off;
            f->cur = -1, f->width = 0, f->last_space = -1;
            if (tail_len > 0) {
                line_add(ti, tail_start, tail_len, L_TEXT, f->style, st.h);
                f->cur = nlines - 1, f->line_off = tail_start;
                f->width = measure_run(text + tail_start, tail_len, st);
            }
            if (f->cur >= 0 && f->width + adv <= st.maxw) {
                lines[f->cur].len += blen, f->width += adv;
                if (cp == ' ') f->last_space = i;
                i += blen, f->fed = i;
                continue;
            }
            if (f->cur >= 0) f->cur = -1, f->width = 0, f->last_space = -1;
            line_add(ti, i, blen, L_TEXT, f->style, st.h);
            f->cur = nlines - 1, f->line_off = i, f->width = adv, f->last_space = cp == ' ' ? i : -1;
            i += blen, f->fed = i;
            continue;
        }
        f->cur = -1, f->width = 0, f->last_space = -1;
        line_add(ti, i, blen, L_TEXT, f->style, st.h);
        f->cur = nlines - 1, f->line_off = i, f->width = adv, f->last_space = cp == ' ' ? i : -1;
        i += blen, f->fed = i;
    }
    f->fed = len;
}
static void layout_turn_full(int ti) {
    int who = turns[ti].who;
    if (ti == 0) gap_add(26);
    else if (who == 0) gap_add(turns[ti - 1].who == 0 ? 28 : 70);
    else if (turns[ti - 1].who == 0) gap_add(66);
    else gap_add(24);
    if (who == 0) {
        if (turns[ti].len <= 0) return;
        gap_add(BUB_TOP);
        int first = nlines;
        Feed f = {ti, 0, 0, -1, -1, 0, -1, 0, 0};
        feed_turn(&f, ti, turns[ti].len);
        int last = nlines - 1;
        if (last >= first) {
            int top = lines[first].y - BUB_TOP;
            int bot = lines[last].y + lines[last].h + BUB_BOTTOM;
            if (bot > doc_h) gap_add(bot - doc_h);
            int bw = bubble_width(ti);
            bubble_add(ti, BUB_R - bw, top, bw, bot - top);
        }
    } else {
        Feed f = {ti, 0, 0, -1, -1, 0, -1, 0, 0};
        feed_turn(&f, ti, turns[ti].len);
    }
}
static void layout_all(void) {
    nlines = 0, doc_h = 0, nbubbles = 0, stream_feed_on = 0;
    for (int i = 0; i < nturns; i++) layout_turn_full(i);
}
static void model_clear(void) {
    for (int i = 0; i < nturns; i++) free(turns[i].p);
    free(turns), turns = 0, nturns = turn_cap = 0;
    nlines = 0, doc_h = 0, nbubbles = 0, stream_feed_on = 0, talk_dirty = 0;
}
static Turn *turn_new(int who) {
    if (nturns == turn_cap) {
        int nc = turn_cap ? turn_cap * 2 : 8;
        Turn *v = realloc(turns, (size_t)nc * sizeof *v);
        if (!v) return 0;
        turns = v, turn_cap = nc;
    }
    Turn *t = &turns[nturns++];
    memset(t, 0, sizeof *t), t->who = who;
    return t;
}
static int turn_append(Turn *t, const char *s, int len) { return text_clean_append(&t->p, &t->len, &t->cap, s, len); }
static void turns_from_msg(const jmsg *m) {
    model_clear();
    for (int i = 0; i < m->nturns; i++) {
        Turn *t = turn_new(m->turns[i].who == J_WHO_ME ? 0 : 1);
        if (!t) return;
        if (turn_append(t, m->turns[i].text.p, m->turns[i].text.n)) return;
    }
}

/* ---- the view of a talk -------------------------------------------------------------------------------------------- */

static int keys_open;
static char typed[TYPED_CAP];
static int cur, line_dirty;
static char say_text[400];
static double say_until;
static int say_on;
static int scroll, view_scroll, view_valid;

static int think_visible(void) { return answering && online() && nturns > 0 && !pending_new; }
static int think_extra(void) { return think_visible() ? THINK_EXTRA : 0; }
static int think_gap(void) { return nturns > 0 && turns[nturns - 1].who == 0 ? 82 : 48; }
static int talk_view_top(void) { return TALK_TOP; }
static int talk_view_bottom(void) { return keys_open ? entry_top() - TALK_LINE_H + 6 : H - AI_FIELD_H; }
static int talk_view_h(void) { return talk_view_bottom() - talk_view_top(); }
static int talk_max_scroll(void) {
    int m = doc_h + think_extra() + TALK_PAD - talk_view_h();
    return m < 0 ? 0 : m;
}
static int talk_at_bottom(void) { return scroll >= talk_max_scroll() - 2; }
static void talk_clamp_scroll(void) { scroll = clampi(scroll, 0, talk_max_scroll()); }
static int think_cy_doc(void) { return doc_h + think_gap(); }
static rect stop_rect_screen(void) {
    int cy = talk_view_top() + think_cy_doc() - scroll;
    return (rect){380, cy - 40, 180, 80};
}

/* Draw only inside rows top..bottom of the page, whatever the pen does. */
static void clip_begin(int top, int bottom) {
    if (top < 0) top = 0;
    if (bottom > H) bottom = H;
    pen_on(fb + (size_t)top * PITCH, PITCH, W, bottom - top);
    pen_zoom(1.f, 0.f, -(float)top);
}
static void clip_end(void) { pen_zoom(1.f, 0.f, 0.f); pen_on(fb, PITCH, W, H); }

static void draw_run(font *f, int px, int x, int y, const char *s, int n, unsigned char ink, int clip0, int clip1) {
    int base = y + font_ascent(f, px), pen = x;
    for (int i = 0; i < n;) {
        const char *q = s + i;
        int cp = utf8_next(&q);
        if (q > s + n) break;
        const glyph *g = glyph_get(f, px, cp);
        for (int j = 0; j < g->h; j++) {
            int yy = base + g->oy + j;
            if (yy < clip0 || yy >= clip1 || yy < 0 || yy >= H) continue;
            const unsigned char *src = g->bm + j * g->w;
            for (int k = 0; k < g->w; k++) {
                int xx = pen + g->ox + k, a = src[k];
                if (!a || xx < 0 || xx >= W) continue;
                unsigned char *row = fb + yy * PITCH;
                row[xx] = a == 255 ? ink : (unsigned char)(row[xx] + (ink - row[xx]) * a / 255);
            }
        }
        pen += g->adv, i = (int)(q - s);
    }
}
/* Plain letters on squared paper: clear the squares from the box first, so that no dot sits under a letter. */
static void paper_text(font *f, int px, int x, int y, const char *t, unsigned char ink) {
    if (hand_paper) {
        int w = text_width(f, px, t);
        hand_quiet++;
        fill(x - 6, y - 4, w + 12, px + 12, WHITE);
        hand_quiet--;
    }
    text(f, px, x, y, t, ink);
}
static void paper_text_center(font *f, int px, int cx, int y, const char *t, unsigned char ink) {
    paper_text(f, px, cx - text_width(f, px, t) / 2, y, t, ink);
}
/* Like hand_fit(), but keeps the three dots when even a shorter prefix only fits without them (hand_fit leaves them out). */
static void fit_hand(const char *t, float k, int room, char *out, int n) {
    if (n < 4) return;
    int full = (int)strlen(t), l = full > n - 4 ? n - 4 : full;
    snprintf(out, n, "%s", t);
    if (l == full && hand_width(out, k) <= room) return;
    while (l > 0) {
        while (l > 0 && ((unsigned char)t[l] & 0xC0) == 0x80) l--;
        int L = l;
        while (L > 0 && t[L - 1] == ' ') L--;
        if (L + 3 < n) {
            memcpy(out, t, (size_t)L);
            memcpy(out + L, "...", 4);
            if (hand_width(out, k) <= room) return;
        }
        l--;
    }
    memcpy(out, "...", 4);
}
static rect new_btn_rect(void) { return (rect){786, 40, 230, 78}; }
static rect new_btn_reach(void) { return (rect){746, 0, W - 746, HEADER_H + 16}; } /* thumbs land beside it: the whole corner counts (21 Dec 2026) */
static void draw_title_extras(void) {
    hand_button(new_btn_rect(), "New talk", 0);
    if (say_on && say_text[0]) {
        char fit[400];
        fill(140, 40, 330, 100, WHITE);
        fit_hand(say_text, 2.6f, 286, fit, sizeof fit);
        hand_write(fit, 152, 110, 2.6f, 0, 1);
    } else if (screen == SCR_TALK && !online() && !new_blank) {
        int w = text_width(&f_ui_bold, 28, "The Mac is not there");
        paper_text(&f_ui_bold, 28, 460 - w, 74, "The Mac is not there", 0x40);
    }
}
static void draw_header(void) {
    int y0 = hand_y0, y1 = hand_y1;
    hand_paper = 1, hand_y0 = hand_y1 = 0;
    fill(0, 0, W, HEADER_H, WHITE);
    hand_y0 = y0, hand_y1 = y1;
    hand_head("Sonnet", 1);
    draw_title_extras();
}
static void header_show(void) {
    draw_header();
    refresh(0, 0, W, HEADER_H, WF_GL16, 0, 0);
}
static void say_show(const char *p, int n) {
    if (n <= 0) { say_on = 0, say_text[0] = 0, say_until = 0; header_show(); return; }
    copy_z(say_text, sizeof say_text, p, n, 1);
    say_on = 1, say_until = now_ms() + SAY_MS;
    header_show();
}
/* Fixed pieces of a bubble's side, so that a clipped redraw (a finger's scroll) puts the same dots as the whole page. */
static void bubble_edge(float x0, float y0, float x1, float y1, float top, float bot, int seed) {
    float dx = x1 - x0, dy = y1 - y0, len = hypotf(dx, dy);
    int n = len > 0 ? (int)ceilf(len / 170.f) : 1;
    for (int k = 0; k < n; k++) {
        float t0 = (float)k / n, t1 = (float)(k + 1) / n;
        float ax = x0 + dx * t0, ay = y0 + dy * t0, bx = x0 + dx * t1, by = y0 + dy * t1;
        if (ay < top - 8 && by < top - 8) continue;
        if (ay > bot + 8 && by > bot + 8) continue;
        pen_seed((unsigned)(seed * 131 + k * 17 + 7));
        pen_line(PEN_P({ax, ay}, {bx, by}), 5, 1.3f, 1);
    }
}
static void bubble_draw(Bubble *b, int vt, int ct, int cb, int sc) {
    float y = (float)(vt + b->y - sc);
    if (y > cb || y + b->h + 30 < ct) return;
    float x = (float)b->x, w = (float)b->w, h = (float)b->h, r = x + w;
    float t = (float)ct, bo = (float)(cb - 1);
    clip_begin(ct, cb);
    bubble_edge(x, y + 4.f, r - 4.f, y, t, bo, 91);
    bubble_edge(r - 4.f, y, r, y + h - 4.f, t, bo, 92);
    bubble_edge(r, y + h - 4.f, r - 18.f, y + h - 2.f, t, bo, 93);
    bubble_edge(r - 18.f, y + h - 2.f, r - 2.f, y + h + 28.f, t, bo, 94);
    bubble_edge(r - 2.f, y + h + 28.f, r - 58.f, y + h - 1.f, t, bo, 95);
    bubble_edge(r - 58.f, y + h - 1.f, x + 2.f, y + h, t, bo, 96);
    bubble_edge(x + 2.f, y + h, x, y + 4.f, t, bo, 97);
    clip_end();
}
static void think_draw(int vt, int ct, int cb) {
    int cy = vt + think_cy_doc() - scroll, base = cy + 12;
    rect r = {380, cy - 40, 180, 80};
    char fit[32];
    clip_begin(ct, cb);
    for (int i = 0; i < 3; i++) pen_disc(70 + i * 34, (float)cy, 8, 1);
    pen_seed(87);
    pen_write("thinking", 190, (float)base, 2.f, 0, 0, 1);
    fit_hand("Stop", 2.1f, r.w - 20, fit, sizeof fit);
    pen_seed(88);
    pen_shape(PEN_P({r.x + 3.f, r.y + 3.f}, {r.x + r.w - 3.f, r.y + 3.f}, {r.x + r.w - 3.f, r.y + r.h - 3.f},
                    {r.x + 3.f, r.y + r.h - 3.f}), 5, 0);
    pen_seed(89);
    pen_write(fit, r.x + r.w / 2, r.y + r.h / 2 + 14.f, 2.1f, 1, 0, 1);
    clip_end();
}
/* What the empty new-talk page says: a quiet line while the link or the id is on its way. */
enum { NSW_NONE, NSW_CONNECTING, NSW_NOT_THERE, NSW_STARTING };
static int new_status_kind(double now) {
    if (screen != SCR_TALK || !new_blank || nturns > 0) return NSW_NONE;
    if (online()) { new_offline_since = 0; return pending_new ? NSW_STARTING : NSW_NONE; }
    if (new_offline_since <= 0) new_offline_since = now;
    return now - new_offline_since >= 20000.0 ? NSW_NOT_THERE : NSW_CONNECTING;
}
static const char *new_status_msg(int kind) {
    return kind == NSW_CONNECTING ? "Connecting to the Mac ..." : kind == NSW_NOT_THERE ? "The Mac is not there. I keep trying."
         : kind == NSW_STARTING ? "Starting a new talk..." : "";
}
/* Draws rows ct..cb-1 of the view; vt is row 0 of the view. */
/* The talk is pure black and white, as Web's pages are: the fast mode cannot show the grey edges of letters and leaves ghosts of them
 * (his, 21 Dec 2026: "a lot of ghosting"). */
#define TALK_CUT 235 /* darker than this becomes black: 160 made the letters too thin ("too light", his, 21 Dec 2026) */
static void talk_ink(int top, int bottom) {
    for (int y = top; y < bottom; y++) {
        unsigned char *p = fb + (size_t)y * PITCH;
        for (int x = 0; x < W; x++) if (p[x] && p[x] != 255) p[x] = p[x] < TALK_CUT ? 0 : 255;
    }
}
static void talk_draw_view_range(int vt, int ct, int cb) {
    if (ct < vt) ct = vt;
    int bottom = talk_view_bottom();
    if (cb > bottom) cb = bottom;
    if (cb <= ct) return;
    fill(0, ct, W, cb - ct, WHITE);
    if (nturns == 0) {
        int kind = new_status_kind(now_ms());
        status_shown_kind = kind;
        const char *msg = new_status_msg(kind);
        if (msg[0] && cb - ct == bottom - vt) text_center(&f_ui, 32, W / 2, vt + 70, msg, 0x40);
        return;
    }
    for (int i = 0; i < nbubbles; i++) bubble_draw(&bubbles[i], vt, ct, cb, scroll);
    for (int i = 0; i < nlines; i++) {
        TLine *l = &lines[i];
        int y = l->y - scroll;
        if (y + l->h <= ct - vt || y >= cb - vt) continue;
        if (l->kind == L_RULE) continue;
        if (l->kind != L_TEXT || l->len <= 0 || l->turn < 0 || l->turn >= nturns) continue;
        Style st = style_for(l->style, l->turn);
        Turn *t = &turns[l->turn];
        if (l->off + l->len > t->len) continue;
        int gy = vt + y + (l->h - st.px) / 2 - 2;
        draw_run(st.f, st.px, st.x, gy, t->p + l->off, l->len, BLACK, ct, cb);
    }
    if (think_visible()) think_draw(vt, ct, cb);
    talk_ink(ct, cb);
}
static void talk_draw_view(void) {
    int top = talk_view_top(), bottom = talk_view_bottom();
    talk_draw_view_range(top, top, bottom);
    view_scroll = scroll, view_valid = 1;
}
/* A finger moved the talk: shift what is on the screen and draw only the newly uncovered rows. */
static void talk_draw_view_sync(void) {
    int top = talk_view_top(), bottom = talk_view_bottom(), h = bottom - top;
    if (!view_valid) { talk_draw_view(); return; }
    if (view_scroll == scroll) return;
    int d = scroll - view_scroll;
    if (d >= h || d <= -h) { talk_draw_view(); return; }
    if (d > 0) {
        memmove(fb + (size_t)top * PITCH, fb + (size_t)(top + d) * PITCH, (size_t)(h - d) * PITCH);
        talk_draw_view_range(top, bottom - d, bottom);
    } else {
        int e = -d;
        memmove(fb + (size_t)(top + e) * PITCH, fb + (size_t)top * PITCH, (size_t)(h - e) * PITCH);
        talk_draw_view_range(top, top, top + e);
    }
    view_scroll = scroll;
}
static int field_box_y(void) { return keys_open ? entry_top() - TALK_LINE_H + 8 : H - AI_FIELD_H; }
static rect field_box_rect(void) { return (rect){FIELD_BOX_X, field_box_y(), FIELD_BOX_W, FIELD_BOX_H}; }
static rect send_rect(void) { int y = field_box_y(); return (rect){940, y, 116, 80}; }
static void plane_draw(int y) { hand_on(), hand_put(&big_ToMac, 996, y + 38); }
static void field_text_draw(rect r, int editing) {
    int px = 32, pad = 32, ty = r.y + (r.h - px) / 2 - 2;
    if (!editing) {
        char vis[600];
        copy_z(vis, sizeof vis, typed, -1, 1);
        const char *p = vis;
        int room = r.w - 2 * pad;
        while (*p && text_width(&f_ui, px, p) > room) { p++; while ((*p & 0xC0) == 0x80) p++; }
        if (typed[0]) text(&f_ui, px, r.x + pad, ty, p, BLACK);
        else text(&f_ui, px, r.x + pad, ty, "Type a question", 0x40);
        return;
    }
    static char *vis;
    static size_t vis_cap;
    int len = (int)strlen(typed);
    if ((size_t)len + 1 > vis_cap) {
        char *p = realloc(vis, (size_t)len + 1);
        if (!p) return;
        vis = p, vis_cap = (size_t)len + 1;
    }
    memcpy(vis, typed, (size_t)len + 1);
    int n = len, at = clampi(cur, 0, len), room = r.w - 2 * pad - 8;
    const char *from = vis;
    char keep = vis[at];
    vis[at] = 0;
    int w = text_width(&f_ui, px, vis);
    vis[at] = keep;
    int most = at < n && text_width(&f_ui, px, vis) > room ? room * 3 / 4 : room;
    while (w > most && *from) w -= glyph_get(&f_ui, px, utf8_next(&from))->adv;
    for (int end = text_width(&f_ui, px, from); n > at && end > room;) {
        do n--; while (n > 0 && (vis[n] & 0xC0) == 0x80);
        end -= text_width(&f_ui, px, vis + n), vis[n] = 0;
    }
    kbd_ink(&f_ui, px, r.x + pad, ty, from, BLACK, 0);
    fill(r.x + pad + w, r.y + 18, 4, r.h - 36, BLACK);
}
static void draw_field(void) {
    int y = H - AI_FIELD_H;
    fill(0, y, W, AI_FIELD_H, WHITE);
    rect r = field_box_rect();
    hand_on();
    hand_box(r.x, r.y, r.w, r.h, 5, 0);
    field_text_draw(r, 0);
    plane_draw(r.y);
}
static void line_rect_get(rect *r) { *r = field_box_rect(); }
static void line_box_draw(void) {
    rect r;
    line_rect_get(&r);
    hand_on();
    hand_box(r.x, r.y, r.w, r.h, 5, 0);
    field_text_draw(r, 1);
    plane_draw(r.y);
}
static void kb_zone_top_get(int *top) { *top = entry_top() - TALK_LINE_H; }
static void talk_page_draw(void) {
    hand_page("Sonnet");
    hand_plain(HEADER_H + 6, H);
    fill(0, HEADER_H + 6, W, H - HEADER_H - 6, WHITE);
    draw_title_extras();
    talk_draw_view();
    if (keys_open) { line_box_draw(); entry_draw(); }
    else draw_field();
}
static void talk_page_show(int wf, int full) {
    talk_page_draw();
    refresh(0, 0, W, H, wf, full, 0);
}
static void talk_show_view(int wf, int full) {
    talk_draw_view();
    refresh(0, TALK_TOP, W, talk_view_h(), wf, full, 0);
}
static void talk_show_field(void) {
    if (keys_open) {
        rect r;
        line_rect_get(&r);
        line_box_draw();
        refresh(r.x, r.y, r.w, r.h, WF_A2, 0, 0);
    } else {
        draw_field();
        refresh(0, H - AI_FIELD_H, W, AI_FIELD_H, WF_A2, 0, 0);
    }
}
static void line_show(void) {
    if (!keys_open) return;
    rect r;
    line_rect_get(&r);
    line_box_draw();
    refresh(r.x, r.y, r.w, r.h, WF_A2, 0, 0);
    line_dirty = 0;
}
static void keys_open_at_field(void) {
    if (keys_open || screen != SCR_TALK || !(online() || new_blank) || answering) return;
    int bottom = talk_at_bottom();
    keys_open = 1, kb_shift = kb_sym = 0, kb_enter_label = "enter", cur = (int)strlen(typed), line_dirty = 0;
    press_forget(), entry_open(QUICK_TEXT, SUG_PROSE, typed, sizeof typed, cur);
    if (bottom) scroll = talk_max_scroll(); else talk_clamp_scroll();
    talk_page_draw();
    refresh(0, 0, W, KB_TOP - 22, WF_GC16, 0, 0);
    kb_refresh();
}
static void keys_close_ex(int to_bottom) {
    if (!keys_open) return;
    int bottom = to_bottom || talk_at_bottom();
    keys_open = 0, entry_close(), press_forget();
    cur = (int)strlen(typed);
    if (bottom) scroll = talk_max_scroll(); else talk_clamp_scroll();
    talk_page_draw();
    refresh(0, 0, W, H, WF_GC16, 1, 0);
}
/* ---- pieces while an answer comes --------------------------------------------------------------------------------- */

static char *stream_buf;
static int stream_n, stream_cap;
static double last_stream_draw, stream_due;
static int done_pending, done_ok;
static char *done_why;

/* A talk message can leave the last answer cut off; the next piece goes on where its last line stood. */
static void resume_stream_feed(int ti) {
    Turn *t = &turns[ti];
    int len = t->len;
    Feed f = {ti, len, len, -1, -1, len, -1, 0, 0};
    int rs = len;
    while (rs > 0 && t->p[rs - 1] != '\n') rs--;
    f.raw_start = rs;
    if (len > rs) {
        int li = -1;
        for (int i = nlines - 1; i >= 0; i--)
            if (lines[i].turn == ti && lines[i].kind == L_TEXT) { li = i; break; }
        if (li >= 0 && lines[li].off >= rs) {
            f.cur = li, f.line_off = lines[li].off, f.style = lines[li].style, f.started = 1;
            f.width = measure_run(t->p + f.line_off, len - f.line_off, style_for(f.style, ti));
            for (int k = len - 1; k >= f.line_off; k--) if (t->p[k] == ' ') { f.last_space = k; break; }
        }
    }
    stream_feed = f, stream_feed_on = 1;
}
static Turn *ensure_ai_turn(void) {
    if (nturns > 0 && turns[nturns - 1].who == 1) {
        if (!stream_feed_on || stream_feed.ti != nturns - 1) resume_stream_feed(nturns - 1);
        return &turns[nturns - 1];
    }
    stream_feed_on = 0;
    Turn *t = turn_new(1);
    if (!t) return 0;
    layout_turn_full(nturns - 1);
    stream_feed = (Feed){nturns - 1, 0, 0, -1, -1, 0, -1, 0, 0};
    stream_feed_on = 1;
    return t;
}
static int apply_stream_text(void) {
    if (stream_n <= 0) return 0;
    Turn *ai = ensure_ai_turn();
    if (!ai) { stream_n = 0; return 0; }
    int old = ai->len;
    if (turn_append(ai, stream_buf, stream_n)) { stream_n = 0; return 0; }
    if (stream_feed_on && stream_feed.ti == nturns - 1) {
        stream_feed.fed = old;
        feed_turn(&stream_feed, nturns - 1, ai->len);
    }
    stream_n = 0;
    return 1;
}
static void stream_schedule(double now) {
    if (stream_due == 0) {
        double due = now;
        if (last_stream_draw > 0 && now < last_stream_draw + STREAM_MS) due = last_stream_draw + STREAM_MS;
        stream_due = due;
    }
}
static void stream_clear(void) {
    free(stream_buf), stream_buf = 0, stream_n = stream_cap = 0;
    stream_due = 0, last_stream_draw = 0, done_pending = 0;
    free(done_why), done_why = 0;
}
static void stream_piece_add(const char *p, int n) {
    if (n <= 0) return;
    if (stream_n + n > stream_cap) {
        int nc = stream_cap ? stream_cap * 2 : 256;
        while (nc < stream_n + n) nc *= 2;
        char *v = realloc(stream_buf, (size_t)nc);
        if (!v) return;
        stream_buf = v, stream_cap = nc;
    }
    memcpy(stream_buf + stream_n, p, (size_t)n), stream_n += n;
}
static void finish_done(void) {
    if (!done_pending) return;
    answering = 0, stopping = 0;
    if (!done_ok && done_why && done_why[0]) {
        stream_feed_on = 0;
        Turn *t = turn_new(2);
        if (t) {
            if (turn_append(t, done_why, (int)strlen(done_why)) == 0) layout_turn_full(nturns - 1);
        }
    }
    done_pending = 0, free(done_why), done_why = 0;
    save_talk();
}
static void stream_flush_now(double now) {
    int was_bottom = talk_at_bottom();
    int finished = done_pending;
    apply_stream_text();
    if (done_pending) finish_done();
    if (was_bottom) scroll = talk_max_scroll(); else talk_clamp_scroll();
    talk_draw_view();
    if (finished) {
        int bottom = H;
        if (keys_open) { rect r; line_rect_get(&r); line_box_draw(); bottom = r.y + r.h; }
        else draw_field();
        /* One refresh shows the last piece and the field back to normal. */
        refresh(0, TALK_TOP, W, bottom - TALK_TOP, WF_A2, 0, 0);
    } else {
        refresh(0, TALK_TOP, W, talk_view_h(), WF_A2, 0, 0);
    }
    last_stream_draw = now, stream_due = 0;
    if (stream_n > 0) stream_schedule(now);
    if (finished) save_talk();
}
static void stop_tap(void) {
    if (!online() || !answering) return;
    net_do("stop", 0, 0);
    stopping = 1, answering = 0, stream_due = 0;
    int was_bottom = talk_at_bottom();
    apply_stream_text();
    if (was_bottom) scroll = talk_max_scroll(); else talk_clamp_scroll();
    save_talk();
    talk_draw_view();
    if (keys_open) {
        rect r;
        line_rect_get(&r);
        line_box_draw();
        refresh(r.x, r.y, r.w, r.h, WF_A2, 0, 0);
    } else {
        draw_field();
        refresh(0, H - AI_FIELD_H, W, AI_FIELD_H, WF_A2, 0, 0);
    }
    refresh(0, TALK_TOP, W, talk_view_h(), WF_A2, 0, 0);
    last_stream_draw = now_ms();
}

/* ---- asking -------------------------------------------------------------------------------------------------------- */

static void talks_update_title(const char *id, const char *title) {
    for (int i = 0; i < ntalks; i++)
        if (!strcmp(talks[i].id, id)) {
            char *v = dup_clean_z(title, -1, 1);
            if (v) free(talks[i].title), talks[i].title = v;
            return;
        }
}
static void title_from_question(const char *q) {
    if (talk_title[0] && strcmp(talk_title, "New talk")) return;
    int n = 0, i = 0;
    while (q[i] && n < 60) {
        if ((q[i] & 0xC0) != 0x80) n++;
        i++;
    }
    char t[TITLES];
    copy_z(t, sizeof t, q, i, 1);
    if (!t[0]) return;
    copy_z(talk_title, sizeof talk_title, t, -1, 1);
    if (talk_id[0]) talks_update_title(talk_id, talk_title);
}
static void send_question(void) {
    if (screen != SCR_TALK || answering) return;
    char *s = typed, *end = s + strlen(s);
    while (*s == ' ' || *s == '\n' || *s == '\r') s++;
    while (end > s && (end[-1] == ' ' || end[-1] == '\n' || end[-1] == '\r')) end--;
    char q[TYPED_CAP];
    int qn = (int)(end - s);
    if (qn <= 0) { if (new_blank) pending_send = 0; return; }
    if (qn >= (int)sizeof q) qn = sizeof q - 1;
    memcpy(q, s, (size_t)qn), q[qn] = 0;
    if (utf8_chars(q) > 8000) { say_show("Too long", (int)strlen("Too long")); return; }
    if (!online() || !talk_ready || !talk_id[0] || pending_new) {
        if (!new_blank) return;
        pending_send = 1; /* goes out by itself when the link and the id are here */
        if (online()) say_show("Still starting the talk", (int)strlen("Still starting the talk"));
        return;
    }
    int was_bottom = talk_at_bottom();
    stream_feed_on = 0;
    if (done_pending) { done_pending = 0, free(done_why), done_why = 0; }
    Turn *me = turn_new(0);
    if (!me) return;
    if (turn_append(me, q, qn)) return;
    layout_turn_full(nturns - 1);
    title_from_question(q);
    talk_dirty = 1;
    save_talk();
    net_do("ask", talk_id, q);
    answering = 1, stopping = 0;
    new_blank = 0, pending_send = 0, new_offline_since = 0;
    typed[0] = 0, cur = 0;
    if (keys_open) keys_close_ex(was_bottom);
    else {
        if (was_bottom) scroll = talk_max_scroll(); else talk_clamp_scroll();
        talk_page_show(WF_A2, 0);
    }
}
/* ---- saved talks: /mnt/us/linux/ai/ID.txt ------------------------------------------------------------------------- */

static void safe_name(const char *id, char *out, int cap) {
    static const char hex[] = "0123456789ABCDEF";
    int n = 0;
    if (!id[0]) id = "none";
    for (int i = 0; id[i] && n + 4 < cap; i++) {
        unsigned char c = (unsigned char)id[i];
        int bad = c < 0x20 || c == 0x7F || strchr("/\\:?*\"<>|%", c) != 0;
        if (!bad) out[n++] = (char)c;
        else out[n++] = '%', out[n++] = hex[c >> 4], out[n++] = hex[c & 15];
    }
    out[n] = 0;
}
static void talk_path(const char *id, char *path, int cap) {
    char name[300];
    safe_name(id, name, sizeof name);
    snprintf(path, cap, AI_DIR "/%s.txt", name);
}
static void fwrite_json_str(FILE *f, const char *s, int len) {
    for (int i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '"' || c == '\\') fputc('\\', f), fputc(c, f);
        else if (c == '\b') fputs("\\b", f);
        else if (c == '\f') fputs("\\f", f);
        else if (c == '\n') fputs("\\n", f);
        else if (c == '\r') fputs("\\r", f);
        else if (c == '\t') fputs("\\t", f);
        else if (c < 0x20) fprintf(f, "\\u%04x", c);
        else fputc(c, f);
    }
}
struct Item { char name[256]; long long mtime; };
static int cmp_mtime(const void *a, const void *b) {
    const struct Item *x = a, *y = b;
    if (x->mtime < y->mtime) return 1;
    if (x->mtime > y->mtime) return -1;
    return strcmp(x->name, y->name);
}
static int parse_saved(const char *path, jmsg *m);
static void prune_saved(void) {
    DIR *d = opendir(AI_DIR);
    if (!d) return;
    struct Item items[400];
    int n = 0;
    struct dirent *de;
    while ((de = readdir(d))) {
        int l = (int)strlen(de->d_name);
        if (l < 5 || strcmp(de->d_name + l - 4, ".txt")) continue;
        char path[600];
        snprintf(path, sizeof path, AI_DIR "/%s", de->d_name);
        struct stat st;
        if (stat(path, &st) || !S_ISREG(st.st_mode)) continue;
        if (n < (int)(sizeof items / sizeof *items)) {
            jmsg m;
            if (!parse_saved(path, &m)) continue;
            char id[IDs], name[300], fname[320];
            copy_z(id, sizeof id, m.id.p, m.id.n, 0);
            jmsg_free(&m);
            if (removed(id)) continue;
            safe_name(id, name, sizeof name);
            snprintf(fname, sizeof fname, "%s.txt", name);
            if (strcmp(fname, de->d_name)) continue;
            snprintf(items[n].name, sizeof items[n].name, "%s", de->d_name);
            items[n].mtime = (long long)st.st_mtime, n++;
        }
    }
    closedir(d);
    if (n > 50) {
        qsort(items, (size_t)n, sizeof *items, cmp_mtime);
        for (int i = 50; i < n; i++) {
            char path[600];
            snprintf(path, sizeof path, AI_DIR "/%s", items[i].name);
            unlink(path);
        }
    }
}
static double last_prune;
static void save_talk(void) {
    if (!talk_dirty || !talk_id[0] || nturns == 0) return;
    int real = 0;
    for (int i = 0; i < nturns; i++) if (turns[i].who == 0 || turns[i].who == 1) real = 1;
    if (!real) return;
    mkdir("/mnt/us/linux", 0755), mkdir(AI_DIR, 0755);
    char path[600], tmp[620];
    talk_path(talk_id, path, sizeof path);
    snprintf(tmp, sizeof tmp, "%s.new", path);
    FILE *f = fopen(tmp, "wb");
    if (!f) return;
    fputs("{\"is\":\"talk\",\"id\":\"", f);
    fwrite_json_str(f, talk_id, (int)strlen(talk_id));
    fputs("\",\"title\":\"", f);
    fwrite_json_str(f, talk_title, (int)strlen(talk_title));
    fputs("\",\"turns\":[", f);
    int first = 1;
    for (int i = 0; i < nturns; i++) {
        if (turns[i].who != 0 && turns[i].who != 1) continue;
        if (!first) fputc(',', f);
        first = 0;
        fputs("{\"who\":\"", f), fputs(turns[i].who == 0 ? "me" : "ai", f), fputs("\",\"text\":\"", f);
        fwrite_json_str(f, turns[i].p ? turns[i].p : "", turns[i].len);
        fputs("\"}", f);
    }
    fputs("],\"more\":false}\n", f);
    if (fflush(f)) { fclose(f); remove(tmp); return; }
    long sz = ftell(f);
    if (sz < 0 || sz > TALK_MAX) { fclose(f); remove(tmp); say_show("Too big to save", 15); return; }
    int bad = fsync(fileno(f));
    if (fclose(f) || bad || rename(tmp, path)) { remove(tmp); return; }
    talk_dirty = 0;
    int dfd = open(AI_DIR, O_RDONLY);
    if (dfd >= 0) { fsync(dfd); close(dfd); }
    double now = now_ms();
    if (!last_prune || now - last_prune >= 60000) { prune_saved(); last_prune = now; }
}
/* One id per line. Keep the saved text until a Mac list omits the id. */
#define REMOVED AI_DIR "/removed"
static void load_removed(void) {
    FILE *f = fopen(REMOVED, "rb");
    if (!f) return;
    char line[IDs + 1];
    while (nremove_wait < MAX_TALKS && fgets(line, sizeof line, f)) {
        size_t n = strlen(line);
        if (n < 2 || line[n - 1] != '\n') continue;
        line[n - 1] = 0;
        if (!removed(line)) memcpy(remove_wait[nremove_wait++], line, n);
    }
    fclose(f);
}
static int save_removed(void) {
    if (!nremove_wait) return !unlink(REMOVED) || errno == ENOENT;
    mkdir("/mnt/us/linux", 0755), mkdir(AI_DIR, 0755);
    FILE *f = fopen(REMOVED ".new", "wb");
    if (!f) return 0;
    for (int i = 0; i < nremove_wait; i++) fprintf(f, "%s\n", remove_wait[i]);
    int bad = ferror(f) || fflush(f) || fsync(fileno(f));
    if (fclose(f) || bad || rename(REMOVED ".new", REMOVED)) {
        remove(REMOVED ".new");
        return 0;
    }
    int dfd = open(AI_DIR, O_RDONLY);
    if (dfd >= 0) { fsync(dfd); close(dfd); }
    return 1;
}
static int request_remove(const char *id) {
    if (nremove_wait < MAX_TALKS) {
        copy_z(remove_wait[nremove_wait++], IDs, id, -1, 1);
        if (save_removed()) {
            net_do("remove", id, 0);
            net_do("list", 0, 0); /* remove itself has no reply */
            return 1;
        }
        nremove_wait--;
    }
    say_show("Cannot remove", 13);
    return 0;
}
static void confirm_removed(const jmsg *m) {
    int old = nremove_wait;
    for (int i = 0; i < nremove_wait;) {
        int j = 0;
        while (j < m->ntalks && strcmp(m->talks[j].id.p, remove_wait[i])) j++;
        if (j < m->ntalks) { i++; continue; }
        char path[600];
        talk_path(remove_wait[i], path, sizeof path);
        if (unlink(path) && errno != ENOENT) { i++; continue; }
        nremove_wait--;
        if (i != nremove_wait) strcpy(remove_wait[i], remove_wait[nremove_wait]);
    }
    if (old != nremove_wait) save_removed();
}
static int read_whole(const char *path, char **out, int *len) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    if (fseek(f, 0, SEEK_END)) { fclose(f); return 0; }
    long sz = ftell(f);
    if (sz < 0 || sz > TALK_MAX) { fclose(f); return 0; }
    rewind(f);
    char *b = malloc((size_t)sz + 1);
    if (!b) { fclose(f); return 0; }
    if (fread(b, 1, (size_t)sz, f) != (size_t)sz) { free(b); fclose(f); return 0; }
    fclose(f);
    b[sz] = 0;
    *out = b, *len = (int)sz;
    return 1;
}
static int parse_saved(const char *path, jmsg *m) {
    char *b = 0;
    int n = 0;
    if (!read_whole(path, &b, &n)) return 0;
    int r = j_parse_msg(b, n, m);
    free(b);
    if (r || m->kind != J_MSG_TALK) { if (!r) jmsg_free(m); return 0; }
    return 1;
}
static int parse_saved_header(const char *path, char **id_out, char **title_out) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    char buf[32768], *id = 0, *title = 0;
    int n = (int)fread(buf, 1, sizeof buf - 1, f);
    fclose(f);
    jp p = {(const unsigned char *)buf, n, 0};
    j_ws(&p);
    if (p.i >= p.n || p.s[p.i++] != '{') return 0;
    int is_talk = 0, first = 1;
    while (p.i < p.n) {
        j_ws(&p);
        if (p.i >= p.n) break;
        if (!first) {
            if (p.s[p.i] == '}') break;
            if (p.s[p.i] != ',') break;
            p.i++, j_ws(&p);
        }
        first = 0;
        if (p.i >= p.n) break;
        jstr key = {0};
        if (j_string(&p, &key)) break;
        j_ws(&p);
        if (p.i >= p.n || p.s[p.i] != ':') { jstr_free(&key); break; }
        p.i++, j_ws(&p);
        if (key.p && (!strcmp(key.p, "is") || !strcmp(key.p, "id") || !strcmp(key.p, "title"))) {
            jstr val = {0};
            if (j_string(&p, &val)) { jstr_free(&key); break; }
            if (!strcmp(key.p, "is")) {
                if (val.n == 4 && !memcmp(val.p, "talk", 4)) is_talk = 1;
                jstr_free(&val);
            } else if (!strcmp(key.p, "id")) {
                free(id), id = dup_clean_z(val.p, val.n, 1), jstr_free(&val);
                if (!id) { jstr_free(&key); break; }
            } else {
                free(title), title = dup_clean_z(val.p, val.n, 1), jstr_free(&val);
                if (!title) { jstr_free(&key); break; }
            }
            jstr_free(&key);
            if (is_talk && id && title) { *id_out = id, *title_out = title; return 1; }
            continue;
        }
        jstr_free(&key);
        if (j_skip(&p, 0)) break;
    }
    free(id), free(title);
    return 0;
}
static int load_saved_into_model(const char *id) {
    char path[600];
    talk_path(id, path, sizeof path);
    jmsg m;
    if (!parse_saved(path, &m)) return 0;
    char nid[IDs], ntitle[TITLES];
    copy_z(nid, sizeof nid, m.id.p, m.id.n, 1);
    copy_z(ntitle, sizeof ntitle, m.title.p, m.title.n, 1);
    stream_clear();
    answering = 0, stopping = 0, talk_ready = 1, pending_new = 0;
    copy_z(talk_id, sizeof talk_id, nid, -1, 1);
    copy_z(talk_title, sizeof talk_title, ntitle, -1, 1);
    turns_from_msg(&m);
    jmsg_free(&m);
    layout_all();
    scroll = talk_max_scroll();
    return 1;
}
static int load_saved_list(void) {
    static TalkItem tmp[400];
    int n = 0;
    DIR *d = opendir(AI_DIR);
    if (d) {
        struct dirent *de;
        while ((de = readdir(d))) {
            int l = (int)strlen(de->d_name);
            if (l < 5 || strcmp(de->d_name + l - 4, ".txt")) continue;
            char path[600];
            snprintf(path, sizeof path, AI_DIR "/%s", de->d_name);
            struct stat st;
            if (stat(path, &st) || !S_ISREG(st.st_mode)) continue;
            char *sid = 0, *stitle = 0;
            if (!parse_saved_header(path, &sid, &stitle)) continue;
            if (!removed(sid) && n < (int)(sizeof tmp / sizeof *tmp)) {
                tmp[n].id = sid;
                tmp[n].title = stitle;
                tmp[n].when = (long long)st.st_mtime;
                n++;
            } else free(sid), free(stitle);
        }
        closedir(d);
    }
    for (int i = 1; i < n; i++) {
        int j = i;
        while (j > 0 && tmp[j].when > tmp[j - 1].when) {
            char *ti = tmp[j].id, *tt = tmp[j].title;
            long long tw = tmp[j].when;
            tmp[j].id = tmp[j - 1].id, tmp[j].title = tmp[j - 1].title, tmp[j].when = tmp[j - 1].when;
            tmp[j - 1].id = ti, tmp[j - 1].title = tt, tmp[j - 1].when = tw;
            j--;
        }
    }
    for (int i = 50; i < n; i++) free(tmp[i].id), free(tmp[i].title);
    return talks_replace(tmp, n > 50 ? 50 : n);
}

/* ---- the list of talks --------------------------------------------------------------------------------------------- */

static list talk_list;
static int hold_armed, hold_long, hold_i, list_down_new;
static double hold_t0;
static rect del_btn;
static int del_row = -1, del_down;
static double del_until;

static rect list_row_rect(int y) { return (rect){0, y, W, LIST_ROW_H - 2}; }
typedef struct { char title[1200], day[64]; } RowText;
static void row_text(TalkItem *it, int i, RowText *r) {
    const char *title = it->title[0] ? it->title : "New talk";
    int right = i == del_row ? del_btn.x : W - MARGIN;
    char clean[1200];
    copy_z(clean, sizeof clean, title, -1, 1);
    text_fit(&f_ui_bold, 36, clean, right - MARGIN - 30, r->title, sizeof r->title);
    r->day[0] = 0;
    if (it->when > 0) {
        time_t t = (time_t)it->when;
        struct tm *tm = localtime(&t);
        if (tm) strftime(r->day, sizeof r->day, "%-d %b %Y", tm);
    }
}
/* The count sets the scroll bar. Within the window only the fitted titles and days are printed. */
static int visible_change(TalkItem *next, int n) {
    /* A pushed list must never move an armed button to a different talk. */
    int target = del_row >= 0 ? del_row : hold_armed ? hold_i : -1;
    if (target >= 0 && (target >= n || strcmp(talks[target].id, next[target].id))) {
        del_row = -1, del_until = 0, talk_list.on = hold_armed = 0;
        press_forget();
        return 1;
    }
    if (n != ntalks) return 1;
    for (int i = talk_list.off / LIST_ROW_H; i < n && list_row(&talk_list, i) < LIST_BOTTOM; i++) {
        if (talks[i].when == next[i].when && !strcmp(talks[i].title, next[i].title)) continue;
        RowText a, b;
        row_text(&talks[i], i, &a), row_text(&next[i], i, &b);
        if (strcmp(a.title, b.title) || strcmp(a.day, b.day)) return 1;
    }
    return 0;
}
static void del_draw(void) {
    pill(del_btn, del_until ? "Sure?" : "Delete", del_until != 0);
}
static void row_contents(int i, int y) {
    RowText r;
    row_text(&talks[i], i, &r);
    paper_text(&f_ui_bold, 36, MARGIN, y + 18, r.title, BLACK);
    if (r.day[0]) paper_text(&f_ui, 28, MARGIN, y + 72, r.day, 0x40);
    if (i == del_row) del_draw();
}
static void list_draw_row(void *what, int i, int y) {
    (void)what;
    if (i < 0 || i >= ntalks) return;
    row_contents(i, y);
    if (i + 1 < ntalks) hand_rule(MARGIN, W - MARGIN, y + LIST_ROW_H - 4, 2.6f);
}
static void list_init(void) {
    memset(&talk_list, 0, sizeof talk_list);
    talk_list.top = LIST_TOP, talk_list.bottom = LIST_BOTTOM, talk_list.row_h = LIST_ROW_H;
    talk_list.draw = list_draw_row;
}
static void list_draw_rows(void) {
    list_draw(&talk_list);
    if (ntalks == 0) paper_text_center(&f_ui_bold, 36, W / 2, LIST_TOP + 120, "No saved talks.", 0x40);
}
static void list_page_show(int wf, int full) {
    hand_page("Sonnet");
    draw_title_extras();
    list_draw_rows();
    refresh(0, 0, W, H, wf, full, 0);
}
static void list_after_change(void) {
    talk_list.n = ntalks;
    int off = talk_list.off;
    list_to(&talk_list, off);
    if (off != talk_list.off) del_row = -1, del_until = 0;
}
static void list_refresh(void) {
    if (pressed.px && pressed_r.y >= LIST_TOP) press_forget();
    list_draw_rows();
    refresh(0, LIST_TOP, W, LIST_BOTTOM - LIST_TOP, WF_GL16, 0, 0);
}

/* ---- pages: opening, leaving --------------------------------------------------------------------------------------- */

static void chat_keyboard_off(void) {
    if (keys_open) keys_open = 0, entry_close();
    press_forget();
}
static void open_remote_talk(const char *id) {
    if (!online()) return;
    char want_id[IDs], want_title[TITLES] = "";
    copy_z(want_id, sizeof want_id, id, -1, 1);
    for (int i = 0; i < ntalks; i++)
        if (!strcmp(talks[i].id, want_id)) { copy_z(want_title, sizeof want_title, talks[i].title, -1, 1); break; }
    stream_clear();
    model_clear();
    chat_keyboard_off();
    talk_still();
    if (!load_saved_into_model(want_id)) {
        copy_z(talk_id, sizeof talk_id, want_id, -1, 1);
        copy_z(talk_title, sizeof talk_title, want_title, -1, 1);
        layout_all();
    } else if (want_title[0] && !talk_title[0]) copy_z(talk_title, sizeof talk_title, want_title, -1, 1);
    copy_z(talk_id, sizeof talk_id, want_id, -1, 1);
    if (want_title[0]) copy_z(talk_title, sizeof talk_title, want_title, -1, 1);
    talk_ready = 0, pending_new = 0, answering = 0, stopping = 0;
    new_blank = 0, pending_send = 0, new_offline_since = 0, status_shown_kind = -1;
    screen = SCR_TALK, scroll = talk_max_scroll();
    talk_page_show(WF_GC16, 1);
    net_do("open", want_id, 0);
}
static void new_talk(void) {
    if (screen == SCR_TALK && new_blank) return; /* already an empty new talk: nothing more */
    stream_clear();
    model_clear();
    chat_keyboard_off();
    talk_still();
    talk_id[0] = 0, copy_z(talk_title, sizeof talk_title, "New talk", -1, 1);
    talk_ready = 0, pending_new = 1, answering = 0, stopping = 0;
    new_blank = 1, pending_send = 0, new_offline_since = online() ? 0 : now_ms(), status_shown_kind = -1;
    typed[0] = 0, cur = 0;
    screen = SCR_TALK, scroll = 0;
    talk_page_show(WF_GC16, 1);
    net_do("new", 0, 0); /* sent at once when linked; net_send_hello sends it when the link comes up */
}
static void open_saved_talk(const char *id) {
    char want[IDs];
    copy_z(want, sizeof want, id, -1, 1);
    if (!load_saved_into_model(want)) return;
    chat_keyboard_off();
    scroll = talk_max_scroll();
    talk_still(), screen = SCR_TALK, talk_ready = 1, pending_new = 0, answering = 0, stopping = 0;
    new_blank = 0, pending_send = 0, new_offline_since = 0, status_shown_kind = -1;
    talk_page_show(WF_GC16, 1);
}
static void go_list(void) {
    if (screen != SCR_TALK) return;
    if (answering && online()) { net_do("stop", 0, 0); stopping = 1; }
    if (stream_n > 0) apply_stream_text();
    if (online()) save_talk();
    answering = 0, stream_due = 0, done_pending = 0, free(done_why), done_why = 0;
    new_blank = 0, pending_send = 0, new_offline_since = 0, status_shown_kind = -1;
    chat_keyboard_off();
    talk_still();
    screen = SCR_LIST;
    talk_list.n = ntalks;
    list_to(&talk_list, talk_list.off);
    list_page_show(WF_GC16, 1);
    if (online()) net_do("list", 0, 0); /* a talk made here is not in the old list yet */
}

/* ---- hold a talk: Notes' Delete button beside the row ------------------------------------------------------------- */

static void del_show(int row) {
    int i = row < 0 ? del_row : row;
    del_row = row, del_until = 0, del_down = 0;
    int y = list_row(&talk_list, i);
    int top = clampi(y, LIST_TOP, LIST_BOTTOM - LIST_ROW_H);
    del_btn = (rect){1016 - 190, top + (LIST_ROW_H - 80) / 2, 190, 80};
    if (top != y) { /* bring a partly visible row into view */
        press_forget();
        list_to(&talk_list, talk_list.off + y - top);
        list_show(&talk_list, WF_GL16);
        return;
    }
    if (pressed.px) unsnap(&pressed);
    fill(MARGIN - 8, y + 8, W - 2 * MARGIN + 16, 110, WHITE);
    row_contents(i, y);
    refresh(0, y, W, LIST_ROW_H - 2, WF_GL16, 0, 0);
}
static void del_arm(double until) {
    del_until = until;
    press_forget();
    fill(del_btn.x, del_btn.y, del_btn.w, del_btn.h, WHITE);
    del_draw();
    refresh(del_btn.x, del_btn.y, del_btn.w, del_btn.h, WF_GL16, 0, 0);
}
static void del_event(const event *e, double now) {
    if (e->type == EV_DOWN) {
        del_down = 1;
        if (hit(del_btn, e->x, e->y)) press_on(del_btn);
    } else if (e->type == EV_MOVE && pressed.px && !hit(del_btn, e->x, e->y)) press_off();
    else if (e->type == EV_TAP && del_down) { /* ignore the lift after the hold */
        del_down = 0;
        if (gest_nav(e) == 1) { del_show(-1); return; }
        if (e->x < 0 || gest_moved(e)) { press_off(); return; }
        if (!hit(del_btn, e->x, e->y)) { del_show(-1); return; }
        if (now >= del_until) { del_arm(now + 5000); return; }
        int i = del_row;
        if (!request_remove(talks[i].id)) { del_show(-1); return; }
        press_forget();
        del_row = -1, del_until = 0;
        free(talks[i].id), free(talks[i].title);
        memmove(talks + i, talks + i + 1, (size_t)(ntalks - i - 1) * sizeof *talks);
        ntalks--;
        list_after_change();
        list_refresh();
    }
}

/* ---- touch on the list -------------------------------------------------------------------------------------------- */

static void list_on_event(const event *e) {
    double now = now_ms();
    if (del_row >= 0) { del_event(e, now); return; }
    if (e->type == EV_DOWN) {
        press_forget();
        hold_armed = 0, list_down_new = 0, talk_list.dragging = 0;
        if (hit(new_btn_reach(), e->x, e->y)) {
            list_down_new = 1;
            talk_list.x0 = e->x, talk_list.y0 = e->y; /* the move below measures from here */
            press_on(new_btn_rect()); /* always: the pressed look in one fast refresh */
            talk_list.on = 0;
            return;
        }
        talk_list.on = 0;
        int i = list_at(&talk_list, e->y);
        if (i >= 0) {
            talk_list.on = 1, talk_list.dragging = 0;
            talk_list.x0 = e->x, talk_list.y0 = talk_list.y_was = e->y, talk_list.off0 = talk_list.off;
            talk_list.t_was = now, talk_list.speed = 0;
            hold_i = i, hold_armed = 1, hold_long = 0, hold_t0 = now;
            press_on(list_clip(&talk_list, list_row_rect(list_row(&talk_list, i))));
        }
        return;
    }
    if (e->type == EV_MOVE) {
        if (list_down_new) {
            if (abs(e->x - talk_list.x0) >= GEST_DEAD || abs(e->y - talk_list.y0) >= GEST_DEAD)
                press_off(), list_down_new = 0;
            return;
        }
        if (!talk_list.on) return;
        int dy = e->y - talk_list.y0;
        int starts = !talk_list.dragging && abs(dy) >= GEST_DEAD && abs(dy) > abs(e->x - talk_list.x0);
        if (starts) talk_list.dragging = 1, press_forget(), hold_armed = 0;
        if (abs(e->x - talk_list.x0) >= GEST_DEAD || abs(dy) >= GEST_DEAD) {
            hold_armed = 0;
            if (!talk_list.dragging) press_off();
        }
        if (now > talk_list.t_was + 5)
            talk_list.speed = 0.5 * talk_list.speed + 0.5 * (e->y - talk_list.y_was) / (now - talk_list.t_was),
            talk_list.y_was = e->y, talk_list.t_was = now;
        if (talk_list.dragging) {
            int was = talk_list.off;
            list_to(&talk_list, talk_list.off0 - dy);
            if (talk_list.off != was) talk_list.pending = 1;
        }
        return;
    }
    if (e->type != EV_TAP) return;
    if (talk_list.dragging) {
        talk_list.on = talk_list.dragging = 0, hold_armed = 0;
        if (e->ux != -1000) {
            int glide = 0;
            if (now - talk_list.t_was < 100 && fabs(talk_list.speed) >= LIST_FLICK) {
                int most = talk_list.bottom - talk_list.top - talk_list.row_h;
                if (most < 0) most = 0;
                glide = (int)(talk_list.speed * LIST_GLIDE_MS);
                glide = clampi(glide, -most, most);
            }
            list_to(&talk_list, talk_list.off0 - (e->uy - talk_list.y0) - glide);
            talk_list.pending = 0;
            list_show(&talk_list, WF_GL16);
        }
        return;
    }
    if (talk_list.on && abs(e->uy - e->y) >= GEST_DEAD && abs(e->uy - e->y) > abs(e->ux - e->x)) {
        talk_list.dragging = 1, press_forget(), hold_armed = 0;
        if (now > talk_list.t_was) talk_list.speed = (e->uy - e->y) / (now - talk_list.t_was), talk_list.t_was = now;
        talk_list.on = talk_list.dragging = 0;
        if (e->ux != -1000) {
            list_to(&talk_list, talk_list.off0 - (e->uy - talk_list.y0));
            talk_list.pending = 0;
            list_show(&talk_list, WF_GL16);
        }
        return;
    }
    int was_new = list_down_new, was_row = talk_list.on;
    list_down_new = 0, talk_list.on = 0, hold_armed = 0;
    if (gest_nav(e) > 0) { press_forget(); exit(0); } /* Back on the first page leads Home */
    if (e->x < 0 || gest_moved(e)) { press_off(); return; }
    if (hit(back_btn, e->x, e->y) && e->y < HEADER_H) { press_forget(); exit(0); }
    if (was_new) {
        press_forget();
        new_talk(); /* opens its page at once, linked or not */
        return;
    }
    int i = list_at(&talk_list, e->y);
    if (was_row && i >= 0) {
        char id[IDs];
        copy_z(id, sizeof id, talks[i].id, -1, 1);
        press_forget();
        if (online()) open_remote_talk(id);
        else open_saved_talk(id);
    } else press_off();
}
static void list_tick(double now) {
    if (screen != SCR_LIST) return;
    if (del_until && now >= del_until) del_arm(0);
    if (talk_list.pending && now >= talk_list.next) list_show(&talk_list, WF_A2);
    if (hold_armed && !hold_long && talk_list.on && !talk_list.dragging && hold_i >= 0 && hold_i < ntalks &&
        now >= hold_t0 + HOLD_MS) {
        hold_long = 1, hold_armed = 0;
        if (online()) {
            talk_list.on = 0, talk_list.dragging = 0;
            del_show(hold_i);
        }
    }
}

/* ---- touch and keys on a talk ------------------------------------------------------------------------------------- */

enum { Z_NONE, Z_VIEW, Z_FIELD, Z_HEADER, Z_KEYS, Z_SEND, Z_STOP, Z_NEW };
static int zone, land_x, land_y;
static double land_t;

static void field_tap(void) {
    if (answering) { stop_tap(); return; }
    keys_open_at_field();
}
/* One quick picture on the way. */
static void talk_quick(double now) {
    talk_draw_view_sync();
    refresh(0, TALK_TOP, W, talk_view_h(), WF_A2, 0, 0);
    drag_last_draw = now, drag_need_a2 = 0, drag_changed = 1, talk_unrest = 1;
}
/* It stands. Nothing more is sent: the shell finishes the changed dots 0.6 s after the last quick picture (panel.h), as in Web. A GL16 here would cancel that. */
static void talk_rest(void) {
    if (view_scroll != scroll) talk_quick(now_ms());
    drag_changed = drag_need_a2 = talk_unrest = 0;
}
/* The finger lifts with the page at `to`: it goes on as fast as he saw it go, slower and slower, up to the talk's top or end. */
static void talk_let_go(int to, double now) {
    if (to != scroll) scroll = to, talk_unrest = drag_need_a2 = 1;
    double v = -ink_swing;
    if (coast_start(&talk_run, now, scroll, v, LIST_A2_MS, talk_view_h())) {
        talk_run.T = TALK_GLIDE, talk_run.end = scroll + (talk_run.v - copysign(talk_run.slow, talk_run.v)) * TALK_GLIDE;
        coast_limit(&talk_run, now, v > 0 ? talk_max_scroll() : 0);
    } else if (drag_need_a2) talk_quick(now);
    drag_need_a2 = 0;
}
static void talk_on_event(const event *e) {
    double now = now_ms();
    if (keys_open && (e->type == EV_DOWN ? e->y >= entry_top() || quick_editing() : zone == Z_KEYS)) {
        int len = (int)strlen(typed);
        int cap = len + 1 + 8000 - utf8_chars(typed);
        zone = e->type == EV_TAP ? Z_NONE : Z_KEYS;
        int code = entry_event(e, typed, &len, &cur, cap < (int)sizeof typed ? cap : (int)sizeof typed);
        if (code == K_ENTER) send_question();
        else if (code > 0) line_show();
        return;
    }
    if (e->type == EV_DOWN) {
        press_forget();
        zone = Z_NONE, land_x = e->x, land_y = e->y, land_t = now;
        coast_stop(&talk_run); /* a finger stops the page */
        int kb_top;
        kb_zone_top_get(&kb_top);
        if (hit(send_rect(), e->x, e->y) && (keys_open || e->y >= H - AI_FIELD_H)) {
            zone = Z_SEND;
            if ((online() || new_blank) && !answering) press_on(send_rect());
            return;
        }
        if (keys_open && e->y >= kb_top) zone = Z_KEYS;
        else if (think_visible() && hit(stop_rect_screen(), e->x, e->y)) {
            zone = Z_STOP;
            press_on(stop_rect_screen());
        } else if (!keys_open && e->y >= H - AI_FIELD_H) zone = Z_FIELD;
        else if (hit(new_btn_reach(), e->x, e->y)) {
            zone = Z_NEW;
            if (!(screen == SCR_TALK && new_blank)) press_on(new_btn_rect());
        } else if (hit(back_btn, e->x, e->y) && e->y < HEADER_H) zone = Z_HEADER;
        else if (e->y >= talk_view_top() && e->y < talk_view_bottom()) zone = Z_VIEW;
        if (zone == Z_FIELD && (online() || new_blank)) press_on((rect){0, H - AI_FIELD_H, W, AI_FIELD_H});
        if (zone == Z_VIEW) drag_changed = 0, drag_need_a2 = 0;
        return;
    }
    if (e->type == EV_MOVE) {
        if (zone == Z_FIELD || zone == Z_SEND || zone == Z_STOP || zone == Z_NEW) {
            if (abs(e->x - land_x) >= GEST_DEAD || abs(e->y - land_y) >= GEST_DEAD) press_off();
            return;
        }
        if (zone == Z_VIEW) {
            if (!drag_on) {
                int dx = e->x - land_x, dy = e->y - land_y;
                if (abs(dy) >= GEST_DEAD && abs(dy) > abs(dx)) {
                    drag_on = 1, drag_start_scroll = scroll, drag_start_y = land_y;
                    drag_last_move = now, drag_changed = 0, drag_need_a2 = 0;
                }
            }
            if (drag_on) {
                int ns = clampi(drag_start_scroll - (e->y - drag_start_y), 0, talk_max_scroll());
                if (ns != scroll) {
                    scroll = ns, drag_changed = 1, drag_need_a2 = 1, drag_last_move = now;
                }
                if (drag_need_a2 && now - drag_last_draw >= DRAG_MS) talk_quick(now);
            }
            return;
        }
        return;
    }
    if (e->type != EV_TAP) return;
    if (e->x < 0 || e->x == -1000) {
        if (drag_on) drag_on = 0, talk_rest();
        press_off();
        zone = Z_NONE;
        return;
    }
    if (drag_on) {
        drag_on = 0;
        talk_let_go(clampi(drag_start_scroll - (e->uy - drag_start_y), 0, talk_max_scroll()), now);
        zone = Z_NONE;
        return;
    }
    if (zone == Z_VIEW && abs(e->uy - e->y) >= GEST_DEAD && abs(e->uy - e->y) > abs(e->ux - e->x)) {
        talk_let_go(clampi(scroll - (e->uy - e->y), 0, talk_max_scroll()), now);
        zone = Z_NONE;
        return;
    }
    int nav = gest_nav(e), moved = gest_moved(e);
    if (nav > 0) { press_forget(); zone = Z_NONE; go_list(); return; }
    if (nav < 0) { press_off(); zone = Z_NONE; return; }
    if (moved) { press_off(); zone = Z_NONE; return; }
    int was = zone;
    zone = Z_NONE;
    if (was == Z_NEW) { /* New talk opens its page even with the keys open or no link */
        if (screen == SCR_TALK && new_blank) { press_off(); return; } /* an empty new talk is open already */
        press_forget(), new_talk(); /* also while an answer is being written: it goes on in its own talk (his, 21 Dec 2026) */
        return;
    }
    int kb_top;
    kb_zone_top_get(&kb_top);
    if (keys_open && kbd_beside(e, kb_top)) { press_off(); keys_close_ex(0); return; }
    if (was == Z_SEND) {
        press_off();
        send_question();
    } else if (was == Z_STOP) {
        press_forget();
        stop_tap();
    } else if (was == Z_FIELD) {
        press_forget();
        field_tap();
    } else if (was == Z_HEADER) {
        press_forget();
        go_list();
    }
}
static void talk_tick(double now) {
    if (screen != SCR_TALK) return;
    if (stream_due && now >= stream_due && !talk_run.on) stream_flush_now(now); /* new words wait for the end of a glide */
    if (drag_on && drag_need_a2 && now - drag_last_draw >= DRAG_MS) talk_quick(now);
    if (talk_run.on && now - drag_last_draw >= DRAG_MS) {
        int was = scroll, last = coast_at(&talk_run, now) == talk_run.end;
        scroll = clampi((int)lround(coast_at(&talk_run, now)), 0, talk_max_scroll());
        if (last) coast_stop(&talk_run);
        if (scroll != was) talk_quick(now); else drag_last_draw = now - DRAG_MS + 15;
    }
    if (talk_unrest && !talk_run.on && !drag_on && zone != Z_VIEW && now - drag_last_draw >= DRAG_MS) talk_rest();
    if (keys_open) {
        int len = (int)strlen(typed);
        if (entry_tick(typed, &len, &cur, sizeof typed)) line_show();
    }
    if (new_blank && nturns == 0) { /* the quiet line changes after 20 s without a link */
        int kind = new_status_kind(now);
        if (kind != status_shown_kind) {
            talk_draw_view();
            refresh(0, TALK_TOP, W, talk_view_h(), WF_GL16, 0, 0);
        }
    }
}

/* ---- the connection and the Mac's messages ------------------------------------------------------------------------ */

static void handle_msg(const jmsg *m);

static void net_lost(void) {
    int retry = net_st == NET_CONNECTING;
    net_close();
    next_try = now_ms() + RETRY;
    if (retry) return; /* a failed attempt did not change the page */
    if (screen == SCR_TALK && new_blank) { /* keep the new-talk page, his typing and the keys; show the quiet line */
        if (stream_n > 0) apply_stream_text();
        stream_due = 0, last_stream_draw = 0;
        done_pending = 0, free(done_why), done_why = 0;
        answering = 0, stopping = 0;
        talk_still();
        press_forget();
        new_offline_since = now_ms();
        status_shown_kind = -1;
        talk_page_show(WF_GC16, 0);
        return;
    }
    if (screen == SCR_LIST && del_row < 0) press_off();
    if (keys_open) chat_keyboard_off();
    typed[0] = 0, cur = 0;
    press_forget();
    talk_still();
    if (stream_n > 0) apply_stream_text();
    stream_due = 0, last_stream_draw = 0;
    done_pending = 0, free(done_why), done_why = 0;
    answering = 0, stopping = 0;
    if (screen == SCR_TALK && talk_id[0] && nturns > 0 && !pending_new) {
        save_talk();
        talk_clamp_scroll();
        talk_page_show(WF_GC16, 0);
    } else {
        pending_new = 0, talk_id[0] = 0;
        new_blank = 0, pending_send = 0, new_offline_since = 0, status_shown_kind = -1;
        int leaving = screen != SCR_LIST, had_button = del_row >= 0;
        del_row = -1, del_until = 0;
        screen = SCR_LIST;
        int changed = load_saved_list();
        list_after_change();
        if (leaving) list_page_show(WF_GC16, 1);
        else if (had_button || changed) list_refresh();
    }
}
static void net_send_hello(void) {
    net_send("{\"do\":\"hello\",\"v\":1}\n", -1);
    net_do("list", 0, 0);
    if (screen == SCR_TALK) {
        if (pending_new && !talk_id[0]) net_do("new", 0, 0);
        else if (!new_blank && talk_id[0]) net_do("open", talk_id, 0);
    }
}
static void net_opened(void) {
    int err = 0;
    socklen_t n = sizeof err;
    if (getsockopt(net_fd, SOL_SOCKET, SO_ERROR, &err, &n) || err) { net_lost(); return; }
    net_st = NET_ON, net_broken = 0, net_line_n = 0;
    net_send_hello();
    if (screen == SCR_TALK) {
        if (new_blank && pending_send && talk_ready && talk_id[0]) send_question();
        else talk_page_show(WF_GL16, 0);
    }
}
static void net_connect(void) {
    const char *env = getenv("INK_AI_PORT");
    int port = env && atoi(env) > 0 ? atoi(env) : 18082;
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons((unsigned short)port), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    net_close();
    net_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (net_fd < 0) return;
    fcntl(net_fd, F_SETFL, O_NONBLOCK), fcntl(net_fd, F_SETFD, FD_CLOEXEC);
    int one = 1;
    setsockopt(net_fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    net_st = NET_CONNECTING;
    if (connect(net_fd, (struct sockaddr *)&a, sizeof a) && errno != EINPROGRESS && errno != EINTR) net_close();
}
static void try_now(void) {
    next_try = now_ms() + RETRY;
    net_connect();
    if (net_st == NET_CONNECTING) {
        struct pollfd p = {net_fd, POLLOUT, 0};
        if (poll(&p, 1, 0) > 0) net_opened();
    }
}
static void net_read(void) {
    char tmp[8192];
    for (;;) {
        ssize_t n = read(net_fd, tmp, sizeof tmp);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
        if (n <= 0) { net_broken = 1; return; }
        for (ssize_t i = 0; i < n; i++) {
            char c = tmp[i];
            if (c == '\n') {
                if (net_line_n == 0) { net_broken = 1; return; }
                net_line[net_line_n] = 0;
                jmsg m;
                if (j_parse_msg(net_line, net_line_n, &m)) { net_broken = 1; return; }
                net_line_n = 0;
                handle_msg(&m);
                jmsg_free(&m);
                if (net_broken) return;
            } else {
                if (net_line_n >= MAX_LINE) { net_broken = 1; return; }
                net_line[net_line_n++] = c;
            }
        }
    }
}
static void service_net(int revents) {
    if (net_fd < 0) return;
    if (net_st == NET_CONNECTING) {
        if (revents & (POLLOUT | POLLERR | POLLHUP | POLLIN)) net_opened();
        return;
    }
    if (net_st != NET_ON) return;
    if (revents & POLLOUT) net_flush();
    if (net_broken) { net_lost(); return; }
    if (revents & (POLLIN | POLLHUP | POLLERR)) net_read();
    if (net_broken) { net_lost(); return; }
}
static void handle_msg(const jmsg *m) {
    if (m->kind == J_MSG_LIST) {
        confirm_removed(m); /* check the unfiltered reply */
        int changed = talks_from_msg(m);
        list_after_change();
        if (changed && screen == SCR_LIST && !talk_list.dragging) list_refresh();
    } else if (m->kind == J_MSG_TALK) {
        char id[IDs], title[TITLES];
        copy_z(id, sizeof id, m->id.p, m->id.n, 1);
        copy_z(title, sizeof title, m->title.p, m->title.n, 1);
        if (screen != SCR_TALK) return;
        if (!(pending_new || (talk_id[0] && !strcmp(talk_id, id)))) return;
        int opening = pending_new || !talk_ready;
        int was_bottom = talk_at_bottom();
        stream_clear();
        if (opening) answering = 0, stopping = 0;
        copy_z(talk_id, sizeof talk_id, id, -1, 1);
        copy_z(talk_title, sizeof talk_title, title, -1, 1);
        turns_from_msg(m);
        layout_all();
        talk_ready = 1, pending_new = 0;
        if (nturns > 0) new_blank = 0, pending_send = 0;
        if (opening) scroll = talk_max_scroll();
        else if (was_bottom) scroll = talk_max_scroll();
        else talk_clamp_scroll();
        if (talk_title[0]) talks_update_title(talk_id, talk_title);
        talk_dirty = 1;
        save_talk();
        if (new_blank && pending_send && talk_ready && talk_id[0] && online()) { send_question(); return; }
        talk_page_show(WF_GC16, opening ? 1 : 0);
    } else if (m->kind == J_MSG_PIECE) {
        if (screen != SCR_TALK || !talk_id[0] || !online() || stopping || pending_new) return;
        if (m->id.n != (int)strlen(talk_id) || memcmp(m->id.p, talk_id, (size_t)m->id.n)) return;
        if (m->text.n <= 0) return;
        if (!answering) { answering = 1; talk_show_field(); }
        talk_dirty = 1;
        stream_piece_add(m->text.p, m->text.n);
        stream_schedule(now_ms());
    } else if (m->kind == J_MSG_DONE) {
        if (screen != SCR_TALK || !talk_id[0] || !online()) return;
        if (m->id.n != (int)strlen(talk_id) || memcmp(m->id.p, talk_id, (size_t)m->id.n)) return;
        free(done_why);
        done_why = dup_clean_z(m->why.p, m->why.n, 0);
        done_ok = m->ok, done_pending = 1, talk_dirty = 1;
        stream_schedule(now_ms());
    } else if (m->kind == J_MSG_SAY) {
        say_show(m->text.p, m->text.n);
    }
}
static void app_sleep(void) {
    press_forget();
    chat_keyboard_off();
    talk_still();
    if (stream_n > 0) apply_stream_text();
    if (online() && screen == SCR_TALK) save_talk();
    net_close();
    stream_due = 0, last_stream_draw = 0;
    done_pending = 0, free(done_why), done_why = 0;
    answering = 0, stopping = 0;
    sleep_now();
    net_lost();
    next_try = now_ms();
}

int main(void) {
    if (fb_open() || fonts_load()) return 1;
    input_open();
    want_moves = 1, idle_hook = app_sleep;
    signal(SIGPIPE, SIG_IGN);
    list_init();
    load_removed();
    load_saved_list();
    list_after_change();
    screen = SCR_LIST;
    list_page_show(WF_GC16, 1);
    try_now();
    for (;;) {
        double now = now_ms();
        if (net_st == NET_OFF && now >= next_try) { try_now(); now = now_ms(); }
        if (screen == SCR_LIST) list_tick(now);
        else talk_tick(now);
        if (say_on && now >= say_until) { say_on = 0, say_text[0] = 0, say_until = 0; header_show(); }
        now = now_ms();
        int wait = 50;
        if (net_st == NET_OFF) wait = sooner(wait, next_try, now);
        if (screen == SCR_LIST) {
            if (del_until) wait = sooner(wait, del_until, now);
            if (talk_list.pending) wait = sooner(wait, talk_list.next, now);
            if (hold_armed && !hold_long) wait = sooner(wait, hold_t0 + HOLD_MS, now);
        } else {
            if (stream_due) wait = sooner(wait, stream_due, now);
            if (drag_on && drag_need_a2) wait = sooner(wait, drag_last_draw + DRAG_MS, now);
            if (talk_run.on || (talk_unrest && !drag_on && zone != Z_VIEW)) wait = sooner(wait, drag_last_draw + DRAG_MS, now);
        }
        if (keys_open) wait = entry_wait(wait);
        if (say_on) wait = sooner(wait, say_until, now);
        if (evq_head != evq_tail) wait = 0;
        int sock = net_fd >= 0;
        struct pollfd p[3] = {
            {touchfd, POLLIN, 0}, {keyfd, POLLIN, 0},
            {sock ? net_fd : -1, net_st == NET_CONNECTING ? POLLOUT : net_out_n ? POLLIN | POLLOUT : POLLIN, 0}
        };
        int pr = poll(p, sock ? 3 : 2, wait);
        event e;
        if (screen == SCR_LIST) {
            while ((e = input_wait(0)).type != EV_NONE) {
                if (e.type == EV_POWER) { if (!ink_on) exit(0); app_sleep(); break; }
                list_on_event(&e);
                if (screen != SCR_LIST) break;
            }
        } else {
            while ((e = input_wait(0)).type != EV_NONE) {
                if (e.type == EV_POWER) { if (!ink_on) exit(0); app_sleep(); break; }
                talk_on_event(&e);
                if (screen != SCR_TALK) break;
            }
        }
        int ev = sock && net_fd >= 0 && pr > 0 && p[2].fd == net_fd ? p[2].revents : 0;
        if (net_fd >= 0) service_net(ev);
    }
}



