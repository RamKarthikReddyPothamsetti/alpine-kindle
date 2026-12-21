#!/usr/bin/env python3
"""A resting finger trembles: a hold with moves of a few dots must still select the word (his report, 21 Dec 2026: "long pressing words to
select them itself doesnt work in books"); a real drag must not. Self-written."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = sys.argv[:1]
import test_books_blackbox as b

CHECKS, FAILS = 0, []
for name, mv, want in (('a still finger', [], True),
                       ('a finger that trembles 2 to 3 dots', ['wait 120', 'move 262 367', 'wait 130', 'move 260 364', 'wait 100', 'move 261 366'], True),
                       ('a finger that trembles up to 20 dots', ['wait 100', 'move 275 380', 'wait 150', 'move 250 350'], True),
                       ('a real drag of 60 dots', ['wait 120', 'move 260 430'], False)):
    r = b.Run('tremble', ['wait 600', 'down 260 365'] + mv + ['wait 650', 'up', 'wait 700', 'look card', 'wait 200'])
    got = b.has_card(r.shots.get('card'))
    CHECKS += 1
    if got != want:
        FAILS.append(name)
        print(f'FAIL {name}: the dictionary card opens = {got}, wanted {want}')
print(f'{CHECKS} checks, {len(FAILS)} failed')
sys.exit(1 if FAILS else 0)
