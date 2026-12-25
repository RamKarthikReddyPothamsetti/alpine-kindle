"""people.py PROGRAM(people_test) NET MAIA.pb.gz [GAMES]: our net against lc0 (brew install lc0) in random games: every allowed move, how likely. Last line: "N checks, M failed"."""
import random, re, subprocess, sys
ours, net, maia, games = sys.argv[1], sys.argv[2], sys.argv[3], int((sys.argv + ['6'])[4])
lc0 = subprocess.Popen(['lc0', '--weights=' + maia, '--verbose-move-stats', '--policy-softmax-temp=1.0', '--minibatch-size=1', '--threads=1'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
def theirs(moves):
    print('ucinewgame\nposition startpos' + (' moves ' + ' '.join(moves) if moves else '') + '\ngo nodes 1', file=lc0.stdin, flush=True); out = {}
    for line in lc0.stdout:
        m = re.match(r'info string (\S+) .*\(P: *([\d.]+)%\)', line)
        if m and m.group(1) != 'node': out[m.group(1)] = float(m.group(2))
        if line.startswith('bestmove'): return out
SPELLED = {'e1h1': 'e1g1', 'e1a1': 'e1c1', 'e8h8': 'e8g8', 'e8a8': 'e8c8'}   # lc0 says castling as "the king takes his rook"
def as_we_say(them, us): return {SPELLED[m] if m not in us and SPELLED.get(m) in us else m: v for m, v in them.items()}
random.seed(25); checks = failed = positions = 0; worst = 0; kinds = dict(castling=0, promotion=0, repeated=0, black=0)
for g in range(games):
    moves = []
    for ply in range(130):
        us = dict((a, float(b)) for a, b in (l.split() for l in subprocess.run([ours, net] + moves, capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 2))
        if not us or 'net' in us: break
        if ply % 3 == g % 3 or any(len(m) == 5 for m in us):
            them = as_we_say(theirs(moves), us); positions += 1; checks += 1
            if set(us) != set(them): failed += 1; print('FAILED: other moves', ' '.join(moves), set(us) ^ set(them))
            else:
                far = max(abs(us[m] - them[m]) for m in us); worst = max(worst, far)
                if far > .12: failed += 1; print('FAILED: %.2f off after %s' % (far, ' '.join(moves[-6:])), [(m, us[m], them[m]) for m in us if abs(us[m] - them[m]) > .12][:4])
            kinds['castling'] += any(m in us for m in ('e1g1', 'e1c1', 'e8g8', 'e8c8')); kinds['promotion'] += any(len(m) == 5 for m in us); kinds['black'] += ply % 2
        names = list(us); back = moves[-2][2:4] + moves[-2][:2] if len(moves) > 1 and len(moves[-2]) == 4 else ''
        if g % 3 == 2 and back in us and random.random() < .5: moves.append(back); kinds['repeated'] += 1
        else: moves.append(random.choice(names) if random.random() < .35 else names[0])
lc0.kill()
print(positions, 'positions', kinds, 'at most %.3f %% off' % worst); print('%d checks, %d failed' % (checks, failed))
