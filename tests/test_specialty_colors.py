"""Native and vector figures use the same signal, transaction, field and device roles."""

from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import event_figure
import figure_visio
import logic_detail
import packet_figure
import signal_figure
from palette import SWATCHES, family_fill


def model(name):
    return json.loads((ROOT/"examples"/(name+".json")).read_text(encoding="utf-8"))


def part_xml(payload, path):
    with ZipFile(BytesIO(payload)) as z:
        return ET.fromstring(z.read(path))


class SpecialtyColors(unittest.TestCase):
    def test_multiple_formats_match_the_same_scene_roles(self):
        for name, expected in {
            "fifo-read-timing": {"p1:family:clk":"clock","p1:family:en":"control","p1:family:empty":"status",
                                "p1:family:rq":"data"},
            "frame-fields": {"p1:field:版本":"interface", "p1:field:类型":"decision",
                             "p1:field:载荷长度":"control", "p1:field:标志":"status", "p2:field:序号":"storage"},
            "transaction": {"panel-2-slot-0":"interface","panel-2-slot-1":"decision",
                            "panel-2-slot-2":"interface","panel-2-slot-3":"decision"},
            "variable-frame": {"field:STAMP":"decision","field:REC":"storage","field:DATA":"data",
                               "field:N":"control","field:SUM16":"status","field:SYNC":"interface"},
        }.items():
            with self.subTest(name=name):
                m=model(name)
                items,h=packet_figure.scene(m) if name=="variable-frame" else figure_visio.build_figure(m)
                svg=ET.fromstring(signal_figure.svg_bytes(m,items,h))
                pp=part_xml(signal_figure.pptx_bytes(m,items,h),"ppt/slides/slide1.xml")
                vs=part_xml(figure_visio.vsdx_bytes(m,items,h),"visio/pages/page1.xml")
                elements={s.find("./{*}nvSpPr/{*}cNvPr").get("name").rsplit(":",1)[0]:s
                          for s in pp.findall(".//{*}sp")}
                shapes={s.find("./{*}Section[@N='User']/{*}Row[@N='BlockwrightObject']/{*}Cell").get("V"):s
                        for s in vs.findall(".//{*}Shape")}
                for key,role in expected.items():
                    color=family_fill(role)
                    self.assertEqual(svg.find(f".//*[@data-object='{key}']").get("fill"),color)
                    self.assertEqual(elements[key].find("./{*}spPr/{*}solidFill/{*}srgbClr").get("val"),color[1:])
                    self.assertEqual(shapes[key].find("./{*}Cell[@N='FillForegnd']").get("V"),color)

    def test_logic_glued_ports_and_color_match(self):
        m=model("enabled-register.logic")
        data=logic_detail.prepare(m)
        svg=ET.fromstring(logic_detail.svg(m,data))
        pp,vs=BytesIO(),BytesIO()
        logic_detail.pptx(m,data,pp)
        logic_detail.vsdx(m,data,vs)
        p=part_xml(pp.getvalue(),"ppt/slides/slide1.xml")
        v=part_xml(vs.getvalue(),"visio/pages/page1.xml")
        vis={s.find("./{*}Section[@N='User']/{*}Row[@N='BlockwrightId']/{*}Cell").get("V"):s
             for s in v.findall(".//{*}Shape")}
        powerpoint={s.find("./{*}nvSpPr/{*}cNvPr").get("name"):s for s in p.findall(".//{*}sp")}
        for key,role in (("data","interface"),("reg","storage"),("mux","decision")):
            color=family_fill(role)
            self.assertEqual(svg.find(f".//*[@data-node='{key}']/{{*}}polygon").get("fill"),color)
            self.assertEqual(powerpoint["symbol:"+key].find("./{*}spPr/{*}solidFill/{*}srgbClr").get("val"),color[1:])
            self.assertEqual(vis[key].find("./{*}Cell[@N='FillForegnd']").get("V"),color)
        for src,dst,_ in data[2]:
            edge=vis[src+">"+dst]
            self.assertEqual(edge.find("./{*}Cell[@N='EndArrow']").get("V"),"0")
            for which,key in (("BeginX",src),("EndX",dst)):
                node,pin=key.split(".")
                index=list(logic_detail.pins_for(data[0][node])).index(pin)+1
                cx=v.find(f".//{{*}}Connect[@FromSheet='{edge.get('ID')}'][@FromCell='{which}']")
                self.assertEqual(cx.get("ToCell"),f"Connections.X{index}")
                self.assertEqual(cx.get("ToSheet"),vis[node].get("ID"))
        self.assertEqual(logic_detail.symbol_fill({"type":"XOR"}),family_fill("compute"))
        self.assertEqual(logic_detail.symbol_fill({"type":"JUNCTION"}),SWATCHES["ink"])

    def test_clear_category_and_explicit_roles(self):
        m=model("transaction")
        for segment in m["panels"][1]["intervals"]:
            segment.update(category="stream",colorRole="clock")
        items,_=event_figure.build(m)
        self.assertEqual({v[4] for kind,k,v in items if kind=="rect" and "-slot-" in k},{family_fill("clock")})
        m["panels"][1]["intervals"][-1]["colorRole"]="data"
        with self.assertRaisesRegex(ValueError,"conflicting category"):
            event_figure.build(m)
