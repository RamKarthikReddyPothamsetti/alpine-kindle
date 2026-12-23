"""Stands in for ../host/ask/answer.py in the tests of the line: line.py starts it in a folder that holds the parts of the ask as files (question, passage, around, source, picture);
what it prints is the answer, and it goes to the Kindle while it is being printed."""
import os, sys, time

got = {n: open(n, "rb").read() for n in sorted(os.listdir("."))}
print("You asked: %s\n" % got.get("question", b"").decode("utf-8", "replace"), flush=True)
time.sleep(float(os.environ.get("STANDIN_WAIT", ".2")))
print("With it came: %s." % ", ".join("%s (%d bytes)" % (n, len(d)) for n, d in got.items()))
sys.exit(0)
