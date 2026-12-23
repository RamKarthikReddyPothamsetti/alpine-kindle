"""What only a Mac needs. linux.py has the same names."""
import os
STATE = os.path.expanduser("~/Library/Application Support/Chalk/film")
LINE = os.path.expanduser("~/Library/Application Support/Chalk/line")      # where `line serve` keeps its door
PLACES = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]                # a program that the system starts has no PATH of his
