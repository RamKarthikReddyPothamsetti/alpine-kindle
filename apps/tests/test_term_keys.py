"""KEY_H=96 sim-term, real FIFOs, local copy of the remote script. No SSH or tap."""
import os, random, select, shlex, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "companion"))
import keys

SEED = 20261220
N = 20000


def run(work):
    # Keep the session socket name too long for sun_path, so the simulator exits with the script.
    folder = work / ("r" * max(1, 110 - len(str(work))))
    folder.mkdir()
    env = dict(os.environ, INK_SESSION_DIR=str(folder), INK_SHELL_DIR=str(ROOT / "desk/out"),
               SIM_REALTIME="1", SIM_PTY="1")
    script = (b"wait 1200\nkeys\nwait 500\ntap 536 1400\nwait 500\nkeys\n"
              b"wait 350\ntap 120 1150\nwait 500\nout \x1b[?1h\nwait 300\nkeys\nwait 1000\n")
    rng = random.Random(SEED)
    options = [(f"t {c}", c.encode()) for c in "bcdefghijklmnopqrstuvwxyz 057éλ"]
    options += [("k enter -", b"\r"), ("k c c", b"\x03"), ("k x a", b"\x1bx"), ("k tab s", b"\x1b[Z")]
    options += [(f"k {name} -", b"\x1b[" + bytes([code])) for code, name in enumerate(("up", "down", "right", "left"), 65)]
    strokes = [rng.choice(options) for _ in range(N)]
    paste = "0123456789" * 200
    lines = ["on", "t Hi", "k enter -", "k c c", "k v m", "k left -", "k right -", "k up -", "k down -"]
    lines += ["t z"] * 9 + ["t " + paste[i:i+50] for i in range(0, len(paste), 50)]
    expected = b"Hi\r\x03\x1b[D\x1b[C\x1b[A\x1b[B" + b"z" * 9 + paste.encode()
    remote = keys.REMOTE.replace("/run/alpine", shlex.quote(str(folder)))
    with (work / "err").open("wb") as err:
        sim = subprocess.Popen([os.path.join(os.environ.get("SIM_DIR") or ROOT / "apps/out", "sim-term")], env=env, stdin=-1, stdout=-1, stderr=err, cwd=work)
        ssh = subprocess.Popen(["sh", "-c", remote], stdin=-1, stdout=-1, stderr=err, bufsize=0)
        try:
            sim.stdin.write(script)
            sim.stdin.close()
            def reply(line):
                assert select.select([ssh.stdout], [], [], 3)[0] and ssh.stdout.readline() == line, line
            def send(batch, marker):
                probe = f"? {marker:016x}\n".encode()
                buf = memoryview(("\n".join(batch) + "\n").encode() + probe)
                while buf:
                    assert select.select([], [ssh.stdin], [], 2)[1]
                    n = os.write(ssh.stdin.fileno(), buf[:4096])
                    assert n > 0
                    buf = buf[n:]
                reply(probe)
            reply(b"ready\n")
            send(lines, 1)
            # The second 'keys' is after the tap that opens the keyboard.
            out = bytearray()
            blocks = []
            for i in range(3):
                visible = False
                for line in sim.stdout:
                    if line.startswith(b"pty "): out.extend(bytes.fromhex(line[4:].decode()))
                    if line.startswith(b"key a "): visible = True
                    if line == b"keys end\n": break
                else: raise AssertionError("simulator ended before keys")
                blocks.append(visible)
                if i == 1:
                    # Drain stdout concurrently with the burst, including a local tap.
                    import threading
                    done = []
                    def burst():
                        for start in range(0, N, 1000):
                            send([line for line, _ in strokes[start:start+1000]], start + 2)
                            time.sleep(0.026)
                        done.append(True)
                    writer = threading.Thread(target=burst)
                    writer.start()
            writer.join(2)
            assert done and blocks == [False, True, True], blocks
            send(["k up -", "off"], 3)
            ssh.stdin.close()
            assert ssh.wait(2) == 0
            for line in sim.stdout:
                if line.startswith(b"pty "): out.extend(bytes.fromhex(line[4:].decode()))
            assert sim.wait(2) == 0 and line == b"end\n"
            assert out.count(b"a") == 1, "one tapped a"
            expected += b"".join(b for _, b in strokes) + b"\x1bOA"
            assert out.replace(b"a", b"") == expected, (len(out), len(expected))
        finally:
            for p in (ssh, sim):
                if p.poll() is None:
                    p.terminate()
                    p.wait(2)
    errors = (work / "err").read_bytes()
    assert b"runtime error" not in errors and b"AddressSanitizer" not in errors
    print(f"seed {SEED}, {N} strokes, 2000 pasted, taps and key cases: exact bytes")


if __name__ == "__main__":
    (ROOT / ".tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".tmp") as tmp:
        run(Path(tmp))
