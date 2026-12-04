"""Electrical cases and native pin binding for the extended logic symbols."""

import io
from itertools import product
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import logic_detail as logic


def part(name, kind, x, y, **settings):
    return {"id": name, "type": kind, "x": x, "y": y, **settings}


def wire(source, target, *points):
    return {"source": source, "target": target, "points": [list(p) for p in points]}


def case(d, clk, pre, clr, state, expected, **changes):
    return {"inputs": dict(d=d, clk=clk, pre=pre, clr=clr), "state": {"reg": state},
            "expect": {"q": expected, "qn": 1-expected}, **changes}


def register_model():
    return {
        "title": "Falling-edge D flip-flop with asynchronous preset and clear",
        "width": 650, "height": 405,
        "parts": [
            part("d", "IN", 30, 75, label="D"), part("clk", "IN", 30, 230, label="CLK"),
            part("pre", "IN", 38, 4, label="PRE_n"), part("clr", "IN", 45, 330, label="CLR_n"),
            part("reg", "DFF", 240, 150, edge="falling", invertedOutput=True,
                 **{"async": {"PRE": 0, "CLR": 0}}),
            part("q", "OUT", 520, 75, label="Q"), part("qn", "OUT", 520, 230, label="QN")],
        "wires": [
            wire("d.Y", "reg.D", (175,107), (175,166)),
            wire("clk.Y", "reg.CLK", (195,262), (195,198)),
            wire("pre.Y", "reg.PRE", (288,36)), wire("clr.Y", "reg.CLR", (288,362)),
            wire("reg.Q", "q.A", (416,166), (416,107)), wire("reg.QN", "qn.A", (425,198), (425,262))],
        "cases": [
            case(1,1,1,1,0,1,falling="clk"), case(0,1,1,1,1,0,falling="clk"),
            case(1,0,1,1,0,0,rising="clk"), case(1,1,1,1,0,0),
            case(0,0,0,1,0,1), case(1,0,1,0,1,0),
            case(1,1,1,0,1,0,falling="clk"), case(0,1,0,1,0,1,falling="clk"),
            case(0,0,1,1,0,1,falling="pre"), case(1,0,1,1,1,0,falling="clr"),
            case(0,0,0,1,0,1,rising="pre")] }


def xor_model():
    return {
        "title": "Two-input exclusive OR", "width": 550, "height": 220,
        "parts": [part("a","IN",20,20), part("b","IN",20,140), part("g","XOR",230,80),
                  part("y","OUT",430,80)],
        "wires": [wire("a.Y","g.A",(170,52),(170,96)), wire("b.Y","g.B",(185,172),(185,128)),
                  wire("g.Y","y.A")],
        "cases": [{"inputs":{"a":a,"b":b}, "expect":{"y":a ^ b}} for a,b in product((0,1), repeat=2)] }


class LogicSymbols(unittest.TestCase):
    def test_xor_truth_table_and_symbol(self):
        logic.prepare(xor_model())
        self.assertEqual(len(logic.symbol({"type":"XOR"})[1]), len(logic.symbol({"type":"OR"})[1])+1)

    def test_register_polarities_and_modes(self):
        model=register_model()
        _, pins, _, _=logic.prepare(model)
        self.assertEqual(pins["reg.QN"], ("out",(336,198)))
        self.assertEqual(pins["reg.PRE"], ("in",(288,150)))
        reg=model["parts"][4]
        self.assertEqual(len(logic.symbol(reg)[0]), 5)
        reg["async"]={"PRE":1,"CLR":0}
        model["cases"]=[case(0,0,1,1,0,1),case(0,0,0,1,0,0),case(1,1,0,0,1,0)]
        logic.prepare(model)
        self.assertEqual(len(logic.symbol(reg)[0]), 4)

    def test_reject_ambiguous_or_unmodeled_controls(self):
        model=register_model()
        model["cases"]=[case(1,0,0,0,0,0)]
        with self.assertRaisesRegex(ValueError,"simultaneous PRE and CLR"):
            logic.prepare(model)
        model["cases"]=[case(1,0,1,1,0,0,falling="clk")]
        with self.assertRaisesRegex(ValueError,"inconsistent with initial"):
            logic.prepare(model)
        model["cases"]=[case(1,0,1,1,0,0,rising="clk",falling="pre")]
        with self.assertRaisesRegex(ValueError,"at most one"):
            logic.prepare(model)
        for settings in ({"edge":"both"},{"async":{"CLR":"low"}},{"async":{"R":1}},{"invertedOutput":1}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                logic.pins_for({"type":"DFF",**settings})

    def test_async_release_at_the_active_edge_and_insulated_crossing(self):
        model=register_model()
        model["parts"]=[p for p in model["parts"] if p["id"]!="pre"]
        reg=next(p for p in model["parts"] if p["id"]=="reg")
        reg["edge"]="rising"
        model["parts"].append(part("tap","JUNCTION",166,194))
        model["wires"]=[w for w in model["wires"] if w["target"] not in ("reg.CLK","reg.PRE")]
        model["wires"]+=[wire("clk.Y","tap.I",(170,262)),wire("tap.O","reg.CLK"),
                         wire("tap.O","reg.PRE",(170,128),(288,128))]
        model["cases"]=[]
        data=logic.prepare(model)
        self.assertEqual(data[3],[(175,128)])
        logic.pptx(model,data,io.BytesIO())
        model["cases"]=[{"inputs":{"d":0,"clk":0,"clr":1},"state":{"reg":1},
                         "rising":"clk","expect":{"q":0,"qn":1}}]
        with self.assertRaisesRegex(ValueError,"release coincides"):
            logic.prepare(model)

    def test_pptx_and_svg_bind_every_extended_pin(self):
        from pptx import Presentation
        for model in (register_model(), xor_model()):
            data=logic.prepare(model)
            svg=ET.fromstring(logic.svg(model,data))
            self.assertEqual({el.get("data-pin") for el in svg.iter() if el.get("data-pin")}, set(data[1]))
            stream=io.BytesIO()
            logic.pptx(model,data,stream)
            slide=Presentation(stream).slides[0]
            self.assertIn("单比特",slide.notes_slide.notes_text_frame.text)
            native={sh.name:sh for sh in slide.shapes}
            for source,target,path in data[2]:
                for end,pin,k in (("stCxn",source,1),("endCxn",target,len(path)-1)):
                    uid,name=pin.split(".")
                    sh=native[f"wire:{source}>{target}:{k}"]
                    anchor=sh._element.xpath(f".//a:{end}")[0]
                    self.assertEqual(int(anchor.get("id")),native["symbol:"+uid].shape_id)
                    self.assertEqual(int(anchor.get("idx")),list(logic.pins_for(data[0][uid])).index(name))


if __name__=="__main__":
    unittest.main()
