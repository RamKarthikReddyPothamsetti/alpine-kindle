/* sonnet.c: what he does in Sonnet, and what the computer says to it. */
#include "sonnet.h"
#include "../../crab/crab.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
enum { NO = 0x15, LOOKS = 0x16, PIECE = 16, STOP, SAY_TALKS, SAY_TALK, SAY_USAGE = 23 }; /* line/PROTOCOL.md: here an answer ends, and the rest says why; here Claude searches the web; live messages. The next ones are GONE, BACK and NAMED in keep.h */

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const char *from_env(const char *name, const char *usual) { const char *v = getenv(name); return v && *v ? v : usual; }
static void alarm_set(sonnet *s) {
    double t = 0, all[] = {s->due, s->says_until, s->word_until, s->crab.at, s->hunt.at, s->nap}, now = now_ms();
    for (int i = 0; i < 6; i++) if (all[i] && (!t || all[i] < t)) t = all[i];
    ink_timer(s->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}

static void crab_does(sonnet *s, int move) {
    if (s->asleep) s->asleep = 0, ink_change(s->a, crab_box(CRAB_SLEEPS));
    if (s->crab.move) ink_change(s->a, crab_box(s->crab.move - 1));
    crab_begin(&s->crab, move, 1, now_ms()), ink_change(s->a, crab_box(move)), alarm_set(s);
}
static void crab_tapped(sonnet *s) { if (ink_saver(s->a) == 2) return; crab_does(s, CRAB_WALKS + s->next_move), s->next_move = (s->next_move + 1) % (CRAB_SLEEPS - CRAB_WALKS); } /* each tap something else; it waves when he comes in, and sleeps by itself */
/* He does something: it wakes up, and falls asleep when nothing has happened for a while. */
static void awake(sonnet *s) {
    if (s->crab.move == CRAB_SLEEPS + 1) s->asleep = 1, s->crab = (crab_play){0};
    if (s->asleep) s->asleep = 0, ink_change(s->a, crab_box(CRAB_SLEEPS));
    s->nap = ink_saver(s->a) ? 0 : now_ms() + NAP_MS, alarm_set(s);
}

/* ---- the paper ---- */

static int inside(int v, int most) { return v > most ? most : v < 0 ? 0 : v; }
static int place_for(const sonnet *s, int place) { return inside(s->page == TALK && s->follow >= 0 ? s->follow : place, s->rows - window_box(s).h); }
static void paper_new(sonnet *s, int place) {
    s->rows = paper_rows(s);
    if (place != INK_STAY || (s->page == TALK && s->follow >= 0)) place = place_for(s, place);
    ink_paper(s->a, window_box(s), s->rows, place), s->went = s->a->place;
}
static void page_new(sonnet *s, int place) {
    if (s->page == RENAME) ink_paper(s->a, (box){0, 0, 0, 0}, 0, 0); else paper_new(s, place);
    ink_change(s->a, ink_all(s->a));
}
static void line_new(sonnet *s, int by) { page_new(s, s->page == LIST ? INK_STAY : inside(s->a->place + by, s->rows)); } /* the line comes or goes: what he reads in a talk stays where it is */
static void says_away(sonnet *s) {
    if (!s->says[0]) return;
    s->says[0] = s->undo[0] = 0, s->says_until = 0;
    if (s->page == RENAME) ink_change(s->a, says_box(s)); else line_new(s, -LINE_H);
}
static void say(sonnet *s, const char *t, const char *undo) { /* undo: the talk that Undo brings back, or "" */
    int came = s->page != RENAME && !s->says[0];
    snprintf(s->says, sizeof s->says, "%s", t), snprintf(s->undo, sizeof s->undo, "%s", undo), s->says_until = now_ms() + LINE_MS, alarm_set(s);
    if (came) line_new(s, LINE_H); else ink_change(s->a, says_box(s));
}

/* ---- a talk as a text: what the computer said, then what waits, and the answer that is being written behind its question ---- */

static int row_of(const sonnet *s, int at) { return PAD + text_row_of(&s->said.t, at) * TALK_ROW; }
static int whole_letters(const char *t, int n) { /* n, or less when the last letter is cut */
    int k = n - 1;
    while (k > 0 && n - k < 4 && ((unsigned char)t[k] & 0xC0) == 0x80) k--;
    unsigned char c = n > 0 ? (unsigned char)t[k] : 0;
    return k + (c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC0 ? 2 : 1) > n ? k : n;
}
static int now_text(const sonnet *s) { const char *no = memchr(s->now, NO, (size_t)s->now_n); return no ? (int)(no - s->now) : whole_letters(s->now, s->now_n); }
static char *now_seen(const sonnet *s, int n, int *k) { /* the first n bytes as he reads them: without the signs that Claude searches. Yours to free */
    char *t = malloc((size_t)n + 1);
    *k = 0;
    for (int i = 0; t && i < n; i++) if (s->now[i] != LOOKS) t[(*k)++] = s->now[i];
    return t;
}
static void note(sonnet *s, const char *t) { talk_add(&s->said, TALK_NOTE, t, (int)strlen(t)); }

typedef struct { uint64_t ask; const char *text, *passage, *source, *why; int text_n, passage_n, source_n, why_n, open; } question; /* open: it has no answer yet */
static void question_said(sonnet *s, question *q) {
    char quote[QUOTE + 1200];
    int cut = q->passage_n > QUOTE, n = cut ? whole_letters(q->passage, QUOTE) : q->passage_n, at = s->said.t.len;
    if (q->passage_n) {
        n = snprintf(quote, sizeof quote, "\u201C%.*s%s\u201D%s%.*s", n, q->passage, cut ? "..." : "", q->source_n ? "\n" : "", q->source_n < 1000 ? q->source_n : 1000, q->source_n ? q->source : "");
        talk_add(&s->said, TALK_QUOTE, quote, n);
    }
    talk_add(&s->said, TALK_ASKED, q->text, q->text_n), q->open = 1;
    s->follow = row_of(s, at ? at + 2 : 0) - PAD; /* two line ends stand before it */
}
static void answer_said(sonnet *s, question *q) { /* the end of what belongs to this question */
    s->tail = 0;
    if (q->open && !q->why_n) {
        int n = q->ask == s->live && q->ask ? now_text(s) : 0;
        if (!s->answering) s->answering = q->ask;
        const int looks = n && s->now[n - 1] == LOOKS;
        int k;
        char *seen = now_seen(s, n, &k);
        while (looks && k && seen[k - 1] == '\n') k--;
        if (k) talk_add(&s->said, TALK_SAYS, seen, k);
        free(seen);
        if (n && n < s->now_n && s->now[n] == NO) talk_add(&s->said, TALK_NOTE, s->now + n + 1, s->now_n - n - 1);
        else if (!q->ask) note(s, "This question has no answer."); /* from before v1.0 gave them numbers */
        else if (!s->computer) note(s, n ? "Your computer isn't connected. The rest comes as soon as it is." : "Your computer isn't connected. The question waits, and goes as soon as it is.");
        else if (looks) note(s, "Claude is searching the web.");
        else if (k) s->tail = 1;
        else note(s, "Claude is thinking.");
    } else if (q->ask == s->live) s->live = 0, s->now_n = 0; /* the talk has it now */
    if (q->why_n) talk_add(&s->said, TALK_NOTE, q->why, q->why_n);
    *q = (question){0};
}
static void said_make(sonnet *s) {
    const char *data;
    char name[16];
    question q = {0};
    int follows = s->follow >= 0, had = 0;
    talk_clear(&s->said), s->answering = 0, s->tail = 0, s->stale = 0, s->follow = 0;
    for (int at = 0, n; keep_part(s->doc, s->doc_n, &at, name, &data, &n);) {
        if (!strcmp(name, "left")) note(s, "The beginning of this talk is on your computer.");
        if (!strcmp(name, "ask") || (!strcmp(name, "me") && q.text)) { if (had) answer_said(s, &q); had = 0; }
        if (!strcmp(name, "ask")) q.ask = strtoull(data, 0, 16);
        if (!strcmp(name, "source")) q.source = data, q.source_n = n;
        if (!strcmp(name, "passage")) q.passage = data, q.passage_n = n;
        if (!strcmp(name, "me")) q.text = data, q.text_n = n, question_said(s, &q), had = 1;
        if (!strcmp(name, "why")) q.why = data, q.why_n = n;
        if (!strcmp(name, "ai")) q.open = 0, talk_add(&s->said, TALK_SAYS, data, n);
    }
    if (had) answer_said(s, &q);
    for (int i = 0; i < s->k.asks; i++) {
        const asked *w = &s->k.ask[i];
        if (strcmp(w->talk, s->id)) continue;
        q = (question){.ask = w->number, .text = w->text, .text_n = (int)strlen(w->text)};
        question_said(s, &q), answer_said(s, &q);
    }
    if (!follows) s->follow = -1;
}
static void refresh(sonnet *s) { /* the talk is another one now, but he stays where he is */
    uint64_t was = s->answering;
    if (s->page != TALK) return;
    if (s->holds || s->menu_n || s->picks) { s->stale = 1; return; } /* what he chooses must not run away */
    said_make(s), paper_new(s, INK_STAY);
    if (!was != !s->answering) ink_change(s->a, (box){0, 0, ink_all(s->a).w, TOP});
}
static void grows(sonnet *s) { /* a bit more of the answer */
    s->due = 0;
    if (s->holds || s->menu_n || s->picks) { s->stale = 1; return; }
    if (!s->tail || now_text(s) < s->now_n - 3 || s->now[s->now_n - 1] == LOOKS) { refresh(s); return; }
    int from = PAD + (talk_rows(&s->said) - 1) * TALK_ROW;
    int k;
    char *seen = now_seen(s, now_text(s), &k);
    if (!seen) return;
    talk_answer(&s->said, seen, k), free(seen), s->rows = paper_rows(s), ink_grow(s->a, s->rows), ink_rows(s->a, from, s->rows);
    int place = place_for(s, s->a->place);
    if (place != s->a->place && s->follow >= 0) s->went = place, ink_go(s->a, place);
}

/* ---- to the computer ---- */

static void tell(sonnet *s, int what, const char *t) { ink_talk(s->a, LINE_ASK, what, t); }
static void wants_list(sonnet *s, int what, const char *t) { if (s->computer) s->expects++, tell(s, what, t); }
static void wish_tell(sonnet *s, const wish *w) { char t[WIRE_TEXT]; snprintf(t, sizeof t, w->what == NAMED ? "%s\t%s" : "%s", w->id, w->title), wants_list(s, w->what, t); }
static int wishes(sonnet *s, int what, const char *id, const char *title) { /* 0: he is told that it did not work */
    if (!keep_wish(&s->k, what, id, title)) { say(s, "Too many changes are waiting for your computer.", ""); return 0; }
    for (int i = 0; i < s->k.wishes; i++) if (s->k.wish[i].what == what && !strcmp(s->k.wish[i].id, id)) wish_tell(s, &s->k.wish[i]);
    return 1;
}
static void connected(sonnet *s) {
    s->expects = 0;
    for (int i = 0; i < s->k.wishes; i++) wish_tell(s, &s->k.wish[i]);
    wants_list(s, SAY_TALKS, "");
    if (s->page != LIST && !s->fresh) tell(s, SAY_TALK, s->id);
    if (s->share[0]) tell(s, SAY_TALK, s->share);
    tell(s, SAY_USAGE, "");
    for (int i = 0; i < s->k.asks; i++) {
        int before = !strcmp(s->k.ask[i].talk, s->id);
        for (int j = 0; j < i; j++) before |= !strcmp(s->k.ask[j].talk, s->k.ask[i].talk);
        if (!before) tell(s, SAY_TALK, s->k.ask[i].talk);
    }
}
static int part_put(char *to, const char *name, const char *data) { int n = (int)strlen(data), k = snprintf(to, 32, "%s %d\n", name, n); return memcpy(to + k, data, (size_t)n), k + n; }
static void ask(sonnet *s) {
    char q[ASK_MOST + 1];
    int n = text_read(&s->line, 0, s->line.len, q, sizeof q), a = 0;
    while (n && (q[n - 1] == ' ' || q[n - 1] == '\n')) q[--n] = 0;
    while (q[a] == ' ' || q[a] == '\n') a++;
    if (!q[a] || s->sent[0]) return;
    if (s->k.asks == ASKED_MOST) { say(s, "Too many questions are waiting for your computer.", ""); return; }
    memcpy(s->sent_id, s->id, ID), snprintf(s->sent, sizeof s->sent, "%s", q + a); /* it stays in the line until Ink has it: so it is never lost */
    n = part_put(s->work, "talk", s->id), n += part_put(s->work + n, "question", s->sent);
    n += part_put(s->work + n, "model", model_word[s->which.model]), n += part_put(s->work + n, "effort", effort_word[s->which.effort]);
    if (!ink_ask_this(s->a, s->work, n)) s->sent[0] = 0, say(s, "This couldn't be sent. Please try again.", "");
}

/* ---- pages ---- */

static void typed_new(sonnet *s) { text_read(&s->line, 0, s->line.len, s->typed, sizeof s->typed), ink_change(s->a, type_box(s)); }
static void keys_tell(sonnet *s) {
    char before[220], after[220];
    text_near(&s->line, before, after, sizeof before), ink_keys(s->a, INK_PROSE, before, after);
}
static void keys_set(sonnet *s, int on) { /* what he read last stays over the line he types in */
    if (on == s->keys) return;
    int h = window_box(s).h;
    s->keys = on;
    if (on) keys_tell(s); else ink_keys(s->a, INK_NO_KEYS, "", "");
    page_new(s, s->a->place + h - window_box(s).h);
}
static void marks_new(sonnet *s) { int a, b, shift; if (text_news(&s->said.t, &a, &b, &shift)) ink_rows(s->a, PAD + a * TALK_ROW, PAD + b * TALK_ROW); }
static void menu_away(sonnet *s) {
    if (!s->menu_n && !s->holds && !s->picks) return;
    s->menu_n = s->holds = s->asks = s->picks = 0, ink_over(s->a, over_box(s)), text_unmark(&s->said.t), marks_new(s);
    if (s->stale) refresh(s);
}
static void word_away(sonnet *s) { if (s->word_until) s->word_until = 0, ink_over(s->a, over_box(s)); }
/* What he has typed and not asked is kept with its talk: "ID, line end, words". There is one such line. */
static void draft_keep(sonnet *s) {
    if (s->page != TALK || (!s->line.len && !s->drafted)) return;
    keep_write(&s->k, "draft", s->work, s->line.len ? snprintf(s->work, (size_t)s->room, "%s\n%s", s->id, s->typed) : 0), s->drafted = s->line.len > 0;
}
static void draft_back(sonnet *s) {
    int n = keep_read(&s->k, "draft", s->work, s->room - 1), k = (int)strlen(s->id);
    int its = n > k && !memcmp(s->work, s->id, (size_t)k) && s->work[k] == '\n';
    s->drafted = its;
    if (!text_set(&s->line, its ? s->work + k + 1 : "", its ? n - k - 1 : 0)) text_set(&s->line, "", 0);
    typed_new(s);
}
static void leave_talk(sonnet *s) { if (s->page == TALK) menu_away(s), draft_keep(s); }
static void list_open(sonnet *s) {
    leave_talk(s), says_away(s);
    if (s->keys) s->keys = 0, ink_keys(s->a, INK_NO_KEYS, "", "");
    s->page = LIST, s->from_outside = s->live = s->now_n = 0, s->id[0] = 0, page_new(s, s->list_place), wants_list(s, SAY_TALKS, "");
}
static void talk_opens(sonnet *s, const char *id, int fresh) {
    char name[ID];
    snprintf(name, sizeof name, "%s", id); /* it may lie in the list that is made anew below */
    if (s->page == LIST) s->list_place = s->a->place;
    leave_talk(s), word_away(s);
    memcpy(s->id, name, ID), s->page = TALK, s->fresh = fresh, s->from_outside = 0, s->live = 0, s->now_n = 0, s->follow = 0;
    s->doc_n = fresh ? 0 : keep_load(&s->k, s->id, s->doc, DOC);
    says_away(s), draft_back(s), said_make(s);
    if (fresh) s->keys = 1;
    if (s->keys) keys_tell(s);
    page_new(s, 0);
    if (!fresh && s->computer) tell(s, SAY_TALK, s->id);
}
static void talk_new(sonnet *s) {
    unsigned salt = (unsigned)time(0) ^ (unsigned)getpid() << 16;
    int f = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    char id[ID];
    if (f >= 0) { if (read(f, &salt, sizeof salt) < 0) {} close(f); }
    snprintf(id, sizeof id, "%08x", salt), talk_opens(s, id, 1);
}
static void talk_beside(sonnet *s, int way) { /* the next one in the list, or the one before */
    int at = s->page == TALK && !s->menu_n && !s->holds ? keep_find(&s->k, s->id) : -1;
    if (at >= 0 && at + way >= 0 && at + way < s->k.many) talk_opens(s, s->k.item[at + way].id, 0);
}
static void rename_begins(sonnet *s, int row) {
    const talk_item *t = &s->k.item[row];
    s->list_place = s->a->place, memcpy(s->id, t->id, ID), s->page = RENAME, s->keys = 1, s->says[0] = s->undo[0] = 0, s->says_until = 0;
    text_set(&s->line, t->title, (int)strlen(t->title)), typed_new(s), keys_tell(s), page_new(s, 0);
}
static void rename_ends(sonnet *s, int save) {
    char t[ASK_MOST + 1], id[ID];
    int n = text_clean(t, TITLE, s->typed, (int)strlen(s->typed), 0);
    while (n > 0 && t[n - 1] == ' ') n--;
    if (save && n < 0) { say(s, "That name is too long.", ""); return; }
    if (save && !n) { say(s, "Please type a name.", ""); return; }
    memcpy(id, s->id, ID), t[n < 0 ? 0 : n] = 0, list_open(s);
    if (save) wishes(s, NAMED, id, t), page_new(s, s->list_place);
}

/* ---- out of the app: copy, ask, share ---- */

static int add(char *to, int at, int room, const char *before, const char *t, int n) {
    int k = (int)strlen(before);
    if (at + k + n + 2 > room) return at;
    memcpy(to + at, before, (size_t)k), memcpy(to + at + k, t, (size_t)n), at += k + n, to[at++] = '\n', to[at++] = '\n';
    return at;
}
static int talk_words(sonnet *s, const char *doc, int n, int *left) { /* into `spare`: who says what. left: so many turns before it are only with the computer */
    const char *data;
    char name[16];
    int out = 0;
    for (int at = 0, k; keep_part(doc, n, &at, name, &data, &k);) {
        if (!strcmp(name, "left")) *left = atoi(data);
        if (!strcmp(name, "passage")) out = add(s->spare, out, s->room, "> ", data, k);
        if (!strcmp(name, "me")) out = add(s->spare, out, s->room, "Me: ", data, k);
        if (!strcmp(name, "ai")) out = add(s->spare, out, s->room, "Claude: ", data, k);
    }
    return out;
}
static void send_page(ink_app *a, int id) { /* two fingers up: the open talk, with what is being said now */
    sonnet *s = a->me;
    const text *t = &s->said.t;
    int row = keep_find(&s->k, s->id), left = 0, first = (a->place - PAD) / TALK_ROW, last = (a->place + window_box(s).h - PAD) / TALK_ROW, rows = talk_rows(&s->said), from, to, x;
    if (s->page != TALK || !t->len) { ink_send(a, id, &(ink_seen){0}); return; }
    last = last < rows ? last : rows - 1, first = first < 0 ? 0 : first < last ? first : last;
    text_row(t, first, &from, &x), text_row(t, last, &x, &to);
    int seen = text_read(t, from, to, s->work, s->room), n = talk_words(s, s->doc, s->doc_n, &left);
    if (s->live && s->now_n) n = add(s->spare, n, s->room, "Claude: ", s->now, s->now_n);
    if (!n) n = text_read(t, 0, t->len, s->spare, s->room); /* a talk the computer has not told us yet: as it stands here */
    ink_send(a, id, &(ink_seen){.title = row >= 0 ? s->k.item[row].title : "A talk with Claude", .seen = s->work, .seen_n = seen, .text = s->spare, .text_n = n, .missing = left ? "The talk began earlier; all of it is in Claude on the computer." : ""});
}
static void share_talk(sonnet *s, const char *id, const char *doc, int n) { /* all of it, as a note. n 0: it is not here */
    char title[TITLE] = "A talk with Claude";
    int left = 0, row = keep_find(&s->k, id);
    if (!n && s->computer) { snprintf(s->share, sizeof s->share, "%s", id), tell(s, SAY_TALK, id); return; }
    if (!n) { say(s, "This talk is on your computer. It isn't connected.", ""); return; }
    if (row >= 0) memcpy(title, s->k.item[row].title, TITLE);
    int out = talk_words(s, doc, n, &left);
    if (out && clip_set(&s->out, "Claude", title, "", time(0), s->spare, out - 2, "", 0, "", 0) && (n = clip_write(&s->out, s->work, s->room)) <= s->room) ink_share(s->a, s->work, n, 0);
}
static int marked_clip(sonnet *s) { /* the marked words, and what stands around them */
    const text *t = &s->said.t;
    int from = t->mark_a > CLIP_SIDE ? t->mark_a - CLIP_SIDE : 0, to = t->len - t->mark_b > CLIP_SIDE ? t->mark_b + CLIP_SIDE : t->len, row = keep_find(&s->k, s->id);
    char *before = s->spare, *words, *after;
    int b = text_read(t, from, t->mark_a, before, CLIP_SIDE + 1);
    words = before + b + 1;
    int n = text_read(t, t->mark_a, t->mark_b, words, s->room - 2 * CLIP_SIDE - 4);
    after = words + n + 1;
    int k = text_read(t, t->mark_b, to, after, CLIP_SIDE + 1);
    return n && clip_set(&s->out, "Claude", row >= 0 ? s->k.item[row].title : "Claude", "", time(0), words, n, before, b, after, k);
}
static void words_do(sonnet *s, int what) {
    int n = marked_clip(s) ? clip_write(&s->out, s->work, s->room) : 0, copied = 0;
    if (!n || n > s->room) return;
    if (what == DO_ASK) ink_ask(s->a, s->work, n);
    else if (what == DO_SHARE) ink_share(s->a, s->work, n, 0);
    else copied = ink_copy(s->a, s->work, n);
    box t = s->thing;
    menu_away(s);
    if (copied) s->word_at = (box){t.x + t.w / 2 - 120, t.y + t.h / 2 - 45, 240, 90}, s->word_until = now_ms() + WORD_MS, ink_over(s->a, over_box(s)), alarm_set(s);
}
static void do_item(sonnet *s, int what) {
    if (what <= DO_SHARE) { words_do(s, what); return; }
    if (what == DO_REMOVE && !s->asks) { s->asks = 1, ink_over(s->a, over_box(s)); return; }
    char id[ID], t[200], title[80];
    int row = s->row;
    memcpy(id, s->k.item[row].id, ID), menu_away(s);
    if (what == DO_RENAME) rename_begins(s, row);
    if (what == DO_SHARE_ALL) share_talk(s, id, s->work, keep_load(&s->k, id, s->work, DOC));
    if (what == DO_REMOVE) {
        kit_fit(KIT_BOLD, 30, s->k.item[row].title, 380, title, sizeof title), snprintf(t, sizeof t, "\u201C%s\u201D is in the trash.", title);
        if (wishes(s, GONE, id, "")) page_new(s, INK_STAY), say(s, t, id);
    }
}

/* ---- typing ---- */

static void typed(ink_app *a, int what, int count, int dx, int dy, const char *t) {
    sonnet *s = a->me;
    int n = (int)strlen(t), did = 1;
    double now = now_ms();
    awake(s);
    if (s->page == LIST) return;
    if (what == TYPED_KEY && !strcmp(t, "Cmd+c")) { if (s->menu_n && s->row < 0) words_do(s, DO_COPY); return; }
    menu_away(s);
    if (what == TYPED_ENTER) { if (s->page == RENAME) rename_ends(s, 1); else ask(s); return; }
    if (what == TYPED_KEY && s->page == TALK && (!strcmp(t, "PageUp") || !strcmp(t, "PageDown"))) { s->follow = -1, ink_go(a, a->place + (t[4] == 'U' ? -1 : 1) * (window_box(s).h - 2 * TALK_ROW)); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) did = text_put(&s->line, now, t, n);
    else if (what == TYPED_DELETE) text_back(&s->line, now, count > 0 ? count : 1);
    else if (what == TYPED_REPLACE) did = text_swap(&s->line, now, count, t, n);
    else if (what == TYPED_MOVE) text_step(&s->line, dx, dy);
    else if (!strcmp(t, "Cmd+v")) did = !s->clip.n || text_put(&s->line, now, s->clip.text, s->clip.n);
    else text_key(&s->line, now, t);
    if (!did && (n || s->clip.n)) say(s, "That's more than fits into this line.", "");
    typed_new(s);
    if (s->keys) keys_tell(s);
}

/* ---- fingers ---- */

static int back(ink_app *a) { /* one thing at a time, the last one first */
    sonnet *s = a->me;
    if (s->menu_n || s->holds || s->picks) menu_away(s);
    else if (s->page == RENAME) rename_ends(s, 0);
    else if (s->keys) keys_set(s, 0);
    else if (s->page == TALK && !s->from_outside) list_open(s);
    else return 0;
    return 1;
}
static void picked(sonnet *s, int which) { /* it stays open: often he changes both */
    if (which < 0) return;
    if (which < 16) s->which.model = which; else s->which.effort = which - 16;
    if (!choice_write(s->which)) fprintf(stderr, "claude: cannot keep what was chosen\n");
    ink_change(s->a, over_box(s)), ink_change(s->a, choice_box(s));
}
static void tapped(ink_app *a, int x, int y, int row) {
    sonnet *s = a->me;
    awake(s);
    box dark;
    int which, hit = sonnet_hit(s, x, y, row, &dark, &which);
    char id[ID];
    if (hit == HIT_YES) { do_item(s, DO_REMOVE); return; }
    if (hit == HIT_PICK) { picked(s, which); return; }
    if (hit != HIT_MENU && (s->menu_n || s->holds || s->picks)) { menu_away(s); return; }
    if (hit == HIT_UNDO) { memcpy(id, s->undo, ID), says_away(s), wishes(s, BACK, id, ""), page_new(s, INK_STAY); return; }
    if (hit != HIT_NONE) says_away(s);
    switch (hit) {
    case HIT_BACK: if (s->page == TALK && !s->from_outside) list_open(s); else if (s->page == RENAME) rename_ends(s, 0); else ink_leave(a); break;
    case HIT_NEW: talk_new(s); break;
    case HIT_CRAB: crab_tapped(s); break;
    case HIT_CHOICE: s->picks = 1, ink_over(a, over_box(s)); break;
    case HIT_STOP: snprintf(id, sizeof id, "%016llx", (unsigned long long)s->answering), tell(s, STOP, id); break;
    case HIT_CANCEL: case HIT_SAVE: rename_ends(s, hit == HIT_SAVE); break;
    case HIT_ROW: talk_opens(s, s->k.item[which].id, 0); break;
    case HIT_TYPE: text_place(&s->line, which), typed_new(s); if (s->keys) keys_tell(s); else keys_set(s, 1); break;
    case HIT_PAPER: keys_set(s, 0); break;
    case HIT_MENU: do_item(s, s->menu[which]); break;
    default: break;
    }
}
static box thing(ink_app *a, int x, int y, int row) { box dark; int which; sonnet_hit(a->me, x, y, row, &dark, &which); return dark; }
static void menu_open(sonnet *s, box thing, int row, const int *what, int n) { s->thing = thing, s->row = row, memcpy(s->menu, what, (size_t)n * sizeof *what), s->menu_n = n, ink_over(s->a, over_box(s)); }
/* A place on the paper, as the text counts it: the rows of a bubble stand further to the right. */
static void spot(const sonnet *s, int *x, int *row) { *row -= PAD, *x -= text_left(s->a) + talk_aside(&s->said, *row / TALK_ROW); }
static void held(ink_app *a, int x, int y, int row) {
    sonnet *s = a->me;
    awake(s);
    box dark, w = window_box(s);
    int which, hit = sonnet_hit(s, x, y, row, &dark, &which), a_, b_, c_;
    if (s->menu_n || s->holds || s->picks) return;
    word_away(s);
    if (hit == HIT_ROW) { menu_open(s, box_cut(kit_row_face((box){0, dark.y + w.y - a->place, ink_all(a).w, dark.h}), w), which, (const int[]){DO_RENAME, DO_SHARE_ALL, DO_REMOVE}, 3); return; }
    if (hit != HIT_PAPER || !s->said.t.len) return;
    text_news(&s->said.t, &a_, &b_, &c_), spot(s, &x, &row); /* what is old news is on the paper already */
    if (row >= 0 && text_hold(&s->said.t, x, row)) s->holds = 1, marks_new(s);
}
enum { MENU_NEEDS = 3 * 92 + 2 * 10 + 34 + 12 }; /* rows beside a thing, for a menu of three lines (KIT.menu_...) */
static box marked_box(const sonnet *s) { /* on the page, as far as he sees it */
    const text *t = &s->said.t;
    box w = window_box(s), g = ink_free(s->a);
    int a = text_row_of(t, t->mark_a), b = text_row_of(t, t->mark_b - 1), x0, x1, need = MENU_NEEDS, left = text_left(s->a), wide = text_wide(s->a), y = w.y + PAD - s->a->place;
    box r = box_cut((box){left, y + a * TALK_ROW, wide, (b - a + 1) * TALK_ROW}, w);
    if (r.y + r.h + need > g.h && r.y - need < 0) r = box_cut((box){left, y + b * TALK_ROW, wide, TALK_ROW}, w), a = b; /* more is chosen than leaves room beside it: at its end */
    if (a == b && text_row_mark((text *)t, a, &x0, &x1)) r.x += talk_aside(&s->said, a) + x0, r.w = x1 - x0;
    return r;
}
static void other(ink_app *a, const wire *m) {
    sonnet *s = a->me;
    awake(s);
    int x = m->at.x, row = m->at.y - window_box(s).y + a->place, ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL;
    if (s->holds) {
        spot(s, &x, &row);
        if (m->kind != WIRE_CANCEL && m->kind != WIRE_FORWARD && text_slide(&s->said.t, x, row)) marks_new(s);
        if (!ends) return;
        s->holds = 0, text_lift(&s->said.t);
        if (s->said.t.mark_a < s->said.t.mark_b && s->keys && ink_free(a).h < 2 * MENU_NEEDS) keys_set(s, 0); /* above the keys of a turned page there is no room for words and their menu */
        if (s->said.t.mark_a < s->said.t.mark_b) menu_open(s, marked_box(s), -1, (const int[]){DO_COPY, DO_ASK, DO_SHARE}, 3);
        return;
    }
    if (m->kind == WIRE_FORWARD) talk_beside(s, 1);
    if (m->kind == WIRE_DRAG_END && abs(m->at.w) >= 80 && abs(m->at.w) > 2 * abs(m->at.h)) talk_beside(s, m->at.w < 0 ? 1 : -1);
}
static void moved(ink_app *a, int place) { sonnet *s = a->me; awake(s); if (s->page == TALK && place != s->went) s->follow = -1; }

/* ---- from the computer ---- */

static int has(const char *doc, int n, const char *part) {
    const char *data;
    char name[16];
    for (int at = 0, k; keep_part(doc, n, &at, name, &data, &k);) if (!strcmp(name, part)) return 1;
    return 0;
}
static void talk_came(sonnet *s, const char *b, int n) {
    const char *data;
    char name[16], id[ID] = "";
    int at = 0, k, there = has(b, n, "title"), arrived = 0;
    if (!keep_part(b, n, &at, name, &data, &k) || strcmp(name, "talk") || k < 1 || k >= ID) return;
    memcpy(id, data, (size_t)k), id[k] = 0;
    for (at = 0; keep_part(b, n, &at, name, &data, &k);) if (!strcmp(name, "ask")) { int had = s->k.asks; keep_arrived(&s->k, strtoull(data, 0, 16)), arrived |= had != s->k.asks; }
    int same = s->page == TALK && !strcmp(id, s->id), as_before = same && !arrived && n == s->doc_n && !memcmp(b, s->doc, (size_t)n);
    if (!as_before) keep_talk(&s->k, id, b, there ? n : 0);
    if (arrived) for (int i = 0; i < s->k.wishes; i++) if (s->k.wish[i].what == GONE && !strcmp(s->k.wish[i].id, id)) wish_tell(s, &s->k.wish[i]); /* he removed it while this question waited */
    int waits = 0;
    for (int i = 0; i < s->k.asks; i++) waits |= !strcmp(s->k.ask[i].talk, id);
    if (same && !there && !waits && keep_find(&s->k, id) < 0) { list_open(s), say(s, "That talk isn't on your computer any more.", ""); return; }
    if (same && there && !as_before) memcpy(s->doc, b, (size_t)n), s->doc_n = n, s->fresh = 0, refresh(s);
    if (there && !strcmp(id, s->share)) s->share[0] = 0, share_talk(s, id, b, n);
}
static void piece(sonnet *s, uint64_t number, int at, const char *t) {
    int n = (int)strnlen(t, WIRE_TEXT);
    if (s->page != TALK || (s->answering && number != s->answering)) return; /* it belongs to another talk; what this one lacks comes with the talk itself */
    if (!s->answering) return;
    if (number != s->live || !at) s->live = number, s->now_n = 0;
    if (at < 0 || at > s->now_n || at + n > ANSWER) return;
    memcpy(s->now + at, t, (size_t)n), s->now_n = at + n;
    if (memchr(t, LOOKS, (size_t)n) && ink_saver(s->a) != 2) crab_does(s, CRAB_SEARCHES);
    if (!s->due) s->due = now_ms() + (ink_saver(s->a) ? SAVER_MS : SHOWS_MS), alarm_set(s);
}
static void numbered(sonnet *s, uint64_t number) { /* Ink has the question on its disk now, or it could not take it */
    int here = s->page == TALK && !strcmp(s->sent_id, s->id);
    if (!s->sent[0]) return;
    if (number) {
        keep_asked(&s->k, number, s->sent_id, s->sent, time(0));
        const char *at = strstr(s->typed, s->sent), *rest = at ? at + strlen(s->sent) : s->typed; /* what he has typed since stays */
        rest += strspn(rest, " ");
        if (here) text_set(&s->line, rest, (int)strlen(rest)), typed_new(s), draft_keep(s), s->fresh = 0, s->follow = 0, refresh(s);
        if (here && s->keys) keys_tell(s);
    } else say(s, "This couldn't be sent. Please try again.", "");
    s->sent[0] = 0;
}
static void asked_is(ink_app *a, const wire *m) { /* what becomes of a question */
    sonnet *s = a->me;
    uint64_t number = (uint64_t)(uint32_t)m->more << 32 | (uint32_t)m->id;
    if (m->kind == WIRE_ASK_NUMBER) numbered(s, number);
    else if (m->kind == WIRE_ASK_PIECE) piece(s, number, m->value, m->text);
    else if (m->kind == WIRE_ASK_DONE) {
        wants_list(s, SAY_TALKS, "");
        for (int i = 0; i < s->k.asks; i++) if (s->k.ask[i].number == number && strcmp(s->k.ask[i].talk, s->id)) tell(s, SAY_TALK, s->k.ask[i].talk);
        if (s->page == TALK && !s->fresh) tell(s, SAY_TALK, s->id);
    }
}
/* How much of his account is used. It is kept, so that it stands there at once the next time, without the computer too. */
static int used_read(account *u, const char *t, int n) {
    char word[8], line[80];
    long a, b;
    *u = (account){.five = -1, .week = -1};
    for (int at = 0, k; at < n; at += k + 1) {
        for (k = 0; at + k < n && t[at + k] != '\n';) k++;
        snprintf(line, sizeof line, "%.*s", k, t + at);
        const int got = sscanf(line, "%7s %ld %ld", word, &a, &b);
        if (got == 2 && !strcmp(word, "at") && a > 0) u->at = a;
        else if (got == 3 && a >= 0 && a <= 100 && b >= 0) { if (!strcmp(word, "five")) u->five = (int)a, u->five_at = b; else if (!strcmp(word, "week")) u->week = (int)a, u->week_at = b; }
    }
    return u->at && (u->five >= 0 || u->week >= 0);
}
static void used_came(sonnet *s, const char *t, int n) {
    account u;
    if (!used_read(&u, t, n)) return; /* it is not known: what we have stays */
    const int had = use_rows(s);
    keep_write(&s->k, "usage", t, n), s->used = u;
    if (s->page != LIST) return;
    if (had) ink_rows(s->a, 0, USE_H); /* only the numbers are new */
    else { if (s->menu_n && s->row >= 0) menu_away(s); paper_new(s, INK_STAY); } /* the rows move down */
}
static void talked(ink_app *a, int type, const char *t, int n) {
    sonnet *s = a->me;
    int was = s->computer;
    if (type <= 2) {
        s->computer = type > 0;
        if (s->computer) connected(s); else s->expects = 0;
        if (s->share[0] && !s->computer) s->share[0] = 0, share_talk(s, "", "", 0);
        if (was == s->computer) return;
        if (s->page == LIST) page_new(s, INK_STAY); else refresh(s), ink_change(a, (box){0, 0, ink_all(s->a).w, TOP});
    } else if (n >= DOC) return;
    else if (type == SAY_TALKS) {
        if (s->expects) s->expects--;
        if (!s->expects) keep_granted(&s->k);
        if (s->menu_n && s->row >= 0) menu_away(s); /* its row may be somewhere else now */
        keep_list(&s->k, t, n);
        if (s->page == LIST) paper_new(s, INK_STAY); else if (s->page == RENAME) ink_change(a, says_box(s));
    } else if (type == SAY_TALK) talk_came(s, t, n);
    else if (type == SAY_USAGE) used_came(s, t, n);
}
static int take(int fd, char *to, int room) { int n = 0; for (ssize_t r; fd >= 0 && n < room && (r = pread(fd, to + n, (size_t)(room - n), n)) > 0;) n += (int)r; return n; }
static void clip(ink_app *a, int fd) { sonnet *s = a->me; int n = take(fd, s->work, s->room); if (n < s->room) clip_read(&s->clip, s->work, n); }

/* ---- coming and going ---- */

/* "talk LIST_PLACE KEYS OUTSIDE ID", or "list" */
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    sonnet *s = a->me;
    s->here = s->asleep = s->picks = 0, s->nap = 0, s->crab = s->hunt = (crab_play){0}, draft_keep(s);
    if (s->page == TALK && (!s->fresh || s->line.len || s->k.asks)) snprintf(place, WIRE_TEXT, "talk %d %d %d %s", s->list_place, s->keys, s->from_outside, s->id);
    else snprintf(place, WIRE_TEXT, "list");
}
static int wide_now(const sonnet *s) { return text_wide(s->a) - TALK_LESS; }
/* He has turned the page: the same words stand at its top, or the last question, while the page goes along with its answer. */
static void turned(sonnet *s) {
    int place = s->a->place, at = 0, end;
    menu_away(s), word_away(s);
    if (s->page == TALK) words_take(&s->top, &s->said.t, PAD, place);
    if (s->follow >= 0) text_row(&s->said.t, s->follow / TALK_ROW, &at, &end);
    talk_shape(&s->said, wide_now(s));
    if (s->follow >= 0) s->follow = row_of(s, at) - PAD;
    page_new(s, s->page == TALK ? words_place(&s->top, &s->said.t, PAD) : place), s->top.place = s->a->place;
}
static void show(ink_app *a, const char *place, int kind) {
    sonnet *s = a->me;
    char id[ID + 2];
    int list, keys, outside, here = a->place;
    ink_can_turn(a, 1);
    if (s->said.t.width != wide_now(s)) turned(s);
    if (ink_file_given(a, id, sizeof id) && keep_id(id)) talk_opens(s, id, 0), s->from_outside = 1; /* begun in the sheet "Ask" */
    else if (kind == WIRE_NEW && sscanf(place, "talk %d %d %d %64s", &list, &keys, &outside, id) == 4 && keep_id(id)) {
        s->keys = keys == 1, talk_opens(s, id, 0), s->fresh = !s->doc_n && !s->k.asks && keep_find(&s->k, id) < 0, s->from_outside = outside == 1, s->list_place = list;
        if (here != s->went) s->follow = -1, page_new(s, here);
    } else if (kind == WIRE_NEW) page_new(s, here);
    else if (s->keys) keys_tell(s);
    if (!s->here && !ink_saver(a)) { crab_does(s, CRAB_WAVES); if (hunts(s)) crab_begin(&s->hunt, CRAB_SEARCHES, 3, now_ms()); alarm_set(s); }
    s->here = 1, awake(s);
    ink_talk(a, LINE_ASK, 0, ""); /* the answer says whether the computer is there, and then we ask it for all that may have changed */
}
static void timer(ink_app *a) {
    sonnet *s = a->me;
    double now = now_ms();
    const int move = s->crab.move - 1;
    if (crab_goes(&s->crab, now)) ink_change(a, crab_box(move)), s->asleep = move == CRAB_SLEEPS && !s->crab.move;
    if (s->nap && now >= s->nap) { s->nap = 0; if (s->page != RENAME) crab_does(s, CRAB_SLEEPS); }
    if (crab_goes(&s->hunt, now)) { const box b = hunt_box(s); ink_rows(a, b.y, b.y + b.h); }
    if (s->word_until && now >= s->word_until) word_away(s);
    if (s->says_until && now >= s->says_until) says_away(s);
    if (s->due && now >= s->due) grows(s);
    alarm_set(s);
}
static void quit(ink_app *a) { draft_keep(a->me); }

