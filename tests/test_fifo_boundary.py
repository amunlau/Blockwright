import copy
import json
from collections import deque
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fifo_boundary import scene, simulate
from signal_figure import svg_bytes


class FifoBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((ROOT / "examples" / "fifo-boundary.json").read_text(encoding="utf-8"))

    def test_occupancy_wraparound_and_full_exchange(self):
        rows = simulate(self.spec)
        reference = deque()
        for cycle, row in zip(self.spec["cycles"], rows):
            previous = list(reference)
            if cycle.get("reset"):
                reference.clear()
            else:
                pop = bool(reference and cycle["read_ready"])
                push = cycle["write"] is not None and (len(reference) < self.spec["depth"] or pop)
                self.assertEqual((row["pop"], row["push"]), (pop, push))
                if pop:
                    self.assertEqual(row["head_before"], reference.popleft())
                if push:
                    reference.append(cycle["write"])
            self.assertEqual(row["count"], len(reference))
            self.assertEqual(row["head_after"], reference[0] if reference else None)
            self.assertEqual(row["pins_before"]["full"], len(previous) == self.spec["depth"])
        f = rows[6]
        self.assertEqual((f["slots_before"][0], f["slots_after"][0]), (0xA0, 0xE4))
        self.assertEqual((f["wp_before"], f["rp_before"], f["wp"], f["rp"]), (0, 0, 1, 1))
        self.assertEqual((rows[5]["pins_before"]["s_ready"], f["pins_before"]["s_ready"]), (False, True))

    def test_detect_changed_stalled_word_and_wrong_scoreboard(self):
        for key in ("stalled", "wrong_read", "wrong_focus"):
            with self.subTest(key=key):
                bad = copy.deepcopy(self.spec)
                if key == "stalled":
                    bad["cycles"][6]["write"] ^= 1
                elif key == "wrong_read":
                    bad["expected_reads"][0] = 0xE4
                else:
                    bad["focus_edge"] = 5
                with self.assertRaises(ValueError):
                    simulate(bad)

    def test_preview_matches_current_behavior_model(self):
        objects, height = scene(self.spec)
        self.assertEqual(svg_bytes(self.spec, objects, height),
                         (ROOT / "examples" / "fifo-boundary.svg").read_bytes())
