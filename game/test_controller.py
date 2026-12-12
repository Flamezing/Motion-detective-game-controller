"""Reconnect behaviour of ProcessSource, using a fake reader instead of hc06read.

Run: python -m unittest discover game
"""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as C  # noqa: E402
from controller import ProcessSource  # noqa: E402

# Fake reader: records each start in a file, sends `n` lines, then hangs (stall)
# or keeps sending forever (n < 0).
FAKE = r"""
import sys, time
open(sys.argv[1], "a").write("start\n")
n = int(sys.argv[2])
i = 0
while n < 0 or i < n:
    print(f"G,{i},0,0", flush=True); i += 1; time.sleep(0.02)
time.sleep(60)
"""


def wait_for(cond, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


class Reconnect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.starts = Path(self.tmp.name) / "starts.txt"
        self.starts.write_text("")
        self._stall = C.STALL_RESTART_S
        C.STALL_RESTART_S = 0.6

    def tearDown(self):
        C.STALL_RESTART_S = self._stall
        self.src.stop()
        self.tmp.cleanup()

    def count_starts(self):
        return self.starts.read_text().count("start")

    def make(self, n):
        self.src = ProcessSource([sys.executable, "-c", FAKE, str(self.starts), str(n)])
        self.src.start()

    def test_silent_reader_is_restarted(self):
        self.make(5)                                    # 5 lines, then silence
        self.assertTrue(wait_for(lambda: self.count_starts() >= 2, 6),
                        "watchdog did not restart the stalled reader")
        got = []
        self.assertTrue(wait_for(lambda: got.extend(self.src.poll()[0]) or len(got) >= 10, 3),
                        "no data from the restarted reader")  # 5 lines from each run

    def test_manual_restart(self):
        self.make(-1)                                   # never stalls
        self.assertTrue(wait_for(lambda: self.src.last_sample_t > 0, 3))
        time.sleep(1.0)
        self.assertEqual(self.count_starts(), 1)        # healthy: no restart
        self.src.restart()
        self.assertTrue(wait_for(lambda: self.count_starts() >= 2, 5))

    def test_reader_that_never_connects_is_left_alone(self):
        self.make(0)                                    # no data at all (still connecting)
        time.sleep(1.5)
        self.assertEqual(self.count_starts(), 1)        # hc06read handles its own retries


if __name__ == "__main__":
    unittest.main()
