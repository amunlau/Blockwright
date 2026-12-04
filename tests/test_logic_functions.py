"""Replay both teaching views against the documented transactions and port contracts."""

import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_model import check_model, model_warnings
from export_diagram import write_svg


class LogicFunctionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = json.loads((ROOT / "examples/logic-functions-pipeline.json").read_text(encoding="utf-8"))

    def test_both_views_expose_the_same_arithmetic_and_aligned_tags(self):
        self.assertEqual(check_model(self.model), [])
        self.assertEqual(list(model_warnings(self.model)), [])
        views = {view["id"]: view for view in self.model["views"]}
        data_edges = {link["edge"] for link in views["datapath"]["links"]}
        pipeline_edges = {link["edge"] for link in views["pipeline"]["links"]}
        self.assertEqual(data_edges, {"operands", "sum_in", "sum_out", "sat_in", "result", "meta0", "meta1", "meta2"})
        self.assertEqual(pipeline_edges - data_edges,
                         {"enable0", "enable1", "valid0", "valid1", "ready_in", "ready_between", "ready_out"})
        ports = {f"{n['id']}.{p['id']}": p["width"] for n in self.model["nodes"] for p in n["ports"]}
        expected_width = {"operands": 16, "sum_in": 9, "sum_out": 9, "sat_in": 8, "result": 8,
                          "meta0": 3, "meta1": 3, "meta2": 3}
        for edge in self.model["edges"]:
            width = expected_width.get(edge["id"], 1)
            self.assertEqual((ports[edge["source"]], ports[edge["target"]]), (width, width), edge["id"])
        for view in views.values():
            export = Mock()
            write_svg(self.model, [view], export)
            root = ET.fromstring(export.write_bytes.call_args.args[0])
            output = {e.get("data-edge") for e in root.iter() if "data-edge" in e.attrib}
            self.assertEqual(output, {link["edge"] for link in view["links"]})

    def test_replay_stall_simultaneous_movement_and_drain(self):
        transactions = self.model["transactions"]
        s0 = s1 = previous_blocked = None
        accepted_order = []
        for tick, row in enumerate(self.model["cycles"]):
            with self.subTest(tick=tick):
                offered = row["input"]
                accepted = emitted = None
                if row["reset"]:
                    accepted_order.clear()
                    s0 = s1 = previous_blocked = None
                else:
                    if previous_blocked is not None:
                        self.assertEqual(offered, previous_blocked, "source changed while blocked")
                    enable1 = s1 is None or row["ready"]
                    enable0 = s0 is None or enable1
                    if s1 is not None and row["ready"]:
                        emitted = s1
                        self.assertEqual(emitted, accepted_order.pop(0))
                    if enable1:
                        s1 = None if s0 is None else [min(255, s0[0]), s0[1]]
                    if enable0:
                        accepted = offered
                        s0 = None
                        if offered is not None:
                            a, b, tag = transactions[offered]
                            self.assertTrue(0 <= a <= 255 and 0 <= b <= 255 and 0 <= tag <= 3)
                            s0 = [a + b, tag]
                            accepted_order.append([min(255, a + b), tag])
                    previous_blocked = offered if not enable0 else None
                self.assertEqual((accepted, emitted, s0, s1), (row["accept"], row["emit"], row["s0"], row["s1"]))
                self.assertEqual(len(accepted_order), int(s0 is not None) + int(s1 is not None))
        self.assertEqual(accepted_order, [])


if __name__ == "__main__":
    unittest.main()
