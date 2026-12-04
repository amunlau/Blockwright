import json
import runpy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from inspect_artifact import compare, inspect


class ArchitectureExamples(unittest.TestCase):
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
