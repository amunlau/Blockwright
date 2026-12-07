import json
import runpy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from inspect_artifact import compare, inspect


class ArchitectureExamples(unittest.TestCase):
    def test_nested_fifo_deliverables_match_the_model(self):
        model = json.loads((ROOT / "examples/nested-fifo.json").read_text(encoding="utf-8"))
        nodes = {node["id"]: node for node in model["nodes"]}
        self.assertEqual(nodes["ram"]["parent"], "fifo")
        for synchronizer in ("rsync", "wsync"):
            self.assertEqual(nodes[synchronizer]["frameLine"], "dashed")
        for suffix in (".pptx", ".svg"):
            with self.subTest(suffix=suffix):
                pages = inspect(ROOT / "examples" / ("nested-fifo" + suffix))
                self.assertEqual(compare(pages, model), [])
                if suffix == ".pptx":
                    self.assertEqual(pages[0]["ppt_owners"]["n:rq2"], "group:rsync")

    def test_architecture_deck_matches_the_six_views_and_visible_axi_contract(self):
        model = runpy.run_path(str(ROOT/"examples/architecture-family.py"))["build"]()
        path = ROOT/"examples/architecture-family.pptx"
        pages = inspect(path)
        self.assertEqual(len(pages), 6)
        self.assertEqual(compare(pages, model, None), [])
        interface = next(i for i, v in enumerate(model["views"]) if v["id"] == "interconnect")
        labels = " ".join(n["label"] for n in pages[interface]["nodes"])
        for term in ("VALID", "READY", "WDATA 32"):
            self.assertIn(term, labels)

    def test_logic_and_support_pages_use_a_common_figure_size(self):
        for stem in ("logic-functions-pipeline", "engineering-support"):
            model = json.loads((ROOT/"examples"/(stem+".json")).read_text(encoding="utf-8"))
            self.assertEqual(len({(v["width"], v["height"]) for v in model["views"]}), 1)
            if stem == "logic-functions-pipeline":
                self.assertEqual(compare(inspect(ROOT/"examples"/(stem+".pptx")), model, None), [])
