import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_model import check_model, crosses_box, model_warnings
from export_diagram import route as exported_routes
from layout_view import layout


def array_graph():
    return json.loads((ROOT / "examples" / "parallel-array.graph.json").read_text(encoding="utf-8"))


def small_graph():
    graph = array_graph()
    graph["views"] = [{"id": "main", "boxes": [{"node": "host"}, {"node": "dma"}]}]
    return graph


class CompactLayoutTests(unittest.TestCase):
    def assert_clear(self, model):
        view = model["views"][0]
        self.assertEqual(check_model(model), [])
        self.assertEqual(model_warnings(model), [])
        routes = list(exported_routes(view, model))
        rectangles = [(b["node"], b) for b in view["boxes"]]
        for edge, _, _, _, _, (x, y) in routes:
            # Match the native white textbox dimensions of the PPTX exporter.
            lines = edge["label"].split("\n")
            width = max(24, 13 * max(sum(1 if ord(c) > 255 else .58 for c in line)
                                     for line in lines) + 12)
            height = 17 * len(lines)
            box = dict(x=x-width/2, y=y-height/2, w=width, h=height)
            self.assertGreaterEqual(box["x"], 0)
            self.assertGreaterEqual(box["y"], 0)
            self.assertLessEqual(box["x"] + width, view["width"])
            self.assertLessEqual(box["y"] + height, view["height"])
            for wire, _, _, _, path, _ in routes:
                for a, b in zip(path, path[1:]):
                    self.assertFalse(crosses_box(a, b, box), (edge["id"], wire["id"]))
            rectangles.append((edge["id"], box))
        for (name_a, a), (name_b, b) in itertools.combinations(rectangles, 2):
            self.assertTrue(a["x"] + a["w"] + 1 <= b["x"] or b["x"] + b["w"] + 1 <= a["x"]
                            or a["y"] + a["h"] + 1 <= b["y"] or b["y"] + b["h"] + 1 <= a["y"],
                            (name_a, name_b))

    def test_shared_array_captions_and_ports_in_a_smaller_footprint(self):
        graph = array_graph()
        model = layout(graph, "array-dataflow")
        view = model["views"][0]
        self.assertEqual((len(view["boxes"]), len(view["links"])), (19, 27))
        # Original layout measured 3010 × 688 with these same boxes and fonts.
        self.assertLess(view["width"] * view["height"], .7 * 3010 * 688)
        self.assert_clear(model)
        segments = [(edge["id"], a, b) for edge, _, _, _, path, _ in exported_routes(view, model)
                    for a, b in zip(path, path[1:])]
        for (first, a, b), (second, c, d) in itertools.combinations(segments, 2):
            for axis in (0, 1):
                if a[axis] == b[axis] == c[axis] == d[axis]:
                    u = 1-axis
                    low = max(min(a[u], b[u]), min(c[u], d[u]))
                    high = min(max(a[u], b[u]), max(c[u], d[u]))
                    self.assertLessEqual(high, low, (first, second, "coincident spans"))
        self.assertEqual(layout(model, "array-dataflow"), model)

    def test_local_gap_accommodates_the_rendered_caption(self):
        graph = small_graph()
        short = layout(graph, "main")
        view = short["views"][0]
        self.assertLess(view["width"] * view["height"], .6 * 574 * 206)
        self.assert_clear(short)
        graph["edges"][0]["label"] = "完成描述符传输后提交有效状态\n应答返回上游控制器"
        long = layout(graph, "main")
        self.assertGreater(long["views"][0]["width"], view["width"])
        self.assertEqual(long["views"][0]["height"], view["height"])
        self.assert_clear(long)

    def test_locked_coordinates_and_native_page_size_survive(self):
        graph = small_graph()
        view = graph["views"][0]
        view.update(width=620, height=260)
        view["boxes"][0].update(x=20, y=35, w=160, h=72)
        view["links"] = [dict(edge="burst", fromPos=.25, points=[[206, 53], [206, 61]],
                              labelX=214, labelY=17)]
        model = layout(graph, "main")
        output = model["views"][0]
        self.assertEqual((output["width"], output["height"]), (620, 260))
        self.assertEqual(output["boxes"][0], view["boxes"][0])
        for key, value in view["links"][0].items():
            self.assertEqual(output["links"][0][key], value)
        self.assertEqual(layout(model, "main"), model)

    def test_fully_authored_nested_pages_preserve_their_native_routes(self):
        for filename in ("switch-array.json", "board-sequencing.json"):
            graph = json.loads((ROOT / "examples" / filename).read_text(encoding="utf-8"))
            for view in graph["views"]:
                with self.subTest(file=filename, page=view["id"]):
                    self.assertEqual(layout(graph, view["id"]), graph)

    def test_partial_caption_layout_preserves_authored_pipeline_feedback(self):
        source = ROOT / "examples" / "logic-functions-pipeline.json"
        graph = json.loads(source.read_text(encoding="utf-8"))
        original = graph["views"][1]
        result = layout(graph, "pipeline")
        view = result["views"][1]
        self.assertEqual(view["boxes"], original["boxes"])
        self.assertEqual(result["views"][0], graph["views"][0])
        before = {e["id"]: (path, pos) for e, _, _, _, path, pos in exported_routes(original, graph)}
        after = {e["id"]: (path, pos) for e, _, _, _, path, pos in exported_routes(view, result)}
        for link in original["links"]:
            if "labelX" in link:
                self.assertEqual(before[link["edge"]], after[link["edge"]])
        self.assertTrue(all("labelX" in link for link in view["links"]))
        self.assertEqual(check_model(result) + model_warnings(result), [])
        self.assertEqual(layout(result, "pipeline"), result)

    def test_three_way_fanout_leaves_room_for_the_middle_wire_caption(self):
        graph = small_graph()
        graph["views"] = [{"id": "main", "boxes": [{"node": n} for n in ("dma", "issue", "bank0", "bank1")]}]
        for key in ("tile", "load0", "load1"):
            next(e for e in graph["edges"] if e["id"] == key)["label"] = "数据 0"
        model = layout(graph, "main")
        self.assert_clear(model)
        self.assertGreater(model["views"][0]["boxes"][0]["h"], 66)

    def test_manually_drawn_diagonal_retains_its_caption_and_bends(self):
        graph = small_graph()
        view = graph["views"][0]
        view.update(width=650, height=330)
        view["boxes"][0].update(x=15, y=15, w=160, h=70)
        view["boxes"][1].update(x=460, y=225, w=150, h=70)
        view["links"] = [{"edge": "burst", "points": [[274.75, 123.5]]}]
        model = layout(graph, "main")
        result = model["views"][0]["links"][0]
        self.assertEqual(result["points"], view["links"][0]["points"])
        x, y = result["labelX"], result["labelY"]
        # The line (175,50) -> (460,260) and its diagonal waypoint are collinear.
        distance = abs(210*(x-175) - 285*(y-50)) / (210**2 + 285**2)**.5
        self.assertGreater(distance, 19)

    def test_impossible_locked_gap_identifies_which_label_to_move(self):
        graph = small_graph()
        view = graph["views"][0]
        view.update(width=335, height=70)
        view["boxes"][0].update(x=0, y=0, w=150, h=70)
        view["boxes"][1].update(x=185, y=0, w=150, h=70)
        view["links"] = [{"edge": "burst", "points": []}]
        with self.assertRaisesRegex(ValueError, "no clear space.*burst"):
            layout(graph, "main")


if __name__ == "__main__":
    unittest.main()
