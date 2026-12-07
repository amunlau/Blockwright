import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_model import check_model


def composition(levels=12):
    nodes, boxes = [], []
    for level in range(levels):
        name = f"unit{level}"
        nodes.append({"id": name, "label": name, "ports": []})
        if level:
            nodes[-1]["parent"] = nodes[-2]["id"]
        boxes.append({"node": name, "x": level*5, "y": level*20,
                      "w": 300-level*10, "h": 500-level*25})
    view = {"id": "inside", "title": "Composition", "width": 320, "height": 520,
            "nativeGroups": True, "boxes": boxes, "links": []}
    return {"title": "Composition", "nodes": nodes, "edges": [], "views": [view]}


class CompositionBounds(unittest.TestCase):
    def test_deep_chain_and_hidden_intermediate(self):
        model = composition()
        self.assertEqual(check_model(model), [])
        del model["views"][0]["boxes"][1:9]
        self.assertEqual(check_model(model), [])

    def test_child_outside_its_parent_but_inside_outer_group(self):
        model = composition(3)
        view = model["views"][0]
        view["boxes"][-1]["x"] = 0
        self.assertTrue(any("'unit2' must fit inside its visible parent 'unit1'" in e
                            for e in check_model(model)))
        del view["nativeGroups"]
        self.assertEqual(check_model(model), [])  # Legacy, detached inset.

    def test_group_switch_rejects_string(self):
        model = composition(2)
        model["views"][0]["nativeGroups"] = "false"
        self.assertTrue(any("nativeGroups" in e for e in check_model(model)))

    def test_frame_lines_work_for_collapsed_and_expanded_containers(self):
        model = composition(3)
        model["nodes"][0]["frameLine"] = "solid"
        model["nodes"][1]["frameLine"] = "dashed"
        self.assertEqual(check_model(model), [])
        model["views"][0]["boxes"].pop()
        self.assertEqual(check_model(model), [])

    def test_frame_line_rejects_unknown_styles_and_leaf_nodes(self):
        for value in (0, False, None, [], {}, "dash"):
            with self.subTest(value=value):
                model = composition(2)
                model["nodes"][0]["frameLine"] = value
                self.assertTrue(any("frameLine: choose" in error for error in check_model(model)))
        model = composition(2)
        model["nodes"][1]["frameLine"] = "solid"
        self.assertTrue(any("frameLine: only a container" in error for error in check_model(model)))
