# The mouse of his computer: what it meets
One idea: **the mouse is a finger.** `mouse.c` turns messages of the line into raw changes of the finger in slot TOUCH_MOUSE; touch/, the sheets, the keyboard and the apps do not know it from a real one.
Only three things are the mouse's own: the arrow, the wheel, and that an edge means nothing to it. Tests: `test/mouse_test.c` (a clock of its own, pretend display), `test_mouse` in `test/test_ink.py` (real programs, real line).

| Situation | What happens |
| :-- | :-- |
| press, move, lift; long press; choosing words by dragging; double tap | the same gestures as a finger's, from the same code |
| a press on a sheet, a card, a key, the time line of a film, the canvas of Sketch | the same: they get gestures, or raw changes (keys) |
| a press while a sheet opens or an app starts | Ink's rule for fingers (`too_early`): it cannot be meant for the new page |
| a drag that begins at an edge | an ordinary drag, never Back, Home, a sheet |
| a click in the highest 8 rows | the Control Panel. Esc (the right button) is Back, but in the Terminal it is for the shell; Cmd+h is Home |
| the pointer goes on beyond the page | it stays at the edge |
| a slow line, 200 messages at once after a pause | each message says when it happened, and while the button is down the finger's time goes on only with the messages: a late lift is no long press. The arrow is drawn once. An app hears at most 32 steps of one drag at once, then the last |
| the line breaks, the switch ends, another computer comes, 5 s without a sign while the button is down | CANCEL: nothing is pressed |
| a real finger lands | the mouse's finger is cancelled at once, and its button means nothing until it is pressed again |
| the app paints under the arrow; a sheet opens over it; the page scrolls; dark mode | the arrow is laid into what goes to the display and taken out again, so the page itself never has it |
| over a film | it is laid into the film's own dots, as what OVER names |
| a turned page | it moves as he sees it; when the page turns, it stays where it is on the glass |
| the page under its track needs its slow finish (0.35 s) | only when the mouse has rested for 3.5 s: a movement that begins finds a free display |
| the display is busy under the arrow | one picture at a time: the next goes when the last one stands still, with the newest place |
| wheel over a paper, over a paper in a sheet, over a page that scrolls itself (an app gets a drag), over the canvas, the keys, the cards | rolls; rolls; the app's drag, up and down only; nothing; nothing; nothing |
| sleep, waking, an old app | the arrow and the finger go; what comes meanwhile is dropped |
| nobody uses it | no timer, no refresh |
