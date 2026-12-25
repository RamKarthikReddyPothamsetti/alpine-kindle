#!/usr/bin/env python3
"""Stands in for the `claude` program in the tests: takes what answer.py gives it and answers as `claude -p --output-format stream-json` does. The last word of the
question says how: search, far (a long search), limit, nothing, crash, slow (a word every 0.2 s), silent, long, mixed; usage: he says how much of the account is used. What it was given is written to claude.log in its HOME."""
import json, os, sys, time
def out(o): sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
def bit(t): out({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}}})

m = json.loads(sys.stdin.readline())["message"]["content"]
text = m[-1]["text"]; pictures = [c["source"]["data"] for c in m if c["type"] == "image"]
side = os.environ["HOME"]                       # all it is given of the world outside: answer.py passes on HOME, PATH, USER and LANG only
with open(os.path.join(side, "claude.log"), "a") as f: f.write(json.dumps({"args": sys.argv[1:], "text": text, "pictures": pictures, "env": sorted(os.environ), "cwd": os.listdir("."), "pid": os.getpid()}) + "\n")
act = text.split()[-1].strip("?.")
out({"type": "system", "subtype": "init"})
if act == "usage": out({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.41, "resetsAt": int(time.time()) + 7200}, "seven_day": {"utilization": 0.29, "resetsAt": int(time.time()) + 300000}}}})
if act == "limit": out({"type": "result", "subtype": "success", "is_error": True, "result": "You have hit your usage limit"}); sys.exit(1)
if act == "crash": bit("The beginning. "); sys.exit(3)
if act in ("search", "far"):
    bit("Let me look."); out({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "tool_use", "name": "WebSearch"}}}); time.sleep(.8 if act == "search" else 6)
    out({"type": "stream_event", "event": {"type": "message_start"}}); bit("It is 7.4, says [LWN](https://lwn.net/x)."); out({"type": "result", "subtype": "success", "is_error": False, "result": "x"}); sys.exit(0)
if act == "nothing": out({"type": "result", "subtype": "success", "is_error": False, "result": "Only at the end."}); sys.exit(0)
if act == "silent": time.sleep(60)
if act == "slow":
    for i in range(60): bit("word%d " % i); time.sleep(.2)
if act == "long":
    for i in range(60): bit("Sentence number %d says something about bread, butter and the weather in the hills.\n\n" % i)
if act == "mixed": # what an answer can hold
    bit("# Mixed\n\n```c\nint main(void) { return 0; } /* **not** bold */\n```\n\n| Town | People |\n|---|---|\n| Oslo | 700 000 |\n| Bergen | 290 000 |\n\n- one\n  - two\n    - three\n\n1. first\n2. second\n\n")
    bit("$E = mc^2$ and a_1 * b_2 \u2264 \u221a2 \u00d7 \u03c0 \u2211\n\nHappy \U0001F600\U0001F468\u200d\U0001F469\u200d\U0001F467 \u2764\ufe0f end.\n\n\u0c28\u0c2e\u0c38\u0c4d\u0c15\u0c3e\u0c30\u0c02 \u0c2e\u0c40\u0c30\u0c41 \u0c0e\u0c32\u0c3e \u0c09\u0c28\u0c4d\u0c28\u0c3e\u0c30\u0c41\n\n\u0928\u092e\u0938\u094d\u0924\u0947 \u0926\u0941\u0928\u093f\u092f\u093e\n\n" + "Donaudampfschifffahrt" * 12 + "\n\nThe end.")
    out({"type": "result", "subtype": "success", "is_error": False, "result": "x"}); sys.exit(0)
bit("## A **short** answer\n\nIt means ")
time.sleep(.3); bit("*this*, and:\n\n- bread\n- butter")
out({"type": "result", "subtype": "success", "is_error": False, "result": "x"})
