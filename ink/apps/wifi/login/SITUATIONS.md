# The login service: every situation it meets, and what it does

The service keeps one Wi-Fi with a web login page logged in. Nobody can try it on the real one before 4 January 2027, so each line below has a test
(`test/`; the id in front of a line stands in front of the name of its checks). The list was written before the code; the code and the tests were changed until each line was true.

What is known of the real page: any http address is answered with an address `https://HOST:PORT/fgtauth?HEX` (as a redirect, a script or a meta refresh);
that page has a form (hidden `4Tredir`, `magic`, a name field, a password field, sent with POST); the answer leads to `/keepalive?HEX`, which says
"Authentication refresh in 14398 seconds" and has a logout link. What is **not** known: whether opening the keepalive page lengthens the login.
So the service asks the keepalive page once, ten minutes before the end, and reads the number on it: if the number went up (or is still large), the page lengthens the login and
that is all; if it only counted down, it logs out and in again, as his Mac script does (every 4 h 50 min for six weeks). If the server ends a login earlier than the page says, the service
learns that (D2, D3) and logs out and in before that time.

The pieces: `page.py` reads one answer (a way on, a form, a logout link, a number, words of refusal). `net.py` makes one request, with one limit of time and one of size, and decides
about certificates. `link.py` listens to wpa_supplicant. `login.py` is the states and the clock. Nothing is written to disk but the state line and a short log: the address of the
keepalive page is as good as a password and lives in memory only (a restart gives three fresh tries and no memory of the login: it finds out that it is online, and logs in when the page shows).

The state line (one line, the Wi-Fi app shows it): `off`, `away`, `online`, `trying`, `in SECONDS`, `refused N`, `stopped`, `unclear`, `noanswer`, `badcert SHA256`, and one new word, `unsafe`
(the login page is on another server or not encrypted: nothing was sent).

## A. How the login page is reached (the answer to a plain http address)
| id | situation | the service |
|---|---|---|
| A1-A4 | redirect 301, 302, 303, 307, 308 with `Location` | follows it to the login page |
| A5 | `Location` is relative (`/fgtauth?X`) | resolved against the page that sent it; from the plain address that is another host, so `unsafe` |
| A6 | a 200 page with `window.location = "..."`, also `location.href=`, `location.replace(...)`, `\/` escapes | follows it |
| A7 | `<meta http-equiv=refresh content="0; url=...">` in any letter case | follows it |
| A8 | a 200 page without any hint (a hotel page, plain words) | `unclear`, nothing sent |
| A9 | the address is `http://HOST...` | `unsafe`, nothing sent |
| A10 | the address is on another host (also `https://HOST@other/`, `HOST.other/`) | `unsafe`; no connection to it, not even a name lookup |
| A11 | the same host in capitals, with a dot at the end | the same host |
| A12 | a chain of two redirects; a loop; more than 3 hops | chain followed; loop and too long: `unclear` |
| A13 | empty, broken or very long `Location` | `unclear` |
| A14 | the plain address answers 204, or 200 with "Success" | `online` |

## B. The form
| id | situation | the service |
|---|---|---|
| B1 | the fields of the real page | name and password in the fields found, hidden fields sent as they are |
| B2 | other field names (`user`/`pass`, `login`/`passwd`); other text fields | the text field just before the password field is the name; the others are sent as the page has them |
| B3 | a second and third hidden field, one without a value, one with `&`, `=`, `+`, quotes, UTF-8 | all sent, byte for byte |
| B4 | action relative (`/`, `login`, `?x`), empty, absolute | resolved against the form page |
| B5 | action is http, or another host | `unsafe`, nothing sent |
| B6 | method GET or missing (the password would be in the address) | `unsafe`, nothing sent |
| B7 | no form, a form without a password field, a form only in a script | `unclear` |
| B8 | two forms (a guest form first) | the one with the password field |
| B9 | capitals, single quotes, no quotes, comments, a form never closed | read all the same |
| B10 | name and password with `& % + = " ' <` and UTF-8 | arrive exactly as saved |
| B11 | the form page sets a cookie that the POST must send back | sent back, to that host only, only over https |
| B12 | a ticked box, an unticked one | the ticked one is sent |
| B13 | the form itself comes by plain http, its action points to the right https address | `unsafe`, nothing sent: the form must come from there, too |

## C. After the POST
| id | situation | the service |
|---|---|---|
| C1 | success by script to the keepalive page | `in END`; the number on the page sets the end |
| C2 | success by redirect (absolute or relative) | the same |
| C3 | wrong password: the form again | `refused 1`; five minutes later the second try, then the third, then `stopped`; no fourth try in two days |
| C4 | wrong password: a page with a sentence and no form | the same |
| C5 | a success clears the count | yes |
| C6 | `stopped`, then he changes the settings, or asks "now" | one fresh try (the app sends a datagram) |
| C7 | the service is started again (he switched it off and on) | that is something he did: the count starts again |
| C8 | the answer is a 500 page or empty | `unclear`; counts as a try (the server saw the password) |
| C9 | no answer to the POST (cut, silent) | not counted; tried again with back-off |
| C10 | the POST is answered but the plain address still shows the login page, and opens 3 s later | still `in`; looks up to 3 times, 2 s apart |
| C11 | the page after the login has no logout link | `unclear`, counted (the login may still have worked: the next look says `online`) |
| C12 | the answer to the POST leads to another host | not followed; `unsafe`; counted |