int main(void) {
    static ink_app a;
    static sonnet s;
    s.a = &a, s.which = choice_read(), s.room = TEXT_MOST + 2 * CLIP_SIDE + 4096;
    kit_open(from_env("INK_FONTS", "/root/chalk/fonts")); /* the rows of a talk are measured before ink_run() */
    if (!keep_open(&s.k, from_env("INK_SONNET_OWN", "/root/chalk/sonnet-own")) || !talk_open(&s.said, TEXT_MOST) || !text_open(&s.line, ASK_MOST, TEXT_ONE_LINE) || !clip_open(&s.clip, TEXT_MOST) || !clip_open(&s.out, TEXT_MOST)) return 1;
    if (!(s.doc = malloc(DOC)) || !(s.now = malloc(ANSWER)) || !(s.work = malloc((size_t)s.room)) || !(s.spare = malloc((size_t)s.room))) return 1;
    if (!used_read(&s.used, s.work, keep_read(&s.k, "usage", s.work, s.room))) s.used = (account){0};
    return ink_run(&a, &(ink_calls){.show = show, .draw = sonnet_draw, .strip = sonnet_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .typed = typed, .other = other, .moved = moved, .hide = hide, .quit = quit,
        .timer = timer, .clip = clip, .asked = asked_is, .talked = talked, .send = send_page}, &s);
}
