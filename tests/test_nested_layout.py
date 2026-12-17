from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_model import check_model, model_warnings
from export_diagram import drawio_ancestors, route
from layout_view import Router, layout


def draft():
    nodes = []
    for key, parent in [("system", None), ("writes", "system"), ("registers", "writes"),
                        ("first", "registers"), ("second", "registers"), ("ram", "system"),
                        ("host", None)]:
        nodes.append(dict(id=key, label=key, parent=parent,
                          ports=[dict(id="o", direction="out"), dict(id="i", direction="in")]))
    edges = [dict(id=a+b, source=a+".o", target=b+".i", kind="data", label=caption)
             for a, b, caption in [("host","first","external"), ("first","second","stage"),
                                   ("second","ram","pointer")]]
    return dict(title="Nested system", nodes=nodes, edges=edges,
                views=[dict(id="v", title="Overview", nativeGroups=True)])


class NestedLayout(unittest.TestCase):
    def test_blank_nested_route_with_empty_waypoints_still_allocates_pins(self):
        model = draft()
        model["edges"] = [dict(id="loop", source="first.o", target="first.i",
                               kind="feedback", label="loop")]
        model["views"] = [dict(id="v", links=[dict(edge="loop", points=[])])]
        result = layout(model, "v")
        link = result["views"][0]["links"][0]
        self.assertNotEqual(link["fromPos"], link["toPos"])
        self.assertTrue(link["points"])
        self.assertEqual(model_warnings(result), [])
        self.assertEqual(model["views"][0]["links"][0]["points"], [])

    def test_implicit_control_loop_leaves_room_for_caption_and_respects_pins(self):
        for symbol in ("block", "state", "decision"):
            with self.subTest(symbol=symbol):
                graph = draft()
                graph["nodes"][4]["symbol"] = symbol
                graph["edges"] = [dict(id="loop", source="second.o", target="second.i",
                                       kind="control", label="loop")]
                graph["views"] = [dict(id="v", links=[dict(edge="loop")])]
                result = layout(graph, "v", ["registers", "first", "second"])
                self.assertEqual(check_model(result) + model_warnings(result), [])
                link = result["views"][0]["links"][0]
                self.assertIn("labelX", link)
                if symbol != "block":
                    self.assertNotEqual(link["fromSide"], link["toSide"])
                    self.assertEqual((link.get("fromPos", .5), link.get("toPos", .5)), (.5, .5))

    def test_nested_cycle_with_a_second_external_return_has_clear_captions(self):
        graph = draft()
        graph["edges"] = [
            dict(id="fwd", source="first.o", target="second.i", kind="data", label="data"),
            dict(id="out", source="first.o", target="host.i", kind="feedback", label="out"),
            dict(id="ack", source="second.o", target="first.i", kind="control", label="data_ready")]
        result = layout(graph, "v", ["registers", "first", "second", "host"])
        self.assertEqual(check_model(result) + model_warnings(result), [])
        self.assertTrue(all("labelX" in link for link in result["views"][0]["links"]))

    def test_fixed_canvas_can_fit_stacked_fifo_without_resizing(self):
        source = Path(__file__).resolve().parents[1] / "examples" / "nested-fifo.json"
        graph = json.loads(source.read_text(encoding="utf-8"))
        graph["views"] = [dict(id="auto", width=1800, height=1000)]
        result = layout(graph, "auto")
        view = result["views"][0]
        self.assertEqual((view["width"], view["height"]), (1800, 1000))
        self.assertTrue(view["nativeGroups"])
        self.assertEqual(check_model(result) + model_warnings(result), [])
        self.assertEqual(len(view["links"]), len(graph["edges"]))
        graph["views"][0]["width"] = 100
        with self.assertRaisesRegex(ValueError, "outside canvas"):
            layout(graph, "auto")

    def test_fifo_keeps_both_domains_and_all_edges_on_a_compact_page(self):
        source = Path(__file__).resolve().parents[1] / "examples" / "nested-fifo.json"
        graph = json.loads(source.read_text(encoding="utf-8"))
        self.assertEqual(layout(graph, "composition"), graph)
        del graph["views"]
        result = layout(graph, "auto")
        view = result["views"][0]
        self.assertEqual({b["node"] for b in view["boxes"]}, {n["id"] for n in graph["nodes"]})
        self.assertEqual({link["edge"] for link in view["links"]}, {e["id"] for e in graph["edges"]})
        self.assertEqual(check_model(result), [])
        self.assertEqual(model_warnings(result), [])
        # The single-row nested layout measured 3630 x 506 and 19706 wire units.
        self.assertLess(view["width"] / view["height"], 3)
        self.assertLess(view["width"] * view["height"], 3630 * 506)
        length = sum(math.dist(a, b) for _, _, _, _, path, _ in route(view, result)
                     for a, b in zip(path, path[1:]))
        self.assertLess(length, 19706)

    def test_parallel_track_cost_prefers_clearance_over_a_near_coincidence(self):
        router = Router([0, 100], [0, 2, 10], [])
        router.find((0, 0), (100, 0))
        second = router.find((0, 2), (100, 2))
        self.assertIn((0, 10), second)
        self.assertIn((100, 10), second)

    def test_blank_draft_groups_visible_ancestors_without_changing_the_selection(self):
        graph = draft()
        del graph["views"]
        for selection in (None, ["system", "registers", "first", "second", "host"]):
            with self.subTest(selection=selection):
                result = layout(graph, "inside", selection)
                view = result["views"][0]
                self.assertTrue(view.get("nativeGroups"))
                self.assertEqual(check_model(result), [])
                self.assertEqual(model_warnings(result), [])
                self.assertEqual(layout(result, "inside"), result)
                if selection:
                    self.assertEqual([b["node"] for b in view["boxes"]], selection)
        self.assertNotIn("views", graph)

    def test_only_unpositioned_compositions_infer_groups(self):
        graph = draft()
        view = graph["views"][0]
        del view["nativeGroups"]
        self.assertTrue(layout(graph, "v")["views"][0].get("nativeGroups"))
        leaves = layout(graph, "v", ["first", "second"])
        self.assertNotIn("nativeGroups", leaves["views"][0])
        view["nativeGroups"] = False
        flat = layout(graph, "v")
        self.assertIs(flat["views"][0]["nativeGroups"], False)
        del flat["views"][0]["nativeGroups"]
        self.assertEqual(layout(flat, "v"), flat)

    def test_layout_preserves_ownership_and_internal_wires(self):
        spec = draft()
        result = layout(spec, "v")
        self.assertNotIn("boxes", spec["views"][0])
        self.assertEqual(check_model(result), [])
        self.assertEqual(model_warnings(result), [])
        view = result["views"][0]
        boxes = {b["node"]: b for b in view["boxes"]}
        nodes = {n["id"]: n for n in result["nodes"]}
        owners = drawio_ancestors(boxes, nodes)
        self.assertEqual(owners["first"], ["registers", "writes", "system"])
        self.assertEqual(owners["host"], [])
        for edge, _, _, _, path, _ in route(view, result):
            if edge["id"] == "firstsecond":
                frame = boxes["registers"]
                self.assertTrue(all(frame["x"] < x < frame["x"]+frame["w"]
                                    and frame["y"] < y < frame["y"]+frame["h"] for x, y in path))
        self.assertEqual(layout(result, "v"), result)

    def test_hidden_level_and_partial_lock(self):
        spec = draft()
        visible = [n["id"] for n in spec["nodes"] if n["id"] != "writes"]
        result = layout(spec, "v", visible)
        boxes = {b["node"]: b for b in result["views"][0]["boxes"]}
        self.assertEqual(drawio_ancestors(boxes, {n["id"]: n for n in spec["nodes"]})["first"],
                         ["registers","system"])
        spec["views"][0]["boxes"] = [dict(node=n) for n in visible]
        spec["views"][0]["boxes"][0]["x"] = 20
        before = deepcopy(spec)
        with self.assertRaisesRegex(ValueError, "complete x/y/w/h"):
            layout(spec, "v")
        self.assertEqual(spec, before)

    def test_connection_to_own_frame_is_routed_inside(self):
        for source, target in (("first", "registers"), ("registers", "first")):
            with self.subTest(source=source):
                spec = draft()
                spec["edges"] = [dict(id="port", source=source+".o", target=target+".i",
                                      kind="data", label="frame port")]
                result = layout(spec, "v")
                view = result["views"][0]
                frame = next(b for b in view["boxes"] if b["node"] == "registers")
                path = next(route(view, result))[4]
                for x, y in path:
                    self.assertTrue(frame["x"] <= x <= frame["x"]+frame["w"])
                    self.assertTrue(frame["y"] <= y <= frame["y"]+frame["h"])

    def test_short_escape_segment_stays_within_locked_parent(self):
        spec = draft()
        view = spec["views"][0]
        view.update(width=400, height=400, boxes=[
            dict(node="registers", x=30, y=20, w=300, h=300),
            dict(node="first", x=214, y=90, w=105, h=55),
            dict(node="second", x=95, y=215, w=110, h=55)],
            links=[dict(edge="firstsecond", fromSide="right")])
        result = layout(spec, "v")
        self.assertEqual(model_warnings(result), [])
        path = next(route(result["views"][0], result))[4]
        self.assertTrue(all(30 < x < 330 and 20 < y < 320 for x, y in path))

    def test_invalid_locked_position_is_rejected_before_routing(self):
        spec = layout(draft(), "v")
        link = spec["views"][0]["links"][0]
        for key in ("points", "labelX", "labelY"):
            del link[key]
        link["fromPos"] = "0.1"
        with self.assertRaisesRegex(ValueError, "fromPos"):
            layout(spec, "v")

    def test_fixing_port_sides_still_allows_avoiding_an_intervening_ram(self):
        spec = draft()
        spec["views"][0].update(width=550, height=300, boxes=[
            dict(node="system", x=10, y=10, w=530, h=280),
            dict(node="first", x=45, y=125, w=85, h=54),
            dict(node="ram", x=215, y=120, w=80, h=65),
            dict(node="second", x=410, y=125, w=85, h=54)],
            links=[dict(edge="firstsecond", fromSide="right", toSide="left")])
        result = layout(spec, "v")
        link = result["views"][0]["links"][0]
        self.assertEqual((link["fromSide"],link["toSide"]), ("right","left"))
        self.assertTrue(link["points"])
        self.assertEqual(model_warnings(result), [])

    def test_two_feedback_ports_on_same_side_get_distinct_slots(self):
        spec = draft()
        spec["edges"] = [dict(id="loop", source="first.o", target="first.i", label="next", kind="feedback")]
        spec["views"][0].update(width=550, height=300, boxes=[
            dict(node="registers", x=10, y=10, w=530, h=280),
            dict(node="first", x=110, y=125, w=200, h=55)],
            links=[dict(edge="loop", fromSide="top", toSide="top")])
        result = layout(spec, "v")
        link = result["views"][0]["links"][0]
        self.assertNotEqual(link["fromPos"], link["toPos"])
        self.assertEqual(model_warnings(result), [])


if __name__ == "__main__":
    unittest.main()
