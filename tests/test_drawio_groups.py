import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export_diagram import write_drawio
from inspect_artifact import compare, inspect


class DrawioGroups(unittest.TestCase):
    def export_path(self):
        with tempfile.NamedTemporaryFile(suffix=".drawio", delete=False) as temporary:
            dest = Path(temporary.name)
        self.addCleanup(dest.unlink, missing_ok=True)
        return dest

    def test_native_parents_preserve_absolute_positions_and_bends(self):
        def node(name, parent=None):
            return {"id": name, "label": name, "parent": parent}

        def box(name, x, y, w, h):
            return dict(node=name, x=x, y=y, w=w, h=h)

        nodes = [node("chip"), node("hidden", "chip"), node("bus", "hidden"),
                 node("a", "bus"), node("b", "bus"), node("c", "chip"), node("inset", "chip")]
        boxes = [box("a", 55, 70, 25, 20), box("b", 120, 65, 25, 20),
                 box("chip", 15, 20, 260, 140), box("bus", 40, 50, 130, 60),
                 box("c", 200, 100, 35, 20), box("inset", 310, 70, 40, 30)]
        edges = [dict(id=name, source=source+".out", target=target+".in", label=name)
                 for name, source, target in [("internal", "a", "b"), ("peer", "b", "c"),
                                               ("outside", "c", "inset"), ("to_frame","a","bus"),
                                               ("from_frame","bus","b"), ("loop","b","b")]]
        view = dict(id="test", boxes=boxes, width=360, height=200, links=[
            dict(edge="internal", points=[[95, 80], [95, 75]], labelX=98, labelY=62),
            dict(edge="peer"), dict(edge="outside"), dict(edge="to_frame"),
            dict(edge="from_frame"), dict(edge="loop", points=[[160,90],[110,90]])])
        dest = self.export_path()
        write_drawio(dict(nodes=nodes, edges=edges), [view], dest)
        cells = {c.get("id"): c for c in ET.parse(dest).iter("mxCell")}

        def page_xy(key):
            if key == "1":
                return (0, 0)
            cell = cells[key]
            x, y = page_xy(cell.get("parent"))
            g = cell.find("mxGeometry")
            return x + float(g.get("x")), y + float(g.get("y"))

        for record in boxes:
            self.assertEqual(page_xy("n:"+record["node"]), (record["x"], record["y"]))
        self.assertEqual(cells["n:bus"].get("parent"), "n:chip")
        self.assertEqual(cells["n:a"].get("parent"), "n:bus")
        self.assertEqual(cells["n:inset"].get("parent"), "1")
        for edge, owner in [("internal", "n:bus"), ("peer", "n:chip"), ("outside", "1"),
                            ("to_frame","n:bus"), ("from_frame","n:bus"), ("loop","n:bus")]:
            self.assertEqual(cells["e:"+edge].get("parent"), owner)
        points = cells["e:internal"].findall("mxGeometry/Array/mxPoint")
        self.assertEqual([(float(p.get("x")), float(p.get("y"))) for p in points],
                         [(55, 30), (55, 25)])

    def test_detect_corrupt_group_geometry_and_read_legacy_flat_export(self):
        model = dict(nodes=[dict(id="frame",label="Board"), dict(id="a",label="Lane",parent="frame"),
                            dict(id="b",label="Lane",parent="frame")],
                     edges=[dict(id="bus",source="a.sample",target="b.sample",label="Samples")])
        view = dict(id="v", width=300, height=200, boxes=[
            dict(node="frame", x=30,y=20,w=240,h=140), dict(node="a",x=60,y=60,w=50,h=25),
            dict(node="b",x=190,y=98,w=50,h=25)], links=[
            dict(edge="bus",points=[[145,72.5],[145,110.5]])])
        model["views"] = [view]
        path = self.export_path()
        write_drawio(model, [view], path)
        self.assertEqual(compare(inspect(path), model), [])
        original = path.read_bytes()
        for cid, child, field, value, reason in [
            ("n:a","mxGeometry","x","60","box geometry"),
            ("e:bus","mxGeometry/Array/mxPoint","x","145","waypoints"),
            ("e:bus",".","parent","1","parent differs"),
        ]:
            with self.subTest(field=field):
                root = ET.fromstring(original)
                root.find(f".//mxCell[@id='{cid}']").find(child).set(field, value)
                ET.ElementTree(root).write(path)
                self.assertTrue(any(reason in e for e in compare(inspect(path), model)))
        root = ET.fromstring(original)
        del root.find(".//mxGraphModel").attrib["bwLayout"]
        for cell in root.findall(".//mxCell[@parent='n:frame']"):
            cell.set("parent","1")
            geom = cell.find("mxGeometry")
            for point in ([geom] if cell.get("vertex") else geom.findall("Array/mxPoint")):
                point.set("x",str(30+float(point.get("x"))))
                point.set("y",str(20+float(point.get("y"))))
        ET.ElementTree(root).write(path)
        self.assertEqual(compare(inspect(path), model), [])
        # The same flattened file cannot satisfy an explicit grouping request.
        view["nativeGroups"] = True
        self.assertTrue(any("parent differs" in e for e in compare(inspect(path), model)))
