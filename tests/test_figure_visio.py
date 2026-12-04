"""Native Visio scene objects must preserve label text, shape order and drawing coordinates."""

from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from figure_visio import build_figure, vsdx_bytes
from visio_export import PX, V

NS = {"v": V}


def page_shapes(payload):
    with ZipFile(BytesIO(payload)) as archive:
        page = ET.fromstring(archive.read("visio/pages/page1.xml"))
    return page.findall("v:Shapes/v:Shape", NS)


def value(element, name):
    return element.find(f"v:Cell[@N='{name}']", NS).get("V")


class FigureVisioTests(unittest.TestCase):
    def test_example_figures_keep_every_native_scene_object(self):
        for stem in ("fifo-read-timing", "frame-fields", "transaction"):
            with self.subTest(stem=stem):
                model = json.loads((SKILL / "examples" / (stem + ".json")).read_text(encoding="utf-8"))
                objects, height = build_figure(model)
                shapes = page_shapes(vsdx_bytes(model, objects, height))
                self.assertEqual(len(shapes), len(objects))
                self.assertEqual(len({s.get("ID") for s in shapes}), len(shapes))
                for shape, (kind, key, data) in zip(shapes, objects):
                    self.assertEqual(shape.get("Type"), "Shape")
                    row = shape.find("v:Section[@N='User']/v:Row[@N='BlockwrightObject']", NS)
                    self.assertEqual(value(row, "Value"), key)
                    if kind == "text":
                        self.assertEqual(shape.findtext("v:Text", namespaces=NS), data[2])
                    else:
                        self.assertIsNotNone(shape.find("v:Section[@N='Geometry']/v:Row", NS))

    def test_geometry_preserves_points_including_flat_axes_and_polygon_closure(self):
        height = 100
        scenes = [
            ("line", "horizontal", ([(6, 9), (1, 9)], "#35465a", 2)),
            ("line", "vertical", ([(9, 12), (9, 8)], "#35465a", 1)),
            ("line", "bent", ([(12, 10), (7, 10), (7, 20)], "#35465a", 1)),
            ("polygon", "arrow", ([(20, 10), (17, 8), (17, 12)], "#35465a", "#35465a")),
        ]
        shapes = page_shapes(vsdx_bytes({"title": "Figure"}, scenes, height))
        for shape, (kind, _, data) in zip(shapes, scenes):
            left = float(value(shape, "PinX")) - float(value(shape, "LocPinX"))
            bottom = float(value(shape, "PinY")) - float(value(shape, "LocPinY"))
            rows = shape.findall("v:Section[@N='Geometry']/v:Row", NS)
            points = data[0] + (data[0][:1] if kind == "polygon" else [])
            self.assertEqual(len(rows), len(points))
            for row, (x, y) in zip(rows, points):
                self.assertAlmostEqual((left + float(value(row, "X"))) * PX, x)
                self.assertAlmostEqual(height - (bottom + float(value(row, "Y"))) * PX, y)


if __name__ == "__main__":
    unittest.main()
