"""The screens as pictures: python3 shots.py FOLDER_WITH_THE_PROGRAMS WHERE_TO"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import *
bin, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
STREAMS = os.path.dirname(os.path.abspath(__file__)) + '/streams/'
LOOKS = r'''printf '\033[1mbold\033[0m \033[4munderlined\033[0m \033[7minverse\033[0m \033[9mstruck\033[0m\n'; for i in 0 1 2 3 4 5 6 7; do printf "\033[3${i}m colour $i \033[9${i}m bright $i \033[0m \033[4${i}m ground $i \033[7m turned \033[0m\n"; done
printf '\342\225\255\342\224\200\342\224\254\342\224\200\342\225\256 \342\225\224\342\225\220\342\225\227 \342\226\220\342\226\233\342\226\210\342\226\210\342\226\210\342\226\234\342\226\214 \346\261\211\345\255\227 caf\303\251 e\314\201 \342\202\254 \342\206\222 \342\234\223 \342\227\217\n\342\224\202 \342\224\202 \342\224\202 \342\225\221 \342\225\221 \342\226\235\342\226\234\342\226\210\342\226\210\342\226\210\342\226\210\342\226\210\342\226\233\342\226\230\n\342\225\260\342\224\200\342\224\264\342\224\200\342\225\257 \342\225\232\342\225\220\342\225\235   \342\226\230\342\226\230 \342\226\235\342\226\235\n'
'''
for look in ('light', 'dark'):
    s = Term(bin, dark=look == 'dark'); pic = lambda name: s.picture('%s/%s-%s.png' % (out, name, look))
    open(s.home_dir + '/looks', 'w').write(LOOKS)
    s.open(); s.line('uname -m; ls /usr; . ./looks'); s.quiet(1); pic('shell')
    s.swipe(*at(2, 4), *at(12, 4), 300, hold=.75); pic('marked'); s.back(); s.tap(*PLUS); s.quiet(); s.line('cd hills; echo a second one'); s.tap(*PLUS); s.quiet(); s.line('sleep 99'); s.quiet(1); s.hold(*NAME); pic('menu'); s.tap(300, 270); pic('sure'); s.tap(700, 800)
    s.hold(*NAME); s.tap(300, 175); s.quiet(); pic('name'); s.back(); s.swipe(300, 600, 800, 600); s.back(); s.quiet(); pic('second')
    s.tap(500, 1200); s.line('stty -echo; clear; cat %svim.rec; sleep 9' % STREAMS); s.back(); s.quiet(1); pic('vim'); s.end()
