"""Pin identity, real multi-drop connectivity, and native-editable labels must survive export."""
from collections import Counter
import io
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from board_pin_net import WRITERS, scene, validate


def example():
    return json.loads((ROOT / "examples/board-spi.pin-net.json").read_text(encoding="utf-8"))


class BoardPinNetTests(unittest.TestCase):
    def test_multidrop_and_real_pin_contacts(self):
        model = example()
        nets = validate(model)
        self.assertIn(("U1", "E2", "tri_state"), nets["SPI_CS_N"])
        self.assertEqual({(r, n) for r, n, _ in nets["SPI_CS_N"]},
                         {("U1", "E2"), ("U2", "1"), ("J1", "4"), ("R1", "2")})
        objects, height, width = scene(model)
        by_id = {key: data for _, key, data in objects}
        self.assertEqual(by_id["U1/pin/E2/stub"][0][-1], by_id["U1/pin/E2/bridge"][0][0])
        self.assertEqual(by_id["U2/pin/1/stub"][0][-1], by_id["U1/pin/E2/bridge"][0][-1])
        self.assertIn("J1/pin/6/nc1", by_id)
        expected = Counter(data[2] for kind, _, data in objects if kind == "text")
        for suffix, path, element in [
            (".svg", "", "{http://www.w3.org/2000/svg}text"),
            (".pptx", "ppt/slides/slide1.xml", "{http://schemas.openxmlformats.org/drawingml/2006/main}t"),
            (".vsdx", "visio/pages/page1.xml", "{http://schemas.microsoft.com/office/visio/2012/main}Text"),
        ]:
            with self.subTest(suffix=suffix):
                data = WRITERS[suffix](model, objects, height, width=width)
                if path:
                    with ZipFile(io.BytesIO(data)) as package:
                        data = package.read(path)
                rendered = Counter(e.text for e in ET.fromstring(data).iter(element))
                self.assertEqual(rendered, expected)

    def test_invalid_joins_and_contending_drivers(self):
        for mutate, expected in [
            (lambda m: m["parts"][1].update(ref="U1"), "Duplicate component"),
            (lambda m: m["parts"][0]["pins"][1].update(number="B3"), "Duplicate pin"),
            (lambda m: m["parts"][0]["pins"][0].update(noConnect=True), "either net"),
            (lambda m: m["parts"][0]["pins"][0].update(net="Unlisted"), "one endpoint"),
            (lambda m: m["parts"][1]["pins"][0].update(kind="out"), "multiple continuously"),
            (lambda m: m["externalNets"].append("MISSING"), "unused net"),
        ]:
            model = example()
            mutate(model)
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                validate(model)

    def test_bidirectional_nets_and_whole_net_names(self):
        model = example()
        model["parts"][0]["pins"][0].update(kind="open_drain", net="BANK-A/CLK")
        model["parts"][1]["pins"][0].update(kind="open_drain", net="BANK-A/CLK")
        model["parts"][2]["pins"][0].update(net="BANK-B/CLK")
        model["externalNets"].append("BANK-B/CLK")
        nets = validate(model)
        self.assertEqual([len(nets[k]) for k in ("BANK-A/CLK", "BANK-B/CLK")], [2, 1])

    def test_page_fits_actual_symbols_and_net_labels(self):
        model = example()
        _, _, compact_width = scene(model)
        self.assertLess(compact_width, 850)
        # When facing ports would collide, preserve the labels and change layout.
        net = "TOP/BANK_1/INTERFACE/SYNCHRONOUS_CONFIGURATION_CLOCK"
        for part in model["parts"]:
            for pin in part["pins"]:
                if pin.get("net") == "SPI_SCLK":
                    pin["net"] = net
        objects, _, page_width = scene(model)
        symbols = [data for kind, key, data in objects if kind == "rect" and key.endswith("/symbol")]
        self.assertEqual(len({s[0] for s in symbols}), 1)
        self.assertTrue(all(x + w <= page_width for x, _, w, _, _, _ in symbols))


if __name__ == "__main__":
    unittest.main()
