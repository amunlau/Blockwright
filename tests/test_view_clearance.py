"""Check the geometry that appears on a diagram after grouping and routing."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_model import check_model, crosses_box, crosses_shape, model_warnings
from layout_view import layout


class ViewClearanceTests(unittest.TestCase):
    def setUp(self):
        nodes = [{"id": name, "label": name, "ports": []} for name in ("source", "sink", "spare")]
        nodes[0]["ports"] = [{"id": "out", "direction": "out"}]
        nodes[1]["ports"] = [{"id": "in", "direction": "in"}]
        edge = {"id": "bus", "kind": "data", "label": "DQ", "source": "source.out", "target": "sink.in"}
        self.boxes = [{"node": name, "x": x, "y": y, "w": w, "h": h} for name, x, y, w, h in
                      [("source", 20, 20, 40, 20), ("sink", 200, 120, 40, 20),
                       ("spare", 120, 75, 20, 20)]]
        view = {"id": "v", "title": "v", "width": 260, "height": 180,
                "boxes": self.boxes, "links": [{"edge": "bus"}]}
        self.model = {"title": "bus", "nodes": nodes, "edges": [edge], "views": [view]}

    def test_default_dogleg_crosses_an_unrelated_block(self):
        # With the default left/right ports, the middle segment runs at x=130.
        self.assertEqual(model_warnings(self.model), ["v: route for bus crosses box spare"])
        self.boxes[-1]["x"] = 150
        self.assertEqual(model_warnings(self.model), [])

    def test_detached_detail_does_not_excuse_wire_or_box_crossing_its_parent(self):
        # A separately placed inset can be outside its owner on legacy pages.
        self.model["nodes"][0]["parent"] = "spare"
        self.assertEqual(check_model(self.model), [])
        self.assertEqual(model_warnings(self.model), ["v: route for bus crosses box spare"])
        self.boxes[-1].update(x=50, y=10, w=100, h=35)
        self.assertTrue(any("overlap: source, spare" in s for s in model_warnings(self.model)))
        self.boxes[-1].update(x=155, y=15, w=30, h=30)
        self.assertEqual(model_warnings(self.model), [])

    def test_reversed_placement_reveals_route_hidden_by_its_endpoints(self):
        self.boxes[0].update(x=180, y=20)
        self.boxes[1].update(x=20, y=20)
        self.assertEqual(model_warnings(self.model), [
            "v: route for bus crosses box source", "v: route for bus crosses box sink"])
        self.model["views"][0]["links"][0].update(fromSide="left", toSide="right")
        self.assertEqual(model_warnings(self.model), [])

    def test_touching_pins_require_a_nonzero_route(self):
        self.boxes[1].update(x=60, y=20)
        link = self.model["views"][0]["links"][0]
        for points in ([], [[60, 30], [60, 30]]):
            link["points"] = points
            self.assertTrue(any("v/bus: coincident endpoints" in e for e in check_model(self.model)))
        link["points"] = [[60, 5]]
        self.assertEqual(check_model(self.model), [])

    def test_draft_feedback_gains_distinct_pins_during_layout(self):
        source = self.model["nodes"][0]
        source["ports"].append({"id": "d", "direction": "in"})
        self.model["edges"][0].update(target="source.d", kind="feedback")
        self.model["views"] = [{"id": "v", "boxes": [{"node": "source"}],
                                "links": [{"edge": "bus", "fromSide": "top", "toSide": "top"}]}]
        result = layout(self.model, "v")
        link = result["views"][0]["links"][0]
        self.assertNotEqual(link["fromPos"], link["toPos"])
        self.assertEqual(check_model(result), [])
        self.assertEqual(model_warnings(result), [])

    def test_ellipse_and_diamond_have_clear_space_inside_the_box_corners(self):
        box = dict(x=0, y=0, w=100, h=40)
        for shape in ("decision", "state"):
            self.assertFalse(crosses_shape((0, 5), (5, 5), box, shape))
            self.assertTrue(crosses_shape((0, 5), (50, 5), box, shape))
            self.assertFalse(crosses_shape((0, 0), (100, 0), box, shape))

    def test_fractional_midpoint_on_a_symbol_is_not_a_crossing(self):
        self.boxes[0].update(x=30.2, w=120.1)
        self.boxes[2]["x"] = 10
        for symbol in ("decision", "state"):
            with self.subTest(symbol=symbol):
                self.model["nodes"][0]["symbol"] = symbol
                self.assertEqual(model_warnings(self.model), [])
                self.assertTrue(crosses_shape((150.29, 30), (170, 30), self.boxes[0], symbol))

    def test_child_overlaps_unrelated_block_but_not_its_own_enclosure(self):
        self.model["views"][0]["links"] = []
        self.model["nodes"].append({"id": "group", "label": "group", "ports": []})
        self.model["nodes"][0]["parent"] = "group"
        self.boxes.append({"node": "group", "x": 10, "y": 10, "w": 60, "h": 40})
        self.assertEqual(model_warnings(self.model), [])
        self.boxes[2].update(x=40, y=30)
        self.assertIn("v: unrelated boxes overlap: source, spare", model_warnings(self.model))

    def test_manual_diagonal_crosses_an_unrelated_block(self):
        self.model["views"][0]["links"][0]["points"] = [[190, 130]]
        self.assertEqual(model_warnings(self.model), ["v: route for bus crosses box spare"])

    def test_segment_must_enter_the_open_interior(self):
        box = dict(x=10, y=10, w=10, h=10)
        for start, end, expected in (
            ((0, 0), (30, 30), True),     # through opposite corners
            ((0, 30), (30, 0), True),     # negative slope
            ((15, 15), (25, 25), True),   # starts inside
            ((5, 15), (15, 5), False),    # touches one corner
            ((0, 0), (10, 10), False),    # ends at one corner
            ((5, 10), (25, 10), False),   # lies along the edge
            ((1, 17), (18, 0), False),    # bounding boxes overlap, line misses
            ((15, 15), (15, 15), False),  # no line to draw
        ):
            for a, b in ((start, end), (end, start)):
                with self.subTest(a=a, b=b):
                    self.assertEqual(crosses_box(a, b, box), expected)
