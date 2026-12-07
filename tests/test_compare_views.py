import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_model import check_model
from compare_views import changes, snapshot


def acquisition():
    return json.loads((ROOT / "examples/acquisition.json").read_text(encoding="utf-8"))


def compare(old, new):
    view = old["views"][0]["id"]
    baseline, metrics, _ = snapshot(old, view)
    current, revised, inventory = snapshot(new, view)
    return changes(baseline, current, inventory), metrics, revised


class CompareViewsTests(unittest.TestCase):
    def test_same_edge_count_with_swapped_equal_width_inputs(self):
        old = acquisition()
        # Two legal, identically typed inputs; swapping the two nets still passes graph checks.
        fifo = next(n for n in old["nodes"] if n["id"] == "async_fifo")
        port = next(p for p in fifo["ports"] if p["id"] == "wr_data")
        fifo["ports"].append(dict(port, id="wr_b"))
        edge = next(e for e in old["edges"] if e["id"] == "write_data")
        old["edges"].append(dict(edge, id="write_b", target="async_fifo.wr_b"))
        old["views"][0]["links"].append({"edge": "write_b"})
        new = copy.deepcopy(old)
        a, b = (next(e for e in new["edges"] if e["id"] == key)
                for key in ("write_data", "write_b"))
        a["target"], b["target"] = b["target"], a["target"]
        delta, before, after = compare(old, new)
        self.assertEqual(before["edges"], after["edges"])
        self.assertEqual(len(delta), 2)
        self.assertIn("edge write_data.target: 'async_fifo.wr_data' -> 'async_fifo.wr_b'", delta)

    def test_missing_from_view_and_deleted_from_model(self):
        old = acquisition()
        old["views"][0].pop("explanation")
        new = copy.deepcopy(old)
        edge = new["views"][0]["links"].pop()["edge"]
        self.assertEqual(compare(old, new)[0], [f"edge {edge}: removed from view (still in model)"])
        new["edges"] = [e for e in new["edges"] if e["id"] != edge]
        self.assertEqual(compare(old, new)[0], [f"edge {edge}: removed from model"])

    def test_depth_change_and_geometry_only_revision(self):
        old = acquisition()
        new = copy.deepcopy(old)
        new["views"][0]["boxes"][0]["x"] += 5
        delta, before, after = compare(old, new)
        self.assertEqual(delta, [])
        self.assertNotEqual(before["wire_length"], after["wire_length"])
        fifo = next(n for n in new["nodes"] if n["id"] == "async_fifo")
        fifo["depth"] = 32
        self.assertEqual(compare(old, new)[0], ["node async_fifo.depth: 16 -> 32"])

    def test_parameter_expression_and_visible_container_outline(self):
        graph = acquisition()
        port = graph["nodes"][0]["ports"][0]
        port["width_expr"] = []
        self.assertTrue(any("width_expr" in issue for issue in check_model(graph)))
        port["width_expr"] = "DATA_W"
        fifo = next(n for n in graph["nodes"] if n["id"] == "async_fifo")
        fifo["symbol"] = "state"
        view = graph["views"][0]
        edge = next(link for link in view["links"] if link["edge"] == "write_data")
        edge["toPos"] = .25
        self.assertTrue(any("cardinal midpoint" in issue for issue in check_model(graph)))
        view["boxes"].append({"node": "write_ptr", "x": 430, "y": 165, "w": 65, "h": 25})
        self.assertEqual(check_model(graph), [])

    def test_typed_parameters_distinguish_flags_from_counts(self):
        old = acquisition()
        new = copy.deepcopy(old)
        old["nodes"][0]["parameters"] = {"stages": [1, 0.5]}
        new["nodes"][0]["parameters"] = {"stages": [1.0, 0.5]}
        self.assertEqual(compare(old, new)[0], [])
        new["nodes"][0]["parameters"]["stages"][0] = True
        self.assertEqual(compare(old, new)[0], [
            "node producer.parameters: {'stages': [1, 0.5]} -> {'stages': [True, 0.5]}"])

    def test_frame_line_changes_presentation_only(self):
        old = json.loads((ROOT / "examples/nested-fifo.json").read_text(encoding="utf-8"))
        new = copy.deepcopy(old)
        sync = next(node for node in new["nodes"] if node["id"] == "wsync")
        sync["frameLine"] = "solid" if sync.get("frameLine") == "dashed" else "dashed"
        differences, before, after = compare(old, new)
        self.assertEqual(differences, [])
        self.assertEqual(before, after)

    def test_reparented_hidden_instance_changes_visible_leaf_ancestry(self):
        nodes = [dict(id=n, label=n, ports=[]) for n in ("a", "b", "hidden", "ff")]
        nodes[2]["parent"] = "a"
        nodes[3]["parent"] = "hidden"
        boxes = [dict(node="a", x=5, y=5, w=180, h=125),
                 dict(node="b", x=205, y=5, w=180, h=125),
                 dict(node="ff", x=30, y=45, w=60, h=40)]
        view = dict(id="core", title="Core", width=400, height=140,
                    boxes=boxes, links=[], nativeGroups=True)
        old = dict(title="Cores", nodes=nodes, edges=[], views=[view])
        new = copy.deepcopy(old)
        new["nodes"][2]["parent"] = "b"
        new["views"][0]["boxes"][2]["x"] = 230
        self.assertEqual(compare(old, new)[0], ["node ff.parent: ['hidden', 'a'] -> ['hidden', 'b']"])
