"""Regression checks for the default Visio-inspired palette and older graph models."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from palette import SWATCHES, node_fill


class DefaultStyleTests(unittest.TestCase):
    def test_source_swatches_and_color_precedence(self):
        values = {"#D8D8D8", "#FCEEE6", "#FFF2CC", "#FFE391", "#D9F2D0",
                  "#B3E5F9", "#FAE2D6", "#F5C3A9", "#F09C70", "#ECD3FA"}
        self.assertEqual(values, {v for k, v in SWATCHES.items() if k not in ("ink", "line", "white")})
        fifo = {"id": "ram", "colorRole": "storage"}
        self.assertEqual(node_fill(fifo), SWATCHES["yellow"])
        self.assertEqual(node_fill(fifo, container=True), SWATCHES["white"])
        self.assertEqual(node_fill({**fifo, "fill":"#b3e5f9"}, container=True), "#B3E5F9")

    def test_repeated_cells_keep_color_across_views(self):
        self.assertEqual(node_fill({"id":"tile_2_5"}), node_fill({"id":"tile_0_0"}))
        self.assertEqual(node_fill({"id":"x","parent":"bank_1"}), node_fill({"id":"y","parent":"bank_0"}))
