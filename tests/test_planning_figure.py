import copy
import json
import sys
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import planning_figure as plan


def example(name):
    return json.loads((ROOT / "examples" / (name+".json")).read_text(encoding="utf-8"))


class PlanningFigures(unittest.TestCase):
    def test_window_boundaries(self):
        spec = example("address-map")
        rows = plan.address_rows(spec)
        self.assertEqual([(a, b) for a, b, r in rows if r is None], [(0x40000200, 0x40000FFF)])
        self.assertEqual(sum(b-a+1 for a, b, r in rows), 0x4000)
        for fields in ({"base": "0x400000ff"}, {"size": 0}, {"base": "0xffffffff"}, {"size": True}):
            changed = copy.deepcopy(spec)
            changed["regions"][1].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                plan.scene(changed)

    def test_exclusive_tiles(self):
        spec = example("floorplan")
        self.assertEqual(plan.placement(spec)[:2], (12, 8))
        for rect in ([1, 3, 3, 4], [10, 0, 3, 1], [1, 0, 0, 4], [-1, 0, 3, 1]):
            spec["regions"][1]["rect"] = rect
            with self.subTest(rect=rect), self.assertRaises(ValueError):
                plan.scene(spec)

    def test_coordinates_require_json_arrays(self):
        for name, field, bad in (("address-map","window","09"), ("floorplan","grid","99"),
                                 ("floorplan","rect","1134"), ("floorplan","rect",[1, 1, 3])):
            spec = example(name)
            record = spec["regions"][0] if field == "rect" else spec
            record[field] = bad
            with self.subTest(field=field, value=bad), self.assertRaisesRegex(ValueError, "array"):
                plan.scene(spec)

    def test_editable_formats(self):
        for name in ("address-map", "floorplan"):
            spec = example(name)
            objects, height = plan.scene(spec)
            for suffix, writer, part in (("svg", plan.svg_bytes, None),
                                         ("vsdx", plan.vsdx_bytes, "visio/pages/page1.xml"),
                                         ("pptx", plan.pptx_bytes, "ppt/slides/slide1.xml")):
                with self.subTest(kind=name, format=suffix):
                    payload = writer(spec, objects, height)
                    if part:
                        with ZipFile(BytesIO(payload)) as package:
                            payload = package.read(part)
                    labels = "".join(ET.fromstring(payload).itertext())
                    for region in spec["regions"]:
                        self.assertIn(region["label"], labels)
