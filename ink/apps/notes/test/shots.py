"""The screens as pictures: python3 shots.py FOLDER_WITH_THE_PROGRAMS WHERE_TO"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ink import *
N = [('a.txt', 'Kindle ideas\nPages should open in one tap, not in three.\nAsk the Mac for the big pictures, draw the small ones here.\n\nFor the house: somebody who waters the plants?'),
     ('b.txt', 'Groceries\nMilk, bread, coffee, apples'), ('c.txt', 'Back to campus\nPack the charger and the spare cable.'), ('d.txt', 'Reading list\nThree Easy Pieces, chapter 5 to 9'), ('e.txt', '\nfork() returns twice. Once in each.')]
bin, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
for look in ('light', 'dark'):
    s = Sim(bin, N, dark=look == 'dark'); s.write('d.txt', N[3][1], time.time() - 90000); s.write('e.txt', N[4][1], time.time() - 700000)
    pic = lambda name: s.picture('%s/%s-%s.png' % (out, name, look))
    s.open(); pic('list')
    s.swipe(800, 500, 400, 505); pic('swiped'); s.tap(920, 500); pic('sure'); s.tap(100, 1300)
    s.hold(400, 300); s.tap(400, 690); pic('choosing'); s.back()
    s.tap(400, 300); pic('note')
    s.swipe(200, 380, 330, 430, 300, hold=.75); pic('marked'); s.tap(900, 1000)
    s.type('s'); s.rests(); pic('keys')
    s.tap(920, 120); pic('note-sure'); s.end()