## D. Logged in already, or logged out in the middle
| id | situation | the service |
|---|---|---|
| D1 | online at the start (he logged in himself) | `online`, a look every 15 min, logs in when the page shows |
| D2 | the server ends every login after 1 h of a 4 h session | found at the next look (up to 15 min late), logs in at once; remembers that a login can last only so long |
| D3 | the same happens again | the logout and login come before that time: no more outage |
| D4 | no internet behind the login (the plain address is not answered after the login) | stays `in` |
| D5 | the plain address never lets us through after the login | `unclear` after three looks; the login is kept |

## E. Time
| id | situation | the service |
|---|---|---|
| E1 | 14398 s | asks the keepalive page 10 min before the end (not at 75 %) |
| E2 | the number goes back up (the page lengthens the login) | stays logged in, no logout, no second login, for three days |
| E3 | the number only counts down | logs out and in again at once; the new login is planned the same way |
| E4 | a time of 1200 s, of 3 days, of "0 seconds", of 99999999999, no number | at least 10 min, at most 7 days, 4 h without a number; a page that says 0 does not make a login every second |
| E5 | the Kindle sleeps 6 h (the wall clock jumps, the steady clock does not) | looks at once; the login is over: logs in; if it lives: the end moves with the sleep and is the same moment |
| E6 | the wall clock is wrong at the start and set later (a jump of years) | no loop and no new login; the keepalive page says what is left; `in END` is written again with the right clock |
| E7 | the wall clock is set back | nothing is done again; `in END` is written again |
| E8 | the end passes while on another Wi-Fi | back on the Wi-Fi: looks at the keepalive page, logs in |
| E9 | wake-ups in an hour: logged in and idle, away, stopped, no wpa_supplicant | measured over days of made-up time (see the report) |
| E10 | the Wi-Fi comes back after sleep, the address is not there yet, the first answers are missing | no `noanswer` for 45 s; tries every 3 s; says `away` while it is not connected |

## F. No answer, half an answer, too much (for every step: plain address, form, POST, keepalive page)
| id | situation | the service |
|---|---|---|
| F1 | connection closed at once, silent server | `noanswer` after 45 s from the start (30 s from the first failure later), back-off 5, 10, ... 300 s; never a refusal, never a count |
| F2 | answer cut in the head, in the body, in a chunk | the same; a page that is asked after the password is asked twice more, 2 s apart |
| F3 | a status line that is not HTTP, a head without end | the same |
| F4 | a body of 50 MB, or without end | stopped at 200 KB: `unclear` |
| F5 | an answer that drips a byte at a time | one limit of time for the whole request (net.py) |
| F6 | the server comes back | the next try succeeds and `noanswer` goes |
| F7 | the TLS handshake breaks, or the port speaks plain http | `noanswer` |

## G. Certificates (the password goes only where the certificate is valid or accepted)
| id | situation | the service |
|---|---|---|
| G1 | valid for the host | works |
| G2 | self-signed, no pin | `badcert HASH`, not one request sent (a second handshake only reads the hash) |
| G3 | the pin is that hash (capitals, colons, spaces) | works, over that same connection |
| G4 | the pin is another certificate's hash (the certificate changed) | `badcert NEWHASH` |
| G5 | expired, wrong name | `badcert`; works with the pin |
| G6 | the certificate changes in the middle of a login | `badcert` at the next request; works again when it is the old one |
| G7 | a valid new certificate while an old pin is set | works (valid or pinned) |
| G8 | a wrong clock makes a good certificate "not yet valid" | `badcert HASH`; the pin is the way out |

## H. The network
| id | situation | the service |
|---|---|---|
| H1 | another Wi-Fi, or none | `away`; no request at all |
| H2 | wpa_supplicant not running | `away`; looks again every 30 s; attached within 30 s of its start |
| H3 | the name has non-ASCII letters or escapes (`\x..`, `\"`, `\\`, `\t`) | compared as bytes |
| H4 | joined, no address yet | waits and asks every 3 s; says nothing wrong for 45 s; after that `noanswer` |
| H5 | disconnected and back (same or new address) | `away`, then one look |
| H6 | the network or the address changes after the form was read | no POST; `away` |
| H7 | another network with the same name (another gate) | `badcert` or `unsafe`; nothing sent |
| H8 | wpa_supplicant is started again | attached again at the next look; its events arrive again |
| H9 | scan results and other noise from wpa_supplicant | read and thrown away: nothing is asked |
| H10 | an answer from the socket that is garbage, or none | counts as "not connected" |

## I. The settings
| id | situation | the service |
|---|---|---|
| I1 | missing, broken, `"on": false`, wrong types, a very long value, nested very deep | `off`, ends with 0 |
| I2 | switched off in the middle | `off`, ends at once (the app sends a datagram) or at its next look; no more requests |
| I3 | the password changes while `stopped` or `refused` | one fresh try at once |
| I4 | the host changes while logged in | the old login is forgotten, the new host is looked at |
| I5 | the settings change between the form and the POST | no POST with the old password; looks again from the start |

## J. The process
| id | situation | the service |
|---|---|---|
| J1 | two started at once | the second ends with 3 and writes nothing |
| J2 | the state file cannot be written | keeps working, logs it |
| J3 | garbage in the state file; a `.tmp` left by a power loss; a write that does not finish | ignored and replaced; the old file stays whole |
| J4 | the log grows | cut to the newer half at 64 KB; the same line twice is written once |
| J5 | secrets, and a fault nobody foresaw | never in the log or the state: name, password, the digits after `?`; a fault is logged by its name only and the service goes on |
| J6 | SIGTERM | writes `off`, ends 0 |
| J7 | the file `STATE.now`, a datagram on `STATE.wake` | looks at once, without waiting for the next look; the file is removed |
| J8 | wrong arguments | ends with 2 |
| J9 | time and memory on the Kindle | measured, see the report |
| J10 | a fault that would make it ask without pause | never faster than once a second |
