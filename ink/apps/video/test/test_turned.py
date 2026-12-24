"""Video turned a quarter: the list, and the way from it to a film and back. The real app with turned/stand.c in the place of Ink (../test.sh builds it), so without a film that moves.
   test_turned.py PROGRAM      ends with "N checks, M failed" """
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../turned'))
import turned
from turned import App, ok, turns
a = App(os.path.abspath(sys.argv[1])); a.do('show', 'talk 1 ')
for i in range(12): a.say('talk 32 film%d\t%d\t%d\t0\tFilm number %d' % (i, 600000 + 60000 * i, 5000 * i, i)) # as host/film/film.py says it
a.say('talk 33 '); upright = a.page(); a.do('go 700'); turns(a, 'the list'); a.do('go 0', 'turn 1'); wide = a.page()

a.do('hold 700 500'); ok(a.state()['cover'] and a.page() != wide, 'a question beside a row of the turned list'); a.do('turn 0', 'turn 1'); ok(not a.state()['cover'] and a.page() == wide, 'it goes when he turns the page')
a.do('tap 1400 500'); film = a.page(); ok(a.state()['turned'] and not a.state()['high'] and film != wide, 'a tap at the right end of a row opens the film, sideways'); a.do('back'); ok(a.page() == wide, 'back: the list, sideways')
a.do('turn 0', 'tap 400 500', 'turn 1'); ok(a.page() == film, 'opened upright and turned then, it is the same page'); a.do('turn 0', 'back'); ok(a.page() == upright, 'turned back in the film: the list is upright again')
a.end(); print('%d checks, %d failed' % (turned.checks, turned.failed)); sys.exit(turned.failed > 0)
