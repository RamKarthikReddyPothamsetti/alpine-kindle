"""The screens as pictures: python3 shots.py FOLDER_WITH_THE_PROGRAMS WHERE_TO"""
import sys
from app import *
bin, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); os.makedirs(out, exist_ok=True)
for look in ('light', 'dark'):
    s = Books(bin, dark=look == 'dark'); pic = lambda name: s.picture('%s/%s-%s.png' % (out, name, look))
    s.open(); s.book('OS_lecture_4.pdf'); [s.next() for i in range(3)]; pic('slide'); s.tap(536, 700); pic('menu'); s.tap(890, 70); pic('letters'); s.back(); s.back() # back once: only the letters
    s.book('Course notes.pdf'); s.next(); s.swipe(300, 600, 700, 660, 300, hold=.75); pic('passage'); s.tap(520, 930); s.tap(400, 635); pic('highlight'); s.tap(520, 720); s.rests(); s.type('Ask'); s.type(' why'); s.rests(); pic('note'); s.back()
    s.hold(200, 107); pic('word'); s.tap(200, 380); s.rests(); pic('card'); s.tap(500, 200)
    s.tap(536, 1000); s.tap(1000, 70); s.tap(172, 312); s.rests(); pic('marks'); s.hold(400, s.row(0)); pic('marks-menu'); s.back(); s.back(); s.back(); s.rests(); pic('shelf'); s.hold(400, s.row(1)); pic('shelf-menu'); s.tap(400, s.row(1) + 390); pic('shelf-sure'); s.back()
    s.end()
