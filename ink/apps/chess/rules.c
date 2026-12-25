/* rules.c: see rules.h. Small and plain: a board of 64 squares; a move is allowed when the own king is not in check after it. */
#include "rules.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const signed char HOPS[8][2] = {{1, 2}, {2, 1}, {2, -1}, {1, -2}, {-1, -2}, {-2, -1}, {-2, 1}, {-1, 2}}; /* file, rank */
static const signed char RAYS[8][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};     /* four straight, four slanted */
static const char LETTER[] = " PNBRQK";

static int step(int square, int file, int rank) { int f = (square & 7) + file, r = (square >> 3) + rank; return f < 0 || f > 7 || r < 0 || r > 7 ? -1 : r * 8 + f; }
static int attacked(const board *b, int square, int black) { /* by black, or by white */
    const int s = black ? -1 : 1;
    for (int d = -1; d < 2; d += 2) { int q = step(square, d, -s); if (q >= 0 && b->at[q] == s * PAWN) return 1; }
    for (int i = 0; i < 8; i++) { int q = step(square, HOPS[i][0], HOPS[i][1]); if (q >= 0 && b->at[q] == s * KNIGHT) return 1; }
    for (int i = 0; i < 8; i++)
        for (int q = step(square, RAYS[i][0], RAYS[i][1]), n = 1; q >= 0; q = step(q, RAYS[i][0], RAYS[i][1]), n++) {
            const int p = b->at[q] * s;
            if (!p) continue;
            if (p == QUEEN || p == (i < 4 ? ROOK : BISHOP) || (p == KING && n == 1)) return 1;
            break;
        }
    return 0;
}
int chess_king(const board *b, int black) { for (int i = 0; i < 64; i++) if (b->at[i] == (black ? -KING : KING)) return i; return -1; }
int chess_check(const board *b) { return attacked(b, chess_king(b, b->black), !b->black); }

void chess_do(board *b, move m) {
    const int s = b->black ? -1 : 1, p = b->at[m.from] * s, taken = b->at[m.to];
    b->quiet = p == PAWN || taken ? 0 : (short)(b->quiet + 1);
    if (p == PAWN && m.to == b->passed) b->at[m.to - 8 * s] = NONE;
    b->at[m.to] = (signed char)(m.becomes ? m.becomes * s : b->at[m.from]), b->at[m.from] = NONE, b->passed = -1;
    if (p == KING && abs(m.to - m.from) == 2) { int right = m.to > m.from, rook = right ? m.from + 3 : m.from - 4; b->at[right ? m.from + 1 : m.from - 1] = b->at[rook], b->at[rook] = NONE; }
    if (p == PAWN && abs(m.to - m.from) == 16) /* only when a pawn stands beside it: so the same position is the same (three times) */
        for (int d = -1; d < 2; d += 2) { int q = step(m.to, d, 0); if (q >= 0 && b->at[q] == -s * PAWN) b->passed = (signed char)((m.from + m.to) / 2); }
    static const struct { signed char square, castle; } HOME[] = {{4, 3}, {0, 2}, {7, 1}, {60, 12}, {56, 8}, {63, 4}};
    for (int i = 0; i < 6; i++) if (m.from == HOME[i].square || m.to == HOME[i].square) b->castle = (signed char)(b->castle & ~HOME[i].castle);
    b->black = !b->black;
}
static int add(const board *b, move out[], int n, int from, int to, int becomes) {
    board after = *b;
    const move m = {(signed char)from, (signed char)to, (signed char)becomes};
    chess_do(&after, m);
    if (!attacked(&after, chess_king(&after, b->black), !b->black)) out[n++] = m;
    return n;
}
static int pawn_to(const board *b, move out[], int n, int from, int to) {
    if (to >> 3 != 0 && to >> 3 != 7) return add(b, out, n, from, to, 0);
    for (int p = QUEEN; p >= KNIGHT; p--) n = add(b, out, n, from, to, p);
    return n;
}
int chess_moves(const board *b, move out[CHESS_MOVES]) {
    const int s = b->black ? -1 : 1;
    int n = 0;
    for (int from = 0; from < 64; from++) {
        const int p = b->at[from] * s;
        if (p <= 0) continue;
        if (p == PAWN) {
            const int one = from + 8 * s, first = from >> 3 == (b->black ? 6 : 1);
            if (!b->at[one]) { n = pawn_to(b, out, n, from, one); if (first && !b->at[one + 8 * s]) n = add(b, out, n, from, one + 8 * s, 0); }
            for (int d = -1; d < 2; d += 2) { int to = step(from, d, s); if (to >= 0 && (b->at[to] * s < 0 || to == b->passed)) n = pawn_to(b, out, n, from, to); }
            continue;
        }
        if (p == KNIGHT) { for (int i = 0; i < 8; i++) { int to = step(from, HOPS[i][0], HOPS[i][1]); if (to >= 0 && b->at[to] * s <= 0) n = add(b, out, n, from, to, 0); } continue; }
        for (int i = p == BISHOP ? 4 : 0; i < (p == ROOK ? 4 : 8); i++)
            for (int to = step(from, RAYS[i][0], RAYS[i][1]); to >= 0 && b->at[to] * s <= 0; to = step(to, RAYS[i][0], RAYS[i][1])) {
                n = add(b, out, n, from, to, 0);
                if (b->at[to] || p == KING) break;
            }
        if (p != KING || attacked(b, from, !b->black)) continue;
        if (b->castle & (b->black ? BLACK_SHORT : WHITE_SHORT) && !b->at[from + 1] && !b->at[from + 2] && !attacked(b, from + 1, !b->black)) n = add(b, out, n, from, from + 2, 0);
        if (b->castle & (b->black ? BLACK_LONG : WHITE_LONG) && !b->at[from - 1] && !b->at[from - 2] && !b->at[from - 3] && !attacked(b, from - 1, !b->black)) n = add(b, out, n, from, from - 2, 0);
    }
    return n;
}

