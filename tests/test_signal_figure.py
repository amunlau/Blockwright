import io
import json
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import signal_figure as figure


def example(name):
    return json.loads((ROOT/"examples"/(name+".json")).read_text(encoding="utf-8"))


class SignalFigureTests(unittest.TestCase):
    def test_timing_edges_and_buses(self):
        spec=example("fifo-read-timing")
        signals=figure.validate_model(spec)
        self.assertEqual(figure.at(signals["fq"],1.5,True),"0xA1")
        self.assertEqual(figure.at(signals["fq"],1.5,False),"0xB2")
        self.assertEqual(figure.at(signals["rq"],1.5,True),"X")
        self.assertEqual(figure.at(signals["rq"],1.5,False),"0xA1")

    def test_timing_negative_cases(self):
        for message,mutate in [
            ("gap",lambda m:m["signals"][1]["intervals"][1].__setitem__(0,4.18)),
            ("level",lambda m:m["signals"][1]["intervals"][0].__setitem__(2,"U")),
            ("exceeds",lambda m:m["signals"][5]["intervals"][1].__setitem__(2,"0x1FF")),
            ("rising",lambda m:m["panels"][0]["samples"][0].update(t=1.55)),
            ("Indeterminate",lambda m:m["signals"][1]["intervals"][0].__setitem__(2,"X")),
            ("pre-edge",lambda m:m["panels"][0]["samples"][0].update(accepted=False)),
            ("Reset",lambda m:m["panels"][0]["reset"]["after"].update(empty="0")),
            ("differs",lambda m:m["panels"][1]["samples"][0]["before"].update(fq="0xB2"))]:
            with self.subTest(message=message):
                m=example("fifo-read-timing");mutate(m)
                with self.assertRaisesRegex(ValueError,message):figure.validate_model(m)

    def test_falling_edge_before_first_rise_and_synchronous_reset(self):
        spec = example("fifo-read-timing")
        spec["signals"][0]["firstRise"] = 0.75
        panel = spec["panels"][0]
        spec["panels"] = [panel]
        panel["samples"] = [
            {"t": 0.25, "clock": "clk", "edge": "falling",
             "condition": {"en": "1"}, "accepted": False},
            {"t": 1.75, "clock": "clk", "edge": "rising",
             "condition": {"en": "1"}, "accepted": True}
        ]
        # This narrow reset pulse is visible only on the falling edge at 4.25.
        spec["signals"][1]["intervals"] = [[0, 4.2, "0"], [4.2, 4.3, "1"], [4.3, 6, "0"]]
        panel["reset"]["edge"] = "falling"
        figure.validate_model(spec)
        panel["samples"][0]["edge"] = "rising"
        with self.assertRaisesRegex(ValueError, "not a rising"):
            figure.validate_model(spec)
        panel["samples"][0]["edge"] = "falling"
        del panel["reset"]["edge"]
        with self.assertRaisesRegex(ValueError, "No active reset"):
            figure.validate_model(spec)
        panel["reset"]["edge"] = "both"
        with self.assertRaisesRegex(ValueError, "rising or falling"):
            figure.validate_model(spec)

    def test_bit_fields(self):
        for value in (60,58):
            m=example("frame-fields")
            m["panels"][0]["fields"][1]["msb"]=value
            with self.assertRaisesRegex(ValueError,"gap, overlap"):
                figure.validate_model(m)
        m=example("frame-fields");m["fieldSpan"]=[64,0]
        with self.assertRaisesRegex(ValueError,"gap"):figure.validate_model(m)

    def test_decimal_clock_samples_the_boundary_once(self):
        # rst goes low on the third rising edge. Its old value resets q to 0.
        spec = {"title": "Decimal clock", "assumptions": "Synchronous reset", "reading": "Observe q",
                "duration": .5, "signals": [
                    {"id": "clk", "kind": "clock", "period": .1, "firstRise": 0},
                    {"id": "rst", "kind": "digital", "intervals": [[0,.25,"0"],[.25,.3,"1"],[.3,.5,"0"]]},
                    {"id": "q", "kind": "digital", "intervals": [[0,.3,"1"],[.3,.5,"0"]]}],
                "panels": [{"kind": "timing", "title": "Reset", "rows": ["clk","rst","q"],
                            "reset": {"clock": "clk", "signal": "rst", "active": "1", "after": {"q":"0"}},
                            "samples": [{"clock": "clk", "t": .3, "condition": {"rst":"1"},
                                         "accepted": True, "before": {"q":"1"}, "after": {"q":"0"}}]}]}
        sigs = figure.validate_model(spec)
        self.assertEqual(list(figure.clock_edges(sigs["clk"], "rising", .5)), [.1,.2,.3,.4])
        objects, _ = figure.make_scene(spec, sigs)
        sample_x = next(data[0][0][0] for _, key, data in objects if key == "p1:sample")
        clock_x = [data[0][0][0] for _, key, data in objects if key == "p1:clk:transition"]
        self.assertIn(sample_x, clock_x)
        # Arithmetic-generated JSON may serialize one extra rounding step.
        sample = spec["panels"][0]["samples"][0]
        sample["t"] = .1 + .2
        sigs["q"]["intervals"][0][1] = sigs["q"]["intervals"][1][0] = .1 + .2
        objects, _ = figure.make_scene(spec, figure.validate_model(spec))
        rounded_x = next(data[0][0][0] for _, key, data in objects if key == "p1:sample")
        self.assertEqual(rounded_x, sample_x)
        spec["panels"][0]["samples"][0].update(t=.3000000001, condition={"rst":"0"}, before={"q":"0"})
        with self.assertRaisesRegex(ValueError, "not a rising"):
            figure.validate_model(spec)

    def test_native_editability_and_notes(self):
        p="{http://schemas.openxmlformats.org/presentationml/2006/main}"
        a="{http://schemas.openxmlformats.org/drawingml/2006/main}"
        for name in ("fifo-read-timing","frame-fields"):
            m=example(name);objects,height=figure.make_scene(m,figure.validate_model(m))
            svg=ET.fromstring(figure.svg_bytes(m,objects,height))
            self.assertEqual(svg.findtext("{*}desc"),m["reading"])
            with ZipFile(io.BytesIO(figure.pptx_bytes(m,objects,height))) as z:
                root=ET.fromstring(z.read("ppt/slides/slide1.xml"))
                nodes=root.findall(".//"+p+"sp")+root.findall(".//"+p+"cxnSp")
                self.assertEqual(len(nodes),len(objects))
                self.assertFalse(root.findall(".//"+p+"pic"))
                notes=ET.fromstring(z.read("ppt/notesSlides/notesSlide1.xml"))
                self.assertIn(m["reading"],"".join(t.text or "" for t in notes.iter(a+"t")))


if __name__=="__main__":unittest.main()
