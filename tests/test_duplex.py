"""Compare real exported arrowheads at both logical endpoints and intermediate bends."""
import copy
import shutil
import sys
import tempfile
import unittest
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_model import check_model
from export_diagram import write_drawio, write_pptx, write_svg
from inspect_artifact import A, P, S, V, compare, inspect
from visio_export import write_vsdx


def fixture():
    return {
        "title": "Half-duplex transceivers",
        "nodes": [{"id": n, "label": n, "ports": [{"id":"bus","direction":"inout","width":8}]}
                  for n in ("controller", "device")],
        "edges": [{"id":"bus","label":"D[7:0]","kind":"data","direction":"both",
                   "source":"controller.bus","target":"device.bus"}],
        "views": [{"id":"bus","title":"Shared bus","width":600,"height":240,
                   "boxes":[{"node":"controller","x":30,"y":50,"w":120,"h":50},
                            {"node":"device","x":435,"y":148,"w":120,"h":50}],
                   "links":[{"edge":"bus","points":[[245,75],[245,173]]}]}]}


def change_arrow(src, dst, end):
    if src.suffix in (".pptx", ".vsdx"):
        with ZipFile(src) as original, ZipFile(dst,"w") as modified:
            for item in original.infolist():
                data = original.read(item)
                if item.filename in ("ppt/slides/slide1.xml","visio/pages/page1.xml"):
                    root = ET.fromstring(data)
                    if src.suffix==".pptx":
                        pieces = list(root.iter(P+"cxnSp"))
                        if end=="middle":
                            line = pieces[1].find(f"{P}spPr/{A}ln")
                            ET.SubElement(line,A+"tailEnd",type="triangle")
                        else:
                            piece = pieces[0] if end=="source" else pieces[-1]
                            line = piece.find(f"{P}spPr/{A}ln")
                            line.remove(line.find(A+("headEnd" if end=="source" else "tailEnd")))
                    else:
                        field = "BeginArrow" if end=="source" else "EndArrow"
                        root.find(f".//{V}Cell[@N='{field}']").set("V","0")
                    data = ET.tostring(root,encoding="utf-8")
                modified.writestr(item,data)
        return
    root = ET.parse(src)
    if src.suffix==".svg":
        g = root.find(f".//{S}g[@data-edge='bus']")
        polygons = g.findall(S+"polygon")
        # Locate the triangle by its real tip, independent of element order.
        path = g.find(S+"polyline").get("points").split()
        tip = path[0] if end=="source" else path[-1]
        g.remove(next(p for p in polygons if p.get("points").split()[0]==tip))
    else:
        edge = root.find(".//mxCell[@edge='1']")
        setting = "startArrow" if end=="source" else "endArrow"
        edge.set("style",edge.get("style").replace(setting+"=block",setting+"=none"))
    root.write(dst,encoding="utf-8")


class DuplexTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.gettempdir()) / ("bw-duplex-" + uuid.uuid4().hex)
        self.work.mkdir()
        self.addCleanup(shutil.rmtree,self.work)

    def test_direction_constraints(self):
        model = fixture()
        self.assertEqual(check_model(model),[])
        for side in range(2):
            bad = copy.deepcopy(model)
            bad["nodes"][side]["ports"][0]["direction"] = "out" if side==0 else "in"
            self.assertTrue(any("inout ports on both ends" in e for e in check_model(bad)))
        for kind in ("bidirectional","duplex","Duplex"):
            model["edges"][0]["kind"] = kind
            self.assertEqual(check_model(model),[])
            bad = copy.deepcopy(model)
            del bad["edges"][0]["direction"]
            self.assertTrue(any("direction='both'" in e for e in check_model(bad)))
        model["edges"][0]["direction"] = "reverse"
        self.assertTrue(any("choose 'forward' or 'both'" in e for e in check_model(model)))

    def test_native_ends_each_missing_arrow_and_spurious_middle(self):
        model = fixture()
        for suffix,write in ((".pptx",write_pptx),(".vsdx",write_vsdx),
                             (".drawio",write_drawio),(".svg",write_svg)):
            with self.subTest(suffix=suffix):
                src = self.work/("bus"+suffix)
                write(model,model["views"],src)
                pg = inspect(src)
                edge = pg[0]["edges"][0]
                self.assertEqual((edge["source"],edge["target"]),("controller","device"))
                self.assertTrue(edge["arrow_at_source"] and edge["arrow_at_target"])
                self.assertEqual(compare(pg,model),[])
                one_way = copy.deepcopy(model)
                del one_way["edges"][0]["direction"]
                self.assertTrue(compare(pg,one_way))
                for end in ("source","target"):
                    changed = self.work/(end+suffix)
                    change_arrow(src,changed,end)
                    observed = inspect(changed)
                    self.assertTrue(any("source and target arrows" in e for e in compare(observed,model)))
                    if end=="source":
                        self.assertEqual(compare(observed,one_way),[])
                if suffix==".pptx":
                    changed = self.work/"middle.pptx"
                    change_arrow(src,changed,"middle")
                    self.assertTrue(inspect(changed)[0]["edges"][0]["extra_arrows"])
                    self.assertTrue(compare(inspect(changed),model))

    def test_transformed_svg_geometry_does_not_certify_unmoved_pins(self):
        model = fixture()
        path = self.work / "bus.svg"
        write_svg(model, model["views"], path)
        original = path.read_bytes()
        for tag in ("g", "polyline", "polygon", "ancestor"):
            with self.subTest(tag=tag):
                root = ET.fromstring(original)
                edge = root.find(f".//{S}g[@data-edge='bus']")
                if tag == "ancestor":
                    root.remove(edge)
                    element = ET.SubElement(root, S+"g")
                    element.append(edge)
                else:
                    element = edge if tag == "g" else edge.find(S+tag)
                element.set("transform", "translate(80 35)")
                ET.ElementTree(root).write(path, encoding="utf-8")
                self.assertTrue(any("transform" in e for e in compare(inspect(path), model)))

    def test_svg_css_and_unmarked_node_transforms_require_verification(self):
        model = fixture()
        path = self.work / "bus.svg"
        write_svg(model, model["views"], path)
        original = path.read_bytes()
        for kind in ("translate", "rotate", "scale", "stylesheet", "unmarked-node"):
            with self.subTest(kind=kind):
                root = ET.fromstring(original)
                edge = root.find(f".//{S}g[@data-edge='bus']")
                if kind == "unmarked-node":
                    del root.attrib["data-view"]
                    node = root.find(f".//{S}g[@data-node='controller']")
                    node.set("transform", "translate(20 30)")
                elif kind == "stylesheet":
                    edge.set("class", "moved")
                    style = ET.SubElement(root, S+"style")
                    style.text = ".moved { transform: translate(20px, 30px) }"
                else:
                    value = {"translate": "20px 30px", "rotate": "10deg", "scale": "1.5"}[kind]
                    edge.set("style", f"fill: none; {kind}: {value}")
                ET.ElementTree(root).write(path, encoding="utf-8")
                self.assertTrue(compare(inspect(path), model))
        root = ET.fromstring(original)
        ET.SubElement(root, S+"style").text = "text { fill: navy; text-transform: none }"
        ET.ElementTree(root).write(path, encoding="utf-8")
        self.assertEqual(compare(inspect(path), model), [])

    def test_straight_and_repeated_waypoints(self):
        model = fixture()
        view = model["views"][0]
        view["boxes"][1]["y"] = 50
        # The two explicit points coincide with endpoints. Both arrows must
        # share the single visible connector after duplicate removal.
        view["links"][0]["points"] = [[150,75],[435,75]]
        path = self.work/"straight.pptx"
        write_pptx(model,[view],path)
        pg = inspect(path)
        self.assertEqual(pg[0]["edges"][0]["segments"],1)
        self.assertEqual(compare(pg,model),[])


if __name__ == "__main__":
    unittest.main()
