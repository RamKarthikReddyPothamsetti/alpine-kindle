"""Home and app shell checks. Run after building the Mac stand-ins in TASK.md."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
W, H = 1072, 1448
PANEL = "swipe 850 10 850 180 150\nwait 600\n"


class Shared(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(dir=ROOT / ".tmp")
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)
        self.env = dict(os.environ, SIM_ROOT=d.name, INK_SESSION_DIR=d.name, SIM_PTY="1", SIM_SOCK_MS="0",
                        INK_SHELL_DIR=str(ROOT / "desk/out"), INK_SHOT_DIR=d.name + "/shots",
                        SHARE_ROOT=d.name + "/", SHARE_DIR=d.name + "/queue")
        self.env.pop("INK_BAR_STAYS", None)

    def app(self, script, *args, name="probe"):
        cmd = [ROOT / "apps/out" / ("sim-" + name), *args]
        return self.run_sim(cmd, "wait 1500\n" + script.replace("@", str(self.d)) + "\nwait 800\n")

    def run_sim(self, cmd, script):
        p = subprocess.run(cmd, input=script, text=True, capture_output=True, env=self.env, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout[-500:])
        self.assertNotRegex(p.stderr, "Sanitizer|runtime error:")
        return p.stdout

    def pixels(self, name, x=0, y=0, w=W, h=H):
        data = (self.d / name).read_bytes()[-W*H:]
        return b"".join(data[j*W+x:j*W+x+w] for j in range(y, y+h))

    def test_app_rows(self):
        out = self.app("dump @/start\nbattery 31\nwait 1200\nswipe 850 5 850 65 110\ndump @/short\n"
                       "tap 25 1410\nwait 300\ndump @/whole\nswipe 850 5 850 65 110\ndump @/pull\n"
                       "tap 25 1410\nwait 400\npower\nwait 2000\ndump @/wake", "bar")
        for name in ["start", "short", "wake"]:
            self.assertEqual(set(self.pixels(name, h=40)), {255}, name)
            self.assertEqual(self.pixels(name, 0, 40, 8, 8), bytes(64))
        self.assertEqual(self.pixels("whole", h=40), self.pixels("pull", h=40))
        self.assertEqual(self.pixels("whole", 0, 0, 8, 8), bytes(64))
        self.assertNotIn("exit 13", out)


    def test_status(self):
        self.app(PANEL + "dump @/base\nbattery 8\ncharging 1\nmac 0\nwifi 0\n"
                 "wait 1900\ndump @/changed\nwait 60000\ndump @/minute")
        def line(name, x, w):
            return self.pixels(name, x, 78, w, 46)
        for x, w in [(50, 136), (195, 165), (370, 120), (510, 320), (875, 130)]:
            self.assertIn(0, line("base", x, w), x)
        for x, w in [(370, 120), (510, 320), (875, 130)]:
            self.assertNotEqual(line("base", x, w), line("changed", x, w), x)
        self.assertNotEqual(line("minute", 50, 136), line("changed", 50, 136))
        self.assertEqual(line("minute", 195, 165), line("base", 195, 165))
        for i, value in enumerate(["charging 1", "battery 8", "ssid Paper Room", "wifi 0"]):
            self.app(value + "\n" + PANEL + "dump @/single")
            x, w = (370, 120) if i < 2 else (510, 320)
            self.assertNotEqual(line("base", x, w), line("single", x, w), value)
        self.env["DESK_TZ_MIN"] = "900"
        self.app(PANEL + "dump @/tomorrow")
        self.assertNotEqual(line("base", 195, 165), line("tomorrow", 195, 165))

    def test_heartbeat(self):
        path = self.d / "mac-link"
        self.env["SIM_MAC_LINK"] = str(path)
        self.app(PANEL + "dump @/missing")
        path.touch()
        os.utime(path, (1797588720, 1797588720))
        self.app(PANEL + "dump @/up\nwait 12000\ndump @/still\nwait 2000\ndump @/gone")
        def mac(name):
            return self.pixels(name, 870, 78, 150, 46)
        self.assertNotEqual(mac("missing"), mac("up"))
        self.assertEqual(mac("up"), mac("still"))
        self.assertEqual(mac("missing"), mac("gone"))

    def test_rotate(self):
        tap = "tap 600 306\nwait 450\n"
        out = self.app(PANEL + "dump @/off\n" + tap + "dump @/same")
        self.assertEqual(self.pixels("off"), self.pixels("same"))
        self.assertNotIn("shot ", out)
        def ink(name):
            return self.pixels(name, 540, 260, 236, 95).count(0)
        out = self.app(PANEL + "dump @/active\n" + tap + "dump @/on\ntap 100 900\ntap 400 500", "turn")
        self.assertGreater(ink("off"), 200)
        self.assertGreater(ink("active"), 1.6 * ink("off"))
        self.assertGreater(ink("on"), ink("active"))
        self.assertIn("turned 1", out)
        self.assertIn("turned 1", self.app("tap 400 500", "turn"))
        self.assertIn("turned 0", self.app(PANEL + tap + "tap 100 900\ntap 400 500", "turn"))
        self.assertIn("turned 0", self.app("tap 400 500", "turn"))


    def test_next(self):
        for x, dx, dy, expected in [(952, 180, 90, True), (951, 300, 0, False), (1071, 179, 0, False),
                                    (952, 180, 91, False), (1050, 220, 0, True)]:
            out = self.app(f"swipe {x} 600 {x-dx} {600+dy} 180", "moves")
            self.assertEqual("app next" in out, expected, out)
            if expected:
                self.assertEqual(out.count("app "), 1, out)
            else:
                self.assertIn("app tap", out)
        self.assertEqual([s for s in self.app("next", "moves").splitlines() if s.startswith("app ")], ["app next"])
        out = self.app("swipe 119 600 299 690 150\nswipe 120 600 300 690 150", "events")
        self.assertEqual(out.count("app back"), 1)

    def fingers(self, dy, y=600, gap=20, n=2):
        lines = [f"down 300 {y}", f"wait {gap}"]
        for i in range(1, n):
            lines.extend([f"slot {i}", f"down {300+i*160} {y}"])
        for i in range(n):
            lines.extend([f"slot {i}", f"move {300+i*160} {y+dy}", "wait 25"])
        for i in range(n):
            lines.extend([f"slot {i}", "up", "wait 20"])
        return "\n".join(lines + ["slot 0", "wait 600", ""])

    def test_send(self):
        for opts, shots, sends in [((), 1, 0), (("events",), 1, 1), (("handle",), 0, 1)]:
            out = self.app(self.fingers(-100), *opts)
            self.assertEqual(out.count("app send"), sends, out)
            self.assertEqual(out.count("shot "), shots, out)
            self.assertEqual(out.count("app "), sends, out)
        queue = list((self.d / "queue").glob("*"))
        self.assertEqual(len(queue), 2)
        for item in queue:
            msg = item.read_text()
            self.assertIn("app Screenshot\n", msg)
            self.assertTrue(Path(msg.split("path ")[1].strip()).is_file())
        self.assertNotIn("shot ", self.app(self.fingers(-59)))

    def test_interception(self):
        for y, dy, n in [(10, 160, 3), (1410, -180, 2), (525, 170, 2), (660, 60, 3), (1100, -130, 2)]:
            g = ("kb 1\n" if y == 1100 else "") + self.fingers(dy, y, 30, n)
            out = self.app(g + "tap 500 540", "moves")
            self.assertEqual(out.count("shot "), 1, out)
            # On the keys nothing is held back: the letters are typed at once, the last one is taken back.
            typed = ["app down 300 1060", "app tap 300 1060 300 1060", "app down 460 1060",
                     "app tap -1000 -1000 -1000 -1000"] if y == 1100 else []
            self.assertEqual([s for s in out.splitlines() if s.startswith("app ")],
                             typed + ["app down 500 500", "app tap 500 500 500 500"], out)
            self.assertNotIn("top=64 bottom=503", out)
        # The first of the owner's recorded fingers had already moved when the second arrived.
        out = self.app("down 845 284\nwait 30\nmove 845 300\nwait 38\nslot 1\ndown 361 573\n"
                       "move 361 680\nslot 0\nmove 845 378\nup\nslot 1\nup", "moves")
        self.assertNotIn("app ", out)
        self.assertEqual(out.count("shot "), 1)

    def home(self, script):
        path = self.d / "script"
        path.write_text("after 12000\n" + script + "\nafter 1500\n")
        self.env.update(DESK_SIM_SCRIPT=str(path), DESK_SIM_DUMP=str(self.d))
        return self.run_sim([os.environ.get("DESK_SIM", ROOT / ".tmp/desk-sim"), ROOT / "desk/out"], "")

    def test_home_send(self):
        out = self.home("swipe 150 450 150 340 220\nswipe 300 450 300 340 220")
        self.assertEqual(out.count("shot "), 1, out)
        self.assertNotIn("start /", out)
        self.assertEqual(len(list((self.d / "queue").glob("*"))), 1)

    def test_apps(self):
        for name in "web ai books notes files settings more sketch video wifi term".split():
            with self.subTest(name=name):
                out = self.app("wait 1500\nnext\nwait 600\n" + self.fingers(-180) +
                               self.fingers(180, n=3), name=name)
                self.assertEqual(out.count("shot "), 1 if name == "web" else 2, out)  # Web sends its page itself
                self.assertNotIn("shot failed", out)
                self.assertNotIn("pty ", out)
                self.assertIn("end", out)

    def test_home_status(self):
        path = self.d / "mac-link"
        self.env["SIM_MAC_LINK"] = str(path)
        path.touch()
        os.utime(path, (1797588720, 1797588720))
        out = self.home("swipe 400 10 400 100 200\nafter 1200\ntap 300 153\nafter 4000")
        self.assertIn("what=panel", out)
        self.assertIn("what=status", out)
        self.assertIn("what=bar", out)
        self.assertNotIn("shot ", out)
        self.assertNotIn("what=switch", out)


if __name__ == "__main__":
    unittest.main()
