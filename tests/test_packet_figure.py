import io
import json
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import packet_figure as packet


def sample():
    return json.loads((ROOT/"examples"/"variable-frame.json").read_text(encoding="utf-8"))


class PacketFigureTests(unittest.TestCase):
    def test_lengths_and_named_coverages(self):
        fields, covers = packet.validate(sample())
        for flags in range(2):
            for n in range(16):
                for length in (0,1,63,64):
                    extra = 2*flags + 3*n + length
                    total, spans = packet.materialize(fields, covers, {"FLAGS":flags,"N":n,"L":length})
                    self.assertEqual(total, 11+extra)
                    self.assertEqual(spans, {"header":[2,5],"body":[2,8+extra]})

    def test_absent_endpoints_and_self_inclusion(self):
        m = sample()
        del m["instances"]
        m["coverage"] = [{"id":"variable","label":"可变区","first":"STAMP","last":"DATA"}]
        fields, covers = packet.validate(m)
        self.assertEqual(packet.materialize(fields,covers,{"FLAGS":0,"N":0,"L":0})[1], {"variable":[6,6]})
        self.assertEqual(packet.materialize(fields,covers,{"FLAGS":0,"N":1,"L":0})[1], {"variable":[6,9]})
        m["coverage"][0].update(first="SYNC", last="SUM16", storesIn="SUM16")
        with self.assertRaisesRegex(ValueError, "zero or as-is"):
            packet.validate(m)
        for treatment in ("zero", "as-is"):
            m["coverage"][0]["storageTreatment"] = treatment
            packet.scene(m)

    def test_negative_models(self):
        for message, change in [
            ("bitOrder", lambda m: m.pop("bitOrder")),
            ("byteOrder", lambda m: m.update(byteOrder="network")),
            ("transmission order", lambda m: m["rows"][1].reverse()),
            ("endpoints", lambda m: m["coverage"][1].update(last="SYNC")),
            ("endpoints", lambda m: m["coverage"][1].update(first="Missing")),
            ("field name", lambda m: m["fields"][0].update(id="N")),
            ("flag bit", lambda m: m["fields"][5]["optional"].update(bit=8)),
            ("ambiguous optional", lambda m: m["fields"][5]["optional"].update(symbol="N")),
            ("preceding", lambda m: m["fields"][6]["repeat"].update(field="DATA")),
            ("preceding", lambda m: m["fields"][6]["repeat"].update(field="STAMP")),
            ("invalid repeat range", lambda m: m["fields"][6]["repeat"].update(max=256)),
            ("outside declared", lambda m: m["instances"][0]["values"].update(N=16)),
            ("totalBytes", lambda m: m["instances"][0].update(totalBytes=12)),
            ("ranges differ", lambda m: m["instances"][1]["ranges"].update(body=[2,20]))]:
            with self.subTest(message=message):
                m = sample()
                change(m)
                with self.assertRaisesRegex(ValueError, message):
                    packet.validate(m)

    def test_schematic_width_and_brackets(self):
        model = sample()
        items, _ = packet.scene(model)
        data = {key:attrs for _,key,attrs in items}
        self.assertEqual(data["field:SYNC"][2],data["field:N"][2])  # Two bytes vs one, explicitly symbolic.
        self.assertEqual(data["field:DATA:length"][2], "L B")
        self.assertIn("2 × T + 3 × N + L",data["row:3:offset"][2])
        self.assertIn("cover:body:row:1:start",data)
        self.assertIn("cover:body:row:2:continued",data)
        self.assertIn("cover:body:row:2:continues",data)
        self.assertIn("cover:body:row:3:end",data)
        self.assertNotIn("cover:body:row:2:end",data)
        self.assertNotIn("cover:header:row:2:span",data)

    def test_public_sample_and_editable_native_files(self):
        m = sample()
        items, height = packet.scene(m)
        xml = packet.svg_bytes(m,items,height)
        self.assertEqual(xml, (ROOT/"examples"/"variable-frame.svg").read_bytes())
        self.assertEqual(ET.fromstring(xml).findtext("{*}desc"),m["reading"])
        with ZipFile(io.BytesIO(packet.pptx_bytes(m,items,height))) as z:
            s = ET.fromstring(z.read("ppt/slides/slide1.xml"))
            self.assertFalse(s.findall(".//{*}pic"))
            self.assertGreaterEqual(len(s.findall(".//{*}sp"))+len(s.findall(".//{*}cxnSp")),len(items))
            self.assertTrue(any("cover:body:row:2:span" in n.get("name","") for n in s.iter()))
            self.assertIn(m["reading"],"".join(ET.fromstring(z.read("ppt/notesSlides/notesSlide1.xml")).itertext()))
        with ZipFile(io.BytesIO(packet.vsdx_bytes(m,items,height))) as z:
            page = ET.fromstring(z.read("visio/pages/page1.xml"))
            self.assertEqual(len(page.findall(".//{*}Shape")),len(items))
            self.assertIn("field:DATA", {n.get("V") for n in page.iter()})
