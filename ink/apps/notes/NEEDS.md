# What Notes needs from Ink and cannot get yet

COPY, SHARE and CLIP are there since 22 Dec 2026 (app/PROTOCOL.md, core/share.c). Left:

- **ASK 16** (app says): as SHARE kind 0; opens the sheet "Ask Sonnet" over the page (FOUNDATION.md 3c). Notes would show "Ask" in the menu between Paste and Share. It comes with that sheet.

## Two smaller ones
1. **`void ink_go(ink_app *, int place)`**: scroll there, the rows are as they were (PAPER with kind 0 and `more` = place; roll.c can do that already). Today Notes has to call `ink_paper()`, and then all rows count as new: about three screens are painted again each time the cursor leaves the window.
2. **A thing over the page.** "Are you sure?" lies over the header and over the paper that scrolls. Notes paints its paper into the page meanwhile and tells Ink that there is no paper (`flat` in notes.c). It works without a blink, but every app with a list will want it. A page part that lies *over* the paper (PAPER with a box that is left out) would make it one line.
