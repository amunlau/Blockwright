"""Compare the actual native fills and type colors in all four architecture formats."""
import copy
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from check_model import check_model
from export_diagram import write_drawio, write_pptx, write_svg
from inspect_artifact import A, P, S, V, compare, inspect
from palette import ROLE_COLORS, SWATCHES, node_fill
from topology_view import generate
from visio_export import write_vsdx


def example():
    return {
        "title":"FIFO and consumer",
        "nodes":[{"id":"subsystem","label":"Subsystem","ports":[]},
                 {"id":"fifo","label":"FIFO","parent":"subsystem","colorRole":"storage",
                  "ports":[{"id":"q","direction":"out"}]},
                 {"id":"out","label":"Output","parent":"subsystem","colorRole":"interface",
                  "fill":"#20334a","ports":[{"id":"d","direction":"in"}]}],
        "edges":[{"id":"data","label":"data","kind":"data","source":"fifo.q","target":"out.d"}],
        "views":[{"id":"main","title":"Data","width":520,"height":240,
                  "boxes":[{"node":"fifo","x":45,"y":100,"w":110,"h":50},
                           {"node":"out","x":365,"y":100,"w":110,"h":50},
                           {"node":"subsystem","x":15,"y":15,"w":490,"h":210}],
                  "links":[{"edge":"data"}]}]}


def native_colors(path):
    colors = {}
    if path.suffix==".pptx":
        with ZipFile(path) as z:
            page = ET.fromstring(z.read("ppt/slides/slide1.xml"))
        for shape in page.iter(P+"sp"):
            name = shape.find(f"{P}nvSpPr/{P}cNvPr").get("name")
            if name.startswith("n:"):
                fill = shape.find(f"{P}spPr/{A}solidFill/{A}srgbClr").get("val")
                ink = shape.find(f"{P}txBody/{A}p/{A}pPr/{A}defRPr/{A}solidFill/{A}srgbClr").get("val")
                colors[name[2:]] = ("#"+fill, "#"+ink)
    elif path.suffix==".vsdx":
        with ZipFile(path) as z:
            page = ET.fromstring(z.read("visio/pages/page1.xml"))
        for shape in page.iter(V+"Shape"):
            fill = shape.find(f"{V}Cell[@N='FillForegnd']")
            if fill is not None:
                name = shape.find(f"{V}Section[@N='User']/{V}Row[@N='BlockwrightId']/{V}Cell[@N='Value']")
                ink = shape.find(f"{V}Section[@N='Character']/{V}Row/{V}Cell[@N='Color']")
                colors[name.get("V")] = (fill.get("V"),ink.get("V"))
    elif path.suffix==".drawio":
        for cell in ET.parse(path).getroot().iter("mxCell"):
            if cell.get("bwNode"):
                style = dict(x.split("=",1) for x in cell.get("style").split(";") if "=" in x)
                colors[cell.get("bwNode")] = (style["fillColor"],style["fontColor"])
    else:
        for g in ET.parse(path).getroot().iter(S+"g"):
            if g.get("data-node"):
                colors[g.get("data-node")] = (g.find(S+"rect").get("fill"),g.find(S+"text").get("fill"))
    return colors


