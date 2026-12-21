# AI chat: contract between the Mac half and the Kindle app (20 Dec 2026; SPEC.md section 5, "AI", first version: Claude only)
The Mac runs the owner's own `claude` program (command line, signed in there); the Kindle shows the talk and takes the typing. Without the Mac the app shows the old talks, read only.

## 1. The line
The app connects to 127.0.0.1:18082 on the Kindle; our ssh leads that to the Mac's Unix socket `run/ai.sock` (companion/link.py, class Link, port=18082). Both ways: lines of UTF-8 JSON, one object a line, at most 64 KB, ended by \n.
App to Mac:
- `{"do":"hello","v":1}` first. `{"do":"list"}`. `{"do":"open","id":ID}`. `{"do":"new"}`
- `{"do":"ask","id":ID,"text":TEXT}`: a question in this talk (1 to 8,000 characters). Only one question runs at a time in all. `{"do":"stop"}`: end the answer now; what came so far is kept
- `{"do":"remove","id":ID}`: the talk goes to the folder `gone/`, it is never deleted
Mac to app:
- `{"is":"list","talks":[{"id":ID,"title":T,"when":UNIX_SECONDS}]}` newest first, at most 200. `{"is":"talk","id":ID,"title":T,"turns":[{"who":"me"|"ai","text":TEXT}]}` (long talks: the last 40 turns, "more":true)
- `{"is":"piece","id":ID,"text":TEXT}`: the next bit of the answer, as it comes (collected for 250 ms, so that the display can follow). `{"is":"done","id":ID,"ok":true|false,"why":TEXT}`
- `{"is":"say","text":TEXT}`: a short notice in plain English
TEXT from the AI is plain text with light marks only: the Mac turns Markdown into: headings on lines of their own starting with `# `, lists with `- ` or `1. `, code lines starting with 4 spaces; bold, italics, links, tables and HTML become plain text.

## 2. The Mac half: companion/ai.py, `alpine airun` (like `videorun`: a lock and a log line at the start; the log never holds text of talks)
- Talks: one JSON file each in `run/ai/` (0600, folder 0700), written tmp + fsync + rename after every turn. Title: the first 60 characters of the first question.
- The answer comes from a child: `claude -p --output-format stream-json --verbose --include-partial-messages --tools "" --strict-mcp-config --setting-sources "" --system-prompt TEXT`, the question (with the talk so far) on its standard input, in an empty folder of its own,
  with a clean environment (HOME, PATH, USER, LANG only). ALPINE_CLAUDE names another program for the tests. Options also: `--model sonnet` (ALPINE_AI_MODEL names another; easy on his limit) and `--no-session-persistence` (his own list of talks stays clean). The system prompt: short answers for a small e-ink screen, plain words, no tables.
- No answer within 60 s, a program that is missing, a limit that is used up, no network: `done` with ok false and one plain sentence. `stop`, a lost app, TERM and INT end the child and its group at once; none is ever left.

## 3. The app: apps/ai/ai.c (`/root/apps/ai`), built like apps/web/web.c on ui.h, kbd.h, gest.h, list.h
- First page: the talks (title, day), a row "New talk" on top; scrolls with the finger; hold a row: "Remove" with a second tap to confirm. Back = swipe to the right, as everywhere.
- A talk: text scrolls with the finger (A2 while it moves, clean when it rests); his questions are set in bold with a thin line above, answers in the reading font at 34 px, code in the mono font. New pieces are added at the bottom in A2, at most 4 times a second; the page follows only
  while he is at the bottom. Below: a one-line field; a tap opens our keyboard (kbd.h: space bar slide, hold delete, all as in Web); Enter sends. While an answer comes the field shows "Stop".
- Talks seen are kept in /mnt/us/linux/ai/ID.txt (tmp + fsync + rename, newest 50) and can be read without the Mac; then the field says "The Mac is not there".
- Pieces may cut a word, never a character. Nothing blocks a touch for more than 50 ms: layout of a long talk is done once and then only for what is new.
