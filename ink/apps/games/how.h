/* how.h: how each game is played, as our games do it (his, 25 Dec 2026: "a section for game rules and how to play in the games menu"). Whoever changes a rule in a game changes it here, too. */
#pragma once
enum { SECTIONS = 5 };
typedef struct { const char *head, *text; } how_part; /* \n: a new line */
static const how_part HOW[][SECTIONS] = {
    { /* Chess */
        {"Goal", "Attack the other king so that it can't get away. That is checkmate."},
        {"The pieces", "Rook: straight, as far as it likes.\nBishop: diagonally, as far as it likes.\nQueen: straight or diagonally, as far as it likes.\nKing: one square in any direction.\nKnight: two squares straight and one to the side. It jumps over pieces.\n"
                       "Pawn: one square forward, or two on its first move. It takes diagonally forward."},
        {"Special moves", "Castling: move the king two squares towards a rook, and the rook lands on its other side. Neither may have moved before, nothing may stand between them, and the king may not be in check, pass through "
                          "check or end in it.\nEn passant: a pawn that has just gone two squares can be taken by a pawn beside it, as if it had gone only one.\nA pawn that reaches the far side becomes a queen, rook, bishop or knight."},
        {"A draw", "The player to move has no move but isn't in check, the same position comes up three times, or fifty moves go by without a capture or a pawn move."},
        {"On the Kindle", "Tap a piece, then the square it should go to."},
    },
    { /* Cows and Buffalos */
        {"Goal", "Find the secret number. All its digits are different, and it may begin with 0."},
        {"The answers", "1c is a cow: one digit is right and in the right place.\n1b is a buffalo: one digit is right but in the wrong place.\nThe answer never says which digit it means."},
        {"An example", "The number is 4719 and you guess 4170. The 4 is in its place: 1c. The 1 and the 7 are in the wrong places: 2b."},
        {"Ways to play", "Only you: you look for the Kindle's number.\nBoth: the Kindle looks for yours as well, turn by turn, and the first to find it wins.\n2 players: each types a secret number while the other one looks away."},
    },
    { /* Dots and Boxes */
        {"Goal", "Close more boxes than the others."},
        {"Your turn", "Tap between two dots to draw a line. If your line closes a box, the box is yours and you draw another line."},
        {"The end", "The game ends when every line is drawn. The most boxes win."},
        {"Good to know", "Don't draw the third side of a box: the next player closes it. Near the end, when you have to give something away, give away the shortest row of boxes."},
    },
    { /* Barrier */
        {"Goal", "Be the first to reach the other side of the board."},
        {"Your turn", "Either step one square forward, back or to the side, or put up a wall. A wall is two squares long, and nobody can walk through it. Each player has ten."},
        {"Walls", "Tap a gap between the squares to see the wall, and tap it again to put it up. Walls may not cross, and both players must always have a way left to the other side."},
        {"Face to face", "When the other pawn is right next to you, you may jump over it. If a wall or the edge is behind it, you go to the square beside it."},
    },
    { /* Ludo */
        {"Goal", "Bring all four pieces around the board and home before the others do."},
        {"Your turn", "Tap the die. A six brings a piece out. Pieces that may go have a frame, and a ring shows where they would land. If there is only one way to go, the piece goes by itself. You need the exact number to get home."},
        {"Another roll", "You roll again after a six, after you send a piece back, and when one of yours gets home. Three sixes in a row end your turn."},
        {"Sent back", "Land on another player's piece, and it goes back to its start. Nobody can be sent back from a square with a star or from the square where a player's pieces come out."},
    },
    { /* Tic-Tac-Toe */
        {"Goal", "Get three of your marks in a row: across, down or diagonally."},
        {"Your turn", "Tap a free square to put your mark there. X begins, then you take turns. When you play again, the other one begins."},
        {"The end", "Three in a row win. If all nine squares are full and nobody has three, it is a draw. If both play well, it is always a draw."},
    },
};