/* ---- in letters ---- */
int chess_fen(board *b, const char *t) {
    int file = 0, rank = 7;
    memset(b, 0, sizeof *b), b->passed = -1;
    for (; *t && *t != ' '; t++) {
        if (*t == '/') { if (file != 8 || !rank) return 0; file = 0, rank--; }
        else if (*t >= '1' && *t <= '8') { file += *t - '0'; if (file > 8) return 0; }
        else {
            const char *l = strchr(LETTER + 1, toupper((unsigned char)*t));
            if (!l || !*l || file > 7) return 0;
            b->at[rank * 8 + file++] = (signed char)((l - LETTER) * (isupper((unsigned char)*t) ? 1 : -1));
        }
    }
    char turn = 'w', castle[8] = "-", passed[4] = "-";
    int quiet = 0;
    sscanf(t, " %c %7s %3s %d", &turn, castle, passed, &quiet);
    b->black = turn == 'b', b->quiet = (short)quiet;
    b->castle = (signed char)((strchr(castle, 'K') ? 1 : 0) | (strchr(castle, 'Q') ? 2 : 0) | (strchr(castle, 'k') ? 4 : 0) | (strchr(castle, 'q') ? 8 : 0));
    if (passed[0] >= 'a' && passed[0] <= 'h') b->passed = (signed char)((passed[1] - '1') * 8 + passed[0] - 'a');
    return file == 8 && !rank && chess_king(b, 0) >= 0 && chess_king(b, 1) >= 0;
}
void chess_start(board *b) { chess_fen(b, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"); }
int chess_text(move m, char out[6]) {
    out[0] = (char)('a' + (m.from & 7)), out[1] = (char)('1' + (m.from >> 3)), out[2] = (char)('a' + (m.to & 7)), out[3] = (char)('1' + (m.to >> 3));
    out[4] = m.becomes ? (char)tolower(LETTER[(int)m.becomes]) : 0, out[5] = 0;
    return (int)strlen(out);
}
int chess_read(const board *b, const char *t, move *m) {
    move all[CHESS_MOVES];
    char is[6];
    for (int i = 0, n = chess_moves(b, all); i < n; i++) if (!strncmp(t, is, (size_t)chess_text(all[i], is)) && !isalnum((unsigned char)t[strlen(is)])) { *m = all[i]; return 1; }
    return 0;
}
void chess_name(const board *b, move m, char out[12]) {
    const int p = abs(b->at[m.from]), takes = b->at[m.to] || (p == PAWN && m.to == b->passed);
    char *o = out;
    if (p == KING && abs(m.to - m.from) == 2) o += snprintf(o, 6, m.to > m.from ? "O-O" : "O-O-O");
    else {
        if (p != PAWN) {
            move all[CHESS_MOVES];
            int others = 0, file = 0, rank = 0;
            for (int i = 0, n = chess_moves(b, all); i < n; i++)
                if (all[i].to == m.to && all[i].from != m.from && b->at[(int)all[i].from] == b->at[(int)m.from]) others = 1, file |= (all[i].from & 7) == (m.from & 7), rank |= all[i].from >> 3 == m.from >> 3;
            *o++ = LETTER[p];
            if (others && (!file || rank)) *o++ = (char)('a' + (m.from & 7));
            if (others && file) *o++ = (char)('1' + (m.from >> 3));
        } else if (takes) *o++ = (char)('a' + (m.from & 7));
        if (takes) *o++ = 'x';
        *o++ = (char)('a' + (m.to & 7)), *o++ = (char)('1' + (m.to >> 3));
        if (m.becomes) *o++ = '=', *o++ = LETTER[(int)m.becomes];
    }
    board after = *b;
    move unused[CHESS_MOVES];
    chess_do(&after, m);
    if (chess_check(&after)) *o++ = chess_moves(&after, unused) ? '+' : '#';
    *o = 0;
}

/* ---- a whole game ---- */
void game_start(game *g) { chess_start(&g->at[0]), g->n = 0; }
int game_do(game *g, move m) {
    if (g->n >= CHESS_LONG) return 0;
    g->did[g->n] = m, g->at[g->n + 1] = g->at[g->n], chess_do(&g->at[++g->n], m);
    return 1;
}
static int same(const board *a, const board *b) { return a->castle == b->castle && a->passed == b->passed && a->black == b->black && !memcmp(a->at, b->at, 64); }
int game_seen(const game *g, int n) {
    int seen = 0;
    for (int i = n - 2; i >= 0 && i >= n - g->at[n].quiet; i -= 2) seen += same(&g->at[i], &g->at[n]);
    return seen;
}
int game_over(const game *g) {
    const board *b = &g->at[g->n];
    move all[CHESS_MOVES];
    if (!chess_moves(b, all)) return chess_check(b) ? CHECKMATE : STALEMATE;
    if (game_seen(g, g->n) >= 2) return THREE_TIMES;
    if (b->quiet >= 100) return FIFTY_MOVES;
    int small = 0, other = 0, light = 0, dark = 0; /* knights, bishops by the colour of their squares, all the rest but kings */
    for (int i = 0; i < 64; i++) {
        const int p = abs(b->at[i]);
        if (p == KNIGHT) small++; else if (p == BISHOP) { if (((i >> 3) + i) & 1) light++; else dark++; } else if (p && p != KING) other++;
    }
    if (!other && ((small + light + dark <= 1) || (!small && (!light || !dark)))) return TOO_FEW;
    return g->n >= CHESS_LONG ? TOO_LONG : GOES_ON;
}
