import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from signal_figure import validate_model


def trace():
    return json.loads((ROOT/"examples/axi-write-order.json").read_text(encoding="utf-8"))


class ReadyValidTrace(unittest.TestCase):
    def test_independent_channels(self):
        validate_model(trace())

    def test_stalled_payload_sideband_or_valid(self):
        for name, changed in (("data", "0xAB"), ("strb", "0xF"), ("wvalid", "0")):
            m = trace()
            sig = next(s for s in m["signals"] if s["id"] == name)
            left, right, initial = sig["intervals"][1]
            sig["intervals"][1:2] = [[left, 1, initial], [1, right, changed]]
            with self.subTest(signal=name), self.assertRaisesRegex(ValueError, "stalled"):
                validate_model(m)

    def test_equivalent_bus_spelling_and_distinct_acceptance(self):
        m = trace()
        strb = next(s for s in m["signals"] if s["id"] == "strb")
        strb["intervals"][1:2] = [[0.2, 1, "0x3"], [1, 1.5, "0b0011"]]
        validate_model(m)
        m["panels"][1]["handshakes"][0]["acceptedAt"] = [2.5, 6.5]
        with self.assertRaisesRegex(ValueError, "accepted edges"):
            validate_model(m)

    def test_reset_cancels_pending_item(self):
        m = trace()
        m["signals"].append({"id":"reset", "kind":"digital", "intervals":[[0,1,"0"],[1,2,"1"],[2,8,"0"]]})
        rule = m["panels"][1]["handshakes"][0]
        rule.update(syncReset={"signal":"reset", "active":"1"}, acceptedAt=[6.5])
        validate_model(m)
