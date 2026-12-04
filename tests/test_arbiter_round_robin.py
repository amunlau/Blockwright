"""Check the complete two-request arbiter against an independent cycle-level policy."""
import copy
import io
import itertools
import json
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import logic_detail as logic


class ArbiterTests(unittest.TestCase):
    def setUp(self):
        path = ROOT / "examples" / "arbiter-round-robin.logic.json"
        self.design = json.loads(path.read_text(encoding="utf-8"))
        self.data = logic.prepare(self.design)
        self.parts = self.data[0]
        self.driver = {w["target"]: w["source"] for w in self.design["wires"]}

    def step(self, req0, req1, ready, reset_n, preference):
        inputs = dict(req0=req0, req1=req1, ready=ready, reset_n=reset_n, clk=0)
        _, values = logic.settle(self.parts, self.driver, inputs, {"prefer":preference})
        grants = tuple(values[self.driver[f"grant{i}.A"]] for i in (0, 1))
        next_p = values[self.driver["prefer.D"]] if reset_n else 0
        return grants, next_p

    def test_complete_acceptance_and_priority_table(self):
        for req0,req1,ready,reset_n,old in itertools.product(range(2), repeat=5):
            requests = (req0, req1)
            winner = next((i for i in (old, 1-old) if ready and reset_n and requests[i]), None)
            g, p = self.step(req0,req1,ready,reset_n,old)
            self.assertEqual(g, (int(winner == 0), int(winner == 1)))
            expected_p = 0 if not reset_n else old if winner is None else 1-winner
            self.assertEqual(p, expected_p)

    def test_stalls_and_equal_priority_progress(self):
        p, accepted = 0, []
        for ready in [0,1,0,0,1,1,0,1,1,1]:
            grants, p_next = self.step(1,1,ready,1,p)
            if ready:
                accepted.append(grants.index(1))
            else:
                self.assertEqual((grants,p_next),((0,0),p))
            p = p_next
        self.assertEqual(accepted, [0,1,0,1,0,1])

    def test_wrong_priority_return_blocks_alternation(self):
        # Replace the other port's priority with the winner's own port number.
        self.driver["next.B"] = "select1.Y"
        accepted, priority = self.step(1,1,1,1,0)
        self.assertEqual(accepted,(1,0))
        self.assertNotEqual(priority,1)

    def published_table(self, first_header, columns, rows):
        """Read editable cells from the shipped slide; only their relative order matters."""
        with ZipFile(ROOT/"examples"/"arbiter-round-robin.pptx") as package:
            root = ET.fromstring(package.read("ppt/slides/slide1.xml"))
        labels = {}
        for shape in root.findall(".//{*}sp"):
            prop = shape.find(".//{*}cNvPr")
            if prop is not None and prop.get("name", "").startswith("annotation:"):
                labels[prop.get("name")] = "".join(t.text or "" for t in shape.findall(".//{*}t"))
        by_position = {
            (item["x"],item["y"]): labels[f"annotation:{i}"]
            for i,item in enumerate(self.design["annotations"])
        }
        x0,y0 = next(pos for pos,value in by_position.items() if value == first_header)
        xs = sorted(x for x,y in by_position if y == y0 and x >= x0)[:columns]
        ys = sorted(y for x,y in by_position if x == x0 and y >= y0)[:rows]
        self.assertEqual((len(xs),len(ys)),(columns,rows))
        return [[by_position[x,y] for x in xs] for y in ys]

    def test_published_trace_matches_gate_behavior(self):
        table = self.published_table("时钟沿",5,5)
        self.assertEqual(table[0][1:], [f"第 {n} 沿" for n in range(1,5)])
        self.assertEqual([row[0] for row in table[1:]], ["READY","沿前 P","接收事件","沿后 P"])
        p = 0
        for ready,before,event,after in zip(*(row[1:] for row in table[1:])):
            ready = int(ready)
            grants, updated = self.step(1,1,ready,1,p)
            selected = "G" + str(grants.index(1)) if any(grants) else "暂停"
            self.assertEqual([before,event,after], [str(p),selected,str(updated)])
            p = updated

    def test_published_policy_covers_all_input_and_state_combinations(self):
        table = self.published_table("RST_N",5,6)
        self.assertEqual(table[0],["RST_N","READY","REQ[1:0]","沿上接收","P 更新"])
        for req0,req1,ready,reset_n,old in itertools.product(range(2), repeat=5):
            inputs = (str(reset_n),str(ready),f"{req1}{req0}")
            matches = [row for row in table[1:] if all(
                cell == "任意" or value in cell.split(" / ") for value,cell in zip(inputs,row)
            )]
            self.assertEqual(len(matches),1)
            event,update = matches[0][-2:]
            granted = {"无":None, "唯一请求方":req1, "端口 P":old}[event]
            new_state = {"异步清零":0, "保持":old, "另一端口":1-req1, "1 − P":1-old}[update]
            self.assertEqual(self.step(req0,req1,ready,reset_n,old),
                             ((int(granted == 0),int(granted == 1)),new_state))

    def test_annotations_survive_all_formats(self):
        box = self.design["annotations"][0]
        text = box["text"]
        svg = ET.fromstring(logic.svg(self.design, self.data))
        svg_text = [s.text for s in svg.findall(".//{*}text[@data-annotation]")]
        self.assertIn(text, svg_text)
        for writer, name in [(logic.pptx,"ppt/slides/slide1.xml"),(logic.vsdx,"visio/pages/page1.xml")]:
            out = io.BytesIO()
            writer(self.design, self.data, out)
            with ZipFile(out) as doc:
                self.assertIn(text, "".join(ET.fromstring(doc.read(name)).itertext()))
        invalid = copy.deepcopy(self.design)
        invalid["annotations"][0]["x"] = invalid["width"] - 1
        with self.assertRaisesRegex(ValueError, "outside"):
            logic.prepare(invalid)
