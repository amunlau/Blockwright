from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_model import check_model, model_warnings
from export_diagram import drawio_ancestors, route
from layout_view import layout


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
