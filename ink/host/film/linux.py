"""What only Linux needs. mac.py has the same names."""
import os
NOTES = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
STATE = os.path.join(NOTES, "chalk", "film")
LINE = os.path.join(NOTES, "chalk", "line")
PLACES = ["/usr/local/bin", "/usr/bin", os.path.expanduser("~/.local/bin")]