class ArchitecturePalette(unittest.TestCase):
    def test_frame_line_round_trip_and_actual_native_style_drift(self):
        model = example()
        parent = model["nodes"][0]
        view = model["views"][0]
        view["nativeGroups"] = True
        work = Path(tempfile.gettempdir()) / ("bw-frames-" + uuid.uuid4().hex)
        work.mkdir()
        self.addCleanup(shutil.rmtree, work)
        for ext, writer in ((".svg", write_svg), (".pptx", write_pptx), (".vsdx", write_vsdx), (".drawio", write_drawio)):
            with self.subTest(format=ext):
                target = work / ("drawing" + ext)
                for setting in (None, "solid", "dashed"):
                    if setting is None:
                        parent.pop("frameLine", None)
                    else:
                        parent["frameLine"] = setting
                    writer(model, [view], target)
                    pages = inspect(target)
                    self.assertEqual(compare(pages, model), [])
                    border = next(n for n in pages[0]["nodes"] if n["id"] == "subsystem")
                    self.assertEqual(border["frameLine"], setting or "solid")

                # Alter the actual saved outline; labels, metadata and glue stay untouched.
                if ext in (".pptx", ".vsdx"):
                    with ZipFile(target) as z:
                        parts = {name: z.read(name) for name in z.namelist()}
                    if ext == ".pptx":
                        part = "ppt/slides/slide1.xml"
                        doc = ET.fromstring(parts[part])
                        shape = next(s for s in doc.iter(P+"sp")
                                     if s.find(f"{P}nvSpPr/{P}cNvPr").get("name") == "n:subsystem")
                        shape.find(f"{P}spPr/{A}ln/{A}prstDash").set("val", "solid")
                    else:
                        part = "visio/pages/page1.xml"
                        doc = ET.fromstring(parts[part])
                        dashed = doc.find(f".//{V}Shape/{V}Cell[@N='LinePattern'][@V='2']")
                        dashed.set("V", "1")
                    parts[part] = ET.tostring(doc)
                    with ZipFile(target, "w") as z:
                        for name, data in parts.items():
                            z.writestr(name, data)
                else:
                    doc = ET.parse(target)
                    if ext == ".svg":
                        doc.find(f".//{S}g[@data-node='subsystem']/{S}rect").set("stroke-dasharray", "none")
                    else:
                        shape = doc.find(".//mxCell[@bwNode='subsystem']")
                        shape.set("style", shape.get("style").replace("dashed=1", "dashed=0"))
                    doc.write(target, encoding="utf-8")
                differences = compare(inspect(target), model)
                self.assertEqual(len(differences), 1)
                self.assertIn("subsystem: expected frameLine dashed, found solid", differences[0])
                if ext == ".svg":
                    rect = doc.find(f".//{S}g[@data-node='subsystem']/{S}rect")
                    rect.set("stroke-dasharray", "6 3.5")
                    rect.set("style", "fill: white; stroke-dasharray: 6px 0px")
                    doc.write(target, encoding="utf-8")
                    self.assertEqual(compare(inspect(target), model), differences)

                collapsed = dict(view, boxes=[view["boxes"][-1]], links=[])
                writer(model, [collapsed], target)
                pages = inspect(target)
                self.assertEqual(pages[0]["nodes"][0]["frameLine"], "solid")
                self.assertEqual(compare(pages, dict(model, views=[collapsed])), [])

    def test_four_native_files_have_identical_semantic_and_override_colors(self):
        model = example()
        self.assertEqual(check_model(model),[])
        expected = {"subsystem":(SWATCHES["white"],SWATCHES["ink"]),
                    "fifo":(ROLE_COLORS["storage"],SWATCHES["ink"]),
                    "out":("#20334A",SWATCHES["white"])}
        temp = Path(tempfile.gettempdir()) / ("bw-palette-"+uuid.uuid4().hex)
        temp.mkdir()
        self.addCleanup(shutil.rmtree,temp)
        for ext, writer in ((".svg",write_svg),(".pptx",write_pptx),(".vsdx",write_vsdx),(".drawio",write_drawio)):
            with self.subTest(ext=ext):
                file = temp/("demo"+ext)
                writer(model,model["views"],file)
                self.assertEqual(native_colors(file),expected)
                self.assertEqual(compare(inspect(file),model),[])

    def test_role_and_hex_validation_and_old_graphs(self):
        model = example()
        for bad in ({"colorRole":"other"},{"colorRole":[]},{"fill":"red"},{"fill":"#1234"},
                    {"fill":None},{"fill":"#00GG00"}):
            changed = copy.deepcopy(model)
            changed["nodes"][0].update(bad)
            self.assertTrue(check_model(changed))
        for n in model["nodes"]:
            n.pop("colorRole",None)
            n.pop("fill",None)
        self.assertEqual(check_model(model),[])
        self.assertEqual(node_fill({"id":"PE0"}),node_fill({"id":"PE1"}))
        self.assertEqual(node_fill({"colorRole":"compute"},container=True),SWATCHES["white"])
        self.assertEqual(node_fill({"colorRole":"compute","fill":"#20334a"},container=True),"#20334A")

    def test_regenerated_switch_keeps_roles_when_overriding_one_fill(self):
        config = dict(rows=3,columns=4,detail_row=1,detail_column=2,payload_bits=16)
        original = generate(config)
        changed = generate(dict(config,node_fills={"i0":"#34425A"}))
        fifo = next(n for n in changed["nodes"] if n["id"]=="i0")
        self.assertEqual(fifo.pop("fill"),"#34425A")
        self.assertEqual(fifo["colorRole"],"storage")
        self.assertEqual(original,changed)
        with self.assertRaisesRegex(ValueError,"no generated node"):
            generate(dict(config,node_fills={"i99":"#34425A"}))


if __name__=="__main__":
    unittest.main()
