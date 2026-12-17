"""Run from the skill directory: python -B -m unittest discover -s tests."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil
import uuid
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_model import check_model
from inspect_artifact import A, V, compare, inspect
from layout_view import layout
from event_figure import build as event_scene


def example(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        # Inherit the temporary parent's ACL so subprocesses under a managed
        # Windows account can read and write the same test workspace.
        temp_root = Path(tempfile.gettempdir()).resolve()
        self.work = temp_root / ("blockwright-test-" + uuid.uuid4().hex)
        self.work.mkdir()
        self.addCleanup(shutil.rmtree, self.work)

    def run_script(self, name, *args, success=True):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / name), *map(str,args)],
                                cwd=self.work, capture_output=True, encoding="utf-8",
                                env={**os.environ, "PYTHONUTF8":"1"})
        self.assertEqual(success, result.returncode == 0, result.stdout + result.stderr)
        return result.stdout

    def export(self, name, suffix, view=None):
        src = ROOT / "examples" / name
        dest = self.work / (src.stem + suffix)
        options = ("--view",view) if view else ()
        self.run_script("export_diagram.py", src, dest, *options)
        return dest

    def test_all_formats_and_refuse_overwrite(self):
        graph = example("board-power.json")
        for suffix in (".pptx", ".vsdx", ".drawio", ".svg"):
            with self.subTest(suffix=suffix):
                dest = self.export("board-power.json", suffix)
                self.assertEqual(compare(inspect(dest),graph), [])
                original = dest.read_bytes()
                self.run_script("export_diagram.py", ROOT/"examples"/"acquisition.json", dest, success=False)
                self.assertEqual(dest.read_bytes(), original)

    def test_strict_layout_fails_on_overlap_without_blocking_legacy_check(self):
        graph = example("board-power.json")
        path = self.work / "rails.json"
        path.write_text(json.dumps(graph), encoding="utf-8")
        self.run_script("check_model.py", path, "--strict-layout")
        graph["views"][0]["boxes"][-1]["x"] = 650
        path.write_text(json.dumps(graph), encoding="utf-8")
        self.run_script("check_model.py", path)
        self.run_script("check_model.py", path, "--strict-layout", success=False)

    def test_visio_inventory_separates_page_order_ids_and_physical_groups(self):
        src = self.export("acquisition.json", ".vsdx")
        dest = self.work / "grouped.vsdx"
        with ZipFile(src) as source, ZipFile(dest, "w") as output:
            for item in source.infolist():
                data = source.read(item)
                if item.filename == "visio/pages/pages.xml":
                    root = ET.fromstring(data)
                    root.find(V+"Page").set("ID", "42")
                    data = ET.tostring(root)
                if item.filename == "visio/pages/page1.xml":
                    root = ET.fromstring(data)
                    shapes = root.find(V+"Shapes")
                    child = shapes.find(V+"Shape")
                    shapes.remove(child)
                    for sid in ("900", "901"):
                        group = ET.SubElement(shapes, V+"Shape", ID=sid, Type="Group")
                        shapes = ET.SubElement(group, V+"Shapes")
                    shapes.append(child)
                    data = ET.tostring(root)
                output.writestr(item, data)
        pages = inspect(dest)
        self.assertEqual([(p["order"], p["page_id"]) for p in pages], [(1, "42"), (2, "1")])
        parents = {n["shape_id"]: n["parent_shape_id"] for n in pages[0]["nodes"]}
        self.assertIsNone(parents["900"])
        self.assertEqual(parents["901"], "900")
        self.assertEqual(parents[child.get("ID")], "901")

    def test_pptx_detect_detached_middle_segment(self):
        dest = self.export("acquisition.json",".pptx")
        graph = example("acquisition.json")
        self.assertEqual(compare(inspect(dest),graph),[])
        changed = self.work / "changed.pptx"
        with ZipFile(dest) as archive, ZipFile(changed,"w") as out:
            for info in archive.infolist():
                data = archive.read(info)
                if info.filename == "ppt/slides/slide1.xml":
                    root = ET.fromstring(data)
                    end = next(root.iter(A+"endCxn"))
                    end.set("id","9999")
                    data = ET.tostring(root,encoding="utf-8")
                out.writestr(info,data)
        self.assertTrue(compare(inspect(changed),graph))

    def test_pptx_native_soft_break_preserves_label_words(self):
        from pptx import Presentation
        from pptx.util import Inches

        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1))
        box.name = "n:lane"
        box.text_frame.text = "Input\vclock"
        dest = self.work / "soft-break.pptx"
        deck.save(dest)
        self.assertEqual(inspect(dest)[0]["nodes"][0]["label"], "Input\nclock")

    def test_equal_counts_wrong_source(self):
        dest = self.export("board-power.json",".drawio")
        root = ET.parse(dest)
        edge = root.find(".//mxCell[@edge='1']")
        edge.set("source",edge.get("target"))
        root.write(dest,encoding="utf-8")
        self.assertTrue(compare(inspect(dest),example("board-power.json")))

    def test_svg_detects_a_moved_node_with_stale_connector_endpoints(self):
        dest = self.export("board-power.json", ".svg")
        model = example("board-power.json")
        root = ET.parse(dest)
        node_id = model["edges"][0]["source"].rsplit(".", 1)[0]
        rect = root.find(f".//{{*}}g[@data-node='{node_id}']/{{*}}rect")
        rect.set("x", str(float(rect.get("x")) + 20))
        root.write(dest, encoding="utf-8")
        self.assertTrue(any(node_id in error and "SVG box geometry" in error
                            for error in compare(inspect(dest), model)))

    def test_parent_box_behind_internal_link(self):
        graph = {
            "title": "Subsystem", "evidence": {"*": {"status": "design", "note": "Test design"}},
            "nodes": [
                {"id": "tx", "label": "TX", "parent": "group", "ports": [{"id": "o", "direction": "out"}]},
                {"id": "rx", "label": "RX", "parent": "group", "ports": [{"id": "i", "direction": "in"}]},
                {"id": "group", "label": "System", "ports": []}
            ],
            "edges": [{"id": "wire", "source": "tx.o", "target": "rx.i", "label": "Data", "kind": "data"}],
            "views": [{"id": "main", "title": "Signal", "width": 500, "height": 225, "boxes": [
                {"node": "tx", "x": 65, "y": 95, "w": 95, "h": 55},
                {"node": "rx", "x": 330, "y": 95, "w": 95, "h": 55},
                {"node": "group", "x": 15, "y": 15, "w": 470, "h": 190}
            ], "links": [{"edge": "wire"}]}]
        }
        src = self.work / "nested.json"
        src.write_text(json.dumps(graph), encoding="utf-8")
        for extension in ("svg", "pptx", "vsdx", "drawio"):
            output = src.with_suffix("." + extension)
            self.run_script("export_diagram.py", src, output)
            self.assertEqual(compare(inspect(output), graph), [])
        elements = list(ET.parse(src.with_suffix(".svg")).getroot())
        order = {el.get("data-node") or el.get("data-edge"): i for i, el in enumerate(elements)}
        self.assertLess(order["group"], order["wire"])
        self.assertLess(order["wire"], min(order["tx"], order["rx"]))

    def test_wrong_native_pin_on_correct_module(self):
        src = self.export("acquisition.json",".pptx")
        dst = self.work/"rewired.pptx"
        with ZipFile(src) as original, ZipFile(dst,"w") as updated:
            for item in original.infolist():
                data = original.read(item)
                if item.filename == "ppt/slides/slide1.xml":
                    root = ET.fromstring(data)
                    anchor = next(root.iter(A+"stCxn"))
                    anchor.set("idx",str((int(anchor.get("idx"))+1)%4))
                    data = ET.tostring(root,encoding="utf-8")
                updated.writestr(item,data)
        self.assertTrue(any("attachment index" in s for s in compare(inspect(dst),example("acquisition.json"))))

    def test_source_graph_and_multiple_draft_pages(self):
        graph = example("parallel-array.graph.json")
        first = graph["views"][0]["id"]
        second = copy.deepcopy(graph["views"][0])
        second["id"] = "second"
        graph["views"].append(second)
        full = layout(graph, first)
        self.assertEqual(full["views"][1], second)
        full = layout(full, "second")
        self.assertEqual(check_model(full), [])
        self.assertEqual(layout(full, first),full)
        self.assertTrue(check_model(graph))

    def test_resume_after_human_edit(self):
        file = self.export("board-power.json",".drawio")
        def cp(*args):
            return self.run_script("checkpoint.py","--project",self.work,*args)
        cp("init")
        self.assertEqual(compare(inspect(file), example("board-power.json")), [])
        cp("save","--output",file.name,"--verified-output",file.name,"--note","已回读对象、标签和连接","--next","重新打开检查画面")
        tree = ET.parse(file)
        node = tree.find(".//mxCell[@vertex='1']/mxGeometry")
        node.set("x","90")
        tree.write(file,encoding="utf-8")
        modified = file.read_bytes()
        status = json.loads(cp("status"))
        self.assertEqual(status["files"][file.name]["state"],"modified")
        self.assertEqual(status["files"][file.name]["verification"],"needs-check")
        recovered = self.work / "recovered"
        cp("restore",recovered)
        self.assertEqual(file.read_bytes(), modified)
        self.assertNotEqual((recovered/file.name).read_bytes(), modified)

    def test_known_width_conflict(self):
        graph = example("acquisition.json")
        edge = graph["edges"][0]
        n_id, p_id = edge["target"].split(".")
        port = next(p for n in graph["nodes"] if n["id"]==n_id for p in n["ports"] if p["id"]==p_id)
        port["width"] = 513
        self.assertTrue(any("width" in e for e in check_model(graph)))

    def test_talk_track_stays_with_its_view(self):
        graph = example("acquisition.json")
        graph["views"][0]["explanation"]["steps"][0]["edges"] = ["w_to_sync"]
        self.assertTrue(any("visible edge" in e for e in check_model(graph)))
        src = self.export("acquisition.json", ".pptx")
        with ZipFile(src) as deck:
            for n, text in enumerate(("什么时候写入", "载荷留在存储体"), 1):
                notes = ET.fromstring(deck.read(f"ppt/notesSlides/notesSlide{n}.xml"))
                self.assertIn(text, "".join(notes.itertext()))

    def test_decision_and_state_outlines(self):
        model = example("buffer-control.json")
        for suffix in (".pptx", ".vsdx", ".drawio", ".svg"):
            dest = self.export("buffer-control.json", suffix, "decisions")
            self.assertEqual(compare(inspect(dest),model,"decisions"), [])
        svg = ET.parse(dest)
        self.assertIsNotNone(svg.find(".//{*}g[@data-node='occ']/{*}polygon"))
        model["views"][0]["links"][0]["toPos"] = .22
        self.assertTrue(any("cardinal midpoint" in e for e in check_model(model)))

    def test_message_order_and_exclusive_occupancy(self):
        spec = example("transaction.json")
        objects, height = event_scene(spec)
        self.assertTrue(objects and height > 100)
        spec["panels"][0]["events"][1]["after"] = "ret_b"
        with self.assertRaisesRegex(ValueError, "earlier causal event"):
            event_scene(spec)
        del spec["panels"][0]["events"][1]["after"]
        spec["panels"][1]["intervals"][1]["start"] = 1
        with self.assertRaisesRegex(ValueError, "double booking"):
            event_scene(spec)

    def test_empty_view_rejected(self):
        graph = example("board-power.json")
        graph["views"][0].update(boxes=[], links=[])
        self.assertTrue(any(".boxes" in e for e in check_model(graph)))

    def test_enabled_register_and_wrong_selection(self):
        model_path = ROOT/"examples"/"enabled-register.logic.json"
        self.run_script("logic_detail.py",model_path,self.work/"register.pptx")
        self.run_script("logic_detail.py",model_path,self.work/"register.svg")
        circuit = example("enabled-register.logic.json")
        expected = circuit["cases"][0]["expect"]
        expected["q"] = 1-expected["q"]
        changed = self.work/"wrong.json"
        changed.write_text(json.dumps(circuit),encoding="utf-8")
        self.run_script("logic_detail.py",changed,success=False)

    def test_message_fanin_does_not_relax_electrical_inputs(self):
        graph = example("board-power.json")
        duplicate = {**graph["edges"][1], "id":"from_other_source", "source":"j1.pin1"}
        graph["edges"].append(duplicate)
        self.assertTrue(any("already connected" in e for e in check_model(graph)))
        # Reuse the topology as an abstract message bus with two publishers.
        n_id, p_id = duplicate["target"].split(".")
        queue = next(p for n in graph["nodes"] if n["id"]==n_id for p in n["ports"] if p["id"]==p_id)
        queue["fanIn"] = "messages"
        self.assertTrue(any("message fan-in" in e for e in check_model(graph)))
        for edge in graph["edges"]:
            if edge["target"] == duplicate["target"]:
                edge["kind"] = "event"
        self.assertEqual(check_model(graph), [])


if __name__ == "__main__":
    unittest.main()
