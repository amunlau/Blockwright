import copy
import sys
import unittest
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from export_diagram import write_pptx
from inspect_artifact import A, P, compare, ppt_slides


def hierarchy():
    blocks = [
        ("chip", None, (12, 12, 690, 370)), ("logic", "chip", (32, 57, 460, 281)),
        ("sync", "logic", (54, 105, 380, 139)), ("ff1", "sync", (72, 157, 103, 46)),
        ("ff2", "sync", (276, 157, 103, 46)), ("ram", "chip", (541, 154, 120, 56)),
        ("host", None, (750, 158, 105, 47))]
    nodes = {k: {"id": k, "label": k, "ports": []} for k, _, _ in blocks}
    boxes = []
    for key, parent, (x, y, w, h) in blocks:
        if parent:
            nodes[key]["parent"] = parent
        boxes.append(dict(node=key, x=x, y=y, w=w, h=h))
    edges, links = [], []
    for key, start, end, bends in [
        ("sync2", "ff1", "ff2", [[210, 180], [210, 208], [242, 208], [242, 180]]),
        ("data", "ff2", "ram", []), ("outside", "ram", "host", []),
        ("frame_pin", "logic", "ff1", [])]:
        nodes[start]["ports"].append(dict(id=key, direction="out"))
        nodes[end]["ports"].append(dict(id=key, direction="in"))
        edges.append(dict(id=key, source=start+"."+key, target=end+"."+key, label=key, kind="data"))
        link = dict(edge=key, points=bends, fromSide="right", toSide="left")
        if key == "frame_pin":
            link.update(fromSide="left", toSide="left")
        links.append(link)
    view = dict(id="nest", title="Nested hierarchy", width=900, height=405, nativeGroups=True,
                boxes=boxes, links=links)
    return dict(title="Group attachment fixture", nodes=list(nodes.values()), edges=edges, views=[view])


def export(model):
    stream = BytesIO()
    write_pptx(model, model["views"], stream)
    stream.seek(0)
    return ZipFile(stream)


class PowerPointHierarchyTests(unittest.TestCase):
    def test_groups_bindings_and_identity_transforms(self):
        model = hierarchy()
        with export(model) as z:
            result = list(ppt_slides(z))
            self.assertEqual(compare(result, model), [])
            owners = result[0]["ppt_owners"]
            expected = {
                "group:chip": None, "group:logic": "group:chip", "group:sync": "group:logic",
                "n:chip": "group:chip", "n:ff1": "group:sync", "n:ram": "group:chip",
                "e:sync2": "group:sync", "bend:sync2:1": "group:sync", "segment:sync2:2": "group:sync",
                "label:sync2": "group:sync", "e:data": "group:chip", "e:outside": None,
                "e:frame_pin": "group:logic", "n:host": None}
            for name, owner in expected.items():
                self.assertEqual(owners[name], owner, name)
            root = ET.fromstring(z.read("ppt/slides/slide1.xml"))
            group_ids = []
            for grp in root.iter(P+"grpSp"):
                prop = grp.find(f"{P}nvGrpSpPr/{P}cNvPr")
                key = prop.get("name")[6:]
                group_ids.append(key)
                first = grp.find(f"{P}sp/{P}nvSpPr/{P}cNvPr")
                self.assertEqual(first.get("name"), "n:"+key)
                transform = grp.find(f"{P}grpSpPr/{A}xfrm")
                self.assertEqual(transform.find(A+"off").attrib, transform.find(A+"chOff").attrib)
                self.assertEqual(transform.find(A+"ext").attrib, transform.find(A+"chExt").attrib)
            self.assertEqual(group_ids, ["chip", "logic", "sync"])

    def test_flattened_or_misplaced_group_member_is_detected(self):
        model = hierarchy()
        with export(model) as z:
            for name in ("bend:sync2:1", "group:sync", "n:ram", "label:data"):
                with self.subTest(member=name):
                    part = "ppt/slides/slide1.xml"
                    root = ET.fromstring(z.read(part))
                    tree = root.find(f"{P}cSld/{P}spTree")
                    parents = {child: parent for parent in tree.iter() for child in parent}
                    prop = next(x for x in tree.iter(P+"cNvPr") if x.get("name") == name)
                    member = parents[parents[prop]]
                    parents[member].remove(member)
                    tree.append(member)
                    stream = BytesIO()
                    with ZipFile(stream, "w") as broken:
                        for key in z.namelist():
                            broken.writestr(key, ET.tostring(root) if key == part else z.read(key))
                    with ZipFile(stream) as broken:
                        self.assertTrue(any(name in e for e in compare(list(ppt_slides(broken)), model)))
        flat = copy.deepcopy(model)
        flat["views"][0].pop("nativeGroups")
        with export(flat) as z:
            result = list(ppt_slides(z))
        self.assertFalse(any(k.startswith("group:") for k in result[0]["ppt_owners"]))
        self.assertEqual(compare(result, flat), [])
        self.assertTrue(compare(result, model))
